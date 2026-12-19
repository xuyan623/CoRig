"""CLI client. Only the client writes user-selected image files."""
import argparse
import json
from hashlib import sha256
from multiprocessing.connection import Client
import os
from pathlib import Path
import re
import secrets
import struct
import shlex
import subprocess
import sys
import time

sys.path.insert(0, str(Path(__file__).parent))
import cbor2
from common import ROOT, SESSIONS, endpoint
import storage
import catalog
import themes
import languages


def request(app: str, **command) -> dict:
    if not re.fullmatch("[0-9a-f]{16}", app) or not (SESSIONS / app).is_file():
        raise ValueError("Unknown application: " + app)
    with Client(endpoint(app), family="AF_PIPE", authkey=(SESSIONS / app).read_bytes()) as client:
        client.send_bytes(cbor2.dumps(command))
        if not client.poll(25):
            raise TimeoutError("Application response timeout")
        result = cbor2.loads(client.recv_bytes(34 * 1024 * 1024))
        if "error" in result:
            raise ValueError(result["error"])
        return result


def start(exe: str, script: Path, hidden: bool, full: bool) -> dict:
    script = catalog.project_entry(script)
    if not script.is_file() or script.suffix.lower() != ".py":
        raise ValueError("Expected a Python entry file")
    from versions import select
    if not script.is_relative_to(storage.KIT):
        exe=str(select(script) or exe)
    app = secrets.token_hex(8)
    storage.DIR["logs"].mkdir(parents=True,exist_ok=True)
    log = storage.DIR["logs"] / (app + ".log")
    env = dict(os.environ, CORIG_HIDDEN=str(int(hidden)), CORIG_APP_ID=app, CORIG_SECRET=secrets.token_hex(32),
               CORIG_PROFILE=str(storage.cache("browser")))
    env.pop("CORIG_LAUNCHER",None)
    base = Path(__file__).resolve().parents[1]
    env.pop("CORIG_ICON",None)
    builtin = script.is_relative_to(base/"builtin")
    identity = str(base if builtin else script).casefold()
    env["CORIG_GROUP"] = "CoRig." + sha256(identity.encode()).hexdigest()[:24]
    if script == base/"builtin/launcher/main.py":
        env["CORIG_LAUNCHER"]="1"
    elif not builtin and script != base/"app/main.py":
        from desktop import project_icon
        env["CORIG_ICON"] = str(project_icon(script.parent, catalog.project_settings(script.parent).get("app", {})))
    flags = subprocess.CREATE_BREAKAWAY_FROM_JOB if os.environ.get("CORIG_LAUNCHER") else 0
    with log.open("wb") as errors:
        host = subprocess.Popen([exe, "--host", "hidden" if hidden else "desktop", script],
                                env=env, cwd=script.parent, stdin=subprocess.DEVNULL, creationflags=flags,
                                stdout=subprocess.DEVNULL, stderr=errors)
    try:
        deadline = time.monotonic() + 25
        while host.poll() is None and time.monotonic() < deadline:
            if (SESSIONS / app).exists():
                return request(app, op="status", full=full)
            time.sleep(0.01)
        reason = log.read_text(encoding="utf8", errors="replace")[-1500:]
        raise RuntimeError(f"Application did not start ({host.poll()}). {log}\n{reason}")
    except BaseException:
        if host.poll() is None:
            host.kill()
            host.wait()
        (SESSIONS / app).unlink(missing_ok=True)
        raise


def main(exe: str, args: list[str]) -> object:
    targets=[i for i,a in enumerate(args) if a=="--app" or a.startswith("--app=")]
    if targets:
        i=targets[0]
        target=args[i][6:] if args[i]!="--app" else next(iter(args[i+1:i+2]),"")
        if len(targets)!=1 or not re.fullmatch("[0-9a-f]{16}",target):
            raise ValueError("Specify exactly one valid --app ID")
    if args and args[0] in ("session","exec"):
        from wire import execute
        return execute(exe,args)
    app_dir = Path(__file__).resolve().parents[1] / "app"
    packaged = app_dir.is_dir() and Path(sys.executable).parent == app_dir.parent / "runtime"
    from wire import Parser
    parser = Parser(prog="corig", description=(
        "Launch with no arguments or --hidden. Use --app to control a running instance."
        if packaged else "Find resources, run Python applications and build Windows packages."))
    parser.add_argument("--version",action="version",version="CoRig "+(app_dir.parent/"VERSION").read_text("ascii").strip())
    cmds = parser.add_subparsers(required=True, dest="op")
    from wire import capture_options
    for name in ("session","exec","observe"):
        cmd=cmds.add_parser(name,help="Interact with a running app using --app ID")
        if name=="observe":
            cmd.add_argument("--app",required=True)
            cmd.add_argument("--size")
            cmd.add_argument("--output")
            capture_options(cmd)
    run = cmds.add_parser("run")
    run.add_argument("script", type=Path)
    run.add_argument("--hidden", action="store_true")
    run.add_argument("--demo",action="store_true")
    demo=cmds.add_parser("demo")
    demo.add_argument("operation",choices=["advance"])
    demo.add_argument("--app",required=True)
    demo.add_argument("--ms",type=int,required=True)
    run.add_argument("--full", action="store_true")
    from authoring import commands
    commands(cmds,packaged)
    cmds.add_parser("list", help="List running applications")
    language = cmds.add_parser("language", help="Select UI language without changing CLI identifiers")
    language.add_argument("operation", choices=("list","get","set"), default="get", nargs="?")
    language.add_argument("value", nargs="?")
    language.add_argument("--app")
    theme = cmds.add_parser("theme", help="Get, list, install or switch palettes")
    theme.add_argument("operation", choices=("list","get","set","install"), default="get", nargs="?")
    theme.add_argument("value", nargs="?")
    theme.add_argument("--app", help="Apply only to the running application")
    if not packaged:
        import lifecycle
        lifecycle.commands(cmds)
        import versions
        versions.commands(cmds)
        storage.commands(cmds)
        import profiles
        profiles.commands(cmds)
        skill = cmds.add_parser("skill",help="Locate or install the bundled app authoring skill")
        skill.add_argument("operation",choices=("path","status","install","update","expose","plugin"))
        skill.add_argument("profile",nargs="?")
        skill.add_argument("--dest",type=Path,help="Parent skills directory")
        launcher = cmds.add_parser("launcher",help="Open the application launcher")
        launcher.add_argument("--hidden",action="store_true")
        shortcut = cmds.add_parser("shortcut",help="Create a desktop shortcut to an editable project")
        shortcut.add_argument("entry",type=Path)
        shortcut.add_argument("--output",type=Path,help="Alternate .lnk destination")
        search = cmds.add_parser("search", help="Find resources by id, description or tag")
        search.add_argument("--capability")
        search.add_argument("query", nargs="?", default="")
        search.add_argument("--category", default="")
        cmds.add_parser("categories", help="Count installed resources by category")
        appearance = cmds.add_parser("appearance", help="Edit user appearance preferences")
        appearance.add_argument("--hidden", action="store_true")
        library = cmds.add_parser("library", help="Browse installed resources by category")
        library.add_argument("--hidden", action="store_true")
        search.add_argument("--limit", type=int, default=12, help="Use 0 for all matches")
        cmds.add_parser("examples", help="Read runnable resource examples").add_argument("resource")
        for name, help_text in (("bundle", "Stage source materials and lock resources"),
                                ("build", "Build a Windows x64 portable application directory")):
            output = cmds.add_parser(name, help=help_text)
            output.add_argument("entry", type=Path)
            output.add_argument("--output", required=name=="bundle", type=Path)
            if name=="bundle":
                output.add_argument("--editable", action="store_true", help="Save a working copy with a reference lock")
            if name=="build":
                output.add_argument("--profile")
                output.add_argument("--portable", action="store_true",help="Build a portable directory (default)")
                output.add_argument("--verify",action="store_true")
                output.add_argument("--zip",action="store_true",help="Also write a verified ZIP")
    for op in ("status", "capture", "stop", "call", "inspect", "batch", "read"):
        cmd = cmds.add_parser(op)
        cmd.add_argument("--app",required=op in ("stop","call","batch"))
        if op in ("status", "call", "capture", "inspect"):
            cmd.add_argument("--full", action="store_true")
        if op == "status":
            cmd.add_argument("target", nargs="?")
        if op == "read":
            cmd.add_argument("target")
            cmd.add_argument("--since", type=int, default=0)
            cmd.add_argument("--limit", type=int, default=50)
            cmd.add_argument("--output", type=Path)
        if op == "batch":
            cmd.add_argument("steps", nargs="+", help='Quoted "action key=value" commands, in order')
        if op == "inspect" and not packaged:
            select = cmd.add_mutually_exclusive_group()
            select.add_argument("--api",action="store_true")
            select.add_argument("--views", action="store_true")
            select.add_argument("--view")
            cmd.add_argument("resource", nargs="?", help="Resource id, or omit to inspect a running app")
        if op == "call":
            cmd.add_argument("name")
            cmd.add_argument("arguments", nargs="*", metavar="key=value")
        if op == "capture":
            capture_options(cmd)
            cmd.add_argument("--size")
            cmd.add_argument("--output",type=Path)
    options = parser.parse_args(args)
    if not packaged:
        if options.op=="runtime": return versions.manage(options)
        if options.op=="migrate":
            from migration import migrate
            return migrate(options)
        if options.op in ("build","bundle","check","verify","preview","run"):
            if options.op=="preview" and options.app:
                from authoring import execute
                return execute(options,exe,start,request)
            entry=catalog.project_entry(options.script if options.op=="run" else options.entry)
            if not entry.is_relative_to(storage.KIT):
                target=versions.select(entry)
                if target:
                    result=subprocess.run([target,*args],capture_output=True)
                    if result.returncode:
                        raise ValueError(result.stderr.decode("utf8","replace"))
                    return json.loads(result.stdout)
    if options.op in ("capture","observe"):
        from wire import write_image
        folder=options.output_dir
        if folder:
            if options.output or options.overwrite:raise ValueError("Choose --output-dir or --output")
            folder.mkdir(parents=True,exist_ok=True)
            suffix=".jpg" if options.format=="jpeg" else ".png"
            options.output=next(p for i in range(1,1000000) if not (p:=folder/f"capture-{i:04}{suffix}").exists())
        if options.op=="capture" and not options.output:raise ValueError("Supply --output or --output-dir")
    if options.op=="observe":
        data=request(options.app,output=bool(options.output),**{k:v for k,v in vars(options).items() if k not in ("app","output_dir","overwrite","output")})
        if "png" in data:
            write_image(Path(options.output),data.pop("png"),options.overwrite)
            data["path"]=str(Path(options.output).resolve())
        return data
    if options.op in ("new","doctor","check","ui","preview","verify","project","capabilities","diagnose","describe"):
        from authoring import execute
        SESSIONS.mkdir(parents=True,exist_ok=True)
        return execute(options,exe,start,request)
    if options.op in ("profile","suggest","enhance"): return profiles.execute(options,exe)
    if options.op=="storage": return storage.execute(options)
    if options.op=="install" and options.source:
        if len(args)!=2: raise ValueError("Do not combine a resource and toolkit install")
        return catalog.install(options.source)
    if options.op=="uninstall" and options.resource:
        return catalog.uninstall(options.resource)
    if options.op in ("install","update","uninstall"):
        return lifecycle.execute(options,Path(exe).parent)
    if options.op=="skill":
        from app_skill import manage,expose
        if options.operation=="expose": return expose(options.profile,options.dest)
        if options.operation=="plugin": return dict(path=str(Path(__file__).resolve().parents[1]/"skills/corig"))
        if options.profile:
            from app_skill import SOURCE,install_one
            if options.operation not in ("path","status"):raise ValueError("Profiles apply to skill path/status")
            name="corig-"+options.profile.removeprefix("corig-")
            if name=="corig-app":return install_one(options.operation,options.dest)
            branch=SOURCE.parent/"corig/skills"/name[6:]
            if branch.parent!=SOURCE.parent/"corig/skills" or not (branch/"SKILL.md").is_file():
                raise ValueError("Unknown skill: "+name)
            if options.operation=="path":return dict(name=name,path=str(branch))
            status=manage("status",options.dest)["branches"][name]
            return dict(name=name,status=status,path=str((options.dest or Path.home()/".agents/skills")/name))
        return manage(options.operation,options.dest)
    if packaged and options.op == "run":
        if options.script.resolve() != app_dir / "main.py" or not (app_dir / "corig.lock").is_file():
            raise ValueError("Expected packaged app/main.py and app/corig.lock")
    if options.op == "language":
        if options.operation == "list":
            return languages.available()
        if options.operation == "set" and not options.value:
            parser.error("Supply a language id")
        value = options.value if options.operation == "set" else ""
        if options.app:
            return request(options.app, op="language", language=value)
        if value:
            return languages.save(value)
        choice = languages.selected()
        return dict(language=choice, resolved=languages.resolve(choice))
    if options.op == "theme":
        op, value = options.operation, options.value
        if op in ("install","set") and not value:
            parser.error("Supply a theme id or path")
        if op == "list":
            return themes.available()
        if op == "install":
            return themes.install(Path(value))
        if options.app:
            return request(options.app, op="theme", theme=value if op == "set" else "")
        if op == "set":
            return themes.save(value)
        current = themes.selected()
        return {"theme": current, "mode": themes.palette(current)["mode"]}
    if options.op == "shortcut":
        from desktop import shortcut
        return shortcut(exe, options.entry, options.output)
    if options.op == "build":
        from release import publish
        entry = catalog.project_entry(options.entry)
        config = catalog.project_settings(entry.parent)
        name = config.get("app",{}).get("name",entry.parent.name)
        # Use the saved resolved creation settings, not today's personal defaults.
        saved=config.get("creation",{})
        spec=profiles.resolve(options.profile) if options.profile else {
            "archive":saved.get("archive") is True, "verification":saved.get("verification")}
        if not options.output and spec.get("output"): options.output=Path(spec["output"])/name
        options.zip=options.zip or spec.get("archive",False)
        options.verify=options.verify or spec.get("verification") in ("delivery","full")
        result = publish(options.output or Path("dist")/name, entry, options.zip)
        if options.verify:
            from authoring import verify_product
            result["verified"] = verify_product(result)
        return result
    if options.op == "categories":
        from collections import Counter
        return dict(Counter(c for r in catalog.search("") for c in r["categories"]))
    if options.op in ("library","appearance","launcher"):
        SESSIONS.mkdir(parents=True, exist_ok=True)
        return start(exe, Path(__file__).resolve().parents[1]/"builtin"/options.op/"main.py", options.hidden, False)
    if options.op == "search":
        if options.limit < 0:
            parser.error("Expected a nonnegative limit")
        rows=catalog.search(options.query, options.category)
        if options.query and not options.category and not options.capability:
            from authoring import runtime_api
            for key,(_,_,limit) in runtime_api().items():
                if key.casefold()==options.query.casefold() and not any(row["id"]==key for row in rows):
                    rows.insert(0,dict(id=key,categories=["runtime"],description=limit,command="corig describe "+key))
        if options.capability:
            rows=[row for row in rows if options.capability.casefold() in
                  json.dumps(catalog.describe(row["id"]),ensure_ascii=False).casefold()]
        return rows[:options.limit or None]
    if options.op == "examples":
        return catalog.examples(options.resource)
    if options.op == "inspect" and not packaged and options.resource:
        if options.app:
            parser.error("Choose either a resource id or --app")
        from authoring import runtime_api
        if options.resource in runtime_api() and not (options.views or options.view):
            from authoring import execute
            return execute(argparse.Namespace(op="describe",names=[options.resource],brief=False,
                           events=False,examples=False,limitations=False),exe,start,request)[0]
        info = catalog.describe(options.resource)
        if options.api:
            if options.resource=="curves":
                info["stream_api"] = catalog.describe("waveform")["classes"]
            from corig.ui import STYLE
            info["placement_options"]=sorted(STYLE)
            info["examples_command"] = "corig examples "+options.resource
            return info
        if options.views:
            return info["views"]
        if options.view:
            if options.view not in info["views"]:
                raise ValueError("Unknown view: " + options.view)
            return info["views"][options.view]
        return info
    if options.op == "bundle":
        return catalog.bundle(options.entry, options.output, editable=options.editable)
    SESSIONS.mkdir(parents=True, exist_ok=True)
    if options.op == "run":
        if options.demo:os.environ["CORIG_DEMO"]="1"
        result = start(exe, options.script, options.hidden, options.full)
        if not packaged and not options.hidden:
            from desktop import remember
            remember(options.script)
        return result
    if options.op=="demo":
        return request(options.app,op="advance",ms=options.ms)
    if options.op == "list" or not options.app:
        active = []
        for path in SESSIONS.iterdir():
            if not re.fullmatch("[0-9a-f]{16}", path.name):
                continue
            try:
                state = request(path.name, op="status")
                active.append({key: state[key] for key in ("app", "title", "pid", "view", "visible")})
            except (FileNotFoundError, EOFError, BrokenPipeError):
                path.unlink(missing_ok=True)
        if options.op == "list":
            return active
        if len(active) != 1:
            raise ValueError("Specify --app. Run corig list to locate a running application.")
        options.app = active[0]["app"]
    def arguments(fields):
        params = {}
        for field in fields:
            key, sep, value = field.partition("=")
            if not sep or not key.isidentifier() or key in params:
                raise ValueError("Expected unique key=value arguments")
            params[key] = value
        return params

    steps = []
    for step in getattr(options, "steps", []):
        parts = shlex.split(step)
        if not parts:
            parser.error("Empty batch step")
        steps.append((parts[0], arguments(parts[1:])))
    result = request(options.app, op=options.op, name=getattr(options, "name", None),
                     params=arguments(getattr(options, "arguments", [])), steps=steps,
                     full=getattr(options,"full",False), target=getattr(options,"target",None),
                     since=getattr(options,"since",0), limit=getattr(options,"limit",50),
                     view=getattr(options,"view",None),**{k:vars(options)[k] for k in ("mode","region","width","digest","after","format","timing","size") if k in vars(options)})
    if options.op == "read" and options.output:
        data = result.get("data")
        with options.output.open("xb") as file:
            file.write(data if isinstance(data, bytes) else cbor2.dumps(result))
        return {"path": str(options.output.resolve()), "next": result.get("next")}
    if options.op == "stop":
        deadline = time.monotonic() + 4
        while (SESSIONS / options.app).exists():
            if time.monotonic() > deadline:
                raise TimeoutError("Application did not unregister")
            time.sleep(0.02)
    if options.op == "capture" and "png" in result:
        png = result.pop("png")
        if png.startswith(b"\x89PNG"):
            result["width"], result["height"] = struct.unpack(">II", png[16:24])
        elif not png.startswith(b"\xff\xd8"):raise ValueError("Invalid capture")
        write_image(options.output,png,options.overwrite)
        result["path"] = str(options.output.resolve())
    return result


def external_value(value):
    """Represent CBOR byte strings and absent optional values in CLI JSON."""
    if value is cbor2.undefined:
        return None
    if isinstance(value, bytes):
        return {"hex": value.hex()}
    raise TypeError("Unsupported result type: " + type(value).__name__)


if __name__ == "__main__":
    try:
        result = main(sys.argv[1], sys.argv[2:])
        if sys.stdout is not None and result is not None:
            print(json.dumps(result, ensure_ascii=True, default=external_value))
    except Exception as error:
        from wire import failure,UsageError
        print(json.dumps(failure(sys.argv[2:3],error),ensure_ascii=False),file=sys.stderr)
        sys.exit(2 if isinstance(error,UsageError) else 1)
