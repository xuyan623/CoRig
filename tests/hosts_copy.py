"""Opt-in offline regression for the reviewed four-application tree, on copies only."""
import hashlib
import json
import os
from pathlib import Path
import shutil
import subprocess
import sys

from evidence import workspace

out=workspace()
kit=Path(sys.argv[1]).resolve(strict=True)
source=Path(sys.argv[2]).resolve(strict=True)
root=out/"hosts"
env=dict(os.environ,CORIG_SCOPE=out.name,CORIG_DATA=str(out/"data"),CORIG_SDK=str(kit/"sdk"),
         PYTHONPATH=str(kit/"sdk"),USERPROFILE=str(out/"user"),LOCALAPPDATA=str(out/"local"))
master=root/"MasterArm/tools/master_debug"
tools=root/"SlaveArm/tools"
lab=tools/"dynamics_lab"
arm=tools/"arm_control"
vr=tools/"vr_simulation"


def hashes():
    return {str(p.relative_to(source)):hashlib.sha256(p.read_bytes()).hexdigest()
            for p in source.rglob("*") if p.is_file() and not p.is_symlink()}


def cli(project,*args):
    result=subprocess.run([kit/"corig.exe",*args],cwd=project,env=env,capture_output=True,timeout=240)
    assert not result.returncode,result.stderr.decode(errors="replace")[-1500:]
    data=json.loads(result.stdout)
    assert data["ok"],str(data)[:1200]
    return data.get("reports",[])


def verify(project,label,*args):
    folder=out/label
    reports=cli(project,"verify",".","--output",folder,*args)
    for r in reports:
        assert not r.get("unverified"),r
    first=next(folder.rglob("*.png"),None)
    if first:shutil.copyfile(first,out/(label+".png"))
    print(label,sum(r.get("pages",0) for r in reports),"views",
          sum(len(r.get("steps",[])) for r in reports),"steps",flush=True)


before=hashes()
try:
    for name in ("MasterArm","SlaveArm","Shared","HostShared"):
        shutil.copytree(source/name,root/name,ignore=shutil.ignore_patterns("__pycache__"))
    # Validate the new public indexed query as a replacement for direct row access.
    history=master/"src/history.py"
    code=history.read_text("utf8")
    start=code.index("        out = []",code.index("    def range_rows("))
    end=code.index("    def tail_rows(",start)
    history.write_text(code[:start]+"        return series.samples(key,start=start,end=end)\n\n"+code[end:],"utf8")
    for script in ("verification/lab/test_lab.py","verification/arm-vr/test_arm_vr_services.py"):
        (root/script).parent.mkdir(parents=True,exist_ok=True)
        shutil.copyfile(source/script,root/script)
    for cwd,test in [(master,"tests/test_master_service.py"),(root,"verification/arm-vr/test_arm_vr_services.py"),
                     (root,"verification/lab/test_lab.py")]:
        subprocess.run([sys.executable,"-B",test],cwd=cwd,env=env,timeout=200,check=True)
    for project in (master,arm,vr,lab):
        cfg=project/"corig.toml"
        cfg.write_text(cfg.read_text("utf8").replace("1.0.0-beta.7",(kit/"VERSION").read_text().strip()),"utf8")
        cli(project,"check",".","--runtime")
    verify(master,"master","--responsive")
    for project in (arm,vr):
        verify(project,project.name,"--responsive","--scenario","running,paused,error")
    verify(lab,"lab","--size","1440x900","--scenario",
           "overview,gravity_ready,gravity_running,gravity_suspended,gravity_completed,dynamics_partial,"
           "dynamics_done,weighing_ready,weighing_trial,torque_passive,torque_control,analysis_done,fault")
    verify(lab,"narrow","--size","960x540","--scenario","gravity_running")
    for project,name in [(master,"preview_navigation"),(arm,"arm_controls"),(vr,"vr_controls")]+[
            (lab,n) for n in "nav_roundtrip gravity_interlocks dynamics_gate weighing_torque analysis_guards analysis_after fault_recovery".split()]:
        scenario={"analysis_after":"analysis_done","fault_recovery":"fault"}.get(name)
        verify(project,name,"--exercise",name,*(["--scenario",scenario] if scenario else []))
finally:
    assert before==hashes()
    print("Original unchanged",len(before),"files")
