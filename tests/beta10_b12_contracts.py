"""Beta10 B1-B12 round, B8: executable SDK, resource and contract checks.

Run from the repository root with the Python SDK (optionally an isolated kit):
    python -B tests/beta10_b12_contracts.py [build/verification/.../kit]

This suite never opens a real serial port, starts Lab AI, or starts a device worker.
All time-dependent checks advance the caller's numeric clock; no wall-clock waiting.
"""
import json
import math
from pathlib import Path
import sys
import time

from evidence import workspace

out = workspace()
root = Path(__file__).resolve().parents[1]
target = Path(sys.argv[1]).resolve(strict=True) if len(sys.argv) > 1 else None
if target is not None and target.is_file():
    target = target.parent
sdk = target / "sdk" if target is not None and (target / "sdk").is_dir() else root / "sdk"
sys.path.insert(0, str(sdk))

from corig import App, ui
from corig.series import Series
from corig.traffic import Loopback, Terminal, TerminalBuffer
from corig.resources.serial import Serial
from contracts import schema

CHECKS = {}
METRICS = {}


def expect_error(error_type, fragment, call):
    try:
        call()
    except error_type as error:
        assert fragment in str(error), (fragment, str(error))
        return error
    raise AssertionError("Expected %s containing %r" % (error_type.__name__, fragment))


def window_is(actual, expected):
    """Numeric window evidence uses absolute tolerance for binary float tail subtraction."""
    return len(actual) == len(expected) and all((a is None and b is None) or (a is not None and b is not None and math.isclose(a, b, rel_tol=1e-12, abs_tol=1e-9)) for a, b in zip(actual, expected))


# 1. row / column tracks: positive CSS pixels, integer pixels or safe CSS track tokens,
# empty automatic tracks, exact count, and malformed input diagnostics.
def check_layout_tracks():
    a, b, c = (ui.text(x, name="t"+str(i)) for i, x in enumerate("abc"))
    widths = [120, 64.5, "1fr", ".5fr", "auto", "25%", "12rem", "10vw", "min-content",
              "max-content", "minmax(80px, 1fr)", "fit-content(20em)", "calc(100% - 24px)"]
    items = [a, b, c, a, b, c, a, b, c, a, b, c, a]
    row = ui.row(*items, widths=widths)
    assert row.kind == "row" and row.children == tuple(items)
    assert row.options["widths"] == widths          # typed values survive for CSS placement
    auto = ui.row(a, b)
    assert auto.options["widths"] == ()
    heights = [80, "1fr", "auto", "minmax(40px, 50vh)"]
    col = ui.column(a, b, c, a, heights=heights)
    assert col.kind == "column" and col.options["heights"] == heights
    assert ui.column(a).options["heights"] == ()
    for bad in ([120], [120, "1fr"], [1] * 4, [1] * 12):
        expect_error(ValueError, "Supply one width per item", lambda bad=bad: ui.row(a, b, c, widths=bad))
        expect_error(ValueError, "Supply one height per item", lambda bad=bad: ui.column(a, b, c, heights=bad))
    for bad in ("120", 120, {"a": 1}):
        expect_error(ValueError, "must be a list or tuple with one value per item", lambda bad=bad: ui.row(a, b, widths=bad))
    for bad in ([0], [-1], [float("nan")], [float("inf")], [True],
                [None], [""], ["   "], ["bogus"], ["1fr; color:red"], ["expression(1px)"],
                ["var(--x));background:url(x)"], ["0px"], ["0%"], ["0fr"], ["0"], ["-2px"], ["-1fr"]):
        message = "width entries must be positive CSS pixels or CSS track tokens"
        expect_error(ValueError, message, lambda bad=bad: ui.row(a, b, widths=[bad, "1fr"]))
    expect_error(ValueError, "must be a list or tuple with one value per item", lambda: ui.column(a, b, heights="1fr"))
    for bad in ([False], [float("nan")], [-4], [0], ["auto", "1fr", "bogus"]):
        expect_error(ValueError, "height entries must be positive CSS pixels or CSS track tokens",
                     lambda bad=bad: ui.column(a, b, heights=[bad, "auto"]))
    # A responsive grid is a single shared layout, not a new API.
    assert ui.grid(a, b, columns=2, min_column_width=180).options["columns"] == 2
    for bad in (0, -1, 2.5, True, "2"):
        expect_error(ValueError, "positive column count", lambda bad=bad: ui.grid(a, columns=bad))
    CHECKS["row_column_tracks"] = "passed"


# 2. select: callable choices and translated captions are evaluated on every state paint.
def check_select_dynamic():
    language = {"value": "English"}
    names = {"low": (lambda: "Low speed" if language["value"] == "English" else "低速"),
             "high": lambda: "High speed"}
    offered = {"low": names["low"], "high": names["high"]}
    control = ui.select("Mode", lambda: offered, name="mode")
    assert control.value == "low"
    first = control.state()
    assert first["value"] == "low" and first["type"] == "select"
    assert first["choices"] == ("low", "high") and first["captions"] == ("Low speed", "High speed")
    language["value"] = "中文"
    changed = control.state()
    assert changed["value"] == "low" and changed["captions"] == ("低速", "High speed")
    control.set_value("high")
    assert control.state()["value"] == "high"
    # Remove the selected key: both displayed value and stored raw value are cleared.
    offered.pop("high")
    offered["turbo"] = "Turbo"
    cleared = control.state()
    assert cleared["value"] == "" and control.value == ""
    assert cleared["choices"] == ("low", "turbo") and cleared["captions"] == ("低速", "Turbo")
    # Reintroducing the old key must not restore the previously selected identity.
    offered["high"] = "High speed"
    assert control.state()["value"] == "" and control.value == ""
    control.set_value("high")
    assert control.value == "high" and control.state()["value"] == "high"
    before = control.value
    expect_error(ValueError, "Select an available option", lambda: control.set_value("missing"))
    assert control.value == before and control.state()["value"] == before
    expect_error(ValueError, "unique choices", lambda: ui.select("Dup", lambda: {1: "One", "1": "Other"}).state())
    def broken():
        raise RuntimeError("choices unavailable")
    expect_error(RuntimeError, "choices unavailable", lambda: ui.select("Bad", broken).state())
    numbers = ui.select("Number keys", lambda: {1: "One", 2: "Two"}, value="2", name="num")
    assert numbers.state()["choices"] == ("1", "2") and numbers.state()["value"] == "2"
    expect_error(ValueError, "Select an available option", lambda: ui.select("Number keys", lambda: {1: "One"}, value=1))
    expect_error(ValueError, "Select an available option", lambda: ui.select("Bad default", ["a"], value="b"))
    # Static mappings still support translation callables as captions.
    translated = ui.select("Static", {"a": lambda: "甲", "b": "B"})
    assert translated.state()["captions"] == ("甲", "B")
    assert not hasattr(control, "set_choices") and not hasattr(control, "update_choices")
    CHECKS["select_dynamic"] = "passed"


# 3. table: row identity, columns, and on_selection through a real App action.
def check_table_contract():
    rows = [{"id": "r1", "name": "Motor A", "value": 1.0},
            {"id": "r2", "name": "Motor B", "value": 2.0}]
    class Data:
        def state(self):
            return {"rows": [dict(row) for row in rows]}
    chosen = []
    view = ui.table(Data(), "rows", columns={"name": "Name", "value": "Value"},
                    row_key="id", selection="multiple", on_selection=chosen.append, name="motors")
    assert view.kind == "table" and view.options["row_key"] == "id"
    assert view.options["keys"] == ["name", "value"] and view.options["headers"] == ["Name", "Value"]
    assert view.options["selection"] == "multiple"
    app = App("B8 table")
    app.show(view)
    action = next(key for key in app.actions if ".select_" in key)
    app.invoke(action, {"keys": '["r2"]'})
    assert chosen == [["r2"]]
    app.invoke(action, {"keys": '["r1","r2"]'})
    assert chosen[-1] == ["r1", "r2"]
    # Rows are identifiers, not display positions: reordering or replacing data follows keys.
    rows.reverse(); rows[1] = {"id": "r3", "name": "Motor C", "value": 3.0}
    app.invoke(action, {"keys": '["r3"]'})
    assert chosen[-1] == ["r3"]
    for keys in ("[", "{}", "null", '"r3"', "[true]", '[1]', '["r3","r3"]', '[NaN]', '["gone"]'):
        fragment = "Row no longer available" if keys in ('[1]', '["gone"]') else "selection"
        expect_error(ValueError, fragment, lambda keys=keys: app.invoke(action, {"keys": keys}))
    assert len(chosen) == 3, chosen
    single_rows = [{"id": 1}, {"id": 2}]
    class Numeric:
        def state(self): return {"rows": single_rows}
    seen = []
    single = ui.table(Numeric(), "rows", columns={"id": "ID"}, row_key="id", on_selection=seen.append)
    numeric_app = App("Numeric rows"); numeric_app.show(single)
    numeric_action = next(key for key in numeric_app.actions if ".select_" in key)
    numeric_app.invoke(numeric_action, {"keys": "[2]"})
    assert seen == [[2]]
    expect_error(ValueError, "selection", lambda: numeric_app.invoke(numeric_action, {"keys": "[1,2]"}))
    # Validation diagnostics happen at declaration time, never as an AttributeError.
    for columns, phrase in ((["a"], "mapping"), ("a", "mapping"), ({"": "Empty"}, "nonempty field"),
                            ({"a": ""}, "nonempty captions"), ({"a": 3}, "nonempty captions")):
        expect_error(ValueError, phrase, lambda columns=columns: ui.table(Data(), "rows", columns=columns))
    for key in (3, 1.5, True, "", " ", []):
        expect_error(ValueError, "row_key", lambda key=key: ui.table(Data(), "rows", columns={"id":"ID"}, row_key=key))
    expect_error(ValueError, "row_key and a callback", lambda: ui.table(Data(), "rows", on_selection=seen.append))
    expect_error(ValueError, "row_key and a callback", lambda: ui.table(Data(), "rows", row_key="id", on_selection="not callable"))
    expect_error(ValueError, "single or multiple", lambda: ui.table(Data(), "rows", selection="many"))
    # Group tables retain the matrix API; they are not silently treated as ordinary tables.
    from corig.signals import Group
    group = Group(["A"]); group.signal("v")
    expect_error(ValueError, "Group tables use", lambda: ui.table(group, columns=["v"], tools=False))
    CHECKS["table_contract"] = "passed"


# 4. Dynamic logical presentation state. Visual color/visibility is verified separately
# against real browser computed styles and pixels in beta10_b12_components.py.
def check_dynamic_display_state():
    reading = {"value": 12.5, "tone": "warning", "visible": True, "enabled": True,
               "readonly": False, "reason": ""}
    try:
        value = ui.value("Power", name="power", unit="kW", value=lambda: reading["value"],
                         tone=lambda: reading["tone"], visible=lambda: reading["visible"],
                         enabled=lambda: reading["enabled"], readonly=lambda: reading["readonly"],
                         disabled_reason=lambda: reading["reason"])
    except TypeError:
        # Runtime builds without the B8 lambda-valued value get this probe to fail loudly.
        raise
    state = value.state()
    assert state["value"] == 12.5 and state["unit"] == "kW" and state["tone"] == "warning"
    assert state["visible"] is True and state["enabled"] is True and state["readonly"] is False
    assert not any(key in state for key in ("color", "background", "computed_style", "display"))
    reading.update(value=18.25, tone="danger", enabled=False, reason="Over-temperature trip")
    state = value.state()
    assert state["value"] == 18.25 and state["tone"] == "danger"
    assert state["enabled"] is False and state["reason"] == "Over-temperature trip"
    expect_error(ValueError, "Over-temperature trip", value.authorize)
    reading.update(enabled=True, readonly=True, reason="Calibration locked")
    assert value.state()["readonly"] is True and value.state()["reason"] == "Calibration locked"
    expect_error(ValueError, "Calibration locked", value.authorize)
    reading.update(readonly=False, enabled=False, reason="", visible=False)
    state = value.state()
    assert state["visible"] is False and state["enabled"] is False and state["reason"] == ""
    expect_error(ValueError, "Action unavailable", value.authorize)
    reading.update(tone=None, enabled=True, visible=True)
    state = value.state()
    assert "tone" not in state and state["enabled"] is True and state["value"] == 18.25
    value.update(20)
    assert value.state()["value"] == 20
    # The same dynamic policy belongs to Control, not a dedicated value API.
    button = ui.button("Start", name="start", enabled=lambda: reading["enabled"], disabled_reason="Busy")
    assert button.flags() == {"enabled": True, "visible": True, "readonly": False, "reason": "Busy"}
    reading["enabled"] = False
    expect_error(ValueError, "Busy", button.click)
    CHECKS["dynamic_display_state"] = "passed"


# 5. history_stats: real chart+selection statistics, projected columns and formatting.
def check_history_stats():
    series = Series({"a": "V", "b": "A"}, capacity=16)
    for i in range(6):
        series.append(i / 10, a=None if i == 2 else float(i), b=float(i) * 2 if i != 4 else None)
    view = series.view(name="trend", tail=None)
    chart = view.device
    chart.configure(labels={"a": "Alpha", "b": "Beta"})
    stats_view = ui.history_stats(view, name="summary")
    assert stats_view.kind == "table" and stats_view.device.chart is chart
    assert stats_view.options["keys"] == ["channel", "count", "minimum", "maximum", "mean", "unit"]
    assert stats_view.options["row_key"] == "key" and not stats_view.options["tools"] and not stats_view.options["search"]
    raw = stats_view.device.state()["rows"]
    assert [row["key"] for row in raw] == ["a", "b"]
    assert [row["channel"] for row in raw] == ["Alpha", "Beta"]
    assert raw[0] == {"key": "a", "channel": "Alpha", "count": 5, "minimum": "0", "maximum": "5", "mean": "2.6", "unit": "V"}, raw[0]
    assert raw[1]["count"] == 5 and raw[1]["unit"] == "A" and raw[1]["maximum"] == "10" and raw[1]["mean"] == "4.4"
    calls = []
    def fmt(number):
        calls.append(number)
        return "<%.2f>" % number
    custom = ui.history_stats(view, columns={"mean": "Average", "count": "N", "channel": "Signal"},
                              formatter=fmt)
    assert custom.options["keys"] == ["mean", "count", "channel"]
    assert custom.options["headers"] == ["Average", "N", "Signal"]
    rows = custom.device.state()["rows"]
    assert rows[0]["mean"] == "<2.60>" and rows[1]["mean"] == "<4.40>"
    # formatter is called for every present numeric minimum/maximum/mean statistic; count, channel and text are not formatted.
    assert rows[0]["minimum"] == "<0.00>" and rows[0]["maximum"] == "<5.00>" and rows[0]["count"] == 5
    assert rows[1]["maximum"] == "<10.00>"
    assert calls == [0.0, 5.0, 2.6, 0.0, 10.0, 4.4], calls
    # Gaps: a channel with no non-gap samples remains a row with blank statistics and no formatter call.
    empty_series = Series({"only": "V"}, capacity=3)
    empty_series.append(0.0, only=None)
    empty_chart = empty_series.view(name="empty").device
    calls.clear()
    blank = ui.history_stats(empty_chart, formatter=fmt)
    assert blank.device.state()["rows"] == [{"key": "only", "channel": "only", "count": 0, "minimum": "", "maximum": "", "mean": "", "unit": "V"}]
    assert calls == []
    # Visible channel projection.
    chart.channels(["b"])
    assert [row["key"] for row in stats_view.device.state()["rows"]] == ["b"]
    chart.channels(["a", "b"])
    # Fixed bounds are inclusive and select only the bounded samples.
    chart.zoom(0.1, 0.3)
    bounded = stats_view.device.state()["rows"]
    assert bounded[0]["count"] == 2 and bounded[0]["mean"] == "2" and bounded[0]["minimum"] == "1" and bounded[0]["maximum"] == "3"
    assert bounded[1]["count"] == 3 and bounded[1]["minimum"] == "2" and bounded[1]["maximum"] == "6"
    chart.follow()
    # A shared Selection narrows visible channels and bounds, and follows live updates/zoom.
    region = series.selection(["b"], start=0.2, end=0.5)
    linked = series.view(name="linked", selection=region)
    linked.device.configure(labels={"b": "Current"})
    linked_stats = ui.history_stats(linked)
    rows = linked_stats.device.state()["rows"]
    assert len(rows) == 1 and rows[0]["channel"] == "Current" and rows[0]["count"] == 3 and rows[0]["minimum"] == "4" and rows[0]["maximum"] == "10" and rows[0]["mean"] == "6.66667"
    region.zoom(0.0, 0.1)
    assert [row["key"] for row in linked_stats.device.state()["rows"]] == ["b"]
    assert linked_stats.device.state()["rows"][0]["count"] == 2
    # A frozen spectrum is derived data, not raw statistics: empty result instead of crashing a table paint.
    regular = Series({"r": "V"}, capacity=8)
    for i in range(8): regular.append(float(i), r=1.0)
    regular_view = regular.view(name="spectrum")
    regular_view.device.fft("r")
    assert ui.history_stats(regular_view).device.state() == {"rows": []}  # derived FFT has no raw statistics
    # Clear construction-time diagnostics; no AttributeError leaks from list columns.
    for columns, fragment in ((["channel"], "history_stats"), ("channel", "history_stats"), ({}, "nonempty"),
                              ({"bogus": "Bogus"}, "Unknown history_stats"), ({"channel": ""}, "nonempty"),
                              ({"channel": 3}, "nonempty"), ({3: "Channel"}, "Unknown history_stats")):
        expect_error(ValueError, fragment, lambda columns=columns: ui.history_stats(view, columns=columns))
    expect_error(TypeError, "formatter must be callable", lambda: ui.history_stats(view, formatter=42))
    expect_error(TypeError, "HistoryChart/Waveform controller", lambda: ui.history_stats(object()))
    CHECKS["history_stats"] = "passed"


# 6a. Series capacity, sparse points, snapshots, boundaries, pause/follow.
def check_series_small_contracts():
    for bad in (True, False, 0, 1, -3, 2.5, "10", None):
        expect_error(ValueError, "integer capacity >= 2 rows per channel", lambda bad=bad: Series({"a": "V"}, capacity=bad))
    expect_error(ValueError, "Expected channels", lambda: Series({}, capacity=10))
    series = Series({"a": "V", "b": ""}, capacity=3, time="ms")
    assert series.state()["clock"] == "ms"
    for stamp, a, b in ((0.0, 1.0, 10.0), (0.25, None, 20.0), (0.5, 3.0, None), (0.75, 5.0, 40.0)):
        series.append(stamp, a=a, b=b)
    assert len(series.rows["a"]) == 3 and len(series.rows["b"]) == 3  # capacity is per channel, not total
    assert series.rows["a"][0][0] == 0.25 and series.rows["a"][-1][0] == 0.75
    expect_error(ValueError, "Non-increasing timestamp", lambda: series.append(0.75, a=6.0))
    expect_error(ValueError, "Invalid sample", lambda: series.append(float("nan"), a=1.0))
    expect_error(ValueError, "Use None for gaps", lambda: series.append(1.0, a=float("inf")))
    # Gaps never contribute to statistics or mean; they also break deltas.
    sa = series.stats("a")
    assert sa["count"] == 2 and sa["minimum"] == 3.0 and sa["maximum"] == 5.0 and sa["mean"] == 4.0
    sb = series.stats("b")
    assert sb["count"] == 2 and sb["minimum"] == 20.0 and sb["maximum"] == 40.0
    assert series.reading("a") == (5.0, 2.0)
    assert series.reading("b") == (40.0, None)  # previous retained row at 0.5 is a gap: no delta across it
    gap_series = Series({"x": "V"}, capacity=4)
    gap_series.append(0.0, x=1.0); gap_series.append(0.1, x=None)
    assert gap_series.reading("x") == (None, None)
    gap_series.append(0.2, x=2.0)
    assert gap_series.reading("x") == (2.0, None) and gap_series.stats("x")["count"] == 2
    assert series.samples("a", start=0.25, end=0.5) == [(0.25, None), (0.5, 3.0)]  # inclusive bounds
    assert series.samples("a", start=2.0, end=3.0) == [] and series.stats("a", start=2.0, end=3.0) == {"count": 0}
    assert series.stats("a", start=1.0, end=0.5)["count"] == 0
    assert series.samples("a", start=0.5, end=0.5) == [(0.5, 3.0)]  # single closed timestamp
    series.segment("before-gap")
    assert series.samples("a", segment="before-gap") == series.samples("a")
    expect_error(ValueError, "Choose a new segment name", lambda: series.segment("before-gap"))
    series.append(1.0, a=7.0, b=50.0)
    series.append(1.25, a=9.0, b=60.0)
    assert [t for t, _ in series.samples("a")] == [0.5, 0.75, 1.0, 1.25][-3:]
    assert len(series.samples("a", segment="before-gap")) == 3 and series.samples("a", segment="before-gap")[-1] == (0.75, 5.0)
    series.select(name="before-gap")
    expect_error(ValueError, "Segment still in use", lambda: series.discard("before-gap"))
    series.select()
    series.discard("before-gap")
    series.rotate("old")
    assert len(series.rows["a"]) == 0 and len(series.segments["old"]["a"]) == 3
    series.clear()  # clears live only; frozen old segment stays
    assert len(series.rows["a"]) == 0 and len(series.segments["old"]["a"]) == 3
    for stamp in (2.0, 3.0, 4.0, 5.0): series.append(stamp, a=stamp)
    series.trim(3.0)
    assert series.samples("a") == [(3.0, 3.0), (4.0, 4.0), (5.0, 5.0)]  # trim removes strictly before 3.0
    # Selection validation and shared zoom/channel updates.
    region = series.selection(["a"], start=3.0, end=4.0)
    assert region.keys == ("a",) and region.bounds == (3.0, 4.0)
    assert [row["value"] for row in region.rows()] == [3.0, 4.0]
    region.zoom(4.0, 5.0)
    assert region.bounds == (4.0, 5.0) and region.stats()["a"]["mean"] == 4.5
    region.channels(["a"]); region.zoom(None, None)
    assert region.bounds == (None, None)
    expect_error(ValueError, "Expected known channels", lambda: region.channels([]))
    expect_error(ValueError, "Expected known channels", lambda: region.channels(["bogus"]))
    expect_error(ValueError, "Expected finite increasing bounds", lambda: region.zoom(5.0, 4.0))
    expect_error(ValueError, "Expected finite increasing bounds", lambda: region.zoom(1.0, None))
    assert region.bounds == (None, None)  # invalid update did not mutate existing selection
    # Pause freezes only the presentation/statistics observation; live acquisition continues.
    series.clear()
    for i in range(11): series.append(float(i), a=float(i))
    view = series.view(name="live", tail=1.0, pixels=64)
    chart = view.device
    first = chart.read(); assert first["paused"] is False and first["following"] is True
    assert first["window"] == [9.0, 10.0] and first["channels"]["a"] == [(9.0, 9.0), (10.0, 10.0)]
    series.append(11.0, a=11.0)
    moving = chart.read(); assert moving["window"] == [10.0, 11.0] and moving["following"] is True and moving["paused"] is False
    chart.pause()
    paused = chart.read(); assert paused["paused"] is True and paused["following"] is False and paused["window"] == [10.0, 11.0]
    frozen_stats = chart.stats()["a"]
    series.append(12.0, a=100.0); series.append(13.0, a=100.0)
    assert len(series.samples("a")) == 3 and series.samples("a")[-1] == (13.0, 100.0)  # ring capacity 3 kept acquiring while paused
    assert chart.read()["window"] == [10.0, 11.0] and chart.stats()["a"] == frozen_stats
    assert frozen_stats == {"count": 2, "minimum": 10.0, "maximum": 11.0, "mean": 10.5}
    chart.zoom(0.0, 1.0)  # explicit zoom clears pause/frozen view but not series
    assert chart.read()["window"] == [0.0, 1.0] and chart.read()["paused"] is False and chart.read()["following"] is False
    series.append(14.0, a=14.0)
    assert chart.read()["window"] == [0.0, 1.0]  # fixed viewport does not chase new samples
    chart.follow(0.05)
    followed = chart.read()
    assert followed["following"] is True and window_is(followed["window"], [13.95, 14.0]) and followed["channels"]["a"] == [(14.0, 14.0)]
    series.append(14.1, a=15.0)
    assert window_is(chart.read()["window"], [14.05, 14.1])
    chart.follow()
    whole = chart.read(); assert whole["following"] is True and whole["tail"] is None and whole["window"] == [None, None]
    chart.follow(0.1); chart.pause(); series.append(14.2, a=16.0)
    assert window_is(chart.read()["window"], [14.0, 14.1])
    chart.resume()
    latest = chart.read(); assert latest["paused"] is False and latest["following"] is True and window_is(latest["window"], [14.1, 14.2])
    for call in (lambda: chart.follow(-1), lambda: chart.follow(float("nan")), lambda: chart.pause("maybe")):
        expect_error(ValueError, "", call)
    CHECKS["series_contracts"] = "passed"


# 6b. Deterministic synthetic six-channel, 100 Hz, 1800 s retention and paging check.
# No sleeps: all 180,000 samples per channel are appended in a tight offline loop.
def check_series_large_deterministic():
    channels = {"ch%d" % (i + 1): "unit%d" % (i + 1) for i in range(6)}
    capacity = 180000
    count = 180000
    series = Series(channels, capacity=capacity, time="elapsed-s")
    expected = {key: {"sum": 0.0, "minimum": None, "maximum": None} for key in channels}
    for i in range(count):
        stamp = i / 100.0
        values = {}
        for c, key in enumerate(channels):
            value = (c + 1) * (((i * (c + 2)) % 997) - 498) / 498.0
            values[key] = value
            exp = expected[key]
            exp["sum"] += value
            exp["minimum"] = value if exp["minimum"] is None or value < exp["minimum"] else exp["minimum"]
            exp["maximum"] = value if exp["maximum"] is None or value > exp["maximum"] else exp["maximum"]
        series.append(stamp, **values)
    assert set(series.rows) == set(channels) and len(series.samples("ch1")) == count
    for key in channels:
        rows = series.rows[key]
        assert len(rows) == count and rows[0][0] == 0.0 and rows[-1][0] == 1799.99
        full = series.stats(key)
        exp = expected[key]
        assert full["count"] == count and full["minimum"] == exp["minimum"] and full["maximum"] == exp["maximum"], (key, full)
        assert math.isclose(full["mean"], exp["sum"] / count, rel_tol=1e-12, abs_tol=1e-10), (key, full, exp["sum"] / count)
    # Boundary reads include both endpoints, never synthesize missing timestamps.
    edge = series.samples("ch3", start=0.0, end=0.02)
    assert [t for t, _ in edge] == [0.0, 0.01, 0.02]
    assert series.samples("ch3", start=1800.0, end=1801.0) == []
    assert series.stats("ch3", start=1800.0, end=1801.0) == {"count": 0}
    checked_seconds = time.monotonic() - started
    chart = series.view(name="retained", tail=10.0, pixels=1000).device
    frame = chart.read()
    assert frame["paused"] is False and frame["following"] is True
    assert math.isclose(frame["window"][1], 1799.99, abs_tol=1e-9) and math.isclose(frame["window"][0], 1789.99, abs_tol=1e-9)
    window_count = chart.stats()["ch1"]["count"]
    assert 1000 <= window_count <= 1001, window_count
    chart.pause()
    paused_frame = chart.read(); frozen = chart.stats()
    snapshot_start = time.monotonic()
    series.segment("full-1800s")
    snapshot_seconds = time.monotonic() - snapshot_start
    # One extra deterministic sample at 1800.00 overflows every channel equally.
    overflow = {}
    for c, key in enumerate(channels):
        i = count
        value = (c + 1) * (((i * (c + 2)) % 997) - 498) / 498.0
        overflow[key] = value
    series.append(1800.0, **overflow)
    for key in channels:
        assert len(series.rows[key]) == capacity and series.rows[key][0][0] == 0.01 and series.rows[key][-1][0] == 1800.0
        assert series.rows[key][-1][1] == overflow[key]
        frozen_snapshot = series.segments["full-1800s"][key]
        assert len(frozen_snapshot) == count and frozen_snapshot[0][0] == 0.0 and frozen_snapshot[-1][0] == 1799.99
    assert chart.read()["window"] == paused_frame["window"] and chart.stats() == frozen
    assert chart.stats()["ch6"]["count"] == window_count
    # The archived full window remains exactly 180000 samples; the live ring is 180000 newer rows.
    archived = series.stats("ch1", segment="full-1800s")
    assert archived["count"] == count and archived["minimum"] == expected["ch1"]["minimum"] and archived["maximum"] == expected["ch1"]["maximum"]
    live = series.stats("ch1")
    assert live["count"] == count and live["minimum"] == expected["ch1"]["minimum"]  # overflow value stays within the original range
    assert series.stats("ch1", start=1800.0, end=1800.0)["mean"] == overflow["ch1"]
    # Resuming follows the latest sample at t=1800.00, without waiting.
    chart.resume()
    resumed = chart.read()
    assert resumed["paused"] is False and resumed["following"] is True and math.isclose(resumed["window"][1], 1800.0)
    assert math.isclose(resumed["window"][0], 1790.0)
    # Trim strictly before 900.0 keeps [900.00, 1800.00] inclusive = 90001 live rows each.
    series.trim(900.0)
    for key in channels:
        assert len(series.rows[key]) == 90001 and series.rows[key][0][0] == 900.0 and series.rows[key][-1][0] == 1800.0
        assert len(series.segments["full-1800s"][key]) == count
    series.clear()
    assert all(len(series.rows[key]) == 0 for key in channels)
    assert all(len(series.segments["full-1800s"][key]) == count for key in channels)
    METRICS["series_synthetic"] = {"channels": 6, "hz": 100, "seconds": 1800, "rows_per_channel": count,
        "total_rows": count * 6, "capacity_rows_per_channel": capacity, "append_and_verify_seconds": round(checked_seconds, 3),
        "snapshot_seconds": round(snapshot_seconds, 3), "tail_window_samples": window_count}
    CHECKS["series_6ch_100hz_1800s"] = "passed"


# 7. ParameterGrid and ParameterBatch: draft, preview, commit, pending/ACK, actual readback,
# failure/retry, success exclusion, stale requests and device/transaction identity.
def check_parameter_grid_batch():
    values = {"A": {"speed": 10.0, "ratio": 1.2}, "B": {"speed": 20.0, "ratio": 2.0}}
    writes = {"A": [], "B": []}
    reads = {"A": [], "B": []}
    failing = {"A": False, "B": False}
    def make_grid(name):
        def read(keys):
            reads[name].append(tuple(keys))
            return {key: values[name][key] for key in keys}
        def write(changes):
            writes[name].append(dict(changes))
            if failing[name]:
                raise ConnectionError("motor %s offline" % name)
            if failing[name] == "ignore":
                return {key: values[name][key] for key in changes}
            values[name].update(changes)
            return {key: values[name][key] for key in changes}
        def ratio(): return values[name]["ratio"] * 2
        fields = [ui.number("Speed", name="speed", value=values[name]["speed"], min=0, max=5000, unit="rpm"),
                  ui.number("Ratio", name="ratio", value=values[name]["ratio"], min=0, max=5),
                  ui.select("Mode", {"run": "Run", "tune": "Tune"}, name="mode", value="run"),
                  ui.switch("Enabled", name="enabled", value=True)]
        return ui.ParameterGrid(fields, read, write)
    a, b = make_grid("A"), make_grid("B")
    expect_error(ValueError, "distinct parameter grids", lambda: ui.ParameterBatch({"A": a, "B": a}))
    expect_error(ValueError, "distinct parameter grids", lambda: ui.ParameterBatch({}))
    batch = ui.ParameterBatch({"motor-A": a, "motor-B": b})
    assert a.context == "motor-A" and b.context == "motor-B"
    initial = a.state()
    assert set(initial) == {"ticket", "pending", "selected", "acknowledged", "rows", "total", "matching", "query", "filtered", "context", "actual", "failures", "changes"}
    assert initial["context"] == "motor-A" and initial["actual"] == {} and initial["changes"] == {}
    assert initial["pending"] is False and initial["acknowledged"] is False
    assert [row["key"] for row in initial["rows"]] == ["speed", "ratio", "mode", "enabled"]
    assert initial["rows"][0]["bounds"]["max"] == 5000 and initial["rows"][2]["choices"] == (("run", "tune"), ("Run", "Tune"))
    expect_error(KeyError, "nope", lambda: a.edit("nope", 1))
    expect_error(ValueError, "", lambda: a.edit("ratio", 9))
    a.edit("speed", 1500)
    assert values["A"]["speed"] == 10.0 and writes["A"] == [] and reads["A"] == []  # drafts never touch hardware/callback
    assert a.state()["changes"] == {"speed": 1500.0} and a.state()["rows"][0]["dirty"] is True
    a.edit("speed", 10.0)
    # No readback has established actual yet: an edited row remains a proposed change even at its initial displayed value.
    assert a.state()["changes"] == {"speed": 10.0} and a.state()["rows"][0]["dirty"] is True and a.state()["rows"][0]["current"] is None
    a.edit("speed", 1500)
    a.edit("ratio", 2.5)
    b.edit("speed", 2500)
    selected=["motor-A"]
    bound=ui.ParameterBatch({"motor-A":a,"motor-B":b},selection=lambda:selected)
    bound.preview()
    assert bound.preview_valid()
    selected[:]=["motor-B"]
    assert not bound.preview_valid()
    expect_error(ValueError,"Selection changed",bound.commit)
    bound.preview()
    b.invalidate()
    b.edit("speed",2500)
    expect_error(ValueError,"Transaction changed",bound.commit)
    live_group=["motor-A"]
    batch.preview(live_group)
    live_group[:]=["motor-B"]
    expect_error(ValueError, "Selection changed", batch.commit)
    assert not batch.plan
    batch.preview(["motor-A"])
    expect_error(ValueError, "Selection changed", lambda: batch.commit(names=["motor-B"]))
    expect_error(ValueError, "Preview before", batch.commit)
    batch.preview(["motor-A"])
    expect_error(ValueError, "Select targets", lambda: batch.preview([]))
    expect_error(ValueError, "Preview before", batch.commit)
    assert not writes["A"] and not writes["B"]
    assert batch.preview(["motor-A", "motor-B"]) == {"motor-A": {"speed": 1500.0, "ratio": 2.5}, "motor-B": {"speed": 2500.0}}
    preview = batch.state()
    assert [row["target"] for row in preview["rows"]] == ["motor-A", "motor-B"]
    assert all(row["status"] == "preview" and row["ticket"] is None and row["pending"] is False for row in preview["rows"])
    assert preview["rows"][0]["values"] == {"speed": 1500.0, "ratio": 2.5} and preview["rows"][0]["values"] is not a.state()["changes"]
    a.edit("ratio", 2.25)
    assert not batch.preview_valid()
    expect_error(ValueError, "Draft changed since preview", lambda: batch.commit())
    assert writes == {"A": [], "B": []} and len(a.state()["changes"]) == 2
    a.edit("ratio", 2.5)
    expect_error(ValueError, "Preview before", batch.commit)
    batch.preview(["motor-A","motor-B"])
    # First target's callback fails, second still commits independently.
    failing["A"] = True
    batch.commit()
    state = batch.state()
    first, second = state["rows"]
    assert writes["A"] == [{"speed": 1500.0, "ratio": 2.5}] and writes["B"] == [{"speed": 2500.0}]
    assert first["status"] == "failed" and first["error"] == "motor A offline" and set(first["failures"]) == {"speed", "ratio"}
    assert first["failures"]["speed"] == "motor A offline" and first["pending"] is False and first["acknowledged"] is False and first["actual"] == {}
    assert second["status"] == "confirmed" and second["error"] == "" and second["failures"] == {} and second["actual"] == {"speed": 2500.0}
    assert a.state()["changes"] == {"speed": 1500.0, "ratio": 2.5} and values["A"]["speed"] == 10.0
    expect_error(ValueError, "Preview before commit", lambda: batch.commit())
    # Retry resubmits only the failed target and only still-dirty failed rows; successful B excluded.
    failing["A"] = False
    batch.commit(retry=True)
    retried = batch.state()["rows"]
    assert writes["B"] == [{"speed": 2500.0}]  # never resent successful B
    assert writes["A"][-1] == {"speed": 1500.0, "ratio": 2.5}
    assert retried[0]["status"] == "confirmed" and retried[1]["status"] == "confirmed"
    assert retried[0]["actual"] == {"speed": 1500.0, "ratio": 2.5} and values["A"] == {"speed": 1500.0, "ratio": 2.5}
    assert a.state()["failures"] == {} and a.state()["changes"] == {}
    # A failed write whose device reports a mismatched/stale readback records actual and partial success.
    a.edit("speed", 1600); a.edit("ratio", 3.0)
    batch.preview(["motor-A"])
    old_write = a.submit
    def stale_write(changes):
        writes["A"].append(dict(changes))
        return {"speed": 1600.0, "ratio": 1.5}
    a.submit = stale_write
    batch.commit()
    row = batch.state()["rows"][0]
    assert row["status"] == "failed" and row["actual"] == {"speed": 1600.0, "ratio": 1.5}
    assert row["failures"] == {"ratio": "Readback mismatch"}, row["failures"]
    assert a.state()["changes"] == {"ratio": 3.0} and a.state()["rows"][0]["dirty"] is False and a.state()["rows"][1]["dirty"] is True
    # Next retry sends only the still-failing ratio row, excludes speed.
    a.submit = old_write; before_writes = len(writes["A"])
    batch.commit(retry=True)
    assert writes["A"][before_writes] == {"ratio": 3.0}
    assert batch.state()["rows"][0]["status"] == "confirmed" and a.state()["actual"]["ratio"] == 3.0
    # Deferred transport: synchronous callback returns None -> pending, transport ACK != device confirmation.
    before = a.state()["ticket"]
    a.submit = lambda changes: None
    a.edit("ratio", 4.0)
    a.write()
    pending = a.state()
    assert pending["ticket"] == before + 1 and pending["pending"] is True and pending["acknowledged"] is False
    assert pending["actual"]["ratio"] == 3.0 and pending["changes"] == {"ratio": 4.0}
    assert a.acknowledge(before) is False  # wrong generation
    assert a.acknowledge(pending["ticket"]) is True and a.state()["acknowledged"] is True
    expect_error(ValueError, "Readback pending", lambda: a.write())
    assert a.resolve(before, {"ratio": 4.0}) is False and a.state()["pending"] is True  # stale reply ignored
    assert a.resolve(pending["ticket"], {"ratio": 4.0}) is True
    done = a.state()
    assert done["pending"] is False and done["acknowledged"] is False and done["actual"]["ratio"] == 4.0 and done["changes"] == {}
    assert a.resolve(pending["ticket"], {"ratio": 7.0}) is False  # duplicate/late reply ignored
    # Missing/invalid/mismatched readbacks are isolated per key; actual is only parsed observed values.
    a.submit = lambda changes: {"ratio": 99.0}
    a.edit("ratio", 2.2); a.edit("speed", 1700)
    try:
        a.write()
        raise AssertionError("expected readback failure")
    except ValueError as error:
        assert "ratio" in str(error) and "speed" in str(error), str(error)
    bad = a.state()
    assert bad["failures"] == {"ratio": "Expected 0 through 5", "speed": "Missing readback"}, bad["failures"]
    assert bad["actual"] == {"ratio": 4.0, "speed": 1600.0} and bad["changes"] == {"ratio": 2.2, "speed": 1700.0}
    # Cancel retires only matching pending transaction and keeps drafts; reset restores observed values.
    a.submit = lambda changes: None
    a.write()
    gen = a.state()["ticket"]
    assert a.cancel("User cancelled", gen) is True
    cancelled = a.state()
    assert cancelled["pending"] is False and cancelled["ticket"] == gen + 1 and set(cancelled["failures"]) == {"ratio", "speed"}
    assert cancelled["changes"] == {"ratio": 2.2, "speed": 1700.0}
    assert a.cancel("again", gen) is False
    a.reset()
    reset = a.state()
    assert reset["changes"] == {} and reset["failures"] == {} and reset["rows"][0]["value"] == 1600.0 and reset["rows"][1]["value"] == 4.0
    # A pending batch row becomes stale when its grid context/ticket changes; stale rows are never pending/ACKed.
    a.edit("speed", 1800)
    batch.preview(["motor-A"])
    batch.commit()  # deferred transport returns no reply yet
    waiting = batch.state()["rows"][0]
    assert waiting["status"] == "pending" and waiting["pending"] is True and waiting["acknowledged"] is False
    a.bind("motor-C")
    stale_batch = batch.state()["rows"][0]
    assert stale_batch["status"] == "stale" and stale_batch["pending"] is False and stale_batch["acknowledged"] is False
    assert stale_batch["context"] == "motor-C" and a.state()["actual"] == {} and a.state()["changes"] == {}
    expect_error(ValueError, "Preview before commit", lambda: batch.commit())
    expect_error(ValueError, "Target changed or busy", lambda: batch.commit(retry=True))
    # Direct grid retry requires unchanged context.
    a.edit("speed", 111); a.failures["speed"] = "offline"
    expect_error(ValueError, "Parameter target changed", lambda: a.retry_failed("motor-A"))
    # Complete state row keys for audit.
    expected_row_keys = {"key","label","unit","value","current","choices","toggle","bounds","dirty","error","numeric","enabled","visible","readonly","reason"}
    assert all(expected_row_keys <= set(row) for row in a.state()["rows"])
    expected_batch_keys = {"target","status","values","error","failures","ticket","context","pending","acknowledged","actual"}
    assert all(set(row) == expected_batch_keys for row in batch.state()["rows"])
    CHECKS["parameter_grid_batch"] = "passed"


# 8. Serial/Terminal real interaction contract using the offline Loopback transport only.
def check_serial_terminal_traffic():
    peer = Loopback(respond=lambda data: b"echo:" + data, delay_ms=5)
    port = Serial(simulation=peer)
    assert port.simulation is peer and not hasattr(port, "device")  # simulation is the explicit offline test transport
    initial = port.state()
    assert set(initial) == set(schema.RESOURCE_SPECS["serial"]["state"])
    assert initial["simulated"] is True and initial["connected"] is False
    assert initial["port"] == "" and initial["ports"] == ["SIM"]  # only offline simulation is advertised; no COM port opened
    assert (initial["baudrate"], initial["data_bits"], initial["parity"], initial["stop_bits"], initial["flow"]) == (115200, 8, "none", 1, "none")
    expect_error(ValueError, "Data bits", lambda: port.open(data_bits=9))
    assert port.state()["connected"] is False and "Data bits" in port.state()["error"]
    # Explicit open with actual configurable serial framing; Loopback never touches real hardware.
    port.open(baudrate=57600, data_bits=7, parity="odd", stop_bits=1.5, flow="rtscts")
    opened = port.state()
    assert opened["connected"] is True and opened["simulated"] is True and opened["port"] == "SIM"
    assert (opened["baudrate"], opened["data_bits"], opened["parity"], opened["stop_bits"], opened["flow"]) == (57600, 7, "odd", 1.5, "rtscts")
    assert opened["error"] == "" and peer.is_open is True and peer.state()["is_open"] is True
    expect_error(ValueError, "Already connected", port.open)
    model = Terminal(port)
    assert set(model.state()) == set(schema._TERMINAL["state"])
    assert model.state()["simulated"] is True and model.state()["connected"] is True and model.state()["port"] == "SIM"
    assert model.state()["mode"] == "text" and model.state()["codec"] == "utf-8" and model.state()["tx_ending"] == ""
    # Independent RX/TX format and codec; ending is a raw TX-only suffix.
    model.rx.configure(mode="text", codec="utf-8")
    model.tx.configure(mode="text", codec="utf-8", ending="\r\n")
    configured = model.state()
    assert configured["mode"] == "text" and configured["codec"] == "utf-8" and configured["tx_mode"] == "text" and configured["tx_codec"] == "utf-8"
    assert configured["tx_ending"] == "\r\n" and configured["rx"]["mode"] == "text" and configured["tx"]["mode"] == "text"
    payload = "温度\n".encode("utf-8")
    assert len(payload) == 7 and payload.hex(" ") == "e6 b8 a9 e5 ba a6 0a"
    model.feed(payload[:3], timestamp=1.0)
    partial = model.state()
    assert partial["received"] == 3 and partial["rx"]["text"] == "温" and partial["lines"] == ["温"] and partial["rx_time"] == 1.0  # incomplete final UTF-8 code point stays buffered
    model.feed(payload[3:], timestamp=1.01)
    received = model.state()
    assert set(received) == set(schema._TERMINAL["state"])
    assert received["rx"]["text"] == "温度\n" and received["rx"]["hex"] == "e6 b8 a9 e5 ba a6 0a"
    assert received["received"] == 7 and received["rx_time"] == 1.01 and received["tx_time"] is None
    events = model.events()
    assert [(event["direction"], event["time"], event["data"]) for event in events[-2:]] == [("rx", 1.0, payload[:3]), ("rx", 1.01, payload[3:])]
    assert events[-2]["hex"] == "e6 b8 a9" and events[-1]["hex"] == "e5 ba a6 0a"
    # Switching RX to hex does not alter TX; the same raw bytes decode as hex lines.
    model.rx.configure(mode="hex")
    hexed = model.state()
    assert hexed["mode"] == "hex" and hexed["tx_mode"] == "text" and hexed["tx_codec"] == "utf-8" and hexed["tx_ending"] == "\r\n"
    assert hexed["rx"]["mode"] == "hex" and hexed["lines"] == ["e6 b8 a9 e5 ba a6 0a"] and hexed["rx"]["text"] == "温度\n"
    # Text TX: UTF-8 encode then append raw CR LF; loopback echoes asynchronously only on explicit advance.
    sent_text = "启动".encode("utf-8") + b"\r\n"
    assert len(sent_text) == 8 and sent_text.hex(" ") == "e5 90 af e5 8a a8 0d 0a"
    assert model.send("启动") is None
    after_send = model.state()
    assert after_send["sent"] == 8 and after_send["tx"]["hex"] == sent_text.hex(" ") and after_send["tx"]["text"] == "启动\r\n"
    assert after_send["tx_time"] is not None and after_send["tx_time"] == after_send["tx"]["time"] and after_send["tx"]["codec"] == "utf-8"
    assert after_send["tx"]["mode"] == "text" and after_send["tx"]["ending"] == "\r\n" and after_send["tx"]["sent"] == 8
    assert peer.state()["pending"] == 1 and peer.state()["elapsed"] == 0 and model.state()["received"] == 7
    peer.advance(4); assert model.state()["received"] == 7 and peer.state()["pending"] == 1
    peer.advance(1)
    echoed = b"echo:" + sent_text
    assert peer.state()["pending"] == 0 and peer.state()["elapsed"] == 5 and peer.state()["is_open"] is True
    after_echo = model.state()
    assert after_echo["received"] == 7 + len(echoed) == 20 and after_echo["rx_time"] > after_echo["tx_time"]
    assert after_echo["rx"]["hex"] == (payload + echoed).hex(" ") and after_echo["sent"] == 8
    tx_events = [event for event in model.events() if event["direction"] == "tx"]
    rx_events = [event for event in model.events() if event["direction"] == "rx"]
    assert len(tx_events) == 1 and tx_events[0]["data"] == sent_text and tx_events[0]["hex"] == sent_text.hex(" ")
    assert rx_events[-1]["data"] == echoed and rx_events[-1]["hex"] == echoed.hex(" ")
    # Text decoding of echoed raw bytes (RX codec still UTF-8, mode hex only changes display).
    model.rx.configure(mode="text")
    assert model.state()["rx"]["text"] == "温度\necho:启动\r\n"
    # TX encoding is configurable: GB18030 + LF; explicit RX hex shows the exact bytes returned.
    model.rx.configure(mode="hex")
    model.tx.configure(mode="text", codec="gb18030", ending="\n")
    gb = "电机".encode("gb18030") + b"\n"
    before = model.state()["sent"]; before_rx = model.state()["received"]
    assert model.send("电机") is None
    assert model.state()["sent"] == before + len(gb) and model.state()["tx"]["codec"] == "gb18030" and model.state()["tx"]["ending"] == "\n"
    assert model.state()["tx"]["hex"] == (sent_text + gb).hex(" ") and model.state()["tx"]["text"] == (sent_text + gb).decode("gb18030")
    peer.advance(5)
    fresh = model.state()
    assert fresh["received"] == before_rx + len(b"echo:") + len(gb)
    assert fresh["rx"]["hex"].endswith((b"echo:" + gb).hex(" ")) and [event for event in model.events() if event["direction"] == "rx"][-1]["data"] == b"echo:" + gb
    # Hex TX parses byte pairs and rejects any nonempty ending, in both configuration and send.
    model.tx.configure(mode="hex", ending="")
    expect_error(ValueError, "Include terminators", lambda: model.tx.configure(ending="\r\n"))
    expect_error(ValueError, "Include terminators", lambda: model.tx.configure(ending="\n"))
    assert model.state()["tx"]["mode"] == "hex" and model.state()["tx_ending"] == ""
    before = model.state()["sent"]; before_rx = model.state()["received"]
    assert model.send("01 ff") is None
    assert model.state()["sent"] == before + 2 and model.state()["tx"]["hex"] == (sent_text + gb + b"\x01\xff").hex(" ")
    peer.advance(5)
    assert model.state()["received"] == before_rx + len(b"echo:") + 2
    assert [event for event in model.events() if event["direction"] == "rx"][-1]["data"] == b"echo:\x01\xff"
    # Validation diagnostics do not silently change configured mode/codec/ending.
    expect_error(ValueError, "Mode", lambda: model.rx.configure(mode="binary"))
    expect_error(ValueError, "Unknown codec", lambda: model.tx.configure(codec="not-a-codec"))
    expect_error(ValueError, "Ending applies to transmit only", lambda: model.rx.configure(ending="\n"))
    expect_error(ValueError, "Expected string ending", lambda: model.tx.configure(mode="text", ending=3))
    expect_error(ValueError, "Expected string ending", lambda: model.tx.configure(mode="text", ending=b"\n"))
    model.tx.configure(mode="text", codec="ascii", ending="")
    assert model.state()["tx_mode"] == "text" and model.state()["tx_codec"] == "ascii" and model.state()["tx"]["ending"] == ""
    assert model.send("ok") is None and model.state()["tx"]["hex"].endswith("6f 6b")
    peer.advance(5)
    assert [event for event in model.events() if event["direction"] == "rx"][-1]["data"] == b"echo:ok"
    # Loopback injection delivers unsolicited bytes to the real subscription; disconnected TX diagnostics.
    before_rx = model.state()["received"]
    peer.inject(b"XY")
    assert model.state()["received"] == before_rx + 2 and model.state()["rx"]["hex"].endswith("58 59")
    assert [event for event in model.events() if event["direction"] == "rx"][-1]["data"] == b"XY"
    port.close()
    closed = port.state()
    assert closed["connected"] is False and closed["simulated"] is True and closed["error"] == "" and peer.is_open is False and peer.state()["is_open"] is False
    assert model.state()["connected"] is False and model.state()["simulated"] is True
    model.close()
    # Standalone TerminalBuffer has the same directional encoders and bounded state (17 keys).
    buffer = TerminalBuffer(capacity=8)
    buffer.feed(b"abcd", timestamp=2.0); buffer.feed(None)
    assert buffer.state()["text"] == "abcd" and buffer.state()["received"] == 4
    assert set(buffer.state()) == set(schema._TERMINALBUFFER["state"]) and "mode" in buffer.state() and "tx_ending" in buffer.state()
    METRICS["serial_terminal"] = {"serial_state_keys": sorted(initial), "terminal_state_keys": sorted(received),
        "terminal_buffer_state_keys": sorted(buffer.state()), "rx_payload_hex": payload.hex(" "), "tx_utf8_crlf_hex": sent_text.hex(" "),
        "echo_hex": echoed.hex(" "), "gb18030_lf_hex": gb.hex(" "), "tx_sent_bytes": model.state()["sent"], "loopback": peer.state()}
    CHECKS["serial_terminal_contract"] = "passed"



# 9. Schema and public docs pairing for shared SecondaryWindow lifecycle and enums.
def check_schema_contracts():
    runtime_spec = schema.RUNTIME["corig.SecondaryWindow"]
    expected = {"name","visible","minimized","created","mounted","destroyed","environment","environment_hidden","requested_visible","request","active_hidden","closed","host"}
    assert set(runtime_spec["state"]) == expected, runtime_spec["state"]
    lifecycle = runtime_spec["lifecycle"]
    for phrase in ("request=='hide'", "closed=true and active_hidden=false", "visible is actual host visibility", "idempotent"):
        assert phrase in lifecycle or phrase in runtime_spec["returns"], (phrase, lifecycle)
    for phrase in ("mounted", "environment_hidden", "requested_visible", "active_hidden", "closed", "host{pid,worker,running,role}"):
        assert phrase in runtime_spec["returns"], phrase
    assert "count must equal" in schema.PUBLIC_DETAILS["ui.row"]["conditions"]["widths"]
    assert "count must equal" in schema.PUBLIC_DETAILS["ui.column"]["conditions"]["heights"]
    # Runtime state declarations must match actual objects probed above.
    port = Serial(simulation=Loopback()); model = Terminal(port); buf = TerminalBuffer()
    grid = ui.ParameterGrid([ui.number("N", name="n", value=1)], lambda keys: {"n": 1}, lambda values: values)
    batch = ui.ParameterBatch({"A": grid})
    actual = {"terminal": model.state(), "buffer": buf.state(), "serial": port.state(), "grid": grid.state(), "batch": batch.state()}
    assert set(schema._TERMINAL["state"]) == set(actual["terminal"]), set(schema._TERMINAL["state"]) ^ set(actual["terminal"])
    assert set(schema._TERMINALBUFFER["state"]) == set(actual["buffer"])
    assert set(schema.RESOURCE_SPECS["serial"]["state"]) == set(actual["serial"])
    assert set(schema._GRID["state"]) == set(actual["grid"])
    assert set(schema._BATCH["state"]) == set(actual["batch"])
    assert "simulated" in schema.RESOURCE_SPECS["serial"]["state"]
    assert "simulated" in schema._TERMINAL["state"]
    # Shared B3 measurement provenance vocabulary is published in schema for G/evidence parity.
    conditions = schema.PUBLIC_DETAILS["inspection.measurements"]["conditions"]["required.source"]
    assert "inspection.usability" not in schema.PUBLIC_DETAILS
    for value in ("declared", "derived", "explicit", "content", "default", "unknown"):
        assert value in conditions, value
    # Resource metadata example and schema examples still compile/load.
    from contracts import examples
    for name in ("select", "table", "history_stats", "parameter_batch", "workspace"):
        assert isinstance(examples.EXAMPLES[name], str) and examples.EXAMPLES[name]
    CHECKS["schema_contracts"] = "passed"


if __name__ == "__main__":
    started = time.monotonic()
    for name, check in (("layout_tracks", check_layout_tracks), ("select_dynamic", check_select_dynamic),
                        ("table_contract", check_table_contract), ("dynamic_display_state", check_dynamic_display_state),
                        ("history_stats", check_history_stats), ("series_small", check_series_small_contracts),
                        ("series_large", check_series_large_deterministic), ("parameter_grid_batch", check_parameter_grid_batch),
                        ("serial_terminal", check_serial_terminal_traffic), ("schema", check_schema_contracts)):
        check()
    METRICS["seconds"] = round(time.monotonic() - started, 3)
    report = {"checks": CHECKS, "metrics": METRICS}
    (out / "contracts-report.json").write_text(json.dumps(report, ensure_ascii=False, indent=2), "utf8")
    print(json.dumps(report, ensure_ascii=False))
