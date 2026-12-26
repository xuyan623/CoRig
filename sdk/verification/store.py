"""Bounded per-project snapshots. Export only verified manifest members."""
import hashlib
import json
import shutil
import threading
import time
from contextlib import contextmanager, nullcontext
from pathlib import Path
from uuid import uuid4

import storage
from lifecycle import atomic
from .evidence import checkpoint_files, evidence_folder, evidence_member, load_evidence, seal_checkpoints

try:
    import msvcrt

    def _lock(handle):
        msvcrt.locking(handle.fileno(),msvcrt.LK_NBLCK,1)

    def _unlock(handle):
        msvcrt.locking(handle.fileno(),msvcrt.LK_UNLCK,1)
except ImportError:  # pragma: no cover - CoRig ships for Windows
    import fcntl

    def _lock(handle):
        fcntl.flock(handle.fileno(),fcntl.LOCK_EX|fcntl.LOCK_NB)

    def _unlock(handle):
        fcntl.flock(handle.fileno(),fcntl.LOCK_UN)

_registry=threading.Lock()
_mutexes={}
_held=threading.local()


def _mutex(root):
    key=str(root.resolve())
    with _registry:
        return key,_mutexes.setdefault(key,threading.RLock())


@contextmanager
def locked(root):
    """Serialize snapshot publication, eviction, reads and exports across processes."""
    root=Path(root)
    key,mutex=_mutex(root)
    with mutex:
        held=getattr(_held,"roots",None)
        if held is None:held=_held.roots={}
        if key in held:
            held[key]+=1
            try:yield
            finally:held[key]-=1
            return
        root.mkdir(parents=True,exist_ok=True)
        handle=(root/".lock").open("a+b")
        try:
            deadline=time.monotonic()+60
            while True:
                try:
                    handle.seek(0)
                    _lock(handle)
                    break
                except OSError:
                    if time.monotonic()>=deadline:raise TimeoutError("Verification evidence is busy")
                    time.sleep(.02)
            # Initialize the lock byte only while holding the lock. Flushing an empty
            # file before locking races with another process's byte-range lock.
            handle.seek(0,2)
            if handle.tell()==0:
                handle.write(b"\0")
                handle.flush()
            held[key]=1
            try:yield
            finally:
                held.pop(key,None)
                handle.seek(0)
                _unlock(handle)
        finally:
            handle.close()


def location(entry):
    """Separate same-named projects even when their source is identical."""
    identity=hashlib.sha256(str(entry.resolve()).casefold().encode()).hexdigest()
    root=storage.cache("verification")/identity
    root.mkdir(parents=True,exist_ok=True)
    return root


def request_key(o):
    """Exclude transport and display options such as --issues and --output."""
    keys=("size","sizes","full","responsive","policy","appearances","scenario","exercise",
          "demo","registered","candidate","offline_key","replay")
    scope={key:getattr(o,key,None) for key in keys}
    if getattr(o,"steps_sha256",None):scope["steps_sha256"]=o.steps_sha256
    if getattr(o,"pages",None) is not None:
        scope["pages"]=getattr(o,"page_request",None) or o.pages
        scope["pages_sha256"]=getattr(o,"page_declarations_sha256",None)
    return hashlib.sha256(json.dumps(scope,default=str,sort_keys=True).encode()).hexdigest()


def reusable(root,key,digest,context):
    """Changed inputs, missing files and interrupted runs always require execution."""
    with locked(root):
        for folder in snapshots(root):
            if not (folder/key).is_file():continue
            try:
                rows=load_evidence(folder,digest,context)
            except (OSError,ValueError,KeyError,TypeError):
                return None
            if all(row["verdict"]=="passed" for row in rows):
                return folder,rows
            return None
        return None


def latest(root,key):
    """Return the newest complete snapshot reserved for this deterministic scope."""
    with locked(root):
        for folder in snapshots(root):
            if (folder/key).is_file():return folder
    return None


def snapshots(root):
    """Enumerate completed auto-managed evidence only, never user output folders."""
    with locked(root):
        items={}
        for p in root.glob("v-*"):
            if len(p.name)!=34 or any(ch not in "0123456789abcdef" for ch in p.name[2:]):
                continue
            try:
                if p.resolve()==p and (p/".managed").is_file() and (p/"manifest.json").is_file():
                    items[p]=p.stat().st_mtime_ns
            except FileNotFoundError:
                continue  # A concurrent publisher already evicted this slot.
        return sorted(items,key=lambda p:(items[p],p.name),reverse=True)


def reserve(root,key):
    """Reserve a unique directory for a concurrent offline review."""
    with locked(root):
        folder=root/("v-"+uuid4().hex)
        folder.mkdir()
        (folder/".managed").touch()
        if key:(folder/key).touch()
        return folder


def _evict_managed(root,keep=8,protect=None,strict=False):
    """Shared safe eviction for publish (best-effort) and clean (strict).

    The caller must already hold ``locked(root)``. Candidates come from
    ``snapshots(root)``: the single per-project pool of completed managed
    snapshots (real ``v-<32hex>`` directories holding both ``.managed`` and
    ``manifest.json``; links, unfinished reservations and non-managed
    entries are never enumerated). Only snapshots beyond the newest
    ``keep`` are removed, after re-validating each candidate at deletion
    time; the ``protect`` folder (the snapshot publish just wrote) is
    never removed in this pass. ``shutil.rmtree`` does not follow linked
    directories inside a candidate. With ``strict`` a removal failure
    propagates; without it the failure is skipped so a completed publish
    is never rolled back over eviction of an old snapshot.
    A partially failed ``rmtree`` (for example a read-only or locked file
    inside the candidate) can delete some entries and then raise, leaving
    a residue shell. Once either marker is gone the shell is no longer
    enumerated by ``snapshots()``, so neither path accounts for it or
    recursively removes it afterwards; strict mode still reports the
    failure that produced the shell.
    """
    protected=Path(protect).resolve() if protect is not None else None
    removed=0
    for folder in snapshots(root)[keep:]:
        try:
            if protected is not None and folder.resolve()==protected:continue
            if folder.resolve()!=folder:continue
            if not (folder/".managed").is_file():continue
            if not (folder/"manifest.json").is_file():continue
            shutil.rmtree(folder)
        except OSError:
            if strict:raise
            continue
        removed+=1
    return removed


def publish(root,folder,reports):
    """Publish a snapshot, then best-effort evict beyond the retained eight.

    Never delete or adopt a user-selected output directory. Eviction runs
    through the same safe path as explicit cleanup, but its failure must
    not roll back the completed publish. ``clean`` reaps only leftovers
    that still carry both ``.managed`` and ``manifest.json`` at cleanup
    time; a shell left by a partially failed removal has lost a marker,
    is no longer enumerated, and is not auto-cleaned.
    """
    with locked(root):
        for index,row in enumerate(reports):
            seal_checkpoints(folder,index,row)
        atomic(folder/"manifest.json",reports)
        _evict_managed(root,protect=folder)


def clean(root):
    """Explicit cleanup reaps only managed snapshots beyond the newest eight.

    This is excess-only cleanup, not a full purge: the newest eight
    retained snapshots are always kept, so latest/reuse keep working, and
    repeated calls are idempotent (a second call removes nothing).

    Runs under the per-project lock, so snapshots being read, exported or
    published by a cooperating process are never deleted mid-use. Only
    completed managed snapshots (real ``v-<32hex>`` directory holding both
    ``.managed`` and ``manifest.json``) beyond the newest eight are removed.
    Unfinished reservations have no manifest yet, may still be running, and
    are always left alone, as are non-managed entries and user outputs
    outside the managed cache root. A removal failure propagates instead
    of being reported as a successful cleanup. Residue shells that have
    already lost a marker (for example from an earlier best-effort publish
    eviction) are invisible to ``snapshots()`` and are not recursively
    cleaned here; clean only accounts for enumerated excess snapshots
    that still carry both markers.
    """
    with locked(root):
        return _evict_managed(root,strict=True)


def folder_root(folder):
    """Return the managed cache root of a snapshot folder, if it is one."""
    try:
        resolved=Path(folder).resolve()
        name=resolved.name
        if (len(name)==34 and name.startswith("v-")
                and all(ch in "0123456789abcdef" for ch in name[2:])
                and (resolved/".managed").is_file()):
            return resolved.parent
    except OSError:
        pass
    return None


def _row_members(row):
    """Return every owned evidence member for a row after validating its paths."""
    files=[]
    pages=row.get("pages")
    if pages:
        if type(pages) is not int or pages<0:
            raise ValueError("Invalid evidence pages")
        files.extend(["report.json","index.html",*(f"{i:03d}.png" for i in range(pages))])
    for relative in checkpoint_files(row):
        if relative not in files:files.append(relative)
    return files


def _copy_files(source,destination,files):
    """Copy validated members into a fresh row folder, creating nested directories."""
    for relative in files:
        origin=evidence_member(source,relative)
        target=evidence_member(destination,relative)
        target.parent.mkdir(parents=True,exist_ok=True)
        shutil.copyfile(origin,target)


def carry(root,source,target,index,row):
    """Copy one verified report's evidence into a new managed snapshot slot."""
    with locked(root):
        files=_row_members(row)
        destination=evidence_folder(target,index)
        if files:
            origin=evidence_folder(source,index)
            destination.mkdir(parents=True,exist_ok=False)
            _copy_files(origin,destination,files)
        if "output" in row:
            row["output"]=str(destination.resolve())
        seal_checkpoints(target,index,row)
        return row


def export(folder,target,rows):
    """Copy only evidence files. Do not follow paths from a supplied manifest."""
    root=folder_root(folder)
    guard=locked(root) if root else nullcontext()
    with guard:
        members=[_row_members(row) for row in rows]
        origins=[evidence_folder(folder,index) if files else None
                 for index,(row,files) in enumerate(zip(rows,members))]
        target.mkdir(parents=True,exist_ok=False)
        for index,(row,files) in enumerate(zip(rows,members)):
            destination=evidence_folder(target,index)
            if files:
                destination.mkdir()
                _copy_files(origins[index],destination,files)
                row["output"]=str(destination.resolve())
            elif "output" in row:
                row["output"]=str(destination.resolve())
            seal_checkpoints(target,index,row)
        atomic(target/"manifest.json",rows)
