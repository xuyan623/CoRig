"""Run the bundled skill's actual public recipe, including isolated installation."""
from pathlib import Path
import json
import re
from appearance import out, cli, events, env
import time

skills = out/"skills"
old = skills/"corig"
old.mkdir(parents=True)
(old/"SKILL.md").write_text("legacy")
source = Path(cli("skill","path")["path"])
args = ("--dest",skills)
assert cli("skill","status",*args)["status"]=="missing"
folder = Path(cli("skill","install",*args)["path"])
assert (source/"SKILL.md").read_bytes()==(folder/"SKILL.md").read_bytes()
assert cli("skill","update",*args)["status"]=="current"
assert cli("skill","install",*args)["status"]=="current"
guide = (folder/"references/composition.md").read_text("utf8")
entry = out/"main.py"
entry.write_text(re.search(r"```python\n(.*?)```",guide,re.S)[1],"utf8")
(folder/"SKILL.md").write_text("local")
cli("skill","update",*args,error="Preserving")
assert (old/"SKILL.md").read_text()=="legacy" and (folder/"SKILL.md").read_text()=="local"
# Exercise the launcher without writing into the actual user's skills directory.
env["USERPROFILE"] = str(out/"isolated")
location = Path(cli("skill","status")["path"])
assert location.is_relative_to(out/"isolated")
launcher = cli("launcher","--hidden")["app"]
try:
    cli("call","choose","kind=skill",app=launcher)
    for _ in range(30):
        if (location/"SKILL.md").is_file():
            break
        time.sleep(.1)
    assert cli("skill","status")["status"]=="current"
    cli("capture","--output",out/"launcher.png",app=launcher)
finally:
    cli("stop",app=launcher)
assert cli("search","curves") and cli("examples","curves")
assert "plot" in cli("inspect","curves","--views")
info = cli("run",entry,"--hidden")
app = info["app"]
try:
    assert cli("status","wave.received",app=app)["wave.received"]==0
    cli("batch","wave.pause","wave.zoom window=256",app=app)
    state = cli("status","wave",app=app)["wave"]
    assert state["paused"] and state["window"]==256
    assert not cli("capture","--output",out/"scope.png",app=app)["shows"]
    cli("call","wave.resume",app=app)
    assert not cli("inspect",app=app)["display_errors"]
finally:
    cli("stop",app=app)
(out/"results.json").write_text(json.dumps(events,indent=2),"utf8")
print("Skill install, edit protection, public Python recipe and hidden interaction passed")
