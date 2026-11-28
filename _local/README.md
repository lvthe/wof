# `_local` — tool cho dự án WOF (MJSG 2.0.249.1)

Đây là **thư mục duy nhất** chứa tool/script của dự án. Không đặt script trong `D:\WOF\`
hay trong các thư mục con của game.

## Nội dung

| File | Chức năng |
|---|---|
| `shell_server.py` | HTTP shell giả (`127.0.0.1:8101`) — `/welcome`, `/version`, `/refreshcaptcha`, `/loginWithCardNo`, `/get_timestamp.php`, `/resolve`. **Ghi nguyên văn request** vào log |
| `gate_server.py` | TCP gate giả (`127.0.0.1:7753`) — gửi hello 24B của build 249.1, log mọi packet C2S |
| `welcome.json` | Response `/welcome` (1 server "Local Server", `Version 2.0.249.1`, gate `unhindered`) |
| `verify_client.py` | Kiểm tra `Version.ini` + MD5 `Wof.exe`/`Wof_x64.exe` với `Version.json` |
| `start_local.bat` | Mở 2 cửa sổ chạy shell + gate (Python) |
| `start_rust_server.bat` | Build + chạy server Rust (`wof-server\`), chiếm cùng port 8101/7753 |
| `start_proxy.bat` | Build + chạy capture proxy `127.0.0.1:7753 → 124.71.129.159:7753`, log `logs\traffic.jsonl` |
| `start_shell_only.bat` | Chạy **chỉ shell** Rust (không gate) — dùng cùng `start_proxy.bat` để capture |
| `wof-server\` | Workspace Rust: `proto`, `codec`, `gate`, `shell`, `proxy`, `world`, `data`, `persist`, `server`, `spec\` |
| `restore.bat` | Khôi phục `ShellConfig.json` từ `..\_backup` |
| `logs\shell.log` | Request/response của launcher |
| `logs\gate.log` | Packet capture của client |

## Chạy

```bat
D:\WOF\_local\start_local.bat
```

Rồi mở `D:\WOF\Launcher.exe` bằng tay. Launcher phải hiện **Local Server**,
login giả thành công, và gọi `Wof.exe`.

### Bản Rust (thay cho Python)

```bat
D:\WOF\_local\start_rust_server.bat
```

Chiếm cùng port 8101/7753 → **không chạy song song** với `start_local.bat`.
Dừng bản Python (đóng 2 cửa sổ) trước khi chạy bản Rust, và ngược lại.

### Capture protocol (M0)

```bat
D:\WOF\_local\start_proxy.bat
```

Proxy đứng giữa client và gate thật, forward nguyên byte hai chiều và ghi
`logs\traffic.jsonl`. Mỗi dòng là một sự kiện:

| `kind` | Ý nghĩa |
|---|---|
| `open` | client đã kết nối vào proxy và proxy đã nối được gate thật |
| `frame` | một frame hợp lệ (`op`, `len`, `hex`) |
| `raw` | byte không decode được (framing khác) |
| `error` | không nối được upstream |
| `close` | phiên kết thúc |

Dùng khi chạy `Wof.exe` — cần tắt mọi server local đang giữ port 7753 trước.

**Luồng capture đầy đủ (launcher → shell local → proxy → gate thật):**

```bat
D:\WOF\_local\start_shell_only.bat   :: cửa sổ 1: shell 8101, KHÔNG chiếm 7753
D:\WOF\_local\start_proxy.bat        :: cửa sổ 2: proxy 7753 -> gate thật
D:\WOF\Launcher.exe                  :: cửa sổ/ứng dụng 3
```

Launcher lấy `127.0.0.1:7753` từ `welcome.json` → client nối vào proxy → proxy
nối gate thật. Ta bắt được handshake + packet login thật, dù login có fail hay
không. Nhớ đóng các server đang giữ 8101/7753 trước.

## Test nhanh (không cần launcher)

```powershell
curl.exe -s -X POST -H "Content-Type: application/json" -d '{\"gameId\":\"MJSG\"}' http://127.0.0.1:8101/welcome
curl.exe -s -X POST -H "Content-Type: application/json" -d '{\"gameId\":\"MJSG\"}' http://127.0.0.1:8101/version
python D:\WOF\_local\verify_client.py
```

## Đọc log

- `shell.log` — dòng `REQ POST ... body='...'` là **schema thật** của request.
  Đây là thứ cần để hoàn thiện `/version` và `/loginWithCardNo` (roadmap còn thiếu).
- `gate.log` — dòng `C2S 12B len=12 op=0x0001 ...` là packet đầu tiên của client.

## Khôi phục

```bat
D:\WOF\_local\restore.bat
```

Nếu `IsConfigSanDing=true` khiến launcher tự ghi đè `ShellConfig.json`, dùng
hosts redirect (`127.0.0.1 wofshell.ruiwoo.cn`) — xem roadmap, mục Troubleshooting.

## Cấm

- Không sửa `Wof.exe` / `Wof_x64.exe` (có MD5 trong `Version.json`).
- Không bind ra `0.0.0.0`; chỉ `127.0.0.1`.
- Không chạy `Launcher.exe` khi server local chưa sẵn sàng — client đang freeze 2.0.249.1.
