"""Exercise the 15 s sidebar fallback with real HWNDs owned by a disposable installation."""
import json
import subprocess
import time

import win32con
import win32gui as gui
import win32process

import evidence
from dsh_discovery import install_test_kit


def wait_until(predicate, seconds, label):
    deadline = time.monotonic() + seconds
    while time.monotonic() < deadline:
        if predicate():
            return
        time.sleep(.05)
    raise TimeoutError(label)


def main():
    tmp = evidence.workspace()
    target, _, env, _ = install_test_kit(tmp)
    project = tmp / "fallback"
    project.mkdir()
    (project / "main.py").write_text(
        'from corig import App, ui\napp = App("CoRig fallback test")\n'
        'app.show(ui.text("Probe", name="probe"))\napp.run()\n', "utf8")

    def cli(*args):
        return json.loads(subprocess.check_output([target / "corig.exe", *args], env=env, cwd=project, timeout=40))

    def staged(*args):
        info = cli("run", "--managed", "--sidebar", *args, project)
        hwnd = info["hwnd"]
        assert hwnd and win32process.GetWindowThreadProcessId(hwnd)[1] == info["host"]
        assert not info["visible"] and not gui.IsWindowVisible(hwnd) and not info["shows"]
        return info

    assert not cli("list")
    try:
        # Start hidden first so that both deferred-show deadlines have elapsed at verification.
        hidden = staged("--hidden")
        start = time.monotonic()
        worker = staged()
        staged_at = time.monotonic()
        hwnd = worker["hwnd"]
        assert hidden["pid"] != worker["pid"]
        assert not cli("desktop", "--focus", "--app", worker["app"])["focused"]
        assert not gui.IsWindowVisible(hwnd)
        cli("ui", "set", "probe", "preserved", "--app", worker["app"])
        wait_until(lambda: gui.IsWindowVisible(hwnd), 22, "no fallback window")
        shown = time.monotonic()
        assert shown - start >= 14.9, "shown before the fallback delay"
        current = cli("status", "--app", worker["app"])
        assert all(current[k] == worker[k] for k in ("hwnd", "pid", "host", "generation"))
        assert current["visible"] and current["shows"] == 1 and current["surface"] == "desktop"
        assert cli("inspect", "--app", worker["app"], "--full")["resources"]["probe"]["value"] == "preserved"
        assert not cli("desktop", "--focus", "--app", hidden["app"])["focused"]
        protected = cli("status", "--app", hidden["app"])
        assert not protected["shows"] and not gui.IsWindowVisible(hidden["hwnd"])
        print("PASS: timeout reveals only the non-hidden desktop, without replacing its worker or control")
        # Operate only on the verified test HWND. Do not force foreground rights or send input.
        assert win32process.GetWindowThreadProcessId(hwnd)[1] == worker["host"]
        gui.ShowWindow(hwnd, win32con.SW_MINIMIZE)
        wait_until(lambda: gui.IsIconic(hwnd), 3, "test desktop did not minimize")
        receipt = cli("desktop", "--focus", "--app", worker["app"])
        wait_until(lambda: not gui.IsIconic(hwnd), 3, "test desktop was not restored")
        foreground = gui.GetForegroundWindow() == hwnd
        result = dict(pid=worker["pid"], host=worker["host"], hwnd=hwnd, hiddenShows=protected["shows"],
                      shows=current["shows"], afterReadySeconds=round(shown-staged_at, 3), preserved=True,
                      restored=True, focused=receipt["focused"], foreground=foreground)
        (tmp / "window.json").write_text(json.dumps(result), "ascii")
        assert receipt["focused"] and foreground, result
        print("PASS: minimized desktop restored and Win32 foreground HWND matches the selected application")
    finally:
        for row in cli("list"):
            cli("stop", "--app", row["app"])
        wait_until(lambda: not cli("list"), 8, "test worker did not stop")


if __name__ == "__main__":
    main()
