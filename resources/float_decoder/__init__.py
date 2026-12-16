"""Decode aligned little-endian float32 vectors from arbitrarily split reads."""
from struct import Struct
from threading import Lock
from time import perf_counter_ns

from corig.streams import SampleStream, Samples, Stream


class FloatDecoder:
    def __init__(self, source: Stream[bytes | None], count: int):
        if not 1 <= count <= 64:
            raise ValueError("Expected 1 to 64 channels")
        self.values = SampleStream(count)
        self._frame = Struct(f"<{count}f")
        self._lock = Lock()
        self._tail = b""
        self._frames = self._discarded = 0
        self._unsubscribe = source.subscribe(self._read)

    def _read(self, data: bytes | None) -> None:
        received = perf_counter_ns()
        with self._lock:
            # A disconnect is a hard framing boundary, never complete a row across it.
            if data is None:
                self._discarded += len(self._tail)
                self._tail = b""
                return
            block = self._tail + data
            end = len(block) - len(block) % self._frame.size
            self._tail = block[end:]
            if not end:
                return
            rows = tuple(self._frame.iter_unpack(memoryview(block)[:end]))
            batch = Samples(self._frames + 1, received, rows)
            self._frames += len(rows)
        self.values.publish(batch)

    def state(self) -> dict:
        with self._lock:
            return dict(channels=self.values.channels, frames=self._frames,
                        partial_bytes=len(self._tail), discarded_bytes=self._discarded)

    def close(self) -> None:
        self._unsubscribe()
