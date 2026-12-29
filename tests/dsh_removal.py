"""Two real, private DSH Hosts share one disposable, unregistered installation."""
from concurrent.futures import ThreadPoolExecutor
import json
from pathlib import Path
import shutil
import subprocess
import sys

from dsh_setup import bind_test_bundle
from dsh_sidebar import ROOT, host_environment, session
from evidence import workspace


def main(dist,exe):
    tmp=workspace()
    asset=bind_test_bundle(dist,tmp)
    target,data=tmp/"共享 CoRig",tmp/"用户数据"
    setup=tmp/asset["filename"]
    shutil.copyfile(dist/setup.name,setup)
    hosts={}
    for name in ("A","B"):
        root=tmp/name
        root.mkdir()
        shutil.copytree(tmp/"plugin",root/"plugin")
        host=hosts[name]=host_environment(root,exe)
        host[3].update(TEST_INSTALLATION=str(target),CORIG_SCOPE=tmp.name,CORIG_DATA=str(data))
    env=hosts["A"][3]
    subprocess.run([setup,"--path",target,"--data",data,"--no-register","--first-install-only"],
                   env=env,cwd=tmp,timeout=100,check=True,capture_output=True)
    project=tmp/"工程"
    project.mkdir()
    source=ROOT/"tests/fixtures/handoff/main.py"
    shutil.copyfile(source,project/"main.py")
    recording=project/"data/recordings/keep.csv"
    recording.parent.mkdir(parents=True)
    recording.write_bytes(b"keep")
    def cli(*args):
        return json.loads(subprocess.check_output([target/"corig.exe",*args],env=env,cwd=tmp,timeout=35))
    def exercise(name):
        try:
            session(tmp/name,hosts[name],"removal",target)
        except BaseException:
            (tmp/"aborted").touch()
            raise
    try:
        with ThreadPoolExecutor(max_workers=2) as pool:
            jobs=[pool.submit(exercise,name) for name in hosts]
            for job in jobs: job.result()
        report={name:json.loads((host[4]/"removal.json").read_bytes()) for name,host in hosts.items()}
        assert report["A"]["host"]!=report["B"]["host"]
        assert not (hosts["A"][4]/"executions.log").exists()
        assert (hosts["B"][4]/"executions.log").read_text("ascii").splitlines()==["setup"]
        state=json.loads((target/"installation.json").read_bytes())
        assert not any(state[k] for k in ("register","path","shortcut","skill"))
        assert (project/"main.py").read_bytes()==source.read_bytes() and recording.read_bytes()==b"keep"
        worker=cli("run","--hidden","--managed",project)
        cli("ui","set","ch1_name","afterReinstall","--app",worker["app"])
        assert cli("inspect","--app",worker["app"],"--full")["resources"]["ch1_name"]["value"]=="afterReinstall"
        report.update(reopened=True,recordingKept=True,setupCalls=1,registered=False)
        (tmp/"removal.json").write_text(json.dumps(report,indent=2),"utf8")
        print("PASS: original project edit and saved recording after explicit reinstall")
    finally:
        if (target/"corig.exe").is_file():
            for item in cli("list"): cli("stop","--app",item["app"])


if __name__=="__main__":
    main(Path(sys.argv[1]).resolve(),Path(sys.argv[2]).resolve())
