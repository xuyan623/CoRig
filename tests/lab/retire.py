"""Reclaim disposable Lab caches or explicitly compact a reviewed archive."""
import argparse
import hashlib
import json
from pathlib import Path
import re
import shutil
from zipfile import ZipFile, ZIP_DEFLATED

import tempctl


def runtime_cache(batch, *, apply=False):
    """With the batch lock held, reclaim only generated files from registered runtimes."""
    if not re.fullmatch(r"lab-[0-9]{8}-[0-9]{6}(?:-[0-9]+)?",batch.name) or batch.resolve()!=batch:
        raise ValueError("Expected a physical Lab batch")
    if (batch/".keep").exists() or tempctl._link(batch/".keep"):
        raise ValueError("Protected batch")
    snapshot=tempctl._member(batch,"tasks.json")
    state=json.loads(snapshot.read_bytes())
    tasks=state["tasks"]
    if state.get("started") or not tasks or any(t["status"] not in ("exited","error","timeout","interrupted") for t in tasks):
        raise ValueError("Unfinished batch")
    names={t["id"] for t in tasks}
    if len(names)!=len(tasks) or not all(re.fullmatch(r"[0-9]{3,}-[a-z0-9_-]+",n) for n in names):
        raise ValueError("Unknown task identity")
    files=[]
    for name in sorted(names):
        root=tempctl._member(batch,".runtime/"+name)
        if not root.is_dir():continue
        entries,_=tempctl._walk(root)
        marker=root/"data/cache/browser/.corig-cache"
        marked=marker.is_file() and marker.read_bytes()==b"CoRig"
        for path in entries:
            rel=path.relative_to(root).as_posix()
            if ((marked and rel.startswith("data/cache/browser/") and path!=marker)
                    or re.fullmatch(r"tmp/[.]bun-[0-9]+-[0-9a-f]+[.](?:dll|node)",rel)
                    or re.fullmatch(r"cache/opencode/bin/(?:opencode-pty/[^/]+/opencode-pty|ripgrep/[^/]+/rg)[.]exe",rel)):
                files.append(path)
    size=sum(p.stat().st_size for p in files)
    if apply:
        for path in files:
            tempctl._member(batch,path.relative_to(batch).as_posix()).unlink()
    return dict(batch=batch.name,files=len(files),bytes=size,applied=apply)


def clean_cache(batch,apply=False):
    """Standalone maintenance uses the same exclusive lock as execution and retirement."""
    from run import acquire
    batch=tempctl._canonical(batch)
    with tempctl._member(batch,".lock").open("r+b") as lock:
        if not acquire(lock):raise ValueError("Batch locked")
        return runtime_cache(batch,apply=apply)


def checked_tasks(batch):
    """Only completed tasks owned by the exact snapshot may be compacted."""
    if (batch.resolve()!=batch or batch.parent.name!="archive" or
            not re.fullmatch(r"lab-\d{8}-\d{6}(?:-\d+)?",batch.name)):
        raise ValueError("Choose a physical archived batch")
    if (batch/"sources.zip").exists() or (batch/".keep").exists():
        raise ValueError("Already retired or protected")
    newer=[p for p in batch.parent.glob("lab-*") if p.name>batch.name and (p/"tasks.json").is_file()]
    if not newer:
        raise ValueError("Keep the latest batch")
    snapshot=batch/"tasks.json"
    data=json.loads(snapshot.read_bytes())
    tasks=data["tasks"]
    if data.get("started") or not tasks or any(
            t["status"] not in ("exited","error","interrupted","timeout") for t in tasks):
        raise ValueError("Unfinished batch")
    names={t["id"] for t in tasks}
    if len(names)!=len(tasks) or not all(re.fullmatch(r"\d{3}-[\w-]+",n) for n in names):
        raise ValueError("Unknown task identity")
    folders=[batch/name for name in sorted(names) if (batch/name).is_dir()]
    if not folders or any(p.resolve()!=p for p in (snapshot,batch/".lock",*folders)):
        raise ValueError("Missing or linked input")
    return folders


def inventory(folders):
    """Keep project files, verification receipts and unknown artefacts; skip only runtime caches and .lab/tmp scratch."""
    kept={}
    for task in folders:
        for path in task.rglob("*"):
            if path.is_symlink() or path.is_junction() or path.resolve()!=path:
                raise ValueError(f"Linked input {path}")
            if not path.is_file():continue
            parts=path.relative_to(task).parts
            if (parts[:4]==(".opencode","data","cache","browser")
                    or parts[:3]==(".opencode","home",".cache")
                    or parts[:4]==(".opencode","home",".local","state")
                    or parts[:2]==(".lab","tmp")
                    or ("__pycache__" in parts and path.suffix==".pyc")):
                continue
            name=path.relative_to(task.parent).as_posix()
            kept[name]=hashlib.sha256(path.read_bytes()).digest()
    return kept


def retire(batch,apply=False):
    """Verify a lossless source snapshot before removing the expanded task trees."""
    from run import acquire
    folders=checked_tasks(batch)
    with (batch/".lock").open("r+b") as lock:
        if not acquire(lock):raise ValueError("Batch locked")
        kept=inventory(folders)
        if apply:
            tmp=batch/"sources.partial"
            with ZipFile(tmp,"x",compression=ZIP_DEFLATED) as archive:
                for name in kept:archive.write(batch/name,name)
            with ZipFile(tmp) as archive:
                if any(hashlib.sha256(archive.read(k)).digest()!=v for k,v in kept.items()):
                    raise ValueError("Archive verification failed")
            if folders!=checked_tasks(batch) or inventory(folders)!=kept:
                raise ValueError("Archive inputs changed")
            tmp.rename(batch/"sources.zip")
            for folder in folders:
                if folder.resolve()!=folder or folder.parent!=batch:
                    raise ValueError("Unexpected task path")
                shutil.rmtree(folder)
    return dict(batch=batch.name,folders=len(folders),files=len(kept),retired=apply)


if __name__=="__main__":
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument("batch",type=Path)
    parser.add_argument("--cache-only",action="store_true",help="只回收已结束批次的可再生运行缓存")
    parser.add_argument("--apply",action="store_true")
    args=parser.parse_args()
    action=clean_cache if args.cache_only else retire
    print(action(args.batch.absolute(),args.apply))
