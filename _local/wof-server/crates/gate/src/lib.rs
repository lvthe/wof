//! Gate TCP giả lập.
//!
//! Hành vi giống gate thật:
//! 1. accept kết nối,
//! 2. gửi ngay frame `S2C_HELLO` (24 byte, build 2.0.249.1),
//! 3. log mọi frame client gửi lên (hex, op, len),
//! 4. nếu opcode nằm trong `replies`, gửi lại reply tương ứng.
//!
//! Reply cấu hình được qua CLI (`--reply 7=hex --reply 15=hex`) để thử nghiệm
//! mà không phải sửa code.

use std::collections::HashMap;
use std::io::Write as _;
use std::net::{IpAddr, SocketAddr};
use std::path::PathBuf;
use std::sync::atomic::{AtomicBool, Ordering};
use std::sync::{Arc, Mutex};
use std::time::{Duration, SystemTime, UNIX_EPOCH};

use bytes::Bytes;
use futures_util::{SinkExt, StreamExt};
use proto::{Frame, MAX_FRAME};
use tokio::net::{TcpListener, TcpStream};
use tokio_util::codec::Framed;
use tracing::{info, warn};

use codec::FrameCodec;

/// Cấu hình gate.
#[derive(Debug, Clone, Default)]
pub struct GateConfig {
    /// opcode -> payload trả lời.
    pub replies: HashMap<u16, Bytes>,
    /// Ghi log JSONL ra file (ngoài stdout).
    pub log_path: Option<PathBuf>,
    /// Nếu true: với mọi frame client gửi, trả lời bằng chính payload đó
    /// nhưng có checksum hợp lệ (checksum(4) = sum(data), data = payload client).
    pub ctl_echo: bool,
    /// Bật luồng login giả (RE 2026-11-28): khi nhận login `type 0x0222`,
    /// trả message `type 0x0208` (login OK + địa chỉ game server = chính gate),
    /// rồi gửi `type 0x0302` định kỳ để client chạy tiếp 0x301/0x328 trên kênh game.
    pub login_flow: bool,
    /// Các frame RAW gửi trên kênh game ngay sau khi client gửi xong `0x0328`
    /// (probe dò message world). Không mã hoá.
    pub probe_frames: Vec<proto::Frame>,
}

/// Type message kênh login (payload sau 4 byte checksum), đo từ client.
const MSG_LOGIN_REQ: u16 = 0x0222;
/// Server -> client: init session, gate THẬT gửi ngay sau hello
/// (giải mã frame thật `0C000700140008000400FB2A` → `0C000000 04000602`).
const MSG_INIT: u16 = 0x0206;
/// Server -> client: login OK kèm địa chỉ game server.
const MSG_LOGIN_OK: u16 = 0x0208;
/// Server -> client: cho phép đi tiếp (client gửi 0x301/0x328 trên kênh game).
const MSG_GO: u16 = 0x0302;
/// Client -> server trên kênh game: message thứ 2 của handshake (mang token).
const MSG_TOKEN: u16 = 0x0328;

/// Kết nối đầu tiên trong process = kênh login của client.
static FIRST_CONN: AtomicBool = AtomicBool::new(false);

/// Chạy gate tới khi process bị dừng.
pub async fn run(addr: SocketAddr) -> anyhow::Result<()> {
    run_with(addr, GateConfig::default()).await
}

/// Như [`run`] nhưng có cấu hình.
pub async fn run_with(addr: SocketAddr, cfg: GateConfig) -> anyhow::Result<()> {
    let listener = TcpListener::bind(addr).await?;
    let log = match &cfg.log_path {
        Some(p) => Some(Arc::new(FileLog::create(p)?)),
        None => None,
    };
    let mut opcodes: Vec<u16> = cfg.replies.keys().copied().collect();
    opcodes.sort_unstable();

    info!(
        addr = %addr,
        hello = %hex(&Frame::hello().to_vec()),
        replies = ?opcodes,
        log = ?cfg.log_path,
        "gate listening (server speaks first)"
    );

    loop {
        let (stream, peer) = match listener.accept().await {
            Ok(v) => v,
            Err(e) => {
                warn!(error = %e, "accept failed");
                continue;
            }
        };
        let cfg = cfg.clone();
        let log = log.clone();
        tokio::spawn(async move {
            if let Err(e) = handle(stream, peer, cfg, log).await {
                warn!(%peer, error = %e, "connection ended with error");
            }
        });
    }
}

async fn handle(
    stream: TcpStream,
    peer: SocketAddr,
    cfg: GateConfig,
    log: Option<Arc<FileLog>>,
) -> anyhow::Result<()> {
    // Kết nối đầu tiên của client = kênh login (client biết địa chỉ từ argv);
    // các kết nối sau = kênh game (địa chỉ do ta trả trong 0x0208).
    let is_login_conn = !FIRST_CONN.swap(true, Ordering::Relaxed);
    let _ = stream.set_nodelay(true);
    // Địa chỉ gate này — dùng làm "game server" trong message 0x0208.
    let local = stream.local_addr().ok();
    let mut framed = Framed::new(stream, FrameCodec::new(MAX_FRAME));
    // Key ma hoa chieu server->client = 16 byte dau cua frame hello server gui
    let hello_bytes = Frame::hello().to_vec();
    let mut s2c_key = [0u8; 16];
    s2c_key.copy_from_slice(&hello_bytes[0..16]);
    // Key giai ma chieu client->server, tinh tu hello 24B dau tien cua client.
    let mut c2s_key: Option<[u8; 16]> = None;

    info!(%peer, "connect");
    event(&log, peer, "open", "");
    framed.send(Frame::hello()).await?;
    let hello = Frame::hello();
    info!(%peer, bytes = hello.encoded_len(), "s2c hello");
    event(&log, peer, "s2c", &hex(&hello.to_vec()));

    let mut login_done = false;
    let mut go_ticks: u32 = 0;
    let mut probe_sent = false;
    let mut ticker = tokio::time::interval(Duration::from_millis(1500));
    ticker.set_missed_tick_behavior(tokio::time::MissedTickBehavior::Delay);

    'conn: loop {
        tokio::select! {
            item = framed.next() => {
                let Some(item) = item else { break 'conn };
                let frame = match item {
                    Ok(f) => f,
                    Err(e) => {
                        warn!(%peer, error = %e, "decode error");
                        event(&log, peer, "error", &format!("decode: {e}"));
                        break 'conn;
                    }
                };
                info!(
                    %peer,
                    op = format!("0x{:04x}", frame.op),
                    name = Frame::op_name(frame.op),
                    payload_len = frame.payload.len(),
                    hex = %hex(&frame.payload),
                    "c2s"
                );
                event(&log, peer, "c2s", &format!("op=0x{:04x} len={}", frame.op, frame.payload.len()));
                log_frame(&log, peer, "c2s", frame.op, &frame.to_vec());

                // ghi lai hello cua client de tinh key XOR
                if frame.op == proto::op::S2C_HELLO && c2s_key.is_none() {
                    let full = frame.to_vec();
                    if full.len() == 24 {
                        let mut k = [0u8; 16];
                        k[..12].copy_from_slice(&full[4..16]);
                        k[12..].copy_from_slice(&full[0..4]);
                        c2s_key = Some(k);
                        event(&log, peer, "key", &hex(&k));
                        // Gate THAT gui 0x0206 ngay sau hello (do tu traffic that
                        // 2026-11-28: `0C000700140008000400FB2A` giai ma ra 0x0206).
                        if cfg.login_flow && is_login_conn && !login_done {
                            let data = [0x04u8, 0x00, MSG_INIT as u8, (MSG_INIT >> 8) as u8];
                            send_op7(&mut framed, &log, peer, &mut s2c_key, &data).await?;
                            event(&log, peer, "flow", "sent 0x0206 init (ngay sau hello)");
                        }
                    }
                }

                // giai ma message op 0x0007, key tien hoa sau moi message ma hoa
                let mut plain: Option<Vec<u8>> = None;
                if frame.op == proto::op::C2S_LOGIN
                    && frame.payload.len() > 4
                    && let Some(k) = c2s_key.as_mut()
                {
                    let msg = xor_apply(&frame.payload[4..], k);
                    info!(%peer, plain = %hex(&msg), "decrypted msg");
                    event(&log, peer, "plain", &hex(&msg));
                    if msg.len() >= 4 && (u16::from_le_bytes([msg[2], msg[3]]) & 0xff00) != 0 {
                        evolve_key_c2s(k);
                    }
                    plain = Some(msg);
                }

                // luong login: login (0x0222) -> 0x0208 (login OK + dia chi game server)
                if cfg.login_flow
                    && !login_done
                    && let Some(msg) = &plain
                    && msg.len() >= 4
                    && u16::from_le_bytes([msg[2], msg[3]]) == MSG_LOGIN_REQ
                {
                    let data = build_login_ok(local);
                    send_op7(&mut framed, &log, peer, &mut s2c_key, &data).await?;
                    login_done = true;
                    event(&log, peer, "flow", "sent 0x0208 login-ok + game server addr");
                }

                // probe: gui cac frame raw (khong ma hoa) sau khi client gui xong 0x0328
                if !cfg.probe_frames.is_empty()
                    && !probe_sent
                    && let Some(msg) = &plain
                    && msg.len() >= 4
                    && u16::from_le_bytes([msg[2], msg[3]]) == MSG_TOKEN
                {
                    probe_sent = true;
                    for pf in &cfg.probe_frames {
                        log_frame(&log, peer, "s2c", pf.op, &pf.to_vec());
                        framed.send(pf.clone()).await?;
                        event(
                            &log,
                            peer,
                            "flow",
                            &format!("sent probe op=0x{:04x} {}", pf.op, hex(&pf.payload)),
                        );
                    }
                }

                if cfg.ctl_echo && frame.op == proto::op::CONTROL && !cfg.replies.contains_key(&frame.op) {
                    let data = frame.payload.clone();
                    let sum: u32 = data.iter().map(|b| *b as u32).sum();
                    let mut pay = Vec::with_capacity(4 + data.len());
                    pay.extend_from_slice(&sum.to_le_bytes());
                    pay.extend_from_slice(&data);
                    let enc = xor_apply(&pay, &s2c_key);
                    info!(%peer, op = format!("0x{:04x}", frame.op),
                          sum = sum, plain = %hex(&pay), "s2c ctl echo (checksum hop le)");
                    let out = Frame::new(frame.op, enc);
                    log_frame(&log, peer, "s2c", frame.op, &out.to_vec());
                    framed.send(out).await?;
                }

                if let Some(reply) = cfg.replies.get(&frame.op) {
                    let enc = xor_apply(reply, &s2c_key);
                    info!(%peer, op = format!("0x{:04x}", frame.op),
                          plain = %hex(reply), enc = %hex(&enc), "s2c reply (encrypted)");
                    let out = Frame::new(frame.op, enc);
                    log_frame(&log, peer, "s2c", frame.op, &out.to_vec());
                    framed.send(out).await?;
                    if frame.op == proto::op::C2S_LOGIN {
                        evolve_key(&mut s2c_key);
                    }
                }
            }
            _ = ticker.tick() => {
                if cfg.login_flow && login_done {
                    go_ticks += 1;
                    // Bo qua tick dau (~0ms): kenh game chua ket noi.
                    // Chi 3 nhip dau (0x0302) de client chay handshake; sau do im de
                    // probe/game message khong bi lan voi rac.
                    if (2..=4).contains(&go_ticks) {
                        let data = [0x04u8, 0x00, MSG_GO as u8, (MSG_GO >> 8) as u8];
                        send_op7(&mut framed, &log, peer, &mut s2c_key, &data).await?;
                        event(&log, peer, "flow", "sent 0x0302 go");
                    }
                }
            }
        }
    }

    info!(%peer, "closed");
    event(&log, peer, "close", "");
    Ok(())
}

/// XOR với key 16 byte, lặp lại (dùng cho cả 2 chiều).
fn xor_apply(data: &[u8], key: &[u8; 16]) -> Vec<u8> {
    data.iter()
        .enumerate()
        .map(|(i, b)| b ^ key[i % 16])
        .collect()
}

/// Key tiến hoá sau mỗi message hợp lệ: `key[i] = key[i] + i` (RVA 0x80CD21).
/// Đây là chiều **server -> client** (đo khớp với client thật).
fn evolve_key(key: &mut [u8; 16]) {
    for (i, b) in key.iter_mut().enumerate() {
        *b = b.wrapping_add(i as u8);
    }
}

/// Chiều **client -> server**: đo thực nghiệm trên 38 message kênh game,
/// `key[i] += i + 4` (lệch 4 so với chiều kia — xem HANDOFF 2026-11-28).
fn evolve_key_c2s(key: &mut [u8; 16]) {
    for (i, b) in key.iter_mut().enumerate() {
        *b = b.wrapping_add((i as u8).wrapping_add(4));
    }
}

/// Message 0x0208: `size(2) | type(2) | id(4) | ip(4) | id2(4) | port(2)`.
///
/// Client đọc `word[+0x10]` làm port (host order) và `dword[+8]` làm IPv4
/// (in_addr, byte trong bộ nhớ), rồi mở kết nối TCP tới đó.
fn build_login_ok(addr: Option<SocketAddr>) -> Vec<u8> {
    let (ip, port) = match addr {
        Some(a) => match a.ip() {
            IpAddr::V4(v4) => (v4.octets(), a.port()),
            IpAddr::V6(_) => ([127, 0, 0, 1], a.port()),
        },
        None => ([127, 0, 0, 1], 7753),
    };
    let mut d = Vec::with_capacity(18);
    d.extend_from_slice(&(18u16).to_le_bytes()); // size — phải >= 0x12 để client đọc tới +0x11
    d.extend_from_slice(&MSG_LOGIN_OK.to_le_bytes());
    d.extend_from_slice(&0u32.to_le_bytes()); // +4: id (client echo lại trong 0x301)
    d.extend_from_slice(&ip); // +8
    d.extend_from_slice(&0u32.to_le_bytes()); // +0xC: id2 (echo trong 0x301)
    d.extend_from_slice(&port.to_le_bytes()); // +0x10
    d
}

/// Gửi 1 message kênh login (op 7) hợp lệ: checksum = sum(data), mã hoá bằng key hiện tại,
/// sau đó tiến hoá key (client giải mã thành công sẽ tự tiến hoá key của nó).
async fn send_op7(
    framed: &mut Framed<TcpStream, FrameCodec>,
    log: &Option<Arc<FileLog>>,
    peer: SocketAddr,
    key: &mut [u8; 16],
    data: &[u8],
) -> anyhow::Result<()> {
    let sum: u32 = data.iter().map(|b| *b as u32).sum();
    let mut pay = Vec::with_capacity(4 + data.len());
    pay.extend_from_slice(&sum.to_le_bytes());
    pay.extend_from_slice(data);
    let enc = xor_apply(&pay, key);
    info!(%peer, plain = %hex(&pay), "s2c op7 message");
    let out = Frame::new(proto::op::C2S_LOGIN, enc);
    log_frame(log, peer, "s2c", proto::op::C2S_LOGIN, &out.to_vec());
    framed.send(out).await?;
    evolve_key(key);
    Ok(())
}

fn unix_millis() -> u128 {
    SystemTime::now()
        .duration_since(UNIX_EPOCH)
        .map(|d| d.as_millis())
        .unwrap_or_default()
}

fn log_frame(
    log: &Option<Arc<FileLog>>,
    peer: SocketAddr,
    dir: &str,
    op: u16,
    bytes: &[u8],
) {
    if let Some(log) = log {
        log.write_line(&format!(
            r#"{{"t":{},"peer":"{}","dir":"{}","kind":"frame","op":{},"op_name":"{}","len":{},"hex":"{}"}}"#,
            unix_millis(),
            peer,
            dir,
            op,
            Frame::op_name(op),
            bytes.len(),
            hex(bytes),
        ));
    }
}

fn event(log: &Option<Arc<FileLog>>, peer: SocketAddr, kind: &str, msg: &str) {
    if let Some(log) = log {
        let msg = msg.replace('"', "'");
        log.write_line(&format!(
            r#"{{"t":{},"peer":"{}","kind":"{}","msg":"{}"}}"#,
            unix_millis(),
            peer,
            kind,
            msg,
        ));
    }
}

struct FileLog {
    file: Mutex<std::fs::File>,
}

impl FileLog {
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

/// Hex in hoa, cắt ở 512 byte.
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
