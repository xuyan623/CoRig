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


def add_options(parser):
    for name in ("data",*AREAS):
        parser.add_argument("--"+name,type=Path,**({"nargs":"?","const":Path(".")} if name=="cache" else {}))


def commands(cmds):
    p=cmds.add_parser("storage",help="Inspect, set or copy managed data and clean idle caches")
    p.add_argument("operation",choices=("status","set","migrate","clean"),default="status",nargs="?")
    add_options(p)
    p.add_argument("--legacy",action="store_true",help="Import recognized Beta 2 folders")



def files(folder):
    """Do not traverse directory links or copy targets reached through a junction."""
    if not folder.is_dir(): return
    for base,dirs,names in folder.walk():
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


def execute(o):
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
