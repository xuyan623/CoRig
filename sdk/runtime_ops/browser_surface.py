"""Bound an authenticated browser peer to one generation of a running dashboard."""
from contextlib import ExitStack
import json
from concurrent.futures import Future
from threading import Event, Lock
from urllib.parse import parse_qsl

from websockets.exceptions import ConnectionClosed
from .view_transport import SnapshotStream


class BrowserSurface:
    def __init__(self, peer, queue, generation):
        self.peer = peer
        self.requests = queue
        self.generation = generation
        self.resources = ExitStack()
        self.streams = {}
        self.lock = Lock()
        self.attached = Event()
        self.closed = Event()
        self.sequence = 0
        self.waiting = None
        self.metrics = {}
        self.errors = {}

    def listen(self):
        try:
            self.peer.send("connected")
            if self.peer.socket.recv(timeout=6) != "ready":
                return
            self.post("mount_browser", surface=self)
            for raw in self.peer.socket:
                if not isinstance(raw, str):
                    break
                message = json.loads(raw)
                kind = message.get("type")
                if kind == "reply":
                    with self.lock:
                        if self.waiting is not None and self.waiting[0] == message["sequence"]:
                            self.waiting[2].set_result(message["response"])
                            self.waiting = None
                elif kind == "draw":
                    index = message["id"]
                    self.streams[index].acknowledge(message["version"])
                    if "metrics" in message:
                        self.metrics[f"dashboard.{index}"] = message["metrics"]
                elif kind == "visible":
                    if message["value"]:
                        for stream in self.streams.values():
                            stream.refresh()
                        self.peer.visible.set()
                        self.post("refresh_view")
                    else:
                        with self.lock:
                            self.peer.visible.clear()
                            if self.waiting and self.waiting[1] == "painted":
                                self.waiting[2].set_result("deferred")
                                self.waiting = None
                        self.post("release_view")
                elif kind in ("close", "desktop", "stop") and self.attached.is_set():
                    self.post("tab_close" if kind == "close" else kind, finish=True)
                elif kind == "action" and self.attached.is_set() and self.peer.visible.is_set():
                    name, _, query = message["value"].partition("?")
                    params = dict(parse_qsl(query, keep_blank_values=True, max_num_fields=512))
                    if name == "_display_error":
                        self.errors[params.get("id", "")] = params.get("message", "")
                    elif not name.startswith("_") or name in ("_appearance", "_language", "_preferences"):
                        self.post("call", name=name, params=params)
                else:
                    break
        except (ConnectionClosed, TimeoutError, KeyError, ValueError, TypeError, AttributeError):
            pass
        finally:
            self.peer.visible.clear()
            self.closed.set()
            with self.lock:
                if self.waiting:
                    self.waiting[2].set_exception(ConnectionError("Browser disconnected"))
                    self.waiting = None
            if self.attached.is_set():
                self.post("surface_lost")

    def post(self, op, **fields):
        self.requests.put((None, dict(op=op, sender=self, generation=self.generation, **fields)))

    def start(self, app, displays, rate, resume):
        self.resume = (resume, rate)
        for index, (capacity, source) in getattr(app.view, "streams", {}).get("dashboard", {}).items():
            stream = SnapshotStream(self.peer, int(index), capacity, source, rate)
            self.streams[int(index)] = displays[f"dashboard.{index}"] = stream
            self.resources.callback(stream.close)
            stream.thread.start()
        self.attached.set()
        self.peer.send("mounted", generation=self.generation, resume=resume)

    def write(self, data):
        if data.startswith(b"title "):
            try:
                self.peer.send("title", value=data[6:].decode().strip())
            except ConnectionClosed:
                if not self.attached.is_set():
                    raise
        else:
            raise ValueError("Operation requires a desktop view")

    def exchange(self, message, expected):
        if message == "state":
            return f"state 0 {int(self.peer.visible.is_set())} 0 0 0"
        if not message.startswith(("frame ", "palette ")):
            raise ValueError("This operation requires a native desktop view")
        with self.lock:
            if not self.peer.visible.is_set():
                if expected == "painted":
                    return "deferred"
                raise ValueError("The browser view is hidden")
            self.sequence += 1
            response = Future()
            self.waiting = self.sequence, expected, response
        try:
            self.peer.send("message", sequence=self.sequence, value=message.removeprefix("frame "))
            reply = response.result(timeout=3)
            if reply == "deferred" and expected == "painted":
                return reply
            if not isinstance(reply, str) or reply.partition(" ")[0] != expected:
                raise ConnectionError("Unexpected browser response during " + expected)
            return reply
        except (ConnectionError, TimeoutError, ConnectionClosed) as error:
            self.peer.close()
            # Idle repaints must not terminate the worker before it processes surface_lost.
            if expected == "painted" and self.attached.is_set():
                return "deferred"
            raise ConnectionError("Browser disconnected during " + expected) from error


    def finished(self, outcome):
        """An acknowledgement never changes the already-decided runtime outcome."""
        try:
            self.peer.send("finished", outcome=outcome)
        except ConnectionClosed:
            pass

    def close(self):
        self.peer.close()
        self.resources.close()
