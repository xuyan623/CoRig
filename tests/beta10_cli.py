"""Beta 10 CLI, public contract and executable-public-example consistency checks."""
import argparse
import ast
import json
import os
from pathlib import Path
import subprocess
import sys
import tempfile
from types import SimpleNamespace

ROOT = Path(__file__).resolve().parents[1]
KIT = None
if len(sys.argv) > 1 and sys.argv[1] != "--unit":
    KIT = Path(sys.argv[1]).resolve(strict=True)
    if KIT.is_file():
        KIT = KIT.parent
SDK = (KIT / "sdk") if KIT is not None and (KIT / "sdk").is_dir() else ROOT / "sdk"
sys.path.insert(0, str(SDK))

import wire
from runtime_ops import state as state_ops
from commands import project as project_ops
from commands.discovery import describe_api
from contracts.discovery import describe_names, runtime_api
from corig import ui
from corig.series import Series
from corig.resources.serial import Serial
from corig.components import Panel
from corig.resources.waveform import Waveform
from corig.streams import SampleStream
from corig.traffic import Loopback, Terminal

DETAIL_FLAGS = ("contract", "guide", "state", "actions", "interaction", "behavior", "composition",
                "units", "lifecycle", "events", "examples", "limitations", "layout", "presentation",
                "verification", "imports", "provides", "requires", "aliases", "category", "style",
                "offline", "signature", "brief", "returns", "state_access", "conditions", "choices")


def describe(*names, **flags):
    options = {key: False for key in DETAIL_FLAGS}
    options.update(names=list(names), project=None)
    options.update(flags)
    return describe_names(SimpleNamespace(**options))


def test_fields_alias_wire():
    parsed = wire.parse(["inspect", "--fields", "resources.history.clock"])
    assert parsed == {"op": "inspect", "full": False, "fields": "resources.history.clock"}
    try:
        wire.parse(["inspect", "--fields", "history.clock", "--full"])
    except wire.UsageError as error:
        text = str(error)
        assert "--fields" in text and "--full" in text
    else:
        raise AssertionError("native parser accepted --fields with --full")
    series = Series({"V": "V"}, capacity=10)
    series.append(1.0, V=2.0)
    app = SimpleNamespace(devices={"history": series}, _services={}, _epoch=0)
    got = state_ops.snapshot(app, {}, detail="fields", fields=[
        "resources.history.clock", "history.units.V", "resources.history.channels.V.0"])
    assert got == {"resources.history.clock": "device", "history.units.V": "V",
                   "resources.history.channels.V.0": (1.0, 2.0)}
    for bad in ("resources.history.none", "history.none", "resources.nope.x"):
        try:
            state_ops.snapshot(app, {}, detail="fields", fields=[bad])
        except ValueError as error:
            assert "Unknown state field: " + bad in str(error), error
        else:
            raise AssertionError("missing field accepted: " + bad)
    assert state_ops.select_fields({"x": {"y": 1}}, ["resources.x.y"]) == {"resources.x.y": 1}
    page = state_ops.read_resource(app, {}, None, "resources.history.channels.V", 0, 2)
    assert page["target"] == "resources.history.channels.V" and page["values"] == [[1.0, 2.0]]
    assert page["total"] == 1
    target = state_ops.read_target(app, {}, None, "resources.history.clock", False, "0123456789abcdef")
    assert target == {"resources.history.clock": "device"}


def _subparser(name):
    import cli
    root = cli.command_parser(ROOT / "app", False, [])
    sub = next(action for action in root._actions if isinstance(action, argparse._SubParsersAction))
    return root, sub.choices[name]


def test_cli_help_and_migrate():
    root, inspect_parser = _subparser("inspect")
    text = " ".join(inspect_parser.format_help().split())
    assert "--full | --fields" in text and "resources.name.field" in text
    assert "flat fields mapping" in text and "channels.ch1.0" in text
    _, read_parser = _subparser("read")
    text = " ".join(read_parser.format_help().split())
    assert "resources.history.channels.ch1" in text and "port.rx" in text and "1..10000" in text
    _, describe_parser = _subparser("describe")
    text = " ".join(describe_parser.format_help().split())
    assert all("--" + flag in text for flag in ("returns", "state_access", "conditions", "choices", "contract", "guide"))
    assert "ui.scope" in text and "HistoryChart" in text and "Selection" in text
    _, migrate_parser = _subparser("migrate")
    text = " ".join(migrate_parser.format_help().split())
    assert "apply requires --output" in text and "outside the source" in text
    assert "Required for apply" in text and "not used by inspect or preview" in text
    assert migrate_parser.parse_args(["apply", "x.py", "--output", "out"]).output == Path("out")
    ns = root.parse_args(["inspect", "--app", "0123456789abcdef", "--fields", "resources.history.clock"])
    assert ns.fields == "resources.history.clock" and ns.full is False
    try:
        root.parse_args(["inspect", "--app", "0123456789abcdef", "--fields", "x", "--full"])
    except BaseException as error:
        assert "--full" in str(error) and "--fields" in str(error)
    else:
        raise AssertionError("CLI accepted conflicting --fields and --full")


def test_contracts():
    scope = describe("ui.scope", contract=True, guide=True, interaction=True)[0]
    assert "group_by" in scope["signature"] and "legend" in scope["signature"]
    assert {"keys", "names", "colors", "visible", "channel_revisions", "window", "paused"} <= set(scope["state"])
    assert {"configure", "channel_meta", "zoom", "pause", "resume"} <= set(scope["actions"])
    assert scope["choices"]["group_by"] == ["unit", "channel", "all"]
    assert scope["choices"]["legend"] == ["auto", "right", "hidden", "floating"]
    assert "wave.state()" in scope["state_access"] and "wave.channel_meta()" in scope["state_access"]
    assert "32 <= window <= 4096" in scope["conditions"]["zoom"]
    assert "may clip" in scope["limitations"] and "legend='hidden'" in scope["limitations"]
    assert {"configure", "channel_meta", "zoom"} <= set(scope["interaction"]["methods"])
    assert scope["guide_kind"] == "recipe"
    assert all(part in scope["guide"] for part in ("wave.configure(", "wave.channel_meta()", "wave.zoom(32)", "ui.scope("))
    compile(scope["guide"], "<scope-guide>", "exec")

    badge = describe("ui.badge", contract=True, guide=True)[0]
    assert badge["state"] == [] and badge["actions"] == [] and "name" not in badge["signature"].replace("**style", "")
    assert "does not accept name" in badge["limitations"] and "Unsupported style: name" in badge["limitations"]
    assert "Unsupported style: name" in badge["conditions"]["name"]
    assert "ui.value" in badge["conditions"]["name"] and "data-corig-id" in badge["conditions"]["name"]
    assert "does not accept name" in describe("ui.badge")[0]["limitations"]
    palette_phrases = "CustomEvent" in badge.get("behavior", "") + badge.get("conditions", {}).get("name", "")
    assert not palette_phrases

    unknown = describe("ui.alarms")[0]
    assert unknown["error"] == "unknown" and {"alarms", "events"} <= set(unknown["suggestions"])
    assert "app.alarms" in unknown["hint"] and "ui.events" in unknown["hint"]
    found = describe_api(SimpleNamespace(op="find", find="alarms", limit=None, project=None))
    assert "events" in found["ui"] and "alarms" in found["runtime"] and "Alarms" in found["runtime"]
    events = describe("ui.events", contract=True)[0]
    assert {"tools", "search", "query"} <= set(events["choices"])
    events_limits = describe("ui.events")[0]["limitations"]
    assert "ui.events(alarms, 'messages')" in events_limits
    assert "tools=False" in events_limits and "search=False" in events_limits and "query=Control" in events_limits
    assert "ui.log" in events["behavior"]
    table_limits = describe("ui.parameter_table")[0]["limitations"]
    assert "Return actual readbacks" in table_limits and "resolve the current ticket" in table_limits
    assert "filter(row)" in table_limits and "grid.search" in table_limits and "model=" in table_limits
    source = (SDK / "contracts" / "discovery.py").read_text("utf8")
    for node in ast.walk(ast.parse(source)):
        if isinstance(node, ast.Dict):
            keys = [key.value for key in node.keys if isinstance(key, ast.Constant) and isinstance(key.value, str)]
            assert len(keys) == len(set(keys)), "duplicate limitation/dict key in discovery.py"

    custom = describe("ui.custom", contract=True)[0]
    assert "CustomEvent" in custom["behavior"] and "Event('palettechange')" in custom["behavior"]
    assert "not provided inside this iframe" not in custom["behavior"]
    assert "window.rigTheme" in custom["behavior"] and "palette" in custom["behavior"]
    assert "window.rigTheme" in custom["conditions"]["theme"] and "palettechange" in custom["conditions"]["theme"]
    assert "dataset.theme" in custom["conditions"]["theme"] and "data-theme" in custom["limitations"]
    assert "invoke(method,payload,scope='')" in custom["actions"]
    targets = custom["targets"]
    assert "data-corig-id > data-corig-name > last segment of source > local tag name" in targets["auto name"]
    assert "data-corig-id" in targets["auto name"] and "corig-" in targets["auto name"]
    assert "-2, -3" in targets["auto name"] and "Ambiguous panel control" in targets["auto name"]
    embedded = targets["embedded plot"]
    for name in ("pause", "reset", "fft", "csv", "svg", "png", "channel-<key>", "selected", "baseline"):
        assert name in embedded, name
    assert "panel.<instance>." in embedded and "board.a.pause" in embedded
    assert "data-corig-scope" in targets["nested scopes"] and "panel.bank.g.pause" in targets["nested scopes"]
    assert "panel.pause" in targets["external controls"] and "never collides" in targets["external controls"]
    assert "corig.call(method, args, sourceElement)" in targets["routing"]
    assert "Panel.invoke(method, payload='{}', scope='')" in targets["routing"]
    assert "only when the callback accepts it" in targets["routing"]
    assert "ValueError" in targets["routing"] and "Undeclared panel operation" in targets["routing"]
    assert "panel.plot.pause" in targets["migration"] and "data-corig-id" in targets["migration"]
    assert "needs no migration" in targets["migration"] and "Single top-level ui.plot/history.view keeps flat chart.* targets" in targets["migration"]
    assert "No migration is needed" in targets["single plot"] and "chart.plot" in targets["single plot"]
    for name in ("chart.pause", "chart.reset", "chart.fft", "chart.csv", "chart.svg", "chart.png", "chart.channel-<key>", "chart.selected", "baseline"):
        assert name in targets["single plot"], name
    custom_limits = describe("ui.custom")[0]["limitations"]
    assert all(term in custom_limits for term in ("data-corig-scope", "data-corig-name", "panel.<instance>.pause", "Ambiguous panel control", "Panel.invoke"))
    assert "panel.plot.pause" in custom_limits and "no migration" in custom_limits
    assert describe("ui.custom", targets=True)[0]["targets"] == targets
    plot_targets = describe("ui.plot", contract=True)[0]["targets"]
    assert "chart.plot" in plot_targets["single plot"] and "No migration" in plot_targets["single plot"]
    for name in ("chart.pause", "chart.reset", "chart.fft", "chart.csv", "chart.svg", "chart.png", "chart.channel-<key>", "chart.selected", "baseline"):
        assert name in plot_targets["single plot"], name
    assert "panel.<instance>" in plot_targets["embedded plot"] and "data-corig-id" in plot_targets["embedded plot"]
    panels = (SDK.parent / "web" / "panels.js")
    if panels.is_file():
        source = panels.read_text("utf8")
        assert "new CustomEvent('corig'" in source and "dataset.theme" in source
        assert "window.rigTheme=palette" in source and "new Event('palettechange')" in source

    workspace = describe("ui.workspace", contract=True)[0]
    assert workspace["choices"]["density"] == ["compact", "standard", "comfortable", "touch"]
    assert "min <= width <= max" in workspace["conditions"]["widths"]
    row = describe("ui.row", contract=True)[0]
    assert "positive finite CSS pixel" in row["choices"]["widths"]
    assert "count must equal" in row["conditions"]["widths"]
    column = describe("ui.column", contract=True)[0]
    assert "heights" in column["choices"] and "one entry per child" in column["choices"]["heights"]
    settings = describe("ui.settings", contract=True, guide=True)[0]
    assert "Layout(kind='host'" in settings["returns"] and "slot='settings'" in settings["returns"]
    assert "Only one ui.settings() entry is allowed per window" in settings["conditions"]["single slot"]
    assert "right rail" in settings["conditions"]["placement"] or "reserves its own right rail" in settings["conditions"]["placement"]
    assert "ui.settings()" in settings["limitations"] or "at most one" in settings["limitations"].lower()
    assert settings["guide_kind"] == "recipe" and "ui.settings()" in settings["guide"]
    compile(settings["guide"], "<settings-guide>", "exec")
    grid = describe("ui.grid", contract=True, guide=True)[0]
    assert "min_column_width" in grid["choices"] and "180" in grid["choices"]["min_column_width"]
    assert "positive column count" in grid["conditions"]["columns"]
    assert "grid_column_min" in grid["conditions"]["min width"]
    assert "min_column_width" in grid["guide"] and compile(grid["guide"], "<grid-guide>", "exec")
    shell = describe("ui.shell", contract=True)[0]
    assert "settings=False" in shell["behavior"] and "theme_switch=False" in shell["behavior"]
    assert "ui.settings()" in shell["behavior"]
    instrument = describe("ui.instrument", contract=True)[0]
    assert "single Layout/Control/View" in instrument["behavior"]
    assert "auto-wrapped" in instrument["limitations"] or "single Layout/Control/View" in instrument["limitations"]
    helper_specs = {
        "history_channels": "conditions",
        "history_toolbar": "choices",
        "history_stats": "conditions",
        "waveform_channels": "conditions",
        "waveform_toolbar": "choices",
    }
    for helper, field_key in helper_specs.items():
        row = describe("ui." + helper, contract=True, guide=True)[0]
        assert row["guide_kind"] == "recipe" and row["returns"] and row[field_key], helper
        assert compile(row["guide"], "<" + helper + ">", "exec")
    toolbar_row = describe("ui.history_toolbar", contract=True)[0]
    assert "chart.save" in toolbar_row["choices"]["export"] and "Enable at least one" in toolbar_row["conditions"]["validation"]
    stats_row = describe("ui.history_stats", contract=True)[0]
    assert "empty table" in stats_row["conditions"]["controller"] and "HistoryStats" in stats_row["returns"]
    wave_toolbar_row = describe("ui.waveform_toolbar", contract=True)[0]
    assert "32..4096" in wave_toolbar_row["choices"]["zoom"] and "Enable at least one" in wave_toolbar_row["conditions"]["validation"]

    series_row = describe("Series", contract=True, guide=True)[0]
    assert series_row["identity"] == "runtime.series.Series"
    assert "corig.series.Series" in series_row["returns"] and "state()" in series_row["state_access"]
    assert {"selection", "view", "append", "export"} <= set(series_row["actions"])
    assert series_row["guide_kind"] == "recipe"
    compile(series_row["guide"], "<series-guide>", "exec")
    series_selection = describe("Series.selection", contract=True)[0]
    assert series_selection["identity"] == "runtime.series.selection"
    assert "Selection" in series_selection["returns"]
    selection = describe("Selection", contract=True, guide=True)[0]
    assert selection["guide_kind"] == "recipe" and "history.selection(" in selection["guide"]
    assert "Selection" in selection["returns"]
    assert {"keys", "bounds"} <= set(selection["state"]) and "history" in selection["state_access"]
    assert "start <= end" in selection["conditions"]["zoom"] and "single timestamp" in selection["conditions"]["zoom"]
    assert "state()" in selection["state_access"]
    compile(selection["guide"], "<selection-guide>", "exec")
    chart = describe("HistoryChart", contract=True, guide=True)[0]
    assert chart["guide_kind"] == "recipe" and "chart.bind(" in chart["guide"] and "chart.follow(" in chart["guide"]
    assert "HistoryChart" in chart["returns"] and "state()" in chart["state_access"]
    assert "Waveform.zoom" in chart["conditions"]["zoom vs Waveform.zoom"]
    compile(chart["guide"], "<history-chart-guide>", "exec")
    history = describe("History", contract=True, guide=True)[0]
    assert "History" in history["returns"] and "History.append" in history["conditions"]["differences"]
    assert "Series.append" in history["conditions"]["differences"] and "App.history" in history["conditions"]["differences"]
    assert history["guide_kind"] == "recipe" and "history.load(" in history["guide"]
    compile(history["guide"], "<history-guide>", "exec")
    waveform = describe("resource.waveform", contract=True)[0]
    assert waveform["choices"]["window"] == "32..4096 samples"
    assert "32..4096" in waveform["conditions"]["zoom"] and "not a time-bound zoom" in waveform["conditions"]["zoom"]
    assert "channel_meta()" in waveform["state_access"] and "configure(names, colors, visible)" in waveform["state_access"]["mutation"]
    plot = describe("ui.plot", contract=True, guide=True)[0]
    assert "HistoryChart" in plot["returns"] and "Waveform controller" in plot["conditions"]
    assert "start == end" in plot["conditions"]["HistoryChart controller"]
    assert "Zoom(start, end)" not in plot["conditions"]["HistoryChart controller"]
    assert {"configure", "channels", "zoom", "follow", "bind", "pause", "resume"} <= set(plot["actions"])
    assert plot["guide_kind"] == "recipe" and "history.selection(" in plot["guide"] and "chart.zoom(" in plot["guide"]
    compile(plot["guide"], "<plot-guide>", "exec")

    log = describe("ui.log", contract=True)[0]
    assert {"tools", "search", "query", "paused"} <= set(log["choices"])
    assert "Control, callable or bool" in log["choices"]["paused"]
    assert "automatically hides duplicate" in log["choices"]["query"] or "auto-hides" in log["choices"]["query"]
    table = describe("ui.table", contract=True)[0]
    assert {"tools", "search", "query"} <= set(table["choices"])
    assert "Group/matrix" in table["conditions"] and "ValueError" in table["conditions"]["Group/matrix"]
    ptable = describe("ui.parameter_table", contract=True)[0]
    assert {"tools", "search", "filter", "search_text"} <= set(ptable["choices"])
    assert "grid.search" in ptable["conditions"]["external search"] and "visible_keys" in ptable["conditions"]["external search"]
    assert "model" in ptable["conditions"] and "ValueError" in ptable["conditions"]["model"]
    assert "matching" in ptable["conditions"]["state"] and "search_extra" in ptable["conditions"]["state"]
    parameters = describe("ui.parameters", contract=True)[0]
    assert "filters" in parameters["choices"] and "False hides" in parameters["choices"]["filters"]
    receive = describe("ui.receive", contract=True)[0]
    assert {"toolbar", "status", "log_tools"} <= set(receive["choices"])
    assert "receive_controls" in receive["conditions"]["external toolbar"] and "bare log View" in receive["returns"]
    transmit = describe("ui.transmit", contract=True)[0]
    assert "transmit_controls" in transmit["conditions"]["controls"]
    terminal = describe("ui.terminal", contract=True)[0]
    assert {"toolbar", "center", "bottom"} <= set(terminal["choices"])
    assert "False=omit" in terminal["choices"]["toolbar"] and "False=omit" in terminal["choices"]["bottom"]
    assert "False=omit" not in terminal["choices"]["center"]
    assert "requires a center region" in terminal["choices"]["center"]
    assert "center defaults to ui.receive(model) only when None" in terminal["conditions"]["regions"]
    assert "raises ValueError, never omitted" in terminal["conditions"]["regions"]
    assert "cannot be False or an empty sequence" in terminal["behavior"]
    terminal_limits = describe("ui.terminal")[0]["limitations"]
    assert "center accepts an explicit region or None for default ui.receive" in terminal_limits
    assert "requires a center region" in terminal_limits
    for name in ("receive_controls", "transmit_controls", "receive_status"):
        row = describe("ui." + name, contract=True, guide=True)[0]
        assert row["guide_kind"] == "recipe" and row["signature"] and compile(row["guide"], "<" + name + ">", "exec")
    grid = describe("ParameterGrid", contract=True)[0]
    assert {"search", "set_filter", "clear_filter", "visible_keys"} <= set(grid["actions"])
    assert "visible_keys" in grid["state_access"]["search/filter"]
    assert "search_extra" in grid["state_access"]["state()"]
    search_row = describe("ParameterGrid.search", contract=True)[0]
    assert "None" in search_row["returns"] and "query" in search_row["conditions"]
    job = describe("Job", contract=True)[0]
    assert {"id", "phase", "worker_alive", "error_type", "pending", "key"} <= set(job["state"])
    assert "busy: key" in job["behavior"] and "timed_out" in job["behavior"] and "on_done" in job["behavior"]
    assert "cancelling" in job["state_access"]["phase"]

    failures = []
    for name in runtime_api():
        guide = describe(name, guide=True)[0].get("guide") or ""
        try:
            compile(guide, "<" + name + ">", "exec")
        except SyntaxError as error:
            failures.append((name, str(error)))
    assert not failures, failures[:5]


def test_actual_ui_behavior():
    class Sensor:
        def state(self):
            return {"messages": ["alpha", "beta"], "rows": [{"x": 1}]}
    sensor = Sensor()
    view = ui.log(sensor, "messages", query="beta", paused=True, search=False)
    assert view.options["search"] is False and view.options["query"]() == "beta"
    assert view.options["paused"]() == "True"
    query_calls = []
    def changing_query():
        query_calls.append(len(query_calls) + 1)
        return "beta" if len(query_calls) == 1 else "alpha"
    queried = ui.log(sensor, "messages", query=changing_query)
    assert queried.options["query"]() == "beta" and len(query_calls) == 1
    assert queried.options["query"]() == "alpha" and len(query_calls) == 2
    empty_calls = []
    def empty_query():
        empty_calls.append(1)
        return None
    empty = ui.log(sensor, "messages", query=empty_query)
    assert empty.options["query"]() == "" and len(empty_calls) == 1
    pause_calls = []
    def paused_value():
        pause_calls.append(1)
        return True
    paused_view = ui.log(sensor, "messages", paused=paused_value)
    assert paused_view.options["paused"]() == "True" and len(pause_calls) == 1
    events = ui.events(sensor, "messages", tools=False, search=False, query=lambda: "beta")
    assert events.options["tools"] is False and events.options["search"] is False and events.options["query"]() == "beta"
    from corig.signals import Group
    try:
        ui.table(Group(["a", "b"]), tools=False)
    except ValueError as error:
        assert "Group tables" in str(error) and "tools/search/query" in str(error)
    else:
        raise AssertionError("Group table accepted external search options")
    values = {"a": "alpha", "b": "beta"}
    grid = ui.ParameterGrid(
        [ui.text("Alpha", name="a"), ui.text("Beta", name="b")],
        lambda keys: {key: values[key] for key in keys},
        lambda changes: {key: values[key] for key in changes},
        search_text=lambda row: "gamma" if row["key"] == "b" else "")
    assert grid.visible_keys() == ["a", "b"]
    grid.search("alp")
    assert grid.visible_keys() == ["a"] and grid.state()["query"] == "alp"
    grid.set_filter(lambda row: row["key"] == "b")
    assert grid.visible_keys() == [] and grid.state()["matching"] == 0
    grid.clear_filter()
    assert grid.visible_keys() == ["a", "b"] and grid.state()["filtered"] is False
    grid.search("gamma")
    assert grid.visible_keys() == ["b"] and grid.state()["rows"][0]["search_extra"] == "gamma"
    history = Series({"x": "V"})
    history.append(0, x=1)
    history.append(1, x=2)
    chart = history.view(name="chart").device
    switches = ui.history_channels(chart)
    assert switches.kind == "toolbar" and [item.name for item in switches.children] == ["history_channel_x"]
    toolbar = ui.history_toolbar(chart, pause=True, fit=True, follow=True, export="csv", fft=True, channels=True)
    assert [item.name for item in toolbar.children] == [
        "history_pause", "history_fit", "history_follow", "history_csv", "history_fft", "history_channel_x"]
    stats_view = ui.history_stats(chart)
    stats_state = stats_view.device.state()
    assert stats_state["rows"] and stats_state["rows"][0]["count"] == 2 and stats_state["rows"][0]["unit"] == "V"
    wave = Waveform(SampleStream(2), names=["A", "B"])
    wave_toolbar = ui.waveform_toolbar(wave, pause=True, clear=True, zoom=True, channels=True)
    assert [item.name for item in wave_toolbar.children] == [
        "wave_pause", "wave_clear", "wave_window", "wave_channel_A", "wave_channel_B"]
    assert [item.name for item in ui.waveform_channels(wave).children] == ["wave_channel_A", "wave_channel_B"]
    band = ui.instrument(workspace=ui.value("W", name="w", value=1),
                         toolbar=ui.button("Go", name="go"), status=ui.value("S", name="s", value="ok"))
    assert band.kind == "desk" and len(band.children) == 3
    host = ui.settings()
    assert host.kind == "host" and host.options.get("slot") == "settings"
    grid_layout = ui.grid(ui.value("A", name="a", value=1), columns=2, min_column_width=160)
    assert grid_layout.options["grid_column_min"] == 160
    for bad_grid in ({"columns": 0}, {"columns": True}, {"min_column_width": 0}, {"min_column_width": True}):
        try:
            ui.grid(ui.value("A", name="a", value=1), **bad_grid)
        except ValueError:
            pass
        else:
            raise AssertionError("grid accepted invalid option: " + repr(bad_grid))
    seen_scopes = []
    def scoped_action(value=0, scope=""):
        seen_scopes.append(("scoped", value, scope))
    def plain_action(value=0):
        seen_scopes.append(("plain", value))
    panel = Panel("<p>probe</p>", lambda: {"x": 1}, {"scoped": scoped_action, "plain": plain_action})
    panel.invoke("scoped", json.dumps({"value": 2, "$scope": "left"}))
    assert seen_scopes[-1] == ("scoped", 2, "left")
    panel.invoke("scoped", json.dumps({"value": 3}), scope="right")
    assert seen_scopes[-1] == ("scoped", 3, "right")
    panel.invoke("plain", json.dumps({"value": 4, "$scope": "left"}))
    assert seen_scopes[-1] == ("plain", 4)
    for payload, kwargs, text in (
            (json.dumps({"value": 5, "$scope": "left"}), {"scope": "right"}, "Conflicting panel scopes"),
            (json.dumps({"value": 5, "$scope": 5}), {}, "Expected panel scope string"),
            (json.dumps({"value": 5}), {"scope": 5}, "Expected panel scope string"),
            (json.dumps({"value": 5, "scope": "mine"}), {"scope": "host"}, "conflicts with explicit scope")):
        try:
            panel.invoke("scoped", payload, **kwargs)
        except ValueError as error:
            assert text in str(error), (text, str(error))
        else:
            raise AssertionError("panel accepted invalid scope routing: " + text)
    panel.close()
    assert panel.actions == {}
    port = Serial(simulation=Loopback())
    model = Terminal(port)
    try:
        received = ui.receive_controls(model, prefix="x_")
        sent = ui.transmit_controls(model, prefix="x_")
        assert list(received) == ["format", "encoding", "save", "clear"]
        assert list(sent) == ["message", "period", "format", "encoding", "ending", "send", "stop"]
        assert [item.name for item in received.values()] == ["x_format", "x_encoding", "x_save", "x_clear"]
        assert [item.name for item in sent.values()] == ["x_message", "x_period", "x_tx_format", "x_tx_encoding",
                                                        "x_tx_ending", "x_send", "x_stop"]
        for bad_center in (False, [], ()):
            try:
                ui.terminal(port, model=model, center=bad_center)
            except ValueError as error:
                assert "requires a center region" in str(error) and "center=None" in str(error)
            else:
                raise AssertionError("ui.terminal accepted an omitted center: " + repr(bad_center))
        default = ui.terminal(port, model=model)
        assert default.kind == "workspace" and len(default.children) == 3
        minimal = ui.terminal(port, model=model, toolbar=False, bottom=False)
        assert minimal.kind == "workspace" and len(minimal.children) == 1
    finally:
        model.close()
    try:
        ui.badge("Ready", name="state")
    except ValueError as error:
        assert "Unsupported style: name" in str(error)
    else:
        raise AssertionError("badge unexpectedly accepted name")
    with tempfile.TemporaryDirectory() as folder:
        entry = Path(folder) / "main.py"
        entry.write_text("from corig import App, ui\napp=App(\"x\")\n"
                         "app.show(ui.badge(\"Ready\", name=\"state\"))\napp.run()\n", "utf8")
        result = project_ops.check(entry, False)
        assert not result["ok"] and result["issues"]
        problem = result["issues"][0]["problem"]
        assert "ui.badge" in problem and "ui.value" in problem and "data-corig-id" in problem
        entry.write_text("from corig import App, ui\napp=App(\"x\")\n"
                         "app.show(ui.value(\"Ready\", name=\"state\", value=\"ready\"))\napp.run()\n", "utf8")
        assert project_ops.check(entry, False)["ok"]


def test_public_recipes_execute():
    names = ("ui.scope", "ui.plot", "runtime.Selection", "runtime.HistoryChart", "ui.badge",
             "resource.waveform", "runtime.series.Series", "ui.custom", "ui.receive_controls",
             "ui.transmit_controls", "ui.receive_status", "ui.receive", "ui.transmit", "ui.terminal",
             "runtime.History", "ui.log", "ui.file", "ui.settings", "ui.grid",
             "ui.history_channels", "ui.history_toolbar", "ui.history_stats",
             "ui.waveform_channels", "ui.waveform_toolbar")
    for name in names:
        row = describe(name, guide=True)[0]
        assert row["guide_kind"] == "recipe", name
        code = row["guide"].replace("\napp.run()\n", "\n")
        assert "app.run()" not in code, name
        with tempfile.TemporaryDirectory() as folder:
            env = {key: value for key, value in os.environ.items() if not key.startswith("CORIG_")}
            env.update(PYTHONPATH=str(SDK), CORIG_DATA=str(Path(folder) / "data"),
                       USERPROFILE=str(Path(folder) / "user"), LOCALAPPDATA=str(Path(folder) / "local"),
                       CORIG_SCOPE="beta10-cli")
            process = subprocess.run([sys.executable, "-B", "-c", code], cwd=folder, env=env,
                                     capture_output=True, timeout=30)
            assert process.returncode == 0, (name, process.stderr.decode("utf8", "replace")[-1200:])


def unit_tests():
    test_fields_alias_wire()
    test_cli_help_and_migrate()
    test_contracts()
    test_actual_ui_behavior()
    test_public_recipes_execute()
    print("beta10_cli unit passed")


def kit_checks(workspace):
    """Exercise the candidate executable through its native fast path and canonical CLI."""
    out = workspace()
    env = {key: value for key, value in os.environ.items() if not key.startswith("CORIG_")}
    env.update(CORIG_DATA=str(out / "data"), USERPROFILE=str(out / "user"),
               LOCALAPPDATA=str(out / "local"))
    for name in ("user", "local"):
        (out / name).mkdir(exist_ok=True)
    exe = KIT / "corig.exe"

    def run(*args, check=True):
        process = subprocess.run([str(exe), *map(str, args)], cwd=out, env=env,
                                 capture_output=True, timeout=120)
        if check:
            assert process.returncode == 0, (args, process.returncode,
                process.stderr.decode("utf8", "replace")[-1500:], process.stdout[:400])
        return process

    def cli(*args):
        return json.loads(run(*args).stdout)

    scope = cli("describe", "ui.scope", "--contract", "--guide")[0]
    assert scope["choices"]["legend"] == ["auto", "right", "hidden", "floating"]
    assert "wave.configure(" in scope["guide"] and "wave.zoom(32)" in scope["guide"]
    series_row = cli("describe", "Series", "--guide")[0]
    assert series_row["guide_kind"] == "recipe" and "history.selection(" in series_row["guide"]
    selection_row = cli("describe", "Selection", "--guide")[0]
    assert selection_row["guide_kind"] == "recipe" and "region.zoom(" in selection_row["guide"]
    chart_row = cli("describe", "HistoryChart", "--guide")[0]
    assert chart_row["guide_kind"] == "recipe" and "chart.bind(" in chart_row["guide"]
    unknown = cli("describe", "ui.alarms")[0]
    assert unknown["error"] == "unknown" and "ui.events" in unknown["hint"]
    found = cli("find", "alarms")
    assert "events" in found["ui"] and "alarms" in found["runtime"]
    help_text = " ".join(run("migrate", "--help").stdout.decode("utf8").split())
    assert "apply requires --output" in help_text and "Required for apply" in help_text
    inspect_help = " ".join(run("inspect", "--help").stdout.decode("utf8").split())
    assert "--full | --fields" in inspect_help and "resources.name.field" in inspect_help

    project = out / "badge_check"
    project.mkdir()
    entry = project / "main.py"
    entry.write_text("from corig import App, ui\napp=App(\"Badge check\")\n"
                     "app.show(ui.badge(\"Ready\", name=\"state\"))\napp.run()\n", "utf8")
    checked = run("check", entry, check=False)
    assert checked.returncode != 0, checked.stdout[:300]
    issue = json.loads(checked.stdout)["issues"][0]["problem"]
    assert "ui.badge" in issue and "ui.value" in issue and "data-corig-id" in issue

    fields_project = out / "fields_app"
    fields_project.mkdir()
    fields_entry = fields_project / "main.py"
    fields_entry.write_text("""from corig import App, ui
from corig.series import Series

app = App("Fields check", theme_switch=False)
history = Series({"V": "V", "I": "A"})
history.append(0.0, V=1.5, I=0.2)
history.append(0.1, V=2.0, I=0.3)
app.add("history", history)
app.show(ui.value("Ready", name="status", value="ready"))
app.run()
""", "utf8")
    info = cli("run", fields_entry, "--hidden")
    app = info["app"]
    try:
        picked = cli("inspect", "--app", app, "--fields", "resources.history.clock,history.units.V")
        assert picked["fields"] == {"resources.history.clock": "device", "history.units.V": "V"}
        assert "resources" not in picked and picked["observation"]["detail"] == "fields"
        bad = run("inspect", "--app", app, "--fields", "resources.history.none", check=False)
        assert bad.returncode != 0
        stderr = bad.stderr.decode("utf8", "replace")
        try:
            failure = json.loads(stderr)
            message = failure.get("error", stderr)
        except ValueError:
            message = stderr
        assert "Unknown state field: resources.history.none" in message, message
        page = cli("read", "--app", app, "resources.history.channels.V", "--since", "0", "--limit", "2")
        assert page["target"] == "resources.history.channels.V"
        assert page["values"] == [[0.0, 1.5], [0.1, 2.0]] and page["total"] == 2
        assert page["unit"] == "V" and page["next"] == 2
    finally:
        run("stop", "--app", app)

    recipe = cli("describe", "runtime.Selection", "--guide")[0]["guide"]
    recipe_project = out / "selection_recipe"
    recipe_project.mkdir()
    recipe_entry = recipe_project / "main.py"
    recipe_entry.write_text(recipe, "utf8")
    verified = run("verify", recipe_entry, "--size", "960x540", "--output", out / "selection-evidence")
    result = json.loads(verified.stdout)
    assert result.get("ok") is True and result["reports"][0]["ok"] is True, result
    assert result["reports"][0]["verdict"] != "failed", result["reports"][0]
    print("beta10_cli candidate kit passed")


if __name__ == "__main__":
    unit_tests()
    if KIT is not None:
        from evidence import workspace
        kit_checks(workspace)
    print("Beta 10 CLI and contract checks passed")
