# Error-handling crates

thiserror, anyhow, eyre/color-eyre, snafu, and miette: which to use where, plus the design rules behind them.

Applies to: Rust 1.85-1.100.1, edition 2024; crate versions as of 2026-12.

## Contents

- Decision table
- Error design rules
- thiserror (libraries)
- anyhow (applications)
- eyre and color-eyre
- snafu
- miette (diagnostics)
- Pitfalls
- Recent breaking changes
- Performance notes
- Sources

Language-level idioms (`?`, `From`, `Termination`, panics policy) live in `references/language/error-handling.md`.

## Decision table

Default: `thiserror` in libraries and internal modules, `anyhow` in binaries and tests. Project conventions win.

| Crate | Version (2026-12) | MSRV | Use for |
|---|---|---|---|
| thiserror | 2.0.21 | 1.77 | typed error enums in libraries; derive `Display`/`Error`/`From` |
| anyhow | 1.0.105 | 1.68 | one opaque `anyhow::Error` at application level; context chain |
| eyre | 0.6.14 | 1.65 | anyhow-like with swappable report handlers |
| color-eyre | 0.6.5 | 1.65 | eyre + colored reports, spans, backtraces for CLIs |
| snafu | 0.9.2 | 1.65 | context selectors; one error type with many call-site contexts |
| miette | 7.6.0 | 1.70 | user-facing diagnostics: source snippets, labels, help |

Pick one family per binary. Mixing `anyhow` and `eyre` in one app only adds conversions. Require `anyhow >= 1.0.103`
(earlier versions have an unsound `downcast_mut` after `.context()`, RUSTSEC-2026-0190).

## Error design rules

- One public error enum per module or crate boundary; variants say what failed, not where in the code.
- No stringly errors across API boundaries (`Err("bad".to_string())`, `Box<dyn Error>` in a library's public signature).
- Preserve the cause: `#[source]` or `#[from]`, never flatten it into the message. Display shows this layer only; the
  chain (`source()`) carries the rest.
- Either handle an error, or return it; never log and return (the caller logs again and you get duplicates).
- Errors are values at the boundary: libraries return them, only `main` (or a top-level handler) prints and exits.
- Public enums are `#[non_exhaustive]` so adding a variant is not a breaking change; expose a stable `kind()` or
  predicate methods rather than leaking third-party error types as variants' public fields.
- Messages: lowercase, no trailing period, no repeated source text.

## thiserror (libraries)

```rust
use std::num::ParseIntError;
use std::path::PathBuf;

use anyhow::{bail, ensure, Context, Result};
use thiserror::Error;

/// Library boundary: one enum, sources preserved, room to grow.
#[derive(Debug, Error)]
#[non_exhaustive]
pub enum ConfigError {
    #[error("failed to read {path}")]
    Read { path: PathBuf, #[source] source: std::io::Error },
    #[error("invalid port")]
    Port(#[from] ParseIntError),
    #[error("port {0} is reserved")]
    Reserved(u16),
    #[error(transparent)]
    Other(Box<dyn std::error::Error + Send + Sync>),
}

pub fn load_port(path: &str) -> Result<u16, ConfigError> {
    let text = std::fs::read_to_string(path)
        .map_err(|source| ConfigError::Read { path: path.into(), source })?;
    let port: u16 = text.trim().parse()?;
    if port < 1024 {
        return Err(ConfigError::Reserved(port));
    }
    Ok(port)
}

// Binary side: anyhow adds context per layer; `{:#}` prints the whole chain.
fn run(path: &str) -> Result<()> {
    ensure!(!path.is_empty(), "path must not be empty");
    let port = load_port(path).with_context(|| format!("loading config from {path}"))?;
    if port == 9999 {
        bail!("port {port} is blocked");
    }
    Ok(())
}

fn main() {
    if let Err(err) = run("/nonexistent/port.txt") {
        eprintln!("error: {err:#}");
        if let Some(ConfigError::Read { .. }) = err.downcast_ref::<ConfigError>() {
            eprintln!("(io failure)");
        }
        std::process::exit(1);
    }
}
```

Attribute rules: `#[error("..")]` is the `Display` format (fields as `{name}` / `{0}`, `{0:?}` for Debug); `#[from]`
implies `#[source]` and generates `From<T>` (only one `#[from]` per source type, and the variant may carry no other
fields except an optional backtrace); `#[error(transparent)]` forwards both `Display` and `source()` to the inner
error. A field named `source` (or marked `#[source]`) is the `Error::source`. thiserror 2 requires the crate as a
direct dependency of the crate using the derive, and does not accept `{r#type}` in format strings (write `{type}`).

## anyhow (applications)

`anyhow::Result<T>` in `main` and glue code; add context at each layer with `.context(..)` (static) or
`.with_context(|| ..)` (lazy, formats only on error); `bail!` returns an error, `ensure!` is a checked `bail!`;
`anyhow!(..)` builds one. Inspect with `err.downcast_ref::<T>()` / `is::<T>()` / `root_cause()`. Print `{err:#}` for a
one-line chain, `{err:?}` for the multi-line report with causes (and a backtrace when `RUST_BACKTRACE` is set).

Do not return `anyhow::Error` from a library's public API: callers cannot match on it. Do not downcast to branch on
control flow in application code; use a typed error at that seam instead.

## eyre and color-eyre

`eyre::Result` / `WrapErr` mirror anyhow's `Result` / `Context`; the difference is a pluggable report handler.
`color_eyre::install()?` (call once, first in `main`) gives colored reports with span traces and suggestions. Default:
`anyhow` unless you want `color-eyre` output. `color-eyre` now lives in the `eyre-rs/eyre` repository.

```rust
use color_eyre::eyre::{eyre, Result, WrapErr};

fn main() -> Result<()> {
    color_eyre::install()?;
    let n: u32 = "12".parse().wrap_err("parsing n")?;
    if n > 100 {
        return Err(eyre!("n too large: {n}"));
    }
    println!("{n}");
    Ok(())
}
```

## snafu

Pick `snafu` when one enum collects many failure sites of the same source type: each variant gets a generated context
selector (`OpenSnafu`) that attaches fields at the call site via `.context(..)`. Variants with a `source` field are the
causes. `Whatever` plus `whatever!`/`.whatever_context(..)` gives anyhow-style ergonomics inside the same crate.

```rust
use snafu::{ResultExt, Snafu};

#[derive(Debug, Snafu)]
enum Error {
    #[snafu(display("cannot open {path}"))]
    Open { path: String, source: std::io::Error },
    #[snafu(display("bad number in {path}"))]
    Number { path: String, source: std::num::ParseIntError },
}

fn read_n(path: &str) -> Result<u32, Error> {
    let text = std::fs::read_to_string(path).context(OpenSnafu { path })?;
    text.trim().parse().context(NumberSnafu { path })
}

fn main() {
    println!("{}", read_n("/nonexistent").unwrap_err());
}
```

## miette (diagnostics)

Use `miette` for tools that show users where their input went wrong (compilers, linters, config checkers): derive
`Diagnostic` next to `thiserror::Error`, attach `#[source_code]` and `#[label]` spans, and return `miette::Result` from
`main`. Enable the `fancy` feature only in the binary crate (it pulls in terminal-rendering dependencies); libraries
depend on `miette` without it.

```rust
use miette::{Diagnostic, NamedSource, Result, SourceSpan};
use thiserror::Error;

#[derive(Debug, Error, Diagnostic)]
#[error("unexpected token")]
#[diagnostic(code(parse::token), help("remove the stray character"))]
struct ParseError {
    #[source_code]
    src: NamedSource<String>,
    #[label("here")]
    span: SourceSpan,
}

fn parse(input: &str) -> Result<()> {
    Err(ParseError { src: NamedSource::new("input.txt", input.to_owned()), span: (4, 1).into() })?
}

fn main() -> Result<()> {
    let _ = parse("abc;def");
    Ok(())
}
```

## Pitfalls

- `#[from]` on a broad type (`io::Error`) erases which operation failed; prefer a struct variant with `#[source]` plus
  context (path, key) via `map_err` or snafu selectors.
- A `From` impl for a generic source (`Box<dyn Error>` with `#[from]`) conflicts with other `#[from]` variants and
  hides types; use `#[error(transparent)]` on an opaque `Other`/`Internal` variant.
- `anyhow::Error` does not implement `std::error::Error`; it cannot be a `#[source]` field, but `.into()` to `Box<dyn
  Error + Send + Sync>` works.
- `unwrap`/`expect` on an error in library code turns a recoverable failure into a crash (see the language file).
- Do not put secrets in error messages or `Debug` output; errors are logged and shown to users.

## Recent breaking changes

- thiserror 1 -> 2: `{r#type}` in `#[error]` becomes `{type}`; the derive refers to `thiserror` directly, so list it as
  a direct dependency; no bounds are inferred for fields shadowed by explicit named format arguments.
- snafu 0.8 -> 0.9: `Whatever` is `Send + Sync`; std `Location` alias; opaque errors constructible from any value; new
  `WhateverLocal`.
- color-eyre 0.6.5: repository merged into `eyre-rs/eyre`; no API change.

## Performance notes

- `Result<T, E>` size is `E`'s size: keep hot-path `E` small (box large payloads, `Box<ConfigErrorInner>`) so the `Ok`
  path does not copy a fat error slot.
- `.context(..)` with a static string is free on the `Ok` path; use `with_context(|| format!(..))` so formatting runs
  only on error.
- anyhow/eyre allocate one box per error and capture a backtrace only when `RUST_BACKTRACE`/`RUST_LIB_BACKTRACE` is
  set; that is fine for failure paths, not for using errors as control flow in a hot loop.

## Sources

- https://docs.rs/thiserror/2.0.21/thiserror/
- https://github.com/dtolnay/thiserror/releases/tag/2.0.0
- https://docs.rs/anyhow/1.0.105/anyhow/
- https://rustsec.org/advisories/RUSTSEC-2026-0190
- https://docs.rs/eyre/0.6.14/eyre/
- https://docs.rs/color-eyre/0.6.5/color_eyre/
- https://docs.rs/snafu/0.9.2/snafu/
- https://github.com/shepmaster/snafu/blob/main/CHANGELOG.md
- https://docs.rs/miette/7.6.0/miette/

Verified against Rust 1.100.1, thiserror 2.0.21, anyhow 1.0.105, eyre 0.6.14, color-eyre 0.6.5, snafu 0.9.2, miette 7.6.0 on 2026-12-03.
