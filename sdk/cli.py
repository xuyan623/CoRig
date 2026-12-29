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
            from wire import CliError
            code="duplicate_instance_selector" if len(targets)!=1 else "invalid_instance_id"
            message="Specify exactly one valid --app ID"
            raise CliError(code,message+" (16 lowercase hexadecimal characters)" if len(targets)==1 else message+" (received "+str(len(targets))+" --app options)",
                           target=target,allowed=["corig list","corig run ENTRY --hidden"],missing=["exactly one valid --app ID"],correction="corig list",option="--app")


def _page(rows,start,count,project=None):
    """Return one explicit page; never hide how many rows were not returned."""
    values=list(rows)
    page=values[start:start+count]
    if project is not None:page=[project(row) for row in page]
    return {"total":len(values),"start":start,"returned":len(page),
            "remaining":max(0,len(values)-start-len(page)),"items":page}


def _preview_text(value,limit=180):
    """A short text fact names its source length instead of truncating silently."""
    if not isinstance(value,str) or len(value)<=limit:return value
    return value[:limit-1]+"… ["+str(len(value))+" chars; omit --summary-only for full]"


def _contract_summary(row):
    """Keep contract identity/call facts and nested maps; omit long explanatory prose."""
    if not isinstance(row,dict):return row
    if "error" in row:return dict(row)
    result={};omitted=[]
    for key,value in row.items():
        if key in ("help","behavior","description","limitations"):
            omitted.append(key);continue
        if key=="targets" and isinstance(value,dict):
            result[key]={label:_preview_text(text) for label,text in value.items()}
            if any(isinstance(text,str) and len(text)>180 for text in value.values()):
                result["targets_truncated"]=True
            continue
        result[key]=value
    if omitted:result["omitted_fields"]=omitted
    return result


def _list_fields_project(value,start,count):
    """Paginate each real top-level collection and preserve every nested mapping/value."""
    if not isinstance(value,dict):return _page(value,start,count) if isinstance(value,list) else value
    return {key:(_page(field,start,count) if isinstance(field,list) else field)
            for key,field in value.items()}


_CONTROL_SUMMARY_FIELDS=("id","kind","label","visible","mounted","offscreen","rect","locked","covered",
                         "reason","value","clipping","visibility","expected_visible","lock_kind","lock_reason",
                         "coverage","business_state","operable","operability")


def _control_summary(row):
    """UI identity, visibility/geometry/state and error locators without style measurements."""
    if not isinstance(row,dict):return row
    result={key:row[key] for key in _CONTROL_SUMMARY_FIELDS if key in row}
    omitted=[key for key in row if key not in result]
    if omitted:result["omitted_fields"]=omitted
    return result


def _measurements_summary(value):
    """Compact objective measurements: identity/code fields only."""
    if not isinstance(value,dict):return value
    result=dict(value);items=value.get("items")
    if isinstance(items,list):
        fields=("id","component","region","code","reason_code","recoverable")
        compact=[]
        for item_row in items:
            if not isinstance(item_row,dict):compact.append(item_row);continue
            item={key:item_row[key] for key in fields if key in item_row}
            omitted=[key for key in item_row if key not in item]
            if omitted:item["omitted_fields"]=omitted
            compact.append(item)
        result["items"]=compact
        result["items_detail"]="Summary fields only; omit --summary-only for measured geometry"
    return result


_UI_LIST_FIELDS=("warnings","unverified","unverified_reasons","not_active","inactive_tabs","active_tabs",
                 "controls","tabs","issues","composites")


def _project_ui_result(value,start,count,summary):
    if not isinstance(value,dict):return value
    result={}
    for key,field in value.items():
        if key in ("advice","usability"):continue
        if key in _UI_LIST_FIELDS and isinstance(field,list):
            mapper=_control_summary if summary and key=="controls" else None
            result[key]=_page(field,start,count,mapper)
        elif key=="measurements" and summary:
            result[key]=_measurements_summary(field)
        else:result[key]=field
    return result


def _project_inspect(value,options,start,count,summary):
    """Live inspect keeps id/state/error mappings; static resource inspect is a contract."""
    if not getattr(options,"app",None):
        return _contract_summary(value) if summary else value
    if not isinstance(value,dict):return value
    result={}
    for key,field in value.items():
        if key in ("notifications","actions","windows") and isinstance(field,list):
            result[key]=_page(field,start,count)
        elif key=="interfaces" and summary and isinstance(field,dict):
            interfaces={}
            for name,item in field.items():
                if not isinstance(item,dict):interfaces[name]=item;continue
                record=dict(item)
                if "description" in record:record["description_chars"]=len(record.pop("description"))
                interfaces[name]=record
            result[key]=interfaces
        else:result[key]=field
    return result


def project_response(value,options):
    """Project only explicitly requested query ranges/summaries with each result's own shape."""
    span=getattr(options,"slice",None);summary=getattr(options,"summary_only",False)
    if options.op=="verify" or not span and not summary:return value
    start,count=span or (0,20)
    op=options.op
    if op=="describe" or op=="ui" and getattr(options,"action",None)=="describe":
        return _page(value,start,count,_contract_summary if summary else None) if isinstance(value,list) else value
    if op=="ui" and getattr(options,"action",None)=="catalog":
        return _page(value,start,count) if isinstance(value,list) else value
    if op=="ui" and getattr(options,"action",None) in ("tree","check"):
        return _project_ui_result(value,start,count,summary)
    if op=="inspect":return _project_inspect(value,options,start,count,summary)
    if op=="profile":return _list_fields_project(value,start,count) if getattr(options,"operation",None)=="list" and isinstance(value,dict) else value
    if op in ("capabilities","find","examples","check","diagnose"):
        return _list_fields_project(value,start,count)
    return value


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
    span=getattr(options,"slice",None)
    if span and (span[0]<0 or span[1]<1):
        from wire import CliError
        raise CliError("invalid_slice","--slice requires START >= 0 and COUNT > 0",target=span,
                       allowed=["START >= 0","COUNT > 0"],missing=[],option="--slice",
                       correction="corig "+options.op+" --slice 0 20")
    if span or getattr(options,"summary_only",False):
        if options.op=="ui" and options.action not in ("tree","describe","catalog","check"):
            from wire import CliError
            raise CliError("projection_unavailable","Use result projections only for UI queries",target=options.action,
                           allowed=["corig ui tree","corig ui describe","corig ui catalog","corig ui check"],
                           missing=[],option="--summary-only" if getattr(options,"summary_only",False) else "--slice",
                           correction="corig ui tree --app INSTANCE_ID")
        if options.op=="profile" and options.operation not in ("show","list","resolve"):
            from wire import CliError
            raise CliError("projection_unavailable","Use result projections only for profile queries",target=options.operation,
                           allowed=["corig profile show","corig profile list","corig profile resolve"],missing=[],
                           option="--summary-only" if getattr(options,"summary_only",False) else "--slice",
                           correction="corig profile list")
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
        if options.op=="identity":
            from desktop import project_identity, identity_icons
            return identity_icons(options.icons) if options.icons else project_identity(options.entry)
        if options.op=="project-menu":
            from desktop import project_menu
            return project_menu(options.entry, options.action)
        if options.op=="migrate":
            from migration import migrate
            return migrate(options)
        if options.op in ("build","bundle","share","export","check","verify","preview","run"):
            if options.op=="preview" and options.app:
                from authoring import execute
                return execute(options,exe,start,request)
            try:
                entry=catalog.project_entry(options.script if options.op=="run" else options.entry)
            except (ValueError,OSError):
                if options.op!="verify":raise
                from authoring import verify_project
                return verify_project(options,exe,start,request)
            if not entry.is_relative_to(storage.KIT) and not (options.op=="run" and options.managed):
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
        return project_response(execute(options,exe,start,request),options)
    if options.op in ("storage","install","update","uninstall","skill"):
        return maintenance(options,exe,args)
    if options.op in ("language","theme"):
        return preferences(options,parser)
    if options.op in ("categories","library","appearance","launcher","search","examples","bundle"):
        return project_response(discover(options,exe,parser),options)
    if options.op=="inspect" and not packaged and options.resource:
        if getattr(options,"fields",None):
            raise ValueError("--fields requires a running application; pass --app ID instead of a static resource")
        result = discover(options,exe,parser)
        if getattr(options,"output",None):
            return json_receipt(options, result)
        return project_response(result,options)
    if options.op in ("profile","suggest","enhance"): return project_response(profiles.execute(options,exe),options)
    if packaged and options.op == "run":
        if options.script.resolve() != app_dir / "main.py" or not (app_dir / "corig.lock").is_file():
            raise ValueError("Expected packaged app/main.py and app/corig.lock")
    if options.op == "shortcut":
        from desktop import shortcut
        if getattr(options,"check",False):
            from desktop import check_shortcut
            return check_shortcut(exe, options.entry, options.output)
        return shortcut(exe, options.entry, options.output)
    if options.op in ("share", "export"):
        from commands.delivery import deliver
        return deliver(options)
    if options.op == "build":
        from commands.delivery import build
        return build(options)
    return project_response(control(options,exe,packaged,parser),options)


def _migrate_help(cmds):
    """Clarify that migrate apply requires --output (parser is registered by versions.py)."""
    migrate = getattr(cmds, "_name_parser_map", {}).get("migrate")
    if migrate is None:
        return
    migrate.description = ("Inspect a project's runtime pin and advice, preview the source/config diff, or create an "
                           "independent migrated copy. inspect/preview never write project files; apply requires "
                           "--output pointing to a new directory outside the source project and never modifies the source.")
    migrate.epilog = "Examples: corig migrate inspect ENTRY | corig migrate preview ENTRY | corig migrate apply ENTRY --output NEW_DIR"
    for action in migrate._actions:
        if "--output" in action.option_strings:
            action.help = "Required for apply: a new output directory outside the source project (must not exist); not used by inspect or preview."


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
    run.add_argument("--managed",action="store_true",help="Run an independent worker with a replaceable view")
    run.add_argument("--reuse", action="store_true", help="Return a running project instance instead of starting another")
    run.add_argument("--sidebar", action="store_true", help="Defer showing the desktop while a managed sidebar connects")
    desktop = cmds.add_parser("desktop", help="Attach a new desktop view to a managed instance")
    desktop.add_argument("--app", required=True)
    desktop.add_argument("--focus", action="store_true", help="Locate the desktop without taking over a browser view")
    grant = cmds.add_parser("view-grant", help="Issue one private view credential for a trusted local host")
    grant.add_argument("--app", required=True)
    grant.add_argument("--origin", required=True)
    grant.add_argument("--view", required=True)
    grant.add_argument("--hz", type=int, default=60)
    grant.add_argument("--generation", type=int, help="Require this current view generation")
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
    listing = cmds.add_parser("list", help="List running applications")
    listing.add_argument("--entries", action="store_true", help="Include resolved project paths for host discovery")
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
        _migrate_help(cmds)
        storage.commands(cmds)
        import profiles
        profiles.commands(cmds)
        skill = cmds.add_parser("skill",help="Locate or install the bundled app authoring skill")
        skill.add_argument("operation",choices=("path","status","install","update","expose","plugin"))
        skill.add_argument("profile",nargs="?")
        skill.add_argument("--dest",type=Path,help="Parent skills directory")
        launcher = cmds.add_parser("launcher",help="Open the application launcher")
        launcher.add_argument("--hidden",action="store_true")
        launcher.add_argument("--web",action="store_true",help="Wait for a local web host without opening a desktop launcher")
        identity = cmds.add_parser("identity", help="Read project name, entry and icon without starting a worker")
        choice = identity.add_mutually_exclusive_group(required=True)
        choice.add_argument("entry", nargs="?", type=Path)
        choice.add_argument("--icons", nargs="+", help="Read only CoRig persistent icon references")
        menu = cmds.add_parser("project-menu", help="Inspect favorites or act on one launcher entry")
        menu.add_argument("action", choices=("status", "favorite", "unfavorite", "folder", "forget"))
        menu.add_argument("entry", type=Path)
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
        for name, help_text in (("share", "Share a self-contained Windows ZIP"),
                                ("export", "Export an editable project without the runtime")):
            transfer = cmds.add_parser(name, help=help_text)
            transfer.add_argument("entry", type=Path)
            destination = "New .zip file" if name == "share" else "New editable project directory"
            transfer.add_argument("--output", type=Path, help=destination + " under a writable parent")
            if name == "share":
                transfer.add_argument("--verify", action="store_true", help="Launch a trusted extracted copy in isolated preview mode")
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
    op_help = {
        "status": "Read app metadata or a resource state target (summary by default; --full for complete)",
        "capture": "Capture the real hidden view to a new image file",
        "stop": "Stop one running application instance",
        "call": "Call one public action on a running application",
        "inspect": "Inspect a running app, or a static public resource contract",
        "batch": "Run action steps in order; stops at the first failure",
        "read": "Read a page of list, text, bytes or raw Series rows",
    }
    for op in ("status", "capture", "stop", "call", "inspect", "batch", "read"):
        cmd = cmds.add_parser(op, help=op_help.get(op))
        cmd.add_argument("--app",required=op in ("stop","call","batch"),
                         help="Application instance id (16 lowercase hex); required for stop/call/batch")
        if op == "inspect":
            detail = cmd.add_mutually_exclusive_group()
            detail.add_argument("--full", action="store_true",
                                help="Return complete application state under resources (action_error kept); cannot combine with --fields")
            detail.add_argument("--fields", metavar="PATH[,PATH...]",
                                help="Return complete values for resource state paths in a flat fields mapping. Accepts name.field or resources.name.field (list indices are dotted: channels.ch1.0); missing resource/field fails naming the requested path")
        elif op == "status":
            cmd.add_argument("--full", action="store_true", help="Return the complete state target instead of a bounded summary")
        elif op == "call":
            cmd.add_argument("--full", action="store_true", help="Also return the full app snapshot after the action (default returns {ok,result} or {ok})")
        elif op == "capture":
            cmd.add_argument("--full", action="store_true", help="Include complete resources in the capture metadata")
        if op in ("status", "inspect", "call", "batch"):
            cmd.add_argument("--output", type=Path,
                             help="Write the complete JSON result to a new file; stdout gets only path/bytes/sha256 receipt. Existing files are rejected")
        if op == "status":
            cmd.add_argument("target", nargs="?",
                             help="Resource state path, e.g. motor.language or resources.motor.language; omit for the app envelope")
        if op == "read":
            cmd.add_argument("target", help="Resource state path, e.g. history.channels.ch1 or resources.history.channels.ch1; pointers: port.rx, port.tx, terminal.lines")
            cmd.add_argument("--since", type=int, default=0, help="Zero-based item/character/byte offset or cursor; default 0")
            cmd.add_argument("--limit", type=int, default=50, help="Page size 1..10000; default 50")
            cmd.add_argument("--output", type=Path,
                             help="Write the page to a new file (raw bytes for data results, otherwise CBOR) and print a path/bytes/sha256 receipt")
        if op == "batch":
            cmd.add_argument("steps", nargs="+", help='Quoted "action key=value" commands, in order; stops at first failure and returns ok+results')
        if op == "inspect" and not packaged:
            view = cmd.add_mutually_exclusive_group()
            view.add_argument("--api",action="store_true", help="Include placement options and the examples command in resource metadata")
            view.add_argument("--views", action="store_true", help="List declared views for a resource")
            view.add_argument("--view", help="Return one declared resource view by name")
            cmd.add_argument("resource", nargs="?", help="Resource id, or omit (with --app) to inspect a running app")
        if op == "call":
            cmd.add_argument("name", help="Action name, e.g. probe.ping or historyPlot.configure")
            cmd.add_argument("arguments", nargs="*", metavar="key=value", help="Unique JSON-compatible key=value arguments; strings may be JSON literals")
        if op == "capture":
            capture_options(cmd)
            cmd.add_argument("--size", help="CSS width x height for the hidden dashboard")
            cmd.add_argument("--output",type=Path, help="Write a new image file (or use --output-dir)")
    for name in ("describe","find","examples","capabilities","ui","inspect","profile","check","diagnose"):
        if name in cmds.choices:
            commands=cmds.choices[name]
            commands.add_argument("--slice",nargs=2,type=int,metavar=("START","COUNT"),
                                  help="Return a zero-based range from each list, with totals")
            commands.add_argument("--summary-only",action="store_true",
                                  help="List identities and key facts without nested diagnostics")
    return parser


def maintenance(options,exe,args):
    import lifecycle
    if options.op=="storage": return storage.execute(options)
    if options.op=="install" and options.source:
        if len(args)!=2: raise ValueError("Do not combine a resource and toolkit install")
        return catalog.install(options.source)
    if options.op=="uninstall" and options.resource:
        if options.check or options.gui or options.remove_skills or options.remove_settings:
            raise ValueError("Toolkit uninstall options cannot be combined with a resource")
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
        web = options.op == "launcher" and options.web
        return start(exe, Path(__file__).resolve().parents[1]/"builtin"/options.op/"main.py",
                     web or options.hidden, False, managed=web)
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
            print(json.dumps(result, ensure_ascii=True, default=external_value, separators=(",",":")),flush=True)
            if sys.argv[2:3] in (["verify"],["check"]) and result.get("ok") is False:
                sys.exit(1)
    except Exception as error:
        from wire import failure,UsageError
        # Machine-readable UTF-8 stderr independent of the Windows console code page.
        # stdout stays untouched on failure (only the successful result is printed).
        for stream in (sys.stdout,sys.stderr):
            if stream is not None and hasattr(stream,"reconfigure"):
                try:stream.reconfigure(encoding="utf-8")
                except (ValueError,OSError):pass
        print(json.dumps(failure(sys.argv[2:3],error),ensure_ascii=False),file=sys.stderr,flush=True)
        sys.exit(getattr(error,"exit_code",2 if isinstance(error,UsageError) else 1))
