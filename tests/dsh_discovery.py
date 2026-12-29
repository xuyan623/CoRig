"""Build, sign, install and verify a throwaway Windows kit, without HKCU or global integration."""
import argparse
import json
import os
from pathlib import Path
import shutil
import subprocess
import sys
from tempfile import TemporaryDirectory

from cryptography.hazmat.primitives.asymmetric import ec

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "tools"))
import workspace
import authoring
import installer


def install_test_kit(tmp, *, legacy=None):
    kit, target = tmp / "kit", tmp / "中文 空格"
    data = tmp / "records"
    env = dict(os.environ, CORIG_DATA=str(data), CORIG_SCOPE="dsh-test-" + tmp.name,
               TEMP=str(tmp), TMP=str(tmp), LOCALAPPDATA=str(tmp / "local"), PYTHONDONTWRITEBYTECODE="1")
    workspace.release.publish(kit, None)
    (kit / "web/corig.mjs").write_bytes(workspace.bundle_view().encode("utf8"))
    api = authoring.execute(argparse.Namespace(op="capabilities"), None, None, None)
    (kit / "api").mkdir()
    advertised = dict(api)
    if legacy:
        # Synthetic signed pre-view kit. Keep the same real updater and runtime.
        advertised.pop("host")
        advertised["version"] = legacy
        (kit/"VERSION").write_text(legacy,"ascii")
    (kit / "api/capabilities.json").write_text(json.dumps(advertised), "ascii")
    key = ec.generate_private_key(ec.SECP256R1())
    publisher = installer.public(key)
    (kit / "update.pub").write_text(publisher, "ascii")
    installer.components(kit, tmp, key)
    shutil.copyfile(tmp / "update.json", kit / "update.json")
    args = [kit / "corig.exe", "install", "--path", target, "--data", data, "--no-register"]
    answer = subprocess.run(args, env=env, capture_output=True, timeout=90)
    assert not answer.returncode, answer.stderr[-1000:]
    state = json.loads((target / "installation.json").read_text("utf8"))
    assert not any(state[k] for k in ("register", "shortcut", "skill", "path"))
    check = subprocess.check_output([target / "corig.exe", "capabilities"], env=env, timeout=20)
    if legacy:
        assert json.loads(check) == advertised and "host" not in advertised
    else:
        assert json.loads(check)["host"] == api["host"]
    return target, key, env, api


def exercise(tmp):
    target, key, env, api = install_test_kit(tmp)
    publisher = installer.public(key)
    kit = tmp / "kit"
    state = json.loads((target / "installation.json").read_text("utf8"))
    project = tmp / "project"
    project.mkdir()
    script = project / "main.py"
    script.write_text("raise RuntimeError('must not import')", "utf8")
    # Project inspection must not execute the entry file, even for a custom icon.
    def identity(*args):
        return json.loads(subprocess.check_output([target/"corig.exe", "identity", *args], env=env, timeout=15))
    assert identity(project)["icon"] == "builtin"
    from base64 import b64decode
    from hashlib import sha256
    icon = b64decode(identity("--icons", "builtin")["builtin"], validate=True)
    (project/"project.ico").write_bytes(icon)
    manifest = project/"corig.toml"
    manifest.write_text('[app]\nname="Test project"\nicon="project.ico"\n', "utf8")
    expected = sha256(icon).hexdigest()
    assert identity(project) == dict(entry=str(script), name="Test project", title=None, icon=expected)
    assert b64decode(identity("--icons", expected)[expected]) == icon
    manifest.write_text("", "utf8")
    def resolve():
        return subprocess.run([target/"corig.exe", "runtime", "resolve", project], env=env,
                              capture_output=True, timeout=15)
    metadata = target/"installation.json"
    original = metadata.read_bytes()
    info = json.loads(resolve().stdout)
    assert info == dict(entry=str(script), version=api["version"], pinned=False), info
    script.write_text("# corig-runtime: " + api["version"] + chr(10) + script.read_text("utf8"), "utf8")
    assert json.loads(resolve().stdout)["pinned"]
    script.write_text("# corig-runtime: 9.9.9", "utf8")
    assert resolve().returncode and original == metadata.read_bytes()
    historical = "1.0.0-beta.1"
    (kit/"VERSION").write_text(historical, "ascii")
    api.pop("host")
    api["version"] = historical
    (kit/"api/capabilities.json").write_text(json.dumps(api), "ascii")
    feed = tmp / "historical"
    feed.mkdir()
    installer.components(kit, feed, key)
    shutil.copyfile(feed/"update.json", kit/"update.json")
    shutil.copytree(kit, target/"versions"/historical)
    state["versions"].append(historical)
    metadata.write_text(json.dumps(state), "ascii")
    script.write_text("# corig-runtime: " + historical, "utf8")
    assert json.loads(resolve().stdout)["version"] == historical
    refused = subprocess.run([target/"corig.exe", "run", "--hidden", "--managed", project],
                             env=env, capture_output=True, timeout=15)
    assert refused.returncode and b"Runtime changed" in refused.stderr, refused.stderr
    subprocess.run(["node", ROOT/"tests/dsh_discovery.mjs", target, publisher], check=True, env=env, timeout=90)


if __name__ == "__main__":
    scratch = ROOT / "build/tmp"
    scratch.mkdir(exist_ok=True, parents=True)
    if scratch.resolve() != scratch:
        raise ValueError("Tests require an ordinary local build tree")
    with TemporaryDirectory(dir=scratch) as work:
        exercise(Path(work))
