---
name: rust
description: Write, review, debug and optimize Rust code and Cargo projects (Rust 1.100.1, edition 2024, gated by the project's MSRV from 1.85) - language, std, async and tokio, concurrency, Cargo workspaces, lints and clippy, testing, performance, FFI, WASM, no_std and crate choice. Use when working with .rs files, Cargo.toml, Cargo.lock, build.rs, rust-toolchain.toml, clippy.toml, rustfmt.toml, deny.toml or .cargo/config.toml, when fixing rustc or clippy errors such as E0502 or E0382, when designing error types, choosing crates, or setting up CI, lints and quality gates for a Rust workspace.
compatibility: Claude Code (uses file paths and ${CLAUDE_SKILL_DIR}); rustup with cargo 1.85+; bash; python3 optional (toolchain-probe JSON parsing); network only for check-snippet --dep and the advisory databases that deps-report reads.
metadata:
  min-rust: "1.85"
  content-current-to: "Rust 1.100.1 (2026-11)"
allowed-tools:
  - Bash(bash ${CLAUDE_SKILL_DIR}/scripts/toolchain-probe.sh *)
  - Bash(bash ${CLAUDE_SKILL_DIR}/scripts/check-snippet.sh *)
  - Bash(bash ${CLAUDE_SKILL_DIR}/scripts/gate.sh *)
  - Bash(bash ${CLAUDE_SKILL_DIR}/scripts/deps-report.sh *)
paths:
  - "**/*.rs"
  - "**/Cargo.toml"
  - "**/Cargo.lock"
  - "**/build.rs"
  - "**/rust-toolchain"
  - "**/rust-toolchain.toml"
  - "**/.cargo/config.toml"
  - "**/clippy.toml"
  - "**/.clippy.toml"
  - "**/rustfmt.toml"
  - "**/.rustfmt.toml"
  - "**/deny.toml"
---

# Rust

Current-to-Rust-1.100.1 guidance for the language, std, async and concurrency, Cargo and workspaces, testing and lints,
performance, interop (FFI, Python, Node, WASM, no_std) and the common crates. Every feature newer than 1.85 is tagged
`(since 1.xx)` so output can be gated by the project's minimum supported Rust version (MSRV). Look up a decision, a
mistake, or a version fallback in the decision guides, pitfalls, or feature matrix before guessing, and validate with
the bundled scripts. Load reference files on demand; never load a whole folder.

## Requirements

- Toolchain: rustup and cargo 1.85 or newer; the content is current to Rust 1.100.1 (edition 2024). Optional pieces are
  detected, not assumed: clippy and rustfmt components, `cargo-deny`, `cargo-nextest`, `cargo-llvm-cov`, and Miri
  (nightly only).
- Shell: bash. python3 is optional (the probe parses cargo metadata JSON with it and falls back to grep).
- Network: only for `check-snippet.sh --dep` without a pinned version and for the advisory database that
  `deps-report.sh` or `cargo deny` reads. Everything else runs offline.

## Workflow

1. **Probe the toolchain.** Run `bash ${CLAUDE_SKILL_DIR}/scripts/toolchain-probe.sh` in the project; read the MSRV,
   edition, resolver, `rust-toolchain.toml` channel, config files found, and which tools are installed.
2. **Project conventions win.** Existing lints, rustfmt/clippy/deny config, error style, crate choices, and any
   project instruction file override every default in this skill. Match the surrounding code first.
3. **Gate by version.** Never emit an item whose "Since" is above the MSRV, and nothing from the "never emit" table in
   [`references/deprecations.md`](references/deprecations.md). Use the fallbacks in [`references/versions/feature-matrix.md`](references/versions/feature-matrix.md).
4. **Route.** Load the one to three reference files the task needs from the Routing table; start with
   [`references/decision-guides.md`](references/decision-guides.md) for "which should I use" and [`references/pitfalls.md`](references/pitfalls.md) for "why does this fail".
5. **Write the smallest correct change.** TDD for logic: failing test, minimal code, refactor. Integration tests where
   a crate contract, database, or pluggable-backend boundary is crossed.
6. **Validate, then fix.** Run `gate.sh` (fmt, clippy `-D warnings`, test, doc, deny); use `check-snippet.sh` for
   isolated experiments; walk [`references/review-checklists.md`](references/review-checklists.md) for each touched category. Repeat until green.
7. **Load only what the task needs.** Read each reference once, only the sections you need, and stop loading when the
   task is answerable; a whole folder is never the right unit.

## Always-on rules

Defaults; the project overrides them.

- Edition 2024 and resolver 3 for new code; keep the MSRV in `rust-version` and clippy's `msrv`; verify it in CI.
- No unstable features and no nightly-only flags on stable (`#![feature]`, `-Z`, nightly rustfmt keys).
- No `unwrap` or `expect` on fallible paths in library code; `expect("invariant")` only for true invariants.
- Library errors are a typed `#[non_exhaustive]` enum (thiserror); binaries use anyhow-style context at the top.
- `unsafe` only with a `// SAFETY:` comment and a `# Safety` doc section; workspace `unsafe_code = "deny"`, opened
  locally; run Miri over unsafe modules.
- Workspace inheritance: shared dependencies pinned exactly (`=x.y.z`) in `[workspace.dependencies]`, members opt in
  with `workspace = true`, and `[lints] workspace = true`.
- Commit `Cargo.lock`; `--locked` on every CI cargo command; clippy `-D warnings` with `all` and `pedantic` at warn.
- rustfmt with `max_width = 100` and stable options only.
- Never block in async code and never hold a std guard across `.await`; use bounded channels; every task has an owner
  and every shutdown a deadline.
- Prefer std where it now covers the need: `LazyLock`/`OnceLock`, `cfg_select!`, native async fn in traits.
- Doc floor: a one-line `///` on every public item, `# Errors` on fallible functions, `# Panics` where reachable.
- Never log secrets; keep them out of `Debug`, errors, and config dumps.
- Measure before optimizing: reproducible workload, release build with symbols, one change at a time.

## Routing

| Load when the task involves | File |
|---|---|
| Choosing between options (dispatch, errors, channels, crates, profiles) | [`references/decision-guides.md`](references/decision-guides.md) |
| A recurring mistake, a surprising failure, "why does this not work" | [`references/pitfalls.md`](references/pitfalls.md) |
| Finishing a change; reviewing Rust work before declaring done | [`references/review-checklists.md`](references/review-checklists.md) |
| An item that is unstable, removed, or deprecated (never emit on stable) | [`references/deprecations.md`](references/deprecations.md) |
| A rustc error code, reading compiler output, E0xxx | [`references/language/rustc-error-codes.md`](references/language/rustc-error-codes.md) |
| Moves, borrows, E0382/E0499/E0502, drop order, `mem::take` | [`references/language/ownership-borrowing.md`](references/language/ownership-borrowing.md) |
| Lifetime annotations, elision, variance, `impl Trait` capture, `use<..>` | [`references/language/lifetimes.md`](references/language/lifetimes.md) |
| Structs, enums, newtypes, `repr`, numeric conversions, derives | [`references/language/types-data.md`](references/language/types-data.md) |
| Traits, generics, bounds, `dyn`, GATs, coherence, const generics | [`references/language/traits-generics.md`](references/language/traits-generics.md) |
| `match`, `let else`, let chains, guards, slice patterns, `cfg_select!` | [`references/language/patterns-control-flow.md`](references/language/patterns-control-flow.md) |
| Closures, `Fn` traits, iterator adaptors, `collect` | [`references/language/closures-iterators.md`](references/language/closures-iterators.md) |
| `Result`, `?`, error enums, panics policy, exit codes | [`references/language/error-handling.md`](references/language/error-handling.md) |
| Modules, file layout, visibility, re-exports, `use` | [`references/language/modules-visibility.md`](references/language/modules-visibility.md) |
| `const`, `static`, `const fn`, thread-locals, global state | [`references/language/const-statics.md`](references/language/const-statics.md) |
| `macro_rules!`, proc macros, macro diagnostics | [`references/language/macros.md`](references/language/macros.md) |
| `unsafe`, raw pointers, provenance, `MaybeUninit`, audit, Miri | [`references/language/unsafe.md`](references/language/unsafe.md) |
| `extern "C"`, `repr(C)`, bindgen/cbindgen, callbacks, linking | [`references/language/ffi.md`](references/language/ffi.md) |
| `Vec`, `HashMap`, `BTreeMap`, `VecDeque`, slices | [`references/std/collections.md`](references/std/collections.md) |
| `String`, `&str`, UTF-8, `Path`, `OsStr`, `CStr`, `format!` | [`references/std/strings-text.md`](references/std/strings-text.md) |
| `Box`, `Rc`, `Arc`, `Cell`, `RefCell`, `OnceLock`, `LazyLock`, `Cow`, `Pin` | [`references/std/smart-pointers.md`](references/std/smart-pointers.md) |
| Integer overflow, `checked_`/`strict_` ops, floats, `NonZero` | [`references/std/numerics.md`](references/std/numerics.md) |
| `std::io`, `fs`, `process::Command`, `env`, `Instant` | [`references/std/io-fs-process-env.md`](references/std/io-fs-process-env.md) |
| `async`/`.await`, `Future`, `Pin`, wakers, async in traits | [`references/async/async-fundamentals.md`](references/async/async-fundamentals.md) |
| tokio runtime, `spawn`, `JoinSet`, `select!`, `spawn_blocking`, features | [`references/async/tokio.md`](references/async/tokio.md) |
| Cancellation, `select!` cancel safety, graceful shutdown, SIGTERM | [`references/async/cancellation-shutdown.md`](references/async/cancellation-shutdown.md) |
| Channels, mpsc, oneshot, broadcast, backpressure | [`references/async/channels.md`](references/async/channels.md) |
| `Stream`, `StreamExt`, `buffer_unordered`, async pipelines | [`references/async/streams.md`](references/async/streams.md) |
| Threads, `Mutex`, `RwLock`, `Condvar`, `Send`/`Sync`, deadlocks | [`references/async/threads-sync.md`](references/async/threads-sync.md) |
| Atomics, `Ordering`, lock-free code, `compare_exchange` | [`references/async/atomics.md`](references/async/atomics.md) |
| rayon, `par_iter`, CPU-bound parallel loops | [`references/async/data-parallelism.md`](references/async/data-parallelism.md) |
| Public API design, naming, conversions, SemVer-safe signatures | [`references/design/api-guidelines.md`](references/design/api-guidelines.md) |
| Newtype, typestate, builder, RAII guard, extension trait patterns | [`references/design/idioms-patterns.md`](references/design/idioms-patterns.md) |
| `Cargo.toml` package keys, targets, `include`/`exclude`, key naming | [`references/cargo/manifest.md`](references/cargo/manifest.md) |
| Workspaces, adding a member crate, `[workspace.package]`, shared pins, inheritance | [`references/cargo/workspaces.md`](references/cargo/workspaces.md) |
| Dependencies, features, unification, resolver, `[patch]`, `Cargo.lock` | [`references/cargo/dependencies-features.md`](references/cargo/dependencies-features.md) |
| `[lints]`, `.cargo/config.toml`, aliases, env overrides | [`references/cargo/lints-config.md`](references/cargo/lints-config.md) |
| Profiles, LTO, `panic = "abort"`, `opt-level`, custom profiles | [`references/cargo/profiles.md`](references/cargo/profiles.md) |
| `rust-toolchain.toml`, MSRV, rustup, targets and tiers | [`references/cargo/toolchain-targets.md`](references/cargo/toolchain-targets.md) |
| `build.rs`, `cargo::` directives, `links`, check-cfg | [`references/cargo/build-scripts.md`](references/cargo/build-scripts.md) |
| Slow builds, linkers, `--timings`, caching | [`references/cargo/build-speed.md`](references/cargo/build-speed.md) |
| GitHub Actions for Rust, caching, MSRV and coverage jobs | [`references/cargo/ci.md`](references/cargo/ci.md) |
| Cross-compiling, musl vs glibc, Docker images, reproducible builds | [`references/cargo/cross-compile-containers.md`](references/cargo/cross-compile-containers.md) |
| `cargo publish`, SemVer rules, yanking, docs.rs metadata | [`references/cargo/publishing-semver.md`](references/cargo/publishing-semver.md) |
| Built-in cargo commands and third-party cargo tools | [`references/cargo/subcommands-tools.md`](references/cargo/subcommands-tools.md) |
| cargo-deny, cargo-audit, cargo-vet, SBOMs, dependency risk | [`references/cargo/supply-chain-security.md`](references/cargo/supply-chain-security.md) |
| Unit tests, integration tests, TDD loop, nextest, coverage | [`references/testing/unit-integration.md`](references/testing/unit-integration.md) |
| Test containers, temp files, HTTP fakes, gated live tests | [`references/testing/integration-environments.md`](references/testing/integration-environments.md) |
| proptest, insta, fakes versus mockall, rstest | [`references/testing/property-snapshot-mocking.md`](references/testing/property-snapshot-mocking.md) |
| Doc comments and their budget, doctests, rustdoc lints, intra-doc links, `#[deprecated]` | [`references/testing/doctests-rustdoc.md`](references/testing/doctests-rustdoc.md) |
| Clippy configuration, lint groups, `#[expect]`, `clippy.toml` | [`references/testing/clippy-lint-policy.md`](references/testing/clippy-lint-policy.md) |
| rustfmt configuration and CI check | [`references/testing/rustfmt.md`](references/testing/rustfmt.md) |
| Benchmarks: criterion, divan, gungraun, `black_box` | [`references/testing/benchmarking.md`](references/testing/benchmarking.md) |
| Fuzzing, Miri, sanitizers, loom | [`references/testing/fuzzing-miri-sanitizers.md`](references/testing/fuzzing-miri-sanitizers.md) |
| Profilers, flamegraphs, heap profiling, tokio-console | [`references/performance/profiling.md`](references/performance/profiling.md) |
| Optimizing code and builds, allocators, binary size | [`references/performance/optimization.md`](references/performance/optimization.md) |
| PyO3, maturin, napi-rs, UniFFI bindings | [`references/interop/python-node.md`](references/interop/python-node.md) |
| WebAssembly targets, wasm-bindgen, trunk, wasm size | [`references/interop/wasm.md`](references/interop/wasm.md) |
| `#![no_std]`, embedded-hal, firmware, embassy | [`references/interop/no-std-embedded.md`](references/interop/no-std-embedded.md) |
| thiserror, anyhow, eyre, snafu, miette | [`references/crates/errors.md`](references/crates/errors.md) |
| axum, tower, hyper, reqwest, tonic, utoipa | [`references/crates/web-http.md`](references/crates/web-http.md) |
| serde, serde_json, TOML, YAML, postcard, CSV | [`references/crates/serialization.md`](references/crates/serialization.md) |
| clap, config layering, secrets in config, exit codes | [`references/crates/cli-config.md`](references/crates/cli-config.md) |
| sqlx, diesel, sea-orm, rusqlite, redis, pooling | [`references/crates/database.md`](references/crates/database.md) |
| tracing, OpenTelemetry, metrics, tokio-console layer | [`references/crates/observability.md`](references/crates/observability.md) |
| rustls, RustCrypto, constant-time compare, zeroize | [`references/crates/crypto-tls.md`](references/crates/crypto-tls.md) |
| jiff, chrono, uuid, ulid, regex, unicode-segmentation | [`references/crates/time-ids-text.md`](references/crates/time-ids-text.md) |
| itertools, bytes, smallvec, indexmap, dashmap, parking_lot, rand | [`references/crates/utilities.md`](references/crates/utilities.md) |
| Which edition, edition differences, `cargo fix --edition` | [`references/versions/editions.md`](references/versions/editions.md) |
| Can I use feature X at MSRV Y; fallbacks for older Rust | [`references/versions/feature-matrix.md`](references/versions/feature-matrix.md) |
| What changed in a release between 1.80 and 1.100.1 | [`references/versions/releases-1.80-1.100.md`](references/versions/releases-1.80-1.100.md) |

## Templates

| Template | Use for |
|---|---|
| `assets/templates/Cargo.workspace.toml.template` | Virtual workspace root: shared pins, lints, profiles |
| `assets/templates/Cargo.member.toml.template` | Member manifest inheriting edition, MSRV, license, lints |
| `assets/templates/rust-toolchain.toml.template` | Exact toolchain pin with components and targets |
| `assets/templates/clippy.toml.template` | Clippy `msrv`, doc idents, disallowed items |
| `assets/templates/rustfmt.toml.template` | Stable-only formatting options |
| `assets/templates/deny.toml.template` | cargo-deny policy: advisories, licenses, bans, sources |
| `assets/templates/cargo-config.toml.template` | Shared `.cargo/config.toml` for local builds and CI |
| `assets/templates/ci.yml.template` | GitHub Actions pipeline for a workspace |
| `assets/templates/Dockerfile.template` | cargo-chef multi-stage image on a distroless runtime |
| `assets/templates/lib.rs.template` | Crate root with docs, public surface, unit tests |
| `assets/templates/main.rs.template` | tokio binary with clap, tracing, graceful shutdown |
| `assets/templates/error.rs.template` | Library error enum and `Result` alias |
| `assets/templates/integration-test.rs.template` | Public-API test file under `tests/` |
| `assets/templates/bench.rs.template` | criterion benchmark under `benches/` |
| `assets/templates/build.rs.template` | Deterministic build script using `cargo::` directives |

Copy, drop `.template`, rename; then fill placeholders (Contoso, my-product, my-crate).

## Worked examples

**1. "Fix E0502 in this function"**
Expected: load [`references/language/rustc-error-codes.md`](references/language/rustc-error-codes.md) and [`references/language/ownership-borrowing.md`](references/language/ownership-borrowing.md); apply the
smallest scope-narrowing fix (finish the shared borrow before the mutation, or copy the value out) instead of cloning;
confirm the reduced case with `check-snippet.sh`, then the project with `gate.sh`.

**2. "Add a new library crate to our workspace with shared deps and lints"**
Expected: load [`references/cargo/workspaces.md`](references/cargo/workspaces.md); copy `assets/templates/Cargo.member.toml.template` and
`lib.rs.template`, add the member path to the root `members`, inherit edition, `rust-version`, lints, and exact pins
via `workspace = true`, and add any new dependency to the root table first; validate with `gate.sh`.

**3. "Make this tokio service shut down gracefully on SIGTERM"**
Expected: load [`references/async/cancellation-shutdown.md`](references/async/cancellation-shutdown.md) and [`references/async/tokio.md`](references/async/tokio.md); one root
`CancellationToken` with child tokens, every task tracked by `TaskTracker` or `JoinSet`, a shutdown deadline that logs
stragglers and exits non-zero; validate with `gate.sh`.

## Scripts

| Script | Run | Purpose |
|---|---|---|
| toolchain-probe | `bash ${CLAUDE_SKILL_DIR}/scripts/toolchain-probe.sh [dir]` | JSON: rustc/cargo versions, toolchain file, MSRV, edition, config files, installed tools |
| check-snippet | `bash ${CLAUDE_SKILL_DIR}/scripts/check-snippet.sh file.rs [--toolchain X] [--mode check\|run\|test\|clippy] [--edition E] [--dep name@ver:feat]` | Compile a snippet in an isolated temp crate; JSON result, compiler output on stderr |
| gate | `bash ${CLAUDE_SKILL_DIR}/scripts/gate.sh [dir] [--only steps] [--skip steps] [--all-features]` | Run fmt, clippy, test, doc, deny (`--locked` when a lockfile exists); JSON per step |
| deps-report | `bash ${CLAUDE_SKILL_DIR}/scripts/deps-report.sh [dir] [--crate name] [--no-advisories]` | Duplicate versions, who pulls in a crate, advisory/license/ban status |

JSON on stdout, diagnostics on stderr. Exit codes: 0 ok, 1 failed, 2 usage error, 3 missing prerequisite. The scripts
never modify the project (builds write `target/`); `check-snippet.sh` builds in an isolated temp crate.
