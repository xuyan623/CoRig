"""Two independent connections in one application."""
from corig import App, tr
from corig.resources.serial import Serial
from corig.resources.terminal import Terminal

app = App(tr("dual_serial"))
app.show(Terminal(a=Serial(), b=Serial()))
app.run()
