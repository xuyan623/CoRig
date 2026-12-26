"""Real WebView regression for an offline motor desk, including a bad canvas."""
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



project=out/'motor'
project.mkdir()
# Test the application dictionary separately from the platform language.
(project/"locales").mkdir()
labels="Speed Torque Current Acceleration Position Temperature Voltage Power Gain Axis Mode State Source Offline Device Lock Idle Velocity Diagnostics Errors".split()
for locale,words in [("en-US",labels),("zh-CN","转速 力矩 电流 加速度 位置 温度 电压 功率 增益 目标轴 运行模式 状态 来源 离线 设备 锁定 空闲 速度 诊断 错误".split())]:
    (project/"locales"/(locale+".toml")).write_text("".join(f'{k} = "{v}"\n' for k,v in zip(labels,words)),"utf8")
(project/'main.py').write_text('''from corig import App,ui
app=App("Motor Studio",window=ui.window(width=1440,height=900,min_width=820,min_height=480))
labels=["Speed","Torque","Current","Acceleration","Position","Temperature","Voltage","Power"]
fields=[ui.number(("@tr:app:"+label if i<8 else label),name="p"+str(i),value=i,max=1000,readonly=i==5,unit=["rad/s","N·m","A","rad/s²","rad","°C","V","W"][i%8])
        for i,label in enumerate(labels+["Gain "+str(i) for i in range(140)])]
values={f.name:f.value for f in fields}
def read(keys):
    return {k:values[k] for k in keys}
def write(changes):
    values.update(changes)
    return {k:v for k,v in changes.items() if k!="p2"}
bank=ui.parameter_table(*fields,read=read,write=write)
axis=ui.select("@tr:app:Axis",["M1","M2"],name="axis")
mode=ui.segmented("@tr:app:Mode",{"Velocity":"@tr:app:Velocity","Torque":"@tr:app:Torque"},name="mode")
state=ui.value("@tr:app:State",name="state",value="@tr:app:Idle")
lock=ui.switch("@tr:app:Lock",name="lock")
jog=ui.hold_button("JOG +",name="jog",on_press=lambda:state.set_state("Jog"),
    on_release=lambda:state.set_state("Idle"),enabled=lambda:not lock.value,timeout_ms=5000)
app.show(ui.workspace(
    toolbar=ui.toolbar(axis,jog,lock),
    left=ui.column(ui.group("@tr:app:Device",ui.value("ID",value=1),ui.value("Bus",value="CAN")),
                   ui.drawer("@tr:app:Diagnostics",ui.value("@tr:app:Errors",value=0))),
    center=bank,
    right=ui.column(mode,ui.modes({"Velocity":ui.parameter("@tr:app:Speed",name="speed",read=lambda:values["p0"],
        apply=lambda v:write({"p0":v})["p0"],unit="rad/s"),"Torque":ui.number("Torque",name="torque",unit="N·m")},current=lambda:mode.value)),
    bottom=ui.statusbar(state,ui.value("@tr:app:Source",value="@tr:app:Offline"))))
app.run()
''','utf8')
assert "workspace" in cli("capabilities")["ui"]
assert "press" in cli("ui","describe","hold_button")["events"]
report=cli("verify",project,"--responsive",*(["--full"] if "--matrix" in sys.argv else []),"--output",out/"shots")
for i,png in enumerate(sorted((out/"shots"/"0").glob("*.png"))):
    if i in (0,1,2,3,8,10,22):
        shutil.copyfile(png,out/png.name)
assert report["ok"],str(report)[:1700]
# Matrix: 20 theme/locale views + minimum, breakpoint pair, 3 sizes and minimum revisit.
# Normal: initial view + minimum, breakpoint pair, 5 distinct sizes and minimum revisit.
expected_pages=27 if "--matrix" in sys.argv else 10
assert report["reports"][0]["pages"]==expected_pages,report["reports"][0]["pages"]
assert len(list((out/"shots"/"0").glob("*.png")))==expected_pages
app=cli("run",project,"--hidden")["app"]
try:
    def status(key):
        # Row-level readback requires the original values, not the bounded summary.
        return cli("status",key,"--app",app,"--full")[key]
    def call(name,*args,**opts):
        return cli("call",name,*args,"--app",app,**opts)
    call("parameters.read_rows")
    call("parameters.edit","key=p0","value=12")
    for size in ("1280x720","640x480","1440x900"):
        tree=cli("ui","tree","--app",app,"--size",size)
        visible={c["id"] for c in tree["controls"]}
        assert {"parameters","jog","state"}<=visible
        assert ("mode" in visible)==(size!="640x480")
        assert not tree["issues"],tree["issues"][:3]
        if "--gallery" in sys.argv and size in ("640x480","1440x900"):
            # Use the same draft and selection to show what moves across the breakpoint.
            cli("capture","--app",app,"--output",out/(size+".png"))
    call("parameters.edit","key=p5","value=3",fail=True)
    call("parameters.edit","key=p0","value=nan",fail=True)
    assert status("parameters.rows")[0]["dirty"]
    call("parameters.write")
    assert status("parameters.rows")[0]["current"]==12
    call("parameters.edit","key=p1","value=23")
    call("parameters.edit","key=p2","value=24")
    call("parameters.write",fail=True)
    rows=status("parameters.rows")
    assert rows[1]["current"]==23 and rows[2]["error"] and rows[2]["dirty"]
    call("parameters.read_rows","key=p2")
    assert not status("parameters.rows")[2]["dirty"]
    call("jog.press","token=a")
    assert status("state.value")=="Jog"
    call("jog.release","token=b")
    assert status("state.value")=="Jog"
    call("lock.set_value","value=true")
    assert status("state.value")=="Idle"
    call("jog.press",fail=True)
    call("lock.set_value","value=false")
    call("jog.press","ms=100")
    import time
    time.sleep(.25)
    assert status("state.value")=="Idle"
    cli("ui","set","mode","Torque","--app",app)
    assert status("mode.value")=="Torque"
    assert not cli("inspect","--app",app)["display_errors"]
finally:
    cli("stop","--app",app)
bad=out/'bad.py'
bad.write_text('''from corig import App,ui
app=App("Canvas")
app.show(ui.canvas(width=1700,height=800,items=[
    ui.place(ui.button("Small",name="small",font_size=13,width=120,height=30),x=30,y=60),
    ui.place(ui.value("Faint",name="faint",color="#222222",background="#202020",value="low",width=250,height=50),x=20,y=240),
    ui.place(ui.text("Status",name="status",width=260,height=42),x=10,y=780)]))
app.run()
''','utf8')
result=cli("ui","review",bad,"--size","960x540")
codes={i['code'] for i in result["examples"][0]["issues"]}
assert {"text_too_small","control_clipped","low_contrast"}<=codes,codes
print("Adaptive desk, parameter readback, holds, resizing and bad canvas passed")
