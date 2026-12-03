# Test environments: containers, temp files, HTTP fakes, gated live tests

Give every test binary its own isolated environment, inject configuration instead of mutating the process, and gate
tests that need external capabilities.

Applies to: Rust 1.85-1.100.1, edition 2024. Crates: testcontainers 0.28.0, tempfile 3.27.0, wiremock 0.6.5,
serial_test 4.0.1, dtor 1.0.7.

## Contents

- Defaults
- testcontainers
- One container per process
- tempfile
- wiremock
- Serializing tests that share a resource
- Environment variables
- Capability-gated live tests
- Docker detection and resource notes
- Sources

## Defaults

Default: project conventions win; otherwise apply these.

| Concern | Default |
| --- | --- |
| Database, broker, object store | A fresh container per test binary (or per test), started by the test, removed at exit |
| Shared database across test binaries | Never: no fixed container name, no cross-process adoption, no inter-binary ordering |
| Filesystem / outbound HTTP | `tempfile::TempDir` per test / a local fake server (wiremock), never the real service |
| Config, environment, shared process state | Pass values in, never `set_var`; lock only the shared resource (`#[serial]`) |
| Test needing Docker or a service | Capability gate with `auto` / `off` / `require` |
| A live suite's schema setup | Apply every schema and role it depends on itself; never rely on another suite having run |

## testcontainers

Start containers from the test, hold them in a local, and let `Drop` remove them. The async API needs a tokio runtime;
the blocking API needs the `blocking` feature. The Docker host comes from `DOCKER_HOST`, then the default sockets.

```rust
#[cfg(test)]
mod tests {
    use testcontainers::{
        GenericImage, ImageExt,
        core::{IntoContainerPort, WaitFor},
        runners::AsyncRunner,
    };

    #[tokio::test]
    async fn database_container_per_test() -> Result<(), Box<dyn std::error::Error>> {
        // Dropped at the end of the test, which removes the container.
        let container = GenericImage::new("postgres", "16")
            .with_exposed_port(5432.tcp())
            .with_wait_for(WaitFor::message_on_stderr("database system is ready to accept connections"))
            .with_env_var("POSTGRES_PASSWORD", "test")
            .start()
            .await?;
        let port = container.get_host_port_ipv4(5432.tcp()).await?;
        assert!(port > 0);
        Ok(())
    }
}
```

- Pin the image tag (never `latest`); wait on a readiness signal (`WaitFor::message_on_stderr`, `healthcheck()`),
  never a sleep; read the random host port with `get_host_port_ipv4`.
- `reusable-containers` and `TESTCONTAINERS_COMMAND=keep` keep containers across runs: debugging conveniences, off in
  CI. The `watchdog` feature removes containers on SIGTERM/SIGINT/SIGQUIT only, not on normal exit. An async container
  needs a tokio runtime to drop: never drop one from a plain exit hook.

## One container per process

To share one container across a binary's tests, start it lazily into a static and remove it at exit. A static is never
dropped, so add an exit hook and use the blocking API (it drops without a runtime); verified to leave no container.

```rust
#[cfg(test)]
mod tests {
    use std::sync::Mutex;

    use testcontainers::{Container, GenericImage, ImageExt, core::WaitFor, runners::SyncRunner};

    static SHARED: Mutex<Option<Container<GenericImage>>> = Mutex::new(None);

    fn shared_service() {
        let mut slot = SHARED.lock().unwrap();
        slot.get_or_insert_with(|| {
            GenericImage::new("alpine", "3.20")
                .with_wait_for(WaitFor::seconds(1))
                .with_cmd(["sleep", "120"])
                .start()
                .expect("docker daemon reachable")
        });
    }

    // The `dtor` crate runs this at process exit; dropping the container removes it.
    #[dtor::dtor(unsafe)]
    fn remove_shared() {
        drop(SHARED.lock().unwrap().take());
    }

    #[test]
    fn shares_one_container() {
        shared_service();
    }
}
```

Enable `testcontainers` with `features = ["blocking"]`. With no extra crate, use a `harness = false` target whose
`main` owns the container. Tests sharing it isolate their own data.

## tempfile

```rust
#[cfg(test)]
mod tests {
    use tempfile::TempDir;

    #[test]
    fn writes_into_a_temp_dir() -> std::io::Result<()> {
        let dir = TempDir::new()?; // removed, with contents, on drop
        let path = dir.path().join("report.txt");
        std::fs::write(&path, b"ok")?;
        assert_eq!(std::fs::read_to_string(path)?, "ok");
        Ok(())
    }
}
```

`.close()` surfaces removal errors, `.keep()` keeps the directory for debugging. Never write tests into the working
directory or a fixed `/tmp` path.

## wiremock

An in-process HTTP server with request matchers (`.expect(n)` fails on drop if unmet). The example speaks raw HTTP to
stay dependency-free; point real code at `server.uri()` through its configuration.

```rust
#[cfg(test)]
mod tests {
    use tokio::io::{AsyncReadExt, AsyncWriteExt};
    use wiremock::matchers::{method, path};
    use wiremock::{Mock, MockServer, ResponseTemplate};

    #[tokio::test]
    async fn serves_a_canned_response() -> Result<(), Box<dyn std::error::Error>> {
        let server = MockServer::start().await;
        Mock::given(method("GET"))
            .and(path("/ping"))
            .respond_with(ResponseTemplate::new(200).set_body_string("pong"))
            .mount(&server)
            .await;

        let mut stream = tokio::net::TcpStream::connect(server.address()).await?;
        stream.write_all(b"GET /ping HTTP/1.1\r\nhost: x\r\nconnection: close\r\n\r\n").await?;
        let mut reply = String::new();
        stream.read_to_string(&mut reply).await?;
        assert!(reply.ends_with("pong"));
        Ok(())
    }
}
```

## Serializing tests that share a resource

Default: remove the sharing. For a genuinely process-wide resource (a global registry, a fixed port), serialize only
the tests that touch it, never the whole run.

- A `static Mutex<()>` guard at the top of the affected tests: dependency-free.
- `serial_test` 4.0.1: `#[test] #[serial(registry)] fn registers_a_handler() {}`; tests in one group run one at a
  time, `#[parallel]` opts back in, everything else stays parallel.
- cargo-nextest runs a process per test, so statics stop being shared (`references/testing/unit-integration.md`).

## Environment variables

`std::env::set_var` and `remove_var` are `unsafe` in edition 2024 (they race with readers on other threads), and tests
run in parallel: avoid them. Inject a lookup instead.

```rust
struct Config {
    port: u16,
}

impl Config {
    // Production passes `|k| std::env::var(k).ok()`; tests pass a closure.
    fn load(get: impl Fn(&str) -> Option<String>) -> Result<Self, String> {
        let raw = get("APP_PORT").ok_or("APP_PORT unset")?;
        let port = raw.parse().map_err(|e| format!("APP_PORT: {e}"))?;
        Ok(Self { port })
    }
}

#[cfg(test)]
mod tests {
    use super::*;

    #[test]
    fn reads_the_port() {
        assert_eq!(Config::load(|_| Some("8080".into())).unwrap().port, 8080);
        assert!(Config::load(|_| None).is_err());
    }
}
```

## Capability-gated live tests

A live suite (database, daemon, network) runs where its capability exists and fails loudly where a pipeline demands
it: one env var per suite with three modes.

```rust
/// `Ok(true)` runs the test, `Ok(false)` skips it, `Err` fails it.
fn gate(mode: Option<&str>, capability_present: bool) -> Result<bool, &'static str> {
    match (mode, capability_present) {
        (Some("off"), _) => Ok(false),
        (Some("require"), false) => Err("capability required but absent"),
        (_, present) => Ok(present),
    }
}
```

| Mode | Capability present | Capability absent |
| --- | --- | --- |
| `auto` / unset | run | skip |
| `off` | skip | skip |
| `require` | run | fail |

In a live test: `let mode = std::env::var("MYPRODUCT_LIVE_DB").ok();` then
`if !gate(mode.as_deref(), docker_available()).expect("live gate") { return; }`. Pipelines that must run the suite set
`require`; laptops without Docker leave `auto`. A skip prints one line saying why.

## Docker detection and resource notes

Detect Docker by connecting (`std::os::unix::net::UnixStream::connect`) to `DOCKER_HOST` minus `unix://`, else
`/var/run/docker.sock`; treat any other scheme as reachable. This misses rootless sockets when `DOCKER_HOST` is unset:
treat a failed `start()` under `auto` as a skip if that matters. Resource notes:

- `cargo test` runs binaries one after another, so per-process containers live one binary at a time; nextest (process
  per test) can start one per test: measure CPU, memory and ports before adopting it for container-heavy suites.
- Pin and pre-pull images in CI. Container start dominates: share one per process when startup exceeds a second and
  isolate tests by schema or database. Add ordering between parallel starts only if you observe contention.

## Sources

- https://docs.rs/testcontainers/0.28.0/testcontainers/
- https://docs.rs/tempfile/3.27.0/tempfile/
- https://docs.rs/wiremock/0.6.5/wiremock/
- https://docs.rs/serial_test/4.0.1/serial_test/
- https://docs.rs/dtor/1.0.7/dtor/

Verified against Rust 1.100.1, testcontainers 0.28.0, tempfile 3.27.0, wiremock 0.6.5, serial_test 4.0.1, dtor 1.0.7 on 2026-12-03.
