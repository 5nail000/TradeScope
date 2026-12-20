"""Local deterministic 1.8 s response for the paired demo. No trading data."""
import argparse
from http.server import BaseHTTPRequestHandler,ThreadingHTTPServer
import re
import subprocess
import threading
import time
from pathlib import Path


class Handler(BaseHTTPRequestHandler):
    def log_message(self,*args):
        pass

    def do_POST(self):
        self.connection.settimeout(4)
        if self.path!="/event-lab" or self.headers.get("Content-Length")!="9":
            self.send_error(400)
            return
        body=self.rfile.read(9)
        if not re.fullmatch(rb"event-[456]-[123]",body):
            self.send_error(400)
            return
        time.sleep(1.8)
        self.send_response(200)
        self.send_header("Content-Length",str(len(body)+4))
        if self.protocol_version=="HTTP/1.1":
            self.send_header("Connection","close")
            self.close_connection=True
        self.end_headers()
        self.wfile.write(b"ACK-"+body)


if __name__=="__main__":
    cli=argparse.ArgumentParser()
    cli.add_argument("lab")
    cli.add_argument("--chart-pulse",action="store_true")
    cli.add_argument("--legacy-http",action="store_true")
    args=cli.parse_args()
    if not args.legacy_http:
        Handler.protocol_version="HTTP/1.1"
    script=Path(__file__).resolve().parents[1]/"run-event-lag.ps1"
    with ThreadingHTTPServer(("127.0.0.1",8000),Handler) as server:
        thread=threading.Thread(target=server.serve_forever,daemon=True)
        thread.start()
        try:
            cmd=["pwsh.exe","-NoProfile","-File",str(script),"-LabRoot",args.lab]
            subprocess.run(cmd+(["-ChartPulse"] if args.chart_pulse else []),check=True)
        finally:
            server.shutdown()
            thread.join()
