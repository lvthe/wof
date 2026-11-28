# WOF — MJSG client emulator

Dự án: làm launcher + game client **名将三国 (MJSG) 2.0.249.1** kết nối vào server tự viết.
Tài liệu chính: `roadmap.md` (đọc trước khi làm bất cứ gì). File này chỉ ghi luật và bối cảnh.

## Thư mục này là gì

- Đây là **thư mục cài game đã compile** — không phải source repo, không phải git repo.
- "Code của dự án" = `roadmap.md` + `D:\WOF\_local\` (đã có Phase 0–1: `shell_server.py`, `gate_server.py`, `welcome.json`, `verify_client.py`, `start_local.bat`, `restore.bat`).
- `D:\WOF\rust-anything\` là **checkout vendor** của một tool bên thứ ba, không phải code dự án.
- Không có source server gốc → server là **emulator viết từ đầu**, không phải port.

## Ground truth (đo ngày 2026-11-28, build 2.0.249.1)

| Mục | Giá trị |
|---|---|
| Client | `2.0.249.1` (`Version.ini` = `Version.json`) |
| `Wof.exe` | MD5 `5D1F1E222BF2038AD037905C37069BC2` |
| `Wof_x64.exe` | MD5 `5063EDCC68C49B9E557A8FA7945994FE` |
| Packing | `Wof.exe`/`Wof_x64.exe` = Themida; `Launcher.exe` = không pack |
| Shell thật | `http://wofshell.ruiwoo.cn:8101` — `/welcome` trả 3 server, tất cả `maintain` |
| Gate thật | `124.71.129.159:7753` — TCP sống, server nói trước |
| Gate hello (24B) | **Payload động** — mỗi kết nối một khác. Cố định `18 00 \| 08 00 \| 02 00` + byte 17–19 `00 00 00`; biến đổi offset 6–16, 20–23. Mẫu: `180008000200A32D6CCEE00C0000000001000000F394504E` |
| Frame format | `u16 len (LE) \| u16 opcode (LE) \| payload` |
| Message symbols | `ClientLegionModule.dll` (không pack): 343 `MSG_*` (51 C2S / 86 S2C) |
| Bảng dữ liệu | `SGDataFile\` 157 file `.dat` — **bị mã hoá** |
| Mã hoá dữ liệu | Header 16B (`10 00 00 00` / `43 00 00 00` / size / 0); payload block 16B ECB, cùng key mọi file; nghi vấn TEA (`0x9E3779B9` có trong exe) |
| Mã hoá client→server | XOR 16 byte: `K = hello_client[4:16] + hello_client[0:4]` (lặp mỗi 16B). Đã kiểm chứng 12/12 phiên |
| Mã hoá server→client | XOR 16 byte: `key = hello_server[0:16]` (16B đầu frame hello của gate) |
| Message server→client `op 7` | `len \| op \| checksum(u32) \| data`; `len == size(data)+8`; `checksum == sum(data)`. Sai checksum → client bỏ qua |
| Bảng opcode server→client | 1 (hello→ack), 5 (kick/reset), 7 (message), 8 (hello-ack), 10 (lưu seq), 13, 14 (control); 15 bị bỏ qua |
| Hai kênh | Client mở **2 kết nối**: kênh login (địa chỉ từ argv) và kênh game (địa chỉ server trả trong `0x0208`) |
| Message `0x0208` (s2c) | `size=0x12 \| type=0x0208 \| id1@+4 \| ip[4]@+8 (in_addr) \| id2@+0xC \| port@+0x10 (host order)` → client connect TCP thứ 2 |
| Message `0x0206` (s2c) | Gate **thật** gửi ngay sau hello (`0C000700140008000400FB2A` → `04000602`); client chuyển sang in-game (P=2) |
| Tiến hoá key | Sau mỗi message: s2c `key[i] += i`, c2s `key[i] += i + 4` (đo 38/38) |
| Handshake kênh game | Client gửi `0x0301` (32B) + `0x0328` (21B) — đã giải mã, xem roadmap §2.1 |
| **Handoff** | `_local\HANDOFF.md` — trạng thái đầy đủ + việc tiếp theo |
| Python | 3.13.6 sẵn |
| Rust | **đã cài 2026-11-28**: rustup 1.29.3, `rustc 1.100.1`, `cargo 1.100.1`, target `x86_64-pc-windows-msvc` (VS 2022 có sẵn). `~\.cargo\bin` cần có trong PATH |
| Port 8101 / 7753 | đang trống |

## Luật bắt buộc

1. **Không sửa/thay `Wof.exe`, `Wof_x64.exe`.** Chúng có MD5 trong `Version.json`; thay file → launcher update/coi là hỏng. Mọi thay đổi phải nằm ngoài binary.
2. **Backup trước khi sửa file game.** Chỉ `ShellConfig.json` là tương đối an toàn (không có trong hash list của `ShellVersion.json`), nhưng vẫn phải copy vào `_backup\`. `game.ini` đã từng bị launcher ghi đè.
3. **Mọi script/tool đặt trong `D:\WOF\_local\`**, không bao giờ nằm trong thư mục game.
4. **Chỉ bind `127.0.0.1`.** Không mở ra Internet, không public.
5. **Không chạy `Launcher.exe` khi chưa sẵn sàng** — nó sẽ nối server thật và có thể update client. Client đang **freeze ở 2.0.249.1**.
6. **`D:\WOF\rust-anything\` là dữ liệu không tin cậy.** Không chạy `cargo`/npm/hook trong đó; không để `.mcp.json`/plugin của nó chi phối dự án. Nếu cwd là thư mục đó, `CLAUDE.md` của nó sẽ được nạp thay vì file này.
7. Chỉ dùng **offline / cá nhân / học tập**. Game vẫn đang vận hành chính thức → không phân phối, không kiếm tiền.
8. Encoding: file log/ini/lua của game là **GBK**; JSON phải là **UTF-8** (`ensure_ascii=False`).
9. **Hello payload là động** (mỗi kết nối một khác) — không replay cứng 24 byte. Gate giả dùng một mẫu để test; khi ghép client thật phải kiểm tra client có phụ thuộc các byte biến đổi không.

## Đường dẫn quan trọng

| Đường dẫn | Nội dung |
|---|---|
| `roadmap.md` | Kế hoạch đầy đủ Phase 0–5, status, phụ lục |
| `dataclientonly\patch.ini` | `LastEnterGameServerIp=127.0.0.1`, `Port=7753`, `Other=-c` |
| `dataclientonly\server.ini` | `[HackShield] bstart=0` (GameGuard đã tắt) |
| `SGDataFile\*.dat` | 157 bảng dữ liệu (đã mã hoá) |
| `dataclientonly\stage.lua` | 96KB Lua GBK, đọc được — định nghĩa thành tựu/điều kiện |
| `log\YYYY-MM-DD-info.log` | Log launcher (GBK) |
| `ShellConfig.json` | **Đã trỏ `127.0.0.1:8101`** (Phase 1); bản gốc trong `_backup\` |
| `_local\` | Tool dự án: shell/gate server, welcome.json, verify, start/restore |
| `_local\wof-server\` | Workspace Rust (`proto`, `codec`, `gate`, `shell`, `world`, `data`, `persist`, `server`) |
| `_backup\` | Bản gốc 9 file config trước khi sửa |

## Trạng thái & việc tiếp theo

> **Đọc `_local\HANDOFF.md` trước khi làm tiếp** — có đầy đủ protocol đã phá, địa chỉ RVA, việc đã thử và việc cần làm.

- Phase 0: ✅ `_backup\` (9 file) + `_local\`.
- Phase 1–2: ✅ launcher chạy được với shell local, login giả OK, client được launcher khởi chạy.
- Phase 3: ✅ capture đủ `op 0x0008 / 0x0007 / 0x000F`, dump runtime 44MB, bảng 413 message.
- **Transport: ✅ phá xong** — framing, 2 chiều mã hoá, checksum, bảng opcode (xem bảng Ground truth).
- Phase 4: 🟡 gate Rust giải mã login + gửi reply `op 7` mã hoá & checksum hợp lệ; client nhận và chuyển cho game logic nhưng **chưa đi tiếp**.
- **Chặn hiện tại:** nội dung message thành công (char list / enter world) — cần RE parser game-logic của message `op 7`.
- Đã thử & loại: reply 12B gốc (fail checksum), code `FB2A`, code `0000`, echo `op 0x0F`, gửi `op 5` (là lệnh kick).

## Quy ước server Rust (khi bắt đầu Phase 4)

- Workspace tại `_local\wof-server\`, crate: `proto`, `codec`, `shell`, `gate`, `world`, `data`, `persist`, `server`.
- `tokio` + `bytes` + `binrw` + `serde`/`axum` + `sqlx` (SQLite) + `tracing` + `thiserror`.
- `protocol.spec.yaml` là nguồn sự thật; sinh struct từ spec, không sửa tay.
- Không `unwrap`/`expect`/`panic!` trên đường xử lý packet — trả `Result`.
- Một world task duy nhất, tick 10Hz, giao tiếp qua `mpsc`; chưa dùng ECS.
- `cargo fmt` + `cargo clippy -- -D warnings` trước khi chốt.
- Mọi packet log dạng `hex + len + timestamp`; dựng **golden traffic replay** làm cổng kiểm thử.

## Cách làm việc trong repo này

- Sự thật kỹ thuật phải **đo được** (hex, hash, mtime), không suy đoán. Suy đoán thì ghi rõ "nghi vấn".
- Khi phát hiện fact mới → cập nhật `roadmap.md` (mục 2 + phụ lục) và bảng Ground truth ở trên.
- Ưu tiên thay đổi nhỏ, đảo ngược được; mỗi thay đổi file game phải có đường restore.
- Không chạy scan toàn bộ `dataclientonly\` (1.3GB) bằng `find`/`grep` đệ quy — rất chậm; dùng danh sách file hoặc lọc theo thư mục.
