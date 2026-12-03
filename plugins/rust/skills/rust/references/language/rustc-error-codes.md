# rustc error codes playbook

Lookup table from common `rustc` error codes to cause, minimal fix, and the reference file to load next, plus how to
read compiler output.

Applies to: Rust 1.85-1.100.1, edition 2024 (notes for 2021).

## Contents

- Defaults
- Reading rustc output
- Ownership and borrowing
- Lifetimes
- Types, traits and inference
- Names, paths and privacy
- Patterns and structs
- Traits: impls and coherence
- Unsafe, const, unstable and crate-level
- Clippy lint pointers

## Defaults

- Fix the first error first; later errors are often consequences. Re-run `cargo check` after each fix.
- Apply a `help:` suggestion only after confirming it matches intent (adding `.clone()` or `'static` often compiles
  but changes semantics). Project conventions win.
- Run `rustc --explain EXXXX` for the full explanation with examples (it matches the installed compiler).
- Never "fix" E0658 by adding `#![feature(..)]`: that requires nightly. Use the stable replacement from
  `references/deprecations.md`.

## Reading rustc output

```text
error[E0502]: cannot borrow `v` as mutable because it is also borrowed as immutable
 --> src/lib.rs:4:5
  |
3 |     let first = &v[0];
  |                  - immutable borrow occurs here          <- secondary label
4 |     v.push(4);
  |     ^^^^^^^^^ mutable borrow occurs here                 <- primary label (^^^)
5 |     println!("{first}");
  |               ------- immutable borrow later used here
  = note: ...                                               <- extra facts
help: consider cloning the value ...                        <- suggested fix
```

| Tool | Use |
|---|---|
| `cargo check --message-format short` | one line per diagnostic: fast triage of many errors |
| `cargo check --message-format json` | machine-readable diagnostics for tooling |
| `rustc --explain E0502` | long-form explanation with examples |
| `cargo fix --allow-dirty` / `cargo clippy --fix` | apply machine-applicable suggestions (review the diff) |
| `RUST_BACKTRACE=1` | runtime panics, not compile errors |

Lints (warnings) have names instead of codes: `#[warn(unused_variables)]`; look them up in the rustc lint listing or
the clippy lint list.

## Ownership and borrowing

Load next: `references/language/ownership-borrowing.md`.

| Code | Meaning | Typical cause | Minimal fix |
|---|---|---|---|
| E0382 | use after move | value moved into a call, closure, or loop iteration, then used | borrow instead (`&x`), clone deliberately, or restructure; derive `Copy` for small plain data |
| E0499 | two mutable borrows at once | two `&mut` to the same value alive together | narrow scopes; split borrows; `get_disjoint_mut` (1.86) |
| E0502 | mutable and shared borrow overlap | holding `&v[0]` while calling `v.push` | finish using the shared borrow first; copy the value out |
| E0503 | value used while mutably borrowed | reading `x` while a `&mut x` is still live | end the mutable borrow first |
| E0505 | move out while borrowed | `drop(x)` / moving `x` while a reference is live | move after the last use of the borrow |
| E0506 | assign to a borrowed value | `x = ..` while `&x` still used | reorder; assign after the borrow ends |
| E0507 | move out of a borrow | `let s = vec_ref[0];` for non-`Copy`, `self.field` from `&self` | `.clone()`, `&`, `mem::take`, `Option::take` |
| E0596 | mutable borrow of immutable binding | missing `mut` on a local or `&` instead of `&mut` | add `mut` / take `&mut` |
| E0384 | reassign immutable variable | `let x = 1; x = 2;` | `let mut x` or shadow with `let` |
| E0381 | use of possibly-uninitialized variable | a branch skips the assignment | initialize on every path |
| E0373 | closure may outlive borrowed local | `thread::spawn(\|\| uses_local)` | `move` closure; `thread::scope` for borrowing |

```rust,compile_fail,E0382
pub fn twice() {
    let s = String::from("hi");
    let t = s;
    println!("{s} {t}");
}
```

```rust,compile_fail,E0502
pub fn grow(mut v: Vec<i32>) {
    let first = &v[0];
    v.push(4);
    println!("{first}");
}
```

## Lifetimes

Load next: `references/language/lifetimes.md`.

| Code | Meaning | Typical cause | Minimal fix |
|---|---|---|---|
| E0106 | missing lifetime specifier | returning `&T` with several reference inputs; reference field in a struct | name the lifetime (`<'a>`), or return owned data |
| E0261 | undeclared lifetime | using `'a` without `<'a>` on the fn/impl | declare it |
| E0515 | return reference to local | `&local` or `local.as_str()` returned | return the owned value |
| E0597 | borrowed value does not live long enough | reference stored beyond the referent's scope | move the owner to an outer scope; own the data |
| E0716 | temporary dropped while borrowed | `let r = &String::from("x").trim();` style chains | bind the temporary to a `let` first |
| E0700 | hidden type captures a lifetime | 2021 `-> impl Trait` returning borrowed data | edition 2024 capture rules, `+ '_`, or `+ use<'a>` (1.82) |
| E0195 | lifetime params differ from trait | impl method lifetimes do not match the trait | copy the trait signature exactly |

## Types, traits and inference

Load next: `references/language/traits-generics.md`.

| Code | Meaning | Typical cause | Minimal fix |
|---|---|---|---|
| E0308 | mismatched types | wrong return type, missing `Some(..)` / `Ok(..)`, `&T` vs `T`, `;` on the tail expression | convert explicitly; remove the trailing `;` |
| E0277 | trait bound not satisfied | missing `Display`/`Send`/`Sized`/`From`; `?` with no `From` impl for the error | add the bound, impl the trait, or convert (`map_err`); a `!: Trait` failure (since 1.100) means never-type fallback: name the type |
| E0369 | binary op unsupported | `a + b` on a type without `Add`; `==` without `PartialEq` | derive/impl the operator trait |
| E0599 | no method found | trait not imported, wrong receiver type, bound missing on generic | `use` the trait; add a bound; check `&`/`&mut` |
| E0282 | type annotations needed | `collect()`, `parse()`, `Default::default()` with no target type | annotate the binding or use turbofish `::<T>` |
| E0283 | ambiguous type / impl | several impls could apply (`.into()` with unknown target, `sum()`) | annotate the type or call `Type::from` |
| E0038 | trait not dyn compatible | generic method, `-> Self`, `async fn` used with `dyn Trait` | `where Self: Sized` on that method, enum dispatch, or generics |
| E0072 | recursive type has infinite size | `struct Node { next: Option<Node> }` | box the recursion: `Option<Box<Node>>` |
| E0061 | wrong number of arguments | call does not match the signature | fix the call |
| E0614 | type cannot be dereferenced | `*x` where `x` is not a reference/pointer/`Deref` | remove the `*` |

```rust,compile_fail,E0277
pub fn show<T>(t: T) -> String {
    format!("{t}")
}
```

## Names, paths and privacy

Load next: `references/language/modules-visibility.md`.

| Code | Meaning | Typical cause | Minimal fix |
|---|---|---|---|
| E0425 | unresolved name (value or type) | typo; missing `use`; item behind a disabled `cfg`; unknown type (formerly E0412, no longer emitted) | import or define it; check features/cfg |
| E0433 | failed to resolve path | unknown crate/module in a path; dependency not in `Cargo.toml` | add the dependency or `use`; check the edition 2018+ path rules |
| E0432 | unresolved import | wrong `use` path, missing feature flag, private module | fix the path; enable the feature |
| E0603 | private item | using a private fn/struct/const from another module | `pub`/`pub(crate)` or use the re-exported path |
| E0624 | private method or associated item | calling a non-`pub` method from outside its module | make it `pub(crate)` or add a public wrapper |

## Patterns and structs

Load next: `references/language/patterns-control-flow.md`.

| Code | Meaning | Typical cause | Minimal fix |
|---|---|---|---|
| E0004 | non-exhaustive match | missing variant; `#[non_exhaustive]` foreign enum | add arms or a deliberate `_ =>` |
| E0005 | refutable pattern in `let` | `let Some(x) = opt;` | `let Some(x) = opt else { .. };` or `if let` |
| E0023 | wrong number of fields in a tuple-variant pattern | `Some(a, b)` | match the arity; use `..` |
| E0026 | nonexistent field in a struct pattern | typo or renamed field | fix the name; use `..` |
| E0063 | missing struct field in a literal | new field added | supply it or use `..Default::default()` |
| E0560 | unknown field in a struct literal | typo or removed field | fix the name |

## Traits: impls and coherence

Load next: `references/language/traits-generics.md`.

| Code | Meaning | Typical cause | Minimal fix |
|---|---|---|---|
| E0046 | missing trait items in impl | required method/type/const not provided | implement them (rust-analyzer can stub) |
| E0407 | method not in trait | extra or misspelled method in `impl Trait for T` | move to an inherent `impl T` or fix the name |
| E0053 | method signature differs from trait | wrong param/receiver types | copy the trait signature |
| E0119 | conflicting implementations | blanket impl overlaps a specific impl; `Infallible` and `!` are one type (since 1.100) | narrow the blanket impl; newtype; one impl for `!`; specialization is unstable |
| E0117 | orphan rule: foreign trait for foreign type | `impl Display for Vec<MyT>` | newtype wrapper or a local trait |
| E0210 | orphan rule with type parameters | `impl<T> ForeignTrait for T` | require a local type in the impl header |

## Unsafe, const, unstable and crate-level

Load next: `references/language/unsafe.md`, `references/language/const-statics.md`.

| Code | Meaning | Typical cause | Minimal fix |
|---|---|---|---|
| E0133 | unsafe operation outside `unsafe` | raw deref, `unsafe fn` call, `static mut` access; as a warning inside `unsafe fn` in 2024 | wrap in `unsafe {}` with a `// SAFETY:` comment, or use a safe API |
| E0793 | reference to packed field | `&packed.field` | `&raw const packed.field` + `read_unaligned`, or copy the field |
| E0080 | const evaluation failed | overflow, out-of-bounds, failing `assert!` in `const` | fix the constant; post-monomorphization errors appear in `cargo build` |
| E0658 | unstable feature used | syntax/API only on nightly (`try` blocks, TAIT, `f16`, `Rc::new_in`) | stable replacement from `references/deprecations.md`; never add `#![feature]` on stable |
| E0601 | no `main` in a binary crate | `src/main.rs` lacks `fn main`, or a lib built as bin | add `fn main`, or move code to `src/lib.rs` |

Lints that fail builds without a code (deny-by-default): `static_mut_refs` (2024), `dangerous_implicit_autorefs`,
`deref_nullptr`, `invalid_reference_casting`, `uninhabited_static`, `invalid_runtime_symbol_definitions`,
`aligned_fields_in_packed` (replaced E0588 in 1.100); see
`references/deprecations.md`.

## Clippy lint pointers

| Lint | Usual fix |
|---|---|
| `clippy::needless_borrow`, `redundant_clone` | remove the `&` / `.clone()` |
| `clippy::large_enum_variant`, `result_large_err` | box the big payload |
| `clippy::missing_errors_doc`, `missing_panics_doc` (pedantic) | add `# Errors` / `# Panics` sections |
| `clippy::needless_ifs` (renamed from `needless_if` in 1.93) | delete the empty `if` |
| `clippy::await_holding_lock` | drop the guard before `.await` or use an async mutex |
| `clippy::undocumented_unsafe_blocks` (restriction) | add `// SAFETY:` comments |

Lint policy (which groups to enable, `[lints]` layout, `clippy.toml` `msrv`):
`references/testing/clippy-lint-policy.md`.

## Sources

- https://doc.rust-lang.org/error_codes/error-index.html
- https://doc.rust-lang.org/rustc/json.html
- https://doc.rust-lang.org/rustc/lints/index.html
- https://doc.rust-lang.org/cargo/commands/cargo-check.html
- https://rust-lang.github.io/rust-clippy/stable/index.html

Verified against Rust 1.100.1 on 2026-12-03.
