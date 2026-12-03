# Atomics and Memory Ordering

Lock-free primitives in `std::sync::atomic`: which `Ordering` to pick, read-modify-write patterns, fences, and how to
test them.

Applies to: Rust 1.85-1.100.1, edition 2024 (notes for 2021). Crates: loom 0.7.3, crossbeam 0.8.5.

## Contents

- Defaults
- Ordering choice table
- Publishing data: Release/Acquire
- Read-modify-write: compare_exchange, update, try_update
- Fences
- AtomicPtr
- Availability: target_has_atomic
- Newer atomic APIs
- False sharing and padding
- Testing with loom
- Common bugs
- Performance notes
- Sources

## Defaults

- Prefer a `Mutex`, a channel, or `OnceLock` over hand-rolled atomics. Use atomics for counters, flags, ids, and
  one-way "published" signals. Project conventions win.
- Counter or statistic nobody synchronizes on: `Relaxed`.
- Flag that guards other data: writer `Release`, reader `Acquire`.
- Read-modify-write that both consumes and publishes (reference counts, locks, `compare_exchange`): `AcqRel`
  (failure ordering `Acquire` or `Relaxed`).
- Unsure, or several atomics must be seen in one global order: `SeqCst`. It is correct everywhere and rarely the
  bottleneck; weaken only with a written argument (and a loom test).
- Never assume `Relaxed` orders anything but that one variable; it gives atomicity and per-variable coherence only.

## Ordering choice table

| Ordering | Guarantees | Use for |
| --- | --- | --- |
| `Relaxed` | atomicity only; no ordering with other memory | counters, ids, stats, "best effort" flags |
| `Release` (store, RMW) | all earlier writes visible to a thread that `Acquire`-loads this value | publishing data, unlock |
| `Acquire` (load, RMW) | sees writes made before the matching `Release` store | consuming published data, lock |
| `AcqRel` (RMW only) | both of the above in one operation | `fetch_sub` of a refcount, CAS loops |
| `SeqCst` | Acquire/Release plus one total order across all `SeqCst` operations | default when unsure; Dekker-style multi-flag protocols |

Rules: a load cannot be `Release`/`AcqRel`; a store cannot be `Acquire`/`AcqRel` (panics at run time). A
`compare_exchange` failure ordering cannot be `Release` or `AcqRel`: use `Relaxed`, `Acquire`, or `SeqCst`.

## Publishing data: Release/Acquire

```rust
use std::sync::atomic::{AtomicBool, AtomicU64, Ordering};
use std::thread;

static DATA: AtomicU64 = AtomicU64::new(0);
static READY: AtomicBool = AtomicBool::new(false);

fn main() {
    thread::scope(|s| {
        s.spawn(|| {
            DATA.store(42, Ordering::Relaxed); // happens-before the Release store below
            READY.store(true, Ordering::Release);
        });
        s.spawn(|| {
            while !READY.load(Ordering::Acquire) {
                std::hint::spin_loop();
            }
            assert_eq!(DATA.load(Ordering::Relaxed), 42); // guaranteed by Acquire/Release pair
        });
    });
}
```

For a one-shot value prefer `OnceLock` (see `references/async/threads-sync.md`); it does this correctly and lets the
reader block.

## Read-modify-write: compare_exchange, update, try_update

| API | Use | Since |
| --- | --- | --- |
| `fetch_add`/`fetch_sub`/`fetch_or`/`fetch_and`/`fetch_max`/... | single operation; `fetch_add`/`fetch_sub` wrap on overflow | - |
| `compare_exchange(cur, new, ok, fail)` | one CAS; you run the retry loop | 1.10 |
| `compare_exchange_weak` | CAS in a loop (may fail spuriously; faster on LL/SC targets such as ARM) | 1.10 |
| `update(set_order, fetch_order, f)` | CAS loop that applies `f` and returns the previous value | 1.95 |
| `try_update(set_order, fetch_order, f)` | CAS loop; `f` may return `None` to abort; `Result<prev, prev>` (integers) | 1.95 |
| `fetch_update(..)` | old name of `try_update`; deprecated | deprecated 1.99 |

Default: `update` / `try_update` for any "compute new from old" step (MSRV 1.95+); `fetch_update` only below that
MSRV, and expect a deprecation warning on 1.99+ (`#[allow(deprecated)]` locally while the MSRV is below 1.95).
For `AtomicBool`/`AtomicPtr` the `try_update` result is `Result<bool, bool>` / `Result<*mut T, *mut T>`.

```rust
use std::sync::atomic::{AtomicUsize, Ordering};

/// Saturating increment; returns the previous value.
fn bump_saturating(a: &AtomicUsize, max: usize) -> Result<usize, usize> {
    // (since 1.95) Err(prev) when the closure returned None.
    a.try_update(Ordering::AcqRel, Ordering::Acquire, |v| (v < max).then_some(v + 1))
}

fn main() {
    let a = AtomicUsize::new(0);
    let prev = a.update(Ordering::AcqRel, Ordering::Acquire, |v| v + 10); // (since 1.95)
    assert_eq!(prev, 0);
    assert_eq!(bump_saturating(&a, 11), Ok(10));
    assert_eq!(bump_saturating(&a, 11), Err(11));
}
```

The closure may run several times (once per lost race): keep it pure and cheap. On an older MSRV write the loop by hand:
`loop { let next = f(cur)?; match a.compare_exchange_weak(cur, next, o, Relaxed) { Ok(_) => break, Err(x) => cur = x } }`.

ABA: a CAS on a pointer/index succeeds if the value went A -> B -> A. Pair the value with a version counter, or use
epoch/hazard-pointer reclamation (crossbeam-epoch); do not hand-roll lock-free stacks or queues.

## Fences

`fence(Ordering)` orders surrounding memory operations without a location. Default: do not use; put the ordering on the
atomic. A `fence(Acquire)` after a `Relaxed` load is a legitimate way to pay the acquire cost only on the success path
(e.g. refcount reaching zero):

```rust
use std::sync::atomic::{fence, AtomicUsize, Ordering};

fn release_ref(count: &AtomicUsize) -> bool {
    if count.fetch_sub(1, Ordering::Release) == 1 {
        fence(Ordering::Acquire); // synchronizes with every earlier Release decrement
        true // caller may now free the shared data
    } else {
        false
    }
}

fn main() {
    let c = AtomicUsize::new(2);
    assert!(!release_ref(&c));
    assert!(release_ref(&c));
}
```

`compiler_fence` prevents only compiler reordering (signal handlers, same-thread); it is not an inter-thread fence.

## AtomicPtr

`AtomicPtr<T>` swaps raw pointers; ownership and freeing are your job, so it needs `unsafe` with a `// SAFETY:`
argument (`references/language/unsafe.md`). Default: `arc-swap` (`references/crates/utilities.md`) for a swappable shared
`Arc<T>`. Storing only `'static` (leaked) pointees keeps reads sound; never free what a reader may still hold.

## Availability: target_has_atomic

Not every target has every width: `AtomicU64` is absent on some 32-bit targets. Gate with
`cfg(target_has_atomic = "64")` (also `"8"`, `"16"`, `"32"`, `"ptr"`). Use `AtomicUsize`/`AtomicBool` when no wider
integer is needed; they exist wherever atomics do.

```rust
#[cfg(target_has_atomic = "64")]
type Counter = std::sync::atomic::AtomicU64;
#[cfg(not(target_has_atomic = "64"))]
type Counter = std::sync::atomic::AtomicU32;

fn main() {
    let c = Counter::new(0);
    c.fetch_add(1, std::sync::atomic::Ordering::Relaxed);
}
```

## Newer atomic APIs

- `AtomicXxx::update` / `try_update` (since 1.95), see above.
- `AtomicXxx::from_mut(&mut x)` (since 1.98) views an exclusively borrowed integer as an atomic for the borrow's
  duration, useful to hand a plain field to code that wants an atomic without moving it. `from_mut_slice` and
  `get_mut_slice` (since 1.98) do the same for slices; the `AtomicBool`/`AtomicPtr` forms exist only on targets where
  the atomic's alignment matches the primitive's.
- `AtomicXxx` are now aliases of the generic `Atomic<T>`, which is itself unstable (`generic_atomic`): always name the
  concrete types (`AtomicU32`, ...), never `Atomic<u32>`.
- `AtomicXxx::get_mut` and `into_inner` (plain access when you hold `&mut` / ownership) are cheaper than any atomic
  op; use them in constructors and `Drop`.

```rust
use std::sync::atomic::{AtomicU32, Ordering};

fn main() {
    let mut n = 5u32;
    let a = AtomicU32::from_mut(&mut n); // (since 1.98)
    a.fetch_add(2, Ordering::Relaxed);
    assert_eq!(n, 7); // the borrow of `n` ended with the last use of `a`
}
```

## False sharing and padding

Two hot atomics on one 64-byte cache line make cores fight over the line though they never share a variable. Pad
per-thread or per-shard counters: `#[repr(align(64))]` (128 on x86-64 and Apple silicon), or
`crossbeam::utils::CachePadded<T>`, which picks the alignment per target (`Vec<CachePadded<AtomicU64>>` for shards).

## Testing with loom

Default: any custom lock-free structure gets a loom model test. loom (0.7.3, MSRV 1.73) runs the closure under every
permitted interleaving and memory-order outcome of the `loom::sync`/`loom::thread` types. Compile the code under test
against loom's types behind `cfg(loom)` and run `RUSTFLAGS="--cfg loom" cargo test --release`; declare the cfg in
`[lints.rust] unexpected_cfgs = { level = "warn", check-cfg = ["cfg(loom)"] }`. Keep models tiny (2-3 threads, few
operations): the state space explodes. Miri (nightly) complements it for `unsafe` UB (see `references/language/unsafe.md`).

```rust
use loom::sync::atomic::{AtomicUsize, Ordering};
use loom::sync::Arc;
use loom::thread;

#[test]
fn two_increments_are_not_lost() {
    loom::model(|| {
        let n = Arc::new(AtomicUsize::new(0));
        let n2 = Arc::clone(&n);
        let t = thread::spawn(move || {
            n2.fetch_add(1, Ordering::Relaxed);
        });
        n.fetch_add(1, Ordering::Relaxed);
        t.join().unwrap();
        assert_eq!(n.load(Ordering::Relaxed), 2);
    });
}
```

## Common bugs

| Bug | Fix |
| --- | --- |
| `load` then `store` to update (lost update) | one RMW: `fetch_*`, `update`, or a CAS loop |
| `Relaxed` flag guarding plain data | `Release` store / `Acquire` load, or a `Mutex` |
| `compare_exchange` (strong) in a loop on ARM-class targets | `compare_exchange_weak` in loops |
| `fetch_sub` on an unsigned counter underflows silently | `try_update` with `checked_sub`, or assert before |
| ABA on pointer/index CAS | version tag or epoch reclamation |
| Busy-wait without `spin_loop`/yield burning a core | `std::hint::spin_loop()` briefly, then park/`Condvar`/channel |
| Atomics for multi-field invariants | the fields change together: use a `Mutex` |
| `static mut` instead of atomics | denied by `static_mut_refs` in edition 2024; use atomics or `Mutex` |

## Performance notes

- On x86-64, `Relaxed`/`Acquire`/`Release` loads and stores compile to plain `mov`; `SeqCst` stores pay an extra fence
  or `xchg`, and every RMW is a locked instruction at any ordering.
  On ARM and RISC-V, ordering choice changes the emitted barriers, so weakening matters more.
- A contended atomic RMW serializes cores (cache-line ping-pong): shard counters per thread and sum on read.
- `compare_exchange_weak` loops under heavy contention need back-off (`spin_loop`, then yield).

## Sources

- https://doc.rust-lang.org/std/sync/atomic/index.html
- https://doc.rust-lang.org/reference/conditional-compilation.html#target_has_atomic
- https://doc.rust-lang.org/nomicon/atomics.html
- https://doc.rust-lang.org/stable/releases.html
- https://docs.rs/loom/0.7.3/loom/
- https://docs.rs/crossbeam/0.8.5/crossbeam/utils/struct.CachePadded.html

Verified against Rust 1.100.1, loom 0.7.3, crossbeam 0.8.5 on 2026-12-03.
