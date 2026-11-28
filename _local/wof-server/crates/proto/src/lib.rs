//! Wire format của WOF (MJSG) — build 2.0.249.1.
//!
//! Mọi frame TCP đều là:
//!
//! ```text
//! u16 len   (LE, tính CẢ header 4 byte)
//! u16 op    (LE)
//! [u8 payload; len - 4]
//! ```
//!
//! Server nói trước: gate gửi ngay frame `S2C_HELLO` khi client connect.

use bytes::Bytes;

pub mod op {
    /// Gate gửi ngay sau khi accept. Đo live 2026-11-28.
    pub const S2C_HELLO: u16 = 0x0008;
    /// Client gửi sau hello-ack: 71B rồi 615B (nghi login). Dùng chung 2 chiều.
    pub const C2S_LOGIN: u16 = 0x0007;
    /// Control frame: len|op|checksum|data (client gửi sau login reply).
    pub const CONTROL: u16 = 0x000F;
}

/// Độ dài header: `len` + `op`.
pub const HEADER_LEN: usize = 4;

/// `len` là `u16` nên frame tối đa 65535 byte.
pub const MAX_FRAME: usize = u16::MAX as usize;

/// Một **mẫu** payload hello (20 byte), đo trên gate thật ngày 2026-11-28.
///
/// Toàn bộ frame là `18 00 08 00` + payload này = 24 byte.
///
/// ⚠️ Gate thật **sinh payload khác nhau mỗi kết nối** (6 lần thử → 5 mẫu khác
/// nhau, 1 timeout). Cố định: `len`, `op`, `02 00`, và byte 17–19 = `00 00 00`;
/// biến đổi: offset 6–16 và 20–23 (nghi vấn nonce/session). Mẫu này dùng cho
/// gate giả khi test; khi ghép client thật phải xác định client có kiểm tra
/// các byte đó hay không.
pub const HELLO_SAMPLE_2491: [u8; 20] = [
    0x02, 0x00, b'd', b'x', b'1', b'9', b'3', b'.', b'1', b'9', b'9', b':', b'8', b'0', b'9', b'5',
    0x00, 0x01, 0x01, 0x00,
];

/// Một frame đã tách header.
#[derive(Debug, Clone, PartialEq, Eq)]
pub struct Frame {
    pub op: u16,
    pub payload: Bytes,
}

impl Frame {
    pub fn new(op: u16, payload: impl Into<Bytes>) -> Self {
        Self {
            op,
            payload: payload.into(),
        }
    }

    /// Frame hello mà gate thật gửi cho client (dùng một mẫu đo được).
    pub fn hello() -> Self {
        Self::new(op::S2C_HELLO, Bytes::from_static(&HELLO_SAMPLE_2491))
    }

    /// Độ dài cả header, đúng giá trị ghi vào trường `len`.
    pub fn encoded_len(&self) -> usize {
        HEADER_LEN + self.payload.len()
    }

    /// Serialize ra đúng byte trên dây.
    pub fn to_vec(&self) -> Vec<u8> {
        let mut out = Vec::with_capacity(self.encoded_len());
        out.extend_from_slice(&(self.encoded_len() as u16).to_le_bytes());
        out.extend_from_slice(&self.op.to_le_bytes());
        out.extend_from_slice(&self.payload);
        out
    }

    /// Tên opcode nếu biết; opcode lạ trả `"unknown"`.
    pub fn op_name(op: u16) -> &'static str {
        match op {
            op::S2C_HELLO => "S2C_HELLO",
            op::C2S_LOGIN => "LOGIN",
            _ => "unknown",
        }
    }
}

#[cfg(test)]
mod tests {
    use super::*;

    #[test]
    fn hello_is_the_frame_measured_on_the_live_gate() {
        assert_eq!(
            Frame::hello().to_vec().as_slice(),
            &[
                0x18, 0x00, 0x08, 0x00, 0x02, 0x00, 0x64, 0x78, 0x31, 0x39, 0x33, 0x2e, 0x31, 0x39,
                0x39, 0x3a, 0x38, 0x30, 0x39, 0x35, 0x00, 0x01, 0x01, 0x00,
            ]
        );
    }

    #[test]
    fn encoded_len_matches_wire_header() {
        let bytes = Frame::new(0x0001, vec![0u8; 8]).to_vec();
        assert_eq!(u16::from_le_bytes([bytes[0], bytes[1]]) as usize, bytes.len());
        assert_eq!(bytes.len(), 12);
    }
}
