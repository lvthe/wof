//! Codec cho frame WOF: `u16 len | u16 op | payload`.
//!
//! Dùng với [`tokio_util::codec::Framed`] để đọc/ghi frame trên socket.

use bytes::{Buf, BufMut, BytesMut};
use proto::{HEADER_LEN, MAX_FRAME};
use thiserror::Error;
use tokio_util::codec::{Decoder, Encoder};

use proto::Frame;

#[derive(Debug, Error)]
pub enum CodecError {
    #[error("io error: {0}")]
    Io(#[from] std::io::Error),
    #[error("frame length {0} < header length {HEADER_LEN}")]
    TooShort(usize),
    #[error("frame length {0} exceeds max {1}")]
    TooLarge(usize, usize),
}

/// Frame codec với giới hạn kích thước.
#[derive(Debug, Clone, Copy)]
pub struct FrameCodec {
    max: usize,
}

impl Default for FrameCodec {
    fn default() -> Self {
        Self::new(MAX_FRAME)
    }
}

impl FrameCodec {
    pub const fn new(max: usize) -> Self {
        Self {
            max: if max < MAX_FRAME { max } else { MAX_FRAME },
        }
    }

    pub const fn max(&self) -> usize {
        self.max
    }

    /// Bóc một frame khỏi `src` mà không cần import trait `Decoder`.
    ///
    /// Trả `Ok(None)` khi chưa đủ byte.
    pub fn decode_frame(&mut self, src: &mut BytesMut) -> Result<Option<Frame>, CodecError> {
        <Self as Decoder>::decode(self, src)
    }
}

impl Decoder for FrameCodec {
    type Item = Frame;
    type Error = CodecError;

    fn decode(&mut self, src: &mut BytesMut) -> Result<Option<Frame>, CodecError> {
        if src.len() < HEADER_LEN {
            return Ok(None);
        }
        let len = u16::from_le_bytes([src[0], src[1]]) as usize;
        if len < HEADER_LEN {
            return Err(CodecError::TooShort(len));
        }
        if len > self.max {
            return Err(CodecError::TooLarge(len, self.max));
        }
        if src.len() < len {
            // Chờ thêm byte; reserve để tránh cấp phát nhiều lần.
            src.reserve(len - src.len());
            return Ok(None);
        }
        let mut buf = src.split_to(len);
        buf.advance(2); // len
        let op = buf.get_u16_le();
        Ok(Some(Frame {
            op,
            payload: buf.freeze(),
        }))
    }
}

impl Encoder<Frame> for FrameCodec {
    type Error = CodecError;

    fn encode(&mut self, frame: Frame, dst: &mut BytesMut) -> Result<(), CodecError> {
        let len = frame.encoded_len();
        if len > self.max {
            return Err(CodecError::TooLarge(len, self.max));
        }
        dst.reserve(len);
        dst.put_u16_le(len as u16);
        dst.put_u16_le(frame.op);
        dst.put_slice(&frame.payload);
        Ok(())
    }
}

#[cfg(test)]
mod tests {
    use super::*;

    #[test]
    fn roundtrip_frame() {
        let mut codec = FrameCodec::default();
        let mut buf = BytesMut::new();
        codec
            .encode(Frame::new(0x1234, vec![1u8, 2, 3]), &mut buf)
            .unwrap();
        assert_eq!(buf.len(), 7);
        let got = codec.decode(&mut buf).unwrap().unwrap();
        assert_eq!(got.op, 0x1234);
        assert_eq!(&got.payload[..], &[1, 2, 3]);
        assert!(buf.is_empty());
    }

    #[test]
    fn hello_decodes_back_to_hello() {
        let mut codec = FrameCodec::default();
        let mut buf = BytesMut::from(&Frame::hello().to_vec()[..]);
        let got = codec.decode(&mut buf).unwrap().unwrap();
        assert_eq!(got, Frame::hello());
    }

    #[test]
    fn partial_frame_waits() {
        let mut codec = FrameCodec::default();
        let wire = Frame::hello().to_vec();
        let mut buf = BytesMut::from(&wire[..10]);
        assert!(codec.decode(&mut buf).unwrap().is_none());
        buf.extend_from_slice(&wire[10..]);
        assert!(codec.decode(&mut buf).unwrap().is_some());
    }

    #[test]
    fn rejects_short_length() {
        let mut codec = FrameCodec::default();
        let mut buf = BytesMut::from(&[0x02u8, 0x00, 0x08, 0x00][..]);
        assert!(matches!(codec.decode(&mut buf), Err(CodecError::TooShort(2))));
    }
}
