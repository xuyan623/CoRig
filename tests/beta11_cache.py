"""Beta 11 B11-11: explicit cleanup of managed verification cache.

Run from the repository root: python -B tests/beta11_cache.py
Uses only an isolated CORIG_DATA tree under build/tmp; no device, no network.
"""
import json
import os
import shutil
import stat
import subprocess
import sys
import tempfile
import threading
import time
import types
from pathlib import Path

ROOT=Path(__file__).resolve().parents[1]
sys.path.insert(0,str(ROOT/"sdk"))
WORK=Path(tempfile.mkdtemp(prefix="b11-cache-",dir=str(ROOT/"build"/"tmp")))
os.environ["CORIG_DATA"]=str(WORK/"data")
os.environ["LOCALAPPDATA"]=str(WORK/"profile")

import storage
from verification import store
from verification.evidence import evidence_hash


def published(root,key=None):
    folder=store.reserve(root,key)
    (folder/"manifest.json").write_text(json.dumps([dict(verdict="passed")]),"utf8")
    return folder


def storage_clean():
    return storage.execute(types.SimpleNamespace(operation="clean"))


try:
    # --- Single retained pool per project, across request keys -----------------
    entry=WORK/"proj"/"main.py"
    entry.parent.mkdir(parents=True)
    entry.write_text("x=1\n","utf8")
    root=store.location(entry)
    for _ in range(5):
        store.publish(root,store.reserve(root,"key-a"),[dict(verdict="passed")])
    for _ in range(5):
        store.publish(root,store.reserve(root,"key-b"),[dict(verdict="passed")])
    assert len(store.snapshots(root))==8, "retention is one pool of 8, not 8 per key"
    assert store.latest(root,"key-a") is not None
    assert store.latest(root,"key-b") is not None

    # --- Explicit storage clean reaps beyond-retention leftovers only ----------
    for _ in range(2):
        published(root)
    assert len(store.snapshots(root))==10
    browser=storage.cache("browser")
    (browser/"junk.tmp").write_text("junk","utf8")
    result=storage_clean()
    assert result["verification"]==2,result
    assert result["removed"]==1,result
    assert len(store.snapshots(root))==8
    assert not (browser/"junk.tmp").exists() and (browser/".corig-cache").is_file()
    assert store.clean(root)==0, "clean at the retained bound removes nothing"

    # --- An unmarked verification cache is never adopted ------------------------
    marker=root.parent/".corig-cache"
    marker.unlink()
    for _ in range(2):
        published(root)
    assert len(store.snapshots(root))==10
    assert storage_clean()["verification"]==0
    assert len(store.snapshots(root))==10, "unmarked cache must be left alone"
    marker.write_text("CoRig")
    assert storage_clean()["verification"]==2
    assert len(store.snapshots(root))==8

    # --- Newest valid snapshot stays reusable; running/fake/user data survives --
    pool=WORK/"pool-b"
    pool.mkdir()
    for _ in range(9):
        store.publish(pool,store.reserve(pool,None),[dict(verdict="passed")])
    source=store.reserve(pool,"scope")
    (source/"0").mkdir()
    for name,data in (("report.json",b"[]"),("index.html",b"<html>"),("000.png",b"png")):
        (source/"0"/name).write_bytes(data)
    valid=dict(ok=True,stage="render",steps=[],verdict="passed",coverage="declared",pages=1,failed=0,
               examples=[],unverified=[],context_sha256="ctx",source_sha256="digest",
               files_sha256=evidence_hash(source/"0",1))
    store.publish(pool,source,[valid])
    assert store.reusable(pool,"scope","digest","ctx")[0]==source
    user_out=WORK/"user-output"
    store.export(source,user_out,[dict(valid)])
    assert (user_out/"0"/"000.png").read_bytes()==b"png"
    running=store.reserve(pool,"scope")  # unfinished: no manifest, may still be running
    fake=pool/"v-00000000000000000000000000000000"  # manifest but no .managed marker
    fake.mkdir()
    (fake/"manifest.json").write_text("[]","utf8")
    keep=pool/"keepme"
    keep.mkdir()
    (keep/"data.txt").write_text("user","utf8")
    for _ in range(3):
        published(pool)
    assert len(store.snapshots(pool))==11
    assert store.clean(pool)==3
    assert len(store.snapshots(pool))==8
    assert store.reusable(pool,"scope","digest","ctx")[0]==source, "newest valid snapshot must survive clean"
    assert store.latest(pool,"scope")==source
    assert running.is_dir(), "unfinished reservation must not be cleaned"
    assert (fake/"manifest.json").is_file(), "non-managed folder must not be cleaned"
    assert (keep/"data.txt").is_file()
    assert (user_out/"0"/"000.png").read_bytes()==b"png", "user --output export must not be cleaned"

    # --- A linked snapshot is never followed or removed -------------------------
    outside=WORK/"outside"
    outside.mkdir()
    (outside/".managed").touch()
    (outside/"manifest.json").write_text("[]","utf8")
    link=pool/("v-"+"f"*32)
    linked=False
    try:
        os.symlink(outside,link,target_is_directory=True)
        linked=True
    except OSError:
        linked=subprocess.run(["cmd","/c","mklink","/J",str(link),str(outside)],capture_output=True).returncode==0
    if linked:
        published(pool)
        assert store.clean(pool)==1
        assert (outside/"manifest.json").is_file() and link.exists(), "linked target must stay intact"

    # --- Cleanup waits for the per-project lock (in-use snapshots protected) ----
    for _ in range(3):
        published(pool)
    assert len(store.snapshots(pool))==11
    outcome={}
    def cleaner():
        try:outcome["removed"]=store.clean(pool)
        except Exception as error:outcome["error"]=error
    with store.locked(pool):
        worker=threading.Thread(target=cleaner,daemon=True)
        worker.start()
        worker.join(.5)
        assert worker.is_alive(), "clean must wait behind the snapshot lock"
        assert len(store.snapshots(pool))==11
    worker.join(5)
    assert not worker.is_alive() and outcome=={"removed":3},outcome
    assert len(store.snapshots(pool))==8 and running.is_dir()

    # --- A damaged lock fails cleanup instead of bypassing it -------------------
    broken=WORK/"pool-c"
    broken.mkdir()
    (broken/".lock").mkdir()
    try:
        store.clean(broken)
        raise AssertionError("damaged lock must fail cleanup")
    except OSError:
        pass
    # --- publish and clean share the same safe eviction helper ----------------
    poolS=WORK/"pool-spy"
    poolS.mkdir()
    calls=[]
    original_evict=store._evict_managed
    def spy_evict(root,keep=8,protect=None,strict=False):
        calls.append((protect is not None,strict))
        return original_evict(root,keep=keep,protect=protect,strict=strict)
    store._evict_managed=spy_evict
    try:
        store.publish(poolS,store.reserve(poolS,None),[dict(verdict="passed")])
        store.clean(poolS)
    finally:
        store._evict_managed=original_evict
    assert calls==[(True,False),(False,True)],calls

    # --- Normal retention boundary: 8 kept, 9th publish evicts the oldest -----
    poolA=WORK/"pool-a"
    poolA.mkdir()
    for _ in range(8):
        store.publish(poolA,store.reserve(poolA,None),[dict(verdict="passed")])
    assert len(store.snapshots(poolA))==8
    ninth=store.reserve(poolA,None)
    store.publish(poolA,ninth,[dict(verdict="passed")])
    assert len(store.snapshots(poolA))==8 and ninth in store.snapshots(poolA)
    assert store.clean(poolA)==0, "clean is idempotent at the retained bound"

    # --- Eviction failure: publish completes, strict clean reports it ---------
    poolF=WORK/"pool-fail"
    poolF.mkdir()
    for _ in range(8):
        store.publish(poolF,store.reserve(poolF,None),[dict(verdict="passed")])
    real_rmtree=shutil.rmtree
    def broken_rmtree(*args,**kwargs):
        raise OSError("injected removal failure")
    shutil.rmtree=broken_rmtree
    try:
        fresh=store.reserve(poolF,None)
        store.publish(poolF,fresh,[dict(verdict="passed")])
        assert (fresh/"manifest.json").is_file(), "publish must complete despite eviction failure"
        assert len(store.snapshots(poolF))==9, "failed eviction leaves the excess in place"
        try:
            store.clean(poolF)
            raise AssertionError("clean must report removal failure")
        except OSError:
            pass
        assert len(store.snapshots(poolF))==9, "failed clean must not delete then claim success"
    finally:
        shutil.rmtree=real_rmtree
    assert store.clean(poolF)==1 and len(store.snapshots(poolF))==8

    # --- Read-only residue shell: publish completes, shell leaves the pool ----
    # A read-only manifest makes the best-effort eviction partially delete the
    # snapshot (.managed goes, manifest stays) and then fail; the shell on disk
    # is no longer enumerated, so neither publish nor clean accounts for it.
    poolR=WORK/"pool-residue"
    poolR.mkdir()
    for _ in range(8):
        store.publish(poolR,store.reserve(poolR,None),[dict(verdict="passed")])
    shell=published(poolR)
    os.chmod(shell/"manifest.json",stat.S_IREAD)
    os.utime(shell,ns=(1000000000,1000000000))
    fresh=store.reserve(poolR,None)
    store.publish(poolR,fresh,[dict(verdict="passed")])
    assert (fresh/"manifest.json").is_file(), "publish must complete despite partial eviction"
    assert shell.is_dir() and (shell/"manifest.json").is_file(), "partial rmtree leaves a residue shell"
    assert not (shell/".managed").exists(), "partial rmtree deleted the managed marker first"
    assert shell not in store.snapshots(poolR) and len(store.snapshots(poolR))==8
    assert store.clean(poolR)==0 and shell.is_dir(), "clean does not enumerate or recursively clean shells"
    os.chmod(shell/"manifest.json",stat.S_IWRITE|stat.S_IREAD)
    shutil.rmtree(shell)
    # --- Nested junction inside an evicted snapshot is not followed -----------
    def make_link(target,path):
        try:
            os.symlink(target,path,target_is_directory=True)
            return True
        except OSError:
            return subprocess.run(["cmd","/c","mklink","/J",str(path),str(target)],capture_output=True).returncode==0
    def nested_victim(pool,outside):
        victim=published(pool)
        outside.mkdir(parents=True,exist_ok=True)
        (outside/"keep.txt").write_text("keep","utf8")
        if not make_link(outside,victim/"nest"):return None
        os.utime(victim,ns=(1000000000,1000000000))
        return victim
    poolN=WORK/"pool-nest-publish"
    poolN.mkdir()
    outsideN=WORK/"outside-nest-publish"
    victim=nested_victim(poolN,outsideN)
    if victim is not None:
        for _ in range(8):
            store.publish(poolN,store.reserve(poolN,None),[dict(verdict="passed")])
        assert not victim.exists(), "publish-path eviction must remove the oldest excess"
        assert (outsideN/"keep.txt").read_text("utf8")=="keep", "nested junction target must stay intact"
    poolN2=WORK/"pool-nest-clean"
    poolN2.mkdir()
    for _ in range(8):
        store.publish(poolN2,store.reserve(poolN2,None),[dict(verdict="passed")])
    outsideN2=WORK/"outside-nest-clean"
    victim2=nested_victim(poolN2,outsideN2)
    if victim2 is not None:
        assert len(store.snapshots(poolN2))==9
        assert store.clean(poolN2)==1 and not victim2.exists()
        assert (outsideN2/"keep.txt").read_text("utf8")=="keep", "clean must not follow nested junctions"

    # --- Cleanup waits for the per-project lock held by another process -------
    leftovers=[published(pool) for _ in range(3)]
    assert len(store.snapshots(pool))==11
    signal=WORK/"lock-held"
    child_code=("import sys,time;from pathlib import Path;"
                f"sys.path.insert(0,{str(ROOT/'sdk')!r});"
                "from verification import store;"
                f"ctx=store.locked(Path({str(pool)!r}));ctx.__enter__();"
                f"Path({str(signal)!r}).touch();time.sleep(60)")
    child=subprocess.Popen([sys.executable,"-c",child_code],env=dict(os.environ),
                           stdout=subprocess.DEVNULL,stderr=subprocess.DEVNULL)
    worker2=None
    outcome2={}
    def cleaner2():
        try:outcome2["removed"]=store.clean(pool)
        except Exception as error:outcome2["error"]=error
    try:
        for _ in range(100):
            if signal.exists():break
            time.sleep(.1)
        assert signal.exists(), "child process did not take the lock"
        worker2=threading.Thread(target=cleaner2,daemon=True)
        worker2.start()
        worker2.join(2)
        assert worker2.is_alive(), "clean must wait behind a cross-process lock"
        assert all(folder.is_dir() for folder in leftovers), "locked snapshots must not be deleted"
    finally:
        child.terminate()
        child.wait(timeout=10)
    assert worker2 is not None
    worker2.join(10)
    assert not worker2.is_alive() and outcome2=={"removed":3},outcome2
    assert len(store.snapshots(pool))==8
    print("Beta11 cache checks passed")
finally:
    shutil.rmtree(WORK,ignore_errors=True)
