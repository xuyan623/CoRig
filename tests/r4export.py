"""Round 4 export atomicity, exclusive targets, preview guard and error feedback."""
import csv
import json
import os
from pathlib import Path
import subprocess
import sys

from evidence import workspace

kit = Path(sys.argv[1]).resolve(strict=True)
if kit.is_file():
    kit = kit.parent
exe = kit / "corig.exe"
out = workspace()
env = {key: value for key, value in os.environ.items() if not key.startswith("CORIG_")}
env.update(CORIG_DATA=str(out / "data"), CORIG_SCOPE=out.name,
           USERPROFILE=str(out / "user"), LOCALAPPDATA=str(out / "profile"))
(out / "user").mkdir()
(out / "profile").mkdir()
for key in ("CORIG_PREVIEW", "CORIG_DEMO", "CORIG_REPLAY", "CORIG_EXERCISE",
            "CORIG_HIDDEN", "CORIG_APP_ID", "CORIG_SECRET", "CORIG_PROFILE"):
    os.environ.pop(key, None)
os.environ.update(CORIG_DATA=str(out / "data"), CORIG_SCOPE=out.name,
                  USERPROFILE=str(out / "user"), LOCALAPPDATA=str(out / "profile"))
sdk = kit / "sdk" if (kit / "sdk").is_dir() else Path(__file__).resolve().parents[1] / "sdk"
sys.path.insert(0, str(sdk))

from corig import App, ui
from corig.signals import Signal
from runtime_ops.actions import ActionRunner


def cli(*args):
    process = subprocess.run([str(exe), *map(str, args)], cwd=out, env=env,
                             capture_output=True, timeout=120)
    assert process.returncode == 0, (args, process.returncode,
                                     process.stderr.decode("utf8", "replace")[-1200:],
                                     process.stdout.decode("utf8", "replace")[:500])
    return json.loads(process.stdout)


def failed_cli(*args):
    process = subprocess.run([str(exe), *map(str, args)], cwd=out, env=env,
                             capture_output=True, timeout=120)
    assert process.returncode, (args, process.stdout.decode("utf8", "replace")[:500])
    return process


def expect_raises(error_type, text, call):
    try:
        call()
    except error_type as error:
        assert text in str(error), (text, str(error))
        return error
    raise AssertionError(f"Expected {error_type.__name__} containing {text!r}")


def runner(app, *, preview=False, errors=None):
    return ActionRunner(app, station=None, embedded={}, preview=preview,
                        errors={} if errors is None else errors, presentation=None)


# Mixed-unit conversion validates every channel before the exclusive destination is opened.
series_app = App("SeriesExport")
series = series_app.series({"voltage": "V", "speed": "rpm"})
series.append(0.0, voltage=1.5, speed=120.0)
series.append(0.5, voltage=2.5, speed=130.0)
sibling = out / "unrelated.txt"
sibling.write_text("keep", "utf8")
mixed = out / "mixed.csv"
expect_raises(ValueError, "Cannot convert", lambda: series.export(mixed, unit="mV"))
assert not mixed.exists(), "Mixed-unit failure left a partial CSV"
assert sibling.read_text("utf8") == "keep"

existing = out / "existing.csv"
existing.write_bytes(b"keep-existing")
expect_raises(FileExistsError, "", lambda: series.export(existing))
assert existing.read_bytes() == b"keep-existing"
try:
    series.export(existing, unit="mV")
except (ValueError, FileExistsError):
    pass
else:
    raise AssertionError("Existing export target was replaced")
assert existing.read_bytes() == b"keep-existing"

convertible = App("ConvertedExport").series({"voltage": "V", "current": "mV"})
convertible.append(1.0, voltage=1.5, current=2.0)
convertible.append(2.0, voltage=2.5, current=None)
converted = out / "converted.csv"
convertible.export(converted, unit="mV")
with converted.open(encoding="utf8", newline="") as stream:
    rows = list(csv.reader(stream))
assert rows[0] == ["channel", "time", "value", "unit"], rows
assert len(rows) == 5, rows
assert rows[1][0] == "voltage" and rows[1][3] == "mV", rows[1]
assert float(rows[1][1]) == 1.0 and abs(float(rows[1][2]) - 1500.0) < 1e-9, rows[1]
assert rows[2][0] == "voltage" and abs(float(rows[2][2]) - 2500.0) < 1e-9, rows[2]
assert rows[3][0] == "current" and float(rows[3][2]) == 2.0 and rows[3][3] == "mV", rows[3]
assert rows[4][0] == "current" and rows[4][2] == "" and rows[4][3] == "mV", rows[4]
subset = out / "subset.csv"
convertible.export(subset, keys=["current"], unit="mV")
with subset.open(encoding="utf8", newline="") as stream:
    subset_rows = list(csv.reader(stream))
assert [row[0] for row in subset_rows[1:]] == ["current", "current"], subset_rows

# A real waveform on a real App preserves the built-in export request path.
export_app = App("WaveformExport")
export_app.show(ui.plot(Signal("Voltage", unit="V"), name="wave"))
wave = export_app.devices["wave"]
assert wave.has_plot
normal_errors = {}
normal = runner(export_app, errors=normal_errors)
normal_dest = out / "normal-wave.svg"
wave.export(str(normal_dest))
normal_request = wave.export_request
assert normal_request and wave.export_path == str(normal_dest)
assert normal.perform("_export", dict(extension="svg", data="<svg>normal</svg>",
                                      owner="wave", request=normal_request)) is None
assert normal_dest.read_text("utf8") == "<svg>normal</svg>"
assert wave.export_request == "" and wave.exported == str(normal_dest)
assert not normal_errors, normal_errors

# Preview blocks ordinary export calls, including before request validation.
preview_errors = {}
preview = runner(export_app, preview=True, errors=preview_errors)
blocked_dest = out / "blocked-wave.svg"
wave.export(str(blocked_dest))
blocked_request = wave.export_request
expect_raises(ValueError, "Preview has no device actions",
              lambda: preview.perform("_export", dict(extension="svg", data="<svg>blocked</svg>",
                                                      owner="wave", request=blocked_request)))
assert wave.export_request == blocked_request and not blocked_dest.exists()
assert not preview_errors, preview_errors
expect_raises(ValueError, "Preview has no device actions",
              lambda: preview.perform("_export", dict(extension="svg", data="<svg/>")))

# Explicit offline exercise keeps access to the same built-in export path.
exercise = runner(export_app, preview=True)
exercise_dest = out / "exercise-wave.svg"
wave.export(str(exercise_dest))
exercise_request = wave.export_request
assert exercise.perform("_export", dict(extension="svg", data="<svg>exercise</svg>",
                                        owner="wave", request=exercise_request),
                        exercise=True) is None
assert exercise_dest.read_text("utf8") == "<svg>exercise</svg>"
assert wave.export_request == "" and wave.exported == str(exercise_dest)

# An ownerless failure reports a user-visible error; owned failures keep action_error.
feedback_app = App("ExportFeedback")
feedback_errors = {}
feedback = runner(feedback_app, errors=feedback_errors)
expect_raises(ValueError, "Invalid export",
              lambda: feedback.perform("_export", dict(extension="bogus", data="value")))
assert "" not in feedback_errors, feedback_errors
assert any(item["level"] == "error" and "Invalid export" in item["message"]
           for item in feedback_app.notifications), feedback_app.notifications
owned_app = App("OwnedExport")
owned_errors = {}
owned = runner(owned_app, errors=owned_errors)
expect_raises(ValueError, "Invalid export",
              lambda: owned.perform("_export", dict(extension="bogus", data="value", owner="wave")))
assert owned_errors.get("wave") == "Invalid export", owned_errors
assert not owned_app.notifications, owned_app.notifications

# Packaged preview rejects ordinary _export through the public CLI entry.
project = out / "preview" / "main.py"
project.parent.mkdir()
project.write_text("""from corig import App, ui
app = App("PreviewExport", theme_switch=False)
app.show(ui.value("Value", name="value", value="ok"))
app.run()
""", encoding="utf8")
preview_id = cli("preview", project, "--hidden")["app"]
try:
    denied = failed_cli("call", "_export", "extension=csv", "data=value", "--app", preview_id)
    denied_text = (denied.stdout + denied.stderr).decode("utf8", "replace")
    assert "Preview has no device actions" in denied_text, denied_text
finally:
    cli("stop", "--app", preview_id)

# Packaged live runtime exposes ownerless export failures as error notifications.
normal_entry = out / "normal" / "main.py"
normal_entry.parent.mkdir()
normal_entry.write_text("""from corig import App, ui
app = App("ExportFeedback", theme_switch=False)
app.show(ui.value("Value", name="value", value="ok"))
app.run()
""", encoding="utf8")
normal_id = cli("run", normal_entry, "--hidden")["app"]
try:
    failed_cli("call", "_export", "extension=bogus", "data=value", "--app", normal_id)
    inspect = cli("inspect", "--app", normal_id)
    notices = inspect.get("notifications", [])
    assert any(item.get("level") == "error" and "Invalid export" in item.get("message", "")
               for item in notices), notices
finally:
    cli("stop", "--app", normal_id)

print("Series export atomicity, exclusive targets, preview guard and error feedback passed.")
