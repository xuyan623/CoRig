"""CLI projections of the public SDK and resource catalog."""
from pathlib import Path
from types import SimpleNamespace
import catalog
from contracts.discovery import describe_names, lookup, ui_api, runtime_api, ui_row
from contracts.examples import ALIASES, EXAMPLES, RECIPES


def _matches(query, name, fn, example):
    """Every whitespace-separated term must occur in aliases, name, docs or example."""
    terms=query.split()
    if not terms:return True
    from inspect import getdoc
    parts=(ALIASES.get(name,""),ALIASES.get(name.partition(".")[0],""),name,
           getdoc(fn) or "",example)
    haystack=" ".join(parts).casefold()
    return all(term in haystack for term in terms)


def _limited(rows,limit):
    """Only an explicit positive limit truncates a result category."""
    if limit is None:return rows
    if limit<1:raise ValueError("Expected a positive --limit")
    return rows[:limit]


def describe_api(o):
    """Collect live project resources only on requests where a project is in scope."""
    if o.op=="describe":
        return describe_names(o)
    if o.op in ("capabilities","find") or (o.op=="ui" and o.action in ("catalog","describe")):
        catalog_ui=ui_api()
        if o.op in ("capabilities","find"):
            limit=getattr(o,"limit",None) if o.op=="find" else None
            if limit is not None and limit<1:raise ValueError("Expected a positive --limit")
            if query:=getattr(o,"find",None):
                if isinstance(query,(list,tuple)):query=" ".join(map(str,query))
                query=str(query).casefold()
                resources=[row["id"] for row in catalog.search(query,project=getattr(o,"project",None))]
                ui=sorted(k for k,v in catalog_ui.items() if _matches(query,k,v,EXAMPLES.get(k,'')))
                runtime=sorted(k for k,(v,e,_) in runtime_api().items() if _matches(query,k,v,e))
                return dict(resources=_limited(resources,limit),ui=_limited(ui,limit),
                            runtime=_limited(runtime,limit))
            project=getattr(o,"project",None)
            extra={"resources":[r["id"] for r in catalog.search("",project=project)]} if project else {}
            result=dict(**extra,version=(Path(__file__).resolve().parents[2]/"VERSION").read_text().strip(),ui=sorted(catalog_ui),runtime=sorted(runtime_api()),
                        modes={"preview":"read-only device actions","demo":"explicit advance(ms)",
                               "replay":"declared replay source","live":"real services"},
                        review=["quick","changed","full","responsive","scenario","replay","exercise"])
            if limit is not None:
                for key in ("resources","ui","runtime"):
                    if key in result:result[key]=_limited(result[key],limit)
            return result
        if o.action=="catalog":
            return sorted(catalog_ui)
        if o.target not in catalog_ui:
            raise ValueError("Unknown component. See ui catalog")
        return ui_row(o.target,catalog_ui[o.target])


def _resource_examples(name,project):
    """Keep installed example files; read explicit declarations for project overrides."""
    if project is None:return catalog.examples(name)
    folder,info=catalog.find(name,project=project)
    if folder.parent in (catalog.BUILTIN,catalog.INSTALLED):return catalog.examples(name)
    paths=[catalog.local_file(folder,item) for item in info["examples"]]
    return [dict(entry=str(path),code=path.read_text("utf8")) for path in paths]


def examples(o):
    """Resolve SDK guides and resource examples through one precedence order."""
    resource=o.resource
    if not resource:
        return dict(components=sorted(EXAMPLES),combinations=sorted(RECIPES))
    if resource in RECIPES:
        return [dict(name=resource,guide=RECIPES[resource],guide_kind="recipe")]
    project=getattr(o,"project",None)
    installed={item["id"] for item in catalog.search("",project=project)}
    if resource.startswith("resource."):
        key=resource.partition(".")[2]
        if key in installed:return _resource_examples(key,project)
    elif resource in installed:
        return _resource_examples(resource,project)
    resources={}
    for key in installed:
        resources[key.casefold()]=key
        resources.setdefault(key.replace("_","").casefold(),key)
    kind,row=lookup(resource,ui_api(),runtime_api(),resources,project)
    if kind=="resource":
        return _resource_examples(row["name"],project)
    if kind:
        guide=describe_names(SimpleNamespace(names=[resource],guide=True,project=project))[0]
        return [{key:guide[key] for key in ("name","signature","guide","guide_kind","imports","requires")
                 if key in guide}]
    return [row]
