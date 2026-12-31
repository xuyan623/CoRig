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
    install=cmds.add_parser("install",allow_abbrev=False,help="Install the offline toolkit for this user")
    install.add_argument("--data",type=Path,help="User data and cache root")
    install.add_argument("source",nargs="?",type=Path,help="Install a local resource instead")
    location=install.add_mutually_exclusive_group()
    location.add_argument("--path",type=Path,default=Path(os.environ["LOCALAPPDATA"])/"Programs/CoRig")
    location.add_argument("--resume-uninstall",metavar="DIR",type=Path,help="Finish an interrupted uninstall with matching signed Setup")
    install.add_argument("--first-install-only", action="store_true", help="Refuse migration or upgrade if the target changed")
    install.add_argument("--upgrade-if",metavar="IDENTITY",help="Upgrade only the previously verified installation")
    install.add_argument("--repair",action="store_true",help="Restore missing managed files using the identical signed distribution")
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
    mode=remove.add_mutually_exclusive_group()
    mode.add_argument("--gui",action="store_true",help="Confirm toolkit removal in a dialog")
    mode.add_argument("--check",action="store_true",help="Inspect the managed target and occupied versions without removing files")
    remove.add_argument("--remove-skills",action="store_true",help="Also remove unchanged skills installed by this copy")
    remove.add_argument("--remove-settings",action="store_true",help="Also remove owned preferences and review cache entries")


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


def _open_lock(lock, timeout=10):
    deadline=time.monotonic()+timeout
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


def read_state(root,*,removing=False):
    if not (root/STATE).is_file():
        raise ValueError("Installed toolkit required. Use corig install --path <directory> from a portable kit.")
    if root.resolve()!=root or any((root/n).resolve()!=root/n for n in (STATE,POINTER)):
        raise ValueError("Linked installation record")
    state=json.loads((root/STATE).read_bytes())
    pending=state.get("removal")
    if pending:
        if not removing:
            raise ValueError(f'Uninstall interrupted. Retry uninstall or use Setup.exe --resume-uninstall "{root}"')
        if pending["root"]!=str(root): raise ValueError("Removal target changed")
        name=pending["active"]
        if not (root/POINTER).exists() and pending["phase"]!="entry":
            raise ValueError("Missing installation pointer")
        if (root/POINTER).exists() and json.loads((root/POINTER).read_bytes())!=name:
            raise ValueError("Removal version changed")
    else:
        name=json.loads((root/POINTER).read_bytes())
    if name not in state["versions"] or state["format"]!=3:
        raise ValueError("Invalid installation record")
    return state,directory(root,name)


def manifest(folder,key):
    if any((folder/n).resolve()!=folder/n for n in ("update.json","VERSION")):
        raise ValueError(f"Linked toolkit metadata: {folder}")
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


def remove_payload(folder,info):
    """Leave the CLI bootstrap and version metadata usable as long as possible."""
    files={name:digest for part in info["parts"].values() for name,digest in part["files"].items()}
    parents=set()
    for rel in sorted(files,key=lambda name:name.startswith(("sdk/","runtime/","locales/"))):
        if rel=="VERSION": continue
        parents.update(folder/p for p in Path(rel).parents if p!=Path("."))
        if updates.intact(folder,{rel:files[rel]}): (folder/rel).unlink()
    # Only signed ancestors can be managed directories. Unknown empty folders belong to the user.
    for p in sorted(parents,key=lambda p:len(p.parts),reverse=True):
        if p.resolve()==p and p.is_dir():
            try: p.rmdir()
            except OSError: pass


def retire(folder,key,*,collecting=False):
    """Retain unknown files and edited examples. Never recursively delete user trees."""
    if pinned(folder): return False
    info=manifest(folder,key)
    if info["version"]!=folder.name: raise ValueError("Installed version mismatch")
    remove_payload(folder,info)
    (folder/"VERSION").unlink()
    (folder/"update.json").unlink()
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
    from app_skill import manage,NAME,OLD_NAME
    base=Path.home()/".agents/skills"
    tree=folder/"skills"
    source=tree/NAME if (tree/NAME).is_dir() else tree/OLD_NAME
    fresh={item.parent.name for item in tree.glob("*/SKILL.md")
           if not os.path.lexists(base/item.parent.name)}
    result=manage("update",source=source,preserve=True)
    # Do not adopt previously installed skills, even if they are byte-identical.
    owned=set(state.get("owned_skills",[])) | fresh
    state["owned_skills"]=sorted(name for name in owned if os.path.lexists(base/name))
    return result["status"]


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


@contextmanager
def install_lock(root, register):
    """Serialize registered first installs across target choices, then re-read HKCU inside the lock."""
    if not register:
        with exclusive(root):
            yield
        return
    # Per-user, independent of the target, DSH Profile, and chosen CoRig data root.
    user = Path(os.environ["LOCALAPPDATA"])
    # Allow a slow first install to publish its registration. Stay below the plugin’s
    # five-minute Setup deadline; ordinary per-directory mutations still wait ten seconds.
    with _open_lock(user/".corig-install.lock", timeout=180), exclusive(root):
        if not (root/STATE).is_file():
            existing = integration.default_target(None)
            if existing is not None and existing != root:
                raise ValueError(f"CoRig is already installed at {existing}. Use the existing installation.")
        yield


def repair(root,state,active):
    """Recover missing files from the same signed distribution. Never replace user edits."""
    key=state["public"]
    info=manifest(KIT,key)
    if active.name!=info["version"] or manifest(active,key)["parts"]!=info["parts"]:
        raise ValueError("Repair requires the matching signed Setup")
    if pinned(active): raise ValueError("Close running CoRig applications before repair")
    missing=[]
    retained=[]
    for part in info["parts"].values():
        for rel,digest in part["files"].items():
            target=active/rel
            if target.resolve()!=target: raise ValueError(f"Linked repair target: {target}")
            if os.path.lexists(target):
                if not updates.intact(active,{rel:digest}): retained.append(rel)
            else:
                missing.append((KIT/rel,target,digest))
    host=info["parts"]["core"]["files"]["corig.exe"]
    if not os.path.lexists(root/"corig.exe"):
        missing.append((KIT/"corig.exe",root/"corig.exe",host))
    elif not updates.intact(root,{"corig.exe":host}):
        raise ValueError("Modified installation entry; not overwritten")
    with tempfile.TemporaryDirectory(dir=root.parent) as temp:
        stage=Path(temp)/"file"
        for source,target,digest in missing:
            if source.resolve()!=source: raise ValueError(f"Linked repair source: {source}")
            shutil.copyfile(source,stage)
            if sha256(stage.read_bytes()).hexdigest()!=digest: raise ValueError(f"Damaged Setup: {source}")
            target.parent.mkdir(parents=True,exist_ok=True)
            if target.resolve()!=target: raise ValueError(f"Linked repair target: {target}")
            stage.rename(target)  # Windows refuses an existing file, including a concurrent edit.
    return dict(version=active.name,path=str(root),restored=len(missing),modified=retained)


def install(options):
    """No merge into an arbitrary populated directory. Preserve legacy data by renaming."""
    resume=options.resume_uninstall
    if options.upgrade_if is not None and any((resume,options.gui,options.first_install_only,options.repair,
                                                options.data,options.shortcut,options.skill,options.add_path)):
        raise ValueError("Use --upgrade-if with just --path and optionally --no-register")
    if resume and any((options.gui,options.first_install_only,options.repair,options.data,options.shortcut,options.skill,options.add_path)):
        raise ValueError("Use --resume-uninstall only with the interrupted installation directory")
    if resume: options.path=resume
    if options.repair and (options.first_install_only or options.gui or options.skill or options.shortcut or options.add_path or options.data):
        raise ValueError("Use --repair with just --path and optionally --no-register")
    if options.gui:
        if not options.no_register: options.path=integration.default_target(options.path)
        if not (options.path and (options.path/STATE).is_file()) and not integration.setup(options):
            return dict(cancelled=True)
    root=options.path.absolute()
    if (not root.name or ";" in str(root) or root.resolve()!=root
            or root.is_relative_to(KIT) or KIT.is_relative_to(root)):
        raise ValueError("Choose a separate, ordinary installation folder")
    key=(KIT/"update.pub").read_text()
    with install_lock(root, not options.no_register):
        # The DSH confirmation binds both records. Never turn a stale upgrade into a new install.
        if options.upgrade_if is not None:
            if not (root/STATE).is_file() or not (root/POINTER).is_file():
                raise ValueError("Installation target changed")
            identity=sha256((root/STATE).read_bytes()+b"\0"+(root/POINTER).read_bytes()).hexdigest()
            if identity!=options.upgrade_if: raise ValueError("Installation target changed")
        if resume and not (root/STATE).is_file(): raise ValueError("No interrupted removal at this location")
        if options.repair and not (root/STATE).is_file(): raise ValueError("Repair requires a managed installation")
        legacy=None
        if root.exists() and any(root.iterdir()):
            if options.first_install_only:
                raise ValueError("Installation target changed; discover the installation again")
            if (root/STATE).is_file():
                state,old=read_state(root,removing=bool(resume or options.gui))
                if key!=state["public"]: raise ValueError("Publisher key mismatch")
                if resume or state.get("removal"):
                    from argparse import Namespace
                    pending=state.get("removal")
                    if not pending: raise ValueError("No interrupted removal at this location")
                    info=manifest(KIT,key)
                    if info["version"]!=old.name or info["parts"]["core"]["files"]["corig.exe"]!=pending["host"]:
                        raise ValueError("Use the matching signed Setup to resume uninstall")
                    removal=Namespace(check=False,gui=options.gui,remove_skills=False,remove_settings=False)
                    return uninstall(root,state,old,removal)
                if options.gui:
                    info=manifest(KIT,key)
                    choice=integration.maintenance(root,old.name,
                        newer=updates.version(info["version"])>updates.version(old.name),
                        matching=info["version"]==old.name)
                    if not choice: return dict(cancelled=True)
                    if choice["choice"]=="Yes":
                        from argparse import Namespace
                        removal=Namespace(check=False,gui=True,remove_skills=False,remove_settings=False)
                        return uninstall(root,state,old,removal)
                    if choice["choice"]=="Retry": return repair(root,state,old)
                if options.repair: return repair(root,state,old)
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
                state["storage_hash"]=sha256((root/"storage.json").read_bytes()).hexdigest()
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


def record_setting(path,digest):
    """Remember only tool-generated outputs. Missing receipts always mean preserve."""
    import storage
    root=storage.HOME
    if os.getenv("CORIG_DATA") or not (root/STATE).is_file(): return
    try:
        with _open_lock(root.with_name("."+root.name+".corig-lock"),timeout=0):
            state,active=read_state(root)
            if active!=KIT or path.resolve()!=path: return
            state.setdefault("owned_settings",{})[str(path)]=digest
            atomic(root/STATE,state)
    except (ValueError,OSError):
        # Never make preferences or an offline review depend on a writable install.
        return


def settings_files(root,state):
    """A recorded path is not a deletion capability. Reconstruct the allowed set locally."""
    import re, storage
    config=root/"storage.json"
    if not config.is_file() or config.resolve()!=config: return
    paths=storage.paths(json.loads(config.read_bytes()))
    reviews=paths["cache"]/"reviews"
    for name,digest in state.get("owned_settings",{}).items():
        path=Path(name)
        if path.parent==paths["config"] and path.name in ("appearance.toml","language.toml"):
            pass
        elif path.parent==reviews and re.fullmatch(r"[0-9a-f]{64}[.]json",path.name):
            marker=reviews/".corig-cache"
            if not marker.is_file() or marker.resolve()!=marker or marker.read_bytes()!=b"CoRig": continue
        else: continue
        if path.is_absolute() and path.resolve()==path and path.is_file() and sha256(path.read_bytes()).hexdigest()==digest:
            yield path


def skill_files(state,active):
    """Match both the installed receipt and the signed release; never sweep a skills root."""
    from app_skill import MARKER,fingerprint,NAME,OLD_NAME,LEGACY
    base=Path.home()/".agents/skills"
    signed=manifest(active,state["public"])["parts"]["core"]["files"]
    for name in state.get("owned_skills",[]):
        prefix=f"skills/{name}/"
        if name not in {NAME,OLD_NAME,*LEGACY} or prefix+"SKILL.md" not in signed: continue
        folder=base/name
        marker=folder/MARKER
        if folder.resolve()!=folder or not marker.is_file() or marker.resolve()!=marker: continue
        expected={key[len(prefix):]:v for key,v in signed.items() if key.startswith(prefix)}
        try:
            if marker.read_text("ascii")!=fingerprint(folder): continue
            if {p.relative_to(folder).as_posix() for p in folder.rglob("*") if p.is_file() and p!=marker}!=expected.keys(): continue
            if not updates.intact(folder,expected): continue
        except (OSError,ValueError):
            continue
        yield folder, [folder/key for key in expected]+[marker]


def optional_cleanup(root,state,active,options,*,apply=False):
    """Independent opt-ins. Recompute the file set instead of trusting an earlier preview."""
    skills=list(skill_files(state,active)) if options.remove_skills else []
    settings=list(settings_files(root,state)) if options.remove_settings else []
    if apply:
        for folder,files in skills:
            for item in files: item.unlink()
            parents={p for item in files for p in item.parents if p.is_relative_to(folder)}
            for p in sorted(parents,key=lambda p:len(p.parts),reverse=True):
                try: p.rmdir()
                except OSError: pass
        for item in settings: item.unlink()
    return dict(skills=[p.name for p,_ in skills],settings=[str(p) for p in settings])


def removal_plan(root,state,active):
    """Read under the maintenance lock. A preflight result is never an authorization."""
    versions=state["versions"]
    if not isinstance(versions,list) or len(set(versions))!=len(versions):
        raise ValueError("Invalid installed version inventory")
    pending=state.get("removal",{})
    completed=pending.get("completed",[])
    metadata=pending.get("metadata",{})
    host=pending.get("host")
    busy=[]
    for name in versions:
        if name in completed: continue
        folder=directory(root,name)
        if name==metadata.get("version"):
            if (folder/"VERSION").exists() and pinned(folder): busy.append(name)
            continue
        info=manifest(folder,state["public"])
        if info["version"]!=name: raise ValueError(f"Installed version mismatch: {folder}")
        if folder==active:
            host=info["parts"]["core"]["files"]["corig.exe"]
            if pending and host!=pending["host"]: raise ValueError("Removal entry changed")
        if pinned(folder): busy.append(name)
    if pending.get("phase")!="entry" or os.path.lexists(root/"corig.exe"):
        if not host or not updates.intact(root,{"corig.exe":host}):
            raise ValueError("Installed entry does not match the active signed version")
    return dict(path=str(root),version=active.name,versions=list(versions),busy=busy,ready=not busy,
                integration={key:state[key] for key in ("register","path","shortcut")},
                interrupted=bool(pending),phase=pending.get("phase"),completed=list(completed),
                keep=["projects","recordings","user_files","skills","settings","cache"],removed=False)


def confirm_removal(root,active,options):
    """Use identical, default-off cleanup choices for Setup, Windows and the launcher."""
    result=integration.maintenance(root,active.name,confirm=True,skills=options.remove_skills,
                                   settings=options.remove_settings)
    if not result: return False
    options.remove_skills=result["skills"]
    options.remove_settings=result["settings"]
    return True


def removal_identity(root):
    """Reject an update or replacement between the launcher confirmation and handoff."""
    return sha256((root/STATE).read_bytes()+b"\0"+(root/POINTER).read_bytes()).hexdigest()


def finish_version(root,state,folder):
    """Commit the payload boundary before touching the two files needed for verification."""
    journal=state["removal"]
    if not journal.get("metadata"):
        if pinned(folder): raise ValueError("Application is still running")
        info=manifest(folder,state["public"])
        if info["version"]!=folder.name: raise ValueError("Installed version mismatch")
        metadata=dict(version=folder.name,manifest=sha256((folder/"update.json").read_bytes()).hexdigest())
        remove_payload(folder,info)
        journal["metadata"]=metadata
        atomic(root/STATE,state)
    metadata=journal["metadata"]
    if folder.name!=metadata["version"]: raise ValueError("Unexpected removal order")
    version=folder/"VERSION"
    if os.path.lexists(version):
        if version.resolve()!=version or version.read_text().strip()!=folder.name or pinned(folder):
            raise ValueError(f"Changed or occupied version: {folder}")
        version.unlink()
    index=folder/"update.json"
    if os.path.lexists(index):
        if not updates.intact(folder,{"update.json":metadata["manifest"]}):
            raise ValueError(f"Changed removal manifest: {folder}")
        index.unlink()
    try: folder.rmdir()
    except OSError: pass
    del journal["metadata"]
    journal["completed"].append(folder.name)
    atomic(root/STATE,state)


def finish_removal(root,state,active,options,plan):
    """Only retry unfinished work. Never store optional deletion authority across calls."""
    journal=state["removal"]
    if journal["phase"]=="cleanup":
        plan["cleanup"]=optional_cleanup(root,state,active,options,apply=True)
        journal["phase"]="versions"
        atomic(root/STATE,state)
    if journal["phase"]=="versions":
        for name in [v for v in state["versions"] if v!=active.name]+[active.name]:
            if name not in journal["completed"]: finish_version(root,state,directory(root,name))
        journal["phase"]="integration"
        atomic(root/STATE,state)
    if journal["phase"]=="integration":
        integration.configure(root,active.name,state,remove=True)
        journal["phase"]="entry"
        atomic(root/STATE,state)
    if journal["phase"]!="entry": raise ValueError("Invalid removal stage")
    # Only discard the original pointer. Preserve a customized data location for recovery.
    storage=root/"storage.json"
    if storage.is_file() and storage.resolve()==storage and state.get("storage_hash")==sha256(storage.read_bytes()).hexdigest():
        storage.unlink()
    (root/POINTER).unlink(missing_ok=True)
    try: (root/"versions").rmdir()
    except OSError: pass
    exe=root/"corig.exe"
    if os.path.lexists(exe):
        if not updates.intact(root,{"corig.exe":journal["host"]}): raise ValueError("Changed entry")
        image=root.with_name(".corig-"+uuid4().hex+".exe")
        exe.rename(image)
        try: delayed_remove(image)
        except OSError:
            image.rename(exe)
            raise
    (root/STATE).unlink()
    try: root.rmdir()
    except OSError: pass
    return dict(plan,removed=True,phase="done",completed=journal["completed"],retained=str(root) if root.exists() else None)


def uninstall(root,state,active,options):
    """Use the staged interpreter, never the managed runtime being removed."""
    plan=removal_plan(root,state,active)
    if not options.check and plan["busy"]:
        raise ValueError(integration.strings()["maint_busy"]+", ".join(plan["busy"]) if options.gui else
                         "Close running CoRig applications first: "+", ".join(plan["busy"]))
    if options.gui and not confirm_removal(root,active,options): return dict(plan,cancelled=True)
    if plan["phase"] not in (None,"cleanup") and (options.remove_skills or options.remove_settings):
        raise ValueError("Cleanup already finished. Retry without optional cleanup flags.")
    plan["cleanup"]=optional_cleanup(root,state,active,options)
    if options.remove_skills: plan["keep"].remove("skills")
    if options.remove_settings:
        plan["keep"].remove("settings")
        plan["keep"].remove("cache")
    if options.check: return plan
    # Recheck after the potentially long confirmation. Leave the active runtime until last.
    if removal_plan(root,state,active)["busy"]: raise ValueError("Close running CoRig applications first")
    if not plan["interrupted"]:
        host=manifest(active,state["public"])["parts"]["core"]["files"]["corig.exe"]
        state["removal"]=dict(root=str(root),active=active.name,host=host,phase="cleanup",completed=[])
        atomic(root/STATE,state)
    try:
        return finish_removal(root,state,active,options,plan)
    except (OSError,ValueError,RuntimeError) as error:
        from wire import CliError
        journal=state["removal"]
        hint=f'Close applications and retry uninstall, or use matching Setup.exe --resume-uninstall "{root}"'
        raise CliError("removal_incomplete",f'Uninstall interrupted ({journal["phase"]}): {error}. {hint}',
                       target=str(root),hint=hint,operation="uninstall",
                       details=dict(phase=journal["phase"],completed=journal["completed"],removed=False)) from error


def execute(options,root):
    """Installed lifecycle commands resolve the stable entry, not a project executable."""
    token=os.environ.pop("CORIG_REMOVAL_WAIT","") if options.op=="uninstall" else ""
    notify=getattr(options,"gui",False) or bool(token and os.getenv("CORIG_LAUNCHER"))
    try:
        if options.op=="install":
            result=install(options)
        else:
            with exclusive(root):
                state,active=read_state(root,removing=options.op=="uninstall")
                if token:
                    if token!=removal_identity(root): raise ValueError("Installation changed; confirm again")
                    # The native launcher is releasing its version lease. Never signal another host.
                    deadline=time.monotonic()+12
                    while pinned(active) and time.monotonic()<deadline: time.sleep(.1)
                if options.op=="update":
                    result=upgrade(root,state,active,options=options)
                else:
                    result=uninstall(root,state,active,options)
        if notify and not result.get("cancelled"):
            integration.dialog(integration.strings()["setup_done"])
        return result
    except Exception as error:
        if notify: integration.dialog(str(error),16)
        raise
