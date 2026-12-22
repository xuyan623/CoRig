"""Capture the current surface and verify paint independently of business operations."""
import json
import os
import time
from urllib.parse import quote


def confirm_surface(exchange,prefix):
    """Wait for actual child pixels. Never replay a command or retain a marked image."""
    def mark(show):
        payload=quote(json.dumps(dict(action="witness",show=show)),safe="")
        result=json.loads(exchange(prefix+"frame @ui:"+payload,"ui")[3:])
        return result
    try:
        result=mark(True)
        points=result["points"]
        if not points:return result["unverified"]
        command="capture 0 0 0 0 0 0 "+" ".join(map(str,points))
        for _ in range(4):
            if exchange(prefix+command,"probe")=="probe ready":return result["unverified"]
        raise ValueError("Incomplete frame after resize")
    finally:
        mark(False)


def validate_image(data,jpeg,full_view):
    """Guard against missing or stale surfaces independently of the page model."""
    if jpeg and not (data.startswith(b"\xff\xd8") and data.endswith(b"\xff\xd9")):
        raise ValueError("Incomplete JPEG capture")
    if not jpeg:
        if data[:8]!=b"\x89PNG\r\n\x1a\n" or b"IEND" not in data[-12:]:
            raise ValueError("Incomplete capture")
        if full_view:
            from struct import unpack
            actual=unpack(">II",data[16:24])
            expected=[round(n*full_view["pixel_ratio"]) for n in full_view["size"]]
            if any(abs(a-b)>1 for a,b in zip(actual,expected)):
                raise ValueError(f"Surface size mismatch: {actual} vs {expected}")


def capture(dispatch,revision,station,exchange,metrics,controls,cmd,observed,info,prefix,started):
    if cmd.get("size") and cmd.get("view")!="dashboard":
        raise ValueError("Resize the dashboard only")
    if cmd.get("size") and observed is None:
        observed=dispatch(dict(op="ui",action="tree",size=cmd["size"]))
    if controls:
        if (observed is None or not observed.get("layoutVersion")):
            previous=observed or {}
            payload=quote(json.dumps(dict(action="settle")),safe="")
            observed=json.loads(exchange(prefix+"frame @ui:"+payload,"ui")[3:])
            observed={**previous,**observed}
        if not observed.get("layoutVersion"):
            raise ValueError(observed.get("failure","Missing frame acknowledgement"))
        info["layoutVersion"]=observed["layoutVersion"]
        if observed.get("panels") and os.getenv("CORIG_HIDDEN")=="1":
            missing=confirm_surface(exchange,prefix)
            if missing:
                info["unverified"]=sorted(set(observed.get("unverified",[])+missing))
                info["coverage"]="partial"
    revision=revision()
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
    validate_image(data,jpeg,observed if controls and not width and not any(box) else None)
    info["revision"]=revision
    info["stream_frames"]={k:m.get("frames") for k,m in metrics.items()}
    if mode=="changed":
        from hashlib import sha256
        info["digest"]=sha256(data).hexdigest()
        info["changed"]=info["digest"]!=cmd.get("digest")
    if info.get("changed",True):info["png"]=data
    if cmd.get("timing"):
        info["ms"]=dict(prepare=(painted-started)*1000,capture=(time.perf_counter()-painted)*1000)
