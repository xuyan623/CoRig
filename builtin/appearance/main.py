"""Edit the user preference shared by applications without a project override."""
from pathlib import Path
from corig import App, tr


class Appearance:
    page = Path(__file__).resolve().parents[2]/"web/appearance.html"
    devices = {}
    global_settings = True

    def fields(self, snapshot: dict) -> list[str]:
        return []


app = App(tr("appearance"))
app.show(Appearance())
app.run()
