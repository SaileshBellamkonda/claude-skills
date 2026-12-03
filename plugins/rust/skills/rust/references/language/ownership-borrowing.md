# Ownership and borrowing

Moves, copies, borrows, drop order, and the standard ways to satisfy the borrow checker without fighting it.

Applies to: Rust 1.85-1.100.1, edition 2024 (notes for 2021).

## Contents

- Defaults
- Move, Copy, Clone
- Borrowing rules
- NLL, two-phase borrows, reborrowing
- Partial moves and split borrows
- Drop order
- `mem::take`, `replace`, `swap`
- Raw borrows
- Borrow-checker workarounds
- Performance notes

## Defaults

- Take `&T` / `&mut T` in parameters; take `T` only when the function stores or consumes it. Accept `&str`, `&[T]`,
  `&Path` rather than `&String`, `&Vec<T>`, `&PathBuf`. Project conventions win.
- Return owned values; return borrows only when tied to an input.
- `Clone` explicitly where ownership must be duplicated; do not clone to silence the borrow checker until scope
  narrowing and split borrows have been tried.
- Derive `Copy` only for small, plain-data types whose copies are semantically independent.

## Move, Copy, Clone

| Kind | Semantics | Typical types |
|---|---|---|
| Move (default) | bitwise transfer; source unusable afterwards (E0382) | `String`, `Vec<T>`, `Box<T>` |
| `Copy` | bitwise copy; source still usable; no `Drop` allowed | integers, `char`, `bool`, `&T`, small `#[derive(Clone, Copy)]` structs |
| `Clone` | explicit `.clone()`, may allocate | most owned types |

`Copy` requires every field to be `Copy` and the type to have no `Drop` impl. `&mut T` is never `Copy`.

## Borrowing rules

- Any number of `&T` OR exactly one `&mut T` at a time (E0499, E0502).
- A borrow may not outlive its referent (E0597, E0515, E0716).
- You cannot move out of a borrow (E0507); use `clone`, `mem::take`, or `Option::take`.
- While a value is borrowed you cannot move or assign it (E0505, E0506).

## NLL, two-phase borrows, reborrowing

- Non-lexical lifetimes: a borrow ends at its last use, not at the end of the scope.
- Two-phase borrows: `v.push(v.len())` compiles because the `&mut v` is reserved, then activated after the argument
  `v.len()` is evaluated.
- Reborrowing: passing `&mut *r` (or `r` where `&mut T` is expected) creates a shorter borrow, so `r` is usable again
  after the call. Generic `T` parameters do not trigger implicit reborrow; write `&mut *r` explicitly.

```rust
pub fn fill(buf: &mut Vec<u8>) {
    push_one(buf); // implicit reborrow of `buf`
    push_one(buf); // still usable
    buf.push(buf.len() as u8); // two-phase borrow
}

fn push_one(v: &mut Vec<u8>) {
    v.push(1);
}
```

## Partial moves and split borrows

- Moving a field out of a struct (not behind a reference) leaves the rest usable; the whole struct is not.
- Borrow disjoint fields separately: `let (a, b) = (&mut s.a, &mut s.b);` works; calling `&mut self` methods twice
  does not, because a method borrows all of `self`.
- Disjoint slices: `split_at_mut`, `split_first_mut`, `chunks_mut`, or `get_disjoint_mut` (since 1.86).

```rust
fn main() {
    let mut v = [1, 2, 3, 4];
    if let Ok([a, b]) = v.get_disjoint_mut([0, 3]) {
        std::mem::swap(a, b);
    }
    assert_eq!(v, [4, 2, 3, 1]);
}
```

## Drop order

- Locals drop in reverse declaration order; struct fields drop in declaration order; tuple and array elements in
  order. Temporaries drop at the end of the enclosing statement unless lifetime-extended (`let x = &temp();`).
- `let _ = expr;` drops the value immediately; `let _guard = expr;` keeps it to end of scope. Use a named binding for
  RAII guards (locks, spans, timers).
- Edition 2024: temporaries in a block's tail expression drop before the block's locals, and `if let` scrutinee
  temporaries drop before `else` (see `references/versions/editions.md`). Code that relied on a lock guard living
  through `else` must bind it explicitly.

```rust
struct Noisy(&'static str, std::rc::Rc<std::cell::RefCell<Vec<&'static str>>>);
impl Drop for Noisy {
    fn drop(&mut self) {
        self.1.borrow_mut().push(self.0);
    }
}

fn main() {
    let log = std::rc::Rc::new(std::cell::RefCell::new(Vec::new()));
    {
        let _a = Noisy("a", log.clone());
        let _b = Noisy("b", log.clone());
        let _ = Noisy("tmp", log.clone()); // dropped immediately
    }
    assert_eq!(*log.borrow(), ["tmp", "b", "a"]);
}
```

Since 1.100 `std::mem::DropGuard::new(value, f)` runs `f(value)` when dropped on any exit, including a panic;
`DropGuard::dismiss(guard)` disarms it and returns the value. `Box::map` / `Rc::map` / `Arc::map` (the closure takes
the value, or `&T` for `Rc` / `Arc`) reuse the allocation when the layouts match (and the `Rc` is unique);
`Box::take(b)` moves the value out and keeps the allocation as `Box<MaybeUninit<T>>`. Before 1.100: a local guard
struct with `Drop`; `Box::new(f(*b))`.

```rust
use std::cell::Cell;
use std::mem::DropGuard;
use std::rc::Rc;

pub fn busy_section(flag: &Cell<bool>, work: impl FnOnce()) {
    flag.set(true);
    let _reset = DropGuard::new(flag, |f| f.set(false)); // runs on return and on panic
    work();
}

pub fn widen(b: Box<u32>, r: Rc<u32>) -> (Box<u64>, Rc<u64>) {
    (Box::map(b, u64::from), Rc::map(r, |n| u64::from(*n)))
}
```

## `mem::take`, `replace`, `swap`

| Need | Use |
|---|---|
| Move out of `&mut T` leaving the default | `std::mem::take(&mut x)` (needs `Default`) |
| Move out leaving a given value | `std::mem::replace(&mut x, new)` |
| Exchange two places | `std::mem::swap(&mut a, &mut b)` |
| Move out of an `Option` field | `opt.take()`; conditional: `opt.take_if(..)` (since 1.80) |
| State-machine transition on `&mut self` | `match std::mem::replace(&mut self.state, State::Empty) { .. }` |

## Raw borrows

`&raw const place` / `&raw mut place` (since 1.82) create raw pointers without an intermediate reference. Use them for
`#[repr(packed)]` fields, uninitialized memory, and `static mut` (edition 2024 denies `&STATIC_MUT`). Before 1.82 use
`ptr::addr_of!` / `addr_of_mut!`.

```rust
#[repr(C, packed)]
pub struct Header {
    pub tag: u8,
    pub len: u32,
}

pub fn len_of(h: &Header) -> u32 {
    let p = &raw const h.len; // `&h.len` would be an unaligned reference (E0793)
    // SAFETY: `p` points into a live `Header`; read_unaligned tolerates the packed layout.
    unsafe { p.read_unaligned() }
}
```

## Borrow-checker workarounds

| Symptom | Default fix |
|---|---|
| Borrow held across a mutation | narrow the scope: compute into a local, end the borrow, then mutate |
| `&mut self` method while a field is borrowed | borrow fields directly, or make a free function taking the fields |
| Look up then insert in a map | entry API: `map.entry(k).or_insert_with(..)` / `or_default()` |
| Mutate element `i` while reading element `j` | indices, `split_at_mut`, or `get_disjoint_mut` (1.86) |
| Self-referential struct | store indices or offsets; `Pin` only when an API requires it |
| Graph / shared mutable state | arena + indices; `Rc<RefCell<T>>` single-threaded, `Arc<Mutex<T>>` across threads |
| Conditional return of a borrow from a loop (NLL limitation) | re-lookup after the loop, or `contains_key` check first |
| Closure needs to own captured data | `move` closure; clone `Arc` into a local before `move` |

```rust
use std::collections::HashMap;

pub fn count_words(text: &str) -> HashMap<&str, usize> {
    let mut counts = HashMap::new();
    for w in text.split_whitespace() {
        *counts.entry(w).or_default() += 1;
    }
    counts
}
```

## Performance notes

- Moves of large structs are `memcpy`s; box large values that move often (`Box<BigState>`), or pass by reference.
- `clone()` on `Arc`/`Rc` is a refcount bump, not a deep copy; `Arc::clone(&a)` makes that visible at the call site.
- Prefer `&[T]` / `&str` parameters: callers avoid allocation and the callee avoids a double indirection.
- `Cow<'_, str>` avoids allocating when most inputs pass through unchanged.

## Sources

- https://doc.rust-lang.org/book/ch04-00-understanding-ownership.html
- https://doc.rust-lang.org/reference/destructors.html
- https://doc.rust-lang.org/std/mem/index.html
- https://doc.rust-lang.org/std/primitive.slice.html#method.get_disjoint_mut
- https://doc.rust-lang.org/reference/expressions/operator-expr.html#raw-borrow-operators
- https://doc.rust-lang.org/edition-guide/rust-2024/temporary-tail-expr-scope.html

Verified against Rust 1.100.1 on 2026-12-03.
