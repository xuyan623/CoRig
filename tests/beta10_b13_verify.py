"""Beta 10 P0-2 verification coverage, supplemental evidence and failure visibility regressions."""
from pathlib import Path
from argparse import Namespace
import copy
import json
import os
import shutil
import subprocess
import sys
import time
import traceback

ROOT=Path(__file__).resolve().parents[1]
sys.path.insert(0,str(ROOT/"sdk"))
from verification import result as result_mod
from verification import review as review_mod
from verification import evidence as evidence_mod
from runtime_ops import observe as observe_mod

EXE=Path(os.environ.get("CORIG_TEST_EXE",ROOT/"build/host/Release/corig.exe"))
OUT=Path(os.environ.get("CORIG_VERIFY_OUT",ROOT/"build/verification/b10-final-rework/evidence/P0-2/tests"))
BASE=dict(app="app-1",pid=4100,hwnd=99123,size=[960,540],pixel_ratio=1.5,theme="dark",language="zh-CN",
          locale="zh-CN",resolved_theme="dark",resolved_language="zh-CN",revision=4,layout_version=1,
          requested_size="960x540",tabs=[],tab_labels=[],active_tabs=[],scenario="preview",exercise="relative",
          steps_sha256="a"*64,pages_sha256="b"*64,source_sha256="c"*64,context_sha256="d"*64,
          page={"id":"main","kind":"root","label":"main","via":"builtin","parent":None},business_path=["main"],
          issues=[],measurements={"version":1,"items":[]},warnings=[],unverified=[],unverified_reasons=[],not_active=[],inactive_tabs=[],panel_states={})
PAGE_CTRL=[{"id":"root","kind":"root","label":"root","visible":True,"navigation":False}]


def primary(name="chart",chars=None,**extra):
    record=dict(BASE);record.update(**extra)
    record.setdefault("controls",copy.deepcopy(PAGE_CTRL))
    record["panel_states"]=copy.deepcopy((chars or {}).get("panel_states",extra.get("panel_states",{})))
    panel=dict(visibility="offscreen",coverage="probed",operable=True,via="scroll",
               exposure={"via":"scroll","layout_version_before":1},restoration={"ok":True},
               evidence={"ready":True,"witnessed":True,"paint_revision":1,"layout_version":1,
                         "viewport":[900,140],"frame_viewport":[900,140],"resize_pending":False,
                         "paint_pending":False,"measure_pending":False,"pending":False},
               children=[],child_gap_ids=[],child_gaps=[],children_unverified=0,child_gaps_seen=[])
    if name not in record["panel_states"]:record["panel_states"][name]=panel
    record["capture"]=capture_for(record,witnessed=True)
    record["view_signature"]=review_mod.view_signature(record)
    record["app"]=record["app"];record["pid"]=record["pid"];record["hwnd"]=record["hwnd"]
    record.pop("capture_for",None)
    return record


def capture_for(record,*,witnessed=True,stable=True,**over):
    w,h=record["size"];ratio=record["pixel_ratio"];size=[round(w*ratio),round(h*ratio)]
    cap=dict(app=record["app"],view="dashboard",revision=record.get("revision"),layout_version=record.get("layout_version"),
             css_size=list(record["size"]),pixel_ratio=ratio,observed_revision=record.get("revision"),
             image_size=size,expected_image_size=size,attempts=1,witnessed=witnessed,stable=stable,window={})
    cap.update(over);return cap


def panel_state(name="chart",*,coverage="probed",children=None,unverified=False,**over):
    state=dict(owner=name,visibility="visible",coverage=coverage,operable=coverage=="probed",
               evidence={"ready":True,"witnessed":True,"paint_revision":2,"layout_version":2,"viewport":[900,140],
                         "frame_viewport":[900,140],"resize_pending":False,"paint_pending":False,
                         "measure_pending":False,"pending":False},
               ready=True,witnessed=True,paint_revision=2,layout_version=2,viewport=[900,140],frame_viewport=[900,140],
               resize_pending=False,paint_pending=False,measure_pending=False,pending=False,
               children=copy.deepcopy(children or []),child_gap_ids=[],child_gaps=[],children_unverified=0)
    if children is not None:
        gaps=[c["id"] for c in children if c.get("coverage")!="probed" and c.get("reason")!="disclosure_collapsed"]
        state["child_gap_ids"]=gaps;state["children_unverified"]=len(gaps)
        active=[c["id"] for c in children if c.get("coverage")=="unverified" and c.get("reason")!="disclosure_collapsed"]
        state["child_gaps"]=active
        if active:state.update(coverage="unverified",operable=False,reason="child_unverified")
    state.update(over);return state


def child(name,slot="pause",*,coverage="probed",visible=True,reason=None,detail=None,hit=True):
    ident=name+"."+slot
    value=dict(id=ident,control_id=ident,owner=name,visible=visible,visibility="visible" if visible else "hidden",locked=False,
               operable=coverage=="probed",coverage=coverage,painted=True,rect=[10,10,40,30],
               raw=dict(hit=hit,blocked_points=[] if hit else [{"x":30,"y":25,"by":"cover"}],painted=True))
    if reason:value["reason"]=reason;value["detail"]=detail or reason
    return value


def shot_for(record,name="chart",*,panel=None,review_restore=None,review_reveal=None,layout_delta=1,**over):
    shot=dict(app=record["app"],pid=record["pid"],hwnd=record["hwnd"],size=list(record["size"]),
              pixel_ratio=record["pixel_ratio"],theme=record["resolved_theme"],language=record["resolved_language"],
              locale=record["locale"],active_tabs=list(record["active_tabs"]),tabs=[],controls=copy.deepcopy(PAGE_CTRL),
              revision=record["revision"],layout_version=record["layout_version"]+layout_delta,
              layoutVersion=record["layout_version"]+layout_delta,panels=True,shows=0,activations=0,
              issues=[],warnings=[],measurements={"version":1,"items":[]},unverified=[],unverified_reasons=[],
              panel_states={name:panel if panel is not None else panel_state(name)})
    shot["capture"]=capture_for(shot,witnessed=True)
    shot["review_reveal"]=review_reveal or dict(ok=True,target=name,revealed=True,restored=False,pending=True,via="scroll",
                                                exposure={"via":"scroll","layout_version_before":shot["layout_version"]})
    shot["review_restore"]=review_restore or dict(ok=True,target=name,restored=True,phase="restore",layout_version_before=shot["layout_version"],layout_version_after=shot["layout_version"])
    shot["png"]=b"\x89PNG\r\n\x1a\n" + bytes(32)
    shot.update(over);return shot


def supplement_case(record,shot,name="chart"):
    calls=[]
    def request(app,**kw):
        calls.append(kw)
        return copy.deepcopy(shot)
    folder=OUT/"pure-supplement";folder.mkdir(parents=True,exist_ok=True)
    for old in folder.glob("*.png"):old.unlink()
    results=[]
    errors=review_mod.supplement_panels(record,results,folder,"app-object",request)
    return results,errors,calls,folder


def align_panel_structure(record,shot):
    """Test helper: primary real model reports registered panel children like the shot."""
    for name,state in (shot.get("panel_states") or {}).items():
        target=(record.get("panel_states") or {}).get(name)
        if isinstance(target,dict) and isinstance(state,dict):
            target["children"]=copy.deepcopy(state.get("children",[]))
    record["view_signature"]=review_mod.view_signature(record)


LAYER_KEYS=("static","ui","visual","interaction","business","data_export","delivery","hardware")


def assert_compact_overlay(layers):
    """The compact overlay keeps only version/scope flags, request_complete and direct layer states; business_complete is absent."""
    assert set(layers)=={"version","applies_to","project_completion","request_complete",*LAYER_KEYS},layers
    assert "business_complete" not in layers,layers
    assert layers["applies_to"]=="request_scope" and layers["project_completion"]=="not_evaluated" and isinstance(layers["request_complete"],bool),layers
    for key in ("not_applicable","uncovered","failed"):
        assert key not in layers,(key,layers)
    assert all(isinstance(layers[key],str) and layers[key] for key in LAYER_KEYS),layers


def test_coverage_layers():
    sys.path.insert(0,str(ROOT/"sdk"))
    def report(steps=None,stage="render",pages=1,output="proof",verdict="passed",**kw):
        row=dict(verdict=verdict,stage=stage,pages=pages,output=output,steps=steps or [],layers=result_mod.coverage(dict(verdict=verdict,stage=stage,pages=pages,output=output,steps=steps or [])))
        row.update(kw);return row
    ns=Namespace(issues=False,evidence=None,details=True)
    shot=report(steps=[{"step":1,"action":"style"}],pages=1,output="proof")
    s=result_mod.summarize([shot],None,ns)
    layers=s["coverage_layers"]
    assert_compact_overlay(layers)
    assert s["coverage"]=="complete" and s["complete"] is True and s["verdict"]=="passed",s
    assert layers["project_completion"]=="not_evaluated" and layers["applies_to"]=="request_scope",layers
    assert layers["static"]=="verified" and layers["ui"]=="inspected" and layers["visual"]=="captured",layers
    assert layers["interaction"]=="uncovered" and layers["business"]=="uncovered" and layers["data_export"]=="uncovered",layers
    assert layers["delivery"]=="not_applicable" and layers["hardware"]=="uncovered",layers
    assert "business_complete" not in layers and layers["request_complete"] is True and layers["business"]=="uncovered" and layers["delivery"]=="not_applicable",layers
    # A business/file assertion is shown as asserted, not inferred from the screenshot.
    full=report(steps=[{"step":1,"action":"state"},{"step":2,"action":"file"}])
    s2=result_mod.summarize([full],None,ns)
    assert s2["coverage_layers"]["business"]=="asserted" and s2["coverage_layers"]["data_export"]=="asserted",s2["coverage_layers"]
    assert "business_complete" not in s2["coverage_layers"] and s2["coverage_layers"]["request_complete"] is True,s2["coverage_layers"]
    # Mixed weak evidence becomes partial, never promoted to captured/verified.
    weak=report(pages=0,output=None,steps=[],layers=dict(static="verified",business="uncovered",interaction="uncovered",layout="uncovered",visual="uncovered",data="uncovered",delivery="not_applicable",hardware="uncovered"))
    mixed=result_mod.summarize([shot,weak],None,ns)
    assert mixed["coverage_layers"]["visual"]=="partial" and mixed["coverage_layers"]["ui"]=="partial",mixed["coverage_layers"]
    assert_compact_overlay(mixed["coverage_layers"])
    assert mixed["coverage_layers"]["visual"]=="partial" and mixed["coverage_layers"]["ui"]=="partial",mixed["coverage_layers"]
    # Failed static/evidence reports poison the static layer; page issues fail ui.
    bad=dict(verdict="failed",stage="static",pages=0,examples=[dict(error="bad source")],unverified=["static"],unverified_reasons=[],errors=[])
    b=result_mod.summarize([bad],None,Namespace(issues=False,evidence=None,details=True))
    assert b["coverage"]=="partial" and b["complete"] is False and b["coverage_layers"]["static"]=="failed",b
    # Existing public coverage=complete|partial remains intact for callers.
    assert isinstance(s["coverage"],str) and isinstance(mixed["coverage"],str) and mixed["coverage"]=="complete",mixed["coverage"]
    # Summarize must not mutate sealed/cached input rows.
    sealed=copy.deepcopy(shot);sealed["dependencies"]={"x":1};sealed["page_failures"]=[{"file":"000.png"}];sealed["failures"]=[1]
    before=copy.deepcopy(sealed)
    again=result_mod.summarize([sealed],None,ns)
    assert sealed==before,"summarize mutated input reports"
    assert "dependencies" not in again["reports"][0]
    # UI render_result also exposes the compact overlay; screenshots never imply business.
    pages=[dict(size=[960,540],issues=[],measurements={"version":1,"items":[]},warnings=[],unverified=[],unverified_reasons=[],active_tabs=[],inactive_tabs=[],not_active=[],panel_states={})]
    rendered=result_mod.render_result(pages,[],Path("proof"))
    rl=rendered["coverage_layers"]
    assert rendered["verdict"]=="passed" and rendered["coverage"]=="declared",rendered
    assert rl["ui"]=="inspected" and rl["visual"]=="captured" and rl["business"]=="uncovered" and "business_complete" not in rl and rl["request_complete"] is True,rl
    assert rendered["project_completion"]=="not_evaluated" and rl["project_completion"]=="not_evaluated",rl
    # Empty inputs are never a complete/passed proof. Keep the original fail-closed
    # contract (baseline raised StopIteration); explicit ValueError is stable for callers.
    for empty_call in (lambda: result_mod.summarize([],None,ns),
                       lambda: result_mod.render_result([],[],None)):
        try:empty_call()
        except ValueError as error:assert "summarize" in str(error) or "No " in str(error),error
        else:raise AssertionError("empty verification input must not produce passed")
    # render_result with explicit failures still returns a structured failed receipt.
    empty_failed=result_mod.render_result([], [dict(page="main",phase="inspect",error="empty observation")], None)
    assert empty_failed["ok"] is False and empty_failed["verdict"]=="failed" and empty_failed["failed"]==1 and empty_failed.get("complete") is not True,empty_failed
    # Empty retained manifest is rejected by the evidence entry point.
    empty_dir=OUT/"empty-evidence";empty_dir.mkdir(parents=True,exist_ok=True)
    (empty_dir/"manifest.json").write_text("[]","utf8")
    try:evidence_mod.load_evidence(empty_dir,"digest","context")
    except ValueError:pass
    else:raise AssertionError("empty manifest evidence must be rejected")


def test_supplement_positive_and_paint():
    rec=primary("chart");
    assert rec["pid"]==4100 and rec["app"]=="app-1" and rec["hwnd"]==99123
    p=panel_state("chart",children=[child("chart","ok"),child("chart","pause"),child("chart","more"),child("chart","channel-1")])
    shot=shot_for(rec,"chart",panel=p)
    align_panel_structure(rec,shot)
    rows,errors,calls,folder=supplement_case(rec,shot)
    assert errors==[] and len(calls)==1 and len(rows)==1,(errors,calls,rows)
    row=rows[0]
    assert row["identity_verified"] is True and row["supplement"]=="chart" and row["file"]=="000.png",row
    assert row["panel_states"]["chart"]["coverage"]=="probed" and row["unverified"]==[] and row["unverified_reasons"]==[],row
    assert row["page"]==rec["page"] and row["business_path"]==rec["business_path"] and row["source_sha256"]==rec["source_sha256"],row
    assert row["layout_version"]==2 and row["observed_identity"]["actual"]["layout_version"]==2,row["observed_identity"]
    assert (folder/"000.png").read_bytes().startswith(b"\x89PNG"),"supplement screenshot not preserved"
    # Live labels/table text and panel-local children are dynamic view content, not page identity.
    live=shot_for(rec,"chart",panel=p);live["controls"]=[{"id":"root","kind":"root","label":"Live value 17:32:05","navigation":False},
                                                              {"id":"chart.ok","kind":"button","label":"","navigation":False}]
    rows,errors,_,_=supplement_case(rec,live)
    assert errors==[] and rows[0]["identity_verified"] is True and rows[0]["panel_states"]["chart"]["coverage"]=="probed",(errors,rows)
    # Healthy auto-collapsed region may advance absolute layout generation; its own restoration evidence is complete.
    rec2=primary("chart")
    rec2["panel_states"]["chart"].update(visibility="auto_collapsed",via="workspace_region",exposure={"via":"workspace_region","layout_version_before":1})
    region_panel=panel_state("chart",layout_version=3);region_panel["evidence"]["layout_version"]=3
    region=shot_for(rec2,"chart",panel=region_panel,layout_delta=2)
    align_panel_structure(rec2,region)
    region["review_reveal"]["via"]="workspace_region"
    rows,errors,_,_=supplement_case(rec2,region)
    assert not errors and rows[0]["identity_verified"] and rows[0]["panel_states"]["chart"]["coverage"]=="probed",(errors,rows)
    assert rows[0]["layout_version"]==3,rows[0]["layout_version"]
    # Paint incomplete: missing/unstable capture, revision drift, or pending panel evidence -> unverified gap, no pass.
    for label,mutate in [
        ("unstable",lambda s:s["capture"].update(stable=False)),
        ("no-witness",lambda s:s["capture"].update(witnessed=False)),
        ("wrong-pixels",lambda s:s["capture"].update(image_size=[1,1])),
        ("revision-drift",lambda s:s["capture"].update(revision=s["revision"]+1)),
        ("pending",lambda s:s["panel_states"]["chart"]["evidence"].update(pending=True)),
        ("not-ready",lambda s:s["panel_states"]["chart"]["evidence"].update(ready=False)),
    ]:
        rec=primary("chart");rec["unverified"]=["chart"]
        rec["unverified_reasons"]=[dict(panel="chart",reason="offscreen_or_scrolled",detail="not visible")]
        shot=shot_for(rec,"chart",panel=panel_state("chart"));mutate(shot)
        align_panel_structure(rec,shot)
        rows,errors,_,_=supplement_case(rec,shot)
        assert errors==[] and len(rows)==1,(label,errors,rows)
        row=rows[0]
        assert row["panel_states"]["chart"]["coverage"]!="probed",(label,row["panel_states"])
        assert any(item["reason"]=="paint_incomplete" for item in row["unverified_reasons"]),(label,row["unverified_reasons"])
        assert set(row["unverified"])>= {"chart"}
        combined=result_mod.fill_later_probes(copy.deepcopy([rec,row]))
        assert "chart" in combined[0]["unverified"] and combined[0]["unverified_reasons"],(label,combined[0])


def test_supplement_identity_changes_and_errors():
    changes=[
        ("size",lambda s:s.update(size=[1280,720]),lambda r:None),
        ("pixel_ratio",lambda s:s.update(pixel_ratio=1.0),lambda r:None),
        ("theme",lambda s:s.update(theme="light"),lambda r:None),
        ("language",lambda s:s.update(language="en-US"),lambda r:None),
        ("locale",lambda s:s.update(locale="en-US"),lambda r:None),
        ("active_tabs",lambda s:s.update(active_tabs=["0.1"]),lambda r:None),
        ("app",lambda s:s.update(app="other-app"),lambda r:None),
        ("pid",lambda s:s.update(pid=9999),lambda r:None),
        ("hwnd",lambda s:s.update(hwnd=12345),lambda r:None),
        ("capture_app",lambda s:s.update(capture=dict(s["capture"],app="other-app")),lambda r:None),
        ("scenario",lambda s:s.update(scenario="fault"),lambda r:None),
        ("source_version",lambda s:s.update(source_sha256="9"*64),lambda r:None),
        ("view_signature",lambda s:s["controls"].append({"id":"extra.view","kind":"view","label":"extra","visible":True}),lambda r:None),
    ]
    for label,mutate,edit in changes:
        rec=primary("chart");rec["unverified"]=["chart"];rec["unverified_reasons"]=[dict(panel="chart",reason="offscreen_or_scrolled",detail="not visible")]
        before=copy.deepcopy(rec)
        shot=shot_for(rec,"chart",panel=panel_state("chart"));mutate(shot)
        rows,errors,_,_=supplement_case(rec,shot)
        assert len(rows)==1 and errors,(label,errors,rows)
        err=errors[0]
        assert err["untrusted"] is True and err["phase"]=="inspect" and err["reason"]=="identity_mismatch",(label,err)
        assert any(item["reason"]=="identity_mismatch" for item in rows[0]["unverified_reasons"]),(label,rows[0])
        row=rows[0]
        assert row["identity_verified"] is False,(label,row)
        assert row["page"]["id"]!=rec["page"]["id"] and row["business_path"]!=rec["business_path"],(label,row)
        assert row["source_sha256"] is None and row["context_sha256"] is None and row["scenario"] is None and row["exercise"] is None,(label,row)
        assert rec==before,"primary record mutated on mismatch"
        combined=result_mod.fill_later_probes(copy.deepcopy([rec,row]))
        assert combined[0]["unverified"]==["chart"] and combined[0]["unverified_reasons"],(label,combined[0])
        rendered=result_mod.render_result([rec,row],[err],None)
        assert rendered["verdict"]=="failed" and rendered["failed"]==1 and rendered["errors_count"]==1 and rendered["failed_pages"]==0,(label,rendered)
        assert row["observed_identity"]["actual"]["size"]==shot["size"],(label,row["observed_identity"])
    # Restore failure after target reveal: keep actual screenshot/observation, mark error/untrusted, do not clear gap.
    rec=primary("chart");rec["unverified"]=["chart"];rec["unverified_reasons"]=[dict(panel="chart",reason="offscreen_or_scrolled",detail="not visible")]
    restore=dict(ok=False,error="scroll_probe_restore_failed",code="scroll_probe_restore_failed",phase="restore",target="chart",
                 targets=["chart"],region_ok=True,scroll_ok=False,focus_ok=True,layout_ok=False,layout_version_before=2,layout_version_after=3)
    shot=shot_for(rec,"chart",panel=panel_state("chart"),review_restore=restore)
    rows,errors,_,folder=supplement_case(rec,shot)
    assert len(rows)==1 and len(errors)==1 and errors[0]["phase"]=="restore" and errors[0]["untrusted"] is True,errors
    assert errors[0]["reason"]=="restore_failed" and "scroll_probe_restore_failed" in errors[0]["detail"],errors
    assert rows[0]["file"]=="000.png" and (folder/"000.png").exists(),"available observation/screenshot lost on restore failure"
    assert rows[0]["identity_verified"] is True and rows[0]["capture"]["stable"] is True
    assert any(item["reason"]=="restore_failed" for item in rows[0]["unverified_reasons"]) and rows[0]["panel_states"]["chart"]["coverage"]!="probed",rows[0]
    combined=result_mod.fill_later_probes(copy.deepcopy([rec,rows[0]]))
    assert combined[0]["unverified"]==["chart"] and combined[0]["unverified_reasons"],combined[0]
    rendered=result_mod.render_result([rec,rows[0]],[errors[0]],None)
    assert rendered["verdict"]=="failed" and rendered["failed"]==1 and rendered["errors_count"]==1 and rendered["state_trusted"] is False,rendered
    # observe.py: restore failure returns report with real reveal info, failed restore and capture preserved.
    def dispatch(cmd,**kw):
        if cmd.get("action")=="tree" and cmd.get("review_target"):
            return dict(app="a",pid=1,hwnd=2,review_restore=dict(ok=True,target="chart",revealed=True,pending=True),observation="real")
        if cmd.get("action")=="tree" and cmd.get("review_restore"):
            raise RuntimeError("scroll_probe_restore_failed")
        if cmd.get("op")=="capture":
            return dict(capture=dict(witnessed=True,stable=True,revision=2,observed_revision=2,image_size=[10,10],expected_image_size=[10,10]),png=b"PNG")
        raise AssertionError(cmd)
    import os as _os
    old=_os.environ.get("CORIG_HIDDEN");_os.environ["CORIG_HIDDEN"]="1"
    try:
        observed=observe_mod.observe_command(dispatch,dict(op="observe",output=True,review_target="chart"))
    finally:
        if old is None:_os.environ.pop("CORIG_HIDDEN",None)
        else:_os.environ["CORIG_HIDDEN"]=old
    assert observed["observation"]=="real" and observed["png"]==b"PNG",observed
    assert observed["review_reveal"]["ok"] is True and observed["review_restore"]["ok"] is False,observed
    assert "scroll_probe_restore_failed" in observed["review_restore"]["error"],observed["review_restore"]
    # observe.py: capture failure for targeted supplement keeps tree observation and attaches capture_error.
    def dispatch2(cmd,**kw):
        if cmd.get("action")=="tree" and cmd.get("review_target"):
            return dict(app="a",pid=1,hwnd=2,review_restore=dict(ok=True,target="chart",revealed=True,pending=True),observation="real")
        if cmd.get("action")=="tree" and cmd.get("review_restore"):
            return dict(review_restore=dict(ok=True,target="chart",restored=True,phase="restore"))
        if cmd.get("op")=="capture":raise ValueError("Incomplete frame after resize")
        raise AssertionError(cmd)
    old=_os.environ.get("CORIG_HIDDEN");_os.environ["CORIG_HIDDEN"]="1"
    try:
        observed=observe_mod.observe_command(dispatch2,dict(op="observe",output=True,review_target="chart"))
    finally:
        if old is None:_os.environ.pop("CORIG_HIDDEN",None)
        else:_os.environ["CORIG_HIDDEN"]=old
    assert observed["observation"]=="real" and "Incomplete frame" in observed["capture_error"],observed
    assert observed["review_restore"]["ok"] is True,observed["review_restore"]


def test_supplement_state_user_hidden_children():
    # User-hidden panel is never expanded/probed by supplement loop.
    rec=primary("chart");rec["panel_states"]["chart"]=dict(visibility="user_collapsed",raw_visibility="user_collapsed",auto_collapsed=False,
        user_hidden=True,coverage="not_covered",operable=False,reason="hidden",detail="panel is hidden (user_collapsed)")
    rec["unverified"]=["chart"];rec["unverified_reasons"]=[dict(panel="chart",reason="hidden",detail="panel is hidden (user_collapsed)")]
    shot=shot_for(rec,"chart",panel=panel_state("chart"))
    rows,errors,calls,_=supplement_case(rec,shot)
    assert rows==[] and errors==[] and calls==[],(rows,errors,calls)
    assert rec["unverified"]==["chart"] and rec["panel_states"]["chart"]["visibility"]=="user_collapsed",rec
    # Supplemental state changed to hidden / missing: preserve actual reason, do not clear original gap.
    for panel,expected_reason in [
        (dict(owner="chart",visibility="hidden",coverage="not_covered",operable=False,reason="hidden"),
         "hidden"),
    ]:
        rec=primary("chart");rec["unverified"]=["chart"];rec["unverified_reasons"]=[dict(panel="chart",reason="offscreen_or_scrolled",detail="not visible")]
        shot=shot_for(rec,"chart")
        shot["panel_states"]={} if panel is None else {"chart":copy.deepcopy(panel)}
        rows,errors,_,_=supplement_case(rec,shot)
        assert errors==[] and len(rows)==1,(expected_reason,errors)
        row=rows[0];assert row["panel_states"]["chart"]["coverage"]!="probed",row
        assert any(item["panel"]=="chart" for item in row["unverified_reasons"]),(expected_reason,row["unverified_reasons"])
        combined=result_mod.fill_later_probes(copy.deepcopy([rec,row]))
        assert combined[0]["unverified"]==["chart"] and combined[0]["unverified_reasons"],(expected_reason,combined[0])
        assert result_mod.render_result([rec,row],[],None)["verdict"]=="partial",expected_reason
    # A missing mounted panel is a structural identity change, never same-view evidence.
    rec=primary("chart");rec["unverified"]=["chart"];rec["unverified_reasons"]=[dict(panel="chart",reason="offscreen_or_scrolled",detail="not visible")]
    shot=shot_for(rec,"chart");shot["panel_states"]={}
    rows,errors,_,_=supplement_case(rec,shot)
    assert len(rows)==1 and errors and errors[0]["reason"]=="identity_mismatch",(errors,rows)
    assert rows[0]["identity_verified"] is False and result_mod.fill_later_probes(copy.deepcopy([rec,rows[0]]))[0]["unverified"]==["chart"],rows[0]
    # Rejected safe reveal: no probing claimed; remains partial with reason; original gap persists.
    rec=primary("chart");rec["unverified"]=["chart"];rec["unverified_reasons"]=[dict(panel="chart",reason="offscreen_or_scrolled",detail="not visible")]
    shot=shot_for(rec,"chart",panel=panel_state("chart"),review_restore=dict(ok=False,error="review_target_rejected",restored=False,detail="not auto-collapsed or scroll panel"))
    rows,errors,_,_=supplement_case(rec,shot)
    assert errors==[] and rows[0]["panel_states"]["chart"]["coverage"]!="probed",(errors,rows)
    assert any(item["reason"]=="review_target_rejected" for item in rows[0]["unverified_reasons"]),rows[0]["unverified_reasons"]
    # Parent probe does not clear child gaps. Shot has one occluded child and one healthy child.
    rec=primary("chart");rec["unverified"]=["chart"];rec["unverified_reasons"]=[dict(panel="chart",reason="child_unverified",detail="chart.more")]
    kids=[child("chart","pause"),child("chart","more",coverage="unverified",reason="obscured",detail="covered by toolbar",hit=False),child("chart","channel-a",coverage="probed")]
    bad=panel_state("chart",children=kids,coverage="probed")  # even if parent still claims probed, child gap must rule
    shot=shot_for(rec,"chart",panel=bad)
    shot["unverified"]=["chart"];shot["unverified_reasons"]=[dict(panel="chart",control="chart.more",reason="obscured",detail="covered by toolbar")]
    align_panel_structure(rec,shot)
    rows,errors,_,_=supplement_case(rec,shot)
    row=rows[0]
    assert row["panel_states"]["chart"]["coverage"]!="probed" and row["unverified"]==["chart"],row
    assert any(item.get("control")=="chart.more" and item["reason"]=="obscured" for item in row["unverified_reasons"]),row["unverified_reasons"]
    combined=result_mod.fill_later_probes(copy.deepcopy([rec,row]))
    assert combined[0]["unverified"]==["chart"],"parent probe masked child gap"
    # Clipped child is reported by layout as child_gap_ids/control reason even if parent coverage stays probed.
    kids=[child("chart","pause"),child("chart","channel-xxx",coverage="not_covered",reason="clipped",detail="clipped by width")]
    clipped=panel_state("chart",children=kids,coverage="probed")
    shot=shot_for(rec,"chart",panel=clipped);shot["unverified"]=["chart"];shot["unverified_reasons"]=[dict(panel="chart",control="chart.channel-xxx",reason="clipped",detail="clipped by width")]
    align_panel_structure(rec,shot)
    rows,errors,_,_=supplement_case(rec,shot)
    row=rows[0]
    assert row["panel_states"]["chart"]["coverage"]!="probed" and any(i.get("control")=="chart.channel-xxx" and i["reason"]=="clipped" for i in row["unverified_reasons"]),row
    combined=result_mod.fill_later_probes(copy.deepcopy([rec,row]))
    assert combined[0]["unverified"]==["chart"],"parent probed cleared clipped child reason"
    # Collapsed plot menu disclosure is ordinary navigation, not a gap; parent probe stays covered.
    kids=[child("chart","pause"),child("chart","menu-item",coverage="not_covered",reason="disclosure_collapsed",visible=False)]
    disclosure=panel_state("chart",children=kids,coverage="probed")
    recd=primary("chart");shot=shot_for(recd,"chart",panel=disclosure)
    align_panel_structure(recd,shot)
    rows,errors,_,_=supplement_case(recd,shot)
    assert errors==[] and rows[0]["panel_states"]["chart"]["coverage"]=="probed" and not rows[0]["unverified"],rows[0]
    # Later clean same-scope probe with probed parent+children fills; only same scope.
    clean_kids=[child("chart","pause"),child("chart","more"),child("chart","channel-a")]
    clean=primary("chart",panel_states={});clean["panel_states"]["chart"]=panel_state("chart",children=clean_kids)
    clean["unverified"]=[];clean["unverified_reasons"]=[]
    rec["unverified"]=["chart"];rec["unverified_reasons"]=[dict(panel="chart",control="chart.more",reason="obscured",detail="covered")]
    filled=result_mod.fill_later_probes(copy.deepcopy([rec,clean]))
    assert filled[0]["unverified"]==[] and filled[0]["unverified_reasons"]==[],filled[0]
    # Collapsed plot-menu disclosure children are navigation state, not gaps: they must not
    # prevent a fully probed parent from filling an earlier same-scope auto-collapse gap.
    clean_disclosure=[child("chart","pause"),child("chart","more",coverage="not_covered",reason="disclosure_collapsed",visible=False)]
    clean2=primary("chart",panel_states={});clean2["panel_states"]["chart"]=panel_state("chart",children=clean_disclosure,coverage="probed")
    clean2["panel_states"]["chart"]["child_gaps"]=[]
    clean2["unverified"]=[];clean2["unverified_reasons"]=[]
    rec["unverified"]=["chart"];rec["unverified_reasons"]=[dict(panel="chart",reason="viewport_changed",detail="panel reported a stale viewport"),
                                                              dict(panel="chart",control="chart.pause",reason="hidden",detail="child hidden")]
    filled2=result_mod.fill_later_probes(copy.deepcopy([rec,clean2]))
    assert filled2[0]["unverified"]==[] and filled2[0]["unverified_reasons"]==[],filled2[0]
    # A later row with parent probed but child still uncovered must not clear.
    partial_clean=primary("chart",panel_states={});partial_clean["panel_states"]["chart"]=panel_state("chart",children=[child("chart","pause"),child("chart","more",coverage="unverified",reason="unpainted")])
    partial_clean["unverified"]=["chart"];partial_clean["unverified_reasons"]=[dict(panel="chart",control="chart.more",reason="unpainted",detail="no paint")]
    notfilled=result_mod.fill_later_probes(copy.deepcopy([rec,partial_clean]))
    assert notfilled[0]["unverified"]==["chart"] and notfilled[0]["unverified_reasons"],notfilled[0]
    # A row lacking child evidence cannot clear a child-specific gap.
    top_only=primary("chart",panel_states={});top_only["panel_states"]["chart"]=dict(coverage="probed")
    child_gap=copy.deepcopy(rec);child_gap["unverified"]=["chart"];child_gap["unverified_reasons"]=[dict(panel="chart.pause",reason="obscured",detail="child hidden")]
    kept=result_mod.fill_later_probes(copy.deepcopy([child_gap,top_only]))
    assert kept[0]["unverified"]==["chart"] and kept[0]["unverified_reasons"],kept[0]


def test_scope_and_distinct_failures():
    def row(**kw):
        base=dict(BASE);base["panel_states"]={};base.pop("capture",None);base.update(kw);return base
    origin=row(unverified=["chart"],unverified_reasons=[dict(panel="chart",reason="offscreen_or_scrolled",detail="not visible")])
    later=row(panel_states={"chart":dict(coverage="probed")})
    assert result_mod.fill_later_probes(copy.deepcopy([origin,later]))[0]["unverified"]==[]
    for label,change in [
        ("scenario",dict(scenario="fault")),("exercise",dict(exercise="other")),("steps",dict(steps_sha256="e"*64)),
        ("pages",dict(pages_sha256="f"*64)),("source",dict(source_sha256="1"*64)),("context",dict(context_sha256="2"*64)),
        ("instance",dict(app="app-2")),("requested_size",dict(requested_size="1280x720")),("actual_size",dict(size=[1280,720])),
        ("pixel_ratio",dict(pixel_ratio=1.0)),("theme",dict(resolved_theme="light")),("language",dict(resolved_language="en-US")),
        ("locale",dict(locale="en-US")),("business_path",dict(business_path=["main","tab:mode:view:a"],page={"id":"tab:mode:view:a","kind":"tab","label":"a","via":"builtin","parent":"main"})),
        ("tabs_route",dict(tabs=["9.9"])),
    ]:
        changed=row(**change);changed["panel_states"]={"chart":dict(coverage="probed")}
        kept=result_mod.fill_later_probes(copy.deepcopy([origin,changed]))
        assert kept[0]["unverified"]==["chart"] and kept[0]["unverified_reasons"],(label,kept[0])
    # Same chart name on different business pages/modes never clears across; reverse order too.
    mode_a=row(page={"id":"mode:view/history","kind":"mode","label":"history","via":"builtin","parent":"main"},business_path=["main","mode:view/history"],
              unverified=["chart"],unverified_reasons=[dict(panel="chart",reason="obscured",detail="mode a")])
    mode_b=row(page={"id":"mode:view/overview","kind":"mode","label":"overview","via":"builtin","parent":"main"},business_path=["main","mode:view/overview"],
              panel_states={"chart":dict(coverage="probed")})
    assert result_mod.fill_later_probes(copy.deepcopy([mode_a,mode_b]))[0]["unverified"]==["chart"]
    assert result_mod.fill_later_probes(copy.deepcopy([mode_b,mode_a]))[1]["unverified"]==["chart"]
    # Drawer/region of the same business page keeps scope and can fill.
    drawer=row(page={"id":"drawer:details","kind":"drawer","label":"details","via":"builtin","parent":"main"},business_path=["main"],
               panel_states={"chart":dict(coverage="probed")})
    assert result_mod.fill_later_probes(copy.deepcopy([origin,drawer]))[0]["unverified"]==[]
    # Main and supplement distinct faults both counted by same render result.
    main_row=row(issues=[dict(code="clipped",id="chart.channel-a",at=[1,2,3,4])],file="000.png",issues_capture=True)
    sup_row=row(issues=[dict(code="obscured",id="chart.pause",at=[5,6,7,8])],file="001.png",supplement="chart",identity_verified=True,
                page={"id":"main","kind":"root","label":"main","via":"builtin","parent":None})
    rendered=result_mod.render_result([main_row,sup_row],[],None)
    assert rendered["verdict"]=="failed" and rendered["failed"]==2 and rendered["failed_pages"]==2 and rendered["errors_count"]==0,rendered
    assert rendered["issue_count"]==2 and rendered["issue_types"]=={"clipped":1,"obscured":1},rendered
    assert rendered["affected_controls"]==2,rendered
    # Primary page issue + supplemental restore error both retained, not replaced.
    bad_sup=row(issues=[],file=None,supplement="chart",identity_verified=True)
    err=dict(id="main",page="main",phase="restore",detail="restore_failed: chart: scroll_probe_restore_failed",scope=dict(size=[960,540],theme="dark",language="zh-CN",page="main"),untrusted=True)
    both=result_mod.render_result([main_row,bad_sup],[err],None)
    assert both["verdict"]=="failed" and both["failed"]==2 and both["failed_pages"]==1 and both["errors_count"]==1,both
    assert {item["kind"] for item in both["failures"]}=={"page","error"},both["failures"]
    # Same issue repeated on same page/control dedups identity, not issue_count; separate page keeps identity.
    dup=copy.deepcopy(main_row);dup["file"]="002.png"
    ded=result_mod.render_result([main_row,dup],[],None)
    assert ded["affected_controls"]==1 and ded["affected_pages"]==1 and ded["failed_pages"]==2,ded


def cli(args,env,root):
    p=subprocess.run([sys.executable,"-B",str(ROOT/"sdk/cli.py"),str(EXE),*map(str,args)],cwd=str(root),env=env,
                     capture_output=True,timeout=240)
    try:data=json.loads(p.stdout.decode("utf8"))
    except Exception as error:
        raise AssertionError((args,p.returncode,p.stdout[-1200:],p.stderr[-1200:])) from error
    return p.returncode,data,p


def test_independent_identity_hardening():
    # Dynamic labels/table values and tab label/value changes are display data, not identity.
    rec=primary("chart")
    rec["controls"]=[dict(id="root",kind="root",label="old title",visible=True,navigation=False),
                     dict(id="reading",kind="number",label="12.5 mA",visible=True,navigation=False)]
    rec["tabs"]=[dict(id="0.0",active=True,label="Old tab",value="old")];rec["active_tabs"]=["0.0"]
    rec["view_signature"]=review_mod.view_signature(rec)
    shot=shot_for(rec,"chart",panel=panel_state("chart"),controls=copy.deepcopy(rec["controls"]),tabs=copy.deepcopy(rec["tabs"]))
    shot["controls"][0]["label"]="new title";shot["controls"][1]["label"]="99.9 mA";shot["controls"][1]["value"]="99.9"
    shot["tabs"][0].update(label="New tab",value="new")
    rows,errors,_,_=supplement_case(rec,shot)
    assert errors==[] and rows[0]["identity_verified"] is True and rows[0]["observed_identity"]["differences"]==[],(errors,rows)
    # Mounted panel set is identity: removing another mounted panel invalidates the supplement.
    rec=primary("chart");rec["panel_states"]["gauge"]=panel_state("gauge");rec["view_signature"]=review_mod.view_signature(rec)
    rec["unverified"]=["chart"];rec["unverified_reasons"]=[dict(panel="chart",reason="offscreen_or_scrolled",detail="not visible")]
    shot=shot_for(rec,"chart",panel=panel_state("chart"));shot["panel_states"].pop("gauge",None)
    rows,errors,_,_=supplement_case(rec,shot)
    assert len(rows)==1 and errors and errors[0]["reason"]=="identity_mismatch",(errors,rows)
    assert rows[0]["identity_verified"] is False
    combined=result_mod.fill_later_probes(copy.deepcopy([rec,rows[0]]))
    assert combined[0]["unverified"]==["chart"] and combined[0]["unverified_reasons"],combined[0]
    # Registered child structure changes also invalidate identity (same parent name).
    rec=primary("chart");rec["panel_states"]["chart"]["children"]=[child("chart","pause")]
    rec["view_signature"]=review_mod.view_signature(rec)
    shot=shot_for(rec,"chart",panel=panel_state("chart",children=[]))
    rows,errors,_,_=supplement_case(rec,shot)
    assert errors and errors[0]["reason"]=="identity_mismatch" and rows[0]["identity_verified"] is False,(errors,rows)
    # A top-level control whose id merely starts with a panel prefix is not a panel child.
    rec=primary("chart")
    rec["controls"]=[dict(id="root",kind="root",label="root",visible=True,navigation=False),
                     dict(id="chart.extra",kind="slider",label="speed",visible=True,navigation=False)]
    rec["view_signature"]=review_mod.view_signature(rec)
    shot=shot_for(rec,"chart",panel=panel_state("chart"),controls=copy.deepcopy(rec["controls"]))
    shot["controls"][1].update(kind="toggle",navigation=True)
    rows,errors,_,_=supplement_case(rec,shot)
    assert errors and errors[0]["reason"]=="identity_mismatch" and rows[0]["identity_verified"] is False,(errors,rows)
    # Incoherent layout generation on the observed reveal is rejected.
    rec=primary("chart");shot=shot_for(rec,"chart",panel=panel_state("chart"))
    shot["layout_version"]+=2;shot["layoutVersion"]+=2;shot["capture"]["layout_version"]=shot["layout_version"]
    rows,errors,_,_=supplement_case(rec,shot)
    assert errors and errors[0]["reason"]=="identity_mismatch",(errors,rows)
    assert any("layout_version" in item for item in rows[0]["observed_identity"]["differences"]),rows[0]["observed_identity"]
    # Presentation revision is a frame counter; when capture/tree stay internally coherent,
    # a revision advance is recorded for audit but does not claim a different page/scope.
    rec=primary("chart");shot=shot_for(rec,"chart",panel=panel_state("chart"))
    shot["revision"]+=1;shot["capture"]["revision"]=shot["revision"];shot["capture"]["observed_revision"]=shot["revision"]
    rows,errors,_,_=supplement_case(rec,shot)
    assert errors==[] and rows[0]["identity_verified"] is True,(errors,rows)
    assert rows[0]["observed_identity"]["actual"]["revision"]==rec["revision"]+1,rows[0]["observed_identity"]
    assert rows[0]["observed_identity"]["expected"]["revision"]==rec["revision"],rows[0]["observed_identity"]


def runtime_env(base):
    for part in ("data","user","profile"):(base/"runtime"/part).mkdir(parents=True,exist_ok=True)
    env={k:v for k,v in os.environ.items() if not k.upper().startswith("CORIG_")}
    env.update(CORIG_DATA=str(base/"runtime"/"data"),USERPROFILE=str(base/"runtime"/"user"),
               LOCALAPPDATA=str(base/"runtime"/"profile"),CORIG_SCOPE=("p02-"+base.name)[:40],PYTHONDONTWRITEBYTECODE="1")
    return env


def test_real_cli_overlay_receipts_and_evidence():
    work=OUT/"real"
    if work.exists():shutil.rmtree(work)
    project=work/"proj";project.mkdir(parents=True)
    source='from corig import App, ui\napp = App("P02Overlay", theme="dark", language="zh-CN", theme_switch=False, window=ui.window(width=900,height=620))\nbiz=ui.value("Business state",name="business_state",value="idle")\napp.show(ui.column(ui.text_label("Hello"),biz,gap=10))\napp.run()\n'
    (project/"main.py").write_text(source,"utf8")
    env=runtime_env(work)
    proof=work/"proof"
    rc,fresh,_=cli(["verify",project/"main.py","--fresh","--output",proof],env,work)
    assert rc==0 and fresh["verdict"]=="passed" and fresh["coverage"]=="complete" and fresh["complete"] is True,fresh
    assert fresh["project_completion"]=="not_evaluated",fresh
    layers=fresh["coverage_layers"]
    assert_compact_overlay(layers)
    assert layers["project_completion"]=="not_evaluated" and layers["static"]=="verified" and layers["ui"]=="inspected",layers
    assert layers["visual"]=="captured" and layers["business"]=="uncovered" and layers["interaction"]=="uncovered",layers
    assert layers["data_export"]=="uncovered" and layers["delivery"]=="not_applicable" and layers["hardware"]=="uncovered",layers
    assert "business_complete" not in layers and layers["request_complete"] is True and layers["business"]=="uncovered",layers
    modes={}
    for label,extra in [("default",[]),("summary",["--summary-only"]),("issues",["--issues"]),("details",["--details"])]:
        rc,data,_=cli(["verify",project/"main.py","--evidence",proof,*extra],env,work)
        assert rc==0 and data["executed"]==0 and data["reused"] is True and data["reviewed"]==1,(label,data)
        assert data["coverage_layers"]==layers and data["project_completion"]=="not_evaluated",(label,data["coverage_layers"])
        assert data["complete"] is True and data["coverage"]=="complete" and data["verdict"]=="passed",(label,data)
        assert data["failed"]==0 and data["issue_count"]==0 and data["unverified_count"]==0 and data["not_covered_count"]==0,(label,data)
        modes[label]=data
        if label=="summary":assert all("advice" not in row and "usability" not in row for row in data["reports"]),data
        if label=="issues":assert data["reports"]==[],data
    assert modes["summary"]["complete"]==modes["default"]["complete"]==modes["issues"]["complete"]==modes["details"]["complete"]
    # Missing evidence folder.
    missing=work/"missing-proof";missing.mkdir()
    rc,out,_=cli(["verify",project/"main.py","--evidence",missing],env,work)
    assert rc==1 and out["verdict"]=="failed" and out["ok"] is False and out["executed"]==0,out
    assert out["coverage_layers"]["static"]=="failed" and out["complete"] is False,out["coverage_layers"]
    assert any(item.get("kind")=="stage" and item.get("stage")=="evidence" for item in out["failures"]),out["failures"]
    # Corrupt manifest is detected as damaged evidence, never reuse.
    corrupt=work/"corrupt-proof";shutil.copytree(proof,corrupt)
    (corrupt/"manifest.json").write_text("{not valid json","utf8")
    rc,out,_=cli(["verify",project/"main.py","--evidence",corrupt],env,work)
    assert rc==1 and out["verdict"]=="failed" and out["complete"] is False,out
    assert any(item.get("kind")=="stage" and item.get("stage")=="evidence" for item in out["failures"]),out["failures"]
    # Missing/corrupt captured page file is detected against files_sha256.
    for label,damage in [("missing-png",lambda folder:(folder/"0"/"000.png").unlink()),
                         ("corrupt-png",lambda folder:(folder/"0"/"000.png").write_bytes(b"not a png"))]:
        folder=work/(label+"-proof");shutil.copytree(proof,folder);damage(folder)
        rc,out,_=cli(["verify",project/"main.py","--evidence",folder],env,work)
        assert rc==1 and out["verdict"]=="failed" and out["complete"] is False,(label,out)
        assert any(item.get("kind")=="stage" and item.get("stage")=="evidence" for item in out["failures"]),(label,out["failures"])
        assert out["coverage_layers"]["static"]=="failed",(label,out["coverage_layers"])
    # Expired source snapshot: modified project against old proof.
    changed=work/"proj-changed";shutil.copytree(project,changed)
    (changed/"main.py").write_text(source.replace("Hello","Changed"),"utf8")
    rc,out,_=cli(["verify",changed/"main.py","--evidence",proof],env,work)
    assert rc==1 and out["verdict"]=="failed" and out["complete"] is False,out
    assert any(item.get("kind")=="stage" and item.get("stage")=="evidence" for item in out["failures"]),out["failures"]
    assert out["coverage_layers"]["static"]=="failed",out["coverage_layers"]
    # Save raw receipts as evidence of all four modes and negative loads.
    evidence_dir=OUT/"evidence";evidence_dir.mkdir(parents=True,exist_ok=True)
    for label,data in modes.items():(evidence_dir/("receipt-"+label+".json")).write_text(json.dumps(data,ensure_ascii=False,indent=2),"utf8")


def test_real_supplement_scroll_and_aggregate():
    work=OUT/"real-panel"
    if work.exists():shutil.rmtree(work)
    project=work/"proj";project.mkdir(parents=True)
    source=('from corig import App, ui\n'
            'app = App("P02Panel", theme="dark", language="zh-CN", theme_switch=False, window=ui.window(width=880,height=560))\n'
            'chart = ui.custom(name="chart", height=140, html=\'<button data-corig-id="ok">OK</button>\')\n'
            'app.show(ui.column(ui.box(ui.text_label("Spacer"), height=900), chart, gap=8))\napp.run()\n')
    (project/"main.py").write_text(source,"utf8")
    env=runtime_env(work);proof=work/"proof"
    rc,data,_=cli(["verify",project/"main.py","--fresh","--output",proof],env,work)
    assert rc==0 and data["verdict"]=="passed" and data["complete"] is True and data["errors"]==[],data
    assert data["failed"]==0 and data["unverified"]==[] and data["not_covered"]==[],data
    layers=data["coverage_layers"]
    assert layers["ui"]=="inspected" and layers["visual"]=="captured" and layers["business"]=="uncovered",layers
    raw=json.loads((proof/"0"/"report.json").read_text("utf8"))
    assert len(raw)==2 and [item.get("file") for item in raw]==["000.png","001.png"],raw
    first,second=raw
    assert first["unverified"]==["chart"] and first["panel_states"]["chart"]["via"]=="scroll",first
    assert second["supplement"]=="chart" and second["identity_verified"] is True and second["unverified"]==[],second
    assert second["panel_states"]["chart"]["coverage"]=="probed" and second["file"]=="001.png",second
    assert second["observed_identity"]["differences"]==[],second["observed_identity"]
    assert (proof/"0"/"000.png").exists() and (proof/"0"/"001.png").exists()
    # The saved raw observation keeps the primary gap, while the sealed report summary
    # may close it only through the verified same-scope supplemental observation.
    manifest=json.loads((proof/"manifest.json").read_text("utf8"))
    assert manifest[0]["unverified"]==[] and manifest[0]["verdict"]=="passed",manifest[0]
    rc,recheck,_=cli(["verify",project/"main.py","--evidence",proof,"--issues"],env,work)
    assert rc==0 and recheck["executed"]==0 and recheck["coverage_layers"]==layers and recheck["unverified_count"]==0,recheck
    # The explicit page-scope (traversal) path must apply the same supplement identity/paint rules.
    proof_pages=work/"proof-pages"
    rc,paged,_=cli(["verify",project/"main.py","--pages","all","--fresh","--output",proof_pages],env,work)
    assert rc==0 and paged["verdict"]=="passed" and paged["unverified"]==[] and paged["errors"]==[],paged
    paged_raw=json.loads((proof_pages/"0"/"report.json").read_text("utf8"))
    assert len(paged_raw)==2 and paged_raw[1]["supplement"]=="chart" and paged_raw[1]["identity_verified"] is True,paged_raw
    assert paged_raw[0]["unverified"]==["chart"] and paged_raw[1]["unverified"]==[],paged_raw


def test_real_panel_child_gap_not_masked():
    work=OUT/"real-child"
    if work.exists():shutil.rmtree(work)
    project=work/"proj";project.mkdir(parents=True)
    source=('from corig import App, ui\n'
            'app = App("P02Child", theme="dark", language="zh-CN", theme_switch=False, window=ui.window(width=880,height=560))\n'
            'chart = ui.custom(name="chart", height=150, html=\'<button data-corig-id="pause">Pause</button><button data-corig-id="extra" style="display:none">Extra</button>\')\n'
            'app.show(ui.column(ui.text_label("Chart panel"), chart, gap=8))\napp.run()\n')
    (project/"main.py").write_text(source,"utf8")
    env=runtime_env(work);proof=work/"proof"
    rc,data,_=cli(["verify",project/"main.py","--fresh","--output",proof],env,work)
    assert rc==0 and data["verdict"]=="partial" and data["failed"]==0 and data["errors"]==[],data
    assert data["complete"] is False and data["coverage"]=="partial" and data["unverified"]==["chart"],data
    reasons=data["unverified_reasons"]
    assert any(item["panel"]=="chart" and item.get("control")=="chart.extra" for item in reasons),reasons
    layers=data["coverage_layers"]
    assert_compact_overlay(layers)
    assert layers["ui"]=="partial" and layers["business"]=="uncovered" and "business_complete" not in layers and layers["request_complete"] is False,layers
    raw=json.loads((proof/"0"/"report.json").read_text("utf8"))
    panel=raw[0]["panel_states"]["chart"]
    assert panel.get("operable") is True and "chart.extra" in panel.get("child_gap_ids",[]) and panel.get("children_unverified")==1,panel
    child=next(item for item in panel["children"] if item["control_id"]=="chart.extra")
    assert child["coverage"]=="not_covered" and child["reason"]=="hidden",child
    rc,recheck,_=cli(["verify",project/"main.py","--evidence",proof,"--issues"],env,work)
    assert rc==0 and recheck["executed"]==0 and recheck["unverified"]==["chart"],recheck
    assert any(item.get("control")=="chart.extra" for item in recheck["unverified_reasons"]),recheck["unverified_reasons"]


def main():
    OUT.mkdir(parents=True,exist_ok=True)
    tests=[("coverage_layers",test_coverage_layers),("supplement_positive_paint",test_supplement_positive_and_paint),
           ("supplement_identity_errors",test_supplement_identity_changes_and_errors),
           ("supplement_state_hidden_children",test_supplement_state_user_hidden_children),
           ("scope_distinct_failures",test_scope_and_distinct_failures),
           ("independent_identity_hardening",test_independent_identity_hardening),
           ("real_cli_overlay_evidence",test_real_cli_overlay_receipts_and_evidence),
           ("real_supplement_scroll_aggregate",test_real_supplement_scroll_and_aggregate),
           ("real_panel_child_gap",test_real_panel_child_gap_not_masked)]
    passed=[];failed=[]
    for name,fn in tests:
        started=time.time()
        try:fn()
        except Exception as error:
            failed.append(dict(name=name,error=str(error),trace=traceback.format_exc()))
            print("FAIL",name,error);print(traceback.format_exc())
        else:
            passed.append(name);print("PASS",name,round(time.time()-started,2))
    summary=dict(complete=not failed,passed=passed,failed=failed,exe=str(EXE),
                 exe_sha256=__import__("hashlib").sha256(EXE.read_bytes()).hexdigest() if EXE.exists() else None)
    (OUT/"result.json").write_text(json.dumps(summary,ensure_ascii=False,indent=2),"utf8")
    print("Beta10 P0-2 verify tests:",len(passed),"passed",len(failed),"failed")
    return 1 if failed else 0


if __name__=="__main__":
    sys.exit(main())
