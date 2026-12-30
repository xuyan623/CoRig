"""Bind the DSH bundle to a local, trusted CoRig release build. No installation or publication."""
import argparse
import hashlib
import json
from pathlib import Path
import shutil


def prepare(dist: Path, bundle: Path, source: Path):
    """Seal only the Setup built alongside this compatible kit; never import pins from end users."""
    kit = dist / "CoRig"
    version = (kit / "VERSION").read_text("ascii").strip()
    name = f"CoRig-{version}-win-x64-Setup.exe"
    if Path(name).name != name:
        raise ValueError("Invalid release version")
    publisher = (kit / "update.pub").read_text("ascii").strip()
    caps = json.loads((kit / "api/capabilities.json").read_text("utf8"))
    host = caps["host"]
    if not (caps["version"] == version and host["protocol"] == 1 and "view-owner" in host["features"]):
        raise ValueError("Incompatible Host API")
    if f'const publisher = "{publisher}"' not in (source / "discovery.mjs").read_text("utf8").splitlines():
        raise ValueError("Unexpected Setup publisher")
    artifact = dist / name
    with artifact.open("rb") as stream:
        digest = hashlib.file_digest(stream,"sha256").hexdigest()
    asset = dict(version=version, filename=name, size=artifact.stat().st_size, sha256=digest)
    expected = f"{digest}  {name}"
    if expected not in (dist / "SHA256SUMS.txt").read_text("ascii").splitlines():
        raise ValueError("Setup mismatch")
    code = (source / "setup.mjs").read_text("utf8")
    if code.count("const release = null") != 1:
        raise ValueError("Expected an unbound plugin source")
    shutil.copytree(source,bundle,ignore=shutil.ignore_patterns("node_modules","*.tgz"))
    shutil.copyfile(Path(__file__).resolve().parents[1]/"LICENSE",bundle/"LICENSE")
    (bundle / "setup.mjs").write_text(code.replace("const release = null", "const release = " + json.dumps(asset)),"utf8")
    return asset


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("dist",type=Path)
    parser.add_argument("bundle",type=Path)
    args = parser.parse_args()
    print(json.dumps(prepare(args.dist,args.bundle,Path(__file__).resolve().parents[1]/"integrations/dsh")))
