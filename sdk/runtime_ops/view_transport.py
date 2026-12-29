"""Loopback-only view transport. The runtime thread owns all application decisions."""
import json
import logging
import secrets
import struct
from threading import Event, Lock, Thread
import time
from urllib.parse import urlsplit

from websockets.exceptions import ConnectionClosed
from websockets.sync.server import serve


HEADER = struct.Struct("<IIIIdd")  # stream, revision, channels, bytes, sample and publish time (ms)
LOG = logging.getLogger("corig.views")


def local_origin(origin):
    parsed = urlsplit(origin)
    if (parsed.scheme != "http" or parsed.hostname not in ("127.0.0.1", "localhost", "::1")
            or not parsed.port or origin != f"http://{parsed.netloc}" or parsed.username is not None):
        raise ValueError("Expected a loopback Web origin with an explicit port")
    return origin


class ViewEndpoint:
    """Issue single-use, origin-bound grants over an already authorized local channel."""

    def __init__(self, instance, on_connect):
        self.instance = instance
        self.on_connect = on_connect
        self.lock = Lock()
        self.grants = {}
        self.peers = set()
        self.owners = set()
        self.closed = False
        self.generation = 0
        self.server = serve(self._accept, "127.0.0.1", 0, compression=None, open_timeout=4,
                            close_timeout=1, max_size=4 * 1024 * 1024, max_queue=8, logger=LOG)
        self.port = self.server.socket.getsockname()[1]
        self.thread = Thread(target=self.server.serve_forever, daemon=True, name="view-listener")
        self.thread.start()

    def reserve(self, view):
        """Mint a capability without making it usable on the socket yet."""
        if not isinstance(view, str) or not 0 < len(view) <= 128:
            raise ValueError("Invalid view identity")
        with self.lock:
            if self.closed:
                raise RuntimeError("Instance is stopping")
            self.generation += 1
            return dict(instance=self.instance, view=view, generation=self.generation,
                        ticket=secrets.token_urlsafe(32), port=self.port)

    def activate(self, grant, origin, deadline, *, replace=False, owner=None):
        with self.lock:
            if self.closed:
                raise RuntimeError("Instance is stopping")
            now = time.monotonic()
            view = grant["view"]
            if replace:
                self.grants.clear()
            self.grants = {key: g for key, g in self.grants.items() if g[0] > now and g[2] != view}
            if len(self.grants) >= 8:
                raise RuntimeError("Too many pending view requests")
            if owner is not None and owner not in self.owners:
                return False
            self.grants[grant["ticket"]] = (deadline, local_origin(origin), view, grant["generation"], owner)
            return True

    def issue(self, origin, view):
        grant = self.reserve(view)
        self.activate(grant, origin, time.monotonic() + 15)
        return grant

    def _watch_host(self, socket, ticket):
        """A Host owns one view, not the worker. No commands are accepted on this socket."""
        try:
            socket.send(json.dumps({"ticket": ticket}))
            while True:
                try:
                    socket.recv(timeout=15)
                    return
                except TimeoutError:
                    # Reap a grant abandoned before mounting or after a missed reconnect.
                    with self.lock:
                        if not any(p.owner is socket for p in self.peers) and not any(
                                g[4] is socket and g[0] > time.monotonic() for g in self.grants.values()):
                            return
        finally:
            with self.lock:
                self.owners.discard(socket)
                self.grants = {key: g for key, g in self.grants.items() if g[4] is not socket}
                affected = [p for p in self.peers if p.owner is socket]
            for peer in affected:
                peer.close()

    def _accept(self, socket):
        try:
            request = socket.request
            binding = request.path == "/owner"
            if request.path not in ("/view", "/owner") or request.headers.get_all("Host") != [f"127.0.0.1:{self.port}"]:
                return
            if binding and request.headers.get_all("Origin"):
                return
            hello = json.loads(socket.recv(timeout=4))
            if not isinstance(hello, dict) or not isinstance(hello.get("ticket"), str):
                return
            with self.lock:
                grant = self.grants.pop(hello["ticket"], None)
                if not grant or self.closed:
                    return
                deadline, origin, view, generation, owner = grant
                if (deadline <= time.monotonic() or (not binding and request.headers.get_all("Origin") != [origin])
                        or hello.get("instance") != self.instance or hello.get("view") != view
                        or hello.get("generation") != generation):
                    return
                if binding:
                    if owner is not None:
                        return
                    # Replace the CLI credential. The page never receives a Host credential.
                    ticket = secrets.token_urlsafe(32)
                    self.grants[ticket] = (deadline, origin, view, generation, socket)
                    self.owners.add(socket)
                else:
                    peer = Peer(socket, view, generation, owner)
                    self.peers.add(peer)
            if binding:
                return self._watch_host(socket, ticket)
            try:
                self.on_connect(peer)
            finally:
                with self.lock:
                    self.peers.discard(peer)
        except (ConnectionClosed, TimeoutError, ValueError, TypeError):
            return

    def close(self):
        with self.lock:
            self.closed = True
            self.grants.clear()
            peers = tuple(self.peers)
            owners = tuple(self.owners)
        self.server.shutdown()
        self.thread.join()
        for owner in owners:
            owner.close()
        for peer in peers:
            peer.close()


class Peer:
    def __init__(self, socket, view, generation, owner=None):
        self.owner = owner
        self.socket = socket
        self.view = view
        self.generation = generation
        self.visible = Event()
        self.visible.set()

    def send(self, kind, **data):
        self.socket.send(json.dumps(dict(type=kind, **data), ensure_ascii=False, allow_nan=False))

    def close(self):
        self.visible.clear()
        self.socket.close()


class SnapshotStream:
    """Pull only when a consumer has credit. The source already holds the newest window."""

    def __init__(self, peer, index, capacity, source, hz=60):
        if not 0 < hz <= 1000:
            raise ValueError("Display rate must be in (0, 1000] Hz")
        self.peer, self.index, self.capacity, self.source = peer, index, capacity, source
        self.period = 1 / hz
        self.previous = None
        self.version = 0
        self.inflight = None
        self.error = ""
        self.lock = Lock()
        self.stop = Event()
        self.thread = Thread(target=self.run, daemon=True, name=f"snapshot-{index}")

    def acknowledge(self, version):
        with self.lock:
            if self.inflight != version or version is None:
                raise ValueError("Unexpected stream acknowledgement")
            self.inflight = None

    def refresh(self):
        with self.lock:
            self.previous = None

    def publish(self):
        # Never wait on the network from the application thread.
        with self.lock:
            if self.inflight is not None or not self.peer.visible.is_set():
                return
            update = self.source(self.previous)
            if update is None:
                return
            key, channels, payload, stamp = update
            if len(payload) > self.capacity:
                raise ValueError("Display buffer capacity exceeded")
            self.version = self.version % 0xffffffff + 1
            header = HEADER.pack(self.index, self.version, channels, len(payload), stamp, time.time_ns()/1e6)
            self.inflight, self.previous = self.version, key
        self.peer.socket.send(header + payload)
        self.error = ""

    def run(self):
        while not self.stop.is_set():
            start = time.monotonic()
            try:
                self.publish()
            except ConnectionClosed:
                return
            except Exception as exc:
                self.error = str(exc)
                self.stop.wait(.25)
            time.sleep(max(0, self.period - (time.monotonic() - start)))

    def close(self):
        self.stop.set()
        if self.thread.is_alive():
            self.thread.join(timeout=1.5)
