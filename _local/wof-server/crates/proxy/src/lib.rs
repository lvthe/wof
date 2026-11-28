//! Capture proxy TCP: chèn giữa game client và gate thật.
//!
//! `Wof.exe → proxy (127.0.0.1:7753) → 124.71.129.159:7753`
//!
//! Byte được forward **nguyên vẹn** hai chiều; đồng thời mỗi frame được decode
//! (`u16 len | u16 op | payload`) và ghi ra JSONL để dựng golden traffic replay.
//!
//! Nếu một chiều không decode được (framing khác ở giai đoạn sau), proxy vẫn
//! chạy tiếp và chuyển sang log raw cho chiều đó — không làm hỏng phiên.

use std::io::Write as _;
use std::net::SocketAddr;
use std::path::PathBuf;
use std::sync::atomic::{AtomicU64, Ordering};
use std::sync::{Arc, Mutex};
use std::time::{SystemTime, UNIX_EPOCH};

use bytes::BytesMut;
use proto::Frame;
use tokio::io::{AsyncRead, AsyncReadExt, AsyncWrite, AsyncWriteExt};
use tokio::net::{TcpListener, TcpStream};
use tracing::{info, warn};

use codec::FrameCodec;

#[derive(Debug, Clone)]
pub struct ProxyConfig {
    pub listen: SocketAddr,
    pub upstream: String,
    pub log_path: Option<PathBuf>,
}

#[derive(Debug, Clone, Copy)]
enum Dir {
    C2s,
    S2c,
}

impl Dir {
    fn as_str(self) -> &'static str {
        match self {
            Dir::C2s => "c2s",
            Dir::S2c => "s2c",
        }
    }
}

/// Bind cổng và chạy proxy tới khi process dừng.
pub async fn run(cfg: ProxyConfig) -> anyhow::Result<()> {
    let listener = TcpListener::bind(cfg.listen).await?;
    run_on(listener, cfg).await
}

/// Như [`run`] nhưng nhận listener đã bind sẵn (dùng cho test).
pub async fn run_on(listener: TcpListener, cfg: ProxyConfig) -> anyhow::Result<()> {
    let listen = listener.local_addr()?;
    info!(
        %listen,
        upstream = %cfg.upstream,
        log = ?cfg.log_path,
        "proxy listening"
    );

    let log = match &cfg.log_path {
        Some(p) => Some(Arc::new(TrafficLog::create(p)?)),
        None => None,
    };
    let conn_ids = Arc::new(AtomicU64::new(0));

    loop {
        let (client, peer) = match listener.accept().await {
            Ok(v) => v,
            Err(e) => {
                warn!(error = %e, "accept failed");
                continue;
            }
        };
        let upstream = cfg.upstream.clone();
        let log = log.clone();
        let conn = conn_ids.fetch_add(1, Ordering::Relaxed) + 1;

        tokio::spawn(async move {
            let server = match TcpStream::connect(&upstream).await {
                Ok(s) => s,
                Err(e) => {
                    warn!(conn, %peer, %upstream, error = %e, "upstream connect failed");
                    record_event(
                        &log,
                        conn,
                        "error",
                        &format!(
                            r#""peer":"{}","upstream":"{}","msg":"{}""#,
                            escape(&peer.to_string()),
                            escape(&upstream),
                            escape(&e.to_string())
                        ),
                    );
                    return;
                }
            };
            let _ = server.set_nodelay(true);
            let _ = client.set_nodelay(true);
            info!(conn, %peer, %upstream, "connected");
            record_event(
                &log,
                conn,
                "open",
                &format!(
                    r#""peer":"{}","upstream":"{}""#,
                    escape(&peer.to_string()),
                    escape(&upstream)
                ),
            );

            let (cr, cw) = client.into_split();
            let (sr, sw) = server.into_split();
            let a = pump(cr, sw, Dir::C2s, conn, log.clone());
            let b = pump(sr, cw, Dir::S2c, conn, log.clone());
            let _ = tokio::join!(a, b);
            info!(conn, %peer, "closed");
            record_event(&log, conn, "close", r#""peer":"-""#);
        });
    }
}

async fn pump<R, W>(mut r: R, mut w: W, dir: Dir, conn: u64, log: Option<Arc<TrafficLog>>)
where
    R: AsyncRead + Unpin,
    W: AsyncWrite + Unpin,
{
    let mut codec = FrameCodec::default();
    let mut pending = BytesMut::new();
    let mut chunk = vec![0u8; 16 * 1024];
    let mut decoding = true;

    loop {
        let n = match r.read(&mut chunk).await {
            Ok(0) => break,
            Ok(n) => n,
            Err(e) => {
                warn!(conn, dir = dir.as_str(), error = %e, "read error");
                break;
            }
        };
        if let Err(e) = w.write_all(&chunk[..n]).await {
            warn!(conn, dir = dir.as_str(), error = %e, "write error");
            break;
        }
        let _ = w.flush().await;

        if decoding {
            pending.extend_from_slice(&chunk[..n]);
            loop {
                match codec.decode_frame(&mut pending) {
                    Ok(Some(frame)) => record(&log, conn, dir, &frame),
                    Ok(None) => break,
                    Err(e) => {
                        warn!(conn, dir = dir.as_str(), error = %e, "decode failed, logging raw from now on");
                        decoding = false;
                        pending.clear();
                        record_raw(&log, conn, dir, &chunk[..n]);
                        break;
                    }
                }
            }
        } else {
            record_raw(&log, conn, dir, &chunk[..n]);
        }
    }

    let _ = w.shutdown().await;
}

fn unix_millis() -> u128 {
    SystemTime::now()
        .duration_since(UNIX_EPOCH)
        .map(|d| d.as_millis())
        .unwrap_or_default()
}

fn record(log: &Option<Arc<TrafficLog>>, conn: u64, dir: Dir, frame: &Frame) {
    info!(
        conn,
        dir = dir.as_str(),
        op = format!("0x{:04x}", frame.op),
        name = Frame::op_name(frame.op),
        len = frame.encoded_len(),
        hex = %hex(&frame.to_vec()),
        "frame"
    );
    if let Some(log) = log {
        log.write_line(&format!(
            r#"{{"t":{},"conn":{},"dir":"{}","kind":"frame","op":{},"op_name":"{}","len":{},"hex":"{}"}}"#,
            unix_millis(),
            conn,
            dir.as_str(),
            frame.op,
            Frame::op_name(frame.op),
            frame.encoded_len(),
            hex(&frame.to_vec()),
        ));
    }
}

fn record_raw(log: &Option<Arc<TrafficLog>>, conn: u64, dir: Dir, bytes: &[u8]) {
    warn!(
        conn,
        dir = dir.as_str(),
        len = bytes.len(),
        hex = %hex(bytes),
        "raw bytes (undecoded)"
    );
    if let Some(log) = log {
        log.write_line(&format!(
            r#"{{"t":{},"conn":{},"dir":"{}","kind":"raw","len":{},"hex":"{}"}}"#,
            unix_millis(),
            conn,
            dir.as_str(),
            bytes.len(),
            hex(bytes),
        ));
    }
}

/// Ghi một dòng sự kiện: `{"t":..,"conn":..,"kind":"open|close|error",<fields>}`.
fn record_event(log: &Option<Arc<TrafficLog>>, conn: u64, kind: &str, fields: &str) {
    if let Some(log) = log {
        log.write_line(&format!(
            r#"{{"t":{},"conn":{},"kind":"{}",{}}}"#,
            unix_millis(),
            conn,
            kind,
            fields,
        ));
    }
}

fn escape(s: &str) -> String {
    let mut out = String::with_capacity(s.len());
    for c in s.chars() {
        match c {
            '"' => out.push_str("\\\""),
            '\\' => out.push_str("\\\\"),
            '\n' => out.push_str("\\n"),
            '\r' => out.push_str("\\r"),
            '\t' => out.push_str("\\t"),
            c if (c as u32) < 0x20 => out.push(' '),
            c => out.push(c),
        }
    }
    out
}

fn hex(bytes: &[u8]) -> String {
    const LIMIT: usize = 512;
    let mut s = String::with_capacity(bytes.len().min(LIMIT) * 2 + 3);
    for b in bytes.iter().take(LIMIT) {
        s.push_str(&format!("{b:02X}"));
    }
    if bytes.len() > LIMIT {
        s.push_str("...");
    }
    s
}

struct TrafficLog {
    file: Mutex<std::fs::File>,
}

impl TrafficLog {
    fn create(path: &PathBuf) -> std::io::Result<Self> {
        if let Some(dir) = path.parent() {
            std::fs::create_dir_all(dir)?;
        }
        let file = std::fs::OpenOptions::new()
            .create(true)
            .append(true)
            .open(path)?;
        Ok(Self {
            file: Mutex::new(file),
        })
    }

    fn write_line(&self, line: &str) {
        if let Ok(mut f) = self.file.lock() {
            let _ = writeln!(f, "{line}");
        }
    }
}

#[cfg(test)]
mod tests {
    use super::*;
    use std::time::Duration;
    use tokio::io::{AsyncReadExt, AsyncWriteExt};
    use tokio::net::TcpListener;

    #[tokio::test]
    async fn forwards_bytes_both_ways_and_logs_frames() {
        // upstream giả: gửi hello rồi đọc 12 byte client gửi
        let up = TcpListener::bind("127.0.0.1:0").await.unwrap();
        let up_addr = up.local_addr().unwrap();
        let up_task = tokio::spawn(async move {
            let (mut s, _) = up.accept().await.unwrap();
            s.write_all(&Frame::hello().to_vec()).await.unwrap();
            let mut buf = [0u8; 12];
            s.read_exact(&mut buf).await.unwrap();
            buf
        });

        let listener = TcpListener::bind("127.0.0.1:0").await.unwrap();
        let listen = listener.local_addr().unwrap();
        let log_path = std::env::temp_dir().join(format!(
            "wof-proxy-test-{}-{:?}.jsonl",
            std::process::id(),
            std::thread::current().id()
        ));
        let _ = std::fs::remove_file(&log_path);

        let cfg = ProxyConfig {
            listen,
            upstream: up_addr.to_string(),
            log_path: Some(log_path.clone()),
        };
        let proxy = tokio::spawn(async move { run_on(listener, cfg).await });

        let mut client = TcpStream::connect(listen).await.unwrap();
        let mut hello = [0u8; 24];
        client.read_exact(&mut hello).await.unwrap();
        assert_eq!(&hello[..], &Frame::hello().to_vec()[..]);

        let frame = [0x0c, 0x00, 0x01, 0x00, 1, 2, 3, 4, 5, 6, 7, 8];
        client.write_all(&frame).await.unwrap();
        client.flush().await.unwrap();

        let seen = up_task.await.unwrap();
        assert_eq!(seen, frame);

        // log được ghi bất đồng bộ; chờ tối đa 2s
        let mut text = String::new();
        for _ in 0..40 {
            text = std::fs::read_to_string(&log_path).unwrap_or_default();
            if text.contains("\"dir\":\"s2c\"") && text.contains("\"dir\":\"c2s\"") {
                break;
            }
            tokio::time::sleep(Duration::from_millis(50)).await;
        }
        assert!(text.contains(r#""kind":"frame","op":8"#), "log: {text}");
        assert!(text.contains(r#""dir":"c2s""#), "log: {text}");

        proxy.abort();
        let _ = std::fs::remove_file(&log_path);
    }
}
