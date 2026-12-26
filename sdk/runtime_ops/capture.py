"""Capture the current surface and verify paint independently of business operations."""
from hashlib import sha256
import json
import os
from struct import unpack
import time
from urllib.parse import quote

CAPTURE_ATTEMPTS = 3


class _TransientCaptureError(ValueError):
    """A fresh capture may resolve an unconfirmed compositor/paint transition."""


def confirm_surface(exchange,prefix):
    """Wait for actual child pixels. Never replay a command or retain a marked image."""
    def mark(show):
        payload=quote(json.dumps(dict(action="witness",show=show)),safe="")
        result=json.loads(exchange(prefix+"frame @ui:"+payload,"ui")[3:])
        if result.get("failure"):
            raise ValueError(result["failure"])
        return result
    try:
        result=mark(True)
        points=result.get("points",[])
        if not points:return result
        command="capture 0 0 0 0 0 0 "+" ".join(map(str,points))
        for _ in range(4):
            if exchange(prefix+command,"probe")=="probe ready":return result
            time.sleep(.04)
        raise _TransientCaptureError("Incomplete frame after resize")
    finally:
        mark(False)


def validate_image(data,jpeg,full_view):
    """Guard against missing or stale surfaces independently of the page model."""
    if jpeg and not (data.startswith(b"\xff\xd8") and data.endswith(b"\xff\xd9")):
        raise _TransientCaptureError("Incomplete JPEG capture")
    if not jpeg:
        if len(data)<24 or data[:8]!=b"\x89PNG\r\n\x1a\n" or b"IEND" not in data[-12:]:
            raise _TransientCaptureError("Incomplete capture")
        actual=unpack(">II",data[16:24])
        if full_view:
            expected=[round(n*full_view["pixel_ratio"]) for n in full_view["size"]]
            if any(abs(a-b)>1 for a,b in zip(actual,expected)):
                raise _TransientCaptureError(f"Surface size mismatch: {actual} vs {expected}")
        return actual
    return None


def _coverage_view(observed,witness=None):
    """Build one attempt's coverage from only its current observation and witness."""
    names=set(observed.get("unverified",[]) if isinstance(observed,dict) else [])
    sources=[observed.get("unverified_reasons",[]) if isinstance(observed,dict) else []]
    if witness:
        names.update(witness.get("unverified",[]) or [])
        sources.append(witness.get("unverified_reasons",[]) or [])
    merged=[];seen=set()
    for source in sources:
        for item in source or ():
            if not isinstance(item,dict):continue
            key=(item.get("panel"),item.get("reason"),item.get("detail"))
            if key in seen:continue
            seen.add(key);merged.append(dict(item))
    return sorted(names),merged


def _set_coverage(info,names,reasons):
    """Replace coverage fields with the accepted attempt; never retain stale attempts."""
    if names:
        info["unverified"]=names
        info["coverage"]="partial"
    else:
        info.pop("unverified",None)
        info.pop("coverage",None)
    if reasons:
        info["unverified_reasons"]=reasons
    else:
        info.pop("unverified_reasons",None)


def _refresh_observation(dispatch,exchange,prefix,cmd,observed,info):
    """Refresh only drawing/observation state (never business actions) before a recapture."""
    view=info.get("view") or "dashboard"
    hidden=os.getenv("CORIG_HIDDEN")=="1"
    if view=="dashboard":
        request=dict(op="ui",action="tree",capture=True,include_hidden=True,probe=False)
        size=cmd.get("size")
        if size:
            request["size"]=size
        elif hidden and isinstance(observed,dict) and observed.get("size"):
            w,h=observed["size"]
            request["size"]=f"{round(w)}x{round(h)}"
        return dispatch(request)
    payload=quote(json.dumps(dict(action="settle")),safe="")
    settled=json.loads(exchange(prefix+"frame @ui:"+payload,"ui")[3:])
    if settled.get("failure"):raise ValueError(settled["failure"])
    merged=dict(observed or {})
    merged.update(settled)
    return merged


def capture(dispatch,revision,station,exchange,metrics,controls,cmd,observed,info,prefix,started):
    if cmd.get("size") and cmd.get("view")!="dashboard":
        raise ValueError("Resize the dashboard only")
    if cmd.get("size") and observed is None:
        observed=dispatch(dict(op="ui",action="tree",size=cmd["size"],probe=False))
    if controls:
        if (observed is None or not observed.get("layoutVersion")):
            previous=observed or {}
            payload=quote(json.dumps(dict(action="settle")),safe="")
            settled=json.loads(exchange(prefix+"frame @ui:"+payload,"ui")[3:])
            if settled.get("failure"):raise ValueError(settled["failure"])
            observed={**previous,**settled}
        if not observed.get("layoutVersion"):
            raise ValueError(observed.get("failure","Missing frame acknowledgement"))
        info["layoutVersion"]=observed["layoutVersion"]
    current_revision=revision()
    painted=time.perf_counter()
    mode=cmd.get("mode","full")
    if mode=="after" and cmd.get("after") is None:
        raise ValueError("Supply --after revision")
    if cmd.get("after") is not None and current_revision<cmd["after"]:
        raise ValueError("Requested revision is not ready")
    jpeg=cmd.get("format")=="jpeg"
    width=cmd.get("width")
    if width is None:width=960 if mode=="preview" else 0
    if not 0<=width<=8192:raise ValueError("Invalid width")
    attempts=0
    retries=[]
    witnessed=False
    actual_size=None
    full_expected=None
    while True:
        attempts+=1
        attempt_names,attempt_reasons=([],[])
        try:
            if controls and isinstance(observed,dict) and isinstance(observed.get("revision"),int) and observed["revision"]!=revision():
                raise _TransientCaptureError("Observation revision changed before capture")
            witnessed=False
            if controls and observed.get("panels") and os.getenv("CORIG_HIDDEN")=="1":
                witnessed=True
                witness=confirm_surface(exchange,prefix)
                attempt_names,attempt_reasons=_coverage_view(observed,witness)
            if controls:
                if not witnessed:attempt_names,attempt_reasons=_coverage_view(observed)
                info["layoutVersion"]=observed["layoutVersion"]
            box=[0]*4
            if cmd.get("region") or mode=="region":
                matches=[row for row in (observed or {}).get("controls",[]) if row["id"]==cmd.get("region") and row.get("rect")]
                if len(matches)!=1:raise ValueError("Expected one visible region")
                box=[round(n*observed["pixel_ratio"]) for n in matches[0]["rect"]]
                if min(box)<0:raise ValueError("Region beyond viewport")
            if station and (width or jpeg or any(box)):raise ValueError("Use full PNG for native views")
            command="capture "+" ".join(map(str,[width,*box,int(jpeg)]))
            data=station.capture(cmd["view"]) if station else exchange(prefix+command,"png")
            full_view=observed if controls and not width and not any(box) else None
            actual_size=validate_image(data,jpeg,full_view)
            post_revision=revision()
            if controls and isinstance(observed,dict) and isinstance(observed.get("revision"),int) and post_revision!=observed["revision"]:
                raise _TransientCaptureError("Frame revision changed during capture")
            current_revision=post_revision
            if full_view:
                full_expected=[round(n*full_view["pixel_ratio"]) for n in full_view["size"]]
            break
        except _TransientCaptureError as error:
            if station or attempts>=CAPTURE_ATTEMPTS:
                if attempts>1:
                    detail=f"{error} (after {attempts} fresh capture attempts)"
                    if retries:detail+="; earlier: "+" | ".join(retries)
                    raise ValueError(detail) from error
                raise
            retries.append(str(error))
            time.sleep(.04*attempts)
            observed=_refresh_observation(dispatch,exchange,prefix,cmd,observed,info)
            if controls:
                if not observed.get("layoutVersion"):
                    raise ValueError(observed.get("failure","Missing frame acknowledgement"))
                info["layoutVersion"]=observed["layoutVersion"]
            current_revision=revision()
    current_revision=revision()
    _set_coverage(info,attempt_names,attempt_reasons)
    info["revision"]=current_revision
    info["stream_frames"]={k:m.get("frames") for k,m in metrics.items()}
    if mode=="changed":
        info["digest"]=sha256(data).hexdigest()
        info["changed"]=info["digest"]!=cmd.get("digest")
    if info.get("changed",True):info["png"]=data
    observed_info=observed if isinstance(observed,dict) else {}
    css_size=observed_info.get("size")
    pixel_ratio=observed_info.get("pixel_ratio")
    window_state={key:info.get(key) for key in ("visible","minimized","shows","activations") if key in info}
    info["capture"]=dict(
        app=info.get("app"),view=info.get("view") or "dashboard",window=window_state,mode=mode,revision=current_revision,
        requested_size=cmd.get("size"),layout_version=info.get("layoutVersion"),css_size=css_size,pixel_ratio=pixel_ratio,
        observed_revision=observed_info.get("revision") if isinstance(observed_info.get("revision"),int) else None,
        image_size=list(actual_size) if actual_size else None,expected_image_size=full_expected,
        attempts=attempts,recovered=retries,witnessed=witnessed,stable=True)
    if cmd.get("timing"):
        info["ms"]=dict(prepare=(painted-started)*1000,capture=(time.perf_counter()-painted)*1000)
