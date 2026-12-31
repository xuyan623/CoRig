"""Exercise the real DSH client and two signed, unregistered releases in private profiles."""
from hashlib import file_digest
import json
from pathlib import Path
import shutil
import subprocess
import sys

from dsh_sidebar import ROOT, host_environment, session
from dsh_setup import prepare, use_test_feed
from evidence import workspace


def run(suite, previous, exe):
    tmp=workspace()
    assert suite!=ROOT/"dist" and suite.is_relative_to(ROOT/"build/tmp")
    target=tmp/"shared"
    old=shutil.copyfile(previous,tmp/previous.name)
    with old.open("rb") as stream:
        assert file_digest(stream,"sha256").hexdigest()=="982e88426b2229d4554c04a6e24f475ee6460cc0c923ec6ce20304b24b57953a"
    for action in ("dismiss","apply"):
        profile=tmp/action
        profile.mkdir()
        host=host_environment(profile,exe)
        env=host[3]
        env.update(TEST_INSTALLATION=str(target),CORIG_SCOPE=tmp.name,npm_config_auto_install_peers="false",
                   npm_config_fetch_retries="0",npm_config_update_notifier="false")
        plugin=profile/"plugin"
        asset=prepare(suite,plugin,ROOT/"integrations/dsh")
        package=suite/asset["filename"]
        use_test_feed(plugin,suite)
        # Only replace discovery and transport in this disposable bundle. Verify real signatures and bytes.
        mod=plugin/"discovery.mjs"
        marker="async function registeredRoots() {"
        code=mod.read_text("utf8")
        assert code.count(marker)==1
        mod.write_text(code.replace(marker,marker+" return [process.env.TEST_INSTALLATION]"+chr(10)),"utf8")
        mod=plugin/"setup.mjs"
        code=mod.read_text("utf8")
        marker="async function request(url,signal,size) {"
        guard='const args=["--path",current.root,"--upgrade-if",current.identity]'
        assert code.count(marker)==code.count(guard)==1
        code=code.replace(marker,marker+" return createReadStream("+json.dumps(str(package))+")"+chr(10))
        mod.write_text(code.replace(guard,guard[:-1]+',"--no-register"]'),"utf8")
        def call(binary,*args,fail=False):
            p=subprocess.run([binary,*args],cwd=profile,env=env,timeout=100,capture_output=True)
            if fail:
                assert p.returncode and b"Installation target changed" in p.stderr,p.stderr[-300:]
                return
            assert not p.returncode,p.stderr[-300:]
            return json.loads(p.stdout) if p.stdout else {}
        if action=="dismiss":
            call(package,"--path",target,"--no-register","--upgrade-if","0"*64,fail=True)
            assert not (target/"installation.json").exists()
            assert call(old,"--path",target,"--no-register","--skill")["version"]=="1.0.0-beta.12"
            call(package,"--path",target,"--no-register","--upgrade-if","0"*64,fail=True)
        # Use the same temporary skill root for both Hosts; the Profile ledgers must remain independent.
        if action=="apply":
            env["USERPROFILE"]=str(tmp/"dismiss/user")
        session(profile,host,"shared_"+action,target)
        state=json.loads((target/"installation.json").read_bytes())
        assert not any(state[k] for k in ("path","register","shortcut"))
        version=json.loads((target/"current.json").read_bytes())
        assert version==("1.0.0-beta.12" if action=="dismiss" else asset["version"]),version
        skills=Path(env["USERPROFILE"])/".agents/skills"
        assert len(list(skills.glob("*/SKILL.md")))==(9 if action=="dismiss" else 1)
        print(action,version,"verified",flush=True)
    assert call(target/"corig.exe","doctor")["ok"]
    assert (skills/"corig/SKILL.md").is_file()
    assert call(target/"corig.exe","update","--rollback")["version"]=="1.0.0-beta.12"
    assert len(list(skills.glob("*/SKILL.md")))==9
    assert call(package,"--path",target,"--no-register")["version"]==asset["version"]
    assert [p.name for p in skills.iterdir()]==["corig"]
    call(target/"corig.exe","uninstall","--remove-skills")
    assert not list(skills.glob("*"))
    print("PASS: shared upgrade, stale guards, rollback and skill lifecycle 9 -> 1 -> 9 -> 1 -> 0")


if __name__=="__main__":
    run(*(Path(arg).resolve(strict=True) for arg in sys.argv[1:]))
