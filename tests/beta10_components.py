"""Beta 10 component composition checks: external parameter search, data-view tools and terminal parts."""
import json
import os
from pathlib import Path
import subprocess
import sys
import time
from urllib.parse import parse_qsl

from evidence import workspace

out = workspace()
env = {key: value for key, value in os.environ.items() if not key.startswith("CORIG_")}
env.update(CORIG_DATA=str(out / "data"), CORIG_SCOPE=out.name,
           USERPROFILE=str(out / "user"), LOCALAPPDATA=str(out / "profile"))
(out / "user").mkdir()
(out / "profile").mkdir()
os.environ.update(env)
root = Path(__file__).resolve().parents[1]
target = Path(sys.argv[1]).resolve(strict=True) if len(sys.argv) > 1 else root
if target.is_file():
    target = target.parent
sdk = target / "sdk" if (target / "sdk").is_dir() else target
sys.path.insert(0, str(sdk))

from corig import ui
from corig.resources.serial import Serial
from corig.traffic import Loopback, Terminal
from corig.series import Series
from corig.resources.waveform import Waveform
from corig.streams import SampleStream
from unittest.mock import patch


def expect_error(kind, text, call):
    try:
        call()
    except kind as error:
        assert text in str(error), (text, str(error))
    else:
        raise AssertionError(f"Expected {kind.__name__} containing {text!r}")


def fields_by_name(form, snapshot):
    cells = form.fields(snapshot)
    assert len(cells) == 3 * len(form.records["dashboard"])
    rows = {}
    for index in range(0, len(cells), 3):
        parsed = dict(parse_qsl(cells[index], keep_blank_values=True))
        spec = rows.setdefault(parsed.get("view_id") or parsed.get("name"), {})
        spec.update(parsed)
        spec["_value"] = cells[index + 1]
        spec["_error"] = cells[index + 2]
    return rows


def make_fields():
    return [
        ui.number("Voltage", name="v", unit="V", value=1),
        ui.number("Current", name="i", unit="A", value=2),
        ui.select("Mode", {"fast": "Fast", "safe": "Safe"}, name="mode", value="fast"),
        ui.switch("Enabled", name="enabled", value=True),
        ui.number("Gain", name="gain", value=3),
    ]


def parameter_composition():
    fields = make_fields()
    calls = []
    def write(changes):
        calls.append(dict(changes))
        return dict(changes)
    grid = ui.ParameterGrid(fields, lambda keys: {"v": 1, "i": 2, "mode": "fast", "enabled": True, "gain": 3}, write)
    initial = grid.state()
    assert initial["total"] == initial["matching"] == 5 and initial["filtered"] is False
    assert [row["key"] for row in initial["rows"]] == ["v", "i", "mode", "enabled", "gain"]
    grid.search("volt")
    assert grid.visible_keys() == ["v"] and grid.state()["matching"] == 1 and grid.state()["filtered"] is True
    grid.search("")
    grid.set_filter(lambda row: row["unit"] != "A")
    assert grid.visible_keys() == ["v", "mode", "enabled", "gain"] and grid.state()["total"] == 5
    grid.set_filter(lambda row: row["key"] in {"v", "mode", "gain"})
    grid.search("v voltage")
    assert grid.visible_keys() == ["v"]
    assert grid.state()["query"] == "v voltage" and grid.state()["filtered"] is True
    grid.edit("i", "7.5")
    assert grid.fields["i"].value == 7.5
    assert grid.changes() == {"i": 7.5}
    assert grid.state()["matching"] == 1
    grid.clear_filter()
    assert grid.visible_keys() == ["v", "i", "mode", "enabled", "gain"] and grid.state()["filtered"] is False
    expect_error(TypeError, "filter must be callable", lambda: ui.ParameterGrid(fields, None, write, filter="bad"))
    expect_error(TypeError, "search_text must be callable", lambda: ui.ParameterGrid(fields, None, write, search_text=5))

    # Extended search text is public state used by the browser search match.
    indexed = ui.ParameterGrid(fields, lambda keys: {"v": 1, "i": 2, "mode": "fast", "enabled": True, "gain": 3}, write,
                               filter=lambda row: row["unit"] != "A",
                               search_text=lambda row: " ".join(str(x) for x in (row["unit"], row["choices"][0] if row["choices"] else "", row["toggle"])))
    rows = indexed.state()["rows"]
    assert any(row.get("search_extra") and "V" in row["search_extra"] for row in rows)
    assert any("safe" in row["search_extra"] for row in rows)
    indexed.search("safe")
    assert indexed.visible_keys() == ["mode"]
    indexed.search("true")
    assert indexed.visible_keys() == ["enabled"]
    invalid = ui.ParameterGrid(fields, None, write, search_text=lambda row: 5)
    expect_error(TypeError, "search_text must return a string", lambda: invalid.state())

    view = ui.parameter_table(model=grid, name="params")
    plain = ui.Form(ui.column(view))
    assert "tools" not in fields_by_name(plain, {"params": grid.state()})["params"]
    assert "search" not in fields_by_name(plain, {"params": grid.state()})["params"]
    tools = ui.parameter_table(model=grid, name="params_tools", tools=False, search=False)
    form = ui.Form(ui.column(tools))
    spec = fields_by_name(form, {"params_tools": grid.state()})["params_tools"]
    assert spec["tools"] == "False" and spec["search"] == "False"
    assert json.loads(spec["_value"])["total"] == 5
    grid.search("volt")
    spec = fields_by_name(form, {"params_tools": grid.state()})["params_tools"]
    assert len(json.loads(spec["_value"])["rows"]) == 1
    assert grid.changes() == {"i": 7.5}
    grid.clear_filter()
    only_external = ui.Form(ui.column(ui.parameter_table(model=grid, name="params_external", search=False)))
    spec = fields_by_name(only_external, {"params_external": grid.state()})["params_external"]
    assert spec["search"] == "False" and "tools" not in spec
    expect_error(ValueError, "Model already owns", lambda: ui.parameter_table(model=grid, filter=lambda row: True))

    # Classic parameters hide only the built-in filter bar while keeping editors and status.
    bank = ui.Parameters(ui.number("A", name="a"), ui.number("B", name="b"), apply=lambda values: values)
    default = ui.Form(ui.column(ui.parameters(bank, name="plain_bank")))
    spec = fields_by_name(default, {name: device.state() for name, device in default.devices.items()})["plain_bank"]
    assert "filters" not in spec
    quiet = ui.Form(ui.column(ui.parameters(bank, name="quiet_bank", filters=False)))
    spec = fields_by_name(quiet, {name: device.state() for name, device in quiet.devices.items()})["quiet_bank"]
    assert spec["filters"] == "False"
    assert "a" in quiet.devices and "b" in quiet.devices and "quiet_bank" in quiet.devices

    # A dynamic source can change the displayed rows while preserving drafts.
    rows = [ui.number("One", name="one", value=1), ui.number("Two", name="two", value=2)]
    source = lambda: rows
    dynamic = ui.ParameterGrid([], None, write, source=source)
    assert dynamic.visible_keys() == ["one", "two"]
    dynamic.edit("one", "4")
    dynamic.search("one")
    rows.reverse()
    assert dynamic.visible_keys() == ["one"] and dynamic.changes() == {"one": 4}
    dynamic.clear_filter()
    assert dynamic.visible_keys() == ["two", "one"]


class Lines:
    def state(self):
        return {"lines": ["alpha", {"msg": "beta", "level": "warn"}], "nested": {"items": [{"id": "A", "v": 1}, {"id": "B", "v": 2}]}}


def data_view_composition():
    device = Lines()
    search = ui.text("Search", name="log_search", value="")
    pause = ui.switch("Pause", name="log_pause", value=False)
    view = ui.log(device, "lines", tools=False, query=search, paused=pause, name="log_view")
    form = ui.Form(ui.column(search, pause, view))
    def snap():
        return {name: control.state() for name, control in form.devices.items()}
    spec = fields_by_name(form, snap())["log_view"]
    assert spec["tools"] == "False" and spec["search"] == "False"
    assert spec["query"] == "" and spec["paused"] == "False"
    assert json.loads(spec["_value"]) == ["alpha", {"msg": "beta", "level": "warn"}]
    search.set_value("beta")
    pause.set_value(True)
    spec = fields_by_name(form, snap())["log_view"]
    assert spec["query"] == "beta" and spec["paused"] == "True"
    search.set_value("")
    pause.set_value(False)
    spec = fields_by_name(form, snap())["log_view"]
    assert spec["query"] == "" and spec["paused"] == "False"

    default = ui.Form(ui.column(ui.log(device, "lines", name="log_default")))
    spec = fields_by_name(default, {"log_default": device.state()})["log_default"]
    assert "tools" not in spec and "search" not in spec and "query" not in spec and "paused" not in spec
    hidden_search = ui.Form(ui.column(ui.log(device, "lines", search=False, name="log_nosearch")))
    spec = fields_by_name(hidden_search, {"log_nosearch": device.state()})["log_nosearch"]
    assert spec["search"] == "False" and "tools" not in spec and "paused" not in spec
    static = ui.Form(ui.column(ui.log(device, "lines", query="alpha", paused=True, name="log_static")))
    spec = fields_by_name(static, {"log_static": device.state()})["log_static"]
    assert spec["query"] == "alpha" and spec["paused"] == "True" and spec["search"] == "False"
    partial = ui.Form(ui.column(ui.log(device, "lines", query=search, name="log_partial")))
    spec = fields_by_name(partial, {name: control.state() for name, control in partial.devices.items()})["log_partial"]
    assert "tools" not in spec and spec["search"] == "False" and spec["query"] == ""

    events = ui.Form(ui.column(ui.events(device, "lines", tools=False, query=search, name="events_view")))
    spec = fields_by_name(events, {name: control.state() for name, control in events.devices.items()})["events_view"]
    assert spec["tools"] == "False" and spec["search"] == "False" and spec["query"] == ""

    table = ui.Form(ui.column(ui.table(device, "nested.items", columns={"id": "ID", "v": "Value"}, row_key="id",
                                        tools=False, search=False, query=search, name="items")))
    spec = fields_by_name(table, snap() | {"items": device.state()})["items"]
    assert spec["tools"] == "False" and spec["search"] == "False" and spec["query"] == ""
    assert json.loads(spec["_value"]) == [{"id": "A", "v": 1}, {"id": "B", "v": 2}]
    search.set_value("B")
    spec = fields_by_name(table, snap() | {"items": device.state()})["items"]
    assert spec["query"] == "B"

    expect_error(ValueError, "tools must be true or false", lambda: ui.log(device, "lines", tools="yes"))
    expect_error(ValueError, "tools and search must be true or false", lambda: ui.log(device, "lines", search="no"))
    expect_error(TypeError, "query must be a control", lambda: ui.log(device, "lines", query=42))
    expect_error(TypeError, "paused must be a control", lambda: ui.log(device, "lines", paused=42))
    # Group tables use the matrix renderer and must reject options they cannot honor.
    from corig.signals import Group
    group = Group(["A"])
    group.signal("v")
    expect_error(ValueError, "Group tables use", lambda: ui.table(group, columns=["v"], name="grouped", tools=False))


def terminal_composition():
    peer = Loopback()
    port = Serial(simulation=peer)
    model = Terminal(port)
    try:
        rx = ui.receive_controls(model, prefix="term_")
        tx = ui.transmit_controls(model, prefix="term_")
        assert list(rx) == ["format", "encoding", "save", "clear"]
        assert list(tx) == ["message", "period", "format", "encoding", "ending", "send", "stop"]
        assert {rx["format"].name, rx["encoding"].name, rx["save"].name, rx["clear"].name} == {
            "term_format", "term_encoding", "term_save", "term_clear"}
        assert {tx["message"].name, tx["period"].name, tx["format"].name, tx["encoding"].name,
                tx["ending"].name, tx["send"].name, tx["stop"].name} == {
            "term_message", "term_period", "term_tx_format", "term_tx_encoding", "term_tx_ending", "term_send", "term_stop"}
        rx["format"].set_value("hex")
        assert model.rx.mode == "hex" and model.tx.mode == "text"
        rx["format"].set_value("text")
        tx["format"].set_value("hex")
        assert model.tx.mode == "hex" and model.rx.mode == "text"
        tx["format"].set_value("text")

        default = ui.receive(model, prefix="rx_")
        assert default.kind == "desk" and [part.kind for part in default.children] == ["tools", "log", "strip"]
        assert default.children[0].kind == "tools" and default.children[-1].kind == "strip"
        assert [control.name for control in default.children[0].children] == ["rx_format", "rx_encoding", "rx_save", "rx_clear"]
        assert len(default.children[-1].children) == 4
        bare = ui.receive(model, prefix="rx_", toolbar=False, status=False, log_tools=False)
        assert isinstance(bare, ui.View) and bare.kind == "log" and bare.options["tools"] is False
        assert bare.options["field"] == "lines" and bare.options["limit"] == 2000
        no_toolbar = ui.receive(model, prefix="rx_", toolbar=False)
        assert [part.kind for part in no_toolbar.children] == ["log", "strip"]
        expect_error(ValueError, "log_tools must be true or false", lambda: ui.receive(model, log_tools=1))
        expect_error(ValueError, "requires a center region", lambda: ui.terminal(port, model=model, name="term", center=False))

        compact = ui.receive(model, prefix="term_", toolbar=False, status=False, log_tools=False)
        shell = ui.terminal(port, model=model, name="term",
                           toolbar=[port.view(name="term"), rx["format"], tx["format"]],
                           center=compact, bottom=ui.toolbar(rx["clear"], tx["message"], tx["send"]))
        assert shell.kind == "workspace"
        assert shell.children[0].children[0].kind == "toolbar"
        form = ui.Form(shell)
        assert {"term", "term_format", "term_tx_format", "term_terminal", "term_message", "term_send"} <= set(form.devices)
        assert "term_clear" in form.devices and "term_tx_encoding" not in form.devices
        records = form.records["dashboard"]
        assert any(dict(parse_qsl(spec)).get("kind") == "log" and dict(parse_qsl(spec)).get("tools") == "False" for spec, _, _ in records)
        unassembled = ui.terminal(port, model=model, name="term", toolbar=False, bottom=False)
        unassembled_form = ui.Form(unassembled)
        roles = [dict(parse_qsl(spec)).get("role") for spec, _, _ in unassembled_form.records["dashboard"] if dict(parse_qsl(spec)).get("kind") == "region"]
        assert roles == ["center"]
        sent = ui.transmit(model, prefix="s_")
        assert sent.kind == "toolbar" and [control.name for control in sent.children] == [
            "s_message", "s_period", "s_tx_format", "s_tx_encoding", "s_tx_ending", "s_send", "s_stop"]
    finally:
        model.close()
        port.close()
        peer.close()


def layout_options():
    board = ui.grid(ui.value("One", value=1), ui.value("Two", value=2), columns=3, min_column_width=220, gap=6)
    assert board.kind == "grid" and board.options["columns"] == 3 and board.options["grid_column_min"] == 220
    form = ui.Form(ui.column(board))
    cells = form.fields({name: device.state() for name, device in form.devices.items()})
    spec = next(dict(parse_qsl(cells[i], keep_blank_values=True)) for i in range(0, len(cells), 3) if dict(parse_qsl(cells[i])).get("kind") == "grid")
    assert spec["columns"] == "3" and spec["grid_column_min"] == "220"
    expect_error(ValueError, "positive CSS pixels", lambda: ui.grid(ui.value("One", value=1), min_column_width=0))
    expect_error(ValueError, "CSS pixels", lambda: ui.grid(ui.value("One", value=1), min_column_width=True))
    expect_error(ValueError, "positive column count", lambda: ui.grid(ui.value("One", value=1), columns=True))
    # One Layout or Control band must be accepted by instrument as a single band.
    button = ui.button("Run", name="run_band")
    top = ui.toolbar(button)
    desk = ui.instrument(workspace=ui.column(ui.value("One", value=1)), toolbar=top, status=ui.readout(ui.value("Two", value=2), "value", "Two"))
    assert desk.kind == "desk" and [part.kind for part in desk.children] == ["tools", "column", "strip"]
    assert desk.children[0].children == (top,)
    compact = ui.toolbar(ui.button("One", name="one"), overflow="auto")
    assert compact.options["overflow"] == "auto"
    good = ui.grid(ui.value("One", value=1), grid_column_min=200)
    assert good.options["grid_column_min"] == 200
    for bad in (True, False, 0, -1, float("nan"), float("inf"), float("-inf"), "180"):
        expect_error(ValueError, "CSS pixels", lambda bad=bad: ui.grid(ui.value("One", value=1), grid_column_min=bad))


def chart_composition():
    history = Series({"a": "V", "b": "A"}, capacity=256)
    for index in range(10):
        history.append(index * 0.1, a=float(index), b=float(index) + 0.5)
    view = history.view(tools=False, name="chart", pixels=300, height=200)
    chart = view.device
    assert "minimal></corig-plot>" in view.options["html"] and "minimal</corig-plot>" not in view.options["html"]

    bar = ui.history_toolbar(chart, pause=True, fit=True, export=("csv", "svg"), fft=True,
                             channels=True, name="chart")
    assert bar.kind == "toolbar"
    controls = {control.name: control for control in bar.children}
    assert {"chart_pause", "chart_fit", "chart_csv", "chart_svg", "chart_fft",
            "chart_channel_a", "chart_channel_b"} == set(controls)
    assert controls["chart_channel_a"].view().kind == "switch"
    assert controls["chart_channel_a"].state()["value"] is True
    pause = controls["chart_pause"]
    assert pause.state()["label"] == "@tr:pause"
    pause.click()
    assert chart.paused and pause.state()["label"] == "@tr:resume"
    pause.click()
    assert not chart.paused and pause.state()["label"] == "@tr:pause"
    controls["chart_fit"].click()
    assert chart.state()["data"]["following"] is True

    channel_b = controls["chart_channel_b"]
    channel_b.set_value("false")
    assert chart.visible_keys() == ["a"] and channel_b.state()["value"] is False
    channel_b.set_value("true")
    assert chart.visible_keys() == ["a", "b"] and channel_b.state()["value"] is True
    extra_channels = ui.history_channels(chart, name="chart_extra")
    extras = {control.name: control for control in extra_channels.children}
    assert set(extras) == {"chart_extra_channel_a", "chart_extra_channel_b"}
    extras["chart_extra_channel_b"].set_value("false")
    assert chart.visible_keys() == ["a"]
    extras["chart_extra_channel_b"].set_value("true")
    assert chart.visible_keys() == ["a", "b"]

    stats = ui.history_stats(chart, name="chart_stats")
    assert stats.kind == "table" and stats.options["tools"] is False and stats.options["search"] is False
    rows = stats.device.state()["rows"]
    assert [row["key"] for row in rows] == ["a", "b"]
    a, b = rows
    assert a["channel"] == "a" and a["count"] == 10 and a["minimum"] == "0" and a["maximum"] == "9" and a["mean"] == "4.5"
    assert a["unit"] == "V" and b["unit"] == "A" and b["mean"] == "5"

    # The bound controls compile as their native widget kinds and share the controller.
    form = ui.Form(ui.column(bar, stats))
    snapshot = {name: device.state() for name, device in form.devices.items()}
    cells = form.fields(snapshot)
    specs = [dict(parse_qsl(cells[i], keep_blank_values=True)) for i in range(0, len(cells), 3)]
    assert any(spec.get("name") == "chart_channel_b" and spec.get("kind") == "switch" for spec in specs)
    assert any(spec.get("name") == "chart_stats" and spec.get("kind") == "table" for spec in specs)
    channel_b.set_value("false")
    assert [row["key"] for row in stats.device.state()["rows"]] == ["a"]
    channel_b.set_value("true")

    export_path = out / "history_components.csv"
    with patch("corig.choose_file", return_value=str(export_path)):
        controls["chart_csv"].click()
    assert export_path.is_file()
    assert export_path.read_text("utf8").splitlines()[0] == "channel,time,value,unit"

    controls["chart_fft"].click()
    assert chart.paused
    assert stats.device.state()["rows"] == []
    expect_error(ValueError, "Choose time view for raw statistics", chart.stats)
    expect_error(ValueError, "Enable at least one history control", lambda: ui.history_toolbar(chart, pause=False))
    expect_error(ValueError, "export expects", lambda: ui.history_toolbar(chart, pause=False, export="xls"))
    expect_error(TypeError, "HistoryChart/Waveform", lambda: ui.history_toolbar(object(), pause=True))
    expect_error(TypeError, "HistoryChart/Waveform", lambda: ui.history_stats(object()))

    # Live waveform has its own model responsibilities: visibility, pause, window and clear.
    stream = SampleStream(2)
    wave = Waveform(stream, names=["Voltage", "Current"], unit="V")
    wview = wave.view("compact", name="wave", height=180)
    assert wview.options["view"] == "compact"
    wbar = ui.waveform_toolbar(wave, pause=True, clear=True, zoom=True, channels=True, name="wave")
    wcontrols = {control.name: control for control in wbar.children}
    assert {"wave_pause", "wave_clear", "wave_window", "wave_channel_Voltage", "wave_channel_Current"} == set(wcontrols)
    assert wcontrols["wave_window"].view().kind == "number"
    assert wcontrols["wave_channel_Current"].view().kind == "switch"
    wpause = wcontrols["wave_pause"]
    assert wpause.state()["label"] == "@tr:pause"
    wpause.click()
    assert wave.state()["paused"] is True and wpause.state()["label"] == "@tr:resume"
    wpause.click()
    assert wave.state()["paused"] is False
    wcontrols["wave_channel_Current"].set_value("false")
    assert wave.state()["visible"] == ["Voltage"]
    wcontrols["wave_channel_Current"].set_value("true")
    assert wave.state()["visible"] == ["Voltage", "Current"]
    wcontrols["wave_window"].set_value("128")
    assert wave.state()["window"] == 128 and wcontrols["wave_window"].state()["value"] == 128
    wcontrols["wave_clear"].click()
    assert wave.state()["displayed"] == 0
    extra_wave = ui.waveform_channels(wave, name="wave_extra")
    wextras = {control.name: control for control in extra_wave.children}
    assert set(wextras) == {"wave_extra_channel_Voltage", "wave_extra_channel_Current"}
    wextras["wave_extra_channel_Current"].set_value("false")
    assert wave.state()["visible"] == ["Voltage"]
    wextras["wave_extra_channel_Current"].set_value("true")
    assert wave.state()["visible"] == ["Voltage", "Current"]
    expect_error(ValueError, "Enable at least one waveform control", lambda: ui.waveform_toolbar(wave, pause=False))


def browser_log_layout():
    """Optional hidden-WebView regression when an executable kit or folder is passed."""
    exe = target if target.is_file() else target / "corig.exe"
    if not exe.is_file():
        print("skip browser_log_layout: pass a kit folder or corig.exe", flush=True)
        return
    source = out / "log_layout_project.py"
    source.write_text('''from corig import App, ui
class Logs:
    def state(self):
        return {"lines": ["09:00:00 system ready", "09:00:01 channel ready", "09:00:02 parameters ready"]}
app = App("Log layout", theme="dark", language="zh-CN", theme_switch=False, window=ui.window(width=1280, height=720))
work = ui.workspace(
    center=ui.column(ui.section("Main", ui.value("State", value="ready", name="state"))),
    right=ui.section("Events", ui.log(Logs(), "lines", name="event_log", limit=80)),
    right_width=280,
)
app.show(ui.workbench(metrics=[ui.value("Voltage", value="48.0", unit="V", name="voltage")], workspace=work))
app.run()
''', "utf8")
    env = dict(os.environ, CORIG_DATA=str(out / "layout-data"), CORIG_SCOPE=out.name)

    def cli(*args, check=True):
        process = subprocess.run([str(exe), *map(str, args)], cwd=out, env=env,
                                 capture_output=True, timeout=90)
        if check and process.returncode:
            raise RuntimeError((args, process.stderr.decode("utf8", "replace")[-600:], process.stdout[:600]))
        return json.loads(process.stdout)

    app = cli("run", source, "--hidden")["app"]
    try:
        time.sleep(.8)
        controls = {item["id"]: item for item in cli("ui", "tree", "--app", app)["controls"]}
        log = controls["event_log"]
        assert log["visible"] and not log.get("clipping"), log
        assert log["rect"][2] <= 280 and log["rect"][3] >= 400, log["rect"]
        cli("capture", "--app", app, "--output", out / "log_layout.png")
    finally:
        cli("stop", "--app", app)


def main():
    parameter_composition()
    print("ok parameter_composition", flush=True)
    data_view_composition()
    print("ok data_view_composition", flush=True)
    terminal_composition()
    print("ok terminal_composition", flush=True)
    layout_options()
    print("ok layout_options", flush=True)
    chart_composition()
    print("ok chart_composition", flush=True)
    browser_log_layout()
    print("ok browser_log_layout", flush=True)
    print("Beta 10 component composition checks passed", flush=True)


main()
