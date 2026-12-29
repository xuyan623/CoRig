"""Scaffolding, dependency checks and project inventory."""
import ast
import json
import os
from pathlib import Path
import shutil
import stat
import tempfile
import tomllib
from zipfile import ZipFile,BadZipFile

import catalog

REPARSE = getattr(stat,"FILE_ATTRIBUTE_REPARSE_POINT",0x400)

VIEWS = dict(workspace="ui.workspace(center=plot,toolbar=ui.toolbar(hold,resume),bottom=ui.statusbar(count))",
             tuning="ui.workspace(center=plot,right=ui.column(controls,count))",
             acquisition="ui.workspace(center=plot,toolbar=ui.toolbar(hold,resume,count))",
             calibration="ui.workspace(center=plot,left=ui.column(controls,count))",
             maintenance="ui.workspace(center=plot,left=controls,bottom=ui.statusbar(count))",
             instrument="ui.instrument(workspace=plot,status=[count])",
             workbench='ui.workbench(sidebar=[controls],workspace=plot,status=[count])',
             monitor="ui.monitor(workspace=plot,metrics=[count])",
             experiment='ui.experiment(steps=[controls],workspace=plot,status=[count])',
             analysis='ui.analysis(filters=[hold,resume],workspace=plot,status=[count])')
STARTER = '''"""CSV scope. Replace the stream producer with the application device when ready."""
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
MINIMAL = 'from corig import App, ui\n\napp = App(TITLE)\napp.show(ui.value("Status", value="Ready"))\napp.run()\n'


def _is_reparse_point(path):
    """Detect file, directory, symlink and junction reparse points on Python 3.11."""
    try:
        if os.path.islink(path):return True
        return bool(getattr(os.lstat(path),"st_file_attributes",0)&REPARSE)
    except OSError:
        return False


def _needs_manifest(spec):
    from profiles import BUILTINS
    return spec["profile"]!="quick" or any(spec[key]!=value for key,value in BUILTINS["quick"].items())


def _planned_outputs(folder,spec):
    """List every generated path before writing, including optional extras."""
    paths=[folder/"main.py"]
    if _needs_manifest(spec):paths.append(folder/"corig.toml")
    if spec["icon"]!="default":paths.append(folder/"icons"/Path(spec["icon"]).name)
    paths.extend(folder/"locales"/(name+".toml") for name in spec.get("locales",[]))
    if spec.get("readme"):paths.append(folder/"README.md")
    if spec.get("test_files"):paths.append(folder/"tests"/"test_entry.py")
    if spec.get("launcher"):paths.append(folder/(folder.name+".exe"))
    if spec.get("shortcut"):paths.append(folder/(folder.name+".lnk"))
    return paths


def _conflicting_paths(folder,paths):
    """Protect existing files, linked or non-directory parents and existing project markers."""
    conflicts=[path for path in paths if os.path.lexists(path)]
    for path in paths:
        for parent in path.parents:
            if parent==folder:break
            if os.path.lexists(parent) and (not parent.is_dir() or _is_reparse_point(parent)):
                conflicts.append(parent)
    for name in ("corig.toml","corig.lock","corig.source.lock"):
        path=folder/name
        if os.path.lexists(path):conflicts.append(path)
    return list(dict.fromkeys(conflicts))


def _write_new(path,text):
    with path.open("x",encoding="utf8") as stream:stream.write(text)


def _write_starter(folder,layout,spec,icon,minimal):
    title=json.dumps(folder.name,ensure_ascii=False)
    props=dict(language=spec["language"],theme=spec["theme"],theme_switch=spec["theme_switch"])
    # Keep default Quick file-light. Persist any override that changes later decisions.
    if _needs_manifest(spec):
        body="[app]\nname = "+title+"\n"
        if icon:
            (folder/"icons").mkdir(exist_ok=True)
            with icon.open("rb") as source,(folder/"icons"/icon.name).open("xb") as target:
                shutil.copyfileobj(source,target)
            body+="icon = "+json.dumps("icons/"+icon.name)+"\n"
        body+="\n[appearance]\n"+"".join(key+" = "+json.dumps(value)+"\n" for key,value in props.items())
        from versions import CURRENT
        body+="\n[corig]\nruntime = "+json.dumps(CURRENT)+"\n"
        body+="\n[creation]\n"+"".join(key+" = "+json.dumps(value)+"\n" for key,value in spec.items())
        _write_new(folder/"corig.toml",body)
    code=MINIMAL if minimal else STARTER
    view=VIEWS[layout][:-1]+",density="+repr(spec["density"])+")"
    code=code.replace("LAYOUT",view).replace("App(TITLE)","App("+title+", language="+repr(props["language"])+", theme="+repr(props["theme"])+", theme_switch="+repr(props["theme_switch"])+")")
    _write_new(folder/"main.py",code)


def scaffold(folder,layout,spec,exe,minimal=False,init_existing=False):
    """Create the selected starter. Optionally merge into an existing non-conflicting folder."""
    folder=Path(folder)
    existed=os.path.lexists(folder)
    if existed and not init_existing:
        raise ValueError(f"Project path exists: {folder.resolve()}. Choose a new subdirectory.")
    if existed and (_is_reparse_point(folder) or not folder.is_dir()):
        raise ValueError(f"Project path is not an ordinary directory: {folder.absolute()}")
    folder=folder.resolve()
    planned=_planned_outputs(folder,spec)
    if existed:
        conflicts=_conflicting_paths(folder,planned)
        if conflicts:
            names=", ".join(str(path.relative_to(folder)) for path in conflicts)
            raise ValueError(f"Existing files conflict with initialization: {names}. Choose a new directory.")
    icon=None
    if spec["icon"]!="default":
        icon=Path(spec["icon"])
        if not icon.is_file():raise FileNotFoundError(f"Icon not found: {icon}")
    if not existed:folder.mkdir(parents=True,exist_ok=False)
    _write_starter(folder,layout,spec,icon,minimal)
    from profiles import extras
    created=extras(folder,spec,exe)
    return dict(launcher=next((str(p) for p in created if str(p).endswith((".exe", ".lnk"))),None),
                entry=str((folder/"main.py").resolve()),layout=layout,profile=spec["profile"],
                language=spec["language"],theme=spec["theme"],density=spec["density"],
                capabilities=dict(ui=True,simulation=True,verification=True),
                created=created,verification=spec["verification"],
                delivery=dict(portable=spec["portable"],archive=spec["archive"]))


def doctor():
    """Check the trusted pin separately from the per-file troubleshooting inventory."""
    root = Path(__file__).resolve().parents[2]
    base = root if (root/"environment.toml").exists() else root/"build/runtime/portable"
    with tempfile.TemporaryDirectory() as tmp:
        dest = Path(tmp)/"runtime"
        shutil.copytree(base/"runtime",dest,ignore=lambda folder,names:
            [n for n in names if Path(folder).name=="__pycache__" and n.endswith(".pyc")])
        ok = catalog.fingerprint(dest)==tomllib.loads((base/"environment.toml").read_text("utf8"))["runtime_sha256"]
    return dict(ok=ok,version=(root/"VERSION").read_text().strip(),runtime=str(base/"runtime"),
                skill=(root/"skills/corig-app/SKILL.md").is_file(),themes=sorted(p.stem for p in (root/"themes").glob("*.toml")))


def check_calls(tree,p,bindings,keys,issues):
    """Validate statically bound calls without executing application code."""
    from inspect import signature
    from corig import ui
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
        if fn in {"ui.badge","ui.text_label","ui.heading","ui.caption","ui.icon","ui.image","ui.divider","ui.spacer"} and any(k.arg=="name" for k in node.keywords):
            issues.append(dict(file=p.name,line=node.lineno,
                problem=f"{fn}() returns a decorative Layout and does not accept name; use a named ui.value/ui.text control or a custom panel element with data-corig-id for addressable status. Wrap decorative nodes in a section/toolbar/row for layout."))
            continue
        if not fn.startswith("ui.") or any(k.arg is None for k in node.keywords) or any(isinstance(a,ast.Starred) for a in node.args):
            continue
        try:
            if fn.count(".")>1:continue
            call=getattr(ui,fn[3:])
            signature(call).bind(*node.args,**{k.arg:k.value for k in node.keywords})
        except (AttributeError,TypeError,ValueError) as exc:
            issues.append(dict(file=p.name,line=node.lineno,problem=str(exc)))


def check(path,portable):
    """Check direct constructor calls and translations without importing project code."""
    entry = catalog.project_entry(path)
    files = catalog.project_files(entry,Path(tempfile.gettempdir())/"corig-static-check")
    issues = []
    keys = set()
    try:
        resources=catalog.resource_graph(entry,files)
    except (ValueError,FileNotFoundError) as error:
        resources={}
        issues.append(dict(file=entry.name,problem=str(error)))
    for p in {entry,*files.values()}:
        if p.suffix!=".py":
            continue
        tree = ast.parse(p.read_text("utf-8-sig"),str(p))
        # Resolve only direct resource imports. Do not execute annotations or third-party code.
        constructors = {}
        bindings = {}
        for stmt in tree.body:
            if isinstance(stmt,ast.ImportFrom) and (stmt.module or "").startswith("corig.resources."):
                module = stmt.module.split(".")[2]
                try:
                    classes = catalog.describe(module,project=entry)["classes"]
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
                        methods=catalog.describe("waveform",project=entry)["classes"]["Waveform"]["methods"]
                    bindings[ast.unparse(stmt.targets[0])]=methods
                    if resource=="curves" and any(k.arg=="line_width" for k in stmt.value.keywords):
                        issues.append(dict(file=p.name,line=stmt.lineno,problem="Move line_width to .view()"))
        check_calls(tree,p,bindings,keys,issues)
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
    # A valid example is not evidence that the requested application is wired up.
    source=entry.read_text("utf-8-sig")
    starter=("csv" if source.startswith('"""CSV scope. Replace the stream producer') and
             "controls = ui.actions(hold,resume)" in source else
             "minimal" if 'app.show(ui.value("Status", value="Ready"))' in source else None)
    return dict(ok=not issues,issues=issues,resources=sorted(resources),starter=starter)


def inventory(path):
    """Report source evidence separately from suggestions requiring human review."""
    entry=catalog.project_entry(path)
    files=catalog.project_files(entry,entry.parent/"_review")
    calls=set()
    resources=catalog.resource_graph(entry,files)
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
    return dict(entry=str(entry),files=sorted({entry.name,*files}),resources=sorted(resources),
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
