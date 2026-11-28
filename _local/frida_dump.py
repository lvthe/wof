# -*- coding: utf-8 -*-
"""Dump module Wof_x64.exe tu RAM (sau khi Themida unpack) de phan tich offline.

Chay ELEVATED, trong khi game dang chay:
    D:\\WOF\\_local\\frida_dump.bat

Ket qua:
    D:\\WOF\\_local\\dump\\wof_x64_runtime.bin   (code da unpack)
    D:\\WOF\\_local\\dump\\info.json             (base, size, path)
"""
import json
import os
import sys
import time

import frida

OUT_DIR = r"D:\WOF\_local\dump"
BIN = os.path.join(OUT_DIR, "wof_x64_runtime.bin")
INFO = os.path.join(OUT_DIR, "info.json")
PROCESS = "Wof_x64.exe"

SCRIPT = r"""
var target = null;
Process.enumerateModules().forEach(function (m) {
  if (m.name.toLowerCase() === "wof_x64.exe") target = m;
});
if (target === null) {
  send({kind: "error", msg: "khong thay module Wof_x64.exe"});
} else {
  send({kind: "info", base: target.base.toString(), size: target.size,
        path: target.path, name: target.name,
        rva: { send: "0x80C4AB", send2: "0x80C713", recv: "0x80D78C", recv2: "0x80DA53" }});
  var CH = 512 * 1024;
  for (var off = 0; off < target.size; off += CH) {
    var n = Math.min(CH, target.size - off);
    try {
      var buf = target.base.add(off).readByteArray(n);
      send({kind: "chunk", off: off}, buf);
    } catch (e) {
      send({kind: "chunkerr", off: off, msg: "" + e});
    }
  }
  send({kind: "done"});
}
"""


def main() -> int:
    os.makedirs(OUT_DIR, exist_ok=True)
    dev = frida.get_local_device()
    pid = None
    for p in dev.enumerate_processes():
        if p.name.lower() == PROCESS.lower():
            pid = p.pid
    if pid is None:
        print(f"khong thay {PROCESS} dang chay")
        return 2
    print(f"attach pid={pid}")
    session = dev.attach(pid)
    script = session.create_script(SCRIPT)
    state = {"size": 0, "base": None, "path": None}
    fh = open(BIN, "wb")

    def on_message(msg, data):
        try:
            if msg["type"] != "send":
                return
            p = msg["payload"]
            kind = p.get("kind")
            if kind == "info":
                state["base"] = p["base"]
                state["size"] = p["size"]
                state["path"] = p.get("path")
                print(f"module base={p['base']} size={p['size']} path={p.get('path')}")
            elif kind == "chunk":
                if data is None:
                    print(f"  chunk off={p['off']} khong co data")
                    return
                fh.seek(p["off"])
                fh.write(data)
                done = p["off"] + len(data)
                state["done"] = done
                print(f"  dumped {done // 1024} KB", flush=True)
            elif kind == "chunkerr":
                print(f"  doc loi tai off={p['off']}: {p['msg']}")
            elif kind == "done":
                print("DUMP XONG")
                json.dump(state, open(INFO, "w", encoding="utf-8"), ensure_ascii=False, indent=2)
                fh.close()
            elif kind == "error":
                print("LOI:", p["msg"])
        except Exception as e:
            print("msg error:", e, msg)

    script.on("message", on_message)
    script.load()
    while True:
        time.sleep(0.5)
        if fh.closed:
            break
    return 0


if __name__ == "__main__":
    sys.exit(main())
