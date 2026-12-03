# Patterns and control flow

`match`, binding modes, `let else`, let chains, guards, slice and range patterns, labeled blocks, and `cfg_select!`.

Applies to: Rust 1.85-1.100.1, edition 2024 (notes for 2021).

## Contents

- Defaults
- `match` and exhaustiveness
- Binding modes and 2024 reservations
- `let else`, `if let`, let chains
- Guards, including `if let` guards
- Range, slice, `@` and or-patterns
- `matches!` and `assert_matches!`
- Loops, labeled blocks, break with value
- `cfg_select!`
- Performance notes

## Defaults

- Prefer exhaustive `match` over `if`/`else` chains on enums; avoid `_ =>` on enums you own so new variants cause
  compile errors. Project conventions win.
- Early-return with `let else` instead of nesting; use let chains (edition 2024, since 1.88) to flatten
  `if let` pyramids.
- Use `matches!` for boolean tests and `assert_matches!` (since 1.96) in tests; gate both by MSRV.
- Keep guards side-effect free.

## `match` and exhaustiveness

- Every possible value must be covered (E0004); `let` patterns must be irrefutable (E0005).
- Arms are tried top to bottom; unreachable arms warn.
- Uninhabited variants may be omitted (since 1.82): `match r { Ok(v) => v }` for `Result<T, Infallible>`; since 1.100
  also for `Result<T, !>` (`Infallible` is an alias of `!`).
- `box` patterns no longer parse (removed in 1.100): match `*boxed` or `boxed.as_deref()`.
- Matching on references: `match &value { Variant(x) => .. }` binds `x` by reference (default binding mode).

## Binding modes and 2024 reservations

When a pattern matches through a reference without writing `&`, bindings default to `ref`/`ref mut`. Edition 2024
rejects `mut`, `ref`, `ref mut` and `&` patterns inside such an implicitly borrowing pattern (reserved for a future
design); write the fully explicit pattern or bind normally and copy.

| Pattern on `o: &Option<i32>` | 2021 | 2024 |
|---|---|---|
| `Some(x)` | `x: &i32` | `x: &i32` |
| `Some(mut x)` | `x: i32` (resets binding mode) | error |
| `&Some(mut x)` | `x: i32` | `x: i32` (explicit) |
| `Some(&x)` on `&Option<&i32>` | `x: i32` | error; use `&Some(&x)` |

```rust
pub fn bump(o: &Option<i32>) -> i32 {
    match o {
        &Some(mut x) => {
            x += 1;
            x
        }
        None => 0,
    }
}
```

## `let else`, `if let`, let chains

```rust
pub fn port(s: &str) -> Option<u16> {
    let Some((_, p)) = s.split_once(':') else {
        return None;
    };
    p.parse().ok()
}

pub fn admin_name(user: Option<(&str, bool)>) -> Option<&str> {
    // Let chains: edition 2024, since 1.88.
    if let Some((name, is_admin)) = user
        && is_admin
        && !name.is_empty()
    {
        Some(name)
    } else {
        None
    }
}
```

Fallback before 1.88 or in edition 2021: nested `if let`, or `match` with a guard. Let chains also work in `while`.
Since 1.100 closures capture variables used in `if let` more precisely (this may cause new borrow errors), and
`let ... else` respects a `macro_rules!` `$e:expr` as one grouped expression.

## Guards, including `if let` guards

```rust
pub enum Msg {
    Text(String),
    Code(u32),
}

pub fn describe(m: &Msg) -> String {
    match m {
        Msg::Code(c) if *c >= 500 => format!("server error {c}"),
        // `if let` guard (since 1.95): binds `n` only for this arm.
        Msg::Text(t) if let Ok(n) = t.parse::<u32>() => format!("numeric {n}"),
        Msg::Text(t) => format!("text {t}"),
        Msg::Code(c) => format!("code {c}"),
    }
}
```

Before 1.95: use a plain guard plus a re-parse in the arm, or a nested `match`.

## Range, slice, `@` and or-patterns

```rust
pub fn classify(n: u32) -> &'static str {
    match n {
        0 => "zero",
        1..10 => "small", // exclusive range pattern (since 1.80)
        10..=99 => "medium",
        _ => "large",
    }
}

pub fn head_tail(v: &[i32]) -> String {
    match v {
        [] => "empty".into(),
        [one] => format!("one: {one}"),
        [first, .., last] => format!("{first}..{last}"),
    }
}

pub fn bucket(n: i32) -> String {
    match n {
        small @ (1 | 2 | 3) => format!("tiny {small}"),
        big @ 100.. => format!("big {big}"),
        other => format!("{other}"),
    }
}
```

Bind a subslice with `rest @ ..`: `[first, rest @ ..]`.

## `matches!` and `assert_matches!`

```rust
use std::assert_matches;

pub fn is_vowel(c: char) -> bool {
    matches!(c, 'a' | 'e' | 'i' | 'o' | 'u')
}

#[test]
fn parses() {
    // `assert_matches!` (since 1.96) is not in the prelude; import it.
    assert_matches!("42".parse::<u8>(), Ok(n) if n > 40);
}
```

`assert_matches!` prints the actual value on failure; before 1.96 use `assert!(matches!(..), "{:?}", value)`.

## Loops, labeled blocks, break with value

```rust
pub fn first_negative(rows: &[Vec<i32>]) -> Option<(usize, usize)> {
    'outer: for (r, row) in rows.iter().enumerate() {
        for (c, &v) in row.iter().enumerate() {
            if v < 0 {
                return Some((r, c));
            }
            if v == i32::MAX {
                continue 'outer;
            }
        }
    }
    None
}

pub fn retry() -> u32 {
    let mut n = 0;
    let found = loop {
        n += 1;
        if n * n > 50 {
            break n; // `loop` evaluates to the break value
        }
    };
    let checked = 'check: {
        if found % 2 == 0 {
            break 'check found / 2; // labeled block (since 1.65)
        }
        found
    };
    checked
}
```

## `cfg_select!`

`cfg_select!` (since 1.95) picks the first arm whose cfg predicate holds; `_` is the fallback. It works in item and
expression position and replaces the `cfg-if` crate. Arms after an always-true predicate trigger the
`unreachable_cfg_select_predicates` lint.

```rust
cfg_select! {
    unix => {
        pub fn line_ending() -> &'static str { "\n" }
    }
    windows => {
        pub fn line_ending() -> &'static str { "\r\n" }
    }
    _ => {
        pub fn line_ending() -> &'static str { "\n" }
    }
}

pub fn word_bytes() -> usize {
    cfg_select! {
        target_pointer_width = "64" => 8,
        _ => 4,
    }
}
```

Before 1.95: `cfg-if::cfg_if!`, or paired `#[cfg(unix)]` / `#[cfg(not(unix))]` items. `cfg(true)` / `cfg(false)`
literals are accepted since 1.88.

## Performance notes

- `match` on integers and fieldless enums compiles to jump tables or binary search; order arms for readability, not
  speed.
- Slice patterns and `let else` add no runtime cost beyond the length check.
- `matches!` expands to a `match`; it is as fast as hand-written code.

## Sources

- https://doc.rust-lang.org/reference/patterns.html
- https://doc.rust-lang.org/reference/expressions/match-expr.html
- https://doc.rust-lang.org/reference/expressions/if-expr.html
- https://doc.rust-lang.org/reference/statements.html#let-else-statements
- https://doc.rust-lang.org/edition-guide/rust-2024/match-ergonomics.html
- https://doc.rust-lang.org/std/macro.cfg_select.html
- https://doc.rust-lang.org/std/macro.assert_matches.html

Verified against Rust 1.100.1 on 2026-12-03.
