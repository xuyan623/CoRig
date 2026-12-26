"""Session discovery, transport and live instance operations."""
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
import time


import cbor2
from common import SESSIONS, endpoint
import storage
import catalog


def request(app: str, **command) -> dict:
    if not re.fullmatch("[0-9a-f]{16}", app):
        from wire import CliError
        raise CliError("invalid_instance_id","Unknown application: " + str(app)+"; expected 16 lowercase hexadecimal characters",
                       target=str(app),allowed=["corig list","corig run ENTRY --hidden"],missing=["valid instance id"],correction="corig list",option="--app")
    if not (SESSIONS / app).is_file():
        from wire import CliError
        raise CliError("instance_not_found","Unknown application: " + app+"; no running instance has this id",
                       target=app,allowed=["corig list","corig run ENTRY --hidden"],missing=["running instance "+app],correction="corig list",option="--app")
    with Client(endpoint(app), family="AF_PIPE", authkey=(SESSIONS / app).read_bytes()) as client:
        client.send_bytes(cbor2.dumps(command))
        if not client.poll(25):
            raise TimeoutError("Application response timeout")
        result = cbor2.loads(client.recv_bytes(34 * 1024 * 1024))
        if "error" in result:
            raise ValueError(result["error"])
        return result


def start(exe: str, script: Path, hidden: bool, full: bool, *, candidate=False) -> dict:
    script = catalog.project_entry(script)
    if not script.is_file() or script.suffix.lower() != ".py":
        raise ValueError("Expected a Python entry file")
    from versions import select
    if not candidate and not script.is_relative_to(storage.KIT):
        exe=str(select(script) or exe)
    app = secrets.token_hex(8)
    storage.DIR["logs"].mkdir(parents=True,exist_ok=True)
    log = storage.DIR["logs"] / (app + ".log")
    env = dict(os.environ, CORIG_HIDDEN=str(int(hidden)), CORIG_APP_ID=app, CORIG_SECRET=secrets.token_hex(32),
               CORIG_PROFILE=str(storage.cache("browser")))
    if env.get("CORIG_PREVIEW")=="1" or env.get("CORIG_DEMO")=="1":
        key=env.get("CORIG_OFFLINE_KEY")
        env["CORIG_OFFLINE_ID"]=sha256((env.get("CORIG_SCOPE","")+"\0"+key).encode()).hexdigest() if key else app
        env["CORIG_PROFILE"]=str(storage.cache("browser")/"offline")
    env.pop("CORIG_LAUNCHER",None)
    base = Path(__file__).resolve().parents[2]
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
                                env=env, cwd=script.parent, stdin=subprocess.DEVNULL, creationflags=flags | subprocess.CREATE_NO_WINDOW,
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


def capture_options(options):
    """Resolve the output once. An observation already carries its own screenshot."""
    from wire import capture_conflicts, write_image
    capture_conflicts(vars(options))
    folder=options.output_dir
    if folder is not None:
        if os.path.lexists(folder) and not folder.is_dir():
            raise FileExistsError("Output directory is not a folder: "+str(folder.absolute()))
        folder.mkdir(parents=True,exist_ok=True)
        suffix=".jpg" if options.format=="jpeg" else ".png"
        options.output=next(p for i in range(1,1000000) if not (p:=folder/f"capture-{i:04}{suffix}").exists())
    if options.op=="observe":
        data=request(options.app,output=bool(options.output),**{k:v for k,v in vars(options).items() if k not in ("app","output_dir","overwrite","output")})
        if "png" in data:
            image=data.pop("png")
            if image.startswith(b"\x89PNG"):
                data["width"],data["height"]=struct.unpack(">II",image[16:24])
            write_image(Path(options.output),image,options.overwrite)
            data["path"]=str(Path(options.output).resolve())
        return data


def _atomic_write(target: Path, data: bytes) -> dict:
    """Create a new output file atomically and return its receipt."""
    from tempfile import NamedTemporaryFile
    target.parent.mkdir(parents=True, exist_ok=True)
    with NamedTemporaryFile(dir=target.parent, delete=False) as stream:
        temp = Path(stream.name)
        try:
            stream.write(data)
        except BaseException:
            stream.close()
            temp.unlink(missing_ok=True)
            raise
    try:
        temp.rename(target)
    finally:
        temp.unlink(missing_ok=True)
    return {"path": str(target.resolve()), "bytes": len(data), "sha256": sha256(data).hexdigest()}


def json_receipt(options, result, target=None):
    """Write one complete JSON result to a new client file; stdout gets only the receipt."""
    if target is None:
        from wire import output_target
        target = output_target(Path(options.output))
    data = json.dumps(result, ensure_ascii=False, default=external_value).encode("utf8")
    receipt = _atomic_write(target, data)
    receipt.update(ok=True, operation=options.op)
    if getattr(options, "app", None):
        receipt["app"] = options.app
    return receipt


def control(options,exe,packaged,parser):
    from wire import write_image, output_target
    SESSIONS.mkdir(parents=True, exist_ok=True)
    if options.op == "run":
        if options.demo:os.environ["CORIG_DEMO"]="1"
        if options.offline_key:
            if not options.demo:raise ValueError("--offline-key requires --demo")
            os.environ["CORIG_OFFLINE_KEY"]=options.offline_key
        if options.receipt:
            # Reserve before issuing any action. A duplicate request cannot launch twice.
            options.receipt.parent.mkdir(parents=True,exist_ok=True)
            with options.receipt.open("x",encoding="utf8") as stream:
                result=start(exe,options.script,options.hidden,options.full)
                json.dump(result,stream,default=external_value)
        else:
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
                # Keep the original identity keys; additive process provenance is
                # passed through verbatim so host(PID), worker(pid) and launcher
                # never get relabelled or synthesised by the client.
                row = {key: state[key] for key in ("app", "title", "pid", "view", "visible")}
                row.update({key: state[key] for key in ("host", "role", "launcher", "host_running", "state") if key in state})
                active.append(row)
            except (FileNotFoundError, EOFError, BrokenPipeError):
                path.unlink(missing_ok=True)
        if options.op == "list":
            return active
        if len(active) != 1:
            raise ValueError("Specify --app. Run corig list to locate a running application.")
        options.app = active[0]["app"]
    from wire import arguments

    steps = []
    for step in getattr(options, "steps", []):
        parts = shlex.split(step)
        if not parts:
            parser.error("Empty batch step")
        steps.append((parts[0], arguments(parts[1:])))
    fields = getattr(options, "fields", None)
    if isinstance(fields, str):
        fields = [part.strip() for part in fields.split(",") if part.strip()]
    if fields is not None and not fields:
        raise ValueError("Supply one or more nonempty state fields")
    output_path = None
    if getattr(options, "output", None) and options.op in ("inspect", "status", "call", "batch", "read"):
        # Reserve/validate the client-owned target before a call can mutate state.
        output_path = output_target(Path(options.output))
    result = request(options.app, op=options.op, name=getattr(options, "name", None),
                     params=arguments(getattr(options, "arguments", [])), steps=steps,
                     full=getattr(options,"full",False), target=getattr(options,"target",None),
                     since=getattr(options,"since",0), limit=getattr(options,"limit",50),
                     view=getattr(options,"view",None), fields=fields,
                     **{k:vars(options)[k] for k in ("mode","region","width","digest","after","format","timing","size") if k in vars(options)})
    if options.op == "read" and output_path is not None:
        data = result.get("data")
        payload = data if isinstance(data, bytes) else cbor2.dumps(result)
        receipt = _atomic_write(output_path, payload)
        receipt.update(ok=True, operation="read", app=options.app, next=result.get("next"))
        return receipt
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
    if output_path is not None:
        return json_receipt(options, result, output_path)
    return result


def external_value(value):
    """Represent CBOR byte strings and absent optional values in CLI JSON."""
    if value is cbor2.undefined:
        return None
    if isinstance(value, bytes):
        return {"hex": value.hex()}
    raise TypeError("Unsupported result type: " + type(value).__name__)
