"""Beta 10 final-rework public contract, discovery and runtime consistency checks.

Run against the source tree (default):
    python -B tests/beta10_b13_contracts.py
Run against a packaged candidate toolkit (final delivery check):
    python -B tests/beta10_b13_contracts.py dist/CoRig
The source run reads the real SDK, public resource metadata and source CLI.  The
candidate run uses the candidate exe for every CLI call and uses a temporary
project copy for verify; it never edits global installs, projects or hardware.
"""
from __future__ import annotations
import ast
import contextlib
import importlib
import inspect
import io
import json
import os
from pathlib import Path
import re
import shutil
import subprocess
import sys
import tempfile
import threading
import time
import traceback
import tomllib

REPO = Path(__file__).resolve().parents[1]
SDK = REPO / "sdk"
sys.path.insert(0, str(SDK))
KIT = Path(sys.argv[1]).resolve() if len(sys.argv) > 1 else None
PACKAGED = bool(KIT and (KIT.is_file() or (KIT / "corig.exe").is_file()))
VERIFY_KIT = KIT if PACKAGED else (Path(os.environ["CORIG_VERIFY_KIT"]).resolve() if os.environ.get("CORIG_VERIFY_KIT") else None)
OUT = REPO / "build" / "verification" / "b10-final-rework" / "evidence" / "P1-1" / "latest"
WORK = Path(tempfile.mkdtemp(prefix="b13-contracts-", dir=str(REPO / "build" / "tmp"))) if (REPO / "build" / "tmp").is_dir() else Path(tempfile.mkdtemp(prefix="b13-contracts-"))
for sub in ("data", "profile", "user"):
    (WORK / sub).mkdir(parents=True, exist_ok=True)
ENV = {k: v for k, v in os.environ.items() if not k.upper().startswith("CORIG_")}
ENV.update(CORIG_DATA=str(WORK / "data"), CORIG_SCOPE="b13-contracts",
           USERPROFILE=str(WORK / "user"), LOCALAPPDATA=str(WORK / "profile"),
           PYTHONDONTWRITEBYTECODE="1", PYTHONUTF8="1", CORIG_VERIFY_KIT=str(VERIFY_KIT or ""))
os.environ.update({k: ENV[k] for k in ("CORIG_DATA", "CORIG_SCOPE", "USERPROFILE", "LOCALAPPDATA")})

import catalog  # noqa: E402  (after isolated data paths)
import corig  # noqa: E402
from corig import App, ui  # noqa: E402
from contracts import discovery, schema  # noqa: E402

REPORT = {"mode": "packaged" if PACKAGED else "source+optional-package-verify", "checks": {}, "assertions": 0}
COUNTS = {}
FAILURES = []


def check(section, condition, detail=""):
    COUNT["value"] += 1
    if not condition:
        raise AssertionError(f"{section}: {detail}")


COUNT = {"value": 0}


def cli(*args, allow_failure=False, exe_kit=None, timeout=180):
    """Invoke one real CLI and require the documented exit status."""
    kit = exe_kit if exe_kit is not None else KIT
    if kit:
        exe = str(kit) if kit.is_file() else str(kit / "corig.exe")
        command = [exe]
    else:
        command = [sys.executable, "-B", str(SDK / "cli.py"), str(REPO)]
    process = subprocess.run([*command, *map(str, args)], cwd=str(WORK), env=ENV,
                             capture_output=True, timeout=timeout)
    if not allow_failure:
        if process.returncode != 0:
            raise AssertionError((args, process.returncode, process.stdout[-1200:], process.stderr[-1200:]))
    try:
        return process.returncode, json.loads(process.stdout.decode("utf8"))
    except Exception as error:
        raise AssertionError((args, process.returncode, process.stdout[-800:], process.stderr[-1200:])) from error


def json_cli(*args, **kwargs):
    code, value = cli(*args, **kwargs)
    return value


def run_verify(*args, timeout=180):
    """Run the real verify command through the packaged kit or the native host."""
    if KIT:
        return subprocess.run([*cli_command(), *map(str, args)], cwd=str(WORK), env=ENV, capture_output=True, timeout=timeout)
    native = Path(os.environ.get("CORIG_VERIFY_EXE", str(REPO / "build" / "host" / "Release" / "corig.exe")))
    if not native.is_file():
        return None
    return subprocess.run([sys.executable, "-B", str(SDK / "cli.py"), str(native), *map(str, args)], cwd=str(WORK), env=ENV, capture_output=True, timeout=timeout)


def cli_command():
    kit = KIT
    return [str(kit) if kit.is_file() else str(kit / "corig.exe")] if kit else [sys.executable, "-B", str(SDK / "cli.py"), str(REPO)]


def chunks(values, size):
    for index in range(0, len(values), size):
        yield values[index:index + size]


def expect(error_type, text, action):
    COUNT["value"] += 1
    try:
        action()
    except error_type as error:
        if text is not None and text not in str(error):
            raise AssertionError(f"expected {text!r} in {str(error)!r}") from error
        return str(error)
    except Exception as error:
        raise AssertionError(f"expected {error_type.__name__}, got {type(error).__name__}: {error}") from error
    raise AssertionError(f"expected {error_type.__name__} ({text!r}) but no error was raised")


def section(name):
    def wrap(fn):
        before = COUNT["value"]
        try:
            fn()
        except Exception as error:
            FAILURES.append({"section": name, "error": f"{type(error).__name__}: {error}", "trace": traceback.format_exc()})
        finally:
            COUNTS[name] = COUNT["value"] - before
            REPORT["checks"][name] = COUNTS[name]
        return fn
    return wrap


# ---------------------------------------------------------------------------
# 1. Generated discovery consistency: no hand-maintained list of SDK members.
# ---------------------------------------------------------------------------
@section("discovery")
def discovery_consistency():
    runtime = discovery.runtime_api()
    ui_rows = discovery.ui_api()
    capabilities = json_cli("capabilities")
    check("discovery", set(capabilities["runtime"]) == set(runtime),
          f"runtime capability drift: +{set(capabilities['runtime'])-set(runtime)} -{set(runtime)-set(capabilities['runtime'])}")
    check("discovery", set(capabilities["ui"]) == set(ui_rows),
          f"UI capability drift: +{set(capabilities['ui'])-set(ui_rows)} -{set(ui_rows)-set(capabilities['ui'])}")
    REPORT["members"] = {"runtime": len(runtime), "ui": len(ui_rows)}
    # Every discovered runtime member: CLI contract signature equals the real
    # inspected callable; contract rows are structurally complete.
    runtime_rows = {}
    # A bare name prefers an existing UI factory, so colliding runtime helpers
    # (today: corig.action) must be queried through the explicit runtime namespace.
    runtime_lookup = {key: ("runtime." + key if key in ui_rows else key) for key in runtime}
    for group in chunks(sorted(runtime), 24):
        rows = json_cli("describe", *(runtime_lookup[key] for key in group), "--contract")
        check("discovery", len(rows) == len(group), (group[:2], len(rows)))
        for key, row in zip(group, rows):
            runtime_rows[key] = row
            fn = runtime[key][0]
            # A descriptor is read on an instance, never called with the hidden getter signature.
            owner, _, attr = key.rpartition(".")
            descriptor = inspect.getattr_static(runtime[owner][0], attr, None) if owner in runtime else None
            if isinstance(descriptor, property):
                check("discovery", fn is descriptor.fget, (key, "wrong getter"))
                check("discovery", row.get("access") == ("read-write" if descriptor.fset else "read-only"), (key, row))
                check("discovery", row.get("actions") == [] and row.get("state") == [attr], (key, row))
                actual = ""
            else:
                actual = str(inspect.signature(fn))
            check("discovery", row.get("signature") == actual, (key, "signature", row.get("signature"), actual))
            check("discovery", not row.get("error") and row.get("identity", "").startswith("runtime."), (key, row))
            # Properties have an access mode in place of a call signature; both are required above.
            interface = "access" if isinstance(descriptor, property) else "signature"
            for field in ("name", interface, "behavior", "lifecycle", "presentation", "verification", "composition", "returns", "example", "imports", "requires"):
                check("discovery", field in row and row[field] not in (None, ""), (key, "empty", field))
            check("discovery", isinstance(row.get("actions"), list) and isinstance(row.get("state"), list), (key, "state/actions"))
    # Every UI factory row comes from the live corig.ui namespace.
    ui_full = {}
    for group in chunks(sorted(ui_rows), 25):
        rows = json_cli("describe", *group, "--contract")
        check("discovery", len(rows) == len(group), (group[:2], len(rows)))
        for key, row in zip(group, rows):
            ui_full[key] = row
            fn = getattr(ui, key)
            check("discovery", row.get("signature") == str(inspect.signature(fn)), (key, "signature", row.get("signature"), str(inspect.signature(fn))))
            check("discovery", row.get("identity") == "ui." + key, (key, row.get("identity")))
            for field in ("behavior", "units", "composition", "verification", "returns"):
                check("discovery", row.get(field) not in (None, ""), (key, "empty", field))
    # Brief and brief+guide are projections of the same contract, not another API.
    combined = [("ui", key) for key in sorted(ui_rows)] + [("runtime", key) for key in sorted(runtime)]
    for group in chunks(combined, 25):
        lookup = [key if kind == "ui" else runtime_lookup[key] for kind, key in group]
        briefs = json_cli("describe", *lookup, "--brief")
        guides = json_cli("describe", *lookup, "--brief", "--guide")
        check("discovery", len(briefs) == len(guides) == len(group), (len(group), len(briefs), len(guides)))
        for (kind, key), brief, guided in zip(group, briefs, guides):
            full = ui_full[key] if kind == "ui" else runtime_rows[key]
            check("discovery", brief.get("signature") == full["signature"], (key, "brief signature"))
            check("discovery", brief.get("imports") == full["imports"], (key, "brief imports"))
            check("discovery", guided.get("signature") == full["signature"], (key, "guide signature"))
            if "access" in full:
                for projection in (brief, guided):
                    check("discovery", projection.get("access") == full["access"] and not projection.get("actions"), (key, projection))
            if "behavior" in brief:
                check("discovery", brief["behavior"] == full.get("behavior"), (key, "brief behavior"))
            check("discovery", guided.get("guide_kind") in ("recipe", "fragment"), (key, guided.get("guide_kind")))
            check("discovery", isinstance(guided.get("guide"), str) and guided["guide"].strip(), (key, "guide body"))
            if guided["guide_kind"] == "fragment":
                check("discovery", guided.get("imports") and isinstance(guided.get("requires"), list), (key, "fragment imports/requires"))
            # A recipe is expected to be complete runnable Python; fragments are snippets.
            if guided["guide_kind"] == "recipe":
                try:
                    ast.parse(guided["guide"])
                except SyntaxError as error:
                    raise AssertionError((key, "invalid guide python", str(error))) from error
    # Stable actions detail matches the generated contract.
    targets = ["App", "App.path", "App.every", "ParameterGrid", "ParameterBatch", "Serial", "ui.custom", "ui.select", "ui.toolbar"]
    action_rows = json_cli("describe", *targets, "--actions")
    full_rows = json_cli("describe", *targets, "--contract")
    for key, actions, full in zip(targets, action_rows, full_rows):
        check("discovery", actions.get("actions") == full.get("actions"), (key, actions.get("actions"), full.get("actions")))
    REPORT["brief_guide_checked"] = len(ui_rows) + len(runtime)


@section("resources")
def resource_discovery():
    """Resource rows derive from real resource.toml/source metadata and CLI."""
    records = []
    for metadata_path in sorted((REPO / "resources").glob("*/resource.toml")):
        info = tomllib.loads(metadata_path.read_text("utf8"))
        resource_id = info["id"]
        described = catalog.describe(resource_id)
        # Explicit resource namespace: native names such as button/number collide
        # with (and are intentionally shadowed by) bare UI factories.
        resource_name = "resource." + resource_id
        row = json_cli("describe", resource_name, "--contract")[0]
        class_name = next(iter(described["classes"]))
        methods = described["classes"][class_name]["methods"]
        constructor = methods.get("__new__", methods.get("__init__"))
        check("resources", row.get("signature") == constructor["signature"], (resource_id, "constructor signature"))
        if "__new__" in methods:
            # Compare the effective class call to Python itself when a factory overrides construction.
            cls = getattr(importlib.import_module("corig.resources."+resource_id), class_name)
            check("resources", row["signature"] == str(inspect.signature(cls)), (resource_id, row["signature"]))
        check("resources", row.get("title") == info["name"], (resource_id, "title", row.get("title"), info["name"]))
        check("resources", row.get("tags") == info.get("tags", []), (resource_id, "tags"))
        expected_events = [name for name in described["classes"][next(iter(described["classes"]))]["methods"] if not name.startswith("_")]
        if resource_id == "waveform":
            # Public inspection/configuration helpers added by discovery itself.
            for helper in ("configure", "channel_meta"):
                if helper not in expected_events:
                    expected_events.append(helper)
        check("resources", row.get("events") == expected_events, (resource_id, "method discovery", row.get("events"), expected_events))
        for field in ("behavior", "lifecycle", "composition", "returns", "units", "example"):
            check("resources", isinstance(row.get(field), str) and row[field].strip(), (resource_id, "empty", field))
        if described.get("instruments"):
            # Native instruments declare operations/properties in their package schema.
            expected_actions, expected_state = [], []
            for instrument in described["instruments"]:
                for target, source in ((expected_state, instrument.get("properties")), (expected_actions, instrument.get("actions"))):
                    for name in source or {}:
                        if name not in target:
                            target.append(name)
            check("resources", row.get("actions") == expected_actions and row.get("state") == expected_state,
                  (resource_id, "native schema mismatch", row.get("actions"), expected_actions, row.get("state"), expected_state))
        else:
            check("resources", isinstance(row.get("actions"), list) and isinstance(row.get("state"), list), (resource_id, "actions/state"))
            module = importlib.import_module("corig.resources." + resource_id)
            cls = getattr(module, next(iter(described["classes"])))
            for action in row["actions"]:
                check("resources", callable(getattr(cls, action, None)), (resource_id, "declared action is not callable", action))
        brief = json_cli("describe", resource_name, "--brief")[0]
        guided = json_cli("describe", resource_name, "--brief", "--guide")[0]
        check("resources", brief.get("signature") == row["signature"] and guided.get("signature") == row["signature"], (resource_id, "brief/guide signature"))
        check("resources", guided.get("guide_kind") in ("recipe", "fragment") and guided.get("guide", "").strip(), (resource_id, "guide"))
        records.append({"resource": resource_id, "signature": row["signature"], "views": sorted(info.get("views", {})), "actions": row["actions"], "state": row["state"]})
    REPORT["resources"] = records
    check("resources", len(records) >= 6, records)


# ---------------------------------------------------------------------------
# 2. Serial: connection, framing, variants, combination and failures.
# ---------------------------------------------------------------------------
@section("serial")
def serial_contract():
    from corig.resources.serial import Serial
    from corig.traffic import Loopback, Terminal
    row = json_cli("describe", "serial", "--contract")[0]
    peer = Loopback(respond=lambda data: b"echo:" + data, delay_ms=5)
    port = Serial(simulation=peer)
    initial = port.state()
    check("serial", set(initial) == set(row["state"]), ("state keys", sorted(set(initial) ^ set(row["state"]))))
    check("serial", initial["simulated"] is True and initial["connected"] is False and initial["ports"] == ["SIM"], initial)
    check("serial", set(row["actions"]) | {"view"} == set(row["events"]), (row["actions"], row["events"]))
    # All declared framing modes are accepted; defaults remain 8N1 none.
    check("serial", (initial["baudrate"], initial["data_bits"], initial["parity"], initial["stop_bits"], initial["flow"]) == (115200, 8, "none", 1, "none"), initial)
    for parity in ("none", "even", "odd", "mark", "space", "N", "E", "O", "M", "S", "MARK", " even "):
        check("serial", Serial(parity=parity, simulation=Loopback()).parity in ("none", "even", "odd", "mark", "space"), parity)
    for alias, canonical in (("off", "none"), ("hardware", "rtscts"), ("rts-cts", "rtscts"), ("software", "xonxoff"), ("xon-xoff", "xonxoff"), ("dtrdsr", "dsrdtr"), ("dtr-dsr", "dsrdtr")):
        check("serial", Serial(flow=alias, simulation=Loopback()).flow == canonical, (alias, canonical))
    for bits, stops in (("7", "1.5"), (5, 2), (6, "2.0")):
        probe = Serial(data_bits=bits, stop_bits=stops, simulation=Loopback())
        check("serial", (probe.data_bits, probe.stop_bits) == (int(bits), 1.5 if float(stops) == 1.5 else int(float(stops))), (bits, stops, probe.state()))
    for bad in (0, 4_000_001, True, 115200.5, "fast", None):
        expect(ValueError, "Baud rate", lambda bad=bad: Serial(baudrate=bad, simulation=Loopback()))
    for bad in (4, 9, True, "8.0", None):
        expect(ValueError, "Data bits", lambda bad=bad: Serial(data_bits=bad, simulation=Loopback()))
    for bad in ("", "seven", 1, None):
        expect(ValueError, "Parity", lambda bad=bad: Serial(parity=bad, simulation=Loopback()))
    for bad in (0, True, "1.2", None):
        expect(ValueError, "Stop bits", lambda bad=bad: Serial(stop_bits=bad, simulation=Loopback()))
    for bad in ("", "auto", 1, None):
        expect(ValueError, "Flow", lambda bad=bad: Serial(flow=bad, simulation=Loopback()))
    # Open explicitly; a loopback port only accepts SIM and reports real state.
    expect(ValueError, "Only SIM", lambda: port.open(port="COM3"))
    check("serial", port.state()["connected"] is False and "Only SIM" in port.state()["error"], port.state())
    port.open(baudrate="57600", data_bits="7", parity="even", stop_bits="1.5", flow="rtscts")
    opened = port.state()
    check("serial", opened["connected"] is True and opened["error"] == "", opened)
    check("serial", (opened["baudrate"], opened["data_bits"], opened["parity"], opened["stop_bits"], opened["flow"]) == (57600, 7, "even", 1.5, "rtscts"), opened)
    check("serial", opened["rts_supported"] is False and opened["dtr_supported"] is True, opened)
    expect(ValueError, "Already connected", lambda: port.open())
    expect(ValueError, "RTS control is unavailable", lambda: port.rts(False))
    expect(ValueError, "Supply enabled or value", lambda: port.dtr(False, value=True))
    port.dtr(False); check("serial", opened["dtr"] is True and port.state()["dtr"] is False, port.state())
    port.dtr(value=True); check("serial", port.state()["dtr"] is True, port.state())
    # Send formats and frame boundaries; RX/TX are bounded to the latest 2048 bytes.
    expect(ValueError, "Include terminators", lambda: port.send("41 42", mode="hex", ending="\r\n"))
    expect(ValueError, "Mode must be", lambda: port.send("x", mode="binary"))
    expect(ValueError, "Send between 1 and 4096", lambda: port.send("", mode="text"))
    expect(ValueError, "Expected hex byte pairs", lambda: port.send("xyz", mode="hex"))
    port.send("指令", ending="\r\n")
    port.send("41 42 0a", mode="hex")
    peer.advance(5)
    sent = port.state()
    check("serial", sent["tx_bytes"] == len("指令".encode("utf-8")) + 2 + 3 and sent["tx_hex"].endswith("e68c87e4bba40d0a41420a"), sent)
    check("serial", sent["rx_bytes"] == sent["tx_bytes"] + 2 * len(b"echo:") and sent["rx_hex"] == "6563686f3a" + ("指令".encode("utf-8") + b"\r\n").hex() + "6563686f3a41420a", sent)
    peer.inject(bytes(range(256)) * 10)
    bounded = port.state()
    check("serial", bounded["rx_bytes"] == sent["rx_bytes"] + 2560, bounded["rx_bytes"])
    check("serial", len(bytes.fromhex(bounded["rx_hex"])) == 2048, len(bounded["rx_hex"]))
    port.clear(); cleared = port.state()
    check("serial", cleared["rx_bytes"] == cleared["tx_bytes"] == 0 and cleared["rx_hex"] == cleared["tx_hex"] == "" and cleared["connected"] is True, cleared)
    # Every advertised view variant reuses this one port and keeps independent placement options.
    for variant in ("connection", "compact", "full", "indicator", "statistics"):
        view = port.view(variant, name="port_" + variant)
        check("serial", view.device is port and view.kind == "serial" and view.name == "port_" + variant, (variant, vars(view)))
        check("serial", view.options["view"] == variant and view.options["show_baudrate"] == (variant in ("connection", "full")) and view.options["show_refresh"] == (variant in ("connection", "full")), (variant, view.options))
    custom = port.view("connection", show_baudrate=False, show_refresh=False)
    check("serial", custom.options["show_baudrate"] is False and custom.options["show_refresh"] is False, custom.options)
    expect(ValueError, "Unknown serial view", lambda: port.view("missing"))
    # Terminal shares the same port object for rx; only explicit close releases it.
    terminal = Terminal(port, capacity=4096)
    check("serial", terminal.state()["capacity"] == 4096 and terminal.state()["port"] == "SIM", terminal.state())
    port.close(); port.close()
    stopped = port.state()
    check("serial", stopped["connected"] is False and peer.is_open is False and stopped["error"] == "" and stopped["baudrate"] == 57600 and stopped["data_bits"] == 7, stopped)
    terminal.close()
    # Preview/demo refuse a real serial device before opening; explicit Loopback remains usable.
    previous = dict(os.environ)
    try:
        os.environ["CORIG_PREVIEW"] = "1"
        real = Serial(port="COM9")
        expect(RuntimeError, "Serial devices are unavailable in preview", lambda: real.open())
        check("serial", real.state()["connected"] is False and "preview" in real.state()["error"], real.state())
        os.environ["CORIG_DEMO"] = "1"
        expect(RuntimeError, "Serial devices are unavailable in preview", lambda: real.open())
    finally:
        os.environ.clear(); os.environ.update(previous)
    REPORT["serial"] = {"state_keys": sorted(initial), "rx_tx_bytes": sent["tx_bytes"], "rx_bounded_hex": len(bounded["rx_hex"])}


@section("app-path")
def app_path_contract():
    import storage
    row = json_cli("describe", "App.path", "--contract")[0]
    check("app-path", row["returns"].startswith("pathlib.Path") and "existing pathlib.Path" in row["behavior"], row)
    live = App("Paths")
    check("app-path", live.mode == "live", live.mode)
    made = {}
    for area in ("data", "cache", "recordings", "temp", "config", "logs"):
        folder = live.path(area)
        check("app-path", isinstance(folder, Path) and folder.is_dir(), (area, folder))
        check("app-path", folder == storage.DIR[area] / "apps" / folder.name, (area, folder))
        made[area] = folder
    check("app-path", len(set(made.values())) == 6, made)
    check("app-path", live.path("data") == made["data"], "same area must be stable")
    custom = made["data"] / "reports" / "daily"
    check("app-path", not custom.exists(), "app.path does not create arbitrary subfolders itself")
    custom.mkdir(parents=True)
    check("app-path", custom.is_dir() and custom.parent.parent == made["data"], custom)
    for bad in ("", "Data", "data/reports", "../data", "unknown", "data/../cache", "cache/", None, 3):
        expect(ValueError, "Unknown storage area", lambda bad=bad: live.path(bad))
    check("app-path", live.path("data") == made["data"] and not (made["data"].parent / "unknown").exists(), "rejected area must not create storage")
    other = live.path("data", key="second-app")
    check("app-path", isinstance(other, Path) and other.is_dir() and other != made["data"], other)
    check("app-path", live.path("data", key="second-app") == other, "key must be stable within and across owners")
    other_app = App("Paths")
    check("app-path", other_app.path("data", key="second-app") == other, "explicit key is owner-independent")
    # Offline instances use isolated temp directories, separate from persistent paths.
    previous = dict(os.environ)
    try:
        os.environ["CORIG_PREVIEW"] = "1"
        offline = App("Offline paths")
        check("app-path", offline.mode == "preview", offline.mode)
        p = offline.path("data")
        check("app-path", p == offline.path("data") and p.is_dir(), p)
        check("app-path", p.name == "data" and p.parent.name == offline._offline_id and p.parent.parent.parent.name == "offline" and p.parent.parent.parent.parent == storage.DIR["temp"], p)
        check("app-path", made["data"] not in p.parents and made["config"] not in p.parents and made["recordings"] not in p.parents, p)
        offline_two = App("Offline paths")
        check("app-path", offline_two.path("data") != p and offline_two._offline_id != offline._offline_id, "offline runs must not share storage")
        offline_again = offline.path("data", key="custom")
        check("app-path", offline_again != p and offline_again.is_dir() and offline_again.name == "data" and offline_again.parent.name == offline._offline_id, offline_again)
    finally:
        os.environ.clear(); os.environ.update(previous)
    REPORT["app_path"] = {"areas": sorted(made), "offline_separate": True, "custom_key_separate": True}


@section("app-every")
def app_every_contract():
    row = json_cli("describe", "App.every", "--contract")[0]
    for unrelated in ("Job timed out", "busy: key", "on_done", "on_error"):
        check("app-every", unrelated not in row["behavior"], (unrelated, row["behavior"]))
    check("app-every", not ({"pending", "timed_out", "key"} & set(row["state"])), row["state"])
    check("app-every", row["actions"] == ["start", "stop", "report", "close"], row["actions"])
    check("app-every", row["returns"].startswith("corig.tasks.Job") and "repeats" in row["returns"], row["returns"])
    app = App("Every contract")
    app.mode = "demo"
    calls = []
    job = app.every(.01, lambda: calls.append(app.elapsed_ms), simulated=True)
    initial = job.state()
    for key in row["state"]:
        check("app-every", key in initial, (key, initial))
    check("app-every", initial["phase"] == "idle" and initial["running"] is False and initial["worker_alive"] is False and initial["count"] == 0, initial)
    # Construction is explicit; starting arms simulated time only, other work is untouched.
    check("app-every", calls == [] and app.elapsed_ms == 0, (calls, app.elapsed_ms))
    job.start(); job.start()
    armed = job.state()
    check("app-every", armed["phase"] == "running" and armed["running"] is True and armed["worker_alive"] is False, armed)
    app.advance(9)
    check("app-every", calls == [] and job.state()["count"] == 0, calls)
    app.advance(1)
    check("app-every", calls == [10] and job.state()["count"] == 1 and app.elapsed_ms == 10, (calls, job.state(), app.elapsed_ms))
    app.advance(25)
    check("app-every", calls == [10, 20, 30] and job.state()["count"] == 3 and app.elapsed_ms == 35, (calls, job.state(), app.elapsed_ms))
    job.report(42.5)
    check("app-every", job.state()["progress"] == 42.5 and job.state()["period"] == 0 and job.state()["missed"] == 0, job.state())
    expect(ValueError, "Expected 0..100", lambda: job.report(101))
    expect(ValueError, "Expected 0..100", lambda: job.report(-1))
    job.stop()
    stopped = job.state()
    check("app-every", stopped["phase"] == "cancelled" and stopped["running"] is False and stopped["cancelled"] is True, stopped)
    app.advance(100)
    check("app-every", calls == [10, 20, 30] and job.state()["count"] == 3, calls)
    # Explicit restart after stop re-arms at the current clock and is a new generation.
    first_generation = stopped["generation"]
    job.start()
    check("app-every", job.state()["phase"] == "running" and job.state()["running"] is True and job.state()["generation"] > first_generation, job.state())
    app.advance(10)
    check("app-every", calls == [10, 20, 30, 145] and job.state()["count"] == 4, (calls, job.state()))
    job.close()
    check("app-every", job.state()["closed"] is True and job.state()["running"] is False, job.state())
    expect(ValueError, "Job closed", job.start)
    # Interval validation and independent jobs sharing the same deadline.
    for bad in (0, -1, .0005, .0015, float("nan"), float("inf")):
        expect(ValueError, None, lambda bad=bad: app.every(bad, lambda: None, simulated=True))
    jobs = []
    order = []
    for index in range(2):
        other = app.every(.01, lambda index=index: order.append((index, app.elapsed_ms)), simulated=True)
        jobs.append(other); other.start()
    app.advance(10)
    check("app-every", order == [(0, 165), (1, 165)] or [item[0] for item in order] == [0, 1], order)
    for other in jobs:
        other.close()
    # A failing tick stops repeats, records the error once and poisons further advances.
    failing = App("Every failure"); failing.mode = "demo"
    attempts = []
    def explode():
        attempts.append(failing.elapsed_ms)
        raise ValueError("sim tick")
    broken = failing.every(.01, explode, simulated=True)
    broken.start()
    expect(ValueError, "sim tick", lambda: failing.advance(25))
    failed = broken.state()
    check("app-every", attempts == [10] and failed["phase"] == "failed" and failed["error"] == "sim tick" and failed["error_type"] == "ValueError" and failed["running"] is False and failed["count"] == 1, failed)
    expect(RuntimeError, "Simulation aborted at 10 ms: sim tick", lambda: failing.advance(1))
    broken.close()
    expect(ValueError, "Expected nonnegative offline milliseconds", lambda: app.advance(-1))
    app.mode = "live"
    expect(ValueError, "Expected nonnegative offline milliseconds", lambda: app.advance(1))
    # Real repeating worker: count counts completed callbacks; report and stop are cooperative.
    real_app = App("Every real")
    seen = []
    real = real_app.every(.01, lambda: seen.append(time.monotonic()))
    real.start()
    deadline = time.monotonic() + 2.0
    while real.state()["count"] < 2 and time.monotonic() < deadline:
        time.sleep(.005)
    real.report(30)
    during = real.state()
    check("app-every", during["count"] >= 2 and during["running"] is True and during["progress"] == 30, (seen, during))
    real.stop()
    after = real.state()
    check("app-every", after["phase"] == "cancelled" and after["running"] is False and after["cancelled"] is True, after)
    real.close()
    real_app_real = App("Every real failure")
    failed_calls = []
    def bad_real():
        failed_calls.append(1)
        raise RuntimeError("poll failed")
    bad = real_app_real.every(.01, bad_real)
    bad.start()
    deadline = time.monotonic() + 2.0
    while bad.state()["phase"] == "running" and time.monotonic() < deadline:
        time.sleep(.005)
    bad_state = bad.state()
    check("app-every", bad_state["phase"] == "failed" and bad_state["error"] == "poll failed" and bad_state["error_type"] == "RuntimeError" and bad_state["running"] is False and len(failed_calls) == 1, bad_state)
    bad.close()
    # A non-simulated preview job is suppressed (never starts a real worker).
    previous = dict(os.environ)
    try:
        os.environ["CORIG_PREVIEW"] = "1"
        preview_app = App("Preview every")
        fired = []
        suppressed = preview_app.every(.01, lambda: fired.append(1))
        suppressed.start()
        check("app-every", preview_app.mode == "preview" and suppressed.state()["phase"] == "idle" and suppressed.state()["running"] is False and fired == [], suppressed.state())
        suppressed.close()
        tick_only = preview_app.every(.01, lambda: fired.append(1), simulated=True)
        tick_only.start(); preview_app.advance(10)
        check("app-every", fired == [1] and tick_only.state()["count"] == 1, (fired, tick_only.state()))
        tick_only.close()
    finally:
        os.environ.clear(); os.environ.update(previous)
    REPORT["app_every"] = {"contract_state": row["state"], "simulated_calls": calls, "real_count": during["count"]}


# ---------------------------------------------------------------------------
# 3. UI contract controls: custom, select and toolbar.
# ---------------------------------------------------------------------------
@section("ui-custom")
def ui_custom_contract():
    from corig.components import Panel
    row = json_cli("describe", "ui.custom", "--contract")[0]
    calls = []
    def perform(amount=0, *, scope=None, **extra):
        calls.append({"amount": amount, "scope": scope, "extra": extra})
    def strict(amount=0):
        calls.append({"amount": amount})
    view = ui.custom(html="<p id=ready>ready</p>", state=lambda: {"ok": 1, "bad": object()},
                     actions={"perform": perform, "strict": strict}, name="vendor_panel",
                     mode="embedded", width=320, height="50%", padding=12, overflow="hidden", density="compact")
    panel = view.device
    check("ui-custom", isinstance(panel, Panel) and view.kind == "custom" and view.name == "vendor_panel", vars(view))
    for key, value in (("mode", "embedded"), ("width", 320), ("height", "50%"), ("padding", 12), ("overflow", "hidden"), ("density", "compact")):
        check("ui-custom", view.options.get(key) == value, (key, view.options))
    check("ui-custom", "ready" in panel.html and "<iframe" not in panel.html, panel.html)
    initial = panel.state()
    check("ui-custom", initial["data"] == {"ok": 1, "bad": None} and initial["invalid"] == {"$.bad": "object"}, initial)
    check("ui-custom", panel.invoke("perform", json.dumps({"amount": 2})) is None and calls[-1] == {"amount": 2, "scope": None, "extra": {}}, calls)
    # Routed payload scope or an explicit scope is injected only when accepted.
    panel.invoke("perform", json.dumps({"amount": 3, "$scope": "src.card"}), "src.card")
    check("ui-custom", calls[-1] == {"amount": 3, "scope": "src.card", "extra": {}}, calls[-1])
    panel.invoke("perform", json.dumps({"amount": 4}), "outer.card")
    check("ui-custom", calls[-1] == {"amount": 4, "scope": "outer.card", "extra": {}}, calls[-1])
    panel.invoke("strict", json.dumps({"amount": 5, "$scope": "src.card"}), "src.card")
    check("ui-custom", calls[-1] == {"amount": 5}, calls[-1])
    expect(ValueError, "Conflicting panel scopes: a and b", lambda: panel.invoke("perform", json.dumps({"$scope": "a"}), "b"))
    expect(ValueError, "Panel action scope conflicts with explicit scope argument", lambda: panel.invoke("perform", json.dumps({"$scope": "a", "scope": "b"}), "a"))
    expect(ValueError, "Expected panel scope string", lambda: panel.invoke("perform", "{}", 3))
    expect(ValueError, "Expected panel scope string", lambda: panel.invoke("perform", json.dumps({"$scope": 3}), ""))
    expect(ValueError, "Undeclared panel operation", lambda: panel.invoke("missing", "{}"))
    expect(ValueError, "Undeclared panel operation", lambda: panel.invoke("perform", "[1, 2]"))
    expect(ValueError, "Undeclared panel operation", lambda: panel.invoke("perform", "null"))
    expect(json.JSONDecodeError, None, lambda: panel.invoke("perform", "not-json"))
    expect(TypeError, None, lambda: panel.invoke("perform", {"amount": 1}))
    expect(TypeError, None, lambda: panel.invoke("strict", json.dumps({"unknown": 1})))
    # Source options are mutually exclusive and validated before any view exists.
    expect(ValueError, "Supply one panel path or HTML document", lambda: ui.custom())
    expect(ValueError, "Supply one panel path or HTML document", lambda: ui.custom(html="<p>x</p>", source="x.html"))
    expect(ValueError, "Expected mode", lambda: ui.custom(html="<p>x</p>", mode="overlay"))
    expect(ValueError, "Unsupported style", lambda: ui.custom(html="<p>x</p>", made_up=1))
    html_file = WORK / "panel.html"
    html_file.write_text("<!doctype html><html><head><style>.x{color:red}</style></head><body><div class=x>file</div></body></html>", "utf8")
    by_file = ui.custom(source=html_file, state={"count": 1, "items": [1, None, True]}, actions={"perform": perform})
    check("ui-custom", "file</div>" in by_file.device.html and by_file.options["mode"] == "fill" and "height" not in by_file.options, by_file.options)
    check("ui-custom", by_file.device.state() == {"data": {"count": 1, "items": [1, None, True]}, "invalid": {}}, by_file.device.state())
    by_file.device.close(); by_file.device.close()
    check("ui-custom", by_file.device.actions == {}, by_file.device.actions)
    expect(ValueError, "Undeclared panel operation", lambda: by_file.device.invoke("perform", "{}"))
    check("ui-custom", all(term in row["conditions"]["actions"] for term in ("$scope", "explicit scope", "injects scope only when", "conflicting or non-string scopes")), row["conditions"]["actions"])
    check("ui-custom", "height" in row["layout"] and "embedded" in row["layout"], row["layout"])
    REPORT["ui_custom"] = {"options": view.options, "invalid": initial["invalid"], "actions": sorted(row["actions"])}


@section("ui-select")
def ui_select_contract():
    row = json_cli("describe", "ui.select", "--contract")[0]
    brief = json_cli("describe", "ui.select", "--brief")[0]
    check("ui-select", "outer row" in brief["behavior"] and "minimum readable" in brief["behavior"] and "sizing" in row["conditions"], (brief.get("behavior"), row.get("conditions")))
    check("ui-select", "outer row" in row["layout"] and "flex:none" in row["layout"] and "minimum readable" in row["layout"], row["layout"])
    sel = ui.select("Mode", {"a": "Alpha", "b": "Beta"}, name="mode", value="b", width=260, min_width=180, font_size=14, radius=6, align="end")
    initial = sel.state()
    check("ui-select", initial == {"value": "b", "label": "Mode", "unit": "", "type": "select", "enabled": True, "visible": True, "readonly": False, "reason": "", "placeholder": "", "choices": ("a", "b"), "captions": ("Alpha", "Beta")}, initial)
    check("ui-select", sel.style["width"] == 260 and sel.style["min_width"] == 180 and sel.style["font_size"] == 14 and sel.style["radius"] == 6 and sel.style["align"] == "end", sel.style)
    narrowed = sel.view(width=120, min_width=100, font_size=16, align="start")
    check("ui-select", narrowed.kind == "select" and narrowed.device is sel and narrowed.options == {"width": 120, "min_width": 100, "font_size": 16, "radius": 6, "align": "start"}, vars(narrowed))
    check("ui-select", sel.style["width"] == 260 and sel.style["font_size"] == 14, sel.style)
    seen = []
    sel.on_change(seen.append)
    sel.set_value("a"); sel.set_value("a")
    check("ui-select", sel.state()["value"] == "a" and seen == ["a"], (sel.state(), seen))
    expect(ValueError, "Select an available option", lambda: sel.set_value("missing"))
    check("ui-select", sel.state()["value"] == "a" and seen == ["a"], "invalid key must not publish or notify")
    # Sequence identities become strings; mapping captions remain display-only.
    numeric = ui.select("Numeric", (1, 2, 3), value="2")
    check("ui-select", numeric.state()["value"] == "2" and numeric.state()["choices"] == ("1", "2", "3") and numeric.state()["captions"] == (), numeric.state())
    numeric.set_value("3")
    check("ui-select", numeric.state()["value"] == "3", numeric.state())
    expect(ValueError, "Select an available option", lambda: numeric.set_value(3))
    for bad in ({1: "One", "1": "Duplicate string key"}, ["", ""]):
        expect(ValueError, "Expected unique choices", lambda bad=bad: ui.select("Broken", bad))
    expect(ValueError, "Select an available option", lambda: ui.select("Bad", {"a": "A"}, value="z"))
    expect(ValueError, "Unsupported style", lambda: ui.select("Bad", {"a": "A"}, made_up="x"))
    # Dynamic choices are evaluated on each state()/paint; removal clears both views.
    live = {"a": "Alpha", "b": "Beta"}
    dynamic = ui.select("Dynamic", lambda: live, value="b")
    changes = []
    dynamic.on_change(changes.append)
    check("ui-select", dynamic.state()["value"] == "b" and changes == [], (dynamic.state(), changes))
    del live["b"]
    gone = dynamic.state()
    check("ui-select", gone["value"] == "" and dynamic.value == "" and gone["choices"] == ("a",) and changes == [], (gone, dynamic.value, changes))
    live["b"] = "Beta again"
    still = dynamic.state()
    check("ui-select", still["value"] == "" and still["captions"] == ("Alpha", "Beta again"), still)
    dynamic.set_value("b")
    check("ui-select", dynamic.state()["value"] == "b" and changes == ["b"], (dynamic.state(), changes))
    def exploding():
        raise RuntimeError("choices unavailable")
    expect(RuntimeError, "choices unavailable", lambda: ui.select("Failed", exploding))
    REPORT["ui_select"] = {"style": sel.style, "view_options": narrowed.options, "dynamic_cleared": gone["value"], "contract_has_sizing": "sizing" in row["conditions"]}


@section("ui-toolbar")
def ui_toolbar_contract():
    row = json_cli("describe", "ui.toolbar", "--contract")[0]
    brief = json_cli("describe", "ui.toolbar", "--brief")[0]
    for text in (row["layout"], row["conditions"]["mounting and priority"], row["conditions"]["responsive folding"]):
        check("ui-toolbar", all(word in text for word in ("primary", "secondary")), text)
    check("ui-toolbar", "More menu" in brief["behavior"] and "fold" in brief["behavior"], brief["behavior"])
    check("ui-toolbar", "More menu" in brief["conditions"]["responsive folding"] and "overflow" in brief["conditions"]["responsive folding"], brief["conditions"])
    a = ui.button("Run", name="run")
    b = ui.button("Stop", name="stop", priority="primary")
    c = ui.button("Export", name="export_log", priority="secondary")
    d = ui.button("Reset", name="reset_view")
    bar = ui.toolbar(a, b, secondary=[c, d], overflow="auto", width=520)
    check("ui-toolbar", bar.kind == "toolbar" and bar.children[:2] == (a, b), vars(bar))
    adaptive = bar.children[2]
    check("ui-toolbar", adaptive.kind == "adaptive" and adaptive.children == (c, d), vars(adaptive))
    check("ui-toolbar", bar.options == {"overflow": "auto", "width": 520} and c.style["priority"] == "secondary", (bar.options, c.style))
    expect(ValueError, "Empty layout: toolbar", ui.toolbar)
    expect(ValueError, "Empty layout: toolbar", lambda: ui.toolbar(secondary=()))
    secondary_only = ui.toolbar(secondary=[c])
    check("ui-toolbar", len(secondary_only.children) == 1 and secondary_only.children[0].kind == "adaptive" and secondary_only.children[0].children == (c,), vars(secondary_only))
    # The same control object cannot be mounted in both tiers.
    expect(ValueError, "Mount a toolbar control once", lambda: ui.toolbar(a, secondary=[a]))
    # Owner-confirmed duplicate rule: the same object also cannot be mounted twice
    # within one tier (otherwise the renderer silently moves one DOM node).
    expect(ValueError, "Mount a toolbar control once", lambda: ui.toolbar(a, a))
    expect(ValueError, "Mount a toolbar control once", lambda: ui.toolbar(secondary=[c, c]))
    # Distinct objects are separate controls even with similar labels; identity is checked.
    twin1 = ui.button("Twin", name="twin_one"); twin2 = ui.button("Twin", name="twin_two")
    check("ui-toolbar", ui.toolbar(twin1, secondary=[twin2]).children[1].children == (twin2,), "distinct objects")
    expect(ValueError, "Unsupported style", lambda: ui.toolbar(a, made_up=True))
    REPORT["ui_toolbar"] = {"children": len(bar.children), "secondary": len(adaptive.children), "contract": row["layout"]}


# ---------------------------------------------------------------------------
# 4. ParameterGrid / ParameterBatch: public state and frozen-plan behavior.
# ---------------------------------------------------------------------------
def batch_fixture():
    """Two independent in-memory targets; no device or real transaction IO."""
    app = App("Batch contract")
    banks = {"A": {"v": 1.0}, "B": {"v": 2.0}}
    writes = {"A": 0, "B": 0}
    flag = {"fail_b": False, "cancel_on_a": False}
    grids = {}
    for name in banks:
        def read(keys, name=name):
            return {key: banks[name][key] for key in keys}
        def write(values, name=name):
            writes[name] += 1
            if name == "B" and flag["fail_b"]:
                raise ValueError("device rejected")
            if name == "A" and flag["cancel_on_a"]:
                batch.cancel_preview()
            banks[name].update(values)
            return {key: banks[name][key] for key in values}
        grids[name] = app.parameters(ui.number("Gain", name="v", min=0, max=100), read=read, write=write)
        grids[name].read_rows()
    selected = ["A"]
    batch = ui.ParameterBatch(grids, selection=lambda: list(selected))
    return app, banks, writes, flag, grids, selected, batch


@section("parameter-batch")
def parameter_batch_contract():
    from corig.ui import ParameterBatch, ParameterGrid
    grid_row = json_cli("describe", "ParameterGrid", "--contract")[0]
    batch_row = json_cli("describe", "ParameterBatch", "--contract")[0]
    guided = json_cli("describe", "ParameterBatch", "--brief", "--guide")[0]
    check("parameter-batch", batch_row["signature"] == str(inspect.signature(ParameterBatch)), batch_row["signature"])
    check("parameter-batch", batch_row["actions"] == ["preview", "preview_valid", "cancel_preview", "commit", "state"], batch_row["actions"])
    check("parameter-batch", grid_row["signature"] == str(inspect.signature(ParameterGrid)), (grid_row["signature"], str(inspect.signature(ParameterGrid))))
    check("parameter-batch", {"edit", "read_rows", "write", "retry_failed", "state", "acknowledge", "cancel", "reject", "resolve"} <= set(grid_row["actions"]) and set(batch_row["events"]) == set(batch_row["actions"]), (grid_row["actions"], batch_row["events"], batch_row["actions"]))
    artifacts = " ".join(str(batch_row.get(k, "")) for k in ("behavior", "lifecycle", "composition"))
    for term in ("freeze", "not_sent", "Preview cancelled", "stale", "retry=True", "selection", "confirmed"):
        check("parameter-batch", term in artifacts, ("contract missing term", term))
    check("parameter-batch", guided.get("guide_kind") in ("recipe", "fragment") and "batch.preview" in guided.get("guide", ""), guided.get("guide_kind"))
    app, banks, writes, flag, grids, selected, batch = batch_fixture()
    check("parameter-batch", batch.state() == {"rows": []}, batch.state())
    grids["A"].edit("v", 20)
    banks_before = {name: dict(values) for name, values in banks.items()}
    frozen = batch.preview()
    check("parameter-batch", frozen == {"A": {"v": 20.0}} and grids["A"].changes() == {"v": 20.0}, (frozen, grids["A"].changes()))
    rows = batch.state()["rows"]
    check("parameter-batch", len(rows) == 1 and set(rows[0]) == {"target", "status", "values", "error", "failures", "ticket", "context", "pending", "acknowledged", "actual"}, rows)
    preview = rows[0]
    check("parameter-batch", preview["status"] == "preview" and preview["target"] == "A" and preview["values"] == {"v": 20.0} and preview["ticket"] is None and preview["pending"] is False and preview["acknowledged"] is False, preview)
    check("parameter-batch", batch.preview_valid() is True and writes == {"A": 0, "B": 0}, (batch.preview_valid(), writes))
    check("parameter-batch", batch.commit() is None, "commit return")
    confirmed = batch.state()["rows"][0]
    check("parameter-batch", confirmed["status"] == "confirmed" and confirmed["actual"] == {"v": 20.0} and confirmed["values"] == {"v": 20.0} and isinstance(confirmed["ticket"], int) and confirmed["pending"] is False and confirmed["acknowledged"] is False, confirmed)
    check("parameter-batch", banks["A"] == {"v": 20.0} and banks["B"] == {"v": 2.0} and writes == {"A": 1, "B": 0}, (banks, writes))
    # Draft/field invalidation after preview: state must not keep advertising preview;
    # commit rejects before any transport and discards the unsent plan.
    grids["A"].edit("v", 30)
    batch.preview()
    grids["A"].edit("v", 31)
    check("parameter-batch", batch.preview_valid() is False, "draft change must invalidate preview_valid")
    invalid_rows = batch.state()["rows"]
    check("parameter-batch", len(invalid_rows) == 1 and invalid_rows[0]["status"] == "stale" and invalid_rows[0]["pending"] is False and invalid_rows[0]["acknowledged"] is False, ("invalidated preview must be stale", invalid_rows))
    expect(ValueError, None, lambda: batch.commit())
    check("parameter-batch", batch.state() == {"rows": []} and banks["A"] == {"v": 20.0} and writes == {"A": 1, "B": 0}, (batch.state(), banks, writes))
    # Dynamic selection rebinding is observed through a callback; selection change
    # makes all planned rows stale and commit rejects without touching either bank.
    app2, banks2, writes2, flag2, grids2, selected2, batch2 = batch_fixture()
    grids2["A"].edit("v", 11); grids2["B"].edit("v", 22)
    selected2.append("B")
    batch2.preview()
    selected2.remove("B")
    check("parameter-batch", batch2.preview_valid() is False, "selection change must invalidate preview_valid")
    check("parameter-batch", all(row["status"] == "stale" for row in batch2.state()["rows"]), batch2.state())
    expect(ValueError, "Selection changed since preview", batch2.commit)
    check("parameter-batch", writes2 == {"A": 0, "B": 0} and banks2 == {"A": {"v": 1.0}, "B": {"v": 2.0}} and grids2["B"].changes() == {"v": 22.0}, (writes2, banks2, grids2["B"].changes()))
    # Per-target partial failure: A confirms, B fails; explicit retry only resends B,
    # never A and never new drafts on already-confirmed A.
    app3, banks3, writes3, flag3, grids3, selected3, batch3 = batch_fixture()
    selected3.append("B"); grids3["A"].edit("v", 11); grids3["B"].edit("v", 22); flag3["fail_b"] = True
    batch3.preview(); batch3.commit()
    mixed = {row["target"]: row for row in batch3.state()["rows"]}
    check("parameter-batch", mixed["A"]["status"] == "confirmed" and mixed["A"]["actual"] == {"v": 11.0}, mixed)
    check("parameter-batch", mixed["B"]["status"] == "failed" and mixed["B"]["error"] == "device rejected" and mixed["B"]["failures"] == {"v": "device rejected"} and mixed["B"]["actual"] == {} and mixed["B"]["values"] == {"v": 22.0}, mixed)
    check("parameter-batch", banks3 == {"A": {"v": 11.0}, "B": {"v": 2.0}} and writes3 == {"A": 1, "B": 1}, (banks3, writes3))
    grids3["A"].edit("v", 15); flag3["fail_b"] = False
    batch3.commit(retry=True)
    retried = {row["target"]: row for row in batch3.state()["rows"]}
    check("parameter-batch", retried["B"]["status"] == "confirmed" and retried["B"]["actual"] == {"v": 22.0}, retried)
    check("parameter-batch", retried["A"]["status"] == "confirmed" and retried["A"]["values"] == {"v": 11.0} and retried["A"]["actual"] == {"v": 11.0}, retried)
    check("parameter-batch", writes3 == {"A": 1, "B": 2} and banks3 == {"A": {"v": 11.0}, "B": {"v": 22.0}} and grids3["A"].changes() == {"v": 15.0}, (writes3, banks3, grids3["A"].changes()))
    # Mid-commit cancellation stops only unsent targets; A landed and is not rolled back.
    app4, banks4, writes4, flag4, grids4, selected4, batch4 = batch_fixture()
    selected4.append("B"); grids4["A"].edit("v", 11); grids4["B"].edit("v", 22); flag4["cancel_on_a"] = True
    batch4.preview(); batch4.commit()
    cancelled = {row["target"]: row for row in batch4.state()["rows"]}
    check("parameter-batch", cancelled["A"]["status"] == "confirmed" and cancelled["A"]["actual"] == {"v": 11.0}, cancelled)
    check("parameter-batch", cancelled["B"]["status"] == "not_sent" and cancelled["B"]["error"] == "Preview cancelled" and cancelled["B"]["ticket"] is None and cancelled["B"]["pending"] is False and cancelled["B"]["acknowledged"] is False, cancelled)
    check("parameter-batch", banks4 == {"A": {"v": 11.0}, "B": {"v": 2.0}} and writes4 == {"A": 1, "B": 0}, (banks4, writes4))
    REPORT["parameter_batch"] = {"state_keys": sorted(preview), "statuses": sorted({mixed["A"]["status"], mixed["B"]["status"], cancelled["B"]["status"], invalid_rows[0]["status"]}), "retry_writes": writes3, "cancel_writes": writes4}


# ---------------------------------------------------------------------------
# 4b. Series.trim: windowed cuts stay exact with gaps, capacity, summaries and caches.
# ---------------------------------------------------------------------------
@section("series-trim")
def series_trim_contract():
    from corig.series import Series

    keys = {"speed": "rpm", "torque": "N.m", "flag": ""}
    capacity = 137
    series = Series(keys, capacity=capacity)
    oracle = {key: [] for key in keys}
    for index in range(420):
        stamp = index * 0.25
        values = {
            "speed": None if index % 19 == 4 else index * index * 0.5 - 3 * index,
            "torque": None if index % 29 == 7 else (index % 31) * 1.25,
            "flag": None if index % 23 == 0 else index % 5,
        }
        series.append(stamp, **values)
        for key, value in values.items():
            # samples() returns raw rows including None gap markers; stats counts only values.
            oracle[key].append((stamp, None if value is None else float(value)))

    def expect_live(before=None):
        for key in keys:
            expected = [(t, v) for t, v in oracle[key][-capacity:] if before is None or t >= before]
            actual = series.samples(key)
            check("series-trim", actual == expected, (key, before, len(actual), len(expected), actual[:2], expected[:2]))
            stats = series.stats(key)
            vals = [v for _, v in expected if v is not None]
            check("series-trim", stats["count"] == len(vals), (key, before, stats, len(vals)))
            if vals:
                check("series-trim", abs(stats["minimum"] - min(vals)) < 1e-8 and abs(stats["maximum"] - max(vals)) < 1e-8 and abs(stats["mean"] - sum(vals) / len(vals)) < 1e-8, (key, before, stats))
            if len(expected) > 1:
                lo, hi = expected[0][0], expected[-1][0]
                for start, end in ((lo, hi), (lo + 0.5, lo + 7.8), (hi - 5.25, hi), (lo + 3.1, lo + 3.2)):
                    rows = [(t, v) for t, v in expected if start <= t <= end]
                    window = series.stats(key, start=start, end=end)
                    vals = [v for _, v in rows if v is not None]
                    check("series-trim", window.get("count", 0) == len(vals), (key, before, start, end, window, len(vals)))
                    if vals:
                        check("series-trim", abs(window["minimum"] - min(vals)) < 1e-8 and abs(window["maximum"] - max(vals)) < 1e-8 and abs(window["mean"] - sum(vals) / len(vals)) < 1e-8, (key, before, start, end, window, vals[:3]))

    expect_live()
    cached = series.state(keys=["speed"])
    check("series-trim", len(cached["channels"]["speed"]) > 0, cached)
    oldest_live = oracle["speed"][-capacity:][0][0]
    series.trim(oldest_live - 1.0)
    expect_live()
    # Cuts cover no-op, exact timestamps, unaligned timestamps and every 64-row summary boundary.
    for cut in (12.3, 25.0, 36.0, 37.75, 50.25, 60.0, 63.0, 75.25, 88.0, 100.0, 114.25):
        series.trim(cut)
        expect_live(cut)
    check("series-trim", all(series.state(keys=list(keys))["channels"][key] == [] for key in keys), "state cache survived complete trim")
    check("series-trim", all(series.samples(key) == [] and series.stats(key)["count"] == 0 for key in keys), "trim to empty")
    check("series-trim", series.trim(cut) is None, "trim return")
    for index in range(61):
        stamp = 200.0 + index
        series.append(stamp, speed=float(index), torque=-float(index), flag=index)
    check("series-trim", series.samples("speed") == [(200.0 + i, float(i)) for i in range(61)], "append after empty")
    check("series-trim", series.stats("torque")["count"] == 61 and abs(series.stats("torque")["mean"] + 30.0) < 1e-9, series.stats("torque"))
    check("series-trim", len(series.state(keys=["speed"])["channels"]["speed"]) == 61, "state after regrowth")
    for stamp, value in ((300.0, 300.0), (400.0, 400.0), (800.0, 800.0)):
        series.append(stamp, speed=value, torque=-value, flag=value)
    downsampled = series.state(pixels=2, keys=["speed"])["channels"]["speed"]
    check("series-trim", downsampled[0][0] == 200.0 and downsampled[-1][0] == 800.0 and min(v for _, v in downsampled) == 0.0 and max(v for _, v in downsampled) == 800.0, downsampled)
    check("series-trim", series.stats("speed")["count"] == 64 and abs(series.stats("speed")["mean"] - 3330.0 / 64) < 1e-9, series.stats("speed"))

    grouped = Series({"v": "V"}, capacity=128)
    for index in range(100):
        grouped.append(float(index), v=float(index))
    grouped.rotate("old")
    for index in range(100, 151):
        grouped.append(float(index), v=float(index))
    grouped.trim(120.0)
    check("series-trim", grouped.samples("v", segment="old") == [(float(i), float(i)) for i in range(100)], "frozen segment unchanged")
    check("series-trim", grouped.samples("v") == [(float(i), float(i)) for i in range(120, 151)], "live segment trimmed")

    rolling = Series({"v": "V"}, capacity=1000)
    expected = []
    for index in range(3000):
        rolling.append(float(index), v=float(index % 173))
        expected.append((float(index), float(index % 173)))
        if index % 300 == 299:
            live = rolling.samples("v")
            tail = expected[-1000:]
            check("series-trim", live == tail and rolling.stats("v")["count"] == len(tail) and abs(rolling.stats("v")["mean"] - sum(v for _, v in tail) / len(tail)) < 1e-9, index)
    threshold = max(64, 1000 // 8)
    for index in range(3000):
        rolling.trim(float(index) + 0.5)
        if index % 137 == 0:
            live = rolling.samples("v")
            target = [(t, v) for t, v in expected[-1000:] if t >= index + 0.5]
            check("series-trim", live == target and rolling.stats("v")["count"] == len(target), (index, len(live), len(target)))
            check("series-trim", len(rolling.rows["v"].data) <= 1000 + threshold + 1, (index, len(rolling.rows["v"].data)))
    check("series-trim", rolling.samples("v") == [] and len(rolling.rows["v"].data) == 0, "scrolling trim reclaims prefix")
    rolling.append(5000.0, v=42.0)
    check("series-trim", rolling.samples("v") == [(5000.0, 42.0)] and rolling.stats("v")["mean"] == 42.0, "rolling append after reclaim")
    REPORT["series_trim"] = {"capacity_oracle_rows": 420, "channels": len(keys), "rolling_rows": 3000, "rolling_capacity": 1000}


# ---------------------------------------------------------------------------
# 5. verify: CLI flags/public receipt modes, docs pairing and real smoke run.
# ---------------------------------------------------------------------------
@section("verify")
def verify_contract():
    # verify is a CLI workflow (not a describe SDK object); pair its real help
    # with the published guide and skill rules rather than inventing a catalog row.
    proc = subprocess.run([*cli_command(), "verify", "--help"], cwd=str(WORK), env=ENV, capture_output=True, timeout=60)
    help_text = (proc.stdout + proc.stderr).decode("utf8", "replace")
    for flag in ("--size", "--sizes", "--scenario", "--exercise", "--pages", "--evidence", "--summary-only", "--issues", "--details", "--failure-page", "--full"):
        check("verify", flag in help_text, (flag, help_text[-1800:]))
    check("verify", "--brief" not in help_text and "--json-details" not in help_text, help_text[-1800:])
    usage = (REPO / "docs" / "USAGE.md").read_text("utf8")
    skill = (REPO / "skills" / "corig-app" / "SKILL.md").read_text("utf8")
    review = (REPO / "skills" / "corig-review" / "SKILL.md").read_text("utf8")
    for term in ("--summary-only", "--issues", "--details", "--evidence", "coverage_layers", "project_completion", "steps_detail", "failure_page"):
        check("verify", term in usage, ("USAGE missing", term))
    check("verify", "仅证明请求范围" in skill and "coverage_layers" in skill and "project_completion=not_evaluated" in skill, skill[skill.find("VERIFY"):skill.find("FINISH")][:1200])
    check("verify", "project_completion=not_evaluated" in review and "coverage_layers" in review and "--details" in review, review[:3200])
    for concept in ("冻结计划", "stale", "not_sent", "commit(retry=True)", "selection=lambda"):
        check("verify", concept in (REPO / "docs" / "design" / "RESOURCES.md").read_text("utf8") or concept in (REPO / "docs" / "USAGE.md").read_text("utf8"), ("documented contract", concept))
    native = Path(os.environ.get("CORIG_VERIFY_EXE", str(REPO / "build" / "host" / "Release" / "corig.exe")))
    if not KIT and not native.is_file():
        REPORT["verify"] = {"runtime": "skipped: no packaged kit or native corig.exe for verification"}
        return
    project = WORK / "verify-project"
    project.mkdir(parents=True, exist_ok=True)
    source = "\n".join([
        "from corig import App, ui",
        "app = App(\"B13Verify\", theme=\"dark\", language=\"zh-CN\", theme_switch=False, window=ui.window(width=900, height=600))",
        "status = ui.value(\"Business state\", name=\"business_state\", value=\"idle\")",
        "run = ui.button(\"Run\", name=\"run_action\")",
        "count = {\"n\": 0}",
        "def clicked():",
        "    count[\"n\"] += 1",
        "    status.set_value(\"done\")",
        "run.on_click(clicked)",
        "app.show(ui.column(ui.text_label(\"Verify contract\"), status, run, gap=10))",
        "app.run()",
    ])
    entry = project / "main.py"
    entry.write_text(source, "utf8")
    proof = WORK / "verify-proof"
    proc = run_verify("verify", entry, "--fresh", "--output", proof, "--size", "960x540")
    check("verify", proc.returncode == 0, (proc.returncode, proc.stdout[-1000:], proc.stderr[-1400:]))
    fresh = json.loads(proc.stdout.decode("utf8"))
    check("verify", fresh.get("ok") is True and fresh.get("verdict") == "passed" and fresh.get("complete") is True and fresh.get("coverage") == "complete", {k: fresh.get(k) for k in ("ok", "verdict", "complete", "coverage", "failed", "unverified", "not_covered", "next_step")})
    check("verify", fresh.get("project_completion") == "not_evaluated", fresh.get("project_completion"))
    layers = fresh.get("coverage_layers", {})
    check("verify", layers.get("version") == 1 and layers.get("applies_to") == "request_scope" and layers.get("project_completion") == "not_evaluated", layers)
    check("verify", layers.get("static") == "verified" and layers.get("ui") == "inspected" and layers.get("visual") == "captured", layers)
    check("verify", layers.get("interaction") == "uncovered" and layers.get("business") == "uncovered" and layers.get("data_export") == "uncovered" and layers.get("hardware") == "uncovered" and layers.get("delivery") == "not_applicable", layers)
    check("verify", "business_complete" not in layers and layers.get("business") == "uncovered" and layers.get("hardware") == "uncovered" and layers.get("delivery") == "not_applicable", layers)
    check("verify", not ({"not_applicable", "uncovered", "failed"} & set(layers)), {"derived arrays must stay absent": layers})
    check("verify", {"version", "applies_to", "project_completion", "request_complete", "static", "ui", "visual", "interaction", "business", "data_export", "delivery", "hardware"} <= set(layers), layers)
    check("verify", fresh.get("report_mode") == "full" and fresh.get("executed", 0) > 0 and fresh.get("reused") is False and fresh.get("failed") == 0 and fresh.get("unverified_count") == 0 and fresh.get("not_covered_count") == 0 and fresh.get("state_trusted") is True and fresh.get("execution_ok") is True, {k: fresh.get(k) for k in ("report_mode", "executed", "reused", "failed", "unverified_count", "not_covered_count", "state_trusted", "execution_ok")})
    check("verify", (proof / "manifest.json").is_file() and bool(fresh.get("evidence")), (proof, fresh.get("evidence")))
    # Reuse the same evidence through every receipt mode; only presentation changes.
    modes = {}
    for label, extra in (("default", []), ("summary", ["--summary-only"]), ("issues", ["--issues"]), ("details", ["--details"])):
        proc = run_verify("verify", entry, "--evidence", proof, *extra)
        check("verify", proc.returncode == 0, (label, proc.returncode, proc.stdout[-800:], proc.stderr[-1200:]))
        data = json.loads(proc.stdout.decode("utf8"))
        check("verify", data.get("executed") == 0 and data.get("reused") is True and data.get("reviewed") == fresh.get("reviewed"), (label, {k: data.get(k) for k in ("executed", "reused", "reviewed")}))
        check("verify", data.get("coverage_layers") == layers and data.get("project_completion") == "not_evaluated" and data.get("verdict") == fresh.get("verdict") and data.get("complete") == fresh.get("complete") and data.get("failed") == 0 and data.get("issue_count") == 0 and data.get("unverified_count") == 0 and data.get("not_covered_count") == 0, (label, data.get("coverage_layers"), {k: data.get(k) for k in ("verdict", "complete", "failed", "issue_count")}))
        check("verify", data.get("report_mode") == ("full" if label in ("default", "details") else "issues"), (label, data.get("report_mode")))
        if label in ("summary", "issues"):
            check("verify", all(row.get("verdict") != "passed" for row in data.get("reports", [])), (label, data.get("reports")))
        if label == "issues":
            check("verify", data.get("reports") == [], data.get("reports"))
        modes[label] = {k: data.get(k) for k in ("ok", "verdict", "coverage", "complete", "report_mode", "executed", "reused", "reviewed", "failed", "issue_count", "unverified_count", "not_covered_count")}
        if label == "summary":
            check("verify", all("steps" not in row for row in data.get("reports", [])), data.get("reports"))
    proc = run_verify("verify", entry, "--pages", "list")
    check("verify", proc.returncode == 0, (proc.returncode, proc.stdout[-700:], proc.stderr[-1200:]))
    listed = json.loads(proc.stdout.decode("utf8"))
    check("verify", listed.get("ok") is True and listed.get("listed") is True and len(listed.get("pages", [])) >= 1 and listed.get("count") == len(listed.get("pages", [])), {k: listed.get(k) for k in ("ok", "listed", "count", "pages")})
    copied = OUT / "verify-proof"
    shutil.rmtree(copied, ignore_errors=True)
    shutil.copytree(proof, copied)
    REPORT["verify"] = {"runtime": "packaged" if KIT else "source CLI + native host", "help_flags": True, "fresh": {k: fresh.get(k) for k in ("ok", "verdict", "coverage", "complete", "project_completion", "report_mode", "reviewed", "failed", "unverified_count", "not_covered_count", "state_trusted", "execution_ok")}, "layers": layers, "modes": modes, "pages_listed": listed.get("listed"), "pages_count": listed.get("count"), "proof_copy": str(copied)}


def finish():
    REPORT["assertions"] = COUNT["value"]
    REPORT["failures"] = FAILURES
    REPORT["ok"] = not FAILURES
    OUT.mkdir(parents=True, exist_ok=True)
    (OUT / "contracts-report.json").write_text(json.dumps(REPORT, ensure_ascii=False, indent=2), "utf8")
    print(json.dumps({"ok": not FAILURES, "assertions": COUNT["value"], "checks": REPORT["checks"], "failures": [item["error"] for item in FAILURES], "report": str(OUT / "contracts-report.json")}, ensure_ascii=False))


if __name__ == "__main__":
    try:
        finish()
        if FAILURES:
            for item in FAILURES:
                print(item["trace"], file=sys.stderr)
            sys.exit(1)
    finally:
        shutil.rmtree(WORK, ignore_errors=True)
