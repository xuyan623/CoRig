"""Maintain the checked release artifacts and the local build cache."""
from hashlib import sha256
from pathlib import Path
import ctypes
import json
import os
import re
import shutil
import subprocess
import sys
from contextlib import contextmanager
from tempfile import mkdtemp
import time
import tomllib
from zipfile import ZipFile, ZIP_DEFLATED

ROOT = Path(__file__).resolve().parents[1]
BUILD = ROOT/"build"
DIST = ROOT/"dist"
sys.path.insert(0, str(ROOT/"sdk"))
import catalog
import release
import installer
from web.view import bundle as bundle_view, launcher_html

OUTPUTS = {"CoRig",installer.CHECKSUMS,*installer.ASSETS}
LEGACY_OUTPUTS = {"CoRig", "CoRig.zip", "CoRig-resources.zip", "SignalDesk.zip", "SignalDesk-project.zip"}
RECEIPT = ".release.toml"


def ordinary(path, parent):
    """Only operate on direct children. Reject alternate targets and reparse points."""
    if path.parent!=parent or parent.resolve()!=parent or path.resolve()!=path or path.is_junction() or path.is_symlink():
        raise ValueError(f"Unsafe generated path: {path}")


def remove_tree(folder, parent):
    ordinary(folder,parent)
    if folder.exists():
        if not folder.is_dir() or any(p.is_symlink() or p.is_junction() for p in folder.rglob("*")):
            raise ValueError(f"Unmanaged tree: {folder}")
        shutil.rmtree(folder)


@contextmanager
def scratch(prefix):
    """WebView2 may release its profile lock after the last host exits."""
    tmp = BUILD/"tmp"
    tmp.mkdir(parents=True,exist_ok=True)
    if tmp.resolve()!=tmp:
        raise ValueError("Linked build scratch folder")
    work = Path(mkdtemp(dir=tmp,prefix=prefix))
    try:
        yield work
    finally:
        for delay in (0,.2,.5,1,2,3):
            time.sleep(delay)
            try:
                remove_tree(work,tmp)
                break
            except OSError as exc:
                if delay==3 or exc.winerror not in (2,3,5,32,145):
                    raise


def archive(source, target):
    with ZipFile(target,"x",ZIP_DEFLATED,compresslevel=3) as z:
        for path in sorted(source.rglob("*")):
            if path.is_file():
                z.write(path,path.relative_to(source.parent))


def verify_distribution(folder, *, previous=False):
    """Changes to a local kit or any ZIP prevent automated replacement."""
    ordinary(folder,folder.parent)
    names = {p.name for p in folder.iterdir()}
    outputs = OUTPUTS
    if previous and names==LEGACY_OUTPUTS|{RECEIPT}:
        outputs = LEGACY_OUTPUTS
    elif previous and (folder/"CoRig/VERSION").is_file():
        old = (folder/"CoRig/VERSION").read_text("ascii").strip()
        if not re.fullmatch(r"[0-9]+[.][0-9]+[.][0-9]+(?:-[a-z]+[.][0-9]+)?",old):
            raise ValueError("Unexpected previous release version")
        outputs = {name.replace(installer.VERSION,old) for name in OUTPUTS}
        # Pre-receipt builds: only accept the original inventory when replacing an intact old dist.
        if "setup.json" not in names and "setup.json" not in tomllib.loads((folder/RECEIPT).read_text("utf8")):
            outputs.discard("setup.json")
        # Beta 1/2 distributions predate component archives. Retire this branch after migration.
        if old in ("1.0.0-beta.1","1.0.0-beta.2"):
            outputs.difference_update(installer.UPDATES)
    if names!=outputs|{RECEIPT}:
        raise ValueError(f"Unexpected or missing outputs in {folder}: {names ^ (outputs|{RECEIPT})}")
    for path in folder.iterdir():
        ordinary(path,folder)
    hashes = tomllib.loads((folder/RECEIPT).read_text("utf8"))
    for name in sorted(outputs):
        path = folder/name
        digest = catalog.fingerprint(path) if name=="CoRig" else sha256(path.read_bytes()).hexdigest()
        if hashes.get(name)!=digest:
            raise ValueError(f"Changed distribution file or directory: {path}")


    if outputs==OUTPUTS:
        expected = "".join(f"{hashes[name]}  {name}\n" for name in installer.ASSETS)
        if (folder/installer.CHECKSUMS).read_text("ascii")!=expected:
            raise ValueError("Release checksum list mismatch")


def inspect_exe(exe):
    import struct
    import win32api
    if ctypes.windll.shell32.ExtractIconExW(str(exe),-1,None,None,0)<1:
        raise ValueError(f"No executable icon: {exe}")
    version=win32api.GetFileVersionInfo(str(exe),r"\StringFileInfo\040904B0\ProductVersion")
    if not version:
        raise ValueError(f"No application version: {exe}")
    library=win32api.LoadLibraryEx(str(exe),0,2)
    try:
        group=win32api.LoadResource(library,14,1)
        count=struct.unpack_from("<H",group,4)[0]
        if {group[6+i*14] or 256 for i in range(count)}!={16,24,32,48,64,128,256}:
            raise ValueError(f"Missing icon sizes: {exe}")
        return sha256(win32api.LoadResource(library,3,6)).digest()
    finally:
        win32api.FreeLibrary(library)


def smoke(kit, work, package=None):
    """Run only shipped examples with isolated settings and no hardware connection."""
    env = dict(os.environ, LOCALAPPDATA=str(work/"profile"), PATH=os.environ["SystemRoot"]+"/System32")
    exe = kit/"corig.exe"
    examples_before = catalog.fingerprint(kit/"examples")
    # Built-in tools are separate scripts and are not imported by the SDK contract inventory.
    for source in (kit/"builtin").rglob("*.py"):
        compile(source.read_bytes(),str(source),"exec")

    def call(*args, binary=exe):
        result = subprocess.run([binary,*args],cwd=work,env=env,capture_output=True,timeout=50)
        if result.returncode:
            raise ValueError(result.stderr.decode("utf8","replace"))
        return json.loads(result.stdout)

    if subprocess.check_output([exe,"--version"],env=env).decode().strip()!="CoRig "+installer.VERSION:
        raise ValueError("Kit version differs from VERSION")
    tool_icon=inspect_exe(exe)
    plain=work/"Default"
    call("build", kit/"examples/controls/main.py", "--output",plain)
    default_icon=inspect_exe(plain/"corig.exe")
    cases = [(exe, ("run",kit/"examples"/name), name) for name in ("controls","signal_desk")]
    cases.append((exe,("launcher",),"launcher"))
    if package:
        with ZipFile(package) as z:
            z.extractall(work)
        product = work/"SignalDesk/SignalDesk.exe"
        if len({tool_icon,default_icon,inspect_exe(product)})!=3:
            raise ValueError("Expected distinct tool, default and project icons")
        cases.append((product,(),"portable"))
    for binary,args,label in cases:
        state = call(*args,"--hidden",binary=binary)
        app = state["app"]
        try:
            if label in ("signal_desk","portable"):
                call("call","replay.click","--app",app,binary=binary)
                if not call("status","tape.cursor","--app",app,binary=binary)["tape.cursor"]:
                    raise ValueError("No replay data")
            image = call("capture","--output",work/(label+".png"),"--app",app,binary=binary)
            if image["shows"] or image["activations"] or image["visible"]:
                raise ValueError("Unexpected visible window")
        finally:
            call("stop","--app",app,binary=binary)
    if examples_before != catalog.fingerprint(kit/"examples"):
        raise ValueError("Launching a shipped example changed the toolkit")


def publish(directory):
    """Stage on the same volume. Replacement is restricted to unchanged managed outputs."""
    check_public_sources()
    directory=directory.absolute()
    if (BUILD/"deps/launcher.html").read_bytes() != launcher_html().encode("utf8"):
        raise ValueError("Rebuild after changing the launcher or brand SVGs")
    if directory!=DIST and directory.exists():
        raise ValueError("Choose a new staging directory")
    if directory.exists():
        verify_distribution(directory,previous=True)
    directory.parent.mkdir(parents=True,exist_ok=True)
    ordinary(directory,directory.parent)
    tmp = BUILD/"tmp"
    tmp.mkdir(exist_ok=True,parents=True)
    with scratch("release-") as work:
        stage = work/"dist"
        kit = stage/"CoRig"
        key = installer.signing_key()
        release.publish(kit,None)
        # Static facts belong to this exact signed kit. Never cache user resource lists.
        from argparse import Namespace
        import authoring
        from contracts.discovery import example_for
        import json as codec
        api=kit/"api"
        api.mkdir()
        # The host loads the signed, version-matched renderer, never project scripts.
        (kit/"web/corig.mjs").write_bytes(bundle_view().encode("utf8"))
        def store(name,**args):
            row=authoring.execute(Namespace(**args),None,None,None)
            (api/(name+".json")).write_text(codec.dumps(row),"ascii")
            return row
        store("capabilities",op="capabilities")
        for name in store("catalog",op="ui",action="catalog"):
            row=store("ui-"+name,op="ui",action="describe",target=name)
            recipe=example_for("ui",row)
            if not recipe:continue
            (api/("guide-"+name+".json")).write_text(codec.dumps(dict(row,guide=recipe,guide_kind="recipe")),"ascii")
        from public_docs import example
        example(work,kit=kit)
        (kit/"update.pub").write_text(installer.public(key),"ascii")
        installer.components(kit,stage,key)
        shutil.copyfile(stage/"update.json",kit/"update.json")
        archive(kit,stage/installer.PORTABLE)
        with ZipFile(stage/installer.PORTABLE,"a") as portable:
            portable.writestr("CoRig/.portable","relative data root")
        extra = work/"CoRig-resources"
        collection = ROOT/"extensions"
        for manifest in sorted(collection.glob("*/resource.toml")):
            source = manifest.parent
            ordinary(source,collection)
            info = catalog.metadata(source)
            if info["id"]!=source.name:
                raise ValueError(f"Resource ID mismatch: {source}")
            catalog.copy_package(source, info, extra/source.name, True)
        if not (extra/"csv_replay/resource.toml").is_file():
            raise ValueError(f"Missing replay dependency in {collection}")
        archive(extra,stage/installer.EXTRAS)
        project = work/"SignalDesk-project"
        catalog.bundle(kit/"examples/signal_desk",project,editable=True)
        # Rebuild from the distributed kit and editable source, without installed resources.
        result = subprocess.run([kit/"corig.exe","build",project,"--portable","--zip","--output",work/"SignalDesk"],
            cwd=work,env=dict(os.environ,LOCALAPPDATA=str(work/"author"),PATH=os.environ["SystemRoot"]+"/System32"),
            capture_output=True,timeout=90)
        if result.returncode:
            raise ValueError(result.stderr.decode("utf8","replace"))
        smoke(kit,work,work/"SignalDesk.zip")
        installer.create(work,stage)
        installer.sign_setup(stage,key)
        hashes = {"CoRig":catalog.fingerprint(kit)}
        for name in installer.ASSETS:
            item = stage/name
            if item.suffix==".zip":
                with ZipFile(item) as z:
                    if not z.namelist() or z.testzip():
                        raise ValueError(f"Invalid archive: {item}")
            hashes[name] = sha256(item.read_bytes()).hexdigest()
        sums = stage/installer.CHECKSUMS
        sums.write_text("".join(f"{hashes[n]}  {n}\n" for n in installer.ASSETS),"ascii",newline="\n")
        hashes[sums.name] = sha256(sums.read_bytes()).hexdigest()
        (stage/RECEIPT).write_text("".join(f'"{n}" = "{h}"\n' for n,h in hashes.items()),"utf8")
        verify_distribution(stage)
        if directory.exists():
            verify_distribution(directory,previous=True)
            directory.rename(work/"previous")
        try:
            stage.rename(directory)
        except OSError:
            previous=work/"previous"
            if previous.exists():
                try:
                    previous.rename(directory)
                except OSError:
                    previous.rename(tmp/("recovery-"+work.name))
                    raise
            raise
    print(f"Published {directory}")


def check_public_sources():
    """Check the public link graph without depending on ignored local files."""
    from knowledge import check_outputs, compile_model
    check_outputs(*compile_model())
    from public_docs import private, check_public
    check_public()
    for file in [*ROOT.glob("*.md"),*(ROOT/"docs").rglob("*.md")]:
        if private(file.relative_to(ROOT).as_posix()):
            continue
        content=file.read_text("utf8")
        if content.count(chr(96)*3)%2:
            raise ValueError(f"Unclosed example in {file}")
        for link in re.findall(r"\]\(([^)]+)\)",content):
            if "://" in link:
                continue
            target,_,anchor=link.partition("#")
            path=file.parent/target if target else file
            resolved = path.resolve()
            if not resolved.is_relative_to(ROOT) or private(resolved.relative_to(ROOT).as_posix()):
                raise ValueError(f"{file}: non-public link {link}")
            if not path.exists():
                raise ValueError(f"{file}: broken link {link}")
            if anchor:
                titles=re.findall("^#+ (.+)$",path.read_text("utf8"),re.M)
                if anchor not in [re.sub(r"[^\w\s-]","",s).lower().replace(" ","-") for s in titles]:
                    raise ValueError(f"{file}: missing heading {anchor}")


def check_docs():
    check_public_sources()
    import languages
    for base in [ROOT,*(ROOT/"resources").iterdir(),*(ROOT/"examples").iterdir()]:
        if not (base/"locales").exists():
            continue
        def keys(locale):
            path = base/"locales"/(locale+".toml")
            return languages._load(path,path.stat().st_mtime_ns)
        en,zh=keys("en-US"),keys("zh-CN")
        if en.keys()!=zh.keys() or not all(en.values()) or not all(zh.values()):
            raise ValueError(f"Language mismatch in {base}: {en.keys() ^ zh.keys()}")
    if {p.name for p in (ROOT/"examples").iterdir() if p.is_dir()}!={"controls","signal_desk"}:
        raise ValueError("Review the official example set")
    help_text = subprocess.check_output([DIST/"CoRig/corig.exe","--help"],timeout=15).decode()
    commands=set(re.search(r"\{([a-z,-]+)\}",help_text)[1].split(","))
    for file in (ROOT/"README.md",ROOT/"docs/USAGE.md",ROOT/"docs/design/DELIVERY.md"):
        for command in set(re.findall(r'(?:& \$c |' + chr(96) + r'corig(?:\.exe)? )([a-z][a-z-]*)\b',file.read_text("utf8"))):
            if command not in commands:
                raise ValueError(f"{file}: unknown command {command}")
    if (DIST/"CoRig/web/corig.mjs").read_bytes() != bundle_view().encode("utf8"):
        raise ValueError("Rebuild release after changing the embedded view")
    for folder in ("sdk","web","locales","themes","resources","builtin","examples","skills"):
        for path in (ROOT/folder).rglob("*"):
            if path.is_file() and "__pycache__" not in path.parts and path.suffix!=".pyc" and path.name!="AGENTS.md" and ".agent" not in path.parts:
                expected = launcher_html().encode("utf8") if path == ROOT/"web/launcher.html" else path.read_bytes()
                if expected!=(DIST/"CoRig"/path.relative_to(ROOT)).read_bytes():
                    raise ValueError(f"Rebuild release after changing {path}")
    for source in (ROOT/"VERSION", ROOT/"LICENSE", ROOT/"licenses/THIRD_PARTY_NOTICES.md"):
        if source.read_bytes()!=(DIST/"CoRig"/source.name).read_bytes():
            raise ValueError(f"Outdated kit metadata: {source.name}")
    with ZipFile(DIST/installer.EXTRAS) as archive:
        for entry in archive.namelist():
            if archive.read(entry)!=(ROOT/"extensions"/entry.partition("/")[2]).read_bytes():
                raise ValueError(f"Outdated extension: {entry}")
    for source,target in (("USAGE.md","README.md"),("INSTRUMENTS.md","INSTRUMENTS.md")):
        if (ROOT/"docs"/source).read_bytes()!=(DIST/"CoRig"/target).read_bytes():
            raise ValueError(f"Outdated kit documentation: {source}")


def sizes():
    for folder in (BUILD,DIST):
        if folder.is_dir():
            total=sum(f.stat().st_size for f in folder.rglob("*") if f.is_file())
            print(f"{folder.name}: {total/2**20:.1f} MiB")
    for folder in (BUILD/"tmp",BUILD/"verification"):
        if folder.exists():
            total=sum(f.stat().st_size for f in folder.rglob("*") if f.is_file())
            print(f"{folder.name}: {total/2**20:.1f} MiB")
            if total>128*2**20:
                print(f"Review retained materials: {folder}",file=sys.stderr)


def clean(all_caches=False):
    """Only remove known build outputs. Keep published packages and retained evidence."""
    outputs = [BUILD/name for name in ("host","instruments","runtime")]
    if all_caches:
        outputs.extend(BUILD/"deps"/n for n in ("webview","portable","web8","branding"))
    for path in outputs:
        ordinary(path,path.parent)
        if path.is_dir() and any(p.name.casefold() in ("corig.toml","corig.lock","corig.source.lock",".git")
                                 for p in path.rglob("*")):
            raise ValueError(f"Refusing to remove project material under {path}")
    for path in outputs:
        remove_tree(path,path.parent)
    tmp=BUILD/"tmp"
    if tmp.is_dir():
        for path in tmp.glob("test-*-*"):
            marker=path/".test-pid"
            if marker.is_file() and marker.read_text("ascii").isdigit():
                pid=int(marker.read_text("ascii"))
                handle=ctypes.windll.kernel32.OpenProcess(0x1000,False,pid)
                if handle:
                    ctypes.windll.kernel32.CloseHandle(handle)
                elif ctypes.windll.kernel32.GetLastError()==87:
                    remove_tree(path,tmp)
    deps=BUILD/"deps"
    if deps.exists():
        for name in ("webview.zip","corig.ico","application.ico","launcher.html"):
            ordinary(deps/name,deps)
            if all_caches or name != "webview.zip":
                (deps/name).unlink(missing_ok=True)
    sizes()


if __name__=="__main__":
    task=sys.argv[1]
    if task=="release":
        publish(Path(sys.argv[2]) if len(sys.argv)>2 else DIST)
    elif task=="check":
        check_docs()
        verify_distribution(DIST)
        with scratch("check-") as temp:
            from public_docs import example
            example(temp)
            # Exercise the shipped ZIP after extraction, including its portable
            # runtime and embedded Python, from outside the extracted toolkit.
            with ZipFile(DIST/installer.PORTABLE) as archive_file:
                archive_file.extractall(temp/"portable")
            smoke(temp/"portable/CoRig",Path(temp))
            # Exercise documented actions against this extraction, never a developer installation.
            subprocess.run([sys.executable, "-B", ROOT/"tests/knowledge.py", temp/"portable/CoRig"],
                           cwd=ROOT, check=True)
        sizes()
        print("Documentation, locales, distribution and extracted portable hidden launches passed.")
    elif task=="size":
        sizes()
    elif task in ("clean","clean-all"):
        clean(task=="clean-all")
    else:
        raise ValueError(task)
