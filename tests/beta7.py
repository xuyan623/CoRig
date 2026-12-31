"""Test the shipped discovery, offline clock, renderer, transaction and capture paths."""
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
from corig.services import normalize
from corig.signals import register_unit
import cbor2

app=App("History")
series=app.series({"A":"m","B":"A"})
register_unit("m","cm",100)
for i in range(2048):
    series.append(i/100,A=i%4,B=None if i==15 else i)
series.segment("baseline")
series.select(reference="baseline")
assert len(series.state(20)["channels"]["A"])<=100
assert series.stats("A",unit="cm")["maximum"]==300
assert len(series.spectrum("A"))==1025
assert any(v is None for _,v in series.state(20)["channels"]["B"])
series.export_svg(out/"history.svg")
assert 'stroke-dasharray="4 4"' in (out/"history.svg").read_text("utf8")
series.export(out/"series.csv")
assert len((out/"series.csv").read_text().splitlines())==4097
issues={}
assert normalize([cbor2.undefined,float("nan"),None,b"abc"],issues)[3]==dict(hex="616263")
assert set(issues)=={"$[0]","$[1]"}
grid=app.parameters(ui.number("Speed"),read=lambda keys:None,write=lambda rows:None)
grid.bind("A")
grid.edit("speed","5")
grid.write()
ticket=grid.ticket
assert grid.acknowledge(ticket) and grid.changes() and not grid.actual
grid.bind("B")
assert not grid.resolve(ticket,dict(speed=5))
grid.read_rows()
assert not grid.cancel(ticket=ticket) and grid.cancel()
remote=app.parameters(ui.number("V"),read=lambda keys:dict(v=3),write=lambda values:values).background(app,timeout=2)
remote.read_rows()
app._jobs[-1].worker.join(3)
app._drain()
assert remote.actual==dict(v=3)
counter=[]
gate=app.action("write",lambda:counter.append(True),enabled=lambda:False)
try:gate()
except ValueError as exc:assert "disabled" in str(exc)
else:raise AssertionError("disabled command invoked")
assert not counter
caption=["Running"]
field=ui.segmented("Mode",{"run":lambda:caption[0]})
caption[0]="Stopped"
assert field.options()[1][0]=="Stopped"
results=[]
child=app.process([sys.executable,"-B","-c","pass"],timeout=5,on_done=results.append,on_error=results.append)
child.worker.join(6)
app._drain()
assert results==[0],results


def run(*args):
    p=subprocess.run([kit/"corig.exe",*args],cwd=out,capture_output=True,timeout=45)
    assert not p.returncode,(args,p.stderr.decode(errors="replace")[-700:])
    return json.loads(p.stdout)


assert len(run("describe","plot","waveform","scope","--brief","--events","--examples","--limitations"))==3
assert "progress" in run("runtime","describe")["JobState"]
# A legacy logical profile must resolve to its actual bundled document, not a second skill.
tool=run("skill","path","corig-tool")
assert tool["name"]=="corig-tool" and Path(tool["path"])==kit/"skills/corig/references/routes/tool.md"
assert Path(tool["path"]).read_text("utf8").splitlines()[0]=="# Tool"
assert run("search","--capability","export")
project=out/"locales-test"
run("new",project,"--profile","quick")
run("enhance",project,"--locale","en-US")
import tomllib
assert "en-US" in tomllib.loads((project/"corig.toml").read_text("utf8"))["creation"]["locales"]
entry=out/"main.py"
entry.write_text("""from corig import App,ui
class Clock:
    def __init__(self): self.t=0
    def advance(self,ms): self.t+=ms
    def snapshot(self): return dict(t=self.t)
    def start(self): raise RuntimeError("Business command")
app=App("Clock")
service=app.service("clock",demo=Clock,preview=Clock)
panel=ui.custom(html='<button data-corig-id="step" onclick="corig.call(&quot;step&quot;)">Step</button>',name="panel",
                state=service.state,actions={"step":lambda:app.advance(1)},height=90)
plot=app.series({"V":"V"})
plot.append(0,V=0)
plot.append(1,V=3)
app.show(ui.template('<section><corig-slot name="panel"/><corig-slot name="plot"/></section>',
                      panel=panel,plot=plot.view(height=280)))
app.run()
""","utf8")
assert "declarations" in run("project","inspect",entry,"--capabilities")
instance=run("run",entry,"--demo","--hidden")["app"]
def live(*args):
    return run(*args,"--app",instance)
try:
    live("demo","advance","--ms","100")
    assert live("status","clock.t")["clock.t"]==100
    assert live("ui","explain","panel.step")["visible"]
    live("ui","click","panel.step")
    assert live("status","clock.t")["clock.t"]==101
    assert "controls" not in live("observe","--summary")
    shot=live("capture","--output-dir","shots","--size","1280x720")
    tree=live("ui","tree")
    assert tree["size"]==[1280,720],tree["size"]
    assert [shot["width"],shot["height"]]==[round(d*tree["pixel_ratio"]) for d in tree["size"]],shot
    live("capture","--output","screen.png")
    live("capture","--overwrite","--output","screen.png","--mode","region","--target","panel.step")
    assert (out/"shots/capture-0001.png").exists()
finally:
    live("stop")
instance=run("preview",entry,"--hidden")["app"]
try:
    instance=live("preview","reload")["app"]
    assert live("status","clock.t")["clock.t"]==0
finally:
    live("stop")
print("Beta 7 discovery, services, history, controls, clock and captures passed")
