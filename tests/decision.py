"""End-to-end decision inputs, native defaults and actual composited pixels."""
import json
import os
from pathlib import Path
import subprocess
import sys

from PIL import Image
from evidence import workspace

kit=Path(sys.argv[1]).resolve()
out=workspace()
env=dict(os.environ,CORIG_DATA=str(out/"data"),CORIG_SCOPE=out.name)


def cli(*args):
    result=subprocess.run([kit/"corig.exe",*args],cwd=out,env=env,capture_output=True,timeout=90)
    assert result.returncode==0,(result.stdout+result.stderr).decode("utf8","replace")[:1200]
    return json.loads(result.stdout)


found=cli("find","串口")
assert found==cli("capabilities","--find","串口")
assert "terminal" in found["ui"] and "serial" in found["resources"] and "TerminalBuffer" in found["runtime"]
serial,terminal,buffer=cli("describe","serial","terminal","TerminalBuffer","--guide","--behavior")
assert serial["guide"]==terminal["guide"]
sys.path.insert(0,str(kit/"sdk"))
exec(buffer["guide"],{})
entry=out/"project/main.py"
entry.parent.mkdir()
entry.write_text(terminal["guide"],"utf8")
report=cli("verify",entry,"--sizes","960x540,1440x900","--output","serial")
assert report["verdict"]=="passed",report
entry.write_text(cli("describe","custom","--guide")[0]["guide"].removesuffix("app.show(item)\napp.run()\n")+"""
app.show(item)
app.exercise("press",("click","panel.plus"))
app.run()
""","utf8")
cli("verify",entry,"--exercise","increment")
result=cli("verify",entry,"--exercise","press","--registered")
assert result["reports"][0]["registered"]["exercises"]=={"press":{"advance":False},"increment":{"advance":False}}
entry.write_text("""from corig import App,ui
app=App('Clip',window=ui.window(width=1024,height=680,min_width=740,min_height=430))
app.show(ui.shell(ui.custom(name='sheet',html='<style>html,body{background:#059541!important;margin:0;height:100%}</style>',width='fill',height='100%',grow=1,min_height=0),settings=False))
app.run()
""","utf8")
cli("verify",entry,"--responsive","--output","pixels")
rows=json.loads((out/"pixels/0/report.json").read_bytes())
assert rows[0]["size"]==[1024,680] and rows[1]["size"]==[740,430],rows[:2]
for row in rows:
    with Image.open(out/"pixels/0"/row["file"]) as im:
        x,y=im.size
        assert im.convert("RGB").getpixel((int(.90*x),int(.86*y)))==(5,149,65),(row,im.size)
entry.write_text("""from corig import App,ui
app=App('Parts')
app.style(value={'label_style':{'font_size':16}})
app.show(ui.value('Temp',value=42,unit='C',value_style={'font_size':25},unit_style={'color':'muted'}))
app.run()
""","utf8")
cli("verify",entry,"--output","styled")
assert cli("verify",entry,"--evidence","styled")["reused"]
assert cli("diagnose",entry)["graph"]==cli("project","inspect",entry)["files"]
for r in rows:
    with Image.open(out/"pixels/0"/r["file"]) as pic:
        assert (250,8,195) not in dict((color,count) for count,color in pic.convert("RGB").getcolors(100000))
from corig import App,ui
from corig.resources.serial import Serial
from corig.traffic import Terminal,FrameLog
from corig.streams import Samples,SampleStream
from corig.resources.recorder import Recorder
from time import perf_counter_ns
port=Serial()
model=Terminal(port)
port.rx.publish("串口".encode())
assert model.state()["lines"]==["串口"]
model.save(out/"serial.txt")
assert (out/"serial.txt").read_text("utf8")=="串口"
model.record(out/"raw.bin")
port.rx.publish(b"\x00\xff")
model.record()
assert (out/"raw.bin").read_bytes()==bytes([0,255])
model.close()
port.close()
bus=FrameLog()
bus.append(1,"A",b"abc")
bus.append(2,"A",b"adc!")
assert bus.state()["rows"][0]["changed"]==[1,3]
alarms=App("ack").alarms()
alarms.update("A",True,"hot")
alarms.acknowledge("A")
alarms.update("A",False,"ok")
assert len(alarms.history(acknowledged=True))==2
stream=SampleStream(1)
record=Recorder(stream)
record.start(str(out/"first.csv"))
stream.publish(Samples(1,perf_counter_ns(),((1.,),)))
record.rotate(str(out/"second.csv"))
stream.publish(Samples(2,perf_counter_ns(),((2.,),)))
record.stop()
assert record.segments()[0]["written"]==1 and record.state()["written"]==1
record.close()
app=App("plot")
series=app.series({"a":"A"})
series.append(1,a=1500.5)
app.show(ui.plot(series,axis_precision=2))
local=kit/"examples/signal_desk"
assert "csv_replay" in cli("find","回放","--project",local)["resources"]
methods=cli("describe","csv_replay","--project",local)[0]["classes"]["Replay"]["methods"]
assert {"seek","set_speed","pause","step","play"}<=methods.keys()
entry.write_text("""from corig import App,ui
class Batch:
    def state(self):
        return dict(rows=[dict(index='a',v=1),dict(index='b',v=2,temp=25)])
    def close(self):pass
app=App("Table")
app.show(ui.table(Batch(),"rows",row_key="index",selection="multiple",fixed=True))
app.run()
""","utf8")
cli("verify",entry)
# A changed project invalidates previously verified layers without running the new code.
initial=cli("verify",entry,"--output","original")
assert initial["reports"][0]["layers"]["business"]=="uncovered"
entry.write_text("raise RuntimeError('must never execute')","utf8")
impact=cli("verify",entry,"--evidence","original","--impact")
assert impact["verdict"]=="partial" and not impact["reused"]
assert impact["reports"][0]["layers"]["visual"]=="invalidated"
assert "main.py" in impact["reports"][0]["changed"]

from corig.services import Simulation
from corig.resources.recorder import RecordGroup
clock=Simulation(lambda ms:dict(speed=2*ms))
clock.inject(speed=None)
clock.advance(25)
assert clock.state()["speed"] is None
clock.recover()
assert clock.state()["speed"]==50
fast,slow=SampleStream(1),SampleStream(1)
group=RecordGroup(fast=fast,slow=slow)
group.start(out/"s1")
fast.publish(Samples(1,perf_counter_ns(),((1.,),(2.,))))
slow.publish(Samples(1,perf_counter_ns(),((3.,),)))
group.rotate(out/"s2")
assert group.history[0]["fast"]["written"]==2 and group.history[0]["slow"]["written"]==1
group.close()
assert len(group.history)==2

# Use a genuine form and its gated action, including stale selections.
from types import SimpleNamespace
chosen=[]
rows=SimpleNamespace(state=lambda:{"rows":[{"id":"A"},{"id":"B"}]})
selection=App("Keys")
selection.show(ui.table(rows,"rows",row_key="id",name="items",on_selection=chosen.append))
key=next(k for k in selection.actions if ".select_" in k)
selection.invoke(key,dict(keys='["A"]'))
assert chosen==[["A"]]
try:selection.invoke(key,dict(keys='["missing"]'))
except ValueError:pass
else:raise AssertionError("Stale row was accepted")
series.append(2,a=1500.500000001)
assert series.reading("a")[1]>0
series.append(3,a=None)
assert series.reading("a")== (None,None)
facts=cli("describe","resource.terminal","ui.terminal","Simulation","ByteRecorder","--contract")
assert [row["category"] for row in facts]==["resource","ui","runtime","resource"]
assert all("verification" in row and "composition" in row for row in facts)
entry.write_text("""from corig import App,ui
app=App("Thresholds",window=ui.window(width=980,height=630,min_width=480,min_height=340))
history=app.series({"rpm":"rpm"})
history.append(0,rpm=1500.)
history.append(1,rpm=1500.00000001)
app.show(ui.column(ui.row(ui.value("A",value=1),ui.value("B",value=2)),ui.meters(history),
 history.view(axis_offset=True,axis_style={"font_size":13},legend_style={"color":"accent"},height=180)))
app.run()
""","utf8")
responsive=cli("verify",entry,"--responsive","--output","ranges")
matrix=json.loads((out/"ranges/0/report.json").read_bytes())
assert len({r["layout_version"] for r in matrix})==len(matrix)
assert any(737<=r["size"][0]<=740 for r in matrix) and any(741<=r["size"][0]<=743 for r in matrix)
assert matrix[1]["size"]==matrix[-1]["size"]
print("Decision guides, serial terminal, panel actions, resize pixels and project inventory passed.")


native=dict(env)
native.pop("CORIG_SCOPE",None)
native.pop("CORIG_PYTHON_CLI",None)


def native_cli(*args):
    result=subprocess.run([kit/"corig.exe",*args],cwd=out,env=native,capture_output=True,timeout=90)
    assert result.returncode==0 and not result.stderr,(args,result.stderr.decode("utf8","replace")[-600:])
    return json.loads(result.stdout)


def failed(*args,env_extra=None):
    result=subprocess.run([kit/"corig.exe",*args],cwd=out,env=dict(native,**(env_extra or {})),capture_output=True,timeout=90)
    assert result.returncode and not result.stdout.strip(),(args,result.returncode,result.stdout[:200],result.stderr[-600:])
    body=json.loads(result.stderr.decode("utf8"))
    assert set(body)=={"error","operation","option","code","hint"},body
    return result.returncode,body


instance=native_cli("run",entry,"--hidden")["app"]
try:
    errors=out/"errors"
    errors.mkdir()
    existing=errors/"existing.png"
    existing.write_bytes(b"keep")
    fast=failed("capture","--app",instance,"--output",str(errors/"unused.png"),"--mode","bogus")
    python=failed("capture","--app",instance,"--output",str(errors/"unused.png"),"--mode","bogus",env_extra={"CORIG_PYTHON_CLI":"1"})
    assert fast==python and fast[0]==2,(fast,python)
    assert fast[1]["code"]=="UsageError" and fast[1]["operation"]=="capture" and fast[1]["option"]=="--mode" and fast[1]["hint"]=="corig capture --help",fast
    assert not (errors/"unused.png").exists()
    fast=failed("call","missing","badarg","--app",instance)
    python=failed("call","missing","badarg","--app",instance,env_extra={"CORIG_PYTHON_CLI":"1"})
    assert fast==python and fast[0]==1 and fast[1]["code"]=="ValueError" and fast[1]["hint"]=="corig call --help",(fast,python)
    fast=failed("batch","","--app",instance)
    python=failed("batch","","--app",instance,env_extra={"CORIG_PYTHON_CLI":"1"})
    assert fast==python and fast[0]==2 and fast[1]["error"]=="Empty batch step" and fast[1]["code"]=="UsageError",(fast,python)
    fast=failed("call","missing","--app",instance)
    python=failed("call","missing","--app",instance,env_extra={"CORIG_PYTHON_CLI":"1"})
    assert fast==python and fast[0]==1 and fast[1]["code"]=="ValueError",(fast,python)
    status,payload=failed("capture","--app",instance,"--output",str(existing))
    assert status==1 and payload["code"]=="exists" and payload["operation"]=="capture" and payload["option"]=="" and payload["hint"]=="Choose a new file or --overwrite" and "already exists" in payload["error"],payload
    assert existing.read_bytes()==b"keep" and sorted(p.name for p in errors.iterdir())==["existing.png"]
    python=failed("capture","--app",instance,"--output",str(existing),env_extra={"CORIG_PYTHON_CLI":"1"})
    assert python[0]==1 and python[1]["code"]=="exists" and python[1]["hint"]=="Choose a new file or --overwrite",python
    fresh=errors/"nested/fresh.png"
    shot=native_cli("capture","--app",instance,"--output",str(fresh))
    assert fresh.read_bytes().startswith(b"\x89PNG") and Path(shot["path"]).resolve()==fresh.resolve(),shot
finally:
    native_cli("stop","--app",instance)

side=out/"side_effect.py"
side.write_text("""from corig import App, tr
app=App(tr("hello"))
count=0
@app.action
def bump():
    global count
    count+=1
    raise ValueError("after bump")
app.show(tr("hello_world"), value=lambda: count)
app.run()
""","utf8")
side_app=native_cli("run",side,"--hidden")["app"]
try:
    status,payload=failed("call","bump","--app",side_app)
    assert status==1 and payload["code"]=="ValueError" and payload["error"]=="after bump" and payload["operation"]=="call",payload
    assert native_cli("status","--app",side_app)["value"]=="1"
finally:
    native_cli("stop","--app",side_app)
print("Fast-path failure JSON, exit codes, existing outputs and single side effects passed.")
