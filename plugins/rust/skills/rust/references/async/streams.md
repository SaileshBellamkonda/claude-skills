# Streams

Async sequences: the `Stream` trait, `StreamExt` combinators, producing streams, bounded-concurrency pipelines, and
backpressure.

Applies to: Rust 1.85-1.100.1, edition 2024. Crates: futures 0.3.34, tokio-stream 0.1.19, async-stream 0.3.6,
tokio 1.54.1.

## Contents

- Defaults
- The Stream trait and consuming
- Producing streams
- Bounded concurrency: buffered and buffer_unordered
- Timeouts, merging, and wrappers
- Backpressure
- Unstable: async iterators and gen blocks
- Performance notes
- Sources

## Defaults

- `std` has no stable `Stream`: it is `futures_core::Stream` (re-exported by `futures` and `tokio-stream`). An async
  iterator trait in `std` (`async_iterator`) and `gen` blocks are unstable; never emit them. Project conventions win.
- Consume with `while let Some(x) = stream.next().await` (`StreamExt::next` is cancel-safe; see
  `references/async/cancellation-shutdown.md`).
- Import ONE `StreamExt`: `tokio_stream::StreamExt` in tokio code, `futures::StreamExt` elsewhere. Both in scope makes
  method calls ambiguous.
- Concurrency over items: `buffer_unordered(n)` / `buffered(n)` / `for_each_concurrent(n, ..)` with an explicit `n`;
  never `collect` an unbounded stream of futures into a `Vec` and `join_all` it.
- Produce with channels (`tokio_stream::wrappers::ReceiverStream`) or `async-stream`'s `stream!`; hand-implement
  `Stream` (with `pin-project-lite`) only for a combinator or I/O adapter.
- Library APIs take `impl Stream<Item = T> + Send` (and return `impl Stream`), not a concrete runtime type.

## The Stream trait and consuming

`trait Stream { type Item; fn poll_next(self: Pin<&mut Self>, cx: &mut Context<'_>) -> Poll<Option<Self::Item>>; }`:
`Ready(Some)` yields, `Ready(None)` ends it, `Pending` registers the waker. After `None`, do not poll again (`fuse()`).
`StreamExt::next()` needs `Self: Unpin`; pin with `std::pin::pin!` (stack) or `Box::pin` (heap) first.

| Task | Call |
| --- | --- |
| Iterate | `while let Some(x) = s.next().await { .. }` |
| Fallible items | `TryStreamExt::try_next`, `try_collect`, `try_for_each` (`futures`) |
| Transform | `map`, `filter`, `filter_map`, `then` (async fn per item, sequential), `take`, `skip`, `take_while`, `chain`, `zip` |
| Gather | `collect::<Vec<_>>().await` (only when bounded), `fold`, `count` |
| Make from iterator / state | `stream::iter(it)`, `stream::unfold(state, \|s\| async { .. })`, `stream::repeat_with` |

```rust
use futures::stream::{self, StreamExt};
use std::pin::pin;

#[tokio::main]
async fn main() {
    let mut s = pin!(stream::iter(1..=5).filter(|n| std::future::ready(n % 2 == 1)).map(|n| n * 10));
    let mut out = Vec::new();
    while let Some(x) = s.next().await {
        out.push(x);
    }
    assert_eq!(out, [10, 30, 50]);

    // unfold: paginated source; state = next page, None ends the stream
    let pages = stream::unfold(0u32, |page| async move {
        (page < 3).then(|| (vec![page; 2], page + 1))
    });
    let flat: Vec<u32> = pages.flat_map(stream::iter).collect().await;
    assert_eq!(flat, [0, 0, 1, 1, 2, 2]);
}
```

## Producing streams

| Approach | Use |
| --- | --- |
| `ReceiverStream::new(rx)` (tokio-stream) | a task pushes into a bounded `mpsc`; the stream is the receiver |
| `async_stream::stream! { yield x; }` | write the producer as straight-line async code; `try_stream!` for `Result` items (`?` ends the stream with the error) |
| `stream::unfold` / `stream::iter` | state machines and finite sequences |
| `impl Stream` by hand | combinators and adapters over `poll_next` |

`stream!` bodies may `.await` and `yield`; the stream is lazy and runs only when polled, and dropping it cancels the body.
Return it as `impl Stream<Item = T>` or `Pin<Box<dyn Stream<Item = T> + Send>>`.

```rust
use async_stream::try_stream;
use futures::{pin_mut, Stream, StreamExt};
use std::io;

fn lines(n: u32) -> impl Stream<Item = Result<String, io::Error>> {
    try_stream! {
        for i in 0..n {
            tokio::task::yield_now().await; // any async work
            if i == 3 {
                Err(io::Error::other("boom"))?; // yields Err and ends the stream
            }
            yield format!("line {i}");
        }
    }
}

#[tokio::main]
async fn main() {
    let s = lines(10);
    pin_mut!(s);
    let mut ok = 0;
    while let Some(item) = s.next().await {
        match item {
            Ok(_) => ok += 1,
            Err(e) => {
                assert_eq!(e.to_string(), "boom");
                break;
            }
        }
    }
    assert_eq!(ok, 3);
}
```

## Bounded concurrency: buffered and buffer_unordered

`stream.map(|x| async move { .. })` yields futures; `.buffer_unordered(n)` polls up to `n` of them concurrently and
yields results in COMPLETION order; `.buffered(n)` also runs `n` at a time but yields in INPUT order (head-of-line
blocking: one slow item delays later ones). `for_each_concurrent(n, f)` is the sink form (`n = None` is unbounded:
avoid). All run on the current task, not spawned: they borrow freely but use one thread; CPU-heavy work needs `spawn`.

| Need | Use |
| --- | --- |
| Results in any order, max throughput | `buffer_unordered(n)` |
| Results in input order | `buffered(n)` |
| Run for side effects, no results | `for_each_concurrent(n, ..)` |
| Parallel across threads | `map(|x| tokio::spawn(..))` then `buffer_unordered(n)` over the `JoinHandle`s, or a `JoinSet` + `Semaphore` (`references/async/tokio.md`) |
| Stop at first error | `buffer_unordered(n)` over `Result` futures, then `TryStreamExt::try_collect` (drops the rest on `Err`) |

Pick `n` from the downstream limit (connection pool size, rate limit); a typical start is 8-64. Cancel on drop: dropping
the stream drops all in-flight futures.

```rust
use futures::stream::{self, StreamExt};
use std::sync::atomic::{AtomicUsize, Ordering};
use std::time::Duration;

#[tokio::main(flavor = "current_thread", start_paused = true)]
async fn main() {
    let (now, peak) = (AtomicUsize::new(0), AtomicUsize::new(0));
    let results: Vec<u32> = stream::iter(0..10u32)
        .map(|i| {
            let (now, peak) = (&now, &peak);
            async move {
                let cur = now.fetch_add(1, Ordering::SeqCst) + 1;
                peak.fetch_max(cur, Ordering::SeqCst);
                tokio::time::sleep(Duration::from_millis(u64::from(10 - i))).await;
                now.fetch_sub(1, Ordering::SeqCst);
                i
            }
        })
        .buffer_unordered(3) // at most 3 in flight
        .collect()
        .await;
    assert_eq!(results.len(), 10);
    assert!(peak.load(Ordering::SeqCst) <= 3);
    assert_ne!(results, (0..10).collect::<Vec<_>>()); // completion order, not input order
}
```

## Timeouts, merging, and wrappers

With `tokio_stream::StreamExt` (feature `time` for the timing ones):

| Need | Call |
| --- | --- |
| Per-item deadline | `s.timeout(d)` -> items are `Result<T, Elapsed>` |
| Rate limit | `s.throttle(d)` |
| Interleave streams | `a.merge(b)` (tokio-stream) or `futures::stream::select(a, b)` |
| Dynamic keyed set of streams | `tokio_stream::StreamMap` |
| Channel/timer to stream | `wrappers::{ReceiverStream, BroadcastStream, WatchStream, IntervalStream}`; `BroadcastStream` yields `Err(Lagged)` |
| Stream from `AsyncRead` | `tokio_util::io::ReaderStream`; frames: `tokio_util::codec::FramedRead` |

`StreamExt::next` on `ReceiverStream` ends when every `Sender` is dropped, like `Receiver::recv` returning `None`.

## Backpressure

Streams are pull-based: the consumer sets the pace, as long as every stage is lazy and every buffer is bounded.

- Channel-backed streams: use a bounded `mpsc` (capacity from a memory/latency budget); a full channel suspends the
  producer's `send().await`.
- `buffer_unordered(n)` is the concurrency bound; do not add an unbounded channel after it.
- A slow consumer of `broadcast`/`BroadcastStream` loses messages (`Lagged`), it does not slow the producer.
- Do not `collect` an unbounded stream; `chunks`/`chunks_timeout` (tokio-stream, `time`) or `ready_chunks(n)`
  (futures) batch for batched writes.
- For fan-out to many consumers with limits, give each consumer its own bounded channel.

## Unstable: async iterators and gen blocks

`std::async_iter::AsyncIterator` and `gen` blocks are still unstable at 1.100.1. Do not emit them; `gen` is a reserved
keyword in edition 2024, so name nothing `gen`. Use `Stream` from `futures-core` (`async-stream` for generator syntax)
until they stabilize.

## Performance notes

- `stream::iter(..).map(async_fn).buffer_unordered(n)` runs inside one task; it is built on `FuturesUnordered`, which
  polls only the futures that were woken. For CPU work spawn onto a pool.
- Each combinator is a state machine with no allocation; `Box::pin` / `dyn Stream` allocates once per stream and adds a
  virtual call per item: keep it at API boundaries.
- Per-item overhead is roughly a poll plus a waker check: batch tiny items (`chunks`, `ready_chunks`) before async work.
- `then` runs one future at a time (sequential); `buffered(1)` is equivalent but composable with larger `n` later.

## Sources

- https://docs.rs/futures/0.3.34/futures/stream/index.html
- https://docs.rs/futures-core/0.3.34/futures_core/stream/trait.Stream.html
- https://docs.rs/tokio-stream/0.1.19/tokio_stream/
- https://docs.rs/async-stream/0.3.6/async_stream/
- https://docs.rs/tokio-util/0.7.20/tokio_util/
- https://doc.rust-lang.org/stable/releases.html

Verified against Rust 1.100.1, futures 0.3.34, tokio-stream 0.1.19, async-stream 0.3.6 on 2026-12-03.
