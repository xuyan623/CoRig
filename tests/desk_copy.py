"""Opt-in offline check. Copy only the Python project and never launch the original."""
import hashlib
import json
import os
from pathlib import Path
import shutil
import subprocess
import sys
from evidence import workspace

out=workspace()
exe=Path(sys.argv[1]).resolve()
src=Path(sys.argv[2]).resolve(strict=True)
project=out/"desk"
def signature():
    return {p.relative_to(src).as_posix():hashlib.sha256(p.read_bytes()).hexdigest()
            for p in src.rglob("*") if p.is_file() and not p.is_symlink()}
before=signature()
shutil.copytree(src/"src",project/"src",ignore=shutil.ignore_patterns("__pycache__"))
shutil.copyfile(src/"corig.toml",project/"corig.toml")
shutil.copyfile(src/"main.py",project/"main.py")
def cli(*args):
    p=subprocess.run([exe,*args],cwd=project,capture_output=True,timeout=55,
        env=dict(os.environ,LOCALAPPDATA=str(out/"local"),USERPROFILE=str(out/"user")))
    assert not p.returncode,p.stderr.decode(errors="replace")
    return json.loads(p.stdout)
migrated=out/"migrated"
preview=cli("migrate","preview",project)
result=cli("migrate","apply",project,"--output",migrated)
assert preview["changes"] and result["checked"]=="static"
# Reproduce the original defect without baking project-specific rewrites into CoRig.
entry=migrated/"main.py"
source=entry.read_text("utf8")
assert "visible=lambda: _ui_mounted() or " in source
entry.write_text(source.replace("visible=lambda: _ui_mounted() or ","visible=lambda: "),"utf8")
project=migrated
app=cli("run",project,"--hidden")["app"]
try:
    def tree():
        return {c["id"]:c for c in cli("ui","tree","--app",app,"--size","1700x1050")["controls"]}
    initial=tree()
    assert "tabScope" in initial and "comboBoxCh1" not in initial
    for target in ("tabScope","tab_motion","tabParams","tabScope","tab_velocity","tabParams"):
        cli("ui","click",target,"--app",app)
        controls=tree()
        channels=[c for k,c in controls.items() if k.startswith("comboBoxCh")]
        print(target,len(controls),len(channels),flush=True)
        if target=="tabScope":
            assert len(channels)==8 and all(c["locked"] for c in channels)
            assert "pushButtonReadPara" not in controls
        if target=="tabParams":
            assert not channels and "pushButtonReadPara" in controls
        if target in ("tab_motion","tab_velocity"):
            assert ("pushButtonCfgSingle" in controls)==(target=="tab_motion")
        if target in ("tab_motion","tabParams") and not (out/(target+".png")).exists():
            assert not cli("capture","--app",app,"--output",out/(target+".png"))["shows"]
    for key in ("native.tx_frames","native.rx_frames","native.serial_open"):
        assert not cli("status",key,"--app",app)[key]
finally:
    cli("stop","--app",app)
    assert before==signature()
    print("Original verified",len(before),"files")
