"""Check real UI Automation names, keyboard focus, localization and external dictionaries."""
from pathlib import Path
import ctypes
import json
import win32api
import win32gui
import win32con
import os
import subprocess
import sys
from evidence import workspace
import time
import tomllib

from PIL import Image, ImageChops

root = Path(__file__).resolve().parents[1]
out = workspace()
kit = Path(sys.argv[1]).resolve()
env = dict(os.environ,LOCALAPPDATA=str(out/"profile"),PATH=os.environ["SystemRoot"]+"/System32")


def cli(*args):
    r = subprocess.run([kit/"corig.exe",*args],cwd=out,env=env,capture_output=True,timeout=35)
    assert not r.returncode, r.stderr.decode()
    return json.loads(r.stdout)


def automate(hwnd, name, action):
    """Target a single WebView by handle. Never send global keystrokes."""
    script = r"""
    $ErrorActionPreference='Stop'
    Add-Type -AssemblyName UIAutomationClient
    $root=[System.Windows.Automation.AutomationElement]::FromHandle([intptr]::Parse($env:TARGET))
    $cond=[System.Windows.Automation.PropertyCondition]::new(
        [System.Windows.Automation.AutomationElement]::NameProperty,$env:LABEL)
    $b=$root.FindFirst([System.Windows.Automation.TreeScope]::Descendants,$cond)
    if (!$b) {throw "No match for $env:LABEL"}
    if ($env:ACTION -eq 'location') {
        $r=$b.Current.BoundingRectangle
        Write-Output ([int]($r.Left+$r.Width/2))
        Write-Output ([int]($r.Top+$r.Height/2))
    } elseif ($env:ACTION -eq 'focus'){
        $b.SetFocus()
        Start-Sleep -Milliseconds 250
        if (!$b.Current.HasKeyboardFocus) {throw 'Missing keyboard focus'}
    } elseif ($env:ACTION -eq 'invoke') {
        if ($b.Current.ControlType -eq [System.Windows.Automation.ControlType]::ToolTip) {throw 'Matched tooltip'}
        $expand=$null
        if ($b.TryGetCurrentPattern([System.Windows.Automation.ExpandCollapsePattern]::Pattern,[ref]$expand)) {
            $expand.Expand()
        } else {
            $b.GetCurrentPattern([System.Windows.Automation.InvokePattern]::Pattern).Invoke()
        }
    }
    """
    return subprocess.run(["pwsh","-NoProfile","-Command",script],check=True,timeout=15,
                   env=dict(os.environ,TARGET=str(hwnd),LABEL=name,ACTION=action),stdout=subprocess.PIPE).stdout


def check_messages():
    sys.path.insert(0,str(kit/"sdk"))
    import languages
    from corig import tr
    assert {"en-US","zh-CN","system"} <= set(cli("language","list"))
    assert cli("language","get")["language"]=="system"
    for key in ("en-US","zh-CN"):
        messages = tomllib.loads((kit/"locales"/(key+".toml")).read_text("utf8"))
        assert all(messages.values())
        if key=="en-US":
            base = messages.keys()
        else:
            assert messages.keys()==base
    # Exercise the same discovery on a new directory without changing the installed kit.
    owner = out/"extension"
    languages.BASE = owner
    (owner/"locales").mkdir(parents=True)
    (owner/"locales/fr-FR.toml").write_text('label="Essai {count}"\n',"utf8")
    (owner/"locales/en-US.toml").write_text('hint="Fallback"\n',"utf8")
    languages.PROJECT = kit/"examples/signal_desk"
    assert "fr-FR" in languages.available()
    languages.presentation("fr-FR")
    assert languages.text(tr("label",count="A&B"))=="Essai A&B"
    assert languages.text(tr("hint"))=="Fallback"
    assert languages.text(tr("unknown"))=="[unknown]"
    assert languages.text(tr("title",owner="app")).startswith("SignalDesk")
    assert languages.text("label")=="label"


def check_controls():
    cli("language","set","en-US")
    instance = cli("run",kit/"examples/controls")
    args = ["--app",instance["app"]]
    try:
        cli("call","speed.set_value","value=1900",*args)
        cli("call","direction.set_value","value=Reverse",*args)
        cli("capture","--output",out/"before.png",*args)
        hwnd = instance["hwnd"]
        ctypes.windll.user32.SetThreadDpiAwarenessContext(ctypes.c_void_p(-4))
        point = tuple(map(int,automate(hwnd,"More","location").split()))
        flags = win32con.SWP_NOSIZE | win32con.SWP_NOMOVE | win32con.SWP_NOACTIVATE
        win32gui.SetWindowPos(hwnd, win32con.HWND_TOPMOST, 0,0,0,0,flags)
        time.sleep(.25)
        target = win32gui.WindowFromPoint(point)
        assert target==hwnd or win32gui.IsChild(hwnd,target), (point,win32gui.GetWindowRect(hwnd),win32gui.GetForegroundWindow()==hwnd)
        previous = win32api.GetCursorPos()
        try:
            win32api.SetCursorPos(point)
            time.sleep(.45)
            cli("capture","--output",out/"hover.png",*args)
        finally:
            win32gui.SetWindowPos(hwnd, win32con.HWND_NOTOPMOST, 0,0,0,0,flags)
            if win32api.GetCursorPos()==point:
                win32api.SetCursorPos(previous)
        automate(hwnd,"More","focus")
        cli("capture","--output",out/"focus.png",*args)
        with Image.open(out/"before.png") as a, Image.open(out/"focus.png") as b:
            assert ImageChops.difference(a.convert("RGB"),b.convert("RGB")).getbbox()
        cli("language","set","zh-CN",*args)
        assert cli("status","direction.value",*args)["direction.value"]=="Reverse"
        assert cli("status","speed.value",*args)["speed.value"]==1900
        automate(instance["hwnd"],"更多","invoke")
        time.sleep(.3)
        cli("capture","--output",out/"menu.png",*args)
        automate(instance["hwnd"],"重置设置","invoke")
        time.sleep(.3)
        assert cli("status","speed.value",*args)["speed.value"]==1200
    finally:
        cli("stop",*args)


check_messages()
check_controls()
print("Language fallback, accessible labels, focus and menu action passed.")
