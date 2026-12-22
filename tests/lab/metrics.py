"""Read-only, post-run counters from the selected OpenCode sessions. No model calls."""
from argparse import ArgumentParser
from collections import Counter, defaultdict
from statistics import median
import json
from pathlib import Path
import re
import shlex
import sqlite3

import candidate


COMMAND=re.compile(r"""(?im)(?:^|[;{&|])\s*(?:&\s*)?corig(?:\.exe)?\s+([a-z-]+)\b([^;\r\n}&|]*)""")
AUXILIARY=re.compile(r"(?i)(?:^|[/\\])(?:tests[/\\]|tools[/\\]|__init__\.py|_?verify[_.]|probe[_.]|cleanup[_.]|scratch[_.]|test_)")
IMPLEMENTATION=re.compile(r"(?i)(?:^|/)(?:sdk|web|builtin|resources|runtime|api)(?:/|$)")
ABSOLUTE=re.compile(r"^(?:[A-Za-z]:[/\\]|/)")
SOURCE_EXT=(".py",".html",".css",".js")
VALUE_OPTIONS={"--exercise","--scenario","--evidence","--offline-key","--replay","--output","--size","--sizes","--receipt"}
WAIT_KEYS=("seconds","first_code_seconds","first_run_seconds","ttft_ms","tool_wall_ms",
           "last_business_edit_seconds","last_valid_verify_seconds","last_complete_verify_seconds","last_capture_seconds")
COUNT_KEYS=("tools","before_code","renderer","same_verify_command","same_business_reverify",
            "changed_verify_options","different_business_verify","empty",
            "impl_reads","impl_chars","verify_complete","verify_partial","unknown_failures")
EMPTY_RECEIPT=dict(failed=False,starter=False,digest=None,app=None,pages=False,path=False,
                   verify=None,runnable=False,captured=False)


def json_object(text):
    try:
        value=json.loads(text)
    except (TypeError,ValueError):
        return None
    return value if isinstance(value,dict) else None


def matched_text(value,pattern):
    return value if isinstance(value,str) and re.fullmatch(pattern,value) else None


def normalized_verdict(data,reports):
    verdict=data.get("verdict")
    if verdict in ("passed","partial","failed"):return verdict
    found={row.get("verdict") for row in reports}
    for value in ("failed","partial","passed"):
        if value in found:return value
    return "passed" if data.get("ok") is True else None


def has_positive_pages(data,reports):
    if isinstance(data.get("pages"),int) and data["pages"]>0:return True
    return any(isinstance(row.get("pages"),int) and row["pages"]>0 for row in reports)


def verify_outcome(digest,failed,starter,reports_ok,reviewed,verdict):
    if not digest or failed or starter:return None
    if not reports_ok or reviewed==0:return None
    return verdict if verdict in ("passed","partial") else None


def runnable_outcome(failed,starter,app,pages):
    if failed or starter:return False
    return bool(app or pages)


def receipt_fields(data,reports):
    verdict=normalized_verdict(data,reports)
    digest=matched_text(data.get("source_sha256"),r"[0-9a-f]{64}")
    app=matched_text(data.get("app"),r"[0-9a-f]{16}")
    pages=has_positive_pages(data,reports)
    starter=data.get("starter") is True or any(row.get("starter") for row in reports)
    reports_ok=not isinstance(data.get("reports"),list) or bool(reports)
    failed=data.get("ok") is False or verdict=="failed"
    path=bool({"path","width","height","digest","output"}&set(data))
    verify=verify_outcome(digest,failed,starter,reports_ok,data.get("reviewed"),verdict)
    return dict(failed=failed,starter=starter,digest=digest,app=app,pages=pages,path=path,
                verify=verify,runnable=runnable_outcome(failed,starter,app,pages),
                captured=not failed and path)


def receipt(text):
    data=json_object(text)
    if not isinstance(data,dict):return dict(EMPTY_RECEIPT)
    raw=data.get("reports")
    reports=[row for row in raw if isinstance(row,dict)] if isinstance(raw,list) else []
    return receipt_fields(data,reports)


def union_ms(intervals):
    """Return covered milliseconds, counting overlapping intervals once."""
    total,end=0,None
    for low,high in sorted(intervals):
        if high<=low:continue
        if end is None or low>end:total,end=total+high-low,high
        elif high>end:total,end=total+high-end,high
    return int(round(total))


def elapsed(ms,start,until):
    return round(max(0.0,(min(ms,until) if until is not None else ms)/1000-start),1) if start else None


def latest(current,moment):
    return moment if current is None else max(current,moment)


def command_path(args,task_id=None):
    try:
        tokens=shlex.split(args,posix=False)
    except ValueError:
        tokens=args.split()
    skip=False
    for token in tokens:
        if skip:skip=False;continue
        if token.startswith("-"):
            if "=" not in token and token.split("=",1)[0] in VALUE_OPTIONS:skip=True
            continue
        if token.startswith((">","<")) or re.match(r"^\d*>",token):continue
        value=token.strip('"\'').replace("\\","/")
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


def shell_envelope(state,text,result,duration_ms):
    commands=list(COMMAND.finditer(state["input"]["command"]))
    if not commands:return None
    meta=state.get("metadata") or {}
    if any(command[1].lower()=="verify" for command in commands):result["verify_shell_ms"]+=duration_ms
    if meta.get("exit") not in (0,None):result["shell_failed"]+=1
    return commands,meta,receipt(text) if text else dict(EMPTY_RECEIPT)


def record_verify_command(args,info,success,trace):
    key=re.sub(r"""\s+--output(?:=|\s+)(?:"[^"]+"|'[^']+'|\S+)""","",args).strip()
    if trace is not None:
        target=business_target(command_path(args,trace.get("task_id")))
        trace.setdefault("verifies",[]).append(dict(args=key,target=target,digest=info["digest"],
                                                     kind=info["verify"] if success else None))


def empty_call(single,success,silent):
    return single and success and silent


def runnable_shell(edited,failed_exit,info):
    return edited and not failed_exit and info["runnable"]


def count_shell(state,text,result,edited,duration_ms=0,trace=None):
    """Keep shell envelopes separate from successful application receipts."""
    envelope=shell_envelope(state,text,result,duration_ms)
    if envelope is None:return False
    commands,meta,info=envelope
    success=meta.get("exit")==0
    failed_exit=meta.get("exit") not in (0,None)
    single=len(commands)==1 and commands[0].start()==0
    silent=text.strip() in ("","(no output, exit code 0)")
    runnable=runnable_shell(edited,failed_exit,info)
    captured=success and info["captured"]
    ran=False
    for match in commands:
        op,args=match.group(1).lower(),match.group(2)
        if "--help" in args:continue
        if is_capture_command(op,args):
            if trace is not None:
                if captured:trace["capture"]=True
            continue
        if not proper_op(op,args):continue
        result["verify_run"]+=1
        if empty_call(single,success,silent):result["empty"]+=1
        if op=="verify":record_verify_command(args,info,success,trace)
        if runnable:ran=True
    return ran


def business_target(target):
    """Normalize entry paths so a project directory and its main.py share one target."""
    if not target:return None
    value=re.sub(r"/+","/",str(target).replace("\\","/")).rstrip("/") or "."
    while value.startswith("./"):value=value[2:]
    if value.rsplit("/",1)[-1]=="main.py":
        value=value.rsplit("/",1)[0] if "/" in value else "."
    return value or "."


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
            token_row=message.get("tokens") if isinstance(message.get("tokens"),dict) else {}
            for key in ("input","output","reasoning"):
                value=token_row.get(key)
                if isinstance(value,int):tokens[key]+=value
        first_token=timing.get("firstToken")
        if isinstance(first_token,(int,float)) and created<=first_token<=until:
            intervals.append((max(created,window_start),first_token))
    return intervals,sorted(models),dict(tokens),messages


def assistant_usage(db,session,until):
    intervals,models,tokens,_=assistant_samples(db,session,until)
    return union_ms(intervals),models,tokens


def assistant_texts(db,session,until,window_start=0):
    """Use assistant text parts as evidence of a closing response, not semantic feedback."""
    rows=[]
    for payload,created,updated in db.execute(
            "SELECT data,time_created,time_updated FROM session_part WHERE session_id=? AND type='text' AND time_created<=? ORDER BY time_created",(session,until)):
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
        return sorted(["first_code_seconds","first_run_seconds","last_business_edit_seconds",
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


def tool_events(db,session,until):
    for payload,created,updated in db.execute(
            "SELECT data,time_created,time_updated FROM session_part WHERE session_id=? AND type='tool' AND time_created<=? ORDER BY time_created",(session,until)):
        part=json.loads(payload);name,state=part["name"],part["state"]
        params=state.get("input") if isinstance(state.get("input"),dict) else {}
        path=str(params.get("filePath") or params.get("path") or "")
        output="".join(p.get("text","") for p in state.get("content",[]) if isinstance(p,dict))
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


class ToolScan:
    def __init__(self,roots,entries,until,window_start):
        self.roots,self.entries,self.until,self.window_start=roots,entries,until,window_start
        self.counters=Counter();self.scripts,self.failed,self.sources=set(),set(),set()
        self.verify_history={};self.tool_intervals=[]
        self.first=self.first_run=self.last_edit=self.last_valid_verify=self.last_complete_verify=self.last_capture=None
        self.business_edits=0;self.project_unknown=False;self.last_tool_ms=None;self.tool_count=0

    def add(self,name,state,params,path,output,created,updated,task_id,start):
        self.tool_count+=1
        count_recovery(name,state,params,self.failed,self.counters)
        completed=state.get("status")=="completed"
        if completed:
            if name=="skill":self.note_skill(params,output)
            elif name in ("write","edit"):self.note_edit(path,updated,task_id,start)
        count_exploration(self.counters,name,path,params,state,output,self.first,task_id)
        low,high=max(created,self.window_start),min(updated,self.until)
        if high>low:self.tool_intervals.append((low,high))
        self.last_tool_ms=high if self.last_tool_ms is None else max(self.last_tool_ms,high)
        if completed and name=="shell" and params.get("command"):
            self.note_shell(state,output,updated,start,high-low if high>low else 0,task_id)

    def note_skill(self,params,output):
        if not str(params.get("id","")).startswith("corig-"):return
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
            if self.first is None:
                self.first=moment;self.counters["before_code"]=self.counters["tools"]
        elif role=="script":self.scripts.add(path)
        elif role=="unknown":self.project_unknown=True

    def note_shell(self,state,output,updated,start,duration_ms,task_id):
        trace={"task_id":task_id,"verifies":[]}
        ran=count_shell(state,output,self.counters,self.first is not None,duration_ms,trace)
        moment=elapsed(updated,start,self.until)
        if ran and self.first_run is None:self.first_run=moment
        if trace.get("capture"):self.last_capture=latest(self.last_capture,moment)
        for event in trace["verifies"]:self.note_verify(event,moment)

    def note_verify(self,event,moment):
        kind=event["kind"]
        if kind:
            self.counters["verify_complete" if kind=="passed" else "verify_partial"]+=1
            self.last_valid_verify=latest(self.last_valid_verify,moment)
            if kind=="passed":self.last_complete_verify=latest(self.last_complete_verify,moment)
        record_verify(self.counters,self.verify_history,event)


def scan_tools(db,task,until,window_start):
    task_id=task["id"];start=task.get("start")
    events=list(tool_events(db,task["session"],until))
    roots,entries=project_scope(task,events,task_id)
    scan=ToolScan(roots,entries,until,window_start)
    for name,state,params,path,output,created,updated in events:
        scan.add(name,state,params,path,output,created,updated,task_id,start)
    counters=scan.counters
    counters["unmatched_failures"]=len(scan.failed)
    if skill_contaminated(task,scan.sources):counters["contaminated"]=1
    if skill_evidence_missing(task,scan.sources):counters["skill_evidence_missing"]=1
    return counters,scan


def measure(db,task,cutoff):
    """Read tool and assistant events within the selected session and cutoff."""
    start,end,launched=task.get("start"),task.get("end"),bool(task.get("launched"))
    until=(min(end if end is not None else float("inf"),start+cutoff) if launched and start else 0)*1000
    window_start=(start or 0)*1000;session=task["session"]
    counters,scan=scan_tools(db,task,until,window_start)
    for key in COUNT_KEYS:
        if key!="before_code":counters.setdefault(key,0)
    seconds=round(end-start,1) if launched and start and end is not None else None
    intervals,models,tokens,messages=assistant_samples(db,session,until,window_start)
    text_rows=assistant_texts(db,session,until,window_start)
    feedback=feedback_state(task,text_rows,scan.last_tool_ms)
    session_evidence=bool(scan.tool_count or messages or text_rows)
    fields=[("first_code_seconds",scan.first),("first_run_seconds",scan.first_run),
            ("last_business_edit_seconds",scan.last_edit),("last_valid_verify_seconds",scan.last_valid_verify),
            ("last_complete_verify_seconds",scan.last_complete_verify),("last_capture_seconds",scan.last_capture)]
    capture_before=scan.last_capture<scan.last_edit if scan.last_capture is not None and scan.last_edit is not None else None
    unverified=unverified_fields(task,launched,fields,feedback,len(intervals),counters,session_evidence,scan.project_unknown)
    exit_normal=task.get("status")=="exited"
    return dict(observed_models=models,tokens=tokens,skill_sources=sorted(scan.sources),
                id=task["id"],arm=task.get("arm"),repeat=task.get("repeat"),status=task["status"],
                exit_normal=exit_normal,feedback_present=feedback=="present",project_acceptance="not_assessed",
                launched=launched,prepare_seconds=task.get("prepare_seconds"),first_code_seconds=scan.first,
                first_run_seconds=scan.first_run,last_business_edit_seconds=scan.last_edit,
                last_valid_verify_seconds=scan.last_valid_verify,last_complete_verify_seconds=scan.last_complete_verify,
                last_capture_seconds=scan.last_capture,capture_before_last_edit=capture_before,
                business_edits=scan.business_edits,feedback=feedback,other_python_files=len(scan.scripts),
                seconds=seconds,unverified=unverified,ttft_ms=union_ms(intervals),
                tool_wall_ms=union_ms(scan.tool_intervals),**counters)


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
        rows=[measure(db,task,args.seconds) for task in tasks]
        for row in rows:verify_model(row,requested,effort)
        for result in comparison(rows) if args.summary else rows:print(json.dumps(result))
