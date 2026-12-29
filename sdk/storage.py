"""CoRig-owned storage only. No changes to the environment of other applications."""
import json
import os
from pathlib import Path
import shutil
import tempfile


KIT=Path(__file__).resolve().parents[1]
HOME=KIT.parent.parent if KIT.parent.name=="versions" else KIT
SETTINGS=HOME/"storage.json"
LEGACY=Path(os.environ["LOCALAPPDATA"])/"CoRig"
OLD={"data":LEGACY,"config":LEGACY/"prototype","cache":LEGACY/"prototype",
     "logs":LEGACY/"prototype","resources":LEGACY/"prototype/resources",
     "temp":Path(os.getenv("TEMP",str(LEGACY/"temp"))),"recordings":LEGACY/"recordings","views":LEGACY/"views"}
AREAS=tuple(k for k in OLD if k!="data")


def paths(spec):
    """A path override is a parent directory, never a license to purge its contents."""
    data=Path(spec["data"]).expanduser().absolute()
    return {"data":data,**{k:Path(spec.get(k,data/k)).absolute() for k in AREAS}}


def config():
    if os.getenv("CORIG_DATA"): return {"data":os.environ["CORIG_DATA"]}
    if SETTINGS.is_file(): return json.loads(SETTINGS.read_text("utf8"))
    if (KIT/".portable").exists(): return {"data":str(KIT/"data")}
    return {}


SPEC=config()
DIR=paths(SPEC) if SPEC else OLD
if SPEC:
    temp=DIR["temp"]
    temp.mkdir(parents=True,exist_ok=True)
    tempfile.tempdir=str(temp)


# Bound once per worker, before importing the project. Tool sessions and caches stay in DIR.
APP_FOLDERS = None
APP_AREAS = ("data", "recordings", "exports", "config", "logs", "cache", "temp")


def application_folders(script, config):
    """Resolve live outputs without creating them or writing into a locked program tree."""
    # Shipped examples belong to the signed toolkit. Copies outside it are ordinary projects.
    if script.is_relative_to(KIT/"builtin") or script.is_relative_to(KIT/"examples"):
        return None
    root = script.parent
    locked = (root/"corig.lock").is_file()
    if locked:
        root = KIT if script == KIT/"app/main.py" else root.with_name(root.name+".work")
    overrides = config.get("storage", {})
    if not isinstance(overrides, dict) or overrides.keys()-set(APP_AREAS):
        raise ValueError("Expected [storage] with keys: "+", ".join(APP_AREAS))

    def location(area, default):
        if area not in overrides:
            return default
        value = overrides[area]
        if not isinstance(value, str) or not value.strip() or value.strip()!=value:
            raise ValueError(f"Invalid storage.{area}: expected a non-empty directory path")
        path = Path(value)
        if path.anchor and not path.is_absolute():
            raise ValueError(f"Invalid storage.{area}: {value}")
        return (root/path).resolve()

    data = location("data", root/"data")
    cache = location("cache", root/".cache")
    folders = dict(data=data, cache=cache, recordings=location("recordings", data/"recordings"),
                   exports=location("exports", data/"exports"), config=location("config", root/"config"),
                   logs=location("logs", root/"logs"), temp=location("temp", cache/"temp"))
    if locked and any(path.resolve().is_relative_to(script.parent) for path in folders.values()):
        raise ValueError(f"Keep application storage outside the locked bundle: {script.parent}")
    return folders


def app_scope(entry, key=None):
    """Keep the pre-project-storage identity for discovery and explicit namespaces."""
    from hashlib import sha256
    identity = key or str(Path(entry).resolve()).casefold()
    return sha256(identity.encode()).hexdigest()[:24]


def app_path(area, *, key=None, offline_id=None):
    """Use project storage in workers; retain the standalone SDK namespace without a project."""
    import sys
    if area not in APP_AREAS:
        raise ValueError("Unknown storage area: use "+", ".join(APP_AREAS)+"; append subfolders to the returned Path")
    if offline_id or key or APP_FOLDERS is None:
        scope = app_scope(sys.argv[0], key)
    if offline_id:
        folder = DIR["temp"]/"offline"/scope/offline_id/area
    elif APP_FOLDERS is None:
        folder = DIR.get(area, DIR["data"]/"exports")/"apps"/scope
    else:
        folder = APP_FOLDERS[area]
        if key:
            folder = folder/"apps"/scope
    folder.mkdir(parents=True, exist_ok=True)
    return folder


def add_options(parser):
    for name in ("data",*AREAS):
        parser.add_argument("--"+name,type=Path,**({"nargs":"?","const":Path(".")} if name=="cache" else {}))


def commands(cmds):
    p=cmds.add_parser("storage",help="Inspect, set or copy managed data and clean idle caches")
    p.add_argument("operation",choices=("status","set","migrate","clean"),default="status",nargs="?")
    add_options(p)
    p.add_argument("--legacy",action="store_true",help="Import recognized Beta 2 folders")
    p.add_argument("--project",type=Path,help="Find or copy legacy data belonging to this project (status/migrate only)")
    p.add_argument("--key",help="Select a previous explicit App.path key in place of the entry identity")
    p.add_argument("--recording",help="Select just one CSV filename from shared legacy recordings")



def files(folder, *, strict=False):
    """Never traverse a directory link. Explicit imports must not silently skip files."""
    def fail(error):
        raise error
    if not folder.is_dir(): return
    for base, dirs, names in folder.walk(on_error=fail if strict else None):
        if strict:
            for name in dirs + names:
                item = base/name
                if item.is_symlink() or item.is_junction() or item.resolve(strict=True) != item:
                    raise ValueError(f"Linked source in project data: {item}")
        dirs[:]=[n for n in dirs if (base/n).resolve()==base/n]
        for name in names:
            item=base/name
            if item.is_file() and item.resolve()==item: yield item


def report():
    return {k:dict(path=str(v),bytes=sum(p.stat().st_size for p in files(v))) for k,v in DIR.items() if k!="data"}|{"data":str(DIR["data"])}


def configure(values,migrate=False,legacy=False):
    """Copy first, verify, switch last. Never overwrite a conflicting user file."""
    from lifecycle import atomic
    if os.getenv("CORIG_DATA"): raise ValueError("CORIG_DATA overrides persistent preferences")
    if not values and not legacy: raise ValueError("Specify a storage location")
    spec={**SPEC,**{k:str(Path(v).absolute()) for k,v in values.items()}}
    if not spec.get("data"): raise ValueError("Choose --data first")
    new=paths(spec)
    if not (HOME/"installation.json").is_file() and not (KIT/".portable").is_file():
        raise ValueError("Use an installed or extracted toolkit to persist storage preferences")
    for path in new.values():
        if not path.name or path.resolve()!=path or (HOME/"versions") in path.parents or path==HOME:
            raise ValueError("Choose an ordinary dedicated folder outside versions")
        path.mkdir(parents=True,exist_ok=True)
        with tempfile.TemporaryFile(dir=path): pass
    old=OLD if legacy else DIR
    if migrate and not legacy and any((old["config"]/"sessions").glob("?"*16)):
        raise ValueError("Close running sessions before switching storage")
    copied=0
    if migrate:
        for area in ("config","resources","views","recordings","logs"):
            src,dst=old[area],new[area]
            if src==dst: continue
            if dst.is_relative_to(src) or src.is_relative_to(dst): raise ValueError("Overlapping migration folders")
            for item in files(src):
                rel=item.relative_to(src)
                if rel.parts[0] in ("sessions","browser","instruments-cache","icons","resources"): continue
                if (area=="logs")!=(item.suffix==".log") or (legacy and area=="logs"): continue
                target=dst/rel
                if target.resolve()!=target: raise ValueError("Linked migration target")
                target.parent.mkdir(parents=True,exist_ok=True)
                if not target.exists():
                    with item.open("rb") as a,target.open("xb") as b: shutil.copyfileobj(a,b)
                    copied+=1
                import filecmp
                if not filecmp.cmp(item,target,shallow=False): raise ValueError(f"Storage conflict: {target}")
    atomic(SETTINGS,spec)
    return dict(paths=spec,copied=copied,originals="retained")


def project_data(o):
    """Plan a project-scoped import. No guessing ownership of unscoped recordings."""
    import catalog
    import filecmp
    if o.operation not in ("status", "migrate") or o.legacy or any(getattr(o,k) for k in ("data", *AREAS)):
        raise ValueError("Use --project with status or migrate, separate from toolkit storage options")
    if o.key == "" or o.recording is not None and o.key is not None:
        raise ValueError("Choose a nonempty --key or one --recording, not both")
    entry = catalog.project_entry(o.project)
    config = catalog.project_settings(entry.parent)
    folders = application_folders(entry, config)
    if not folders or entry.with_name("corig.lock").exists():
        raise ValueError("Choose an editable project for data migration")
    for name, value in config.get("storage", {}).items():
        if Path(os.path.abspath(entry.parent/value)) != folders[name]:
            raise ValueError(f"Linked migration target: {entry.parent/value}")
    scope = app_scope(entry, o.key)
    shared = DIR["recordings"]
    plan, areas = {}, {}
    if o.recording is not None:
        name = o.recording
        if Path(name).name != name or os.path.isreserved(name) or Path(name).suffix.lower() != ".csv":
            raise ValueError("Choose one CSV filename from the shared recordings directory")
        source = shared/name
        if not source.is_file() or source.resolve()!=source:
            raise ValueError(f"Expected an ordinary recording: {source}")
        plan[folders["recordings"]/name] = source
    else:
        for area in ("data", "config", "recordings", "logs"):
            old = DIR[area]/"apps"/scope
            new = folders[area]/"apps"/scope if o.key else folders[area]
            if old.resolve()!=old or old.exists() and not old.is_dir():
                raise ValueError(f"Expected an ordinary legacy directory: {old}")
            areas[area] = dict(source=str(old), target=str(new), files=0)
            if not old.exists(): continue
            for item in files(old, strict=True):
                target = new/item.relative_to(old)
                if target in plan: raise ValueError(f"Multiple legacy files target {target}")
                plan[target] = item
                areas[area]["files"] += 1
    report = dict(entry=str(entry), areas=areas, shared_recordings=str(shared), files=len(plan),
                  copied=0, originals="retained")
    if o.recording is not None:
        report.update(source=str(source), target=str(next(iter(plan))))
    if o.operation == "status": return report
    sessions = DIR["config"]/"sessions"
    if any(p.is_file() for p in sessions.glob("**/"+"?"*16)):
        raise ValueError("Close running sessions before migrating project data")
    # Reject conflicts across the whole plan before creating anything. Never merge other projects.
    pending = {}
    roots = [shared, *(DIR[k]/"apps" for k in ("data","config","recordings","logs"))]
    for target, source in plan.items():
        if (target.resolve()!=target or any(target.is_relative_to(root) for root in roots) or
                any(parent in plan or parent.exists() and not parent.is_dir() for parent in target.parents)):
            raise ValueError(f"Linked or overlapping migration target: {target}")
        if os.path.lexists(target):
            if not target.is_file() or not filecmp.cmp(source,target,shallow=False):
                raise ValueError(f"Storage conflict: {target}")
        else:
            pending[target] = source
    for target, source in pending.items():
        if source.resolve(strict=True)!=source: raise ValueError(f"Linked source in project data: {source}")
        target.parent.mkdir(parents=True,exist_ok=True)
        if target.parent.resolve()!=target.parent: raise ValueError(f"Linked migration target: {target}")
        # Stage beside each destination so a failed copy cannot leave a truncated user file.
        with tempfile.TemporaryDirectory(dir=target.parent) as temp:
            stage = Path(temp)/"data"
            shutil.copyfile(source, stage)
            if not filecmp.cmp(source,stage,shallow=False):
                raise OSError(f"Migration verification failed: {target}")
            stage.rename(target)  # Windows: never replace an existing destination.
            report["copied"] += 1
    return report


def execute(o):
    if getattr(o,"project",None) is not None: return project_data(o)
    if getattr(o,"key",None) is not None or getattr(o,"recording",None) is not None:
        raise ValueError("Specify --project for legacy application data")
    if o.operation=="status": return report()
    if o.operation=="clean":
        if any((DIR["config"]/"sessions").glob("?"*16)): raise ValueError("Close applications first")
        if not SPEC: raise ValueError("Migrate legacy data before cleaning")
        count=0
        for name in ("browser","instruments-cache","icons","reviews"):
            folder=DIR["cache"]/name
            marker=folder/".corig-cache"
            if folder.resolve()==folder and marker.is_file() and marker.read_text()=="CoRig":
                for item in files(folder):
                    if item!=marker:
                        item.unlink()
                        count+=1
        # Managed verification snapshots are cleaned per project under the
        # store lock (never through the generic file sweep above, which
        # knows nothing about in-use snapshots or unfinished reservations).
        # Cleanup reaps only snapshots beyond each project's retained
        # newest eight; it never purges the retained snapshots.
        # Only a marked, non-linked verification cache is adopted, and only
        # real per-project identity directories inside it are visited.
        verification=0
        folder=DIR["cache"]/"verification"
        marker=folder/".corig-cache"
        if folder.resolve()==folder and marker.is_file() and marker.read_text()=="CoRig":
            from verification import store
            for root in folder.iterdir():
                if len(root.name)!=64 or any(ch not in "0123456789abcdef" for ch in root.name):continue
                if root.resolve()!=root or not root.is_dir():continue
                verification+=store.clean(root)
        return dict(removed=count,verification=verification)
    if o.cache==Path("."): raise ValueError("Specify a dedicated cache directory")
    return configure({k:getattr(o,k) for k in ("data",*AREAS) if getattr(o,k)},o.operation=="migrate",o.legacy)


def cache(name):
    """Only mark a fresh directory. Never adopt an existing directory for cleanup."""
    folder=DIR["cache"]/name
    if SPEC and not folder.exists():
        folder.mkdir(parents=True,exist_ok=True)
        (folder/".corig-cache").write_text("CoRig")
    return folder
