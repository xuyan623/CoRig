"""Run only signed local CoRig and bundled offline fixtures in a disposable VS Code profile."""
import csv
import hashlib
import json
import os
from pathlib import Path
import shutil
import subprocess
import sys
from evidence import workspace

ROOT = Path(__file__).resolve().parents[1]


def main(code, package=None):
    assert code.is_absolute() and code.is_file() and code.name == "Code.exe"
    tmp = workspace()
    extension = ROOT/"integrations/vscode"
    project = tmp/"work"/"中文 工程"
    project.mkdir(parents=True)
    shutil.copyfile(ROOT/"tests/fixtures/handoff/main.py", project/"main.py")
    guard = project.parent/"guard"
    guard.mkdir()
    shutil.copyfile(ROOT/"tests/fixtures/dsh_exit/main.py",guard/"main.py")
    # A second root can alias the same project; a junction beyond both roots must be rejected.
    second = tmp/"second"
    second.mkdir()
    outside = tmp/"outside"
    outside.mkdir()
    shutil.copyfile(project/"main.py",outside/"main.py")
    workspace_file = tmp/"multi.code-workspace"
    workspace_file.write_text(json.dumps({"folders":[{"path":"work"},{"path":"second"}]}),"utf8")
    profile = tmp/"profile"
    (profile/"User").mkdir(parents=True)
    (profile/"User/settings.json").write_text(json.dumps({
        "workbench.startupEditor":"none", "extensions.autoUpdate":False,
        "update.mode":"none", "telemetry.telemetryLevel":"off", "chat.disableAIFeatures":True,
    }),"utf8")
    env = {k:v for k,v in os.environ.items() if not k.startswith(("CORIG_","VSCODE_","ELECTRON_"))}
    env.update(CORIG_SCOPE=tmp.name,CORIG_DATA=str(tmp/"records"),HANDOFF_RECORD=str(tmp),
               TEMP=str(tmp),TMP=str(tmp),APPDATA=str(tmp/"roaming"),LOCALAPPDATA=str(tmp/"local"))
    if package:
        assert package.is_file() and package.suffix==".vsix"
        cli=[p for p in [code.parent/"resources/app/out/cli.js",*code.parent.glob("*/resources/app/out/cli.js")] if p.is_file()]
        assert len(cli)==1, cli
        flags=[code,cli[0],"--extensions-dir",tmp/"extensions","--user-data-dir",profile]
        cli_env=dict(env,ELECTRON_RUN_AS_NODE="1")
        def invoke(*args):
            result=subprocess.run([*flags,*args],env=cli_env,timeout=60,cwd=tmp,check=True,stdout=subprocess.PIPE)
            return result.stdout.decode("utf8",errors="replace")
        print(invoke("--install-extension",package))
        assert "xuyan623.corig@0.1.0" in invoke("--list-extensions","--show-versions").lower()
        extension,=(tmp/"extensions").glob("xuyan623.corig-*")
        for relative in ("out/extension.cjs","out/page/adapter.js","out/mark.svg"):
            assert (extension/relative).read_bytes()==(ROOT/"integrations/vscode"/relative).read_bytes()
        (tmp/"package.json").write_text(json.dumps(dict(sha256=hashlib.sha256(package.read_bytes()).hexdigest())),"ascii")
    # Isolate discovery data, not trust: the extension must still verify the installed publisher.
    with (tmp/"output.log").open("wb") as log:
        run = subprocess.run([code,"--user-data-dir",profile,"--extensions-dir",tmp/"extensions",
            "--disable-extensions","--disable-workspace-trust","--skip-welcome","--skip-release-notes",
            "--disable-updates","--disable-telemetry","--new-window",
            "--extensionDevelopmentPath="+str(extension),
            "--extensionTestsPath="+str(ROOT/"tests/vscode_host.cjs"),workspace_file],
            env=env,cwd=tmp,stdout=log,stderr=subprocess.STDOUT,timeout=125)
    output=(tmp/"output.log").read_text("utf8",errors="replace")
    if run.returncode or not (tmp/"result.json").exists():
        (tmp/"host.txt").write_text(output[-12000:],"utf8")
    print(output[-1800:])
    assert run.returncode==0 and (tmp/"result.json").exists(), run.returncode
    report=json.loads((tmp/"result.json").read_text("utf8"))
    index=verify_recording(tmp)
    if package:
        print(invoke("--uninstall-extension","xuyan623.corig"))
        assert "xuyan623.corig" not in invoke("--list-extensions").lower()
    print(json.dumps(dict(report,recorded=index),ensure_ascii=False))


def verify_recording(tmp):
    produced=json.loads((tmp/"producer.json").read_text("utf8"))
    assert produced["written"]==produced["produced"] and produced["dropped"]==0, produced
    assert not produced["error"] and not produced["pending"], produced
    with (tmp/"record.csv").open(encoding="utf8",newline="") as f:
        rows=csv.reader(f)
        assert len(next(rows))==18
        for index,row in enumerate(rows,1):
            assert len(row)==18 and int(row[0])==index, index
        assert index==produced["produced"], (index,produced)
    return index


if __name__=="__main__":
    main(Path(sys.argv[1]),Path(sys.argv[2]).resolve() if len(sys.argv)>2 else None)
