"""Unit and frame invariants independent of Windows capture or physical I/O."""
import json
import math
from pathlib import Path
import sys
import tempfile
import time
from zipfile import ZipFile

sys.path.insert(0,str(Path(__file__).resolve().parents[1]/"sdk"))
from corig import App,ui
from corig.instruments import Package


def rejected(fn):
    try:
        fn()
    except ValueError:
        return
    raise AssertionError("Expected a rejected operation")


def samples():
    app=App("Monitor")
    signal=app.signal("angle",unit="rad",stale_after=.02)
    other=app.signal("voltage",unit="V")
    lanes=ui.plot(signal,other)
    assert [v.options["unit"] for v in lanes.children]==["rad","V"]
    trace=lanes.children[0].device
    trace.begin_session("A")
    signal.push(math.pi)
    trace.end_session("hold")
    rejected(lambda:trace.begin_session("B",history="append"))
    trace.begin_session("A",history="append")
    assert trace.state()["displayed"]==2
    trace.begin_session("B",history="segment")
    assert trace.segments[-1][0]=="A" and not trace.state()["displayed"]
    assert ui.value(signal,unit="°").state()["value"]==180
    assert signal.to_raw(180,"°")==math.pi
    rejected(lambda:signal.to_raw(0,"V"))
    group=app.group("axes",items=["A","B"])
    actual=group.signal("actual",unit="V",stale_after=.02)
    group.signal("target",unit="V")
    recorded=[]
    actual.subscribe(recorded.append)
    wave=ui.plot(actual,group.fields["target"],selection=group).device
    group.update(timestamp=42,actual=[0,1],target=[1,1])
    assert wave.state()["latest"]==[0,1,1,1]
    rejected(lambda:group.update(actual=[2,3],target=[1]))
    assert group.state()["timestamps"]["actual"]==42
    wave.pause()
    time.sleep(.03)
    assert signal.state()["stale"] and group.state()["rows"][0]["actual"] is None
    group.update(actual=[1,float("inf")],target=[0,1])
    assert len(recorded)==2 and wave.state()["displayed"]==1
    wave.resume()
    assert wave.state()["displayed"]==3 and wave.state()["latest"]==[1,0,None,1]
    assert all(math.isnan(x) for x in wave._display[1])
    released=[]
    op=ui.action("Apply",handler=lambda key:released.append(key),confirm="Apply {name}")
    table=ui.table(group,columns=["actual",op]).device
    table.invoke("A")
    token=table.state()["operations"][0]["prompt"]["token"]
    group.select("B")
    group.select("A")
    rejected(lambda:table.invoke("A",token=token))
    assert not released
    op.wait("req")
    rejected(lambda:op.finish("old","late"))
    op.finish("req","confirmed")
    assert op.result=="confirmed"
    wave.close()


def parameters():
    bank=ui.Parameters(ui.number("A"),ui.number("B"),apply=lambda values:values)
    bank.confirm({"a":1,"b":2})
    bank.restore({"a":3,"b":4})
    bank.apply("a")
    assert bank.confirmed=={"a":3,"b":2} and bank.state()["dirty"]==["b"]
    bank.submit=lambda values:None
    bank.apply()
    assert not bank.confirm({"a":3,"b":5})
    assert not bank.reject("late response")
    bank.confirm({"a":3,"b":5},bank.ticket)
    assert bank.state()["phase"]=="rejected"


def shared():
    with tempfile.TemporaryDirectory() as tmp:
        root=Path(tmp)
        (root/"plugin.json").write_text(json.dumps({"plugins":[{"id":"test.data","code_file":"entry.py"}]}))
        (root/"entry.py").write_text("import shared")
        (root/"shared.py").write_text("value=1")
        plugin=Package(root)
        plugin.project_modules={"shared.py":root/"shared.py"}
        plugin.pack(root/"data.crpl")
        with ZipFile(root/"data.crpl") as archive:
            assert archive.read("shared.py")==b"value=1"
            assert json.loads(archive.read("plugin.json"))["plugins"][0]["resource_files"]==["shared.py"]


samples()
parameters()
shared()
print("Conversion, atomicity, stale gaps, record continuity, target, draft and dependency checks passed")
