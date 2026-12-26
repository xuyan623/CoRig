"""Real WebView interaction and exact export checks. Only click inside this test window."""
import csv
import json
import os
import subprocess
import time
import tomllib
from xml.etree import ElementTree

from PIL import Image, ImageChops
import win32api
import win32con
import win32gui

from appearance import cli, events, kit, out, root, user


def wait(predicate):
    for _ in range(36):
        if predicate():
            return
        time.sleep(.1)
    raise AssertionError("Expected transition did not occur")


def channel_button_bounds(hwnd, name="CH 1"):
    """Return the rendered screen bounds of a channel button from UI Automation."""
    script = r'''
    $ErrorActionPreference='Stop'
    Add-Type -AssemblyName UIAutomationClient
    $root=[System.Windows.Automation.AutomationElement]::FromHandle([intptr]::Parse($env:TARGET))
    $cond=[System.Windows.Automation.PropertyCondition]::new(
        [System.Windows.Automation.AutomationElement]::NameProperty,$env:LABEL)
    $b=$root.FindFirst([System.Windows.Automation.TreeScope]::Descendants,$cond)
    if (!$b) { throw "No match for $env:LABEL" }
    $r=$b.Current.BoundingRectangle
    Write-Output ([int]$r.Left)
    Write-Output ([int]$r.Top)
    Write-Output ([int]$r.Width)
    Write-Output ([int]$r.Height)
    '''
    result = subprocess.run(["pwsh", "-NoProfile", "-Command", script],
                            env=dict(os.environ, TARGET=str(hwnd), LABEL=name),
                            capture_output=True, text=True, timeout=20)
    assert result.returncode == 0, result.stderr[-500:]
    return [int(line) for line in result.stdout.split()]


def fft_check():
    """A coherent sinusoid at 64 Hz and DC offset must retain frequency and amplitude."""
    source = (root/"tools/web/curves.js").read_text("utf8")
    code = source + """
const bins=spectrum(Array.from({length:1024},(_,i)=>3+2*Math.sin(2*Math.PI*64*i/1024)),1024)
console.log(JSON.stringify([bins[1],bins[128],bins[129],bins[127],bins[131]]))
"""
    result = subprocess.run(["node","--input-type=module"],input=code,text=True,capture_output=True,check=True)
    assert all(abs(x-y)<1e-8 for x,y in zip(json.loads(result.stdout),[3,64,2,0,0]))


def exercise():
    cli("language","set","en-US")
    info = cli("run",kit/"examples/signal_desk")
    hwnd,app = info["hwnd"],info["app"]
    flags = win32con.SWP_NOSIZE|win32con.SWP_NOMOVE|win32con.SWP_NOACTIVATE
    def call(name,*args):
        cli("call",name,*args,app=app)

    def capture(name, size=None):
        path = out/(name+".png")
        if size: cli("capture","--output",path,"--size",size,app=app)
        else: cli("capture","--output",path,app=app)
        with Image.open(path) as src:
            return src.convert("RGB")

    def pointer(point, message, buttons=0):
        """Send native mouse events directly to this WebView, independent of desktop activity."""
        target = win32gui.WindowFromPoint(point)
        assert target==hwnd or win32gui.IsChild(hwnd,target), point
        xy = point if message==win32con.WM_MOUSEWHEEL else win32gui.ScreenToClient(target,point)
        win32gui.SendMessage(target,message,buttons,win32api.MAKELONG(*xy))

    def press(point,end=None):
        pointer(point,win32con.WM_MOUSEMOVE)
        time.sleep(.1)
        pointer(point,win32con.WM_LBUTTONDOWN,win32con.MK_LBUTTON)
        time.sleep(.1)
        if end:
            pointer(end,win32con.WM_MOUSEMOVE,win32con.MK_LBUTTON)
            time.sleep(.1)
        pointer(end or point,win32con.WM_LBUTTONUP)
        time.sleep(.5)

    def preferences():
        file, = (out/"profile/CoRig/views").glob("*.toml")
        values = tomllib.loads(file.read_text("utf8"))
        return json.loads(next(v for k,v in values.items() if k.endswith(".wave")))

    try:
        cli("language","set","en-US",app=app)
        path = kit/"examples/signal_desk/resources/csv_replay/trace.csv"
        call("tape.load","path="+str(path))
        call("tape.seek","cursor=1024")
        call("tape.set_speed","speed=2")
        assert cli("status","tape.speed",app=app)["tape.speed"]==2
        assert cli("status","wave.last",app=app)["wave.last"]==1024
        call("first.set_value","value=8")
        call("last.set_value","value=11")
        call("target.set_value","value="+str(out/"clip.csv"))
        call("export.click")
        rows = list(csv.reader(path.open()))
        assert list(csv.reader((out/"clip.csv").open()))==rows[:1]+rows[8:12]
        for fmt in ["csv","svg","png"]:
            dest = out/("chart."+fmt)
            call("wave.export","path="+str(dest))
            wait(lambda:dest.exists() and dest.stat().st_size)
        assert len(list(csv.reader((out/"chart.csv").open())))==513
        assert len(ElementTree.parse(out/"chart.svg").findall("{*}path"))==6
        with Image.open(out/"chart.png") as png:
            assert png.width>500 and png.height>250
            png.verify()
        win32gui.SetWindowPos(hwnd,win32con.HWND_TOPMOST,0,0,0,0,flags)
        time.sleep(.2)
        x,y=win32gui.ClientToScreen(hwnd,(0,0))
        _,_,width,height=win32gui.GetClientRect(hwnd)
        scale=user.GetDpiForWindow(hwnd)/96
        def point(right,top):
            return x+width-round(right*scale),y+round(top*scale)
        before=capture("dark")
        # Check the plotted stroke, excluding legend swatches and numeric readouts.
        region=(int(width*.12),int(height*.16),int(width*.71),int(height*.79))
        ink=tuple(bytes.fromhex(tomllib.loads((kit/"themes/dark.toml").read_text())["colors"]["trace1"][1:]))
        press(point(164,104))
        assert not preferences()["visibility"]["CH 1"]
        after=capture("channel-off")
        assert ink in dict((rgb,n) for n,rgb in before.crop(region).getcolors(width*height))
        assert ink not in dict((rgb,n) for n,rgb in after.crop(region).getcolors(width*height))
        press(point(164,104))
        press(point(165,60))
        capture("paused")
        assert cli("status","wave.paused",app=app)["wave.paused"]
        press(point(165,60))
        center=x+width//2,y+height//2
        pointer(center,win32con.WM_MOUSEMOVE)
        pointer(center,win32con.WM_MOUSEWHEEL,120<<16)
        time.sleep(.5)
        capture("wheel")
        zoom=preferences()["zoom"]
        assert zoom["x_max"]-zoom["x_min"]<511
        press(center,(center[0]+72,center[1]+26))
        assert preferences()["zoom"]["x_min"]<zoom["x_min"]
        # The channel rail width is user-adjustable; derive its centre from the
        # rendered CH 1 button instead of assuming the old default window width.
        channel_left, channel_top, channel_width, channel_height = channel_button_bounds(hwnd, "CH 1")
        # channel_button_bounds returns the first named control (the checkbox).
        # .channels has 7px left padding and the 7px rail sits directly left of it.
        rail_x = channel_left - round((7 + 3.5) * scale)
        rail_y = channel_top + channel_height // 2
        press((rail_x, rail_y), (rail_x - round(57 * scale), rail_y))
        assert preferences()["width"]>210
        cli("theme","set","light",app=app)
        cli("language","set","zh-CN",app=app)
        light = capture("light")
        press(point(130,60))
        spectrum=capture("fft")
        assert ImageChops.difference(spectrum.crop(region),light.crop(region)).getbbox()
        assert not cli("inspect",app=app)["display_errors"]
        call("leave.click")
        assert not cli("status","tape.file",app=app)["tape.file"]
    finally:
        win32gui.SetWindowPos(hwnd,win32con.HWND_NOTOPMOST,0,0,0,0,flags)
        cli("stop",app=app)
    again=cli("run",kit/"examples/signal_desk","--hidden")
    app=again["app"]
    try:
        call("tape.load","path="+str(path))
        call("tape.seek","cursor=1024")
        restored=capture("restored", f"{round(before.width/scale)}x{round(before.height/scale)}")
        assert not cli("status","port.connected",app=app)["port.connected"]
        assert restored.size==before.size
        assert ImageChops.difference(restored.crop(region),before.crop(region)).getbbox()
        assert light.getpixel((1,1))!=restored.getpixel((1,1))
    finally:
        cli("stop",app=app)


try:
    fft_check()
    exercise()
    print("Replay, clip, CSV/PNG/SVG, FFT, mouse, view settings passed")
finally:
    (out/"results.json").write_text(json.dumps(events,indent=2),"utf8")
