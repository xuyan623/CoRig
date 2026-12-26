"""Beta 10 host layout checks: host entry ownership, rail space, overlays, toast and responsive grids."""
import json
import os
from pathlib import Path
import shutil
import subprocess
import sys

from evidence import workspace

target = Path(sys.argv[1]).resolve(strict=True)
exe = target if target.is_file() else target / "corig.exe"
out = workspace()
env = dict(os.environ, LOCALAPPDATA=str(out / "profile"), USERPROFILE=str(out / "user"),
           CORIG_DATA=str(out / "data"), CORIG_SCOPE=out.name)

PANEL = """<!doctype html><meta charset=utf-8><style>
html,body{margin:0;height:100%;background:#1b2028;color:#e3e8ef;font:16px sans-serif}
.screen{display:flex;flex-direction:column;height:100%}
.bar{display:flex;gap:8px;align-items:center;padding:8px}
.grow{flex:1}
corig-button{padding:5px 10px;background:#222932;border:1px solid #343d49;border-radius:4px}
.foot{margin-top:auto}
</style><div class=screen>
<div class=bar><span>Workshop</span><div class=grow></div>
<corig-button data-corig-id=topright>Top right</corig-button>
<corig-button data-corig-id=options>Options</corig-button></div>
<div class="bar foot"><span>Ready</span><div class=grow></div>
<corig-button data-corig-id=footer>Footer</corig-button></div></div>"""

WINDOW = 'window=ui.window(width=960,height=540,min_width=320,min_height=200)'
RUNNING = []


def cli(*args, ok=True, timeout=120):
    result = subprocess.run([str(exe), *map(str, args)], cwd=out, env=env, capture_output=True, timeout=timeout)
    if ok and result.returncode:
        raise AssertionError((args, result.returncode, result.stderr.decode("utf8", "replace")[-1600:],
                              result.stdout.decode("utf8", "replace")[-1600:]))
    return result


def read_cli(*args, **kwargs):
    return json.loads(cli(*args, **kwargs).stdout.decode("utf8"))


def project(name, source):
    folder = out / name
    folder.mkdir()
    (folder / "main.py").write_text(source, "utf8")
    return folder


def source(title, show, *, theme_switch=True, notice=None, window=WINDOW):
    lines = ["from corig import App,ui", "HTML=" + repr(PANEL),
             f"app=App({title!r},theme_switch={theme_switch!r},{window})"]
    if notice:
        lines.append(f"app.notify({notice!r},level='error')")
    lines += [f"app.show({show})", "app.run()"]
    return "\n".join(lines) + "\n"


def start(name):
    app = read_cli("run", out / name, "--hidden")["app"]
    RUNNING.append(app)
    return app


def stop(app):
    if app in RUNNING:
        RUNNING.remove(app)
    read_cli("stop", "--app", app)


def cleanup():
    for app in list(RUNNING):
        subprocess.run([str(exe), "stop", "--app", app], cwd=out, env=env, capture_output=True, timeout=30)
    RUNNING.clear()


def tree(app, size):
    return read_cli("ui", "tree", "--app", app, "--size", size)


def rows(report):
    return {row["id"]: row for row in report["controls"]}


def assert_clean(report):
    assert not report["issues"], report["issues"][:5]
    assert not report["unverified"], report.get("unverified_reasons")


def capture(app, name, size):
    path = out / name
    read_cli("capture", "--app", app, "--size", size, "--output", path)
    assert path.is_file() and path.stat().st_size > 1000, path
    return path


def review(name, size, tag):
    folder = out / ("review-" + tag + "-" + size.replace("x", "-"))
    result = read_cli("ui", "review", out / name, "--size", size, "--quick", "--output", folder)
    assert result["ok"] is True, result
    assert result.get("failed", 0) == 0 and not result.get("unverified"), result
    assert not result.get("issues"), result.get("issues", [])[:4]
    record = json.loads((folder / "report.json").read_text("utf8"))
    assert len(record) == 1, record
    entry = record[0]
    requested = [int(v) for v in size.split("x")]
    assert entry["requested_size"] == size and all(abs(a - b) <= 1 for a, b in zip(entry["size"], requested)), entry
    assert not entry["issues"], entry["issues"][:5]
    assert not entry["unverified"] and not entry["unverified_reasons"], entry.get("unverified_reasons")
    shot = out / (tag + "-" + size + ".png")
    shutil.copyfile(folder / "000.png", shot)
    return result, entry, shot


def right(rect):
    return rect[0] + rect[2]


def bottom(rect):
    return rect[1] + rect[3]


def check_docked(report, width, label=""):
    settings = rows(report)["appearance.open"]
    assert settings["kind"] == "settings" and settings["visible"], settings
    x, y, w, h = settings["rect"]
    assert x >= width - 36 - 1 and x + w <= width + 1 and y <= 12, (label, settings["rect"])
    return settings


def check_inline(report, sibling, label="", horizontal=True):
    settings = rows(report)["appearance.open"]
    assert settings["kind"] == "settings" and settings["visible"], settings
    other = rows(report)[sibling]
    gap = settings["rect"][0] - right(other["rect"]) if horizontal else settings["rect"][1] - bottom(other["rect"])
    assert abs(gap) <= 12 and gap >= -2, (label, settings["rect"], other["rect"])
    return settings


def custom_workbench():
    project("custom_workbench", source("Workshop custom", 'ui.instrument(workspace=ui.custom(html=HTML,name="bench"))'))
    for size in ("960x540", "1010x623", "1280x720"):
        review("custom_workbench", size, "workbench-no-toolbar")
    app = start("custom_workbench")
    try:
        for size in ("960x540", "1280x720"):
            width = int(size.split("x")[0])
            report = tree(app, size)
            assert_clean(report)
            settings = check_docked(report, width, "custom")
            for identifier in ("bench.topright", "bench.options", "bench.footer"):
                rect = rows(report)[identifier]["rect"]
                assert right(rect) <= width - 36 + 1 and rows(report)[identifier]["visible"], (identifier, rect)
                assert right(rect) > width - 200, (identifier, rect)
                assert right(rect) < settings["rect"][0], (identifier, rect, settings["rect"])
            assert right(rows(report)["bench.options"]["rect"]) > width - 90, rows(report)["bench.options"]["rect"]
        read_cli("ui", "click", "appearance.open", "--app", app)
        opened = tree(app, "960x540")
        assert not opened["issues"], opened["issues"][:5]
        assert rows(opened)["appearance.open"]["visible"]
        capture(app, "workbench-menu-open-960.png", "960x540")
        read_cli("ui", "click", "appearance.open", "--app", app)
        closed = tree(app, "960x540")
        assert_clean(closed)
        for identifier in ("bench.topright", "bench.options", "bench.footer"):
            assert rows(closed)[identifier]["visible"]
    finally:
        stop(app)


def minimal_metrics():
    show = ('ui.metrics(ui.value("Bus voltage",name="voltage",value="24.0",unit="V"),'
            'ui.value("Phase current",name="current",value="1.25",unit="A"),'
            'ui.value("Temperature",name="temp",value="41",unit="°C"))')
    project("minimal_metrics", source("Minimal meter", show))
    for size in ("960x540", "1280x720"):
        review("minimal_metrics", size, "minimal-metrics")
    app = start("minimal_metrics")
    try:
        report = tree(app, "960x540")
        assert_clean(report)
        check_docked(report, 960, "metrics")
        for identifier in ("voltage", "current", "temp"):
            row = rows(report)[identifier]
            assert row["visible"] and not row.get("covered"), row
            assert row["rect"][1] >= 120 and row["rect"][1] + row["rect"][3] / 2 < 320, row["rect"]
            assert right(row["rect"]) < 924, row["rect"]
        capture(app, "minimal-metrics-960.png", "960x540")
    finally:
        stop(app)


def complex_workbench():
    show = ('ui.workbench(toolbar=[ui.button("Acquire",name="acquire"),ui.button("Stop",name="stop"),'
            'ui.spacer(),ui.settings()],'
            'main=ui.column(ui.value("State",name="state",value="idle"),ui.button("Start",name="start"),'
            'ui.custom(html=HTML,name="surface",height=160)),'
            'statusbar=ui.statusbar(ui.value("Mode",name="mode",value="idle")))')
    project("complex_workbench", source("Complex workshop", show,
            window='window=ui.window(width=1280,height=720,min_width=320,min_height=200)'))
    for size in ("960x540", "1280x720"):
        review("complex_workbench", size, "complex-workbench")
    app = start("complex_workbench")
    try:
        for size in ("960x540", "1280x720"):
            width = int(size.split("x")[0])
            report = tree(app, size)
            assert_clean(report)
            settings = rows(report)["appearance.open"]
            assert settings["kind"] == "settings" and settings["visible"], settings
            assert abs(settings["rect"][1] - rows(report)["acquire"]["rect"][1]) <= 12, settings["rect"]
            assert settings["rect"][1] <= 20 and settings["rect"][0] > width / 2, settings["rect"]
            options = rows(report)["surface.options"]["rect"]
            assert right(options) > width - 40, options
        capture(app, "complex-workbench-960.png", "960x540")
        read_cli("ui", "click", "appearance.open", "--app", app)
        opened = tree(app, "960x540")
        assert not opened["issues"], opened["issues"][:5]
        assert rows(opened)["appearance.open"]["visible"]
        capture(app, "complex-workbench-menu-open.png", "960x540")
        read_cli("ui", "click", "appearance.open", "--app", app)
        assert_clean(tree(app, "960x540"))
    finally:
        stop(app)


def automatic_toolbar():
    show = ('ui.workbench(toolbar=[ui.button("Acquire",name="acquire"),ui.button("Stop",name="stop")],'
            'main=ui.column(ui.value("State",name="state",value="idle"),ui.custom(html=HTML,name="surface")))')
    project("auto_workbench", source("Automatic toolbar", show))
    review("auto_workbench", "960x540", "auto-workbench")
    app = start("auto_workbench")
    try:
        report = tree(app, "960x540")
        assert_clean(report)
        settings = rows(report)["appearance.open"]
        stop_button = rows(report)["stop"]
        assert settings["rect"][1] <= 20 and settings["rect"][0] > stop_button["rect"][0], settings["rect"]
        assert right(settings["rect"]) <= 951, settings["rect"]
        options = rows(report)["surface.options"]["rect"]
        assert right(options) > 960 - 40, options
        capture(app, "auto-workbench-960.png", "960x540")
    finally:
        stop(app)


def shell_variants():
    column = 'ui.column(ui.value("Pressure",name="pressure",value="3.4",unit="bar"),ui.button("Sample",name="sample"))'
    project("shell_slot", source("Shell slot",
        f'ui.shell({column},toolbar=ui.toolbar(ui.button("Refresh",name="refresh"),ui.settings()))'))
    project("shell_auto", source("Shell auto",
        f'ui.shell({column},toolbar=ui.toolbar(ui.button("Refresh",name="refresh")))'))
    project("shell_status", source("Shell status",
        f'ui.shell(ui.workspace(center={column}),status=ui.statusbar(ui.value("Mode",name="mode",value="idle")))'))
    project("shell_dock", source("Shell dock", f"ui.shell({column})"))
    project("shell_off", source("Shell off",
        'ui.shell(ui.column(ui.settings(),ui.button("Top",name="top",width="fill"),'
        'ui.value("Pressure",name="pressure",value="3.4",unit="bar")),settings=False)'))
    for name, tag in (("shell_slot", "shell-slot"), ("shell_auto", "shell-auto"),
                      ("shell_status", "shell-status"), ("shell_dock", "shell-dock"), ("shell_off", "shell-off")):
        review(name, "960x540", tag)

    app = start("shell_slot")
    try:
        report = tree(app, "960x540")
        assert_clean(report)
        settings = check_inline(report, "refresh", "shell slot")
        assert settings["rect"][0] < 200, settings["rect"]
        capture(app, "shell-explicit-toolbar-960.png", "960x540")
    finally:
        stop(app)

    app = start("shell_auto")
    try:
        report = tree(app, "960x540")
        assert_clean(report)
        settings = rows(report)["appearance.open"]
        assert settings["rect"][0] > 960 / 2 and settings["rect"][1] <= 12, settings["rect"]
        assert abs(settings["rect"][1] - rows(report)["refresh"]["rect"][1]) <= 6, settings["rect"]
    finally:
        stop(app)

    app = start("shell_status")
    try:
        report = tree(app, "960x540")
        assert_clean(report)
        settings = rows(report)["appearance.open"]
        assert settings["rect"][1] >= 480 and settings["rect"][0] > 800, settings["rect"]
        assert abs(settings["rect"][1] - rows(report)["mode"]["rect"][1]) <= 24, settings["rect"]
    finally:
        stop(app)

    app = start("shell_dock")
    try:
        report = tree(app, "960x540")
        assert_clean(report)
        settings = check_docked(report, 960, "shell dock")
        for identifier in ("pressure", "sample"):
            assert right(rows(report)[identifier]["rect"]) < settings["rect"][0], identifier
        assert rows(report)["pressure"]["rect"][1] < 40, rows(report)["pressure"]["rect"]
    finally:
        stop(app)

    app = start("shell_off")
    try:
        report = tree(app, "960x540")
        assert_clean(report)
        assert "appearance.open" not in rows(report), rows(report).get("appearance.open")
        assert rows(report)["top"]["rect"][1] < 20, rows(report)["top"]["rect"]
        shot = capture(app, "shell-settings-off-960.png", "960x540")
        assert shot.stat().st_size > 1000
    finally:
        stop(app)


def workspaces():
    column = 'ui.column(ui.value("Pressure",name="pressure",value="3.4",unit="bar"),ui.button("Sample",name="sample"))'
    project("bare_workspace", source("Bare workspace", f"ui.workspace(center={column})"))
    review("bare_workspace", "960x540", "bare-workspace")
    app = start("bare_workspace")
    try:
        report = tree(app, "960x540")
        assert_clean(report)
        check_docked(report, 960, "bare workspace")
        assert rows(report)["pressure"]["rect"][1] < 50, rows(report)["pressure"]["rect"]
        assert right(rows(report)["sample"]["rect"]) < 924, rows(report)["sample"]["rect"]
        capture(app, "bare-workspace-960.png", "960x540")
    finally:
        stop(app)

    workspace_source = """from corig import App,ui
app=App("Workspace tools",window=ui.window(width=1280,height=720,min_width=320,min_height=200))
left=ui.column(ui.button("Left probe",name="left_probe",width="fill"))
right=ui.column(ui.button("Right probe",name="right_probe",width="fill"))
center=ui.column(ui.button("Center probe",name="center_probe",width="fill"),ui.value("Center value",name="center_value",value="ready"))
app.show(ui.workspace(toolbar=ui.toolbar(ui.button("Run",name="run_action")),left=left,center=center,right=right,
    left_width=280,left_min_width=200,left_max_width=380,right_width=320,right_min_width=220,right_max_width=420))
app.run()
"""
    project("workspace_tools", workspace_source)
    app = start("workspace_tools")
    try:
        report = tree(app, "1280x720")
        assert_clean(report)
        settings = rows(report)["appearance.open"]
        assert settings["rect"][0] > 1200 and settings["rect"][1] <= 20, settings["rect"]
        table = rows(report)
        assert abs(table["left_probe"]["rect"][2] - 258) <= 3, table["left_probe"]["rect"]
        assert abs(table["center_probe"]["rect"][2] - 630) <= 4, table["center_probe"]["rect"]
        assert abs(table["right_probe"]["rect"][2] - 298) <= 3, table["right_probe"]["rect"]
        assert right(table["right_probe"]["rect"]) > 1250, table["right_probe"]["rect"]
    finally:
        stop(app)


def theme_switches():
    project("theme_off", source("Theme off", 'ui.custom(html=HTML,name="surface")', theme_switch=False))
    review("theme_off", "960x540", "theme-off")
    app = start("theme_off")
    try:
        report = tree(app, "960x540")
        assert_clean(report)
        assert "appearance.open" not in rows(report), rows(report).get("appearance.open")
        assert right(rows(report)["surface.options"]["rect"]) > 960 - 40, rows(report)["surface.options"]["rect"]
    finally:
        stop(app)

    show = ('ui.workbench(toolbar=[ui.button("Run",name="run"),ui.settings()],'
            'main=ui.column(ui.value("Pressure",name="pressure",value="3.4",unit="bar"),ui.button("Sample",name="sample")))')
    project("theme_off_explicit", source("Theme off explicit", show, theme_switch=False))
    review("theme_off_explicit", "960x540", "theme-off-explicit")
    app = start("theme_off_explicit")
    try:
        report = tree(app, "960x540")
        assert_clean(report)
        settings = check_inline(report, "run", "explicit theme-off")
        assert settings["rect"][0] < 200, settings["rect"]
        read_cli("ui", "click", "appearance.open", "--app", app)
        opened = tree(app, "960x540")
        assert not opened["issues"], opened["issues"][:5]
        capture(app, "theme-off-explicit-menu.png", "960x540")
        read_cli("ui", "click", "appearance.open", "--app", app)
        assert_clean(tree(app, "960x540"))
    finally:
        stop(app)


def duplicate_slots():
    bad = """from corig import App,ui
app=App("Duplicate host slots")
app.show(ui.workbench(toolbar=[ui.button("Run",name="run"),ui.settings(),ui.settings()],main=ui.button("Probe",name="probe")))
app.run()
"""
    project("duplicate_slots", bad)
    result = cli("run", out / "duplicate_slots", "--hidden", ok=False)
    combined = (result.stdout + result.stderr).decode("utf8", "replace")
    assert result.returncode != 0, combined[-1000:]
    assert "Only one ui.settings() entry is allowed per window" in combined, combined[-1500:]


def toast():
    project("toast_layout", source("Toast layout", 'ui.instrument(workspace=ui.custom(html=HTML,name="bench"))',
                                   notice="Device write failed: check the connection"))
    review("toast_layout", "960x540", "toast-error")
    app = start("toast_layout")
    try:
        report = tree(app, "960x540")
        assert_clean(report)
        settings = check_docked(report, 960, "toast")
        footer = rows(report)["bench.footer"]["rect"]
        assert bottom(footer) < 505 and bottom(footer) > 440, footer
        assert right(footer) < settings["rect"][0], (footer, settings["rect"])
        capture(app, "toast-error-960.png", "960x540")
    finally:
        stop(app)


def overlays():
    overlay_source = """from corig import App,ui
app=App("Overlay probe",window=ui.window(width=960,height=540,min_width=320,min_height=200))
inner=ui.column(ui.value("Status",name="status",value="idle"),ui.button("Dialog action",name="dialog_action"),
    ui.button("Drawer action",name="drawer_action"),ui.button("Menu action",name="menu_action"),
    ui.popover("Details",ui.value("Popover value",name="popover_value",value="p1"),ui.button("Popover action",name="popover_action")),
    ui.menu(ui.button("Menu entry",name="menu_entry")),
    ui.drawer("Drawer",ui.button("Drawer inner",name="drawer_inner"),overlay=True))
app.show(ui.instrument(workspace=inner,toolbar=[ui.button("Open dialog",name="open_dialog"),
    ui.dialog("Options",ui.value("Dialog value",name="dialog_value",value="d1"),ui.button("Dialog inner",name="dialog_inner"))]))
app.run()
"""
    project("overlays", overlay_source)
    review("overlays", "960x540", "overlays-closed")
    app = start("overlays")
    try:
        report = tree(app, "960x540")
        assert_clean(report)
        for kind in ("dialog", "popover", "menu", "drawer"):
            trigger = next(row for row in report["controls"] if row.get("kind") == kind and row.get("navigation"))
            read_cli("ui", "click", trigger["id"], "--app", app)
            opened = tree(app, "960x540")
            assert not opened["issues"], (kind, opened["issues"][:5])
            assert not opened["unverified"], (kind, opened.get("unverified_reasons"))
            if kind in ("dialog", "drawer"):
                capture(app, "overlay-" + kind + "-open.png", "960x540")
            if kind == "drawer":
                read_cli("ui", "click", trigger["id"], "--app", app)
            elif kind == "menu":
                read_cli("ui", "click", trigger["id"], "--app", app)
            else:
                read_cli("ui", "click", trigger["id"] + ".close", "--app", app)
            closed = tree(app, "960x540")
            assert_clean(closed)
        assert rows(closed)["appearance.open"]["visible"]
    finally:
        stop(app)


def responsive_grid():
    grid_source = """from corig import App,ui
app=App("Grid probe",window=ui.window(width=960,height=540,min_width=320,min_height=200))
side=ui.grid(*[ui.button(f"Side {i}",name=f"side_{i}") for i in range(4)],columns=4)
center=ui.grid(*[ui.button(f"Main {i}",name=f"main_{i}") for i in range(4)],columns=4)
app.show(ui.workspace(center=center,right=side,right_width=300,right_min_width=220,right_max_width=360))
app.run()
"""
    project("responsive_grid", grid_source)
    review("responsive_grid", "960x540", "responsive-grid")
    app = start("responsive_grid")
    try:
        report = tree(app, "960x540")
        assert_clean(report)
        table = rows(report)
        side_y = [table[f"side_{i}"]["rect"][1] for i in range(4)]
        assert side_y == sorted(set(side_y)) and len(set(side_y)) == 4, side_y
        assert len({round(table[f"side_{i}"]["rect"][0]) for i in range(4)}) == 1
        main_y = [round(table[f"main_{i}"]["rect"][1]) for i in range(4)]
        assert len(set(main_y[:3])) == 1 and main_y[3] > main_y[0], main_y
    finally:
        stop(app)


def main():
    try:
        custom_workbench()
        minimal_metrics()
        complex_workbench()
        automatic_toolbar()
        shell_variants()
        workspaces()
        theme_switches()
        duplicate_slots()
        toast()
        overlays()
        responsive_grid()
        print("Beta 10 host layout checks passed", flush=True)
    finally:
        cleanup()


if __name__ == "__main__":
    main()
