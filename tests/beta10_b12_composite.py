"""Backend contract checks for stable composite UI subgoals (B5).

Usage: python -B tests/beta10_b12_composite.py

The unit section injects synthetic composites JSON through the exact dispatch
surface used by runtime instance operations and exercise checks. The optional
real-browser checks live at the end and require the built web bundle in an
isolated kit.
"""
import copy
import json
import os
import shutil
import subprocess
import sys
import time
from pathlib import Path
from urllib.parse import unquote

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "sdk"))
from runtime_ops import interaction as I


def serial_model(connected=False, available=True, visible=True, reachable=False, reason=""):
    return {
        "composites": [
            {"id": "composite:serial:port1:port", "component": "serial", "kind": "select",
             "owner": "port1", "slot": "port", "label": "Port", "visible": True,
             "reachable": True, "available": True, "disabled_reason": "",
             "value": "COM3", "state": {"choices": ["COM3", "COM4"], "connected": connected},
             "ui_only": True,
             "actions": [{"name": "select", "operation": "select_port", "effect": "ui",
                          "params": [{"name": "value", "type": "choice", "required": True,
                                      "choices": ["COM3", "COM4"]}]}]},
            {"id": "composite:serial:port1:baudrate", "component": "serial", "kind": "number",
             "owner": "port1", "slot": "baudrate", "visible": True, "reachable": True,
             "available": not connected, "disabled_reason": "Connected port uses negotiated baudrate" if connected else "",
             "value": 115200, "state": {"connected": connected}, "ui_only": True,
             "actions": [{"name": "set", "operation": "set_baudrate", "effect": "ui",
                          "params": [{"name": "value", "type": "number", "required": True}]}]},
            {"id": "composite:serial:port1:connect", "component": "serial", "kind": "button",
             "owner": "port1", "slot": "connect", "label": "Connect" if not connected else "Disconnect",
             "visible": True, "reachable": True, "available": available,
             "disabled_reason": reason, "value": "Disconnect" if connected else "Connect",
             "state": {"connected": connected, "port": "COM3", "baudrate": 115200},
             "ui_only": False,
             "actions": [{"name": "click", "operation": "close" if connected else "open",
                          "effect": "device",
                          "params": [] if connected else [
                              {"name": "port", "type": "choice", "required": True, "value": "COM3"},
                              {"name": "baudrate", "type": "number", "required": False, "value": 115200}],
                          "confirm": {"source": "ui-model", "path": "state.connected",
                                      "equals": True if not connected else False, "timeout_ms": 0}}]},
            {"id": "composite:serial:port1:status", "component": "serial", "kind": "status",
             "owner": "port1", "slot": "status", "visible": visible, "reachable": reachable,
             "available": available, "disabled_reason": reason,
             "value": "COM3 connected" if connected else "disconnected",
             "state": {"connected": connected}, "ui_only": True, "actions": []},
            {"id": "composite:serial:port1:scan", "component": "serial", "kind": "button",
             "owner": "port1", "slot": "scan", "visible": True, "reachable": True,
             "available": True, "disabled_reason": "", "ui_only": False,
             "actions": [{"name": "click", "operation": "scan", "effect": "device", "params": []}]},
        ]
    }


def expect_code(code, fn):
    try:
        fn()
    except I.CompositeTargetError as error:
        assert error.code == code, (error.code, str(error))
        assert str(error).startswith("composite." + code + ":"), str(error)
        return error
    raise AssertionError("Expected CompositeTargetError " + code)


def unit_resolution():
    model = serial_model()
    connect = I._composite_target(model, "composite:serial:port1:connect")
    action = I._validate_composite(connect, {"action": "click", "target": connect["id"]})
    resolved = I._composite_resolution(connect, action, {"action": "click"})
    assert resolved["effect"] == "device" and resolved["ui_only"] is False
    assert resolved["operation"] == "open" and resolved["confirmed_by"]["source"] == "ui-model"
    assert resolved["before"]["state"]["connected"] is False
    port = I._composite_target(model, "composite:serial:port1:port")
    port_action = I._validate_composite(port, {"action": "select", "target": port["id"]})
    assert port_action["effect"] == "ui"
    assert I._composite_resolution(port, port_action, {"action": "select"})["ui_only"] is True


def unit_diagnostics():
    model = serial_model()
    expect_code("unregistered_target", lambda: I._composite_target(model, "composite:serial:ghost:connect"))
    duplicate = copy.deepcopy(model)
    duplicate["composites"].append(copy.deepcopy(duplicate["composites"][2]))
    expect_code("ambiguous_target", lambda: I._composite_target(duplicate, "composite:serial:port1:connect"))
    disabled = serial_model(available=False, reason="Port is blocked by another owner")
    row = I._composite_target(disabled, "composite:serial:port1:connect")
    error = expect_code("disabled_target", lambda: I._validate_composite(row, {"action": "click"}))
    assert "blocked by another owner" in str(error)
    hidden = serial_model(visible=False, reachable=False)
    row = I._composite_target(hidden, "composite:serial:port1:status")
    expect_code("hidden_target", lambda: I._validate_composite(row, {"action": "click"}))
    status = I._composite_target(model, "composite:serial:port1:status")
    expect_code("unsupported_action", lambda: I._validate_composite(status, {"action": "set"}))
    overflow = serial_model(visible=False, reachable=True)
    row = I._composite_target(overflow, "composite:serial:port1:connect")
    assert I._validate_composite(row, {"action": "click"})["effect"] == "device"
    broken = copy.deepcopy(model)
    broken["composites"][2]["actions"][0]["effect"] = "maybe"
    row = I._composite_target(broken, "composite:serial:port1:connect")
    expect_code("invalid_model", lambda: I._validate_composite(row, {"action": "click"}))


def unit_checks_use_same_model():
    model = serial_model()
    dispatch = lambda cmd: model
    assert I._check_control(dispatch, "visible", "composite:serial:port1:connect", True) == (True, True)
    assert I._check_control(dispatch, "enabled", "composite:serial:port1:connect", True) == (True, True)
    assert I._check_control(dispatch, "value", "composite:serial:port1:status", "disconnected") == (True, "disconnected")
    disabled = serial_model(available=False, reason="blocked")
    assert I._check_control(lambda cmd: disabled, "locked", "composite:serial:port1:connect", True) == (True, True)
    hidden = serial_model(visible=False, reachable=True)
    assert I._check_control(lambda cmd: hidden, "visible", "composite:serial:port1:status", True) == (False, False)
    assert I._check_control(lambda cmd: hidden, "hidden", "composite:serial:port1:status", True) == (True, True)


class Harness:
    def __init__(self, model):
        self.model = model
        self.frames = 0
        self.performed = []
        self.payloads = []

    def app(self):
        class App:
            def value(self):
                return ""
        return App()

    def frame(self, *args):
        self.frames += 1

    def snapshot(self):
        return {}

    def exchange(self, message, expected):
        assert message.startswith("frame @ui:") and expected == "ui"
        cmd = json.loads(unquote(message[len("frame @ui:"):]))
        self.payloads.append(cmd)
        if cmd["action"] == "tree":
            return "ui " + json.dumps(self.model)
        if cmd["action"] == "click" and cmd["target"] == "composite:serial:port1:connect":
            self.model = serial_model(connected=True)
            return "ui " + json.dumps({"dispatch": ["serial.open", {"port": "COM3", "baudrate": 115200}]})
        if cmd["action"] == "select" and cmd["target"] == "composite:serial:port1:port":
            return "ui " + json.dumps({"dispatch": ["serial.configure", {"port": "COM4"}]})
        raise AssertionError("Unexpected browser command " + repr(cmd))

    def perform(self, name, values, exercise=False):
        self.performed.append((name, values, exercise))


def unit_web_command_roundtrip():
    h = Harness(serial_model())
    result = I._web_command(h.app(), h.exchange, h.frame, h.snapshot, h.perform,
                            {"action": "click", "target": "composite:serial:port1:connect"}, False)
    assert h.performed == [("serial.open", {"port": "COM3", "baudrate": 115200}, False)], h.performed
    assert h.payloads[0]["action"] == "tree" and h.payloads[1]["action"] == "click"
    resolved = result["resolved"]
    assert resolved["effect"] == "device" and resolved["ui_only"] is False
    assert resolved["operation"] == "open" and resolved["before"]["state"]["connected"] is False
    assert resolved["confirmation"]["source"] == "ui-model"
    assert resolved["confirmation"]["confirmed"] is True
    assert resolved["confirmation"]["after"]["state"]["connected"] is True
    assert "resolved" in result and "dispatch" not in result
    h2 = Harness(serial_model())
    result2 = I._web_command(h2.app(), h2.exchange, h2.frame, h2.snapshot, h2.perform,
                             {"action": "select", "target": "composite:serial:port1:port", "value": "COM4"}, False)
    assert h2.payloads[0]["action"] == "tree" and h2.payloads[1]["action"] == "select"
    assert result2["resolved"]["ui_only"] is True and result2["resolved"]["effect"] == "ui"
    assert len(h2.payloads) == 3 and h2.payloads[2]["action"] == "tree"
    h3 = Harness(serial_model())
    expect_code("unregistered_target", lambda: I._web_command(h3.app(), h3.exchange, h3.frame, h3.snapshot,
                h3.perform, {"action": "click", "target": "composite:serial:nope:connect"}, False))
    assert [p["action"] for p in h3.payloads] == ["tree"] and h3.performed == []
    h4 = Harness(serial_model())
    expect_code("unsupported_action", lambda: I._web_command(h4.app(), h4.exchange, h4.frame, h4.snapshot,
                h4.perform, {"action": "set", "target": "composite:serial:port1:status", "value": "x"}, False))
    assert [p["action"] for p in h4.payloads] == ["tree"] and h4.performed == []


def unit_check_projection():
    h = Harness(serial_model(visible=False, reachable=True))
    h.model.update(issues=[], warnings=[], measurements={"version": 1, "items": []}, panel_diagnostics={})
    result = I._web_command(h.app(), h.exchange, h.frame, h.snapshot, h.perform,
                            {"action": "check"}, False)
    assert "composites" in result and len(result["composites"]) == 5
    assert "measurements" in result and "panel_diagnostics" in result
    assert "usability" not in result and "advice" not in result


class NoopHarness(Harness):
    def exchange(self, message, expected):
        assert message.startswith("frame @ui:") and expected == "ui"
        cmd = json.loads(unquote(message[len("frame @ui:"):]))
        self.payloads.append(cmd)
        if cmd["action"] == "tree":
            return "ui " + json.dumps(self.model)
        return "ui " + json.dumps({"ok": True})


def unit_internal_ui_actions_bypass_unknown_verb_hook():
    from types import SimpleNamespace
    from runtime_ops.commands import CommandDispatcher
    dispatcher = object.__new__(CommandDispatcher)
    dispatcher.app = SimpleNamespace(_epoch=0)
    seen = []
    dispatcher._handlers = {"ui": lambda cmd, full, exercise: seen.append((cmd["action"], full)) or {"ok": True}}
    dispatcher._unknown_ui_action = lambda cmd: {"intercepted": cmd["action"]}
    assert dispatcher.dispatch({"op": "ui", "action": "__navigation"}) == {"ok": True}
    assert dispatcher.dispatch({"op": "ui", "action": "__navigate", "target": "view"}) == {"ok": True}
    assert seen == [("__navigation", False), ("__navigate", False)] and dispatcher.app._epoch == 2
    assert dispatcher.dispatch({"op": "ui", "action": "set_value", "target": "send"}) == {"intercepted": "set_value"}
    assert dispatcher.app._epoch == 2


def unit_confirmation_failure_is_not_success():
    h = NoopHarness(serial_model())
    error = expect_code("confirmation_failed", lambda: I._web_command(
        h.app(), h.exchange, h.frame, h.snapshot, h.perform,
        {"action": "click", "target": "composite:serial:port1:connect"}, False))
    assert "state.connected" in str(error), str(error)
    assert h.performed == []
    assert [p["action"] for p in h.payloads] == ["tree", "click", "tree"]


def e2e(kit):
    """Real WebView DOM through an isolated portable kit with 002-minimal loopback."""
    exe = Path(kit).resolve() / "corig.exe"
    base = ROOT / "build/verification/beta10-b12-r0/composite-window/e2e-runtime"
    if base.exists():
        shutil.rmtree(base)
    (base / "profile").mkdir(parents=True)
    (base / "data").mkdir()
    env = {k: v for k, v in os.environ.items() if not k.startswith("CORIG_")}
    env.update(CORIG_SCOPE="b5-composite-e2e", CORIG_DATA=str(base / "data"),
               USERPROFILE=str(base / "profile"), LOCALAPPDATA=str(base / "profile"),
               PYTHONDONTWRITEBYTECODE="1")
    running = set()
    evidence = {"checks": []}

    def raw(*args, ok=True):
        proc = subprocess.run([str(exe), *map(str, args)], env=env, capture_output=True,
                              text=True, encoding="utf8", timeout=45)
        text = proc.stdout.strip() or proc.stderr.strip()
        data = json.loads(text) if text else None
        if ok and proc.returncode != 0:
            raise AssertionError(f"CLI failed {args}: {proc.stdout} {proc.stderr}")
        return proc.returncode, data

    def checked(name, condition, detail=None):
        if not condition:
            raise AssertionError(f"{name}: {detail}")
        evidence["checks"].append({"name": name, "ok": True, **({"detail": detail} if detail is not None else {})})

    def tree(app):
        _, model = raw("ui", "tree", "--app", app, "--size", "1024x720")
        return model

    def launch():
        _, info = raw("run", ROOT / "tests/fixtures/minimal-loopback/main.py", "--hidden", "--demo")
        running.add(info["app"])
        return info["app"]

    def stop(app):
        raw("stop", "--app", app)
        running.discard(app)

    try:
        first = launch()
        second = launch()
        model = tree(first)
        rows = {row["id"]: row for row in model["composites"]}
        checked("real model emits composites", len(rows) >= 17 and all(k in rows for k in (
            "composite:serial:port:connect", "composite:serial:port:port", "composite:terminal:terminal:message",
            "composite:terminal:terminal:send")), {"count": len(rows)})
        connect_id = "composite:serial:port:connect"
        checked("initial disabled reason from DOM", rows["composite:terminal:terminal:send"]["available"] is False
                and rows["composite:terminal:terminal:send"]["disabled_reason"] == "disabled", rows["composite:terminal:terminal:send"])
        hidden = rows.get("composite:serial:port:error")
        checked("real hidden composite reported", hidden is not None and hidden["visible"] is False and hidden["available"] is False, hidden)
        _, set_result = raw("ui", "set", "composite:terminal:terminal:message", "PAYLOAD-E2E", "--app", first)
        checked("real composite set input", set_result["ok"] and set_result["resolved"]["ui_only"] is True
                and set_result["resolved"]["confirmation"]["after"]["value"] == "PAYLOAD-E2E", set_result["resolved"])
        _, connected = raw("ui", "click", connect_id, "--app", first)
        confirmed = connected["resolved"]["confirmation"]
        checked("real composite connect confirmed", connected["ok"] and connected["resolved"]["effect"] == "device"
                and connected["resolved"]["ui_only"] is False and confirmed["confirmed"] is True
                and confirmed["after"]["state"]["connected"] is True, connected["resolved"])
        # The sibling instance is independent; connecting first must not alter second.
        other = {row["id"]: row for row in tree(second)["composites"]}
        checked("real multi-instance isolation", other[connect_id]["state"]["connected"] is False
                and other[connect_id]["available"] is True, other[connect_id]["state"])
        _, sent = raw("ui", "click", "composite:terminal:terminal:send", "--app", first)
        checked("real terminal send via composite", sent["ok"] and sent["resolved"]["ui_only"] is False
                and sent["resolved"]["operation"] == "send", sent["resolved"])
        time.sleep(0.3)
        after = tree(first)
        controls = {c["id"]: c for c in after["controls"]}
        checked("real loopback receive visible in UI state", int(controls["terminal.received"]["value"]) == len("PAYLOAD-E2E\r\n")
                and controls["terminal.error"].get("value", "") == "", {"received": controls["terminal.received"]["value"], "error": controls["terminal.error"]})
        _, cleared = raw("ui", "click", "composite:terminal:terminal:clear", "--app", first)
        cleared_count = next(c["value"] for c in tree(first)["controls"] if c["id"] == "terminal.received")
        checked("real terminal clear", cleared["ok"] and cleared_count == "0", cleared_count)
        _, disconnected = raw("ui", "click", connect_id, "--app", first)
        check = disconnected["resolved"]["confirmation"]
        checked("real composite disconnect confirmed", disconnected["ok"] and disconnected["resolved"]["operation"] == "close"
                and check["confirmed"] is True and check["after"]["state"]["connected"] is False, disconnected["resolved"])
        code, disabled = raw("ui", "click", "composite:terminal:terminal:send", "--app", first, ok=False)
        checked("disabled real target structured", code == 1 and "composite.disabled_target:" in disabled["error"], disabled.get("error"))
        code, missing = raw("ui", "click", "composite:serial:port:no_such", "--app", first, ok=False)
        checked("unregistered real target structured", code == 1 and "composite.unregistered_target:" in missing["error"], missing.get("error"))
        code, invisible = raw("ui", "click", "composite:serial:port:error", "--app", first, ok=False)
        checked("hidden real target structured", code == 1 and "composite.hidden_target:" in invisible["error"], invisible.get("error"))
        stop(second)
        checked("sibling stop leaves first running", second not in {row["app"] for row in raw("list")[1]} and first in {row["app"] for row in raw("list")[1]})
        stop(first)
        out = ROOT / "build/verification/beta10-b12-r0/composite-window/evidence"
        out.mkdir(parents=True, exist_ok=True)
        (out / "b5-e2e-first-tree.json").write_text(json.dumps(model, ensure_ascii=False, indent=2), "utf8")
        (out / "b5-e2e-after-send-tree.json").write_text(json.dumps(after, ensure_ascii=False, indent=2), "utf8")
        (out / "b5-e2e-results.json").write_text(json.dumps(evidence, ensure_ascii=False, indent=2), "utf8")
        print("real browser ok", len(evidence["checks"]))
    finally:
        for app in list(running):
            try:
                raw("stop", "--app", app, ok=False)
            except Exception:
                pass


if __name__ == "__main__":
    kit = sys.argv[1] if len(sys.argv) > 1 else None
    if not kit:
        for name, fn in list(globals().items()):
            if name.startswith("unit_") and callable(fn):
                fn()
                print("ok", name)
        print(json.dumps({"ok": True, "tests": [n for n in globals() if n.startswith("unit_")]}))
    else:
        for name, fn in list(globals().items()):
            if name.startswith("unit_") and callable(fn):
                fn()
                print("ok", name)
        e2e(kit)
