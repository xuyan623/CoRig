"""Verify real, isolated ZIP and editable transfers using only the user-facing Windows CLI."""
from hashlib import file_digest
import json
import os
from pathlib import Path
import shutil
import subprocess
import sys
import time
from zipfile import ZipFile

from evidence import workspace

work = workspace()
kit = Path(sys.argv[1]).resolve(strict=True)
exe = kit/"corig.exe"
assert kit.is_relative_to(work.parent) and exe.is_file()
env = {k:v for k,v in os.environ.items() if not k.upper().startswith(("CORIG_", "PYTHON"))}
env.update(CORIG_DATA=str(work/"tool"), CORIG_SCOPE=work.name, USERPROFILE=str(work/"user"),
           LOCALAPPDATA=str(work/"local"), PATH=os.environ["SystemRoot"]+"/System32", TRANSFER_PRIVATE="fixture")


def cli(*args, binary=exe, fail=""):
    result = subprocess.run([binary,*args], env=env, cwd=work, capture_output=True, timeout=120)
    message = result.stderr.decode("utf8", "replace")
    if fail:
        assert result.returncode and fail in message, (args, message)
        return
    assert not result.returncode, (args, message, result.stdout[:500])
    return json.loads(result.stdout)


def run(root, value, binary=exe):
    """Launch without any tool or Python on PATH and validate a real numeric output."""
    args = ["run", root, "--hidden"] if binary == exe else ["--hidden"]
    app = cli(*args,binary=binary)["app"]
    try:
        assert (root/"data/result.txt").read_text("ascii") == str(value)
    finally:
        cli("stop", "--app", app, binary=binary)


project = work/"仪表 & 01"
cli("new",project,"--minimal")
entry = project/"main.py"
entry.write_text('''
from pathlib import Path
import os
from corig import App, ui
from corig.resources.recorder import Recorder
app = App("Calibration")
if app.mode != "live" and os.getenv("TRANSFER_PRIVATE"):
    raise RuntimeError("Preview inherited a private variable")
factor = int(Path(__file__).with_name("assets").joinpath("factor.txt").read_text("ascii"))
result = app.path()/"result.txt"
result.write_text(str(factor*7), "ascii")
app.show(ui.value("Result", value=factor*7))
app.run()
''' , "utf8")
manifest = project/"corig.toml"
spec = '[app]\nname="校准 A"\n[storage]\nlogs="assets/generated"\n[build]\ninclude=["defaults"]\n'
manifest.write_text(spec, "utf8")
assets = project/"assets"
assets.mkdir()
(assets/"factor.txt").write_text("6", "ascii")
(project/"defaults").mkdir()
(project/"defaults/preset.json").write_text("{}", "ascii")
private = ("data/recordings/old.csv", "config/local.ini", ".cache/temp/a", "dist/prior.zip",
           "assets/generated/users.csv", "assets/.env", "assets/private.pem", "assets/keys/prod.json",
           "assets/settings.local.toml", "assets/old.zip", "assets/old.exe", "defaults/client.key", "assets/legacy.lnk")
for name in private:
    path = project/name
    path.parent.mkdir(parents=True,exist_ok=True)
    path.write_bytes(b"DO_NOT_SHIP")
run(project,42)
for setting in ('token=123456', 'credentials={id="fixture"}', 'client_secret="not-real"', 'apiKey="fixture"', 'dir="%LOCALAPPDATA%/fake"', 'dir="D:/private"'):
    manifest.write_text(spec+"[device]\n"+setting+"\n","utf8")
    cli("export", project, fail="before delivery")
manifest.write_text(spec.replace("defaults", "data"),"utf8")
cli("export",project,fail="private application data")
manifest.write_text(spec,"utf8")
assert not (project/"dist/校准 A-project").exists()
cli("share",project,"--output",work/"wrong.txt",fail=".zip")
custom = work/"单独输出"
fresh = cli("export",project,"--output",custom/"edit")
assert Path(fresh["output"]) == custom/"edit" and Path(fresh["entry"]).read_bytes()==entry.read_bytes()
standalone = cli("share",project,"--output",custom/"ready.zip")
assert Path(standalone["zip"]) == custom/"ready.zip" and standalone["checks"]["launch"]=="not_run"
assert set(custom.iterdir()) == {custom/"edit",custom/"ready.zip"}
cli("share",project,"--output",custom/"ready.zip",fail="new delivery destination")
with (custom/"ready.zip").open("rb") as stream:
    assert file_digest(stream,"sha256").hexdigest()==standalone["sha256"]
exported = cli("export",project)
source = Path(exported["output"])
assert source == project/"dist/校准 A-project" and Path(exported["entry"]) == source/"main.py"
assert (source/"corig.source.lock").exists() and not (source/"corig.lock").exists()
assert (source/"resources/recorder/resource.toml").exists() and not (source/"runtime").exists()
assert not list(source.glob("*.exe")) and not any((source/k).exists() for k in private)
assert exported["checks"]["launch"] == exported["checks"]["business"] == "not_run"
cli("export",project,fail="new delivery destination")
editable = work/"继续编辑"
shutil.copytree(source, editable)
(editable/"assets/factor.txt").write_text("9", "ascii")
run(editable,63)
shared = cli("share",project,"--verify")
archive = Path(shared["zip"])
assert archive == project/"dist/校准 A.zip" and shared["executable"] == "校准 A/校准 A.exe"
assert shared["checks"] == dict(dependencies="passed",archive="passed",launch="isolated-preview",business="not_run")
assert not (archive.parent/"校准 A").exists() and archive.stat().st_size == shared["bytes"]
cli("share",project,fail="new delivery destination")
with archive.open("rb") as f:
    assert file_digest(f,"sha256").hexdigest() == shared["sha256"]
with ZipFile(archive) as package:
    assert package.testzip() is None
    files = set(package.namelist())
    for item in ("README.txt", "LICENSE", "THIRD_PARTY_NOTICES.md", "runtime/python.exe", "app/corig.lock",
                 "app/defaults/preset.json", "app/assets/factor.txt", "app/resources/recorder/resource.toml"):
        assert "校准 A/"+item in files, item
    assert not any("校准 A/app/"+name in files for name in private)
    assert not any(b"DO_NOT_SHIP" in package.read(n) for n in files if n.startswith("校准 A/app/"))
    package.extractall(work/"另一目录")
root = work/"另一目录/校准 A"
run(root,42, root/"校准 A.exe")
assert not (root/"app/data/result.txt").exists() and (project/"data/result.txt").read_text("ascii")=="42"
assert all((project/name).read_bytes()==b"DO_NOT_SHIP" for name in private)

# Use the same action exposed by the hidden launcher; no real folder dialogs or clipboard writes.
history = work/"tool/config/projects.toml"
history.write_text("[[projects]]\npath="+json.dumps(str(editable),ensure_ascii=False)+"\nfavorite=true\n", "utf8")
launcher = cli("launcher","--hidden")["app"]
try:
    cli("call", "choose", "kind=export", "target="+str(editable), "--app", launcher)
    marker = editable/"dist/校准 A-project/corig.source.lock"
    until = time.monotonic()+18
    while not marker.is_file() and time.monotonic()<until:
        time.sleep(.1)
    assert marker.is_file(), cli("inspect","--app",launcher)
    # A trial marker is written only by the trusted fixture in the extracted offline preview.
    proof = work/"trial-confirmed.txt"
    edited = editable/"main.py"
    code = edited.read_text("utf8").replace("app.run()",
        f'if app.mode == "preview": Path({str(proof)!r}).write_text(str(factor*7), "ascii")\napp.run()')
    edited.write_text(code,"utf8")
    def choose_and_wait(kind, path):
        deadline = time.monotonic()+45
        while True:
            try:
                cli("call", "choose", "kind="+kind, "target="+str(editable), "--app", launcher)
                break
            except AssertionError as error:
                if "busy" not in str(error) or time.monotonic()>=deadline: raise
                time.sleep(.1)
        while not path.is_file() and time.monotonic()<deadline:
            time.sleep(.1)
        assert path.is_file(), (kind,cli("inspect","--app",launcher))
    choose_and_wait("share", editable/"dist/校准 A.zip")
    assert not proof.exists(), "Share must not implicitly execute the project"
    choose_and_wait("delivery_try", proof)
    assert proof.read_text("ascii") == "63"
    cli("capture", "--output", work/"launcher.png", "--app", launcher)
finally:
    cli("stop", "--app", launcher)
report = dict(share=shared, explicit=standalone, export=exported, launcher=["export","share","delivery_try"], private=len(private), edited=63, moved=42)
(work/"transfer.json").write_text(json.dumps(report, ensure_ascii=False, indent=2),"utf8")
print("Transfer passed: isolated preview, moved ZIP=42, editable=63, private paths excluded, launcher export")
