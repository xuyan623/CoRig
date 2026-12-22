"""Deterministic in-memory signal sources for offline and live time."""
from math import isfinite, pi, sin
from time import monotonic_ns

from corig.services import Simulation

_RESERVED = frozenset({
    "advance", "attach", "channels", "elapsed_ms", "faults", "inject",
    "names", "recover", "state",
})


def _number(name, value):
    if isinstance(value, bool) or not isinstance(value, (int, float)) or not isfinite(value):
        raise ValueError(f"{name} must be a finite number")
    return float(value)


def _positive(name, value):
    number = _number(name, value)
    if number <= 0:
        raise ValueError(f"{name} must be positive")
    return number


def sine(amplitude=1.0, frequency=None, *, period=None, offset=0.0, phase=0.0):
    """Return a sine waveform over elapsed milliseconds.

    Values are offset + amplitude * sin(2*pi*(frequency*seconds + phase)).
    Pass frequency in hertz or period in seconds, not both. phase is in cycles.
    """
    amplitude = _number("amplitude", amplitude)
    offset = _number("offset", offset)
    phase = _number("phase", phase)
    if frequency is None:
        frequency = 1.0 if period is None else 1.0 / _positive("period", period)
    elif period is not None:
        raise ValueError("Specify frequency or period, not both")
    frequency = _positive("frequency", frequency)

    def sample(milliseconds):
        seconds = milliseconds / 1000.0
        return offset + amplitude * sin(2 * pi * (frequency * seconds + phase))

    return sample


def triangle(low, high, *, period=10.0, phase=0.0):
    """Return a triangle waveform over elapsed milliseconds, starting at low."""
    low = _number("low", low)
    high = _number("high", high)
    if low >= high:
        raise ValueError("Expected low < high")
    period = _positive("period", period)
    phase = _number("phase", phase)

    def sample(milliseconds):
        position = (milliseconds / 1000.0 / period + phase) % 1.0
        rise = position * 2 if position <= 0.5 else (1 - position) * 2
        return low + (high - low) * rise

    return sample


class Channels:
    """Current values for named waveforms on explicit offline or live monotonic time."""

    _corig_simulation = True

    def __init__(self, waveforms, *, app=None):
        if not waveforms:
            raise ValueError("Define at least one simulation channel")
        for name, waveform in waveforms.items():
            if not name.isascii() or not name.isidentifier() or name.startswith("_") or name in _RESERVED:
                raise ValueError("Invalid simulation channel name: " + name)
            if not callable(waveform):
                raise ValueError("Simulation channel must be callable: " + name)
        self.names = tuple(waveforms)
        self._waveforms = dict(waveforms)
        self._apps = []
        self._live_origin = None
        self._clock = Simulation(self._sample)
        if app is not None:
            self.attach(app)

    def _sample(self, milliseconds):
        return {name: _number("Channel " + name, waveform(milliseconds))
                for name, waveform in self._waveforms.items()}

    def _in_live_app(self):
        return any(getattr(app, "mode", None) == "live" for app in self._apps)

    def _live_elapsed_ms(self):
        now = monotonic_ns()
        if self._live_origin is None:
            self._live_origin = now
        return (now - self._live_origin) // 1_000_000

    def _state_at(self, milliseconds):
        faults = dict(self._clock.faults)
        return {**self._sample(milliseconds), **faults,
                "elapsed_ms": milliseconds, "faults": list(faults)}

    def attach(self, app):
        """Follow app.advance offline or monotonic time in a live app."""
        register = getattr(app, "_attach_simulation", None)
        if not callable(register):
            raise TypeError("Expected a corig App")
        register(self)
        if not any(existing is app for existing in self._apps):
            self._apps.append(app)
        return self

    def advance(self, ms):
        """Advance all channels to a new explicit offline time."""
        self._clock.advance(ms)

    def inject(self, **fields):
        """Override channel readings until recover()."""
        self._clock.inject(**fields)

    def recover(self, *names):
        """Remove injected overrides for the named channels or all channels."""
        self._clock.recover(*names)

    def state(self):
        """Return one consistent frame of readings, elapsed time and overrides."""
        if self._in_live_app():
            return self._state_at(self._live_elapsed_ms())
        return self._clock.state()

    def __getattr__(self, name):
        if name in self.__dict__.get("names", ()):
            return self.state()[name]
        raise AttributeError("Unknown simulation channel: " + name)

    def __getitem__(self, name):
        if name not in self.names:
            raise KeyError(name)
        return self.state()[name]

    def __dir__(self):
        return sorted(set(super().__dir__()) | set(self.names))


def channels(*, app=None, **signals):
    """Create deterministic offline channels that follow live monotonic time in a live app."""
    return Channels(signals, app=app)
