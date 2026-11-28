# HANDOFF — tiếp tục phiên sau (2026-11-28 15:45)

Trạng thái: **transport + luồng login giả đã phá tới kênh game**. Client mở **kết nối thứ 2**
(game channel), chạy handshake `0x0301` + `0x0328` — đã giải mã đúng 100%.
Còn lại: **dữ liệu vào world** (sau khi client vào chế độ in-game).

---

## 1. Đang chạy được gì

```bat
D:\WOF\_local\run_login_flow.bat        :: tự elevate: kill cũ -> build -> gate --login-flow -> chạy client trực tiếp
```

- Log: `_local\logs\gate-runN.jsonl` (JSONL, mỗi frame 2 chiều + message đã giải mã).
- Đọc nhanh: `python -I _local\parse_gate.py _local\logs\gate-runN.jsonl`
- Client nhận argv y như launcher: `Wof_x64.exe MJSG 1 127.0.0.1 7753 名将三国 浴火重生 dev-token admin`.
- Client cần ~2'50" mới kết nối.

### Frida (đã sửa xong 2026-11-28 16:00)

Trước đó `import frida` crash access violation trong `python313.dll`. **Nguyên nhân thật**:
file `_local\dis.py` (tool disassemble) **trùng tên module chuẩn `dis`**; frida import gián tiếp
`inspect`→`dis` nên nạp nhầm → crash. Đã đổi tên thành `_local\rva_dis.py` → frida chạy lại bình thường.
**Quy tắc**: không đặt file trong `_local` trùng tên module chuẩn Python (`dis.py`, `json.py`, `socket.py`…).

## 2. Luồng login (đã kiểm chứng end-to-end)

```
[login channel]  client op8 hello (24B, payload random)  ->  key c2s
                 client op7  login (size 0x3F, type 0x0222, "dev-token")
[login channel]  SERVER op7  0x0208  -> client mở TCP thứ 2 tới ip:port
[game  channel]  client op8 hello -> key riêng cho kênh này
[login channel]  SERVER op7  0x0302  -> client gửi 0x0301 + 0x0328 trên kênh game
[login channel]  SERVER op7  0x0206  -> client tạo world object, P=2 (in-game)
```

### Message 0x0208 — "login OK + địa chỉ game server" (size 0x12)

| offset | kiểu | ý nghĩa |
|---|---|---|
| +0x00 | u16 | size = 0x12 (tổng msg) |
| +0x02 | u16 | type = 0x0208 |
| +0x04 | u32 | id1 — client echo lại trong 0x0301 (+4) |
| +0x08 | 4B | IPv4 dạng in_addr (byte trong bộ nhớ, ví dụ `7F 00 00 01`) |
| +0x0C | u32 | id2 — client echo lại trong 0x0301 (+8) |
| +0x10 | u16 | port, **host order** (client tự htons) |

Client: `0x80B1E2` lưu id1/id2, `0x80C730` reset kênh game, `0x80DE50`→`0x80DAD0`
(socket/htons/connect + thread `0x80C6C0`). `inet_ntoa` cho ip, log "%d.%d.%d.%d:%d".

### Message client gửi trên kênh game (đã giải mã)

```
0x0301 (32B): 20 00 01 03 | id1(4) | id2(4) | 45 B3 99 00 | 12 byte cố định + 4 random
0x0328 (21B): 15 00 28 03 | dword = IP client (vd 0x01401DAC = 1.64.29.172)
              | "0250" + 4 byte random + "3DF3" + NUL      (13 byte)
```

## 3. Key + format (chốt 2026-11-28)

```
frame:  u16 len (LE, tính cả header) | u16 op (LE) | payload

op 7 payload (s2c):  checksum(u32 LE) | msg          ; msg = u16 size | u16 type | data
  - mã hoá: payload XOR key, key lặp 16B, từ index 0
  - client kiểm: len == size+8  &&  checksum == (sum các byte của msg & 0xFFFFFFFF)
  - key s2c = 16 byte đầu của frame hello server (gate); tiến hoá: key[i] += i  sau mỗi msg
op 7 payload (c2s):  4 byte checksum | msg mã hoá (XOR key, bắt đầu index 0 tại payload[4])
  - key c2s = hello_client[4:16] + hello_client[0:4]
  - tiến hoá c2s: key[i] += i + 4  sau mỗi message (đo 38/38 message, sống)
```

Kiểm chứng: key s2c `+= i` — client thật nhận đúng tất cả 0x0208/0x0302/0x0206 ta gửi.

## 4. State machine phía client

| RVA | Vai trò |
|---|---|
| `0x80B060` | handler message **kênh login**: 0x206 no-op, 0x208 login OK, 0x302 → gửi 0x301+0x328, 0x310 ngắt |
| `0xE42FD0` | vòng pump: `0x80B310` (login chan `netObj+0x10378`) → `0x80B350` (game chan `netObj+8`) → `0xE429D0` |
| `0xE429D0` | state machine session; P tại `RVA 0x1BA4010`: **0x206 → P=2** (vào game, tạo object `this+0x98`), 0x307→P=1, 0x312→G=4, 0x310→P=3 (ngắt) |
| `0x7C4190` | (vtable+0xA0) được gọi khi 0x206: `new(0x78)` + ctor `0x2427C0` → object world |
| `0x7C36A0` | (vtable+0x90) dispatch khi P==2 → gọi world obj `vt+0x10` = `0x2430A0` (stream append) |
| `0x2423C0` / `0x242480` | parser stream message của world object |

Object world: vtable `RVA 0x16A0D48`, ctor `0x2427C0`.

## 5. Việc tiếp theo

### Đã xác nhận bằng Frida (2026-11-28 16:26)

| Sự kiện | Trace |
|---|---|
| `0x0206` → vào game | `sm type=0x206 p_before=0 p_after=2`, `enter_game`, world obj `0x…fc970` được tạo |
| `0x0307` = **logout** (không phải login OK) | `sm type=0x307 p_before=2 p_after=1` |
| World object nhận message | `world type=0x0811/0x0813/0x0307/0x0302` (nhưng chỉ buffer, không handler) |
| **Nút chặn thật** | biến `conn` @`0x1BA3CDC` **luôn = 0**; pump `0xE42E60` chỉ chạy khi `conn >= 2` |
| Setter của `conn` | `0xE42A7C` (=0, trong handler 0x206), `0xE42F5A` (=3 khi 0x307), `0xE42F6F` (=4 khi 0x80A), `0x736F73` (=7), `0x814CFC` (=2 — chỉ trong code **replay**) |
| Registry handler world | class vtable `0x14CA7C0`, 54 type (0x0807/0x080A/0x1501/0x1529/0x0811…), **chưa hề được tạo** trong phiên → quét bộ nhớ 0 instance |
| Hộp thoại lỗi | mojibake GBK-as-Latin1 → **"服务器连接失败，请重新登录"** (*kết nối server thất bại, đăng nhập lại*) |
| Ép `conn=2` bằng Frida | pump chạy ngay nhưng nhảy **state 9 (kick, op5)** rồi lặp vô hạn ⇒ `conn=2` chỉ là hệ quả; **phải có session thật** (dữ liệu phiên) thì client mới chạy |
| Mọi chỗ ghi `conn` (quét 2 cách bù nhau) | `0xE42A7C`=0 (handler 0x206), `0xE42ED6`/`0xE42F60` (từ ebx/ecx), `0xE42F6F`=4 (0x80A), `0x736F73`=7, `0x814CFC`=2 (**chỉ trong code replay**) — không có chỗ nào set =2 cho luồng mạng |

### Bước kế tiếp

| Thí nghiệm đã làm | Kết quả |
|---|---|
| Probe `0x0813`, `0x0811` | client nhận vào world object nhưng **không handler** (type không có trong registry 54 type) → không phản ứng |
| Probe `0x0307` | **P: 2 → 1** (đây là logout) |
| Probe dãy `0x0303..0x030F`, `0x0311..0x0314` (16 frame) | tất cả được state machine nhận, `P`=2, **`conn` vẫn 0** → không type nào mở phiên |
| Ép `conn=2` bằng Frida | pump chạy → **tự kick (state 9, op5)** và lặp vô hạn ⇒ cần dữ liệu phiên thật, không phải chỉ biến |
| Quét bộ nhớ runtime tìm registry vtable `0x14CA7C0` | **0 instance** — world client chưa từng được tạo |

**Kết luận**: `conn=2` chỉ được set trong code phát lại replay (`0x814CFC`); luồng mạng **không có** chỗ nào set.
Factory tạo world client 35KB: `0xE10430` (alloc `0x8B40`, gọi ctor `0x737B50` → registry `0x73AC30`),
nằm trong bảng hàm tại `~0x15C9608`; **chưa từng được gọi** trong mọi phiên của ta.

**Hướng tiếp theo (đề xuất)**
1. Quét runtime tìm object có vtable `0x1415C9608` (chủ sở hữu factory `0xE10430`) để biết ai gọi nó.
2. Kiểm tra giả thuyết client cần **thao tác UI** ("进入游戏"/bấm nút) chứ không phải message mạng —
   chụp màn hình client sau khi handshake để xem có nút/menu không.
3. Đọc hàm `0x814CFC` (đang set `conn=2` cho replay) — nếu luồng mạng dùng lại hàm này thì cần
   tham số gì.

### Kết quả quét runtime (2026-11-28 16:54) — QUAN TRỌNG

- Class chủ của factory `0xE10430` (offset `+0x2D8`) là **`CUIClientSection`** (RTTI
  `.?AVCUIClientSection@@`, vtable `0x15C9608`, RTTI locator `0x1417762F0`).
- Lúc boot client tạo **2 instance** `CUIClientSection` (heap `0x5869BC0`, `0x586A390` — địa chỉ
  thay đổi mỗi phiên).
- Chuỗi tạo phiên/world (đều là method của `CUIClientSection`):
  `vt+0x2B8 = 0xE10A80` và `vt+0x2C0 = 0xE105C0` → `0x78E560` / `0x78E220` → `0x78DFA0`
  → `vt+0x2D8 = 0xE10430` (alloc `0x8B40`, ctor `0x737B50` → registry handler `0x73AC30`).
- **Đã hook cả 4 hàm trên trong phiên thật: KHÔNG hàm nào bắn** ⇒ client **chưa từng thử** tạo
  world client. Nút chặn nằm *thượng nguồn* (sự kiện UI / “enter section”), không phải message mạng
  ta gửi.
- Công cụ mới: `attach_rtti.py` (đọc tên class từ địa chỉ heap), `xref_rip.py`, `attach_registry.py`.

**Gợi ý mạnh**: `CUIClientSection` = “section” (map/scene) của UI ⇒ nhiều khả năng client chỉ tạo
world khi nhận **lệnh vào section** (teleport/insert stage) hoặc khi người chơi bấm vào UI.

**Lưu ý công cụ**: `run_probe.bat` phải dùng `%*` (không phải `%1`) vì cmd coi dấu phẩy là dấu phân
cách token → danh sách probe bị cắt còn 1 frame (đã sửa).

### Công cụ đã có

- `frida_trace.py`: hook parser/dispatch/logic/**sm (P + conn)**/vt90/enter_game/world/queue_get/crypt/ws2_32.
- `run_probe.bat <hexframe>[,<hexframe>...]`: gate `--login-flow --probe` + trace (elevated).
- `attach_registry.py`: quét vtable registry trong client đang chạy.
- `xref_rip.py`: quét mọi lệnh RIP-relative tới 1 RVA (capstone, skipdata).
- `parse_gate.py`: timeline log gate.

## 6. Bản đồ file

| File | Mục đích |
|---|---|
| `_local\run_login_flow.bat` | **Nút chính**: elevated, build + gate `--login-flow` + client |
| `_local\test_login_flow.py` | test offline luồng gate (không cần client): hello→login→0x208→0x0302 |
| `_local\parse_gate.py` | in timeline log gate |
| `_local\rva_dis.py` | disassemble RVA từ dump (`python -I rva_dis.py 0x80CC4A`) — **không đặt tên `dis.py`** (che module chuẩn, làm frida crash) |
| `_local\xref.py` | tìm call site tới 1 RVA |
| `_local\wof-server\` | workspace Rust (gate có `--login-flow`) |
| `_local\dump\wof_x64_runtime.bin` | dump runtime 44.3MB (offset == RVA) |
| `_local\logs\gate-run4.jsonl` | mẫu đầy đủ: handshake game channel đã giải mã |
| `_local\frida_trace.py` | hook runtime (hiện KHÔNG dùng được vì frida hỏng) |

## 7. Bẫy vận hành

- Client + gate chạy **elevated**; taskkill/Stop-Process từ shell thường sẽ fail im lặng.
  Dùng `run_login_flow.bat` (nó tự kill + build + chạy).
- Gate exe bị khoá khi đang chạy → `cargo build` fail (Access denied). `cargo check` thì OK.
- Port 7753 phải trống. Shell 8101 chạy riêng (`python _local\shell_server.py`), không bắt buộc.
- Encoding: log/ini game = GBK; JSON = UTF-8.
- Chỉ offline/cá nhân/học tập; không phân phối.
