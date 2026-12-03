# Pitfalls

The highest-value Rust mistakes by category, each with the fix and the reference file that explains it.

Applies to: Rust 1.85-1.100.1, edition 2024 (notes for 2021). Every fix is a default; project conventions win.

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

| Mistake | Fix | Link |
|---|---|---|
| Adding `#![feature(..)]` to clear E0658 | Nightly only; use the stable replacement listed as "never emit" | `references/deprecations.md` |
| Emitting a feature newer than the project's MSRV | Check the Since column and use the listed fallback | `references/versions/feature-matrix.md` |
| Using let chains in an edition 2021 crate or below MSRV 1.88 | Nest `if let`, or use `let else` | `references/language/patterns-control-flow.md` |
| `_ =>` arm on an enum you own | List the variants so a new one breaks the build | `references/language/patterns-control-flow.md` |
| `mut`, `ref`, or `&` inside an implicitly borrowing pattern in edition 2024 | Write the explicit pattern, or bind normally and copy | `references/language/patterns-control-flow.md` |
| `static mut` | Atomics, `Mutex`, `OnceLock`, or `LazyLock` (`static_mut_refs` is denied in 2024) | `references/language/const-statics.md` |
| Interior-mutable type (`AtomicU32`, `Mutex`) in a `const` | Every use is a fresh copy; use a `static` | `references/language/const-statics.md` |
| `as` between integer types to convert | `From` or `TryFrom`; `as` only for intended truncation, with a comment | `references/language/types-data.md` |
| Public enum or struct without `#[non_exhaustive]` that will grow | Add it, so a new variant is not a breaking change | `references/language/types-data.md` |
| `dyn Trait` with a generic method, `-> Self`, or `async fn` (E0038) | `where Self: Sized` on that method, enum dispatch, or generics | `references/language/rustc-error-codes.md` |
| Writing a macro where a function or `const fn` works | Use a function; reserve macros for variadic syntax or item generation | `references/language/macros.md` |
| `pub` on items of a private module that nothing re-exports | `pub(crate)` (the `unreachable_pub` lint flags it) | `references/language/modules-visibility.md` |

## Errors

| Mistake | Fix | Link |
|---|---|---|
| `unwrap()` on a fallible path in library code | Return `Result`; `expect("why this cannot fail")` only for true invariants | `references/language/error-handling.md` |
| Returning `Box<dyn Error>` or `String` errors from a library | A typed `#[non_exhaustive]` enum with `source()` wired | `references/crates/errors.md` |
| Logging an error and returning it | Handle it or return it; log once at the boundary | `references/crates/errors.md` |
| `#[from]` on a broad type such as `io::Error` | A struct variant with `#[source]` plus context (path, key) | `references/crates/errors.md` |
| Secrets in error messages or `Debug` output | Redact; errors get logged and shown to users | `references/crates/errors.md` |
| Mixing `anyhow` and `eyre` in one binary | Pick one family per binary | `references/crates/errors.md` |
| `?` failing with E0277 because no `From` impl exists | Add `From`, or `map_err` at that call | `references/language/rustc-error-codes.md` |

## Memory & ownership

| Mistake | Fix | Link |
|---|---|---|
| E0502: holding `&v[0]` while calling `v.push` | Finish using the shared borrow first, or copy the value out | `references/language/rustc-error-codes.md` |
| `.clone()` to silence the borrow checker | Try scope narrowing and split borrows first | `references/language/ownership-borrowing.md` |
| E0382: using a value after a move into a call or loop | Borrow (`&x`), clone deliberately, or restructure | `references/language/rustc-error-codes.md` |
| E0507: moving out of `&self` or an indexed `Vec` | `mem::take`, `Option::take`, `.clone()`, or borrow | `references/language/ownership-borrowing.md` |
| E0515 or E0597: returning a reference to a local | Return the owned value, or move the owner to an outer scope | `references/language/lifetimes.md` |
| `'static` bound added to make an error disappear | Confirm the data is truly owned; otherwise fix the lifetime | `references/language/lifetimes.md` |
| `&String`, `&Vec<T>`, `&PathBuf` parameters | Take `&str`, `&[T]`, `&Path` | `references/language/ownership-borrowing.md` |
| `Rc::new_in`, `Arc::new_in`, or a map's allocator constructor on stable (E0658) | Only `Box` and `Vec` take a stable allocator (since 1.100); use an arena crate otherwise | `references/std/smart-pointers.md` |
| `Rc` or `Arc` cycles | Make the back edge a `Weak<T>`; cycles leak | `references/std/smart-pointers.md` |
| Reading a local you moved into a `thread::spawn` closure (E0373) | `move` closure, or `thread::scope` to borrow | `references/language/rustc-error-codes.md` |

## Concurrency & async

| Mistake | Fix | Link |
|---|---|---|
| Blocking calls (`std::thread::sleep`, sync I/O, long CPU loops) inside async code | `tokio::time::sleep`, `tokio::fs`, or `spawn_blocking` | `references/async/async-fundamentals.md` |
| Holding a `std::sync::MutexGuard` across `.await` | Scope the guard so it drops first; `tokio::sync::Mutex` only if the section must await | `references/async/threads-sync.md` |
| Non-cancel-safe future (`read_exact`, `write_all`, `Mutex::lock`) in a looping `select!` | Use cancel-safe calls, or run the step in a spawned task and await its handle | `references/async/cancellation-shutdown.md` |
| Mutating state before an `.await` that can be dropped | Mutate after the last await of a unit of work, or restore in a sync `Drop` guard | `references/async/cancellation-shutdown.md` |
| Spawned tasks nobody tracks | Own them with a `JoinSet` or `TaskTracker` so shutdown can wait | `references/async/cancellation-shutdown.md` |
| Unbounded channels | Bounded channel with a capacity from a latency or memory budget | `references/async/channels.md` |
| Unbounded stream of futures collected and `join_all`ed | `buffer_unordered(n)` or `for_each_concurrent(n, ..)` with an explicit `n` | `references/async/streams.md` |
| `tokio::spawn` with a reference to a local | Move owned data in (`Arc`, clones); the task needs `'static` | `references/async/tokio.md` |
| Relaxed atomic flag guarding plain data | `Release` store with `Acquire` load, or a `Mutex` | `references/async/atomics.md` |
| `load` then `store` to update an atomic | One read-modify-write: `fetch_*`, `update`, or a CAS loop | `references/async/atomics.md` |
| Inconsistent lock order across two locks | One documented global order; order by a stable key | `references/async/threads-sync.md` |
| Native `async fn` in a public trait without a Send bound | Spell `-> impl Future<Output = T> + Send` in the signature | `references/async/async-fundamentals.md` |

## Collections & text

| Mistake | Fix | Link |
|---|---|---|
| Slicing a string by byte index at a user-visible boundary | Iterate `chars()` or `char_indices()`; use `unicode-segmentation` for graphemes | `references/std/strings-text.md` |
| Relying on `HashMap` iteration order | Use `BTreeMap` or `indexmap` | `references/std/collections.md` |
| A fast hasher on attacker-controlled keys | Keep SipHash for untrusted keys | `references/std/collections.md` |
| `CString::new(s)?.as_ptr()` in one expression | Keep the `CString` alive in a local while C uses the pointer | `references/std/strings-text.md` |
| Plain `+` overflow trusted in release builds | Explicit `checked_`, `wrapping_`, or `strict_` (since 1.91) methods, or `overflow-checks = true` | `references/std/numerics.md` |
| Comparing computed floats with `==`, or floats for money | `total_cmp` or an epsilon; integers in minor units | `references/std/numerics.md` |
| Building a command line from untrusted input | `Command` with separate args, never `sh -c` | `references/std/io-fs-process-env.md` |

## Cargo & build

| Mistake | Fix | Link |
|---|---|---|
| Surprise features in a shared dependency (unification) | `cargo tree -e features -i <crate>`; features must be additive | `references/cargo/dependencies-features.md` |
| Relying on a member's `default-features = false` below Cargo 1.99 or in edition 2021 | Set it in the root entry and add features per member | `references/cargo/workspaces.md` |
| A `no_std` feature, or features that exclude each other | Add `std` and gate on it; `compile_error!` if exclusivity is unavoidable | `references/cargo/dependencies-features.md` |
| Version pinned locally in a member | Add to the root table, then `dep.workspace = true` | `references/cargo/workspaces.md` |
| Caret ranges in `[workspace.dependencies]` | Exact `=x.y.z` pins so every bump is a reviewed diff | `references/cargo/workspaces.md` |
| Missing or ignored `Cargo.lock` | Commit it, even for libraries | `references/cargo/dependencies-features.md` |
| Cargo commands in CI without `--locked` | Add it to every command | `references/cargo/ci.md` |
| `rust-version` that disagrees with clippy's `msrv` or CI | Keep all three equal and test the exact toolchain | `references/cargo/toolchain-targets.md` |
| Assuming the resolver always honors the MSRV | Fallback applies to new resolutions only and can still pick an incompatible version | `references/cargo/dependencies-features.md` |
| `[lints.cargo]` in a project that builds below Cargo 1.100, or other nightly-only keys | Below 1.100 it only warns "unused manifest key" and checks nothing; use `cargo machete` there | `references/cargo/lints-config.md` |
| Build scripts or CI reading paths inside `target/<profile>/build/` | Layout changed in 1.100 and is internal; take outputs from `--message-format=json` | `references/cargo/build-speed.md` |
| Setting `registry.global-min-publish-age` and expecting older Cargo to honor it | Cargo before 1.100 warns and ignores it; pair it with an update bot's minimum age | `references/cargo/supply-chain-security.md` |
| Build script with no `rerun-if-*` directive | Emit at least one; otherwise it reruns on every package change | `references/cargo/build-scripts.md` |
| `cfg!` or `#[cfg]` in `build.rs` to learn the target | Read `CARGO_CFG_*`; the script sees the host | `references/cargo/build-scripts.md` |
| Build script that fetches from the network or writes outside `OUT_DIR` | Keep builds offline and deterministic | `references/cargo/build-scripts.md` |
| Expecting `[patch]` entries to ship with a published crate | They do not; fix upstream or vendor | `references/cargo/dependencies-features.md` |

## Testing & quality

| Mistake | Fix | Link |
|---|---|---|
| `--test-threads=1` to hide shared state | Inject the state; add nextest only for flaky shared-state suites | `references/testing/unit-integration.md` |
| Mutating the process environment (`set_var`) in tests | Pass values in; lock only the shared resource (`#[serial]`) | `references/testing/integration-environments.md` |
| Fixed container name shared across test binaries | A fresh container per test binary, removed at exit | `references/testing/integration-environments.md` |
| A live suite that assumes another suite already ran its schema | Apply every schema and role the suite depends on | `references/testing/integration-environments.md` |
| Using nextest and expecting doctests to run | Add `cargo test --workspace --doc` | `references/cargo/ci.md` |
| `#[allow(lint)]` without a reason | `#[expect(lint, reason = "...")]` (since 1.81) so dead suppressions warn | `references/testing/clippy-lint-policy.md` |
| `forbid(unsafe_code)` workspace-wide while one module needs unsafe | `deny` with a local `#![allow(unsafe_code)]` | `references/language/unsafe.md` |
| Nightly-only rustfmt options in a repository with stable CI | Keep to the four stable keys; stable ignores the rest with a warning | `references/testing/rustfmt.md` |
| `ignore` on a doctest that could compile | `no_run`, or `text` for non-Rust | `references/testing/doctests-rustdoc.md` |
| Unconditional `feature(doc_cfg)` | Gate with `cfg_attr(docsrs, ..)`; it breaks stable doc builds | `references/testing/doctests-rustdoc.md` |
| Running fuzz targets on stable | `cargo +nightly fuzz`; pin a dated nightly in CI | `references/testing/fuzzing-miri-sanitizers.md` |
| Benchmarking a debug build or an unused result | `cargo bench` builds optimized; return the value or `black_box` it | `references/testing/benchmarking.md` |
| Expecting `#[bench]` on stable | It is removed (since 1.88); use criterion, divan, or gungraun | `references/testing/benchmarking.md` |

## Performance

| Mistake | Fix | Link |
|---|---|---|
| Optimizing from intuition | Reproducible workload, baseline, profile, change one thing, re-measure | `references/performance/profiling.md` |
| Profiling a debug build | Use a `profiling` profile inheriting release with symbols | `references/performance/profiling.md` |
| `-C target-cpu=native` in a distributed artifact | Use a baseline such as `x86-64-v3` after checking hardware | `references/performance/optimization.md` |
| `panic = "abort"` with tests that need unwinding | Tests ignore it; test abort paths via a subprocess | `references/cargo/profiles.md` |
| Changing build settings without a baseline | `cargo build --timings` before and after each change | `references/cargo/build-speed.md` |
| Nightly-only build options in a committed stable config | Keep them out (`-Zthreads`, cranelift, `-Zself-profile`) | `references/cargo/build-speed.md` |
| Judging a 2x win on a function that is 1% of runtime | Confirm with an end-to-end measurement | `references/testing/benchmarking.md` |

## Interop & targets

| Mistake | Fix | Link |
|---|---|---|
| Panic unwinding across `extern "C"` | Catch panics at every exported entry point and return an error code | `references/language/ffi.md` |
| `unsafe` block without `// SAFETY:` or `unsafe fn` without `# Safety` | Document the exact invariant and caller obligations | `references/language/unsafe.md` |
| Non-`repr(C)` types in an FFI signature | `#[repr(C)]` or `#[repr(transparent)]` types and primitives only | `references/language/ffi.md` |
| Freeing C memory with `CString::from_raw`, or Rust memory with C `free` | Whoever allocates frees; export a `*_free` for Rust objects | `references/language/ffi.md` |
| Assuming `c_char` is signed | Its signedness depends on the target | `references/language/ffi.md` |
| Missing `unsafe extern` blocks in edition 2024 | Use `unsafe extern`; mark only truly safe items `safe` | `references/language/ffi.md` |
| Skipping Miri for a module containing `unsafe` | Run it in CI (nightly) | `references/language/unsafe.md` |
| `Instant`, threads, or blocking I/O on `wasm32-unknown-unknown` | Use host APIs through `web-sys`; Web Workers for parallelism | `references/interop/wasm.md` |
| `wasm32-wasi` target name | Removed in 1.84; use `wasm32-wasip1` | `references/interop/wasm.md` |
| `wasm-bindgen` CLI version differing from the crate in `Cargo.lock` | Install the matching CLI version | `references/interop/wasm.md` |
| Unpinned PyO3, napi-rs, or UniFFI | Pin exact versions; 0.x minors can break | `references/interop/python-node.md` |
| `HashMap`, `Mutex`, or `println!` in `#![no_std]` code | Stay in `core` (or add `alloc`); use fixed-capacity types | `references/interop/no-std-embedded.md` |

## Crates by domain

| Mistake | Fix | Link |
|---|---|---|
| Formatting values into SQL strings | Bind parameters; `AssertSqlSafe` only for allow-listed identifiers | `references/crates/database.md` |
| Transaction or pooled connection held across slow external calls | Scope them tightly; do external work outside | `references/crates/database.md` |
| `reqwest` client without timeouts | Set connect and request timeouts explicitly | `references/crates/web-http.md` |
| axum 0.7 path syntax `/:id` | `/{id}` and `/{*rest}`; the old forms panic at startup | `references/crates/web-http.md` |
| Body extractor (`Json`, `Form`) not the last handler argument | Move it last; cap bodies with `RequestBodyLimitLayer` | `references/crates/web-http.md` |
| Dropping the tracing `WorkerGuard` or never shutting down the provider | Hold the guard to exit; call `provider.shutdown()` | `references/crates/observability.md` |
| `serde` `flatten` or `untagged` as a general design | Use them only for extra-keys and envelope cases | `references/crates/serialization.md` |
| Integers above 2^53 sent as JSON numbers to JavaScript | Send ids as strings (`DisplayFromStr`) | `references/crates/serialization.md` |
| `bincode`, `serde_yaml`, or `serde_yml` in new code | `postcard` for binary; `yaml_serde` for YAML | `references/crates/serialization.md` |
| Storing local time without a zone, or an offset for future events | Store the IANA zone name; use `Timestamp` for instants | `references/crates/time-ids-text.md` |
| Compiling a `Regex` per call, or interpolating user text unescaped | Compile once; `regex::escape` user input | `references/crates/time-ids-text.md` |
| Comparing MACs or tokens with `==`, or hashing passwords with plain SHA-2 | `subtle` constant-time comparison; `argon2` | `references/crates/crypto-tls.md` |
| Disabling certificate verification "temporarily", or logging keys | Fix the trust store; never log key material | `references/crates/crypto-tls.md` |
| Relying on a process-wide default `rustls` provider | `builder_with_provider(..)` so the choice is visible in code | `references/crates/crypto-tls.md` |
| `lazy_static`, `once_cell`, or `cfg-if` in new code | `LazyLock`, `OnceLock`, `cfg_select!` | `references/crates/utilities.md` |

## Sources

- https://doc.rust-lang.org/book/
- https://doc.rust-lang.org/std/
- https://doc.rust-lang.org/cargo/
- https://doc.rust-lang.org/rustc/
- https://rust-lang.github.io/rust-clippy/master/index.html
- https://blog.rust-lang.org/releases/

Verified against Rust 1.100.1 on 2026-12-03.
