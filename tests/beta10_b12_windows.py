"""Real native-window and portable-instance checks for Beta 10 B12.

Usage: python -B tests/beta10_b12_windows.py [isolated-kit-directory]

The script only launches binaries from the supplied isolated kit. It uses its
own CORIG_SCOPE/CORIG_DATA/USERPROFILE directories and records evidence under
build/verification/beta10-b12-r0/composite-window/evidence. No device, update
or model request is involved.
"""
import ctypes
from ctypes import wintypes
import json
import os
from pathlib import Path
import shutil
import subprocess
import sys
import time

ROOT = Path(__file__).resolve().parents[1]
KIT = Path(sys.argv[1]).resolve() if len(sys.argv) > 1 else ROOT / "build/verification/beta10-b12-r0/composite-window/kit"
EXE = KIT if KIT.is_file() else KIT / "corig.exe"
if not EXE.is_file():
    raise SystemExit(f"Missing isolated executable: {EXE}")
EVIDENCE = ROOT / "build/verification/beta10-b12-r0/composite-window/evidence"
EVIDENCE.mkdir(parents=True, exist_ok=True)
TMP = ROOT / "build/verification/beta10-b12-r0/composite-window/test-runtime"
if TMP.exists():
    shutil.rmtree(TMP)
for part in ("profile", "data"):
    (TMP / part).mkdir(parents=True)
FIXTURE = ROOT / "tests/fixtures/lifecycle/main.py"
ENV = {k: v for k, v in os.environ.items() if not k.startswith("CORIG_")}
ENV.update(CORIG_SCOPE="b12-windows-test", CORIG_DATA=str(TMP / "data"),
           USERPROFILE=str(TMP / "profile"), LOCALAPPDATA=str(TMP / "profile"),
           PYTHONDONTWRITEBYTECODE="1")
RUNNING = set()
RESULTS = []
USER = ctypes.windll.user32
KERNEL = ctypes.windll.kernel32
USER.SetThreadDpiAwarenessContext(ctypes.c_void_p(-4))
KERNEL.OpenProcess.restype = ctypes.c_void_p
KERNEL.OpenProcess.argtypes = [wintypes.DWORD, wintypes.BOOL, wintypes.DWORD]
KERNEL.CloseHandle.argtypes = [ctypes.c_void_p]
KERNEL.WaitForSingleObject.argtypes = [ctypes.c_void_p, wintypes.DWORD]
KERNEL.TerminateProcess.argtypes = [ctypes.c_void_p, wintypes.UINT]


def cli(*args, expect=True, timeout=45):
    proc = subprocess.run([str(EXE), *map(str, args)], env=ENV, capture_output=True,
                          text=True, encoding="utf8", errors="replace", timeout=timeout)
    text = proc.stdout.strip()
    try:
        value = json.loads(text) if text else None
    except json.JSONDecodeError as error:
        raise AssertionError(f"Non-JSON CLI output for {args}: {text!r} / {proc.stderr!r}") from error
    if expect and isinstance(value, dict) and "error" in value:
        raise AssertionError(f"CLI failed for {args}: {value}")
    if proc.returncode not in (0, None) and expect:
        raise AssertionError(f"CLI exit {proc.returncode} for {args}: {proc.stderr}")
    return value


def alive(pid):
    handle = KERNEL.OpenProcess(0x00100000, False, pid)
    if not handle:
        return False
    try:
        return KERNEL.WaitForSingleObject(handle, 0) == 0x102
    finally:
        KERNEL.CloseHandle(handle)


def wait_for(predicate, message, seconds=8):
    deadline = time.monotonic() + seconds
    while time.monotonic() < deadline:
        value = predicate()
        if value:
            return value
        time.sleep(0.05)
    raise AssertionError(message)


def gone(pid):
    return not alive(pid)


def terminate(pid):
    handle = KERNEL.OpenProcess(0x0001 | 0x00100000, False, pid)
    if not handle:
        return False
    try:
        ok = bool(KERNEL.TerminateProcess(handle, 7))
        KERNEL.WaitForSingleObject(handle, 5000)
        return ok
    finally:
        KERNEL.CloseHandle(handle)


def list_ids():
    return {row["app"]: row for row in (cli("list") or [])}


def new_app(*args):
    status = cli("run", FIXTURE, *args)
    RUNNING.add(status["app"])
    return status


def stop(app):
    if app in RUNNING:
        cli("stop", "--app", app)
        wait_for(lambda: app not in list_ids(), f"{app} did not unregister")
        RUNNING.discard(app)


def ticks(app):
    tree = cli("ui", "tree", "--app", app)
    control = next(c for c in tree["controls"] if c["id"] == "ticks")
    return int(float(control["value"]))


def native_windows(pid, title):
    found = []
    @ctypes.WINFUNCTYPE(wintypes.BOOL, wintypes.HWND, wintypes.LPARAM)
    def callback(hwnd, _):
        owner = wintypes.DWORD()
        USER.GetWindowThreadProcessId(hwnd, ctypes.byref(owner))
        if owner.value == pid and USER.IsWindowVisible(hwnd):
            buf = ctypes.create_unicode_buffer(512)
            USER.GetWindowTextW(hwnd, buf, 512)
            if buf.value == title:
                found.append(hwnd)
        return True
    USER.EnumWindows(callback, 0)
    return found


def native_close(pid, title):
    handles = wait_for(lambda: native_windows(pid, title), f"visible native window {title!r} missing for {pid}")
    assert len(handles) == 1, handles
    assert USER.PostMessageW(handles[0], 0x0010, 0, 0)


def check(name, condition, detail=None):
    if not condition:
        raise AssertionError(f"{name}: {detail}")
    RESULTS.append({"name": name, "ok": True, **({"detail": detail} if detail is not None else {})})


try:
    # Hidden environment: requested show is not actual visibility.
    first = new_app("--hidden")
    second = new_app("--hidden")
    for item in (first, second):
        check("hidden main visible false", item["visible"] is False, item)
        check("hidden worker/host identity", alive(item["pid"]) and alive(item["host"]) and item["pid"] != item["host"], item)
    listing = list_ids()
    check("hidden list identity", listing[first["app"]]["host"] == first["host"] and listing[first["app"]]["role"] == "worker", listing[first["app"]])
    state = cli("window", "status", "observer", "--app", first["app"])
    check("hidden observer requested but not visible", state["created"] and state["mounted"] and not state["destroyed"]
          and state["environment"] == "hidden" and state["environment_hidden"] and state["requested_visible"]
          and state["visible"] is False and state["closed"] is False and state["active_hidden"] is False, state)
    check("hidden observer actual host", state["host"]["pid"] == first["host"] and state["host"]["worker"] == first["pid"] and state["host"]["running"], state["host"])
    main = cli("window", "status", "main", "--app", first["app"])
    check("hidden main status environment", main["environment"] == "hidden" and main["visible"] is False and main["closed"] is False, main)
    hidden = cli("window", "hide", "observer", "--app", first["app"])
    check("hidden explicit hide", hidden["active_hidden"] is True and hidden["closed"] is False and hidden["requested_visible"] is False, hidden)
    closed = cli("window", "close", "observer", "--app", first["app"])
    check("hidden logical close", closed["closed"] is True and closed["active_hidden"] is False and closed["visible"] is False, closed)
    reopened = cli("window", "show", "observer", "--app", first["app"])
    check("hidden reopen", reopened["closed"] is False and reopened["requested_visible"] is True and reopened["visible"] is False, reopened)
    cli("ui", "click", "observe_close", "--app", first["app"])
    before = ticks(first["app"])
    time.sleep(0.55)
    after = ticks(first["app"])
    check("timer continues while observer closed", after >= before + 2, {"before": before, "after": after})

    # Unexpected host exit kills its own worker job, leaving another instance intact.
    check("mutually independent hidden instances", alive(second["host"]) and ticks(second["app"]) >= 0)
    assert terminate(first["host"])
    wait_for(lambda: gone(first["host"]) and gone(first["pid"]), "terminated host/worker remained alive", 8)
    RUNNING.discard(first["app"])
    remaining = list_ids()
    check("crash removed from list", first["app"] not in remaining, remaining)
    still = cli("window", "status", "observer", "--app", second["app"])
    check("sibling unaffected by crash", still["host"]["running"] and alive(second["pid"]) and ticks(second["app"]) >= 0, still)
    stop(second["app"])
    check("sibling stopped cleanly", gone(second["host"]) and gone(second["pid"]), second)

    # Real visible native windows and manual dismissal.
    visible = new_app()
    app_id, host_pid, worker_pid = visible["app"], visible["host"], visible["pid"]
    check("visible main native", visible["visible"] is True and native_windows(host_pid, "Lifecycle probe"), visible)
    main_state = cli("window", "status", "main", "--app", app_id)
    check("visible main state", main_state["environment"] == "visible" and main_state["visible"] is True
          and main_state["closed"] is False and main_state["host"]["pid"] == host_pid, main_state)
    observer = cli("window", "status", "observer", "--app", app_id)
    check("visible observer shown", observer["visible"] is True and observer["closed"] is False
          and observer["requested_visible"] is True and observer["environment"] == "visible", observer)
    hidden = cli("window", "hide", "observer", "--app", app_id)
    check("visible hide", hidden["visible"] is False and hidden["active_hidden"] is True and hidden["closed"] is False, hidden)
    reopened = cli("window", "show", "observer", "--app", app_id)
    check("visible reopen", reopened["visible"] is True and reopened["active_hidden"] is False, reopened)
    closed = cli("window", "close", "observer", "--app", app_id)
    check("visible close retains app", closed["closed"] is True and closed["visible"] is False and alive(host_pid), closed)
    base = ticks(app_id)
    time.sleep(0.55)
    grown = ticks(app_id)
    check("main timer survives observer close", grown >= base + 2, {"before": base, "after": grown})
    reopened = cli("window", "show", "observer", "--app", app_id)
    check("visible show after close", reopened["visible"] is True and reopened["closed"] is False
          and native_windows(host_pid, "Observer"), reopened)
    native_close(host_pid, "Observer")
    dismissed = wait_for(lambda: (lambda s: s if s["visible"] is False else None)(cli("window", "status", "observer", "--app", app_id)),
                         "native observer close not reflected")
    check("manual native close reported closed", dismissed["closed"] is True and dismissed["requested_visible"] is True
          and dismissed["active_hidden"] is False and alive(host_pid), dismissed)
    tick_before = ticks(app_id)
    time.sleep(0.45)
    check("main continues after native dismissal", ticks(app_id) >= tick_before + 1)
    back = cli("window", "show", "observer", "--app", app_id)
    check("native dismissed view reopens with state", back["visible"] is True and back["closed"] is False
          and native_windows(host_pid, "Observer"), back)

    # Launcher provenance through the remembered visible project.
    launcher = cli("launcher")
    RUNNING.add(launcher["app"])
    check("launcher identity", launcher["role"] == "launcher" and launcher["visible"] is True, launcher)
    remembered = FIXTURE
    # The remembered TOML key is the native Windows path string.
    wait_for(lambda: cli("call", "choose", "kind=run", "target=" + str(remembered), "--app", launcher["app"]).get("ok"), "launcher choose failed")
    child = wait_for(lambda: next((row for app, row in list_ids().items()
                                   if app not in (launcher["app"],) and row.get("launcher", {}).get("app") == launcher["app"]), None),
                     "launcher child not listed")
    RUNNING.add(child["app"])
    check("launcher provenance", child["role"] == "worker" and child["launcher"] == {"app": launcher["app"], "pid": launcher["pid"]}
          and child["host"] != launcher["host"] and alive(child["host"]), child)
    stop(child["app"])
    check("launcher outlives child", alive(launcher["host"]) and list_ids().get(launcher["app"], {}).get("role") == "launcher")
    stop(launcher["app"])

    # Closing the main native window releases the observer, timer and worker job.
    assert cli("window", "status", "observer", "--app", app_id)["visible"] is True
    native_close(host_pid, "Lifecycle probe")
    wait_for(lambda: gone(host_pid) and gone(worker_pid), "main window close left host/worker alive", 10)
    RUNNING.discard(app_id)
    check("main exit releases observer and worker", gone(host_pid) and gone(worker_pid) and app_id not in list_ids(), {"host": host_pid, "worker": worker_pid})
    print(json.dumps({"ok": True, "checks": len(RESULTS), "results": RESULTS}, ensure_ascii=False, indent=2))
except BaseException as error:
    RESULTS.append({"name": "failure", "ok": False, "error": repr(error)})
    print(json.dumps({"ok": False, "checks": len(RESULTS), "results": RESULTS}, ensure_ascii=False, indent=2))
    raise
finally:
    for app_id in list(RUNNING):
        try:
            cli("stop", "--app", app_id, expect=False, timeout=15)
        except Exception:
            pass
    (EVIDENCE / "b12-results.json").write_text(json.dumps({"ok": bool(RESULTS) and all(r["ok"] for r in RESULTS), "results": RESULTS}, ensure_ascii=False, indent=2), "utf8")
