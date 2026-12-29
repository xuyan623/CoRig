"""Frame diffs, language and theme state for one runtime session."""
import json
import os
import sys
import time
from urllib.parse import quote, urlencode

import languages
import themes
import view_settings


class Presentation:
    """Render stateful surfaces without knowing the host transport."""

    def __init__(self, app, windows, exchange, output, snapshot, station, *, theme_switch, project_theme):
        self.app = app
        self.windows = windows
        self.exchange = exchange
        self.output = output
        self.snapshot = snapshot
        self.station = station
        self.theme_switch = theme_switch
        self.project_theme = project_theme
        self.revision = 0
        self.last_fields = {}
        self.last_snapshot = None
        self.last_notice = None
        self.override = ""
        self.current = {}
        self.next_check = 0
        self.language_override = ""
        self.locale_state = {}

    @staticmethod
    def _frame_changes(previous, fields):
        # Leave static HTML, layout and unchanged values in the renderer.
        changes = {}
        for i, (a, b) in enumerate(zip(previous, fields)):
            if a == b:
                continue
            if i % 3 == 2 and "kind=parameter_grid" in fields[i - 1]:
                old, new = json.loads(a), json.loads(b)
                rows = new["rows"]
                if len(rows) == len(old["rows"]):
                    new["rows"] = {j: v for j, v in enumerate(rows) if v != old["rows"][j]}
                    changes[i] = new
                    continue
            changes[i] = b
        return changes

    def submit_frame(self, view, fields):
        # Stream buffers update independently. Do not resend unchanged field packets.
        if self.last_fields.get(view) == fields and not self.app.notifications:
            return
        prefix = "" if view == "dashboard" else f"to {view} "
        previous = self.last_fields.get(view)
        if previous and len(previous) == len(fields) and self.app.page.name == "controls.html":
            changes = self._frame_changes(previous, fields)
            packet = "@patch:" + quote(json.dumps(changes, ensure_ascii=False), safe="")
        else:
            packet = "|".join(quote(s, safe="") for s in fields)
        self.exchange(prefix + "frame " + packet, "painted")
        self.last_fields[view] = fields
        self.revision += 1

    def frame(self, value, state, only=None):
        app = self.app
        windows = self.windows
        if only in windows:
            self.submit_frame(only, [languages.text(windows[only]["title"]), *app.view.fields(state, only)])
            return
        self.last_notice = app.notifications[0] if app.notifications else None
        if app.view:
            fields = [languages.text(app.title), *app.view.fields(state)]
            if app.page.name == "controls.html":
                switch = self.theme_switch
                fields[1] += "&" + urlencode(dict(theme_switch=app.theme_switch if switch is None else switch,
                    project=os.path.normcase(os.path.abspath(sys.argv[0])), preview=os.getenv("CORIG_PREVIEW", "0")))
            if app.page.name == "controls.html" and app.notifications:
                fields[1] += "&" + urlencode({"notice": json.dumps(app.notifications[0])})
        else:
            fields = [languages.text(app.title), languages.text(app.heading), value, *app.actions]
        self.submit_frame("dashboard", fields)
        if only:
            return
        for key, spec in windows.items():
            data = [languages.text(spec["title"]), *app.view.fields(state, key)]
            self.submit_frame(key, data)
        self.last_snapshot = state

    def repaint(self):
        self.frame(str(self.app.value()), self.snapshot())

    def apply_theme(self, change=""):
        """Apply to live surfaces only. Never restart an instrument or reload the page."""
        app = self.app
        explicit = change or self.override or app.theme or self.project_theme
        colors = themes.palette(explicit or themes.selected(), app.accent)
        self.next_check = time.monotonic() + .5
        if change:
            self.override = change
        if getattr(app.view, "global_settings", False):
            colors["choices"] = ",".join(themes.available())
        language = self.language_override or languages.SETTING or getattr(app, "language", "") or languages.selected()
        if (self.locale_state.get("language"), self.locale_state.get("locale")) != (language, languages.resolve(language)):
            self.locale_state.update(languages.presentation(language))
            if app.heading is not None:
                title = " ".join(languages.text(app.title).splitlines())
                self.output.write(("title " + title + "\n").encode())
                for key, spec in self.windows.items():
                    child_title = " ".join(languages.text(spec["title"]).splitlines())
                    self.output.write(f"to {key} title {child_title}\n".encode())
        elif not change and colors == self.current:
            return False
        if self.station:
            self.station._request("palette", **colors)
        if app.heading is not None:
            host_style = "fixed" if explicit else "accent" if app.accent else "auto"
            message = "palette " + urlencode(dict(colors, hostStyle=host_style, choices=",".join(themes.available()), **self.locale_state,
                                             preferences=json.dumps(view_settings.read(), ensure_ascii=False)))
            self.last_fields.clear()
            self.exchange(message, "painted")
            for key in self.windows:
                self.exchange(f"to {key} " + message, "painted")
            if hasattr(app.view, "apply_theme"):
                app.view.apply_theme(colors)
        self.current = colors
        return True

    def refresh_theme(self, change=""):
        if self.apply_theme(change) and self.app.heading is not None:
            self.repaint()

    def choose_language(self, value, *, persist):
        if persist:
            languages.save(value)
            self.language_override = ""
        else:
            languages.resolve(value)
            self.language_override = value
        self.refresh_theme()

    def change_language(self, value):
        if value:
            self.choose_language(value, persist=False)
        return dict(language=self.locale_state["language"], resolved=self.locale_state["locale"])

    def choose_theme(self, value, *, persist):
        if persist:
            themes.save(value)
            self.override = ""
            self.apply_theme()
        else:
            self.apply_theme(value)
        self.repaint()

    def change_theme(self, value):
        self.refresh_theme(value)
        return {"theme": self.current["theme"], "mode": self.current["mode"]}
