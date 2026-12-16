"""Bounded read-only HTTP JSON sampling, independent of the UI and device command path."""
from http.client import HTTPConnection, HTTPException
import json
import os
from threading import Event, Thread
from time import monotonic


class Snapshot:
    """Single-producer mailbox. Replacing the mailbox isolates late replies after reconnect."""
    def __init__(self, host, port, path, interval=.1, timeout=.45):
        if os.getenv("CORIG_PREVIEW")=="1":
            raise PermissionError("HTTP unavailable in preview")
        if not path.startswith("/") or interval <= 0 or timeout <= 0:
            raise ValueError("Invalid snapshot settings")
        self.latest = None
        self.stop = Event()
        self.thread = Thread(target=self._poll, args=(host, port, path, interval, timeout), daemon=True)
        self.thread.start()

    def _poll(self, host, port, path, interval, timeout):
        """Ignore redirects and proxies. Keep only the most recent complete object or error."""
        while not self.stop.is_set():
            conn = HTTPConnection(host, port, timeout=timeout)
            start = monotonic()
            try:
                conn.request("GET", path, headers={"Accept":"application/json", "Connection":"close"})
                with conn.getresponse() as response:
                    if response.status != 200:
                        raise ValueError(f"HTTP {response.status}")
                    block = response.read(1048577)
                    if len(block)>1048576:
                        raise ValueError("Snapshot exceeds 1 MiB")
                    data = json.loads(block)
                    if not isinstance(data, dict):
                        raise ValueError("Expected JSON object")
                self.latest = (start, data, "")
            except (OSError, ValueError, HTTPException, RecursionError) as error:
                self.latest = (start, None, str(error))
            finally:
                conn.close()
            self.stop.wait(max(.5,interval) if self.latest[2] else interval)

    def close(self):
        """Stop retries without blocking the UI on an outstanding network timeout."""
        self.stop.set()
