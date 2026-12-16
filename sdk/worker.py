"""Isolate application output from the private browser transport."""
import os
from pathlib import Path
import runpy
import sys

sys.path.insert(0, str(Path(__file__).parent))
import runtime
from catalog import project_settings, verify_bundle
from corig import resources
import languages

# Preserve a private output handle even when user libraries write to stdout.
runtime.output = os.fdopen(os.dup(1), "wb", buffering=0)
os.dup2(2, 1)
runtime.executable = sys.argv[1]
script = Path(sys.argv[2])
if script.with_name("corig.lock").is_file():
    verify_bundle(script)
    resources.__path__[:] = [str(script.with_name("resources"))]
elif script.with_name("resources").is_dir():
    resources.__path__.insert(0,str(script.with_name("resources")))
config = project_settings(script.parent)
appearance = config.get("appearance", {})
languages.PROJECT = script.parent
languages.SETTING = appearance.get("language", "")
runtime.project_theme = appearance.get("theme", "")
runtime.project_title = config.get("app",{}).get("title","")
sys.argv = [str(script)]
sys.path.insert(1, str(script.parent))
runpy.run_path(str(script), run_name="__main__")
