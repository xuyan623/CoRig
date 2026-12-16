"""Build a project copy and its portable archive through the public Windows CLI and a virtual serial pair."""
from pathlib import Path
from zipfile import ZipFile
import csv
import ctypes
import json
import math
import os
import struct
import subprocess
import sys
from evidence import workspace
import time
import tomllib

from PIL import Image, ImageChops
import serial
from virtual_ports import pairs

root = Path(__file__).resolve().parents[1]
kit = Path(sys.argv[1]).resolve() / "corig.exe"
out = workspace()
moved = out/"迁移 test"
if len(sys.argv)==2:
    # The official example lives in the kit. Generate temporary delivery fixtures here.
    staging = out/"author"
    staging.mkdir()
    env = dict(os.environ, LOCALAPPDATA=str(out/"profile"))
    subprocess.run([kit,"bundle",kit.parent/"examples/signal_desk","--editable",
                    "--output",moved/"SignalDesk-project"],check=True,env=env)
    subprocess.run([kit,"build",moved/"SignalDesk-project","--zip","--output",staging/"SignalDesk"],
                   check=True,env=env)
    archives = [staging/"SignalDesk.zip"]
else:
    archives = sys.argv[2:]
for archive in archives:
    with ZipFile(archive) as z:
        assert z.namelist() and z.testzip() is None
        z.extractall(moved)
project = moved/"SignalDesk-project"
app_exe = moved/"SignalDesk/SignalDesk.exe"
env = dict(os.environ, LOCALAPPDATA=str(out/"profile"), PATH=os.environ["SystemRoot"]+"/System32")
events = []
begin = time.monotonic()


def cli(*args, app="", exe=kit, error=""):
    command = [exe, *args]
    if app:
        command.extend(["--app",app])
    started = time.monotonic()
    result = subprocess.run(command, cwd=out, env=env, capture_output=True, timeout=50)
    events.append(dict(command=str(args[0]), exe=exe.name, code=result.returncode,
                       seconds=round(time.monotonic()-started,3), bytes=len(result.stdout)))
    if error:
        assert result.returncode and error in result.stderr.decode(), result
        return
    assert result.returncode == 0, (args, result.stderr.decode())
    return json.loads(result.stdout)


def wait_for(read, timeout=12):
    until = time.monotonic()+timeout
    while time.monotonic()<until:
        value = read()
        if value:
            return value
        time.sleep(.15)
    raise TimeoutError(read)


def capture(exe, app, name):
    image = out/(name+".png")
    state = cli("capture","--output",image,app=app,exe=exe)
    assert not state["visible"] and not state["shows"] and not state["activations"]
    with Image.open(image) as img:
        rgb = img.convert("RGB")
    assert rgb.getcolors(80) is None
    return rgb


def verify_window_icon(info):
    """Both the title-bar and task-switcher icon handles must resolve on the host."""
    get_icon = ctypes.windll.user32.GetClassLongPtrW
    get_icon.argtypes = (ctypes.c_void_p, ctypes.c_int)
    get_icon.restype = ctypes.c_void_p
    assert all(get_icon(info["hwnd"], index) for index in (-14,-34)), info["hwnd"]


def exercise():
    port, peer = pairs(2)[1]
    info = cli("--hidden",exe=app_exe)
    app = info["app"]
    def invoke(*args):
        return cli(*args,exe=app_exe,app=app)
    def status(field):
        return invoke("status",field)[field]
    rows = [struct.unpack("<6f",struct.pack("<6f",*(k*3+math.sin(i*.031*(k+1)) for k in range(6))))
            for i in range(2000)]
    try:
        verify_window_icon(info)
        invoke("language","set","zh-CN")
        invoke("call","port.open","port="+port,"baudrate=921600")
        invoke("call","start.click")
        with serial.Serial(peer,921600,write_timeout=3) as tx:
            for i in range(0,len(rows),50):
                tx.write(b"".join(struct.pack("<6f",*row) for row in rows[i:i+50]))
                time.sleep(.025)
                if i==300:
                    invoke("call","wave.pause")
                    frozen = status("wave.last")
                if i==750:
                    assert status("wave.last")==frozen and status("record.written")>frozen
                    invoke("call","wave.resume")
                    first = capture(app_exe,app,"live-zh")
                    invoke("language","set","en-US")
                    invoke("theme","set","light")
                    assert status("port.connected") and status("record.recording")
        wait_for(lambda:status("record.written")==len(rows))
        second = capture(app_exe,app,"live-en")
        assert first.getpixel((2,2))!=second.getpixel((2,2))
        assert invoke("language","get")["resolved"]=="en-US"
        invoke("call","finish.click")
        invoke("call","port.close")
        assert status("record.dropped")==0
        original = Path(status("record.path"))
        exported = moved/"六路 export.csv"
        invoke("call","target.set_value","value="+str(exported))
        invoke("call","export.click")
        cli("call","export.click",app=app,exe=app_exe,error="exists")
        assert original.read_bytes()==exported.read_bytes()
        with exported.open(encoding="utf8",newline="") as f:
            values = list(csv.reader(f))
        assert [tuple(map(float,r[2:])) for r in values[1:]] == rows
        invoke("theme","set","dark")
        invoke("call","replay.click")
        wait_for(lambda:status("tape.cursor")==len(rows))
        a = capture(app_exe,app,"replay")
        assert not invoke("inspect")["display_errors"]
        print("Verified 2000 x 6 samples, zero drops, CSV and replay",port,peer,flush=True)
    finally:
        invoke("stop")
    with serial.Serial(port,921600):
        pass
    fresh = cli("--hidden",exe=app_exe)["app"]
    try:
        cli("call","replay.click",app=fresh,exe=app_exe)
        time.sleep(.35)
        b = capture(app_exe,fresh,"demo")
        assert ImageChops.difference(a,b).getbbox()
    finally:
        cli("stop",app=fresh,exe=app_exe)


def author():
    assert (project/"corig.source.lock").is_file()
    snapshot = out/"snapshot"
    cli("bundle",project,"--output",snapshot)
    source = snapshot/"src/trace.py"
    source.write_bytes(source.read_bytes()+b"\n# modified\n")
    cli("build",snapshot,"--output",out/"rejected",error="integrity")
    link = moved/"Signal Desk.lnk"
    cli("shortcut",project,"--output",link)
    cli("shortcut",project,"--output",link,error="new .lnk")
    manifest = project/"corig.toml"
    manifest.write_text(manifest.read_text("utf8").replace('title = "@tr:app:title"',''),"utf8")
    main = project/"main.py"
    main.write_text(main.read_text("utf8").replace('tr("title", owner="app")',
                    'tr("edited", owner="app", count=6)'), "utf8")
    with (project/"locales/en-US.toml").open("a",encoding="utf8") as messages:
        messages.write('\nedited = "Edited SignalDesk {count}"\n')
    assert not cli("list")
    shell = Path(os.environ["SystemRoot"])/"System32/WindowsPowerShell/v1.0/powershell.exe"
    subprocess.run([shell,"-NoProfile","-Command","Start-Process -FilePath $env:LINK"],
                   cwd=out,env=dict(env,LINK=str(link)),check=True,timeout=15)
    active = wait_for(lambda:cli("list"))
    app = active[0]["app"]
    try:
        verify_window_icon(cli("status",app=app))
        assert active[0]["title"]=="Edited SignalDesk 6" and active[0]["visible"], active
        cli("language","set","zh-CN",app=app)
        assert cli("status",app=app)["title"]=="Edited SignalDesk 6"
        cli("language","set","en-US",app=app)
        assert cli("status",app=app)["title"]=="Edited SignalDesk 6"
        profile = out/"profile/CoRig/prototype/projects.toml"
        wait_for(profile.is_file)
        launcher = cli("launcher","--hidden")["app"]
        try:
            verify_window_icon(cli("status",app=launcher))
            capture(kit,launcher,"launcher")
            cli("call","choose","kind=favorite","target="+str(project),app=launcher)
            wait_for(lambda:tomllib.loads(profile.read_text("utf8"))["projects"][0]["favorite"])
        finally:
            cli("stop",app=launcher)
        assert cli("status",app=app)["visible"]
    finally:
        cli("stop",app=app)
    assert not cli("list")
    print("Shortcut, edited project, favorite and snapshot verified",flush=True)


try:
    exercise()
    author()
finally:
    report = dict(seconds=round(time.monotonic()-begin,2), calls=len(events),
                  output_bytes=sum(e["bytes"] for e in events), events=events)
    (out/"results.json").write_text(json.dumps(report,indent=2),"utf8")
    print({k:v for k,v in report.items() if k!="events"})
