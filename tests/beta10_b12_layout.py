"""Beta 10 B1/B2 layout and sidebar contract tests on isolated candidate runtimes.

The tests only launch the candidate toolkit passed on the command line (default: this
role's isolated kit), never dist/CoRig. They drive the public CLI against real hidden
WebView2 apps and inspect the runtime's observed controls/measurements/composites. CLI
click/key/drag are DOM-level automation, not physical mouse or keyboard input.
"""
from __future__ import annotations

import json
import os
import shutil
import subprocess
import sys
import time
import tomllib
from pathlib import Path

import evidence

ROOT = Path(__file__).resolve().parents[1]
ROLE = ROOT / "build/verification/beta10-b12-r0/layout-ux"
OUT = evidence.workspace()


def find_kit():
    raw = sys.argv[1] if len(sys.argv) > 1 else str(ROLE / "kit")
    kit = Path(raw).resolve()
    if kit == (ROOT / "dist/CoRig").resolve():
        raise AssertionError("Never run layout tests against dist/CoRig")
    if not (kit / "corig.exe").is_file() or not (kit / "web/layout.js").is_file():
        raise AssertionError(f"Candidate kit is incomplete: {kit}")
    return kit


KIT = find_kit()
EXE = KIT / "corig.exe"
ENV = {k: v for k, v in os.environ.items()
       if not k.startswith("CORIG_") and not k.startswith("WEBVIEW2_")}
for folder in ("data", "user", "profile"):
    (OUT / folder).mkdir(parents=True, exist_ok=True)
ENV.update(CORIG_SCOPE="layout-ux-test", CORIG_DATA=str(OUT / "data"),
           USERPROFILE=str(OUT / "user"), LOCALAPPDATA=str(OUT / "profile"),
           PYTHONDONTWRITEBYTECODE="1", PYTHONUTF8="1")


def record(name, data):
    (OUT / name).write_text(json.dumps(data, ensure_ascii=False, indent=2), encoding="utf8")


def cli(*args, timeout=45, ok=True):
    proc = subprocess.run([str(EXE), *map(str, args)], cwd=str(OUT), env=ENV,
                          capture_output=True, timeout=timeout)
    out = proc.stdout.decode("utf8", "replace").strip()
    err = proc.stderr.decode("utf8", "replace").strip()
    data = None
    if out:
        try:
            data = json.loads(out)
        except json.JSONDecodeError:
            data = None
    if ok and proc.returncode != 0:
        raise AssertionError(f"CLI failed ({proc.returncode}): {' '.join(map(str, args))}\n{out[-1200:]}\n{err[-1200:]}")
    return proc.returncode, data, out, err


def start(folder):
    _, data, out, err = cli("run", "--hidden", str(folder), timeout=45)
    if not isinstance(data, dict) or not data.get("app"):
        raise AssertionError(f"No running app from run --hidden: {out}\n{err}")
    return data["app"]


def stop(app):
    try:
        cli("stop", "--app", app, ok=False, timeout=20)
    except Exception:
        pass


def tree(app, size):
    _, data, out, err = cli("ui", "tree", "--app", app, "--size", size)
    if not isinstance(data, dict) or "controls" not in data:
        raise AssertionError(f"Tree failed: {out[-800:]} {err[-800:]}")
    return data


def controls(report):
    return {c["id"]: c for c in report["controls"]}


def composites(report, kind=None):
    rows = report.get("composites") or []
    return {c["slot"]: c for c in rows if c.get("component") == "workspace" and (kind is None or c.get("kind") == kind)}


def measurement_items(report):
    # Objective measurements only: no grade/suggestion/blocking/summary fields.
    m = report["measurements"]
    assert m["version"] == 1, m
    assert all(set(("grade", "suggestion", "blocking")).isdisjoint(c) for c in m["items"]), m["items"][:3]
    return m["items"]


def center_check(report):
    items = measurement_items(report)
    rows = [c for c in items if c.get("id") == "workspace.center"]
    assert len(rows) == 1, [c.get("id") for c in items]
    return rows[0]


def write_project(name, source):
    folder = OUT / "projects" / name
    folder.mkdir(parents=True, exist_ok=True)
    (folder / "main.py").write_text(source, encoding="utf8")
    (folder / "corig.toml").write_text('[app]\nname = "' + name + '"\n\n[appearance]\nlanguage = "zh-CN"\ntheme = "dark"\ntheme_switch = false\n', encoding="utf8")
    return folder


def scope_source():
    """Default to a deterministic real chart. External projects require an explicit pinned source."""
    requested = os.environ.get("CORIG_SCOPE_SOURCE")
    if not requested:
        return write_project("scope", (ROOT / "tests/fixtures/scope/main.py").read_text("utf8"))
    from hashlib import sha256
    source = Path(requested).resolve(strict=True)
    digest = sha256((source / "main.py").read_bytes()).hexdigest()
    if digest != os.environ.get("CORIG_SCOPE_SHA256"):
        raise ValueError("Check CORIG_SCOPE_SHA256 against the approved main.py before running")
    return source


def capture(app, size, filename):
    path = OUT / filename
    _, data, out, err = cli("capture", "--app", app, "--size", size, "--output", str(path))
    assert path.is_file() and path.stat().st_size > 1000, (filename, out[-400:], err[-400:])
    return data


def clean(report):
    assert report["issues"] == [], report["issues"]
    assert report["unverified"] == [], (report["unverified"], report["unverified_reasons"])
    items = measurement_items(report)
    assert not [c for c in items if c["reason_code"] == "below_min"], [c for c in items if c["reason_code"] == "below_min"]


def test_static():
    for rel in ("web/layout.js", "web/controls.html", "locales/zh-CN.toml", "locales/en-US.toml", "docs/design/UI.md"):
        assert (ROOT / rel).is_file(), rel
    subprocess.run(["node", "--check", str(KIT / "web/layout.js")], check=True, capture_output=True, timeout=20)
    zh = tomllib.loads((ROOT / "locales/zh-CN.toml").read_text(encoding="utf8"))
    en = tomllib.loads((ROOT / "locales/en-US.toml").read_text(encoding="utf8"))
    assert zh.keys() == en.keys(), (zh.keys() - en.keys(), en.keys() - zh.keys())
    for key in ("panel_left", "panel_right", "region_collapse", "region_expand", "region_space", "region_unavailable", "region_resize", "simulated"):
        assert key in zh and key in en, key
    assert (zh["panel_left"], zh["panel_right"], en["panel_left"], en["panel_right"]) == ("左侧栏", "右侧栏", "Left sidebar", "Right sidebar")
    source = (KIT / "web/layout.js").read_text(encoding="utf8")
    css = (KIT / "web/controls.html").read_text(encoding="utf8")
    for token in ("centerMinWidth", "centerMinHeight", "regionState", "regionReason", "regionTitle", "compositeOwner", "compositeSlot"):
        assert token in source, token
    assert "--corig-content-min-width:320px" in css and "getPropertyValue('--reading')" in source and "workspaceContentDemand(center,reading)" in source
    assert 'e.key===\'Enter\'||e.key===\' \'' in source, "toggle keyboard handler missing"
    return {"locales": len(zh), "workspace_contract": True, "keyboard_handler": True}


def test_scope():
    source = scope_source()
    dest = OUT / "projects/scope-original"
    if dest.exists():
        shutil.rmtree(dest)
    dest.mkdir(parents=True)
    for filename in ("main.py", "corig.toml"):
        shutil.copyfile(source / filename, dest / filename)
    original_hash = (source / "main.py").read_bytes()
    assert (dest / "main.py").read_bytes() == original_hash
    app = start(dest)
    rows = []
    try:
        # Required viewport matrix on the unmodified scope fixture.
        for width in (1280, 960, 900, 781, 741, 680, 671, 670, 660, 601, 600, 500):
            size = f"{width}x720"
            report = tree(app, size)
            clean(report)
            cs = controls(report)
            center = center_check(report)
            assert center["reason_code"] != "below_min", center
            assert center["effective"]["width"] >= center["required"]["min_width"] - 1
            assert center["effective"]["height"] >= center["required"]["min_height"] - 1
            assert center["required"]["source"] == "content"
            assert center["effective"]["width_source"] == "content" and center["effective"]["height_source"] == "content"
            assert center["required"]["min_width"] == 320 and center["required"]["min_height"] == 220
            comp = composites(report)
            assert comp["region.left.toggle"]["kind"] == "button" and comp["region.right.toggle"]["kind"] == "button"
            assert "chart" in cs and cs["chart"]["visible"], width
            assert cs["chart"]["rect"][2] >= 320 - 1, (width, cs["chart"]["rect"])
            assert cs["chart"]["rect"][3] >= 220 - 1, (width, cs["chart"]["rect"])
            left_active = comp["region.left"]["visible"]
            right_active = comp["region.right"]["visible"]
            if width in (1280, 960, 900):
                assert left_active and right_active, width
            if width in (781, 741, 680, 671, 670):
                assert not left_active and right_active, width
            if width in (660, 601, 600, 500):
                assert not left_active and not right_active, width
            if right_active:
                assert "stats" in cs and cs["stats"]["visible"]
                if not os.environ.get("CORIG_SCOPE_SOURCE"):
                    # Both rows fit naturally below the generic 140px table budget.
                    table = next(c for c in measurement_items(report) if c["id"] == "stats" and c["region"] == "data_area")
                    assert table["effective"]["visible_rows"] == table["effective"]["rows"] == 2
                    assert table["reason_code"] != "below_min" and table["effective"]["height"] < 140, table
                assert cs["stats"]["rect"][2] >= 240 - 1, (width, cs["stats"]["rect"])
                assert cs["export_path"]["rect"][2] >= 18, (width, cs["export_path"]["rect"])
                assert comp["region.right"]["state"]["width"] >= 240, (width, comp["region.right"]["state"])
            if left_active:
                assert "ch1_name" in cs and cs["ch1_name"]["visible"]
            label_left = comp["region.left.toggle"]["label"]
            label_right = comp["region.right.toggle"]["label"]
            assert label_left.startswith("收起 通道") if left_active else label_left.startswith("展开 通道"), (width, label_left)
            assert label_right.startswith("收起 右侧栏") if right_active else label_right.startswith("展开 右侧栏"), (width, label_right)
            rows.append({"size": size, "center": center["effective"], "required": center["required"],
                         "left": [left_active, label_left], "right": [right_active, label_right],
                         "chart": cs["chart"]["rect"], "stats": cs["stats"]["rect"] if "stats" in cs else None})
        record("scope-widths.json", rows)
        # Repeated observation at a settled viewport must not drift.
        steady = []
        for _ in range(5):
            r = tree(app, "960x720")
            steady.append([controls(r)["chart"]["rect"][2], controls(r)["stats"]["rect"][2], composites(r)["region.left"]["state"]["width"]])
        assert len({tuple(x) for x in steady}) == 1, steady
        record("steady-observations.json", steady)

        # Short viewport: the center keeps its minimum usable height and outer overflow
        # remains scroll-reachable through the public reveal operation.
        heights = []
        for height in (480, 360, 280, 240):
            r = tree(app, f"960x{height}")
            c = center_check(r)
            assert c["reason_code"] != "below_min", (height, c)
            assert c["effective"]["height"] >= c["required"]["min_height"] - 1, (height, c)
            assert "chart" in controls(r)
            assert all(i.get("recoverable") in ("scroll", None) for i in r["issues"]), r["issues"]
            heights.append({"height": height, "effective": c["effective"], "code": c["code"], "reason_code": c["reason_code"], "issues": [i.get("code") for i in r["issues"]]})
        _, receipt, _, _ = cli("ui", "reveal", "status", "--app", app)
        assert receipt and receipt.get("offscreen") is False and receipt["rect"][1] + receipt["rect"][3] <= 240 + 1, receipt
        after = tree(app, "960x240")
        assert "key_offscreen" not in [i.get("code") for i in after["issues"] if i.get("id") == "status"]
        record("scope-heights.json", {"heights": heights, "revealed_status": receipt})

        # Minimum window: both optional regions fold, primary content stays visible.
        small = tree(app, "320x240")
        assert small["size"] == [320, 240]
        c = center_check(small)
        assert c["reason_code"] != "below_min" and c["effective"]["width"] >= 320 - 1 and c["effective"]["height"] >= 220 - 1
        assert controls(small)["chart"]["visible"]
        assert not composites(small)["region.left"]["visible"] and not composites(small)["region.right"]["visible"]
        record("scope-minimum.json", {"center": c["effective"], "required": c["required"], "issues": [i.get("code") for i in small["issues"]]})

        # Return the outer scroll position to the top and the viewport to desktop before
        # composite clicks; CLI input uses the last observed viewport.
        cli("ui", "reveal", "pause_switch", "--app", app)
        tree(app, "1280x720")
        # CLI composite operations: each stable semantic target collapses and restores.
        clicks = []
        for _ in range(2):
            for slot in ("region.left.toggle", "region.right.toggle"):
                target = "composite:workspace:workspace:" + slot
                _, data, _, _ = cli("ui", "click", target, "--app", app)
                assert data["ok"] and data["resolved"]["slot"] == slot and data["resolved"]["effect"] == "ui", data
                assert data["resolved"]["before"]["state"]["expanded"] != data["resolved"]["confirmation"]["after"]["state"]["expanded"], data
                r = tree(app, "1280x720")
                clean(r)
                comp = composites(r)
                active = comp[slot]["state"]["expanded"]
                region = comp[slot.replace(".toggle", "")]["visible"]
                assert bool(active) == bool(region), (slot, active, region)
                clicks.append({"slot": slot, "receipt": data["resolved"], "region_visible": region, "label": comp[slot]["label"]})
        record("scope-composite-clicks.json", clicks)
        # Sequence: collapse left (right stays), collapse right, restore left, restore right.
        assert [x["region_visible"] for x in clicks] == [False, False, True, True], [(x["slot"], x["region_visible"], x["label"]) for x in clicks]
        # Public CLI keyboard actions dispatch DOM Enter/Space to the semantic toggle
        # (automation, not physical OS keyboard input).
        keys = []
        for slot, key, expected in (("region.left.toggle", "Enter", False), ("region.left.toggle", "Space", True),
                                    ("region.right.toggle", "Enter", False), ("region.right.toggle", "Space", True)):
            target = "composite:workspace:workspace:" + slot
            _, receipt, _, _ = cli("ui", "key", target, key, "--app", app)
            assert receipt["ok"] and receipt["resolved"]["slot"] == slot and receipt["resolved"]["action"] == "key" and receipt["resolved"]["effect"] == "ui", receipt
            r = tree(app, "1280x720")
            clean(r)
            comp = composites(r)
            assert comp[slot.replace(".toggle", "")]["visible"] is expected, (slot, key, comp[slot.replace(".toggle", "")]["visible"])
            assert bool(comp[slot]["state"]["expanded"]) is expected, (slot, key, comp[slot]["state"])
            keys.append({"slot": slot, "key": key, "region_visible": expected, "label": comp[slot]["label"], "receipt": receipt["resolved"]})
        record("scope-composite-keys.json", keys)

        # State/bindings survive fold/restore; focus call accepted before resize handoff.
        _, _, _, _ = cli("ui", "set", "ch1_name", "测量通道A", "--app", app)
        _, _, _, _ = cli("ui", "set", "export_path", "D:/tmp/layout-export.csv", "--app", app)
        _, focus_before, _, _ = cli("ui", "focus", "ch1_name", "--app", app)
        r = tree(app, "1280x720")
        assert controls(r)["ch1_name"]["value"] == "测量通道A"
        cli("ui", "click", "composite:workspace:workspace:region.left.toggle", "--app", app)
        r = tree(app, "1280x720")
        assert "ch1_name" not in controls(r) and "export_path" in controls(r)
        cli("ui", "click", "composite:workspace:workspace:region.left.toggle", "--app", app)
        cli("ui", "click", "composite:workspace:workspace:region.right.toggle", "--app", app)
        r = tree(app, "1280x720")
        assert "ch1_name" in controls(r) and "stats" not in controls(r)
        cli("ui", "click", "composite:workspace:workspace:region.right.toggle", "--app", app)
        r = tree(app, "1280x720")
        assert controls(r)["ch1_name"]["value"] == "测量通道A"
        assert controls(r)["export_path"]["value"] == "D:/tmp/layout-export.csv"
        # Automatic fold under width pressure keeps the same live instances and values.
        tree(app, "741x720")
        r = tree(app, "1280x720")
        assert controls(r)["ch1_name"]["value"] == "测量通道A"
        assert controls(r)["export_path"]["value"] == "D:/tmp/layout-export.csv"
        record("scope-state-retention.json", {"name": controls(r)["ch1_name"]["value"], "export_path": controls(r)["export_path"]["value"], "focus_receipt": focus_before})

        # Theme and language: metadata, localized actions and palette update without geometry drift.
        cli("theme", "set", "dark", "--app", app)
        cli("language", "set", "zh-CN", "--app", app)
        dark = tree(app, "741x720")
        clean(dark)
        capture(app, "741x720", "scope-741-dark-zh.png")
        cli("theme", "set", "light", "--app", app)
        light = tree(app, "741x720")
        clean(light)
        capture(app, "741x720", "scope-741-light-zh.png")
        assert light["theme"] == "light" and light["language"] == "zh-CN"
        dark_rows, light_rows = controls(dark), controls(light)
        dark_toggle, light_toggle = composites(dark)["region.right.toggle"], composites(light)["region.right.toggle"]
        assert dark_toggle["label"] == light_toggle["label"] == "收起 右侧栏"
        assert measurement_items(dark) and measurement_items(light)
        assert center_check(dark)["code"] == center_check(light)["code"]
        assert center_check(dark)["effective"] == center_check(light)["effective"], (center_check(dark), center_check(light))
        assert dark_rows["chart"]["rect"] == light_rows["chart"]["rect"]
        assert dark_rows["stats"]["rect"] == light_rows["stats"]["rect"]
        # Observed toggle button background differs between palettes.
        def button_bg(report, suffix):
            for c in report["controls"]:
                if c["id"].endswith(suffix):
                    return c.get("computed_style", {}).get("backgroundColor")
            return None
        dark_bg = button_bg(dark, ".right")
        light_bg = button_bg(light, ".right")
        if dark_bg is not None and light_bg is not None:
            assert dark_bg != light_bg, (dark_bg, light_bg)
        cli("language", "set", "en-US", "--app", app)
        english = tree(app, "741x720")
        clean(english)
        capture(app, "741x720", "scope-741-light-en.png")
        comp = composites(english)
        assert english["language"] == "en-US"
        assert comp["region.left.toggle"]["label"] == "Expand 通道 · Folded to preserve the main workspace", comp["region.left.toggle"]["label"]
        assert comp["region.right.toggle"]["label"] == "Collapse Right sidebar", comp["region.right.toggle"]["label"]
        assert comp["region.left.resize"]["label"] == "Resize 通道"
        assert comp["region.right.resize"]["label"] == "Resize Right sidebar"
        assert center_check(english)["effective"] == center_check(dark)["effective"]
        cli("language", "set", "zh-CN", "--app", app)
        cli("theme", "set", "dark", "--app", app)
        restored = tree(app, "741x720")
        clean(restored)
        assert restored["theme"] == "dark" and restored["language"] == "zh-CN"
        assert composites(restored)["region.right.toggle"]["label"] == "收起 右侧栏"
        record("scope-theme-language.json", {"dark_bg": dark_bg, "light_bg": light_bg, "center": center_check(dark)["effective"],
                                             "english_labels": {k: comp[k]["label"] for k in ("region.left.toggle", "region.right.toggle", "region.left.resize", "region.right.resize")}})

        # DOM pointer drag on the real scope left/right resizers, then keyboard arrows/Home on the same grips.
        desktop = tree(app, "1280x720")
        before_comp = composites(desktop)
        assert before_comp["region.left"]["state"]["width"] == 208
        assert before_comp["region.right"]["state"]["width"] == 340
        left_grip = next(c["id"] for c in desktop["controls"] if c["id"].endswith(".left_resizer"))
        right_grip = next(c["id"] for c in desktop["controls"] if c["id"].endswith(".right_resizer"))
        y = before_comp["region.left"]["state"]["height"] // 2 + 50
        _, drag_receipt, _, _ = cli("ui", "drag", left_grip, f"4,{y},44,{y}", "--app", app)
        dragged = tree(app, "1280x720")
        clean(dragged)
        after_drag = composites(dragged)
        assert after_drag["region.left"]["state"]["width"] >= 245, after_drag["region.left"]["state"]
        assert after_drag["region.left"]["state"]["width"] > before_comp["region.left"]["state"]["width"]
        assert controls(dragged)["chart"]["rect"][2] < controls(desktop)["chart"]["rect"][2]
        left_after = after_drag["region.left"]["state"]["width"]
        _, key_receipt, _, _ = cli("ui", "key", left_grip, "ArrowLeft", "--app", app)
        narrowed = composites(tree(app, "1280x720"))
        assert narrowed["region.left"]["state"]["width"] == left_after - 16, (left_after, narrowed["region.left"]["state"])
        _, home_receipt, _, _ = cli("ui", "key", left_grip, "Home", "--app", app)
        homed = composites(tree(app, "1280x720"))
        assert homed["region.left"]["state"]["width"] <= narrowed["region.left"]["state"]["width"], (homed["region.left"]["state"], narrowed["region.left"]["state"])
        _, right_key, _, _ = cli("ui", "key", right_grip, "ArrowLeft", "--app", app)
        expanded_right = composites(tree(app, "1280x720"))
        assert expanded_right["region.right"]["state"]["width"] == 356, expanded_right["region.right"]["state"]
        # Collapse/reopen preserves the user-selected width.
        cli("ui", "click", "composite:workspace:workspace:region.left.toggle", "--app", app)
        cli("ui", "click", "composite:workspace:workspace:region.left.toggle", "--app", app)
        reopened = composites(tree(app, "1280x720"))
        assert reopened["region.left"]["state"]["width"] == homed["region.left"]["state"]["width"]
        record("scope-resize.json", {"before": [208, 340], "after_drag_left": left_after, "after_key_left": narrowed["region.left"]["state"]["width"], "home": homed["region.left"]["state"]["width"], "right_after_key": expanded_right["region.right"]["state"]["width"], "reopened_left": reopened["region.left"]["state"]["width"]})
    finally:
        stop(app)
    assert (source / "main.py").read_bytes() == original_hash, "Original Lab scope was modified"
    return {"widths": len(rows), "heights": len(heights), "clicks": len(clicks)}


def simple_source(kind):
    sides = []
    if kind in ("left", "both"):
        sides.append('left=ui.column(ui.button("Left probe",name="left_probe",width="fill"))')
    if kind in ("right", "both"):
        sides.append('right=ui.column(ui.button("Right probe",name="right_probe",width="fill"))')
    return 'from corig import App,ui\napp=App("Layout probes",window=ui.window(width=1280,height=720,min_width=320,min_height=200))\ncenter=ui.column(ui.button("Center probe",name="center_probe",width="fill"),ui.value("Center value",name="center_value",value="ready"))\napp.show(ui.workspace(center=center,' + ((",".join(sides) + ",") if sides else '') + 'toolbar=ui.toolbar(ui.button("Run",name="run_action")),navigation="probe_ws",left_width=230,right_width=310,breakpoints=(600,900)))\napp.run()\n'


def test_single_and_none():
    result = {}
    for kind in ("none", "left", "right"):
        folder = write_project("layout-" + kind, simple_source(kind))
        app = start(folder)
        try:
            r = tree(app, "1280x720")
            clean(r)
            cs, comp = controls(r), composites(r)
            assert "center_probe" in cs and "run_action" in cs
            expected = set()
            if kind in ("left", "both"):
                expected |= {"region.left", "region.left.toggle", "region.left.resize"}
            if kind in ("right", "both"):
                expected |= {"region.right", "region.right.toggle", "region.right.resize"}
            assert set(comp) == expected, (kind, set(comp), expected)
            for slot in expected:
                assert comp[slot]["owner"] == "probe_ws" and comp[slot]["id"].startswith("composite:workspace:probe_ws:"), comp[slot]
            if kind == "none":
                assert cs["center_probe"]["rect"][2] > 1100, cs["center_probe"]["rect"]
                assert cs["center_value"]["visible"] and cs["center_value"]["rect"][2] > 0, cs["center_value"]["rect"]
            if kind == "left":
                assert comp["region.left"]["visible"] and comp["region.left"]["state"]["width"] == 230
                assert comp["region.left.toggle"]["label"] == "收起 左侧栏", comp["region.left.toggle"]["label"]
                assert comp["region.left.resize"]["label"] == "调整宽度 左侧栏"
                assert "right_probe" not in cs and "left_probe" in cs
                _, receipt, _, _ = cli("ui", "click", "composite:workspace:probe_ws:region.left.toggle", "--app", app)
                assert receipt["resolved"]["effect"] == "ui"
                r2 = tree(app, "1280x720"); clean(r2)
                assert not composites(r2)["region.left"]["visible"] and "left_probe" not in controls(r2)
                assert controls(r2)["center_probe"]["rect"][2] > cs["center_probe"]["rect"][2]
                cli("ui", "click", "composite:workspace:probe_ws:region.left.toggle", "--app", app)
                assert composites(tree(app, "1280x720"))["region.left"]["visible"]
            if kind == "right":
                assert comp["region.right"]["visible"] and comp["region.right"]["state"]["width"] == 310
                assert comp["region.right.toggle"]["label"] == "收起 右侧栏"
                assert "left_probe" not in cs and "right_probe" in cs
                cli("ui", "click", "composite:workspace:probe_ws:region.right.toggle", "--app", app)
                r2 = tree(app, "1280x720"); clean(r2)
                assert not composites(r2)["region.right"]["visible"] and "right_probe" not in controls(r2)
                assert controls(r2)["center_probe"]["rect"][2] > cs["center_probe"]["rect"][2]
                cli("ui", "click", "composite:workspace:probe_ws:region.right.toggle", "--app", app)
                assert composites(tree(app, "1280x720"))["region.right"]["visible"]
            result[kind] = {"slots": sorted(expected), "center": cs["center_probe"]["rect"], "labels": {k: comp[k]["label"] for k in expected if k.endswith("toggle") or k.endswith("resize")}}
        finally:
            stop(app)
    record("single-none.json", result)
    return result


def test_explicit():
    source = '''from corig import App,ui
app=App("Layout explicit",language="zh-CN",theme="dark",theme_switch=False,window=ui.window(width=1280,height=720,min_width=320,min_height=200))
left=ui.column(ui.button("Left action",name="left_action",width="fill"))
right=ui.column(ui.button("Right action",name="right_action",width="fill"))
center=ui.column(ui.button("Center action",name="center_action",width="fill"),ui.value("Readout",name="center_value",value="ready"))
app.show(ui.workspace(name="lab_workspace",center=center,left=left,right=right,
    toolbar=ui.toolbar(ui.button("Run",name="run_action")),
    breakpoints=(500,900),left_width=230,right_width=310,left_min_width=170,left_max_width=300,right_min_width=180,right_max_width=360,
    left_title="Inputs",right_title="Inspector",left_tooltip="Custom hint",right_tooltip="Right hint",
    left_icon="chevron-right",right_icon="chevron-right",left_priority=3,right_priority=1,
    left_open=True,right_open=False,center_min_width=330,center_min_height=200))
app.run()
'''
    folder = write_project("layout-explicit", source)
    app = start(folder)
    try:
        r = tree(app, "1400x720")
        clean(r)
        cs, comp = controls(r), composites(r)
        assert set(comp) == {"region.left", "region.right", "region.left.toggle", "region.right.toggle", "region.left.resize", "region.right.resize"}, set(comp)
        for item in comp.values():
            assert item["owner"] == "lab_workspace" and item["id"].startswith("composite:workspace:lab_workspace:"), item
        assert comp["region.left"]["visible"] and not comp["region.right"]["visible"], (comp["region.left"], comp["region.right"])
        assert comp["region.left"]["state"]["width"] == 230, comp["region.left"]["state"]
        assert comp["region.left.toggle"]["label"] == "收起 Inputs · Custom hint", comp["region.left.toggle"]["label"]
        assert comp["region.right.toggle"]["label"] == "展开 Inspector · Right hint", comp["region.right.toggle"]["label"]
        assert comp["region.left.resize"]["label"] == "调整宽度 Inputs"
        assert comp["region.right.resize"]["label"] == "调整宽度 Inspector"
        c = center_check(r)
        assert c["required"]["min_width"] == 330 and c["required"]["min_height"] == 200, c["required"]
        assert c["effective"]["width"] >= 329 and c["effective"]["height"] >= 199, c["effective"]
        assert "right_action" not in cs and "left_action" in cs
        # Explicit right_open=False is a user-collapsed side; its toggle opens docked at wide width.
        _, receipt, _, _ = cli("ui", "click", "composite:workspace:lab_workspace:region.right.toggle", "--app", app)
        assert receipt["resolved"]["effect"] == "ui"
        opened = tree(app, "1400x720"); clean(opened)
        oc = composites(opened)
        assert oc["region.right"]["visible"] and oc["region.right"]["state"]["width"] == 310
        assert oc["region.right.toggle"]["label"] == "收起 Inspector · Right hint"
        assert "right_action" in controls(opened)
        # Language change updates action words but preserves explicit title/tooltip text.
        cli("language", "set", "en-US", "--app", app)
        en = tree(app, "1400x720"); clean(en)
        ec = composites(en)
        assert ec["region.left.toggle"]["label"] == "Collapse Inputs · Custom hint", ec["region.left.toggle"]["label"]
        assert ec["region.right.toggle"]["label"] == "Collapse Inspector · Right hint", ec["region.right.toggle"]["label"]
        assert ec["region.left.resize"]["label"] == "Resize Inputs"
        cli("theme", "set", "light", "--app", app)
        lit = tree(app, "1400x720"); clean(lit)
        assert lit["theme"] == "light" and lit["language"] == "en-US"
        assert composites(lit)["region.right"]["visible"]
        record("explicit-options.json", {"initial": {"left": comp["region.left"]["state"], "left_label": comp["region.left.toggle"]["label"], "right_label": comp["region.right.toggle"]["label"], "center_required": c["required"]},
                                         "opened_right": oc["region.right"]["state"], "english": {k: ec[k]["label"] for k in ("region.left.toggle", "region.right.toggle", "region.left.resize", "region.right.resize")}})
        return {"center_required": c["required"], "right_initial_hidden": True}
    finally:
        stop(app)


def test_grid_budget():
    """A dock must not erase the width used to decide the number of tracks."""
    folder = write_project("grid-budget", """from corig import App, ui
app = App("Grid budget")
def card(name):
    return ui.section(name, ui.custom(html='<button data-corig-id="run" onclick="this.textContent=1">Run</button>', name=name))
app.show(ui.workspace(center=ui.grid(card("first"), card("second"), columns=2, min_column_width=400, height="100%"),
                      right=ui.button("Inspect", name="inspect"), right_width=280,
                      toolbar=ui.toolbar(ui.button("Run", name="go"))))
app.run()
""")
    app = start(folder)
    result = {}
    try:
        for size, columns, dock in (("1200x720", 2, True), ("900x720", 2, False),
                                    ("740x720", 1, False), ("1200x720", 2, True)):
            report = tree(app, size)
            clean(report)
            rows = controls(report)
            a, b = (rows[name]["rect"] for name in ("first", "second"))
            assert min(a[2], b[2]) >= 400 and min(a[3], b[3]) >= 220, (size, a, b)
            assert (abs(a[1] - b[1]) <= 1) == (columns == 2), (size, a, b)
            assert composites(report)["region.right"]["visible"] is dock, size
            required = center_check(report)["required"]
            assert required["min_height"] >= (440 if columns == 1 else 220), required
            if columns == 2:
                assert required["min_width"] >= 800 and required["min_height"] < 440, required
            result[size] = [a, b]
        return result
    finally:
        stop(app)


def main():
    started = time.monotonic()
    result = {}
    result["static"] = test_static()
    print("static contract checks passed", flush=True)
    result["grid_budget"] = test_grid_budget()
    print("responsive grid track budget passed", flush=True)
    result["single_none"] = test_single_and_none()
    print("single/left-only/right-only/no-sidebar fixtures passed", flush=True)
    result["explicit"] = test_explicit()
    print("explicit titles/tooltips/icons/priority/open/enabled/center minima passed", flush=True)
    result["scope"] = test_scope()
    print("scope widths, heights, composite CLI, state, theme/language and resize passed", flush=True)
    result["seconds"] = round(time.monotonic() - started, 2)
    result["input_kind"] = "CLI public API; click/key/drag are DOM-level automation, not physical OS input"
    result["unverified"] = ["Physical OS mouse/keyboard input and visible-window focus observation are reserved for visible integration verification; CLI click/key/drag were exercised as DOM automation on hidden WebView2 apps."]
    record("result.json", result)
    print(json.dumps(result, ensure_ascii=False), flush=True)


if __name__ == "__main__":
    main()
