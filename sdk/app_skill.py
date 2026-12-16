"""Install only the bundled app authoring skill. Preserve local edits and legacy skills."""
from hashlib import sha256
from pathlib import Path
import os
import shutil
import time
from tempfile import TemporaryDirectory

NAME = "corig-app"
SOURCE = Path(__file__).resolve().parents[1]/"skills"/NAME
MARKER = ".corig-sha256"


def fingerprint(folder: Path):
    digest = sha256()
    for path in sorted(folder.rglob("*")):
        if path.is_symlink() or getattr(path,"is_junction",lambda:False)():
            raise ValueError("Linked skill content")
        if path.is_file() and path != folder/MARKER:
            digest.update(path.relative_to(folder).as_posix().encode()+b"\0")
            digest.update(sha256(path.read_bytes()).digest())
    return digest.hexdigest()


def move_skill(source,target):
    """Windows may briefly hold a newly scanned folder open after copying it."""
    for attempt in range(21):
        try:
            source.rename(target)
            return
        except PermissionError:
            if attempt==20: raise
            time.sleep(.1)


def install_one(operation, dest=None, *, source=SOURCE, preserve=False,name=NAME):
    """Use a dedicated subdirectory. Only replace a verified, unmodified installation."""
    folder = (dest or Path.home()/".agents"/"skills").resolve()/name
    if not (source/"SKILL.md").is_file():
        raise ValueError("Missing bundled skill")
    if operation=="path":
        return dict(path=str(source))
    version = fingerprint(source)
    state = "missing"
    if os.path.lexists(folder):
        state = "modified"
        if folder.resolve()==folder and not folder.is_symlink() and (folder/MARKER).is_file() and not (folder/MARKER).is_symlink():
            actual = fingerprint(folder)
            if (folder/MARKER).read_text("ascii")==actual:
                state = "current" if actual==version else "outdated"
    if operation in ("install","update") and state!="current":
        if state=="modified" and preserve:
            return dict(name=name,status="preserved",path=str(folder),source=str(source))
        if state=="modified" or (operation=="install" and state=="outdated"):
            raise ValueError(f"Preserving existing skill: {folder} ({state})")
        folder.parent.mkdir(parents=True,exist_ok=True)
        with TemporaryDirectory(dir=folder.parent,delete=False) as tmp:
            ready = Path(tmp)/"new"
            shutil.copytree(source,ready)
            (ready/MARKER).write_text(version,"ascii")
            backup = Path(tmp)/"previous"
            try:
                if state=="outdated":
                    move_skill(folder,backup)
                move_skill(ready,folder)
                if fingerprint(folder)!=version:
                    raise ValueError("Skill content changed during installation")
            except (OSError,ValueError):
                if backup.exists() and not folder.exists():
                    move_skill(backup,folder)
                raise
            finally:
                # If restoration was blocked, leave the only good backup in place.
                if not backup.exists() or (folder.exists() and fingerprint(folder)==version):
                    shutil.rmtree(tmp)
        state = "current"
    return dict(name=name,status=state,path=str(folder),source=str(source))


def manage(operation,dest=None,*,source=SOURCE,preserve=False):
    """Keep one shared guide and install only small discoverable entry files."""
    result=install_one(operation,dest,source=source,preserve=preserve)
    if operation=="path": return result
    branches={}
    for item in sorted((source.parent/"corig/skills").glob("*/SKILL.md")):
        name="corig-"+item.parent.name
        with TemporaryDirectory() as folder:
            path=Path(folder)
            text=item.read_text("utf8").replace("name: "+item.parent.name+"\n","name: "+name+"\n",1)
            text=text.replace("若使用插件，参考 ../../references/workflow.md。","参考 ../corig-app/references/workflow.md。")
            (path/"SKILL.md").write_text(text,"utf8")
            branches[name]=install_one(operation,dest,source=path,name=name,preserve=preserve)["status"]
    if any(v!="current" for v in branches.values()) and result["status"]=="current":
        result["status"]="preserved" if preserve else "outdated"
    return dict(result,branches=branches)


def expose(profile,dest=None):
    """Custom entries are separate from the official bundle and survive upgrades."""
    import profiles
    if not profile or profile in ("app","create","modify","review","deliver",*profiles.BUILTINS):
        raise ValueError("Choose an existing custom profile")
    profiles.resolve(profile)
    name="corig-"+profile
    with TemporaryDirectory() as folder:
        path=Path(folder)
        (path/"SKILL.md").write_text(f"---\nname: {name}\ndescription: 显式使用 {profile} 规格创建 CoRig 工程。\n---\n\n"
            f"按 ../corig-app/SKILL.md 工作，先运行 corig profile resolve {profile}，新建时传递 --profile {profile}。\n","utf8")
        return install_one("install",dest,source=path,name=name)
