"""Hash source, runtime and saved evidence."""
import ast
import copy
import hashlib
import json
from pathlib import Path

import catalog

LAYERS=("static","business","layout","visual","interaction","data","delivery","hardware")


def dependencies(entry):
    """Record relative paths so evidence remains usable for unmodified copies."""
    files=catalog.project_files(entry,entry.parent/"_review")
    files[entry.name]=entry
    for name,(folder,info) in catalog.resource_graph(entry,files).items():
        for relative in ("resource.toml","__init__.py",*info["assets"]):
            files["resources/"+name+"/"+relative]=catalog.local_file(folder,relative)
    return {name:hashlib.sha256(path.read_bytes()).hexdigest() for name,path in files.items()}


def source_hash(entry):
    """Use the same graph for delivery, watch, static checks and evidence."""
    digest=hashlib.sha256()
    for name,value in sorted(dependencies(entry).items()):
        digest.update(name.encode()+b"\0"+bytes.fromhex(value))
    return digest.hexdigest()


def evidence_hash(folder,pages):
    """Detect accidental replacement of screenshots and their associated observations."""
    digest=hashlib.sha256((folder/"report.json").read_bytes())
    digest.update((folder/"index.html").read_bytes())
    for index in range(pages):
        digest.update(hashlib.sha256((folder/f"{index:03d}.png").read_bytes()).digest())
    return digest.hexdigest()


def _relative_parts(relative):
    """Reject absolute, traversing and alternate Windows separators before joining paths."""
    if (not isinstance(relative,str) or not relative or relative.startswith("/")
            or "\\" in relative or ":" in relative or "\0" in relative):
        raise ValueError("Unsafe evidence path")
    parts=relative.split("/")
    if any(part in ("",".","..") for part in parts):
        raise ValueError("Unsafe evidence path")
    return parts


def evidence_folder(folder,index):
    """Resolve one row directory below an evidence root without following links."""
    if type(index) is not int or index<0:
        raise ValueError("Unsafe evidence path")
    root=Path(folder).resolve()
    directory=root/str(index)
    if directory.is_symlink() or directory.resolve()!=directory:
        raise ValueError("Unsafe evidence path")
    return directory


def evidence_member(folder,relative):
    """Resolve one declared evidence member strictly inside the row directory."""
    parts=_relative_parts(relative)
    root=Path(folder).resolve()
    path=root.joinpath(*parts)
    if path.is_symlink() or path.resolve()!=path:
        raise ValueError("Unsafe evidence path")
    return path


def checkpoint_entries(row):
    """Return ordered label and file pairs declared by a report row."""
    shots=row.get("checkpoints") if isinstance(row,dict) else None
    if shots is None:return []
    if not isinstance(shots,list):
        raise ValueError("Invalid checkpoint evidence")
    entries=[]
    for shot in shots:
        if not isinstance(shot,dict):
            raise ValueError("Invalid checkpoint evidence")
        relative=shot.get("file")
        _relative_parts(relative)
        entries.append((shot.get("label"),relative))
    return entries


def checkpoint_files(row):
    """Return validated unique checkpoint member names declared by a report row."""
    files=[]
    for _label,relative in checkpoint_entries(row):
        if relative not in files:files.append(relative)
    return files


def gallery_checkpoints(folder,index):
    """Read checkpoint label and file records from the hashed report gallery."""
    try:
        gallery=json.loads((evidence_folder(folder,index)/"report.json").read_text("utf8"))
    except (OSError,ValueError):
        raise ValueError("Evidence files changed") from None
    if not isinstance(gallery,list):
        raise ValueError("Evidence files changed")
    return [(record.get("label"),record.get("file")) for record in gallery
            if isinstance(record,dict) and record.get("kind")=="checkpoint"]


def validate_checkpoint_binding(folder,index,row):
    """Bind manifest checkpoint metadata to records retained in report.json."""
    if checkpoint_entries(row)!=gallery_checkpoints(folder,index):
        raise ValueError("Evidence files changed")


def checkpoint_hash(folder,checkpoints):
    """Hash checkpoint names and bytes in order after validating member paths."""
    digest=hashlib.sha256()
    for shot in checkpoints:
        relative=shot["file"]
        digest.update(relative.encode("utf8")+b"\0")
        digest.update(hashlib.sha256(evidence_member(folder,relative).read_bytes()).digest())
    return digest.hexdigest()


def seal_checkpoints(folder,index,row):
    """Validate checkpoint metadata and record integrity for failure checkpoint images."""
    if not isinstance(row,dict):return row
    pages=row.get("pages")
    if pages:
        if type(pages) is not int or pages<0:
            raise ValueError("Invalid evidence or changed environment")
        files=checkpoint_files(row)
        page_names={f"{i:03d}.png" for i in range(pages)}
        if any(name not in page_names for name in files):
            raise ValueError("Evidence files changed")
        validate_checkpoint_binding(folder,index,row)
        return row
    checkpoints=row.get("checkpoints")
    if not checkpoints:return row
    checkpoint_files(row)
    row["files_sha256"]=checkpoint_hash(evidence_folder(folder,index),checkpoints)
    return row


def review_context():
    """Pin actual SDK, resources, renderer and user appearance, including same-version builds."""
    from common import ROOT
    base=Path(__file__).resolve().parents[2]
    digest=hashlib.sha256()
    for area in ("themes","locales","resources","sdk","web","builtin"):
        for path in sorted((base/area).rglob("*")):
            if path.is_file() and "__pycache__" not in path.parts:
                digest.update(path.relative_to(base).as_posix().encode())
                digest.update(hashlib.sha256(path.read_bytes()).digest())
    for path in (base/"VERSION",base/"corig.exe",ROOT/"appearance.toml",ROOT/"language.toml"):
        if path.is_file():digest.update(path.read_bytes())
    return digest.hexdigest()


def _literal_exercise(node):
    """Parse one top-level literal app.exercise call without executing the project."""
    call=node.value if isinstance(node,ast.Expr) else None
    if not (isinstance(call,ast.Call) and ast.unparse(call.func)=="app.exercise" and call.args and not call.keywords):
        return None
    try:
        name,*steps=[ast.literal_eval(arg) for arg in call.args]
    except (ValueError,TypeError):
        return None
    if not isinstance(name,str) or not steps:
        return None
    return name,steps,call


def declarations(entry):
    """Read literal offline declarations using the same static rules as impact facts."""
    tree=ast.parse(entry.read_text("utf-8-sig"))
    scenarios=[]
    exercises={}
    for node in tree.body:
        parsed=_literal_exercise(node)
        if parsed:
            name,steps,_=parsed
            exercises.setdefault(name,dict(advance=any(isinstance(step,(list,tuple)) and step and step[0]=="advance"
                                                          for step in steps)))
            continue
        for decorator in getattr(node,"decorator_list",()):
            if not (isinstance(decorator,ast.Call) and ast.unparse(decorator.func)=="app.scenario"
                    and decorator.args and not decorator.keywords):
                continue
            try: name=ast.literal_eval(decorator.args[0])
            except (ValueError,TypeError): continue
            if isinstance(name,str) and name not in scenarios:scenarios.append(name)
        if (isinstance(node,ast.Expr) and isinstance(node.value,ast.Call)
                and ast.unparse(node.value.func)=="app.replay" and "replay" not in scenarios):
            scenarios.append("replay")
    return dict(scenarios=scenarios,exercises=exercises)


def impact_facts(entry):
    """Separate literal exercise declarations and packaging options from executable logic."""
    config=catalog.project_settings(entry.parent)
    creation=config.get("creation",{})
    for key in ("output","portable","archive","readme","test_files","shortcut"):
        creation.pop(key,None)
    config_hash=hashlib.sha256(json.dumps(config,sort_keys=True,default=str).encode()).hexdigest()
    tree=ast.parse(entry.read_text("utf-8-sig"))
    cases={}
    code=[]
    for node in tree.body:
        parsed=_literal_exercise(node)
        if parsed:
            name,_,call=parsed
            if name not in cases:
                cases[name]=hashlib.sha256(ast.dump(call).encode()).hexdigest()
                continue
        code.append(ast.dump(node))
    return dict(config=config_hash,entry=entry.name,code=hashlib.sha256(str(code).encode()).hexdigest(),cases=cases)


def current_impact(entry):
    """Compare current files and facts; unparseable source falls back to conservative unknown facts."""
    graph=dependencies(entry)
    try: facts=impact_facts(entry)
    except (SyntaxError,ValueError,OSError,TypeError):
        facts=dict(config=None,entry=None,code=None,cases={})
    return graph,facts


def affected_layers(row,changed,current):
    """Only narrow known changes. Unknown code, data and protocol edits fan out."""
    layers=set(row.get("layers") or LAYERS)
    old=row.get("impact_facts")
    if not isinstance(old,dict) or not old:
        return layers
    affected={"static","delivery"}
    for path in changed:
        if path.lower().endswith((".css",".woff",".woff2")):
            affected.update(("layout","visual","interaction"))
        elif path=="corig.toml" and old.get("config") is not None and old.get("config")==current.get("config"):
            continue
        elif (path==old.get("entry")==current.get("entry") and old.get("code") is not None
              and old.get("code")==current.get("code")):
            old_cases=old.get("cases") if isinstance(old.get("cases"),dict) else {}
            cases=current.get("cases") if isinstance(current.get("cases"),dict) else {}
            row["changed_exercises"]=sorted(k for k in old_cases.keys()|cases.keys()
                                            if cases.get(k)!=old_cases.get(k))
            if row.get("exercise") in row["changed_exercises"]:
                return layers
        else:
            return layers
    return affected


# Legacy Beta 10 usability grades: read-only validation for historical evidence
# rows only. New rows carry objective measurements (validate_measurements);
# historical rows are never rewritten and these rules are never relaxed.
USABILITY_GRADES=("unusable","quality_risk","uncovered","normal")


def _number(value):
    return type(value) in (int,float) and value>=0


def validate_usability(value):
    """Legacy read-only: validate a Beta 10 usability envelope; never rewrite it."""
    if not isinstance(value,dict) or type(value.get("version")) is not int or value["version"]!=1:
        raise ValueError("Invalid evidence or changed environment")
    summary=value.get("summary");checks=value.get("checks")
    if (not isinstance(summary,dict) or set(summary)!={*USABILITY_GRADES,"total"}
            or any(type(summary[key]) is not int or summary[key]<0 for key in (*USABILITY_GRADES,"total"))
            or summary["total"]!=sum(summary[key] for key in USABILITY_GRADES)
            or not isinstance(checks,list) or summary["total"]!=len(checks)):
        raise ValueError("Invalid evidence or changed environment")
    counted={grade:0 for grade in USABILITY_GRADES}
    required=("id","component","region","grade","code","reason_code","reason","suggestion",
              "recoverable","blocking","size","effective","required")
    for check in checks:
        if (not isinstance(check,dict) or any(key not in check for key in required)
                or not isinstance(check["id"],str) or not check["id"]
                or any(not isinstance(check[key],str) for key in ("component","region","code","reason_code","reason","suggestion"))
                or check["grade"] not in USABILITY_GRADES
                or type(check["blocking"]) is not bool or check["blocking"]!=(check["grade"]=="unusable")
                or check["recoverable"] not in (None,True,False)
                or not isinstance(check["size"],dict) or not _number(check["size"].get("width")) or not _number(check["size"].get("height"))
                or not isinstance(check["effective"],dict)
                or any(not _number(check["effective"].get(key)) for key in ("width","height"))
                or not isinstance(check["required"],dict)
                or check["required"].get("source") not in ("declared","derived","explicit","unknown","content","default")
                or any(check["required"].get(key) is not None and not _number(check["required"].get(key))
                       for key in ("min_width","min_height","preferred_width","preferred_height"))
                or ("detail" in check and not isinstance(check["detail"],dict))):
            raise ValueError("Invalid evidence or changed environment")
        counted[check["grade"]]+=1
    if any(summary[grade]!=counted[grade] for grade in USABILITY_GRADES):
        raise ValueError("Invalid evidence or changed environment")


# Historical callers/tests may import the legacy validator by its new name.
validate_legacy_usability=validate_usability


# Objective-measurement field whitelists, mirroring the renderer audit in
# web/inspection.js (measurementCheck and its per-surface effective builders).
_MEASUREMENT_TEXT_FIELDS=("id","component","region","code","reason_code","reason")
_MEASUREMENT_SIZE_FIELDS={"width","height"}
_MEASUREMENT_REQUIRED_FIELDS={"min_width","min_height","preferred_width","preferred_height","source"}
# effective is deliberately not key-whitelisted: each renderer surface adds
# its own measured extensions (workspace sources, editor padding metrics,
# table row counts, canvas/overlay sizes, panel x/y/obscured_by, groups).
# Only width/height are required to be non-negative numbers (see below).


def validate_measurements(value):
    """Validate objective measurement evidence; grades/suggestions are refused."""
    if (not isinstance(value,dict) or type(value.get("version")) is not int or value["version"]!=1
            or not set(value)<={"version","items","sources"}
            or not isinstance(value.get("items"),list)):
        raise ValueError("Invalid evidence or changed environment")
    if "sources" in value:
        if not isinstance(value["sources"],list):
            raise ValueError("Invalid evidence or changed environment")
        for source in value["sources"]:
            if (not isinstance(source,dict)
                    or ("count" in source and (type(source["count"]) is not int or source["count"]<0))
                    or ("report" in source and (type(source["report"]) is not int or source["report"]<0))):
                raise ValueError("Invalid evidence or changed environment")
    required=("id","component","region","code","reason_code","reason",
              "recoverable","size","effective","required")
    allowed={*required,"detail"}
    for item in value["items"]:
        if not isinstance(item,dict) or set(item)-allowed or any(key not in item for key in required):
            raise ValueError("Invalid evidence or changed environment")
        if any(not isinstance(item[key],str) or not item[key] for key in _MEASUREMENT_TEXT_FIELDS):
            raise ValueError("Invalid evidence or changed environment")
        if item["recoverable"] is not None and type(item["recoverable"]) is not bool:
            raise ValueError("Invalid evidence or changed environment")
        size=item["size"]
        if (not isinstance(size,dict) or set(size)!=_MEASUREMENT_SIZE_FIELDS
                or any(not _number(size[key]) for key in _MEASUREMENT_SIZE_FIELDS)):
            raise ValueError("Invalid evidence or changed environment")
        effective=item["effective"]
        if (not isinstance(effective,dict)
                or any(not _number(effective.get(key)) for key in ("width","height"))):
            raise ValueError("Invalid evidence or changed environment")
        required_row=item["required"]
        if (not isinstance(required_row,dict) or set(required_row)-_MEASUREMENT_REQUIRED_FIELDS
                or required_row.get("source") not in ("declared","derived","explicit","unknown","content","default")
                or any(key in required_row and required_row[key] is not None and not _number(required_row[key])
                       for key in ("min_width","min_height","preferred_width","preferred_height"))):
            raise ValueError("Invalid evidence or changed environment")
        if "detail" in item and not isinstance(item["detail"],dict):
            raise ValueError("Invalid evidence or changed environment")


def _validate_row_body(folder,index,row):
    """Validate one saved row structure and retained-file integrity.

    The review-context equality check lives in validate_row; this body is
    shared with historical_evidence, which must prove that intact old rows
    really hold up on their file bytes without treating them as current.
    """
    if not isinstance(row,dict) or row.get("verdict") not in ("passed","failed","partial"):
        raise ValueError("Invalid evidence or changed environment")
    steps_digest=row.get("steps_sha256")
    if steps_digest is not None and (not isinstance(steps_digest,str) or len(steps_digest)!=64
            or any(ch not in "0123456789abcdef" for ch in steps_digest)):
        raise ValueError("Invalid evidence or changed environment")
    if "usability" in row:
        if row["usability"] is not None:validate_usability(row["usability"])
    if "measurements" in row:
        if row["measurements"] is not None:validate_measurements(row["measurements"])
    if "panel_diagnostics" in row and not isinstance(row["panel_diagnostics"],dict):
        raise ValueError("Invalid evidence or changed environment")
    reasons=row.get("unverified_reasons")
    if reasons is not None:
        names=row.get("unverified")
        if not isinstance(reasons,list) or not isinstance(names,list):
            raise ValueError("Invalid evidence or changed environment")
        for item in reasons:
            # B3 adds machine fields to its own new uncovered reasons. Legacy
            # reasons remain valid unchanged; unknown extension keys are refused.
            # Objective measurement reasons may also carry reason_code; the
            # legacy optional fields stay accepted, nothing is relaxed.
            optional={"code","reason_code","component","region","control"}
            if (not isinstance(item,dict) or not {"panel","reason","detail"}<=set(item)
                    or not set(item)<={"panel","reason","detail"}|optional
                    or not isinstance(item["panel"],str) or not item["panel"]
                    or not isinstance(item["reason"],str) or not item["reason"]
                    or not isinstance(item["detail"],str) or item["panel"] not in names
                    or any(key in item and (not isinstance(item[key],str) or not item[key]) for key in optional)):
                raise ValueError("Invalid evidence or changed environment")
    errors=row.get("errors")
    if errors is not None:
        if not isinstance(errors,list) or row.get("errors_count")!=len(errors):
            raise ValueError("Invalid evidence or changed environment")
        if row.get("state_trusted") not in (True,False):
            raise ValueError("Invalid evidence or changed environment")
        for item in errors:
            if (not isinstance(item,dict) or not isinstance(item.get("id"),str) or not item["id"]
                    or item.get("phase") not in ("enter","exit","restore","inspect")
                    or not isinstance(item.get("detail"),str) or not item["detail"]
                    or not isinstance(item.get("untrusted"),bool)
                    or not isinstance(item.get("scope"),dict)
                    or any(key not in item["scope"] for key in ("size","theme","language","page"))):
                raise ValueError("Invalid evidence or changed environment")
    files=checkpoint_files(row)
    pages=row.get("pages",0)
    if pages:
        if type(pages) is not int or pages<0:
            raise ValueError("Invalid evidence or changed environment")
        try:
            digest=evidence_hash(evidence_folder(folder,index),pages)
        except OSError:
            raise ValueError("Evidence files changed") from None
        if row.get("files_sha256")!=digest:
            raise ValueError("Evidence files changed")
        page_names={f"{i:03d}.png" for i in range(pages)}
        if any(name not in page_names for name in files):
            raise ValueError("Evidence files changed")
        validate_checkpoint_binding(folder,index,row)
    elif files:
        try:
            digest=checkpoint_hash(evidence_folder(folder,index),row["checkpoints"])
        except OSError:
            raise ValueError("Evidence files changed") from None
        if row.get("files_sha256")!=digest:
            raise ValueError("Evidence files changed")
    if row.get("replay_input"):
        source=row["replay_input"]
        if hashlib.sha256(Path(source["path"]).read_bytes()).hexdigest()!=source["sha256"]:
            raise ValueError("Replay input changed")
    return row


def validate_row(folder,index,row,context):
    """Reject malformed rows, changed context, replay inputs and altered retained pictures."""
    if not isinstance(row,dict) or row.get("context_sha256")!=context:
        raise ValueError("Invalid evidence or changed environment")
    return _validate_row_body(folder,index,row)


def historical_evidence(folder,context):
    """Prove saved rows are structurally intact without trusting their context.

    Every row must carry a well-formed review-context digest and pass the
    same structural and retained-file checks as validate_row (actual byte
    hashes for report.json/index.html/PNGs, checkpoint bindings and replay
    inputs). The stored context is only compared for reporting; a mismatch
    means the evidence is historical and must never be reused as current.
    Raises ValueError/OSError on malformed or tampered evidence.
    """
    saved=json.loads((folder/"manifest.json").read_text("utf8"))
    if not isinstance(saved,list) or not saved:
        raise ValueError("Invalid evidence or changed environment")
    contexts=[]
    for index,row in enumerate(saved):
        if not isinstance(row,dict):
            raise ValueError("Invalid evidence or changed environment")
        row_context=row.get("context_sha256")
        if (not isinstance(row_context,str) or len(row_context)!=64
                or any(char not in "0123456789abcdef" for char in row_context)):
            raise ValueError("Invalid evidence or changed environment")
        contexts.append(row_context)
        _validate_row_body(folder,index,row)
    return dict(integrity="verified",context_match=all(item==context for item in contexts),
                rows=len(saved),contexts=sorted(set(contexts)))


def load_evidence(folder,digest,context,impact=None):
    """Validate source and every retained picture before reusing a verdict."""
    saved=json.loads((folder/"manifest.json").read_text("utf8"))
    if not isinstance(saved,list) or not saved:
        raise ValueError("Evidence belongs to a different source snapshot")
    for index,row in enumerate(saved):
        validate_row(folder,index,row,context)
        if row.get("source_sha256")!=digest:
            if impact is None:raise ValueError("Evidence belongs to a different source snapshot")
            invalidate(row,impact)
    return saved


def reusable_cases(folder,digest,context,impact=None):
    """Select intact passing reports still supported by current dependencies."""
    saved=json.loads((folder/"manifest.json").read_text("utf8"))
    if not isinstance(saved,list) or not saved:
        raise ValueError("Evidence belongs to a different source snapshot")
    kept={}
    for index,row in enumerate(saved):
        validate_row(folder,index,row,context)
        layers=row.get("layers")
        if row.get("verdict")!="passed" or not isinstance(layers,dict) or not set(LAYERS)<=set(layers):
            continue
        if row.get("source_sha256")!=digest:
            if impact is None:continue
            probe=copy.deepcopy(row)
            try:invalidate(probe,impact)
            except (KeyError,TypeError):continue
            if any(key not in ("static","delivery") and value in ("invalidated","failed")
                   for key,value in probe["layers"].items()):
                continue
        kept[index]=row
    return kept


def invalidate(row,impact):
    """Preserve unrelated successes and never convert an earlier failure into a pass."""
    graph,current=impact
    previous=row.get("dependencies")
    missing_dependencies=not isinstance(previous,dict) or not previous
    if missing_dependencies:previous={}
    changed=sorted(k for k in previous.keys()|graph.keys() if previous.get(k)!=graph.get(k))
    layers=row.get("layers")
    missing_layers=not isinstance(layers,dict) or not layers
    if missing_layers:layers={key:"invalidated" for key in LAYERS}
    row["layers"]=layers
    affected=set(LAYERS) if missing_dependencies or missing_layers else affected_layers(row,changed,current)
    for k in affected:
        if layers.get(k) in ("verified","asserted","inspected","executed","captured"):
            layers[k]="invalidated"
    row.update(changed=changed,rerun=sorted(k for k in affected if layers.get(k) in ("invalidated","failed")),
               verdict="failed" if row.get("verdict")=="failed" else "partial",coverage="partial",ok=False)
