"""Beta 10 M official default-UI visual/structural regression.

This suite is deliberately bounded: it executes hidden real WebView2 renders for
representative default scenes and checks objective visible geometry/state/theme
contracts. It records objective measurements/warnings for human/agent visual
review instead of inventing an aesthetic score, hard-coded copy requirements,
a title ban or a colour-count limit.

Usage:
    python -B tests/beta10_ui.py [kit-or-exe]

Default target is build/host/Release/corig.exe. A final packaged candidate is
tested explicitly by passing dist/CoRig.
"""
from contextlib import contextmanager
import hashlib
import json
import os
from pathlib import Path
import subprocess
import sys
import time

from PIL import Image, ImageChops

from evidence import workspace

ROOT = Path(__file__).resolve().parents[1]
TARGET = Path(sys.argv[1]).resolve(strict=True) if len(sys.argv) > 1 else ROOT / "build/host/Release/corig.exe"
EXE = TARGET if TARGET.is_file() else TARGET / "corig.exe"
KIT = EXE.parent
if not EXE.is_file():
    raise SystemExit(f"Missing target executable: {EXE}")

out = workspace()
env = {key: value for key, value in os.environ.items() if not key.startswith("CORIG_")}
env.update(CORIG_SCOPE=out.name, CORIG_DATA=str(out / "data"),
           USERPROFILE=str(out / "user"), LOCALAPPDATA=str(out / "profile"),
           PYTHONDONTWRITEBYTECODE="1")
for sub in ("user", "profile"):
    (out / sub).mkdir(exist_ok=True)
os.environ.update(CORIG_SCOPE=out.name, CORIG_DATA=str(out / "data"))

sdk_dir = KIT / "sdk" if (KIT / "sdk").is_dir() else ROOT / "sdk"
themes_dir = KIT / "themes" if (KIT / "themes").is_dir() else ROOT / "themes"
sys.path.insert(0, str(sdk_dir))
import themes

SIZES = ("960x540", "1010x623", "1280x720", "1440x900", "1920x1080")
BREAKPOINT_SIZES = ("760x520", "1120x700")
EVENTS = []
SCREENSHOTS = []
CHECKS = []
RUNNING = []


def executable_info():
    stat = EXE.stat()
    version = subprocess.run([str(EXE), "--version"], cwd=out, env=env, capture_output=True, timeout=30)
    return {
        "path": str(EXE.resolve()),
        "sha256": hashlib.sha256(EXE.read_bytes()).hexdigest(),
        "mtime": time.strftime("%Y-%m-%d %H:%M:%S", time.localtime(stat.st_mtime)),
        "version": version.stdout.decode("utf8", "replace").strip(),
    }


TARGET_BEFORE = executable_info()


def cli(*args, expect=True, timeout=120):
    command = [str(EXE), *map(str, args)]
    started = time.monotonic()
    result = subprocess.run(command, cwd=out, env=env, capture_output=True, timeout=timeout)
    elapsed = round(time.monotonic() - started, 3)
    EVENTS.append({"args": [str(a) for a in args], "exit": result.returncode, "seconds": elapsed})
    if expect and result.returncode:
        raise AssertionError((args, result.returncode,
                              result.stderr.decode("utf8", "replace")[-1800:],
                              result.stdout.decode("utf8", "replace")[:800]))
    return json.loads(result.stdout.decode("utf8"))


def write_locales(folder, locales):
    locale_dir = folder / "locales"
    locale_dir.mkdir()
    for language, entries in locales.items():
        lines = []
        for key, value in entries.items():
            lines.append(f"{key} = {json.dumps(value, ensure_ascii=False)}")
        (locale_dir / f"{language}.toml").write_text("\n".join(lines) + "\n", "utf8")


def project(name, source, locales):
    folder = out / name
    folder.mkdir()
    write_locales(folder, locales)
    (folder / "main.py").write_text(source, "utf8")
    return folder


@contextmanager
def running(name):
    app = cli("run", out / name, "--hidden")["app"]
    RUNNING.append(app)
    try:
        yield app
    finally:
        if app in RUNNING:
            RUNNING.remove(app)
        cli("stop", "--app", app)


def cleanup():
    for app in list(RUNNING):
        subprocess.run([str(EXE), "stop", "--app", app], cwd=out, env=env, capture_output=True, timeout=30)
    RUNNING.clear()


def rows(report):
    return {row["id"]: row for row in report["controls"]}


def right(rect):
    return rect[0] + rect[2]


def bottom(rect):
    return rect[1] + rect[3]


def overlaps(a, b):
    return min(right(a), right(b)) - max(a[0], b[0]) > 1 and min(bottom(a), bottom(b)) - max(a[1], b[1]) > 1


def tree(app, size=None, include_hidden=False):
    args = ["ui", "tree", "--app", app]
    if size:
        args += ["--size", size]
    if include_hidden:
        args.append("--include-hidden")
    return cli(*args)


def codes(items):
    return sorted({item.get("code") for item in items or ()})


SCENE_APP_TITLES = {
    "minimal_metrics": ("极简采集仪表", "Minimal meter"),
    "custom_bench": ("自定义回路工作台", "Custom loop workbench"),
    "settings_slot": ("显式槽位工作台", "Explicit slot bench"),
    "settings_off": ("关闭宿主入口工作台", "Host entry off"),
    "alert_overlay": ("告警与浮层工作台", "Alerts and overlays"),
    "terminal_console": ("串口终端验证台", "Serial terminal bench"),
    "monitor_dashboard": ("运行监视工作台", "Operations monitor"),
}


def assert_no_app_title(report, scene):
    titles = SCENE_APP_TITLES.get(scene, ())
    texts = [str(item.get("label") or "") for item in report.get("controls") or []]
    texts += [str(item.get("label") or "") for item in report.get("tabs") or []]
    for title in titles:
        assert not any(title in text for text in texts), ("duplicate application title inside content", scene, title)


def check_clean(report, scene, size, *, allowed_warnings=()):
    """Hard issues/unverified/duplicate IDs fail; unexplained warnings are recorded.

    Measurement warnings (below-minimum data-area mirrors with visible rows,
    measurement:true) are objective facts: a scene that expects one names it
    via allowed_warnings and backs it with explicit geometry assertions.
    Below-preferred shortfalls stay in measurements only and never warn.
    """
    assert not report.get("issues"), (scene, size, report.get("issues")[:5])
    assert not report.get("unverified"), (scene, size, report.get("unverified_reasons"))
    assert_no_app_title(report, scene)
    raw_translation_markers = [row.get("id") for row in report["controls"] if "@tr:" in str(row.get("label") or "")]
    assert not raw_translation_markers, (scene, size, "unresolved translation markers", raw_translation_markers[:5])
    ids = [row["id"] for row in report["controls"]]
    duplicates = sorted({item for item in ids if ids.count(item) > 1})
    assert not duplicates, (scene, size, duplicates)
    unknown = set(codes(report.get("warnings"))) - set(allowed_warnings)
    assert not unknown, (scene, size, sorted(unknown), report.get("warnings")[:5])
    # Objective measurement codes are recorded for review; their mirrors have
    # already passed through the issues/warnings assertions above.
    CHECKS.append({"scene": scene, "size": size, "ok": True,
                   "controls": len(ids), "tabs": len(report.get("tabs") or []),
                   "warnings": codes(report.get("warnings")),
                   "measurements": sorted({item.get("code") for item in (report.get("measurements") or {}).get("items") or [] if item.get("code")})})
    return report


TERMINAL_NARROW_WARNING = "workspace_center_below_preferred"
TERMINAL_DATA_SHORTFALL = "table_area_below_min"
TERMINAL_ALLOWED_WARNINGS = (TERMINAL_DATA_SHORTFALL,)


def check_terminal(report, scene, size):
    """Allow only the measured compact shortfalls at 480x320 and assert their facts.

    The 465x222 center still meets its declared minimum height (156px); its
    236px preferred-height shortfall is a measurement only (no warning mirror).
    Once connected, the
    log still shows full readable lines (visible_lines>=1) in its 111px data
    area even though that is below the generic 140px minimum height, so it is
    a measurable warning, never a silently dropped warning or a widened
    check_clean exception.  Both facts are asserted explicitly here.
    """
    narrow = size == "480x320" or size.endswith("-480x320")
    report = check_clean(report, scene, size,
                         allowed_warnings=TERMINAL_ALLOWED_WARNINGS if narrow else ())
    if narrow:
        items = (report.get("measurements") or {}).get("items") or []
        mirrors = report.get("warnings", [])
        center = [item for item in items if item.get("component") == "workspace" and item.get("region") == "center"]
        assert len(center) == 1 and center[0].get("code") == TERMINAL_NARROW_WARNING and center[0].get("reason_code") == "below_preferred", center
        required, effective = center[0]["required"], center[0]["effective"]
        assert required["min_height"] <= effective["height"] + 0.5, center[0]
        assert effective["height"] < required["preferred_height"], center[0]
        assert not any(w.get("code") == TERMINAL_NARROW_WARNING or (w.get("component") == "workspace" and w.get("region") == "center") for w in mirrors), mirrors
        log_rows = [item for item in items if item.get("code") == TERMINAL_DATA_SHORTFALL]
        if any(tag in size for tag in ("connected", "after", "periodic")):
            assert len(log_rows) == 1, (size, log_rows)
        for item in log_rows:
            assert item.get("component") == "log" and item.get("region") == "data_area" and item.get("reason_code") == "below_min", item
            assert item["effective"]["visible_lines"] >= 1 and item["effective"]["lines"] >= 1, item
            assert item["effective"]["height"] < item["required"]["min_height"], item
            assert item["effective"]["width"] >= item["required"]["min_width"] - 0.5, item
            assert any(w.get("code") == TERMINAL_DATA_SHORTFALL and w.get("measurement") is True and w.get("at") for w in mirrors), mirrors
    return report


def rgb_tuple(hex_colour):
    value = hex_colour.lstrip("#")
    return tuple(int(value[i:i + 2], 16) for i in (0, 2, 4))


def colour(theme, token):
    return rgb_tuple(themes.palette(theme)[token])


def css_colour(theme, token):
    return "rgb(%d, %d, %d)" % colour(theme, token)


def mean_luma(image, box):
    crop = image.crop(box).convert("L")
    data = crop.tobytes()
    return sum(data) / max(1, len(data))


def capture(app, name, size, theme="dark", locale="zh-CN", scene="", state="", box=None, trace_tokens=(), backdrop=False):
    path = out / name
    started = time.monotonic()
    args = ["capture", "--app", app]
    if size:
        args += ["--size", size]
    args += ["--output", path]
    info = cli(*args)
    cap = info["capture"]
    assert cap["expected_image_size"] == cap["image_size"], (name, cap)
    assert cap.get("stable") is True, (name, cap)
    assert path.is_file() and path.stat().st_size > 4000, (name, path.stat().st_size if path.exists() else None)
    with Image.open(path) as source:
        image = source.convert("RGB")
        assert list(image.size) == cap["image_size"], (name, image.size, cap)
        corner = image.getpixel((2, 2))
        if backdrop:
            # A modal dialog darkens the page backdrop; the underlying chrome stays visible through it.
            base = colour(theme, "background")
            assert all(corner[i] <= base[i] for i in range(3)) and sum(corner) < sum(base) - 10, (
                name, "modal backdrop did not darken the page", corner, base)
        else:
            allowed = {colour(theme, "background"), colour(theme, "surface")}
            assert corner in allowed, (name, corner, sorted(allowed), theme)
        colours = image.getcolors(image.width * image.height) or []
        distinct = len(colours)
        assert distinct >= 6, (name, distinct)
        colour_counts = {pixel: count for count, pixel in colours}
        token_counts = {token: colour_counts.get(colour(theme, token), 0) for token in trace_tokens}
        if trace_tokens:
            assert all(count > 20 for count in token_counts.values()), (name, token_counts)
        dominant = max(count for count, _ in colours) / (image.width * image.height)
        assert dominant < 0.998, (name, dominant)
        luma = None
        if box:
            logical = tuple(cap.get("css_size") or map(int, size.split("x")))
            sx = image.width / logical[0]
            sy = image.height / logical[1]
            pixel_box = (int(box[0] * sx), int(box[1] * sy), int(box[2] * sx), int(box[3] * sy))
            luma = round(mean_luma(image, pixel_box), 1)
    entry = {
        "file": name, "scene": scene, "state": state, "requested_size": size or "natural",
        "image_size": cap["image_size"], "pixel_ratio": cap.get("pixel_ratio"),
        "theme": theme, "locale": locale, "corner_ok": True,
        "modal_backdrop": backdrop,
        "distinct_colours": distinct, "dominant_fraction": round(dominant, 4), "trace_pixels": token_counts,
        "mean_luma_box": luma, "capture_seconds": round(time.monotonic() - started, 3),
        "capture_attempts": cap.get("attempts"), "stable": cap.get("stable"),
        "shows": info.get("shows"), "activations": info.get("activations"), "visible": info.get("visible"),
    }
    SCREENSHOTS.append(entry)
    return image, entry


def switch(app, theme=None, language=None, wait=.45):
    if theme:
        cli("theme", "set", theme, "--app", app)
    if language:
        cli("language", "set", language, "--app", app)
    if theme or language:
        time.sleep(wait)


MINIMAL_SOURCE = '''from corig import App, tr, ui
app = App(tr("title", owner="app"), theme="dark", language="zh-CN",
          window=ui.window(width=960, height=540, min_width=320, min_height=200))
voltage = ui.value(tr("voltage", owner="app"), name="voltage", value="24.0", unit="V")
current = ui.value(tr("current", owner="app"), name="current", value="1.25", unit="A")
temperature = ui.value(tr("temperature", owner="app"), name="temperature", value="41.8", unit="°C")
app.show(ui.instrument(workspace=ui.metrics(voltage, current, temperature)))
app.run()
'''
MINIMAL_LOCALES = {
    "zh-CN": {"title": "极简采集仪表", "voltage": "母线电压", "current": "相电流", "temperature": "模块温度"},
    "en-US": {"title": "Minimal meter", "voltage": "Bus voltage", "current": "Phase current", "temperature": "Module temperature"},
}


def minimal_metrics():
    project("minimal_metrics", MINIMAL_SOURCE, MINIMAL_LOCALES)
    scene = "minimal_metrics"
    with running("minimal_metrics") as app:
        for size in SIZES:
            width, height = map(int, size.split("x"))
            report = check_clean(tree(app, size), scene, size, allowed_warnings=("unused_height",))
            rows_by = rows(report)
            settings = rows_by["appearance.open"]
            assert settings["visible"] and right(settings["rect"]) <= width + 1 and settings["rect"][0] >= width - 37, (size, settings["rect"])
            measures = [rows_by[name] for name in ("voltage", "current", "temperature")]
            assert all(row["visible"] for row in measures), size
            assert len({row["rect"][1] for row in measures}) == 1, (size, [row["rect"] for row in measures])
            xs = [row["rect"][0] for row in measures]
            assert xs == sorted(xs) and len(set(xs)) == 3, (size, xs)
            assert max(right(row["rect"]) for row in measures) < settings["rect"][0] + 1, size
            assert rows_by["voltage"]["computed_style"]["color"] == css_colour("dark", "text")
            labels = [row["label"] for row in report["controls"]]
            assert not any(MINIMAL_LOCALES["zh-CN"]["title"] in label for label in labels if label), labels
            _, shot = capture(app, f"minimal-dark-zh-{size}.png", size, "dark", "zh-CN", scene, "running", box=(70, 70, width - 60, 150))
            assert shot["mean_luma_box"] < 90, shot

        switch(app, "light", "en-US")
        report = check_clean(tree(app, "1010x623"), scene, "light-en-1010x623", allowed_warnings=("unused_height",))
        labels = {row["id"]: row["label"] for row in report["controls"]}
        assert labels["voltage"] == "Bus voltage" and labels["temperature"] == "Module temperature", labels
        assert rows(report)["voltage"]["computed_style"]["color"] == css_colour("light", "text")
        assert not any(MINIMAL_LOCALES["en-US"]["title"] in label for label in labels.values()), labels
        _, shot = capture(app, "minimal-light-en-1010x623.png", "1010x623", "light", "en-US", scene, "running", box=(70, 70, 940, 150))
        assert shot["mean_luma_box"] > 150, shot
        _, shot = capture(app, "minimal-light-en-1440x900.png", "1440x900", "light", "en-US", scene, "running", box=(70, 70, 1370, 150))
        assert shot["mean_luma_box"] > 150, shot
        switch(app, "dark", "zh-CN")
        report = check_clean(tree(app, "1280x720"), scene, "dark-zh-1280x720")
        assert rows(report)["voltage"]["label"] == "母线电压"


def minimal_natural():
    """A three-value app keeps its default window and only the compact readout band."""
    source = MINIMAL_SOURCE.replace(
        "window=ui.window(width=960, height=540, min_width=320, min_height=200)",
        "window=ui.window()")
    assert source != MINIMAL_SOURCE, "natural-minimal fixture did not replace the explicit window size"
    project("minimal_natural", source, MINIMAL_LOCALES)
    scene = "minimal_metrics"
    with running("minimal_natural") as app:
        report = check_clean(tree(app), scene, "natural-startup", allowed_warnings=("unused_height",))
        width, height = report["size"]
        assert (width, height) == (800, 560), ("ui.window default changed", report["size"])
        by = rows(report)
        settings = by["appearance.open"]
        assert settings["visible"] and settings["rect"][1] < 20, settings
        assert settings["rect"][0] >= width - 37 and right(settings["rect"]) <= width + 1, settings
        measures = [by[name] for name in ("voltage", "current", "temperature")]
        assert all(row["visible"] and bottom(row["rect"]) < 140 for row in measures), measures
        assert len({row["rect"][1] for row in measures}) == 1, [row["rect"] for row in measures]
        assert [row["rect"][0] for row in measures] == sorted(row["rect"][0] for row in measures), measures
        assert max(right(row["rect"]) for row in measures) < settings["rect"][0], measures
        assert by["voltage"]["computed_style"]["color"] == css_colour("dark", "text")
        image, shot = capture(app, "minimal-natural-dark-zh-800x560.png", None, "dark", "zh-CN",
                              scene, "natural startup", box=(40, 20, 760, 150))
        assert shot["requested_size"] == "natural", shot
        assert shot["pixel_ratio"] == report["pixel_ratio"], (shot["pixel_ratio"], report["pixel_ratio"])
        assert shot["image_size"] == [round(width * shot["pixel_ratio"]), round(height * shot["pixel_ratio"])], shot
        assert shot["mean_luma_box"] < 90, shot
        assert not any(MINIMAL_LOCALES["zh-CN"]["title"] in str(row.get("label") or "")
                       for row in report["controls"]), "application title repeated inside natural minimal content"


CUSTOM_HTML = r'''<!doctype html><meta charset="utf-8"><style>
html { background: var(--background); color: var(--text); font: var(--size, 14px) "Segoe UI", "Microsoft YaHei", sans-serif; }
body { margin: 0; height: 100%; }
.zh { display: inline; } .en { display: none; }
html[lang^="en"] .zh { display: none; } html[lang^="en"] .en { display: inline; }
.shell { height: 100%; box-sizing: border-box; padding: 12px; display: flex; flex-direction: column; gap: 10px; background: var(--background); }
.top { display: flex; align-items: center; gap: 8px; min-height: 32px; }
.title { font-size: 14px; font-weight: 600; color: var(--text); }
.grow { flex: 1; }
corig-button { padding: 5px 10px; background: var(--raised); border: 1px solid var(--border); border-radius: var(--radius, 5px); color: var(--text); font: inherit; cursor: default; }
corig-button.primary { background: var(--accent); color: var(--on_accent); border-color: var(--accent); }
.main { flex: 1; min-height: 0; display: grid; grid-template-columns: minmax(0, 1fr) minmax(180px, 260px); gap: 10px; }
.plot { background: var(--surface); border: 1px solid var(--border); border-radius: var(--radius, 5px); padding: 10px; display: flex; flex-direction: column; min-height: 0; }
.plot h3 { margin: 0 0 6px; font-size: 13px; font-weight: 600; color: var(--muted); }
svg { flex: 1; width: 100%; min-height: 80px; }
.panel { background: var(--surface); border: 1px solid var(--border); border-radius: var(--radius, 5px); padding: 10px; display: flex; flex-direction: column; gap: 4px; }
.kv { display: flex; justify-content: space-between; gap: 10px; padding: 6px 0; border-bottom: 1px solid color-mix(in srgb, var(--border) 65%, var(--surface)); font-size: 13px; }
.kv .k { color: var(--muted); } .kv .v { color: var(--text); font-weight: 600; }
.kv .ok { color: var(--success); } .kv .warn { color: var(--warning); }
.footer { display: flex; align-items: center; gap: 10px; padding-top: 8px; border-top: 1px solid var(--border); color: var(--muted); font-size: 12px; }
</style>
<div class="shell">
  <div class="top"><span class="title"><span class="zh">回路测试工作台</span><span class="en">Loop test bench</span></span><div class="grow"></div>
    <corig-button data-corig-id="load"><span class="zh">加载配方</span><span class="en">Load recipe</span></corig-button>
    <corig-button data-corig-id="run" class="primary"><span class="zh">运行</span><span class="en">Run</span></corig-button>
    <corig-button data-corig-id="stop"><span class="zh">停止</span><span class="en">Stop</span></corig-button>
  </div>
  <div class="main">
    <div class="plot"><h3><span class="zh">回路响应</span><span class="en">Loop response</span></h3>
      <svg viewBox="0 0 640 260" preserveAspectRatio="none" aria-label="loop response plot">
        <path d="M0 185 C80 180 95 70 180 92 S270 150 350 116 S455 80 530 120 S600 105 640 84" fill="none" stroke="var(--trace1)" stroke-width="3"/>
        <path d="M0 150 C90 140 120 108 210 122 S320 90 410 108 S525 118 640 96" fill="none" stroke="var(--trace2)" stroke-width="2.5"/>
      </svg>
    </div>
    <div class="panel">
      <div class="kv"><span class="k"><span class="zh">输出电压</span><span class="en">Output voltage</span></span><span class="v">24.0 V</span></div>
      <div class="kv"><span class="k"><span class="zh">负载电流</span><span class="en">Load current</span></span><span class="v">1.25 A</span></div>
      <div class="kv"><span class="k"><span class="zh">模块温度</span><span class="en">Module temperature</span></span><span class="v warn">41.8 °C</span></div>
      <div class="kv"><span class="k"><span class="zh">联锁状态</span><span class="en">Interlock</span></span><span class="v ok"><span class="zh">就绪</span><span class="en">Ready</span></span></div>
    </div>
  </div>
  <div class="footer" data-corig-id="footer"><span><span class="zh">就绪 · 通道 A/B</span><span class="en">Ready · channels A/B</span></span><div class="grow"></div>
    <corig-button data-corig-id="export"><span class="zh">导出报告</span><span class="en">Export report</span></corig-button>
  </div>
</div>'''


CUSTOM_SOURCE = f'''from corig import App, tr, ui
HTML = {CUSTOM_HTML!r}
app = App(tr("title", owner="app"), theme="dark", language="zh-CN",
          window=ui.window(width=960, height=540, min_width=320, min_height=200))
app.show(ui.instrument(workspace=ui.custom(html=HTML, name="bench")))
app.run()
'''
CUSTOM_LOCALES = {"zh-CN": {"title": "自定义回路工作台"}, "en-US": {"title": "Custom loop workbench"}}


def custom_workbench():
    project("custom_bench", CUSTOM_SOURCE, CUSTOM_LOCALES)
    scene = "custom_bench"
    with running("custom_bench") as app:
        for size in SIZES:
            width, height = map(int, size.split("x"))
            report = check_clean(tree(app, size), scene, size, allowed_warnings=("unused_height",))
            by = rows(report)
            settings = by["appearance.open"]
            assert settings["visible"] and settings["kind"] == "settings", (size, settings)
            assert settings["rect"][0] >= width - 37 and right(settings["rect"]) <= width + 1, (size, settings["rect"])
            expected = ("bench.load", "bench.run", "bench.stop", "bench.export", "bench.footer")
            assert all(key in by and by[key]["visible"] for key in expected), (size, sorted(by))
            for key in ("bench.load", "bench.run", "bench.stop", "bench.export"):
                assert right(by[key]["rect"]) < settings["rect"][0], (size, key, by[key]["rect"], settings["rect"])
            footer = by["bench.footer"]["rect"]
            assert bottom(footer) > height * .80, (size, footer, height)
            assert right(by["bench.load"]["rect"]) > width * .60, (size, by["bench.load"]["rect"])
            assert not any(o.get("code") == "panel_overflow" for o in report.get("warnings") or ()), (size, report.get("warnings"))
            image, _ = capture(app, f"custom-dark-zh-{size}.png", size, "dark", "zh-CN", scene, "ready",
                               box=(80, 160, width - 120, height - 100), trace_tokens=("trace1", "trace2"))
        assert SCREENSHOTS[-1]["mean_luma_box"] < 90, SCREENSHOTS[-1]
        switch(app, "light", "en-US")
        for size in ("960x540", "1280x720"):
            width, height = map(int, size.split("x"))
            report = check_clean(tree(app, size), scene, "light-en-" + size, allowed_warnings=("unused_height",))
            by = rows(report)
            settings = by["appearance.open"]
            for key in ("bench.load", "bench.run", "bench.stop", "bench.export"):
                assert right(by[key]["rect"]) < settings["rect"][0], (size, key, by[key]["rect"], settings["rect"])
            image, entry = capture(app, f"custom-light-en-{size}.png", size, "light", "en-US", scene, "ready",
                                   box=(80, 160, width - 120, height - 100), trace_tokens=("trace1", "trace2"))
            assert entry["mean_luma_box"] > 150, (size, entry)
        switch(app, "dark", "zh-CN")


ADAPTIVE_SOURCE = '''from corig import App, tr, ui
app = App(tr("title", owner="app"), theme="dark", language="zh-CN",
          window=ui.window(width=960, height=540, min_width=320, min_height=200))
run = ui.button(tr("run", owner="app"), name="run", variant="filled")
stop = ui.button(tr("stop", owner="app"), name="stop")
export_log = ui.button(tr("export_log", owner="app"), name="export_log")
reset_view = ui.button(tr("reset_view", owner="app"), name="reset_view")
advanced = ui.button(tr("advanced", owner="app"), name="advanced_settings")
help_button = ui.button(tr("help", owner="app"), name="help")
diagnostics = ui.button(tr("diagnostics", owner="app"), name="diagnostics")
last = ui.value(tr("state_label", owner="app"), name="last_action", value=tr("none", owner="app"))

@export_log.on_click
def export_log_action():
    last.set_state(tr("exported", owner="app"))

@reset_view.on_click
def reset_view_action():
    last.set_state(tr("reset_done", owner="app"))

@advanced.on_click
def advanced_action():
    last.set_state(tr("advanced_open", owner="app"))

@help_button.on_click
def help_action():
    last.set_state(tr("help_open", owner="app"))

@diagnostics.on_click
def diagnostics_action():
    last.set_state(tr("diagnostics_open", owner="app"))

app.show(ui.instrument(workspace=ui.section(tr("panel_title", owner="app"), last),
                       toolbar=ui.toolbar(run, stop, secondary=[export_log, reset_view, advanced, help_button, diagnostics])))
app.run()
'''
ADAPTIVE_LOCALES = {
    "zh-CN": {"title": "自适应工具栏工作台", "run": "运行", "stop": "停止", "export_log": "导出日志",
              "reset_view": "恢复视图", "advanced": "高级设置", "help": "使用帮助", "diagnostics": "诊断信息",
              "state_label": "操作记录",
              "none": "尚未执行", "exported": "已导出日志", "reset_done": "视图已恢复",
              "advanced_open": "高级设置已打开", "help_open": "帮助已打开", "diagnostics_open": "诊断信息已打开",
              "panel_title": "工作区"},
    "en-US": {"title": "Adaptive toolbar bench", "run": "Run", "stop": "Stop", "export_log": "Export log",
              "reset_view": "Reset view", "advanced": "Advanced", "help": "Help", "diagnostics": "Diagnostics",
              "state_label": "Last action",
              "none": "Nothing yet", "exported": "Log exported", "reset_done": "View reset",
              "advanced_open": "Advanced opened", "help_open": "Help opened", "diagnostics_open": "Diagnostics opened",
              "panel_title": "Workspace"},
}
ADAPTIVE_SECONDARY = ("export_log", "reset_view", "advanced_settings", "help", "diagnostics")


def adaptive_actions():
    """Secondary toolbar actions stay inline when they fit and fold to a readable More menu."""
    project("adaptive_actions", ADAPTIVE_SOURCE, ADAPTIVE_LOCALES)
    scene = "adaptive_actions"
    with running("adaptive_actions") as app:
        # 760x520 sits below the old 780px strong fold but the row fits, so the
        # secondary actions must stay inline; folding is measured overflow only.
        for size in ("1280x720", "960x540", "760x520"):
            width, height = map(int, size.split("x"))
            report = check_clean(tree(app, size), scene, size, allowed_warnings=("unused_height",))
            by = rows(report)
            assert not any(row.get("kind") == "overflow" for row in report["controls"]), (size, "folded despite available width")
            for name in ADAPTIVE_SECONDARY:
                row = by[name]
                assert row["visible"] and row["operable"], (size, name, row)
                assert 0 <= row["rect"][0] and right(row["rect"]) <= width + 1, (size, name, row["rect"])
                assert row["rect"][1] < height * .2, (size, name, row["rect"])
            for name in ("run", "stop", "appearance.open"):
                assert by[name]["visible"] and by[name]["operable"], (size, name, by[name])
            assert [by[name]["rect"][0] for name in ADAPTIVE_SECONDARY] == sorted(by[name]["rect"][0] for name in ADAPTIVE_SECONDARY), size
            capture(app, f"adaptive-wide-dark-zh-{size}.png", size, "dark", "zh-CN", scene,
                    "secondary actions inline", box=(12, 0, width - 12, 50))

        for size in ("480x360", "360x260"):
            width, height = map(int, size.split("x"))
            report = check_clean(tree(app, size), scene, size, allowed_warnings=("unused_height",))
            by = rows(report)
            folds = [row for row in report["controls"] if row.get("kind") == "overflow"]
            assert len(folds) == 1, (size, [row["id"] for row in folds], sorted(by))
            more = folds[0]
            assert more["visible"] and more["operable"] and more["label"] == "更多", (size, more)
            assert 0 <= more["rect"][0] and right(more["rect"]) <= width + 1, (size, more["rect"])
            assert not any(name in by for name in ADAPTIVE_SECONDARY), (size, "folded actions still show in tree")
            for name in ("run", "stop", "appearance.open"):
                row = by[name]
                assert row["visible"] and row["operable"], (size, name, row)
                assert 0 <= row["rect"][0] and right(row["rect"]) <= width + 1 and bottom(row["rect"]) <= height, (size, name, row["rect"])
                assert not overlaps(row["rect"], more["rect"]), (size, name, row["rect"], more["rect"])
            capture(app, f"adaptive-folded-dark-zh-{size}.png", size, "dark", "zh-CN", scene,
                    "secondary actions folded", box=(12, 0, width - 12, 50))

        report = check_clean(tree(app, "480x360"), scene, "folded-before-open-480x360", allowed_warnings=("unused_height",))
        more = next(row for row in report["controls"] if row.get("kind") == "overflow")
        cli("ui", "click", more["id"], "--app", app)
        time.sleep(.35)
        opened = check_clean(tree(app, "480x360"), scene, "overflow-open-480x360", allowed_warnings=("unused_height",))
        opened_by = rows(opened)
        for name in ADAPTIVE_SECONDARY:
            row = opened_by[name]
            assert row["visible"] and row["operable"], (name, row)
            assert 0 <= row["rect"][0] and right(row["rect"]) <= 480 and 0 <= row["rect"][1] and bottom(row["rect"]) <= 360, (name, row["rect"])
        capture(app, "adaptive-folded-open-dark-zh-480x360.png", "480x360", "dark", "zh-CN", scene,
                "More menu open")
        cli("ui", "click", "export_log", "--app", app)
        time.sleep(.35)
        after = check_clean(tree(app, "480x360"), scene, "overflow-action-480x360", allowed_warnings=("unused_height",))
        after_by = rows(after)
        assert after_by["last_action"]["value"] == "已导出日志", after_by["last_action"]
        assert not any(name in after_by for name in ADAPTIVE_SECONDARY), "overflow menu did not close after selecting an action"

        cli("ui", "click", more["id"], "--app", app)
        time.sleep(.25)
        cli("ui", "click", "reset_view", "--app", app)
        time.sleep(.35)
        after = check_clean(tree(app, "480x360"), scene, "overflow-reset-480x360", allowed_warnings=("unused_height",))
        assert rows(after)["last_action"]["value"] == "视图已恢复", rows(after)["last_action"]

        switch(app, "light", "en-US")
        report = check_clean(tree(app, "960x540"), scene, "light-en-960x540", allowed_warnings=("unused_height",))
        by = rows(report)
        assert all(by[name]["label"] in ("Export log", "Reset view", "Advanced", "Help", "Diagnostics") for name in ADAPTIVE_SECONDARY), (
            {name: by[name]["label"] for name in ADAPTIVE_SECONDARY})
        capture(app, "adaptive-wide-light-en-960x540.png", "960x540", "light", "en-US", scene,
                "secondary actions inline", box=(12, 0, 948, 50))
        report = check_clean(tree(app, "480x360"), scene, "light-en-480x360", allowed_warnings=("unused_height",))
        by = rows(report)
        more = next(row for row in report["controls"] if row.get("kind") == "overflow")
        assert more["label"] == "More", more
        cli("ui", "click", more["id"], "--app", app)
        time.sleep(.35)
        opened = check_clean(tree(app, "480x360"), scene, "light-en-overflow-open-480x360", allowed_warnings=("unused_height",))
        opened_by = rows(opened)
        assert opened_by["reset_view"]["label"] == "Reset view" and opened_by["help"]["label"] == "Help", (
            opened_by["reset_view"]["label"], opened_by["help"]["label"])
        capture(app, "adaptive-folded-open-light-en-480x360.png", "480x360", "light", "en-US", scene,
                "More menu open")
        cli("ui", "click", "reset_view", "--app", app)
        time.sleep(.35)
        after = check_clean(tree(app, "480x360"), scene, "light-en-overflow-reset-480x360", allowed_warnings=("unused_height",))
        assert rows(after)["last_action"]["value"] == "View reset", rows(after)["last_action"]
        switch(app, "dark", "zh-CN")


SLOT_SOURCE = '''from corig import App, tr, ui
app = App(tr("title", owner="app"), theme="dark", language="zh-CN", theme_switch=False,
          window=ui.window(width=960, height=540, min_width=320, min_height=200))
run = ui.button(tr("run", owner="app"), name="run")
second = ui.button(tr("sample", owner="app"), name="sample")
app.show(ui.workbench(toolbar=[run, second, ui.settings()], main=ui.column(
    ui.value(tr("pressure", owner="app"), name="pressure", value="3.4", unit="bar"),
    ui.button(tr("refresh", owner="app"), name="refresh"))))
app.run()
'''
SLOT_LOCALES = {"zh-CN": {"title": "显式槽位工作台", "run": "运行", "sample": "采样", "pressure": "压力", "refresh": "刷新"},
                "en-US": {"title": "Explicit slot bench", "run": "Run", "sample": "Sample", "pressure": "Pressure", "refresh": "Refresh"}}


def settings_slot_and_off():
    project("settings_slot", SLOT_SOURCE, SLOT_LOCALES)
    with running("settings_slot") as app:
        report = check_clean(tree(app, "960x540"), "settings_slot", "960x540")
        by = rows(report)
        settings = by["appearance.open"]
        assert settings["visible"] and settings["rect"][0] < 240, settings
        assert abs(settings["rect"][1] - by["run"]["rect"][1]) <= 12, (settings["rect"], by["run"]["rect"])
        assert not overlaps(settings["rect"], by["sample"]["rect"]) and not overlaps(settings["rect"], by["run"]["rect"])
        image_before, _ = capture(app, "settings-slot-960x540.png", "960x540", "dark", "zh-CN", "settings_slot", "explicit slot")
        cli("ui", "click", "appearance.open", "--app", app)
        time.sleep(.35)
        opened = check_clean(tree(app, "960x540"), "settings_slot", "menu-open-960x540")
        assert rows(opened)["appearance.open"]["visible"], opened["controls"]
        menu_image, _ = capture(app, "settings-menu-open-960x540.png", "960x540", "dark", "zh-CN",
                                "settings_slot", "settings menu open")
        diff = ImageChops.difference(image_before, menu_image).getbbox()
        assert diff and diff[2] - diff[0] >= 200 and diff[3] - diff[1] >= 60, ("settings menu did not render in place", diff)
        cli("ui", "click", "appearance.open", "--app", app)
        time.sleep(.25)
        closed = check_clean(tree(app, "960x540"), "settings_slot", "menu-closed-960x540")
        assert rows(closed)["run"]["visible"] and rows(closed)["sample"]["visible"], closed["controls"]
        switch(app, "light", "en-US")
        report = check_clean(tree(app, "1280x720"), "settings_slot", "light-en-1280x720")
        assert rows(report)["run"]["label"] == "Run" and rows(report)["appearance.open"]["visible"]
        capture(app, "settings-slot-light-en-1280x720.png", "1280x720", "light", "en-US", "settings_slot", "explicit slot")
        switch(app, "dark", "zh-CN")

    OFF_SOURCE = '''from corig import App, tr, ui
app = App(tr("title", owner="app"), theme="dark", language="zh-CN", theme_switch=False,
          window=ui.window(width=960, height=540, min_width=320, min_height=200))
top = ui.button(tr("top", owner="app"), name="top")
sample = ui.button(tr("sample", owner="app"), name="sample")
app.show(ui.shell(ui.column(ui.settings(), top, sample,
    ui.value(tr("pressure", owner="app"), name="pressure", value="3.4", unit="bar")), settings=False))
app.run()
'''
    OFF_LOCALES = {"zh-CN": {"title": "关闭宿主入口工作台", "top": "开始采样", "sample": "导出当前记录", "pressure": "压力"},
                   "en-US": {"title": "Host entry off", "top": "Start sampling", "sample": "Export current record", "pressure": "Pressure"}}
    project("settings_off", OFF_SOURCE, OFF_LOCALES)
    with running("settings_off") as app:
        report = check_clean(tree(app, "960x540"), "settings_off", "960x540")
        by = rows(report)
        assert "appearance.open" not in by, sorted(by)
        assert by["top"]["rect"][1] < 24 and by["sample"]["visible"], by["top"]["rect"]
        capture(app, "settings-off-960x540.png", "960x540", "dark", "zh-CN", "settings_off", "host entry disabled")


ALERT_SOURCE = '''from corig import App, tr, ui
app = App(tr("title", owner="app"), theme="dark", language="zh-CN", theme_switch=False,
          window=ui.window(width=960, height=540, min_width=320, min_height=200))
status = ui.value(tr("status", owner="app"), name="status", value=tr("idle", owner="app"))
refresh = ui.button(tr("refresh", owner="app"), name="refresh")
@refresh.on_click
def retry():
    status.set_state(tr("retrying", owner="app"))
    app.notify(tr("toast_error", owner="app"), level="error")
inner = ui.column(status, ui.button(tr("ack", owner="app"), name="ack"),
    ui.popover(tr("popover_title", owner="app"), ui.value(tr("diag", owner="app"), name="diag_value", value=tr("diag_value", owner="app")), ui.button(tr("close_diag", owner="app"), name="popover_action")),
    ui.menu(ui.button(tr("menu_entry", owner="app"), name="menu_entry")),
    ui.dialog(tr("dialog_title", owner="app"), ui.value(tr("dialog_value", owner="app"), name="dialog_value", value=tr("dialog_value", owner="app")), ui.button(tr("dialog_ok", owner="app"), name="dialog_inner")),
    ui.drawer(tr("drawer_title", owner="app"), ui.value(tr("drawer_value", owner="app"), name="drawer_value", value=tr("drawer_value", owner="app")), ui.button(tr("drawer_ok", owner="app"), name="drawer_inner"), overlay=True))
app.show(ui.instrument(workspace=inner, toolbar=[refresh, ui.settings()]))
app.run()
'''
ALERT_LOCALES = {
    "zh-CN": {"title": "告警与浮层工作台", "status": "控制状态", "idle": "待机", "refresh": "重新连接", "retrying": "重试中",
              "toast_error": "重连失败：端口仍被占用", "ack": "确认告警", "popover_title": "诊断信息", "diag": "诊断摘要",
              "diag_value": "通信链路正常", "close_diag": "关闭诊断", "menu_entry": "导出运行日志", "dialog_title": "写入确认",
              "dialog_value": "确认写入目标配置？", "dialog_ok": "确认写入", "drawer_title": "告警详情", "drawer_value": "最近告警：无",
              "drawer_ok": "关闭告警详情"},
    "en-US": {"title": "Alerts and overlays", "status": "Control state", "idle": "Idle", "refresh": "Reconnect", "retrying": "Retrying",
              "toast_error": "Reconnect failed: port still busy", "ack": "Acknowledge alert", "popover_title": "Diagnostics",
              "diag": "Diagnostic summary", "diag_value": "Communication link healthy", "close_diag": "Close diagnostics",
              "menu_entry": "Export run log", "dialog_title": "Confirm write", "dialog_value": "Write target configuration?",
              "dialog_ok": "Confirm write", "drawer_title": "Alert details", "drawer_value": "Latest alert: none", "drawer_ok": "Close alert details"},
}


def alert_and_overlays():
    project("alert_overlay", ALERT_SOURCE, ALERT_LOCALES)
    with running("alert_overlay") as app:
        report = check_clean(tree(app, "960x540"), "alert_overlay", "960x540", allowed_warnings=("unused_height",))
        by = rows(report)
        image_before, _ = capture(app, "alert-before-960x540.png", "960x540", "dark", "zh-CN", "alert_overlay", "idle")
        cli("ui", "click", "refresh", "--app", app)
        time.sleep(.35)
        report = check_clean(tree(app, "960x540"), "alert_overlay", "toast-shown-960x540", allowed_warnings=("unused_height",))
        by = rows(report)
        assert by["status"]["value"] == "重试中", by["status"]
        assert by["ack"]["visible"] and by["ack"]["operable"], by["ack"]
        image_after, _ = capture(app, "alert-toast-960x540.png", "960x540", "dark", "zh-CN", "alert_overlay", "toast error")
        assert ImageChops.difference(image_before, image_after).getbbox(), "toast/interaction did not change rendered pixels"

        # Language-only switch: visible system prompt must refresh even without a new notice event (M-F4).
        switch(app, language="en-US")
        report = check_clean(tree(app, "960x540"), "alert_overlay", "toast-language-en-960x540", allowed_warnings=("unused_height",))
        by = rows(report)
        assert by["status"]["value"] == "Retrying", by["status"]
        assert by["refresh"]["label"] == "Reconnect" and by["ack"]["label"] == "Acknowledge alert", (by["refresh"]["label"], by["ack"]["label"])
        image_en, _ = capture(app, "alert-toast-en-960x540.png", "960x540", "dark", "en-US", "alert_overlay", "toast after language switch")
        scale = image_en.height / 540
        toast_box = (0, int((540 - 48) * scale), image_en.width, image_en.height)
        assert ImageChops.difference(image_after.crop(toast_box), image_en.crop(toast_box)).getbbox(), (
            "visible toast stayed in the previous language after a language-only switch (M-F4)")
        switch(app, language="zh-CN")
        report = check_clean(tree(app, "960x540"), "alert_overlay", "toast-language-restored-zh-960x540", allowed_warnings=("unused_height",))
        assert rows(report)["status"]["value"] == "重试中"

        for kind in ("popover", "menu", "dialog", "drawer"):
            report = check_clean(tree(app, "960x540"), "alert_overlay", "closed-before-" + kind, allowed_warnings=("unused_height",))
            trigger = next((row for row in report["controls"] if row.get("kind") == kind and row.get("navigation")), None)
            assert trigger is not None, (kind, [(row.get("id"), row.get("kind"), row.get("navigation")) for row in report["controls"]])
            cli("ui", "click", trigger["id"], "--app", app)
            time.sleep(.2)
            opened = check_clean(tree(app, "960x540"), "alert_overlay", kind + "-open-960x540", allowed_warnings=("unused_height",))
            opened_by = rows(opened)
            inside = {"popover": "popover_action", "menu": "menu_entry", "dialog": "dialog_inner", "drawer": "drawer_inner"}[kind]
            assert inside in opened_by and opened_by[inside]["visible"] and opened_by[inside]["operable"], (kind, inside, sorted(opened_by))
            rect = opened_by[inside]["rect"]
            assert 0 <= rect[0] and right(rect) <= 961 and 0 <= rect[1] and bottom(rect) <= 541, (kind, inside, rect)
            capture(app, f"overlay-{kind}-open-960x540.png", "960x540", "dark", "zh-CN", "alert_overlay", kind + " open",
                    backdrop=kind == "dialog")
            if kind in ("popover", "dialog"):
                close_id = trigger["id"] + ".close"
            else:
                close_id = trigger["id"]
            cli("ui", "click", close_id, "--app", app)
            time.sleep(.2)
            closed = check_clean(tree(app, "960x540"), "alert_overlay", kind + "-closed-960x540", allowed_warnings=("unused_height",))
            assert inside not in rows(closed), (kind, "overlay contents still mounted after close", inside)


MONITOR_SOURCE = '''from corig import App, tr, ui
from corig.series import Series
import math

power = Series({"voltage": "V", "current": "A"}, capacity=260)
thermal = Series({"temperature": "°C", "setpoint": "°C"}, capacity=260)
for index in range(140):
    stamp = index * 0.25
    power.append(stamp, voltage=220.0 + 5.0 * math.sin(stamp * 0.9), current=1.5 + 0.25 * math.cos(stamp * 1.4))
    thermal.append(stamp, temperature=38.0 + 4.0 * math.sin(stamp * 0.5) + index * 0.015, setpoint=42.0)

class LogSource:
    def __init__(self):
        self.lines = ["09:00:00 系统初始化完成", "09:00:01 采集通道已就绪", "09:00:02 参数表读取完成"]
    def state(self):
        return {"lines": list(self.lines)}

logs = LogSource()
flags = {"running": False, "alarm": False}

def state_tone():
    if flags["alarm"]:
        return "danger"
    return "success" if flags["running"] else "normal"

state = ui.value(tr("state_label", owner="app"), name="run_state", value=tr("idle", owner="app"), tone=state_tone)
voltage = ui.value(tr("voltage", owner="app"), name="voltage", value="220.0", unit="V")
current = ui.value(tr("current", owner="app"), name="current", value="1.50", unit="A")
temperature = ui.value(tr("temperature", owner="app"), name="temperature", value="38.0", unit="°C")
target_readout = ui.value(tr("target_label", owner="app"), name="target_readout", value="42.0", unit="°C")

values = {"target": 42.0, "limit": 8.0, "period": 0.25, "mode": "auto"}
def write(changes):
    values.update(changes)
    if "target" in changes:
        target_readout.set_state(f"{changes['target']:.1f}")
    return {key: values[key] for key in changes}
fields = [
    ui.number(tr("target", owner="app"), name="target", value=42.0, min=20.0, max=80.0, step=0.5, unit="°C", decimals=1),
    ui.number(tr("limit", owner="app"), name="limit", value=8.0, min=1.0, max=12.0, step=0.5, unit="kW", decimals=1),
    ui.number(tr("period", owner="app"), name="period", value=0.25, min=0.05, max=1.0, step=0.05, unit="s", decimals=2),
    ui.select(tr("mode", owner="app"), {"auto": tr("auto", owner="app"), "manual": tr("manual", owner="app")}, name="mode", value="auto"),
]
params = ui.ParameterGrid(fields, lambda keys: {key: values[key] for key in keys}, write)
params.read_rows()
power_view = ui.plot(power, name="power_trend", tail=20.0, labels={"voltage": tr("voltage", owner="app"), "current": tr("current", owner="app")})
thermal_view = ui.plot(thermal, name="thermal_trend", tail=20.0, labels={"temperature": tr("temperature", owner="app"), "setpoint": tr("setpoint", owner="app")})

start = ui.button(tr("start", owner="app"), name="start", variant="filled")
stop = ui.button(tr("stop", owner="app"), name="stop")
fault = ui.button(tr("fault", owner="app"), name="fault", color="danger")
reset = ui.button(tr("reset", owner="app"), name="reset_alarm")
app = App(tr("title", owner="app"), theme="dark", language="zh-CN",
          window=ui.window(width=1280, height=720, min_width=320, min_height=200))

@start.on_click
def begin():
    flags["running"] = True
    flags["alarm"] = False
    state.set_state(tr("running", owner="app"))
    voltage.set_state("219.6")
    current.set_state("1.62")
    temperature.set_state("38.4")
    logs.lines.append("09:00:03 采集启动")

@stop.on_click
def halt():
    flags["running"] = False
    flags["alarm"] = False
    state.set_state(tr("stopped", owner="app"))
    voltage.set_state("220.0")
    current.set_state("0.00")
    temperature.set_state("36.1")
    logs.lines.append("09:00:04 停止采集")

@fault.on_click
def over_temperature():
    flags["running"] = True
    flags["alarm"] = True
    state.set_state(tr("alarm", owner="app"))
    temperature.set_state("67.2")
    logs.lines.append("09:00:05 超温告警：模块温度超过设定值")
    app.notify(tr("toast_fault", owner="app"), level="error")

@reset.on_click
def acknowledge():
    flags["alarm"] = False
    flags["running"] = False
    state.set_state(tr("idle", owner="app"))
    temperature.set_state("42.0")
    logs.lines.append("09:00:06 告警已确认，等待重新启动")

work = ui.workspace(
    toolbar=ui.toolbar(start, stop, fault, reset, ui.settings()),
    left=ui.section(tr("params_title", owner="app"), ui.parameter_table(model=params, name="parameters")),
    center=ui.grid(
        ui.section(tr("power_title", owner="app"), power_view),
        ui.section(tr("thermal_title", owner="app"), thermal_view),
        columns=2, min_column_width=260),
    right=ui.section(tr("events_title", owner="app"), ui.log(logs, "lines", name="event_log", limit=80)),
    left_width=250, right_width=280)
app.show(ui.workbench(metrics=[voltage, current, temperature, target_readout], workspace=work, statusbar=ui.statusbar(state)))
app.run()
'''
MONITOR_LOCALES = {
    "zh-CN": {
        "title": "运行监视工作台", "state_label": "运行状态", "idle": "待机", "running": "运行中", "stopped": "已停止", "alarm": "超温告警",
        "voltage": "母线电压", "current": "输出电流", "temperature": "模块温度", "target_label": "目标温度", "setpoint": "目标温度",
        "start": "开始采集", "stop": "停止采集", "fault": "触发超温", "reset": "确认告警", "toast_fault": "超温告警：模块温度超过设定值",
        "target": "目标温度", "limit": "功率上限", "period": "采样周期", "mode": "控制模式", "auto": "自动", "manual": "手动",
        "params_title": "控制参数", "power_title": "功率趋势", "thermal_title": "温度趋势", "events_title": "事件日志",
    },
    "en-US": {
        "title": "Operations monitor", "state_label": "Run state", "idle": "Idle", "running": "Running", "stopped": "Stopped", "alarm": "Over-temperature",
        "voltage": "Bus voltage", "current": "Output current", "temperature": "Module temperature", "target_label": "Target temperature", "setpoint": "Setpoint",
        "start": "Start acquisition", "stop": "Stop acquisition", "fault": "Trigger over-temp", "reset": "Acknowledge alarm", "toast_fault": "Over-temperature alarm: module above setpoint",
        "target": "Target temperature", "limit": "Power limit", "period": "Sample period", "mode": "Control mode", "auto": "Auto", "manual": "Manual",
        "params_title": "Control parameters", "power_title": "Power trend", "thermal_title": "Temperature trend", "events_title": "Event log",
    },
}


def monitor_dashboard():
    project("monitor_dashboard", MONITOR_SOURCE, MONITOR_LOCALES)
    scene = "monitor_dashboard"
    with running("monitor_dashboard") as app:
        initial_reports = {}
        for size in SIZES:
            width, height = map(int, size.split("x"))
            report = check_clean(tree(app, size), scene, size)
            initial_reports[size] = report
            by = rows(report)
            settings = by["appearance.open"]
            assert settings["visible"] and settings["kind"] == "settings", (size, settings)
            for action in ("start", "stop", "fault", "reset_alarm"):
                row = by[action]
                assert row["visible"] and row["operable"], (size, action, row)
                assert row["rect"][1] < height * .25, (size, action, row["rect"])
                assert not overlaps(row["rect"], settings["rect"]), (size, action, row["rect"], settings["rect"])
            for metric in ("voltage", "current", "temperature", "target_readout"):
                row = by[metric]
                assert row["visible"] and row["rect"][1] < height * .35, (size, metric, row["rect"])
            assert by["run_state"]["visible"] and by["run_state"]["rect"][1] > height * .85, (size, by["run_state"]["rect"])
            assert by["power_trend"]["visible"] and by["thermal_trend"]["visible"], (size, "charts hidden")
            for chart in ("power_trend", "thermal_trend"):
                buttons = [row for cid, row in by.items() if cid.startswith(chart + ".") and row.get("kind") == "button" and row.get("visible")]
                assert buttons, (size, chart, "chart toolbar missing")
                ys = [row["rect"][1] for row in buttons]
                assert max(ys) - min(ys) <= 2, (size, chart, "chart toolbar wrapped into multiple rows", [(row["id"], row["rect"]) for row in buttons])
                more = by.get(chart + ".more")
                if more is not None:
                    assert more["visible"] and more["operable"] and "更多" in more["label"], (size, chart, more)
                    assert right(more["rect"]) <= right(by[chart]["rect"]) + 1 and bottom(more["rect"]) <= bottom(by[chart]["rect"]) + 1, (size, chart, more["rect"], by[chart]["rect"])
                else:
                    assert all(f"{chart}.{name}" in by for name in ("pause", "reset", "fft", "csv", "svg", "png")), (size, chart, "toolbar items missing without More")
            assert by["start"]["computed_style"]["backgroundColor"] == css_colour("dark", "accent")
            assert by["start"]["computed_style"]["color"] == css_colour("dark", "on_accent")
            assert by["stop"]["computed_style"]["backgroundColor"] == css_colour("dark", "raised")
            assert by["fault"]["computed_style"]["color"] == css_colour("dark", "danger") and "超温" in by["fault"]["label"]
            if "parameters" in by:
                assert "—" not in by["parameters"]["label"], (size, by["parameters"]["label"][:200])
            _, shot = capture(app, f"monitor-idle-dark-zh-{size}.png", size, "dark", "zh-CN", scene, "idle",
                               box=(25, 192, width - 320, min(height - 70, 450)), trace_tokens=("trace1", "trace2"))
            assert shot["mean_luma_box"] < 110, shot

        # Chart toolbars fold exports/spectrum into a labeled More menu instead of stacking rows.
        for size in ("1280x720", "960x540"):
            report = initial_reports[size]
            by = rows(report)
            for folded in ("power_trend.csv", "power_trend.svg", "power_trend.png"):
                assert folded not in by, (size, folded, "export should be folded into More")
            cli("ui", "click", "power_trend.more", "--app", app, "--size", size)
            time.sleep(.3)
            opened = check_clean(tree(app, size), scene, "chart-more-open-" + size)
            opened_by = rows(opened)
            for item in ("power_trend.fft", "power_trend.csv", "power_trend.svg", "power_trend.png"):
                row = opened_by[item]
                assert row["visible"] and row["operable"], (size, item, row)
                assert 0 <= row["rect"][0] and right(row["rect"]) <= int(size.split("x")[0]) + 1 and 0 <= row["rect"][1] and bottom(row["rect"]) <= int(size.split("x")[1]) + 1, (size, item, row["rect"])
            capture(app, f"monitor-chart-more-open-{size}.png", size, "dark", "zh-CN", scene, "chart More menu open")
            cli("ui", "click", "power_trend.more", "--app", app, "--size", size)
            time.sleep(.25)
            closed = check_clean(tree(app, size), scene, "chart-more-closed-" + size)
            assert not any(item in rows(closed) for item in ("power_trend.fft", "power_trend.csv", "power_trend.svg", "power_trend.png")), (size, "chart More menu did not close")

        cli("ui", "click", "thermal_trend.more", "--app", app, "--size", "960x540")
        time.sleep(.3)
        opened = check_clean(tree(app, "960x540"), scene, "thermal-more-open-960x540")
        thermal_reset = rows(opened).get("thermal_trend.reset")
        assert thermal_reset and thermal_reset["visible"] and thermal_reset["operable"], thermal_reset
        cli("ui", "click", "thermal_trend.reset", "--app", app, "--size", "960x540")
        time.sleep(.3)
        closed = check_clean(tree(app, "960x540"), scene, "thermal-more-reset-960x540")
        assert "thermal_trend.reset" not in rows(closed) and "thermal_trend.pause" in rows(closed), "thermal More action did not close the menu"

        # A real parameter draft edit remains reachable in the compact sidebar table.
        cli("ui", "set", "parameters.target", "43.0", "--app", app, "--size", "1280x720")
        time.sleep(.25)
        draft = check_clean(tree(app, "1280x720"), scene, "parameter-draft-1280x720")
        assert "—" not in rows(draft)["parameters"]["label"], rows(draft)["parameters"]["label"][:200]
        capture(app, "monitor-param-draft-dark-zh-1280x720.png", "1280x720", "dark", "zh-CN", scene, "parameter draft edited")
        cli("ui", "set", "parameters.target", "42.0", "--app", app, "--size", "1280x720")
        time.sleep(.2)

        # Real state changes via the visible controls: running -> alarm toast -> acknowledged.
        cli("ui", "click", "start", "--app", app)
        time.sleep(.45)
        report = check_clean(tree(app, "1280x720"), scene, "running-1280x720")
        by = rows(report)
        assert by["run_state"]["value"] == "运行中", by["run_state"]
        assert (by["voltage"]["value"], by["current"]["value"], by["temperature"]["value"]) == ("219.6", "1.62", "38.4"), (
            by["voltage"]["value"], by["current"]["value"], by["temperature"]["value"])
        assert by["run_state"]["computed_style"]["color"] == css_colour("dark", "success"), by["run_state"]["computed_style"]
        capture(app, "monitor-running-dark-zh-1280x720.png", "1280x720", "dark", "zh-CN", scene, "running")
        cli("ui", "click", "fault", "--app", app)
        time.sleep(.45)
        report = check_clean(tree(app, "1280x720"), scene, "alarm-1280x720")
        by = rows(report)
        assert by["run_state"]["value"] == "超温告警" and by["run_state"]["computed_style"]["color"] == css_colour("dark", "danger"), (by["run_state"]["value"], by["run_state"]["computed_style"])
        assert by["temperature"]["value"] == "67.2", by["temperature"]
        capture(app, "monitor-alarm-dark-zh-1280x720.png", "1280x720", "dark", "zh-CN", scene, "alarm toast")
        cli("ui", "click", "reset_alarm", "--app", app)
        time.sleep(.35)
        report = check_clean(tree(app, "1280x720"), scene, "reset-1280x720")
        assert rows(report)["run_state"]["value"] == "待机" and rows(report)["temperature"]["value"] == "42.0", rows(report)["temperature"]

        # Breakpoint probes: below 780 and above 1120 sidebars fold/unfold without cutting actions or charts.
        for size in BREAKPOINT_SIZES:
            report = check_clean(tree(app, size), scene, size)
            initial_reports[size] = report
            by = rows(report)
            assert by["appearance.open"]["visible"] and by["power_trend"]["visible"] and by["thermal_trend"]["visible"], (size, sorted(by))
            assert by["run_state"]["visible"], (size, "status not visible at breakpoint")
            capture(app, f"monitor-idle-dark-zh-{size}.png", size, "dark", "zh-CN", scene, "idle breakpoint")

        # Multiple same-kind chart instances keep distinct local namespaces and independent pause state.
        report = initial_reports["1280x720"]
        by = rows(report)
        assert "母线电压" in by["power_trend.channel-voltage"]["label"], by["power_trend.channel-voltage"]["label"]
        assert "目标温度" in by["thermal_trend.channel-setpoint"]["label"], by["thermal_trend.channel-setpoint"]["label"]
        power_ids = {cid for cid in by if cid.startswith("power_trend.")}
        thermal_ids = {cid for cid in by if cid.startswith("thermal_trend.")}
        assert {"power_trend.plot", "power_trend.pause", "thermal_trend.plot", "thermal_trend.pause"} <= power_ids | thermal_ids, (sorted(power_ids), sorted(thermal_ids))
        assert power_ids.isdisjoint(thermal_ids) and "power_trend.pause" in power_ids and "thermal_trend.pause" in thermal_ids
        power_pause_label = by["power_trend.pause"]["label"]
        thermal_pause_label = by["thermal_trend.pause"]["label"]
        cli("ui", "click", "power_trend.pause", "--app", app)
        time.sleep(.35)
        report = check_clean(tree(app, "1280x720"), scene, "chart-pause-1280x720")
        by = rows(report)
        assert by["power_trend.pause"]["label"] != power_pause_label, (power_pause_label, by["power_trend.pause"]["label"])
        assert by["thermal_trend.pause"]["label"] == thermal_pause_label, (thermal_pause_label, by["thermal_trend.pause"]["label"])
        cli("ui", "click", "power_trend.pause", "--app", app)
        time.sleep(.35)
        report = check_clean(tree(app, "1280x720"), scene, "chart-resume-1280x720")
        assert rows(report)["power_trend.pause"]["label"] == power_pause_label

        # Workspace navigation: collapsed side region opens on demand and restores center; no hard layout issue.
        for size in ("960x540", *BREAKPOINT_SIZES):
            width, height = map(int, size.split("x"))
            report = tree(app, size)
            region_ids = {row["id"]: row for row in report["controls"] if row.get("kind") == "region"}
            left_nav = next((rid for rid in region_ids if rid.endswith(".left")), None)
            right_nav = next((rid for rid in region_ids if rid.endswith(".right")), None)
            assert left_nav and right_nav, (size, sorted(region_ids))
            assert region_ids[left_nav]["visible"] and region_ids[right_nav]["visible"], (size, region_ids)
            cli("ui", "click", left_nav, "--app", app)
            time.sleep(.3)
            opened = tree(app, size)
            assert not opened["issues"], (size, "left", opened["issues"][:5])
            assert set(opened["unverified"]) <= {"power_trend", "thermal_trend"}, (size, "left", opened["unverified"])
            left_rows = rows(opened)
            assert "parameters" in left_rows and left_rows["parameters"]["visible"], (size, "left parameters not reachable", sorted(left_rows))
            assert "—" not in left_rows["parameters"]["label"], (size, "parameter values not shown", left_rows["parameters"]["label"][:160])
            if size == "960x540":
                capture(app, "monitor-sidebar-left-960x540.png", "960x540", "dark", "zh-CN", scene, "parameters sidebar open")
            cli("ui", "click", left_nav, "--app", app)
            time.sleep(.3)
            restored = check_clean(tree(app, size), scene, "left-restored-" + size)
            assert rows(restored)["power_trend"]["visible"] and rows(restored)["thermal_trend"]["visible"], (size, "center not restored")
            cli("ui", "click", right_nav, "--app", app)
            time.sleep(.3)
            toggled = tree(app, size)
            assert not toggled["issues"], (size, "right", toggled["issues"][:5])
            assert set(toggled["unverified"]) <= {"power_trend", "thermal_trend"}, (size, "right", toggled["unverified"])
            cli("ui", "click", right_nav, "--app", app)
            time.sleep(.3)
            restored = check_clean(tree(app, size), scene, "right-restored-" + size)
            restored_rows = rows(restored)
            assert restored_rows["power_trend"]["visible"] and restored_rows["thermal_trend"]["visible"], (size, "center not restored after right navigation")
            if width > 780:
                assert restored_rows["event_log"]["visible"], (size, "right sidebar not restored")

        switch(app, "light", "en-US")
        report = check_clean(tree(app, "1440x900"), scene, "light-en-1440x900")
        by = rows(report)
        assert by["start"]["label"] == "Start acquisition" and by["stop"]["label"] == "Stop acquisition", (by["start"]["label"], by["stop"]["label"])
        assert by["run_state"]["value"] in ("Idle", "Running", "Stopped", "Over-temperature"), by["run_state"]
        assert "Bus voltage" in by["power_trend.channel-voltage"]["label"], by["power_trend.channel-voltage"]["label"]
        assert "Setpoint" in by["thermal_trend.channel-setpoint"]["label"], by["thermal_trend.channel-setpoint"]["label"]
        _, shot = capture(app, "monitor-light-en-1440x900.png", "1440x900", "light", "en-US", scene, "idle after language switch",
                           box=(25, 192, 1120, 830), trace_tokens=("trace1", "trace2"))
        assert shot["mean_luma_box"] > 150, shot
        _, shot = capture(app, "monitor-light-en-960x540.png", "960x540", "light", "en-US", scene, "idle compact",
                           box=(25, 192, 640, 470), trace_tokens=("trace1", "trace2"))
        assert shot["mean_luma_box"] > 150, shot

        # Objective business-space checks (kept explicit; sparse synthetic probes are not judged by this rule).
        for size in ("960x540", "1280x720", "1920x1080"):
            report = initial_reports[size]
            by = rows(report)
            status_y = by["run_state"]["rect"][1]
            available = status_y - by["power_trend"]["rect"][1] - 24
            assert available > 120, (size, available)
            assert by["power_trend"]["rect"][3] >= available * .55, ("chart height leaves main area unused", size, by["power_trend"]["rect"], available)
            assert by["event_log"]["rect"][3] >= available * .55, ("log height leaves sidebar unused", size, by["event_log"]["rect"], available)


def monitor_tiny():
    """Minimum-size windows keep primary actions/status visible and scroll charts in one layer."""
    scene = "monitor_dashboard"
    with running("monitor_dashboard") as app:
        for size in ("480x320", "320x200"):
            width, height = map(int, size.split("x"))
            report = tree(app, size)
            assert not report["issues"], (size, report["issues"][:5])
            assert not report.get("warnings"), (size, "tiny layout warnings", report.get("warnings"))
            by = rows(report)
            for action in ("start", "stop", "fault", "reset_alarm", "appearance.open"):
                row = by[action]
                assert row["visible"] and row["operable"], (size, action, row)
                assert 0 <= row["rect"][0] and right(row["rect"]) <= width + 1 and 0 <= row["rect"][1] and bottom(row["rect"]) <= height + 1, (size, action, row["rect"])
            for metric in ("voltage", "current", "temperature", "target_readout"):
                row = by[metric]
                assert row["visible"] and 0 <= row["rect"][1] and bottom(row["rect"]) <= height + 1, (size, metric, row["rect"])
            assert by["run_state"]["visible"] and bottom(by["run_state"]["rect"]) <= height + 1, (size, by["run_state"])
            assert set(report.get("unverified") or ()) <= {"power_trend", "thermal_trend"}, (size, report.get("unverified"))
            for reason in report.get("unverified_reasons") or ():
                assert reason.get("reason") == "offscreen_or_scrolled", (size, reason)
            capture(app, f"monitor-tiny-dark-zh-{size}.png", size, "dark", "zh-CN", scene, "tiny initial")

            region_ids = {row["id"]: row for row in report["controls"] if row.get("kind") == "region"}
            left_nav = next((rid for rid in region_ids if rid.endswith(".left")), None)
            right_nav = next((rid for rid in region_ids if rid.endswith(".right")), None)
            assert left_nav and right_nav, (size, sorted(region_ids))
            cli("ui", "click", left_nav, "--app", app, "--size", size)
            time.sleep(.3)
            opened = tree(app, size)
            assert not opened["issues"], (size, "tiny left", opened["issues"][:5])
            assert "parameters" in rows(opened) and rows(opened)["parameters"]["visible"], (size, "tiny parameters not reachable")
            assert "—" not in rows(opened)["parameters"]["label"], (size, rows(opened)["parameters"]["label"][:160])
            if size == "480x320":
                cli("ui", "set", "parameters.target", "43.0", "--app", app, "--size", size)
                time.sleep(.25)
                capture(app, "monitor-tiny-480x320-params.png", size, "dark", "zh-CN", scene, "tiny parameter edit")
            cli("ui", "click", left_nav, "--app", app, "--size", size)
            time.sleep(.3)
            restored = tree(app, size)
            assert not restored["issues"], (size, "tiny left restore", restored["issues"][:5])
            assert rows(restored)["power_trend"]["visible"] and rows(restored)["thermal_trend"]["visible"], (size, "tiny center not restored")

            for chart in ("power_trend", "thermal_trend"):
                row = cli("ui", "reveal", chart, "--app", app, "--size", size)
                assert row["visible"] and row["operable"] and not row.get("offscreen"), (size, chart, row)
                assert row["rect"][3] >= 120, (size, chart, "chart too short", row["rect"])
                assert 0 <= row["rect"][1] and bottom(row["rect"]) <= height + 1, (size, chart, row["rect"])
                if chart == "power_trend":
                    capture(app, f"monitor-tiny-{size}-chart.png", size, "dark", "zh-CN", scene, "tiny chart revealed")


TERMINAL_SOURCE = '''from corig import App, tr, ui
from corig.resources.serial import Serial
from corig.traffic import Loopback, Terminal

peer = Loopback(lambda data: b"ACK:" + data)
port = Serial(simulation=peer)
model = Terminal(port)
flags = {"on": False}

def link_tone():
    return "success" if flags["on"] else "muted"

link = ui.value(tr("link_label", owner="app"), name="link_state", value=tr("disconnected", owner="app"), tone=link_tone)
connect = ui.button(tr("connect", owner="app"), name="connect", variant="filled")
disconnect = ui.button(tr("disconnect", owner="app"), name="disconnect")
app = App(tr("title", owner="app"), theme="dark", language="zh-CN",
          window=ui.window(width=960, height=540, min_width=320, min_height=200))

@connect.on_click
def open_link():
    if not flags["on"]:
        port.open()
        flags["on"] = True
        link.set_state(tr("connected", owner="app"))

@disconnect.on_click
def close_link():
    if flags["on"]:
        port.close()
        flags["on"] = False
        link.set_state(tr("disconnected", owner="app"))

rx = ui.receive(model, prefix="term_")
tx = ui.transmit(model, prefix="term_")
app.show(ui.terminal(port, model=model, name="term", toolbar=[connect, disconnect, link, ui.settings()], center=rx, bottom=tx))
app.run()
'''
TERMINAL_LOCALES = {
    "zh-CN": {"title": "串口终端验证台", "link_label": "连接状态", "disconnected": "未连接", "connected": "已连接",
              "connect": "连接回环", "disconnect": "断开连接"},
    "en-US": {"title": "Serial terminal bench", "link_label": "Link state", "disconnected": "Disconnected", "connected": "Connected",
              "connect": "Connect loopback", "disconnect": "Disconnect"},
}


def terminal_console():
    project("terminal_console", TERMINAL_SOURCE, TERMINAL_LOCALES)
    scene = "terminal_console"
    with running("terminal_console") as app:
        for size in ("480x320", "960x540", "1280x720", "1920x1080"):
            width, height = map(int, size.split("x"))
            report = check_terminal(tree(app, size), scene, size)
            by = rows(report)
            assert by["connect"]["visible"] and by["connect"]["operable"], (size, by["connect"])
            assert by["appearance.open"]["visible"] and right(by["appearance.open"]["rect"]) <= width + 1, (size, by["appearance.open"])
            assert by["link_state"]["value"] == "未连接" and by["link_state"]["computed_style"]["color"] == css_colour("dark", "muted"), (size, by["link_state"])
            log = next((row for row in report["controls"] if row["id"].endswith("_terminal") or row["kind"] == "log"), None)
            assert log and log["visible"], (size, "terminal log missing")
            assert log["rect"][3] > height * .2, (size, log["id"], log["rect"])
            capture(app, f"terminal-idle-dark-zh-{size}.png", size, "dark", "zh-CN", scene, "disconnected")
            send = next((row for row in report["controls"] if row["id"].endswith("_send")), None)
            if send is None:
                more = next((row for row in report["controls"] if row.get("kind") == "overflow"), None)
                assert more and more["visible"] and more["operable"] and more["label"] == "更多", (size, more, sorted(by))
                cli("ui", "click", more["id"], "--app", app)
                time.sleep(.3)
                opened = check_terminal(tree(app, size), scene, "send-overflow-open-" + size)
                opened_by = rows(opened)
                send = opened_by.get("term_send")
                assert send and send["visible"] and not send["operable"], (size, send)
                assert 0 <= send["rect"][0] and right(send["rect"]) <= width + 1 and 0 <= send["rect"][1] and bottom(send["rect"]) <= height + 1, (size, send["rect"])
                assert opened_by.get("term_stop", {}).get("visible") and not opened_by["term_stop"]["operable"], (size, opened_by.get("term_stop"))
                capture(app, f"terminal-idle-dark-zh-{size}-more-open.png", size, "dark", "zh-CN", scene, "send actions in More menu")
                cli("ui", "click", more["id"], "--app", app)
                time.sleep(.25)
                closed = check_terminal(tree(app, size), scene, "send-overflow-closed-" + size)
                assert "term_send" not in rows(closed), (size, "send action still visible after closing More")
            else:
                assert send["visible"] and not send["operable"], (size, send)
                assert 0 <= send["rect"][0] and right(send["rect"]) <= width + 1 and bottom(send["rect"]) <= height + 1, (size, send["rect"])

        cli("ui", "click", "connect", "--app", app)
        time.sleep(.35)
        report = check_clean(tree(app, "1280x720"), scene, "connected-1280x720")
        by = rows(report)
        assert by["link_state"]["value"] == "已连接" and by["link_state"]["computed_style"]["color"] == css_colour("dark", "success"), (by["link_state"]["value"], by["link_state"]["computed_style"])
        message = next((row for row in report["controls"] if row["id"].endswith("_message")), None)
        send = next((row for row in report["controls"] if row["id"].endswith("_send")), None)
        assert message and send, (sorted(by))
        cli("ui", "set", message["id"], "PING", "--app", app)
        time.sleep(.2)
        report = check_clean(tree(app, "1280x720"), scene, "send-ready-1280x720")
        send = next(row for row in report["controls"] if row["id"].endswith("_send"))
        assert send["visible"] and send["operable"], send
        cli("ui", "click", send["id"], "--app", app)
        time.sleep(.55)
        report = check_clean(tree(app, "1280x720"), scene, "after-send-1280x720")
        log = next(row for row in report["controls"] if row["kind"] == "log" or row["id"].endswith("_terminal"))
        assert "ACK:PING" in log["label"], log["label"][:500]
        received = next((row for row in report["controls"] if row["id"].endswith(".received") or row["id"].endswith("_received")), None)
        if received is not None:
            assert int(received["value"]) > 0, received
        capture(app, "terminal-connected-dark-zh-1280x720.png", "1280x720", "dark", "zh-CN", scene, "connected echo ACK:PING")

        # Narrow connected window: send and periodic-stop stay reachable through a readable More menu.
        report = check_terminal(tree(app, "480x320"), scene, "connected-narrow-480x320")
        by = rows(report)
        assert "term_send" not in by and "term_stop" not in by, "narrow connected send actions should start folded"
        more = next((row for row in report["controls"] if row.get("kind") == "overflow"), None)
        assert more and more["visible"] and more["operable"] and "更多" in more["label"], (more, sorted(by))
        assert by["term_message"]["operable"], by["term_message"]
        capture(app, "terminal-connected-dark-zh-480x320.png", "480x320", "dark", "zh-CN", scene, "connected narrow")
        cli("ui", "click", more["id"], "--app", app, "--size", "480x320")
        time.sleep(.3)
        opened = check_terminal(tree(app, "480x320"), scene, "send-overflow-open-connected-480x320")
        opened_by = rows(opened)
        send = opened_by.get("term_send")
        stop = opened_by.get("term_stop")
        assert send and send["visible"] and send["operable"], send
        assert stop and stop["visible"] and not stop["operable"], stop
        for row in (send, stop):
            assert 0 <= row["rect"][0] and right(row["rect"]) <= 481 and 0 <= row["rect"][1] and bottom(row["rect"]) <= 321, row["rect"]
        capture(app, "terminal-connected-dark-zh-480x320-more-open.png", "480x320", "dark", "zh-CN", scene, "connected send/stop in More")
        cli("ui", "click", "term_send", "--app", app, "--size", "480x320")
        time.sleep(.3)
        after = check_terminal(tree(app, "480x320"), scene, "send-after-overflow-480x320")
        after_by = rows(after)
        assert "term_send" not in after_by and "term_stop" not in after_by, "send action menu did not close"
        log = next(row for row in after["controls"] if row["kind"] == "log" or row["id"].endswith("_terminal"))
        assert "ACK:PING" in log["label"], log["label"][:500]

        cli("ui", "set", "term_period", "200", "--app", app, "--size", "480x320")
        time.sleep(.2)
        more = next(row for row in after["controls"] if row.get("kind") == "overflow")
        cli("ui", "click", more["id"], "--app", app, "--size", "480x320")
        time.sleep(.25)
        periodic_open = check_terminal(tree(app, "480x320"), scene, "periodic-send-open-480x320")
        assert rows(periodic_open).get("term_send", {}).get("operable"), rows(periodic_open).get("term_send")
        cli("ui", "click", "term_send", "--app", app, "--size", "480x320")
        time.sleep(.55)
        periodic = check_terminal(tree(app, "480x320"), scene, "periodic-running-480x320")
        log = next(row for row in periodic["controls"] if row["kind"] == "log" or row["id"].endswith("_terminal"))
        assert log["label"].count("ACK:PING") >= 2, log["label"][:500]
        more = next(row for row in periodic["controls"] if row.get("kind") == "overflow")
        cli("ui", "click", more["id"], "--app", app, "--size", "480x320")
        time.sleep(.25)
        stop_open = check_terminal(tree(app, "480x320"), scene, "periodic-stop-open-480x320")
        stop = rows(stop_open).get("term_stop")
        assert stop and stop["visible"] and stop["operable"], stop
        assert 0 <= stop["rect"][0] and right(stop["rect"]) <= 481 and 0 <= stop["rect"][1] and bottom(stop["rect"]) <= 321, stop["rect"]
        capture(app, "terminal-periodic-stop-dark-zh-480x320.png", "480x320", "dark", "zh-CN", scene, "periodic stop in More")
        cli("ui", "click", "term_stop", "--app", app, "--size", "480x320")
        time.sleep(.3)
        stopped = check_terminal(tree(app, "480x320"), scene, "periodic-stopped-480x320")
        assert "term_stop" not in rows(stopped) and "term_send" not in rows(stopped), "periodic stop menu did not close"
        cli("ui", "set", "term_period", "0", "--app", app, "--size", "480x320")

        switch(app, "light", "en-US")
        report = check_clean(tree(app, "1280x720"), scene, "light-en-1280x720")
        by = rows(report)
        assert by["connect"]["label"] == "Connect loopback" and by["link_state"]["label"] == "Link state", (by["connect"]["label"], by["link_state"]["label"])
        assert by["link_state"]["value"] == "Connected", by["link_state"]
        log = next(row for row in report["controls"] if row["kind"] == "log" or row["id"].endswith("_terminal"))
        assert "ACK:PING" in log["label"], "received data must persist across theme/language switch"
        capture(app, "terminal-connected-light-en-1280x720.png", "1280x720", "light", "en-US", scene, "connected echo after theme/language switch")
        capture(app, "terminal-connected-light-en-960x540.png", "960x540", "light", "en-US", scene, "connected compact")
        switch(app, "dark", "zh-CN")


def main():
    minimal_metrics()
    minimal_natural()
    custom_workbench()
    adaptive_actions()
    settings_slot_and_off()
    alert_and_overlays()
    terminal_console()
    monitor_dashboard()
    monitor_tiny()


def write_report(status, error=None):
    target_after = executable_info()
    summary = {
        "suite": "beta10_ui", "checked_at": time.strftime("%Y-%m-%d %H:%M:%S"),
        "status": status, "error": error,
        "target_before": TARGET_BEFORE, "target_after": target_after,
        "target_unchanged": TARGET_BEFORE["sha256"] == target_after["sha256"],
        "design_scope": "objective geometry/state/theme checks plus explicitly inspected screenshots; no aesthetic scorer",
        "screenshots": SCREENSHOTS, "checks": CHECKS, "events": EVENTS,
    }
    (out / "summary.json").write_text(json.dumps(summary, ensure_ascii=False, indent=2), "utf8")


if __name__ == "__main__":
    status = "passed"
    error = None
    try:
        main()
        print("Beta 10 official default-UI screenshot regression passed", flush=True)
    except BaseException:
        import traceback
        status = "failed"
        error = traceback.format_exc()
        raise
    finally:
        cleanup()
        write_report(status, error)
