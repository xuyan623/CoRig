"""Product-level regression of theme, discovery, layout and multi-renderer behavior."""
from contextlib import contextmanager
import ctypes
import json
import os
from pathlib import Path
import struct
import subprocess
import sys
from evidence import workspace
import time
import tomllib
import winreg

from PIL import Image, ImageChops
import serial
from virtual_ports import pairs

root = Path(__file__).resolve().parents[1]
kit = Path(sys.argv[1]).resolve()
exe = kit if kit.is_file() else kit/"corig.exe"
if kit.is_file():
    kit = root
out = workspace()
env = dict(os.environ, LOCALAPPDATA=str(out/"profile"), PATH=os.environ["SystemRoot"]+"/System32")
events = []
user = ctypes.windll.user32
user.SetThreadDpiAwarenessContext(ctypes.c_void_p(-4))


def cli(*args, app="", error=""):
    command = [exe, *args]
    if app:
        command += ["--app", app]
    now = time.monotonic()
    result = subprocess.run(command, cwd=out, env=env, capture_output=True, timeout=45)
    events.append(dict(args=list(map(str, command[1:])), code=result.returncode,
                       seconds=round(time.monotonic()-now, 3), bytes=len(result.stdout)))
    if error:
        assert result.returncode and error in result.stderr.decode(), result
        return
    assert not result.returncode, (args, result.stderr.decode())
    return json.loads(result.stdout)


@contextmanager
def run(name):
    if name in ("appearance", "library"):
        args = (name,)
    elif name=="controls":
        args = ("run",kit/"examples/controls")
    elif name=="dual_serial":
        args = ("run",kit/"resources/terminal/examples/dual_serial.py")
    else:
        args = ("run",root/"tests/scenarios"/(name+".py"))
    info = cli(*args, "--hidden")
    try:
        assert not info["visible"] and not info["shows"] and not info["activations"]
        yield info["app"], info["hwnd"]
    finally:
        cli("stop", app=info["app"])


def capture(app, name, mode, view="dashboard", traces=False):
    path = out/(name+".png")
    state = cli("capture", "--view", view, "--output", path, app=app)
    assert state["shows"] == state["activations"] == 0 and not state["visible"]
    theme = tomllib.loads((kit/"themes"/(mode+".toml")).read_text())["colors"]
    with Image.open(path) as img:
        rgb = img.convert("RGB")
    assert rgb.size == (state["width"], state["height"]) and rgb.getcolors(80) is None
    # Full-window instruments start with the tool strip instead of an outer margin.
    corner = "surface" if name.startswith("scope-") else "background"
    assert rgb.getpixel((2,2)) == tuple(bytes.fromhex(theme[corner][1:])), name
    if corner=="surface":
        assert rgb.getpixel((2,rgb.height//2)) == tuple(bytes.fromhex(theme["background"][1:]))
    if traces:
        counts = {color:n for n,color in rgb.getcolors(rgb.width*rgb.height)}
        for channel in ("trace1","trace2","trace3"):
            assert counts.get(tuple(bytes.fromhex(theme[channel][1:])),0) > 100, (name,channel)
    return rgb


def discovery():
    assert cli("inspect", "serial", "--view", "compact")["show_baudrate"] is False
    assert "line_width" in cli("inspect", "waveform", "--views")["plot"]
    assert "width" in cli("inspect", "slider", "--view", "default")["style"]
    cli("inspect", "serial", "--view", "bad", error="Unknown view")
    group = out/"collection"
    pkg = group/"probe"
    pkg.mkdir(parents=True)
    (group/"category.toml").write_text('id="metrology"\nname="Metrology"\nicon="M"\norder=8\n')
    base = 'id="probe"\nversion="1.0.0"\ndescription="Inspection fixture"\n'
    (pkg/"resource.toml").write_text(base)
    (pkg/"__init__.py").write_text('raise RuntimeError("Metadata must not execute a driver")\n')
    cli("install", pkg)
    assert cli("categories")["metrology"] == 1
    assert cli("search","--category","metrology")[0]["id"] == "probe"
    cli("inspect","probe")
    cli("uninstall","probe")
    assert "metrology" not in cli("categories")
    (pkg/"resource.toml").write_text(base+'categories=["metrology",{id="gauges",name="Gauges"}]\n')
    cli("install", pkg)
    assert cli("categories")["gauges"] == cli("categories")["metrology"] == 1
    cli("uninstall","probe")
    assert "gauges" not in cli("categories")


def check_appearance():
    theme = out/"ocean.toml"
    theme.write_text('id="ocean"\nextends="light"\n[colors]\naccent="#3259BD"\n')
    assert cli("theme","install",theme)["installed"] == "ocean"
    assert "ocean" in cli("theme","list")
    with winreg.OpenKey(winreg.HKEY_CURRENT_USER,
                        r"Software\Microsoft\Windows\CurrentVersion\Themes\Personalize") as key:
        mode = "light" if winreg.QueryValueEx(key,"AppsUseLightTheme")[0] else "dark"
    with run("controls") as (app,_):
        cli("theme","set","ocean")
        time.sleep(.8)
        assert cli("theme","get",app=app)["theme"] == "ocean"
        img = capture(app,"custom","light")
        assert sum(n for n,c in img.getcolors(img.width*img.height) if c==(50,89,189)) > 100
        cli("theme","set","dark")
        time.sleep(.8)
        assert cli("theme","get",app=app)["mode"] == "dark"
    for name in ("quick","bench","panel","controls","library","appearance","scope","dual_serial","hello"):
        print("Checking",name,flush=True)
        with run(name) as (app,hwnd):
            signal = name in ("quick","bench","panel")
            first = capture(app,name+"-dark","dark",traces=signal)
            assert cli("theme","set","light",app=app)["mode"] == "light"
            capture(app,name+"-light","light",traces=signal)
            if not signal:
                continue
            result = cli("theme","set","system",app=app)
            assert result == {"theme":"system","mode":mode}
            capture(app,name+"-system",mode,traces=True)
            cli("theme","set","dark",app=app)
            if name=="panel":
                before = capture(app,"secondary-before","dark","tuning")
            cli("call","frequency.set_value","value=80",app=app)
            assert cli("status","period.value",app=app)["period.value"] == "12.50"
            after = capture(app,name+"-80Hz","dark",traces=True)
            assert ImageChops.difference(first,after).getbbox()
            if name=="panel":
                secondary = capture(app,"secondary-after","dark","tuning")
                assert ImageChops.difference(before,secondary).getbbox()
            assert user.SetWindowPos(hwnd,0,0,0,1050,910,0x16)
            time.sleep(.4)
            smaller = capture(app,name+"-resized","dark")
            assert smaller.size != first.size and not user.IsWindowVisible(hwnd)


def serial_views():
    (port, other), = pairs(1)
    with serial.Serial(other,115200,write_timeout=3) as peer, run("serial_views") as (app,_):
        cli("call","port.open","port="+port,app=app)
        for mode in ("dark","light"):
            cli("theme","set",mode,app=app)
            peer.write(b"".join(struct.pack("<3f",i%32,(i+10)%32,(i+21)%32) for i in range(192)))
            time.sleep(.3)
            assert cli("status","port.connected",app=app)["port.connected"]
            assert cli("status","wave.received",app=app)["wave.received"] == (192 if mode=="dark" else 384)
            capture(app,"serial-"+mode,mode,traces=True)
            capture(app,"detail-"+mode,mode,view="details",traces=True)
        cli("call","port.close",app=app)


def mixed():
    with run("mixed") as (app,_):
        for text in ("1,3,2","3,2,5","2,4,1","4,1,3","5,2,4"):
            cli("batch","sample.set_value value="+text,"send.click",app=app)
        assert cli("status","received.value",app=app)["received.value"] == 30
        for mode in ("dark","light"):
            cli("theme","set",mode,app=app)
            capture(app,"mixed-"+mode,mode,traces=True)
            assert cli("call","instruments.plot.read_data","limit=5",app=app)["result"]["channels"]["CH0"]["total"] == 5
        # Change the plugin viewport through the same endpoint as browser gestures.
        before = capture(app,"mixed-before-zoom","light",traces=True)
        cli("call","instruments.plot.view.range","x_min=0.01","x_max=0.04","follow=false",app=app)
        time.sleep(.25)
        after = capture(app,"mixed-zoomed","light",traces=True)
        w,h = after.size
        diff = ImageChops.difference(before,after)
        assert diff.crop((w*2//5,h//3,w*3//4,h*3//4)).getbbox()
        assert not diff.crop((0,0,w//4,h)).getbbox()


if __name__ == "__main__":
    try:
        discovery()
        check_appearance()
        serial_views()
        mixed()
        print("Appearance, categories, layout, serial, windows and mixed rendering passed.")
    finally:
        (out/"report.json").write_text(json.dumps(events,indent=2),"utf8")
