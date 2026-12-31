"""Produce a self-extracting host and deterministic, independently reusable update archives."""
import base64
from hashlib import file_digest, sha256
import json
import os
from pathlib import Path
import shutil
import struct
from zipfile import ZipFile, ZipInfo, ZIP_DEFLATED
from cryptography.hazmat.primitives import hashes
from cryptography.hazmat.primitives.asymmetric import ec, utils

ROOT = Path(__file__).resolve().parents[1]
VERSION = (ROOT/"VERSION").read_text("ascii").strip()
PLATFORM = f"CoRig-{VERSION}-win-x64"
PORTABLE = PLATFORM+".zip"
SETUP = PLATFORM+"-Setup.exe"
EXTRAS = f"CoRig-resources-{VERSION}.zip"
CHECKSUMS = "SHA256SUMS.txt"
PARTS = ("core","resources","python","instruments")
UPDATES = ("update.json", *(name+".zip" for name in PARTS))
ASSETS = (PORTABLE, EXTRAS, SETUP, "setup.json", *UPDATES)


def signing_key():
    """CI secrets and local Windows-protected keys stay outside the repository."""
    raw = os.environ.pop("CORIG_SIGNING_KEY",None)
    local=os.environ.pop("CORIG_SIGNING_FILE",None)
    if local and not os.environ.get("GITHUB_ACTIONS"):
        import win32crypt
        secret=win32crypt.CryptUnprotectData(Path(local).read_bytes(),None,None,None,1)[1]
        if len(secret)!=32: raise ValueError("Unexpected signing key")
        raw=secret.hex()
    if raw:
        key=ec.derive_private_key(int(raw,16),ec.SECP256R1())
        if os.environ.get("GITHUB_ACTIONS") and public(key)!=os.environ.get("CORIG_UPDATE_PUBLIC"):
            raise ValueError("Release key does not match the expected update publisher")
        return key
    if os.environ.get("GITHUB_ACTIONS"):
        raise ValueError("Missing release signing key")
    return ec.generate_private_key(ec.SECP256R1())


def public(key):
    numbers = key.public_key().public_numbers()
    return (numbers.x.to_bytes(32,"big")+numbers.y.to_bytes(32,"big")).hex()


def components(kit, folder, key):
    """Sign the exact manifest bytes. Exclude timestamps so unchanged archives match."""
    version = (kit/"VERSION").read_text().strip()
    parts = {}
    files = [p for p in sorted(kit.rglob("*")) if p.is_file() and p!=kit/"update.json"]
    groups = {"runtime":"python","instrument-runtime":"instruments","resources":"resources"}
    for name in PARTS:
        artifact = folder/(name+".zip")
        inventory = {}
        with ZipFile(artifact,"x") as z:
            for path in files:
                rel = path.relative_to(kit)
                if groups.get(rel.parts[0],"core")==name:
                    data = path.read_bytes()
                    inventory[rel.as_posix()] = sha256(data).hexdigest()
                    z.writestr(ZipInfo(rel.as_posix()),data,ZIP_DEFLATED,compresslevel=3)
        parts[name] = dict(files=inventory,size=artifact.stat().st_size,sha256=sha256(artifact.read_bytes()).hexdigest())
    notes=(ROOT/"docs/RELEASE.md").read_text("utf8").split("## 主要变化")[-1].split("## ")[0].strip()
    write_signed(folder/"update.json",dict(version=version,parts=parts,notes=notes),key)
    return parts


def write_signed(target, data, key):
    """Use the same issuer and envelope for component inventories and installer receipts."""
    payload = json.dumps(data,sort_keys=True).encode()
    r,s = utils.decode_dss_signature(key.sign(payload,ec.ECDSA(hashes.SHA256())))
    target.write_text(json.dumps(dict(payload=base64.b64encode(payload).decode(),
        signature=(r.to_bytes(32,"big")+s.to_bytes(32,"big")).hex())),"ascii")


def sign_setup(folder, key):
    """Sign the completed executable separately: the component manifest lives inside it."""
    kit = folder/"CoRig"
    version = (kit/"VERSION").read_text("ascii").strip()
    caps = json.loads((kit/"api/capabilities.json").read_bytes())
    if version!=VERSION or caps["version"]!=version or (kit/"update.pub").read_text().strip()!=public(key):
        raise ValueError("Inconsistent Setup publisher or version")
    package = folder/SETUP
    with package.open("rb") as stream:
        digest = file_digest(stream,"sha256").hexdigest()
    write_signed(folder/"setup.json",dict(version=version,filename=package.name,host=caps["host"],
                                          size=package.stat().st_size,sha256=digest),key)


def create(work,folder):
    """Keep the host's PE resources and embed the same tested offline portable archive."""
    kit=folder/"CoRig"
    with (folder/SETUP).open("xb") as out:
        for source in (kit/"corig.exe",folder/PORTABLE):
            with source.open("rb") as f:
                shutil.copyfileobj(f,out)
        out.write(struct.pack("<Q8s",(folder/PORTABLE).stat().st_size,b"CRIGZIP3"))
