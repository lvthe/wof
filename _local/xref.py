# -*- coding: utf-8 -*-
"""Find call/jmp targets (rel32) referencing an RVA in the runtime dump.

Usage: python -I xref.py 0x80D050 [--jmp]
Prints call sites (RVA) whose rel32 target equals the given RVA.
"""
import struct
import sys

BIN = r"D:\WOF\_local\dump\wof_x64_runtime.bin"
BASE = 0x140000000


def main(argv: list[str]) -> int:
    if not argv:
        print(__doc__)
        return 2
    target = int(argv[0], 0)
    raw = open(BIN, "rb").read()
    hits = []
    pos = 0
    while True:
        i = raw.find(b"\xe8", pos)
        if i < 0 or i + 5 > len(raw):
            break
        rel = struct.unpack_from("<i", raw, i + 1)[0]
        dst = i + 5 + rel
        if dst == target:
            hits.append(("call", i))
        pos = i + 1
    for kind, at in hits:
        print(f"{kind} at RVA 0x{at:08X}")
    print(f"-- {len(hits)} hits for 0x{target:08X}")
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
