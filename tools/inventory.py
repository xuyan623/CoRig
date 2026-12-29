"""Static SDK boundary. Griffe owns Python discovery, inheritance and compatibility checks."""
from hashlib import sha256
from pathlib import Path
import sys
import tomllib

ROOT = Path(__file__).resolve().parents[1]
_pin = tomllib.loads((ROOT/"tools/windows.toml").read_text("utf8"))["griffe"]
_wheel = ROOT/"build/deps/portable"/_pin["url"].rsplit("/", 1)[1]
if not _wheel.is_file() or sha256(_wheel.read_bytes()).hexdigest() != _pin["sha256"]:
    raise ValueError(f"Missing or damaged {_wheel}; run dev.ps1 build")
sys.path.insert(0, str(_wheel))
try:
    import griffe
    if not Path(griffe.__file__).is_relative_to(_wheel):
        raise ImportError("Unexpected Griffe installation")
finally:
    sys.path.pop(0)

# These are implementation details despite their unprefixed Python names. Stale exclusions fail.
INTERNAL = {
    "View": "typing protocol for host views; ui.View is the runtime class",
    "components.content": "panel source normalization",
    "components.compose": "template slot expansion",
    "instruments.typed": "internal wire coercion",
    "monitoring.plot": "implementation of ui.plot",
    "services.normalize": "service return sanitization",
    "services.claim": "internal service name allocation",
    "signals.clean": "wire conversion",
    "signals.numeric": "row validation",
    "signals.clock": "time conversion",
    "tasks.process_tree": "worker subprocess management",
}


def load(sdk):
    """Do not import the baseline kit or fall back to inspecting installed modules."""
    root = griffe.load("corig", search_paths=[sdk], try_relative_path=False, allow_inspection=False)
    if root.filepath != (Path(sdk)/"corig/__init__.py").resolve():
        raise ValueError(f"Wrong SDK root: {root.filepath}")
    return root


def modules(root):
    """Walk nested packages; a re-export is not another module definition."""
    yield root
    for name, child in root.modules.items():
        if not child.is_alias and not name.startswith("_"):
            yield from modules(child)


def operations(owner):
    """Keep inherited access paths and local method aliases such as close = hide."""
    for name, obj in owner.all_members.items():
        if name.startswith("_"):
            continue
        if obj.is_function or "property" in obj.labels:
            yield name, obj
        elif obj.is_attribute and "class-attribute" in obj.labels:
            target = owner.all_members.get(str(obj.value))
            if target is not None and target.is_function:
                yield name, target


def discover(root):
    """Translate static definitions to stable CLI names, without consulting generated output."""
    routes, excluded = {}, set()
    def register(key, module, path, obj):
        if key in routes:
            raise ValueError(f"Ambiguous public name {key}: {routes[key][0]} and {module}:{path}")
        routes[key] = (f"{module}:{path}", obj)

    # UI is a facade: include public factories re-exported from monitoring, not imported helpers.
    for name, obj in root["ui"].members.items():
        if name.startswith("_") or (not name[0].islower() and name != "Style"):
            continue
        if obj.is_alias and not obj.target_path.startswith("corig.monitoring."):
            continue
        if obj.is_function or obj.is_class:
            register("ui."+name, "corig.ui", name, obj)
    facade = {obj.canonical_path for _, obj in routes.values()}
    for module in modules(root):
        for name, obj in module.members.items():
            if name.startswith("_") or obj.is_alias or not (obj.is_class or obj.is_function):
                continue
            path = obj.path.removeprefix("corig.")
            if path in INTERNAL:
                excluded.add(path)
                continue
            if obj.path in facade:
                continue
            if obj.is_function:
                key = "corig.action" if path == "action" else name if module.name == "simulation" else path
                register("runtime."+key, module.path, name, obj)
                continue
            key = {"telemetry.snapshot.Snapshot":"telemetry.Snapshot", "signals.Series":"signals.Series",
                   "series.Series":"series.Series"}.get(path, name)
            register("runtime."+key, module.path, name, obj)
            prefix = {"App":"", "series.Series":"series."}.get(key, key+".")
            for member, target in operations(obj):
                register("runtime."+prefix+member, module.path, name+"."+member, target)
    # Published convenience spelling of the same method, not a second implementation.
    register("runtime.parameter_grid", "corig.ui", "ParameterGrid.connect", root["ui.ParameterGrid.connect"])
    if stale := INTERNAL.keys()-excluded:
        raise ValueError(f"Stale SDK exclusions: {sorted(stale)}")
    return dict(sorted(routes.items()))


def breaking_changes(previous, current):
    """Compare the two source trees statically; no import or execution of old code."""
    changes = []
    for change in griffe.find_breaking_changes(load(previous), load(current)):
        info = change.as_dict()
        changes.append(dict(kind=info["kind"].value, path=info["object_path"],
                            before=getattr(info["old_value"], "name", str(info["old_value"])),
                            after=getattr(info["new_value"], "name", str(info["new_value"]))))
    return changes
