//! MedSignal evidence explorer API.
//!
//! Loads the JSON bundle written by `medsignal.app.export` into memory once and serves it
//! read-only. The server does no modelling: every number comes from the bundle, which is built
//! from saved pipeline outputs (ADR-0028).

use std::collections::HashMap;
use std::path::{Path, PathBuf};
use std::sync::Arc;

use axum::extract::{Path as UrlPath, Query, State};
use axum::http::{StatusCode, header};
use axum::response::{IntoResponse, Response};
use axum::routing::get;
use axum::{Json, Router};
use serde::{Deserialize, Serialize};
use tower_http::compression::CompressionLayer;
use tower_http::cors::CorsLayer;
use tower_http::services::{ServeDir, ServeFile};

/// One row of `index.json`: what search results and the drug list need.
#[derive(Debug, Clone, Serialize, Deserialize)]
pub struct DrugEntry {
    pub key: String,
    pub slug: String,
    pub names: Vec<String>,
    pub epc: Option<String>,
    pub reviews: u64,
    pub review_signals: u64,
    pub shared_signals: u64,
    pub stopped_rate: Option<f64>,
    pub ae_stop_rate: Option<f64>,
}

/// Everything the API serves, loaded at start-up.
pub struct Bundle {
    pub index: Vec<DrugEntry>,
    /// slug -> pre-serialised drug detail JSON (served as-is).
    pub drugs: HashMap<String, Arc<str>>,
    /// class slug -> class JSON object.
    pub classes: HashMap<String, serde_json::Value>,
    pub classes_json: Arc<str>,
    pub meta_json: Arc<str>,
}

/// URL-safe id, identical to `medsignal.app.export.slugify`.
pub fn slugify(s: &str) -> String {
    let mut out = String::with_capacity(s.len());
    let mut dash = false;
    for c in s.chars().flat_map(char::to_lowercase) {
        if c.is_ascii_alphanumeric() {
            if dash && !out.is_empty() {
                out.push('-');
            }
            dash = false;
            out.push(c);
        } else {
            dash = true;
        }
    }
    out
}

impl Bundle {
    pub fn load(dir: &Path) -> Result<Self, String> {
        let read =
            |p: PathBuf| std::fs::read_to_string(&p).map_err(|e| format!("{}: {e}", p.display()));
        let index: Vec<DrugEntry> = serde_json::from_str(&read(dir.join("index.json"))?)
            .map_err(|e| format!("index.json: {e}"))?;
        let mut drugs = HashMap::with_capacity(index.len());
        for d in &index {
            let body = read(dir.join("drugs").join(format!("{}.json", d.slug)))?;
            drugs.insert(d.slug.clone(), Arc::from(body));
        }
        let classes_json = read(dir.join("classes.json"))?;
        let list: Vec<serde_json::Value> =
            serde_json::from_str(&classes_json).map_err(|e| format!("classes.json: {e}"))?;
        let classes = list
            .into_iter()
            .filter_map(|c| Some((slugify(c.get("epc")?.as_str()?), c)))
            .collect();
        Ok(Self {
            index,
            drugs,
            classes,
            classes_json: Arc::from(classes_json),
            meta_json: Arc::from(read(dir.join("meta.json"))?),
        })
    }

    /// Drugs matching `q` on ingredient or brand/product names, best match first.
    ///
    /// Rank: exact name, name prefix, word prefix, substring; ties by number of reviews.
    /// An empty query lists every drug by number of reviews.
    pub fn search(&self, q: &str, limit: usize) -> Vec<&DrugEntry> {
        let q = q.trim().to_lowercase();
        let mut hits: Vec<(u8, &DrugEntry)> = self
            .index
            .iter()
            .filter_map(|d| {
                if q.is_empty() {
                    return Some((0, d));
                }
                std::iter::once(&d.key)
                    .chain(d.names.iter())
                    .filter_map(|n| match_rank(&n.to_lowercase(), &q))
                    .min()
                    .map(|r| (r, d))
            })
            .collect();
        hits.sort_by(|a, b| a.0.cmp(&b.0).then(b.1.reviews.cmp(&a.1.reviews)));
        hits.into_iter().take(limit).map(|(_, d)| d).collect()
    }
}

fn match_rank(name: &str, q: &str) -> Option<u8> {
    if name == q {
        Some(0)
    } else if name.starts_with(q) {
        Some(1)
    } else if name
        .split(|c: char| !c.is_alphanumeric())
        .any(|w| w.starts_with(q))
    {
        Some(2)
    } else if name.contains(q) {
        Some(3)
    } else {
        None
    }
}

#[derive(Deserialize)]
struct SearchParams {
    q: Option<String>,
    limit: Option<usize>,
}

fn json_raw(body: Arc<str>) -> Response {
    (
        [
            (header::CONTENT_TYPE, "application/json"),
            (header::CACHE_CONTROL, "public, max-age=3600"),
        ],
        body.to_string(),
    )
        .into_response()
}

async fn search(State(b): State<Arc<Bundle>>, Query(p): Query<SearchParams>) -> Response {
    let limit = p.limit.unwrap_or(25).min(500);
    Json(b.search(p.q.as_deref().unwrap_or(""), limit)).into_response()
}

async fn drug(State(b): State<Arc<Bundle>>, UrlPath(slug): UrlPath<String>) -> Response {
    match b.drugs.get(&slug) {
        Some(body) => json_raw(body.clone()),
        None => (
            StatusCode::NOT_FOUND,
            Json(serde_json::json!({"error": "unknown drug"})),
        )
            .into_response(),
    }
}

async fn classes(State(b): State<Arc<Bundle>>) -> Response {
    json_raw(b.classes_json.clone())
}

async fn class(State(b): State<Arc<Bundle>>, UrlPath(slug): UrlPath<String>) -> Response {
    match b.classes.get(&slug) {
        Some(c) => Json(c.clone()).into_response(),
        None => (
            StatusCode::NOT_FOUND,
            Json(serde_json::json!({"error": "unknown class"})),
        )
            .into_response(),
    }
}

async fn meta(State(b): State<Arc<Bundle>>) -> Response {
    json_raw(b.meta_json.clone())
}

/// API routes under `/api`, plus the static Next.js export from `web_dir` if given.
///
/// The export uses trailing slashes (`out/drug/index.html`); drug and class pages take the slug
/// from the query string (`/drug/?d=zolpidem`) and fetch it from the API in the browser.
pub fn router(bundle: Arc<Bundle>, web_dir: Option<&Path>) -> Router {
    let api = Router::new()
        .route("/health", get(|| async { "ok" }))
        .route("/meta", get(meta))
        .route("/drugs", get(search))
        .route("/drugs/{slug}", get(drug))
        .route("/classes", get(classes))
        .route("/classes/{slug}", get(class))
        .with_state(bundle);
    let mut app = Router::new().nest("/api", api);
    if let Some(web) = web_dir {
        let static_files = ServeDir::new(web)
            .append_index_html_on_directories(true)
            .not_found_service(ServeFile::new(web.join("404.html")));
        app = app.fallback_service(
            tower::ServiceBuilder::new()
                .map_request(segment_prefetch_path)
                .service(static_files),
        );
    }
    app.layer(CompressionLayer::new())
        .layer(CorsLayer::permissive())
}

/// The Next.js client asks for a page's prefetch segment as `drug/__next.drug.__PAGE__.txt`, but
/// the static export writes it to `drug/__next.drug/__PAGE__.txt`; rewrite the former.
pub fn segment_prefetch_path<B>(mut req: axum::http::Request<B>) -> axum::http::Request<B> {
    const SUFFIX: &str = ".__PAGE__.txt";
    let path = req.uri().path();
    let last = path.rsplit('/').next().unwrap_or("");
    if last.starts_with("__next.")
        && last.ends_with(SUFFIX)
        && last.len() > "__next.".len() + SUFFIX.len()
    {
        let fixed = format!("{}/__PAGE__.txt", &path[..path.len() - SUFFIX.len()]);
        let pq = match req.uri().query() {
            Some(q) => format!("{fixed}?{q}"),
            None => fixed,
        };
        if let Ok(uri) = pq.parse() {
            *req.uri_mut() = uri;
        }
    }
    req
}
