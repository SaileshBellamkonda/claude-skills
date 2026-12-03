# Macros

Declarative `macro_rules!` macros, procedural macros, diagnostics, testing, and when not to write a macro.

Applies to: Rust 1.85-1.100.1, edition 2024 (notes for 2021).

## Contents

- Defaults
- `macro_rules!` basics
- Fragment specifiers
- Repetition, recursion, hygiene, `$crate`
- Exporting and scoping
- Procedural macros
- Diagnostics in macros
- Testing macros
- Unstable: do not emit
- Performance notes

## Defaults

- First try a function, generic, trait, or `const fn`; write a macro only for variadic syntax, repetitive item
  generation, or compile-time checks a function cannot express. Project conventions win.
- Prefer `macro_rules!` over a proc macro; proc macros add a build-time dependency tree (`syn`) and a separate crate.
- Every exported macro uses `$crate::` paths and documents its input grammar with an example.
- Keep generated code readable with `cargo expand` (third-party tool) or `rustc -Zunpretty=expanded` (nightly only).

## `macro_rules!` basics

```rust
macro_rules! hashmap {
    () => { ::std::collections::HashMap::new() };
    ($($k:expr => $v:expr),+ $(,)?) => {{
        let mut m = ::std::collections::HashMap::new();
        $( m.insert($k, $v); )+
        m
    }};
}

pub fn demo() -> usize {
    let m = hashmap! { "a" => 1, "b" => 2, };
    let e: std::collections::HashMap<u8, u8> = hashmap!();
    m.len() + e.len()
}
```

Arms are tried in order; the first arm whose matcher fits wins. Double braces `{{ .. }}` make the expansion a block
expression.

## Fragment specifiers

| Specifier | Matches | Notes |
|---|---|---|
| `expr` | expression | 2024: also `const { .. }` and `_`; 2021: neither |
| `expr_2021` | expression, 2021 rules | since 1.83, any edition |
| `ident`, `lifetime`, `literal` | identifier, `'a`, literal | `literal` includes `-1` |
| `ty`, `path` | type, path | |
| `pat` | pattern incl. top-level `a \| b` (2021+) | `pat_param`: no top-level `\|` |
| `stmt`, `block`, `item`, `vis`, `meta` | as named | `vis` may match empty |
| `tt` | one token tree | most flexible; use for forwarding |

Every metavariable in a matcher needs a specifier: `$x` without `:kind` is a hard error (since 1.89). Follow-set
rules restrict what may follow `expr`, `ty`, `path`, `pat` (for example only `=>`, `,`, `;` after `expr`).
Since 1.100 `let ... else` treats a `$e:expr` metavariable as one grouped expression.

## Repetition, recursion, hygiene, `$crate`

- `$( .. ),*` zero or more with separator, `+` one or more, `?` zero or one; trailing comma: `$(,)?`.
- Every metavariable used inside a repetition must repeat the same number of times.
- Recursion handles counting and incremental parsing (default recursion limit 128; raise with
  `#![recursion_limit = "256"]`).
- Hygiene: local variables introduced by the macro do not clash with caller variables; items (fns, structs) are
  not hygienic. To let the caller name a binding, take it as `$name:ident`.
- `$crate` expands to the defining crate's path, so `$crate::helper()` works from any downstream crate.

```rust
macro_rules! count {
    () => { 0usize };
    ($head:tt $($tail:tt)*) => { 1usize + count!($($tail)*) };
}

macro_rules! newtype {
    ($(#[$m:meta])* $vis:vis $name:ident($inner:ty)) => {
        $(#[$m])*
        $vis struct $name(pub $inner);
        impl ::core::convert::From<$inner> for $name {
            fn from(v: $inner) -> Self { Self(v) }
        }
    };
}

newtype!(#[derive(Debug, Clone, Copy)] pub UserId(u64));

pub const THREE: usize = count!(a b c);
```

## Exporting and scoping

- Textual scope: a `macro_rules!` is usable after its definition in the same module and child modules.
- `#[macro_export]` puts the macro at the crate root (`my_crate::my_macro!`), regardless of the defining module.
- Re-export for path-based use within a crate: `pub(crate) use my_macro;` after the definition.
- Since 1.94 std macros reach code through the prelude; a glob import of a crate that defines a same-named macro
  (for example its own `matches!`) becomes ambiguous - import it by name.

```rust
mod util {
    macro_rules! square {
        ($x:expr) => { $x * $x };
    }
    pub(crate) use square;
}

pub fn area(side: u32) -> u32 {
    util::square!(side)
}
```

## Procedural macros

Live in a crate with `[lib] proc-macro = true`; the three kinds:

| Kind | Signature | Invocation |
|---|---|---|
| Derive | `#[proc_macro_derive(Name, attributes(helper))] fn(TokenStream) -> TokenStream` | `#[derive(Name)]`, appends items |
| Attribute | `#[proc_macro_attribute] fn(attr: TokenStream, item: TokenStream) -> TokenStream` | `#[name(..)]`, replaces item |
| Function-like | `#[proc_macro] fn(TokenStream) -> TokenStream` | `name!(..)` |

Default stack: `syn` (parse; enable only needed features), `quote` (generate), `proc-macro2` (testable tokens).
Report errors as `compile_error!` at the offending span (`syn::Error::to_compile_error`), never by panicking.
Since 1.99 an attribute or derive macro may receive outlined modules (`#[my_attr] mod foo;`) in its input.

Std-only derive (works without dependencies, shown for structure):

```rust
use proc_macro::TokenStream;

/// `#[derive(Hello)]` adds `fn hello() -> &'static str` returning the type name.
#[proc_macro_derive(Hello)]
pub fn derive_hello(input: TokenStream) -> TokenStream {
    let src = input.to_string();
    let name = src
        .split_whitespace()
        .skip_while(|w| *w != "struct" && *w != "enum")
        .nth(1)
        .map(|n| n.trim_end_matches([';', '{', '(']).to_string());
    match name {
        Some(n) => format!("impl {n} {{ pub fn hello() -> &'static str {{ \"{n}\" }} }}")
            .parse()
            .unwrap(),
        None => "compile_error!(\"Hello: expected a struct or enum\");".parse().unwrap(),
    }
}
```

Typical `syn` 2 + `quote` derive (checked against syn 2.0.119 / quote 1.0.47; syn 3.x exists - read its docs
before using it):

```rust,ignore
use proc_macro::TokenStream;
use quote::quote;
use syn::{parse_macro_input, DeriveInput};

#[proc_macro_derive(Describe)]
pub fn derive_describe(input: TokenStream) -> TokenStream {
    let ast = parse_macro_input!(input as DeriveInput);
    let name = &ast.ident;
    let (impl_g, ty_g, where_c) = ast.generics.split_for_impl();
    quote! {
        impl #impl_g #name #ty_g #where_c {
            pub fn describe() -> &'static str { stringify!(#name) }
        }
    }
    .into()
}
```

## Diagnostics in macros

- `compile_error!("msg")` in a `macro_rules!` arm rejects bad input with a clear message.
- `#[diagnostic::on_unimplemented]` (1.78) on traits your macros rely on improves errors at use sites.
- Proc macros: attach errors to the input token's span (`syn::Error::new_spanned`), combine several with
  `Error::combine`.

```rust
macro_rules! bits {
    (8) => { u8 };
    (16) => { u16 };
    ($other:literal) => { compile_error!(concat!("unsupported width: ", stringify!($other))) };
}

pub type Byte = bits!(8);
```

## Testing macros

- Unit-test expansions by calling the macro in `#[cfg(test)]` code and asserting on the results.
- Compile-fail tests: `trybuild` (`t.compile_fail("tests/ui/*.rs")` with `.stderr` snapshots) or rustdoc
  ` ```compile_fail ` doctests for simple cases.
- Proc-macro logic: write the core as `fn(proc_macro2::TokenStream) -> proc_macro2::TokenStream` and unit-test that.

## Unstable: do not emit

`macro_metavar_expr` (`${count(x)}`, `${index()}`), `macro_rules!` attribute/derive macros, `decl_macro` (`macro`
items), `proc_macro_diagnostic`, `proc_macro_span` details. Replacements: `references/deprecations.md`.

## Performance notes

- Macro expansion cost is compile time only; deep recursive `macro_rules!` (tt-munchers) can slow builds
  quadratically. Prefer repetition over recursion where possible.
- `syn` with `full` features is a large compile-time dependency; enable only `derive`/`parsing`/`printing` when
  enough, and share one `syn` major across the workspace.

## Sources

- https://doc.rust-lang.org/reference/macros-by-example.html
- https://doc.rust-lang.org/reference/procedural-macros.html
- https://doc.rust-lang.org/proc_macro/index.html
- https://doc.rust-lang.org/edition-guide/rust-2024/macro-fragment-specifiers.html
- https://docs.rs/syn/2.0.119/syn/
- https://docs.rs/quote/1.0.47/quote/
- https://docs.rs/trybuild/latest/trybuild/

Verified against Rust 1.100.1 on 2026-12-03.
