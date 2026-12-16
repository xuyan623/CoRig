"""Exercise the SDK's XY, six-axis attitude, ANSI and controls on Web surfaces."""
from appearance import cli, out, capture, events
from PIL import ImageChops
import json
import time

entry=out/"main.py"
entry.write_text('''from corig import App,ui
from corig.instruments import Station
from corig.resources.xy import XY
from corig.resources.sixdof import SixDof
from corig.resources.slider import Slider
from corig.resources.serial_io import SerialPort
from corig.resources.ansi_terminal import Terminal
from corig.resources.network import Network

app=App("Pose and telemetry")
s=Station("Probe",xy=XY(),pose=SixDof(),gain=Slider(),term=Terminal(rows=10,columns=30),
          port=SerialPort(port="loop://"),net=Network())
s.connect("port.rx","term.rx")
app.show(ui.grid(s.view("xy",width="100%",height=280),s.view("pose",width="100%",height=280),
                 s.view("gain",width="100%",height=190),s.view("net",width="100%",height=190)),
         ui.window("terminal",s.view("term",width="100%",height=410)))
app.run()
''',"utf8")
info=cli("run",entry,"--hidden")
app=info["app"]
try:
    before=capture(app,"before","dark")
    original=capture(app,"terminal","dark","terminal")
    cli("call","instruments.port.connect",app=app)
    cli("call","instruments.port.send","text=Telemetry",app=app)
    cli("call","instruments.gain.set_value","value=34",app=app)
    cli("call","instruments.pose.view.camera","azimuth=60",app=app)
    time.sleep(.25)
    after=capture(app,"updated","dark")
    terminal=capture(app,"terminal-updated","dark","terminal")
    assert ImageChops.difference(original,terminal).getbbox()
    assert ImageChops.difference(before,after).getbbox()
    assert not cli("inspect",app=app)["display_errors"]
    print("Multiple Web surfaces passed")
finally:
    cli("stop",app=app)
    (out/"results.json").write_text(json.dumps(events,indent=2),"utf8")
