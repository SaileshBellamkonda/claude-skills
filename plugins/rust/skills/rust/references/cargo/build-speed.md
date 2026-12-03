# Faster Rust builds

Measure first, then change profiles, linker, caching, dependencies, and workflow in order of payoff.

Applies to: Cargo 1.85-1.100.1, rustup 1.29, edition 2024. Nightly-only options are marked as such.

## Contents

- Measure first
- Profile settings
- Linker
- Caching
- Dependencies and features
- Workflow
- Nightly-only options
- Performance notes

## Measure first

Default: pick the workflow you care about (editor `check`, `test` loop, CI) and time it before and after each change; a
setting that helps one workflow can hurt another.

| Question | Tool |
| --- | --- |
| Which crates dominate and where is parallelism lost? | `cargo build --timings` writes `target/cargo-timings/cargo-timing.html` (stable; verified on 1.100.1) |
| Which generic functions generate the most LLVM IR? | `cargo llvm-lines --lib` (cargo-llvm-lines 0.4.48; `cargo install --locked cargo-llvm-lines`) |
| Why was something rebuilt? | `CARGO_LOG=cargo::compiler::fingerprint=info cargo build` prints the stale/dirty reason (verified on 1.100.1); `-vv` shows build-script output |
| Which crates are duplicated? | `cargo tree -d` |
| Is the linker the bottleneck? | Timing shows a long final link step; try an alternative linker |
| Compiler-internal profile | `-Zself-profile` is nightly-only; do not make it part of a stable workflow |

`cargo check` skips code generation and is the right editor and pre-commit loop; `cargo build` only when a binary is
needed.

## Profile settings

Defaults are in `references/cargo/profiles.md`; the build-speed relevant ones:

| Setting | Effect |
| --- | --- |
| `[profile.dev] debug = "line-tables-only"` | Less debuginfo to generate and link; backtraces keep file and line. Needs a full rebuild to restore a rich debugger session |
| `[profile.dev.package."*"] debug = false` | No debuginfo for dependencies (official advice); pair with a `debugging` profile inheriting `dev` with `debug = true` |
| `[profile.dev.package."*"] opt-level = 2` | Optimized dependencies compiled once and cached: faster tests and runs, slower first build. Try `1` if first-build time matters more; at 2 or 3 generics are not shared across crates |
| `split-debuginfo` | Platform default (`unpacked` on macOS); Cargo and rustc defaults differ, so change it only with a measurement |
| `codegen-units` | 256 in dev (parallel, fast build) and 16 in release; `1` in release is the slowest build and the fastest code |
| `incremental` | On in dev, off in release; off by default in CI since 1.99; off makes `target/` smaller but rebuilds slower |
| `lto` | `"thin"` or `true` only in release or profiling profiles; never in dev |

Use `[profile.<name>] inherits = "..."` for opt-in variants rather than slowing the default `dev` loop.

## Linker

Linking happens once at the end and dominates incremental rebuilds of large binaries.

- x86_64 Linux (`x86_64-unknown-linux-gnu`) links with `rust-lld` by default since 1.90: no setup needed.
  Measure before adding mold or another linker.
- Other targets: install LLD, mold, or wild and configure per target in `.cargo/config.toml` (official example, needs
  GCC 12+ for the first form):

```toml
[target.'cfg(target_os = "linux")']
rustflags = ["-C", "link-arg=-fuse-ld=mold"]
# without GCC 12+: linker = "clang" plus rustflags = ["-C", "link-arg=-fuse-ld=/path/to/mold"]
```

- Trade-off: an alternative linker may not support every C or C++ dependency setup. Keep the flag out of the committed
  config when only some developers have the linker (use `$CARGO_HOME/config.toml`), or gate it in a script.
- v0 symbol mangling is the default since 1.97; old profilers and debuggers may fail to demangle (update them).

## Caching

| Layer | Setup |
| --- | --- |
| Local target dir | Default `target/`; `build.build-dir` (since 1.91) moves intermediates apart from final outputs. Cargo 1.100 changed the intermediate layout (per-unit `<profile>/build/<package>/<hash>/` directories); it is not a stable interface, so a cache key or script must not read paths inside it, and tools find outputs through `--message-format=json` |
| Compiler cache | sccache (0.20.1): `RUSTC_WRAPPER=sccache` or `build.rustc-wrapper = "sccache"`; `sccache --show-stats` reports hits |
| CI | `Swatinem/rust-cache` (`references/cargo/ci.md`) |
| Containers | cargo-chef dependency layer (`references/cargo/cross-compile-containers.md`) |
| Global registry cache | Cargo garbage-collects unused downloaded files automatically (since 1.88; `cache.auto-clean-frequency`, default one day; disabled offline) |

sccache does not cache incrementally compiled crates: with `CARGO_INCREMENTAL=1` it exits with an error, so run it with
incremental off (`CARGO_INCREMENTAL=0` or `build.incremental = false`; automatic in CI since 1.99) or set
`SCCACHE_ALLOW_INCREMENTAL=1`. It pays off for CI, many checkouts of one project, and clean builds; for one long-lived
checkout the normal incremental dev build is usually faster.

## Dependencies and features

The largest lever is building less.

| Action | How |
| --- | --- |
| Remove unused dependencies | `cargo::unused_dependencies` lint (since 1.100, `references/cargo/lints-config.md`; covers `[dependencies]` only); `cargo machete` (0.10.1, fast heuristic, stable), `cargo shear` (1.14.1, also `--fix`), `cargo udeps` (accurate, nightly-only) |
| Trim features | `default-features = false` plus a hand-picked list on heavy crates; inspect with `cargo tree -e features -i <crate>` |
| Dedupe versions | `cargo tree -d`, then align requirements or update; each duplicate is a full extra compile |
| Prefer fewer proc-macro and syn-heavy dependencies | Proc macros and build scripts compile in the host profile (unoptimized by default) but gate downstream crates until they finish |
| Split a slow crate | Move generic-heavy or macro-heavy code into its own crate so it recompiles only when it changes; keep compile-time-hot crates small |
| Avoid needless generics in hot paths of public APIs | Monomorphization is paid in the caller's crate; `dyn Trait` or non-generic inner functions cut IR (`cargo llvm-lines`) |
| Resolver 2/3 duplicate builds | If build dependencies and normal dependencies request different features, list the union in the dependency declaration so one copy builds |

`cargo-hakari` (0.9.39 on docs.rs) generates a `workspace-hack` crate that forces one feature set per dependency across a
workspace so building different members does not recompile shared dependencies. It adds a generated crate that every
member
depends on and a CI check; adopt it only after measuring repeated rebuilds across members, and prefer fixing the feature
declarations first.

## Workflow

- Use `cargo check`/`cargo clippy` in the editor; reserve `cargo build` for running.
- `cargo test`: each file in `tests/` is its own binary and link; a single `tests/it/main.rs` with modules links once
  (`references/cargo/manifest.md`). Edition 2024 rustdoc combines doctests into fewer binaries, which speeds doctest
  runs.
- `cargo nextest` (0.9.152) runs tests in parallel processes; it does not run doctests.
- Run only what changed: `cargo test -p <crate> <name>`, `cargo check -p <crate>`.
- Keep `target/` out of cloud-synced folders (Cargo marks it excluded from iCloud Drive sync on macOS since 1.96).
- Throwaway worktrees: `build.incremental = false` avoids one large incremental cache per worktree.
- `build.jobs` defaults to the logical CPU count; lower it on memory-constrained machines.

## Nightly-only options

`-Zthreads=N` (parallel front end, in `build.rustflags`), `codegen-backend = "cranelift"` for dev builds,
`[resolver] feature-unification = "workspace"`, `hint-mostly-unused`, `-Zself-profile`, `-Zbuild-std`. All require
`cargo +nightly` and an unstable flag; keep them out of committed stable configs.

## Performance notes

- Order of payoff for most projects: fewer dependencies and features, line-tables-only debuginfo, cached optimized
  dependencies, a faster linker where the default is slow, then a compiler cache for CI.
- Never trade correctness for speed in release builds: dev-only settings (`opt-level = 0`, high `codegen-units`) stay in
  `dev`.
- Re-measure after toolchain bumps; compiler and linker defaults have changed several times between 1.85 and 1.100.

## Sources

- https://doc.rust-lang.org/cargo/guide/build-performance.html
- https://doc.rust-lang.org/cargo/reference/timings.html
- https://doc.rust-lang.org/cargo/reference/profiles.html
- https://doc.rust-lang.org/cargo/reference/build-cache.html
- https://blog.rust-lang.org/2025/09/01/rust-lld-on-1.90.0-stable/
- https://github.com/mozilla/sccache
- https://docs.rs/cargo-hakari/latest/cargo_hakari/
- https://github.com/dtolnay/cargo-llvm-lines
- https://github.com/bnjbvr/cargo-machete
- https://github.com/Boshen/cargo-shear

Verified against Rust 1.100.1 on 2026-12-03.
