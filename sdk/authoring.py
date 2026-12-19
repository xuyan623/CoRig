"""Offline project checks, reproducible viewports and verified Windows delivery."""
import ast
import json
import os
from pathlib import Path
import shutil
import subprocess
import tempfile
import tomllib
from zipfile import ZipFile,BadZipFile

import catalog

SIZES = ("960x540","1010x623","1280x720","1440x900","1920x1080")
LAYOUTS = ("instrument","workbench","monitor","experiment","analysis","workspace","tuning","acquisition","calibration","maintenance")


EXAMPLES = {
    "template":'ui.template("dashboard.html", plot=ui.plot(speed))',
    "scope":"ui.scope(wave)",
    "shell":'ui.shell(pages, toolbar=ui.toolbar(connect), status=ui.statusbar(count))',
    "form":'ui.form((ui.text_label("Speed"), ui.number("rpm")))',
    "notice":'ui.notice(ui.value("Offline"), reconnect)',
    "inspector":'ui.inspector(settings, apply)',
    "hexadecimal":'ui.hexadecimal("ID", name="address", size=2)',
    "section":'ui.section("Output", ui.value("Current"), appearance="outlined")',
    "Style":'ui.button("Reset", **ui.Style(radius=6, border="border"))',
    "custom":'ui.custom("views/meter.html", state=read, actions={"reset": reset}, name="meter")',
    "repeat":'ui.repeat(lambda: keys, key=str, render=lambda k: ui.text(k,name="edit"), name="rows")',
    "workspace":'ui.workspace(center=ui.value("Speed"), left=ui.button("Reset"))',
    "hold_button":'ui.hold_button("JOG", name="jog", on_press=start, on_release=stop)',
    "parameter_table":'ui.parameter_table(ui.number("Speed", name="speed"), read=read, write=write)',
    "parameter":'ui.parameter("Gain", name="gain", read=read_gain, apply=set_gain)',
    "modes":'ui.modes({"idle":ui.value("Ready")}, current=lambda:mode.value)',
}


def commands(cmds, packaged):
    """Packaged applications only expose live control inspection."""
    u = cmds.add_parser("ui",help="Inspect Web controls, or review a trusted project offline")
    u.add_argument("action",choices=("tree","click","set","select","check","reveal","explain","capture","review","catalog","describe"))
    u.add_argument("target",nargs="?")
    u.add_argument("value",nargs="?")
    u.add_argument("--app")
    u.add_argument("--size")
    u.add_argument("--include-hidden",action="store_true")
    u.add_argument("--all-pages",action="store_true")
    u.add_argument("--output",type=Path)
    mode=u.add_mutually_exclusive_group()
    mode.add_argument("--matrix",choices=["standard"])
    for flag in ("quick","changed","full"):
        mode.add_argument("--"+flag,action="store_true")
    u.add_argument("--scenario")
    u.add_argument("--replay",type=Path)
    u.set_defaults(packaged=packaged)
    if packaged:
        return
    diagnose=cmds.add_parser("diagnose",help="Static review of a project without importing it")
    diagnose.add_argument("entry",type=Path)
    describe=cmds.add_parser("describe",help="Look up multiple UI factories")
    describe.add_argument("names",nargs="+")
    for flag in ("brief","events","examples","limitations"):
        describe.add_argument("--"+flag,action="store_true")
    cmds.add_parser("capabilities",help="List available UI factories and offline review modes")
    cmds.add_parser("doctor",help="Verify runtime and toolchain")
    new = cmds.add_parser("new",help="Create an editable offline-ready starter")
    new.add_argument("folder",type=Path)
    new.add_argument("--layout",choices=LAYOUTS)
    new.add_argument("--profile")
    new.add_argument("--set",action="append",default=[])
    check = cmds.add_parser("check",help="Static syntax, API, locale and dependency checks")
    check.add_argument("entry",type=Path)
    check.add_argument("--portable",action="store_true")
    check.add_argument("--runtime",action="store_true",help="Start a trusted hidden preview and inspect it")
    project=cmds.add_parser("project",help="Inspect a project without executing it")
    project.add_argument("action",choices=["inspect"])
    project.add_argument("--capabilities",action="store_true")
    project.add_argument("entry",type=Path)
    verify=cmds.add_parser("verify",help="Check and review one or more explicit offline scenarios")
    verify.add_argument("entry",type=Path)
    verify.add_argument("--exercise",help="Run a trusted project-defined offline interaction sequence")
    verify.add_argument("--full",action="store_true")
    verify.add_argument("--responsive",action="store_true")
    u.add_argument("--responsive",action="store_true")
    verify.add_argument("--scenario",action="append")
    verify.add_argument("--replay",type=Path)
    verify.add_argument("--output",type=Path)
    verify.add_argument("--size",default="1010x623")
    preview = cmds.add_parser("preview",help="Run trusted preview code with device actions disabled")
    preview.add_argument("--watch",action="store_true")
    preview.add_argument("--app")
    preview.add_argument("entry",type=Path)
    preview.add_argument("--hidden",action="store_true")
    preview.add_argument("--scenario")
    preview.add_argument("--replay",type=Path)


def scaffold(folder,layout,spec,exe):
    """An actual offline CSV scope. No generated data or implicit hardware startup."""
    views = dict(workspace="ui.workspace(center=plot,toolbar=ui.toolbar(hold,resume),bottom=ui.statusbar(count))",
                 tuning="ui.workspace(center=plot,right=ui.column(controls,count))",
                 acquisition="ui.workspace(center=plot,toolbar=ui.toolbar(hold,resume,count))",
                 calibration="ui.workspace(center=plot,left=ui.column(controls,count))",
                 maintenance="ui.workspace(center=plot,left=controls,bottom=ui.statusbar(count))",
                 instrument="ui.instrument(workspace=plot,status=[count])",
                 workbench='ui.workbench(sidebar=[controls],workspace=plot,status=[count])',
                 monitor="ui.monitor(workspace=plot,metrics=[count])",
                 experiment='ui.experiment(steps=[controls],workspace=plot,status=[count])',
                 analysis='ui.analysis(filters=[hold,resume],workspace=plot,status=[count])')
    folder.mkdir(parents=True,exist_ok=False)
    title=json.dumps(folder.name,ensure_ascii=False)
    props=dict(language=spec["language"],theme=spec["theme"],theme_switch=spec["theme_switch"])
    if spec["profile"]!="quick" or spec["icon"]!="default" or spec["locales"]:
        body="[app]\nname = "+title+"\n"
        if spec["icon"]!="default":
            source=Path(spec["icon"])
            (folder/"icons").mkdir()
            shutil.copyfile(source,folder/"icons"/source.name)
            body+="icon = "+json.dumps("icons/"+source.name)+"\n"
        body+="\n[appearance]\n"+"".join(k+" = "+json.dumps(v)+"\n" for k,v in props.items())
        from versions import CURRENT
        body+="\n[corig]\nruntime = "+json.dumps(CURRENT)+"\n"
        body+="\n[creation]\n"+"".join(k+" = "+json.dumps(v)+"\n" for k,v in spec.items())
        (folder/"corig.toml").write_text(body,"utf8")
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
    from profiles import extras
    view=views[layout][:-1]+",density="+repr(spec["density"])+")"
    code=code.replace("LAYOUT",view).replace("App(TITLE)","App("+title+", language="+repr(props["language"])+", theme="+repr(props["theme"])+", theme_switch="+repr(props["theme_switch"])+")")
    (folder/"main.py").write_text(code,"utf8")
    return dict(entry=str((folder/"main.py").resolve()),layout=layout,profile=spec["profile"],
                created=extras(folder,spec,exe),verification=spec["verification"],
                delivery=dict(portable=spec["portable"],archive=spec["archive"]))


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
                if fn.count(".")>1:continue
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
    if o.quick: profiles=[(o.size or "1010x623",None,None)]
    if o.matrix or o.full:
        profiles=[(s,t,l) for s in SIZES for t in ("dark","light") for l in ("zh-CN","en-US")]
    if getattr(o,"responsive",False):
        profiles += [(s,None,None) for s in ("960x540","1280x720","1920x1080","2560x1440","1024x768","960x540")]
    for size,theme,language in profiles:
        if theme:
            request(app,op="theme",theme=theme)
            request(app,op="language",language=language)
        def walk(route):
            report=request(app,op="observe",output=bool(o.output),size=size if not route else None)
            record=dict(revision=report['revision'],size=report["size"],theme=theme,language=language,locale=report.get("locale"),
                        pixel_ratio=report.get("pixel_ratio"),tabs=list(route),issues=report["issues"],advice=report.get("advice",[]))
            record["warnings"]=report.get("warnings",[])
            record["unverified"]=report.get("unverified",[])
            if o.output:
                path=o.output/f"{len(results):03d}.png"
                pic=report
                if pic["shows"] or pic["activations"]:
                    raise ValueError("Unexpected visible window")
                path.write_bytes(pic["png"])
                record["file"]=path.name
            results.append(record)
            if not (o.all_pages or (o.action=="review" and not o.quick)):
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
        # Local crops use browser coordinates, leaving original PNGs untouched.
        crops=[]
        for row in problems:
            width,height=row["size"]
            for issue in row["issues"][:5]:
                at=issue.get("at")
                if not isinstance(at,list) or len(at)!=4: continue
                x,y,w,h=at
                if not all(isinstance(v,(int,float)) for v in at): continue
                x=max(0,min(width-280,x-24))
                y=max(0,min(height-136,y-24))
                crops.append(f'<a href="{row["file"]}"><div style="overflow:hidden;width:280px;height:136px;border:2px solid #e59160">'
                    f'<img src="{row["file"]}" style="width:{width}px;transform:translate(-{x}px,-{y}px)"></div>{row["file"]}</a>')
        # A local, script-free contact sheet. Only generated file names go into HTML.
        tiles = [f'<a href="{r["file"]}"><img loading="lazy" width="360" src="{r["file"]}"><br>'
                 f'{r["file"]} · {r["size"]} · {r["theme"]} · {r["language"]} · {len(r["issues"])} issues</a>'
                 for r in results]
        (o.output/"index.html").write_text('<meta charset="utf-8"><title>CoRig UI</title>'
            '<style>body{background:#13161b;font:14px system-ui}a{display:inline-block;color:#eee;margin:12px}</style>'
            + "".join(crops+tiles),"utf8")
        (o.output/"report.json").write_text(json.dumps(results,ensure_ascii=False,indent=2),"utf8")
    advice=list({(a["code"],a["id"]):a for row in results for a in row["advice"]}.values())
    warnings={(w["code"],w["id"]):w for row in results for w in row["warnings"]}
    return dict(ok=not problems,coverage="partial" if any(r["unverified"] for r in results) else "declared",
                warnings=list(warnings.values())[:10],unverified=sorted({k for r in results for k in r["unverified"]}),advice=advice[:5],pages=len(results),failed=len(problems),examples=problems[:3],
                output=str(o.output.resolve()) if o.output else None)


def runtime_api():
    """Describe public entry points using the signatures shipped with this SDK."""
    from corig import App,ui
    from corig.series import Series
    return {
        "App":(App,"app = App('Monitor')","Use one owner per device."),
        "service":(App.service,"service = app.service('sensor', live=Sensor, demo=Demo, preview=Preview)","No fallback to live. Poll runs on a worker only in live mode."),
        "series":(App.series,"history = app.series({'speed':'rpm'}); app.show(ui.plot(history))","Strictly increasing seconds per channel. None marks a gap."),
        "transaction":(App.transaction,"tx = app.transaction(send, target=current, timeout=2, on_done=done, on_error=failed)","Dispatch on the app thread. ACK does not confirm readback."),
        "parameter_grid":(ui.ParameterGrid.connect,"bridge = grid.connect(app, send, timeout=2)","Bind a new context on reconnect. Resolve with actual keyed values."),
        "submit":(App.submit,"app.submit(read, key='sensor', on_done=display)","Timeout is cooperative. A pending callback reserves the key."),
        "series.state":(Series.state,"history.state(800, tail=10)","Display envelope only. Use samples for analysis."),
        "series.view":(Series.view,"history.view(name='trend', tail=10)","Use separate names for independent viewports."),
    }


def inventory(path):
    """Report source evidence separately from suggestions requiring human review."""
    entry=catalog.project_entry(path)
    files=catalog.project_files(entry,entry.parent/"_review")
    calls=set()
    for p in {entry,*files.values()}:
        if p.suffix==".py":
            tree=ast.parse(p.read_text("utf-8-sig"))
            calls.update(ast.unparse(n.func) for n in ast.walk(tree) if isinstance(n,ast.Call))
    panels={}
    for key,p in files.items():
        if p.suffix.lower()==".qml":
            code=p.read_text("utf-8-sig")
            panels[key]=[hint for token,hint in (("Repeater","ui.table"),("TextField","ui.parameters"),
                        ("TextArea","ui.log"),("Canvas","ui.plot")) if token in code]
    return dict(entry=str(entry),resources=sorted(catalog.imports(entry)),
                packages=[k for k in files if k.endswith((".crpl","plugin.json"))],
                shared=list(catalog.shared_python(entry.parent)),native_panels=panels,
                composition=sorted(c for c in calls if c.startswith("ui.") or c.endswith((".show",".view","Station","Package"))),
                review=["Compare native actions, dialogs, exports and interlocks"] if panels else [])


def project_facts(path):
    """Inventory project declarations without importing modules or loading drivers."""
    entry=catalog.project_entry(path)
    packages=[]
    unverified=[]
    for name,file in catalog.project_files(entry,entry.parent/"_review").items():
        if file.suffix.lower()==".dll":
            unverified.append(name)
        if file.suffix.lower()!=".crpl" and file.name!="plugin.json":continue
        try:
            if file.suffix.lower()==".crpl":
                with ZipFile(file) as archive:
                    body=archive.read("plugin.json")
            else:body=file.read_bytes()
            manifest=json.loads(body.decode("utf-8-sig"))
            packages.append(dict(path=name,manifest=manifest))
        except (OSError,ValueError,KeyError,BadZipFile):
            unverified.append(name)
    return dict(declarations=packages,unverified=unverified,effects="static only")


def execute(o,exe,start,request):
    if o.op=="preview" and o.app:
        if str(o.entry)!="reload" or o.watch or o.replay or o.scenario:
            raise ValueError("Use preview reload --app ID")
        previous=request(o.app,op="preview_info")
        os.environ.update(CORIG_PREVIEW="1",CORIG_SCENARIO=previous["scenario"] or "")
        info=start(exe,Path(previous["entry"]),previous["hidden"],False)
        request(o.app,op="stop")
        return info
    if o.op=="diagnose":
        from migration import diagnose
        entry=catalog.project_entry(o.entry)
        files=[entry]
        if (entry.parent/"src").is_dir():
            files.extend(sorted((entry.parent/"src").rglob("*.py")))
        facts=project_facts(entry)
        return dict(files=len(files),assets=len(facts["declarations"]),unverified=facts["unverified"],advice=[dict(path=str(path),**row) for path in files
                    for row in diagnose(ast.parse(path.read_text("utf-8-sig")))])
    if o.op=="describe":
        from argparse import Namespace
        result=[]
        runtime=runtime_api()
        for name in o.names:
            name=name.removeprefix("ui.").removeprefix("App.")
            if name=="ui":
                row=dict(name=name,signature="corig.ui",example="corig ui catalog",events=[],
                         limitations="Use describe ui.NAME for the component signature.",
                         components=execute(Namespace(op="ui",action="catalog"),exe,start,request))
            elif name in runtime:
                import inspect
                fn,example,limit=runtime[name]
                row=dict(name=name,signature=str(inspect.signature(fn)),example=example,
                         limitations=limit,events=[],help=inspect.getdoc(fn) or "")
            elif name=="waveform":
                methods=catalog.describe(name)["classes"]["Waveform"]["methods"]
                row=dict(name=name,signature=methods["__init__"]["signature"],methods=methods,
                         events=[k for k in methods if not k.startswith("_") and k not in ("state","view")],
                         example="Waveform(stream, window=512)",limitations="Live display window up to 4096 samples. Use App.series for history.")
            else:
                row=execute(Namespace(op="ui",action="describe",target=name),exe,start,request)
            if o.brief or o.events or o.examples or o.limitations:
                keys=["name","signature"]
                if o.events:keys.append("events")
                if o.examples:keys.append("example")
                if o.limitations:keys.append("limitations")
                row={k:row[k] for k in keys}
            result.append(row)
        return result
    if o.op=="capabilities" or (o.op=="ui" and o.action in ("catalog","describe")):
        from corig import ui
        import inspect
        catalog_ui={k:v for k,v in vars(ui).items() if not k.startswith("_") and (k[0].islower() or k=="Style")
                    and callable(v) and getattr(v,"__module__","") in ("corig.ui","corig.monitoring")}
        if o.op=="capabilities":
            return dict(version=(Path(__file__).resolve().parents[1]/"VERSION").read_text().strip(),ui=sorted(catalog_ui),runtime=sorted(runtime_api()),
                        modes={"preview":"read-only device actions","demo":"explicit advance(ms)",
                               "replay":"declared replay source","live":"real services"},
                        review=["quick","changed","full","responsive","scenario","replay","exercise"])
        if o.action=="catalog":
            return sorted(catalog_ui)
        if o.target not in catalog_ui:
            raise ValueError("Unknown component. See ui catalog")
        fn=catalog_ui[o.target]
        events=[k for k,v in inspect.getmembers(fn) if getattr(v,"__corig_action__",False) or k.startswith("on_")]
        events.extend(k for k in inspect.signature(fn).parameters if k.startswith("on_") and k not in events)
        if o.target in ("plot","scope"):
            events.extend(["pause","resume","zoom","clear","export"])
        return dict(name=o.target,signature=str(inspect.signature(fn)),events=events,
                    limitations={"parameter_table":"Return actual readbacks or resolve the current ticket on the app thread.",
                                 "scope":"Groups a Waveform view by unit. One source clock.",
                                 "template":"Structural HTML and named slots only. Use custom for scripts.",
                                 "plot":"One clock. Explicit units must be convertible.",
                                 "hold_button":"A device-side timeout is still required.",
                                 "workspace":"Usable widths are measured in CSS pixels.",
                                 "custom":"Trusted local content only."}.get(o.target,""),
                    help=inspect.getdoc(fn) or "",example=EXAMPLES.get(o.target,""))
    if o.op=="new":
        from profiles import resolve,overrides
        spec=resolve(o.profile,overrides(o.set))
        if o.layout: spec["layout"]=o.layout
        return scaffold(o.folder,spec["layout"],spec,exe)
    if o.op=="doctor":
        return doctor()
    if o.op=="project":
        result=inventory(o.entry)
        if o.capabilities:result.update(project_facts(o.entry))
        return result
    if o.op in ("check","verify"):
        result=check(o.entry,getattr(o,"portable",False))
        if not result["ok"]:
            return result
        if o.op=="check":
            if o.runtime:
                os.environ["CORIG_PREVIEW"]="1"
                info=start(exe,o.entry,True,False)
                try:
                    details=request(info["app"],op="inspect")
                    errors=details.get("display_errors",{})
                    result["runtime"]=dict(preview=True,resources=list(details.get("resources",{})),
                                           shared=list(catalog.shared_python(catalog.project_entry(o.entry).parent)))
                    if errors:
                        result["issues"].append(dict(display_errors=errors))
                        result["ok"]=False
                finally:
                    request(info["app"],op="stop")
            return result
        if o.replay and o.scenario:
            raise ValueError("Choose scenarios or replay")
        from argparse import Namespace
        if o.output and o.output.exists():raise ValueError("Choose a new verification directory")
        reports=[]
        names=[s.strip() for group in o.scenario or [] for s in group.split(",") if s.strip()]
        for index,scenario in enumerate(names or [None]):
            job=Namespace(exercise=o.exercise,op="ui",action="review",target=str(o.entry),app=None,packaged=False,
                          changed=False,quick=False,full=o.full,responsive=o.responsive,matrix=None,all_pages=True,size=o.size,
                          output=o.output/str(index) if o.output else None,scenario=scenario,replay=o.replay)
            reports.append(dict(scenario=scenario or ("replay" if o.replay else "preview"),
                                **execute(job,exe,start,request)))
        if o.output:
            (o.output/"manifest.json").write_text(json.dumps(reports,ensure_ascii=False,indent=2),"utf8")
        return dict(ok=all(r["ok"] for r in reports),reports=reports)
    if o.op=="ui" and o.app:
        if o.action not in ("tree","click","set","select","check","explain","reveal"):
            raise ValueError("Review a project path instead of an active window")
        report=request(o.app,op="ui",action=o.action,target=o.target,value=o.value,size=o.size,include_hidden=o.include_hidden)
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
    # Reuse only successful, unchanged offline reviews. Dynamic scenarios always run.
    cache_key=None
    if o.op=="ui" and o.changed and not o.responsive and not o.scenario and not o.replay and not o.output:
        import storage,hashlib
        entry=catalog.project_entry(project)
        digest=hashlib.sha256(str((entry,o.size,o.action)).encode())
        for file in sorted({entry,*catalog.project_files(entry,entry.parent/"_review").values()}):
            digest.update(str(file).encode()+file.read_bytes())
        for base in (Path(__file__).resolve().parents[1],):
            for child in ("VERSION","web/controls.html","web/instruments.js","sdk/corig/ui.py",
                          "sdk/corig/signals.py","sdk/corig/monitoring.py","sdk/runtime.py"):
                digest.update((base/child).read_bytes())
        cache=storage.cache("reviews")
        cache.mkdir(parents=True,exist_ok=True)
        for folder in ("themes","locales","resources","sdk","web"):
            for f in sorted((base/folder).rglob("*")):
                if f.is_file() and "__pycache__" not in f.parts:
                    stat=f.stat()
                    digest.update(str((f,stat.st_mtime_ns,stat.st_size)).encode())
        from common import ROOT
        for config in (ROOT/"appearance.toml",ROOT/"language.toml"):
            if config.is_file(): digest.update(config.read_bytes())
        cache_key=cache/(digest.hexdigest()+".json")
        if cache_key.is_file():
            return dict(json.loads(cache_key.read_bytes()),reused=True)
    exercise=getattr(o,"exercise",None)
    if exercise:
        os.environ["CORIG_EXERCISE"]=exercise
    info=start(exe,project,o.op=="ui" or o.hidden,False)
    if o.op=="preview" and o.watch:
        import time
        if o.replay:
            request(info["app"],op="stop")
            raise ValueError("Watch requires an ordinary preview")
        def stamp():
            entry=catalog.project_entry(project)
            return {f:f.stat().st_mtime_ns for f in {entry,*catalog.project_files(entry,entry.parent/"_review").values()}
                    if f.suffix.lower() in (".py",".html",".js",".css",".toml",".svg")}
        try:
            last=stamp()
            print(json.dumps(info),flush=True)
            while True:
                time.sleep(.4)
                current=stamp()
                if current==last:continue
                last=current
                request(info["app"],op="preview_info")
                try:updated=start(exe,project,o.hidden,False)
                except Exception as error:
                    print(json.dumps(dict(error=str(error))),flush=True)
                    continue
                request(info["app"],op="stop")
                info=updated
                print(json.dumps(info),flush=True)
        except KeyboardInterrupt:
            return
        finally:
            request(info["app"],op="stop")
    if o.op=="preview":
        return info
    try:
        steps=[]
        if exercise:
            request(info["app"],op="ui",action="tree",size=o.size)
            while True:
                result=request(info["app"],op="exercise")
                if result.get("done"):
                    break
                steps.append(result)
        result=review(o,info["app"],request)
        if exercise:
            result["steps"]=steps
        if cache_key and result["ok"]:
            from lifecycle import atomic
            atomic(cache_key,result)
        return result
    finally:
        request(info["app"],op="stop")
