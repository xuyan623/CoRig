"""Open a recorded trace without a serial device."""
from corig import App
from corig.resources.csv_replay import Replay, ReplayPanel

app = App("Trace replay")
source = Replay()
app.show(ReplayPanel(source))
source.step(512)
app.run()
