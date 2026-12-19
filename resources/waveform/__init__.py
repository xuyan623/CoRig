"""Rolling float display. Freezing the plot never suspends its input."""
from array import array
import struct
import time
from collections import deque
from itertools import chain
from math import isfinite
from threading import Lock

from corig import action
from corig.streams import Samples, SampleStream


class Waveform:
    def __init__(self, source: SampleStream, window: int = 512, *, sample_rate_hz=0, names=(), unit=""):
        """Use sample indices until the device's actual per-channel rate is known."""
        if not isfinite(sample_rate_hz) or sample_rate_hz < 0:
            raise ValueError("Invalid sample rate")
        self.rate = sample_rate_hz
        self.unit = unit
        self.names = list(names) or [f"CH {i+1}" for i in range(source.channels)]
        if len(self.names)!=source.channels or len(set(self.names))!=len(self.names):
            raise ValueError("Supply one unique name per channel")
        self.channels = source.channels
        self._lock = Lock()
        self.segments=deque(maxlen=4)
        self.session = ""
        self.stale = False
        self._rows = deque(maxlen=4096)
        self._last = self._received = 0
        self._frozen = None
        self._stamp = 0.0
        self.has_plot = False
        self.export_path = self.export_request = self.exported = ""
        self._display = ()
        self.zoom(window)
        self._unsubscribe = source.subscribe(self._push)

    def _push(self, batch: Samples) -> None:
        with self._lock:
            if self.stale:
                return
            self._rows.extend(batch.rows)
            self._stamp = (time.time_ns() - (time.perf_counter_ns()-batch.received_ns))/1e6
            self._last = batch.first + len(batch.rows) - 1
            self._received += len(batch.rows)

    @action
    def zoom(self, window: int) -> None:
        """Select the horizontal span in samples, from 32 through 4096."""
        if not 32 <= window <= 4096:
            raise ValueError("Window must be between 32 and 4096 samples")
        self.window = window

    @action
    def pause(self) -> None:
        """Hold a snapshot. Incoming samples continue through the live buffer."""
        with self._lock:
            if self._frozen is None:
                self._frozen = (tuple(self._rows), self._last, self._stamp)

    @action
    def resume(self) -> None:
        """Return to the latest live samples."""
        self._frozen = None

    @action
    def clear(self):
        """Discard only display history. Recording continues independently."""
        with self._lock:
            self._rows.clear()
            self._frozen = None
            self._last = self._stamp = 0

    @action
    def begin_session(self, name: str, history: str = "clear"):
        """Start a new display epoch after the producer has switched sources."""
        with self._lock:
            if history not in ("append","segment","clear"):raise ValueError("Invalid history")
            if history=="append" and self.session!=name:raise ValueError("Different session")
            if history=="segment" and self._rows:self.segments.append((self.session,tuple(self._rows)))
            if history=="append":
                if self._rows:self._rows.append((float("nan"),)*self.channels)
            else:
                self._rows.clear()
                self._last = self._stamp = 0
            self._frozen = None
            self.session, self.stale = name, False

    @action
    def end_session(self, history: str = "clear"):
        """Ignore late display samples. Recording subscriptions are independent."""
        if history not in ("clear","hold"):
            raise ValueError("Choose clear or hold")
        with self._lock:
            self.stale = True
            if history=="clear":
                self._rows.clear()
                self._last = self._stamp = 0
                self._frozen = None

    def view(self, variant="plot", *, name="wave", show_grid=None, show_legend=None,
             line_width=2, colors=(), **style):
        """Share sample history while choosing each plot's presentation independently."""
        from corig.ui import View, _style
        if variant not in ("plot","compact","statistics") or line_width <= 0:
            raise ValueError("Unknown waveform view or invalid line width")
        return View(self, "waveform", name=name, view=variant, names=self.names, rate=self.rate,
                    unit=self.unit, colors=colors, line_width=line_width,
                    show_grid=variant=="plot" if show_grid is None else show_grid,
                    show_legend=variant=="plot" if show_legend is None else show_legend, **_style(style))

    def state(self) -> dict:
        # Pin the exact rows represented by this snapshot until the view consumes it.
        with self._lock:
            rows, last, _ = self._frozen or (tuple(self._rows), self._last, self._stamp)
            received = self._received
        self._display = rows[-self.window:]
        displayed = len(self._display)
        latest = [v if isfinite(v) else None for v in rows[-1]] if rows else []
        return dict(session=self.session,stale=self.stale,window=self.window, paused=self._frozen is not None, received=received,
                    displayed=displayed, last=last, latest=latest, exported=self.exported,
                    export_request=self.export_request)

    @action
    def export(self, path: str):
        """Request an export from the first full Web plot. Poll exported for completion."""
        from pathlib import Path
        from uuid import uuid4
        if not self.has_plot:
            raise ValueError("Export requires a full plot")
        dest = Path(path)
        if not dest.is_absolute() or dest.suffix.lower() not in (".csv",".svg",".png"):
            raise ValueError("Supply an absolute CSV, SVG or PNG path")
        if dest.exists():
            raise FileExistsError(path)
        self.exported = ""
        self.export_path = path
        self.export_request = uuid4().hex

    def payload(self) -> str:
        """Export the snapshot pinned by state() for independent consumers like CSV replay."""
        from base64 import urlsafe_b64encode
        return urlsafe_b64encode(array("f", chain.from_iterable(self._display))).decode("ascii")

    def display_frame(self, previous):
        """Copy a bounded sample window only when the displayed revision changes."""
        with self._lock:
            held = self._frozen
            window = self.window
            key = (held[1] if held else self._last, window, self._received if not held else -1)
            if key == previous:
                return None
            rows, last, stamp = held or (tuple(self._rows), self._last, self._stamp)
        data = array("f", chain.from_iterable(rows[-window:]))
        return key, self.channels, struct.pack("<d", last) + data.tobytes(), stamp

    def close(self) -> None:
        self._unsubscribe()
