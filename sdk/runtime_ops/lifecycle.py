"""Own secondary window and display lifetimes."""

import ctypes
import os


# Runtime-owned bookkeeping keyed by the application's windows mapping. The
# native host remains the only authority for the actual window visibility.
_LIFECYCLES = {}
surface_pid = None


def _lifecycle(windows):
    key = id(windows)
    record = _LIFECYCLES.get(key)
    if record is None or record["windows"] is not windows:
        record = {"windows": windows, "surfaces": {}}
        _LIFECYCLES[key] = record
    return record


def _forget(windows):
    _LIFECYCLES.pop(id(windows), None)


def _host_process():
    """Identify the worker and its actual native host, and whether it still runs."""
    pid = os.getppid() if surface_pid is None else surface_pid
    running = False
    if os.name == "nt" and pid > 0:
        kernel = ctypes.WinDLL("kernel32", use_last_error=True)
        kernel.OpenProcess.restype = ctypes.c_void_p
        kernel.OpenProcess.argtypes = [ctypes.c_ulong, ctypes.c_int, ctypes.c_ulong]
        kernel.WaitForSingleObject.argtypes = [ctypes.c_void_p, ctypes.c_ulong]
        kernel.WaitForSingleObject.restype = ctypes.c_ulong
        kernel.CloseHandle.argtypes = [ctypes.c_void_p]
        handle = kernel.OpenProcess(0x00100000 | 0x1000, False, pid)
        if handle:
            try:
                running = kernel.WaitForSingleObject(handle, 0) == 0x102
            finally:
                kernel.CloseHandle(handle)
    return {"pid": pid, "worker": os.getpid(), "running": bool(running),
            "role": "application-host"}


def _window_state(name, native, meta, environment):
    tokens = native.split()
    if len(tokens) < 6 or tokens[0] != "state":
        raise RuntimeError("Host returned no native window state")
    try:
        # Validate the complete native record even though visibility uses two flags.
        _, shown, iconic, _, _ = map(int, tokens[1:6])
        visible = bool(shown)
        minimized = bool(iconic)
    except ValueError as error:
        raise RuntimeError("Host returned malformed native window state") from error
    request = meta.get("request", "show")
    hidden_environment = environment == "hidden"
    # In a visible environment a surface that is still requested has only
    # become invisible through native dismissal or an external window action.
    native_dismissed = environment == "visible" and request == "show" and not visible
    closed = request == "close" or native_dismissed
    active_hidden = request == "hide" and not visible
    return dict(
        name=name,
        visible=visible,
        minimized=minimized,
        created=bool(meta.get("created")),
        mounted=bool(meta.get("mounted")),
        destroyed=False,
        environment=environment,
        environment_hidden=hidden_environment,
        requested_visible=request == "show",
        request=request,
        active_hidden=bool(active_hidden),
        closed=bool(closed),
        host=_host_process(),
    )


def window_request(windows, exchange, output, name, operation):
    """Report and control known surfaces; the native host owns visibility."""
    if operation not in ("show", "hide", "close", "status"):
        raise ValueError("Expected show, hide, close or status")
    if name not in windows and name in ("main", "dashboard"):
        if operation != "status":
            raise ValueError("The main window closes only with the application; use corig stop")
        native = exchange("state", "state")
        environment = "hidden" if os.getenv("CORIG_HIDDEN") == "1" else "visible"
        state = _window_state(name, native, {"created": True, "mounted": True,
                                             "request": "show"}, environment)
        return state
    if not isinstance(name, str) or name not in windows:
        known = ", ".join(sorted(windows)) or "none"
        raise ValueError(f"Unknown secondary window {name!r}; known: {known}")
    record = _lifecycle(windows)
    meta = record["surfaces"].setdefault(name, {"created": True, "mounted": True,
                                                "request": "show"})
    prefix = f"to {name} "
    if operation != "status":
        # "close" keeps the established contract: hide the surface and retain
        # its WebView/business state so a later show resumes it.
        output.write((prefix + ("show" if operation == "show" else "hide") + "\n").encode())
        meta["request"] = "show" if operation == "show" else (
            "close" if operation == "close" else "hide")
    environment = "hidden" if os.getenv("CORIG_HIDDEN") == "1" else "visible"
    return _window_state(name, exchange(prefix + "state", "state"), meta, environment)


def refresh_idle(app, station, snapshot, presentation):
    """Coalesce pending changes, and detect the last native window closing."""
    if station:
        if station.process.poll() is not None or (
                station.windows and all(station._request("window", window=name)["closed"]
                                        for name in station.windows)):
            return False
        return True
    if app.heading is None:
        return True
    state = snapshot()
    if (state != presentation.last_snapshot or getattr(app.view, "live", False)
            or getattr(app.view, "conditions", None)
            or (app.notifications and app.notifications[0] != presentation.last_notice)):
        presentation.frame(str(app.value()), state)
    return True


def attach_displays(app, windows, exchange, output, displays, cleanup):
    """Create child windows and map frame streams before the initial paint."""
    record = _lifecycle(windows)
    cleanup.callback(_forget, windows)
    environment = "hidden" if os.getenv("CORIG_HIDDEN") == "1" else "visible"
    for key, spec in list(windows.items()):
        record["surfaces"][key] = {"created": False, "mounted": False,
                                   "request": "show", "environment": environment}
        exchange(f"window {key} {spec['width']} {spec['height']}", "created")
        title = " ".join(("CoRig" if spec["title"].startswith("@tr:") else spec["title"]).splitlines())
        output.write(f"to {key} title {title}\n".encode())
        exchange(f"to {key} init {app.page}", "ready")
        # The runtime immediately requests show for every child. Creation and
        # the request are distinct from actual visibility reported by state.
        record["surfaces"][key].update(created=True, mounted=True)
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
