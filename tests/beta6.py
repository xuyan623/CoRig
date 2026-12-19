"""Signed-kit regression: live navigation, captures, persistent IPC and deferred replies."""
from pathlib import Path
import json
import os
import subprocess
import sys
from evidence import workspace

out=workspace()
kit=Path(sys.argv[1]).resolve()
sys.path.insert(0,str(kit/"sdk"))
os.environ["CORIG_DATA"]=str(out/"data")
from corig import App,ui

# Reorder while editing, withdraw permission, and reject late device replies.
fields=[ui.number(str(i),name="n"+str(i)) for i in range(573)]
fields.extend([ui.hexadecimal("ID"),ui.switch("Enable"),ui.select("Mode",{"a":"First","b":"Second"})])
grid=ui.parameter_table(source=lambda:fields,read=lambda keys:None,write=lambda changes:None).device
assert len(grid.state()["rows"])==576
grid.edit("id","ff")
fields.reverse()
assert grid.state()["rows"][2]["value"]=="0x00FF"
grid.write()
first=grid.ticket
grid.invalidate()
grid.read_rows("id")
assert grid.ticket!=first and not grid.resolve(first,{"id":"ff"})
assert grid.resolve(grid.ticket,{"id":"aa"}) and grid.actual["id"]=="0x00AA"
grid.edit("mode","b")
fields[0].readonly=True
try:grid.write()
except ValueError:pass
else:raise AssertionError("write after permission loss")
app=App("Deadline")
events=[]
def work(job):
    job.report(33)
    job.cancel.wait(2)
job=app.submit(work,context=True,timeout=.05,on_done=events.append,on_error=events.append)
job.worker.join(3)
app._drain()
assert len(events)==1 and isinstance(events[0],TimeoutError) and job.progress==33
child=app.process([sys.executable,"-B","-c","pass"],timeout=5,on_done=events.append)
child.worker.join(6)
app._drain()
assert events[-1]==0
app._shutdown_jobs()

def run(*args):
    p=subprocess.run([kit/"corig.exe",*args],cwd=out,capture_output=True,timeout=60)
    assert not p.returncode,(args,p.stderr.decode(errors="replace")[-400:])
    return json.loads(p.stdout)

for example in ("controls","signal_desk"):
    report=run("ui","review",kit/"examples"/example,"--quick")
    assert report["ok"],report
entry=out/"main.py"
entry.write_text("""from corig import App,ui
app=App("Live feedback")
flag=ui.switch("Ready")
panel=ui.drawer("Limits",ui.number("Speed"),navigation="limits")
def rows():
    yield ui.select("Mode",["a","b"])
    yield ui.switch("Lock")
    yield ui.hexadecimal("ID")
    for i in range(573):yield ui.number(str(i),name="n"+str(i))
grid=ui.parameter_table(source=rows,read=lambda keys:{},write=lambda changes:changes)
app.show(ui.shell(ui.workspace(center=grid,left=ui.inspector(ui.form((ui.text_label("State"),flag)),panel)),
                  toolbar=ui.toolbar(ui.button("Connect"))))
app.run()
""","utf8")
assert "shell" in run("capabilities")["ui"]
assert len(run("describe","workspace","plot"))==2
assert run("diagnose",entry)["files"]==1
app=run("run",entry,"--hidden")["app"]
def live(*args):
    return run(*args,"--app",app)
try:
    assert not live("ui","explain","speed")["visible"]
    assert live("ui","reveal","speed")["visible"]
    report=live("observe","--size","1440x900","--output","preview.png","--mode","preview","--timing")
    assert report["width"]==960 and report["ms"]["capture"]>0
    clip=live("capture","--target","ready","--mode","region","--output","region.png")
    assert 0<clip["width"]<960
    live("capture","--format","jpeg","--output","shot.jpg","--after",str(report["revision"]))
    assert (out/"shot.jpg").read_bytes().startswith(b"\xff\xd8")
    digest=live("capture","--mode","changed","--output","full.png")["digest"]
    repeat=live("capture","--mode","changed","--digest",digest,"--output","copy.png")
    assert not repeat["changed"] and not (out/"copy.png").exists()
    steps=[dict(op="ui.set",target="ready",value="true"),dict(op="wait",target="ready",enabled=True),
           dict(op="status",target="ready.value")]
    (out/"steps.json").write_text(json.dumps(steps))
    assert live("exec","--file","steps.json")["results"][-1]["ready.value"]
finally:
    live("stop")
print("Live channels, snapshots, navigation, 576 dynamic rows, stale replies and deadlines passed")
