"""Explicit creation specifications. No business text participates in profile selection."""
from pathlib import Path
import json
import os
import re
import tomllib

from common import ROOT
from lifecycle import atomic

BASE=ROOT/"profiles"
BUILTINS={
    "quick":dict(language="zh-CN",theme="dark",density="compact",layout="workbench",icon="default",
                 launcher=True,shortcut=False,readme=False,test_files=False,theme_switch=False,locales=[],portable=False,
                 archive=False,verification="essential",output="",git=False),
    "tool":dict(extends="quick",readme=True,verification="standard"),
    "portable":dict(extends="tool",portable=True,archive=True,verification="delivery"),
    "product":dict(extends="portable",theme_switch=True,test_files=True,verification="full")
}
CHOICES=dict(language=["zh-CN","en-US","system"],theme=["dark","graphite","light","system"],
             density=["compact","standard","comfortable","touch"],layout=["instrument","workbench","monitor","experiment","analysis","workspace","tuning","acquisition","calibration","maintenance"],
             verification=["essential","standard","delivery","full"])


def valid(name):
    if not re.fullmatch("[a-z][a-z0-9-]{0,39}",name) or os.path.isreserved(name):
        raise ValueError("Use a short lowercase profile id")
    return name


def names():
    return [*BUILTINS,*sorted(f.stem for f in BASE.glob("*.json") if f.stem not in BUILTINS)]


def default():
    path=BASE/"default"
    return json.loads(path.read_bytes()) if path.exists() else "quick"


def resolve(name=None,changes=None):
    """Collect inherited values first. User overrides never mutate the official baseline."""
    name=valid(name or default())
    path=BASE/(name+".json")
    base=BUILTINS.get(name,{})
    saved=json.loads(path.read_bytes()) if path.exists() or name not in BUILTINS else {}
    parent=saved.pop("extends",base.get("extends"))
    if parent and (parent not in BUILTINS or parent==name or (name in BUILTINS and parent!=BUILTINS[name].get("extends"))): raise ValueError("Invalid profile base")
    values=resolve(parent) if parent else {}
    values.update({k:v for k,v in base.items() if k!="extends"})
    for patch in (saved, changes or {}):
        # Legacy shortcut-only profiles must not silently gain a new executable.
        if "shortcut" in patch and "launcher" not in patch: values["launcher"]=False
        values.update(patch)
    values.pop("profile",None)
    for key,value in values.items():
        if key not in BUILTINS["quick"] or type(value)!=type(BUILTINS["quick"][key]):
            raise ValueError("Invalid profile option "+key)
        if key in CHOICES and value not in CHOICES[key]: raise ValueError("Invalid "+key)
    if any(s not in ("zh-CN","en-US") for s in values["locales"]): raise ValueError("Unsupported locale")
    if values["git"]: raise ValueError("Git requires a separate explicit action")
    return dict(profile=name,**values)


def overrides(items):
    result={}
    for arg in items:
        key,sep,value=arg.partition("=")
        if not sep: raise ValueError("Expected key=value")
        if value in ("true","false") or value.startswith("["): value=json.loads(value)
        if key=="runtime":raise ValueError("Use [corig].runtime or corig runtime pin ENTRY --version VERSION")
        result[key]=value
    return result


def save(name,changes,parent=None):
    """Persist only overrides and keep built-in inheritance immutable."""
    name=valid(name)
    path=BASE/(name+".json")
    if parent:
        if name in names(): raise ValueError("Profile already exists")
        if parent not in BUILTINS: raise ValueError("Choose a built-in base")
        content=dict(extends=parent)
        resolve(parent,changes)
    else:
        resolve(name,changes)
        content=json.loads(path.read_bytes()) if path.exists() else {}
    BASE.mkdir(parents=True,exist_ok=True)
    atomic(path,{**content,**changes})
    return resolve(name)


def set_default(name):
    resolve(name)
    BASE.mkdir(parents=True,exist_ok=True)
    atomic(BASE/"default",name)
    return dict(default=name)


def commands(cmds):
    profile=cmds.add_parser("profile",help="Explicit creation profiles and personal defaults")
    profile.add_argument("operation",choices=("list","show","resolve","create","set","default"))
    profile.add_argument("name",nargs="?")
    profile.add_argument("--from",dest="base",choices=BUILTINS)
    profile.add_argument("--set",action="append",default=[])
    suggest=cmds.add_parser("suggest",help="Rank catalog resources without changing creation options")
    suggest.add_argument("query")
    enhance=cmds.add_parser("enhance",help="Add selected files to an existing project without overwriting")
    enhance.add_argument("folder",type=Path)
    enhance.add_argument("--locale",action="append",choices=("zh-CN","en-US"),default=[])
    enhance.add_argument("--launcher",action="store_true",help="Add a local project EXE without replacing files")
    enhance.add_argument("--shortcut",action="store_true")
    enhance.add_argument("--readme",action="store_true")
    enhance.add_argument("--test-files",action="store_true")
    enhance.add_argument("--theme-switch",action="store_true")
    enhance.add_argument("--icon",type=Path)


def extras(folder,options,exe):
    """Create only selected outputs. No automatic build of unfinished business logic."""
    import desktop
    import catalog
    result=[]
    entry=catalog.project_entry(folder)
    if options.get("launcher"):
        result.append(desktop.project_launcher(exe,folder))
    if options.get("shortcut"):
        link=folder/(folder.name+".lnk")
        if not link.exists(): result.append(desktop.shortcut(exe,entry,link)["shortcut"])
    for locale in options.get("locales",[]):
        file=folder/"locales"/(locale+".toml")
        if not file.exists():
            file.parent.mkdir(exist_ok=True)
            file.write_text("project_title = "+json.dumps(folder.name,ensure_ascii=False)+"\n","utf8")
            result.append(str(file))
    for flag,name,body in [
        ("readme","README.md","# "+folder.name+"\n\n"+('Run' if options.get('language')=="en-US" else '启动')+" \x60corig run .\x60\n"),
        ("test_files","tests/test_entry.py",'"""Check project syntax without opening hardware."""\nfrom pathlib import Path\nimport ast\n\ndef test_entry():\n    p=Path(__file__).parents[1]/"main.py"\n    ast.parse(p.read_text("utf8"))\n')]:
        file=folder/name
        if options.get(flag) and not file.exists():
            file.parent.mkdir(exist_ok=True)
            file.write_text(body,"utf8")
            result.append(str(file))
    return result


def execute(o,exe):
    if o.op=="suggest":
        import catalog
        matches={}
        for term in o.query.split():
            for item in catalog.search(term):
                matches[item["id"]]=matches.get(item["id"],0)+1
        result=[]
        for key in sorted(matches,key=matches.get,reverse=True)[:5]:
            info=catalog.describe(key)
            classes=info["classes"]
            examples=catalog.examples(key)
            result.append(dict(id=key,description=info["description"],ui=info.get("ui_signature"),
                imports=[f"from {info['module']} import {c}" for c in classes][:3],
                constructors={c:v["methods"].get("__init__",{}).get("signature") for c,v in classes.items()},
                example=examples[0]["entry"] if examples else None,
                code=examples[0]["code"] if examples and len(examples[0]["code"])<1400 else None,
                examples="corig examples "+key))
        return result
    if o.op=="enhance":
        import catalog
        folder=o.folder.resolve(strict=True)
        catalog.project_entry(folder)
        props={}
        if o.icon:
            if not o.icon.is_file() or o.icon.suffix.lower() not in (".svg",".ico",".png"):
                raise ValueError("Choose an icon file")
            props["app"]=dict(icon="icons/"+o.icon.name)
        if o.theme_switch: props["appearance"]=dict(theme_switch=True)
        path=folder/"corig.toml"
        body=path.read_text("utf8") if path.exists() else ""
        if o.locale:
            current=tomllib.loads(body).get("creation",{}).get("locales",[])
            props["creation"]=dict(locales=list(dict.fromkeys([*current,*o.locale])))
        for group,changes in props.items():
            existing=tomllib.loads(body)
            if group not in existing: body+="\n["+group+"]\n"
            for key,value in changes.items():
                if existing.get(group,{}).get(key)==value: continue
                if key in existing.get(group,{}):
                    if key=="locales":
                        body,n=re.subn(r"(?m)(^\[creation\][^\n]*\n(?:[^\[\n][^\n]*\n|\n)*?^locales\s*=\s*)\[[^\]]*\]",
                                      lambda m:m[1]+json.dumps(value),body)
                        if n==1:continue
                    if key=="theme_switch":
                        body,n=re.subn(r"(?m)^theme_switch\s*=\s*false\s*$","theme_switch = true",body)
                        if n==1: continue
                    raise ValueError("Preserving existing "+key)
                body,n=re.subn(r"(?m)^\["+group+r"\][ \t]*$",lambda m:m[0]+"\n"+key+" = "+json.dumps(value),body)
                if n!=1: raise ValueError("Preserving nonstandard TOML")
        tomllib.loads(body)
        if o.icon:
            dest=folder/props["app"]["icon"]
            dest.parent.mkdir(exist_ok=True)
            if dest.resolve()!=dest: raise ValueError("Linked icon path")
            with dest.open("xb") as f: f.write(o.icon.read_bytes())
        if props: path.write_text(body,"utf8")
        return dict(created=extras(folder,dict(launcher=o.launcher,shortcut=o.shortcut,readme=o.readme,test_files=o.test_files,locales=o.locale),exe))
    if o.base and (o.operation not in ("create","resolve") or (o.operation=="resolve" and o.name)):
        raise ValueError("Use --from for create or resolve without a second profile")
    if o.operation=="list": return dict(default=default(),profiles=names())
    changes=overrides(o.set)
    if o.operation in ("resolve","show"): return resolve(o.name or o.base,changes)
    if o.operation=="default": return set_default(o.name) if o.name else dict(default=default())
    if not o.name: raise ValueError("Missing profile name")
    return save(o.name,changes,(o.base or "quick") if o.operation=="create" else None)
