# Idioms, patterns and anti-patterns

Newtype, typestate, builders, RAII guards, extension traits, `Cow`, error conversion and what to avoid.

Applies to: Rust 1.85-1.100.1, edition 2024. Defaults; project conventions win.

## Contents

- Newtype
- Typestate
- Builder with required fields
- RAII and drop guards
- Extension traits
- Cow and Default
- Error conversion with From
- Iterator-returning APIs and enums
- Parameter types
- Anti-patterns
- Sources

## Newtype

Wrap a primitive to give it a type, invariants and its own trait impls; zero runtime cost. Default for IDs, units and
validated strings. Keep the field private and validate in the constructor.

```rust
#[derive(Debug, Clone, Copy, PartialEq, Eq, Hash)]
pub struct UserId(u64);

#[derive(Debug, Clone, PartialEq, Eq)]
pub struct Email(String);

impl Email {
    pub fn parse(s: &str) -> Result<Self, &'static str> {
        if s.contains('@') { Ok(Self(s.to_owned())) } else { Err("missing @") }
    }
    pub fn as_str(&self) -> &str { &self.0 }
}

fn main() {
    let id = UserId(7);
    assert_eq!(id, UserId(7));
    assert_eq!(Email::parse("a@b").unwrap().as_str(), "a@b");
    assert!(Email::parse("nope").is_err());
}
```

Do not `Deref` a newtype to its inner type to inherit methods (see anti-patterns); implement `AsRef` and forward the few
methods you want. `#[repr(transparent)]` when the layout must match the inner type (FFI).

## Typestate

Encode state in a type parameter so invalid transitions do not compile. Use `PhantomData` for the marker; transitions
consume `self`.

```rust
use std::marker::PhantomData;

pub struct Closed;
pub struct Open;

pub struct Door<S> { _s: PhantomData<S> }

impl Door<Closed> {
    pub fn new() -> Self { Door { _s: PhantomData } }
    pub fn open(self) -> Door<Open> { Door { _s: PhantomData } }
}
impl Door<Open> {
    pub fn close(self) -> Door<Closed> { Door { _s: PhantomData } }
}

fn main() {
    let d = Door::new().open().close();
    // Door::new().close() does not compile: `close` exists only on Door<Open>.
    let _ = d;
}
```

Use typestate when misuse is costly and states are few; for many states or runtime-determined state use an enum.

## Builder with required fields

A typestate builder makes `build()` available only when required fields are set. For optional-only fields use the plain
consuming builder (`references/design/api-guidelines.md`).

```rust
use std::marker::PhantomData;

pub struct Missing;
pub struct Set;

pub struct ServerBuilder<A> { addr: Option<String>, workers: usize, _a: PhantomData<A> }
#[derive(Debug)]
pub struct Server { addr: String, workers: usize }

impl ServerBuilder<Missing> {
    pub fn new() -> Self { Self { addr: None, workers: 4, _a: PhantomData } }
    pub fn addr(self, a: impl Into<String>) -> ServerBuilder<Set> {
        ServerBuilder { addr: Some(a.into()), workers: self.workers, _a: PhantomData }
    }
}
impl<A> ServerBuilder<A> {
    pub fn workers(mut self, n: usize) -> Self { self.workers = n; self }
}
impl ServerBuilder<Set> {
    pub fn build(self) -> Server {
        Server { addr: self.addr.expect("set by typestate"), workers: self.workers }
    }
}

fn main() {
    let s = ServerBuilder::new().workers(2).addr("0.0.0.0:80").build();
    assert_eq!((s.addr.as_str(), s.workers), ("0.0.0.0:80", 2));
}
```

## RAII and drop guards

Tie cleanup to scope with a guard whose `Drop` undoes the action. `Drop` must not panic and cannot return errors:
expose an explicit `close()`/`commit()` for fallible cleanup and let `Drop` be the best-effort fallback.

Default for a one-off rollback (since 1.100): `std::mem::DropGuard::new(value, |v| cleanup(v))` runs the closure on
scope exit, early return or unwind; it derefs to `value`, and `DropGuard::dismiss(guard)` disarms it and returns the
value. Write the guard by hand (next example) when MSRV is below 1.100 or the guard needs a named type or methods.

```rust
use std::cell::Cell;
use std::mem::DropGuard;

fn main() {
    let busy = Cell::new(true);
    {
        let guard = DropGuard::new(&busy, |b| b.set(false));
        assert!(guard.get()); // Deref to the wrapped `&Cell`
    } // closure ran here
    assert!(!busy.get());

    busy.set(true);
    DropGuard::dismiss(DropGuard::new(&busy, |b| b.set(false))); // committed: closure never runs
    assert!(busy.get());
}
```

```rust
use std::cell::Cell;

struct Guard<'a> { flag: &'a Cell<bool>, armed: bool }

impl<'a> Guard<'a> {
    fn new(flag: &'a Cell<bool>) -> Self { flag.set(true); Self { flag, armed: true } }
    fn disarm(mut self) { self.armed = false; }
}
impl Drop for Guard<'_> {
    fn drop(&mut self) {
        if self.armed { self.flag.set(false); } // rollback unless committed
    }
}

fn main() {
    let busy = Cell::new(false);
    {
        let _g = Guard::new(&busy);
        assert!(busy.get());
    } // rolled back here, even on early return or panic unwinding
    assert!(!busy.get());
    Guard::new(&busy).disarm();
    assert!(busy.get());
}
```

Locks (`MutexGuard`), files, transactions and spans already follow this pattern: hold the guard in a named binding
(`let _g = ..`, never `let _ = ..`, which drops immediately). Edition 2024 drops tail-expression temporaries before locals.

## Extension traits

Add methods to a foreign type with a local trait plus a blanket impl; import the trait to use it.

```rust
pub trait StrExt {
    fn is_blank(&self) -> bool;
}
impl StrExt for str {
    fn is_blank(&self) -> bool { self.trim().is_empty() }
}

fn main() { assert!("  ".is_blank()); }
```

Name it `<Type>Ext`; seal it (`references/design/api-guidelines.md`) if downstream must not implement it.

## Cow and Default

`Cow<'a, str>` when most inputs pass through unchanged (`references/std/smart-pointers.md`); `Cow<'static, str>` for
fields that are usually literals. Derive `Default` and override with `Config { retries: 3, ..Default::default() }` (needs
visible fields; `#[non_exhaustive]` structs need a builder across crates). `default_field_values` is unstable: do not emit.

## Error conversion with From

Implement `From<SourceError> for MyError` and use `?`; `?` calls `From::from` on the error. Wrap with context instead of
discarding the source (`source()`); one `From` per source type.

```rust
use std::num::ParseIntError;

#[derive(Debug)]
enum AppError { Parse(ParseIntError), Negative(i64) }

impl From<ParseIntError> for AppError {
    fn from(e: ParseIntError) -> Self { Self::Parse(e) }
}

fn parse_positive(s: &str) -> Result<i64, AppError> {
    let n: i64 = s.trim().parse()?; // ParseIntError -> AppError
    if n < 0 { Err(AppError::Negative(n)) } else { Ok(n) }
}

fn main() {
    assert!(matches!(parse_positive("x"), Err(AppError::Parse(_))));
    assert!(matches!(parse_positive("-1"), Err(AppError::Negative(-1))));
    assert_eq!(parse_positive(" 5 ").unwrap(), 5);
}
```

## Iterator-returning APIs and enums

Return `impl Iterator<Item = T> + '_` to avoid allocating (`Box<dyn Iterator>` only when the concrete type varies at
runtime); accept `impl IntoIterator`. Model a closed set of variants as an `enum` and `match` exhaustively: the compiler
lists every site to update when a variant is added (no `_` arm for your own enums). Trait objects are for open sets.

## Parameter types

- `&[T]` over `&Vec<T>`; `&str` over `&String`; `Option<&T>` over `&Option<T>`; `&mut impl Write` for sinks.
- An enum over a `bool` parameter (`Mode::Strict` vs `true`); a struct for 5+ related arguments.
- Return owned values; borrow in the return type only when the lifetime is obvious from one input.

## Anti-patterns

| Anti-pattern | Instead |
|---|---|
| `.clone()` to silence the borrow checker | restructure borrows, split the struct, pass `&`, or use `Rc`/`Arc` deliberately |
| `Rc<RefCell<T>>` / `Arc<Mutex<T>>` everywhere | single owner + `&mut`, or message passing; keep interior mutability private (`references/std/smart-pointers.md`) |
| `Deref` to a field type to fake inheritance | composition, explicit forwarding, `AsRef` |
| Stringly typed APIs (`"fast"`, `"slow"`) | enum, newtype, or `FromStr` at the boundary |
| Boolean parameters (`new(true, false)`) | enums or a builder |
| `unwrap()`/`expect()` on input-dependent values | `?` with a typed error; `expect` only for provable invariants with the reason |
| Over-generic code (`T: Into<Into<..>>`) | concrete types; generics when two callers need them |
| `Box<dyn Trait>` for a closed set | an enum |
| `Vec<Box<dyn Error>>` public error API | a typed error enum |
| `mem::forget` / `Box::leak` for convenience | own the value; leak only process-lifetime data |
| `#![allow(..)]` crate-wide to quiet lints | fix, or `#[expect(lint, reason = "..")]` (since 1.81) locally |
| `as` casts for conversions | `From`/`TryFrom` |
| Returning `&'static str` errors | typed errors with `Display` |

## Sources

- https://rust-lang.github.io/api-guidelines/
- https://doc.rust-lang.org/book/ch17-00-oop.html
- https://doc.rust-lang.org/std/ops/trait.Drop.html
- https://doc.rust-lang.org/stable/releases.html

Verified against Rust 1.100.1 on 2026-12-03.
