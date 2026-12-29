"""A real guarded dashboard; all side effects stay in this temporary project."""
from pathlib import Path
import os
from corig import App, ui

root = Path(__file__).parent


def record(event):
    with (root/"events.log").open("a", encoding="ascii") as output:
        print(os.getpid(), event, file=output)


def can_stop():
    allowed = (root/"allow").exists()
    record("allow" if allowed else "refuse")
    return allowed


options = {"tab_close": "desktop"} if (root/"keep").exists() else {}
app = App("Exit test", can_stop=can_stop, **options)
app.show(ui.text("Channel", name="ch1_name", value="initial"))
app.on_close(lambda: record("cleanup"))
record("start")
app.run()
