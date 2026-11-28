//! `wof-proxy` — capture proxy giữa client và gate thật.
//!
//! ```text
//! wof-proxy --listen 127.0.0.1:7753 --upstream 124.71.129.159:7753 --log ..\logs\traffic.jsonl
//! ```

use std::net::SocketAddr;
use std::path::PathBuf;

use proxy::ProxyConfig;

const DEFAULT_LISTEN: &str = "127.0.0.1:7753";
const DEFAULT_UPSTREAM: &str = "124.71.129.159:7753";
const DEFAULT_LOG: &str = "logs/traffic.jsonl";

#[tokio::main]
async fn main() -> anyhow::Result<()> {
    tracing_subscriber::fmt()
        .with_target(false)
        .compact()
        .init();

    let args: Vec<String> = std::env::args().skip(1).collect();
    if args.iter().any(|a| a == "--help" || a == "-h") {
        println!(
            "wof-proxy\n\
             \n\
             --listen <addr>     địa chỉ nghe (default: {DEFAULT_LISTEN})\n\
             --upstream <addr>   gate thật (default: {DEFAULT_UPSTREAM})\n\
             --log <path>        JSONL (default: {DEFAULT_LOG}, \"none\" để tắt)\n"
        );
        return Ok(());
    }

    let listen: SocketAddr = arg_value(&args, "--listen")
        .unwrap_or_else(|| DEFAULT_LISTEN.into())
        .parse()?;
    let upstream = arg_value(&args, "--upstream").unwrap_or_else(|| DEFAULT_UPSTREAM.into());
    let log = arg_value(&args, "--log").unwrap_or_else(|| DEFAULT_LOG.into());
    let log_path = if log.eq_ignore_ascii_case("none") {
        None
    } else {
        Some(PathBuf::from(log))
    };

    proxy::run(ProxyConfig {
        listen,
        upstream,
        log_path,
    })
    .await
}

fn arg_value(args: &[String], name: &str) -> Option<String> {
    args.iter()
        .position(|a| a == name)
        .and_then(|i| args.get(i + 1))
        .cloned()
}
