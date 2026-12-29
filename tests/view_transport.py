"""Run with the pinned portable Python. No desktop, user profile, or hardware."""
from pathlib import Path
import sys
from threading import Event
import json
import time

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "sdk"))
from runtime_ops.view_transport import HEADER, SnapshotStream, ViewEndpoint
from websockets.exceptions import ConnectionClosed
from websockets.sync.client import connect

def owner_lifetime():
    """One real Host socket cannot retain, rebind or release an unrelated page."""
    origin = "http://127.0.0.1:9317"
    def attached(peer):
        peer.send("attached", view=peer.view)
        for _ in peer.socket:
            raise AssertionError("Unexpected input")
    server = ViewEndpoint("test", attached)
    base = f"ws://127.0.0.1:{server.port}"
    def denied(url, ticket, source=None):
        with connect(base + url, origin=source, proxy=None) as client:
            try:
                client.send(json.dumps(ticket))
                client.recv(timeout=2)
            except ConnectionClosed:
                return
            raise AssertionError("Unexpected grant acceptance")
    try:
        denied("/owner", server.issue(origin, "browser"), origin)
        with connect(base+"/owner", proxy=None) as owner:
            first = server.issue(origin, "owned")
            owner.send(json.dumps(first))
            page = first | json.loads(owner.recv(timeout=2))
            assert first != page
            denied("/view", first, origin)
            with connect(base+"/view", origin=origin, proxy=None) as viewer, \
                    connect(base+"/view", origin=origin, proxy=None) as independent:
                viewer.send(json.dumps(page))
                assert json.loads(viewer.recv(timeout=2))["view"] == "owned"
                independent.send(json.dumps(server.issue(origin, "other")))
                assert json.loads(independent.recv(timeout=2))["view"] == "other"
                owner.close()
                try:
                    viewer.recv(timeout=2)
                except ConnectionClosed:
                    pass
                else:
                    raise AssertionError("Retired view was not disconnected")
                assert independent.ping().wait(2)
                denied("/view", page, origin)
        with connect(base+"/owner", proxy=None) as owner:
            unclaimed = server.issue(origin, "unclaimed")
            owner.send(json.dumps(unclaimed))
            unclaimed.update(json.loads(owner.recv(timeout=2)))
            denied("/owner", unclaimed)
    finally:
        server.close()
    print("PASS: origin separation, owner binding, single-view revocation and replay refusal")



def main():
    origin = "http://127.0.0.1:23117"
    rows = [1]
    failures = []
    done = Event()

    def source(previous):
        current = rows[-1]
        if current == previous:
            return None
        return current, 1, bytes([current]), 123.0

    def serve(peer):
        stream = SnapshotStream(peer, 5, 10, source)
        try:
            peer.send("ready", view=peer.view)
            stream.thread.start()
            for raw in peer.socket:
                message = json.loads(raw)
                if message == "hide":
                    peer.visible.clear()
                elif message == "show":
                    stream.refresh()
                    peer.visible.set()
                else:
                    stream.acknowledge(message)
                peer.send("received")
        except Exception as exc:
            failures.append(str(exc))
        finally:
            stream.close()
            done.set()

    server = ViewEndpoint("A", serve)
    url = f"ws://127.0.0.1:{server.port}/view"

    def reject(grant, where=origin):
        with connect(url, origin=where, proxy=None) as client:
            client.send(json.dumps(grant))
            try:
                client.recv(timeout=2)
            except ConnectionClosed:
                return
            raise AssertionError("Unauthorized connection accepted")

    def quiet(client):
        try:
            client.recv(timeout=.12)
        except TimeoutError:
            return
        raise AssertionError("Unexpected stream backlog")

    try:
        for change in (dict(instance="B"), dict(view="B"), dict(generation=-1)):
            reject(server.issue(origin, "one") | change)
        reject(server.issue(origin, "one"), "https://example.org")
        stale = server.issue(origin, "one")
        grant = server.issue(origin, "one")
        reject(stale)
        successor = server.reserve("recovery")
        reject(successor)
        server.activate(successor, origin, time.monotonic() - 1)
        reject(successor)
        with connect(url, origin=origin, proxy=None) as client:
            client.send(json.dumps(grant))
            assert json.loads(client.recv(timeout=2))["view"] == "one"
            first = client.recv(timeout=2)
            assert HEADER.unpack_from(first)[:5] == (5, 1, 1, 1, 123.0) and first[HEADER.size:] == bytes([1])
            reject(grant)
            rows.extend(range(2, 100))
            quiet(client)
            client.send("1")
            messages = [client.recv(timeout=2) for _ in range(2)]
            latest = next(m for m in messages if isinstance(m, bytes))
            assert latest[HEADER.size:] == bytes([99]) and HEADER.unpack_from(latest)[1] == 2
            for command in ("hide", 2):
                client.send(json.dumps(command))
                assert json.loads(client.recv(timeout=2))["type"] == "received"
            quiet(client)
            client.send(json.dumps("show"))
            replies = [client.recv(timeout=2) for _ in range(2)]
            assert any(isinstance(r, bytes) and r[HEADER.size:] == bytes([99]) for r in replies)
        assert done.wait(3) and not failures, failures
    finally:
        server.close()
    print("PASS: grant binding, replay, latest snapshot, backpressure, hidden/resume, shutdown")


if __name__ == "__main__":
    owner_lifetime()
    main()
