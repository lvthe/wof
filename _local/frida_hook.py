# -*- coding: utf-8 -*-
"""Hook WS2_32 send/recv cua Wof_x64.exe de dump traffic + call stack.

Chay ELEVATED (client chay elevated):
    D:\\WOF\\_local\\frida_run.bat

Ket qua: D:\\WOF\\_local\\logs\\frida.log (JSONL) + in ra console.
"""
import json
import os
import sys
import time
from datetime import datetime

import frida

LOG = r"D:\WOF\_local\logs\frida.log"
PROCESS = "Wof_x64.exe"

ROOT = r"D:\WOF"
EXE = ROOT + r"\Wof_x64.exe"
# args lay tu probe.log (launcher truyen):
# exe MJSG <serverId> <ip> <port> <gameTitle> <blockTitle> <token> <username>
ARGV = [EXE, "MJSG", "1", "127.0.0.1", "7753", "名将三国", "浴火重生", "dev-token", "admin"]

SCRIPT = r"""
function resolve(mod, name) {
  try { return Module.getExportByName(mod, name); }
  catch (e) {
    try { return Module.getGlobalExportByName(name); }
    catch (e2) { return null; }
  }
}

function hexOf(p, n) {
  if (n <= 0 || p.isNull()) return "";
  var lim = Math.min(n, 2048);
  var bytes = new Uint8Array(p.readByteArray(lim));
  var s = "";
  for (var i = 0; i < bytes.length; i++) {
    s += ("0" + bytes[i].toString(16)).slice(-2);
  }
  if (n > lim) s += "...";
  return s.toUpperCase();
}

function stack(ctx) {
  try {
    return Thread.backtrace(ctx, Backtracer.ACCURATE)
      .map(DebugSymbol.fromAddress).slice(0, 8).join(" | ");
  } catch (e) { return ""; }
}

function hookSend(name) {
  var fn = resolve("ws2_32.dll", name);
  if (fn === null) { send({kind: "warn", msg: "khong tim thay " + name}); return; }
  Interceptor.attach(fn, {
    onEnter: function (args) {
      var len = args[2].toInt32();
      if (len > 0) {
        send({kind: "frame", dir: "c2s", fn: name, len: len,
              hex: hexOf(args[1], len), bt: stack(this.context)});
      }
    }
  });
  send({kind: "info", msg: "hooked " + name});
}

function hookRecv(name) {
  var fn = resolve("ws2_32.dll", name);
  if (fn === null) { send({kind: "warn", msg: "khong tim thay " + name}); return; }
  Interceptor.attach(fn, {
    onEnter: function (args) { this.buf = args[1]; this.len = args[2].toInt32(); },
    onLeave: function (ret) {
      var n = ret.toInt32();
      if (n > 0) {
        send({kind: "frame", dir: "s2c", fn: name, len: n,
              hex: hexOf(this.buf, n), bt: stack(this.context)});
      }
    }
  });
  send({kind: "info", msg: "hooked " + name});
}

function wsabufHex(bufs, cnt, total, dir) {
  var parts = [], got = 0;
  for (var i = 0; i < cnt; i++) {
    var b = bufs.add(i * 16);
    var len = b.readU32();
    var ptr = b.add(8).readPointer();
    var take = Math.min(len, total - got);
    parts.push(hexOf(ptr, take));
    got += take;
    if (got >= total) break;
  }
  return parts.join("");
}

function hookWSASend(name) {
  var fn = resolve("ws2_32.dll", name);
  if (fn === null) { send({kind: "warn", msg: "khong thay " + name}); return; }
  Interceptor.attach(fn, {
    onEnter: function (args) {
      this.bufs = args[1]; this.cnt = args[2].toInt32(); this.out = args[3];
    },
    onLeave: function (ret) {
      if (ret.toInt32() !== 0 || this.out.isNull()) return;
      var n = this.out.readU32();
      if (n <= 0) return;
      send({kind: "frame", dir: "c2s", fn: name, len: n,
            hex: wsabufHex(this.bufs, this.cnt, n, "c2s"),
            bt: stack(this.context)});
    }
  });
  send({kind: "info", msg: "hooked " + name});
}

function hookWSARecv(name) {
  var fn = resolve("ws2_32.dll", name);
  if (fn === null) { send({kind: "warn", msg: "khong thay " + name}); return; }
  Interceptor.attach(fn, {
    onEnter: function (args) {
      this.bufs = args[1]; this.cnt = args[2].toInt32(); this.out = args[3];
    },
    onLeave: function (ret) {
      if (ret.toInt32() !== 0 || this.out.isNull()) return;
      var n = this.out.readU32();
      if (n <= 0) return;
      send({kind: "frame", dir: "s2c", fn: name, len: n,
            hex: wsabufHex(this.bufs, this.cnt, n, "s2c"),
            bt: stack(this.context)});
    }
  });
  send({kind: "info", msg: "hooked " + name});
}

hookSend("send");
hookRecv("recv");
hookWSASend("WSASend");
hookWSARecv("WSARecv");
"""


def log(obj: dict, fh) -> None:
    obj["t"] = datetime.now().strftime("%H:%M:%S.%f")[:-3]
    line = json.dumps(obj, ensure_ascii=False)
    print(line, flush=True)
    fh.write(line + "\n")
    fh.flush()


def main() -> int:
    os.makedirs(os.path.dirname(LOG), exist_ok=True)
    with open(LOG, "a", encoding="utf-8") as fh:
        log({"kind": "start", "process": PROCESS}, fh)
        try:
            dev = frida.get_local_device()
            if "--spawn" in sys.argv:
                pid = dev.spawn(ARGV, cwd=ROOT)
                log({"kind": "info", "msg": f"spawned pid={pid} argv={ARGV}"}, fh)
                session = dev.attach(pid)
                script = session.create_script(SCRIPT)
                script.on("message", lambda m, d: log(m, fh))
                script.load()
                dev.resume(pid)
                log({"kind": "info", "msg": "resumed, dang hook..."}, fh)
                while True:
                    time.sleep(1)
            pid = None
            for p in dev.enumerate_processes():
                if p.name.lower() == PROCESS.lower():
                    pid = p.pid
            if pid is None:
                log({"kind": "error", "msg": "khong thay process " + PROCESS}, fh)
                return 2
            log({"kind": "info", "msg": f"attach pid={pid}"}, fh)
            session = dev.attach(pid)
            script = session.create_script(SCRIPT)
            script.on("message", lambda m, d: log(m, fh))
            script.load()
            log({"kind": "info", "msg": "script loaded, dang hook..."}, fh)
            while True:
                time.sleep(1)
        except Exception as e:
            log({"kind": "error", "msg": repr(e)}, fh)
            return 1


if __name__ == "__main__":
    sys.exit(main())
