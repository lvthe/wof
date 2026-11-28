//! Server binary: chạy shell HTTP + gate TCP trong cùng một process.
//!
//! ```text
//! cargo run -p server --release -- --welcome ..\welcome.json
//! ```

use std::net::SocketAddr;
use std::path::PathBuf;

use serde_json::Value;
use shell::ShellConfig;
use tracing::info;

const DEFAULT_SHELL: &str = "127.0.0.1:8101";
const DEFAULT_GATE: &str = "127.0.0.1:7753";
const DEFAULT_WELCOME: &str = "../welcome.json";

#[tokio::main]
async fn main() -> anyhow::Result<()> {
    tracing_subscriber::fmt()
        .with_target(false)
        .compact()
        .init();

    let args: Vec<String> = std::env::args().skip(1).collect();
    if args.iter().any(|a| a == "--help" || a == "-h") {
        println!(
            "wof-server\n\
             \n\
             --welcome <path>   welcome.json (default: {DEFAULT_WELCOME})\n\
             --shell <addr>     shell HTTP  (default: {DEFAULT_SHELL})\n\
             --gate <addr>      gate TCP    (default: {DEFAULT_GATE})\n\
             --version <ver>    override version (default: lấy từ welcome.json)\n\
             --no-gate          chỉ chạy shell (dùng khi gate thật được capture qua proxy)\n\
             --no-shell         chỉ chạy gate\n\
             --reply <op>=<hex> trả lời frame có opcode <op> bằng payload <hex>\n\
                                ví dụ: --reply 7=140008000400FB2A --reply 15=00000000\n\
             --log <path>       ghi log JSONL của gate ra file
             --reply-valid <op>=<hexdata>  reply với checksum(4)=sum(data) hợp lệ
             --ctl-echo         trả lời mọi opcode lạ bằng payload client + checksum hợp lệ
             --login-flow       0x0222 -> 0x0208 (địa chỉ game server) -> 0x0302"
        );
        return Ok(());
    }
    let no_gate = args.iter().any(|a| a == "--no-gate");
    let no_shell = args.iter().any(|a| a == "--no-shell");

    let mut replies = std::collections::HashMap::new();
    let mut i = 0;
    while i < args.len() {
        if args[i] == "--reply"
            && let Some(spec) = args.get(i + 1)
        {
            let (op, payload) = parse_reply(spec)?;
            replies.insert(op, payload);
            i += 1;
        }
        i += 1;
    }
    let mut j = 0;
    while j < args.len() {
        if args[j] == "--reply-valid"
            && let Some(spec) = args.get(j + 1)
        {
            let (op, data) = parse_reply(spec)?;
            let sum: u32 = data.iter().map(|b| *b as u32).sum();
            let mut pay = Vec::with_capacity(4 + data.len());
            pay.extend_from_slice(&sum.to_le_bytes());
            pay.extend_from_slice(&data);
            replies.insert(op, pay.into());
            j += 1;
        }
        j += 1;
    }
    if let Some(h) = arg_value(&args, "--reply-op7") {
        replies.insert(proto::op::C2S_LOGIN, hex_decode(&h)?);
    }
    let log_path = arg_value(&args, "--log").map(std::path::PathBuf::from);

    let welcome_path = PathBuf::from(arg_value(&args, "--welcome").unwrap_or_else(|| DEFAULT_WELCOME.into()));
    let shell_addr: SocketAddr = arg_value(&args, "--shell")
        .unwrap_or_else(|| DEFAULT_SHELL.into())
        .parse()?;
    let gate_addr: SocketAddr = arg_value(&args, "--gate")
        .unwrap_or_else(|| DEFAULT_GATE.into())
        .parse()?;

    let raw = std::fs::read(&welcome_path).map_err(|e| {
        anyhow::anyhow!(
            "không đọc được {}: {e} (chạy từ thư mục wof-server hoặc truyền --welcome)",
            welcome_path.display()
        )
    })?;
    let welcome: Value =
        serde_json::from_slice(&raw).map_err(|e| anyhow::anyhow!("welcome.json không hợp lệ: {e}"))?;

    let version = arg_value(&args, "--version")
        .or_else(|| version_from_welcome(&welcome))
        .unwrap_or_else(|| "0.0.0".to_string());

    info!(
        shell = %shell_addr,
        gate = %gate_addr,
        version = %version,
        welcome = %welcome_path.display(),
        "starting"
    );

    let cfg = ShellConfig {
        version,
        welcome,
    };

    let ctl_echo = args.iter().any(|a| a == "--ctl-echo");
    let login_flow = args.iter().any(|a| a == "--login-flow");
    // --probe <hexframe>[,<hexframe>...]: gui cac frame nay tren kenh game sau khi client gui 0x0328
    let mut probe_frames: Vec<proto::Frame> = Vec::new();
    if let Some(h) = arg_value(&args, "--probe") {
        for part in h.split(',') {
            let part = part.trim();
            if part.is_empty() {
                continue;
            }
            let raw = hex_decode(part)?;
            if raw.len() < 4 {
                anyhow::bail!("--probe: frame phải >= 4 byte, nhận {}", raw.len());
            }
            let len = u16::from_le_bytes([raw[0], raw[1]]) as usize;
            if len != raw.len() {
                anyhow::bail!("--probe: len trong frame = {len} nhưng dữ liệu {} byte", raw.len());
            }
            let op = u16::from_le_bytes([raw[2], raw[3]]);
            probe_frames.push(proto::Frame::new(op, raw.slice(4..)));
        }
    }
    let gate_cfg = gate::GateConfig { replies, log_path, ctl_echo, login_flow, probe_frames };

    if no_shell {
        info!("shell disabled (--no-shell)");
        return gate::run_with(gate_addr, gate_cfg).await;
    }

    if no_gate {
        info!("gate disabled (--no-gate)");
        return shell::run(shell_addr, cfg).await;
    }

    tokio::select! {
        r = shell::run(shell_addr, cfg) => r?,
        r = gate::run_with(gate_addr, gate_cfg) => r?,
    }
    Ok(())
}

fn parse_reply(spec: &str) -> anyhow::Result<(u16, bytes::Bytes)> {
    let (op_s, hex_s) = spec
        .split_once('=')
        .ok_or_else(|| anyhow::anyhow!("--reply cần dạng <op>=<hex>, nhận được: {spec}"))?;
    let op = if let Some(h) = op_s.strip_prefix("0x").or_else(|| op_s.strip_prefix("0X")) {
        u16::from_str_radix(h, 16)?
    } else {
        op_s.parse::<u16>()?
    };
    Ok((op, hex_decode(hex_s)?))
}

fn hex_decode(s: &str) -> anyhow::Result<bytes::Bytes> {    let clean: String = s.chars().filter(|c| !c.is_whitespace()).collect();
    if clean.len() % 2 != 0 {
        anyhow::bail!("hex lẻ số ký tự: {clean}");
    }
    let mut out = Vec::with_capacity(clean.len() / 2);
    let bytes = clean.as_bytes();
    for i in (0..bytes.len()).step_by(2) {
        let hi = (bytes[i] as char).to_digit(16).ok_or_else(|| anyhow::anyhow!("hex lỗi"))?;
        let lo = (bytes[i + 1] as char).to_digit(16).ok_or_else(|| anyhow::anyhow!("hex lỗi"))?;
        out.push((hi * 16 + lo) as u8);
    }
    Ok(out.into())
}

fn arg_value(args: &[String], name: &str) -> Option<String> {
    args.iter()
        .position(|a| a == name)
        .and_then(|i| args.get(i + 1))
        .cloned()
}

fn version_from_welcome(welcome: &Value) -> Option<String> {
    welcome
        .pointer("/gameListInfo/gameListInfo/0/BlockListInfo/0/Version")
        .and_then(Value::as_str)
        .map(str::to_owned)
}
