//! Shell HTTP thay cho `wofshell.ruiwoo.cn:8101`.
//!
//! Endpoint launcher gọi:
//! `POST /welcome` · `POST /version` · `POST /refreshcaptcha` ·
//! `POST /loginWithCardNo` · `GET /get_timestamp.php` · `GET|POST /resolve`
//!
//! Mọi request body được log nguyên văn — đây là cách lấy schema thật của
//! `/version` và `/loginWithCardNo` mà tài liệu chưa có.

use std::net::SocketAddr;
use std::sync::Arc;
use std::time::{SystemTime, UNIX_EPOCH};

use axum::{
    Json, Router,
    body::Bytes,
    extract::State,
    routing::{get, post},
};
use serde_json::{Value, json};
use tracing::info;

/// 1x1 PNG trong suốt, dùng cho captcha giả.
const PNG_1X1: &str = "iVBORw0KGgoAAAANSUhEUgAAAAEAAAABCAQAAAC1HAwCAAAAC0lEQVR42mP8/x8AAwMCAO+/p9sAAAAASUVORK5CYII=";

#[derive(Debug)]
pub struct ShellConfig {
    /// Version client đang cài — phải khớp `Version.ini`.
    pub version: String,
    /// Nội dung `welcome.json`.
    pub welcome: Value,
}

pub async fn run(addr: SocketAddr, cfg: ShellConfig) -> anyhow::Result<()> {
    let state = Arc::new(cfg);
    let app = Router::new()
        .route("/welcome", post(welcome))
        .route("/version", post(version))
        .route("/refreshcaptcha", post(captcha))
        .route("/loginWithCardNo", post(login))
        .route("/get_timestamp.php", get(timestamp))
        .route("/resolve", get(resolve).post(resolve))
        .with_state(state);

    let listener = tokio::net::TcpListener::bind(addr).await?;
    info!(%addr, "shell listening");
    axum::serve(listener, app).await?;
    Ok(())
}

async fn welcome(State(cfg): State<Arc<ShellConfig>>, body: Bytes) -> Json<Value> {
    log_req("/welcome", &body);
    Json(cfg.welcome.clone())
}

async fn version(State(cfg): State<Arc<ShellConfig>>, body: Bytes) -> Json<Value> {
    log_req("/version", &body);
    Json(json!({ "code": 0, "Version": cfg.version, "Patch": [] }))
}

async fn captcha(body: Bytes) -> Json<Value> {
    log_req("/refreshcaptcha", &body);
    Json(json!({
        "captchKey": "dev",
        "captchImg": format!("data:image/png;base64,{PNG_1X1}"),
    }))
}

async fn login(body: Bytes) -> Json<Value> {
    log_req("/loginWithCardNo", &body);
    Json(json!({ "errorCode": 0, "errorInfo": "", "token": "dev-token" }))
}

async fn timestamp() -> Json<Value> {
    let secs = SystemTime::now()
        .duration_since(UNIX_EPOCH)
        .map(|d| d.as_secs())
        .unwrap_or_default();
    Json(json!({ "timestamp": secs.to_string() }))
}

async fn resolve() -> Json<Value> {
    Json(json!({
        "Status": 0,
        "Answer": [{ "type": 1, "data": "127.0.0.1" }],
    }))
}

fn log_req(path: &str, body: &Bytes) {
    let shown = String::from_utf8_lossy(body);
    info!(path, body = %shown, "shell req");
}
