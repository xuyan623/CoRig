"""Windows serial resource. Opening a port always requires an explicit call."""
import os
import re
import threading
import winreg

import serial

from corig import action
from corig.streams import Stream

_DATA_BITS = (5, 6, 7, 8)
_PARITY_CODES = {"none": "N", "even": "E", "odd": "O", "mark": "M", "space": "S"}
_PARITY_ALIASES = {"n": "none", "e": "even", "o": "odd", "m": "mark", "s": "space"}
_STOP_BITS = (1, 1.5, 2)
_FLOW_ALIASES = {
    "none": "none", "off": "none",
    "rtscts": "rtscts", "rts_cts": "rtscts", "rts/cts": "rtscts", "rts-cts": "rtscts",
    "hardware": "rtscts",
    "xonxoff": "xonxoff", "xon/xoff": "xonxoff", "xon-xoff": "xonxoff", "software": "xonxoff",
    "dsrdtr": "dsrdtr", "dtrdsr": "dsrdtr", "dtr_dsr": "dsrdtr", "dtr/dsr": "dsrdtr",
    "dtr-dsr": "dsrdtr",
}


def _parse_integer(value, label: str) -> int:
    """Accept Python integers and CLI text while rejecting booleans and fractions."""
    if isinstance(value, bool):
        raise ValueError(f"{label} must be an integer")
    if isinstance(value, int):
        return value
    if isinstance(value, str) and re.fullmatch(r"[+-]?\d+", value.strip()):
        return int(value.strip())
    raise ValueError(f"{label} must be an integer")


def _normalize_baudrate(value) -> int:
    rate = _parse_integer(value, "Baud rate")
    if not 1 <= rate <= 4_000_000:
        raise ValueError("Baud rate must be between 1 and 4000000")
    return rate


def _normalize_data_bits(value) -> int:
    bits = _parse_integer(value, "Data bits")
    if bits not in _DATA_BITS:
        raise ValueError("Data bits must be 5, 6, 7 or 8")
    return bits


def _normalize_parity(value) -> str:
    if not isinstance(value, str):
        raise ValueError("Parity must be none, even, odd, mark or space")
    name = value.strip().lower()
    name = _PARITY_ALIASES.get(name, name)
    if name not in _PARITY_CODES:
        raise ValueError("Parity must be none, even, odd, mark or space")
    return name


def _normalize_stop_bits(value):
    if isinstance(value, bool):
        raise ValueError("Stop bits must be 1, 1.5 or 2")
    if isinstance(value, str):
        try:
            number = float(value.strip())
        except ValueError:
            raise ValueError("Stop bits must be 1, 1.5 or 2") from None
    elif isinstance(value, (int, float)):
        number = float(value)
    else:
        raise ValueError("Stop bits must be 1, 1.5 or 2")
    if number not in _STOP_BITS:
        raise ValueError("Stop bits must be 1, 1.5 or 2")
    return 1.5 if number == 1.5 else int(number)


def _normalize_flow(value) -> str:
    if not isinstance(value, str):
        raise ValueError("Flow must be none, rtscts, xonxoff or dsrdtr")
    name = _FLOW_ALIASES.get(value.strip().lower())
    if name is None:
        raise ValueError("Flow must be none, rtscts, xonxoff or dsrdtr")
    return name


def _parse_flag(value) -> bool:
    """Accept booleans, 0/1 and the true/false text sent by CLI callers."""
    if isinstance(value, bool):
        return value
    if isinstance(value, int) and value in (0, 1):
        return bool(value)
    if isinstance(value, str):
        text = value.strip().lower()
        if text in ("true", "1", "on", "yes"):
            return True
        if text in ("false", "0", "off", "no"):
            return False
    raise ValueError("Expected true or false")


def _is_open(device) -> bool:
    try:
        return bool(device and device.is_open)
    except Exception:
        return False


def _line_state(device, name: str) -> tuple[bool, bool]:
    """Report whether a control line is exposed and its current value."""
    try:
        return True, bool(getattr(device, name))
    except Exception:
        return False, True


class Serial:
    """One exclusive connection with configurable framing/flow and bounded histories."""

    def __init__(self, port: str = "", baudrate: int = 115200,
                 data_bits: int = 8, parity: str = "none", stop_bits: float = 1, flow: str = "none", *,
                 simulation=None):
        self.simulation = simulation
        self.port = port.upper()
        self.baudrate = _normalize_baudrate(baudrate)
        self.data_bits = _normalize_data_bits(data_bits)
        self.parity = _normalize_parity(parity)
        self.stop_bits = _normalize_stop_bits(stop_bits)
        self.flow = _normalize_flow(flow)
        self._device: serial.Serial | None = None
        self._reader: threading.Thread | None = None
        self._stop = threading.Event()
        self._lock = threading.Lock()
        self.rx = Stream[bytes | None]()
        self._rx = bytearray()
        self._tx = bytearray()
        self._received = self._sent = 0
        self._error = ""
        self._dtr = self._rts = True
        self._dtr_supported = self.flow != "dsrdtr"
        self._rts_supported = self.flow != "rtscts"
        self.scan()

    @action
    def scan(self) -> None:
        """Refresh Windows port names, including virtual pairs without USB metadata."""
        if self.simulation is not None:
            self.ports = ["SIM"]
            return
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
    def open(self, port: str = "", baudrate: int | None = None, data_bits: int | None = None,
             parity: str | None = None, stop_bits: float | None = None, flow: str | None = None) -> None:
        """Connect using the given port and serial settings, or the previously selected settings."""
        if _is_open(self._device):
            raise ValueError("Already connected. Close before changing settings.")
        try:
            name, rate, bits, parity_value, stops, flow_value = self._resolve(
                port, baudrate, data_bits, parity, stop_bits, flow)
        except ValueError as exc:
            self._set_error(str(exc))
            raise
        if self.simulation is not None:
            if port and port.upper() != "SIM":
                self._refuse("Only SIM is available")
            self._open_simulation(rate, bits, parity_value, stops, flow_value)
            return
        if os.getenv("CORIG_PREVIEW") == "1" or os.getenv("CORIG_DEMO") == "1":
            self._refuse("Serial devices are unavailable in preview", RuntimeError)
        if not re.fullmatch(r"COM[1-9]\d*", name):
            self._refuse("Select a COM port")
        self._open_device(name, rate, bits, parity_value, stops, flow_value)

    def _resolve(self, port, baudrate, data_bits, parity, stop_bits, flow):
        name = (port or self.port).upper()
        rate = _normalize_baudrate(self.baudrate if baudrate is None else baudrate)
        bits = _normalize_data_bits(self.data_bits if data_bits is None else data_bits)
        parity_value = _normalize_parity(self.parity if parity is None else parity)
        stops = _normalize_stop_bits(self.stop_bits if stop_bits is None else stop_bits)
        flow_value = _normalize_flow(self.flow if flow is None else flow)
        return name, rate, bits, parity_value, stops, flow_value

    def _refuse(self, message: str, kind=ValueError):
        self._set_error(message)
        raise kind(message)

    def _set_error(self, message: str) -> None:
        with self._lock:
            self._error = message

    def _open_simulation(self, rate, bits, parity_value, stops, flow_value) -> None:
        try:
            self.simulation.open(self._accept)
        except Exception as exc:
            self._set_error(str(exc))
            raise
        with self._lock:
            self._stop.clear()
            self._device = self.simulation
            self.port = "SIM"
            self.baudrate, self.data_bits = rate, bits
            self.parity, self.stop_bits, self.flow = parity_value, stops, flow_value
            self._dtr = self._rts = True
            self._dtr_supported = flow_value != "dsrdtr"
            self._rts_supported = flow_value != "rtscts"
            self._error = ""
        self.clear()

    def _open_device(self, name, rate, bits, parity_value, stops, flow_value) -> None:
        self.close()
        options = dict(bytesize=bits, parity=_PARITY_CODES[parity_value], stopbits=stops,
                       timeout=0.05, write_timeout=1,
                       xonxoff=flow_value == "xonxoff",
                       rtscts=flow_value == "rtscts",
                       dsrdtr=flow_value == "dsrdtr")
        try:
            device = serial.Serial(name, rate, **options)
        except Exception as exc:
            self._set_error(str(exc))
            raise
        try:
            # Ask the Windows driver for burst headroom before starting the reader.
            device.set_buffer_size(rx_size=131072, tx_size=4096)
        except BaseException as exc:
            try:
                device.close()
            except Exception:
                pass
            self._set_error(str(exc))
            raise
        dtr_supported, dtr_value = _line_state(device, "dtr")
        rts_supported, rts_value = _line_state(device, "rts")
        with self._lock:
            self._device = device
            self.port, self.baudrate = name, rate
            self.data_bits, self.parity = bits, parity_value
            self.stop_bits, self.flow = stops, flow_value
            self._dtr, self._rts = dtr_value, rts_value
            self._dtr_supported = dtr_supported and flow_value != "dsrdtr"
            self._rts_supported = rts_supported and flow_value != "rtscts"
            self._error = ""
            self._stop.clear()
        self.clear()
        reader = threading.Thread(target=self._receive, args=(device,), daemon=True)
        try:
            reader.start()
        except BaseException as exc:
            self._disconnect(exc, device)
            raise
        self._reader = reader

    def _disconnect(self, error, device=None) -> None:
        """Detach a failed transport and keep the first error visible in state."""
        with self._lock:
            self._stop.set()
            current = self._device
            if device is None or current is device:
                self._device = None
            else:
                current = None
            if error is not None and not self._error:
                self._error = str(error)
        if current is not None:
            try:
                current.close()
            except Exception:
                pass

    def _accept(self, data):
        """Both transports feed the same history, counters and full-rate subscribers."""
        if data is None:
            with self._lock:
                if (not self._stop.is_set() and self.simulation is not None
                        and self._device is self.simulation):
                    self._device = None
                    if not self._error:
                        self._error = "Disconnected"
            self.rx.publish(None)
            return
        with self._lock:
            self._received += len(data)
            self._rx.extend(data)
            del self._rx[:-2048]
        self.rx.publish(data)

    def _receive(self, device: serial.Serial) -> None:
        """Drain independently of rendering, keeping only the latest bytes for inspection."""
        try:
            while not self._stop.is_set():
                if not _is_open(device):
                    raise OSError("Device disconnected")
                data = device.read(max(1, min(16384, device.in_waiting)))
                if data:
                    self._accept(data)
        except Exception as exc:
            if not self._stop.is_set():
                self._disconnect(exc, device)
        finally:
            self.rx.publish(None)

    @action
    def send(self, data: str, mode: str = "text", encoding: str = "utf-8", ending: str = "") -> None:
        """Write encoded text with an optional terminator, or exact hex byte pairs."""
        if not _is_open(self._device):
            raise ValueError("Not connected")
        if mode == "hex":
            if ending:
                raise ValueError("Include terminators in the hex payload")
            try:
                payload = bytes.fromhex(data)
            except ValueError as exc:
                raise ValueError("Expected hex byte pairs") from exc
        elif mode == "text":
            payload = (data + ending).encode(encoding)
        else:
            raise ValueError("Mode must be text or hex")
        if not 1 <= len(payload) <= 4096:
            raise ValueError("Send between 1 and 4096 bytes")
        device = self._device
        try:
            written = device.write(payload)
        except Exception as exc:
            self._disconnect(exc, device)
            raise
        with self._lock:
            self._sent += written
            self._tx.extend(payload[:written])
            del self._tx[:-2048]
        if written != len(payload):
            message = f"Partial write: {written}/{len(payload)} bytes"
            with self._lock:
                if not self._error:
                    self._error = message
            raise OSError(message)

    def _line_argument(self, enabled, value) -> bool:
        if enabled is not None and value is not None:
            raise ValueError("Supply enabled or value, not both")
        return _parse_flag(True if enabled is None and value is None else value if enabled is None else enabled)

    def _line_unavailable(self, line: str) -> str:
        if line == "rts" and self.flow == "rtscts":
            return "RTS control is unavailable with rtscts flow control"
        if line == "dtr" and self.flow == "dsrdtr":
            return "DTR control is unavailable with dsrdtr flow control"
        return f"{line.upper()} control is unavailable"

    @action
    def dtr(self, enabled=None, *, value=None) -> None:
        """Set the DTR output line high or low. dsrdtr flow control owns the line."""
        self._set_line("dtr", self._line_argument(enabled, value))

    @action
    def rts(self, enabled=None, *, value=None) -> None:
        """Set the RTS output line high or low. rtscts flow control owns the line."""
        self._set_line("rts", self._line_argument(enabled, value))

    def _set_line(self, line: str, enabled: bool) -> None:
        with self._lock:
            device = self._device
            if not _is_open(device):
                raise ValueError("Not connected")
            supported = self._dtr_supported if line == "dtr" else self._rts_supported
            if not supported:
                raise ValueError(self._line_unavailable(line))
            simulation = self.simulation is not None
        if simulation:
            with self._lock:
                if self._device is not device or not _is_open(device):
                    raise ValueError("Not connected")
                if line == "dtr":
                    self._dtr = enabled
                else:
                    self._rts = enabled
            return
        try:
            setattr(device, line, enabled)
        except Exception as exc:
            if not _is_open(device):
                self._disconnect(exc, device)
            else:
                with self._lock:
                    if line == "dtr":
                        self._dtr_supported = False
                    else:
                        self._rts_supported = False
                    if not self._error:
                        self._error = str(exc)
            raise OSError(f"{line.upper()} control failed: {exc}") from exc
        with self._lock:
            if self._device is device:
                if line == "dtr":
                    self._dtr = enabled
                else:
                    self._rts = enabled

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
        with self._lock:
            device, self._device = self._device, None
        reader, self._reader = self._reader, None
        if reader and reader is not threading.current_thread():
            reader.join()
        if device:
            try:
                device.close()
            except Exception as exc:
                with self._lock:
                    if not self._error:
                        self._error = str(exc)

    def view(self, variant="connection", *, name="port", show_baudrate=None, show_refresh=None, **style):
        """Present any number of views of this one open connection."""
        from corig.ui import View, _style
        if variant not in ("compact", "full", "connection", "indicator", "statistics"):
            raise ValueError("Unknown serial view: " + variant)
        expanded = variant in ("connection", "full")
        return View(self, "serial", name=name, view=variant,
                    show_baudrate=expanded if show_baudrate is None else show_baudrate,
                    show_refresh=expanded if show_refresh is None else show_refresh, **_style(style))

    def state(self) -> dict:
        """Snapshot counters, settings, control lines and bounded histories under one lock."""
        with self._lock:
            return dict(port=self.port, baudrate=self.baudrate, ports=list(self.ports),
                        data_bits=self.data_bits, parity=self.parity, stop_bits=self.stop_bits, flow=self.flow,
                        simulated=self.simulation is not None, connected=_is_open(self._device),
                        dtr=self._dtr, rts=self._rts,
                        dtr_supported=self._dtr_supported, rts_supported=self._rts_supported,
                        rx_bytes=self._received, tx_bytes=self._sent,
                        rx_hex=self._rx.hex(), tx_hex=self._tx.hex(), error=self._error)
