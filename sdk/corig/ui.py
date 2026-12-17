"""Small auto-layout Web controls. UI events and CLI actions share the same instances."""
from collections.abc import Callable
from math import isfinite
from pathlib import Path
import re
import time
import json
from urllib.parse import urlencode, parse_qsl

from corig import action as expose
from corig.monitoring import Matrix, action, columns, matrix, plot, status
from corig.signals import Group, Signal, scale


class Control:
    """The label is visual. Pass a stable name for scripting or non-ASCII labels."""

    def __init__(self, label: str, *, name: str = "", unit: str = "", value="", **style):
        self.enabled = style.pop("enabled", True)
        self.visible = style.pop("visible", True)
        self.readonly = style.pop("readonly", False)
        self.disabled_reason = style.pop("disabled_reason", "")
        self.style = _style(style)
        self.label = label
        self.name = name or re.sub("[^a-z0-9_]+", "_", label.lower()).strip("_")
        self.unit = unit
        self.value = value
        self._handlers = []

    def view(self, **style):
        """Reuse this control with independent presentation options."""
        return View(self, type(self).__name__, name=self.name, **{**self.style, **_style(style)})

    def flags(self):
        """Resolve policy at dispatch as well as paint time, including scripted edits."""
        def resolve(v):
            return v() if callable(v) else v
        return dict(enabled=bool(resolve(self.enabled)), visible=bool(resolve(self.visible)),
                    readonly=bool(resolve(self.readonly)), reason=str(resolve(self.disabled_reason)))

    def set_state(self,value):
        """Synchronize a reading or input without invoking user actions or handlers."""
        sync_state((self,value))

    def authorize(self):
        flags = self.flags()
        if not flags["enabled"] or flags["readonly"]:
            raise ValueError(flags["reason"] or "Action unavailable in current state")

    def state(self) -> dict:
        return dict(value=self.value, label=self.label, unit=self.unit, type=type(self).__name__, **self.flags())

    def close(self) -> None:
        self._handlers.clear()


def sync_state(*changes):
    """Validate a batch on the application thread before publishing any field."""
    ready=[]
    for control,value in changes:
        if not isinstance(control,Control) or isinstance(control,button):
            raise ValueError("Only display and input state can be synchronized")
        ready.append((control,control.parse(value) if isinstance(control,text) else value))
    for control,value in ready:
        control.value=value


class button(Control):
    def __init__(self, label: str = "", *, name: str = "", icon: str = "",
                 tooltip: str = "", enabled=None, **style):
        if enabled is not None:
            style["enabled"] = enabled
        if not label and not (icon and tooltip):
            raise ValueError("Supply a label or an icon and an accessible tooltip")
        super().__init__(label, name=name or (icon if not label else ""), value=0, **style)
        self.style.update(icon=icon, tooltip=tooltip or label)

    def on_click(self, fn: Callable):
        self._handlers.append(fn)
        return fn

    @expose
    def click(self) -> None:
        """Publish one click even for consecutive identical presses."""
        self.authorize()
        self.value += 1
        for fn in self._handlers:
            fn()


class value(Control):
    def __init__(self,label,**options):
        self.signal=label if isinstance(label,Signal) else None
        if self.signal:
            label=self.signal.meta["label"]
            options.setdefault("unit",self.signal.meta["unit"])
            self.factor=scale(self.signal.meta["unit"],options["unit"])
        super().__init__(label,**options)

    def state(self):
        data=super().state()
        if self.signal:
            v=self.signal.state()["value"]
            if type(v) in (float,int) and self.factor!=1:
                v=v*self.factor
            data["value"]="—" if v is None else (round(v,self.signal.meta["precision"]) if type(v) is float else v)
        return data

    def update(self, reading) -> None:
        """Publish a display reading from Python."""
        self.value = reading


class text(Control):
    def __init__(self, label: str, *, name: str = "", value: str = "", placeholder: str = "", **style):
        super().__init__(label, name=name, value=value, **style)
        self.placeholder = placeholder

    def on_change(self, fn: Callable):
        self._handlers.append(fn)
        return fn

    @expose
    def set_value(self, value: str) -> None:
        """Validate a new input before publishing the change."""
        self.authorize()
        updated = self.parse(value)
        if self.value != updated:
            previous, self.value = self.value, updated
            try:
                for fn in self._handlers:
                    fn(updated)
            except Exception:
                self.value = previous
                raise

    def parse(self, raw):
        return str(raw)


class switch(text):
    def __init__(self, label: str, *, name: str = "", value: bool = False, **style):
        super().__init__(label, name=name, value=self.parse(value), **style)

    def parse(self, raw):
        token = str(raw).lower()
        if token not in ("true","false","1","0"):
            raise ValueError("Expected true or false")
        return token in ("true","1")


class select(text):
    def __init__(self, label: str, choices, *, name: str = "", value: str | None = None, **style):
        self.captions = tuple(map(str, choices.values())) if isinstance(choices, dict) else ()
        self.choices = tuple(map(str, choices))
        if not self.choices:
            raise ValueError("Provide at least one choice")
        super().__init__(label, name=name, value=self.parse(self.choices[0] if value is None else value), **style)

    def parse(self, raw):
        if raw not in self.choices:
            raise ValueError("Select an available option")
        return raw


class number(text):
    def __init__(self, label: str, *, name: str = "", min: float = 0, max: float = 100,
                 value: float | None = None, step: float = 1, decimals: int = 2, unit: str = "", **style):
        if (not all(map(isfinite, (min, max, step))) or min >= max or step <= 0
                or not isinstance(decimals, int) or not 0 <= decimals <= 12):
            raise ValueError("Invalid range, step or decimal precision")
        self.min, self.max, self.step, self.decimals = min, max, step, decimals
        super().__init__(label, name=name, value=self.parse(min if value is None else value), **style)
        self.unit = unit

    def parse(self, raw):
        v = float(raw)
        if not self.min <= v <= self.max:
            raise ValueError(f"Expected {self.min} through {self.max}")
        return max(self.min, min(self.max, round(v, self.decimals)))


class slider(number):
    """Continuous range editor with an exact numeric entry."""


# Visual properties belong to placements. A shared control retains just one value and action set.
STYLE = frozenset("width height min_width max_width min_height max_height size color background "
                  "font_size font_weight radius padding align variant visible enabled gap priority grow density role overflow".split())


def _style(properties: dict) -> dict:
    unknown = set(properties) - STYLE
    if unknown:
        raise ValueError("Unsupported style: " + ", ".join(sorted(unknown)))
    return properties


class Layout:
    """An ordered layout tree. Only leaf views register devices."""

    def __init__(self, kind, children, **options):
        if not children:
            raise ValueError("Empty layout: "+kind)
        self.kind, self.children, self.options = kind, children, options


class View:
    """A display of an existing resource. Repeat views freely across groups and windows."""

    def __init__(self, device, kind, *, name="", **options):
        self.device, self.kind, self.name, self.options = device, kind, name, options


def readout(device, field: str, label: str, *, name="", unit="", **style):
    """Bind a public state field from any installed resource without a custom renderer."""
    return View(device, "readout", name=name, field=field, label=label, unit=unit, **_style(style))


def command(device, method: str, label: str, *, name="", **style):
    """Bind a zero-argument action. Private Python methods cannot be invoked."""
    if not getattr(getattr(device, method, None), "__corig_action__", False):
        raise ValueError("Expected a public action: "+method)
    return View(device, "command", name=name, method=method, label=label, **_style(style))


def instrument(*, workspace, toolbar=(), status=(), **style):
    """Fill a desktop window with one work area and optional compact bands."""
    top = Layout("tools", toolbar) if toolbar else None
    bottom = Layout("strip", status) if status else None
    return Layout("desk", [part for part in (top, workspace, bottom) if part], **_style(style))


def toolbar(*items, secondary=(), **style):
    """Keep primary actions available. Secondary actions fold into a menu on small surfaces."""
    if secondary:
        items = (*items,Layout("adaptive",secondary))
    return Layout("toolbar", items, **_style(style))


def menu(*items, icon="ellipsis", tooltip="@tr:more", **style):
    """Place infrequent actions in a keyboard-accessible disclosure."""
    return Layout("menu", items, icon=icon, tooltip=tooltip, **_style(style))


def timeline(device, *, name="timeline", **style):
    """Show the active file, row cursor and speed on a seekable replay source."""
    return View(device, "timeline", name=name, **_style(style))


def indicator(device, field: str, label: str, *, name="", **style):
    """Display a state flag with a symbol and a translated value."""
    return View(device, "indicator", name=name, field=field, label=label, **_style(style))


def group(title: str, *items, **style):
    return Layout("group", items, title=title, **_style(style))


def row(*items, widths=(), **style):
    if widths and len(widths) != len(items):
        raise ValueError("Supply one width per item")
    return Layout("row", items, widths=widths, **_style(style))


def column(*items, heights=(), **style):
    if heights and len(heights) != len(items):
        raise ValueError("Supply one height per item")
    return Layout("column", items, heights=heights, **_style(style))


def grid(*items, columns: int = 2, **style):
    if not isinstance(columns, int) or columns < 1:
        raise ValueError("Grid needs a positive column count")
    return Layout("grid", items, columns=columns, **_style(style))


def tabs(pages: dict=None, **style):
    """Use a mapping of tab captions to child layouts."""
    if pages is None:
        pages,style=style,{}
    return Layout("tabs", tuple(pages.values()), captions=list(pages), **_style(style))


def split(first, second, *, ratio=.5, vertical=False, **style):
    if not 0 < ratio < 1:
        raise ValueError("Split ratio must lie between 0 and 1")
    return Layout("split", (first, second), ratio=ratio, vertical=vertical, **_style(style))


def scroll(*items, height=240, **style):
    return Layout("scroll", items, height=height, **_style(style))


def stack(*items, **style):
    return Layout("stack", items, **_style(style))


def canvas(*, width: int, height: int, items, **style):
    if width <= 0 or height <= 0:
        raise ValueError("Canvas size must be positive")
    return Layout("canvas", items, design_width=width, design_height=height, **_style(style))


def place(item, *, x=0, y=0, anchor="top-left", z=0, **style):
    """Offsets accept design pixels or percentages. Anchor selects the aligned point."""
    return Layout("place", (item,), x=x, y=y, anchor=anchor, z=z, **_style(style))


def window(name: str, *items, title="", width=800, height=560):
    if not name.isascii() or not name.isidentifier() or name == "dashboard" or min(width,height)<160:
        raise ValueError("Expected a unique ASCII window name and size >= 160")
    return Layout("window", items, name=name, title=title or name, width=width, height=height)


class Form:
    """Compile visual structure once, then publish live values in document order."""
    page = Path(__file__).resolve().parents[2] / "web/controls.html"
    refresh_seconds = .08

    def __init__(self, *items, bindings=None):
        self.devices = {}
        self.bindings = bindings or {}
        self.windows = {}
        self.records = {}
        self.conditions = {}
        self.gates = {}
        self.native = {}
        self.streams = {}
        dashboard = []
        for item in items:
            if isinstance(item, Layout) and item.kind == "window":
                options = item.options
                name = options["name"]
                if name in self.windows:
                    raise ValueError("Duplicate window: "+name)
                self.windows[name] = options
                self._compile(name, item.children)
            else:
                dashboard.append(item)
        if not dashboard:
            raise ValueError("Provide a main dashboard alongside secondary windows")
        self._compile("dashboard", dashboard)

    def _compile(self, window_name, items):
        records = self.records[window_name] = []
        def visit(item, parent):
            index = len(records)
            if isinstance(item, Layout):
                if item.kind == "window":
                    raise ValueError("Use window at the top level")
                static = dict(parent=parent, kind=item.kind)
                for key, prop in item.options.items():
                    if callable(prop) and key in ("enabled","visible"):
                        self.conditions.setdefault((window_name,index),{})[key] = prop
                    else:
                        static[key] = prop
                records.append((urlencode(static, doseq=True), "", None))
                for child in item.children:
                    visit(child, index)
                return
            if isinstance(item,action):
                if not isinstance(item.target,Group):
                    raise ValueError("Supply a table.current target")
                item=View(Matrix(item.target,[item],False,True),"matrix",name=item.name,standalone=True)
            if isinstance(item, Control):
                item = item.view()
            if not isinstance(item, View):
                raise TypeError("Expected a control, resource view or layout")
            widget = item.device
            previous = next((k for k,v in {**self.bindings, **self.devices}.items() if v is widget), "")
            name = previous or item.name or f"control_{len(self.devices)+1}"
            if name[0].isdigit():
                name = "control_"+name
            if name in self.devices and widget is not self.devices[name]:
                raise ValueError("Duplicate control name: "+name)
            if name in self.bindings and widget is not self.bindings[name]:
                raise ValueError("Conflicting device: "+name)
            self.devices[name] = widget
            spec = dict(parent=parent, kind=item.kind, name=name, **item.options)
            # Shared views are eligible if any of their placements is enabled.
            gate = []
            ancestor = parent
            while ancestor>=0:
                parent_spec = dict(parse_qsl(records[ancestor][0]))
                rule = self.conditions.get((window_name,ancestor),{}).get("enabled")
                gate.append(rule if rule else parent_spec.get("enabled")!="False")
                ancestor = int(parent_spec["parent"])
            if isinstance(widget,Control) and item.kind not in ("readout","indicator","table","log","level","events","progress"):
                self.gates.setdefault(name,[]).append(gate)
            if item.kind=="matrix":
                self.gates.setdefault(name+".invoke",[]).append(gate)
            if item.kind=="command":
                self.gates.setdefault(name+"."+item.options["method"],[]).append(gate)
            if isinstance(widget, Control):
                spec.update(label=widget.label, unit=widget.unit)
                for k in ("min","max","step","decimals","placeholder","choices","captions"):
                    if hasattr(widget,k):
                        spec[k] = getattr(widget,k)
            if item.kind == "instrument":
                self.native[name] = widget
                panel = widget._panels[item.options["target"]]
                capacity = 32 if panel.key in ("scene", "sixdof", "attitude") else 4
                self.streams.setdefault(window_name, {})[index] = (capacity << 20, panel.display_frame)
            elif item.kind == "waveform":
                if item.options['view']=='plot':
                    widget.has_plot = True
                self.streams.setdefault(window_name, {})[index] = (8 + 4096 * widget.channels * 4, widget.display_frame)
            records.append((urlencode(spec, doseq=True), name, item))
        if (len(items)==1 and isinstance(items[0], View) and items[0].kind=="waveform"
                and items[0].options["view"]=="plot" and "height" not in items[0].options):
            items = [instrument(workspace=items[0])]
        elif all(isinstance(i,(Control,View)) for i in items):
            items = [group("", *items)]
        for item in items:
            visit(item, -1)

    def authorize(self,name):
        """Apply group locks to both automation and pointer dispatch."""
        gates = self.gates.get(name) or self.gates.get(name.partition(".")[0])
        if gates and not any(all(test() if callable(test) else test for test in group) for group in gates):
            raise ValueError("Group disabled")

    def apply_theme(self, colors: dict):
        for station in self.native:
            self.native[station]._request("palette", **colors)

    def fields(self, snapshot: dict, window_name="dashboard") -> list[str]:
        fields = []
        for index,(spec, name, item) in enumerate(self.records[window_name]):
            state = snapshot.get(name, {})
            value = state.get("value", "")
            if item and item.kind in ("readout", "indicator","table","log","events","progress","level"):
                value = state
                for key in item.options["field"].split("."):
                    value = value[key]
            elif item and item.kind in ("serial","timeline"):
                value = urlencode(state, doseq=True)
            elif item and item.kind == "waveform":
                now=time.perf_counter_ns()
                stale=state.get("stale",False) or any(f.expired(now) for f in getattr(item.device,"fields",()))
                value = urlencode(dict(stale=stale,channels=item.device.channels, paused=state["paused"], window=state["window"],
                                       request=state.get("export_request",""),
                                       format=item.device.export_path.rpartition(".")[2].lower()))
                group=getattr(item.device,"selection",None)
                if group:
                    value+="&"+urlencode({"selected":",".join(str(group.items.index(i)) for i in group.selected)})
            if item and item.kind in ("parameter_state","matrix"):
                value = json.dumps(state,ensure_ascii=False)
            if item and item.kind in ("log","events"):
                value = value[-item.options["limit"]:]
            if item and item.kind in ("table","log","events"):
                value = json.dumps(value, ensure_ascii=False, allow_nan=False)
            if item and isinstance(item.device, Control):
                spec += "&"+urlencode({k:state[k] for k in ("enabled","visible","readonly","reason") if k in state})
                if item.kind=="button" and not state.get("enabled",True):
                    value = "disabled"
            if (window_name,index) in self.conditions:
                spec += "&"+urlencode({k:bool(fn()) for k,fn in self.conditions[window_name,index].items()})
            fields.extend([spec, str(value), state.get("action_error","")])
        return fields

# Semantic layouts compile to the same placement tree as manually arranged controls.
def metrics(*items, **style):
    return Layout("metrics",items,**_style(style))


def statusbar(*items, **style):
    return Layout("strip",items,**_style(style))


def drawer(title,*items,**style):
    return Layout("drawer",items,title=title,**_style(style))


def connection(device,*actions,**style):
    """A serial connection view or an explicit collection of application-owned controls."""
    if not actions and hasattr(device,"view") and not isinstance(device,Control):
        return device.view(**style)
    return toolbar(device,*actions,**style)


def actions(*items,**style):
    return Layout("actions",items,**_style(style))


def _area(content):
    if isinstance(content,dict):
        return tabs(content)
    if isinstance(content,(list,tuple)):
        return column(*content)
    return content


def workbench(*,workspace=None,main=None,bottom=None,actions=(),statusbar=None,inspector=None,
              sidebar=None,metrics=(),toolbar=(),status=(),density="standard",
              sidebar_width=340,**style):
    """Keep the action and status bands in view while each pane scrolls independently."""
    if density not in ("compact","standard","comfortable"):
        raise ValueError("Unknown density")
    if main is not None:
        if workspace is not None:
            raise ValueError("Choose main or workspace")
        workspace=main
    if bottom is not None:
        workspace=Layout("stacked",[_area(workspace),_area(bottom)])
    if inspector is not None:
        sidebar=inspector
    if not isinstance(toolbar,(tuple,list)):
        toolbar=[toolbar]
    if actions:
        toolbar=[*toolbar,*(actions if isinstance(actions,(tuple,list)) else [actions])]
    parts = []
    if toolbar:
        primary,secondary=[],[]
        for item in toolbar:
            options=getattr(item,"style",getattr(item,"options",{}))
            (secondary if options.get("priority")=="secondary" else primary).append(item)
        if secondary: primary.append(Layout("adaptive",secondary))
        parts.append(Layout("tools",primary))
    if metrics:
        parts.append(Layout("metrics",metrics))
    if sidebar:
        parts.append(Layout("panes",[_area(sidebar),_area(workspace)],sidebar_width=int(sidebar_width)))
    else:
        parts.append(Layout("primary",[_area(workspace)]))
    if statusbar is not None:
        parts.append(statusbar)
    elif status:
        parts.append(Layout("strip",status))
    return Layout("bench",parts,density=density,**_style(style))


def monitor(*,workspace,metrics=(),**options):
    """Allocate a full-width display beneath the live measurements."""
    return workbench(workspace=workspace,metrics=metrics,**options)


def experiment(*,workspace,steps,**options):
    """Place experiment stages beside persistent feedback."""
    return workbench(workspace=workspace,sidebar=steps,sidebar_width=380,**options)


def analysis(*,workspace,filters=(),**options):
    """Keep filtering tools above vertically adjustable results."""
    return workbench(workspace=workspace,toolbar=filters,**options)


def table(device,field=None,columns=None,*,name="",selection="single",**style):
    """Columns map stable row keys to display captions."""
    if isinstance(device,Group):
        return matrix(device,columns or list(device.fields),selection,name,style)
    return View(device,"table",name=name,field=field,keys=list(columns),headers=list(columns.values()),**_style(style))


def telemetry(device,fields,**style):
    """Bind a compact responsive metrics band to named fields and optional units."""
    return metrics(*(readout(device,key,label if isinstance(label,str) else label[0],
                           unit="" if isinstance(label,str) else label[1]) for key,label in fields.items()),**style)


def recording(recorder,**style):
    """Expose explicit recording actions alongside write and loss counters."""
    return toolbar(command(recorder,"start","@tr:record"),command(recorder,"stop","@tr:stop_record"),
                   readout(recorder,"written","@tr:written"),readout(recorder,"dropped","@tr:drops"),**style)


def diagnostics(device,fields,*,title="@tr:diagnostics",**style):
    """Keep infrequent diagnostics accessible without displacing primary actions."""
    return drawer(title,*(readout(device,key,label) for key,label in fields.items()),**style)


def log(device,field,*,limit=300,name="",**style):
    style.setdefault("role","events")
    style.setdefault("min_height",120)
    return View(device,"log",name=name,field=field,limit=max(1,int(limit)),**_style(style))


def events(device,field,*,limit=80,name="",**style):
    return View(device,"events",name=name,field=field,limit=max(1,int(limit)),**_style(style))


def progress(device,field,label,*,maximum=100,name="",**style):
    return View(device,"progress",name=name,field=field,label=label,maximum=maximum,**_style(style))


def level(device,field,label,*,maximum=1,name="",**style):
    return View(device,"level",name=name,field=field,label=label,maximum=maximum,**_style(style))


def file(label,*,name,extension="csv",save=False,**style):
    """Bind a native file dialog to an editable path."""
    from corig import choose_file
    path = text(label,name=name,**style)
    browse = button("…",name=name+"_browse")
    @browse.on_click
    def pick():
        selected = choose_file(extension,save=save)
        if selected:
            path.set_value(str(selected))
    return row(path,browse,widths=["1fr",48])


class Parameters:
    """One named draft. A successful callback is not a device acknowledgment."""
    def __init__(self,*fields,apply,read=None):
        self.fields = {c.name:c for c in fields}
        if not fields or len(fields)!=len(self.fields) or not all(self.fields):
            raise ValueError("Give each parameter a unique name")
        self.submit, self.read = apply,read
        self.confirmed = self.pending = None
        self.initial = self.values()
        self.error = ""

    def values(self):
        return {k:f.value for k,f in self.fields.items()}

    def validate(self,values):
        """Parse the whole set before changing a single editor."""
        if not isinstance(values,dict) or values.keys()!=self.fields.keys():
            raise ValueError("Parameter names differ")
        return {k:f.parse(values[k]) for k,f in self.fields.items()}

    def confirm(self,values):
        """Only device evidence advances the confirmed values."""
        previous=self.pending
        self.confirmed = self.validate(values)
        self.pending = None
        self.error = "Readback mismatch" if previous and self.confirmed!=previous else ""

    def reject(self,reason):
        self.pending = None
        self.error = str(reason)

    def restore(self,values):
        if self.pending is not None:
            raise ValueError("Awaiting device acknowledgment")
        parsed = self.validate(values)
        for f in self.fields.values():
            f.authorize()
        for k,v in parsed.items():
            self.fields[k].value = v
        self.error = ""

    @expose
    def reset(self):
        self.restore(self.confirmed or self.initial)

    @expose
    def refresh(self):
        if not self.read:
            raise ValueError("No read callback")
        self.confirm(self.read())
        self.restore(self.confirmed)

    @expose
    def apply(self,key=""):
        if key and (self.confirmed is None or key not in self.fields):
            raise ValueError("Read parameters before submitting one field")
        if self.pending is not None:
            raise ValueError("Awaiting device acknowledgment")
        for f in self.fields.values():
            f.authorize()
        self.error = ""
        self.pending = self.validate(self.values() if not key else {**self.confirmed,key:self.fields[key].value})
        try:
            reply = self.submit(self.pending.copy())
            if reply is not None:
                self.confirm(reply)
        except Exception as exc:
            self.reject(exc)
            raise

    @expose
    def load(self,path=""):
        from corig import choose_file
        path = path or choose_file("json")
        if path:
            self.restore(json.loads(Path(path).read_text("utf8")))

    @expose
    def export(self,path=""):
        from corig import choose_file
        path = path or choose_file("json",save=True)
        if not path:
            return
        with Path(path).open("x",encoding="utf8") as stream:
            json.dump(self.values(),stream,ensure_ascii=False,indent=2)

    def state(self):
        draft = self.values()
        dirty = [k for k,v in draft.items() if v!=(self.confirmed or self.initial)[k]]
        phase = ("rejected" if self.error else "pending" if self.pending is not None else
                 "modified" if dirty else "confirmed" if self.confirmed else "unknown")
        return dict(draft=draft,confirmed=self.confirmed,pending=self.pending,dirty=dirty,
                    phase=phase,error=self.error)

    def close(self):
        self.pending = None


def parameters(*fields,apply=None,read=None,categories=None,name="parameters",title="",**style):
    """Accept individual editors or a Parameters instance for asynchronous confirmation."""
    bank = fields[0] if len(fields)==1 and isinstance(fields[0],Parameters) else None
    if bank is None and apply is None:
        return group(title,*fields,**style)
    if bank is None:
        bank = Parameters(*fields,apply=apply,read=read)
    buttons = [command(bank,k,"@tr:param_"+k,name=name) for k in
               (("refresh",) if bank.read else ())+("reset","apply")]
    io = menu(*(command(bank,k,"@tr:param_"+k,name=name) for k in ("load","export")))
    return group(title,*bank.fields.values(),actions(*buttons,io),
                 View(bank,"parameter_state",name=name,categories=json.dumps(categories or {})),**style)


def scope(wave, *, units=(), group_by="unit", legend="auto", **style):
    """Stack independent Y scales on one clock. Every pane shares the original sample buffer."""
    if legend not in ("auto","right","hidden","floating") or group_by not in ("unit","channel","all"):
        raise ValueError("Unknown grouping or legend mode")
    units = list(units) or [wave.unit]*wave.channels
    if len(units)!=wave.channels:
        raise ValueError("Supply one unit per channel")
    groups = {}
    for i,unit in enumerate(units):
        key = i if group_by=="channel" else unit if group_by=="unit" else "all"
        groups.setdefault(key,[]).append(i)
    panes = []
    for indices in groups.values():
        view = wave.view(**style)
        view.options.update(series=indices,legend=legend,
                            unit=units[indices[0]] if len(set(units[i] for i in indices))==1 else "")
        panes.append(view)
    return Layout("lanes",panes)
