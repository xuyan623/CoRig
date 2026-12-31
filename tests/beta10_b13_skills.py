"""Beta 10 final-rework skill/reference/package consistency checks.

Run against source:    python -B tests/beta10_b13_skills.py
Run against candidate: python -B tests/beta10_b13_skills.py dist/CoRig

Source mode verifies the real shipped skill tree, every link/anchor, no Lab-only
or fixed-sample prose, contract synchronization and the compact main-skill size.
Candidate mode additionally proves packaged bytes, fingerprints and a real
installation into an isolated temporary directory (never a user profile).
"""
from collections import Counter
import hashlib
import importlib.util
import json
import os
from pathlib import Path
import re
import subprocess
import sys
import tempfile
import traceback

REPO = Path(__file__).resolve().parents[1]
TREE = REPO / "skills"
OUT = REPO / "build" / "verification" / "b10-final-rework" / "evidence" / "P1-3" / "latest"
ARG = Path(sys.argv[1]).resolve() if len(sys.argv) > 1 else None
KIT = ARG if ARG and (ARG.is_file() or (ARG / "corig.exe").is_file()) else None
BRANCHES = ("corig", "corig-create", "corig-deliver", "corig-modify", "corig-portable", "corig-product", "corig-quick", "corig-review", "corig-tool")
REFERENCES = ("customization.md", "integration.md", "interface.md", "troubleshooting.md", "workflow.md")
MARKER = ".corig-sha256"
REPORT = {"mode": "packaged" if KIT else "source", "checks": {}, "sizes": {}}
COUNT = {"value": 0}


def check(name, condition, detail=""):
    COUNT["value"] += 1
    if not condition:
        raise AssertionError(f"{name}: {detail}")


def main():
    branches = tuple(sorted(p.name for p in TREE.iterdir() if p.is_dir()))
    check("no-residual-skill-dir", not (TREE / "corig-app").exists(), branches)
    check("branches", branches == ("corig",), branches)
    refs = tuple(sorted(p.name for p in (TREE / "corig" / "references").glob("*.md")))
    check("references", set(refs) == set(REFERENCES), refs)
    markdown = {str(p.relative_to(TREE)).replace(os.sep, "/"): p.read_text("utf8") for p in sorted(TREE.rglob("*.md"))}
    expected_files = {"corig/SKILL.md"} | {f"corig/references/{r}" for r in REFERENCES}
    expected_files.update(f"corig/references/routes/{b[6:]}.md" for b in BRANCHES if b!="corig")
    expected_files.update(f"corig/references/api/{name}.md" for name in ("button", "custom", "index", "parameter_table", "scope", "signatures", "cli", "runtime", "resources", "acquisition", "application", "communication", "controls", "customization", "delivery", "layout", "parameters", "persistence", "verification", "visualization"))
    check("tree", set(markdown) == expected_files, (sorted(markdown), sorted(expected_files)))
    REPORT["checks"]["files"] = len(markdown)
    app = markdown["corig/SKILL.md"] + "\n" + markdown["corig/references/workflow.md"]
    main_size = (TREE / "corig" / "SKILL.md").stat().st_size
    REPORT["sizes"]["corig/SKILL.md"] = main_size
    check("main-size", 0 < main_size < 3000, main_size)
    check("workflow-budget", len(app.encode()) <= 9500, len(app.encode()))
    for name in BRANCHES:
        text = markdown["corig/SKILL.md" if name=="corig" else f"corig/references/routes/{name[6:]}.md"]
        front = re.match(r"^---\nname: ([^\n]+)\ndescription: ([^\n]+)\n---\n", text)
        if name!="corig":
            check("route", not front and text.startswith("# ") and f"routes/{name[6:]}.md" in app, name)
        else:
            check("front-matter", bool(front) and front.group(1) == name, name)
            check("role-boundary", "CoRig" in front.group(2) and "排除 CoRig 自身开发" in front.group(2), name)
        check("branching", "IF " in text and "FINISH " in text, name)
        if name != "corig":
            check("requirements", "REQUIRE " in text and "复用" in text and "紧凑能力查询" in text and ("结构化错误" in text or "首个失败点" in text), name)
    # Explicit creation profiles stay distinct and cannot be inferred from wording.
    for kind in ("quick", "tool", "portable", "product"):
        text = markdown[f"corig/references/routes/{kind}.md"]
        check("profile", f"--profile {kind}" in text and "用户明确选择本规格" in text and "禁止按措辞推断" in text, kind)
    for kind in ("create", "modify", "review", "deliver"):
        check("composite-pointer", "../../SKILL.md#公共规则" in markdown[f"corig/references/routes/{kind}.md"], kind)
    check("review-role", "FORBID" in markdown["corig/references/routes/review.md"] and "禁止覆盖" in markdown["corig/references/routes/create.md"], "role boundaries")
    for rule in (
        "创建规格依次取本次覆盖项、显式选择、个人默认、Quick，禁止按措辞猜测",
        "官方完整组件已满足 → 直接组合", "在现有资源之外补业务", "保留自定义",
        "紧凑能力查询", "并入同一次空格并列查询", "不要求每次遍历目录、全示例或全组件查询",
        "简单工程直接走所需步骤", "不套完整产品流程", "未要求不为简单需求加多语言/主题/打包/Git",
        "已有证据 → corig verify", "复用，不重跑", "只补缺失或失效范围",
        "只修正对应一步并复查受影响范围", "未要求时不追加验证层、启动器检查或重复手工检查",
        "仍有未覆盖的必需范围且可安全补验", "报告实际结果与未验证范围，停止",
        "官方组件部分覆盖或只有局部缺口", "不访问或改写 SDK 私有字段",
        "公开 UI 目标", "直接调用业务方法不能证明",
        "selection=lambda", "冻结预览", "stale",
        "coverage_layers", "project_completion=not_evaluated", "仅证明请求范围",
    ):
        check("workflow-rule", rule in app, rule)
    check("evidence-branch-unique", app.count("IF 已有证据 →") == 1, "duplicate evidence branch")
    integration = markdown["corig/references/integration.md"]
    for rule in (
        "批量计划与失败边界", "对象身份", "context", "ticket", "字段类型集合", "冻结值",
        "preview_valid", "status=\"stale\"", "selection", "commit(names=当前集合)",
        "cancel_preview()", "status=\"not_sent\"", "Preview cancelled", "已发送或已确认不回滚",
        "commit(retry=True)", "不受其新草稿影响", "绝不自动回滚或重发", "ticket=None",
        "preview/pending/confirmed/failed/stale/not_sent", "pending/acknowledged",
        "不等于设备确认", "不存在跨设备原子提交或回滚",
    ):
        check("batch-skill", rule in integration, rule)
    interface = markdown["corig/references/interface.md"]
    for rule in (
        "同一控件对象", "只能挂载一次", "空工具栏也抛 ValueError", "同档后出现者先收纳",
        "`primary` 永不收起", "overflow=\"auto\"", "窗口/语言/主题/宿主槽位变化",
        "width/min_width", "内部编辑区", "flex:none", "原生 select",
        "最小可读宽度", "长选项文字可能被裁切",
    ):
        check("interface-skill", rule in interface, rule)
    review = markdown["corig/references/routes/review.md"]
    for rule in ("coverage_layers", "project_completion=not_evaluated", "也不派生业务完成标记", "--evidence DIR --details", "请求范围 complete 不代表", "`warnings` 始终为 list[dict]", "不改成按 code 索引的对象", "`measurements`（每项 id/component/region/code/reason_code/reason/recoverable/size/effective/required）", "镜像到 `issues`", "不按等级或建议判读", "steps/asserted 达到 8 项起各只预览前 3 项", "steps_count/asserted_count 给总数", "完整数组用 --details 或 manifest", "reports[].registered 保留 scenarios/exercises", "reports[].exercise/asserted/steps/layers", "executed/reused", "不再附 not_applicable/uncovered/failed 派生数组", "直接读对应层状态值"):
        check("review-skill", rule in review, rule)
    check("review-skill", "business_complete" not in review and "warnings/advice" not in review and "usability" not in review, "no legacy receipt fields")
    # Docs are the long-form contract; skills stay compact and point to them where appropriate.
    for rel in ("docs/USAGE.md", "docs/DESIGN.md", "docs/design/RESOURCES.md", "docs/design/UI.md"):
        check("docs-present", (REPO / rel).is_file() and (REPO / rel).stat().st_size > 500, rel)
    usage = (REPO / "docs/USAGE.md").read_text("utf8")
    resources = (REPO / "docs/design/RESOURCES.md").read_text("utf8")
    design = (REPO / "docs/DESIGN.md").read_text("utf8")
    ui_design = (REPO / "docs/design/UI.md").read_text("utf8")
    for term in ("--summary-only", "--issues", "--details", "--evidence", "coverage_layers", "project_completion", "request_complete", "`measurement:true`", "--failure-page", "steps_detail", "冻结", "not_sent", "selection=lambda", "commit(retry=True)", "外层 row", "内部 flex 编辑区", "任一层", "空工具栏", "`warnings` 始终为 list[dict]", "不改成按 code 索引的对象", "Beta 11 回执契约", "steps 或 asserted 达到 8 项时", "asserted_count", "不足 8 项保持原列表", "manifest.json 与 --details 始终完整", "reports[].registered", "`exercise`、`asserted`、`steps` 与 `layers`", "executed", "reused", "不再附 not_applicable/uncovered/failed 派生数组", "直接读各层状态值"):
        check("usage-contract", term in usage, term)
    check("usage-contract", "business_complete" not in usage and "inspection.usability" not in usage and "warnings/advice" not in usage, "no legacy receipt fields")
    for term in ("冻结计划", "对象身份", "字段类型集合", "stale", "not_sent", "Preview cancelled", "commit(retry=True)", "callable 求值", "ticket=None", "confirmed", "Series.trim(before)", "冻结段不变"):
        check("resource-contract", term in resources, term)
    for term in ("冻结预览", "coverage_layers", "project_completion=not_evaluated", "request_complete", "`measurement:true`", "items_detail", "ui.custom", "自定义", "steps/asserted 各保留前 3 项预览", "steps_count/asserted_count 给总数", "`warnings` 仍为 list[dict]", "reports[].registered", "reports[].exercise/asserted/steps/layers", "executed/reused", "不再附 not_applicable/uncovered/failed 派生数组", "直接读各层状态值"):
        check("design-contract", term in design, term)
    check("design-contract", "business_complete" not in design and "inspection.usability" not in design and "warnings/advice" not in design, "no legacy receipt fields")
    for term in ("ui.select", "外层", "原生 select", "flex:none", "最小可读宽度", "selection_clipped", "同一控件对象", "空工具栏", "优先级"):
        check("ui-contract", term in ui_design, term)
    # All Markdown links/anchors resolve inside the skill tree.
    heading_re = re.compile(r"^#{1,6}\s+(.+?)\s*$", re.M)
    def slugs(path):
        return {re.sub(r"\s+", "-", h.strip().lower()).replace("、", "") for h in heading_re.findall(path.read_text("utf8"))}
    links = anchors = 0
    for rel, text in markdown.items():
        page = TREE / rel
        for target in re.findall(r"\[[^\]]+\]\(([^)]+)\)", text):
            if "://" in target or target.startswith("mailto:"):
                continue
            file_part, _, anchor = target.partition("#")
            resolved = (page.parent / (file_part or page.name)).resolve() if file_part else page.resolve()
            check("link", resolved.is_relative_to(TREE.resolve()) and resolved.is_file(), (rel, target))
            links += 1
            if anchor:
                check("anchor", anchor.lower() in slugs(resolved), (rel, target))
                anchors += 1
    REPORT["checks"].update(links=links, anchors=anchors)
    check("link-count", links >= 37 and anchors >= 14, (links, anchors))
    # No Lab-specific procedures, fixed-benchmark facts or duplicated exact bullets.
    forbidden = re.compile(r"CoRigLab|(?<![A-Za-z])Lab(?![A-Za-z])|\bH7\b|灵足|七轴|SignalDesk|Motor|00[1-8]-(?:meter|minimal|motor|scope|windows)|lab-20|tests/lab|\.opencode|D:[\\/]Projects|B7|B10|Beta\s*[0-9]|448×200|1498×292|1468×876|dsh-opencode-go|deepseek-v4")
    for rel, text in markdown.items():
        hit = forbidden.search(text)
        check("no-lab-or-fixed-prose", not hit, (rel, hit.group(0) if hit else ""))
        lines_in_file = [line.strip() for line in text.splitlines() if line.strip().startswith("- ")]
        check("no-duplicate-bullets", not any(n > 1 for n in Counter(lines_in_file).values()), rel)
    bullets = Counter()
    for rel, text in markdown.items():
        if "/references/" in rel:
            for line in text.splitlines():
                line = line.strip()
                if line.startswith("- ") and len(line) > 40:
                    bullets[line] += 1
    check("no-cross-reference-duplicate-bullets", not any(n > 1 for n in bullets.values()), [line[:80] for line, n in bullets.items() if n > 1][:3])
    # Candidate package: exact shipped bytes, official fingerprint, isolated install.
    if KIT:
        pkg = KIT if KIT.is_dir() else KIT.parent
        packaged = pkg / "skills"
        check("package-tree", packaged.is_dir(), packaged)
        check("package-no-residual-skill-dir", not (packaged / "corig-app").exists() and {p.name for p in packaged.iterdir() if p.is_dir()} == {"corig"}, sorted(p.name for p in packaged.iterdir()))
        packaged_md = {str(p.relative_to(packaged)).replace(os.sep, "/") for p in packaged.rglob("*.md")}
        check("package-files", set(markdown) == packaged_md, (sorted(markdown), sorted(packaged_md)))
        for rel in sorted(markdown):
            check("package-bytes", (packaged / rel).read_bytes() == (TREE / rel).read_bytes(), rel)
        plugin = pkg / ".codex-plugin" / "plugin.json"
        check("plugin-manifest", plugin.is_file(), plugin)
        manifest = json.loads(plugin.read_text("utf8"))
        check("plugin-skills-path", manifest.get("name") == "corig" and manifest.get("skills") == "./skills/", manifest)
        version = pkg / "VERSION"
        if version.is_file():
            check("plugin-version", manifest.get("version") == version.read_text("utf8").strip(), manifest.get("version"))
        official_path = pkg / "sdk" / "app_skill.py"
        check("official-installer-present", official_path.is_file(), official_path)
        spec = importlib.util.spec_from_file_location("b13_candidate_app_skill", official_path)
        official = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(official)
        expected = {name: official.fingerprint(packaged / name) for name in ("corig",)}
        digests={hashlib.sha256(markdown[f"corig/references/routes/{b[6:]}.md"].encode()).digest() for b in BRANCHES if b!="corig"}
        check("fingerprint-distinct", len(digests)==8, len(digests))
        exe = str(KIT) if KIT.is_file() else str(KIT / "corig.exe")
        with tempfile.TemporaryDirectory(prefix="b13-skills-") as tmp:
            temp = Path(tmp)
            dest = temp / "installed"
            env = dict(os.environ, LOCALAPPDATA=str(temp / "local"), USERPROFILE=str(temp / "user"), PYTHONDONTWRITEBYTECODE="1")
            env = {k: v for k, v in env.items() if not k.upper().startswith("CORIG_")}
            def run_cli(*args):
                process = subprocess.run([exe, *args], cwd=str(temp), env=env, capture_output=True, timeout=90)
                check("installer-cli", process.returncode == 0, (args, process.returncode, process.stderr.decode("utf8", "replace")[-800:]))
                return json.loads(process.stdout.decode("utf8"))
            receipt = run_cli("skill", "install", "--dest", str(dest))
            check("install-status", receipt.get("name") == "corig" and receipt.get("status") == "current", receipt)
            check("install-branches", set(receipt.get("branches", {})) == set(BRANCHES) - {"corig"} and all(v == "current" for v in receipt.get("branches", {}).values()), receipt.get("branches"))
            check("install-tree", {p.name for p in dest.iterdir() if p.is_dir()} == {"corig"}, sorted(p.name for p in dest.iterdir()))
            for name in expected:
                check("installed-marker", (dest / name / MARKER).read_text("ascii") == expected[name], name)
                check("installed-fingerprint", official.fingerprint(dest / name) == expected[name], name)
                for original in sorted((packaged / name).rglob("*.md")):
                    copied = dest / name / original.relative_to(packaged / name)
                    check("installed-bytes", copied.read_bytes() == original.read_bytes(), (name, original.name))
            status = run_cli("skill", "status", "--dest", str(dest))
            check("installed-status", status.get("status") == "current" and set(status.get("branches", {})) == set(BRANCHES) - {"corig"} and all(v == "current" for v in status.get("branches", {}).values()), status)
            tampered = dest / "corig/references/routes/tool.md"
            tampered.write_bytes(tampered.read_bytes() + b"\nlocal edit status probe\n")
            changed = run_cli("skill", "status", "--dest", str(dest))
            check("tamper-detected", changed.get("status") != "current" and changed.get("branches", {}).get("corig-tool") != "current", changed.get("branches"))
            check("tamper-isolated", all(changed.get("branches", {}).get(name) == "current" for name in set(BRANCHES) - {"corig", "corig-tool"}), changed.get("branches"))
        REPORT["checks"].update(package="byte-identical", fingerprints=len(expected), installer="verified-and-tamper-detected")
    REPORT["assertions"] = COUNT["value"]
    REPORT["ok"] = True


try:
    main()
except Exception as error:
    REPORT["ok"] = False
    REPORT["error"] = f"{type(error).__name__}: {error}"
    REPORT["trace"] = traceback.format_exc()
finally:
    OUT.mkdir(parents=True, exist_ok=True)
    (OUT / "skills-report.json").write_text(json.dumps(REPORT, ensure_ascii=False, indent=2), "utf8")
if not REPORT["ok"]:
    print(REPORT["trace"], file=sys.stderr)
    print(json.dumps(REPORT, ensure_ascii=False), file=sys.stderr)
    sys.exit(1)
print(json.dumps({"ok": True, "mode": REPORT["mode"], "assertions": REPORT["assertions"], "checks": REPORT["checks"], "report": str(OUT / "skills-report.json")}, ensure_ascii=False))
