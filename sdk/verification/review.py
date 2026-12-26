"""Traverse visible pages and collect rendered geometry."""
import copy
import hashlib
import json

from .result import render_result, restoration_failure

SIZES = ("960x540","1010x623","1280x720","1440x900","1920x1080")

def configured_scope(o,entry):
    """Respect saved verification settings. Explicit viewport requests always win."""
    import catalog
    from . import traversal
    traversal.configure_review(o,entry)
    saved=catalog.project_settings(entry.parent).get("creation",{})
    o.policy=saved.get("verification","essential")
    o.appearances=[]
    if o.size or o.sizes or o.responsive or o.full:
        return
    if o.policy not in ("essential","standard","delivery","full"):
        raise ValueError("Unknown creation.verification")
    o.responsive=o.policy!="essential"
    if o.policy=="full":
        themes=("dark","light") if saved.get("theme_switch") else (None,)
        languages=list(dict.fromkeys([saved.get("language"),*saved.get("locales",[])]))
        o.appearances=[(t,l if l in ("zh-CN","en-US") else None) for t in themes for l in languages]


def responsive_sizes(o):
    """Check declared bounds and both sides of known breakpoints, then shrink back."""
    # Revisit the narrow viewport after expansion to detect state loss.
    widths=("2560x1440","1024x768","960x540") if o.full else ("960x540","1280x720","1920x1080","2560x1440","1024x768","960x540")
    if getattr(o,"minimum",None):
        widths=(o.minimum,*widths)
    minimum=getattr(o,"minimum","320x240")
    w,h=map(int,minimum.split("x"))
    sides=[f"{n}x{max(h,540)}" for b in getattr(o,"breakpoints",()) for n in (b-1,b+1) if w<=n<=4096]
    usable=[s for s in widths if int(s.split("x")[0])>=w and int(s.split("x")[1])>=h]
    widths=list(dict.fromkeys([*usable[:1],*sides,*usable[1:]]))
    widths.append(getattr(o,"minimum","960x540"))
    return widths


def viewports(o):
    """An explicit matrix overrides project defaults. Narrow revisits remain intentional."""
    profiles=[(o.size,None,None)]
    if getattr(o,"sizes",None):
        profiles=[(size.strip(),None,None) for size in o.sizes.split(",")]
    if getattr(o,"quick",False): profiles=[(o.size or "1010x623",None,None)]
    if getattr(o,"matrix",None) or getattr(o,"full",False):
        profiles=[(s,t,l) for s in SIZES for t in ("dark","light") for l in ("zh-CN","en-US")]
    if getattr(o,"responsive",False):
        widths=responsive_sizes(o)
        for size in widths:
            if profiles[-1][0]!=size:profiles.append((size,None,None))
    # One complete layout pass, then only the configured alternate appearances.
    for theme,language in getattr(o,"appearances",()):
        candidate=(o.size,theme,language)
        if candidate not in profiles:profiles.append(candidate)
    return profiles


def save_gallery(o,results,problems):
    """Create local thumbnails and crops from measured rectangles."""
    # Local crops use browser coordinates, leaving original PNGs untouched.
    crops=[]
    for row in problems:
        width,height=row["size"]
        for issue in row["issues"][:5]:
            at=issue.get("at")
            if not isinstance(at,list) or len(at)!=4: continue
            x,y,_w,_h=at
            if not all(isinstance(v,(int,float)) for v in at): continue
            x=max(0,min(width-280,x-24))
            y=max(0,min(height-136,y-24))
            crops.append(f'<a href="{row["file"]}"><div style="overflow:hidden;width:280px;height:136px;border:2px solid #e59160">'
                f'<img src="{row["file"]}" style="width:{width}px;transform:translate(-{x}px,-{y}px)"></div>{row["file"]}</a>')
    # A local, script-free contact sheet. Only generated file names go into HTML.
    tiles = [f'<a href="{r["file"]}"><img loading="lazy" width="360" src="{r["file"]}"><br>'
             f'{r["file"]} · {r["size"]} · {r["theme"]} · {r["language"]} · {len(r["issues"])} issues</a>'
             for r in results if r.get("file")]
    (o.output/"index.html").write_text('<meta charset="utf-8"><title>CoRig UI</title>'
        '<style>body{background:#13161b;font:14px system-ui}a{display:inline-block;color:#eee;margin:12px}</style>'
        + "".join(crops+tiles),"utf8")
    (o.output/"report.json").write_text(json.dumps(results,ensure_ascii=False,indent=2),"utf8")


def _active_tabs(report):
    active=report.get("active_tabs") if isinstance(report,dict) else None
    if isinstance(active,list) and all(isinstance(item,str) for item in active):return list(active)
    tabs=report.get("tabs") if isinstance(report,dict) else None
    if isinstance(tabs,list):
        return [str(tab.get("id")) for tab in tabs if isinstance(tab,dict) and tab.get("active") and tab.get("id") is not None]
    return []


def view_signature(report):
    """Stable mounted panel/control/tab structure; dynamic labels and paint states are excluded."""
    state_map=report.get("panel_states") if isinstance(report,dict) and isinstance(report.get("panel_states"),dict) else {}
    registered=set();panels=[]
    for name,state in sorted(state_map.items()):
        if not isinstance(name,str) or not isinstance(state,dict):continue
        children=state.get("children");child_ids=set()
        if isinstance(children,dict):entries=[value for key,value in children.items()]
        elif isinstance(children,list):entries=[value for value in children if isinstance(value,dict)]
        else:entries=[]
        for child in entries:
            for key in ("control_id","id"):
                value=child.get(key)
                if isinstance(value,str) and value:
                    child_ids.add(value)
                    if "." not in value:child_ids.add(name+"."+value)
        registered.update(child_ids)
        panels.append((name,tuple(sorted(child_ids))))
    controls=[]
    for row in (report.get("controls") if isinstance(report,dict) else None) or []:
        if isinstance(row,dict) and row.get("id") is not None:
            ident=str(row.get("id"))
            # Only explicitly registered panel children are owned by panels; an arbitrary
            # top-level control that merely starts with "panel." remains page identity.
            if ident in registered:continue
            # Labels carry live values (readouts, tables, localized action text) and responsive
            # overflow can blank them; page identity uses stable control IDs/kinds/navigation only.
            controls.append((ident,str(row.get("kind") or ""),bool(row.get("navigation"))))
    controls.sort()
    tabs=[]
    for row in (report.get("tabs") if isinstance(report,dict) else None) or []:
        if isinstance(row,dict) and row.get("id") is not None:
            tabs.append((str(row.get("id")),bool(row.get("active"))))
    tabs.sort()
    payload=json.dumps({"controls":controls,"tabs":tabs,"active":_active_tabs(report),"panels":panels},ensure_ascii=False,sort_keys=True)
    return hashlib.sha256(payload.encode("utf-8")).hexdigest()


_IDENTITY_FIELDS=("app","pid","hwnd","size","pixel_ratio","theme","language","locale","active_tabs","capture_app")


def record_identity(report):
    """Identity captured from the real primary observation, never from request options alone."""
    capture=report.get("capture") if isinstance(report.get("capture"),dict) else {}
    return dict(app=report.get("app"),pid=report.get("pid"),hwnd=report.get("hwnd"),size=list(report.get("size") or []),
                pixel_ratio=report.get("pixel_ratio"),theme=report.get("theme"),language=report.get("language"),
                locale=report.get("locale"),active_tabs=_active_tabs(report),capture_app=capture.get("app"),
                layout_version=report.get("layout_version") if isinstance(report.get("layout_version"),int) else report.get("layoutVersion") if isinstance(report.get("layoutVersion"),int) else capture.get("layout_version"),
                revision=report.get("revision"),view_signature=view_signature(report))


def _same_number(left,right):
    return isinstance(left,(int,float)) and not isinstance(left,bool) and isinstance(right,(int,float)) and not isinstance(right,bool) and abs(float(left)-float(right))<=1e-6


def _identity_differences(record,shot,name):
    """Compare every observable supplement identity before it may share the primary scope."""
    capture=shot.get("capture") if isinstance(shot.get("capture"),dict) else {}
    actual=dict(app=shot.get("app"),pid=shot.get("pid"),hwnd=shot.get("hwnd"),size=list(shot.get("size") or []),
                pixel_ratio=shot.get("pixel_ratio"),theme=shot.get("theme"),language=shot.get("language"),
                locale=shot.get("locale"),active_tabs=_active_tabs(shot),capture_app=capture.get("app"),
                layout_version=shot.get("layout_version") if isinstance(shot.get("layout_version"),int) else shot.get("layoutVersion") if isinstance(shot.get("layoutVersion"),int) else capture.get("layout_version"),
                revision=shot.get("revision"),
                view_signature=view_signature(shot))
    expected=dict(app=record.get("app") or (record.get("capture") or {}).get("app"),pid=record.get("pid"),hwnd=record.get("hwnd"),
                  size=list(record.get("size") or []),pixel_ratio=record.get("pixel_ratio"),
                  theme=record.get("resolved_theme") if record.get("resolved_theme") is not None else record.get("theme"),
                  language=record.get("resolved_language") if record.get("resolved_language") is not None else record.get("language"),
                  locale=record.get("locale"),active_tabs=list(record.get("active_tabs") or []),
                  capture_app=(record.get("capture") or {}).get("app") if isinstance(record.get("capture"),dict) else None,
                  layout_version=record.get("layout_version"),revision=record.get("revision"),view_signature=record.get("view_signature"))
    differences=[]
    for key in ("app","pid","hwnd","capture_app"):
        if expected.get(key) is None or actual.get(key) is None:
            differences.append(f"{key}:missing ({expected.get(key)!r} vs {actual.get(key)!r})")
        elif expected.get(key)!=actual.get(key):
            differences.append(f"{key}: {expected.get(key)!r} -> {actual.get(key)!r}")
    if not expected["size"] or expected["size"]!=actual["size"]:
        differences.append(f"viewport: {expected['size']!r} -> {actual['size']!r}")
    if not _same_number(expected.get("pixel_ratio"),actual.get("pixel_ratio")):
        differences.append(f"pixel_ratio: {expected.get('pixel_ratio')!r} -> {actual.get('pixel_ratio')!r}")
    for key in ("theme","language","locale"):
        if expected.get(key)!=actual.get(key):
            differences.append(f"{key}: {expected.get(key)!r} -> {actual.get(key)!r}")
    if expected["active_tabs"]!=actual["active_tabs"]:
        differences.append(f"navigation: {expected['active_tabs']!r} -> {actual['active_tabs']!r}")
    if not expected.get("view_signature") or not actual.get("view_signature") or expected.get("view_signature")!=actual.get("view_signature"):
        differences.append("page: mounted panel/control/tab identity changed or missing")
    # Absolute layout_version is a per-observation capture generation (each capture tree
    # settles and increments it), so primary vs supplemental values may legitimately differ.
    # The same supplemental observation must still carry coherent reveal/restore generations.
    actual_layout=actual.get("layout_version")
    reveal=shot.get("review_reveal")
    if isinstance(reveal,dict) and reveal.get("ok") is True and isinstance(reveal.get("exposure"),dict):
        before=reveal["exposure"].get("layout_version_before")
        if isinstance(before,int) and isinstance(actual_layout,int) and before!=actual_layout:
            differences.append(f"layout_version: reveal observed {before!r} but tree reported {actual_layout!r}")
    restore=shot.get("review_restore")
    if isinstance(restore,dict) and restore.get("ok") is True:
        for key in ("layout_version_before","layout_version_after"):
            value=restore.get(key)
            if isinstance(value,int) and isinstance(actual_layout,int) and value!=actual_layout:
                differences.append(f"layout_version: restore {key}={value!r} but tree reported {actual_layout!r}")
    # revision is the presentation frame/paint counter: reactive readouts may advance it
    # between primary and supplement, so it is recorded in observed_identity but not used
    # as stable page identity. capture.revision/observed_revision must equal shot.revision.
    for key in ("scenario","exercise","steps_sha256","pages_sha256","source_sha256","context_sha256","page","business_path"):
        if key in shot and shot.get(key) is not None:
            expected_value=record.get(key)
            actual_value=shot.get(key)
            actual[key]=actual_value;expected[key]=expected_value
            if expected_value!=actual_value:differences.append(f"{key}: {expected_value!r} -> {actual_value!r}")
    return differences,expected,actual


def _paint_failure(shot):
    if shot.get("capture_error"):
        return "capture failed: "+str(shot.get("capture_error"))
    capture=shot.get("capture") if isinstance(shot.get("capture"),dict) else {}
    if not capture:return "capture evidence is missing"
    if capture.get("stable") is not True:return "capture is not stable"
    if capture.get("image_size")!=capture.get("expected_image_size"):return "captured pixels do not match expected viewport"
    if (shot.get("panels") is True or shot.get("panel_states")) and capture.get("witnessed") is not True:
        return "paint witness is missing for the panel surface"
    if not isinstance(shot.get("revision"),int) or capture.get("revision")!=shot.get("revision"):
        return "capture revision does not match the observed view"
    if capture.get("observed_revision") is not None and capture.get("observed_revision")!=shot.get("revision"):
        return "view changed between tree observation and capture"
    capture_layout=capture.get("layout_version")
    shot_layout=shot.get("layout_version") if isinstance(shot.get("layout_version"),int) else shot.get("layoutVersion")
    if isinstance(capture_layout,int) and isinstance(shot_layout,int) and capture_layout!=shot_layout:
        return "capture layout generation does not match the observed view"
    return None


def _panel_paint_failure(panel, observed_layout=None):
    """Panel readiness/paint report must be complete before a child or panel is probed."""
    evidence=panel.get("evidence") if isinstance(panel,dict) else None
    if not isinstance(evidence,dict):evidence=panel if isinstance(panel,dict) else {}
    if evidence.get("ready") is False:return "panel is not ready"
    layout_version=evidence.get("layout_version")
    if isinstance(layout_version,int) and isinstance(observed_layout,int) and layout_version!=observed_layout:
        return "panel paint layout generation does not match observation"
    for flag,label in (("pending","pending work"),("resize_pending","resize"),("paint_pending","paint"),("measure_pending","measurement")):
        if evidence.get(flag) is True:return f"panel {label} is incomplete"
    return None


def _panel_gaps(panel):
    """Child controls owned by this panel; parent access never certifies them."""
    children=panel.get("children") if isinstance(panel,dict) else None
    items=[]
    if isinstance(children,dict):items=[(str(key),value) for key,value in children.items() if isinstance(value,dict)]
    elif isinstance(children,list):
        items=[(str(value.get("control_id") or value.get("id")),value) for value in children
               if isinstance(value,dict) and (value.get("id") or value.get("control_id"))]
    by_id={}
    for ident,value in items:by_id[ident]=value;by_id[str(value.get("id") or ident)]=value
    explicit=panel.get("child_gap_ids") if isinstance(panel,dict) else None
    if isinstance(explicit,list):
        gaps=[]
        for raw in explicit:
            ident=str(raw)
            if ident in by_id:gaps.append((ident,by_id[ident]))
        return gaps
    return [(ident,value) for ident,value in items if value.get("coverage")!="probed" and value.get("reason")!="disclosure_collapsed"]


def supplement_panels(record,results,output,app,request):
    """Capture reached panels with fresh identity/paint evidence. Keep the primary observation intact.

    Returns structured probe errors; never inherits primary page/window identity for a changed view.
    """
    probe_errors=[]
    page=record.get("page") if isinstance(record.get("page"),dict) else {}
    page_id=str(page.get("id") or "main")
    def error_for(name,phase,reason,detail,**extra):
        entry=dict(id=page_id,page=page_id,phase=phase,detail=f"{reason}: {name}: {detail}",
                   scope=dict(size=record.get("size"),theme=record.get("resolved_theme"),language=record.get("resolved_language"),page=page_id),
                   untrusted=True,supplement=name,reason=reason)
        entry.update(extra)
        return entry
    states=record.get("panel_states") if isinstance(record.get("panel_states"),dict) else {}
    for name,state in states.items():
        if not isinstance(name,str) or not isinstance(state,dict) or state.get("via") not in ("scroll","workspace_region"):continue
        try:
            shot=request(app,op="observe",output=True,review_target=name)
        except Exception as error:
            message=str(error)
            phase="restore" if "restore" in message.casefold() or "reveal" in message.casefold() else "restore"
            probe_errors.append(error_for(name,phase,"supplement_probe_failed",message))
            break
        if not isinstance(shot,dict):
            probe_errors.append(error_for(name,"inspect","invalid_supplement","supplement observation is not an object"))
            continue
        actual_capture=copy.deepcopy(shot.get("capture")) if isinstance(shot.get("capture"),dict) else None
        if actual_capture is None and isinstance(shot.get("png"),(bytes,bytearray)):
            # Keep whatever real observation exists even when paint identity is incomplete.
            pass
        differences,expected,actual=_identity_differences(record,shot,name)
        restore_info=shot.get("review_restore") if isinstance(shot.get("review_restore"),dict) else {}
        review_error=restore_info.get("error") or restore_info.get("code") if restore_info.get("ok") is False else None
        rejected=restore_info.get("ok") is False and str(review_error) in ("review_target_rejected","review_in_progress")
        restore_failed=restore_info.get("ok") is False and not rejected
        restore_reason=str(review_error or restore_info.get("detail") or "supplement restoration failed") if restore_failed else None
        if shot.get("shows") or shot.get("activations"):
            probe_errors.append(error_for(name,"restore","unexpected_visible_window","supplement observation show/activation events are non-zero"))
            break
        path=None
        if isinstance(shot.get("png"),(bytes,bytearray)):
            path=output/f"{len(results):03d}.png"
            path.write_bytes(shot["png"])
        actual_states=shot.get("panel_states") if isinstance(shot.get("panel_states"),dict) else {}
        observed_panel=copy.deepcopy(actual_states.get(name)) if isinstance(actual_states.get(name),dict) else {}
        shot_reasons=[copy.deepcopy(item) for item in (shot.get("unverified_reasons") or [])
                      if isinstance(item,dict) and isinstance(item.get("panel"),str)
                      and (item["panel"]==name or item["panel"].startswith(name+"."))]
        shot_unverified={item for item in (shot.get("unverified") or []) if isinstance(item,str)}
        panel=copy.deepcopy(observed_panel)
        child_gaps=_panel_gaps(observed_panel)
        paint_problem=_paint_failure(shot)
        panel_paint_problem=_panel_paint_failure(observed_panel,actual.get("layout_version"))
        covered=False
        reasons=list(shot_reasons)
        if differences:
            reasons.append(dict(panel=name,reason="identity_mismatch",detail="; ".join(differences)))
        if rejected:
            reasons.append(dict(panel=name,reason="review_target_rejected",detail=str(restore_info.get("detail") or review_error)))
        if restore_failed:
            reasons.append(dict(panel=name,reason="restore_failed",detail=restore_reason or "supplement restoration failed"))
        if paint_problem:
            reasons.append(dict(panel=name,reason="paint_incomplete",detail=paint_problem))
        if panel_paint_problem:
            reasons.append(dict(panel=name,reason="paint_incomplete",detail=panel_paint_problem))
        if not observed_panel:
            reasons.append(dict(panel=name,reason="not_probed",detail="supplement response did not report the requested panel state"))
        elif observed_panel.get("coverage")!="probed":
            if not any(reason.get("panel")==name for reason in reasons):
                reasons.append(dict(panel=name,reason="state_changed",detail=f"requested panel observed with coverage {observed_panel.get('coverage')!r} visibility {observed_panel.get('visibility')!r}"))
        if child_gaps:
            controls_with_reasons={reason.get("control") for reason in reasons if reason.get("control")}
            for child,child_state in child_gaps:
                if child not in controls_with_reasons and not any(reason.get("panel")==child for reason in reasons):
                    reasons.append(dict(panel=name,control=child,reason=str(child_state.get("reason") or "child_unverified"),
                                        detail=str(child_state.get("detail") or f"owned control {child} is not probed in the supplemental view")))
        if not differences and not restore_failed and not paint_problem and not panel_paint_problem and observed_panel.get("coverage")=="probed" and observed_panel.get("operable") is not False and observed_panel.get("visibility") not in ("hidden","inactive_tab","not_covered") and name not in shot_unverified and not reasons and not child_gaps:
            covered=True
        if not covered:
            panel=dict(panel,coverage="unverified" if panel.get("coverage")=="probed" else panel.get("coverage") or "unverified")
            if not any(reason.get("panel")==name for reason in reasons):
                reasons.append(dict(panel=name,reason="not_probed",detail="supplemental view lacks a probed target with a complete paint witness"))
        row=dict(observed_identity=dict(actual=actual,expected=expected,differences=differences),
                 observed_panel_state=observed_panel,observed_unverified_reasons=copy.deepcopy(shot.get("unverified_reasons") or []),
                 observed_unverified=list(shot.get("unverified") or []),identity_verified=not differences,
                 size=list(shot.get("size") or []),theme=shot.get("theme"),resolved_theme=shot.get("theme"),
                 language=shot.get("language"),resolved_language=shot.get("language"),locale=shot.get("locale"),
                 pixel_ratio=shot.get("pixel_ratio"),revision=shot.get("revision"),
                 layout_version=actual["layout_version"],
                 active_tabs=_active_tabs(shot),app=shot.get("app"),pid=shot.get("pid"),hwnd=shot.get("hwnd"),
                 view_signature=view_signature(shot),capture=actual_capture,
                 panel_states={name:panel},supplement=name,
                 unverified=[] if covered else [name],unverified_reasons=[] if covered else reasons,
                 warnings=copy.deepcopy(shot.get("warnings") or []),advice=copy.deepcopy(shot.get("advice") or []),
                 issues=copy.deepcopy(shot.get("issues") or []))
        if path is not None:row["file"]=path.name
        if not differences:
            # Only a fully verified same-instance/same-route view may carry the primary session context.
            row["requested_size"]=record.get("requested_size")
            row["tabs"]=copy.deepcopy(record.get("tabs") or [])
            row["tab_labels"]=copy.deepcopy(record.get("tab_labels") or [])
            row["page"]=copy.deepcopy(record.get("page"))
            row["business_path"]=copy.deepcopy(record.get("business_path"))
            for field in ("source_sha256","context_sha256","scenario","exercise","steps_sha256","pages_sha256"):
                if field in record:row[field]=copy.deepcopy(record.get(field))
        else:
            row["requested_size"]=(actual_capture or {}).get("requested_size")
            row["tabs"]=_active_tabs(shot)
            row["tab_labels"]=[str(tab.get("label")) for tab in shot.get("tabs",[]) if isinstance(tab,dict) and tab.get("active")]
            row["page"]=dict(id=f"supplement:{name}:unverified",kind="unknown",label=name,via="supplement",parent=None)
            row["business_path"]=["__supplement_identity_unverified__",name]
            row["source_sha256"]=None;row["context_sha256"]=None;row["scenario"]=None;row["exercise"]=None
        for field in ("usability","panel_diagnostics"):
            if field in shot:row[field]=copy.deepcopy(shot[field])
        results.append(row)
        if restore_failed:
            probe_errors.append(error_for(name,"restore","restore_failed",restore_reason or "supplement restoration failed",
                                          observed_identity=dict(actual=actual,expected=expected,differences=differences)))
            break
        if differences:
            probe_errors.append(error_for(name,"inspect","identity_mismatch","; ".join(differences),
                                          observed_identity=dict(actual=actual,expected=expected,differences=differences)))
            break
        if restoration_failure(shot):
            probe_errors.append(error_for(name,"restore","restore_failed",restoration_failure(shot)))
            break
    return probe_errors


def review(o,app,request):
    """Review a private hidden instance. Walk reachable pages without clicking business actions."""
    if getattr(o,"pages",None) is not None or getattr(o,"page_request",None) is not None:
        from .traversal import parse_selector, review_pages
        if getattr(o,"page_request",None) is None:o.page_request=parse_selector(getattr(o,"pages",None))
        return review_pages(o,app,request)
    if o.output:
        o.output.mkdir(parents=True,exist_ok=False)
    results=[];errors=[];broken=[None]
    profiles=viewports(o)
    for size,theme,language in profiles:
        if broken[0] is not None:break
        if theme:
            request(app,op="theme",theme=theme)
        if language:
            request(app,op="language",language=language)
        def note(page,phase,error,untrusted=False):
            entry=dict(id=page,page=page,phase=phase,detail=str(error),
                       scope=dict(size=size,theme=theme,language=language,page=page),untrusted=bool(untrusted))
            errors.append(entry)
            if untrusted and broken[0] is None:broken[0]=entry
            return entry
        def walk(route):
            page_id="tab:"+route[-1] if route else "main"
            try:
                report=request(app,op="observe",review_panels=True,output=bool(o.output),size=size if not route else None)
            except Exception as error:
                note(page_id,"inspect",error,untrusted=True)
                return
            record=dict(requested_size=size,revision=report['revision'],size=report["size"],theme=theme,language=language,locale=report.get("locale"),
                        resolved_theme=report.get("theme"),resolved_language=report.get("language"),pixel_ratio=report.get("pixel_ratio"),
                        tabs=list(route),tab_labels=[t["label"] for t in report["tabs"] if t["active"]],layout_version=report.get("layoutVersion"),issues=report["issues"],advice=report.get("advice",[]))
            record["warnings"]=report.get("warnings",[])
            if "usability" in report:record["usability"]=report["usability"]
            if "panel_diagnostics" in report:record["panel_diagnostics"]=report["panel_diagnostics"]
            record["unverified"]=report.get("unverified",[])
            record["unverified_reasons"]=report.get("unverified_reasons",[])
            record["not_active"]=report.get("not_active",[])
            record["inactive_tabs"]=report.get("inactive_tabs",[])
            active=report.get("active_tabs")
            record["active_tabs"]=list(active) if isinstance(active,list) else [t["id"] for t in report.get("tabs",[]) if t.get("active")]
            record["panel_states"]=report.get("panel_states",{})
            record["capture"]=report.get("capture")
            identity=record_identity(report)
            record.update(app=identity["app"],pid=identity["pid"],hwnd=identity["hwnd"],
                          view_signature=identity["view_signature"],active_tabs=identity["active_tabs"] or record["active_tabs"],
                          layout_version=identity["layout_version"])
            record["page"]=dict(id=page_id,kind="tab" if route else "root",label=route[-1] if route else "main",via="builtin",parent="tab:"+route[-2] if len(route)>1 else "main" if route else None)
            record["business_path"]=["main"]+["tab:"+item for item in route]
            record["scenario"]=getattr(o,"scenario",None)
            record["exercise"]=getattr(o,"exercise",None)
            record["steps_sha256"]=getattr(o,"steps_sha256",None)
            record["pages_sha256"]=getattr(o,"page_declarations_sha256",None)
            if o.output:
                path=o.output/f"{len(results):03d}.png"
                pic=report
                if pic["shows"] or pic["activations"]:
                    raise ValueError("Unexpected visible window")
                path.write_bytes(pic["png"])
                record["file"]=path.name
            results.append(record)
            if o.output and not restoration_failure(report):
                probe_errors=supplement_panels(record,results,o.output,app,request)
                for item in probe_errors:
                    errors.append(item)
                    if item.get("untrusted") and broken[0] is None:broken[0]=item
                if probe_errors:return
            failure=restoration_failure(report)
            if failure:
                note(page_id,"restore",failure,untrusted=True)
                return
            if not (o.all_pages or (o.action=="review" and not o.quick)):
                return
            for tab in report["tabs"]:
                if broken[0] is not None:return
                group=tab["id"].split(".")[0]
                if tab["active"] or any(r.split(".")[0]==group for r in route):
                    continue
                current=next(t["id"] for t in report["tabs"] if t["active"] and t["id"].split(".")[0]==group)
                child="tab:"+tab["id"]
                try:
                    request(app,op="ui",action="select",target=tab["id"])
                except Exception as error:
                    note(child,"enter",error);continue
                try:
                    walk([*route,tab["id"]])
                finally:
                    if broken[0] is None:
                        try:
                            request(app,op="ui",action="select",target=current)
                        except Exception as error:
                            note(child,"exit",error,untrusted=True)
        walk([])
    problems=[r for r in results if r["issues"]]
    if o.output:
        save_gallery(o,results,problems)
    failures=list(problems)+[dict(page=e["id"],phase=e["phase"],error=f"{e['id']}: {e['phase']}: {e['detail']}") for e in errors]
    from .result import fill_later_probes
    import copy
    summary=render_result(fill_later_probes(copy.deepcopy(results)),failures,o.output)
    summary["errors"]=errors
    summary["errors_count"]=len(errors)
    summary["state_trusted"]=broken[0] is None
    return summary
