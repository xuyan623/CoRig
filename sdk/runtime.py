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
project_entry = project_theme = project_title = ""


def read_host(requests, replies, page_errors, metrics, source=None, generation=0) -> None:
    """Keep binary image bytes separate from the following line records."""
    if source is None:
        source = os.fdopen(os.dup(0), "rb")
    native = {"generation": generation}
    if generation:
        native["source"] = source
    try:
        while raw := source.readline():
            msg = raw.decode("ascii").strip()
            if msg == "request-close":
                requests.put((None, {**native, "op": "stop", "window_close": True}))
                continue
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
                requests.put((None, {**native, "op": "call", "name": name,
                                     "params": dict(parse_qsl(query, keep_blank_values=True))}))
            elif msg.startswith("png "):
                data = source.read(int(msg[4:]))
                replies.put(data)
            else:
                replies.put(msg)
    finally:
        op = "surface_lost" if generation else "stop"
        requests.put((None, {**native, "op": op, "eof": True}))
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


def focus_desktop(hwnd, exchange):
    """Restore a minimized desktop; respect foreground restrictions and hidden automation."""
    if not hwnd or os.getenv("CORIG_HIDDEN") == "1":
        return False
    import ctypes
    user = ctypes.windll.user32
    window = ctypes.c_void_p(hwnd)
    if not user.IsWindowVisible(window):
        return False
    user.GetForegroundWindow.restype = ctypes.c_void_p
    if user.IsIconic(window):
        user.ShowWindowAsync(window, 9)  # SW_RESTORE
    user.SetForegroundWindow(window)
    # Restore and activation cross process queues. Confirm on the owning UI thread
    # rather than interpreting the immediate request result as the final state.
    _, actual, visible, minimized, *_ = exchange("state", "state").split()
    if int(actual) == hwnd and int(visible) and not int(minimized) and user.GetForegroundWindow() == hwnd:
        return True
    user.FlashWindow(window, True)
    return False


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
    global output
    surfaces = None
    staged = os.environ.pop("CORIG_SIDEBAR", "") == "1"
    if os.environ.pop("CORIG_MANAGED", "") == "1":
        from runtime_ops.surfaces import Surfaces
        output = surfaces = Surfaces(executable, requests, read_host, metrics, page_errors)
        cleanup.callback(surfaces.close)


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
        if surfaces:
            return surfaces.active.exchange(message, expected)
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

    def mount(view=None, *, notify=False):
        """Keep the original process and bindings until the target confirms its first frame."""
        nonlocal placement, wake
        browser = view is not None
        if browser:
            hz = surfaces.claim(view)
        elif surfaces:
            view = surfaces.desktop()
        previous = surfaces.active if surfaces else None
        if previous:
            release_controls()
        old_displays = displays.copy()
        displays.clear()
        presentation.current = {}
        presentation.locale_state.clear()
        if surfaces:
            surfaces.active = view
        try:
            if not browser:
                new_placement, new_wake = initialize_window(app, exchange)
                resources = view.resources if surfaces else cleanup
                lifecycle.attach_displays(app, windows, exchange, output, displays, resources)
            presentation.apply_theme()
            presentation.frame(str(app.value()), snapshot())
            if browser:
                view.start(app, displays, hz, surfaces.endpoint.reserve(view.peer.view))
                placement, wake = None, 0
            else:
                window_sizing.fit_initial_window(app, exchange, new_placement)
                if not staged or previous or windows or station or embedded or (surfaces and surfaces.generation):
                    output.write(b"show\n")
                for key in windows:
                    output.write(f"to {key} show\n".encode())
                placement, wake = new_placement, new_wake
        except Exception:
            if surfaces:
                surfaces.active = previous
                view.close()
                displays.clear()
                displays.update(old_displays)
                # The previous transport must receive full fields, not a delta against the failed view.
                presentation.current = {}
                presentation.locale_state.clear()
                presentation.last_fields.clear()
            raise
        if surfaces:
            surfaces.commit(previous, notify)

    def release_controls():
        for name, held in holds:
            try:
                held.release()
            except Exception as error:
                errors[name] = str(error)
                app.error(str(error))

    if not surfaces:
        Thread(target=read_host, args=(requests,replies,page_errors,metrics), daemon=True).start()
    # The built-in launcher belongs to the web panel, not to any project or native window.
    web_launcher = surfaces is not None and os.getenv("CORIG_LAUNCHER") == "1"
    if web_launcher:
        lifecycle.surface_pid = 0
    elif app.heading is not None:
        mount()
    elif surfaces:
        raise ValueError("Managed views require a dashboard")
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
        # The browser may disappear before receiving its grant. Never strand a hidden worker.
        reveal_at = time.monotonic() + 15 if staged or web_launcher else None
        try:
            while True:
                app._drain()
                if surfaces:
                    surfaces.recover_if_due(mount)
                if reveal_at and time.monotonic() >= reveal_at:
                    reveal_at = None
                    if web_launcher:
                        break
                    if surfaces.generation == 1:
                        output.write(b"show\n")
                # Stop expired actions on the application thread even with a busy input queue.
                for name,held in holds:
                    try:
                        held.tick(app.view,name)
                    except Exception as exc:
                        errors[name]=str(exc)
                        app.error(str(exc))
                if (not surfaces or surfaces.active) and time.monotonic() >= presentation.next_check:
                    if placement:
                        placement.remember()
                    presentation.refresh_theme()
                # Reader threads drain independently. Coalesce changes for the view.
                try:
                    # A short CLI hold must not wait for the next display refresh.
                    delay=min((max(0,h.deadline-time.monotonic()) for _,h in holds if h.value),default=refresh)
                    client, command = requests.get(timeout=min(refresh,delay))
                except Empty:
                    if surfaces and not surfaces.active:
                        continue
                    if not lifecycle.refresh_idle(app, station, snapshot, presentation):
                        break
                    continue
                if surfaces and not client and command["op"] != "mount_browser":
                    if (command.get("generation") != surfaces.generation
                            or command.get("sender", surfaces.active) is not surfaces.active
                            or ("source" in command and command["source"] is not getattr(
                                getattr(surfaces.active, "process", None), "stdout", None))):
                        continue
                    if (command["op"] in ("call", "refresh_view") and hasattr(surfaces.active, "peer")
                            and surfaces.active.closed.is_set()):
                        continue
                op = None
                finish = not client and command.get("finish") and command.get("sender")
                try:
                    op = command["op"]
                    if not client and op == "tab_close":
                        op = app.tab_close
                    if op == "stop" and (client or not command.get("eof")):
                        if app.can_stop is not None and app.can_stop() is not True:
                            raise ValueError("Application refused to stop")
                    if client and op == "focus_desktop":
                        if surfaces and hasattr(surfaces.active, "peer"):
                            raise ValueError("The active view is in a browser")
                        result = {"app": app_id, "focused": focus_desktop(wake, exchange)}
                    elif surfaces and client and op == "view_grant":
                        if (not web_launcher and app.page.name != "controls.html") or windows or station or embedded:
                            raise ValueError("This application requires the native desktop")
                        if command.get("expected_generation") not in (None, surfaces.generation):
                            raise ValueError("View changed before authorization")
                        result = surfaces.grant(app_id, command["origin"], command["view"], command["hz"])
                    elif surfaces and not client and op == "mount_browser":
                        mount(command["surface"])
                        reveal_at = None
                        result = {}
                    elif surfaces and not client and op == "release_view":
                        release_controls()
                        result = {}
                    elif surfaces and not client and op == "refresh_view":
                        presentation.current = {}
                        presentation.refresh_theme()
                        result = {}
                    elif web_launcher and op == "surface_lost":
                        break
                    elif web_launcher and op == "desktop":
                        raise ValueError("The web launcher has no desktop surface")
                    elif surfaces and not surfaces.active and op == "status":
                        result = dict(app=app_id, title=app.title, pid=os.getpid(), view=None,
                                      visible=False, host=0, host_running=False)
                        if web_launcher:
                            result["role"] = "launcher"
                        if surfaces.restore_error:
                            result["restore_error"] = surfaces.restore_error
                    elif surfaces and op == "surface_lost":
                        release_controls()
                        displays.clear()
                        placement, wake = None, 0
                        surfaces.suspend()
                        result = {}
                    elif surfaces and op == "desktop":
                        mount(notify=bool(finish))
                        result = commands.dispatch({"op": "status"})
                    elif op == "stop":
                        result = {"app": app_id, "stopping": True}
                        if finish:
                            finish.finished("stop")
                    elif surfaces and not surfaces.active:
                        raise ValueError("No active view; check status or request desktop recovery")
                    else:
                        if surfaces and hasattr(surfaces.active, "peer"):
                            metrics.update(surfaces.active.metrics)
                            page_errors.update(surfaces.active.errors)
                            if op == "capture":
                                raise ValueError("Browser capture must use the attached host")
                        result = commands.dispatch(command)
                    if (op == "status" and command.get("include_entry") and project_entry
                            and not preview and os.getenv("CORIG_DEMO") != "1"):
                        result["entry"] = project_entry
                    if surfaces and op in ("status", "desktop"):
                        from versions import CURRENT
                        result.update(managed=True, version=CURRENT, generation=surfaces.generation,
                                      surface="reconnecting" if surfaces.resume_until is not None else
                                      "unavailable" if surfaces.restore_error else
                                      "pending" if not surfaces.active else
                                      "browser" if hasattr(surfaces.active, "peer") else "desktop")
                        if result["surface"] == "browser":
                            # Display provenance only; never authorize from the label or expose a ticket.
                            name = surfaces.active.peer.view.partition("-")[0]
                            if name in ("vscode", "dsh"):
                                result["view_host"] = "VS Code" if name == "vscode" else "DSH"
                except Exception as exc:
                    result = {"error": str(exc)}
                    if finish:
                        finish.finished("refused" if op == "stop" else "failed")
                    if not client and command.get("window_close"):
                        output.write(b"keep-open\n")
                if client:
                    client.put(result)
                elif "error" in result:
                    print(result["error"], file=sys.stderr)
                if op == "stop" and "error" not in result:
                    if client:client.sent.wait(1)
                    break
        finally:
            try:
                cleanup.close()
            finally:
                session.unlink(missing_ok=True)
                session.with_suffix(".fast").unlink(missing_ok=True)
