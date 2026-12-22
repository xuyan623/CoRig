"""Exercise real package loading, auto-layout, CLI and hidden native views."""
import importlib
import json
import os
from pathlib import Path
import subprocess
import sys
from evidence import workspace
import time

from PIL import Image, ImageChops

root = Path(__file__).resolve().parents[1]
exe = Path(sys.argv[1]).resolve()
import tomllib
from hashlib import sha256
out = workspace()
os.environ["LOCALAPPDATA"] = str(out / "profile")
sys.path[:0] = [str(root/"sdk"), str(root)]
from corig.instruments import Station
modules = {
    "io.serial": ("serial_io", "SerialPort"),
    "io.network": ("network", "Network"),
    "io.ssh": ("ssh", "SSH"),
    "protocol.decode": ("protocol_decode", "Decoder"),
    "protocol.encode": ("protocol_encode", "Encoder"),
    "protocol.text": ("protocol_text", "TextDecoder"),
    "debug.console": ("console", "Console"),
    "terminal.ansi": ("ansi_terminal", "Terminal"),
    "data.record": ("recording", "Recording"),
    "data.recorder": ("byte_recorder", "ByteRecorder"),
    "data.playback": ("playback", "Playback"),
    "plot.curves": ("curves", "Curves"),
    "plot.attitude": ("attitude", "Attitude"),
    "plot.xy": ("xy", "XY"),
    "plot.sixdof": ("sixdof", "SixDof"),
    "control.button": ("button", "Button"),
    "control.checkbox": ("checkbox", "Checkbox"),
    "control.number": ("number", "Number"),
    "control.select": ("select_box", "Select"),
    "control.slider": ("slider", "Slider"),
    "control.text": ("text_input", "TextInput"),
    "display.value": ("value_display", "Value"),
    "XYDisplay": ("xy_display", "XYDisplay"),
    "SixDof": ("spatial_display", "SpatialDisplay"),
    "DMcan": ("dmcan", "DMcan"),
    "SteamVR": ("steamvr", "Tracker Haptics"),
    "ControllerParser": ("controller_parser", "ControllerParser"),
}

events = []
active = None


def cli(*args, error=""):
    """Use an isolated profile and only target this test's own instance."""
    cmd = [exe, *args]
    if active:
        cmd.extend(["--app", active])
    start = time.monotonic()
    result = subprocess.run(cmd, capture_output=True, timeout=45)
    events.append(dict(args=list(map(str, args)), duration=round(time.monotonic()-start, 3),
                       size=len(result.stdout), code=result.returncode))
    if error:
        assert result.returncode and error in result.stderr.decode(), result
        return
    assert result.returncode == 0, result.stderr
    return json.loads(result.stdout)


def snap(name, view="dashboard"):
    path = out / (name+".png")
    info = cli("capture", "--view", view, "--output", path)
    assert info["shows"] == info["activations"] == 0 and not info["visible"]
    with Image.open(path) as image:
        assert image.size == (info["width"], info["height"])
        rgb = image.convert("RGB")
        assert rgb.getcolors(100) is None
        assert sum(rgb.getpixel((2, 2))) < 240
        return rgb


def check_packages():
    loaded = []
    for key, (name, classes) in modules.items():
        folder = root / "resources" / name
        if not folder.is_dir():
            folder = root / "extensions" / name
            cli("install", folder)
        manifest = tomllib.loads((folder/"resource.toml").read_text("utf8"))
        assert sha256((folder/"instrument.crpl").read_bytes()).hexdigest() == manifest["instrument_sha256"]
        schema = cli("inspect", name)
        assert set(schema["classes"]) == set(classes.split())
        assert len(schema["instruments"]) == len(classes.split())
        if name == "steamvr":
            continue  # Starting VR services requires a headset session.
        cls = getattr(importlib.import_module("corig.resources."+name), classes)
        unit = cls()
        station = Station("Load test", unit=unit)
        if unit.schema.get("views"):
            station.show("unit")
        with station:
            assert station.state("unit")["plugin"] == unit.kind
        loaded.append(name)
    assert len(loaded) == 26
    return loaded


def check_apps():
    global active
    counts = cli("categories")
    assert counts["controls"] == 7 and sum(counts.values()) == 33
    assert {i["ui"] for i in cli("search", "--category", "controls")} == {
        "ui."+x for x in ("button", "switch", "number", "select", "slider", "text", "value")}
    for app in ("library", "controls", "instruments"):
        entry = root/"examples/controls" if app=="controls" else root/"resources/curves/examples/loopback.py"
        args = ["library"] if app == "library" else ["run",entry]
        info = cli(*args, "--hidden")
        active = info["app"]
        try:
            first = snap(app)
            if app == "library":
                continue
            if app == "controls":
                cli("batch", "enable.set_value value=true", "speed.set_value value=1800",
                    "direction.set_value value=Reverse", "ramp_time.set_value value=1.2",
                    "run_label.set_value value='A | B, 20%'")
                assert cli("status", "signed_speed.value")["signed_speed.value"] == "-1800"
                assert cli("status", "run_label.value")["run_label.value"] == "A | B, 20%"
                cli("call", "speed.set_value", "value=3001", error="Expected")
                assert cli("status", "speed.value")["speed.value"] == 1800
                cli("call", "speed.set_value", "value=1800")
                changed = snap("controls-live")
                assert cli("call", "reset.click") == {"ok": True}
                assert cli("status", "signed_speed.value")["signed_speed.value"] == "0"
            else:
                cli("batch", "port.connect", "console.send text=1,2,3", "console.send text=4,5,6")
                assert cli("status", "port.rx_bytes")["port.rx_bytes"] == 12
                part = cli("read", "console", "--limit", "2")
                assert part["next"] == 2 and part["text"] == "1,"
                page = cli("read", "plot", "--since", "1", "--limit", "1")
                assert [c["points"][0][-1] for c in page["channels"].values()] == [4, 5, 6]
                cli("call", "plot.view.range", "x_min=0", "x_max=0.01", "follow=false")
                changed = snap("signals")
                plot = snap("plot", "plot")
                w, h = plot.size
                assert w < first.width
                # Exclude labels, legend and controls. Missing geometry must fail
                # even when the sample buffer and the legend both look correct.
                chart = plot.crop((w//5, h//8, w*3//5, h*7//8))
                colors = {rgb: count for count, rgb in chart.getcolors(w*h)}
                for color in ((82, 225, 196), (255, 187, 100), (128, 176, 255)):
                    assert colors.get(color, 0) > 30, color
                assert cli("call", "plot.view.read", "fft=true")["result"]["fft"]
                cli("call", "port.disconnect")
            assert ImageChops.difference(first, changed).getbbox()
        finally:
            cli("stop")
            active = None


def check_snapshot():
    """Exercise the shared files with a real local HTTP server and reject non-object replies."""
    from functools import partial
    from http.server import SimpleHTTPRequestHandler, ThreadingHTTPServer
    from threading import Thread
    from corig.telemetry import FILES
    from corig.telemetry.snapshot import Snapshot
    assert all(path.is_file() for path in FILES.values())
    (out/"reading.json").write_text('{"reading":0}')
    (out/"invalid.json").write_text('[]')
    with ThreadingHTTPServer(("127.0.0.1",0),partial(SimpleHTTPRequestHandler,directory=str(out))) as server:
        thread = Thread(target=server.serve_forever,daemon=True)
        thread.start()
        try:
            for route in ("/reading.json","/invalid.json","/missing"):
                stream = Snapshot("127.0.0.1",server.server_port,route)
                try:
                    deadline = time.monotonic()+3
                    while not stream.latest and time.monotonic()<deadline:
                        time.sleep(.01)
                    _stamp,packet,error = stream.latest
                    if route=="/reading.json":
                        assert packet=={"reading":0} and not error
                    else:
                        assert packet is None and error
                finally:
                    stream.close()
                    stream.thread.join(timeout=1)
                    assert not stream.thread.is_alive()
        finally:
            server.shutdown()
            thread.join()


def check_preview():
    """Exercise package selection and navigation without starting IO services."""
    from corig.instruments import Package, layout, panel
    unit = Package(root/"resources/curves/instrument.crpl")
    preview = Station("Preview", preview=True, unit=unit)
    preview.show(layout("tabs", panel("unit", "plot", label="A"),
                        panel("unit", "plot", label="B", chrome=False, minWidth=900, minHeight=600)))
    with preview:
        assert preview.call("runtime.tab",index="1")==1
        assert preview.capture().startswith(b"\x89PNG")
        assert not preview.call("runtime.log",level="error")["records"]
        for name, args in [("runtime.start",{}),("runtime.tab",{"index":2})]:
            try:
                preview.call(name,**args)
            except (ValueError,RuntimeError):
                continue
            raise AssertionError(name)


check_snapshot()
check_preview()
loaded = check_packages()
check_apps()
(out/"report.json").write_text(json.dumps(dict(loaded=loaded, commands=events), indent=2), "utf8")
print("Instruments, controls and catalog passed.")
