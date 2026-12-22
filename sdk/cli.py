"""CLI client. Only the client writes user-selected image files."""
import argparse
import json
from pathlib import Path
import re
import subprocess
import sys

sys.path.insert(0, str(Path(__file__).parent))
from common import SESSIONS
import storage
import catalog
import themes
import languages


from commands.instance import request, start, capture_options, control, external_value, json_receipt


def validate_target(args):
    """Reject duplicate and malformed application selectors before any command runs."""
    targets=[i for i,a in enumerate(args) if a=="--app" or a.startswith("--app=")]
    if targets:
        i=targets[0]
        target=args[i][6:] if args[i]!="--app" else next(iter(args[i+1:i+2]),"")
        if len(targets)!=1 or not re.fullmatch("[0-9a-f]{16}",target):
            raise ValueError("Specify exactly one valid --app ID")


def main(exe: str, args: list[str]) -> object:
    validate_target(args)
    if args and args[0] in ("session","exec"):
        from wire import execute
        return execute(exe,args)
    app_dir = Path(__file__).resolve().parents[1] / "app"
    packaged = app_dir.is_dir() and Path(sys.executable).parent == app_dir.parent / "runtime"
    # Both discovery spellings use the same filters and multi-name contracts.
    if not packaged and args[:2]==["ui","describe"] and len(args)>3:
        args=["describe",*args[2:]]
    if not packaged and args==["ui","catalog","--brief"]:
        args=args[:2]
    parser=command_parser(app_dir,packaged,args)
    if parser is None:
        return None
    options=parser.parse_args(args)
    if options.op in ("profile","suggest","enhance","build"):
        import profiles
    if not packaged:
        import versions
    if options.op=="window":
        return request(options.app, op="window", operation=options.operation, name=options.name)
    if options.op=="python":
        raise ValueError("Use corig python script.py or corig python -m unittest")
    if not packaged:
        if options.op=="verify" and options.candidate:
            from functools import partial
            from authoring import verify_project
            SESSIONS.mkdir(parents=True,exist_ok=True)
            return verify_project(options,exe,partial(start,candidate=True),request)
        if options.op=="runtime": return versions.manage(options)
        if options.op=="migrate":
            from migration import migrate
            return migrate(options)
        if options.op in ("build","bundle","check","verify","preview","run"):
            if options.op=="preview" and options.app:
                from authoring import execute
                return execute(options,exe,start,request)
            try:
                entry=catalog.project_entry(options.script if options.op=="run" else options.entry)
            except (ValueError,OSError):
                if options.op!="verify":raise
                from authoring import verify_project
                return verify_project(options,exe,start,request)
            if not entry.is_relative_to(storage.KIT):
                target=versions.select(entry)
                if target:
                    result=subprocess.run([target,*args],capture_output=True)
                    if result.returncode and not result.stdout.strip():
                        raise ValueError(result.stderr.decode("utf8","replace"))
                    return json.loads(result.stdout)
    if options.op in ("capture","observe"):
        result=capture_options(options)
        if options.op=="observe":return result
    if options.op in ("new","doctor","check","ui","preview","verify","project","capabilities","find","diagnose","describe"):
        from authoring import execute
        SESSIONS.mkdir(parents=True,exist_ok=True)
        return execute(options,exe,start,request)
    if options.op in ("storage","install","update","uninstall","skill"):
        return maintenance(options,exe,args)
    if options.op in ("language","theme"):
        return preferences(options,parser)
    if options.op in ("categories","library","appearance","launcher","search","examples","bundle"):
        return discover(options,exe,parser)
    if options.op=="inspect" and not packaged and options.resource:
        if getattr(options,"fields",None):
            raise ValueError("--fields requires a running application")
        result = discover(options,exe,parser)
        if getattr(options,"output",None):
            return json_receipt(options, result)
        return result
    if options.op in ("profile","suggest","enhance"): return profiles.execute(options,exe)
    if packaged and options.op == "run":
        if options.script.resolve() != app_dir / "main.py" or not (app_dir / "corig.lock").is_file():
            raise ValueError("Expected packaged app/main.py and app/corig.lock")
    if options.op == "shortcut":
        from desktop import shortcut
        if getattr(options,"check",False):
            from desktop import check_shortcut
            return check_shortcut(exe, options.entry, options.output)
        return shortcut(exe, options.entry, options.output)
    if options.op == "build":
        from commands.delivery import build
        return build(options)
    return control(options,exe,packaged,parser)


def command_parser(app_dir,packaged,args):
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
    run.add_argument("--offline-key",help="Explicit shared demo storage namespace")
    run.add_argument("--receipt",type=Path,help="New file for the exact startup result")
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
    window = cmds.add_parser("window", help="Control a secondary application view")
    window.add_argument("operation", choices=("show","hide","close","status"))
    window.add_argument("name")
    window.add_argument("--app", required=True)
    if not packaged:
        cmds.add_parser("python", help="Run a trusted script or -m module with this SDK")
        if args[:1] == ["python"] and len(args) > 1 and args[1] not in ("--help", "-h"):
            from project_python import run
            run(args[1:])
            return None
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
        shortcut = cmds.add_parser("shortcut",help="Create or inspect a desktop shortcut to an editable project")
        shortcut.add_argument("entry",type=Path)
        shortcut.add_argument("--output",type=Path,help="Alternate .lnk destination")
        shortcut.add_argument("--check",action="store_true",help="Verify an existing .lnk without modifying it")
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
        examples_cmd = cmds.add_parser("examples", help="Read runnable resource examples")
        examples_cmd.add_argument("resource", nargs="?")
        examples_cmd.add_argument("--project", type=Path, help="Include local resource overrides")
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
        if op == "inspect":
            detail = cmd.add_mutually_exclusive_group()
            detail.add_argument("--full", action="store_true")
            detail.add_argument("--fields", help="Comma-separated state paths to return completely")
        elif op in ("status", "call", "capture"):
            cmd.add_argument("--full", action="store_true")
        if op in ("status", "inspect", "call", "batch"):
            cmd.add_argument("--output", type=Path, help="Write the complete JSON result to a new file")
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
            view = cmd.add_mutually_exclusive_group()
            view.add_argument("--api",action="store_true")
            view.add_argument("--views", action="store_true")
            view.add_argument("--view")
            cmd.add_argument("resource", nargs="?", help="Resource id, or omit to inspect a running app")
        if op == "call":
            cmd.add_argument("name")
            cmd.add_argument("arguments", nargs="*", metavar="key=value")
        if op == "capture":
            capture_options(cmd)
            cmd.add_argument("--size")
            cmd.add_argument("--output",type=Path)
    return parser


def maintenance(options,exe,args):
    import lifecycle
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
        if options.operation=="plugin":
            root=Path(__file__).resolve().parents[1]
            if not (root/".codex-plugin/plugin.json").is_file():
                raise ValueError("Use the packaged toolkit for plugin discovery")
            return dict(path=str(root))
        if options.profile:
            from app_skill import SOURCE,install_one
            if options.operation not in ("path","status"):raise ValueError("Profiles apply to skill path/status")
            name="corig-"+options.profile.removeprefix("corig-")
            if name=="corig-app":return install_one(options.operation,options.dest)
            branch=SOURCE.parent/name
            if branch.parent!=SOURCE.parent or not (branch/"SKILL.md").is_file():
                raise ValueError("Unknown skill: "+name)
            if options.operation=="path":return dict(name=name,path=str(branch))
            status=manage("status",options.dest)["branches"][name]
            return dict(name=name,status=status,path=str((options.dest or Path.home()/".agents/skills")/name))
        return manage(options.operation,options.dest)


def preferences(options,parser):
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


def discover(options,exe,parser):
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
            from commands.discovery import runtime_api,ui_api
            for key,fn in ui_api().items():
                if key.casefold()==options.query.casefold() and not any(row["id"]==key for row in rows):
                    rows.append(dict(id=key,categories=["ui"],description=fn.__doc__ or "",command="corig describe ui."+key))
            for key,(_,_,limit) in runtime_api().items():
                if key.casefold()==options.query.casefold() and not any(row["id"]==key for row in rows):
                    rows.insert(0,dict(id=key,categories=["runtime"],description=limit,command="corig describe "+key))
        if options.capability:
            rows=[row for row in rows if options.capability.casefold() in
                  json.dumps(catalog.describe(row["id"]),ensure_ascii=False).casefold()]
        return rows[:options.limit or None]
    if options.op == "examples":
        from commands.discovery import examples
        return examples(options)
    if options.op == "inspect" and options.resource:
        if options.app:
            parser.error("Choose either a resource id or --app")
        from commands.discovery import runtime_api,ui_api
        is_ui=options.resource.startswith(("ui.","runtime.","App.")) or options.resource in ui_api() and not catalog.search(options.resource)
        if (is_ui or options.resource in runtime_api()) and not (options.views or options.view):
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


if __name__ == "__main__":
    try:
        result = main(sys.argv[1], sys.argv[2:])
        if sys.stdout is not None and result is not None:
            print(json.dumps(result, ensure_ascii=True, default=external_value),flush=True)
            if sys.argv[2:3] in (["verify"],["check"]) and result.get("ok") is False:
                sys.exit(1)
    except Exception as error:
        from wire import failure,UsageError
        print(json.dumps(failure(sys.argv[2:3],error),ensure_ascii=False),file=sys.stderr)
        sys.exit(2 if isinstance(error,UsageError) else 1)
