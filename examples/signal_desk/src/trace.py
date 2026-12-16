"""Switch one display between live data and a seekable six-channel recorder file."""
import csv
from pathlib import Path
from shutil import copyfileobj

from corig import action, tr
from corig.resources.csv_replay import Replay


class Tape:
    def __init__(self, sink, wave, available):
        self.sink = sink
        self.wave = wave
        self.available = available
        self.source = None
        self.unsubscribe = None

    @action
    def load(self, path: str):
        """Validate before replacing a working replay. An empty path selects the bundled trace."""
        if not self.available():
            raise ValueError(tr("busy",owner="app"))
        source = Replay(path)
        if source.values.channels != self.sink.channels:
            raise ValueError(tr("invalid", owner="app"))
        self.close()
        self.wave.clear()
        self.source = source
        self.unsubscribe = source.values.subscribe(self.sink.publish)

    @action
    def seek(self, cursor: int):
        """Pause and preview the selected row without adding it to live recordings."""
        if not self.source or not 0 <= cursor <= self.source.state()["total"]:
            raise ValueError(tr("range",owner="app"))
        self.source.pause()
        self.wave.clear()
        self.source.seek(cursor)

    @action
    def set_speed(self, speed: str):
        if not self.source:
            raise ValueError(tr("invalid",owner="app"))
        self.source.set_speed(speed)

    def state(self):
        return self.source.state() if self.source else dict(cursor=0, playing=False, total=0, file="")

    def close(self):
        if self.source:
            self.source.close()
            self.source = None
        if self.unsubscribe:
            self.unsubscribe()
            self.unsubscribe = None


def export_copy(source: str, output: str, first=1, last=0):
    """Copy original bytes or select a closed one-based row interval, keeping timestamps."""
    target = Path(output)
    if not source or not target.is_absolute() or target.suffix.lower()!=".csv":
        raise ValueError(tr("output", owner="app"))
    try:
        if first==1 and not last:
            with Path(source).open("rb") as src, target.open("xb") as dest:
                copyfileobj(src,dest)
            return
        with Path(source).open(encoding="utf-8-sig",newline="") as src:
            reader = csv.reader(src)
            header = next(reader)
            rows = list(reader)
        last = last or len(rows)
        if not 1 <= first <= last <= len(rows):
            raise ValueError(tr("range",owner="app"))
        with target.open("x",encoding="utf8",newline="") as dest:
            writer = csv.writer(dest)
            writer.writerow(header)
            writer.writerows(rows[first-1:last])
    except FileExistsError as exc:
        raise ValueError(tr("exists", owner="app")) from exc
