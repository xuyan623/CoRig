"""Bind the local sample and presentation to the shared recording player."""
from pathlib import Path
from corig.replay import RecordingReplay
from corig.resources.recorder import Recorder
from corig.resources.waveform import Waveform


class Replay(RecordingReplay):
    """Replay a recording or the sample bundled with this resource."""
    sample = Path(__file__).with_name("trace.csv")


class ReplayPanel:
    """Mount a replay source with the shared rolling waveform and CSV recorder."""

    page = Path(__file__).with_name("replay.html")
    refresh_seconds = 0.04

    def __init__(self, source: Replay):
        self.wave = Waveform(source.values)
        self.devices = dict(record=Recorder(source.values), wave=self.wave, replay=source)

    def fields(self, snapshot: dict) -> list[str]:
        r, w, rec = snapshot["replay"], snapshot["wave"], snapshot["record"]
        error = r["error"] or rec["error"] or next(
            (s["action_error"] for s in snapshot.values() if s["action_error"]), "")
        return [r["file"], str(r["channels"]), str(r["cursor"]), str(r["total"]),
                str(int(r["playing"])), str(w["last"]), self.wave.payload(),
                str(int(rec["recording"])), str(rec["written"]), rec["path"], error]
