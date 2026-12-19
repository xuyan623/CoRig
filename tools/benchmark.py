"""Reproducible local measurements. Never inspect other sessions or open hardware."""
from datetime import date
from math import ceil
from statistics import median
from time import perf_counter, sleep
import json
import os
import sys
import winreg

import win32api
import win32con
import win32process


def size(folder):
    return sum(f.stat().st_size for f in folder.rglob("*") if f.is_file()) / 1048576


def usage(handles):
    """Two process working sets, not private bytes or the browser process tree."""
    cpu = ram = 0
    for handle in handles:
        t = win32process.GetProcessTimes(handle)
        cpu += (t["KernelTime"] + t["UserTime"]) / 1e7
        ram += win32process.GetProcessMemoryInfo(handle)["WorkingSetSize"] / 1048576
    return cpu, ram


def load(work, info, cli, live=False):
    handles = [win32api.OpenProcess(win32con.PROCESS_QUERY_INFORMATION, False, info[k])
               for k in ("host","pid")]
    reports = []
    try:
        sleep(1.2)
        start = perf_counter()
        base, _ = usage(handles)
        for _ in range(10 if live else 4):
            sleep(1.05)
            data = cli(work, "inspect", "--app", info["app"])
            if data["shows"] or data["display_errors"]:
                raise ValueError("Unexpected window or rendering error")
            if live:
                sample, = data["render"].values()
                if reports and int(sample["frames"]) <= int(reports[-1]["frames"]):
                    raise ValueError("Renderer stopped")
                reports.append(sample)
        now, ram = usage(handles)
        return round(100*(now-base)/(perf_counter()-start),2), round(ram,1), reports
    finally:
        for handle in handles:
            handle.Close()


def measure(work, root, kit, cli, hidden, version):
    """Collect complete CLI wall times. The first launch uses a new application data directory."""
    timings = {}
    def record(key, start):
        timings.setdefault(key,[]).append(1000*(perf_counter()-start))

    entry = kit/"examples/signal_desk"
    for run in range(6):
        start = perf_counter()
        with hidden(work,entry) as info:
            record("首次启动" if not run else "复用配置启动",start)
            app = info["app"]
            if not run:
                idle = load(work,info,cli)
            if run != 5:
                continue
            cli(work,"call","tape.load","path="+str(entry/"resources/csv_replay/trace.csv"),"--app",app)
            cli(work,"call","tape.seek","cursor=1024","--app",app)
            cli(work,"ui","tree","--size","1220x710","--app",app)
            import subprocess,json
            env=dict(os.environ,CORIG_DATA=str(work/"data"))
            with subprocess.Popen([kit/"corig.exe","session","--app",app],env=env,stdin=subprocess.PIPE,
                                  stdout=subprocess.PIPE,text=True,encoding="utf8") as session:
                for i in range(21):
                    start=perf_counter()
                    session.stdin.write(json.dumps(dict(id=i,op="status",target="wave.last"))+"\n")
                    session.stdin.flush()
                    reply=json.loads(session.stdout.readline())
                    if reply["result"]["wave.last"]!=1024:raise ValueError(reply)
                    if i:record("会话读取",start)
                session.stdin.close()
                session.wait(10)
            for i in range(20):
                start=perf_counter()
                cli(work,"capabilities")
                record("能力索引",start)
                for title, args in [
                    ("读取单项",("status","wave.last")),
                    ("调用暂停",("call","wave.pause")),
                    ("批量暂停与恢复",("batch","wave.pause","wave.resume")),
                    ("预览截图",("capture","--mode","preview","--output",work/f"preview{i}.png")),
                    ("内部截图",("capture","--output",work/f"frame{i}.png"))]:
                    start = perf_counter()
                    result = cli(work,*args,"--app",app)
                    record(title,start)
                    if title=="读取单项" and result["wave.last"] != 1024:
                        raise ValueError("Wrong replay position")
    print("CLI completed",flush=True)
    # Measure an observable transition, including both CLI processes and the WebView round trip.
    pages = work/"pages.py"
    pages.write_text("""from corig import App,ui
app=App("Pages")
switch=ui.switch("Choose",name="choose")
def page(prefix):
    return ui.column(*(ui.number(str(i),name=prefix+str(i)) for i in range(12)))
app.show(ui.column(switch,ui.modes({"a":page("a"),"b":page("b")},
    current=lambda:"b" if switch.value else "a")))
app.run()
""","utf8")
    with hidden(work,pages) as info:
        app = info["app"]
        for i in range(20):
            start = perf_counter()
            cli(work,"ui","set","choose","true" if i%2==0 else "false","--app",app)
            tree = cli(work,"ui","tree","--app",app)
            record("切换模式并读取控件树", start)
            ids = {row["id"] for row in tree["controls"]}
            if ("b0" in ids)!=(i%2==0) or ("a0" in ids)!=(i%2==1):
                raise ValueError("Mode transition did not take effect")
    with hidden(work,root/"tests/scenarios/stream.py") as info:
        busy = load(work,info,cli,True)
    # Run the shipped recorder inside the actual kit. Count records after the writer closes.
    entry = work/"record.py"
    entry.write_text("""from corig import App,ui
from corig.streams import SampleStream,Samples
from corig.resources.recorder import Recorder
from time import perf_counter,perf_counter_ns
from pathlib import Path
import json
source=SampleStream(6)
sink=Recorder(source)
batch=tuple((1.,2.,3.,4.,5.,6.) for _ in range(250))
sink.start(str(Path(__file__).with_suffix('.csv')))
start=perf_counter()
for i in range(400):
    source.publish(Samples(i*250+1,perf_counter_ns(),batch))
sink.stop()
Path(__file__).with_suffix('.json').write_text(json.dumps(dict(seconds=perf_counter()-start,**sink.state())))
app=App("CSV")
app.show(ui.value("Rows",value=sink.state()["written"]))
app.run()
""","utf8")
    with hidden(work,entry):
        saved = json.loads(entry.with_suffix(".json").read_text())
        with entry.with_suffix(".csv").open() as f:
            if sum(1 for _ in f)!=100001 or saved["dropped"] or saved["written"]!=100000:
                raise ValueError("CSV row count mismatch")
    output = work/"portable"
    start = perf_counter()
    cli(work,"build",kit/"examples/controls","--portable","--output",output)
    elapsed = perf_counter()-start
    cache = size(work/"data/cache")
    with winreg.OpenKey(winreg.HKEY_LOCAL_MACHINE,r"HARDWARE\DESCRIPTION\System\CentralProcessor\0") as key:
        cpu = winreg.QueryValueEx(key,"ProcessorNameString")[0].strip()
    def values(key):
        return [float(row[key]) for row in busy[2]]
    fps = values("fps")
    summary = [f"测量日期 {date.today()} · CoRig `{version}` · Windows x64 build {sys.getwindowsversion().build} · {cpu} · {os.cpu_count()} 个逻辑处理器。",
               "", "| 操作 | 次数 | 中位数 | P95 |","|---|---:|---:|---:|"]
    for title, samples in timings.items():
        p95 = f"{sorted(samples)[ceil(.95*len(samples))-1]:.1f} ms" if len(samples)>=20 else "—"
        summary.append(f"| {title} | {len(samples)} | {median(samples):.1f} ms | {p95} |")
    summary += ["", "### 绘图与资源占用", "",
        f"- 16 通道连续绘图的刷新率中位数为 **{median(fps):.1f} FPS**，各窗口范围 {min(fps):.1f}～{max(fps):.1f} FPS。",
        f"- 帧间隔 P95 的中位数为 {median(values('interval95')):.2f} ms，最新数据到绘图回调完成的时间 P95 中位数为 {median(values('age95')):.2f} ms。",
        f"- SignalDesk 空闲时 CPU 为 {idle[0]}%，工作集 {idle[1]} MiB。16 通道负载下 CPU 为 {busy[0]}%，工作集 {busy[1]} MiB。",
        f"- 六通道 CSV 写入 100,000 行耗时 {saved['seconds']*1000:.1f} ms，约 {100000/saved['seconds']:,.0f} 行/秒。文件行数核对通过，队列丢弃 0 行。",
        f"- 本次隔离缓存 {cache:.1f} MiB，工具包目录 {size(kit):.1f} MiB。最小控件应用构建耗时 {elapsed:.2f} 秒，便携目录 {size(output):.1f} MiB。"]
    return "\n".join(summary)
