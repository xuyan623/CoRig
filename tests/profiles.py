"""Exercise installed policies, review reuse and isolated storage with actual entry points."""
import json
import os
from pathlib import Path
import subprocess
import sys
import tempfile
import time
from zipfile import ZipFile

ROOT=Path(__file__).resolve().parents[1]
sys.path.insert(0,str(ROOT/"sdk"))
from corig import ui


def call(*args):
    p=subprocess.run([exe,*args],capture_output=True,env=env,timeout=100)
    assert not p.returncode,(args,p.stderr.decode(errors="replace"))
    return json.loads(p.stdout)


def states():
    """Synchronization never invokes actions or publishes a partially invalid batch."""
    control=ui.switch("Gate",enabled=False)
    number=ui.number("Speed",min=0,max=10)
    changes=[]
    control.on_change(changes.append)
    try: control.set_value(True)
    except ValueError: pass
    else: raise AssertionError("Gate bypassed")
    control.set_state(True)
    assert control.value and not changes
    try: ui.sync_state((control,False),(number,21))
    except ValueError: pass
    else: raise AssertionError("Out of bounds value")
    assert control.value and not changes


def exercise(work):
    assert call("profile","default")==dict(default="quick")
    folder=work/"测试 工程"
    call("new",folder)
    assert {f.name for f in folder.iterdir()}=={"main.py",folder.name+".exe"}
    assert call("ui","review",folder,"--quick")["pages"]==1
    assert call("ui","review",folder,"--changed")["ok"]
    assert call("ui","review",folder,"--changed")["reused"]
    call("enhance",folder,"--locale","zh-CN","--locale","en-US","--theme-switch")
    assert not call("ui","review",folder,"--changed").get("reused")
    assert call("profile","create","robotics","--from","tool","--set","readme=false")["theme"]=="dark"
    call("profile","default","robotics")
    assert call("profile","resolve","--set","theme=graphite")["theme"]=="graphite"
    assert call("profile","resolve","quick")["profile"]=="quick"
    assert call("skill","expose","robotics")["status"]=="current"
    assert len(call("skill","update")["branches"])==8
    assert call("suggest","串口 曲线")
    app=call("launcher","--hidden")["app"]
    try:
        for kind in ("creation","storage"):
            call("call","choose","kind="+kind,"--app",app)
            time.sleep(1)
            call("capture","--app",app,"--output",work/(kind+".png"))
            assert not call("inspect","--app",app)["display_errors"]
    finally:
        call("stop","--app",app)
    before=Path(call("storage","status")["data"])
    assert before==exe.parent/"data"
    target=before/"recordings/sample.csv"
    target.parent.mkdir(exist_ok=True)
    target.write_text("1")
    new=work/"migrated"
    call("storage","migrate","--data",new)
    assert call("profile","default")["default"]=="robotics"
    call("storage","clean","--cache")
    assert target.read_text()==(new/"recordings/sample.csv").read_text()
    assert not (folder/".git").exists()
    print("Profiles, explicit branches, offline UI, state gates and portable data migration passed")


if __name__=="__main__":
    states()
    with tempfile.TemporaryDirectory(dir=ROOT/"build/tmp") as folder:
        work=Path(folder)
        env=dict(os.environ,LOCALAPPDATA=str(work/"local"),USERPROFILE=str(work))
        (work/"local").mkdir()
        with ZipFile(next((ROOT/"dist").glob("CoRig-1*-x64.zip"))) as kit:
            kit.extractall(work)
        exe=work/"CoRig/corig.exe"
        exercise(work)
