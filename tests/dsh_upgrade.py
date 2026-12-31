"""Exercise the plugin against real signed, synthetic revisions, without a registry or network feed."""
import json
from pathlib import Path
import shutil
import subprocess
import sys

import evidence
from dsh_discovery import ROOT, install_test_kit, installer
from dsh_sidebar import host_environment, session
from dsh_bundle import copy_plugin


def feed(folder, kit, key, api):
    """Only the core changes; do not even supply unchanged archives to the updater."""
    folder.mkdir()
    (kit/"VERSION").write_text(api["version"],"ascii")
    (kit/"api/capabilities.json").write_text(json.dumps(api),"ascii")
    parts = installer.components(kit,folder,key)
    for name in parts.keys() - {"core"}:
        archive = folder/(name+".zip")
        assert archive.resolve().parent == folder and folder.parent.name.startswith("test-dsh_upgrade-")
        archive.unlink()
    return parts["core"]["size"]


def main(exe):
    tmp = evidence.workspace()
    host = host_environment(tmp,exe)
    base = tmp/"base"
    base.mkdir()
    old = "1.0.0-beta.1"
    target,key,env,api = install_test_kit(base,legacy=old)
    env["CORIG_SCOPE"] = tmp.name
    host[3].update({k:env[k] for k in ("CORIG_SCOPE","CORIG_DATA")})
    current = api["version"]
    size = feed(tmp/"feed",base/"kit",key,api)
    future = "99.0.0"
    feed(tmp/"future",base/"kit",key,dict(api,version=future,host=dict(api["host"],protocol=2)))
    # A separately signed candidate passes doctor but misreports --version after the
    # real pointer/launcher swap. Never modify the installed tree to simulate recovery.
    sys.path.insert(0,str(ROOT/"sdk"))
    from branding import stamp
    broken = "98.0.0"
    stamp(base/"kit/corig.exe",dict(name="CoRig",version=broken),base/"kit")
    assert (base/"kit/corig.exe").read_bytes() != (target/"corig.exe").read_bytes()
    cli = base/"kit/sdk/cli.py"
    text = cli.read_text("utf8")
    marker = 'action="version",version="CoRig "'
    assert text.count(marker)==1
    cli.write_text(text.replace(marker,marker.replace("CoRig ","Bad probe ")),"utf8")
    feed(tmp/"broken",base/"kit",key,dict(api,version=broken))
    plugin = tmp/"plugin"
    copy_plugin(ROOT/"integrations/dsh",plugin)
    # Only the scratch Host trusts this run’s key and uses the local signed feed.
    disc = plugin/"discovery.mjs"
    lines = disc.read_text("utf8").splitlines()
    i, = [n for n,line in enumerate(lines) if line.startswith("const publisher =")]
    lines[i] = "const publisher = " + json.dumps(installer.public(key))
    disc.write_text(chr(10).join(lines),"utf8")
    with (plugin/"cordis.patch.yml").open("a",encoding="utf8") as patch:
        print("      config:", "        installation: " + json.dumps(target.as_posix()),sep=chr(10),file=patch)
    module = plugin/"upgrade.mjs"
    code = module.read_text("utf8")
    marker = "  const {stdout} = await promisify(execFile)"
    assert code.count(marker)==1
    inject = ['  args.push("--source",'+json.dumps(str(tmp/"feed"))+')',
              '  await (await import("node:fs/promises")).appendFile("updates.log",check?"check\\n":"apply\\n")',marker]
    module.write_text(code.replace(marker,chr(10).join(inject)),"utf8")
    work = tmp/"workspace"
    shutil.copyfile(ROOT/"tests/fixtures/handoff/main.py",work/"main.py")
    sample = Path(env["CORIG_DATA"])/"采集.bin"
    sample.parent.mkdir(exist_ok=True,parents=True)
    sample.write_bytes(bytes(range(256)))
    config = dict(old=old,current=current,future=future,bytes=size)
    (work/"expected.json").write_text(json.dumps(config),"ascii")

    def corig(*args):
        return json.loads(subprocess.check_output([target/"corig.exe",*args],env=env,cwd=work,timeout=45))

    worker = corig("run","--hidden","--managed",work)
    try:
        session(tmp,host,"upgrade",target,worker["app"])
        assert corig("doctor")["version"]==current
        assert corig("status","--app",worker["app"])["pid"]==worker["pid"]
        assert sample.read_bytes()==bytes(range(256))
        assert json.loads((target/"installation.json").read_text("utf8"))["channel"]=="beta"
        calls = (work/"updates.log").read_text("ascii").splitlines()
        assert calls.count("apply")==2,calls
        result = json.loads((work/"outcome.json").read_text("ascii"))
        result.update(config,pid=worker["pid"],dataPreserved=True,invocations=calls)
        (tmp/"upgrade.json").write_text(json.dumps(result),"ascii")
    finally:
        for row in corig("list"):
            corig("stop","--app",row["app"])


if __name__=="__main__":
    main(Path(sys.argv[1]).resolve())
