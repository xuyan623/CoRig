"""Observe, inspect and describe the current runtime surface."""
import os
import sys

import languages
from runtime_ops import state as state_ops


def preview_info(preview, scenario, exercise_name):
    if not preview or os.getenv("CORIG_REPLAY") or exercise_name:
        raise ValueError("Reload requires an ordinary preview")
    return dict(entry=os.path.abspath(sys.argv[0]), scenario=scenario, hidden=os.getenv("CORIG_HIDDEN") == "1")


def observe_command(dispatch, cmd):
    if not os.getenv("CORIG_HIDDEN") == "1" and cmd.get("size"):
        raise ValueError("Cannot resize a visible window")
    if cmd.get("view", "dashboard") != "dashboard":
        raise ValueError("Use capture --view for secondary views")
    private=os.getenv("CORIG_HIDDEN")=="1"
    target=cmd.get("review_target") if private else None
    restore_error=None
    report=None
    restore_report=None
    reveal_info=None
    try:
        report = dispatch(dict(op="ui", action="tree", size=cmd.get("size"),
                               capture=bool(cmd.get("output")), include_hidden=True,
                               review_target=target,review_panels=bool(cmd.get("review_panels") and private)))
        if target and isinstance(report,dict):
            reveal_info=report.get("review_restore") if isinstance(report.get("review_restore"),dict) else None
        if cmd.get("output"):
            if target:
                try:
                    report.update(dispatch(dict(cmd, op="capture", view="dashboard"), observed=report))
                except Exception as error:
                    # A targeted supplemental view keeps the real tree observation on paint failure;
                    # verification reports paint_incomplete instead of losing the primary evidence.
                    report["capture_error"]=str(error) or type(error).__name__
            else:
                report.update(dispatch(dict(cmd, op="capture", view="dashboard"), observed=report))
    finally:
        if target:
            try:
                restore_report=dispatch(dict(op="ui",action="tree",review_restore=True,probe=False))
            except Exception as error:
                restore_error=str(error) or type(error).__name__
    if target and isinstance(report,dict):
        if reveal_info is not None:report["review_reveal"]=reveal_info
        restore_info=(restore_report.get("review_restore") if isinstance(restore_report,dict)
                      and isinstance(restore_report.get("review_restore"),dict) else None)
        if restore_error is not None:
            restore_info=dict(ok=False,target=target,restored=False,error=restore_error,code=restore_error,phase="restore")
        elif isinstance(reveal_info,dict) and reveal_info.get("ok") is False:
            # A rejected target never revealed anything; the skipped restore must not hide that.
            restore_info=reveal_info
        elif restore_info is None:
            restore_info=dict(ok=True,target=target,restored=True,phase="restore")
        report["review_restore"]=restore_info
    elif restore_error is not None:
        raise ValueError("review restore failed: "+restore_error)
    if cmd.get("summary"):
        report["count"] = len(report.pop("controls", []))
        report.pop("tabs", None)
    return report


def _window_state(cmd, op, *, app, station, windows, displays, exchange, frame, snapshot, dispatch, observed):
    if station:
        view = next(iter(station.windows), None)
        window = station._request("window", window=view) if view else dict(
            hwnd=0, visible=False, minimized=False, shows=0, activations=0)
        return view, window, "", observed
    view = "dashboard" if app.heading is not None else None
    if op == "capture":
        if cmd.get("view") in windows:
            view = cmd["view"]
        if not view or cmd.get("view") != view:
            raise ValueError("No matching view in this application")
        if observed is None:
            for key, display in displays.items():
                if key.startswith(view + "."):
                    display.publish()
            if cmd.get("region"):
                if view != "dashboard":
                    raise ValueError("Regions require the dashboard")
                observed = dispatch(dict(op="ui", action="tree"))
            else:
                frame(str(app.value()), snapshot(), view)
    prefix = f"to {view} " if view in windows else ""
    _, hwnd, visible, minimized, shows, activations = exchange(prefix + "state", "state").split()
    window = dict(hwnd=int(hwnd), visible=bool(int(visible)), minimized=bool(int(minimized)),
                  shows=int(shows), activations=int(activations))
    return view, window, prefix, observed


def _add_inspect_info(info, app, *, metrics, page_errors, displays, locale_state, current):
    info["notifications"] = app.notifications[:8]
    info["language"] = locale_state["locale"]
    info["render"] = metrics.copy()
    info["display_errors"] = page_errors.copy()
    info["display_errors"].update({k: d.error for k, d in displays.items() if d.error})
    info["appearance"] = {k: current[k] for k in ("mode", "theme", "accent")}


def _add_station_info(info, station, op, full, detail="full", fields=None, omitted=None):
    from corig.services import normalize
    invalid = {}
    if detail == "fields":
        raw = normalize({k: station.state(k, True) for k in station.devices}, invalid)
        info["fields"] = state_ops.select_fields(raw, fields)
    else:
        raw = normalize({k: station.state(k, full) for k in station.devices}, invalid)
        if detail == "summary":
            raw = {k: state_ops.project(v, "resources." + k, omitted) for k, v in raw.items()}
        info["resources"] = raw
    if invalid:
        info["invalid"] = invalid
    if detail=="fields":return
    info["actions"] = [f"{k}.{a}" for k, d in station.devices.items()
                       for a in d.schema.get("actions", {})]
    if op == "inspect":
        info["interfaces"] = {k: d.schema for k, d in station.devices.items()}
        info["windows"] = list(station.windows)
        info["preview"] = station.preview
        info["layouts"] = {k: v["layoutSpec"] for k, v in station.windows.items()}
        info["actions"].extend(["runtime.tab", "runtime.log"])


def _add_web_info(info, app, *, windows, view, embedded, snapshot, op, detail="full", fields=None, omitted=None):
    if detail == "fields":
        info.update(fields=snapshot(detail="fields", fields=fields),mode=app.mode,elapsed_ms=app.elapsed_ms)
        return
    else:
        info.update(resources=snapshot(detail=detail, omitted=omitted if detail == "summary" else None),
                    actions=list(app.actions), mode=app.mode, elapsed_ms=app.elapsed_ms)
    if op == "inspect":
        info["interfaces"] = app.describe()
        info["windows"] = ["dashboard", *windows] if view else []
        for key, native in embedded.items():
            for node, device in native.devices.items():
                for action, schema in device.schema.get("actions", {}).items():
                    path = f"{key}.{node}.{action}"
                    info["actions"].append(path)
                    info["interfaces"][path] = schema


def describe_window(cmd, observed, op, full, started, *, app, app_id, station, windows, embedded,
                    displays, metrics, page_errors, locale_state, current, exchange, snapshot,
                    frame, capture, dispatch, revision):
    view, window, prefix, observed = _window_state(
        cmd, op, app=app, station=station, windows=windows, displays=displays,
        exchange=exchange, frame=frame, snapshot=snapshot, dispatch=dispatch, observed=observed)
    from runtime_ops.lifecycle import _host_process
    info = dict(app=app_id, title=languages.text(app.title), pid=os.getpid(), host=_host_process()["pid"], view=view, **window)
    if op == "inspect":
        _add_inspect_info(info, app, metrics=metrics, page_errors=page_errors,
                          displays=displays, locale_state=locale_state, current=current)
    if app.heading is not None:
        info["value"] = str(app.value())
    fields = cmd.get("fields")
    if isinstance(fields, str):
        fields = [part.strip() for part in fields.split(",") if part.strip()]
    elif fields is not None:
        fields = list(fields)
    if fields is not None and not fields:
        raise ValueError("Supply one or more nonempty state fields")
    if op == "inspect":
        detail = "fields" if fields is not None else ("full" if full else "summary")
    else:
        if fields is not None:
            raise ValueError("--fields is only valid with inspect")
        detail = "full"
    omitted = []
    if full or op == "inspect":
        if station:
            _add_station_info(info, station, op, full, detail=detail, fields=fields, omitted=omitted)
        else:
            _add_web_info(info, app, windows=windows, view=view, embedded=embedded, snapshot=snapshot,
                          op=op, detail=detail, fields=fields, omitted=omitted)
        if op == "inspect" and detail in ("summary", "fields"):
            info["observation"] = state_ops.observation(detail, omitted, app_id, fields)
    if op == "capture":
        controls = app.page.name == "controls.html" if not station else False
        capture(dispatch, revision, station, exchange, metrics, controls, cmd, observed, info, prefix, started)
    return info
