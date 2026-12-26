"""Summarize scenario results without losing partial failures."""
import copy
import json



def failed_report(stage,error,steps):
    """Keep partial progress even when a scenario never reaches its first paint."""
    lines=str(error).splitlines()
    message=lines[0]+" "+lines[-1] if len(lines)>1 and "Traceback" in str(error) else str(error)
    return dict(ok=False,stage=stage,steps=steps,verdict="failed",coverage="partial",pages=0,
                failed=1,failed_pages=0,issue_count=0,issue_types={},failed_stages=1,failed_reports=1,
                examples=[dict(error=message[-1000:])],unverified=[stage],unverified_reasons=[],
                errors=[],errors_count=0,state_trusted=True,page_failures=[])



ASSERTED_ACTIONS = ("state","wait_state","visible","hidden","locked","enabled","value","style",
                    "wait_value","wait_visible","wait_hidden","wait_locked","wait_enabled","wait_style","file",
                    "delta","same","changed")
INTERACTION_ACTIONS = ("click","set","select","hover","focus","key","drag","scroll")
BUSINESS_ACTIONS = ("state","wait_state","delta","same","changed")

COVERAGE_LAYER_ORDER=("static","ui","visual","interaction","business","data_export","delivery","hardware")
_COVERAGE_LAYER_ALIASES={"static":"static","layout":"ui","ui":"ui","visual":"visual",
                         "interaction":"interaction","business":"business","data":"data_export",
                         "data_export":"data_export","delivery":"delivery","hardware":"hardware"}
_COVERAGE_POSITIVE={"verified","inspected","captured","asserted","executed"}
# Public coverage vocabularies: the single source Lab/tests import so the
# covered sets cannot drift (business/data share COVERAGE_ASSERTED).
COVERAGE_POSITIVE=_COVERAGE_POSITIVE
COVERAGE_ASSERTED=("asserted","verified")


def _coverage_row_layers(row):
    """Normalize public per-report layers without inventing missing evidence."""
    normalized={}
    raw=row.get("layers") if isinstance(row,dict) else None
    if not isinstance(raw,dict) and isinstance(row,dict):
        try:
            raw=coverage(dict(row,pages=row.get("pages",0)))
        except (KeyError,TypeError,ValueError):
            raw={}
    for key,value in (raw or {}).items():
        target=_COVERAGE_LAYER_ALIASES.get(key)
        if target and isinstance(value,str):normalized[target]=value
    return normalized


def _combine_layer_status(values):
    """Merge only same-scope evidence; mixed or absent evidence never becomes positive."""
    values=[value for value in values if isinstance(value,str)]
    if not values:return "uncovered"
    if "failed" in values:return "failed"
    positive=[value for value in values if value in _COVERAGE_POSITIVE]
    uncovered=any(value not in _COVERAGE_POSITIVE and value!="not_applicable" for value in values)
    if not positive:
        return "not_applicable" if all(value=="not_applicable" for value in values) else "uncovered"
    if uncovered:return "partial"
    unique=set(positive)
    return positive[0] if len(unique)==1 else "partial"


def coverage_layers(rows, *, request_complete=False, failed_layers=()):
    """Top-level compact overlay for this request only, never whole-project completion."""
    normalized=[_coverage_row_layers(row) if isinstance(row,dict) else {} for row in rows]
    statuses={}
    for key in COVERAGE_LAYER_ORDER:
        statuses[key]=_combine_layer_status([row[key] for row in normalized if key in row])
        if key in failed_layers:statuses[key]="failed"
    overlay=dict(version=1,applies_to="request_scope",project_completion="not_evaluated",
                 request_complete=bool(request_complete),**statuses)
    return _finalize_overlay(overlay)


def _finalize_overlay(overlay):
    for key in COVERAGE_LAYER_ORDER:overlay.setdefault(key,"uncovered")
    overlay["business_complete"]=overlay["business"] in ("asserted","verified") and overlay["data_export"] in ("asserted","verified")
    return overlay


def _rendered_layers(results, report, output, error_entries):
    """UI review has visual/layout evidence only; screenshots never imply business coverage."""
    if any(isinstance(row.get("layers"),dict) for row in results if isinstance(row,dict)):
        overlay=coverage_layers(results,request_complete=report["verdict"]=="passed",
                                failed_layers=("ui",) if error_entries else ())
    else:
        overlay=coverage_layers([],request_complete=False)
        overlay["ui"]="failed" if error_entries else "inspected" if results else "uncovered"
        overlay["visual"]="captured" if results and output else "uncovered"
        if error_entries and overlay["ui"]!="failed":overlay["ui"]="failed"
    if report["failed_pages"]:overlay["ui"]="failed"
    overlay["request_complete"]=bool(report["verdict"]=="passed")
    if overlay["ui"] in _COVERAGE_POSITIVE and (report["unverified"] or report["unverified_reasons"] or report["not_covered"]):
        overlay["ui"]="partial"
    return _finalize_overlay(overlay)


def coverage(row):
    """Never infer successful business, file or standalone tests from rendered pages."""
    actions={s.get("action") for s in row.get("steps",())}
    visual=bool((row["pages"] and row.get("output")) or actions&{"style","wait_style"})
    stages=dict(static=row.get("stage")!="static",business=bool(actions&set(BUSINESS_ACTIONS)),
                interaction=bool(actions&set(INTERACTION_ACTIONS)),
                layout=bool(row["pages"]),visual=visual,
                data="file" in actions)
    result={k:"verified" if covered else "uncovered" for k,covered in stages.items()}
    for key in ("business","data"):
        if stages[key]:result[key]="asserted"
    if stages["interaction"]:result["interaction"]="executed"
    if stages["layout"]:result["layout"]="inspected"
    if stages["visual"]:
        result["visual"]="captured" if row["pages"] and row.get("output") else "asserted"
    row["asserted"]=[s["step"] for s in row.get("steps",()) if s.get("action") in ASSERTED_ACTIONS]
    result["delivery"]="not_applicable"
    result["hardware"]="uncovered"
    if row["verdict"]=="failed":
        stage=row.get("stage","layout")
        result[{"startup":"business","render":"visual"}.get(stage,stage)]="failed"
    return result


def _sequence(value):
    return tuple(value) if isinstance(value,(list,tuple)) else (value,)


def scope_parts(row):
    """Project, runtime instance, scenario, display and appearance shared by one scope."""
    capture=row.get("capture") if isinstance(row.get("capture"),dict) else {}
    theme=row.get("resolved_theme") or row.get("theme")
    language=row.get("resolved_language") or row.get("language")
    scope=row.get("scope") if isinstance(row.get("scope"),dict) else {}
    return (row.get("source_sha256"),row.get("context_sha256"),row.get("app") or capture.get("app"),
            row.get("pid"),row.get("hwnd"),
            row.get("scenario"),row.get("exercise"),row.get("steps_sha256"),
            row.get("pages_sha256") or scope.get("pages_sha256"),
            row.get("requested_size"),_sequence(row.get("size")),row.get("pixel_ratio"),
            theme,language,row.get("locale"))


def business_path(row):
    """Business pages (root, tabs, modes, declared views) leading to one observation.

    Drawers and regions are disclosure/visibility states of the same business
    page, so opening one never creates a different business page identity.
    """
    path=row.get("business_path")
    if isinstance(path,(list,tuple)) and all(isinstance(item,str) for item in path):
        return tuple(path)
    page=row.get("page") if isinstance(row.get("page"),dict) else {}
    page_id=page.get("id");kind=page.get("kind")
    if kind=="root" or page_id=="main":return ("main",)
    if isinstance(page_id,str) and kind in ("tab","mode","view"):
        parent=page.get("parent")
        if isinstance(parent,str) and parent!="main":
            if parent.startswith(("tab:","mode:","view:")):return ("main",parent,page_id)
        return ("main",page_id)
    if kind in ("drawer","region"):
        parent=page.get("parent")
        if isinstance(parent,str) and parent!="main" and parent.startswith(("tab:","mode:","view:")):
            return ("main",parent)
        return ("main",)
    return ("main",page_id) if isinstance(page_id,str) and page_id else ("main",)


def navigation_scope(row):
    """Tab IDs identify containers within a rendered view, including its nested tabs.

    A tab visit extends the route. Keep its declaring view ancestry, while allowing
    the selected child to satisfy the parent's inactive-tab observation.
    """
    return scope_parts(row) + (tuple(key for key in business_path(row) if key.startswith("view:")),)


def restoration_failure(report):
    """A failed scroll rollback invalidates the whole observation, even during discovery."""
    targets = sorted({str(item.get("id") or "unknown") for item in report.get("issues", ())
                      if item.get("code") == "scroll_probe_restore_failed"})
    if targets:
        return "scroll_probe_restore_failed: " + ", ".join(targets)


def scope_key(row):
    """Identity of one verification scope for panel coverage.

    Active tabs/modes and the selected tab route are part of the identity so two
    tab or mode pages never fill each other's gaps just because a panel name is
    shared. Revealing a drawer or region keeps the route, so its later probe can
    fill the collapsed panel recorded on the same page.
    """
    # Active tab/mode identity lives in the business path itself (tab:/mode:/view:
    # page ids). Raw active_tabs is deliberately not used here: a collapsed region or
    # drawer can hide whole chrome groups, and that disclosure state must stay in the
    # same business navigation scope so revealing it can still fill structural gaps.
    return scope_parts(row)+(business_path(row),_sequence(row.get("tabs")))


def fill_later_probes(results):
    """Let a later probe fill an earlier unverified panel inside the same verification scope.

    Real gaps and structural hidden panels both need a later probe in the same base
    identity, business page path, navigation route and appearance. Rows are modified
    in place (callers pass copies) and original observations stay available. Earlier
    probes never clear a later problem.
    """
    def child_items(state):
        children=state.get("children") if isinstance(state,dict) else None
        if isinstance(children,dict):return [(str(key),value) for key,value in children.items() if isinstance(value,dict)]
        if isinstance(children,list):
            return [(str(value.get("id") or value.get("control_id")),value) for value in children
                    if isinstance(value,dict) and (value.get("id") or value.get("control_id"))]
        return []

    def covered_names(row):
        """Only an intact paint/witness row may close a same-scope panel or child gap."""
        if not isinstance(row,dict) or row.get("identity_verified") is False:return set()
        states=row.get("panel_states") if isinstance(row.get("panel_states"),dict) else {}
        reasons=[item.get("panel") for item in (row.get("unverified_reasons") or []) if isinstance(item,dict)]
        reason_controls=[item.get("control") for item in (row.get("unverified_reasons") or []) if isinstance(item,dict) and isinstance(item.get("control"),str)]
        issues=[item.get("id") for item in (row.get("issues") or []) if isinstance(item,dict)]
        bad_codes={item.get("code") for item in (row.get("issues") or []) if isinstance(item,dict)}
        if "supplement_identity_changed" in bad_codes:return set()
        def probes(name,state):
            return (isinstance(state,dict) and state.get("coverage")=="probed"
                    and name not in reasons and name not in reason_controls
                    and not any(ident==name or str(ident).startswith(name+".") for ident in issues if ident))
        covered=set()
        for name,state in states.items():
            if not isinstance(name,str) or not isinstance(state,dict):continue
            children=child_items(state)
            def child_ok(child_state):
                return (child_state.get("coverage")=="probed" or
                        (child_state.get("coverage")=="not_covered" and child_state.get("reason")=="disclosure_collapsed"))
            if probes(name,state) and all(child_ok(child_state) for _,child_state in children):
                covered.add(name)
                for child,child_state in children:
                    if child_state.get("coverage")=="probed" and probes(child,child_state):covered.add(child)
            elif children:
                # A parent gap never hides a child that was independently probed in the same scope.
                for child,child_state in children:
                    if probes(child,child_state):covered.add(child)
        return covered

    later_nav=[None]*len(results)
    probed_nav={}
    for index in range(len(results)-1,-1,-1):
        row=results[index];nav=scope_key(row)
        later_nav[index]=frozenset(probed_nav.get(nav,()))
        covered=covered_names(row)
        if covered:probed_nav[nav]=probed_nav.get(nav,set())|covered
    for index,row in enumerate(results):
        covered_nav=later_nav[index]
        reasons=[item for item in (row.get("unverified_reasons") or [])
                 if not (isinstance(item,dict) and item.get("panel") in covered_nav
                         and (not item.get("control") or item.get("control") in covered_nav))]
        blocked=set()
        for item in reasons:
            if not isinstance(item,dict):continue
            for key in (item.get("panel"),item.get("control")):
                if not isinstance(key,str) or not key:continue
                parts=key.split(".")
                for end in range(1,len(parts)+1):blocked.add(".".join(parts[:end]))
        row["unverified"]=[name for name in (row.get("unverified") or [])
                           if name in blocked or name not in covered_nav]
        row["unverified_reasons"]=reasons
    return results


def _issue_breakdown(issues):
    types={};controls=[];control_keys=[];count=0
    for issue in issues or []:
        if not isinstance(issue,dict):continue
        count+=1
        code=str(issue.get("code") or "unknown")
        types[code]=types.get(code,0)+1
        ident=issue.get("id")
        if isinstance(ident,str) and ident and ident not in controls:controls.append(ident)
        if isinstance(ident,str) and ident:
            key=[ident,issue.get("role"),issue.get("clips")]
            if key not in control_keys:control_keys.append(key)
    return count,types,controls,control_keys


def _page_message(file,page_id,issues):
    parts=[str(issue.get("code",issue))+" "+str(issue.get("id","")) for issue in (issues or []) if isinstance(issue,dict)]
    label=file or page_id or "page"
    text=f"{label}: "+", ".join(parts) if parts else f"{label}: layout problem"
    return text[-1000:]


def _page_failure(item):
    issues=item.get("issues") if isinstance(item.get("issues"),list) else []
    count,types,controls,control_keys=_issue_breakdown(issues)
    page=item.get("page") if isinstance(item.get("page"),dict) else {}
    page_id=str(page.get("id") or item.get("page_id") or "")
    file=item.get("file")
    message=_page_message(file,page_id,issues)
    capture=item.get("capture") if isinstance(item.get("capture"),dict) else {}
    return dict(kind="page",page=page_id,file=file,issue_count=count,issue_types=types,controls=controls,control_keys=control_keys,
                error=message,summary=message,business_path=item.get("business_path"),
                app=capture.get("app"),
                source_sha256=item.get("source_sha256"),context_sha256=item.get("context_sha256"),
                scenario=item.get("scenario"),exercise=item.get("exercise"),steps_sha256=item.get("steps_sha256"),
                pages_sha256=item.get("pages_sha256"),
                requested_size=item.get("requested_size"),size=item.get("size"),theme=item.get("theme"),
                language=item.get("language"),resolved_theme=item.get("resolved_theme"),
                resolved_language=item.get("resolved_language"),locale=item.get("locale"),
                evidence=dict(file=file,page=page_id,business_path=item.get("business_path")))


def _public_failure(entry,row=None):
    """One compact top-level failure entry; scenario/context comes from its report row."""
    kind=entry.get("kind") or "page"
    result=dict(kind=kind,scenario=(row or {}).get("scenario"),exercise=(row or {}).get("exercise"),
                stage=(row or {}).get("stage"))
    if kind=="page":
        for key in ("page","file","issue_count","issue_types","controls","error","summary","evidence"):
            if key in entry:result[key]=entry[key]
        result.setdefault("issue_types",{});result.setdefault("controls",[])
        result.setdefault("error","layout failure");result.setdefault("summary",result["error"])
        result.setdefault("evidence",dict(file=result.get("file"),page=result.get("page"),business_path=entry.get("business_path")))
        return result
    if kind=="error":
        for key in ("page","id","phase","error","summary","detail"):
            if key in entry:result[key]=entry[key]
        result.setdefault("page",entry.get("id"));result.setdefault("error",entry.get("detail") or "verification error")
        result.setdefault("summary",result["error"])
        return result
    for key in ("page","file","error","summary"):
        if key in entry:result[key]=entry[key]
    result.setdefault("error",entry.get("detail") or "verification stage failed")
    result.setdefault("summary",result["error"])
    return result


def _affected_identity(entry,base=None):
    """Stable page/control identities share summarize() and render_result() semantics."""
    base=base if isinstance(base,dict) else {}
    scope=base.get("scope") if isinstance(base.get("scope"),dict) else {}
    def pick(key):
        value=base.get(key)
        return value if value is not None else entry.get(key)
    identity=(pick("source_sha256"),pick("context_sha256"),pick("scenario"),pick("exercise"),pick("steps_sha256"),
              base.get("pages_sha256") or scope.get("pages_sha256") or entry.get("pages_sha256"),
              entry.get("app"),entry.get("requested_size"),tuple(entry.get("size") or ()),
              entry.get("resolved_theme") or entry.get("theme"),entry.get("resolved_language") or entry.get("language"),
              entry.get("locale"),entry.get("page"),str(entry.get("business_path")))
    controls=[]
    control_keys=entry.get("control_keys") if isinstance(entry.get("control_keys"),list) else []
    for control in control_keys:
        if isinstance(control,list) and control and isinstance(control[0],str) and control[0]:
            controls.append((identity,tuple(str(c) if isinstance(c,(str,int,float,bool,type(None))) else str(c) for c in control)))
    if not control_keys:
        for control in entry.get("controls") if isinstance(entry.get("controls"),list) else []:
            if isinstance(control,str) and control:controls.append((identity,(control,None,"")))
    return identity,controls


USABILITY_GRADES=("unusable","quality_risk","uncovered","normal")


def aggregate_usability(reports):
    """Mechanically carry renderer usability evidence; never grade or suppress it.

    Renderer checks remain the single source of judgement. Summaries are checked
    for shape and internal totals, then added; checks are concatenated unchanged.
    """
    counts={key:0 for key in (*USABILITY_GRADES,"total")}
    checks=[];sources=[];found=False
    for index,row in enumerate(reports):
        if not isinstance(row,dict) or "usability" not in row or row["usability"] is None:continue
        evidence=row["usability"]
        if not isinstance(evidence,dict) or type(evidence.get("version")) is not int or evidence["version"]!=1:
            raise ValueError("Invalid usability evidence")
        summary=evidence.get("summary");items=evidence.get("checks")
        if (not isinstance(summary,dict) or not isinstance(items,list)
                or any(type(summary.get(key)) is not int or summary[key]<0 for key in counts)
                or summary["total"]!=sum(summary[key] for key in USABILITY_GRADES)
                or summary["total"]!=len(items)):
            raise ValueError("Invalid usability evidence")
        page=row.get("page")
        sources.append(dict(report=index,page=page.get("id") if isinstance(page,dict) else page,
                            scenario=row.get("scenario"),exercise=row.get("exercise"),summary=dict(summary)))
        for key in counts:counts[key]+=summary[key]
        checks.extend(items);found=True
    if not found:return None
    return dict(version=1,summary=counts,checks=checks,sources=sources)


def aggregate_panel_diagnostics(reports):
    """Merge renderer lifecycle diagnostics without changing their shape."""
    merged={};found=False
    for row in reports:
        if not isinstance(row,dict) or "panel_diagnostics" not in row or row["panel_diagnostics"] is None:continue
        diagnostics=row["panel_diagnostics"]
        if not isinstance(diagnostics,dict):
            raise ValueError("Invalid panel diagnostics")
        merged.update(diagnostics);found=True
    return merged if found else None


def _summary_accumulator():
    return dict(failures=[],unverified=set(),reason_map={},not_covered={},
                visited_pages={},unvisited_pages={},has_pages=False,visited_counts={},page_reports=0,
                errors=[],state_trusted=True,execution_ok=True,failed_reports=0,failed_pages=0,
                failed_stages=0,issue_count=0,issue_types={},affected_pages=set(),affected_controls=set())


def _collect_page_inventory(row, acc):
    if "visited_pages" not in row and "unvisited_pages" not in row:return
    acc["has_pages"]=True;acc["page_reports"]+=1
    listed=set()
    for item in row.get("visited_pages",[]) or []:
        if isinstance(item,dict) and item.get("id"):
            listed.add(item["id"]);acc["visited_pages"].setdefault(item["id"],dict(item))
    for page_id in listed:acc["visited_counts"][page_id]=acc["visited_counts"].get(page_id,0)+1
    for item in row.get("unvisited_pages",[]) or []:
        if isinstance(item,dict) and item.get("id"):
            acc["unvisited_pages"].setdefault((item["id"],item.get("reason"),item.get("detail")),dict(item))


def _collect_page_failure(item, row, acc):
    entry=dict(item);entry.setdefault("kind","page")
    acc["failures"].append(_public_failure(entry,row));acc["failed_pages"]+=1
    acc["issue_count"]+=int(entry.get("issue_count") or 0)
    types=entry.get("issue_types") if isinstance(entry.get("issue_types"),dict) else {}
    for code,value in types.items():acc["issue_types"][code]=acc["issue_types"].get(code,0)+int(value or 0)
    identity,controls=_affected_identity(entry,row)
    acc["affected_pages"].add(identity);acc["affected_controls"].update(controls)


def _public_error_failure(item, row):
    page_id=item.get("id") or item.get("page")
    message=f"{page_id}: {item.get('phase')}: {item.get('detail')}"
    return dict(kind="error",scenario=row.get("scenario"),exercise=row.get("exercise"),stage=row.get("stage"),
                page=page_id,id=item.get("id"),phase=item.get("phase"),error=message[-1000:],summary=message[-1000:],detail=item.get("detail"))


def _stage_failure_entry(row):
    first=(row.get("examples") or [None])[0]
    if isinstance(first,dict) and "error" in first:message=str(first["error"])
    elif isinstance(first,dict) and "issues" in first:message=_page_failure(first)["error"]
    else:message=str(first or row.get("stage") or "failed")
    return dict(kind="stage",scenario=row.get("scenario"),exercise=row.get("exercise"),stage=row.get("stage"),
                error=message[-1000:],summary=message[-1000:])


def _collect_row_failures(row, acc):
    row_errors=row.get("errors") if isinstance(row.get("errors"),list) else []
    row_failed=row.get("verdict")=="failed"
    if row_errors:
        acc["execution_ok"]=False
        for item in row_errors:
            if not isinstance(item,dict):continue
            detail=dict(item)
            if "scenario" not in detail and row.get("scenario") is not None:detail["scenario"]=row.get("scenario")
            if "exercise" not in detail and row.get("exercise") is not None:detail["exercise"]=row.get("exercise")
            acc["errors"].append(detail)
    if row.get("state_trusted") is False:acc["state_trusted"]=False
    if row.get("stage") in ("static","startup","evidence") and row_failed:acc["execution_ok"]=False
    if row_failed:acc["failed_reports"]+=1
    page_entries=row.get("page_failures") if isinstance(row.get("page_failures"),list) else []
    page_entries=[item for item in page_entries if isinstance(item,dict)]
    error_entries=[item for item in row_errors if isinstance(item,dict)]
    if not page_entries and row_failed:
        for item in row.get("examples") or []:
            if isinstance(item,dict) and "issues" in item:page_entries.append(_page_failure(item))
    for item in page_entries:_collect_page_failure(item,row,acc)
    for item in error_entries:acc["failures"].append(_public_error_failure(item,row))
    if row_errors and not row_failed:row_failed=True
    if row_failed and not page_entries and not error_entries:
        acc["failures"].append(_stage_failure_entry(row));acc["failed_stages"]+=1


def _collect_row_gaps(row, acc):
    acc["unverified"].update(row.get("unverified") or [])
    for item in row.get("unverified_reasons",[]) or []:
        if isinstance(item,dict):acc["reason_map"][(item.get("panel"),item.get("reason"),item.get("detail"))]=dict(item)
    for item in row.get("not_covered",[]) or []:
        if isinstance(item,dict):acc["not_covered"][tuple(sorted((k,str(v)) for k,v in item.items()))]=dict(item)


def _collect_summary(reports):
    acc=_summary_accumulator()
    for row in reports:
        _collect_page_inventory(row,acc)
        _collect_row_failures(row,acc)
        _collect_row_gaps(row,acc)
    return acc


def _summary_projection(row):
    """Return an independent receipt row; sealed/cached input reports are never mutated."""
    projected=copy.deepcopy(row)
    for key in ("dependencies","impact_facts","page_failures","failures"):projected.pop(key,None)
    return projected


def _resolved_verdict(reports, verdict, starter, acc):
    if starter and verdict=="passed":verdict="partial"
    if verdict=="failed" or acc["errors"] or acc["failed_reports"]:return "failed"
    if verdict=="partial" or any(r.get("verdict")=="partial" for r in reports) or acc["unverified"] or acc["reason_map"] or acc["not_covered"]:
        return "partial"
    return verdict


def _capture_summary(reports):
    captures=[r for r in reports if r.get("capture_stable") is not None or r.get("capture_retries") is not None]
    if not captures:return {}
    flags=[r.get("capture_stable") for r in captures]
    return dict(capture_stable=False if any(flag is False for flag in flags) else True if all(flag is True for flag in flags) else None,
                capture_retries=sum(int(r.get("capture_retries") or 0) for r in captures))


def summarize(reports,digest,o):
    """Project one receipt after computing complete failure statistics on unmodified reports."""
    if not reports:
        raise ValueError("No verification reports to summarize")
    starter=any(r.get("starter") is True for r in reports)
    verdict=next((v for v in ("failed","partial","passed") if any(r["verdict"]==v for r in reports)),"passed")
    acc=_collect_summary(reports)
    verdict=_resolved_verdict(reports,verdict,starter,acc)
    diagnostics=getattr(o,"details",True)
    usability=aggregate_usability(reports) if diagnostics else None
    panel_diagnostics=aggregate_panel_diagnostics(reports) if diagnostics else None
    unverified_reasons=sorted(acc["reason_map"].values(),key=lambda x:(x.get("panel") or "",x.get("reason") or "",x.get("detail") or ""))
    gaps=sorted(acc["not_covered"].values(),key=lambda x:(x.get("kind",""),x.get("id",""),x.get("reason","")))
    issues=getattr(o,"issues",False)
    returned=[_summary_projection(r) for r in reports if not issues or r["verdict"]!="passed"]
    result=dict(ok=verdict!="failed",verdict=verdict,source_sha256=digest,reviewed=len(reports),
                failed=len(acc["failures"]),failures=acc["failures"],unverified=sorted(acc["unverified"]),
                unverified_reasons=unverified_reasons,not_covered=gaps,
                reused=bool(getattr(o,"evidence",False) and not any(r.get("changed") for r in reports)
                            and reports and reports[0].get("stage") not in ("static","evidence")),
                reports=returned,report_mode="issues" if issues else "full",starter=starter)
    if usability is not None:result["usability"]=usability
    if panel_diagnostics is not None:result["panel_diagnostics"]=panel_diagnostics
    if acc["has_pages"]:
        result["visited_pages"]=[item for page_id,item in acc["visited_pages"].items() if acc["visited_counts"].get(page_id)==acc["page_reports"]]
        result["unvisited_pages"]=sorted(acc["unvisited_pages"].values(),key=lambda x:(x.get("id",""),x.get("reason",""),x.get("detail","")))
    complete=(verdict=="passed" and not acc["failures"] and not acc["errors"] and acc["execution_ok"] and acc["state_trusted"]
              and not acc["unverified"] and not acc["reason_map"] and not gaps)
    result.update(coverage="complete" if complete else "partial",complete=complete,execution_ok=acc["execution_ok"],
                  errors=acc["errors"],errors_count=len(acc["errors"]),state_trusted=acc["state_trusted"],
                  failed_reports=acc["failed_reports"],failed_pages=acc["failed_pages"],failed_stages=acc["failed_stages"],
                  issue_count=acc["issue_count"],issue_types=dict(sorted(acc["issue_types"].items())),
                  affected_pages=len(acc["affected_pages"]),affected_controls=len(acc["affected_controls"]),
                  unverified_count=len(result["unverified"]),not_covered_count=len(gaps),
                  next_step=None if complete else ("Resolve failures before rerunning verification" if verdict=="failed" else "Inspect unverified_reasons/not_covered or rerun with a wider scope"))
    failed_layers=[]
    if acc["failed_pages"]:failed_layers.append("ui")
    if any(row.get("verdict")=="failed" and row.get("stage") in ("static","evidence") for row in reports):failed_layers.append("static")
    result["coverage_layers"]=coverage_layers(reports,request_complete=complete,failed_layers=failed_layers)
    if result["coverage_layers"]["ui"] in _COVERAGE_POSITIVE and (acc["unverified"] or acc["reason_map"] or gaps):
        result["coverage_layers"]["ui"]="partial"
        _finalize_overlay(result["coverage_layers"])
    result["project_completion"]="not_evaluated"
    result.update(_capture_summary(reports))
    return result


def _render_diagnostics(results):
    advice=list({(a["code"],a["id"]):a for row in results for a in row["advice"]}.values())
    warnings={(w["code"],w["id"]):w for row in results for w in row["warnings"]}
    unverified=sorted({k for r in results for k in r.get("unverified",[])})
    reasons={}
    for row in results:
        for item in row.get("unverified_reasons",[]) or []:
            if not isinstance(item,dict):continue
            panel,reason,detail=(item.get(k) for k in ("panel","reason","detail"))
            if not isinstance(panel,str) or not panel or not isinstance(reason,str) or not reason or not isinstance(detail,str):continue
            normalized=dict(item,panel=panel,reason=reason,detail=detail)
            key=json.dumps(normalized,ensure_ascii=False,sort_keys=True,default=str)
            reasons[key]=normalized
    ordered=sorted(reasons.values(),key=lambda x:(x.get("panel") or "",x.get("reason") or "",x.get("detail") or "",json.dumps(x,ensure_ascii=False,sort_keys=True,default=str)))
    return advice,warnings,unverified,ordered


def _render_navigation_gaps(results):
    visited_by_scope={}
    for row in results:visited_by_scope.setdefault(navigation_scope(row),set()).update(row.get("active_tabs") or ())
    gaps={}
    for row in results:
        owner=navigation_scope(row);visited_tabs=visited_by_scope[owner]
        location=" in "+"/".join(owner[-1]) if owner[-1] else ""
        for tab in row.get("inactive_tabs",[]) or []:
            if not isinstance(tab,dict) or tab.get("id") is None or tab.get("id") in visited_tabs:continue
            gaps[(owner,"tab",tab.get("id"),tab.get("label"))]=dict(kind="tab",id=str(tab.get("id")),reason="inactive_tab",
                detail=f"tab {tab.get('label')!r}{location} was not visited; its content is not verified")
        for item in row.get("not_active",[]) or []:
            if not isinstance(item,dict) or item.get("tab") in visited_tabs:continue
            gaps[(owner,"panel",item.get("panel"),item.get("tab"))]=dict(kind="panel",id=item.get("panel"),reason="inactive_tab",
                detail=f"panel is on inactive tab {item.get('tab_label') or ''!r}{location} which was not visited")
    return sorted(gaps.values(),key=lambda x:(x.get("kind",""),x.get("id","") or ""))


def _render_failure_stats(results,problems):
    page_problems=[item for item in (problems or []) if isinstance(item,dict) and "issues" in item]
    if not page_problems:page_problems=[row for row in results if isinstance(row,dict) and row.get("issues")]
    error_entries=[item for item in (problems or []) if isinstance(item,dict) and "issues" not in item]
    page_failures=[_page_failure(item) for item in page_problems]
    issue_count=sum(item["issue_count"] for item in page_failures)
    issue_types={}
    for item in page_failures:
        for code,value in item["issue_types"].items():issue_types[code]=issue_types.get(code,0)+value
    public=[]
    for item in page_failures:
        public.append(dict(kind="page",scenario=None,exercise=None,stage=None,page=item["page"],file=item["file"],
            issue_count=item["issue_count"],issue_types=item["issue_types"],controls=item["controls"],
            error=item["error"],summary=item["summary"],evidence=item["evidence"]))
    for item in error_entries:
        page_id=item.get("page") or item.get("id")
        message=f"{page_id}: {item.get('phase')}: {item.get('error',item.get('detail'))}"
        public.append(dict(kind="error",scenario=None,exercise=None,stage=None,page=page_id,id=item.get("id"),
            phase=item.get("phase"),error=message[-1000:],summary=message[-1000:],detail=item.get("error",item.get("detail"))))
    affected_pages=set();affected_controls=set()
    for item in page_failures:
        identity,controls=_affected_identity(item)
        affected_pages.add(identity);affected_controls.update(controls)
    return dict(page_failures=page_failures,error_entries=error_entries,issue_count=issue_count,issue_types=issue_types,
                failed_pages=len(page_failures),errors_count=len(error_entries),public_failures=public,
                affected_pages=len(affected_pages),affected_controls=len(affected_controls))


def _render_capture_evidence(results):
    captures=[row.get("capture") for row in results if isinstance(row.get("capture"),dict)]
    stable=all(item.get("stable") is True and item.get("image_size")==item.get("expected_image_size") for item in captures) if captures else None
    return stable,sum(max(0,int(item.get("attempts",1))-1) for item in captures)


def render_result(results,problems,output):
    """Apply one rendering verdict for UI reviews and verification scenarios."""
    if not results and not problems:
        raise ValueError("No rendered results to summarize")
    advice,warnings,unverified,unverified_reasons=_render_diagnostics(results)
    not_covered=_render_navigation_gaps(results)
    stats=_render_failure_stats(results,problems)
    failed=stats["failed_pages"]+stats["errors_count"]
    verdict="failed" if failed else "partial" if unverified or unverified_reasons or not_covered else "passed"
    capture_stable,capture_retries=_render_capture_evidence(results)
    rendered=dict(ok=not failed,verdict=verdict,coverage="partial" if failed or unverified or unverified_reasons or not_covered else "declared",
                capture_stable=capture_stable,capture_retries=capture_retries,
                sizes=list(dict.fromkeys("%dx%d"%tuple(r["size"]) for r in results)),warnings=list(warnings.values())[:10],
                unverified=unverified,unverified_reasons=unverified_reasons,not_covered=not_covered,
                advice=advice[:5],pages=len(results),failed=failed,failed_pages=stats["failed_pages"],errors_count=stats["errors_count"],
                issue_count=stats["issue_count"],issue_types=dict(sorted(stats["issue_types"].items())),failed_stages=0,
                failed_reports=1 if failed else 0,page_failures=stats["page_failures"],failures=stats["public_failures"],
                affected_pages=stats["affected_pages"],affected_controls=stats["affected_controls"],examples=problems[:3],
                output=str(output.resolve()) if output else None,evidence=str(output.resolve()) if output else None)
    usability=aggregate_usability(results)
    if usability is not None:rendered["usability"]=usability
    diagnostics=aggregate_panel_diagnostics(results)
    if diagnostics is not None:rendered["panel_diagnostics"]=diagnostics
    rendered["coverage_layers"]=_rendered_layers(results,rendered,output,stats["error_entries"])
    rendered["project_completion"]="not_evaluated"
    rendered["state_trusted"]=not any(item.get("untrusted") is True for item in stats["error_entries"])
    rendered["execution_ok"]=not stats["error_entries"]
    rendered["next_step"]=None if rendered["verdict"]=="passed" and not rendered["unverified"] and not rendered["unverified_reasons"] and not rendered["not_covered"] else "Resolve failures before rerunning verification" if rendered["verdict"]=="failed" else "Inspect unverified_reasons/not_covered or rerun with a wider scope"
    return rendered
