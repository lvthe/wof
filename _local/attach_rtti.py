# -*- coding: utf-8 -*-
"""Attach client dang chay, doc RTTI cua cac object theo dia chi (heap) -> ten class.

Chay ELEVATED. Ket qua: logs/rtti.log
Dung: python attach_rtti.py 0x5869bc0 0x586a390
"""
import json
import sys
import time
from datetime import datetime

import frida

LOG = r"D:\WOF\_local\logs\rtti.log"
PROCESS = "Wof_x64.exe"

SCRIPT = r"""
var base = Process.findModuleByName("Wof_x64.exe").base;
function readName(locatorPtr) {
  try {
    // MSVC x64: locator + 0x0C = RVA to TypeDescriptor
    var rva = locatorPtr.add(0x0C).readU32();
    var td = base.add(rva);
    var namePtr = td.add(0x10);
    return namePtr.readUtf8String();
  } catch (e) { return "err:" + e; }
}
var addrs = ADDRS;
for (var i = 0; i < addrs.length; i++) {
  var obj = ptr(addrs[i]);
  try {
    var vt = obj.readPointer();
    var loc = vt.sub(8).readPointer();
    var nm = readName(loc);
    send({kind: "rtti", obj: obj.toString(), vt: vt.toString(),
          locator: loc.toString(), name: nm});
  } catch (e) {
    send({kind: "error", msg: "obj " + addrs[i] + ": " + e});
  }
}
send({kind: "done"});
"""


def main() -> int:
    addrs = sys.argv[1:] or ["0x5869bc0", "0x586a390"]
    dev = frida.get_local_device()
    pid = None
    for p in dev.enumerate_processes():
        if p.name.lower() == PROCESS.lower():
            pid = p.pid
    if pid is None:
        print(f"khong thay {PROCESS}")
        return 2
    script_src = SCRIPT.replace("ADDRS", json.dumps(addrs))
    out = []
    with open(LOG, "w", encoding="utf-8") as fh:
        def on_msg(m, d):
            m["t"] = datetime.now().strftime("%H:%M:%S.%f")[:-3]
            line = json.dumps(m, ensure_ascii=False)
            print(line, flush=True)
            fh.write(line + "\n")
            fh.flush()
            out.append(m)
        session = dev.attach(pid)
        script = session.create_script(script_src)
        script.on("message", on_msg)
        script.load()
        t0 = time.time()
        while time.time() - t0 < 30:
            if any(x.get("payload", {}).get("kind") == "done" for x in out):
                break
            time.sleep(0.3)
    return 0


if __name__ == "__main__":
    sys.exit(main())
