"""Offline project checks, reproducible viewports and verified Windows delivery."""
import ast
import copy
import hashlib
import json
import os
import shutil
import stat
import sys
import tempfile
from pathlib import Path

from runtime_ops.interaction import TEMPORARY_STEPS_ENV, TEMPORARY_STEPS_DIGEST_ENV, parse_steps

import catalog
from commands.discovery import describe_api
from contracts.discovery import DETAILS
from commands.project import check, inventory, project_facts, doctor, scaffold
from verification.review import review, configured_scope
from verification.exercise import verify_scenarios, run_steps, requested_cases, scenario_label
from verification.evidence import (source_hash, review_context, load_evidence, current_impact,
                                   reusable_cases, declarations)
from verification.result import failed_report, summarize

SIZES = ("960x540","1010x623","1280x720","1440x900","1920x1080")
LAYOUTS = ("instrument","workbench","monitor","experiment","analysis","workspace","tuning","acquisition","calibration","maintenance")


def positive_limit(value):
    """Parse an explicit positive find limit; an omitted limit stays unbounded."""
    import argparse
    try:
        number=int(value)
    except ValueError as error:
        raise argparse.ArgumentTypeError("Expected a positive integer") from error
    if number<1:raise argparse.ArgumentTypeError("Expected a positive integer")
    return number


def commands(cmds, packaged):
    """Packaged applications only expose live control inspection."""
    u = cmds.add_parser("ui",help="Inspect Web controls, or review a trusted project offline")
    u.add_argument("action",choices=("tree","click","set","select","hover","focus","key","drag","scroll","check","reveal","explain","capture","review","catalog","describe"))
    u.add_argument("target",nargs="?")
    u.add_argument("value",nargs="?")
    u.add_argument("--app")
    u.add_argument("--size")
    u.add_argument("--include-hidden",action="store_true")
    u.add_argument("--all-pages",action="store_true")
    u.add_argument("--output",type=Path)
    mode=u.add_mutually_exclusive_group()
    mode.add_argument("--matrix",choices=["standard"])
    for flag in ("quick","changed","full"):
        mode.add_argument("--"+flag,action="store_true")
    u.add_argument("--scenario")
    u.add_argument("--replay",type=Path)
    u.set_defaults(packaged=packaged)
    if packaged:
        return
    diagnose=cmds.add_parser("diagnose",help="Static review of a project without importing it")
    diagnose.add_argument("entry",type=Path)
    describe=cmds.add_parser("describe",help="Look up multiple UI factories")
    describe.add_argument("names",nargs="+")
    describe.add_argument("--guide",action="store_true",help="Include executable component setup")
    for flag in ("brief","events","examples","limitations","signature",*DETAILS,"contract"):
        describe.add_argument("--"+flag,action="store_true")
    find=cmds.add_parser("find",help="Search SDK and resources")
    find.add_argument("find",nargs="+",help="Search terms; every term must match")
    find.add_argument("--limit",type=positive_limit,help="Limit each result category; use a positive integer")
    caps=cmds.add_parser("capabilities",help="List available UI factories and offline review modes")
    for cmd in (find,caps,describe):cmd.add_argument("--project",type=Path,help="Include local resource overrides")
    caps.add_argument("--find",help="Match names and public descriptions")
    cmds.add_parser("doctor",help="Verify runtime and toolchain")
    new = cmds.add_parser("new",help="Create an editable offline-ready starter")
    new.add_argument("--minimal",action="store_true",help="Create a small entry without the CSV demo")
    new.add_argument("--init-existing",action="store_true",
                     help="Initialize an existing folder only when no files conflict")
    new.add_argument("folder",type=Path)
    new.add_argument("--layout",choices=LAYOUTS)
    new.add_argument("--profile")
    new.add_argument("--set",action="append",default=[])
    check = cmds.add_parser("check",help="Static syntax, API, locale and dependency checks")
    check.add_argument("entry",type=Path)
    check.add_argument("--portable",action="store_true")
    check.add_argument("--runtime",action="store_true",help="Start a trusted hidden preview and inspect it")
    project=cmds.add_parser("project",help="Inspect a project without executing it")
    project.add_argument("action",choices=["inspect"])
    project.add_argument("--capabilities",action="store_true")
    project.add_argument("entry",type=Path)
    verify=cmds.add_parser("verify",help="Check and review one or more explicit offline scenarios")
    verify.add_argument("entry",type=Path)
    verify.add_argument("--registered",action="store_true",help="Include offline scenario and exercise names from the mounted app")
    verify.add_argument("--declarations",action="store_true",help="List literal offline declarations without executing or rendering the project")
    verify.add_argument("--candidate",action="store_true",help="Offline review with this kit, without changing the project runtime pin")
    verify.add_argument("--copy",action="store_true",help="Verify a temporary copy of the entry's project directory so callbacks cannot modify the original tree")
    verify.add_argument("--impact",action="store_true",help="Compare --evidence with current dependencies without starting the project")
    verify.add_argument("--reuse",action="store_true",help="Declare stable offline inputs and reuse identical successful checks")
    verify.add_argument("--fresh",action="store_true",help="Force execution even for deterministic projects")
    verify.add_argument("--exercise",action="append",help="Run a trusted project-defined offline interaction sequence")
    verify.add_argument("--steps",dest="step_file",metavar="FILE",help="Run one temporary JSON step list ([action,target,...]) without editing the project; FILE may be - for stdin")
    verify.add_argument("--demo",action="store_true",help="Use demo services and allow advance exercise steps")
    verify.add_argument("--offline-key",help="Explicit shared offline storage namespace")
    verify.add_argument("--evidence",type=Path,help="Inspect prior evidence without launching the project")
    verify.add_argument("--issues",action="store_true",help="Return only failed or incomplete reports")
    verify.add_argument("--full",action="store_true")
    verify.add_argument("--responsive",action="store_true")
    u.add_argument("--responsive",action="store_true")
    verify.add_argument("--scenario",action="append")
    verify.add_argument("--replay",type=Path)
    verify.add_argument("--output",type=Path)
    verify.add_argument("--size",help="CSS width x height, defaults to declared window")
    verify.add_argument("--sizes",help="Targeted comma-separated CSS viewports")
    preview = cmds.add_parser("preview",help="Run trusted preview code with device actions disabled")
    preview.add_argument("--watch",action="store_true")
    preview.add_argument("--app")
    preview.add_argument("entry",type=Path)
    preview.add_argument("--hidden",action="store_true")
    preview.add_argument("--scenario")
    preview.add_argument("--replay",type=Path)


def _has_steps(o):
    """Only an omitted --steps option is None; an explicit empty path is invalid input."""
    return getattr(o,"step_file",None) is not None


def validate_review(o):
    """Reject conflicting execution, retrieval and output modes before launching."""
    if getattr(o,"declarations",False):
        conflicting=(o.evidence,o.impact,o.output,o.registered,o.size,o.sizes,o.exercise,o.scenario,getattr(o,"copy",False),
                     o.replay,o.demo,o.full,o.responsive,o.offline_key,o.fresh,o.reuse,o.issues)
        if any(conflicting) or _has_steps(o):
            raise ValueError("Use --declarations alone")
        return
    if getattr(o,"copy",False) and (o.evidence or o.impact):
        raise ValueError("Use --copy only when executing a project verification")
    if _has_steps(o) and (o.evidence or o.impact):
        raise ValueError("Use --steps only when executing a project verification")
    if _has_steps(o) and o.exercise:
        raise ValueError("Choose --exercise or --steps, not both")
    if o.impact and not o.evidence:
        raise ValueError("--impact requires --evidence")
    if o.sizes and any((o.full,o.responsive,o.size)):
        raise ValueError("Choose --sizes alone")
    execution=(o.registered,o.size,o.sizes,o.exercise,_has_steps(o),o.scenario,o.replay,o.demo,o.full,
               o.responsive,o.offline_key,o.fresh,o.reuse)
    if o.evidence and any(execution):
        raise ValueError("Use --evidence with --impact, --issues or --output")
    if o.reuse and any((o.fresh,o.offline_key,o.replay)):
        raise ValueError("--reuse requires stable offline inputs without --fresh, --offline-key or --replay")
    if o.output and o.output.exists():
        raise ValueError(f"Output exists: {o.output.resolve()}. Choose a new folder or use --evidence")


def declaration_query(entry,digest):
    """Report literal offline declarations from source without running the project."""
    try:
        found=declarations(entry)
    except (SyntaxError,ValueError,OSError) as error:
        return dict(ok=False,verdict="failed",error=str(error),rendered=False,readonly=True,source_sha256=digest)
    return dict(ok=True,readonly=True,rendered=False,effects="static only",source_sha256=digest,declarations=found)


def inspect_evidence(o,entry,digest,context,root,destination):
    """Validate or compare retained evidence under the snapshot lock before exporting."""
    from verification import store
    folder=o.evidence
    latest=str(folder)=="latest"
    guard=root if latest else (store.folder_root(folder) or root)
    with store.locked(guard):
        if latest:
            folder=next(iter(store.snapshots(root)),None)
            if not folder:raise ValueError("No retained verification for this project")
        impact=current_impact(entry) if o.impact else None
        try:
            reports=load_evidence(folder,digest,context,impact)
        except (ValueError,OSError,KeyError,TypeError) as error:
            row=dict(failed_report("evidence",error,[]),source_sha256=digest)
            result=summarize([row],digest,o)
            result.update(evidence=str(destination or folder),executed=0,reused_reports=0)
            return result
        if destination:store.export(folder,destination,reports)
    result=summarize(reports,digest,o)
    result.update(evidence=str(destination or folder),executed=0,
                  reused_reports=len(reports) if result["reused"] else 0)
    return result


def require_check(entry):
    result=check(entry,False)
    if not result["ok"]:
        raise ValueError(json.dumps(result["issues"],ensure_ascii=False))
    return result


def reuse_partial(o,entry,digest,context,root,key,exe,start,request):
    """Execute only invalidated cases, carrying still-valid evidence into a new snapshot."""
    from verification import store
    with store.locked(root):
        folder=store.latest(root,key)
        if not folder:return None
        try:graph,facts=current_impact(entry)
        except (OSError,ValueError,KeyError,TypeError):return None
        impact=None if o.registered else (graph,facts)
        try:rows=reusable_cases(folder,digest,context,impact)
        except (OSError,ValueError,KeyError,TypeError):return None
        case_list=requested_cases(o)
        keep={index:row for index,row in rows.items()
              if index<len(case_list) and row.get("exercise")==case_list[index][1]
              and row.get("scenario")==scenario_label(o,case_list[index][0])}
        if not keep:return None
        try:checked=require_check(entry)
        except Exception:return None
        target=store.reserve(root,key)
        o.output=target
        reused={}
        for index,old in sorted(keep.items()):
            row=copy.deepcopy(old)
            for name in ("changed","rerun","changed_exercises"):row.pop(name,None)
            store.carry(root,folder,target,index,row)
            reused[index]=row
    reports=run_review(o,exe,start,request,entry,digest,context,reused=reused,checked=checked)
    persisted=sum(1 for report in reports if any(report is row for row in reused.values()))
    return target,reports,persisted


def _reject_link(path):
    """Refuse symlinks, junctions and other reparse points while staging a copy."""
    info=path.lstat()
    reparse=getattr(info,"st_file_attributes",0)&getattr(stat,"FILE_ATTRIBUTE_REPARSE_POINT",0)
    if stat.S_ISLNK(info.st_mode) or reparse:
        raise ValueError(f"Linked project path: {path}")


def _copy_plain_tree(source,destination):
    _reject_link(source)
    destination.mkdir(parents=True,exist_ok=False)
    for child in sorted(source.iterdir(),key=lambda item:item.name):
        if child.name in ("__pycache__",".git",".opencode"):
            continue
        _reject_link(child)
        if child.is_dir():
            _copy_plain_tree(child,destination/child.name)
        elif child.is_file():
            shutil.copyfile(child,destination/child.name)
        else:
            raise ValueError(f"Unsupported project entry: {child}")


class _UnsafeCopyOutput(ValueError):
    """Reject copy mode output destinations that would write into the original project."""


def stage_project_copy(source,output=None):
    """Copy a directory project or a standalone entry into a fresh system temp directory."""
    raw=Path(source)
    if not raw.exists():
        raise FileNotFoundError(f"Project not found: {raw.absolute()}")
    _reject_link(raw)
    entry=catalog.project_entry(raw)
    root=entry.parent.resolve()
    if root==root.parent or root==Path.home().resolve():
        raise ValueError("Choose a dedicated project folder for --copy")
    if output:
        destination=Path(output).resolve()
        if destination==root or destination.is_relative_to(root):
            raise _UnsafeCopyOutput("With --copy, keep --output outside the original project")
    temp=Path(tempfile.mkdtemp(prefix="corig-verify-"))
    try:
        copy_root=temp/"project"
        # Always copy the entry's whole project folder so cwd and relative data semantics stay intact.
        _copy_plain_tree(root,copy_root)
        copied=copy_root/entry.relative_to(root)
        if not copied.is_file():
            raise ValueError("Copied entry is missing")
        return temp,copied
    except Exception:
        shutil.rmtree(temp,ignore_errors=True)
        raise


def prepare_temporary_steps(o):
    """Read one --steps JSON source and stage its canonical form for the worker."""
    source=getattr(o,"step_file",None)
    if source is None:return None
    if not str(source).strip():
        raise ValueError("Invalid --steps path: expected a nonempty file path or '-'")
    label="stdin" if str(source)=="-" else str(source)
    try:
        if str(source)=="-":
            text=sys.stdin.buffer.read().decode("utf-8-sig")
        else:
            text=Path(source).read_text("utf-8-sig")
    except (OSError,UnicodeError) as error:
        raise ValueError(f"Cannot read steps from {label}: {error}") from error
    steps=parse_steps(text,label)
    canonical=json.dumps(steps,ensure_ascii=False,sort_keys=True,separators=(",",":"),allow_nan=False)
    digest=hashlib.sha256(canonical.encode("utf8")).hexdigest()
    temp=Path(tempfile.mkdtemp(prefix="corig-steps-"))
    try:
        path=temp/"steps.json"
        path.write_text(canonical,"utf8")
        o.temporary_steps=steps
        o.steps_sha256=digest
        o.temporary_steps_file=str(path)
        return temp
    except Exception:
        shutil.rmtree(temp,ignore_errors=True)
        raise


def verify_project(o,exe,start,request):
    """Stage optional project/steps copies, run verification, and always clean them up."""
    validate_review(o)
    from verification.result import coverage
    project_temp=None
    steps_temp=None
    try:
        if getattr(o,"copy",False):
            try:
                project_temp,entry=stage_project_copy(o.entry,o.output)
            except _UnsafeCopyOutput as error:
                row=dict(failed_report("static",error,[]),source_sha256=None)
                row["layers"]=coverage(row)
                return summarize([row],None,o)
            except Exception as error:
                row=dict(failed_report("static",error,[]),source_sha256=None)
                row["layers"]=coverage(row)
                if o.output:
                    o.output.mkdir(parents=True,exist_ok=True)
                    (o.output/"manifest.json").write_text(json.dumps([row]),"utf8")
                return summarize([row],None,o)
            o.entry=entry
        if _has_steps(o):
            try:
                steps_temp=prepare_temporary_steps(o)
            except Exception as error:
                digest=context=None
                try:
                    entry=catalog.project_entry(o.entry)
                    digest=source_hash(entry)
                    context=review_context()
                    configured_scope(o,entry)
                except Exception:
                    pass
                row=dict(failed_report("interaction",error,[]),source_sha256=digest,context_sha256=context,
                         scope=dict(policy=getattr(o,"policy",None),appearances=getattr(o,"appearances",[]),
                                    size=o.size,sizes=o.sizes,responsive=o.responsive,full=o.full,demo=o.demo),
                         starter=None,exercise=None,scenario=scenario_label(o,None))
                if getattr(o,"steps_sha256",None):row["steps_sha256"]=o.steps_sha256
                row["layers"]=coverage(row)
                if o.output:
                    o.output.mkdir(parents=True,exist_ok=True)
                    (o.output/"manifest.json").write_text(json.dumps([row]),"utf8")
                return summarize([row],digest,o)
        return _verify_project(o,exe,start,request)
    finally:
        if steps_temp:shutil.rmtree(steps_temp,ignore_errors=True)
        if project_temp:shutil.rmtree(project_temp,ignore_errors=True)


def _verify_project(o,exe,start,request):
    """Inspect, export or execute an explicit offline scope without hiding failures."""
    from verification import store
    validate_review(o)
    digest=None
    try:
        entry=catalog.project_entry(o.entry)
        digest=source_hash(entry)
    except Exception as error:
        from verification.result import coverage
        row=dict(failed_report("static",error,[]),source_sha256=None)
        row["layers"]=coverage(row)
        if o.output:
            o.output.mkdir(parents=True)
            (o.output/"manifest.json").write_text(json.dumps([row]),"utf8")
        return summarize([row],digest,o)
    if getattr(o,"declarations",False):
        return declaration_query(entry,digest)
    context=review_context()
    root=store.location(entry)
    destination=o.output
    if o.evidence:
        return inspect_evidence(o,entry,digest,context,root,destination)
    configured_scope(o,entry)
    key=store.request_key(o)
    stable=catalog.project_settings(entry.parent).get("verification",{}).get("deterministic") is True
    reusable=(stable or o.reuse) and not any((o.offline_key,o.replay))
    reuse=reusable and not o.fresh
    hit=None
    if reuse:
        with store.locked(root):
            hit=store.reusable(root,key,digest,context)
            if hit:
                folder,reports=hit
                o.evidence=folder
                if destination:store.export(folder,destination,reports)
        if hit:
            result=summarize(reports,digest,o)
            result.update(evidence=str(destination or folder),executed=0,
                          reused_reports=len(reports) if result["reused"] else 0)
            return result
    partial=reuse_partial(o,entry,digest,context,root,key,exe,start,request) if reuse else None
    if partial:
        folder,reports,reused_count=partial
        executed=len(reports)-reused_count
    else:
        folder=store.reserve(root,key if reusable or o.fresh else None)
        o.output=folder
        reports=run_review(o,exe,start,request,entry,digest,context)
        reused_count=0
        executed=len(reports)
    with store.locked(root):
        store.publish(root,folder,reports)
        if destination:
            store.export(folder,destination,reports)
    result=summarize(reports,digest,o)
    result.update(evidence=str(destination or folder),executed=executed,reused_reports=reused_count)
    result["reused"]=bool(reused_count)
    return result


def run_review(o,exe,start,request,entry,digest,context,reused=None,checked=None):
    """Run once on a stable source snapshot, preserving individual failure evidence."""
    from verification.result import coverage
    try:
        result=checked or require_check(entry)
        if o.replay and (o.scenario or o.demo):
            raise ValueError("Choose scenarios, demo or replay")
        if o.demo:os.environ["CORIG_DEMO"]="1"
        if o.offline_key:os.environ["CORIG_OFFLINE_KEY"]=o.offline_key
        reports=verify_scenarios(o,entry,digest,context,result,exe,start,request,execute,reused)
        if source_hash(entry)!=digest:
            raise ValueError("Project changed during verification")
    except Exception as error:
        reports=[dict(failed_report("static",error,[]),source_sha256=digest,context_sha256=context)]
    for row in reports:
        row["layers"]=coverage(row)
    return reports


def execute(o,exe,start,request):
    if o.op=="preview" and o.app:
        if str(o.entry)!="reload" or o.watch or o.replay or o.scenario:
            raise ValueError("Use preview reload --app ID")
        previous=request(o.app,op="preview_info")
        os.environ.update(CORIG_PREVIEW="1",CORIG_SCENARIO=previous["scenario"] or "")
        info=start(exe,Path(previous["entry"]),previous["hidden"],False)
        request(o.app,op="stop")
        return info
    if o.op=="diagnose":
        from migration import diagnose
        entry=catalog.project_entry(o.entry)
        graph=catalog.project_files(entry,entry.parent/"_review")
        graph[entry.name]=entry
        files=[file for file in graph.values() if file.suffix.lower()==".py"]
        facts=project_facts(entry)
        return dict(files=len(files),graph=sorted(graph),resources=sorted(catalog.resource_graph(entry,graph)),assets=len(facts["declarations"]),unverified=facts["unverified"],advice=[dict(path=str(path),**row) for path in files
                    for row in diagnose(ast.parse(path.read_text("utf-8-sig")))])
    if o.op in ("describe","capabilities","find") or (o.op=="ui" and o.action in ("catalog","describe")):
        return describe_api(o)
    if o.op=="new":
        from profiles import resolve,overrides
        spec=resolve(o.profile,overrides(o.set))
        if o.layout: spec["layout"]=o.layout
        return scaffold(o.folder,spec["layout"],spec,exe,o.minimal,init_existing=getattr(o,"init_existing",False))
    if o.op=="doctor":
        return doctor()
    if o.op=="project":
        result=inventory(o.entry)
        if o.capabilities:result.update(project_facts(o.entry))
        return result
    if o.op=="verify":
        return verify_project(o,exe,start,request)
    if o.op=="check":
        result=check(o.entry,o.portable)
        if not result["ok"]:
            return dict(result,verdict="failed")
        if o.runtime:
            os.environ["CORIG_PREVIEW"]="1"
            info=start(exe,o.entry,True,False)
            try:
                details=request(info["app"],op="inspect")
                errors=details.get("display_errors",{})
                result["runtime"]=dict(preview=True,resources=list(details.get("resources",{})),
                                       shared=list(catalog.shared_python(catalog.project_entry(o.entry).parent)))
                if errors:
                    result["issues"].append(dict(display_errors=errors))
                    result["ok"]=False
            finally:
                request(info["app"],op="stop")
        return result
    return preview_ui(o,exe,start,request)


def watch_preview(o,info,project,exe,start,request):
    """Replace the active preview only after a new entry starts successfully."""
    import time
    if o.replay:
        request(info["app"],op="stop")
        raise ValueError("Watch requires an ordinary preview")
    def stamp():
        entry=catalog.project_entry(project)
        return source_hash(entry)
    try:
        last=stamp()
        print(json.dumps(info),flush=True)
        while True:
            time.sleep(.4)
            try:current=stamp()
            except (SyntaxError,OSError,ValueError):
                # Keep the running preview while a file is incomplete during save.
                continue
            if current==last:continue
            last=current
            request(info["app"],op="preview_info")
            try:updated=start(exe,project,o.hidden,False)
            except Exception as error:
                print(json.dumps(dict(error=str(error))),flush=True)
                continue
            request(info["app"],op="stop")
            info=updated
            print(json.dumps(info),flush=True)
    except KeyboardInterrupt:
        return
    finally:
        request(info["app"],op="stop")


def review_cache(o,project):
    # Reuse only successful, unchanged offline reviews. Dynamic scenarios always run.
    if o.op=="ui" and o.changed and not getattr(o,"responsive",False) and not o.scenario and not o.replay and not o.output:
        import storage,hashlib
        entry=catalog.project_entry(project)
        digest=hashlib.sha256(str((entry,o.size,o.action,o.all_pages,source_hash(entry))).encode())
        digest.update(review_context().encode())
        cache=storage.cache("reviews")
        cache.mkdir(parents=True,exist_ok=True)
        return cache/(digest.hexdigest()+".json")
    return None


def configure_viewport(o,info,request):
    """Apply window minima and project breakpoints to the requested matrix."""
    if hasattr(o,"sizes"):
        spec=request(info["app"],op="review_window")
        window=spec["window"]
        o.breakpoints=spec["breakpoints"]
        o.actions=spec["actions"]
        if getattr(o,"registered",False):o.declarations=spec["registered"]
        if window:
            o.minimum=f"{window['min_width']}x{window['min_height']}"
            if not o.size:o.size=f"{window['width']}x{window['height']}"
        if not o.size:o.size=o.sizes.split(",")[0].strip() if o.sizes else "1010x623"


def preview_ui(o,exe,start,request):
    if o.op=="ui" and o.app:
        if o.action not in ("tree","click","set","select","hover","focus","key","drag","scroll","check","explain","reveal"):
            raise ValueError("Review a project path instead of an active window")
        report=request(o.app,op="ui",action=o.action,target=o.target,value=o.value,size=o.size,include_hidden=o.include_hidden)
        if o.action=="check":
            return dict(ok=not report["issues"],issues=report["issues"])
        return report
    if o.op=="ui" and (o.packaged or o.action not in ("check","review","capture") or not o.target):
        raise ValueError("Supply --app or a project path for review")
    if o.replay and o.scenario:
        raise ValueError("Choose one scenario or replay")
    if o.op=="ui" and o.action=="capture" and not o.output:
        raise ValueError("Supply --output with a new folder")
    os.environ["CORIG_PREVIEW"]="1"
    os.environ["CORIG_SCENARIO"]="replay" if o.replay else o.scenario or ""
    if o.replay:
        os.environ["CORIG_REPLAY"]=str(o.replay.resolve(strict=True))
    project=o.entry if o.op=="preview" else Path(o.target)
    cache_key=review_cache(o,project)
    if cache_key and cache_key.is_file():
        return dict(json.loads(cache_key.read_bytes()),reused=True)
    exercise=getattr(o,"exercise",None)
    temporary=getattr(o,"temporary_steps",None)
    if exercise:
        os.environ["CORIG_EXERCISE"]=exercise
    else:
        os.environ.pop("CORIG_EXERCISE",None)
    if temporary is not None:
        os.environ[TEMPORARY_STEPS_ENV]=str(getattr(o,"temporary_steps_file"))
        os.environ[TEMPORARY_STEPS_DIGEST_ENV]=str(getattr(o,"steps_sha256") or "")
    else:
        os.environ.pop(TEMPORARY_STEPS_ENV,None)
        os.environ.pop(TEMPORARY_STEPS_DIGEST_ENV,None)
    try:
        info=start(exe,project,o.op=="ui" or o.hidden,False)
    except BaseException:
        os.environ.pop(TEMPORARY_STEPS_ENV,None)
        os.environ.pop(TEMPORARY_STEPS_DIGEST_ENV,None)
        raise
    try:
        if o.op=="preview" and o.watch:
            return watch_preview(o,info,project,exe,start,request)
        if o.op=="preview":
            return info
        try:
            configure_viewport(o,info,request)
            if temporary is not None:
                o.actions=[step[0] for step in temporary]
            steps=getattr(o,"steps",[])
            if exercise or temporary is not None:
                run_steps(o,info,request,steps)
            o.stage="render"
            result=review(o,info["app"],request)
            if getattr(o,"registered",False):
                result["registered"]=o.declarations
            if exercise or temporary is not None:
                result["steps"]=steps
            if cache_key and result["verdict"]=="passed":
                from lifecycle import atomic
                atomic(cache_key,result)
            return result
        finally:
            request(info["app"],op="stop")
    finally:
        os.environ.pop(TEMPORARY_STEPS_ENV,None)
        os.environ.pop(TEMPORARY_STEPS_DIGEST_ENV,None)
