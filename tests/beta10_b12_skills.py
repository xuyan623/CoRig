"""Verify packaged authoring skills against the real candidate CLI.

Run against a candidate toolkit root or executable:
    python -B tests/beta10_b12_skills.py <kit-root-or-corig.exe>

The test checks shipped skill bytes, workflow decisions, reference links and
deduplication, then calls the candidate describe/skill commands to verify the
compact contract and isolated installation behavior. Only an explicit temporary
--dest is installed; global profiles and skills stay untouched.
"""
from collections import Counter
import importlib.util
import json
import os
from pathlib import Path
import re
import subprocess
import sys
import tempfile

REPO = Path(__file__).resolve().parents[1]
DEFAULT_KIT = REPO / "dist" / "CoRig"
arg = Path(sys.argv[1]).resolve() if len(sys.argv) > 1 else DEFAULT_KIT
if arg.is_file():
    exe, pkg = arg, arg.parent
else:
    exe, pkg = arg / "corig.exe", arg
SOURCE_SKILLS = REPO / "skills"
TREE = pkg / "skills"

BRANCHES = ("corig", "corig-create", "corig-deliver", "corig-modify",
            "corig-portable", "corig-product", "corig-quick", "corig-review", "corig-tool")
REFERENCES = ("customization.md", "integration.md", "interface.md", "troubleshooting.md", "workflow.md")
MARKER = ".corig-sha256"


def linked(path):
    junction = getattr(path, "is_junction", None)
    return path.is_symlink() or bool(junction and junction())


def files(folder):
    found = []
    for path in sorted(folder.rglob("*")):
        if linked(path):
            raise AssertionError(f"linked skill content: {path}")
        if path.is_file():
            found.append(path)
    return found


def has_value(value):
    return value not in (None, "", [], {})


assert SOURCE_SKILLS.is_dir(), "missing source skills"
assert TREE.is_dir(), f"missing packaged skills: {TREE}"
assert exe.is_file(), f"missing candidate executable: {exe}"

# One index, eight routes and five references; exact candidate bytes.
source_files = files(SOURCE_SKILLS)
packaged_files = files(TREE)
assert [p.name for p in TREE.iterdir() if p.is_dir()] == ["corig"]
assert [p.name for p in SOURCE_SKILLS.iterdir() if p.is_dir()] == ["corig"], "source skills root must contain only the corig skill directory"
assert not (SOURCE_SKILLS / "corig-app").exists() and not (TREE / "corig-app").exists(), "residual corig-app skill directory"
references = TREE / "corig" / "references"
assert sorted(p.name for p in references.iterdir() if p.is_file()) == sorted(REFERENCES)
assert {p.relative_to(SOURCE_SKILLS).as_posix() for p in source_files} == {
    p.relative_to(TREE).as_posix() for p in packaged_files}
api_pages = {f"corig/references/api/{name}.md" for name in ("button", "custom", "index", "parameter_table", "scope", "signatures", "cli", "runtime", "resources", "acquisition", "application", "communication", "controls", "customization", "delivery", "layout", "parameters", "persistence", "verification", "visualization")}
assert {p.relative_to(TREE).as_posix() for p in files(references/"api")} == api_pages
assert len(packaged_files) == 14 + len(api_pages), len(packaged_files)
for rel in sorted(p.relative_to(SOURCE_SKILLS) for p in source_files):
    src, dst = SOURCE_SKILLS / rel, TREE / rel
    if not dst.is_file() or dst.read_bytes() != src.read_bytes():
        raise AssertionError(f"packaged skill differs from source: {rel.as_posix()}")

markdown = {p.relative_to(TREE).as_posix(): p.read_text("utf8") for p in packaged_files}
all_text = "\n".join(markdown.values())
app = markdown["corig/SKILL.md"] + "\n" + markdown["corig/references/workflow.md"]

# 2. Classification, explicit configuration and role boundaries stay intact.
for name in BRANCHES:
    text = markdown["corig/SKILL.md" if name=="corig" else f"corig/references/routes/{name[6:]}.md"]
    front = re.match(r"^---\nname: ([^\n]+)\ndescription: ([^\n]+)\n---\n", text)
    if name!="corig":
        assert not front and text.startswith("# ") and f"routes/{name[6:]}.md" in app, name
    else:
        assert front, f"bad front matter: {name}"
        assert front.group(1) == name, name
        assert "CoRig" in front.group(2) and "排除 CoRig 自身开发" in front.group(2), name
    assert "IF " in text and "FINISH " in text, f"missing conditional workflow: {name}"
    if name != "corig":
        assert "REQUIRE " in text, f"missing requirement: {name}"
assert "FORBID" in markdown["corig/references/routes/review.md"]
assert "禁止覆盖" in markdown["corig/references/routes/create.md"]
for kind in ("quick", "tool", "portable", "product"):
    text = markdown[f"corig/references/routes/{kind}.md"]
    assert f"--profile {kind}" in text and "只依据生效配置追加检查，用户关闭的产物无需生成" in text, kind
    assert "用户明确选择本规格" in text and "禁止按措辞推断" in text, kind
for kind in ("create", "modify", "review", "deliver"):
    assert "../../SKILL.md#公共规则" in markdown[f"corig/references/routes/{kind}.md"], kind

# 3. Workflow branches: decide from facts/gaps and terminate on sufficient evidence.
for rule in (
    "创建规格依次取本次覆盖项、显式选择、个人默认、Quick，禁止按措辞猜测",
    "已有工程沿用保存配置",
    "保留用户显式选择", "不扩范围",
    "官方完整组件已满足 → 直接组合",
    "紧凑能力查询", "并入同一次空格并列查询",
    "官方组件部分覆盖", "在现有资源之外补业务",
    "特殊界面、已有风格或明确局部定制", "保留自定义",
    "IF 失败 → 按结构化错误", "只修正对应一步并复查受影响范围",
    "IF 已有证据 →", "复用，不重跑", "只补缺失或失效范围",
    "IF 仍有未覆盖的必需范围且可安全补验 → 只补该缺口所需验证",
    "FINISH IF 请求与生效规格已满足且有充分证据",
    "不要求每次遍历目录、全示例或全组件查询",
    "简单工程直接走所需步骤", "不套完整产品流程",
    "不为通过检查添加无业务内容的标题、工具栏、空白或占位",
    "不按固定禁标题或限色数判用户设计错",
):
    assert rule in app, rule
assert app.count("IF 已有证据 →") == 1, "duplicate evidence branch"
for phrase in ("内容优先", "主工作区优先", "工具栏紧凑", "对齐", "分割清晰", "颜色表状态", "避免重复标题装饰"):
    assert phrase in app, phrase
assert "不能靠删功能、隐藏重要内容、把文字压到不可读、改死单列或去掉正常留白来消警告" in app
for kind in ("create", "modify", "review", "deliver", "quick", "tool", "portable", "product"):
    text = markdown[f"corig/references/routes/{kind}.md"]
    assert "复用" in text, f"missing evidence reuse branch: {kind}"
    assert "紧凑能力查询" in text, f"missing compact lookup: {kind}"
    assert "结构化错误" in text or "首个失败点" in text, f"missing structured failure branch: {kind}"
assert "官方完整" in markdown["corig/references/routes/create.md"] and "部分覆盖" in markdown["corig/references/routes/create.md"]
assert "克制专业" in markdown["corig/references/routes/create.md"] and "可关闭" in markdown["corig/references/routes/create.md"]
assert "真实设备" in markdown["corig/references/routes/create.md"]
assert "History.append" in markdown["corig/references/routes/create.md"] and "replace=True" in markdown["corig/references/routes/modify.md"]
assert "实际画面" in markdown["corig/references/routes/review.md"]
assert "--portable" in markdown["corig/references/routes/deliver.md"] and "不删除用户文件" in markdown["corig/references/routes/deliver.md"]

# 4. Canonical composite-resource rule lives in app; role/ref documents point to it.
assert "公开 UI 目标" in app and "直接调用业务方法不能证明" in app and "界面验证" in app
for rel in ("corig/references/customization.md", "corig/references/routes/create.md",
            "corig/references/routes/modify.md", "corig/references/routes/review.md"):
    text = markdown[rel]
    assert "直接调用业务方法不能证明" not in text, rel
    assert "公开 UI 目标" not in text, rel
    assert "#工作流" in text, rel
assert "workflow.md#工作流" in markdown["corig/references/customization.md"]

# 5. All links and anchors resolve inside the skill tree.
link_count = anchors = 0
heading_re = re.compile(r"^#{1,6}\s+(.+?)\s*$", re.M)


def slugs(path):
    return {re.sub(r"\s+", "-", h.strip().lower()) for h in heading_re.findall(path.read_text("utf8"))}


for rel, text in markdown.items():
    page = TREE / rel
    for target in re.findall(r"\[[^\]]+\]\(([^)]+)\)", text):
        if "://" in target or target.startswith("mailto:"):
            continue
        file_part, _, anchor = target.partition("#")
        resolved = (page.parent / (file_part or page.name)).resolve() if file_part else page.resolve()
        assert resolved.is_relative_to(TREE.resolve()) and resolved.is_file(), (rel, target)
        link_count += 1
        if anchor:
            assert anchor.lower() in slugs(resolved), (rel, target, "missing heading anchor")
            anchors += 1
assert link_count >= 30 and anchors >= 8, (link_count, anchors)
for anchor in ("公共规则", "工作流", "数据寿命与存放", "临时交互步骤", "主题与嵌入"):
    assert any(anchor.lower() == s for p in packaged_files for s in slugs(p)), anchor

# 6. No Lab identifiers, fixed answers, stale measurements or duplicated exact bullets.
forbidden = re.compile(
    r"CoRigLab|(?<![A-Za-z])Lab(?![A-Za-z])|\bH7\b|灵足|七轴|SignalDesk|Motor|"
    r"00[1-8]-(?:meter|minimal|motor|scope|windows)|lab-20|tests/lab|\.opencode|"
    r"D:[\\/]Projects|B7|B10|Beta\s*[0-9]|448×200|1498×292|1468×876")
for rel, text in markdown.items():
    hit = forbidden.search(text)
    assert not hit, f"project-specific or stale text in {rel}: {hit.group(0)}"
cross = Counter()
for rel, text in markdown.items():
    assert not any(count > 1 for count in Counter(
        line.strip() for line in text.splitlines() if line.strip().startswith("- ")).values()), rel
    if "/references/" in rel:
        for line in text.splitlines():
            line = line.strip()
            if line.startswith("- ") and len(line) > 40:
                cross[line] += 1
dups = [line[:100] for line, n in cross.items() if n > 1]
assert not dups, f"duplicated reference bullets: {dups[:3]}"

# 7. Real candidate CLI proves the compact contract and actual guide behavior.
official_path = pkg / "sdk" / "app_skill.py"
assert official_path.is_file(), f"missing official skill implementation: {official_path}"
spec = importlib.util.spec_from_file_location("candidate_app_skill", official_path)
official = importlib.util.module_from_spec(spec)
spec.loader.exec_module(official)
assert callable(getattr(official, "fingerprint", None)), "official app_skill.fingerprint missing"
plugin = pkg / ".codex-plugin" / "plugin.json"
assert plugin.is_file(), f"missing plugin index: {plugin}"
manifest = json.loads(plugin.read_text("utf8"))
assert manifest.get("name") == "corig" and manifest.get("skills") == "./skills/", manifest
version_file = pkg / "VERSION"
if version_file.is_file():
    assert manifest.get("version") == version_file.read_text("utf8").strip(), "plugin version drift"
expected = {name: official.fingerprint(TREE / name) for name in ("corig",)}
assert len({markdown[f"corig/references/routes/{name[6:]}.md"] for name in BRANCHES if name!="corig"})==8

with tempfile.TemporaryDirectory(prefix="corig-skills-test-") as tmp:
    temp = Path(tmp)
    env = dict(os.environ, LOCALAPPDATA=str(temp / "local"), USERPROFILE=str(temp / "user"))

    def cli(*args, timeout=90):
        result = subprocess.run([str(exe), *args], cwd=temp, env=env,
                                capture_output=True, timeout=timeout)
        assert not result.returncode, (args, result.returncode,
                                       result.stderr.decode("utf-8", "replace")[-500:])
        return result

    def describe(*args):
        result = cli("describe", *args)
        raw = result.stdout.decode("utf-8")
        assert raw.lstrip().startswith("[") and raw.rstrip().endswith("]"), (args, raw[:80])
        rows = json.loads(raw)
        assert isinstance(rows, list) and rows and all(isinstance(row, dict) for row in rows), args
        return rows

    # --brief: only present nonempty stable keys; no guide/guide_kind; state_access included.
    brief_row = describe("ui.row", "--brief")[0]
    brief_select = describe("ui.select", "--brief")[0]
    brief_alarms = describe("runtime.Alarms", "--brief")[0]
    sample = ["ui.badge", "ui.scope", "Alarms", "History", "HistoryChart", "Job",
              "ParameterGrid", "Selection", "alarms", "series.Series", "resource.waveform"]
    brief_many = describe(*sample, "--brief")
    assert len(brief_many) == len(sample), [row.get("name") for row in brief_many]
    observed_core = set()
    for row in [brief_row, brief_select, brief_alarms, *brief_many]:
        assert row.get("name") and "error" not in row, row
        assert "guide" not in row and "guide_kind" not in row, row.get("name")
        for key, value in row.items():
            assert key == "requires" or has_value(value), (row.get("name"), key, value)
        observed_core.update(row)
    for row in brief_many:
        assert "state_access" in row, row.get("name")
    extra_brief = describe("ui.custom", "ParameterBatch", "--brief")
    for row in extra_brief:
        assert "error" not in row and "guide" not in row and "guide_kind" not in row, row
        observed_core.update(row)
    assert "state_access" in observed_core
    # Docs must not carry a closed list missing actual keys: every observed core key is named.
    contracts=markdown["corig/references/integration.md"]
    assert "当前核心键含" in contracts and "有值才给" in contracts and "以实际输出为准" in contracts
    core_sentence = contracts.split("当前核心键含", 1)[1].split("有值才给", 1)[0]
    for key in sorted(observed_core):
        assert key in core_sentence, f"observed --brief key not documented: {key}"

    # Multi-target: one invocation, request order, canonical dedupe, unknown isolated, exit 0.
    unknown_name = "no_such_b10_target_xyz"
    multi = describe("ui.row", "row", unknown_name, "runtime.Alarms", "Alarms",
                     "ui.select", "ui.row", "--brief", "--guide")
    expected_names = [brief_row["name"], unknown_name, brief_alarms["name"], brief_select["name"]]
    assert [row.get("name") for row in multi] == expected_names, [row.get("name") for row in multi]
    unknown = multi[1]
    assert unknown.get("error") == "unknown" and isinstance(unknown.get("suggestions"), list), unknown
    assert set(unknown) <= {"name", "error", "suggestions", "hint"}, list(unknown)
    assert all("error" not in row for row in (multi[0], multi[2], multi[3]))
    assert multi[0]["signature"] == brief_row["signature"]
    assert multi[2]["signature"] == brief_alarms["signature"]
    assert multi[3]["signature"] == brief_select["signature"]

    # --brief --guide returns a short fragment, except recipe fallback objects.
    guided = describe("ui.row", "--brief", "--guide")[0]
    assert guided.get("guide_kind") == "fragment", guided.get("guide_kind")
    assert guided.get("guide") and "app.run()" not in guided["guide"]
    assert "signature" in guided and "imports" in guided and "requires" in guided
    fallback = describe("ParameterBatch", "--brief", "--guide")[0]
    assert fallback.get("guide_kind") == "recipe", fallback.get("guide_kind")
    assert fallback.get("guide") and "app.run()" in fallback["guide"]

    # Alone --guide keeps the old detailed row plus the complete recipe.
    alone = describe("ui.row", "--guide")[0]
    assert alone.get("guide_kind") == "recipe", alone.get("guide_kind")
    assert alone.get("guide") and "app.run()" in alone["guide"]
    assert len(alone["guide"]) > len(guided["guide"])
    assert "help" in alone and "example" in alone

    # --contract --guide gives all fields plus the complete recipe.
    full = describe("ui.row", "--contract", "--guide")[0]
    assert full.get("guide_kind") == "recipe" and full.get("guide") == alone["guide"]
    assert "style" in full and "state" in full and len(full) > len(alone)

    # Long conditions/state_access are summarized with omitted counts; detail flags restore all.
    compact = describe("HistoryChart", "--brief")[0]
    compact_conditions, compact_state = compact["conditions"], compact["state_access"]
    assert isinstance(compact_conditions, dict) and compact_conditions.get("omitted", 0) > 0
    assert isinstance(compact_state, dict) and compact_state.get("omitted", 0) > 0
    expanded = describe("HistoryChart", "--brief", "--conditions", "--state_access")[0]
    assert "omitted" not in expanded["conditions"] and "omitted" not in expanded["state_access"]
    assert len(expanded["conditions"]) > len(compact_conditions)
    assert len(expanded["state_access"]) > len(compact_state)
    conditions_only = describe("HistoryChart", "--conditions")[0]
    assert conditions_only["conditions"] == expanded["conditions"]
    state_only = describe("HistoryChart", "--state_access")[0]
    assert state_only["state_access"] == expanded["state_access"]

    # Docs state the actual guide semantics and avoid the retired false closed wording.
    assert "以实际输出为准" in contracts and "state_access" in core_sentence
    assert "本身不含 guide/guide_kind" in contracts
    assert '通常 guide_kind="fragment"' in contracts and "ParameterBatch）回退 recipe" in contracts
    assert '保持旧详细行并附完整配方，有配方对象 guide_kind="recipe"' in contracts
    assert "输出全字段并附完整配方" in contracts
    assert "剩余未展示条数" in contracts and "不从截断部分推断全部" in contracts
    assert "不加 guide/guide_kind" not in all_text
    assert "才附 guide/guide_kind" not in all_text

    # Troubleshooting points to the canonical query contract instead of copying it.
    troubleshooting = markdown["corig/references/troubleshooting.md"]
    assert "workflow.md#工作流" in troubleshooting
    for duplicate in ("stdout 恒为 UTF-8", "当前核心键含", "通常 guide_kind"):
        assert duplicate not in troubleshooting, duplicate

    # 8. Real installer plus official sdk/app_skill behavior (no copied fingerprint algorithm).
    dest = temp / "installed-skills"
    receipt = json.loads(cli("skill", "install", "--dest", str(dest)).stdout.decode("utf-8"))
    assert receipt["name"] == "corig" and receipt["status"] == "current", receipt
    assert set(receipt.get("branches", {})) == set(BRANCHES) - {"corig"}, receipt.get("branches")
    assert all(value == "current" for value in receipt["branches"].values())
    assert set(p.name for p in dest.iterdir() if p.is_dir()) == {"corig"}
    for name in expected:
        installed = dest / name
        marker = (installed / MARKER).read_text("ascii")
        assert re.fullmatch(r"[0-9a-f]{64}", marker), (name, marker)
        assert marker == expected[name], f"marker differs from official fingerprint: {name}"
        assert official.fingerprint(installed) == expected[name], f"installed bytes differ: {name}"
        for original in sorted((TREE / name).rglob("*.md")):
            copied = installed / original.relative_to(TREE / name)
            assert copied.read_bytes() == original.read_bytes(), (name, original.name)
    status = json.loads(cli("skill", "status", "--dest", str(dest)).stdout.decode("utf-8"))
    assert status["status"] == "current", status
    assert set(status["branches"]) == set(BRANCHES) - {"corig"}
    assert all(value == "current" for value in status["branches"].values())
    # A local edit in the temporary installed copy must be detected by the real installer.
    tampered = dest / "corig/references/routes/tool.md"
    tampered.write_bytes(tampered.read_bytes() + b"\nlocal edit status probe\n")
    changed = json.loads(cli("skill", "status", "--dest", str(dest)).stdout.decode("utf-8"))
    assert changed["status"] != "current" and changed["branches"]["corig-tool"] != "current", changed
    for name in set(BRANCHES) - {"corig", "corig-tool"}:
        assert changed["branches"][name] == "current", (name, changed["branches"])

print(f"B10 skills verified: {len(BRANCHES)} branches, {len(REFERENCES)} references, "
      f"{link_count} relative links ({anchors} anchors), index {manifest['skills']}, "
      f"{len(expected)} official fingerprints via real installer; real CLI contract modes verified")
