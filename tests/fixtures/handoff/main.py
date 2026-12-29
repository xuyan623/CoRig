"""A continuous 16-channel source and editable input for view handoff tests."""
import json
import math
import os
from pathlib import Path
import threading
import time
from corig import App, ui
from corig.streams import SampleStream, Samples
from corig.resources.waveform import Waveform

app = App("Web handoff")
stream = SampleStream(16)
wave = Waveform(stream, window=1024, sample_rate_hz=10000)
extra = []
if os.getenv("HANDOFF_HOLD_LOG"):
    def mark(event):
        with Path(os.environ["HANDOFF_HOLD_LOG"]).open("a", encoding="ascii") as log:
            print(event, time.monotonic_ns(), file=log)

    extra.append(ui.hold_button("Hold", name="hold", timeout_ms=10000,
                                on_press=lambda: mark("press"), on_release=lambda: mark("release")))
app.show(ui.column(ui.text("Channel", name="ch1_name", value="initial"), *extra, wave.view()))
done = threading.Event()
record = os.getenv("HANDOFF_RECORD")
if record:
    from corig.resources.recorder import Recorder
    recorder = Recorder(stream)
    recorder.start(str(Path(record) / "record.csv"))


def publish():
    rows = tuple(tuple(math.sin(i * .025 + channel) + channel for channel in range(16)) for i in range(2000))
    start = time.perf_counter()
    first = 0
    while not done.is_set():
        offset = first % len(rows)
        stream.publish(Samples(first + 1, time.perf_counter_ns(), rows[offset:offset + 50]))
        first += 50
        time.sleep(max(0, start + first / 10000 - time.perf_counter()))
    if record:
        recorder.close()
        state = dict(recorder.state(), produced=first)
        (Path(record) / "producer.json").write_text(json.dumps(state), "utf8")


thread = threading.Thread(target=publish, daemon=True)
thread.start()
try:
    app.run()
finally:
    done.set()
    thread.join(1)
