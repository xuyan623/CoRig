"""Verify deterministic simulation channels on the candidate toolkit."""
import json
import os
from pathlib import Path
import subprocess
import sys
import time
from threading import active_count

from evidence import workspace

kit = Path(sys.argv[1]).resolve(strict=True)
out = workspace()
env = {key: value for key, value in os.environ.items() if not key.startswith("CORIG_")}
env.update(CORIG_DATA=str(out/"data"), CORIG_SCOPE=out.name, USERPROFILE=str(out/"user"))
sdk = kit/"sdk" if (kit/"sdk").is_dir() else Path(__file__).resolve().parents[1]/"sdk"
sys.path.insert(0, str(sdk))
from corig import App, ui, simulation
from corig.simulation import Channels


def cli(*args):
    process = subprocess.run([str(kit/"corig.exe"), *args], cwd=out, env=env,
                             capture_output=True, timeout=120)
    assert process.returncode == 0, (args, process.stderr.decode("utf8", "replace")[-1200:],
                                     process.stdout.decode("utf8", "replace")[:800])
    return json.loads(process.stdout)


threads = active_count()
source = simulation.channels(
    voltage=simulation.sine(24, 0.2),
    temperature=simulation.triangle(35, 72, period=20),
)
assert isinstance(source, Channels)
assert source.names == ("voltage", "temperature")
assert abs(source.voltage) < 1e-12 and source.temperature == 35.0
assert set(source.state()) == {"voltage", "temperature", "elapsed_ms", "faults"}
assert source["temperature"] == 35.0
source.advance(1250)
assert abs(source.voltage - 24.0) < 1e-9 and abs(source.temperature - 39.625) < 1e-12
source.advance(8750)
assert abs(source.voltage) < 1e-9 and source.temperature == 72.0
assert source.state()["elapsed_ms"] == 10000
source.advance(5000)
assert source.temperature == 53.5
source.inject(voltage=0.0)
assert source.voltage == 0.0
source.advance(5000)
assert source.voltage == 0.0 and source.temperature == 35.0
source.recover("voltage")
assert abs(source.voltage) < 1e-9 and source.state()["faults"] == []
assert active_count() == threads
try:
    source.inject(missing=1)
except KeyError:
    pass
else:
    raise AssertionError("Unknown channel fault accepted")
try:
    source.missing
except AttributeError:
    pass
else:
    raise AssertionError("Unknown channel attribute accepted")
for invalid in (lambda: simulation.channels(), lambda: simulation.channels(bad=3),
                lambda: simulation.channels(state=lambda ms: 1),
                lambda: simulation.channels(x=simulation.sine(float("nan"), 1)),
                lambda: simulation.triangle(72, 35),
                lambda: simulation.channels(x=simulation.sine(1, 0.2, period=5))):
    try:
        invalid()
    except ValueError:
        pass
    else:
        raise AssertionError("Invalid simulation accepted")

app = App("Auto")
app.mode = "demo"
plant = simulation.channels(
    voltage=simulation.sine(24, 0.2),
    temperature=simulation.triangle(35, 72, period=20),
)
app.show(
    ui.readout(plant, "voltage", "Voltage", name="volts", unit="V"),
    ui.readout(plant, "temperature", "Temperature", name="temp", unit="°C"),
)
assert app.devices.get("volts") is plant
app.advance(10000)
assert plant.temperature == 72.0 and plant.state()["elapsed_ms"] == 10000
values = app.view.fields({name: device.state() for name, device in app.devices.items()})
assert "72.0" in values and any("temperature" in spec for spec in values[0::3])
assert active_count() == threads

preview = App("Preview")
preview.mode = "preview"
auto = simulation.channels(temperature=simulation.triangle(35, 72, period=20))
preview.show(ui.readout(auto, "temperature", "Temperature"))
preview.advance(10000)
assert auto.temperature == 72.0 and preview.elapsed_ms == 10000

explicit = App("Explicit")
explicit.mode = "demo"
manual = simulation.channels(voltage=simulation.sine(24, 0.2))
assert manual.attach(explicit) is manual
manual.attach(explicit)
explicit.advance(1250)
assert explicit.elapsed_ms == manual.state()["elapsed_ms"] == 1250
assert abs(manual.voltage - 24.0) < 1e-9
explicit.advance(1250)
assert abs(manual.voltage) < 1e-9 and manual.state()["elapsed_ms"] == 2500

constructed = App("Constructed")
constructed.mode = "preview"
seeded = simulation.channels(temperature=simulation.triangle(35, 72, period=20), app=constructed)
constructed.advance(5000)
assert seeded.temperature == 53.5

live = App("Live")
live.mode = "live"
live_source = simulation.channels(
    voltage=simulation.sine(24, 0.2),
    temperature=simulation.triangle(35, 72, period=20),
)
live_source.attach(live)
first_frame = live_source.state()
assert first_frame["elapsed_ms"] == 0
time.sleep(.06)
later_frame = live_source.state()
assert later_frame["elapsed_ms"] > first_frame["elapsed_ms"]
cycle = (later_frame["elapsed_ms"] / 1000.0 / 20) % 1.0
rise = cycle * 2 if cycle <= 0.5 else (1 - cycle) * 2
assert abs(later_frame["temperature"] - (35 + (72 - 35) * rise)) < 1e-9

service_app = App("Service")
service_app.mode = "preview"
served_source = simulation.channels(temperature=simulation.triangle(35, 72, period=20))
served = service_app.service("plant", served_source)
service_app.show(ui.readout(served, "temperature", "Temperature"))
service_app.advance(10000)
assert served_source.temperature == 72.0 and served.state()["temperature"] == 72.0

project = out/"plant"
project.mkdir()
entry = project/"main.py"
entry.write_text('''from corig import App, ui, simulation

app = App("Plant")
source = simulation.channels(
    voltage=simulation.sine(24, 0.2),
    temperature=simulation.triangle(35, 72, period=20),
)
app.show(
    ui.readout(source, "voltage", "Voltage", name="volts", unit="V"),
    ui.readout(source, "temperature", "Temperature", name="temp", unit="°C"),
)
app.exercise("tick",
    ("state", "volts.temperature", 35.0),
    ("advance", 5000),
    ("state", "volts.temperature", 53.5),
    ("advance", 5000),
    ("state", "volts.temperature", 72.0),
)
app.run()
''', "utf8")
preview_report = cli("verify", entry, "--exercise", "tick", "--output", "preview-proof")
assert preview_report["verdict"] == "passed", preview_report
assert preview_report["reports"][0]["layers"]["business"] == "asserted", preview_report
demo_report = cli("verify", entry, "--demo", "--exercise", "tick", "--output", "demo-proof")
assert demo_report["verdict"] == "passed", demo_report
assert demo_report["reports"][0]["layers"]["business"] == "asserted", demo_report

live_project = out/"live_plant"
live_project.mkdir()
live_entry = live_project/"main.py"
live_entry.write_text('''from corig import App, ui, simulation

class External:
    def __init__(self):
        self.advances = 0
    def advance(self, ms):
        self.advances += 1
    def state(self):
        return {"advances": self.advances}

app = App("LivePlant")
source = simulation.channels(
    voltage=simulation.sine(24, 0.2),
    temperature=simulation.triangle(35, 72, period=20),
)
external = External()
app.service("external", external)
app.show(
    ui.readout(source, "voltage", "Voltage", name="volts", unit="V"),
    ui.readout(source, "temperature", "Temperature", name="temp", unit="°C"),
)
app.run()
''', "utf8")
instance = cli("run", live_entry, "--hidden")["app"]
try:
    summary = cli("status", "--full", "--app", instance)
    assert summary["mode"] == "live", summary
    first_tree = {row["id"]: row for row in cli("ui", "tree", "--app", instance)["controls"]}
    first_ms = cli("status", "volts.elapsed_ms", "--app", instance)["volts.elapsed_ms"]
    first_temp = cli("status", "volts.temperature", "--app", instance)["volts.temperature"]
    time.sleep(.35)
    second_tree = {row["id"]: row for row in cli("ui", "tree", "--app", instance)["controls"]}
    second_ms = cli("status", "volts.elapsed_ms", "--app", instance)["volts.elapsed_ms"]
    second_temp = cli("status", "volts.temperature", "--app", instance)["volts.temperature"]
    assert second_ms > first_ms and second_temp != first_temp, (first_ms, second_ms, first_temp, second_temp)
    assert first_tree["temp"]["value"] != second_tree["temp"]["value"], (first_tree["temp"], second_tree["temp"])
    external_advances = cli("status", "external.advances", "--app", instance)["external.advances"]
    assert external_advances == 0, external_advances
finally:
    cli("stop", "--app", instance)
print("Deterministic simulation channels, readouts and automatic/explicit App clocks passed")
