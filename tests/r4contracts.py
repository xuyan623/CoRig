"""Round 4 public contracts, discovery limits, unified examples and integration checks."""
import json
import os
from pathlib import Path
import subprocess
import sys

from evidence import workspace

kit=Path(sys.argv[1]).resolve(strict=True)
out=workspace()
env=dict(os.environ,CORIG_DATA=str(out/"data"),CORIG_SCOPE=out.name,USERPROFILE=str(out/"user"),
         LOCALAPPDATA=str(out/"profile"))
(out/"user").mkdir()
(out/"profile").mkdir()


def run(*args):
    return subprocess.run([str(kit/"corig.exe"),*map(str,args)],cwd=out,env=env,capture_output=True,timeout=100)


def cli(*args):
    p=run(*args)
    assert p.returncode==0,(args,p.returncode,p.stderr.decode("utf8","replace")[-1200:],p.stdout[:400])
    return json.loads(p.stdout)


def failed(*args):
    p=run(*args)
    assert p.returncode,(args,p.stdout[:300],p.stderr.decode("utf8","replace")[-600:])
    text=p.stderr.decode("utf8","replace")
    try:
        return json.loads(text)
    except ValueError:
        return dict(error=text)


# Public catalogs expose the new runtime and UI capabilities.
caps=cli("capabilities")
assert {"sine","triangle","channels","Channels"}<=set(caps["runtime"]),sorted(caps["runtime"])
for name in ("readout","metrics","meters","row","instrument","workspace","terminal","receive","transmit"):
    assert name in caps["ui"],name

# Multi-keyword search requires every term and keeps the unfiltered default.
both=cli("find","串口","终端")
assert "terminal" in both["resources"] and "terminal" in both["ui"] and "Terminal" in both["runtime"],both
all_matches=cli("find","串口")
assert all_matches==cli("capabilities","--find","串口")
assert len(all_matches["ui"])>1 and len(all_matches["runtime"])>1,all_matches
limited=cli("find","串口","--limit","1")
for key in ("resources","ui","runtime"):
    assert len(limited[key])<=1 and limited[key]==all_matches[key][:1],(key,limited[key],all_matches[key])
assert cli("find","串口","--limit","2")["runtime"]==all_matches["runtime"][:2]
bad=failed("find","串口","--limit","0")
assert "limit" in str(bad).lower(),bad
bad=failed("find","串口","--limit","-1")
assert "limit" in str(bad).lower(),bad

# Examples use one resolver: resource hits stay runnable files, explicit SDK names use guides.
readout=cli("examples","readout")[0]
assert readout["guide"]==cli("describe","ui.readout","--guide")[0]["guide"]
assert readout["guide_kind"]=="recipe" and cli("examples","ui.readout")[0]["guide"]==readout["guide"]
terminal_rows=cli("examples","terminal")
assert any(row["entry"].replace("\\","/").endswith("dual_serial.py") for row in terminal_rows),terminal_rows
assert terminal_rows and all("code" in row and "entry" in row for row in terminal_rows)
terminal_guide=cli("examples","ui.terminal")[0]
assert terminal_guide["guide"]==cli("describe","runtime.Terminal","--guide")[0]["guide"]
assert terminal_guide["guide_kind"]=="recipe"
assert "model.rx.configure" in terminal_guide["guide"] and "model.tx.configure" in terminal_guide["guide"]
assert cli("examples","runtime.Terminal")[0]["guide"]==terminal_guide["guide"]
assert cli("examples","resource.curves")[0]["guide"]==cli("describe","resource.curves","--guide")[0]["guide"]
curves=cli("examples","curves")
assert curves and all({"entry","code"}<=set(row) for row in curves),curves
channels_guide=cli("examples","simulation.channels")[0]
assert channels_guide["guide"]==cli("describe","runtime.channels","--guide")[0]["guide"]
assert channels_guide["guide_kind"]=="recipe" and "channels(" in channels_guide["guide"]
for name in ("sine","triangle"):
    assert name in cli("examples",name)[0]["guide"]
unknown=cli("examples","readuot")
assert unknown[0]["error"]=="unknown" and "readout" in unknown[0]["suggestions"],unknown
fragment=cli("examples","App.post")[0]
assert fragment["guide_kind"]=="fragment" and fragment["imports"]=="from corig import App" and fragment["requires"]==["callback"],fragment
assert {"components","combinations"}<=set(cli("examples"))

# Focused public contracts carry selection, applicability, units, limits, state/actions and guides.
serial=cli("describe","resource.serial","--contract")[0]
assert serial["identity"]=="resource.serial"
assert serial["imports"]=="from corig.resources.serial import Serial"
assert {"behavior","composition","units","limitations","state","actions","requires","provides","lifecycle",
        "verification","aliases","category","presentation","layout","offline","style"}<=set(serial),sorted(serial)
assert {"data_bits","parity","stop_bits","flow","dtr","rts","connected","rx_bytes","tx_bytes"}<=set(serial["state"])
assert {"open","send","dtr","rts","close"}<=set(serial["actions"])
assert "8N1" in serial["behavior"] and "Loopback" in serial["behavior"]
assert "data_bits" in serial["example"]
assert "bits/s" in serial["units"] and "5/6/7/8" in serial["units"] and "1, 1.5 or 2" in serial["units"]
assert "rtscts" in serial["limitations"] and "open" in serial["lifecycle"].lower()
serial_guide=cli("describe","resource.serial","--guide")[0]
assert serial_guide["guide_kind"]=="recipe" and serial_guide["guide"]==terminal_guide["guide"]

terminal=cli("describe","runtime.Terminal","--contract")[0]
assert terminal["identity"]=="runtime.Terminal"
assert {"rx","tx","tx_ending","mode","codec","tx_mode"}<=set(terminal["state"])
assert {"send","send_bytes","feed","close","rx.configure","tx.configure"}<=set(terminal["actions"])
assert "configure" in terminal["behavior"] and "rx.configure" in terminal["composition"]
assert "ending" in terminal["behavior"].lower() and "seconds" in terminal["units"]
buffer=cli("describe","TerminalBuffer","--contract")[0]
assert buffer["identity"]=="runtime.TerminalBuffer"
assert {"rx","tx","received","sent","paused"}<=set(buffer["state"])
assert {"feed","encoding","pause","clear","events","rx.configure","tx.configure"}<=set(buffer["actions"])
assert "tx.configure" in buffer["composition"] and "ending" in buffer["composition"].lower()
buffer_guide=cli("describe","TerminalBuffer","--guide")[0]
assert buffer_guide["guide_kind"]=="recipe"
assert "rx.configure" in buffer_guide["guide"] and "tx.configure" in buffer_guide["guide"]

ui_expectations=(("ui.readout","field"),("ui.metrics","responsive"),("ui.meters","series"),
                 ("ui.row","css pixels"),("ui.instrument","workspace"),("ui.workspace","breakpoints"))
for name,word in ui_expectations:
    row=cli("describe",name,"--contract")[0]
    assert row["identity"]==name and row["category"]=="ui"
    assert {"behavior","composition","units","limitations","presentation","lifecycle","verification","layout","style"}<=set(row),name
    assert word in " ".join(str(row[key]) for key in ("behavior","units","layout")).lower(),(name,row)
    guide=cli("describe",name,"--guide")[0]
    assert guide["guide_kind"] in ("recipe","fragment") and guide["guide"],name
workspace_signature=cli("describe","ui.workspace","--signature")[0]["signature"]
for parameter in ("left_width","right_width","left_min_width","left_max_width","right_min_width","right_max_width"):
    assert parameter in workspace_signature,(parameter,workspace_signature)
readout_signature=cli("describe","ui.readout","--signature")[0]["signature"]
assert all(part in readout_signature for part in ("device","field","label","unit"))
readout_contract=cli("describe","ui.readout","--contract")[0]
assert "no conversion" in (readout_contract["behavior"]+" "+readout_contract["units"]).lower(),readout_contract
timeline=cli("describe","ui.timeline","--contract")[0]
assert "not a timeline source" in timeline["behavior"].lower() or "history" in timeline["behavior"].lower(),timeline
timeline_guide=cli("describe","ui.timeline","--guide")[0]["guide"]
assert "def set_speed" in timeline_guide and "file=" in timeline_guide,timeline_guide
history=cli("describe","History","--contract")[0]
assert "ui.timeline" in history["composition"] and "RecordingReplay" in history["composition"],history
native=cli("describe","console","--contract")[0]
assert "Station" in native["composition"] and "Native" in native["limitations"],native
native_guide=cli("describe","console","--guide")[0]
assert native_guide["guide_kind"]=="fragment" and "Station" in native_guide["guide"] and "Console()" not in native_guide["guide"],native_guide
page_guide=cli("describe","resource.terminal","--guide")[0]
assert "Terminal(a=Serial())" in page_guide["guide"] and "Terminal()" not in page_guide["guide"],page_guide
monitor_guide=cli("describe","serial_monitor","--guide")[0]
assert "SerialMonitor(port, decoder, wave, recorder, settings)" in monitor_guide["guide"] and "SerialMonitor()" not in monitor_guide["guide"],monitor_guide
recorder_guide=cli("describe","recorder","--guide")[0]
assert "Recorder(stream)" in recorder_guide["guide"],recorder_guide
meters_signature=cli("describe","ui.meters","--signature")[0]["signature"]
assert all(part in meters_signature for part in ("history","limits","trend","keys","views","prefix"))

simulation_cases=(("simulation.sine","runtime.sine","sine"),("simulation.triangle","runtime.triangle","triangle"),
                  ("simulation.channels","runtime.channels","channels"))
for name,identity,word in simulation_cases:
    row=cli("describe",name,"--contract")[0]
    assert row["identity"]==identity,(name,row["identity"])
    assert {"behavior","composition","units","limitations","state","actions","lifecycle","verification",
            "imports","requires","provides"}<=set(row),name
    assert word in row["imports"] and row["behavior"] and row["units"],name
    guide=cli("describe",name,"--guide")[0]
    assert guide["guide_kind"]=="recipe" and word in guide["guide"],(name,guide)
    assert cli("examples",name)[0]["guide"]==guide["guide"],name
assert cli("describe","runtime.simulation.sine","--guide")[0]["guide"]==cli("describe","simulation.sine","--guide")[0]["guide"]

for name in ("resource.waveform","resource.curves","resource.recorder","resource.float_decoder","resource.terminal"):
    row=cli("describe",name,"--contract")[0]
    assert row["identity"]==name and row["category"]=="resource",name
    assert {"behavior","composition","units","limitations","state","actions","lifecycle","imports","requires","provides"}<=set(row),name
    assert all(row[key] for key in ("behavior","composition","units","limitations","imports","provides")),(name,row)

# Existing workspace initialization is explicit and still refuses conflicts.
existing=out/"existing"
existing.mkdir()
created=cli("new",existing,"--init-existing","--minimal","--profile","quick","--set","shortcut=false")
assert created["entry"]==str((existing/"main.py").resolve()) and (existing/"main.py").is_file(),created
empty=out/"empty"
empty.mkdir()
plain=failed("new",empty,"--minimal","--profile","quick","--set","shortcut=false")
assert "exists" in plain["error"].lower(),plain
conflict=out/"conflict"
conflict.mkdir()
(conflict/"main.py").write_text("# keep this file\n","utf8")
refused=failed("new",conflict,"--init-existing","--minimal","--profile","quick","--set","shortcut=false")
assert "conflict" in refused["error"].lower(),refused
assert (conflict/"main.py").read_text("utf8")=="# keep this file\n"
assert not (conflict/"corig.toml").exists()
not_folder=out/"not_folder"
not_folder.write_text("keep","utf8")
bad_folder=failed("new",not_folder,"--init-existing","--minimal","--profile","quick","--set","shortcut=false")
assert "ordinary directory" in bad_folder["error"].lower(),bad_folder
assert not_folder.read_text("utf8")=="keep"

# Execute SDK checks with the toolkit interpreter: framing, direction config, simulation and layout units.
script=out/"r4sdk.py"
script.write_text('''import json

from corig import App, ui
from corig.resources.serial import Serial
from corig.series import Series
from corig.simulation import channels, sine, triangle
from corig.traffic import Loopback, Terminal, TerminalBuffer

peer = Loopback(lambda data: None)
port = Serial(simulation=peer)
initial = port.state()
assert (initial["data_bits"], initial["parity"], initial["stop_bits"], initial["flow"]) == (8, "none", 1, "none")
assert (port.data_bits, port.parity, port.stop_bits, port.flow) == (8, "none", 1, "none")
aliases = Serial(simulation=Loopback(), data_bits=7, parity="E", stop_bits=1.5, flow="software")
assert (aliases.data_bits, aliases.parity, aliases.stop_bits, aliases.flow) == (7, "even", 1.5, "xonxoff")
for bad in (dict(data_bits=9), dict(parity="X"), dict(stop_bits=3), dict(flow="bad")):
    try:
        Serial(simulation=Loopback(), **bad)
    except ValueError:
        pass
    else:
        raise AssertionError(bad)
port.open(data_bits=7, parity="E", stop_bits=1.5, flow="hardware")
opened = port.state()
assert opened["connected"] and opened["port"] == "SIM"
assert (opened["baudrate"], opened["data_bits"], opened["parity"], opened["stop_bits"], opened["flow"]) == (115200, 7, "even", 1.5, "rtscts")
assert opened["rts_supported"] is False and opened["dtr_supported"] is True
try:
    port.rts(True)
except ValueError as error:
    assert "rtscts" in str(error)
else:
    raise AssertionError("RTS should be owned by rtscts")
port.dtr(False)
assert port.state()["dtr"] is False
port.send("A", ending="\\r\\n")
assert port.state()["tx_bytes"] == 3
peer.inject(b"OK")
assert port.state()["rx_hex"] == b"OK".hex()
port.close()
assert not port.state()["connected"]

model = Terminal(port)
assert model.rx.mode == "text" and model.tx.ending == ""
model.rx.configure(mode="hex", codec="utf-8")
model.tx.configure(mode="text", codec="utf-8", ending="\\r\\n")
configured = model.state()
assert configured["mode"] == "hex" and configured["tx_mode"] == "text" and configured["tx_ending"] == "\\r\\n"
try:
    model.rx.configure(mode="text", ending="\\n")
except ValueError as error:
    assert "transmit" in str(error)
else:
    raise AssertionError("RX ending accepted")
assert model.rx.mode == "hex" and model.state()["tx_ending"] == "\\r\\n"
try:
    model.tx.configure(mode="hex", ending="\\r\\n")
except ValueError as error:
    assert "hex" in str(error)
else:
    raise AssertionError("TX hex ending accepted")
assert model.tx.mode == "text" and model.state()["tx_ending"] == "\\r\\n"
model.tx.configure(mode="hex")
assert model.tx.mode == "hex" and model.state()["tx_ending"] == ""
model.feed(b"A")
assert "41" in model.state()["lines"]
model.close()

buffer = TerminalBuffer(capacity=32)
buffer.rx.configure(mode="hex", codec="utf-8")
buffer.feed(b"\\x01\\xff")
assert buffer.state()["hex"] == "01 ff" and buffer.state()["rx"]["mode"] == "hex"
buffer.tx.configure(mode="text", codec="utf-8", ending="\\n")
buffer.feed(b"Z", direction="tx")
state = buffer.state()
assert state["sent"] == 1 and state["tx"]["mode"] == "text" and state["tx"]["ending"] == "\\n"
assert state["tx"]["hex"] == "5a" and state["received"] == 2
buffer.clear("tx")
assert buffer.state()["sent"] == 0 and buffer.state()["received"] == 2

assert abs(sine(amplitude=2, period=1.0)(250) - 2.0) < 1e-9
assert sine(offset=5.0, amplitude=0.0)(123) == 5.0
assert abs(triangle(0, 10, period=2.0)(500) - 5.0) < 1e-9
assert abs(triangle(0, 10, period=2.0)(1000) - 10.0) < 1e-9
for bad in (lambda: sine(frequency=1.0, period=1.0), lambda: triangle(2, 2), lambda: channels(state=lambda ms: 1)):
    try:
        bad()
    except ValueError:
        pass
    else:
        raise AssertionError("Invalid simulation accepted")
source = channels(wave=sine(amplitude=2, period=1.0), ramp=triangle(0, 10, period=2.0))
source.advance(250)
reading = source.state()
assert abs(reading["wave"] - 2.0) < 1e-9 and abs(reading["ramp"] - 2.5) < 1e-9
assert reading["elapsed_ms"] == 250
source.inject(wave=99.0)
assert source.state()["wave"] == 99.0 and source.state()["faults"] == ["wave"]
source.recover("wave")
assert abs(source.wave - 2.0) < 1e-9
app = App("SimulationCheck")
app.mode = "preview"
attached = channels(level=triangle(0, 10, period=2.0), app=app)
app.advance(500)
assert abs(attached.level - 5.0) < 1e-9 and app.elapsed_ms == 500

first = ui.value("A", value=1)
second = ui.value("B", value=2)
row = ui.row(first, second, widths=[120, "1fr"])
assert row.options["widths"] == [120, "1fr"]
for widths in ([100], [0, 1], ["", "1fr"], [-1, 2], [True, 2]):
    try:
        ui.row(first, second, widths=widths)
    except ValueError:
        pass
    else:
        raise AssertionError(widths)
workspace = ui.workspace(center=ui.value("C", value=3), left=first, right=second,
                        left_width=240, left_min_width=200, left_max_width=300,
                        right_width=260, right_min_width=180, right_max_width=320)
assert (workspace.options["left_width"], workspace.options["right_width"]) == (240, 260)
for options in (dict(left_width=100), dict(left_min_width=400, left_max_width=300), dict(right_width="260px")):
    try:
        ui.workspace(center=ui.value("C", value=3), **options)
    except ValueError:
        pass
    else:
        raise AssertionError(options)
instrument = ui.instrument(workspace=ui.value("C", value=3), toolbar=[ui.button("Reset", name="reset")],
                           status=[ui.value("State", value="Ready")])
assert instrument.kind == "desk" and len(instrument.children) == 3

class Source:
    def state(self):
        return {"value": 1.5}

readout = ui.readout(Source(), "value", "Voltage", name="voltage", unit="V")
assert readout.kind == "readout" and readout.options["field"] == "value" and readout.options["unit"] == "V"
band = ui.metrics(ui.value("A", value=1, unit="A"), readout)
assert band.kind == "metrics" and len(band.children) == 2
history = Series({"speed": "rpm"})
history.append(0.0, speed=10.0)
history.append(1.0, speed=12.0)
meters = ui.meters(history, keys=["speed"], limits={"speed": (0, 11)}, prefix="m_")
assert meters.kind == "metrics" and [child.name for child in meters.children] == ["m_speed"]
meter = meters.children[0]
assert meter.state()["unit"] == "rpm" and "↑" in str(meter.state()["value"])
assert meter.style["tone"]() == "danger"
print(json.dumps(dict(ok=True)))
''',"utf8")
assert cli("python",script.name)=={"ok":True}

# The simulation guide is executable through the real offline verifier.
entry=out/"simulation_recipe.py"
entry.write_text(cli("describe","runtime.channels","--guide")[0]["guide"],"utf8")
result=cli("verify",entry,"--exercise","advance","--size","960x540")
assert result["ok"] and len(result["reports"])==1,result
report=result["reports"][0]
assert report["ok"] and len(report["steps"])==3,report
print("Round 4 contracts, multi-keyword find limits, unified examples, new parser flag, Serial/Terminal config, simulation and UI layout units passed.")
