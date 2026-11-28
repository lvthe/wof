# Findings — reverse Wof_x64.exe (2026-11-28)

Nguồn: dump runtime `_local/dump/wof_x64_runtime.bin` (44.3 MB, Frida, base `0x140000000`).
Mọi địa chỉ dưới đây là **RVA** (cộng base `0x140000000` khi chạy).

## 1. Tầng mạng

| RVA | Vai trò |
|---|---|
| `0x80C6C0` | pump loop: `select()` timeout **20 ms**, giữ con trỏ `netObj` |
| `0x80C3E0` | hàm gửi: lock mutex `[netObj+0x2C8]`, **pop packet từ std::list `[netObj+0x310]`**, `send()` tại `0x80C4A5`, unlock |
| `0x80D750` | recv vào buffer `[netObj+0x36C]`, tối đa `0xFFFA` |
| `0x80D250` | **parser frame**: đọc op tại `[pkt+2]`; xử lý riêng **op 6** và **op 8**; op khác → `push_back` vào list `[netObj+0x2F0]` |
| `0xA3A970` | `std::list::push_back` dùng chung (rất nhiều nơi gọi — log sẽ nhiễu nếu hook không lọc) |

Frame trên dây: `u16 len (tính cả header) | u16 op | payload`.

## 2. Object message nội bộ

Bố cục (từ constructor tại `0x16AB20`, message op `0x0F`):

```
+0x00  vtable
+0x08  byte 0 / +0x09 byte 0 / +0x0A byte 0
+0x0C  u16  opcode
+0x0E  u16  subtype (ví dụ 3 / 5 / 1)
+0x10  dword -1
+0x18  qword tham số 1
+0x20  dword tham số 2
```

Constructor tìm thấy:

| RVA constructor | op | subtype |
|---|---|---|
| `0x16AB20` | `0x0F` | 3 |
| `0x170220` | `0x08` | 5 |
| `0x168453` | `0x08` | 1 |

Caller của constructor `0x0F`: `0xE4CB6E` (hàm tra object theo id rồi dựng message).

## 3. Bảng tên message

Hàm đăng ký `0x25A030(id, name)`; trích được **413 entry** → `_local/dump/msg_table.txt`
(0x10…0x1931, gồm `MSG_C2S_*` / `MSG_S2C_*`).

## 4. Giả thuyết quan trọng

- Wire op `0x0007` / `0x0008` / `0x000F` là **opcode transport**, tách khỏi id game message.
- Code dựng **frame game message** thấy tại `0x7883BD`: `word[rax] = 0x0F` (length?),
  `word[rax+2] = 0x0E5A` (game message id) → cần xác minh lại cách đóng gói.
- Vì vậy việc hook `push_back` không thấy packet login: packet được đóng gói ở chỗ khác,
  không đi qua list `[netObj+0x310]` theo cách ta giả định (hoặc list đó dùng cho việc khác).

## 5. Việc tiếp theo

1. Xác minh bố cục frame: tìm hàm **serialize** object message → buffer wire
   (nơi ghi `len` và `op` liền nhau).
2. Tìm handler của wire op `0x0007` (login) và `0x000F` trong game logic.
3. Nếu cần plaintext: hook hàm serialize để log object trước khi đóng gói.

## 6. Cập nhật 2026-11-28 14:00

- Trace xác nhận đường đi: `send_fn(0x80C3E0)` pop từ `[netObj+0x310]`; `parser(0x80D250)`
  nhận frame, đẩy vào `[netObj+0x2F0]`; `0xA3A970` là hàm chèn 4 tham số (không phải
  `std::list::push_back` thường) nên filter theo `rcx` không khớp.
- Echo `op 0x000F` được client parse (parser chạy) nhưng **không** sinh packet mới.
- Token được client lưu tại **buffer toàn cục RVA `0x1BBE590`** (dump có "dev-token").
- Code tham chiếu buffer token: `0xE2D1BE` trong hàm `0xE2D0xx`, có các trường
  `word[..]=0x50 / 0x201 / 0x3F / 0x222` và `memcpy` dài `0x33` (51) và `0x11` (17)
  từ `[rbx+8]`, `[rbx+0x10]`, token global → **ứng viên hàm dựng login/account message**.

## 7. Serializer + mã hoá (2026-11-28 14:05)

- Hàm gửi message: `0x80AE80` = `send_message(netObj, msg, flag)`.
  - `msg[0..2) = size`, `msg[2..4) = type`; `type & 0xFF00 == 0x200` → **kênh login**
    (`netObj+0x10378`), ngược lại → **kênh game** (`netObj+8`).
  - Gọi `0x80C510(channel, msg, flag)`.
- `0x80C510` (serialize):
  ```
  frame[0..2) = len = msg.size + 8
  frame[2..4) = 7                     ; op 0x0007 = "message có checksum"
  frame[4..8) = checksum (sum bytes trong msg)
  frame[8..)  = copy msg (size byte)
  ; rồi: call [channel+0x320](frame+4, len-4, key=channel+0x330, 16)
  ;      sau đó tăng từng byte của 16-byte key tại channel+0x330
  ```
  ⇒ payload (sau 4 byte header) **bị mã hoá/obfuscate** bằng key 16 byte tiến hoá theo message.
- Msg login dựng tại `0xE2D000`: kiểm tra token ≤ 51 byte, username ≤ 17 byte; 2 block:
  `(size 0x50, type 0x201, token 0x33B)` và `(size 0x3F, type 0x222, username 0x11B)`.
- Việc tiếp: hook `[channel+0x320]` lúc runtime để lấy cặp (plaintext, ciphertext, key)
  → suy ra thuật toán; sau đó server đọc/ghi được packet.

## 8. Hai chiều mã hoá (2026-11-28 14:40)

Frida bắt được callback giải mã ở cả 2 chiều (attach qua `[netObj+0x328]`):

- **Client → server**: `cipher = plaintext XOR K`, `K = hello_client[4:16] + hello_client[0:4]`,
  lặp 16 byte. Xác nhận 12/12 phiên. Gate Rust đã giải mã đúng (`plain: 3F002202 … "dev-token"`).
- **Server → client**: client gọi cùng callback với `key = hello_server[0:16]`
  (16 byte đầu frame hello server). `cipher = plaintext XOR key` — đã kiểm chứng:
  `140008000400FB2A XOR key = 0C00000006009F52` (đúng giá trị client nhận được).
  ⇒ Reply plaintext của gate bị client giải thành rác nên bị bỏ qua.
- Gate Rust sửa để **mã hoá mọi s2c reply** bằng `hello_server[0:16]`.

## 9. Trạng thái 15:06 (sau khi gate mã hoá reply + echo checksum)

- Gate gửi reply `op 0x0007` **mã hoá đúng**: client giải mã ra `140008000400FB2A` (log `ctl after`).
- Client gửi tiếp `op 0x000F` payload `07 00 FB2A 0200` (đọc được FB2A từ reply).
- Gate echo `op 0x000F` với checksum hợp lệ, frame 14B `0E000F00 36010800 05009F52 3339`.
- Client **không** gọi callback giải mã cho frame này (chỉ 2 `ctl` cho login + op7 reply)
  ⇒ op 0x000F không đi qua nhánh decrypt; dispatcher `0x80CB00` xử lý op 15 ở nhánh **default**:
  `mov eax,[frame+4]; mov [netObj+0x1036c], eax` — lưu 4 byte vào netObj+0x1036C.
- Nhánh khác `0x80CBBD` đọc lại `[netObj+0x1036C]`, ghi vào `[frame+4]`, reset, rồi gọi `0x80C730`.
  ⇒ giá trị 4 byte này là **sequence/ack** client chờ server gửi lại trong message khác.
