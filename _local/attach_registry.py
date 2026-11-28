# -*- coding: utf-8 -*-
"""Attach vao client dang chay, tim object registry handler world (vtable RVA 0x14CA7C0),
dump danh sach handler pointer (vector tai +0x178/+0x180).

Chay ELEVATED. Ket qua: logs/registry.log
"""
import json
import sys
import time
from datetime import datetime

import frida

LOG = r"D:\WOF\_local\logs\registry.log"
PROCESS = "Wof_x64.exe"

SCRIPT = r"""
var mod = Process.findModuleByName("Wof_x64.exe");
if (mod === null) { send({kind: "error", msg: "khong thay module"}); }
else {
  var base = mod.base;
  var vt = base.add(0x14CA7C0);
  // pattern = dia chi vtable (little-endian), KHONG phai entry dau
  var hex = vt.toString().replace("0x", "");
  while (hex.length < 16) hex = "0" + hex;
  var parts = [];
  for (var i = 15; i > 0; i -= 2) parts.push(hex.substr(i - 1, 2));
  var pat = parts.join(" ");
  send({kind: "info", msg: "vtable " + vt + " pattern " + pat});

  var found = [];
  var ranges = Process.enumerateRanges("rw-");
  send({kind: "info", msg: "scan " + ranges.length + " vung rw-"});
  for (var k = 0; k < ranges.length; k++) {
    var r = ranges[k];
    if (r.size > 256 * 1024 * 1024) continue;
    try {
      var hits = Memory.scanSync(r.base, r.size, pat);
      for (var j = 0; j < hits.length; j++) found.push(hits[j].address);
    } catch (e) {}
  }
  send({kind: "objs", n: found.length, addrs: found.map(function (a) { return a.toString(); })});

  for (var i = 0; i < found.length; i++) {
    var o = found[i];
    try {
      var begin = o.add(0x178).readPointer();
      var end = o.add(0x180).readPointer();
      var n = end.sub(begin).toInt32() / 8;
      if (n < 0 || n > 200) { send({kind: "obj", addr: o.toString(), n: n, note: "bo qua"}); continue; }
      var arr = new Array(n);
      for (var j = 0; j < n; j++) arr[j] = begin.add(j * 8).readPointer().toString();
      send({kind: "obj", addr: o.toString(), n: n, ptrs: arr});
    } catch (e) { send({kind: "error", msg: "obj " + o + ": " + e}); }
  }
  send({kind: "done"});
}
"""


def log(obj: dict, fh) -> None:
    obj["t"] = datetime.now().strftime("%H:%M:%S.%f")[:-3]
    line = json.dumps(obj, ensure_ascii=False)
    print(line, flush=True)
    fh.write(line + "\n")
    fh.flush()


def main() -> int:
    dev = frida.get_local_device()
    pid = None
    for p in dev.enumerate_processes():
        if p.name.lower() == PROCESS.lower():
            pid = p.pid
    if pid is None:
        print(f"khong thay {PROCESS} dang chay")
        return 2
    with open(LOG, "w", encoding="utf-8") as fh:
        log({"kind": "start", "pid": pid}, fh)
        session = dev.attach(pid)
        script = session.create_script(SCRIPT)
        done = {"v": False}
        script.on("message", lambda m, d: (log(m, fh), done.update(v=json.loads(json.dumps(m)).get("payload", {}).get("kind") == "done")))
        script.load()
        t0 = time.time()
        while not done["v"] and time.time() - t0 < 120:
            time.sleep(0.5)
        log({"kind": "end"}, fh)
    return 0


if __name__ == "__main__":
    sys.exit(main())
