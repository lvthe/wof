# -*- coding: utf-8 -*-
"""Test offline luong login gia cua gate (khong can chay client that).

Gia lap client: hello (op8) -> login op7 (type 0x0222) -> doc 0x0208 -> doc 0x0302.
Kiem tra ca key tien hoa (key[i] += i) o message thu 2.

Chay:  python -I test_login_flow.py [--gate 127.0.0.1:7753]
"""
import socket
import struct
import sys
import time

GATE = ("127.0.0.1", 7753)
if "--gate" in sys.argv:
    i = sys.argv.index("--gate")
    host, port = sys.argv[i + 1].rsplit(":", 1)
    GATE = (host, int(port))

CLIENT_HELLO_PAYLOAD = bytes.fromhex("d98fd52af0667a0c000000003061ff0900000000")  # 20B mau


def recv_exact(s: socket.socket, n: int) -> bytes:
    buf = b""
    while len(buf) < n:
        chunk = s.recv(n - len(buf))
        if not chunk:
            raise EOFError("gate dong ket noi")
        buf += chunk
    return buf


def recv_frame(s: socket.socket) -> tuple[int, bytes]:
    head = recv_exact(s, 4)
    ln, op = struct.unpack("<HH", head)
    return op, recv_exact(s, ln - 4)


def xor(data: bytes, key: bytes) -> bytes:
    return bytes(b ^ key[i % 16] for i, b in enumerate(data))


def evolve(key: bytearray) -> None:
    for i in range(16):
        key[i] = (key[i] + i) & 0xFF


def parse_msg(payload: bytes, key: bytes, label: str) -> bytes:
    """Giai ma payload s2c (ca khoi checksum+msg) va kiem tra."""
    plain = xor(payload, key)
    csum = struct.unpack_from("<I", plain, 0)[0]
    msg = plain[4:]
    size, mtype = struct.unpack_from("<HH", msg, 0)
    computed = sum(msg) & 0xFFFFFFFF
    ok = csum == computed and size == len(msg)
    print(f"[{label}] len={len(payload)+4} checksum=0x{csum:08X} "
          f"computed=0x{computed:08X} size={size} type=0x{mtype:04X} "
          f"{'OK' if ok else 'SAI'}")
    print(f"    msg = {msg.hex()}")
    return msg


def main() -> int:
    s = socket.create_connection(GATE, timeout=5)
    s.settimeout(8)
    op, hello = recv_frame(s)
    print(f"[s2c hello] op={op} {hello.hex()}")

    # key s2c = 16 byte DAU TIEN cua ca frame hello (ke ca len/op)
    s2c = bytearray(struct.pack("<HH", 4 + len(hello), op) + hello[:12])

    # client hello: op 8, len 24
    chello = struct.pack("<HH", 24, 8) + CLIENT_HELLO_PAYLOAD
    s.sendall(chello)
    c2s = bytearray(chello[4:16] + chello[0:4])

    # login message: size 63, type 0x0222, "dev-token"
    msg = struct.pack("<HH", 63, 0x0222) + bytes.fromhex("45b39900") + b"dev-token"
    msg += b"\x00" * (63 - len(msg) - 1) + b"\x08"
    assert len(msg) == 63, len(msg)
    csum = sum(msg) & 0xFFFFFFFF
    # Client that: checksum de nguyen 4 byte dau, msg ma hoa bang key tu chi so 0
    enc = xor(msg, bytes(c2s))
    payload = struct.pack("<I", csum) + enc
    frame = struct.pack("<HH", 4 + len(payload), 7) + payload
    s.sendall(frame)
    print(f"[c2s] login frame {frame.hex()}")

    # message 1: 0x0208
    op, p1 = recv_frame(s)
    m1 = parse_msg(p1, bytes(s2c), "msg1 (0x0208)")
    evolve(s2c)
    if len(m1) >= 18:
        ip = ".".join(str(b) for b in m1[8:12])
        port = struct.unpack_from("<H", m1, 16)[0]
        print(f"    game server = {ip}:{port}")

    # message 2: 0x0302 (key da tien hoa)
    op, p2 = recv_frame(s)
    m2 = parse_msg(p2, bytes(s2c), "msg2 (0x0302, key tien hoa)")

    # message 3 (neu co) — van dung key tien hoa tiep
    try:
        s.settimeout(4)
        op, p3 = recv_frame(s)
        evolve(s2c)
        parse_msg(p3, bytes(s2c), "msg3 (key tien hoa lan 2)")
    except (socket.timeout, EOFError):
        print("[msg3] khong co (ok)")

    s.close()
    return 0


if __name__ == "__main__":
    sys.exit(main())
