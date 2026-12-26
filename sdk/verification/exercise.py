"""Run only scenarios and interactions explicitly declared by a project."""
import json
import time
from html import escape

from .evidence import evidence_hash, dependencies, impact_facts
from .result import failed_report


def case_pairs(names,exercises):
    """Pair explicit sequences, never accidentally run an N by M matrix."""
    if len(exercises)>1 and names and len(names)!=len(exercises):
        raise ValueError("Pair each --exercise with one --scenario or omit scenarios")
    if len(exercises)>1:
        return zip(names or [None]*len(exercises),exercises,strict=True)
    return [(name,exercises[0] if exercises else None) for name in names or [None]]


def requested_cases(o):
    """Return the explicit scenario and exercise pairs in request order."""
    names=[s.strip() for group in o.scenario or [] for s in group.split(",") if s.strip()]
    return list(case_pairs(names,o.exercise or []))


def scenario_label(o,scenario):
    """Name the row's scenario using the same defaults as the report."""
    return scenario or ("replay" if o.replay else "demo" if o.demo else "preview")


def _checkpoint_step(report,number):
    return next((step for step in report.get("steps",()) if step.get("step")==number),None)


def _write_checkpoint(job,report,shot,relative):
    from wire import write_image
    write_image(job.output/relative,shot["png"])
    step=_checkpoint_step(report,shot["step"])
    if step is not None:step["file"]=relative


def _checkpoint_record(job,shot,name):
    record=dict(file=name,kind="checkpoint",label=shot["label"],
                requested_size=getattr(job,"size",None),revision=shot.get("revision"),size=shot.get("size"),
                theme=None,language=None,locale=None,pixel_ratio=None,tabs=[],tab_labels=[],
                layout_version=shot.get("layout_version"),
                capture=shot.get("capture"),stream_frames=shot.get("stream_frames"),
                issues=[],warnings=[],unverified=[],unverified_reasons=[])
    if "measurements" in shot:record["measurements"]=shot["measurements"]
    return record


def _show_checkpoints(folder,pages,records,tiles):
    report_path=folder/"report.json"
    index_path=folder/"index.html"
    if not report_path.is_file() or not index_path.is_file():
        raise ValueError("Missing review report for checkpoint pages")
    gallery=json.loads(report_path.read_text("utf8"))
    if not isinstance(gallery,list) or len(gallery)!=pages:
        raise ValueError("Review report does not match checkpoint page index")
    report_path.write_text(json.dumps(gallery+records,ensure_ascii=False,indent=2),"utf8")
    index_path.write_text(index_path.read_text("utf8")+tiles,"utf8")


def _attach_failed_checkpoints(job,report):
    shots=getattr(job,"checkpoint_images",())
    if not shots or job.output is None:return report
    (job.output/"checkpoints").mkdir(parents=True,exist_ok=True)
    items=[]
    for offset,shot in enumerate(shots,1):
        relative=f"checkpoints/{offset:03d}.png"
        _write_checkpoint(job,report,shot,relative)
        items.append(dict(label=shot["label"],file=relative))
    report["checkpoints"]=items
    report["output"]=str(job.output.resolve())
    return report


def attach_checkpoints(job,report):
    """Append declared checkpoints as extra evidence pages after reviewed pages."""
    shots=getattr(job,"checkpoint_images",())
    if not shots:return report
    pages=report.get("pages",0)
    if not pages or job.output is None:
        return _attach_failed_checkpoints(job,report)
    names=[f"{pages+offset:03d}.png" for offset in range(len(shots))]
    records=[]
    tiles=""
    for shot,name in zip(shots,names):
        _write_checkpoint(job,report,shot,name)
        records.append(_checkpoint_record(job,shot,name))
        tiles+=f'<a href="{name}"><img loading="lazy" width="360" src="{name}"><br>{name} · checkpoint · {escape(shot["label"])}</a>'
    _show_checkpoints(job.output,pages,records,tiles)
    report["pages"]=pages+len(shots)
    report["checkpoints"]=[dict(label=shot["label"],file=name) for shot,name in zip(shots,names)]
    return report


def verify_scenarios(o,entry,digest,context,result,exe,start,request,execute,reused=None):
    """Retain individual scenario failures and their last completed steps."""
    from argparse import Namespace
    reports=[]
    graph=dependencies(entry) if o.output else None
    facts=impact_facts(entry) if graph else None
    if o.replay:
        import hashlib
        replay=dict(path=str(o.replay.resolve()),sha256=hashlib.sha256(o.replay.read_bytes()).hexdigest())
    for index,(scenario,exercise) in enumerate(requested_cases(o)):
        if reused and index in reused:
            report=reused[index]
        else:
            # all_pages=False: on a synthetic job that name is the CLI --all-pages
            # flag (page traversal), not the legacy tab walk. Legacy tabs are
            # driven by action="review" and not quick in review(); page
            # selectors travel via pages/page_request below.
            job=Namespace(appearances=o.appearances,registered=o.registered,exercise=exercise,op="ui",action="review",target=str(entry),app=None,packaged=False,
                          changed=False,quick=False,full=o.full,responsive=o.responsive,matrix=None,all_pages=False,size=o.size,sizes=o.sizes,
                          output=o.output/str(index) if o.output else None,scenario=scenario,replay=o.replay,stage="startup",steps=[],
                          temporary_steps=getattr(o,"temporary_steps",None),temporary_steps_file=getattr(o,"temporary_steps_file",None),steps_sha256=getattr(o,"steps_sha256",None),
                          pages=getattr(o,"pages",None),page_request=getattr(o,"page_request",None),
                          page_declarations=getattr(o,"page_declarations",[]),page_declarations_sha256=getattr(o,"page_declarations_sha256",None))
            try:
                report=execute(job,exe,start,request)
                attach_checkpoints(job,report)
                if job.output:
                    report["files_sha256"]=evidence_hash(job.output,report["pages"])
            except Exception as error:
                report=failed_report(job.stage,error,job.steps)
                _attach_failed_checkpoints(job,report)
                if hasattr(job,"declarations"):report["registered"]=job.declarations
        page_scope={"pages":getattr(o,"page_request",None) or o.pages,
                    "pages_sha256":getattr(o,"page_declarations_sha256",None)} if getattr(o,"pages",None) is not None else {}
        report.update(context_sha256=context,scope=dict(policy=o.policy,appearances=o.appearances,size=o.size,sizes=o.sizes,responsive=o.responsive,full=o.full,demo=o.demo,**page_scope),
                      source_sha256=digest,starter=result["starter"],exercise=exercise,
                      scenario=scenario_label(o,scenario))
        if graph:report.update(dependencies=graph,impact_facts=facts)
        if getattr(o,"steps_sha256",None):report["steps_sha256"]=o.steps_sha256
        if o.replay:report["replay_input"]=replay
        if result["starter"] and report["ok"]:
            report.update(verdict="partial",coverage="partial")
        reports.append(report)
    return reports


def run_steps(o,info,request,steps):
    """Advance one declared step per request, retaining successful assertions."""
    o.stage="interaction"
    request(info["app"],op="ui",action="tree",size=o.size)
    while True:
        # A failed step has no successful receipt. Use the mounted action order,
        # including repeated waits, without matching localized exception text.
        if len(steps)<len(o.actions):
            action=o.actions[len(steps)]
            o.stage={"file":"data","state":"business","wait_state":"business",
                     "remember":"business","delta":"business","same":"business","changed":"business",
                     "checkpoint":"render","style":"visual","wait_style":"visual"}.get(action,"interaction")
        result=request(info["app"],op="exercise")
        if result.get("done"):
            break
        if result.get("waiting"):
            time.sleep(.04)
            continue
        if result.get("action")=="checkpoint" and "png" in result:
            png=result.pop("png")
            pending=getattr(o,"checkpoint_images",None)
            if pending is None:
                pending=[]
                o.checkpoint_images=pending
            pending.append(dict(step=result["step"],label=result.get("label",result.get("target")),
                                png=png,size=result.get("size"),revision=result.get("revision"),
                                layout_version=result.get("layout_version"),capture=result.get("capture"),
                                stream_frames=result.get("stream_frames")))
        steps.append(result)
