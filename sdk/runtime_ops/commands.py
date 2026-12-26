"""Dispatch runtime wire commands to observation, interaction and action operations."""
import os
import time

from runtime_ops import observe
from runtime_ops import state as state_ops
from runtime_ops.capture import capture
from runtime_ops.interaction import exercise_step, interact


_FALLTHROUGH = object()


def _identity_fields():
    """Describe this live instance without changing the native host PID contract."""
    from runtime_ops.lifecycle import _host_process
    fields = {
        "role": "launcher" if os.getenv("CORIG_LAUNCHER") == "1" else "worker",
        "host_running": _host_process()["running"],
        "state": "running",
    }
    launcher = os.getenv("CORIG_LAUNCHER_APP")
    if launcher:
        try:
            pid = int(os.environ["CORIG_LAUNCHER_PID"])
        except (KeyError, ValueError):
            pid = None
        fields["launcher"] = {"app": launcher, "pid": pid}
    return fields


class CommandDispatcher:
    """Keep command routing separate from the host event loop and transport."""

    def __init__(self, *, app, window_request, preview, exercise_name, scenario, pending_steps,
                 wait_deadlines, station, embedded, exchange, snapshot, presentation, actions,
                 app_id, windows, displays, metrics, page_errors):
        self.app = app
        self.window_request = window_request
        self.preview = preview
        self.exercise_name = exercise_name
        self.scenario = scenario
        self.pending_steps = pending_steps
        self.wait_deadlines = wait_deadlines
        self.station = station
        self.embedded = embedded
        self.exchange = exchange
        self.snapshot = snapshot
        self.presentation = presentation
        self.actions = actions
        self.app_id = app_id
        self.windows = windows
        self.displays = displays
        self.metrics = metrics
        self.page_errors = page_errors
        self._handlers = {
            "window": self._window,
            "preview_info": self._preview_info,
            "advance": self._advance,
            "observe": self._observe,
            "list": self._list,
            "exercise": self._exercise,
            "ui": self._ui,
            "language": self._language,
            "theme": self._theme,
            "read": self._read,
            "batch": self._batch,
            "call": self._call,
        }
        if preview:
            self._handlers["review_window"] = self._review_window

    def dispatch(self, cmd: dict, *, exercise=False, observed=None) -> dict:
        """Filter at the producer so routine actions do not transport device histories."""
        if cmd.get("op") == "ui" and isinstance(cmd.get("action"), str):
            from wire import UI_ACTIONS
            # __* names are internal transport/disclosure actions (for example
            # __navigation for review tabs), never public user verbs.
            if not cmd["action"].startswith("__") and cmd["action"] not in UI_ACTIONS:
                return self._unknown_ui_action(cmd)
        self.app._epoch += 1
        op = cmd["op"]
        full = cmd.get("full", False)
        handler = self._handlers.get(op)
        if handler is not None:
            result = handler(cmd, full, exercise)
            if result is not _FALLTHROUGH:
                return result
        elif op not in ("capture", "status", "inspect"):
            raise ValueError("Unsupported command")
        started = time.perf_counter()
        target = cmd.get("target")
        if target:
            return state_ops.read_target(self.app, self.embedded, self.station, target, full, self.app_id)
        result = observe.describe_window(
            cmd, observed, op, full, started,
            app=self.app, app_id=self.app_id, station=self.station, windows=self.windows,
            embedded=self.embedded, displays=self.displays, metrics=self.metrics,
            page_errors=self.page_errors, locale_state=self.presentation.locale_state,
            current=self.presentation.current, exchange=self.exchange, snapshot=self.snapshot,
            frame=self.presentation.frame, capture=capture, dispatch=self.dispatch,
            revision=lambda: self.presentation.revision)
        if op == "status" and isinstance(result, dict):
            result.update(_identity_fields())
        return result

    def _window(self, cmd, full, exercise):
        return self.window_request(cmd["name"], cmd["operation"])

    def _review_window(self, cmd, full, exercise):
        return state_ops.review_window_report(self.app, self.exercise_name)

    def _preview_info(self, cmd, full, exercise):
        return observe.preview_info(self.preview, self.scenario, self.exercise_name)

    def _advance(self, cmd, full, exercise):
        self.app.advance(int(cmd["ms"]))
        return dict(elapsed_ms=self.app.elapsed_ms)

    def _observe(self, cmd, full, exercise):
        return observe.observe_command(self.dispatch, cmd)

    def _list(self, cmd, full, exercise):
        summary = self.dispatch({"op": "status"})
        keys = ("app", "title", "pid", "view", "visible", "host", "role", "launcher",
                "host_running", "state")
        return {k: summary[k] for k in keys if k in summary}

    def _exercise(self, cmd, full, exercise):
        return exercise_step(self.exercise_name, self.preview, self.pending_steps, self.dispatch,
                             self.app, self.snapshot, self.wait_deadlines)

    def _ui(self, cmd, full, exercise):
        result = interact(self.station, self.app, self.exchange, self.presentation.frame,
                          self.snapshot, self.actions.perform, cmd, exercise)
        if cmd["action"] not in ("tree", "check", "explain") or cmd.get("size"):
            self.presentation.revision += 1
        result["revision"] = self.presentation.revision
        return result

    def _unknown_ui_action(self, cmd):
        """Explain a rejected verb from read-only UI facts; never dispatch it."""
        from difflib import get_close_matches
        from wire import UI_ACTIONS
        action, target, app = cmd.get("action"), cmd.get("target"), self.app_id
        base = {"error": "", "operation": "ui", "hint": "corig ui --help",
                "app": app, "action": action}
        model, inspection_error = None, None
        try:
            model = interact(self.station, self.app, self.exchange, self.presentation.frame,
                             self.snapshot, self.actions.perform,
                             {"action": "tree", "include_hidden": True}, False)
        except Exception as error:
            inspection_error = str(error)
        controls = [row for row in (model or {}).get("controls", []) if isinstance(row, dict)]
        composites = [row for row in (model or {}).get("composites", []) if isinstance(row, dict)]
        if target:
            control = next((row for row in controls if row.get("id") == target), None)
            composite = next((row for row in composites if row.get("id") == target), None)
            if control is not None or composite is not None:
                if control is not None:
                    from authoring import _live_control_verbs
                    allowed = _live_control_verbs(control)
                    kind = control.get("kind", "unknown")
                    label = "control"
                else:
                    allowed = []
                    for item in composite.get("actions", []):
                        name = item if isinstance(item, str) else item.get("name")
                        if isinstance(name, str) and name not in allowed:
                            allowed.append(name)
                    allowed.extend(name for name in ("explain", "reveal") if name not in allowed)
                    kind = composite.get("kind", "composite")
                    label = "composite target"
                message = (f"Unknown ui action {action!r} for {label} {target!r} ({kind}); "
                           f"available verbs: {', '.join(allowed) or 'none'}. Nothing was executed.")
                result = {**base, "error": message, "code": "unknown_ui_action",
                          "object": target, "allowed": allowed,
                          "missing": ["a supported verb for this control"],
                          "correction": f"corig ui explain {target} --app {app}",
                          "option": "action", "kind": kind}
                if composite is not None:
                    result.update(component=composite.get("component"), slot=composite.get("slot"))
                return result
            ids = [str(row.get("id")) for row in (*controls, *composites) if row.get("id") is not None]
            suggestions = get_close_matches(str(target), ids, n=5, cutoff=0.35)
            discovery = f"corig ui tree --app {app}"
            message = f"Unknown control {target!r} in instance {app}; it was not operated."
            if suggestions:
                message += " Similar ids: " + ", ".join(suggestions) + "."
            if inspection_error:
                message += " The live UI inventory was unavailable: " + inspection_error[:160]
            return {**base, "error": message, "code": "unknown_control",
                    "object": target, "option": "target",
                    "allowed": [discovery, f"corig ui explain CONTROL_ID --app {app}", "corig list"],
                    "missing": ["an existing control id in this instance"],
                    "correction": discovery, "available": ids[:32], "suggestions": suggestions}
        allowed = list(UI_ACTIONS)
        message = (f"Unknown ui action {action!r} for instance {app}; available actions: "
                   f"{', '.join(allowed)}. Nothing was executed.")
        return {**base, "error": message, "code": "unknown_ui_action", "object": action,
                "allowed": allowed, "missing": ["a supported ui action"],
                "correction": f"corig ui tree --app {app}", "option": "action"}

    def _language(self, cmd, full, exercise):
        return self.presentation.change_language(cmd["language"])

    def _theme(self, cmd, full, exercise):
        return self.presentation.change_theme(cmd["theme"])

    def _read(self, cmd, full, exercise):
        return state_ops.read_resource(self.app, self.embedded, self.station,
                                       cmd["target"], cmd["since"], cmd["limit"])

    def _batch(self, cmd, full, exercise):
        return self.actions.batch(cmd["steps"])

    def _call(self, cmd, full, exercise):
        answer = self.actions.perform(cmd["name"], cmd["params"])
        if not full:
            return dict(ok=True, result=answer) if answer is not None else dict(ok=True)
        return _FALLTHROUGH
