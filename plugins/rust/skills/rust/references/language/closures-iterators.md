# Closures and iterators

Closure traits and captures, async closures, iterator adaptors and collection targets, and when a loop is clearer.

Applies to: Rust 1.85-1.100.1, edition 2024 (notes for 2021).

## Contents

- Defaults
- `Fn`, `FnMut`, `FnOnce`
- Captures and `move`
- Returning and storing closures
- Async closures
- Iterator essentials
- `collect` targets
- Newer adaptors and slice helpers
- Loop or iterator?
- Performance notes

## Defaults

- Accept closures as `impl Fn(..)` / generic `F: FnMut(..)`; ask for the weakest trait the body needs (`FnOnce` >
  `FnMut` > `Fn` in what callers can pass). Project conventions win.
- Return closures as `impl Fn(..)`; box (`Box<dyn Fn(..) + Send>`) only to store heterogeneous closures.
- Use iterator chains for map/filter/fold pipelines; use a `for` loop when the body has early returns, `?`, or
  several mutations.
- Take `impl IntoIterator<Item = T>` in APIs instead of `&Vec<T>` or a concrete iterator type.

## `Fn`, `FnMut`, `FnOnce`

| Trait | Body may | Callable | Typical consumer |
|---|---|---|---|
| `FnOnce` | move captured values out | once | `Option::map`, `thread::spawn` |
| `FnMut` | mutate captured state | many times, needs `&mut` | `Iterator::for_each`, `retain` |
| `Fn` | only read captures | many times, shared | callbacks shared across threads |

Every `Fn` is `FnMut`, every `FnMut` is `FnOnce`. Plain `fn` items and non-capturing closures coerce to `fn` pointers.

## Captures and `move`

- Closures capture by the least needed mode (shared ref, mutable ref, or move) per variable.
- Edition 2021+: closures capture disjoint field paths (`s.name`), not all of `s`, so another field stays usable.
- Since 1.100 a closure capturing inside an `if let` captures more precisely, which can surface new borrow errors.
- `move` forces by-value capture of everything used; required for `thread::spawn` and `tokio::spawn`. To move a
  clone, clone into a local first.

```rust
use std::sync::Arc;
use std::thread;

pub fn spawn_workers(shared: Arc<Vec<u32>>) -> Vec<thread::JoinHandle<u32>> {
    (0..4)
        .map(|i| {
            let data = Arc::clone(&shared); // clone, then move the clone
            thread::spawn(move || data.iter().skip(i).step_by(4).sum())
        })
        .collect()
}

pub struct Config {
    pub name: String,
    pub retries: u32,
}

pub fn disjoint(cfg: &mut Config) {
    let mut bump = || cfg.retries += 1; // captures only `cfg.retries` (edition 2021+)
    let n = cfg.name.len(); // fine: different field
    bump();
    let _ = n;
}
```

## Returning and storing closures

```rust
pub fn adder(n: i32) -> impl Fn(i32) -> i32 {
    move |x| x + n
}

pub struct Hooks {
    handlers: Vec<Box<dyn Fn(&str) + Send + Sync>>,
}

impl Hooks {
    pub fn on(&mut self, f: impl Fn(&str) + Send + Sync + 'static) {
        self.handlers.push(Box::new(f));
    }
    pub fn fire(&self, ev: &str) {
        self.handlers.iter().for_each(|h| h(ev));
    }
}
```

## Async closures

`async |x| { .. }` (since 1.85) returns a future that may borrow from the closure's captures. Bound them with
`AsyncFn`, `AsyncFnMut`, `AsyncFnOnce` (in the prelude since 1.85).

```rust
pub async fn retry<F>(mut op: F, times: u32) -> Result<u32, String>
where
    F: AsyncFnMut() -> Result<u32, String>,
{
    let mut last = Err("never ran".to_string());
    for _ in 0..times {
        last = op().await;
        if last.is_ok() {
            break;
        }
    }
    last
}

pub async fn demo() -> Result<u32, String> {
    let mut calls = 0;
    retry(async || { calls += 1; if calls < 3 { Err("busy".into()) } else { Ok(calls) } }, 5).await
}
```

Before 1.85: `F: FnMut() -> Fut, Fut: Future<Output = T>` with a closure returning `async move { .. }` (the future
cannot borrow from the closure).

## Iterator essentials

| Goal | Adaptor |
|---|---|
| Transform / filter | `map`, `filter`, `filter_map`, `flat_map`, `flatten` |
| Index | `enumerate`; positions: `position`, `rposition` |
| Pairs | `zip`, `std::iter::zip(a, b)`, `chain` |
| Windows of a slice | `windows(n)`, `chunks(n)`, `chunks_exact(n)` |
| Stop early | `take_while`, `map_while`, `find`, `find_map`, `any`, `all` |
| Fold | `sum`, `product`, `fold`, `reduce`, `max_by_key`, `min_by` |
| Fallible fold | `try_fold`, `try_for_each` |
| Debug a pipeline | `inspect` |
| Repeat | `iter::repeat_n(v, n)` (since 1.82); `iter::from_fn`, `iter::successors` |
| Build by index | `Vec::from_fn(n, \|i\| ..)` (since 1.100; before: `(0..n).map(f).collect()`), `array::from_fn` |

`iter()` yields `&T`, `iter_mut()` `&mut T`, `into_iter()` `T`. Arrays iterate by value with `for x in [1, 2, 3]`
(2021+); `Box<[T]>` does too in edition 2024; `Box<[T; N]>` implements `IntoIterator` since 1.99.

## `collect` targets

```rust
use std::collections::{BTreeMap, HashSet};

pub fn demo(words: &[&str]) -> (Vec<String>, HashSet<usize>, BTreeMap<usize, Vec<String>>, String) {
    let upper: Vec<String> = words.iter().map(|w| w.to_uppercase()).collect();
    let lens: HashSet<usize> = words.iter().map(|w| w.len()).collect();
    let mut by_len: BTreeMap<usize, Vec<String>> = BTreeMap::new();
    for w in words {
        by_len.entry(w.len()).or_default().push(w.to_string());
    }
    let joined: String = words.iter().flat_map(|w| w.chars().take(1)).collect();
    (upper, lens, by_len, joined)
}

pub fn split_parse(items: &[&str]) -> Result<(Vec<u32>, Vec<u32>), std::num::ParseIntError> {
    let nums: Vec<u32> = items.iter().map(|s| s.parse()).collect::<Result<_, _>>()?;
    // Tuples of collections (since 1.85): one pass, two outputs.
    let (even, odd): (Vec<u32>, Vec<u32>) = nums.iter().map(|&n| (n * 2, n * 2 + 1)).collect();
    Ok((even, odd))
}
```

`partition` splits by predicate; `unzip` splits pairs (older alternative to tuple `collect`).

## Newer adaptors and slice helpers

| API | Since | Use |
|---|---|---|
| `Vec::extract_if(range, pred)`, `LinkedList::extract_if` | 1.87 | remove-and-yield matching items |
| `HashMap` / `HashSet::extract_if(pred)` | 1.88 | same for hash collections |
| `BTreeMap` / `BTreeSet::extract_if(range, pred)` | 1.91 | same for ordered collections |
| `<[T]>::as_chunks::<N>()` | 1.88 | `(&[[T; N]], &[T])`: fixed-size chunks + remainder |
| `<[T]>::array_windows::<N>()` | 1.94 | overlapping `&[T; N]` windows |
| `Peekable::next_if_map` | 1.94 | consume next item only if a mapping succeeds |
| `iter::repeat_n` | 1.82 | `n` clones without `take` |

```rust
pub fn drain_negatives(v: &mut Vec<i32>) -> Vec<i32> {
    v.extract_if(.., |x| *x < 0).collect()
}

pub fn increasing(v: &[i32]) -> bool {
    v.array_windows().all(|[a, b]| a < b)
}

pub fn sum_pairs(v: &[u8]) -> u32 {
    let (pairs, rest) = v.as_chunks::<2>();
    pairs.iter().map(|[a, b]| u32::from(*a) + u32::from(*b)).sum::<u32>()
        + rest.iter().map(|&x| u32::from(x)).sum::<u32>()
}

pub fn leading_number(s: &str) -> Option<u32> {
    let mut it = s.chars().peekable();
    let mut n = None;
    while let Some(d) = it.next_if_map(|c| c.to_digit(10).ok_or(c)) {
        n = Some(n.unwrap_or(0) * 10 + d);
    }
    n
}
```

## Loop or iterator?

Choose a `for` loop when: the body uses `?` or `return`; it mutates several variables; it needs `break` with
complex state; or the chain would need `try_fold` gymnastics. Choose a chain when the pipeline is a pure transform.

## Performance notes

- Iterator chains compile to the same machine code as indexed loops and usually avoid bounds checks.
- `chunks_exact` / `as_chunks` give the optimizer fixed lengths and enable auto-vectorization; `chunks` has a
  variable last chunk.
- `collect::<Vec<_>>()` preallocates from `size_hint`; `filter` loses the exact hint. Use `Vec::with_capacity` +
  `extend` when you know the size.
- Avoid `collect` just to iterate again; pass the iterator on. Prefer `extend` over repeated `push` from iterators.

## Sources

- https://doc.rust-lang.org/std/ops/trait.Fn.html
- https://doc.rust-lang.org/std/ops/trait.AsyncFn.html
- https://doc.rust-lang.org/reference/types/closure.html
- https://doc.rust-lang.org/std/iter/trait.Iterator.html
- https://doc.rust-lang.org/std/primitive.slice.html#method.array_windows
- https://doc.rust-lang.org/std/vec/struct.Vec.html#method.extract_if
- https://doc.rust-lang.org/edition-guide/rust-2021/disjoint-capture-in-closures.html

Verified against Rust 1.100.1 on 2026-12-03.
