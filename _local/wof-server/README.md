# wof-server

Server Rust cho client **名将三国 / MJSG 2.0.249.1** (emulator viết từ đầu, không có source gốc).

## Trạng thái

| Crate | Nội dung | Trạng thái |
|---|---|---|
| `proto` | Frame `u16 len \| u16 op \| payload`, hello 24B build 249.1, opcode | ✅ có test |
| `codec` | `FrameCodec` cho `tokio_util::codec::Framed` | ✅ có test |
| `gate` | TCP gate `127.0.0.1:7753`, server nói trước, log mọi frame C2S | ✅ chạy được |
| `shell` | HTTP shell `127.0.0.1:8101` (`/welcome`, `/version`, `/refreshcaptcha`, `/loginWithCardNo`, `/get_timestamp.php`, `/resolve`) | ✅ chạy được |
| `proxy` | Capture proxy `127.0.0.1:7753 → gate thật`, forward 2 chiều + log JSONL | ✅ có test |
| `world` | Zone/entity/tick (stub, `TICK_HZ = 10`) | ⬜ stub |
| `data` | 157 bảng `SGDataFile/*.dat` (đang mã hoá) | ⬜ stub |
| `persist` | sqlx + SQLite | ⬜ stub |
| `server` | binary `wof-server`, chạy shell + gate trong 1 process | ✅ |

## Chạy

```bat
D:\WOF\_local\start_rust_server.bat
```

Hoặc thủ công (cần `cargo` trong PATH):

```bat
cd /d D:\WOF\_local\wof-server
cargo run -p server --release -- --welcome ..\welcome.json
```

Tuỳ chọn:

```
--welcome <path>   welcome.json (default: ../welcome.json)
--shell <addr>     default 127.0.0.1:8101
--gate <addr>      default 127.0.0.1:7753
--version <ver>    override version (default: lấy từ welcome.json)
```

## Kiểm thử

```bat
cargo test --workspace --release
cargo clippy --workspace --all-targets --release -- -D warnings
```

Test đang có: hello khớp đúng byte của một mẫu đo được, roundtrip codec, frame bị cắt phải chờ thêm,
`len` quá nhỏ phải bị từ chối; proxy forward đúng byte hai chiều và ghi log.

## Capture proxy

```bat
cargo run -p proxy --release -- --listen 127.0.0.1:7753 --upstream 124.71.129.159:7753 --log ..\logs\traffic.jsonl
```

Mỗi dòng log là một frame: `{"t":<unix_ms>,"conn":n,"dir":"c2s|s2c","kind":"frame|raw","op":8,"len":24,"hex":"..."}`.
Nếu một chiều không decode được, proxy vẫn forward và chuyển sang `kind:"raw"`.

## Spec

`spec/protocol.spec.yaml` — nguồn sự thật của wire format, chỉ ghi cái đã đo
(`confidence: verified|guess`). Cập nhật file này trước khi sửa `proto`.

## Quy ước

- `protocol.spec.yaml` (chưa tạo) là nguồn sự thật; struct sinh từ spec.
- Không `unwrap`/`expect`/`panic!` trên đường xử lý packet.
- Mọi packet log `hex + len + op`; dựng golden traffic replay làm cổng kiểm thử.
