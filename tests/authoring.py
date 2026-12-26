"""Exercise the Beta 2 public authoring surface against real hidden WebViews."""
from pathlib import Path
import os
import subprocess
import sys
import threading
import time
import json
from evidence import workspace

out = workspace()
kit = Path(sys.argv[1]).resolve()
exe = kit if kit.is_file() else kit/"corig.exe"
env = dict(os.environ, LOCALAPPDATA=str(out/"profile"))


def cli(*args, fail=""):
    result = subprocess.run([exe,*args],env=env,capture_output=True,timeout=160)
    if fail:
        assert result.returncode and fail in result.stderr.decode(), result
        return
    payload=json.loads(result.stdout)
    expected=1 if args[0] in ("check","verify") and payload.get("ok") is False else 0
    assert result.returncode==expected,result.stderr.decode()
    return payload


assert cli("doctor")["ok"]
bad=out/"invalid.py"
bad.write_text("from corig.resources.curves import Curves\nwave=Curves(source,line_width=2)","utf8")
assert not cli("check",bad)["ok"]
assert "stream_api" in cli("inspect","curves","--api")
csv = out/"input.csv"
csv.write_text("0\n1\n-1\n")
for layout in ("workbench","analysis","instrument","monitor","experiment","workspace","tuning","acquisition","calibration","maintenance"):
    folder=out/layout
    cli("new",folder,"--layout",layout)
    assert cli("check",folder,"--portable")["ok"]
    result=cli("ui","review",folder,"--size","1010x623","--replay",csv,"--output",out/(layout+"-review"))
    assert result["ok"],result

project=out/"test.py"
project.write_text('''from corig import App,ui
from corig.resources.curves import Curves
from corig.streams import SampleStream,Samples
import time
app=App("Review")
lock=ui.switch("Lock",name="lock")
gain=ui.number("Gain",name="gain",enabled=lambda:not lock.value,disabled_reason="Busy")
@gain.on_change
def validate(value):
    if value==13:
        raise ValueError("Rejected")
bank=ui.Parameters(gain,apply=lambda values:values)
class History:
    def state(self):
        return {"rows":[{"v":0},{"v":1}],"events":["Link closed","Idle"]}
    def close(self):
        self.state_before_close=self.state()
history=History()
app.add("history",history)
data=SampleStream(2)
wave=Curves(data,names=["pos","temp"])
data.publish(Samples(1,time.monotonic_ns(),tuple((i/100,30+i/10) for i in range(100))))
app.show(ui.workbench(sidebar={"Tune":ui.column(lock,ui.parameters(bank)),
                               "Data":ui.column(ui.level(gain,"value","Level",maximum=100),
                               ui.progress(gain,"value","Progress"),
                               ui.table(history,"rows",{"v":"Sample"}),
                               ui.events(history,"events"))},
                      workspace=ui.scope(wave,units=["rad","C"]),
                      status=[ui.readout(wave,"received","Samples")]))
app.run()
''',"utf8")
app=cli("run",project,"--hidden")["app"]
try:
    def edit(*args,fail=""):
        return cli("ui",*args,"--app",app,fail=fail)
    def status(key):
        return cli("status",key,"--app",app)[key]
    edit("set","gain","12")
    assert status("gain.value")==12
    edit("set","gain","13",fail="Rejected")
    assert status("gain.value")==12
    edit("set","lock","true")
    edit("set","gain","4",fail="locked")
    cli("call","gain.set_value","value=5","--app",app,fail="Busy")
    edit("set","lock","false")
    edit("click","parameters.apply")
    assert status("parameters.phase")=="confirmed"
    cli("call","wave.end_session","history=hold","--app",app)
    assert status("wave.stale") and status("wave.displayed")==100
    cli("call","wave.begin_session","name=new","--app",app)
    assert not status("wave.stale") and status("wave.displayed")==0
    edit("select","Data")
    assert any(t["label"]=="Data" and t["active"] for t in edit("tree")["tabs"])
finally:
    cli("stop","--app",app)
preview=cli("preview",project,"--hidden")["app"]
try:
    cli("call","gain.set_value","value=15","--app",preview,fail="Preview")
finally:
    cli("stop","--app",preview)
report=cli("ui","review",project,"--matrix","standard","--output",out/"matrix")
print(report)
assert report["pages"]==40 and report["ok"]

# Deterministic multi-case reuse reruns only invalidated cases; declarations never render.
marker=out/"declaration-ran.txt"
entry=out/"reuse"/"main.py"
entry.parent.mkdir()
entry.write_text(f'''from pathlib import Path
Path({str(marker)!r}).write_text("ran")
from corig import App,ui
app=App("Reuse")
show=ui.switch("Edit",name="edit")
gain=ui.number("Gain",name="gain",visible=lambda:show.value)
app.show(ui.section("Output",show,gain,appearance="outlined"))
@app.scenario("sample")
def sample():
    pass
app.exercise("first",("hidden","gain"),("set","edit","true"),("visible","gain"),("set","edit","false"),("hidden","gain"))
app.exercise("second",("hidden","gain"),("set","edit","true"),("visible","gain"))
app.run()
''',"utf8")
(entry.parent/"corig.toml").write_text("[verification]\ndeterministic = true\n","utf8")
declared=cli("verify",entry,"--declarations")
assert declared["ok"] and declared["rendered"] is False and not marker.exists()
assert declared["declarations"]=={"scenarios":["sample"],"exercises":{"first":{"advance":False},"second":{"advance":False}}}
cli("verify",entry,"--declarations","--exercise","first",fail="--declarations alone")
registered=cli("verify",entry,"--exercise","first","--registered")
assert registered["executed"]==1 and registered["reports"][0]["registered"]["exercises"]=={
    "first":{"advance":False},"second":{"advance":False}}
assert registered["reports"][0]["registered"]["scenarios"]==["sample"]
checks=("verify",entry,"--exercise","first","--exercise","second")
full=cli(*checks)
assert full["executed"]==2 and not full["reused"] and full["reused_reports"]==0
assert [r["exercise"] for r in full["reports"]]==["first","second"] and full["verdict"]=="passed"
entry.write_text(entry.read_text("utf8").replace(
    'app.exercise("second",("hidden","gain"),("set","edit","true"),("visible","gain"))',
    'app.exercise("second",("hidden","gain"),("set","edit","true"),("visible","gain"),("set","edit","false"),("hidden","gain"))'),"utf8")
partial=cli(*checks)
assert partial["executed"]==1 and partial["reused"] and partial["reused_reports"]==1 and partial["verdict"]=="passed"
assert [r["exercise"] for r in partial["reports"]]==["first","second"]
assert all(r["source_sha256"]==partial["source_sha256"] for r in partial["reports"])
manifest=json.loads((Path(partial["evidence"])/"manifest.json").read_text("utf8"))
assert len(manifest)==2 and all(r["dependencies"] and r["impact_facts"] for r in manifest)
for index in (0,1):
    assert (Path(partial["evidence"])/str(index)/"000.png").is_file()
again=cli(*checks)
assert again["executed"]==0 and again["reused"] and again["reused_reports"]==2
assert again["evidence"]==partial["evidence"]
entry.write_text(entry.read_text("utf8").replace("app.run()","unused = 1\napp.run()"),"utf8")
marker.unlink(missing_ok=True)
# Per-case invalidation paths and rerun layers belong to the full receipt.
impact=cli("verify",entry,"--evidence","latest","--impact","--details")
assert impact["executed"]==0 and impact["reused"] is False and impact["reused_reports"]==0
assert impact["verdict"]=="partial" and not marker.exists()
for row in impact["reports"]:
    assert row["changed"]==["main.py"] and row["layers"]["visual"]=="invalidated"
    assert "visual" in row["rerun"] and "layout" in row["rerun"]
plain=cli("verify",entry,"--evidence","latest")
assert plain["verdict"]=="failed" and plain["reports"][0]["stage"]=="evidence"
rerun=cli(*checks)
assert rerun["executed"]==2 and not rerun["reused"] and rerun["reused_reports"]==0 and rerun["verdict"]=="passed"
assert marker.is_file()

# Evidence locking and early-failure invalidation use the SDK modules behind the CLI.
sys.path.insert(0,str(kit/"sdk" if (kit/"sdk").is_dir() else Path(__file__).resolve().parents[1]/"sdk"))
os.environ["CORIG_DATA"]=str(out/"sdk-data")
from verification import store
from verification.evidence import load_evidence, evidence_hash

early=out/"early-evidence"
early.mkdir()
(early/"manifest.json").write_text(json.dumps([
    dict(ok=False,stage="static",steps=[],verdict="failed",coverage="partial",pages=0,failed=1,
         examples=[dict(error="syntax")],unverified=["static"],context_sha256="ctx",source_sha256="old",
         layers={key:("failed" if key=="static" else "uncovered") for key in
                 ("static","business","layout","visual","interaction","data","delivery")}),
    dict(ok=True,stage="render",steps=[],verdict="passed",coverage="declared",pages=0,failed=0,
         examples=[],unverified=[],context_sha256="ctx",source_sha256="old",
         layers=dict(static="verified",business="asserted",layout="inspected",visual="captured",
                     interaction="executed",data="uncovered",delivery="not_applicable")),
]),"utf8")
failed,passed=load_evidence(early,"new","ctx",({"main.py":"a"*64},dict(config=None,entry=None,code=None,cases={})))
assert failed["verdict"]=="failed" and failed["layers"]["static"]=="failed" and failed["rerun"]==["static"]
assert "main.py" in failed["changed"]
assert passed["verdict"]=="partial" and passed["layers"]["business"]=="invalidated" and "business" in passed["rerun"]

root=out/"locked-store"
root.mkdir()
source=store.reserve(root,"scope")
(source/"0").mkdir()
for name,data in (("report.json",b"[]"),("index.html",b"<html>"),("000.png",b"png")):
    (source/"0"/name).write_bytes(data)
valid=dict(ok=True,stage="render",steps=[],verdict="passed",coverage="declared",pages=1,failed=0,
           examples=[],unverified=[],context_sha256="ctx",source_sha256="digest",
           files_sha256=evidence_hash(source/"0",1))
store.publish(root,source,[valid])
assert store.reusable(root,"scope","digest","ctx")[0]==source
export_target=out/"locked-export"
flags={}
errors=[]
ready=threading.Barrier(4)
def runner(name,callback):
    ready.wait()
    try:
        callback()
    except Exception as error:
        errors.append((name,error))
    finally:
        flags[name]=True
def read_snapshot():
    assert store.reusable(root,"scope","digest","ctx")[0]==source
def publish_snapshot():
    store.publish(root,store.reserve(root,None),[dict(verdict="passed")])
def export_snapshot():
    store.export(source,export_target,[dict(valid)])
with store.locked(root):
    workers=[threading.Thread(target=runner,args=(name,callback),daemon=True) for name,callback in
             (("read",read_snapshot),("publish",publish_snapshot),("export",export_snapshot))]
    for worker in workers:
        worker.start()
    ready.wait()
    time.sleep(.15)
    assert not any(flags.values()),flags
for worker in workers:
    worker.join(5)
    assert not worker.is_alive()
assert not errors and all(flags.values()),errors
assert (export_target/"0"/"000.png").read_bytes()==b"png"
for _ in range(10):
    store.publish(root,store.reserve(root,None),[dict(verdict="passed")])
assert len(store.snapshots(root))==8
# Explicit cleanup reaps beyond-retention leftovers, spares unfinished reservations.
pending=store.reserve(root,"scope")
for _ in range(2):
    leftover=store.reserve(root,None)
    (leftover/"manifest.json").write_text("[]","utf8")
assert len(store.snapshots(root))==10
assert store.clean(root)==2 and len(store.snapshots(root))==8 and pending.is_dir()
print("Authoring checks passed")
