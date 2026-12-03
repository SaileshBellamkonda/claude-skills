# Smart pointers and interior mutability

Box, Rc/Arc, Weak, Cell/RefCell, OnceCell/OnceLock, LazyCell/LazyLock, Cow, Pin, ManuallyDrop and custom allocators:
which to pick and how.

Applies to: Rust 1.85-1.100.1, edition 2024 (APIs newer than 1.85 are tagged `(since 1.xx)`).

## Contents

- Choosing a pointer
- Box
- Custom allocators (since 1.100)
- Rc, Arc and Weak
- Cell and RefCell
- OnceCell, OnceLock, LazyCell, LazyLock
- Interior mutability decision table
- Cow
- Pin and ManuallyDrop
- Cycles and leaks
- Sources

## Choosing a pointer

Default: plain ownership and `&`/`&mut`. Reach for a pointer only when ownership, size or sharing demands it.

| Need | Use |
|---|---|
| Heap allocation, single owner; recursive type; large value | `Box<T>` |
| Trait object owned | `Box<dyn Trait>` (add `+ Send` when crossing threads) |
| Shared ownership: single thread / across threads | `Rc<T>` / `Arc<T>` |
| Shared + mutated, single thread | `Rc<RefCell<T>>` (last resort) |
| Shared + mutated, threads | `Arc<Mutex<T>>` / `Arc<RwLock<T>>` (see `references/async/threads-sync.md`) |
| Non-owning back/parent link | `Weak<T>` |
| Maybe owned, maybe borrowed | `Cow<'a, T>` |
| Many short-lived allocations freed together (per request, per frame) | `Box`/`Vec` in an arena allocator (since 1.100) |
| Set once, then read | `OnceCell`/`OnceLock`; lazy global: `LazyLock` |

## Box

`Box<T>` is a unique owner. Use it for recursive types, to shrink large enum variants, and for `Box<dyn Trait>`.
`Box<T>` is `Send`/`Sync` when `T` is; moving out of a box with `*b` works (unlike other pointers).

```rust
#[derive(Debug)]
enum List {
    Cons(i32, Box<List>),
    Nil,
}

fn main() {
    let l = List::Cons(1, Box::new(List::Cons(2, Box::new(List::Nil))));
    assert!(matches!(l, List::Cons(1, _)));
    let shown: Vec<Box<dyn std::fmt::Debug>> = vec![Box::new(1), Box::new("two")];
    assert_eq!(format!("{shown:?}"), r#"[1, "two"]"#);
}
```

| API | Since | Use |
|---|---|---|
| `Box::new_uninit()` | 1.82 | `Box<MaybeUninit<T>>`, init in place (large values, avoids a stack copy) |
| `Box::new_zeroed()` | 1.92 | zero-filled `Box<MaybeUninit<T>>` |
| `Box::as_ptr(&b)` / `as_mut_ptr(&mut b)` | 1.98 | raw pointer without materialising a reference (aliasing-safe) |
| `Box::into_non_null(b)` / `from_non_null(p)` | 1.99 | `NonNull<T>` round trip; `from_non_null` is `unsafe` |
| `IntoIterator for Box<[T; N]>` and refs | 1.99 | iterate a boxed array by value / reference |
| `IntoIterator for Box<[T]>` | edition 2024 | boxed slice iterates by value |
| `Box::take(b)` | 1.100 | `(T, Box<MaybeUninit<T>>)`: move the value out, keep the allocation to reuse with `Box::write` |
| `Box::map(b, f)` | 1.100 | `FnOnce(T) -> U` over the boxed value, reusing the allocation when `T` and `U` have the same layout |
| `Box::new_in(x, a)` / `Box::allocator(&b)` | 1.100 | custom allocator, see the next section |

Upcasting `Box<dyn Sub>` to `Box<dyn Super>` works (trait upcasting, since 1.86). 1.100 generalised several `Box` impls
to any allocator, which can surface new "type annotations needed" errors: annotate the `Box<T>` type.

## Custom allocators (since 1.100)

Default: the global allocator (`#[global_allocator]`, binaries only). Use a custom `Allocator` for allocations freed
together (arena per request or frame), a fixed pool or shared-memory region, or metering one subsystem. Stable:
the `unsafe trait std::alloc::Allocator` (`allocate`, `deallocate`, optional `grow`/`shrink`), `Global`, `System`,
`AllocError`, and the allocator parameter of `Box<T, A>` and `Vec<T, A>` only (`new_in`, `with_capacity_in`,
`allocator`, `from_raw_in`, `into_raw_with_allocator`, ...). `&A` implements `Allocator` when `A` does: pass `&arena`.
Still unstable behind `allocator_ext` (E0658; do not emit): `Rc::new_in`, `Arc::new_in`, `VecDeque`/`HashMap`/
`BTreeMap` in an allocator, `Box::try_new_in`. Below MSRV 1.100 use `bumpalo`.

```rust
use std::alloc::{AllocError, Allocator, Layout};
use std::cell::{Cell, UnsafeCell};
use std::mem::MaybeUninit;
use std::ptr::NonNull;

const CAP: usize = 256;

/// Bump arena: allocation advances an offset, `deallocate` does nothing.
struct Arena {
    buf: UnsafeCell<[MaybeUninit<u8>; CAP]>,
    used: Cell<usize>,
}

// SAFETY: blocks never overlap (`used` only grows) and stay valid while the arena is borrowed.
unsafe impl Allocator for Arena {
    fn allocate(&self, layout: Layout) -> Result<NonNull<[u8]>, AllocError> {
        let base = self.buf.get().cast::<u8>();
        let start = (base as usize + self.used.get()).next_multiple_of(layout.align()) - base as usize;
        let end = start.checked_add(layout.size()).filter(|&e| e <= CAP).ok_or(AllocError)?;
        self.used.set(end);
        // SAFETY: `start..end` lies inside `buf`, so the pointer is in bounds and non-null.
        let ptr = unsafe { NonNull::new_unchecked(base.add(start)) };
        Ok(NonNull::slice_from_raw_parts(ptr, layout.size()))
    }

    unsafe fn deallocate(&self, _ptr: NonNull<u8>, _layout: Layout) {}
}

fn main() {
    let arena = Arena { buf: UnsafeCell::new([MaybeUninit::uninit(); CAP]), used: Cell::new(0) };
    let mut ids = Vec::with_capacity_in(8, &arena);
    ids.extend([1_u32, 2, 3]);
    let name = Box::new_in(String::from("scratch"), &arena);
    assert_eq!((ids.len(), name.len()), (3, 7));

    let mut big: Vec<u8, &Arena> = Vec::new_in(&arena);
    assert!(big.try_reserve(1024).is_err()); // exhausted: `AllocError` becomes `TryReserveError`
}
```

A bump arena never reuses freed space: size it for the whole batch and drop it as one unit. Prefer a maintained crate
(`bumpalo`, see `references/performance/optimization.md`) over a hand-written arena in production.

## Rc, Arc and Weak

`Rc` is not `Send`; `Arc` uses atomic counts. Clone with `Rc::clone(&x)` (cheap, signals intent). Shared data is
immutable unless wrapped; mutate through `Rc::get_mut`/`Arc::get_mut` (only when unique) or `make_mut` (clone-on-write).

```rust
use std::rc::{Rc, Weak};
use std::sync::Arc;

struct Node { parent: Weak<Node>, name: String }

fn main() {
    let mut data = Arc::new(vec![1, 2, 3]);
    let other = Arc::clone(&data);
    Arc::make_mut(&mut data).push(4); // clones because `other` exists
    assert_eq!((data.len(), other.len()), (4, 3));
    // unwrap_or_clone: take the value, cloning only if still shared.
    assert_eq!(Arc::unwrap_or_clone(data), vec![1, 2, 3, 4]);

    let root = Rc::new_cyclic(|me| Node { parent: me.clone(), name: "root".into() });
    assert_eq!((Rc::strong_count(&root), Rc::weak_count(&root)), (1, 1));
    assert!(root.parent.upgrade().is_some() && root.name == "root");
}
```

- `Weak::upgrade()` returns `Option<Rc<T>>`; hold the `Weak` for parent/observer links.
- `Rc::new_zeroed`/`Arc::new_zeroed` (+ `_slice`) are available since 1.92.
- `Rc::map(rc, |&T| -> U)` / `Arc::map` (since 1.100): derive a new `Rc<U>`/`Arc<U>`, reusing the allocation when the
  layout matches and the pointer is unique.
- `Rc<str>`/`Arc<[T]>` from `String`/`Vec` via `.into()`: no spare capacity. Pass `&T`; clone the `Arc` only where
  ownership must outlive the borrow.

## Cell and RefCell

`Cell<T>`: `get`/`set`/`replace`/`take`, no references handed out; for `Copy` or swap-style values. `RefCell<T>`:
runtime borrow check; `borrow()`/`borrow_mut()` panic on conflict, `try_borrow*` return `Result`. Not `Sync`.

```rust
use std::cell::{Cell, RefCell};

fn main() {
    let hits = Cell::new(0_u32);
    hits.update(|n| n + 1); // since 1.88: read-modify-write for Copy values
    assert_eq!(hits.get(), 1);

    let log = RefCell::new(vec!["a"]);
    let r1 = log.borrow();
    assert!(log.try_borrow_mut().is_err()); // would panic with borrow_mut()
    assert_eq!(r1.len(), 1);
}
```

Never hold a `RefCell` guard across a call that may re-borrow it, and never across `.await`. `LocalKey<Cell<T>>::update`
exists for thread-locals (since 1.99).

## OnceCell, OnceLock, LazyCell, LazyLock

Defaults: global lazily-initialised value -> `static X: LazyLock<T> = LazyLock::new(|| ..)`; set-once field ->
`OnceLock<T>` (threads) / `OnceCell<T>` (single thread). Initialisation runs once; a panic in the init closure poisons
a `LazyLock`. `LazyCell`/`LazyLock` are since 1.80; prefer them over the `lazy_static`/`once_cell` crates.

```rust
use std::cell::{LazyCell, OnceCell};
use std::sync::{LazyLock, OnceLock};

static CONFIG: LazyLock<Vec<&'static str>> = LazyLock::new(|| vec!["a", "b"]);
static NAME: OnceLock<String> = OnceLock::new();

fn main() {
    assert_eq!(CONFIG.len(), 2);
    assert_eq!(NAME.get_or_init(|| "x".into()), "x");
    assert!(NAME.set("y".into()).is_err()); // already set; OnceLock::wait (since 1.86) blocks until set

    let mut lazy = LazyCell::new(|| 5);
    *LazyCell::force_mut(&mut lazy) += 1; // get/get_mut/force_mut: since 1.94
    assert_eq!(*lazy, 6);

    assert_eq!(*LazyLock::<u32>::from(7), 7); // From<T>: since 1.96

    assert_eq!(OnceCell::<u8>::new().get_or_init(|| 1), &1);
}
```

## Interior mutability decision table

| Situation | Use |
|---|---|
| Single thread, `Copy` value | `Cell<T>` |
| Single thread, needs references | `RefCell<T>` |
| Threads, integers/flags | `AtomicBool` / `AtomicUsize` (since 1.95 `update`/`try_update` helpers) |
| Threads, complex state | `Mutex<T>` / `RwLock<T>` |
| Raw/unsafe | `UnsafeCell<T>` only (the one primitive; all others build on it) |

`UnsafeCell` (since 1.100) gained `unsafe fn replace(&self, v)`, `as_ref_unchecked()` and `as_mut_unchecked()`:
reference-returning shortcuts for `*cell.get()`; the caller upholds the aliasing rules.

## Cow

`Cow<'a, B>` is `Borrowed(&'a B)` or `Owned(B::Owned)`. Return it when the common path is zero-copy; `to_mut()`
clones on first write, `into_owned()` forces ownership.

```rust
use std::borrow::Cow;

fn normalize(s: &str) -> Cow<'_, str> {
    if s.contains(' ') { Cow::Owned(s.replace(' ', "_")) } else { Cow::Borrowed(s) }
}

fn main() {
    assert!(matches!(normalize("ab"), Cow::Borrowed(_)) && normalize("a b") == "a_b");
}
```

## Pin and ManuallyDrop

`Pin<P>` promises the pointee will not move (self-referential futures). Application code rarely names it: use
`Box::pin(fut)` / `std::pin::pin!(fut)` (no deref coercion, since 1.97) and `.await`; see
`references/async/async-fundamentals.md`.

`ManuallyDrop<T>` suppresses automatic drop; `ManuallyDrop::drop`/`take` are `unsafe`. Since 1.96, moving the wrapper
after dropping its `Box` content is no longer undefined behaviour; it has the layout of `T`.

## Cycles and leaks

- `Rc`/`Arc` cycles leak (counts never reach 0): break them with `Weak` for the back edge.
- `Box::leak(b)` returns `&'static mut T` for process-lifetime data (config, interned strings); treat it as gone.
  `mem::forget` is safe; leaks are not unsafety.
- Check leaks in tests with Miri/valgrind (see `references/testing/fuzzing-miri-sanitizers.md`).

## Sources

- https://doc.rust-lang.org/std/boxed/struct.Box.html
- https://doc.rust-lang.org/std/alloc/trait.Allocator.html
- https://doc.rust-lang.org/std/rc/struct.Rc.html
- https://doc.rust-lang.org/std/sync/struct.Arc.html
- https://doc.rust-lang.org/std/cell/index.html
- https://doc.rust-lang.org/std/sync/struct.LazyLock.html
- https://doc.rust-lang.org/std/mem/struct.ManuallyDrop.html
- https://doc.rust-lang.org/stable/releases.html

Verified against Rust 1.100.1 on 2026-12-03.
