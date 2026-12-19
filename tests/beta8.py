"""Run the shipped recipe and verify isolation, lifecycle, transactions and indexed history."""
import json
import os
from pathlib import Path
import subprocess
import sys
import time
from threading import Thread

from evidence import workspace

out=workspace()
kit=Path(sys.argv[1]).resolve(strict=True)
sys.path.insert(0,str(kit/"sdk"))
os.environ.update(CORIG_DATA=str(out/"data"),CORIG_SCOPE=out.name)
from corig import App,ui

app=App("Ownership")
sent=[]
grid=app.parameters(ui.number("V"),read=None,write=None)
tx=grid.connect(app,lambda *args:sent.append(args))
grid.bind("A")
grid.read_rows()
old=sent[-1][0]
tx.acknowledge(old)
app._drain()
assert grid.acknowledged and not grid.actual
grid.bind("B")
grid.read_rows()
tx.resolve(old,dict(v=4))
app._drain()
assert not grid.actual
worker=Thread(target=tx.resolve,args=(sent[-1][0],dict(v=9)))
worker.start()
worker.join()
app._drain()
assert grid.actual=={"v":9}
grid.read_rows()
tx.cancel()
assert grid.transaction is None
failed=[]
deadline=app.transaction(lambda *_:None,target=lambda:"A",timeout=.01,
                         on_done=lambda *_:None,on_error=lambda _,msg:failed.append(msg))
deadline.request(1)
time.sleep(.04)
app._drain()
assert failed==["Readback timeout"]

seen=[]
def finish(value):
    seen.append(value)
    app.submit(lambda:2,on_done=seen.append,key="k")

job=app.submit(lambda:1,on_done=finish,key="k")
job.worker.join()
try:app.submit(lambda:3,key="k")
except ValueError:pass
else:raise AssertionError("Pending completion was overwritten")
app._drain()
for j in list(app._jobs):j.worker.join()
app._drain()
assert seen==[1,2]

class Source:
    closed=0
    def state(self):return {"axis":{"x":12,"y":20}}
    def close(self):self.closed+=1

source=Source()
service=app.service("device",source,fields={"x":"axis.x","y":"axis.y"})
app.show(ui.readout(service,"x","X",name="axis_x"),ui.readout(service,"y","Y",name="axis_y"))
assert not app.devices and service.state()["x"]==12
from urllib.parse import parse_qs
shared=ui.Form(ui.readout(service,"x","X",name="wave"),ui.readout(service,"y","Y",name="wave"))
ids=[parse_qs(spec)["view_id"][0] for spec,_,row in shared.records["dashboard"] if row]
assert ids==["wave","wave.y"]
service.close()
service.close()
assert source.closed==1

# Exercise rollover even when capacity is not a multiple of the index block width.
history=app.series(["a"],capacity=2051)
for i in range(5033):
    history.append(i,a=None if i==4023 else 900 if i==4024 else i%13)
history.segment("copy")
for width in (5,26,120,800):
    rows=history.samples("a",pixels=width,start=3000,end=4900)
    assert rows[0][0]==3000 and rows[-1][0]==4900 and (4023,None) in rows and (4024,900) in rows
assert len(history.samples("a"))==2051
history.trim(4000)
history.rotate("saved")
assert not history.samples("a") and len(history.samples("a",segment="saved"))==1033
history.clear()
assert len(history.samples("a",segment="copy"))==2051


def cli(*args,fail=False,scope=out.name):
    p=subprocess.run([kit/"corig.exe",*args],cwd=out,capture_output=True,timeout=45,
                     env=dict(os.environ,CORIG_SCOPE=scope))
    assert bool(p.returncode)==fail,(args,p.stderr[-800:],p.stdout[:300])
    if not fail:return json.loads(p.stdout)


docs=(kit/"skills/corig-app/references/runtime.md").read_text("utf8")
entry=out/"main.py"
entry.write_text(docs.split("```python")[1].split("```")[0].replace("app.show(",
    """app.show(ui.custom(name="panel",height=52,html='<output data-corig-id="out" data-value="42">Display</output>'),"""),"utf8")
assert cli("inspect","service")["name"]=="service"
assert cli("search","series")[0]["id"]=="series"
assert cli("describe","ui")[0]["components"]
assert len(cli("describe","series","service","parameter_grid","ui.plot","transaction","--brief","--examples"))==5
instance=cli("run",entry,"--demo","--hidden")["app"]
try:
    for args in [("stop",),("stop","--app",""),("stop","--app=bad"),("call","x"),
                 ("batch","x"),("stop","--app","", "--app",instance)]:
        cli(*args,fail=True)
    cli("stop","--app",instance,scope="other-"+out.name,fail=True)
    assert not cli("list",scope="other-"+out.name)
    assert cli("status","--app",instance)["app"]==instance
    cli("capture","--size","1010x623","--output","history.png","--app",instance)
    tree=cli("ui","tree","--app",instance)
    fields={r["id"]:r for r in tree["controls"]}
    assert {"volts","amps","panel.out","trend.plot","trend.pause","trend.fft"}<=fields.keys(),fields.keys()
    assert fields["panel.out"]["value"]=="42"
    cli("ui","click","trend.fft","--app",instance)
    cli("ui","click","trend.reset","--app",instance)
    cli("ui","click","trend.pause","--app",instance)
    cli("ui","click","trend.reset","--app",instance)
    assert not tree.get("unverified"),tree
finally:
    cli("stop","--app",instance)
print("Beta 8 scopes, service ownership, posted completions, device replies, history and skill recipe passed")
