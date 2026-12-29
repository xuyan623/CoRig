"""30 seconds of actual browser drawing with an independent continuous CSV recorder."""
import csv
import json
import math
from pathlib import Path
import time

import win32api
import win32con
import win32process

from beta10_b12_layout import ENV, OUT, cli, record, stop, write_project
from browser_handoff import browser, open_browser


def costs(handle):
    ticks = win32process.GetProcessTimes(handle)
    memory = win32process.GetProcessMemoryInfo(handle)
    return (ticks["KernelTime"] + ticks["UserTime"]) / 1e7, memory["WorkingSetSize"] / 1048576


def distribution(values):
    values = sorted(values)
    return {f"p{p}": round(values[math.ceil(len(values)*p/100)-1], 3) for p in (50, 95, 99, 100)}


def check_recording(samples):
    deadline = time.monotonic() + 8
    while not (OUT / "producer.json").exists() and time.monotonic() < deadline:
        time.sleep(.05)
    producer = json.loads((OUT / "producer.json").read_text("utf8"))
    assert producer["written"] == producer["produced"] and not producer["dropped"], producer
    assert not producer["pending"] and not producer["error"], producer
    markers = {}
    with (OUT / "record.csv").open(newline="", encoding="utf8") as f:
        rows = csv.reader(f)
        assert len(next(rows)) == 18
        for number, row in enumerate(rows, 1):
            assert len(row) == 18 and int(row[0]) == number, number
            if number % 50 == 0:
                markers[number] = int(row[1])
    assert number == producer["produced"], (number, producer)
    first, last = samples[0]["end"], samples[-1]["end"]
    assert all(s["end"] in markers for s in samples)
    return {"recorded":number, "peakPending":producer["peak_pending"], "dropped":producer["dropped"],
            "samplesPerSecond":round((last-first)*1e9/(markers[last]-markers[first]),2)}


def main():
    ENV["HANDOFF_RECORD"] = str(OUT)
    project = write_project("waveform", (Path(__file__).parent / "fixtures/handoff/main.py").read_text("utf8"))
    with browser() as (origin, port):
        before = cli("run", "--hidden", "--managed", str(project))[1]
        app = before["app"]
        try:
            cli("ui", "set", "ch1_name", "fromDesktop", "--app", app)
            proc = win32api.OpenProcess(win32con.PROCESS_QUERY_INFORMATION, False, before["pid"])
            try:
                start = time.monotonic()
                cpu, rss = costs(proc)
                report = open_browser(app, origin, port, seconds=30)
                end_cpu, end_rss = costs(proc)
                elapsed = time.monotonic() - start
            finally:
                proc.Close()
            assert cli("inspect", "--app", app, "--full")[1]["resources"]["ch1_name"]["value"] == "fromBrowser"
        finally:
            stop(app)
    samples = report.pop("samples")
    record("frames.json", samples)
    record_data = check_recording(samples)
    pairs = list(zip(samples, samples[1:]))
    assert all(a["version"] < b["version"] and a["end"] < b["end"] for a,b in pairs)
    assert all(s["bytes"] == 8+16*1024*4 for s in samples)
    duration = (samples[-1]["now"]-samples[0]["now"])/1000
    assert duration >= 30, duration
    summary = dict(report, **record_data, activeSeconds=duration, effectiveFps=round(len(pairs)/duration,2),
                   intervalMs=distribution([b["now"]-a["now"] for a,b in pairs]),
                   ageMs=distribution([s["now"]-s["stamp"] for s in samples]),
                   workerCpuOneCorePct=round((end_cpu-cpu)*100/elapsed,2),
                   workerStartEndMiB=[round(rss,2),round(end_rss,2)])
    record("summary.json", summary)
    print(summary)


if __name__ == "__main__":
    main()
