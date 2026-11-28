# -*- coding: utf-8 -*-
"""MITM trong suốt cho MJSG: shell HTTP (8101) + gate TCP (7753) + game TCP (7754).

Muc dich: ghi lai TOAN BO protocol THAT (login, 0x0208, handshake, world data)
ma khong inject gi vao client.

- shell: forward moi request len shell that; rieng /welcome thi sua dia chi gate
  -> 127.0.0.1:7753 (va co the sua Status de launcher cho vao).
- gate: listen 127.0.0.1:7753, forward sang gate that. Doc frame s2c op7, giai ma
  (key = hello_server[0:16], tien hoa key[i]+=i), neu type == 0x0208 thi thay ip/port
  bang 127.0.0.1:<GAME_PORT>, tinh lai checksum, ma hoa lai roi moi gui cho client.
- game: listen 127.0.0.1:<GAME_PORT>, forward sang dia chi game that (lay tu 0x0208).

Log: D:\\WOF\\_local\\logs\\mitm-YYYYmmdd-HHMMSS.jsonl (hex 2 chieu + frame da parse)
Chay (khong can elevate): python -I mitm.py
"""
import http.client
import json
import socket
import struct
import sys
import threading
import time
from datetime import datetime

REAL_SHELL_HOST = "wofshell.ruiwoo.cn"
REAL_SHELL_PORT = 8101
REAL_GATE = ("124.71.129.159", 7753)  # co the sua bang argv[1]:ip:port

SHELL_LISTEN = ("127.0.0.1", 8101)
GATE_LISTEN = ("127.0.0.1", 7753)
GAME_LISTEN = ("127.0.0.1", 7754)

REWRITE_STATUS = True  # sua Status trong /welcome de launcher khong chan

LOG_DIR = r"D:\WOF\_local\logs"
STAMP = datetime.now().strftime("%Y%m%d-%H%M%S")
LOG_PATH = f"{LOG_DIR}\\mitm-{STAMP}.jsonl"
_lock = threading.Lock()
_fh = None


def log(obj: dict) -> None:
    obj["t"] = datetime.now().strftime("%H:%M:%S.%f")[:-3]
    line = json.dumps(obj, ensure_ascii=False)
    with _lock:
        try:
            print(line, flush=True)
        except Exception:
            pass
        if _fh:
            _fh.write(line + "\n")
            _fh.flush()


def hx(b: bytes) -> str:
    return b.hex().upper()


def xor_msg(data: bytes, key: bytes) -> bytes:
    """XOR theo WORD 16-bit nhu callback cua client (0x2E29A0): byte le cuoi khong bi XOR."""
    out = bytearray(data)
    n = (len(out) // 2) * 2
    for i in range(n):
        out[i] ^= key[i % 16]
    return bytes(out)


# ---------------- shell HTTP proxy ----------------

def rewrite_welcome(body: bytes) -> bytes:
    try:
        data = json.loads(body.decode("utf-8"))
    except Exception:
        return body
    try:
        for grp in data["gameListInfo"]["gameListInfo"]:
            for blk in grp.get("BlockListInfo", []):
                if REWRITE_STATUS:
                    blk["Status"] = "unhindered"
                for gate in blk.get("GateListInfo", []):
                    log({"kind": "welcome-rewrite", "server": blk.get("BlockTitle"),
                         "old": f'{gate.get("Ip")}:{gate.get("Port")}'})
                    gate["Ip"] = "127.0.0.1"
                    gate["Port"] = GATE_LISTEN[1]
                    if REWRITE_STATUS:
                        gate["Status"] = "unhindered"
    except Exception as e:
        log({"kind": "error", "msg": f"rewrite welcome: {e}"})
    return json.dumps(data, ensure_ascii=False).encode("utf-8")


def handle_http(conn: socket.socket) -> None:
    try:
        f = conn.makefile("rb")
        line = f.readline().decode("latin-1").strip()
        if not line:
            conn.close()
            return
        parts = line.split()
        method, path = parts[0], parts[1] if len(parts) > 1 else "/"
        headers = {}
        while True:
            h = f.readline().decode("latin-1").strip()
            if not h:
                break
            k, _, v = h.partition(":")
            headers[k.strip()] = v.strip()
        length = int(headers.get("Content-Length", "0") or 0)
        body = f.read(length) if length else b""
        # path co the la URL tuyet doi
        if path.startswith("http://"):
            path = "/" + path.split("/", 3)[3] if path.count("/") >= 3 else "/"
        log({"kind": "http-req", "method": method, "path": path,
             "len": len(body), "body": body.decode("latin-1")[:200]})
        c = http.client.HTTPConnection(REAL_SHELL_HOST, REAL_SHELL_PORT, timeout=15)
        hdrs = {k: v for k, v in headers.items() if k.lower() not in ("host", "connection")}
        c.request(method, path, body=body, headers=hdrs)
        r = c.getresponse()
        data = r.read()
        c.close()
        if path.split("?")[0].endswith("/welcome"):
            data = rewrite_welcome(data)
        log({"kind": "http-resp", "path": path, "status": r.status,
             "len": len(data), "body": data.decode("latin-1")[:300]})
        out = [f"HTTP/1.1 {r.status} {r.reason}"]
        for k, v in r.getheaders():
            if k.lower() in ("transfer-encoding", "connection", "content-length"):
                continue
            out.append(f"{k}: {v}")
        out.append(f"Content-Length: {len(data)}")
        out.append("Connection: close")
        conn.sendall(("\r\n".join(out) + "\r\n\r\n").encode("latin-1") + data)
    except Exception as e:
        log({"kind": "error", "msg": f"http: {e}"})
    finally:
        try:
            conn.close()
        except Exception:
            pass


# ---------------- TCP proxy + frame tap ----------------

def recv_frame(buf: bytes):
    """Tach 1 frame (len,op,payload) tu buf. Tra (frame_bytes, rest) hoac (None, buf)."""
    if len(buf) < 4:
        return None, buf
    ln = struct.unpack_from("<H", buf, 0)[0]
    if ln < 4 or ln > 0xFFFF:
        return None, buf
    if len(buf) < ln:
        return None, buf
    return buf[:ln], buf[ln:]


class Tap:
    """Theo doi key + giai ma op7 theo 1 chieu."""

    def __init__(self, direction: str):
        self.dir = direction
        self.key = None
        self.hello_key = None

    def feed(self, data: bytes, buf: bytes):
        buf += data
        while True:
            fr, buf = recv_frame(buf)
            if fr is None:
                return buf
            ln, op = struct.unpack_from("<HH", fr, 0)
            payload = fr[4:]
            log({"kind": "frame", "dir": self.dir, "op": op, "len": ln, "hex": hx(fr)})
            if op == 8 and len(fr) == 24:
                # hello: s2c key = 16 byte dau frame; c2s key = [4:16]+[0:4] (khac chieu)
                if self.dir == "s2c":
                    self.key = bytearray(fr[:16])
                else:
                    self.key = bytearray(fr[4:16] + fr[0:4])
                log({"kind": "key", "dir": self.dir, "hex": hx(bytes(self.key))})
            elif op == 7 and self.key is not None:
                # c2s: msg bat dau o payload[4] (key tu 0). s2c: ca payload, msg o [4]
                body = payload if self.dir == "s2c" else payload[4:]
                plain = xor_msg(body, bytes(self.key))
                msg = plain[4:] if self.dir == "s2c" else plain
                if len(msg) >= 4:
                    size, ty = struct.unpack_from("<HH", msg, 0)
                    log({"kind": "msg", "dir": self.dir, "type": ty, "size": size,
                         "hex": hx(msg)})
                # tien hoa key
                step = 0 if self.dir == "s2c" else 4
                for i in range(16):
                    self.key[i] = (self.key[i] + i + step) & 0xFF


def relay(src: socket.socket, dst: socket.socket, tap: Tap, tag: str) -> None:
    buf = b""
    try:
        while True:
            data = src.recv(65536)
            if not data:
                break
            buf = tap.feed(data, buf)
            dst.sendall(data)
    except Exception:
        pass
    finally:
        for s in (src, dst):
            try:
                s.shutdown(socket.SHUT_RDWR)
            except Exception:
                pass
            try:
                s.close()
            except Exception:
                pass


# ---------------- gate proxy (rewrite 0x0208) ----------------

game_target = {"addr": None}


def gate_session(client: socket.socket) -> None:
    try:
        up = socket.create_connection(REAL_GATE, timeout=10)
    except Exception as e:
        log({"kind": "error", "msg": f"gate connect: {e}"})
        client.close()
        return
    log({"kind": "connect", "to": f"{REAL_GATE[0]}:{REAL_GATE[1]}"})
    key = {"k": None}

    def c2s():
        relay(client, up, Tap("c2s"), "c2s")

    def s2c():
        buf = b""
        try:
            while True:
                data = up.recv(65536)
                if not data:
                    break
                buf += data
                out = b""
                while True:
                    fr, rest = recv_frame(buf)
                    if fr is None:
                        buf = rest
                        break
                    buf = rest
                    ln, op = struct.unpack_from("<HH", fr, 0)
                    payload = fr[4:]
                    log({"kind": "frame", "dir": "s2c", "op": op, "len": ln, "hex": hx(fr)})
                    if op == 8 and len(fr) == 24:
                        key["k"] = bytearray(fr[:16])
                        out += fr
                        continue
                    if op == 7 and key["k"] is not None:
                        plain = bytearray(xor_msg(payload, bytes(key["k"])))
                        valid = False
                        if len(plain) >= 8:
                            checksum, size, ty = struct.unpack_from("<IHH", plain, 0)
                            msg = plain[4:]
                            valid = (size + 8 == ln and (sum(msg) & 0xFFFFFFFF) == checksum)
                            log({"kind": "msg", "dir": "s2c", "type": ty, "size": size,
                                 "valid": valid, "hex": hx(bytes(msg))})
                            if ty == 0x0208 and size >= 18:
                                ip = msg[8:12]
                                port = struct.unpack_from("<H", msg, 16)[0]
                                log({"kind": "game-addr", "ip": ".".join(map(str, ip)),
                                     "port": port})
                                game_target["addr"] = (".".join(map(str, ip)), port)
                                # rewrite: ip -> 127.0.0.1, port -> GAME_LISTEN[1]
                                msg[8:12] = bytes([127, 0, 0, 1])
                                struct.pack_into("<H", msg, 16, GAME_LISTEN[1])
                                struct.pack_into("<I", plain, 0, sum(msg) & 0xFFFFFFFF)
                        # ma hoa lai bang key hien tai (khong doi bytes neu khong rewrite)
                        fr = fr[:4] + xor_msg(bytes(plain), bytes(key["k"]))
                        if valid:
                            for i in range(16):
                                key["k"][i] = (key["k"][i] + i) & 0xFF
                    out += fr
                if out:
                    client.sendall(out)
        except Exception as e:
            log({"kind": "error", "msg": f"s2c: {e}"})
        finally:
            for s in (client, up):
                try:
                    s.close()
                except Exception:
                    pass

    t = threading.Thread(target=c2s, daemon=True)
    t.start()
    s2c()


def game_session(client: socket.socket) -> None:
    addr = game_target["addr"]
    if not addr:
        log({"kind": "error", "msg": "game: chua biet dia chi game server"})
        client.close()
        return
    try:
        up = socket.create_connection(addr, timeout=10)
    except Exception as e:
        log({"kind": "error", "msg": f"game connect {addr}: {e}"})
        client.close()
        return
    log({"kind": "connect", "to": f"{addr[0]}:{addr[1]}"})
    threading.Thread(target=relay, args=(client, up, Tap("c2s"), "game-c2s"), daemon=True).start()
    relay(up, client, Tap("s2c"), "game-s2c")


def serve(listen_addr, handler) -> None:
    srv = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
    srv.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEADDR, 1)
    srv.bind(listen_addr)
    srv.listen(8)
    log({"kind": "listen", "addr": f"{listen_addr[0]}:{listen_addr[1]}"})
    while True:
        conn, peer = srv.accept()
        log({"kind": "accept", "addr": f"{listen_addr[0]}:{listen_addr[1]}", "peer": str(peer)})
        threading.Thread(target=handler, args=(conn,), daemon=True).start()


def main() -> int:
    global _fh
    import os
    try:
        sys.stdout.reconfigure(encoding="utf-8", errors="replace")
    except Exception:
        pass
    os.makedirs(LOG_DIR, exist_ok=True)
    _fh = open(LOG_PATH, "w", encoding="utf-8")
    log({"kind": "start", "real_gate": f"{REAL_GATE[0]}:{REAL_GATE[1]}",
         "real_shell": f"{REAL_SHELL_HOST}:{REAL_SHELL_PORT}"})
    threading.Thread(target=serve, args=(SHELL_LISTEN, handle_http), daemon=True).start()
    threading.Thread(target=serve, args=(GATE_LISTEN, gate_session), daemon=True).start()
    threading.Thread(target=serve, args=(GAME_LISTEN, game_session), daemon=True).start()
    while True:
        time.sleep(1)


if __name__ == "__main__":
    sys.exit(main())
