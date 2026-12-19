"""Opt-in testing of the reviewed offline workbench. Never run the original entry."""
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
kit=exe.parent if (exe.parent/"sdk").exists() else Path(__file__).resolve().parents[1]
project=out/"desk"
env=dict(os.environ,LOCALAPPDATA=str(out/"local"),USERPROFILE=str(out/"user"),CORIG_DATA=str(out/"data"),
         PYTHONPATH=str(kit/"sdk"))


def signature():
    return {p.relative_to(src).as_posix():hashlib.sha256(p.read_bytes()).hexdigest()
            for p in src.rglob("*") if p.is_file() and not p.is_symlink()}


def cli(*args):
    p=subprocess.run([exe,*args],cwd=project,capture_output=True,timeout=360,env=env)
    assert not p.returncode,p.stderr.decode(errors="replace")[-1000:]
    report=json.loads(p.stdout)
    assert report["ok"],str(report)[:1500]
    return report


before=signature()
try:
    for folder in ("src","tests","locales"):
        shutil.copytree(src/folder,project/folder,ignore=shutil.ignore_patterns("__pycache__"))
    shutil.copyfile(src/"main.py",project/"main.py")
    version=(kit/"VERSION").read_text().strip()
    shutil.copyfile(src/"corig.toml",project/"corig.toml")
    for module in (project/"src").rglob("*.py"):
        code=module.read_text("utf8")
        if "self.grid.transaction = None" in code:
            module.write_text(code.replace("self.grid.transaction = None","self.grid.cancel()"),"utf8")
    subprocess.run([sys.executable,"-B","-m","unittest","discover","-s","tests"],check=True,
                   cwd=project,env=env,timeout=200)
    project.joinpath("corig.toml").write_text((src/"corig.toml").read_text("utf8").replace(
        'runtime = "1.0.0-beta.6"',f'runtime = "{version}"'),"utf8")
    cli("check",".","--portable")
    cli("check",".","--runtime")
    print("Source and runtime checks passed",flush=True)
    full=cli("verify",".","--full","--responsive","--output",out/"matrix")["reports"][0]
    assert full["pages"]==26
    print("Matrix",full["pages"],full.get("advice"),flush=True)
    shutil.copyfile(out/"matrix/0/000.png",out/"workspace.png")
    names="running debug parameters maintenance en light connected fault multi mode_motion mode_velocity mode_interpolated mode_current mode_position"
    for name in names.split():
        r=cli("verify",".","--scenario",name,"--size","1480x920","--output",out/name)
        shutil.copyfile(out/name/"0/000.png",out/(name+".png"))
        print(name,r["reports"][0]["pages"],flush=True)
    for name,total in [("workspace_roundtrip",13),("mode_view_only",23),("disconnected_stop",4),("multi_lock",4)]:
        steps=cli("verify",".","--exercise",name,*(["--scenario","multi"] if name=="multi_lock" else []))["reports"][0]["steps"]
        assert len(steps)==total,(name,len(steps),total)
        print(name,total,flush=True)
finally:
    assert before==signature()
    print("Original unchanged",len(before),"files")
