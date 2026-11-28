# -*- coding: utf-8 -*-
"""Trace trang thai GAME LOGIC cua client (khong chi frame).

Hook:
  0x80D250 parser frame        -> op/len tung frame vao
  0x80CB00 dispatcher op       -> message sau khi giai ma
  0x80B060 handler kenh login  -> type/size ma game logic nhan
  0xE429D0 state machine       -> type + bien P (RVA 0x1BA4010) truoc/sau
  0x7C36A0 (vtable+0x90)       -> state P + con tro world object
  0x7C4190 (vtable+0xA0)       -> su kien "vao game"
  0x2430A0 (world vt+0x10)     -> message world object nhan
  crypt callback moi kenh      -> plaintext/ciphertext/key
  ws2_32 send/recv             -> frame tho

Chay ELEVATED: D:\\WOF\\_local\\frida_trace.bat
Ket qua:       D:\\WOF\\_local\\logs\\frida_trace.log
"""
import json
import os
import sys
import time
from datetime import datetime

import frida

LOG = r"D:\WOF\_local\logs\frida_trace.log"
ROOT = r"D:\WOF"
EXE = ROOT + r"\Wof_x64.exe"
ARGV = [EXE, "MJSG", "1", "127.0.0.1", "7753", "名将三国", "浴火重生", "dev-token", "admin"]

SCRIPT = r"""
function hex(p, n) {
  try { var b = new Uint8Array(p.readByteArray(n)); var s = "";
        for (var i = 0; i < b.length; i++) s += ("0" + b[i].toString(16)).slice(-2);
        return s; } catch (e) { return "err"; }
}
function u16(p) { try { return p.readU16(); } catch (e) { return -1; } }
function u32(p) { try { return p.readU32(); } catch (e) { return -1; } }

var base = null;
var hookedCbs = {};
var installed = false;

function hookChannel(chan, tag) {
  try {
    var cb = chan.add(0x328).readPointer();
    if (cb.isNull()) return;
    var id = cb.toString();
    if (hookedCbs[id]) return;
    hookedCbs[id] = true;
    Interceptor.attach(cb, {
      onEnter: function (x) {
        this.p = x[0]; this.n = x[1].toInt32();
        this.before = hex(x[0], Math.min(this.n, 80));
        this.key = hex(x[2], 16);
        this.chan = tag;
      },
      onLeave: function () {
        send({kind: "crypt", chan: this.chan, n: this.n, before: this.before,
              after: hex(this.p, Math.min(this.n, 80)), key: this.key});
      }
    });
    send({kind: "info", msg: "hooked crypt cb " + id + " (" + tag + ")"});
  } catch (e) { send({kind: "error", msg: "cb: " + e}); }
}

function hookAll() {
  if (installed) return;
  var mod = Process.findModuleByName("Wof_x64.exe");
  if (mod === null) { send({kind: "info", msg: "chua thay module, thu lai"}); return; }
  installed = true;
  base = mod.base;
  function at(rva, name, cb) {
    try { Interceptor.attach(base.add(rva), cb);
          send({kind: "info", msg: "hooked " + name + " @0x" + rva.toString(16)}); }
    catch (e) { send({kind: "error", msg: "hook " + name + ": " + e}); }
  }

  // parser frame
  at(0x80D250, "parser", { onEnter: function (a) {
    var tag = "chan@" + a[0].toString();
    hookChannel(a[0], tag);
    send({kind: "parser", chan: tag, op: u16(a[1].add(2)), len: u16(a[1])});
  }});

  // dispatcher op (sau giai ma)
  at(0x80CB00, "dispatch", { onEnter: function (a) {
    this.msg = a[1].readPointer();
    send({kind: "disp", op: u16(this.msg.add(2)), size: u16(this.msg),
          hex: hex(this.msg, Math.min(u16(this.msg), 96))});
  }});

  // handler kenh login
  at(0x80B060, "logic", { onEnter: function (a) {
    var m = a[1].readPointer();
    send({kind: "logic", type: u16(m.add(2)), size: u16(m),
          hex: hex(m, Math.min(u16(m), 96))});
  }});

  // state machine: type + P truoc/sau
  at(0xE429D0, "sm", {
    onEnter: function (a) {
      this.ty = u16(a[1].add(2));
      this.p0 = u32(base.add(0x1BA4010));
      this.s0 = u32(base.add(0x1BA3CDC));
    },
    onLeave: function () {
      send({kind: "sm", type: this.ty, p_before: this.p0,
            p_after: u32(base.add(0x1BA4010)),
            conn: this.s0, conn_after: u32(base.add(0x1BA3CDC))});
    }
  });

  // queue world (noi 0xE42F15 doc message) — xem co message nao khong
  at(0x7C1C20, "queue_get", {
    onEnter: function () { this.cnt = 0; },
    onLeave: function (r) {
      if (!r.isNull()) {
        send({kind: "qmsg", type: u16(r.add(2)), size: u16(r),
              hex: hex(r, Math.min(u16(r), 64))});
      }
    }
  });

  // vtable+0x90 (dispatch khi P==2)
  at(0x7C36A0, "vt90", { onEnter: function (a) {
    var world = 0;
    try { world = a[0].add(0x98).readPointer().toString(); } catch (e) {}
    send({kind: "vt90", state: u32(a[0].add(0x10)), world: world});
  }});

  // vtable+0xA0 (vao game)
  at(0x7C4190, "enter_game", { onEnter: function () {
    send({kind: "enter_game"});
  }});

  // world object nhan message
  at(0x2430A0, "world", { onEnter: function (a) {
    var n = a[2].toInt32();
    send({kind: "world", size: n, type: n >= 4 ? u16(a[1].add(2)) : -1,
          hex: hex(a[1], Math.min(n, 64))});
  }});

  // registry handler world: ctor + dang ky (id -> handler object)
  at(0x73AC30, "ctor_wh", { onEnter: function (a) {
    send({kind: "ctor_wh", self: a[0].toString(), parent: a[1].toString()});
  }});
  at(0x73AAD0, "reg_wh", { onEnter: function (a) {
    send({kind: "reg_wh", self: a[0].toString(), id: a[1].toInt32() & 0xffff,
          ptr: a[2].toString()});
  }});

  // frame tho
  try {
    var wsSend = Module.getGlobalExportByName("send");
    Interceptor.attach(wsSend, { onEnter: function (a) {
      var n = a[2].toInt32();
      if (n > 0 && n < 4096) send({kind: "frame", dir: "c2s", len: n, hex: hex(a[1], n)});
    }});
    var wsRecv = Module.getGlobalExportByName("recv");
    Interceptor.attach(wsRecv, {
      onEnter: function (a) { this.b = a[1]; },
      onLeave: function (r) { var n = r.toInt32();
        if (n > 0 && n < 4096) send({kind: "frame", dir: "s2c", len: n, hex: hex(this.b, n)}); }
    });
    send({kind: "info", msg: "ws2_32 hooked"});
  } catch (e) { send({kind: "error", msg: "ws2_32: " + e}); }

  // chuoi tao world client (CUIClientSection -> 0x78DFA0 -> vt+0x2D8 -> 0xE10430)
  at(0x78E220, "sessB", { onEnter: function (a) {
    send({kind: "sess", fn: "78E220", self: a[0].toString()});
  }});
  at(0x78E560, "sessA", { onEnter: function (a) {
    send({kind: "sess", fn: "78E560", self: a[0].toString()});
  }});
  at(0x78DFA0, "session_start", { onEnter: function (a) {
    send({kind: "sess", fn: "78DFA0", self: a[0].toString(),
          d: a[1].toInt32(), r8: a[2].toInt32(), r9: a[3].toInt32()});
  }});
  at(0xE10430, "mk_world", {
    onEnter: function (a) { send({kind: "mkworld", self: a[0].toString()}); },
    onLeave: function (r) { send({kind: "mkworld_ret", ret: r.toString()}); }
  });

  send({kind: "info", msg: "hooks ready"});

  // Quet heap tim object mang vtable 0x15C9608 (class co factory world-client 0xE10430 @ +0x2D8)
  function scanVt(tag) {
    try {
      var vt = base.add(0x15C9608);
      var hex = vt.toString().replace("0x", "");
      while (hex.length < 16) hex = "0" + hex;
      var parts = [];
      for (var i = 15; i > 0; i -= 2) parts.push(hex.substr(i - 1, 2));
      var pat = parts.join(" ");
      var found = 0;
      Process.enumerateRanges("rw-").forEach(function (r) {
        if (r.size > 256 * 1024 * 1024) return;
        try {
          var hits = Memory.scanSync(r.base, r.size, pat);
          for (var j = 0; j < hits.length; j++) {
            found += 1;
            send({kind: "vtobj", tag: tag, addr: hits[j].address.toString(),
                  head: hexdump(hits[j].address, 0x40)});
          }
        } catch (e) {}
      });
      send({kind: "info", msg: "scanVt " + tag + " found=" + found});
    } catch (e) { send({kind: "error", msg: "scanVt: " + e}); }
  }
  function hexdump(p, n) {
    try { var b = new Uint8Array(p.readByteArray(n)); var s = "";
          for (var i = 0; i < b.length; i++) { s += ("0" + b[i].toString(16)).slice(-2); if (i % 4 == 3) s += " "; }
          return s; } catch (e) { return "err"; }
  }
  setTimeout(function () { scanVt("t+0"); }, 2000);
  setTimeout(function () { scanVt("t+20"); }, 20000);
  setTimeout(function () { scanVt("t+45"); }, 45000);
}

var tries = 0;
// Doi ~40s cho Themida unpack xong roi moi hook (giong ban trace cu da chay duoc).
setTimeout(function () {
  hookAll();
  var timer = setInterval(function () {
    tries += 1;
    if (installed || tries > 60) { clearInterval(timer); return; }
    hookAll();
  }, 2000);
}, 12000);
"""


def log(obj: dict, fh) -> None:
    obj["t"] = datetime.now().strftime("%H:%M:%S.%f")[:-3]
    line = json.dumps(obj, ensure_ascii=False)
    print(line, flush=True)
    fh.write(line + "\n")
    fh.flush()


def main() -> int:
    os.makedirs(os.path.dirname(LOG), exist_ok=True)
    with open(LOG, "w", encoding="utf-8") as fh:
        log({"kind": "start", "mode": "state-trace"}, fh)
        try:
            dev = frida.get_local_device()
            pid = dev.spawn(ARGV, cwd=ROOT)
            log({"kind": "info", "msg": f"spawned pid={pid}"}, fh)
            session = dev.attach(pid)
            script = session.create_script(SCRIPT)
            script.on("message", lambda m, d: log(m, fh))
            script.load()
            dev.resume(pid)
            log({"kind": "info", "msg": "resumed"}, fh)
            while True:
                time.sleep(1)
        except Exception as e:
            log({"kind": "error", "msg": repr(e)}, fh)
            return 1


if __name__ == "__main__":
    sys.exit(main())
