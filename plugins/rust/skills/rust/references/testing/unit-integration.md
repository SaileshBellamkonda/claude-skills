# Unit and integration tests

Write the failing test first, keep unit tests beside the code, put contract-crossing tests in `tests/`, run them with
`cargo test` (nextest for big suites).

Applies to: Rust 1.85-1.100.1, edition 2024. Tools (per their docs): cargo-nextest 0.9.152, cargo-llvm-cov 0.9.2.

## Contents

- Defaults
- TDD loop
- Unit tests
- Tests that return `Result`, panic, or are ignored
- Integration tests
- Binary crates: `CARGO_BIN_EXE_<name>`
- Running tests
- cargo-nextest
- Coverage with cargo-llvm-cov
- Assertions
- What to integration-test
- Performance notes
- Sources

## Defaults

Default: project conventions win; absent any, apply this table.

| Situation | Default |
| --- | --- |
| New logic or bug fix | Failing test first, then the smallest code that passes, then refactor |
| Private helper or pure function | Unit test in `#[cfg(test)] mod tests` with `use super::*;` |
| A crate's public contract, a DB, a pluggable-backend (trait) boundary | Integration test in `tests/` |
| Tests share process-local state | Fix the sharing (inject state); never paper over it with `--test-threads=1` |
| Suite is slow or flaky under shared state | Try cargo-nextest (process per test) before touching thread counts |

## TDD loop

1. Write one test that names the behaviour and fails for the right reason (run it, read the failure).
2. Write the smallest code that passes it.
3. Refactor with the suite green; add the next test.

A `todo!()` stub makes step 1 fail by panic, not by a compile error. Run only the test at hand:
`cargo test -p my-crate parses_a_pair`. A bug fix starts with a test that reproduces the bug. Name tests for behaviour
and condition (`rejects_an_empty_key`), not `test1`; no `test_` prefix; one reason to fail per test.

## Unit tests

Default: a `#[cfg(test)] mod tests` at the bottom of the file, `use super::*;` to reach private items.

```rust
/// Splits `name=value` on the first `=`.
///
/// # Errors
///
/// Returns a [`ParseError`] when the `=` or the key is missing.
pub fn parse_pair(s: &str) -> Result<(&str, &str), ParseError> {
    let (key, value) = s.split_once('=').ok_or(ParseError::MissingSeparator)?;
    if key.is_empty() {
        return Err(ParseError::EmptyKey);
    }
    Ok((key, value))
}

/// Why [`parse_pair`] failed.
#[derive(Debug, PartialEq, Eq)]
pub enum ParseError {
    /// No `=` in the input.
    MissingSeparator,
    /// Nothing before the `=`.
    EmptyKey,
}

#[cfg(test)]
mod tests {
    use super::*;

    #[test]
    fn splits_on_the_first_equals() {
        assert_eq!(parse_pair("a=b=c"), Ok(("a", "b=c")));
    }

    #[test]
    fn rejects_a_missing_separator() {
        assert_eq!(parse_pair("abc"), Err(ParseError::MissingSeparator));
    }

    #[test]
    fn rejects_an_empty_key() {
        assert_eq!(parse_pair("=v"), Err(ParseError::EmptyKey));
    }
}
```

- `#[test]` on anything but a function is a hard error (since 1.93); gate helpers with `#[cfg(test)]` instead.
- Test code may `unwrap()`/`expect()`; production code under a lint policy may not
  (`references/testing/clippy-lint-policy.md`).
- Doctests are tests too: `cargo test` runs them for library targets (see `references/testing/doctests-rustdoc.md`).

## Tests that return `Result`, panic, or are ignored

```rust
#[cfg(test)]
mod tests {
    use std::error::Error;

    // `?` in a test: an `Err` fails the test and prints its Debug form.
    #[test]
    fn parses_a_number() -> Result<(), Box<dyn Error>> {
        let n: u32 = "42".parse()?;
        assert_eq!(n, 42);
        Ok(())
    }

    // Pin the message: a bare #[should_panic] passes on ANY panic, including a typo.
    #[test]
    #[should_panic(expected = "attempt to divide by zero")]
    fn plain_division_panics() {
        let zero = std::hint::black_box(0_u32);
        let _ = 1 / zero;
    }

    #[test]
    #[ignore = "needs a Docker daemon; run with --ignored"]
    fn needs_a_daemon() {}
}
```

| Attribute | Rule |
| --- | --- |
| `#[should_panic(expected = "...")]` | Always give `expected`; prefer a returned `Err` over a panic for expected failures |
| `#[ignore = "reason"]` | Always give a reason; run with `cargo test -- --ignored` (only these) or `--include-ignored` (all) |
| `fn t() -> Result<(), E>` | `E: Debug`; cannot combine with `#[should_panic]` |
| `#[cfg(test)]` | On test-only helpers and modules so they never ship |

## Integration tests

Default: each file directly under `tests/` is its own crate and links against the library's public API only.

Layout: `tests/api.rs` and `tests/cli.rs` are two test binaries; shared helpers live in `tests/common/mod.rs`
(`mod.rs`, so cargo does not build it as a test binary).

Start from `assets/templates/integration-test.rs.template` (a `tests/api.rs` with `mod common;` and public-API tests).

- Dependencies for tests go in `[dev-dependencies]`, added to the root catalog first when the workspace has one.
- Every `tests/*.rs` file is a separate binary with its own link step. For many small files, use one binary:
  `tests/it/main.rs` with `mod a; mod b;` (cargo treats a `tests/<dir>/main.rs` as one target).
- A crate with only `src/main.rs` cannot be imported by `tests/`: move logic to `lib.rs`, keep `main.rs` thin.

## Binary crates: `CARGO_BIN_EXE_<name>`

Cargo builds the crate's binaries before an integration test, and exposes each one's path as
`CARGO_BIN_EXE_<name>` (the `[[bin]]` name, with `-` kept as written). Use `env!` (compile time) by default.

```rust,ignore
// tests/cli.rs
use std::process::Command;

#[test]
fn prints_hello() {
    let out = Command::new(env!("CARGO_BIN_EXE_mytool")).output().unwrap();
    assert_eq!(String::from_utf8_lossy(&out.stdout).trim(), "hello");
}
```

Since 1.94 the variable is also set in the test process's runtime environment
(`std::env::var("CARGO_BIN_EXE_mytool")`), which helps harnesses that locate binaries dynamically; it is set for
integration tests and benchmarks only.

## Running tests

| Command | Effect |
| --- | --- |
| `cargo test` | Unit, integration and doc tests of the selected package |
| `cargo test --workspace --locked` | Whole workspace, refusing a lockfile rewrite (CI default) |
| `cargo test -p my-crate substring` | Tests whose path contains `substring` |
| `cargo test -- --exact path::to::test` | Exact name only |
| `cargo test -- --skip slow_` | Skip by substring |
| `cargo test --lib` / `--doc` / `--test api` / `--bins` | Select a target kind or file |
| `cargo test -- --no-capture` | Stream stdout/stderr live (since 1.88; the older `--nocapture` spelling is deprecated but still accepted); `-- --show-output` prints captured output of passing tests |
| `cargo test --no-fail-fast` | Run every test binary even after one fails |
| `cargo test -- --ignored` / `--include-ignored` / `--list` | Ignored only / all / print names |

Threads: default parallelism is correct. Default: never pass `--test-threads=1` or set `RUST_TEST_THREADS` to hide
shared mutable state; give each test its own temp dir, port, database or container (see
`references/testing/integration-environments.md`). A serial section for a genuinely process-wide resource is a scoped
lock around that resource, not a global setting.
Since 1.100 the test harness accepts `--test-threads` and `--color` more than once and the later value wins, so a
wrapper script can append an override (verified: 1.99.1 fails with "Option 'test-threads' given more than once").

## cargo-nextest

Use it when a suite is large, needs retries/timeouts/JUnit output, or tests must not share process state: it runs
each test in its own process.

```text
cargo install --locked cargo-nextest          # or: cargo binstall cargo-nextest
cargo nextest run --workspace --locked
cargo nextest run --profile ci --no-fail-fast  # profile defined in .config/nextest.toml
cargo test --workspace --doc --locked          # nextest does NOT run doctests: always add this step
```

A process per test multiplies per-process fixture cost (a container per test, not per binary): measure before
migrating container-heavy suites. Flags: `-P/--profile`, `--retries <N>`, `-E/--filterset <EXPR>`.

## Coverage with cargo-llvm-cov

```text
rustup component add llvm-tools-preview
cargo install --locked cargo-llvm-cov
cargo llvm-cov --workspace --lcov --output-path lcov.info   # CI artifact
cargo llvm-cov nextest --workspace                           # with nextest
cargo llvm-cov --workspace --fail-under-lines 80             # gate (threshold is a project choice)
```

Doctest coverage (`--doctests`) is unstable (nightly). Coverage maps untested branches; it is not a target to chase.

## Assertions

| Need | Use |
| --- | --- |
| Equality with a diff | `assert_eq!(actual, expected)` (types need `Debug + PartialEq`) |
| Pattern or enum variant | `assert!(matches!(v, E::A { .. }))`; since 1.96 `use std::assert_matches;` then `assert_matches!(v, E::A(n) if n > 0)` |
| Context on failure | Trailing format args: `assert!(ok, "state was {state:?}")` |

`assert_matches!` is not in the prelude and needs the import; below 1.96 use `matches!`. A shared assertion helper
that takes `#[track_caller]` reports the caller's line, not the helper's.

## What to integration-test

- A public API or a contract another crate relies on: exercise it only through `pub` items.
- Database behaviour (queries, constraints, access policies, migrations): a real database in a per-process container, not a mock.
- A pluggable-backend (trait) boundary: run the same contract tests against each implementation.
- A spawned binary, CLI or server: boot it, drive it over its real interface.
- Time, randomness, environment variables: inject them so the test is deterministic.

Unit tests cover branches; integration tests cover wiring. Do not duplicate every unit test at the integration level.

## Performance notes

- Each `tests/*.rs` file adds a link step; merge small files into `tests/it/main.rs` to cut build time.
- `cargo test --no-run` in CI first, then run: separates compile time from test time.

## Sources

- https://doc.rust-lang.org/book/ch11-00-testing.html
- https://doc.rust-lang.org/cargo/commands/cargo-test.html
- https://doc.rust-lang.org/std/macro.assert_matches.html
- https://doc.rust-lang.org/releases.html
- https://nexte.st/docs/running/
- https://github.com/taiki-e/cargo-llvm-cov

Verified against Rust 1.100.1 on 2026-12-03.
