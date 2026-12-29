"""Build function-oriented SDK, resource and CLI references with Griffe and CUE."""
from collections import Counter
from hashlib import sha256
from inspect import signature
import json
import os
from pathlib import Path
import subprocess
import sys
from tempfile import TemporaryDirectory
import tomllib
from zipfile import ZipFile

ROOT = Path(__file__).resolve().parents[1]
PAGES = ROOT/"skills/corig-app/references/api"
INDEX = ROOT/"sdk/contracts/development.json"
sys.path.insert(0, str(ROOT/"sdk"))
from contracts.discovery import ui_api, runtime_api, ui_row, example_for
from catalog import BUILTIN, describe
from development import commands, compile_contracts
from inventory import breaking_changes, discover, load, operations


def obligations(routes):
    """Infer typed CUE requirements from the SDK and manifest, never from the prose."""
    for key, (_, obj) in routes.items():
        if not obj.is_class:
            continue
        names = {name for name, _ in operations(obj)}
        if key.startswith("ui.") and names & {"set_value", "on_click", "press"}:
            yield key, "Editable"
        if {"publish", "subscribe"} <= names:
            yield key, "Stream"
        if names & {"transact", "commit"} or {"request", "resolve"} <= names or {"confirm", "apply"} <= names:
            yield key, "Transaction"
        if {"request", "reply"} <= names:
            yield key, "RequestReply"
        if {"run", "post", "on_close"} <= names:
            yield key, "Application"
        if {"open", "close", "advance", "inject"} <= names:
            yield key, "SimulationPort"
    for name in ("install","update","uninstall","build","share","export"):
        yield "cli."+name, "Delivery"
    for manifest in sorted(BUILTIN.glob("*/resource.toml")):
        name = manifest.parent.name
        meta = describe(name)
        methods = [set(c["methods"]) for c in meta["classes"].values()]
        methods.extend(set(node["actions"]) for node in meta.get("instruments", []))
        if any({"open", "close"} <= m or {"connect", "disconnect"} <= m for m in methods):
            yield "resource."+name, "Connection"


def flatten(model):
    """One functional owner for each qualified entry; derive the UI projection, never maintain it twice."""
    entries, groups = {}, {}
    for slug, domain in model["domains"].items():
        title, items = domain["title"], domain["contracts"]
        if not items or title in groups:
            raise ValueError(f"Empty or duplicate domain: {slug}")
        if shared := entries.keys() & items.keys():
            raise ValueError(f"Multiple functional owners: {sorted(shared)}")
        groups[title] = [key[3:] for key in items if key.startswith("ui.")]
        entries.update({key:dict(row,group=title,domain=slug) for key,row in items.items()})
    return dict(model, groups=groups, contracts=entries)


def export(source=ROOT/"knowledge", routes=None):
    """Use the pinned archive, not a global executable or an untrusted project module."""
    if routes is None:
        routes = discover(load(ROOT/"sdk"))
    pin = tomllib.loads((ROOT/"tools/windows.toml").read_text("utf8"))["cue"]
    archive = ROOT/"build/deps/portable"/pin["url"].rsplit("/",1)[1]
    if not archive.is_file() or sha256(archive.read_bytes()).hexdigest() != pin["sha256"]:
        raise ValueError(f"Missing or damaged {archive}; run dev.ps1 build")
    files = sorted(source.glob("*.cue"))
    if not files:
        raise ValueError(f"No CUE definitions in {source}")
    with TemporaryDirectory(dir=archive.parent) as temp:
        # Optional selectors impose constraints on the owner without inventing missing entries.
        traits = [f"    {json.dumps(key)}?: #{role}" for key,role in obligations(routes)]
        rules = Path(temp)/"obligations.cue"
        rules.write_text("\n".join(["package knowledge", "domains: [string]: contracts: {", *traits, "}"]), "utf8")
        files.append(rules)
        with ZipFile(archive) as z:
            exe = z.extract("cue.exe", temp)
        proc = subprocess.run([exe,"export",*files,"--out","json"], cwd=temp,
                              env=dict(os.environ,CUE_TELEMETRY="off",CUE_CACHE_DIR=temp),
                              capture_output=True, timeout=30)
        if proc.returncode:
            raise ValueError(proc.stderr.decode("utf8", "replace"))
    return flatten(json.loads(proc.stdout))


def validate(model, ui, runtime):
    """Cross-check every declared symbol against the public inventory and Python signatures."""
    groups, guides = model["groups"], model["guides"]
    counts = Counter(name for names in groups.values() for name in names)
    issues = []
    for name in sorted(set(ui) | counts.keys() | guides.keys()):
        if name not in ui or counts[name] != 1:
            issues.append(f"groups: {name}: public={name in ui}, memberships={counts[name]}")
    for name, item in guides.items():
        if name not in ui:
            continue
        def error(message):
            issues.append(f"guides.{name}: {message}")
        if not example_for("ui", {"name":name}):
            error("missing runnable example")
        for key in item["parameters"]:
            if key not in signature(ui[name]).parameters:
                error(f"unknown parameter {key}")
        for ref in item["related"]:
            if not (ref.startswith("ui.") and ref[3:] in ui or ref in runtime):
                error(f"unknown public reference {ref}")
        decision = item["decision"]
        rows = decision["branches"]
        if Counter(row["when"] for row in rows) != Counter([False, True]):
            error("decision: conflicting or missing branch")
        if {row["action"] for row in rows} != decision["actions"].keys():
            error("decision: undefined or unreachable action")
    if not guides or not counts:
        issues.append("empty capability inventory")
    if issues:
        raise ValueError("knowledge: " + "\n".join(issues))


def render_guide(name, item, recipe):
    """Render decisions separately from the executable Python recipe."""
    decision = item["decision"]
    lines = [f"# ui.{name} · {item['goal']}", "", "```text",
             f"ui.{name}{item['signature']}", "```", "", decision["question"], ""]
    for branch in decision["branches"]:
        answer = "是" if branch["when"] else "否"
        lines.append(f"- {answer}：{decision['actions'][branch['action']]}")
    lines += ["", "## 运行示例", "", "```python", recipe.rstrip(), "```", "",
              "## 验证", "", f"保存为 `main.py`，运行 `corig verify main.py --exercise {item['exercise']}`。", "",
              item["verify"], "",
              "关联查询：`corig describe " + " ".join(item["related"]) + " --brief`。", ""]
    return "\n".join(lines)


def attach_methods(entries, routes, notes):
    """Share inherited method semantics, but compare each exposed invocation signature."""
    used = set()
    for key, (_, cls) in routes.items():
        if not key.startswith("ui.") or not cls.is_class:
            continue
        for name, node in operations(cls):
            owner = node.canonical_path.split(".")[-2]
            method = owner+"."+name
            if owner == "Control" and "runtime."+method in entries:
                info = dict(see="runtime."+method)
            elif method in notes:
                used.add(method)
                info = dict(intent=notes[method])
            else:
                raise ValueError(f"{key}.{name}: missing method semantics")
            info["signature"] = node.signature() if node.is_function else None
            entries[key].setdefault("members", {})[name] = info
    if stale := notes.keys()-used:
        raise ValueError(f"Stale control methods: {sorted(stale)}")


def coverage(entries):
    """Count checked obligations, not presumed behavior. No fixture runs during compilation."""
    if not entries:
        raise ValueError("empty contract inventory")
    dimensions=("events", "lifecycle", "threading", "interaction", "state", "errors", "composition", "layout")
    domains=sorted({row["domain"] for row in entries.values()})
    # These counts describe the text provided; not every dimension applies to every contract.
    documented={domain:dict(Counter(field for row in entries.values() if row["domain"]==domain
                                     for field in dimensions if row.get(field))) for domain in domains}
    return dict(contracts=len(entries), documented_by_domain=documented,
                by_kind=dict(Counter(k.partition(".")[0] for k in entries)),
                by_domain=dict(Counter(row["domain"] for row in entries.values())),
                required=dict(Counter(role for row in entries.values() for role in row.get("traits", ()))),
                parameters=sum(len(row["params"]) for row in entries.values()),
                control_methods=sum(len(row.get("members", {})) for row in entries.values()),
                exercises=[key for key,row in entries.items() if "exercise" in row],
                behavior="not_run")


def check_inventory(routes, model):
    """Fail on either side of the difference before importing newly discovered modules."""
    expected = set(routes) | {"cli."+name for name in commands(False)}
    expected.update("resource."+f.parent.name for f in BUILTIN.glob("*/resource.toml"))
    declared = model["contracts"].keys()
    if expected != declared:
        raise ValueError(f"Missing contracts: {sorted(expected-declared)}; obsolete: {sorted(declared-expected)}")


def compile_model(source=ROOT/"knowledge"):
    routes = discover(load(ROOT/"sdk"))
    model = export(source, routes)
    check_inventory(routes, model)
    symbols = tuple((key, route[0]) for key, route in routes.items())
    ui, runtime = ui_api(symbols), runtime_api(symbols)
    validate(model, ui, runtime)
    entries, pages = compile_contracts(model, ui, runtime, routes), {}
    for key, role in obligations(routes):
        entries[key].setdefault("traits", []).append(role)
    attach_methods(entries, routes, model["controlMethods"])
    index = ["# 开发契约索引", "", "用 `corig describe 全限定名 --knowledge` 查完整开发契约。UI 的 example 是可执行的 Python 构造示例，usage 是有前置依赖的调用片段；用 `corig describe ui.名称 --guide` 获取可挂载项的完整应用。运行时与资源片段先看 imports、依赖和状态前提，CLI 路径和实例 ID 替换为本地值。事件、状态、线程及设备边界按各项声明。", "",
             "[运行时](runtime.md) · [资源](resources.md) · [命令行](cli.md)", "", "## 按功能查找", ""]
    for slug, domain in sorted(model["domains"].items()):
        title = domain["title"]
        index.append(f"- [{title}]({slug}.md) · {len(domain['contracts'])} 项")
        topic = [f"# {title}", "", "按需运行 `corig describe 全限定名 --knowledge` 查看参数、约束及验证步骤。", ""]
        for key in sorted(domain["contracts"]):
            entry = entries[key]
            if key.startswith("ui.") and key[3:] in model["guides"]:
                topic.append(f"- [{key}]({key[3:]}.md) · {entry['intent']}")
            else:
                topic.append(f"- `{key}` · {entry['intent']}")
        pages[slug+".md"] = "\n".join(topic)+"\n"
    index += ["", "## 可运行演练", ""]
    quick = ["# UI 签名速查", "", "导入：`from corig import ui`。下列为接口签名，不是调用示例。", ""]
    for group, names in model["groups"].items():
        if not names:
            continue
        quick += [f"## {group}", "", "```text"]
        for name in sorted(names):
            row = ui_row(name, ui[name])
            guide = model["guides"].get(name)
            item = entries["ui."+name]
            item["group"] = group
            quick.append(f"ui.{name}{item['signature']}")
            if guide:
                item.update(guide)
                pages[name+".md"] = render_guide(name, item, example_for("ui", row))
                index.append(f"- [ui.{name}]({name}.md) · {item['goal']}")
        quick += ["```", ""]
    index.append("")
    pages["index.md"] = "\n".join(index[:4]+["[全部签名](signatures.md)", ""]+index[4:])
    pages["signatures.md"] = "\n".join(quick)
    for kind, title in (("runtime","运行时"),("resource","资源"),("cli","命令行")):
        lines = [f"# {title}开发契约", "", "使用 `corig describe 全限定名 --knowledge`；按领域查用途与组合。", ""]
        if kind == "cli":
            lines += ["options 是工具包语法，packaged 表示独立应用是否提供，product_grammar 列出差异。", ""]
        for slug, domain in sorted(model["domains"].items()):
            keys = sorted(k for k in domain["contracts"] if k.startswith(kind+"."))
            if keys:
                lines += [f"## [{domain['title']}]({slug}.md)", "", " · ".join(f"`{k}`" for k in keys), ""]
        pages[kind+("s" if kind=="resource" else "")+".md"] = "\n".join(lines)+"\n"
    return entries, pages


def check_pages(pages, folder=PAGES):
    """Compare logical text, independent of Git EOL conversion. Do not delete unexpected files."""
    extra = {p.name for p in folder.glob("*.md")} - pages.keys()
    changed = [name for name, text in pages.items()
               if not (folder/name).is_file() or (folder/name).read_text("utf8") != text]
    if extra or changed:
        raise ValueError(f"Stale generated API pages: {sorted(extra | set(changed))}; run tools/knowledge.py --write")


def differences(before, after, *, signatures_only=False):
    """Report exactly the facts that changed, ordered by public name and field."""
    changed = {}
    for name in sorted(before.keys() & after.keys()):
        old, new = before[name], after[name]
        fields = {"signature"} if signatures_only else old.keys() | new.keys()
        changes = {field: {"before": old.get(field), "after": new.get(field)}
                   for field in sorted(fields) if old.get(field) != new.get(field)}
        if changes:
            changed[name] = changes
    return dict(added=sorted(after.keys()-before.keys()), removed=sorted(before.keys()-after.keys()),
                changed=changed)


def compare(kit, entries):
    """Read only published data. A pre-index kit can attest signatures, not past rules."""
    version = (kit/"VERSION").read_text("utf8").strip()
    current = (ROOT/"VERSION").read_text("utf8").strip()
    index = kit/INDEX.relative_to(ROOT)
    api = kit/"api"
    names = json.loads((api/"catalog.json").read_text("utf8"))
    if not version or not isinstance(names, list) or not names or not all(
            isinstance(name,str) and name.isascii() and name.isidentifier() for name in names):
        raise ValueError(f"Invalid UI catalog or version in {kit}")
    limited = not index.is_file()
    old = {} if limited else json.loads(index.read_text("utf8"))
    ui = {k[3:] for k in old if k.startswith("ui.")}
    if len(set(names)) != len(names) or (not limited and ui != set(names)):
        raise ValueError(f"Inconsistent UI inventory in {kit}")
    for name in names:
        key = "ui." + name
        row = json.loads((api/f"ui-{name}.json").read_text("utf8"))
        if limited:
            old[key] = {"signature": row["signature"]}
        if row["name"] != name or not isinstance(row["signature"], str) or old[key]["signature"] != row["signature"]:
            raise ValueError(f"Inconsistent UI signature: {kit}: {name}")
    if limited:
        entries = {k:v for k,v in entries.items() if k.startswith("ui.")}
    sdk = kit/"sdk"
    breaks = breaking_changes(sdk, ROOT/"sdk") if (sdk/"corig/__init__.py").is_file() else None
    return dict(baseline=version, current=current, signatures_only=limited,
                sdk_breakages=breaks, **differences(old, entries, signatures_only=limited))


def check_outputs(entries, pages):
    """Name stale public fields before any packaging work or source regeneration."""
    previous = json.loads(INDEX.read_text("utf8")) if INDEX.is_file() else {}
    if previous != entries:
        delta = differences(previous, entries)
        raise ValueError("Stale development index; run tools/knowledge.py --write: " +
                         json.dumps(delta, ensure_ascii=False))
    check_pages(pages)


if __name__ == "__main__":
    import argparse
    parser = argparse.ArgumentParser(description=__doc__)
    mode = parser.add_mutually_exclusive_group()
    mode.add_argument("--write", action="store_true", help="refresh the generated skill pages")
    mode.add_argument("--check", action="store_true", help="check generated outputs (default)")
    report = parser.add_mutually_exclusive_group()
    report.add_argument("--coverage", action="store_true", help="print checked contract counts as JSON")
    report.add_argument("--compare", type=Path, metavar="KIT", help="compare public SDK and published contracts")
    args = parser.parse_args()
    entries, pages = compile_model()
    if args.write:
        PAGES.mkdir(parents=True,exist_ok=True)
        for name, text in pages.items():
            (PAGES/name).write_text(text,"utf8",newline="\n")
        INDEX.write_text(json.dumps(entries,ensure_ascii=False,indent=2)+"\n","utf8",newline="\n")
    check_outputs(entries,pages)
    if args.coverage:
        print(json.dumps(coverage(entries), ensure_ascii=False, indent=2))
    elif args.compare:
        print(json.dumps(compare(args.compare, entries), ensure_ascii=True, indent=2))
    else:
        print(f"{len(entries)} public development contracts, {len(pages)} skill pages")
