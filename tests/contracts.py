"""Exercise the final toolkit without Lab, hardware, installation or project fixtures."""
import json
import os
from pathlib import Path
import shutil
import subprocess
import sys
from evidence import workspace

kit=Path(sys.argv[1]).resolve(strict=True)
out=workspace()
env=dict(os.environ,CORIG_DATA=str(out/"data"),CORIG_SCOPE=out.name,USERPROFILE=str(out/"user"))


def cli(*args,failed=False):
    """Require JSON and check the exit code separately from coverage."""
    p=subprocess.run([kit/"corig.exe",*args],cwd=out,capture_output=True,env=env,timeout=100)
    assert p.returncode==int(failed),(args,p.stderr[-600:],p.stdout[:450])
    return json.loads(p.stdout)


# Newly exposed SDK members require no catalog registration or Python in PATH.
caps=cli("capabilities")
assert {"RecordingReplay","RecordingReplay.step","Service","signals.Series"}<=set(caps["runtime"])
for name in ("ui.value","runtime.RecordingReplay","resource.curves"):
    row=cli("describe",name,"--contract")[0]
    assert row["identity"]==name and row["signature"]
    assert {"category","aliases","behavior","composition","state","actions","interaction",
            "verification","style","presentation","lifecycle","limitations","example"}<=set(row)
    assert cli("describe",name,"--signature")[0]==dict(name=row["name"],signature=row["signature"])
    brief=cli("describe",name,"--brief","--interaction","--behavior")[0]
    assert all(row[key]==value for key,value in brief.items())
    if name=="ui.value":assert {"unit_style","value_style"}<=set(row["style"])
assert cli("inspect","runtime.RecordingReplay")["name"]=="RecordingReplay"
assert "step" in cli("describe","RecordingReplay","--interaction")[0]["interaction"]["methods"]

# A local resource and its transitive dependencies must agree across all consumers.
project=out/"review"
cli("new",project,"--minimal","--profile","quick","--set","verification=standard","--set","shortcut=false")
entry=project/"main.py"
resource=project/"resources/curves"
shutil.copytree(kit/"resources/curves",resource)
source=cli("describe","ui.button","--guide")[0]["guide"]
entry.write_text("from corig.resources.curves import Curves\n"+source,"utf8")
actual=cli("project","inspect",project,"--capabilities")["resources"]
assert "curves" in actual and "waveform" in actual,actual
assert cli("diagnose",project)["resources"]==actual==cli("check",project)["resources"]
assert sorted(cli("bundle",project,"--output",out/"bundle")["resources"])==actual
assert "curves" in cli("capabilities","--project",project)["resources"]
first=cli("verify",project,"--exercise","press","--output","first")["reports"][0]
assert first["scope"]["policy"]=="standard" and first["scope"]["responsive"] and first["pages"]>1
assert first["layers"]["business"]=="asserted"
assert cli("verify",project,"--evidence","first")["reused"]
entry.write_text(entry.read_text().replace("app.run()", 'app.exercise("other",("click","reset"))\napp.run()'))
diff=cli("verify",project,"--evidence","first","--impact")["reports"][0]
assert diff["changed_exercises"]==["other"] and diff["layers"]["business"]=="asserted"
assert diff["rerun"]==["static"]
with (resource/"__init__.py").open("a",encoding="utf8") as f:f.write("\n# revised driver\n")
diff=cli("verify",project,"--evidence","first","--impact")["reports"][0]
assert "resources/curves/__init__.py" in diff["changed"] and "business" in diff["rerun"]
entry.write_text(entry.read_text().replace("app.run()", 'app.exercise("bad",("file","absent.csv","text"))\napp.run()'))
failure=cli("verify",project,"--exercise","bad","--size","960x540",failed=True)["reports"][0]
assert failure["stage"]=="data" and failure["layers"]["data"]=="failed",failure
# A failed state assertion and a failed export must not be confused.
entry.write_text(entry.read_text().replace('("file","absent.csv","text")','("state","reset.value",99)'))
failure=cli("verify",project,"--exercise","bad","--size","960x540",failed=True)["reports"][0]
assert failure["stage"]=="business" and failure["layers"]["business"]=="failed"
full=out/"product"
cli("new",full,"--profile","product","--minimal","--set","shortcut=false","--set","portable=false",
    "--set","archive=false","--set",'locales=["en-US"]')
(full/"main.py").write_text(source,"utf8")
report=cli("verify",full,"--output","product-review")["reports"][0]
actual=json.loads((out/"product-review/0/report.json").read_bytes())
assert {(r["theme"],r["language"]) for r in actual if r["theme"]}=={
    (theme,locale) for theme in ("dark","light") for locale in ("zh-CN","en-US")}
assert cli("verify",full,"--size","960x540")["reports"][0]["pages"]==1

# Resource contracts use the static constructor signature and real import line.
wave=cli("describe","waveform","--contract")[0]
assert wave["imports"]=="from corig.resources.waveform import Waveform",wave["imports"]
assert wave["requires"]==["source"],wave["requires"]
assert cli("describe","waveform","--imports")[0]["imports"]==wave["imports"]
assert cli("describe","waveform","--requires")[0]["requires"]==["source"]

# Runtime contracts expose readable state, actions, callable events and replacement guidance.
runtime_cases=(
    ("runtime.Transaction",{"pending","acknowledged"},{"request","acknowledge","resolve","reject","cancel"},{"request","acknowledge","resolve"}),
    ("RecordingReplay",{"cursor","total","playing","error"},{"play","pause","step","seek","set_speed"},{"step","seek","set_speed"}),
    ("ParameterGrid",{"ticket","pending","rows","actual","failures"},{"connect","write","read_rows","retry_failed","resolve","cancel"},{"connect","retry_failed","write"}),
    ("runtime.series",{"clock","units","segments","selected"},{"append","segment","selection","view"},set()),
)
for name,states,actions,methods in runtime_cases:
    row=cli("describe",name,"--contract")[0]
    assert states<=set(row["state"]),(name,row["state"])
    assert actions<=set(row["actions"]),(name,row["actions"])
    assert methods<=set(row["interaction"]["methods"]),(name,row["interaction"])
    assert row["lifecycle"] and "No separate lifecycle" not in row["lifecycle"],(name,row["lifecycle"])
    assert "replace" in row["composition"].lower() or "share" in row["composition"].lower(),(name,row["composition"])
assert cli("describe","runtime.parameters","--provides")[0]["provides"]=="corig.ui.ParameterGrid"
assert "run" not in cli("describe","App.post","--actions")[0]["actions"]
assert "on_done" in cli("describe","transaction","--events")[0]["events"]
assert "cursor" in cli("describe","RecordingReplay","--state")[0]["state"]
assert "resolve" in cli("describe","transaction","--actions")[0]["actions"]
assert "replace" in cli("describe","RecordingReplay","--composition")[0]["composition"].lower()

# Entries without a dedicated recipe still provide dependency imports and a use case.
post=cli("describe","App.post","--brief","--guide")[0]
assert "from corig import App" in post["guide"] and "app.post(" in post["guide"],post
alarms_update=cli("describe","Alarms.update","--brief","--guide")[0]
assert "from corig.alarms import Alarms" in alarms_update["guide"] and "Alarms.update" in alarms_update["guide"],alarms_update
recorder=cli("describe","recorder","--brief","--guide")[0]
assert "from corig.resources.recorder import Recorder" in recorder["guide"] and "Recorder()" in recorder["guide"],recorder

# Common runtime recipes are executable and assert behavior through the real verifier.
recipe_root=out/"contracts-recipes"
def run_recipe(name,exercises):
    folder=recipe_root/name.replace(".","_")
    folder.mkdir(parents=True,exist_ok=True)
    entry=folder/"main.py"
    guide=cli("describe",name,"--guide")[0]["guide"]
    entry.write_text(guide,"utf8")
    args=["verify",entry,"--size","960x540"]
    for exercise,_ in exercises:
        args+=["--exercise",exercise]
    result=cli(*args)
    assert result["ok"] and len(result["reports"])==len(exercises),(name,result)
    for report,(exercise,count) in zip(result["reports"],exercises):
        assert report["ok"] and len(report["steps"])==count,(name,exercise,report.get("stage"),report.get("examples"),report.get("steps"))
        assert report["verdict"]!="failed",(name,exercise,report)

run_recipe("runtime.transaction",[("success",5),("rejected",4)])
run_recipe("runtime.series.Series",[("segment",2)])
run_recipe("runtime.Parameters",[("confirm",6)])
run_recipe("runtime.ParameterGrid",[("apply",7)])
run_recipe("runtime.parameter_grid",[("async",10)])
run_recipe("runtime.ParameterBatch",[("batch",8)])
run_recipe("runtime.RecordingReplay",[("step",6)])
run_recipe("runtime.History",[("loaded",3)])
run_recipe("resource.waveform",[("snapshot",2)])
print("Scoped contracts, dependency parity, saved policy, isolated evidence, fallback guides and runtime recipes passed.")
