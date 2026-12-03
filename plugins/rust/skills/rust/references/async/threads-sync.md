# Threads and Synchronization

OS threads, `Send`/`Sync`, scoped threads, and the std locking and one-time-init primitives, with defaults for choosing
between them.

Applies to: Rust 1.85-1.100.1, edition 2024 (notes for 2021). Std only unless a crate is named.

## Contents

- Defaults
- Send and Sync
- Spawning: scope vs spawn
- Shared state: Arc, Mutex, RwLock
- Poisoning
- Condvar and Barrier
- One-time init: OnceLock and LazyLock
- Lock ordering and deadlock avoidance
- Guards and `.await`
- Thread-locals and sizing
- Performance notes
- Sources

## Defaults

| Need | Default |
| --- | --- |
| Run closures that borrow local data | `std::thread::scope` |
| Detached / long-lived worker | `thread::Builder::new().name(..).spawn(..)`; keep the `JoinHandle` |
| Shared mutable state | `Arc<Mutex<T>>`, short critical section |
| Read-mostly shared state | `Arc<RwLock<T>>` only after measuring; otherwise `Mutex` |
| Counters, flags / hand data between threads | atomics (`references/async/atomics.md`) / channels (`references/async/channels.md`) |
| Lazy global | `static X: LazyLock<T>` (since 1.80); `OnceLock<T>` when init needs runtime input |
| Data-parallel loops | rayon (`references/async/data-parallelism.md`) |

Project conventions win. std `Mutex` is the default; `parking_lot` only on measured need or when its API (no poisoning,
`try_lock_for`) is wanted; see `references/crates/utilities.md`.

## Send and Sync

- `T: Send`: a `T` may move to another thread. `T: Sync`: `&T` may be shared across threads (`&T: Send`).
- Auto traits: a struct is `Send`/`Sync` iff all fields are. Opt out with `PhantomData<*const ()>`; opt in only via
  `unsafe impl` with a `// SAFETY:` argument.
- `Rc<T>` is `!Send`/`!Sync` (non-atomic refcount): use `Arc<T>`. `Cell`/`RefCell` are `!Sync`: use `Mutex`/atomics.
  `MutexGuard` is `!Send` (it must unlock on the locking thread); passing an `Rc` to `thread::spawn` is error E0277.
- `std::env::Vars` is `!Send` and `!Sync` (since 1.98): collect into a `Vec` before crossing threads.

## Spawning: scope vs spawn

Default: `thread::scope`. Scoped threads borrow from the enclosing stack, are all joined before `scope` returns, and a
panic in an unjoined thread is re-raised from `scope`. `thread::spawn` needs `'static` closures (`Arc` or `move`).

```rust
use std::thread;

fn main() -> std::io::Result<()> {
    let mut totals = vec![0u64; 4];
    let data: Vec<u64> = (1..=1000).collect();
    thread::scope(|s| {
        // each thread gets a disjoint &mut slot: no lock needed
        for (slot, chunk) in totals.iter_mut().zip(data.chunks(250)) {
            s.spawn(move || *slot = chunk.iter().sum());
        }
    });
    assert_eq!(totals.iter().sum::<u64>(), 500_500);

    // detached worker: named (shows in debuggers/panics); Builder::spawn returns io::Result
    let h = thread::Builder::new().name("indexer".into()).spawn(|| 40 + 2)?;
    assert_eq!(h.join().unwrap(), 42); // Err(payload) if the thread panicked
    Ok(())
}
```

`thread::spawn` panics if the OS cannot create a thread; dropping a `JoinHandle` detaches the thread.

## Shared state: Arc, Mutex, RwLock

```rust
use std::sync::{Arc, Mutex, RwLock, RwLockWriteGuard};
use std::thread;

fn main() {
    let counter = Arc::new(Mutex::new(0u32));
    let hs: Vec<_> = (0..4)
        .map(|_| {
            let c = Arc::clone(&counter);
            thread::spawn(move || {
                for _ in 0..1000 {
                    *c.lock().unwrap() += 1;
                }
            })
        })
        .collect();
    hs.into_iter().for_each(|h| h.join().unwrap());
    assert_eq!(*counter.lock().unwrap(), 4000);

    let lock = RwLock::new(vec![1, 2, 3]);
    let mut w = lock.write().unwrap();
    w.push(4);
    let r = RwLockWriteGuard::downgrade(w); // (since 1.92) atomic write -> read, no window for another writer
    assert_eq!(r.len(), 4);
}
```

- Keep guards in the narrowest scope; never call unknown code or block (I/O, `join`, channel `recv`) while holding one.
- Edition 2024: an `if let` scrutinee temporary (a guard included) drops before the `else` block; in `match` it lives to
  the end of the whole `match`.
- `RwLock`: many readers or one writer; fairness is platform-defined. Taking `write()` while holding a `read()` guard
  deadlocks; drop the read guard first (or hold `write()` and `downgrade`).
- `Mutex::new`, `RwLock::new`, `Condvar::new` are `const fn`: `static M: Mutex<Vec<u8>> = Mutex::new(Vec::new());`
  needs no `LazyLock`.

## Poisoning

A std lock is poisoned when a thread panics while holding its guard; later `lock()` returns `Err(PoisonError)`.

| Policy | Code |
| --- | --- |
| Default: propagate (a panic elsewhere is a bug) | `m.lock().unwrap()` or `.expect("state lock poisoned")` |
| Data stays valid after any panic (counters, caches) | `m.lock().unwrap_or_else(PoisonError::into_inner)` |
| Repair and continue | `m.clear_poison()` after validating the data (since 1.77) |

`parking_lot` locks never poison. If a panic mid-update leaves invariants broken, poisoning is the feature.

## Condvar and Barrier

Default: `Condvar::wait_while` with a predicate (handles spurious wakeups). Pair a `Condvar` with exactly one `Mutex`
and change the predicate state while holding it; `wait_timeout_while` bounds the wait.

```rust
use std::sync::{Arc, Condvar, Mutex};
use std::thread;

fn main() {
    let pair = Arc::new((Mutex::new(false), Condvar::new()));
    let p2 = Arc::clone(&pair);
    thread::spawn(move || {
        *p2.0.lock().unwrap() = true;
        p2.1.notify_one();
    });
    let (lock, cv) = &*pair;
    let ready = cv.wait_while(lock.lock().unwrap(), |ready| !*ready).unwrap();
    assert!(*ready);
}
```

`Barrier::new(n)` blocks `n` threads in `wait()` until all arrive (reusable; one gets `is_leader()`). A thread that panics
before reaching it hangs the rest; when you only need "all finished", use `thread::scope`.

## One-time init: OnceLock and LazyLock

| Type | Use | Since |
| --- | --- | --- |
| `LazyLock<T>` | global with a fixed initializer: `static RE: LazyLock<..> = LazyLock::new(\|\| ..)` | 1.80 |
| `OnceLock<T>` | set once, init needs runtime data: `get_or_init`, `set`, `get` | 1.70 |
| `OnceLock::wait` | block until another thread initializes it | 1.86 |
| `LazyLock::get` / `get_mut` / `force_mut` | inspect or mutate without forcing | 1.94 |
| `LazyCell` / `OnceCell` | single-threaded (`!Sync`) equivalents | 1.80 / 1.70 |
| `Once` | run a side effect once, no value (`call_once`); `Default` lets a struct derive `Default` | `Default`: 1.100 |

Default: replace `lazy_static!` / `once_cell::sync::Lazy` with std. An initializer must not re-enter its own cell; a
panicking `LazyLock` initializer poisons it (later access panics).

```rust
use std::sync::{LazyLock, OnceLock};
use std::thread;
use std::time::Duration;

static TABLE: LazyLock<Vec<u32>> = LazyLock::new(|| (0..8).map(|n| n * n).collect());
static CONFIG: OnceLock<String> = OnceLock::new();

fn main() {
    assert_eq!(TABLE[3], 9);
    let waiter = thread::spawn(|| CONFIG.wait().len()); // (since 1.86) blocks until set
    thread::sleep(Duration::from_millis(10));
    CONFIG.set("prod".to_string()).expect("set once");
    assert_eq!(waiter.join().unwrap(), 4);
}
```

## Lock ordering and deadlock avoidance

- Define one global acquisition order, document it next to the types, and always lock in that order. For two locks of
  one type, order by a stable key (an id, or the address).
- Never hold a lock while calling a callback, taking another lock out of order, or blocking on another thread.
- Copy what you need out of the guard, drop it, then do slow work.

```rust,ignore
// Two locks of one type: lock in ascending id order so opposite transfers cannot deadlock.
let (first, second) = if a.id < b.id { (a, b) } else { (b, a) };
let (mut g1, mut g2) = (first.balance.lock().unwrap(), second.balance.lock().unwrap());
```

## Guards and `.await`

Never hold a `std::sync::MutexGuard` across `.await`: it is `!Send` (the task cannot run on a multi-thread runtime) and
on one thread it can deadlock. Default: scope the guard so it drops before the await. Use `tokio::sync::Mutex` only
when the critical section itself must `.await` (see `references/async/tokio.md`). Clippy's `await_holding_lock` and
`await_holding_refcell_ref` catch the mistake.

```rust,compile_fail
use std::sync::Mutex;

async fn tick() {}

async fn bad(m: &'static Mutex<u32>) {
    let g = m.lock().unwrap();
    tick().await; // guard alive across await
    drop(g);
}

fn main() {
    let m: &'static Mutex<u32> = Box::leak(Box::new(Mutex::new(0)));
    tokio::spawn(bad(m)); // error: future cannot be sent between threads safely
}
```

## Thread-locals and sizing

`thread_local!` gives each thread its own lazily-initialized value; use `const { .. }` initializers when possible (no
lazy-init check). `LocalKey<Cell<T>>` has `get`/`set`/`take`/`replace`, plus `update` (since 1.99); `LocalKey<RefCell<T>>`
has `with_borrow`/`with_borrow_mut`.

```rust
use std::cell::Cell;
use std::num::NonZeroUsize;

thread_local! {
    static DEPTH: Cell<u32> = const { Cell::new(0) };
}

fn main() {
    DEPTH.set(DEPTH.get() + 1);
    DEPTH.update(|d| d + 1); // (since 1.99)
    assert_eq!(DEPTH.get(), 2);

    // io::Result<NonZeroUsize>; honors cgroup quotas/affinity on Linux; a hint that can change at run time
    let n = std::thread::available_parallelism().map_or(1, NonZeroUsize::get);
    assert!(n >= 1);
}
```

- Avoid thread-locals for async state: a task may resume on another thread; use `tokio::task_local!`.
- A thread-local with a destructor is unusable during thread teardown; `try_with` returns `Err` then.
- Default pool size for CPU-bound work: `available_parallelism()`, with a small constant fallback on `Err`.

## Performance notes

- An uncontended `Mutex` lock is a few atomic ops; contention (cache-line bouncing, futex sleeps) is the cost. Shrink
  the critical section, shard (`[Mutex<T>; N]` indexed by hash), or use message passing before reaching for `RwLock`.
- `RwLock` readers still write the reader count: many tiny reads can be slower than a `Mutex`. Read-mostly config:
  clone an `Arc<T>` snapshot out of a lock, or use `arc-swap` (`references/crates/utilities.md`).
- `thread::spawn` costs tens of microseconds: reuse workers for short jobs.
- Keep hot per-thread counters on separate cache lines (false sharing, `references/async/atomics.md`).

## Sources

- https://doc.rust-lang.org/std/thread/index.html
- https://doc.rust-lang.org/std/sync/index.html
- https://doc.rust-lang.org/std/sync/struct.OnceLock.html
- https://doc.rust-lang.org/std/thread/struct.LocalKey.html
- https://doc.rust-lang.org/nomicon/send-and-sync.html
- https://doc.rust-lang.org/stable/releases.html

Verified against Rust 1.100.1 on 2026-12-03.
