"""Loopback-only viewer for the local export watcher. No MT5 or remote interfaces."""
import argparse
from datetime import datetime, timezone
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
import json
from pathlib import Path
import secrets
from threading import Thread
import time
import webbrowser

from tickmill_dashboard import PRIVATE, watch

SHELL = Path(__file__).resolve().parents[1]/"web"/"tickmill-session.html"


class Viewer(ThreadingHTTPServer):
    allow_reuse_address = False

    def __init__(self, port=0, *, status_file=None):
        self.status_file = status_file
        self.shell = SHELL.read_bytes()
        self.access = secrets.token_urlsafe(32)
        self.expires = time.monotonic()+8*3600
        self.state = ("waiting", "", b"")
        super().__init__(("127.0.0.1", port), Handler)
        self.host = f"127.0.0.1:{self.server_port}"

    def url(self):
        return f"http://{self.host}/#{self.access}"

    def observer(self, version):
        if not self.status_file or not version:
            return None
        try:
            data = json.loads(self.status_file.read_text(encoding="utf-8"))
            if data["snapshot"] != version or data["state"] not in (
                    "updated", "unchanged", "unstable", "stopped", "disconnected", "resumed"):
                return None
            checked = datetime.fromisoformat(data["checked"])
            interval = data["interval"]
            if checked.tzinfo != timezone.utc or type(interval) is not int or interval <= 0:
                return None
            # The configured pause precedes the next read. A result may still
            # be in progress, so elapsed time alone never implies a disconnect.
            elapsed = (datetime.now(timezone.utc) - checked).total_seconds()
            timing = "current"
            if elapsed < 0:
                timing = "clock"
            elif data["state"] != "stopped" and elapsed >= interval:
                timing = "due"
            return f'{data["state"]} {timing} {checked:%Y-%m-%d %H:%M:%S}'
        except (OSError, ValueError, TypeError, KeyError):
            return None

    def update(self, result):
        if result is None:
            self.state = ("stale", *self.state[1:])
        else:
            version, html, review = result
            self.state = ("review" if review else "ready", version, html.encode("utf-8"))

    def handle_error(self, request, client_address):
        # Never include request lines, headers or private payloads in logs.
        print("Local viewer request failed.", flush=True)


class Handler(BaseHTTPRequestHandler):
    timeout = 5

    def log_message(self, *args):
        pass

    def reply(self, status, body=b"", *, state=None, version=None):
        self.send_response(status)
        self.send_header("Cache-Control", "no-store")
        self.send_header("Referrer-Policy", "no-referrer")
        self.send_header("X-Content-Type-Options", "nosniff")
        self.send_header("Content-Security-Policy", "default-src 'none'; script-src 'unsafe-inline'; "
                         "style-src 'unsafe-inline'; frame-src 'self'; connect-src 'self'; "
                         "frame-ancestors 'none'; base-uri 'none'; form-action 'none'")
        self.send_header("Content-Type", "text/plain; charset=utf-8" if state else "text/html; charset=utf-8")
        if state:
            self.send_header("X-Export-State", state)
            self.send_header("X-Export-Version", version)
            observer = self.server.observer(version)
            if observer:
                self.send_header("X-Observer", observer)
        if status != 204:
            self.send_header("Content-Length", str(len(body)))
        self.end_headers()
        if body:
            self.wfile.write(body)

    def do_GET(self):
        viewer = self.server
        if self.headers.get_all("Host") != [viewer.host] or self.headers.get("Origin", "http://"+viewer.host) != "http://"+viewer.host:
            return self.reply(403)
        if self.path == "/":
            return self.reply(200, viewer.shell)
        if self.path != "/snapshot":
            return self.reply(404)
        supplied = self.headers.get("Authorization", "").encode("latin1")
        if time.monotonic() >= viewer.expires or not secrets.compare_digest(
                supplied, ("Bearer "+viewer.access).encode("ascii")):
            return self.reply(401)
        state, version, body = viewer.state
        if not version or self.headers.get("X-Export-Version") == version:
            return self.reply(204, state=state, version=version)
        return self.reply(200, body, state=state, version=version)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--orders", action="store_true", help="Use the separate v2 order export")
    args = parser.parse_args()
    # A fixed origin keeps view preferences between local runs. Never open an
    # existing service if this port is already occupied.
    with Viewer(18765, status_file=PRIVATE/"history-v2.status.json" if args.orders else None) as viewer:
        thread = Thread(target=viewer.serve_forever, daemon=True)
        thread.start()
        try:
            if not webbrowser.open(viewer.url(), new=2):
                raise SystemExit("Could not open the local browser")
            print("Local export viewer started. Ctrl+C to stop.", flush=True)
            watch(args.orders, notify=viewer.update)
        except KeyboardInterrupt:
            pass
        finally:
            viewer.shutdown()
            thread.join()


if __name__ == "__main__":
    main()
