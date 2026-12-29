"""Offline project checks, reproducible viewports and verified Windows delivery."""
import argparse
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
                                   historical_evidence, reusable_cases, declarations)
from verification.result import failed_report, summarize
from verification import traversal

SIZES = ("960x540","1010x623","1280x720","1440x900","1920x1080")
LAYOUTS = ("instrument","workbench","monitor","experiment","analysis","workspace","tuning","acquisition","calibration","maintenance")
LIVE_UI_ACTIONS=("tree","click","set","select","hover","focus","key","drag","scroll","check","explain","reveal")
OFFLINE_UI_ACTIONS=("check","review","capture")
DISCOVERY_UI_ACTIONS=("catalog","describe")
# Gestures accepted by every mounted control; direct editing verbs depend on kind.
UI_GESTURE_ACTIONS=("hover","focus","key","drag","scroll","reveal","explain")


class SingleViewport(argparse.Action):
    """Reject accidental last-value-wins verification of only one viewport."""
    def __call__(self,parser,namespace,values,option_string=None):
        if getattr(namespace,self.dest,None) is not None:
            raise argparse.ArgumentError(self,"Use --sizes WIDTHxHEIGHT,WIDTHxHEIGHT for multiple viewports")
        setattr(namespace,self.dest,values)


def positive_limit(value):
    """Parse an explicit positive find limit; an omitted limit stays unbounded."""
    try:
        number=int(value)
    except ValueError as error:
        raise argparse.ArgumentTypeError("Expected a positive integer") from error
    if number<1:raise argparse.ArgumentTypeError("Expected a positive integer")
    return number


def commands(cmds, packaged):
    """Packaged applications only expose live control inspection."""
    u = cmds.add_parser("ui",help="Inspect Web controls, or review a trusted project offline")
    # Unknown verbs are diagnosed after parsing with actionable, instance-aware errors.
    u.add_argument("action",metavar="ACTION",help="Live: tree, click, set, select, hover, focus, key, drag, scroll, check, reveal, explain. Offline: check, review, capture. Discovery: catalog, describe")
    u.add_argument("target",nargs="?")
    u.add_argument("value",nargs="?")
    u.add_argument("--app")
    u.add_argument("--size")
    u.add_argument("--include-hidden",action="store_true")
    u.add_argument("--all-pages",action="store_true")
    u.add_argument("--pages",action="append",metavar="SELECTOR",help="Traverse declared and safely reachable UI pages: list, all, or comma-separated page IDs/labels")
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
    describe=cmds.add_parser("describe",help="Look up public contracts for UI, runtime, resource and simulation names")
    describe.add_argument("names",nargs="+",help="Names such as ui.scope, ui.badge, Selection, HistoryChart, Series, series.Series or resource.waveform")
    describe.add_argument("--guide",action="store_true",help="Include an executable recipe or dependency-aware fragment; guide_kind distinguishes them")
    detail_help={"brief":"Return the compact core projection when present: name, imports, requires, signature, help, behavior, units, conditions, choices, limitations, returns, lifecycle, events, actions, state_access, example; use --contract or named detail flags for full detail",
                 "contract":"Return the complete public contract with all supported detail fields",
                 "knowledge":"Show development contracts for ui.*, runtime.*, resource.* and cli.*",
                 "events":"List public callback/action names",
                 "examples":"Include the short public example expression",
                 "limitations":"Include restrictions, rejected values and recommended alternatives",
                 "signature":"Return name and Python signature only",
                 "returns":"Describe return type/shape; absent when not declared",
                 "state_access":"Describe readable state, how to change it and any state() wrapper",
                 "conditions":"Describe preconditions, valid ranges, failure messages and alternatives",
                 "choices":"List legal enum values or accepted option shapes",
                 "targets":"Describe public DOM/control target names, scoping rules and migration"}
    for flag in ("brief","events","examples","limitations","signature",*DETAILS,"contract"):
        describe.add_argument("--"+flag,action="store_true",help=detail_help.get(flag,"Include the "+flag+" detail in contract rows"))
    find=cmds.add_parser("find",help="Search SDK and resources")
    find.add_argument("find",nargs="+",help="Search terms; every term must match aliases, names, docs or examples")
    find.add_argument("--limit",type=positive_limit,help="Limit each result category; use a positive integer")
    caps=cmds.add_parser("capabilities",help="List available UI factories, runtime names, resources and offline review modes")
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
    verify.add_argument("--workspace-root",type=Path,help="With --copy, use an explicit workspace root containing the project and its declared external [python].paths dependencies")
    verify.add_argument("--impact",action="store_true",help="Compare --evidence with current dependencies without starting the project")
    verify.add_argument("--reuse",action="store_true",help="Declare stable offline inputs and reuse identical successful checks")
    verify.add_argument("--fresh",action="store_true",help="Force execution even for deterministic projects")
    verify.add_argument("--exercise",action="append",help="Run a trusted project-defined offline interaction sequence")
    verify.add_argument("--steps",dest="step_file",metavar="FILE",help="Run one temporary JSON step list ([action,target,...]) without editing the project; FILE may be - for stdin")
    verify.add_argument("--demo",action="store_true",help="Use demo services and allow advance exercise steps")
    verify.add_argument("--offline-key",help="Explicit shared offline storage namespace")
    verify.add_argument("--evidence",type=Path,help="Inspect prior evidence without launching the project")
    verify.add_argument("--issues",action="store_true",help="Return only failed or incomplete reports")
    verify.add_argument("--full",action="store_true",help="Expand viewport coverage")
    verify.add_argument("--failure-page",type=positive_limit,help="Show a page of 10 failures (1-based) with aggregate counts")
    verify.add_argument("--summary-only",action="store_true",help="Return proof and scope without per-control diagnostics or steps")
    verify.add_argument("--details",action="store_true",help="Include measured controls and panel timelines in the receipt")
    verify.add_argument("--responsive",action="store_true")
    u.add_argument("--responsive",action="store_true")
    verify.add_argument("--scenario",action="append")
    verify.add_argument("--replay",type=Path)
    verify.add_argument("--output",type=Path)
    verify.add_argument("--size",action=SingleViewport,help="CSS width x height, defaults to declared window")
    verify.add_argument("--sizes",help="Targeted comma-separated CSS viewports")
    verify.add_argument("--pages",action="append",metavar="SELECTOR",help="Verify declared and safely reachable UI pages: list, all, or comma-separated page IDs/labels; omit for legacy tabs-only review")
    verify.add_argument("--all-pages",dest="traverse_all",action="store_true",help="Traverse all declared and safely reachable UI pages (shorthand for --pages all)")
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
    traversal.validate_options(o)
    if getattr(o,"workspace_root",None) is not None and not getattr(o,"copy",False):
        raise ValueError("Use --workspace-root only with --copy")
    if getattr(o,"declarations",False):
        conflicting=(o.evidence,o.impact,o.output,o.registered,o.size,o.sizes,o.exercise,o.scenario,getattr(o,"copy",False),getattr(o,"pages",None),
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
    if o.evidence and getattr(o,"pages",None) is not None:
        raise ValueError("Use --pages only when executing a project verification")
    if o.sizes and any((o.full,o.responsive,o.size)):
        raise ValueError("Choose --sizes alone")
    execution=(o.registered,o.size,o.sizes,o.exercise,_has_steps(o),o.scenario,o.replay,o.demo,o.full,
               o.responsive,o.offline_key,o.fresh,o.reuse,getattr(o,"pages",None))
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


def _failed_evidence(o,digest,folder,context,destination,error):
    """Fail closed, distinguishing intact historical evidence from tampering.

    Neither outcome is reused, exported or reported as a current verdict:
    intact rows captured under another review context are returned as
    historical/not-applicable with verified file integrity, while malformed
    or altered evidence fails as invalid. The saved evidence is never
    modified and no destination directory is created here.
    """
    try:
        historical=historical_evidence(folder,context)
    except (ValueError,OSError,KeyError,TypeError) as integrity_error:
        row=dict(failed_report("evidence",integrity_error,[]),source_sha256=digest)
        result=summarize([row],digest,o)
        result.update(evidence=str(folder),executed=0,reused=False,reused_reports=0,reports=[],
                      historical=False,applicable=False,context_match=False,integrity="invalid",
                      error=str(integrity_error)[:1000])
        return result
    if historical["context_match"]:
        # Files are intact and context matches, so the strict load failed for
        # another reason (for example a changed source snapshot): keep the
        # original strict failure instead of relabelling it as historical.
        # Nothing was exported, so point at the evidence actually read.
        row=dict(failed_report("evidence",error,[]),source_sha256=digest)
        result=summarize([row],digest,o)
        result.update(evidence=str(folder),executed=0,reused=False,reused_reports=0,
                      historical=False,applicable=False,context_match=True,
                      integrity=historical["integrity"],error=str(error)[:1000])
        return result
    message=("Historical evidence was captured under a different review context; "
             "its retained files were integrity-verified read-only. It is not "
             "applicable to the current environment and was not reused or passed.")
    row=dict(failed_report("evidence",ValueError(message),[]),source_sha256=digest)
    result=summarize([row],digest,o)
    result.update(ok=False,verdict="failed",evidence=str(folder),executed=0,reused=False,
                  reused_reports=0,reports=[],historical=True,applicable=False,
                  context_match=False,integrity=historical["integrity"],rows=historical["rows"],
                  contexts=historical["contexts"],error=message)
    return result


def inspect_evidence(o,entry,digest,context,root,destination):
    """Validate or compare retained evidence under the snapshot lock before exporting."""
    from verification import store
    folder=o.evidence
    latest=str(folder)=="latest"
    guard=root if latest else (store.folder_root(folder) or root)
    with store.locked(guard):
        if latest:
            folder=next(iter(store.snapshots(root)),None)
            if not folder:
                row=dict(failed_report("evidence",ValueError("No retained verification for this project"),[]),source_sha256=digest)
                result=summarize([row],digest,o)
                # No snapshot exists, so nothing was exported: never point the
                # receipt at a destination directory that was not created.
                result.update(evidence=str(o.evidence),executed=0,reused_reports=0)
                return result
        impact=current_impact(entry) if o.impact else None
        try:
            reports=load_evidence(folder,digest,context,impact)
        except (ValueError,OSError,KeyError,TypeError) as error:
            return _failed_evidence(o,digest,folder,context,destination,error)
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


def _reject_link(path,label="project"):
    """Refuse symlinks, junctions and other reparse points while staging a copy."""
    info=path.lstat()
    reparse=getattr(info,"st_file_attributes",0)&getattr(stat,"FILE_ATTRIBUTE_REPARSE_POINT",0)
    if stat.S_ISLNK(info.st_mode) or reparse:
        raise ValueError(f"Linked {label} path: {path}")


def _reject_linked_route(base,target,label):
    """Reject links/junctions on existing path components between base and target."""
    current=base
    for part in target.relative_to(base).parts:
        current=current/part
        if os.path.lexists(current):
            _reject_link(current,label)


def _copy_plain_tree(source,destination,label="project"):
    _reject_link(source,label)
    destination.mkdir(parents=True,exist_ok=False)
    for child in sorted(source.iterdir(),key=lambda item:item.name):
        if child.name in ("__pycache__",".git",".opencode"):
            continue
        _reject_link(child,label)
        if child.is_dir():
            _copy_plain_tree(child,destination/child.name,label)
        elif child.is_file():
            shutil.copyfile(child,destination/child.name)
        else:
            raise ValueError(f"Unsupported project entry: {child}")


class _UnsafeCopyOutput(ValueError):
    """Reject copy mode output destinations that would write into the original project."""


def _remove_copy_temp(path,*,attempts=120,delay=0.05):
    """Delete staged files, retrying while a stopping worker still holds its copied cwd."""
    import time
    path=Path(path)
    def clear(function,target,error):
        try:
            os.chmod(target,stat.S_IWRITE)
            function(target)
        except OSError:
            raise error
    for attempt in range(attempts):
        if not os.path.lexists(path):
            return True
        try:
            if sys.version_info>=(3,12):
                shutil.rmtree(path,onexc=clear)
            else:
                shutil.rmtree(path,onerror=lambda function,target,info:clear(function,target,info[1]))
        except OSError:
            pass
        if not os.path.lexists(path):
            return True
        if attempt+1<attempts:
            time.sleep(delay)
    return not os.path.lexists(path)


def _show_items(items,limit=4):
    """Keep dependency diagnostics bounded while naming every omitted item by count."""
    shown="; ".join(items[:limit])
    return shown if len(items)<=limit else shown+f"; ... (+{len(items)-limit} more)"


def _declared_dependency_paths(root):
    """Read [python].paths before copying; bundled projects already own _corig_python."""
    if any((root/name).is_file() for name in ("corig.lock","corig.source.lock")):
        return []
    python=catalog.project_settings(root).get("python",{})
    if not isinstance(python,dict):
        raise ValueError("Expected a [python] table")
    paths=python.get("paths",[])
    assets=python.get("assets",[])
    if not isinstance(paths,list) or not all(isinstance(p,str) and p.strip() for p in paths):
        raise ValueError("Expected python.paths as a list of module directories")
    if not isinstance(assets,list) or not all(isinstance(p,str) and p.strip() for p in assets):
        raise ValueError("Expected python.assets as a list of shared static files or directories")
    if assets and not paths:
        raise ValueError("python.assets requires python.paths")
    return list(dict.fromkeys(paths))


def _dependency_target(root,declared):
    relative=Path(declared)
    if relative.is_absolute() or relative.drive or relative.root:
        raise ValueError(f"Use a relative python.paths entry for --copy: {declared}")
    return Path(os.path.abspath(root/relative))


def _workspace_dependencies(workspace,root,declared):
    """Resolve only declared module roots inside workspace and return copy-relative paths."""
    dependencies,issues,missing,outside=[],[],[],[]
    for name in declared:
        try:
            target=_dependency_target(root,name)
        except ValueError as error:
            issues.append(str(error)); continue
        if target==root or root.is_relative_to(target):
            issues.append(f"Declared python.paths dependency must be a dedicated directory, not the project or its parent: {name}")
            continue
        if not target.is_relative_to(workspace):
            (missing if not os.path.lexists(target) else outside).append(name)
            continue
        try:
            _reject_linked_route(workspace,target,"dependency")
        except ValueError as error:
            issues.append(f"{error} (use real directories inside the workspace, not symlinks or junctions)")
            continue
        if not os.path.lexists(target):
            missing.append(name); continue
        try:
            resolved=target.resolve(strict=True)
        except OSError:
            missing.append(name); continue
        if not resolved.is_relative_to(workspace):
            outside.append(name); continue
        if not resolved.is_dir():
            issues.append(f"Declared python.paths dependency is not a directory: {name}"); continue
        if resolved==root or resolved==workspace or root.is_relative_to(resolved):
            issues.append(f"Declared python.paths dependency must be a dedicated directory, not the project, workspace root or a parent: {name}")
            continue
        if resolved.is_relative_to(root):
            continue
        dependencies.append(resolved.relative_to(workspace))
    if missing:
        issues.append("Missing declared dependencies: "+_show_items(missing)+" (restore them or fix [python].paths in corig.toml)")
    if outside:
        issues.append("Dependencies outside workspace root: "+_show_items(outside)+" (choose --workspace-root DIR containing the project and these dependencies)")
    if issues:
        raise ValueError("; ".join(issues))
    return dependencies


def _validate_standalone_dependencies(root,declared):
    """Fail before copying when a standalone project declares missing, linked or external deps."""
    if not declared:
        return
    issues,missing,external=[],[],[]
    for name in declared:
        try:
            target=_dependency_target(root,name)
        except ValueError as error:
            issues.append(str(error)); continue
        if target==root or root.is_relative_to(target):
            issues.append(f"Declared python.paths dependency must be a dedicated directory, not the project or its parent: {name}")
            continue
        if not target.is_relative_to(root):
            if not os.path.lexists(target):
                missing.append(name)
            else:
                try:
                    _reject_link(target,"dependency")
                except ValueError as error:
                    issues.append(str(error))
                else:
                    external.append(name)
            continue
        try:
            _reject_linked_route(root,target,"project")
        except ValueError as error:
            issues.append(str(error)); continue
        if not os.path.lexists(target):
            missing.append(name); continue
        if not target.is_dir():
            issues.append(f"Declared python.paths dependency is not a directory: {name}")
    if missing:
        issues.append("Missing declared dependencies: "+_show_items(missing)+" (restore them or fix [python].paths in corig.toml)")
    if external:
        issues.append("Dependencies outside the project directory: "+_show_items(external)+" (pass --workspace-root DIR containing the project and these dependencies)")
    if issues:
        raise ValueError("; ".join(issues))


def stage_project_copy(source,output=None,*,workspace_root=None):
    """Copy a project and its declared dependencies at a stable workspace-relative layout."""
    raw=Path(source)
    if not raw.exists():
        raise FileNotFoundError(f"Project not found: {raw.absolute()}")
    _reject_link(raw)
    entry=catalog.project_entry(raw)
    root=entry.parent.resolve()
    if root==root.parent or root==Path.home().resolve():
        raise ValueError("Choose a dedicated project folder for --copy")
    explicit=workspace_root is not None
    if explicit:
        raw_workspace=Path(workspace_root)
        if not raw_workspace.exists():
            raise FileNotFoundError(f"Workspace root not found: {raw_workspace.absolute()}")
        _reject_link(raw_workspace,"workspace root")
        if not raw_workspace.is_dir():
            raise ValueError(f"Workspace root must be a directory: {raw_workspace.absolute()}")
        lexical_workspace=Path(os.path.abspath(raw_workspace))
        workspace=raw_workspace.resolve(strict=True)
        if workspace==workspace.parent or Path.home().resolve().is_relative_to(workspace):
            raise ValueError("Choose a dedicated workspace folder for --copy")
        lexical_source=Path(os.path.abspath(raw))
        if not lexical_source.is_relative_to(lexical_workspace):
            raise ValueError("Project directory must be inside the workspace root; choose --workspace-root DIR containing the project")
        _reject_linked_route(lexical_workspace,lexical_source,"project")
        if not root.is_relative_to(workspace):
            raise ValueError("Project directory must be inside the workspace root; choose --workspace-root DIR containing the project")
    else:
        workspace=root
    if output:
        destination=Path(output).resolve()
        if destination==root or destination.is_relative_to(root):
            raise _UnsafeCopyOutput("With --copy, keep --output outside the original project")
        if explicit and (destination==workspace or destination.is_relative_to(workspace)):
            raise _UnsafeCopyOutput("With --copy, keep --output outside the original project and workspace root")
    declared=_declared_dependency_paths(root)
    if explicit:
        dependencies=_workspace_dependencies(workspace,root,declared)
        project_relative=root.relative_to(workspace)
        selected=[(project_relative,"project"),*((relative,"dependency") for relative in dependencies)]
    else:
        _validate_standalone_dependencies(root,declared)
        project_relative=Path(".")
        selected=[(project_relative,"project")]
    temp=Path(tempfile.mkdtemp(prefix="corig-verify-"))
    try:
        copy_root=temp/"project"
        copied_roots=[]
        for relative,label in sorted(selected,key=lambda item:(len(item[0].parts),item[0].as_posix())):
            if any(relative==prior or relative.is_relative_to(prior) for prior in copied_roots):
                continue
            copied_roots.append(relative)
            destination=copy_root if relative==Path(".") else copy_root/relative
            if destination!=copy_root:
                destination.parent.mkdir(parents=True,exist_ok=True)
            source_path=root if label=="project" else workspace/relative
            _copy_plain_tree(source_path,destination,label)
        copied=copy_root/project_relative/entry.relative_to(root)
        if not copied.is_file():
            raise ValueError("Copied entry is missing")
        return temp,copied
    except Exception:
        shutil.rmtree(temp,ignore_errors=True)
        raise


STEPS_UTF8_ADVICE=("Only UTF-8 JSON is accepted (with or without a UTF-8 BOM). Ensure the sender emits UTF-8 bytes; "
                   "in PowerShell set $OutputEncoding and [Console]::OutputEncoding to UTF-8 before piping, or use "
                   "PowerShell 7's UTF-8 pipeline. Passing the original UTF-8 file with --steps FILE preserves its bytes.")


def _cli_error_info(error):
    """Stable structured fields for a failed verify stage; old message fields stay."""
    from wire import CliError
    if not isinstance(error,CliError):return None
    info={"code":error.code,"object":error.target,"allowed":error.allowed,"missing":error.missing,"correction":error.correction}
    info.update(error.details)
    return {key:value for key,value in info.items() if value is not None}


def _decode_steps_input(raw,label,source):
    """Decode steps bytes strictly and distinguish transport loss from CoRig decoding.

    Legacy/UTF-16 sender encodings and question-mark replacement are reported as
    sender-side problems, never silently repaired or executed. A decoding failure
    in CoRig remains a separate steps_decode_error with its byte offset.
    """
    import codecs
    from wire import CliError
    if raw.startswith((codecs.BOM_UTF16_LE,codecs.BOM_UTF16_BE)):
        raise CliError("steps_input_not_utf8",f"{label}: input has a UTF-16 BOM and is not UTF-8; the sender encoded the text differently. No steps were run. "+STEPS_UTF8_ADVICE,
                       target=label,allowed=["Send UTF-8 bytes on --steps -",f"Pass a UTF-8 file with --steps {source if source!='-' else 'FILE'}"],
                       missing=["UTF-8 encoded JSON bytes"],correction=(f"corig verify PROJECT --steps {source}" if source!="-" else "Set $OutputEncoding to UTF-8 before piping, or save the original JSON as UTF-8 and pass --steps FILE"),
                       option="--steps",details={"source":label,"encoding":"UTF-16 sender bytes; not decoded as steps","input_preserved":True})
    try:
        return raw.decode("utf-8-sig")
    except UnicodeDecodeError as error:
        offset=error.start;snippet=raw[offset:offset+4].hex()
        legacy=None
        try:
            candidate=raw.decode("gb18030")
            if any(ord(char)>127 for char in candidate):legacy="GBK/CP936"
        except UnicodeError:pass
        if legacy:
            code="steps_encoding_mismatch"
            reason=f"bytes at offset {offset} look like {legacy} text produced by the sender, not UTF-8"
        else:
            code="steps_decode_error"
            reason=f"invalid UTF-8 sequence at byte {offset} (hex {snippet})"
        raise CliError(code,f"{label}: {reason}; input is not valid UTF-8 JSON and no steps were run. "+STEPS_UTF8_ADVICE,
                       target=label,allowed=["Send UTF-8 bytes on --steps -",f"Pass a UTF-8 file with --steps {source if source!='-' else 'FILE'}"],
                       missing=["UTF-8 encoded JSON bytes"],correction=(f"corig verify PROJECT --steps {source}" if source!="-" else "Use a UTF-8 sender or pass the UTF-8 file path with --steps FILE"),
                       option="--steps",details={"source":label,"byte_offset":offset,"input_encoding":"not valid UTF-8","likely_sender_encoding":legacy,"input_preserved":True}) from error


def prepare_temporary_steps(o):
    """Read one --steps JSON source and stage its canonical form for the worker."""
    from wire import CliError
    source=getattr(o,"step_file",None)
    if source is None:return None
    if not str(source).strip():
        raise CliError("steps_path_invalid","Invalid --steps path: expected a nonempty file path or '-'",
                       target=str(source),allowed=["corig verify PROJECT --steps FILE","corig verify PROJECT --steps -"],missing=["nonempty --steps path or -"],
                       correction="corig verify PROJECT --steps FILE",option="--steps")
    stdin=str(source)=="-"
    label="stdin" if stdin else str(source)
    path=None if stdin else Path(source).absolute()
    try:
        raw=sys.stdin.buffer.read() if stdin else path.read_bytes()
    except UnicodeEncodeError as error:
        # sys.stdin was replaced by a text-only stream; encoding it is not our input.
        raise CliError("steps_read_error",f"Cannot read steps from {label}: {error}",target=label,allowed=["Pass a UTF-8 file with --steps FILE"],missing=["binary stdin"],correction="corig verify PROJECT --steps FILE",option="--steps") from error
    except OSError as error:
        base=Path.cwd()
        if stdin:
            message=f"Cannot read steps from stdin: {error}"
            correction="Provide JSON on stdin, or pass a UTF-8 file with --steps FILE"
        else:
            message=f"Cannot read steps from {label}: {error}. The path resolved to {path} against base {base}."
            correction=f"Check that the UTF-8 steps file exists at {path} or pass an absolute path"
        raise CliError("steps_read_error",message,target=str(path) if path is not None else label,
                       allowed=[f"corig verify PROJECT --steps {path if path is not None else 'FILE'}"],missing=["readable steps file"],
                       correction=correction,option="--steps",details={"source":label,"resolved":str(path) if path is not None else None,"base":str(base) if not stdin else None}) from error
    text=_decode_steps_input(raw,label,source)
    try:
        steps=parse_steps(text,label)
    except ValueError as error:
        # Validation messages come from the shared steps parser; keep them verbatim
        # and add an actionable envelope without modifying the source file.
        raise CliError("steps_invalid_steps",str(error),target=label,allowed=[f"corig verify PROJECT --steps {'-' if stdin else path}"],
                       missing=["valid nonempty JSON array of [action, target, ...] steps"],correction=f"Fix the JSON at the reported location and rerun corig verify PROJECT --steps {'-' if stdin else path}",
                       option="--steps",details={"source":label}) from error
    canonical=json.dumps(steps,ensure_ascii=False,sort_keys=True,separators=(",",":"),allow_nan=False)
    digest=hashlib.sha256(canonical.encode("utf8")).hexdigest()
    temp=Path(tempfile.mkdtemp(prefix="corig-steps-"))
    try:
        path_out=temp/"steps.json"
        path_out.write_text(canonical,"utf8")
        o.temporary_steps=steps
        o.steps_sha256=digest
        o.temporary_steps_file=str(path_out)
        return temp
    except Exception:
        shutil.rmtree(temp,ignore_errors=True)
        raise



def verify_project(o,exe,start,request):
    """Project the final CLI response only. Saved evidence and its hashes stay complete."""
    short=getattr(o,"summary_only",False)
    if short and getattr(o,"details",False):raise ValueError("Choose --summary-only or --details")
    issues=bool(getattr(o,"issues",False))
    if issues:
        # Validate the real options first, then ask summarize() for every row.
        # --issues only selects the view; it must not change counted steps or
        # evidence/reuse identity. Filtering happens after totals are known.
        validate_review(o)
        o=copy.copy(o);o.issues=False
    result=_stage_review(o,exe,start,request)
    page=getattr(o,"failure_page",None)
    if not page and not getattr(o,"details",False) and len(result.get("failures",[]))>10:
        page=1
    if page and result.get("failures"):
        offset=(page-1)*10
        result["failure_page"]=dict(number=page,total=len(result["failures"]),limit=10,
                                    entries=result.pop("failures")[offset:offset+10])
    # Count recorded steps before any view projection. A failed assertion is not a
    # recorded step; use the same rows persisted in manifest.json as the truth.
    if isinstance(result.get("reports"),list):
        result["steps_count"]=sum(_recorded_step_counts(row) for row in result["reports"] if isinstance(row,dict))
    if getattr(o,"details",False) or "verdict" not in result:
        return result
    return _project_verify_receipt(result,short=short,issues=issues)


def _recorded_step_counts(row):
    """Keep complete counts before any step preview or report filtering."""
    steps=row.get("steps")
    row["steps_count"]=len(steps) if isinstance(steps,list) else 0
    asserted=row.get("asserted")
    if isinstance(asserted,list) and len(asserted)>=8:
        row["asserted_count"]=len(asserted)
    return row["steps_count"]


def _project_verify_receipt(result,*,short,issues):
    """Select receipt detail after persistence and full pass/fail accounting."""
    if short or issues:
        result["reports"]=[r for r in result.get("reports",[]) if r["verdict"]!="passed"]
        result["report_mode"]="issues"
    if isinstance(result.get("steps"),list):
        _recorded_step_counts(result)
    elif isinstance(result.get("asserted"),list) and len(result["asserted"])>=8:
        result["asserted_count"]=len(result["asserted"])
    for row in [result,*result.get("reports",[])]:
        compact_diagnostics(row)
        if row is result:continue
        if result.get("evidence"):
            for key in ("files_sha256","context_sha256","evidence","coverage_layers"):
                row.pop(key,None)
            if row.get("verdict") in ("passed","partial"):
                _compact_success_report(row)
        if row.get("verdict")=="passed":
            # The parent already carries the full count, page index and proof.
            for key in ("errors","examples","warnings","issue_types","failed_stages",
                        "failed_reports","failed_pages","errors_count","affected_pages","affected_controls"):
                if not row.get(key):row.pop(key,None)
            if result.get("evidence"):
                for key in ("scope","output","visited_pages","unvisited_pages","steps_sha256"):
                    row.pop(key,None)
        if short:
            for key in ("warnings","scope","visited_pages","examples","output","evidence"):
                row.pop(key,None)
            row.pop("steps",None)
    return result


_COMPACT_REPORT_FIELDS=("ok","verdict","scenario","exercise","pages","asserted","asserted_count","unverified",
                         "unverified_reasons","capture_stable","capture_retries","layers","steps_count",
                         "steps","steps_detail","registered","source_sha256","warnings","errors","examples")


def _compact_success_report(row):
    """Keep per-report proof/identity/locators; aggregate facts live at the root.

    The sealed manifest and --details remain unabridged. Passed and partial
    receipts therefore need not repeat the root coverage, counts, evidence,
    sizes or grouped gaps. Child source/verdict/ok stay for Lab proof checks.
    Warnings stay as lists of {code,id,region}; only prose fields
    are omitted from the default view, so quality risk is never dropped to fit.
    The registered exercise/scenario structure requested by --registered is
    caller data, not prose diagnostics, and stays complete.
    """
    for key in list(row):
        if key not in _COMPACT_REPORT_FIELDS:row.pop(key,None)
    for key in ("unverified_reasons","errors","examples"):
        if key in row and not row[key]:row.pop(key,None)
    if row.get("exercise") is None:row.pop("exercise",None)


def compact_diagnostics(row):
    """Keep useful indexes in receipts. The manifest carries full measurements."""
    row.pop("usability",None)
    row.pop("advice",None)
    row.pop("measurements",None)
    row.pop("panel_diagnostics",None)
    for field in ("warnings",):
        if isinstance(row.get(field),list) and row[field]:
            row[field]=[{k:v for k,v in item.items() if k in ("code","id","region")}
                        if isinstance(item,dict) else item for item in row[field]]
    if row.get("examples"):
        row["examples"]=[{k:v for k,v in item.items() if k in ("file","size","stage","error","message")}
                         if isinstance(item,dict) else item for item in row["examples"]]
    if len(row.get("steps") or [])>=8:
        row["steps"]=row["steps"][:3]
        row["steps_detail"]="First 3; see manifest.json or --details"
    asserted=row.get("asserted")
    if isinstance(asserted,list) and len(asserted)>=8:
        row["asserted"]=asserted[:3]


def _stage_review(o,exe,start,request):
    """Stage optional project/steps copies, run verification, and always clean them up."""
    validate_review(o)
    from verification.result import coverage
    project_temp=None
    steps_temp=None
    try:
        if getattr(o,"copy",False):
            try:
                project_temp,entry=stage_project_copy(o.entry,o.output,workspace_root=getattr(o,"workspace_root",None))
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
                info=_cli_error_info(error)
                if info is not None:
                    row["error_info"]=info
                    # Make the contract visible in failure previews as well as the
                    # full report without changing failed/failures counting.
                    for example in row.get("examples",[]):
                        if isinstance(example,dict):example.update({k:v for k,v in info.items() if k!="correction" or isinstance(v,str)})
                if o.output:
                    o.output.mkdir(parents=True,exist_ok=True)
                    (o.output/"manifest.json").write_text(json.dumps([row]),"utf8")
                summary=summarize([row],digest,o)
                if info is not None:
                    summary["error_info"]=info
                    for failure in summary.get("failures",[]):
                        if isinstance(failure,dict) and failure.get("kind")=="stage":failure.update(info)
                    for report in summary.get("reports",[]):
                        if isinstance(report,dict):report["error_info"]=info
                return summary
        return _verify_project(o,exe,start,request)
    finally:
        remaining=[]
        if steps_temp and not _remove_copy_temp(steps_temp):remaining.append(steps_temp)
        if project_temp and not _remove_copy_temp(project_temp):remaining.append(project_temp)
        if remaining:
            raise RuntimeError("Could not remove temporary verification copy: "+", ".join(str(path) for path in remaining))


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
    if getattr(o,"page_request",None)=="list":
        return _list_pages(o,entry,digest,context,exe,start,request)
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


def _list_pages(o,entry,digest,context,exe,start,request):
    """Enumerate declared and dynamically reachable pages without retaining evidence."""
    from verification.result import coverage
    try:
        require_check(entry)
    except Exception as error:
        row=dict(failed_report("static",error,[]),source_sha256=digest,context_sha256=context)
        row["layers"]=coverage(row)
        return summarize([row],digest,o)
    os.environ["CORIG_PREVIEW"]="1"
    for name in ("CORIG_SCENARIO","CORIG_REPLAY","CORIG_EXERCISE",TEMPORARY_STEPS_ENV,TEMPORARY_STEPS_DIGEST_ENV):
        os.environ.pop(name,None)
    info=start(exe,entry,True,False)
    try:
        configure_viewport(o,info,request)
        result=review(o,info["app"],request)
    finally:
        request(info["app"],op="stop")
    result.update(source_sha256=digest,context_sha256=context,executed=0,reused_reports=0,reused=False)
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
    if o.op=="ui" and o.changed and getattr(o,"pages",None) is None and not getattr(o,"responsive",False) and not o.scenario and not o.replay and not o.output:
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


def _live_control_verbs(row):
    """Interaction verbs wired to this control kind by the native UI controller."""
    kind=str(row.get("kind") or "").casefold()
    direct=[]
    if kind in ("button","link","toggle_button","hold_button"):
        direct=["click"]
    if kind in ("number","text","password","textarea","search","email","url","date","time",
                "color","checkbox","radio","switch","slider","file","segmented","choice"):
        direct=["set"]
    if kind=="select":direct=["set","select"]
    if kind in ("table","list","tree"):direct=["select"]
    return [*direct,*[action for action in UI_GESTURE_ACTIONS if action not in direct]]


def _live_ui_inventory(app,request):
    """Read-only control and composite facts shared by lookup diagnostics."""
    tree=request(app,op="ui",action="tree",include_hidden=True)
    controls=[row for row in tree.get("controls",[]) if isinstance(row,dict)]
    composites=[row for row in tree.get("composites",[]) if isinstance(row,dict)]
    return controls,composites


def _live_ui_rows(app,request):
    """Read-only control inventory used only to explain a rejected live verb."""
    return _live_ui_inventory(app,request)[0]


def _unknown_live_control(app,target,request,rows=None,composites=None,error=None):
    from wire import CliError
    if rows is None or composites is None:
        rows,composites=_live_ui_inventory(app,request)
    ids=[str(row.get("id")) for row in (*rows,*composites) if row.get("id") is not None]
    from difflib import get_close_matches
    suggestions=get_close_matches(str(target),ids,n=5,cutoff=0.35)
    discovery=f"corig ui tree --app {app}"
    explain=f"corig ui explain CONTROL_ID --app {app}"
    message=f"Unknown control {target!r} in instance {app}; it was not operated."
    if suggestions:message+=" Similar ids: "+", ".join(suggestions)+"."
    return CliError("unknown_control",message,target=str(target),
                    allowed=[discovery,explain,"corig list"],missing=["an existing control id in this instance"],
                    correction=discovery,option="target",
                    details={"app":app,"available":ids[:32],"suggestions":suggestions,"caused_by":str(error) if error else None})


def _reject_ui_verb(o,request):
    """Unknown verbs and wrong target modes never issue a mutating runtime command."""
    from wire import CliError, INTERNAL_UI_ACTIONS
    action=o.action
    target=o.target
    if action in INTERNAL_UI_ACTIONS and o.app:
        # Traversal sends these transport-only operations to the hidden app; they
        # are never advertised as user verbs and are not sent here without --app.
        return
    if action not in (*LIVE_UI_ACTIONS,*OFFLINE_UI_ACTIONS,*DISCOVERY_UI_ACTIONS):
        if o.app:
            rows,composites=_live_ui_inventory(o.app,request)
            if target:
                found=[row for row in rows if row.get("id")==target]
                if found:
                    row=found[0];allowed=_live_control_verbs(row)
                    raise CliError("unknown_ui_action",f"Unknown ui action {action!r} for control {target!r} ({row.get('kind','unknown')}); available verbs: {', '.join(allowed) or 'none'}",
                                   target=target,allowed=allowed,missing=[],correction=f"corig ui explain {target} --app {o.app}",option="action",
                                   details={"app":o.app,"action":action,"kind":row.get("kind")})
                composite=next((row for row in composites if row.get("id")==target),None)
                if composite is not None:
                    allowed=[]
                    for item in composite.get("actions",[]):
                        name=item if isinstance(item,str) else item.get("name") if isinstance(item,dict) else None
                        if isinstance(name,str) and name not in allowed:allowed.append(name)
                    allowed.extend(name for name in ("explain","reveal") if name not in allowed)
                    kind=composite.get("kind","composite")
                    return_error=CliError("unknown_ui_action",f"Unknown ui action {action!r} for composite target {target!r} ({kind}); available verbs: {', '.join(allowed) or 'none'}",
                                   target=target,allowed=allowed,missing=["a supported verb for this composite target"],correction=f"corig ui explain {target} --app {o.app}",option="action",
                                   details={"app":o.app,"action":action,"kind":kind,"component":composite.get("component"),"slot":composite.get("slot")})
                    raise return_error
                raise _unknown_live_control(o.app,target,request,rows=rows,composites=composites)
            raise CliError("unknown_ui_action",f"Unknown ui action {action!r} for instance {o.app}; available actions: {', '.join(LIVE_UI_ACTIONS)}",
                           target=action,allowed=list(LIVE_UI_ACTIONS),missing=[],correction=f"corig ui tree --app {o.app}",option="action",
                           details={"app":o.app,"action":action})
        allowed=list(dict.fromkeys([*LIVE_UI_ACTIONS,*OFFLINE_UI_ACTIONS,*DISCOVERY_UI_ACTIONS]))
        raise CliError("unknown_ui_action",f"Unknown ui action {action!r}; choose a live, offline review or discovery action. Run corig ui --help for syntax.",
                       target=action,allowed=allowed,missing=[],correction="corig ui --help",option="action",details={"action":action})
    if o.app:
        if action in DISCOVERY_UI_ACTIONS:return
        if action not in LIVE_UI_ACTIONS:
            if action=="review": correction=f"corig ui review {target or 'PROJECT_PATH'} --quick"
            elif action=="capture": correction=f"corig ui capture {target or 'PROJECT_PATH'} --output NEW_DIR"
            else: correction=f"corig ui {action} {target or 'PROJECT_PATH'}"
            raise CliError("offline_action_with_instance",f"ui {action} is an offline project operation, not a live-instance action; omit --app and pass a project path (received --app {o.app}).",
                           target=str(target or o.app),allowed=[correction],missing=["project path instead of --app"],correction=correction,option="--app",
                           details={"app":o.app,"action":action,"target":target,"required_mode":"offline project"})
        return
    # "check" is dual-homed: live with --app above, offline project review without it.
    # Only live-only verbs demand a running instance here.
    if action in LIVE_UI_ACTIONS and action not in OFFLINE_UI_ACTIONS:
        offline=(f"corig ui {action} {target}" if action in ("check",) and target else f"corig ui review {target} --quick" if target else "corig ui review PROJECT_PATH --quick")
        message=f"ui {action} is a live-instance action and requires --app ID; no instance was addressed and nothing ran."
        if target:message+=f" To check project {target!r} offline use {offline}."
        if o.packaged:
            message+=" This packaged application can only inspect a running instance; offline project review needs the development CLI."
            allowed=["corig list",f"corig ui {action} --app INSTANCE_ID"]
            correction="corig list"
        else:
            allowed=[f"corig ui {action} --app INSTANCE_ID",*([offline] if target else ["corig list"])]
            correction=offline if target else "corig list"
        raise CliError("requires_running_instance",message,target=str(target or action),allowed=allowed,
                       missing=["--app ID of a running instance"],correction=correction,option="--app",
                       details={"action":action,"target":target,"required_mode":"running instance"})
    if action not in OFFLINE_UI_ACTIONS:
        # catalog/describe already returned via describe_api.
        return
    if o.packaged:
        raise CliError("offline_cli_unavailable",f"ui {action} is an offline project operation unavailable in this packaged application; nothing ran.",
                       target=str(target or action),allowed=["corig list"],missing=["running packaged instance for live inspection"],
                       correction="corig list",option="--app",details={"action":action,"target":target,"required_mode":"development CLI"})
    if not target:
        correction=f"corig ui {action} PROJECT_PATH"
        if action=="capture":correction+=" --output NEW_DIR"
        raise CliError("missing_project_path",f"ui {action} reviews a project offline and needs its entry or project path as TARGET; received none.",
                       target=action,allowed=[correction],missing=["project entry file or project directory"],correction=correction,option="target",
                       details={"action":action})


def preview_ui(o,exe,start,request):
    from wire import CliError
    # Plain preview shares startup but has no UI verb or target.
    if o.op=="ui":
        _reject_ui_verb(o,request)
    if o.op=="ui" and o.app:
        if o.action in DISCOVERY_UI_ACTIONS:return describe_api(o)
        try:
            report=request(o.app,op="ui",action=o.action,target=o.target,value=o.value,size=o.size,include_hidden=o.include_hidden)
        except CliError:raise
        except ValueError as error:
            # Native WebView may wrap composite diagnostics as "Error: composite...".
            # Normalize them first; their nested code/object must never collapse into
            # the generic ui_action_failed envelope.
            from wire import composite_cli_error
            diagnosed=composite_cli_error(error,target=o.target,app=o.app,action=o.action)
            if diagnosed is not None:raise diagnosed from error
            # Map a fatal native lookup message back to actual controls/verbs using a
            # read-only inventory. Never retry the action with another verb or target.
            if o.target and not str(o.target).startswith("composite:"):
                rows=_live_ui_rows(o.app,request)
                found=[row for row in rows if row.get("id")==o.target]
                if not found:raise _unknown_live_control(o.app,o.target,request,rows=rows,error=error) from error
                row=found[0];allowed_verbs=_live_control_verbs(row)
                if o.action not in allowed_verbs and o.action not in ("tree","check"):
                    raise CliError("ui_action_not_supported",f"ui {o.action} is not available for control {o.target!r} ({row.get('kind','unknown')}): {error}. Available verbs: {', '.join(allowed_verbs)}",
                                   target=o.target,allowed=allowed_verbs,missing=[],correction=f"corig ui explain {o.target} --app {o.app}",option="action",
                                   details={"app":o.app,"action":o.action,"kind":row.get("kind"),"native_error":str(error)}) from error
                raise CliError("ui_action_failed",str(error),target=o.target,allowed=allowed_verbs,
                               missing=["an operable control accepting the requested input"],correction=f"corig ui explain {o.target} --app {o.app}",
                               option="target",details={"app":o.app,"action":o.action,"kind":row.get("kind")}) from error
            raise CliError("ui_action_failed",str(error),target=str(o.target or o.app),allowed=[f"corig ui tree --app {o.app}"],
                           missing=[],correction=f"corig ui tree --app {o.app}",option="target",
                           details={"app":o.app,"action":o.action}) from error
        if o.action=="check":
            return dict(ok=not report["issues"],issues=report["issues"],warnings=report.get("warnings",[]),
                        unverified=report.get("unverified",[]),
                        unverified_reasons=report.get("unverified_reasons",[]),not_active=report.get("not_active",[]),
                        inactive_tabs=report.get("inactive_tabs",[]),panel_states=report.get("panel_states",{}),
                        **{key:report[key] for key in ("measurements","panel_diagnostics") if key in report})
        return report
    if o.op=="ui" and (getattr(o,"pages",None) is not None or getattr(o,"all_pages",False) or getattr(o,"traverse_all",False)):
        traversal.validate_options(o,ui=True)
        if o.action in ("review","capture","check"):
            traversal.configure_review(o,catalog.project_entry(Path(o.target)))
    preview_replay=getattr(o,"replay",None); preview_scenario=getattr(o,"scenario",None)
    if preview_replay and preview_scenario:
        raise ValueError("Choose one scenario or replay")
    if o.op=="ui" and o.action=="capture" and not o.output:
        from wire import CliError
        raise CliError("missing_output",f"ui capture needs --output pointing to a new folder for project {o.target!r}; received none.",
                       target=str(o.target),allowed=[f"corig ui capture {o.target} --output NEW_DIR"],missing=["--output new folder"],correction=f"corig ui capture {o.target} --output NEW_DIR",option="--output",details={"action":"capture"})

    os.environ["CORIG_PREVIEW"]="1"
    os.environ["CORIG_SCENARIO"]="replay" if preview_replay else preview_scenario or ""
    if preview_replay:
        os.environ["CORIG_REPLAY"]=str(preview_replay.resolve(strict=True))
    if getattr(o,"op",None) in ("preview","run"):
        project=getattr(o,"entry",None) or getattr(o,"script",None)
        if project is None:raise ValueError("Supply a project entry or script")
    else:
        project=Path(o.target)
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
                from hashlib import sha256
                from lifecycle import atomic, record_setting
                atomic(cache_key,result)
                record_setting(cache_key,sha256(json.dumps(result).encode()).hexdigest())
            return result
        finally:
            request(info["app"],op="stop")
    finally:
        os.environ.pop(TEMPORARY_STEPS_ENV,None)
        os.environ.pop(TEMPORARY_STEPS_DIGEST_ENV,None)
