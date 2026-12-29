"""Build and verify standalone distributions."""
from hashlib import file_digest
import json
import os
from pathlib import Path
import shutil
import subprocess
import tempfile
from zipfile import ZipFile

import catalog

import profiles

def verify_product(result):
    """Exercise an extracted copy under an isolated profile. Preview still requires trusted code."""
    exe=Path(result["executable"]).resolve()
    with tempfile.TemporaryDirectory(ignore_cleanup_errors=True) as tmp:
        folder=Path(tmp)
        if "zip" in result:
            with Path(result["zip"]).open("rb") as stream:
                if result.get("sha256") and file_digest(stream, "sha256").hexdigest() != result["sha256"]:
                    raise ValueError("Archive changed after delivery; refusing preview")
                stream.seek(0)
                with ZipFile(stream) as z:
                    z.extractall(folder)
            exe=folder/exe.parent.name/exe.name
        else:
            shutil.copytree(exe.parent,folder/"app-copy")
            exe=folder/"app-copy"/exe.name
        # Preview is not a sandbox. Do not inherit tool credentials, Python overrides or a user profile.
        allowed = {"SYSTEMROOT", "WINDIR", "COMSPEC", "SYSTEMDRIVE", "PROGRAMDATA", "PROGRAMFILES",
                   "PROGRAMFILES(X86)", "PROGRAMW6432", "PROCESSOR_ARCHITECTURE", "NUMBER_OF_PROCESSORS"}
        env = {k:v for k,v in os.environ.items() if k.upper() in allowed}
        profile = folder/".profile"
        profile.mkdir()
        env.update(LOCALAPPDATA=str(profile/"local"), APPDATA=str(profile/"roaming"), USERPROFILE=str(profile),
                   CORIG_DATA=str(profile/"tool"), CORIG_PREVIEW="1", TMP=str(profile), TEMP=str(profile),
                   PATH=str(Path(os.environ["SystemRoot"])/"System32"))
        def invoke(*args):
            return json.loads(subprocess.check_output([exe,*args],stdin=subprocess.DEVNULL,env=env,cwd=folder,timeout=40))
        info=invoke("--hidden")
        app=info["app"]
        try:
            details=invoke("inspect","--app",app)
            if details.get("display_errors") or info["visible"] or info["shows"]:
                raise ValueError("Preview failed: "+str(details.get("display_errors")))
            if info["view"]:
                invoke("capture","--view",info["view"],"--app",app,"--output",folder/"proof.png")
        finally:
            invoke("stop","--app",app)
        return "isolated-preview"


def build(options):
    """Resolve saved profile options before publishing."""
    from release import publish
    entry = catalog.project_entry(options.entry)
    config = catalog.project_settings(entry.parent)
    name = config.get("app",{}).get("name",entry.parent.name)
    # Use the saved resolved creation settings, not today's personal defaults.
    saved=config.get("creation",{})
    spec=profiles.resolve(options.profile) if options.profile else {
        "archive":saved.get("archive") is True, "verification":saved.get("verification")}
    if not options.output and spec.get("output"): options.output=Path(spec["output"])/name
    options.zip=options.zip or spec.get("archive",False)
    options.verify=options.verify or spec.get("verification") in ("delivery","full")
    result = publish(options.output or Path("dist")/name, entry, options.zip)
    if options.verify:
        result["verified"] = verify_product(result)
        result["layers"] = {"delivery":"verified"}
    return result


def destination(entry, kind):
    """Derive safe names for both the folder picker and CLI default."""
    name = catalog.project_settings(entry.parent).get("app",{}).get("name") or (
        entry.parent.name if entry.name == "main.py" else entry.stem)
    if not name or name in (".","..") or Path(name).name != name or os.path.isreserved(name):
        raise ValueError("Choose a valid application name in corig.toml")
    return name, name+(".zip" if kind == "share" else "-project")


def deliver(options):
    """Publish exactly one new artifact after the requested checks, never the staging tree."""
    from release import publish
    entry = catalog.project_entry(options.entry)
    if entry.with_name("corig.lock").exists():
        raise ValueError("Share or export from an editable project, not a locked snapshot")
    name, filename = destination(entry, options.op)
    share = options.op == "share"
    target = options.output or entry.parent/"dist"/filename
    if share and target.suffix.casefold() != ".zip":
        raise ValueError("Choose a new .zip file for sharing")
    if os.path.lexists(target):
        raise FileExistsError(f"Choose a new delivery destination: {target}")
    target = target.resolve()
    if not options.output and target.parent != entry.parent/"dist":
        raise ValueError("Choose an explicit destination instead of a linked dist directory")
    if any(target.is_relative_to(entry.parent/d) for d in ("resources", "_corig_python", "assets", "src", "icons", "views", "locales")):
        raise ValueError("Keep delivery outside program and resource directories")
    target.parent.mkdir(parents=True, exist_ok=True)
    checks = dict(dependencies="not_run", archive="not_run", launch="not_run", business="not_run")
    result = dict(kind=options.op, output=str(target), checks=checks)
    with tempfile.TemporaryDirectory(dir=target.parent) as temp:
        folder = Path(temp)
        if share:
            product = publish(folder/name, entry, archive=True, transfer=True)
            staged = Path(product["zip"])
            with staged.open("rb") as stream:
                result["sha256"] = file_digest(stream, "sha256").hexdigest()
            checks.update(dependencies="passed", archive="passed")
            result["dependency_scope"] = "declared-resources-and-static-imports"
            if options.verify:
                checks["launch"] = verify_product(product)
            result.update(zip=str(target), executable=name+"/"+Path(product["executable"]).name,
                          resources=product["resources"], bytes=staged.stat().st_size)
        else:
            staged = folder/"source"
            info = catalog.bundle(entry, staged, editable=True, transfer=True)
            exported = Path(info["entry"])
            if (staged/"corig.toml").exists() and catalog.project_entry(staged) != exported:
                raise ValueError("Exported entry does not match the project manifest")
            checks["resources"] = "passed"
            result.update(entry=str(target/exported.name), resources=info["resources"], python=info["python"],
                          bytes=sum(p.stat().st_size for p in staged.rglob("*") if p.is_file()))
        # On Windows the same-volume rename fails if another writer claimed the name.
        staged.rename(target)
    return result
