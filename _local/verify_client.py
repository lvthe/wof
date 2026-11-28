# -*- coding: utf-8 -*-
"""Kiem tra trang thai client WOF: version + MD5 so voi Version.json.

Chay: python verify_client.py
"""
import hashlib
import json
import os
import sys

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))


def md5(path: str) -> str:
    h = hashlib.md5()
    with open(path, "rb") as f:
        for chunk in iter(lambda: f.read(1 << 20), b""):
            h.update(chunk)
    return h.hexdigest().upper()


def read_version_ini() -> str:
    path = os.path.join(ROOT, "Version.ini")
    with open(path, encoding="utf-8", errors="replace") as f:
        for line in f:
            if line.lower().startswith("version="):
                return line.split("=", 1)[1].strip()
    return "?"


def main() -> int:
    print(f"root: {ROOT}")
    print(f"Version.ini : {read_version_ini()}")

    vpath = os.path.join(ROOT, "Version.json")
    with open(vpath, encoding="utf-8-sig") as f:
        v = json.load(f)
    print(f"Version.json: {v.get('Version')}")

    ok = True
    for name, expected in v.get("Files", {}).items():
        p = os.path.join(ROOT, name)
        if not os.path.exists(p):
            print(f"  {name:<14} MISSING")
            ok = False
            continue
        actual = md5(p)
        good = actual == expected.upper()
        print(f"  {name:<14} {'OK' if good else 'MISMATCH'}  {actual}")
        ok = ok and good

    print("\n=> client " + ("sach, dung ban da freeze" if ok else "KHONG khop Version.json"))
    return 0 if ok else 1


if __name__ == "__main__":
    sys.exit(main())
