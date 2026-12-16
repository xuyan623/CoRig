"""Install only the bundled app authoring skill. Preserve local edits and legacy skills."""
from hashlib import sha256
from pathlib import Path
import os
import shutil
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


def manage(operation, dest=None):
    """Use a dedicated subdirectory. Only replace a verified, unmodified installation."""
    folder = (dest or Path.home()/".agents"/"skills").resolve()/NAME
    if not (SOURCE/"SKILL.md").is_file():
        raise ValueError("Missing bundled skill")
    if operation=="path":
        return dict(path=str(SOURCE))
    version = fingerprint(SOURCE)
    state = "missing"
    if os.path.lexists(folder):
        state = "modified"
        if folder.resolve()==folder and not folder.is_symlink() and (folder/MARKER).is_file() and not (folder/MARKER).is_symlink():
            actual = fingerprint(folder)
            if (folder/MARKER).read_text("ascii")==actual:
                state = "current" if actual==version else "outdated"
    if operation in ("install","update") and state!="current":
        if state=="modified" or (operation=="install" and state=="outdated"):
            raise ValueError(f"Preserving existing skill: {folder} ({state})")
        folder.parent.mkdir(parents=True,exist_ok=True)
        with TemporaryDirectory(dir=folder.parent) as tmp:
            ready = Path(tmp)/"new"
            shutil.copytree(SOURCE,ready)
            (ready/MARKER).write_text(version,"ascii")
            backup = Path(tmp)/"previous"
            if state=="outdated":
                folder.rename(backup)
            try:
                ready.rename(folder)
            except OSError:
                if backup.exists():
                    backup.rename(folder)
                raise
        state = "current"
    return dict(name=NAME,status=state,path=str(folder),source=str(SOURCE))
