"""Verify candidate discovery, selection and evidence against the actual Windows kit."""
import json
import os
from pathlib import Path
import subprocess
import sys

from evidence import workspace

kit=Path(sys.argv[1]).resolve(strict=True)
out=workspace()
os.environ.update(CORIG_SCOPE=out.name,CORIG_DATA=str(out/"data"))
sys.path.insert(0,str(kit/"sdk"))
from corig import App,ui


def cli(*args):
    """Exercise the same entry point as the authoring skills."""
    p=subprocess.run([kit/"corig.exe",*args],cwd=out,capture_output=True,timeout=60)
    assert not p.returncode or (args[0]=="verify" and p.returncode==1 and json.loads(p.stdout)["verdict"]=="failed"),(args,p.stderr.decode("utf8","replace")[-800:])
    return json.loads(p.stdout)


names=cli("capabilities")["ui"]
rows=cli("describe",*names,"readuot","--guide")
assert rows[-1]["error"]=="unknown" and "readout" in rows[-1]["suggestions"]
for row in rows[:-1]:
    scope={}
    guide=row["guide"]
    # Official recipes may include optional exercise calls and their own show call;
    # never execute the final blocking app.run() inside the test process.
    if guide.endswith("app.run()\n"):
        guide=guide[:-len("app.run()\n")]
    exec(guide,scope)
    assert row["example"]
    if row["name"] not in {"status","columns","action","sync_state","window","place","receive_controls","receive_status","transmit_controls","plot"}:
        assert "item" in scope, row["name"]
        scope["app"].show(scope["item"])
assert cli("examples","readout")[0]["guide"]
print(len(names),"component guides executed")
app=App("Linked")
alarms=app.alarms(capacity=2)
assert alarms.update("A",True,"hot") and not alarms.update("A",True,"hot")
assert alarms.update("B",True,"cold") and alarms.update("A",False,"normal")
assert alarms.state()["active"]==["B"] and len(alarms.state()["rows"])==2
history=app.series(["a","b"])
for i in range(100):
    history.append(i,a=i,b=i*2)
selection=history.selection()
first=ui.plot(history,selection=selection,pixels=3)
second=ui.plot(history,selection=selection,name="second")
first.device.invoke("zoom",'{"start":10,"end":80}')
first.device.invoke("channels",'{"keys":["b"]}')
assert selection.stats()["b"]["count"]==71 and second.device.read()["linked"]==["b"]
assert second.device.read()["channels"]["b"][0][0]==10
selection.export(out/"raw.csv")
assert len((out/"raw.csv").read_text().splitlines())==72
for bad in ([],["c"]):
    try:selection.channels(bad)
    except ValueError:pass
    else:raise AssertionError(bad)
assert selection.keys==("b",)
entry=out/"Demo/main.py"
cli("new","Demo","--minimal","--profile","quick")
starter=cli("verify","Demo")
assert starter["verdict"]=="partial"
(out/"script.py").write_text('from corig import App; import json; print(json.dumps(App("Test").title))')
assert cli("python","script.py")=="Test"
example=(Path(__file__).resolve().parents[1]/"docs/USAGE.md").read_text("utf8").split("## Beta 9 候选版")[1].split("```python")[1].split("```")[0]
entry.write_text(example.replace("app.run()",'''from pathlib import Path
app.exercise("limit",("set","input","71"),("state","alarms.count",1),("file","output.csv","temp"))
Path(__file__).with_name("output.csv").write_text("temp")
app.run()'''),"utf8")
test=cli("verify","Demo","--exercise","limit","--output","proof")
assert test["verdict"]=="passed" and len(test["reports"][0]["steps"])==3,test
entry.write_text('''from corig import App,ui
app=App("Panels")
app.show(ui.custom(name="meter",html="""<output data-corig-id="ok">Live</output>
<script>corig.defer();setTimeout(()=>corig.ready(),60)</script>"""),ui.window("details",ui.value("Power")))
app.run()''',"utf8")
assert cli("verify","Demo")["verdict"]=="passed"
instance=cli("preview","Demo","--hidden")["app"]
try:
    second=cli("capture","--view","details","--app",instance,"--output","secondary.png")
    assert second["layoutVersion"]>0 and second["width"]>0
    for op in ("show","status","hide","close"):
        assert not cli("window",op,"details","--app",instance)["visible"]
finally:
    cli("stop","--app",instance)
entry.write_text(entry.read_text("utf8").replace("corig.defer();setTimeout(()=>corig.ready(),60)","throw Error('alarm')"),"utf8")
result=cli("verify","Demo")
assert result["verdict"]=="failed" and "panel_error" in str(result),result
print("Candidate SDK, script, starter, alarm, chart selection, panel readiness, file and window assertions passed.")


# The shell must not execute the next statement until the complete result is readable.
for shell in (["pwsh","-NoProfile","-Command",'& $env:KIT_EXE describe button --guide; echo "END $LASTEXITCODE"'],
              ["cmd","/d","/c","corig describe button --guide & echo END"]):
    result=subprocess.run(shell,cwd=out,env=dict(os.environ,KIT_EXE=str(kit/"corig.exe"),
        PATH=str(kit)+os.pathsep+os.environ["PATH"]),capture_output=True,timeout=20)
    first,last=result.stdout.splitlines()
    assert json.loads(first)[0]["name"]=="button" and last.strip().startswith(b"END"),result
assert "series.view" in cli("capabilities","--find","history")["runtime"]
assert "methods" in cli("describe","button","--interaction")[0]["interaction"]
assert "precision" in cli("describe","value","--style")[0]["style"]
assert "behavior" in cli("describe","custom","--behavior","--lifecycle")[0]
assert len(cli("verify","Demo","--scenario","bad,worse","--output","failed")["reports"])==2
assert len(json.loads((out/"failed/manifest.json").read_text("utf8")))==2
entry.write_text("def broken(:","utf8")
assert cli("verify","Demo","--output","syntax")["reports"][0]["stage"]=="static"
assert (out/"syntax/manifest.json").is_file()

# Exercise the same typed targets and deterministic demo clock as an application.
entry.write_text("""from corig import App,ui
from pathlib import Path
from sensor import Clock
app=App("Demo",theme_switch=False)
app.service("sensor",demo=Clock)
view=Path(__file__).parent/"ui"/"panel.html"
app.show(ui.select("Mode",["A","B"],name="mode"),ui.value("Tick",value=lambda:app.elapsed_ms))
app.exercise("tick",("advance",125),("wait_state","sensor.t",125,500),
             ("select","mode","B"),("value","mode","B"))
app.run()
""","utf8")
(entry.parent/"sensor.py").write_text("""class Clock:
    t=0
    def advance(self,ms):self.t+=ms
    def state(self):return {"t":self.t}
""")
assets=entry.parent/"ui"
assets.mkdir()
(assets/"panel.html").write_text('<link href="panel.css"><script src="panel.js"></script>')
for file in ("panel.css","panel.js"):(assets/file).write_text("/* a */")
res=cli("verify","Demo","--demo","--exercise","tick","--output","demo-proof")
assert res["verdict"]=="passed",res
assert not cli("verify","Demo","--evidence","demo-proof","--issues")["reports"]
for path in [assets/"panel.css",assets/"panel.js",entry.parent/"sensor.py"]:
    original=path.read_bytes()
    path.write_bytes(original+b"\n")
    assert cli("verify","Demo","--evidence","demo-proof")["verdict"]=="failed",path
    path.write_bytes(original)
(out/"demo-proof/0/000.png").write_bytes(b"changed")
assert cli("verify","Demo","--evidence","demo-proof")["verdict"]=="failed"
instance=cli("run","Demo","--demo","--hidden","--receipt","app.json")["app"]
try:
    assert json.loads((out/"app.json").read_bytes())["app"]==instance
    duplicate=subprocess.run([kit/"corig.exe","run","Demo","--demo","--hidden","--receipt","app.json"],cwd=out,capture_output=True,timeout=15)
    assert duplicate.returncode and len(cli("list"))==1
finally:
    cli("stop","--app",instance)
os.environ["CORIG_PREVIEW"]="1"
assert App("one").path(key="shared")!=App("two").path(key="shared")
os.environ.pop("CORIG_PREVIEW")

from corig.traffic import FrameLog,TerminalBuffer
terminal=TerminalBuffer(capacity=4)
raw="测".encode()
terminal.feed(raw[:1])
terminal.feed(raw[1:])
terminal.pause()
terminal.feed(b"1234")
assert terminal.state()["text"]=="测" and terminal.state()["received"]==7
terminal.pause(False)
assert terminal.state()["hex"]=="31 32 33 34"
bus=FrameLog(2)
for t in range(3):bus.append(t,"can:1",bytes([t]))
assert bus.state()["discarded"]==1 and bus.state()["rows"][0]["period"]==1
assert bus.replay(start=2)[0][-1]==bytes([2])
alarms.update("T",True,"high",timestamp=2)
alarms.update("T",False,"clear",timestamp=6)
assert alarms.history(key="T",active=False)[0]["duration"]==4
assert history.view(labels={"a":"Speed"},colors={"a":"#123456"}).device.read()["labels"]["a"]=="Speed"
calls=[]
grid=app.parameters(ui.number("V",name="v"),write=lambda values:calls.append(values) or ({} if len(calls)==1 else values))
grid.bind("A")
grid.edit("v",1)
try:grid.write()
except ValueError:pass
assert grid.failures
try:grid.retry_failed("B")
except ValueError:pass
else:raise AssertionError("target changed")
grid.retry_failed("A")
assert len(calls)==2 and grid.actual=={"v":1}
print("Shell order, receipt, failure evidence, dependencies, demo, typed controls, traffic and retry passed.")

entry.write_text("""from corig import App,ui
app=App("Duplicates")
app.show(ui.custom(name="actions",html='<button data-corig-id="a">A</button><button data-corig-id="a">B</button>'))
app.run()
""","utf8")
assert "duplicate_control" in str(cli("verify","Demo"))

# Replay inputs must be checked before changing the current row or playback state.
from threading import Event,Thread
from corig.replay import History,RecordingReplay
from lifecycle import exclusive
replay_dir=out/"replay-inputs"
replay_dir.mkdir()
selection.export(replay_dir/"rows.csv")
player=History(replay_dir)
player.load("rows.csv")
player.seek(1)
before_player=player.state()
for bad in (1.5,True,"1"):
    try:player.seek(bad)
    except (TypeError,ValueError):pass
    else:raise AssertionError(bad)
assert player.state()==before_player
recording=out/"replay-inputs.csv"
recording.write_text("frame,received_ns,ch1\n1,0,1.0\n2,10000000000,2.0\n",encoding="utf8")
source=RecordingReplay(str(recording))
source.step()
before_source=source.state()
for call in (lambda:source.seek(1.5),lambda:source.step(1.5)):
    try:call()
    except ValueError:pass
    else:raise AssertionError("Non-integer replay input accepted")
after_source=source.state()
assert after_source["cursor"]==before_source["cursor"] and not after_source["playing"]
source.close()

# A partial demo-service advance must not be repeated by a retry.
class Stepper:
    def __init__(self):self.total=0;self.fail=False
    def advance(self,ms):
        if self.fail:raise ValueError("offline")
        self.total+=ms
    def state(self):return {"total":self.total}
first,second=Stepper(),Stepper()
clock=App("Clock")
clock.mode="demo"
clock.service("first",first)
clock.service("second",second)
second.fail=True
try:clock.advance(10)
except ValueError:pass
else:raise AssertionError("Service failure not propagated")
assert first.total==10 and clock.elapsed_ms==0
second.fail=False
try:clock.advance(10)
except RuntimeError as error:assert "second" in str(error)
else:raise AssertionError("Partial advance did not abort the clock")
assert first.total==10 and clock.elapsed_ms==0
solo,follower=Stepper(),Stepper()
retry=App("Retry")
retry.mode="demo"
retry.service("solo",solo)
retry.service("follower",follower)
solo.fail=True
try:retry.advance(5)
except ValueError:pass
else:raise AssertionError("Service failure not propagated")
solo.fail=False
retry.advance(5)
assert solo.total==follower.total==5 and retry.elapsed_ms==5

# A failing simulated callback may have observable side effects.
def failed_tick():
    raise ValueError("tick")
tick_clock=App("Ticks")
tick_clock.mode="demo"
tick_clock.every(.01,failed_tick,simulated=True).start()
try:tick_clock.advance(10)
except ValueError as error:assert str(error)=="tick"
else:raise AssertionError("Expected callback failure")
try:tick_clock.advance(10)
except RuntimeError as error:assert "10 ms" in str(error)
else:raise AssertionError("Unexpected clock recovery")

# Lifecycle locks wait for concurrent users.
entered,attempted,acquired=Event(),Event(),Event()
release=Event()
errors=[]
lock_target=out/"exclusive-target"
def hold_lock():
    try:
        with exclusive(lock_target):
            entered.set()
            release.wait(2)
    except Exception as error:errors.append(error)
def contend_lock():
    entered.wait(2)
    attempted.set()
    try:
        with exclusive(lock_target):acquired.set()
    except Exception as error:errors.append(error)
holder=Thread(target=hold_lock)
contender=Thread(target=contend_lock)
holder.start()
contender.start()
assert entered.wait(2) and attempted.wait(2)
assert not acquired.wait(.15)
release.set()
holder.join(2)
contender.join(2)
assert acquired.is_set() and not errors,errors
print("Replay input atomicity, partial clock abort and lock contention passed.")
