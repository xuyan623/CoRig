"""End-to-end checks using only the built product and public Windows APIs."""
import ctypes
from concurrent.futures import ThreadPoolExecutor
import json
import os
from pathlib import Path
import subprocess
import sys
from evidence import workspace
import time

from PIL import Image, ImageChops
import win32api
import win32con as wc
import win32event
import win32gui as gui
import win32process

exe = Path(sys.argv[1]).resolve()
root = Path(__file__).resolve().parents[1]
example = root / "tests/scenarios/hello.py"
out = workspace()
os.environ["LOCALAPPDATA"] = str(out/"profile")
events = []
owned = {}

def cli(*args, error=None):
    result = subprocess.run([exe, *args], capture_output=True, timeout=40)
    events.append(dict(args=list(map(str, args)), code=result.returncode,
                       stdout=result.stdout.decode(), stderr=result.stderr.decode()))
    if error:
        assert result.returncode and error in result.stderr.decode(), events[-1]
        return
    assert result.returncode == 0 and not result.stderr, events[-1]
    return json.loads(result.stdout)


def run(path=example, hidden=True):
    info = cli("run", path, *(["--hidden"] if hidden else []))
    owned[info["app"]] = info
    info["handles"] = [win32api.OpenProcess(wc.SYNCHRONIZE | wc.PROCESS_QUERY_INFORMATION,
                                            False, info[key]) for key in ("pid", "host")]
    return info


def stopped(app, normal=True):
    for handle in app["handles"]:
        assert win32event.WaitForSingleObject(handle, 6000) == 0
        if normal:
            assert win32process.GetExitCodeProcess(handle) == 0
        handle.Close()
    owned.pop(app["app"])


def snap(app, label, value):
    """Check real window state and focus before and after every internal capture."""
    hwnd = app["hwnd"]
    def state():
        return [gui.IsWindowVisible(hwnd), gui.IsIconic(hwnd), gui.GetForegroundWindow()]
    previous = cli("status", "--app", app["app"])
    before = state()
    path = out / (label + ".png")
    info = cli("capture", "--app", app["app"], "--view", "dashboard", "--output", path)
    after = state()
    current = cli("status", "--app", app["app"])
    for key in ("shows", "activations"):
        assert previous[key] == info[key] == current[key], (key, previous, info, current)
    events.append(dict(capture=label, before=before, after=after))
    # Other applications may exchange focus during a capture. The target must
    # never take it, become visible, or change its minimized state.
    assert before[:2] == after[:2], events[-1]
    assert before[2] == after[2] or after[2] != hwnd, events[-1]
    assert info["value"] == str(value) and info["pid"] == app["pid"]
    assert before[:2] == [info["visible"], info["minimized"]]
    if not app["visible"]:
        assert info["shows"] == info["activations"] == 0
    with Image.open(path) as image:
        assert image.size == (info["width"], info["height"])
        rgb = image.convert("RGB")
        assert rgb.getcolors(100) is None
        return rgb


def invoke_button(hwnd):
    """Exercise a real Web button through Windows accessibility."""
    script = r"""
    $ErrorActionPreference='Stop'
    Add-Type -AssemblyName UIAutomationClient
    $root=[System.Windows.Automation.AutomationElement]::FromHandle([intptr]HWND)
    $condition=[System.Windows.Automation.PropertyCondition]::new(
        [System.Windows.Automation.AutomationElement]::NameProperty,'Add one')
    $button=$root.FindFirst([System.Windows.Automation.TreeScope]::Descendants,$condition)
    $button.GetCurrentPattern([System.Windows.Automation.InvokePattern]::Pattern).Invoke()
    """
    subprocess.run(["pwsh", "-NoProfile", "-Command", script.replace("HWND", str(hwnd))],
                   check=True, timeout=15)


def verify():
    # Match the native surface's DPI context for the occlusion check.
    ctypes.windll.user32.SetThreadDpiAwarenessContext(ctypes.c_void_p(-4))
    # Both shells must wait, preserve streams, and propagate usage errors.
    for shell in (["cmd.exe", "/d", "/c", "build\\host\\Release\\corig.exe invalid"],
                  ["pwsh", "-NoProfile", "-Command",
                   "& .\\build\\host\\Release\\corig.exe invalid | Out-Host; exit $LASTEXITCODE"]):
        result = subprocess.run(shell, cwd=root, capture_output=True, timeout=10)
        assert result.returncode == 2 and b"invalid choice" in result.stderr, result
        events.append(dict(shell=shell[0], exit=result.returncode))
    focus = gui.GetForegroundWindow()
    cli("language", "set", "en-US")
    hidden = run()
    assert not hidden["visible"] and not hidden["shows"]
    first = snap(hidden, "hidden-0", 0)
    # Full calls pass through observation after exactly one mutation.
    receipt = cli("call", "increment", "--full", "--app", hidden["app"])
    assert receipt["value"] == "1" and receipt["app"] == hidden["app"], receipt
    second = snap(hidden, "hidden-1", 1)
    assert focus != hidden["hwnd"] and gui.GetForegroundWindow() != hidden["hwnd"]
    diff = ImageChops.difference(first, second)
    w, h = first.size
    assert diff.crop((0, 0, w//2, h)).getbbox() and diff.crop((w//2, 0, w, h)).getbbox()
    cli("call", "missing", "--app", hidden["app"], error="Unknown action")
    cli("capture", "--app", hidden["app"], "--view", "missing", "--output",
        out / "missing.png", error="No matching view")
    desktop = run(hidden=False)
    hwnd = desktop["hwnd"]
    assert desktop["visible"] and desktop["value"] == "0"
    assert set(owned) <= {item["app"] for item in cli("list")}
    cli("stop", error="--app")
    failure = json.loads(events[-1]["stderr"])
    assert failure["code"] == "UsageError" and failure["option"] == "--app"
    assert set(owned) <= {item["app"] for item in cli("list")}
    invoke_button(hwnd)
    # UI Automation invokes asynchronously. Observe the real change without retrying the click.
    deadline = time.monotonic() + 5
    while cli("status", "--app", desktop["app"])["value"] != "1":
        assert time.monotonic() < deadline, "Increment did not arrive"
        time.sleep(.05)
    snap(desktop, "desktop", 1)
    gui.ShowWindow(hwnd, wc.SW_MINIMIZE)
    time.sleep(.4)
    cli("call", "increment", "--app", desktop["app"])
    assert gui.IsIconic(hwnd)
    snap(desktop, "minimized", 2)
    gui.ShowWindow(hwnd, wc.SW_RESTORE)
    time.sleep(.4)
    x, y, right, bottom = gui.GetWindowRect(hwnd)
    cover = gui.CreateWindowEx(wc.WS_EX_TOPMOST | wc.WS_EX_NOACTIVATE, "BUTTON", "Occlusion test",
                               wc.WS_POPUP | wc.WS_VISIBLE,
                               x, y, right-x, bottom-y, 0, 0, 0, None)
    try:
        gui.UpdateWindow(cover)
        center = ((x+right)//2, (y+bottom)//2)
        for _ in range(20):
            gui.PumpWaitingMessages()
            if gui.WindowFromPoint(center) == cover:
                break
            time.sleep(.05)
        assert gui.WindowFromPoint(center) == cover, (gui.GetWindowRect(cover), center)
        # Pump the covering HWND while CLI processes run. A blocked UI thread can
        # cause Windows to replace it with a ghost before the final hit test.
        with ThreadPoolExecutor(max_workers=1) as worker:
            for fn, args in ((cli, ("call", "increment", "--app", desktop["app"])),
                             (snap, (desktop, "covered", 3))):
                job = worker.submit(fn, *args)
                while not job.done():
                    gui.PumpWaitingMessages()
                    assert gui.WindowFromPoint(center) == cover
                    time.sleep(.02)
                job.result()
        assert gui.WindowFromPoint(center) == cover
    finally:
        gui.DestroyWindow(cover)
    gui.ShowWindow(hwnd, wc.SW_HIDE)
    time.sleep(.5)
    cli("call", "reset", "--app", desktop["app"])
    snap(desktop, "hidden-again", 0)
    gui.PostMessage(hwnd, wc.WM_CLOSE, 0, 0)
    stopped(desktop)
    snap(hidden, "isolated", 1)
    cli("stop", "--app", hidden["app"])
    stopped(hidden)

    # No dashboard, a malformed application, and abnormal process exits.
    script = out / "worker only.py"
    script.write_text("from corig import App\nApp('Compute').run()\n")
    pure = run(script)
    cli("capture", "--app", pure["app"], "--output", out / "empty.png",
        error="No matching view")
    assert not (out / "empty.png").exists() and not (out / "missing.png").exists()
    cli("stop", "--app", pure["app"])
    stopped(pure)
    broken = out / "broken.py"
    broken.write_text("raise RuntimeError('startup check')\n")
    cli("run", broken, "--hidden", error="startup check")
    for key in ("host", "pid"):
        victim = run(script)
        process = win32api.OpenProcess(wc.PROCESS_TERMINATE, False, victim[key])
        win32api.TerminateProcess(process, 7)
        process.Close()
        stopped(victim, normal=False)
        assert victim["app"] not in {item["app"] for item in cli("list")}


try:
    verify()
    events.append({"passed": True})
    print("Round 1 runtime checks passed")
finally:
    for app_id in list(owned):
        subprocess.run([exe, "stop", "--app", app_id], timeout=20, capture_output=True)
    (out / "report.json").write_text(json.dumps(events, indent=2), encoding="utf8")
