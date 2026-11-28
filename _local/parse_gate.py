# -*- coding: utf-8 -*-
"""Doc log JSONL cua gate, in timeline gon: ket noi / op7 da giai ma (size/type) / flow.

Usage: python -I parse_gate.py logs\\gate-run5.jsonl [--full]
"""
import json
import sys

path = sys.argv[1] if len(sys.argv) > 1 else r"logs\gate-run5.jsonl"
full = "--full" in sys.argv
for line in open(path, encoding="utf-8"):
    try:
        o = json.loads(line)
    except ValueError:
        continue
    k = o.get("kind")
    peer = o.get("peer", "")
    tag = peer.rsplit(":", 1)[-1]
    if k == "frame":
        h = o.get("hex", "")
        print(f"[{tag}] {o.get('dir')} frame op={o.get('op')} len={o.get('len')} {h if full else h[:48]}")
    elif k == "plain":
        h = o.get("msg", "")
        if len(h) >= 8:
            size = int.from_bytes(bytes.fromhex(h[0:4]), "little")
            ty = int.from_bytes(bytes.fromhex(h[4:8]), "little")
            print(f"[{tag}] op7 plain size={size} type=0x{ty:04X}")
            print(f"        {h[8:8 + 80]}")
        else:
            print(f"[{tag}] plain {h}")
    elif k in ("flow", "open", "close", "error", "key"):
        print(f"[{tag}] {k}: {o.get('msg', '')}")
