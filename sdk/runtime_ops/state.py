"""One public snapshot for status, data paths and offline assertions."""

# Bounded summaries keep CLI observation cheap. Keep these limits aligned with
# the optional state_summary() providers in corig resources and tests.
SUMMARY_LIST_LIMIT = 32
SUMMARY_STRING_LIMIT = 160
SUMMARY_BYTES_LIMIT = 64
SUMMARY_DICT_LIMIT = 64
OMITTED = "$omitted"
# Error-bearing fields are never summarized: a failing check must stay legible.
PROTECTED_KEYS = frozenset((
    "action_error", "error", "errors", "display_errors", "invalid", "_invalid",
    "issues", "warnings", "unverified", "failed", "failure", "reason", "hint",
    "notifications", "traceback",
))


def breakpoints(app):
    """Only include thresholds used by the mounted form and its actual panel media rules."""
    import re
    from urllib.parse import parse_qsl
    widths=set()
    for spec,_,_ in getattr(app.view,"records",{}).get("dashboard",()):
        item=dict(parse_qsl(spec))
        kind=item.get("kind")
        if kind in ("grid","row","group"):widths.add(740)
        if kind in ("panes","metrics"):widths.add(760)
        if kind=="serial":widths.add(620)
        if kind=="readings":widths.add(700)
        if kind=="workspace":widths.update((int(item["narrow"]),int(item["wide"])))
        if kind=="adaptive":widths.add(1100)
        if kind=="custom":
            widths.update(map(int,re.findall(r"@media[^{]*?(?:min|max)-width\s*:\s*(\d+)px",item.get("html",""))))
    return sorted(widths)


def _omitted(kind, length, path, omitted, **details):
    """Build the canonical marker for a value replaced by a bounded summary."""
    if omitted is not None:
        omitted.append(dict(path=path, kind=kind, length=int(length)))
    return {OMITTED: dict(kind=kind, length=int(length), **details)}


def project(value, path="", omitted=None):
    """Return a JSON-safe bounded summary and record every replaced collection path.

    Scalar values and small containers pass through unchanged. Large lists,
    mappings, strings and byte blobs become explicit $omitted descriptors so a
    caller can tell a summary from real data. Errors are never replaced.
    """
    if isinstance(value, dict):
        if len(value) == 1 and isinstance(value.get(OMITTED), dict):
            meta = value[OMITTED]
            length = meta.get("length")
            if omitted is not None and isinstance(length, int) and not isinstance(length, bool):
                omitted.append(dict(path=path, kind=str(meta.get("kind", "value")), length=length))
            return value
        if len(value) > SUMMARY_DICT_LIMIT:
            kept = {key: item for key, item in value.items() if key in PROTECTED_KEYS}
            if kept:
                if omitted is not None:
                    omitted.append(dict(path=path, kind="dict", length=len(value)))
                kept[OMITTED] = dict(kind="dict", length=len(value))
                return kept
            return _omitted("dict", len(value), path, omitted)
        projected = {}
        for key, item in value.items():
            child = f"{path}.{key}" if path else str(key)
            projected[key] = item if key in PROTECTED_KEYS else project(item, child, omitted)
        return projected
    if isinstance(value, (list, tuple)):
        if len(value) > SUMMARY_LIST_LIMIT:
            first = [project(value[0], f"{path}[0]", None)] if value else []
            last = [project(value[-1], f"{path}[-1]", None)] if value else []
            return _omitted("list", len(value), path, omitted, first=first, last=last)
        return [project(item, f"{path}[{i}]", omitted) for i, item in enumerate(value)]
    if isinstance(value, (bytes, bytearray)):
        if len(value) > SUMMARY_BYTES_LIMIT:
            return _omitted("bytes", len(value), path, omitted, preview_hex=bytes(value[:16]).hex())
        return {"hex": bytes(value).hex()}
    if isinstance(value, str):
        if len(value) > SUMMARY_STRING_LIMIT:
            preview = value[:60] + "\u2026" + value[-20:] if len(value) > 80 else value
            return _omitted("str", len(value), path, omitted, preview=preview)
        return value
    return value


def _raw_state(app, errors, name):
    """Complete state of one device or service, with its last action error."""
    if name in app.devices:
        return {**app.devices[name].state(), "action_error": errors.get(name, "")}
    if name in app._services:
        return app._services[name].state()
    return None


def _state_field_parts(path):
    """Split a resource state path; resources. is an optional response prefix."""
    normalized = path[len("resources."):] if path.startswith("resources.") else path
    name, dot, rest = normalized.partition(".")
    return name, rest.split(".") if dot else []


def _state_path_parts(target):
    """Split a read target while keeping the caller's spelling for responses."""
    normalized = target[len("resources."):] if target.startswith("resources.") else target
    name, _, field = normalized.partition(".")
    return name, field


def snapshot(app, errors, *, detail="full", fields=None, omitted=None) -> dict:
    """Build resource state for full, summary or explicit-field observation.

    Defaults stay full so the renderer and existing callers are unchanged.
    summary prefers a duck-typed device.state_summary() and falls back to
    snapshot() plus bounded projection. fields returns complete values keyed by
    the requested dotted path; an unknown path raises ValueError.
    """
    if detail not in ("full", "summary", "fields"):
        raise ValueError("Unknown snapshot detail: " + str(detail))
    if fields is not None and detail != "fields":
        raise ValueError("fields require detail='fields'")
    app._epoch += 1
    if detail == "full":
        data = {name: {**device.state(), "action_error": errors.get(name, "")}
                for name, device in app.devices.items()}
        data.update({name: s.state() for name, s in app._services.items()})
        if omitted is not None:
            omitted.clear()
        return data
    if detail == "summary":
        if omitted is None:
            omitted = []
        else:
            omitted.clear()
        data = {}
        for name, device in app.devices.items():
            hook = getattr(device, "state_summary", None)
            raw = hook() if callable(hook) else device.state()
            if not isinstance(raw, dict):
                raise TypeError("State summary must be a mapping: " + name)
            projected = project(raw, f"resources.{name}", omitted)
            if not isinstance(projected, dict):
                raise TypeError("State summary must be a mapping: " + name)
            projected = dict(projected)
            projected["action_error"] = errors.get(name, "")
            data[name] = projected
        for name, service in app._services.items():
            data[name] = project(service.state(), f"resources.{name}", omitted)
        return data
    # Explicit fields always return complete values. Only referenced resources
    # are evaluated, and every missing resource/field is an explicit error.
    if isinstance(fields, str):
        fields = [part.strip() for part in fields.split(",") if part.strip()]
    if not isinstance(fields, (list, tuple)) or not fields:
        raise ValueError("Supply one or more nonempty state field paths")
    fields = list(fields)
    if any(not isinstance(path, str) or not path or path.strip() != path for path in fields):
        raise ValueError("Supply one or more nonempty state field paths")
    states = {}
    for path in fields:
        name, _ = _state_field_parts(path)
        if not name or name in states:
            continue
        raw = _raw_state(app, errors, name)
        if raw is None:
            raise ValueError("Unknown state field: " + path)
        states[name] = raw
    return select_fields(states, fields)


def select_fields(states, fields):
    """Resolve complete dotted fields against a mapping of resource states."""
    if isinstance(fields, str):
        fields = [part.strip() for part in fields.split(",") if part.strip()]
    result = {}
    for path in fields:
        if not isinstance(path, str) or not path or path.strip() != path:
            raise ValueError("Expected a nonempty state field path")
        name, parts = _state_field_parts(path)
        if not name or name not in states:
            raise ValueError("Unknown state field: " + path)
        value = states[name]
        for part in parts:
            if isinstance(value, dict):
                if part not in value:
                    raise ValueError("Unknown state field: " + path)
                value = value[part]
            elif isinstance(value, (list, tuple)) and part.isdecimal():
                index = int(part)
                if index >= len(value):
                    raise ValueError("Unknown state field: " + path)
                value = value[index]
            else:
                raise ValueError("Unknown state field: " + path)
        result[path] = value
    return result


def observation(detail, omitted, app_id="", fields=None):
    """Describe a summary result so machines can distinguish omissions."""
    entries = []
    for item in omitted or ():
        entry = dict(item)
        path = entry.get("path", "")
        target = path[len("resources."):] if path.startswith("resources.") else path
        if entry.get("kind") in ("list", "str", "bytes") and target:
            hint = f"corig read {target} --since 0 --limit 1000"
            if app_id:
                hint += f" --app {app_id}"
            entry["read"] = hint
        entries.append(entry)
    answer = {"detail": detail, "truncated": bool(entries), "omitted": entries}
    if detail == "fields":
        answer["fields"] = list(fields or ())
    elif detail == "summary":
        hint = entries[0].get("read") if entries and entries[0].get("read") else None
        if not hint:
            hint = "corig read <resource>.<field> --since 0 --limit 1000"
            if app_id:
                hint += f" --app {app_id}"
        answer["read"] = hint
    return answer


def review_window_report(app, exercise_name):
    return dict(window=app.window,breakpoints=breakpoints(app),
                actions=[step[0] for step in app.exercises.get(exercise_name,())],
                registered=dict(scenarios=list(app.scenarios),exercises={
                    name:dict(advance=any(step and step[0]=="advance" for step in steps))
                    for name,steps in app.exercises.items()}))


def _resolve_state_path(value, parts, target):
    for part in parts:
        if isinstance(value, dict):
            if part not in value:
                raise ValueError("Unknown state field: " + target)
            value = value[part]
        elif isinstance(value, (list, tuple)) and part.isdecimal():
            index = int(part)
            if index >= len(value):
                raise ValueError("Unknown state field: " + target)
            value = value[index]
        else:
            raise ValueError("Unknown state field: " + target)
    return value


def read_resource(app, embedded, station, target, since, limit):
    """Cursors are byte offsets for ports and consoles, retained indices for plots."""
    if not 1 <= limit <= 10000 or since < 0:
        raise ValueError("Expected since >= 0 and limit in 1..10000")
    name, field = _state_path_parts(target)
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
        device = devices[name]
        reader = getattr(device, "read_state", None)
        if callable(reader):
            page = reader(field, since, limit)
            if page is not None:
                if not isinstance(page, dict) or not isinstance(page.get("values"), (list, tuple)):
                    raise ValueError("read_state must return values or None: " + target)
                values = list(page["values"])
                answer = {"target": target, "values": values, "since": since,
                          "next": since + len(values), "total": int(page.get("total", len(values)))}
                for extra in ("unit", "channel"):
                    if extra in page:
                        answer[extra] = page[extra]
                return answer
        raw = device.state()
        if field=="rows" and isinstance(raw.get(field),list):
            page=raw[field][since:since+limit]
            return dict(rows=page,next=since+len(page),total=len(raw[field]))
        if field in ("rx", "tx") and field+"_hex" in raw:
            data = bytes.fromhex(raw[field+"_hex"])
            first = raw[field+"_bytes"]-len(data)
            start = max(since, first)
            chunk = data[start-first:start-first+limit]
            return dict(data=chunk, next=start+len(chunk), gap=since<first, first=first)
        if not field:
            raise ValueError("Use a readable console, curve, terminal or port.rx/port.tx")
        value = _resolve_state_path(raw, field.split("."), target)
        if isinstance(value, (list, tuple)):
            page = list(value[since:since+limit])
            return {"target": target, "values": page, "since": since,
                    "next": since + len(page), "total": len(value)}
        if isinstance(value, str):
            page = value[since:since+limit]
            return {"target": target, "text": page, "since": since,
                    "next": since + len(page), "total": len(value)}
        if isinstance(value, (bytes, bytearray)):
            raw_bytes = bytes(value)
            page = raw_bytes[since:since+limit]
            return {"target": target, "data": page, "since": since,
                    "next": since + len(page), "total": len(raw_bytes)}
        raise ValueError("Use a readable console, curve, terminal or port.rx/port.tx")
    raise ValueError("Use a readable console, curve, terminal or port.rx/port.tx")


def read_target(app,embedded,station,target,full,app_id=""):
    normalized = target[len("resources."):] if target.startswith("resources.") else target
    name, *parts = normalized.split(".")
    sentinel = object()
    state = sentinel
    embedded_node = name in embedded and bool(parts) and parts[0] in embedded[name].devices
    if not full and not station and not embedded_node:
        device = app.devices.get(name)
        hook = getattr(device, "state_summary", None) if device is not None else None
        if callable(hook) and not any(part.startswith("$") for part in parts):
            try:
                state = _resolve_state_path(hook(), parts, target)
            except (ValueError, KeyError, TypeError):
                state = sentinel
    if state is sentinel:
        if embedded_node:
            state = embedded[name].state(parts.pop(0))
            if parts and parts[0] not in state:
                state = state["state"]
        elif station:
            state = station.state(name)
        else:
            state = (app._services.get(name) or app.devices[name]).state()
        if station or embedded_node:
            from corig.services import normalize
            invalid={}
            state=normalize(state,invalid)
            if invalid:state["_invalid"]=invalid
        if station and parts and parts[0] not in state:
            state = state["state"]
        if parts:
            state = _resolve_state_path(state, parts, target)
    if full:
        return {target: state}
    omitted = []
    projected = project(state, target, omitted)
    if not omitted:
        return {target: projected}
    result = {target: projected}
    if target != "observation":
        result["observation"] = observation("summary", omitted, app_id)
    return result
