# -*- coding: utf-8 -*-
"""Doi ShellConfig.json giua server that va proxy local (tu dong backup).

Usage:
  python -I set_shell.py --local    # tro 4 URL wofshell -> 127.0.0.1:8101 (giu urlTimeStamp that)
  python -I set_shell.py --real     # tra ve server that
  python -I set_shell.py --show
"""
import json
import os
import shutil
import sys
from datetime import datetime

CFG = r"D:\WOF\ShellConfig.json"
BAK_DIR = r"D:\WOF\_backup"
REAL_HOST = "http://wofshell.ruiwoo.cn:8101"
LOCAL_HOST = "http://127.0.0.1:8101"
KEYS = ("urlRuntime", "urlLogin", "urlChickVersion", "urlRefreshCaptchimg")


def load() -> dict:
    with open(CFG, encoding="utf-8") as f:
        return json.load(f)


def save(d: dict) -> None:
    os.makedirs(BAK_DIR, exist_ok=True)
    stamp = datetime.now().strftime("%Y%m%d-%H%M%S")
    bak = os.path.join(BAK_DIR, f"ShellConfig.{stamp}.json")
    shutil.copy2(CFG, bak)
    with open(CFG, "w", encoding="utf-8") as f:
        json.dump(d, f, ensure_ascii=False, indent=2)
    print(f"backup -> {bak}")


def main(argv: list[str]) -> int:
    if not argv or argv[0] not in ("--local", "--real", "--show"):
        print(__doc__)
        return 2
    d = load()
    if argv[0] == "--show":
        print(json.dumps(d, ensure_ascii=False, indent=2))
        return 0
    target = LOCAL_HOST if argv[0] == "--local" else REAL_HOST
    for k in KEYS:
        if k in d:
            # giu nguyen path, chi doi host
            path = d[k].split("/", 3)[3] if d[k].count("/") >= 3 else ""
            d[k] = f"{target}/{path}"
    save(d)
    print(json.dumps({k: d.get(k) for k in KEYS + ("urlTimeStamp",)}, ensure_ascii=False, indent=2))
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
