# -*- coding: utf-8 -*-
"""Tim moi lenh truy cap RIP-relative toi 1 RVA (quet tuyen tinh .text bang capstone).

Usage: python -I xref_rip.py 0x1BA3CDC
"""
import struct
import sys

from capstone import CS_ARCH_X86, CS_MODE_64, Cs
from capstone.x86 import X86_OP_MEM, X86_REG_RIP

BIN = r"D:\WOF\_local\dump\wof_x64_runtime.bin"
BASE = 0x140000000
TEXT_START = 0x1000
TEXT_END = 0x141AABF


def main(argv: list[str]) -> int:
    if not argv:
        print(__doc__)
        return 2
    target = int(argv[0], 0)
    raw = open(BIN, "rb").read()[TEXT_START:TEXT_END]
    md = Cs(CS_ARCH_X86, CS_MODE_64)
    md.detail = True
    md.skipdata = True  # tiep tuc qua byte khong decode duoc
    n = 0
    last = 0
    for ins in md.disasm(raw, BASE + TEXT_START):
        n += 1
        last = ins.address - BASE
        try:
            ops = ins.operands
        except Exception:
            continue
        if len(ops) == 0:
            continue
        for op in ops:
            if op.type == X86_OP_MEM and op.mem.base == X86_REG_RIP:
                addr = ins.address - BASE + ins.size + op.mem.disp
                if addr == target:
                    print(f"{ins.address - BASE:08X}  {ins.mnemonic} {ins.op_str}")
                    break
    print(f"-- {n} instr, den 0x{last:X}")
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
