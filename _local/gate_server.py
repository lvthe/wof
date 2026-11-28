# -*- coding: utf-8 -*-
"""Dummy gate TCP cho WOF (MJSG 2.0.249.1).

Mo phong hanh vi gate that:
  - server noi truoc: gui ngay 24 byte hello khi client connect
  - log toan bo packet C2S/S2C dang hex + len + opcode

Frame: u16 len (LE, tinh ca header) | u16 opcode (LE) | payload

Chay:  python gate_server.py [--port 7753]
Log :  _local/logs/gate.log
"""
import argparse
import os
import socket
import struct
from datetime import datetime

HERE = os.path.dirname(os.path.abspath(__file__))
LOG_DIR = os.path.join(HERE, "logs")
LOG_FILE = os.path.join(LOG_DIR, "gate.log")

# Mot mau hello cua build 2.0.249.1 (do live 2026-11-28).
# LUU Y: gate that sinh payload KHAC NHAU moi ket noi; day chi la 1 mau co dinh
# du de test loopback. Phan co dinh: len=0x18, op=0x0008, "02 00", byte 17..19 = 00 00 00.
#   len=0x0018 | op=0x0008 | 02 00 | "dx193.199:8095\0" | 01 01 00
HELLO = bytes.fromhex("18000800020064783139332e3139393a3830393500010100")

# Hello cu (214.7) - chi de tham chieu, khong dung:
# HELLO_OLD = bytes.fromhex("1800080001009c0a7045000001000000ffffffff0101010c")


def log(line: str) -> None:
    os.makedirs(LOG_DIR, exist_ok=True)
    ts = datetime.now().strftime("%Y-%m-%d %H:%M:%S.%f")[:-3]
    text = f"[{ts}] {line}"
    print(text, flush=True)
    with open(LOG_FILE, "a", encoding="utf-8") as f:
        f.write(text + "\n")


def describe(data: bytes) -> str:
    if len(data) >= 4:
        ln, op = struct.unpack_from("<HH", data, 0)
        return f"len={ln} op=0x{op:04x}"
    return f"short({len(data)}B)"


def serve(host: str, port: int):
    srv = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
    srv.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEADDR, 1)
    srv.bind((host, port))
    srv.listen(8)
    log(f"GATE listening on {host}:{port}")
    while True:
        conn, addr = srv.accept()
        log(f"CONNECT {addr}")
        try:
            conn.sendall(HELLO)
            log(f"S2C hello {HELLO.hex()}  ({describe(HELLO)}, {len(HELLO)}B)")
            conn.settimeout(300)
            while True:
                data = conn.recv(65536)
                if not data:
                    log(f"CLOSE {addr} (peer closed)")
                    break
                log(f"C2S {len(data)}B {describe(data)} {data.hex()}")
        except socket.timeout:
            log(f"TIMEOUT {addr}")
        except Exception as e:
            log(f"ERROR {addr} {e!r}")
        finally:
            try:
                conn.close()
            except Exception:
                pass


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--host", default="127.0.0.1")
    ap.add_argument("--port", type=int, default=7753)
    a = ap.parse_args()
    serve(a.host, a.port)


if __name__ == "__main__":
    main()
