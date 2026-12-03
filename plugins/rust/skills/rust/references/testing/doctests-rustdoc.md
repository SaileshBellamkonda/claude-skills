# Doc comments, doctests and rustdoc

Document the contract in as few lines as the contract needs, make examples runnable by default, and let rustdoc fail
the build on broken links.

Applies to: Rust 1.85-1.100.1, edition 2024 (notes for 2021); rustdoc ships with the toolchain.

## Contents

- Comment budget (default)
- Doctest fences
- Hidden lines and `?`
- Combined doctests (edition 2024)
- Intra-doc links
- Attributes: hidden, alias, deprecated
- Rustdoc lints and CI
- docs.rs metadata and `doc(cfg)`
- Performance notes
- Sources

## Comment budget (default)

Default: a length budget that keeps docs short and true. A project's own limits win; absent any, use these.

| Comment kind | Default ceiling |
| --- | --- |
| `///` item doc | One line; at most 3 lines / 30 words when the contract needs a term the signature cannot carry |
| `//!` module or crate header | At most 10 lines / 100 words |
| Inline `//` | At most 2 lines / 20 words per contiguous run, only for a constraint the code cannot show |
| `# Errors` / `# Panics` | Mandatory on a fallible / reachable-panic `pub` fn, one line each |
| `# Safety` | Uncapped: an incomplete safety argument is worse than none |

Rules:

- State the contract (what, invariant, error and safety terms); keep a line only if a caller could misuse the item
  without it. Never restate the name, signature or type; no `# Arguments`, `# Returns` or `# Fields` sections.
- No change-history narration ("now also handles ...", "previously ..."); version control owns history.
- No considered-options lists or design rationale in comments; a caller-relevant reason gets one line in place.
- Every `pub` item keeps a one-line `///` when `missing_docs` is on (`references/testing/clippy-lint-policy.md`).
- Section order: summary, details, `# Errors`, `# Panics`, `# Safety`, `# Examples`; a `// SAFETY:` comment at each
  `unsafe` block (`references/language/unsafe.md`).
- `# Examples` is required for multi-step, builder-style or easy-to-misuse APIs; skip it where it would only repeat
  the signature.
- Never cite design records, tickets, ADR numbers or plan files in a doc comment: the link rots and the reader still
  lacks the rule. State the invariant itself.
- Wrap doc prose at the code width (rustfmt `max_width`, 100 by default).
- Do not enable `clippy::missing_docs_in_private_items`: it forces the padding this budget forbids. Private items get a
  line only when the name does not say it.

| Item kind | Expected shape |
| --- | --- |
| Crate root / module `//!` | What it owns and its one non-obvious invariant (safety posture if relevant); no child-item recap |
| `pub trait` | What an implementor commits to |
| `pub fn`, fallible | One-line summary, `# Errors` listing the cases, `# Panics` if reachable |
| `pub fn`, infallible | One-line summary; a second line only for non-obvious behaviour |
| `pub struct` / `pub enum` | One-line summary; field or variant lines only where the name is ambiguous |
| Private / `pub(crate)` item | One line if the name is not self-explanatory, else nothing |
| `#[test]` fn | No doc; an inline `//` only for a non-obvious fixture or ordering dependency |

```rust
//! Parsing helpers for `key=value` pairs.
//!
//! Inputs are treated as opaque text: no trimming and no unescaping.

/// Error from [`split_pair`].
#[derive(Debug, PartialEq, Eq)]
pub struct SplitError;

/// Splits on the first `=`.
///
/// # Errors
///
/// Returns [`SplitError`] when there is no `=` or the key is empty.
///
/// # Examples
///
/// ```
/// use my_crate::split_pair;
///
/// assert_eq!(split_pair("a=b=c"), Ok(("a", "b=c")));
/// ```
pub fn split_pair(s: &str) -> Result<(&str, &str), SplitError> {
    match s.split_once('=') {
        Some((k, v)) if !k.is_empty() => Ok((k, v)),
        _ => Err(SplitError),
    }
}

/// Returns the first byte.
///
/// # Panics
///
/// Panics if `bytes` is empty.
pub fn first(bytes: &[u8]) -> u8 {
    bytes[0]
}
```

## Doctest fences

`cargo test` compiles and runs untagged and `rust` fences of library targets (a bin-only crate has no doctests).

| Fence tag | Meaning | Use for |
| --- | --- | --- |
| none, or `rust` | Compile and run | Default |
| `no_run` | Compile, do not run | Network, files, servers, infinite loops |
| `compile_fail` | Must fail to compile (optionally `compile_fail,E0382`) | Showing what the type system rejects |
| `should_panic` | Must panic | Documented panics |
| `ignore` | Neither compiled nor run | Last resort; shows as ignored |
| `text` | Not Rust | Shell output, config, diagrams |
| `rust,edition2021` | Compile with a specific edition | Edition-specific behaviour |
| `ignore-<target>` | Ignored on matching targets only (since 1.88) | Platform-specific examples |

Default: `no_run` over `ignore` (it still catches API drift); never `ignore` code that could compile. Pin the error
code on `compile_fail`, or it can pass for the wrong reason.
An illustrative fragment that is not meant to compile is `text`, not an unchecked `rust` block; an example that cannot
be kept green is demoted to `text` rather than left compiling-but-wrong.

```rust
//! Fence demonstrations (each fence below is exercised by `cargo test`).

/// Runs and checks the result.
///
/// ```
/// assert_eq!(my_crate::double(2), 4);
/// ```
///
/// Compiles but is not executed:
///
/// ```no_run
/// let _ = std::fs::read_to_string("/etc/hostname");
/// ```
///
/// A move the borrow checker rejects:
///
/// ```compile_fail,E0382
/// let s = String::from("x");
/// let t = s;
/// println!("{s} {t}");
/// ```
///
/// Unwrapping `None` panics:
///
/// ```should_panic
/// let _ = None::<u8>.unwrap();
/// ```
pub fn double(n: u32) -> u32 {
    n * 2
}
```

## Hidden lines and `?`

A line starting with `# ` is compiled but hidden in rendered docs: use it for imports and scaffolding.

```rust
/// Parses a decimal port.
///
/// # Errors
///
/// Returns the parse error for non-numeric or out-of-range input.
///
/// ```
/// # use my_crate::port;
/// let p = port("8080")?;
/// assert_eq!(p, 8080);
/// # Ok::<(), std::num::ParseIntError>(())
/// ```
pub fn port(s: &str) -> Result<u16, std::num::ParseIntError> {
    s.parse()
}
```

- The trailing `Ok::<(), E>(())` makes the implicit `fn main()` return `Result`; the turbofish types it.
- `#![doc(test(attr(deny(warnings))))]` in `lib.rs` (allowed anywhere since 1.89) keeps every example warning-free.

## Combined doctests (edition 2024)

Under edition 2024, rustdoc compiles all doctests of a crate into one binary (each example in its own function, run in
its own process), a large speedup. Combining applies only when the whole crate is edition 2024 or later.

Built alone, not combined: `compile_fail` and `edition...` examples, `global_allocator`, `#![feature(..)]` or other
crate-wide attributes, and macros using `$crate`.

Pitfalls: `std::panic::Location` line numbers and `std::any::type_name` module paths differ in combined tests. Opt one
example out with the `standalone_crate` fence tag.

Cross-compiling (since 1.89): `cargo test --doc --target <triple>` runs doctests through the target's configured
`runner`; skip a target with the `ignore-<target>` tag.

## Intra-doc links

Link with item paths in backticks: [`split_pair`], [`Self::method`], [`crate::module::Item`]. Disambiguate with `fn@`,
`struct@`, `mod@`, `macro@` when names collide. Links from public docs to private items trip
`rustdoc::private_intra_doc_links`.

## Attributes: hidden, alias, deprecated

```rust
/// Hook for generated code.
#[doc(hidden)]
pub fn __support() {}

/// Opens a connection.
#[doc(alias = "connect")]
pub fn open() {}

/// Old entry point.
#[deprecated(since = "2.3.0", note = "use `open`; removal planned for 3.0")]
pub fn open_legacy() {}
```

- `#[doc(hidden)]` hides an item from rendered docs only; it is still public API for semver.
- `#[doc(alias = "...")]` adds search terms; repeat it for several.
- `#[deprecated]` always carries `since` and `note`, and the note names the replacement. Since 1.96 the note renders
  as ordinary markdown (links and formatting work; a multi-line note collapses to one line unless you force a break
  with two trailing spaces). Allow intentional in-crate use with `#[expect(deprecated, reason = "...")]`.
- `#![doc(document_private_items)]` was removed in 1.93; use `cargo doc --document-private-items`.

## Rustdoc lints and CI

| Lint | Default level | Note |
| --- | --- | --- |
| `missing_docs` (rustc) | allow | Enable in `[workspace.lints.rust]`; requires a doc on every `pub` item |
| `rustdoc::broken_intra_doc_links` | warn | The main one; fails CI under `-D warnings` |
| `rustdoc::private_intra_doc_links` | warn | Public doc linking to a private item |
| `rustdoc::invalid_codeblock_attributes` | warn | Catches a typo like `no-run` / `shold_panic` |
| `rustdoc::invalid_html_tags` | warn | Unclosed tag, e.g. `Vec<T>` outside backticks |
| `rustdoc::invalid_markdown_table` (since 1.100) | warn | An unescaped `\|` inside a table row (even inside backticks) adds a column; write `\|` |

```text
RUSTDOCFLAGS="-D warnings" cargo doc --workspace --no-deps --locked   # CI: broken links fail the build
cargo test --workspace --doc --locked                                    # doctests alone (nextest skips them)
```

## docs.rs metadata and `doc(cfg)`

`#[doc(cfg(...))]` badges ("available on feature X") are still nightly-only; docs.rs builds on nightly, so gate them
behind a cfg only docs.rs sets.

```toml
[package.metadata.docs.rs]
all-features = true
rustdoc-args = ["--cfg", "docsrs"]
```

```text
#![cfg_attr(docsrs, feature(doc_cfg))]

#[cfg(feature = "serde")]
#[cfg_attr(docsrs, doc(cfg(feature = "serde")))]
pub mod serde_support;
```

`docsrs` is a known cfg, so `unexpected_cfgs` stays quiet. Never write `feature(doc_cfg)` unconditionally: it breaks
stable builds.

## Performance notes

- Edition 2024 combined doctests cut compile time sharply (2021 compiles each example); prefer `no_run` for I/O.

## Sources

- https://doc.rust-lang.org/rustdoc/write-documentation/documentation-tests.html
- https://doc.rust-lang.org/rustdoc/write-documentation/linking-to-items-by-name.html
- https://doc.rust-lang.org/rustdoc/lints.html
- https://doc.rust-lang.org/edition-guide/rust-2024/rustdoc-doctests.html
- https://docs.rs/about/metadata

Verified against Rust 1.100.1 on 2026-12-03.
