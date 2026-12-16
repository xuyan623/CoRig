"""Restore, move and exercise a portable toolkit and its product through real executables."""
import csv
import json
import math
import os
from pathlib import Path
import shutil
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
out = workspace()
kit = out / "Kit \u5f00\u53d1"
product = out / "Monitor \u4ea4\u4ed8"
env = {k: v for k, v in os.environ.items()
       if not k.upper().startswith(("PYTHON", "CONDA", "CORIG_", "VIRTUAL_ENV"))}
env.update(PATH=str(Path(os.environ["SystemRoot"]) / "System32"),
           PYTHONHOME=str(out / "missing"), PYTHONPATH=str(out / "missing"),
           LOCALAPPDATA=str(out / "builder"), PIP_NO_INDEX="1")
events = []
app = ""


def cli(folder: Path, *args, error: str = ""):
    """Keep the working directory outside both the kit and application."""
    command = [folder / "corig.exe", *args]
    if args and args[0] in ("status","call","capture"):
        command.append("--full")
    if app:
        command.extend(["--app", app])
    start = time.monotonic()
    proc = subprocess.run(command, cwd=out, capture_output=True, timeout=40, env=env)
    events.append(dict(command=list(map(str, command)), code=proc.returncode,
                       seconds=round(time.monotonic()-start, 3), error=proc.stderr.decode()))
    if error:
        assert proc.returncode and error in events[-1]["error"], events[-1]
        return
    assert not proc.returncode, events[-1]
    info = json.loads(proc.stdout)
    if isinstance(info, dict) and "app" in info and "resources" in info:
        for state in info["resources"].values():
            state.pop("rx_hex", None)
            state.pop("tx_hex", None)
    events[-1]["result"] = info
    return info


def check_build() -> None:
    subprocess.run([sys.executable, "-B", root / "sdk/release.py", kit], check=True, cwd=out)
    assert {"waveform","serial","console","curves"} <= {r["id"] for r in cli(kit,"search","--limit","0")}
    source = root / "tests/scenarios/scope.py"
    staged = out / "locked"
    cli(kit, "bundle", source, "--output", staged)
    # Prove the snapshot can be published after the original copy has disappeared.
    (kit / "resources").rename(kit / "resources-backup")
    built = cli(kit, "build", staged / "main.py", "--output", out / "delivery")
    assert "pyserial==3.5" in built["packages"] and "serial" in built["resources"]
    (out / "delivery").rename(product)
    cli(kit, "build", source, "--output", product, error="new output")
    bad = out / "bad.py"
    bad.write_text("import missing_application_library\n", encoding="utf8")
    cli(kit, "build", bad, "--output", out / "bad", error="missing_application_library")
    assert not (out / "bad").exists()
    (kit / "runtime/pyserial-LICENSE.txt").write_text("changed", encoding="utf8")
    cli(kit, "build", source, "--output", out / "bad", error="checksum mismatch")
    # Ensure even the full kit is unavailable at the old location for the run.
    kit.rename(out / "retired")
    env["LOCALAPPDATA"] = str(out / "recipient")


def launch(*args) -> dict:
    global app
    info = cli(product, *args)
    app = info["app"]
    process = win32api.OpenProcess(win32con.PROCESS_QUERY_INFORMATION | win32con.PROCESS_VM_READ,
                                   False, info["pid"])
    try:
        actual = Path(win32process.GetModuleFileNameEx(process, 0))
        events[-1]["worker"] = str(actual)
        assert actual.samefile(product / "runtime/python.exe")
    finally:
        process.Close()
    return info


def stop() -> None:
    global app
    cli(product, "stop")
    app = ""


def capture(name: str) -> Image.Image:
    info = cli(product, "capture", "--output", out / (name + ".png"))
    assert not info["visible"] and info["shows"] == info["activations"] == 0
    with Image.open(info["path"]) as image:
        return image.convert("RGB")


def check_scope() -> None:
    """Use a driver-identified virtual pair, including the packaged pySerial extension."""
    port, other = pairs(1)[0]
    assert not launch("--hidden")["visible"]
    cli(product, "call", "port.open", "port="+port, "baudrate=921600")
    cli(product, "call", "wave.zoom", "window=256")
    cli(product, "call", "save")
    before = capture("empty")
    frame = struct.Struct("<6f")
    block = b"".join(frame.pack(*(5-i*2+math.sin(k*(i+1)/16) for i in range(6)))
                     for k in range(512))
    path = out / "record.csv"
    cli(product, "call", "record.start", "path="+str(path))
    with serial.Serial(other, 921600, timeout=2, write_timeout=2) as peer:
        assert peer.write(block) == len(block)
        for _ in range(10):
            state = cli(product, "status")["resources"]
            if state["record"]["written"] == 512:
                break
        assert state["wave"]["latest"] == list(frame.unpack(block[-frame.size:]))
    log = cli(product, "call", "record.stop")["resources"]["record"]
    assert log["written"] == 512 and log["dropped"] == log["pending"] == 0
    with path.open(newline="") as file:
        rows = list(csv.reader(file))[1:]
        assert b"".join(frame.pack(*map(float, row[2:])) for row in rows) == block
    after = capture("scope")
    w, h = after.size
    # Match the actual full-height plot, excluding its legend, toolbar and status bands.
    region = (int(w*.12), int(h*.16), int(w*.76), int(h*.85))
    assert ImageChops.difference(before.crop(region), after.crop(region)).getbbox()
    colors = {rgb: n for n, rgb in after.crop(region).getcolors(w*h)}
    for color in ("52e1c4", "ffbb64", "80b0ff", "f588ad", "bb9ffa", "c6e66a"):
        assert colors.get(tuple(bytes.fromhex(color)), 0) > 40, color
    stop()
    # A no-argument launch must open the packaged entry without asking for a script.
    desktop = launch()
    restored = cli(product, "status")["resources"]
    assert desktop["visible"] and restored["wave"]["window"] == 256
    assert restored["port"]["port"] == port and not restored["port"]["connected"]
    stop()
    assert cli(product, "list") == []
    with serial.Serial(port, 921600) as released:
        assert released.is_open
    (product / "app/corig.lock").rename(product / "app/removed.lock")
    cli(product, "--hidden", error="app/corig.lock")
    (product / "app/removed.lock").rename(product / "app/corig.lock")


passed = False
try:
    check_build()
    check_scope()
    passed = True
finally:
    if app:
        stop()
    (out / "report.json").write_text(json.dumps(dict(passed=passed, events=events), indent=2),
                                     encoding="utf8")
print("Portable Windows integration passed.")
