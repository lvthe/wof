# -*- coding: utf-8 -*-
"""Local shell server cho launcher WOF (MJSG 2.0.249.1).

Muc dich:
  - Launcher hien "Local Server", login gia thanh cong, goi Wof.exe.
  - GHI LAI NGUYEN VAN moi request (de biet schema that cua /version, /loginWithCardNo).

Chay:  python shell_server.py [--port 8101]
Log :  _local/logs/shell.log
"""
import argparse
import json
import os
import time
from datetime import datetime
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

HERE = os.path.dirname(os.path.abspath(__file__))
LOG_DIR = os.path.join(HERE, "logs")
LOG_FILE = os.path.join(LOG_DIR, "shell.log")

CLIENT_VERSION = "2.0.249.1"   # = Version.ini, da freeze 2026-11-28

# 1x1 transparent PNG
PNG_1X1 = (
    "iVBORw0KGgoAAAANSUhEUgAAAAEAAAABCAQAAAC1HAwCAAAAC0lEQVR42mP8"
    "/x8AAwMCAO+/p9sAAAAASUVORK5CYII="
)

WELCOME_PATH = os.path.join(HERE, "welcome.json")


def load_welcome() -> dict:
    """Doc lai moi lan: sua welcome.json khong can restart server."""
    with open(WELCOME_PATH, encoding="utf-8") as f:
        return json.load(f)


WELCOME = load_welcome()


def log(line: str) -> None:
    os.makedirs(LOG_DIR, exist_ok=True)
    ts = datetime.now().strftime("%Y-%m-%d %H:%M:%S.%f")[:-3]
    text = f"[{ts}] {line}"
    print(text, flush=True)
    with open(LOG_FILE, "a", encoding="utf-8") as f:
        f.write(text + "\n")


class Handler(BaseHTTPRequestHandler):
    protocol_version = "HTTP/1.1"

    def log_message(self, fmt, *args):
        pass  # ghi log rieng ben duoi

    def _body(self) -> bytes:
        n = int(self.headers.get("Content-Length", 0) or 0)
        return self.rfile.read(n) if n else b""

    def _send(self, obj, code=200):
        body = json.dumps(obj, ensure_ascii=False).encode("utf-8")
        self.send_response(code)
        self.send_header("Content-Type", "application/json; charset=utf-8")
        self.send_header("Content-Length", str(len(body)))
        self.end_headers()
        self.wfile.write(body)
        log(f"RESP {self.command} {self.path} {code} {body[:400]!r}")
        return obj

    def do_GET(self):
        log(f"REQ  GET {self.path} headers={dict(self.headers)}")
        if self.path.startswith("/get_timestamp.php"):
            return self._send({"timestamp": str(int(time.time()))})
        if self.path.startswith("/resolve"):
            return self._send({"Status": 0, "Answer": [{"type": 1, "data": "127.0.0.1"}]})
        return self._send({"ok": True})

    def do_POST(self):
        raw = self._body()
        # Ghi NGUYEN VAN body: day la muc tieu chinh cua Phase 1
        try:
            shown = raw.decode("utf-8", "replace")
        except Exception:
            shown = raw.hex()
        log(f"REQ  POST {self.path} ctype={self.headers.get('Content-Type')} body={shown!r}")

        path = self.path.split("?")[0].rstrip("/")

        if path.endswith("/welcome"):
            try:
                return self._send(load_welcome())
            except Exception as e:
                log(f"load welcome.json loi: {e!r}")
                return self._send(WELCOME)
        if path.endswith("/version"):
            return self._send({"code": 0, "Version": CLIENT_VERSION, "Patch": []})
        if path.endswith("/refreshcaptcha"):
            return self._send({
                "captchKey": "dev",
                "captchImg": "data:image/png;base64," + PNG_1X1,
            })
        if path.endswith("/loginWithCardNo"):
            return self._send({"errorCode": 0, "errorInfo": "", "token": "dev-token"})
        # fallback: coi nhu login thanh cong
        return self._send({"errorCode": 0, "errorInfo": "", "token": "dev-token"})


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--host", default="127.0.0.1")
    ap.add_argument("--port", type=int, default=8101)
    a = ap.parse_args()
    srv = ThreadingHTTPServer((a.host, a.port), Handler)
    log(f"SHELL listening on http://{a.host}:{a.port}  version={CLIENT_VERSION}")
    srv.serve_forever()


if __name__ == "__main__":
    main()
