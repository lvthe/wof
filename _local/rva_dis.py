# -*- coding: utf-8 -*-
"""Disassemble a RVA range from the runtime dump (offset == RVA).

Usage:  python -I dis.py 0x80CB00 0x80D010
        python -I dis.py 0x80CC4A --lines 120
"""
import sys

from capstone import CS_ARCH_X86, CS_MODE_64, Cs

BIN = r"D:\WOF\_local\dump\wof_x64_runtime.bin"
BASE = 0x140000000


def main(argv: list[str]) -> int:
    if not argv:
        print(__doc__)
        return 2
    start = int(argv[0], 0)
    if len(argv) > 2 and argv[1] == "--lines":
        n = int(argv[2], 0)
        data_end = start + 16 * n
    elif len(argv) > 1:
        data_end = int(argv[1], 0)
    else:
        data_end = start + 0x200
    raw = open(BIN, "rb").read()
    code = raw[start:data_end]
    md = Cs(CS_ARCH_X86, CS_MODE_64)
    md.detail = False
    for ins in md.disasm(code, BASE + start):
        print(f"{ins.address - BASE:08X}  {ins.bytes.hex():<22} {ins.mnemonic:<8} {ins.op_str}")
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
