"""Serve only this test build over loopback; no public release or system integration."""
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
import json
from pathlib import Path
import shutil
import sys
from threading import Event, Thread
from dsh_setup import run


def secure_feed(server,tmp):
    """Ephemeral trust for this loopback server only. Keep certificate verification on."""
    from datetime import datetime, timezone, timedelta
    from ipaddress import ip_address
    import ssl
    from cryptography import x509
    from cryptography.hazmat.primitives import hashes, serialization
    from cryptography.hazmat.primitives.asymmetric import ec
    key = ec.generate_private_key(ec.SECP256R1())
    name = x509.Name([x509.NameAttribute(x509.NameOID.COMMON_NAME,"CoRig isolated test")])
    now = datetime.now(timezone.utc)
    cert = (x509.CertificateBuilder().subject_name(name).issuer_name(name).public_key(key.public_key())
            .serial_number(x509.random_serial_number()).not_valid_before(now-timedelta(minutes=1))
            .not_valid_after(now+timedelta(hours=1))
            .add_extension(x509.SubjectAlternativeName([x509.IPAddress(ip_address("127.0.0.1"))]),critical=False)
            .sign(key,hashes.SHA256()))
    pem = cert.public_bytes(serialization.Encoding.PEM)
    with (tmp/"feed.pem").open("xb") as stream:
        stream.write(pem)
        stream.write(key.private_bytes(serialization.Encoding.PEM,serialization.PrivateFormat.PKCS8,
                                        serialization.NoEncryption()))
    context = ssl.SSLContext(ssl.PROTOCOL_TLS_SERVER)
    context.load_cert_chain(tmp/"feed.pem")
    server.socket = context.wrap_socket(server.socket,server_side=True)
    return pem.decode("ascii")


def online_session(tmp, host, target, asset):
    from dsh_sidebar import session
    requested = []
    gate = Event()
    expected = f'/xuyan623/CoRig/releases/download/v{asset["version"]}/{asset["filename"]}'

    class Feed(BaseHTTPRequestHandler):
        def do_GET(self):
            if self.path == expected and len(requested) < 5:
                case = ["redirect", "interrupted", "oversize", "tampered", "complete"][len(requested)]
                requested.append(case)
                self.send_response(302)
                # Different origin, still loopback. No request should be made to /denied.
                self.send_header("Location", f"http://localhost:{server.server_port}/denied" if case == "redirect" else "/asset")
                self.end_headers()
                return
            if self.path != "/asset" or not requested:
                requested.append("unexpected")
                self.send_error(404)
                return
            case = requested[-1]
            self.send_response(200)
            if case != "oversize":
                self.send_header("Content-Length", str(asset["size"]))
            self.end_headers()
            with (tmp/asset["filename"]).open("rb") as stream:
                if case == "interrupted":
                    self.wfile.write(stream.read(2 << 20))
                    for _ in range(300):
                        if (tmp/"progress.json").exists() or gate.wait(.05):
                            break
                    else:
                        requested.append("no-progress")
                    return
                if case == "tampered":
                    self.wfile.write(b"XX")
                    stream.seek(2)
                shutil.copyfileobj(stream, self.wfile, 256 << 10)
                if case == "oversize":
                    self.wfile.write(b"!")

    with ThreadingHTTPServer(("127.0.0.1", 0), Feed) as server:
        origin = f"https://127.0.0.1:{server.server_port}"
        ca = secure_feed(server,tmp)
        # Test copy only. No environment or request override in the shipped plugin.
        setup = tmp/"plugin/setup.mjs"
        code = setup.read_text("utf8")
        marker = 'const github = "https://github.com"'
        assert code.count(marker) == code.count("get(url,{signal,") == 1
        code = code.replace("get(url,{signal,", "get(url,{signal,ca:" + json.dumps(ca) + ",")
        setup.write_text(code.replace(marker, f'const github = "{origin}"'), "utf8")
        thread = Thread(target=server.serve_forever)
        thread.start()
        try:
            session(tmp,host,"online",target)
        finally:
            gate.set()
            server.shutdown()
            thread.join()
    assert requested == ["redirect", "interrupted", "oversize", "tampered", "complete"], requested
    received, total = json.loads((tmp/"progress.json").read_text("ascii"))
    assert 0 < received < total == asset["size"]
    return requested


if __name__ == "__main__":
    run(Path(sys.argv[1]).resolve(),Path(sys.argv[2]).resolve(),online_session)
