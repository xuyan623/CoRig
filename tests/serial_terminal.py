"""Run the built application against two existing Windows com0com pairs."""
from contextlib import ExitStack
import json
import os
from pathlib import Path
import subprocess
import sys
from evidence import workspace
import time

from PIL import Image, ImageChops
import serial
from virtual_ports import pairs
import win32api
import win32con
import win32gui

exe = Path(sys.argv[1]).resolve()
root = Path(__file__).resolve().parents[1]
out = workspace()
os.environ["LOCALAPPDATA"] = str(out/"profile")
report = []
active = set()


def cli(*args, error=None):
    command = [exe, *args]
    if args[0] in ("run", "status", "call", "capture"):
        command.append("--full")
    result = subprocess.run(command, capture_output=True, timeout=35)
    report.append(dict(args=list(map(str, args)), code=result.returncode,
                       stderr=result.stderr.decode()))
    if error:
        assert result.returncode and error in report[-1]["stderr"], report[-1]
        return
    assert result.returncode == 0, report[-1]
    info = json.loads(result.stdout)
    report[-1]["result"] = info
    if args[0] == "run":
        active.add(info["app"])
    if args[0] == "stop":
        active.remove(info["app"])
    return info


def wait_state(app, key, expected):
    for _ in range(8):
        state = cli("status", "--app", app)["resources"]["a"]
        if state[key] == expected:
            return state
        time.sleep(.1)
    raise AssertionError((key, expected, state))


def capture(app, label, hidden=True):
    path = out / (label + ".png")
    info = cli("capture", "--app", app, "--output", path)
    if hidden:
        assert not info["visible"] and not info["shows"] and not info["activations"]
    with Image.open(path) as img:
        assert img.size == (info["width"], info["height"])
        return img.convert("RGB")


def assert_released(port):
    """Actually reclaim the exclusive handle, including after forced host termination."""
    for _ in range(30):
        try:
            with serial.Serial(port, 115200):
                report.append(dict(reopened=port))
                return
        except serial.SerialException:
            time.sleep(.1)
    raise AssertionError(f"{port} not released")


def web(hwnd, button, text=""):
    """Invoke an actual browser control on this test application's window."""
    script = r"""
    $ErrorActionPreference='Stop'
    Add-Type -AssemblyName UIAutomationClient
    $root=[System.Windows.Automation.AutomationElement]::FromHandle([intptr]HWND)
    function Find-Element($name) {
        $condition=[System.Windows.Automation.PropertyCondition]::new(
            [System.Windows.Automation.AutomationElement]::NameProperty,$name)
        # WebView2 exposes its accessibility tree asynchronously after navigation.
        for ($i=0; $i -lt 40; $i++) {
            $element=$root.FindFirst([System.Windows.Automation.TreeScope]::Descendants,$condition)
            if ($element) {return $element}
            Start-Sleep -Milliseconds 100
        }
        throw "Missing UI control: $name"
    }
    if ('BUTTON' -eq 'Send' -and !(Find-Element 'reply from peer')) {
        throw 'Incoming text did not reach the live Web view'
    }
    if ('PAYLOAD') {
        $inputField = Find-Element 'Payload'
        $inputField.GetCurrentPattern([System.Windows.Automation.ValuePattern]::Pattern).SetValue('PAYLOAD')
    }
    $button = Find-Element 'BUTTON'
    $button.GetCurrentPattern([System.Windows.Automation.InvokePattern]::Pattern).Invoke()
    """
    subprocess.run(["pwsh", "-NoProfile", "-Command",
                    script.replace("HWND", str(hwnd)).replace("BUTTON", button).replace("PAYLOAD", text)],
                   timeout=15, check=True)
    report.append(dict(web=button, text=text))


def verify():
    (a, peer_a), (b, peer_b) = pairs(2)
    report.append(dict(pairs=[[a, peer_a], [b, peer_b]]))
    with ExitStack() as stack:
        left = stack.enter_context(serial.Serial(peer_a, 115200, timeout=2, write_timeout=2))
        right = stack.enter_context(serial.Serial(peer_b, 9600, timeout=2, write_timeout=2))
        info = cli("run", root / "resources/terminal/examples/dual_serial.py", "--hidden")
        app = info["app"]
        assert {a, b} <= set(info["resources"]["a"]["ports"])
        assert "a.send" in cli("inspect", "--app", app)["interfaces"]
        cli("call", "a.send", "data=closed", "--app", app, error="Not connected")
        cli("call", "a.open", f"port={a}", "baudrate=0", "--app", app, error="Baud rate")
        cli("call", "a.open", f"port={a}", "--app", app)
        cli("call", "b.open", f"port={a}", "--app", app, error="could not open port")
        connected = cli("call", "b.open", f"port={b}", "baudrate=9600", "--app", app)
        assert connected["resources"]["b"]["baudrate"] == 9600
        before = capture(app, "connected")
        one = "A / sample 01\r\nTemperature: 23.7 C".encode()
        two = b"B / sample 02\r\nVoltage: 12.6 V"
        left.write(one)
        right.write(two)
        wait_state(app, "rx_hex", one.hex())
        cli("call", "a.send", "data=PING + & = | %", "--app", app)
        assert left.read(14) == b"PING + & = | %"
        cli("call", "b.send", "mode=hex", "data=FF 0", "--app", app, error="hex byte pairs")
        response = b"\x00\xff\x80\x0d\x0a"
        state = cli("call", "b.send", "mode=hex", "data=00 FF 80 0D 0A", "--app", app)["resources"]
        assert right.read(5) == response
        assert state["b"]["rx_hex"] == two.hex() and state["b"]["tx_hex"] == response.hex()
        assert state["a"]["tx_bytes"] == 14 and state["a"]["rx_hex"] == one.hex()
        after = capture(app, "traffic")
        diff = ImageChops.difference(before, after)
        w, h = diff.size
        for start in (0, w//2):
            assert diff.crop((start, 0, start+w//2, h)).getbbox()
        text = "串口 A • 数据"
        cli("call", "a.send", f"data={text}", "--app", app)
        assert left.read(len(text.encode())) == text.encode()
        cli("call", "a.clear", "--app", app)
        payload = bytes(range(256))*16
        left.write(payload)
        state = wait_state(app, "rx_bytes", len(payload))
        assert state["rx_hex"] == payload[-2048:].hex()
        closed = cli("call", "a.close", "--app", app)["resources"]
        assert closed["b"]["connected"] and not closed["a"]["connected"]
        assert_released(a)
        cli("stop", "--app", app)
        assert_released(b)

        # Reuse the exact connection through CLI and UI, in both directions.
        info = cli("run", root / "resources/terminal/examples/single_serial.py")
        app, hwnd = info["app"], info["hwnd"]
        cli("call", "a.open", f"port={a}", "--app", app)
        web(hwnd, "Disconnect")
        wait_state(app, "connected", False)
        assert_released(a)
        web(hwnd, "Connect")
        wait_state(app, "connected", True)
        left.write(b"reply from peer")
        wait_state(app, "rx_hex", b"reply from peer".hex())
        web(hwnd, "Send", "UI + & = | %")
        assert left.read(12) == b"UI + & = | %"
        wait_state(app, "tx_bytes", 12)
        web(hwnd, "HEX")
        capture(app, "web-hex", False)
        win32gui.PostMessage(hwnd, win32con.WM_CLOSE, 0, 0)
        assert_released(a)
        assert app not in {item["app"] for item in cli("list")}
        active.remove(app)

        info = cli("run", root / "resources/terminal/examples/single_serial.py", "--hidden")
        cli("call", "a.open", f"port={a}", "--app", info["app"])
        handle = win32api.OpenProcess(win32con.PROCESS_TERMINATE, False, info["host"])
        win32api.TerminateProcess(handle, 7)
        handle.Close()
        assert_released(a)
        assert info["app"] not in {item["app"] for item in cli("list")}
        active.remove(info["app"])


try:
    cli("language","set","en-US")
    verify()
    report.append(dict(passed=True))
    print("Serial integration passed")
finally:
    for app in active:
        subprocess.run([exe, "stop", "--app", app], capture_output=True, timeout=15)
    (out / "report.json").write_text(json.dumps(report, indent=2), encoding="utf8")
