"""Live CLI grammar. Only the requesting client may create an output file."""
import argparse
import json
import os
from pathlib import Path
import shlex
import struct
import cbor2


class UsageError(ValueError):
    """Preserve argparse exit status 2 with a machine-readable explanation."""

    exit_code=2


class CliError(ValueError):
    """Actionable client error projected by failure() without changing hints.

    code is a stable semantic identifier; object/allowed/missing/correction are
    additive protocol fields. Old error text remains the authoritative message.
    """

    exit_code=1

    def __init__(self, code, message, *, target=None, allowed=None, missing=None,
                 correction=None, hint=None, option="", operation=None, details=None):
        super().__init__(message)
        self.code=code
        self.target=target
        self.allowed=list(allowed) if allowed is not None else None
        self.missing=list(missing) if missing is not None else None
        self.correction=correction
        self.hint=hint
        self.option=option
        self.operation=operation
        self.details=dict(details or {})


# UI verbs wired through the native instance channel. Kept here because packaged
# live commands are parsed inside the app worker before runtime_ops dispatch.
# Public verbs are advertised in errors and advice. __* names are internal
# transport/review operations (navigation inventory and disclosure), never user verbs.
UI_ACTIONS=("tree","check","click","set","select","hover","focus","key","drag","scroll","reveal","explain")
INTERNAL_UI_ACTIONS=("__navigation","__navigate")


class Parser(argparse.ArgumentParser):
    def error(self,message):
        raise UsageError(message)


def arguments(fields):
    params={}
    for field in fields:
        key, sep, value=field.partition("=")
        if not sep or not key.isidentifier() or key in params:
            raise ValueError("Expected unique key=value arguments")
        params[key]=value
    return params


def capture_conflicts(values):
    """Reject conflicting capture options before creating output files or sending requests."""
    output=values.get("output")
    folder=values.get("output_dir")
    overwrite=values.get("overwrite")
    operation=values.get("op","")
    mode=values.get("mode") or "full"
    region=values.get("region")
    after=values.get("after")
    digest=values.get("digest")
    view=values.get("view") or "dashboard"
    if folder is not None:
        if output:raise ValueError("Choose --output-dir or --output")
        if overwrite:raise ValueError("--overwrite cannot be combined with --output-dir")
    if operation=="observe" and overwrite and not output:raise ValueError("--overwrite requires --output")
    if operation=="capture":
        if not output and folder is None:raise ValueError("Supply --output or --output-dir")
        if values.get("summary"):raise ValueError("--summary is only valid with observe")
    if operation=="observe" and view!="dashboard":
        raise ValueError("Use capture --view for secondary views")
    if values.get("size") and view!="dashboard":
        raise ValueError("Resize the dashboard only")
    if mode=="region":
        if not region:raise ValueError("Supply --target with --mode region")
    elif region:
        raise ValueError("--target requires --mode region")
    if mode=="after" and after is None:raise ValueError("Supply --after revision")
    if digest is not None and mode!="changed":raise ValueError("--digest requires --mode changed")
    width=values.get("width")
    if width is not None and not 0<=width<=8192:raise ValueError("Invalid width")


def capture_options(cmd):
    cmd.add_argument("--summary",action="store_true")
    cmd.add_argument("--overwrite",action="store_true")
    cmd.add_argument("--output-dir",type=Path)
    cmd.add_argument("--view",default="dashboard")
    cmd.add_argument("--mode",choices=("full","preview","region","changed","after"),default="full")
    cmd.add_argument("--target",dest="region")
    cmd.add_argument("--width",type=int)
    cmd.add_argument("--digest")
    cmd.add_argument("--after",type=int)
    cmd.add_argument("--format",choices=("png","jpeg"))
    cmd.add_argument("--timing",action="store_true")


def parser():
    root=Parser(add_help=False,allow_abbrev=False)
    subs=root.add_subparsers(dest="op",required=True)
    for op in ("list","status","read","call","batch","inspect","capture","ui","observe"):
        p=subs.add_parser(op,add_help=False,allow_abbrev=False)
        if op=="inspect":
            state=p.add_mutually_exclusive_group()
            state.add_argument("--full",action="store_true")
            state.add_argument("--fields")
        elif op in ("status","call","capture"):
            p.add_argument("--full",action="store_true")
        if op=="status":
            p.add_argument("target",nargs="?")
        if op=="call":
            p.add_argument("name")
            p.add_argument("arguments",nargs="*")
        if op=="read":
            p.add_argument("target")
            p.add_argument("--since",type=int,default=0)
            p.add_argument("--limit",type=int,default=50)
        if op=="batch":
            p.add_argument("steps",nargs="+")
        if op=="ui":
            p.add_argument("action")
            p.add_argument("target",nargs="?")
            p.add_argument("value",nargs="?")
            p.add_argument("--include-hidden",action="store_true")
        if op in ("capture","observe","ui"):
            p.add_argument("--size")
        if op in ("read","capture","observe"):
            p.add_argument("--output")
        if op in ("capture","observe"):
            capture_options(p)
    return root


def parse(args):
    cmd=vars(PARSER.parse_args(args))
    if cmd.get("op")=="ui" and isinstance(cmd.get("action"),str) and cmd["action"].startswith("__") and cmd["action"] not in INTERNAL_UI_ACTIONS:
        raise CliError("unknown_ui_action",f"Unknown internal ui transport action {cmd['action']!r}; nothing was executed.",
                       target=str(cmd.get("target") or cmd["action"]),allowed=list(UI_ACTIONS),missing=[],option="action",
                       correction="corig ui tree --app INSTANCE_ID",details={"action":cmd["action"]})
    if cmd.get("output_dir") or cmd.get("overwrite"):
        raise ValueError("File options must be handled by the client")
    if cmd.get("op") in ("capture","observe"):
        capture_conflicts(cmd)
    if "arguments" in cmd:
        cmd["params"]=arguments(cmd.pop("arguments"))
    if "steps" in cmd:
        steps=[]
        for s in cmd["steps"]:
            parts=shlex.split(s)
            if not parts:raise UsageError("Empty batch step")
            steps.append((parts[0],arguments(parts[1:])))
        cmd["steps"]=steps
    return cmd


def external(value):
    if isinstance(value,bytes):
        return {"hex":value.hex()}
    if value is cbor2.undefined:
        return None
    raise TypeError(type(value).__name__)


def bound_error_value(value, path):
    """Return a small error-receipt view and the paths it had to summarize."""
    from runtime_ops.state import project
    omitted = []
    return project(value, path, omitted), omitted


def _worker_instance_id():
    """Current worker's validated 16-hex app id, when serializing inside a host."""
    import re
    try:
        import runtime
        app=getattr(runtime,"launcher_id",None)
        return app if isinstance(app,str) and re.fullmatch("[0-9a-f]{16}",app) else None
    except Exception:
        return None


def normalize_native_error(message):
    """Remove transport/exception wrappers before classifying a worker error."""
    text=str(message).strip()
    prefixes=("error:","exception:","runtimeerror:","valueerror:")
    while True:
        lowered=text.casefold()
        for prefix in prefixes:
            if lowered.startswith(prefix):
                text=text[len(prefix):].strip();break
        else:return text


def composite_cli_error(message, *, target=None, app=None, action=None, allowed=None, missing=None, details=None):
    """Project native composite.<code> failures, optionally wrapped as Error: ... .

    Returns None for non-composite messages. The nested dotted code is retained
    as composite_<code>; command target stays the object identity. Never replace
    a composite verb/input diagnostic with the generic ui_action_failed envelope.
    """
    import re
    text=normalize_native_error(message)
    if not text.startswith("composite."):return None
    head,_,rest=text.partition(":")
    raw_kind=head[len("composite."):].strip()
    kind=re.sub(r"[^a-z0-9_]+","_",raw_kind.casefold()).strip("_") or "target_error"
    if target is None:
        match=re.match(r"(composite:\S+?):\s",rest)
        target=match.group(1) if match else "composite"
    accepted=list(allowed) if isinstance(allowed,(list,tuple)) else []
    if set(accepted)==set(UI_ACTIONS):accepted=[]
    if not accepted and kind=="unsupported_action":
        match=re.search(r"(?:supported|available):\s*([^;]+)",rest)
        if match:
            accepted=[item.strip() for item in match.group(1).split(",") if item.strip()]
            accepted.extend(name for name in ("explain","reveal") if name not in accepted)
    if not accepted:
        accepted=[f"corig ui tree --app {app}" if app else "corig ui tree --app INSTANCE_ID"]
    combined=dict(details or {})
    combined.update(action=action or combined.get("action"),composite_error=kind)
    if app:combined["app"]=app
    needed=missing or {
        "invalid_arguments":"a valid input value for this composite action",
        "unsupported_action":"a supported verb for this composite target",
        "unregistered_target":"a registered composite target",
    }.get(kind,"an existing operable composite target accepting this action")
    correction=(f"corig ui explain {target} --app {app}" if app else f"corig ui explain {target} --app INSTANCE_ID")
    return CliError("composite_"+kind,text,target=str(target),allowed=accepted,missing=list(needed) if not isinstance(needed,str) else [needed],
                    correction=correction,option="target",details={k:v for k,v in combined.items() if v is not None})


def serialize(cmd,result):
    """Metadata and bulk bytes are separate pipe messages."""
    data=None
    path=cmd.get("output")
    if path and "error" not in result:
        if cmd["op"]=="read":
            data=result.get("data")
            if not isinstance(data,bytes):
                data=cbor2.dumps(result)
            result=dict(next=result.get("next"))
        elif "png" in result:
            data=result.pop("png")
            if data.startswith(b"\x89PNG"):
                result["width"],result["height"]=struct.unpack(">II",data[16:24])
        if data is not None:
            result["path"]=path
    if "error" in result:
        error=ValueError(result["error"])
        if cmd.get("op")=="ui":
            target=cmd.get("target")
            raw_native=str(error)
            # Unified worker-side validation (unknown verb for the actual control,
            # unknown id, etc.) returns structured facts alongside "error". Keep
            # those facts; older native failures still get the generic envelope.
            envelope=result.get("details") if isinstance(result.get("details"),dict) else result
            structured=bool(result.get("code") or result.get("allowed") is not None)
            details={}
            if structured:
                reserved={"error","details","option","hint","operation","object","target","allowed","missing","correction","code"}
                details={key:value for key,value in envelope.items() if key not in reserved and value is not None}
                if not details and result.get("details") is not result:details={"action":cmd.get("action")}
            worker_app=envelope.get("app") or _worker_instance_id()
            diagnosed=composite_cli_error(raw_native,target=envelope.get("object",envelope.get("target",target)),
                                          app=worker_app,action=envelope.get("action") or cmd.get("action"),
                                          allowed=envelope.get("allowed"),details=details)
            if diagnosed is not None:
                error=diagnosed
            elif structured:
                error=CliError(str(result.get("code") or "ui_action_failed"),raw_native,
                               target=result.get("object",result.get("target",target)),
                               allowed=result.get("allowed"),missing=result.get("missing"),
                               correction=result.get("correction"),hint=result.get("hint"),
                               option=result.get("option","target"),details=details)
            else:
                native=normalize_native_error(raw_native)
                error=CliError("ui_action_failed",native,target=str(target) if target else "ui",
                               allowed=list(UI_ACTIONS),missing=["an existing operable control accepting this verb"],
                               correction=(f"corig ui explain {target} --app {worker_app or 'INSTANCE_ID'}" if target else "corig list"),option="target",
                               details={"action":cmd.get("action"),**({"app":worker_app} if worker_app else {})})
        meta="!"+json.dumps(failure([cmd["op"]],error))
    else:
        meta=json.dumps(result,default=external)
    return meta.encode(),data


PARSER=parser()


def output_target(path,overwrite=False):
    """Validate an output path and its nearest existing ancestor before any file work."""
    path=Path(path).absolute()
    if not overwrite and os.path.lexists(path):
        raise FileExistsError("Output file already exists: "+str(path))
    ancestor=path.parent
    while not os.path.lexists(ancestor) and ancestor.parent!=ancestor:
        ancestor=ancestor.parent
    if os.path.lexists(ancestor) and not ancestor.is_dir():
        raise FileExistsError("Cannot create output directory: "+str(path.parent))
    return path


def write_image(path,data,overwrite=False):
    """Publish only completed bytes. Windows rename refuses an existing target."""
    from tempfile import NamedTemporaryFile
    path=output_target(path,overwrite)
    path.parent.mkdir(parents=True,exist_ok=True)
    with NamedTemporaryFile(dir=path.parent,delete=False) as stream:
        temp=Path(stream.name)
        try:stream.write(data)
        except BaseException:
            stream.close()
            temp.unlink(missing_ok=True)
            raise
    try:
        if overwrite:temp.replace(path)
        else:temp.rename(path)
    finally:
        temp.unlink(missing_ok=True)


def session_parser(operation):
    """The same outer command grammar is used by execute and public contract extraction."""
    from pathlib import Path
    parser=Parser(prog="corig "+operation,allow_abbrev=False)
    parser.add_argument("--app",required=True)
    if operation=="exec":
        parser.add_argument("--file",type=Path,required=True)
    return parser


def execute(exe,args):
    """One authenticated stream. Never forward a path for a server-side write."""
    from pathlib import Path
    from multiprocessing.connection import Client
    import sys,time
    from common import SESSIONS,endpoint
    import re
    o=session_parser(args[0]).parse_args(args[1:])
    if not re.fullmatch("[0-9a-f]{16}",o.app):
        raise CliError("invalid_instance_id","Expected an application id: 16 lowercase hexadecimal characters",
                       target=o.app,allowed=["corig list"],missing=["running instance id"],
                       correction="corig list",option="--app")
    def request(cmd):
        command=dict(cmd)
        op=command["op"]
        if op.startswith("ui."):
            command.update(op="ui",action=op[3:])
        elif op=="call":
            command.setdefault("params",{})
        elif op in ("capture","observe"):
            command.setdefault("view","dashboard")
            capture_conflicts(command)
        elif op=="read":
            command.setdefault("since",0)
            command.setdefault("limit",50)
        elif op=="batch":
            command["steps"]=[(s["name"],s.get("params",{})) if isinstance(s,dict) else s for s in command["steps"]]
        elif op not in ("status","inspect","ui","advance"):
            raise ValueError("Unsupported operation "+op)
        command["persistent"]=True
        raw=cbor2.dumps(command)
        if len(raw)>65536:raise ValueError("Request too large")
        pipe.send_bytes(raw)
        if not pipe.poll(25):raise TimeoutError("Application response timeout")
        result=cbor2.loads(pipe.recv_bytes(34*1024*1024))
        if "error" in result:raise ValueError(result["error"])
        if "png" in result:
            path=Path(command["output"])
            write_image(path,result.pop("png"),command.get("overwrite",False))
            result["path"]=str(path.resolve())
        return result

    def step(cmd):
        if cmd["op"] not in ("wait","assert"):
            return request(cmd)
        timeout=float(cmd.get("timeout",3))
        if not 0<=timeout<=120:raise ValueError("Expected 0..120 seconds")
        until=time.monotonic()+timeout
        while True:
            tree=request(dict(op="ui.tree"))
            row=next((r for r in tree["controls"] if r["id"]==cmd["target"]),None)
            if ((row is not None)==cmd.get("visible",True) and
                ("value" not in cmd or (row and str(row.get("value"))==str(cmd["value"]))) and
                ("enabled" not in cmd or (row and row["locked"]!=cmd["enabled"]))):
                return dict(ok=True,revision=tree["revision"])
            if cmd["op"]=="assert" or time.monotonic()>=until:
                expected, expected_omitted = bound_error_value(cmd, "expected")
                found, found_omitted = bound_error_value(row, "found")
                omitted = [*expected_omitted, *found_omitted]
                message = f"Expected {expected}, found {found}"
                if omitted:
                    details = ", ".join(f"{item['path']}({item['kind']}, {item['length']})"
                                        for item in omitted)
                    hint = f"corig ui tree --app {o.app}"
                    if cmd.get("target"):
                        hint += f" or corig ui explain {cmd['target']} --app {o.app}"
                    message += f" [summarized omissions: {details}; inspect with {hint}]"
                raise ValueError(message)
            time.sleep(.025)

    with Client(endpoint(o.app),family="AF_PIPE",authkey=(SESSIONS/o.app).read_bytes()) as pipe:
        if args[0]=="exec":
            commands=json.loads(o.file.read_text("utf-8-sig"))
            if not isinstance(commands,list):raise ValueError("Expected an array")
            results=[]
            for index,cmd in enumerate(commands,1):
                try:results.append(step(cmd))
                except Exception as error:
                    raise ValueError(f"Stopped at step {index}, no retries: {error}") from error
            return dict(ok=True,results=results)
        for line in sys.stdin:
            cmd={}
            try:
                cmd=json.loads(line)
                if not isinstance(cmd,dict):raise ValueError("Expected a command object")
                answer=dict(id=cmd.get("id"),result=step(cmd))
            except (ValueError,KeyError,TypeError) as error:
                answer=dict(id=cmd.get("id") if isinstance(cmd,dict) else None,error=str(error))
            print(json.dumps(answer,default=external),flush=True)


def failure(args,error):
    """Keep readable detail alongside machine fields for non-interactive clients."""
    text=str(error) or type(error).__name__
    operation=getattr(error,"operation",None) or next(iter(args),"")
    option=getattr(error,"option","") or next((word.rstrip(":,") for word in text.split() if word.startswith("--")),"")
    code=getattr(error,"code",None)
    if not isinstance(code,str) or not code:
        code=text.split(":")[0]
        if code not in ("busy","disabled","expired","target_changed","confirm"):
            code="exists" if isinstance(error,FileExistsError) else type(error).__name__
    hint=getattr(error,"hint",None) or ("Choose a new file or --overwrite" if code=="exists" else "corig "+operation+" --help")
    result=dict(error=text,operation=operation,option=option,code=code,hint=hint)
    if isinstance(error,CliError):
        if error.target is not None:result["object"]=error.target
        if error.allowed is not None:result["allowed"]=error.allowed
        if error.missing is not None:result["missing"]=error.missing
        if error.correction is not None:result["correction"]=error.correction
        result.update({key:value for key,value in error.details.items() if key not in result and value is not None})
    return result
