"""Exercise checkpoints, value/state waits, computed styles and strict step arguments."""
import json
import os
from pathlib import Path
import subprocess
import sys

from evidence import workspace

kit=Path(sys.argv[1]).resolve(strict=True)
exe=kit if kit.is_file() else kit/"corig.exe"
out=workspace()
env=dict(os.environ,CORIG_DATA=str(out/"data"),CORIG_SCOPE=out.name,
         USERPROFILE=str(out/"user"),LOCALAPPDATA=str(out/"profile"))


def cli(*args,failed=False):
    p=subprocess.run([exe,*args],cwd=out,env=env,capture_output=True,timeout=120)
    payload=json.loads(p.stdout) if p.stdout.strip() else None
    if failed:
        assert p.returncode and payload is not None,(args,p.stderr.decode("utf8","replace")[-800:],p.stdout[:400])
        return payload
    assert p.returncode==0,(args,p.stderr.decode("utf8","replace")[-800:],p.stdout[:400])
    return payload


project=out/"project"
project.mkdir()
entry=project/"main.py"
entry.write_text("""from corig import App, ui
import threading

app=App("Steps",theme_switch=False)
note=ui.text("Note",name="note",value="idle")
count=ui.number("Count",name="count",value=0,min=0,max=100)
gate=ui.value("State",name="gate",value="idle",color="#00ff00",font_size=18,font_weight=700)
target=ui.number("Target",name="target",value=0,min=0,max=100,enabled=lambda:note.value=="ready")
extra=ui.value("Extra",name="extra",value="shown",visible=lambda:note.value=="ready")
go=ui.button("Go",name="go")

def finish():
    note.set_state("ready")
    count.set_state(42)
    gate.set_state("ready")

@go.on_click
def run():
    note.set_state("waiting")
    timer=threading.Timer(0.18,lambda:app.post(finish))
    timer.daemon=True
    timer.start()

app.show(ui.column(note,count,gate,target,extra,go))
app.exercise("flow",
    ("checkpoint","before-edit"),
    ("value","note","idle"),
    ("locked","target",True),
    ("enabled","target",False),
    ("hidden","extra"),
    ("style","gate","color","rgb(0, 255, 0)"),
    ("style","gate","fontSize","18px"),
    ("style","gate","fontWeight","700"),
    ("click","go"),
    ("wait_value","note","ready",2000),
    ("wait_value","count","42.00",2000),
    ("wait_locked","target",False,2000),
    ("wait_enabled","target",True,2000),
    ("wait_visible","extra",2000),
    ("locked","target",False),
    ("enabled","gate",True),
    ("visible","extra"),
    ("checkpoint","after-ready"),
    ("state","go.value",1))
app.exercise("bad_bool",("locked","target","true"))
app.exercise("bad_style",("style","gate","color","rgb(1, 2, 3)"))
app.exercise("bad_property",("style","gate","opacity","1"))
app.exercise("bad_timeout",("wait_value","note","ready",0))
app.exercise("bad_checkpoint",("checkpoint",""))
app.exercise("timeout",("wait_value","note","never",60))
app.exercise("fail_after_checkpoint",("checkpoint","before-fail"),("style","gate","color","rgb(1, 2, 3)"))
app.run()
""","utf8")

flow=cli("verify",entry,"--exercise","flow","--size","960x540","--output",out/"proof","--reuse")
assert flow["ok"] and flow["verdict"]=="passed" and flow["executed"]==1,flow
report=flow["reports"][0]
assert report["verdict"]=="passed" and report["pages"]==3,report
assert report["checkpoints"]==[{"label":"before-edit","file":"001.png"},
                               {"label":"after-ready","file":"002.png"}],report["checkpoints"]
folder=out/"proof"/"0"
assert (folder/"000.png").is_file()
before=(folder/"001.png").read_bytes()
after=(folder/"002.png").read_bytes()
assert before.startswith(b"\x89PNG\r\n\x1a\n") and after.startswith(b"\x89PNG\r\n\x1a\n")
assert before!=after
gallery=json.loads((folder/"report.json").read_text("utf8"))
assert len(gallery)==3 and gallery[0]["file"]=="000.png"
assert gallery[1]["kind"]=="checkpoint" and gallery[1]["label"]=="before-edit" and gallery[1]["file"]=="001.png"
assert gallery[2]["kind"]=="checkpoint" and gallery[2]["label"]=="after-ready" and gallery[2]["file"]=="002.png"
html=(folder/"index.html").read_text("utf8")
assert "before-edit" in html and "after-ready" in html
steps=report["steps"]
assert len(steps)==19,steps
checkpoints=[step for step in steps if step["action"]=="checkpoint"]
assert [step["file"] for step in checkpoints]==["001.png","002.png"]
assert [step["label"] for step in checkpoints]==["before-edit","after-ready"]
assert steps[8]["action"]=="click" and steps[9]["action"]=="wait_value" and steps[9]["target"]=="note"
assert report["layers"]["business"]=="asserted" and report["layers"]["visual"]=="captured",report["layers"]
assert 2 in report["asserted"] and 10 in report["asserted"] and 12 in report["asserted"]
assert 1 not in report["asserted"] and 18 not in report["asserted"]

again=cli("verify",entry,"--exercise","flow","--size","960x540","--reuse","--output",out/"proof2")
assert again["reused"] and again["executed"]==0,again
assert again["reports"][0]["checkpoints"]==report["checkpoints"]
assert (out/"proof2"/"0"/"001.png").read_bytes()==before
assert (out/"proof2"/"0"/"002.png").read_bytes()==after

check=cli("verify",entry,"--evidence",out/"proof","--issues")
assert check["ok"] and check["verdict"]=="passed" and not check["reports"],check
exported=cli("verify",entry,"--evidence",out/"proof","--output",out/"export")
assert exported["ok"] and (out/"export"/"0"/"001.png").read_bytes()==before
assert (out/"export"/"0"/"002.png").read_bytes()==after

for name,stage,text in (
    ("bad_bool","interaction","boolean"),
    ("bad_style","visual","rgb(0, 255, 0)"),
    ("bad_property","visual","Unknown style property"),
    ("bad_timeout","interaction","timeout 1..30000"),
    ("bad_checkpoint","render","nonempty label"),
    ("timeout","interaction","expected 'never'"),
):
    bad=cli("verify",entry,"--exercise",name,"--size","960x540","--output",out/name,failed=True)
    row=bad["reports"][0]
    assert row["ok"] is False and row["verdict"]=="failed" and row["stage"]==stage,(name,row)
    expected_key="visual" if stage=="render" else stage
    assert row["layers"][expected_key]=="failed",(name,row["layers"])
    assert text in row["examples"][0]["error"],(name,row["examples"])

failed=cli("verify",entry,"--exercise","fail_after_checkpoint","--size","960x540",
           "--output",out/"fail-check",failed=True)
row=failed["reports"][0]
assert row["stage"]=="visual" and row["pages"]==0,row
assert row["checkpoints"]==[{"label":"before-fail","file":"checkpoints/001.png"}],row["checkpoints"]
assert row["steps"][0]["action"]=="checkpoint" and row["steps"][0]["file"]=="checkpoints/001.png"
assert (Path(row["output"])/"checkpoints"/"001.png").read_bytes().startswith(b"\x89PNG\r\n\x1a\n")

(out/"proof"/"0"/"001.png").write_bytes(b"changed")
tampered=cli("verify",entry,"--evidence",out/"proof",failed=True)
assert tampered["verdict"]=="failed" and "Evidence files changed" in str(tampered["reports"][0]["examples"]),tampered
print("Exercise checkpoints, waits, computed styles and validation passed")
