# Traits and generics

Trait design, generic bounds, static vs dynamic dispatch, async methods in traits, coherence, and const generics.

Applies to: Rust 1.85-1.100.1, edition 2024 (notes for 2021).

## Contents

- Defaults
- Bounds and where-clauses
- Associated types, consts, GATs
- `impl Trait` vs generics vs `dyn Trait`
- Dyn compatibility and upcasting
- `async fn` in traits
- Coherence, blanket impls, sealed and extension traits
- Marker and auto traits
- Diagnostic attributes
- Const generics
- Operator overloading
- Unstable: do not emit
- Performance notes

## Defaults

- Static dispatch (generics / `impl Trait`) by default; `dyn Trait` for heterogeneous collections, plugin points,
  or to cut compile time and code size. Project conventions win.
- Put bounds in `where` clauses once there are more than two, or any bound is long.
- Associated type when each implementor has exactly one natural choice (`Iterator::Item`); generic parameter when one
  type can implement the trait many ways (`From<T>`).
- Implement std traits (`Debug`, `Clone`, `Default`, `PartialEq`, `Display`, `From`) eagerly on public types.
- Seal public traits you may extend later; do not add methods without defaults to an unsealed public trait.

## Bounds and where-clauses

```rust
use std::fmt::Display;

pub fn join_all<I>(items: I, sep: &str) -> String
where
    I: IntoIterator,
    I::Item: Display,
{
    let mut out = String::new();
    for (i, it) in items.into_iter().enumerate() {
        if i > 0 {
            out.push_str(sep);
        }
        out.push_str(&it.to_string());
    }
    out
}
```

Associated type bounds (since 1.79) shorten nested bounds: `I: IntoIterator<Item: Display>` equals the `where`
form above. `?Sized` relaxes the implicit `Sized` bound: `fn show<T: Display + ?Sized>(t: &T)` accepts `&str`.

## Associated types, consts, GATs

```rust
pub trait Shape {
    const SIDES: u32;
    type Unit;
    fn area(&self) -> f64;
}

/// Generic associated type: the item borrows from `self`.
pub trait LendingIter {
    type Item<'a>
    where
        Self: 'a;
    fn next(&mut self) -> Option<Self::Item<'_>>;
}
```

## `impl Trait` vs generics vs `dyn Trait`

| Form | Dispatch | Caller picks type? | Use for |
|---|---|---|---|
| `fn f<T: Tr>(t: T)` | static | yes, turbofish allowed | general APIs |
| `fn f(t: impl Tr)` | static | yes, no turbofish | simple parameters |
| `fn f() -> impl Tr` | static | no, callee picks one type | iterators, closures, futures |
| `fn f(t: &dyn Tr)` / `Box<dyn Tr>` | vtable | runtime | heterogeneous values, plugin points |

Returning different concrete types from branches needs `Box<dyn Tr>` or an enum.

## Dyn compatibility and upcasting

A trait is dyn compatible (formerly "object safe") if: no `Self: Sized` supertrait, no generic methods, no
associated consts, no GATs, methods take a receiver (`&self`, `&mut self`, `self: Box<Self>`, `Rc<Self>`, `Arc<Self>`,
`Pin<P>`) and do not return `Self` or `impl Trait`. Exempt one method with `where Self: Sized`. Since 1.100
dyn compatibility of trait objects is checked in more places; code that slipped through may now error.

```rust,compile_fail,E0038
pub trait Cloner {
    fn dup(&self) -> Self;
}

pub fn take(_: &dyn Cloner) {}
```

Trait upcasting (since 1.86): `&dyn Sub` coerces to `&dyn Super`; also for `Box`, `Rc`, `Arc`.

```rust
use std::any::Any;

pub trait Plugin: Any {
    fn name(&self) -> &str;
}

pub fn as_any(p: &dyn Plugin) -> &dyn Any {
    p // upcast; before 1.86 add `fn as_any(&self) -> &dyn Any` to the trait
}
```

## `async fn` in traits

Native `async fn` and return-position `impl Trait` in traits since 1.75. Caveats:

- The future's `Send`-ness cannot be named by callers (return-type notation is unstable). For public traits used with
  multi-threaded executors, declare the desugared form with an explicit `Send` bound.
- Traits with `async fn` are not dyn compatible; use a boxed-future method or the `async-trait` crate for `dyn`.

```rust
use std::future::Future;

pub trait Store {
    fn get(&self, key: u64) -> impl Future<Output = Option<String>> + Send;
}

pub struct Mem;

impl Store for Mem {
    async fn get(&self, key: u64) -> Option<String> {
        (key == 1).then(|| "one".to_string())
    }
}
```

## Coherence, blanket impls, sealed and extension traits

- Orphan rule: `impl Trait for Type` requires the trait or the type to be local (E0117; generic form E0210). Wrap
  foreign types in a newtype to implement foreign traits.
- Overlap: two impls that could apply to one type are rejected (E0119); specialization is unstable. Since 1.100
  `Infallible` is the same type as `!`, so `impl Tr for !` plus `impl Tr for Infallible` overlap.
- Since 1.100 the next trait solver also runs the orphan check; edge-case verdicts can differ from older compilers.
- Blanket impls (`impl<T: Display> MyTrait for T`) block every other impl of `MyTrait` for types that could be
  `Display`; add them deliberately.

```rust
mod private {
    pub trait Sealed {}
}

/// Sealed: downstream crates can use but not implement it.
pub trait Encoding: private::Sealed {
    fn name(&self) -> &'static str;
}

pub struct Utf8;
impl private::Sealed for Utf8 {}
impl Encoding for Utf8 {
    fn name(&self) -> &'static str {
        "utf-8"
    }
}

/// Extension trait adding methods to a foreign type.
pub trait StrExt {
    fn word_count(&self) -> usize;
}

impl StrExt for str {
    fn word_count(&self) -> usize {
        self.split_whitespace().count()
    }
}
```

## Marker and auto traits

| Trait | Meaning | Notes |
|---|---|---|
| `Send` | safe to move to another thread | auto; `Rc`, raw pointers are `!Send` |
| `Sync` | `&T` is `Send` | auto; `Cell`, `RefCell` are `!Sync` |
| `Unpin` | safe to move after pinning | auto; `async` futures may be `!Unpin` |
| `Sized` | known size at compile time | implicit bound; relax with `?Sized` |

Opt out of `Send`/`Sync` on stable with a field `PhantomData<*const ()>` (negative impls are unstable).
`unsafe impl Send` needs a `// SAFETY:` justification (see `references/language/unsafe.md`).

## Diagnostic attributes

```rust
#[diagnostic::on_unimplemented(
    message = "`{Self}` cannot be stored in a Contoso table",
    label = "missing `Storable` impl",
    note = "derive it with `#[derive(Storable)]`"
)]
pub trait Storable {}
```

`#[diagnostic::on_unimplemented]` since 1.78; `#[diagnostic::do_not_recommend]` (since 1.85) on an impl hides it
from "the trait is implemented for ..." suggestions. Unknown `diagnostic::` attributes warn instead of failing.

## Const generics

```rust
pub struct Matrix<const R: usize, const C: usize>([[f32; C]; R]);

impl<const R: usize, const C: usize> Matrix<R, C> {
    pub fn zero() -> Self {
        Matrix([[0.0; C]; R])
    }
}

pub fn demo() -> Matrix<2, 3> {
    let m: Matrix<2, 3> = Matrix::<_, _>::zero(); // inferred const args `_` (since 1.89)
    let _row: [f32; 3] = [0.0; _];
    m
}
```

Allowed parameter types: integers, `bool`, `char`. Expressions over generic consts (`N + 1`) are unstable.

## Operator overloading

Implement `std::ops` traits (`Add`, `Sub`, `Mul`, `Neg`, `Index`, `AddAssign`, ...). Implement for references too
(`impl Add<&V> for &V`) when values are not `Copy`; set `type Output`. Keep semantics conventional; never overload
for side effects.

## Unstable: do not emit

Specialization, type alias impl trait (`type X = impl Trait`), `impl Trait` in associated types, trait aliases,
return-type notation, `const` trait impls, negative impls, `async fn` in `dyn` traits, generic const expressions.
Replacements: `references/deprecations.md`.

## Performance notes

- Generics monomorphize: fast calls, more code and compile time. `dyn` adds an indirect call and blocks inlining.
- Reduce generic bloat by delegating to a non-generic inner fn: `fn open<P: AsRef<Path>>(p: P) { inner(p.as_ref()) }`.
- `impl Trait` returns are zero-cost; `Box<dyn Trait>` costs an allocation plus vtable calls.

## Sources

- https://doc.rust-lang.org/reference/items/traits.html
- https://doc.rust-lang.org/reference/items/traits.html#dyn-compatibility
- https://doc.rust-lang.org/reference/items/implementations.html#trait-implementation-coherence
- https://doc.rust-lang.org/reference/attributes/diagnostics.html
- https://doc.rust-lang.org/reference/items/generics.html#const-generics
- https://doc.rust-lang.org/std/ops/index.html
- https://blog.rust-lang.org/2023/12/21/async-fn-rpit-in-traits/

Verified against Rust 1.100.1 on 2026-12-03.
