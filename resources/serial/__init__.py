"""Windows serial resource. Opening a port always requires an explicit call."""
import os
import re
import threading
import winreg

import serial

from corig import action
from corig.streams import Stream


class Serial:
    """One exclusive 8N1 connection and bounded receive/transmit histories."""

    def __init__(self, port: str = "", baudrate: int = 115200):
        self.port = port.upper()
        self.baudrate = baudrate
        self._device: serial.Serial | None = None
        self._reader: threading.Thread | None = None
        self._stop = threading.Event()
        self._lock = threading.Lock()
        self.rx = Stream[bytes | None]()
        self._rx = bytearray()
        self._tx = bytearray()
        self._received = self._sent = 0
        self._error = ""
        self.scan()

    @action
    def scan(self) -> None:
        """Refresh Windows port names, including virtual pairs without USB metadata."""
        ports = set()
        try:
            with winreg.OpenKey(winreg.HKEY_LOCAL_MACHINE, r"HARDWARE\DEVICEMAP\SERIALCOMM") as key:
                for index in range(winreg.QueryInfoKey(key)[1]):
                    name = winreg.EnumValue(key, index)[1].upper()
                    if re.fullmatch(r"COM[1-9]\d*", name):
                        ports.add(name)
        except FileNotFoundError:
            pass
        self.ports = sorted(ports, key=lambda name: int(name[3:]))

    @action
    def open(self, port: str = "", baudrate: int | None = None) -> None:
        """Connect using the given port and baud rate or the previously selected settings."""
        if os.getenv("CORIG_PREVIEW")=="1":
            raise RuntimeError("Serial devices are unavailable in preview")
        if self._device and self._device.is_open:
            raise ValueError("Already connected. Close before changing settings.")
        self.close()
        name = (port or self.port).upper()
        rate = self.baudrate if baudrate is None else baudrate
        if not re.fullmatch(r"COM[1-9]\d*", name):
            raise ValueError("Select a COM port")
        if not 1 <= rate <= 4_000_000:
            raise ValueError("Baud rate must be between 1 and 4000000")
        device = serial.Serial(name, rate, timeout=0.05, write_timeout=1)
        # Ask the Windows driver for burst headroom before starting the reader.
        device.set_buffer_size(rx_size=131072, tx_size=4096)
        self._device = device
        self.port, self.baudrate = name, rate
        self._error = ""
        self.clear()
        self._stop.clear()
        self._reader = threading.Thread(target=self._receive, args=(device,), daemon=True)
        self._reader.start()

    def _receive(self, device: serial.Serial) -> None:
        """Drain independently of rendering, keeping only the latest bytes for inspection."""
        try:
            while not self._stop.is_set():
                data = device.read(max(1, min(16384, device.in_waiting)))
                if data:
                    with self._lock:
                        self._received += len(data)
                        self._rx.extend(data)
                        del self._rx[:-2048]
                    # The preview has a byte limit. Subscribers always receive the full read.
                    self.rx.publish(data)
        except Exception as exc:
            if not self._stop.is_set():
                with self._lock:
                    self._error = str(exc)
                device.close()
        finally:
            self.rx.publish(None)

    @action
    def send(self, data: str, mode: str = "text") -> None:
        """Write exact UTF-8 text or hex byte pairs without appending line endings."""
        if not self._device or not self._device.is_open:
            raise ValueError("Not connected")
        if mode == "hex":
            try:
                payload = bytes.fromhex(data)
            except ValueError as exc:
                raise ValueError("Expected hex byte pairs") from exc
        elif mode == "text":
            payload = data.encode("utf-8")
        else:
            raise ValueError("Mode must be text or hex")
        if not 1 <= len(payload) <= 4096:
            raise ValueError("Send between 1 and 4096 bytes")
        written = self._device.write(payload)
        with self._lock:
            self._sent += written
            self._tx.extend(payload[:written])
            del self._tx[:-2048]
        if written != len(payload):
            raise OSError(f"Partial write: {written}/{len(payload)} bytes")

    @action
    def clear(self) -> None:
        """Clear display history and counters without flushing the driver."""
        with self._lock:
            self._rx.clear()
            self._tx.clear()
            self._received = self._sent = 0

    @action
    def close(self) -> None:
        """Stop the reader before releasing its handle. Safe to call again."""
        self._stop.set()
        if self._reader:
            self._reader.join()
            self._reader = None
        if self._device:
            self._device.close()
            self._device = None

    def view(self, variant="connection", *, name="port", show_baudrate=None, show_refresh=None, **style):
        """Present any number of views of this one open connection."""
        from corig.ui import View, _style
        if variant not in ("compact","full","connection","indicator","statistics"):
            raise ValueError("Unknown serial view: "+variant)
        expanded = variant in ("connection","full")
        return View(self, "serial", name=name, view=variant,
                    show_baudrate=expanded if show_baudrate is None else show_baudrate,
                    show_refresh=expanded if show_refresh is None else show_refresh, **_style(style))

    def state(self) -> dict:
        """Snapshot counters and bounded histories under one lock."""
        with self._lock:
            return dict(port=self.port, baudrate=self.baudrate, ports=self.ports,
                        connected=bool(self._device and self._device.is_open),
                        rx_bytes=self._received, tx_bytes=self._sent,
                        rx_hex=self._rx.hex(), tx_hex=self._tx.hex(), error=self._error)
