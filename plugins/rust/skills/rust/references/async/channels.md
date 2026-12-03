# Channels and Message Passing

Choosing and using channels: std mpsc, crossbeam-channel, tokio::sync, async-channel, and flume, with backpressure,
closing, and select patterns.

Applies to: Rust 1.85-1.100.1, edition 2024. Crates: tokio 1.54.1, crossbeam-channel 0.5.17, async-channel 2.5.0,
flume 0.12.0.

## Contents

- Defaults and decision table
- Backpressure: bounded by default
- Closing semantics
- std::sync::mpsc
- crossbeam-channel
- tokio::sync channels
- async-channel and flume
- Select patterns
- Performance notes
- Sources

## Defaults and decision table

Default: bounded channel from the ecosystem that matches the consumer (sync consumer: std/crossbeam; async consumer:
tokio). Project conventions win.

| Situation | Use |
| --- | --- |
| Threads only, one consumer, no select | `std::sync::mpsc::sync_channel(n)` |
| Threads only, many consumers (work queue), or `select!`, or timeouts/tick | `crossbeam-channel` |
| Async tasks, many producers -> one consumer | `tokio::sync::mpsc::channel(n)` |
| One reply to one request | `tokio::sync::oneshot` |
| Every subscriber sees every message | `tokio::sync::broadcast` |
| Only the latest value matters (config, status) | `tokio::sync::watch` |
| Async work queue with many consumers, runtime-agnostic | `async-channel` |
| Bridge sync and async code with one type, MPMC | `flume` (sync and async handles on the same channel) |
| Library code that must not pick a runtime | `async-channel` or `flume`, not tokio channels |

tokio's `tokio::sync` channels work under any executor (no tokio runtime needed to poll them).

## Backpressure: bounded by default

An unbounded channel moves overload into memory growth. Default: bounded, with a capacity derived from a latency or
memory budget (tens to low thousands), and an explicit overflow policy:

| Policy | Call |
| --- | --- |
| Wait (propagate backpressure) | `send(..)` / `send(..).await` |
| Fail fast (shed load, return 503) | `try_send` -> `Full` |
| Bounded wait | `send_timeout` (crossbeam, std `SyncSender` has none) / `tokio::time::timeout(d, tx.send(..))` |
| Drop oldest / keep latest | `watch`, or a bounded `broadcast` (receivers see `Lagged`) |

Use unbounded only when the producer is provably bounded elsewhere (e.g. one message per already-limited request) and
document why. `tokio::sync::mpsc::unbounded_channel` and `std::sync::mpsc::channel` are the unbounded forms.

## Closing semantics

All of these follow one rule: the channel closes for receivers when every `Sender` is dropped (after buffered messages
drain), and for senders when the receiver is dropped.

| Event | std / crossbeam | tokio mpsc |
| --- | --- | --- |
| All senders dropped | `recv()` -> `Err(RecvError)` once empty; `for x in rx` ends | `recv().await` -> `None` once empty |
| Receiver dropped | `send` -> `Err(SendError(msg))` (message returned) | `send` -> `Err(SendError(msg))` |
| Explicit close | none | `Receiver::close()` stops new sends, buffered messages still drain |

Consequences: a clone of the sender kept alive (e.g. captured in the consumer task) means the loop never ends; drop or
move the original `tx` into the last producer. Always handle `Err` from `send` (the consumer is gone: stop producing).

## std::sync::mpsc

`sync_channel(n)` is bounded (`n == 0` is a rendezvous channel). `Sender`/`SyncSender` are `Clone` and `Send`;
`Receiver` is `Send` but not `Sync` (one consumer). `recv_timeout`, `try_recv`, and iteration (`rx.iter()`,
`rx.try_iter()`) are available. There is no select; reach for crossbeam when you need it.



## crossbeam-channel

`bounded(n)` / `unbounded()`; both ends are `Clone` (MPMC: each message goes to exactly one receiver), and
`Sender`/`Receiver` are `Sync`. Adds `select!`, `recv_timeout`/`send_timeout`, and the timer channels `after(d)`,
`tick(d)`, `never()`. `bounded(0)` is a rendezvous channel.

```rust
use crossbeam_channel::{bounded, select, tick};
use std::time::Duration;

fn main() {
    let (tx, rx) = bounded::<u32>(4);
    let worker = std::thread::spawn(move || {
        let heartbeat = tick(Duration::from_millis(5));
        let mut total = 0;
        loop {
            select! {
                recv(rx) -> msg => match msg {
                    Ok(n) => total += n,
                    Err(_) => break, // all senders gone
                },
                recv(heartbeat) -> _ => {} // periodic housekeeping
            }
        }
        total
    });
    (1..=4).for_each(|n| tx.send(n).unwrap());
    drop(tx);
    assert_eq!(worker.join().unwrap(), 10);
}
```

crossbeam `select!` picks randomly among ready arms; `Select` (the non-macro API) is for a dynamic set of channels.

## tokio::sync channels

| Type | Shape | Key calls |
| --- | --- | --- |
| `mpsc::channel(n)` | bounded MPSC | `send().await`, `try_send`, `reserve().await` -> `Permit`, `recv().await`, `blocking_send`/`blocking_recv` (sync code), `Sender::closed().await` |
| `mpsc::unbounded_channel()` | unbounded MPSC | `send` (sync, never waits) |
| `oneshot::channel()` | one value, one sender, one receiver | `tx.send(v)`, `rx.await`, `tx.closed()` |
| `broadcast::channel(n)` | MPMC fan-out; each receiver gets every message (`T: Clone`) | `send`, `subscribe`, `recv().await` -> `Lagged(n)` when a receiver falls `n` behind |
| `watch::channel(init)` | one slot, latest value | `send`, `send_modify`, `borrow()`, `changed().await`, `wait_for(pred).await` |

Rules:

- `mpsc::channel(0)` panics; capacity is at least 1.
- Request/response: send a `oneshot::Sender` inside the request message.
- `reserve().await` before building an expensive message avoids doing the work when the queue is full; the permit is
  consumed with `permit.send(msg)`.
- `watch::Ref` from `borrow()` holds a read lock: never hold it across `.await`; clone the value out.
- `broadcast` drops the oldest messages for slow receivers; handle `RecvError::Lagged(n)` (log and continue) and
  `RecvError::Closed`.

```rust
use tokio::sync::{mpsc, oneshot};

enum Cmd {
    Get { reply: oneshot::Sender<u64> },
    Add(u64),
}

#[tokio::main]
async fn main() {
    let (tx, mut rx) = mpsc::channel::<Cmd>(16);
    let actor = tokio::spawn(async move {
        let mut state = 0u64;
        while let Some(cmd) = rx.recv().await {
            match cmd {
                Cmd::Add(n) => state += n,
                Cmd::Get { reply } => {
                    let _ = reply.send(state); // requester may have gone away
                }
            }
        }
        state // loop ends when every Sender is dropped
    });
    tx.send(Cmd::Add(2)).await.unwrap();
    tx.send(Cmd::Add(3)).await.unwrap();
    let (reply, got) = oneshot::channel();
    tx.send(Cmd::Get { reply }).await.unwrap();
    assert_eq!(got.await.unwrap(), 5);
    drop(tx);
    assert_eq!(actor.await.unwrap(), 5);
}
```

```rust
use tokio::sync::{broadcast, broadcast::error::RecvError, watch};

#[tokio::main]
async fn main() {
    let (tx, mut rx) = broadcast::channel::<u32>(2);
    (0..4).for_each(|i| drop(tx.send(i)));
    assert_eq!(rx.recv().await, Err(RecvError::Lagged(2))); // 0 and 1 were overwritten
    assert_eq!(rx.recv().await, Ok(2));

    let (wtx, mut wrx) = watch::channel(String::from("v1")); // only the latest value is kept
    wtx.send_modify(|s| s.push_str("-patched"));
    wrx.changed().await.unwrap();
    let current = wrx.borrow_and_update().clone(); // clone out; never hold the Ref across .await
    assert_eq!(current, "v1-patched");
}
```

## async-channel and flume

Both are MPMC (cloneable receivers), bounded or unbounded, runtime-agnostic.

- `async-channel` 2.5.0: `bounded(n)`, `send().await`, `recv().await`, `try_send`/`try_recv`, `close()`; the `Receiver`
  implements `futures::Stream`. Choose it for async-only MPMC work queues.
- `flume` 0.12.0: `bounded`/`unbounded`; each end offers both blocking (`send`, `recv`) and async (`send_async`,
  `recv_async`) methods, so one channel can bridge a thread and a task. `Selector` for multi-channel select.

```rust
#[tokio::main]
async fn main() {
    let (tx, rx) = flume::bounded::<u32>(8);
    let producer = std::thread::spawn(move || (0..3).for_each(|i| tx.send(i).unwrap())); // blocking side
    let mut got = Vec::new();
    while let Ok(v) = rx.recv_async().await {
        got.push(v); // async side; Err once every sender is dropped
    }
    producer.join().unwrap();
    assert_eq!(got, [0, 1, 2]);

    let (atx, arx) = async_channel::bounded::<&str>(2);
    atx.send("a").await.unwrap();
    atx.close(); // receivers drain the buffer, then get Err(RecvError)
    assert_eq!(arx.recv().await, Ok("a"));
    assert!(arx.recv().await.is_err());
}
```

## Select patterns

| Goal | Pattern |
| --- | --- |
| Consume until shutdown (async) | `tokio::select! { biased; _ = shutdown.cancelled() => break, msg = rx.recv() => .. }` |
| Timeout on a receive | `tokio::time::timeout(d, rx.recv()).await` (cancel-safe) |
| Merge several receivers | `tokio_stream::StreamExt::merge` / `futures::stream::select`, or a `select!` loop |
| Sync multi-channel wait | `crossbeam_channel::select!` |
| Many senders, fair consumption | one bounded channel; do not select over many unbounded queues |

`tokio::select!` cancels the losing branches by dropping their futures. `mpsc::Receiver::recv`,
`broadcast::Receiver::recv`, and `watch::Receiver::changed` are cancel-safe, so a losing branch loses no message. A
losing `Sender::send` sends nothing but drops the message it owned: use `reserve()` + `permit.send` in `select!`
branches to keep it. See `references/async/cancellation-shutdown.md`.

```rust
use tokio::sync::mpsc;
use tokio_util::sync::CancellationToken;

#[tokio::main]
async fn main() {
    let (tx, mut rx) = mpsc::channel::<u32>(4);
    let stop = CancellationToken::new();
    let worker = tokio::spawn({
        let stop = stop.clone();
        async move {
            let mut seen = 0;
            loop {
                tokio::select! {
                    biased; // check stop first so a busy channel cannot starve shutdown
                    _ = stop.cancelled() => break,
                    msg = rx.recv() => match msg {
                        Some(n) => seen += n,
                        None => break, // every Sender dropped and queue drained
                    },
                }
            }
            seen
        }
    });
    tx.send(1).await.unwrap();
    tx.send(2).await.unwrap();
    drop(tx);
    assert_eq!(worker.await.unwrap(), 3);
    stop.cancel();
}
```

## Performance notes

- Message size: send small values or `Arc`/`Box`ed payloads; a channel memcpy's `T` per hop. Batch tiny messages (send
  `Vec<T>` chunks) to amortize wakeups.
- Bounded channels double as a rate limiter and cap memory; `try_send` on a hot path never blocks.
- std mpsc is crossbeam-derived since 1.67 and is competitive for simple SPSC/MPSC; crossbeam wins with `select!`,
  MPMC, and tuned contention.
- `broadcast` clones the value per receiver on each `recv`: wrap large payloads in `Arc`.

## Sources

- https://doc.rust-lang.org/std/sync/mpsc/index.html
- https://docs.rs/crossbeam-channel/0.5.17/crossbeam_channel/
- https://docs.rs/tokio/1.54.1/tokio/sync/index.html
- https://docs.rs/tokio/1.54.1/tokio/macro.select.html
- https://docs.rs/async-channel/2.5.0/async_channel/
- https://docs.rs/flume/0.12.0/flume/

Verified against Rust 1.100.1, tokio 1.54.1, crossbeam-channel 0.5.17, async-channel 2.5.0, flume 0.12.0 on 2026-12-03.
