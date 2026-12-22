"""Round 5 Series/Waveform dynamic channels, observation, paging and performance."""
import csv
import json
import math
import os
import random
import subprocess
import sys
import tempfile
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
target = Path(sys.argv[1]).resolve(strict=True) if len(sys.argv) > 1 else None
if target is not None and target.is_file():
    target = target.parent
kit = target if target is not None and (target / "corig.exe").is_file() else None
sdk = (target / "sdk" if target is not None and (target / "sdk").is_dir()
       else ROOT / "sdk")
sys.path.insert(0, str(sdk))

from corig.resources.waveform import Waveform
from corig.series import HistoryChart, Series
from corig.streams import SampleStream, Samples


def expect_raises(error_type, call, text=""):
    try:
        call()
    except error_type as error:
        if text:
            assert text in str(error), (text, str(error))
        return
    raise AssertionError(f"Expected {error_type.__name__} containing {text!r}")


def brute_stats(history, key, *, segment=None, start=None, end=None):
    rows = (history.rows if segment is None else history.segments[segment])[key]
    values = [value for _, value in rows.window(start, end) if value is not None]
    if not values:
        return dict(count=0)
    return dict(count=len(values), minimum=min(values), maximum=max(values),
                mean=sum(values) / len(values))


def same_stats(got, expected, label=""):
    assert got["count"] == expected["count"], (label, got, expected)
    if not expected["count"]:
        return
    assert got["minimum"] == expected["minimum"] and got["maximum"] == expected["maximum"], (label, got, expected)
    assert math.isclose(got["mean"], expected["mean"], rel_tol=1e-10, abs_tol=1e-10), (label, got, expected)


def unit_retention_and_performance():
    names = [f"ch{i}" for i in range(1, 7)]
    history = Series({name: "V" for name in names}, capacity=180000)
    started = time.perf_counter()
    for index in range(180000):
        stamp = index / 100.0
        values = {name: 2.5 + math.sin(index * 0.01 + offset) for offset, name in enumerate(names)}
        if index % 1000 == 0:
            values["ch6"] = None
        history.append(stamp, **values)
    append_ms = (time.perf_counter() - started) * 1000
    for name in names:
        assert len(history.rows[name]) == 180000
    assert history.rows["ch1"][0][0] == 0.0 and history.rows["ch1"][-1][0] == 1799.99
    assert len(history.samples("ch1", start=0.0, end=1799.99)) == 180000
    _ = history.state(1400, window=(0.0, 1799.99), selection=(None, None))  # exercise existing envelope cache
    cold_started = time.perf_counter()
    many = history.selection(names, start=0.0, end=1799.99)
    stats = many.stats()
    cold_ms = (time.perf_counter() - cold_started) * 1000
    assert cold_ms < 100.0, f"30-minute six-channel stats took {cold_ms:.2f} ms"
    for name in ("ch1", "ch6"):
        got = stats[name]
        rows = history.rows[name]
        values = [value for _, value in rows.window(0.0, 1799.99) if value is not None]
        expected = dict(count=len(values), minimum=min(values), maximum=max(values), mean=sum(values) / len(values))
        same_stats(got, expected, "30min " + name)
    assert stats["ch1"]["count"] == 180000 and stats["ch6"]["count"] == 179820
    warm_started = time.perf_counter()
    for _ in range(20):
        for name in names:
            history.stats(name, start=0.0, end=1799.99)
    warm_ms = (time.perf_counter() - warm_started) * 1000 / 20
    assert warm_ms < 5.0, f"cached stats took {warm_ms:.2f} ms"
    # Real retention boundary: 180000 retained rows slide from 0..1799.99 through 31 minutes.
    for index in range(180000, 192000):
        history.append(index / 100.0, **{name: float(index % 17) for name in names})
    for name in names:
        assert len(history.rows[name]) == 180000
        assert history.samples(name)[0][0] == 120.0 and history.samples(name)[-1][0] == 1919.99
    assert len(history.samples("ch1", start=120.0, end=1919.99)) == 180000
    summary = history.state_summary()
    assert set(summary) == {"clock", "units", "segments", "selected", "baseline", "channels", "reference"}
    assert set(summary["channels"]) == set(names) and summary["reference"] == {}
    for name in names:
        descriptor = summary["channels"][name]["$omitted"]
        rows = history.rows[name]
        assert descriptor["kind"] == "list" and descriptor["length"] == 180000
        assert descriptor["first"] == [[rows[0][0], rows[0][1]]] and descriptor["last"] == [[rows[-1][0], rows[-1][1]]]
    started = time.perf_counter()
    for _ in range(20):
        history.state_summary()
    summary_ms = (time.perf_counter() - started) * 1000 / 20
    assert summary_ms < 5.0 and len(json.dumps(summary)) < 4096, (summary_ms, len(json.dumps(summary)))
    return dict(append_ms=round(append_ms, 1), cold_stats_ms=round(cold_ms, 2),
                cached_stats_ms=round(warm_ms, 3), summary_ms=round(summary_ms, 3))


def unit_stats_edges():
    rng = random.Random(7)
    history = Series({"a": "V", "b": "V", "c": "V"}, capacity=130)
    for index in range(600):
        history.append(index * 0.1, a=None if index % 7 == 0 else rng.uniform(-100, 100),
                       b=rng.random() * 1e-6 if index % 11 else None, c=float(index % 13))
        if index in (0, 15, 63, 64, 65, 129, 130, 200, 599):
            for key in history.units:
                for start, end in ((None, None), (0.0, 5.5), (3.21, 17.77), (10.0, 10.01), (77.0, 100.0)):
                    same_stats(history.stats(key, start=start, end=end),
                               brute_stats(history, key, start=start, end=end), f"live {index} {key}")
    history.segment("snap")
    for key in history.units:
        same_stats(history.stats(key, segment="snap", start=0.0, end=60.0),
                   brute_stats(history, key, segment="snap", start=0.0, end=60.0), "snap")
    history.rotate("rot")
    assert len(history.rows["a"]) == 0
    same_stats(history.stats("a", segment="rot", start=40.0, end=60.0),
               brute_stats(history, "a", segment="rot", start=40.0, end=60.0), "rot")
    for index in range(50):
        history.append(100.0 + index * 0.1, a=float(index), b=None if index % 3 == 0 else float(index * index), c=float(index))
    for start, end in ((None, None), (100.0, 102.0), (103.77, 104.99), (104.0, 104.0)):
        same_stats(history.stats("b", start=start, end=end),
                   brute_stats(history, "b", start=start, end=end), "rot-live")
    history.clear()
    assert history.stats("a") == {"count": 0}
    for index in range(300):
        history.append(index * 0.01, a=float(index % 5), b=float(index), c=None)
    history.trim(1.0)
    for key in history.units:
        same_stats(history.stats(key, start=0.5, end=2.5),
                   brute_stats(history, key, start=0.5, end=2.5), "trimmed")
    # Conversion scales the exact aggregate; gaps are still skipped.
    got = history.stats("b", start=2.0, end=2.5, unit="mV")
    raw = brute_stats(history, "b", start=2.0, end=2.5)
    assert got["count"] == raw["count"] and math.isclose(got["minimum"], raw["minimum"] * 1000.0)


def unit_paging_and_summary():
    history = Series({"a": "V", "b": "A"}, capacity=64)
    for index in range(40):
        history.append(index / 10.0, a=None if index % 7 == 0 else float(index), b=index * 0.5)
    history.segment("base")
    for index in range(40, 50):
        history.append(index / 10.0, a=float(index), b=index * 0.5)
    history.segment("later")
    history.select("later", reference="base", start=3.5, end=4.5)
    summary = history.state_summary()
    assert summary["clock"] == "device" and summary["units"] == {"a": "V", "b": "A"}
    assert summary["segments"] == ["base", "later"] and summary["selected"] == "later" and summary["baseline"] == "base"
    assert summary["channels"]["a"]["$omitted"] == {
        "kind": "list", "length": 11, "first": [[3.5, None]], "last": [[4.5, 45.0]]}
    assert summary["channels"]["b"]["$omitted"]["length"] == 11
    assert summary["reference"]["a"]["$omitted"] == {
        "kind": "list", "length": 5, "first": [[3.5, None]], "last": [[3.9, 39.0]]}
    assert summary["reference"]["b"]["$omitted"]["length"] == 5
    page = history.read_state("channels.a", 0, 4)
    assert page == {"values": [[3.5, None], [3.6, 36.0], [3.7, 37.0], [3.8, 38.0]], "total": 11, "unit": "V"}
    tail = history.read_state("channels.a", 9, 100)
    assert tail == {"values": [[4.4, 44.0], [4.5, 45.0]], "total": 11, "unit": "V"}
    assert history.read_state("channels.a", 11, 10) == {"values": [], "total": 11, "unit": "V"}
    ref = history.read_state("reference.b", 0, 10)
    assert ref == {"values": [[3.5, 17.5], [3.6, 18.0], [3.7, 18.5], [3.8, 19.0], [3.9, 19.5]], "total": 5, "unit": "A"}
    assert history.read_state("foo", 0, 10) is None and history.read_state("channels", 0, 10) is None
    expect_raises(ValueError, lambda: history.read_state("channels.missing", 0, 1), "Unknown channel")
    expect_raises(ValueError, lambda: history.read_state("channels.", 0, 1), "Unknown channel")
    # No reference segment: known key reports an empty layer; cleared range exposes full live rows.
    history.select("later", None, None, None)
    assert history.read_state("reference.b", 0, 5) == {"values": [], "total": 0, "unit": "A"}
    live = history.state_summary()
    assert live["reference"] == {} and live["channels"]["a"]["$omitted"]["length"] == 50
    full = history.read_state("channels.b", 0, 50)
    rows = history.samples("b", segment="later")
    assert full["total"] == 50 and [tuple(row) for row in full["values"]] == rows
    empty = history.state(100, window=(90.0, 100.0), selection=(None, None))
    assert len(empty["channels"]["a"]) == 0
    history.select(None, None, 90.0, 100.0)
    blank = history.state_summary()
    assert blank["channels"]["a"]["$omitted"] == {"kind": "list", "length": 0, "first": [], "last": []}


def unit_dynamic_view():
    names = ["ch1", "ch2", "ch3", "ch4", "ch5", "ch6"]
    history = Series({name: "V" for name in names}, capacity=500)
    for index in range(100):
        history.append(index / 10.0, **{name: float(index + offset) for offset, name in enumerate(names)})
    labels, colors = {"ch1": "原1"}, {"ch1": "#112233"}
    region = history.selection(names, start=1.0, end=5.0)
    view = history.view(name="chart", selection=region, labels=labels, colors=colors, pixels=200)
    device = view.device
    assert isinstance(device, HistoryChart) and device.history is True
    assert {"select", "svg", "zoom", "pause", "fft", "png", "channels", "configure", "resume"} <= set(device.actions)
    initial = device.read()
    assert initial["labels"] == {"ch1": "原1"} and initial["colors"] == {"ch1": "#112233"}
    assert initial["linked"] == names and initial["segments"] == []
    labels["ch1"] = "外部改"
    colors["ch1"] = "#000000"
    assert device.read()["labels"]["ch1"] == "原1" and device.read()["colors"]["ch1"] == "#112233"
    packet = device.encode_history(device.state())
    summary = device.configure(labels={"ch1": "电压一"}, colors={"ch1": "#ff8a80"}, visible=["ch1", "ch3", "ch5"])
    assert summary == {"labels": {"ch1": "电压一"}, "colors": {"ch1": "#ff8a80"}, "visible": ["ch1", "ch3", "ch5"]}
    updated = device.read()
    assert updated["labels"] == {"ch1": "电压一"} and updated["colors"] == {"ch1": "#ff8a80"}
    assert updated["linked"] == ["ch1", "ch3", "ch5"] and region.keys == ("ch1", "ch3", "ch5")
    changed = device.encode_history(device.state())
    assert changed != packet and json.loads(changed)["data"]["labels"]["ch1"] == "电压一"
    # JSON strings from CLI/Web callers work with the same validation and atomicity.
    summary = device.configure(labels='{"ch3":"阴极"}', colors='{"ch3":"#00ff00"}', visible='["ch1","ch2","ch3"]')
    assert summary["visible"] == ["ch1", "ch2", "ch3"] and summary["labels"]["ch3"] == "阴极"
    assert region.keys == ("ch1", "ch2", "ch3")
    before = device.read()
    expect_raises(ValueError, lambda: device.configure(labels={"ch1": "新"}, colors={"ch1": "red"}), "RRGGBB")
    expect_raises(ValueError, lambda: device.configure(labels={"ch1": "新"}, visible=["ch1", "nope"]), "known channels")
    expect_raises(ValueError, lambda: device.configure(visible=[]), "known channels")
    assert device.read() is before and region.keys == ("ch1", "ch2", "ch3")
    summary = device.configure(labels={"ch1": ""}, colors={"ch1": None})
    assert "ch1" not in summary["labels"] and "ch1" not in summary["colors"]
    cleared = device.read()
    assert "ch1" not in cleared["labels"] and "ch1" not in cleared["colors"]
    # Visibility is the shared selection source for statistics and raw export.
    stats = region.stats()
    assert list(stats) == ["ch1", "ch2", "ch3"] and all(item["count"] == 41 for item in stats.values())
    for name, item in stats.items():
        same_stats(item, brute_stats(history, name, start=1.0, end=5.0), "region " + name)
    with tempfile.TemporaryDirectory() as folder:
        path = Path(folder) / "raw.csv"
        region.export(path)
        with path.open(encoding="utf8", newline="") as stream:
            rows = list(csv.reader(stream))
        assert rows[0] == ["channel", "time", "value", "unit"]
        assert len(rows) == 1 + 3 * 41 and {row[0] for row in rows[1:]} == {"ch1", "ch2", "ch3"}
        expect_raises(FileExistsError, lambda: region.export(path))
    device.actions["channels"](["ch2", "ch4"])
    assert region.keys == ("ch2", "ch4") and device.read()["linked"] == ["ch2", "ch4"]
    device.invoke("channels", '{"keys":["ch1"]}')
    assert region.keys == ("ch1",)
    # Standalone views hide channels locally and allow visible=[]; no linked statistics exist.
    solo = history.view(name="solo", pixels=100, tail=0.5)
    assert solo.device.read()["linked"] == names and solo.device.read()["channels"].keys() == set(names)
    assert solo.device.configure(visible=[])["visible"] == []
    solo_frame = solo.device.read()
    assert solo_frame["linked"] == [] and set(solo_frame["channels"]) == set(names)
    assert solo.device.configure(visible=["ch2", "ch1"])["visible"] == ["ch2", "ch1"]
    expect_raises(ValueError, lambda: solo.device.configure(visible=["ch1", "nope"]), "known channels")
    # Pause freezes observation; Series acquisition and rule state continue; configure still repaints.
    live = history.view(name="live", pixels=100, tail=0.5)
    live.device.pause(True)
    frozen = live.device.read()
    frozen_packet = live.device.encode_history(live.device.state())
    history.append(20.0, **{name: 999.0 for name in names})
    assert len(history.rows["ch1"]) == 101 and history.rows["ch1"][-1][0] == 20.0
    assert live.device.read() is frozen
    assert live.device.encode_history(live.device.state()) == frozen_packet
    live.device.configure(colors={"ch1": "#abcdef"})
    assert live.device.read()["colors"]["ch1"] == "#abcdef"
    assert live.device.read()["channels"]["ch1"][-1][0] < 20.0
    assert live.device.encode_history(live.device.state()) != frozen_packet
    live.device.resume()
    resumed = live.device.read()
    assert resumed["channels"]["ch1"][-1][0] == 20.0 and resumed["channels"]["ch1"][-1][1] == 999.0
    live.device.pause("false")
    assert live.device.read()["channels"]["ch1"][-1][0] == 20.0
    expect_raises(ValueError, lambda: live.device.pause("maybe"), "boolean")
    # A bounded historical selection stays cached and reuses its encoded packet while new points fall outside it.
    fixed = Series({name: "V" for name in names}, capacity=500)
    for index in range(100):
        fixed.append(index / 10.0, **{name: float(index) for name in names})
    past = fixed.selection(names, start=1.0, end=3.0)
    fixed_view = fixed.view(name="fixed", selection=past, pixels=100)
    frame = fixed_view.device.read()
    fixed_packet = fixed_view.device.encode_history(fixed_view.device.state())
    fixed.append(20.0, **{name: 50.0 for name in names})
    assert len(fixed.rows["ch1"]) == 101
    assert fixed_view.device.read() is frame
    assert fixed_view.device.encode_history(fixed_view.device.state()) == fixed_packet
    future = fixed.selection(names, start=1.0, end=30.0)
    future_view = fixed.view(name="future", selection=future, pixels=100)
    future_frame = future_view.device.read()
    future_packet = future_view.device.encode_history(future_view.device.state())
    fixed.append(21.0, **{name: 51.0 for name in names})
    assert future_view.device.read() is not future_frame
    assert future_view.device.encode_history(future_view.device.state()) != future_packet
    # Reset/zoom validation remains strict.
    expect_raises(ValueError, lambda: live.device.zoom(2.0, 1.0), "Invalid window")
    live.device.zoom(1.0, 2.0)
    assert round(live.device.read()["channels"]["ch1"][0][0], 2) == 10.0 or live.device.read()["channels"]["ch1"][0][0] >= 1.0
    live.device.zoom()
    assert live.device.read()["channels"]["ch1"][-1][0] == 20.0


def unit_waveform():
    source = SampleStream(2)
    wave = Waveform(source, names=["A", "B"], unit="V", sample_rate_hz=100)
    initial = wave.state()
    assert initial["keys"] == ["A", "B"] and initial["names"] == ["A", "B"]
    assert initial["colors"] == {} and initial["visible"] == ["A", "B"]
    assert initial["channel_revisions"] == {"names": 0, "colors": 0, "visible": 0}
    summary = wave.configure(names={"A": "电压"}, colors={"A": "#ff8a80"}, visible=["A"])
    assert summary == {"keys": ["A", "B"], "names": {"A": "电压", "B": "B"}, "colors": {"A": "#ff8a80"}, "visible": ["A"]}
    state = wave.state()
    assert state["names"] == ["电压", "B"] and state["colors"] == {"A": "#ff8a80"} and state["visible"] == ["A"]
    assert state["channel_revisions"] == {"names": 1, "colors": 1, "visible": 1}
    meta = json.loads(wave.channel_meta())
    assert meta == {"keys": ["A", "B"], "names": ["电压", "B"], "colors": {"A": "#ff8a80"},
                    "cleared": [], "visible": ["A"], "revisions": {"names": 1, "colors": 1, "visible": 1}}
    expect_raises(ValueError, lambda: wave.configure(names={"B": "ok"}, colors={"B": "red"}), "RRGGBB")
    expect_raises(ValueError, lambda: wave.configure(names={"B": "ok"}, colors={"nope": "#112233"}), "Unknown channel")
    expect_raises(ValueError, lambda: wave.configure(names={"B": "   "}), "nonempty")
    expect_raises(ValueError, lambda: wave.configure(visible=["A", "missing"]), "Unknown channel")
    expect_raises(ValueError, lambda: wave.configure(visible="A"), "JSON")
    after_bad = wave.state()
    assert after_bad["channel_revisions"] == state["channel_revisions"]
    assert after_bad["names"] == state["names"] and after_bad["colors"] == state["colors"]
    # CLI JSON strings, index references, clear fallback, empty visible and list forms.
    summary = wave.configure('{"A":""}', '{"A":null}', '["B"]')
    assert summary["names"] == {"A": "A", "B": "B"} and summary["colors"] == {} and summary["visible"] == ["B"]
    meta = json.loads(wave.channel_meta())
    assert meta["colors"] == {} and meta["cleared"] == ["A"]
    assert meta["revisions"] == {"names": 2, "colors": 2, "visible": 2}
    summary = wave.configure(["X", "Y"], ["#010203", None], [])
    assert summary == {"keys": ["A", "B"], "names": {"A": "X", "B": "Y"}, "colors": {"A": "#010203"}, "visible": []}
    summary = wave.configure(names={1: "Y2"}, colors={0: "#040506"}, visible=["B", "A", "B"])
    assert summary["names"] == {"A": "X", "B": "Y2"} and summary["colors"] == {"A": "#040506"} and summary["visible"] == ["B", "A"]
    # Pause/resume keeps incoming samples while freezing the published frame.
    source.publish(Samples(1, 1, ((1.0, 2.0), (3.0, 4.0))))
    frame = wave.display_frame(None)
    assert frame is not None and frame[0] == (2, 512, 2) and frame[1] == 2
    previous = frame[0]
    wave.pause()
    frozen_frame = wave.display_frame(previous)
    assert frozen_frame is not None and frozen_frame[0] == (2, 512, -1)
    source.publish(Samples(3, 2, ((5.0, 6.0),)))
    assert wave.display_frame(frozen_frame[0]) is None
    paused = wave.state()
    assert paused["paused"] is True and paused["received"] == 3 and paused["displayed"] == 2 and paused["last"] == 2
    wave.resume()
    resumed_frame = wave.display_frame(frozen_frame[0])
    assert resumed_frame is not None and resumed_frame[0] == (3, 512, 3)
    assert wave.state()["displayed"] == 3
    wave.zoom(1024)
    assert wave.state()["window"] == 1024
    expect_raises(ValueError, lambda: wave.zoom(31), "Window must")
    expect_raises(ValueError, lambda: wave.zoom(4097), "Window must")
    wave.clear()
    cleared = wave.state()
    assert cleared["displayed"] == 0 and cleared["last"] == 0 and cleared["received"] == 3
    assert cleared["names"] == ["X", "Y2"] and cleared["visible"] == ["B", "A"]
    wave.close()
    assert len(json.dumps(Waveform(SampleStream(6), window=4096, names=[f"CH{i}" for i in range(6)]).state())) < 800


def unit_dynamic_api_names():
    source = SampleStream(1)
    wave = Waveform(source, names=["Voltage"])
    assert "configure" in dir(wave) and callable(wave.configure)
    assert "channel_meta" in dir(wave)
    expect_raises(ValueError, lambda: wave.configure(names={"Voltage": 5}), "nonempty")
    expect_raises(ValueError, lambda: wave.configure(colors={"Voltage": 12}), "RRGGBB")
    wave.close()


def unit_waveform_projection_and_copy():
    import tracemalloc
    source = SampleStream(2)
    wave = Waveform(source, window=64, names=["A", "B"], unit="V", sample_rate_hz=100)
    rows = [tuple(float(index + offset) for offset in range(2)) for index in range(4096)]
    for start in range(0, 4096, 512):
        source.publish(Samples(start + 1, 1, tuple(rows[start:start + 512])))
    frame = wave.display_frame(None)
    assert frame is not None and len(frame[2]) == 8 + 64 * 2 * 4
    state = wave.state()
    assert state["displayed"] == 64 and state["last"] == 4096 and state["latest"] == [4095.0, 4096.0]
    assert len(wave.payload()) > 0
    # Snapshots and frames allocate for the displayed window, not all 4096 retained rows.
    wave.state()
    tracemalloc.start()
    for _ in range(20):
        wave.state()
    _, peak = tracemalloc.get_traced_memory()
    tracemalloc.stop()
    assert peak < 12000, peak
    wave.pause()
    wave.zoom(32)
    tracemalloc.start()
    for _ in range(20):
        frozen = wave.state()
    _, frozen_peak = tracemalloc.get_traced_memory()
    tracemalloc.stop()
    assert frozen["displayed"] == 32 and frozen["latest"] == [4095.0, 4096.0]
    assert frozen_peak < 12000, frozen_peak
    wave.resume()
    # One canonical projection feeds summary, state and metadata; cleared colors are explicit resets.
    first_meta = wave.channel_meta()
    assert wave.channel_meta() is first_meta
    summary = wave.configure(names={"A": "电压"}, colors={"A": "#010203"}, visible=["B"])
    state = wave.state()
    meta = json.loads(wave.channel_meta())
    assert set(meta) == {"keys", "names", "colors", "cleared", "visible", "revisions"}
    assert summary["names"] == {"A": "电压", "B": "B"}
    assert summary["colors"] == state["colors"] == meta["colors"] == {"A": "#010203"}
    assert summary["visible"] == state["visible"] == meta["visible"] == ["B"]
    assert state["channel_revisions"] == meta["revisions"] == {"names": 1, "colors": 1, "visible": 1}
    assert meta["cleared"] == [] and wave.channel_meta() is not first_meta
    cached = wave.channel_meta()
    assert wave.channel_meta() is cached
    summary = wave.configure(colors={"A": None})
    state = wave.state()
    meta = json.loads(wave.channel_meta())
    assert summary["colors"] == state["colors"] == meta["colors"] == {}
    assert meta["cleared"] == ["A"] and state["channel_revisions"]["colors"] == 2
    assert wave.channel_meta() is not cached
    summary = wave.configure(colors={"B": "#112233"})
    state = wave.state()
    meta = json.loads(wave.channel_meta())
    assert summary["colors"] == state["colors"] == meta["colors"] == {"B": "#112233"}
    assert meta["cleared"] == ["A"] and state["channel_revisions"]["colors"] == 3
    wave.close()


def run_integration():
    from evidence import workspace
    out = workspace()
    env = {key: value for key, value in os.environ.items() if not key.startswith("CORIG_")}
    env.update(CORIG_DATA=str(out / "data"), CORIG_SCOPE=out.name,
               USERPROFILE=str(out / "user"), LOCALAPPDATA=str(out / "profile"))
    (out / "user").mkdir(parents=True, exist_ok=True)
    (out / "profile").mkdir(parents=True, exist_ok=True)
    exe = kit / "corig.exe"

    def run(*args, check=True):
        process = subprocess.run([str(exe), *map(str, args)], cwd=out, env=env,
                                 capture_output=True, timeout=90)
        if check:
            assert process.returncode == 0, (args, process.returncode,
                                             process.stderr.decode("utf8", "replace")[-1000:],
                                             process.stdout.decode("utf8", "replace")[:500])
        return process

    def cli(*args):
        return json.loads(run(*args).stdout)

    entry = out / "r5_series_app.py"
    entry.write_text('''from corig import App, ui
from corig.resources.waveform import Waveform
from corig.series import Series
from corig.streams import SampleStream, Samples

N = 600
NAMES = [f"ch{i}" for i in range(1, 7)]
history = Series({name: "V" for name in NAMES}, capacity=180000)
for index in range(N):
    history.append(index / 100.0, **{name: float(index + offset) for offset, name in enumerate(NAMES)})
region = history.selection(NAMES, start=1.0, end=4.0)
stream = SampleStream(2)
wave = Waveform(stream, names=["A", "B"], unit="V", sample_rate_hz=100)
stream.publish(Samples(1, 1, tuple((float(i), float(i + 10)) for i in range(200))))
app = App("R5 Series", theme_switch=False)
app.add("history", history)
app.show(ui.column(
    history.view(name="chart", selection=region, labels={"ch1": "原始"}, colors={"ch1": "#112233"}, pixels=600, height=260),
    wave.view(name="wave", height=180),
))
app.run()
''', encoding="utf8")
    info = cli("run", entry, "--hidden")
    app = info["app"]
    try:
        def fields(*paths):
            return cli("inspect", "--app", app, "--fields", ",".join(paths))["fields"]
        initial = fields("chart.data.labels", "chart.data.colors", "chart.data.linked")
        assert initial["chart.data.labels"] == {"ch1": "原始"}
        assert initial["chart.data.colors"] == {"ch1": "#112233"}
        assert initial["chart.data.linked"] == ["ch1", "ch2", "ch3", "ch4", "ch5", "ch6"]
        summary = cli("inspect", "--app", app)
        assert summary["resources"]["history"]["channels"]["ch1"]["$omitted"]["length"] == 600
        assert summary["resources"]["wave"]["names"] == ["A", "B"] and summary["resources"]["wave"]["visible"] == ["A", "B"]
        page = cli("read", "--app", app, "history.channels.ch1", "--since", "10", "--limit", "3")
        assert page["total"] == 600 and page["unit"] == "V"
        assert page["values"] == [[0.1, 10.0], [0.11, 11.0], [0.12, 12.0]]
        changed = cli("call", "--app", app, "chart.configure",
                      'labels={"ch1":"电压一"}', 'colors={"ch1":"#ff8a80"}', 'visible=["ch1","ch3"]')
        assert changed.get("ok") is True
        updated = fields("chart.data.labels", "chart.data.colors", "chart.data.linked")
        assert updated["chart.data.labels"] == {"ch1": "电压一"}
        assert updated["chart.data.colors"] == {"ch1": "#ff8a80"}
        assert updated["chart.data.linked"] == ["ch1", "ch3"]
        cli("call", "--app", app, "chart.pause", "enabled=true")
        cli("call", "--app", app, "chart.configure", 'colors={"ch3":"#00ff00"}')
        paused = fields("chart.data.colors", "chart.data.linked")
        assert paused["chart.data.colors"]["ch3"] == "#00ff00"
        cli("call", "--app", app, "chart.resume")
        wave_changed = cli("call", "--app", app, "wave.configure",
                           'names={"A":"电压"}', 'colors={"A":"#ff8a80"}', 'visible=["A"]')
        assert wave_changed.get("ok") is True
        wave_fields = fields("wave.names", "wave.colors", "wave.visible", "wave.channel_revisions")
        assert wave_fields["wave.names"] == ["电压", "B"]
        assert wave_fields["wave.colors"] == {"A": "#ff8a80"} and wave_fields["wave.visible"] == ["A"]
        assert wave_fields["wave.channel_revisions"]["visible"] >= 1
    finally:
        run("stop", "--app", app)
    # Real hidden WebView pixels: history legend/color/visibility and Waveform meta sync.
    from PIL import Image, ImageChops

    def colors(image, chosen):
        counts = {color: 0 for color in chosen}
        for count, pixel in image.convert("RGB").getcolors(image.width * image.height):
            if pixel in counts:
                counts[pixel] = count
        return counts

    history_entry = out / "r5_web_history.py"
    history_entry.write_text('''import math
from corig import App, ui
from corig.series import Series
history = Series({"ch1": "V", "ch2": "V"}, capacity=1000)
for index in range(600):
    history.append(index / 100.0, ch1=math.sin(index / 10.0), ch2=math.cos(index / 10.0))
region = history.selection(["ch1", "ch2"], start=1.0, end=5.0)
app = App("Web History", theme="dark", theme_switch=False, language="en-US",
           window=ui.window(width=900, height=500, min_width=400, min_height=300))
app.add("history", history)
app.show(history.view(name="chart", selection=region, labels={"ch1": "Alpha", "ch2": "Beta"},
                      colors={"ch1": "#00ffff", "ch2": "#ff00ff"}, pixels=600, height=460))
app.run()
''', encoding="utf8")
    app = cli("run", history_entry, "--hidden")["app"]
    try:
        def shot(name, pause=.35):
            time.sleep(pause)
            info = cli("capture", "--app", app, "--output", out / name)
            return Image.open(info["path"]).convert("RGB")
        before = shot("history_before.png")
        plot = (0, 0, int(before.width * .7), before.height)
        old = colors(before.crop(plot), [(0, 255, 255), (255, 0, 255)])
        assert old[(0, 255, 255)] > 30 and old[(255, 0, 255)] > 30, old
        cli("call", "--app", app, "chart.configure", 'visible=["ch1"]',
            'colors={"ch1":"#ffff00"}', 'labels={"ch1":"电压一"}')
        after = shot("history_after.png")
        now = colors(after.crop(plot), [(0, 255, 255), (255, 0, 255), (255, 255, 0)])
        assert now[(0, 255, 255)] < 5 and now[(255, 0, 255)] < 5 and now[(255, 255, 0)] > 30, now
        legends = (int(before.width * .78), 0, before.width, before.height)
        assert ImageChops.difference(before.crop(legends), after.crop(legends)).getbbox()
    finally:
        run("stop", "--app", app)
    wave_entry = out / "r5_web_wave.py"
    wave_entry.write_text('''import math
from corig import App, ui
from corig.resources.waveform import Waveform
from corig.streams import SampleStream, Samples
stream = SampleStream(2)
wave = Waveform(stream, names=["CH A", "CH B"], unit="V", sample_rate_hz=100)
stream.publish(Samples(1, 1, tuple((math.sin(i / 12.0), math.cos(i / 12.0)) for i in range(200))))
app = App("Web Wave", theme="dark", theme_switch=False, language="en-US",
           window=ui.window(width=900, height=500, min_width=400, min_height=300))
app.show(wave.view(name="wave", height=460, colors=["#00ffff", "#ff00ff"]))
app.run()
''', encoding="utf8")
    app = cli("run", wave_entry, "--hidden")["app"]
    try:
        before = shot("wave_before.png", .5)
        plot = (0, 0, int(before.width * .65), before.height)
        old = colors(before.crop(plot), [(0, 255, 255), (255, 0, 255)])
        assert old[(0, 255, 255)] > 30 and old[(255, 0, 255)] > 30, old
        cli("call", "--app", app, "wave.configure", 'names={"CH A":"电压"}',
            'colors={"CH A":"#ffff00"}', 'visible=["CH A"]')
        after = shot("wave_after.png", .5)
        now = colors(after.crop(plot), [(0, 255, 255), (255, 0, 255), (255, 255, 0)])
        assert now[(255, 255, 0)] > 30 and now[(255, 0, 255)] < 5 and now[(0, 255, 255)] < 5, now
        cli("call", "--app", app, "wave.configure", 'colors={"CH A":null}')
        cleared = shot("wave_cleared.png", .5)
        reset = colors(cleared.crop(plot), [(0, 255, 255), (255, 0, 255), (255, 255, 0)])
        assert reset[(0, 255, 255)] > 30 and reset[(255, 255, 0)] < 5 and reset[(255, 0, 255)] < 5, reset
    finally:
        run("stop", "--app", app)


if __name__ == "__main__":
    checks = {}
    metrics = {}
    for name, check in (("retention_performance", unit_retention_and_performance),
                        ("stats_edges", unit_stats_edges),
                        ("paging_summary", unit_paging_and_summary),
                        ("dynamic_view", unit_dynamic_view),
                        ("waveform", unit_waveform),
                        ("waveform_projection_copy", unit_waveform_projection_and_copy),
                        ("api_names", unit_dynamic_api_names)):
        metrics[name] = check()
        checks[name] = "passed"
    if kit is not None:
        run_integration()
        checks["integration"] = "passed"
    print(json.dumps({"checks": checks, "metrics": {k: v for k, v in metrics.items() if v}}, ensure_ascii=False))
