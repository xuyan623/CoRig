"""Build and verify standalone distributions."""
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
            with ZipFile(result["zip"]) as z:
                z.extractall(folder)
            exe=folder/exe.parent.name/exe.name
        else:
            shutil.copytree(exe.parent,folder/"app-copy")
            exe=folder/"app-copy"/exe.name
        env=dict(os.environ,LOCALAPPDATA=str(folder/"profile"),CORIG_PREVIEW="1")
        def invoke(*args):
            return json.loads(subprocess.check_output([exe,*args],env=env,timeout=40))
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
