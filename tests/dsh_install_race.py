"""Real Setup processes share one local user root. Only the system registration backend is replaced."""
from concurrent.futures import ThreadPoolExecutor
from hashlib import file_digest
import json
from pathlib import Path
import shutil
import subprocess
import sys
import time

from cryptography.hazmat.primitives.asymmetric import ec
from dsh_discovery import ROOT, installer, workspace
from dsh_sidebar import host_environment, session
from dsh_bundle import copy_sources, prepare
from dsh_setup import use_test_feed
import evidence


def digest(file):
    with file.open("rb") as stream:
        return file_digest(stream,"sha256").hexdigest()


def race_kit(tmp,dist):
    """Sign a private copy with a new throwaway key. No real registration is reachable."""
    kit = shutil.copytree(dist/"CoRig",tmp/"CoRig")
    assert digest(kit/"sdk/lifecycle.py")==digest(ROOT/"sdk/lifecycle.py")
    replacement = ROOT/"tests/fixtures/install_race/integration.py"
    shutil.copyfile(replacement,kit/"sdk/integration.py")
    assert not list(kit.rglob("integration.*pyc"))
    key = ec.generate_private_key(ec.SECP256R1())
    publisher = installer.public(key)
    (kit/"update.pub").write_text(publisher,"ascii")
    installer.components(kit,tmp,key)
    shutil.copyfile(tmp/"update.json",kit/"update.json")
    workspace.archive(kit,tmp/installer.PORTABLE)
    installer.create(tmp,tmp)
    installer.sign_setup(tmp,key)
    package = tmp/installer.SETUP
    (tmp/installer.CHECKSUMS).write_text(f"{digest(package)}  {package.name}\n","ascii")
    src = copy_sources(ROOT/"integrations/dsh",tmp/"src")
    discovery = src/"discovery.mjs"
    text = discovery.read_text("utf8").splitlines()
    idx, = [i for i,l in enumerate(text) if l.startswith("const publisher =")]
    text[idx] = "const publisher = " + json.dumps(publisher)
    start = text.index("async function registeredRoots() {")
    end = text.index("}",start)
    text[start+1:end] = [
        '  const file=path.join(process.env.LOCALAPPDATA,"registered")',
        '  try { return [await (await import("node:fs/promises")).readFile(file,"utf8")] }',
        '  catch(e){ if(e.code==="ENOENT") return []; throw e }',
    ]
    discovery.write_text(chr(10).join(text),"utf8")
    asset = prepare(tmp,tmp/"plugin",src)
    use_test_feed(tmp/"plugin",tmp)
    assert digest(package)==asset["sha256"]
    return asset


def run_case(tmp,exe,asset,name):
    case = tmp/name
    local = case/"user"
    local.mkdir(parents=True)
    package = tmp/asset["filename"]
    hosts = {}
    for who in ("A","B"):
        root = case/who
        root.mkdir()
        host = hosts[who] = host_environment(root,exe)
        host[3].update(LOCALAPPDATA=str(local),RACE_PARTICIPANT=who,TEST_SETUP=str(package),CORIG_SCOPE=tmp.name)
        shutil.copytree(tmp/"plugin",root/"plugin")

    def plugin(who):
        session(case/who,hosts[who],"install_race",case/who/"本体")
        report = json.loads((hosts[who][4]/"race.json").read_bytes())
        assert report["sha256"]==asset["sha256"]
        assert not list((case/who/"temp").glob("corig-setup-*"))
        return report["host"]

    def standalone():
        target = case/"A/本体"
        result = subprocess.run([package,"--path",target,"--data",str(target)+"-data"],
                                cwd=case/"A",env=hosts["A"][3],capture_output=True,timeout=120)
        if name=="failover":
            assert result.returncode and b"intentional registration failure" in result.stderr,result.stderr[-350:]
        else:
            assert result.returncode==0,result.stderr[-350:]

    with ThreadPoolExecutor(max_workers=2) as pool:
        first = pool.submit(plugin,"A") if name=="slow" else pool.submit(standalone)
        # Launch B only after A really holds the lock and has observed no registered installation.
        deadline = time.monotonic()+65
        while not (case/"A.checked").exists():
            if first.done():
                first.result()
                raise RuntimeError("First installer exited early")
            assert time.monotonic()<deadline, "First installer did not obtain the shared lock"
            time.sleep(.05)
        second = pool.submit(plugin,"B")
        first_id,second_id = first.result(),second.result()
    assert second_id and first_id!=second_id
    winner = "B" if name=="failover" else "A"
    selected = case/winner/"本体"
    assert (case/"rolled-back").exists()==(name=="failover")
    assert (local/"registered").read_text("utf8")==str(selected)
    assert list(case.glob("*/本体/installation.json"))==[selected/"installation.json"]
    assert list(case.glob("*/本体/corig.exe"))==[selected/"corig.exe"]
    assert not list(case.rglob("*.corig-lock")) and not (local/".corig-install.lock").exists()
    assert json.loads((selected/"storage.json").read_bytes())["data"]==str(selected)+"-data"
    state = json.loads((selected/"installation.json").read_bytes())
    assert state["versions"]==[asset["version"]] and state["register"]
    wait = float((case/"B.checked").read_text("ascii"))-float((case/"B.started").read_text("ascii"))
    assert wait>=0 and (name!="slow" or wait>10),wait
    doctor = subprocess.check_output([selected/"corig.exe","doctor"],env=hosts["B"][3],cwd=case,timeout=35)
    assert json.loads(doctor)["ok"]
    print("PASS:",name,"winner",winner,"one verified installation; second waited",round(wait,2),"s")
    return dict(case=name,hosts=[p for p in (first_id,second_id) if p],winner=winner,
                installations=1,waitSeconds=round(wait,3),doctor=True,rollback=name=="failover")


def main(dist,exe):
    tmp = evidence.workspace()
    asset = race_kit(tmp,dist)
    cases = [run_case(tmp,exe,asset,name) for name in ("slow","standalone","failover")]
    result = dict(setup=asset,lifecycle=digest(ROOT/"sdk/lifecycle.py"),cases=cases,windowsRegistration=False)
    (tmp/"race.json").write_text(json.dumps(result),"ascii")


if __name__=="__main__":
    main(Path(sys.argv[1]).resolve(),Path(sys.argv[2]).resolve())
