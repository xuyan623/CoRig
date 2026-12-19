"""Fixed rolling history workload. Measure SDK queries only, excluding CLI and rendering."""
from math import sin
from pathlib import Path
import json
import os
import subprocess
import statistics
import time
import sys
from time import perf_counter

from evidence import workspace

out=workspace()
kit=Path(sys.argv[1]).resolve(strict=True)
sys.path.insert(0,str(kit/"sdk"))
from corig.series import Series

names=[f"ch{i}" for i in range(14)]
history=Series(names)
def sample(i):
    """A 100 Hz device with sparse gaps, spikes and independent channel values."""
    history.append(i/100,**{k:None if (i+j)%10007==0 else 100 if (i+j)%997==0 else sin(.02*i+j)
                             for j,k in enumerate(names)})

start=perf_counter()
for i in range(200000):sample(i)
report={"version":(kit/"VERSION").read_text().strip(),"append_s":round(perf_counter()-start,3)}
for label,tail in (("tail",10),("full",None)):
    times=[]
    for _ in range(100):
        i+=1
        sample(i)
        start=perf_counter()
        result=history.state(800,tail=tail)
        times.append(1000*(perf_counter()-start))
        assert len(result["channels"])==14
        assert history.state(800,tail=tail) is result
    report[label]={"median_ms":round(statistics.median(times),3),"p95_ms":round(sorted(times)[94],3)}
assert any(v is None for t,v in result["channels"]["ch0"])
assert max(v for t,v in result["channels"]["ch0"] if v is not None)==100
print(report)
# Count acknowledged frame revisions over a quiet interval, not monitor scan-out.
entry=out/"main.py"
entry.write_text("""from corig import App,ui
from time import monotonic
from math import sin
app=App("Six traces")
history=app.series(["a","b","c","d","e","f"])
def tick():
    t=monotonic()
    history.append(t,**{key:sin(t*3+i) for i,key in enumerate("abcdef")})
for i in range(1000):
    history.append(monotonic()-11+i/100,**{k:sin(i/10) for k in "abcdef"})
app.show(ui.plot(history,tail=10,height=380))
app.every(.01,tick).start()
app.run()
""","utf8")
def cli(*args):
    p=subprocess.run([kit/"corig.exe",*args],cwd=out,timeout=60,capture_output=True,
                     env=dict(os.environ,CORIG_DATA=str(out/"data"),CORIG_SCOPE=out.name))
    assert p.returncode==0,p.stderr[-800:]
    return json.loads(p.stdout)
instance=cli("run",entry,"--hidden")["app"]
try:
    time.sleep(1)
    rates=[]
    for _ in range(3):
        first=cli("ui","tree","--app",instance)["revision"]
        start=perf_counter()
        time.sleep(2)
        last=cli("ui","tree","--app",instance)["revision"]
        rates.append(round((last-first)/(perf_counter()-start),2))
    print("Six traces, acknowledged revisions/s",rates)
    assert min(rates)>0
    report["revisions_per_s"]=rates
    (out/"history.json").write_text(json.dumps(report,indent=2),"utf8")
finally:
    cli("stop","--app",instance)
