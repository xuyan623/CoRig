"""Beta 10 plotting: unified state, dynamic binding, frozen snapshots and raw analysis."""
import csv
import json
import math
import os
import subprocess
import sys
import threading
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
target = Path(sys.argv[1]).resolve(strict=True) if len(sys.argv) > 1 else None
if target is not None and target.is_file():
    target = target.parent
kit = target if target is not None and (target / "corig.exe").is_file() else None
sdk = target / "sdk" if target is not None and (target / "sdk").is_dir() else ROOT / "sdk"
sys.path.insert(0, str(sdk))

import corig
from corig import ui
from corig.resources.waveform import Waveform
from corig.series import HistoryChart, Selection, Series
from corig.streams import SampleStream, Samples


def expect_raises(error_type, call, text=""):
    try:
        call()
    except error_type as error:
        if text:
            assert text in str(error), (text, str(error))
        return error
    raise AssertionError(f"Expected {error_type.__name__} containing {text!r}")


def read_csv(path):
    with Path(path).open(encoding="utf8", newline="") as stream:
        rows = list(csv.reader(stream))
    assert rows[0] == ["channel", "time", "value", "unit"]
    return rows[1:]


def status(chart):
    frame = chart.read()
    assert chart.state()["data"] is frame
    return frame


def unit_lifecycle_and_edges(out):
    # Empty history still has a complete, observable controller state and raw tools.
    empty = Series({"A": "V", "B": "A"}, capacity=8)
    chart = empty.view(name="empty", tail=0.5, pixels=120).device
    frame = status(chart)
    assert isinstance(chart, HistoryChart) and frame["paused"] is False
    assert frame["tail"] == 0.5 and frame["following"] is True
    assert frame["window"] == [-0.5, 0.0]
    assert frame["visible"] == ["A", "B"] and frame["available"] == ["A", "B"]
    assert frame["channels"] == {"A": [], "B": []} and frame["reference"] == {}
    assert frame["sampling"] == {"display": "raw", "analysis": "raw", "pixels": 120}
    assert frame["selection"] == {"mode": "view", "id": chart.read()["source"]["id"],
        "channels": ["A", "B"], "start": -0.5, "end": 0.0, "selected": None, "reference": None}
    assert chart.stats() == {"A": {"count": 0}, "B": {"count": 0}}
    empty_path = out / "empty.csv"
    chart.export(empty_path)
    assert empty_path.read_text("utf8") == "channel,time,value,unit\n"
    expect_raises(ValueError, lambda: chart.export(out / "empty-missing.csv", replace="maybe"), "boolean")

    # Single-point selections and viewport bounds are closed intervals.
    one = Series({"A": "V", "B": "A"}, capacity=8)
    one.append(1.0, A=5.0, B=None)
    point = one.selection(["A"], start=1.0, end=1.0)
    assert point.bounds == (1.0, 1.0)
    assert point.stats() == {"A": {"count": 1, "minimum": 5.0, "maximum": 5.0, "mean": 5.0}}
    point_path = out / "point.csv"
    point.export(point_path)
    assert read_csv(point_path) == [["A", "1.0", "5.0", "V"]]
    expect_raises(ValueError, lambda: point.zoom(1.0, 0.9), "Expected finite increasing bounds")
    expect_raises(ValueError, lambda: point.zoom(1.0, None), "Expected finite increasing bounds")
    one.select(start=1.0, end=1.0)
    assert [list(row) for row in one.state()["channels"]["A"]] == [[1.0, 5.0]]
    assert one.state_summary()["channels"]["A"]["$omitted"]["length"] == 1
    assert one.read_state("channels.A", 0, 10) == {"values": [[1.0, 5.0]], "total": 1, "unit": "V"}
    one.select()
    both = one.selection(["A", "B"], start=1.0, end=1.0)
    assert both.stats()["B"] == {"count": 0}
    both_path = out / "point-gap.csv"
    both.export(both_path)
    assert read_csv(both_path) == [["A", "1.0", "5.0", "V"], ["B", "1.0", "", "A"]]
    point_chart = one.view(name="point", pixels=80).device
    point_chart.zoom(1.0, 1.0)
    frame = status(point_chart)
    assert frame["window"] == [1.0, 1.0] and frame["following"] is False
    assert frame["selection"]["start"] == frame["selection"]["end"] == 1.0
    assert frame["sampling"]["display"] == "raw"
    assert point_chart.stats()["A"]["count"] == 1
    assert point_chart.stats()["B"] == {"count": 0}
    point_csv = out / "point-chart.csv"
    point_chart.export(point_csv)
    assert len(read_csv(point_csv)) == 2
    expect_raises(ValueError, lambda: point_chart.zoom(1.1, 1.0), "Invalid window")
    expect_raises(ValueError, lambda: point_chart.zoom(float("nan"), 1.0), "Invalid window")
    expect_raises(ValueError, lambda: point_chart.zoom(1.0, None), "Invalid window")
    assert status(point_chart)["window"] == [1.0, 1.0]

    # Duplicate same-channel timestamps are rejected atomically; cross-channel coincidence works.
    before = (len(one.rows["A"]), len(one.rows["B"]), one.revision)
    expect_raises(ValueError, lambda: one.append(1.0, A=9.0), "Non-increasing timestamp")
    expect_raises(ValueError, lambda: one.append(0.5, A=9.0, B=2.0), "Non-increasing timestamp")
    assert (len(one.rows["A"]), len(one.rows["B"]), one.revision) == before
    one.append(2.0, A=6.0)
    one.append(2.0, B=8.0)
    assert len([row for row in one.state()["channels"]["A"] if row[0] == 2.0]) == 1
    expect_raises(ValueError, lambda: one.append(2.0, A=1.0), "Non-increasing timestamp")
    sparse = Series({"A": "V", "B": "A"}, capacity=8)
    sparse.append(1.0, A=5.0)  # A sparse sample may name only one channel.
    sparse.append(1.0, B=7.0)
    assert [list(row) for row in sparse.state()["channels"]["A"]] == [[1.0, 5.0]]
    assert [list(row) for row in sparse.state()["channels"]["B"]] == [[1.0, 7.0]]
    expect_raises(ValueError, lambda: sparse.append(1.0, A=6.0), "Non-increasing timestamp")

    # Tail follow, independent freeze, repaint while frozen, raw stats/export and dynamic tail.
    history = Series({"A": "V", "B": "V"}, capacity=10)
    for index in range(6):
        history.append(index * 0.1, A=float(index), B=float(index * 10))
    view = history.view(name="live", tail=0.3, pixels=1000, labels={"A": "Alpha"}, colors={"A": "#123456"})
    chart = view.device
    other_view = history.view(name="other", tail=0.3, pixels=1000)
    frame = status(chart)
    assert frame["tail"] == 0.3 and frame["following"] is True
    assert [round(value, 10) for value in frame["window"]] == [0.2, 0.5]
    assert [round(row[0], 10) for row in frame["channels"]["A"]] == [0.2, 0.3, 0.4, 0.5]
    history.append(0.6, A=6.0, B=60.0)
    assert status(chart)["window"][-1] == 0.6 and status(chart)["following"] is True
    chart.pause(True)
    frozen = status(chart)
    assert chart.paused is True and frozen["paused"] is True and frozen["following"] is False
    assert frozen["snapshot"] == {"window": frozen["window"], "channels": ["A", "B"],
                                  "selected": None, "reference": None, "frequency": False}
    # Source changed while paused, but raw stats/export use the visible frozen snapshot.
    history.append(0.7, A=7.0, B=70.0)
    assert len(history.rows["A"]) == 8
    assert status(chart) is frozen
    assert status(other_view.device)["window"][-1] == 0.7
    expected_paused = chart.stats()
    assert expected_paused["A"]["count"] == 4 and expected_paused["A"]["maximum"] == 6.0
    paused_csv = out / "paused.csv"
    chart.export(paused_csv)
    rows = read_csv(paused_csv)
    assert {row[0] for row in rows} == {"A", "B"} and len(rows) == 8
    assert max(float(row[1]) for row in rows) == 0.6
    # Rename, recolor and hide while frozen: presentation updates immediately, data stays frozen.
    summary = chart.configure(labels={"A": "电压一"}, colors={"A": "#abcdef"}, visible=["A"])
    assert summary == {"labels": {"A": "电压一"}, "colors": {"A": "#abcdef"}, "visible": ["A"]}
    changed = status(chart)
    assert changed is not frozen and changed["paused"] is True
    assert changed["labels"]["A"] == "电压一" and changed["colors"]["A"] == "#abcdef"
    assert changed["linked"] == ["A"] and changed["visible"] == ["A"]
    assert changed["channels"] == frozen["channels"]
    assert chart.stats() == {"A": {"count": 4, "minimum": 3.0, "maximum": 6.0, "mean": 4.5}}
    paused_only_a = out / "paused-a.csv"
    chart.export(paused_only_a)
    assert {row[0] for row in read_csv(paused_only_a)} == {"A"}
    chart.resume()
    assert chart.paused is False and status(chart)["following"] is True
    assert status(chart)["window"][-1] == 0.7 and status(chart)["linked"] == ["A"]
    assert chart.stats() == {"A": {"count": 4, "minimum": 4.0, "maximum": 7.0, "mean": 5.5}}
    # Runtime tail adjustment and fixed windows share the same configured tail for reset.
    followed = chart.follow(tail=0.2)
    assert followed["tail"] == 0.2 and followed["window"][-1] == 0.7 and followed["following"] is True
    assert status(chart)["tail"] == 0.2 and chart.tail == 0.2
    history.append(0.8, A=8.0, B=80.0)
    assert status(chart)["window"][-1] == 0.8 and "A" in status(chart)["channels"]
    chart.zoom(0.1, 0.3)
    fixed = status(chart)
    assert fixed["following"] is False and fixed["tail"] == 0.2 and fixed["window"] == [0.1, 0.3]
    chart.pause(True); chart.resume()
    assert status(chart)["window"] == [0.1, 0.3] and status(chart)["following"] is False
    chart.zoom()
    assert status(chart)["window"][-1] == 0.8 and status(chart)["following"] is True
    chart.follow()
    full = status(chart)
    assert full["tail"] is None and full["window"] == [None, None] and full["following"] is True
    # Paused full-history raw analysis stays fixed while later rows arrive.
    chart.pause(True)
    full_frozen = status(chart)
    history.append(0.9, A=9.0, B=90.0)
    assert status(chart) is full_frozen
    assert chart.stats()["A"]["count"] == 9 and chart.stats()["A"]["maximum"] == 8.0
    full_export = out / "full-paused.csv"
    chart.export(full_export)
    assert max(float(row[1]) for row in read_csv(full_export)) == 0.8
    chart.resume()
    assert chart.stats()["A"]["maximum"] == 9.0
    expect_raises(ValueError, lambda: chart.follow(0), "Expected positive tail duration")
    expect_raises(ValueError, lambda: chart.follow(float("nan")), "Expected positive tail duration")
    # Capacity boundary: a fixed view consumes new content and drops evicted rows, while a frozen view survives.
    tiny = Series({"A": "V"}, capacity=4)
    for index in range(4):
        tiny.append(float(index), A=float(index))
    tiny_view = tiny.view(name="tiny", pixels=100).device
    tiny_view.zoom(0.0, 10.0)
    first_frame = tiny_view.read()
    assert [row[0] for row in first_frame["channels"]["A"]] == [0.0, 1.0, 2.0, 3.0]
    for index in range(4, 8):
        tiny.append(float(index), A=float(index))
    after = tiny_view.read()
    assert after is not first_frame and [row[0] for row in after["channels"]["A"]] == [4.0, 5.0, 6.0, 7.0]
    assert after["window"] == [0.0, 10.0] and after["sampling"]["display"] == "raw"
    tiny_view.pause(True)
    snapshot = tiny_view.read()
    for index in range(8, 12):
        tiny.append(float(index), A=float(index))
    assert tiny_view.read() is snapshot and [row[0] for row in tiny_view.read()["channels"]["A"]] == [4.0, 5.0, 6.0, 7.0]
    assert tiny_view.stats()["A"]["count"] == 4
    tiny_export = out / "tiny-paused.csv"
    tiny_view.export(tiny_export)
    assert [float(row[1]) for row in read_csv(tiny_export)] == [4.0, 5.0, 6.0, 7.0]
    tiny_view.resume()
    assert [row[0] for row in tiny_view.read()["channels"]["A"]] == [8.0, 9.0, 10.0]
    tiny_view.zoom(0.0, 20.0)
    assert [row[0] for row in tiny_view.read()["channels"]["A"]] == [8.0, 9.0, 10.0, 11.0]
    tiny_view.zoom(0.0, 3.0)
    assert tiny_view.read()["channels"]["A"] == [] and tiny_view.stats()["A"] == {"count": 0}
    # Display envelope vs exact raw analysis.
    dense = Series({"A": "V", "B": "V"}, capacity=1000)
    for index in range(400):
        dense.append(index * 0.01, A=float(index * index), B=float(-index))
    dense_view = dense.view(name="envelope", pixels=20).device
    dense_view.zoom(0.0, 3.99)
    dense_frame = status(dense_view)
    assert dense_frame["sampling"] == {"display": "envelope", "analysis": "raw", "pixels": 20}
    assert 0 < len(dense_frame["channels"]["A"]) < 400
    dense_stats = dense_view.stats()["A"]
    assert dense_stats["count"] == 400 and dense_stats["minimum"] == 0.0 and dense_stats["maximum"] == 399.0 ** 2
    assert math.isclose(dense_stats["mean"], sum(float(i * i) for i in range(400)) / 400, rel_tol=1e-10)
    dense_csv = out / "dense-raw.csv"
    dense_view.export(dense_csv)
    raw_rows = read_csv(dense_csv)
    assert len(raw_rows) == 800 and len([row for row in raw_rows if row[0] == "A"]) == 400
    # FFT is a frozen derived spectrum: raw statistics/export are explicitly unavailable until resume.
    regular = Series({"A": "V"}, capacity=32)
    for index in range(16):
        regular.append(index * 0.1, A=1.0 if index % 2 == 0 else -1.0)
    spectrum_view = regular.view(name="fft", pixels=100).device
    spectrum_view.fft("A")
    spectral = status(spectrum_view)
    assert spectral["frequency"] is True and spectral["paused"] is True
    assert spectral["sampling"]["display"] == "spectrum" and spectral["sampling"]["analysis"] == "raw"
    expect_raises(ValueError, lambda: spectrum_view.stats(), "Choose time view")
    expect_raises(ValueError, lambda: spectrum_view.export(out / "fft.csv"), "Choose time view")
    spectrum_view.resume()
    assert status(spectrum_view)["paused"] is False and "frequency" not in status(spectrum_view)




def unit_linked_selection(out):
    history = Series({"A": "V", "B": "V"}, capacity=100)
    for index in range(30):
        history.append(index * 0.1, A=float(index), B=float(index * 2))
    region = history.selection(["A"], start=0.5, end=1.5)
    chart = history.view(name="linked", selection=region, pixels=120).device
    frame = status(chart)
    assert chart.selection is region and chart.source is region
    assert chart.tail is None and frame["tail"] is None
    assert frame["source"] == {"kind": "selection", "id": region._source_id, "series": history._source_id}
    assert frame["selection"] == {"mode": "linked", "id": region._source_id, "channels": ["A"],
                                  "start": 0.5, "end": 1.5, "selected": None, "reference": None}
    assert frame["visible"] == ["A"] and frame["following"] is False and frame["window"] == [0.5, 1.5]
    assert set(frame["channels"]) == {"A", "B"}  # hidden channel remains available for later configure
    assert chart.stats() == region.stats()
    # Channels and zoom on the chart mutate the shared Selection; stats/export follow it.
    chart.channels(["A", "B"])
    assert region.keys == ("A", "B") and status(chart)["visible"] == ["A", "B"]
    chart.zoom(0.8, 0.8)
    assert region.bounds == (0.8, 0.8) and status(chart)["window"] == [0.8, 0.8]
    point_stats = chart.stats()
    assert point_stats == region.stats() and point_stats["A"]["count"] == 1 and point_stats["B"]["count"] == 1
    csv_path = out / "linked-point.csv"
    chart.export(csv_path)
    exported = read_csv(csv_path)
    assert len(exported) == 2 and {row[1] for row in exported} == {"0.8"}
    expect_raises(ValueError, lambda: chart.channels([]), "Expected known channels")
    expect_raises(ValueError, lambda: chart.zoom(2.0, 1.0), "Invalid window")
    assert region.keys == ("A", "B") and region.bounds == (0.8, 0.8)
    # Linked views can still display/compare view-local frozen layers while bounds/channels stay shared.
    history.segment("frozen")
    for index in range(30, 50):
        history.append(index * 0.1, A=float(index), B=float(index * 2))
    history.segment("later")
    chart.zoom(2.5, 3.5)
    chart.select("later", "frozen")
    compared = status(chart)
    assert compared["selected"] == "later" and compared["baseline"] == "frozen"
    assert compared["segments"] == ["frozen", "later"]
    assert compared["selection"]["selected"] == "later" and compared["selection"]["reference"] == "frozen"
    assert len(compared["channels"]["A"]) == 11 and len(compared["reference"]["A"]) == 5  # frozen ends at 2.9
    assert chart.stats()["A"]["count"] == 11
    compared_csv = out / "linked-compare.csv"
    chart.export(compared_csv)
    compare_rows = [row for row in read_csv(compared_csv) if row[0] == "A"]
    assert [round(float(row[1]), 10) for row in compare_rows] == [2.5, 2.6, 2.7, 2.8, 2.9, 3.0, 3.1, 3.2, 3.3, 3.4, 3.5]
    assert [float(row[2]) for row in compare_rows] == [float(value) for value in range(25, 36)]
    assert region.keys == ("A", "B") and region.bounds == (2.5, 3.5)
    expect_raises(KeyError, lambda: chart.select("missing"), "")
    assert status(chart)["selected"] == "later"
    # Pause freezes this chart only; an external zoom on the shared Selection is visible after resume.
    chart.pause(True)
    paused_snapshot = status(chart)
    assert paused_snapshot["paused"] is True and paused_snapshot["window"] == [2.5, 3.5]
    region.zoom(3.0, 4.0)
    after_external = status(chart)
    assert after_external["paused"] is True and after_external["window"] == [2.5, 3.5]
    assert after_external["snapshot"]["window"] == [2.5, 3.5]
    assert after_external["selection"]["start"] == 3.0 and after_external["selection"]["end"] == 4.0
    assert after_external["channels"] == paused_snapshot["channels"]
    chart.select("later")  # navigation clears freeze and keeps the shared bounds
    resumed = status(chart)
    assert resumed["paused"] is False and resumed["window"] == [3.0, 4.0]
    assert resumed["baseline"] is None and chart.stats()["A"]["count"] == 11
    # Binding a loaded History Selection and back to a live Series uses the same placement object.
    from corig.replay import History
    folder = out / "records"
    recorder = History(folder)
    for index, stamp in enumerate((0.0, 0.5, 1.0, 1.5, 2.0)):
        recorder.append("run.csv", stamp, {"A": float(10 + index), "B": float(20 + index)},
                        units={"A": "V", "B": "V"})
    loaded = History(folder).load("run.csv", keys=["A"])
    assert isinstance(loaded, Selection)
    loaded_bounds = loaded.bounds
    loaded_rows = loaded.rows()
    view = history.view(name="trend", selection=region, pixels=300,
                        labels={"A": "电压", "B": "电流"}, colors={"A": "#ff8a80", "B": "#123456"})
    chart = view.device
    summary = chart.bind(loaded)
    assert summary["source"]["kind"] == "selection" and summary["source"]["id"] == loaded._source_id
    assert chart.selection is loaded and view.device is chart
    assert summary["visible"] == ["A"] and summary["tail"] is None and summary["paused"] is False
    assert chart.stats() == loaded.stats()
    assert loaded.bounds == loaded_bounds and loaded.keys == ("A",)
    bound_frame = status(chart)
    assert bound_frame["labels"] == {"A": "电压", "B": "电流"} and bound_frame["colors"] == {"A": "#ff8a80", "B": "#123456"}
    assert [row[1] for row in bound_frame["channels"]["A"]] == [10.0, 11.0, 12.0, 13.0, 14.0]
    assert bound_frame["selection"]["mode"] == "linked" and bound_frame["selection"]["start"] is None
    bound_csv = out / "bound-loaded.csv"
    chart.export(bound_csv)
    assert read_csv(bound_csv) == [[row["channel"], str(row["time"]), str(row["value"]), row["unit"]]
                                   for row in sorted(loaded_rows, key=lambda item: item["time"])]
    # ui.plot accepts a loaded Selection directly and rejects incompatible overrides.
    direct = ui.plot(loaded, name="loaded", pixels=200)
    assert isinstance(direct.device, HistoryChart) and direct.device.selection is loaded
    assert direct.device.read()["visible"] == ["A"]
    expect_raises(ValueError, lambda: ui.plot(loaded, keys=["A"]), "uses the Selection")
    expect_raises(ValueError, lambda: ui.plot(loaded, tail=1.0), "uses the Selection")
    expect_raises(ValueError, lambda: ui.plot(loaded, selection=loaded), "own linked Selection")
    expect_raises(ValueError, lambda: ui.plot(loaded, unit="mV"), "remove unit")
    expect_raises(ValueError, lambda: ui.plot(history, loaded), "one Series history")
    # Rebind existing placement to a different live Series: style preserved, old source untouched.
    old_revision = history.revision
    other = Series({"A": "V", "B": "V", "C": "V"}, capacity=100)
    for index in range(8):
        other.append(index * 0.5, A=float(index + 100), B=None if index == 3 else float(index + 200), C=float(index))
    other.segment("baseline")
    for index in range(8, 12):
        other.append(index * 0.5, A=float(index + 100), B=float(index + 200), C=float(index))
    other.segment("current")
    previous_state = other.state(100)
    rebound = chart.bind(other)
    assert chart.selection is None and chart.source is other and view.device is chart
    assert rebound["source"] == {"kind": "series", "id": other._source_id}
    assert rebound["available"] == ["A", "B", "C"]
    assert rebound["visible"] == ["A"]  # previous visible keys that exist, C added to available
    assert rebound["tail"] is None and rebound["window"] == [None, None] and rebound["following"] is True
    assert rebound["paused"] is False
    frame = status(chart)
    assert frame["labels"] == {"A": "电压", "B": "电流"} and frame["colors"] == {"A": "#ff8a80", "B": "#123456"}
    assert frame["selection"]["mode"] == "view" and frame["selection"]["channels"] == ["A"]
    assert other.state(100) == previous_state and history.revision == old_revision
    chart.select("current", "baseline")
    compared_live = status(chart)
    assert compared_live["selected"] == "current" and compared_live["baseline"] == "baseline"
    assert len(compared_live["channels"]["A"]) == 12 and len(compared_live["reference"]["A"]) == 8
    assert chart.stats() == {"A": {"count": 12, "minimum": 100.0, "maximum": 111.0, "mean": 105.5}}
    # Invalid rebind is atomic; binding the same source is a non-destructive no-op.
    chart.pause(True)
    held = status(chart)
    for bad in (None, "history", 42, object()):
        expect_raises(ValueError, lambda bad=bad: chart.bind(bad), "Bind a Series or Selection")
    assert chart.source is other and status(chart) is held and chart.paused is True
    same = chart.bind(other)
    assert same["paused"] is True and status(chart) is held and chart.tail is None
    chart.resume()
    # Rebinding to a single-channel Series drops stale style and falls back to its available channel.
    narrow = Series({"Z": "V"}, capacity=10)
    narrow.append(2.0, Z=3.5)
    rebind = chart.bind(narrow)
    assert rebind["available"] == ["Z"] and rebind["visible"] == ["Z"]
    assert status(chart)["labels"] == {} and status(chart)["colors"] == {}
    assert chart.stats() == {"Z": {"count": 1, "minimum": 3.5, "maximum": 3.5, "mean": 3.5}}
    # Layer invalidation when a segment disappears between reads.
    target = Series({"A": "V"}, capacity=20)
    for index in range(5):
        target.append(float(index), A=float(index))
    target.segment("old")
    for index in range(5, 10):
        target.append(float(index), A=float(index))
    layered = target.view(name="layers", pixels=100).device
    layered.select("old")
    assert [row[0] for row in layered.read()["channels"]["A"]] == [0.0, 1.0, 2.0, 3.0, 4.0]
    target.discard("old")
    refreshed = layered.read()
    assert refreshed["selected"] is None and refreshed["segments"] == []
    assert [row[0] for row in refreshed["channels"]["A"]] == [0.0, 1.0, 2.0, 3.0, 4.0, 5.0, 6.0, 7.0, 8.0, 9.0]
    # Toolbar SVG/CSV actions share the view visibility and layer selection.
    svg_series = Series({"A": "V", "B": "V"}, capacity=20)
    for index in range(4):
        svg_series.append(float(index), A=float(index), B=float(10 + index))
    svg_series.segment("refbase")
    for index in range(4, 8):
        svg_series.append(float(index), A=float(index), B=float(10 + index))
    svg_series.segment("main")
    svg_chart = svg_series.view(name="svgview", pixels=100).device
    minimal_view = svg_series.view(name="minimal", pixels=100, tools=False)
    assert minimal_view.device.html.startswith('<corig-plot data-corig-id="plot" minimal></corig-plot>')
    assert svg_series.view(name="full", pixels=100).device.html.startswith('<corig-plot data-corig-id="plot"></corig-plot>')
    svg_chart.configure(visible=["A"])
    svg_chart.select("main", "refbase")
    chosen = []
    def picker(kind, save=True):
        path = out / f"chosen.{kind}"
        chosen.append((kind, path))
        return str(path)
    original = corig.choose_file
    corig.choose_file = picker
    try:
        svg_chart.save("svg")
        svg_chart.save("csv")
    finally:
        corig.choose_file = original
    assert [kind for kind, _path in chosen] == ["svg", "csv"]
    svg_text = (out / "chosen.svg").read_text("utf8")
    assert "A (V)" in svg_text and "B" not in svg_text
    assert svg_text.count("<path ") == 2  # selected layer plus dashed reference, only channel A
    csv_rows = read_csv(out / "chosen.csv")
    assert {row[0] for row in csv_rows} == {"A"} and len(csv_rows) == 8
    assert [float(row[2]) for row in csv_rows] == [float(i) for i in range(8)]


def unit_waveform_binding():
    first = SampleStream(2)
    second = SampleStream(2)
    wrong = SampleStream(3)
    wave = Waveform(first, window=64, names=["A", "B"], unit="V", sample_rate_hz=100)
    wave.configure(names={"A": "电压"}, colors={"A": "#ff8a80"}, visible=["A"])
    first.publish(Samples(1, 1, ((1.0, 2.0), (3.0, 4.0))))
    state = wave.state()
    assert state["source"]["kind"] == "stream" and state["source"]["channels"] == 2
    assert state["source"]["id"].startswith("stream-")
    assert wave.source is first and state["selection"] is None
    assert state["window"] == 64 and state["names"] == ["电压", "B"] and state["visible"] == ["A"]
    frame = wave.display_frame(None)
    assert frame is not None and frame[0] == (2, 64, 2)
    wave.pause()
    held = wave.state()
    assert held["paused"] is True and held["last"] == 2
    # Rebind to another equal-width stream: one placement, old subscription released, history starts clean.
    old_id = state["source"]["id"]
    bound = wave.bind(second)
    assert wave.source is second and bound["source"]["id"] != old_id
    assert bound["window"] == 64 and bound["visible"] == ["A"] and bound["paused"] is False
    assert first.state()["subscribers"] == 0 and second.state()["subscribers"] == 1
    switched = wave.state()
    assert switched["paused"] is False and switched["received"] == 2 and switched["displayed"] == 0
    assert switched["last"] == 0 and switched["latest"] == []
    assert switched["names"] == ["电压", "B"] and switched["colors"] == {"A": "#ff8a80"} and switched["visible"] == ["A"]
    assert wave.display_frame(frame[0]) is not None  # new empty source epoch is distinct from previous frame
    second.publish(Samples(10, 2, ((5.0, 6.0), (7.0, 8.0), (9.0, 10.0))))
    after = wave.state()
    assert after["source"]["id"] == bound["source"]["id"] and after["received"] == 5
    assert after["last"] == 12 and after["latest"] == [9.0, 10.0] and after["displayed"] == 3
    assert wave.display_frame((0, 64, 0))[0] == (12, 64, 5)
    # Same-source bind is a no-op; invalid sources are rejected atomically even while paused.
    wave.pause()
    paused = wave.state()
    same = wave.bind(second)
    assert same["paused"] is True and wave.state() == paused and second.state()["subscribers"] == 1
    class FakeStream:
        channels = 2
        def subscribe(self, sink):
            raise RuntimeError("must not be used")
    for bad in (wrong, None, object()):
        expect_raises(ValueError, lambda bad=bad: wave.bind(bad), "Expected a SampleStream")
    expect_raises(RuntimeError, lambda: wave.bind(FakeStream()))
    assert wave.source is second and wave.state() == paused
    second.publish(Samples(13, 3, ((11.0, 12.0),)))
    assert wave.state()["received"] == 6  # failed bind did not invalidate the current subscription
    # Group selection metadata is visible alongside waveform state when attached by monitoring.plot.
    from corig.signals import Group
    group = Group(["motor", "pump"])
    group.select("pump", "toggle")
    wave.selection = group
    with_selection = wave.state()
    assert with_selection["selection"] == {"items": ["motor", "pump"], "selected": ["motor", "pump"]}
    group.select("motor", "toggle")
    assert wave.state()["selection"]["selected"] == ["pump"]
    assert len(json.dumps(wave.state(), ensure_ascii=False)) < 800
    other = Waveform(SampleStream(6), window=4096, names=[f"CH{i}" for i in range(6)])
    assert len(json.dumps(other.state())) < 800
    wave.close(); other.close()
    assert second.state()["subscribers"] == 0


def unit_waveform_stale_callback():
    class Capturing(SampleStream):
        def subscribe(self, sink):
            self.sink = sink
            return super().subscribe(sink)
    old, new = Capturing(2), Capturing(2)
    wave = Waveform(old, window=32, names=["A", "B"])
    old.publish(Samples(1, 1, ((1.0, 2.0),)))
    assert wave.state()["last"] == 1 and wave.state()["received"] == 1
    wave.bind(new)
    old.sink(Samples(2, 2, ((9.0, 9.0),)))  # captured before unsubscribe; must be ignored
    held = wave.state()
    assert held["displayed"] == 0 and held["last"] == 0 and held["received"] == 1
    new.publish(Samples(1, 1, ((3.0, 4.0),)))
    fresh = wave.state()
    assert fresh["last"] == 1 and fresh["latest"] == [3.0, 4.0] and fresh["received"] == 2
    wave.close()


def unit_frame_cache_and_tr():
    history = Series({"A": "V"}, capacity=1000)
    history.append(0.0, A=0.0)
    chart = history.view(name="stale", pixels=100).device
    chart.zoom(0.0, 1000.0)
    for index in range(1, 301):
        history.append(float(index), A=float(index))
        # Evict Series.state cache entries with unrelated windows; old frame dicts used to
        # be collectable while read() still keyed cache hits by a reusable id(data).
        for window in ((10.0, 20.0), (21.0, 30.0), (31.0, 40.0), (41.0, 50.0)):
            history.state(50, window=window)
        frame = chart.read()
        assert frame["channels"]["A"][-1] == (float(index), float(index)), index
        assert chart.stats()["A"]["count"] == index + 1 and chart.stats()["A"]["maximum"] == float(index)
        if index > 90:
            assert frame is not None and frame["window"] == [0.0, 1000.0]
    # Translation markers in labels resolve with the server dictionary and follow locale changes.
    import languages
    saved = dict(languages.MESSAGES)
    languages.MESSAGES.update({"app:voltage": "母线电压", "app:voltage_en": "Bus voltage"})
    try:
        chart.configure(labels={"A": "@tr:app:voltage"})
        translated = chart.read()
        assert translated["labels"] == {"A": "母线电压"}
        assert chart.state()["data"]["labels"] == {"A": "母线电压"}
        summary = chart.configure(labels={"A": "@tr:app:voltage_en"})
        assert summary["labels"] == {"A": "Bus voltage"}
        switched = chart.read()
        assert switched is not translated and switched["labels"] == {"A": "Bus voltage"}
        assert chart.configure(labels={"A": None})["labels"] == {} and chart.read()["labels"] == {}
    finally:
        languages.MESSAGES.clear()
        languages.MESSAGES.update(saved)


def unit_waveform_immediate_subscribe():
    class Immediate(SampleStream):
        def subscribe(self, sink):
            unsubscribe = super().subscribe(sink)
            sink(Samples(1, 1, ((7.0, 8.0),)))
            return unsubscribe
    old = SampleStream(2)
    wave = Waveform(old, names=["X", "Y"])
    old.publish(Samples(1, 1, ((1.0, 2.0),)))
    immediate = Immediate(2)
    result = {}
    worker = threading.Thread(target=lambda: result.setdefault("status", wave.bind(immediate)), daemon=True)
    worker.start()
    worker.join(2.0)
    assert not worker.is_alive(), "Waveform.bind deadlocked on a synchronous subscription callback"
    status = result["status"]
    assert status["source"]["channels"] == 2 and wave.source is immediate
    assert old.state()["subscribers"] == 0 and immediate.state()["subscribers"] == 1
    held = wave.state()
    assert held["received"] == 2 and held["displayed"] == 1 and held["last"] == 1
    assert held["latest"] == [7.0, 8.0] and held["paused"] is False
    immediate.publish(Samples(2, 2, ((9.0, 10.0),)))
    assert wave.state()["received"] == 3 and wave.state()["latest"] == [9.0, 10.0]
    wave.close()
    assert immediate.state()["subscribers"] == 0


def performance(out):
    names = [f"ch{i}" for i in range(1, 7)]
    started = time.perf_counter()
    history = Series({name: "V" for name in names}, capacity=180000)
    for index in range(180000):
        stamp = index / 100.0
        values = {name: 2.5 + math.sin(index * 0.01 + offset) for offset, name in enumerate(names)}
        if index % 1000 == 0:
            values["ch6"] = None
        history.append(stamp, **values)
    append_ms = (time.perf_counter() - started) * 1000
    view = history.view(name="perf", pixels=800, height=420)
    chart = view.device
    started = time.perf_counter()
    raw_state = history.state(800)
    full_state_ms = (time.perf_counter() - started) * 1000
    assert sum(len(raw_state["channels"][name]) for name in names) > 0
    chart.zoom(0.0, 1799.99)
    chart_frame = chart.read()
    assert chart_frame["sampling"]["display"] == "envelope"
    assert all(len(chart_frame["channels"][name]) < 800 * 4 for name in names)
    started = time.perf_counter()
    for _ in range(100):
        assert chart.read() is chart_frame
    cached_read_ms = (time.perf_counter() - started) * 1000 / 100
    chart.encode_history(chart.state())
    started = time.perf_counter()
    for _ in range(100):
        chart.encode_history(chart.state())
    cached_encode_ms = (time.perf_counter() - started) * 1000 / 100
    started = time.perf_counter()
    stats = chart.stats()
    cold_stats_ms = (time.perf_counter() - started) * 1000
    assert stats["ch1"]["count"] == 180000 and stats["ch6"]["count"] == 179820
    started = time.perf_counter()
    for _ in range(50):
        for name in names:
            history.stats(name, start=0.0, end=1799.99)
    warm_stats_ms = (time.perf_counter() - started) * 1000 / 50
    packet_bytes = len(chart.encode_history(chart.state()).encode("utf8"))
    # Raw CSV export of a fixed 10-second window remains full resolution.
    chart.zoom(900.0, 910.0)
    export_path = out / "performance-export.csv"
    started = time.perf_counter()
    chart.export(export_path)
    export_ms = (time.perf_counter() - started) * 1000
    assert len(read_csv(export_path)) == 6 * 1001
    export_a = chart.stats()["ch1"]
    assert export_a["count"] == 1001
    # Follow latest, freeze a fixed observation and keep serving the same cached frame while raw data grows.
    chart.follow(tail=30.0)
    chart.pause(True)
    frozen = chart.read()
    frozen_packet = chart.encode_history(chart.state())
    started = time.perf_counter()
    for _ in range(100):
        assert chart.read() is frozen
        assert chart.encode_history(chart.state()) is frozen_packet
    paused_read_encode_ms = (time.perf_counter() - started) * 1000 / 100
    for index in range(180000, 180010):
        history.append(index / 100.0, **{name: float(index % 13) for name in names})
    assert chart.read() is frozen and chart.encode_history(chart.state()) is frozen_packet
    assert chart.stats()["ch1"]["count"] == 3001  # 30 s inclusive at 100 Hz in the frozen tail
    chart.resume()
    assert round(chart.read()["channels"]["ch1"][-1][0], 2) == 1800.09
    # Rebinding is a controller handoff, not a data copy.
    chart.bind(history)
    bound = chart.read()
    assert bound["tail"] == 30.0 and round(bound["window"][-1], 2) == 1800.09
    started = time.perf_counter()
    for _ in range(100):
        chart.bind(history)
    bind_ms = (time.perf_counter() - started) * 1000 / 100
    metrics = {"points_per_channel": 180000, "channels": 6, "append_ms": round(append_ms, 1),
               "full_state_envelope_ms": round(full_state_ms, 2),
               "fixed_window_cached_read_ms": round(cached_read_ms, 4),
               "fixed_window_cached_encode_ms": round(cached_encode_ms, 4),
               "cold_stats_30min_ms": round(cold_stats_ms, 2), "warm_stats_ms": round(warm_stats_ms, 4),
               "state_packet_bytes": packet_bytes, "raw_export_10s_ms": round(export_ms, 2),
               "paused_read_encode_ms": round(paused_read_encode_ms, 4),
               "same_source_bind_ms": round(bind_ms, 4)}
    (out / "plot-metrics.json").write_text(json.dumps(metrics, ensure_ascii=False, indent=2), "utf8")
    print("PERFORMANCE " + json.dumps(metrics, ensure_ascii=False))
    assert append_ms < 8000 and cold_stats_ms < 150 and warm_stats_ms < 5
    assert cached_read_ms < 20 and cached_encode_ms < 5 and paused_read_encode_ms < 10
    assert export_ms < 1500 and bind_ms < 10
    return metrics


def run_integration(out):
    from PIL import Image, ImageChops
    from corig.replay import History
    env = {key: value for key, value in os.environ.items() if not key.startswith("CORIG_")}
    env.update(CORIG_DATA=str(out / "data"), CORIG_SCOPE=out.name,
               USERPROFILE=str(out / "user"), LOCALAPPDATA=str(out / "profile"))
    (out / "user").mkdir(parents=True, exist_ok=True)
    (out / "profile").mkdir(parents=True, exist_ok=True)
    exe = kit / "corig.exe"

    def run(*args, check=True):
        process = subprocess.run([str(exe), *map(str, args)], cwd=out, env=env, capture_output=True, timeout=90)
        if check:
            assert process.returncode == 0, (args, process.returncode,
                process.stderr.decode("utf8", "replace")[-1200:], process.stdout.decode("utf8", "replace")[:500])
        return process

    def cli(*args):
        return json.loads(run(*args).stdout)

    def fields(app, *paths):
        return cli("inspect", "--app", app, "--fields", ",".join(paths))["fields"]

    def pause_button(tree):
        # A single ui.plot HistoryChart surface stays flat in its panel namespace.
        return "chart.pause", next(row for row in tree["controls"] if row.get("id") == "chart.pause")

    records = out / "records"
    recorder = History(records)
    for index, stamp in enumerate((0.0, 0.5, 1.0, 1.5, 2.0, 2.5)):
        recorder.append("loaded.csv", stamp, {"A": float(20 + index), "B": float(10 + index)},
                        units={"A": "V", "B": "V"})
    entry = out / "beta10_plot_app.py"
    entry.write_text('''from pathlib import Path
from corig import App, action, ui
from corig.replay import History
from corig.resources.waveform import Waveform
from corig.series import Series
from corig.streams import SampleStream, Samples

live = Series({"A": "V", "B": "V"}, capacity=100)
for index in range(12):
    live.append(index * 0.5, A=float(index), B=float(index * 2))
live.segment("old")
for index in range(12, 16):
    live.append(index * 0.5, A=float(index), B=float(index * 2))
live.segment("new")
loaded = History(Path(__file__).parent / "records").load("loaded.csv")
chart_view = live.view(name="chart", tail=2.0, pixels=400, height=420,
                       labels={"A": "电压"}, colors={"A": "#ff8a80"})
chart = chart_view.device
stream1 = SampleStream(2)
stream2 = SampleStream(2)
wave = Waveform(stream1, window=64, names=["X", "Y"], sample_rate_hz=100)
stream1.publish(Samples(1, 1, tuple((i * 0.1, -i * 0.1) for i in range(30))))
wave.configure(colors={"X": "#00ffff", "Y": "#ff00ff"}, visible=["X", "Y"])

class Control:
    def state(self):
        return {"ready": True}
    @action
    def load_history(self):
        return chart.bind(loaded)
    @action
    def back_live(self):
        return chart.bind(live)
    @action
    def compare(self):
        chart.select("new", "old")
    @action
    def follow(self):
        chart.select()
        return chart.follow(tail=2.0)
    @action
    def append(self):
        live.append(8.0, A=88.0, B=176.0)
        return {"revision": live.revision}
    @action
    def switch_stream(self):
        result = wave.bind(stream2)
        stream2.publish(Samples(1, 1, tuple((1.0 + i * 0.1, 2.0 + i * 0.1) for i in range(30))))
        return result

app = App("Beta10 Plot", theme="dark", theme_switch=False, language="en-US",
          window=ui.window(width=1000, height=720, min_width=420, min_height=320))
app.add("history", live)
app.add("loaded", loaded.history)
app.add("control", Control())
app.show(ui.column(chart_view, wave.view(name="wave", height=220)))
app.run()
''', encoding="utf8")
    info = cli("run", entry, "--hidden")
    app = info["app"]
    try:
        def shot(name, delay=.4, target=None):
            time.sleep(delay)
            info = cli("capture", "--app", target or app, "--output", out / name)
            return Image.open(info["path"]).convert("RGB")

        def salmon(image):
            crop = image.crop((0, 0, image.width, int(image.height * .62)))
            return sum(count for count, pixel in crop.getcolors(crop.width * crop.height)
                       if pixel == (255, 138, 128))

        initial = fields(app, "chart.data.source", "chart.data.selection", "chart.data.paused",
                         "chart.data.tail", "chart.data.window", "chart.data.labels", "wave.source", "wave.names")
        assert initial["chart.data.source"]["kind"] == "series"
        assert initial["chart.data.paused"] is False and initial["chart.data.tail"] == 2.0
        assert round(initial["chart.data.window"][-1], 2) == 7.5
        assert initial["chart.data.labels"] == {"A": "电压"}
        assert initial["wave.source"]["channels"] == 2 and initial["wave.names"] == ["X", "Y"]
        before = shot("plot-before.png")
        assert salmon(before) > 0
        # History.load rebinds the already mounted chart through the public controller; app is not rebuilt.
        cli("call", "--app", app, "control.load_history")
        rebound = fields(app, "chart.data.source", "chart.data.selection", "chart.data.paused",
                         "chart.data.tail", "chart.data.window", "chart.data.labels", "chart.data.colors",
                         "chart.data.channels.A", "chart.data.visible")
        assert rebound["chart.data.source"]["kind"] == "selection"
        assert rebound["chart.data.source"]["id"].startswith("selection-")
        assert rebound["chart.data.selection"]["mode"] == "linked"
        assert rebound["chart.data.selection"]["channels"] == ["A", "B"]
        assert rebound["chart.data.paused"] is False and rebound["chart.data.tail"] is None
        assert rebound["chart.data.window"] == [None, None]
        assert rebound["chart.data.labels"] == {"A": "电压"} and rebound["chart.data.colors"] == {"A": "#ff8a80"}
        assert [row[1] for row in rebound["chart.data.channels.A"]] == [20.0, 21.0, 22.0, 23.0, 24.0, 25.0]
        assert rebound["chart.data.visible"] == ["A", "B"]
        after = shot("plot-loaded.png")
        assert ImageChops.difference(before, after).getbbox() is not None
        assert salmon(after) > 0
        # Standalone live history compares frozen layers; pause freezes observation and appends continue.
        cli("call", "--app", app, "control.back_live")
        cli("call", "--app", app, "control.compare")
        compared = fields(app, "chart.data.selected", "chart.data.baseline", "chart.data.reference.A",
                          "chart.data.channels.A", "chart.data.selection")
        assert compared["chart.data.selected"] == "new" and compared["chart.data.baseline"] == "old"
        assert len(compared["chart.data.reference.A"]) == 12 and len(compared["chart.data.channels.A"]) == 16
        assert compared["chart.data.selection"]["selected"] == "new"
        stats_result = cli("call", "--app", app, "chart.stats")
        assert stats_result["result"]["A"]["count"] == 16 and stats_result["result"]["B"]["count"] == 16
        compared_shot = shot("plot-compared.png")
        assert ImageChops.difference(after, compared_shot).getbbox() is not None
        cli("call", "--app", app, "control.follow")
        tailed = fields(app, "chart.data.tail", "chart.data.window", "chart.data.selected", "chart.data.baseline")
        assert tailed["chart.data.tail"] == 2.0 and round(tailed["chart.data.window"][-1], 2) == 7.5
        assert tailed["chart.data.selected"] is None and tailed["chart.data.baseline"] is None
        cli("call", "--app", app, "chart.pause", "enabled=true")
        cli("call", "--app", app, "control.append")
        paused = fields(app, "chart.data.paused", "chart.data.following", "chart.data.window",
                        "chart.data.snapshot")
        assert paused["chart.data.paused"] is True and paused["chart.data.following"] is False
        assert round(paused["chart.data.window"][-1], 2) == 7.5
        assert round(paused["chart.data.snapshot"]["window"][-1], 2) == 7.5
        frozen_csv = out / "paused-cli.csv"
        cli("call", "--app", app, "chart.export", f"path={frozen_csv}")
        frozen_rows = read_csv(frozen_csv)
        assert {row[0] for row in frozen_rows} == {"A", "B"} and len(frozen_rows) == 10
        assert max(float(row[1]) for row in frozen_rows) <= 7.5
        time.sleep(.3)
        tree = cli("ui", "tree", "--app", app)
        pause_id, pause_control = pause_button(tree)
        assert pause_control["label"] == "▶" and pause_control["operable"] is True
        cli("call", "--app", app, "chart.resume")
        resumed = fields(app, "chart.data.paused", "chart.data.window")
        assert resumed["chart.data.paused"] is False and round(resumed["chart.data.window"][-1], 2) == 8.0
        time.sleep(.3)
        tree = cli("ui", "tree", "--app", app)
        assert pause_button(tree)[1]["label"] == "Ⅱ"
        # Clicking the real panel iframe control round-trips through the same server pause action.
        cli("ui", "click", pause_id, "--app", app)
        time.sleep(.3)
        assert fields(app, "chart.data.paused")["chart.data.paused"] is True
        tree = cli("ui", "tree", "--app", app)
        assert pause_button(tree)[1]["label"] == "▶"
        cli("ui", "click", pause_id, "--app", app)
        time.sleep(.3)
        assert fields(app, "chart.data.paused")["chart.data.paused"] is False
        cli("call", "--app", app, "chart.zoom", "start=2.0", "end=2.0")
        point = fields(app, "chart.data.window", "chart.data.paused", "chart.data.channels.A")
        assert point["chart.data.window"] == [2.0, 2.0] and len(point["chart.data.channels.A"]) == 1
        # Waveform source switch keeps channel configuration and redraws the actual Web canvas.
        cli("call", "--app", app, "control.switch_stream")
        wave_after = fields(app, "wave.source", "wave.names", "wave.colors", "wave.visible",
                            "wave.window", "wave.received", "wave.latest", "wave.paused")
        assert wave_after["wave.source"]["id"] != initial["wave.source"]["id"]
        assert wave_after["wave.names"] == ["X", "Y"] and wave_after["wave.colors"] == {"X": "#00ffff", "Y": "#ff00ff"}
        assert wave_after["wave.visible"] == ["X", "Y"] and wave_after["wave.window"] == 64
        assert wave_after["wave.received"] == 60 and [round(v, 6) for v in wave_after["wave.latest"]] == [3.9, 4.9]
        assert wave_after["wave.paused"] is False
        wave_before_shot = shot("wave-bound-before.png", .3)
        cli("call", "--app", app, "wave.configure", 'colors={"X":"#ffff00"}', 'visible=["X"]')
        wave_shot = shot("wave-bound.png", .4)
        assert wave_shot.width > 900 and wave_shot.height > 600
        assert ImageChops.difference(wave_before_shot, wave_shot).getbbox() is not None
        state = fields(app, "wave.colors", "wave.visible", "wave.source")
        assert state["wave.colors"] == {"X": "#ffff00", "Y": "#ff00ff"} and state["wave.visible"] == ["X"], state
        assert state["wave.source"]["id"] == wave_after["wave.source"]["id"]
        # Persist a compact integration receipt in the evidence directory.
        (out / "plot-integration.json").write_text(json.dumps({
            "app": app, "initial_source": initial["chart.data.source"], "loaded_source": rebound["chart.data.source"],
            "compared_rows": len(compared["chart.data.channels.A"]), "wave_source": wave_after["wave.source"],
            "screenshots": ["plot-before.png", "plot-loaded.png", "plot-compared.png", "wave-bound.png"],
        }, ensure_ascii=False, indent=2), "utf8")
    finally:
        run("stop", "--app", app)

    # M-F1: default HistoryCharts fill workspace grid cells at every representative viewport.
    layout_entry = out / "plot_layout_app.py"
    layout_entry.write_text('''from corig import App, ui
from corig.series import Series
power = Series({"voltage": "V", "current": "A"}, capacity=1000)
thermal = Series({"temperature": "°C", "setpoint": "°C"}, capacity=1000)
for index in range(100):
    power.append(index * .1, voltage=220 + index * .01, current=1.5 + index * .001)
    thermal.append(index * .1, temperature=38 + index * .02, setpoint=40.0)
work = ui.workspace(
    toolbar=ui.toolbar(ui.button("开始", name="start")),
    left=ui.section("参数", ui.value("值", value="", name="lv")),
    center=ui.grid(ui.section("功率趋势", ui.plot(power, name="power_trend", tail=5.0)),
                   ui.section("温度趋势", ui.plot(thermal, name="thermal_trend", tail=5.0)),
                   columns=2, min_column_width=260),
    right=ui.section("日志", ui.value("日志", value="line", name="rv")),
    left_width=250, right_width=280)
app = App("Layout", theme="dark", language="zh-CN", window=ui.window(width=1280, height=720, min_width=320, min_height=200))
app.show(ui.workbench(metrics=[ui.value("母线电压", value="220", unit="V"), ui.value("电流", value="1.5", unit="A"),
                        ui.value("温度", value="38", unit="°C"), ui.value("目标", value="40", unit="°C")],
                      workspace=work, statusbar=ui.statusbar(ui.value("运行状态", value="待机", name="run_state"))))
app.run()
''', encoding="utf8")
    layout_app = cli("run", layout_entry, "--hidden")["app"]
    try:
        layout_rects = {}
        for size in ("960x540", "1010x623", "1280x720", "1440x900", "1920x1080"):
            time.sleep(.35)
            layout_tree = cli("ui", "tree", "--app", layout_app, "--size", size)
            controls_by_id = {row["id"]: row for row in layout_tree["controls"]}
            for channel_name in ("power_trend", "thermal_trend"):
                rect = controls_by_id[channel_name]["rect"]
                status_rect = controls_by_id["run_state"]["rect"]
                available = status_rect[1] - rect[1] - 24
                assert available > 120 and rect[3] >= available * .55, (size, channel_name, rect, available)
                layout_rects[f"{size}:{channel_name}"] = {"rect": rect, "available": available}
            if size in ("960x540", "1280x720", "1920x1080"):
                cli("capture", "--app", layout_app, "--size", size,
                    "--output", out / f"plot-grid-{size}.png")
        (out / "plot-layout.json").write_text(json.dumps(layout_rects, ensure_ascii=False, indent=2), "utf8")
    finally:
        run("stop", "--app", layout_app)
    # M-OBS1: @tr markers in HistoryChart labels resolve through server locale and follow language switches.
    tr_project = out / "plot_tr_project"
    (tr_project / "locales").mkdir(parents=True, exist_ok=True)
    (tr_project / "locales" / "zh-CN.toml").write_text('title = "电压监测"\nvoltage = "母线电压"\n', "utf8")
    (tr_project / "locales" / "en-US.toml").write_text('title = "Voltage monitor"\nvoltage = "Bus voltage"\n', "utf8")
    (tr_project / "main.py").write_text('''from corig import App, tr, ui
from corig.series import Series
history = Series({"V": "V"}, capacity=100)
for index in range(40):
    history.append(index * .1, V=220 + index * .05)
view = ui.plot(history, name="voltage_plot", labels={"V": tr("voltage", owner="app")}, height=320)
app = App(tr("title", owner="app"), theme="dark", language="zh-CN", window=ui.window(width=900, height=500, min_width=320, min_height=200))
app.show(ui.column(view))
app.run()
''', encoding="utf8")
    tr_app = cli("run", tr_project, "--hidden")["app"]
    try:
        translated = fields(tr_app, "voltage_plot.data.labels.V")["voltage_plot.data.labels.V"]
        assert translated == "母线电压", translated
        tr_before = shot("plot-tr-zh.png", target=tr_app)
        cli("language", "set", "en-US", "--app", tr_app)
        time.sleep(.5)
        english = fields(tr_app, "voltage_plot.data.labels.V")["voltage_plot.data.labels.V"]
        assert english == "Bus voltage", english
        tr_after = shot("plot-tr-en.png", target=tr_app)
        assert ImageChops.difference(tr_before, tr_after).getbbox() is not None
    finally:
        run("stop", "--app", tr_app)

def main():
    from evidence import workspace
    out = workspace()
    checks = {}
    checks["lifecycle_and_edges"] = unit_lifecycle_and_edges(out) or "passed"
    checks["linked_selection"] = unit_linked_selection(out) or "passed"
    checks["waveform_binding"] = unit_waveform_binding() or "passed"
    checks["waveform_stale_callback"] = unit_waveform_stale_callback() or "passed"
    checks["frame_cache_and_tr"] = unit_frame_cache_and_tr() or "passed"
    checks["waveform_immediate_subscribe"] = unit_waveform_immediate_subscribe() or "passed"
    performance(out)
    if kit is not None:
        run_integration(out)
        checks["integration"] = "passed"
    print("PLOT CHECKS " + json.dumps(checks, ensure_ascii=False))


if __name__ == "__main__":
    main()
