"""Run reviewed offline entries only, on fresh copies of the reviewed Lab projects."""
import hashlib
import json
import os
from pathlib import Path
import shutil
import subprocess

from lab.candidate import fingerprint as toolkit_fingerprint
from evidence import workspace

def fingerprint(folder):
    """Include hidden files. Reject links before copying a project."""
    hashes = {}
    for item in folder.rglob("*"):
        if item.resolve() != item:
            raise ValueError(f"Linked input {item}")
        if item.is_file():
            hashes[str(item.relative_to(folder))] = hashlib.sha256(item.read_bytes()).hexdigest()
    return hashes


def inspect_project(source, key):
    """Preserve project pins and use the explicit offline candidate flag. Never run project test helpers."""
    project = out/key/source.name
    shutil.copytree(source, project)
    original=fingerprint(source)
    if fingerprint(project)!=original:
        raise ValueError("Input copy differs from original")
    cases=[("preview",["--responsive","--registered"])]
    if args.plan:
        cases.extend((f"review-{i}",options) for i,options in enumerate(args.plan[key]["checks"],1))
    if args.exercise or args.scenario:
        selected=[]
        if args.exercise:selected.extend(["--exercise",args.exercise])
        if args.scenario:selected.extend(["--scenario",args.scenario])
        if args.demo:selected.append("--demo")
        cases.append(("requested",selected))
    env = dict(os.environ,CORIG_DATA=str(out/key/"data"),CORIG_SCOPE=key,
               LOCALAPPDATA=str(out/key/"local"),PYTHONDONTWRITEBYTECODE="1")
    results = {}
    for i,(label,options) in enumerate(cases):
        capture = out/key/f"screen-{i}"
        cmd = [kit/"corig.exe","verify",project,"--candidate",*options,"--output",capture]
        proc = subprocess.run(cmd,cwd=project,env=env,capture_output=True,timeout=150)
        if not proc.stdout.strip():
            results[label] = dict(verdict="error",detail=proc.stderr.decode("utf8","replace")[-600:])
            continue
        result = json.loads(proc.stdout)
        reports = result.get("reports",[])
        results[label] = dict(arguments=options,scenarios=[dict(name=r.get("scenario"),verdict=r["verdict"],
                                       steps=len(r.get("steps",[])),pages=r["pages"]) for r in reports],verdict=result.get("verdict","passed" if result.get("ok") else "failed"),pages=sum(r["pages"] for r in reports),
                              registered=reports[0].get("registered") if reports else None,
                              layers=[r.get("layers") for r in reports],sizes=[r.get("sizes") for r in reports],
                              steps=sum(len(r.get("steps",[])) for r in reports),
                              warnings=[w for r in reports for w in r.get("warnings",[])][:5],
                              issues=result.get("issues",[])+[p for r in reports for p in r["examples"]][:3],
                              unverified=sorted({k for r in reports for k in r["unverified"]}))
        if not i and (capture/"0/000.png").exists():
            shutil.copyfile(capture/"0/000.png",out/(key+".png"))
    # The application may write its own data. It may not rewrite its input code or pins.
    after=fingerprint(project)
    if any(after.get(name)!=digest for name,digest in original.items() if name.endswith((".py",".js",".html",".css",".toml",".json"))):
        raise AssertionError("Project modified its code or configuration during review: "+key)
    return results


def sample():
    """Use a reviewed manifest for a dedicated batch. Never discover or execute arbitrary entries."""
    from argparse import ArgumentParser
    parser=ArgumentParser(description=__doc__)
    parser.add_argument("kit",type=Path)
    parser.add_argument("projects",nargs="*",type=Path)
    parser.add_argument("--plan",type=Path,help="Reviewed offline paths and checks for a scoped regression")
    parser.add_argument("--scenario")
    parser.add_argument("--exercise")
    parser.add_argument("--demo",action="store_true")
    options=parser.parse_args()
    if options.plan:
        if options.projects or options.exercise or options.scenario or options.demo:
            parser.error("Use --plan alone")
        options.plan=json.loads(options.plan.read_bytes())
        for key,row in options.plan.items():
            if not key.isidentifier() or not Path(row["source"]).is_absolute():
                parser.error("Expected an identifier and absolute project path")
            for check in row["checks"]:
                if not isinstance(check,list) or not check:parser.error("Expected explicit scenario or exercise")
                tokens=iter(check)
                for flag in tokens:
                    if flag=="--demo":continue
                    if flag not in ("--exercise","--scenario") or not next(tokens,"").isidentifier():
                        parser.error("Only offline scenarios, exercises and --demo are allowed")
    elif not options.projects:parser.error("Specify a project or --plan")
    if len(options.projects)>5 or (len(options.projects)>1 and (options.scenario or options.exercise)):
        parser.error("Choose at most five projects or one for a targeted scenario")
    if options.demo and not (options.scenario or options.exercise):
        parser.error("--demo requires a targeted case")
    return options


if __name__=="__main__":
    args=sample()
    out=workspace()
    kit=args.kit.resolve(strict=True)
    projects={f"sample-{i}":source.absolute() for i,source in enumerate(args.projects,1)}
    if args.plan:
        projects={k:Path(row["source"]) for k,row in args.plan.items()}
    for folder in projects.values():
        if folder.resolve()!=folder or not (folder/"main.py").is_file() or out.is_relative_to(folder):
            raise ValueError("Choose a trusted, unlinked project folder containing main.py")
    before={key:fingerprint(folder) for key,folder in projects.items()}
    candidate=toolkit_fingerprint(kit)
    reports={}
    try:
        for key,source in projects.items():
            reports[key]=inspect_project(source,key)
            print(key,{k:r["verdict"] for k,r in reports[key].items()},flush=True)
    finally:
        intact=before=={key:fingerprint(folder) for key,folder in projects.items()}
        same_kit=candidate==toolkit_fingerprint(kit)
        (out/"sample.json").write_text(json.dumps(dict(candidate=candidate,same_kit=same_kit,intact=intact,
                                       projects=reports),ensure_ascii=False,indent=2),"utf8")
        if not intact or not same_kit:raise RuntimeError("Candidate or original changed")
    if any(r["verdict"]!="passed" for group in reports.values() for r in group.values()):
        raise SystemExit("Incomplete sample. Inspect sample.json")
