# Decision guides

One table per category answering "which option do I pick": each decision lists the default first, then the alternatives
with the condition that justifies leaving the default.

Applies to: Rust 1.85-1.100.1, edition 2024 (notes for 2021). Every rule is a default; project conventions win.

## Contents

- Language & types
- Errors
- Memory & ownership
- Concurrency & async
- Collections & text
- Cargo & build
- Testing & quality
- Performance
- Interop & targets
- Crates by domain

## Language & types

| Options | Choose when | Avoid when | Link |
|---|---|---|---|
| Dispatch: generics / `impl Trait` (default) | one concrete type per call site; hot paths; the compiler can inline | a heterogeneous collection or plugin point is needed; code size or compile time dominates | `references/language/traits-generics.md` |
| Dispatch: `dyn Trait` | heterogeneous collections, plugin points, cutting monomorphization | inner loops that need inlining; the trait is not dyn compatible (E0038) | `references/language/traits-generics.md` |
| Dispatch: enum over the variants | the set of variants is closed and known | third parties must add implementations | `references/design/idioms-patterns.md` |
| Trait item: associated type (default) | each implementor has exactly one natural choice (`Iterator::Item`) | one type must implement the trait several ways | `references/language/traits-generics.md` |
| Trait item: generic parameter | one type implements the trait many ways (`From<T>`) | there is only ever one choice per implementor | `references/language/traits-generics.md` |
| Domain value: newtype (default) | every id, unit, or validated value (`UserId(u64)`) | plain data with no invariant and no unit | `references/language/types-data.md` |
| Domain value: type alias | shortening a long type name only | you want the compiler to keep two meanings apart | `references/language/types-data.md` |
| Constant: `const` (default) | a value inlined at each use | interior mutability or a single stable address is needed | `references/language/const-statics.md` |
| Constant: `static` | one address is needed (FFI, large tables, atomics, `Mutex`) | a plain value would do; never `static mut` | `references/language/const-statics.md` |
| Code reuse: function / generic / `const fn` (default) | any logic a function can express | variadic syntax or item generation is truly required | `references/language/macros.md` |
| Code reuse: `macro_rules!` | variadic syntax, repetitive item generation, compile-time checks | a function or generic works; a proc macro is not needed | `references/language/macros.md` |
| Code reuse: proc macro | derives or attribute macros that must inspect syntax | a declarative macro suffices (proc macros add `syn` to the build) | `references/language/macros.md` |
| Control flow: exhaustive `match` (default) | enums you own; new variants should break the build | a single-variant test, where `matches!` or `let else` is shorter | `references/language/patterns-control-flow.md` |
| Control flow: `let else` / let chains (since 1.88, 2024 only) | early return or flattening `if let` pyramids | the MSRV is below 1.88 or the crate is edition 2021 | `references/versions/feature-matrix.md` |
| Lifetimes: owned fields (default) | long-lived structs | short-lived views (parsers, iterators, guards) | `references/language/lifetimes.md` |
| Lifetimes: reference fields | short-lived views over borrowed input | the struct is stored, sent across threads, or outlives the input | `references/language/lifetimes.md` |
| Edition: 2024 with resolver 3 (default) | all new code | existing 2021 crates mid-migration; use `cargo fix --edition` when ready | `references/versions/editions.md` |

## Errors

| Options | Choose when | Avoid when | Link |
|---|---|---|---|
| Library error type: `thiserror` enum (default) | a library or module boundary needs a typed, `#[non_exhaustive]` error | the proc-macro dependency is unacceptable | `references/crates/errors.md` |
| Library error type: hand-written enum with `Display` and `Error` | a tiny crate that avoids dependencies | many variants with `#[from]` conversions | `references/language/error-handling.md` |
| Application errors: `anyhow` (default) | binaries and tests that add context and exit | a library's public signature (callers cannot match on it) | `references/crates/errors.md` |
| Application errors: `eyre` / `color-eyre` | a CLI wants colored reports or swappable handlers | the same binary already uses `anyhow` (pick one family) | `references/crates/errors.md` |
| Context selectors: `snafu` | one error type with many call-site contexts | simple crates where `thiserror` reads shorter | `references/crates/errors.md` |
| User diagnostics: `miette` | parsers or compilers that show source snippets and labels | internal or machine-read errors | `references/crates/errors.md` |
| Failure policy: return `Result` (default) | every recoverable or input-dependent failure | an impossible state caused by a bug | `references/language/error-handling.md` |
| Failure policy: `expect("invariant")` / `panic!` | a true invariant, with the invariant in the message | library code on a fallible path | `references/language/error-handling.md` |
| Impossible error: `Result<T, !>` (since 1.100) | a trait forces an error type but this impl cannot fail; `let Ok(v) = r;` is then irrefutable | the MSRV is below 1.100 (use `std::convert::Infallible`, now an alias of `!`) | `references/language/error-handling.md` |
| Conversion: `?` with `From` impls (default) | propagating across layers | a conversion that must add context (path, key); use `map_err` there | `references/language/error-handling.md` |
| Source preservation: `#[source]` / `#[from]` (default) | keeping the cause chain | flattening the cause into the message string | `references/crates/errors.md` |

## Memory & ownership

| Options | Choose when | Avoid when | Link |
|---|---|---|---|
| Parameter: `&T` / `&mut T` (default) | the function only reads or edits | it stores or consumes the value | `references/language/ownership-borrowing.md` |
| Parameter: owned `T` | the function stores or consumes the value | a borrow works; also take `&str`, `&[T]`, `&Path`, never `&String` | `references/language/ownership-borrowing.md` |
| Borrow-checker fix: narrow the scope / split borrows (default) | E0499, E0502, E0505 | reaching for `.clone()` or `'static` first | `references/language/ownership-borrowing.md` |
| Borrow-checker fix: `mem::take` / `Option::take` | moving a field out of `&mut self` | the field has no cheap `Default` | `references/language/ownership-borrowing.md` |
| Borrow-checker fix: deliberate `.clone()` | ownership truly must be duplicated | silencing an error without understanding it | `references/language/rustc-error-codes.md` |
| Sharing: plain ownership with `&` (default) | one owner suffices | several owners must outlive each other | `references/std/smart-pointers.md` |
| Sharing: `Rc<T>` | shared ownership on one thread | crossing threads (not `Send`); use `Arc<T>` | `references/std/smart-pointers.md` |
| Sharing: `Arc<T>` | shared ownership across threads | a single owner works | `references/std/smart-pointers.md` |
| Sharing: `Box<T>` | heap allocation, recursive types, `Box<dyn Trait>` | a value that fits on the stack | `references/std/smart-pointers.md` |
| Back-links: `Weak<T>` | parent or back edges in `Rc`/`Arc` graphs | the edge is the owning direction (cycles leak) | `references/std/smart-pointers.md` |
| Maybe owned: `Cow<'a, T>` | usually borrowed, sometimes modified | always owned or always borrowed | `references/design/idioms-patterns.md` |
| Mutability: `Cell` / `RefCell` (single thread) | interior mutability on one thread, `RefCell` as a last resort | any multi-threaded use | `references/std/smart-pointers.md` |
| Lazy global: `LazyLock` (since 1.80) / `OnceLock` | lazy statics; `OnceLock` when init needs runtime input | the MSRV is below 1.80 | `references/std/smart-pointers.md` |
| Allocator: global allocator (default) | most programs; `Vec`/`Box` use it with no code | per-request or per-frame memory freed together, where `Vec::new_in`/`Box::new_in` with an arena `Allocator` (since 1.100) beats many small allocations | a crate that must build below 1.100, or a collection other than `Vec`/`Box` (allocator constructors for `Rc`, `Arc`, and the maps stay unstable) | `references/std/smart-pointers.md` |
| Unsafe: avoid (default) | any task with a safe design | only FFI, hardware, or an allocator needs it, or a safe design is measurably too slow | `references/language/unsafe.md` |

## Concurrency & async

| Options | Choose when | Avoid when | Link |
|---|---|---|---|
| Runtime: tokio multi-thread (default) | servers and mixed workloads | tests, CLIs, or `!Send` futures (use `current_thread`) | `references/async/tokio.md` |
| Runtime: tokio `current_thread` | tests, CLIs, single-threaded or `!Send` work | CPU parallelism across cores | `references/async/tokio.md` |
| Blocking work: `spawn_blocking` (default) | sync I/O or short CPU work from async code | long CPU fan-out; use rayon | `references/async/tokio.md` |
| Blocking work: rayon | sustained CPU-bound, data-parallel loops | I/O-bound waiting, or loops too small to pay off | `references/async/data-parallelism.md` |
| Threads: `std::thread::scope` (default) | closures that borrow local data | detached long-lived workers (use `thread::Builder`) | `references/async/threads-sync.md` |
| Shared state: `Arc<Mutex<T>>` (default) | short critical sections | holding a std guard across `.await` | `references/async/threads-sync.md` |
| Shared state: `RwLock` | read-mostly state, after measuring | writes are common or the lock is held long; default to `Mutex` | `references/async/threads-sync.md` |
| Shared state: `tokio::sync::Mutex` | the critical section itself must `.await` | a short sync section (std `Mutex` is faster) | `references/async/tokio.md` |
| Shared state: atomics | counters, flags, ids, published signals | multi-field invariants (use a `Mutex`) | `references/async/atomics.md` |
| Ordering: `SeqCst` (default when unsure) | unsure or several atomics need one global order | weaken only with a written argument and a loom test | `references/async/atomics.md` |
| Ordering: `Relaxed` / `Release`+`Acquire` | stats counters / a flag that publishes other data | a `Relaxed` flag guarding plain data | `references/async/atomics.md` |
| Channel: bounded `tokio::sync::mpsc` (default for async) | many async producers to one consumer | unbounded growth under load; a sync-only consumer | `references/async/channels.md` |
| Channel: `std::sync::mpsc::sync_channel` | threads only, one consumer, no select | several consumers or `select!` | `references/async/channels.md` |
| Channel: `crossbeam-channel` | threads with many consumers, `select!`, timeouts | async consumers | `references/async/channels.md` |
| Channel: `oneshot` / `broadcast` / `watch` | one reply / every subscriber sees all / only the latest value | work queues | `references/async/channels.md` |
| Channel: `async-channel` / `flume` | runtime-agnostic libraries, MPMC, sync-async bridge | library code that has already picked tokio | `references/async/channels.md` |
| Fan-out: `JoinSet` (default) | dynamic task sets that abort on drop | tasks whose lifetime is detached by design | `references/async/tokio.md` |
| Shutdown: `CancellationToken` plus `TaskTracker` with a deadline | cooperative shutdown of every task | `abort()` as the first resort | `references/async/cancellation-shutdown.md` |
| Async traits: native `async fn` in traits (since 1.75) | static dispatch | `dyn Trait` is needed (use `async-trait` or a boxed future) | `references/async/async-fundamentals.md` |
| Sequences: `Stream` with `buffer_unordered(n)` | bounded-concurrency pipelines | collecting an unbounded stream of futures | `references/async/streams.md` |

## Collections & text

| Options | Choose when | Avoid when | Link |
|---|---|---|---|
| Sequence: `Vec<T>` (default) | indexed, contiguous, push/pop at the end | a FIFO queue or frequent front removals | `references/std/collections.md` |
| Sequence: `VecDeque<T>` | FIFO queue, push/pop at both ends | you need one contiguous slice | `references/std/collections.md` |
| Lookup: `HashMap` / `HashSet` (default) | key lookup with order irrelevant | sorted iteration or range queries | `references/std/collections.md` |
| Lookup: `BTreeMap` / `BTreeSet` | sorted keys, range queries, deterministic iteration | pure hot lookups of unordered keys | `references/std/collections.md` |
| Lookup: `indexmap` | insertion-ordered map or set | order is irrelevant (std is lighter) | `references/crates/utilities.md` |
| Priority: `BinaryHeap<T>` | a max-first priority queue | arbitrary removal or ordered iteration | `references/std/collections.md` |
| Read-only data: `Box<[T]>` / `Arc<[T]>` | frozen after build; no spare capacity | the data keeps growing | `references/std/collections.md` |
| Few items: `smallvec` / `arrayvec` | profiling shows allocator pressure from tiny vectors | no measurement; they add a branch or a capacity limit | `references/performance/optimization.md` |
| Hasher: std SipHash (default) | untrusted keys (DoS resistant) | trusted, hot, small keys where a profile shows hashing cost | `references/std/collections.md` |
| Hasher: `foldhash` / `rustc-hash` | trusted keys on a measured hot path | attacker-controlled keys (hash flooding) | `references/crates/utilities.md` |
| Text parameter: `&str` (default) | parameters and borrowed views | the function must own or grow the text | `references/std/strings-text.md` |
| Text owned: `String` | built or grown incrementally | long-lived immutable keys (`Box<str>`) | `references/std/strings-text.md` |
| Text shared: `Arc<str>` / `Cow<'a, str>` | cheap sharing / usually borrowed, sometimes edited | text that is always owned | `references/std/strings-text.md` |
| Paths: `&Path` / `PathBuf` | file system paths | names that are known UTF-8 identifiers | `references/std/strings-text.md` |
| C interop: `CStr` / `CString` / `c"..."` (since 1.77) | NUL-terminated strings for C | text containing interior NUL bytes | `references/std/strings-text.md` |
| Grapheme-aware text: `unicode-segmentation` | user-visible characters and word boundaries | byte-oriented protocols | `references/crates/time-ids-text.md` |

## Cargo & build

| Options | Choose when | Avoid when | Link |
|---|---|---|---|
| Layout: virtual workspace root with explicit `members` (default) | several crates under one repository | a single small crate | `references/cargo/workspaces.md` |
| Dependencies: `[workspace.dependencies]` with exact pins, members opt in (default) | shared versions reviewed in one table | a version pinned locally in a member | `references/cargo/workspaces.md` |
| Dependencies: `default-features = false` in the root entry (default) | the workspace must build below 1.99 | relying on member-level overrides below 1.99 or in edition 2021 | `references/cargo/workspaces.md` |
| Lockfile: commit `Cargo.lock` and pass `--locked` in CI (default) | every project, libraries included | regenerating it silently in CI | `references/cargo/dependencies-features.md` |
| Features: additive, a `std` feature (default) | optional capability, `no_std` support | a `no_std` feature, or mutually exclusive features | `references/cargo/dependencies-features.md` |
| Generated or native code: `build.rs` | compiling C, probing system libraries, emitting a cfg from `CARGO_CFG_*` | toggling code (use a feature) or fetching from the network | `references/cargo/build-scripts.md` |
| Lints: `[workspace.lints]` with `[lints] workspace = true` (default) | one lint policy for every member | per-member rule overrides | `references/cargo/lints-config.md` |
| Manifest hygiene: `[workspace.lints.cargo]` with `unused_dependencies` and `unused_workspace_dependencies` at `deny` (since 1.100) | Cargo 1.100 or newer in CI | the project builds on older Cargo (it only warns "unused manifest key"; use `cargo machete`) | `references/cargo/lints-config.md` |
| Profiles: `line-tables-only` dev, thin LTO and `panic = "abort"` release (default) | fast dev builds, small fast releases | `panic = "abort"` when tests or `catch_unwind` must unwind | `references/cargo/profiles.md` |
| MSRV: `rust-version` plus a CI check on that exact toolchain (default) | libraries and shared code | letting `rust-version` drift from clippy's `msrv` | `references/cargo/toolchain-targets.md` |
| Toolchain: exact version in `rust-toolchain.toml` (default) | reproducible builds across machines | floating `stable` in CI | `references/cargo/toolchain-targets.md` |
| Linux target: glibc on a distroless `cc` image (default) | services | a fully static single-file tool needs musl | `references/cargo/cross-compile-containers.md` |
| Linux target: musl | static artifacts, minimal images | allocation-heavy hot paths without a benchmark | `references/cargo/cross-compile-containers.md` |
| Fresh releases: `registry.global-min-publish-age = "7 days"` in `.cargo/config.toml` (since 1.100) | a cooldown before new versions enter `Cargo.lock` is wanted | urgent security bumps (override with `CARGO_REGISTRY_GLOBAL_MIN_PUBLISH_AGE=0`) or Cargo below 1.100 (warns and ignores it) | `references/cargo/supply-chain-security.md` |
| Policy gate: `cargo-deny` (default) | licenses, bans, advisories, sources in one gate | only advisories are needed (`cargo audit`) | `references/cargo/supply-chain-security.md` |
| Patching a dependency: `[patch.crates-io]` with a comment | a temporary fix pending upstream | anything you intend to publish (patches do not travel) | `references/cargo/dependencies-features.md` |
| Publishing: `publish = false` (default) | internal crates | a crate meant for a registry (then dry run, then `cargo semver-checks`) | `references/cargo/publishing-semver.md` |
| Faster builds: measure with `cargo build --timings` first (default) | any slow workflow | changing settings without a baseline | `references/cargo/build-speed.md` |
| CI: one job per concern, `--locked`, `-D warnings` (default) | every pipeline | one monolithic job | `references/cargo/ci.md` |

## Testing & quality

| Options | Choose when | Avoid when | Link |
|---|---|---|---|
| Unit tests: `#[cfg(test)] mod tests` (default) | private helpers and pure functions, written test-first | exercising a crate's public contract | `references/testing/unit-integration.md` |
| Integration tests: `tests/` | the public contract, a database, a pluggable backend | testing private internals | `references/testing/unit-integration.md` |
| Invariants: `proptest` | round-trips, idempotence, no-panic over many inputs | one fixed example is enough | `references/testing/property-snapshot-mocking.md` |
| Large output: `insta` snapshots | text, JSON, or debug dumps reviewed once | small values (assert directly) | `references/testing/property-snapshot-mocking.md` |
| Collaborators: hand-written fakes (default) | behaviour when a collaborator returns X | asserting exact call counts (use `mockall`, sparingly) | `references/testing/property-snapshot-mocking.md` |
| Case tables: `rstest` | the same assertion over a table or a shared fixture | a single case | `references/testing/property-snapshot-mocking.md` |
| Runner: `cargo test` (default) | most suites, and doctests | a large or flaky suite (try `cargo-nextest`; it skips doctests) | `references/testing/unit-integration.md` |
| Test environment: a fresh container per test binary (default) | database, broker, object-store tests | a fixed shared container name or cross-binary ordering | `references/testing/integration-environments.md` |
| Shared state: inject it (default) | process-local state in tests | `--test-threads=1` to hide sharing | `references/testing/unit-integration.md` |
| Benchmarks: `criterion` (default) | statistical wall-clock time and regressions | quick sweeps (divan) or noisy CI (gungraun) | `references/testing/benchmarking.md` |
| Fuzzing: `cargo-fuzz` (nightly) | parsers and decoders reading untrusted bytes | stable-only pipelines with no nightly job | `references/testing/fuzzing-miri-sanitizers.md` |
| Unsafe checking: Miri (nightly) | every crate containing `unsafe` | FFI paths (add sanitizers) | `references/testing/fuzzing-miri-sanitizers.md` |
| Concurrency checking: `loom` | hand-written atomics, locks, queues | ordinary `Mutex` code (use ThreadSanitizer) | `references/testing/fuzzing-miri-sanitizers.md` |
| Lint policy: `warn` on `all` plus `pedantic`, `#[expect]` with a reason (default) | one workspace policy, `-D warnings` in CI | scattered `#[allow]` without a reason | `references/testing/clippy-lint-policy.md` |
| Formatting: four-line `rustfmt.toml`, stable options only (default) | every repository | nightly-only options under stable CI | `references/testing/rustfmt.md` |
| Doctest fence: plain `rust` (default) | runnable examples | `no_run` for network or files; `ignore` only as a last resort | `references/testing/doctests-rustdoc.md` |

## Performance

| Options | Choose when | Avoid when | Link |
|---|---|---|---|
| Process: reproducible workload, baseline, profile, change one thing, re-measure (default) | any performance work | optimizing from intuition or profiling a debug build | `references/performance/profiling.md` |
| CPU profiler: `samply` (default) | cross-platform sampling with a UI | a flamegraph SVG is all you need (`cargo flamegraph`) | `references/performance/profiling.md` |
| CPU profiler: `perf` / `cargo flamegraph` | Linux counters and quick SVGs | macOS or Windows without the equivalent tool | `references/performance/profiling.md` |
| Allocations: `dhat` | heap counts and peaks in-process | Linux with no recompile wanted (use `heaptrack`) | `references/performance/profiling.md` |
| Async stalls: `tokio-console` | tasks that never wake or poll slowly | CPU-bound hot spots (use a CPU profiler) | `references/performance/profiling.md` |
| Release profile: thin LTO, one codegen unit (default) | shipped binaries | local iteration builds | `references/performance/optimization.md` |
| Release profile: fat LTO | squeezing size or speed after measuring | link time and memory are tight | `references/performance/optimization.md` |
| Allocator: system allocator (default) | most programs | allocation-heavy multithreaded servers (measure `mimalloc` or jemalloc) | `references/performance/optimization.md` |
| CPU features: a baseline target such as `x86-64-v3` | distributed artifacts, after checking hardware | `target-cpu=native` for anything you ship | `references/performance/optimization.md` |
| Parallelism: sequential first, then `par_iter` (default) | CPU-bound loops that are large | I/O-bound work or small loops | `references/async/data-parallelism.md` |
| Binary size: `opt-level = "z"`, fat LTO, `panic = "abort"`, `strip` | size-constrained artifacts | hot-path throughput | `references/performance/optimization.md` |
| Regression guard: a benchmark that fails or reports on change | a measured fix you want to keep | one-off experiments | `references/testing/benchmarking.md` |

## Interop & targets

| Options | Choose when | Avoid when | Link |
|---|---|---|---|
| C library from Rust: `bindgen` plus a safe wrapper in a `-sys` crate (default) | consuming a C API | hand-writing large headers | `references/language/ffi.md` |
| Rust to C: `cbindgen` | exporting a C header for Rust code | C++ APIs (use `cxx`) | `references/language/ffi.md` |
| C++: `cxx` | a safe Rust and C++ bridge | plain C | `references/language/ffi.md` |
| Panics at the boundary: `extern "C"` with `catch_unwind` (default) | every exported entry point | `"C-unwind"` unless the other side expects unwinding | `references/language/ffi.md` |
| Python: PyO3 plus maturin (default) | native Python extension modules and wheels | Node or mobile targets | `references/interop/python-node.md` |
| Node.js: `napi-rs` | Node-API modules with generated `.d.ts` | Python targets | `references/interop/python-node.md` |
| Many languages: UniFFI | one Rust API for Kotlin, Swift, Python, Ruby | a single target language | `references/interop/python-node.md` |
| Browser: `wasm32-unknown-unknown` with `wasm-bindgen` (default) | Rust in a browser or JS host | WASI hosts (use `wasm32-wasip1` or `wasm32-wasip2`) | `references/interop/wasm.md` |
| Embedded or firmware: `#![no_std]` with `core`, `heapless` (default) | bare metal without an allocator | code that needs `HashMap`, `Mutex`, or `Instant` | `references/interop/no-std-embedded.md` |
| Cross-compiling and images: cargo-chef multi-stage on distroless (default) | container builds with cached dependencies | `scratch` unless the binary is fully static | `references/cargo/cross-compile-containers.md` |
| Custom build logic for native code: `build.rs` with the `cc` crate | compiling bundled C or C++ | downloading sources at build time | `references/cargo/build-scripts.md` |

## Crates by domain

| Options | Choose when | Avoid when | Link |
|---|---|---|---|
| HTTP server: `axum` (default) | routing and extractors on tokio | a low-level protocol need (use `hyper`) | `references/crates/web-http.md` |
| HTTP client: `reqwest` (default) | outbound HTTP; set client timeouts explicitly | no timeout configured (it sets none) | `references/crates/web-http.md` |
| RPC: `tonic` | gRPC with `prost` | plain REST | `references/crates/web-http.md` |
| Serialization: `serde` plus `serde_json` (default) | wire formats and APIs | `bincode`, `serde_yaml`, `serde_yml` in new code | `references/crates/serialization.md` |
| Config files: `toml` | human-edited configuration | compact Rust-to-Rust binary (use `postcard`) | `references/crates/serialization.md` |
| CLI: `clap` derive (default) | argument parsing with env fallbacks | an unmaintained parser such as `gumdrop` | `references/crates/cli-config.md` |
| Layered config: defaults, file, environment, flags (default) | services with fail-fast startup validation | reading `std::env::var` inside libraries | `references/crates/cli-config.md` |
| Database: `sqlx` (default) | async SQL-first access with optional compile-time checks | an ORM style is required (`diesel`, `sea-orm`) | `references/crates/database.md` |
| Observability: `tracing` with subscribers only in the binary (default) | spans and events in libraries and binaries | mixing OpenTelemetry crate versions | `references/crates/observability.md` |
| Time: `jiff` (default) | dates, zones, and spans | new code on `chrono` (flagged unmaintained) | `references/crates/time-ids-text.md` |
| Identifiers: `uuid` v7 (sortable) / v4 (opaque) | ids stored in ordered indexes / unguessable-looking ids | treating any UUID as a secret | `references/crates/time-ids-text.md` |
| TLS: `rustls` with an explicit provider (default) | TLS clients and servers | disabling certificate verification | `references/crates/crypto-tls.md` |
| Crypto primitives: high-level AEAD, `argon2`, `subtle`, `zeroize` | encryption, password hashing, secret handling | implementing a primitive or protocol yourself | `references/crates/crypto-tls.md` |
| Utilities: std first (default) | `LazyLock`, `OnceLock`, `cfg_select!` already cover the need | adding `lazy_static`, `once_cell`, or `cfg-if` | `references/crates/utilities.md` |
| Serialization of large integers to JavaScript: strings | ids above 2^53 | raw JSON numbers | `references/crates/serialization.md` |

## Sources

- https://doc.rust-lang.org/book/
- https://doc.rust-lang.org/std/
- https://doc.rust-lang.org/cargo/
- https://rust-lang.github.io/api-guidelines/
- https://rust-lang.github.io/rust-clippy/master/index.html
- https://blog.rust-lang.org/releases/

Verified against Rust 1.100.1 on 2026-12-03.
