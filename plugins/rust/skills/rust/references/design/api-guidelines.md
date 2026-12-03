# Rust API design guidelines (condensed)

The Rust API Guidelines checklist reduced to defaults: naming, conversions, traits, signatures, errors and future-proofing.

Applies to: Rust 1.85-1.100.1, edition 2024; library crates and any code with a public surface. Project conventions win.

## Contents

- Naming
- Conversions
- Common traits
- Function signatures
- Types and attributes
- Errors
- Builders
- Sealed traits and future-proofing
- Visibility and documentation
- Sources

## Naming

Casing: `UpperCamelCase` types/traits/variants, `snake_case` functions/modules/locals, `SCREAMING_SNAKE_CASE` constants.
Acronyms are one word (`Uuid`, `HttpError`). Names carry no `get_`, no type repetition (`Config::load`, not
`Config::load_config`).

| Prefix | Cost | Receiver | Example |
|---|---|---|---|
| `as_` | free, borrowed to borrowed view | `&self` / `&mut self` | `str::as_bytes`, `Vec::as_slice` |
| `to_` | expensive, or borrowed to owned | `&self` (or `self` if `Copy`) | `str::to_lowercase`, `Path::to_path_buf` |
| `into_` | consumes, owned to owned | `self` | `String::into_bytes`, `Vec::into_boxed_slice` |
| `from_` | constructor from another value | none | `u32::from_str_radix` |
| `try_` | fallible variant, returns `Result`/`Option` | any | `TcpStream::try_clone` |
| `is_` / `has_` | `bool` query | `&self` | `is_empty` |

- Getters: `fn name(&self) -> &str`, setters `fn set_name(&mut self, ..)`; no `get_` except where there is a single
  obvious meaning (`Cell::get`) or an index/key (`Vec::get(i)`).
- Iterators: `iter()` (items by `&`), `iter_mut()` (by `&mut`), `into_iter()` (by value); the iterator type is named
  after the method (`Iter`, `IterMut`, `IntoIter`). Implement `IntoIterator` for `T`, `&T`, `&mut T`.
- Constructors: `new` for the obvious one; `with_*` for variants (`Vec::with_capacity`); `Default` when a no-arg
  default exists. Builder methods are named after the field, not `set_`/`with_`, unless project style says otherwise.

## Conversions

Implement `From<T>` (infallible) and `TryFrom<T>` (fallible); `Into`/`TryInto` come free. Implement `From` in the
direction that avoids orphan problems and never implement `Into` directly. `AsRef<T>` / `AsMut<T>` for cheap
reference-to-reference views; `Borrow<T>` only when `Eq`/`Hash`/`Ord` agree with the borrowed form (map keys).
`FromStr` for text parsing; `Display` for output (gives `ToString`).

```rust
use std::path::Path;

pub struct Name(String);

impl From<Name> for String {
    fn from(n: Name) -> String { n.0 }
}
impl AsRef<str> for Name {
    fn as_ref(&self) -> &str { &self.0 }
}

pub fn read(path: impl AsRef<Path>) -> std::io::Result<String> {
    std::fs::read_to_string(path.as_ref())
}
fn main() {
    assert!(read("/nonexistent").is_err());
    assert_eq!(Name(String::new()).as_ref().len(), 0);
}
```

## Common traits

Implement the std traits a type can honestly support, eagerly, because a downstream crate cannot add them (orphan rule):

| Trait | Default |
|---|---|
| `Debug` | always (enforce with `missing_debug_implementations`); hand-write to redact secrets |
| `Clone`, `Copy` | `Clone` if cheap and meaningful; `Copy` only for small plain data, since adding it later is fine but removing it breaks |
| `PartialEq`, `Eq`, `Hash`, `PartialOrd`, `Ord` | derive together and consistently; `Eq` unless it holds floats |
| `Default` | when there is one obvious empty/zero value |
| `Display` | user-facing text; errors always |
| `Send`, `Sync` | automatic; assert in a test (`fn assert_send<T: Send>() {}`) for types that must cross threads |

## Function signatures

Default: accept the most general borrowed form, return owned or concrete.

| Take | Instead of | Note |
|---|---|---|
| `&str` | `&String` | |
| `&[T]` | `&Vec<T>` | |
| `&Path` / `impl AsRef<Path>` | `&PathBuf` | `AsRef` for public convenience APIs |
| `impl Into<String>` | `String` | only when the callee stores it; adds monomorphisation |
| `impl IntoIterator<Item = T>` | `Vec<T>` | when it only iterates |
| `impl Fn(..)` / `&dyn Fn(..)` | `Box<dyn Fn>` | `dyn` to cut code size or store it |

- Return `impl Iterator<Item = T> + '_` rather than collecting, and `Result<T, E>` rather than panicking; document panics.
- Prefer `Option<&T>` over `&Option<T>` (use `opt.as_ref()`); avoid `bool` parameters (use an enum); avoid more than
  about four positional parameters (use a struct/builder).
- Edition 2024: `impl Trait` in return position captures all in-scope lifetimes; use `use<..>` to narrow (since 1.82).

## Types and attributes

```rust
/// Parsing error; fields may grow, so downstream code cannot match exhaustively.
#[derive(Debug, Clone, PartialEq, Eq)]
#[non_exhaustive]
pub enum ParseError {
    Empty,
    TooLong { max: usize },
}

#[derive(Debug, Clone, Default)]
#[non_exhaustive]
pub struct Options {
    pub verbose: bool,
}

/// Returns a new buffer; ignoring the result is a bug.
#[must_use]
pub fn normalized(s: &str) -> String { s.trim().to_owned() }

pub fn check(s: &str) -> Result<(), ParseError> {
    if s.is_empty() { Err(ParseError::Empty) } else { Ok(()) }
}

fn main() {
    let _ = (normalized(" a "), check("x"), Options::default());
    let _ = ParseError::TooLong { max: 1 };
}
```

- `#[non_exhaustive]` on public enums and structs that may grow; it forces `_ =>` arms and `..` in patterns downstream and
  blocks struct-literal construction there (offer a constructor or builder). It has no effect within the defining crate.
- `#[must_use]` (with an optional reason) on pure functions that return values and on types such as guards and
  builders; do not add it to functions called for side effects.
- Public fields only for plain data; otherwise accessors, so invariants stay enforceable. Newtype IDs/units:
  `references/design/idioms-patterns.md`.

## Errors

A library defines its own error type (an enum with `#[non_exhaustive]`, or an opaque struct), implements `Display` +
`std::error::Error` (with `source()`), keeps it `Send + Sync + 'static`, and converts with `From`. Applications use
`anyhow`-style dynamic errors. Messages: lower-case, no trailing period, no embedded source text. Full guidance:
`references/language/error-handling.md`.

```rust
use std::{error::Error, fmt};

#[derive(Debug)]
pub enum LoadError {
    Io(std::io::Error),
    Invalid(String),
}

impl fmt::Display for LoadError {
    fn fmt(&self, f: &mut fmt::Formatter<'_>) -> fmt::Result {
        match self {
            Self::Io(_) => f.write_str("could not read the file"),
            Self::Invalid(why) => write!(f, "invalid input: {why}"),
        }
    }
}

impl Error for LoadError {
    fn source(&self) -> Option<&(dyn Error + 'static)> {
        match self {
            Self::Io(e) => Some(e),
            Self::Invalid(_) => None,
        }
    }
}

impl From<std::io::Error> for LoadError {
    fn from(e: std::io::Error) -> Self { Self::Io(e) }
}
fn main() { let _ = LoadError::Invalid(String::new()).to_string(); }
```

An error that cannot happen is `std::convert::Infallible` (`type Error = Infallible;`; match with `let Ok(v) = r;`).
Since 1.100 the never type `!` is stable and `Infallible` is an alias of it: `impl Trait for Infallible` and
`impl Trait for !` now conflict, and below MSRV 1.100 only `Infallible` is usable (`!` as a type is E0658).

## Builders

Use a builder when a type has several optional parameters or validation at construction. Default: a consuming builder
(`fn name(mut self, ..) -> Self`) and `build() -> Result<T, E>` when validation can fail; derive `Default`. Typestate
builders for required fields: `references/design/idioms-patterns.md`.

```rust
#[derive(Debug, Default)]
pub struct ClientBuilder { timeout_ms: Option<u64>, retries: u32 }

#[derive(Debug)]
pub struct Client { timeout_ms: u64, retries: u32 }

impl ClientBuilder {
    pub fn timeout_ms(mut self, v: u64) -> Self { self.timeout_ms = Some(v); self }
    pub fn retries(mut self, v: u32) -> Self { self.retries = v; self }
    pub fn build(self) -> Result<Client, String> {
        let timeout_ms = self.timeout_ms.unwrap_or(30_000);
        if timeout_ms == 0 { return Err("timeout must be positive".into()); }
        Ok(Client { timeout_ms, retries: self.retries })
    }
}
fn main() {
    let c = ClientBuilder::default().retries(2).build().unwrap();
    assert_eq!((c.timeout_ms, c.retries), (30_000, 2));
}
```

## Sealed traits and future-proofing

Seal a trait you do not want downstream crates to implement, so adding a method is not a breaking change.

```rust
mod private { pub trait Sealed {} }

pub trait Backend: private::Sealed {
    fn name(&self) -> &'static str;
}

pub struct Local;
impl private::Sealed for Local {}
impl Backend for Local {
    fn name(&self) -> &'static str { "local" }
}
fn main() { assert_eq!(Local.name(), "local"); }
```

| Change | Breaking? |
|---|---|
| Add a method with a default body to an unsealed trait | no (but may cause ambiguity) |
| Add a required method / supertrait to a public trait | yes (not if sealed) |
| Add a variant to a non-`#[non_exhaustive]` enum, or a private field to a plain struct | yes |
| Add a public field to a struct with all-public fields | yes |
| Add a blanket `impl<T> Trait for T` | yes |
| Remove `Copy`, a derive, or an auto-trait (`Send`) | yes |

Run `cargo semver-checks` before releases. Keep dependency types out of the public API unless you re-version with them.

## Visibility and documentation

- Export the minimum: `pub(crate)` by default; lint `unreachable_pub` so a `pub` item in a private module is flagged.
- Re-export the public surface from the crate root (`pub use`); keep the module tree private.
- Every public item has a doc comment; fallible functions state `# Errors`, panicking ones `# Panics`, `unsafe` ones
  `# Safety`. Examples are doctests: `references/testing/doctests-rustdoc.md`.

## Sources

- https://rust-lang.github.io/api-guidelines/checklist.html
- https://doc.rust-lang.org/cargo/reference/semver.html
- https://doc.rust-lang.org/std/error/trait.Error.html

Verified against Rust 1.100.1 on 2026-12-03.
