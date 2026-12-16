"""Compose the serial connection, oscilloscope and recording controls in one view."""
from pathlib import Path
import tomllib
from uuid import uuid4

from corig import ui, tr


class SerialMonitor(ui.Form):
    refresh_seconds = .12

    def __init__(self, port, decoder, wave, recorder, settings: Path):
        if not 1 <= wave.channels <= 6:
            raise ValueError("This dashboard supports one through six channels")
        self.settings = settings
        self._saved = None
        self._save_error = ""
        # App unwinds in reverse order. Join the producer before detaching either consumer.
        bindings = dict(record=recorder, wave=wave, decoder=decoder, port=port)
        if settings.is_file():
            with settings.open("rb") as source:
                config = tomllib.load(source)
            wave.zoom(config["window"])
            port.port = config["port"]
            port.baudrate = config["baudrate"]

        save = ui.button(name="save_settings", icon="save", tooltip=tr("save"))
        save.on_click(self.save)
        start = ui.button(name="record_start", icon="circle", color="danger", tooltip=tr("record"),
                          enabled=lambda:not recorder.state()["recording"])
        start.on_click(recorder.start)
        stop = ui.button(name="record_stop", icon="square", tooltip=tr("stop_record"),
                         enabled=lambda:recorder.state()["recording"])
        stop.on_click(recorder.stop)
        self.notice = ui.value("", name="notice")
        status = [ui.readout(device,field,tr(key)) for device,field,key in (
            (decoder,"frames","samples"),(decoder,"partial_bytes","partial"),
            (decoder,"discarded_bytes","discarded"),(recorder,"written","written"),
            (recorder,"pending","pending"),(recorder,"dropped","drops"))]
        desk = ui.instrument(toolbar=[port.view(),ui.toolbar(start,stop,save),self.notice],
                             workspace=wave.view(),
                             status=[*status,ui.readout(recorder,"path",tr("path")),
                                     ui.readout(recorder,"error",tr("error"))])
        super().__init__(desk,bindings=bindings)
        self.devices = {**bindings, **self.devices}

    def save(self) -> None:
        """Save the last opened COM port, baud rate and display span. Never auto-connect."""
        port = self.devices["port"]
        window = self.devices["wave"].window
        if not port.port:
            raise ValueError("Choose and connect a port before saving")
        temp = self.settings.with_suffix(f".{uuid4().hex}.tmp")
        try:
            self.settings.parent.mkdir(parents=True, exist_ok=True)
            temp.write_text(f'port = "{port.port}"\nbaudrate = {port.baudrate}\nwindow = {window}\n',
                            encoding="utf8")
            temp.replace(self.settings)
            self._saved = (port.port, port.baudrate, window)
            self._save_error = ""
        except OSError as exc:
            self._save_error = str(exc)
            raise
        finally:
            temp.unlink(missing_ok=True)

    def fields(self, snapshot: dict, window_name="dashboard") -> list[str]:
        """Only show the saved notice while all current settings still match."""
        port, wave = snapshot["port"], snapshot["wave"]
        current = (port["port"], port["baudrate"], wave["window"])
        value = self._save_error or (tr("saved") if self._saved == current else "")
        self.notice.value = value
        snapshot["notice"]["value"] = value
        return super().fields(snapshot,window_name)
