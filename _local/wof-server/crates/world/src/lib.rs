//! Trạng thái thế giới: zone, entity, tick.
//!
//! Stub — chỉ có tham số tick đã chốt trong roadmap (Phase 3.5.5).
//! Logic thật (player/monster/zone) thêm sau khi có protocol spec.

/// Tick rate đề xuất cho world (Hz). 10 Hz đủ cho 2D side-scrolling.
pub const TICK_HZ: u32 = 10;

/// Chu kỳ một tick.
pub const TICK_INTERVAL: std::time::Duration =
    std::time::Duration::from_millis(1000 / TICK_HZ as u64);
