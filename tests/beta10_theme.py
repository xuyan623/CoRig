"""Beta 10 default theme, design-token and representative rendered screenshot checks."""
import json
import os
from pathlib import Path
import subprocess
import sys
import time
import tomllib

from evidence import workspace

ROOT = Path(__file__).resolve().parents[1]
if len(sys.argv) > 1:
    target = Path(sys.argv[1]).resolve(strict=True)
    kit = target if target.is_dir() else target.parent
    exe = target if target.is_file() else kit / "corig.exe"
else:
    kit = ROOT / "build/host/Release"
    exe = kit / "corig.exe"
sdk = kit / "sdk" if (kit / "sdk").is_dir() else ROOT / "sdk"
themes_dir = kit / "themes" if (kit / "themes").is_dir() else ROOT / "themes"
web_dir = kit / "web" if (kit / "web").is_dir() else ROOT / "web"
if not exe.is_file():
    raise SystemExit(f"Missing candidate executable: {exe}")
out = workspace()
env = {key: value for key, value in os.environ.items() if not key.startswith("CORIG_")}
env.update(CORIG_SCOPE=out.name, CORIG_DATA=str(out / "data"),
           USERPROFILE=str(out / "user"), LOCALAPPDATA=str(out / "profile"), PYTHONDONTWRITEBYTECODE="1")
os.environ.update(CORIG_SCOPE=out.name, CORIG_DATA=str(out / "data"))
sys.path.insert(0, str(sdk))

import themes

DEFAULT_COLORS = {
    "dark": {
        "background": "#151515", "surface": "#1c1c1c", "raised": "#262626",
        "border": "#353535", "text": "#e8e8e8", "muted": "#a0a0a0",
        "accent": "#ededed", "on_accent": "#181818", "success": "#55be91",
        "warning": "#ddb05c", "danger": "#ed7075",
        "input": "#191919", "hover": "#303030",
    },
    "light": {
        "background": "#f7f7f7", "surface": "#ffffff", "input": "#ffffff",
        "border": "#dedede", "text": "#202020", "muted": "#686868",
        "accent": "#202020", "on_accent": "#ffffff", "success": "#167550",
        "warning": "#956000", "danger": "#b92f3b",
        "raised": "#f3f3f3", "hover": "#ededed",
    },
}

for mode, expected in DEFAULT_COLORS.items():
    colors = tomllib.loads((themes_dir / (mode + ".toml")).read_text("utf8"))["colors"]
    for token, value in expected.items():
        assert colors[token].lower() == value, (mode, token, colors[token], value)
    for key in ("background", "surface", "raised", "input", "border", "hover", "accent", "on_accent"):
        assert len(set(bytes.fromhex(colors[key][1:]))) == 1, (mode, key, colors[key])
    report = themes.audit(mode)
    assert not report["failures"], report["failures"]
    assert report["ratios"]["text/surface"] >= 7, report["ratios"]
    assert report["ratios"]["accent/surface"] >= 4.5, report["ratios"]
    assert min(value for key, value in report["ratios"].items() if key.startswith("trace")) >= 5, report["ratios"]
assert not themes.audit("graphite")["failures"]
assert abs(themes.contrast("#000000", "#ffffff") - 21) < 1e-6

brand = out / "brand.toml"
brand.write_text('id="brand"\nextends="dark"\n[colors]\naccent="#c2410c"\n', "utf8")
overridden = themes.palette("brand", source=brand)
assert overridden["accent"] == "#c2410c" and overridden["background"] == "#151515" and overridden["mode"] == "dark"
assert themes.contrast(overridden["on_accent"], overridden["accent"]) >= 4.5
for accent in ("#777777", "#ffee00", "#123456"):
    chosen = themes.palette("dark", accent)
    assert chosen["accent"] == accent
    assert themes.contrast(chosen["on_accent"], accent) >= 4.5, (accent, chosen["on_accent"])

css = (web_dir / "controls.html").read_text("utf8")
theme_js = (web_dir / "theme.js").read_text("utf8")
for marker in (
    "Beta 10 official default visual language",
    "section.layout.group:not(.readings):not(.metrics){background:transparent",
    "gap:0;padding:0;background:transparent",
    "border-left:3px solid var(--border)",
    ".layout.readings{grid-template-columns:repeat(auto-fit,minmax(min(128px,100%),1fr))}",
    ".layout.column{align-content:start}",
):
    assert marker in css, marker
assert "dataset.overlay='tooltip'" in theme_js
assert "var(--elevation" in theme_js and "var(--control_height,32px)" in theme_js
decorative = [line for line in css.splitlines() if "gradient(" in line
              and "input[type=range]" not in line and ".rail{" not in line]
assert not decorative, decorative

probe = out / "probe"
locales = probe / "locales"
locales.mkdir(parents=True)
(locales / "zh-CN.toml").write_text("\n".join([
    'app = "Beta10 视觉探针"', 'readings = "实时读数"', 'voltage = "电压"', 'current = "电流"',
    'temperature = "温度"', 'settings = "采集设置"', 'mode = "运行模式"', 'auto = "自动"', 'manual = "手动"',
    'hot = "高温报警"', 'refresh = "刷新数据"', 'apply = "应用设置"', 'clear = "清空记录"',
    'help = "帮助可通过提示按需查看"', '',
]), "utf8")
(locales / "en-US.toml").write_text("\n".join([
    'app = "Beta10 Visual Probe"', 'readings = "Live readings"', 'voltage = "Voltage"', 'current = "Current"',
    'temperature = "Temperature"', 'settings = "Acquisition"', 'mode = "Mode"', 'auto = "Auto"', 'manual = "Manual"',
    'hot = "High temperature"', 'refresh = "Refresh"', 'apply = "Apply settings"', 'clear = "Clear record"',
    'help = "Help is available on demand from tooltips"', '',
]), "utf8")
(probe / "main.py").write_text("\n".join([
    "from corig import App, tr, ui",
    'app = App(tr("app", owner="app"), theme="dark", language="zh-CN", theme_switch=False, window=ui.window(width=1280, height=800, min_width=760, min_height=520))',
    'mode = ui.select(tr("mode", owner="app"), {"auto": tr("auto", owner="app"), "manual": tr("manual", owner="app")}, name="mode", value="auto")',
    'hot = ui.switch(tr("hot", owner="app"), name="hot", value=False)',
    'refresh = ui.button(tr("refresh", owner="app"), name="refresh")',
    'apply = ui.button(tr("apply", owner="app"), name="apply", variant="filled")',
    'clear = ui.button(tr("clear", owner="app"), name="clear", color="danger")',
    'band = ui.group(tr("readings", owner="app"), ui.value(tr("voltage", owner="app"), name="voltage", value="24.0", unit="V"), ui.value(tr("current", owner="app"), name="current", value="1.25", unit="A", tone="success"), ui.value(tr("temperature", owner="app"), name="temperature", value="68.2", unit="°C", tone="warning"))',
    'settings = ui.group(tr("settings", owner="app"), ui.row(mode, hot), ui.caption(tr("help", owner="app")))',
    "app.show(ui.workspace(toolbar=ui.toolbar(refresh, apply, clear), center=ui.column(band, settings)))",
    "app.run()", "",
]), "utf8")

def cli(*args):
    result = subprocess.run([str(exe), *args], cwd=out, env=env, capture_output=True, timeout=120)
    assert result.returncode == 0, (args, result.stderr.decode("utf8", "replace")[-1500:])
    return json.loads(result.stdout)

def rgb(value):
    return "rgb(" + ", ".join(str(int(value[index:index+2], 16)) for index in (1, 3, 5)) + ")"

app = cli("run", str(probe), "--hidden")["app"]
try:
    cli("theme", "set", "dark", "--app", app)
    tree = cli("ui", "tree", "--app", app, "--size", "1280x720")
    assert not tree["issues"] and not tree["unverified"], (tree["issues"], tree["unverified"])
    dark = themes.palette("dark")
    rows = {row["id"]: row for row in tree["controls"]}
    assert rows["refresh"]["computed_style"]["backgroundColor"] == rgb(dark["raised"])
    assert rows["refresh"]["computed_style"]["borderColor"] == rgb(dark["border"])
    assert rows["refresh"]["computed_style"]["color"] == rgb(dark["text"])
    assert rows["apply"]["computed_style"]["backgroundColor"] == rgb(dark["accent"])
    assert rows["apply"]["computed_style"]["color"] == rgb(dark["on_accent"])
    assert rows["clear"]["computed_style"]["color"] == rgb(dark["danger"])
    assert rows["clear"]["computed_style"]["borderColor"] == rgb(dark["danger"])
    assert rows["clear"]["label"] == "清空记录"
    assert rows["voltage"]["computed_style"]["color"] == rgb(dark["text"])
    assert rows["current"]["computed_style"]["color"] == rgb(dark["success"])
    assert rows["temperature"]["computed_style"]["color"] == rgb(dark["warning"])
    assert rows["mode"]["computed_style"]["backgroundColor"] == rgb(dark["input"])
    labels = [row["label"] for row in tree["controls"]]
    assert all(labels) and not any("[app]" in label or "Beta10" in label for label in labels), labels
    assert rows["voltage"]["rect"][1] == rows["current"]["rect"][1] == rows["temperature"]["rect"][1]
    assert rows["voltage"]["rect"][0] < rows["current"]["rect"][0] < rows["temperature"]["rect"][0]
    sizes = ("960x540", "1010x623", "1280x720", "1440x900", "1920x1080")
    for size in sizes:
        path = out / f"dark-zh-{size}.png"
        cli("capture", "--app", app, "--size", size, "--output", str(path))
        assert path.is_file() and path.stat().st_size > 10000
    cli("theme", "set", "light", "--app", app)
    cli("language", "set", "en-US", "--app", app)
    time.sleep(.4)
    tree = cli("ui", "tree", "--app", app, "--size", "1280x720")
    assert tree["locale"] == "en-US" and not tree["issues"] and not tree["unverified"]
    light = themes.palette("light")
    rows = {row["id"]: row for row in tree["controls"]}
    assert [(row["id"], row["label"]) for row in tree["controls"]][:3] == [("refresh", "Refresh"), ("apply", "Apply settings"), ("clear", "Clear record")]
    assert rows["voltage"]["label"] == "Voltage" and rows["temperature"]["label"] == "Temperature"
    assert rows["refresh"]["computed_style"]["backgroundColor"] == rgb(light["raised"])
    assert rows["refresh"]["computed_style"]["color"] == rgb(light["text"])
    assert rows["apply"]["computed_style"]["backgroundColor"] == rgb(light["accent"])
    assert rows["clear"]["computed_style"]["color"] == rgb(light["danger"])
    assert rows["voltage"]["computed_style"]["color"] == rgb(light["text"])
    assert rows["current"]["computed_style"]["color"] == rgb(light["success"])
    assert rows["temperature"]["computed_style"]["color"] == rgb(light["warning"])
    for size in sizes:
        path = out / f"light-en-{size}.png"
        cli("capture", "--app", app, "--size", size, "--output", str(path))
        assert path.is_file() and path.stat().st_size > 10000
    cli("theme", "set", "dark", "--app", app)
    time.sleep(.3)
    cli("capture", "--app", app, "--size", "1010x623", "--output", str(out / "dark-en-1010x623.png"))
    cli("theme", "set", "light", "--app", app)
    cli("language", "set", "zh-CN", "--app", app)
    time.sleep(.4)
    cli("capture", "--app", app, "--size", "1010x623", "--output", str(out / "light-zh-1010x623.png"))
    check = cli("ui", "check", "--app", app, "--size", "1010x623")
    assert check.get("ok") and not check.get("issues"), check
    from PIL import Image
    for name, mode in [("dark-zh-960x540.png", "dark"), ("light-en-1920x1080.png", "light"),
                       ("dark-en-1010x623.png", "dark"), ("light-zh-1010x623.png", "light")]:
        with Image.open(out / name) as image:
            pixel = image.convert("RGB").getpixel((2, 2))
        actual = themes.palette(mode)["background"]
        expected = tuple(int(actual[index:index+2], 16) for index in (1, 3, 5))
        assert pixel == expected, (name, pixel, expected)
finally:
    cli("stop", "--app", app)

# A visible localized toast must follow language-only switches without a new notice event.
toast_probe = out / "toast_probe"
(toast_probe / "locales").mkdir(parents=True)
(toast_probe / "locales" / "zh-CN.toml").write_text("\n".join([
    'app = "Toast Probe"', 'ack = "确认告警"', 'status = "状态正常"',
    'toast_fault = "超温告警：模块温度超过设定值"', '',
]), "utf8")
(toast_probe / "locales" / "en-US.toml").write_text("\n".join([
    'app = "Toast Probe"', 'ack = "Acknowledge alert"', 'status = "Status normal"',
    'toast_fault = "Over-temperature alarm: module above setpoint"', '',
]), "utf8")
(toast_probe / "main.py").write_text("\n".join([
    "from corig import App, tr, ui",
    'app = App(tr("app", owner="app"), theme="dark", language="zh-CN", theme_switch=False, window=ui.window(width=960, height=540, min_width=480, min_height=360))',
    'ack = ui.button(tr("ack", owner="app"), name="ack")',
    'app.show(ui.column(ui.caption(tr("status", owner="app")), ack))',
    'app.notify(tr("toast_fault", owner="app"), level="error")',
    "app.run()", "",
]), "utf8")
toast_app = cli("run", str(toast_probe), "--hidden")["app"]
try:
    from PIL import Image, ImageChops
    def bottom_strip(path):
        with Image.open(path) as image:
            rgb_image = image.convert("RGB")
            scale = rgb_image.height / 540
            return rgb_image.crop((0, int((540 - 48) * scale), rgb_image.width, rgb_image.height))
    cli("ui", "tree", "--app", toast_app, "--size", "960x540")
    cli("capture", "--app", toast_app, "--size", "960x540", "--output", str(out / "toast-zh-960x540.png"))
    before = bottom_strip(out / "toast-zh-960x540.png")
    danger = tuple(int(themes.palette("dark")["danger"][index:index+2], 16) for index in (1, 3, 5))
    def danger_pixels(strip):
        return sum(count for count, color in (strip.getcolors(strip.width * strip.height) or []) if color == danger)
    assert danger_pixels(before) > 50, "error toast is not visible"
    cli("language", "set", "en-US", "--app", toast_app)
    time.sleep(.35)
    tree = cli("ui", "tree", "--app", toast_app, "--size", "960x540")
    assert tree["locale"] == "en-US" and not tree["issues"], tree["issues"]
    labels = {row["id"]: row["label"] for row in tree["controls"]}
    assert labels["ack"] == "Acknowledge alert", labels
    cli("capture", "--app", toast_app, "--size", "960x540", "--output", str(out / "toast-en-960x540.png"))
    after = bottom_strip(out / "toast-en-960x540.png")
    assert ImageChops.difference(before, after).getbbox(), "a language-only switch left the visible toast stale"
    assert danger_pixels(after) > 50, "error toast disappeared after language switch"
    cli("language", "set", "zh-CN", "--app", toast_app)
    time.sleep(.35)
    cli("capture", "--app", toast_app, "--size", "960x540", "--output", str(out / "toast-zh-restored-960x540.png"))
    restored = bottom_strip(out / "toast-zh-restored-960x540.png")
    assert not ImageChops.difference(before, restored).getbbox(), "toast did not return to its original language/content"
finally:
    cli("stop", "--app", toast_app)

print("Beta 10 theme contrast, design tokens, computed styles, 15 rendered screenshots and live toast localization passed")
