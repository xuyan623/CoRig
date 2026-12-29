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


def interrupted_removal(tmp,dist):
    """Real Windows sharing violations at payload, metadata and final entry boundaries."""
    target=tmp/"中断 恢复"
    exe=target/"corig.exe"
    setup=dist/installer.SETUP
    resume=(setup,"--resume-uninstall",target,"--no-register")
    run(setup,"--path",target,"--no-register")
    assert "No interrupted removal" in run(*resume,fail=True)
    version=run(exe,"uninstall","--check")["version"]
    folder=target/"versions"/version
    private=folder/"examples/controls/main.py"
    private.write_bytes(b"# private")
    pointer=target/"current.json"
    record=target/"installation.json"
    with (folder/"web/launcher.html").open("rb"):
        failure=json.loads(run(exe,"uninstall",fail=True))
    assert failure["code"]=="removal_incomplete" and failure["phase"]=="versions" and not failure["removed"],failure
    assert "--resume-uninstall" in failure["hint"] and private.read_bytes()==b"# private"
    before=record.read_bytes()
    plan=run(exe,"uninstall","--check")
    assert plan["interrupted"] and plan["ready"] and not plan["completed"] and record.read_bytes()==before
    assert "Uninstall interrupted" in run(exe,"update","--check",fail=True)
    assert "Uninstall interrupted" in run(setup,"--path",target,"--repair","--no-register",fail=True)
    assert record.read_bytes()==before
    with (folder/"update.json").open("rb"):
        failure=json.loads(run(exe,"uninstall",fail=True))
    assert failure["code"]=="removal_incomplete" and not (folder/"VERSION").exists(),failure
    assert json.loads(record.read_bytes())["removal"]["metadata"]["version"]==version
    # Do not visit payload files again after the metadata boundary, even if a name reappears.
    returned=folder/"web/launcher.html"
    returned.parent.mkdir(exist_ok=True)
    shutil.copyfile(dist/"CoRig/web/launcher.html",returned)
    with pointer.open("rb"):
        failure=json.loads(run(*resume,fail=True))
    assert failure["code"]=="removal_incomplete" and failure["phase"]=="entry",failure
    assert failure["completed"]==[version] and not (folder/"update.json").exists()
    assert pointer.exists() and record.exists() and exe.exists()
    result=run(*resume)
    assert result["interrupted"] and result["removed"] and result["phase"]=="done",result
    assert not any(p.exists() for p in (pointer,record,exe))
    assert private.read_bytes()==b"# private" and returned.is_file()
    assert "No interrupted removal" in run(*resume,fail=True)
    wait_cleanup(tmp)
    print("Sharing violations: payload, signed metadata, pointer; CLI and matching Setup retries passed",flush=True)


def exercise(tmp,dist):
    target=tmp/"测试 空格"
    exe=target/"corig.exe"
    run(dist/installer.SETUP,"--path",target,"--no-register")
    assert run(exe,"doctor")["ok"] and not (target/"CoRigMaintenance.exe").exists()
    assert not run(exe,"update","--source",dist,"--check")["available"]
    plan=run(exe,"uninstall","--check")
    assert plan["ready"] and not plan["busy"] and not plan["removed"],plan
    assert Path(plan["path"])==target and plan["versions"]==[plan["version"]]
    assert not any(plan["integration"].values()) and "recordings" in plan["keep"]
    assert "Installed toolkit required" in run(dist/"CoRig/corig.exe","uninstall","--check",fail=True)
    assert "cannot be combined" in run(exe,"uninstall","sample","--check",fail=True)
    assert "cannot be combined" in run(exe,"uninstall","sample","--gui",fail=True)
    # A valid PE with a private overlay is no longer the managed root executable.
    image=exe.read_bytes()
    exe.write_bytes(image+b"local edit")
    try:
        assert "does not match" in run(exe,"uninstall",fail=True)
        assert (target/"installation.json").exists() and exe.read_bytes()==image+b"local edit"
    finally:
        exe.write_bytes(image)
    assert run(exe,"uninstall","--check")==plan
    assert run(exe,"uninstall")["removed"] and not target.exists()
    wait_cleanup(tmp)
    run(dist/installer.SETUP,"--path",target,"--no-register")
    # The same signed offline Setup restores missing files without overwriting edits.
    folder=target/"versions"/plan["version"]
    missing=folder/"web/launcher.html"
    assert missing.resolve()==folder/"web/launcher.html" and folder.is_relative_to(tmp)
    backup=tmp/"removed-launcher.html"
    missing.rename(backup)
    sample=folder/"examples/controls/main.py"
    original=sample.read_bytes()
    sample.write_bytes(b"# user edit")
    repair=(dist/installer.SETUP,"--path",target,"--no-register","--repair")
    restored=run(*repair)
    assert restored["restored"]==1 and restored["modified"]==["examples/controls/main.py"],restored
    assert missing.read_bytes()==backup.read_bytes() and sample.read_bytes()==b"# user edit"
    assert run(*repair)["restored"]==0
    sample.write_bytes(original)
    assert run(exe,"doctor")["ok"]
    session=run(exe,"launcher","--hidden")["app"]
    try:
        assert "Close running" in run(*repair,fail=True)
        # Only the independent maintenance process may wait for the current launcher to exit.
        from hashlib import sha256
        token=sha256((target/"installation.json").read_bytes()+b"\0"+(target/"current.json").read_bytes()).hexdigest()
        env["CORIG_REMOVAL_WAIT"]="stale"
        try:
            assert "Installation changed" in run(exe,"uninstall",fail=True)
        finally:
            env.pop("CORIG_REMOVAL_WAIT")
        assert exe.exists() and run(exe,"uninstall","--check")["busy"]
        child=subprocess.Popen([exe,"uninstall"],cwd=tmp,env=dict(env,CORIG_REMOVAL_WAIT=token),
                               stdin=subprocess.DEVNULL,stdout=subprocess.PIPE,stderr=subprocess.PIPE)
    finally:
        run(exe,"stop","--app",session)
    out,error=child.communicate(timeout=40)
    assert child.returncode==0 and json.loads(out)["removed"] and not target.exists(),(out,error)
    print("Matching Setup repair, modified example, busy refusal, stale handoff and normal launcher exit passed",flush=True)
    wait_cleanup(tmp)
    print("Offline setup and removal passed",flush=True)
    interrupted_removal(tmp,dist)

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
        busy=run(exe,"uninstall","--check")
        assert not busy["ready"] and busy["busy"]==[old.name] and not busy["removed"],busy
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
    empty=old/"examples/controls/empty notes"
    empty.mkdir()
    untouched=old/"examples/controls/local project"
    untouched.mkdir()
    (untouched/"standalone.exe").write_bytes(b"independent")
    # Additional user files at the installation root and a separate data root are not managed.
    data=Path(json.loads((target/"storage.json").read_bytes())["data"])
    csv=data/"recordings/user.csv"
    csv.parent.mkdir(parents=True,exist_ok=True)
    csv.write_bytes(b"recorded")
    storage=target/"storage.json"
    storage.write_text(json.dumps({"data":str(data),"logs":str(tmp/"custom logs")}),"utf8")
    preflight=run(exe,"uninstall","--check")
    assert preflight["ready"] and preflight["version"]==old.name and len(preflight["versions"])>=2
    assert sample.read_text()=="user project" and empty.is_dir()
    result=run(exe,"uninstall")
    assert result["removed"] and Path(result["retained"])==target
    assert empty.is_dir() and (untouched/"standalone.exe").read_bytes()==b"independent"
    assert csv.read_bytes()==b"recorded" and "custom logs" in storage.read_text("utf8")
    assert not exe.exists() and not (old/"sdk/cli.py").exists()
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
        env.pop("CORIG_LAUNCHER",None)
        env.pop("CORIG_REMOVAL_WAIT",None)
        (tmp/"local").mkdir()
        exercise(tmp,dist)
