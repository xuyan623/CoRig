"""Rolling float display. Freezing the plot never suspends its input."""
from array import array
import json
import struct
import time
from collections import deque
from itertools import chain, count, islice
from math import isfinite
import re
from threading import Lock
from weakref import WeakKeyDictionary

from corig import action
from corig.streams import Samples, SampleStream


_COLOR = re.compile(r"#[0-9a-fA-F]{6}\Z")
_STREAM_IDS = WeakKeyDictionary()
_STREAM_IDS_LOCK = Lock()
_STREAM_SEQ = count(1)


def _decoded(value):
    """Accept Python mappings/sequences or JSON strings from CLI and Web callers."""
    if isinstance(value, str):
        try:
            return json.loads(value)
        except (TypeError, ValueError) as exc:
            raise ValueError("Expected a JSON object or list") from exc
    return value


def _tail_rows(rows, window):
    """Copy only the displayed tail from the retained deque or a frozen tuple."""
    if isinstance(rows, tuple):
        return rows[-window:]
    size = min(window, len(rows))
    if size <= 0:
        return ()
    if size == len(rows):
        return tuple(rows)
    return tuple(reversed(tuple(islice(reversed(rows), size))))


def _stream_descriptor(source, channels):
    """Describe a live input by stable identity without exposing its private buffer."""
    with _STREAM_IDS_LOCK:
        try:
            identity = _STREAM_IDS.get(source)
            if identity is None:
                identity = f"stream-{next(_STREAM_SEQ)}"
                _STREAM_IDS[source] = identity
        except TypeError:
            identity = f"stream-object-{id(source)}"
    return {"kind": "stream", "id": identity, "channels": channels}


class Waveform:
    def __init__(self, source: SampleStream, window: int = 512, *, sample_rate_hz=0, names=(), unit=""):
        """Use sample indices until the device's actual per-channel rate is known."""
        if not isfinite(sample_rate_hz) or sample_rate_hz < 0:
            raise ValueError("Invalid sample rate")
        self.rate = sample_rate_hz
        self.unit = unit
        self._source = source
        self.names = list(names) or [f"CH {i+1}" for i in range(source.channels)]
        if len(self.names)!=source.channels or len(set(self.names))!=len(self.names):
            raise ValueError("Supply one unique name per channel")
        self.keys = tuple(self.names)
        self.channels = source.channels
        self._lock = Lock()
        self._colors = {}
        self._visible = None
        self._revisions = {"names": 0, "colors": 0, "visible": 0}
        self._projection = None
        self._meta_cache = None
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
        self._generation = 0
        self.zoom(window)
        self._unsubscribe = source.subscribe(self._subscriber(self._generation))

    def _subscriber(self, generation):
        """Ignore late callbacks captured by an older source subscription."""
        def receive(batch):
            self._push(batch, generation)
        return receive

    def _push(self, batch: Samples, generation=None) -> None:
        with self._lock:
            if self.stale or (generation is not None and generation != self._generation):
                return
            self._rows.extend(batch.rows)
            self._stamp = (time.time_ns() - (time.perf_counter_ns()-batch.received_ns))/1e6
            self._last = batch.first + len(batch.rows) - 1
            self._received += len(batch.rows)

    @property
    def source(self):
        """The currently bound live SampleStream."""
        return self._source

    def _channel_index(self, key) -> int:
        """Resolve a stable channel key or 0-based position before mutating anything."""
        if key in self.keys:
            return self.keys.index(key)
        if isinstance(key, int) and not isinstance(key, bool) and 0 <= key < self.channels:
            return key
        if isinstance(key, str) and key.isdecimal():
            index = int(key)
            if 0 <= index < self.channels:
                return index
        raise ValueError("Unknown channel: " + str(key))

    def _visible_keys(self) -> tuple:
        positions = range(self.channels) if self._visible is None else self._visible
        return tuple(self.keys[index] for index in positions)

    def _channels(self) -> tuple:
        """Canonical channel projection cached until configure() changes it."""
        cached = self._projection
        if cached is None:
            colors = tuple((key, color) for key, color in self._colors.items() if color is not None)
            cleared = tuple(key for key, color in self._colors.items() if color is None)
            cached = (tuple(self.keys), tuple(self.names), colors, cleared, self._visible_keys(),
                      tuple((key, self._revisions[key]) for key in ("names", "colors", "visible")))
            self._projection = cached
        return cached

    def _summary(self) -> dict:
        keys, names, colors, _cleared, visible, _revisions = self._channels()
        return {"keys": list(keys), "names": dict(zip(keys, names)), "colors": dict(colors),
                "visible": list(visible)}

    @action
    def configure(self, names=None, colors=None, visible=None) -> dict:
        """Atomically update channel labels, explicit colors and visible keys.

        names/colors accept a partial {stable_key_or_index: value} mapping or a full
        channel-order sequence; JSON strings are accepted for CLI/Web calls. None or
        an empty label/color restores the initial channel name or default palette.
        visible is the complete ordered list of visible keys/indices (may be empty).
        Returns a summary; invalid input changes nothing.
        """
        pending_names = pending_colors = pending_visible = None
        if names is not None:
            names = _decoded(names)
            if isinstance(names, dict):
                entries = list(names.items())
            elif isinstance(names, (list, tuple)) and len(names) == self.channels:
                entries = list(enumerate(names))
            else:
                raise ValueError("Supply channel names as a mapping or full list")
            pending_names = {}
            for raw_key, label in entries:
                index = self._channel_index(raw_key)
                if label is None or label == "":
                    label = self.keys[index]
                elif not isinstance(label, str) or not label.strip():
                    raise ValueError("Expected nonempty channel labels")
                pending_names[index] = label
        if colors is not None:
            colors = _decoded(colors)
            if isinstance(colors, dict):
                entries = list(colors.items())
            elif isinstance(colors, (list, tuple)) and len(colors) == self.channels:
                entries = list(enumerate(colors))
            else:
                raise ValueError("Supply channel colors as a mapping or full list")
            pending_colors = {}
            for raw_key, color in entries:
                index = self._channel_index(raw_key)
                if color is None or color == "":
                    pending_colors[index] = None
                elif not isinstance(color, str) or not _COLOR.fullmatch(color):
                    raise ValueError("Use #RRGGBB channel colors")
                else:
                    pending_colors[index] = color
        if visible is not None:
            visible = _decoded(visible)
            if not isinstance(visible, (list, tuple)):
                raise ValueError("Supply visible as a complete channel list")
            chosen = []
            for raw_key in visible:
                index = self._channel_index(raw_key)
                if index not in chosen:
                    chosen.append(index)
            pending_visible = tuple(chosen)
        with self._lock:
            if pending_names is not None:
                for index, label in pending_names.items():
                    self.names[index] = label
                self._revisions["names"] += 1
            if pending_colors is not None:
                for index, color in pending_colors.items():
                    self._colors[self.keys[index]] = color
                self._revisions["colors"] += 1
            if pending_visible is not None:
                self._visible = pending_visible
                self._revisions["visible"] += 1
            if pending_names is not None or pending_colors is not None or pending_visible is not None:
                self._projection = None
                self._meta_cache = None
            return self._summary()

    def channel_meta(self) -> str:
        """Return compact JSON channel metadata for the Web renderer's state packet."""
        with self._lock:
            cached = self._meta_cache
            if cached is None:
                keys, names, colors, cleared, visible, revisions = self._channels()
                data = {"keys": list(keys), "names": list(names), "colors": dict(colors),
                        "cleared": list(cleared), "visible": list(visible),
                        "revisions": dict(revisions)}
                cached = self._meta_cache = json.dumps(data, ensure_ascii=False, separators=(",", ":"))
            return cached

    @action
    def bind(self, source):
        """Bind this existing display to another live stream of the same width.
        Channel configuration is preserved; the old display history is cleared
        and the new source starts following immediately. Invalid sources leave
        the current binding and visible history untouched. Subscription happens
        outside the display lock so a source may publish synchronously; those
        batches are buffered and replayed in order after the binding commits."""
        channels = getattr(source, "channels", None)
        if (source is None or isinstance(channels, bool) or not isinstance(channels, int)
                or channels != self.channels
                or not callable(getattr(source, "subscribe", None))):
            raise ValueError("Expected a SampleStream with the same channel count")
        with self._lock:
            if source is self._source:
                return {"source": _stream_descriptor(source, self.channels), "window": self.window,
                        "paused": self._frozen is not None, "visible": list(self._visible_keys())}
        pending = []
        gate = Lock()
        active = False
        generation = None

        def receive(batch):
            with gate:
                if not active:
                    pending.append(batch)
                    return
                current = generation
            self._push(batch, current)

        # Never call user/source code while holding the display lock.
        unsubscribe = source.subscribe(receive)
        with self._lock:
            if source is self._source:
                duplicate = True
            else:
                duplicate = False
                previous = self._unsubscribe
                self._generation += 1
                generation = self._generation
                self._unsubscribe = unsubscribe
                self._source = source
                self._rows.clear()
                self._frozen = None
                # received stays cumulative like clear()/begin_session(); the new batch
                # then changes display_frame()'s key even when sample numbering repeats.
                self._last = 0
                self._stamp = 0.0
                self._display = ()
                self.session = ""
                self.stale = False
        if duplicate:
            try:
                unsubscribe()
            except Exception:
                pass
            with self._lock:
                return {"source": _stream_descriptor(source, self.channels), "window": self.window,
                        "paused": self._frozen is not None, "visible": list(self._visible_keys())}
        if previous is not None:
            try:
                previous()
            except Exception:
                pass
        with gate:
            active = True
            buffered = pending[:]
            pending.clear()
            for batch in buffered:
                self._push(batch, generation)
        return {"source": _stream_descriptor(source, self.channels), "window": self.window,
                "paused": False, "visible": list(self._visible_keys())}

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
        # Pin only the displayed window; never copy the whole retained ring per snapshot.
        with self._lock:
            frozen = self._frozen
            window = self.window
            if frozen is None:
                last = self._last
                latest_row = self._rows[-1] if self._rows else ()
                selected = _tail_rows(self._rows, window)
            else:
                frozen_rows, last, _ = frozen
                latest_row = frozen_rows[-1] if frozen_rows else ()
                selected = frozen_rows[-window:]
            received = self._received
            keys, names, colors, _cleared, visible, revisions = self._channels()
            source = _stream_descriptor(self._source, self.channels)
            group = getattr(self, "selection", None)
            selection = None if group is None or not hasattr(group, "selected") else {
                "items": list(getattr(group, "items", ())), "selected": list(group.selected)}
        self._display = selected
        displayed = len(self._display)
        latest = [v if isfinite(v) else None for v in latest_row]
        return dict(session=self.session,stale=self.stale,window=window, paused=frozen is not None, received=received,
                    displayed=displayed, last=last, latest=latest, exported=self.exported,
                    export_request=self.export_request, keys=list(keys), names=list(names), colors=dict(colors),
                    visible=list(visible), channel_revisions=dict(revisions), source=source, selection=selection)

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
            if held is not None:
                rows, last, stamp = held
                selected = rows[-window:]
            else:
                last, stamp = self._last, self._stamp
                selected = _tail_rows(self._rows, window)
        data = array("f", chain.from_iterable(selected))
        return key, self.channels, struct.pack("<d", last) + data.tobytes(), stamp

    def close(self) -> None:
        with self._lock:
            self._generation += 1
        self._unsubscribe()