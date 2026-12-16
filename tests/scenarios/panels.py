"""A shared Web dashboard for a native attitude model and a loopback console."""
from corig import App, ui
from corig.instruments import Station
from corig.resources.attitude import Attitude
from corig.resources.console import Console
from corig.resources.serial_io import SerialPort

app = App("@tr:panels")
devices = Station("Instruments", port=SerialPort(port="loop://"), console=Console(newline="LF"),
                  attitude=Attitude())
devices.connect("port.rx", "console.rx")
devices.connect("console.tx", "port.tx")
app.show(ui.row(
    devices.view("attitude", label="@tr:attitude", width="100%", height=516),
    ui.column(devices.view("port", label="@tr:serial", width="100%", height=186),
              devices.view("console", label="@tr:console", width="100%", height=316)),
    widths=["1.15fr", "1fr"]))
app.run()
