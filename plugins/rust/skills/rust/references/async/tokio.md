# tokio

The tokio runtime: flavors, tasks, `JoinSet`, `select!`/`join!`, time, blocking work, `tokio::sync`, testing, and
feature flags.

Applies to: Rust 1.85-1.100.1, edition 2024. Crate: tokio 1.54.1 (MSRV 1.85; LTS lines 1.51.x and 1.53.x, MSRV 1.71).

## Contents

- Defaults
- Runtime flavors
- Tasks: spawn, JoinHandle, abort, JoinSet
- select!, join!, try_join!
- Time: timeout, sleep, interval
- Blocking work
- tokio::sync
- LocalSet
- Testing
- Feature flags
- Diagnostics
- Performance notes
- Sources

## Defaults

- Services: `#[tokio::main]` (multi-thread). Tests: `#[tokio::test]`. Project conventions win.
- Pin tokio exactly in the workspace dependency table (e.g. `=1.54.1`). Do not run a build affected by RUSTSEC-2026-0386
  (`AsyncFd` use-after-free): need at least 1.54, 1.53.3, or 1.51.6.
- Applications enable only the features they use (`full` is acceptable for a binary); libraries enable the minimum
  (usually `rt`, `sync`, `time`) and never `rt-multi-thread`, `macros`, or `full`.
- Every spawned task has an owner: a `JoinHandle`, `JoinSet`, or `TaskTracker` (`references/async/cancellation-shutdown.md`).
- Bound everything: channel capacity, concurrent tasks (`Semaphore`), timeouts on every network call.

## Runtime flavors

| Flavor | Use | Setup |
| --- | --- | --- |
| multi-thread (default) | servers, mixed workloads; work-stealing, one worker per core | `#[tokio::main]` or `Builder::new_multi_thread()` |
| current_thread | tests, CLIs, single-threaded or `!Send` futures, low overhead | `#[tokio::main(flavor = "current_thread")]` or `Builder::new_current_thread()` |

`#[tokio::main(worker_threads = n)]` sets the worker count (default: number of cores). Use `Builder` to name threads,
set `max_blocking_threads`, `thread_stack_size`, or to build the runtime on a thread you control (embedding in sync
code). `Runtime::block_on` must not be called from inside a runtime (panics).

```rust
use tokio::runtime::Builder;

fn main() {
    let rt = Builder::new_multi_thread()
        .worker_threads(2)
        .thread_name("app-worker")
        .enable_all() // needs the io/time features you compiled in
        .build()
        .expect("runtime");
    let n = rt.block_on(async { tokio::spawn(async { 21 * 2 }).await.unwrap() });
    assert_eq!(n, 42);
}
```

## Tasks: spawn, JoinHandle, abort, JoinSet

- `tokio::spawn(fut)` needs `Future + Send + 'static`; move owned data in (`Arc`, clones), never references to locals.
- `handle.await` returns `Result<T, JoinError>`: `is_panic()` / `into_panic()` for a panic, `is_cancelled()` after
  `abort()`. A panic in a task does not take down the runtime.
- Dropping a `JoinHandle` detaches the task (it keeps running). `handle.abort()` cancels it at its next `.await`.
- `JoinSet<T>` owns a dynamic set of tasks and aborts all of them when dropped (unlike bare handles): default for
  fan-out. `join_next().await` yields results in completion order; `abort_all()`, `shutdown().await`, `join_all()`.
- A task that only ends on failure (accept loop) returns `Result<Infallible, E>` (the same type as `Result<!, E>`
  since 1.100; `!` itself is E0658 below that): `let Err(e) = handle.await?;` is then irrefutable.
- Cap concurrency with an `Arc<Semaphore>` (`acquire_owned` then move the permit into the task) or a bounded channel.

```rust
use std::sync::Arc;
use tokio::sync::Semaphore;
use tokio::task::JoinSet;

#[tokio::main]
async fn main() {
    let limit = Arc::new(Semaphore::new(2));
    let mut set = JoinSet::new();
    for i in 0..6u32 {
        let permit = limit.clone().acquire_owned().await.unwrap(); // backpressure at spawn time
        set.spawn(async move {
            let _permit = permit; // released when the task ends
            i * 2
        });
    }
    let mut out = Vec::new();
    while let Some(res) = set.join_next().await {
        out.push(res.expect("task panicked")); // JoinError on panic or abort
    }
    out.sort();
    assert_eq!(out, [0, 2, 4, 6, 8, 10]);
}
```

## select!, join!, try_join!

- `tokio::join!(a, b)` runs futures concurrently in the current task and returns all outputs;
  `try_join!` short-circuits on the first `Err` (dropping the rest). They borrow locals and need no `'static`/`Send`.
- `tokio::select!` waits for the first branch to complete and drops (cancels) the others. Branches are polled in
  random order; `biased;` makes it top-to-bottom (put shutdown first). Preconditions: `pat = fut, if cond => ..`.
- Every future in a `select!` that is re-created each loop iteration must be cancel-safe, or be created once outside the
  loop and polled by `&mut` (it must then be `Unpin`: `pin!` it). Cancel-safety table:
  `references/async/cancellation-shutdown.md`.

```rust
use std::time::Duration;
use tokio::time::{sleep, timeout};

#[tokio::main(flavor = "current_thread", start_paused = true)]
async fn main() {
    let (a, b) = tokio::join!(async { 1 }, async { 2 });
    assert_eq!(a + b, 3);

    let slow = sleep(Duration::from_secs(5));
    tokio::pin!(slow); // pinned once, polled by &mut across iterations
    let mut ticks = 0;
    loop {
        tokio::select! {
            biased;
            _ = &mut slow => break,
            _ = sleep(Duration::from_secs(1)) => ticks += 1,
        }
    }
    assert_eq!(ticks, 4);

    assert!(timeout(Duration::from_secs(1), sleep(Duration::from_secs(2))).await.is_err());
}
```

## Time: timeout, sleep, interval

- `time::timeout(d, fut)` -> `Result<T, Elapsed>`; the inner future is dropped on timeout, so it must be cancel-safe.
- `time::interval(period)`: the FIRST `tick()` completes immediately. `MissedTickBehavior` decides what happens after a
  slow iteration: `Burst` (default; catch up with rapid ticks), `Delay` (shift the schedule), `Skip` (drop missed
  ticks, keep the grid). Default for periodic jobs: `Skip` or `Delay`; set with `set_missed_tick_behavior`.
- Timers have millisecond granularity and never fire early; measure elapsed time with `Instant`, not tick counts.

## Blocking work

Never block a worker (CPU loops, `std::thread::sleep`, sync I/O, `std::sync::Mutex` held long). Move it off:

| Tool | Use |
| --- | --- |
| `task::spawn_blocking(f)` | sync or CPU work from async code; runs on the blocking pool (default cap 512 threads); returns `JoinHandle` |
| `task::block_in_place(f)` | multi-thread runtime only: hands the worker's queue to another thread while `f` runs; panics on `current_thread` |
| rayon / dedicated pool | sustained CPU parallelism (`references/async/data-parallelism.md`) |
| `Handle::current().block_on(..)` inside `spawn_blocking` | call async code from a blocking thread |

A `spawn_blocking` closure cannot be aborted once running (`abort` only helps before it starts); give long jobs an
`AtomicBool`/token to poll. Dropping the runtime waits for blocking tasks unless you use `shutdown_timeout`.

```rust
#[tokio::main]
async fn main() {
    let digest = tokio::task::spawn_blocking(|| (0..1_000_000u64).fold(0, |a, b| a ^ b))
        .await
        .expect("blocking task panicked");
    assert_eq!(digest, 0);
}
```

## tokio::sync

| Primitive | Use / rule |
| --- | --- |
| `Mutex` | only when the guard must be held across `.await`; otherwise a std `Mutex` in a short scope is faster. `lock().await` is FIFO-fair; `try_lock`; `lock_owned` for `Arc<Mutex<T>>` guards that are `'static` |
| `RwLock` | same trade-off; FIFO-fair |
| `Semaphore` | limit concurrency or model permits; `acquire_owned`, `try_acquire`, `close()` wakes waiters with an error |
| `Notify` | wake without data: `notify_one` stores one permit if nobody waits (no lost wakeup); `notify_waiters` does not store |
| `OnceCell` | async lazy init: `get_or_init(|| async { .. }).await` |
| `mpsc` / `oneshot` / `broadcast` / `watch` | channel guide: `references/async/channels.md` |
| `Barrier` | rendezvous of N tasks |

`Mutex::lock`, `RwLock` acquires, `Semaphore::acquire`, and `Notify::notified` wait in a fair queue: cancelling one
forfeits your place, and the docs list them as not cancel-safe in `select!`.

## LocalSet

Run `!Send` futures (`Rc`, thread-local state) on one thread: `LocalSet::new().run_until(async { task::spawn_local(..) })`
(or `LocalSet::block_on`). Prefer making the future `Send`. A `current_thread` runtime plus `LocalSet` is the standard
host.

```rust
use std::rc::Rc;
use tokio::task::{spawn_local, LocalSet};

#[tokio::main(flavor = "current_thread")]
async fn main() {
    let local = LocalSet::new();
    let out = local
        .run_until(async {
            let shared = Rc::new(5); // !Send is fine on a LocalSet
            let s = Rc::clone(&shared);
            spawn_local(async move { *s + 1 }).await.unwrap()
        })
        .await;
    assert_eq!(out, 6);
}
```

## Testing

- `#[tokio::test]` builds a `current_thread` runtime; `#[tokio::test(flavor = "multi_thread", worker_threads = 2)]` for
  code that needs parallelism.
- `start_paused = true` (feature `test-util`) freezes tokio's clock; it auto-advances when the runtime is idle, so
  `sleep`/`timeout`/`interval` tests run instantly and deterministically. `tokio::time::advance(d).await` steps manually.
  Use real `std::time` only in code paths tokio time does not control.
- Assert on cancellation and timeouts with paused time rather than real sleeps. Never `sleep` to wait for another
  task: await a channel, `JoinHandle`, or `Notify`.

```rust
use std::time::Duration;
use tokio::time::{sleep, timeout, Instant};

#[tokio::test(start_paused = true)]
async fn timeout_fires_without_waiting() {
    let start = Instant::now();
    let r = timeout(Duration::from_secs(30), sleep(Duration::from_secs(60))).await;
    assert!(r.is_err());
    assert_eq!(start.elapsed(), Duration::from_secs(30)); // virtual clock
}
```

## Feature flags

| Feature | Provides |
| --- | --- |
| `rt` / `rt-multi-thread` | runtime, `spawn` / multi-thread scheduler |
| `macros` | `#[tokio::main]`, `#[tokio::test]`, `select!`, `join!` |
| `time` | `sleep`, `timeout`, `interval` |
| `sync` | `tokio::sync` |
| `net`, `io-util`, `io-std`, `fs`, `process`, `signal` | sockets, `AsyncReadExt`/`WriteExt` helpers, stdio, files, child processes, signals |
| `test-util` | `start_paused`, `time::advance` (dev-dependencies only) |
| `full` | everything above except `test-util` |

Default: binary uses `features = ["full"]` or a hand-picked list; a library lists only what it calls and adds
`test-util` under `[dev-dependencies]` (Cargo unifies features, so tests still see it).

## Diagnostics

`tokio-console` (CLI 0.1.14) plus the `console-subscriber` crate shows tasks, polls, and busy times; the application
needs `RUSTFLAGS="--cfg tokio_unstable"`. Install the CLI with `cargo install --locked tokio-console`.

## Performance notes

- Task spawn is cheap (one allocation) but not free: do not spawn per tiny item; batch, or process inline. `join!` of
  borrowed futures costs no spawn.
- A poll should return within ~10-100 microseconds. Long loops: `tokio::task::yield_now().await` yields cooperatively;
  tokio also forces yields via its cooperative budget on resource polls.
- `std::sync::Mutex` in a short scope beats `tokio::sync::Mutex` (no future, no wait queue); use channels or actors to
  avoid shared locks altogether.
- `multi_thread` costs cross-thread wakeups; a CPU-light single-threaded app is cheaper on `current_thread`.

## Sources

- https://docs.rs/tokio/1.54.1/tokio/
- https://docs.rs/tokio/1.54.1/tokio/runtime/index.html
- https://docs.rs/tokio/1.54.1/tokio/task/struct.JoinSet.html
- https://docs.rs/tokio/1.54.1/tokio/macro.select.html
- https://docs.rs/tokio/1.54.1/tokio/time/enum.MissedTickBehavior.html
- https://docs.rs/tokio/1.54.1/tokio/task/fn.spawn_blocking.html
- https://tokio.rs/tokio/tutorial
- https://github.com/tokio-rs/tokio#release-schedule
- https://github.com/tokio-rs/console

Verified against Rust 1.100.1, tokio 1.54.1 on 2026-12-03.
