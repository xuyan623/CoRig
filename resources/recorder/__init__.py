"""CSV recorder: enqueue complete samples without blocking the serial reader."""
import csv
from datetime import datetime
import os
from pathlib import Path
from queue import Full, Queue
from threading import Lock, Thread
from time import perf_counter_ns
from typing import TextIO

from corig import action
from corig.streams import Samples, SampleStream


class Recorder:
    def __init__(self, source: SampleStream):
        self._channels = source.channels
        self._lock = Lock()
        self._writer: Thread | None = None
        self._active = False
        self._path = self._error = ""
        self._written = self._pending = self._peak = self._dropped = self._max_ns = 0
        self._unsubscribe = source.subscribe(self._enqueue)

    @action
    def start(self, path: str = "") -> None:
        """Create a new CSV file. Existing files are never overwritten."""
        if self._active:
            raise ValueError("Stop the previous recording first")
        if self._writer:
            # Reap a failed writer before replacing its queue and statistics.
            self._writer.join()
            self._writer = None
        if path:
            target = Path(path).resolve()
        else:
            directory = Path(os.environ["LOCALAPPDATA"]) / "CoRig" / "recordings"
            directory.mkdir(parents=True, exist_ok=True)
            target = directory / datetime.now().strftime("samples-%Y%m%d-%H%M%S-%f.csv")
        if target.suffix.lower() != ".csv":
            raise ValueError("Recording requires a .csv path")
        file = target.open("x", newline="", encoding="utf-8")
        try:
            csv.writer(file).writerow(["frame", "received_ns",
                                       *(f"ch{i+1}" for i in range(self._channels))])
            file.flush()
            self._queue: Queue[Samples | None] = Queue(maxsize=512)
            worker = Thread(target=self._write, args=(file,), name="csv-writer")
            worker.start()
        except BaseException:
            file.close()
            raise
        with self._lock:
            self._writer = worker
            self._written = self._pending = self._peak = self._dropped = self._max_ns = 0
            self._path, self._error, self._active = str(target), "", True

    def _enqueue(self, batch: Samples) -> None:
        with self._lock:
            if not self._active:
                return
            try:
                self._queue.put_nowait(batch)
            except Full:
                self._dropped += len(batch.rows)
                return
            self._pending += len(batch.rows)
            self._peak = max(self._peak, self._pending)

    def _write(self, file: TextIO) -> None:
        try:
            with file:
                writer = csv.writer(file)
                while (batch := self._queue.get()) is not None:
                    writer.writerows((index, batch.received_ns, *row)
                                     for index, row in enumerate(batch.rows, batch.first))
                    file.flush()
                    with self._lock:
                        self._written += len(batch.rows)
                        self._pending -= len(batch.rows)
                        self._max_ns = max(self._max_ns, perf_counter_ns() - batch.received_ns)
        except Exception as exc:
            # Count all unconfirmed rows on an I/O failure, including the in-flight batch.
            with self._lock:
                self._active = False
                self._error = str(exc)
                self._dropped += self._pending
                self._pending = 0

    @action
    def stop(self) -> None:
        """Stop accepting samples, drain queued batches, then close the file."""
        with self._lock:
            self._active = False
            worker = self._writer
        if worker:
            while worker.is_alive():
                try:
                    self._queue.put(None, timeout=0.1)
                    break
                except Full:
                    continue
            worker.join()
            self._writer = None
            if self._error:
                raise OSError(self._error)

    def state(self) -> dict:
        with self._lock:
            return dict(recording=self._active, path=self._path, written=self._written,
                        pending=self._pending, peak_pending=self._peak, dropped=self._dropped,
                        max_flush_ms=round(self._max_ns/1e6, 3), error=self._error)

    def close(self) -> None:
        self._unsubscribe()
        self.stop()
