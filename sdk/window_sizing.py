"""Choose the first visible window size from the rendered layout, not the app kind.

Explicit ui.window sizes, valid saved placement, maximized and fullscreen modes win.
Otherwise the SDK measures the complete first frame in the hidden native window:
  * fluid workspaces and visual surfaces use most of the monitor work area;
  * intrinsic content (readout bands, forms, grouped pages) gets the width its
    measured text/rows and grid columns need, then the measured height;
  * nothing is forced or stretched, and no resize happens after the window is shown.
All measurements are in CSS pixels; the host applies them to the native client area
at the monitor's current DPI and clamps them to its work area.
"""
import json
import math
import os
import sys
import time

MIN_WIDTH = 320
MIN_HEIGHT = 200
WORK_INSET = 24          # leave a small desktop border when clamped to the work area
WIDTH_SLACK = 8          # absorb DPI rounding and border negotiation
HEIGHT_SLACK = 8
FLUID_SHARE = 0.86       # share of the work area used by a fluid/complex work surface
PROBE_SETTLE_SECONDS = 0.15


def _measure(exchange):
    line = exchange("measure", "measured")
    return json.loads(line[len("measured "):])


def _debug_write(path, value):
    if not path:
        return
    try:
        with open(path, "w", encoding="utf8") as stream:
            json.dump(value, stream, ensure_ascii=False, indent=1)
    except OSError:
        pass


def _plan_width(initial, max_width):
    """Return the CSS width for a non-fluid page from its measured structure."""
    grid = initial.get("grid")
    if grid:
        count = max(1, int(grid.get("count") or 1))
        track = float(grid.get("track") or 0)
        gap = float(grid.get("gap") or 0)
        chrome = float(grid.get("chrome") or 0)
        if track <= 0:
            return None
        # The page's own auto-fit grid picks a column count for the current size.
        # Keep that measured column width and widen only enough to show all of its
        # top-level groups side by side when the monitor allows it.
        fitting = int((max_width - chrome + gap) // (track + gap))
        columns = max(1, min(count, fitting))
        natural = chrome + columns * track + (columns - 1) * gap
        return max(MIN_WIDTH, min(max_width, math.ceil(natural + WIDTH_SLACK)))
    natural = float(initial.get("naturalWidth") or 0)
    if natural <= 0:
        natural = 720 + float(initial.get("chrome") or 0)
    return max(MIN_WIDTH, min(max_width, math.ceil(natural + WIDTH_SLACK)))


def _fit_size(initial, exchange):
    """Return (width, height, details) for an auto-sized page, or None if unavailable."""
    screen = initial.get("screen") or []
    if len(screen) < 2:
        return None
    available_width, available_height = int(screen[0] or 0), int(screen[1] or 0)
    if available_width <= 0 or available_height <= 0:
        return None
    max_width = max(MIN_WIDTH, available_width - WORK_INSET)
    max_height = max(MIN_HEIGHT, available_height - WORK_INSET)
    fluid = bool(initial.get("fluid"))
    details = {"available": [available_width, available_height],
               "max": [max_width, max_height], "fluid": fluid}
    if fluid:
        width = max(MIN_WIDTH, min(max_width, round(available_width * FLUID_SHARE)))
        natural = float(initial.get("naturalWidth") or 0)
        if natural:
            width = max(width, min(max_width, math.ceil(natural + WIDTH_SLACK)))
        height = max(MIN_HEIGHT, min(max_height, round(available_height * FLUID_SHARE)))
        details.update({"natural_width": natural, "width": width, "height": height})
        return width, height, details

    width = _plan_width(initial, max_width)
    if not width:
        return None
    # Probe at the chosen width and a tall enough hidden client area that no
    # temporary scrollbar can change the width while the natural height is read.
    exchange(f"probe {width} {max_height}", "probed")
    time.sleep(PROBE_SETTLE_SECONDS)
    after = _measure(exchange)
    if after.get("error"):
        raise RuntimeError("Window fit measurement failed: " + str(after["error"])[:200])
    content_bottom = float(after.get("contentBottom") or 0)
    height = math.ceil(content_bottom + HEIGHT_SLACK) if content_bottom > 0 else min(max_height, 360)
    height = max(MIN_HEIGHT, min(max_height, height))
    details.update({"width": width, "height": height, "content_bottom": content_bottom,
                    "probed_viewport": after.get("viewport")})
    return width, height, details


def fit_initial_window(app, exchange, placement=None):
    """Apply one content-derived initial size before the native window is shown.

    Explicit ui.window dimensions, a restored saved rectangle, maximized and
    fullscreen modes are never overridden. Returns True when a size was applied.
    """
    if os.getenv("CORIG_HIDDEN") != "0" or app.page.name != "controls.html" or app.heading is None:
        return False
    if app.window or (placement is not None and placement.restored):
        return False
    debug_path = os.getenv("CORIG_WINDOW_FIT_DEBUG")
    record = {"version": 1}
    try:
        initial = _measure(exchange)
        if initial.get("error"):
            raise RuntimeError(str(initial["error"])[:300])
        record["initial"] = {key: initial.get(key) for key in
                             ("viewport", "screen", "chrome", "topLevel", "rootClass", "fluid",
                              "naturalWidth", "contentBottom", "grid", "settings")}
        planned = _fit_size(initial, exchange)
        if not planned:
            record["skipped"] = "no monitor available area"
            _debug_write(debug_path, record)
            return False
        width, height, details = planned
        record["plan"] = details
        line = exchange(f"fit {width} {height}", "fitted")
        record["fitted"] = line
        _debug_write(debug_path, record)
        return True
    except Exception as error:
        record["error"] = str(error)
        _debug_write(debug_path, record)
        print("Initial window sizing skipped: " + str(error), file=sys.stderr)
        return False
