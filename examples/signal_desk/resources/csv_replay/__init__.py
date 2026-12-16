"""Replay CoRig CSV batches into any SampleStream consumer."""
from bisect import bisect_right
import csv
from math import isfinite
from pathlib import Path
from threading import Event, Lock, Thread
from time import perf_counter_ns

from corig import action, tr, ui
from corig.resources.recorder import Recorder
from corig.resources.waveform import Waveform
from corig.streams import Samples, SampleStream


class Replay:
    """Read a short recorder CSV into memory. Subscribe to values before play or step."""

    def __init__(self, path: str = ""):
        """Use the bundled example by default or pass a recorder CSV filename."""
        self.path = Path(path).resolve() if path else Path(__file__).with_name("trace.csv")
        self._times: list[int] = []
        self._rows: list[tuple[float, ...]] = []
        with self.path.open(encoding="utf-8-sig", newline="") as file:
            reader = csv.reader(file)
            header = next(reader, [])
            channels = len(header) - 2
            if not 1 <= channels <= 6 or header != [
                    "frame", "received_ns", *[f"ch{i+1}" for i in range(channels)]]:
                raise ValueError("Expected frame,received_ns and one to six channels")
            for line, row in enumerate(reader, 2):
                if len(row) != len(header):
                    raise ValueError(f"Wrong column count at row {line}")
                timestamp = int(row[1])
                values = tuple(map(float, row[2:]))
                if (self._times and timestamp < self._times[-1]) or any(
                        not isfinite(v) or abs(v) > 3.40282347e38 for v in values):
                    raise ValueError(f"Invalid timestamp order or channel value at row {line}")
                self._times.append(timestamp)
                self._rows.append(values)
        if not self._rows:
            raise ValueError("Recording has no samples")
        self.values = SampleStream(channels)
        self.speed = 1.0
        self._cursor = 0
        self._lock = Lock()
        self._stop = Event()
        self._worker: Thread | None = None
        self._error = ""

    def _emit(self, end: int) -> None:
        # Keep the source position one-based but re-stamp batches for downstream latency metrics.
        with self._lock:
            self.values.publish(Samples(self._cursor + 1, perf_counter_ns(),
                                        tuple(self._rows[self._cursor:end])))
            self._cursor = end

    def _run(self) -> None:
        origin = perf_counter_ns()
        start = self._times[self._cursor]
        try:
            while self._cursor < len(self._rows):
                stamp = self._times[self._cursor]
                if self._stop.wait(max(0, origin + (stamp-start)/self.speed - perf_counter_ns()) / 1e9):
                    break
                self._emit(bisect_right(self._times, stamp, self._cursor))
        except Exception as exc:
            self._error = str(exc)

    @action
    def play(self) -> None:
        """Resume with recorded intervals. Start over at the end of the trace."""
        if self._worker and self._worker.is_alive():
            return
        if self._cursor == len(self._rows):
            self._cursor = 0
        self._error = ""
        self._stop.clear()
        self._worker = Thread(target=self._run)
        self._worker.start()

    @action
    def pause(self) -> None:
        """Wait for any active batch to finish and hold the cursor."""
        self._stop.set()
        if self._worker:
            self._worker.join()
            self._worker = None

    @action
    def step(self, count: int = 1) -> None:
        """Pause and advance by up to count rows without waiting."""
        if count < 1:
            raise ValueError("Step count must be positive")
        self.pause()
        if self._cursor < len(self._rows):
            self._emit(min(len(self._rows), self._cursor + count))

    @action
    def seek(self, cursor: int):
        """Pause at a row boundary and publish a bounded preview ending at the cursor."""
        if not 0 <= cursor <= len(self._rows):
            raise ValueError("Row outside the file")
        self.pause()
        self._cursor = max(0, cursor - 4096)
        if cursor:
            self._emit(cursor)

    @action
    def set_speed(self, speed: str):
        """Rebase the playback clock without skipping rows."""
        value = float(speed)
        if value not in (.25,.5,1,2,4,8):
            raise ValueError("Unsupported playback speed")
        resume = self.state()["playing"]
        self.pause()
        self.speed = value
        if resume and self._cursor < len(self._rows):
            self.play()

    def state(self) -> dict:
        """Report file position separately from total samples emitted across passes."""
        with self._lock:
            return dict(file=self.path.name, speed=self.speed, channels=self.values.channels, cursor=self._cursor,
                        total=len(self._rows), playing=bool(self._worker and self._worker.is_alive()),
                        error=self._error)

    def close(self) -> None:
        """Release the producer before disconnecting its subscribers."""
        self.pause()


class ReplayPanel(ui.Form):
    """Reuse the interactive plot, preserving step and record-clip actions."""

    def __init__(self, source: Replay):
        self.wave = Waveform(source.values)
        record = Recorder(source.values)
        one = ui.button("+1",name="one")
        skip = ui.button("+128",name="skip")
        one.on_click(source.step)
        skip.on_click(lambda:source.step(128))
        play = ui.button(name="play", icon="play", tooltip=tr("play"),
                         enabled=lambda:not source.state()["playing"])
        pause = ui.button(name="pause", icon="pause", tooltip=tr("pause"),
                          enabled=lambda:source.state()["playing"])
        play.on_click(source.play)
        pause.on_click(source.pause)
        start = ui.button(name="clip", icon="circle", tooltip=tr("record"),
                          enabled=lambda:not record.state()["recording"])
        stop = ui.button(name="stop", icon="square", tooltip=tr("stop_record"),
                         enabled=lambda:record.state()["recording"])
        start.on_click(record.start)
        stop.on_click(record.stop)
        bindings = dict(record=record,wave=self.wave,replay=source)
        super().__init__(ui.instrument(
            toolbar=[ui.toolbar(play,pause,one,skip),ui.toolbar(start,stop)],
            workspace=self.wave.view(),
            status=[ui.timeline(source),ui.readout(record,"written",tr("written")),
                    ui.readout(record,"path",tr("path")),ui.readout(record,"error",tr("error"))]),
            bindings=bindings)
        self.devices = {**bindings,**self.devices}
