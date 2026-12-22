"""Bind the local sample and presentation to the shared recording player."""
from pathlib import Path
from corig.replay import RecordingReplay
from corig.resources.recorder import Recorder
from corig.resources.waveform import Waveform
from corig import tr, ui


class Replay(RecordingReplay):
    """Replay a recording or the sample bundled with this resource."""
    sample = Path(__file__).with_name("trace.csv")


class ReplayPanel(ui.Form):
    """Reuse the interactive plot, preserving step and record-clip actions."""

    def __init__(self, source: Replay):
        self.wave = Waveform(source.values)
        record = Recorder(source.values)
        one = ui.button("+1",name="one")
        skip = ui.button("+128",name="skip")
        one.on_click(source.step)
        skip.on_click(lambda:source.step(128))
        play = ui.button(name="play", icon="play", tooltip=tr("play"),
                         enabled=lambda:not source.state()["playing"])
        pause = ui.button(name="pause", icon="pause", tooltip=tr("pause"),
                          enabled=lambda:source.state()["playing"])
        play.on_click(source.play)
        pause.on_click(source.pause)
        start = ui.button(name="clip", icon="circle", tooltip=tr("record"),
                          enabled=lambda:not record.state()["recording"])
        stop = ui.button(name="stop", icon="square", tooltip=tr("stop_record"),
                         enabled=lambda:record.state()["recording"])
        start.on_click(record.start)
        stop.on_click(record.stop)
        bindings = dict(record=record,wave=self.wave,replay=source)
        super().__init__(ui.instrument(
            toolbar=[ui.toolbar(play,pause,one,skip),ui.toolbar(start,stop)],
            workspace=self.wave.view(),
            status=[ui.timeline(source),ui.readout(record,"written",tr("written")),
                    ui.readout(record,"path",tr("path")),ui.readout(record,"error",tr("error"))]),
            bindings=bindings)
        self.devices = {**bindings,**self.devices}
