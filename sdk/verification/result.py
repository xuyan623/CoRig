"""Summarize scenario results without losing partial failures."""



def failed_report(stage,error,steps):
    """Keep partial progress even when a scenario never reaches its first paint."""
    lines=str(error).splitlines()
    message=lines[0]+" "+lines[-1] if len(lines)>1 and "Traceback" in str(error) else str(error)
    return dict(ok=False,stage=stage,steps=steps,verdict="failed",coverage="partial",pages=0,
                failed=1,examples=[dict(error=message[-1000:])],unverified=[stage],unverified_reasons=[])



ASSERTED_ACTIONS = ("state","wait_state","visible","hidden","locked","enabled","value","style",
                    "wait_value","wait_visible","wait_hidden","wait_locked","wait_enabled","wait_style","file",
                    "delta","same","changed")
INTERACTION_ACTIONS = ("click","set","select","hover","focus","key","drag","scroll")
BUSINESS_ACTIONS = ("state","wait_state","delta","same","changed")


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


def summarize(reports,digest,o):
    """Filter only after computing the overall verdict."""
    verdict=next(v for v in ("failed","partial","passed") if any(r["verdict"]==v for r in reports))
    for row in reports:
        # Keep the complete dependency map on disk, not in every CLI response.
        row.pop("dependencies",None)
        row.pop("impact_facts",None)
    return dict(ok=verdict!="failed",verdict=verdict,source_sha256=digest,reviewed=len(reports),
                reused=bool(o.evidence and not any(r.get("changed") for r in reports) and reports[0].get("stage") not in ("static","evidence")),
                reports=[r for r in reports if not o.issues or r["verdict"]!="passed"])


def render_result(results,problems,output):
    """Apply one rendering verdict for UI reviews and verification scenarios."""
    advice=list({(a["code"],a["id"]):a for row in results for a in row["advice"]}.values())
    warnings={(w["code"],w["id"]):w for row in results for w in row["warnings"]}
    unverified=sorted({k for r in results for k in r.get("unverified",[])})
    reasons={}
    for row in results:
        for item in row.get("unverified_reasons",[]) or []:
            if not isinstance(item,dict):continue
            panel,reason,detail=(item.get(k) for k in ("panel","reason","detail"))
            if not isinstance(panel,str) or not panel or not isinstance(reason,str) or not reason or not isinstance(detail,str):continue
            reasons[(panel,reason,detail)]=dict(panel=panel,reason=reason,detail=detail)
    unverified_reasons=[reasons[key] for key in sorted(reasons)]
    verdict="failed" if problems else "partial" if unverified or unverified_reasons else "passed"
    return dict(ok=not problems,verdict=verdict,coverage="partial" if unverified or unverified_reasons else "declared",
                sizes=list(dict.fromkeys("%dx%d"%tuple(r["size"]) for r in results)),warnings=list(warnings.values())[:10],
                unverified=unverified,unverified_reasons=unverified_reasons,advice=advice[:5],pages=len(results),failed=len(problems),examples=problems[:3],
                output=str(output.resolve()) if output else None)
