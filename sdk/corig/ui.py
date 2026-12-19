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


def _resolve(value):
    """Evaluate presentation bindings on the application thread."""
    if callable(value):return _resolve(value())
    if isinstance(value,dict):return {k:_resolve(v) for k,v in value.items()}
    if isinstance(value,(tuple,list)):return [_resolve(v) for v in value]
    return value


def _bound(value):
    if isinstance(value,dict):return any(map(_bound,value.values()))
    if isinstance(value,(tuple,list)):return any(map(_bound,value))
    return callable(value)


class Control:
    """The label is visual. Pass a stable name for scripting or non-ASCII labels."""

    def __init__(self, label: str, *, name: str = "", unit: str = "", value="", **style):
        self.enabled = style.pop("enabled", True)
        self.visible = style.pop("visible", True)
        self.readonly = style.pop("readonly", False)
        self.disabled_reason = style.pop("disabled_reason", "")
        self.style = _style(style)
        self.label = label
        self.name = name or re.sub("[^a-z0-9_]+", "_", str(_resolve(label)).lower()).strip("_")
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
        data=dict(value=_resolve(self.value),label=_resolve(self.label),unit=_resolve(self.unit),
                  type=type(self).__name__,**self.flags())
        if hasattr(self,"placeholder"):data["placeholder"]=_resolve(self.placeholder)
        if isinstance(self,select):
            keys,captions=self.options()
            data.update(choices=keys,captions=captions)
            if data["value"] not in keys:
                data["value"]=""
        if isinstance(self,number):
            data.update(self.bounds())
        return data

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
        self.choices=choices if callable(choices) else tuple(map(str,choices))
        self.captions=tuple(choices.values()) if isinstance(choices,dict) else ()
        keys,_=self.options()
        initial=(keys[0] if keys else "") if value is None else self.parse(value)
        super().__init__(label,name=name,value=initial,**style)

    def options(self):
        """Choice identity is independent of the displayed translation."""
        source=_resolve(self.choices)
        keys=tuple(map(str,source))
        captions=tuple(map(str,source.values())) if isinstance(source,dict) else tuple(_resolve(self.captions))
        if len(set(keys))!=len(keys) or (captions and len(captions)!=len(keys)):
            raise ValueError("Expected unique choices and matching captions")
        return keys,captions

    def parse(self, raw):
        if raw not in self.options()[0]:
            raise ValueError("Select an available option")
        return raw


class segmented(select):
    """Exclusive choices with stable keys and translated captions."""
    def view(self,**style):
        return View(self,"select",name=self.name,segmented=True,**{**self.style,**_style(style)})


class number(text):
    def __init__(self, label: str, *, name: str = "", min: float = 0, max: float = 100,
                 value: float | None = None, step: float = 1, decimals: int = 2, unit: str = "", **style):
        self.min, self.max, self.step, self.decimals = min, max, step, decimals
        super().__init__(label, name=name, value=self.parse(_resolve(min) if value is None else value), **style)
        self.unit = unit

    def bounds(self):
        low,high,step,digits=map(_resolve,(self.min,self.max,self.step,self.decimals))
        if not all(map(isfinite,(low,high,step))) or low>=high or step<=0 or not isinstance(digits,int) or not 0<=digits<=12:
            raise ValueError("Invalid range, step or decimal precision")
        return dict(min=low,max=high,step=step,decimals=digits)

    def parse(self, raw):
        v = float(raw)
        b=self.bounds()
        if not b["min"] <= v <= b["max"]:
            raise ValueError(f"Expected {b['min']} through {b['max']}")
        return max(b["min"], min(b["max"], round(v,b["decimals"])))


class slider(number):
    """Continuous range editor with an exact numeric entry."""


# Visual properties belong to placements. A shared control retains just one value and action set.
STYLE = frozenset("width height min_width max_width min_height max_height size color background "
                  "font_size font_weight radius padding align variant visible enabled gap priority grow shrink wrap sticky density role overflow margin border border_width border_style border_side opacity font_family line_height hover focus pressed disabled".split())


def _style(properties: dict) -> dict:
    unknown = set(properties) - STYLE
    if unknown:
        raise ValueError("Unsupported style: " + ", ".join(sorted(unknown)))
    return properties


class Style(dict):
    """A reusable set of placement options. Pass it using **style."""
    def __init__(self,**properties):
        super().__init__(_style(properties))


class Layout:
    """An ordered layout tree. Only leaf views register devices."""

    def __init__(self, kind, children, **options):
        if not children and kind!="decor":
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
    return Layout("menu", items, icon=icon, tooltip=tooltip, navigation=style.pop("navigation",""),**_style(style))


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
    return Layout("tabs", tuple(pages.values()), captions=list(pages), navigation=style.pop("navigation",""),**_style(style))


def split(first, second, *, ratio=.5, vertical=False, **style):
    if not 0 < ratio < 1:
        raise ValueError("Split ratio must lie between 0 and 1")
    return Layout("split", (first, second), ratio=ratio, vertical=vertical, **_style(style))


def scroll(*items, height=240, **style):
    return Layout("scroll", items, height=height, **_style(style))


def stack(*items, **style):
    return Layout("stack", items, **_style(style))


def canvas(*, width: int, height: int, items, scale="width", **style):
    """Choose legacy width scaling, bounded fit or unscaled scrollable geometry."""
    if scale not in ("width","fit","none"):
        raise ValueError("Invalid canvas scale")
    if width <= 0 or height <= 0:
        raise ValueError("Canvas size must be positive")
    return Layout("canvas", items, design_width=width, design_height=height, scale=scale, **_style(style))


def place(item, *, x=0, y=0, anchor="top-left", z=0, **style):
    """Offsets accept design pixels or percentages. Anchor selects the aligned point."""
    return Layout("place", (item,), x=x, y=y, anchor=anchor, z=z, **_style(style))


def window(name: str = "", *items, title="", width=800, height=560, min_width=320,
           min_height=200, remember=True, maximized=False, fullscreen=False):
    """Unnamed options configure App's dashboard. Named windows remain separate views."""
    if not name and not items:
        if not (320<=min_width<=width<=16384 and 200<=min_height<=height<=16384):
            raise ValueError("Invalid window bounds")
        return dict(width=int(width),height=int(height),min_width=int(min_width),min_height=int(min_height),
                    remember=remember,maximized=maximized,fullscreen=fullscreen)

    if not name.isascii() or not name.isidentifier() or name == "dashboard" or min(width,height)<160:
        raise ValueError("Expected a unique ASCII window name and size >= 160")
    return Layout("window", items, name=name, title=title or name, width=width, height=height)


class Form:
    """Compile visual structure once, then publish live values in document order."""
    page = Path(__file__).resolve().parents[2] / "web/controls.html"
    refresh_seconds = .08

    def __init__(self, *items, bindings=None,styles=None):
        self.styles=styles or {}
        self.refresh_seconds=type(self).refresh_seconds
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
        readout_ids=set()
        def visit(item, parent):
            index = len(records)
            if isinstance(item, Layout):
                if item.kind == "window":
                    raise ValueError("Use window at the top level")
                static = dict(parent=parent, kind=item.kind)
                for key, prop in {**self.styles.get(item.kind,{}),**item.options}.items():
                    if _bound(prop):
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
            if item.kind=="custom" and getattr(widget,"history",False):
                # The wait excludes serialization and renderer acknowledgement time.
                self.refresh_seconds=min(self.refresh_seconds,1/60)
            previous = next((k for k,v in {**self.bindings, **self.devices}.items() if v is widget), "")
            name = previous or item.name or f"control_{len(self.devices)+1}"
            if name[0].isdigit():
                name = "control_"+name
            if name in self.devices and widget is not self.devices[name]:
                raise ValueError("Duplicate control name: "+name)
            if name in self.bindings and widget is not self.bindings[name]:
                raise ValueError("Conflicting device: "+name)
            self.devices[name] = widget
            spec = dict(parent=parent, kind=item.kind, name=name, **{**self.styles.get(item.kind,{}),**item.options})
            # Presentation identity is independent from the snapshot and action owner.
            if item.kind in ("readout","indicator","table","log","level","events","progress"):
                identity=item.name or name+"."+item.options["field"]
                # A resource may supply the same default name for several placements.
                if identity in readout_ids:
                    identity+="."+item.options["field"]
                if identity in readout_ids:
                    identity+="_"+str(index)
                readout_ids.add(identity)
                spec["view_id"]=identity
            # Shared views are eligible if any of their placements is enabled.
            gate = []
            ancestor = parent
            while ancestor>=0:
                parent_spec = dict(parse_qsl(records[ancestor][0]))
                rule = self.conditions.get((window_name,ancestor),{}).get("enabled")
                gate.append(rule if rule else parent_spec.get("enabled")!="False")
                if isinstance(widget,hold_button):
                    gate.append(self.conditions.get((window_name,ancestor),{}).get("visible",parent_spec.get("visible")!="False"))
                ancestor = int(parent_spec["parent"])
            if isinstance(widget,Control) and item.kind not in ("readout","indicator","table","log","level","events","progress"):
                self.gates.setdefault(name,[]).append(gate)
            if item.kind=="parameter_grid":
                for method in ("edit","submit_row","write","read_rows","load","reset"):
                    self.gates.setdefault(name+"."+method,[]).append(gate)
            if item.kind in ("matrix","custom","repeat"):
                self.gates.setdefault(name+".invoke",[]).append(gate)
            if item.kind=="command":
                self.gates.setdefault(name+"."+item.options["method"],[]).append(gate)
            if isinstance(widget, Control):
                for key in ("label","unit","placeholder"):
                    if hasattr(widget,key):
                        spec[key]=getattr(widget,key)
            for k,v in tuple(spec.items()):
                if _bound(v):
                    self.conditions.setdefault((window_name,index),{})[k]=v
                    del spec[k]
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
            if item and item.kind in ("parameter_state","matrix","parameter_grid","custom","repeat"):
                if item.kind=="custom" and getattr(item.device,"history",False):
                    value=item.device.encode_history(state)
                else:
                    value = json.dumps(state,ensure_ascii=False)
            if item and item.kind in ("log","events"):
                value = value[-item.options["limit"]:]
            if item and item.kind in ("table","log","events"):
                value = json.dumps(value, ensure_ascii=False, allow_nan=False)
            if item and isinstance(item.device, Control):
                props={k:state[k] for k in ("label","unit","placeholder","choices","captions","min","max","step","decimals") if k in state}
                spec+="&"+urlencode(props,doseq=True)
                spec += "&"+urlencode({k:state[k] for k in ("enabled","visible","readonly","reason") if k in state})
                if item.kind=="button" and not state.get("enabled",True):
                    value = "disabled"
            if (window_name,index) in self.conditions:
                spec += "&"+urlencode({k:_resolve(fn) for k,fn in self.conditions[window_name,index].items()},doseq=True)
            fields.extend([spec, str(value), state.get("action_error","")])
        return fields

# Semantic layouts compile to the same placement tree as manually arranged controls.
def metrics(*items, **style):
    return Layout("metrics",items,**_style(style))


def statusbar(*items, **style):
    return Layout("strip",items,**_style(style))


def drawer(title,*items,overlay=False,**style):
    return Layout("drawer",items,overlay=overlay,title=title,navigation=style.pop("navigation",""),**_style(style))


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


def task(device,field="progress",label="",*,cancel=None,retry=None,maximum=100,**style):
    """Progress and application-owned actions. The device checks whether each is allowed."""
    parts=[progress(device,field,label,maximum=maximum)]
    for method,caption in ((cancel,"@tr:task_cancel"),(retry,"@tr:task_retry")):
        if method:
            parts.append(command(device,method,caption))
    return column(*parts,**style)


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
        self.ticket=0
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

    def invalidate(self):
        """Retire device evidence and all outstanding replies on a target change."""
        self.ticket+=1
        self.confirmed=self.pending=None
        self.error=""
        for name,field in self.fields.items():field.set_state(self.initial[name])

    def confirm(self,values,ticket=None):
        """Only device evidence advances the confirmed values."""
        if ticket is not None and (ticket!=self.ticket or self.pending is None):return False
        if ticket is None and self.ticket>0:return False
        previous=self.pending
        self.confirmed = self.validate(values)
        self.pending = None
        self.error = "Readback mismatch" if previous and self.confirmed!=previous else ""

        return True

    def reject(self,reason,ticket=None):
        if ticket is not None and (ticket!=self.ticket or self.pending is None):return False
        if ticket is None:return False
        self.pending = None
        self.error = str(reason)
        return True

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

    def _refresh(self):
        values=self.read()
        self.confirmed=self.validate(values)
        self.error=""

    @expose
    def refresh(self):
        if not self.read:
            raise ValueError("No read callback")
        if self.pending is not None:raise ValueError("Awaiting device acknowledgment")
        self._refresh()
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
        self.ticket+=1
        self.pending = self.validate(self.values() if not key else {**self.confirmed,key:self.fields[key].value})
        try:
            reply = self.submit(self.pending.copy())
            if reply is not None:
                self.confirm(reply,self.ticket)
        except Exception as exc:
            self.reject(exc,self.ticket)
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


class hold_button(Control):
    """Momentary action. The owner must independently time out motion on link loss."""
    def __init__(self,label,*,on_press,on_release,timeout_ms=1500,**options):
        if not callable(on_press) or not callable(on_release) or not 100<=timeout_ms<=10000:
            raise ValueError("Supply callbacks and a 100..10000 ms maximum hold")
        super().__init__(label,value=False,**options)
        self.start,self.stop,self.timeout_ms=on_press,on_release,timeout_ms
        self.deadline=0
        self.owner=""

    def view(self,**style):
        return View(self,"button",name=self.name,hold=True,**{**self.style,**_style(style)})

    @expose
    def press(self,ms:int=0,token=""):
        """Start once. Repeated messages cannot extend the hard deadline."""
        self.authorize()
        if self.value or not self.flags()["visible"] or not 0<=ms<=self.timeout_ms:
            raise ValueError("Hold busy, hidden or duration outside limits")
        self.owner=token
        self.deadline=time.monotonic()+(ms or self.timeout_ms)/1000
        self.value=True
        try:
            self.start()
        except Exception:
            self.release()
            raise

    @expose
    def release(self,token=""):
        """Stop even after a lock. Ignore stale pointer-up events from other views."""
        if self.value and (not token or token==self.owner):
            self.value=False
            self.stop()

    def tick(self,form,name):
        if not self.value:
            return
        try:
            if form:
                form.authorize(name+".press")
            self.authorize()
            if self.flags()["visible"] and time.monotonic()<self.deadline:
                return
        except Exception:
            pass
        self.release()

    def close(self):
        self.release()
        super().close()


def workspace(*,center,left=None,right=None,toolbar=None,bottom=None,breakpoints=(780,1120),
              density="standard",navigation="",**style):
    """Keep center and primary controls mounted while side regions collapse."""
    if density=="normal":density="standard"
    narrow,wide=breakpoints
    if not 320<=narrow<wide or density not in ("compact","standard","comfortable"):
        raise ValueError("Invalid workspace breakpoints or density")
    regions=[]
    for role,content in (("top",toolbar),("left",left),("center",center),("right",right),("bottom",bottom)):
        if content is not None:
            regions.append(Layout("region",(_area(content),),role=role))
    if center is None:
        raise ValueError("Supply workspace center")
    return Layout("workspace",regions,navigation=navigation,narrow=narrow,wide=wide,density=density,**_style(style))


def modes(pages,*,current,**style):
    """Switch mounted regions from a business key, preserving drafts and streams."""
    return Layout("modes",[Layout("mode",(_area(page),),visible=lambda key=key:current()==key,
                                  enabled=lambda key=key:current()==key) for key,page in pages.items()],**_style(style))


class ParameterGrid(Parameters):
    """Keyed partial transactions. Only an explicit reply can confirm a device value."""
    def __init__(self,fields,read,write,source=None):
        if source is not None and fields:
            raise ValueError("Choose fixed fields or a keyed source")
        self.source=source
        self.ticket=0
        self.transaction=None
        if source is None:
            super().__init__(*fields,apply=write,read=read)
        else:
            self.fields,self.initial={},{}
            self.submit,self.read=write,read
            self.pending=self.confirmed=None
            self.error=""
        self.context=None
        self.selected=None
        self.acknowledged=False
        self.actual={}
        self.failures={}
        self.edited=set()
        if not all(isinstance(f,text) for f in fields):
            raise TypeError("Use named parameter editors")
        self.sync()

    def invalidate(self):
        """Call on disconnect or device switch, before accepting another reply."""
        if hasattr(self,"bridge"):self.bridge.close()
        self.ticket+=1
        self.transaction=None
        self.actual.clear()
        self.failures.clear()
        self.edited.clear()
        for k,f in self.fields.items():
            f.set_state(self.initial[k])

    def sync(self):
        """A source yields named editors. Preserve valid drafts across reordering."""
        if self.source is None:return
        rows=list(self.source())
        if not all(isinstance(f,text) and f.name for f in rows):
            raise ValueError("Expected named editors")
        fields={f.name:f for f in rows}
        if len(fields)!=len(rows):raise ValueError("Duplicate parameter")
        if tuple(self.fields.items())==tuple(fields.items()):return
        keep=set()
        initial={}
        for k,f in fields.items():
            old=self.fields.get(k)
            initial[k]=f.value
            if type(f) is type(old):
                try:
                    if k in self.actual:f.parse(self.actual[k])
                    if k in self.edited:f.set_state(f.parse(old.value))
                    keep.add(k)
                    if old is f:initial[k]=self.initial[k]
                except ValueError:
                    pass
        for k in self.fields.keys()-keep:
            self.actual.pop(k,None)
            self.failures.pop(k,None)
            self.edited.discard(k)
            if self.transaction and k in self.transaction[0]:
                if hasattr(self,"bridge"):self.bridge.close()
                self.ticket+=1
                self.transaction=None
        self.fields,self.initial=fields,initial
        if self.selected not in fields:self.selected=None

    def keys_for(self,key):
        self.sync()
        if key and key not in self.fields:
            raise ValueError("Unknown parameter")
        return [key] if key else list(self.fields)

    @expose
    def edit(self,key,value):
        """Draft only. No change callback or device write on an editor event."""
        self.sync()
        f=self.fields[key]
        f.authorize()
        f.set_state(value)
        self.edited.add(key)
        self.failures.pop(key,None)

    @expose
    def submit_row(self,key,value):
        """Validate and commit the same submitted value in one dispatch."""
        self.edit(key,value)
        self.write(key)

    def transact(self,keys,values=None):
        """The adapter returns a mapping. Missing or invalid rows fail independently."""
        if not keys:
            raise ValueError("No changed writable parameters")
        if self.transaction:raise ValueError("Readback pending")
        try:
            self.ticket+=1
            self.acknowledged=False
            self.transaction=(keys,values)
            reply=self.read(tuple(keys)) if values is None else self.submit(values.copy())
            if reply is None:return
            self.resolve(self.ticket,reply)
        except Exception as exc:
            if not self.transaction:raise
            self.transaction=None
            self.failures.update(dict.fromkeys(keys,str(exc)))
            raise

    def connect(self,app,send,*,timeout=5):
        """Attach a device dispatcher accepting (token, operation, payload) on the app thread."""
        ticket=None
        def dispatch(operation,payload):
            nonlocal ticket
            ticket=self.ticket
            bridge.request((operation,payload))
        bridge=app.transaction(lambda token,item:send(token,*item),target=lambda:(self.context,self.ticket),
                               timeout=timeout,on_done=lambda token,reply:self.resolve(ticket,reply),
                               on_ack=lambda token:self.acknowledge(ticket),
                               on_error=lambda token,reason:self.cancel(reason,ticket))
        self.bridge=bridge
        self.read=lambda keys:dispatch("read",keys)
        self.submit=lambda values:dispatch("write",values)
        return bridge

    def background(self,app,*,timeout=None):
        """Run keyed I/O off the UI thread. Return actual readbacks from the callbacks."""
        read,write=self.read,self.submit
        def defer(fn,request):
            ticket=self.ticket
            app.submit(lambda:fn(request),timeout=timeout,
                       on_done=lambda rows:self.resolve(ticket,rows),
                       on_error=lambda reason:self.cancel(reason,ticket))
        if read:self.read=lambda keys:defer(read,keys)
        if write:self.submit=lambda values:defer(write,values)
        return self

    def changes(self):
        """Iterate typed, edited values in current display order."""
        self.sync()
        return {k:f.value for k,f in self.fields.items() if k in self.edited and self.actual.get(k)!=f.value}

    def bind(self,context):
        """Change target generation before accepting a reply for this device."""
        if self.context!=context:
            self.invalidate()
            self.context=context
            self.selected=None

    @expose
    def select(self,key):
        self.sync()
        if key not in self.fields:raise KeyError(key)
        self.selected=key

    def acknowledge(self,ticket):
        if not self.transaction or ticket!=self.ticket:return False
        self.acknowledged=True
        return True

    def cancel(self,reason="Cancelled",ticket=None):
        """Retire only this transaction. Preserve edits and last observed values."""
        if not self.transaction or (ticket is not None and ticket!=self.ticket):return False
        keys,_=self.transaction
        if hasattr(self,"bridge"):self.bridge.close()
        self.transaction=None
        self.ticket+=1
        self.failures.update(dict.fromkeys(keys,str(reason)))
        return True

    def reject(self,reason,ticket=None):
        return self.cancel(reason,ticket)

    def resolve(self,ticket,reply):
        """Complete a deferred transaction on the app thread with its original ticket."""
        self.sync()
        if not self.transaction or ticket!=self.ticket:return False
        if hasattr(self,"bridge"):self.bridge.close()
        keys,values=self.transaction
        self.transaction=None
        if not isinstance(reply,dict):
            self.failures.update(dict.fromkeys(keys,"Expected keyed readback"))
            raise ValueError("Expected keyed readback")
        for key in keys:
            try:
                if key not in reply:
                    raise ValueError("Missing readback")
                f=self.fields[key]
                current=self.actual[key]=f.parse(reply[key])
                if values is not None and current!=values[key]:
                    raise ValueError("Readback mismatch")
                if key not in self.edited or f.value==current:
                    f.set_state(current)
                    self.edited.discard(key)
                self.failures.pop(key,None)
            except (TypeError,ValueError) as exc:
                self.failures[key]=str(exc)
        if any(k in self.failures for k in keys):
            raise ValueError("Readback failed: "+", ".join(k for k in keys if k in self.failures))

        return True

    @expose
    def read_rows(self,key=""):
        self.transact(self.keys_for(key))

    @expose
    def write(self,key=""):
        changed={k:self.fields[k].value for k in self.keys_for(key)
                 if k in self.edited and self.actual.get(k)!=self.fields[k].value}
        for k in changed:
            self.fields[k].authorize()
            if not self.fields[k].flags()["visible"]:
                raise ValueError("Hidden parameter")
        self.transact(list(changed),changed)

    # Do not inherit the whole-bank CLI actions: this adapter uses keyed callbacks.
    apply=refresh=None

    def restore(self,values):
        parsed=self.validate(values)
        for k,f in self.fields.items():
            if parsed[k]!=f.value:
                f.authorize()
        for k,f in self.fields.items():
            if parsed[k]!=f.value:
                self.edit(k,parsed[k])

    @expose
    def reset(self):
        for key in self.edited:
            self.fields[key].set_state(self.actual.get(key,self.initial[key]))
        self.edited.clear()
        self.failures.clear()

    def state(self):
        self.sync()
        return dict(ticket=self.ticket,pending=bool(self.transaction),selected=self.selected,acknowledged=bool(self.transaction and self.acknowledged),
                    rows=[dict(key=k,label=_resolve(f.label),unit=_resolve(f.unit),value=f.value,current=self.actual.get(k),
                               choices=f.options() if isinstance(f,select) else None,
                               toggle=isinstance(f,switch),bounds=f.bounds() if isinstance(f,number) else None,
                               dirty=k in self.edited and f.value!=self.actual.get(k),
                               error=self.failures.get(k,""),numeric=isinstance(f,number),**f.flags())
                          for k,f in self.fields.items()])


def parameter_table(*fields,read=None,write=None,source=None,model=None,name="parameters",**style):
    """Batch read(keys) and write(changes) return mappings of actual device values."""
    if model and (fields or read or write or source):raise ValueError("Model already owns its fields and callbacks")
    return View(model or ParameterGrid(fields,read,write,source),"parameter_grid",name=name,**_style(style))


def parameter(label,*,name,read,apply,**options):
    """One compact numeric draft with explicit scalar read and write callbacks."""
    field=number(label,name=name,**options)
    return parameter_table(field,read=lambda keys:{name:read()},write=lambda values:{name:apply(values[name])},
                           name=name+"_parameter",role="single")


def section(title,*items,appearance="divided",tools=(),**style):
    """Group related controls with an optional heading toolbar."""
    if appearance not in ("plain","divided","outlined","filled","inset","raised","collapsible"):
        raise ValueError("Unknown section appearance")
    if appearance=="collapsible":
        return drawer(title,*tools,*items,**style)
    header=toolbar(heading(title),*tools) if tools else heading(title)
    return Layout("section",(header,*items),appearance=appearance,**_style(style))


def box(*items,**style):
    """Neutral layout with optional border, spacing and inherited typography."""
    return Layout("box",items,**_style(style))


def frame(*items,**style):
    return box(*items,**{"border":"border","padding":10,"radius":6,**style})


def overlay(*items,**style):
    return Layout("stack",items,**_style(style))


def dialog(title,*items,**style):
    """An explicit local modal with a keyboard-accessible close action."""
    return Layout("dialog",items,title=title,navigation=style.pop("navigation",""),**_style(style))


def popover(title,*items,**style):
    return Layout("popover",items,title=title,navigation=style.pop("navigation",""),**_style(style))


def divider(*,vertical=False,**style):
    return Layout("decor",(),element="divider",vertical=vertical,**_style(style))


def spacer(size=None,**style):
    defaults={"grow":1} if size is None else {"min_height":size,"min_width":size}
    return Layout("decor",(),element="spacer",**_style({**defaults,**style}))


def text_label(text,**style):
    return Layout("decor",(),element="label",text=text,**_style(style))


def heading(text,*,level=2,**style):
    if level not in range(1,7):
        raise ValueError("Use a heading level from 1 to 6")
    return Layout("decor",(),element="h"+str(level),text=text,**_style(style))


def caption(text,**style):
    return Layout("decor",(),element="caption",text=text,**_style(style))


def badge(text,**style):
    return Layout("decor",(),element="badge",text=text,**_style(style))


def icon(name,*,title="",**style):
    return Layout("decor",(),element="icon",glyph=name,title=title,**_style(style))


def image(source,*,alt="",**style):
    import base64,mimetypes
    mime=mimetypes.guess_type(str(source))[0]
    if not mime or not mime.startswith("image/"):
        raise ValueError("Expected a local image")
    data=base64.b64encode(Path(source).read_bytes()).decode("ascii")
    return Layout("decor",(),element="image",src=f"data:{mime};base64,{data}",title=alt,**_style(style))


def template(source,**slots):
    """Compile structural HTML with named corig-slot elements into live official controls."""
    from corig.components import compose
    return compose(source,slots)


def custom(source=None,*,html=None,state=None,actions=None,name="",**style):
    """Mount a self-contained local HTML panel with named actions and JSON state."""
    from corig.components import Panel
    if (source is None)==(html is None):raise ValueError("Supply one panel path or HTML document")
    panel=Panel(source if html is None else html,state,actions)
    return View(panel,"custom",name=name,html=panel.html,**_style(style))


def repeat(items,*,key,render,name="",**style):
    """Repeat a control group by stable key. Bind changing fields to live data."""
    from corig.components import Repeater
    return View(Repeater(items,key,render),"repeat",name=name,**_style(style))


class hexadecimal(text):
    """Unsigned hexadecimal parameter with a fixed byte width."""
    def __init__(self,label,*,size=2,value="0",**options):
        if not isinstance(size,int) or not 1<=size<=32:raise ValueError("Invalid byte width")
        self.size=size
        super().__init__(label,value=self.parse(value),**options)

    def parse(self,raw):
        n=int(raw,16) if isinstance(raw,str) else int(raw)
        if not 0<=n<1<<(8*self.size):raise ValueError("Hex value out of range")
        return f"0x{n:0{2*self.size}X}"


def shell(content,*,toolbar=None,status=None,settings=True,**style):
    """One global settings anchor around multiple mounted workspaces."""
    children=[_area(x) for x in (toolbar,content,status) if x is not None]
    return Layout("shell",children,settings=settings,**_style(style))


def form(*pairs,**style):
    """Align pairs of label views and editors, allowing the value column to grow."""
    return Layout("form",[row(label,editor) for label,editor in pairs],**_style(style))


def inspector(*items,**style):
    """Scrollable side panel with a boundary toward adjacent content."""
    return Layout("inspector",items,**_style(style))


def notice(*items,**style):
    """Inline message with optional actions."""
    return Layout("notice",items,**_style(style))
