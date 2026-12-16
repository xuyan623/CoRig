"""Optional real Beta 2 migration on a disposable copy with its own HKCU registration."""
import os
from pathlib import Path
import shutil
import sys
import tempfile
from uuid import uuid4
import winreg

from setup import ROOT
import setup

BASE=r"Software\Microsoft\Windows\CurrentVersion\Uninstall"
source=Path(sys.argv[1]).resolve(strict=True)
assert (source/"VERSION").read_text().strip()=="1.0.0-beta.2"
dist=ROOT/"dist"
with tempfile.TemporaryDirectory(dir=ROOT/"build/tmp") as tmp:
    work=Path(tmp)
    target=work/"CoRig"
    target.mkdir()
    (work/"local").mkdir()
    setup.env=dict(os.environ,LOCALAPPDATA=str(work/"local"),USERPROFILE=str(work))
    # Copy the installed distribution only. Do not import the real PATH ownership marker.
    for name in ("corig.exe","CoRigMaintenance.exe","components.xml","VERSION","sdk","runtime",
                 "locales","themes","environment.toml","skills","builtin","web","examples"):
        path=source/name
        if path.is_dir(): shutil.copytree(path,target/name)
        else: shutil.copyfile(path,target/name)
    assert setup.run(target/"corig.exe","doctor")["version"]=="1.0.0-beta.2"
    sample=Path("examples/controls/main.py")
    (target/sample).write_text("preserve me")
    identity=BASE+"\\CoRig-test-"+uuid4().hex
    with winreg.CreateKey(winreg.HKEY_CURRENT_USER,identity) as key:
        for field,value in dict(InstallLocation=str(target),DisplayName="CoRig Desktop",
                UninstallString=f'"{target/"CoRigMaintenance.exe"}"').items():
            winreg.SetValueEx(key,field,0,winreg.REG_SZ,value)
    try:
        setup.run(dist/setup.installer.SETUP,"--path",target)
        assert (target.with_name("CoRig.beta2-backup")/sample).read_text()=="preserve me"
        assert not (target/"CoRigMaintenance.exe").exists()
        assert setup.run(target/"corig.exe","doctor")["version"]==setup.installer.VERSION
        try: winreg.OpenKey(winreg.HKEY_CURRENT_USER,identity)
        except FileNotFoundError: pass
        else: raise AssertionError("Legacy registration still present")
        assert setup.run(target/"corig.exe","uninstall")["removed"]
        setup.wait_cleanup(work)
        print("Beta 2 copy migrated, modified example retained, new registration removed")
    finally:
        try: winreg.DeleteKey(winreg.HKEY_CURRENT_USER,identity)
        except FileNotFoundError: pass
        from hashlib import sha256
        newkey=BASE+"\\CoRig-"+sha256(str(target).lower().encode()).hexdigest()[:16]
        try: winreg.DeleteKey(winreg.HKEY_CURRENT_USER,newkey)
        except FileNotFoundError: pass
