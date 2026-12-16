"""Small auto-layout Web controls. UI events and CLI actions share the same instances."""
from collections.abc import Callable
from math import isfinite
from pathlib import Path
import re
from urllib.parse import urlencode

from corig import action


class Control:
    """The label is visual. Pass a stable name for scripting or non-ASCII labels."""

    def __init__(self, label: str, *, name: str = "", unit: str = "", value="", **style):
        self.style = _style(style)
        self.label = label
        self.name = name or re.sub("[^a-z0-9_]+", "_", label.lower()).strip("_")
        self.unit = unit
        self.value = value
        self._handlers = []

    def view(self, **style):
        """Reuse this control with independent presentation options."""
        return View(self, type(self).__name__, name=self.name, **{**self.style, **_style(style)})

    def state(self) -> dict:
        return dict(value=self.value, label=self.label, unit=self.unit, type=type(self).__name__)

    def close(self) -> None:
        self._handlers.clear()


class button(Control):
    def __init__(self, label: str = "", *, name: str = "", icon: str = "",
                 tooltip: str = "", enabled=None, **style):
        self.enabled = enabled if callable(enabled) else None
        if enabled is not None and self.enabled is None:
            style['enabled'] = bool(enabled)
        if not label and not (icon and tooltip):
            raise ValueError("Supply a label or an icon and an accessible tooltip")
        super().__init__(label, name=name or (icon if not label else ""), value=0, **style)
        self.style.update(icon=icon, tooltip=tooltip or label)

    def on_click(self, fn: Callable):
        self._handlers.append(fn)
        return fn

    @action
    def click(self) -> None:
        """Publish one click even for consecutive identical presses."""
        if self.enabled is not None and not self.enabled():
            raise ValueError("Action unavailable in current state")
        self.value += 1
        for fn in self._handlers:
            fn()


class value(Control):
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

    @action
    def set_value(self, value: str) -> None:
        """Validate a new input before publishing the change."""
        updated = self.parse(value)
        if self.value != updated:
            self.value = updated
            for fn in self._handlers:
                fn(updated)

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
                  "font_size font_weight radius padding align variant visible enabled gap".split())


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


def toolbar(*items, **style):
    """Lay out related actions in one wrapping row."""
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


def tabs(pages: dict, **style):
    """Use a mapping of tab captions to child layouts."""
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
                records.append((urlencode(dict(parent=parent, kind=item.kind, **item.options), doseq=True), "", None))
                for child in item.children:
                    visit(child, index)
                return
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

    def apply_theme(self, colors: dict):
        for station in self.native:
            self.native[station]._request("palette", **colors)

    def fields(self, snapshot: dict, window_name="dashboard") -> list[str]:
        fields = []
        for spec, name, item in self.records[window_name]:
            state = snapshot.get(name, {})
            value = state.get("value", "")
            if item and item.kind in ("readout", "indicator"):
                value = state
                for key in item.options["field"].split("."):
                    value = value[key]
            elif item and item.kind in ("serial","timeline"):
                value = urlencode(state, doseq=True)
            elif item and item.kind == "waveform":
                value = urlencode(dict(channels=item.device.channels, paused=state["paused"], window=state["window"],
                                       request=state.get("export_request",""),
                                       format=item.device.export_path.rpartition(".")[2].lower()))
            if item and isinstance(item.device, button) and item.device.enabled is not None and not item.device.enabled():
                value = "disabled"
            fields.extend([spec, str(value), state.get("action_error","")])
        return fields
