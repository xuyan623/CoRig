"""Two live disposable Hosts, distinct workspaces, one verified per-user installation."""
from base64 import b64encode
from concurrent.futures import ThreadPoolExecutor
from contextlib import contextmanager
from hashlib import sha512
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from io import BytesIO
import json
from pathlib import Path
import shutil
import subprocess
import sys
import tarfile
from threading import Thread

from dsh_setup import bind_test_bundle
from dsh_sidebar import ROOT, host_environment, inventory, session
from evidence import workspace


def instrument(plugin,version):
    """Observe both halves of a real local Bundle change. Never enable network in this fixture."""
    manifest = plugin/"package.json"
    meta = json.loads(manifest.read_bytes())
    meta["version"] = version
    manifest.write_text(json.dumps(meta),"utf8")
    host = plugin/"index.js"
    code = host.read_text("utf8")
    marker = "  const records = await deliveries(ctx,cli)"
    assert code.count(marker)==1
    observer = [marker,'  const {appendFileSync} = await import("node:fs")',
                '  const log = event=>appendFileSync("mounted.log",event+" '+version+'\\n")',
                '  ctx.effect(()=>{log("mount");return ()=>log("dispose")})']
    host.write_text(code.replace(marker,chr(10).join(observer)),"utf8")
    client = plugin/"client.js"
    code = client.read_text("utf8")
    icon = '"data-corig-launcher-icon":""'
    assert code.count(icon)==1
    client.write_text(code.replace(icon,icon+',"data-test-version":"'+version+'"'),"utf8")
    for name,marker in [("setup.mjs","async function request(url,signal,size) {"),
                        ("upgrade.mjs","async function update(root,check) {")]:
        module = plugin/name
        text = module.read_text("utf8")
        assert text.count(marker)==1
        guard = ' await (await import("node:fs/promises")).appendFile("forbidden.log","network"); throw Error("unexpected download")'
        module.write_text(text.replace(marker,marker+guard),"utf8")


@contextmanager
def registry(tmp,env):
    """Serve only the generated test packages. No publication or public registry fallback."""
    paths = {}
    fetched = []

    class Feed(BaseHTTPRequestHandler):
        def do_GET(self):
            route = self.path.partition("?")[0]
            if route not in paths:
                self.send_error(404)
                return
            fetched.append(route)
            body = paths[route]
            self.send_response(200)
            self.send_header("Content-Type","application/octet-stream" if route.endswith(".tgz") else "application/json")
            self.send_header("Content-Length",str(len(body)))
            self.end_headers()
            self.wfile.write(body)

    with ThreadingHTTPServer(("127.0.0.1",0),Feed) as server:
        url = f"http://127.0.0.1:{server.server_port}/"
        versions = {}
        for version in ("0.1.0","0.1.5","0.2.0","0.3.0"):
            package = shutil.copytree(tmp/"plugin",tmp/version)
            instrument(package,version)
            manifest = package/"package.json"
            meta = json.loads(manifest.read_bytes())
            if version=="0.3.0":
                meta["engines"]["dsh"] = ">=999.0.0"
                manifest.write_text(json.dumps(meta),"utf8")
            if version=="0.1.5":
                # This version needs an extension point absent from this Host. Let the
                # manager itself fail activation and restore the actual previous package.
                module = package/"index.js"
                text = module.read_text("utf8")
                marker = "export const inject = ["
                assert text.count(marker)==1
                module.write_text(text.replace(marker,marker+'"corigFutureViews", '),"utf8")
            data = BytesIO()
            with tarfile.open(fileobj=data,mode="w:gz") as archive:
                archive.add(package,arcname="package")
            route = f"/dsh-corig/-/dsh-corig-{version}.tgz"
            paths[route] = data.getvalue()
            integrity = b64encode(sha512(paths[route]).digest()).decode("ascii")
            meta["dist"] = dict(tarball=url+route[1:],integrity="sha512-"+integrity)
            versions[version] = meta
        paths["/dsh-corig"] = json.dumps({"name":"dsh-corig","versions":versions,
                                         "dist-tags":{"latest":"0.2.0"}}).encode()
        env.update(TEST_REGISTRY=url,npm_config_registry=url,npm_config_auto_install_peers="false",
                   npm_config_fetch_retries="0",npm_config_update_notifier="false")
        thread = Thread(target=server.serve_forever)
        thread.start()
        try:
            yield fetched
        finally:
            server.shutdown()
            thread.join()


def main(dist,exe):
    tmp = workspace()
    asset = bind_test_bundle(dist,tmp)
    target,data = tmp/"本体",tmp/"数据"
    hosts = {}
    for name in ("A","B"):
        root = tmp/name
        root.mkdir()
        host = hosts[name] = host_environment(root,exe)
        host[3].update(TEST_INSTALLATION=str(target),CORIG_SCOPE=tmp.name,CORIG_DATA=str(data))
        shutil.copyfile(ROOT/"tests/fixtures/handoff/main.py",host[4]/"main.py")
        if name=="B":
            instrument(shutil.copytree(tmp/"plugin",root/"plugin"),"0.1.0")
    # Copy before launching; never run a live worker or installer out of the release directory.
    setup = tmp/asset["filename"]
    shutil.copyfile(dist/setup.name,setup)
    env = hosts["A"][3]
    subprocess.run([setup,"--path",target,"--data",data,"--no-register","--first-install-only"],
                   env=env,cwd=tmp,timeout=100,check=True,capture_output=True)
    state = json.loads((target/"installation.json").read_bytes())
    assert not any(state[k] for k in ("register","skill","path","shortcut"))
    baseline = inventory(target)
    assert baseline and state["versions"]==[asset["version"]]

    def cli(*args):
        return json.loads(subprocess.check_output([target/"corig.exe",*args],env=env,cwd=tmp,timeout=45))

    workers = {}
    try:
        for name,host in hosts.items():
            worker = workers[name] = cli("run","--hidden","--managed",host[4])
            cli("ui","set","ch1_name","fromDesktop","--app",worker["app"])
        assert len({worker["pid"] for worker in workers.values()})==2
        # Start both hidden desktops serially. Only the live browser sessions overlap.
        def exercise(name):
            try:
                session(tmp/name,hosts[name],"profiles",target,workers[name]["app"])
            except BaseException:
                (tmp/"aborted").touch()
                raise

        with registry(tmp,hosts["A"][3]) as fetched, ThreadPoolExecutor(max_workers=2) as pool:
            jobs = [pool.submit(exercise,name) for name in hosts]
            for job in jobs:
                job.result()
        archives = [f for f in fetched if f.endswith(".tgz")]
        # A restore can use the existing pnpm cache. No tarball for the incompatible version.
        assert list(dict.fromkeys(archives))==[f"/dsh-corig/-/dsh-corig-{v}.tgz"
                                             for v in ("0.1.0","0.1.5","0.2.0")],archives
        reports = {}
        for name,host in hosts.items():
            work = host[4]
            assert not (work/"executions.log").exists() and not (work/"forbidden.log").exists()
            report = reports[name] = json.loads((work/"report.json").read_bytes())
            assert report["pid"]==workers[name]["pid"]
            assert (work/"main.py").read_bytes()==(ROOT/"tests/fixtures/handoff/main.py").read_bytes()
        assert reports["A"]["host"] != reports["B"]["host"]
        assert {row["app"] for row in cli("list")}=={w["app"] for w in workers.values()}
        assert inventory(target)==baseline
        result = dict(profiles=reports,setup=asset,filesUnchanged=len(baseline),
                      pluginArchives=archives,
                      pluginSetupCalls=0,coreDownloads=0,registered=False)
        print("PASS: two isolated Hosts, shared verified installation unchanged, no core downloads")
    finally:
        for row in cli("list"):
            cli("stop","--app",row["app"])
    assert not cli("list")
    (tmp/"profiles.json").write_text(json.dumps(result),"ascii")


if __name__=="__main__":
    main(Path(sys.argv[1]).resolve(),Path(sys.argv[2]).resolve())
