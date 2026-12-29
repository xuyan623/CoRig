"""Verify real CLI/worker/WebView2 continuity, in a hidden disposable application."""
from beta10_b12_layout import cli, controls, scope_source, stop, tree


def signal_hidden_surface(status, *, crash):
    """Signal only the tested hidden window after checking its exact image and HWND owner."""
    import ctypes as ct
    from ctypes import wintypes as w
    from pathlib import Path
    from beta10_b12_layout import EXE, ROOT
    kernel = ct.WinDLL("kernel32", use_last_error=True)
    kernel.OpenProcess.restype = w.HANDLE
    assert EXE.resolve().is_relative_to((ROOT / "build/verification").resolve())
    assert status["hwnd"] and not status["visible"] and not status["shows"]
    handle = w.HANDLE(kernel.OpenProcess(0x1001 if crash else 0x1000, False, status["host"]))
    assert handle.value
    try:
        path = ct.create_unicode_buffer(32768)
        size = w.DWORD(len(path))
        assert kernel.QueryFullProcessImageNameW(handle, 0, path, ct.byref(size))
        assert Path(path.value).resolve() == EXE.resolve()
        pid = w.DWORD()
        assert ct.windll.user32.GetWindowThreadProcessId(status["hwnd"], ct.byref(pid))
        assert pid.value == status["host"] and pid.value != status["pid"]
        if crash:
            if not kernel.TerminateProcess(handle, 17):
                raise ct.WinError(ct.get_last_error())
        elif not ct.windll.user32.PostMessageW(w.HWND(status["hwnd"]), 0x0010, 0, 0):
            raise ct.WinError()
    finally:
        kernel.CloseHandle(handle)


def guarded_exit(managed):
    from pathlib import Path
    import time
    from beta10_b12_layout import write_project

    source = (Path(__file__).parent / "fixtures/dsh_exit/main.py").read_text("utf8")
    project = write_project("guard_managed" if managed else "guard_classic", source)
    _, initial, _, _ = cli("run", "--hidden", *(["--managed"] if managed else []), project)
    app = initial["app"]
    log = project / "events.log"
    try:
        code, _, _, error = cli("stop", "--app", app, ok=False)
        assert code and "refused to stop" in error, error
        signal_hidden_surface(initial, crash=False)
        deadline = time.monotonic()+5
        while log.read_text().count("refuse") < 2 and time.monotonic() < deadline:
            time.sleep(.05)
        assert log.read_text().count("refuse") == 2
        cli("ui", "set", "ch1_name", "afterRefusal", "--app", app)
        assert controls(tree(app,"800x500"))["ch1_name"]["value"] == "afterRefusal"
        _, current, _, _ = cli("status", "--app", app)
        assert initial["hwnd"] == current["hwnd"] and initial["pid"] == current["pid"]
        (project/"allow").touch()
        signal_hidden_surface(current, crash=False)
        deadline = time.monotonic()+8
        while time.monotonic() < deadline and any(row["app"] == app for row in cli("list")[1]):
            time.sleep(.05)
        assert [line.split()[1] for line in log.read_text().splitlines()] == [
            "start", "refuse", "refuse", "allow", "cleanup"]
        assert not any(row["app"] == app for row in cli("list")[1])
        print("PASS: guarded CLI and WM_CLOSE, one cleanup; managed =",managed)
    finally:
        (project/"allow").touch()
        stop(app)


def failed_recovery():
    """Make the real replacement host lack a required profile; verify recovery without another worker."""
    from beta10_b12_layout import write_project
    import time
    source = """import os, time, threading
from pathlib import Path
from corig import App, ui
app = App("Recovery probe")
app.show(ui.text("State", name="message", value="unchanged"))
folder = Path(__file__).parent
def profile():
    while not (folder / "suspend").exists():
        time.sleep(.05)
    saved = os.environ.pop("CORIG_PROFILE")
    (folder / "suspended").touch()
    while not (folder / "resume").exists():
        time.sleep(.05)
    os.environ["CORIG_PROFILE"] = saved
    (folder / "resumed").touch()
threading.Thread(target=profile, daemon=True).start()
app.run()
"""
    project = write_project("restore_failure", source)
    _, initial, _, _ = cli("run", "--hidden", "--managed", project)
    app = initial["app"]
    def change(action, result):
        (project / action).touch()
        deadline = time.monotonic()+5
        while not (project / result).exists() and time.monotonic()<deadline:
            time.sleep(.05)
        assert (project / result).exists()
    try:
        change("suspend", "suspended")
        signal_hidden_surface(initial, crash=True)
        deadline = time.monotonic()+8
        while time.monotonic()<deadline:
            state = cli("status", "--app", app)[1]
            if state["surface"] == "unavailable":
                break
        assert "profile is required" in state["restore_error"], state
        assert state["pid"] == initial["pid"] and not state["host"] and not state["visible"]
        assert any(row["app"] == app and row["surface"] == "unavailable" for row in cli("list")[1])
        change("resume", "resumed")
        after = cli("desktop", "--app", app)[1]
        assert after["surface"] == "desktop" and after["pid"] == initial["pid"] and after["generation"] == 2
        assert controls(tree(app, "800x500"))["message"]["value"] == "unchanged"
        print("PASS: failed recovery remains discoverable, manual retry preserves worker and state")
    finally:
        stop(app)


def main():
    _, before, _, _ = cli("run", "--hidden", "--managed", str(scope_source()), timeout=40)
    app = before["app"]
    try:
        assert before["managed"] and before["generation"] == 1
        cli("ui", "set", "ch1_name", "preserved", "--app", app)
        _, after, _, _ = cli("desktop", "--app", app)
        assert after["app"] == app and before["pid"] == after["pid"]
        assert before["host"] != after["host"] and after["generation"] == 2
        assert after["host_running"] and not after["visible"] and not after["activations"]
        assert controls(tree(app, "1280x720"))["ch1_name"]["value"] == "preserved"
        signal_hidden_surface(after, crash=True)
        _, restored, _, _ = cli("status", "--app", app)
        assert restored["pid"] == before["pid"] and restored["generation"] == 3, restored
        assert not restored["visible"] and not restored["activations"]
        assert controls(tree(app, "1280x720"))["ch1_name"]["value"] == "preserved"
        print("PASS: preserved worker, resource state, new WebView2 host", before["pid"], before["host"], after["host"])
    finally:
        stop(app)
    failed_recovery()
    for managed in (False, True):
        guarded_exit(managed)


if __name__ == "__main__":
    main()
