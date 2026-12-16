"""Exercise installation, source inspection, replay and sealed bundles through corig.exe."""
import csv
from hashlib import sha256
import json
import os
from pathlib import Path
import shutil
import subprocess
import sys
from evidence import workspace
import time
import tomllib

from PIL import Image, ImageChops

root = Path(__file__).resolve().parents[1]
exe = Path(sys.argv[1]).resolve(strict=True)
package = Path(sys.argv[2]).resolve(strict=True)
# Source extensions now live in this checkout. Exercise the real external installation boundary.
if package.is_relative_to(root):
    import tempfile
    import atexit
    external = tempfile.TemporaryDirectory()
    atexit.register(external.cleanup)
    package = Path(shutil.copytree(package,Path(external.name)/package.name)).resolve()
assert not package.is_relative_to(root)
out = workspace()
env = dict(os.environ, LOCALAPPDATA=str(out / "profile"))
events = []
app = ""


def cli(*args, error=""):
    """Send instance operations to the application started in this isolated profile."""
    global app
    command = [exe, *args]
    if args[0] in ("run", "status", "call", "capture"):
        command.append("--full")
    if app:
        command.extend(["--app", app])
    start = time.monotonic()
    proc = subprocess.run(command, capture_output=True, timeout=40, env=env)
    events.append(dict(args=list(map(str, command[1:])), code=proc.returncode,
                       seconds=round(time.monotonic()-start, 3), error=proc.stderr.decode()))
    if error:
        assert proc.returncode and error in events[-1]["error"], events[-1]
        return
    assert not proc.returncode, events[-1]
    info = json.loads(proc.stdout)
    events[-1]["result"] = info
    if args[0] == "run":
        app = info["app"]
    elif args[0] == "stop":
        app = ""
    return info


def capture(name: str) -> Image.Image:
    result = cli("capture", "--output", out / (name + ".png"))
    assert not result["visible"] and result["shows"] == result["activations"] == 0
    with Image.open(result["path"]) as image:
        pixels = image.convert("RGB")
    # All six trace colors must span the plot, away from labels and controls.
    w, h = pixels.size
    chart = pixels.crop((w//4, h//8, 9*w//10, 3*h//4))
    colors = chart.getcolors(chart.width * chart.height)
    counts = {rgb: count for count, rgb in colors}
    for color in ("52e1c4", "ffbb64", "80b0ff", "f588ad", "bb9ffa", "c6e66a"):
        assert counts.get(tuple(bytes.fromhex(color)), 0) > 100, color
    return pixels


def samples(file: Path) -> list:
    with file.open(newline="") as source:
        return [row[2:] for row in list(csv.reader(source))[1:]]


def check_install() -> Path:
    """Validate the actual third-party example and reject conflicting or unsafe packages."""
    assert cli("search", "csv_replay \u56de\u653e") == []
    cli("uninstall", "serial", error="Only installed")
    invalid = out / "invalid"
    invalid.mkdir()
    manifest = (package / "resource.toml").read_text("utf8")
    shutil.copyfile(package / "__init__.py", invalid / "__init__.py")
    for text, reason in [
        (manifest.replace('"csv_replay"', '"serial"'), "already exists"),
        (manifest.replace("replay.html", "../outside"), "Invalid resource file"),
        (manifest + '\nrequires = "bad"\n', "list of strings"),
    ]:
        (invalid / "resource.toml").write_text(text, encoding="utf8")
        cli("install", invalid, error=reason)
    # A missing transitive import must fail before publishing a partial installation.
    shutil.copytree(package, invalid, dirs_exist_ok=True)
    with (invalid / "__init__.py").open("a", encoding="utf8") as code:
        code.write("\nfrom corig.resources.unavailable import Source\n")
    cli("install", invalid, error="Resource not installed: unavailable")
    installed = Path(cli("install", package)["installed"])
    assert installed.is_relative_to(out)
    cli("install", package, error="already exists")
    found = cli("search", "CSV \u56de\u653e")
    assert len(found) == 1 and found[0]["source"] == "installed"
    name = found[0]["id"]
    description = cli("inspect", name)
    assert "count: int" in description["classes"]["Replay"]["methods"]["step"]["signature"]
    example, = cli("examples", name)
    entry = Path(example["entry"])
    assert entry.is_relative_to(installed) and example["code"] == entry.read_text("utf8")
    for path in installed.rglob("*"):
        if path.is_file():
            assert path.read_bytes() == (package / path.relative_to(installed)).read_bytes()
    return entry


def check_replay(entry: Path) -> None:
    rows = samples(package / "trace.csv")
    initial = cli("run", entry, "--hidden")
    assert initial["resources"]["replay"]["cursor"] == 512
    assert "replay.step" in cli("inspect")["interfaces"]
    before = capture("preview")
    cli("call", "replay.step", "count=0", error="positive")
    clip = out / "clip.csv"
    cli("call", "record.start", f"path={clip}")
    cli("call", "replay.step", "count=128")
    state = cli("call", "record.stop")["resources"]
    assert state["record"]["written"] == 128 and not state["record"]["dropped"]
    assert samples(clip) == rows[512:640]
    assert state["wave"]["latest"] == list(map(float, rows[639]))
    assert state["wave"]["last"] == state["replay"]["cursor"] == 640
    after = capture("clip")
    w, h = before.size
    assert ImageChops.difference(before, after).crop((w//4, h//8, w*3//4, h//2)).getbbox()
    cli("call", "replay.play")
    time.sleep(.25)
    paused = cli("call", "replay.pause")["resources"]["replay"]
    assert 640 < paused["cursor"] < len(rows) and not paused["playing"]
    assert cli("status")["resources"]["replay"] == paused
    end = cli("call", "replay.step", f"count={len(rows)}")["resources"]
    assert end["wave"]["latest"] == list(map(float, rows[-1]))
    assert end["replay"]["cursor"] == len(rows)
    cli("call", "replay.play")
    cli("stop")


def check_bundle(entry: Path) -> None:
    stage = out / "stage"
    built = cli("bundle", entry, "--output", stage)
    assert set(built["resources"]) == {"csv_replay", "recorder", "waveform"}
    lock = tomllib.loads((stage / "corig.lock").read_text("utf8"))
    assert lock["resources"] == built["resources"]
    cli("bundle", entry, "--output", stage, error="new output directory")
    # Verify that a Python asset can hold a dependency outside the resource entry.
    dependent = out / "dependent"
    dependent.mkdir()
    (dependent / "resource.toml").write_text(
        'id = "trace_tools"\nversion = "1.0.0"\ndescription = "Replay tools"\n'
        'assets = ["sources.py"]\n', encoding="utf8")
    (dependent / "__init__.py").write_text("from .sources import Replay\n", encoding="utf8")
    (dependent / "sources.py").write_text(
        "from corig.resources.csv_replay import Replay\n", encoding="utf8")
    cli("install", dependent)
    cli("uninstall", "csv_replay", error="Required by trace_tools")
    cli("uninstall", "trace_tools")
    cli("uninstall", "csv_replay")
    assert not cli("search", "csv_replay")
    cli("run", package / "examples/main.py", "--hidden", error="No module named")
    # Use a fresh profile and a different location. Nothing from the installed copy remains.
    env["LOCALAPPDATA"] = str(out / "clean")
    moved = stage.rename(out / "bundle")
    result = cli("run", moved / "main.py", "--hidden")
    assert result["resources"]["wave"]["last"] == 512
    capture("relocated")
    cli("stop")
    assert not cli("list")
    bad = shutil.copytree(moved, out / "corrupted")
    (bad / "resources/csv_replay/trace.csv").write_bytes(b"truncated")
    cli("run", bad / "main.py", "--hidden", error="integrity check failed")


passed = False
try:
    entry = check_install()
    check_replay(entry)
    check_bundle(entry)
    passed = True
finally:
    if app:
        cli("stop")
    report = dict(passed=passed, package=str(package), events=events,
                  source_sha256=sha256((package / "trace.csv").read_bytes()).hexdigest())
    (out / "report.json").write_text(json.dumps(report, indent=2), encoding="utf8")
print("Resource installation and replay passed.")
