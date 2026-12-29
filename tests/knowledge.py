"""Offline knowledge compiler checks; pass an isolated kit for real CLI/WebView exercises."""
from copy import deepcopy
import json
import os
from pathlib import Path
import subprocess
import sys

from evidence import workspace

ROOT = Path(__file__).resolve().parents[1]
work = workspace()
os.environ["CORIG_DATA"] = str(work/"profile")
sys.path.insert(0, str(ROOT/"tools"))
import knowledge as build

CASES = {"button": ("单击", "click", "hold", [2]),
         "scope": ("暂停显示", "live", "history", [1, 2, 3, 4]),
         "parameter_table": ("参数事务", "create", "bind", [1, 3, 4, 5, 7, 8, 9]),
         "custom": ("面板回调", "markup", "panel", [2])}


def assert_invalid(model, ui, expected):
    """A broken fixture must fail for its own reason."""
    try:
        build.validate(model, ui, build.runtime_api())
    except ValueError as exc:
        assert expected in str(exc), exc
    else:
        raise AssertionError(expected)


def reject(model, change, expected):
    bad = deepcopy(model)
    change(bad["guides"]["scope"])
    assert_invalid(bad, build.ui_api(), "guides.scope: " + expected)


def check_changes(entries, model):
    """Verify both directions of public changes and detect stale references to removed fields."""
    altered = deepcopy(entries)
    altered.pop("ui.scope")
    altered["ui.new_view"] = {"signature":"()"}
    altered["ui.button"]["decision"]["actions"]["click"] = "changed"
    altered["ui.custom"]["signature"] = "(html)"
    delta = build.differences(entries, altered)
    assert delta["added"] == ["ui.new_view"] and delta["removed"] == ["ui.scope"]
    assert set(delta["changed"]) == {"ui.button", "ui.custom"}
    assert delta["changed"]["ui.custom"]["signature"] == {"before":entries["ui.custom"]["signature"], "after":"(html)"}
    assert delta["changed"]["ui.button"]["decision"]["after"]["actions"]["click"] == "changed"
    assert list(build.differences(entries, altered, signatures_only=True)["changed"]) == ["ui.custom"]
    ui = build.ui_api().copy()
    # Switching to another public signature must invalidate the previous parameter list.
    ui["scope"] = ui["button"]
    assert_invalid(model, ui, "guides.scope: unknown parameter wave")
    missing = deepcopy(model)
    next(names for names in missing["groups"].values() if "scope" in names).remove("scope")
    assert_invalid(missing, build.ui_api(), "scope: public=True, memberships=0")


def guardrails(model, entries):
    """Exercise the real loader and CUE failure paths; never import the fixture packages."""
    import shutil
    from development import cli_contracts, resources
    failures = []
    def rejects(run, reason):
        try:
            run()
        except ValueError as error:
            assert reason in str(error), error
            failures.append(reason)
        else:
            raise AssertionError(f"Missing rejection: {reason}")

    source = ROOT/"sdk"
    sdk = work/"inventory"
    shutil.copytree(source/"corig", sdk/"corig")
    routes = build.discover(build.load(sdk))
    assert set(routes) == {k for k in entries if k.startswith(("runtime.", "ui."))}
    assert routes["runtime.SecondaryWindow.close"][1].canonical_path.endswith(".hide")
    assert entries["ui.slider"]["members"]["on_change"] == entries["ui.text"]["members"]["on_change"]
    nested = sdk/"corig"/"unlisted"
    nested.mkdir()
    (nested/"__init__.py").write_text("raise RuntimeError('must not import')", "utf8")
    (nested/"sample.py").write_text("def probe(*, value): return value\n", "utf8")
    found = build.discover(build.load(sdk))
    assert set(found)-routes.keys() == {"runtime.unlisted.sample.probe"}
    rejects(lambda: build.check_inventory(found, model), "runtime.unlisted.sample.probe")
    rejects(lambda: build.check_inventory({k:v for k,v in routes.items() if k!="runtime.App"}, model),
            "obsolete: ['runtime.App']")
    assert any(b["path"] == "corig.unlisted" for b in build.breaking_changes(sdk, source))
    changed = work/"changed"
    shutil.copytree(sdk, changed)
    (changed/"corig/unlisted/sample.py").write_text("def probe(*, value, mandatory): return value\n", "utf8")
    changes = build.breaking_changes(sdk, changed)
    assert any(b["path"] == "corig.unlisted.sample.probe" and b["after"] == "mandatory" for b in changes), changes
    bad = deepcopy(model)
    bad["domains"]["application"]["contracts"]["ui.scope"] = entries["ui.scope"]
    rejects(lambda: build.flatten(bad), "Multiple functional owners")
    invalid = deepcopy(model["contracts"])
    invalid["cli.capture"]["params"].pop("digest")
    rejects(lambda: list(cli_contracts(invalid)), "missing parameters ['digest']")
    invalid["resource.waveform"]["events"] = "configure"
    rejects(lambda: list(resources(invalid)), "undocumented actions")
    rejects(lambda: build.coverage({}), "empty contract inventory")
    for key, field in (("ui.button","interaction"), ("resource.serial_io","lifecycle"),
                       ("runtime.SampleStream","threading"), ("runtime.Transaction","state"),
                       ("runtime.App","lifecycle"), ("runtime.Session","errors"),
                       ("runtime.Loopback","threading"), ("cli.update","errors"),
                       ("cli.share","lifecycle")):
        # Build an isolated, otherwise valid domain and remove precisely the required field.
        sample = work/key
        sample.mkdir()
        shutil.copyfile(ROOT/"knowledge/model.cue", sample/"model.cue")
        row = deepcopy(model["contracts"][key])
        for name in ("group", "domain"):
            row.pop(name)
        row.pop(field)
        domain = dict(title="sample", contracts={key:row})
        (sample/"test.cue").write_text("package knowledge\ndomains: sample: "+json.dumps(domain,ensure_ascii=False),"utf8")
        rejects(lambda: build.export(sample, routes), key+'".'+field)
    return failures


def resource_override(cli):
    """A same-name project extension must not inherit the builtin contract or run its driver."""
    project = work/"shadow"
    folder = project/"resources/button"
    folder.mkdir(parents=True)
    (project/"main.py").write_text("raise RuntimeError('must not run')", "utf8")
    (folder/"resource.toml").write_text('id="button"\nversion="1.0.0"\ndescription="project button"\n', "utf8")
    (folder/"__init__.py").write_text("raise RuntimeError('must not import')\nclass Local:\n    def __init__(self, sensor): self.sensor=sensor\n", "utf8")
    row, = cli("describe", "resource.button", "--knowledge", "--project", project/"main.py")
    assert "sensor" in row["signature"] and "knowledge" not in row, row


def compiler():
    """Two clean compiles must agree; both generated surfaces must match the source."""
    model = build.export()
    entries, pages = build.compile_model()
    assert (entries, pages) == build.compile_model()
    build.check_outputs(entries, pages)
    assert {k[3:] for k in entries if k.startswith("ui.")} == set(build.ui_api()) and len(build.ui_api()) >= 95
    assert {k[8:] for k in entries if k.startswith("runtime.")} == set(build.runtime_api())
    assert CASES.keys() <= model["guides"].keys()
    check_changes(entries, model)
    reject(model, lambda x: x["related"].append("ui.nonexistent"), "unknown public reference")
    reject(model, lambda x: x["parameters"].append("wrong"), "unknown parameter")
    reject(model, lambda x: x["decision"]["branches"][0].update(when=False), "decision: conflicting")
    reject(model, lambda x: x["decision"]["branches"][0].update(action="broken"), "decision: undefined")
    reject(model, lambda x: x["decision"]["branches"].pop(), "decision: conflicting or missing")
    malformed = work/"bad"
    malformed.mkdir()
    (malformed/"model.cue").write_bytes((ROOT/"knowledge/model.cue").read_bytes())
    (malformed/"bad.cue").write_text('package knowledge\nguides: scope: goal: 123\n', "utf8")
    try:
        build.export(malformed)
    except ValueError as exc:
        assert "guides.scope.goal" in str(exc), exc
    else:
        raise AssertionError("malformed CUE input accepted")
    from development import check_call, check_params
    from inspect import signature
    button = build.ui_api()["button"]
    for test, expected in (
        (lambda: check_params("ui.button", {"params":{}}, {"label"}), "missing parameters"),
        (lambda: check_call("ui.button", "ui.button(1, 2)", button, signature(button), False), "too many positional"),
    ):
        try:
            test()
        except ValueError as exc:
            assert expected in str(exc), exc
        else:
            raise AssertionError(expected)
    return entries, pages, guardrails(model, entries)


def offline_examples(entries,cli):
    """Only run fixed, side-effect-free examples. A changed command requires review."""
    from collections import Counter
    args={"categories":(),"capabilities":(),"describe":("ui.scope",),
          "examples":("ui.button",),"find":("badge",),"search":("waveform",)}
    results={}
    for name,words in args.items():
        expected=" ".join(("corig",name,*words))
        assert entries["cli."+name]["example"]==expected, name
        results[name]=cli(name,*words)
    assert results["categories"]==dict(Counter(c for row in cli("search","--limit","0") for c in row["categories"]))
    assert "resources" not in results["capabilities"]
    assert results["describe"][0]["name"]=="scope"
    assert "ui.button" in results["examples"][0]["guide"]
    assert "badge" in results["find"]["ui"]
    assert "waveform" in {row["id"] for row in results["search"]}
    return list(results)


def serial_example(row):
    """Run the documented simulation, never a physical port or a driver probe."""
    from corig.traffic import Loopback
    scope={}
    exec(row["imports"]+"\n"+row["example"],scope)
    port=scope["port"]
    assert isinstance(port.simulation,Loopback) and not port.state()["connected"]
    try:
        port.open()
        port.send("PING",ending="\r\n")
        state=port.state()
        assert state["tx_bytes"]==state["rx_bytes"]==6 and state["rx_hex"]==state["tx_hex"]
    finally:
        port.close()
    port.close()
    assert not port.state()["connected"]
    return {k:state[k] for k in ("tx_bytes","rx_bytes")}


def construct_ui(entries):
    """Build exactly the public examples in preview mode; never enter the host loop."""
    from contracts.examples import runnable
    built=[]
    for key,row in entries.items():
        if not key.startswith("ui."):
            continue
        name=key[3:]
        source=row["example"]
        app_source=runnable(name)
        assert app_source in (source, source+"\napp.show(item)\napp.run()\n"), key
        ns={}
        exec(compile(app_source.removesuffix("app.run()\n"), key, "exec"),ns)
        assert ns["app"].mode=="preview" and "item" in ns, key
        if name=="sync_state":
            assert ns["limit"].value==25
        else:
            assert ns["item"] is not None, key
        built.append(name)
    return built


def verify(kit):
    """Query public commands, then exercise exactly the code the user reads."""
    entries, pages, rejected = compiler()
    def cli(*args):
        cmd = [kit/"corig.exe"] if kit else [sys.executable, "-B", ROOT/"sdk/cli.py", ROOT/"corig.exe"]
        proc = subprocess.run([*cmd,*args], cwd=work, capture_output=True, timeout=90)
        if proc.returncode:
            raise AssertionError((args, proc.stderr.decode("utf8")[-500:], proc.stdout.decode("utf8")[:900]))
        return json.loads(proc.stdout)
    counts = {domain:sum(key.startswith(domain+".") for key in entries) for domain in ("runtime","ui","resource","cli")}
    report = dict(signatures=counts["ui"], contracts=counts, pages=len(pages), negative=10+len(rejected), queries=[], exercises={})
    report["guardrails"] = rejected
    report["coverage"] = build.coverage(entries)
    previous=os.environ.get("CORIG_PREVIEW")
    os.environ["CORIG_PREVIEW"]="1"
    try:
        report["ui_constructed"] = construct_ui(entries)
    finally:
        if previous is None:os.environ.pop("CORIG_PREVIEW")
        else:os.environ["CORIG_PREVIEW"]=previous
    assert len(report["ui_constructed"]) == counts["ui"]
    fields=entries["resource.ansi_terminal"]["params"]
    for key in ("columns", "rows", "history_lines"):
        shape=json.loads(fields[key].rsplit(" · ",1)[1])
        assert shape["min"] <= shape["default"] <= shape["max"], key
    if kit:
        delta = build.compare(kit, entries)
        assert not delta["signatures_only"] and delta["baseline"] == delta["current"], delta
        assert not any(delta[k] for k in ("added", "removed", "changed")), delta
        assert delta["sdk_breakages"] == [], delta["sdk_breakages"]
        report["version"] = delta["current"]
        report["differences"] = delta["changed"]
    # Public process boundary, not just a comparison against the generated JSON file.
    keys = list(entries)
    for i in range(0, len(keys), 48):
        selected = keys[i:i+48]
        rows = cli("describe", *selected, "--knowledge")
        assert len(rows)==len(selected), (selected, len(rows))
        for key,row in zip(selected,rows):
            assert row["name"] == key.partition(".")[2], key
            assert dict(row["knowledge"], signature=row["signature"]) == entries[key], key
    report["projections"] = len(keys)
    report["cli_examples"]=offline_examples(entries,cli)
    report["serial_simulation"]=serial_example(entries["resource.serial"])
    resource_override(cli)
    report["resource_override"] = True
    assert "scope" in cli("find", "visualization")["ui"]
    assert "verify" in cli("find", "verify")["cli"]
    assert not entries["cli.verify"]["packaged"] and entries["cli.inspect"]["packaged"]
    assert "read-only" == entries["runtime.SecondaryWindow.visible"]["access"]
    for name, (query,no,yes,expected) in CASES.items():
        exercise = entries["ui."+name]["exercise"]
        assert name in cli("find", query)["ui"]
        row, = cli("describe", "ui."+name, "--knowledge")
        assert row["name"] == name and dict(row["knowledge"],signature=row["signature"]) == entries["ui."+name]
        assert set(row) == {"name", "signature", "knowledge"}
        decision = row["knowledge"]["decision"]
        assert {r["when"]:r["action"] for r in decision["branches"]} == {False:no, True:yes}
        refs = row["knowledge"]["related"]
        related = cli("describe",*refs,"--brief")
        assert len(related)==len(refs) and all("error" not in x for x in related), related
        guide, = cli("describe",name,"--guide")
        qualified, = cli("describe","ui."+name,"--guide")
        assert guide["guide"] == qualified["guide"], name
        page = pages[name+".md"]
        code = page.split("```python\n")[1].split("```")[0]
        assert code == guide["guide"].rstrip()+"\n"
        compile(code, name+".py", "exec")
        report["queries"].append(name)
        if kit:
            assert (kit/"skills/corig-app/references/api"/(name+".md")).read_text("utf8")==page
            entry = work/name/"main.py"
            entry.parent.mkdir()
            entry.write_text(code, "utf8")
            receipt = cli("verify",entry,"--exercise",exercise,"--output",work/(name+"-proof"))
            assert receipt["ok"] and len(receipt["reports"]) == 1, receipt
            result = receipt["reports"][0]
            assert result["layers"]["business"] == "asserted" and result["asserted"] == expected, result
            report["exercises"][name] = dict(exercise=exercise, asserted=result["asserted"])
    assert "knowledge" not in cli("describe","button","--brief")[0]
    assert "knowledge" in cli("describe","button","--contract")[0]
    (work/"knowledge.json").write_text(json.dumps(report,ensure_ascii=False,indent=2),"utf8")
    print(report)


if __name__=="__main__":
    verify(Path(sys.argv[1]).resolve() if len(sys.argv)>1 else None)
