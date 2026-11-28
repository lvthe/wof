//! Lớp dữ liệu: 157 bảng trong `SGDataFile/`.
//!
//! Stub — chưa đọc được dữ liệu vì các file `.dat` bị mã hoá
//! (xem roadmap Phase 3.5.2). Chỉ ghi lại header đã xác nhận.

/// Header 16 byte của mọi file `.dat`.
pub const DAT_HEADER_LEN: usize = 16;

/// Magic `'C'` ở offset 4 của header.
pub const DAT_MAGIC: u32 = 0x43;
