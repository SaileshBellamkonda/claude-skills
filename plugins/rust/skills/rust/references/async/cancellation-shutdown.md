# Cancellation and Graceful Shutdown

Cancellation is dropping a future: what that means for `select!`, how to cancel tasks cooperatively, and a signal-to-exit
shutdown recipe with tokio-util.

Applies to: Rust 1.85-1.100.1, edition 2024. Crates: tokio 1.54.1, tokio-util 0.7.20 (`rt` feature for `TaskTracker`).

## Contents

- Defaults
- Cancellation is drop
- Cancel safety of `select!` branches
- CancellationToken
- TaskTracker and JoinSet
- Graceful shutdown recipe
- Avoiding partial-state corruption
- Drop guards and AbortOnDropHandle
- Web servers
- Performance notes
- Sources

## Defaults

- Shut down cooperatively: one root `CancellationToken`, a child token per subsystem, every task `select!`s on
  `token.cancelled()` at its await points. `abort()` is the last resort. Project conventions win.
- Every spawned task is tracked (`TaskTracker` or `JoinSet`) so shutdown can wait for it.
- Every shutdown has a deadline; on expiry log what is still running and exit non-zero.
- Cancellation points are `.await`s: state mutated before an await must be consistent if the future is dropped there.
- Use only cancel-safe futures in `select!` branches that are re-created each loop iteration.

## Cancellation is drop

Dropping a future stops it at its last `.await`; locals drop, no further code of the body runs, and no error is raised.
Sources: `select!` dropping the losing branches, `timeout` expiring, `JoinHandle::abort`, `JoinSet`/runtime drop, a
`CancellationToken` guard. An `async` destructor does not exist (`async_drop` is unstable): cleanup that must run on
cancel goes in a sync `Drop` (non-blocking), or is triggered by a token before the drop happens. Since 1.100 a one-off
rollback can be an inline `std::mem::DropGuard::new(state, |s| rollback(s))` held across the `.await`.

## Cancel safety of `select!` branches

A future is cancel-safe if dropping it and creating it again loses no progress and no data. tokio documents (macro
`select!`):

| Cancel-safe in a `select!` branch | NOT cancel-safe |
| --- | --- |
| `mpsc::Receiver::recv`, `UnboundedReceiver::recv`, `broadcast::Receiver::recv`, `watch::Receiver::changed` | `AsyncReadExt::read_exact`, `read_to_end`, `read_to_string` |
| `TcpListener::accept`, `UnixListener::accept`, `signal::unix::Signal::recv` | `AsyncWriteExt::write_all` |
| `AsyncReadExt::read` / `read_buf`, `AsyncWriteExt::write` / `write_buf` | `Mutex::lock`, `RwLock::read`/`write` (lose queue place) |
| `StreamExt::next` (tokio-stream and futures) | `Semaphore::acquire`, `Notify::notified` (lose queue place) |
| `TaskTracker::wait`, `CancellationToken::cancelled` | any hand-written `async fn` that does work, awaits, then does more work |

Two further facts: a losing `mpsc::Sender::send` sends nothing but drops the message it owned (use `reserve()` and
`Permit::send`); a `&mut` future (pinned once, polled across iterations) is never cancelled by a losing branch, only
paused, which is the standard fix for a non-cancel-safe operation.

```rust
use tokio::io::{AsyncReadExt, duplex};
use tokio::time::{Duration, sleep};

#[tokio::main(flavor = "current_thread", start_paused = true)]
async fn main() {
    let (mut tx, mut rx) = duplex(64);
    tokio::spawn(async move {
        use tokio::io::AsyncWriteExt;
        tx.write_all(b"he").await.unwrap();
        sleep(Duration::from_secs(10)).await;
        tx.write_all(b"llo").await.unwrap();
    });
    let mut buf = [0u8; 5];
    // read_exact is not cancel-safe: pin it ONCE and poll by &mut, never re-create it per iteration.
    let read = rx.read_exact(&mut buf);
    tokio::pin!(read);
    let mut ticks = 0;
    loop {
        tokio::select! {
            r = &mut read => { r.unwrap(); break; }
            _ = sleep(Duration::from_secs(1)) => ticks += 1, // fires while read is paused, not lost
        }
    }
    assert!(ticks >= 1);
    assert_eq!(&buf, b"hello");
}
```

## CancellationToken

`tokio_util::sync::CancellationToken` is a cloneable, level-triggered signal (once cancelled, always cancelled).

| Call | Meaning |
| --- | --- |
| `token.clone()` | same token; any clone can `cancel()` |
| `token.child_token()` | cancelled when the parent is; cancelling the child leaves the parent untouched |
| `cancel()` / `is_cancelled()` | trigger (idempotent) / synchronous check |
| `cancelled().await` | future that completes on cancellation (cancel-safe); `cancelled_owned()` for a `'static` future |
| `run_until_cancelled(fut).await` | `Some(out)` or `None` if cancelled first (`fut` is dropped; cancel-safe only if `fut` is) |
| `drop_guard()` | guard that cancels the token on drop unless disarmed |

Check the token at await points, not in tight CPU loops (poll `is_cancelled()` every N iterations there).

## TaskTracker and JoinSet

`TaskTracker` (tokio-util, `rt` feature) tracks spawned tasks and waits for all of them; unlike `JoinSet` it does not
return results and does not abort on drop. `spawn` / `spawn_blocking` / `track_future` add tasks; `close()` says "no
more will be added"; `wait()` completes when the tracker is closed AND empty, after the tasks' destructors ran. Spawning
after `close()` is still allowed (it only lets `wait` finish). Use `JoinSet` when you need each task's result or
error, `TaskTracker` for fire-and-forget workers.

## Graceful shutdown recipe

signal -> cancel token -> stop intake -> drain tracked tasks with a deadline -> exit code.

```rust
use std::process::ExitCode;
use std::time::Duration;
use tokio::time::{sleep, timeout};
use tokio_util::sync::CancellationToken;
use tokio_util::task::TaskTracker;

async fn worker(id: u32, token: CancellationToken) {
    loop {
        tokio::select! {
            biased;
            _ = token.cancelled() => break, // stop taking new work
            _ = sleep(Duration::from_millis(10)) => { /* one unit of work, finish it before looping */ }
        }
    }
    let _ = id; // flush / close connections here, within the drain deadline
}

/// Resolves on SIGINT (all platforms) or SIGTERM (unix).
async fn shutdown_signal() {
    let ctrl_c = async { tokio::signal::ctrl_c().await.expect("ctrl_c handler") };
    #[cfg(unix)]
    let term = async {
        tokio::signal::unix::signal(tokio::signal::unix::SignalKind::terminate())
            .expect("SIGTERM handler")
            .recv()
            .await;
    };
    #[cfg(not(unix))]
    let term = std::future::pending::<()>();
    tokio::select! { _ = ctrl_c => {}, _ = term => {} }
}

#[tokio::main]
async fn main() -> ExitCode {
    let root = CancellationToken::new();
    let tracker = TaskTracker::new();
    for id in 0..3 {
        tracker.spawn(worker(id, root.child_token()));
    }
    tracker.close(); // intake closed: no tasks added after this point

    // real code awaits only the signal; the sleep ends this demo quickly
    tokio::select! { _ = shutdown_signal() => {}, _ = sleep(Duration::from_millis(50)) => {} }
    root.cancel();

    match timeout(Duration::from_secs(10), tracker.wait()).await {
        Ok(()) => ExitCode::SUCCESS,
        Err(_) => {
            eprintln!("shutdown deadline exceeded: {} tasks still running", tracker.len());
            ExitCode::FAILURE
        }
    }
}
```

Rules:

- Install the signal handler before starting work; a second signal during drain should force exit (loop on
  `ctrl_c` again or `std::process::exit`).
- `tokio::signal::ctrl_c()` catches SIGINT; Kubernetes/systemd send SIGTERM, so handle both on Unix.
- With a `JoinSet`: `token.cancel(); while let Ok(Some(_)) = timeout(deadline, set.join_next()).await {}` then
  `set.abort_all()` for stragglers; check `JoinError::is_panic()` and log.
- Order subsystems: stop intake (listeners, consumers) first, drain in-flight work, then close shared resources
  (pools, telemetry exporters flush last).
- Exit codes: `0` clean, non-zero on deadline expiry or a task panic; do not `process::exit` before drains finish.

## Avoiding partial-state corruption

- Make each await point a safe stop: mutate shared state only after the last await of a unit of work, or in a sync
  critical section; do not `await` between "debit" and "credit".
- Prefer transactions or idempotent operations (a retry after cancel must be harmless). Use a write-then-commit pattern
  with an idempotency key.
- Do not hold `Mutex` guards, half-written buffers, or "in progress" flags across awaits; if you must, restore them in a
  sync `Drop` guard.
- For non-cancel-safe steps (`write_all`, multi-step protocols) run them in a spawned task and `await` its handle:
  dropping the handle detaches the task, so the unit completes even if the caller is cancelled.
- A task you `abort()` can be at any await point: only abort tasks that are safe to stop anywhere, otherwise signal
  them with a token and let them reach a checkpoint.

## Drop guards and AbortOnDropHandle

- `CancellationToken::drop_guard()` cancels children when the owning scope ends (including on panic or early return).
- `tokio_util::task::AbortOnDropHandle<T>` wraps a `JoinHandle` and aborts the task on drop: RAII ownership of a
  background task (default for a task that must not outlive its owner). `JoinSet` and `tokio::time::timeout` give the
  same property for sets and deadlines.

```rust
use std::time::Duration;
use tokio_util::sync::CancellationToken;
use tokio_util::task::AbortOnDropHandle;

#[tokio::main(flavor = "current_thread", start_paused = true)]
async fn main() {
    let token = CancellationToken::new();
    let child = token.child_token();
    {
        let _guard = token.clone().drop_guard(); // cancels when this scope ends
        let _bg = AbortOnDropHandle::new(tokio::spawn(async {
            tokio::time::sleep(Duration::from_secs(3600)).await; // aborted at scope end
        }));
    }
    child.cancelled().await; // already cancelled by the guard
    assert!(token.is_cancelled());
}
```

## Web servers

axum and hyper expose graceful shutdown by taking a future: pass `shutdown_signal()` (or `token.cancelled_owned()`) to
`axum::serve(..).with_graceful_shutdown(fut)`. The server stops accepting, lets in-flight requests finish, then
returns; wrap it in your drain deadline. See `references/crates/web-http.md`.

## Performance notes

- `CancellationToken::cancelled()` is cheap to poll; clone tokens per task, not per iteration.  Keep the child-token tree
  shallow: one per subsystem, not one per request.
- `biased;` with the cancellation branch first avoids polling a busy stream before noticing cancellation.
- Drop-based cancellation is free at runtime; expensive cleanup belongs in a bounded drain phase, not in `Drop`.

## Sources

- https://docs.rs/tokio/1.54.1/tokio/macro.select.html
- https://docs.rs/tokio-util/0.7.20/tokio_util/sync/struct.CancellationToken.html
- https://docs.rs/tokio-util/0.7.20/tokio_util/task/task_tracker/struct.TaskTracker.html
- https://docs.rs/tokio-util/0.7.20/tokio_util/task/struct.AbortOnDropHandle.html
- https://tokio.rs/tokio/topics/shutdown
- https://docs.rs/tokio/1.54.1/tokio/signal/index.html

Verified against Rust 1.100.1, tokio 1.54.1, tokio-util 0.7.20 on 2026-12-03.
