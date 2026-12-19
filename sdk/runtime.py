"""Serialize UI and CLI operations on the application's main thread."""
from multiprocessing.connection import Listener
import os
from queue import Queue, Empty
import sys
from threading import Event, Thread
from typing import BinaryIO
from urllib.parse import quote, parse_qsl, urlencode
import time
import themes
import json
import view_settings
import languages
from contextlib import ExitStack

import cbor2
from common import SESSIONS, endpoint
from corig import App

output: BinaryIO
project_theme = project_title = ""


def serve(app: App, cleanup: ExitStack) -> None:
    if project_title:
        app.title = project_title
    app_id = os.environ.pop("CORIG_APP_ID")
    global launcher_id
    launcher_id = app_id
    secret = bytes.fromhex(os.environ.pop("CORIG_SECRET"))
    session = SESSIONS / app_id
    requests = Queue()
    replies = Queue()
    metrics = {}
    page_errors = {}
    displays = {}

    def read_host() -> None:
        """Keep binary image bytes separate from the following line records."""
        source = os.fdopen(os.dup(0), "rb")
        try:
            while raw := source.readline():
                msg = raw.decode("ascii").strip()
                if msg == "close":
                    break
                if msg.startswith("action "):
                    name, _, query = msg[7:].partition("?")
                    if name == "_report":
                        replies.put("ui "+dict(parse_qsl(query))["result"])
                        continue
                    if name == "_display_error":
                        values = dict(parse_qsl(query))
                        key = values.get("id", "")
                        if values.get("message"):
                            page_errors[key] = values["message"]
                        else:
                            page_errors.pop(key, None)
                        continue
                    if name == "_render":
                        values = dict(parse_qsl(query))
                        metrics[values.pop("id", "")] = values
                        continue
                    requests.put((None, {"op": "call", "name": name,
                                         "params": dict(parse_qsl(query, keep_blank_values=True))}))
                elif msg.startswith("png "):
                    data = source.read(int(msg[4:]))
                    replies.put(data)
                else:
                    replies.put(msg)
        finally:
            requests.put((None, {"op": "stop"}))
            replies.put("closed")

    def connected(client):
        """One authenticated channel per caller. Slow readers cannot stall the UI loop."""
        with client:
            try:
                while client.poll(120):
                    raw=client.recv_bytes(65536)
                    native=raw.startswith(b"CR6")
                    if native:
                        import wire
                        args=raw[3:].decode().removesuffix("\0").split("\0")
                        try:command=wire.parse(args)
                        except ValueError as exc:
                            client.send_bytes(b"!"+json.dumps(wire.failure(args,exc)).encode())
                            return
                    else:
                        command=cbor2.loads(raw)
                    if not isinstance(command,dict):
                        return
                    response=Queue(1)
                    if command.get("op")=="stop":response.sent=Event()
                    requests.put((response,command))
                    result=response.get(timeout=25)
                    if native:
                        meta,data=wire.serialize(command,result)
                        client.send_bytes((b"+" if data is not None else b"")+meta)
                        if data is not None:
                            client.send_bytes(b"+"+data)
                        return
                    client.send_bytes(cbor2.dumps(result))
                    if command.get("op")=="stop":response.sent.set()
                    if not command.get("persistent"):
                        return
            except (EOFError,OSError,Empty):
                return
            except Exception as exc:
                try:
                    client.send_bytes(("!"+str(exc)).encode())
                except OSError:
                    pass

    def accept() -> None:
        from multiprocessing import AuthenticationError
        while True:
            try:
                client = listener.accept()
                Thread(target=connected,args=(client,),daemon=True).start()
            except (AuthenticationError, EOFError):
                continue
            except OSError:
                return

    wake=0
    import ctypes
    def exchange(message: str, expected: str) -> str | bytes:
        output.write((message + "\n").encode())
        if wake:
            ctypes.windll.user32.PostMessageW(wake,0x8000+42,0,0)
        try:
            result = replies.get(timeout=8)
        except Empty:
            raise SystemExit("Host timeout during " + expected)
        if isinstance(result, bytes) and expected == "png":
            return result
        if isinstance(result, str) and result.startswith("error "):
            raise RuntimeError(result)
        if isinstance(result, str) and result.split(" ")[0] == expected:
            return result
        raise SystemExit(f"Unexpected host response during {expected}: {str(result)[:80]}")

    from corig.ui import hold_button
    holds = [(name,d) for name,d in app.devices.items() if isinstance(d,hold_button)]
    last_notice = None
    last_snapshot = None
    errors = {}

    revision=0
    last_fields={}
    def snapshot() -> dict:
        app._epoch+=1
        data = {name: {**device.state(), "action_error": errors.get(name, "")}
                for name, device in app.devices.items()}
        data.update({name:s.state() for name,s in app._services.items()})
        return data

    windows = getattr(app.view, "windows", {})
    embedded = getattr(app.view, "native", {})

    def submit_frame(view,fields):
        nonlocal revision
        # Stream buffers update independently. Do not resend unchanged field packets.
        if last_fields.get(view)==fields and not app.notifications:
            return
        prefix="" if view=="dashboard" else f"to {view} "
        previous=last_fields.get(view)
        if previous and len(previous)==len(fields) and app.page.name=="controls.html":
            # Leave static HTML, layout and unchanged values in the renderer.
            changes={}
            for i,(a,b) in enumerate(zip(previous,fields)):
                if a==b:continue
                if i%3==2 and "kind=parameter_grid" in fields[i-1]:
                    old,new=json.loads(a),json.loads(b)
                    rows=new["rows"]
                    if len(rows)==len(old["rows"]):
                        new["rows"]={j:v for j,v in enumerate(rows) if v!=old["rows"][j]}
                        changes[i]=new
                        continue
                changes[i]=b
            packet="@patch:"+quote(json.dumps(changes,ensure_ascii=False),safe="")
        else:
            packet="|".join(quote(s,safe="") for s in fields)
        exchange(prefix+"frame "+packet,"painted")
        last_fields[view]=fields
        revision+=1

    def frame(value: str, state: dict, only=None) -> None:
        nonlocal last_snapshot, last_notice
        if only in windows:
            submit_frame(only,[languages.text(windows[only]["title"]),*app.view.fields(state,only)])
            return
        last_notice = app.notifications[0] if app.notifications else None
        if app.view:
            fields = [languages.text(app.title), *app.view.fields(state)]
            if app.page.name=="controls.html":
                switch=globals().get("theme_switch")
                fields[1]+="&"+urlencode(dict(theme_switch=app.theme_switch if switch is None else switch,
                    project=os.path.normcase(os.path.abspath(sys.argv[0])),preview=os.getenv("CORIG_PREVIEW","0")))
            if app.page.name=="controls.html" and app.notifications:
                fields[1] += "&"+urlencode({"notice":json.dumps(app.notifications[0])})
        else:
            fields = [languages.text(app.title), languages.text(app.heading), value, *app.actions]
        submit_frame("dashboard",fields)
        if only:return
        for key, spec in windows.items():
            data = [languages.text(spec["title"]), *app.view.fields(state, key)]
            submit_frame(key,data)
        last_snapshot = state

    language_override = ""
    locale_state = {}
    override = ""
    current = {}
    next_check = 0

    def apply_theme(change: str = "") -> bool:
        """Apply to live surfaces only. Never restart an instrument or reload the page."""
        nonlocal override, current, next_check
        choice = change or override or app.theme or project_theme or themes.selected()
        colors = themes.palette(choice, app.accent)
        next_check = time.monotonic() + .5
        if change:
            override = change
        if getattr(app.view, "global_settings", False):
            colors["choices"] = ",".join(themes.available())
        language = language_override or languages.SETTING or getattr(app,"language","") or languages.selected()
        if (locale_state.get("language"), locale_state.get("locale")) != (language, languages.resolve(language)):
            locale_state.update(languages.presentation(language))
            if app.heading is not None:
                title = " ".join(languages.text(app.title).splitlines())
                output.write(("title " + title + "\n").encode())
                for key, spec in windows.items():
                    child_title = " ".join(languages.text(spec["title"]).splitlines())
                    output.write(f"to {key} title {child_title}\n".encode())
        elif colors == current:
            return False
        if station:
            station._request("palette", **colors)
        if app.heading is not None:
            message = "palette " + urlencode(dict(colors, choices=",".join(themes.available()), **locale_state,
                                             preferences=json.dumps(view_settings.read(),ensure_ascii=False)))
            last_fields.clear()
            exchange(message, "painted")
            for key in windows:
                exchange(f"to {key} "+message, "painted")
            if hasattr(app.view, "apply_theme"):
                app.view.apply_theme(colors)
        current = colors
        return True

    def perform(name: str, params: dict, *, exercise=False, paint=True):
        nonlocal override, language_override
        if name == "_preferences":
            view_settings.save(params["key"], params["value"])
            return
        if name == "_export":
            try:
                owner = params.pop("owner", "")
                errors.pop(owner, None)
                if params.get("request"):
                    chart = app.devices[owner]
                    if chart.export_request != params["request"]:
                        return
                    chart.export_request = ""
                    chart.exported = view_settings.export(params["extension"], params["data"], chart.export_path)
                    return
                if params.get("extension")=="csv" and owner in embedded:
                    path = view_settings.pick("csv", True)
                    if path:
                        return embedded[owner].call(params["node"]+".export_csv",path=path)
                    return
                return view_settings.export(params["extension"], params["data"])
            except Exception as exc:
                errors[owner] = str(exc)
                raise
        if name == "_language":
            value = params["language"]
            if getattr(app.view, "global_settings", False):
                languages.save(value)
                language_override = ""
            else:
                languages.resolve(value)
                language_override = value
            if apply_theme() and app.heading is not None:
                frame(str(app.value()), snapshot())
            return
        if preview and not exercise and name!="_appearance" and name not in ("runtime.tab","runtime.log") and not name.endswith(".view.read"):
            raise ValueError("Preview has no device actions")
        if name == "_appearance" and app.heading is not None:
            if getattr(app.view, "global_settings", False):
                themes.save(params["theme"])
                override = ""
                apply_theme()
            else:
                apply_theme(params["theme"])
            frame(str(app.value()), snapshot())
            return
        if station:
            return station.call(name, **params)
        owner, _, method = name.partition(".")
        if owner in embedded:
            errors.pop(owner, None)
            try:
                answer = embedded[owner].call(method, **params)
                if method.endswith(".list_ports"):
                    node = method.partition(".")[0]
                    for panel in embedded[owner]._panels:
                        if panel.node == node:
                            panel.ports = answer
                return answer
            except Exception as exc:
                errors[owner] = str(exc)
                raise
        target = name.partition(".")[0]
        errors.pop(target, None)
        previous_error = app.notifications[0] if app.notifications else None
        try:
            app.invoke(name, params)
            if previous_error and previous_error.get("owner")==target and app.notifications[0] is previous_error:
                app.notify("", level="info")

        except Exception as exc:
            if target in app.devices:
                errors[target] = str(exc)
            app.error(str(exc))
            app.notifications[0]["owner"] = target
            raise
        finally:
            if paint and app.heading is not None:
                frame(str(app.value()), snapshot())

    def read(target: str, since: int, limit: int) -> dict:
        """Cursors are byte offsets for ports and consoles, retained indices for plots."""
        if not 1 <= limit <= 10000 or since < 0:
            raise ValueError("Expected since >= 0 and limit in 1..10000")
        name, _, field = target.partition(".")
        source = station
        if name in embedded:
            source = embedded[name]
            name, _, field = field.partition(".")
        devices = source.devices if source else app.devices
        if name not in devices:
            raise ValueError("Unknown resource: "+name)
        if source:
            actions = devices[name].schema.get("actions", {})
            if "read" in actions:
                page = source.call(name+".read", cursor=since, limit=limit)
                return dict(page, next=page["cursor"])
            if "read_data" in actions:
                page = source.call(name+".read_data", offset=since, limit=limit)
                size = max((len(c["points"]) for c in page["channels"].values()), default=0)
                return dict(page, next=since+size)
            if "read_history" in actions:
                return source.call(name+".read_history", offset=since, limit=limit)
        else:
            raw = devices[name].state()
            if field=="rows" and isinstance(raw.get(field),list):
                page=raw[field][since:since+limit]
                return dict(rows=page,next=since+len(page),total=len(raw[field]))
            if field in ("rx", "tx") and field+"_hex" in raw:
                data = bytes.fromhex(raw[field+"_hex"])
                first = raw[field+"_bytes"]-len(data)
                start = max(since, first)
                chunk = data[start-first:start-first+limit]
                return dict(data=chunk, next=start+len(chunk), gap=since<first, first=first)
        raise ValueError("Use a readable console, curve, terminal or port.rx/port.tx")

    def dispatch(cmd: dict, *, exercise=False, observed=None) -> dict:
        """Filter at the producer so routine actions do not transport device histories."""
        app._epoch+=1
        op = cmd["op"]
        full = cmd.get("full", False)
        nonlocal revision
        if op=="preview_info":
            if not preview or os.getenv("CORIG_REPLAY") or exercise_name:
                raise ValueError("Reload requires an ordinary preview")
            return dict(entry=os.path.abspath(sys.argv[0]),scenario=scenario,hidden=os.getenv("CORIG_HIDDEN")=="1")
        if op=="advance":
            app.advance(int(cmd["ms"]))
            return dict(elapsed_ms=app.elapsed_ms)
        if op=="observe":
            if not os.getenv("CORIG_HIDDEN")=="1" and cmd.get("size"):
                raise ValueError("Cannot resize a visible window")
            if cmd.get("view","dashboard")!="dashboard":
                raise ValueError("Use capture --view for secondary views")
            report=dispatch(dict(op="ui",action="tree",size=cmd.get("size"),include_hidden=True))
            if cmd.get("output"):
                report.update(dispatch(dict(cmd,op="capture",view="dashboard"),observed=report))
            if cmd.get("summary"):
                report["count"]=len(report.pop("controls",[]))
                report.pop("tabs",None)
            return report
        if op=="list":
            summary=dispatch({"op":"status"})
            return {k:summary[k] for k in ("app","title","pid","view","visible")}
        if op=="exercise":
            # Only a named sequence already declared by this offline project can act.
            if not exercise_name or not preview or os.getenv("CORIG_HIDDEN")!="1":
                raise ValueError("Requires verify --exercise in a hidden preview")
            if not pending_steps:
                return {"done":True}
            index,step=pending_steps.pop(0)
            action,target,*values=step
            if action in ("click","set","select"):
                dispatch(dict(op="ui",action=action,target=target,value=values[0] if values else None),exercise=True)
            elif action in ("visible","hidden","locked","enabled","value"):
                rows=dispatch(dict(op="ui",action="tree"))["controls"]
                matches=[r for r in rows if r["id"]==target]
                ok=not matches if action=="hidden" else len(matches)==1
                if ok and action in ("locked","enabled"):
                    ok=matches[0]["locked"]==(action=="locked")
                if ok and action=="value":
                    ok=str(matches[0].get("value"))==str(values[0])
                if not ok:
                    raise ValueError(f"Exercise step {index}: expected {action} {target}, found {matches}")
            else:
                raise ValueError("Unknown exercise step "+action)
            return dict(step=index,action=action,target=target)
        if op == "ui":
            if station or not app.heading or app.page.name!="controls.html":
                raise ValueError("Requires a Web form. Use runtime.tab for Station.")
            if cmd.get("size"):
                if os.environ["CORIG_HIDDEN"]!="1":
                    raise ValueError("Only hidden windows can be resized")
                width,height = map(int,cmd["size"].split("x"))
                exchange(f"viewport {width} {height}", "viewport")
            frame(str(app.value()),snapshot(),"dashboard")
            payload = quote(json.dumps(dict(cmd,action="tree") if cmd["action"]=="check" else cmd),safe="")
            report = json.loads(exchange("frame @ui:"+payload,"ui")[3:])
            if report.get("failure"):
                raise ValueError(report["failure"])
            if "dispatch" in report:
                name,values = report.pop("dispatch")
                perform(name,values,exercise=exercise)
            if cmd["action"] not in ("tree","check","explain") or cmd.get("size"):revision+=1
            report["revision"]=revision
            if cmd["action"]=="check":
                return dict(ok=not report["issues"],issues=report["issues"],warnings=report.get("warnings",[]),
                            advice=report.get("advice",[]),unverified=report.get("unverified",[]))
            return report
        if op == "language":
            if cmd["language"]:
                languages.resolve(cmd["language"])
                nonlocal language_override
                language_override = cmd["language"]
                if apply_theme() and app.heading is not None:
                    frame(str(app.value()), snapshot())
            return dict(language=locale_state["language"],resolved=locale_state["locale"])
        if op == "theme":
            if apply_theme(cmd["theme"]) and app.heading is not None:
                frame(str(app.value()), snapshot())
            return {"theme":current["theme"], "mode":current["mode"]}
        if op == "read":
            return read(cmd["target"], cmd["since"], cmd["limit"])
        if op == "batch":
            results = []
            # Check each action against current state. Paint once, including partial failure.
            try:
                for i, (name, params) in enumerate(cmd["steps"]):
                    app._epoch+=1
                    try:
                        results.append(perform(name, params,paint=False))
                    except Exception as exc:
                        raise ValueError(f"Step {i+1} ({name}) failed after {i} successful calls: {exc}") from exc
            finally:
                if not station and app.heading is not None:
                    frame(str(app.value()),snapshot())
            return dict(ok=True, results=results)
        if op == "call":
            answer = perform(cmd["name"], cmd["params"])
            if not full:
                return dict(ok=True, result=answer) if answer is not None else dict(ok=True)
        elif op not in ("capture", "status", "inspect"):
            raise ValueError("Unsupported command")
        started=time.perf_counter()
        target = cmd.get("target")
        if target:
            name, *parts = target.split(".")
            if name in embedded and parts and parts[0] in embedded[name].devices:
                state = embedded[name].state(parts.pop(0))
                if parts and parts[0] not in state:
                    state = state["state"]
            else:
                state = station.state(name) if station else (app._services.get(name) or app.devices[name]).state()
            if station or name in embedded:
                from corig.services import normalize
                invalid={}
                state=normalize(state,invalid)
                if invalid:state["_invalid"]=invalid
            if station and parts and parts[0] not in state:
                state = state["state"]
            for part in parts:
                state = state[part]
            if not full and isinstance(state, dict):
                if station and not parts:
                    state = state.get("state", {})
                state = {k:v for k,v in state.items() if k not in ("rx_hex","tx_hex")}
            return {target:state}
        if station:
            view = next(iter(station.windows),None)
            window = station._request("window", window=view) if view else dict(
                hwnd=0,visible=False,minimized=False,shows=0,activations=0)
        else:
            view = "dashboard" if app.heading is not None else None
            if op == "capture":
                if cmd.get("view") in windows:
                    view = cmd["view"]
                if not view or cmd.get("view") != view:
                    raise ValueError("No matching view in this application")
                if observed is None:
                    for key,display in displays.items():
                        if key.startswith(view+"."):display.publish()
                    if cmd.get("region"):
                        if view!="dashboard":raise ValueError("Regions require the dashboard")
                        observed=dispatch(dict(op="ui",action="tree"))
                    else:
                        frame(str(app.value()), snapshot(),view)
            prefix = f"to {view} " if view in windows else ""
            _, hwnd, visible, minimized, shows, activations = exchange(prefix+"state", "state").split()
            window = dict(hwnd=int(hwnd), visible=bool(int(visible)), minimized=bool(int(minimized)),
                          shows=int(shows),activations=int(activations))
        info = dict(app=app_id,title=languages.text(app.title),pid=os.getpid(),host=os.getppid(),view=view,**window)
        if op == "inspect":
            info["notifications"] = app.notifications[:8]
            info["language"] = locale_state["locale"]
            info["render"] = metrics.copy()
            info["display_errors"] = page_errors.copy()
            info["display_errors"].update({k:d.error for k,d in displays.items() if d.error})
            info["appearance"] = {k:current[k] for k in ("mode","theme","accent")}
        if app.heading is not None:
            info["value"] = str(app.value())
        if full or op == "inspect":
            if station:
                from corig.services import normalize
                invalid={}
                info["resources"]=normalize({k:station.state(k,full) for k in station.devices},invalid)
                if invalid:info["invalid"]=invalid
                info["actions"] = [f"{k}.{a}" for k,d in station.devices.items()
                                   for a in d.schema.get("actions",{})]
                if op == "inspect":
                    info["interfaces"] = {k:d.schema for k,d in station.devices.items()}
                    info["windows"] = list(station.windows)
                    info["preview"] = station.preview
                    info["layouts"] = {k:v["layoutSpec"] for k,v in station.windows.items()}
                    info["actions"].extend(["runtime.tab","runtime.log"])
            else:
                info.update(resources=snapshot(), actions=list(app.actions),mode=app.mode,elapsed_ms=app.elapsed_ms)
                if op == "inspect":
                    info["interfaces"] = app.describe()
                    info["windows"] = ["dashboard", *windows] if view else []
                    for key, native in embedded.items():
                        for node,device in native.devices.items():
                            for action,schema in device.schema.get("actions", {}).items():
                                path = f"{key}.{node}.{action}"
                                info["actions"].append(path)
                                info["interfaces"][path] = schema
        if op == "capture":
            if cmd.get("size") and cmd.get("view")!="dashboard":
                raise ValueError("Resize the dashboard only")
            if cmd.get("size") and observed is None:
                observed=dispatch(dict(op="ui",action="tree",size=cmd["size"]))
            painted=time.perf_counter()
            mode=cmd.get("mode","full")
            if mode=="after" and cmd.get("after") is None:
                raise ValueError("Supply --after revision")
            if cmd.get("after") is not None and revision<cmd["after"]:
                raise ValueError("Requested revision is not ready")
            jpeg=cmd.get("format")=="jpeg"
            width=cmd.get("width")
            if width is None:width=960 if mode=="preview" else 0
            if not 0<=width<=8192:raise ValueError("Invalid width")
            box=[0]*4
            if cmd.get("region") or mode=="region":
                matches=[row for row in (observed or {}).get("controls",[]) if row["id"]==cmd.get("region") and row.get("rect")]
                if len(matches)!=1:raise ValueError("Expected one visible region")
                box=[round(n*observed["pixel_ratio"]) for n in matches[0]["rect"]]
                if min(box)<0:raise ValueError("Region beyond viewport")
            if station and (width or jpeg or any(box)):raise ValueError("Use full PNG for native views")
            command="capture "+" ".join(map(str,[width,*box,int(jpeg)]))
            data=station.capture(cmd["view"]) if station else exchange(prefix+command, "png")
            info["revision"]=revision
            info["stream_frames"]={k:m.get("frames") for k,m in metrics.items()}
            if mode=="changed":
                from hashlib import sha256
                info["digest"]=sha256(data).hexdigest()
                info["changed"]=info["digest"]!=cmd.get("digest")
            if info.get("changed",True):info["png"]=data
            if cmd.get("timing"):
                info["ms"]=dict(prepare=(painted-started)*1000,capture=(time.perf_counter()-painted)*1000)
        return info

    preview = os.getenv("CORIG_PREVIEW")=="1"
    exercise_name=os.getenv("CORIG_EXERCISE") if preview else None
    pending_steps=list(enumerate(app.exercises[exercise_name],1)) if exercise_name else []
    scenario = os.getenv("CORIG_SCENARIO")
    if preview and scenario:
        if scenario not in app.scenarios:
            raise ValueError("Unregistered offline scenario: "+scenario)
        if scenario=="replay":
            from pathlib import Path
            app.scenarios[scenario](Path(os.environ["CORIG_REPLAY"]))
        else:
            app.scenarios[scenario]()
    station = getattr(app, "station", None)
    if preview:
        for target in [*embedded.values(), *([station] if station else [])]:
            target.preview = True
            for spec in target.windows.values():
                spec["preview"] = True
    if station:
        cleanup.callback(station.close)
        station.start(hidden=os.getenv("CORIG_HIDDEN") == "1")
    for native in embedded.values():
        native.start(hidden=True)
    placement = None
    Thread(target=read_host, daemon=True).start()
    if app.heading is not None:
        output.write(("title " + " ".join(("CoRig" if app.title.startswith("@tr:") else app.title).splitlines()) + "\n").encode())
        if os.getenv("CORIG_HIDDEN")=="0" and app.page.name=="controls.html":
            if app.window:
                bounds = " ".join(str(int(app.window[k])) for k in
                                  ("width","height","min_width","min_height","maximized","fullscreen"))
                exchange("bounds "+bounds,"configured")
            if app.window.get("remember",True) and not app.window.get("fullscreen"):
                placement = view_settings.Placement(int(exchange("state","state").split()[1]))
        exchange("init " + str(app.page), "ready")
        wake=int(exchange("state","state").split()[1])
        for key, spec in windows.items():
            exchange(f"window {key} {spec['width']} {spec['height']}", "created")
            title = " ".join(("CoRig" if spec["title"].startswith("@tr:") else spec["title"]).splitlines())
            output.write(f"to {key} title {title}\n".encode())
            exchange(f"to {key} init {app.page}", "ready")
        for window, streams in getattr(app.view, "streams", {}).items():
            from render import Display
            prefix = "" if window == "dashboard" else f"to {window} "
            for index, (capacity, source) in streams.items():
                size = capacity + 32
                reply = exchange(f"{prefix}stream {index} {size}", "mapped")
                display = Display(int(reply.split()[1]), size, source)
                displays[f"{window}.{index}"] = display
                display.thread.start()
                cleanup.callback(display.close)
                display.publish()
        apply_theme()
        frame(str(app.value()), snapshot())
        output.write(b"show\n")
        for key in windows:
            output.write(f"to {key} show\n".encode())
    else:
        apply_theme()

    refresh = getattr(app.view, "refresh_seconds", 0.12) if app.view else .5
    if station:
        refresh = .25
    with Listener(endpoint(app_id), family="AF_PIPE", authkey=secret) as listener:
        Thread(target=accept, daemon=True).start()
        token = session.with_suffix(".tmp")
        token.write_bytes(secret)
        session.with_suffix(".fast").touch()
        token.replace(session)
        try:
            while True:
                app._drain()
                # Stop expired actions on the application thread even with a busy input queue.
                for name,held in holds:
                    try:
                        held.tick(app.view,name)
                    except Exception as exc:
                        errors[name]=str(exc)
                        app.error(str(exc))
                if time.monotonic() >= next_check:
                    if placement:
                        placement.remember()
                    if apply_theme() and app.heading is not None:
                        frame(str(app.value()), snapshot())
                # Reader threads drain independently. Coalesce changes for the view.
                try:
                    # A short CLI hold must not wait for the next display refresh.
                    delay=min((max(0,h.deadline-time.monotonic()) for _,h in holds if h.value),default=refresh)
                    client, command = requests.get(timeout=min(refresh,delay))
                except Empty:
                    if station:
                        if station.process.poll() is not None or (
                                station.windows and all(station._request("window", window=name)["closed"]
                                                        for name in station.windows)):
                            break
                        continue
                    if app.heading is None:
                        continue
                    state = snapshot()
                    if (state != last_snapshot or getattr(app.view, "live", False)
                            or getattr(app.view,"conditions",None) or (app.notifications and app.notifications[0]!=last_notice)):
                        frame(str(app.value()), state)
                    continue
                op = None
                try:
                    op = command["op"]
                    if op == "stop":
                        result = {"app": app_id, "stopping": True}
                    else:
                        result = dispatch(command)
                except Exception as exc:
                    result = {"error": str(exc)}
                if client:
                    client.put(result)
                elif "error" in result:
                    print(result["error"], file=sys.stderr)
                if op == "stop":
                    if client:client.sent.wait(1)
                    break
        finally:
            try:
                cleanup.close()
            finally:
                session.unlink(missing_ok=True)
                session.with_suffix(".fast").unlink(missing_ok=True)
