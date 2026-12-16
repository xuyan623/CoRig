"""Offline project checks, reproducible viewports and verified Windows delivery."""
import ast
import json
import os
from pathlib import Path
import shutil
import subprocess
import tempfile
import tomllib
from zipfile import ZipFile

import catalog

SIZES = ("960x540","1010x623","1280x720","1440x900","1920x1080")
LAYOUTS = ("instrument","workbench","monitor","experiment","analysis")


def commands(cmds, packaged):
    """Packaged applications only expose live control inspection."""
    u = cmds.add_parser("ui",help="Inspect Web controls, or review a trusted project offline")
    u.add_argument("action",choices=("tree","click","set","select","check","capture","review"))
    u.add_argument("target",nargs="?")
    u.add_argument("value",nargs="?")
    u.add_argument("--app")
    u.add_argument("--size")
    u.add_argument("--all-pages",action="store_true")
    u.add_argument("--output",type=Path)
    u.add_argument("--matrix",choices=["standard"])
    u.add_argument("--scenario")
    u.add_argument("--replay",type=Path)
    u.set_defaults(packaged=packaged)
    if packaged:
        return
    cmds.add_parser("doctor",help="Verify runtime and toolchain")
    new = cmds.add_parser("new",help="Create an editable offline-ready starter")
    new.add_argument("folder",type=Path)
    new.add_argument("--layout",choices=LAYOUTS,default="workbench")
    check = cmds.add_parser("check",help="Static syntax, API, locale and dependency checks")
    check.add_argument("entry",type=Path)
    check.add_argument("--portable",action="store_true")
    preview = cmds.add_parser("preview",help="Run trusted preview code with device actions disabled")
    preview.add_argument("entry",type=Path)
    preview.add_argument("--hidden",action="store_true")
    preview.add_argument("--scenario")
    preview.add_argument("--replay",type=Path)


def scaffold(folder,layout):
    """An actual offline CSV scope. No generated data or implicit hardware startup."""
    views = dict(instrument="ui.instrument(workspace=plot,status=[count])",
                 workbench='ui.workbench(sidebar=[controls],workspace=plot,status=[count])',
                 monitor="ui.monitor(workspace=plot,metrics=[count])",
                 experiment='ui.experiment(steps=[controls],workspace=plot,status=[count])',
                 analysis='ui.analysis(filters=[hold,resume],workspace=plot,status=[count])')
    folder.mkdir(parents=True,exist_ok=False)
    title=json.dumps(folder.name,ensure_ascii=False)
    (folder/"corig.toml").write_text('[app]\nname = '+title+'\n',"utf8")
    code = '''"""CSV scope. Replace the stream producer with the application device when ready."""
import csv
import time
from corig import App, ui
from corig.streams import SampleStream, Samples
from corig.resources.curves import Curves

app = App(TITLE)
source = SampleStream(1)
wave = Curves(source)
app.add("wave",wave)


@app.scenario("replay")
def replay(path):
    """Read one numeric column without a header or device side effects."""
    with path.open(encoding="utf-8-sig",newline="") as stream:
        rows = tuple((float(row[0]),) for row in csv.reader(stream) if row)
    if rows:
        source.publish(Samples(1,time.monotonic_ns(),rows))


plot = wave.view()
count = ui.readout(wave,"received","@tr:sample_count")
hold = ui.command(wave,"pause","@tr:hold")
resume = ui.command(wave,"resume","@tr:resume")
controls = ui.actions(hold,resume)
app.show(LAYOUT)
app.run()
'''
    (folder/"main.py").write_text(code.replace("LAYOUT",views[layout]).replace("TITLE",title),"utf8")
    return dict(entry=str((folder/"main.py").resolve()),layout=layout)


def doctor():
    """Check the trusted pin separately from the per-file troubleshooting inventory."""
    root = Path(__file__).resolve().parents[1]
    base = root if (root/"environment.toml").exists() else root/"build/runtime/portable"
    with tempfile.TemporaryDirectory() as tmp:
        dest = Path(tmp)/"runtime"
        shutil.copytree(base/"runtime",dest,ignore=lambda folder,names:
            [n for n in names if Path(folder).name=="__pycache__" and n.endswith(".pyc")])
        ok = catalog.fingerprint(dest)==tomllib.loads((base/"environment.toml").read_text("utf8"))["runtime_sha256"]
    return dict(ok=ok,version=(root/"VERSION").read_text().strip(),runtime=str(base/"runtime"),
                skill=(root/"skills/corig-app/SKILL.md").is_file(),themes=sorted(p.stem for p in (root/"themes").glob("*.toml")))


def check(path,portable):
    """Check direct constructor calls and translations without importing project code."""
    from inspect import signature
    from corig import ui
    entry = catalog.project_entry(path)
    files = catalog.project_files(entry,Path(tempfile.gettempdir())/"corig-static-check")
    issues = []
    keys = set()
    resources = set()
    for p in {entry,*files.values()}:
        if p.suffix!=".py":
            continue
        tree = ast.parse(p.read_text("utf-8-sig"),str(p))
        # Resolve only direct resource imports. Do not execute annotations or third-party code.
        constructors = {}
        bindings = {}
        for resource in catalog.imports(p):
            resources.add(resource)
            if not (entry.parent/"resources"/resource).is_dir():
                try:
                    catalog.find(resource)
                except (ValueError,FileNotFoundError) as error:
                    issues.append(dict(file=p.name,resource=resource,problem=str(error)))
        for stmt in tree.body:
            if isinstance(stmt,ast.ImportFrom) and (stmt.module or "").startswith("corig.resources."):
                module = stmt.module.split(".")[2]
                if (entry.parent/"resources"/module).is_dir():
                    continue
                try:
                    classes = catalog.describe(module)["classes"]
                except (ValueError,FileNotFoundError):
                    continue
                for alias in stmt.names:
                    if alias.name in classes:
                        constructors[alias.asname or alias.name] = (module,classes[alias.name]["methods"])
            if isinstance(stmt,ast.Assign) and isinstance(stmt.value,ast.Call):
                constructor = ast.unparse(stmt.value.func)
                if constructor in constructors:
                    resource,methods = constructors[constructor]
                    if resource=="curves" and (stmt.value.args or any(k.arg=="source" for k in stmt.value.keywords)):
                        methods=catalog.describe("waveform")["classes"]["Waveform"]["methods"]
                    bindings[ast.unparse(stmt.targets[0])]=methods
                    if resource=="curves" and any(k.arg=="line_width" for k in stmt.value.keywords):
                        issues.append(dict(file=p.name,line=stmt.lineno,problem="Move line_width to .view()"))
        for node in ast.walk(tree):
            if not isinstance(node,ast.Call):
                continue
            fn=ast.unparse(node.func)
            if fn=="ui.command" and len(node.args)>=2 and isinstance(node.args[1],ast.Constant):
                methods=bindings.get(ast.unparse(node.args[0]))
                if methods and node.args[1].value not in methods:
                    issues.append(dict(file=p.name,line=node.lineno,problem="Unknown action "+str(node.args[1].value)))
            if fn=="tr" and node.args and isinstance(node.args[0],ast.Constant) and any(
                    k.arg=="owner" and isinstance(k.value,ast.Constant) and k.value.value=="app" for k in node.keywords):
                keys.add(node.args[0].value)
            if not fn.startswith("ui.") or any(k.arg is None for k in node.keywords) or any(isinstance(a,ast.Starred) for a in node.args):
                continue
            try:
                call=getattr(ui,fn[3:])
                signature(call).bind(*node.args,**{k.arg:k.value for k in node.keywords})
            except (AttributeError,TypeError,ValueError) as exc:
                issues.append(dict(file=p.name,line=node.lineno,problem=str(exc)))
    texts={p.name:tomllib.loads(p.read_text("utf8")) for p in (entry.parent/"locales").glob("*.toml")}
    expected=keys.union(*(set(t) for t in texts.values()))
    for name,values in texts.items() or ([("locales",{})] if keys else []):
        if expected-values.keys():
            issues.append(dict(file=name,missing=sorted(expected-values.keys())))
    if portable:
        from release import check_imports
        import sys
        with tempfile.TemporaryDirectory() as temp:
            app=Path(temp)/"source"
            catalog.bundle(entry,app)
            check_imports(Path(sys.executable),app)
        if not doctor()["ok"]:
            issues.append(dict(problem="Runtime fingerprint"))
    return dict(ok=not issues,issues=issues,resources=sorted(resources))


def verify_product(result):
    """Exercise an extracted copy under an isolated profile. Preview still requires trusted code."""
    exe=Path(result["executable"]).resolve()
    with tempfile.TemporaryDirectory(ignore_cleanup_errors=True) as tmp:
        folder=Path(tmp)
        if "zip" in result:
            with ZipFile(result["zip"]) as z:
                z.extractall(folder)
            exe=folder/exe.parent.name/exe.name
        else:
            shutil.copytree(exe.parent,folder/"app-copy")
            exe=folder/"app-copy"/exe.name
        env=dict(os.environ,LOCALAPPDATA=str(folder/"profile"),CORIG_PREVIEW="1")
        def invoke(*args):
            return json.loads(subprocess.check_output([exe,*args],env=env,timeout=40))
        info=invoke("--hidden")
        app=info["app"]
        try:
            details=invoke("inspect","--app",app)
            if details.get("display_errors") or info["visible"] or info["shows"]:
                raise ValueError("Preview failed: "+str(details.get("display_errors")))
            if info["view"]:
                invoke("capture","--view",info["view"],"--app",app,"--output",folder/"proof.png")
        finally:
            invoke("stop","--app",app)
        return "isolated-preview"


def review(o,app,request):
    """Review a private hidden instance. Walk reachable pages without clicking business actions."""
    if o.output:
        o.output.mkdir(parents=True,exist_ok=False)
    results=[]
    profiles=[(o.size,None,None)]
    if o.matrix:
        profiles=[(s,t,l) for s in SIZES for t in ("dark","light") for l in ("zh-CN","en-US")]
    for size,theme,language in profiles:
        if theme:
            request(app,op="theme",theme=theme)
            request(app,op="language",language=language)
        def walk(route):
            report=request(app,op="ui",action="tree",size=size if not route else None)
            record=dict(size=report["size"],theme=theme,language=language,tabs=list(route),issues=report["issues"])
            if o.output:
                path=o.output/f"{len(results):03d}.png"
                pic=request(app,op="capture",view="dashboard")
                if pic["shows"] or pic["activations"]:
                    raise ValueError("Unexpected visible window")
                path.write_bytes(pic["png"])
                record["file"]=path.name
            results.append(record)
            if not (o.all_pages or o.action=="review"):
                return
            for tab in report["tabs"]:
                group=tab["id"].split(".")[0]
                if tab["active"] or any(r.split(".")[0]==group for r in route):
                    continue
                current=next(t["id"] for t in report["tabs"] if t["active"] and t["id"].split(".")[0]==group)
                request(app,op="ui",action="select",target=tab["id"])
                walk([*route,tab["id"]])
                request(app,op="ui",action="select",target=current)
        walk([])
    problems=[r for r in results if r["issues"]]
    if o.output:
        # A local, script-free contact sheet. Only generated file names go into HTML.
        tiles = [f'<a href="{r["file"]}"><img loading="lazy" width="360" src="{r["file"]}"><br>'
                 f'{r["file"]} · {r["size"]} · {r["theme"]} · {r["language"]} · {len(r["issues"])} issues</a>'
                 for r in results]
        (o.output/"index.html").write_text('<meta charset="utf-8"><title>CoRig UI</title>'
            '<style>body{background:#13161b;font:14px system-ui}a{display:inline-block;color:#eee;margin:12px}</style>'
            + "".join(tiles),"utf8")
        (o.output/"report.json").write_text(json.dumps(results,ensure_ascii=False,indent=2),"utf8")
    return dict(ok=not problems,pages=len(results),failed=len(problems),examples=problems[:3],
                output=str(o.output.resolve()) if o.output else None)


def execute(o,exe,start,request):
    if o.op=="new":
        return scaffold(o.folder,o.layout)
    if o.op=="doctor":
        return doctor()
    if o.op=="check":
        return check(o.entry,o.portable)
    if o.op=="ui" and o.app:
        if o.action not in ("tree","click","set","select","check"):
            raise ValueError("Review a project path instead of an active window")
        report=request(o.app,op="ui",action=o.action,target=o.target,value=o.value,size=o.size)
        if o.action=="check":
            return dict(ok=not report["issues"],issues=report["issues"])
        return report
    if o.op=="ui" and (o.packaged or o.action not in ("check","review","capture") or not o.target):
        raise ValueError("Supply --app or a project path for review")
    if o.replay and o.scenario:
        raise ValueError("Choose one scenario or replay")
    if o.op=="ui" and o.action=="capture" and not o.output:
        raise ValueError("Supply --output with a new folder")
    os.environ["CORIG_PREVIEW"]="1"
    os.environ["CORIG_SCENARIO"]="replay" if o.replay else o.scenario or ""
    if o.replay:
        os.environ["CORIG_REPLAY"]=str(o.replay.resolve(strict=True))
    project=o.entry if o.op=="preview" else Path(o.target)
    info=start(exe,project,o.op=="ui" or o.hidden,False)
    if o.op=="preview":
        return info
    try:
        return review(o,info["app"],request)
    finally:
        request(info["app"],op="stop")
