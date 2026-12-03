# Web, HTTP, and RPC crates

axum 0.8, tower, tower-http, hyper 1, reqwest 0.13, tonic/prost, and utoipa: defaults, idioms, and migration notes.

Applies to: Rust 1.85-1.100.1, edition 2024; crate versions as of 2026-12.

## Contents

- Defaults
- axum
- tower and tower-http
- hyper and hyper-util
- reqwest
- tonic and prost
- OpenAPI with utoipa
- Feature flags
- Pitfalls
- Recent breaking changes
- Performance notes
- Sources

## Defaults

Default: `axum` for servers, `reqwest` for outbound HTTP, `tonic` for gRPC, `tower`/`tower-http` for middleware,
`tokio` as the runtime. Project conventions win.

| Crate | Version (2026-12) | MSRV | Use for |
|---|---|---|---|
| axum | 0.8.9 | 1.80 | HTTP routing, extractors, `axum::serve` |
| tower | 0.5.3 | 1.64 | `Service`/`Layer`, timeout, limits, retry, load-shed |
| tower-http | 0.7.1 | 1.65 | trace, timeout, CORS, compression, request-id, body limit |
| hyper | 1.13.0 | 1.63 | low-level HTTP/1+2 (with `hyper-util` 0.1.21, `http-body-util` 0.1.5) |
| reqwest | 0.13.5 | 1.85 | HTTP client (rustls by default) |
| tonic | 0.14.9 | 1.88 | gRPC (`tonic-prost` 0.14.9, `prost` 0.14.6, `tonic-prost-build` 0.14.9) |
| utoipa | 6.0.0 | 1.88 | OpenAPI generation from code |

## axum

Handlers are async fns taking extractors. Path syntax is `/{id}` and `/{*rest}` (the 0.7 forms `/:id`, `/*rest` panic
at startup). Extractors that consume the body (`Json`, `Form`, `Bytes`, `String`) must be the LAST argument. Share
state with `State<T>` + `Router::with_state` (`T: Clone`; wrap in `Arc`); handlers and services must be `Sync` (0.8).
Return `Result<T, AppError>` with `AppError: IntoResponse`, mapping every internal error to a status and a safe
message. A `.layer(..)` wraps only routes added before it; in a tuple of layers the first is outermost.

```rust
use std::time::Duration;

use axum::extract::{Path, State};
use axum::http::StatusCode;
use axum::response::{IntoResponse, Response};
use axum::{routing::get, Json, Router};
use serde::Serialize;
use tokio::net::TcpListener;
use tower_http::{limit::RequestBodyLimitLayer, timeout::TimeoutLayer, trace::TraceLayer};

#[derive(Clone)]
struct AppState {
    greeting: std::sync::Arc<str>,
}

#[derive(Serialize)]
struct Hello {
    id: u32,
    message: String,
}

struct NotFound;

impl IntoResponse for NotFound {
    fn into_response(self) -> Response {
        (StatusCode::NOT_FOUND, Json(serde_json::json!({ "error": "not found" }))).into_response()
    }
}

// Path/State extractors first; a body extractor such as `Json<T>` would go last.
async fn hello(State(st): State<AppState>, Path(id): Path<u32>) -> Result<Json<Hello>, NotFound> {
    if id == 0 {
        return Err(NotFound);
    }
    Ok(Json(Hello { id, message: st.greeting.to_string() }))
}

fn app(state: AppState) -> Router {
    Router::new()
        .route("/hello/{id}", get(hello))
        .with_state(state)
        .layer((
            TraceLayer::new_for_http(),
            TimeoutLayer::with_status_code(StatusCode::REQUEST_TIMEOUT, Duration::from_secs(10)),
            RequestBodyLimitLayer::new(1 << 20),
        ))
}

async fn shutdown_signal() {
    let ctrl_c = async { tokio::signal::ctrl_c().await.expect("ctrl-c handler") };
    #[cfg(unix)]
    let term = async {
        let kind = tokio::signal::unix::SignalKind::terminate();
        tokio::signal::unix::signal(kind).expect("SIGTERM handler").recv().await;
    };
    #[cfg(not(unix))]
    let term = std::future::pending::<()>();
    tokio::select! { () = ctrl_c => {}, () = term => {} }
}

#[tokio::main]
async fn main() -> std::io::Result<()> {
    let state = AppState { greeting: "hi".into() };
    let listener = TcpListener::bind("0.0.0.0:3000").await?;
    axum::serve(listener, app(state)).with_graceful_shutdown(shutdown_signal()).await
}
```

Test routers in-process with `tower::ServiceExt::oneshot` (feature `util`; no socket). `with_graceful_shutdown` stops
accepting and drains in-flight requests; bound the drain with a deadline.

## tower and tower-http

`Service` is `poll_ready` + `call`; `Layer` wraps a service; `ServiceBuilder` composes layers outermost-first. Always
bound latency and load: a timeout, a concurrency limit, and (at the edge) load-shed. tower layers fail with `BoxError`,
which axum cannot accept: put `HandleErrorLayer` in front, or use tower-http's `TimeoutLayer`, which returns a
response.

Compose with `ServiceBuilder::new().timeout(d).concurrency_limit(n).service(svc)` (tower features `timeout`, `limit`;
`.layer(..)` for anything else).

| tower-http layer (feature) | Use |
|---|---|
| `TraceLayer` (`trace`) | request/response spans via `tracing`; never log bodies or auth headers |
| `CompressionLayer` (`compression-gzip`, ...) / `SetRequestIdLayer` + `PropagateRequestIdLayer` (`request-id`) | response compression; correlation id per request |
| `TimeoutLayer::with_status_code` (`timeout`) | whole-request deadline; `TimeoutLayer::new` is deprecated |
| `RequestBodyLimitLayer` (`limit`) | cap body size |
| `CorsLayer` (`cors`) | explicit origins/methods/headers; avoid `permissive()` in production |

## hyper and hyper-util

Drop to `hyper` 1 only for custom connection handling, protocol control, or proxies; pair it with `hyper-util`
(`TokioIo`, `server::conn::auto::Builder`) and `http-body-util`. `axum::serve` already wraps that accept loop.

## reqwest

Default: one `Client` built at startup and cloned (cheap, shares the pool); explicit connect and total timeouts (none
by default); `error_for_status()` so 4xx/5xx become errors. Retry only idempotent requests with the built-in, budgeted
`reqwest::retry` policy; non-idempotent retries need an idempotency key.

```rust
use std::time::Duration;

use reqwest::{retry, Client, Method, StatusCode};

pub fn build_client() -> reqwest::Result<Client> {
    Client::builder()
        .user_agent("my-service/1.0")
        .connect_timeout(Duration::from_secs(3))
        .timeout(Duration::from_secs(15)) // whole request, including the body
        // Retry GETs that got 503 (default 2 retries, 20% extra-load budget).
        .retry(retry::for_host("api.example.com").classify_fn(|rr| match (rr.method(), rr.status()) {
            (&Method::GET, Some(StatusCode::SERVICE_UNAVAILABLE)) => rr.retryable(),
            _ => rr.success(),
        }))
        .build()
}
```

TLS (0.13): rustls with the `aws-lc-rs` provider and the platform certificate verifier is the default; the feature
formerly named `rustls-tls` is `rustls`; `native-tls` is opt-in; `rustls-no-provider` lets you install your own
provider. Trust roots: `ClientBuilder::tls_certs_only(..)` replaces, `tls_certs_merge(..)` adds. `.json()` needs
feature `json`; `.query()`/`.form()` need `query`/`form` (opt-in since 0.13); `bytes_stream()` needs `stream`.

## tonic and prost

tonic 0.14 split prost out: depend on `tonic`, `tonic-prost` (runtime codec) and `prost`; in `[build-dependencies]` use
`tonic-prost-build`, not `tonic-build`. Codegen needs `protoc` on `PATH` (or the `PROTOC` environment variable). The
flow below was run end to end (server and client) in a scratch crate with these versions.

```rust,ignore
// build.rs (needs protoc): tonic_prost_build::compile_protos("proto/hello.proto")?;
// src/main.rs: package hello.v1; service Greeter { rpc SayHello(HelloRequest) returns (HelloReply); }
pub mod hello { tonic::include_proto!("hello.v1"); }
use hello::{greeter_server::{Greeter, GreeterServer}, HelloReply, HelloRequest};
use tonic::{Request, Response, Status};

struct MyGreeter;

#[tonic::async_trait]
impl Greeter for MyGreeter {
    async fn say_hello(&self, req: Request<HelloRequest>) -> Result<Response<HelloReply>, Status> {
        let name = req.into_inner().name;
        if name.is_empty() { return Err(Status::invalid_argument("empty name")); }
        Ok(Response::new(HelloReply { message: format!("hello {name}") }))
    }
}
// Server: tonic::transport::Server::builder().add_service(GreeterServer::new(MyGreeter)).serve(addr).await?;
// Client: hello::greeter_client::GreeterClient::connect("http://127.0.0.1:50051").await?.say_hello(req).await?;
```

Return precise `Status` codes (`invalid_argument`, `not_found`, `unauthenticated`), never internal error text. Set a
client deadline with `Request::set_timeout`; outside a service mesh use TLS (`tls-aws-lc` or `tls-ring`).

## OpenAPI with utoipa

`utoipa` 6 derives `ToSchema`, annotates handlers with `#[utoipa::path]`, and assembles them with `#[derive(OpenApi)]`
(OpenAPI 3.1 JSON). Keep annotations next to handlers so the spec cannot drift; serve it (and a UI via
`utoipa-swagger-ui` or `utoipa-scalar`) from a route.

```rust,ignore
#[derive(utoipa::ToSchema)]
struct Item { id: u32, name: String }

#[utoipa::path(get, path = "/items/{id}", params(("id" = u32, Path)), responses((status = 200, body = Item)))]
async fn get_item() { /* ... */ }

#[derive(utoipa::OpenApi)]
#[openapi(paths(get_item), components(schemas(Item)))]
struct ApiDoc; // ApiDoc::openapi().to_pretty_json()
```

## Feature flags

- axum defaults suit services; add `http2`, `macros`, `ws`, `multipart`. tower-http: one feature per layer. reqwest
  defaults are rustls, `http2`, `charset`, `system-proxy`; add `json`, `stream`, `gzip`, `cookies`.

## Pitfalls

- No client timeouts (reqwest sets none): one hung upstream exhausts tasks.
- Body extractor not last gives an opaque error (use `#[debug_handler]`); cap bodies with `RequestBodyLimitLayer`.

## Recent breaking changes

| Change | Migration |
|---|---|
| axum 0.7 -> 0.8: `/:id` -> `/{id}`, `/*rest` -> `/{*rest}`; handlers `Sync`; `Option<Path<T>>` no longer swallows errors | rewrite route strings; make state `Sync` |
| reqwest 0.12 -> 0.13: rustls default (aws-lc); `rustls-tls` -> `rustls`; `query`/`form` opt-in | rename feature; enable `query`/`form` |
| tonic 0.13 -> 0.14: prost split into `tonic-prost` / `tonic-prost-build` | swap build-dependency; add `tonic-prost` |
| tower-http 0.6 -> 0.7: new `csrf`, `DeadlineBody`; 0.7.1 `ServeDir` propagates fs I/O errors instead of 404 | read 0.7.0 notes |

## Performance notes

- Reuse the reqwest `Client`; offload CPU-heavy handler work to `spawn_blocking`; stream large bodies
  (`Body::from_stream`, `bytes_stream`); put cheap rejecting layers (body limit, auth) outside expensive ones.

## Sources

- https://docs.rs/axum/0.8.9/axum/ ; https://github.com/tokio-rs/axum/blob/main/axum/CHANGELOG.md
- https://docs.rs/tower/0.5.3/tower/ ; https://docs.rs/tower-http/0.7.1/tower_http/
- https://docs.rs/hyper/1.13.0/hyper/ ; https://docs.rs/hyper-util/0.1.21/hyper_util/
- https://docs.rs/reqwest/0.13.5/reqwest/ ; https://github.com/seanmonstar/reqwest/blob/master/CHANGELOG.md
- https://docs.rs/tonic/0.14.9/tonic/ ; https://docs.rs/utoipa/6.0.0/utoipa/

Verified against Rust 1.100.1, axum 0.8.9, tower 0.5.3, tower-http 0.7.1, hyper 1.13.0, hyper-util 0.1.21, reqwest 0.13.5, tonic 0.14.9, prost 0.14.6, utoipa 6.0.0 on 2026-12-03.
