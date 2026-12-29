"""Run real development EXEs from foreign working directories, with isolated user data."""
from hashlib import sha256
import json
import os
from pathlib import Path
import shutil
import subprocess
import sys

import win32api
from evidence import workspace

work = workspace()
kit = Path(sys.argv[1]).resolve(strict=True)
assert kit.is_relative_to(work.parent) and (kit/"corig.exe").is_file()
env = {k:v for k,v in os.environ.items() if not k.upper().startswith("CORIG_")}
env.update(CORIG_DATA=str(work/"data"), CORIG_SCOPE=work.name, USERPROFILE=str(work/"user"),
           LOCALAPPDATA=str(work/"local"), PATH=os.environ["SystemRoot"]+"/System32")
os.environ["CORIG_DATA"] = env["CORIG_DATA"]
sys.path.insert(0, str(Path(__file__).resolve().parents[1]/"tools"))
from workspace import inspect_exe


def invoke(*args, binary=kit/"corig.exe", error=""):
    result = subprocess.run([binary,*args], env=env, cwd=work, timeout=50, capture_output=True)
    details = result.stderr.decode("utf8", "replace")
    if error:
        assert result.returncode and error in details, (binary, result.returncode, details)
        return
    assert result.returncode == 0, (binary, details)
    return json.loads(result.stdout)


def launch(binary, expected):
    """Only stop the exact instance returned by the launcher."""
    start = invoke("--hidden", binary=binary)
    try:
        assert (binary.parent/"logs"/(start["app"]+".log")).is_file()
        if expected:
            result = (binary.parent/"data/result.txt").read_text("utf8")
            assert result == expected+"|"+str(binary.parent), result
        return start["app"]
    finally:
        invoke("stop", "--app", start["app"])


project = work/"测量 & Lab"
made = invoke("new", project, "--minimal")
launcher = Path(made["launcher"])
assert launcher == project/(project.name+".exe")
assert set(project.iterdir()) == {launcher,project/"main.py"}
assert launcher.stat().st_size < 1024*1024
icon = inspect_exe(launcher)
assert icon != inspect_exe(kit/"corig.exe")
digest = sha256(launcher.read_bytes()).hexdigest()
first = launch(launcher, "")
moved = work/"移动后 01"
assert project.resolve() == work/"测量 & Lab" and not moved.exists()
project.rename(moved)
launcher = moved/launcher.name
script = moved/"main.py"
original = script.read_text("utf8")
ids = [first]
for value in ("updated", "again"):
    write = f'(app.path()/"result.txt").write_text("{value}|"+str(__import__("pathlib").Path.cwd()),"utf8")'
    script.write_text(original.replace("app.run()",write+"\napp.run()"), "utf8")
    ids.append(launch(launcher, value))
assert len(set(ids)) == 3 and not project.exists() and sha256(launcher.read_bytes()).hexdigest() == digest
(moved/"corig.toml").write_text('[corig]\nruntime="1.0.0-beta.1"\n',"utf8")
invoke("--hidden", binary=launcher, error="1.0.0-beta.1")

# Respect explicit entry, custom metadata and icon. Do not overwrite an existing EXE.
custom = work/"custom"
custom.mkdir()
(custom/"entry.py").write_text(original,"utf8")
(custom/"corig.toml").write_text('[app]\nname="示波 A"\nversion="2.3.4"\nentry="entry.py"\n',"utf8")
invoke("enhance",custom,"--launcher","--icon",kit/"examples/signal_desk/icons/trace.svg")
branded = custom/"示波 A.exe"
assert inspect_exe(branded) != icon
for field, value in (("ProductName","示波 A"),("ProductVersion","2.3.4")):
    assert win32api.GetFileVersionInfo(str(branded),r"\StringFileInfo\040904B0"+chr(92)+field) == value
before = branded.read_bytes()
invoke("enhance",custom,"--launcher",error="Preserving existing launcher")
assert branded.read_bytes() == before
launch(branded, "")
conflict = work/"existing"
conflict.mkdir()
(conflict/"existing.exe").write_bytes(b"keep")
invoke("new",conflict,"--init-existing",error="existing.exe")
assert [p.name for p in conflict.iterdir()] == ["existing.exe"] and (conflict/"existing.exe").read_bytes() == b"keep"
assert not invoke("new",work/"plain","--set","launcher=false")["launcher"]
both = invoke("new",work/"both","--set","launcher=true","--set","shortcut=true")
assert {Path(p).suffix for p in both["created"]} == {".lnk", ".exe"}

# Remove only the binding to a disposable kit by moving that copy, not the actual tested toolkit.
local = work/"local kit"
shutil.copytree(kit,local)
missing = invoke("new", work/"missing", binary=local/"corig.exe")
assert local.resolve() == work/"local kit" and not (work/"relocated").exists()
local.rename(work/"relocated")
invoke("--hidden",binary=missing["launcher"],error="Install or repair CoRig")
report = dict(instances=ids, bytes=launcher.stat().st_size, executable=digest, name=branded.name,
              checks=["move","restart","cwd","custom-entry","branding","conflict","opt-out","both","version","missing-host"])
(work/"launch.json").write_text(json.dumps(report, ensure_ascii=False, indent=2),"utf8")
print("Project EXE passed:",report["checks"])
