"""Discover installed com0com test endpoints by driver identity."""
import re
import subprocess


def pairs(count: int) -> list:
    """Never send test traffic to a physical or Bluetooth port."""
    script = r"""
    Get-CimInstance Win32_SerialPort | ForEach-Object {
        Write-Output "$($_.DeviceID) $($_.PNPDeviceID)"
    }
    """
    ports = subprocess.check_output(["pwsh", "-NoProfile", "-Command", script], text=True)
    found = {}
    for line in ports.splitlines():
        match = re.fullmatch(r"(COM\d+) COM0COM\\PORT\\CNC([AB])(\d+)", line)
        if match:
            port, side, index = match.groups()
            found.setdefault(index, {})[side] = port
    result = [(p["A"], p["B"]) for p in found.values() if len(p) == 2]
    if len(result) < count:
        raise RuntimeError("Insufficient com0com pairs")
    return result[:count]
