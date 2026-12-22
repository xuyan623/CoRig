"""Round 5 observation output bounds, selectors, range reads and receipts."""
import functools
import hashlib
import json
import os
from pathlib import Path
import random
import subprocess
import sys
import time
import tracemalloc
from types import SimpleNamespace

ROOT = Path(__file__).resolve().parents[1]
mode = sys.argv[1] if len(sys.argv) > 1 else ""
KIT = None if mode in ("--unit", "--bench") else Path(mode).resolve(strict=True)
if mode == "--bench" and len(sys.argv) > 2:
    KIT = Path(sys.argv[2]).resolve(strict=True)
KIT_DIR = (KIT.parent if KIT.is_file() else KIT) if KIT is not None else ROOT
SDK = KIT_DIR / "sdk" if (KIT_DIR / "sdk").is_dir() else ROOT / "sdk"
sys.path.insert(0, str(SDK))

from corig.alarms import Alarms
from corig.components import Panel
from corig.monitoring import Matrix, action as row_action
from corig.series import Series
from corig.signals import Group
from corig.streams import SampleStream, Stream
from corig.traffic import Loopback, Terminal, TerminalBuffer
from runtime_ops import observe, state as state_ops


class FakeApp:
    def __init__(self, devices):
        self.devices = devices
        self._services = {}
        self._epoch = 0


def make_series(n=1000, channels=6, seed=17):
    rnd = random.Random(seed)
    series = Series({f"ch{i}": "V" for i in range(1, channels + 1)}, capacity=max(2, n))
    for k in range(n):
        series.append(k / 100.0, **{f"ch{i}": rnd.random() for i in range(1, channels + 1)})
    return series


def test_projection():
    omitted = []
    assert state_ops.project(list(range(32)), "x", omitted) == list(range(32)) and not omitted
    projected = state_ops.project(list(range(33)), "x", omitted)
    assert omitted[-1] == {"path": "x", "kind": "list", "length": 33}, omitted
    assert projected["$omitted"]["kind"] == "list" and projected["$omitted"]["length"] == 33
    assert projected["$omitted"]["first"] == [0] and projected["$omitted"]["last"] == [32]
    omitted.clear()
    assert state_ops.project("a" * 160, "s", omitted) == "a" * 160 and not omitted
    projected = state_ops.project("a" * 161, "s", omitted)
    assert omitted[-1] == {"path": "s", "kind": "str", "length": 161}
    assert projected["$omitted"]["kind"] == "str" and projected["$omitted"]["length"] == 161
    assert "preview" in projected["$omitted"]
    omitted.clear()
    small = {str(i): i for i in range(64)}
    assert state_ops.project(small, "d", omitted) == small and not omitted
    projected = state_ops.project({str(i): i for i in range(65)}, "d", omitted)
    assert omitted[-1] == {"path": "d", "kind": "dict", "length": 65} and "$omitted" in projected
    omitted.clear()
    raw = bytes(range(64))
    assert state_ops.project(raw, "b", omitted) == {"hex": raw.hex()} and not omitted
    raw = bytes(range(65))
    projected = state_ops.project(raw, "b", omitted)
    assert omitted[-1] == {"path": "b", "kind": "bytes", "length": 65}
    assert projected["$omitted"]["kind"] == "bytes" and projected["$omitted"]["preview_hex"] == bytes(range(16)).hex()
    json.dumps(projected)
    # Error-bearing fields survive even when the surrounding mapping is oversized.
    omitted.clear()
    value = {"error": "E" * 5000, "action_error": "A" * 5000,
             "display_errors": {"page": "D" * 3000}}
    value.update({f"k{i}": i for i in range(70)})
    projected = state_ops.project(value, "resources.x", omitted)
    assert projected["error"] == value["error"] and projected["action_error"] == value["action_error"]
    assert projected["display_errors"] == value["display_errors"]
    assert projected["$omitted"]["length"] == len(value) and omitted[-1]["kind"] == "dict"
    # A small error string is never replaced even when its key is nested.
    omitted.clear()
    assert state_ops.project({"error": "x" * 300}, "r", omitted) == {"error": "x" * 300} and not omitted


def test_snapshot_and_fields():
    series = make_series(1000)
    panel = Panel("<div></div>", lambda: {"rows": [[i, i] for i in range(100)], "ok": True}, {})
    bigmap = {f"k{i}": i for i in range(70)}
    bigmap["error"] = "E" * 300
    devices = {
        "history": series,
        "panel": panel,
        "bigmap": SimpleNamespace(state=lambda: bigmap),
        "small": SimpleNamespace(state=lambda: {"value": 7, "flags": [True, False]}),
    }
    app = FakeApp(devices)
    class Service:
        def state(self):
            return {"text": "s" * 300, "count": 2}
    app._services = {"service": Service()}
    errors = {"history": "action failed: " + "E" * 300, "panel": "boom"}
    full = state_ops.snapshot(app, errors)
    assert len(full["history"]["channels"]["ch1"]) == 1000
    assert full["history"]["action_error"] == errors["history"]
    omitted = []
    summary = state_ops.snapshot(app, errors, detail="summary", omitted=omitted)
    assert summary["history"]["channels"]["ch1"]["$omitted"]["length"] == 1000
    assert summary["history"]["action_error"] == errors["history"]
    assert summary["panel"]["data"]["rows"]["$omitted"]["length"] == 100
    assert summary["panel"]["action_error"] == "boom"
    assert summary["bigmap"]["error"] == "E" * 300 and "$omitted" in summary["bigmap"]
    assert summary["small"] == {"value": 7, "flags": [True, False], "action_error": ""}
    assert summary["service"]["text"]["$omitted"]["length"] == 300
    encoded = json.dumps(summary, ensure_ascii=True)
    assert len(encoded) < 6000, len(encoded)
    paths = {item["path"] for item in omitted}
    assert "resources.history.channels.ch1" in paths and "resources.panel.data.rows" in paths
    assert "resources.history.channels.ch6" in paths and "resources.service.text" in paths
    report = state_ops.observation("summary", omitted, "0123456789abcdef")
    assert report["detail"] == "summary" and report["truncated"] is True
    assert "corig read history.channels.ch1 --since 0 --limit 1000 --app 0123456789abcdef" == report["read"]
    assert report["omitted"][0]["read"].startswith("corig read history.channels.ch1")
    fields = state_ops.snapshot(app, errors, detail="fields", fields=[
        "history.clock", "history.units.ch1", "history.channels.ch1.0", "small.value", "bigmap.error"])
    assert fields["history.clock"] == "device" and fields["history.units.ch1"] == "V"
    assert fields["history.channels.ch1.0"][0] == 0.0
    assert fields["small.value"] == 7 and fields["bigmap.error"] == "E" * 300
    for bad in (["history.none"], ["missing.x"], ["history.channels.ch1.1000"]):
        try:
            state_ops.snapshot(app, errors, detail="fields", fields=bad)
        except ValueError as exc:
            assert "Unknown state field" in str(exc) and bad[0] in str(exc), exc
        else:
            raise AssertionError(f"missing field did not fail: {bad}")
    for call in (lambda: state_ops.snapshot(app, errors, detail="bogus"),
                 lambda: state_ops.snapshot(app, errors, detail="summary", fields=["history.clock"]),
                 lambda: state_ops.snapshot(app, errors, detail="fields", fields=[])):
        try:
            call()
        except ValueError:
            pass
        else:
            raise AssertionError("invalid snapshot arguments accepted")


def test_observe_modes():
    series = make_series(1000)
    device = SimpleNamespace(state=lambda: {"value": 1, "items": list(range(100))})
    app = FakeApp({"history": series, "dev": device})
    app.title = "R5"
    app.heading = "R5"
    app.notifications = []
    app.actions = {}
    app.mode = "live"
    app.elapsed_ms = 0
    app.describe = lambda: {}
    app.value = lambda: ""
    errors = {}
    def exchange(message, expected):
        return "state 123 1 0 1 1"
    def describe(op="inspect", **extra):
        cmd = dict(op=op, **extra)
        return observe.describe_window(cmd, None, op, cmd.get("full", False), 0,
            app=app, app_id="0123456789abcdef", station=None, windows={}, embedded={},
            displays={}, metrics={}, page_errors={}, locale_state={"locale": "en-US"},
            current={"mode": "dark", "theme": "dark", "accent": "#fff"}, exchange=exchange,
            snapshot=functools.partial(state_ops.snapshot, app, errors),
            frame=lambda *a: None, capture=lambda *a: None, dispatch=lambda cmd: {"revision": 1},
            revision=lambda: 0)
    summary = describe()
    assert summary["observation"]["detail"] == "summary" and summary["observation"]["truncated"]
    assert summary["resources"]["history"]["channels"]["ch1"]["$omitted"]["length"] == 1000
    assert "interfaces" in summary and "actions" in summary and "display_errors" in summary
    assert len(json.dumps(summary, ensure_ascii=True)) < 10000
    full = describe(full=True)
    assert "observation" not in full
    assert len(full["resources"]["history"]["channels"]["ch1"]) == 1000
    picked = describe(fields="history.clock,history.units.ch1,dev.value")
    assert picked["fields"] == {"history.clock": "device", "history.units.ch1": "V", "dev.value": 1}
    assert "resources" not in picked and picked["observation"]["detail"] == "fields"
    try:
        describe(fields="history.none")
    except ValueError as exc:
        assert "Unknown state field: history.none" in str(exc)
    else:
        raise AssertionError("inspect fields accepted a missing path")


def test_reads():
    series = make_series(1000)
    legacy = SimpleNamespace(state=lambda: {"rows": [{"a": 1}, {"a": 2}, {"a": 3}],
                                           "rx_hex": "010203", "rx_bytes": 3, "rx": "?"})
    class Reader:
        def state(self):
            return {"raw": [0, 1, 2, 3, 4, 5, 6, 7, 8, 9]}
        def read_state(self, path, since, limit):
            if path != "raw":
                return None
            return {"values": [[i, i * 2] for i in range(since, min(since + limit, 10))],
                    "total": 10, "unit": "V"}
    app = FakeApp({"history": series, "legacy": legacy, "reader": Reader()})
    assert state_ops.read_target(app, {}, None, "history.clock", False) == {"history.clock": "device"}
    status = state_ops.read_target(app, {}, None, "history.channels.ch1", False, "0123456789abcdef")
    assert status["history.channels.ch1"]["$omitted"]["length"] == 1000
    assert status["observation"]["detail"] == "summary" and status["observation"]["truncated"]
    full = state_ops.read_target(app, {}, None, "history.channels.ch1", True)
    assert len(full["history.channels.ch1"]) == 1000 and "observation" not in full
    page = state_ops.read_resource(app, {}, None, "history.channels.ch1", 10, 3)
    assert page["target"] == "history.channels.ch1" and page["since"] == 10 and page["next"] == 13
    assert page["total"] == 1000 and len(page["values"]) == 3
    text = state_ops.read_resource(app, {}, None, "history.clock", 1, 2)
    assert text["text"] == "ev" and text["total"] == 6 and text["next"] == 3
    assert state_ops.read_resource(app, {}, None, "legacy.rows", 1, 1) == {
        "rows": [{"a": 2}], "next": 2, "total": 3}
    rx = state_ops.read_resource(app, {}, None, "legacy.rx", 1, 1)
    assert rx == {"data": b"\x02", "next": 2, "gap": False, "first": 0}
    raw = state_ops.read_resource(app, {}, None, "reader.raw", 3, 2)
    assert raw == {"target": "reader.raw", "values": [[3, 6], [4, 8]], "since": 3,
                   "next": 5, "total": 10, "unit": "V"}
    try:
        state_ops.read_resource(app, {}, None, "reader.missing", 0, 1)
    except ValueError as exc:
        assert "Unknown state field" in str(exc)
    else:
        raise AssertionError("read accepted a missing state field")
    for since, limit in ((0, 0), (0, 10001), (-1, 1)):
        try:
            state_ops.read_resource(app, {}, None, "history.clock", since, limit)
        except ValueError:
            pass
        else:
            raise AssertionError("invalid read bounds accepted")


def test_hooks():
    # Loopback reports only scalar state; open/write remain Serial callbacks.
    received = []
    loop = Loopback(respond=lambda payload: b"OK", delay_ms=10)
    assert json.loads(json.dumps(loop.state())) == {"elapsed": 0, "pending": 0, "delay": 10, "is_open": False}
    loop.open(received.append)
    assert loop.write(b"x") == 1 and loop.state()["pending"] == 1 and loop.state()["is_open"]
    loop.advance(10)
    assert loop.state()["pending"] == 0 and received == [b"OK"] and loop.state()["elapsed"] == 10
    loop.close()
    assert not loop.state()["is_open"] and received[-1] is None
    # Stream public state matches the contract without exposing private internals.
    stream = Stream()
    assert stream.state() == {"subscribers": 0}
    stop = stream.subscribe(lambda value: None)
    assert stream.state() == {"subscribers": 1}
    stop()
    assert SampleStream(3).state() == {"channels": 3, "subscribers": 0}
    # TerminalBuffer/Terminal summarize large text/hex without building them.
    buffer = TerminalBuffer(capacity=65536)
    buffer.feed(b"A" * 65536, "rx")
    buffer.feed(b"B" * 65536, "tx")
    full_buffer = buffer.state()
    summary_buffer = buffer.state_summary()
    assert len(json.dumps(full_buffer)) > 600000
    assert len(json.dumps(summary_buffer)) < 4096
    assert summary_buffer["rx"]["text"]["$omitted"]["length"] == 65536
    assert summary_buffer["rx"]["hex"]["$omitted"]["length"] == 65536 * 3 - 1
    assert summary_buffer["received"] == 65536 and summary_buffer["sent"] == 65536
    small_buffer = TerminalBuffer()
    small_buffer.feed(b"OK", "rx")
    assert small_buffer.state_summary()["text"] == "OK"
    class Port:
        def __init__(self):
            self.rx = Stream()
    terminal = Terminal(Port(), capacity=65536)
    terminal.feed(b"A" * 65536)
    terminal._record_sent(b"B" * 65536)
    full_terminal = terminal.state()
    summary_terminal = terminal.state_summary()
    assert len(json.dumps(full_terminal)) > 600000
    assert len(json.dumps(summary_terminal)) < 4096
    assert summary_terminal["lines"]["$omitted"]["length"] == 1
    assert summary_terminal["rx"]["hex"]["$omitted"]["length"] == 65536 * 3 - 1
    # Hex mode: the list marker stays a top-level dot-readable omission and
    # its observation hint must resolve through read_resource.
    hex_terminal = Terminal(Port(), capacity=65536)
    hex_terminal.rx.configure(mode="hex")
    hex_terminal.feed(b"ABC" * 1000)
    hex_summary = hex_terminal.state_summary()
    hex_full = hex_terminal.state()
    assert hex_summary["lines"] == {"$omitted": {"kind": "list", "length": 1}}
    hex_app = FakeApp({"term": hex_terminal})
    omitted = []
    state_ops.snapshot(hex_app, {}, detail="summary", omitted=omitted)
    hex_report = state_ops.observation("summary", omitted, "0123456789abcdef")
    hex_entry = next(item for item in hex_report["omitted"] if item["path"] == "resources.term.lines")
    assert hex_entry["read"] == "corig read term.lines --since 0 --limit 1000 --app 0123456789abcdef"
    hex_target = hex_entry["read"].split()[2]
    hex_page = state_ops.read_resource(hex_app, {}, None, hex_target, 0, 1000)
    assert hex_page["values"] == hex_full["lines"] and hex_page["total"] == 1
    # Alarms: small history equals full state; large history is bounded.
    small_alarms = Alarms(5)
    for i in range(5):
        small_alarms.update(f"k{i}", True, "message " + str(i))
    assert small_alarms.state_summary() == small_alarms.state()
    alarms = Alarms(200)
    for i in range(200):
        alarms.update(f"k{i}", True, "threshold exceeded on channel " + str(i))
    full_alarms = alarms.state()
    summary_alarms = alarms.state_summary()
    assert len(json.dumps(full_alarms)) > 40000 and len(json.dumps(summary_alarms)) < 4096
    assert summary_alarms["rows"]["$omitted"]["length"] == 200
    assert summary_alarms["messages"]["$omitted"]["length"] == 200
    # Group/Matrix: no per-row materialization or per-row action reasons at scale.
    group = Group([f"item{i}" for i in range(10000)])
    group.signal("temperature", unit="C")
    group.signal("pressure", unit="kPa")
    group.update(timestamp=1.0, temperature=[20.0 + i * 0.001 for i in range(10000)],
                 pressure=[100.0 + i * 0.01 for i in range(10000)])
    matrix = Matrix(group, [row_action("Reset", handler=lambda item: "ok")], False, False)
    full_matrix = matrix.state()
    summary_matrix = matrix.state_summary()
    assert len(json.dumps(full_matrix)) > 100000 and len(json.dumps(summary_matrix)) < 4096
    assert summary_matrix["rows"]["$omitted"]["length"] == 10000
    assert summary_matrix["operations"][0]["reasons"]["$omitted"]["length"] == 10000
    small_group = Group(["a", "b"])
    small_group.signal("v")
    small_group.update(timestamp=1.0, v=[1.0, 2.0])
    assert small_group.state_summary() == small_group.state()
    # Waveform state is already bounded metadata.
    from corig.resources.waveform import Waveform
    from corig.streams import Samples
    source = SampleStream(6)
    wave = Waveform(source, window=4096, names=[f"CH{i}" for i in range(6)])
    rows = tuple(tuple(i * 0.01 + j for j in range(6)) for i in range(4096))
    for i in range(0, 4096, 64):
        source.publish(Samples(i + 1, 0, rows[i:i + 64]))
    assert len(json.dumps(wave.state())) < 800
    # Custom Panel falls back to the generic bounded projection.
    panel = Panel("<div></div>", lambda: {"rows": [[i, i * 1.5] for i in range(10000)]}, {})
    app = FakeApp({"panel": panel})
    omitted = []
    summary = state_ops.snapshot(app, {}, detail="summary", omitted=omitted)
    assert summary["panel"]["data"]["rows"]["$omitted"]["length"] == 10000
    assert len(json.dumps(summary, ensure_ascii=True)) < 2000 and omitted


def test_wire_error_values():
    import wire
    small = {"target": "x", "visible": True, "value": "1"}
    shown, omitted = wire.bound_error_value(small, "found")
    assert shown == small and omitted == []
    row = {"id": "chart", "visible": True, "value": "V" * 5000,
           "choices": [[f"k{i}", f"caption-{i}"] for i in range(5000)],
           "computed_style": {"color": "rgb(1, 2, 3)"}}
    shown, omitted = wire.bound_error_value(row, "found")
    assert len(json.dumps(shown, ensure_ascii=True)) < 4000
    assert any(path["path"] == "found.value" for path in omitted)
    assert any(path["path"] == "found.choices" for path in omitted)
    expected, expected_omitted = wire.bound_error_value({"op": "assert", "value": "x" * 5000}, "expected")
    assert expected["value"]["$omitted"]["length"] == 5000 and expected_omitted


def test_file_receipts():
    import tempfile
    from commands import instance
    with tempfile.TemporaryDirectory() as tmp:
        target = Path(tmp) / "out.json"
        options = SimpleNamespace(op="inspect", app="0123456789abcdef")
        receipt = instance.json_receipt(options, {"text": "中文", "n": 1}, target)
        body = target.read_bytes()
        assert receipt["ok"] and receipt["operation"] == "inspect" and receipt["app"] == options.app
        assert receipt["path"] == str(target.resolve()) and receipt["bytes"] == len(body)
        assert receipt["sha256"] == hashlib.sha256(body).hexdigest()
        assert json.loads(body.decode("utf8")) == {"text": "中文", "n": 1}
        try:
            instance.json_receipt(options, {"x": 2}, target)
        except FileExistsError:
            pass
        else:
            raise AssertionError("existing output was overwritten")
        assert json.loads(target.read_text("utf8")) == {"text": "中文", "n": 1}


def test_action_runner_results():
    from runtime_ops.actions import ActionRunner
    class Presentation:
        def __init__(self):
            self.repaints = 0
        def repaint(self):
            self.repaints += 1
    class App:
        def __init__(self):
            self.notifications = []
            self.heading = "Probe"
            self.devices = {"probe": object()}
            self._epoch = 0
        def invoke(self, name, params):
            if name == "probe.fail":
                raise ValueError("probe failed")
            if name == "probe.none":
                return None
            return {"count": 7, "echo": params.get("text", "")}
        def notify(self, message, *, level="info"):
            self.notifications.insert(0, {"message": message, "level": level})
        def error(self, message):
            self.notify(message, level="error")
    app = App()
    presentation = Presentation()
    runner = ActionRunner(app, station=None, embedded={}, preview=False, errors={}, presentation=presentation)
    assert runner.perform("probe.ping", {"text": "x"}) == {"count": 7, "echo": "x"}
    assert app.notifications == [] and presentation.repaints == 1
    assert runner.perform("probe.none", {}) is None
    assert runner.batch([("probe.ping", {}), ("probe.none", {})]) == {
        "ok": True, "results": [{"count": 7, "echo": ""}, None]}
    try:
        runner.perform("probe.fail", {})
    except ValueError as exc:
        assert "probe failed" in str(exc)
    else:
        raise AssertionError("failing action did not raise")
    assert runner.errors["probe"] == "probe failed"
    assert app.notifications and app.notifications[0]["owner"] == "probe"


def unit_tests():
    test_projection()
    test_snapshot_and_fields()
    test_observe_modes()
    test_reads()
    test_hooks()
    test_wire_error_values()
    test_file_receipts()
    test_action_runner_results()
    print("r5output unit passed")


def benchmark():
    results = []
    for n in (1000, 1000000):
        series = make_series(n, channels=6, seed=23)
        t = time.perf_counter(); raw_state = series.state(); raw_state_ms = (time.perf_counter() - t) * 1000
        t = time.perf_counter(); raw_json = json.dumps(raw_state, ensure_ascii=True); raw_dump_ms = (time.perf_counter() - t) * 1000
        tracemalloc.start(); json.dumps(series.state(), ensure_ascii=True); _, raw_peak = tracemalloc.get_traced_memory(); tracemalloc.stop()
        app = FakeApp({"history": series})
        omitted = []
        t = time.perf_counter(); summary = state_ops.snapshot(app, {}, detail="summary", omitted=omitted); summary_ms = (time.perf_counter() - t) * 1000
        t = time.perf_counter(); summary_json = json.dumps(summary, ensure_ascii=True); summary_dump_ms = (time.perf_counter() - t) * 1000
        tracemalloc.start(); summary_2 = state_ops.snapshot(app, {}, detail="summary"); json.dumps({"resources": summary_2}, ensure_ascii=True); _, summary_peak = tracemalloc.get_traced_memory(); tracemalloc.stop()
        descriptor = summary["history"]["channels"]["ch1"]["$omitted"]
        results.append({
            "n_per_channel": n, "channels": 6, "raw_state_ms": round(raw_state_ms, 3),
            "raw_json_bytes": len(raw_json), "raw_dump_ms": round(raw_dump_ms, 3),
            "raw_dump_peak_mb": round(raw_peak / 1048576, 3),
            "raw_returned_points": sum(len(v) for v in raw_state["channels"].values()),
            "summary_ms": round(summary_ms, 3), "summary_dump_ms": round(summary_dump_ms, 3),
            "summary_json_bytes": len(json.dumps({"resources": summary}, ensure_ascii=True)),
            "summary_omitted_bytes": len(summary_json),
            "summary_peak_mb": round(summary_peak / 1048576, 3),
            "summary_channel_length": descriptor["length"],
            "summary_channel_first": descriptor.get("first"), "summary_channel_last": descriptor.get("last"),
        })
    print(json.dumps(results, ensure_ascii=False, indent=2))


if mode == "--bench":
    benchmark()
elif mode == "--unit" or mode == "":
    unit_tests()
else:
    # Candidate-package end-to-end checks are run by the lead after building.
    unit_tests()
    from evidence import workspace
    KIT_EXE = KIT if KIT.is_file() else KIT / "corig.exe"
    out = workspace()
    env = {key: value for key, value in os.environ.items() if not key.startswith("CORIG_")}
    env.update(CORIG_DATA=str(out / "data"), CORIG_SCOPE=out.name,
               USERPROFILE=str(out / "user"), LOCALAPPDATA=str(out / "profile"))
    (out / "user").mkdir(exist_ok=True)
    (out / "profile").mkdir(exist_ok=True)

    def run_cli(*args, check=True):
        process = subprocess.run([str(KIT_EXE), *map(str, args)], cwd=out, env=env,
                                 capture_output=True, timeout=180)
        if check:
            assert process.returncode == 0, (args, process.returncode,
                process.stderr.decode("utf8", "replace")[-1200:], process.stdout[:400])
        return process

    def cli(*args):
        return json.loads(run_cli(*args).stdout)

    entry = out / "r5_scope.py"
    entry.write_text('''import os
from corig import App, action, ui
from corig.series import Series
N = int(os.environ.get("R5_POINTS", "1000"))
series = Series({f"ch{i}": "V" for i in range(1, 7)}, capacity=max(2, N))
for k in range(N):
    series.append(k / 100.0, **{f"ch{i}": ((k + i) % 97) * 0.01 for i in range(1, 7)})
class Probe:
    def state(self):
        return {"count": len(series.rows["ch1"])}
    @action
    def ping(self):
        return {"count": len(series.rows["ch1"])}
app = App("R5 Output", theme_switch=False)
app.add("history", series)
app.add("probe", Probe())
app.show(ui.value("Samples", name="samples", value=lambda: len(series.rows["ch1"])))
app.run()
''', encoding="utf8")
    measurements = {}
    try:
        for n in (1000, 1000000):
            env["R5_POINTS"] = str(n)
            info = cli("run", entry, "--hidden")
            app = info["app"]
            try:
                timings = []
                default = None
                default_bytes = None
                for _ in range(3):
                    started = time.perf_counter()
                    process = run_cli("inspect", "--app", app)
                    timings.append((time.perf_counter() - started) * 1000)
                    default = json.loads(process.stdout)
                    default_bytes = len(process.stdout)
                assert default["observation"]["detail"] == "summary"
                assert default["observation"]["truncated"] is True
                assert default["resources"]["history"]["channels"]["ch1"]["$omitted"]["length"] == n
                assert default_bytes <= 24576, default_bytes
                full_process = run_cli("inspect", "--app", app, "--full")
                full = json.loads(full_process.stdout)
                assert "observation" not in full
                assert len(full["resources"]["history"]["channels"]["ch1"]) > 0
                fields = cli("inspect", "--app", app, "--fields", "history.clock,history.units.ch1,probe.count")
                assert fields["fields"] == {"history.clock": "device", "history.units.ch1": "V", "probe.count": n}
                assert "resources" not in fields and fields["observation"]["detail"] == "fields"
                bad = run_cli("inspect", "--app", app, "--fields", "history.none", check=False)
                assert bad.returncode != 0 and b"history.none" in bad.stderr
                bad_json = json.loads(bad.stderr.decode("utf8", "replace"))
                assert bad_json.get("error") and bad_json.get("code")
                target = out / f"full-{n}.json"
                receipt = cli("inspect", "--app", app, "--full", "--output", target)
                body = target.read_bytes()
                assert receipt["ok"] and receipt["path"] == str(target.resolve())
                assert receipt["bytes"] == len(body) and receipt["sha256"] == hashlib.sha256(body).hexdigest()
                assert json.loads(body) == full
                frozen = hashlib.sha256(body).hexdigest()
                again = run_cli("inspect", "--app", app, "--full", "--output", target, check=False)
                assert again.returncode != 0 and b"Output file already exists" in again.stderr
                assert hashlib.sha256(target.read_bytes()).hexdigest() == frozen
                scalar = cli("status", "--app", app, "samples.value")
                assert scalar["samples.value"] == n
                status = cli("status", "--app", app, "history.channels.ch1")
                assert status["history.channels.ch1"]["$omitted"]["length"] == n and status["observation"]["truncated"]
                status_full = cli("status", "--app", app, "--full", "history.channels.ch1")
                assert len(status_full["history.channels.ch1"]) > 0 and "observation" not in status_full
                status_file = out / f"status-{n}.json"
                status_receipt = cli("status", "--app", app, "history.channels.ch1", "--output", status_file)
                assert status_receipt["ok"] and status_receipt["bytes"] == status_file.stat().st_size
                assert json.loads(status_file.read_text("utf8")) == status
                page = cli("read", "--app", app, "history.channels.ch1", "--since", n - 3, "--limit", 3)
                assert page["total"] == n and page["since"] == n - 3 and len(page["values"]) == 3
                assert page["target"] == "history.channels.ch1" and page["unit"] == "V"
                assert page["values"][-1][0] == (n - 1) / 100.0
                read_file = out / f"read-{n}.cbor"
                rr = cli("read", "--app", app, "history.channels.ch1", "--since", 0, "--limit", 3, "--output", read_file)
                assert rr["ok"] and rr["path"] == str(read_file.resolve()) and rr["next"] == 3
                assert rr["bytes"] == read_file.stat().st_size and rr["sha256"] == hashlib.sha256(read_file.read_bytes()).hexdigest()
                call_plain = cli("call", "--app", app, "probe.ping")
                assert call_plain == {"ok": True, "result": {"count": n}}
                call_file = out / f"call-{n}.json"
                call_receipt = cli("call", "--app", app, "probe.ping", "--output", call_file)
                assert call_receipt["ok"] and json.loads(call_file.read_text("utf8")) == call_plain
                batch_file = out / f"batch-{n}.json"
                batch_receipt = cli("batch", "--app", app, "probe.ping", "--output", batch_file)
                assert batch_receipt["ok"] and json.loads(batch_file.read_text("utf8")) == {"ok": True, "results": [{"count": n}]}
                measurements[str(n)] = {"default_inspect_bytes": default_bytes,
                    "median_inspect_ms": round(sorted(timings)[1], 2), "full_inspect_bytes": len(full_process.stdout),
                    "fields_bytes": len(json.dumps(fields)), "status_bytes": len(json.dumps(status)),
                    "read_last": page["values"][-1], "call": call_plain}
            finally:
                run_cli("stop", "--app", app)
        assert measurements["1000000"]["default_inspect_bytes"] <= measurements["1000"]["default_inspect_bytes"] * 1.15 + 256
        (out / "r5output.json").write_text(json.dumps(measurements, ensure_ascii=False, indent=2), "utf8")
        print(json.dumps(measurements, ensure_ascii=False))
        print("r5output end-to-end passed")
    finally:
        pass
