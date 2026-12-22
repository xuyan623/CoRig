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
        def deliver(batch: T) -> None:
            sink(batch)

        self._subscribers.append(deliver)
        active = True

        def unsubscribe() -> None:
            nonlocal active
            if not active:
                return
            active = False
            for index, subscriber in enumerate(self._subscribers):
                if subscriber is deliver:
                    del self._subscribers[index]
                    break

        return unsubscribe

    def publish(self, batch: T) -> None:
        for sink in tuple(self._subscribers):
            sink(batch)

    def state(self) -> dict:
        """Read-only subscriber count for the public observation contract."""
        return {"subscribers": len(self._subscribers)}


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

    def state(self) -> dict:
        """Read-only channel count and subscriber count."""
        return {"channels": self.channels, "subscribers": len(self._subscribers)}
