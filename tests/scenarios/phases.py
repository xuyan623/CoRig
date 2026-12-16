"""Calculate three phase-shifted voltages over 40 ms, sampled at 12.8 kHz."""
from math import sin, sqrt, tau
from time import perf_counter_ns

from corig import App, tr, ui
from corig.resources.waveform import Waveform
from corig.streams import SampleStream, Samples

app = App(tr("three_phase"))
source = SampleStream(3)
wave = Waveform(source)
frequency = ui.slider(tr("freq"), name="frequency", min=10, max=120, value=50, decimals=0, unit="Hz")
amplitude = ui.number(tr("peak"), name="peak_voltage", min=1, max=48, value=12, decimals=1, step=.5, unit="V")
sequence = ui.select(tr("phase_order"), ["ABC", "ACB"], name="phase_order")
reset = ui.button(tr("reset"), icon="rotate-ccw", name="reset", variant="outline")
rms = ui.value(tr("rms"), name="rms_voltage", unit="V")
period = ui.value(tr("period"), name="period", unit="ms")
index = 1


@frequency.on_change
@amplitude.on_change
@sequence.on_change
def generate(_):
    """Publish a complete, deterministic signal block on each parameter change."""
    global index
    direction = 1 if sequence.value == "ABC" else -1
    rows = tuple(tuple(amplitude.value * sin(tau*(frequency.value*i/12800 - direction*j/3))
                       for j in range(3)) for i in range(512))
    source.publish(Samples(index, perf_counter_ns(), rows))
    index += len(rows)
    rms.update(f"{amplitude.value/sqrt(2):.2f}")
    period.update(f"{1000/frequency.value:.2f}")


@reset.on_click
def defaults():
    frequency.set_value(50)
    amplitude.set_value(12)
    sequence.set_value("ABC")
