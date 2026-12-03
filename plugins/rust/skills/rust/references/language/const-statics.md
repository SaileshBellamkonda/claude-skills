# Constants, statics and const evaluation

`const` vs `static`, what `const fn` can do at each version, inline const blocks, global state without `static mut`,
and thread-locals.

Applies to: Rust 1.85-1.100.1, edition 2024 (notes for 2021).

## Contents

- Defaults
- `const` vs `static`
- `const fn` capabilities by version
- Inline `const` blocks and compile-time assertions
- Global mutable state
- Lazy initialization
- Thread-locals
- Performance notes

## Defaults

- `const` for values (inlined at each use); `static` only when one address is needed (FFI, large tables, interior
  mutability through atomics or `Mutex`). Project conventions win.
- Never write `static mut` in new code; use atomics, `Mutex`/`RwLock`, `OnceLock`, or `LazyLock`.
- Make pure helpers `const fn` when it costs nothing; it lets callers compute at compile time.
- Check invariants at compile time with `const { assert!(..) }` instead of runtime checks or crates.
- Never put interior-mutable types (`AtomicU32`, `Cell`, `Mutex`) in a `const`: each use is a fresh copy.

## `const` vs `static`

| | `const` | `static` |
|---|---|---|
| Storage | none; value inlined per use | one memory location, `'static` lifetime |
| Address identity | not guaranteed | stable |
| Interior mutability | wrong (each use copies; `const_item_interior_mutations` warns, since 1.93) | correct (`static X: AtomicU32`) |
| Drop | value dropped at each use | never dropped |
| Generic / associated | yes (`impl T { const N: usize = 4; }`) | no generic statics |
| Type annotation | required | required |

```rust
use std::sync::atomic::{AtomicU64, Ordering};

pub const MAX_RETRIES: u32 = 5;
pub static REQUESTS: AtomicU64 = AtomicU64::new(0);

pub fn record() -> u64 {
    REQUESTS.fetch_add(1, Ordering::Relaxed) + 1
}
```

## `const fn` capabilities by version

| Capability | Since |
|---|---|
| `if`, `match`, `loop`, `while`, `let` bindings | 1.46 |
| `panic!` / `assert!` in const | 1.57 |
| Trait bounds on generic `const fn` (`T: Copy`), `fn` pointers, `dyn` | 1.61 |
| Inline `const { .. }` blocks | 1.79 |
| Float arithmetic | 1.82 |
| `&mut` references, `*mut`, `&Cell`, references to statics in const | 1.83 |
| `f32`/`f64::floor`, `ceil`, `round`, `trunc` | 1.90 |
| `TypeId::of` | 1.91 |
| `f32`/`f64::mul_add` | 1.94 |
| `bool::toggle`, `mem::conjure_zst`, `UnsafeCell::replace` / `as_ref_unchecked` / `as_mut_unchecked` | 1.100 |
| Calling trait methods (`const` traits) | unstable |
| `const` heap allocation (`Vec::new_in`), `DropGuard::new` | unstable |
| Heap allocation, I/O | never |

Many std methods become const-stable over time; check the method's "const since" note in the std docs before
relying on it at an older MSRV.

```rust
pub const fn kib(n: usize) -> usize {
    n * 1024
}

pub const fn fill_table() -> [u8; 16] {
    let mut t = [0u8; 16];
    let mut i = 0;
    while i < t.len() {
        t[i] = (i * 3) as u8;
        i += 1;
    }
    t
}

pub static TABLE: [u8; 16] = fill_table();
pub const BUF: [u8; kib(1)] = [0; kib(1)];
pub const HALF: f64 = 2.5f64.floor() / 2.0; // const float ops (since 1.82 / 1.90)
```

## Inline `const` blocks and compile-time assertions

```rust
use std::mem::size_of;

pub struct Packet {
    pub id: u32,
    pub len: u16,
    pub flags: u16,
}

const _: () = assert!(size_of::<Packet>() == 8, "Packet layout changed");

pub fn header_words<T>() -> usize {
    const { assert!(size_of::<T>() % 4 == 0, "T must be 4-byte multiple") }; // checked per instantiation
    size_of::<T>() / 4
}

pub fn empty_vecs() -> [Vec<String>; 3] {
    [const { Vec::new() }; 3] // array repeat of a non-Copy value
}
```

A failing `const` assertion inside a generic function errors only when the function is instantiated with a bad type
(post-monomorphization), so it surfaces in `cargo build`, not always in `cargo check`:

```rust,compile_fail,E0080
pub fn header_words<T>() -> usize {
    const { assert!(std::mem::size_of::<T>() % 4 == 0) };
    std::mem::size_of::<T>() / 4
}

pub fn bad() -> usize {
    header_words::<u8>()
}
```

## Global mutable state

Edition 2024 denies references to `static mut` (`static_mut_refs`; warn in 2021). Replacements:

| Need | Use |
|---|---|
| Counter / flag | `static X: AtomicUsize` / `AtomicBool` |
| Shared mutable data | `static X: Mutex<T>` (`Mutex::new` is `const`) |
| Set once at startup | `static X: OnceLock<T>` |
| Computed on first use | `static X: LazyLock<T>` (since 1.80) |
| Per-thread state | `thread_local!` |
| FFI symbol that C writes | `static mut` accessed only via `&raw mut X` / `&raw const X` (since 1.82) |

```rust
use std::collections::HashMap;
use std::sync::{LazyLock, Mutex, OnceLock};

static CONFIG: OnceLock<String> = OnceLock::new();
static REGISTRY: Mutex<Vec<&'static str>> = Mutex::new(Vec::new());
static DEFAULTS: LazyLock<HashMap<&'static str, u32>> =
    LazyLock::new(|| HashMap::from([("timeout", 30), ("retries", 3)]));

pub fn init(cfg: String) {
    CONFIG.set(cfg).expect("init called twice");
}

pub fn register(name: &'static str) {
    REGISTRY.lock().expect("registry poisoned").push(name);
}

pub fn timeout() -> u32 {
    DEFAULTS["timeout"]
}
```

```rust,compile_fail
static mut COUNT: u32 = 0;

pub fn count_ref() -> &'static u32 {
    unsafe { &COUNT } // edition 2024: error (static_mut_refs is deny)
}
```

## Lazy initialization

| Type | Thread-safe | Since | Notes |
|---|---|---|---|
| `OnceCell<T>` / `OnceLock<T>` | no / yes | 1.70 | `get_or_init`, `set`, `get`; `OnceLock::wait` (1.86) blocks until set |
| `LazyCell<T, F>` / `LazyLock<T, F>` | no / yes | 1.80 | init closure fixed at construction |
| `LazyLock::get` / `get_mut` / `force_mut` | - | 1.94 | inspect without forcing; mutate after init |
| `From<T> for LazyLock` / `LazyCell` | - | 1.96 | pre-initialized lazy value |

A panicking `LazyLock` initializer poisons it: later accesses panic too.

## Thread-locals

```rust
use std::cell::{Cell, RefCell};

thread_local! {
    static DEPTH: Cell<u32> = const { Cell::new(0) };
    static SCRATCH: RefCell<Vec<u8>> = const { RefCell::new(Vec::new()) };
}

pub fn enter() -> u32 {
    DEPTH.update(|d| d + 1); // `LocalKey<Cell<T>>::update` (since 1.99)
    DEPTH.get()
}

pub fn with_scratch(n: usize) -> usize {
    SCRATCH.with_borrow_mut(|buf| {
        buf.resize(n, 0);
        buf.len()
    })
}
```

Before 1.99 write `DEPTH.set(DEPTH.get() + 1)`. Use `const { .. }` initializers when possible (cheaper access).
`LocalKey<Cell<T>>::get/set/take/replace` and `LocalKey<RefCell<T>>::with_borrow/with_borrow_mut` are stable since
1.73. Destructors of thread-locals may not run on the main thread or on abnormal exit.

## Performance notes

- `const` values are inlined; a large `const` array used in many places may be duplicated. Use a `static` for big
  tables.
- `LazyLock` access is an atomic load after initialization; `OnceLock::get` likewise. For hot paths, copy the
  reference into a local.
- `const` thread-local initializers avoid lazy-init checks on every access.
- `Mutex` in a `static` serializes all callers; prefer atomics or sharding for hot counters.

## Sources

- https://doc.rust-lang.org/reference/items/constant-items.html
- https://doc.rust-lang.org/reference/items/static-items.html
- https://doc.rust-lang.org/reference/const_eval.html
- https://doc.rust-lang.org/reference/expressions/block-expr.html#const-blocks
- https://doc.rust-lang.org/std/sync/struct.LazyLock.html
- https://doc.rust-lang.org/std/sync/struct.OnceLock.html
- https://doc.rust-lang.org/std/thread/struct.LocalKey.html
- https://doc.rust-lang.org/edition-guide/rust-2024/static-mut-references.html

Verified against Rust 1.100.1 on 2026-12-03.
