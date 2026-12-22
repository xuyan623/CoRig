"""Beta 9 round 4 layout checks: readout cards, compact viewports, desk height and workspace panes."""
import json
import math
import os
from pathlib import Path
import subprocess
import sys
import tomllib

from PIL import Image

from evidence import workspace

target = Path(sys.argv[1]).resolve(strict=True)
exe = target if target.is_file() else target / "corig.exe"
kit = exe.parent
out = workspace()
env = dict(os.environ, LOCALAPPDATA=str(out / "profile"), USERPROFILE=str(out / "user"),
           CORIG_DATA=str(out / "data"), CORIG_SCOPE=out.name)


def cli(*args):
    """Run one candidate command and require a zero exit with a JSON receipt."""
    result = subprocess.run([str(exe), *map(str, args)], cwd=out, env=env,
                            capture_output=True, timeout=120)
    assert result.returncode == 0, (args, result.stderr.decode("utf8", "replace")[-1200:])
    return json.loads(result.stdout)


def project(name, source):
    folder = out / name
    folder.mkdir()
    (folder / "main.py").write_text(source, "utf8")
    return folder


def start(folder):
    return cli("run", folder, "--hidden")["app"]


def tree(app, size):
    return cli("ui", "tree", "--app", app, "--size", size)


def controls(report):
    return {row["id"]: row for row in report["controls"]}


def clean(report):
    assert not report["issues"], report["issues"][:5]
    assert not report["unverified"], report["unverified"]


def inside(row, width, height):
    x, y, w, h = row["rect"]
    return row.get("visible") and not row.get("offscreen") and x >= 0 and y >= 0 \
        and x + w <= width + 1 and y + h <= height + 1


def navigation(rows, side):
    found = [row for row in rows.values() if row.get("navigation") and row.get("kind") == "region"
             and row["id"].endswith("." + side)]
    assert len(found) == 1, found
    return found[0]["id"]


def resizer(rows, side):
    found = [row for key, row in rows.items() if key.endswith("." + side + "_resizer")]
    assert len(found) == 1, found
    return found[0]


def theme_color(mode, name):
    path = kit / "themes" / (mode + ".toml")
    if not path.is_file():
        path = Path(__file__).resolve().parents[1] / "themes" / (mode + ".toml")
    data = tomllib.loads(path.read_text("utf8"))
    return tuple(bytes.fromhex(data["colors"][name][1:]))


def capture(app, size, name):
    report = tree(app, size)
    clean(report)
    path = out / name
    info = cli("capture", "--app", app, "--size", size, "--output", path)
    with Image.open(path) as image:
        rgb = image.convert("RGB")
    return rgb, controls(report), report, info


def at(rgb, report, x, y):
    width, height = report["size"]
    sx, sy = rgb.width / width, rgb.height / height
    return rgb.getpixel((max(0, min(rgb.width - 1, round(x * sx))),
                         max(0, min(rgb.height - 1, round(y * sy)))))


def theme_line(rgb, report, rect, color, label="control"):
    """Find a continuous vertical run of a theme color near the control's actual boundary."""
    width, height = report["size"]
    sx, sy = rgb.width / width, rgb.height / height
    left, top, w, h = rect
    x0 = max(0, math.floor((left - 48) * sx))
    x1 = min(rgb.width - 1, math.ceil((left + 4) * sx))
    y0 = max(0, math.floor((top - 36) * sy))
    y1 = min(rgb.height - 1, math.ceil((top + h + 36) * sy))
    minimum = max(8, round(h * sy))
    candidates = []
    for x in range(x0, x1 + 1):
        start = None
        for y in range(y0, y1 + 1):
            match = rgb.getpixel((x, y)) == color
            if match and start is None:
                start = y
            elif not match and start is not None:
                run = y - start
                if run >= minimum:
                    candidates.append((run, x, start, y - 1))
                start = None
        if start is not None:
            run = y1 - start + 1
            if run >= minimum:
                candidates.append((run, x, start, y1))
    if not candidates:
        runs = []
        for x in range(x0, x1 + 1):
            start = y0
            current = rgb.getpixel((x, y0))
            for y in range(y0 + 1, y1 + 1):
                pixel = rgb.getpixel((x, y))
                if pixel != current:
                    if y - start >= minimum // 2:
                        runs.append((y - start, x, start, y - 1, current))
                    start, current = y, pixel
            if y1 + 1 - start >= minimum // 2:
                runs.append((y1 + 1 - start, x, start, y1, current))
        runs.sort(reverse=True)
        samples = {}
        for dx in (-32, -24, -16, -12, 0):
            px = max(0, min(rgb.width - 1, round((left + dx) * sx)))
            py = max(0, min(rgb.height - 1, round((top + h / 2) * sy)))
            samples[dx] = rgb.getpixel((px, py))
        raise AssertionError(
            f"{label} theme line missing: expected {color}; image={rgb.size}; viewport={report['size']}; "
            f"scale=({sx:.3f},{sy:.3f}); control={rect}; search=({x0},{y0})-({x1},{y1}); "
            f"min_run={minimum}; longest_uniform={runs[:5]}; samples={samples}")
    candidates.sort(reverse=True)
    run, x, start, end = candidates[0]
    return {"x": x, "y0": start, "y1": end, "length": run, "columns": len(candidates)}


def workspace_behavior():
    folder = project("workspace", '''from corig import App,ui
app=App("Round 4 workspace",window=ui.window(width=1280,height=720,min_width=320,min_height=200))
left=ui.column(ui.button("Left probe",name="left_probe",width="fill"))
right=ui.column(ui.button("Right probe",name="right_probe",width="fill"))
center=ui.column(ui.button("Center probe",name="center_probe",width="fill"),ui.value("Center value",name="center_value",value="ready"))
app.show(ui.workspace(toolbar=ui.toolbar(ui.button("Run",name="run_action")),left=left,center=center,right=right,
    left_width=280,left_min_width=200,left_max_width=380,
    right_width=320,right_min_width=220,right_max_width=420))
app.run()
''')
    app = start(folder)
    try:
        report = tree(app, "1280x720")
        clean(report)
        rows = controls(report)
        assert abs(rows["left_probe"]["rect"][2] - 258) <= 2, rows["left_probe"]["rect"]
        assert abs(rows["right_probe"]["rect"][2] - 298) <= 2, rows["right_probe"]["rect"]
        assert abs(rows["center_probe"]["rect"][2] - 630) <= 3, rows["center_probe"]["rect"]
        left_nav, right_nav = navigation(rows, "left"), navigation(rows, "right")
        assert rows[left_nav]["expanded"] == rows[right_nav]["expanded"] == "true"
        # Wide panes collapse and restore without remounting or losing their configured widths.
        cli("ui", "click", left_nav, "--app", app)
        report = tree(app, "1280x720")
        clean(report)
        rows = controls(report)
        assert "left_probe" not in rows and "center_probe" in rows
        assert rows[left_nav]["expanded"] == "false"
        assert abs(rows["center_probe"]["rect"][2] - 918) <= 3, rows["center_probe"]["rect"]
        assert abs(rows["right_probe"]["rect"][2] - 298) <= 2
        cli("ui", "click", left_nav, "--app", app)
        report = tree(app, "1280x720")
        clean(report)
        rows = controls(report)
        assert abs(rows["left_probe"]["rect"][2] - 258) <= 2
        cli("ui", "click", right_nav, "--app", app)
        report = tree(app, "1280x720")
        clean(report)
        rows = controls(report)
        assert "right_probe" not in rows and "center_probe" in rows
        assert rows[right_nav]["expanded"] == "false"
        assert abs(rows["center_probe"]["rect"][2] - 958) <= 3, rows["center_probe"]["rect"]
        cli("ui", "click", right_nav, "--app", app)
        # Medium width keeps the right pane, folds the left pane and can open it over the center.
        report = tree(app, "900x600")
        clean(report)
        rows = controls(report)
        assert "left_probe" not in rows and "right_probe" in rows and "center_probe" in rows
        assert abs(rows["right_probe"]["rect"][2] - 298) <= 2
        assert abs(rows["center_probe"]["rect"][2] - 538) <= 3, rows["center_probe"]["rect"]
        cli("ui", "click", left_nav, "--app", app)
        report = tree(app, "900x600")
        clean(report)
        rows = controls(report)
        assert "left_probe" in rows and "center_probe" not in rows and "right_probe" in rows
        assert abs(rows["left_probe"]["rect"][2] - 538) <= 3, rows["left_probe"]["rect"]
        cli("ui", "click", left_nav, "--app", app)
        report = tree(app, "900x600")
        clean(report)
        assert "center_probe" in controls(report) and "left_probe" not in controls(report)
        # Narrow width exposes one full pane at a time and returns to the center on a second click.
        report = tree(app, "640x480")
        clean(report)
        rows = controls(report)
        assert "center_probe" in rows and "left_probe" not in rows and "right_probe" not in rows
        cli("ui", "click", left_nav, "--app", app)
        report = tree(app, "640x480")
        clean(report)
        rows = controls(report)
        assert "left_probe" in rows and "center_probe" not in rows and "right_probe" not in rows
        assert inside(rows["left_probe"], 640, 480)
        cli("ui", "click", right_nav, "--app", app)
        report = tree(app, "640x480")
        clean(report)
        rows = controls(report)
        assert "right_probe" in rows and "left_probe" not in rows and "center_probe" not in rows
        assert inside(rows["right_probe"], 640, 480)
        cli("ui", "click", right_nav, "--app", app)
        report = tree(app, "640x480")
        clean(report)
        rows = controls(report)
        assert "center_probe" in rows and "right_probe" not in rows
        # Pointer drag resizes the left pane and clamps at the configured maximum.
        report = tree(app, "1280x720")
        clean(report)
        rows = controls(report)
        left_grip, right_grip = resizer(rows, "left"), resizer(rows, "right")
        y = max(8, left_grip["rect"][3] // 2)
        cli("ui", "drag", left_grip["id"], f"4,{y},64,{y}", "--app", app)
        report = tree(app, "1280x720")
        clean(report)
        rows = controls(report)
        assert abs(rows["left_probe"]["rect"][2] - 318) <= 3, rows["left_probe"]["rect"]
        assert abs(rows["right_probe"]["rect"][2] - 298) <= 2
        cli("ui", "drag", left_grip["id"], f"4,{y},404,{y}", "--app", app)
        report = tree(app, "1280x720")
        clean(report)
        rows = controls(report)
        assert abs(rows["left_probe"]["rect"][2] - 358) <= 3, rows["left_probe"]["rect"]
        # Keyboard resize, limits and reset remain available on the separator.
        cli("ui", "key", left_grip["id"], "ArrowLeft", "--app", app)
        report = tree(app, "1280x720")
        clean(report)
        assert abs(controls(report)["left_probe"]["rect"][2] - 342) <= 2
        cli("ui", "key", left_grip["id"], "End", "--app", app)
        report = tree(app, "1280x720")
        clean(report)
        assert abs(controls(report)["left_probe"]["rect"][2] - 358) <= 2
        cli("ui", "key", left_grip["id"], "Home", "--app", app)
        report = tree(app, "1280x720")
        clean(report)
        rows = controls(report)
        assert abs(rows["left_probe"]["rect"][2] - 178) <= 2, rows["left_probe"]["rect"]
        # Dragging the right separator left grows the right pane; width survives a viewport change.
        right_y = max(8, right_grip["rect"][3] // 2)
        cli("ui", "drag", right_grip["id"], f"4,{right_y},-56,{right_y}", "--app", app)
        report = tree(app, "1280x720")
        clean(report)
        rows = controls(report)
        assert abs(rows["right_probe"]["rect"][2] - 358) <= 3, rows["right_probe"]["rect"]
        assert abs(rows["left_probe"]["rect"][2] - 178) <= 2
        report = tree(app, "1440x900")
        clean(report)
        rows = controls(report)
        assert abs(rows["left_probe"]["rect"][2] - 178) <= 2
        assert abs(rows["right_probe"]["rect"][2] - 358) <= 3
        assert abs(rows["center_probe"]["rect"][2] - 810) <= 3, rows["center_probe"]["rect"]
    finally:
        cli("stop", "--app", app)


def workspace_limits():
    folder = project("limits", '''from corig import App,ui
app=App("Round 4 limits",window=ui.window(width=1280,height=720,min_width=320,min_height=200))
wide=ui.switch("Wide",name="wide",value=False)
left=ui.column(ui.button("L",name="lp",width="fill"))
right=ui.column(ui.button("R",name="rp",width="fill"))
center=ui.column(ui.button("C",name="cp",width="fill"))
app.show(ui.workspace(toolbar=ui.toolbar(wide),center=center,left=left,right=right,
    left_width=lambda:300 if wide.value else 200,left_min_width=200,left_max_width=300,
    right_width=400,right_min_width=220,right_max_width=400))
app.run()
''')
    app = start(folder)
    try:
        report = tree(app, "1280x720")
        clean(report)
        rows = controls(report)
        assert abs(rows["lp"]["rect"][2] - 178) <= 2, rows["lp"]["rect"]
        assert abs(rows["rp"]["rect"][2] - 378) <= 2, rows["rp"]["rect"]
        assert abs(rows["cp"]["rect"][2] - 630) <= 3, rows["cp"]["rect"]
        cli("ui", "set", "wide", "true", "--app", app)
        report = tree(app, "1280x720")
        clean(report)
        rows = controls(report)
        assert abs(rows["lp"]["rect"][2] - 278) <= 2, rows["lp"]["rect"]
        assert abs(rows["rp"]["rect"][2] - 378) <= 2
        assert abs(rows["cp"]["rect"][2] - 530) <= 3, rows["cp"]["rect"]
        cli("ui", "set", "wide", "false", "--app", app)
        report = tree(app, "1280x720")
        clean(report)
        rows = controls(report)
        assert abs(rows["lp"]["rect"][2] - 178) <= 2, rows["lp"]["rect"]
    finally:
        cli("stop", "--app", app)


READOUTS = '''from corig import App,ui
app=App("Round 4 readouts",window=ui.window(width=960,height=540,min_width=320,min_height=200))
hot=ui.switch("Hot",name="hot",value=False)
readings=ui.group("Live readings",
    ui.value("Voltage",name="voltage",value="12.0",unit="V"),
    ui.value("Current",name="current",value="3.25",unit="A"),
    ui.value("Power",name="power",value="39.0",unit="W",tone=lambda:"danger" if hot.value else "success"))
app.show(ui.workspace(toolbar=ui.toolbar(hot),center=readings,bottom=ui.statusbar(ui.value("Status",name="status",value="OK"))))
app.run()
'''


def readouts():
    folder = project("readouts", READOUTS)
    app = start(folder)
    try:
        report = tree(app, "480x200")
        clean(report)
        rows = controls(report)
        ids = ("voltage", "current", "power")
        rects = [rows[key]["rect"] for key in ids]
        for key in ids:
            assert inside(rows[key], 480, 200), (key, rows[key])
        assert max(rect[1] for rect in rects) - min(rect[1] for rect in rects) <= 1, rects
        assert rects[0][0] < rects[1][0] < rects[2][0], rects
        assert all(rect[0] >= 0 and rect[0] + rect[2] <= 481 for rect in rects), rects
        check = cli("ui", "check", "--app", app, "--size", "480x200")
        assert check["ok"], check
        ratio = report.get("pixel_ratio", 1)
        shot = cli("capture", "--app", app, "--size", "480x200", "--output", out / "readouts-480x200.png")
        assert abs(shot["width"] - 480 * ratio) <= 1 and abs(shot["height"] - 200 * ratio) <= 1, shot
        for size, width, height in (("1280x720", 1280, 720), ("320x480", 320, 480)):
            report = tree(app, size)
            clean(report)
            rows = controls(report)
            for key in ids:
                assert inside(rows[key], width, height), (size, key, rows[key])
        # Theme and tone changes recolor the card accent in both directions.
        cli("theme", "set", "dark", "--app", app)
        rgb, rows, report, _ = capture(app, "900x520", "readouts-dark-success.png")
        assert at(rgb, report, 2, 2) == theme_color("dark", "background"), at(rgb, report, 2, 2)
        theme_line(rgb, report, rows["power"]["rect"], theme_color("dark", "success"), "power dark success")
        cli("ui", "set", "hot", "true", "--app", app)
        rgb, rows, report, _ = capture(app, "900x520", "readouts-dark-danger.png")
        theme_line(rgb, report, rows["power"]["rect"], theme_color("dark", "danger"), "power dark danger")
        cli("ui", "set", "hot", "false", "--app", app)
        cli("theme", "set", "light", "--app", app)
        rgb, rows, report, _ = capture(app, "900x520", "readouts-light-success.png")
        assert at(rgb, report, 2, 2) == theme_color("light", "background"), at(rgb, report, 2, 2)
        theme_line(rgb, report, rows["power"]["rect"], theme_color("light", "success"), "power light success")
        cli("ui", "set", "hot", "true", "--app", app)
        rgb, rows, report, _ = capture(app, "900x520", "readouts-light-danger.png")
        theme_line(rgb, report, rows["power"]["rect"], theme_color("light", "danger"), "power light danger")
        cli("ui", "set", "hot", "false", "--app", app)
        cli("theme", "set", "dark", "--app", app)
        rgb, rows, report, _ = capture(app, "900x520", "readouts-dark-success-return.png")
        assert at(rgb, report, 2, 2) == theme_color("dark", "background"), at(rgb, report, 2, 2)
        theme_line(rgb, report, rows["power"]["rect"], theme_color("dark", "success"), "power dark success return")
    finally:
        cli("stop", "--app", app)


def desk_height():
    folder = project("desk", '''from corig import App,ui
app=App("Round 4 desk",window=ui.window(width=480,height=200,min_width=320,min_height=200))
readings=ui.group("Line",
    ui.value("Voltage",name="voltage",value="12.0",unit="V"),
    ui.value("Current",name="current",value="3.0",unit="A"),
    ui.value("Power",name="power",value="36.0",unit="W",tone="danger"))
app.show(ui.instrument(toolbar=[ui.button("Start",name="start")],workspace=readings,
    status=[ui.value("State",name="state",value="Idle")]))
app.run()
''')
    app = start(folder)
    try:
        report = tree(app, "480x200")
        clean(report)
        rows = controls(report)
        for key in ("start", "state", "voltage", "current", "power"):
            assert key in rows and inside(rows[key], 480, 200), (key, rows.get(key))
        rects = [rows[key]["rect"] for key in ("voltage", "current", "power")]
        assert max(rect[1] for rect in rects) - min(rect[1] for rect in rects) <= 1, rects
        assert rects[0][0] < rects[1][0] < rects[2][0], rects
        state = rows["state"]["rect"]
        assert state[1] + state[3] <= 200, state
        check = cli("ui", "check", "--app", app, "--size", "480x200")
        assert check["ok"], check
        cli("capture", "--app", app, "--size", "480x200", "--output", out / "desk-480x200.png")
    finally:
        cli("stop", "--app", app)


METER_B = '''from corig import App,ui
class Meter:
    def state(self):
        return {"voltage":"24.00","current":"1.20","temperature":"36.0"}
app=App("Meter B",window=ui.window(width=800,height=250,min_width=480,min_height=200))
meter=Meter()
style=dict(padding="18px 18px",value_style={"font_size":46,"font_weight":700},
           label_style={"font_size":15},unit_style={"font_size":18})
band=ui.metrics(
    ui.readout(meter,"voltage","Voltage",name="voltage",unit="V",**style),
    ui.readout(meter,"current","Current",name="current",unit="A",**style),
    ui.readout(meter,"temperature","Temperature",name="temperature",unit="°C",**style),
    padding=14,gap=12)
app.show(ui.instrument(
    workspace=ui.column(ui.spacer(),band,ui.spacer(),heights=("1fr","auto","1fr"),padding="20px 24px",gap=0),
    min_height=0))
app.run()
'''


def font_px(row):
    value = row["computed_style"]["fontSize"]
    assert value.endswith("px"), value
    return float(value[:-2])


def meter_band():
    folder = project("meter-band", METER_B)
    app = start(folder)
    try:
        report = tree(app, "480x200")
        clean(report)
        rows = controls(report)
        ids = ("voltage", "current", "temperature")
        rects = [rows[key]["rect"] for key in ids]
        for key in ids:
            assert key in rows and inside(rows[key], 480, 200), (key, rows.get(key))
        assert max(rect[1] for rect in rects) - min(rect[1] for rect in rects) <= 1, rects
        assert rects[0][0] < rects[1][0] < rects[2][0], rects
        sizes = {key: font_px(rows[key]) for key in ids}
        assert all(18 <= size < 45 for size in sizes.values()), sizes
        check = cli("ui", "check", "--app", app, "--size", "480x200")
        assert check["ok"], check
        cli("capture", "--app", app, "--size", "480x200", "--output", out / "meter-480x200.png")
        report = tree(app, "800x250")
        clean(report)
        rows = controls(report)
        for key in ids:
            assert key in rows and inside(rows[key], 800, 250), (key, rows.get(key))
            assert 45.5 <= font_px(rows[key]) <= 46.5, (key, rows[key]["computed_style"])
        report = tree(app, "480x200")
        clean(report)
        rows = controls(report)
        for key in ids:
            assert key in rows and inside(rows[key], 480, 200), (key, rows.get(key))
            assert 18 <= font_px(rows[key]) < 45, (key, rows[key]["computed_style"])
    finally:
        cli("stop", "--app", app)


workspace_behavior()
workspace_limits()
readouts()
desk_height()
meter_band()
print("Readout cards, compact 480x200 layout, desk height, workspace widths, collapse, drag, themes and meter band fit passed")
