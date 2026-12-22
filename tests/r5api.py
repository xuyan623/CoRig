"""Round 5 public API checks: composite file rows, plot diagnostics, terminal copy, log/custom options and contract guides."""
import json
import os
from pathlib import Path
import sys
from types import SimpleNamespace
from unittest.mock import patch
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
from corig.resources.waveform import Waveform
from corig.series import Series
from corig.signals import Group, Signal, Series as SignalSeries
from corig.streams import SampleStream, Stream
from corig.traffic import Loopback, Terminal
from contracts.discovery import describe_names, runtime_api


def expect_value_error(call, *words):
    try:
        call()
    except ValueError as error:
        text = str(error)
        for word in words:
            assert word.lower() in text.lower(), (word, text)
        return text
    except Exception as error:
        raise AssertionError(f"Expected ValueError, got {type(error).__name__}: {error}") from error
    raise AssertionError("Expected ValueError")


def describe(*names, **flags):
    defaults = {key: False for key in (
        "contract", "guide", "state", "actions", "interaction", "behavior", "composition",
        "units", "lifecycle", "events", "examples", "limitations", "layout", "presentation",
        "verification", "imports", "provides", "requires", "aliases", "category", "style",
        "offline", "signature", "brief")}
    defaults.update(names=list(names), project=None)
    defaults.update(flags)
    return describe_names(SimpleNamespace(**defaults))


def file_handle():
    row = ui.file("File A", name="file_a", value=str(out / "a.csv"))
    assert isinstance(row, ui.Layout) and row.kind == "row"
    assert isinstance(row.path, ui.text) and row.path.name == "file_a"
    assert isinstance(row.browse, ui.button) and row.browse.name == "file_a_browse"
    assert [child.name for child in row.children] == ["file_a", "file_a_browse"]
    assert row.name == "file_a" and row.value == str(out / "a.csv")
    seen = []
    record = seen.append
    assert row.on_change(record) is record
    row.set_value("b.csv")
    assert row.value == "b.csv" and seen == ["b.csv"]
    row.set_state("c.csv")
    assert row.value == "c.csv" and seen == ["b.csv"]
    row.value = "d.csv"
    assert row.value == "d.csv" and seen == ["b.csv"]
    ui.sync_state((row, "e.csv"))
    assert row.value == "e.csv" and seen == ["b.csv"]
    state = row.state()
    assert state["value"] == "e.csv" and state["type"] == "text" and state["label"] == "File A"
    def reject(value):
        raise RuntimeError("rejected path")
    row.on_change(reject)
    try:
        row.set_value("bad.csv")
    except RuntimeError as error:
        assert str(error) == "rejected path"
    else:
        raise AssertionError("Rejected value must raise")
    assert row.value == "e.csv"
    unset = ui.file("Acquire", name="acquire")
    assert unset.value == "" and unset.state()["value"] == ""
    gated = ui.file("Locked", name="locked", enabled=False, visible=False, readonly=True, disabled_reason="locked")
    for child in (gated.path, gated.browse):
        assert child.flags() == {"enabled": False, "visible": False, "readonly": True, "reason": "locked"}
    gated.enabled = True
    gated.visible = True
    gated.readonly = False
    gated.disabled_reason = ""
    for child in (gated.path, gated.browse):
        assert child.flags() == {"enabled": True, "visible": True, "readonly": False, "reason": ""}
    row.close()
    unset.close()
    gated.close()


def file_app_flow():
    a, b, c = (out / "source_a.csv", out / "source_b.csv", out / "source_c.csv")
    a.write_text("v\n1\n", "utf8")
    b.write_text("v\n2\n", "utf8")
    c.write_text("v\n3\n", "utf8")
    source = ui.file("Input", name="source", value=str(a))
    reload = ui.button("Reload", name="reload")
    target = ui.file("Export", name="export_path", save=True, value=str(out / "default.csv"))
    state = {"loaded": None, "changes": 0}
    def changed(value):
        state["changes"] += 1
    source.on_change(changed)
    def load():
        state["loaded"] = Path(source.value).read_text("utf8")
    reload.on_click(load)
    form = ui.Form(ui.column(source, reload, target))
    assert {"source", "source_browse", "reload", "export_path", "export_path_browse"} <= set(form.devices)
    source.value = str(b)
    reload.click()
    assert state["loaded"] == "v\n2\n"
    source.set_value(str(a))
    assert state["changes"] == 1
    reload.click()
    assert state["loaded"] == "v\n1\n"
    with patch("corig.choose_file", return_value=str(c)):
        browsed = ui.file("Browse", name="browse_path", value=str(a))
        browse_changes = []
        browsed.on_change(browse_changes.append)
        browsed.browse.click()
    assert browsed.value == str(c) and browse_changes == [str(c)]
    browsed.close()
    snapshot = {name: device.state() for name, device in form.devices.items()}
    cells = form.fields(snapshot)
    assert len(cells) == 3 * len(form.records["dashboard"])
    chosen = out / "chosen.csv"
    target.set_state(str(chosen))
    Path(target.value).write_text("exported", "utf8")
    assert chosen.read_text("utf8") == "exported"
    assert not (out / "default.csv").exists()
    source.close()
    target.close()
    reload.close()


def plot_diagnostics():
    history = Series({"v": "V"})
    history.append(0, v=1)
    history.append(1, v=2)
    other = Series({"v": "V"})
    other.append(0, v=3)
    view = ui.plot(history, selection=history.selection(), name="trend")
    assert isinstance(view, ui.View) and view.kind == "custom" and view.name == "trend"
    assert isinstance(ui.plot(history, window=512, name="same_window"), ui.View)
    band = ui.plot(history, toolbar=ui.button("Save", name="save"), status=ui.metrics(ui.value("N", value=1)))
    assert isinstance(band, ui.Layout) and band.kind == "desk"
    signal = Signal("Temperature", unit="°C")
    voltage = Signal("Voltage", unit="V")
    current = Signal("Current", unit="A")
    current2 = Signal("Current 2", unit="A")
    assert isinstance(ui.plot(signal, name="one_signal"), ui.View)
    assert isinstance(ui.plot(current, current2, name="same_unit"), ui.View)
    lanes = ui.plot(signal, voltage, name="lanes")
    assert isinstance(lanes, ui.Layout) and lanes.kind == "lanes" and len(lanes.children) == 2
    group = Group(["A", "B"])
    group.signal("temp", unit="°C")
    group.signal("volt", unit="V")
    tabs = ui.plot(group, groups=[("Temperature", "temp"), ("Voltage", "volt")], name="tabs")
    assert isinstance(tabs, ui.Layout) and tabs.kind == "tabs" and len(tabs.children) == 2
    assert isinstance(ui.plot(group.fields["temp"], group.fields["volt"], name="group_signals"), ui.Layout)
    expect_value_error(lambda: ui.plot(history, other), "one Series history", "separately named plots")
    expect_value_error(lambda: ui.plot(history, signal), "one Series history")
    expect_value_error(lambda: ui.plot(1), "Signal fields")
    expect_value_error(lambda: ui.plot(), "requires one Series history")
    expect_value_error(lambda: ui.plot(group), "groups=")
    expect_value_error(lambda: ui.plot(group, groups=[("Temperature", "missing")]), "Unknown group field", "available")
    expect_value_error(lambda: ui.plot(group, groups=[]), "nonempty")
    expect_value_error(lambda: ui.plot(group, groups=[("Temperature",)]), "(label, field")
    expect_value_error(lambda: ui.plot(signal, groups=[("x", "temp")]), "exactly one corig.signals.Group")
    expect_value_error(lambda: ui.plot(SignalSeries([signal], "°C")), "corig.signals.Series streams")
    expect_value_error(lambda: ui.plot(history, unit="mV"), "remove unit")
    expect_value_error(lambda: ui.plot(history, window=1024), "remove window")
    expect_value_error(lambda: ui.plot(history, sample_rate_hz=10), "remove sample_rate_hz")
    group.close()
    for item in (signal, voltage, current, current2):
        item.close()


def terminal_and_log_options():
    assert ui.TERMINAL_FORMATS == {"text": "@tr:text", "hex": "HEX"}
    port = Serial(simulation=Loopback())
    model = Terminal(port)
    form = ui.Form(ui.column(ui.receive(model), ui.transmit(model)))
    controls = form.devices
    rx = controls["format"].state()
    tx = controls["tx_format"].state()
    assert rx["label"] == "@tr:receive_format" and tuple(rx["choices"]) == ("text", "hex")
    assert tuple(rx["captions"]) == ("@tr:text", "HEX")
    assert tx["label"] == "@tr:send_format" and tuple(tx["choices"]) == ("text", "hex")
    assert tuple(tx["captions"]) == ("@tr:text", "HEX")
    message = controls["message"].state()
    assert message["label"] == "@tr:payload" and message["placeholder"] == "@tr:enter"
    custom = ui.Form(ui.column(ui.transmit(model, placeholder="custom")))
    assert custom.devices["message"].state()["placeholder"] == "custom"
    controls["format"].set_value("hex")
    controls["tx_format"].set_value("hex")
    assert model.rx.mode == "hex" and model.tx.mode == "hex"
    model.close()
    port.close()
    class Source:
        def state(self):
            return {"messages": ["ready"]}
    source = Source()
    default = ui.log(source, "messages", name="log_default")
    quiet = ui.log(Source(), "messages", name="log_quiet", tools=False)
    assert "tools" not in default.options and quiet.options["tools"] is False
    form = ui.Form(ui.column(default, quiet))
    cells = form.fields({name: device.state() for name, device in form.devices.items()})
    specs = [dict(parse_qsl(cells[i])) for i in range(0, len(cells), 3)]
    by_name = {spec["name"]: spec for spec in specs if "name" in spec}
    assert "tools" not in by_name["log_default"] and by_name["log_quiet"]["tools"] == "False"
    expect_value_error(lambda: ui.log(source, "messages", tools="yes"), "tools must be true or false")


def custom_mode_semantics():
    default = ui.custom(html="<p>panel</p>", name="panel")
    assert default.kind == "custom" and default.options["mode"] == "fill"
    legacy = ui.custom(html="<p>panel</p>", name="legacy", mode="embedded")
    assert legacy.kind == "custom" and legacy.options["mode"] == "embedded"
    sized = ui.custom(html="<p>panel</p>", name="card", height=60, padding=8, overflow="hidden", density="compact", font_size=14)
    assert sized.options["mode"] == "fill" and sized.options["height"] == 60
    assert sized.options["padding"] == 8 and sized.options["overflow"] == "hidden"
    assert sized.options["density"] == "compact" and sized.options["font_size"] == 14
    percent = ui.custom(html="<p>panel</p>", name="percent", height="50%")
    assert percent.options["height"] == "50%" and percent.options["mode"] == "fill"
    expect_value_error(lambda: ui.custom(html="<p>x</p>", mode="stretch"), "mode")


def contracts():
    full = {key: True for key in (
        "contract", "guide", "state", "actions", "interaction", "behavior", "composition", "units",
        "lifecycle", "events", "examples", "limitations", "layout", "presentation", "verification",
        "imports", "provides", "requires", "aliases", "category", "style", "offline")}
    rows = {row["name"]: row for row in describe("ui.file", "ui.plot", "ui.log", "ui.custom", "runtime.Loopback", "runtime.Stream", "runtime.History", **full)}
    file = rows["file"]
    assert file["identity"] == "ui.file" and file["provides"] == "file"
    assert {"value", "enabled", "visible", "readonly"} <= set(file["state"])
    assert {"on_change", "set_value"} <= set(file["actions"]) and set(file["events"]) == {"on_change", "set_value"}
    assert "value" in file["guide"] and "set_value" in file["guide"] and "on_change" in file["guide"]
    assert compile(file["guide"], "<file-guide>", "exec")
    assert "row handle" in file["layout"] and "name_browse" in file["behavior"]
    plot = rows["plot"]
    assert "Multiple histories" in plot["behavior"] and "rejected" in plot["behavior"]
    assert "One Series history" in plot["limitations"] and "toolbar/status" in plot["limitations"]
    log = rows["log"]
    assert "tools=False" in log["behavior"] and "tools=False" in log["limitations"]
    custom = rows["custom"]
    assert "mode='fill'" in custom["behavior"] and "explicit height/width" in custom["behavior"]
    assert "height is omitted" in custom["layout"]
    loopback = rows["Loopback"]
    assert set(loopback["state"]) == {"elapsed", "pending", "delay", "is_open"}
    assert {"open", "inject", "write", "advance", "close"} <= set(loopback["actions"])
    assert "Serial transport callbacks" in loopback["behavior"] and "state() reports" in loopback["behavior"]
    assert "inspect state()" in loopback["verification"]
    assert loopback["guide_kind"] == "fragment" and "Loopback()" in loopback["guide"]
    assert compile(loopback["guide"], "<loopback-guide>", "exec")
    actual = Loopback(delay_ms=5)
    assert actual.state() == {"elapsed": 0, "pending": 0, "delay": 5, "is_open": False}
    received = []
    peer = Loopback(lambda data: data.upper(), delay_ms=10)
    peer.open(received.append)
    assert peer.write(b"a") == 1 and peer.state()["pending"] == 1
    peer.advance(9)
    assert peer.state()["pending"] == 1 and received == []
    peer.advance(1)
    assert peer.state() == {"elapsed": 10, "pending": 0, "delay": 10, "is_open": True} and received == [b"A"]
    peer.close()
    assert peer.state()["is_open"] is False and peer.pending == []
    stream = rows["Stream"]
    assert stream["state"] == ["subscribers"] and "subscriber count" in stream["behavior"]
    assert Stream().state() == {"subscribers": 0} and SampleStream(2).state() == {"channels": 2, "subscribers": 0}
    history = rows["History"]
    assert "append" in history["actions"] and "History.append" not in history["guide"]
    assert "history.append(" in history["guide"] and "history.load(" in history["guide"]
    assert "unlink" not in history["guide"] and "Series.export" not in history["guide"]
    assert "replace=True" in history["guide"]
    assert compile(history["guide"], "<history-guide>", "exec")
    append_guide = describe("History.append", guide=True)[0]
    assert "from corig.replay import History" in append_guide["guide"] and "history.append(" in append_guide["guide"]
    assert compile(append_guide["guide"], "<append-guide>", "exec")
    assert "replace=True" in describe("series.export", guide=True, limitations=True)[0]["limitations"]
    exercise = describe("App.exercise", contract=True)[0]
    exercise_text = exercise["limitations"] + " " + exercise["behavior"]
    for term in ("remember", "delta", "same", "changed", "1e-9", "bool", "business assertions", "scoped to the exercise"):
        assert term in exercise_text, (term, exercise_text)
    waveform = describe("resource.waveform", contract=True, guide=True)[0]
    assert {"configure", "channel_meta"} <= set(waveform["actions"])
    assert "channels" not in waveform["actions"]
    assert {"keys", "names", "colors", "visible", "channel_revisions"} <= set(waveform["state"])
    assert {"configure", "channel_meta"} <= set(waveform["events"])
    assert {"Waveform.configure", "Waveform.channel_meta"} <= set(waveform["interaction"]["methods"])
    assert "wave.configure(" in waveform["guide"] and "wave.channel_meta()" in waveform["guide"]
    assert "channel_revisions" in waveform["guide"] and "wave.channels(" not in waveform["guide"]
    assert "cleared" in waveform["guide"] and "cleared" in waveform["behavior"]
    assert "cached" in waveform["behavior"] and "cached" in waveform["methods"]["channel_meta"]["description"]
    assert compile(waveform["guide"], "<waveform-guide>", "exec")
    assert "channels is an integer" in waveform["behavior"]
    assert "durable" not in waveform["limitations"] and "in-memory" in waveform["limitations"]
    names = list(runtime_api())
    guide_rows = describe(*names, guide=True)
    failures = []
    for row in guide_rows:
        try:
            compile(row.get("guide", ""), f"<{row.get("name")}>", "exec")
        except SyntaxError as error:
            failures.append((row.get("name"), str(error), row.get("guide", "")[:120]))
    assert not failures, failures[:10]
    assert len(guide_rows) == len(names) and len(names) >= 240


def waveform_meta():
    wave = Waveform(SampleStream(2))
    summary = wave.configure(names={"CH 1": "Voltage"}, colors={"CH 1": "#24b79e"}, visible=["CH 1"])
    assert summary["names"] == {"CH 1": "Voltage", "CH 2": "CH 2"} and summary["visible"] == ["CH 1"]
    state = wave.state()
    assert state["keys"] == ["CH 1", "CH 2"] and state["visible"] == ["CH 1"]
    assert state["colors"] == {"CH 1": "#24b79e"} and state["channel_revisions"] == {"names": 1, "colors": 1, "visible": 1}
    first_meta = json.loads(wave.channel_meta())
    assert first_meta["revisions"] == state["channel_revisions"] and first_meta["cleared"] == []
    wave.configure(colors={"CH 1": None})
    cleared_meta = json.loads(wave.channel_meta())
    assert cleared_meta["colors"] == {} and cleared_meta["cleared"] == ["CH 1"]
    assert cleared_meta["revisions"]["colors"] == 2 and wave.channel_meta() == wave.channel_meta()
    assert wave.state()["colors"] == {} and "cleared" not in wave.state()
    form = ui.Form(ui.column(wave.view(name="wave")))
    snapshot = {"wave": wave.state()}
    cells = form.fields(snapshot)
    index = next(i for i in range(0, len(cells), 3) if dict(parse_qsl(cells[i])).get("kind") == "waveform")
    data = dict(parse_qsl(cells[index + 1]))
    assert "meta" in data, data
    meta = json.loads(data["meta"])
    assert {"keys", "names", "colors", "cleared", "visible", "revisions"} <= set(meta)
    assert meta["colors"] == {} and meta["cleared"] == ["CH 1"]
    wave.close()


checks = [file_handle, file_app_flow, plot_diagnostics, terminal_and_log_options, custom_mode_semantics, contracts, waveform_meta]
for check in checks:
    check()
    print("ok", check.__name__)
print(f"Round 5 API checks passed ({len(checks)} sections)")
