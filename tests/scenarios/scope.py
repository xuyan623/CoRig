"""Monitor six aligned little-endian float32 values per sample."""
import os
from pathlib import Path

from corig import App
from corig.resources.float_decoder import FloatDecoder
from corig.resources.recorder import Recorder
from corig.resources.serial import Serial
from corig.resources.serial_monitor import SerialMonitor
from corig.resources.waveform import Waveform

app = App("@tr:scope")
port = Serial(baudrate=921600)
decoder = FloatDecoder(port.rx, count=6)
wave = Waveform(decoder.values)
recorder = Recorder(decoder.values)
settings = Path(os.environ["LOCALAPPDATA"]) / "CoRig" / "scope.toml"
monitor = SerialMonitor(port, decoder, wave, recorder, settings)
app.show(monitor)
app.action(monitor.save)
app.run()
