# Roadmap: Trỏ client WOF (MJSG) sang server riêng

> **Ngày tạo:** 2026-11-16 · **Cập nhật:** 2026-11-28
> **➡ Tiếp tục phiên sau: đọc `_local\HANDOFF.md`** (trạng thái + protocol đã phá + việc tiếp theo).
> **Client:** 名将三国 / MJSG — `Wof.exe` (32-bit) + `Wof_x64.exe` (64-bit)
> **Phiên bản client local:** `2.0.249.1` — đã update đầy đủ ngày 2026-11-28, hash khớp `Version.json`
> **Server:** viết mới bằng **Rust** (tokio). Không có source server gốc → đây là **emulator viết từ đầu**, không phải port.
> **Mục tiêu:** Làm cho launcher + game client kết nối tới **server của bạn** thay vì server chính thức.
> **Phạm vi:** Phase 0–3 = redirect + capture protocol. Phase 3.5 = dữ liệu & giới hạn. Phase 4 = server Rust. Phase 5 = tooling.

---

## Mục lục

1. [Kiến trúc & luồng hoạt động](#1-kiến-trúc--luồng-hoạt-động)
2. [Những gì đã xác minh](#2-những-gì-đã-xác-minh)
3. [Phase 0 — Chuẩn bị & backup](#phase-0--chuẩn-bị--backup)
4. [Phase 1 — Local shell server](#phase-1--local-shell-server)
5. [Phase 2 — Bắt command line launcher → game](#phase-2--bắt-command-line-launcher--game)
6. [Phase 3 — Dummy gate TCP](#phase-3--dummy-gate-tcp)
7. [Phase 3.5 — Dữ liệu, protocol & giới hạn kỹ thuật](#phase-35--dữ-liệu-protocol--giới-hạn-kỹ-thuật)
8. [Phase 4 — Server bằng Rust](#phase-4--server-bằng-rust)
9. [Phase 5 — Tooling: rust-anything có phù hợp?](#phase-5--tooling-rust-anything-có-phù-hợp)
10. [Troubleshooting](#troubleshooting)
11. [Checklist tổng](#checklist-tổng)
12. [Phụ lục — dữ liệu tham khảo](#phụ-lục--dữ-liệu-tham-khảo)
13. [Lưu ý pháp lý & an toàn](#lưu-ý-pháp-lý--an-toàn)

---

## 1. Kiến trúc & luồng hoạt động

```
┌─────────────┐
│ Launcher.exe│  (C++ / Poco + libcurl, KHÔNG pack)
└──────┬──────┘
       │  HTTP POST (JSON)
       ▼
┌──────────────────────────────────────────┐
│ Shell server: wofshell.ruiwoo.cn:8101    │
│  /welcome          → danh sách server    │
│  /refreshcaptcha   → captcha             │
│  /loginWithCardNo  → token               │
│  /version          → thông tin patch     │
└──────┬───────────────────────────────────┘
       │  ShellExecuteA("Wof.exe", "<args>")
       ▼
┌─────────────┐
│  Wof.exe    │  (Themida packed, 32-bit)
│  / Wof_x64  │
└──────┬──────┘
       │  TCP binary protocol
       ▼
┌──────────────────────────┐
│  Gate server             │
│  124.71.129.159:7753     │  (server thật, vẫn sống)
│  hoặc 127.0.0.1:7753     │  (server của bạn)
└──────────────────────────┘
```

> **Cập nhật 2026-11-28 (build 2.0.249.1):** hello của gate **không cố định** —
> 6 lần kết nối cho 5 payload khác nhau. Phần cố định: `len=0x18`, `op=0x0008`,
> `02 00`, byte 17–19 = `00 00 00`. Xem [Phụ lục B](#b-gate-hello-thật-24-byte--payload-động).

**Điểm mấu chốt:** Launcher là nơi quyết định server nào; game client nhận IP/Port từ launcher (qua command line). Vì vậy ta **không cần patch `Wof.exe`** — chỉ cần giả lập shell server.

---

## 2. Những gì đã xác minh

| Hạng mục | Kết quả |
|---|---|
| Game | 名将三国 (MJSG), client **2.0.249.1** (update 2026-11-28) |
| Shell API | `http://wofshell.ruiwoo.cn:8101` — vẫn sống |
| `POST /welcome` với body `{"gameId":"MJSG"}` | Trả JSON: 3 server (`浴火重生`, `桃园结义`, `群雄逐鹿`), tất cả `Version: 2.0.249.1`, gate `maintain` |
| `POST /welcome` (launcher thật) | `Content-Type: application/x-www-form-urlencoded`, **body rỗng**; request-line dùng URL tuyệt đối `POST http://127.0.0.1:8101/welcome` |
| `POST /loginWithCardNo` (launcher thật) | Form body: `captcha=1&cardNo=cs1&idkey=1&pwdhash=a0bd0e5fa2ae5ca67a5cb3c4ef16ca78&username=admin` |
| Client thật nối gate | 11:36:16 `Wof_x64.exe` → `127.0.0.1:7753`; C2S: op `0x0008` (24B, hello-ack) + op `0x0007` (71B rồi 615B) |
| Payload op `0x0007` | 71B: plaintext có cấu trúc — ASCII `"Serv"`, nhúng lại hello payload 2 lần; gói 615B chưa rõ |
| Gate trả lời `op 0x0007` | 12B `0C000700 14000800 0400 XXXX`; client gửi tiếp `op 0x000F` (6B `070000000100`) rồi chờ |
| Reply `op 0x000F` | Thử payload rỗng → client **không** đi tiếp, chờ ~27s rồi tự ngắt ⇒ chờ một message cụ thể chưa biết |
| Token trong payload login | `dev-token` xuất hiện dạng `"dev-"` + 4 byte biến đổi → payload login **không mã hoá hoàn toàn**, có thể dựng lại được |
| Dump runtime (Themida) | `_local\dump\wof_x64_runtime.bin` 44.3MB (Frida đọc RAM sau unpack). Parser frame @`0x80D250`, send helper @`0x80C3E0`, queue push @`0xA3A970` |
| Bảng message | Hàm đăng ký @`0x25A030(id, name)` → trích **413 entry** ra `_local\dump\msg_table.txt` (0x10–0x1931, gồm `MSG_C2S_*`/`MSG_S2C_*`) |
| Gate thật | `124.71.129.159:7753` — TCP sống, gửi ngay 24 byte khi connect |
| Gate hello (build 214.7, cũ) | `18 00 08 00 01 00 9c 0a 70 45 00 00 01 00 00 00 ff ff ff ff 01 01 01 0c` |
| Gate hello 249.1 — **payload động** | 6 lần kết nối → 5 mẫu khác nhau (1 timeout). Cố định `18 00 / 08 00 / 02 00` + byte 17–19 `00 00 00`; biến đổi offset 6–16 và 20–23. Mẫu: `180008000200A32D6CCEE00C0000000001000000F394504E` |
| Gate hello 249.1 — mẫu ASCII | `...0200 6478 31 39 33 2e 31 39 39 3a 38 30 39 35 00 01 01 00` = `"dx193.199:8095"` — chỉ gặp 1 lần, nghi là trạng thái `maintain`/redirect |
| Login thật | `errorCode: 8`, `"连接平台服务器错误"` → backend passport gần như đã chết |
| `Wof.exe` | Packed bằng **Themida** (`.themida`, `.boot`) — strings sạch |
| `Wof_x64.exe` | Cũng Themida |
| `Launcher.exe` / `LauncherUpdate.exe` | Không pack, đọc được toàn bộ flow |
| Cách launcher chạy game | `ShellExecuteA` (wrapper tại `0x437ee0`), command line ghép bằng dấu cách |
| `ShellConfig.json` | **Không** nằm trong hash list của `ShellVersion.json` → sửa an toàn |
| `Wof.exe` | **Có** MD5 trong `Version.json` → không nên thay file |
| Launcher crash `0xC0000005` | Khi `/welcome` của ta trả **URL rỗng** + `Title: "Local WOF"` → launcher crash ~7s sau khởi động (fault offset `0x7BD9`). Với config official thì không crash. **Sửa**: welcome dùng `Title: "名将三国"` + URL thật |
| GameGuard | **Thực tế có chạy**: `GameMon.des` + `GameMon64.des` + `GameGuard\ggexp.npz` xuất hiện khi khởi động client (2026-11-28). `[HackShield] bstart=0` là của AhnLab, không tắt nProtect |
| Chạy `Wof.exe 127.0.0.1 7753 dev-token -c` | Process lên, splash `启动中请稍等` → title `名将·三国`, RAM ~800MB (đang load data), nhưng **không mở TCP tới 7753** → args đoán sai hoặc client không dùng args này |
| `log\ReportLogin_*.log` | `read config file error: ip:124.70.28.96 port:8080 gameTypeId:1025` |
| Server files public | Không có bản PC đáng tin; chỉ có H5/换皮 hoặc scam. Không có project emulator/protocol doc nào cho bản PC |
| Dữ liệu bảng `.dat` | **Bị mã hoá**: header 16B (`10 00 00 00` / `43 00 00 00` / size / 0), payload theo **block 16 byte ECB**, cùng key cho mọi file |
| Gợi ý thuật toán | `Wof.exe`/`Wof_x64.exe` chứa hằng số TEA `0x9E3779B9` (có thể là TEA/XTEA, cũng có thể là hash) — cần verify lúc runtime |
| Message taxonomy | `ClientLegionModule.dll` (không pack) chứa **343 symbol `MSG_*`**: 51 `C2S`, 86 `S2C`, còn lại là Auc/Market/Family/Mail/Chat/Trade |
| Bảng dữ liệu | 157 file trong `SGDataFile/` — MonsterData, MonsterAIList, SkillList, ItemList (5MB), EquipList (15MB), Quest (2.2MB), ExecList, HurtList… |
| Logic client | `dataclientonly/stage.lua` (96KB, Lua GBK) + `data/setting.lua` **đọc được ngay**, không mã hoá |
| Toolchain Rust | **Đã cài 2026-11-28**: rustc/cargo 1.100.1, target `x86_64-pc-windows-msvc`; đã build+run smoke test OK |

### 2.1. Cập nhật 2026-11-28 15:50 — luồng login đã đi tới **kênh game**

Đo trực tiếp bằng gate `--login-flow` + client thật (log `_local\logs\gate-run4..6.jsonl`),
đối chiếu traffic gate thật (`_local\logs\traffic-real-gate-2026-11-28.jsonl`).

| Hạng mục | Kết quả |
|---|---|
| Handler kênh login | `0x80B060` switch theo `type` của message: `0x206` no-op, `0x208` login OK, `0x302` → gửi `0x301`+`0x328`, `0x310` ngắt |
| Message `0x0208` (s2c) | `size=0x12 \| type=0x0208 \| id1@+4 \| ip[4]@+8 (in_addr) \| id2@+0xC \| port@+0x10 (host order)` → client mở **TCP thứ 2** tới `ip:port` |
| Message `0x0206` (s2c) | Gate **thật** gửi ngay sau hello — giải mã `0C000700140008000400FB2A` → `0C000000 04000602` |
| State machine client | `0xE429D0`; biến `P` @RVA `0x1BA4010`: `0x206` → **P=2** (vào game, tạo world object `this+0x98`, ctor `0x2427C0`, vtable RVA `0x16A0D48`); `0x307` → P=1; `0x312` → G=4; `0x310` → P=3 (ngắt) |
| Pump 2 kênh | `0xE42FD0`: `0x80B310` (login chan `netObj+0x10378`) và `0x80B350` (game chan `netObj+8`) → `0x80B060` → `0xE429D0` |
| Handshake kênh game | Client gửi `0x0301` (32B: `20 00 01 03 \| id1 \| id2 \| 45B39900 \| 12B cố định + 4B random`) và `0x0328` (21B: `15 00 28 03 \| IP client \| "0250"+4B random+"3DF3"+NUL`) — đã giải mã 100% |
| Tiến hoá key | s2c: `key[i] += i`; c2s: `key[i] += i + 4` (fit 38/38 message) |
| Trạng thái | Client rời trang web login, vào UI game (ảnh `_local\img\1.png`) rồi hiện hộp thoại lỗi — **chưa gửi dữ liệu world** |
| Xác nhận bằng Frida (16:26) | `0x206` → `P: 0→2`, `enter_game` chạy, world object được tạo; `0x307` = **logout** (`P: 2→1`) |
| Nút chặn hiện tại | biến `conn` @`0x1BA3CDC` **luôn = 0**; pump game `0xE42E60` chỉ chạy khi `conn >= 2` → client chưa vào world |
| Registry handler world | class vtable `0x14CA7C0`, **54 type** (0x0807/0x080A/0x0811/0x1501/0x1529…), chưa được khởi tạo trong phiên |
| Hộp thoại lỗi của client | giải mã mojibake → **"服务器连接失败，请重新登录"** (*kết nối server thất bại, đăng nhập lại*) |

### Những gì còn chưa biết (sẽ chốt ở Phase 1–3)

- Schema chính xác của request/response `/version` (thử body đoán → **400 Bad Request**, buộc phải log từ launcher).
- Schema thành công chính xác của `/loginWithCardNo`.
- Launcher có kiểm tra chữ ký response (`auth_key`) hay không.
- Command line chính xác mà launcher truyền cho `Wof.exe`.
- Ý nghĩa các byte biến đổi trong hello (offset 6–16, 20–23) — nonce? session? host? Client có kiểm tra không?
- Thuật toán + key giải mã bảng `.dat`.
- Stream TCP sau handshake có mã hoá/nén thêm hay không (handshake thì rõ ràng **không** mã hoá).

---

## Phase 0 — Chuẩn bị & backup

### 0.1. Backup

```powershell
mkdir D:\WOF\_backup
copy D:\WOF\ShellConfig.json          D:\WOF\_backup\
copy D:\WOF\urlconfig.json            D:\WOF\_backup\
copy D:\WOF\lastplay.json             D:\WOF\_backup\
copy D:\WOF\dataclientonly\patch.ini  D:\WOF\_backup\
```

### 0.2. Tạo thư mục tool

Không đặt script trong thư mục game gốc; dùng thư mục riêng:

```powershell
mkdir D:\WOF\_local
mkdir D:\WOF\_local\logs
```

Cấu trúc đề xuất:

```
D:\WOF\_local\
├── shell_server.py      # HTTP shell giả lập
├── gate_server.py       # TCP gate giả lập
├── welcome.json         # response mẫu cho /welcome
├── start_local.bat      # start shell + gate + launcher
├── restore.bat          # khôi phục config
└── logs\
    ├── shell.log
    └── gate.log
```

**Checkpoint Phase 0:** có backup + thư mục `_local`.

---

## Phase 1 — Local shell server

**Mục tiêu:** Launcher hiển thị server của bạn, login giả thành công, và gọi `Wof.exe`.

### 1.1. Endpoint cần giả lập

| Endpoint | Method | Response mẫu |
|---|---|---|
| `/welcome` | POST | JSON server list (xem 1.2) |
| `/version` | POST | `{"code":0,"Version":"2.0.249.1","Patch":[]}` |
| `/refreshcaptcha` | POST | `{"captchKey":"dev","captchImg":"data:image/png;base64,<png>"}` |
| `/loginWithCardNo` | POST | `{"errorCode":0,"errorInfo":"","token":"dev-token"}` |
| `/get_timestamp.php` | GET | `{"timestamp":"<unix>"}` |
| `/resolve` | GET/POST | `{"Status":0,"Answer":[{"type":1,"data":"127.0.0.1"}]}` (optional) |

### 1.2. Response `/welcome`

Lưu thành `D:\WOF\_local\welcome.json`:

```json
{
  "debug": false,
  "gameInfos": [{
    "$id": "1",
    "ExecuteName": "Wof.exe",
    "GameId": "MJSG",
    "StartupDir": "",
    "Title": "Local WOF",
    "gameId": "MJSG",
    "UrlCustomerService": "",
    "UrlForum": "",
    "UrlGameDownload": "",
    "UrlNews": "",
    "UrlOfficialSite": "",
    "UrlRecharge": "",
    "UrlRegister": ""
  }],
  "gameListInfo": {
    "errorCode": 0,
    "errorInfo": "successful",
    "gameListInfo": [{
      "$id": "1",
      "BlockGroupTitle": "Local",
      "BlockListInfo": [{
        "$id": "2",
        "BlockTitle": "Local Server",
        "GateListInfo": [{
          "$id": "3",
          "Ip": "127.0.0.1",
          "Port": 7753,
          "Status": "unhindered",
          "Title": "Local Server"
        }],
        "ServerID": "1",
        "SortWeight": 0,
        "Status": "unhindered",
        "Version": "2.0.249.1"
      }],
      "ExecuteName": "Wof.exe",
      "GameId": "MJSG",
      "StartupDir": "./"
    }]
  },
  "loglevel": 0
}
```

> **Quan trọng:**
> - `Version` phải bằng `2.0.249.1` (version client local) để launcher không đòi update lên bản khác.
>   Nếu server thật sau này ra bản mới hơn, local **vẫn giữ 2.0.249.1** — đây là bản đã freeze.
> - `Status` của gate/server phải là `"unhindered"` (không phải `"maintain"`) để không hiện bảo trì.
> - `Ip`/`Port` là server của bạn.

### 1.3. Trỏ `ShellConfig.json` về local

Sửa `D:\WOF\ShellConfig.json`:

```json
{
  "urlRuntime": "http://127.0.0.1:8101/welcome",
  "urlLogin": "http://127.0.0.1:8101/loginWithCardNo",
  "urlChickVersion": "http://127.0.0.1:8101/version",
  "urlRefreshCaptchimg": "http://127.0.0.1:8101/refreshcaptcha",
  "urlTimeStamp": "http://127.0.0.1:8101/get_timestamp.php",
  "IsConfigSanDing": true,
  "GameId": "MJSG",
  "SwitchDir": "jd"
}
```

Nếu launcher vẫn gọi Aliyun DNS, thêm:

```json
"urlAliyun": "http://127.0.0.1:8101/resolve"
```

> `ShellConfig.json` **không** bị hash-check bởi `ShellVersion.json`, nên sửa file này an toàn và có thể restore dễ dàng.

### 1.4. Shell server tối thiểu

Tạo `D:\WOF\_local\shell_server.py`:

```python
# -*- coding: utf-8 -*-
"""Local shell server giả lập cho WOF launcher."""
import json
import time
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

HOST, PORT = "127.0.0.1", 8101
CLIENT_VERSION = "2.0.249.1"   # = nội dung Version.ini, đã freeze 2026-11-28

# 1x1 transparent PNG
PNG_1X1 = (
    "iVBORw0KGgoAAAANSUhEUgAAAAEAAAABCAQAAAC1HAwCAAAAC0lEQVR42mP8"
    "/x8AAwMCAO+/p9sAAAAASUVORK5CYII="
)

with open("welcome.json", encoding="utf-8") as f:
    WELCOME = json.load(f)


class Handler(BaseHTTPRequestHandler):
    def log_message(self, fmt, *args):
        pass  # tự log bên dưới

    def _body(self) -> bytes:
        n = int(self.headers.get("Content-Length", 0) or 0)
        return self.rfile.read(n) if n else b""

    def _send(self, obj, code=200):
        body = json.dumps(obj, ensure_ascii=False).encode("utf-8")
        self.send_response(code)
        self.send_header("Content-Type", "application/json; charset=utf-8")
        self.send_header("Content-Length", str(len(body)))
        self.end_headers()
        self.wfile.write(body)
        print(f"[SHELL] {self.command} {self.path} -> {body[:300]!r}", flush=True)

    def do_GET(self):
        if self.path.startswith("/get_timestamp.php"):
            return self._send({"timestamp": str(int(time.time()))})
        if self.path.startswith("/resolve"):
            return self._send({"Status": 0, "Answer": [{"type": 1, "data": "127.0.0.1"}]})
        return self._send({"ok": True})

    def do_POST(self):
        raw = self._body()
        try:
            req = json.loads(raw.decode("utf-8")) if raw else {}
        except Exception:
            req = {"_raw": raw.decode("utf-8", "replace")}
        path = self.path.split("?")[0]
        print(f"[SHELL] REQ {path} {json.dumps(req, ensure_ascii=False)}", flush=True)

        if path.endswith("/welcome"):
            return self._send(WELCOME)
        if path.endswith("/version"):
            return self._send({"code": 0, "Version": CLIENT_VERSION, "Patch": []})
        if path.endswith("/refreshcaptcha"):
            return self._send({
                "captchKey": "dev",
                "captchImg": "data:image/png;base64," + PNG_1X1,
            })
        if path.endswith("/loginWithCardNo"):
            return self._send({"errorCode": 0, "errorInfo": "", "token": "dev-token"})
        return self._send({"errorCode": 0, "errorInfo": "", "token": "dev-token"})


if __name__ == "__main__":
    print(f"[SHELL] listening on http://{HOST}:{PORT}", flush=True)
    ThreadingHTTPServer((HOST, PORT), Handler).serve_forever()
```

Chạy:

```powershell
cd D:\WOF\_local
python shell_server.py
```

Test nhanh bằng curl:

```powershell
curl.exe -s -X POST -H "Content-Type: application/json" -d '{\"gameId\":\"MJSG\"}' http://127.0.0.1:8101/welcome
```

### 1.5. Chạy launcher

Mở terminal khác:

```powershell
D:\WOF\Launcher.exe
```

Theo dõi:
- Output của `shell_server.py` → request/response.
- `D:\WOF\log\YYYY-MM-DD-info.log` → log của launcher.

**Checkpoint Phase 1:**
- Launcher hiện server **Local Server**.
- Bấm vào game → login giả thành công.
- Launcher gọi `Wof.exe` / `LauncherUpdate.exe`.

> Nếu launcher báo `maintain`: kiểm tra `Status` đã `"unhindered"`.
> Nếu launcher đòi tải 6.5GB: `Version` chưa khớp `2.0.249.1`.
> Nếu login fail: xem body request trong log shell và bổ sung field còn thiếu.

---

## Phase 2 — Bắt command line launcher → game

**Mục tiêu:** Biết chính xác launcher truyền IP/Port/token cho `Wof.exe` thế nào.

### Cách A — Poll process (khuyến nghị, không thay file game)

Mở PowerShell **trước** khi bấm vào game:

```powershell
$end = (Get-Date).AddMinutes(3)
while ((Get-Date) -lt $end) {
  $p = Get-CimInstance Win32_Process |
       Where-Object { $_.Name -match '^(Wof|Wof_x64)\.exe$' }
  if ($p) {
    $p | Select-Object ProcessId, Name, CommandLine | Format-List
    break
  }
  Start-Sleep -Milliseconds 200
}
```

Kết quả mong đợi:

```
CommandLine : "D:\WOF\Wof.exe" 127.0.0.1 7753 dev-token -c
```

### Cách B — Probe exe (nếu cần chắc chắn)

1. Tạo `probe.exe` nhỏ (C# console) cạnh `Wof.exe`:

```csharp
// probe.cs
using System;
using System.IO;

class Probe
{
    static void Main()
    {
        File.AppendAllText("probe.log",
            DateTime.Now.ToString("O") + " " + Environment.CommandLine + "\n");
    }
}
```

Build:

```powershell
dotnet new console -n Probe -o D:\WOF\_local\Probe
copy D:\WOF\_local\probe.cs D:\WOF\_local\Probe\Program.cs
dotnet publish D:\WOF\_local\Probe -c Release -r win-x64 --self-contained false -o D:\WOF\_local\probe-out
copy D:\WOF\_local\probe-out\Probe.exe D:\WOF\probe.exe
```

2. Trong `welcome.json`, đổi:

```json
"ExecuteName": "probe.exe"
```

3. Chạy launcher → đọc `D:\WOF\probe.log`.

> ⚠️ `Wof.exe` có MD5 trong `Version.json`; nếu thay file game có thể bị update check. Vì vậy ưu tiên Cách A. Probe chỉ dùng khi cần.

**Checkpoint Phase 2:**
- Biết format args: IP, port, token, các flag (`-c`, `_x64`, ...).
- Biết launcher có dùng `patch.ini` / `lastplay.json` hay không.

---

## Phase 3 — Dummy gate TCP

**Mục tiêu:** Game client kết nối tới gate của bạn và gửi packet đầu tiên.

Gate thật gửi ngay 24 byte khi connect. **Payload thay đổi mỗi kết nối** — mẫu đo được:

```
180008000200A32D6CCEE00C0000000001000000F394504E
```

Giải mã phần cố định: `18 00` = len 24 · `08 00` = opcode · `02 00`; offset 6–16 và 20–23 biến đổi
(xem [Phụ lục B](#b-gate-hello-thật-24-byte--payload-động)).

Gate giả dùng **một mẫu cố định** — đủ để test loopback. Khi ghép với client thật, nếu client
kiểm tra các byte biến đổi thì phải sinh động (chi tiết ở Phase 3.5).

Bản cũ (214.7) chỉ để tham chiếu: `1800080001009c0a7045000001000000ffffffff0101010c`.

Tạo `D:\WOF\_local\gate_server.py`:

```python
# -*- coding: utf-8 -*-
"""Dummy gate server: nhận kết nối từ Wof.exe và log toàn bộ packet."""
import socket

HOST, PORT = "127.0.0.1", 7753
HELLO = bytes.fromhex(
    # build 2.0.249.1 — payload ASCII "dx193.199:8095"
    "18000800020064783139332e3139393a3830393500010100"
)
# Bản cũ 2.0.214.7 (giữ để so sánh):
# "1800080001009c0a7045000001000000ffffffff0101010c"

srv = socket.socket()
srv.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEADDR, 1)
srv.bind((HOST, PORT))
srv.listen(5)
print(f"[GATE] listening on {HOST}:{PORT}", flush=True)

while True:
    conn, addr = srv.accept()
    print(f"[GATE] connect {addr}", flush=True)
    conn.sendall(HELLO)
    print(f"[GATE] S2C hello {HELLO.hex()}", flush=True)
    conn.settimeout(30)
    try:
        while True:
            data = conn.recv(4096)
            if not data:
                break
            print(f"[GATE] C2S {len(data)} {data.hex()}", flush=True)
    except Exception as e:
        print(f"[GATE] err {e!r}", flush=True)
    finally:
        conn.close()
```

Chạy:

```powershell
cd D:\WOF\_local
python gate_server.py
```

Đảm bảo `patch.ini` trỏ đúng:

```ini
[patch]
LastEnterGameServerIp=127.0.0.1
LastEnterGameServerPort=7753
```

**Checkpoint Phase 3:**
- `gate_server.py` in ra `connect` và `C2S ...` sau khi game chạy.
- Có log hex packet đầu tiên của client.

> Nếu game không connect:
> - Kiểm tra `netstat -ano | findstr :7753`.
> - Kiểm tra command line ở Phase 2 xem IP/Port có đúng không.
> - Kiểm tra firewall / antivirus.
> - Kiểm tra `patch.ini`.

Đến đây là hoàn thành mục tiêu **(1): client trỏ sang server của bạn**.

---

## Phase 3.5 — Dữ liệu, protocol & giới hạn kỹ thuật

Phần này tổng hợp những gì đo được từ client **2.0.249.1** — thay cho các giả định cũ trong bản roadmap 214.7.

### 3.5.1. Bảng dữ liệu — server schema gần như có sẵn

157 file trong `SGDataFile/`, nhóm theo hệ thống:

| Hệ thống | File tiêu biểu | Kích thước |
|---|---|---|
| Quái & AI | `MonsterData`, `MonsterAIList`, `MonsterSkill`, `MonsterPassiveSkill`, `MonsterDrop`, `Monstergene`, `RandomMonster`, `MonsterDlg` | ~13MB |
| Combat | `ExecList`, `ExecListPVP`, `HurtList`, `HurtStateCustomDefine`, `InterruptSkill`, `SkillList`, `LogicStateList` | ~7MB |
| Vật phẩm & trang bị | `ItemList`, `EquipList`, `EquipMake`, `EquipSmelting`, `EquipSwitch`, `ItemDrop`, `ItemSales` | ~27MB |
| Nhiệm vụ & tiến trình | `Quest`, `QuestEditor`, `WeekQuest`, `Dailylist`, `StageList`, `stage_condition` | ~3MB |
| Kinh tế / xã hội | `ShopList`, `ShopItemList`, `AuctionList`, `LegionBuilding`, `GuildData`, `VIPConfig` | — |
| Meta / vận hành | `SSS_*` (xếp hạng, tháp), `Achievement`, `GrowthGuide`, `publicnotice` | — |

**Hệ quả:** công thức, drop table, quest script… **không phải tự nghĩ ra** — chỉ phải khớp cấu trúc client mong đợi. Đây là lợi thế lớn nhất của dự án.

### 3.5.2. File `.dat` đang bị mã hoá — rào cản kỹ thuật số 1

```
Header 16 byte: [10 00 00 00][43 00 00 00][size u32][00 00 00 00]
Payload        : block 16 byte
```

Bằng chứng đo được:
- Trong `SkillList.dat`, **58.7% tổng số block 16B giống hệt nhau** → ECB mode.
- Cùng block xuất hiện ở nhiều file (`MonsterData` ∩ `ExecList` = 2217 block) → **cùng một key** cho mọi file.
- `Wof.exe` / `Wof_x64.exe` chứa hằng số TEA `0x9E3779B9` → nghi vấn **TEA/XTEA/XXTEA-ECB** (cũng có thể chỉ là hash; phải kiểm chứng lúc chạy).
- `GfxLib.dll` có AES S-box nhưng gần như chắc chắn là Scaleform/GFx, **không liên quan**.

Ba hướng lấy dữ liệu, theo thứ tự ưu tiên:

1. **Hook hàm decrypt bằng Frida** → dump buffer đã giải mã trong RAM (chắc chắn nhất, không cần biết key).
2. **Dump `Wof.exe` khỏi Themida** (x64dbg + ScyllaHide) → tìm key/hàm giải mã trong code.
3. Đọc trực tiếp từ memory của process sau khi client load xong bảng.

Không có bước này thì server không có dữ liệu để chạy — **làm trước khi viết logic**.

Ngược lại, các file sau **đọc được ngay**: `dataclientonly/stage.lua` (96KB Lua GBK — định nghĩa thành tựu/điều kiện), `data/setting.lua`, `data/sanguo.wdt` (danh sách resource `Doodad/.../*.tgl`). Logic client một phần viết bằng Lua → đọc được để hiểu cơ chế.

### 3.5.3. Message taxonomy (từ `ClientLegionModule.dll`)

DLL này **không pack**, chứa **343 symbol `MSG_*`**:

| Nhóm | Số lượng | Ví dụ |
|---|---|---|
| `MSG_C2S_*` | 51 | `AcceptNpcQuest`, `NPC_Ask_For_Buy`, `LearnSkill`, `Clicked_NPC`, `CompleteLoadMap` |
| `MSG_S2C_*` | 86 | `InsertStageInfo`, `InitPlayerQuest`, `COUNTMONSTER`, `InitHeartBeat`, `Alert` |
| Auc / Market / Family / Mail / Chat / Trade | 206 | `MSG_Auc_BidAucSucceed`, `MSG_Family*`, `MSG_Mail*` |

Ẩn ý thiết kế:
- `CompleteLoadMap` + `InsertStageInfo` → **server stream map/stage** cho client.
- `InitHeartBeat` → session dài, có heartbeat.
- `CreateRoom` / `RoomInfo` / `BeginPK` → **kiến trúc room-based** (arena/lobby), giống game online đời đó.
- Auc/Market tách riêng → dịch vụ độc lập.

Đây mới là **một module phụ**; lõi nằm trong `Wof.exe` (Themida) nên chưa đếm được — ước tính 500+ opcode.

### 3.5.4. Ba tầng, đừng gộp

```
Launcher ──HTTP JSON──> Shell (welcome/version/loginWithCardNo)
Wof.exe   ──TCP───────> Gate :7753  (server nói trước; hello 24B)
                             │  hello chứa "dx193.199:8095"
                             ▼  (nghi vấn: handoff sang game server)
                        Game/World server  ── zone, stage, room
```

Giữ đúng mô hình này khi làm server: shell (HTTP) ≠ gate (TCP) ≠ world (logic). Gộp lại sẽ khó khớp hành vi client.

### 3.5.5. Authority & tick — quyết định phạm vi

Game là 2D action, **server-authoritative** (có hit state, interrupt skill, hurt table). Nhưng đừng mô phỏng 1:1:

| Nên server-authoritative | Nên để client dự đoán, server validate nhẹ |
|---|---|
| HP, damage, drop, quest, item, tiền | di chuyển trong map |
| trạng thái vào map / stage | animation, hiệu ứng |
| inventory, shop, giao dịch | va chạm cục bộ |

Tick đề xuất: **10 Hz** cho world, đủ cho 2D side-scrolling và rẻ khi chỉ có 1–2 zone.

---

## Phase 4 — Server bằng Rust

### 4.1. Vì sao Rust

Hợp vì bài toán đúng hình: binary TCP length-prefixed, hàng trăm loại message, state nhiều entity, cần chạy ổn định hàng tuần. **Rust không nằm trong danh sách rủi ro** — rủi ro nằm ở protocol và dữ liệu.

Nguyên tắc: **RE bằng Python/Frida, server bằng Rust.** Hai phase, hai ngôn ngữ.

### 4.2. Workspace

```
D:\WOF\_local\wof-server\        # cargo workspace (KHÔNG đặt trong thư mục game)
├── crates/
│   ├── proto/      # enum Message + struct binrw, sinh từ spec/protocol.spec.yaml
│   ├── codec/      # u16 len | u16 op | payload (+ nén/giải nén nếu có)
│   ├── shell/      # axum: /welcome /version /loginWithCardNo
│   ├── gate/       # tokio TcpListener :7753, hello, login, cấp session
│   ├── world/      # zone, tick 10Hz, dispatch message, entity state
│   ├── data/       # loader bảng đã dump -> SQLite, cache in-memory
│   ├── persist/    # sqlx (SQLite): account, character, inventory, quest
│   └── server/     # bin: shell + gate + world trong 1 process
└── spec/protocol.spec.yaml
```

Crate: `tokio` (full), `bytes`, `binrw`, `winnow`, `serde`/`serde_json`, `axum`, `sqlx` (sqlite), `tracing`, `thiserror`. **Chưa cần ECS** — `HashMap<EntityId, Player>` + `Vec<Monster>` là đủ cho 1–2 zone.

### 4.3. Concurrency

```
mỗi connection : 1 tokio task  ──mpsc──>  world task (duy nhất, tick 10Hz)
                                            │  state zone/entity
mỗi connection <──mpsc/broadcast────────────┘
```

Một world task duy nhất = không lock, không deadlock, dễ debug. Chỉ tách zone thành task khi >100 player.

### 4.4. Mốc thực dụng

| Mốc | Nội dung | Thời gian | Điều kiện |
|---|---|---|---|
| M0 | Lab capture: Frida hook `WS2_32!send/recv` + dump bảng `.dat` đã giải mã | 2–4 ngày | **login được vào server thật** |
| M1 | Gate giả: gửi hello mới + nhận packet đầu, log hex | 1–2 ngày | — |
| M2 | Shell giả (Phase 1) + redirect launcher | 1 ngày | — |
| M3 | Login → character list | 1–3 tuần | spec từ M0 |
| M4 | Enter world + map trống + heartbeat | 1–2 tuần | M3 |
| M5 | Di chuyển + spawn quái + HP | 2–4 tuần | M4 |
| M6 | Quest / item / shop cơ bản | 1–2 tháng | M5 |

> Nếu M0 không làm được (không login được vào server thật), mọi mốc sau tăng độ khó gấp nhiều lần vì phải suy ngược từ binary Themida.

### 4.5. Quy tắc code

- `cargo fmt` + `cargo clippy -- -D warnings` trước mỗi lần chốt.
- Không `unwrap`/`expect`/`panic!` trong đường xử lý packet — trả `Result`, dùng `thiserror`.
- `protocol.spec.yaml` là nguồn sự thật duy nhất; sinh struct từ spec, không sửa tay.
- Mọi packet log dạng hex + len + timestamp để replay.
- **Golden traffic replay**: mỗi phiên capture lưu thành corpus; server phải tái tạo đúng response — đây là "gate" của dự án.

---

## Phase 5 — Tooling: rust-anything có phù hợp?

Repo `D:\WOF\rust-anything` (v5.0.1, MIT/Apache-2.0) là **công cụ migrate code có sẵn sang Rust**, kiểm chứng bằng cách record hành vi bản gốc rồi diff/gate bản Rust.

**Kết luận: KHÔNG phù hợp với mục tiêu chính** — vì WOF **không có source server để port**. Chính FAQ của nó nói rõ: *"Can it port an app I only have as an APK, a JAR or an .exe? No. It ports source code."* Server của bạn viết mới từ đầu, không có "original" để record.

Nhưng có 3 giá trị dùng được:

| Dùng được | Cách dùng |
|---|---|
| **Phương pháp** record → replay → diff → gate | Bê nguyên triết lý vào "golden traffic replay" ở Phase 4.5 — không cần cài tool |
| **Port code phụ trợ** | Nếu sau này viết decoder bảng `.dat` / codec protocol bằng Python rồi muốn chuyển sang Rust, `rust-anything` kiểm chứng được từng hàm |
| **Chuẩn repo** | `CLAUDE.md` ngắn + `DECISIONS.md` + `docs/pitfalls.md` + gate fmt/clippy/test — mẫu tốt để áp cho repo server |

Lưu ý vận hành:

- Đây là **checkout vendor, không phải code dự án**. Không build/chạy hook trong thư mục này khi đang làm game (nó có `.githooks/pre-commit`, `.mcp.json`, plugin skill).
- Nếu mở Claude Code với cwd là `D:\WOF\rust-anything`, `CLAUDE.md` và MCP của nó sẽ được nạp thay vì của dự án. Làm việc WOF thì mở ở `D:\WOF`.
- Yêu cầu Rust **1.97+ / edition 2024**; máy hiện **chưa cài `cargo`**.

---

## Troubleshooting

| Triệu chứng | Nguyên nhân thường gặp | Cách xử lý |
|---|---|---|
| Launcher 404 / không gọi local | `ShellConfig.json` sai, launcher đọc bản khác | Kiểm tra log launcher; chạy admin; thử hosts redirect |
| Launcher đòi update 6.5GB | `Version` trong welcome khác `2.0.249.1` | Sửa `Version` và response `/version` |
| Client tự update lại sau khi redirect | Shell local trả version khác `Version.ini` | Trả đúng `2.0.249.1`; đây là bản đã freeze |
| Bảng `.dat` không đọc được | File bị mã hoá (16B block, ECB) | Không decode trực tiếp; hook decrypt bằng Frida rồi dump RAM |
| `dataclientonly\game.ini` bị ghi đè | Launcher/updater tự sinh lại khi chạy (đã thấy 2026-11-28) | Backup trước; đối chiếu sau mỗi lần chạy launcher |
| Login fail | Thiếu field trong response | Xem body request trong log shell; trả `errorCode:0` + `token` |
| Server hiện `maintain` | `Status` = `"maintain"` | Đổi thành `"unhindered"` |
| Game không connect | Sai IP/Port, firewall, `patch.ini` ghi đè | Soi command line Phase 2; `netstat -ano \| findstr :7753` |
| GameGuard/anti-cheat chặn | GameGuard vẫn bật | `dataclientonly\server.ini` đã có `[HackShield] bstart=0`, `[seulobhcdw] zchoimdvg=0`; kiểm tra log GameGuard |
| `IsConfigSanDing` ghi đè config | Launcher tự khôi phục `ShellConfig.json` | Dùng hosts redirect `127.0.0.1 wofshell.ruiwoo.cn` thay vì sửa file |
| Antivirus chặn Python/probe | Windows Defender | Allow thư mục `_local` |
| Máy hết RAM, service bị kill | Máy 15.7GB; client ~850MB + GameGuard + build | Cần **≥3GB trống** trước khi chạy launcher/game. Bật service bằng `_local\start_stack.bat` |
| Port 8101/7753 bị chiếm | Process khác đang dùng | Đổi port trong `ShellConfig.json` / welcome / gate |
| JSON lỗi font tiếng Trung | Encoding | Dùng UTF-8, `ensure_ascii=False`, header `charset=utf-8` |

### Phương án dự phòng: hosts redirect

Nếu launcher vẫn dùng URL hardcoded hoặc tự khôi phục config:

```powershell
# Chạy PowerShell as Administrator
notepad C:\Windows\System32\drivers\etc\hosts
# Thêm:
127.0.0.1 wofshell.ruiwoo.cn
127.0.0.1 getip585965.ruiwoo.cn
```

Sau đó chạy shell server trên **đúng port 8101**. Nhớ xoá hosts entry khi xong.

### Khôi phục config

```powershell
copy D:\WOF\_backup\ShellConfig.json          D:\WOF\ShellConfig.json
copy D:\WOF\_backup\urlconfig.json            D:\WOF\urlconfig.json
copy D:\WOF\_backup\lastplay.json             D:\WOF\lastplay.json
copy D:\WOF\_backup\patch.ini                 D:\WOF\dataclientonly\patch.ini
```

---

## Checklist tổng

### Phase 0
- [x] Backup `ShellConfig.json`, `urlconfig.json`, `lastplay.json`, `patch.ini` (+ `Version.json/ini`, `game.ini`, `server.ini`, `LauncherUIConfig.json`)
- [x] Tạo `D:\WOF\_local` + `logs`

### Phase 1
- [x] Tạo `welcome.json` với IP/Port của bạn và `Version=2.0.249.1`
- [x] Sửa `ShellConfig.json` trỏ về `127.0.0.1:8101`
- [x] Chạy `shell_server.py` (đã test curl: 4 endpoint đều trả đúng)
- [ ] Launcher hiện server **Local Server**
- [ ] Login giả thành công
- [ ] Launcher gọi `Wof.exe`

### Phase 2
- [ ] Bắt được `CommandLine` của `Wof.exe`
- [ ] Xác định IP/Port/token/flag
- [ ] Xác định launcher có dùng `patch.ini` / `lastplay.json`

### Phase 3
- [x] Chạy `gate_server.py` ở `127.0.0.1:7753`
- [x] Game connect tới gate (client thật `Wof_x64.exe`, 11:36:16)
- [x] Log được packet đầu tiên (C2S op `0x0008` 24B + op `0x0007` 71B/615B)

### Phase 3.5
- [ ] Login được vào server thật (điều kiện tiên quyết của M0)
- [x] Capture proxy Rust forward 2 chiều + JSONL, đã test với gate thật (bắt được hello + frame C2S)
- [ ] Chạy client qua proxy để capture handshake/login thật
- [ ] Dump bảng `.dat` đã giải mã
- [ ] Chốt ý nghĩa các byte biến đổi trong hello (offset 6–16, 20–23)

### Phase 4 (Rust)
- [x] Cài Rust toolchain (rustc/cargo 1.100.1, MSVC) — không cần rust-anything
- [x] Dựng workspace `_local\wof-server` (proto/codec/shell/gate/world/data/persist/server)
- [x] Gate giả trả hello mới, log packet đầu (bản Rust, đã test loopback: hello khớp 24B, C2S decode đúng op/len)
- [ ] Handshake → char list → enter world
- [ ] Move / spawn quái / HP
- [ ] Golden traffic replay corpus

---

## Phụ lục — dữ liệu tham khảo

### A. Response `/welcome` thật (server chính thức)

```json
{
  "debug": false,
  "gameInfos": [
    {
      "$id": "1",
      "ExecuteName": "Wof.exe",
      "GameId": "MJSG",
      "StartupDir": "",
      "Title": "名将三国",
      "UrlCustomerService": "https://kefu.ruiwoo.cn/wof/wof.html",
      "UrlForum": "http://wof.ruiwoo.cn/Wof/reg/Retrieve.jsp",
      "UrlGameDownload": "http://wofplay.com/gameLib/getGameLibList.action",
      "UrlNews": "http://wofplay.com/Wof/shell/newshell.jsp",
      "UrlOfficialSite": "http://wofplay.com",
      "UrlRecharge": "http://pay.ruiwoo.cn/wof/showPcPage.action",
      "UrlRegister": "http://wofplay.com/Wof/registered/Registered.jsp",
      "gameId": "MJSG"
    }
  ],
  "gameListInfo": {
    "errorCode": 0,
    "errorInfo": "successful",
    "gameListInfo": [
      {
        "$id": "1",
        "BlockGroupTitle": "名将三国",
        "BlockListInfo": [
          {
            "$id": "2",
            "BlockTitle": "浴火重生",
            "GateListInfo": [
              {
                "$id": "3",
                "Ip": "124.71.129.159",
                "Port": 7753,
                "Status": "maintain",
                "Title": "浴火重生"
              }
            ],
            "ServerID": "1",
            "SortWeight": 0,
            "Status": "unhindered",
            "Version": "2.0.249.1"
          }
        ],
        "ExecuteName": "test.exe",
        "GameId": "MJSG",
        "StartupDir": "./"
      }
    ]
  },
  "loglevel": 0
}
```

### B. Gate hello thật (24 byte) — payload động

Đo 6 lần liên tiếp trên gate thật ngày 2026-11-28 (build 2.0.249.1):

```
0: 1800080002007e606ccee00c0000000001000000f394504e
1: 180008000200eb0c0000000070d528010000000001010100
2: 18000800020007600000000070d528010000000001010100
3: 180008000200f63b0000000070d528010000000001010100
4: 180008000200164d0000000070d528010000000001010100
(kết nối thứ 5: timeout)
```

| Phần | Giá trị |
|---|---|
| Cố định | `18 00` (len = 24) · `08 00` (op = 8) · `02 00` · byte 17–19 = `00 00 00` |
| Biến đổi | offset 6–16 và 20–23 (nghi vấn nonce / session / host) |

Mẫu từng gặp **một lần** (nghi là trạng thái `maintain`/redirect):
`18000800020064783139332e3139393a3830393500010100` = `len | op | 02 00 | "dx193.199:8095\0" | 01 01 00`.

**Hệ quả:** không replay cứng 24 byte. Gate giả dùng một mẫu để test loopback;
khi ghép client thật phải xác định client có kiểm tra các byte biến đổi không
(nếu có, đây là challenge cho login — phải sinh động).

**Build 2.0.214.7 (cũ, chỉ tham chiếu):** `1800080001009c0a7045000001000000ffffffff0101010c`

### C. Config & file quan trọng

| File | Nội dung |
|---|---|
| `ShellConfig.json` | URL shell, GameId `MJSG` |
| `urlconfig.json` | URL web (news, register, ...) |
| `dataclientonly\server.ini` | `[Login] Name`, `[HackShield] bstart=0` |
| `dataclientonly\patch.ini` | `LastEnterGameServerIp/Port`, `Other=-c` |
| `dataclientonly\game.ini` | `GameProcessName=Wof.exe`, URL |
| `lastplay.json` | `servername`, `groupname` (GBK) |
| `Guid.ini` | `Guid=443b3505-...` |
| `Version.ini` | `Version=2.0.249.1` |
| `Version.json` | Danh sách MD5 file client (gồm `Wof.exe`) |
| `ShellVersion.json` | MD5 launcher + resource (không có `ShellConfig.json`) |
| `log\YYYY-MM-DD-info.log` | Log của launcher |

### D. Lệnh kiểm tra nhanh

```powershell
# Shell server còn sống?
curl.exe -s -X POST -H "Content-Type: application/json" -d "{\"gameId\":\"MJSG\"}" http://127.0.0.1:8101/welcome

# Gate có listen?
netstat -ano | findstr :7753

# Process game + command line
Get-CimInstance Win32_Process | Where-Object { $_.Name -match '^(Wof|Wof_x64)\.exe$' } |
  Select-Object ProcessId, Name, CommandLine | Format-List

# Log launcher
Get-Content D:\WOF\log\*.log -Tail 50
```

### E. Tool hữu ích

| Tool | Dùng để |
|---|---|
| Python 3 | shell server + gate server |
| PowerShell | poll process, backup/restore |
| Wireshark | capture TCP 7753 |
| Frida | hook `send/recv` của `Wof.exe` |
| x64dbg + ScyllaHide | debug/dump Themida |
| Ghidra / IDA | reverse static |
| Process Monitor | xem file/registry/network |
| Postman CLI | test shell API nhanh |

### F. Message symbols — `ClientLegionModule.dll`

DLL không pack, chứa 343 symbol `MSG_*` (51 `C2S`, 86 `S2C`, 206 nhóm khác). Mẫu:

```
MSG_C2S_AcceptNpcQuest        MSG_S2C_AcceptQuest          MSG_S2C_InsertStageInfo
MSG_C2S_NPC_Ask_For_Buy       MSG_S2C_InitPlayerQuest      MSG_S2C_InitHeartBeat
MSG_C2S_CompleteLoadMap       MSG_S2C_COUNTMONSTER         MSG_S2C_Alert
MSG_C2S_CreateRoom            MSG_S2C_RoomInfo             MSG_Auc_BidAucSucceed
MSG_C2S_LearnSkill            MSG_S2C_BeginPK              MSG_Auc_UpdateAucRec
MSG_C2S_EnterRoom             MSG_S2C_EndPK                MSG_Family / MSG_Mail / MSG_Trade
```

Dùng danh sách này làm **bản đồ chức năng** khi thiết kế dispatch table; số opcode thật phải lấy từ capture.

### G. Định dạng & mã hoá bảng dữ liệu

```
[0..4)   10 00 00 00        header length = 16
[4..8)   43 00 00 00        magic 'C'
[8..12)  size u32           = kích thước file
[12..16) 00 00 00 00
[16..)   payload, block 16 byte, ECB, cùng key cho mọi file
```

Bằng chứng: 58.7% block trùng nhau trong `SkillList.dat`; 2217 block chung giữa `MonsterData` và `ExecList`. Hằng số TEA `0x9E3779B9` có trong cả `Wof.exe` và `Wof_x64.exe`.

Cách lấy dữ liệu (ưu tiên giảm dần): hook decrypt bằng Frida → dump RAM sau khi load; dump Themida rồi tìm key; phân tích tĩnh khác.

### H. `rust-anything` — tóm tắt đánh giá

| Mục | Kết quả |
|---|---|
| Phiên bản | 5.0.1, edition 2024, cần Rust 1.97+ |
| License | MIT / Apache-2.0 |
| Chức năng | Migrate code **có source** (TS/JS, Python, C, Go, Ruby, Java, Kotlin, PHP, C#, PowerShell) sang Rust, có record/diff/gate |
| Phù hợp với WOF? | **Không** — không có source server để port; FAQ nói rõ không port được `.exe`/APK/JAR |
| Dùng được gì | Triết lý record→replay→diff→gate; port code tooling Python→Rust sau này; chuẩn repo |
| Lưu ý | Là checkout vendor, có `.mcp.json` + plugin skill; đừng chạy build/hook trong thư mục game |

---

## Lưu ý pháp lý & an toàn

- Game **vẫn đang được vận hành chính thức** (`wofplay.com`). Dựng private server công khai là vi phạm bản quyền/ToS.
- Chỉ nên dùng **offline / cá nhân / học tập**, không public, không kiếm tiền.
- Không tải "server files" trôi nổi — gần như toàn là scam/malware.
- Cẩn thận khi chạy `Wof.exe`: Themida + GameGuard có thể load driver/kernel component.
- Luôn backup config trước khi sửa; restore khi không cần nữa.
- Chỉ bind server ở `127.0.0.1`, không mở ra Internet.

---

## Trạng thái hiện tại

| Phase | Trạng thái |
|---|---|
| Client | ✅ **2.0.249.1**, hash `Wof.exe = 5D1F1E22…`, `Wof_x64.exe = 5063EDCC…`, khớp `Version.json` — **freeze** |
| 0 — Chuẩn bị | ✅ `_backup\` (9 file) + `_local\` + `logs\` đã tạo |
| 1 — Local shell | 🟡 Launcher **đã gọi `/welcome` local** (11:17 và 11:21), UI mở, `lastplay` = `Local Server`; chờ login (`/loginWithCardNo`) |
| 2 — Capture command line | 🟡 Client đã chạy qua launcher; chưa lấy được args (shell cache `welcome.json` nên `probe.exe` chưa dùng) |
| 3 — Dummy gate | ✅ Game connect + capture packet đầu (op `0x0008`, op `0x0007`); gate chưa trả lời nên client treo |
| 3.5 — Dữ liệu & protocol | ✅ **Transport đã phá** (2026-11-28): framing, mã hoá XOR 2 chiều, checksum, bảng opcode 1/5/7/8/10/13/14. Chi tiết: `_local\HANDOFF.md` |
| 4 — Server Rust | 🟡 Gate giải mã login + reply `op 7` mã hoá/checksum hợp lệ, client nhận. **Chặn:** nội dung char-list/enter-world chưa biết |
| 5 — Tooling | ✅ Đã đánh giá `rust-anything`: không phù hợp mục tiêu chính |

> Đánh dấu ✅ khi hoàn thành từng mục. Client **không update thêm** — mọi phân tích bám mốc 2.0.249.1.
