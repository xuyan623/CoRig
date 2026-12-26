"""Round trips on one actual hidden host. No project or hardware dependency."""
from evidence import workspace
from pathlib import Path
import json,sys,subprocess,os,time
out=workspace()
exe=Path(sys.argv[1]).resolve()
env=dict(os.environ,LOCALAPPDATA=str(out/"profile"),USERPROFILE=str(out/"user"))
def run(*args):
    p=subprocess.run([exe,*args],env=env,cwd=out,capture_output=True,timeout=80)
    assert p.returncode==0,(args,p.stderr.decode(errors='replace'))
    return json.loads(p.stdout)

entry=out/"main.py"
entry.write_text('''from corig import ui,App
app=App("Transitions")
show=ui.switch("Show")
edit=ui.switch("Enable")
on=lambda:show.value
allowed=lambda:edit.value
choice=ui.select("Channel",lambda:{"a":"A","b":"B"} if allowed() else {"a":"Alpha"},enabled=allowed)
gain=ui.number(lambda:"Live" if allowed() else "Waiting",name="gain",unit=lambda:"A" if allowed() else "V",
               max=lambda:20 if allowed() else 10,color=lambda:"accent" if allowed() else "muted",visible=on,enabled=allowed)
app.show(ui.column(show,edit,ui.group("Changing",choice,gain,visible=on)))
app.exercise("switch",("hidden","gain"),("set","show","true"),("locked","gain"),
    ("set","enable","true"),("enabled","gain"),("set","gain","17"),("set","channel","b"),
    ("value","channel","b"),("set","show","false"),("hidden","channel"),("set","show","true"),("value","gain","17.00"))
app.run()
''','utf8')
# The default receipt samples steps; assert against the complete execution trace.
r=run("verify",entry,"--exercise","switch","--details")
assert len(r["reports"][0]["steps"])==12,r
app=run("run",entry,"--hidden")["app"]
try:
    for name in ("show","enable"):
        run("ui","set",name,"true","--app",app)
    actual={c["id"]:c for c in run("ui","tree","--app",app)["controls"]}
    assert actual["channel"]["choices"]==[["a","A"],["b","B"]],actual
    assert actual["gain"]["label"]=="Live" and not actual["gain"]["locked"]
finally:
    run("stop","--app",app)
print("Live frame and offline interaction assertions passed")
# Exercise keyed editors, a sandboxed HTML action and theme-aware structural elements.
(out/"panel.html").write_text("""<body>
<strong id="result"></strong><script>
let sent
addEventListener('corig',e=>{
  document.getElementById('result').textContent=e.detail.state
  const css=getComputedStyle(document.documentElement)
  const red=color=>Number(color.match(/[0-9]+/)[0])
  const readable=Math.abs(red(css.backgroundColor)-red(css.color))>100
  if(readable && sent!==css.colorScheme){
    sent=css.colorScheme
    corig.call("ready",{message:sent})
  }
})
</script>""","utf8")
entry.write_text("""from corig import App,ui
app=App("Components")
app.style(button={"radius":6})
keys=["a","b"]
reverse=ui.button("Reverse")
reverse.on_click(keys.reverse)
ready=ui.value("Ready",value="pending")
panel=ui.custom("panel.html",name="panel",state=lambda:"Local panel",height=60,
    actions={"ready":lambda message:ready.set_state(message)})
rows=ui.repeat(lambda:keys,key=str,render=lambda k:ui.text(k,name="edit"),name="rows")
app.show(ui.workspace(toolbar=ui.toolbar(ui.icon("settings"),ui.badge("Offline"),reverse),
    center=ui.section("Channels",ui.caption("Editable"),ui.divider(),rows,appearance="outlined"),
    right=ui.box(ready,panel,ui.dialog("Details",ui.text_label("Panel")),ui.popover("More",ui.badge("Ready")))))
app.run()
""","utf8")
app=run("run",entry,"--hidden")["app"]
try:
    def status(k):
        return run("status",k,"--app",app)[k]
    for mode in ("dark","light","dark"):
        run("theme","set",mode,"--app",app)
        for _ in range(12):
            if status("ready.value")==mode:
                break
            time.sleep(.1)
        else:
            raise AssertionError("Custom theme failed "+mode)
    run("call","rows.invoke","key=a","target=edit.set_value",'payload={"value":"saved"}',"--app",app)
    run("ui","click","reverse","--app",app)
    records=status("rows.rows")
    assert records[1]["key"]=="a" and "saved" in records[1]["fields"]
    assert not run("capture","--app",app,"--output",out/"panel.png")["shows"]
finally:
    run("stop","--app",app)
print("Custom action, keyed row, layout primitives passed")

# Migration must be independent of the original shared module search path.
source=out/"original"
source.mkdir()
shared=out/"shared"
shared.mkdir()
(shared/"meter.py").write_text('title = "Meter"')
(source/"corig.toml").write_text('[app]\nname="Meter"\n[python]\npaths=["../shared"]\n')
(source/"main.py").write_text('from meter import title\nfrom corig import App,ui\napp=App(title)\napp.show(ui.value("Voltage"))\napp.run()')
copy=out/"next"
assert run("migrate","preview",source)["diff"] and not copy.exists()
assert run("migrate","apply",source,"--output",copy)["checked"]=="static"
shared.rename(out/"unavailable")
assert run("check",copy,"--runtime")["ok"]
print("Independent migration with shared Python modules passed")

# Complete views, replaceable regions and shared independent models for each data surface.
reuse=out/"reuse.py"
reuse.write_text('''import json,tempfile
from pathlib import Path
from urllib.parse import parse_qsl
from corig import ui
from corig.series import Series
from corig.streams import SampleStream
from corig.resources.waveform import Waveform
from corig.resources.serial import Serial
from corig.resources.recorder import Recorder
from corig.traffic import Loopback
from corig.replay import RecordingReplay

def specs(form,window="dashboard"):
    return [dict(parse_qsl(spec)) for spec,_,_ in form.records[window]]

# Plotting: shared history and Waveform models, replaceable surrounding bands.
history=Series({"speed":"rpm","temp":"C"})
history.append(0,speed=10,temp=20.5)
history.append(1,speed=12,temp=21.5)
a=ui.plot(history,name="trend_a",height=180)
b=ui.plot(history,name="trend_b",height=180)
assert a.device is not b.device and a.device.read()["units"]=={"speed":"rpm","temp":"C"}
assert b.device.read()["channels"]["temp"][-1][1]==21.5
save=ui.button("Save",name="save_plot")
badges=ui.meters(history,prefix="plot_badge_")
band=ui.plot(history,name="band",toolbar=save,status=badges,tools=False)
assert band.kind=="desk" and band.children[0].children==(save,) and band.children[2].children==(badges,)
assert " minimal" in band.children[1].options["html"]
assert isinstance(history.view(toolbar=save),ui.Layout) and history.view().kind=="custom"
wave_model=Waveform(SampleStream(1))
wform=ui.Form(ui.column(wave_model.view(name="wave_left"),wave_model.view(name="wave_right")))
wspecs=[s for s in specs(wform) if s["kind"]=="waveform"]
assert [s["view_id"] for s in wspecs]==["wave_left","wave_right"]
assert {s["name"] for s in wspecs}=={"wave_left"} and list(wform.devices)==["wave_left"]
lane_form=ui.Form(ui.column(ui.scope(Waveform(SampleStream(2)),units=["V","A"])))
lane_specs=[s for s in specs(lane_form) if s["kind"]=="waveform"]
assert len(lane_specs)==2 and len({s["view_id"] for s in lane_specs})==2
assert len(wform.fields({"wave_left":wave_model.state()}))==3*len(wform.records["dashboard"])

# Parameters: shared banks and grids in multiple views, replaceable actions and state.
bank=ui.Parameters(ui.number("A",name="a"),ui.number("B",name="b"),apply=lambda values:values,
                   read=lambda:{"a":1,"b":2})
plain=ui.parameters(bank,name="left")
dupe=ui.parameters(bank,name="right")
assert plain.kind=="group" and len(plain.children)==4
pform=ui.Form(ui.column(plain,dupe))
pspecs=specs(pform)
assert [s["view_id"] for s in pspecs if s["kind"]=="parameter_state"]==["left","right"]
cmd_ids=[s["view_id"] for s in pspecs if s["kind"]=="command"]
assert {"left.apply","right.apply","left.refresh","right.refresh"}<=set(cmd_ids)
assert len(cmd_ids)==len(set(cmd_ids)) and list(k for k,v in pform.devices.items() if v is bank)==["left"]
snap={k:v.state() for k,v in pform.devices.items()}
assert len(pform.fields(snap))==3*len(pform.records["dashboard"])
replaced=ui.Form(ui.parameters(bank,name="custom",toolbar=ui.button("Custom",name="custom_tune"),status=False))
kinds=[s["kind"] for s in specs(replaced)]
assert "parameter_state" not in kinds and "command" not in kinds and "button" in kinds
assert len(replaced.devices)==3
grid=ui.ParameterGrid([ui.number("V",name="v")],lambda keys:{"v":0},dict)
gform=ui.Form(ui.column(ui.parameter_table(model=grid,name="grid"),ui.parameter_table(model=grid,name="grid_b")))
gs=[s for s in specs(gform) if s["kind"]=="parameter_grid"]
assert [s["view_id"] for s in gs]==["grid","grid_b"] and {s["name"] for s in gs}=={"grid"}
assert list(k for k,v in gform.devices.items() if v is grid)==["grid"]

# Tables: shared row sources, duplicate placements and replaceable bands.
class Batch:
    def state(self):return {"rows":[{"id":"A","v":1},{"id":"B","v":2}]}
    def close(self):pass
batch=Batch()
chosen=[]
t1=ui.table(batch,"rows",{"v":"Voltage"},row_key="id",name="left",on_selection=chosen.append)
t2=ui.table(batch,"rows",{"v":"Value"},row_key="id",name="right")
tform=ui.Form(ui.column(t1,t2))
ts=[s for s in specs(tform) if s["kind"]=="table"]
assert [s["view_id"] for s in ts]==["left","right"] and [s["headers"] for s in ts]==["Voltage","Value"]
assert {s["name"] for s in ts}=={"left"} and t1.device is batch and t2.device is batch
assert len(tform.fields({"left":batch.state()}))==3*len(tform.records["dashboard"])
group=ui.Group(["A","B"])
group.signal("v",unit="V")
single=ui.table(group,columns=["v"],name="monitor")
refresh=ui.button("Refresh",name="refresh_monitor")
wrapped=ui.table(group,columns=["v"],name="monitor_extra",toolbar=refresh)
assert wrapped.kind=="desk" and wrapped.selection is group and wrapped.current is group
assert wrapped.children[1].device is not single.device and wrapped.children[1].selection is group
gform=ui.Form(ui.column(single,single,wrapped))
assert len({s["view_id"] for s in specs(gform) if s["kind"]=="matrix"})==3
assert list(k for k,v in gform.devices.items() if v is single.device)==["monitor"]
group.select("B")
assert single.device.state()["selected"]==["B"]

# Meters: one Series drives several bands; individual meters can be replaced.
hist=Series({"speed":"rpm","temp":"C"})
hist.append(0,speed=10,temp=20.5)
hist.append(1,speed=12,temp=21.5)
m1=ui.meters(hist,prefix="m1_",limits={"speed":(0,11)})
m2=ui.meters(hist,prefix="m2_")
mform=ui.Form(ui.column(m1,m2))
assert {"m1_speed","m1_temp","m2_speed","m2_temp"}==set(mform.devices)
assert "↑" in mform.devices["m1_speed"].state()["value"]
mf=mform.fields({k:v.state() for k,v in mform.devices.items()})
tone={dict(parse_qsl(s))["view_id"]:dict(parse_qsl(s)).get("tone") for s in mf[0::3] if "view_id" in dict(parse_qsl(s))}
assert tone["m1_speed"]=="danger" and tone["m2_speed"]=="normal"
custom=ui.value("Temperature",name="custom_temp",value=lambda:hist.reading("temp")[0],unit="C")
picked=ui.meters(hist,keys=["temp"],views={"temp":custom},prefix="x_")
assert picked.kind=="metrics" and picked.children==(custom,)
try:
    ui.meters(hist,keys=["missing"])
except ValueError:
    pass
else:
    raise AssertionError("Unknown meter channel accepted")

# Connections: one Serial instance shared by statistics, full, compact and action bands.
port=Serial(simulation=Loopback())
c1=ui.connection(port,variant="statistics",name="link_stats")
c2=ui.connection(port,variant="full",name="link_full")
c3=ui.connection(port,ui.button("Extra",name="extra_link"),variant="compact",name="link_actions",padding=4)
assert c1.kind=="serial" and c2.options["view"]=="full"
assert c3.kind=="toolbar" and c3.options.get("padding")==4
assert c3.children[0].device is port and c3.children[0].options["view"]=="compact"
cform=ui.Form(ui.column(c1,c2,c3))
cs=[s for s in specs(cform) if s["kind"]=="serial"]
assert [s["view_id"] for s in cs]==["link_stats","link_full","link_actions"]
assert [s["view"] for s in cs]==["statistics","full","compact"]
assert list(k for k,v in cform.devices.items() if v is port)==["link_stats"]
snap={"link_stats":port.state(),"extra_link":cform.devices["extra_link"].state()}
cf=cform.fields(snap)
assert any("view=statistics" in item for item in cf[0::3])

# Recording and replay: complete replay view, replaceable regions and shared models.
stream=SampleStream(2)
recorder=Recorder(stream)
band=ui.recording(recorder)
assert band.kind=="toolbar" and len(band.children)==4
folder=Path(tempfile.mkdtemp())
csv=folder/"trace.csv"
csv.write_text("frame,received_ns,ch1,ch2\\n1,0,1.5,2.5\\n2,1000000,3.5,4.5\\n")
replay=RecordingReplay(str(csv))
assert ui.timeline(replay,name="tape").kind=="timeline"
view=ui.recording(recorder,source=replay,name="tape")
assert view.kind=="desk" and [c.kind for c in view.children]==["tools","waveform","strip"]
assert view.children[1].device.channels==2 and view.children[2].children[0].device is replay
replay.seek(1)
rform=ui.Form(view)
rs=specs(rform)
assert any(s.get("view_id")=="tape_play" for s in rs if s["kind"]=="button")
assert any(s["kind"]=="timeline" and s["view_id"]=="tape" for s in rs)
assert rform.devices["tape_play"].flags()["enabled"] and not rform.devices["tape_pause"].flags()["enabled"]
rf=rform.fields({k:v.state() for k,v in rform.devices.items()})
assert any("file=trace.csv" in str(item) for item in rf) and any("cursor=1" in str(item) for item in rf)
only_toolbar=ui.button("Only",name="only_btn")
only_workspace=ui.value("Custom",name="custom_ws",value=7)
only_status=ui.value("State",name="custom_state",value="ready")
custom_view=ui.recording(recorder,source=replay,name="custom",toolbar=only_toolbar,
                         workspace=only_workspace,status=only_status)
assert custom_view.kind=="desk" and custom_view.children[0].children==(only_toolbar,)
assert custom_view.children[1] is only_workspace and custom_view.children[2].children==(only_status,)
shared_wave=Waveform(replay.values)
left=ui.recording(recorder,source=replay,wave=shared_wave,name="left")
right=ui.recording(recorder,source=replay,wave=shared_wave,name="right")
assert left.children[1].device is shared_wave and right.children[1].device is shared_wave
sform=ui.Form(ui.column(left,right))
ss=specs(sform)
assert [s["view_id"] for s in ss if s["kind"]=="waveform"]==["left_wave","right_wave"]
assert [s["view_id"] for s in ss if s["kind"]=="timeline"]==["left","right"]
assert list(k for k,v in sform.devices.items() if v is shared_wave)==["left_wave"]
assert list(k for k,v in sform.devices.items() if v is replay)==["left"]
assert len(sform.fields({k:v.state() for k,v in sform.devices.items()}))==3*len(sform.records["dashboard"])
print(json.dumps("Plot, parameter, table, meter, connection and replay reuse passed"))
''',"utf8")
assert run("python",reuse)=="Plot, parameter, table, meter, connection and replay reuse passed"
