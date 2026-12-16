"""Six aligned little-endian float32 values per frame. No port opens at startup."""
from corig import App, action, choose_file, tr, ui
from corig.resources.serial import Serial
from corig.resources.float_decoder import FloatDecoder
from corig.resources.recorder import Recorder
from corig.resources.curves import Curves
from corig.streams import SampleStream
from src.trace import Tape, export_copy


class Input(Serial):
    """Keep a replay isolated from the live port, including CLI calls."""
    @action
    def open(self, port: str = "", baudrate: int | None = None):
        if tape.source:
            raise ValueError(tr("exit",owner="app"))
        super().open(port, baudrate)
        wave.clear()

    def state(self):
        return dict(super().state(), blocked=bool(tape.source))


app = App(tr("title", owner="app"))
port = Input(baudrate=921600)
decoder = FloatDecoder(port.rx, count=6)
record = Recorder(decoder.values)
display = SampleStream(6)
wave = Curves(display)
decoder.values.subscribe(display.publish)


def available():
    return not port.state()["connected"] and not record.state()["recording"]


tape = Tape(display, wave, available)
for name, device in (("wave",wave),("record",record),("tape",tape),("decoder",decoder),("port",port)):
    app.add(name, device)

start = ui.button(name="start", icon="circle", tooltip=tr("record"), color="danger",
                  enabled=lambda:port.state()["connected"] and not record.state()["recording"])
stop = ui.button(name="finish", icon="square", tooltip=tr("stop_record"),
                 enabled=lambda:record.state()["recording"])
load = ui.button(name="load", icon="folder-open", tooltip=tr("open",owner="app"), enabled=available)
play = ui.button(name="replay", icon="play", tooltip=tr("demo",owner="app"),
                 enabled=lambda:available() and not tape.state()["playing"])
pause = ui.button(name="pause_replay", icon="pause", tooltip=tr("end",owner="app"),
                  enabled=lambda:tape.state()["playing"])
leave = ui.button(name="leave", icon="x", tooltip=tr("exit",owner="app"),enabled=lambda:bool(tape.source))
export = ui.button(name="export", icon="download", tooltip=tr("copy",owner="app"),
                   enabled=lambda:not record.state()["recording"] and bool(tape.source or record.state()["path"]))
target = ui.text(tr("target",owner="app"), name="target")
first = ui.number(tr("first",owner="app"), name="first", min=1, max=10**9, value=1, decimals=0)
last = ui.number(tr("last",owner="app"), name="last", min=0, max=10**9, value=0, decimals=0)


@start.on_click
def begin():
    record.start()


@stop.on_click
def finish():
    record.stop()


@load.on_click
def select_trace():
    path = choose_file()
    if path:
        tape.load(path)
        tape.seek(min(512,tape.state()["total"]))
        tape.source.seek(0)


@play.on_click
def replay():
    if not tape.source:
        tape.load(record.state()["path"])
    if tape.state()["cursor"] in (0,tape.state()["total"]):
        wave.clear()
    tape.source.play()


@pause.on_click
def suspend():
    tape.source.pause()


@leave.on_click
def live():
    tape.close()
    wave.clear()


@export.on_click
def save():
    output = target.value or choose_file(save=True)
    if output:
        source = str(tape.source.path) if tape.source else record.state()["path"]
        export_copy(source, output, int(first.value), int(last.value))


app.show(ui.instrument(
    toolbar=[port.view(), ui.toolbar(start,stop), ui.toolbar(load,play,pause,leave),
             ui.toolbar(export,ui.menu(first,last,target,ui.readout(record,"path",tr("file",owner="app"))))],
    workspace=wave.view(),
    status=[ui.timeline(tape),ui.indicator(record,"recording",tr("recording")),
            ui.readout(record,"written",tr("written")),ui.readout(record,"dropped",tr("drops")),
            ui.readout(wave,"last",tr("sample")),ui.readout(tape,"cursor",tr("cursor",owner="app")),
            ui.readout(record,"error","")]))
app.run()
