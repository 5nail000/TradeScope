"""Single-run HTTP fixture for LoopbackProbe. No external interfaces or MT5 access."""
import argparse
from contextlib import closing
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
import json
from pathlib import Path
import re
import sqlite3
import threading
import time

FRAME = re.compile(rb"(check|sample|final|delay200|delay2000|busy|lost|wrong|offline|heartbeat):(\d{1,5}):(\d{1,8})")


class Run:
    def __init__(self, path, resume=False):
        self.lock = threading.Lock()
        self.path = path
        self.seen = {}
        self.finished = threading.Event()
        self.pause_after_loss = False
        self.paused = threading.Event()
        with closing(sqlite3.connect(path)) as db:
            if resume:
                self.seen.update((seq, (body.encode("ascii"), float("-inf")))
                                 for seq, body in db.execute("SELECT seq,body FROM receipts"))
            else:
                db.execute("CREATE TABLE receipts(seq INTEGER PRIMARY KEY, body TEXT NOT NULL)")

    def accept(self, data, now):
        match = FRAME.fullmatch(data)
        if not match:
            return 400, b"", 0
        mode, seq, _ = match.groups()
        seq = int(seq)
        if data == b"check:0:0":
            return 200, b"ACK:" + data, 0
        if mode == b"check" or not 1 <= seq <= 1000:
            return 400, b"", 0
        with self.lock:
            original, first = self.seen.setdefault(seq, (data, now))
            if original != data:
                return 409, b"", 0
            initial = first == now
            if (initial and mode == b"busy") or (mode == b"offline" and now-first < 90):
                return 503, b"", 0
            with closing(sqlite3.connect(self.path)) as db, db:
                db.execute("PRAGMA synchronous=FULL")
                db.execute("INSERT OR IGNORE INTO receipts VALUES (?,?)", (seq, data.decode("ascii")))
            if initial:
                if mode == b"lost":
                    return 0, b"", 0
                if mode == b"wrong":
                    return 200, b"ACK:invalid", 0
                if mode in (b"delay200", b"delay2000"):
                    return 200, b"ACK:" + data, .2 if mode == b"delay200" else 2
            return 200, b"ACK:" + data, 0


class Handler(BaseHTTPRequestHandler):
    protocol_version = "HTTP/1.1"
    def log_message(self, *args):
        pass

    def do_POST(self):
        self.connection.settimeout(3)
        size = self.headers.get("Content-Length", "")
        if self.path != "/lab" or not size.isdecimal() or len(size)>3 or not 1<=int(size)<=128:
            self.send_error(400)
            return
        body = self.rfile.read(int(size))
        if len(body) != int(size):
            return
        status, response, wait = self.server.run.accept(body, time.monotonic())
        if not status:
            self.close_connection = True
            if self.server.run.pause_after_loss and body.startswith(b"lost:"):
                self.server.run.paused.set()
            return
        if wait:
            time.sleep(wait)
        try:
            self.send_response(status)
            self.send_header("Content-Length", str(len(response)))
            self.send_header("Content-Type", "text/plain")
            self.send_header("Connection", "close")
            self.close_connection = True
            self.end_headers()
            self.wfile.write(response)
        except OSError:
            return
        if status == 200 and body.startswith(b"heartbeat:"):
            self.server.run.finished.set()


def serve(path, resume=False, pause_after_loss=False):
    if path.exists() != resume:
        raise ValueError("Use a new database or explicitly resume a prior run")
    with ThreadingHTTPServer(("127.0.0.1", 8000), Handler) as server:
        server.timeout = 1
        server.run = Run(path, resume)
        server.run.pause_after_loss = pause_after_loss
        print("Listening on 127.0.0.1:8000", flush=True)
        end = time.monotonic()+2400
        grace = None
        while time.monotonic() < end:
            server.handle_request()
            if server.run.paused.is_set():
                break
            if server.run.finished.is_set() and grace is None:
                grace = time.monotonic()+10
                end = min(end, grace)
        print(json.dumps({"seen": len(server.run.seen), "heartbeat": grace is not None,
                          "paused": server.run.paused.is_set()}))


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("database", type=Path)
    parser.add_argument("--resume", action="store_true", help="Reload committed receipts for this series")
    parser.add_argument("--pause-after-loss", action="store_true",
                        help="Stop after commit without ACK in the restart experiment")
    args = parser.parse_args()
    serve(args.database, args.resume, args.pause_after_loss)
