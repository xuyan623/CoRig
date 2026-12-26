"""A single dashboard for one or more named serial connections."""
from pathlib import Path


class Terminal:
    page = Path(__file__).with_name("terminal.html")

    def __init__(self, **devices):
        if not devices:
            raise ValueError("Terminal requires a named device")
        self.devices = devices

    def fields(self, snapshot: dict) -> list[str]:
        """Send byte histories losslessly. Each panel selects its own display encoding."""
        fields = []
        for name in self.devices:
            s = snapshot[name]
            fields.extend([name, s["port"], str(s["baudrate"]), ",".join(s["ports"]),
                           "1" if s["connected"] else "0", str(s["rx_bytes"]), str(s["tx_bytes"]),
                           s["rx_hex"], s["tx_hex"], s["action_error"] or s["error"],
                           "1" if s.get("simulated") else "0"])
        return fields
