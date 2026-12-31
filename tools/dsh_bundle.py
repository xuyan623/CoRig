"""Check a trusted reference build without embedding its version or digest in the DSH bundle."""
import argparse
import hashlib
import json
from pathlib import Path
import shutil

from web.view import line_icons


def copy_sources(source: Path, target: Path):
    """Flatten the shared host modules into a standalone npm package or isolated fixture."""
    shutil.copytree(source,target,ignore=shutil.ignore_patterns("node_modules","*.tgz"))
    if source.resolve() == Path(__file__).resolve().parents[1]/"integrations/dsh":
        for module in (source.parent/"shared").glob("*.mjs"):
            shutil.copyfile(module,target/module.name)
        index = target/"index.js"
        index.write_text(index.read_text("utf8").replace('from "../shared/', 'from "./'),"utf8")
    return target


def copy_plugin(source: Path, bundle: Path):
    """Inline local line art even in offline test bundles with no installed kit."""
    client = (source/"client.js").read_text("utf8")
    marker = "/* brand-icons */ null"
    if client.count(marker) != 1:
        raise ValueError("Expected unbound brand icons in client.js")
    rendered = client.replace(marker, json.dumps(line_icons(),separators=(",",":")))
    copy_sources(source,bundle)
    (bundle/"client.js").write_text(rendered,"utf8")


def setup_asset(dist: Path, source: Path):
    """Validate a reference artifact independently of runtime release resolution."""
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
    return asset


def prepare(dist: Path, bundle: Path, source: Path):
    shared = source.parent/"shared" if source.resolve() == Path(__file__).resolve().parents[1]/"integrations/dsh" else source
    asset = setup_asset(dist, shared)
    code = (shared / "setup.mjs").read_text("utf8")
    if code.count("const bootstrap = false") != 1:
        raise ValueError("Expected an unbound plugin source")
    copy_plugin(source,bundle)
    shutil.copyfile(Path(__file__).resolve().parents[1]/"LICENSE",bundle/"LICENSE")
    (bundle / "setup.mjs").write_text(code.replace("const bootstrap = false", "const bootstrap = true"),"utf8")
    return asset


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("dist",type=Path)
    parser.add_argument("bundle",type=Path)
    args = parser.parse_args()
    print(json.dumps(prepare(args.dist,args.bundle,Path(__file__).resolve().parents[1]/"integrations/dsh")))
