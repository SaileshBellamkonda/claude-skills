# Numerics: integers, floats, conversions

Overflow behaviour, explicit arithmetic families, bit operations, NonZero, float pitfalls and safe conversions.

Applies to: Rust 1.85-1.100.1, edition 2024 (APIs newer than 1.85 are tagged `(since 1.xx)`).

## Contents

- Overflow semantics
- Explicit arithmetic families
- Newer integer APIs
- Bit operations
- NonZero
- Floats
- Conversions
- Legacy items
- Performance notes
- Sources

## Overflow semantics

Plain `+ - * <<` overflow panics in debug builds and wraps in release unless `overflow-checks = true` in the profile
(`[profile.release] overflow-checks = true` for money/length/index arithmetic you cannot audit). Never rely on wrapping
by accident: write the intent with an explicit method. Division by zero and `MIN / -1` always panic; `abs()` of `MIN`
overflows. Constant expressions that overflow are compile errors (`arithmetic_overflow` lint).

## Explicit arithmetic families

Default: `checked_*` for untrusted or external values (returns `Option`), `saturating_*` for clamping counters,
`wrapping_*` for hashes/PRNGs/modular arithmetic, `overflowing_*` when you need the carry flag, `strict_*` to
assert "this must not overflow" (since 1.91).

| Family | Overflow result | Use |
|---|---|---|
| `checked_add` ... | `None` | parse/size/offset math from input |
| `saturating_add` ... | clamps at MIN/MAX | counters, UI sizes |
| `wrapping_add` ... | two's-complement wrap | hashing, ring indices |
| `overflowing_add` ... | `(value, bool)` | multi-word arithmetic |
| `strict_add` ... (since 1.91) | always panics (even in release) | invariants that must hold |
| `unchecked_add` | UB if it overflows (`unsafe`) | only with proof; measure first |

```rust
fn add_all(xs: &[u8]) -> Option<u8> {
    xs.iter().try_fold(0u8, |acc, &x| acc.checked_add(x))
}

fn main() {
    assert_eq!(add_all(&[100, 100]), Some(200));
    assert_eq!(add_all(&[200, 100]), None);
    let (a, b) = (250u8, 10u8);
    assert_eq!(a.saturating_add(b), 255);
    assert_eq!(a.wrapping_add(b), 4);
    assert_eq!(a.overflowing_add(b), (4, true));
    assert_eq!(a.strict_add(5), 255); // since 1.91; a.strict_add(b) would panic
}
```

## Newer integer APIs

| API | Since | Meaning |
|---|---|---|
| `isqrt()` / `checked_isqrt()` | 1.84 | integer square root (floor) |
| `midpoint(a, b)` | 1.85 floats/unsigned, 1.87 signed | overflow-free average |
| `unbounded_shl` / `unbounded_shr` | 1.87 | shift by any amount; result 0 (or sign) instead of overflow |
| `is_multiple_of(n)` | 1.87 (unsigned) | `n == 0` aware replacement for `x % n == 0` |
| `cast_signed()` / `cast_unsigned()` | 1.87 | same-width sign reinterpretation; replaces `as i8` |
| `div_ceil`, `next_multiple_of` | 1.73 | rounding up division/alignment |
| `checked_sub_signed` (+ `saturating_`/`wrapping_`/`overflowing_`) | 1.90 | `u32 - i32` |
| `strict_*` ops | 1.91 | panicking-always arithmetic |
| `carrying_add`, `borrowing_sub`, `carrying_mul` (unsigned) | 1.91 | multi-word bignum building blocks |
| `isolate_highest_one`, `isolate_lowest_one`, `highest_one`, `lowest_one`, `bit_width` | 1.97 | bit queries; `highest_one`/`lowest_one` return `Option<u32>` (index) |

```rust
fn main() {
    assert_eq!(99u32.isqrt(), 9);
    assert_eq!(1u32.unbounded_shl(40), 0); // `1u32 << 40` would panic in debug
    assert!(12u32.is_multiple_of(4));
    assert!(!5u32.is_multiple_of(0)); // never divides by zero
    assert_eq!(200u8.cast_signed(), -56);
    assert_eq!((-1i8).cast_unsigned(), 255);
    assert_eq!(5u32.checked_sub_signed(-3), Some(8));
    assert_eq!(7u32.div_ceil(2), 4);
    assert_eq!(5u8.carrying_add(250, true), (0, true)); // 5 + 250 + carry = 256
}
```

## Bit operations

`count_ones`, `leading_zeros`, `trailing_zeros`, `rotate_left`, `swap_bytes`, `to_be_bytes`/`from_le_bytes`: use the
explicit-endian byte conversions for wire formats, never `transmute` or `as` pointer casts.

```rust
fn main() {
    // (since 1.97) bit-width / highest and lowest set bit helpers.
    assert_eq!(0b0110_0100u8.isolate_highest_one(), 0b0100_0000);
    assert_eq!(100u8.bit_width(), 7);
    assert_eq!(100u8.highest_one(), Some(6));
    assert_eq!(u32::from_be_bytes([0, 0, 1, 0]), 256);
    assert_eq!(256u32.to_le_bytes(), [0, 1, 0, 0]);
}
```

## NonZero

`NonZero<T>` (generic since 1.79; `NonZeroU32` aliases remain) guarantees non-zero and gives `Option<NonZero<T>>` the same
size as `T`. Use it for IDs, counts and divisors that must never be 0.

```rust
use std::num::NonZero;

fn main() {
    let n = NonZero::new(5u32).expect("non-zero");
    assert_eq!(n.get(), 5);
    assert!(NonZero::new(0u32).is_none());
    assert_eq!(size_of::<Option<NonZero<u32>>>(), size_of::<u32>());
    // from_str_radix (since 1.98)
    assert_eq!(NonZero::<u8>::from_str_radix("ff", 16).unwrap().get(), 255);
}
```

## Floats

`f32`/`f64` follow IEEE 754: `NaN != NaN`, so floats are `PartialEq`/`PartialOrd` only, not `Eq`/`Ord`/`Hash`. Sort with
`total_cmp`; never compare computed floats with `==` (use an epsilon or ULP distance). `as` casts saturate and map NaN
to 0. Money: integers in minor units or a decimal crate, never floats.

```rust
const FLOORED: f64 = 2.7_f64.floor(); // const floor/ceil/round: since 1.90

fn main() {
    assert!(f64::NAN != f64::NAN);
    let mut v = [2.5, f64::NAN, -1.0];
    v.sort_by(f64::total_cmp); // NaN sorts last, deterministic
    assert_eq!(v[0], -1.0);
    assert_eq!(FLOORED, 2.0);
    assert_eq!(2.0_f64.mul_add(3.0, 1.0), 7.0); // fused, one rounding (const since 1.94)
    assert_eq!(f64::NAN as i32, 0);
    assert_eq!(-1.5_f64 as u8, 0); // saturating cast
    assert!((0.1 + 0.2 - 0.3_f64).abs() < f64::EPSILON);
    // algebraic_add/sub/mul/div/rem (since 1.98): fast-math style, compiler may reassociate.
    assert_eq!(1.5_f64.algebraic_add(2.0), 3.5);
}
```

`algebraic_*` let the compiler reassociate and vectorise float reductions, so the exact result may differ from the
source order: use only where rounding order is irrelevant, and measure. `f16`/`f128` are unstable.

## Conversions

Default: `From` for lossless (`u64::from(x_u32)`), `TryFrom` for fallible, `as` only for deliberate truncation, float
casts and enum-to-int, with a comment. `as` between integers silently truncates/wraps: `300i32 as u8 == 44`.

```rust
fn main() {
    assert_eq!(300i32 as u8, 44); // silent truncation
    assert!(u8::try_from(300i32).is_err());
    assert_eq!(u64::from(7u32), 7);
    assert_eq!(i64::from(true), 1);
    // bool: TryFrom<integer> (since 1.95): only 0 and 1.
    assert_eq!(bool::try_from(1u8), Ok(true));
    assert!(bool::try_from(2u8).is_err());
    // bool::toggle (since 1.100): in-place `*self = !*self`.
    let mut on = false;
    on.toggle();
    assert!(on);
    // TryFrom<char> for usize (since 1.94).
    assert_eq!(usize::try_from('a'), Ok(97));
    let idx: usize = usize::try_from(5u64).expect("fits");
    assert_eq!(idx, 5);
}
```

`usize` is 32 or 64 bit: `usize::try_from(u64)` for sizes read from files/network; `u64::from(usize)` is not
provided (use `as u64`, lossless on supported targets, or `try_from`).

## Legacy items

The legacy integer modules (`std::i32::MAX`, `std::u8::MIN`, ...) are deprecated (since 1.99): use the associated
constants `i32::MAX`, `u8::MIN`. `f64::EPSILON` and `std::f64::consts::PI` are the current spellings for floats.

## Performance notes

- Debug vs release overflow behaviour differs: test arithmetic edge cases explicitly, not only via release runs.
- Since 1.100 `Iterator::{min, max}(_by_key)` call different `Ord` methods: same result for a lawful `Ord`, but a type
  with an inconsistent `Ord`/`PartialOrd` may now pick a different element.
- `checked_*` in hot loops is usually cheap: measure before replacing with `wrapping_*`/`unchecked_*`.
- Prefer `u32`/`usize` indices; avoid float-to-int casts in inner loops when an integer pipeline exists.
- `i128`/`u128` are slower on most targets; use only when needed.

## Sources

- https://doc.rust-lang.org/std/primitive.u32.html
- https://doc.rust-lang.org/std/primitive.f64.html
- https://doc.rust-lang.org/std/num/struct.NonZero.html
- https://doc.rust-lang.org/reference/expressions/operator-expr.html#overflow
- https://doc.rust-lang.org/stable/releases.html

Verified against Rust 1.100.1 on 2026-12-03.
