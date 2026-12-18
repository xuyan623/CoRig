"""Exercise the Beta 2 public authoring surface against real hidden WebViews."""
from pathlib import Path
import os
import sys
import subprocess
import json
from evidence import workspace

out = workspace()
kit = Path(sys.argv[1]).resolve()
exe = kit if kit.is_file() else kit/"corig.exe"
env = dict(os.environ, LOCALAPPDATA=str(out/"profile"))


def cli(*args, fail=""):
    result = subprocess.run([exe,*args],env=env,capture_output=True,timeout=160)
    if fail:
        assert result.returncode and fail in result.stderr.decode(), result
        return
    assert result.returncode==0, result.stderr.decode()
    return json.loads(result.stdout)


assert cli("doctor")["ok"]
bad=out/"invalid.py"
bad.write_text("from corig.resources.curves import Curves\nwave=Curves(source,line_width=2)","utf8")
assert not cli("check",bad)["ok"]
assert "stream_api" in cli("inspect","curves","--api")
csv = out/"input.csv"
csv.write_text("0\n1\n-1\n")
for layout in ("workbench","analysis","instrument","monitor","experiment","workspace","tuning","acquisition","calibration","maintenance"):
    folder=out/layout
    cli("new",folder,"--layout",layout)
    assert cli("check",folder,"--portable")["ok"]
    result=cli("ui","review",folder,"--size","1010x623","--replay",csv,"--output",out/(layout+"-review"))
    assert result["ok"],result

project=out/"test.py"
project.write_text('''from corig import App,ui
from corig.resources.curves import Curves
from corig.streams import SampleStream,Samples
import time
app=App("Review")
lock=ui.switch("Lock",name="lock")
gain=ui.number("Gain",name="gain",enabled=lambda:not lock.value,disabled_reason="Busy")
@gain.on_change
def validate(value):
    if value==13:
        raise ValueError("Rejected")
bank=ui.Parameters(gain,apply=lambda values:values)
class History:
    def state(self):
        return {"rows":[{"v":0},{"v":1}],"events":["Link closed","Idle"]}
    def close(self):
        self.state_before_close=self.state()
history=History()
app.add("history",history)
data=SampleStream(2)
wave=Curves(data,names=["pos","temp"])
data.publish(Samples(1,time.monotonic_ns(),tuple((i/100,30+i/10) for i in range(100))))
app.show(ui.workbench(sidebar={"Tune":ui.column(lock,ui.parameters(bank)),
                               "Data":ui.column(ui.level(gain,"value","Level",maximum=100),
                               ui.progress(gain,"value","Progress"),
                               ui.table(history,"rows",{"v":"Sample"}),
                               ui.events(history,"events"))},
                      workspace=ui.scope(wave,units=["rad","C"]),
                      status=[ui.readout(wave,"received","Samples")]))
app.run()
''',"utf8")
app=cli("run",project,"--hidden")["app"]
try:
    def edit(*args,fail=""):
        return cli("ui",*args,"--app",app,fail=fail)
    def status(key):
        return cli("status",key,"--app",app)[key]
    edit("set","gain","12")
    assert status("gain.value")==12
    edit("set","gain","13",fail="Rejected")
    assert status("gain.value")==12
    edit("set","lock","true")
    edit("set","gain","4",fail="locked")
    cli("call","gain.set_value","value=5","--app",app,fail="Busy")
    edit("set","lock","false")
    edit("click","parameters.apply")
    assert status("parameters.phase")=="confirmed"
    cli("call","wave.end_session","history=hold","--app",app)
    assert status("wave.stale") and status("wave.displayed")==100
    cli("call","wave.begin_session","name=new","--app",app)
    assert not status("wave.stale") and status("wave.displayed")==0
    edit("select","Data")
    assert any(t["label"]=="Data" and t["active"] for t in edit("tree")["tabs"])
finally:
    cli("stop","--app",app)
preview=cli("preview",project,"--hidden")["app"]
try:
    cli("call","gain.set_value","value=15","--app",preview,fail="Preview")
finally:
    cli("stop","--app",preview)
report=cli("ui","review",project,"--matrix","standard","--output",out/"matrix")
print(report)
assert report["pages"]==40 and report["ok"]
print("Authoring checks passed")
