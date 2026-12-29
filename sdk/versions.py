"""Project runtime routing. Immutable historical SDKs stay outside the active API."""
from pathlib import Path
import tempfile

import catalog
import lifecycle as life
import storage
import updates

CURRENT=(storage.KIT/"VERSION").read_text("ascii").strip()
# Sentinel distinguishing "caller already declared the version" from a declared None.
_UNSET=object()


def commands(cmds):
    runtime=cmds.add_parser("runtime",help="Inspect and retain installed project runtimes")
    runtime.add_argument("operation",choices=("list","usage","pin","unpin","fetch","clean","describe","resolve"))
    runtime.add_argument("target",nargs="?")
    runtime.add_argument("--version")
    runtime.add_argument("--source",type=Path)
    migration=cmds.add_parser("migrate",help="Inspect changes or create an independent migrated project")
    migration.add_argument("operation",choices=("inspect","preview","apply"))
    migration.add_argument("entry",type=Path)
    migration.add_argument("--output",type=Path)


def declared(entry):
    """A loose Python file may opt in without creating a project directory."""
    config=catalog.project_settings(entry.parent).get("corig",{})
    version=config.get("runtime")
    if not version:
        for line in entry.read_text("utf-8-sig").splitlines()[:5]:
            if line.startswith("# corig-runtime:"):
                version=line.partition(":")[2].strip()
                break
    if version:
        updates.version(version)
    return version


def resolve(entry,*,version=_UNSET):
    """Resolve pin, declaration and historical-runtime integrity without writing.

    Returns (key, request, selected) where key is the resolved entry path used
    in pin/project records, request is the selected version or None, and
    selected is the historical corig.exe path or None for the current runtime.
    A caller-supplied version skips declared() so desktop can convert only
    declared() TypeErrors to ValueError. Existence of the historical
    executable is deliberately not checked here: launch and desktop checks
    differ on that point and each caller keeps its own rule.
    """
    entry=entry.resolve()
    root=storage.HOME
    if version is _UNSET:
        version=declared(entry)
    if not (root/life.STATE).is_file():
        if version and version!=CURRENT:
            raise ValueError(f"Project requires {version}. Use its portable kit or an installed runtime.")
        return str(entry),None,None
    state,_active=life.read_state(root)
    key=str(entry)
    request=state.get("pins",{}).get(key) or version
    if not request:
        return key,None,None
    if request not in state["versions"]:
        raise ValueError(f"Missing {request}. Run corig runtime fetch {request} or corig migrate preview on the project")
    folder=life.directory(root,request)
    if request!=CURRENT:
        data=life.manifest(folder,state["public"])
        if data["version"]!=request or not all(updates.intact(folder,p["files"]) for p in data["parts"].values()):
            raise ValueError("Historical runtime integrity check failed")
    return key,request,(folder/"corig.exe" if request!=CURRENT else None)


def select(entry, *, local_only=False):
    """Prefer a project pin. Never download, change the active version or run a guessed binary.

    Registration in state["projects"] happens only here, when a runtime is
    actually selected for launch; read-only checks use resolve() instead.
    """
    key,request,selected=resolve(entry)
    if local_only:
        # An embedded host validated this specific kit, not a different Python binary.
        if selected or (not request and (storage.HOME/life.STATE).is_file()
                        and life.read_state(storage.HOME)[1] != storage.KIT):
            raise ValueError("Runtime changed; resolve and verify the selected version before managed launch")
    if not request:
        return None
    root=storage.HOME
    state,_active=life.read_state(root)
    if state.get("projects",{}).get(key)!=request:
        with life.exclusive(root):
            state,_=life.read_state(root)
            if request not in state["versions"]:
                raise ValueError("Runtime changed during launch")
            state.setdefault("projects",{})[key]=request
            life.atomic(root/life.STATE,state)
    return selected


def manage(o):
    if o.operation == "resolve":
        if not o.target:
            raise ValueError("Specify a project to resolve")
        entry = catalog.project_entry(Path(o.target))
        key, request, _ = resolve(entry)
        return dict(entry=key, version=request or CURRENT, pinned=bool(request))
    if o.operation=="describe":
        import inspect
        from corig import App
        from corig.tasks import Job,Session
        from corig.ui import ParameterGrid
        from corig.services import Service
        from corig.series import Series, Selection
        from corig.alarms import Alarms
        from corig import SecondaryWindow
        facts={cls.__name__:{name:str(inspect.signature(fn)) for name,fn in inspect.getmembers(cls,inspect.isfunction)
                if not name.startswith("_")} for cls in (App,Job,Session,Service,ParameterGrid,Series,Selection,Alarms,SecondaryWindow)}
        facts["JobState"]=list(Job(None,None,1,False).state())
        facts["modes"]=["preview","demo","replay","live"]
        return facts
    root=storage.HOME
    if o.operation in ("usage","list"):
        if not (root/life.STATE).is_file():
            return [dict(version=CURRENT,current=True,portable=True)]
        state,active=life.read_state(root)
        result=[]
        for name in state["versions"]:
            path=life.directory(root,name)
            info=dict(version=name,current=path==active,previous=name==state.get("previous"),
                      projects=[k for k,v in state.get("projects",{}).items() if v==name])
            if o.operation=="usage":
                info.update(logical_bytes=sum(p.stat().st_size for p in path.rglob("*") if p.is_file()),
                            in_use=life.pinned(path))
            result.append(info)
        return result
    with life.exclusive(root):
        state,active=life.read_state(root)
        pins=state.setdefault("projects",{})
        if o.operation=="clean":
            before=set(state["versions"])
            life.collect(root,state,{active.name,state.get("previous")})
            return dict(removed=sorted(before-set(state["versions"])))
        if not o.target:
            raise ValueError("Supply a project or runtime version")
        if o.operation=="fetch":
            version=o.target
            dest=life.directory(root,version)
            if dest.exists() and version in state["versions"]:
                if life.check(dest,state["public"])!=version:
                    raise ValueError("Unmanaged runtime")
            else:
                raw=(o.source/"update.json").read_bytes() if o.source else updates.fetch(
                    f"https://github.com/{updates.REPO}/releases/download/v{version}/update.json",4<<20)
                info=updates.verify(raw,state["public"])
                if info["version"]!=version:
                    raise ValueError("Runtime version mismatch")
                old=life.manifest(active,state["public"])
                parts=[name for name,p in info["parts"].items() if
                       p["sha256"]!=old["parts"][name]["sha256"] or not updates.intact(active,p["files"])]
                with tempfile.TemporaryDirectory(dir=dest.parent) as temp:
                    candidate=Path(temp)/version
                    updates.assemble(active,candidate,dict(components=parts),(raw,info),o.source)
                    if life.check(candidate,state["public"])!=version:
                        raise ValueError("Runtime verification failed")
                    if dest.exists(): raise ValueError(f"Unmanaged directory: {dest}")
                    life.place(candidate,dest)
                if version not in state["versions"]: state["versions"].append(version)
            result=dict(available=version,current=active.name)
        elif o.operation=="pin":
            entry=catalog.project_entry(Path(o.target)).resolve()
            version=o.version or declared(entry) or active.name
            if version not in state["versions"]:
                raise ValueError("Run runtime fetch "+version+" first")
            state.setdefault("pins",{})[str(entry)]=version
            pins[str(entry)]=version
            result=dict(project=str(entry),version=version)
        else:
            target=Path(o.target).resolve()
            if target.exists():
                target=catalog.project_entry(target).resolve()
            state.get("pins",{}).pop(str(target),None)
            result=dict(unpinned=pins.pop(str(target),None))
        life.atomic(root/life.STATE,state)
        return result
