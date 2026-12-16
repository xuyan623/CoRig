"""Open a serial port only after the user selects it and requests a connection."""
from corig import App, tr
from corig.resources.serial import Serial
from corig.resources.terminal import Terminal

app = App(tr("serial_title"))
app.show(Terminal(a=Serial()))
app.run()
