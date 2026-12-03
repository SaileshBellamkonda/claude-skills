# Modules and visibility

Module tree and file layout, visibility levels, re-exports and facades, `use` conventions, and crate-root attributes.

Applies to: Rust 1.85-1.100.1, edition 2024 (2018+ path rules).

## Contents

- Defaults
- Module tree and file layout
- Visibility levels
- `unreachable_pub` and the public surface
- Re-exports, facades, preludes
- `use` conventions
- Paths (2018+ rules)
- `#[path]` and `#[cfg]` modules
- Crate-root attributes
- Std macros through the prelude
- Performance notes

## Defaults

- File layout: `src/foo.rs` + `src/foo/bar.rs` (not `foo/mod.rs`) for new code; follow the existing style in a
  project. Project conventions win.
- Most restrictive visibility that works: private, then `pub(crate)`, then `pub`. Items in a private module that are
  never re-exported should be `pub(crate)`, not `pub` (`unreachable_pub`).
- Expose a flat public API through re-exports in `lib.rs`; keep the internal module tree free to change.
- One `use` per crate root group, sorted, as `rustfmt` arranges them; no glob imports outside preludes and tests.

## Module tree and file layout

```text
src/
  lib.rs          // crate root: `mod config; pub mod net;`
  config.rs       // module `config`
  net.rs          // module `net`: `mod tcp;`
  net/
    tcp.rs        // module `net::tcp`
  bin/
    tool.rs       // extra binary target
tests/
  api.rs          // integration test crate (uses only the public API)
```

`mod name;` declares a module and loads `name.rs` or `name/mod.rs` relative to the current module's directory. Inline
`mod name { .. }` is for small modules and `#[cfg(test)] mod tests`.

## Visibility levels

| Modifier | Visible to |
|---|---|
| (none) | current module and its descendants |
| `pub(self)` | same as none (rarely written) |
| `pub(super)` | parent module (and its descendants) |
| `pub(in crate::a::b)` | the named ancestor module |
| `pub(crate)` | the whole crate |
| `pub` | everyone who can reach the item's path |

Struct fields and enum-variant fields of structs have their own visibility; enum variants are always as visible as
the enum. A private field makes the struct impossible to construct outside its module.

## `unreachable_pub` and the public surface

`pub` on an item that no external crate can reach is misleading. Enable `unreachable_pub` (allow-by-default) and use
`pub(crate)` for internal items; the public API is then exactly what is re-exported. `cargo doc` without
`--document-private-items` shows the effective surface.

```rust
mod parser {
    pub(crate) fn tokenize(s: &str) -> Vec<&str> {
        s.split_whitespace().collect()
    }

    pub struct Ast {
        pub nodes: usize,
    }
}

pub use parser::Ast; // the only public item from `parser`

pub fn parse(s: &str) -> Ast {
    Ast { nodes: parser::tokenize(s).len() }
}
```

## Re-exports, facades, preludes

- Facade: `lib.rs` declares private modules and re-exports the API (`pub use crate::client::Client;`).
- Re-export dependency types that appear in your public API (`pub use http;`) so users get matching versions.
- Prelude module for traits users must import: `pub mod prelude { pub use crate::{Ext, Codec}; }`, used as
  `use my_crate::prelude::*;`.
- `#[doc(inline)]` / `#[doc(no_inline)]` control how rustdoc renders re-exports.

## `use` conventions

Group in this order - std/core/alloc, external crates, then `crate`/`self`/`super` - separated by blank lines. Stable
rustfmt sorts within each blank-line group but does not create the groups; `group_imports = "StdExternalCrate"` and
`imports_granularity` are nightly-only rustfmt options (stable rustfmt ignores them with a warning).

```rust
use std::collections::HashMap;
use std::fmt;

// external crates would go here, e.g. `use serde::Serialize;`

use crate::config::Settings;

mod config {
    #[derive(Debug, Default)]
    pub struct Settings;
}

pub fn build() -> (HashMap<u8, u8>, Settings) {
    let _ = fmt::Error;
    (HashMap::new(), Settings)
}
```

- Import types by name; import functions via their module (`fs::read_to_string`, `mem::take`) to keep call sites
  readable. Traits: import the trait (`use std::io::Write as _;` when only its methods are needed).
- Nested braces (`use std::io::{self, Read};`) are fine; merging style is a project choice (rustfmt's
  `imports_granularity` is nightly-only).
- Avoid `use super::*` outside `#[cfg(test)] mod tests`.

## Paths (2018+ rules)

- Paths in `use` start with a crate name, `crate`, `self`, or `super`; external crates need no `extern crate`.
- `::name` forces an external crate when a local item shadows it.
- Edition 2015 used crate-relative `use` paths; only relevant when editing 2015 crates.
- `extern crate alloc;` is still needed in `no_std` crates to use `alloc`.

## `#[path]` and `#[cfg]` modules

```rust,ignore
#[cfg(unix)]
#[path = "sys/unix.rs"]
mod sys;

#[cfg(windows)]
#[path = "sys/windows.rs"]
mod sys;

#[cfg(test)]
mod tests;
```

Default: avoid `#[path]` except for per-platform modules; prefer `cfg_select!` (since 1.95) or `#[cfg]` on `mod`
declarations. Since 1.99 an unused `#[path]` on an inline module warns.

## Crate-root attributes

| Attribute | Purpose |
|---|---|
| `#![forbid(unsafe_code)]` / `#![deny(unsafe_code)]` | crate-wide unsafe policy (prefer `[lints]` in `Cargo.toml`) |
| `#![warn(missing_docs)]` | require docs on public items (prefer `[lints]`) |
| `#![no_std]` | link only `core` (+ `alloc` with `extern crate alloc`) |
| `#![cfg_attr(docsrs, feature(doc_cfg))]` | docs.rs nightly-only rendering; keep behind `cfg_attr` |
| `#![doc = include_str!("../README.md")]` | use the README as crate docs (README examples become doctests) |
| `#![recursion_limit = "256"]` | deep macro recursion |

Lint levels belong in `[lints]` / `[workspace.lints]` (Cargo 1.74+) so every target shares them.

## Std macros through the prelude

Since 1.94 std/core macros (`vec!`, `matches!`, `assert!`, ...) are imported via the prelude instead of an injected
`#[macro_use]`. A glob import that brings in a same-named macro is now ambiguous: import the macro you mean by name.
In `no_std` code that glob-imports `std`, `panic!` ambiguity raises the `ambiguous_panic_imports` warning.

## Performance notes

Module structure does not affect runtime. Compile time: a crate is the unit of parallel compilation and
incremental caching; split very large crates into workspace members along stable interfaces, not modules.

## Sources

- https://doc.rust-lang.org/reference/items/modules.html
- https://doc.rust-lang.org/reference/visibility-and-privacy.html
- https://doc.rust-lang.org/reference/items/use-declarations.html
- https://doc.rust-lang.org/book/ch07-00-managing-growing-projects-with-packages-crates-and-modules.html
- https://doc.rust-lang.org/rustc/lints/listing/allowed-by-default.html#unreachable-pub
- https://doc.rust-lang.org/stable/releases.html

Verified against Rust 1.100.1 on 2026-12-03.
