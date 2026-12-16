"""One port and one waveform with several independent presentations."""
from corig import App, ui
from corig.resources.serial import Serial
from corig.resources.float_decoder import FloatDecoder
from corig.resources.waveform import Waveform

app = App("Serial diagnostics")
port = Serial()
decoder = FloatDecoder(port.rx, count=3)
wave = Waveform(decoder.values)
app.add("decoder", decoder)
app.show(ui.column(
    ui.row(port.view("connection"), port.view("statistics"), widths=["2fr","1fr"]),
    ui.tabs({"Samples": ui.group("Three channels", wave.view(height=220)),
             "Raw": ui.scroll(port.view("full"), height=300)}),
    ui.grid(ui.readout(wave, "received", "Frames"), wave.view("statistics"), columns=2),
), ui.window("details", ui.group("Port", port.view("compact")), wave.view("compact"),
             title="Live detail"))
app.run()
