"""POC-004. Synthetic local HTTPS only. One record per request, no MT5 API."""
from collections import Counter, deque
from contextlib import contextmanager, closing
from datetime import datetime, timedelta, timezone
from hashlib import sha256
from http.client import HTTPSConnection, HTTPException
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
import ipaddress
import json
from pathlib import Path
import sqlite3
import ssl
import struct
import tempfile
import threading
import time

HOST = "127.0.0.1"
BODY = 131072
CAP = 33554432
SMALL = 262144
RETRY = (1, 2, 4, 8, 16, 30)
HEADER = struct.Struct("!Qc")
TRADE, DETAIL, HEARTBEAT = b"T", b"D", b"H"


def frame(number, kind=TRADE, size=128):
    if not HEADER.size <= size <= BODY or kind not in (TRADE, DETAIL, HEARTBEAT):
        raise ValueError("Invalid synthetic frame")
    return HEADER.pack(number, kind).ljust(size, b"\0")


class Queue:
    """Budget for payload bytes only. Pin the attempted head until its ACK."""
    def __init__(self, limit):
        self.limit = limit
        self.pending = deque()
        self.used = self.peak = 0
        self.gaps = Counter()
        self.pinned = False

    def put(self, data):
        if not HEADER.size <= len(data) <= BODY:
            raise ValueError("Invalid body length")
        kind = HEADER.unpack_from(data)[1]
        if kind == TRADE and self.used + len(data) > self.limit:
            for i in range(len(self.pending) - 1, int(self.pinned) - 1, -1):
                old = self.pending[i]
                if HEADER.unpack_from(old)[1] == DETAIL:
                    del self.pending[i]
                    self.used -= len(old)
                    self.gaps["detail"] += 1
                    if self.used + len(data) <= self.limit:
                        break
        if self.used + len(data) > self.limit:
            self.gaps[{TRADE: "trade", DETAIL: "detail", HEARTBEAT: "heartbeat"}[kind]] += 1
            return False
        self.pending.append(data)
        self.used += len(data)
        self.peak = max(self.used, self.peak)
        return True

    def attempt(self, lab):
        self.pinned = True
        outcome = post(lab, self.pending[0])
        if outcome == "ack":
            self.used -= len(self.pending.popleft())
            self.pinned = False
        return outcome


def contexts(root):
    # The disposable certificate is trusted only by this client.
    from cryptography import x509
    from cryptography.hazmat.primitives import hashes, serialization as ser
    from cryptography.hazmat.primitives.asymmetric import ec

    key = ec.generate_private_key(ec.SECP256R1())
    name = x509.Name([x509.NameAttribute(x509.NameOID.COMMON_NAME, HOST)])
    now = datetime.now(timezone.utc)
    cert = (x509.CertificateBuilder().subject_name(name).issuer_name(name)
            .public_key(key.public_key()).serial_number(x509.random_serial_number())
            .not_valid_before(now - timedelta(minutes=1))
            .not_valid_after(now + timedelta(hours=1))
            .add_extension(x509.SubjectAlternativeName([x509.IPAddress(ipaddress.ip_address(HOST))]),
                           critical=False).sign(key, hashes.SHA256()))
    pem = cert.public_bytes(ser.Encoding.PEM)
    bundle = root / "lab.pem"
    bundle.write_bytes(pem + key.private_bytes(ser.Encoding.PEM, ser.PrivateFormat.PKCS8,
                                               ser.NoEncryption()))
    server = ssl.SSLContext(ssl.PROTOCOL_TLS_SERVER)
    server.load_cert_chain(bundle)
    bundle.unlink()
    client = ssl.SSLContext(ssl.PROTOCOL_TLS_CLIENT)
    client.load_verify_locations(cadata=pem.decode("ascii"))
    return server, client


def commit(path, data, rollback=False):
    number, kind = HEADER.unpack_from(data)
    digest = sha256(data).digest()
    with closing(sqlite3.connect(path)) as db, db:
        db.execute("PRAGMA synchronous=FULL")
        db.execute("INSERT OR IGNORE INTO events VALUES(?,?,?)",
                   (number, digest, 1 if kind == TRADE else 0))
        if rollback:
            db.rollback()
            return None
        if db.execute("SELECT digest FROM events WHERE id=?", (number,)).fetchone()[0] != digest:
            return None
    return digest


class Receiver(BaseHTTPRequestHandler):
    def log_message(self, *args):
        pass

    def setup(self):
        self.request.settimeout(3)
        self.request = self.server.tls.wrap_socket(self.request, server_side=True)
        super().setup()

    def finish(self):
        try:
            super().finish()
        finally:
            self.request.close()

    def do_POST(self):
        size = int(self.headers.get("Content-Length", "0"))
        mode = self.server.mode
        if not HEADER.size <= size <= BODY:
            # Consume the bounded over-limit fixture before closing TLS. Otherwise
            # Windows may reset the connection while the client is still sending.
            if 0 < size <= BODY + 1:
                self.rfile.read(size)
            self.send_error(413)
            return
        data = self.rfile.read(size)
        if len(data) != size:
            return
        if mode == "503":
            self.send_error(503)
            return
        digest = commit(self.server.path, data, mode == "rollback")
        if digest is None:
            self.send_error(503 if mode == "rollback" else 409)
            return
        if mode == "lost_ack":
            return
        if mode in ("200ms", "2s"):
            time.sleep(.2 if mode == "200ms" else 2)
        reply = {"wrong": bytes(32), "unexpected": b'{"command":"ignore"}'}.get(mode, digest)
        try:
            self.send_response(200)
            self.send_header("Content-Length", str(len(reply)))
            self.end_headers()
            self.wfile.write(reply)
        except OSError:
            pass  # The 2 s reply reaches a closed client.


class LocalServer(ThreadingHTTPServer):
    mode = "ok"
    offline_until = 0

    def verify_request(self, request, client_address):
        return time.monotonic() >= self.offline_until


@contextmanager
def laboratory():
    with tempfile.TemporaryDirectory() as tmp:
        root = Path(tmp)
        with LocalServer((HOST, 0), Receiver) as lab:
            lab.tls, lab.client = contexts(root)
            lab.path = root / "events.db"
            with closing(sqlite3.connect(lab.path)) as db:
                db.execute("CREATE TABLE events(id INTEGER PRIMARY KEY, digest BLOB, cents INTEGER)")
            thread = threading.Thread(target=lab.serve_forever, args=(.05,), daemon=True)
            thread.start()
            try:
                yield lab
            finally:
                lab.shutdown()
                thread.join()


def post(lab, data):
    conn = HTTPSConnection(HOST, lab.server_port, context=lab.client, timeout=1)
    try:
        conn.request("POST", "/", body=data)
        response = conn.getresponse()
        if response.status != 200:
            return str(response.status)
        if response.length != 32 or response.read(33) != sha256(data).digest():
            return "invalid_ack"
        return "ack"
    except TimeoutError:
        return "timeout"
    except (OSError, HTTPException):
        return "disconnected"
    finally:
        conn.close()


def snapshot(lab):
    with closing(sqlite3.connect(lab.path)) as db:
        return dict(db.execute("SELECT id, digest FROM events")), db.execute(
            "SELECT COALESCE(SUM(cents),0) FROM events").fetchone()[0]


def run():
    with laboratory() as lab:
        start = time.monotonic()
        q = Queue(SMALL)
        expected = {}
        attempts = []
        lock = threading.Lock()
        def offer(data):
            with lock:
                if q.put(data):
                    expected[HEADER.unpack_from(data)[0]] = sha256(data).digest()

        def drain(case):
            retries = 0
            while q.pending:
                before = time.monotonic()
                with lock:
                    result = q.attempt(lab)
                end = time.monotonic()
                attempts.append([case, round(before-start, 3), round((end-before)*1000, 3), result])
                if result == "ack":
                    retries = 0
                    continue
                if retries >= 9:
                    raise RuntimeError("Retry budget exceeded")
                lab.mode = "ok"
                time.sleep(RETRY[min(retries, len(RETRY)-1)])
                retries += 1

        modes = ("ok", "200ms", "2s", "503", "rollback", "lost_ack", "wrong", "unexpected")
        for i, lab.mode in enumerate(modes):
            offer(frame(i))
            drain(modes[i])
            if snapshot(lab) != (expected, len(expected)):
                raise RuntimeError("Unreconciled case")
        # Refuse TCP clients before TLS for 90 s. Generate data while the sender sleeps.
        lab.offline_until = time.monotonic() + 90
        offer(frame(100, size=16384))
        def produce():
            for i in range(1, 19):
                time.sleep(5)
                offer(frame(100 + i, size=16384))

        producer = threading.Thread(target=produce)
        producer.start()
        drain("offline")
        producer.join()
        drain("recovery")
        offer(frame(200, HEARTBEAT))
        drain("heartbeat")
        actual, cents = snapshot(lab)
        if actual != expected or cents != len(expected)-1 or q.used:
            raise RuntimeError("Unreconciled delivery")
        return dict(attempts=attempts, unique=len(actual), cents=cents,
                    gaps=dict(q.gaps), peak=q.peak, remaining=q.used)


if __name__ == "__main__":
    print(json.dumps(run(), indent=2))
