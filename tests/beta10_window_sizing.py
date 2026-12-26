"""Real visible-window checks for Beta 10 rework R6 content-driven initial sizing.

Usage: python -B tests/beta10_window_sizing.py [kit-or-exe]
Default target is build/host/Release/corig.exe. Each launch uses an isolated data
profile; screenshots and results go to build/verification/beta10-rework/l/window_sizing.
"""
from ctypes import wintypes
import ctypes
import json
import os
from pathlib import Path
import shutil
import subprocess
import sys
import tempfile
import time

ROOT = Path(__file__).resolve().parents[1]
TARGET = Path(sys.argv[1]).resolve() if len(sys.argv) > 1 else ROOT / "build/host/Release/corig.exe"
EXE = TARGET if TARGET.is_file() else TARGET / "corig.exe"
if not EXE.is_file():
    raise SystemExit(f"Missing target executable: {EXE}")
OUT = ROOT / "build/verification/beta10-rework/l/window_sizing"
if OUT.exists():
    shutil.rmtree(OUT)
OUT.mkdir(parents=True)
TMP = Path(tempfile.mkdtemp(prefix="agent-l-window-sizing-", dir=ROOT / "build/tmp"))
user = ctypes.windll.user32
user.SetThreadDpiAwarenessContext(ctypes.c_void_p(-4))
RUNNING = []
RESULTS = []
MINIMAL = '''from corig import App,ui
app=App("Minimal meter")
app.show(ui.instrument(workspace=ui.metrics(
  ui.value("Bus voltage",name="voltage",value="24.0",unit="V"),
  ui.value("Phase current",name="current",value="1.25",unit="A"),
  ui.value("Temperature",name="temperature",value="41.8",unit="°C"))))
app.run()
'''
EXPLICIT = '''from corig import App,ui
app=App("Explicit meter",window=ui.window(width=640,height=420,min_width=320,min_height=200))
app.show(ui.instrument(workspace=ui.metrics(
  ui.value("Bus voltage",name="voltage",value="24.0",unit="V"),
  ui.value("Phase current",name="current",value="1.25",unit="A"),
  ui.value("Temperature",name="temperature",value="41.8",unit="°C"))))
app.run()
'''
MAXIMIZED = EXPLICIT.replace('window=ui.window(width=640,height=420,min_width=320,min_height=200)', 'window=ui.window(maximized=True)')
FIXED = '''from corig import App,ui
app=App("Fixed card")
html='<style>html,body{margin:0;background:#1b2028;color:#e3e8ef;font:15px sans-serif}.card{padding:14px}</style><div class=card><b data-corig-id=title>Fixed sensor card</b></div>'
app.show(ui.custom(html=html,name="card",width=360,height=170))
app.run()
'''
WIDE = '''from corig import App,ui
app=App("Wide action row")
app.show(ui.row(*[ui.button(f"Action {i}",name=f"action_{i}") for i in range(26)],widths=("auto",)*26))
app.run()
'''
TALL = '''from corig import App,ui
app=App("Tall settings form")
app.show(ui.column(*[ui.text(f"Field {i}",name=f"field_{i}",value=f"Value {i}") for i in range(30)]))
app.run()
'''

class RECT(ctypes.Structure):
    _fields_ = [("left", wintypes.LONG), ("top", wintypes.LONG), ("right", wintypes.LONG), ("bottom", wintypes.LONG)]

def make_env(name):
    base = TMP / name
    env = {k: v for k, v in os.environ.items() if not k.startswith("CORIG_")}
    env.update(CORIG_SCOPE="r6-" + name, CORIG_DATA=str(base / "data"), USERPROFILE=str(base / "user"),
               LOCALAPPDATA=str(base / "profile"), PYTHONDONTWRITEBYTECODE="1")
    for part in ("user", "profile", "data"):
        (base / part).mkdir(parents=True, exist_ok=True)
    return env

def cli(env, *args, timeout=60, ok=True):
    result = subprocess.run([str(EXE), *map(str, args)], cwd=TMP, env=env, capture_output=True, timeout=timeout)
    if ok and result.returncode:
        raise AssertionError((args, result.returncode, result.stderr.decode("utf8", "replace")[-1200:],
                              result.stdout.decode("utf8", "replace")[-1200:]))
    return result

def data(env, *args):
    return json.loads(cli(env, *args).stdout.decode("utf8"))

def project(name, source):
    folder = TMP / ("project-" + name)
    folder.mkdir()
    (folder / "main.py").write_text(source, "utf8")
    return folder

def launch(project_path, env):
    info = data(env, "run", project_path)
    RUNNING.append((info["app"], env))
    time.sleep(.9)
    return info

def stop(app, env):
    cli(env, "stop", "--app", app, ok=False)
    RUNNING[:] = [(a, e) for a, e in RUNNING if a != app]

def cleanup():
    for app, env in list(RUNNING):
        try:
            cli(env, "stop", "--app", app, timeout=15, ok=False)
        except Exception:
            pass
    RUNNING.clear()
    shutil.rmtree(TMP, ignore_errors=True)

def native(hwnd):
    outer = RECT()
    client = RECT()
    user.GetWindowRect(wintypes.HWND(hwnd), ctypes.byref(outer))
    user.GetClientRect(wintypes.HWND(hwnd), ctypes.byref(client))
    dpi = user.GetDpiForWindow(wintypes.HWND(hwnd))
    work = RECT()
    user.SystemParametersInfoW(48, 0, ctypes.byref(work), 0)
    return {"outer": [outer.left, outer.top, outer.right - outer.left, outer.bottom - outer.top],
            "client_px": [client.right, client.bottom], "dpi": dpi, "scale": round(dpi / 96, 4),
            "work_px": [work.left, work.top, work.right, work.bottom],
            "maximized": bool(user.IsZoomed(wintypes.HWND(hwnd)))}

def tree(env, app):
    report = data(env, "ui", "tree", "--app", app)
    assert not report.get("issues"), report.get("issues", [])[:4]
    return report

def capture(env, app, name):
    path = OUT / name
    cli(env, "capture", "--app", app, "--output", path)
    return path

def record(name, info, report, extra=None):
    geometry = native(info["hwnd"])
    entry = {"scene": name, "css": report.get("size"), "native": geometry}
    if extra:
        entry.update(extra)
    RESULTS.append(entry)
    return entry

def assert_near(actual, expected, tolerance, what):
    assert abs(actual - expected) <= tolerance, (what, actual, expected, tolerance)

def minimal_natural():
    env = make_env("minimal")
    info = launch(project("minimal", MINIMAL), env)
    app = info["app"]
    try:
        report = tree(env, app)
        width, height = report["size"]
        entry = record("minimal-natural", info, report)
        assert 400 <= width <= 520, entry
        assert 200 <= height <= 230, entry
        rows = {row["id"]: row for row in report["controls"]}
        values = [rows[key] for key in ("voltage", "current", "temperature")]
        assert all(row["visible"] for row in values), entry
        assert len({round(row["rect"][1]) for row in values}) == 1, [row["rect"] for row in values]
        xs = [row["rect"][0] for row in values]
        assert xs == sorted(xs) and len(set(map(round, xs))) == 3, xs
        assert max(row["rect"][0] + row["rect"][2] for row in values) <= width, entry
        assert max(row["rect"][0] + row["rect"][2] for row in values) > width * .55, entry
        capture(env, app, "minimal-natural.png")
    finally:
        stop(app, env)

def complex_natural(name, project_path, shot, expect):
    env = make_env(name)
    info = launch(project_path, env)
    app = info["app"]
    try:
        report = tree(env, app)
        width, height = report["size"]
        entry = record(name + "-natural", info, report)
        expect(width, height, entry)
        capture(env, app, shot)
        return report
    finally:
        stop(app, env)

def run_complex():
    def controls(width, height, entry):
        assert 1200 <= width <= 1683, entry
        assert 240 <= height <= 400, entry
        assert len(entry["native"]["outer"]) == 4
    def signal(width, height, entry):
        work_w = round((entry["native"]["work_px"][2] - entry["native"]["work_px"][0]) * 96 / entry["native"]["dpi"])
        work_h = round((entry["native"]["work_px"][3] - entry["native"]["work_px"][1]) * 96 / entry["native"]["dpi"])
        assert_near(width, round(work_w * .86), 4, "signal fluid width")
        assert_near(height, round(work_h * .86), 4, "signal fluid height")
    controls_report = complex_natural("controls", ROOT / "examples/controls", "controls-natural.png", controls)
    signal_report = complex_natural("signal", ROOT / "examples/signal_desk", "signal-natural.png", signal)
    assert controls_report["size"][0] > 1100 and controls_report["size"][1] < 400
    assert signal_report["size"][0] > 1300 and signal_report["size"][1] > 750

def fixed_custom():
    env = make_env("fixed")
    info = launch(project("fixed", FIXED), env)
    app = info["app"]
    try:
        report = tree(env, app)
        width, height = report["size"]
        entry = record("fixed-custom", info, report)
        assert 420 <= width <= 480 and 200 <= height <= 235, entry
        capture(env, app, "fixed-custom.png")
    finally:
        stop(app, env)

def explicit_sizes():
    env = make_env("explicit")
    info = launch(project("explicit", EXPLICIT), env)
    app = info["app"]
    try:
        report = tree(env, app)
        geometry = native(info["hwnd"])
        entry = record("explicit-window", info, report)
        dpi = geometry["dpi"]
        assert_near(geometry["outer"][2], round(640 * dpi / 96), 2, "explicit outer width")
        assert_near(geometry["outer"][3], round(420 * dpi / 96), 2, "explicit outer height")
        assert 600 <= report["size"][0] <= 640 and 360 <= report["size"][1] <= 420, entry
    finally:
        stop(app, env)
    env = make_env("maximized")
    info = launch(project("maximized", MAXIMIZED), env)
    app = info["app"]
    try:
        report = tree(env, app)
        geometry = native(info["hwnd"])
        entry = record("maximized-window", info, report)
        assert geometry["maximized"], entry
        work_w = (geometry["work_px"][2] - geometry["work_px"][0]) * 96 / geometry["dpi"]
        work_h = (geometry["work_px"][3] - geometry["work_px"][1]) * 96 / geometry["dpi"]
        assert report["size"][0] >= work_w - 8, entry
        assert report["size"][1] >= work_h - 60, entry
    finally:
        stop(app, env)

def manual_and_saved():
    env = make_env("saved")
    project_path = project("saved", MINIMAL)
    info = launch(project_path, env)
    app = info["app"]
    try:
        before = native(info["hwnd"])
        target = [before["outer"][0] - 70, before["outer"][1] - 50,
                  before["outer"][2] + 170, before["outer"][3] + 110]
        user.SetWindowPos(wintypes.HWND(info["hwnd"]), None, target[0], target[1], target[2], target[3],
                          0x0004 | 0x0010)
        time.sleep(1.1)
        after = native(info["hwnd"])
        for index in range(4):
            assert_near(after["outer"][index], target[index], 2, f"manual resize[{index}]")
        time.sleep(.9)
        stable = native(info["hwnd"])
        assert stable["outer"] == after["outer"], (stable["outer"], after["outer"])
        tree(env, app)
        assert native(info["hwnd"])["outer"] == after["outer"]
        RESULTS.append({"scene": "manual-resize", "before": before, "after": after, "stable": stable})
        capture(env, app, "manual-resize.png")
        saved = after
    finally:
        stop(app, env)
    # A fresh process for the same project must restore the remembered outer rectangle.
    info = launch(project_path, env)
    app = info["app"]
    try:
        report = tree(env, app)
        restored = native(info["hwnd"])
        entry = record("saved-bounds-restored", info, report)
        for index in range(4):
            assert_near(restored["outer"][index], saved["outer"][index], 2, f"saved restore[{index}]")
        assert report["size"][0] > 520, entry
        capture(env, app, "saved-bounds-restored.png")
    finally:
        stop(app, env)

def work_area_and_scale():
    for name, source, kind in (("wide", WIDE, "wide"), ("tall", TALL, "tall")):
        env = make_env(name)
        info = launch(project("wide" if name == "wide" else "tall", source), env)
        app = info["app"]
        try:
            report = tree(env, app)
            geometry = native(info["hwnd"])
            entry = record(name + "-clamped", info, report)
            left, top, right, bottom = geometry["work_px"]
            x, y, w, h = geometry["outer"]
            assert x >= left - 1 and y >= top - 1 and x + w <= right + 1 and y + h <= bottom + 1, entry
            work_w = (right - left) * 96 / geometry["dpi"]
            work_h = (bottom - top) * 96 / geometry["dpi"]
            if kind == "wide":
                assert report["size"][0] >= work_w - 32, entry
                assert report["size"][1] <= 240, entry
            else:
                assert report["size"][1] >= work_h - 50, entry
            for css, pixels in zip(report["size"], geometry["client_px"]):
                assert abs(pixels - css * geometry["dpi"] / 96) <= 2.5, (report["size"], geometry, entry)
            capture(env, app, name + "-clamped.png")
        finally:
            stop(app, env)

def main():
    try:
        minimal_natural()
        run_complex()
        fixed_custom()
        explicit_sizes()
        manual_and_saved()
        work_area_and_scale()
        (OUT / "results.json").write_text(json.dumps({"ok": True, "target": str(EXE), "results": RESULTS},
                                                     ensure_ascii=False, indent=1), "utf8")
        print("Beta 10 window sizing checks passed")
    finally:
        cleanup()
        (OUT / "run.txt").write_text("passed\n" if (OUT / "results.json").exists() else "failed\n", "utf8")

if __name__ == "__main__":
    main()
