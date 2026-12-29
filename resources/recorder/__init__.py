"""CSV recorder: enqueue complete samples without blocking the serial reader."""
import csv
from datetime import datetime
import io
import os
from pathlib import Path
from queue import Full, Queue
from threading import Lock, Thread
from time import perf_counter_ns
from typing import TextIO

from corig import action
from corig.streams import Samples, SampleStream


def _header(channels):
    """Encode the exact header written for a recorder with the given channel count."""
    buffer=io.StringIO(newline="")
    csv.writer(buffer).writerow(["frame","received_ns",*(f"ch{i+1}" for i in range(channels))])
    return buffer.getvalue().encode("utf-8")


class Recorder:
    def __init__(self, source: SampleStream):
        self._channels = source.channels
        self._lock = Lock()
        self._writer: Thread | None = None
        self._active = False
        self._path = self._error = ""
        self._written = self._pending = self._peak = self._dropped = self._max_ns = 0
        self._unsubscribe = source.subscribe(self._enqueue)
        self._segments=[]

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
            import secrets
            import storage
            directory = storage.app_path("recordings", offline_id=os.getenv("CORIG_OFFLINE_ID"))
            stamp = datetime.now().strftime("samples-%Y%m%d-%H%M%S-%f")
            target = directory / f"{stamp}-{secrets.token_hex(4)}.csv"
        if target.suffix.lower() != ".csv":
            raise ValueError("Recording requires a .csv path")
        if os.name == "nt":
            from corig.replay import _open_recording
            fd = _open_recording(target, create=True)
            try:
                file = os.fdopen(fd, "w", encoding="utf-8", newline="")
            except BaseException:
                try:os.close(fd)
                except OSError:pass
                raise
        else:
            file = target.open("x", newline="", encoding="utf-8")
        created = None
        try:
            created = os.fstat(file.fileno())
            csv.writer(file).writerow(["frame", "received_ns",
                                       *(f"ch{i+1}" for i in range(self._channels))])
            file.flush()
            self._queue: Queue[Samples | None] = Queue(maxsize=512)
            worker = Thread(target=self._write, args=(file,), name="csv-writer")
            worker.start()
        except BaseException:
            try:file.close()
            except OSError:pass
            if created is not None:
                try:
                    current = os.stat(target)
                    if (current.st_dev, current.st_ino) == (created.st_dev, created.st_ino):
                        target.unlink(missing_ok=True)
                except OSError:pass
            raise
        with self._lock:
            self._writer = worker
            self._written = self._pending = self._peak = self._dropped = self._max_ns = 0
            self._path, self._error, self._active = str(target), "", True

    @action
    def rotate(self, path: str = "") -> None:
        """Drain this segment before opening a new file. A failed write stays in history."""
        if not self._path:
            raise ValueError("Start a recording first")
        try:
            self.stop()
        finally:
            self._segments.append({k:v for k,v in self.state().items() if k!="segments"})
        self.start(path)

    def segments(self):
        """Return independent snapshots of drained segments, including loss counters."""
        return [dict(item) for item in self._segments]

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
            return dict(segments=len(self._segments),recording=self._active, path=self._path, written=self._written,
                        pending=self._pending, peak_pending=self._peak, dropped=self._dropped,
                        max_flush_ms=round(self._max_ns/1e6, 3), error=self._error)

    def close(self) -> None:
        self._unsubscribe()
        self.stop()


class RecordGroup:
    """Independent sample clocks share a segment boundary, never a resampling step."""
    def __init__(self,**streams):
        if not streams or not all(k.isidentifier() for k in streams):
            raise ValueError("Expected named streams")
        self.channels={key:Recorder(source) for key,source in streams.items()}
        self.history=[]

    def start(self,folder):
        """Always use a fresh directory, including after a failed segment."""
        if any(r.state()["recording"] for r in self.channels.values()):
            raise ValueError("Stop before starting another segment")
        folder=Path(folder)
        folder.mkdir(parents=True,exist_ok=False)
        created=folder.stat()
        try:
            for key,r in self.channels.items():
                r.start(str(folder/(key+".csv")))
        except BaseException:
            previous=len(self.history)
            try:
                try:self.stop()
                except OSError:pass
            finally:
                if not self._cleanup_start(folder,created):
                    del self.history[previous:]
            raise

    def _cleanup_start(self,folder,created):
        """Remove only header-only CSV files created in this call's fresh folder."""
        try:
            current=folder.stat()
        except OSError:
            return True
        if (folder.is_symlink() or not folder.is_dir()
                or (current.st_dev,current.st_ino)!=(created.st_dev,created.st_ino)):
            return True
        for key,r in self.channels.items():
            path=folder/(key+".csv")
            try:
                if path.is_symlink() or not path.is_file():continue
                if path.read_bytes()==_header(r._channels):path.unlink()
            except OSError:
                continue
        try:
            if not any(folder.iterdir()):folder.rmdir()
        except OSError:
            return True
        return folder.exists()

    def stop(self):
        """Always drain siblings, even if one writer failed."""
        failures={}
        for key,r in self.channels.items():
            try:r.stop()
            except OSError as error:failures[key]=str(error)
        results={k:r.state() for k,r in self.channels.items()}
        if any(row["path"] for row in results.values()) and (not self.history or self.history[-1]!=results):
            self.history.append(results)
        if failures:raise OSError(str(failures))

    def rotate(self,folder):
        self.stop()
        self.start(folder)

    def state(self):
        channels={k:r.state() for k,r in self.channels.items()}
        return dict(channels=channels,segments=len(self.history),
                    **{k:sum(row[k] for row in channels.values()) for k in ("written","dropped","pending")})

    def close(self):
        try:self.stop()
        finally:
            for recorder in self.channels.values():recorder.close()
