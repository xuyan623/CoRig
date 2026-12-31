"""Live CLI + Web Host + Chromium, isolated from Desktop and all installed user profiles."""
import json
import os
from pathlib import Path
import shutil
import subprocess
import sys
import time

import evidence
from beta10_b12_verify import which_chrome, which_node
from dsh_discovery import install_test_kit, ROOT, installer
from dsh_bundle import copy_plugin


def inventory(target):
    from hashlib import file_digest
    result = {}
    for entry in target.rglob("*"):
        if entry.is_file():
            with entry.open("rb") as stream:
                result[entry.relative_to(target)] = file_digest(stream, "sha256").hexdigest()
    return result


def isolate(tmp, node):
    env = {k: os.environ[k] for k in ("SystemRoot", "WINDIR", "SystemDrive", "ComSpec", "PATHEXT",
           "PROCESSOR_ARCHITECTURE", "NUMBER_OF_PROCESSORS", "ProgramFiles", "ProgramFiles(x86)",
           "ProgramData") if k in os.environ}
    env["PATH"] = os.pathsep.join([str(Path(node).parent), str(Path(env["SystemRoot"])/"System32"), env["SystemRoot"]])
    for key, sub in dict(DSH_HOME="home", DSH_AGENTS_HOME="agents", USERPROFILE="user", HOME="user",
                         APPDATA="user/Roaming", LOCALAPPDATA="user/Local", TEMP="temp", TMP="temp",
                         XDG_CONFIG_HOME="config", XDG_CACHE_HOME="cache", npm_config_cache="cache",
                         npm_config_store_dir="store", PNPM_HOME="pnpm").items():
        (tmp/sub).mkdir(exist_ok=True, parents=True)
        env[key] = str(tmp/sub)
    env["npm_config_userconfig"] = str(tmp/"user/.npmrc")
    env["ELECTRON_RUN_AS_NODE"] = "1"
    return env


def host_environment(tmp,exe):
    """Build a private CLI environment, including a fresh browser and plugin home."""
    node, browser = which_node(), which_chrome()
    assert node and browser and exe.is_file() and exe.name == "DeepSeek Harness.exe"
    cli = exe.parent / "resources/app.asar/dsh/node_modules/@deepseek-ai/dsh-desktop-host/lib/cli.js"
    command = [str(exe), "--expose-internals", str(cli)]
    env = isolate(tmp, node)
    work = tmp/"workspace"
    work.mkdir()
    version = subprocess.check_output(command + ["--version"], cwd=work, env=env, timeout=20)
    required = json.loads((ROOT/"integrations/dsh/package.json").read_bytes())["engines"]["dsh"]
    # Match the shipping manifest with the Host’s semver, including prereleases.
    check = ("const semver=require(require.resolve('semver',{paths:[process.argv[1]]}));"
             "if(!semver.satisfies(process.argv[2],process.argv[3],{includePrerelease:true})) process.exit(1)")
    subprocess.run([exe, "-e", check, cli.parents[2]/"dsh-plugin-manager", version.decode().strip(), required],
                   cwd=work, env=env, timeout=20, check=True)
    return node,browser,command,env,work


def session(tmp,host,fixture,target,app=""):
    node,browser,command,env,work = host
    profile = tmp/"chromium"
    with subprocess.Popen([browser, "--headless=new", "--no-first-run", "--disable-extensions",
                           "--disable-background-networking", "--window-size=1500,900",
                           "--user-data-dir="+str(profile), "--remote-debugging-port=0", "about:blank"],
                          stderr=subprocess.DEVNULL) as chrome:
        try:
            endpoint = profile/"DevToolsActivePort"
            deadline = time.monotonic() + 15
            while not endpoint.exists() and time.monotonic() < deadline:
                time.sleep(.1)
            port = endpoint.read_text().splitlines()[0]
            subprocess.run([node, ROOT/"tests/dsh_sidebar.mjs", *command, port, app, target/"corig.exe",fixture],
                           env=env, cwd=work, check=True, timeout=150)
        finally:
            if chrome.poll() is None:
                subprocess.run(["taskkill", "/F", "/T", "/PID", str(chrome.pid)], capture_output=True, timeout=10)


def bind_installation(tmp, env, suite):
    """Reuse an isolated release for joint runs; the standalone fixture self-signs."""
    if suite is not None:
        from dsh_setup import bind_test_bundle
        assert suite.resolve()!=ROOT/"dist", "Copy the candidate first"
        bind_test_bundle(suite,tmp)
        target=tmp/"中文 空格"
        runtime=dict(env, CORIG_DATA=str(tmp/"records"), CORIG_SCOPE=tmp.name)
        subprocess.run([suite/"CoRig/corig.exe","install","--path",target,"--data",runtime["CORIG_DATA"],
                        "--no-register"],env=runtime,timeout=90,check=True,capture_output=True)
        state=json.loads((target/"installation.json").read_bytes())
        assert not any(state[k] for k in ("register","shortcut","skill","path"))
        return target,runtime
    kit_tmp = tmp / "kit-build"
    kit_tmp.mkdir()
    target, key, kit_env, _ = install_test_kit(kit_tmp)
    plugin = tmp/"plugin"
    copy_plugin(ROOT/"integrations/dsh", plugin)
    # Test-only publisher substitution in the isolated copy; production has no override.
    source = plugin/"discovery.mjs"
    lines = source.read_text("utf8").splitlines()
    i, = [n for n, line in enumerate(lines) if line.startswith("const publisher =")]
    lines[i] = "const publisher = " + json.dumps(installer.public(key))
    source.write_text(chr(10).join(lines), "utf8")
    return target,kit_env


def main(exe, *, suite=None, lifecycle=False, delivery=False, reopen=False, sessions=False, launcher=False, agent=False, reconnect=False, host_exit=False, retire=False, cross=None):
    tmp = evidence.workspace()
    runtime = host_environment(tmp,exe)
    node,_,command,env,work = runtime
    target,kit_env=bind_installation(tmp,env,suite)
    env.update({k: kit_env[k] for k in ("CORIG_DATA", "CORIG_SCOPE")})
    plugin = tmp/"plugin"
    if retire:
        # Test copy only: the parent closes a private stdin pipe to request real appExit(0).
        # No page-visible exit endpoint and no changes to the installed Host or shipping bundle.
        host = plugin/"index.js"
        body = host.read_text("utf8")
        marker = "  const records = await deliveries(ctx,cli)"
        assert body.count(marker) == body.count("export const inject = [") == 1
        body = body.replace("export const inject = [", 'export const inject = ["appExit", ')
        observer = (ROOT/"tests/fixtures/dsh_session/shutdown.js").read_text("utf8")
        host.write_text(body.replace(marker, marker + chr(10) + observer), "utf8")
        # Hash every installed payload, not the mutable data/cache tree beside the installation.
        baseline = inventory(target)
        assert baseline and (target/"installation.json").is_file()
        (work/"preserve.txt").write_text("user asset", "ascii")
    if delivery or reopen or sessions or agent:
        (tmp/"unrelated").mkdir()
        host = plugin/"index.js"
        body = host.read_text("utf8")
        marker = "  const records = await deliveries(ctx,cli)"
        assert body.count(marker) == 1
        seed = (ROOT/"tests/fixtures/dsh_session/seed.js").read_text("utf8")
        seed = f"const fixtureSessions = {2 if sessions else 1};" + chr(10) + seed
        if delivery:
            seed += chr(10) + (ROOT/"tests/fixtures/dsh_session/delete.js").read_text("utf8")
        if reopen or sessions:
            # Only tests suppress the fallback window. Keep the actual desktop and browser workers.
            needle = '"--sidebar",checked.target'
            assert body.count(needle) == 1
            body = body.replace(needle, '"--hidden",' + needle)
        if agent:
            # Add a test-only invocation seam, and suppress desktop fallback in this copy only.
            body = body.replace('export const inject = [', 'export const inject = ["agents", ')
            marker_call = "      const input = await body(req)"
            fixture_calls = (ROOT/"tests/fixtures/dsh_session/invoke.js").read_text("utf8")
            assert body.count(marker_call) == 1
            body = body.replace(marker_call, marker_call + chr(10) + fixture_calls)
            module = plugin/"agent.mjs"
            text = module.read_text("utf8")
            assert text.count('"--reuse"') == 1
            module.write_text(text.replace('"--reuse"', '"--hidden","--reuse"'), "utf8")
        host.write_text(body.replace(marker, marker + chr(10) + seed), "utf8")
    if sessions or agent:
        # Only the fixture changes conversations. The production client has no navigation service.
        manifest = plugin/"package.json"
        package = json.loads(manifest.read_text("utf8"))
        package["dsh"]["client"]["inject"].append("@deepseek-ai/dsh-client-ui-workspace")
        manifest.write_text(json.dumps(package), "utf8")
        client = plugin/"client.js"
        text = client.read_text("utf8")
        assert "openSession" not in text and "uiWorkspace" not in text
        hook = "window.openFixtureSession = id => ctx.uiWorkspace.openSession(id);"
        slot = "const registry = new Map()"
        assert text.count(slot) == text.count('inject:["slots",') == 1
        text = text.replace('inject:["slots",', 'inject:["slots","uiWorkspace",')
        client.write_text(text.replace(slot, slot + chr(10) + hook), "utf8")
    if launcher or delivery:
        # The preview switch exists only in this throwaway client.
        client = plugin/"client.js"
        body = client.read_text("utf8")
        hook = "const registry = new Map()"
        assert body.count(hook) == 1
        client.write_text(body.replace(hook, hook + "\n    window.previewTheme = id => ctx.theme.setTheme(id)"), "utf8")
    if launcher:
        # The isolated Host records creation events; the test never calls session/create.
        host = plugin/"index.js"
        body = host.read_text("utf8")
        marker = "  const records = await deliveries(ctx,cli)"
        assert body.count(marker) == 1
        watch = ('  ctx.on("session/created",()=>writeFileSync(' + json.dumps(str(tmp/"created.log")) + ',"session"))')
        host.write_text('import {writeFileSync} from "node:fs"\n' + body.replace(marker, marker + chr(10) + watch), "utf8")
    with (plugin/"cordis.patch.yml").open("a", encoding="utf8") as patch:
        print("      config:", "        installation: " + json.dumps(target.as_posix()), sep=chr(10), file=patch)
    # Only the throwaway Host installs this package, through its own plugin manager.
    fixture = "dsh_exit" if lifecycle else "handoff"
    shutil.copyfile(ROOT/"tests/fixtures"/fixture/"main.py", work/"main.py")
    if agent:
        shutil.copyfile(work/"main.py",tmp/"unrelated/main.py")

    def corig(*args):
        output = subprocess.check_output([target/"corig.exe", *args], cwd=work, env=kit_env, timeout=35)
        return json.loads(output)

    if reconnect:
        kit_env["HANDOFF_HOLD_LOG"] = str(work/"hold.log")
    if cross:
        kit_env["HANDOFF_RECORD"] = str(tmp)
    before = corig("run", "--hidden", "--managed", work)
    app = before["app"]
    try:
        corig("ui", "set", "ch1_name", "fromDesktop", "--app", app)
        assert corig("list")[0]["app"] == app
        if cross:
            from cross_host import exercise
            # Only the original process writes the recording.
            kit_env.pop("HANDOFF_RECORD")
            return exercise(tmp,runtime,target,app,cross)
        if launcher:
            history = Path(env["CORIG_DATA"])/"config/projects.toml"
            assert not history.exists()
            history.write_text('[[projects]]\npath = ' + json.dumps(str(work)) + '\nfavorite = false\n', "utf8")
        case = ("retire" if retire else "host_exit" if host_exit else "reconnect" if reconnect else
                "agent" if agent else "launcher" if launcher else "sessions" if sessions else
                "reopen" if reopen else "delivery" if delivery else fixture)
        session(tmp,runtime,case,target,app)
        if launcher:
            assert not (tmp/"created.log").exists()
            assert [r["app"] for r in corig("list")] == [app]
            pending = corig("launcher", "--web")
            assert pending["surface"] == "pending" and not pending["host"] and not pending["visible"]
            deadline = time.monotonic() + 22
            while time.monotonic() < deadline and any(row["app"] == pending["app"] for row in corig("list")):
                time.sleep(.5)
            assert [r["app"] for r in corig("list")] == [app]
            print("PASS: no session created and unattached launcher expired without a desktop surface")
            return
        if reopen or agent:
            assert not corig("list")
            return
        if lifecycle:
            events = (work/"events.log").read_text("ascii").splitlines()
            assert events == [f"{before['pid']} {name}" for name in ("start", "refuse", "allow", "cleanup")] + [
                f"{events[-1].split()[0]} {name}" for name in ("start", "allow", "cleanup")], events
            (tmp/"lifecycle.json").write_text(json.dumps(events), "ascii")
            print("PASS: default, refused and desktop-policy close, exactly one cleanup per application")
            return
        deadline = time.monotonic() + 12
        while time.monotonic() < deadline:
            after = corig("status", "--app", app)
            if after["surface"] == "desktop":
                break
            time.sleep(.1)
        assert after["pid"] == before["pid"] and after["surface"] == "desktop" and not after["visible"]
        # Extra detach/reattach pair on full document reload, followed by Host exit.
        assert after["generation"] == (7 if host_exit else 5 if retire else 4 if reconnect else 3), after
        expected = "afterRecovery" if reconnect else "afterBClosed" if sessions else "fromDSH"
        assert corig("inspect", "--app", app, "--full")["resources"]["ch1_name"]["value"] == expected
        if retire:
            assert (work/"retirement.log").read_text("ascii").splitlines() == [
                "mounted", "disposed", "mounted", "request", "disposed"]
            assert inventory(target) == baseline, "Plugin lifecycle modified the shared installation"
            assert (work/"main.py").read_bytes() == (ROOT/"tests/fixtures/handoff/main.py").read_bytes()
            assert (work/"preserve.txt").read_text("ascii") == "user asset"
            assert "view-owner" in corig("capabilities")["host"]["features"]
            result = json.loads((tmp/"retirement.json").read_text("utf8"))
            result.update(files_unchanged=len(baseline), project_preserved=True)
            (tmp/"retirement.json").write_text(json.dumps(result), "utf8")
            print("PASS: shared installation byte-identical and independent app usable after plugin removal and Host exit")
        if delivery:
            subprocess.run([node, ROOT/"tests/dsh_sidebar.mjs", *command, "0", app, target/"corig.exe", "restore"],
                           env=env, cwd=work, check=True, timeout=65)
            assert (work/"main.py").read_bytes() == (ROOT/"tests/fixtures/handoff/main.py").read_bytes()
            assert corig("status", "--app", app)["pid"] == before["pid"]
        print("PASS: DSH sidebar -> Python state -> hidden desktop", after["pid"])
    finally:
        if lifecycle:
            (work/"allow").touch()
        for row in corig("list"):
            if launcher or row["app"] == app or ((cross or retire or delivery or lifecycle or reopen or sessions or agent) and row.get("managed")):
                corig("stop", "--app", row["app"])


if __name__ == "__main__":
    main(Path(sys.argv[1]))
