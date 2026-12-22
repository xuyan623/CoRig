"""Own secondary window and display lifetimes."""

def window_request(windows,exchange,output,name, operation):
    """Route only known secondary surfaces. Hidden hosts never show an interactive window."""
    if name not in windows or operation not in ("show", "hide", "close", "status"):
        raise ValueError("Expected a named secondary window and show/hide/close/status")
    prefix = f"to {name} "
    if operation != "status":
        output.write((prefix + ("show" if operation == "show" else "hide") + "\n").encode())
    _, _, visible, minimized, *_ = exchange(prefix+"state", "state").split()
    return dict(name=name, visible=bool(int(visible)), minimized=bool(int(minimized)))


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


def attach_displays(app,windows,exchange,output,displays,cleanup):
    """Create child windows and map frame streams before the initial paint."""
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
