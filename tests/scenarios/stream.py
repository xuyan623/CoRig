"""Monitor 16 continuously changing, time-aligned channels at 10 kHz."""
from math import sin, tau
from threading import Event, Thread
from time import perf_counter, perf_counter_ns, sleep

from corig import App, ui
from corig.resources.waveform import Waveform
from corig.streams import Samples, SampleStream

source = SampleStream(16)
wave = Waveform(source, window=1024)
app = App("@tr:stream")
app.show(ui.column(ui.group("@tr:channels16", wave.view(height=370, line_width=1.5)),
                   ui.row(ui.command(wave, "pause", "@tr:hold"), ui.command(wave, "resume", "@tr:resume"))))
stop = Event()


def produce():
    """Generate a known periodic source in 5 ms batches independently of the UI."""
    cycle = [tuple(sin(tau*i*(20+2*c)/10000)*.36+c for c in range(16)) for i in range(10000)]
    start = perf_counter()
    index = 0
    while not stop.is_set():
        offset = index % len(cycle)
        rows = tuple(cycle[offset:offset+50])
        source.publish(Samples(index+1, perf_counter_ns(), rows))
        index += len(rows)
        sleep(max(0, start+index/10000-perf_counter()))


thread = Thread(target=produce)
thread.start()
try:
    app.run()
finally:
    stop.set()
    thread.join()
