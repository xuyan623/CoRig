"""Read-only, post-run counters from the selected OpenCode sessions. No model calls."""
from argparse import ArgumentParser
from collections import Counter, defaultdict
from statistics import median
import json
from pathlib import Path
import re
import shlex
import sqlite3
import sys

import candidate


COMMAND=re.compile(r"""(?im)(?:^|[;{&|])\s*(?:&\s*)?corig(?:\.exe)?\s+([a-z-]+)\b([^;\r\n}&|]*)""")
AUXILIARY=re.compile(r"(?i)(?:^|[/\\])(?:tests[/\\]|tools[/\\]|__init__\.py|_?verify[_.]|probe[_.]|cleanup[_.]|scratch[_.]|test_)")
IMPLEMENTATION=re.compile(r"(?i)(?:^|/)(?:sdk|web|builtin|resources|runtime|api)(?:/|$)")
ABSOLUTE=re.compile(r"^(?:[A-Za-z]:[/\\]|/)")
SOURCE_EXT=(".py",".html",".css",".js")
# Value-taking options of the only commands treated as real executions: verify
# and run. Keep these in sync with sdk/authoring.py and sdk/cli.py; flag-only
# options need no entry. command_path consumes a following value before it can
# be mistaken for the positional project entry (e.g. "--pages list .").
VERIFY_VALUE_OPTIONS={"--workspace-root","--exercise","--steps","--offline-key","--evidence",
                      "--scenario","--replay","--output","--size","--sizes","--pages","--failure-page"}
RUN_VALUE_OPTIONS={"--offline-key","--receipt"}
VALUE_OPTIONS=VERIFY_VALUE_OPTIONS|RUN_VALUE_OPTIONS
WAIT_KEYS=("seconds","first_code_seconds","first_run_seconds","ttft_ms","tool_wall_ms","verify_shell_ms",
           "last_business_edit_seconds","first_complete_verify_seconds","last_valid_verify_seconds",
           "last_complete_verify_seconds","first_effective_verify_seconds","last_effective_verify_seconds",
           "last_capture_seconds","natural_seconds","natural_first_code_seconds","natural_first_run_seconds",
           "natural_ttft_ms","natural_tool_wall_ms","natural_verify_shell_ms",
           "natural_last_business_edit_seconds","natural_first_complete_verify_seconds",
           "natural_last_valid_verify_seconds","natural_last_complete_verify_seconds","natural_last_capture_seconds")
COUNT_KEYS=("tools","before_code","renderer","same_verify_command","same_business_reverify",
            "changed_verify_options","different_business_verify","empty",
            "impl_reads","impl_chars","verify_complete","verify_partial","unknown_failures")
EMPTY_RECEIPT=dict(failed=False,starter=False,digest=None,app=None,pages=False,path=False,
                   verify=None,verify_failed=False,runnable=False,captured=False,scope_ok=False,reviewed=0,
                   business_layer=None,data_layer=None,interaction_layer=None)


def top_level_receipts(text):
    """Decode a stream of complete CLI objects. Never rescan inside an invalid frame."""
    # OpenCode appends this separate status line to failed shell output.
    text=re.sub(r"[\r\n]+Exit code: -?\d+\s*\Z","",text)
    decoder=json.JSONDecoder()
    records=[]
    pos=0
    while pos<len(text):
        if text[pos].isspace():
            pos+=1
            continue
        try:
            value,pos=decoder.raw_decode(text,pos)
        except ValueError:
            return []
        if isinstance(value,dict) and "verdict" in value and "reviewed" in value:
            records.append(value)
    return records


def json_object(text):
    try:
        value=json.loads(text)
    except (TypeError,ValueError):
        return None
    return value if isinstance(value,dict) else None


def matched_text(value,pattern):
    return value if isinstance(value,str) and re.fullmatch(pattern,value) else None


# Fields present on every positive proof, including the historical 008 --issues
# receipt. Extended summaries add the second group; current SDK receipts always
# carry them, while legacy receipts may omit them but are still checked if present.
RECEIPT_REQUIRED=("ok","verdict","source_sha256","reviewed","reports","coverage","complete",
                  "failed","failures","unverified","state_trusted","execution_ok","issue_count","next_step")
RECEIPT_EXTENDED=("unverified_reasons","not_covered","issue_types","errors")
RECEIPT_CURRENT=RECEIPT_REQUIRED+RECEIPT_EXTENDED+("report_mode","starter")
RECEIPT_COUNTS=("failed_reports","failed_pages","failed_stages","errors_count")


def count_field(value):
    return type(value) is int and value>=0


def consistent_report(row,digest):
    """Reject conflicting child evidence even when the summary claims success."""
    if not isinstance(row,dict) or row.get("verdict") not in ("passed","partial"):return False
    # Real report rows use null when the project has no starter annotation.
    if row.get("source_sha256")!=digest:return False
    if row.get("starter") is not None and row["starter"] is not False:return False
    if any(row.get(key,True) is not True for key in ("ok","execution_ok","state_trusted")):return False
    for key in ("failed","issue_count",*RECEIPT_COUNTS):
        if key in row and (not count_field(row[key]) or row[key]!=0):return False
    if any(row.get(key) for key in ("errors","failures","issues","issue_types")):return False
    passed=row["verdict"]=="passed"
    if "complete" in row and row["complete"] is not passed:return False
    if passed and (row.get("coverage")=="partial" or any(row.get(key) for key in (
            "unverified","unverified_reasons","not_covered","unverified_count","not_covered_count"))):
        return False
    return True


def receipt_proof(data,digest,starter):
    """Return the positive verification verdict only for a closed, consistent proof.

    New CLI receipts carry an explicit report mode and starter flag. Historical
    SDK receipts predate both fields; their complete field set and reviewed count
    are still required, so sparse or truncated legacy output never becomes proof.
    """
    if not digest or starter or data.get("ok") is not True:return None
    verdict=data.get("verdict")
    if verdict not in ("passed","partial") or any(key not in data for key in RECEIPT_REQUIRED):return None
    reports=data.get("reports")
    verified_pages=data.get("reviewed")
    if type(verified_pages) is not int or verified_pages<=0 or not isinstance(reports,list):
        return None
    if not all(consistent_report(row,digest) for row in reports):return None
    current=any(key in data for key in ("report_mode","starter"))
    if current:
        if any(key not in data for key in RECEIPT_CURRENT):return None
        mode=data.get("report_mode")
        if mode not in ("full","issues") or not isinstance(data.get("starter"),bool):return None
    else:
        mode="legacy"
    if data.get("execution_ok") is not True or data.get("state_trusted") is not True:return None
    if verdict=="passed":
        if data.get("coverage")!="complete" or data.get("complete") is not True:return None
    elif data.get("coverage")!="partial" or data.get("complete") is not False:
        return None
    if type(data.get("failed")) is not int or data.get("failed")!=0:return None
    if data.get("failures")!=[]:return None
    if "errors" in data and data["errors"]!=[]:return None
    for key in RECEIPT_COUNTS:
        if key in data and (not count_field(data[key]) or data[key]!=0):return None
    for key,actual in (("unverified_count","unverified"),("not_covered_count","not_covered")):
        if key in data and (not count_field(data[key]) or not isinstance(data.get(actual),list)
                            or data[key]!=len(data[actual])):return None
    if not count_field(data.get("issue_count")):return None
    if "issue_types" in data and not isinstance(data["issue_types"],dict):return None
    if not isinstance(data.get("unverified"),list):return None
    for key in ("unverified_reasons","not_covered"):
        if key in data and not isinstance(data[key],list):return None
    if verdict=="passed":
        if data.get("next_step") is not None:return None
        if data["issue_count"] or data.get("issue_types"):return None
        if any(data.get(key) for key in ("unverified","unverified_reasons","not_covered")):return None
    else:
        if not (data.get("unverified") or data.get("unverified_reasons") or data.get("not_covered")
                or data.get("next_step") or any(row.get("verdict")=="partial" for row in reports)):
            return None
        if data.get("next_step") is not None and not isinstance(data.get("next_step"),str):return None
    # A compact --issues receipt omits only passed rows. Full reports carry every
    # reviewed row; partial full reports may legitimately mix passed and partial rows.
    if mode=="issues":
        if len(reports)>verified_pages or any(row.get("verdict")=="passed" for row in reports):return None
        if verdict=="passed" and reports:return None
    elif mode=="full":
        if len(reports)!=verified_pages:return None
        if verdict=="passed" and any(row.get("verdict")!="passed" for row in reports):return None
    else:
        # Historical receipts predate report_mode. A full legacy receipt carries
        # every row; an empty or shorter legacy list can only be --issues output.
        if len(reports)>verified_pages:return None
        if verdict=="passed":
            if reports and (len(reports)!=verified_pages or any(row.get("verdict")!="passed" for row in reports)):return None
        elif reports and len(reports)!=verified_pages and any(row.get("verdict")=="passed" for row in reports):return None
    return verdict


def failed_receipt_proof(data,digest,starter,rows):
    """Only a complete, consistent failed receipt can revoke earlier proof."""
    if (not digest or starter or data.get("ok") is not False or data.get("verdict")!="failed"
            or data.get("complete") is not False or data.get("coverage")!="partial"):
        return False
    reviewed,failed=data.get("reviewed"),data.get("failed")
    raw=data.get("reports")
    if (not count_field(reviewed) or not count_field(failed) or not failed
            or not isinstance(raw,list) or len(rows)!=len(raw) or not 0<len(rows)<=reviewed):
        return False
    if data.get("report_mode")=="full" and len(rows)!=reviewed:
        return False
    failures=data.get("failures")
    page=data.get("failure_page")
    if not ((isinstance(failures,list) and len(failures)==failed) or
            (isinstance(page,dict) and page.get("total")==failed)):
        return False
    return all(row.get("source_sha256")==digest for row in rows)


def has_positive_pages(data,reports):
    if isinstance(data.get("pages"),int) and not isinstance(data.get("pages"),bool) and data["pages"]>0:return True
    return any(isinstance(row.get("pages"),int) and not isinstance(row.get("pages"),bool) and row["pages"]>0 for row in reports)


def runnable_outcome(failed,starter,app,pages):
    if failed or starter:return False
    return bool(app or pages)


def _sdk_coverage_vocab():
    """Load coverage vocabularies from the SDK single source; fallback mirrors it."""
    sdk=Path(__file__).resolve().parents[2]/"sdk"
    if sdk.is_dir() and str(sdk) not in sys.path:sys.path.insert(0,str(sdk))
    try:
        from verification.result import COVERAGE_ASSERTED,COVERAGE_POSITIVE
        return COVERAGE_POSITIVE,COVERAGE_ASSERTED
    except (ImportError,OSError):
        # Fallback mirrors sdk/verification/result.py: _COVERAGE_POSITIVE and
        # the asserted|verified covered set for the business/data layers. The
        # closeout vocab test pins both sides equal whenever the SDK is present.
        return {"verified","inspected","captured","asserted","executed"},("asserted","verified")


COVERAGE_POSITIVE,COVERAGE_ASSERTED=_sdk_coverage_vocab()
BUSINESS_COVERED_LAYERS=tuple(COVERAGE_ASSERTED)
DATA_COVERED_LAYERS=tuple(COVERAGE_ASSERTED)
INTERACTION_COVERED_LAYERS=("executed",)


def _receipt_layer(data,root_key,reports,child_key=None):
    """Read one coverage layer from the root summary, falling back to child reports.

    Returns None when the receipt carries no coverage information at all
    (historical receipts), so callers can distinguish missing evidence from
    an explicit uncovered verdict. Business and data share the SDK
    asserted|verified covered set; interaction uses executed. A failed child
    value wins, mirroring the SDK combine semantics in result.py.
    """
    layers=data.get("coverage_layers")
    if isinstance(layers,dict) and isinstance(layers.get(root_key),str):return layers[root_key]
    child_key=child_key or root_key
    child=child_key+"_layer" if child_key=="business" else None
    values=[]
    for row in reports or []:
        if not isinstance(row,dict):continue
        row_layers=row.get("coverage_layers")
        if isinstance(row_layers,dict) and isinstance(row_layers.get(child_key),str):values.append(row_layers[child_key])
        elif child and isinstance(row.get(child),str):values.append(row[child])
    if not values:return None
    covered=set(INTERACTION_COVERED_LAYERS) if child_key=="interaction" else set(COVERAGE_ASSERTED)
    if "failed" in values:return "failed"
    for value in values:
        if value in covered:return value
    for value in ("uncovered","partial"):
        if value in values:return value
    return values[0]

def receipt_fields(data,reports):
    digest=matched_text(data.get("source_sha256"),r"[0-9a-f]{64}")
    app=matched_text(data.get("app"),r"[0-9a-f]{16}")
    raw_reports=data.get("reports")
    rows=[row for row in raw_reports if isinstance(row,dict)] if isinstance(raw_reports,list) else []
    visible_reports=reports if isinstance(reports,list) else rows
    starter=data.get("starter") is True or any(row.get("starter") is True for row in visible_reports)
    verdict=data.get("verdict")
    failed=data.get("ok") is False or verdict=="failed"
    path=bool({"path","width","height","digest","output"}&set(data))
    verify=receipt_proof(data,digest,starter)
    # A closed failed receipt is negative evidence only. A shell error,
    # truncated output or missing digest cannot invalidate a different run.
    verify_failed=failed_receipt_proof(data,digest,starter,rows)
    pages=verify in ("passed","partial") or has_positive_pages(data,visible_reports)
    reviewed=data.get("reviewed") if isinstance(data.get("reviewed"),int) and not isinstance(data.get("reviewed"),bool) else 0
    business_layer=_receipt_layer(data,"business",visible_reports)
    data_layer=_receipt_layer(data,"data_export",visible_reports,"data")
    interaction_layer=_receipt_layer(data,"interaction",visible_reports)
    return dict(failed=failed,starter=starter,digest=digest,app=app,pages=pages,path=path,business_layer=business_layer,data_layer=data_layer,interaction_layer=interaction_layer,
                verify=verify,runnable=runnable_outcome(failed,starter,app,pages),
                captured=not failed and path,
                # A complete positive proof closed its declared scope. Partial or
                # malformed receipts never satisfy scope, even if exit code is 0.
                verify_failed=verify_failed,
                scope_ok=verify=="passed" and data.get("complete") is True and data.get("coverage")=="complete",
                reviewed=reviewed)


def receipt(text):
    data=json_object(text)
    if not isinstance(data,dict):return dict(EMPTY_RECEIPT)
    return receipt_fields(data,data.get("reports") if isinstance(data.get("reports"),list) else [])


def active_ms(intervals,pauses):
    """Subtract overlaps once, even across concurrent tools or adjacent pauses."""
    return union_ms([*intervals,*pauses])-union_ms(pauses)


def active_seconds(seconds,start,pauses):
    """Convert a wall-clock offset to active seconds using explicit pause windows."""
    if seconds is None:return None
    stop=(start+seconds)*1000
    overlap=union_ms([(max(low,start*1000),min(high,stop)) for low,high in pauses
                      if high>start*1000 and low<stop])
    return round(max(0.0,seconds-overlap/1000),1)


def union_ms(intervals):
    """Return covered milliseconds, counting overlapping intervals once."""
    total,end=0,None
    for low,high in sorted(intervals):
        if high<=low:continue
        if end is None or low>end:total,end=total+high-low,high
        elif high>end:total,end=total+high-end,high
    return int(round(total))


def merge_intervals(intervals):
    """Union time ranges for pause accounting; overlapping pauses count once."""
    merged=[]
    for low,high in sorted((float(a),float(b)) for a,b in intervals if b>a):
        if merged and low<=merged[-1][1]:
            merged[-1]=(merged[-1][0],max(merged[-1][1],high))
        else:
            merged.append((low,high))
    return merged


def recorded_pauses(task):
    """Return explicit pause records, or None when the batch has no pause evidence."""
    raw=task.get("pauses")
    if not isinstance(raw,list):return None
    valid=[]
    for item in raw:
        # A partly recorded pause list cannot prove which intervals were paused.
        if not isinstance(item,(list,tuple)) or len(item)!=2:return None
        begin,resume=item
        if not isinstance(begin,(int,float)) or isinstance(begin,bool):return None
        if resume is not None and (not isinstance(resume,(int,float)) or isinstance(resume,bool)):return None
        if resume is not None and resume<begin:return None
        valid.append((float(begin),None if resume is None else float(resume)))
    return valid


def pause_ranges(task,start,end):
    """Clamp known pauses to the task's wall-clock lifetime and union overlaps."""
    pauses=recorded_pauses(task)
    if pauses is None:return None
    if start is None:return []
    cap=float("inf") if end is None else float(end)
    ranges=[]
    for begin,resume in pauses:
        low=max(float(start),begin)
        high=cap if resume is None else min(cap,resume)
        if high>low:ranges.append((low,high))
    return merge_intervals(ranges)


def pause_deadline(start,end,cutoff,pauses):
    """Translate an active-time budget into a wall deadline, crossing any pauses."""
    if start is None:return 0
    deadline=float(start)+max(0,cutoff)
    clean=[(float(begin),float("inf") if resume is None else float(resume)) for begin,resume in pauses]
    for begin,resume in merge_intervals(clean):
        if begin>=deadline:break
        if resume<=deadline:deadline+=resume-begin
        else:
            # The deadline falls inside this pause: remaining active budget
            # resumes only after the pause ends. An un-resumed pause never
            # expires before the session exits.
            deadline=float("inf") if resume==float("inf") else resume+(deadline-begin)
            break
    return min(deadline,float(end)) if end is not None else deadline


def elapsed(ms,start,until):
    return round(max(0.0,(min(ms,until) if until is not None else ms)/1000-start),1) if start else None


def active_elapsed(seconds,start,pauses):
    """Convert a natural wall offset into effective elapsed time for this task."""
    if seconds is None or start is None:return None
    moment=float(start)+seconds
    covered=sum(max(0.0,min(high,moment)-low) for low,high in pauses if low<moment)
    return round(max(0.0,moment-float(start)-covered),1)


def latest(current,moment):
    return moment if current is None else max(current,moment)


def command_path(args,task_id=None):
    """Return the positional entry after removing value-taking options.

    argparse accepts the entry before or after options, --name value,
    --name=value, repeated value options and "--" as the options terminator.
    A value such as --steps - is consumed before it can look like an option.
    """
    try:
        tokens=shlex.split(args,posix=False)
    except ValueError:
        tokens=args.split()
    skip=False
    options=True
    for raw in tokens:
        token=raw[1:-1] if len(raw)>=2 and raw[0] in "'\"" and raw[-1]==raw[0] else raw
        if skip:
            skip=False
            continue
        if options and token=="--":
            options=False
            continue
        if options and token.startswith("-"):
            if "=" not in token and token in VALUE_OPTIONS:skip=True
            continue
        if token.startswith((">","<")) or re.match(r"^\d*>",token):continue
        value=token.replace("\\","/")
        if task_id and ("/"+task_id+"/") in value:value=value.rsplit("/"+task_id+"/",1)[1]
        while value.startswith("./"):value=value[2:]
        return re.sub(r"/+","/",value).rstrip("/") or "."
    return None

def target_root(path):
    if path.endswith(SOURCE_EXT):
        return path.rsplit("/",1)[0] if "/" in path else "."
    return path.rstrip("/") or "."


def task_relative(path,task_id):
    normalized=str(path).replace("\\","/")
    marker="/"+task_id+"/"
    if marker in normalized:normalized=normalized.rsplit(marker,1)[1]
    elif ABSOLUTE.match(normalized):return normalized,False
    while normalized.startswith("./"):normalized=normalized[2:]
    return re.sub(r"/+","/",normalized),True


def within_project(relative,roots):
    return any(root=="." or relative==root or relative.startswith(root+"/") for root in roots)


def is_implementation_read(name,path,task_id=None):
    normalized=str(path).replace("\\","/")
    return bool(name in ("read","grep") and ABSOLUTE.match(normalized)
                and not (task_id and ("/"+task_id+"/") in normalized) and IMPLEMENTATION.search(normalized))


def is_capture_command(op,args):
    return op=="capture" or (op=="ui" and bool(re.match(r"\s*capture\b",args)))


def proper_op(op,args):
    return op in ("verify","run") and "--evidence" not in args


def shell_envelope(state,text,result,duration_ms,natural_ms=None):
    commands=list(COMMAND.finditer(state["input"]["command"]))
    if not commands:return None
    meta=state.get("metadata") or {}
    if any(command[1].lower()=="verify" for command in commands):
        result["verify_shell_ms"]+=duration_ms
        result["natural_verify_shell_ms"]+=(duration_ms if natural_ms is None else natural_ms)
    if meta.get("exit") not in (0,None):result["shell_failed"]+=1
    relevant=[m for m in commands if "--help" not in m[2] and
              (proper_op(m[1].lower(),m[2]) or is_capture_command(m[1].lower(),m[2]))]
    if len(relevant)==1:
        # OpenCode adds its own status line after the failed CLI JSON.
        if meta.get("exit")==1:
            text=re.sub(r"[\r\n]+Exit code: 1\s*\Z","",text)
        return relevant,meta,[receipt(text) if text else EMPTY_RECEIPT]
    # A single output must never be attributed to multiple commands. Pair
    # only unambiguous verify streams, retaining counts for unmatched calls.
    if relevant and all(m[1].lower()=="verify" for m in relevant):
        rows=top_level_receipts(text)
        if len(rows)==len(relevant):
            return relevant,meta,[receipt_fields(row,None) for row in rows]
    return relevant,meta,[EMPTY_RECEIPT]*len(relevant)


def record_verify_command(args,info,success,trace,failed_verify=False):
    key=re.sub(r"""\s+--output(?:=|\s+)(?:"[^"]+"|'[^']+'|\S+)""","",args).strip()
    if trace is not None:
        task_id=trace.get("task_id")
        target=effective_verify_target(args,task_id)
        usable=target and (success or failed_verify)
        trace.setdefault("verifies",[]).append(dict(args=key,target=target,digest=info["digest"],
                                                     kind=info["verify"] if success and target else None,
                                                     failed_verify=bool(target and failed_verify),
                                                     scope_ok=bool(info.get("scope_ok")) if success and target else False,
                                                     business_layer=info.get("business_layer") if usable else None,
                                                     data_layer=info.get("data_layer") if usable else None,
                                                     interaction_layer=info.get("interaction_layer") if usable else None,
                                                     reviewed=info.get("reviewed",0)))


def empty_call(single,success,silent):
    return single and success and silent


def runnable_shell(edited,failed_exit,info):
    return edited and not failed_exit and info["runnable"]


def count_shell(state,text,result,edited,duration_ms=0,trace=None,natural_ms=None):
    """Keep shell envelopes separate from successful application receipts."""
    envelope=shell_envelope(state,text,result,duration_ms,natural_ms)
    if envelope is None:return False
    commands,meta,receipts=envelope
    success=meta.get("exit")==0
    failed_exit=meta.get("exit") not in (0,None)
    single=len(commands)==1 and commands[0].start()==0
    silent=text.strip() in ("","(no output, exit code 0)")
    ran=False
    for match,info in zip(commands,receipts):
        op,args=match.group(1).lower(),match.group(2)
        if "--help" in args:continue
        if is_capture_command(op,args):
            if trace is not None and success and info["captured"]:trace["capture"]=True
            continue
        if not proper_op(op,args):continue
        result["verify_run"]+=1
        if empty_call(single,success,silent):result["empty"]+=1
        if op=="verify":
            failed_verify=single and meta.get("exit")==1 and info.get("verify_failed",False)
            record_verify_command(args,info,success,trace,failed_verify)
        if runnable_shell(edited,failed_exit,info):ran=True
    return ran


def business_target(target):
    """Normalize entry paths so a project directory and its main.py share one target."""
    if not target:return None
    value=re.sub(r"/+","/",str(target).replace("\\","/")).rstrip("/") or "."
    while value.startswith("./"):value=value[2:]
    if value.rsplit("/",1)[-1]=="main.py":
        value=value.rsplit("/",1)[0] if "/" in value else "."
    return value or "."


NON_BUSINESS=re.compile(r"(?i)(?:^|/)(?:\.opencode|\.git|\.corig|build|dist|node_modules|__pycache__)(?:/|$)")


def effective_verify_target(args,task_id=None):
    """Return a normalized project target, or None for auxiliary/outside paths.

    Verification receipts from scratch scripts, test probes, hidden runtime
    folders, parent traversal and other tasks do not prove the project runs.
    """
    raw=command_path(args,task_id)
    if not raw:return None
    normalized=str(raw).replace("\\","/").rstrip("/") or "."
    if task_id and normalized.endswith("/"+task_id):
        normalized="."
    path,inside=task_relative(normalized,task_id) if task_id else (normalized,not ABSOLUTE.match(normalized))
    if not inside or any(part==".." for part in path.split("/")):return None
    if AUXILIARY.search(path) or NON_BUSINESS.search(path):return None
    leaf=path.rsplit("/",1)[-1]
    if leaf not in (".","") and "." in leaf and not leaf.lower().endswith((".py",".pyw")):
        return None
    target=business_target(path)
    # A project's root entry (main.py) and its directory share target ".".
    # Other paths that collapse to "." are suspicious and never prove the project.
    if target in ("","..") or (target=="." and path not in (".","main.py")):return None
    return target


def record_verify(counters,history,event):
    """Classify each receipt: new business, exact repeat, modified regression or option change."""
    digest,target,args=event.get("digest"),business_target(event.get("target")),event["args"]
    if not digest or not target:return
    previous=history.get(target)
    if previous is None:counters["different_business_verify"]+=1
    elif previous["digest"]!=digest:counters["same_business_reverify"]+=1
    elif previous["args"]!=args:counters["changed_verify_options"]+=1
    else:counters["same_verify_command"]+=1
    history[target]={"digest":digest,"args":args}


def count_exploration(result,name,path,params,state,output,first,task_id=None):
    """Count text characters and reads separately, irrespective of model tokenization."""
    implementation=is_implementation_read(name,path,task_id)
    if first is None:
        result["pre_chars"]+=len(output)
        if implementation:result["pre_impl_chars"]+=len(output);result["pre_impl_reads"]+=1
        if name=="shell" and re.search(r"\bcorig(?:\.exe)? (find|describe|examples|capabilities)\b",params.get("command","")):
            result["pre_contract_chars"]+=len(output)
    result["tools"]+=1
    if implementation:result["impl_reads"]+=1;result["impl_chars"]+=len(output)
    if name in ("read","grep","glob","skill"):result["explore"]+=1
    if path.endswith(("controls.html","inspection.js","tables.js","layout.js","panels.js","controls.js","sync.js","collections.js","panel-kit.js")) and name=="read":
        result["renderer"]+=1
    if (state.get("error") or {}).get("type")=="permission.rejected":result["denied"]+=1


def count_recovery(name,state,params,failed,result):
    """Recovery needs an identical successful request; failure intent stays unknown."""
    if state.get("status") not in ("completed","error","failed"):return
    key=(name,json.dumps(params,sort_keys=True,ensure_ascii=False))
    bad_exit=name=="shell" and (state.get("metadata") or {}).get("exit") not in (0,None)
    if state.get("status")!="completed" or bad_exit:
        failed.add(key);result["tool_failures"]+=1;result["unknown_failures"]+=1
    elif key in failed:
        failed.remove(key);result["same_request_recovered"]+=1


def skill_contaminated(task,sources):
    if task.get("arm")=="C":return bool(sources)
    if task.get("arm") not in ("A","B"):return False
    marker="/"+task["id"]+"/.opencode/skills/"
    return any(marker not in str(source).replace(chr(92),"/") for source in sources if source!="unknown")


def skill_evidence_missing(task,sources):
    if task.get("arm") not in ("A","B"):return False
    confirmed={source for source in sources if source!="unknown"}
    return not confirmed or "unknown" in sources


def assistant_samples(db,session,until,window_start=0):
    """Collect first-token intervals, usage and message presence within the cutoff."""
    intervals,models,tokens,messages=[],set(),Counter(),0
    errors=[]
    for (raw,) in db.execute("SELECT data FROM session_message WHERE session_id=? AND type='assistant'",(session,)):
        message=json_object(raw)
        if not isinstance(message,dict):continue
        timing=message.get("time") if isinstance(message.get("time"),dict) else {}
        created=timing.get("created")
        if not isinstance(created,(int,float)) or created>until:continue
        messages+=1
        model=message.get("model") if isinstance(message.get("model"),dict) else {}
        if model.get("providerID") and model.get("id"):
            name=str(model["providerID"])+"/"+str(model["id"])
            models.add(name+("#"+str(model["variant"]) if model.get("variant") else ""))
        completed=timing.get("completed")
        if isinstance(completed,(int,float)) and completed<=until:
            # Preserve machine-readable diagnoses, never response bodies, messages or credentials.
            error=message.get("error")
            if isinstance(error,dict) and error:
                kind=error.get("type")
                record={"type":kind if isinstance(kind,str) and re.fullmatch(r"[a-z][a-z0-9_.-]{0,79}",kind) else "unknown"}
                status=error.get("status")
                if type(status) is int and 100<=status<=599:record["status"]=status
                retry=error.get("retryAfterMs")
                if type(retry) is int and retry>=0:record["retry_after_ms"]=retry
                errors.append(record)
            token_row=message.get("tokens") if isinstance(message.get("tokens"),dict) else {}
            for key in ("input","output","reasoning"):
                value=token_row.get(key)
                if isinstance(value,int):tokens[key]+=value
        first_token=timing.get("firstToken")
        if isinstance(first_token,(int,float)) and created<=first_token<=until:
            intervals.append((max(created,window_start),first_token))
    return intervals,sorted(models),dict(tokens),messages,errors


def assistant_usage(db,session,until):
    intervals,models,tokens,_,_=assistant_samples(db,session,until)
    return union_ms(intervals),models,tokens


def assistant_texts(db,session,until,window_start=0):
    """Use assistant text parts as evidence of a closing response, not semantic feedback."""
    rows=[]
    for payload,created,updated in db.execute(
            "SELECT data,time_created,time_updated FROM session_part WHERE session_id=? AND type='text' "
            "AND time_created<=? AND time_updated<=? ORDER BY time_created",(session,until,until)):
        part=json_object(payload)
        if not isinstance(part,dict):continue
        text=part.get("text")
        if isinstance(text,str):
            moment=updated if isinstance(updated,(int,float)) else created
            rows.append((max(window_start,moment),text.strip()))
    return rows


def feedback_state(task,text_rows,last_tool_ms):
    if not task.get("launched") or not task.get("start") or task.get("status")!="exited":return "unverified"
    if not text_rows or last_tool_ms is None:return "unverified"
    return "present" if any(text and moment>=last_tool_ms-1 for moment,text in text_rows) else "missing"


def unverified_fields(task,launched,fields,feedback,ttft_observed,counters,session_evidence,project_unknown):
    """List metrics lacking enough evidence instead of reporting a false zero or absence."""
    if not launched:
        return sorted(["first_code_seconds","first_run_seconds","last_business_edit_seconds","first_complete_verify_seconds",
                       "last_valid_verify_seconds","last_complete_verify_seconds","last_capture_seconds","feedback","ttft_ms"])
    missing=[]
    if not session_evidence:
        missing.extend(name for name,_ in fields);missing.extend(COUNT_KEYS)
    elif task.get("status")!="exited":missing.extend(name for name,value in fields if value is None)
    if project_unknown:missing.extend(("first_code_seconds","last_business_edit_seconds","business_edits","capture_before_last_edit"))
    if feedback=="unverified":missing.append("feedback")
    if ttft_observed==0:missing.append("ttft_ms")
    if counters.get("unknown_failures",0):missing.append("failure_intent")
    return sorted(set(missing))


def recover_shell(output,root):
    """Accept only a bounded OpenCode spool matching both halves of this exact event."""
    marker=re.search(r"\n\n\[part of lines? [^\]\r\n]+; full output saved to ([^\]\r\n]+\.out)\]\n\n",output)
    if not marker:return None
    path=Path(marker[1])
    if not path.is_absolute() or not re.fullmatch(r"sh_\w+\.out",path.name):return None
    try:
        if path.resolve().parent.parent!=root.resolve() or path.stat().st_size>16*1024*1024:return None
        head=output[:marker.start()]
        tail=re.sub(r"[\r\n]*Exit code: -?\d+\s*\Z","",output[marker.end():]).rstrip()
        if min(len(head),len(tail))<64:return None
        # Read raw text: read_text() rewrites CRLF to LF and can never match
        # OpenCode's Windows spool byte-for-byte, even when recovery is valid.
        whole=path.read_bytes().decode("utf8").rstrip()
        # Spools hold raw command output, not only JSON receipts. The bounded
        # path plus both matching boundaries is the integrity check.
        if whole.startswith(head) and whole.endswith(tail):
            return whole
    except (OSError,UnicodeError,ValueError):
        return None


def tool_events(db,session,until):
    for payload,created,updated in db.execute(
            "SELECT data,time_created,time_updated FROM session_part WHERE session_id=? AND type='tool' "
            "AND time_created<=? AND time_updated<=? ORDER BY time_created",(session,until,until)):
        part=json.loads(payload);name,state=part["name"],part["state"]
        params=state.get("input") if isinstance(state.get("input"),dict) else {}
        path=str(params.get("filePath") or params.get("path") or "")
        output="".join(p.get("text","") for p in state.get("content",[]) if isinstance(p,dict))
        if name=="shell" and (state.get("metadata") or {}).get("truncated"):
            whole=recover_shell(output,candidate.database().parent/"shell")
            state["spool"]="recovered" if whole else "missing"
            if whole:output=whole
        yield name,state,params,path,output,created,updated


def successful_command(op,args,meta,info):
    if not info or "--help" in args or "--evidence" in args:return False
    if op=="verify":return meta.get("exit")==0 and bool(info["verify"])
    return op=="run" and meta.get("exit") in (0,None) and info["runnable"]


def shell_success_targets(command,output,meta,task_id):
    info=receipt(output) if output else None
    for match in COMMAND.finditer(command):
        op,args=match.group(1).lower(),match.group(2)
        if not successful_command(op,args,meta,info):continue
        target=command_path(args,task_id)
        if target and not AUXILIARY.search("/"+target.lower()):yield target.lower()


def register_entry(target,entries,roots):
    if target.endswith(SOURCE_EXT):entries.add(target)
    roots.add(target_root(target))


def project_scope(task,events,task_id):
    roots=set(task.get("sources",{}))
    entries={(name+"/main.py").lower() for name in task.get("sources",{})}
    for name,state,params,path,output,created,updated in events:
        if state.get("status")!="completed":continue
        if name in ("write","edit"):
            relative,inside=task_relative(path,task_id);relative=relative.lower()
            if inside and not AUXILIARY.search(relative) and relative.rsplit("/",1)[-1]=="main.py":
                register_entry(relative,entries,roots)
        elif name=="shell" and params.get("command"):
            for target in shell_success_targets(params["command"],output,state.get("metadata") or {},task_id):
                register_entry(target,entries,roots)
    return roots,entries


def edit_role(relative,roots,entries):
    if not relative.endswith(SOURCE_EXT) or AUXILIARY.search(relative):return None
    if not roots:return "unknown"
    if not within_project(relative,roots):return None
    return "business" if relative in entries or not relative.endswith(".py") else "script"


def project_key(relative,roots):
    """Map a task-relative business path to its owning project directory."""
    if relative in ("",".","main.py"):return "." if "." in roots else None
    matches=[root for root in roots if root!="." and (relative==root or relative.startswith(root+"/"))]
    if matches:return max(matches,key=len)
    return "." if "." in roots else None


class ToolScan:
    def __init__(self,roots,entries,until,window_start):
        self.roots,self.entries,self.until,self.window_start=roots,entries,until,window_start
        self.counters=Counter();self.scripts,self.failed,self.sources=set(),set(),set()
        self.verify_history={};self.tool_intervals=[];self.raw_tool_intervals=[]
        self.verifications=defaultdict(list);self.last_edit_by_project={}
        self.skill_calls=0
        self.first_complete_verify=None
        self.last_edit_ms=self.complete_start_ms=None
        self.pauses=[]
        self.first=self.first_run=self.last_edit=self.last_valid_verify=self.last_complete_verify=self.last_capture=None
        self.business_edits=0;self.project_unknown=False;self.last_tool_ms=None;self.tool_count=0

    def add(self,name,state,params,path,output,created,updated,task_id,start):
        self.tool_count+=1
        if state.get("spool"):self.counters["spool_"+state["spool"]]+=1
        count_recovery(name,state,params,self.failed,self.counters)
        completed=state.get("status")=="completed"
        if completed:
            if name=="skill":self.note_skill(params,output)
            elif name in ("write","edit"):self.note_edit(path,updated,task_id,start)
        count_exploration(self.counters,name,path,params,state,output,self.first,task_id)
        low,high=max(created,self.window_start),min(updated,self.until)
        if high>low:self.tool_intervals.append((low,high));self.raw_tool_intervals.append((low,high))
        self.last_tool_ms=high if self.last_tool_ms is None else max(self.last_tool_ms,high)
        if completed and name=="shell" and params.get("command"):
            natural_ms=max(0,high-low)
            self.note_shell(state,output,low,updated,start,active_ms([(low,high)],self.pauses),natural_ms,task_id)

    def note_skill(self,params,output):
        skill_id=str(params.get("id",""))
        if skill_id!="corig" and not skill_id.startswith("corig-"):return
        self.skill_calls+=1
        origins=re.findall(r"Base directory for this skill: ([^\r\n]+)",output)
        self.sources.update(origins or ["unknown"])

    def note_edit(self,path,updated,task_id,start):
        relative,inside=task_relative(path,task_id)
        if not inside:return
        role=edit_role(relative.lower(),self.roots,self.entries)
        if role=="business":
            self.business_edits+=1
            moment=elapsed(updated,start,self.until)
            self.last_edit=latest(self.last_edit,moment)
            self.last_edit_ms=latest(self.last_edit_ms,updated)
            owner=project_key(relative,self.roots)
            if owner is not None:self.last_edit_by_project[owner]=latest(self.last_edit_by_project.get(owner),updated)
            if self.first is None:
                self.first=moment;self.counters["before_code"]=self.counters["tools"]
        elif role=="script":self.scripts.add(path)
        elif role=="unknown":self.project_unknown=True

    def note_shell(self,state,output,created,updated,start,duration_ms,natural_ms,task_id):
        trace={"task_id":task_id,"verifies":[]}
        ran=count_shell(state,output,self.counters,self.first is not None,duration_ms,trace,natural_ms)
        moment=elapsed(updated,start,self.until)
        if ran and self.first_run is None:self.first_run=moment
        if trace.get("capture"):self.last_capture=latest(self.last_capture,moment)
        for event in trace["verifies"]:self.note_verify(event,moment,created,updated)

    def note_verify(self,event,moment,created,updated):
        kind=event["kind"]
        target=event.get("target")
        if target:
            self.verifications[target].append(dict(event,kind=kind,
                scope_satisfied=bool(event.get("scope_ok")) if kind else None,
                started_ms=created,completed_ms=updated))
        if kind:
            self.counters["verify_complete" if kind=="passed" else "verify_partial"]+=1
            self.last_valid_verify=latest(self.last_valid_verify,moment)
            if kind=="passed":
                if self.first_complete_verify is None or moment is not None and moment<self.first_complete_verify:
                    self.first_complete_verify=moment
                self.last_complete_verify=latest(self.last_complete_verify,moment)
                self.complete_start_ms=latest(self.complete_start_ms,created)
        record_verify(self.counters,self.verify_history,event)


def scan_tools(db,task,until,window_start,pauses=None):
    task_id=task["id"];start=task.get("start")
    events=list(tool_events(db,task["session"],until))
    roots,entries=project_scope(task,events,task_id)
    scan=ToolScan(roots,entries,until,window_start)
    scan.skill_reads=set()
    scan.pauses=list(pauses or [])
    for name,state,params,path,output,created,updated in events:
        if name=="read" and state.get("status")=="completed":
            normalized=path.replace(chr(92),"/")
            if re.search(r"/corig(?:-[^/]+)?/SKILL\.md$",normalized):
                scan.skill_reads.add(normalized)
        scan.add(name,state,params,path,output,created,updated,task_id,start)
    counters=scan.counters
    counters["unmatched_failures"]=len(scan.failed)
    if task.get("arm")=="C" and scan.skill_reads:counters["contaminated"]=1
    if skill_contaminated(task,scan.sources):counters["contaminated"]=1
    if skill_evidence_missing(task,scan.sources):counters["skill_evidence_missing"]=1
    counters["skill_tool_calls"]=scan.skill_calls
    counters["skill_file_reads"]=len(scan.skill_reads)
    return counters,scan


def _source_hash():
    """Load CoRig's own project source digest instead of duplicating its rules."""
    sdk=Path(__file__).resolve().parents[2]/"sdk"
    if sdk.is_dir() and str(sdk) not in sys.path:sys.path.insert(0,str(sdk))
    try:
        from verification.evidence import source_hash
        return source_hash
    except (ImportError,OSError):return None


def final_project_digests(task,batch):
    """Hash final project entries through CoRig; unknown when the proof workspace is absent."""
    projects=list((task.get("sources") or {}).keys())
    workspace=task.get("workspace") or (str(Path(batch)/task["id"]) if batch else None)
    hasher=_source_hash() if workspace else None
    result={}
    for name in projects:
        digest=None
        if hasher:
            entry=Path(workspace)/name/"main.py"
            try:
                if entry.is_file():digest=hasher(entry)
            except (OSError,ValueError,KeyError,TypeError):digest=None
        result[name]=digest
    return result


def owner_project(target,projects):
    """Resolve a normalized verification target to its single owning project."""
    target=business_target(target)
    if target==".":return projects[0] if len(projects)==1 else None
    for name in sorted(projects,key=len,reverse=True):
        if target==name or target.startswith(name+"/"):return name
    return None


def event_time(ms,start,pauses,effective=True):
    if ms is None or start is None:return None
    seconds=round(max(0.0,ms/1000-start),1)
    if not effective:return seconds
    return active_seconds(seconds,start,pauses) if pauses is not None else None


def project_attribution(task,scan,start,pauses,final_digests,candidate_state=None):
    """Separate time order, final digest, scope, verification and evidence sufficiency.

    Per-layer aggregation: only eligible complete events light a layer
    (final digest match, started at/after the last business edit, satisfied
    scope; grouped by project + digest + candidate identity). A later
    uncovered layer (e.g. a screenshot-only entrypoint) never erases a lit
    layer; a later eligible failed layer downgrades it and evidence_status
    reports the downgrade. Scan events carry no per-event candidate id, so
    the candidate dimension is the task candidate passed in here;
    attribution_summary remains the final-candidate gate.
    """
    projects=list(final_digests)
    cand=candidate_state if isinstance(candidate_state,dict) else {}
    candidate_ok=cand.get("status")!="mismatch" and (not cand.get("recorded") or cand.get("status")=="verified")
    rows={}
    def row_for(key,digest):
        if key not in rows:
            rows[key]=dict(project=key,verification_targets=[],final_source_sha256=digest,
                last_business_edit_seconds=None,
                first_complete_verify_seconds=None,first_complete_verify_after_last_edit=None,
                last_verification_after_last_edit=None,verification_after_last_edit=None,
                final_source_digest_matches=None,verification_scope_satisfied=None,
                latest_complete_receipt_sha256=None,latest_complete_digest=None,
                first_effective_verify_seconds=None,last_effective_verify_seconds=None,
                business_verified=None,business_layer=None,data_layer=None,data_verified=None,evidence_status="insufficient_evidence",
                interaction_layer=None,interaction_verified=None,
                last_valid_verify_seconds=None,last_complete_verify_seconds=None)
        return rows[key]
    for name in projects:row_for(name,final_digests.get(name))
    # Merge every verification target of one project before judging it: a
    # screenshot-only entrypoint must not erase an earlier business-covered
    # verification on the same final source, and entries of different
    # projects (or unknown owners) are never merged.
    grouped={}
    for target in scan.verifications:
        owner=owner_project(target,projects)
        key=owner if owner is not None else target
        grouped.setdefault(key,dict(owner=owner,targets=[],events=[]))
        grouped[key]["targets"].append(target)
        grouped[key]["events"].extend(scan.verifications[target])
    for key,group in grouped.items():
        owner=group["owner"]
        known_owner=owner is not None
        row=row_for(key,final_digests.get(owner) if known_owner else None)
        row["verification_targets"]=list(group["targets"])
        events=sorted(group["events"],key=lambda e:(e["completed_ms"],e["started_ms"]))
        complete=[e for e in events if e.get("kind")=="passed"]
        valid=[e for e in events if e.get("kind")]
        edit_ms=scan.last_edit_by_project.get(key) if known_owner else None
        digest=row["final_source_sha256"]
        if known_owner and edit_ms is not None:
            row["last_business_edit_seconds"]=event_time(edit_ms,start,pauses)
        def after_ok(event):
            if edit_ms is not None:return event["started_ms"]>=edit_ms
            return scan.business_edits==0
        def eligible(event):
            return candidate_ok and digest is not None and event.get("digest")==digest and after_ok(event)
        # A failure can revoke a prior result only for the same verify command
        # and entry. Keep unrelated scopes and screenshot-only results separate.
        passed_scopes=set()
        failed_scopes=set()
        for event in events:
            if not eligible(event):continue
            scope=(event.get("target"),event.get("args"))
            if event.get("scope_satisfied"):
                passed_scopes.add(scope)
                failed_scopes.discard(scope)
            elif event.get("failed_verify") and scope in passed_scopes:
                failed_scopes.add(scope)
        def layer_walk(field,covered):
            layers={}
            downgraded=set()
            for event in events:
                if not eligible(event):continue
                scope=(event.get("target"),event.get("args"))
                token=event.get(field)
                if token=="failed" and (event.get("scope_satisfied") or event.get("failed_verify")):
                    if layers.get(scope) is True:downgraded.add(scope)
                    layers[scope]=False
                elif event.get("scope_satisfied"):
                    if token in covered:
                        layers[scope]=True
                        downgraded.discard(scope)
                    elif token in ("uncovered","partial") and scope not in layers:
                        layers[scope]=False
            state=False if downgraded else True if True in layers.values() else False if layers else None
            return state,bool(downgraded)
        business_state,business_down=layer_walk("business_layer",set(BUSINESS_COVERED_LAYERS))
        data_state,data_down=layer_walk("data_layer",set(DATA_COVERED_LAYERS))
        interaction_state,interaction_down=layer_walk("interaction_layer",set(INTERACTION_COVERED_LAYERS))
        row["business_verified"]=business_state;row["data_verified"]=data_state;row["interaction_verified"]=interaction_state
        first=complete[0] if complete else None
        latest=complete[-1] if complete else None
        last_valid=valid[-1] if valid else None
        layer_source=latest or last_valid
        if layer_source:
            row["business_layer"]=layer_source.get("business_layer")
            row["data_layer"]=layer_source.get("data_layer")
            row["interaction_layer"]=layer_source.get("interaction_layer")
        def explicit(field):
            return any(e.get(field) is not None for e in complete)
        if first:
            row["first_complete_verify_seconds"]=event_time(first["completed_ms"],start,pauses)
            row["first_complete_verify_after_last_edit"]=(first["started_ms"]>=edit_ms) if edit_ms is not None else (True if scan.business_edits==0 else None)
        if last_valid:
            row["last_valid_verify_seconds"]=event_time(last_valid["completed_ms"],start,pauses)
        if latest:
            row["last_complete_verify_seconds"]=event_time(latest["completed_ms"],start,pauses)
            row["latest_complete_digest"]=latest.get("digest")
            row["latest_complete_source_sha256"]=latest.get("digest")
            after=(latest["started_ms"]>=edit_ms) if edit_ms is not None else (True if scan.business_edits==0 else None)
            row["last_verification_after_last_edit"]=after
            row["verification_after_last_edit"]=after
            row["final_source_digest_matches"]=(latest.get("digest")==digest) if digest else None
            row["verification_scope_satisfied"]=bool(latest.get("scope_satisfied"))
            effective=[e for e in complete if eligible(e) and e.get("scope_satisfied")
                       and e.get("business_layer") in BUSINESS_COVERED_LAYERS]
            if effective:
                row["first_effective_verify_seconds"]=event_time(min(effective,key=lambda e:e["completed_ms"])["completed_ms"],start,pauses)
                row["last_effective_verify_seconds"]=event_time(max(effective,key=lambda e:e["completed_ms"])["completed_ms"],start,pauses)
            downgraded=("business" if business_down else "data" if data_down else "interaction" if interaction_down else None)
            if downgraded:
                row["evidence_status"]=downgraded+"_failed"
            elif failed_scopes:
                row["evidence_status"]="request_failed"
            elif business_state is True:
                row["business_verified"]=True;row["evidence_status"]="verified"
            elif row["final_source_digest_matches"] is False:
                row["business_verified"]=False
                if data_state is not True:row["data_verified"]=False
                if interaction_state is not True:row["interaction_verified"]=False
                row["evidence_status"]="digest_mismatch"
            elif after is False:
                row["business_verified"]=False
                if data_state is not True and explicit("data_layer"):row["data_verified"]=False
                if interaction_state is not True and explicit("interaction_layer"):row["interaction_verified"]=False
                row["evidence_status"]="edited_after_verification"
            elif not row["verification_scope_satisfied"]:
                row["business_verified"]=False
                if data_state is not True and explicit("data_layer"):row["data_verified"]=False
                if interaction_state is not True and explicit("interaction_layer"):row["interaction_verified"]=False
                row["evidence_status"]="scope_not_satisfied"
            elif business_state is False or row["business_layer"] in ("uncovered","failed","partial"):
                row["business_verified"]=False;row["evidence_status"]="business_uncovered"
            elif after is None or row["final_source_digest_matches"] is None or row["business_layer"] is None:
                row["business_verified"]=business_state;row["evidence_status"]="insufficient_evidence"
            else:row["business_verified"]=business_state;row["evidence_status"]="insufficient_evidence"
        elif events:
            last_event=max(events,key=lambda e:e["completed_ms"])
            after=(last_event["started_ms"]>=edit_ms) if edit_ms is not None else (True if scan.business_edits==0 else None)
            row["latest_complete_digest"]=last_event.get("digest")
            row["latest_complete_source_sha256"]=last_event.get("digest")
            row["final_source_digest_matches"]=(last_event.get("digest")==digest) if digest else None
            row["verification_scope_satisfied"]=False
            row["business_verified"]=False
            if row["data_layer"] in ("uncovered","failed","partial"):row["data_verified"]=False
            if row["interaction_layer"] in ("uncovered","failed","partial"):row["interaction_verified"]=False
            row["last_verification_after_last_edit"]=after
            row["verification_after_last_edit"]=after
            row["evidence_status"]="scope_not_satisfied" if after is not False else "edited_after_verification"
            if row["last_verification_after_last_edit"] is None:row["business_verified"]=None;row["evidence_status"]="insufficient_evidence"
        elif digest:
            row["evidence_status"]="no_complete_verification"
        if not candidate_ok:
            unknown=None if cand.get("status")!="mismatch" else False
            for field in ("business_verified","data_verified","interaction_verified"):
                row[field]=unknown
            row["evidence_status"]="candidate_unverified" if unknown is None else "candidate_mismatch"
    return {"projects":rows,"verified_projects":[k for k,v in rows.items() if v["business_verified"] is True],
            "unverified_projects":[k for k,v in rows.items() if v["business_verified"] is not True]}

def candidate_identity(task,batch_state):
    """Bind observations to the candidate snapshot; stale or absent identity proves nothing."""
    kit=(batch_state or {}).get("kit") if isinstance(batch_state,dict) else None
    arm=task.get("arm")
    if arm is None and not kit:return None
    identity=dict(arm=arm,kit_sha256=kit.get("sha256") if isinstance(kit,dict) else None,
                  kit_version=kit.get("version") if isinstance(kit,dict) else None,
                  baseline_sha256=task.get("baseline"))
    recorded=bool(isinstance(kit,dict) and kit.get("sha256")) or bool(task.get("baseline"))
    identity["recorded"]=recorded
    current=None
    if isinstance(kit,dict) and kit.get("root") and kit.get("sha256"):
        try:current=(candidate.fingerprint(Path(kit["root"]))==kit)
        except (OSError,ValueError,KeyError,TypeError):current=None
    identity["kit_current"]=current
    identity["status"]="verified" if current is True else "mismatch" if current is False else "unverified"
    return identity


def attribution_summary(rows,candidate_state):
    """Require every project and the live candidate identity; A passing never proves B."""
    projects=rows["projects"]
    values=[row["business_verified"] for row in projects.values()]
    contradicted=any(row["evidence_status"] in ("request_failed","business_failed","data_failed","interaction_failed")
                     for row in projects.values())
    raw=(False if contradicted or any(v is False for v in values) else True if values and all(v is True for v in values) else None)
    status=(candidate_state or {}).get("status")
    if raw is False or status=="mismatch":final=False
    elif raw is True and status=="verified":final=True
    else:final=None
    return dict(rows,all_projects_verified=raw,candidate=candidate_state,
                verified_for_final_candidate=final,
                evidence="sufficient" if final is True else "insufficient")


def measure(db,task,cutoff,batch=None):
    """Read tool and assistant events within the active timeout budget without writing evidence."""
    start,end,launched=task.get("start"),task.get("end"),bool(task.get("launched"))
    recorded_pause_list=pause_ranges(task,start,end)
    recorded=recorded_pause_list is not None
    pauses=recorded_pause_list or []
    deadline=pause_deadline(start,end,cutoff,pauses) if launched and start else 0
    until=(deadline if launched and start else 0)*1000
    pause_ms=[(low*1000,high*1000) for low,high in pauses]
    window_start=(start or 0)*1000
    session=task["session"]
    counters,scan=scan_tools(db,task,until,window_start,pause_ms)
    for key in COUNT_KEYS:
        if key!="before_code":counters.setdefault(key,0)
    counters.setdefault("verify_run",0)
    counters.setdefault("verify_shell_ms",0)
    counters.setdefault("natural_verify_shell_ms",0)
    wall=round(end-start,1) if launched and start and end is not None else None
    def active(seconds):
        if seconds is None:return None
        # Historical batches predate pause telemetry. Keep the published raw
        # wall-clock fields compatible, but label pause evidence unknown; the
        # explicit effective-* attribution fields remain null in that case.
        if not recorded:return round(seconds,1)
        return active_seconds(seconds,start,pause_ms)
    natural=dict(seconds=wall,first_code_seconds=scan.first,first_run_seconds=scan.first_run,
        last_business_edit_seconds=scan.last_edit,last_valid_verify_seconds=scan.last_valid_verify,
        first_complete_verify_seconds=scan.first_complete_verify,last_complete_verify_seconds=scan.last_complete_verify,
        last_capture_seconds=scan.last_capture)
    effective={key:active(value) for key,value in natural.items()}
    for attr,key in (("first","first_code_seconds"),("first_run","first_run_seconds"),
                     ("last_edit","last_business_edit_seconds"),("last_valid_verify","last_valid_verify_seconds"),
                     ("first_complete_verify","first_complete_verify_seconds"),
                     ("last_complete_verify","last_complete_verify_seconds"),("last_capture","last_capture_seconds")):
        setattr(scan,attr,effective[key])
    before_scan=scan.last_tool_ms
    intervals,models,tokens,messages,errors=assistant_samples(db,session,until,window_start)
    text_rows=assistant_texts(db,session,until,window_start)
    feedback=feedback_state(task,text_rows,before_scan)
    session_evidence=bool(scan.tool_count or messages or text_rows)
    fields=[("first_code_seconds",scan.first),("first_run_seconds",scan.first_run),
            ("last_business_edit_seconds",scan.last_edit),("last_valid_verify_seconds",scan.last_valid_verify),
            ("first_complete_verify_seconds",scan.first_complete_verify),
            ("last_complete_verify_seconds",scan.last_complete_verify),("last_capture_seconds",scan.last_capture)]
    capture_before=(scan.last_capture<scan.last_edit if scan.last_capture is not None and scan.last_edit is not None else None)
    unverified=unverified_fields(task,launched,fields,feedback,len(intervals),counters,session_evidence,scan.project_unknown)
    if not recorded and launched:
        for name in ("seconds","first_code_seconds","first_run_seconds","last_business_edit_seconds",
                     "first_complete_verify_seconds","last_valid_verify_seconds","last_complete_verify_seconds",
                     "last_capture_seconds","ttft_ms","tool_wall_ms","verify_shell_ms","pause_evidence"):
            if name not in unverified:unverified.append(name)
    if not session_evidence and launched and "verify_shell_ms" not in unverified:unverified.append("verify_shell_ms")
    if launched and task.get("arm") in ("A","B","C") and "skill_used" not in unverified:
        unverified.append("skill_used")
    if counters.get("spool_missing"):unverified.append("truncated_shell")
    final_digests=final_project_digests(task,batch)
    candidate_state=candidate_identity(task,batch)
    attribution=attribution_summary(project_attribution(task,scan,start,pause_ms if recorded else None,final_digests,candidate_state),candidate_state)
    verified_rows=[row for row in attribution["projects"].values() if row["business_verified"] is True]
    first_effective=min((row["first_effective_verify_seconds"] for row in verified_rows
                         if row["first_effective_verify_seconds"] is not None),default=None)
    last_effective=max((row["last_effective_verify_seconds"] for row in verified_rows
                        if row["last_effective_verify_seconds"] is not None),default=None)
    natural_tool_ms=union_ms(scan.raw_tool_intervals)
    natural_ttft_ms=union_ms(intervals)
    effective_tool_ms=active_ms(scan.tool_intervals,pause_ms) if recorded else natural_tool_ms
    effective_ttft_ms=active_ms(intervals,pause_ms) if recorded else natural_ttft_ms
    exit_normal=task.get("status")=="exited"
    return dict(observed_models=models,tokens=tokens,provider_errors=errors,skill_sources=sorted(scan.sources),
                skill_reads=sorted(scan.skill_reads),skill_invoked=scan.skill_calls>0,
                skill_file_read=bool(scan.skill_reads),skill_used=None,skill_usage="not_assessed",
                wall_seconds=wall,
                id=task["id"],arm=task.get("arm"),repeat=task.get("repeat"),status=task["status"],
                exit_normal=exit_normal,feedback_present=feedback=="present",project_acceptance="not_assessed",
                launched=launched,prepare_seconds=task.get("prepare_seconds"),
                pause_evidence="recorded" if recorded else "missing",
                seconds=effective["seconds"],natural_seconds=wall,
                first_code_seconds=scan.first,natural_first_code_seconds=natural["first_code_seconds"],
                first_run_seconds=scan.first_run,natural_first_run_seconds=natural["first_run_seconds"],
                last_business_edit_seconds=scan.last_edit,natural_last_business_edit_seconds=natural["last_business_edit_seconds"],
                first_complete_verify_seconds=scan.first_complete_verify,natural_first_complete_verify_seconds=natural["first_complete_verify_seconds"],
                # Ordering alone does not prove a source hash match; project attribution keeps these separate.
                complete_after_last_edit=(scan.complete_start_ms>=scan.last_edit_ms
                    if scan.complete_start_ms is not None and scan.last_edit_ms is not None and not scan.project_unknown else None),
                last_valid_verify_seconds=scan.last_valid_verify,natural_last_valid_verify_seconds=natural["last_valid_verify_seconds"],
                last_complete_verify_seconds=scan.last_complete_verify,natural_last_complete_verify_seconds=natural["last_complete_verify_seconds"],
                first_effective_verify_seconds=first_effective,last_effective_verify_seconds=last_effective,
                last_capture_seconds=scan.last_capture,natural_last_capture_seconds=natural["last_capture_seconds"],
                capture_before_last_edit=capture_before,
                business_edits=scan.business_edits,feedback=feedback,other_python_files=len(scan.scripts),
                ttft_ms=effective_ttft_ms,natural_ttft_ms=natural_ttft_ms,
                tool_wall_ms=effective_tool_ms,natural_tool_wall_ms=natural_tool_ms,
                attribution=attribution,candidate=candidate_state,
                unverified=unverified,**counters)


def verify_model(row, requested, effort):
    """Exclude mixed or unavailable assistant model evidence from comparisons."""
    actual=row["observed_models"]
    row["requested_model"]=requested+("#"+effort if effort else "")
    if row["launched"]:
        row["model_unverified"]=not actual or any(
            v.partition("#")[0]!=requested or (effort and v.partition("#")[2]!=effort) for v in actual)


def comparison(rows):
    """Summarize by product and arm. Missing or unverified observations are never zero."""
    groups=defaultdict(list)
    for row in rows:
        if row.get("model_unverified") or row.get("contaminated") or row.get("skill_evidence_missing"):continue
        groups[(row["id"].partition("-")[2],row["arm"])].append(row)
    for (task,arm),group in groups.items():
        stats={};launched=[r for r in group if r.get("launched",True)]
        for key in WAIT_KEYS:
            values=[r[key] for r in launched if key in r and r[key] is not None and key not in r.get("unverified",())]
            if values:stats[key]=dict(n=len(values),median=median(values),span=max(values)-min(values))
        for key in COUNT_KEYS:
            values=[r[key] for r in launched if key in r and key not in r.get("unverified",())]
            if values:stats[key]=dict(n=len(values),median=median(values),span=max(values)-min(values))
        models=sorted({name for row in launched for name in row.get("observed_models",[])})
        feedback=Counter(r.get("feedback","unverified") for r in group)
        yield dict(task=task,arm=arm,observed_models=models,status=Counter(r["status"] for r in group),
                   exit_normal=sum(1 for r in group if r.get("exit_normal",r.get("status")=="exited")),
                   feedback=feedback,feedback_present=feedback.get("present",0),
                   project_acceptance="not_assessed",metrics=stats)


if __name__=="__main__":
    parser=ArgumentParser(description=__doc__)
    parser.add_argument("batch",type=Path)
    parser.add_argument("--summary",action="store_true")
    parser.add_argument("--seconds",type=int,default=86400)
    parser.add_argument("--database",type=Path,default=None,
                        help="默认使用 XDG_DATA_HOME（或用户目录 .local/share）下的 opencode/opencode.db")
    args=parser.parse_args()
    snapshot=json.loads((args.batch/"tasks.json").read_bytes())
    tasks=snapshot["tasks"]
    requested=snapshot["model"].partition("#")[0]
    effort=snapshot.get("effort") or snapshot["model"].partition("#")[2]
    database=args.database or candidate.database()
    with sqlite3.connect(database.resolve(strict=True).as_uri()+"?mode=ro",uri=True) as db:
        rows=[measure(db,task,args.seconds,batch=args.batch) for task in tasks]
        for row in rows:verify_model(row,requested,effort)
        for result in comparison(rows) if args.summary else rows:print(json.dumps(result))
