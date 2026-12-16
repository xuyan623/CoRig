"""Measure the public serial-to-CSV path while rendering and controlling the live scope."""
from concurrent.futures import ThreadPoolExecutor
import csv
import json
import math
import os
from pathlib import Path
from statistics import median
import struct
import subprocess
import sys
from evidence import workspace
import time

from PIL import Image, ImageChops
import serial
import win32api
import win32con
import win32process

from virtual_ports import pairs

root = Path(__file__).resolve().parents[1]
exe = Path(sys.argv[1]).resolve()
entry = root / "tests/scenarios/scope.py"
out = workspace()
# Keep user preferences and running application discovery out of this test.
environment = dict(os.environ, LOCALAPPDATA=str(out / "profile"))
events = []
app = ""
row = struct.Struct("<6f")
clock = time.perf_counter_ns


def cli(*args, error=""):
    global app
    command = [exe, *args]
    if args[0] in ("run", "status", "call", "capture"):
        command.append("--full")
    if app:
        command.extend(["--app", app])
    proc = subprocess.run(command, env=environment, capture_output=True, timeout=40)
    events.append(dict(args=list(map(str, command[1:])), code=proc.returncode, error=proc.stderr.decode()))
    if error:
        assert proc.returncode and error in proc.stderr.decode(), events[-1]
        return
    assert not proc.returncode, events[-1]
    info = json.loads(proc.stdout)
    if args[0] == "run":
        app = info["app"]
    if args[0] == "stop":
        app = ""
    state = info.get("resources", {})
    if state:
        # Avoid duplicating serial byte histories for every status query.
        state["port"].pop("rx_hex")
        state["port"].pop("tx_hex")
    events[-1]["info"] = info
    return info


def capture(name):
    info = cli("capture", "--output", out / (name + ".png"))
    assert not info["visible"] and info["shows"] == info["activations"] == 0
    with Image.open(info["path"]) as image:
        image = image.convert("RGB")
    return info["resources"], image


def wait_for(resource, key, expected):
    for _ in range(8):
        state = cli("status")["resources"]
        if state[resource][key] == expected:
            return state
        time.sleep(.05)
    raise AssertionError((resource, key, expected, state))


def signal(index):
    # Distinct phases and offsets make channel swaps visible in both CSV and pixels.
    return row.pack(*(5-2*i + .72*math.sin(index*(i+2)*math.pi/240 + i)
                      for i in range(6)))


def costs(handles):
    metrics = {}
    for label, handle in handles.items():
        ticks = win32process.GetProcessTimes(handle)
        memory = win32process.GetProcessMemoryInfo(handle)
        metrics[label] = ((ticks["KernelTime"] + ticks["UserTime"]) / 1e7,
                          memory["PeakWorkingSetSize"] / 1048576)
    return metrics


def press(hwnd, name):
    """Use Windows accessibility to invoke the actual WebView control."""
    script = """
    $ErrorActionPreference = 'Stop'
    Add-Type -AssemblyName UIAutomationClient
    $root=[System.Windows.Automation.AutomationElement]::FromHandle([intptr]HWND)
    $condition=[System.Windows.Automation.PropertyCondition]::new(
        [System.Windows.Automation.AutomationElement]::NameProperty, 'BUTTON')
    $button=$root.FindFirst([System.Windows.Automation.TreeScope]::Descendants,$condition)
    $toggle=$null
    if ($button.TryGetCurrentPattern([System.Windows.Automation.TogglePattern]::Pattern,[ref]$toggle)) {
        $toggle.Toggle()
    } else {
        $button.GetCurrentPattern([System.Windows.Automation.InvokePattern]::Pattern).Invoke()
    }
    """
    subprocess.run(["pwsh", "-NoProfile", "-Command",
                    script.replace("HWND", str(hwnd)).replace("BUTTON", name)],
                   timeout=15, check=True)
    events.append(dict(button=name))


def overload():
    """Drive the real CSV writer faster than disk; verify conservation and order."""
    sys.path.insert(0, str(root / "sdk"))
    from corig.resources.recorder import Recorder
    from corig.streams import Samples, SampleStream

    source = SampleStream(1)
    recorder = Recorder(source)
    path = out / "overload.csv"
    recorder.start(str(path))
    try:
        for index in range(1, 20001):
            source.publish(Samples(index, clock(), ((float(index),),)))
    finally:
        recorder.close()
    state = recorder.state()
    with path.open() as file:
        records = list(csv.DictReader(file))
    ids = [int(r["frame"]) for r in records]
    assert ids == sorted(set(ids)) and all(int(r["frame"]) == float(r["ch1"]) for r in records)
    assert len(ids) == state["written"] and len(ids)+state["dropped"] == 20000
    assert not state["error"] and state["pending"] == 0
    events.append(dict(overload=state))


def verify():
    (port, other), = pairs(1)
    events.append(dict(pair=[port, other]))
    with serial.Serial(other, 921600, write_timeout=2) as peer:
        info = cli("run", entry, "--hidden")
        handles = {key: win32api.OpenProcess(win32con.PROCESS_QUERY_INFORMATION, False, info[key])
                   for key in ("pid", "host")}
        cli("call", "port.open", "port=" + port, "baudrate=921600")
        cli("call", "wave.zoom", "window=0", error="Window must")
        cli("call", "wave.zoom", "window=1024")
        cli("call", "save")
        cli("call", "record.start", "path=" + str(out / "first.csv"))
        _, empty = capture("empty")
        # Deliberately split the first frame, then combine the rest of the block.
        block = b"".join(signal(i) for i in range(1024))
        peer.write(block[:7])
        partial = wait_for("decoder", "partial_bytes", 7)
        assert partial["decoder"]["frames"] == partial["record"]["written"] == 0
        peer.write(block[7:])
        wait_for("record", "written", 1024)
        state, full = capture("six-channels")
        assert state["wave"]["last"] == 1024 and state["wave"]["latest"] == list(row.unpack(signal(1023)))
        assert state["decoder"]["partial_bytes"] == 0
        # Verify all six distinct stroke colors across the plot, excluding legend and controls.
        w, h = full.size
        region = (int(w*.12), int(h*.16), int(w*.76), int(h*.85))
        chart = full.crop(region)
        assert ImageChops.difference(chart, empty.crop(region)).getbbox()
        colors = {rgb: n for n, rgb in chart.getcolors(w*h)}
        for color in ("52e1c4", "ffbb64", "80b0ff", "f588ad", "bb9ffa", "c6e66a"):
            assert colors.get(tuple(bytes.fromhex(color)), 0) > 40, color

        cli("call", "wave.pause")
        peer.write(signal(1024) + b"12345")
        state = wait_for("record", "written", 1025)
        assert state["wave"]["last"] == 1024 and state["wave"]["received"] == 1025
        _, frozen = capture("paused")
        assert not ImageChops.difference(chart, frozen.crop(region)).getbbox()
        cli("call", "port.close")
        state = cli("call", "record.stop")["resources"]
        assert state["decoder"]["discarded_bytes"] == 5 and state["record"]["pending"] == 0
        cli("call", "record.start", "path=" + str(out / "first.csv"), error="File exists")
        cli("call", "port.open")
        cli("call", "wave.resume")
        peer.write(signal(1025))
        state = wait_for("wave", "last", 1026)
        assert state["wave"]["latest"] == list(row.unpack(signal(1025)))
        assert state["decoder"]["partial_bytes"] == 0
        with (out / "first.csv").open() as file:
            rows = list(csv.reader(file))
            assert len(rows) == 1026
            for i, values in enumerate(rows[1:]):
                assert row.pack(*map(float, values[2:])) == signal(i)

        cli("call", "record.start", "path=" + str(out / "paced.csv"))
        cli("call", "wave.zoom", "window=512")
        count = 8000
        samples = b"".join(signal(i) for i in range(count))
        (out / "input.bin").write_bytes(samples)
        sent = []
        before = costs(handles)
        start = clock()

        def transmit():
            for i in range(0, count, 10):
                delay = (start + i*1_000_000 - clock()) / 1e9
                if delay > 0:
                    time.sleep(delay)
                sent.extend([clock()]*10)
                payload = samples[i*row.size:(i+10)*row.size]
                assert peer.write(payload) == len(payload)
            return clock()

        with ThreadPoolExecutor(max_workers=1) as pool:
            task = pool.submit(transmit)
            time.sleep(1)
            first, image = capture("live")
            time.sleep(1)
            second, image2 = capture("live-updated")
            assert 0 < first["record"]["written"] < second["record"]["written"] < count
            # The six traces repeat every 480 samples. Compare distinct phases even if
            # two capture calls happen to land an exact number of periods apart.
            if (second["wave"]["last"]-first["wave"]["last"])%480==0:
                time.sleep(.113)
                second,image2=capture("live-next-phase")
            assert ImageChops.difference(image.crop(region), image2.crop(region)).getbbox()
            finish = task.result(timeout=20)
        state = wait_for("record", "written", count)
        duration = (clock()-start) / 1e9
        after = costs(handles)
        for handle in handles.values():
            handle.Close()
        assert state["decoder"]["frames"] == state["wave"]["received"] == 1026 + count
        assert state["wave"]["latest"] == list(row.unpack(signal(count-1)))
        assert state["record"]["dropped"] == state["record"]["pending"] == 0
        cli("call", "wave.zoom", "window=4096")
        largest, _ = capture("full-window")
        assert largest["wave"]["displayed"] == 4096
        # App shutdown must drain and close the file even without an explicit recording stop.
        cli("stop")
        with serial.Serial(port, 921600):
            pass
        with (out / "paced.csv").open() as file:
            rows = list(csv.reader(file))
        assert rows[0] == ["frame", "received_ns", "ch1", "ch2", "ch3", "ch4", "ch5", "ch6"]
        assert len(rows) == count+1
        latencies = []
        for i, values in enumerate(rows[1:]):
            assert int(values[0]) == 1027+i
            assert row.pack(*map(float, values[2:])) == signal(i), i
            latencies.append((int(values[1])-sent[i])/1e6)
        assert min(latencies) >= 0
        metrics = dict(frames=count, rate_hz=round(count*1e9/(finish-start), 2),
                       median_read_ms=round(median(latencies), 3),
                       p99_read_ms=round(sorted(latencies)[int(.99*count)], 3),
                       max_read_ms=round(max(latencies), 3), recording=state["record"],
                       measurement_seconds=round(duration, 3))
        for key, label in (("pid","worker"), ("host","host")):
            metrics[label] = dict(cpu_core_percent=round((after[key][0]-before[key][0])*100/duration, 2),
                                  peak_working_set_mib=round(after[key][1], 2))
        events.append(dict(metrics=metrics))
        print(metrics, flush=True)

        reopened = cli("run", entry)
        restored = reopened["resources"]
        assert restored["port"]["port"] == port and restored["port"]["baudrate"] == 921600
        assert restored["wave"]["window"] == 1024 and not restored["port"]["connected"]
        assert not restored["record"]["recording"] and not restored["decoder"]["frames"]
        hwnd = reopened["hwnd"]
        press(hwnd, "Connect")
        wait_for("port", "connected", True)
        press(hwnd, "Save settings")
        press(hwnd, "Record CSV")
        started = wait_for("record", "recording", True)
        peer.write(signal(0))
        wait_for("wave", "last", 1)
        press(hwnd, "Hold display")
        wait_for("wave", "paused", True)
        peer.write(signal(1))
        frozen = wait_for("record", "written", 2)
        assert frozen["wave"]["last"] == 1
        press(hwnd, "Resume")
        wait_for("wave", "last", 2)
        press(hwnd, "Stop recording")
        wait_for("record", "recording", False)
        with Path(started["record"]["path"]).open() as file:
            assert len(list(csv.reader(file))) == 3
        press(hwnd, "Disconnect")
        wait_for("port", "connected", False)
        cli("stop")


if __name__ == "__main__":
    try:
        # Accessibility actions below use the English names, independent of Windows locale.
        cli("language", "set", "en-US")
        overload()
        verify()
        events.append({"passed": True})
        print("Scope integration passed")
    finally:
        if app:
            subprocess.run([exe, "stop", "--app", app], env=environment, capture_output=True, timeout=20)
        (out/"report.json").write_text(json.dumps(events, indent=2), encoding="utf8")
