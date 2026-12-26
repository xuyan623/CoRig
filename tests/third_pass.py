"""Third-pass candidate tests using real controls, files and hidden WebViews."""
import json
import os
from pathlib import Path
import subprocess
import sys
from evidence import workspace

kit=Path(sys.argv[1]).resolve(strict=True)
out=workspace()
sys.path.insert(0,str(kit/"sdk" if (kit/"sdk").is_dir() else Path(__file__).resolve().parents[1]/"sdk"))
os.environ.update(CORIG_DATA=str(out/"runtime"),CORIG_SCOPE=out.name)
from corig import ui
from corig.series import Series
from corig.replay import History
from corig.traffic import Loopback,Terminal
from corig.resources.serial import Serial


def cli(*args,failed=False):
    """Require a structured receipt with the expected exit status."""
    p=subprocess.run([kit/"corig.exe",*args],cwd=out,capture_output=True,timeout=80)
    assert bool(p.returncode)==failed,(args,(p.stdout+p.stderr).decode("utf8","replace")[:1200])
    return json.loads(p.stdout or p.stderr)


def history():
    """Sparse multi-file input, selected rows and reopened playback."""
    a,b=out/"a.csv",out/"b.csv"
    a.write_text("time,T,V\n1,20,3\n2,,4\n3,22,5\n")
    b.write_text("time,V,T\n2,6,11\n3,7,12\n")
    series=Series.from_csv({"a":a,"b":b},{"T":"C","V":"V"})
    segment=series.selection(["a.T","b.V"],start=1,end=3)
    assert len(segment.rows())==5 and segment.rows()[1]["value"] is None
    segment.export(out/"record.csv")
    player=History(out)
    assert "record.csv" in player.recordings()
    assert player.load("record.csv").rows()==segment.rows()
    player.playing=True
    player.advance(1000)
    assert player.state()["current"]["time"]==2
    try:Series.from_csv({"a":a},{"X":"V"})
    except ValueError as exc:assert "a.csv" in str(exc) and "X" in str(exc)
    else:raise AssertionError("Missing column silently accepted")


def transport():
    """Late bytes must not survive disconnect."""
    peer=Loopback(bytes.upper,delay_ms=25)
    port=Serial(simulation=peer)
    terminal=Terminal(port)
    port.open()
    terminal.send("ab")
    peer.advance(24)
    assert port.state()["rx_bytes"]==0
    peer.advance(1)
    assert terminal.state()["lines"]==["AB"]
    terminal.send("cd")
    port.close()
    port.open()
    peer.advance(50)
    assert port.state()["rx_bytes"]==0
    peer.inject(b"XY")
    assert port.state()["rx_hex"]=="5859"
    port.close()
    terminal.close()


def batch():
    """Independent drafts, delayed replies and only one failed target to retry."""
    sent=[]
    def write(key,values):
        sent.append(key)
        if key=="B" and sent.count("B")==1:raise ValueError("offline")
        if key!="C":return values
    grids={k:ui.ParameterGrid([ui.number("N",name="n")],None,lambda v,k=k:write(k,v)) for k in "ABC"}
    group=ui.ParameterBatch(grids)
    for i,g in enumerate(grids.values()):g.edit("n",i+1)
    group.preview("ABC")
    grids["B"].edit("n",4)
    try:group.commit()
    except ValueError:assert not sent
    else:raise AssertionError("Stale preview")
    group.preview("ABC")
    group.commit()
    assert [r["status"] for r in group.state()["rows"]]==["confirmed","failed","pending"]
    delayed=grids["C"]
    assert not delayed.resolve(delayed.ticket-1,{"n":9})
    delayed.resolve(delayed.ticket,{"n":3})
    group.commit(retry=True)
    assert sent==list("ABCB") and all(r["status"]=="confirmed" for r in group.state()["rows"])


history()
transport()
batch()
print("Selection, playback, loopback, delayed replies and retry passed")
assert cli("profile","resolve","--from","tool")["profile"]=="tool"
cli("profile","resolve","quick","--from","tool",failed=True)
creation=cli("new","app","--minimal","--profile","quick")
assert creation["theme"]=="dark" and creation["capabilities"]["verification"]
entry=out/"app/main.py"
guide=cli("describe","App.every","--guide")[0]["guide"]
entry.write_text(guide,"utf8")
assert cli("verify","app","--exercise","tick")["reports"][0]["asserted"]==[2]
# A whole millisecond interval need not be exact in binary floating point.
entry.write_text(guide.replace("0.1,tick","1.001,tick").replace("300)","3003)"),"utf8")
assert cli("verify","app","--exercise","tick")["reports"][0]["asserted"]==[2]
entry.write_text("""from corig import App,ui
app=App("Keys",window=ui.window(width=960,height=580))
grid=ui.parameter_table(ui.number("N",name="n"),read=lambda keys:{"n":0},write=dict,name="grid")
app.show(ui.workspace(center=grid,density="touch"))
app.exercise("type",("set","grid.n","42"),("state","grid.rows.0.value",42))
app.exercise("initial",("state","grid.rows.0.value",0))
app.run()
""","utf8")
checks=("verify","app","--exercise","type","--exercise","initial")
first=cli(*checks,"--reuse")
assert first["executed"]==2 and [r["exercise"] for r in first["reports"]]==["type","initial"]
assert first["reports"][0]["layers"]["visual"]=="captured"
assert first["reports"][0]["layers"]["business"]=="asserted"
again=cli(*checks,"--reuse","--output","export")
assert again["reused"] and again["executed"]==0
assert cli("verify","app","--evidence","export")["reused"]
assert cli("verify","app","--evidence","latest","--output","copy")["reused"]
assert (out/"copy/0/000.png").read_bytes()==(out/"export/0/000.png").read_bytes()
assert cli(*checks,"--fresh")["executed"]==2
cli(*checks,"--scenario","one",failed=True)
print("Keyed editing, separate exercises, clock, retained evidence and export passed")

entry.write_text("""from corig import App,ui
app=App("Input")
seen={}
def record(**values):seen.update(values)
panel_html='''<style>
[data-corig-id=scroll]{height:40px;overflow:auto;border:1px solid #888}
[data-corig-id=scroll] div{height:200px}
</style>
<button data-corig-id="key">Key</button>
<button data-corig-id="hover">Hover</button>
<div data-corig-id="scroll"><div>scroll</div></div>
<button data-corig-id="drag">Drag</button>
<script>
const key=document.querySelector("[data-corig-id=key]")
key.onkeydown=e=>{if(e.key==="Enter")corig.call("record",{key:"Enter"})}
document.querySelector("[data-corig-id=hover]").onpointerover=()=>corig.call("record",{hover:"yes"})
const scrollBox=document.querySelector("[data-corig-id=scroll]")
Object.defineProperty(scrollBox,"value",{get(){return String(scrollBox.scrollTop)}})
const drag=document.querySelector("[data-corig-id=drag]")
let x=0,total=0,captured=false
drag.onpointerdown=e=>{drag.setPointerCapture(e.pointerId);x=e.clientX;captured=drag.hasPointerCapture(e.pointerId)}
drag.onpointermove=e=>{if(drag.hasPointerCapture(e.pointerId)){total+=Math.abs(e.clientX-x);x=e.clientX}}
drag.onpointerup=e=>{if(drag.hasPointerCapture(e.pointerId))drag.releasePointerCapture(e.pointerId)
  corig.call("record",{drag:total+":"+captured})}
</script>'''
app.show(ui.custom(name="p",html=panel_html,state=lambda:seen,actions={"record":record}))
app.exercise("keys",("key","p.key","Enter"),("state","p.data.key","Enter"))
app.exercise("hover",("hover","p.hover","4,4"),("state","p.data.hover","yes"))
app.exercise("scroll",("scroll","p.scroll","0,40"),("value","p.scroll","40"))
app.exercise("drag",("focus","p.drag"),("drag","p.drag","2,3,12,3"),("state","p.data.drag","10:true"))
app.run()
""","utf8")
inputs=cli("verify","app","--size","960x540","--exercise","keys","--exercise","hover","--exercise","scroll","--exercise","drag")
assert len(inputs["reports"])==4 and [len(r["steps"]) for r in inputs["reports"]]==[2,2,2,3],inputs
instance=cli("run","app","--hidden","--receipt","nested/receipt.json")["app"]
try:
    cli("capture","--app",instance,"--output","nested/screens/pic.png")
    assert (out/"nested/screens/pic.png").is_file()
    error=cli("observe","--app",instance,"--size","960x170",failed=True)
    assert "200..2400" in str(error)
finally:
    cli("stop","--app",instance)
print("DOM key, hover, scroll, drag, hidden capture, viewport errors and nested outputs passed")

# A permanent alert and actions must share even a short viewport without overlap.
for theme in ("dark","light"):
    entry.write_text(f"""from corig import App,ui
app=App("Narrow",theme="{theme}")
actions=[ui.button(s,name=s) for s in ("Previous","Play","Pause","Next")]
app.show(ui.workspace(center=ui.row(*actions,widths=("auto",)*4),density="touch"))
app.error("Device disconnected")
app.run()
""","utf8")
    result=cli("verify","app","--size","640x240")
    assert result["verdict"]=="passed",result
print("Touch action rows and alert layout passed in both themes")

# Adaptive toolbars fold on measured overflow only: 700/760px containers fit
# the short row inline (below the old 780px strong fold), 120px does not, and
# widening back to 700px restores the inline extra without touching the outer toolbar.
entry.write_text("""from corig import App,ui
app=App("Nested")
width=ui.number("Width",name="width",value=700,min=100,max=1600,decimals=0)
inner=ui.box(ui.toolbar(ui.button("Primary",name="primary"),secondary=[ui.button("Extra",name="extra")]),width=lambda:int(width.value))
outer=ui.box(ui.toolbar(ui.button("Wide",name="wide_primary"),secondary=[ui.button("Wide extra",name="wide_extra")]),width=1300)
app.show(ui.column(width,inner,outer))
app.exercise("adaptive",("visible","extra"),("visible","wide_extra"),
             ("set","width","760"),("visible","extra"),
             ("set","width","120"),("hidden","extra"),
             ("set","width","700"),("visible","extra"))
app.run()
""","utf8")
responsive=cli("verify","app","--size","1440x900","--exercise","adaptive")
assert responsive["reports"][0]["steps_count"]==8,responsive
print("Nested adaptive folds only on measured overflow and restores inline on widening")

entry.write_text("""from corig import App,ui
app=App("Canvas")
wide=ui.switch("Wide",name="wide")
speed=ui.number("Speed",name="speed",value=10,width=lambda:320 if wide.value else 160)
panel=ui.custom(name="box",html='<b data-corig-id="label">Box</b>',
                width=lambda:320 if wide.value else 160,height=60,
                background=lambda:"surface" if wide.value else "warning")
board=ui.box(ui.canvas(width=800,height=800,scale="fit",items=[
    ui.place(ui.button("Tap",name="tap",width=800,height=800),x=0,y=0)]),width=1200,height=300)
app.show(ui.column(speed,wide,panel,board))
app.run()
""","utf8")
instance=cli("run","app","--hidden","--receipt","canvas/receipt.json")["app"]
try:
    tree=cli("ui","tree","--app",instance,"--size","1440x900")
    controls={c["id"]:c for c in tree["controls"]}
    tap=controls["tap"]
    assert 295<=tap["rect"][2]<=305 and 295<=tap["rect"][3]<=305,tap
    before=controls["speed"]["rect"][2],controls["box"]["rect"][2]
    cli("ui","set","wide","true","--app",instance)
    tree=cli("ui","tree","--app",instance,"--size","1440x900")
    after_controls={c["id"]:c for c in tree["controls"]}
    after=after_controls["speed"]["rect"][2],after_controls["box"]["rect"][2]
    assert after[0]>=before[0]+50 and after[1]>=before[1]+100,(before,after)
    assert not cli("inspect","--app",instance)["display_errors"]
finally:
    cli("stop","--app",instance)
print("Container fit scaling and live style updates passed")
