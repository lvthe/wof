# WOF — MJSG (名将三国) client emulator

Repo làm việc cho dự án: **launcher + game client 名将三国 2.0.249.1** kết nối vào server tự viết.

> Đây KHÔNG phải repo source của game. Đây là tool + tài liệu RE + server emulator.
> Thư mục `D:\WOF` trên máy là **bản cài game đã compile** (không nằm trong repo).

## Nội dung

| Đường dẫn | Nội dung |
|---|---|
| `roadmap.md` | Kế hoạch đầy đủ Phase 0–5 + kết quả đã đo |
| `CLAUDE.md` | Luật dự án + bảng Ground truth |
| `_local/` | Toàn bộ tool (Python/Rust) |
| `_local/HANDOFF.md` | **Đọc đầu tiên** — trạng thái + việc tiếp theo |
| `_local/wof-server/` | Workspace Rust (proto, codec, gate, shell, world, data, persist, server, proxy, probe) |
| `_local/dump/FINDINGS.md` + `msg_table.txt` | Nhật ký RE + 413 message id ↔ tên |
| `_local/logs/` | Log mẫu (đã khử credentials) |

## KHÔNG có trong repo (cần tự có ở nhà)

- Thư mục cài game `D:\WOF` (~1.3GB) — phải copy riêng từ máy này.
- `_local/dump/wof_x64_runtime.bin` (dump runtime 44MB) — tạo lại bằng `frida_dump.py` khi client đang chạy.
- `_local/info/account.txt` và mọi log có tài khoản thật — **không bao giờ commit**.

## Cài đặt ở nhà

1. **Rust**: rustup + toolchain `x86_64-pc-windows-msvc` (VS Build Tools 2022).
2. **Python 3.13**: `pip install frida capstone pefile`.
3. Copy thư mục cài game về `D:\WOF` (giữ nguyên cấu trúc).
4. Kiểm tra: `python -I _local\verify_client.py` (so MD5 `Wof.exe`, `Wof_x64.exe`).

## Lệnh thường dùng

```bat
:: Chạy luồng login giả tới kênh game (gate + client + log)
_local\run_login_flow.bat

:: Chạy gate + Frida trace trạng thái client (P, conn, world object…)
_local\run_trace.bat

:: Gửi thử message sau handshake (probe)
_local\run_probe.bat 04001308

:: Dựng lại dump runtime để phân tích tĩnh
_local\frida_dump.bat    :: khi client đang chạy

:: Disassemble / xref từ dump
python -I _local\rva_dis.py 0x80CC4A
python -I _local\xref_rip.py 0x1BA3CDC
```

## MITM với server thật (tuỳ chọn)

```bat
python -I _local\set_shell.py --local     :: trỏ ShellConfig về proxy 127.0.0.1:8101
_local\run_mitm.bat                        :: shell 8101 + gate 7753 + game 7754, ghi logs\mitm-*.jsonl
:: ... chạy Launcher, đăng nhập, vào game ...
python -I _local\set_shell.py --real      :: trả lại cấu hình thật
```

`mitm.py` rewrite `0x0208` để kênh game đi qua proxy → ghi lại toàn bộ protocol thật.

## Trạng thái hiện tại (2026-11-28)

- Transport: ✅ framing `u16 len | u16 op | payload`, XOR 2 chiều (word-wise!), checksum.
- Login giả: ✅ `0x0222` → `0x0208` (client mở kênh game) → `0x0302` → `0x0301/0x0328`.
- `0x0206` → client vào chế độ in-game (`P=2`), tạo world object.
- **Chặn**: world client (`CUIClientSection` → `0x78DFA0` → `0xE10430`) chưa từng được tạo — cần
  message "vào section"/world thật.
- Đã bắt được **protocol login thật** qua MITM: `0x0206`, `0x0202`, `0x0205`, `0x0208`
  (game server thật `124.70.158.156:7755`) → xem `_local/logs/mitm-login-sample.jsonl`.

Chi tiết đầy đủ: `_local/HANDOFF.md` và `roadmap.md` §2.1.

## ⚠️ Bảo mật

- Không commit `_local/info/`, log có `username`/`pwdhash`/token, hay file cấu hình cá nhân.
- `.gitignore` đã chặn các mục này; kiểm tra lại trước khi `git add -A`.
