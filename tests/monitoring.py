"""Exercise a seven-axis offline monitor in the real WebView without opening a port."""
from pathlib import Path
import json
import os
import shutil
import subprocess
import sys
from evidence import workspace

out=workspace()
kit=Path(sys.argv[1]).resolve()
exe=kit if kit.is_file() else kit/"corig.exe"
env=dict(os.environ,LOCALAPPDATA=str(out/"profile"),USERPROFILE=str(out/"user"))


def cli(*args,fail=False):
    result=subprocess.run([exe,*args],env=env,capture_output=True,timeout=300)
    assert bool(result.returncode)==fail,(args,result.stderr.decode(errors="replace"))
    if not fail:
        return json.loads(result.stdout)


project=out/"monitor"
project.mkdir()
shared=out/"shared"
shared.mkdir()
(shared/"axes.py").write_text("axes='Yaw Pitch1 Roll1 Pitch2 Roll2 Pitch3 Roll3'.split()","utf8")
(shared/"private.csv").write_text("excluded")
(project/"corig.toml").write_text('[app]\nname="Monitor"\n[python]\npaths=["../shared"]\n')
(project/"main.py").write_text('''from corig import App,ui
from corig.resources.serial import Serial
from axes import axes
from math import sin,cos
app=App("Offline monitor",language="zh-CN")
motors=app.group("motors",items=axes)
for key,unit in [("position","°"),("speed","°/s"),("torque","N·m")]:
    motors.signal(key,label="反馈",unit=unit,role="feedback")
    motors.signal(key+"_ref",label="参考",unit=unit,role="reference")
count=app.signal("帧数",name="counter")
port=Serial()
def zero(item):
    return "offline "+item
table=ui.table(motors,name="monitor",selection="multiple",columns=[
    ui.columns("位置","position","position_ref"),
    ui.columns("速度","speed","speed_ref"),
    ui.columns("力矩","torque","torque_ref")])
operation=ui.action("标零",target=table.current,handler=zero,name="zero",
                     enabled=lambda item:item!="Yaw",confirm="确认 {name}？")
plots=ui.plot(motors,groups=[("位置","position","position_ref"),("速度","speed","speed_ref"),
              ("力矩","torque","torque_ref")],selection=table.selection,name="plot",sample_rate_hz=100)
app.show(ui.workbench(main=table,bottom=plots,toolbar=ui.connection(port),actions=[operation],
                      statusbar=ui.statusbar(ui.value(count)),density="compact"))
def feed(n):
    for i in range(n):
        frame={}
        for k,a in [("position",25),("speed",5),("torque",.8)]:
            frame[k]=[a*sin(i/32+j) for j in range(7)]
            frame[k+"_ref"]=[a*sin(i/32+j+.26) for j in range(7)]
        motors.update(timestamp=i/100,**frame)
    count.push(n)
    motors.select("Roll2")
@app.scenario("monitor")
def monitor():
    feed(480)
@app.scenario("lost")
def lost():
    motors.update(**{key:[None]*7 for key in motors.fields})
def replay(sample):
    motors.update(**sample)
app.replay(replay,format="jsonl")
if not __import__("os").getenv("CORIG_PREVIEW"):
    feed(480)
app.run()
''',"utf8")

assert cli("project","inspect",project)["shared"]==["axes.py"]
assert cli("check",project,"--runtime")["ok"]
app=cli("run",project,"--hidden")["app"]
try:
    def read(key):
        return cli("status",key,"--app",app)[key]
    def call(method,*args,**options):
        return cli("call",method,*args,"--app",app,**options)
    assert read("plot_0.received")==480
    assert read("motors.selected")==["Roll2"]
    call("zero.invoke","item=Roll2")
    token=read("zero.operations")[0]["prompt"]["token"]
    cli("ui","select","monitor","Yaw","--app",app)
    assert read("motors.selected")==["Yaw"]
    call("zero.invoke","item=Roll2","token="+token,fail=True)
    call("zero.invoke","item=Yaw",fail=True)
    call("monitor.select","item=Roll2")
    call("zero.invoke","item=Roll2")
    token=read("zero.operations")[0]["prompt"]["token"]
    call("zero.invoke","item=Roll2","token="+token)
    assert read("zero.operations")[0]["result"]=="offline Roll2"
    call("zero.invoke","item=Roll2","token="+token,fail=True)
    call("monitor.select","item=Yaw","mode=toggle")
    assert read("motors.selected")==["Roll2","Yaw"]
    assert not cli("inspect","--app",app)["display_errors"]
finally:
    cli("stop","--app",app)
reports=cli("verify",project,"--scenario","monitor","--scenario","lost","--output",out/"reports")
for i,report in enumerate(reports["reports"]):
    shutil.copyfile(out/"reports"/str(i)/"000.png",out/f"monitor{i}.png")
    assert report["ok"] and report["pages"]==3,report
bundle=out/"copy"
cli("bundle",project,"--editable","--output",bundle)
assert (bundle/"_corig_python/axes.py").is_file() and not list(bundle.rglob("private.csv"))
shared.rename(out/"inaccessible")
replay=out/"frames.txt"
replay.write_text(json.dumps({k+s:[0.25]*7 for k in ["position","speed","torque"] for s in ["","_ref"]}))
assert cli("verify",bundle,"--replay",replay)["ok"]
if "--portable" in sys.argv:
    cli("build",bundle,"--output",out/"delivery","--portable","--verify")
    assert (out/"delivery/app/_corig_python/axes.py").is_file()
if "--matrix" in sys.argv:
    result=cli("ui","review",bundle,"--scenario","monitor","--full","--output",out/"matrix")
    for index in (0,6,18,30,54):
        shutil.copyfile(out/"matrix"/f"{index:03d}.png",out/f"size{index}.png")
    assert result["ok"] and result["pages"]==60,result
print("Offline selection, target confirmation, shared modules, screenshots and replay passed")
