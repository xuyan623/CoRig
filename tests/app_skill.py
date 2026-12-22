"""Run the toolkit's actual public recipe, including isolated installation."""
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
# Every shipped skill must be discoverable and work with relative links alone.
plugin=Path(cli("skill","plugin")["path"])
manifest=json.loads((plugin/".codex-plugin/plugin.json").read_bytes())
assert manifest["version"]==(plugin/"VERSION").read_text().strip()
tree=plugin/manifest["skills"]
expected={"app","create","modify","review","deliver","quick","tool","portable","product"}
assert {p.parent.name for p in tree.glob("*/SKILL.md")}=={"corig-"+k for k in expected}
for kind in expected:
    name="corig-"+kind
    branch=tree/name
    assert Path(cli("skill","path",name)["path"])==branch
    text=(branch/"SKILL.md").read_text("utf8")
    assert f"name: {name}\n" in text and "IF " in text
    if kind!="app":assert "REQUIRE " in text and "FINISH " in text
    if kind in {"quick","tool","portable","product"}:assert "--profile "+kind in text
    for file in branch.rglob("*.md"):
        installed=skills/file.relative_to(tree)
        assert file.read_bytes()==installed.read_bytes()
        for link in re.findall(r"\]\(([^)#]+)",file.read_text("utf8")):
            for root,page in ((tree,file),(skills,installed)):
                target=(page.parent/link).resolve(strict=True)
                assert target.is_relative_to(root) and target.is_file()
assert "FORBID" in (skills/"corig-review/SKILL.md").read_text("utf8")
assert "禁止覆盖" in (skills/"corig-create/SKILL.md").read_text("utf8")
# Keep nine entries and four references, with gap-driven queries and stop conditions.
assert len(list(tree.rglob("*.md")))==13
assert sorted(p.name for p in (tree/"corig-app/references").glob("*.md"))==[
    "customization.md","integration.md","interface.md","troubleshooting.md"]
main=(tree/"corig-app/SKILL.md").read_text("utf8")
for flag in ("--brief","--guide","guide_kind","--evidence latest --impact","--declarations","--registered","--exercise"):
    assert flag in main, flag
for kind in ("create","modify","review","deliver"):
    assert "../corig-app/SKILL.md#公共规则" in (tree/f"corig-{kind}/SKILL.md").read_text("utf8")
# Result-led decisions from missing gaps, public-contract sufficiency, local
# conflict investigation, shortest verification and preserved profile boundaries.
for rule in ("尚缺的业务结果", "公开契约足以实现", "最小复现", "允许自定义",
             "最短可用路径", "未要求时不追加验证层、启动器检查或重复手工检查",
             "未经授权不接触真实设备", "CORIG_SCOPE"):
    assert rule in main, rule
for kind in ("quick","tool","portable","product"):
    assert "只依据生效配置追加检查，用户关闭的产物无需生成" in (
        tree/f"corig-{kind}/SKILL.md").read_text("utf8"), kind
# Round 5 entries: bounded observation, safe history, dynamic channels,
# structured verification reasons and UI option contracts stay in the index.
for rule in ("离线工作区只限制验证方式", "只用公开接口、常规 Python 或公开自定义视图",
             "不访问或改写 SDK 私有字段", "区分可丢弃的缓存", "History.append",
             "replace=True", "inspect --app", "--full", "--fields", "--since", "--limit",
             "--output", "$omitted", "observation", "remember", "delta",
             "unverified_reasons", "hardware", "--copy", "--reuse",
             "math.isclose(rel_tol=1e-9, abs_tol=1e-9)", "term.lines",
             "隐藏的自定义面板", "多点采样", ".corig-history.lock", "冲突/重试", "inode",
             "--steps", "steps_sha256", "exercise=null", "Exercise step N",
             "JSON 字面量", "不求值表达式", "stage=interaction", "Windows", "POSIX",
             "busy", "unsynced", "unsafe", "History.load", "Invalid --steps path",
             "NaN/Infinity", "正常 verify 字段", "篡改"):
    assert rule in main, rule
references = tree/"corig-app/references"
interface = (references/"interface.md").read_text("utf8")
for rule in ("ui.file", "name_browse", "ui.plot", "corig.signals.Series", "ui.log",
             "tools=False", "HistoryChart", "configure", "channel_meta", "Waveform", "cleared"):
    assert rule in interface, rule
integration = (references/"integration.md").read_text("utf8")
for rule in ("History.append", "replace=True", "Recorder.start", "state_summary",
             "read_state", "inspect --app", "--fields", "--full", "--since", "--limit",
             "--output", "$omitted", "observation", ".corig-history.lock", "TEMP",
             "冲突/重试", "RecordGroup.start", "Series.export", "inode",
             "CreateFileW", "FILE_SHARE_READ", "PermissionError", "busy",
             "Windows", "POSIX", "unsynced", "unsafe", "History.load"):
    assert rule in integration, rule
customization = (references/"customization.md").read_text("utf8")
for rule in ('mode="fill"', "embedded", "padding", "overflow", "data-density", "data-theme", "hidden", "多点采样"):
    assert rule in customization, rule
troubleshooting = (references/"troubleshooting.md").read_text("utf8")
for rule in ("unverified_reasons", "not_ready", "hidden", "not_operable",
             "offscreen_or_scrolled", "panel_error", "obscured", "hardware",
             "History.append", "replace=True", "remember", "delta", "same", "changed",
             "math.isclose", "--copy", "term.lines", "多点采样", ".corig-history.lock",
             "may remain", "--steps", "steps_sha256", "exercise=null",
             "Exercise step N", "stage=interaction", "Windows", "POSIX", "busy",
             "unsynced", "unsafe", "Invalid --steps path", "NaN/Infinity",
             "正常 verify 字段", "篡改"):
    assert rule in troubleshooting, rule
for kind, rule in (("create", "History.append"), ("modify", "replace=True"),
                   ("modify", "--copy"), ("modify", "isclose"),
                   ("modify", "--steps"),
                   ("tool", "History.append"), ("review", "hardware=uncovered"),
                   ("review", "--copy"), ("review", "--steps")):
    assert rule in (tree/f"corig-{kind}/SKILL.md").read_text("utf8"), (kind, rule)
# Distinguish fragments requiring caller inputs from complete recipes.
brief=cli("describe","App.service","--brief","--guide")[0]
assert brief["signature"] and brief["guide_kind"]=="fragment" and brief["imports"] and brief["requires"]
assert cli("describe","App.service","--brief","--examples")[0]["example"]
assert cli("describe","button","--brief","--guide")[0]["guide_kind"]=="recipe"
# Gap queries offer corrections, and explicit creation never overwrites a project.
found=cli("find","curves")
assert "curves" in found["resources"]
unknown=cli("describe","plot","readuot","--brief","--guide")[-1]
assert unknown["error"]=="unknown" and "readout" in unknown["suggestions"]
created=out/"created"
made=cli("new",created,"--minimal","--profile","quick","--set","shortcut=false")
assert made["profile"]=="quick" and made["launcher"] is None and Path(made["entry"]).is_file()
original=Path(made["entry"]).read_bytes()
cli("new",created,"--minimal",error="Project path exists")
assert Path(made["entry"]).read_bytes()==original
# Declared exercises are listed by --registered but only count after --exercise runs them.
declared=out/"declared.py"
declared.write_text("""from corig import App, ui
app = App("Declared")
item = ui.button("Reset", name="reset")
app.show(item)
app.exercise("press", ("click", "reset"), ("state", "reset.value", 1))
app.run()
""","utf8")
listed=cli("verify",declared,"--registered")["reports"][0]
assert "press" in listed["registered"]["exercises"]
assert listed["layers"]["business"]=="uncovered"
parsed=cli("verify",declared,"--declarations")
assert parsed["rendered"] is False and "press" in parsed["declarations"]["exercises"]
ran=cli("verify",declared,"--exercise","press")["reports"][0]
assert ran["layers"]["business"]=="asserted" and ran["asserted"]==[2]
impact=cli("verify",declared,"--evidence","latest","--impact")
assert impact["executed"]==0 and impact["reused"]
assert impact["reports"][0]["layers"]["business"]=="asserted"
entry = out/"main.py"
entry.write_text(cli("describe","resource.curves","--guide")[0]["guide"],"utf8")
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
print("Skill install, edit protection, profile creation, gap queries, public Python recipe, evidence reuse and hidden interaction passed")
