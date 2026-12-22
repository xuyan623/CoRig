"""Offline Beta 9 round 4 checks for Serial framing, flow, lines, errors and simulation.

Only the actual corig.traffic.Loopback simulation path and real Serial code paths that
finish before any port I/O (construction, scan, validation, preview refusal) are run.
Real COM-port behavior is listed in UNTESTED and is not claimed by this test.
"""
import importlib
import json
import os
from pathlib import Path
import re
import sys
import time

from evidence import workspace

kit = Path(sys.argv[1]).resolve(strict=True)
root = Path(__file__).resolve().parents[1]
out = workspace()
os.environ.update(CORIG_SCOPE=out.name, CORIG_DATA=str(out / "data"))
sys.path.insert(0, str(kit / "sdk" if (kit / "sdk").is_dir() else root / "sdk"))

from corig import App, ui
from corig.resources.serial import Serial
from corig.traffic import Loopback

serial_resource = importlib.import_module("corig.resources.serial")

UNTESTED = (
    "Real COM port open and pyserial keyword forwarding (bytesize/parity/stopbits/xonxoff/rtscts/dsrdtr)",
    "Real reader thread receive, hardware error disconnect, and reopen on a physical port",
    "Real write failure and partial-write handling on a physical port",
    "Real DTR/RTS output line control and driver support probing",
)


def expect_error(error_type, text, function):
    """Require one call to raise the expected error type and message fragment."""
    try:
        function()
    except error_type as error:
        assert text in str(error), (text, str(error))
        return error
    raise AssertionError(f"Expected {error_type.__name__} containing {text!r}")


def wait_until(predicate, timeout=2.0):
    deadline = time.monotonic() + timeout
    while time.monotonic() < deadline:
        if predicate():
            return True
        time.sleep(0.005)
    return predicate()


def test_defaults_and_validation():
    port = Serial(simulation=Loopback())
    state = port.state()
    assert state["port"] == "" and state["ports"] == ["SIM"]
    assert state["baudrate"] == 115200
    assert state["data_bits"] == 8 and state["parity"] == "none"
    assert state["stop_bits"] == 1 and state["flow"] == "none"
    assert state["connected"] is False and state["error"] == ""
    assert state["dtr"] is True and state["rts"] is True
    assert state["dtr_supported"] is True and state["rts_supported"] is True
    for key in ("rx_bytes", "tx_bytes", "rx_hex", "tx_hex"):
        assert key in state
    port.close()

    custom = Serial(simulation=Loopback(), baudrate=9600, data_bits=7, parity="even",
                    stop_bits=1.5, flow="xonxoff")
    state = custom.state()
    assert (state["baudrate"], state["data_bits"], state["parity"], state["stop_bits"], state["flow"]) == (
        9600, 7, "even", 1.5, "xonxoff")
    custom.close()

    alias = Serial(simulation=Loopback(), parity="E", stop_bits=2.0, flow="hardware")
    state = alias.state()
    assert state["parity"] == "even" and state["stop_bits"] == 2 and state["flow"] == "rtscts"
    assert state["rts_supported"] is False and state["dtr_supported"] is True
    alias.close()

    numeric = Serial(simulation=Loopback(), data_bits="7", parity="N", stop_bits="1.5", flow="software")
    state = numeric.state()
    assert (state["data_bits"], state["parity"], state["stop_bits"], state["flow"]) == (7, "none", 1.5, "xonxoff")
    numeric.close()

    for kwargs in (dict(data_bits=4), dict(data_bits=9), dict(data_bits=True), dict(data_bits=8.5),
                   dict(parity="bogus"), dict(parity=8), dict(stop_bits=0), dict(stop_bits=3),
                   dict(stop_bits=True), dict(stop_bits="wide"), dict(flow="bogus"), dict(flow=1),
                   dict(baudrate=0), dict(baudrate=4_000_001), dict(baudrate=True)):
        try:
            Serial(simulation=Loopback(), **kwargs)
        except ValueError:
            pass
        else:
            raise AssertionError(f"Invalid settings accepted: {kwargs}")


def test_simulation_open_control_and_transport():
    peer = Loopback(bytes.upper, delay_ms=20)
    port = Serial(simulation=peer)
    received = []
    unsubscribe = port.rx.subscribe(received.append)
    try:
        expect_error(ValueError, "Data bits", lambda: port.open(data_bits=9))
        state = port.state()
        assert state["connected"] is False and state["data_bits"] == 8
        assert "Data bits" in state["error"]

        port.open(baudrate=57600, data_bits=7, parity="odd", stop_bits=1.5, flow="rtscts")
        state = port.state()
        assert state["connected"] is True and state["port"] == "SIM"
        assert (state["baudrate"], state["data_bits"], state["parity"], state["stop_bits"], state["flow"]) == (
            57600, 7, "odd", 1.5, "rtscts")
        assert state["error"] == "" and state["dtr"] is True and state["rts"] is True
        assert state["dtr_supported"] is True and state["rts_supported"] is False

        expect_error(ValueError, "Already connected", port.open)
        expect_error(ValueError, "rtscts", lambda: port.rts(False))
        assert port.state()["rts"] is True

        port.dtr(False)
        assert port.state()["dtr"] is False
        port.dtr(value="true")
        assert port.state()["dtr"] is True
        port.dtr(enabled=0)
        assert port.state()["dtr"] is False
        expect_error(ValueError, "true or false", lambda: port.dtr("maybe"))
        expect_error(ValueError, "not both", lambda: port.dtr(True, value=False))
        assert port.state()["dtr"] is False

        port.send("ab", ending="\r\n")
        assert port.state()["tx_bytes"] == 4 and port.state()["tx_hex"] == "61620d0a"
        peer.advance(19)
        assert port.state()["rx_bytes"] == 0
        peer.advance(1)
        assert port.state()["rx_bytes"] == 4 and port.state()["rx_hex"] == "41420d0a"
        assert received[-1] == b"AB\r\n"

        port.send("01 ff", mode="hex")
        assert port.state()["tx_bytes"] == 6 and port.state()["tx_hex"] == "61620d0a01ff"
        peer.advance(20)
        assert port.state()["rx_bytes"] == 6 and port.state()["rx_hex"] == "41420d0a01ff"

        tx_before = port.state()["tx_bytes"]
        peer.inject(b"XY")
        state = port.state()
        assert state["rx_bytes"] == 8 and state["rx_hex"] == "41420d0a01ff5859"
        assert state["tx_bytes"] == tx_before

        expect_error(ValueError, "Mode", lambda: port.send("x", mode="raw"))
        expect_error(ValueError, "terminators", lambda: port.send("01", mode="hex", ending="\n"))
        expect_error(ValueError, "hex", lambda: port.send("0", mode="hex"))
        expect_error(ValueError, "1 and 4096", lambda: port.send(""))
        expect_error(ValueError, "1 and 4096", lambda: port.send("x" * 4097))

        port.clear()
        state = port.state()
        assert state["rx_bytes"] == 0 and state["tx_bytes"] == 0
        assert state["rx_hex"] == "" and state["tx_hex"] == ""
        assert state["connected"] is True and state["data_bits"] == 7

        port.send("cd")
        assert port.state()["tx_bytes"] == 2
        port.close()
        state = port.state()
        assert state["connected"] is False and state["error"] == ""
        assert state["port"] == "SIM" and state["data_bits"] == 7 and state["flow"] == "rtscts"
        assert received[-1] is None
        expect_error(ValueError, "Not connected", lambda: port.send("x"))
        expect_error(ValueError, "Not connected", lambda: port.dtr(True))
        expect_error(ValueError, "Not connected", lambda: port.rts(True))
        expect_error(ValueError, "Only SIM", lambda: port.open(port="COM3"))
        assert port.state()["connected"] is False

        port.open()
        state = port.state()
        assert state["connected"] is True and state["error"] == ""
        assert (state["baudrate"], state["data_bits"], state["parity"], state["stop_bits"], state["flow"]) == (
            57600, 7, "odd", 1.5, "rtscts")
        assert state["dtr"] is True and state["rts"] is True
        peer.advance(100)
        assert port.state()["rx_bytes"] == 0
        port.close()
        port.close()
        assert port.state()["connected"] is False
    finally:
        unsubscribe()


def test_simulation_flows_and_disconnect():
    peer = Loopback()
    port = Serial(simulation=peer, flow="dsrdtr")
    received = []
    unsubscribe = port.rx.subscribe(received.append)
    try:
        port.open()
        state = port.state()
        assert state["dtr_supported"] is False and state["rts_supported"] is True
        expect_error(ValueError, "dsrdtr", lambda: port.dtr(True))
        port.rts(False)
        assert port.state()["rts"] is False
        port.close()

        port.open(flow="none")
        state = port.state()
        assert state["flow"] == "none" and state["dtr_supported"] and state["rts_supported"]
        port.dtr(False)
        port.rts(False)
        state = port.state()
        assert state["dtr"] is False and state["rts"] is False
        port.dtr(True)
        port.rts(True)
        assert port.state()["dtr"] is True and port.state()["rts"] is True

        received.clear()
        peer.close()
        state = port.state()
        assert state["connected"] is False
        assert state["error"] == "Disconnected"
        assert received and received[-1] is None
        expect_error(ValueError, "Not connected", lambda: port.send("x"))
        expect_error(ValueError, "Not connected", lambda: port.dtr(True))

        port.open()
        state = port.state()
        assert state["connected"] is True and state["error"] == ""
        assert state["dtr"] is True and state["rts"] is True
        port.close()
    finally:
        unsubscribe()

    failure = OSError("responder failed")

    def respond(payload):
        raise failure

    peer = Loopback(respond)
    port = Serial(simulation=peer)
    received = []
    unsubscribe = port.rx.subscribe(received.append)
    try:
        port.open()
        error = expect_error(OSError, "responder failed", lambda: port.send("x"))
        assert error is failure
        state = port.state()
        assert state["connected"] is False and "responder failed" in state["error"]
        assert received and received[-1] is None
        port.open()
        assert port.state()["connected"] is True and port.state()["error"] == ""
        port.close()
    finally:
        unsubscribe()


def test_cli_invocation():
    app = App("Serial CLI")
    peer = Loopback(bytes.upper)
    port = Serial(simulation=peer)
    app.add("port", port)
    app.invoke("port.open", {"port": "sim", "baudrate": "57600", "data_bits": "7",
                             "parity": "E", "stop_bits": "1.5", "flow": "software"})
    state = port.state()
    assert state["connected"] is True and state["port"] == "SIM"
    assert state["baudrate"] == 57600 and state["data_bits"] == 7
    assert state["parity"] == "even" and state["stop_bits"] == 1.5 and state["flow"] == "xonxoff"
    app.invoke("port.dtr", {"enabled": "false"})
    app.invoke("port.rts", {"value": "false"})
    state = port.state()
    assert state["dtr"] is False and state["rts"] is False
    app.invoke("port.send", {"data": "hi"})
    state = port.state()
    assert state["tx_bytes"] == 2 and state["tx_hex"] == "6869"
    assert state["rx_bytes"] == 2 and state["rx_hex"] == "4849"
    app.invoke("port.close", {})
    assert port.state()["connected"] is False
    description = app.describe()
    assert "data_bits" in description["port.open"]["signature"]
    assert "port.dtr" in description and "port.rts" in description
    assert "DTR" in description["port.dtr"]["description"]
    assert "RTS" in description["port.rts"]["description"]
    view = ui.connection(port, variant="statistics", name="link_stats")
    assert view.kind == "serial" and view.options["view"] == "statistics"


def test_real_offline_guards():
    """Exercise real Serial construction, registry scan, validation and preview refusal without opening a port."""
    previous_preview, previous_demo = os.environ.get("CORIG_PREVIEW"), os.environ.get("CORIG_DEMO")
    os.environ.pop("CORIG_PREVIEW", None)
    os.environ.pop("CORIG_DEMO", None)
    try:
        port = Serial()
        state = port.state()
        assert state["port"] == "" and state["connected"] is False and state["error"] == ""
        assert state["baudrate"] == 115200 and state["data_bits"] == 8
        assert state["parity"] == "none" and state["stop_bits"] == 1 and state["flow"] == "none"
        assert state["dtr_supported"] is True and state["rts_supported"] is True
        assert isinstance(state["ports"], list)
        assert all(re.fullmatch(r"COM[1-9]\d*", name) for name in state["ports"])
        assert state["ports"] == sorted(state["ports"], key=lambda name: int(name[3:]))
        port.scan()
        assert isinstance(port.state()["ports"], list)
        expect_error(ValueError, "Not connected", lambda: port.send("x"))
        expect_error(ValueError, "Not connected", lambda: port.dtr(True))
        expect_error(ValueError, "Not connected", lambda: port.rts(True))
        port.clear()
        view = port.view("compact")
        assert view.kind == "serial" and view.options["view"] == "compact"

        named = Serial("com7", 9600)
        named_state = named.state()
        assert named_state["port"] == "COM7" and named_state["baudrate"] == 9600
        assert named_state["connected"] is False
        named.close()

        expect_error(ValueError, "Select a COM port", lambda: port.open(port="USB1"))
        assert port.state()["connected"] is False and "COM port" in port.state()["error"]
        expect_error(ValueError, "Baud rate", lambda: port.open(port="COM1", baudrate=0))
        expect_error(ValueError, "Data bits", lambda: port.open(port="COM1", data_bits=9))
        expect_error(ValueError, "Parity", lambda: port.open(port="COM1", parity="bogus"))
        expect_error(ValueError, "Stop bits", lambda: port.open(port="COM1", stop_bits=3))
        expect_error(ValueError, "Flow", lambda: port.open(port="COM1", flow="bogus"))
        assert port.state()["connected"] is False
        port.close()
        assert port.state()["connected"] is False

        for invalid in (dict(data_bits=4), dict(data_bits=9), dict(parity="bogus"),
                        dict(stop_bits=3), dict(flow="bogus"), dict(baudrate=0)):
            try:
                Serial(**invalid)
            except ValueError:
                pass
            else:
                raise AssertionError(f"Invalid settings accepted: {invalid}")

        os.environ["CORIG_PREVIEW"] = "1"
        expect_error(RuntimeError, "unavailable in preview", lambda: port.open("COM1"))
        assert port.state()["connected"] is False
        assert "unavailable in preview" in port.state()["error"]
        os.environ.pop("CORIG_PREVIEW", None)
        os.environ["CORIG_DEMO"] = "1"
        expect_error(RuntimeError, "unavailable in preview", lambda: port.open("COM1"))
        assert port.state()["connected"] is False
    finally:
        if previous_preview is None:
            os.environ.pop("CORIG_PREVIEW", None)
        else:
            os.environ["CORIG_PREVIEW"] = previous_preview
        if previous_demo is None:
            os.environ.pop("CORIG_DEMO", None)
        else:
            os.environ["CORIG_DEMO"] = previous_demo


def main():
    tests = [
        ("defaults_and_validation", test_defaults_and_validation),
        ("simulation_open_control_and_transport", test_simulation_open_control_and_transport),
        ("simulation_flows_and_disconnect", test_simulation_flows_and_disconnect),
        ("cli_invocation", test_cli_invocation),
        ("real_offline_guards", test_real_offline_guards),
    ]
    completed = []
    for name, test in tests:
        test()
        completed.append(name)
    report = dict(ok=True, sections=completed, untested=list(UNTESTED),
                  serial_module=str(Path(serial_resource.__file__).resolve()), kit=str(kit))
    (out / "report.json").write_text(json.dumps(report, indent=2), "utf8")
    print(f"Serial Loopback and offline guard checks passed ({len(completed)} sections); "
          f"{len(UNTESTED)} real-port items remain untested")


if __name__ == "__main__":
    main()
