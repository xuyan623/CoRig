"""Run the toolkit's actual public recipe, including isolated installation."""
from pathlib import Path
import json
import re
from appearance import out, cli, events, env
import time

skills = out/"skills"
# The renamed default skill now occupies "corig": a pre-existing unrelated
# folder with that name must be preserved by both install and update.
conflict = out/"conflict-skills"
legacy = conflict/"corig"
legacy.mkdir(parents=True)
(legacy/"SKILL.md").write_text("legacy")
source = Path(cli("skill","path")["path"])
conflict_args = ("--dest",conflict)
assert cli("skill","status",*conflict_args)["status"]=="modified"
for operation in ("install","update"):
    cli("skill",operation,*conflict_args,error="Preserving")
    assert (legacy/"SKILL.md").read_text()=="legacy"
args = ("--dest",skills)
assert cli("skill","status",*args)["status"]=="missing"
folder = Path(cli("skill","install",*args)["path"])
assert folder==skills/"corig"
assert (source/"SKILL.md").read_bytes()==(folder/"SKILL.md").read_bytes()
assert cli("skill","update",*args)["status"]=="current"
assert cli("skill","install",*args)["status"]=="current"
# An empty pre-rename "corig-app" directory is retired by update.
(skills/"corig-app").mkdir()
assert cli("skill","update",*args)["status"]=="current"
assert not (skills/"corig-app").exists()
# Every shipped skill must be discoverable and work with relative links alone.
plugin=Path(cli("skill","plugin")["path"])
manifest=json.loads((plugin/".codex-plugin/plugin.json").read_bytes())
assert manifest["version"]==(plugin/"VERSION").read_text().strip()
tree=plugin/manifest["skills"]
expected={"app","create","modify","review","deliver","quick","tool","portable","product"}
assert list(tree.rglob("SKILL.md"))==[tree/"corig/SKILL.md"]
assert {p.stem for p in (tree/"corig/references/routes").glob("*.md")}==expected-{"app"}
for kind in expected:
    name="corig" if kind=="app" else "corig-"+kind
    branch=tree/"corig" if kind=="app" else tree/f"corig/references/routes/{kind}.md"
    assert Path(cli("skill","path",name)["path"])==branch
    text=(branch/"SKILL.md" if kind=="app" else branch).read_text("utf8")
    assert (f"name: {name}\n" in text if kind=="app" else text.startswith("# "))
    assert "IF " in text
    assert "多代理交接" not in text and "子代理" not in text and "主代理" not in text, name
    if kind!="app":assert "REQUIRE " in text and "FINISH " in text
    if kind in {"quick","tool","portable","product"}:assert "--profile "+kind in text
    for file in branch.rglob("*.md"):
        installed=skills/file.relative_to(tree)
        assert file.read_bytes()==installed.read_bytes()
        for link in re.findall(r"\]\(([^)#]+)",file.read_text("utf8")):
            for root,page in ((tree,file),(skills,installed)):
                target=(page.parent/link).resolve(strict=True)
                assert target.is_relative_to(root) and target.is_file()
# The pre-rename profile names remain accepted aliases for the new root.
for alias in ("app","corig-app"):
    resolved=cli("skill","status",alias,*args)
    assert Path(resolved["path"])==folder and resolved["status"]=="current",alias
assert Path(cli("skill","path")["path"])==tree/"corig"
assert Path(cli("skill","path","corig")["path"])==tree/"corig"
resolved=cli("skill","status","corig",*args)
assert Path(resolved["path"])==folder and resolved["status"]=="current"
assert "FORBID" in (skills/"corig/references/routes/review.md").read_text("utf8")
assert "禁止覆盖" in (skills/"corig/references/routes/create.md").read_text("utf8")
# One discoverable entry, eight routes, workflow and four specialist references.
api = tree/"corig/references/api"
assert (api/"index.md").is_file()
assert len([p for p in tree.rglob("*.md") if not p.is_relative_to(api)]) == 14
assert sorted(p.name for p in (tree/"corig/references").glob("*.md"))==[
    "customization.md","integration.md","interface.md","troubleshooting.md","workflow.md"]
main=(tree/"corig/SKILL.md").read_text("utf8")
assert len(main.encode())<3000
main+="\n"+(tree/"corig/references/workflow.md").read_text("utf8")
for flag in ("--brief","--guide","guide_kind","--evidence latest --impact","--declarations","--registered","--exercise"):
    assert flag in main, flag
for kind in ("create","modify","review","deliver"):
    assert "../../SKILL.md#公共规则" in (tree/f"corig/references/routes/{kind}.md").read_text("utf8")
# Result-led decisions from missing gaps, public-contract sufficiency, local
# conflict investigation, shortest verification and preserved profile boundaries.
for rule in ("尚缺的业务结果", "公开契约足以实现", "最小复现", "允许自定义",
             "最短可用路径", "未要求时不追加验证层、启动器检查或重复手工检查",
             "未经授权不接触真实设备", "CORIG_SCOPE"):
    assert rule in main, rule
for kind in ("quick","tool","portable","product"):
    assert "只依据生效配置追加检查，用户关闭的产物无需生成" in (
        tree/f"corig/references/routes/{kind}.md").read_text("utf8"), kind
assert len(main.encode())<9500
routed=main+"\n"+"\n".join(p.read_text("utf8") for p in (tree/"corig/references").glob("*.md"))
# Low-level contracts must stay reachable through the topic routes.
# structured verification reasons and UI option contracts stay in the index.
for rule in ("离线工作区只限制验证方式", "只用公开接口、常规 Python 或公开自定义视图",
             "不访问或改写 SDK 私有字段", "区分可丢弃的缓存", "History.append",
             "replace=True", "inspect --app", "--full", "--fields", "--since", "--limit",
             "--output", "$omitted", "observation", "remember", "delta",
             "unverified_reasons", "hardware", "--copy", "--reuse",
             "math.isclose(rel_tol=1e-9, abs_tol=1e-9)", "term.lines",
             "隐藏的自定义面板", "多点采样",
             "--steps", "JSON 字面量", "不求值表达式",
             "界面默认", "克制专业", "纯装饰", "帮助按需", "表格、矩阵或共享曲线",
             "空间归属", "不为通过检查添加无业务内容", "截图只证明画面",
             "关闭自己启动的实例", "not_covered", "inactive_tab",
             "capture_stable", "capture_retries", "Surface 尺寸失配", "最多 3 次",
             "--pages list", "visited_pages", "unvisited_pages", "reason=not_selected",
             "tabs-only", "ui.modes", "visibility_mismatch", "unexpected_hidden"):
    assert rule in routed, rule
# Low-level safety details live in the referenced skill files; the short main skill routes to them.
all_skill = "\n".join(p.read_text("utf8") for p in (tree/"corig").rglob("*.md"))
for rule in (".corig-history.lock", "冲突/重试", "inode"):
    assert rule in all_skill, rule
references = tree/"corig/references"
interface = (references/"interface.md").read_text("utf8")
for rule in ("ui.file", "name_browse", "ui.plot", "corig.signals.Series", "ui.log",
             "tools=False", "HistoryChart", "configure", "channel_meta", "Waveform", "cleared",
             "克制专业", "应用名", "纯装饰", "帮助按需", "主要数据和主要操作",
             "表格、矩阵或共享曲线", "空间归属", "不靠关闭检查", "无业务内容的标题",
             "可关闭", "旧绕行", "ParameterGrid", "search_text", "search_extra",
             "visible_keys", "set_filter", "clear_filter", "parameter_table",
             "filters=False", "receive_controls", "transmit_controls", "log_tools",
             "ui.badge", "data-corig-id", "bind(source)", "follow(tail=None)",
             "History.load", "available", "snapshot", "Waveform.bind", "themes.audit",
             "themes.contrast", "select(name, reference)", "fft(key)", "ui.receive_status",
             "ui.settings", "ui.shell", "Only one ui.settings() entry is allowed per window",
             "36px", "obscured", "history_channels", "history_toolbar", "history_stats",
             "waveform_channels", "waveform_toolbar", "min_column_width", "grid_column_min",
             "ui.instrument", "data-corig-scope", "data-corig-name", "chart.plot",
             "panel.<instance>.pause", "duplicate_control", "Ambiguous panel control",
             "panel.plot.pause", "plot_actions", "let corig", "theme set --app",
             "ui.modes", "mode.N", "visibility_mismatch", "unexpected_hidden", "--pages all"):
    assert rule in interface, rule
integration = (references/"integration.md").read_text("utf8")
for rule in ("History.append", "replace=True", "Recorder.start", "state_summary",
             "read_state", "inspect --app", "--fields", "--full", "--since", "--limit",
             "--output", "$omitted", "observation", ".corig-history.lock", "TEMP",
             "冲突/重试", "RecordGroup.start", "Series.export", "inode",
             "CreateFileW", "FILE_SHARE_READ", "PermissionError", "busy",
             "Windows", "POSIX", "unsynced", "unsafe", "History.load",
             "Job.state()", "worker_alive", "busy: key",
             "TimeoutError('Job timed out')", "Service.close", "BaseException"):
    assert rule in integration, rule
customization = (references/"customization.md").read_text("utf8")
for rule in ('mode="fill"', "embedded", "padding", "overflow", "data-density", "data-theme", "hidden", "多点采样", "可关闭", "空间归属", "无业务占位", "CustomEvent", "window.rigTheme", "palettechange", "data-corig-scope", "data-corig-name", "corig.call(method, args, sourceElement)", "duplicate_control", "Conflicting panel scopes", "Ambiguous panel control", "window.rigTheme=palette", "plot_actions", "Unknown embedded plot scope", "Supply at least one embedded plot controller", "theme set --app", "let corig", "size/radius/spacing/control_height"):
    assert rule in customization, rule
troubleshooting = (references/"troubleshooting.md").read_text("utf8")
for rule in ("unverified_reasons", "not_ready", "hidden", "not_operable",
             "offscreen_or_scrolled", "panel_error", "obscured", "hardware",
             "History.append", "replace=True", "remember", "delta", "same", "changed",
             "math.isclose", "--copy", "term.lines", "多点采样", ".corig-history.lock",
             "may remain", "--steps", "steps_sha256", "exercise=null",
             "Exercise step N", "stage=interaction", "Windows", "POSIX", "busy",
             "unsynced", "unsafe", "Invalid --steps path", "NaN/Infinity",
             "正常 verify 字段", "篡改", "空间归属", "旧框架", "离线工作区",
             "ParameterGrid.search", "ui.badge", "receive_controls", "chart.bind(source)",
             "follow(tail)", "Selection.zoom", "Waveform.bind(source)", "ui.settings()",
             "Only one ui.settings() entry is allowed per window", "ui.shell(..., settings=True)",
             "36px", "obscured", "Toast", "not_covered", "inactive_tab",
             "capture_stable", "capture_retries", "expected_image_size", "最多 3 次",
             "--state_access", "--conditions", "--choices", "ui.alarms",
             "Unsupported style: name", "Unknown state field", "migrate apply",
             "operability", "lock_kind", "lock_reason", "requested_size",
             "layout_version", "observed_revision", "revision", "partial 退出 0",
             "window.rigTheme", "palettechange", "verification.pages", "pages list",
             "unvisited_pages", "not_selected", "via=declared", "--targets",
             "Panel.invoke(method, payload, scope='')", "plot_actions", "let corig",
             "theme set --app", "ui.modes", "layout.modes", "mode.N",
             "visibility_mismatch", "unexpected_hidden", "Verification evidence is busy",
             "6 次并发×12 页"):
    assert rule in troubleshooting, rule
for kind, rule in (("create", "History.append"), ("modify", "replace=True"),
                   ("modify", "--copy"), ("modify", "isclose"),
                   ("modify", "--steps"),
                   ("tool", "History.append"), ("review", "hardware=uncovered"),
                   ("review", "--copy"), ("review", "--steps")):
    assert rule in (tree/f"corig/references/routes/{kind}.md").read_text("utf8"), (kind, rule)
for kind, rules in (
    ("create", ("克制专业", "可关闭", "真实设备")),
    ("modify", ("操作习惯", "明确定制", "旧框架", "绕行", "过检查", "空间归属")),
    ("review", ("显式要求", "纯装饰", "帮助按需", "主要数据/操作", "空间归属", "旧框架", "不按固定禁标题", "真实设备")),
):
    text = (tree/f"corig/references/routes/{kind}.md").read_text("utf8")
    for rule in rules:
        assert rule in text, (kind, rule)
# Distinguish fragments requiring caller inputs from complete recipes.
brief=cli("describe","App.service","--brief","--guide")[0]
assert brief["signature"] and brief["guide_kind"]=="fragment" and brief["imports"] and brief["requires"]
assert cli("describe","App.service","--brief","--examples")[0]["example"]
button_guide = cli("describe","button","--brief","--guide")[0]
assert button_guide["guide_kind"]=="fragment" and button_guide["guide"] and button_guide["imports"]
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
# Exact old branch names include an interrupted empty directory, an edited page and unrelated files.
assert {p.name for p in skills.glob("corig-*")}==set()
for kind in expected-{"app"}:
    (skills/("corig-"+kind)).mkdir()
assert cli("skill","status",*args)["status"]=="outdated"
assert cli("skill","update",*args)["status"]=="current"
assert {p.name for p in skills.glob("corig-*")}==set()
foreign=skills/"corig-tool"
foreign.mkdir()
(foreign/"mine").write_text("local")
assert cli("skill","update",*args)["legacy"]=={"corig-tool":"preserved"}
assert (foreign/"mine").read_text()=="local"
(folder/"SKILL.md").write_text("local")
cli("skill","update",*args,error="Preserving")
assert (legacy/"SKILL.md").read_text()=="legacy" and (folder/"SKILL.md").read_text()=="local"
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
