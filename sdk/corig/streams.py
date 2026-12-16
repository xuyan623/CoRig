"""In-process batch fan-out. Subscribers must not wait for disk or UI work."""
from collections.abc import Callable
from dataclasses import dataclass
from typing import Generic, TypeVar

T = TypeVar("T")


class Stream(Generic[T]):
    """Bind subscribers during composition, before starting the producer."""

    def __init__(self):
        self._subscribers: list[Callable[[T], None]] = []

    def subscribe(self, sink: Callable[[T], None]) -> Callable[[], None]:
        self._subscribers.append(sink)
        return lambda: self._subscribers.remove(sink)

    def publish(self, batch: T) -> None:
        for sink in tuple(self._subscribers):
            sink(batch)


@dataclass(frozen=True, slots=True)
class Samples:
    """One immutable batch. first is one-based and received_ns uses the host monotonic clock."""
    first: int
    received_ns: int
    rows: tuple[tuple[float, ...], ...]


class SampleStream(Stream[Samples]):
    def __init__(self, channels: int):
        super().__init__()
        self.channels = channels
