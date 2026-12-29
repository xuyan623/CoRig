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
import storage

# Preserve a private output handle even when user libraries write to stdout.
runtime.output = os.fdopen(os.dup(1), "wb", buffering=0)
os.dup2(2, 1)
runtime.executable = sys.argv[1]
script = Path(sys.argv[2])
runtime.project_entry = str(script.resolve())
if script.with_name("corig.lock").is_file():
    verify_bundle(script)
    resources.__path__[:] = [str(script.with_name("resources"))]
elif script.with_name("resources").is_dir():
    resources.__path__.insert(0,str(script.with_name("resources")))
config = project_settings(script.parent)
storage.APP_FOLDERS = storage.application_folders(script, config)
appearance = config.get("appearance", {})
languages.PROJECT = script.parent
languages.SETTING = appearance.get("language", "")
runtime.theme_switch = appearance.get("theme_switch")
runtime.project_theme = appearance.get("theme", "")
runtime.project_title = config.get("app",{}).get("title","")
# Preview is for trusted projects. Refuse accidental direct Python networking before import.
# Native extensions and arbitrary user code are not isolated by this hook.
if os.getenv("CORIG_PREVIEW")=="1" or os.getenv("CORIG_DEMO")=="1":
    def offline(event, args):
        if event in ("socket.connect","socket.sendto","socket.bind","socket.getaddrinfo"):
            raise PermissionError("Network unavailable in CoRig preview")
    sys.addaudithook(offline)
sys.argv = [str(script)]
sys.path.insert(1, str(script.parent))
from catalog import shared_assets, shared_python
from corig.instruments import Package
Package.project_modules=shared_python(script.parent)
Package.project_assets=shared_assets(script.parent)
for name,path in Package.project_modules.items():
    folder=str(path.parents[name.count("/")])
    if folder not in sys.path:
        sys.path.insert(2,folder)
runpy.run_path(str(script), run_name="__main__")
