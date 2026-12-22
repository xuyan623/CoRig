"""CoRig per-user installation. Stage a complete version before changing the entry point."""
from contextlib import contextmanager
import base64
import ctypes
from hashlib import sha256
import json
import os
from pathlib import Path
import shutil
import subprocess
import time
import tempfile
from uuid import uuid4
import winreg
import desktop
import integration
import updates

KIT=Path(__file__).resolve().parents[1]
POINTER="current.json"
STATE="installation.json"


def commands(cmds):
    install=cmds.add_parser("install",help="Install the offline toolkit for this user")
    install.add_argument("--data",type=Path,help="User data and cache root")
    install.add_argument("source",nargs="?",type=Path,help="Install a local resource instead")
    install.add_argument("--path",type=Path,default=Path(os.environ["LOCALAPPDATA"])/"Programs/CoRig")
    for name in ("skill","shortcut","add-path","gui","no-register"):
        install.add_argument("--"+name,action="store_true")
    update=cmds.add_parser("update",help="Check or activate a signed toolkit version")
    mode=update.add_mutually_exclusive_group()
    mode.add_argument("--check",action="store_true")
    mode.add_argument("--rollback",action="store_true")
    update.add_argument("--channel",choices=("stable","beta"))
    update.add_argument("--source",type=Path,help="Directory with signed offline update assets")
    remove=cmds.add_parser("uninstall",help="Remove managed toolkit files and retain user data")
    remove.add_argument("resource",nargs="?",help="Uninstall a resource instead")
    remove.add_argument("--gui",action="store_true")


def atomic(path,value):
    """Keep the previous pointer intact through interrupted writes."""
    tmp=path.with_name(uuid4().hex+".tmp")
    try:
        with tmp.open("x",encoding="utf8") as out:
            json.dump(value,out)
            out.flush()
            os.fsync(out.fileno())
        for attempt in range(25):
            try:
                tmp.replace(path)
                return
            except PermissionError:
                if attempt==24:raise
                time.sleep(.05)
    finally:
        tmp.unlink(missing_ok=True)


def _open_lock(lock):
    deadline=time.monotonic()+10
    while True:
        try:
            return open(lock,"x+b",opener=lambda p,f:os.open(p,f|os.O_TEMPORARY))
        except (FileExistsError,PermissionError):
            if time.monotonic()>=deadline:
                raise ValueError("busy: "+str(lock)) from None
            time.sleep(.02)


@contextmanager
def exclusive(root):
    """Serialize mutations even while migrating an existing directory."""
    import msvcrt
    root.parent.mkdir(parents=True,exist_ok=True)
    lock=root.with_name("."+root.name+".corig-lock")
    with _open_lock(lock) as file:
        msvcrt.locking(file.fileno(),msvcrt.LK_NBLCK,1)
        yield


def directory(root,name):
    updates.version(name)
    path=root/"versions"/name
    if path.resolve()!=path:
        raise ValueError("Linked installation directory")
    return path


def read_state(root):
    if not (root/STATE).is_file():
        raise ValueError("Installed toolkit required. Use corig install --path <directory> from a portable kit.")
    name=json.loads((root/POINTER).read_bytes())
    state=json.loads((root/STATE).read_bytes())
    if name not in state["versions"] or state["format"]!=3:
        raise ValueError("Invalid installation record")
    return state,directory(root,name)


def manifest(folder,key):
    data=updates.verify((folder/"update.json").read_bytes(),key)
    if data["version"]!=(folder/"VERSION").read_text().strip():
        raise ValueError("Inconsistent toolkit version")
    return data


def check(folder,key):
    """Verify every file and exercise the actual candidate before activation."""
    info=manifest(folder,key)
    if not all(updates.intact(folder,v["files"]) for v in info["parts"].values()):
        raise ValueError("Toolkit content changed")
    proc=subprocess.run([folder/"corig.exe","doctor"],capture_output=True,timeout=45)
    if proc.returncode or not json.loads(proc.stdout)["ok"]:
        raise ValueError("Candidate failed doctor")
    return info["version"]


def pinned(folder,filename="VERSION"):
    """The native host holds VERSION without sharing delete/write access."""
    api=ctypes.WinDLL("kernel32")
    api.CreateFileW.restype=ctypes.c_void_p
    handle=api.CreateFileW(str(folder/filename),0x80000000 if filename=="VERSION" else 0x40000000,0,None,3,0,None)
    if handle==ctypes.c_void_p(-1).value: return True
    api.CloseHandle(ctypes.c_void_p(handle))
    return False


def retire(folder,key,*,collecting=False):
    """Retain unknown files and edited examples. Never recursively delete user trees."""
    if pinned(folder): return False
    info=manifest(folder,key)
    for part in info["parts"].values():
        for rel,digest in part["files"].items():
            path=folder/rel
            if updates.intact(folder,{rel:digest}):
                path.unlink()
    (folder/"update.json").unlink()
    for p in sorted(folder.rglob("*"),reverse=True):
        if p.is_dir() and p.resolve()==p:
            try: p.rmdir()
            except OSError: pass
    try: folder.rmdir()
    except OSError:
        # Only the verified, retired version may move. Never adopt a user-selected root.
        if collecting:folder.rename(folder.with_name(folder.name+".retained-"+uuid4().hex[:8]))
    return True


def collect(root,state,keep):
    """Retry delayed removal on the next successful lifecycle operation."""
    keep=set(keep).union(state.get("projects",{}).values())
    for name in list(state["versions"]):
        if name not in keep:
            folder=directory(root,name)
            try:
                if not folder.exists() or retire(folder,state["public"],collecting=True):
                    state["versions"].remove(name)
            except (ValueError,OSError):
                continue
    atomic(root/STATE,state)


def sync(folder,state):
    """A locally edited authoring skill never blocks an otherwise valid upgrade."""
    if not state["skill"]: return "disabled"
    from app_skill import manage,NAME
    return manage("update",source=folder/"skills"/NAME,preserve=True)["status"]


def replace_host(root,folder):
    """Windows permits renaming a running image. Keep old images until no longer in use."""
    exe=root/"corig.exe"
    candidate=folder/"corig.exe"
    if exe.exists() and exe.read_bytes()==candidate.read_bytes(): return
    fresh=root/(uuid4().hex+".new")
    shutil.copyfile(candidate,fresh)
    old=root/(".host-"+uuid4().hex+".exe")
    if exe.exists(): exe.rename(old)
    try:
        fresh.rename(exe)
    except OSError:
        if old.exists(): old.rename(exe)
        raise
    if old.exists():
        try: old.unlink()
        except PermissionError: delayed_remove(old)


def place(candidate,destination):
    """Windows can briefly retain a just-probed executable after process exit."""
    for attempt in range(25):
        try:
            candidate.rename(destination)
            return
        except PermissionError:
            if attempt==24: raise
            time.sleep(.1)


def activate(root,state,new,old=None):
    """The state includes both targets before committing the single active pointer."""
    previous=state.copy()
    state["previous"]=old.name if old else None
    state["versions"]=list(dict.fromkeys([new.name,*state["versions"]]))
    atomic(root/STATE,state)
    try:
        replace_host(root,new)
        atomic(root/POINTER,new.name)
        probe=subprocess.run([root/"corig.exe","--version"],capture_output=True,timeout=20)
        if probe.returncode or probe.stdout.strip()!=("CoRig "+new.name).encode():
            raise ValueError("Activated host failed to start")
        integration.configure(root,new.name,state)
        status=sync(new,state)
    except Exception:
        if old:
            replace_host(root,old)
            atomic(root/POINTER,old.name)
            # Keep the signed candidate inventoried so a retry can reuse or retire it.
            previous["versions"]=state["versions"]
            atomic(root/STATE,previous)
            integration.configure(root,old.name,previous)
            sync(old,previous)
        raise
    collect(root,state,{new.name,state["previous"]})
    return dict(version=new.name,path=str(root),skill=status,previous=state["previous"])


def install(options):
    """No merge into an arbitrary populated directory. Preserve legacy data by renaming."""
    if options.gui:
        options.path=integration.default_target(options.path)
        if not integration.setup(options): return dict(cancelled=True)
    root=options.path.absolute()
    if (not root.name or ";" in str(root) or root.resolve()!=root
            or root.is_relative_to(KIT) or KIT.is_relative_to(root)):
        raise ValueError("Choose a separate, ordinary installation folder")
    key=(KIT/"update.pub").read_text()
    with exclusive(root):
        legacy=None
        if root.exists() and any(root.iterdir()):
            if (root/STATE).is_file():
                state,old=read_state(root)
                if key!=state["public"]: raise ValueError("Publisher key mismatch")
                return upgrade(root,state,old,offline=KIT)
            if not ((root/"CoRigMaintenance.exe").is_file() and (root/"components.xml").is_file()
                    and (root/"VERSION").read_text().strip()=="1.0.0-beta.2"):
                raise ValueError("Target is not an empty directory or Beta 2 installation")
            if pinned(root,"corig.exe") or pinned(root/"runtime","python.exe"):
                raise ValueError("Close running Beta 2 applications before migrating")
            legacy=integration.registration(root)
            if not legacy or options.no_register:
                raise ValueError("Cannot identify registered Beta 2 installation")
        # Beta 2 migration is isolated here until the supported baseline is Beta 3.
        with tempfile.TemporaryDirectory(dir=root.parent) as work:
            candidate=Path(work)/"candidate"
            copy_kit(KIT,candidate,key)
            name=check(candidate,key)
            state=dict(format=3,public=key,versions=[],channel="beta" if "-" in name else "stable",
                       path=options.add_path,shortcut=options.shortcut,skill=options.skill,
                       register=not options.no_register)
            data=(options.data or root.with_name(root.name+"-data")).absolute()
            if data.is_relative_to(root) or root.is_relative_to(data) or data.resolve()!=data:
                raise ValueError("Choose a separate data location")
            data.mkdir(parents=True,exist_ok=True)
            with tempfile.TemporaryFile(dir=data): pass
            backup=root.with_name(root.name+".beta2-backup")
            if legacy:
                if backup.exists(): raise ValueError("Beta 2 backup already exists")
                root.rename(backup)
            root.mkdir(exist_ok=True)
            try:
                atomic(root/"storage.json",{"data":str(data)})
                dest=directory(root,name)
                dest.parent.mkdir()
                place(candidate,dest)
                if legacy and (backup/".corig-path").is_file():
                    shutil.copyfile(backup/".corig-path",root/".corig-path")
                    state["path"]=True
                result=activate(root,state,dest)
                if legacy:
                    winreg.DeleteKey(integration.HKCU,integration.BASE+"\\"+legacy)
                    result["backup"]=str(backup)
                return result
            except Exception:
                try: integration.configure(root,name,state,remove=True)
                finally:
                    root.rename(root.with_name(root.name+".failed-"+uuid4().hex))
                    if legacy: backup.rename(root)
                raise


def copy_kit(source,dest,key):
    """Only copy signed kit contents, excluding projects placed beside a portable kit."""
    data=manifest(source,key)
    dest.mkdir()
    for rel in ["update.json",*(n for p in data["parts"].values() for n in p["files"])]:
        path=dest/rel
        path.parent.mkdir(parents=True,exist_ok=True)
        shutil.copyfile(source/rel,path)


def upgrade(root,state,old,*,options=None,offline=None):
    if options and options.rollback:
        if not state["previous"]: raise ValueError("No rollback version")
        new=directory(root,state["previous"])
        if check(new,state["public"])!=new.name: raise ValueError("Rollback version mismatch")
        return activate(root,state,new,old)
    if offline:
        name=manifest(offline,state["public"])["version"]
        if updates.version(name)<=updates.version(old.name):
            raise ValueError("Already installed or newer")
    else:
        if options.channel:
            state["channel"]=options.channel
            atomic(root/STATE,state)
        plan,data=updates.plan(old,state["channel"],options.source)
        if options.check or not data: return plan
        name=plan["latest"]
    dest=directory(root,name)
    with tempfile.TemporaryDirectory(dir=dest.parent) as work:
        candidate=Path(work)/name
        if dest.exists() and name in state["versions"]:
            if check(dest,state["public"])!=name:
                raise ValueError("Existing version directory is not managed")
        else:
            if offline: copy_kit(offline,candidate,state["public"])
            else: updates.assemble(old,candidate,plan,data,options.source)
            if check(candidate,state["public"])!=name: raise ValueError("Version mismatch")
            if dest.exists(): raise ValueError(f"Unmanaged directory: {dest}")
            place(candidate,dest)
        result=activate(root,state,dest,old)
        if not offline: result.update(download_bytes=plan["download_bytes"],components=plan["components"])
        return result


def delayed_remove(image):
    """Delete only a renamed, hash-matched executable once Windows releases it."""
    subprocess.Popen([desktop.SHELL,"-NoProfile","-NonInteractive","-Command",
        "for($i=0;$i -lt 120;$i++){Start-Sleep -Milliseconds 500; "
        "if(-not [IO.File]::Exists($env:RIG_IMAGE)){break}; "
        "$hash=[Security.Cryptography.SHA256]::Create().ComputeHash([IO.File]::ReadAllBytes($env:RIG_IMAGE)); "
        "if([Convert]::ToBase64String($hash) -eq $env:RIG_HASH){try{[IO.File]::Delete($env:RIG_IMAGE); break}catch{}}}"],
        env=dict(os.environ,PSModuleAnalysisCachePath="NUL",RIG_IMAGE=str(image),
                 RIG_HASH=base64.b64encode(sha256(image.read_bytes()).digest()).decode()),creationflags=subprocess.CREATE_NO_WINDOW,
        stdin=subprocess.DEVNULL,stdout=subprocess.DEVNULL,stderr=subprocess.DEVNULL)


def uninstall(root,state,active,gui):
    """The native entry has already staged the interpreter outside the install tree."""
    if gui and integration.dialog(integration.strings()["setup_remove"],0x124)!=6:
        return dict(cancelled=True)
    folders=[directory(root,name) for name in state["versions"]]
    for folder in folders:
        if pinned(folder): raise ValueError("Close running CoRig applications first")
        manifest(folder,state["public"])
    integration.configure(root,active.name,state,remove=True)
    for folder in folders:
        if not retire(folder,state["public"]): raise ValueError("Application is still running")
    for name in (STATE,POINTER,"storage.json"): (root/name).unlink()
    try: (root/"versions").rmdir()
    except OSError: pass
    # The last executable remains mapped until its native parent returns.
    image=root.with_name(".corig-"+uuid4().hex+".exe")
    (root/"corig.exe").rename(image)
    delayed_remove(image)
    try: root.rmdir()
    except OSError: pass
    return dict(removed=True,retained=str(root) if root.exists() else None)


def execute(options,root):
    """Installed lifecycle commands resolve the stable entry, not a project executable."""
    try:
        if options.op=="install":
            result=install(options)
        else:
            with exclusive(root):
                state,active=read_state(root)
                if options.op=="update":
                    result=upgrade(root,state,active,options=options)
                else:
                    result=uninstall(root,state,active,options.gui)
        if getattr(options,"gui",False) and not result.get("cancelled"):
            integration.dialog(integration.strings()["setup_done"])
        return result
    except Exception as error:
        if getattr(options,"gui",False): integration.dialog(str(error),16)
        raise
