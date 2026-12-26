"""Drive UI events and declared offline steps without duplicating business actions."""
import json
import os
import sys
import time
import copy
import math
import hashlib
from struct import unpack
from urllib.parse import quote, parse_qsl


INTERACTIONS = ("click", "set", "select", "hover", "focus", "key", "drag", "scroll")
COMPOSITE_PREFIX = "composite:"
CONTROL_STATES = ("visible", "hidden", "locked", "enabled")
STYLE_PROPERTIES = frozenset(("color", "backgroundColor", "fontSize", "fontWeight", "borderColor"))
WAIT_CONTROL_ACTIONS = {
    "wait_value": "value",
    "wait_visible": "visible",
    "wait_hidden": "hidden",
    "wait_locked": "locked",
    "wait_enabled": "enabled",
    "wait_style": "style",
}
WAIT_DEFAULT_MS = 2000
ERROR_VALUE_LIMIT = 320
RELATIVE_ACTIONS = ("remember", "delta", "same", "changed")
DELTA_REL_TOL = 1e-9
DELTA_ABS_TOL = 1e-9
TEMPORARY_STEPS_ENV = "CORIG_TEMPORARY_STEPS"
TEMPORARY_STEPS_DIGEST_ENV = "CORIG_TEMPORARY_STEPS_SHA256"
TEMPORARY_EXERCISE = "__steps__"
STEP_ACTIONS = frozenset((*INTERACTIONS, "advance", "state", "wait_state", "checkpoint", "file",
                          *RELATIVE_ACTIONS, *CONTROL_STATES, "value", "style", *WAIT_CONTROL_ACTIONS))


class _StepsConstantError(ValueError):
    """Non-finite JSON constant with source location; not a syntax decode error."""


def _constant_location(text,value):
    """Locate the first unquoted JSON constant token for a line/column diagnostic."""
    index=0
    line=column=1
    in_string=escaped=False
    while index<len(text):
        ch=text[index]
        if in_string:
            if escaped:escaped=False
            elif ch=="\\":escaped=True
            elif ch=='"':in_string=False
        else:
            if ch=='"':in_string=True
            elif text.startswith(value,index):
                before=text[index-1] if index else ""
                after=text[index+len(value):index+len(value)+1]
                if not (before.isalnum() or before in "_+") and not (after.isalnum() or after=="_"):
                    if value=="Infinity" and before=="-":return line,max(1,column-1)
                    return line,column
        if ch=="\n":line+=1;column=1
        else:column+=1
        index+=1
    return None


def _reject_json_constant(value,label="steps",text=""):
    location=_constant_location(text,value) if text else None
    where=f" at line {location[0]} column {location[1]}" if location else ""
    raise _StepsConstantError(f"{label}: non-finite JSON number {value}{where}")


def _check_json_value(value,label,index):
    if isinstance(value,float) and not math.isfinite(value):
        raise ValueError(f"{label}: step {index}: non-finite number")
    if isinstance(value,list):
        for item in value:_check_json_value(item,label,index)
    elif isinstance(value,dict):
        for item in value.values():_check_json_value(item,label,index)


def validate_steps(steps,label="steps"):
    """Validate the literal JSON step list without evaluating project or caller code."""
    if not isinstance(steps,list) or not steps:
        raise ValueError(f"{label}: expected a nonempty JSON array of steps")
    for index,step in enumerate(steps,1):
        if not isinstance(step,list) or len(step)<2:
            raise ValueError(f"{label}: step {index}: expected [action, target, ...]")
        action=step[0]
        if not isinstance(action,str) or not action:
            raise ValueError(f"{label}: step {index}: action must be a nonempty string")
        if action not in STEP_ACTIONS:
            raise ValueError(f"{label}: step {index}: unknown action {action!r}")
        _check_json_value(step,label,index)
    return steps


def parse_steps(text,label="steps"):
    """Parse one steps JSON document and report source/step diagnostics before launching."""
    try:
        steps=json.loads(text,parse_constant=lambda value:_reject_json_constant(value,label=label,text=text))
    except json.JSONDecodeError as error:
        raise ValueError(f"Invalid JSON in {label} at line {error.lineno} column {error.colno}: {error.msg}") from error
    except _StepsConstantError as error:
        raise ValueError(str(error)) from error
    except ValueError as error:
        raise ValueError(f"Invalid JSON in {label}: {error}") from error
    return validate_steps(steps,label)


def _load_temporary_steps(app):
    if getattr(app,"_corig_temporary_steps_loaded",False):
        return getattr(app,"_corig_temporary_steps",None)
    path=os.getenv(TEMPORARY_STEPS_ENV)
    if not path:
        return None
    try:
        with open(path,"r",encoding="utf-8-sig") as stream:
            text=stream.read()
    except OSError as error:
        raise ValueError(f"Cannot read temporary steps file: {error}") from error
    steps=parse_steps(text,"temporary steps")
    canonical=json.dumps(steps,ensure_ascii=False,sort_keys=True,separators=(",",":"),allow_nan=False)
    actual=hashlib.sha256(canonical.encode("utf8")).hexdigest()
    expected=os.getenv(TEMPORARY_STEPS_DIGEST_ENV)
    if not expected or actual!=expected:
        raise ValueError("Temporary steps digest mismatch; refusing to execute modified input")
    app._corig_temporary_steps=steps
    app._corig_temporary_steps_loaded=True
    return steps


def exercise_step(exercise_name,preview,pending_steps,dispatch,app,snapshot,wait_deadlines):
    if not exercise_name and preview and os.getenv("CORIG_HIDDEN")=="1" and os.getenv(TEMPORARY_STEPS_ENV):
        if not getattr(app,"_corig_temporary_steps_loaded",False):
            steps=_load_temporary_steps(app)
            if steps is not None:
                pending_steps.extend(enumerate(steps,1))
                exercise_name=TEMPORARY_EXERCISE
        elif pending_steps:
            exercise_name=TEMPORARY_EXERCISE
        else:
            return {"done":True}
    current_step = pending_steps[0] if pending_steps else None
    try:
        return _run_exercise_step(exercise_name,preview,pending_steps,dispatch,app,snapshot,wait_deadlines)
    except Exception as error:
        if not current_step or str(error).startswith("Exercise step "):
            raise
        index,step=current_step
        target=step[1] if isinstance(step,(list,tuple)) and len(step)>1 else ""
        kind=step[0] if isinstance(step,(list,tuple)) and step else ""
        raise ValueError(f"Exercise step {index}: {kind} {target}: {error}") from error


def _run_exercise_step(exercise_name,preview,pending_steps,dispatch,app,snapshot,wait_deadlines):
    # Only a named sequence already declared by this offline project can act.
    if not exercise_name or not preview or os.getenv("CORIG_HIDDEN")!="1":
        raise ValueError("Requires verify --exercise or --steps in a hidden preview")
    if not pending_steps:
        return {"done":True}
    index,step=pending_steps.pop(0)
    if not isinstance(step,(list,tuple)) or len(step)<2 or not isinstance(step[0],str):
        raise ValueError(f"Exercise step {index}: expected (action, target, ...)")
    action,target,*values=step
    if action in INTERACTIONS:
        _perform_input(index,action,target,values,dispatch)
    elif action=="advance":
        _advance_step(index,target,values,app)
    elif action in ("state","wait_state"):
        waiting=_state_step(index,step,action,target,values,snapshot,wait_deadlines,pending_steps)
        if waiting:return waiting
    elif action=="checkpoint":
        return _checkpoint_step(index,target,values,dispatch)
    elif action=="file":
        _file_step(index,target,values)
    elif action in RELATIVE_ACTIONS:
        _relative_step(app,exercise_name,action,target,values,snapshot)
    elif action in CONTROL_STATES or action in ("value","style"):
        _assert_control(index,action,target,values,dispatch)
    elif action in WAIT_CONTROL_ACTIONS:
        waiting=_wait_control_step(index,step,action,target,values,dispatch,wait_deadlines,pending_steps)
        if waiting:return waiting
    else:
        raise ValueError("Unknown exercise step "+action)
    result=dict(step=index,action=action,target=target)
    if action in ("hover","focus","key","drag","scroll"):result["input"]="synthetic_dom"
    return result


def _perform_input(index,action,target,values,dispatch):
    if not isinstance(target,str) or not target:
        raise ValueError(f"Exercise step {index}: expected {action} control target")
    try:
        dispatch(dict(op="ui",action=action,target=target,value=values[0] if values else None),exercise=True)
    except (ValueError,RuntimeError) as error:
        raise ValueError(f"Exercise step {index}: {action} {target}: {error}") from error


def _advance_step(index,target,values,app):
    if values or type(target) is not int or target<0:
        raise ValueError(f"Exercise step {index}: expected advance nonnegative integer milliseconds")
    app.advance(target)


def _checkpoint_step(index,target,values,dispatch):
    if values or not isinstance(target,str) or not target.strip():
        raise ValueError(f"Exercise step {index}: expected checkpoint with nonempty label")
    try:
        shot=dispatch(dict(op="capture",view="dashboard"))
    except (ValueError,RuntimeError) as error:
        raise ValueError(f"Exercise step {index}: checkpoint {target}: {error}") from error
    png=shot.get("png")
    if not isinstance(png,(bytes,bytearray)) or not png.startswith(b"\x89PNG\r\n\x1a\n"):
        raise ValueError(f"Exercise step {index}: checkpoint {target}: capture returned no PNG")
    width,height=unpack(">II",bytes(png)[16:24])
    return dict(step=index,action="checkpoint",target=target,label=target,
                revision=shot.get("revision"),size=[width,height],png=bytes(png),
                layout_version=shot.get("layoutVersion"),capture=shot.get("capture"),
                stream_frames=shot.get("stream_frames"))


def _file_step(index,target,values):
    if not isinstance(target,str) or not target:
        raise ValueError(f"Exercise step {index}: expected project file path")
    if len(values)>1 or (values and not isinstance(values[0],str)):
        raise ValueError(f"Exercise step {index}: expected optional file text")
    from pathlib import Path as FilePath
    root = FilePath(sys.argv[0]).resolve().parent
    path = (root / target).resolve()
    if not path.is_relative_to(root) or not path.is_file() or not path.stat().st_size:
        raise ValueError(f"Exercise step {index}: expected nonempty project file {target}")
    if values and values[0] not in path.read_text("utf-8-sig"):
        raise ValueError(f"Exercise step {index}: missing text in {target}")


def _state_value(snapshot,target):
    if not isinstance(target,str) or not target:
        raise ValueError("Expected nonempty state path")
    actual=snapshot()
    for part in target.split("."):
        actual=actual[int(part)] if isinstance(actual,(list,tuple)) and part.isdecimal() else actual[part]
    return actual


def _error_text(value):
    """Bound arbitrary state values in failure messages and report truncation."""
    try:
        text=repr(value)
    except Exception:
        return f"<{type(value).__name__} repr unavailable>", False
    if len(text)<=ERROR_VALUE_LIMIT:
        return text, False
    return f"{text[:ERROR_VALUE_LIMIT]}... <{type(value).__name__} {len(text)} chars truncated>", True


def _comparison_message(target,expected,actual):
    """Keep small errors unchanged and point to the state path for truncated actual values."""
    expected_text,_=_error_text(expected)
    actual_text,truncated=_error_text(actual)
    message=f"{target} expected {expected_text}, got {actual_text}"
    if truncated:
        message+=f"; value truncated, read full state at {target!r}"
    return message


def _resolve_state(snapshot,target):
    try:
        return _state_value(snapshot,target)
    except (KeyError,IndexError,TypeError,AttributeError) as error:
        raise ValueError(f"Unknown state path {target!r}: {error}") from error


def _alias(value):
    if not isinstance(value,str) or not value.strip():
        raise ValueError("Expected nonempty string alias")
    return value


def _exercise_memory(app,exercise_name):
    memories=getattr(app,"_corig_exercise_aliases",None)
    if not isinstance(memories,dict):
        memories={}
        setattr(app,"_corig_exercise_aliases",memories)
    return memories.setdefault(exercise_name,{})


def _numeric(value,label):
    if isinstance(value,bool) or not isinstance(value,(int,float)) or not math.isfinite(value):
        text,truncated=_error_text(value)
        message=f"Expected {label} finite number (not bool), got {text}"
        if truncated:
            message+="; value truncated, read full value"
        raise ValueError(message)
    return value


def _relative_step(app,exercise_name,action,target,values,snapshot):
    """Remember a public-state baseline and compare later state to it.

    delta tolerates binary floating-point rounding (rel_tol/abs_tol 1e-9), e.g. 0.3-0.1 == 0.2.
    """
    if action=="remember" and len(values)!=1:
        raise ValueError("Expected remember <state> <alias>")
    if action=="delta" and len(values)!=2:
        raise ValueError("Expected delta <state> <alias> <expected_number>")
    if action in ("same","changed") and len(values)!=1:
        raise ValueError(f"Expected {action} <state> <alias>")
    alias=_alias(values[0])
    if action=="remember":
        _exercise_memory(app,exercise_name)[alias]=copy.deepcopy(_resolve_state(snapshot,target))
        return
    memory=_exercise_memory(app,exercise_name)
    if alias not in memory:
        raise ValueError(f"Unknown alias {alias!r}")
    baseline=memory[alias]
    actual=_resolve_state(snapshot,target)
    if action=="delta":
        expected=_numeric(values[1],"delta")
        baseline=_numeric(baseline,f"alias {alias!r}")
        actual=_numeric(actual,f"state {target!r}")
        difference=actual-baseline
        if not math.isclose(difference,expected,rel_tol=DELTA_REL_TOL,abs_tol=DELTA_ABS_TOL):
            raise ValueError(f"{target} delta from alias {alias!r} expected {_error_text(expected)[0]}, got {_error_text(difference)[0]} (baseline {_error_text(baseline)[0]})")
        return
    if action=="same":
        if actual!=baseline:
            raise ValueError(_comparison_message(target,baseline,actual))
        return
    if actual==baseline:
        text,truncated=_error_text(actual)
        message=f"{target} expected change from alias {alias!r}, got {text}"
        if truncated:
            message+=f"; value truncated, read full state at {target!r}"
        raise ValueError(message)


def _wait_timeout(value,action):
    if type(value) is not int or not 0<value<=30000:
        raise ValueError(f"Expected {action} timeout 1..30000 ms")
    return value


def _wait_or_fail(index,step,pending_steps,wait_deadlines,timeout,message):
    deadline=wait_deadlines.setdefault(index,time.monotonic()+timeout/1000)
    if time.monotonic()<deadline:
        pending_steps.insert(0,(index,step))
        return dict(waiting=True)
    wait_deadlines.pop(index,None)
    raise ValueError(f"Exercise step {index}: {message}")


def _state_step(index,step,action,target,values,snapshot,wait_deadlines,pending_steps):
    if action=="state":
        if len(values)!=1:
            raise ValueError(f"Exercise step {index}: expected state <target> <expected>")
        expected=values[0]
    else:
        if len(values) not in (1,2):
            raise ValueError(f"Exercise step {index}: expected wait_state <target> <expected> [timeout_ms]")
        expected=values[0]
        timeout=_wait_timeout(values[1],action) if len(values)==2 else WAIT_DEFAULT_MS
    actual=_state_value(snapshot,target)
    if actual==expected:
        if action=="wait_state":wait_deadlines.pop(index,None)
        return None
    message=_comparison_message(target,expected,actual)
    if action=="state":
        raise ValueError(f"Exercise step {index}: {message}")
    return _wait_or_fail(index,step,pending_steps,wait_deadlines,timeout,message)


def _control_target(target):
    if not isinstance(target,str) or not target.strip():
        raise ValueError("Expected nonempty control name")
    return target


def _boolean(value,label):
    if type(value) is not bool:
        raise ValueError(f"Expected {label} boolean true or false")
    return value


def _style_rule(values):
    if len(values)!=2:
        raise ValueError("Expected style <name> <property> <expected>")
    prop,expected=values
    if prop not in STYLE_PROPERTIES:
        raise ValueError("Unknown style property: "+str(prop))
    if not isinstance(expected,str) or not expected:
        raise ValueError("Expected computed style string")
    return prop,expected


def _assertion_arguments(action,values):
    if action in CONTROL_STATES:
        if len(values)>1:
            raise ValueError(f"Expected {action} <name> [true|false]")
        return True if not values else _boolean(values[0],action)
    if action=="value":
        if len(values)!=1:
            raise ValueError("Expected value <name> <expected>")
        return values[0]
    return _style_rule(values)


def _control_matches(dispatch,target):
    rows=dispatch(dict(op="ui",action="tree"))["controls"]
    return [row for row in rows if row.get("id")==target]


def _check_control(dispatch,action,target,expected):
    if isinstance(target,str) and target.startswith(COMPOSITE_PREFIX):
        model=dispatch(dict(op="ui",action="tree"))
        row=_composite_target(model,target)
        if action in ("visible","hidden"):
            shown=bool(row.get("visible"))
            actual=shown if action=="visible" else not shown
            return actual==expected,actual
        if action in ("locked","enabled"):
            locked=not bool(row.get("available"))
            actual=locked if action=="locked" else not locked
            return actual==expected,actual
        if action=="value":
            actual=_composite_value(row)
            return str(actual)==str(expected),actual
        return False,"composite target does not expose computed style "+str(expected[0])
    matches=_control_matches(dispatch,target)
    if action in ("visible","hidden"):
        if len(matches)>1:
            return False,"multiple controls"
        visible=len(matches)==1
        actual=visible if action=="visible" else not visible
        return actual==expected, actual
    if len(matches)!=1:
        return False,"missing" if not matches else "multiple controls"
    row=matches[0]
    if action in ("locked","enabled"):
        locked=bool(row.get("locked"))
        actual=locked if action=="locked" else not locked
        return actual==expected, actual
    if action=="value":
        actual=row.get("value")
        return str(actual)==str(expected), actual
    prop,wanted=expected
    style=row.get("computed_style")
    if not isinstance(style,dict) or prop not in style:
        return False,"missing computed style "+prop
    actual=style.get(prop)
    return str(actual)==wanted, actual


def _display_expected(action,expected):
    if action=="style":return f"{expected[0]}={expected[1]!r}"
    return _error_text(expected)[0]


def _assert_control(index,action,target,values,dispatch):
    _control_target(target)
    expected=_assertion_arguments(action,values)
    ok,actual=_check_control(dispatch,action,target,expected)
    if not ok:
        wanted=_display_expected(action,expected)
        actual_text,truncated=_error_text(actual)
        message=f"Exercise step {index}: expected {action} {target} {wanted}, got {actual_text}"
        if truncated:
            message+=f"; value truncated, read full control at {target!r}"
        raise ValueError(message)


def _wait_control_arguments(action,values):
    if action=="wait_value":
        if len(values) not in (1,2):
            raise ValueError("Expected wait_value <name> <expected> [timeout_ms]")
        timeout=_wait_timeout(values[1],action) if len(values)==2 else WAIT_DEFAULT_MS
        return values[0],timeout
    if action=="wait_style":
        if len(values) not in (2,3):
            raise ValueError("Expected wait_style <name> <property> <expected> [timeout_ms]")
        timeout=_wait_timeout(values[2],action) if len(values)==3 else WAIT_DEFAULT_MS
        return _style_rule(values[:2]),timeout
    if len(values)>2:
        raise ValueError(f"Expected {action} <name> [true|false] [timeout_ms]")
    if not values:return True,WAIT_DEFAULT_MS
    if len(values)==1:
        value=values[0]
        if type(value) is bool:return value,WAIT_DEFAULT_MS
        if type(value) is int:return True,_wait_timeout(value,action)
        raise ValueError(f"Expected {action} boolean or timeout milliseconds")
    return _boolean(values[0],action),_wait_timeout(values[1],action)


def _wait_control_step(index,step,action,target,values,dispatch,wait_deadlines,pending_steps):
    _control_target(target)
    base=WAIT_CONTROL_ACTIONS[action]
    expected,timeout=_wait_control_arguments(action,values)
    ok,actual=_check_control(dispatch,base,target,expected)
    if ok:
        wait_deadlines.pop(index,None)
        return None
    message=f"{target} expected {_display_expected(base,expected)}, got {actual!r}"
    return _wait_or_fail(index,step,pending_steps,wait_deadlines,timeout,message)


def interact(station,app,exchange,frame,snapshot,perform,cmd,exercise):
    if station or not app.heading or app.page.name!="controls.html":
        raise ValueError("Requires a Web form. Use runtime.tab for Station.")
    if cmd.get("action") in ("__navigation","__navigate"):
        if os.getenv("CORIG_HIDDEN")!="1" or os.getenv("CORIG_PREVIEW")!="1":
            raise ValueError("Navigation requires a hidden offline review")
        if cmd["action"]=="__navigation":
            return _navigation_inventory(app)
        if "steps" in cmd:
            return _run_navigation_route(app,exchange,frame,snapshot,perform,cmd.get("steps"))
        return _navigate_mode(app,cmd.get("target"),cmd.get("value"))
    return _web_command(app,exchange,frame,snapshot,perform,cmd,exercise)


def _web_command(app,exchange,frame,snapshot,perform,cmd,exercise):
    if cmd.get("size"):
        if os.environ["CORIG_HIDDEN"]!="1":
            raise ValueError("Only hidden windows can be resized")
        width,height = map(int,cmd["size"].split("x"))
        if not (320<=width<=4096 and 200<=height<=2400):
            raise ValueError(f"Requested {width}x{height} CSS px. Hidden viewport supports 320..4096 x 200..2400")
        exchange(f"viewport {width} {height}", "viewport")
    frame(str(app.value()),snapshot(),"dashboard")
    composite_row = composite_action = None
    target = cmd.get("target")
    if (isinstance(target,str) and target.startswith(COMPOSITE_PREFIX)
            and cmd.get("action") in INTERACTIONS):
        tree = _read_web_model(app,exchange,frame,snapshot)
        composite_row = _composite_target(tree,target)
        composite_action = _validate_composite(composite_row,cmd)
    payload = quote(json.dumps(dict(cmd,action="tree") if cmd["action"]=="check" else cmd),safe="")
    report = json.loads(exchange("frame @ui:"+payload,"ui")[3:])
    if report.get("failure"):
        raise ValueError(report["failure"])
    resolved = None
    if composite_row is not None:
        resolved = _composite_resolution(composite_row,composite_action,cmd)
    if "dispatch" in report:
        name,values = report.pop("dispatch")
        perform(name,values,exercise=exercise)
    if composite_row is not None:
        # Report what the same UI model actually says after the action instead
        # of assuming a DOM click changed device or business state.
        confirm = composite_action.get("confirm")
        timeout = 0
        if confirm is not None:
            if not isinstance(confirm,dict) or confirm.get("source","ui-model")!="ui-model":
                raise CompositeTargetError("invalid_model",target,"confirm must describe a ui-model expectation")
            timeout = max(0,min(int(confirm.get("timeout_ms",0)),5000))
        deadline = time.monotonic() + timeout / 1000
        while True:
            after = _read_web_model(app,exchange,frame,snapshot)
            matches = [row for row in _composite_rows(after) if row.get("id")==target]
            after_row = matches[0] if len(matches)==1 else None
            confirmed = None if confirm is None else _confirmation_matches(confirm,composite_row,after_row)
            if confirmed is not False or time.monotonic()>=deadline:
                break
            time.sleep(0.04)
        resolved["confirmation"] = {
            "source": "ui-model",
            "declared": confirm,
            "confirmed": confirmed,
            "after": _composite_observation(after_row) if after_row is not None else None,
        }
        if confirmed is False:
            actual = _lookup_composite(after_row,confirm.get("path","")) if after_row is not None else None
            raise CompositeTargetError("confirmation_failed",target,
                f"expected {confirm.get('path')} {('equals '+repr(confirm['equals'])) if 'equals' in confirm else ''}; actual {actual!r}",
                expected=confirm,actual=None if actual is _MISSING else actual)
        report["ok"] = True
        report["resolved"] = resolved
    if cmd["action"]=="check":
        return dict(ok=not report["issues"],issues=report["issues"],warnings=report.get("warnings",[]),
                    advice=report.get("advice",[]),unverified=report.get("unverified",[]),
                    unverified_reasons=report.get("unverified_reasons",[]),
                    not_active=report.get("not_active",[]),inactive_tabs=report.get("inactive_tabs",[]),
                    panel_states=report.get("panel_states",{}),
                    usability=report.get("usability",{}),
                    panel_diagnostics=report.get("panel_diagnostics",{}),
                    composites=report.get("composites",[]))
    return report


class CompositeTargetError(ValueError):
    """Stable, actionable failure for an unavailable composite subgoal."""

    def __init__(self, code, target, message, **details):
        self.code, self.target, self.details = code, target, details
        suffix = ""
        if details.get("available"):
            suffix = "; available: " + ", ".join(details["available"][:12])
        super().__init__(f"composite.{code}: {target}: {message}{suffix}")


def _read_web_model(app,exchange,frame,snapshot):
    frame(str(app.value()),snapshot(),"dashboard")
    payload = quote(json.dumps(dict(action="tree")),safe="")
    report = json.loads(exchange("frame @ui:"+payload,"ui")[3:])
    if not isinstance(report,dict) or report.get("failure"):
        raise ValueError("UI model unavailable: "+str(report.get("failure") if isinstance(report,dict) else report)[:200])
    return report


def _composite_rows(model):
    rows = model.get("composites",[]) if isinstance(model,dict) else []
    if not isinstance(rows,list):
        raise CompositeTargetError("invalid_model","*","composites must be a list")
    return [row for row in rows if isinstance(row,dict) and isinstance(row.get("id"),str)]


def _composite_target(model,target):
    rows = _composite_rows(model)
    matches = [row for row in rows if row.get("id")==target]
    if len(matches)!=1:
        available = sorted(row["id"] for row in rows)
        code = "unregistered_target" if not matches else "ambiguous_target"
        raise CompositeTargetError(code,target,
            "no registered composite target" if not matches else "more than one DOM target claims this id",
            available=available)
    row = dict(matches[0])
    row.setdefault("available",bool(row.get("visible")) and not bool(row.get("locked")))
    return row


def _composite_actions(row):
    actions = row.get("actions",[])
    if not isinstance(actions,list):
        raise CompositeTargetError("invalid_model",row.get("id","*"),"actions must be a list")
    result = []
    for item in actions:
        action = {"name":item} if isinstance(item,str) else item
        if not isinstance(action,dict) or not isinstance(action.get("name"),str):
            raise CompositeTargetError("invalid_model",row.get("id","*"),"action needs a string name")
        result.append(action)
    return result


def _validate_composite(row,cmd):
    target, name = cmd.get("target",row.get("id")), cmd["action"]
    if not row.get("visible") and not row.get("reachable",False):
        reason = row.get("hidden_reason") or row.get("disabled_reason") or "target is not visible or reachable"
        raise CompositeTargetError("hidden_target",target,reason)
    if not row.get("available"):
        reason = row.get("disabled_reason") or "composite target is unavailable"
        raise CompositeTargetError("disabled_target",target,reason,
                                   disabled_reason=reason)
    actions = _composite_actions(row)
    matches = [action for action in actions if action.get("name")==name]
    if not matches:
        supported = sorted({str(action.get("name")) for action in actions})
        raise CompositeTargetError("unsupported_action",target,
            f"does not support {name}; supported: {', '.join(supported) or 'none'}",
            supported=supported)
    if len(matches)!=1:
        raise CompositeTargetError("ambiguous_action",target,f"more than one {name} action is registered")
    action = matches[0]
    effect = action.get("effect")
    if effect not in ("ui","device"):
        raise CompositeTargetError("invalid_model",target,"action must declare effect ui or device")
    return action


def _composite_value(row):
    if "value" in row and row.get("value") is not None:
        return row.get("value")
    state = row.get("state")
    return state.get("value") if isinstance(state,dict) else None


def _composite_observation(row):
    return {"visible":bool(row.get("visible")),"available":bool(row.get("available")),
            "state":row.get("state"),"value":_composite_value(row),
            "disabled_reason":row.get("disabled_reason","")}


_MISSING = object()


def _lookup_composite(row,path):
    current = row
    if not isinstance(path,str) or not path:
        return _MISSING
    for part in path.split("."):
        if not isinstance(current,dict) or part not in current:
            return _MISSING
        current = current[part]
    return current


def _confirmation_matches(confirm,before,after):
    if after is None:
        return False
    path = confirm.get("path")
    if not isinstance(path,str) or not path:
        raise CompositeTargetError("invalid_model",before.get("id","*"),"confirm.path must be a nonempty string")
    actual = _lookup_composite(after,path)
    if actual is _MISSING:
        return False
    if "equals" in confirm and actual != confirm["equals"]:
        return False
    if "not_equals" in confirm and actual == confirm["not_equals"]:
        return False
    if confirm.get("changed"):
        previous = _lookup_composite(before,path)
        if previous is _MISSING or previous == actual:
            return False
    return any(key in confirm for key in ("equals","not_equals","changed"))


def _composite_resolution(row,action,cmd):
    effect = action["effect"]
    return {"id":row["id"],"component":row.get("component"),"kind":row.get("kind"),
            "owner":row.get("owner"),"slot":row.get("slot"),
            "action":cmd["action"],"operation":action.get("operation",action.get("name")),
            "effect":effect,"ui_only":effect=="ui","confirmed_by":action.get("confirm"),
            "before":_composite_observation(row)}


def _pure_mode_control(control):
    """Only a presentational select/segmented with no change callbacks may be driven."""
    return (type(control).__name__ in ("select","segmented")
            and not getattr(control,"_handlers",None) and not hasattr(control,"_on_change")
            and not hasattr(control,"_read") and hasattr(control,"value")
            and callable(getattr(control,"options",None)))


def _mode_records(view):
    """Describe declared ui.modes groups and the active page selected by each."""
    records=getattr(view,"records",None);conditions=getattr(view,"conditions",None)
    if not isinstance(records,dict) or not isinstance(conditions,dict):return []
    devices=getattr(view,"devices",{}) or {}
    controls={name:control for name,control in devices.items() if _pure_mode_control(control)}
    groups=[]
    for window,rows in records.items():
        if not isinstance(rows,(list,tuple)):continue
        try:parsed=[dict(parse_qsl(row[0])) for row in rows]
        except (TypeError,ValueError,IndexError):continue
        for index,params in enumerate(parsed):
            if params.get("kind")!="modes":continue
            children=[j for j,row in enumerate(parsed)
                      if row.get("parent")==str(index) and row.get("kind")=="mode"]
            keys=[];tests=[]
            for child in children:
                fn=conditions.get((window,child),{}).get("visible")
                defaults=getattr(fn,"__defaults__",None)
                key=defaults[0] if isinstance(defaults,(list,tuple)) and len(defaults)==1 else None
                keys.append(key);tests.append(fn)
            group=dict(id=f"mode:{window}:{index}",window=window,index=index,
                       keys=keys,current=None,driver=None,auto=False,reason=None)
            groups.append(group)
            if not keys:
                group["reason"]="empty_modes";continue
            if any(not isinstance(key,str) or not key for key in keys) or len(set(keys))!=len(keys):
                group["reason"]="unsupported_keys";continue
            try:active=[key for key,fn in zip(keys,tests) if callable(fn) and fn()]
            except Exception:
                group["reason"]="mode_state_error";continue
            if len(active)!=1:
                group["reason"]="no_active_mode";continue
            group["current"]=active[0]
            matches=[]
            for name,control in controls.items():
                try:
                    choices,_captions=control.options()
                    if not set(keys)<=set(map(str,choices)):continue
                    original=control.value;ok=True
                    try:
                        for key in keys:
                            control.value=key
                            if [candidate for candidate,fn in zip(keys,tests) if fn()]!=[key]:
                                ok=False;break
                    except Exception:ok=False
                    finally:control.value=original
                    if ok:
                        try:restored=[key for key,fn in zip(keys,tests) if fn()]
                        except Exception:restored=[]
                        if restored==active:matches.append(name)
                except Exception:
                    continue
            if len(matches)==1:
                group["driver"]=matches[0];group["auto"]=True
            elif len(matches)>1:group["reason"]="ambiguous_mode_control"
            else:group["reason"]="no_pure_mode_control"
    return groups


def _navigation_inventory(app):
    """Return declared modes and safe presentational drivers without acting on the app."""
    groups=_mode_records(getattr(app,"view",None))
    drivers={}
    for group in groups:
        keys=group.get("keys") or []
        if not group["auto"]:continue
        name=group["driver"]
        entry=drivers.get(name)
        if entry is None:
            entry=drivers[name]=dict(id="mode:"+name,control=name,keys=[],current=group["current"],groups=[])
        if entry["current"]!=group["current"]:
            group["auto"]=False;group["reason"]="inconsistent_mode_state";continue
        for key in keys:
            if key not in entry["keys"]:entry["keys"].append(key)
        entry["groups"].append(group["id"])
    return dict(groups=groups,drivers=list(drivers.values()))


def _navigate_mode(app,target,value):
    inventory=_navigation_inventory(app)
    driver=next((row for row in inventory["drivers"] if row["id"]==target),None)
    if driver is None:
        raise ValueError("Unknown or non-navigable mode driver: "+str(target))
    if not isinstance(value,str) or value not in driver["keys"]:
        raise ValueError("Expected declared mode key for "+str(target)+": "+str(value))
    control=getattr(getattr(app,"view",None),"devices",{}).get(driver["control"])
    if not _pure_mode_control(control):
        raise ValueError("Mode driver is not purely presentational: "+driver["control"])
    control.value=value
    return dict(ok=True,driver=driver["id"],value=value,via="presentation_control")


def _run_navigation_route(app,exchange,frame,snapshot,perform,steps):
    """Execute explicitly declared navigation input steps inside a hidden preview."""
    if not isinstance(steps,(list,tuple)) or not steps:
        raise ValueError("Page navigation steps must be a nonempty list")
    for number,step in enumerate(steps,1):
        if not isinstance(step,(list,tuple)) or not 2<=len(step)<=3:
            raise ValueError(f"Page navigation step {number}: expected [action, target] or [action, target, value]")
        action,target=step[:2]
        if not isinstance(action,str) or action not in INTERACTIONS:
            raise ValueError(f"Page navigation step {number}: unsupported navigation action {action!r}")
        if not isinstance(target,str) or not target:
            raise ValueError(f"Page navigation step {number}: expected nonempty control target")
        if len(step)==3:_check_json_value(step[2],"page navigation",number)
        command=dict(op="ui",action=action,target=target,value=step[2] if len(step)==3 else None)
        _web_command(app,exchange,frame,snapshot,perform,command,True)
    return dict(ok=True,steps=len(steps))
