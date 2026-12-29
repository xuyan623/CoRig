"""A replaceable WebView2 process, launched by the instance, never its owner."""
import _winapi
from contextlib import ExitStack
import os
from queue import Empty, Queue
import subprocess
from threading import Thread


class DesktopSurface:
    def __init__(self, executable, hidden, read):
        if not os.environ.get("CORIG_PROFILE"):
            raise ValueError("A scoped WebView2 profile is required")
        # The host needs SYNCHRONIZE for parent death and PROCESS_DUP_HANDLE
        # for its existing read-only WebView2 display mappings. No PID lookup.
        current = _winapi.GetCurrentProcess()
        handle = _winapi.DuplicateHandle(current, current, current, 0x100000 | 0x0040, True, 0)
        try:
            startup = subprocess.STARTUPINFO(lpAttributeList={"handle_list": [handle]})
            self.process = subprocess.Popen(
                [executable, "--surface", "hidden" if hidden else "desktop", str(handle)],
                stdin=subprocess.PIPE, stdout=subprocess.PIPE, startupinfo=startup,
                creationflags=subprocess.CREATE_NO_WINDOW, close_fds=True)
        finally:
            _winapi.CloseHandle(handle)
        self.replies = Queue()
        self.resources = ExitStack()
        self.reader = Thread(target=read, args=(self.process.stdout, self.replies),
                             daemon=True, name="desktop-replies")
        self.reader.start()

    def write(self, data):
        self.process.stdin.write(data)
        self.process.stdin.flush()

    def exchange(self, message, expected):
        self.write((message + "\n").encode())
        try:
            result = self.replies.get(timeout=8)
        except Empty as exc:
            raise TimeoutError("Desktop timeout during " + expected) from exc
        if isinstance(result, bytes) and expected == "png":
            return result
        if isinstance(result, str) and result.partition(" ")[0] == expected:
            return result
        if isinstance(result, str) and result.startswith("error "):
            raise RuntimeError(result)
        raise ConnectionError("Desktop disconnected or out of sync during " + expected)

    def close(self):
        try:
            self.resources.close()
        finally:
            if self.process.poll() is None:
                try:
                    self.write(b"detach\n")
                    self.process.wait(timeout=3)
                except (OSError, subprocess.TimeoutExpired):
                    # This is only the view we spawned, not the application worker.
                    self.process.kill()
                    self.process.wait(timeout=3)
            self.reader.join(timeout=2)
            self.process.stdin.close()
            self.process.stdout.close()
