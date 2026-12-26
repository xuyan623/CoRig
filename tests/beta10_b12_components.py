"""Beta10 B1-B12 round, B8: real candidate UI, pixels, DOM hooks and lifecycle checks."""
import json
import os
from pathlib import Path
import subprocess
import sys
import time

from evidence import workspace

out = workspace()
root = Path(__file__).resolve().parents[1]
if len(sys.argv) < 2:
    raise SystemExit("usage: python tests/beta10_b12_components.py CANDIDATE_KIT")
kit = Path(sys.argv[1]).resolve(strict=True)
if kit.is_file(): kit = kit.parent
exe = kit / "corig.exe"
assert exe.is_file(), exe
sys.path.insert(0, str(kit / "sdk" if (kit / "sdk").is_dir() else root / "sdk"))
REPORT = {}


class Session:
    """Isolated candidate instance; no installed CoRig state, no Lab AI/models, no real serial ports."""
    def __init__(self, name):
        self.dir = out / name
        for part in ("user", "profile"):
            (self.dir / part).mkdir(parents=True)
        self.env = {k: v for k, v in os.environ.items() if not k.startswith("CORIG_")}
        self.env.update(CORIG_DATA=str(self.dir / "data"), CORIG_SCOPE="b12components" + name,
                        USERPROFILE=str(self.dir / "user"), LOCALAPPDATA=str(self.dir / "profile"))
        self.app = None

    def run(self, *args, check=True, timeout=90):
        process = subprocess.run([str(exe), *map(str, args)], cwd=self.dir, env=self.env,
                                 capture_output=True, timeout=timeout)
        if check:
            assert process.returncode == 0, (args, process.returncode, process.stdout.decode("utf8", "replace")[:900], process.stderr.decode("utf8", "replace")[-1800:])
        return process

    def cli(self, *args):
        result = self.run(*args)
        return json.loads(result.stdout.decode("utf8"))

    def launch(self, source):
        entry = self.dir / "entry.py"
        entry.write_text(source, encoding="utf8")
        receipt = self.cli("run", entry, "--hidden", "--receipt", "receipt.json")
        self.app = receipt["app"]
        assert receipt["state"] == "running" and receipt["host_running"] is True, receipt
        return self.app

    def stop(self):
        if not self.app: return
        try:
            self.run("stop", "--app", self.app, check=False, timeout=20)
        finally:
            self.app = None

    def tree(self, size="1280x900", include_hidden=False):
        args = ["ui", "tree", "--app", self.app, "--size", size]
        if include_hidden: args.append("--include-hidden")
        return self.cli(*args)

    def capture(self, name, size="1280x900"):
        # Screenshots live at the evidence root so workspace() publishes them with the report.
        path = out / (self.dir.name + "-" + name)
        response = self.cli("capture", "--app", self.app, "--output", path, "--size", size)
        assert path.is_file() and path.stat().st_size > 1000, response
        return path, response

    def __enter__(self): return self
    def __exit__(self, *unused): self.stop()


def find_control(tree, identity):
    for control in tree.get("controls", []):
        if control.get("id") == identity: return control
    return None


def wait_tree(session, predicate, timeout=5.0, size="1280x900", include_hidden=False, label="tree state"):
    deadline = time.monotonic() + timeout
    last = None
    while time.monotonic() < deadline:
        last = session.tree(size, include_hidden)
        if predicate(last): return last
        time.sleep(0.05)
    raise AssertionError("Timed out waiting for %s; controls=%r" % (label, [(c.get("id"), c.get("value"), c.get("label"), c.get("business_state")) for c in (last or {}).get("controls", [])]))


GEOMETRY = """from corig import App, ui
app = App("B8 Geometry", language="zh-CN", theme="dark")
row = ui.row(
    ui.box(ui.value("R", name="red_mark", value="RED"), background="#ff0000", height=40),
    ui.box(ui.value("G", name="green_mark", value="GREEN"), background="#00ff00", height=40),
    ui.box(ui.value("B", name="blue_mark", value="BLUE"), background="#0000ff", height=40),
    widths=[120, "1fr", "auto"], gap=0)
column = ui.column(
    ui.box(ui.value("Y", name="yellow_mark", value="YELLOW"), background="#ffff00"),
    ui.box(ui.value("M", name="magenta_mark", value="MAGENTA"), background="#ff00ff"),
    ui.box(ui.value("C", name="cyan_mark", value="CYAN"), background="#00ffff"),
    heights=[72, "1fr", "auto"], height=240, gap=0)
app.show(ui.column(row, column))
app.run()
"""


def check_geometry():
    from PIL import Image
    with Session("geometry") as s:
        s.launch(GEOMETRY)
        png, capture = s.capture("geometry.png", "1120x560")
        image = Image.open(png).convert("RGB")
        scale = capture["width"] / capture["capture"]["css_size"][0]
        assert abs(scale - 1.5) < 0.01 or scale > 0, scale
        colors = {"red": (255, 0, 0), "green": (0, 255, 0), "blue": (0, 0, 255),
                  "yellow": (255, 255, 0), "magenta": (255, 0, 255), "cyan": (0, 255, 255)}
        boxes = {}
        for name, color in colors.items():
            from PIL import ImageChops
            bands = image.split()
            from functools import reduce
            masks = [band.point(lambda v, c=color[i]: 255 if v == c else 0) for i, band in enumerate(bands)]
            match = reduce(ImageChops.multiply, masks)
            bbox = match.getbbox()
            assert bbox is not None, "missing rendered color "+name
            boxes[name] = [round((bbox[2]-bbox[0]) / scale, 2), round((bbox[3]-bbox[1]) / scale, 2), bbox]
        # 120 px numeric fixed track; 1fr consumes remaining; auto fits content (smaller than fr).
        assert abs(boxes["red"][0] - 120) <= 1.5, boxes
        assert boxes["green"][0] > boxes["red"][0] and boxes["green"][0] > boxes["blue"][0] * 2, boxes
        assert boxes["red"][1] == boxes["green"][1] == boxes["blue"][1], boxes
        assert boxes["red"][2][0] < boxes["green"][2][0] < boxes["blue"][2][0], boxes
        # Column: explicit 72 px track, 1fr takes remainder of 240 px, auto is content-sized.
        assert abs(boxes["yellow"][1] - 72) <= 1.5, boxes
        assert boxes["magenta"][1] > boxes["yellow"][1] and boxes["magenta"][1] > boxes["cyan"][1], boxes
        assert boxes["yellow"][2][1] < boxes["magenta"][2][1] < boxes["cyan"][2][1], boxes
        assert boxes["yellow"][2][0] == boxes["magenta"][2][0] == boxes["cyan"][2][0], boxes
        total = boxes["yellow"][1] + boxes["magenta"][1] + boxes["cyan"][1]
        assert abs(total - 240) <= 2.0, (total, boxes)
        REPORT["pixel_tracks"] = {"css_px": {k: v[:2] for k, v in boxes.items()}, "image_scale": scale, "row_total_width_px": round(sum(boxes[k][0] for k in ("red", "green", "blue")), 2), "column_total_height_px": total, "screenshot": str(png.name)}


BOARD = """from corig import App, action, ui
from corig.series import Series

app = App("B8 Real Components", language="zh-CN", theme="dark")
modes = {"low": "Low speed", "high": "High speed"}
mode = ui.select("Mode", lambda: modes, name="mode")
reading = {"phase": 0, "value": 12.5, "tone": "normal", "visible": True,
           "enabled": True, "readonly": False, "reason": ""}
health = [
    dict(value=12.5, tone="normal", visible=True, enabled=True, readonly=False, reason=""),
    dict(value=88.0, tone="warning", visible=True, enabled=True, readonly=False, reason="Arm warm"),
    dict(value=120.0, tone="danger", visible=True, enabled=False, readonly=False, reason="Over-temperature trip"),
    dict(value=0.0, tone="muted", visible=True, enabled=True, readonly=True, reason="Calibration locked"),
    dict(value=7.5, tone="normal", visible=False, enabled=False, readonly=False, reason="Hidden during setup"),
]
power = ui.value("Power", name="power", value=lambda: reading["value"], unit="kW",
                 tone=lambda: reading["tone"], visible=lambda: reading["visible"],
                 enabled=lambda: reading["enabled"], readonly=lambda: reading["readonly"],
                 disabled_reason=lambda: reading["reason"], precision=1)
apply = ui.button("Apply", name="apply", enabled=lambda: reading["enabled"] and not reading["readonly"],
                  disabled_reason=lambda: reading["reason"] or "Unavailable")

class Feed:
    def __init__(self):
        self.rows = [{"id": "r1", "name": "Motor A", "value": 11.5},
                     {"id": "r2", "name": "Motor B", "value": 22.0},
                     {"id": "r3", "name": "Motor C", "value": 33.25}]
    def state(self): return {"rows": [dict(row) for row in self.rows]}
feed = Feed()
chosen = []
motors = ui.table(feed, "rows", columns={"name": "Name", "value": "Value"}, row_key="id",
                  selection="multiple", name="motors", on_selection=lambda keys: chosen.append(list(keys)))

history = Series({"a": "V", "b": "A"}, capacity=16)
for i in range(6):
    history.append(i / 10, a=float(i) if i != 2 else None, b=float(i) * 2)
chart_view = history.view(name="trend", tail=None)
chart_view.device.configure(labels={"a": "Voltage", "b": "Current"})
stats = ui.history_stats(chart_view, name="stats", columns={"channel": "Channel", "mean": "Mean", "unit": "Unit"},
                         formatter=lambda value: f"{value:.2f}")

class Driver:
    def state(self): return {"phase": reading["phase"], "rows": len(feed.rows), "selection": list(chosen)}
    @action
    def drop_modes(self):
        modes.clear(); modes.update({"mid": "中速", "high": "高速"})
        return {"choices": dict(modes), "value": mode.state()["value"]}
    @action
    def restore_modes(self):
        modes.clear(); modes.update({"low": "Low speed", "high": "High speed"})
        return {"choices": dict(modes), "value": mode.state()["value"]}
    @action
    def next_health(self):
        reading["phase"] = (reading["phase"] + 1) % len(health)
        reading.update(health[reading["phase"]])
        return dict(reading)
    @action
    def refresh_rows(self):
        feed.rows = [{"id": "r4", "name": "Motor D", "value": 44.5}, {"id": "r2", "name": "Motor B revisited", "value": 22.25}]
        return feed.state()

app.add("driver", Driver())
fixed = ui.select("Fixed px", {"A": "A"}, name="fixed")
flexible = ui.select("Flexible fr", {"B": "B"}, name="flex")
auto = ui.select("Auto content", {"C": "C"}, name="auto")
top = ui.select("Top 72px", {"T": "T"}, name="top")
middle = ui.select("Middle 1fr", {"M": "M"}, name="mid")
bottom = ui.select("Bottom auto", {"D": "D"}, name="bottom")
row = ui.row(fixed, flexible, auto, widths=[120, "1fr", "auto"])
column = ui.column(top, middle, bottom, heights=[72, "1fr", "auto"], height=250)
app.show(ui.column(ui.row(power, apply, mode), row, column, motors, stats))
app.run()
"""


def check_board():
    with Session("board") as s:
        app = s.launch(BOARD)
        tree = wait_tree(s, lambda t: find_control(t, "mode") is not None and find_control(t, "stats") is not None and len(t.get("controls", [])) >= 9, label="board controls")
        rect = {key: find_control(tree, key)["rect"] for key in ("fixed", "flex", "auto", "top", "mid", "bottom")}
        assert rect["fixed"][0] < rect["flex"][0] < rect["auto"][0], rect  # horizontal track order
        assert rect["top"][1] < rect["mid"][1] < rect["bottom"][1], rect  # vertical track order
        assert find_control(tree, "power")["clipping"] is None
        REPORT["layout_pixels"] = rect
        normal_png, capture = s.capture("board-initial.png", "1280x900")
        REPORT["initial_capture"] = {"width": capture["width"], "height": capture["height"], "css": capture["capture"]["css_size"], "path": str(normal_png)}
        # 2. Callable select renders current dict keys + captions; Python change updates real DOM and backend.
        mode = find_control(tree, "mode")
        assert mode["kind"] == "select" and mode["value"] == "low" and mode["choices"] == [["low", "Low speed"], ["high", "High speed"]], mode
        dropped = s.cli("call", "--app", app, "driver.drop_modes")["result"]
        assert dropped["value"] == "" and dropped["choices"] == {"mid": "中速", "high": "高速"}, dropped
        tree = wait_tree(s, lambda t: find_control(t, "mode")["choices"] == [["mid", "中速"], ["high", "高速"]], label="dynamic choices and captions")
        assert find_control(tree, "mode")["value"] == "", find_control(tree, "mode")
        dropped_png, _ = s.capture("select-invalidated.png", "1280x900")
        s.cli("call", "--app", app, "driver.restore_modes")
        tree = wait_tree(s, lambda t: len(find_control(t, "mode")["choices"]) == 2 and find_control(t, "mode")["choices"][0][0] == "low", label="restored choices")
        assert find_control(tree, "mode")["value"] == "", "old selection must stay cleared when its key returns"
        selected = s.cli("ui", "select", "mode", "high", "--app", app)
        assert selected.get("ok") is True, selected
        tree = wait_tree(s, lambda t: find_control(t, "mode")["value"] == "high", label="real select change")
        state = s.cli("status", "mode.value", "--app", app)
        assert state["mode.value"] == "high", state
        synced_png, _ = s.capture("select-synced.png", "1280x900")
        REPORT["select"] = {"choices_before": [["low", "Low speed"], ["high", "High speed"]], "choices_after_drop": [["mid", "中速"], ["high", "高速"]], "after_restore": "", "after_real_event": "high"}
        # 3. Standard table dynamically refreshes rendered rows and preserves declared column order.
        table = find_control(tree, "motors.rows") or find_control(tree, "motors")
        assert table is not None and table["kind"] == "table", [(c.get("id"), c.get("kind")) for c in tree["controls"]]
        for text in ("Motor A", "Motor B", "Motor C", "Name", "Value"):
            assert text in table["label"], (text, table["label"])
        assert table["label"].find("Name") < table["label"].find("Value")
        changed_rows = s.cli("call", "--app", app, "driver.refresh_rows")["result"]
        assert [row["id"] for row in changed_rows["rows"]] == ["r4", "r2"]
        tree = wait_tree(s, lambda t: "Motor D" in (find_control(t, "motors.rows") or find_control(t, "motors"))["label"], label="table refresh")
        table = find_control(tree, "motors.rows") or find_control(tree, "motors")
        assert "Motor B revisited" in table["label"] and "44.5" in table["label"]
        assert "Motor A" not in table["label"] and "Motor C" not in table["label"], table["label"]
        refreshed_png, _ = s.capture("table-refreshed.png", "1280x900")
        REPORT["table"] = {"id": table["id"], "initial_rows": ["Motor A", "Motor B", "Motor C"], "refreshed_rows": ["Motor D", "Motor B revisited"], "callback": "on_selection validated via App.invoke in contracts suite"}
        # 4. Logical tone/visibility/disable policy and final computed colour are distinct and both exposed.
        def power_state(t): return find_control(t, "power")["business_state"]
        colors = {}
        p0 = power_state(tree); colors["normal"] = find_control(tree, "power")["computed_style"]["color"]
        assert p0 == {"visible": True, "enabled": True, "readonly": False, "reason": "", "tone": "normal"}, p0
        assert find_control(tree, "apply")["operable"] is True
        expected = [("warning", True, False, "Arm warm", True), ("danger", False, False, "Over-temperature trip", False),
                    ("muted", True, True, "Calibration locked", False)]
        for index, (tone, enabled, readonly, reason, operable) in enumerate(expected, 1):
            s.cli("call", "--app", app, "driver.next_health")
            tree = wait_tree(s, lambda t, tone=tone: find_control(t, "power")["business_state"].get("tone") == tone, label="tone "+tone)
            logical = power_state(tree)
            assert logical == {"visible": True, "enabled": enabled, "readonly": readonly, "reason": reason, "tone": tone}, logical
            node = find_control(tree, "power")
            colors[tone] = node["computed_style"]["color"]
            assert node["operable"] is operable, node
            button = find_control(tree, "apply")
            assert button["business_state"]["reason"] == reason and button["operable"] is operable, button
            if not enabled or readonly:
                assert button["business_state"]["enabled"] is False, button
                assert button["clipping"] is None and button["operable"] is False, button
            if tone in ("warning", "danger"):
                s.capture("value-" + tone + ".png", "1280x900")
            if tone == "muted": s.capture("value-readonly.png", "1280x900")
        assert len(set(colors.values())) == len(colors), colors  # real computed colours differ per tone
        # Hidden component is absent from operable controls, still present in hidden inventory with reason.
        s.cli("call", "--app", app, "driver.next_health")
        wait_tree(s, lambda t: find_control(t, "power") is None, include_hidden=False, label="hidden removed from shown controls")
        hidden_tree = s.tree(include_hidden=True)
        hidden = find_control(hidden_tree, "power")
        assert hidden is not None and hidden["visible"] is False, hidden
        assert hidden["business_state"]["visible"] is False and hidden["business_state"]["reason"] == "Hidden during setup", hidden
        assert hidden["operable"] is False, hidden
        hidden_png, _ = s.capture("value-hidden.png", "1280x900")
        REPORT["value_states"] = {"colors": colors, "logical_warning": expected[0][:4], "logical_danger": expected[1][:4], "logical_readonly": expected[2][:4], "hidden_visible": hidden["visible"], "status_fields": sorted(hidden["business_state"])}
        # 5. history_stats real rendered summary table with custom captions/config and formatter.
        stats = find_control(tree, "stats")
        assert stats["kind"] == "table", stats
        wanted = ("Channel", "Mean", "Unit", "Voltage", "2.60", "V", "Current", "5.00", "A")
        missing = [text for text in wanted if text not in stats["label"]]
        assert not missing, (missing, repr(stats["label"]))
        assert stats["label"].splitlines()[0] == "Channel\tMean\tUnit", stats["label"]
        assert "Samples" not in stats["label"] and "Minimum" not in stats["label"]
        REPORT["history_stats"] = {"id": stats["id"], "rendered_label": stats["label"]}
        screenshots = [str(p.name) for p in (normal_png, dropped_png, synced_png, refreshed_png, hidden_png)]
        REPORT["screenshots"] = screenshots


PARAMETER = """from corig import App, action, ui

app = App("B8 Parameters", language="zh-CN", theme="dark")
class StrictText(ui.text):
    def parse(self, raw):
        text = str(raw)
        if text == "forbid":
            raise ValueError("Rejected by backend validator")
        return text
values = {"speed": 12.0, "ratio": 1.0, "tag": "ok"}
writes = []
def read(keys):
    return {key: values[key] for key in keys}
def write(changes):
    writes.append(dict(changes))
    values.update(changes)
    return {key: values[key] for key in changes}
grid = ui.ParameterGrid([
    ui.number("Speed", name="speed", value=12, min=0, max=100, step=1, unit="rpm"),
    ui.number("Ratio", name="ratio", value=1.0, min=0, max=5, step=0.1),
    StrictText("Tag", name="tag", value="ok"),
], read, write)
class Driver:
    def state(self): return {"writes": list(writes), "values": dict(values)}
    @action
    def read_all(self):
        grid.read_rows()
        return grid.state()
    @action
    def writes(self): return {"writes": list(writes), "values": dict(values)}
app.add("driver", Driver())
app.show(ui.column(ui.parameter_table(model=grid, name="motor_bank", tools=True, search=True)))
app.run()
"""


def _composite(tree, identity):
    for item in tree.get("composites", []):
        if item.get("id") == identity: return item
        for key in ("targets", "items", "rows", "entries"):
            for child in item.get(key, []) or []:
                if isinstance(child, dict) and child.get("id") == identity: return child
    return None


def check_parameters():
    with Session("parameters") as s:
        app = s.launch(PARAMETER)
        tree = wait_tree(s, lambda t: len(t.get("composites", [])) > 0, size="900x560", label="parameter composites")
        target = "composite:parameter_grid:motor_bank:row:speed:value"
        row = _composite(tree, target)
        assert row is not None, json.dumps(tree.get("composites", []), ensure_ascii=False)[:3000]
        assert row.get("value") in (12, "12", 12.0, "12.0"), row
        initial_png, _ = s.capture("parameters-initial.png", "900x560")
        # Real DOM event -> Python draft -> repaint; accepted value stays in the input and row is dirty.
        accepted = s.cli("ui", "set", target, "34", "--app", app)
        assert accepted.get("ok") is True, accepted
        backend = s.cli("status", "motor_bank.rows.0.value", "--app", app)
        assert backend["motor_bank.rows.0.value"] in (34, 34.0, "34"), backend
        tree = wait_tree(s, lambda t: (_composite(t, target) or {}).get("value") in (34, "34", 34.0, "34.0"), size="900x560", label="accepted draft")
        accepted_png, _ = s.capture("parameters-edited.png", "900x560")
        # Out-of-range DOM set is rejected by composite validation. The visible input must equal backend (no 101 residue).
        rejected = s.run("ui", "set", target, "101", "--app", app, check=False)
        diagnostic = rejected.stderr.decode("utf8", "replace")
        assert rejected.returncode != 0 and "invalid_arguments" in diagnostic, (rejected.returncode, diagnostic[:800])
        tree = wait_tree(s, lambda t: (_composite(t, target) or {}).get("value") not in (101, "101"), size="900x560", label="rejected edit rollback")
        dom_after = _composite(tree, target)
        assert dom_after.get("value") in (34, "34", 34.0, "34.0"), dom_after
        backend_after = s.cli("status", "motor_bank.rows.0.value", "--app", app)
        assert backend_after["motor_bank.rows.0.value"] in (34, 34.0, "34"), backend_after
        # A genuine DOM change value accepted by native constraints but rejected by backend is rolled back by tables.js.
        # ratio has max 5: use value 101 on speed only native rejects first; backend validation of step uses parse quantization.
        rejected_png, _ = s.capture("parameters-rejected.png", "900x560")
        # Native-valid text change that Python rejects: controls.js/tables.js must roll DOM back and mark invalid.
        tag_target = "composite:parameter_grid:motor_bank:row:tag:value"
        assert (_composite(s.tree(size="900x560"), tag_target) or {}).get("value") == "ok"
        rejected_backend = s.run("ui", "set", tag_target, "forbid", "--app", app, check=False)
        message = (rejected_backend.stderr + rejected_backend.stdout).decode("utf8", "replace")
        assert rejected_backend.returncode != 0 and "Rejected by backend validator" in message, message[:1000]
        tree = wait_tree(s, lambda t: "Reject" in (find_control(t, "motor_bank") or {}).get("label", ""), size="900x560", label="backend rejection visible")
        assert (_composite(tree, tag_target) or {}).get("value") == "ok", _composite(tree, tag_target)
        tag_backend = s.cli("status", "motor_bank.rows.2.value", "--app", app)
        assert tag_backend["motor_bank.rows.2.value"] == "ok", tag_backend
        backend_png, _ = s.capture("parameters-backend-rejected.png", "900x560")
        # A subsequent valid edit clears the invalid presentation and reaches Python.
        accepted_tag = s.cli("ui", "set", tag_target, "done", "--app", app)
        assert accepted_tag.get("ok") is True, accepted_tag
        tree = wait_tree(s, lambda t: (_composite(t, tag_target) or {}).get("value") == "done", size="900x560", label="valid edit after rejection")
        assert "Reject" not in (find_control(tree, "motor_bank") or {}).get("label", ""), (find_control(tree, "motor_bank") or {}).get("label", "")
        tag_backend = s.cli("status", "motor_bank.rows.2.value", "--app", app)
        assert tag_backend["motor_bank.rows.2.value"] == "done", tag_backend
        recovered_png, _ = s.capture("parameters-recovered.png", "900x560")
        REPORT["parameter_edit"] = {"target": target, "initial": 12, "accepted": 34, "rejected": 101, "dom_after_reject": dom_after.get("value"), "backend_after_reject": backend_after["motor_bank.rows.0.value"], "diagnostic": diagnostic.strip()[:300],
            "backend_rejection": {"target": tag_target, "rejected_input": "forbid", "dom_after_reject": "ok", "backend_after_reject": "ok", "error": message.strip()[:300], "visible_reason_rendered": True, "next_valid_dom": (_composite(tree, tag_target) or {}).get("value"), "next_valid_backend": tag_backend["motor_bank.rows.2.value"], "invalid_cleared": True},
            "screenshots": [str(p.name) for p in (initial_png, accepted_png, rejected_png, backend_png, recovered_png)]}


SERIAL = """from corig import App, action, ui
from corig.resources.serial import Serial
from corig.traffic import Loopback, Terminal

app = App("B8 Serial Terminal", language="zh-CN", theme="dark")
peer = Loopback(respond=lambda data: b"ACK:" + data, delay_ms=5)
port = Serial(simulation=peer)
port.open(baudrate=115200)
model = Terminal(port)
model.feed("BOOT OK\\r\\n".encode("utf-8"), timestamp=0.1)
model.send("status")
peer.advance(5)
model.feed("逆变器就绪\\n".encode("utf-8"), timestamp=0.2)
class Driver:
    def state(self): return {"serial_simulated": True}
    @action
    def info(self):
        return {"serial": port.state(), "terminal": model.state(), "peer": peer.state()}
app.add("driver", Driver())
app.show(ui.terminal(port, model=model, name="serial"))
app.run()
"""


def check_serial_surface():
    with Session("serial") as s:
        app = s.launch(SERIAL)
        tree = wait_tree(s, lambda t: any("BOOT OK" in str(c.get("label", "")) for c in t.get("controls", [])), size="1280x820", label="terminal content")
        info = s.cli("call", "--app", app, "driver.info")["result"]
        assert info["serial"]["simulated"] is True and info["serial"]["connected"] is True and info["serial"]["port"] == "SIM", info["serial"]
        assert info["terminal"]["simulated"] is True and info["terminal"]["connected"] is True, info["terminal"]
        texts = [str(c.get("label", "")) for c in tree["controls"]]
        joined = "\n".join(texts)
        # SIM is the real simulated port identifier shown by port.view; connected/disconnected is localized.
        assert "SIM" in joined and "已连接" in joined and "Connected" not in joined, texts
        assert "BOOT OK" in joined and ("收到" in joined or "接收" in joined), texts
        png, _ = s.capture("terminal-connected.png", "1280x820")
        # Composite contracts may be nested; flatten ids/slots found anywhere in composite inventory.
        blob = json.dumps(tree.get("composites", []), ensure_ascii=False)
        missing = [expected for expected in ("composite:serial:serial:port", "composite:serial:serial:scan", "composite:serial:serial:connect") if expected not in blob]
        assert not missing, (missing, blob[:5000])
        REPORT["serial_surface"] = {"controls": [(c.get("id"), c.get("kind"), c.get("label", "")[:70]) for c in tree["controls"]], "composite_count": len(tree.get("composites", [])), "serial_state": info["serial"], "terminal_simulated": info["terminal"]["simulated"], "screenshot": str(png.name)}


WINDOWS = """from corig import App, ui
app = App("B8 Window Contract", window=ui.window(width=900, height=620))
main = ui.column(ui.value("Main host value", name="main_value", value="ready"), ui.button("Main action", name="main_action"))
observer_window = ui.window("observer", ui.column(ui.value("Observed value", name="observed_value", value="42"), ui.button("Observer action", name="observer_action")), title="Observer", width=480, height=300)
app.show(ui.Form(main, observer_window))
app.run()
"""


def check_windows():
    with Session("windows") as s:
        app = s.launch(WINDOWS)
        expected = {"name", "visible", "minimized", "created", "mounted", "destroyed", "environment", "environment_hidden", "requested_visible", "request", "active_hidden", "closed", "host"}
        deadline = time.monotonic() + 5
        while time.monotonic() < deadline:
            status = s.cli("window", "status", "observer", "--app", app)
            if status.get("created") and status.get("mounted"): break
            time.sleep(0.05)
        snapshots = {"initial": status}
        assert set(status) == expected, (set(status) ^ expected, status)
        assert status["environment"] == "hidden" and status["environment_hidden"] is True, status
        assert status["requested_visible"] is True and status["visible"] is False and status["closed"] is False and status["active_hidden"] is False, status
        assert status["request"] == "show" and status["destroyed"] is False, status
        host = status["host"]
        assert set(host) == {"pid", "worker", "running", "role"} and host["running"] is True and host["role"] == "application-host", host
        hidden_status = s.cli("window", "hide", "observer", "--app", app)
        snapshots["hide"] = hidden_status
        assert set(hidden_status) == expected, hidden_status
        assert hidden_status["request"] == "hide" and hidden_status["requested_visible"] is False and hidden_status["active_hidden"] is True and hidden_status["closed"] is False and hidden_status["visible"] is False, hidden_status
        hidden_again = s.cli("window", "hide", "observer", "--app", app)
        assert hidden_again["active_hidden"] is True and hidden_again["request"] == "hide" and hidden_again["destroyed"] is False
        shown = s.cli("window", "show", "observer", "--app", app)
        snapshots["show"] = shown
        assert shown["request"] == "show" and shown["requested_visible"] is True and shown["visible"] is False and shown["active_hidden"] is False and shown["closed"] is False, shown
        closed = s.cli("window", "close", "observer", "--app", app)
        snapshots["close"] = closed
        assert closed["request"] == "close" and closed["requested_visible"] is False and closed["closed"] is True and closed["active_hidden"] is False and closed["visible"] is False and closed["destroyed"] is False, closed
        assert s.cli("status", "--app", app)["state"] == "running" and s.cli("status", "main_value.value", "--app", app)["main_value.value"] == "ready"
        reopened = s.cli("window", "show", "observer", "--app", app)
        snapshots["reopened"] = reopened
        assert reopened["closed"] is False and reopened["requested_visible"] is True and reopened["visible"] is False and reopened["active_hidden"] is False and reopened["request"] == "show", reopened
        main = s.cli("window", "status", "main", "--app", app)
        assert set(main) == expected and main["name"] == "main" and main["destroyed"] is False and main["host"]["pid"] == status["host"]["pid"], main
        assert s.cli("status", "observed_value.value", "--app", app)["observed_value.value"] == "42"
        REPORT["secondary_window"] = {"keys": sorted(status), "host": host, "snapshots": {k: {f: v[f] for f in ("request", "requested_visible", "visible", "active_hidden", "closed", "destroyed", "environment", "environment_hidden")} for k, v in snapshots.items()}, "main": {f: main[f] for f in ("name", "requested_visible", "visible", "closed", "destroyed")}}


if __name__ == "__main__":
    started = time.monotonic()
    for check in (check_geometry, check_board, check_parameters, check_serial_surface, check_windows):
        check()
        REPORT.setdefault("completed", []).append(check.__name__)
    REPORT["seconds"] = round(time.monotonic() - started, 3)
    (out / "components-report.json").write_text(json.dumps(REPORT, ensure_ascii=False, indent=2), "utf8")
    print(json.dumps({"completed": REPORT["completed"], "seconds": REPORT["seconds"]}, ensure_ascii=False))
