"""Serialize UI and CLI operations on the application's main thread."""
import json
import os
import sys
import time
from contextlib import ExitStack
from functools import partial
from multiprocessing.connection import Listener
from queue import Empty, Queue
from threading import Event, Thread
from typing import BinaryIO
from urllib.parse import parse_qsl

import cbor2
import view_settings
import window_sizing
from common import SESSIONS, endpoint
from corig import App
from runtime_ops import lifecycle
from runtime_ops import state as state_ops
from runtime_ops.actions import ActionRunner
from runtime_ops.commands import CommandDispatcher
from runtime_ops.presentation import Presentation

output: BinaryIO = sys.stdout.buffer  # worker.py replaces this with the dedicated host pipe.
project_theme = project_title = ""


def read_host(requests, replies, page_errors, metrics) -> None:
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

def connected(client, requests):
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

def initialize_window(app,exchange):
    """Apply the native constraints before mounting, then configure a hidden viewport."""
    placement=None
    output.write(("title " + " ".join(("CoRig" if app.title.startswith("@tr:") else app.title).splitlines()) + "\n").encode())
    if os.getenv("CORIG_HIDDEN")=="0" and app.page.name=="controls.html":
        if app.window:
            bounds = " ".join(str(int(app.window[k])) for k in
                              ("width","height","min_width","min_height","maximized","fullscreen"))
            exchange("bounds "+bounds,"configured")
        else:
            # No explicit window: the host keeps its default size until the SDK
            # measures the first complete frame and asks for a content-fit size.
            exchange("natural 320 200","natural")
        if app.window.get("remember",True) and not app.window.get("fullscreen"):
            placement = view_settings.Placement(int(exchange("state","state").split()[1]))
    exchange("init " + str(app.page), "ready")
    if os.getenv("CORIG_HIDDEN")=="1" and app.heading and app.page.name=="controls.html" and app.window:
        width,height=app.window["width"],app.window["height"]
        if 320<=width<=4096 and 200<=height<=2400:
            exchange(f"viewport {width} {height}","viewport")
    return placement,int(exchange("state","state").split()[1])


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

    def accept() -> None:
        from multiprocessing import AuthenticationError
        while True:
            try:
                client = listener.accept()
                Thread(target=connected,args=(client,requests),daemon=True).start()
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
    errors = {}
    snapshot = partial(state_ops.snapshot, app, errors)
    windows = getattr(app.view, "windows", {})

    window_request = partial(lifecycle.window_request, windows, exchange, output)
    app._window_request = window_request
    embedded = getattr(app.view, "native", {})

    preview = os.getenv("CORIG_PREVIEW") == "1"
    exercise_name = os.getenv("CORIG_EXERCISE") if preview else None
    wait_deadlines = {}
    pending_steps = list(enumerate(app.exercises[exercise_name], 1)) if exercise_name else []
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

    presentation = Presentation(app, windows, exchange, output, snapshot, station,
                                theme_switch=globals().get("theme_switch"), project_theme=project_theme)
    actions = ActionRunner(app, station=station, embedded=embedded, preview=preview,
                           errors=errors, presentation=presentation)
    commands = CommandDispatcher(
        app=app, window_request=window_request, preview=preview, exercise_name=exercise_name,
        scenario=scenario, pending_steps=pending_steps, wait_deadlines=wait_deadlines,
        station=station, embedded=embedded, exchange=exchange, snapshot=snapshot,
        presentation=presentation, actions=actions, app_id=app_id, windows=windows,
        displays=displays, metrics=metrics, page_errors=page_errors)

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
    Thread(target=read_host, args=(requests,replies,page_errors,metrics), daemon=True).start()
    if app.heading is not None:
        placement,wake=initialize_window(app,exchange)
        lifecycle.attach_displays(app,windows,exchange,output,displays,cleanup)
        presentation.apply_theme()
        presentation.frame(str(app.value()), snapshot())
        window_sizing.fit_initial_window(app,exchange,placement)
        output.write(b"show\n")
        for key in windows:
            output.write(f"to {key} show\n".encode())
    else:
        presentation.apply_theme()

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
                if time.monotonic() >= presentation.next_check:
                    if placement:
                        placement.remember()
                    presentation.refresh_theme()
                # Reader threads drain independently. Coalesce changes for the view.
                try:
                    # A short CLI hold must not wait for the next display refresh.
                    delay=min((max(0,h.deadline-time.monotonic()) for _,h in holds if h.value),default=refresh)
                    client, command = requests.get(timeout=min(refresh,delay))
                except Empty:
                    if not lifecycle.refresh_idle(app, station, snapshot, presentation):
                        break
                    continue
                op = None
                try:
                    op = command["op"]
                    if op == "stop":
                        result = {"app": app_id, "stopping": True}
                    else:
                        result = commands.dispatch(command)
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
