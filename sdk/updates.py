"""Signed Windows x64 component feed. Trust only the key in the installed kit."""
import base64
import ctypes as ct
from hashlib import sha256
import json
import os
from pathlib import Path
import re
import shutil
import struct
import time
import urllib.request
from zipfile import ZipFile

REPO = "xuyan623/CoRig"
PARTS = {"core","python","resources","instruments"}


def version(value):
    """Stable follows all betas for the same numeric release."""
    m = re.fullmatch(r"([0-9]+)\.([0-9]+)\.([0-9]+)(?:-beta\.([0-9]+))?",value)
    if not m:
        raise ValueError("Invalid release version")
    return (*map(int,m.groups()[:3]),m[4] is None,int(m[4] or 0))


def verify(raw, public):
    """Check a P-256 signature with Windows CNG before parsing paths or versions."""
    envelope = json.loads(raw)
    payload = base64.b64decode(envelope["payload"],validate=True)
    sig = bytes.fromhex(envelope["signature"])
    blob = struct.pack("<4sI",b"ECS1",32)+bytes.fromhex(public)
    if len(sig)!=64 or len(blob)!=72:
        raise ValueError("Invalid update signature length")
    api = ct.WinDLL("bcrypt")
    alg,key = ct.c_void_p(),ct.c_void_p()
    try:
        if (api.BCryptOpenAlgorithmProvider(ct.byref(alg),"ECDSA_P256",None,0) or
            api.BCryptImportKeyPair(alg,None,"ECCPUBLICBLOB",ct.byref(key),blob,len(blob),0) or
            api.BCryptVerifySignature(key,None,sha256(payload).digest(),32,sig,64,0)):
            raise ValueError("Update signature verification failed")
    finally:
        if key: api.BCryptDestroyKey(key)
        if alg: api.BCryptCloseAlgorithmProvider(alg,0)
    info = json.loads(payload)
    version(info["version"])
    if set(info["parts"])!=PARTS:
        raise ValueError("Unknown component set")
    seen = set()
    for part in info["parts"].values():
        for name in part["files"]:
            if (name.casefold() in seen or ":" in name or "\\" in name or
                any(s in ("",".","..") or s.endswith((" ",".")) for s in name.split("/"))):
                raise ValueError("Invalid component path")
            seen.add(name.casefold())
    return info


def fetch(url,limit):
    """Bound metadata and component downloads and retry transient transport errors."""
    for attempt in range(3):
        try:
            with urllib.request.urlopen(urllib.request.Request(url,headers={"User-Agent":"CoRig"}),timeout=25) as r:
                data=r.read(limit+1)
                if len(data)>limit:
                    raise ValueError("Oversize update")
                return data
        except OSError:
            if attempt==2: raise
            time.sleep(1+attempt)


def latest(channel,current):
    """Resolve by semantic version, never by upload date or GitHub's stable-only alias."""
    releases=json.loads(fetch(f"https://api.github.com/repos/{REPO}/releases?per_page=100",8<<20))
    available=[current]
    for entry in releases:
        tag=entry["tag_name"]
        if entry["draft"] or not tag.startswith("v") or (channel=="stable" and
                (entry["prerelease"] or "-" in tag)):
            continue
        try: version(tag[1:])
        except ValueError: continue
        if any(a["name"]=="update.json" for a in entry["assets"]):
            available.append(tag[1:])
    return max(available,key=version)


def intact(root,files):
    """Never follow links to user-managed content during reuse or removal."""
    for name,digest in files.items():
        p=root/name
        if not p.is_file() or p.resolve()!=p or sha256(p.read_bytes()).hexdigest()!=digest:
            return False
    return True


def plan(active,channel,source=None):
    """Allow the same signed feed from a local directory for offline updates."""
    current=(active/"VERSION").read_text().strip()
    result=dict(current=current,channel=channel,available=False,download_bytes=0,latest=current)
    if source:
        raw=(source/"update.json").read_bytes()
    else:
        target=latest(channel,current)
        if target==current: return result,None
        raw=fetch(f"https://github.com/{REPO}/releases/download/v{target}/update.json",4<<20)
    public=(active/"update.pub").read_text()
    info=verify(raw,public)
    new=info["version"]
    if not source and target!=new:
        raise ValueError("Release version mismatch")
    if version(new)<=version(current) or (channel=="stable" and "-" in new):
        return result,None
    old=verify((active/"update.json").read_bytes(),public)
    changed=[k for k,v in info["parts"].items() if old["parts"][k]["sha256"]!=v["sha256"]
             or not intact(active,v["files"])]
    result.update(available=True,latest=new,components=changed,notes=info.get("notes",""),
                  download_bytes=sum(info["parts"][k]["size"] for k in changed))
    return result,(raw,info)


def assemble(active,dest,plan,manifest,source):
    """Only share unmodified runtime files. Editable resources get independent copies."""
    raw,info=manifest
    for name,part in info["parts"].items():
        if name in plan["components"]:
            asset=name+".zip"
            data=(source/asset).read_bytes() if source else fetch(
                f"https://github.com/{REPO}/releases/download/v{info['version']}/{asset}",part["size"])
            if len(data)!=part["size"] or sha256(data).hexdigest()!=part["sha256"]:
                raise ValueError("Corrupt component: "+name)
            archive=dest.parent/asset
            archive.write_bytes(data)
            with ZipFile(archive) as z:
                if sorted(z.namelist())!=sorted(part["files"]):
                    raise ValueError("Unexpected archive entries")
                z.extractall(dest)
            archive.unlink()
        else:
            for rel in part["files"]:
                path=dest/rel
                path.parent.mkdir(parents=True,exist_ok=True)
                if name in ("python","instruments"):
                    try:
                        os.link(active/rel,path)
                        continue
                    except OSError:
                        pass
                shutil.copyfile(active/rel,path)
    (dest/"update.json").write_bytes(raw)
