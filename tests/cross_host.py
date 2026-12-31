"""Exercise DSH and VS Code against one temporary signed installation, never HKCU."""
import json
from pathlib import Path
import shutil
import subprocess
import sys
import time

from dsh_sidebar import ROOT, main, session
from vscode_host import verify_recording


def exercise(tmp, runtime, target, app, code):
    node, _, _, env, work = runtime
    assert code.is_absolute() and code.is_file() and code.name == "Code.exe"
    extension = tmp/"extension"
    extension.mkdir()
    source = ROOT/"integrations/vscode"
    shutil.copyfile(source/"package.json",extension/"package.json")
    # Build a throwaway development extension. Only the publisher/registry and the modal
    # answer are test inputs; the actual transfer, signature checks and UI run normally.
    subprocess.run([node,"--input-type=module","-e",BUILD,str(tmp)],cwd=source,check=True,timeout=35)
    shutil.copyfile(source/"out/mark.svg",extension/"out/mark.svg")
    profile=tmp/"profile"
    (profile/"User").mkdir(parents=True)
    (profile/"User/settings.json").write_text(json.dumps({
        "workbench.startupEditor":"none", "update.mode":"none", "extensions.autoUpdate":False,
        "telemetry.telemetryLevel":"off", "chat.disableAIFeatures":True,
        "workbench.colorTheme":"Default Dark Modern"}),"utf8")
    vsenv=dict(env,TEST_INSTALLATION=str(target),HANDOFF_RECORD=str(tmp),CROSS_APP=app)
    vsenv.pop("ELECTRON_RUN_AS_NODE")
    with (tmp/"code.log").open("wb") as log, subprocess.Popen([code,"--user-data-dir",profile,
            "--extensions-dir",tmp/"extensions","--disable-extensions","--disable-workspace-trust",
            "--skip-welcome","--disable-telemetry","--disable-updates","--new-window",
            "--extensionDevelopmentPath="+str(extension),
            "--extensionTestsPath="+str(ROOT/"tests/vscode_host.cjs"),work],
            cwd=tmp,env=vsenv,stdout=log,stderr=subprocess.STDOUT) as editor:
        try:
            session(tmp,runtime,"cross",target,app)
            assert (tmp/"editor.json").is_file() and (tmp/"last.json").is_file()
            assert editor.poll() is None, "editor exited before the crash test"
        finally:
            if editor.poll() is None:
                subprocess.run(["taskkill","/F","/T","/PID",str(editor.pid)],capture_output=True,timeout=12)
            log.flush()
            print((tmp/"code.log").read_text("utf8",errors="replace")[-3600:])
    assert editor.returncode != 0
    last = json.loads((tmp/"last.json").read_bytes())
    def cli(*args):
        return json.loads(subprocess.check_output([target/"corig.exe",*args,"--app",app],env=env,cwd=work,timeout=15))
    deadline=time.monotonic()+15
    while (recovered:=cli("status"))["surface"]!="desktop":
        assert time.monotonic()<deadline, recovered
        time.sleep(.15)
    assert recovered["pid"]==last["pid"] and recovered["generation"]>last["generation"]
    assert cli("inspect","--full")["resources"]["ch1_name"]["value"]=="backInDSH"
    (tmp/"recovered.json").write_text(json.dumps(recovered),"utf8")
    print("PASS: same worker and state after isolated editor crash")
    cli("stop")
    while not (tmp/"producer.json").is_file():
        assert time.monotonic()<deadline
        time.sleep(.1)
    print("PASS: 16 channel recording, contiguous rows",verify_recording(tmp))


BUILD = r'''
import {build} from "esbuild"
import {readFile} from "node:fs/promises"
import path from "node:path"
const tmp=process.argv[1], out=path.join(tmp,"extension/out")
await build({entryPoints:["src/page.ts"],outfile:path.join(out,"page/adapter.js"),platform:"browser",target:"es2022",format:"esm",bundle:true})
await build({entryPoints:["src/extension.ts"],outfile:path.join(out,"extension.cjs"),platform:"node",target:"node20",bundle:true,
  external:["vscode"],plugins:[{name:"isolated-test",setup(b){
    b.onLoad({filter:/discovery[.]mjs$/},async()=>({contents:await readFile(path.join(tmp,"plugin/discovery.mjs"),"utf8"),loader:"js"}))
    b.onLoad({filter:/extension[.]ts$/},async({path:file})=>{
      const source=await readFile(file,"utf8"),prompt="v.window.showWarningMessage(`Transfer"
      if(source.split(prompt).length!==2)throw Error("Unexpected transfer prompt")
      return {loader:"ts",contents:source.replace(prompt,"((msg,opts,choice)=>{if(!opts.modal || choice!==\"Transfer\" || row.app!==process.env.CROSS_APP)throw Error(msg);return choice})(`Transfer")}
    })
  }}]})
'''


if __name__=="__main__":
    main(Path(sys.argv[2]),suite=Path(sys.argv[1]).resolve(),cross=Path(sys.argv[3]))
