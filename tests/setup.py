"""Exercise the actual installer, native version switch, signatures and rollback in isolation."""
import json
import os
from pathlib import Path
import shutil
import subprocess
import sys
import tempfile
import time

ROOT=Path(__file__).resolve().parents[1]
sys.path.insert(0,str(ROOT/"tools"))
import installer
from cryptography.hazmat.primitives.asymmetric import ec


def run(exe,*args,fail=False):
    p=subprocess.run([exe,*args],capture_output=True,timeout=120,env=env)
    if fail:
        assert p.returncode,(args,p.stdout)
        return p.stderr.decode("utf8","replace")
    assert not p.returncode,(args,p.stderr)
    return json.loads(p.stdout) if p.stdout.strip() else {}


def feed(kit,folder,key,number):
    """Use separately signed local releases, never the production key."""
    folder.mkdir()
    (kit/"VERSION").write_text(number,"ascii")
    installer.components(kit,folder,key)


def wait_cleanup(tmp):
    """The native host must exit before the last image can be released."""
    for _ in range(50):
        if not list(tmp.glob(".corig-*.exe")): break
        time.sleep(.2)
    assert not list(tmp.glob(".corig-*.exe")), "Delayed image cleanup failed"
    time.sleep(.5)


def exercise(tmp,dist):
    target=tmp/"测试 空格"
    exe=target/"corig.exe"
    run(dist/installer.SETUP,"--path",target,"--no-register")
    assert run(exe,"doctor")["ok"] and not (target/"CoRigMaintenance.exe").exists()
    assert not run(exe,"update","--source",dist,"--check")["available"]
    assert run(exe,"uninstall")["removed"] and not target.exists()
    wait_cleanup(tmp)
    print("Offline setup and removal passed",flush=True)

    kit=tmp/"kit"
    shutil.copytree(dist/"CoRig",kit)
    key=ec.generate_private_key(ec.SECP256R1())
    (kit/"update.pub").write_text(installer.public(key),"ascii")
    base=tmp/"base"
    feed(kit,base,key,"1.0.0-beta.3")
    shutil.copyfile(base/"update.json",kit/"update.json")
    run(kit/"corig.exe","install","--path",target,"--skill","--no-register")
    user=target/"user.txt"
    user.write_text("keep")
    skill=tmp/".agents/skills/corig-app/SKILL.md"
    assert skill.is_file()
    candidate=tmp/"feed"
    sys.path.insert(0,str(ROOT/"sdk"))
    from branding import stamp
    stamp(kit/"corig.exe",dict(name="CoRig",version="1.0.0-beta.4"),kit)
    (kit/"skills/corig-app/SKILL.md").write_text("Beta 4 skill")
    feed(kit,candidate,key,"1.0.0-beta.4")
    args=("update","--source",candidate)
    assert not run(exe,*args,"--channel","stable","--check")["available"]
    plan=run(exe,*args,"--channel","beta","--check")
    assert plan["components"]==["core"],plan
    signed=candidate/"update.json"
    good=signed.read_bytes()
    envelope=json.loads(good)
    envelope["signature"]="00"*64
    signed.write_text(json.dumps(envelope))
    assert "signature" in run(exe,*args,fail=True)
    signed.write_bytes(good)
    component=candidate/"core.zip"
    data=component.read_bytes()
    component.write_bytes(b"corrupt")
    assert "Corrupt component" in run(exe,*args,fail=True)
    component.write_bytes(data)
    assert run(exe,"doctor")["version"]=="1.0.0-beta.3"
    old=target/"versions/1.0.0-beta.3"
    session=run(exe,"launcher","--hidden")["app"]
    try:
        run(exe,"capture","--app",session,"--output",tmp/"launcher.png")
        assert "Close running" in run(exe,"uninstall",fail=True)
        assert run(exe,*args)["version"]=="1.0.0-beta.4"
        assert exe.read_bytes()==(kit/"corig.exe").read_bytes()
        assert skill.read_text()=="Beta 4 skill"
        assert run(exe,"status","--app",session)["pid"]
        # Redirect one project without changing the machine-wide active pointer.
        archive=tmp/"archived"
        prior="1.0.0-beta.2"
        feed(kit,archive,key,prior)
        assert run(exe,"runtime","fetch",prior,"--source",archive)["current"]=="1.0.0-beta.4"
        sample=tmp/"pin.py"
        sample.write_text("from corig import App,ui\nfrom versions import CURRENT\n"
                          "app=App('Pinned')\napp.show(ui.value('Version',value=CURRENT))\napp.run()")
        assert run(exe,"runtime","pin",sample,"--version",prior)["version"]==prior
        assert not run(exe,"runtime","clean")["removed"]
        assert run(exe,"runtime","unpin",sample)["unpinned"]==prior
        assert run(exe,"runtime","clean")["removed"]==[prior]
        assert run(exe,"runtime","pin",sample,"--version",old.name)["version"]==old.name
        held=run(exe,"run",sample,"--hidden")["app"]
        try:
            assert run(exe,"status","version.value","--app",held)["version.value"]==old.name
            assert run(exe,"doctor")["version"]=="1.0.0-beta.4"
            assert not run(exe,"runtime","clean")["removed"]
        finally:
            run(exe,"stop","--app",held)
        assert run(exe,"runtime","unpin",sample)["unpinned"]==old.name
        for cycle in range(3):
            if cycle:
                assert run(exe,*args)["skill"]=="current"
                assert skill.read_text()=="Beta 4 skill"
            rollback=run(exe,"update","--rollback")
            assert rollback["version"]==old.name and rollback["skill"]=="current",rollback
            assert skill.read_bytes()==(old/"skills/corig-app/SKILL.md").read_bytes()
        skill.write_text("user")
        assert run(exe,*args)["skill"]=="preserved"
        assert skill.read_text()=="user"
        # The actual launcher action must restart only its own hidden session.
        run(exe,"call","choose","kind=rollback","--app",session)
        for _ in range(60):
            time.sleep(.5)
            try:
                sessions=run(exe,"list")
            except FileNotFoundError:
                # Updating replaces a mapped host by renaming it before the
                # verified replacement is moved into place; tolerate that
                # bounded swap interval while polling the rollback outcome.
                continue
            if len(sessions)==1 and sessions[0]["app"]!=session:
                assert not sessions[0]["visible"]
                assert run(exe,"doctor")["version"]==old.name
                break
        else: raise AssertionError("Launcher rollback did not restart")
    finally:
        for item in run(exe,"list"):
            run(exe,"stop","--app",item["app"])
    time.sleep(.5)
    sample=old/"examples/controls/main.py"
    sample.write_text("user project")
    assert run(exe,"uninstall")["removed"]
    wait_cleanup(tmp)
    assert sample.read_text()=="user project" and user.read_text()=="keep"
    assert skill.read_text()=="user"
    print("Signatures, channels, component reuse, active launcher, rollback, skill and data protection passed")


if __name__=="__main__":
    dist=Path(sys.argv[1]).resolve() if len(sys.argv)>1 else ROOT/"dist"
    if dist.is_file(): dist=dist.parent
    with tempfile.TemporaryDirectory(dir=ROOT/"build/tmp") as folder:
        tmp=Path(folder)
        env=dict(os.environ,LOCALAPPDATA=str(tmp/"local"),USERPROFILE=str(tmp))
        (tmp/"local").mkdir()
        exercise(tmp,dist)
