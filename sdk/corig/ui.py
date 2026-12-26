"""Small auto-layout Web controls. UI events and CLI actions share the same instances."""
from collections.abc import Callable, Mapping
import copy
from math import isfinite
from pathlib import Path
import re
import time
import json
from urllib.parse import urlencode, parse_qsl

from corig import action as expose
from corig.monitoring import Matrix, action, columns as columns, matrix, plot as _plot, status as status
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
        if "tone" in self.style:
            tone=_resolve(self.style["tone"])
            if tone is not None:data["tone"]=tone
        if isinstance(self,select):
            keys,captions=self.options()
            data.update(choices=keys,captions=captions)
            if data["value"] not in keys:
                # A retired option is no longer the current value. Keeping the old
                # identity would resurrect it if the callable later offers it again.
                data["value"]=""
                self.value=""
        if isinstance(self,number):
            data.update(self.bounds())
        return data

    def close(self) -> None:
        self._handlers.clear()


def sync_state(*changes):
    """Validate a batch on the application thread before publishing any field."""
    ready=[]
    for control,value in changes:
        if isinstance(control,_FileRow):
            control=control.path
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
        captions=tuple(str(_resolve(caption)) for caption in source.values()) if isinstance(source,dict) else tuple(_resolve(self.captions))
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


class _BoundSwitch(switch):
    """Switch that reads current controller state and delegates changes back."""
    def __init__(self,label,*,name,read,on_change,**style):
        self._read,self._on_change=read,on_change
        super().__init__(label,name=name,value=False,**style)

    def view(self,**style):
        return View(self,"switch",name=self.name,**{**self.style,**_style(style)})

    def state(self):
        data=super().state()
        data["value"]=bool(self._read())
        return data

    @expose
    def set_value(self,value):
        self.authorize()
        updated=self.parse(value)
        if updated!=bool(self._read()):
            self._on_change(updated)


class _BoundNumber(number):
    """Numeric input that reflects a controller value and validates a new one."""
    def __init__(self,label,*,name,read,on_change,**options):
        self._read,self._on_change=read,on_change
        super().__init__(label,name=name,value=read(),**options)

    def view(self,**style):
        return View(self,"number",name=self.name,**{**self.style,**_style(style)})

    def state(self):
        data=super().state()
        data["value"]=self._read()
        return data

    @expose
    def set_value(self,value):
        self.authorize()
        updated=self.parse(value)
        if updated!=self._read():
            self._on_change(updated)


class slider(number):
    """Continuous range editor with an exact numeric entry."""


# Visual properties belong to placements. A shared control retains just one value and action set.
STYLE = frozenset("width height min_width max_width min_height max_height size tone precision tooltip color background grid_column_min "
                  "font_size font_weight radius padding align variant visible enabled gap priority grow shrink wrap sticky density role overflow margin border border_width border_style border_side opacity font_family line_height hover focus pressed disabled label_style unit_style value_style header_style cell_style title_style input_style icon_style track_style toolbar_style".split())


def _style(properties: dict) -> dict:
    digits=properties.get("precision")
    if digits is not None and (type(digits) is not int or not 0<=digits<=12):
        raise ValueError("Expected precision 0..12")
    unknown = set(properties) - STYLE
    if unknown:
        raise ValueError("Unsupported style: " + ", ".join(sorted(unknown)))
    if "grid_column_min" in properties:
        properties=dict(properties)
        properties["grid_column_min"]=_positive_pixels("Grid min_column_width",properties["grid_column_min"])
    result=dict(properties)
    for key,value in properties.items():
        if key.endswith("_style") and key!="border_style":
            if isinstance(value,str):value=json.loads(value)
            if not isinstance(value,dict) or set(value)-{"font_size","font_weight","color","background","font_family","padding","radius","line_height"}:
                raise ValueError("Invalid presentation properties: "+key)
            result[key]=json.dumps(value,allow_nan=False)
    return result


def _positive_pixels(name, value):
    """Validate a numeric CSS pixel layout option without accepting strings or booleans."""
    if isinstance(value, bool) or not isinstance(value, (int, float)) or (isinstance(value, float) and not isfinite(value)):
        raise ValueError(f"{name} must be a finite number of CSS pixels")
    if value <= 0:
        raise ValueError(f"{name} must be positive CSS pixels")
    return value


def _window_pixels(name, value, low, high):
    """Validate one integral window dimension and name the failing bound."""
    if (isinstance(value, bool) or not isinstance(value, (int, float))
            or (isinstance(value, float) and not isfinite(value)) or value != int(value)):
        raise ValueError(f"{name} must be an integer number of CSS pixels, got {value!r}")
    value = int(value)
    if not low <= value <= high:
        raise ValueError(f"{name} {value} must be between {low} and {high} CSS pixels")
    return value


_TRACK_KEYWORDS = {"auto", "min-content", "max-content"}
_TRACK_SIZE = re.compile(r"^(?:[0-9]+(?:\.[0-9]+)?|\.[0-9]+)(?:px|fr|%|rem|em|vw|vh|vmin|vmax|ch|ex|cm|mm|in|pt|pc|q)$", re.I)
_TRACK_NUMBER = re.compile(r"^(?:[0-9]+(?:\.[0-9]+)?|\.[0-9]+)$")
_TRACK_FUNCTION = re.compile(r"^(?:minmax|fit-content|calc|clamp|repeat|var)\([A-Za-z0-9.%+*/(),\s-]+\)$", re.I)


def _tracks(label, tracks, count):
    """Validate grid tracks: positive pixel numbers or one safe CSS track token each."""
    if isinstance(tracks, (str, bytes)) or not isinstance(tracks, (list, tuple)):
        raise ValueError(f"{label} must be a list or tuple with one value per item")
    if tracks and len(tracks) != count:
        raise ValueError(f"Supply one {label} per item")
    message=f"{label} entries must be positive CSS pixels or CSS track tokens (px, fr, auto, percentages, minmax, fit-content, calc)"
    for track in tracks:
        if isinstance(track, bool):
            raise ValueError(message)
        if isinstance(track, (int, float)):
            if (isinstance(track, float) and not isfinite(track)) or track <= 0:
                raise ValueError(message)
            continue
        if not isinstance(track, str):
            raise ValueError(message)
        token=track.strip()
        if not token or (token.lower() not in _TRACK_KEYWORDS and not _TRACK_SIZE.fullmatch(token)
                and not _TRACK_NUMBER.fullmatch(token) and not _TRACK_FUNCTION.fullmatch(token)):
            raise ValueError(f"{message}; got {track!r}")
        if _TRACK_NUMBER.fullmatch(token) and float(token)<=0:
            raise ValueError(f"{message}; got {track!r}")
        if _TRACK_SIZE.fullmatch(token) and float(re.match(r"^[0-9.]+", token).group())<=0:
            raise ValueError(f"{message}; got {track!r}")
    return tracks


class Style(dict):
    """A reusable set of placement options. Pass it using **style."""
    def __init__(self,**properties):
        super().__init__(_style(properties))


class Layout:
    """An ordered layout tree. Only leaf views register devices."""

    def __init__(self, kind, children, **options):
        if not children and kind not in ("decor", "host"):
            raise ValueError("Empty layout: "+kind)
        if isinstance(options.get("title"),(Layout,Control,View)):
            raise TypeError("Expected a text title. Put controls in the section body or tools.")
        self.kind, self.children, self.options = kind, children, options


class View:
    """A display of an existing resource. Repeat views freely across groups and windows."""

    def __init__(self, device, kind, *, name="", **options):
        self.device, self.kind, self.name, self.options = device, kind, name, options


def readout(device, field: str, label: str, *, name="", unit="", **style):
    """Bind a public state field from any installed resource without a custom renderer."""
    return View(device, "readout", name=name, field=_field_path(field), label=label, unit=unit, **_style(style))


def command(device, method: str, label: str, *, name="", **style):
    """Bind a zero-argument action. Private Python methods cannot be invoked."""
    if not getattr(getattr(device, method, None), "__corig_action__", False):
        raise ValueError("Expected a public action: "+method)
    return View(device, "command", name=name, method=method, label=label, **_style(style))


def _field_path(field):
    """Validate a public state field path before binding a readout."""
    if not isinstance(field, str) or not field:
        raise ValueError("Expected a nonempty field path")
    parts = field.split(".")
    if any(not part or part.strip() != part for part in parts):
        raise ValueError("Expected nonempty field path segments")
    return field


def _gate_ok(rule):
    """Resolve one gate rule, accepting callable or static enabled flags."""
    value = rule() if callable(rule) else rule
    if isinstance(value, str):
        return value.strip().lower() not in ("", "false", "0", "none")
    return bool(value)


_MISSING_FIELD = object()


def _field_value(state, field):
    """Read a nested field, distinguishing a missing key from an invalid configuration."""
    value = state
    for part in _field_path(field).split("."):
        if value is None:
            return _MISSING_FIELD
        if not isinstance(value, Mapping):
            raise ValueError(f"Field path {field!r} crosses {type(value).__name__} at {part!r}")
        if part not in value:
            return _MISSING_FIELD
        value = value[part]
    return value


def instrument(*, workspace, toolbar=(), status=(), **style):
    """Fill a desktop window with one work area and optional compact bands."""
    toolbar = _band(toolbar)
    status = _band(status)
    top = Layout("tools", toolbar) if toolbar else None
    bottom = Layout("strip", status) if status else None
    return Layout("desk", [part for part in (top, workspace, bottom) if part], **_style(style))


def toolbar(*items, secondary=(), **style):
    """Keep primary actions available. Secondary actions fold into a menu on small surfaces."""
    primary=tuple(items)
    secondary=tuple(secondary)
    mounted=[]
    for item in (*primary,*secondary):
        if any(item is existing for existing in mounted):
            raise ValueError("Mount a toolbar control once, either primary or secondary")
        mounted.append(item)
    if secondary:primary=(*primary,Layout("adaptive",secondary))
    return Layout("toolbar", primary, **_style(style))


def menu(*items, icon="ellipsis", tooltip="@tr:more", **style):
    """Place infrequent actions in a keyboard-accessible disclosure."""
    return Layout("menu", items, icon=icon, tooltip=tooltip, navigation=style.pop("navigation",""),**_style(style))


def timeline(device, *, name="timeline", **style):
    """Show the active file, row cursor and speed on a seekable replay source."""
    return View(device, "timeline", name=name, **_style(style))


def indicator(device, field: str, label: str, *, name="", **style):
    """Display a state flag with a symbol and a translated value."""
    return View(device, "indicator", name=name, field=_field_path(field), label=label, **_style(style))


def group(title: str, *items, **style):
    return Layout("group", items, title=title, **_style(style))


def row(*items, widths=(), **style):
    _tracks("width", widths, len(items))
    return Layout("row", items, widths=widths, **_style(style))


def column(*items, heights=(), **style):
    _tracks("height", heights, len(items))
    return Layout("column", items, heights=heights, **_style(style))


def grid(*items, columns: int = 2, min_column_width=None, **style):
    """Lay out a responsive grid. columns is the maximum; the browser reduces it to fit the actual container using min_column_width CSS pixels (default 180)."""
    if isinstance(columns,bool) or not isinstance(columns, int) or columns < 1:
        raise ValueError("Grid needs a positive column count")
    if min_column_width is not None:
        style["grid_column_min"] = min_column_width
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
        width = _window_pixels("Window width", width, 320, 16384)
        height = _window_pixels("Window height", height, 200, 16384)
        min_width = _window_pixels("Window min_width", min_width, 320, 16384)
        min_height = _window_pixels("Window min_height", min_height, 200, 16384)
        if min_width > width:
            raise ValueError(f"Window min_width {min_width} cannot exceed width {width}")
        if min_height > height:
            raise ValueError(f"Window min_height {min_height} cannot exceed height {height}")
        return dict(width=width,height=height,min_width=min_width,min_height=min_height,
                    remember=remember,maximized=maximized,fullscreen=fullscreen)

    if (not isinstance(name, str) or not name or not name.isascii() or not name.isidentifier()
            or name == "dashboard"):
        raise ValueError("Window name must be a non-empty ASCII identifier other than 'dashboard'")
    width = _window_pixels("Window width", width, 160, 16384)
    height = _window_pixels("Window height", height, 160, 16384)
    return Layout("window", items, name=name, title=title or name, width=width, height=height)


def _selection_handler(view):
    """Validate selection against the current snapshot before notifying Python."""
    def select_rows(keys):
        try:
            ids=json.loads(keys)
        except (TypeError,ValueError):
            raise ValueError("Invalid selection") from None
        if not isinstance(ids,list) or any(isinstance(item,bool) or not isinstance(item,(str,int,float))
                or (isinstance(item,float) and not isfinite(item)) for item in ids):
            raise ValueError("Invalid selection: row keys must be strings or finite numbers")
        if len(set(ids))!=len(ids) or (view.options["selection"]=="single" and len(ids)>1):
            raise ValueError("Invalid selection")
        rows=view.device.state()
        for part in view.options["field"].split("."):rows=rows[part]
        try:
            current={r[view.options["row_key"]] for r in rows}
        except (TypeError,KeyError):
            raise ValueError("Invalid table row keys") from None
        if set(ids)-current:raise ValueError("Row no longer available")
        view.on_selection(ids)
    return select_rows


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
        self._host_slots = set()
        self.gates = {}
        self.table_actions = {}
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
        view_ids = set()
        if (len(items)==1 and isinstance(items[0], View) and items[0].kind=="waveform"
                and items[0].options["view"]=="plot" and "height" not in items[0].options):
            items = [instrument(workspace=items[0])]
        elif all(isinstance(i,(Control,View)) for i in items):
            items = [group("", *items)]
        for item in items:
            self._place(window_name, records, view_ids, item, -1)

    def _place(self, window_name, records, view_ids, item, parent):
        index = len(records)
        if isinstance(item, Layout):
            self._place_layout(window_name, records, view_ids, item, parent, index)
            return
        if isinstance(item,action):
            if not isinstance(item.target,Group):
                raise ValueError("Supply a table.current target")
            item=View(Matrix(item.target,[item],False,True),"matrix",name=item.name,standalone=True)
        if isinstance(item, Control):
            item = item.view()
        if not isinstance(item, View):
            raise TypeError("Expected a control, resource view or layout")
        self._place_view(window_name, records, view_ids, item, parent, index)

    def _place_layout(self, window_name, records, view_ids, item, parent, index):
        if item.kind == "window":
            raise ValueError("Use window at the top level")
        if item.kind == "host":
            if item.options.get("slot") != "settings" or item.children:
                raise ValueError("Invalid host entry")
            if window_name in self._host_slots:
                raise ValueError("Only one ui.settings() entry is allowed per window")
            self._host_slots.add(window_name)
        options={**self.styles.get(item.kind,{}),**item.options}
        # A default-fill HistoryChart inside a section/grid needs a definite height
        # host to fill; explicit height/overflow styles always win. In an active
        # workspace center this stretches the whole chart row instead of leaving
        # unused work-surface area below a 150px embedded frame.
        if (item.kind in ("grid","section") and "height" not in options
                and self._has_fill_history(item)):
            options["height"]="100%"
        static = dict(parent=parent, kind=item.kind)
        for key, prop in options.items():
            if _bound(prop):
                self.conditions.setdefault((window_name,index),{})[key] = prop
            else:
                static[key] = prop
        records.append((urlencode(static, doseq=True), "", None))
        for child in item.children:
            self._place(window_name, records, view_ids, child, index)

    def _has_fill_history(self,item):
        if isinstance(item,View):
            return (item.kind=="custom" and getattr(item.device,"history",False)
                    and item.options.get("mode","fill")=="fill" and not item.options.get("height"))
        if isinstance(item,Layout):
            return any(self._has_fill_history(child) for child in item.children)
        return False

    def _place_view(self, window_name, records, view_ids, item, parent, index):
        widget = item.device
        if item.kind=="custom" and getattr(widget,"history",False):
            # The wait excludes serialization and renderer acknowledgement time.
            self.refresh_seconds=min(self.refresh_seconds,1/60)
        name = self._register(widget, item)
        # Presentation identity is independent from the snapshot and action owner.
        spec = dict(parent=parent, kind=item.kind, name=name, **{**self.styles.get(item.kind,{}),**item.options})
        spec["view_id"] = self._view_identity(item, name, index, view_ids)
        if item.kind == "custom" and getattr(widget, "history", False):
            # A HistoryChart plot is the panel surface: expose its controls in the panel namespace.
            spec["root_scope"] = "panel"
        if isinstance(widget, Control):
            for key in ("label","unit","placeholder"):
                if hasattr(widget,key):
                    spec[key]=getattr(widget,key)
        if item.kind in ("readout","indicator","progress","level"):
            _field_path(item.options.get("field"))
        for k,v in tuple(spec.items()):
            if _bound(v):
                self.conditions.setdefault((window_name,index),{})[k]=v
                del spec[k]
        gate = self._gate(window_name, records, parent, widget, index, spec)
        self._add_view_gates(item, widget, name, gate, window_name, index, spec)
        self._add_view_stream(item, widget, name, window_name, index)
        records.append((urlencode(spec, doseq=True), name, item))

    def _register(self, widget, item):
        previous = next((k for k,v in {**self.bindings, **self.devices}.items() if v is widget), "")
        name = previous or item.name or f"control_{len(self.devices)+1}"
        if name[0].isdigit():
            name = "control_"+name
        if name in self.devices and widget is not self.devices[name]:
            raise ValueError("Duplicate control name: "+name)
        if name in self.bindings and widget is not self.bindings[name]:
            raise ValueError("Conflicting device: "+name)
        self.devices[name] = widget
        return name

    def _view_identity(self, item, name, index, identities):
        kind = item.kind
        if kind in ("readout","indicator","table","log","level","events","progress"):
            identity=item.name or name+"."+item.options["field"]
            # A resource may supply the same default name for several placements.
            if identity in identities:
                identity+="."+item.options["field"]
            if identity in identities:
                identity+="_"+str(index)
        else:
            existing = name+"."+item.options["method"] if kind=="command" else name
            requested = (item.name or name)+"."+item.options["method"] if kind=="command" else (item.name or name)
            identity = existing
            if identity in identities and requested!=existing and requested not in identities:
                identity = requested
            if identity in identities:
                identity+="_"+str(index)
        while identity in identities:
            identity+="_"
        identities.add(identity)
        return identity

    def _gate(self, window_name, records, parent, widget, index, spec):
        # Shared views are eligible if any of their placements is enabled.
        gate = []
        leaf = self.conditions.get((window_name,index), {})
        if "enabled" in leaf:
            gate.append(leaf["enabled"])
        elif "enabled" in spec:
            gate.append(spec["enabled"])
        if isinstance(widget, Control):
            gate.append(lambda widget=widget: widget.flags()["enabled"])
        if isinstance(widget, hold_button):
            if "visible" in leaf:
                gate.append(leaf["visible"])
            elif "visible" in spec:
                gate.append(spec["visible"])
        ancestor = parent
        while ancestor>=0:
            parent_spec = dict(parse_qsl(records[ancestor][0]))
            rules = self.conditions.get((window_name,ancestor),{})
            rule = rules.get("enabled")
            gate.append(rule if rule else parent_spec.get("enabled")!="False")
            if isinstance(widget,hold_button):
                gate.append(rules.get("visible",parent_spec.get("visible")!="False"))
            ancestor = int(parent_spec["parent"])
        return gate

    def _add_view_gates(self, item, widget, name, gate, window_name, index, spec):
        if isinstance(widget,Control) and item.kind not in ("readout","indicator","table","log","level","events","progress"):
            self.gates.setdefault(name,[]).append(gate)
        if item.kind=="table" and getattr(item,"on_selection",None):
            action_id=f"{name}.select_{window_name}_{index}"
            spec["selection_action"]=action_id
            self.table_actions[action_id]=_selection_handler(item)
            self.gates[action_id]=[gate]
        if item.kind=="parameter_grid":
            for method in ("edit","submit_row","write","read_rows","load","reset","export","retry_failed"):
                self.gates.setdefault(name+"."+method,[]).append(gate)
        if item.kind=="parameter_state":
            self.gates.setdefault(name+".apply",[]).append(gate)
        if item.kind=="matrix":
            for method in ("select","invoke","cancel"):
                self.gates.setdefault(name+"."+method,[]).append(gate)
        elif item.kind in ("custom","repeat"):
            self.gates.setdefault(name+".invoke",[]).append(gate)
        if item.kind=="serial":
            for method in ("scan","open","close"):
                self.gates.setdefault(name+"."+method,[]).append(gate)
        if item.kind=="timeline":
            for method in ("set_speed","seek"):
                self.gates.setdefault(name+"."+method,[]).append(gate)
        if item.kind=="command":
            self.gates.setdefault(name+"."+item.options["method"],[]).append(gate)

    def _add_view_stream(self, item, widget, name, window_name, index):
        if item.kind == "instrument":
            self.native[name] = widget
            panel = widget._panels[item.options["target"]]
            capacity = 32 if panel.key in ("scene", "sixdof", "attitude") else 4
            self.streams.setdefault(window_name, {})[index] = (capacity << 20, panel.display_frame)
        elif item.kind == "waveform":
            if item.options['view']=='plot':
                widget.has_plot = True
            self.streams.setdefault(window_name, {})[index] = (8 + 4096 * widget.channels * 4, widget.display_frame)

    def authorize(self,name):
        """Apply group locks to both automation and pointer dispatch."""
        gates = self.gates.get(name) or self.gates.get(name.partition(".")[0])
        if gates and not any(all(_gate_ok(test) for test in group) for group in gates):
            control = self.devices.get(name.partition(".")[0])
            if isinstance(control, Control):
                flags = control.flags()
                if not flags["enabled"] or flags["readonly"]:
                    raise ValueError(flags["reason"] or "Action unavailable in current state")
            raise ValueError("Group disabled")

    def apply_theme(self, colors: dict):
        for station in self.native:
            self.native[station]._request("palette", **colors)

    def fields(self, snapshot: dict, window_name="dashboard") -> list[str]:
        fields = []
        for index,(spec, name, item) in enumerate(self.records[window_name]):
            state = snapshot.get(name, {})
            value = state.get("value", "") if isinstance(state, Mapping) else ""
            if item and item.kind in ("readout", "indicator","progress","level"):
                value = _field_value(state, item.options["field"])
                if value is _MISSING_FIELD or value is None:
                    value = "—"
            elif item and item.kind in ("table","log","events"):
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
                                       format=item.device.export_path.rpartition(".")[2].lower(),
                                       meta=item.device.channel_meta()))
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
def meters(history,*,labels=None,limits=None,trend=True,keys=None,views=None,prefix="",**style):
    """Combine latest Series readings, open-ended thresholds and change direction.
    keys selects and orders channels, views replaces individual meters, prefix namespaces controls."""
    names = list(history.units if keys is None else keys)
    unknown = (set(names)|set(views or ()))-set(history.units)
    if unknown:
        raise ValueError("Unknown meter channels: "+", ".join(sorted(map(str,unknown))))
    def meter(key,unit):
        low,high=(limits or {}).get(key,(None,None))
        def tone():
            v,_=history.reading(key)
            if v is None:return "muted"
            if low is not None and v<low or high is not None and v>high:return "danger"
            return "normal"
        def display():
            v,delta=history.reading(key)
            if v is None:return "—"
            if not trend or delta is None:return v
            return f"{v} "+("↑" if delta>0 else "↓" if delta<0 else "→")
        return value((labels or {}).get(key,key),unit=unit,value=display,tone=tone,
                     name=prefix+key if prefix else "",**style)
    items=[views[key] if views and key in views else meter(key,history.units[key]) for key in names]
    return metrics(*items,**style)


def metrics(*items, **style):
    return Layout("metrics",items,**_style(style))


def statusbar(*items, **style):
    return Layout("strip",items,**_style(style))


def drawer(title,*items,overlay=False,**style):
    return Layout("drawer",items,overlay=overlay,title=title,navigation=style.pop("navigation",""),**_style(style))


def terminal(port, *, name="port", model=None, toolbar=None, center=None, bottom=None, **style):
    """Serial terminal. Pass a shared corig.traffic.Terminal to customize or feed offline bytes."""
    from corig.traffic import Terminal
    model=model or Terminal(port)
    if model.port is not port:
        raise ValueError("Terminal belongs to another connection")
    prefix="" if name=="port" else name+"_"
    if center is False or (isinstance(center,(list,tuple)) and not center):
        raise ValueError("ui.terminal requires a center region; use center=None for the default receive view or pass a nonempty view/layout")
    top=port.view(name=name) if toolbar is None else (None if toolbar is False else toolbar)
    if isinstance(top,(list,tuple)):
        top=Layout("toolbar",tuple(top)) if top else None
    middle=receive(model,prefix=prefix) if center is None else center
    lower=transmit(model,prefix=prefix) if bottom is None else (None if bottom is False else bottom)
    if isinstance(lower,(list,tuple)):
        lower=Layout("toolbar",tuple(lower)) if lower else None
    return workspace(toolbar=top,center=middle,bottom=lower,**style)


TERMINAL_FORMATS = {"text": "@tr:text", "hex": "HEX"}
TERMINAL_ENCODINGS = ("utf-8","gb18030","ascii","latin-1")
TERMINAL_ENDINGS = {"": "—", "\r\n": "CRLF", "\n": "LF", "\r": "CR"}


def _terminal_setting(model, side, name, default):
    """Read an independent RX/TX setting, keeping legacy shared attributes readable."""
    part = getattr(model, side, None)
    if part is not None and hasattr(part, name):
        return getattr(part, name)
    if hasattr(model, name):
        return getattr(model, name)
    return default


def _terminal_track(options, current):
    """Keep the model's current value selectable even when it is outside the presets."""
    if isinstance(options, dict):
        if current in options:
            return options
        escaped = current.encode("unicode_escape").decode("ascii") if isinstance(current, str) else str(current)
        return {**options, current: escaped}
    return options if current in options else (current, *options)


def _configure_terminal(model, side, **values):
    """Route format changes to the side model, with a legacy Terminal fallback."""
    part = getattr(model, side, None)
    configure = getattr(part, "configure", None)
    if callable(configure):
        configure(**values)
        return
    if "mode" in values:
        model.mode = values["mode"]
    if "codec" in values:
        model.buffer.encoding(values["codec"])
        model.codec = values["codec"]
    if "ending" in values and hasattr(model, "ending"):
        model.ending = values["ending"]


def receive_controls(model, *, prefix=""):
    """Return named receive controls for an external toolbar: format, encoding, save and clear.
    Format/encoding configure model.rx; save writes the current receive snapshot separately."""
    rx_mode = _terminal_setting(model,"rx","mode","text")
    rx_codec = _terminal_setting(model,"rx","codec","utf-8")
    mode = select("@tr:receive_format", _terminal_track(TERMINAL_FORMATS, rx_mode),
                  name=prefix+"format", value=rx_mode)
    codec = select("@tr:encoding", _terminal_track(TERMINAL_ENCODINGS, rx_codec),
                   name=prefix+"encoding", value=rx_codec)
    def configure_rx():
        _configure_terminal(model,"rx",mode=mode.value,codec=codec.value)
    mode.on_change(lambda value: configure_rx())
    codec.on_change(lambda value: configure_rx())
    clear=button("@tr:clear",name=prefix+"clear")
    clear.on_click(lambda:model.buffer.clear("rx"))
    save=button("@tr:save_receive",name=prefix+"save")
    def export():
        from corig import choose_file
        path=choose_file("txt",save=True)
        if path:model.save(path)
    save.on_click(export)
    return {"format":mode,"encoding":codec,"save":save,"clear":clear}


def receive_status(model):
    """Return default receive status readouts for an external status bar."""
    return (readout(model,"received","RX",unit="B"),readout(model.port,"tx_bytes","TX",unit="B"),
            readout(model,"discarded","@tr:discarded_bytes",unit="B"),readout(model,"error","@tr:error"))


def receive(model, *, prefix="", toolbar=None, status=None, log_tools=True, **style):
    """Bounded receive view with optional external composition.
    toolbar=False omits the native format/encoding/save/clear band; use receive_controls(model, prefix=prefix) to place those controls in an outer toolbar. status=False omits the RX/TX/error band; receive_status(model) returns its readouts. log_tools=False hides the inner log search/pause/copy/export bar as well. With toolbar=False and status=False the bare log View is returned."""
    if not isinstance(log_tools,bool):
        raise ValueError("log_tools must be true or false")
    if toolbar is None:
        toolbar=list(receive_controls(model,prefix=prefix).values())
    if status is None:
        status=receive_status(model)
    body=log(model,"lines",limit=2000,name=style.pop("name",prefix+"terminal"),tools=log_tools,**style)
    if toolbar is False and status is False:
        return body
    return instrument(toolbar=_band(toolbar),workspace=body,status=_band(status))


def transmit_controls(model, *, prefix="", placeholder="@tr:enter"):
    """Return named send controls for an external toolbar: message, period, format, encoding, ending, send and stop.
    Format, encoding and ending configure model.tx; zero period sends once."""
    message=text("@tr:payload",name=prefix+"message",placeholder=placeholder)
    period=number("@tr:period",name=prefix+"period",unit="ms",decimals=0,min=0,max=3600000,value=0)
    tx_mode = _terminal_setting(model,"tx","mode","text")
    tx_codec = _terminal_setting(model,"tx","codec","utf-8")
    tx_ending = _terminal_setting(model,"tx","ending","")
    mode=select("@tr:send_format",_terminal_track(TERMINAL_FORMATS,tx_mode),
                name=prefix+"tx_format",value=tx_mode)
    codec=select("@tr:encoding",_terminal_track(TERMINAL_ENCODINGS,tx_codec),
                 name=prefix+"tx_encoding",value=tx_codec)
    ending=select("@tr:newline",_terminal_track(TERMINAL_ENDINGS,tx_ending),
                  name=prefix+"tx_ending",value=tx_ending)
    def configure_tx_mode():
        _configure_terminal(model,"tx",mode=mode.value,codec=codec.value)
        ending.set_state(_terminal_setting(model,"tx","ending",ending.value))
    def configure_tx_format():
        _configure_terminal(model,"tx",mode=mode.value,codec=codec.value,ending=ending.value)
    mode.on_change(lambda value: configure_tx_mode())
    codec.on_change(lambda value: configure_tx_format())
    ending.on_change(lambda value: configure_tx_format())
    send=button("@tr:send",name=prefix+"send",enabled=lambda:bool(message.value and model.port.state()["connected"]))
    send.on_click(lambda:model.send(message.value,period.value/1000))
    stop=button("@tr:periodic_stop",name=prefix+"stop",enabled=lambda:model.state()["repeating"])
    stop.on_click(model.cancel)
    return {"message":message,"period":period,"format":mode,"encoding":codec,"ending":ending,"send":send,"stop":stop}


def transmit(model, *, prefix="", placeholder="@tr:enter", **style):
    """Compose the default send toolbar. Use transmit_controls(...) to split or regroup its controls externally."""
    return toolbar(*transmit_controls(model,prefix=prefix,placeholder=placeholder).values(),**style)


def connection(device,*actions,**style):
    """A serial connection view or an explicit collection of application-owned controls.
    Resource views accept variant and name options; actions join a toolbar around the view."""
    if isinstance(device,Control) or not hasattr(device,"view"):
        return toolbar(device,*actions,**style)
    if not actions:
        return device.view(**style)
    options={key:style.pop(key) for key in ("variant","name","show_baudrate","show_refresh") if key in style}
    return toolbar(device.view(**options),*actions,**style)


def actions(*items,**style):
    return Layout("actions",items,**_style(style))


def _area(content):
    if isinstance(content,dict):
        return tabs(content)
    if isinstance(content,(list,tuple)):
        return column(*content)
    return content


def _band(items):
    if items is None or items is False:
        return ()
    return tuple(items) if isinstance(items,(tuple,list)) else (items,)


def _validate_plot(signals, groups, *, unit, sample_rate_hz, window):
    """Reject unsupported plot combinations before renderer-specific errors leak."""
    from corig.series import Series as History, Selection as HistorySelection
    from corig.signals import Series as SignalSeries
    if groups is not None:
        if len(signals)!=1 or not isinstance(signals[0],Group):
            got=", ".join(type(value).__name__ for value in signals) or "nothing"
            raise ValueError("ui.plot(groups=...) requires exactly one corig.signals.Group; got "+got)
        if not isinstance(groups,(list,tuple)) or not groups:
            raise ValueError("groups must be a nonempty list or tuple of (label, field, ...) entries")
        available=signals[0].fields
        for entry in groups:
            if (not isinstance(entry,(list,tuple)) or len(entry)<2
                    or not isinstance(entry[0],str) or not entry[0].strip()):
                raise ValueError("Each groups entry must be (label, field, ...), with a nonempty label and at least one field")
            unknown=[str(key) for key in entry[1:] if key not in available]
            if unknown:
                raise ValueError("Unknown group field(s): "+", ".join(unknown)+"; available: "+", ".join(available))
        return
    if not signals:
        raise ValueError("ui.plot requires one Series history, one or more Signals, or one Group with groups=[(label, field, ...)]")
    histories=[value for value in signals if isinstance(value,(History,HistorySelection))]
    if histories:
        if len(signals)!=1:
            kinds=", ".join(type(value).__name__ for value in signals)
            raise ValueError(f"ui.plot accepts one Series history or Selection per call; got {len(signals)} arguments ({kinds}). Put multiple sources into one Series (for example Series.from_csv or separate channels) or mount separately named plots")
        invalid=[name for name,value in (("unit",unit),("sample_rate_hz",sample_rate_hz),("window",window!=512)) if value]
        if invalid:
            raise ValueError("ui.plot(history_or_selection) accepts pixels, labels, colors and time formats; Series also accepts keys, tail and selection=; remove "+", ".join(invalid)+" or plot Signals/Group fields for waveform settings")
        return
    invalid=[value for value in signals if not isinstance(value,Signal)]
    if invalid:
        kinds=", ".join(type(value).__name__ for value in invalid)
        if any(isinstance(value,Group) for value in signals):
            raise ValueError("ui.plot(Group, groups=[(label, field, ...)]) renders grouped fields; pass groups= to select them")
        if any(isinstance(value,SignalSeries) for value in signals):
            raise ValueError("ui.plot accepts corig.signals.Signal fields, not corig.signals.Series streams; bind that stream to Waveform(...).view()")
        raise ValueError(f"ui.plot accepts corig.signals.Signal fields or one corig.series.Series history; got {kinds}")


def plot(*signals, groups=None, selection=None, unit="", name="", sample_rate_hz=0, window=512,
         toolbar=None, status=None, **style):
    """Plot one Series history, live Signal fields, or grouped Signal fields.
    A single corig.series.Series history supports selection, keys, tail, pixels, labels, colors and time formats. A History.load Selection can be passed directly and keeps its own channels and bounds.
    One or more corig.signals.Signal fields use Waveform; mixed units create stacked lanes. For a corig.signals.Group pass groups=[(label, field, ...)] to create unit tabs. Multiple histories or mixed histories and Signals are rejected. Optional toolbar and status wrap the result in an instrument layout."""
    _validate_plot(signals, groups, unit=unit, sample_rate_hz=sample_rate_hz, window=window)
    from corig.series import Selection as HistorySelection
    if len(signals)==1 and isinstance(signals[0],HistorySelection):
        if selection is not None:
            raise ValueError("ui.plot(selection) already uses its own linked Selection; omit selection=")
        linked=[key for key in ("keys","tail") if key in style]
        if linked:
            raise ValueError("ui.plot(selection) uses the Selection's channels and bounds; remove "+", ".join(linked))
        view=signals[0].history.view(name=name or "history",selection=signals[0],**style)
    else:
        view = _plot(*signals, groups=groups, selection=selection, unit=unit, name=name,
                     sample_rate_hz=sample_rate_hz, window=window, **style)
    if toolbar is None and status is None:
        return view
    return instrument(workspace=view, toolbar=_band(toolbar), status=_band(status))


def workbench(*,workspace=None,main=None,bottom=None,actions=(),statusbar=None,inspector=None,
              sidebar=None,metrics=(),toolbar=(),status=(),density="standard",
              sidebar_width=340,**style):
    """Keep the action and status bands in view while each pane scrolls independently."""
    if density not in ("compact","standard","comfortable","touch"):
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


def table(device,field=None,columns=None,*,name="",selection="single",row_key=None,fixed=False,
          on_selection=None,toolbar=None,status=None,tools=True,search=True,query=None,**style):
    """Columns map stable row keys to display captions. Extra toolbar/status replace outer bands.
    Device tables accept tools=False (hide the built-in filter bar), search=False and query= an external control/callable for shared search; grouped tables currently keep their matrix actions."""
    if on_selection is not None and (isinstance(device,Group) or not isinstance(row_key,str) or not row_key or not callable(on_selection)):
        raise ValueError("Use row_key and a callback for ordinary tables, group.selected for groups")
    if isinstance(device,Group):
        if tools is not True or search is not True or query is not None:
            raise ValueError("Group tables use the shared matrix view; pass ordinary device tables for tools/search/query options")
        view = matrix(device,columns or list(device.fields),selection,name,style)
    else:
        if selection not in ("single","multiple") or not field:
            raise ValueError("Expected a row field and single or multiple selection")
        if row_key is not None and (not isinstance(row_key,str) or not row_key.strip()):
            raise ValueError("row_key must be a nonempty string")
        if columns is not None:
            if not isinstance(columns,Mapping):
                raise ValueError("columns must be a mapping of field names to captions")
            for key,caption in columns.items():
                if not isinstance(key,str) or not key.strip() or not isinstance(caption,str) or not caption.strip():
                    raise ValueError("columns must map nonempty field names to nonempty captions")
        columns=columns or {}
        data_options=_data_view_options(tools=tools,search=search,query=query,paused=None)
        view=View(device,"table",name=name,field=field,keys=list(columns),headers=list(columns.values()),
                    row_key=row_key or "",selection=selection,fixed=fixed,**data_options,**_style(style))
        view.on_selection=on_selection
    if toolbar is None and status is None:
        return view
    wrapped=instrument(workspace=view,toolbar=_band(toolbar),status=_band(status))
    for key in ("selection","current"):
        if hasattr(view,key):
            setattr(wrapped,key,getattr(view,key))
    return wrapped


def _chart_controller(value,methods):
    """Resolve a chart View or controller and check the public methods a helper needs."""
    controller=getattr(value,"device",value)
    missing=[name for name in methods if not callable(getattr(controller,name,None))]
    if missing:
        raise TypeError("Expected a HistoryChart/Waveform controller; missing "+", ".join(missing))
    return controller


def _chart_control_name(prefix,key,used):
    stem=re.sub(r"[^0-9A-Za-z_]+","_",str(key)).strip("_") or "channel"
    base=prefix+"_"+stem
    name=base
    index=2
    while name in used:
        name=f"{base}_{index}"
        index+=1
    used.add(name)
    return name


def _history_label(controller,key):
    frame=controller.state().get("data",{})
    label=str((frame.get("labels") or {}).get(key,key))
    unit=str((frame.get("units") or {}).get(key,""))
    return f"{label} {unit}".strip()


def _history_channel_controls(controller,prefix,used):
    def toggle(key,enabled):
        available=list(controller.state()["data"].get("available",[]))
        current=list(controller.visible_keys())
        if enabled:
            if key not in current:
                current=[item for item in available if item in current or item==key]
        else:
            current=[item for item in current if item!=key]
        controller.channels(current)
    controls=[]
    for key in controller.state()["data"].get("available",[]):
        name=_chart_control_name(prefix+"_channel",key,used)
        controls.append(_BoundSwitch(lambda key=key:_history_label(controller,key),name=name,
                                     read=lambda key=key:key in controller.visible_keys(),
                                     on_change=lambda enabled,key=key:toggle(key,enabled)))
    return controls


def history_channels(chart,*,name="history",**style):
    """External visibility switches for a HistoryChart controller or its View.
    The switches read the controller's real visible keys and call channels(); names are derived from name plus each stable channel key."""
    controller=_chart_controller(chart,("state","channels","visible_keys"))
    controls=_history_channel_controls(controller,name,set())
    if not controls:
        raise ValueError("History chart has no available channels")
    return Layout("toolbar",tuple(controls),**_style(style))


def history_toolbar(chart,*,pause=True,fit=False,follow=False,export=False,fft=False,channels=False,
                    name="history",**style):
    """Build optional external controls for a tools=False HistoryChart view.
    pause toggles observation only, fit calls zoom() for live follow, follow calls follow(), export accepts True or kinds csv/svg and uses the controller's save() file dialog, fft freezes the first visible channel, channels appends history_channels() switches. All controls call the same HistoryChart controller and reflect its public state."""
    methods=["state","pause","resume","visible_keys","zoom","channels","configure"]
    if follow:methods+= ["follow"]
    if fft:methods+= ["fft"]
    if export:methods+= ["save"]
    controller=_chart_controller(chart,tuple(methods))
    used,controls=set(),[]
    if pause:
        def paused():return bool(controller.paused)
        def toggle_pause():
            if paused():controller.resume()
            else:controller.pause(True)
        toggle=button(lambda:"@tr:resume" if paused() else "@tr:pause",name=_chart_control_name(name,"pause",used))
        toggle.on_click(toggle_pause)
        controls.append(toggle)
    if fit:
        item=button("@tr:fit_plot",name=_chart_control_name(name,"fit",used))
        item.on_click(controller.zoom)
        controls.append(item)
    if follow:
        item=button("@tr:follow",name=_chart_control_name(name,"follow",used))
        item.on_click(controller.follow)
        controls.append(item)
    if export:
        kinds=("csv","svg") if export is True else ((export,) if isinstance(export,str) else tuple(export))
        if not kinds or any(kind not in ("csv","svg") for kind in kinds):
            raise ValueError("history_toolbar export expects True, csv, svg or a tuple of csv/svg")
        for kind in dict.fromkeys(kinds):
            item=button("@tr:export" if kind=="csv" else kind.upper(),name=_chart_control_name(name,kind,used))
            item.on_click(lambda kind=kind:controller.save(kind))
            controls.append(item)
    if fft:
        def spectrum():
            keys=controller.visible_keys()
            if not keys:raise ValueError("No visible channels")
            controller.fft(keys[0])
        item=button("@tr:fft",name=_chart_control_name(name,"fft",used),enabled=lambda:bool(controller.visible_keys()))
        item.on_click(spectrum)
        controls.append(item)
    if channels:
        controls.extend(_history_channel_controls(controller,name,used))
    if not controls:
        raise ValueError("Enable at least one history control")
    return Layout("toolbar",tuple(controls),**_style(style))


def history_stats(chart,*,name="history_stats",columns=None,formatter=None,**style):
    """Bind a compact read-only table to raw summary rows for the visible channels/selection."""
    from corig.monitoring import HistoryStats
    controller=_chart_controller(chart,("state","stats"))
    allowed=("key","channel","count","minimum","maximum","mean","unit")
    defaults={"channel":"Channel","count":"Samples","minimum":"Min","maximum":"Max","mean":"Mean","unit":"Unit"}
    if columns is not None:
        if not isinstance(columns,Mapping) or not columns:
            raise ValueError("history_stats columns must be a nonempty mapping of summary field names to captions")
        unknown=[str(key) for key in columns if key not in allowed]
        if unknown:
            raise ValueError("Unknown history_stats columns: "+", ".join(unknown)+"; expected "+", ".join(allowed))
        if any(not isinstance(caption,str) or not caption.strip() for caption in columns.values()):
            raise ValueError("history_stats column captions must be nonempty strings")
        captions=dict(columns)
    else:
        captions=defaults
    return table(HistoryStats(controller,formatter),"rows",columns=captions,row_key="key",
                 tools=False,search=False,name=name,**style)


def _waveform_label(controller,key):
    state=controller.state()
    try:
        return str(state["names"][state["keys"].index(key)])
    except (KeyError,ValueError,IndexError):
        return str(key)


def _waveform_channel_controls(controller,prefix,used):
    def toggle(key,enabled):
        state=controller.state()
        available=list(state.get("keys",[]))
        current=list(state.get("visible",[]))
        if enabled:
            if key not in current:
                current=[item for item in available if item in current or item==key]
        else:
            current=[item for item in current if item!=key]
        controller.configure(visible=current)
    controls=[]
    for key in controller.state().get("keys",[]):
        name=_chart_control_name(prefix+"_channel",key,used)
        controls.append(_BoundSwitch(lambda key=key:_waveform_label(controller,key),name=name,
                                     read=lambda key=key:key in controller.state().get("visible",[]),
                                     on_change=lambda enabled,key=key:toggle(key,enabled)))
    return controls


def waveform_channels(wave,*,name="wave",**style):
    """External visibility switches for a Waveform model/View; calls configure(visible=...) on the same model."""
    controller=_chart_controller(wave,("state","configure"))
    controls=_waveform_channel_controls(controller,name,set())
    if not controls:
        raise ValueError("Waveform has no channels")
    return Layout("toolbar",tuple(controls),**_style(style))


def waveform_toolbar(wave,*,pause=True,clear=False,zoom=False,channels=False,name="wave",**style):
    """Build optional external controls for a compact/statistics Waveform view.
    pause/resume, clear, optional 32..4096 sample window input and channel switches all call the same Waveform model and reflect its state()."""
    controller=_chart_controller(wave,("state","pause","resume","configure","zoom","clear"))
    used,controls=set(),[]
    if pause:
        def paused():return bool(controller.state().get("paused",False))
        def toggle_pause():
            if paused():controller.resume()
            else:controller.pause()
        toggle=button(lambda:"@tr:resume" if paused() else "@tr:pause",name=_chart_control_name(name,"pause",used))
        toggle.on_click(toggle_pause)
        controls.append(toggle)
    if clear:
        item=button("@tr:clear",name=_chart_control_name(name,"clear",used))
        item.on_click(controller.clear)
        controls.append(item)
    if zoom:
        item=_BoundNumber("@tr:window",name=_chart_control_name(name,"window",used),
                          read=lambda:controller.state()["window"],
                          on_change=lambda value:controller.zoom(int(round(value))),
                          min=32,max=4096,step=1,decimals=0)
        controls.append(item)
    if channels:
        controls.extend(_waveform_channel_controls(controller,name,used))
    if not controls:
        raise ValueError("Enable at least one waveform control")
    return Layout("toolbar",tuple(controls),**_style(style))


def telemetry(device,fields,**style):
    """Bind a compact responsive metrics band to named fields and optional units."""
    return metrics(*(readout(device,key,label if isinstance(label,str) else label[0],
                           unit="" if isinstance(label,str) else label[1]) for key,label in fields.items()),**style)


def _recording_band(recorder,**style):
    return toolbar(command(recorder,"start","@tr:record"),command(recorder,"stop","@tr:stop_record"),
                   readout(recorder,"written","@tr:written"),readout(recorder,"dropped","@tr:drops"),**style)


def _replay_controls(recorder,source,prefix):
    play=button("@tr:play",name=prefix+"_play",enabled=lambda:not source.state()["playing"])
    play.on_click(source.play)
    pause=button("@tr:pause",name=prefix+"_pause",enabled=lambda:source.state()["playing"])
    pause.on_click(source.pause)
    step=button("+1",name=prefix+"_step")
    step.on_click(source.step)
    skip=button("+128",name=prefix+"_skip")
    skip.on_click(lambda:source.step(128))
    return [play,pause,step,skip,
            command(recorder,"start","@tr:record",name=prefix+"_recorder"),
            command(recorder,"stop","@tr:stop_record",name=prefix+"_recorder")]


def recording(recorder,*,source=None,wave=None,name="",toolbar=None,workspace=None,status=None,**style):
    """Expose explicit recording actions alongside write and loss counters.
    Pass a replay source for a complete record/replay view; toolbar, workspace and status replace its regions."""
    if source is None:
        if wave is not None or toolbar is not None or workspace is not None or status is not None:
            raise ValueError("Provide a replay source to replace recording view regions")
        return _recording_band(recorder,**style)
    if not all(callable(getattr(source,method,None)) for method in ("play","pause","step","state")):
        raise ValueError("Replay source must provide play, pause, step and state")
    prefix=name or "replay"
    if toolbar is None:
        toolbar=_replay_controls(recorder,source,prefix)
    if workspace is None:
        if wave is None:
            from corig.resources.waveform import Waveform
            if not hasattr(source,"values"):
                raise ValueError("Replay source must expose values or pass workspace")
            wave=Waveform(source.values)
        elif not callable(getattr(wave,"view",None)):
            raise ValueError("Replay workspace wave must provide view()")
        workspace=wave.view(name=prefix+"_wave")
    if status is None:
        status=[timeline(source,name=prefix),
                readout(recorder,"written","@tr:written",name=prefix+"_recorder"),
                readout(recorder,"dropped","@tr:drops",name=prefix+"_recorder")]
    return instrument(workspace=workspace,toolbar=_band(toolbar),status=_band(status),**style)


def diagnostics(device,fields,*,title="@tr:diagnostics",**style):
    """Keep infrequent diagnostics accessible without displacing primary actions."""
    return drawer(title,*(readout(device,key,label) for key,label in fields.items()),**style)


def _data_view_options(*,tools,search,query,paused):
    """Translate external log/table controls into live view bindings."""
    if type(tools) is not bool or type(search) is not bool:
        raise ValueError("tools and search must be true or false")
    options={}
    if not tools:
        options["tools"]=False
    if query is not None:
        if isinstance(query,Control):
            read_query=lambda:_resolve(query.value)
        elif callable(query):
            read_query=query
        elif isinstance(query,str):
            read_query=lambda:query
        else:
            raise TypeError("query must be a control, callable or text")
        def read_query_value():
            value=read_query()
            return "" if value is None else str(value)
        options["query"]=read_query_value
        search=False
    if not search:
        options["search"]=False
    if paused is not None:
        if isinstance(paused,Control):
            read_paused=lambda:_resolve(paused.value)
        elif callable(paused):
            read_paused=paused
        elif isinstance(paused,bool):
            read_paused=lambda:paused
        else:
            raise TypeError("paused must be a control, callable or bool")
        options["paused"]=lambda:"True" if _gate_ok(read_paused()) else "False"
    return options


def log(device,field,*,limit=300,name="",columns=None,tools=True,search=True,query=None,paused=None,**style):
    """Bounded text or keyed log with filter, pause, sorting and CSV export.
    tools=False hides the built-in search/level/pause/copy/export bar so an outer layout can supply custom actions; the list still scrolls and updates. search=False hides only the built-in search input. query accepts a control, callable or text for external filtering and automatically hides the duplicate built-in search. paused accepts a control, callable or bool for external pause; the built-in pause button is then omitted and the view keeps showing the last accepted rows while business state continues."""
    if type(tools) is not bool:
        raise ValueError("tools must be true or false")
    if columns is not None:
        if not isinstance(columns,dict) or not columns:raise ValueError("Expected log column captions")
        style=_style(style)
        style.update(keys=list(columns),headers=list(columns.values()))
    else:
        style=_style(style)
    style.setdefault("role","events")
    style.setdefault("min_height",120)
    style.update(_data_view_options(tools=tools,search=search,query=query,paused=paused))
    return View(device,"log",name=name,field=field,limit=max(1,int(limit)),**style)


def events(device,field,*,limit=80,name="",tools=True,search=True,query=None,**style):
    """Event list. tools=False hides its filter bar and search=False/query= support an external search control."""
    options=_data_view_options(tools=tools,search=search,query=query,paused=None)
    options.update(_style(style))
    return View(device,"events",name=name,field=field,limit=max(1,int(limit)),**options)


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


class _FileRow(Layout):
    """File path row whose control-like API delegates to the editable path."""
    def __init__(self, path, browse):
        super().__init__("row",(path,browse),widths=["1fr",48])
        self.path=path
        self.browse=browse

    @property
    def name(self):
        return self.path.name

    @property
    def label(self):
        return self.path.label

    @label.setter
    def label(self,value):
        self.path.label=value

    @property
    def value(self):
        return self.path.value

    @value.setter
    def value(self,value):
        self.path.value=value

    @property
    def enabled(self):
        return self.path.enabled

    @enabled.setter
    def enabled(self,value):
        self.path.enabled=self.browse.enabled=value

    @property
    def visible(self):
        return self.path.visible

    @visible.setter
    def visible(self,value):
        self.path.visible=self.browse.visible=value

    @property
    def readonly(self):
        return self.path.readonly

    @readonly.setter
    def readonly(self,value):
        self.path.readonly=self.browse.readonly=value

    @property
    def disabled_reason(self):
        return self.path.disabled_reason

    @disabled_reason.setter
    def disabled_reason(self,value):
        self.path.disabled_reason=self.browse.disabled_reason=value

    def set_value(self,value: str) -> None:
        self.path.set_value(value)

    def on_change(self,fn: Callable):
        return self.path.on_change(fn)

    def set_state(self,value):
        self.path.set_state(value)

    def state(self):
        return self.path.state()

    def flags(self):
        return self.path.flags()

    def authorize(self):
        return self.path.authorize()

    def close(self):
        self.path.close()
        self.browse.close()


def file(label,*,name,extension="csv",save=False,**style):
    """Bind a native file dialog to an editable path.
    Returns the row layout with value/set_value/on_change/state/set_state delegating to its path text; browse is name+"_browse". Explicit path changes take effect on the next frame."""
    from corig import choose_file
    path = text(label,name=name,**style)
    flags={key:style[key] for key in ("enabled","visible","readonly","disabled_reason") if key in style}
    browse = button("…",name=name+"_browse",**flags)
    @browse.on_click
    def pick():
        selected = choose_file(extension,save=save)
        if selected:
            path.set_value(str(selected))
    return _FileRow(path,browse)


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
        """Authorize every field in two fixed passes before ticket/pending/submit.
        Pass outcomes (visible/readonly/enabled/reason and whether flags or
        authorize raised) must agree: a mid-authorization change rejects with
        'Authorization changed since preview'; an outcome unauthorized in both
        passes re-raises its original exception. Afterwards a pure bool-attribute
        check (no flags() call) rejects a field disabled by a later callback in
        the passes. Ticket, pending and error are untouched until all checks pass.
        restore() is deliberately not this path: it only edits local drafts and
        never sends, so the next apply() re-authorizes from the draft."""
        if key and (self.confirmed is None or key not in self.fields):
            raise ValueError("Read parameters before submitting one field")
        if self.pending is not None:
            raise ValueError("Awaiting device acknowledgment")
        items=list(self.fields.items())
        before_ticket=self.ticket
        draft=self.values()
        values=self.validate(draft if not key else {**self.confirmed,key:draft[key]})
        first,second=_authorize_two_pass(items)
        for (k,_outcome1),(_key2,outcome2) in zip(first,second):
            if _auth_key(_outcome1)!=_auth_key(outcome2):
                raise ValueError(f"Authorization changed since preview: {k}")
        for _k,outcome in first:
            if not outcome["ok"]:
                raise outcome["exc"]
        for _k,field in items:
            if self.fields.get(_k) is not field:
                raise ValueError("Fields changed since preview")
        for _k,field in items:
            bad=_pure_attr_reason(field)
            if bad:
                raise ValueError(bad)
        if self.ticket!=before_ticket or self.pending is not None:
            raise ValueError("Transaction changed")
        if self.values()!=draft:
            raise ValueError("Draft changed since preview")
        self.error = ""
        self.ticket+=1
        # Capture this transaction's ticket before the user callback runs: a callback
        # that invalidates or starts a new transaction must not let the old reply or
        # old exception confirm, reject or clear the replacement transaction.
        ticket=self.ticket
        self.pending = values
        try:
            reply = self.submit(self.pending.copy())
            if reply is not None:
                self.confirm(reply,ticket)
        except Exception as exc:
            self.reject(exc,ticket)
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


def parameters(*fields,apply=None,read=None,categories=None,name="parameters",title="",
               toolbar=None,status=None,filters=True,**style):
    """Accept individual editors or a Parameters instance for asynchronous confirmation.
    toolbar and status replace the action band and parameter state; pass False to omit either.
    filters=False hides the built-in parameter-state filter bar so an outer search can own it."""
    bank = fields[0] if len(fields)==1 and isinstance(fields[0],Parameters) else None
    if bank is None and apply is None:
        return group(title,*fields,**style)
    if bank is None:
        bank = Parameters(*fields,apply=apply,read=read)
    if toolbar is None:
        buttons = [command(bank,k,"@tr:param_"+k,name=name) for k in
                   (("refresh",) if bank.read else ())+("reset","apply")]
        io = menu(*(command(bank,k,"@tr:param_"+k,name=name) for k in ("load","export")))
        toolbar = actions(*buttons,io)
    if status is None:
        state_options = {} if filters else {"filters":False}
        status = View(bank,"parameter_state",name=name,categories=json.dumps(categories or {}),**state_options)
    body = [*bank.fields.values(), *_band(toolbar), *_band(status)]
    return group(title,*body,**style)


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


def _workspace_text(name,value):
    """Validate static or bound sidebar presentation text without interpreting its content."""
    def checked(text):
        if text is None:return ""
        if not isinstance(text,str):raise ValueError(f"Workspace {name} must be text")
        return text
    if callable(value):return lambda:checked(value())
    return checked(value)


def _workspace_icon(name,value):
    """Keep optional icon names safe and stable; an empty value selects the disclosure glyph."""
    def checked(icon):
        if icon in (None,""):return ""
        if not isinstance(icon,str) or not re.fullmatch(r"[a-z0-9][a-z0-9-]*",icon):
            raise ValueError(f"Workspace {name} must be a built-in icon name")
        return icon
    if callable(value):return lambda:checked(value())
    return checked(value)


def _workspace_priority(name,value):
    """Validate docking priority; higher values are retained longer under width pressure."""
    def checked(number):
        if isinstance(number,bool) or not isinstance(number,(int,float)) or not isfinite(number) or number<0:
            raise ValueError(f"Workspace {name} must be a finite nonnegative number")
        return number
    if callable(value):
        def dynamic():
            return checked(value())
        return dynamic
    return checked(value)


def _workspace_flag(name,value):
    """Validate static or bound boolean options for opening and availability."""
    def checked(flag):
        if not isinstance(flag,bool):raise ValueError(f"Workspace {name} must be a boolean")
        return flag
    if callable(value):
        def dynamic():
            return checked(value())
        return dynamic
    return checked(value)


def _workspace_measure(name,value):
    """Resolve optional effective central size declarations; None keeps content-derived sizing."""
    if value is None:return None
    if callable(value):
        def dynamic():
            return _positive_pixels("Workspace "+name,value())
        return dynamic
    return _positive_pixels("Workspace "+name,value)


def workspace(*,center,left=None,right=None,toolbar=None,bottom=None,breakpoints=(780,1120),
              density="standard",navigation="",left_width=234,right_width=286,
              left_min_width=190,left_max_width=16384,right_min_width=190,right_max_width=16384,
              left_title="",right_title="",left_tooltip="",right_tooltip="",left_icon="",right_icon="",
              left_priority=1,right_priority=1,left_open=True,right_open=True,
              left_enabled=True,right_enabled=True,center_min_width=None,center_min_height=None,
              name="",**style):
    """Keep center and primary controls mounted while side regions adapt to content budgets.
    Widths and central minima are CSS pixels; optional sidebar identities, priorities and states are per side."""
    if density=="normal":density="standard"
    if name:
        if not isinstance(name,str) or not name.isascii() or not name.isidentifier():
            raise ValueError("Workspace name must be a non-empty ASCII identifier")
        if navigation and navigation!=name:
            raise ValueError("Workspace name and navigation must agree when both are set")
        navigation=name
    narrow,wide=breakpoints
    if not 320<=narrow<wide or density not in ("compact","standard","comfortable","touch"):
        raise ValueError("Invalid workspace breakpoints or density")
    widths={name:value for name,value in (
        ("left_width",left_width),("right_width",right_width),
        ("left_min_width",left_min_width),("left_max_width",left_max_width),
        ("right_min_width",right_min_width),("right_max_width",right_max_width))}
    dynamic=any(callable(value) for value in widths.values())
    for name,value in widths.items():
        if callable(value):
            def checked(name=name,value=value):
                return _positive_pixels("Workspace "+name,value())
            widths[name]=checked
        else:
            widths[name]=_positive_pixels("Workspace "+name,value)
    if not dynamic:
        for side in ("left","right"):
            minimum,width,maximum=(widths[side+suffix] for suffix in ("_min_width","_width","_max_width"))
            if minimum > maximum:
                raise ValueError(f"Workspace {side}_min_width cannot exceed {side}_max_width")
            if not minimum <= width <= maximum:
                raise ValueError(f"Workspace {side}_width must be between {side}_min_width and {side}_max_width")
    options=dict(navigation=navigation,narrow=narrow,wide=wide,density=density,**widths)
    options.update(left_title=_workspace_text("left_title",left_title),right_title=_workspace_text("right_title",right_title),
                   left_tooltip=_workspace_text("left_tooltip",left_tooltip),right_tooltip=_workspace_text("right_tooltip",right_tooltip),
                   left_icon=_workspace_icon("left_icon",left_icon),right_icon=_workspace_icon("right_icon",right_icon),
                   left_priority=_workspace_priority("left_priority",left_priority),right_priority=_workspace_priority("right_priority",right_priority),
                   left_open=_workspace_flag("left_open",left_open),right_open=_workspace_flag("right_open",right_open),
                   left_enabled=_workspace_flag("left_enabled",left_enabled),right_enabled=_workspace_flag("right_enabled",right_enabled))
    for name,value in (("center_min_width",center_min_width),("center_min_height",center_min_height)):
        checked=_workspace_measure(name,value)
        if checked is not None:options[name]=checked
    regions=[]
    for role,content in (("top",toolbar),("left",left),("center",center),("right",right),("bottom",bottom)):
        if content is not None:
            regions.append(Layout("region",(_area(content),),role=role))
    if center is None:
        raise ValueError("Supply workspace center")
    return Layout("workspace",regions,**options,**_style(style))


def modes(pages,*,current,**style):
    """Switch mounted regions from a business key, preserving drafts and streams."""
    return Layout("modes",[Layout("mode",(_area(page),),visible=lambda key=key:current()==key,
                                  enabled=lambda key=key:current()==key) for key,page in pages.items()],**_style(style))


def _context_label(value):
    """Project a bound target identity into JSON-safe state without changing equality."""
    if value is None or isinstance(value,(str,bool,int)):return value
    if isinstance(value,float) and isfinite(value):return value
    return str(value)


def _auth_key(outcome):
    """Comparable authorization-outcome projection (exception object excluded)."""
    return (outcome["ok"],outcome["exc_type"],outcome["message"],outcome["visible"],outcome["readonly"],outcome["enabled"],outcome["reason"],outcome.get("changed",False))


def _auth_outcome(field):
    """One flags()+authorize() evaluation, recording visible/readonly/enabled/reason and whether it raised.
    A missing visible key reads as visible (settled contract V3c). authorize() itself re-reads flags(),
    so one outcome already observes the field twice; _authorize_two_pass repeats the whole evaluation."""
    flags=None
    try:
        flags=field.flags()
        field.authorize()
        if isinstance(flags,dict) and not flags.get("visible",True):
            raise ValueError("Hidden parameter")
    except Exception as exc:
        return dict(ok=False,exc=exc,exc_type=type(exc).__name__,message=str(exc),
                    visible=flags.get("visible",True) if isinstance(flags,dict) else None,
                    readonly=flags.get("readonly") if isinstance(flags,dict) else None,
                    enabled=flags.get("enabled") if isinstance(flags,dict) else None,
                    reason=flags.get("reason","") if isinstance(flags,dict) else "",flags=flags)
    return dict(ok=True,exc=None,exc_type="",message="",
                visible=flags.get("visible",True) if isinstance(flags,dict) else None,
                readonly=flags.get("readonly") if isinstance(flags,dict) else None,
                enabled=flags.get("enabled") if isinstance(flags,dict) else None,
                reason=flags.get("reason","") if isinstance(flags,dict) else "",flags=flags)


def _auth_failure_reason(outcome):
    """Settled rejection wording for an unauthorized outcome observed in both passes."""
    flags=outcome["flags"]
    if isinstance(flags,dict) and flags.get("readonly") and not flags.get("reason"):
        return "Parameter is readonly"
    return outcome["message"] or "Action unavailable in current state"


def _authorize_two_pass(items):
    """Evaluate flags+authorize for every (key,field) twice; never loops until stable.
    Fixed two passes bound the observable guarantee: authorization state read
    during the passes, plus pure bool attributes after the final sync, is
    checked. External state that no pass reads, is restored before the next
    observation, or changes only after the final pure check (e.g. inside the
    transport callback) is outside the guarantee."""
    attributes=("enabled","visible","readonly","disabled_reason")
    bindings=[tuple(getattr(f,attr,None) for attr in attributes) for _,f in items]
    first=[(k,_auth_outcome(f)) for k,f in items]
    second=[(k,_auth_outcome(f)) for k,f in items]
    for index,((key,field),original) in enumerate(zip(items,bindings)):
        if any(getattr(field,attr,None) is not value for attr,value in zip(attributes,original)):
            # Attribute replacement invalidates the observed outcome even if
            # it happened after that field's last predicate was evaluated.
            second[index]=(key,dict(second[index][1],changed=True))
    return first,second


def _pure_attr_reason(field):
    """Pure direct check: a bool enabled/visible/readonly attribute that is invalid rejects.
    Reads attributes only; flags() is not called, so no user callback runs here.
    Non-bool (e.g. callable) attributes are skipped: the two passes observed them."""
    readonly=getattr(field,"readonly",None)
    enabled=getattr(field,"enabled",None)
    visible=getattr(field,"visible",None)
    reason=getattr(field,"disabled_reason","")
    reason=reason if isinstance(reason,str) else ""
    if isinstance(readonly,bool) and readonly:
        return reason or "Parameter is readonly"
    if isinstance(enabled,bool) and not enabled:
        return reason or "Action unavailable in current state"
    if isinstance(visible,bool) and not visible:
        return "Hidden parameter"
    return ""


class _ConfirmedPlanError(ValueError):
    """A frozen target plan no longer matches; stale plans are never retried."""
    def __init__(self,message,*,stale):
        super().__init__(message)
        self.stale=stale


def _authorize_plan(items):
    """Reject a settled denial or any change observed across authorization passes."""
    first,second=_authorize_two_pass(items)
    for (key,before),(_,after) in zip(first,second):
        if _auth_key(before)!=_auth_key(after):
            raise _ConfirmedPlanError(f"Authorization changed since preview: {key}",stale=True)
    for _,outcome in first:
        if not outcome["ok"]:
            raise _ConfirmedPlanError(_auth_failure_reason(outcome),stale=False) from outcome["exc"]


class ParameterGrid(Parameters):
    """Keyed partial transactions. Only an explicit reply can confirm a device value."""
    def __init__(self,fields,read,write,source=None,*,filter=None,search_text=None):
        if source is not None and fields:
            raise ValueError("Choose fixed fields or a keyed source")
        if filter is not None and not callable(filter):
            raise TypeError("filter must be callable or None")
        if search_text is not None and not callable(search_text):
            raise TypeError("search_text must be callable or None")
        self.source=source
        self.ticket=0
        self.transaction=None
        self.filter=filter
        self.search_text=search_text
        self.query=""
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

    def search(self,query=""):
        """Set the query applied to displayed rows. Use search=False for an external search control."""
        self.query="" if query is None else str(query).strip()

    def set_filter(self,filter=None):
        """Replace the server-side row predicate (called as filter(row)); None restores no predicate."""
        if filter is not None and not callable(filter):
            raise TypeError("filter must be callable or None")
        self.filter=filter

    def clear_filter(self):
        self.query=""
        self.filter=None

    def _matched_rows(self,rows):
        terms=self.query.casefold().split()
        selected=[]
        for row in rows:
            if terms:
                haystack=(str(row["key"])+" "+str(row["label"])+" "+str(row.get("search_extra",""))).casefold()
                if not all(term in haystack for term in terms):
                    continue
            if self.filter is not None and not self.filter(row):
                continue
            selected.append(row)
        return selected

    def visible_keys(self):
        """Return keys of rows currently displayed after query and filter."""
        self.sync()
        return [row["key"] for row in self._matched_rows(self._rows())]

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
        """The adapter returns a mapping. Missing or invalid rows fail independently.
        The origin transaction object and ticket are fixed before the transport
        callback runs. A synchronous reply or exception from a superseded origin
        (the callback bound another target, invalidated, resolved or cancelled
        this transaction and started a new one) is discarded without touching the
        replacement transaction's actual, draft, failures, acknowledged, pending
        ticket or state; only the still-current origin transaction is resolved
        or cleaned up."""
        if not keys:
            raise ValueError("No changed writable parameters")
        if self.transaction:raise ValueError("Readback pending")
        try:
            self.ticket+=1
            origin_ticket=self.ticket
            self.acknowledged=False
            transaction=(keys,values)
            self.transaction=transaction
            reply=self.read(tuple(keys)) if values is None else self.submit(values.copy())
            if reply is None:return
            if self.transaction is transaction:
                self.resolve(origin_ticket,reply)
        except Exception as exc:
            if self.transaction is not transaction:raise
            self.transaction=None
            self.failures.update(dict.fromkeys(keys,str(exc)))
            raise

    def connect(self,app,send,*,timeout=5):
        """Attach a device dispatcher accepting (token, operation, payload) on the app thread."""
        origins={}
        def dispatch(operation,payload):
            # The reply carries its own token; never consult a shared latest ticket.
            origins.clear()
            origin=self.ticket
            token=bridge.request((operation,payload))
            origins[token]=origin
            return None
        def done(token,reply):
            origin=origins.pop(token,None)
            return False if origin is None else self.resolve(origin,reply)
        def ack(token):
            origin=origins.get(token)
            return False if origin is None else self.acknowledge(origin)
        def failed(token,reason):
            origin=origins.pop(token,None)
            return False if origin is None else self.cancel(reason,origin)
        bridge=app.transaction(lambda token,item:send(token,*item),target=lambda:(self.context,self.ticket),
                               timeout=timeout,on_done=done,on_ack=ack,on_error=failed)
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
        if self.transaction:raise ValueError("Readback pending")
        planned=self.keys_for(key)
        changed={k:self.fields[k].value for k in planned
                 if k in self.edited and self.actual.get(k)!=self.fields[k].value}
        self.commit_confirmed(self.context,self.ticket,changed,exact=False)

    def _check_confirmed(self,context,ticket,values,*,fields,exact,authorize):
        """Validate one frozen target plan without collecting a newer draft.
        With authorize=True, authorization runs in exactly two fixed passes
        over the planned fields (never until stable): each pass evaluates
        flags()+authorize() per field and records visible/readonly/enabled/
        reason plus whether it raised. Differing pass outcomes mean authorization
        changed mid-check and reject stale=True ('Authorization changed since
        preview: <field>'); an outcome unauthorized in both passes rejects
        stale=False with its settled reason (the readonly wording applies only
        when flags were available). A missing visible key reads as visible
        (settled contract V3c). flags starts as None in each evaluation so a
        raising flags() cannot mask itself with UnboundLocalError.
        Authorization callbacks (flags/authorize/parse and the source sync
        inside changes) are user code and may cancel, invalidate, rebind or
        edit; the final recheck catches context/ticket/fields/draft changes:
        changes() is computed first (its callbacks may still mutate), then only
        pure reads check context/transaction/ticket/fields, require the draft
        to equal the confirmed snapshot values, and directly reject a planned
        field whose bool enabled/visible/readonly attribute is invalid without
        calling flags() again. Observable boundary: only authorization read in
        the two passes and bool attributes after the final sync are guaranteed;
        external state no pass reads, state restored before the next
        observation, or changes after the final pure check (inside transport)
        is outside the guarantee. No user callback runs between that final
        pure check and the caller's transact."""
        if not isinstance(values,dict):
            raise _ConfirmedPlanError("Expected confirmed values",stale=True)
        if self.context!=context or self.transaction:
            raise _ConfirmedPlanError("Target changed or busy",stale=True)
        changes=self.changes()
        if self.context!=context or self.transaction:
            raise _ConfirmedPlanError("Target changed or busy",stale=True)
        if self.ticket!=ticket:
            raise _ConfirmedPlanError("Transaction changed",stale=True)
        current_fields={k:type(f) for k,f in self.fields.items()}
        if fields is not None and current_fields!=fields:
            raise _ConfirmedPlanError("Fields changed since preview",stale=True)
        if not values:
            raise _ConfirmedPlanError("No changed writable parameters",stale=False)
        if exact:
            if changes!=values:
                raise _ConfirmedPlanError("Draft changed since preview",stale=True)
        else:
            for k,v in values.items():
                if k not in changes or changes[k]!=v:
                    raise _ConfirmedPlanError("Draft changed since preview",stale=True)
        checked={}
        for k,v in values.items():
            f=self.fields.get(k)
            if f is None:
                raise _ConfirmedPlanError("Fields changed since preview",stale=True)
            try:
                parsed=f.parse(v)
            except (TypeError,ValueError) as exc:
                raise _ConfirmedPlanError("Draft changed since preview",stale=True) from exc
            if parsed!=v:
                raise _ConfirmedPlanError("Draft changed since preview",stale=True)
            checked[k]=parsed
        if authorize:
            items=[(k,self.fields[k]) for k in values]
            bound=dict(items)
            _authorize_plan(items)
        # A dynamic source can change policy during the last synchronization.
        # Read it before the final authorization and use only local state afterwards.
        source=self.source
        self.sync()
        if authorize and (source is not None or self.source is not None) and all(self.fields.get(k) is f for k,f in items):
            _authorize_plan(items)
        draft_now={k:f.value for k,f in self.fields.items() if k in self.edited and self.actual.get(k)!=f.value}
        if self.context!=context or self.transaction:
            raise _ConfirmedPlanError("Target changed or busy",stale=True)
        if self.ticket!=ticket:
            raise _ConfirmedPlanError("Transaction changed",stale=True)
        if fields is not None and {k:type(f) for k,f in self.fields.items()}!=fields:
            raise _ConfirmedPlanError("Fields changed since preview",stale=True)
        if exact:
            if draft_now!=values:
                raise _ConfirmedPlanError("Draft changed since preview",stale=True)
        else:
            for k,v in values.items():
                if k not in draft_now or draft_now[k]!=v:
                    raise _ConfirmedPlanError("Draft changed since preview",stale=True)
        if authorize:
            for k,old in bound.items():
                if self.fields.get(k) is not old:
                    raise _ConfirmedPlanError("Fields changed since preview",stale=True)
            # Pure bool-attribute direct check after the last sync: catches a
            # static disable applied by a later field callback or by changes()
            # itself, without calling flags() (no user code) again.
            for k in values:
                f=self.fields.get(k)
                if f is None:
                    raise _ConfirmedPlanError("Fields changed since preview",stale=True)
                bad=_pure_attr_reason(f)
                if bad:
                    raise _ConfirmedPlanError(bad,stale=False)
        return checked

    def commit_confirmed(self,context,ticket,values,*,fields=None,exact=True):
        """Send only a previously confirmed mapping after rechecking this exact target.
        fields snapshots {name: control type}; exact=False retries the named failed values
        while ignoring unrelated drafts. Always performs the full
        _check_confirmed(authorize=True) (two-pass authorization plus final pure
        recheck) and then transact; there is no already-checked bypass. A caller
        that has just run its own per-target check and pure recheck (ParameterBatch)
        calls transact(checked) directly instead of re-entering this method."""
        checked=self._check_confirmed(context,ticket,values,fields=fields,exact=exact,authorize=True)
        self.transact(list(checked),checked)

    def retry_failed(self, context):
        """Explicit user retry of failed drafts in the still-selected context."""
        self.sync()
        if self.context!=context:
            raise ValueError("Parameter target changed")
        values={}
        for key,field in self.fields.items():
            if key not in self.failures or key not in self.edited or self.actual.get(key)==field.value:
                continue
            values[key]=field.value
        fields={k:type(f) for k,f in self.fields.items()}
        self.commit_confirmed(context,self.ticket,values,fields=fields,exact=False)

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

    def _rows(self):
        rows=[]
        for k,f in self.fields.items():
            row=dict(key=k,label=_resolve(f.label),unit=_resolve(f.unit),value=f.value,current=self.actual.get(k),
                     choices=f.options() if isinstance(f,select) else None,
                     toggle=isinstance(f,switch),bounds=f.bounds() if isinstance(f,number) else None,
                     dirty=k in self.edited and f.value!=self.actual.get(k),
                     error=self.failures.get(k,""),numeric=isinstance(f,number),**f.flags())
            if self.search_text is not None:
                extra=self.search_text(dict(row))
                if extra is not None and not isinstance(extra,str):
                    raise TypeError("search_text must return a string or None")
                if extra:
                    row["search_extra"]=extra
            rows.append(row)
        return rows

    def state(self):
        self.sync()
        rows=self._rows()
        total=len(rows)
        rows=self._matched_rows(rows)
        changes={key:field.value for key,field in self.fields.items()
                 if key in self.edited and self.actual.get(key)!=field.value}
        return dict(ticket=self.ticket,pending=bool(self.transaction),selected=self.selected,
                    acknowledged=bool(self.transaction and self.acknowledged),context=_context_label(self.context),
                    rows=rows,total=total,matching=len(rows),query=self.query,
                    filtered=bool(self.query or self.filter is not None),changes=changes,
                    actual=dict(self.actual),failures=dict(self.failures))


class ParameterBatch:
    """A previewed set of independent grids. Confirmation never implies a readback."""
    def __init__(self,targets,*,selection=None):
        if selection is not None and not callable(selection):
            raise TypeError("selection must return the current target names")
        self.selection=selection
        self.preview_group=None
        self.targets=dict(targets)
        if not targets or len(set(map(id,targets.values())))!=len(targets):
            raise ValueError("Expected distinct parameter grids")
        for name,grid in self.targets.items():grid.bind(name)
        self.sent={}
        self._confirmed={}
        self._active=False
        self._cancelled=False

    @property
    def plan(self):
        """Deepcopy view of the confirmed snapshot values.
        _confirmed (grid/context/ticket/fields/values snapshot) is the sole
        authority; every internal reader derives values from it by deepcopy.
        Mutating the returned dict therefore cannot alter what preview_valid,
        commit, state or retry will use. No repository caller assigns to plan
        (only the former internal writes did, now removed), so assignment is
        rejected instead of silently replacing the snapshot."""
        return {key:copy.deepcopy(meta["values"]) for key,meta in self._confirmed.items()}

    @plan.setter
    def plan(self,value):
        raise AttributeError("ParameterBatch.plan is a read-only snapshot view; confirm values with preview()")

    def _planned_values(self):
        """Snapshot values as a fresh deepcopy dict, in preview order."""
        return {key:copy.deepcopy(meta["values"]) for key,meta in self._confirmed.items()}

    def _abort_unsent(self):
        """Discard the pending preview when nothing was ever physically sent."""
        if not any(rec.get("sent") for rec in self.sent.values()):
            self._confirmed={}
            self.sent={}
            self.preview_group=None

    def cancel_preview(self):
        """Discard an unsent confirmation; during commit stop only targets not yet sent."""
        if self._active:
            self._cancelled=True
            return
        if not self.sent:
            self.preview_group=None
            self._confirmed={}

    def _scope_capture(self):
        """Call selection once (if bound); snapshot live collections for a later pure recheck."""
        keys=set(self._confirmed)
        live=None; captured=None
        selection=self.selection
        if selection is not None:
            live=selection(); captured=set(live)
            if captured!=keys:raise ValueError("Selection changed since preview")
        if self.preview_group is not None and set(self.preview_group)!=keys:
            raise ValueError("Selection changed since preview")
        return (captured,live,keys,selection)

    def _scope_pure_changed(self,capture):
        """Pure recheck of a scope capture: no callable runs in this check."""
        captured,live,keys,selection=capture
        if self.selection is not selection:return True
        if live is not None and isinstance(live,(list,set,frozenset,dict,tuple)) and set(live)!=captured:
            return True
        return self.preview_group is not None and set(self.preview_group)!=keys

    def _check_scope(self):
        """Bound selection and legacy live collections must still match every planned target."""
        self._scope_capture()

    def preview(self,names=None):
        """Freeze targets, generations, field sets and exact values; failure discards old plans."""
        if self._active:raise ValueError("Batch commit already in progress")
        self.cancel_preview()
        if any(grid.transaction for grid in self.targets.values()):raise ValueError("Readback pending")
        group=names
        if self.selection is not None:
            current=tuple(self.selection())
            if names is not None and set(names)!=set(current):raise ValueError("Selection changed since preview")
            names=current
        if names is None:raise ValueError("Supply targets or bind selection")
        planned,snapshots={},{}
        for key in names:
            grid=self.targets[key]
            values=grid.changes()
            if values:
                planned[key]=copy.deepcopy(values)
                snapshots[key]=dict(grid=grid,context=copy.deepcopy(grid.context),ticket=grid.ticket,
                                    fields={k:type(f) for k,f in grid.fields.items()},values=copy.deepcopy(values))
        if not planned or set(planned)!=set(names):raise ValueError("Select targets with edited values")
        # Legacy callers often pass the live, mutable selection directly. The live
        # reference is kept only so in-place edits are detected; snapshot values
        # above are deepcopies, and preview returns a further deepcopy.
        self.preview_group=group if isinstance(group,(list,set,dict)) else None
        self._confirmed=snapshots
        self.sent={}
        return {k:copy.deepcopy(v) for k,v in planned.items()}

    def _preflight(self,retry,names,*,authorize=False):
        """Validate the whole frozen batch from snapshot copies before any transport.
        With authorize=True (preview_valid) each target is also authorized here;
        commit calls this with authorize=False only to compute the selected
        retryable subset from snapshot copies: authorization happens per target
        in commit's send loop, immediately before that target is sent, so a
        single-target rejection can be recorded without aborting independent
        targets and earlier transports cannot smuggle a later target past its
        authorization. All
        values come from _confirmed snapshot deepcopies, never from public plan."""
        planned=self._planned_values()
        if not planned or bool(self.sent)!=retry:raise ValueError("Preview before commit, then retry failures only")
        self._check_scope()
        if names is not None and set(names)!=set(planned):raise ValueError("Selection changed since preview")
        selected={}
        for key in planned:
            if self._cancelled:raise ValueError("Preview cancelled")
            meta=self._confirmed.get(key)
            if meta is None:raise ValueError("Preview cancelled")
            grid=self.targets.get(key)
            if grid is not meta["grid"]:raise ValueError("Target identity changed")
            values=copy.deepcopy(meta["values"])
            if retry:
                rec=self.sent.get(key)
                if rec is None:raise ValueError("Preview before commit")
                if rec.get("confirmed"):continue
                if rec.get("phase") in ("stale","not_sent"):continue
                if grid.context!=key or grid.transaction:raise ValueError("Target changed or busy")
                if grid.ticket!=rec["expected"]:raise ValueError("Transaction changed")
                failed=rec.get("failed")
                if failed is None:
                    failed=tuple(k for k,v in values.items() if k in grid.failures and grid.actual.get(k)!=v)
                else:
                    failed=tuple(k for k in failed if k in values and grid.actual.get(k)!=values[k])
                values={k:values[k] for k in failed}
                if not values:continue
                expected=rec["expected"]
            else:
                expected=meta["ticket"]
            try:
                grid._check_confirmed(key,expected,values,fields=meta["fields"],exact=True,authorize=authorize)
            except _ConfirmedPlanError as exc:
                if str(exc)=="Transaction changed":raise ValueError("Transaction changed") from exc
                raise
            if self._cancelled:raise ValueError("Preview cancelled")
            if self._confirmed.get(key) is not meta:raise ValueError("Preview cancelled")
            if authorize:self._check_scope()
            selected[key]=(grid,values,expected,meta["fields"])
        if self._cancelled:raise ValueError("Preview cancelled")
        if not selected:raise ValueError("Nothing to retry")
        return selected

    def preview_valid(self,*,names=None):
        """Check the pending plan without consuming it or sending writes."""
        try:
            self._preflight(False,names,authorize=True)
        except ValueError:
            return False
        return True

    def _record(self,key):
        rec=self.sent.get(key)
        if rec is None:
            rec=dict(sent=False,ticket=None,expected=self._confirmed[key]["ticket"],error="",phase=None,confirmed=False,failed=None)
            self.sent[key]=rec
        return rec

    def _stale(self,key,reason):
        rec=self._record(key)
        rec["phase"],rec["error"]="stale",str(reason)

    def _reject_unsent(self,key,grid,ticket,values,error):
        """Record a rejected target without claiming a transport or readback."""
        if isinstance(error,_ConfirmedPlanError) and error.stale:
            self._stale(key,error)
            return
        if self.targets.get(key) is not grid or grid.context!=key or grid.ticket!=ticket or grid.transaction:
            self._stale(key,"Target changed or busy")
            return
        message=str(error) or type(error).__name__
        grid.failures.update(dict.fromkeys(values,message))
        self._record(key).update(error=message,expected=ticket,phase=None,
                                 confirmed=False,failed=tuple(values))

    def _cancel_remaining(self,keys):
        for key in keys:
            if key in self.sent:continue
            rec=self._record(key)
            rec["phase"],rec["error"]="not_sent","Preview cancelled"

    def commit(self,*,retry=False,names=None):
        """Authorize and send each selected target on its own turn; no whole-batch pre-authorization.
        Per target: sync via changes() -> scope capture -> cancelled check ->
        grid._check_confirmed(authorize=True) -> fresh scope capture -> cancelled
        check -> pure recheck (target identity, _confirmed identity, context,
        transaction, ticket, field types, pure bool attributes, no-sync draft
        equals checked, scope capture) -> grid.transact(checked). Selection and
        _preflight() still compute the retryable field subset before any send,
        but they do not authorize. A stale=False authorization rejection records
        only that target failed (failures updated, retryable); a stale rejection
        records only that target stale; other targets continue and are authorized
        afresh on their own turn, so a change made by an earlier target's
        transport or callbacks is observed by the next target's check. Cancel,
        selection or identity failure found before anything was sent in this
        commit aborts the unsent preview with ValueError and zero sends; once a
        target was sent, cancellation records the remaining targets not_sent and
        selection/identity failures record them stale, then commit stops.
        A confirmed target is never resent; retry uses snapshot failed fields."""
        if self._active:raise ValueError("Batch commit already in progress")
        self._active=True
        self._cancelled=False
        try:
            try:
                selected=self._preflight(retry,names)
            except ValueError:
                self._abort_unsent()
                raise
            order=[key for key in self._confirmed if key in selected]
            sent_any=False
            recorded=set()
            for index,key in enumerate(order):
                if self._cancelled:
                    self._cancel_remaining(order[index:]); break
                meta=self._confirmed.get(key)
                if meta is None:
                    if not sent_any:
                        self._abort_unsent(); raise ValueError("Preview cancelled")
                    self._cancel_remaining(order[index:]); break
                if self.targets.get(key) is not meta["grid"]:
                    if not sent_any:
                        self._abort_unsent(); raise ValueError("Target identity changed")
                    self._stale(key,"Target identity changed"); recorded.add(key); continue
                grid=meta["grid"]
                send_keys=list(selected[key][1]); expected=selected[key][2]
                send_values={k:copy.deepcopy(meta["values"][k]) for k in send_keys}
                # Sync phase for this target only; callbacks inside changes() may
                # still mutate scope or authorization, caught by the checks below.
                grid.changes()
                try:
                    capture=self._scope_capture()
                except ValueError as exc:
                    if not sent_any:
                        self._abort_unsent(); raise
                    for pending in order[index:]:
                        if pending not in recorded:self._stale(pending,exc)
                    break
                if self._cancelled:
                    if not sent_any:
                        self._abort_unsent(); raise ValueError("Preview cancelled")
                    self._cancel_remaining(order[index:]); break
                if self.targets.get(key) is not meta["grid"]:
                    if not sent_any:
                        self._abort_unsent(); raise ValueError("Target identity changed")
                    self._stale(key,"Target identity changed"); recorded.add(key); continue
                before_ticket=grid.ticket
                bound_fields={k:grid.fields.get(k) for k in send_values}
                rejected=False
                try:
                    checked=grid._check_confirmed(key,expected,send_values,fields=meta["fields"],exact=True,authorize=True)
                except Exception as exc:
                    rejected=True
                    self._reject_unsent(key,grid,before_ticket,send_values,exc)
                    recorded.add(key)
                if rejected:
                    if self._cancelled:
                        if not sent_any:
                            self._abort_unsent(); raise ValueError("Preview cancelled")
                        self._cancel_remaining(order[index:]); break
                    continue
                if self._cancelled:
                    if not sent_any:
                        self._abort_unsent(); raise ValueError("Preview cancelled")
                    self._cancel_remaining(order[index:]); break
                # Fresh capture after authorization: selection mutations made by
                # authorization callbacks (live container or new copy) are caught
                # here, before the pure recheck and transport.
                try:
                    capture=self._scope_capture()
                except ValueError as exc:
                    if not sent_any:
                        self._abort_unsent(); raise
                    for pending in order[index:]:
                        if pending not in recorded:self._stale(pending,exc)
                    break
                # A selection callback can revoke dynamic permission while returning
                # exactly the same names. Perform the last authorization afterwards.
                if (self.selection is not None and not self._cancelled
                        and all(grid.fields.get(k) is bound_fields.get(k) for k in checked)):
                    try:
                        _authorize_plan([(k,bound_fields[k]) for k in checked])
                    except _ConfirmedPlanError as exc:
                        if not self._cancelled:
                            self._reject_unsent(key,grid,before_ticket,checked,exc)
                            recorded.add(key)
                            continue
                if self._cancelled:
                    if not sent_any:
                        self._abort_unsent(); raise ValueError("Preview cancelled")
                    self._cancel_remaining(order[index:]); break
                if self._scope_pure_changed(capture):
                    if not sent_any:
                        self._abort_unsent(); raise ValueError("Selection changed since preview")
                    for pending in order[index:]:
                        if pending not in recorded:self._stale(pending,"Selection changed since preview")
                    break
                # Pure recheck: no user callback runs in this section.
                if self.targets.get(key) is not meta["grid"]:
                    if not sent_any:
                        self._abort_unsent(); raise ValueError("Target identity changed")
                    self._stale(key,"Target identity changed"); recorded.add(key); continue
                if self._confirmed.get(key) is not meta:
                    if not sent_any:
                        self._abort_unsent(); raise ValueError("Preview cancelled")
                    self._stale(key,"Preview cancelled"); recorded.add(key); continue
                if grid.context!=meta["context"] or grid.transaction:
                    self._stale(key,"Target changed or busy"); recorded.add(key); continue
                if grid.ticket!=expected:
                    self._stale(key,"Transaction changed"); recorded.add(key); continue
                if {k:type(f) for k,f in grid.fields.items()}!=meta["fields"]:
                    self._stale(key,"Fields changed since preview"); recorded.add(key); continue
                if any(grid.fields.get(k) is not bound_fields.get(k) for k in checked):
                    self._stale(key,"Fields changed since preview"); recorded.add(key); continue
                pure_bad=""
                for k in checked:
                    if k not in grid.fields:
                        pure_bad="Fields changed since preview"; break
                    pure_bad=_pure_attr_reason(grid.fields[k])
                    if pure_bad:break
                if pure_bad:
                    if pure_bad=="Fields changed since preview":
                        self._stale(key,pure_bad)
                    else:
                        grid.failures.update(dict.fromkeys(checked,pure_bad))
                        rec=self._record(key); rec.update(error=pure_bad,expected=before_ticket,phase=None,confirmed=False,failed=tuple(checked))
                    recorded.add(key); continue
                draft_pure={k:f.value for k,f in grid.fields.items() if k in grid.edited and grid.actual.get(k)!=f.value}
                if draft_pure!=checked:
                    self._stale(key,"Draft changed since preview"); recorded.add(key); continue
                rec=self._record(key)
                before_ticket=grid.ticket
                try:
                    grid.transact(list(checked),checked)
                except _ConfirmedPlanError as exc:
                    if exc.stale:
                        rec.update(phase="stale",error=str(exc),confirmed=False)
                    else:
                        error=str(exc) or type(exc).__name__
                        grid.failures.update(dict.fromkeys(checked,error))
                        rec.update(error=error,expected=before_ticket,phase=None,confirmed=False,failed=tuple(checked))
                    recorded.add(key); continue
                except Exception as exc:
                    error=str(exc) or type(exc).__name__
                    if grid.ticket!=before_ticket:
                        sent_any=True; ticket=before_ticket+1
                        failed=tuple(k for k,v in checked.items() if k in grid.failures or grid.actual.get(k)!=v)
                        rec.update(sent=True,ticket=ticket,expected=ticket,error=error,phase=None,confirmed=False,failed=failed)
                    else:
                        grid.failures.update(dict.fromkeys(checked,error))
                        rec.update(error=error,expected=before_ticket,phase=None,confirmed=False,failed=tuple(checked))
                    recorded.add(key); continue
                else:
                    sent_any=True; ticket=before_ticket+1
                    if grid.ticket!=ticket:
                        rec.update(sent=True,ticket=ticket,expected=ticket,error="Transaction changed during dispatch",phase="stale",confirmed=False,failed=None)
                    else:
                        done=not grid.transaction and not any(k in grid.failures or grid.actual.get(k)!=v for k,v in checked.items())
                        failed=() if done else (None if grid.transaction else tuple(k for k,v in checked.items() if k in grid.failures or grid.actual.get(k)!=v))
                        rec.update(sent=True,ticket=ticket,expected=ticket,error="",phase=None,confirmed=done,failed=failed)
                    recorded.add(key)
        finally:
            self._active=False
            self._cancelled=False

    def state(self):
        """Report sent, confirmed, failed, not-sent and expired rows from live device evidence."""
        rows=[]
        scope_ok=True
        try:self._check_scope()
        except Exception:scope_ok=False
        planned=[(key,copy.deepcopy(meta["values"]),meta) for key,meta in list(self._confirmed.items())]
        for key,values,meta in planned:
            grid=self.targets.get(key)
            if meta.get("grid") is not grid:
                rec=self.sent.get(key,{})
                rows.append(dict(target=key,status="stale",values=values.copy(),error="Target identity changed",
                                 failures=grid.failures.copy() if grid is not None else {},ticket=None,
                                 context=_context_label(grid.context) if grid is not None else None,pending=False,
                                 acknowledged=False,actual=dict(grid.actual) if grid is not None else {}))
                continue
            rec=self.sent.get(key)
            ticket=rec.get("ticket") if rec else None
            error=rec.get("error","") if rec else ""
            if rec is None:
                preview=meta
                if self._confirmed.get(key) is not meta:
                    status,error="stale","Preview cancelled"
                elif not scope_ok:
                    status,error="stale","Selection changed since preview"
                else:
                    try:
                        grid._check_confirmed(key,preview["ticket"],values,fields=preview["fields"],exact=True,authorize=True)
                    except Exception as exc:
                        status,error="stale",str(exc) or type(exc).__name__
                    else:
                        status="preview"
            elif rec.get("phase")=="not_sent":
                status="not_sent"
            elif rec.get("phase")=="stale":
                status="stale"
            elif not rec.get("sent"):
                status="stale" if grid.context!=key or grid.ticket!=rec.get("expected") else "failed"
            elif grid.context!=key:
                status="stale"
            elif grid.transaction:
                status="pending" if ticket==grid.ticket else "stale"
            elif ticket!=grid.ticket:
                failed=any(k in grid.failures for k in values)
                status="failed" if failed else "stale"
            elif error or any(k in grid.failures or grid.actual.get(k)!=v for k,v in values.items()):
                status="failed"
            else:
                status="confirmed"
            pending=bool(rec and rec.get("sent") and rec.get("phase") not in ("stale","not_sent")
                         and grid.context==key and ticket==grid.ticket and grid.transaction)
            acknowledged=bool(pending and grid.acknowledged)
            if status=="failed" and not error:
                error=next((grid.failures[k] for k in values if k in grid.failures),"")
            rows.append(dict(target=key,status=status,values=values.copy(),error=error,
                             failures=grid.failures.copy(),ticket=ticket,
                             context=_context_label(grid.context),pending=pending,
                             acknowledged=acknowledged,actual=dict(grid.actual)))
        return dict(rows=rows)


def parameter_batch(targets,**style):
    """One independently bound grid per target, preserving each draft and readback ticket."""
    targets=targets.targets if isinstance(targets,ParameterBatch) else ParameterBatch(targets).targets
    pages={}
    for index,(label,model) in enumerate(targets.items()):
        model.bind(label)
        pages[label]=parameter_table(model=model,name=f"parameters_{index}")
    return tabs(pages,**style)


def parameter_table(*fields,read=None,write=None,source=None,model=None,name="parameters",tools=True,search=True,filter=None,search_text=None,**style):
    """Batch read(keys) and write(changes) return mappings of actual device values.
    tools=False hides the built-in action bar; search=False hides only its search input so an external control can call model.search()/set_filter(). filter(row) and search_text(row) extend server-side filtering and the built-in search index."""
    if model and (fields or read or write or source or filter is not None or search_text is not None):raise ValueError("Model already owns its fields, callbacks and filters")
    options={"name":name}
    if not tools:options["tools"]=False
    if not search:options["search"]=False
    view=View(model or ParameterGrid(fields,read,write,source,filter=filter,search_text=search_text),"parameter_grid",**options,**_style(style))
    return view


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
    if isinstance(text,(Layout,Control,View)):raise TypeError("Expected display text, not a view")
    return Layout("decor",(),element="label",text=text,**_style(style))


def heading(text,*,level=2,**style):
    if isinstance(text,(Layout,Control,View)):raise TypeError("Expected heading text, not a view")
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


def custom(source=None,*,html=None,state=None,actions=None,name="",mode="fill",**style):
    """Mount a self-contained local HTML panel with named actions and JSON state.
    mode='fill' fills the available parent area when no height is given; explicit height/width (CSS pixels or length/percentage strings) take precedence. padding insets the panel, overflow='hidden' suppresses inner scrolling, and density/font_size follow placement styles. Use mode='embedded' for the legacy box."""
    from corig.components import Panel
    if (source is None)==(html is None):raise ValueError("Supply one panel path or HTML document")
    if mode not in ("embedded","fill"):raise ValueError("Expected mode 'fill' or 'embedded'")
    panel=Panel(source if html is None else html,state,actions)
    return View(panel,"custom",name=name,mode=mode,html=panel.html,**_style(style))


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


def settings(**style):
    """Place the host-owned settings entry at this point of a layout, once per window.
    Inside a toolbar or status strip it behaves as an inline item; the host keeps ownership
    of its trigger, popover, theme, language and text scale controls. Without an explicit
    slot the host integrates the entry into an existing toolbar or reserves its own rail.
    theme_switch=False still hides the theme selector; shell(settings=False) hides everything."""
    return Layout("host", (), slot="settings", **_style(style))


def shell(content,*,toolbar=None,status=None,settings=True,**style):
    """One global settings anchor around multiple mounted workspaces; settings=False hides host settings."""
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
