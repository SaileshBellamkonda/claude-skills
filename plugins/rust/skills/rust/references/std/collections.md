# Collections and slices

Choosing and using Vec, VecDeque, HashMap/HashSet, BTreeMap/BTreeSet, BinaryHeap and slice APIs in current Rust.

Applies to: Rust 1.85-1.100.1, edition 2024 (APIs newer than 1.85 are tagged `(since 1.xx)`).

## Contents

- Choosing a collection
- Vec
- VecDeque
- HashMap and HashSet
- BTreeMap and BTreeSet
- BinaryHeap
- Slices
- Performance notes
- Sources

## Choosing a collection

Default: `Vec<T>`. Move off it only for a measured or structural reason; project conventions win.

| Need | Use | Why |
|---|---|---|
| Sequence, index, iterate, push/pop at end | `Vec<T>` | contiguous, cache friendly |
| FIFO queue, push/pop both ends | `VecDeque<T>` | O(1) at both ends (ring buffer) |
| Key lookup, order irrelevant | `HashMap<K, V>` / `HashSet<T>` | O(1) average |
| Sorted keys, range queries, deterministic iteration | `BTreeMap` / `BTreeSet` | ordered, `range()` |
| Priority queue (max first) | `BinaryHeap<T>` | `push`/`pop` O(log n) |
| Read-only after build | `Box<[T]>` / `Arc<[T]>` | no spare capacity |
| Few items, mostly inline | `smallvec`/`arrayvec` crate | see `references/performance/optimization.md` |

## Vec

Pre-size with `Vec::with_capacity(n)` when the length is known or estimable (growth is amortised, so this only avoids
reallocation); `reserve`/`shrink_to_fit` otherwise.

```rust
fn main() {
    let mut v: Vec<u32> = Vec::with_capacity(8);
    v.extend([5, 1, 4, 2, 3]);

    // pop_if (since 1.86): conditional pop of the last element.
    assert_eq!(v.pop_if(|x| *x == 3), Some(3));
    assert_eq!(v.pop_if(|x| *x > 100), None);

    // extract_if (since 1.87): remove and yield matching items; takes a range first.
    let evens: Vec<u32> = v.extract_if(.., |x| *x % 2 == 0).collect();
    assert_eq!(evens, [4, 2]);
    assert_eq!(v, [5, 1]);

    // push_mut (since 1.95): insert and get &mut to the new element.
    *v.push_mut(0) += 6;
    assert_eq!(v, [5, 1, 6]);

    // Vec::from_fn (since 1.100): build from an index-driven closure, like array::from_fn.
    assert_eq!(Vec::from_fn(4, |i| i * i), [0, 1, 4, 9]);
}
```

| API | Since | Use |
|---|---|---|
| `pop_if(pred)` | 1.86 | pop last only if predicate holds |
| `extract_if(range, pred)` | 1.87 | lazily remove and yield matches; if the iterator is dropped early, unvisited elements are kept |
| `push_mut(x)` / `insert_mut(i, x)` | 1.95 | insert and get `&mut T` to the new element |
| `into_raw_parts()` | 1.93 | `(*mut T, len, cap)`; caller owns the memory (FFI hand-off) |
| `into_parts()` / `from_parts(..)` | 1.99 | `NonNull<T>` flavour of the above; `from_parts` is `unsafe` |
| `Vec::from_fn(len, f)` | 1.100 | `f(index)` per element; replaces `(0..n).map(f).collect()` when the length is known |
| `Vec::new_in(a)` / `with_capacity_in(n, a)` / `allocator()` | 1.100 | `Vec<T, A: Allocator>` with a custom allocator |
| `from_raw_parts_in` / `from_parts_in` and `into_raw_parts_with_allocator` / `into_parts_with_allocator` | 1.100 | raw-parts round trip carrying the allocator (`from_*` are `unsafe`) |

- Since 1.100 `Vec<T> == Cow<[U]>` (and `&[T]`/`&mut [T]` against `Cow<[U]>`) compares directly; before, convert first.
- Allocators (since 1.100): only `Vec<T, A>` (and `Box<T, A>`) take a stable allocator; `VecDeque`, `HashMap`,
  `BTreeMap`, `Rc`/`Arc` allocator constructors are still unstable (E0658). For arenas and pools see
  `references/std/smart-pointers.md`. MSRV below 1.100: use a crate such as `bumpalo` instead.
- 1.100.1 fixes a 1.100.0 regression where some types stopped inferring as `Iterator`: update rather than annotate.
- `v[i]` panics out of range; `v.get(i)` returns `Option`.
- `swap_remove(i)` is O(1) but reorders; `remove(i)` is O(n).
- Grids: one `Vec<T>` indexed `row * width + col`, not `Vec<Vec<T>>`.

## VecDeque

Use for queues and sliding windows. Elements may be split across two slices: use `make_contiguous()` or `as_slices()`
before slice-only APIs.

```rust
use std::collections::VecDeque;

fn main() {
    let mut q: VecDeque<u32> = (1..=6).collect();

    // pop_front_if / pop_back_if (since 1.93).
    assert_eq!(q.pop_front_if(|x| *x == 1), Some(1));
    assert_eq!(q.pop_back_if(|x| *x == 9), None);

    // retain_back(len) (since 1.99): keep the LAST `len` elements (takes a count, not a predicate).
    q.retain_back(3);
    assert_eq!(q, [4, 5, 6]);
}
```

`retain_back` trims from the front (mirror of `truncate`); it takes no closure.

## HashMap and HashSet

Default hasher is SipHash with random keys: DoS resistant, not the fastest. Keep it for untrusted keys. For trusted,
hot, small keys swap the `BuildHasher` (a hasher crate; see `references/crates/utilities.md`) and measure.
Never rely on iteration order. Keys need `Eq + Hash`, and a key must not change while in the map.

```rust
use std::collections::HashMap;
use std::collections::hash_map::Entry;

fn main() {
    let mut counts: HashMap<&str, u32> = HashMap::new();
    for w in ["a", "b", "a"] {
        *counts.entry(w).or_insert(0) += 1; // one hash lookup, default-first idiom
    }
    assert_eq!(counts["a"], 2);

    // Entry match when the two cases differ.
    match counts.entry("c") {
        Entry::Occupied(mut o) => *o.get_mut() += 1,
        Entry::Vacant(v) => { v.insert(1); }
    }

    // insert_entry (since 1.83): insert and keep the occupied entry.
    let e = counts.entry("d").insert_entry(7);
    assert_eq!(*e.get(), 7);

    // get_disjoint_mut (since 1.86): several &mut at once; panics on duplicate keys.
    let [a, b] = counts.get_disjoint_mut(["a", "b"]);
    if let (Some(a), Some(b)) = (a, b) {
        std::mem::swap(a, b);
    }

    // extract_if (since 1.88): remove and yield matching entries (no range argument).
    let removed: Vec<(&str, u32)> = counts.extract_if(|_, v| *v > 5).collect();
    assert_eq!(removed, [("d", 7)]);
}
```

- `HashMap::with_capacity(n)` avoids rehashing.
- `get` takes any `Q` where `K: Borrow<Q>`: `HashMap<String, V>::get("x")` needs no allocation.
- `HashSet::extract_if` (since 1.88) mirrors the map version. Order is unspecified; use `BTreeMap` for stable output.

## BTreeMap and BTreeSet

Use when you need sorted iteration, `first_key_value`/`last_key_value`, or range queries. Keys need `Ord`; a
non-total `Ord` gives unspecified (not unsafe) behaviour.

```rust
use std::collections::BTreeMap;
use std::ops::Bound::{Excluded, Included};

fn main() {
    let mut m: BTreeMap<u32, &str> = (1..=6).map(|k| (k, "x")).collect();

    let mid: Vec<u32> = m.range(2..5).map(|(k, _)| *k).collect();
    assert_eq!(mid, [2, 3, 4]);
    assert_eq!(m.range((Excluded(2), Included(4))).count(), 2);

    // extract_if (since 1.91): range first, then predicate.
    let odd: Vec<u32> = m.extract_if(.., |k, _| k % 2 == 1).map(|(k, _)| k).collect();
    assert_eq!(odd, [1, 3, 5]);
    assert_eq!(m.first_key_value().map(|(k, _)| *k), Some(2));
}
```

BTree `Entry::insert_entry` and `VacantEntry::insert_entry` exist (since 1.92).

## BinaryHeap

Max-heap. Min-heap: wrap in `std::cmp::Reverse`. `into_sorted_vec()` sorts ascending; `peek()` is O(1);
`peek_mut()` re-sifts on drop.

```rust
use std::cmp::Reverse;
use std::collections::BinaryHeap;

fn main() {
    let mut h = BinaryHeap::new();
    for x in [5, 1, 8, 3] {
        h.push(Reverse(x));
    }
    assert_eq!(h.pop(), Some(Reverse(1)));
}
```

Equal elements pop in unspecified order; add a sequence number to the key for FIFO ties.

## Slices

Take `&[T]` / `&mut [T]` in parameters, not `&Vec<T>`. Default sort: `sort()` (stable) when equal-element order matters,
`sort_unstable()` otherwise (faster, no allocation); use `sort_by_key`/`sort_by_cached_key` for expensive keys.
Since 1.81 sorting may panic (or produce unspecified order) when `Ord` is not a total order; floats need `total_cmp`.

```rust
fn main() {
    let mut xs = [3.5_f64, 1.0, 2.0];
    xs.sort_by(f64::total_cmp); // floats are not Ord
    assert!(xs.is_sorted()); // since 1.82

    let v = [1, 3, 5, 7, 9];
    assert_eq!(v.binary_search(&7), Ok(3)); // requires sorted input
    assert_eq!(v.binary_search(&4), Err(2)); // insertion point
    assert_eq!(v.partition_point(|x| *x < 6), 3);

    // split_at_checked (since 1.80): no panic on a bad index.
    assert!(v.split_at_checked(9).is_none());
    let (l, r) = v.split_at_checked(2).unwrap();
    assert_eq!((l, r), (&v[..2], &v[2..]));

    // as_chunks (since 1.88): const-size chunks + remainder.
    let (pairs, rest) = v.as_chunks::<2>();
    assert_eq!(pairs, &[[1, 3], [5, 7]]);
    assert_eq!(rest, &[9]);

    // array_windows (since 1.94): const-size sliding windows, no slice-pattern boilerplate.
    let diffs: Vec<i32> = v.array_windows().map(|[a, b]| b - a).collect();
    assert_eq!(diffs, [2, 2, 2, 2]);

    // get_disjoint_mut (since 1.86): several &mut elements; Err on overlap or out of range.
    let mut w = [10, 20, 30];
    if let Ok([a, b]) = w.get_disjoint_mut([0, 2]) {
        std::mem::swap(a, b);
    }
    assert_eq!(w, [30, 20, 10]);

    // as_array (since 1.93): &[T] -> Option<&[T; N]>.
    let s: &[i32] = &v[..2];
    assert_eq!(s.as_array::<2>(), Some(&[1, 3]));
}
```

| API | Since | Notes |
|---|---|---|
| `split_at_checked` | 1.80 | `Option` instead of panic |
| `get_disjoint_mut([i, j])` | 1.86 | several `&mut` elements; errors on overlap/out of range |
| `as_chunks::<N>()` | 1.88 | replaces `array_chunks` (unstable) |
| `as_array::<N>()` | 1.93 | slice to array ref |
| `array_windows::<N>()` | 1.94 | `[T; N]` windows |
| `element_offset(&elem)` | 1.94 | index of a reference known to be inside the slice |

Prefer iterators and `get`/`first`/`last` over manual indexing; `copy_from_slice`/`fill`/`rotate_left` for in-place work.

## Performance notes

- Reuse buffers with `clear()` in loops; `select_nth_unstable` for medians/top-k instead of a full sort.
- Read-only map: a sorted `Vec` plus `binary_search` iterates faster.

## Sources

- https://doc.rust-lang.org/std/collections/index.html
- https://doc.rust-lang.org/std/vec/struct.Vec.html
- https://doc.rust-lang.org/std/collections/struct.VecDeque.html
- https://doc.rust-lang.org/std/primitive.slice.html
- https://doc.rust-lang.org/stable/releases.html

Verified against Rust 1.100.1 on 2026-12-03.
