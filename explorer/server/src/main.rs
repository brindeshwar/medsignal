//! `medsignal-explorer`: serve the evidence-explorer API and web UI.
//!
//! Environment:
//! - `MEDSIGNAL_DATA`: bundle directory from `medsignal.app.export` (default `data/processed/app`)
//! - `MEDSIGNAL_WEB`: Next.js static export (`explorer/web/out`); unset = API only
//! - `PORT`: listen port (default 8080; Hugging Face Spaces uses 7860)

use std::path::PathBuf;
use std::sync::Arc;

use medsignal_explorer::{Bundle, router};

#[tokio::main]
async fn main() {
    tracing_subscriber::fmt().with_target(false).init();
    let data = PathBuf::from(
        std::env::var("MEDSIGNAL_DATA").unwrap_or_else(|_| "data/processed/app".into()),
    );
    let web = std::env::var("MEDSIGNAL_WEB").ok().map(PathBuf::from);
    let port: u16 = std::env::var("PORT")
        .ok()
        .and_then(|p| p.parse().ok())
        .unwrap_or(8080);

    let bundle = match Bundle::load(&data) {
        Ok(b) => b,
        Err(e) => {
            eprintln!("cannot load bundle from {}: {e}", data.display());
            eprintln!("build it with: uv run python -m medsignal.app.export");
            std::process::exit(1);
        }
    };
    tracing::info!(
        "loaded {} drugs, {} classes from {}",
        bundle.index.len(),
        bundle.classes.len(),
        data.display()
    );
    let app = router(Arc::new(bundle), web.as_deref());
    let listener = tokio::net::TcpListener::bind(("0.0.0.0", port))
        .await
        .expect("bind port");
    tracing::info!("listening on http://localhost:{port}");
    axum::serve(listener, app).await.expect("server error");
}
