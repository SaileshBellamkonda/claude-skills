# Observability crates

tracing, tracing-subscriber, tracing-appender, OpenTelemetry (traces/metrics), the `metrics` facade with a Prometheus
exporter, and tokio-console.

Applies to: Rust 1.85-1.100.1, edition 2024; crate versions as of 2026-12.

## Contents

- Defaults
- tracing: spans, events, fields
- tracing-subscriber and tracing-appender
- OpenTelemetry
- Metrics
- tokio-console
- Feature flags
- Pitfalls
- Recent breaking changes
- Performance notes
- Sources

## Defaults

Default: instrument with `tracing`; configure subscribers only in the binary; export traces over OTLP with
OpenTelemetry; use the `metrics` facade (or OpenTelemetry metrics, not both) for counters/histograms. Project
conventions win.

| Crate | Version (2026-12) | MSRV | Use for |
|---|---|---|---|
| tracing | 0.1.44 | 1.65 | spans and events (libraries and binaries) |
| tracing-subscriber | 0.3.23 | 1.65 | fmt/JSON output, `EnvFilter`, layer registry |
| tracing-appender | 0.2.5 | 1.63 | non-blocking writer, rolling files |
| opentelemetry | 0.33.1 | 1.75 | API (global providers, propagation) |
| opentelemetry_sdk | 0.33.1 | 1.75 | tracer/meter providers, processors, `Resource` |
| opentelemetry-otlp | 0.33.1 | 1.75 | OTLP exporters (gRPC or HTTP) |
| tracing-opentelemetry | 0.34.0 | 1.75 | bridge: `tracing` spans to OTel spans |
| metrics | 0.25.1 | 1.85 | counter/gauge/histogram macros |
| metrics-exporter-prometheus | 0.19.0 | 1.85 | `/metrics` endpoint or push gateway |
| console-subscriber | 0.5.0 | 1.74 | tokio-console instrumentation layer |

## tracing: spans, events, fields

A span is a period of time with fields; an event is a point in time inside the current span. Libraries emit
spans/events and never install a subscriber. Use structured fields, not formatted strings: `info!(user.id = id,
"login")` (not `info!("login {id}")`), so backends can filter and aggregate.

| Need | Use |
|---|---|
| Span a function | `#[tracing::instrument]`; `skip(a, b)` omits args, `skip_all` omits all, `fields(k = expr)` adds fields |
| Record errors | `#[instrument(err)]` logs a returned `Err` as an event; `ret` records the return value |
| Late-bound field | declare `fields(status = tracing::field::Empty)`, then `span.record("status", 200)` |
| Async | `.instrument(span)` on the future (never hold `span.enter()` guards across `.await`) |
| Levels | ERROR actionable failure; WARN degraded; INFO lifecycle; DEBUG/TRACE diagnostics (off in prod) |

Never record secrets, tokens, or full request bodies as fields: `skip` them in `#[instrument]` and use a redacting
wrapper type's `Debug`/`Display` for anything sensitive. Define a field-name convention (dotted OpenTelemetry semantic
names such as `http.request.method`) and reuse it.

## tracing-subscriber and tracing-appender

Compose a `registry()` with layers: an `EnvFilter` (reads `RUST_LOG`; fall back to an explicit default), a `fmt` layer
(JSON in production via feature `json`), then optional layers (OpenTelemetry). Install once in `main`, before spawning
work. `tracing-appender::non_blocking` moves writes to a dedicated thread; keep the returned `WorkerGuard` alive for
the whole program (dropping it flushes and stops the writer; bind it to a named variable, not `_`).

```rust
use metrics::{counter, histogram};
use metrics_exporter_prometheus::PrometheusBuilder;
use tracing_appender::non_blocking::WorkerGuard;
use tracing::level_filters::LevelFilter;
use tracing_subscriber::{fmt, layer::SubscriberExt, util::SubscriberInitExt, EnvFilter};

fn init_logging() -> WorkerGuard {
    let (writer, guard) = tracing_appender::non_blocking(std::io::stderr());
    tracing_subscriber::registry()
        .with(EnvFilter::builder().with_default_directive(LevelFilter::INFO.into()).from_env_lossy())
        .with(fmt::layer().json().with_writer(writer))
        .init();
    guard
}

fn main() -> Result<(), Box<dyn std::error::Error>> {
    let _guard = init_logging();
    // Installs the global recorder and serves /metrics on port 9000.
    PrometheusBuilder::new().with_http_listener(([0, 0, 0, 0], 9000)).install()?;
    counter!("requests_total", "route" => "/items").increment(1);
    histogram!("request_seconds").record(0.042);
    Ok(())
}
```

`EnvFilter::builder().with_default_directive(..).from_env_lossy()` reads `RUST_LOG` and uses the default only when the
variable is unset; `add_directive("info".parse()?)` after `from_default_env()` would override `RUST_LOG=debug`. An
invalid directive is ignored with a warning on stderr. Use `try_init()` in tests (a second `init()` panics). Rolling
files: `tracing_appender::rolling`.

## OpenTelemetry

Keep every OpenTelemetry crate on one release train: `opentelemetry`, `opentelemetry_sdk`, `opentelemetry-otlp` at the
same `0.33.x`, and `tracing-opentelemetry` at the release that targets it (0.34 pairs with 0.33; 0.33 with 0.32). These
crates are 0.x with frequent breaking minors: pin exactly and bump all together.

```rust
use opentelemetry::trace::TracerProvider as _;
use opentelemetry::{global, KeyValue};
use opentelemetry_otlp::{SpanExporter, WithExportConfig};
use opentelemetry_sdk::propagation::TraceContextPropagator;
use opentelemetry_sdk::trace::SdkTracerProvider;
use opentelemetry_sdk::Resource;
use tracing_subscriber::{layer::SubscriberExt, util::SubscriberInitExt, EnvFilter};

fn init_tracing() -> Result<SdkTracerProvider, Box<dyn std::error::Error>> {
    let exporter = SpanExporter::builder().with_tonic().with_endpoint("http://localhost:4317").build()?;
    let resource = Resource::builder()
        .with_service_name("my-service")
        .with_attribute(KeyValue::new("service.version", "1.0.0"))
        .build();
    let provider = SdkTracerProvider::builder().with_batch_exporter(exporter).with_resource(resource).build();
    global::set_tracer_provider(provider.clone());
    global::set_text_map_propagator(TraceContextPropagator::new()); // W3C traceparent

    tracing_subscriber::registry()
        .with(EnvFilter::try_from_default_env().unwrap_or_else(|_| EnvFilter::new("info")))
        .with(tracing_subscriber::fmt::layer().json())
        .with(tracing_opentelemetry::OpenTelemetryLayer::new(provider.tracer("my-service")))
        .init();
    Ok(provider)
}

#[tracing::instrument(skip(secret), fields(user.id = user_id), err)]
async fn handle(user_id: u64, secret: &str) -> Result<(), std::io::Error> {
    tracing::info!(len = secret.len(), "handling");
    Ok(())
}

#[tokio::main]
async fn main() -> Result<(), Box<dyn std::error::Error>> {
    let provider = init_tracing()?;
    handle(1, "s3cret").await?;
    provider.shutdown()?; // flush the batch exporter before exit
    Ok(())
}
```

- Exporter: `SpanExporter::builder().with_tonic()` needs feature `grpc-tonic`; the crate default is `http-proto` with a
  blocking reqwest client. The standard `OTEL_EXPORTER_OTLP_ENDPOINT`/`_PROTOCOL`/`_HEADERS`/`_TIMEOUT` variables are
  honored; set secrets in headers through the environment, not code.
- `with_batch_exporter` batches off the request path; always call `provider.shutdown()` (or `force_flush()`) on exit or
  the tail of spans is lost. `with_simple_exporter` exports synchronously: tests only.
- `Resource` names the service; `service.name`, `service.version`, and deployment environment are the minimum.
- Propagation: set a text-map propagator, then inject on outbound requests and extract on inbound via
  `global::get_text_map_propagator`.
- Metrics via OTel: `MetricExporter::builder().with_tonic().build()?` into
  `SdkMeterProvider::builder().with_periodic_exporter(exporter).build()`, then `global::set_meter_provider(..)` and
  `global::meter("name").u64_counter("requests").build()`; shut the provider down on exit as well.
- Never put user identifiers with unbounded cardinality, secrets, or PII in span or metric attributes.

## Metrics

Default: the `metrics` facade with `metrics-exporter-prometheus` when Prometheus scrapes the service. Install the
recorder once at startup; the macros (`counter!`, `gauge!`, `histogram!`) are cheap no-ops without a recorder. Keep
label sets small and bounded (route templates, not raw paths or ids): every distinct label combination is a new time
series. Use histograms for latency, counters for events, and name with base units (`_seconds`, `_bytes`, `_total`).

## tokio-console

`console_subscriber::init()` adds the instrumentation layer; run the app with `RUSTFLAGS="--cfg tokio_unstable"` and
install the client with `cargo install --locked tokio-console`. Development and staging only: instrumentation has
overhead and exposes task internals on a local port.

## Feature flags

- tracing-subscriber: defaults are `fmt`, `ansi`, `std`, `tracing-log`, `smallvec`; add `env-filter` and `json` as
  needed. A library never depends on `tracing-subscriber`.
- opentelemetry-otlp: choose one transport (`grpc-tonic` or `http-proto`) plus the signals you export (`trace`,
  `metrics`, `logs`); defaults are `http-proto`, `reqwest-blocking-client`, and all three signals. TLS features:
  `tls-aws-lc`/`tls-ring`, roots via `tls-roots`/`tls-webpki-roots`.
- opentelemetry_sdk: `rt-tokio` is only for the experimental async-runtime processors; the default batch processor runs
  on its own thread.
- tracing: `max_level_*`/`release_max_level_*` features compile out levels below a threshold.

## Pitfalls

- Dropping the `WorkerGuard` or never calling `provider.shutdown()`: logs and spans vanish at exit.
- Logging and returning the same error: the caller logs it again. Put `#[instrument(err)]` on the boundary function
  only; with `err` on every layer, each one logs the same error.
- Holding `Span::enter()` across `.await` attaches the wrong parent in other tasks; use `Instrument`.
- Mixed OpenTelemetry crate versions fail to compile or silently drop data; keep the lockstep.
- High-cardinality fields or labels (user ids, URLs with ids) blow up backend cost.

## Recent breaking changes

- opentelemetry 0.32 -> 0.33 (2026-09): `SpanProcessor::on_end` takes `FinishedSpan<'_>` by value; otlp `Protocol` and
  `Compression` are `#[non_exhaustive]`, `Compression::from_str` error type changed, `Default` removed from typestate
  builders. Re-pair `tracing-opentelemetry` 0.33 -> 0.34.
- metrics 0.24 -> 0.25 and `metrics-exporter-prometheus` 0.19 (2026-11-30): the exporter pairs with `metrics` 0.25 and
  `ExporterError` is `#[non_exhaustive]`.
- tracing-opentelemetry 0.33: fixed a span-enter deadlock (breaking).

## Performance notes

- Disabled spans and events are a cheap cached check, and field expressions run only when enabled; keep expensive
  formatting inside the macro arguments, not before them.
- `tracing-appender::non_blocking` is lossy by default: it drops events when its bounded buffer (128,000 lines) is
  full; use `NonBlockingBuilder::lossy(false)` when loss is unacceptable.
- Sample traces (`Sampler::TraceIdRatioBased(ratio)` via `with_sampler`) at high request rates; keep INFO spans per
  request, not per loop iteration.
- JSON formatting costs more than the compact text layer; use it where machines read the output.

## Sources

- https://docs.rs/tracing/0.1.44/tracing/ ; https://docs.rs/tracing-subscriber/0.3.23/tracing_subscriber/
- https://docs.rs/tracing-appender/0.2.5/tracing_appender/
- https://docs.rs/opentelemetry/0.33.1/opentelemetry/ ; https://docs.rs/opentelemetry_sdk/0.33.1/opentelemetry_sdk/
- https://docs.rs/opentelemetry-otlp/0.33.1/opentelemetry_otlp/ ; https://github.com/open-telemetry/opentelemetry-rust
- https://docs.rs/tracing-opentelemetry/0.34.0/tracing_opentelemetry/
- https://docs.rs/metrics/0.25.1/metrics/ ; https://docs.rs/metrics-exporter-prometheus/0.19.0/metrics_exporter_prometheus/
- https://github.com/tokio-rs/console

Verified against Rust 1.100.1, tracing 0.1.44, tracing-subscriber 0.3.23, tracing-appender 0.2.5, opentelemetry 0.33.1, opentelemetry_sdk 0.33.1, opentelemetry-otlp 0.33.1, tracing-opentelemetry 0.34.0, metrics 0.25.1, metrics-exporter-prometheus 0.19.0, console-subscriber 0.5.0 on 2026-12-03.
