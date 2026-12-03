# Data Parallelism

CPU-bound parallel loops and fork-join with rayon, when parallelism does not pay, and how to combine it with threads and
tokio.

Applies to: Rust 1.85-1.100.1, edition 2024. Crate: rayon 1.12.0 (MSRV 1.80).

## Contents

- Defaults
- Parallel iterators
- join and scope
- Thread pools
- Mixing with tokio
- When parallelism does not pay
- thread::scope for small fan-out
- Performance notes
- Sources

## Defaults

- Default: write the sequential iterator first, measure, then change `iter()` to `par_iter()` only if the loop is
  CPU-bound and large. Project conventions win.
- CPU-bound, data-parallel: rayon. I/O-bound or waiting: async (see `references/async/tokio.md`), not rayon.
- A handful of independent heavy jobs: `std::thread::scope` (no dependency; see `references/async/threads-sync.md`).
- Keep closures pure or write to disjoint data (`par_chunks_mut`); use `fold`/`reduce` instead of a shared `Mutex`.
- Use the global pool unless you need isolation, a different size, or thread naming/affinity.

## Parallel iterators

Add `use rayon::prelude::*;`. `par_iter()` / `par_iter_mut()` / `into_par_iter()` mirror the std iterator adapters
(`map`, `filter`, `sum`, `collect`, `any`, `all`, `find_any`, `min_by_key`, ...). Order is preserved by `collect` into
`Vec` (indexed iterators), but side effects run in arbitrary order. `find_any` is faster than `find_first` and returns
any match.

| Goal | Call |
| --- | --- |
| Sum / count / min / max | `sum()`, `count()`, `min()`, `max()`, `reduce(identity, op)` |
| Custom aggregate without locks | `fold(init, f).reduce(init, merge)` (per-thread accumulators, then merge) |
| Mutate in place | `par_iter_mut()`, `par_chunks_mut(n)` |
| Fallible work | `try_for_each`, `map(..).collect::<Result<Vec<_>, _>>()` (short-circuits) |
| Sort | `par_sort_unstable()`, `par_sort_by_key(..)` |
| Tune granularity | `with_min_len(n)` / `with_max_len(n)` on indexed iterators |

```rust
use rayon::prelude::*;
use std::collections::HashMap;

fn main() {
    let words: Vec<String> = (0..10_000).map(|i| format!("w{}", i % 7)).collect();

    // fold + reduce: per-thread maps, merged once. No shared lock.
    let counts: HashMap<&str, usize> = words
        .par_iter()
        .fold(HashMap::new, |mut m, w| {
            *m.entry(w.as_str()).or_insert(0) += 1;
            m
        })
        .reduce(HashMap::new, |mut a, b| {
            for (k, v) in b {
                *a.entry(k).or_insert(0) += v;
            }
            a
        });
    assert_eq!(counts.values().sum::<usize>(), 10_000);

    let parsed: Result<Vec<u32>, _> = ["1", "2", "x"].par_iter().map(|s| s.parse::<u32>()).collect();
    assert!(parsed.is_err());

    let mut data = vec![1u64; 1 << 16];
    data.par_chunks_mut(1024).for_each(|c| c.iter_mut().for_each(|x| *x *= 2));
    assert_eq!(data.par_iter().sum::<u64>(), 2 << 16);
}
```

A panic inside a parallel closure is propagated to the caller of the parallel operation; which other items were
processed by then is unspecified.

## join and scope

`rayon::join(a, b)` runs two closures, potentially in parallel, and returns both results; recurse for divide and
conquer, with a sequential cutoff so tiny tasks are not forked.

```rust
fn sum(v: &[u64]) -> u64 {
    const CUTOFF: usize = 4096;
    if v.len() <= CUTOFF {
        return v.iter().sum();
    }
    let (l, r) = v.split_at(v.len() / 2);
    let (a, b) = rayon::join(|| sum(l), || sum(r));
    a + b
}

fn main() {
    let v: Vec<u64> = (1..=100_000).collect();
    assert_eq!(sum(&v), 5_000_050_000);
}
```

`rayon::scope(|s| { s.spawn(|_| ..); .. })` spawns an arbitrary number of tasks that may borrow from the enclosing
stack and are all complete when `scope` returns. Use it when the task count is dynamic (a tree walk); otherwise prefer
`join` or parallel iterators.

```rust
fn main() {
    let mut left = vec![0u32; 4];
    let mut right = vec![0u32; 4];
    rayon::scope(|s| {
        s.spawn(|_| left.iter_mut().for_each(|x| *x = 1));
        s.spawn(|_| right.iter_mut().for_each(|x| *x = 2));
    });
    assert_eq!((left[0], right[0]), (1, 2));
}
```

## Thread pools

The global pool is created lazily with `RAYON_NUM_THREADS` or one thread per logical CPU. Configure it once, early:
`ThreadPoolBuilder::new().num_threads(n).build_global()` returns `Err` if the pool already exists. A dedicated pool
isolates workloads and sets names; run work on it with `pool.install(|| ..)`: parallel iterators called inside use
that pool.

```rust
use rayon::prelude::*;
use rayon::ThreadPoolBuilder;

fn main() {
    let pool = ThreadPoolBuilder::new()
        .num_threads(2)
        .thread_name(|i| format!("cpu-{i}"))
        .build()
        .expect("pool");
    let total: u64 = pool.install(|| {
        assert_eq!(rayon::current_num_threads(), 2);
        (1..=1000u64).into_par_iter().sum()
    });
    assert_eq!(total, 500_500);
}
```

Rules:

- Build pools once at startup (store in a `static LazyLock` or app state), never per request: pool creation spawns
  OS threads.
- Avoid nested pools. Calling `par_iter` inside a closure already running on the same pool is fine (work-stealing). Calling
  `other_pool.install(..)` from a worker blocks that worker until the other pool finishes; two pools calling each other
  can stall each other. One pool per CPU-bound concern, sized so the total does not exceed cores.
- Do not block rayon workers on I/O, channels, or locks held by other rayon tasks: a blocked worker cannot steal, so
  throughput drops and cycles through a lock can deadlock the pool.
- Thread-locals persist across tasks on a worker (see `references/async/threads-sync.md`).

## Mixing with tokio

Never run long CPU work on a tokio worker thread: it stalls other tasks. Default: ship it to rayon with
`rayon::spawn` plus a `oneshot` for the result, so the async task awaits without occupying a thread.
`tokio::task::spawn_blocking` also works and is simpler when the closure then calls `pool.install`/`par_iter`, at the
cost of one blocking-pool thread parked while it waits. Keep rayon and tokio thread counts from oversubscribing the
cores (cap the blocking pool or the rayon pool).

```rust
use rayon::prelude::*;
use tokio::sync::oneshot;

async fn par_sum(v: Vec<u64>) -> u64 {
    let (tx, rx) = oneshot::channel();
    rayon::spawn(move || {
        let _ = tx.send(v.par_iter().sum::<u64>()); // receiver may be gone: ignore
    });
    rx.await.expect("rayon task panicked or pool shut down")
}

#[tokio::main]
async fn main() {
    assert_eq!(par_sum((1..=1000).collect()).await, 500_500);

    // simpler alternative: park one blocking-pool thread while rayon works
    let n = tokio::task::spawn_blocking(|| (1..=1000u64).into_par_iter().sum::<u64>())
        .await
        .unwrap();
    assert_eq!(n, 500_500);
}
```

`rayon::spawn` requires `'static + Send` closures; a dropped `oneshot::Receiver` (cancelled caller) does not stop
the rayon job, so check for cancellation inside long jobs if that matters.

## When parallelism does not pay

| Situation | Why | Instead |
| --- | --- | --- |
| Per-item work under roughly a microsecond | scheduling overhead exceeds the work | sequential, or `with_min_len` / chunked `par_chunks` |
| Collections of a few hundred elements | fork cost dominates | sequential |
| Memory-bandwidth-bound loops (copy, simple scans) | cores share memory bandwidth | SIMD or algorithmic change first |
| Heavy contention on one `Mutex`/atomic | serializes the loop | `fold`/`reduce`, per-thread accumulators |
| Work that blocks on I/O | threads idle | async I/O, or a bounded thread pool sized for I/O |
| Order-dependent / sequential dependency chains | cannot split | restructure (scan, blocking) or stay sequential |
| Already running inside a saturated pool | no spare cores | keep sequential at inner levels |

Measure with a release build and realistic data (see `references/performance/profiling.md`); parallel speedup below roughly
2x on 4+ cores usually means a granularity, contention, or bandwidth problem.

## thread::scope for small fan-out

For a fixed, small number of coarse jobs, `std::thread::scope` is enough and adds no dependency. Use it for 2-8
long-running tasks (parse N files, query N shards); use rayon when the item count is large or the work is
fine-grained.

```rust
use std::thread;

fn main() {
    let shards: Vec<Vec<u32>> = vec![vec![1, 2, 3], vec![4, 5], vec![6]];
    let sums: Vec<u32> = thread::scope(|s| {
        let handles: Vec<_> = shards.iter().map(|sh| s.spawn(move || sh.iter().sum::<u32>())).collect();
        handles.into_iter().map(|h| h.join().unwrap()).collect()
    });
    assert_eq!(sums, [6, 9, 6]);
}
```

## Performance notes

- Granularity: rayon splits adaptively; each leaf should cost at least ~10-100 microseconds. Raise `with_min_len` for
  cheap per-item work.
- Prefer `fold`/`reduce` and per-thread buffers over shared `Mutex`/atomics; if you must share, shard it.
- `collect()` into a `Vec` from an indexed parallel iterator writes directly into the final buffer; chained
  `flat_map` or `filter` collects per-thread chunks and concatenates, costing an extra pass.
- Allocation in hot loops multiplies across threads: reuse buffers with `for_each_init` / `map_init` (one scratch value per
  rayon job split).
- Cache effects: give each worker contiguous chunks (`par_chunks`) rather than interleaved elements (see false sharing in
  `references/async/atomics.md`).
- Nested `par_iter` is cheap when the outer level already saturates cores; do not add pools to "fix" it.

## Sources

- https://docs.rs/rayon/1.12.0/rayon/
- https://docs.rs/rayon/1.12.0/rayon/iter/trait.ParallelIterator.html
- https://docs.rs/rayon/1.12.0/rayon/struct.ThreadPoolBuilder.html
- https://docs.rs/rayon/1.12.0/rayon/fn.join.html
- https://docs.rs/rayon/1.12.0/rayon/fn.scope.html
- https://docs.rs/rayon/1.12.0/rayon/fn.spawn.html
- https://github.com/rayon-rs/rayon/blob/main/FAQ.md
- https://doc.rust-lang.org/std/thread/fn.scope.html

Verified against Rust 1.100.1, rayon 1.12.0 on 2026-12-03.
