"""Measure new revisions drawn by RAF and process costs via the product CLI."""
import json
import time
import win32api
import win32con
import win32process
import win32gui

from appearance import root, cli, out, kit, events


def costs(handles):
    result = {}
    for name, handle in handles.items():
        ticks = win32process.GetProcessTimes(handle)
        memory = win32process.GetProcessMemoryInfo(handle)
        result[name] = [(ticks["KernelTime"]+ticks["UserTime"])/1e7, memory["WorkingSetSize"]/1048576]
    return result


info = cli("run", root / "tests/scenarios/stream.py", "--hidden", "--full")
app = info["app"]
report = []
try:
    handles={k:win32api.OpenProcess(win32con.PROCESS_QUERY_INFORMATION,False,info[k]) for k in ("host","pid")}
    start = time.monotonic()
    initial = costs(handles)
    for i in range(13):
        time.sleep(1)
        if i in (4,8):
            win32gui.SetWindowPos(info["hwnd"],0,0,0,1260 if i==4 else 990,670,
                                  win32con.SWP_NOACTIVATE|win32con.SWP_NOMOVE|win32con.SWP_NOZORDER)
        data=cli("inspect",app=app)
        assert not data["display_errors"] and data["shows"]==0
        report.append(data["render"])
    elapsed=time.monotonic()-start
    last=costs(handles)
    cost={k:dict(cpu_one_core_pct=round(100*(last[k][0]-v[0])/elapsed,2),
                 initial_mb=v[1],final_mb=last[k][1]) for k,v in initial.items()}
    cli("capture","--output",out/"stream.png",app=app)
    samples=[next(iter(r.values())) for r in report[1:]]
    fps=sum(float(r["fps"]) for r in samples)/len(samples)
    print(cost, samples[-1],fps)
    assert fps>=55
finally:
    cli("stop",app=app)
    (out/"render.json").write_text(json.dumps(dict(metrics=report,cost=locals().get("cost"),
                                                   commands=events),indent=2),"utf8")
