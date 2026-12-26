"""Python composition API for SDK 2 resources. Native IO and rendering share one owner."""
from hashlib import sha256
from pathlib import Path
import json
import copy
import math
import os
import shutil
import struct
import subprocess
import sys
import tempfile
from threading import RLock
from zipfile import ZipFile

import cbor2

from common import ROOT
from storage import cache
from corig import App


def declarations(package: Path) -> list[dict]:
    """Read the original external plugin declaration without loading a DLL."""
    with ZipFile(package) as archive:
        return json.loads(archive.read("plugin.json").decode("utf-8-sig"))["plugins"]


class Instrument:
    """One resource instance. Configuration is checked by the actual provider at startup."""
    kind: str

    def __init__(self, **config):
        self.config = config
        self.package = Path(sys.modules[type(self).__module__].__file__).with_name("instrument.crpl")
        self.schema = next(n for n in declarations(self.package) if n["id"] == self.kind)


class Package(Instrument):
    """Load a trusted SDK package or editable plugin.json directory from project assets."""

    project_modules = {}
    project_assets = {}

    def __init__(self, source, kind=None, *, shared=(), **config):
        self.package = Path(source).resolve(strict=True)
        # A mapping also supports module trees reused at different package paths.
        entries = shared.items() if isinstance(shared, dict) else ((Path(p).name,p) for p in shared)
        self.shared = tuple((name,Path(p).absolute()) for name,p in entries)
        if self.shared and not self.package.is_dir():
            raise ValueError("Shared source files require an editable package")
        self.config = config
        if self.package.is_dir():
            self.manifest = json.loads((self.package/"plugin.json").read_text("utf-8-sig"))
            nodes = self.manifest["plugins"]
        else:
            nodes = declarations(self.package)
        if kind is None and len(nodes) != 1:
            raise ValueError("Select a node type for a multi-node package")
        self.kind = kind or nodes[0]["id"]
        self.schema = next((n for n in nodes if n["id"] == self.kind), None)
        if self.schema is None:
            raise ValueError(f"No {self.kind} in {source}")

    def pack(self, output):
        """Include only declared Python implementation files, never caches or local records."""
        from catalog import local_file
        names = set()
        for node in self.manifest["plugins"]:
            names.add(node["code_file"])
            names.update(node.get("resource_files", []))
        manifest = copy.deepcopy(self.manifest)
        extras = dict(self.project_modules)
        for name, path in self.project_assets.items():
            if name in extras and Path(extras[name]) != Path(path):
                raise ValueError("Conflicting shared package file: " + name)
            extras[name] = path
        for name,path in self.shared:
            if name in extras and extras[name]!=path:
                raise ValueError("Conflicting shared module: "+name)
            extras[name]=path
        for name in extras:
            if chr(92) in name or any(part in ("", ".", "..") or os.path.isreserved(part)
                                      for part in name.split("/")):
                raise ValueError("Invalid package destination: "+name)
        paths = [*names,"plugin.json",*extras]
        if len(dict(self.shared))!=len(self.shared) or len({n.casefold() for n in paths})!=len(paths):
            raise ValueError("Duplicate package resource")
        for node in manifest["plugins"]:
            node.setdefault("resource_files", []).extend(extras)
        with ZipFile(output, "x") as archive:
            archive.writestr("plugin.json", json.dumps(manifest, ensure_ascii=False))
            for name, path in extras.items():
                archive.write(local_file(path.parent, path.name), name)
            for name in sorted(names):
                archive.write(local_file(self.package, name), name)


def panel(name: str, view: str = "", *, label: str = "", **style) -> dict:
    """Select a view of a named instance. Multiple panels may share that instance."""
    return dict(kind="view", node=name, view=view, label=label or name, style=style)


def layout(kind: str, *items, columns: int = 0, label: str = "") -> dict:
    """Nest rows, columns, grids or tabs. Strings select the first view of a resource."""
    if kind not in ("row", "column", "grid", "tabs") or not items or columns < 0:
        raise ValueError("Expected a non-empty row, column, grid or tabs layout")
    return dict(kind=kind, items=[panel(i) if isinstance(i, str) else i for i in items],
                columns=columns or math.ceil(math.sqrt(len(items))), label=label or kind)


def typed(value, kind: str):
    """Convert CLI strings using declared argument types. Literal text stays literal."""
    if not isinstance(value, str):
        return value
    if kind in ("boolean", "bool"):
        if value.lower() not in ("true", "false", "1", "0"):
            raise ValueError("Expected true or false")
        return value.lower() in ("true", "1")
    if kind in ("number", "double", "float"):
        return float(value)
    if kind in ("integer", "int"):
        return int(value)
    if kind in ("object", "json", "array", "samples"):
        return json.loads(value)
    return value


class Station:
    """Compose instruments by name. Use run() for CLI or a context manager for Python."""

    def __init__(self, title: str, *, theme: str = "", accent: str = "",
                 interpreter: Path | None = None, preview: bool = False, **devices: Instrument):
        self.theme, self.accent = theme, accent
        preview = preview or os.getenv("CORIG_PREVIEW")=="1"
        # Only SDK workers use the selected scientific environment. The host stays isolated.
        self.interpreter = Path(interpreter or sys.executable).resolve(strict=True)
        if not self.interpreter.is_file():
            raise ValueError("Expected a Python executable")
        self.preview = preview
        if not devices or any(not k.isidentifier() or not k.isascii() for k in devices):
            raise ValueError("Expected named instruments")
        if len(set(devices.values())) != len(devices):
            raise ValueError("Bind a shared instance once and use additional panels")
        self.devices = devices
        self.title = title
        self.wires = []
        self.windows = {}
        self.process = None
        self._lock = RLock()
        self._data = None
        self._views = {}
        self._panels = []

    def view(self, node: str, view: str = "", *, name="instruments", label="", width=640,
             height=400, options=None, **style):
        """Mount a data-driven Web view. The plugin owns acquisition and actions."""
        from corig.ui import View, _style
        device = self.devices[node]
        views = device.schema.get("views", {})
        key = view or next(iter(views), "")
        if key not in views:
            raise ValueError(f"Unknown view for {node}: {key}")
        self._views.setdefault(node, key)
        if self.windows:
            raise ValueError("Use Station.view throughout a Web dashboard")
        target = len(self._panels)
        self._panels.append(InstrumentView(self, node, key, width, options or {}))
        return View(self, "instrument", name=name, target=target, node=node, view=key,
                    label=label or node, plugin=device.kind, width=width, height=height,
                    **_style(style))

    def connect(self, source: str, target: str) -> None:
        """Connect source.port to target.port before starting."""
        ends = [s.split(".", 1) for s in (source, target)]
        if self.process or any(len(e) != 2 or e[0] not in self.devices for e in ends):
            raise ValueError("Connect named ports before starting")
        self.wires.append(dict(source=ends[0], target=ends[1]))

    def show(self, *items, window: str = "dashboard", title: str = "", width: int = 1200,
             height: int = 760) -> None:
        """Create a named window. Use panel() for appearance and layout() for nesting."""
        if self._panels or self.process or not window.isidentifier() or window in self.windows:
            raise ValueError("Use a unique window name before starting")
        def resolve(spec, key):
            if isinstance(spec, str):
                spec = panel(spec)
            if spec["kind"] != "view":
                return dict(spec, key=key, items=[resolve(child, f"{key}_{i}")
                            for i, child in enumerate(spec["items"])])
            name = spec["node"]
            views = self.devices[name].schema.get("views", {})
            view = spec["view"] or next(iter(views), "")
            if view not in views:
                raise ValueError(f"Unknown view for {name}: {view}")
            self._views.setdefault(name, view)
            return dict(spec, view=view)
        tree = resolve(items[0] if len(items)==1 else layout("grid", *items), "root")
        token = sha256((self.title+str(Path(sys.argv[0]).resolve())).encode()).hexdigest()[:20]
        self.windows[window] = dict(title=title or self.title, objectName=window, width=width,
                                    height=height, layoutSpec=tree, preview=self.preview,
                                    settingsPath=(ROOT / (token+".ini")).as_uri())

    def _request(self, op: str, **args):
        with self._lock:
            if not self.process:
                raise RuntimeError("Station is not running")
            payload = cbor2.dumps(dict(op=op, args=args))
            if len(payload) > 32*1024*1024:
                raise ValueError("Instrument request exceeds 32 MiB")
            self.process.stdin.write(struct.pack("<I",len(payload))+payload)
            self.process.stdin.flush()
            header = self.process.stdout.read(4)
            if len(header) != 4:
                raise RuntimeError("Instrument process exited. Check the application log.")
            reply = cbor2.loads(self.process.stdout.read(struct.unpack("<I",header)[0]))
            if "error" in reply:
                raise ValueError(reply["error"])
            return reply["result"]

    def node(self,name):
        """Expose cached state and declared actions. Schedule tick after Station.start."""
        from types import SimpleNamespace
        from functools import partial
        cache={}
        def tick():
            from corig.services import normalize
            issues={}
            state=normalize(self.state(name),issues)
            if issues:state["_invalid"]=issues
            cache["value"]=state
        actions={key:partial(self.call,name+"."+key) for key in self.devices[name].schema.get("actions",{})}
        return SimpleNamespace(tick=tick,state=lambda:cache.get("value",{}),actions=actions)

    def start(self, hidden: bool = True):
        """Load only selected packages, validate wiring and start the native runtime."""
        if os.getenv("CORIG_DEMO")=="1":raise RuntimeError("Station unavailable in demo")
        if self.process:
            raise RuntimeError("Station already running")
        root = Path(__file__).resolve().parents[2]
        binary = root / "instrument-runtime/instruments.exe"
        if not binary.is_file():
            binary = root / "build/runtime/instruments/instruments.exe"
        if not binary.is_file():
            raise FileNotFoundError("Missing instrument-runtime. Build the instruments target.")
        ROOT.mkdir(parents=True, exist_ok=True)
        self._data = tempfile.TemporaryDirectory(dir=ROOT, prefix="instruments-")
        folder = Path(self._data.name)
        (folder/"plugins").mkdir()
        try:
            unique = {}
            for device in self.devices.values():
                previous = unique.get(device.package)
                if previous and getattr(previous, "shared", ()) != getattr(device, "shared", ()):
                    raise ValueError("Nodes in the same package must share identical resources")
                unique[device.package] = device
            for i, (path, device) in enumerate(unique.items()):
                target = folder/"plugins"/f"resource{i}.crpl"
                if isinstance(device, Package) and path.is_dir():
                    device.pack(target)
                else:
                    shutil.copyfile(path, target)
            (folder/"settings.ini").write_text("[General]\npython="+self.interpreter.as_posix()+"\n",
                                                encoding="utf8")
            env = dict(os.environ, CORIG_NATIVE_CACHE=str(cache("instruments-cache")),
                       QT_FORCE_STDERR_LOGGING="1", QT_QPA_PLATFORM="windows")
            # Keep Qt's scene graph renderer in hidden mode. The software backend
            # drops the vertex geometry used for plots and 3D views.
            self.process = subprocess.Popen([binary, folder, "hidden" if hidden else "desktop"],
                env=env, stdin=subprocess.PIPE, stdout=subprocess.PIPE, stderr=sys.stderr,
                creationflags=subprocess.CREATE_NO_WINDOW)
            import themes
            self._request("palette", **themes.palette(self.theme or themes.selected(), self.accent))
            for n, device in self.devices.items():
                self._request("graph.node.add", id=n, plugin=device.kind, config=device.config)
            for wire in self.wires:
                self._request("graph.wire.add", **wire)
            if not self.preview:
                self._request("runtime.start")
            if self.windows:
                self._request("mount", windows=list(self.windows.values()))
            return self
        except BaseException:
            self.close()
            raise

    def call(self, name: str, **params):
        """Invoke declared node actions, view operations or runtime lifecycle commands."""
        if name == "runtime.log":
            for key in ("after", "limit", "batch"):
                if key in params:
                    params[key] = int(params[key])
            return self._request("log.query", **params)
        if name == "runtime.tab":
            window = params.get("window", "dashboard")
            key = params.get("key", "root")
            return self._request("tab", window=window, key=key, index=int(params["index"]))
        if self.preview and not name.endswith(".view.read"):
            raise ValueError("Preview does not start services or accept device commands")
        node, _, action = name.partition(".")
        if node == "runtime" and action in ("pause","start","reset","stop","step"):
            return self._request(name, **params)
        device = self.devices[node]
        if action == "configure":
            types = device.schema.get("properties", {})
            changes = {k:typed(v,types.get(k,{}).get("type","")) for k,v in params.items()}
            with self._lock:
                result = self._request("node.configure", node=node, changes=changes)
                device.config.update(changes)
                for panel in self._panels:
                    if panel.node == node:
                        panel.next_poll = 0.
                return result
        if action == "emit":
            ports = {p["id"]:p["data_type"] for p in device.schema.get("ports",[])}
            return self._request("runtime.emit", node=node,
                                 outputs={k:typed(v,ports.get(k,"")) for k,v in params.items()})
        if action.startswith("view."):
            view = params.pop("view", self._views.get(node,""))
            op = action[5:]
            converted = {}
            for k,v in params.items():
                try:
                    converted[k] = json.loads(v) if isinstance(v,str) else v
                except ValueError:
                    converted[k] = v
            if op in ("range", "fft", "camera", "reset_camera") and self._panels:
                selected = converted.pop("placement", None)
                matches = [p for i,p in enumerate(self._panels) if p.node == node and
                           p.key == view and (selected is None or i == selected)]
                if not matches:
                    raise ValueError("No matching visual placement")
                for panel in matches:
                    panel.change(op, converted)
                return True
            if op == "actions":
                return self._request("view.actions", node=node, view=view)
            if op == "read":
                current = next((p.query for p in self._panels if p.node == node and p.key == view), {})
                return self._request("view.read", node=node, view=view, args={**current, **converted})
            return self._request("view.call",node=node,view=view,action=op,args=converted)
        schema = device.schema.get("actions",{}).get(action)
        if schema is None:
            raise ValueError("Unknown action: "+name)
        arguments = schema.get("args",{})
        return self._request("node.action", node=node, action=action, args={
            k:typed(v,arguments.get(k,{}).get("type","")) for k,v in params.items()})

    def state(self, node: str = "", detailed: bool = True) -> dict:
        """Query a live instrument, including its ports and effective configuration."""
        if not node:
            return {"windows": list(self.windows), "nodes": list(self.devices)}
        return self._request("node.state",node=node,detailed=detailed)

    def capture(self, view: str = "dashboard") -> bytes:
        """Capture a dashboard, named window, or [window/]node[.view] as PNG."""
        if view in self.windows:
            return self._request("screen",window=view)
        window,_,selector = view.rpartition("/")
        node,_,key = selector.partition(".")
        return self._request("screen",window=window or "dashboard",
                             panel=f"view.{node}.{key or self._views.get(node,'')}")

    def close(self):
        """Shut down services before removing this process's private package directory."""
        with self._lock:
            if self.process:
                child = self.process
                child.stdin.close()
                try:
                    child.wait(6)
                except subprocess.TimeoutExpired:
                    child.kill()
                    child.wait()
                child.stdout.close()
                self.process = None
            if self._data:
                self._data.cleanup()
                self._data = None

    def __enter__(self):
        return self.start()

    def __exit__(self, *exc):
        self.close()

    def run(self):
        """Serve desktop and CLI operations on this same station."""
        app = App(self.title, theme=self.theme, accent=self.accent)
        app.station = self
        app.run()

class InstrumentView:
    """Per-placement viewport. All business state remains on the original node."""

    def __init__(self, station: Station, node: str, key: str, width, options: dict):
        self.station, self.node, self.key = station, node, key
        self.query = dict(options)
        if key == "plot":
            self.query.setdefault("width", width if isinstance(width, int) else 1024)
            self.query.setdefault("follow", station.devices[node].config.get("follow", True))
        self.model = None
        self.geometry = {}
        self.revision = 0
        self.next_poll = 0.
        self.last_pose = None
        self.ports = None
        self.schema = station.devices[node].schema

    def change(self, op: str, changes: dict):
        with self.station._lock:
            if op == "fft":
                changes["fft"] = changes.pop("enabled", True)
                changes.setdefault("follow", True)
            if changes.get("follow") or op == "reset_camera":
                self.query = {k:v for k,v in self.query.items() if k in ("width","fft")}
            query = {**self.query, **changes}
            for axis in ("x","y"):
                lo, hi = query.get(axis+"_min"), query.get(axis+"_max")
                if lo is not None and hi is not None and not (math.isfinite(lo) and math.isfinite(hi) and lo < hi):
                    raise ValueError("Invalid plot bounds")
            self.query = query
            self.revision += 1
            self.next_poll = 0.

    def mesh(self, identity):
        """Fetch geometry once per actual model, including user-supplied meshes."""
        if identity != self.model:
            geometry = {}
            parts = self.schema["actions"]["geometry"]["args"]["component"]["choices"]
            for part in ("vertices", "faces" if "faces" in parts else "triangles"):
                values = []
                while True:
                    page = self.station.call(self.node+".geometry", component=part,
                                             offset=len(values), limit=10000)
                    values.extend(page["values"])
                    if len(values) >= page["total"]:
                        break
                    if not page["values"]:
                        raise RuntimeError("Incomplete geometry")
                geometry["faces" if part == "triangles" else part] = values
            self.model, self.geometry = identity, geometry
        return self.geometry

    def display_frame(self, previous):
        """Read numeric plugin output without mounting a Qt Quick window."""
        import time
        now = time.monotonic()
        if now < self.next_poll:
            return None
        interval = .008 if self.key in ("plot", "scene", "sixdof", "attitude", "xy", "point") else .06
        self.next_poll = now + interval
        with self.station._lock:
            query = self.query
            data = self.station._request("view.read", node=self.node, view=self.key, args=query)
            data["viewport"] = query
            data["revision"] = self.revision
        if self.key == "plot":
            config = self.station.devices[self.node].config
            data["colors"] = config.get("colors", {})
            data["line_width"] = config.get("line_width", 2)
            data["custom_x"] = bool(config.get("x_label") or config.get("x_unit"))
            data["custom_y"] = bool(config.get("y_label") or config.get("y_unit"))
        elif self.key in ("scene", "sixdof", "attitude"):
            pose = (data["state"], data["config"], data["revision"])
            if previous is not None and pose == self.last_pose:
                return None
            data["mesh"] = self.mesh(data["state"]["model"]["sha256"])
            self.last_pose = pose
        elif self.key == "terminal":
            data.pop("html", None)
            data.pop("lines", None)
        elif self.key != "control":
            data.pop("inputs", None)
            data.pop("outputs", None)
            if "config" in data:
                data["config"].pop("password", None)
        if self.ports is not None:
            data["ports"] = self.ports
        if self.key not in ("scene", "sixdof", "attitude", "plot", "xy", "point", "control"):
            data["actions"] = self.schema.get("actions", {})
            data["properties"] = self.schema.get("properties", {})
        payload = cbor2.dumps(data)
        if previous == payload:
            return None
        return payload, 0, payload, 0.
