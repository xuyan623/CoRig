"""Deterministic local performance measurements for the Beta 10 rework round.

Run with the workspace Python:
    python -B tools/perf_rework.py run --kit dist/CoRig --label old-candidate --out build/verification/beta10-rework/d2/old-candidate
    python -B tools/perf_rework.py compare --old OLD/results.json --new NEW/results.json --out-dir DIFF

Every hidden application uses its own scratch directory under build/tmp with
CORIG_DATA, USERPROFILE and LOCALAPPDATA isolated. CORIG_SCOPE is deliberately
unset for the normal measurements because the native fast CLI falls back to
Python when it is present; the big-inspect "scope" case keeps it set so the
existing tests/r5output.py timing convention stays comparable. No device,
desktop, other session, external model or Lab task is accessed.
"""
from __future__ import annotations

import argparse
import ctypes
from ctypes import wintypes
from datetime import datetime
import hashlib
import json
import math
import os
from pathlib import Path
import shutil
import statistics
import subprocess
import sys
import tempfile
import threading
import time
import traceback

sys.dont_write_bytecode = True
ROOT = Path(__file__).resolve().parents[1]
BUILD_TMP = ROOT / "build" / "tmp"
SCHEMA = "corig-perf-rework/1"


# --------------------------------------------------------------------------- utils

def percentile(ordered, p):
    if not ordered:
        return None
    pos = (len(ordered) - 1) * p
    lo, hi = math.floor(pos), math.ceil(pos)
    if lo == hi:
        return ordered[int(pos)]
    return ordered[lo] * (hi - pos) + ordered[hi] * (pos - lo)


def describe(values):
    """Median-oriented summary with P95 only for at least 20 samples and Tukey outliers."""
    xs = [float(v) for v in values]
    n = len(xs)
    if not n:
        return None
    ordered = sorted(xs)
    med = statistics.median(ordered)
    result = {
        "n": n,
        "median": round(med, 4),
        "mean": round(sum(xs) / n, 4),
        "min": round(ordered[0], 4),
        "max": round(ordered[-1], 4),
        "p95": round(percentile(ordered, .95), 4) if n >= 20 else None,
        "stdev": round(statistics.stdev(xs), 4) if n > 1 else 0.0,
        "outliers": [],
    }
    if n >= 4:
        q1, q3 = percentile(ordered, .25), percentile(ordered, .75)
        iqr = q3 - q1
        low, high = q1 - 1.5 * iqr, q3 + 1.5 * iqr
        result["outliers"] = [
            {"index": i, "value": round(x, 4)}
            for i, x in enumerate(xs) if x < low or x > high
        ]
    return result


def sha256_file(path):
    h = hashlib.sha256()
    with open(path, "rb") as stream:
        for chunk in iter(lambda: stream.read(1024 * 1024), b""):
            h.update(chunk)
    return h.hexdigest()


def run_git(*args):
    try:
        p = subprocess.run(["git", *args], cwd=ROOT, capture_output=True, timeout=20)
        return p.stdout.decode("utf8", "replace").strip() if p.returncode == 0 else ""
    except Exception:
        return ""


def machine_metadata(kit, label):
    exe = kit / "corig.exe"
    cpu = ""
    try:
        import winreg
        with winreg.OpenKey(winreg.HKEY_LOCAL_MACHINE,
                            r"HARDWARE\DESCRIPTION\System\CentralProcessor\0") as key:
            cpu = winreg.QueryValueEx(key, "ProcessorNameString")[0].strip()
    except Exception:
        pass
    webview = ""
    try:
        for candidate in (Path(os.environ.get("ProgramFiles(x86)", r"C:\Program Files (x86)")) / "Microsoft" / "EdgeWebView" / "Application",
                          Path(os.environ.get("LOCALAPPDATA", "")) / "Microsoft" / "EdgeWebView" / "Application"):
            if candidate.is_dir():
                versions = sorted(p.name for p in candidate.iterdir() if p.is_dir() and p.name[0].isdigit())
                if versions:
                    webview = versions[-1]
                    break
    except Exception:
        pass
    power = ""
    try:
        p = subprocess.run(["powercfg", "/getactivescheme"], capture_output=True, timeout=10)
        power = p.stdout.decode("mbcs", "ignore").strip()
    except Exception:
        pass
    status = run_git("status", "--porcelain")
    return {
        "schema": SCHEMA,
        "label": label,
        "kit": str(kit),
        "version": (kit / "VERSION").read_text("ascii").strip() if (kit / "VERSION").is_file() else "",
        "exe_sha256": sha256_file(exe) if exe.is_file() else "",
        "kit_size_mb": round(sum(p.stat().st_size for p in kit.rglob("*") if p.is_file()) / 1048576, 2) if kit.is_dir() else 0,
        "started": datetime.now().isoformat(timespec="seconds"),
        "python": sys.version.split()[0],
        "platform": sys.platform,
        "windows_build": sys.getwindowsversion().build if os.name == "nt" else None,
        "cpu": cpu,
        "logical_processors": os.cpu_count(),
        "webview2_version": webview,
        "power_scheme": power,
        "git_head": run_git("rev-parse", "HEAD"),
        "git_status_sha256": hashlib.sha256(status.encode()).hexdigest() if status else None,
        "git_dirty_files": len(status.splitlines()) if status else 0,
        "notes": [
            "Wall times include process creation, request and JSON decode; single-process CLI benchmark.",
            "Memory/CPU covers CoRig host and worker processes; process_tree adds descendants for long-run checks.",
            "Native fast CLI measurements require CORIG_SCOPE to be unset (see module docstring).",
        ],
    }


class Evidence:
    def __init__(self, out, kit, label):
        self.out = Path(out).resolve()
        self.out.mkdir(parents=True, exist_ok=True)
        (self.out / "raw").mkdir(exist_ok=True)
        self.results = {
            "schema": SCHEMA,
            "label": label,
            "metadata": machine_metadata(kit, label),
            "suites": {},
            "duration_seconds": None,
        }
        self.started = time.perf_counter()
        self.current = None

    def begin(self, suite):
        self.current = suite
        self.results["suites"][suite] = {"status": "running", "seconds": None, "cases": {}, "details": {},
                                          "load_start": system_load()}
        t = time.perf_counter()
        self.results["suites"][suite]["_t0"] = t
        print(f"[suite] {suite} started", flush=True)

    def end(self, suite, status="passed", error=None):
        data = self.results["suites"][suite]
        data["seconds"] = round(time.perf_counter() - data.pop("_t0", time.perf_counter()), 3)
        data["status"] = status
        data["load_end"] = system_load()
        if error:
            data["error"] = error
        self.save()
        print(f"[suite] {suite} {status} ({data['seconds']}s)" + (f": {error}" if error else ""), flush=True)

    def metric(self, suite, name, samples, unit="ms", direction="lower", note=""):
        xs = [float(x) for x in samples]
        self.results["suites"][suite]["cases"][name] = {
            "unit": unit,
            "direction": direction,
            "note": note,
            "samples": [round(x, 4) for x in xs],
            "stats": describe(xs),
        }

    def detail(self, suite, key, value):
        self.results["suites"][suite]["details"][key] = value

    def raw(self, name, data):
        (self.out / "raw" / name).write_text(json.dumps(data, ensure_ascii=False, indent=2), "utf8")

    def save(self):
        self.results["duration_seconds"] = round(time.perf_counter() - self.started, 3)
        tmp = self.out / "results.json.tmp"
        tmp.write_text(json.dumps(self.results, ensure_ascii=False, indent=2), "utf8")
        tmp.replace(self.out / "results.json")
        md = render_summary(self.results)
        tmp = self.out / "summary.md.tmp"
        tmp.write_text(md, "utf8")
        tmp.replace(self.out / "summary.md")


def render_summary(results):
    meta = results["metadata"]
    lines = [
        f"# Deterministic performance run: {results['label']}",
        "",
        f"- Kit: {meta['kit']}",
        f"- Version: {meta['version']}",
        f"- Exe SHA-256: {meta['exe_sha256']}",
        f"- Started: {meta['started']}",
        f"- Duration: {results.get('duration_seconds')} s",
        f"- Machine: {meta['cpu']} / {meta['logical_processors']} logical processors / Windows build {meta['windows_build']}",
        f"- WebView2: {meta['webview2_version'] or 'unknown'}; power scheme: {meta['power_scheme'] or 'unknown'}",
        f"- Git HEAD: {meta['git_head']}; dirty files: {meta['git_dirty_files']}",
        "",
    ]
    for suite, data in results["suites"].items():
        lines.append(f"## {suite} - {data.get('status')} ({data.get('seconds')} s)")
        if data.get("error"):
            lines.append("")
            lines.append("Error: " + str(data["error"]).splitlines()[-1])
        if data.get("cases"):
            lines += ["", "| metric | n | median | min | max | P95 | outliers | unit |", "|---|---:|---:|---:|---:|---:|---|---|"]
            for name, case in data["cases"].items():
                st = case["stats"]
                out = ", ".join(f"#{o['index']}={o['value']}" for o in st["outliers"][:6]) or "-"
                lines.append(
                    f"| {name} | {st['n']} | {st['median']} | {st['min']} | {st['max']} | "
                    f"{st['p95'] if st['p95'] is not None else '-'} | {out} | {case['unit']} |"
                )
        if data.get("details"):
            lines += ["", "Details:", "", "```json", json.dumps(data["details"], ensure_ascii=False, indent=2), "```"]
        lines.append("")
    return "\n".join(lines)


# ------------------------------------------------------------------ process/system helpers

class PROCESS_MEMORY_COUNTERS_EX(ctypes.Structure):
    _fields_ = [
        ("cb", wintypes.DWORD), ("PageFaultCount", wintypes.DWORD),
        ("PeakWorkingSetSize", ctypes.c_size_t), ("WorkingSetSize", ctypes.c_size_t),
        ("QuotaPeakPagedPoolUsage", ctypes.c_size_t), ("QuotaPagedPoolUsage", ctypes.c_size_t),
        ("QuotaPeakNonPagedPoolUsage", ctypes.c_size_t), ("QuotaNonPagedPoolUsage", ctypes.c_size_t),
        ("PagefileUsage", ctypes.c_size_t), ("PeakPagefileUsage", ctypes.c_size_t),
        ("PrivateUsage", ctypes.c_size_t),
    ]


class PROCESSENTRY32W(ctypes.Structure):
    _fields_ = [
        ("dwSize", wintypes.DWORD), ("cntUsage", wintypes.DWORD), ("th32ProcessID", wintypes.DWORD),
        ("th32DefaultHeapID", ctypes.c_size_t), ("th32ModuleID", wintypes.DWORD),
        ("cntThreads", wintypes.DWORD), ("th32ParentProcessID", wintypes.DWORD),
        ("pcPriClassBase", ctypes.c_long), ("dwFlags", wintypes.DWORD),
        ("szExeFile", ctypes.c_wchar * 260),
    ]


_K32 = ctypes.WinDLL("kernel32", use_last_error=True)
_PSAPI = ctypes.WinDLL("psapi", use_last_error=True)
_memory_info = getattr(_K32, "K32GetProcessMemoryInfo", None) or _PSAPI.GetProcessMemoryInfo
_memory_info.argtypes = [wintypes.HANDLE, ctypes.POINTER(PROCESS_MEMORY_COUNTERS_EX), wintypes.DWORD]
_memory_info.restype = wintypes.BOOL
_K32.GetProcessHandleCount.argtypes = [wintypes.HANDLE, ctypes.POINTER(wintypes.DWORD)]
_K32.GetProcessHandleCount.restype = wintypes.BOOL
_K32.GetProcessTimes.argtypes = [wintypes.HANDLE, ctypes.POINTER(wintypes.FILETIME), ctypes.POINTER(wintypes.FILETIME),
                                 ctypes.POINTER(wintypes.FILETIME), ctypes.POINTER(wintypes.FILETIME)]
_K32.GetProcessTimes.restype = wintypes.BOOL
_K32.GetSystemTimes.argtypes = [ctypes.POINTER(wintypes.FILETIME), ctypes.POINTER(wintypes.FILETIME), ctypes.POINTER(wintypes.FILETIME)]
_K32.GetSystemTimes.restype = wintypes.BOOL
_K32.CloseHandle.argtypes = [wintypes.HANDLE]
_K32.CloseHandle.restype = wintypes.BOOL
_K32.CreateToolhelp32Snapshot.argtypes = [wintypes.DWORD, wintypes.DWORD]
_K32.CreateToolhelp32Snapshot.restype = wintypes.HANDLE
_K32.Process32FirstW.argtypes = [wintypes.HANDLE, ctypes.POINTER(PROCESSENTRY32W)]
_K32.Process32FirstW.restype = wintypes.BOOL
_K32.Process32NextW.argtypes = [wintypes.HANDLE, ctypes.POINTER(PROCESSENTRY32W)]
_K32.Process32NextW.restype = wintypes.BOOL


def process_table():
    """pid -> (parent pid, exe name) from a read-only Toolhelp snapshot."""
    snap = _K32.CreateToolhelp32Snapshot(0x2, 0)
    if snap == wintypes.HANDLE(-1).value:
        return {}
    table = {}
    try:
        entry = PROCESSENTRY32W()
        entry.dwSize = ctypes.sizeof(PROCESSENTRY32W)
        ok = _K32.Process32FirstW(snap, ctypes.byref(entry))
        while ok:
            table[int(entry.th32ProcessID)] = (int(entry.th32ParentProcessID), str(entry.szExeFile))
            ok = _K32.Process32NextW(snap, ctypes.byref(entry))
    finally:
        _K32.CloseHandle(snap)
    return table


def process_metrics(pid, name=""):
    handle = _K32.OpenProcess(0x0400 | 0x0010, False, int(pid))
    if not handle:
        return None
    try:
        counters = PROCESS_MEMORY_COUNTERS_EX()
        counters.cb = ctypes.sizeof(PROCESS_MEMORY_COUNTERS_EX)
        if not _memory_info(handle, ctypes.byref(counters), counters.cb):
            return None
        handles = wintypes.DWORD()
        _K32.GetProcessHandleCount(handle, ctypes.byref(handles))
        created, exited, kernel, user = (wintypes.FILETIME() for _ in range(4))
        _K32.GetProcessTimes(handle, ctypes.byref(created), ctypes.byref(exited),
                             ctypes.byref(kernel), ctypes.byref(user))
        def seconds(ft):
            return ((ft.dwHighDateTime << 32) | ft.dwLowDateTime) / 1e7
        return {
            "pid": int(pid), "name": name,
            "working_set_mb": round(counters.WorkingSetSize / 1048576, 3),
            "private_mb": round(counters.PrivateUsage / 1048576, 3),
            "peak_working_set_mb": round(counters.PeakWorkingSetSize / 1048576, 3),
            "handles": int(handles.value),
            "cpu_seconds": round(seconds(kernel) + seconds(user), 4),
        }
    finally:
        _K32.CloseHandle(handle)


def tree_metrics(pids):
    """Collect roots and all live descendants (WebView2 helper processes stay visible)."""
    table = process_table()
    roots = {int(p) for p in pids if p}
    selected = {p for p in roots if p in table}
    changed = True
    while changed:
        changed = False
        for pid, (ppid, _name) in table.items():
            if ppid in selected and pid not in selected:
                selected.add(pid)
                changed = True
    rows = []
    for pid in sorted(selected):
        item = process_metrics(pid, table.get(pid, ("", ""))[1])
        if item:
            rows.append(item)
    return {
        "pids": sorted(selected),
        "processes": rows,
        "process_count": len(rows),
        "working_set_mb": round(sum(r["working_set_mb"] for r in rows), 3),
        "private_mb": round(sum(r["private_mb"] for r in rows), 3),
        "handles": sum(r["handles"] for r in rows),
        "cpu_seconds": round(sum(r["cpu_seconds"] for r in rows), 4),
    }


def live_pids(pids):
    table = process_table()
    return [int(p) for p in pids if int(p) in table]


def system_load():
    """Short system CPU sample and named process counts for interpreting concurrent load."""
    def ticks():
        idle, kernel, user = wintypes.FILETIME(), wintypes.FILETIME(), wintypes.FILETIME()
        _K32.GetSystemTimes(ctypes.byref(idle), ctypes.byref(kernel), ctypes.byref(user))
        def value(ft):
            return (ft.dwHighDateTime << 32) | ft.dwLowDateTime
        return value(idle), value(kernel), value(user)
    a = ticks()
    time.sleep(0.2)
    b = ticks()
    d_idle = b[0] - a[0]
    d_total = (b[1] - a[1]) + (b[2] - a[2])
    busy = round(100.0 * (1.0 - (d_idle / d_total if d_total else 0.0)), 1)
    table = process_table()
    names = {}
    for _pid, (_ppid, name) in table.items():
        key = name.lower()
        if key in ("corig.exe", "python.exe", "msedgewebview2.exe", "pwsh.exe", "cl.exe", "cmake.exe", "node.exe", "git.exe"):
            names[key] = names.get(key, 0) + 1
    return {"cpu_busy_percent_200ms": busy, "processes": names}


def wait_dead(pids, timeout=5.0):
    started = time.perf_counter()
    deadline = started + timeout
    while time.perf_counter() < deadline:
        alive = live_pids(pids)
        if not alive:
            return round((time.perf_counter() - started) * 1000, 2), []
        time.sleep(.05)
    return round((time.perf_counter() - started) * 1000, 2), live_pids(pids)


def base_env(work, scope=None):
    work = Path(work)
    work.mkdir(parents=True, exist_ok=True)
    for name in ("data", "user", "local"):
        (work / name).mkdir(exist_ok=True)
    env = {k: v for k, v in os.environ.items()
           if not k.startswith("CORIG_") and k not in ("PYTHONPATH", "PYTHONHOME")}
    env.update(
        CORIG_DATA=str(work / "data"), USERPROFILE=str(work / "user"),
        LOCALAPPDATA=str(work / "local"), PYTHONDONTWRITEBYTECODE="1",
    )
    if scope is not None:
        env["CORIG_SCOPE"] = scope if isinstance(scope, str) else work.name
    return env


def cli(exe, work, env, *args, timeout=180, check=True):
    """Run one CLI command and return (parsed JSON or None, elapsed ms, CompletedProcess)."""
    started = time.perf_counter()
    p = subprocess.run([str(exe), *map(str, args)], cwd=work, env=env, capture_output=True, timeout=timeout)
    if check and p.returncode:
        elapsed = (time.perf_counter() - started) * 1000
        raise RuntimeError(f"CLI {' '.join(map(str, args))} exit {p.returncode} after {elapsed:.1f} ms: "
                           + p.stderr.decode("utf8", "replace")[-1200:] + " | stdout: " + p.stdout[:400].decode("utf8", "replace"))
    data = json.loads(p.stdout) if p.stdout.strip() and p.returncode == 0 else None
    elapsed = (time.perf_counter() - started) * 1000
    return data, elapsed, p


def start_hidden(ctx, work, env, entry):
    info, elapsed, _ = cli(ctx.exe, work, env, "run", entry, "--hidden", "--full", timeout=90)
    if not isinstance(info, dict) or not info.get("app"):
        raise RuntimeError("Hidden run returned no app id: " + repr(info)[:300])
    if info.get("visible") is not False or info.get("shows", 0) or info.get("activations", 0):
        raise RuntimeError("Hidden application became visible: " + repr({k: info.get(k) for k in ("visible", "shows", "activations")}))
    return info, elapsed


def stop_app(exe, work, env, app, pids=None, timeout=20):
    """Stop one owned hidden app and confirm its host/worker processes exit."""
    t = time.perf_counter()
    p = subprocess.run([str(exe), "stop", "--app", app], cwd=work, env=env, capture_output=True, timeout=timeout)
    stop_ms = (time.perf_counter() - t) * 1000
    if p.returncode:
        raise RuntimeError(f"stop {app} exit {p.returncode}: " + p.stderr.decode("utf8", "replace")[-800:])
    release_ms, alive = wait_dead(pids or [], timeout=5)
    return round(stop_ms, 3), release_ms, alive


class Scratch:
    """Managed build/tmp scratch with evidence outside; removes tree with WebView lock retries."""
    def __init__(self, name):
        BUILD_TMP.mkdir(parents=True, exist_ok=True)
        if BUILD_TMP.resolve() != BUILD_TMP:
            raise ValueError("Linked build/tmp")
        self.path = Path(tempfile.mkdtemp(prefix=f"perf-rework-{name}-", dir=BUILD_TMP))

    def cleanup(self):
        for delay in (0, .2, .5, 1, 2, 3):
            time.sleep(delay)
            try:
                if self.path.exists():
                    shutil.rmtree(self.path)
                return
            except OSError:
                if delay == 3:
                    print(f"Deferred scratch cleanup: {self.path}", file=sys.stderr, flush=True)


class Context:
    def __init__(self, kit, evidence, longrun_seconds):
        self.kit = Path(kit).resolve()
        self.exe = self.kit / "corig.exe"
        if not self.exe.is_file():
            raise ValueError(f"Missing kit executable: {self.exe}")
        self.evidence = evidence
        self.longrun_seconds = longrun_seconds
        self.scratch = Scratch("run")
        self.work = self.scratch.path

    def subdir(self, name):
        path = self.work / name
        path.mkdir(parents=True, exist_ok=True)
        return path


# --------------------------------------------------------------------------- fixtures

BIG_APP = '''from corig import App, action, ui
from corig.series import Series

N = {n}
series = Series({{f"ch{{i}}": "V" for i in range(1, 7)}}, capacity=max(2, N))
for k in range(N):
    series.append(k / 100.0, **{{f"ch{{i}}": ((k + i) % 97) * 0.01 for i in range(1, 7)}})

class Probe:
    def state(self):
        return {{"count": len(series.rows["ch1"])}}

    @action
    def ping(self):
        return {{"count": len(series.rows["ch1"])}}

app = App("R5 Output", theme_switch=False)
app.add("history", series)
app.add("probe", Probe())
app.show(ui.value("Samples", name="samples", value=lambda: len(series.rows["ch1"])))
app.run()
'''

SINGLE_PROJECT = '''from corig import App, ui
app = App("Stable pages", theme_switch=False, window=ui.window(width=900, height=620))
main_panel = ui.custom(name="main_panel", height=120, html='<button data-corig-id="go">Go</button>')
notes_panel = ui.custom(name="notes_panel", height=90, html='<button data-corig-id="n">Note</button>')
notes = ui.drawer("Notes", notes_panel, navigation="notes")
pages = {"A": ui.column(ui.value("A", name="a_value", value=1), gap=6), "B": ui.column(notes, gap=6)}
app.show(ui.column(main_panel, ui.tabs(pages, navigation="pages"), gap=8))
app.run()
'''

MULTI_PROJECT = '''from corig import App, ui
opened = {{"report": False}}
def open_report(): opened["report"] = True
def close_report(): opened["report"] = False
b1 = ui.button("Open", name="open_report"); b1.on_click(open_report)
b2 = ui.button("Close", name="close_report"); b2.on_click(close_report)
mode = ui.segmented("Mode", {{"overview": "Overview", "detail": "Detail"}}, name="mode")
mode_pages = {{"overview": ui.column(ui.value("Overview", name="overview_v", value=1)),
              "detail": ui.column(ui.value("Detail", name="detail_v", value=2))}}
tabs = {{f"Tab{{i}}": ui.column(ui.value(f"Value {{i}}", name=f"v{{i}}", value=i),
          ui.custom(name=f"panel{{i}}", height=80, html='<button data-corig-id="go">Go</button>'), gap=6)
        for i in range({pages})}}
drawer = ui.drawer("Notes", ui.custom(name="notes_panel", height=80, html='<button data-corig-id="note">Note</button>'), navigation="notes")
report_panel = ui.custom(name="report_panel", height=80, html='<button data-corig-id="report_go">Go</button>', visible=lambda: opened["report"])
app = App("Perf Pages", theme_switch=False, window=ui.window(width=900, height=620))
app.show(ui.workspace(toolbar=ui.toolbar(mode, b1, b2),
                      center=ui.column(ui.tabs(tabs, navigation="tabs"),
                                       ui.modes(mode_pages, current=lambda: mode.value),
                                       drawer, report_panel, gap=6)))
app.run()
'''

MULTI_TOML = '''[app]
name = "PerfPages"
entry = "main.py"
[verification.pages.report]
steps = [["click", "open_report"]]
restore = [["click", "close_report"]]
'''

HISTORY_PLOT_APP = '''from corig import App, ui
from time import monotonic
from math import sin
app = App("Six traces")
history = app.series(["a", "b", "c", "d", "e", "f"])
def tick():
    t = monotonic()
    history.append(t, **{key: sin(t * 3 + i) for i, key in enumerate("abcdef")})
for i in range(1000):
    history.append(monotonic() - 11 + i / 100, **{k: sin(i / 10) for k in "abcdef"})
app.show(ui.plot(history, tail=10, height=380))
app.every(.01, tick).start()
app.run()
'''

BINDING_APP = '''from corig import App, action, ui
from corig.series import Series
from corig.resources.waveform import Waveform
from corig.streams import SampleStream, Samples

live = Series({"A": "V", "B": "V"}, capacity=1000)
for i in range(20):
    live.append(i * 0.1, A=float(i), B=float(i * 2))
alt = Series({"A": "V", "B": "V"}, capacity=1000)
for i in range(12):
    alt.append(i * 0.1, A=float(100 + i), B=float(200 + i))
view = live.view(name="chart", tail=1.0, pixels=400, height=420)
chart = view.device
stream1 = SampleStream(2)
stream2 = SampleStream(2)
wave = Waveform(stream1, window=64, names=["X", "Y"], sample_rate_hz=100)
stream1.publish(Samples(1, 1, tuple((i * 0.1, -i * 0.1) for i in range(30))))
stream2.publish(Samples(1, 1, tuple((1 + i * 0.1, 2 + i * 0.1) for i in range(30))))

class Control:
    def state(self):
        return {"chart_source": chart.read()["source"]["id"], "wave_source": wave.state()["source"]["id"]}

    @action
    def alt(self):
        return chart.bind(alt)

    @action
    def live(self):
        return chart.bind(live)

    @action
    def switch_wave(self):
        return wave.bind(stream2)

    @action
    def back_wave(self):
        return wave.bind(stream1)

app = App("R11 Binding", theme_switch=False)
app.add("control", Control())
app.add("live", live)
app.add("alt", alt)
app.show(ui.column(view, wave.view(name="wave", height=200)))
app.run()
'''


# --------------------------------------------------------------------------- suites

def suite_startup(ctx):
    ev = ctx.evidence
    suite = "startup"
    entry = ctx.kit / "examples" / "signal_desk"
    if not entry.exists():
        raise RuntimeError(f"Missing kit example: {entry}")
    cold, cold_info = [], []
    for i in range(3):
        work = ctx.subdir(f"startup-cold-{i}")
        env = base_env(work)
        info, elapsed = start_hidden(ctx, work, env, entry)
        cold.append(elapsed)
        cold_info.append({"run": i, "ms": round(elapsed, 3), "pid": info.get("pid"), "host": info.get("host"),
                          "reported_elapsed_ms": info.get("elapsed_ms")})
        stop_ms, release_ms, alive = stop_app(ctx.exe, work, env, info["app"], [info.get("host"), info.get("pid")])
        if alive:
            raise RuntimeError(f"Cold startup instance did not exit: {alive}")
    work = ctx.subdir("startup-warm")
    env = base_env(work)
    info, first_reuse = start_hidden(ctx, work, env, entry)
    stop_app(ctx.exe, work, env, info["app"], [info.get("host"), info.get("pid")])
    warm = []
    for i in range(7):
        info, elapsed = start_hidden(ctx, work, env, entry)
        warm.append(elapsed)
        stop_ms, release_ms, alive = stop_app(ctx.exe, work, env, info["app"], [info.get("host"), info.get("pid")])
        if alive:
            raise RuntimeError(f"Warm startup instance did not exit: {alive}")
    ev.metric(suite, "cold_start_ms", cold, note="fresh isolated data/profile per sample")
    ev.metric(suite, "first_reuse_start_ms", [first_reuse], note="first run after a fresh profile")
    ev.metric(suite, "warm_start_ms", warm, note="same profile after one discarded warm-up")
    ev.detail(suite, "cold_runs", cold_info)
    ev.detail(suite, "entry", str(entry))
    ev.detail(suite, "warm_sample_note", "one untimed warm-up run precedes the 7 warm samples")


def suite_cli(ctx):
    ev = ctx.evidence
    suite = "cli"
    work = ctx.subdir("cli")
    env = base_env(work)
    entry = ctx.kit / "examples" / "signal_desk"
    info, _ = start_hidden(ctx, work, env, entry)
    app = info["app"]
    names = ["capabilities", "status_item", "call_pause", "batch_pause_resume", "preview_capture",
             "internal_capture", "inspect_summary", "inspect_fields"]
    samples = {name: [] for name in names}
    bytes_seen = {}
    try:
        cli(ctx.exe, work, env, "call", "tape.load", "path=" + str(entry / "resources/csv_replay/trace.csv"), "--app", app)
        cli(ctx.exe, work, env, "call", "tape.seek", "cursor=1024", "--app", app)
        cli(ctx.exe, work, env, "ui", "tree", "--size", "1220x710", "--app", app)
        for i in range(20):
            data, ms, p = cli(ctx.exe, work, env, "capabilities")
            samples["capabilities"].append(ms); bytes_seen["capabilities"] = len(p.stdout)
            data, ms, p = cli(ctx.exe, work, env, "status", "wave.last", "--app", app)
            if data.get("wave.last") != 1024:
                raise RuntimeError("Wrong wave.last: " + repr(data))
            samples["status_item"].append(ms); bytes_seen["status_item"] = len(p.stdout)
            data, ms, p = cli(ctx.exe, work, env, "call", "wave.pause", "--app", app)
            samples["call_pause"].append(ms); bytes_seen["call_pause"] = len(p.stdout)
            data, ms, p = cli(ctx.exe, work, env, "batch", "wave.pause", "wave.resume", "--app", app)
            samples["batch_pause_resume"].append(ms); bytes_seen["batch_pause_resume"] = len(p.stdout)
            data, ms, p = cli(ctx.exe, work, env, "capture", "--mode", "preview", "--output", work / f"preview{i}.png", "--app", app)
            samples["preview_capture"].append(ms); bytes_seen["preview_capture"] = len(p.stdout)
            if not (work / f"preview{i}.png").is_file():
                raise RuntimeError("Preview capture file missing")
            data, ms, p = cli(ctx.exe, work, env, "capture", "--output", work / f"frame{i}.png", "--app", app)
            samples["internal_capture"].append(ms); bytes_seen["internal_capture"] = len(p.stdout)
            if not (work / f"frame{i}.png").is_file():
                raise RuntimeError("Internal capture file missing")
            data, ms, p = cli(ctx.exe, work, env, "inspect", "--app", app)
            if data.get("observation", {}).get("detail") != "summary":
                raise RuntimeError("Default inspect is not a summary")
            samples["inspect_summary"].append(ms); bytes_seen["inspect_summary"] = len(p.stdout)
            data, ms, p = cli(ctx.exe, work, env, "inspect", "--app", app, "--fields", "wave.last,wave.paused,wave.visible")
            fields = data.get("fields", {})
            if fields.get("wave.last") != 1024:
                raise RuntimeError("inspect --fields wave.last mismatch: " + repr(fields))
            samples["inspect_fields"].append(ms); bytes_seen["inspect_fields"] = len(p.stdout)
        for name in names:
            ev.metric(suite, name, samples[name])
        ev.detail(suite, "stdout_bytes", bytes_seen)
        ev.detail(suite, "iterations", 20)
        ev.detail(suite, "note", "same fixture and command order as tools/benchmark.py; native fast CLI (no CORIG_SCOPE)")
    finally:
        stop_app(ctx.exe, work, env, app, [info.get("host"), info.get("pid")])


def sdk_bench(ctx, kind, index=0):
    work = ctx.subdir(f"sdk-bench-{kind}")
    env = base_env(work)
    started = time.perf_counter()
    p = subprocess.run([sys.executable, "-B", str(Path(__file__).resolve()), "sdk-bench", "--kit", str(ctx.kit), "--kind", kind],
                       cwd=work, env=env, capture_output=True, timeout=240)
    seconds = time.perf_counter() - started
    if p.returncode:
        raise RuntimeError(f"sdk-bench {kind} exit {p.returncode}: " + p.stderr.decode("utf8", "replace")[-1600:])
    data = json.loads(p.stdout)
    ctx.evidence.raw(f"sdk-{kind}-{index}.json", data)
    data["_wall_seconds"] = round(seconds, 3)
    return data


def suite_inspect_big(ctx):
    ev = ctx.evidence
    suite = "inspect_big"
    entry_paths = {}
    for mode in ("native", "scope"):
        for n in (1000, 1000000):
            tag = f"{mode}-{n}"
            work = ctx.subdir(f"inspect-{tag}")
            scope = f"perf-rework-big-{tag}-{os.getpid()}" if mode == "scope" else None
            env = base_env(work, scope=scope)
            entry = work / "big_app.py"
            entry.write_text(BIG_APP.format(n=n), "utf8")
            entry_paths[tag] = str(entry)
            info, startup_ms = start_hidden(ctx, work, env, entry)
            app = info["app"]
            try:
                default_reps = []
                default_bytes = None
                for _ in range(7):
                    data, ms, p = cli(ctx.exe, work, env, "inspect", "--app", app)
                    default_reps.append(ms)
                    if default_bytes is None:
                        default_bytes = len(p.stdout)
                        if data.get("observation", {}).get("detail") != "summary":
                            raise RuntimeError("Big inspect default is not summary")
                        if data.get("observation", {}).get("truncated") is not True:
                            raise RuntimeError("Big inspect summary not marked truncated")
                        desc = data["resources"]["history"]["channels"]["ch1"]["$omitted"]
                        if desc.get("length") != n:
                            raise RuntimeError(f"Omitted length {desc.get('length')} != {n}")
                        if default_bytes > 24576:
                            raise RuntimeError(f"Default inspect output too large: {default_bytes}")
                    elif len(p.stdout) != default_bytes:
                        raise RuntimeError("Default inspect output size changed between repeats")
                key_prefix = "scope" if mode == "scope" else "native"
                ev.metric(suite, f"{key_prefix}_default_inspect_{n}_ms", default_reps)
                ev.metric(suite, f"{key_prefix}_default_inspect_{n}_bytes", [default_bytes], unit="bytes", direction="equal",
                          note="exact stdout bytes, single measurement")
                ev.detail(suite, f"{tag}_startup_ms", round(startup_ms, 3))
                if mode == "scope":
                    continue
                # Native path: full correctness and latency of other observation forms.
                full_times, full_bytes = [], None
                for _ in range(3):
                    data, ms, p = cli(ctx.exe, work, env, "inspect", "--app", app, "--full")
                    full_times.append(ms)
                    if full_bytes is None:
                        full_bytes = len(p.stdout)
                        if "observation" in data:
                            raise RuntimeError("--full unexpectedly includes observation")
                        if len(data["resources"]["history"]["channels"]["ch1"]) == 0:
                            raise RuntimeError("--full returned no channel rows")
                    elif len(p.stdout) != full_bytes:
                        raise RuntimeError("--full output size changed")
                ev.metric(suite, f"full_inspect_{n}_ms", full_times)
                ev.metric(suite, f"full_inspect_{n}_bytes", [full_bytes], unit="bytes", direction="equal",
                          note="exact stdout bytes, single measurement")
                fields_times, fields_bytes, fields_value = [], None, None
                for _ in range(7):
                    data, ms, p = cli(ctx.exe, work, env, "inspect", "--app", app, "--fields", "history.clock,history.units.ch1,probe.count")
                    fields_times.append(ms)
                    if fields_bytes is None:
                        fields_bytes = len(p.stdout)
                        fields_value = data.get("fields")
                        expected = {"history.clock": "device", "history.units.ch1": "V", "probe.count": n}
                        if fields_value != expected or "resources" in data or data.get("observation", {}).get("detail") != "fields":
                            raise RuntimeError(f"inspect --fields mismatch: {data}")
                    elif len(p.stdout) != fields_bytes:
                        raise RuntimeError("--fields output size changed")
                ev.metric(suite, f"fields_inspect_{n}_ms", fields_times)
                ev.metric(suite, f"fields_inspect_{n}_bytes", [fields_bytes], unit="bytes", direction="equal",
                          note="exact stdout bytes, single measurement")
                # Missing field remains a structured error.
                bad, _, bad_p = cli(ctx.exe, work, env, "inspect", "--app", app, "--fields", "history.none", check=False)
                if bad_p.returncode == 0 or b"history.none" not in bad_p.stderr:
                    raise RuntimeError("Missing inspect field did not fail")
                bad_json = json.loads(bad_p.stderr.decode("utf8", "replace"))
                if not bad_json.get("error") or not bad_json.get("code"):
                    raise RuntimeError("Missing field error lacks error/code")
                scalar, scalar_ms, scalar_p = cli(ctx.exe, work, env, "status", "--app", app, "samples.value")
                if scalar.get("samples.value") != n:
                    raise RuntimeError("Scalar status mismatch: " + repr(scalar))
                status_times, status_bytes = [], None
                for _ in range(7):
                    data, ms, p = cli(ctx.exe, work, env, "status", "--app", app, "history.channels.ch1")
                    status_times.append(ms)
                    if status_bytes is None:
                        status_bytes = len(p.stdout)
                        if data["history.channels.ch1"].get("$omitted", {}).get("length") != n:
                            raise RuntimeError("Channel status omitted length mismatch")
                        if data.get("observation", {}).get("truncated") is not True:
                            raise RuntimeError("Channel status not truncated")
                    elif len(p.stdout) != status_bytes:
                        raise RuntimeError("Channel status size changed")
                ev.metric(suite, f"channel_status_{n}_ms", status_times)
                ev.metric(suite, f"channel_status_{n}_bytes", [status_bytes], unit="bytes", direction="equal",
                          note="exact stdout bytes, single measurement")
                status_full, _, _ = cli(ctx.exe, work, env, "status", "--app", app, "--full", "history.channels.ch1")
                if len(status_full["history.channels.ch1"]) == 0 or "observation" in status_full:
                    raise RuntimeError("status --full failed on big channel")
                read_times, last_value = [], None
                for _ in range(7):
                    data, ms, p = cli(ctx.exe, work, env, "read", "--app", app, "history.channels.ch1", "--since", n - 3, "--limit", 3)
                    read_times.append(ms)
                    if data.get("total") != n or data.get("since") != n - 3 or len(data.get("values", [])) != 3:
                        raise RuntimeError("read page mismatch: " + repr(data)[:300])
                    last_value = data["values"][-1]
                    if abs(last_value[0] - (n - 1) / 100.0) > 1e-9:
                        raise RuntimeError("read page timestamp mismatch")
                ev.metric(suite, f"read_last_{n}_ms", read_times)
                call_times = []
                expected_call = {"ok": True, "result": {"count": n}}
                for _ in range(7):
                    data, ms, p = cli(ctx.exe, work, env, "call", "--app", app, "probe.ping")
                    call_times.append(ms)
                    if data != expected_call:
                        raise RuntimeError("call ping mismatch: " + repr(data))
                ev.metric(suite, f"call_ping_{n}_ms", call_times)
                ev.detail(suite, f"native_{n}", {
                    "default_bytes": default_bytes, "full_bytes": full_bytes, "fields_bytes": fields_bytes,
                    "status_bytes": status_bytes, "fields": fields_value, "read_last": last_value,
                    "scalar_status_ms": round(scalar_ms, 3),
                })
            finally:
                stop_ms, release_ms, alive = stop_app(ctx.exe, work, env, app, [info.get("host"), info.get("pid")])
                if alive:
                    raise RuntimeError(f"Big inspect app did not exit: {alive}")
    try:
        data = sdk_bench(ctx, "inspect_snapshot")
        ev.raw("sdk-inspect_snapshot.json", data)
        for n, block in (("1000", data["1000"]), ("1000000", data["1000000"])):
            for name, samples in block["timings"].items():
                ev.metric(suite, f"sdk_{name}_{n}", samples, note="in-process candidate SDK, 3 repeats")
            ev.metric(suite, f"sdk_summary_bytes_{n}", [block["summary_json_bytes"]], unit="bytes", direction="equal",
                      note="exact JSON bytes")
            ev.metric(suite, f"sdk_raw_bytes_{n}", [block["raw_json_bytes"]], unit="bytes", direction="equal",
                      note="exact JSON bytes")
            ev.metric(suite, f"sdk_summary_peak_mb_{n}", [block["summary_peak_mb"]], unit="MB", direction="lower",
                      note="tracemalloc peak")
            ev.metric(suite, f"sdk_raw_peak_mb_{n}", [block["raw_dump_peak_mb"]], unit="MB", direction="lower",
                      note="tracemalloc peak")
        ev.detail(suite, "sdk_snapshot", {n: {k: v for k, v in block.items() if k != "timings"} for n, block in
                                          (("1000", data["1000"]), ("1000000", data["1000000"]))})
    except Exception as error:
        ev.detail(suite, "sdk_bench_error", str(error))
        raise
    ev.detail(suite, "entry_paths", entry_paths)


def suite_capture(ctx):
    ev = ctx.evidence
    suite = "capture"
    work = ctx.subdir("capture-seq")
    env = base_env(work)
    entry = ctx.kit / "examples" / "signal_desk"
    info, _ = start_hidden(ctx, work, env, entry)
    app = info["app"]
    seq_times = []
    meta_rows = []
    try:
        cli(ctx.exe, work, env, "call", "tape.load", "path=" + str(entry / "resources/csv_replay/trace.csv"), "--app", app)
        cli(ctx.exe, work, env, "call", "tape.seek", "cursor=1024", "--app", app)
        cli(ctx.exe, work, env, "ui", "tree", "--size", "1220x710", "--app", app)
        for i in range(20):
            target = work / f"seq-{i:02d}.png"
            cap, ms, p = cli(ctx.exe, work, env, "capture", "--app", app, "--output", target)
            seq_times.append(ms)
            data = target.read_bytes() if target.is_file() else b""
            meta = cap.get("capture", {})
            meta_rows.append({
                "ms": round(ms, 3), "bytes": len(data), "width": cap.get("width"), "height": cap.get("height"),
                "file_exists": target.is_file(), "png": data.startswith(b"\x89PNG\r\n\x1a\n"),
                "stable": meta.get("stable"), "attempts": meta.get("attempts"), "recovered": len(meta.get("recovered") or []),
                "image_size": meta.get("image_size"), "expected_image_size": meta.get("expected_image_size"),
            })
        if not all(r["file_exists"] and r["png"] and r["stable"] is True and r["attempts"] and r["attempts"] <= 3 for r in meta_rows):
            raise RuntimeError("Sequential capture metadata validation failed")
        if not all(r["image_size"] == r["expected_image_size"] for r in meta_rows if r["expected_image_size"]):
            raise RuntimeError("Sequential capture image/expected size mismatch")
        ev.metric(suite, "sequential_capture_ms", seq_times)
        ev.detail(suite, "sequential", {
            "bytes_min": min(r["bytes"] for r in meta_rows), "bytes_max": max(r["bytes"] for r in meta_rows),
            "width": sorted({r["width"] for r in meta_rows}), "height": sorted({r["height"] for r in meta_rows}),
            "attempts": {str(a): sum(1 for r in meta_rows if r["attempts"] == a) for a in sorted({r["attempts"] for r in meta_rows})},
            "recovered_total": sum(r["recovered"] for r in meta_rows), "all_stable": True,
        })
    finally:
        stop_app(ctx.exe, work, env, app, [info.get("host"), info.get("pid")])

    # Concurrent captures on six independent hidden instances.
    cwork = ctx.subdir("capture-concurrent")
    cenv = base_env(cwork)
    apps = []
    try:
        for i in range(6):
            inst, _ = start_hidden(ctx, cwork, cenv, entry)
            cli(ctx.exe, cwork, cenv, "call", "tape.load", "path=" + str(entry / "resources/csv_replay/trace.csv"), "--app", inst["app"])
            cli(ctx.exe, cwork, cenv, "call", "tape.seek", "cursor=1024", "--app", inst["app"])
            cli(ctx.exe, cwork, cenv, "ui", "tree", "--size", "1220x710", "--app", inst["app"])
            apps.append(inst)

        def one_capture(tag, app_id, target):
            cap, ms, p = cli(ctx.exe, cwork, cenv, "capture", "--app", app_id, "--output", target)
            meta = cap.get("capture", {})
            data = target.read_bytes() if target.is_file() else b""
            return {
                "tag": tag, "ms": round(ms, 3), "ok": True, "bytes": len(data),
                "width": cap.get("width"), "height": cap.get("height"),
                "file": target.is_file(), "png": data.startswith(b"\x89PNG\r\n\x1a\n"),
                "stable": meta.get("stable"), "attempts": meta.get("attempts"),
                "recovered": len(meta.get("recovered") or []),
                "image_size": meta.get("image_size"), "expected_image_size": meta.get("expected_image_size"),
            }

        def run_level(level, workers, tasks_per_worker, pair_apps):
            barrier = threading.Barrier(workers)
            results = []
            errors = []

            def worker(w):
                local = []
                try:
                    barrier.wait(timeout=20)
                    for j in range(tasks_per_worker):
                        idx = pair_apps[w] if not pair_apps else (pair_apps[w][j % len(pair_apps[w])])
                        target = cwork / f"{level}-w{w}-{j}.png"
                        local.append(one_capture(f"{level}:w{w}:j{j}:app{idx}", apps[idx]["app"], target))
                except Exception as exc:
                    errors.append(f"worker {w}: {type(exc).__name__}: {exc}")
                results.extend(local)

            started = time.perf_counter()
            threads = [threading.Thread(target=worker, args=(w,)) for w in range(workers)]
            for t in threads: t.start()
            for t in threads: t.join(timeout=120)
            wall_ms = (time.perf_counter() - started) * 1000
            if any(t.is_alive() for t in threads) or errors:
                raise RuntimeError(f"{level} concurrency errors: {errors or 'thread hang'}")
            return results, wall_ms

        # 3 workers, each owns two apps and alternates; 24 captures, 3 concurrent.
        p3_results, p3_wall = run_level("p3", 3, 8, [[0, 3], [1, 4], [2, 5]])
        # 6 workers, each owns one app; 24 captures, 6 concurrent.
        p6_results, p6_wall = run_level("p6", 6, 4, [[0], [1], [2], [3], [4], [5]])
        all_rows = p3_results + p6_results
        bad = [r for r in all_rows if not (r["ok"] and r["file"] and r["png"] and r["stable"] is True and r["attempts"] and r["attempts"] <= 3)]
        if bad:
            raise RuntimeError(f"Concurrent capture validation failed: {bad[:3]}")
        ev.metric(suite, "parallel3_capture_ms", [r["ms"] for r in p3_results], note="3 concurrent workers, 6 instances, 24 captures")
        ev.metric(suite, "parallel6_capture_ms", [r["ms"] for r in p6_results], note="6 concurrent workers, 6 instances, 24 captures")
        ev.metric(suite, "parallel3_wall_ms", [p3_wall], note="single batch wall time")
        ev.metric(suite, "parallel6_wall_ms", [p6_wall], note="single batch wall time")
        ev.metric(suite, "parallel3_throughput", [len(p3_results) / (p3_wall / 1000.0)], unit="captures/s", direction="higher", note="single batch")
        ev.metric(suite, "parallel6_throughput", [len(p6_results) / (p6_wall / 1000.0)], unit="captures/s", direction="higher", note="single batch")

        def summarize(rows):
            at = {}
            for r in rows:
                at[str(r["attempts"])] = at.get(str(r["attempts"]), 0) + 1
            return {
                "captures": len(rows), "failures": 0, "all_stable": True,
                "attempts": at, "recovered_total": sum(r["recovered"] for r in rows),
                "bytes_min": min(r["bytes"] for r in rows), "bytes_max": max(r["bytes"] for r in rows),
                "sizes": sorted({(r["width"], r["height"]) for r in rows}),
                "image_size_matches": all(r["image_size"] == r["expected_image_size"] for r in rows if r["expected_image_size"]),
            }

        ev.detail(suite, "concurrent", {"parallel3": summarize(p3_results), "parallel6": summarize(p6_results),
                                        "instances": len(apps), "all_png_valid": True})
    finally:
        alive_left = []
        for inst in apps:
            try:
                sm, rm, alive = stop_app(ctx.exe, cwork, cenv, inst["app"], [inst.get("host"), inst.get("pid")])
                alive_left.extend(alive)
            except Exception as exc:
                alive_left.append(f"{inst['app']}: {exc}")
        if alive_left:
            raise RuntimeError(f"Concurrent capture apps left running: {alive_left}")


def suite_traversal(ctx):
    ev = ctx.evidence
    suite = "traversal"
    root = ctx.subdir("traversal")
    env = base_env(root)
    single = root / "single"
    single.mkdir()
    (single / "main.py").write_text(SINGLE_PROJECT, "utf8")
    multi = {}
    for pages in (4, 8):
        folder = root / f"multi{pages}"
        folder.mkdir()
        (folder / "main.py").write_text(MULTI_PROJECT.format(pages=pages), "utf8")
        (folder / "corig.toml").write_text(MULTI_TOML, "utf8")
        multi[pages] = folder

    def run_case(name, args, out_folder=None, expect_list=False):
        results = []
        samples = []
        meta = []
        for i in range(3):
            args_i = list(args)
            if out_folder:
                out = out_folder / f"{name}-{i}"
                args_i += ["--output", out]
            data, ms, p = cli(ctx.exe, root, env, *args_i, timeout=180)
            samples.append(ms)
            entry = {"ms": round(ms, 3), "ok": data.get("ok"), "failed": data.get("failed"),
                     "verdict": data.get("verdict"), "executed": data.get("executed")}
            if expect_list:
                entry["listed"] = data.get("listed")
                entry["count"] = data.get("count")
                entry["pages"] = [row.get("id") for row in data.get("pages", [])]
                if not (data.get("ok") and data.get("listed")) or not data.get("pages"):
                    raise RuntimeError(f"{name} list failed: {data}")
            else:
                visited = data.get("visited_pages", [])
                entry["visited_pages"] = [row.get("id") for row in visited]
                entry["visited_count"] = len(visited)
                entry["unvisited_pages"] = [(row.get("id"), row.get("reason")) for row in data.get("unvisited_pages", [])]
                entry["unverified"] = len(data.get("unverified", []))
                if not data.get("ok") or data.get("failed") != 0:
                    raise RuntimeError(f"{name} verify failed: {data}")
                if out_folder:
                    pngs = list(out.rglob("*.png"))
                    entry["png_count"] = len(pngs)
                    if not pngs:
                        raise RuntimeError(f"{name} produced no PNG evidence")
            results.append(entry)
        ev.metric(suite, name, samples)
        meta.append(results)
        return results

    # verify: legacy vs new safe traversal, list, selected page and page-count scaling.
    for name, folder, extra, out_folder in (
        ("verify_single_legacy", single, [], root / "out"),
        ("verify_single_all", single, ["--pages", "all"], root / "out"),
        ("verify_multi4_legacy", multi[4], [], root / "out"),
        ("verify_multi4_all", multi[4], ["--pages", "all"], root / "out"),
        ("verify_multi4_list", multi[4], ["--pages", "list"], None),
        ("verify_multi8_all", multi[8], ["--pages", "all"], root / "out"),
    ):
        if out_folder:
            out_folder.mkdir(exist_ok=True)
        rows = run_case(name, ["verify", str(folder), "--size", "900x620", *extra],
                        out_folder=out_folder, expect_list=(extra == ["--pages", "list"]))
        ev.detail(suite, name + "_runs", rows)
        if "all" in name and extra == ["--pages", "all"]:
            for row in rows:
                if row["unverified"] or row["unvisited_pages"]:
                    raise RuntimeError(f"{name} left uncovered pages: {row}")
        if extra == ["--pages", "all"]:
            for row in rows:
                # The e2 current-mode fix adds the current mode page to visited pages,
                # so require at least the original baseline count and keep the actual count in details.
                minimum = 7 if folder == multi[4] else (11 if folder == multi[8] else 3)
                if row["visited_count"] < minimum:
                    raise RuntimeError(f"{name} visited {row['visited_count']} pages, expected at least {minimum}")
        if name == "verify_multi4_legacy":
            for row in rows:
                if row["verdict"] == "passed":
                    raise RuntimeError("Legacy multi-page verify unexpectedly passed (expected partial)")

    # Selected page should only capture that page but still probes the catalog.
    out_selected = root / "out"
    out_selected.mkdir(exist_ok=True)
    selected_rows = run_case("verify_multi4_selected", ["verify", str(multi[4]), "--size", "900x620", "--pages", "Tab2"],
                             out_folder=out_selected)
    ev.detail(suite, "verify_multi4_selected_runs", selected_rows)

    # ui review direct comparison avoids static-check/evidence-store constant overhead.
    for name, extra in (("ui_review_multi4_legacy", []), ("ui_review_multi4_all", ["--pages", "all"])):
        samples = []
        runs = []
        for i in range(3):
            out = root / f"{name}-{i}"
            data, ms, p = cli(ctx.exe, root, env, "ui", "review", str(multi[4]), "--size", "900x620", *extra, "--output", out, timeout=180)
            samples.append(ms)
            pngs = list(out.rglob("*.png"))
            runs.append({"ms": round(ms, 3), "ok": data.get("ok"), "verdict": data.get("verdict"),
                         "failed": data.get("failed"), "png_count": len(pngs),
                         "visited_pages": [row.get("id") for row in data.get("visited_pages", [])]})
            if not data.get("ok") or not pngs:
                raise RuntimeError(f"{name} failed: {data}")
        ev.metric(suite, name, samples)
        ev.detail(suite, name + "_runs", runs)

    # Derived overhead: median difference between safe traversal and legacy walks.
    def med(case):
        return statistics.median(ev.results["suites"][suite]["cases"][case]["samples"])
    summary = {
        "verify_single_added_ms": round(med("verify_single_all") - med("verify_single_legacy"), 3),
        "verify_multi4_added_ms": round(med("verify_multi4_all") - med("verify_multi4_legacy"), 3),
        "verify_multi4_all_per_visited_page_ms": round(med("verify_multi4_all") / 7, 3),
        "ui_review_multi4_added_ms": round(med("ui_review_multi4_all") - med("ui_review_multi4_legacy"), 3),
    }
    ev.detail(suite, "derived", summary)


def process_usage(pids):
    rows = [process_metrics(p) for p in pids if p]
    rows = [r for r in rows if r]
    return round(sum(r["working_set_mb"] for r in rows), 3), round(sum(r["cpu_seconds"] for r in rows), 4)


def suite_plot(ctx):
    ev = ctx.evidence
    suite = "plot"
    work = ctx.subdir("plot-stream")
    env = base_env(work)
    stream = ROOT / "tests" / "scenarios" / "stream.py"
    info, _ = start_hidden(ctx, work, env, stream)
    app, pids = info["app"], [info.get("host"), info.get("pid")]
    try:
        time.sleep(1.2)
        base_ws, base_cpu = process_usage(pids)
        started = time.perf_counter()
        reports = []
        for _ in range(10):
            time.sleep(1.05)
            data, _, _ = cli(ctx.exe, work, env, "inspect", "--app", app)
            if data.get("shows") or data.get("display_errors"):
                raise RuntimeError("Unexpected visible window or rendering error during plot refresh")
            values = list(data.get("render", {}).values())
            if len(values) != 1:
                raise RuntimeError("Unexpected render report shape: " + repr(data.get("render")))
            sample = values[0]
            if reports and int(sample["frames"]) <= int(reports[-1]["frames"]):
                raise RuntimeError("Renderer frames stopped advancing")
            reports.append(dict(sample))
        elapsed = time.perf_counter() - started
        end_ws, end_cpu = process_usage(pids)
        fps = [float(r["fps"]) for r in reports]
        interval = [float(r["interval95"]) for r in reports if r.get("interval95") is not None]
        age = [float(r["age95"]) for r in reports if r.get("age95") is not None]
        publish = [float(r["publish95"]) for r in reports if r.get("publish95") is not None]
        frames = [int(r["frames"]) for r in reports]
        cpu_pct = 100.0 * (end_cpu - base_cpu) / elapsed
        ev.metric(suite, "refresh_fps", fps, unit="FPS", direction="higher", note="16 channels, 10 kHz target, 10 samples")
        if interval:
            ev.metric(suite, "interval95_ms", interval, note="frame interval P95 reported per sample")
        if age:
            ev.metric(suite, "age95_ms", age, note="latest sample to plot callback P95 per sample")
        if publish:
            ev.metric(suite, "publish95_ms", publish)
        ev.metric(suite, "busy_cpu_percent", [cpu_pct], unit="%", direction="lower", note="host + worker CPU over sampled window")
        ev.metric(suite, "busy_working_set_mb", [end_ws], unit="MB", direction="lower", note="host + worker at end of window")
        ev.metric(suite, "busy_frames_span", [frames[-1] - frames[0]], unit="fps-frames", direction="higher", note="acknowledged frames advanced in window")
        ev.detail(suite, "idle_before_window", {"working_set_mb": base_ws, "cpu_seconds_cumulative": base_cpu})
        ev.detail(suite, "samples", [{"fps": r.get("fps"), "interval95": r.get("interval95"), "age95": r.get("age95"),
                                      "publish95": r.get("publish95"), "frames": r.get("frames")} for r in reports])
        tree = tree_metrics(pids)
        ev.metric(suite, "busy_process_tree_working_set_mb", [tree["working_set_mb"]], unit="MB", direction="lower",
                  note="host + worker + descendants at end")
    finally:
        stop_app(ctx.exe, work, env, app, pids)
    # History plot acknowledged revision rate (Beta 8 history_perf convention).
    hwork = ctx.subdir("plot-history")
    henv = base_env(hwork)
    entry = hwork / "history_plot.py"
    entry.write_text(HISTORY_PLOT_APP, "utf8")
    info, _ = start_hidden(ctx, hwork, henv, entry)
    app, pids = info["app"], [info.get("host"), info.get("pid")]
    try:
        time.sleep(1.0)
        rates = []
        for _ in range(3):
            first, _, _ = cli(ctx.exe, hwork, henv, "ui", "tree", "--app", app)
            started = time.perf_counter()
            time.sleep(2.0)
            last, _, _ = cli(ctx.exe, hwork, henv, "ui", "tree", "--app", app)
            elapsed = time.perf_counter() - started
            rates.append(round((last["revision"] - first["revision"]) / elapsed, 2))
        if min(rates) <= 0:
            raise RuntimeError("History plot revisions did not advance")
        ev.metric(suite, "history_revisions_per_s", rates, unit="revisions/s", direction="higher",
                  note="six channels, 10 ms app.every tick, acknowledged tree revisions")
        ev.detail(suite, "history_revision_rates", rates)
    finally:
        stop_app(ctx.exe, hwork, henv, app, pids)


def suite_history(ctx):
    ev = ctx.evidence
    suite = "history"
    r5_runs = [sdk_bench(ctx, "r5series", i) for i in range(3)]
    scalars = {}
    for run in r5_runs:
        for name, value in run["scalars"].items():
            scalars.setdefault(name, []).append(value)
    for name, values in scalars.items():
        unit = "bytes" if name.endswith("_bytes") else "ms"
        direction = "equal" if name.endswith("_bytes") else "lower"
        ev.metric(suite, "series_" + name, values, unit=unit, direction=direction, note="in-process candidate SDK, 3 runs")
    if not all(run.get("ok") for run in r5_runs):
        raise RuntimeError("r5series SDK bench reported failed checks")
    ev.detail(suite, "series_runs", [{"scalars": run["scalars"], "checks": run.get("checks"),
                                      "wall_seconds": run.get("_wall_seconds")} for run in r5_runs])

    hp_runs = [sdk_bench(ctx, "history_perf", i) for i in range(2)]
    tail_times = [x for run in hp_runs for x in run["tail_times_ms"]]
    full_times = [x for run in hp_runs for x in run["full_times_ms"]]
    read_times = [x for run in hp_runs for x in run["read_state_times_ms"]]
    append_ms = [run["append_ms"] for run in hp_runs]
    for name, values, unit, direction in (
        ("query_tail_ms", tail_times, "ms", "lower"),
        ("query_full_ms", full_times, "ms", "lower"),
        ("read_state_page_ms", read_times, "ms", "lower"),
        ("append_200k_ms", append_ms, "ms", "lower"),
    ):
        ev.metric(suite, name, values, unit=unit, direction=direction, note="14 channels, 100 Hz, 100 queries per window per run")
    ev.metric(suite, "tail_state_bytes", [hp_runs[0]["tail_bytes"]], unit="bytes", direction="equal", note="JSON bytes of one state packet")
    ev.metric(suite, "full_state_bytes", [hp_runs[0]["full_bytes"]], unit="bytes", direction="equal", note="JSON bytes of one state packet")
    if not all(run.get("ok") for run in hp_runs):
        raise RuntimeError("history_perf SDK bench reported failed checks")
    ev.detail(suite, "history_perf_runs", [{k: v for k, v in run.items() if not k.endswith("_times_ms")} for run in hp_runs])

    bind_runs = [sdk_bench(ctx, "binding", i) for i in range(3)]
    bind_scalars = {}
    for run in bind_runs:
        for name, value in run["scalars"].items():
            bind_scalars.setdefault(name, []).append(value)
    for name, values in bind_scalars.items():
        unit = "bytes" if name.endswith("_bytes") else "ms"
        direction = "equal" if name.endswith("_bytes") else "lower"
        ev.metric(suite, "binding_" + name, values, unit=unit, direction=direction, note="in-process candidate SDK, 3 runs")
    if not all(run.get("ok") for run in bind_runs):
        raise RuntimeError("binding SDK bench reported failed checks")
    ev.detail(suite, "binding_runs", [{"scalars": run["scalars"], "checks": run.get("checks"),
                                       "wall_seconds": run.get("_wall_seconds")} for run in bind_runs])


def suite_longrun(ctx):
    ev = ctx.evidence
    suite = "longrun"
    duration = max(2.0, float(ctx.longrun_seconds))
    interval = 10.0 if duration >= 40 else max(1.0, duration / 4.0)
    work = ctx.subdir("longrun-stream")
    env = base_env(work)
    stream = ROOT / "tests" / "scenarios" / "stream.py"
    info, _ = start_hidden(ctx, work, env, stream)
    app = info["app"]
    root_pids = [info.get("host"), info.get("pid")]
    time.sleep(1.0)
    t0 = time.perf_counter()
    timeline = []
    all_tree_pids = set()
    try:
        deadline = t0 + duration
        while True:
            elapsed = time.perf_counter() - t0
            tree = tree_metrics(root_pids)
            all_tree_pids.update(tree["pids"])
            state, inspect_ms, _ = cli(ctx.exe, work, env, "inspect", "--app", app)
            if state.get("shows") or state.get("display_errors"):
                raise RuntimeError("Long-running stream became visible or reported display errors")
            render = state.get("render") or {}
            frames = {k: int(v.get("frames", 0)) for k, v in render.items()}
            hw = [process_metrics(p) for p in root_pids if p]
            hw = [r for r in hw if r]
            timeline.append({
                "elapsed_s": round(elapsed, 2),
                "host_worker_working_set_mb": round(sum(r["working_set_mb"] for r in hw), 3),
                "host_worker_private_mb": round(sum(r["private_mb"] for r in hw), 3),
                "tree_working_set_mb": tree["working_set_mb"],
                "tree_private_mb": tree["private_mb"],
                "tree_handles": tree["handles"],
                "tree_cpu_seconds": tree["cpu_seconds"],
                "tree_process_count": tree["process_count"],
                "frames": sum(frames.values()),
                "render_fps": {k: v.get("fps") for k, v in render.items()},
                "inspect_ms": round(inspect_ms, 3),
            })
            if elapsed >= duration:
                break
            time.sleep(min(interval, max(0.1, deadline - time.perf_counter())))
        if len(timeline) >= 2 and timeline[-1]["frames"] <= timeline[0]["frames"]:
            raise RuntimeError("Stream frames did not advance during long run")
        stop_ms, release_ms, alive = stop_app(ctx.exe, work, env, app, list(all_tree_pids | set(root_pids)))
        sessions = work / "data" / "config" / "sessions"
        left_sessions = sorted(p.name for p in sessions.iterdir()) if sessions.is_dir() else []
        if alive or left_sessions:
            raise RuntimeError(f"Long-run cleanup leftovers: alive={alive} sessions={left_sessions}")
        ws = [row["host_worker_working_set_mb"] for row in timeline]
        priv = [row["host_worker_private_mb"] for row in timeline]
        tree_ws = [row["tree_working_set_mb"] for row in timeline]
        handles = [row["tree_handles"] for row in timeline]
        ev.metric(suite, "longrun_working_set_mb", ws, unit="MB", direction="lower", note="host + worker series over time")
        ev.metric(suite, "longrun_private_mb", priv, unit="MB", direction="lower", note="host + worker private bytes over time")
        ev.metric(suite, "longrun_tree_working_set_mb", tree_ws, unit="MB", direction="lower", note="host + worker + descendants over time")
        ev.metric(suite, "longrun_tree_handles", handles, unit="handles", direction="lower", note="process tree handle count over time")
        ev.metric(suite, "longrun_stop_ms", [stop_ms], note="stop command wall time")
        ev.metric(suite, "longrun_release_ms", [release_ms], note="until recorded process tree exited")

        def slope(values, times):
            if len(values) < 2:
                return 0.0
            mx, my = sum(times) / len(times), sum(values) / len(values)
            den = sum((x - mx) ** 2 for x in times)
            return round(sum((x - mx) * (y - my) for x, y in zip(times, values)) / den * 60.0, 4) if den else 0.0
        times = [row["elapsed_s"] for row in timeline]
        ev.detail(suite, "stream_duration_s", round(time.perf_counter() - t0, 2))
        ev.detail(suite, "stream_samples", timeline)
        ev.detail(suite, "stream_trend", {
            "first_working_set_mb": ws[0], "last_working_set_mb": ws[-1], "max_working_set_mb": max(ws),
            "delta_working_set_mb": round(ws[-1] - ws[0], 3), "slope_working_set_mb_per_min": slope(ws, times),
            "first_private_mb": priv[0], "last_private_mb": priv[-1], "delta_private_mb": round(priv[-1] - priv[0], 3),
            "slope_private_mb_per_min": slope(priv, times),
            "first_tree_ws_mb": tree_ws[0], "last_tree_ws_mb": tree_ws[-1], "delta_tree_ws_mb": round(tree_ws[-1] - tree_ws[0], 3),
            "slope_tree_ws_mb_per_min": slope(tree_ws, times),
            "alive_after_stop": alive, "sessions_left": left_sessions,
        })
    finally:
        try:
            if live_pids(root_pids):
                stop_app(ctx.exe, work, env, app, list(all_tree_pids | set(root_pids)))
        except Exception:
            pass

    # Repeated start/observe/capture/stop cycles for resource release.
    cwork = ctx.subdir("longrun-cycles")
    cenv = base_env(cwork)
    entry = ctx.kit / "examples" / "signal_desk"
    start_ms, capture_ms, stop_list, release_list, ready_ws, ready_tree_ws, cycles_detail = [], [], [], [], [], [], []
    for i in range(8):
        info, ms = start_hidden(ctx, cwork, cenv, entry)
        start_ms.append(ms)
        root = [info.get("host"), info.get("pid")]
        hw = [process_metrics(p) for p in root if p]
        hw = [r for r in hw if r]
        tree = tree_metrics(root)
        ready_ws.append(round(sum(r["working_set_mb"] for r in hw), 3))
        ready_tree_ws.append(tree["working_set_mb"])
        cap, cms, _ = cli(ctx.exe, cwork, cenv, "capture", "--app", info["app"], "--output", cwork / f"cycle-{i}.png")
        capture_ms.append(cms)
        sm, rm, alive = stop_app(ctx.exe, cwork, cenv, info["app"], root)
        stop_list.append(sm); release_list.append(rm)
        sessions = cwork / "data" / "config" / "sessions"
        left = sorted(p.name for p in sessions.iterdir()) if sessions.is_dir() else []
        if alive or left:
            raise RuntimeError(f"Resource release cycle {i} leftovers: alive={alive}, sessions={left}")
        cycles_detail.append({"cycle": i, "start_ms": round(ms, 3), "capture_ms": round(cms, 3), "stop_ms": sm,
                              "release_ms": rm, "ready_ws_mb": ready_ws[-1], "tree_ws_mb": tree["working_set_mb"],
                              "tree_pids": tree["pids"], "sessions_left": left})
    for name, values, unit in (
        ("cycle_start_ms", start_ms, "ms"), ("cycle_capture_ms", capture_ms, "ms"),
        ("cycle_stop_ms", stop_list, "ms"), ("cycle_release_ms", release_list, "ms"),
        ("cycle_ready_working_set_mb", ready_ws, "MB"), ("cycle_ready_tree_working_set_mb", ready_tree_ws, "MB"),
    ):
        ev.metric(suite, name, values, unit=unit)
    ev.detail(suite, "resource_release_cycles", cycles_detail)
    ev.detail(suite, "cleanup", {"cycles": 8, "leftover_processes": 0, "leftover_sessions": 0})

    # Dynamic binding through public CLI controller actions on a live hidden app.
    bwork = ctx.subdir("longrun-binding")
    benv = base_env(bwork)
    entry = bwork / "binding_app.py"
    entry.write_text(BINDING_APP, "utf8")
    info, _ = start_hidden(ctx, bwork, benv, entry)
    app = info["app"]
    root_pids = [info.get("host"), info.get("pid")]
    groups = {"bind_ms": [], "fields_ms": [], "configure_ms": [], "pause_resume_ms": [], "wave_bind_ms": []}
    mem_samples = []
    try:
        init_fields, _, _ = cli(ctx.exe, bwork, benv, "inspect", "--app", app, "--fields",
                                "chart.data.source,chart.data.paused,chart.data.window,wave.source,wave.visible")
        live_source = init_fields["fields"]["chart.data.source"]["id"]
        wave1 = init_fields["fields"]["wave.source"]["id"]
        mem_samples.append({"at": "start", "hw_ws_mb": process_usage(root_pids)[0], "tree": tree_metrics(root_pids)["working_set_mb"]})
        for cycle in range(20):
            # Bind history chart to the alternate source and verify the public source id changed.
            res, ms, _ = cli(ctx.exe, bwork, benv, "call", "--app", app, "control.alt")
            groups["bind_ms"].append(ms)
            if not res.get("ok"):
                raise RuntimeError("control.alt failed: " + repr(res))
            f, ms, _ = cli(ctx.exe, bwork, benv, "inspect", "--app", app, "--fields", "chart.data.source,control.chart_source")
            groups["fields_ms"].append(ms)
            alt_id = f["fields"]["chart.data.source"]["id"]
            if alt_id == live_source or alt_id != f["fields"]["control.chart_source"]:
                raise RuntimeError("Alt bind did not switch chart source: " + repr(f))
            # Configure style and visibility (atomic public controller action).
            res, ms, _ = cli(ctx.exe, bwork, benv, "call", "--app", app, "chart.configure",
                             'colors={"A":"#ff8a80"}', 'visible=["A","B"]')
            groups["configure_ms"].append(ms)
            if not res.get("ok"):
                raise RuntimeError("chart.configure failed: " + repr(res))
            # Pause frozen observation, verify, then resume.
            res, ms, _ = cli(ctx.exe, bwork, benv, "call", "--app", app, "chart.pause", "enabled=true")
            if not res.get("ok"):
                raise RuntimeError("chart.pause failed: " + repr(res))
            fpaused, ms2, _ = cli(ctx.exe, bwork, benv, "inspect", "--app", app, "--fields", "chart.data.paused,chart.data.snapshot")
            groups["pause_resume_ms"].append(ms + ms2)
            if fpaused["fields"]["chart.data.paused"] is not True or not fpaused["fields"]["chart.data.snapshot"]:
                raise RuntimeError("Pause did not freeze snapshot: " + repr(fpaused))
            res, ms, _ = cli(ctx.exe, bwork, benv, "call", "--app", app, "chart.resume")
            if not res.get("ok"):
                raise RuntimeError("chart.resume failed: " + repr(res))
            # Follow latest with a tail, then switch Waveform binding to the second stream and back.
            res, ms, _ = cli(ctx.exe, bwork, benv, "call", "--app", app, "chart.follow", "tail=0.5")
            if not res.get("ok"):
                raise RuntimeError("chart.follow failed: " + repr(res))
            res, ms, _ = cli(ctx.exe, bwork, benv, "call", "--app", app, "control.switch_wave")
            groups["wave_bind_ms"].append(ms)
            if not res.get("ok"):
                raise RuntimeError("control.switch_wave failed: " + repr(res))
            fwave, ms2, _ = cli(ctx.exe, bwork, benv, "inspect", "--app", app, "--fields", "wave.source,wave.names,wave.window")
            groups["wave_bind_ms"].append(ms2)
            w2 = fwave["fields"]["wave.source"]["id"]
            if w2 == wave1 or fwave["fields"]["wave.names"] != ["X", "Y"]:
                raise RuntimeError("Waveform source did not switch: " + repr(fwave))
            res, ms, _ = cli(ctx.exe, bwork, benv, "call", "--app", app, "control.back_wave")
            groups["wave_bind_ms"].append(ms)
            if not res.get("ok"):
                raise RuntimeError("control.back_wave failed: " + repr(res))
            res, ms, _ = cli(ctx.exe, bwork, benv, "call", "--app", app, "control.live")
            groups["bind_ms"].append(ms)
            if not res.get("ok"):
                raise RuntimeError("control.live failed: " + repr(res))
            flive, ms2, _ = cli(ctx.exe, bwork, benv, "inspect", "--app", app, "--fields", "chart.data.source")
            groups["fields_ms"].append(ms2)
            if flive["fields"]["chart.data.source"]["id"] != live_source:
                raise RuntimeError("Live rebind did not restore chart source")
            if cycle == 9:
                mem_samples.append({"at": "middle", "hw_ws_mb": process_usage(root_pids)[0], "tree": tree_metrics(root_pids)["working_set_mb"]})
        cap, cap_ms, _ = cli(ctx.exe, bwork, benv, "capture", "--app", app, "--output", bwork / "binding-final.png")
        if not (bwork / "binding-final.png").is_file() or cap.get("capture", {}).get("stable") is not True:
            raise RuntimeError("Final binding capture failed")
        mem_samples.append({"at": "end", "hw_ws_mb": process_usage(root_pids)[0], "tree": tree_metrics(root_pids)["working_set_mb"]})
        for name, values in groups.items():
            ev.metric(suite, name, values, note="public CLI actions on one hidden app, 20 cycles")
        ev.metric(suite, "binding_final_capture_ms", [cap_ms])
        ev.metric(suite, "binding_start_ws_mb", [mem_samples[0]["hw_ws_mb"]], unit="MB", direction="lower", note="single sample")
        ev.metric(suite, "binding_end_ws_mb", [mem_samples[-1]["hw_ws_mb"]], unit="MB", direction="lower", note="single sample")
        ev.detail(suite, "binding", {"checks": "20 cycles: alt/live bind, configure, pause/freeze/resume, follow, wave switch/back, fields verified",
                                     "live_source": live_source, "mem_samples": mem_samples})
        stop_ms, release_ms, alive = stop_app(ctx.exe, bwork, benv, app, root_pids)
        if alive:
            raise RuntimeError("Binding app did not exit: " + repr(alive))
        ev.detail(suite, "binding", {**ev.results["suites"][suite]["details"].get("binding", {}),
                                     "stop_ms": stop_ms, "release_ms": release_ms, "alive_after_stop": alive})
    finally:
        try:
            if live_pids(root_pids):
                stop_app(ctx.exe, bwork, benv, app, root_pids)
        except Exception:
            pass


# --------------------------------------------------------------------------- SDK bench mode

def sdk_inspect_snapshot():
    import random
    import tracemalloc
    from corig.series import Series
    from runtime_ops import state as state_ops

    class FakeApp:
        def __init__(self, devices):
            self.devices = devices
            self._services = {}
            self._epoch = 0

    def make_series(n):
        rnd = random.Random(23)
        series = Series({f"ch{i}": "V" for i in range(1, 7)}, capacity=max(2, n))
        for k in range(n):
            series.append(k / 100.0, **{f"ch{i}": rnd.random() for i in range(1, 7)})
        return series

    out = {}
    for n in (1000, 1000000):
        series = make_series(n)
        app = FakeApp({"history": series})
        timings = {name: [] for name in ("raw_state_ms", "raw_dump_ms", "summary_ms", "summary_dump_ms", "fields_ms", "fields_dump_ms")}
        raw_bytes = summary_bytes = None
        raw_peak = summary_peak = None
        for repeat in range(3):
            t = time.perf_counter(); raw_state = series.state(); timings["raw_state_ms"].append((time.perf_counter() - t) * 1000)
            t = time.perf_counter(); raw_json = json.dumps(raw_state, ensure_ascii=True); timings["raw_dump_ms"].append((time.perf_counter() - t) * 1000)
            raw_bytes = len(raw_json)
            omitted = []
            t = time.perf_counter(); summary = state_ops.snapshot(app, {}, detail="summary", omitted=omitted); timings["summary_ms"].append((time.perf_counter() - t) * 1000)
            t = time.perf_counter(); summary_json = json.dumps(summary, ensure_ascii=True); timings["summary_dump_ms"].append((time.perf_counter() - t) * 1000)
            summary_bytes = len(json.dumps({"resources": summary}, ensure_ascii=True))
            t = time.perf_counter()
            fields = state_ops.snapshot(app, {}, detail="fields", fields=["history.clock", "history.units.ch1", "history.channels.ch1.0"])
            timings["fields_ms"].append((time.perf_counter() - t) * 1000)
            t = time.perf_counter(); json.dumps(fields, ensure_ascii=True); timings["fields_dump_ms"].append((time.perf_counter() - t) * 1000)
            if fields["history.channels.ch1.0"][0] != 0.0:
                raise RuntimeError("fields snapshot returned wrong first sample")
            if repeat == 0:
                tracemalloc.start(); json.dumps(series.state(), ensure_ascii=True); _, rp = tracemalloc.get_traced_memory(); tracemalloc.stop(); raw_peak = rp / 1048576
                tracemalloc.start(); state_ops.snapshot(app, {}, detail="summary"); json.dumps({"resources": summary}, ensure_ascii=True); _, sp = tracemalloc.get_traced_memory(); tracemalloc.stop(); summary_peak = sp / 1048576
        descriptor = summary["history"]["channels"]["ch1"]["$omitted"]
        out[str(n)] = {
            "n_per_channel": n, "channels": 6,
            "raw_json_bytes": raw_bytes, "raw_returned_points": sum(len(v) for v in raw_state["channels"].values()),
            "raw_dump_peak_mb": round(raw_peak, 4),
            "summary_json_bytes": summary_bytes, "summary_omitted_bytes": len(summary_json),
            "summary_peak_mb": round(summary_peak, 4),
            "summary_channel_length": descriptor["length"],
            "summary_channel_first": descriptor.get("first"), "summary_channel_last": descriptor.get("last"),
            "fields": fields,
            "timings": {k: [round(x, 4) for x in v] for k, v in timings.items()},
        }
    print(json.dumps(out, ensure_ascii=False))


def sdk_r5series():
    from corig.series import Series
    names = [f"ch{i}" for i in range(1, 7)]
    history = Series({name: "V" for name in names}, capacity=180000)
    t = time.perf_counter()
    for index in range(180000):
        stamp = index / 100.0
        values = {name: 2.5 + math.sin(index * 0.01 + offset) for offset, name in enumerate(names)}
        if index % 1000 == 0:
            values["ch6"] = None
        history.append(stamp, **values)
    append_ms = (time.perf_counter() - t) * 1000
    checks = []
    for name in names:
        if len(history.rows[name]) != 180000:
            raise RuntimeError("retention row count mismatch: " + name)
    if history.rows["ch1"][0][0] != 0.0 or history.rows["ch1"][-1][0] != 1799.99:
        raise RuntimeError("retention bounds mismatch")
    if len(history.samples("ch1", start=0.0, end=1799.99)) != 180000:
        raise RuntimeError("samples full window mismatch")
    t = time.perf_counter()
    many = history.selection(names, start=0.0, end=1799.99)
    stats = many.stats()
    cold_ms = (time.perf_counter() - t) * 1000
    for name in ("ch1", "ch6"):
        rows = history.rows[name]
        values = [value for _, value in rows.window(0.0, 1799.99) if value is not None]
        expected = (len(values), min(values), max(values), sum(values) / len(values))
        got = (stats[name]["count"], stats[name]["minimum"], stats[name]["maximum"], stats[name]["mean"])
        if got[0] != expected[0] or abs(got[1] - expected[1]) > 1e-12 or abs(got[2] - expected[2]) > 1e-12 or abs(got[3] - expected[3]) > 1e-9:
            raise RuntimeError(f"stats mismatch {name}: {got} vs {expected}")
    if stats["ch1"]["count"] != 180000 or stats["ch6"]["count"] != 179820:
        raise RuntimeError("stats counts mismatch")
    checks.append("cold_stats")
    t = time.perf_counter()
    for _ in range(20):
        for name in names:
            history.stats(name, start=0.0, end=1799.99)
    cached_ms = (time.perf_counter() - t) * 1000 / 20
    t = time.perf_counter()
    for _ in range(20):
        summary = history.state_summary()
    summary_ms = (time.perf_counter() - t) * 1000 / 20
    summary_bytes = len(json.dumps(summary))
    if summary_bytes >= 4096:
        raise RuntimeError("state_summary too large")
    for name in names:
        descriptor = summary["channels"][name]["$omitted"]
        if descriptor["length"] != 180000:
            raise RuntimeError("summary descriptor length mismatch")
    checks.append("summary")
    t = time.perf_counter()
    envelope = history.state(800)
    envelope_ms = (time.perf_counter() - t) * 1000
    envelope_points = sum(len(v) for v in envelope["channels"].values())
    if envelope_points <= 0 or envelope_points >= 180000 * 6:
        raise RuntimeError("state envelope is not an envelope")
    t = time.perf_counter()
    for _ in range(20):
        history.state(800)
    envelope_cached_ms = (time.perf_counter() - t) * 1000 / 20
    checks.append("envelope")
    t = time.perf_counter()
    for index in range(180000, 192000):
        history.append(index / 100.0, **{name: float(index % 17) for name in names})
    slide_ms = (time.perf_counter() - t) * 1000
    for name in names:
        if len(history.rows[name]) != 180000:
            raise RuntimeError("slide row count mismatch: " + name)
    if history.samples("ch1")[0][0] != 120.0 or history.samples("ch1")[-1][0] != 1919.99:
        raise RuntimeError("slide bounds mismatch")
    summary_after = history.state_summary()
    if summary_after["channels"]["ch1"]["$omitted"]["length"] != 180000:
        raise RuntimeError("summary after slide mismatch")
    checks.append("retention_slide")
    print(json.dumps({"ok": True, "scalars": {
        "append_180k_ms": round(append_ms, 3), "cold_stats_ms": round(cold_ms, 3),
        "cached_stats_ms": round(cached_ms, 4), "summary_ms": round(summary_ms, 4),
        "summary_bytes": summary_bytes, "envelope_ms": round(envelope_ms, 3),
        "envelope_cached_ms": round(envelope_cached_ms, 4), "envelope_points": envelope_points,
        "slide_12k_ms": round(slide_ms, 3),
    }, "checks": checks}, ensure_ascii=False))


def sdk_history_perf():
    from corig.series import Series
    names = [f"ch{i}" for i in range(14)]
    history = Series(names)

    def sample(i):
        history.append(i / 100, **{k: None if (i + j) % 10007 == 0 else 100 if (i + j) % 997 == 0 else math.sin(.02 * i + j)
                                    for j, k in enumerate(names)})

    t = time.perf_counter()
    for i in range(200000):
        sample(i)
    append_ms = (time.perf_counter() - t) * 1000
    checks = ["append"]
    report = {"append_ms": round(append_ms, 3), "append_s": round(append_ms / 1000, 3)}
    results = {}
    for label, tail in (("tail", 10), ("full", None)):
        times = []
        result = None
        for _ in range(100):
            i += 1
            sample(i)
            t = time.perf_counter()
            result = history.state(800, tail=tail)
            times.append((time.perf_counter() - t) * 1000)
            if len(result["channels"]) != 14:
                raise RuntimeError("history_perf channels mismatch")
            if history.state(800, tail=tail) is not result:
                raise RuntimeError("history_perf state cache identity lost")
        results[label] = result
        report[label + "_times_ms"] = [round(x, 4) for x in times]
        report[label + "_median_ms"] = round(statistics.median(times), 4)
        report[label + "_p95_ms"] = round(sorted(times)[94], 4)
        report[label + "_bytes"] = len(json.dumps(result))
        checks.append(label)
    if not any(v is None for _, v in results["full"]["channels"]["ch0"]):
        raise RuntimeError("history_perf missing gap")
    if max(v for _, v in results["full"]["channels"]["ch0"] if v is not None) != 100:
        raise RuntimeError("history_perf missing spike")
    # Random page reads over the retained window.
    times = []
    for start in range(0, 100 * 100, 100):
        t = time.perf_counter()
        page = history.read_state("channels.ch0", start, 100)
        times.append((time.perf_counter() - t) * 1000)
        if len(page["values"]) > 100:
            raise RuntimeError("read_state page exceeded limit")
    report["read_state_times_ms"] = [round(x, 4) for x in times]
    checks.append("read_state")
    report["ok"] = True
    report["checks"] = checks
    print(json.dumps(report, ensure_ascii=False))


def sdk_binding():
    from corig.series import Series
    from corig.resources.waveform import Waveform
    from corig.streams import SampleStream, Samples
    names = [f"ch{i}" for i in range(1, 7)]
    history = Series({name: "V" for name in names}, capacity=180000)
    for index in range(180000):
        stamp = index / 100.0
        values = {name: 2.5 + math.sin(index * 0.01 + offset) for offset, name in enumerate(names)}
        if index % 1000 == 0:
            values["ch6"] = None
        history.append(stamp, **values)
    view = history.view(name="perf", pixels=800, height=420)
    chart = view.device
    frame = chart.read()
    packet = chart.encode_history(chart.state())
    checks = []
    t = time.perf_counter()
    for _ in range(100):
        if chart.read() is not frame:
            raise RuntimeError("cached read lost frame identity")
    read_cached_ms = (time.perf_counter() - t) * 1000 / 100
    t = time.perf_counter()
    for _ in range(100):
        chart.encode_history(chart.state())
    encode_cached_ms = (time.perf_counter() - t) * 1000 / 100
    checks.append("cached_read_encode")
    t = time.perf_counter()
    for _ in range(100):
        chart.bind(history)
    same_bind_ms = (time.perf_counter() - t) * 1000 / 100
    checks.append("same_source_bind")
    t = time.perf_counter()
    for i in range(50):
        chart.configure(labels={"ch1": "voltage"}, colors={"ch1": "#ff8a80"}, visible=["ch1", "ch3"])
        chart.configure(labels={"ch1": None}, colors={"ch1": None}, visible=list(names))
    configure_ms = (time.perf_counter() - t) * 1000 / 100
    checks.append("configure")
    t = time.perf_counter()
    for _ in range(50):
        chart.pause(True)
        if chart.paused is not True:
            raise RuntimeError("pause did not freeze")
        chart.pause(False)
        if chart.paused is not False:
            raise RuntimeError("resume did not clear pause")
    pause_ms = (time.perf_counter() - t) * 1000 / 100
    checks.append("pause_resume")
    t = time.perf_counter()
    for _ in range(50):
        chart.follow(tail=30.0)
        chart.zoom(900.0, 910.0)
        chart.follow(tail=30.0)
    follow_ms = (time.perf_counter() - t) * 1000 / 150
    checks.append("follow_zoom")
    # Waveform source switching: old subscription released, latest data read from new stream.
    s1, s2 = SampleStream(2), SampleStream(2)
    wave = Waveform(s1, window=64, names=["X", "Y"], sample_rate_hz=100)
    wave.bind(s2)
    if s1.state()["subscribers"] != 0 or s2.state()["subscribers"] != 1:
        raise RuntimeError(f"waveform subscription handoff failed: {s1.state()} {s2.state()}")
    t = time.perf_counter()
    for _ in range(100):
        wave.bind(s1)
        wave.bind(s2)
    wave_switch_ms = (time.perf_counter() - t) * 1000 / 200
    if s1.state()["subscribers"] != 0 or s2.state()["subscribers"] != 1:
        raise RuntimeError("waveform subscriptions leaked after switching")
    s2.publish(Samples(100, 2, ((10.5, 20.5),)))
    if wave.state().get("latest") != [10.5, 20.5]:
        raise RuntimeError("waveform latest values wrong after switch: " + repr(wave.state()))
    checks.append("waveform_bind_handoff")
    wave.close()
    if s1.state()["subscribers"] != 0 or s2.state()["subscribers"] != 0:
        raise RuntimeError("waveform close left subscriptions")
    checks.append("waveform_close")
    print(json.dumps({"ok": True, "scalars": {
        "cached_read_ms": round(read_cached_ms, 5), "cached_encode_ms": round(encode_cached_ms, 5),
        "same_source_bind_ms": round(same_bind_ms, 5), "configure_ms": round(configure_ms, 4),
        "pause_resume_ms": round(pause_ms, 4), "follow_zoom_ms": round(follow_ms, 4),
        "wave_switch_bind_ms": round(wave_switch_ms, 4),
        "state_packet_bytes": len(packet.encode("utf8")),
    }, "checks": checks}, ensure_ascii=False))


def sdk_bench_main(kit, kind):
    kit = Path(kit).resolve()
    sdk = kit / "sdk"
    if not sdk.is_dir():
        raise ValueError(f"Missing candidate SDK: {sdk}")
    sys.path.insert(0, str(sdk))
    if kind == "inspect_snapshot":
        sdk_inspect_snapshot()
    elif kind == "r5series":
        sdk_r5series()
    elif kind == "history_perf":
        sdk_history_perf()
    elif kind == "binding":
        sdk_binding()
    else:
        raise ValueError("Unknown sdk-bench kind: " + kind)


# --------------------------------------------------------------------------- compare mode

def compare_runs(old_path, new_path, out_dir):
    old = json.loads(Path(old_path).read_text("utf8"))
    new = json.loads(Path(new_path).read_text("utf8"))
    out = Path(out_dir); out.mkdir(parents=True, exist_ok=True)
    rows = []
    suites = list(dict.fromkeys(list(old.get("suites", {})) + list(new.get("suites", {}))))
    for suite in suites:
        a_suite = old.get("suites", {}).get(suite, {})
        b_suite = new.get("suites", {}).get(suite, {})
        a_cases = a_suite.get("cases", {})
        b_cases = b_suite.get("cases", {})
        for name in list(dict.fromkeys(list(a_cases) + list(b_cases))):
            a = a_cases.get(name); b = b_cases.get(name)
            row = {"suite": suite, "metric": name, "verdict": "same"}
            if a is None:
                row.update({"verdict": "new", "new": b["stats"], "unit": b.get("unit"), "direction": b.get("direction")})
            elif b is None:
                row.update({"verdict": "missing", "old": a["stats"], "unit": a.get("unit"), "direction": a.get("direction")})
            else:
                am, bm = a["stats"]["median"], b["stats"]["median"]
                unit = b.get("unit", a.get("unit"))
                direction = b.get("direction", a.get("direction", "lower"))
                delta = bm - am
                pct = (delta / am * 100.0) if am else None
                ratio = (bm / am) if am else None
                row.update({
                    "unit": unit, "direction": direction,
                    "old": a["stats"], "new": b["stats"],
                    "delta": round(delta, 4), "pct": round(pct, 2) if pct is not None else None,
                    "ratio": round(ratio, 4) if ratio is not None else None,
                })
                # Classify changes with a modest dead band; sizes require exact equality.
                if unit == "bytes" or direction == "equal":
                    if am == bm:
                        row["verdict"] = "same"
                    else:
                        row["verdict"] = "changed"
                elif direction == "higher":
                    if ratio is not None and ratio <= 0.85:
                        row["verdict"] = "worse"
                    elif ratio is not None and ratio >= 1.15:
                        row["verdict"] = "better"
                    elif ratio is not None and ratio <= 0.92:
                        row["verdict"] = "lower"
                else:
                    if ratio is not None and ratio >= 1.15:
                        row["verdict"] = "worse"
                    elif ratio is not None and ratio <= 0.85:
                        row["verdict"] = "better"
                    elif ratio is not None and ratio >= 1.08:
                        row["verdict"] = "higher"
                if a["stats"]["n"] == 1 or b["stats"]["n"] == 1:
                    row["single_sample"] = True
            rows.append(row)
    result = {
        "old": {"label": old.get("label"), "metadata": old.get("metadata")},
        "new": {"label": new.get("label"), "metadata": new.get("metadata")},
        "rows": rows,
    }
    (out / "comparison.json").write_text(json.dumps(result, ensure_ascii=False, indent=2), "utf8")
    lines = ["# Performance comparison", "",
             f"- Old: {old.get('label')} ({old.get('metadata', {}).get('exe_sha256', '')[:16]}...)",
             f"- New: {new.get('label')} ({new.get('metadata', {}).get('exe_sha256', '')[:16]}...)",
             f"- Old started: {old.get('metadata', {}).get('started')}",
             f"- New started: {new.get('metadata', {}).get('started')}", ""]
    flagged = [r for r in rows if r["verdict"] in ("worse", "changed", "new", "missing")]
    lines += [f"Flagged rows: {len(flagged)} of {len(rows)}", ""]
    for suite in suites:
        subset = [r for r in rows if r["suite"] == suite]
        if not subset:
            continue
        lines += [f"## {suite}", "",
                  "| metric | unit | old n | old median | new n | new median | delta | delta % | verdict |",
                  "|---|---|---:|---:|---:|---:|---:|---:|---|"]
        for r in subset:
            if "old" in r and "new" in r:
                lines.append(f"| {r['metric']} | {r.get('unit') or ''} | {r['old']['n']} | {r['old']['median']} | "
                             f"{r['new']['n']} | {r['new']['median']} | {r['delta']} | {r['pct'] if r['pct'] is not None else '-'} | {r['verdict']} |")
            elif "new" in r:
                lines.append(f"| {r['metric']} | {r.get('unit') or ''} | - | - | {r['new']['n']} | {r['new']['median']} | - | - | new |")
            else:
                lines.append(f"| {r['metric']} | {r.get('unit') or ''} | {r['old']['n']} | {r['old']['median']} | - | - | - | - | missing |")
        lines.append("")
    (out / "comparison.md").write_text("\n".join(lines), "utf8")
    print(f"Wrote {out / 'comparison.md'} ({len(rows)} rows, {len(flagged)} flagged)")


# --------------------------------------------------------------------------- main

SUITES = {
    "startup": suite_startup, "cli": suite_cli, "inspect_big": suite_inspect_big,
    "capture": suite_capture, "traversal": suite_traversal, "plot": suite_plot,
    "history": suite_history, "longrun": suite_longrun,
}


def run_suites(args):
    kit = Path(args.kit).resolve()
    evidence = Evidence(args.out, kit, args.label)
    ctx = Context(kit, evidence, args.longrun_seconds)
    selected = [name.strip() for name in args.suites.split(",") if name.strip()] if args.suites else list(SUITES)
    unknown = [name for name in selected if name not in SUITES]
    if unknown:
        raise ValueError("Unknown suites: " + ", ".join(unknown))
    failures = []
    try:
        for name in selected:
            evidence.begin(name)
            try:
                SUITES[name](ctx)
                evidence.end(name, "passed")
            except Exception as error:
                evidence.end(name, "failed", f"{type(error).__name__}: {error}")
                traceback.print_exc()
                failures.append(name)
                if args.fail_fast:
                    break
    finally:
        evidence.results["duration_seconds"] = round(time.perf_counter() - evidence.started, 3)
        evidence.save()
        ctx.scratch.cleanup()
    print(f"Evidence: {evidence.out / 'results.json'}", flush=True)
    if failures:
        print("Failed suites: " + ", ".join(failures), file=sys.stderr, flush=True)
        return 1
    return 0


def main():
    parser = argparse.ArgumentParser(description="Deterministic CoRig performance measurements for R11.")
    sub = parser.add_subparsers(dest="command", required=True)
    run = sub.add_parser("run", help="Run deterministic measurements against one kit")
    run.add_argument("--kit", default=str(ROOT / "dist" / "CoRig"))
    run.add_argument("--label", required=True)
    run.add_argument("--out", required=True)
    run.add_argument("--suites", default="", help="Comma-separated subset: " + ",".join(SUITES))
    run.add_argument("--longrun-seconds", type=float, default=120.0)
    run.add_argument("--fail-fast", action="store_true")
    bench = sub.add_parser("sdk-bench", help="Internal in-process candidate SDK measurements")
    bench.add_argument("--kit", required=True)
    bench.add_argument("--kind", required=True)
    comp = sub.add_parser("compare", help="Compare two results.json files")
    comp.add_argument("--old", required=True)
    comp.add_argument("--new", required=True)
    comp.add_argument("--out-dir", required=True)
    args = parser.parse_args()
    if args.command == "run":
        return run_suites(args)
    if args.command == "sdk-bench":
        sdk_bench_main(args.kit, args.kind)
        return 0
    if args.command == "compare":
        compare_runs(args.old, args.new, args.out_dir)
        return 0
    return 1


if __name__ == "__main__":
    sys.exit(main())
