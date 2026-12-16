"""Feed a plugin curve rendered in WebView2 from a software serial loop. No external device is opened."""
from corig import App, ui
from corig.instruments import Station
from corig.resources.serial_io import SerialPort
from corig.resources.console import Console
from corig.resources.protocol_decode import Decoder
from corig.resources.curves import Curves

app = App("@tr:mixed")
s = Station("@tr:loopback", port=SerialPort(port="loop://"), console=Console(newline="LF"),
            decoder=Decoder(), plot=Curves(window_seconds=.05, line_width=2))
s.connect("port.rx", "console.rx")
s.connect("console.through", "decoder.bytes")
s.connect("console.tx", "port.tx")
s.connect("decoder.samples", "plot.samples")

sample = ui.text("@tr:sample", name="sample", value="1,2,3")
send = ui.button(icon="send", tooltip="@tr:send", name="send", variant="filled")
count = ui.value("@tr:received", name="received", unit="B", value=0)


@send.on_click
def transmit():
    if not s.state("port")["state"]["connected"]:
        s.call("port.connect")
    s.call("console.send", text=sample.value)
    count.update(s.state("port")["state"]["rx_bytes"])


app.show(ui.row(ui.column(ui.group("@tr:loopback", sample, send), ui.group("@tr:traffic", count)),
                s.view("plot", label="@tr:decoded", width=640, height=430),
                widths=[270, "1fr"]))
app.run()
