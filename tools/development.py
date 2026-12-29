"""Compile public development contracts without calling resource code, user entry points or CLI handlers."""
import argparse
import ast
import os
import re
import json
import inspect
from pathlib import Path
import shlex

import catalog
import cli
import wire
from contracts.discovery import property_of, resource_row
from contracts.examples import guide
from contracts.schema import source_import


def command_options(parser):
    """Preserve parser destinations, spelling, choices, defaults and exclusion groups."""
    params = {}
    for action in parser._actions:
        if isinstance(action, argparse._HelpAction):
            continue
        spec = dict(flags=action.option_strings, required=action.required, count=action.nargs,
                    type=getattr(action.type, "__name__", "str"), default=action.default)
        if isinstance(action.default, Path):
            spec["default"] = "%LOCALAPPDATA%/" + action.default.relative_to(os.environ["LOCALAPPDATA"]).as_posix()
        if action.choices is not None:
            spec["choices"] = list(action.choices)
        if action.nargs == 0:
            spec.update(type="flag", value=action.const)
        if action.help and action.help != argparse.SUPPRESS:
            spec["help"] = action.help
        params.setdefault(action.dest, []).append(spec)
    mutex = [[a.dest for a in group._group_actions] for group in parser._mutually_exclusive_groups]
    return dict(options=params, exclusive=mutex)


def commands(packaged):
    """Do not pass examples to command_parser: it can delegate directly to Python."""
    parser = cli.command_parser(Path("corig.exe"), packaged, [])
    roots = parser._subparsers._group_actions[0].choices.copy()
    roots.update({name: wire.session_parser(name) for name in ("exec", "session")})
    return roots


def cli_contracts(declared):
    """Record real tool/product differences; validate fragments by parsing only."""
    product = commands(True)
    protocol = wire.parser()._subparsers._group_actions[0].choices
    for name, parser in commands(False).items():
        key = "cli." + name
        item = declared[key]
        args = shlex.split(item["example"], posix=False)
        if args[:2] != ["corig", name] or "--help" in args:
            raise ValueError(f"{key}: wrong example target")
        if name != "python":
            try:
                parser.parse_args(args[2:])
            except (SystemExit, ValueError) as exc:
                raise ValueError(f"{key}: invalid command example") from exc
        row = command_options(parser)
        # Reuse documented parser options. An undocumented option requires explicit CUE semantics.
        params = dict(item["params"])
        for dest, options in row["options"].items():
            if help_text := " / ".join(dict.fromkeys(a["help"] for a in options if a.get("help"))):
                params.setdefault(dest, help_text)
        item = dict(item, params=params)
        check_params(key, item, row["options"].keys())
        row["packaged"] = name in product
        if name in product:
            subset = command_options(product[name])
            if subset["options"] != row["options"] or subset["exclusive"] != row["exclusive"]:
                row["product_grammar"] = subset
        if name in ("exec", "session"):
            row["protocol"] = {k:command_options(p) for k,p in protocol.items()}
        usage = argparse.HelpFormatter(prog=parser.prog, width=100)
        usage.add_usage(parser.usage, parser._actions, parser._mutually_exclusive_groups, prefix="")
        yield key, dict(item, signature=" ".join(usage.format_help().split()), **row)


def check_params(key, item, expected):
    """Report omissions and obsolete names together, including variadic arguments."""
    actual = item["params"].keys()
    if expected != actual:
        raise ValueError(f"{key}: missing parameters {sorted(expected-actual)}, unknown {sorted(actual-expected)}")


def resources(declared):
    """Only built-ins belong to the kit. Native fields come from the shipped schema, not guessed kwargs."""
    for manifest in sorted(catalog.BUILTIN.glob("*/resource.toml")):
        name = manifest.parent.name
        key = "resource." + name
        row = resource_row(name, None)
        meta = catalog.describe(name)
        item = declared[key]
        sig = row["signature"]
        params = ast.parse("def f"+sig+": pass").body[0].args
        required = {a.arg for a in [*params.args,*params.kwonlyargs,params.vararg,params.kwarg] if a}
        facts = dict(imports=source_import("resource", name, row, None), signature=sig, classes=meta["classes"])
        if native := meta.get("instruments"):
            facts["instruments"] = native
            # Native config keys and their metadata replace the opaque config catch-all.
            properties = {k:v for node in native for k,v in node["properties"].items()}
            if "config" in required:
                required.remove("config")
                required.update(properties)
            item = dict(item,params=dict(item["params"]))
            for prop, spec in properties.items():
                # Expose value constraints even for fields with a hand-written explanation.
                label = item["params"].get(prop) or spec.get("description") or spec.get("label") or prop
                shape = {k:v for k,v in spec.items() if k not in ("label", "description", "choice_labels")}
                item["params"][prop] = label + " · " + json.dumps(shape, ensure_ascii=False, sort_keys=True)
        actions = {a for c in meta["classes"].values() for a in c["methods"]
                   if a not in ("__init__", "__new__", "view", "state")}
        actions.update(a for node in meta.get("instruments", []) for a in node["actions"])
        if missing := sorted(a for a in actions if not re.search(rf"(?<![A-Za-z0-9_]){re.escape(a)}(?![A-Za-z0-9_])", item.get("events", ""))):
            raise ValueError(f"{key}: undocumented actions: {missing}")
        check_params(key, item, required)
        yield key, dict(item, **facts)


def check_call(key, example, fn, sig, bound):
    """Bind statically identifiable calls only. Dynamic arguments require an execution test."""
    leaf = key.rsplit(".",1)[-1]
    if bound:
        sig = sig.replace(parameters=list(sig.parameters.values())[1:])
    for node in ast.walk(ast.parse(example, filename=key)):
        if not isinstance(node,ast.Call) or ast.unparse(node.func).split(".")[-1] not in (leaf,fn.__name__):
            continue
        if property_of(fn):
            raise ValueError(f"{key}: property is not callable")
        if any(isinstance(a,ast.Starred) for a in node.args) or any(a.arg is None for a in node.keywords):
            continue
        try:
            sig.bind(*node.args, **{a.arg:a.value for a in node.keywords})
        except TypeError as exc:
            raise ValueError(f"{key}: {exc}") from exc


def verify_symbol(key, node, fn):
    """Check the static inventory against the live SDK, including requiredness and descriptors."""
    prop = property_of(fn)
    if prop or "property" in node.labels:
        if not prop or "property" not in node.labels or bool(node.setter) != bool(prop.fset):
            raise ValueError(f"{key}: property access changed")
        return
    static = [(x.name, x.kind.value, x.required) for x in node.parameters if x.name not in ("self", "cls")]
    actual = [(x.name, x.kind.description, x.default is x.empty and x.kind not in (x.VAR_POSITIONAL, x.VAR_KEYWORD))
              for x in inspect.signature(fn).parameters.values() if x.name not in ("self", "cls")]
    if actual != static:
        raise ValueError(f"{key}: Griffe and runtime disagree: {static} vs {actual}")


def compile_contracts(model, ui, runtime, routes):
    """Join typed authoring facts with signatures and reject extra/missing capabilities."""
    declared = model["contracts"]
    result = {}
    for prefix, group in (("ui",ui),("runtime",runtime)):
        for name, entry in group.items():
            fn = entry if prefix=="ui" else entry[0]
            key = prefix + "." + name
            symbol, node = routes[key]
            verify_symbol(key, node, fn)
            item = declared[key]
            sig = inspect.signature(fn)
            fields = list(sig.parameters)
            bound = fields[:1] in (["self"],["cls"]) and not inspect.isclass(fn)
            if bound:
                fields.pop(0)
            check_params(key,item,set(fields))
            check_call(key,item["example"],fn,sig,bound)
            if prefix=="ui":
                # Keep the domain use case distinct from the standalone SDK construction.
                item=dict(item,usage=item["example"],example=guide(name))
                check_call(key,item["example"],fn,sig,bound)
            prop = property_of(fn)
            access = ("read-write" if prop.fset else "read-only") if prop else "call"
            imports = source_import(prefix,name,{},fn)
            result[key] = dict(item,imports=imports,signature="" if prop else str(sig),access=access,symbol=symbol)
    result.update(resources(declared))
    result.update(cli_contracts(declared))
    if extra := declared.keys()-result.keys():
        raise ValueError(f"Unknown contracts: {sorted(extra)}")
    for key, item in result.items():
        if not key.startswith("cli."):
            tree = ast.parse(item["example"],filename=key)
            if not tree.body or any(isinstance(n, ast.Constant) and n.value is Ellipsis for n in ast.walk(tree)):
                raise ValueError(f"{key}: incomplete fragment")
    return dict(sorted(result.items()))
