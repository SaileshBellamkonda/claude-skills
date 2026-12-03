# Rust editions

What each edition changes, which differences still matter when writing code today, and how editions mix.

Applies to: Rust 1.85-1.100.1, editions 2015/2018/2021/2024 (2024 is the default for new code).

## Contents

- Defaults
- Edition summary
- Edition 2024 behavior that differs from 2021
- Edition-independent since 1.100
- Edition 2021 behavior that differs from 2018
- `cargo fix --edition` mechanics
- Mixing editions

## Defaults

- New crates: `edition = "2024"` (needs Rust 1.85+); project conventions win.
- Write code that is correct under the crate's declared edition; check `package.edition` before using let chains,
  `gen` as an identifier, unsafe-free `extern` blocks, or 2021-only temporary lifetimes.
- No newer edition exists at 1.100.1 (a 2027 edition is only under discussion). Never write `edition = "2027"`.
- An edition is per crate. It changes syntax, lint levels and some drop/capture rules - never the std API surface or
  ABI, so crates of different editions link freely.

## Edition summary

| Edition | Stable since | Headline changes |
|---|---|---|
| 2015 | 1.0 | Original; `try` usable as an identifier; `extern crate` required |
| 2018 | 1.31 | Module path changes (`crate::`, no `extern crate`), `dyn` keyword, `async`/`await` reserved, NLL first |
| 2021 | 1.56 | Disjoint closure captures, `IntoIterator` for arrays, or-patterns in `$x:pat`, resolver 2 default, new prelude (`TryFrom`, `TryInto`, `FromIterator`), `panic!` format consistency, reserved prefixes (`k#`, `f""`), bare trait objects error |
| 2024 | 1.85 | See next section |

## Edition 2024 behavior that differs from 2021

| Change | 2024 behavior | Older editions |
|---|---|---|
| Let chains | `if let A = a && let B = b && cond` (since 1.88) | not allowed |
| RPIT capture | `-> impl Trait` captures all in-scope generics and lifetimes; narrow with `+ use<..>` | only type params captured; lifetimes need `+ '_` or Captures trick |
| `if let` temporaries | scrutinee temporaries dropped before `else` | live through `else` |
| Tail-expression temporaries | dropped before block locals | outlive locals (classic `RefCell` borrow error) |
| Match ergonomics | `mut`/`ref`/`ref mut` bindings and `&` patterns only in the fully explicit part of a pattern | allowed |
| `static mut` refs | `static_mut_refs` deny-by-default | warn |
| `unsafe extern` | `extern` blocks must be `unsafe extern`; items may be marked `safe` | plain `extern` |
| Unsafe attributes | `#[unsafe(no_mangle)]`, `#[unsafe(export_name = ..)]`, `#[unsafe(link_section = ..)]` | bare attribute |
| `unsafe_op_in_unsafe_fn` | warn: unsafe ops need `unsafe {}` inside `unsafe fn` | allow |
| Newly unsafe fns | `env::set_var`, `env::remove_var`, `CommandExt::before_exec` | safe |
| Macro `expr` fragment | also matches `const { .. }` and `_`; use `expr_2021` for the old set | old set |
| Reserved syntax | `gen` keyword; `#"foo"#` guarded strings and `##` reserved | identifiers / tokens |
| Prelude | adds `Future`, `IntoFuture` | import them |
| `Box<[T]>::into_iter()` | yields `T` | yields `&T` (method syntax) |
| Cargo resolver | `resolver = "3"` (Rust-version aware) implied | `"2"` (2021), `"1"` |
| Cargo key names | underscore forms (`dev_dependencies`, `default_features`) rejected | warn |
| Inherited `default-features = false` | honored as an override (since 1.99) | ignored with a warning |
| Rustdoc | doctests combined into one binary per crate | one binary per doctest |
| Rustfmt | style edition 2024 (version sorting, raw-identifier sorting, fixes) | style edition 2015/2021 |

Tail-expression temporaries: this compiles in 2024 because the `Ref` temporary is dropped before `c`.

```rust
use std::cell::RefCell;

pub fn len() -> usize {
    let c = RefCell::new(String::from("abc"));
    c.borrow().len()
}
```

The same body in 2021 fails with E0597 (`c` does not live long enough):

```rust,compile_fail,edition2021,E0597
use std::cell::RefCell;

pub fn len() -> usize {
    let c = RefCell::new(String::from("abc"));
    c.borrow().len()
}
```

`if let` rescoping: in 2024 the read borrow ends before `else`, so `borrow_mut` succeeds; in 2021 the same code panics
with "already borrowed".

```rust
use std::cell::RefCell;

fn main() {
    let cell = RefCell::new(None::<i32>);
    if let Some(v) = *cell.borrow() {
        println!("{v}");
    } else {
        *cell.borrow_mut() = Some(1);
    }
    assert_eq!(*cell.borrow(), Some(1));
}
```

RPIT capture: 2024 captures the elided lifetime of `v` automatically; 2021 rejects this (E0700) unless `+ '_` is added.

```rust
pub fn doubled(v: &[i32]) -> impl Iterator<Item = i32> {
    v.iter().map(|x| x * 2)
}
```

```rust,compile_fail,edition2021,E0700
pub fn doubled(v: &[i32]) -> impl Iterator<Item = i32> {
    v.iter().map(|x| x * 2)
}
```

## Edition-independent since 1.100

- Never-type fallback is `!` on EVERY edition (it was `()` before edition 2024). The migration lint
  `dependency_on_unit_never_type_fallback` was removed and `cargo fix --edition` has nothing to do for it;
  `never_type_fallback_flowing_into_unsafe` stays deny-by-default. Code that relied on `()` must name the type.
- `box` patterns are rejected on every edition; `if let` closures capture more precisely (may add borrow errors).

`|| panic!()` passed where the return type must implement a trait: the closure now returns `!`, so this fails on
2021 and 2024 alike. Fix: `|| -> () { panic!() }`.

```rust,compile_fail,edition2021,E0277
trait Unit {}
impl Unit for () {}
fn run<R: Unit>(f: impl FnOnce() -> R) {
    f();
}

pub fn go() {
    run(|| panic!());
}
```

## Edition 2021 behavior that differs from 2018

| Change | 2021+ behavior | 2018 |
|---|---|---|
| Closure captures | closures capture the used field path (`s.a`), not all of `s` | whole variable |
| `array.into_iter()` | yields `T` by value | yields `&T` (method syntax) |
| `$x:pat` | matches top-level `a \| b` (use `pat_param` for the old behavior) | no top-level `\|` |
| Prelude | adds `TryFrom`, `TryInto`, `FromIterator` | import them |
| `panic!("{}")` | always a format string | single arg taken literally |
| Bare trait objects | error (`dyn` required) | warning |
| Default resolver | `"2"` | `"1"` |

## `cargo fix --edition` mechanics

Default: migrate one crate at a time, on a clean tree, with tests green before and after.

1. `cargo fix --edition` (all targets by default; add `--all-features` to reach feature-gated code) applies the
   `rust-20xx-compatibility` lint group's machine-applicable fixes while still on the old edition.
2. Set `edition = "20xx"` in `Cargo.toml` (and `workspace.package.edition` if inherited).
3. `cargo fix --edition-idioms` optionally applies idiom lints (for example `rust_2018_idioms`); review the diff.
4. Build, test, and review semantics the tool cannot rewrite (drop-order changes are reported by
   `tail_expr_drop_order` / `if_let_rescope` lints but may need human judgment).

`cargo fix` only fixes code compiled for the current target and feature set; code behind other `cfg`s needs another
run (for example with `--target`). Macro-generated code may need manual edits.

## Mixing editions

- Each crate in a dependency graph (and each workspace member) chooses its own edition; a 2021 library can be used
  from a 2024 binary and vice versa.
- Edition rules follow the span where tokens were written: a `macro_rules!` macro from a 2021 crate keeps 2021
  semantics for its own tokens when expanded in a 2024 crate.
- A workspace can set `edition` once in `[workspace.package]` with members inheriting `edition.workspace = true`; a
  member migrating ahead sets its own value.
- `resolver` is a workspace-level setting: in a virtual workspace set `resolver = "3"` explicitly in
  `[workspace]`; in a single-package root it follows that package's edition.
- `rustfmt` reads `edition` (and `style_edition`) from `rustfmt.toml` or `Cargo.toml`; keep them in sync.

## Sources

- https://doc.rust-lang.org/edition-guide/
- https://doc.rust-lang.org/edition-guide/rust-2024/index.html
- https://doc.rust-lang.org/edition-guide/rust-2021/index.html
- https://doc.rust-lang.org/cargo/commands/cargo-fix.html
- https://doc.rust-lang.org/cargo/reference/resolver.html
- https://doc.rust-lang.org/stable/releases.html

Verified against Rust 1.100.1 on 2026-12-03.
