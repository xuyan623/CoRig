"""Install the same versioned authoring tree for every client. Preserve local edits."""
from hashlib import sha256
from pathlib import Path
import os
import shutil
import time
from tempfile import TemporaryDirectory

NAME = "corig"
OLD_NAME = "corig-app"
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
        try:
            if (folder.resolve()==folder and not folder.is_symlink() and not folder.is_junction()
                    and (folder/MARKER).is_file() and not (folder/MARKER).is_symlink()):
                actual = fingerprint(folder)
                if (folder/MARKER).read_text("ascii")==actual:
                    state = "current" if actual==version else "outdated"
        except (ValueError,OSError,RuntimeError):
            # Malformed receipts and unreadable or linked files cannot authorize replacement.
            state = "modified"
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


# Beta 12 migration: retire only attested, unchanged official folders, never arbitrary corig-* entries.
# Remove the legacy layout path when upgrades and rollback from nine-entry releases are retired.
LEGACY = {
    "corig-create": "ea83d0e3ac2c0a155f0dd9a7978c8281f27e677d98181710faecd23e6d5cb9a2",
    "corig-deliver": "9f99720302ddfac0ea27b0c451397d5639d5607760f40e8df3f2dc97ed04c0e3",
    "corig-modify": "7e2897ea949e0e5ef597d1cb8937e5eb5b90620c3a621b9aa417b91830dbd198",
    "corig-portable": "16c93399b7b5fadf4494d092fa630ee3f5725574b1b1949488f59a53346e9c8e",
    "corig-product": "8d46ffb98e0338e17de4b1249e2ce1c6830cd2404bad7216dbcc22881604d3f2",
    "corig-quick": "a3c721d9bdea4e827573f72851abce62794346bd1ba9411565a308f67b8fa5d2",
    "corig-review": "60b2c491e2402a6e56294378cc49f2371219c03acd30f1c99bcc43b2005fb079",
    "corig-tool": "ce0e57559d6c2c9b637e7ec3713453e780d1350001e36067987620b4725d4f4f",
}


# Published Beta 12 and the pre-rename Beta 13 single-entry candidate.
OLD_ROOTS = {
    "3a6bae08d9a7267b80c287e4535af4dd87688a6ba95a5fc4079d91a78d95301c",
    "804ef3ddbb2e2438165d881321d16e8f485f4eef116e340dc765bbd25346e921",
}


def retire_skill(folder, allowed, apply):
    """Retire only verified trees; links, unknown files and local edits must survive."""
    if not os.path.lexists(folder):
        return None
    try:
        if folder.resolve()!=folder or not folder.is_dir() or folder.is_junction() or folder.is_symlink():
            return "preserved"
        marker=folder/MARKER
        entries=list(folder.rglob("*"))
        if entries:
            if not marker.is_file() or marker.is_symlink(): return "preserved"
            receipt=marker.read_text("ascii")
            if receipt not in allowed or (entries!=[marker] and fingerprint(folder)!=receipt):
                return "preserved"
        if not apply: return "outdated"
        # Never sweep the parent. An unexpected new file makes rmdir fail closed.
        for item in sorted(entries,key=lambda p:len(p.parts),reverse=True):
            if item!=marker:
                if item.is_dir(): item.rmdir()
                else: item.unlink()
        marker.unlink(missing_ok=True)
        folder.rmdir()
    except (ValueError,OSError,RuntimeError):
        return "preserved"
    return None


def manage(operation,dest=None,*,source=SOURCE,preserve=False):
    """One installed entry; keep logical route status for existing CLI callers."""
    routes=source/"references/routes"
    folders={p.parent.name for p in source.parent.glob("*/SKILL.md")}
    legacy=source.name==OLD_NAME and folders=={OLD_NAME,*LEGACY} and not routes.exists()
    if not legacy and (source.name not in (NAME,OLD_NAME) or folders!={source.name} or
                       not (source/"references/workflow.md").is_file() or
                       {"corig-"+p.stem for p in routes.glob("*.md")}!=set(LEGACY)):
        raise ValueError("Incomplete official skill set")
    result=install_one(operation,dest,source=source,name=source.name,preserve=preserve)
    if operation=="path": return result
    target=Path(result["path"])
    branches={}
    remaining={}
    for name in LEGACY:
        if legacy:
            # Rollback uses the original signed layout and its original ownership rules.
            branches[name]=install_one(operation,dest,source=source.parent/name,name=name,preserve=preserve)["status"]
            continue
        rel=Path("references/routes")/(name[6:]+".md")
        page=target/rel
        if not page.is_file() or page.resolve()!=page:
            branches[name]="missing"
        else:
            branches[name]="current" if page.read_bytes()==(source/rel).read_bytes() else "modified"
    # Only retire the previous layout after the complete replacement is usable.
    ready=result["status"]=="current" and all(v=="current" for v in branches.values())
    apply=operation in ("install","update") and ready
    if source.name==NAME:
        obsolete={OLD_NAME:OLD_ROOTS,**{key:{stamp} for key,stamp in LEGACY.items()}}
    else:
        # Rollback must not remove an unrelated same-name skill.
        obsolete={NAME:{fingerprint(SOURCE)}}
    for key,allowed in obsolete.items():
        cleanup=retire_skill(target.parent/key,allowed,apply)
        if cleanup: remaining[key]=cleanup
    if remaining:
        result["legacy"]=remaining
        if result["status"]=="missing" and OLD_NAME in remaining:
            result["status"]="outdated"
    if (remaining or any(v!="current" for v in branches.values())) and result["status"]=="current":
        result["status"]="preserved" if preserve or "preserved" in remaining.values() else "outdated"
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
            f"仅新建。按 [创建规则](../corig/references/routes/create.md) 传入 --profile {profile}，显式覆盖优先。若目录已存在则停止，不覆盖原工程。\n","utf8")
        return install_one("install",dest,source=path,name=name)
