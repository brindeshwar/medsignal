use std::path::Path;
use std::sync::Arc;

use axum::body::Body;
use axum::http::{Request, StatusCode};
use http_body_util::BodyExt;
use medsignal_explorer::{Bundle, router, segment_prefetch_path, slugify};
use tower::ServiceExt;

fn bundle() -> Arc<Bundle> {
    let dir = Path::new(env!("CARGO_MANIFEST_DIR")).join("tests/fixtures/bundle");
    Arc::new(Bundle::load(&dir).expect("fixture bundle"))
}

async fn get(uri: &str) -> (StatusCode, serde_json::Value) {
    let res = router(bundle(), None)
        .oneshot(Request::get(uri).body(Body::empty()).unwrap())
        .await
        .unwrap();
    let status = res.status();
    let bytes = res.into_body().collect().await.unwrap().to_bytes();
    (
        status,
        serde_json::from_slice(&bytes).unwrap_or(serde_json::Value::Null),
    )
}

#[test]
fn slugify_matches_python_export() {
    assert_eq!(
        slugify("ethinyl estradiol / norgestimate"),
        "ethinyl-estradiol-norgestimate"
    );
    assert_eq!(slugify("Estrogen + Progestin"), "estrogen-progestin");
    assert_eq!(
        slugify("17-alpha-hydroxyprogesterone"),
        "17-alpha-hydroxyprogesterone"
    );
}

#[test]
fn search_ranks_exact_then_prefix_then_reviews() {
    let b = bundle();
    let slugs = |q: &str| {
        b.search(q, 10)
            .iter()
            .map(|d| d.slug.clone())
            .collect::<Vec<_>>()
    };
    assert_eq!(slugs("ambien"), ["zolpidem"]); // brand name finds the ingredient
    assert_eq!(slugs("z"), ["zolpidem", "zaleplon"]); // same rank: more reviews first
    assert_eq!(slugs("sprintec"), ["ethinyl-estradiol-norgestimate"]);
    assert_eq!(slugs("norgest"), ["ethinyl-estradiol-norgestimate"]); // word prefix
    assert!(slugs("nothing-like-this").is_empty());
    assert_eq!(slugs("").len(), 3);
    assert_eq!(slugs("")[0], "ethinyl-estradiol-norgestimate");
}

#[tokio::test]
async fn api_serves_bundle() {
    let (s, v) = get("/api/drugs?q=sonata").await;
    assert_eq!(s, StatusCode::OK);
    assert_eq!(v[0]["slug"], "zaleplon");

    let (s, v) = get("/api/drugs/zolpidem").await;
    assert_eq!(s, StatusCode::OK);
    assert_eq!(v["key"], "zolpidem");

    let (s, _) = get("/api/drugs/unknown").await;
    assert_eq!(s, StatusCode::NOT_FOUND);

    let (s, v) = get("/api/classes/estrogen-progestin").await;
    assert_eq!(s, StatusCode::OK);
    assert_eq!(v["drugs"][0], "ethinyl-estradiol-norgestimate");

    let (_, v) = get("/api/meta").await;
    assert!(
        v["disclaimer"]
            .as_str()
            .unwrap()
            .contains("not medical advice")
    );
}

#[test]
fn prefetch_segment_paths_map_to_export_layout() {
    let fix = |u: &str| {
        segment_prefetch_path(Request::get(u).body(()).unwrap())
            .uri()
            .to_string()
    };
    assert_eq!(
        fix("/drug/__next.drug.__PAGE__.txt?d=x&_rsc=1"),
        "/drug/__next.drug/__PAGE__.txt?d=x&_rsc=1"
    );
    assert_eq!(fix("/__next.__PAGE__.txt"), "/__next.__PAGE__.txt"); // root page file exists as-is
    assert_eq!(fix("/drug/index.txt"), "/drug/index.txt");
}
