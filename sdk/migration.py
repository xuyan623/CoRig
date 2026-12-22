"""Explicit source migration, loaded only by the migrate command."""
import ast
import difflib
from hashlib import sha256
import json
from pathlib import Path
import tempfile

import catalog
from versions import CURRENT, declared


def diagnose(tree):
    """Surface possible hot-path mistakes as advice. Do not execute or rewrite projects."""
    for node in ast.walk(tree):
        if isinstance(node,ast.Call) and ast.unparse(node.func)=="ui.canvas":
            yield dict(line=node.lineno,code="fixed_canvas",hint="Check text scale and narrow layouts")
        if not isinstance(node,ast.FunctionDef) or node.name not in ("state","snapshot","value"):continue
        for item in ast.walk(node):
            if isinstance(item,ast.AugAssign):
                yield dict(line=item.lineno,code="state_mutation",hint="Avoid changing counters on inspection")
            if isinstance(item,ast.Call) and ast.unparse(item.func).split(".")[-1] in (
                    "sleep","send","write","recv","readline","wait","join","result","open","connect","poll"):
                yield dict(line=item.lineno,code="state_io",hint="Read a snapshot. Move I/O to a worker")


def migrate(o):
    """Copy source materials only. Never import a project or infer business behavior."""
    from commands.project import check
    import re
    entry=catalog.project_entry(o.entry).resolve()
    source=entry.read_text("utf-8-sig")
    tree=ast.parse(source)
    changes=["Set project runtime to "+CURRENT] if declared(entry)!=CURRENT else []
    revised=source
    for line in source.splitlines()[:5]:
        if line.startswith("# corig-runtime:"):
            revised=source.replace(line,"# corig-runtime: "+CURRENT,1)
            break
    ast.parse(revised)
    report=dict(entry=str(entry),declared=declared(entry),target=CURRENT,changes=changes,
                advice=list(diagnose(tree)),review=[f"line {n.lineno}: check adaptive layout" for n in ast.walk(tree)
                        if isinstance(n,ast.Call) and ast.unparse(n.func)=="ui.canvas"])
    if o.operation=="inspect":
        return report
    config=entry.with_name("corig.toml")
    old=config.read_text("utf-8-sig") if config.is_file() else ""
    new=old
    if re.search(r"(?m)^\s*\[corig\]\s*(?:#.*)?$",old):
        block=re.search(r"(?ms)^\[corig\].*?(?=^\[|\Z)",old)
        if not block:
            raise ValueError("Review nonstandard corig table syntax")
        body=block.group()
        body=re.sub(r"(?m)^runtime\s*=.*$","",body)
        new=old[:block.start()]+body.rstrip()+"\nruntime = "+json.dumps(CURRENT)+"\n"+old[block.end():]
    else:
        new=old+'\n[corig]\nruntime = '+json.dumps(CURRENT)+'\n'
    import tomllib
    if tomllib.loads(new)["corig"]["runtime"]!=CURRENT:
        raise ValueError("Review project runtime declaration")
    report["diff"]="".join("".join(difflib.unified_diff(a.splitlines(True),b.splitlines(True),name,name))
                            for a,b,name in [(source,revised,entry.name),(old,new,"corig.toml")])
    if o.operation=="preview":
        return report
    if not o.output or o.output.resolve().is_relative_to(entry.parent) or o.output.exists():
        raise ValueError("Choose a new --output directory outside the source")
    output=o.output.resolve()
    output.parent.mkdir(parents=True,exist_ok=True)
    with tempfile.TemporaryDirectory(dir=output.parent) as work:
        dest=Path(work)/"copy"
        catalog.bundle(entry,dest,editable=True)
        (dest/entry.name).write_text(revised,"utf8")
        (dest/"corig.toml").write_text(new,"utf8")
        # Keep the bundled module search path and refresh the snapshot after rewriting.
        lock=dest/"corig.source.lock"
        raw=lock.read_text("utf8")
        lock.unlink()
        digest=sha256((dest/entry.name).read_bytes()).hexdigest()
        raw=re.sub('(?m)^entry_sha256 = .*$',f'entry_sha256 = "{digest}"',raw)
        lock.write_text(re.sub('(?m)^project_sha256 = .*$',f'project_sha256 = "{catalog.project_hash(dest)}"',raw),"utf8")
        result=check(dest/entry.name,False)
        if not result["ok"]:
            raise ValueError(str(result["issues"]))
        dest.rename(output)
    return dict(report,output=str(output),checked="static")
