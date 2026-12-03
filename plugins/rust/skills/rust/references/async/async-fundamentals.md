# Async Fundamentals

The Future/poll model, `async`/`.await`, pinning, wakers, async in traits and closures, and the blocking-vs-async rules.

Applies to: Rust 1.85-1.100.1, edition 2024 (notes for 2021). Crates: tokio 1.54.1, pin-project-lite 0.2.19,
async-trait 0.1.92, trait-variant 0.1.3.

## Contents

- Defaults
- The Future and poll model
- async fn, async blocks, .await
- Pin and Unpin
- Waker and a minimal executor
- Async fn in traits and the Send-bound problem
- Async closures, IntoFuture, recursion
- Executors are libraries
- Blocking vs async
- Performance notes
- Sources

## Defaults

- Write `async fn` and `.await`; implement `Future` by hand only for combinators, adapters, and primitives. Project
  conventions win.
- Native `async fn` in traits (since 1.75) for static dispatch; `async-trait` only when you need `dyn Trait`.
- In a public trait, spell the Send bound: `fn f(&self) -> impl Future<Output = T> + Send;`.
- Async closures (`async |x| ..`, since 1.85) over `|x| async move { .. }` when the closure borrows its captures.
- Pin on the stack with `std::pin::pin!`, on the heap with `Box::pin`. Do not use `pin-utils` (unmaintained).
- Never block inside async code (see "Blocking vs async"); libraries stay runtime-agnostic unless they must spawn.

## The Future and poll model

`trait Future { type Output; fn poll(self: Pin<&mut Self>, cx: &mut Context<'_>) -> Poll<Self::Output>; }`

- A future is an inert state machine: nothing runs until polled. `.await` polls the inner future; on `Pending` the
  whole task yields to the executor.
- A future returning `Pending` must have registered `cx.waker()` with whatever will make progress possible; the event
  source calls `wake()` and the executor polls again. A missed wake hangs the task.
- Polling after `Ready` may panic: do not poll a completed future (`futures::future::Fuse` guards it).
- Dropping a future cancels it at its last `.await` (`references/async/cancellation-shutdown.md`).
- An `async fn` future is as large as the state live across its awaits: big locals held over `.await` bloat every task.

## async fn, async blocks, .await

- `async fn f(x: &str) -> T` desugars to `fn f(x: &str) -> impl Future<Output = T> + '_`. Edition 2024 captures all
  in-scope lifetimes and generics in return-position `impl Trait`; `use<..>` (since 1.82) opts out.
- `async { .. }` is an anonymous future; `async move { .. }` owns its captures (needed to spawn). `.await` is legal only
  in an async context. `Future` and `IntoFuture` are in the edition-2024 prelude.
- `?` works in async fns/blocks returning `Result`; annotate a bare block: `async { Ok::<_, MyError>(v) }`.
- Spawned futures must be `Send + 'static` on a multi-thread runtime: no `Rc`, no `MutexGuard` or borrowed locals held
  across `.await`.

## Pin and Unpin

`Pin<P>` guarantees the pointee does not move until dropped, which self-referential `async` state machines need.
`Unpin` types (nearly everything hand-written) can be moved even when pinned.

| Need | Use |
| --- | --- |
| Pin on the stack to poll or `select!` | `let f = std::pin::pin!(fut);` -> `Pin<&mut F>` (since 1.68) |
| Own and type-erase on the heap | `Box::pin(fut)`; `Pin<Box<dyn Future<Output = T> + Send>>` |
| Poll again after a poll | `fut.as_mut().poll(cx)` |
| Field projection in a hand-written future | `pin-project-lite` (`pin_project!`) or `pin-project` |

- (since 1.97) `pin!` no longer deref-coerces its argument: pass the future itself; for a boxed future use `Box::pin` /
  `Box::into_pin`, not `pin!(boxed)`. Unsizing (`Pin<&mut dyn Future<Output = T>>`) still works.
- `Pin::new` needs `Unpin`; `Pin::new_unchecked` is `unsafe` and its safety contract changed slightly in 1.99, so prefer
  `pin!` / `Box::pin`.

```rust
use pin_project_lite::pin_project;
use std::future::Future;
use std::pin::{pin, Pin};
use std::task::{Context, Poll, Waker};

pin_project! {
    /// Maps the output of an inner future.
    struct Map<F, G> {
        #[pin]
        inner: F,
        f: Option<G>,
    }
}

impl<F: Future, G: FnOnce(F::Output) -> T, T> Future for Map<F, G> {
    type Output = T;
    fn poll(self: Pin<&mut Self>, cx: &mut Context<'_>) -> Poll<T> {
        let this = self.project();
        match this.inner.poll(cx) {
            Poll::Ready(v) => Poll::Ready((this.f.take().expect("polled after completion"))(v)),
            Poll::Pending => Poll::Pending,
        }
    }
}

fn main() {
    let mut fut = pin!(Map { inner: async { 20 }, f: Some(|x| x + 1) });
    let mut cx = Context::from_waker(Waker::noop()); // (since 1.85)
    assert_eq!(fut.as_mut().poll(&mut cx), Poll::Ready(21));
}
```

## Waker and a minimal executor

`Waker` is the handle an event source uses to reschedule a task; `Context` carries it into `poll`.

- `Waker::noop()` (since 1.85) returns a `&'static Waker` that does nothing: poll once in a test or probe readiness. A
  future that returns `Pending` under it is never woken.
- `std::task::Wake` (implement for `Arc<T>`) builds a real waker without `unsafe`; `RawWaker` is the `unsafe` route.
- Real programs use a runtime. A `block_on` like this is for tests and tools only.

```rust
use std::{future::Future, pin::pin, sync::Arc, task::{Context, Poll, Wake, Waker}, thread};

struct Unparker(thread::Thread);
impl Wake for Unparker {
    fn wake(self: Arc<Self>) {
        self.0.unpark();
    }
}

fn block_on<F: Future>(fut: F) -> F::Output {
    let mut fut = pin!(fut);
    let waker = Waker::from(Arc::new(Unparker(thread::current())));
    let mut cx = Context::from_waker(&waker);
    loop {
        if let Poll::Ready(v) = fut.as_mut().poll(&mut cx) {
            return v;
        }
        thread::park(); // spurious wakeups are fine: we re-poll
    }
}

fn main() {
    assert_eq!(block_on(async { 1 + 1 }), 2);
}
```

## Async fn in traits and the Send-bound problem

`async fn` in traits is stable (since 1.75) for static dispatch. The caller cannot name the returned future, so a
generic `T: Service` cannot prove the future is `Send`, and `tokio::spawn` fails. Options, in order of preference:

| Approach | When |
| --- | --- |
| `fn call(&self) -> impl Future<Output = R> + Send;` in the trait; impls still write `async fn` | you own the trait and need `Send` futures |
| `#[trait_variant::make(SendService: Send)]` on a local-futures trait (trait-variant 0.1.3) | want a `Send` and a non-`Send` trait from one definition |
| return `Pin<Box<dyn Future<Output = R> + Send + '_>>` | need `dyn Trait` without a macro |
| `#[async_trait]` (async-trait 0.1.92) | `dyn Trait` with several async methods; one allocation per call |

Not stable (never emit): return-type notation (`T::call(..): Send`) and `async fn` in `dyn Trait` without boxing. A
`pub` trait with a bare `async fn` triggers the `async_fn_in_trait` lint unless Send-ness is stated or the lint allowed.

```rust
use std::future::Future;

trait Fetch {
    // Explicit Send bound: usable from spawned tasks. Impls may use `async fn`.
    fn fetch(&self, id: u32) -> impl Future<Output = String> + Send;
}

struct Local;

impl Fetch for Local {
    async fn fetch(&self, id: u32) -> String {
        format!("item-{id}")
    }
}

#[trait_variant::make(SendStore: Send)] // generates `SendStore` (Send futures); `Store` keeps local futures
trait Store {
    async fn get(&self, key: u32) -> Option<String>;
}

impl SendStore for Local {
    async fn get(&self, key: u32) -> Option<String> {
        (key == 1).then(|| "one".to_string())
    }
}

#[tokio::main]
async fn main() {
    static L: Local = Local;
    assert_eq!(tokio::spawn(L.fetch(7)).await.unwrap(), "item-7"); // Send bound makes spawn legal
    assert_eq!(SendStore::get(&L, 1).await.as_deref(), Some("one")); // name the trait: Store has a blanket impl
}
```

## Async closures, IntoFuture, recursion

- (since 1.85) `async |args| body` returns a future that may borrow from the closure's own captures, which
  `|args| async move { .. }` cannot express. `AsyncFn`, `AsyncFnMut`, `AsyncFnOnce` are in the prelude; bound with
  `F: AsyncFn(A) -> R`. Below MSRV 1.85 use `F: Fn(A) -> Fut, Fut: Future`.
- `IntoFuture` makes `value.await` work on a builder (builder-then-`.await`); name the future type with a struct or a
  boxed future.
- Async recursion needs indirection (stable since 1.77): box the recursive call.

```rust
use std::future::{ready, IntoFuture, Ready};

async fn apply_twice(f: impl AsyncFn(u32) -> u32, x: u32) -> u32 {
    let once = f(x).await;
    f(once).await
}

struct Request(String);

impl IntoFuture for Request {
    type Output = String;
    type IntoFuture = Ready<String>;
    fn into_future(self) -> Self::IntoFuture {
        ready(format!("GET {}", self.0))
    }
}

async fn depth(n: u32) -> u32 {
    if n == 0 { 0 } else { 1 + Box::pin(depth(n - 1)).await }
}

fn main() {
    let offset = String::from("abc"); // borrowed by the async closure, not moved
    let _ = apply_twice(async |n: u32| n + offset.len() as u32, 1);
    let _ = Request("/x".into()).into_future();
    let _ = depth(3);
}
```

## Executors are libraries

`std` defines `Future`, `Waker`, `Context` but ships no executor. The runtime (tokio, smol, embassy for embedded) is the
application's dependency, not the library's.

- Default: tokio for services (`references/async/tokio.md`); project conventions win.
- A library accepts futures/closures and returns futures; if it must spawn, take a spawner or a
  `tokio::runtime::Handle` rather than calling `tokio::spawn` implicitly.
- Do not nest `block_on` inside async code; bridge sync-to-async with `spawn_blocking`. Runtime I/O types (e.g.
  `tokio::net::TcpStream`) must be driven by their own runtime.

## Blocking vs async

A task that does not reach `.await` for long blocks every other task on its worker thread; keep the gap between awaits
under roughly 10-100 microseconds.

| Work | Do |
| --- | --- |
| File I/O, `std::net`, DNS | `tokio::fs` / `tokio::net`, or `spawn_blocking` |
| CPU-heavy (hashing, compression, big parses) | `tokio::task::spawn_blocking`, or rayon (`references/async/data-parallelism.md`) |
| `std::thread::sleep` | `tokio::time::sleep(..).await` |
| `std::sync::Mutex` held briefly, no `.await` inside | fine |
| Blocking `recv` on `std::sync::mpsc` | async channel (`references/async/channels.md`) |
| Sync library with unavoidable blocking calls | wrap the whole call in `spawn_blocking` |

Detect starvation with `tokio-console` (the app needs `RUSTFLAGS="--cfg tokio_unstable"`); clippy's `await_holding_lock`
catches guards held across `.await`.

## Performance notes

- Deep `.await` chains inline into one state machine. `Box::pin` and `dyn` add an allocation and an indirect call per
  future: avoid in hot paths, keep for plugin boundaries. `async-trait` boxes per call; native async-in-traits does not.
- Spawn only what must run concurrently; awaiting directly is cheaper than `spawn` + `JoinHandle`. Join independent
  futures that borrow locals with `join!` / `try_join!` instead of spawning.
- `wake_by_ref` followed by `Pending` re-queues the task immediately: fine as a cooperative yield, never as a wait.

## Sources

- https://doc.rust-lang.org/std/future/trait.Future.html
- https://doc.rust-lang.org/std/task/struct.Waker.html
- https://doc.rust-lang.org/std/pin/macro.pin.html
- https://doc.rust-lang.org/std/ops/trait.AsyncFn.html
- https://rust-lang.github.io/async-book/
- https://blog.rust-lang.org/2023/12/21/async-fn-rpit-in-traits.html
- https://blog.rust-lang.org/2025/02/20/Rust-1.85.0.html
- https://docs.rs/pin-project-lite/0.2.19/pin_project_lite/
- https://docs.rs/async-trait/0.1.92/async_trait/
- https://docs.rs/trait-variant/0.1.3/trait_variant/
- https://doc.rust-lang.org/stable/releases.html

Verified against Rust 1.100.1, pin-project-lite 0.2.19, async-trait 0.1.92, trait-variant 0.1.3 on 2026-12-03.
