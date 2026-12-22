"""Execute device, service and form actions on the runtime thread."""
import view_settings


class ActionRunner:
    """Route public actions and keep per-device failures and paint semantics."""

    def __init__(self, app, *, station, embedded, preview, errors, presentation):
        self.app = app
        self.station = station
        self.embedded = embedded
        self.preview = preview
        self.errors = errors
        self.presentation = presentation

    def _guard_preview(self, name, exercise):
        if (self.preview and not exercise and name != "_appearance"
                and name not in ("runtime.tab", "runtime.log") and not name.endswith(".view.read")):
            raise ValueError("Preview has no device actions")

    def _export(self, params):
        owner = ""
        try:
            owner = params.pop("owner", "")
            self.errors.pop(owner, None)
            if params.get("request"):
                chart = self.app.devices[owner]
                if chart.export_request != params["request"]:
                    return
                chart.export_request = ""
                chart.exported = view_settings.export(params["extension"], params["data"], chart.export_path)
                return
            if params.get("extension") == "csv" and owner in self.embedded:
                path = view_settings.pick("csv", True)
                if path:
                    return self.embedded[owner].call(params["node"] + ".export_csv", path=path)
                return
            return view_settings.export(params["extension"], params["data"])
        except Exception as exc:
            if owner:
                self.errors[owner] = str(exc)
            else:
                self.app.error(str(exc))
            raise

    def _call_embedded(self, owner, method, params):
        self.errors.pop(owner, None)
        try:
            answer = self.embedded[owner].call(method, **params)
            if method.endswith(".list_ports"):
                node = method.partition(".")[0]
                for panel in self.embedded[owner]._panels:
                    if panel.node == node:
                        panel.ports = answer
            return answer
        except Exception as exc:
            self.errors[owner] = str(exc)
            raise

    def _invoke(self, name, params, paint):
        app = self.app
        target = name.partition(".")[0]
        self.errors.pop(target, None)
        previous_error = app.notifications[0] if app.notifications else None
        try:
            result = app.invoke(name, params)
            if previous_error and previous_error.get("owner") == target and app.notifications[0] is previous_error:
                app.notify("", level="info")
            return result
        except Exception as exc:
            if target in app.devices:
                self.errors[target] = str(exc)
            app.error(str(exc))
            app.notifications[0]["owner"] = target
            raise
        finally:
            if paint and app.heading is not None:
                self.presentation.repaint()

    def perform(self, name, params, *, exercise=False, paint=True):
        app = self.app
        if name == "_preferences":
            view_settings.save(params["key"], params["value"])
            return
        if name == "_language":
            persist = bool(getattr(app.view, "global_settings", False))
            return self.presentation.choose_language(params["language"], persist=persist)
        self._guard_preview(name, exercise)
        if name == "_export":
            return self._export(params)
        if name == "_appearance" and app.heading is not None:
            persist = bool(getattr(app.view, "global_settings", False))
            return self.presentation.choose_theme(params["theme"], persist=persist)
        if self.station:
            return self.station.call(name, **params)
        owner, _, method = name.partition(".")
        if owner in self.embedded:
            return self._call_embedded(owner, method, params)
        return self._invoke(name, params, paint)

    def batch(self, steps):
        results = []
        # Check each action against current state. Paint once, including partial failure.
        try:
            for i, (name, params) in enumerate(steps):
                self.app._epoch += 1
                try:
                    results.append(self.perform(name, params, paint=False))
                except Exception as exc:
                    raise ValueError(f"Step {i+1} ({name}) failed after {i} successful calls: {exc}") from exc
        finally:
            if not self.station and self.app.heading is not None:
                self.presentation.repaint()
        return dict(ok=True, results=results)
