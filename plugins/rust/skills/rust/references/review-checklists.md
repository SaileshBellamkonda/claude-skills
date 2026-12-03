# Review checklists for the validate-and-fix loop

Walk the touched categories before declaring Rust work done: each item is one common miss with a pointer to the
reference that explains it.

Applies to: Rust 1.85-1.100.1, edition 2024 (notes for 2021). Project conventions win over every default here.

## Contents

- The loop
- General
- Ownership and API
- Errors
- Unsafe
- Async and concurrency
- Cargo
- Tests
- Docs
- Performance
- Security
- Sources

## The loop

1. Run the gate: `scripts/gate.sh` (fmt check, clippy with `-D warnings`, tests, `cargo doc` with warnings denied, and
   cargo-deny when installed). Use `--only` / `--skip` to focus; the script never rewrites sources.
2. Fix every failure at its cause (not by `#[allow]`), then re-run the failed step; repeat until all steps pass.
3. Identify the categories the change touched and walk each checklist below, fixing what applies.
4. Re-run the full gate after the last fix. Done only when it is green and no checklist item is knowingly open.

Report what was skipped (a deny step without cargo-deny, a live suite without Docker) rather than implying it passed.
Gate steps and their commands: `references/cargo/ci.md`.

## General

- Gate green on the pinned toolchain, `--locked` when a lockfile exists (references/cargo/ci.md)
- MSRV respected: nothing newer than `rust-version` (references/versions/feature-matrix.md)
- No unstable features on stable: no `#![feature]`, no `-Z` flags (references/versions/feature-matrix.md)
- No new dependency without a need std cannot meet; none unmaintained (references/cargo/dependencies-features.md)
- Smallest coherent diff: no unrelated reformatting, renames or drive-by refactors
- No leftover `dbg!`, `todo!`, debug prints, dead code or stray `#[allow]` (references/testing/clippy-lint-policy.md)
- Formatted by `cargo fmt`, stable `rustfmt.toml` options only (references/testing/rustfmt.md)

## Ownership and API

- No needless `.clone()` / `.to_owned()` to appease the borrow checker (references/language/ownership-borrowing.md)
- Parameters take `&str` / `&[T]` / `&Path`, not `&String` / `&Vec<T>` / `&PathBuf` (references/std/strings-text.md)
- `#[must_use]` on pure fns and builders where ignoring the value is a bug (references/design/api-guidelines.md)
- Public API unchanged, or the break intended and versioned (references/cargo/publishing-semver.md)
- `pub(crate)` by default; no dependency types leaked in public signatures (references/language/modules-visibility.md)
- Public types derive the expected traits (`Debug`, `Clone`, `PartialEq`) (references/design/api-guidelines.md)
- Lifetimes elided where possible; no `'static` added only to silence an error (references/language/lifetimes.md)
- Iterator chains over index loops; `?` over nested `match` (references/design/idioms-patterns.md)

## Errors

- No `unwrap()` / `expect()` / panicking index on external input in libraries (references/language/error-handling.md)
- Errors keep context and source; no `map_err(|_| ..)` dropping the cause (references/crates/errors.md)
- Libraries return a typed error enum; binaries may use an opaque error (references/crates/errors.md)
- No panic in `Drop`; no fallible work in `Drop` without a logged fallback (references/language/error-handling.md)
- No `process::exit` or `panic!` in library code; `Result` flows up to `main` (references/language/error-handling.md)
- Messages say what failed, lowercase, no trailing period, no secrets (references/design/api-guidelines.md)
- Every fallible `pub fn` has a one-line `# Errors` section (references/testing/doctests-rustdoc.md)

## Unsafe

- Every `unsafe {}` has a `// SAFETY:` comment naming the invariant and why it holds (references/language/unsafe.md)
- Every `unsafe fn` / `unsafe trait` has `# Safety`; each `unsafe impl` a `// SAFETY:` (references/language/unsafe.md)
- `unsafe_code` stays `deny` workspace-wide; the allow is local to one module (references/testing/clippy-lint-policy.md)
- Provenance, alignment, initialization and aliasing rules hold (audit checklist in references/language/unsafe.md)
- The unsafe code runs under Miri in CI, FFI paths under a sanitizer (references/testing/fuzzing-miri-sanitizers.md)
- FFI: `#[repr(C)]`, pointer ownership documented, no unwinding across `extern "C"` (references/language/ffi.md)

## Async and concurrency

- No blocking call on an executor thread; use `spawn_blocking` or an async API (references/async/tokio.md)
- No `std::sync` guard held across `.await`; consistent lock order (references/async/threads-sync.md)
- Cancel safety considered at every `.await` inside `select!` or a timeout (references/async/cancellation-shutdown.md)
- Channels bounded unless unbounded growth is proven impossible; send errors handled (references/async/channels.md)
- Spawned tasks owned: `JoinHandle` awaited or tracked, joined at shutdown (references/async/cancellation-shutdown.md)
- `Send`/`Sync` bounds deliberate; non-`SeqCst` atomic orderings commented (references/async/atomics.md)
- Custom concurrency primitives have a loom model (references/testing/fuzzing-miri-sanitizers.md)

## Cargo

- Versions pinned per project policy; members inherit with `workspace = true` (references/cargo/workspaces.md)
- Features are additive: enabling one never removes API (references/cargo/dependencies-features.md)
- `Cargo.lock` committed for binaries; CI passes `--locked` (references/cargo/ci.md)
- `cargo deny check` green; each `ignore` has a reason (references/cargo/supply-chain-security.md)
- `rust-version`, `edition`, `license` inherited from `[workspace.package]` (references/cargo/manifest.md)
- `[patch]` and non-inherited dependencies carry a comment saying why (references/cargo/manifest.md)
- A new member is listed in an explicit `members` array and has `[lints] workspace = true`
  (references/cargo/workspaces.md)
- Sibling crates come through a root `[workspace.dependencies]` `path` entry, not a bare relative `path`
  (references/cargo/workspaces.md)
- No unused dependency left after a refactor: `cargo::unused_dependencies` on 1.100+, else cargo-machete
  (references/cargo/lints-config.md, references/cargo/subcommands-tools.md)
- New dependency versions pass the cooldown where one is set (references/cargo/supply-chain-security.md)
- Release profile settings unchanged unless asked (references/cargo/profiles.md)

## Tests

- New logic has a test written first; a bug fix has a regression test (references/testing/unit-integration.md)
- Integration test where a public contract, database or pluggable-backend boundary is crossed (references/testing/unit-integration.md)
- No dependence on wall-clock time, randomness, map order or env vars (references/testing/integration-environments.md)
- No `set_var`; no `--test-threads` override hiding shared state (references/testing/integration-environments.md)
- Failure paths asserted precisely; `should_panic`/`ignore` carry a message (references/testing/unit-integration.md)
- Containers and temp files per test or process, cleaned up, no fixed names (references/testing/integration-environments.md)
- Parsers of untrusted input have a fuzz target or property test (references/testing/property-snapshot-mocking.md)
- Snapshot diffs reviewed line by line, never blindly accepted (references/testing/property-snapshot-mocking.md)

## Docs

- Doc comments within budget: one line default, no signature restating (references/testing/doctests-rustdoc.md)
- `# Errors` / `# Panics` / `# Safety` sections present where they apply (references/testing/doctests-rustdoc.md)
- Doctest fences chosen deliberately (`no_run`, `compile_fail`, `text`) (references/testing/doctests-rustdoc.md)
- `RUSTDOCFLAGS="-D warnings" cargo doc --no-deps` clean: links resolve (references/testing/doctests-rustdoc.md)
- `#[deprecated]` carries `since` and a `note` naming the replacement (references/testing/doctests-rustdoc.md)
- No design rationale in comments that belongs in a design doc or commit message
- A `pub` item with no `///`, and no doc citing a design record, ticket or plan file instead of stating the rule
- A doc-only edit that narrows or changes a documented contract (`# Errors` list, safety invariant) reviewed as an
  API change, not as a doc tweak (references/testing/doctests-rustdoc.md)

## Performance

- No allocation, `clone` or `format!` in a hot loop that can be hoisted (references/performance/optimization.md)
- `Vec::with_capacity` / `reserve` when the size is known (references/std/collections.md)
- Every performance claim measured on a release build with a stated method (references/performance/profiling.md)
- Benchmarks `black_box` inputs and keep setup out of the timed region (references/testing/benchmarking.md)
- No heavy new dependency or macro-heavy generics that slow every build (references/cargo/build-speed.md)

## Security

- No secrets or personal data in logs, errors, `Debug` output or panics (references/crates/observability.md)
- External input validated at the boundary: length, range, encoding, paths (references/std/io-fs-process-env.md)
- No string-built SQL, shell commands or paths from untrusted input (references/crates/database.md)
- Untrusted sizes use checked/saturating arithmetic; no unchecked `as` narrowing (references/std/numerics.md)
- TLS and crypto use maintained, patched crates with verification on (references/cargo/supply-chain-security.md)
- New dependencies and build scripts reviewed; advisories clean (references/cargo/supply-chain-security.md)

## Sources

- https://doc.rust-lang.org/cargo/commands/cargo-test.html
- https://rust-lang.github.io/rust-clippy/master/index.html
- https://doc.rust-lang.org/rustdoc/lints.html
- https://doc.rust-lang.org/nomicon/
- https://rust-lang.github.io/api-guidelines/checklist.html
- https://rustsec.org/

Verified against Rust 1.100.1 on 2026-12-03.
