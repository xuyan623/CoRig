"""Own the current surface and fence events from superseded views."""
import os
import time
from .desktop_surface import DesktopSurface
from . import lifecycle


class Surfaces:
    def __init__(self, executable, requests, read_host, metrics, page_errors):
        self.executable = executable
        self.requests = requests
        self.read_host = read_host
        self.metrics = metrics
        self.page_errors = page_errors
        self.active = None
        self.generation = 0
        self.endpoint = None
        self.pending = None
        self.resume_until = None
        self.restore_error = None

    def suspend(self):
        """Retire the dead sender now. Only its pre-issued successor can reconnect."""
        previous, self.active = self.active, None
        lifecycle.surface_pid = 0
        self.pending = None
        self.resume_until = time.monotonic()
        if hasattr(previous, "resume") and previous.peer.socket.close_code != 1000:
            grant, hz = previous.resume
            origin = previous.peer.socket.request.headers["Origin"]
            if self.endpoint.activate(grant, origin, self.resume_until + 4, replace=True, owner=previous.peer.owner):
                self.resume_until += 4
                self.pending = (grant["generation"], self.generation, hz)
        previous.close()

    def recover_if_due(self, mount):
        if self.resume_until is None or time.monotonic() < self.resume_until:
            return
        self.resume_until = self.pending = None
        try:
            mount()
        except Exception as exc:
            # No busy retry: keep status/list, stop and manual desktop recovery reachable.
            self.restore_error = f"{type(exc).__name__}: {exc}"

    def grant(self, instance, origin, view, hz):
        if self.resume_until is not None:
            raise ValueError("Previous browser view is reconnecting")
        from .view_transport import ViewEndpoint
        if not isinstance(hz, int) or not 1 <= hz <= 1000:
            raise ValueError("Display rate must be 1..1000 Hz")
        if not self.endpoint:
            self.endpoint = ViewEndpoint(instance, self.connect)
        grant = self.endpoint.issue(origin, view)
        self.pending = (grant["generation"], self.generation, hz)
        return grant

    def connect(self, peer):
        from .browser_surface import BrowserSurface
        BrowserSurface(peer, self.requests, self.generation + 1).listen()

    def claim(self, view):
        if (not self.pending or self.pending[:2] != (view.peer.generation, self.generation)
                or (self.resume_until is not None and time.monotonic() >= self.resume_until)
                or view.closed.is_set() or view.generation != self.generation + 1):
            view.close()
            raise ValueError("View grant expired")
        return self.pending[2]

    def desktop(self):
        generation = self.generation + 1

        def read(source, replies):
            self.read_host(self.requests, replies, self.page_errors, self.metrics, source, generation)

        return DesktopSurface(self.executable, os.getenv("CORIG_HIDDEN") == "1", read)

    def commit(self, previous, notify):
        view = self.active
        self.generation += 1
        self.pending = None
        self.resume_until = self.restore_error = None
        lifecycle.surface_pid = view.process.pid if isinstance(view, DesktopSurface) else 0
        if previous:
            if notify:
                previous.finished("desktop")
            elif hasattr(previous, "peer") and hasattr(view, "peer") and previous.peer.view != view.peer.view:
                previous.finished("transferred")
            previous.close()
        self.metrics.clear()
        self.page_errors.clear()

    def write(self, data):
        self.active.write(data)

    def close(self):
        if self.active:
            self.active.close()
        if self.endpoint:
            self.endpoint.close()
