# Error handling

`Result`/`Option` idioms, `?` conversions, error type design for libraries and binaries, panics policy, and exit codes.

Applies to: Rust 1.85-1.100.1, edition 2024 (notes for 2021).

## Contents

- Defaults
- Combinators and `?`
- Library error types
- Infallible results
- Application errors
- Source chains
- Panics policy
- `#[must_use]`
- `main`, `ExitCode`, `Termination`
- Errors in async code
- Performance notes

## Defaults

- Libraries: one public error `enum` per crate or module boundary, implementing `Display` + `core::error::Error`
  (hand-written or `thiserror`), `#[non_exhaustive]`, with `source()` wired. Project conventions win.
- Binaries: `anyhow::Result` (or `Box<dyn Error + Send + Sync>`) at the top, adding context at each layer.
- Propagate with `?`; convert with `From` impls, not `map_err` at every call site.
- Never `unwrap()` in library code paths. `expect("why this cannot fail")` only for true invariants.
- Error messages: lowercase, no trailing period, describe what failed (`"failed to read config"`), and do not repeat
  the source's message (it is printed via the chain).
- Crate choice details: `references/crates/errors.md`.

## Combinators and `?`

| Need | Use |
|---|---|
| Option -> Result | `opt.ok_or(Err)` / `ok_or_else(\|\| ..)` |
| Result -> Option | `res.ok()` / `res.err()` |
| Transform success / error | `map`, `map_err` |
| Chain fallible steps | `and_then`; or `?` in sequence |
| Default on failure | `unwrap_or`, `unwrap_or_else`, `unwrap_or_default` |
| Side effect on error | `inspect_err` (1.76) |
| Flatten `Result<Result<T, E>, E>` | `flatten()` (since 1.89); before: `and_then(\|r\| r)` |
| Bool to Result | `cond.then_some(v).ok_or(e)`; `cond.ok_or(e)` (since 1.98) |
| Collect many results | `iter.collect::<Result<Vec<_>, _>>()` (stops at first error) |

`?` on `Result<T, E>` in a function returning `Result<U, F>` calls `From::from(e)` to convert `E` into `F`. `?` on
`Option` works in functions returning `Option`. Mixing them needs `ok_or` / `.ok()`.

## Library error types

Hand-written (no dependencies; `core::error::Error` since 1.81 also works in `no_std`):

```rust
use std::fmt;

#[derive(Debug)]
#[non_exhaustive]
pub enum ConfigError {
    Io(std::io::Error),
    Parse { line: usize, msg: String },
    Missing(&'static str),
}

impl fmt::Display for ConfigError {
    fn fmt(&self, f: &mut fmt::Formatter<'_>) -> fmt::Result {
        match self {
            ConfigError::Io(_) => f.write_str("failed to read config"),
            ConfigError::Parse { line, msg } => write!(f, "invalid config at line {line}: {msg}"),
            ConfigError::Missing(key) => write!(f, "missing required key `{key}`"),
        }
    }
}

impl std::error::Error for ConfigError {
    fn source(&self) -> Option<&(dyn std::error::Error + 'static)> {
        match self {
            ConfigError::Io(e) => Some(e),
            _ => None,
        }
    }
}

impl From<std::io::Error> for ConfigError {
    fn from(e: std::io::Error) -> Self {
        ConfigError::Io(e)
    }
}

pub fn load(path: &str) -> Result<String, ConfigError> {
    let text = std::fs::read_to_string(path)?; // io::Error -> ConfigError via From
    if text.is_empty() {
        return Err(ConfigError::Missing("name"));
    }
    Ok(text)
}
```

The same with `thiserror` 2.x (fenced `ignore` only because it needs the dependency; checked against 2.0.21):

```rust,ignore
#[derive(Debug, thiserror::Error)]
#[non_exhaustive]
pub enum ConfigError {
    #[error("failed to read config")]
    Io(#[from] std::io::Error),
    #[error("invalid config at line {line}: {msg}")]
    Parse { line: usize, msg: String },
    #[error("missing required key `{0}`")]
    Missing(&'static str),
}
```

Design rules: keep variants meaningful to callers (they match on them); box large payloads to keep `Result` small;
do not expose third-party error types in a stable public API unless you re-export that dependency deliberately.

## Infallible results

Conversions that cannot fail (`u32::try_from(8u8)`) have `Error = Infallible`; since 1.100 `Infallible` is an alias of
the never type `!`. Keep `impl From<Infallible> for MyError` (body `match x {}`) so `?` accepts them. A trait whose
error never occurs declares `type Error = !;` (before 1.100: `Infallible`), and callers destructure `let Ok(v) = r;`.

```rust
use std::convert::Infallible;

#[derive(Debug)]
pub struct MyErr;

impl From<Infallible> for MyErr {
    fn from(never: Infallible) -> Self {
        match never {}
    }
}

pub fn widen(x: u8) -> Result<u32, MyErr> {
    let wide = u32::try_from(x)?; // Error = Infallible
    Ok(wide)
}

pub fn zeros() -> Result<u8, !> {
    Ok(0) // since 1.100; earlier: Result<u8, Infallible>
}
```

## Application errors

```rust,ignore
use anyhow::{Context, Result};

fn run(path: &str) -> Result<()> {
    let text = std::fs::read_to_string(path)
        .with_context(|| format!("failed to read {path}"))?;
    let n: u32 = text.trim().parse().context("config is not a number")?;
    anyhow::ensure!(n > 0, "count must be positive");
    Ok(())
}
```

Std-only equivalent: `Box<dyn std::error::Error + Send + Sync>`. `?` converts any `E: Error + Send + Sync` into it,
and string literals convert via `.into()`.

```rust
pub type BoxError = Box<dyn std::error::Error + Send + Sync + 'static>;

pub fn parse_count(s: &str) -> Result<u32, BoxError> {
    let n: u32 = s.trim().parse()?;
    if n == 0 {
        return Err("count must be positive".into());
    }
    Ok(n)
}
```

## Source chains

Print the whole chain at the top level; each layer's `Display` shows only its own message.

```rust
pub fn report(err: &dyn std::error::Error) -> String {
    let mut out = err.to_string();
    let mut cur = err.source();
    while let Some(e) = cur {
        out.push_str(": ");
        out.push_str(&e.to_string());
        cur = e.source();
    }
    out
}
```

`anyhow` prints the chain with `{:#}` (single line) or `{:?}` (multi-line with backtrace when enabled).

## Panics policy

| Situation | Default |
|---|---|
| Recoverable failure (I/O, parse, user input, network) | return `Err` |
| Broken internal invariant (a bug) | `panic!` / `expect("invariant: ..")` / `unreachable!("..")` |
| Index known in bounds by construction | indexing is fine; otherwise `get()` |
| Tests, examples, prototypes | `unwrap()` acceptable |
| Library public fn that can panic | document under `# Panics` |
| FFI boundary | never unwind into C: `catch_unwind` or `extern "C"` (aborts on panic since 1.81) |

`panic = "abort"` in a release profile removes unwinding; `catch_unwind` then cannot catch anything.

## `#[must_use]`

`Result` is already `#[must_use]`. Add `#[must_use]` to functions whose return value is the whole point (pure
constructors, builders, `fn is_*`), and to guard types whose drop has an effect. Discard deliberately with
`let _ = expr;` (drops immediately) and a comment saying why.

## `main`, `ExitCode`, `Termination`

```rust
use std::process::ExitCode;

fn main() -> ExitCode {
    match std::env::args().nth(1).as_deref() {
        Some("--help") => {
            println!("usage: tool [--help]");
            ExitCode::SUCCESS
        }
        Some(other) => {
            eprintln!("error: unknown argument `{other}`");
            ExitCode::from(2)
        }
        None => ExitCode::SUCCESS,
    }
}
```

`fn main() -> Result<(), E>` with `E: Debug` prints `Error: {e:?}` and exits with 1; prefer `ExitCode` (1.61) or a
custom `Termination` impl when the message format or exit status matters. `std::process::exit` skips destructors.

## Errors in async code

- `?` works identically in `async fn`. Errors crossing `tokio::spawn` must be `Send + 'static`: use
  `Box<dyn Error + Send + Sync>` or `anyhow::Error`, never `Rc` inside errors.
- A `JoinHandle` yields `Result<T, JoinError>`; a task's own `Result` arrives nested. Handle both layers.
- Do not hold a non-`Send` guard (for example `std::sync::MutexGuard`) across `.await` while building an error.

## Performance notes

- `Result<T, E>` is as large as the larger of `T` and `E` plus a tag; box rare, large error payloads
  (`clippy::result_large_err`).
- Building error strings eagerly costs allocations on the happy path; use `ok_or_else` / `with_context` closures.
- Panics are cheap until thrown; unwinding is slow. Do not use panics for control flow.

## Sources

- https://doc.rust-lang.org/std/result/index.html
- https://doc.rust-lang.org/std/error/trait.Error.html
- https://doc.rust-lang.org/core/error/trait.Error.html
- https://doc.rust-lang.org/std/process/struct.ExitCode.html
- https://doc.rust-lang.org/std/process/trait.Termination.html
- https://doc.rust-lang.org/book/ch09-00-error-handling.html
- https://docs.rs/thiserror/2.0.21/thiserror/
- https://docs.rs/anyhow/latest/anyhow/

Verified against Rust 1.100.1 on 2026-12-03.
