"""Dispatch runtime wire commands to observation, interaction and action operations."""
import time

from runtime_ops import observe
from runtime_ops import state as state_ops
from runtime_ops.capture import capture
from runtime_ops.interaction import exercise_step, interact


_FALLTHROUGH = object()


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
        return observe.describe_window(
            cmd, observed, op, full, started,
            app=self.app, app_id=self.app_id, station=self.station, windows=self.windows,
            embedded=self.embedded, displays=self.displays, metrics=self.metrics,
            page_errors=self.page_errors, locale_state=self.presentation.locale_state,
            current=self.presentation.current, exchange=self.exchange, snapshot=self.snapshot,
            frame=self.presentation.frame, capture=capture, dispatch=self.dispatch,
            revision=lambda: self.presentation.revision)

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
        return {k: summary[k] for k in ("app", "title", "pid", "view", "visible")}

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
