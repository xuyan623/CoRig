"""Combine serial, console, decoder and curves. The default port is a software loop."""
from corig.instruments import Station, layout
from corig.resources.serial_io import SerialPort
from corig.resources.console import Console
from corig.resources.protocol_decode import Decoder
from corig.resources.curves import Curves

# A short time window makes even a handful of manual samples visible.
s = Station("Signals", port=SerialPort(port="loop://"), console=Console(newline="LF"),
            decoder=Decoder(), plot=Curves(window_seconds=.05, line_width=2))
s.connect("port.rx", "console.rx")
s.connect("console.through", "decoder.bytes")
s.connect("console.tx", "port.tx")
s.connect("decoder.samples", "plot.samples")
s.show(layout("row", layout("column", "port", "console"), "plot"))
s.run()
