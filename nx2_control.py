#!/usr/bin/env python3
"""NX2 Control host-only foreground canvas demonstration."""
from __future__ import annotations

import argparse
import getpass
import hmac
import json
import os
import shutil
import secrets
import ssl
import subprocess
import tempfile
import threading
import time
import urllib.request
import urllib.error
from http.server import BaseHTTPRequestHandler, HTTPServer
from pathlib import Path

BUTTONS = frozenset({"UP", "DOWN", "LEFT", "RIGHT", "A", "B"})
MAX_BODY = 128
HOST = "127.0.0.1"
PORT = 8443
MAX_SESSION = 300
IDLE_TIMEOUT = 30
MIN_INTERVAL = 0.04


class CanvasSession:
    """Only application-owned demo state. No OS or HID side effects."""

    def __init__(self, clock=time.monotonic):
        self._clock = clock
        self._lock = threading.Lock()
        self._token = None
        self._expires = self._last = 0
        self._last_input = -float("inf")
        self.x, self.y, self.score, self.color = 3, 3, 0, "blue"
        self.seq = 0

    def approve(self, *, local_consent: bool) -> str:
        if local_consent is not True:
            raise PermissionError("Requires local consent")
        with self._lock:
            now = self._clock()
            self._token = secrets.token_urlsafe(32)
            self._expires, self._last = now + MAX_SESSION, now
            self._last_input = -float("inf")
            self.seq = 0
            return self._token

    def revoke(self):
        with self._lock:
            self._token = None

    def _active(self, now):
        if self._token and (now >= self._expires or now - self._last >= IDLE_TIMEOUT):
            self._token = None
        return bool(self._token)

    def approved(self):
        with self._lock:
            return self._active(self._clock())

    def _authorized(self, token, now):
        return (self._active(now) and isinstance(token, str)
                and token.isascii() and hmac.compare_digest(token, self._token or ""))

    def view(self, token):
        """Read only the toy canvas. View polling never renews session expiry."""
        with self._lock:
            if not self._authorized(token, self._clock()):
                return 403, {"error": "session unauthorized or expired"}
            return 200, self._snapshot()

    def apply(self, token: str, action: str, seq: int):
        """Return (HTTP status, safe demo state or error)."""
        with self._lock:
            now = self._clock()
            if not self._authorized(token, now):
                return 403, {"error": "session unauthorized or expired"}
            if not isinstance(action, str) or action not in BUTTONS or type(seq) is not int:
                return 400, {"error": "invalid action"}
            if seq != self.seq + 1:
                return 409, {"error": "sequence must increase by exactly one"}
            if now - self._last_input < MIN_INTERVAL:
                return 429, {"error": "input rate limited"}
            self._last = self._last_input = now
            self.seq = seq
            if action == "UP": self.y = max(0, self.y - 1)
            elif action == "DOWN": self.y = min(7, self.y + 1)
            elif action == "LEFT": self.x = max(0, self.x - 1)
            elif action == "RIGHT": self.x = min(7, self.x + 1)
            elif action == "A": self.score += 1
            elif action == "B": self.color = "pink" if self.color == "blue" else "blue"
            return 200, self._snapshot()

    def _snapshot(self):
        return {"x": self.x, "y": self.y, "score": self.score, "color": self.color, "seq": self.seq}

    def snapshot(self):
        with self._lock:
            return self._snapshot()


def render(state):
    lines = []
    for y in range(8):
        lines.append(" ".join("@" if (x, y) == (state["x"], state["y"]) else "·" for x in range(8)))
    return "\n".join(lines) + f'\nScore: {state["score"]} | Color: {state["color"]}'


class LocalServer(HTTPServer):
    """Loopback-only test server, no file or directory access."""

    allow_reuse_address = False

    def get_request(self):
        sock, address = super().get_request()
        sock.settimeout(2)
        return sock, address


def make_handler(session, on_update=lambda state: None):
    class Handler(BaseHTTPRequestHandler):
        protocol_version = "HTTP/1.0"
        server_version = "NX2-Control-Demo"
        sys_version = ""

        def log_message(self, *_):
            pass  # never log credentials/headers
        def respond(self, status, value):
            payload = json.dumps(value, separators=(",", ":")).encode("utf-8")
            self.send_response(status)
            self.send_header("Content-Type", "application/json")
            self.send_header("Cache-Control", "no-store")
            self.send_header("Connection", "close")
            self.send_header("Content-Length", str(len(payload)))
            self.end_headers()
            self.wfile.write(payload)

        def do_GET(self):
            if self.path != "/v1/canvas/view":
                return self.respond(404, {"error": "not found"})
            token_header = self.headers.get("Authorization", "")
            if not token_header.startswith("Bearer ") or len(token_header) > 80:
                return self.respond(403, {"error": "session unauthorized or expired"})
            status, state = session.view(token_header[7:])
            return self.respond(status, state)

        def do_POST(self):
            if self.path != "/v1/canvas/input":
                return self.respond(404, {"error": "not found"})
            token_header = self.headers.get("Authorization", "")
            if not token_header.startswith("Bearer ") or len(token_header) > 80:
                return self.respond(403, {"error": "session unauthorized or expired"})
            lengths = self.headers.get_all("Content-Length", [])
            if (len(lengths) != 1 or self.headers.get("Transfer-Encoding") is not None
                    or self.headers.get_content_type() != "application/json"):
                return self.respond(400, {"error": "invalid envelope"})
            try:
                size = int(lengths[0])
            except ValueError:
                return self.respond(400, {"error": "invalid length"})
            if not 1 <= size <= MAX_BODY:
                return self.respond(413, {"error": "payload too large"})
            try:
                def unique_object(pairs):
                    result = {}
                    for key, value in pairs:
                        if key in result:
                            raise ValueError("duplicate key")
                        result[key] = value
                    return result
                payload = json.loads(self.rfile.read(size), object_pairs_hook=unique_object)
            except (ValueError, UnicodeError, TimeoutError, RecursionError):
                return self.respond(400, {"error": "invalid JSON"})
            if type(payload) is not dict or set(payload) != {"button", "seq"}:
                return self.respond(400, {"error": "invalid input envelope"})
            status, state = session.apply(token_header[7:], payload["button"], payload["seq"])
            if status == 200:
                on_update(state)
            return self.respond(status, state)
    return Handler


def generate_test_cert(folder):
    """Fresh, local-only development certificate; private key discarded at exit."""
    folder = Path(folder)
    cert, key = folder / "cert.pem", folder / "key.pem"
    openssl = shutil.which("openssl")
    if openssl:
        subprocess.run(
            [openssl, "req", "-x509", "-newkey", "rsa:2048", "-nodes", "-days", "1",
             "-subj", "/CN=NX2-Control-Local-Demo", "-addext", "subjectAltName=IP:127.0.0.1",
             "-keyout", str(key), "-out", str(cert)],
            check=True, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
    elif os.name == "nt" and (pwsh := shutil.which("pwsh")):
        # PowerShell 7 runs .NET certificate generation in memory; no trust store writes.
        script = r"""
$ErrorActionPreference = 'Stop'
$rsa = [System.Security.Cryptography.RSA]::Create(2048)
try {
  $req = [System.Security.Cryptography.X509Certificates.CertificateRequest]::new(
    'CN=NX2-Control-Local-Demo', $rsa,
    [System.Security.Cryptography.HashAlgorithmName]::SHA256,
    [System.Security.Cryptography.RSASignaturePadding]::Pkcs1)
  $san=[System.Security.Cryptography.X509Certificates.SubjectAlternativeNameBuilder]::new()
  $san.AddIpAddress([System.Net.IPAddress]::Loopback)
  $req.CertificateExtensions.Add($san.Build())
  $req.CertificateExtensions.Add([System.Security.Cryptography.X509Certificates.X509BasicConstraintsExtension]::new($true,$false,0,$true))
  $usage=[System.Security.Cryptography.X509Certificates.X509KeyUsageFlags]::DigitalSignature -bor [System.Security.Cryptography.X509Certificates.X509KeyUsageFlags]::KeyEncipherment -bor [System.Security.Cryptography.X509Certificates.X509KeyUsageFlags]::KeyCertSign
  $req.CertificateExtensions.Add([System.Security.Cryptography.X509Certificates.X509KeyUsageExtension]::new($usage,$true))
  $req.CertificateExtensions.Add([System.Security.Cryptography.X509Certificates.X509SubjectKeyIdentifierExtension]::new($req.PublicKey,$false))
  $cert=$req.CreateSelfSigned([DateTimeOffset]::UtcNow.AddMinutes(-1),[DateTimeOffset]::UtcNow.AddDays(1))
  try {
    [IO.File]::WriteAllText($env:NX2_DEMO_CERT,$cert.ExportCertificatePem())
    [IO.File]::WriteAllText($env:NX2_DEMO_KEY,$rsa.ExportPkcs8PrivateKeyPem())
  } finally { $cert.Dispose() }
} finally { $rsa.Dispose() }
"""
        env = dict(os.environ, NX2_DEMO_CERT=str(cert), NX2_DEMO_KEY=str(key))
        subprocess.run([pwsh, "-NoProfile", "-NonInteractive", "-Command", script],
                       env=env, check=True, stdout=subprocess.DEVNULL, stderr=subprocess.PIPE)
    else:
        raise RuntimeError("Need OpenSSL or, on Windows, PowerShell 7")
    key.chmod(0o600)
    return cert, key


def start_server(session, cert, key, *, port=PORT, on_update=lambda state: None):
    server = LocalServer((HOST, port), make_handler(session, on_update), bind_and_activate=False)
    try:
        # Wrap accepted connections in TLS; TLS handshakes have a finite timeout.
        # Avoid blocking the accept loop while completing TLS negotiation.
        context = ssl.SSLContext(ssl.PROTOCOL_TLS_SERVER)
        context.minimum_version = ssl.TLSVersion.TLSv1_2
        context.load_cert_chain(cert, key)
        server.server_bind()
        server.server_activate()
        original_get_request = server.get_request
        def get_tls_request():
            raw, address = original_get_request()
            try:
                tls = context.wrap_socket(raw, server_side=True)
                return tls, address
            except (OSError, ssl.SSLError):
                raw.close()
                raise
        server.get_request = get_tls_request
        return server
    except BaseException:
        server.server_close()
        raise


def _send(cert, port, token, path, body=None):
    context = ssl.create_default_context(cafile=str(cert))
    context.minimum_version = ssl.TLSVersion.TLSv1_2
    request = urllib.request.Request(
        f"https://{HOST}:{port}{path}", data=body, method="POST" if body else "GET",
        headers={"Authorization": f"Bearer {token}", "Content-Type": "application/json"})
    # No redirect following or system HTTP proxy, even if set by the environment.
    class NoRedirect(urllib.request.HTTPRedirectHandler):
        def redirect_request(self, *args, **kwargs):
            return None
    opener = urllib.request.build_opener(
        urllib.request.ProxyHandler({}), urllib.request.HTTPSHandler(context=context), NoRedirect())
    try:
        with opener.open(request, timeout=3) as response:
            return response.status, json.loads(response.read(1024))
    except urllib.error.HTTPError as error:
        return error.code, json.loads(error.read(1024))


def send_input(cert, port, token, button, seq):
    body = json.dumps({"button": button, "seq": seq}, separators=(",", ":")).encode()
    return _send(cert, port, token, "/v1/canvas/input", body)


def read_view(cert, port, token):
    return _send(cert, port, token, "/v1/canvas/view")


def watch(cert, port):
    token = getpass.getpass("Session token: ")
    print("LIVE VIEW — foreground toy canvas only. Ctrl+C to stop.")
    last = None
    try:
        while True:
            status, state = read_view(cert, port, token)
            if status != 200:
                print(state)
                return
            if state != last:
                print("\033[2J\033[HLIVE VIEW — foreground toy canvas only\n" + render(state), flush=True)
                last = state
            time.sleep(.1)
    except KeyboardInterrupt:
        print("\nViewer closed.")
    except (OSError, ValueError):
        print("Connection failed or certificate invalid. No automatic retry.")


def demo(port):
    session = CanvasSession()
    with tempfile.TemporaryDirectory(prefix="nx2-demo-") as folder:
        cert, key = generate_test_cert(folder)
        server = start_server(session, cert, key, port=port,
                              on_update=lambda state: print("\n" + render(state), flush=True))
        thread = threading.Thread(target=server.serve_forever, kwargs={"poll_interval": .1}, daemon=True)
        thread.start()
        print(f"NX2 CONTROL | LOCAL CANVAS DEMO\nHTTPS: {HOST}:{server.server_port}\nTrust certificate: {cert}\n"
              "Open another terminal for the controller. No real console or OS access.\n"
              "Type approve to unlock one session, revoke to disconnect, state, or quit.", flush=True)
        try:
            while True:
                choice = input("local> ").strip().lower()
                if choice == "approve":
                    print("Session token:", session.approve(local_consent=True))
                    print(f"Expires in {MAX_SESSION}s or after {IDLE_TIMEOUT}s inactivity.")
                elif choice == "revoke":
                    session.revoke()
                    print("Local session revoked.")
                elif choice == "state":
                    print("APPROVED" if session.approved() else "LOCKED")
                    print(render(session.snapshot()))
                elif choice == "quit":
                    break
        except (KeyboardInterrupt, EOFError):
            pass
        finally:
            session.revoke()
            server.shutdown()
            server.server_close()
            thread.join(3)


def controller(cert, port):
    token = getpass.getpass("Session token: ")
    seq = 1
    print("Buttons: UP DOWN LEFT RIGHT A B. Type quit to exit.")
    while True:
        action = input("control> ").strip().upper()
        if action == "QUIT": return
        if action not in BUTTONS:
            print("Unknown canvas button.")
            continue
        try:
            status, payload = send_input(cert, port, token, action, seq)
        except (OSError, ValueError):
            print("Connection failed or certificate invalid. No automatic retry.")
            return
        if status == 200:
            seq += 1
            print(render(payload))
        elif status == 429:
            print("Too fast. Wait briefly and press again.")
        else:
            print(payload)
            return


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    modes = parser.add_subparsers(dest="mode", required=True)
    s = modes.add_parser("demo")
    s.add_argument("--port", type=int, default=PORT)
    c = modes.add_parser("controller")
    c.add_argument("--port", type=int, default=PORT)
    c.add_argument("--ca", type=Path, required=True)
    w = modes.add_parser("watch")
    w.add_argument("--port", type=int, default=PORT)
    w.add_argument("--ca", type=Path, required=True)
    args = parser.parse_args()
    if not (1024 <= args.port <= 65535):
        parser.error("port must be 1024–65535")
    if args.mode == "demo":
        demo(args.port)
    elif args.mode == "controller":
        controller(args.ca, args.port)
    else:
        watch(args.ca, args.port)


if __name__ == "__main__":
    main()
