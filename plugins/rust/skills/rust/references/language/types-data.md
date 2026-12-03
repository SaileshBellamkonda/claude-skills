# Types and data modeling

Structs, enums, newtypes, layout (`repr`), uninhabited and zero-sized types, numeric conversions, and derives.

Applies to: Rust 1.85-1.100.1, edition 2024 (notes for 2021).

## Contents

- Defaults
- Structs and enums
- `#[non_exhaustive]`
- Newtypes and type aliases
- `repr` and layout
- Uninhabited and zero-sized types
- Niche optimization
- Numeric literals and conversions
- `Default` and derives
- Performance notes

## Defaults

- Model states with enums carrying data; make invalid states unrepresentable. Project conventions win.
- Newtype every domain identifier and unit (`UserId(u64)`, `Meters(f64)`); never pass bare `u64`s with meaning.
- Derive `Debug` on every type (public types: also `Clone`, `PartialEq`, `Eq`, `Hash`, `Default` where meaningful).
- Private fields plus constructors for types with invariants; public fields only for plain data.
- Mark public enums and structs that will grow `#[non_exhaustive]`.
- Lossless numeric conversion with `From`/`into`; fallible with `TryFrom`; `as` only for intended truncation or
  float/int bit-level work, with a comment.

## Structs and enums

```rust
#[derive(Debug, Clone, PartialEq)]
pub struct Point {
    pub x: f64,
    pub y: f64,
} // named fields

#[derive(Debug, Clone, Copy, PartialEq, Eq, Hash)]
pub struct Rgb(pub u8, pub u8, pub u8); // tuple struct

#[derive(Debug, Clone, Copy, PartialEq, Eq)]
pub struct Marker; // unit struct (zero-sized)

#[derive(Debug)]
pub enum Shape {
    Circle { center: Point, r: f64 },
    Rect(Point, Point),
    Empty,
}

impl Shape {
    pub fn area(&self) -> f64 {
        match self {
            Shape::Circle { r, .. } => std::f64::consts::PI * r * r,
            Shape::Rect(a, b) => ((b.x - a.x) * (b.y - a.y)).abs(),
            Shape::Empty => 0.0,
        }
    }
}
```

Use `Self { .. }` in constructors and struct update syntax `Point { x: 1.0, ..p }` for copies with changes.

## `#[non_exhaustive]`

On a public enum: downstream `match` must have a wildcard arm. On a struct: downstream cannot construct it with a
literal or destructure it exhaustively. Inside the defining crate it has no effect. Since 1.95, matching a
`#[non_exhaustive]` enum always reads its discriminant (closures may capture differently than before).

## Newtypes and type aliases

| Tool | Creates a new type? | Use for |
|---|---|---|
| `struct Id(u64);` | yes | type safety, orphan-rule workaround, hiding representation |
| `type Result<T> = std::result::Result<T, Error>;` | no (alias) | shortening long types |

Give newtypes the traits callers need (`Display`, `FromStr`, `From<inner>`); avoid `Deref` to the inner type unless
the newtype really is a smart pointer.

## `repr` and layout

| Attribute | Effect | When |
|---|---|---|
| default (`repr(Rust)`) | compiler may reorder fields; no stable layout | everything not crossing FFI |
| `repr(C)` | C field order and alignment | FFI structs/enums, stable layout |
| `repr(transparent)` | same layout/ABI as the single non-trivial field | FFI newtypes |
| `repr(u8)` ... `repr(i64)`, `repr(u128)`/`repr(i128)` (since 1.89) | enum discriminant type | FFI enums, compact tags |
| `repr(packed)` / `repr(packed(N))` | no padding; fields may be unaligned | wire formats; read fields via `&raw const` + `read_unaligned` |
| `repr(align(N))` | raise alignment | cache-line padding, SIMD |

`repr(transparent)` is stricter since 1.98: a `repr(C)` type, a type with private fields, or a `#[non_exhaustive]`
type no longer counts as an ignorable zero-sized field. Keep extra fields to `PhantomData` and `()`.

```rust
use std::marker::PhantomData;

#[repr(transparent)]
pub struct Handle<T> {
    raw: u32,
    _ty: PhantomData<T>,
}
```

## Uninhabited and zero-sized types

- Uninhabited: `!` (since 1.100), `enum Void {}` and `std::convert::Infallible` have no values; code after producing
  one is unreachable. `Result<T, !>` can only be `Ok`, and since 1.82 the `Err` arm may be omitted.
- Never type `!` (since 1.100): a real type in any position - `Result<T, !>`, `Option<!>`, `type Error = !`,
  `impl Trait for !`, `fn main() -> !`. `std::convert::Infallible` is now an alias of `!`, so one type, not two:
  `impl Shape for !` and `impl Shape for Infallible` conflict (E0119). Before 1.100 `!` is only a function return type;
  write `Infallible` (or an empty `enum`) in type positions.
- Never-type fallback is `!` on every edition (since 1.100): where inference has no other constraint, a diverging
  expression stays `!` instead of becoming `()`. Name the type when code assumed `()`
  (`run(|| -> () { panic!() })`, `f::<()>()?;`, `() = if c { Default::default() } else { return };`).
- Zero-sized types (`()`, unit structs, `PhantomData<T>`, `[T; 0]`) occupy no memory: `HashMap<K, ()>` is a set,
  `Vec<()>` never allocates.

```rust
use std::convert::Infallible;

pub fn parse_always(s: &str) -> Result<String, Infallible> {
    Ok(s.to_owned())
}

pub fn use_it() -> String {
    let Ok(v) = parse_always("x"); // irrefutable: Err is uninhabited
    v
}
```

Since 1.100 the same works with `!` directly, and `Infallible` converts to it for free:

```rust
use std::convert::Infallible;

pub fn never_fails(r: Result<u32, !>) -> u32 {
    let Ok(v) = r;
    v
}

pub fn absurd(e: Infallible) -> ! {
    e
}
```

## Niche optimization

`Option<&T>`, `Option<Box<T>>`, `Option<NonNull<T>>`, `Option<NonZero<u32>>`, `Option<char>`, `Option<bool>` are
the same size as the inner type; enums with spare bit patterns nest without extra tag bytes.

```rust
use std::mem::size_of;
use std::num::NonZero;

const _: () = assert!(size_of::<Option<&u8>>() == size_of::<&u8>());
const _: () = assert!(size_of::<Option<NonZero<u32>>>() == 4);
const _: () = assert!(size_of::<Option<Box<u8>>>() == size_of::<usize>());
```

## Numeric literals and conversions

- Unsuffixed integer literals default to `i32`, floats to `f64`, unless inference picks another type. Suffix when it
  matters: `1u64`, `2.0f32`, `1_000_000usize`.
- `as` between integers truncates or sign-extends silently; float -> int saturates (NaN -> 0); int -> float rounds.

| Need | Use |
|---|---|
| Widening, lossless | `u64::from(x)` / `x.into()` |
| Narrowing, checked | `u8::try_from(x)?` |
| Narrowing, clamped | `x.clamp(0, 255) as u8` (comment why) |
| Sign change, same width | `x.cast_signed()` / `x.cast_unsigned()` (since 1.87) |
| Integer to `bool` | `bool::try_from(n)` (since 1.95) |
| Overflow policy | `checked_*` (fallible), `saturating_*`, `wrapping_*`, `strict_*` (panics, since 1.91) |

```rust
pub fn to_port(n: i64) -> Result<u16, std::num::TryFromIntError> {
    u16::try_from(n)
}
```

Debug builds panic on arithmetic overflow; release builds wrap unless `overflow-checks = true` in the profile.

## `Default` and derives

- `#[derive(Default)]` on enums marks the default variant with `#[default]` (unit variants only).
- Derive order does not matter; derives are also reachable as `std::derive` / `core::derive` (since 1.96; the plain
  `#[derive]` from the prelude is the default spelling).
- `#[derive(PartialOrd, Ord)]` compares fields in declaration order and enum variants in declaration order; reorder
  fields or implement by hand when that is not the intended order. Keep `PartialOrd` consistent with `Ord` (since
  1.98 a derived `PartialOrd` alongside a derived `Ord` may use the `Ord` fast path).
- `#[derive(PartialEq)]` on floats is not `Eq`; use `f64::total_cmp` for sorting.
- `#[derive(Clone)]` on generic types adds `T: Clone` bounds even when not needed; hand-write when that is wrong
  (e.g. `Arc<T>` fields).

```rust
#[derive(Debug, Default, Clone, Copy, PartialEq, Eq, PartialOrd, Ord, Hash)]
pub enum Level {
    #[default]
    Info,
    Warn,
    Error,
}
```

## Performance notes

- Default `repr(Rust)` reorders fields to minimize padding; do not hand-order fields for size unless using `repr(C)`.
- Box large, rarely used enum variants so the enum stays small (`clippy::large_enum_variant`).
- `size_of` checks in `const _: () = assert!(..)` lock in the layout of hot types.
- Prefer `u32` indices over `usize` in large arrays of structs to halve memory on 64-bit targets.

## Sources

- https://doc.rust-lang.org/reference/items/structs.html
- https://doc.rust-lang.org/reference/items/enumerations.html
- https://doc.rust-lang.org/reference/type-layout.html
- https://doc.rust-lang.org/reference/attributes/type_system.html#the-non_exhaustive-attribute
- https://doc.rust-lang.org/reference/expressions/operator-expr.html#type-cast-expressions
- https://doc.rust-lang.org/std/convert/enum.Infallible.html
- https://doc.rust-lang.org/std/primitive.never.html
- https://doc.rust-lang.org/std/option/index.html#representation
- https://doc.rust-lang.org/stable/releases.html

Verified against Rust 1.100.1 on 2026-12-03.
