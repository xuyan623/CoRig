"""Use an isolated local candidate. No system registration, user-level skills or shortcuts."""
import json
import os
from pathlib import Path
import shutil
import subprocess
import sys
from evidence import workspace

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0,str(ROOT/"tools"))
from dsh_bundle import copy_sources, prepare


def use_test_feed(plugin, dist):
    """Route metadata only to the signed fixture. No production URL or key override."""
    module = plugin/"setup.mjs"
    code = module.read_text("utf8")
    receipt = (dist/"setup.json").read_bytes()
    version = (dist/"CoRig/VERSION").read_text("ascii").strip()
    entry = dict(tag_name="v"+version,draft=False,prerelease="-" in version,
                 assets=[dict(name="setup.json"),dict(name=f"CoRig-{version}-win-x64-Setup.exe")])
    marker = "async function metadata(url,signal,limit) {"
    assert code.count(marker)==1
    answers = [marker,
               f'  if (url.origin===api) return Buffer.from({json.dumps(json.dumps([entry]))})',
               f'  if (url.pathname.endsWith("/setup.json")) return Buffer.from({json.dumps(receipt.decode("ascii"))})',
               '  throw Error("Unexpected metadata request")']
    module.write_text(code.replace(marker,chr(10).join(answers)),"utf8")


def bind_test_bundle(dist,tmp):
    """Bind a test-only publisher, discovery and non-registering installer in a private copy."""
    src = tmp/"src"
    copy_sources(ROOT/"integrations/dsh",src)
    try:
        prepare(dist,tmp/"wrong-publisher",src)
    except ValueError as exc:
        assert "Unexpected Setup publisher" in str(exc), exc
    else:
        raise AssertionError("Only use a test-signed kit for this fixture")
    # Replace the publisher and the registry read in this test copy only. The production
    # file/signature checks remain identical. Never let the fixture opt into user registration.
    key = (dist/"CoRig/update.pub").read_text("ascii").strip()
    disc = src/"discovery.mjs"
    lines = disc.read_text("utf8").splitlines()
    for i,line in enumerate(lines):
        if line.startswith("const publisher ="):
            lines[i] = "const publisher = " + json.dumps(key)
        if line.startswith("async function registeredRoots()"):
            lines[i] += (' if (process.env.TEST_INSTALLATION) { const root = process.env.TEST_INSTALLATION;'
                         ' try { await (await import("node:fs/promises")).access(path.join(root,"installation.json"));'
                         ' return [root] } catch { return [] } } return process.env.TEST_ROOT ? [process.env.TEST_ROOT] : []')
    disc.write_text(chr(10).join(lines),"utf8")
    setup = src/"setup.mjs"
    code = setup.read_text("utf8")
    switch = 'const firstOnly = ["--first-install-only"]'
    assert code.count(switch) == 1
    # Count actual Setup calls, including failed launches, inside the private plugin.
    launch = "      await promisify(execFile)(file,flags,"
    assert code.count(launch) == 1
    code = code.replace(launch, '      await (await import("node:fs/promises")).appendFile("executions.log","setup\\n")' + chr(10) + launch)
    setup.write_text(code.replace(switch, switch[:-1]+', "--no-register"]'),"utf8")
    asset = prepare(dist,tmp/"plugin",src)
    use_test_feed(tmp/"plugin",dist)
    return asset


def run(dist, exe=None, online=None):
    tmp = workspace()
    attempts = []
    target = tmp/"应用 CoRig"
    data = tmp/"采集 记录"
    local = tmp/"local"
    local.mkdir()
    asset = bind_test_bundle(dist,tmp)
    shutil.copyfile(dist/"setup.json",tmp/"setup.json")
    package = tmp/asset["filename"]
    shutil.copyfile(dist/package.name,package)
    env = {k:v for k,v in os.environ.items() if not k.startswith(("CORIG_","TEST_ROOT","NODE_OPTIONS"))}
    env.update(USERPROFILE=str(tmp),LOCALAPPDATA=str(local),APPDATA=str(local),TMP=str(tmp),TEMP=str(tmp),
               CORIG_SCOPE=tmp.name, PYTHONDONTWRITEBYTECODE="1")
    if exe:
        from dsh_sidebar import host_environment, session
        host = host_environment(tmp,exe)
        host[3].update(CORIG_SCOPE=tmp.name, TEST_INSTALLATION=str(target))
        if online:
            attempts = online(tmp,host,target,asset)
        else:
            shutil.copyfile(package,tmp/"damaged.exe")
            with (tmp/"damaged.exe").open("r+b") as stream:
                stream.write(b"XX")
            session(tmp,host,"guide",target)
        assert not list((tmp/"temp").glob("corig-setup-*"))
    else:
        subprocess.run(["node",ROOT/"tests/dsh_setup.mjs",target,data,package],cwd=tmp,check=True,env=env,timeout=160)
    state = json.loads((target/"installation.json").read_text("utf8"))
    assert not any(state[k] for k in ("register","path","shortcut","skill"))
    assert not (tmp/".agents").exists()
    assert json.loads((target/"storage.json").read_text("utf8"))["data"] == str(data)
    args = [target/"corig.exe","doctor"]
    assert json.loads(subprocess.check_output(args,env=env,cwd=tmp,timeout=30))["ok"]
    # A stale plan must not upgrade even if the destination changed after the Host check.
    stale = subprocess.run([package,"--path",target,"--data",data,"--no-register","--first-install-only"],
                           env=env,cwd=tmp,timeout=80,capture_output=True)
    assert stale.returncode and b"Installation target changed" in stale.stderr, stale.stderr[-500:]
    assert not list(tmp.glob("corig-setup-*"))
    log = (tmp/"workspace" if exe else tmp)/"executions.log"
    calls = log.read_text("ascii").splitlines()
    assert calls == ["setup"]
    (tmp/"setup.json").write_text(json.dumps(dict(asset,doctor=True,staleRefused=True,
        userIntegration=False,offline=not online,wrongBytesRefused=True,launcher=bool(exe),
        reused=not exe,attempts=attempts,setupCalls=len(calls))),"ascii")
    print("PASS: actual Setup installed a verified core without global integration; stale install refused")


if __name__ == "__main__":
    run(Path(sys.argv[1]).resolve())
