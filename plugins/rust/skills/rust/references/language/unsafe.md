# Unsafe Rust

When `unsafe` is justified, how to scope and document it, raw pointers and provenance, newer unsafe-related APIs,
an audit checklist, and running Miri.

Applies to: Rust 1.85-1.100.1, edition 2024 (notes for 2021).

## Contents

- Defaults
- What `unsafe` unlocks
- `unsafe fn` vs `unsafe {}`
- Documentation convention
- Workspace policy
- Raw pointers and provenance
- Initialization: `MaybeUninit`
- Aliasing, `UnsafeCell`, `NonNull`
- Custom allocators (since 1.100)
- Newer unsafe-related APIs
- Deny-by-default lints
- Unsafe audit checklist
- Running Miri

## Defaults

- No `unsafe` unless a safe design is measurably too slow, or the task is FFI / hardware / an allocator. Project
  conventions win.
- Wrap each unsafe operation in the smallest `unsafe {}` block, inside a safe function that upholds the invariant.
- Every `unsafe {}` block has a `// SAFETY:` comment; every `unsafe fn` and `unsafe trait` has a `# Safety` doc
  section listing the caller's obligations (no length cap: an incomplete safety argument is worse than none).
- Prefer a vetted crate (`bytemuck`, `zerocopy`, `memchr`) over hand-written unsafe.
- Test every unsafe module under Miri.

## What `unsafe` unlocks

The five superpowers: (1) dereference raw pointers; (2) call `unsafe fn`s, including FFI functions; (3) access a
`static mut` or an `extern` static; (4) implement an `unsafe trait` (`Send`, `Sync`, `GlobalAlloc`, `Allocator`);
(5) read `union` fields. Plus unsafe attributes (`#[unsafe(no_mangle)]`, `#[unsafe(export_name)]`,
`#[unsafe(link_section)]`) and `unsafe extern` blocks. `unsafe` never turns off the borrow checker or type checking.

## `unsafe fn` vs `unsafe {}`

- `unsafe fn`: the caller must uphold a contract. In edition 2024 its body is not an implicit unsafe block:
  `unsafe_op_in_unsafe_fn` warns (E0133 as a warning) until each operation sits in `unsafe {}`.
- `unsafe {}`: the author asserts the contract holds here.
- Safe functions may contain unsafe blocks; that is the normal encapsulation pattern.

## Documentation convention

```rust
/// Returns the element at `idx` without bounds checking.
///
/// # Safety
///
/// `idx` must be less than `slice.len()`.
pub unsafe fn get_fast(slice: &[u32], idx: usize) -> u32 {
    // SAFETY: the caller guarantees `idx < slice.len()` (see `# Safety`).
    unsafe { *slice.get_unchecked(idx) }
}

pub fn last(v: &[u32]) -> Option<u32> {
    let i = v.len().checked_sub(1)?;
    // SAFETY: `i == v.len() - 1`, so `i < v.len()`.
    Some(unsafe { get_fast(v, i) })
}
```

## Workspace policy

Default policy (project conventions win):

```toml
[workspace.lints.rust]
unsafe_code = "deny"          # not "forbid": lets a reviewed module opt back in
unsafe_op_in_unsafe_fn = "warn"
```

A module that needs unsafe adds `#![allow(unsafe_code)]` at its top, next to a module doc explaining the invariant it
maintains. `forbid` cannot be overridden locally, so reserve it for crates that must never contain unsafe. `deny`
still catches `#[unsafe(no_mangle)]` and other unsafe attributes (consistently since 1.98).

## Raw pointers and provenance

- Pointers carry provenance (which allocation they may access) in addition to an address. Strict provenance APIs
  (since 1.84) keep that explicit: `ptr.addr()`, `ptr.with_addr(a)`, `ptr.map_addr(f)`, `ptr::without_provenance(a)`
  for address-only sentinels, and `expose_provenance` / `with_exposed_provenance` when integer round-trips are
  unavoidable.
- Avoid `usize as *const T`; prefer `with_addr` on a pointer that already has the right provenance.
- `ptr.add(n)` requires staying within (or one past) the same allocation; `wrapping_add` does not, but the result
  may not be dereferenced outside it.
- Use `read_unaligned` / `write_unaligned` for packed or byte-buffer data; `&raw const` / `&raw mut` (1.82) to take
  addresses without creating references.

## Initialization: `MaybeUninit`

Never create a reference to uninitialized memory, and never use `mem::uninitialized` or `mem::zeroed` for types with
invalid all-zero patterns (references, `NonNull`, `bool` arrays are fine only if zero is valid).

```rust
use std::mem::MaybeUninit;

pub fn squares() -> [u64; 8] {
    let mut buf = [const { MaybeUninit::<u64>::uninit() }; 8];
    for (i, slot) in buf.iter_mut().enumerate() {
        slot.write((i * i) as u64);
    }
    // SAFETY: every element was written in the loop above.
    buf.map(|s| unsafe { s.assume_init() })
}
```

Safer first: `std::array::from_fn(|i| (i * i) as u64)`. Slice helpers `<[MaybeUninit<T>]>::write_copy_of_slice`,
`assume_init_ref`, `assume_init_drop` are stable since 1.93.

## Aliasing, `UnsafeCell`, `NonNull`

- `&mut T` must be unique for its whole lifetime; `&T` must not observe mutation except through `UnsafeCell`.
  Casting `&T` to `&mut T` is UB (`invalid_reference_casting`, deny-by-default).
- All interior mutability (`Cell`, `RefCell`, `Mutex`, atomics) is built on `UnsafeCell`. Since 1.99 the contents of
  an `UnsafeCell` are guaranteed accessible without going through `get` (for example via a cast of `&UnsafeCell<T>`).
- `NonNull<T>`: non-null, covariant `*mut T`; use it in data structures, with `PhantomData<T>` when the structure owns
  `T`.
- `Box::into_non_null` / `Box::from_non_null` and `Vec::into_parts` / `Vec::from_parts` (since 1.99) hand out
  `NonNull` directly.
- Since 1.100 `UnsafeCell::{replace, as_ref_unchecked, as_mut_unchecked}` are `unsafe` accessors (no overlapping
  references, no races); before: `get()` plus a raw-pointer read, write or `&*`.

```rust
use std::marker::PhantomData;
use std::ptr::NonNull;

pub struct Owned<T> {
    ptr: NonNull<T>,
    _owns: PhantomData<T>, // tells drop check that `Owned` owns a `T`
}

impl<T> Owned<T> {
    pub fn new(v: T) -> Self {
        Owned { ptr: Box::into_non_null(Box::new(v)), _owns: PhantomData } // since 1.99
    }
    pub fn get(&self) -> &T {
        // SAFETY: `ptr` came from a live Box and is only freed in Drop.
        unsafe { self.ptr.as_ref() }
    }
}

impl<T> Drop for Owned<T> {
    fn drop(&mut self) {
        // SAFETY: `ptr` came from `Box::into_non_null` and is dropped exactly once.
        drop(unsafe { Box::from_non_null(self.ptr) });
    }
}
```

## Custom allocators (since 1.100)

`Allocator`, `AllocError`, `Global` and `System` are stable; only `Box` and `Vec` accept an allocator
(`Box::new_in`, `Vec::new_in`, `with_capacity_in`, `allocator`). `Rc`, `Arc` and the maps stay unstable. Implementing
`Allocator` is `unsafe`: blocks stay valid until deallocated, allocating methods and the allocator's drop never
unwind, and a clone must manage the same blocks. `&A` and `Box<A>` are allocators too. Before 1.100: `GlobalAlloc`
with `#[global_allocator]`, or an arena crate.

```rust
use std::alloc::{AllocError, Allocator, Layout};
use std::ptr::NonNull;

/// Forwarding wrapper: the place to add accounting or limits.
pub struct Tracked<A: Allocator>(pub A);

// SAFETY: every method forwards to the inner allocator, which upholds the contract; nothing unwinds.
unsafe impl<A: Allocator> Allocator for Tracked<A> {
    fn allocate(&self, layout: Layout) -> Result<NonNull<[u8]>, AllocError> {
        self.0.allocate(layout)
    }

    unsafe fn deallocate(&self, ptr: NonNull<u8>, layout: Layout) {
        // SAFETY: the caller passes a block currently allocated by `self` with `layout`.
        unsafe { self.0.deallocate(ptr, layout) }
    }
}
```

## Newer unsafe-related APIs

| API / feature | Since | Use |
|---|---|---|
| `hint::assert_unchecked(cond)` | 1.81 | promise `cond` to the optimizer (UB if false) |
| `ptr::fn_addr_eq` | 1.85 | compare fn pointers deliberately |
| `#[target_feature(enable = "..")]` on safe fns | 1.86 | callable safely from fns with the same features; `unsafe` elsewhere |
| Safe `std::arch` intrinsics in matching `#[target_feature]` fns | 1.87 | no `unsafe` per intrinsic |
| `#[unsafe(naked)]` + `naked_asm!` | 1.88 | functions with no prologue/epilogue |
| `<*const T>::as_ref_unchecked`, `<*mut T>::as_mut_unchecked` | 1.95 | pointer to reference when non-null is known |
| `mem::size_of_val_raw`, `align_of_val_raw`, `Layout::for_value_raw` | 1.99 | layout of a pointee without a reference |
| `core::ffi::VaList`, C-variadic definitions | 1.99 | see `references/language/ffi.md` |
| `mem::DropGuard::new(value, f)` / `dismiss` | 1.100 | run `f(value)` on drop (panic-safe cleanup); `dismiss` disarms |
| `mem::conjure_zst::<T>()` | 1.100 | `unsafe`: make a value of an inhabited zero-sized `T` |
| `extern "custom"` | 1.100 | naked asm entry points; see `references/language/ffi.md` |

## Deny-by-default lints

| Lint | Since deny | Catches |
|---|---|---|
| `invalid_reference_casting` | 1.73 | `&T as *const T as *mut T` then write |
| `dangerous_implicit_autorefs` | 1.89 | `(*raw_slice).len()` creating a hidden reference; write `raw_slice.len()` or `(&*raw_slice).len()` |
| `deref_nullptr` | 1.93 | dereferencing a literal null pointer |
| `static_mut_refs` | edition 2024 | `&STATIC_MUT` / `&mut STATIC_MUT` |
| `aligned_fields_in_packed` | 1.100 | `repr(align)` type nested in a `repr(packed)` type (was a hard error) |
| `undropped_manually_drops` | deny | `drop(ManuallyDrop<T>)`, and since 1.100 `drop_in_place`, never drops the `T` |

`dangling_pointers_from_locals` (warn, since 1.91) flags returning a pointer to a local; treat it as an error.
`repeated_reprs` (warn, since 1.100) flags a repeated `#[repr(..)]`; merge the hints.

## Unsafe audit checklist

1. Every `unsafe {}` block has a `// SAFETY:` comment naming the exact invariant and why it holds here.
2. Every `unsafe fn` / `unsafe trait` documents caller obligations in `# Safety`; every `unsafe impl` has `// SAFETY:`.
3. Provenance: pointers derive from the allocation they access; no integer-to-pointer casts without
   `with_exposed_provenance`; offsets stay in bounds.
4. Alignment: every dereference is aligned, or uses `read_unaligned` / `write_unaligned`; no references into packed
   fields.
5. Initialization: no reads of uninitialized memory; `assume_init` only after every byte is written; validity
   invariants respected (`bool` is 0/1, `char` is a scalar value, enums hold a valid discriminant).
6. Aliasing: no `&mut` overlapping any other live reference; mutation through `&T` only via `UnsafeCell`.
7. Lifetimes: returned references cannot outlive the allocation; no dangling pointers after `drop`, `Vec` growth, or
   `mem::forget`.
8. `Send` / `Sync` impls are justified by the type's synchronization, not by convenience.
9. Drop and panic safety: a panic in the middle (from user callbacks, `Clone`, `Drop`) leaves no double drop, no
   exposed uninitialized memory, and no broken invariant (guards that fix up state in `Drop`, e.g. `DropGuard`).
10. FFI boundary: correct ABI, `#[repr(C)]` types, ownership transfer documented, no unwinding into C
    (`extern "C"` aborts; use `"C-unwind"` only when the other side expects it).
11. Tests exercise the unsafe code under Miri (and sanitizers for FFI paths).

## Running Miri

Miri interprets MIR and reports undefined behavior (out-of-bounds, use-after-free, invalid values, aliasing
violations, data races, leaks). Nightly only.

```text
rustup +nightly component add miri
cargo +nightly miri test                   # whole suite (first run builds the Miri sysroot)
cargo +nightly miri test -p my-crate name  # one test
cargo +nightly miri test --target s390x-unknown-linux-gnu   # big-endian check
```

Useful `MIRIFLAGS`: `-Zmiri-strict-provenance` (integer-to-pointer casts become errors), `-Zmiri-tree-borrows` (Tree
Borrows model), `-Zmiri-disable-isolation` (host env/files/clock), `-Zmiri-many-seeds` (many scheduling seeds).

Skip Miri-hostile tests (FFI, heavy I/O, very slow loops) with `#[cfg_attr(miri, ignore)]`. Sanitizers, fuzzing and
Miri in CI: `references/testing/fuzzing-miri-sanitizers.md`.

## Sources

- https://doc.rust-lang.org/reference/unsafety.html
- https://doc.rust-lang.org/reference/behavior-considered-undefined.html
- https://doc.rust-lang.org/nomicon/
- https://doc.rust-lang.org/std/ptr/index.html#provenance
- https://doc.rust-lang.org/std/mem/union.MaybeUninit.html
- https://doc.rust-lang.org/std/cell/struct.UnsafeCell.html
- https://doc.rust-lang.org/edition-guide/rust-2024/unsafe-op-in-unsafe-fn.html
- https://github.com/rust-lang/miri

Verified against Rust 1.100.1 on 2026-12-03.
