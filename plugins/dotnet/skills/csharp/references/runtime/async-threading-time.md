# Async, Threading and Time

Task combinators, parallel loops, channels, locks, timers, `TimeProvider`, cancellation sources and thread pool guidance.
Applies to: .NET 5–11

## Contents

- [Task combinators](#task-combinators)
- [ConfigureAwait](#configureawait)
- [Parallel.ForEachAsync](#parallelforeachasync)
- [Channels](#channels)
- [Locks and atomics](#locks-and-atomics)
- [PeriodicTimer](#periodictimer)
- [TimeProvider](#timeprovider)
- [CancellationTokenSource](#cancellationtokensource)
- [TaskCompletionSource](#taskcompletionsource)
- [AsyncLocal](#asynclocal)
- [Thread pool guidance](#thread-pool-guidance)
- [Runtime async in .NET 11](#runtime-async-in-net-11)
- [Pitfalls](#pitfalls)
- [Sources](#sources)

Language-level `async`/`await`, `ValueTask`, async streams and iterators: [../language/async-and-iterators.md](../language/async-and-iterators.md).

## Task combinators

```csharp
public static async Task<string[]> FetchAllAsync(
    HttpClient client,
    IReadOnlyList<Uri> uris,
    CancellationToken cancellationToken = default)
{
    List<Task<string>> tasks = new(uris.Count);
    foreach (Uri uri in uris)
    {
        tasks.Add(client.GetStringAsync(uri, cancellationToken));
    }

    return await Task.WhenAll(tasks).ConfigureAwait(false);
}
```

| API | Tag | Behavior |
|---|---|---|
| `Task.WhenAll(tasks)` | | Completes when all complete; `await` rethrows only the first exception, the rest are on `whenAllTask.Exception.InnerExceptions` |
| `Task.WhenAny(tasks)` | | Returns the first finished task; the others keep running, so cancel them yourself |
| `Task.WhenEach(tasks)` | `.NET 9+` | `IAsyncEnumerable<Task<T>>` yielding tasks in completion order |
| `task.WaitAsync(timeout, ct)` | `.NET 6+` | Stops waiting on timeout (`TimeoutException`) or token; the underlying work is not cancelled |
| `Task.Delay(delay, timeProvider, ct)` | `.NET 8+` | Delay on a fake or custom clock |

```csharp
await foreach (Task<string> finished in Task.WhenEach(tasks))   // .NET 9+
{
    string body = await finished.ConfigureAwait(false);          // already complete: no suspension
    Handle(body);
}

string result = await slowTask.WaitAsync(TimeSpan.FromSeconds(5), cancellationToken).ConfigureAwait(false);
```

- Create tasks first, then await them: awaiting inside the loop that starts them serializes the work.
- Do not use `Task.WhenAny` in a loop to drain tasks (quadratic); use `Task.WhenEach` on `.NET 9+` or a channel.
- `WaitAsync` bounds the wait only; pass the same token to the operation itself to stop work.
- `Task.Run` offloads CPU-bound work from a UI or request thread; never wrap already-async I/O in `Task.Run`.
- Return `Task`/`ValueTask` directly (no `async`) when the method only forwards another task and has no `using`/`try` around it.
- Exceptions thrown before the first `await` in an `async` method are captured in the returned task, not thrown synchronously; validate arguments with a non-async wrapper when callers expect eager `ArgumentException`.

## ConfigureAwait

- **Library code:** `await x.ConfigureAwait(false)` on every await so the library never depends on a captured `SynchronizationContext`.
- Application code (UI handlers, controllers): omit it where the context matters (UI updates). ASP.NET Core has no `SynchronizationContext`, but libraries should still use it.
- `.NET 8` `ConfigureAwaitOptions` (non-generic `Task` for `SuppressThrowing`):

```csharp
await task.ConfigureAwait(ConfigureAwaitOptions.SuppressThrowing);   // wait without observing the exception
await task.ConfigureAwait(ConfigureAwaitOptions.ForceYielding);      // always yield even if already complete
```

- `SuppressThrowing` waits for completion and swallows exceptions, including cancellation; check `task.IsFaulted` afterwards if you care.
- Async disposal: `await using (...).ConfigureAwait(false)` and `await foreach (...).ConfigureAwait(false)` in library code.

## Parallel.ForEachAsync

`.NET 6` bounded-concurrency async loop; the body gets a `CancellationToken` linked to the options token and to loop faults.

```csharp
ParallelOptions options = new()
{
    MaxDegreeOfParallelism = 8,
    CancellationToken = cancellationToken,
};

await Parallel.ForEachAsync(ids, options, async (int id, CancellationToken token) =>
{
    await ProcessAsync(id, token).ConfigureAwait(false);
}).ConfigureAwait(false);
```

- Set `MaxDegreeOfParallelism` explicitly for I/O; an unset (-1) value means processor count for `ForEachAsync`, and 0 or less than -1 throws.
- First unhandled exception cancels the remaining iterations and is rethrown; others are aggregated.
- Use it instead of `Task.WhenAll(items.Select(...))` when the item count is large and you need a concurrency cap.
- `Parallel.For`/`ForEach` are synchronous and block threads; do not call async methods inside them.

## Channels

`System.Threading.Channels`: async producer-consumer queues.

```csharp
Channel<string> channel = Channel.CreateBounded<string>(new BoundedChannelOptions(capacity: 100)
{
    FullMode = BoundedChannelFullMode.Wait,
    SingleReader = true,
    SingleWriter = false,
});

// Producer
await channel.Writer.WriteAsync("job", cancellationToken).ConfigureAwait(false);
channel.Writer.Complete();

// Consumer
await foreach (string job in channel.Reader.ReadAllAsync(cancellationToken).ConfigureAwait(false))
{
    await HandleAsync(job, cancellationToken).ConfigureAwait(false);
}
```

- Prefer bounded channels: they apply backpressure. `FullMode` options: `Wait`, `DropOldest`, `DropNewest`, `DropWrite`.
- Always call `Writer.Complete()` (or `Complete(exception)`) so readers finish.
- `SingleReader`/`SingleWriter` hints enable faster implementations; set them only when true.
- `Channel.CreateUnboundedPrioritized<T>()` `.NET 9` is unbounded and yields the element with the lowest priority value first, as ordered by `Comparer<T>.Default`, or by the `Comparer` of an `UnboundedPrioritizedChannelOptions<T>` passed to the options overload (`null` falls back to the default comparer).
- `TryWrite`/`TryRead` are the non-blocking forms; `WaitToReadAsync` + `TryRead` loops drain in batches.
- Hosted background work: pair a channel with `BackgroundService` ([hosting-di-configuration.md](hosting-di-configuration.md)).

## Locks and atomics

### System.Threading.Lock

`.NET 9` dedicated lock type; the C# `lock` statement uses it when the expression's static type is exactly `Lock`.

```csharp
public sealed class Counter
{
    private readonly Lock _gate = new();
    private int _count;

    public void Increment()
    {
        lock (_gate)
        {
            _count++;
        }
    }

    public int Snapshot()
    {
        using (_gate.EnterScope())
        {
            return _count;
        }
    }
}
```

- Declare the field as `Lock`, not `object`; with `object` the compiler uses `Monitor` and you lose the benefit.
- A thread may re-enter a lock; it must exit as many times as it entered. Never `await` while holding a `Lock` (the continuation may run on another thread).
- Always release via `lock`, `using (EnterScope())` or `try/finally`; keep lock ordering consistent to avoid deadlocks.
- `Lock` has `Enter`, `TryEnter` (with timeout overloads), `Exit`, `EnterScope` and `IsHeldByCurrentThread`.
- Do not lock on `this`, a `Type`, a string or any publicly reachable object.

### SemaphoreSlim for async mutual exclusion

```csharp
private readonly SemaphoreSlim _gate = new(initialCount: 1, maxCount: 1);

public async Task UpdateAsync(CancellationToken cancellationToken = default)
{
    await _gate.WaitAsync(cancellationToken).ConfigureAwait(false);
    try
    {
        await WriteAsync(cancellationToken).ConfigureAwait(false);
    }
    finally
    {
        _gate.Release();
    }
}
```

- `lock`, `Monitor` and `Lock` cannot span an `await`; `SemaphoreSlim.WaitAsync` can. It is not re-entrant.
- Use `new SemaphoreSlim(n)` for throttling concurrency; dispose when the owner is disposed.

### Interlocked, ReaderWriterLockSlim

- `Interlocked.Increment/Add/Exchange/CompareExchange/Read` for single-value atomics; `.NET 9` adds overloads for `byte`, `sbyte`, `short`, `ushort` and removes the reference-type constraint on the generic `Exchange<T>`/`CompareExchange<T>` (so `bool`, `char`, enums work).
- `ReaderWriterLockSlim` (`EnterReadLock`/`EnterWriteLock`, release in `finally`) has thread affinity and cannot span `await`; use it only for read-heavy synchronous shared state, otherwise prefer `Lock`, immutable snapshots with `Volatile.Read`/`Interlocked.Exchange`, or `ConcurrentDictionary` ([collections-and-linq.md](collections-and-linq.md)).
- `volatile` and `Volatile.Read/Write` give ordering for a single field, not atomic compound updates.

## PeriodicTimer

`.NET 6` async-friendly repeating timer; no overlapping callbacks, ticks do not queue up.

```csharp
public async Task RunAsync(CancellationToken cancellationToken)
{
    using PeriodicTimer timer = new(TimeSpan.FromSeconds(30));
    while (await timer.WaitForNextTickAsync(cancellationToken).ConfigureAwait(false))
    {
        await RefreshAsync(cancellationToken).ConfigureAwait(false);
    }
}
```

- `WaitForNextTickAsync` returns `false` after `Dispose` and throws `OperationCanceledException` on cancellation; only one consumer may wait at a time.
- If the body runs longer than the period, missed ticks coalesce rather than pile up.
- Prefer it to `System.Threading.Timer`/`System.Timers.Timer` for loops in `BackgroundService`; `Timer` callbacks run on the pool and can overlap.
- `new PeriodicTimer(period, timeProvider)` (`.NET 8`) makes the loop testable with `FakeTimeProvider`.

## TimeProvider

`.NET 8` `System.TimeProvider`: abstraction over clock, timestamps, timers and local time zone. Inject it; never call `DateTime.UtcNow` in code that needs testing.

```csharp
public sealed class SessionStore(TimeProvider timeProvider)
{
    private readonly Dictionary<string, DateTimeOffset> _expiry = [];

    public void Touch(string id) => _expiry[id] = timeProvider.GetUtcNow().AddMinutes(20);

    public bool IsExpired(string id) =>
        !_expiry.TryGetValue(id, out DateTimeOffset at) || timeProvider.GetUtcNow() >= at;
}

// Composition root
services.AddSingleton(TimeProvider.System);
```

- Members: `GetUtcNow()`, `GetLocalNow()`, `LocalTimeZone`, `GetTimestamp()`, `GetElapsedTime(start)`, `CreateTimer(callback, state, dueTime, period)`.
- Integrations (`.NET 8`): `Task.Delay(TimeSpan, TimeProvider, CancellationToken)`, `task.WaitAsync(TimeSpan, TimeProvider, CancellationToken)`, `new CancellationTokenSource(TimeSpan, TimeProvider)`, `Task.WhenAll`-style timeouts built from them.
- Tests: package `Microsoft.Extensions.TimeProvider.Testing` provides `FakeTimeProvider`.

```csharp
FakeTimeProvider clock = new(new DateTimeOffset(2026, 1, 1, 0, 0, 0, TimeSpan.Zero));
SessionStore store = new(clock);
store.Touch("a");
clock.Advance(TimeSpan.FromMinutes(21));        // fires fake timers and delays deterministically
bool expired = store.IsExpired("a");            // true
```

- Use `GetTimestamp`/`GetElapsedTime` for durations (monotonic) instead of subtracting two `DateTime` values; `Stopwatch.GetElapsedTime` is the non-injected equivalent.
- Durable orchestrator code takes time from `context.CurrentUtcDateTime` and durable timers, not `TimeProvider`: [../libs/durabletask/replay-safe-code.md](../libs/durabletask/replay-safe-code.md#skill-defaults-that-flip-in-orchestrator-code).
- Date and time type guidance: [numerics-dates.md](numerics-dates.md).

## CancellationTokenSource

```csharp
using CancellationTokenSource timeout = new(TimeSpan.FromSeconds(5));
using CancellationTokenSource linked =
    CancellationTokenSource.CreateLinkedTokenSource(cancellationToken, timeout.Token);

try
{
    await DoWorkAsync(linked.Token).ConfigureAwait(false);
}
catch (OperationCanceledException) when (timeout.IsCancellationRequested && !cancellationToken.IsCancellationRequested)
{
    throw new TimeoutException("Operation timed out after 5 seconds.");
}
```

| API | Tag | Notes |
|---|---|---|
| `CancelAfter(TimeSpan)` | | Schedules cancellation; call again to reschedule |
| `TryReset()` | `.NET 6+` | Reuses the source if not yet canceled and no timer fired; returns `false` otherwise (create a new one) |
| `CancelAsync()` | `.NET 8+` | Runs registered callbacks without blocking the caller |
| `CreateLinkedTokenSource(a, b)` | | Cancels when either token cancels; dispose it |
| `token.Register(callback)` | | Returns a registration; dispose to unregister; callbacks run synchronously inside `Cancel()` |
| `token.ThrowIfCancellationRequested()` | | Cheap cooperative check in loops |

- Always dispose `CancellationTokenSource` (especially linked and timer-based) to release timers and registrations.
- Take `CancellationToken cancellationToken = default` as the last parameter, pass it to every awaited call; do not create tokens you never observe.
- Distinguish timeout from caller cancellation with the `when` filter above; do not swallow `OperationCanceledException` otherwise.
- `Cancel()` runs callbacks inline and rethrows callback exceptions as `AggregateException`; use `CancelAsync` when callbacks may be slow.
- Durable orchestrator code calls `Cancel()`: `CancelAsync` runs the callbacks on the thread pool, off the orchestrator thread ([../libs/durabletask/replay-safe-code.md](../libs/durabletask/replay-safe-code.md#skill-defaults-that-flip-in-orchestrator-code)).
- Never pass `CancellationToken.None` onward when a token is available.

## TaskCompletionSource

```csharp
TaskCompletionSource<int> source = new(TaskCreationOptions.RunContinuationsAsynchronously);

void OnCompleted(int value) => source.TrySetResult(value);
void OnFailed(Exception exception) => source.TrySetException(exception);

int result = await source.Task.ConfigureAwait(false);
```

- **Always pass `RunContinuationsAsynchronously`.** Without it, `SetResult` runs awaiting continuations synchronously on the calling thread, which can deadlock or stall the signaling code (for example while it holds a lock).
- Use `TrySet*` when several paths may complete the source; `SetResult` throws if already completed.
- The non-generic `TaskCompletionSource` exists since `.NET 5`; use it for signals without a value (older code used `TaskCompletionSource<bool>`).
- Complete the source on every path (success, failure, cancellation via `TrySetCanceled(token)`), or awaiters hang forever.
- Prefer `Channel<T>`, `SemaphoreSlim` or `Task.Run` over hand-built completion sources when one of them fits.

## AsyncLocal

- `AsyncLocal<T>` flows with `ExecutionContext` across `await` and `Task.Run`; changes made in a child flow are not visible to the parent after the child returns.
- Use for ambient diagnostics context (correlation ids), not for passing business parameters; pass those explicitly.
- Store immutable values; mutating a shared object makes every flow see the change.
- `ExecutionContext.SuppressFlow()` stops the flow for work that should not inherit context (long-lived background loops started from a request).
- `.NET 11` continuations skip `ExecutionContext` capture and restore when there is nothing to restore, lowering overhead for code that uses `AsyncLocal<T>` sparingly.

## Thread pool guidance

- Never block pool threads on async work (`.Result`, `.Wait()`, `GetAwaiter().GetResult()`): it causes thread starvation and deadlocks under a `SynchronizationContext`.
- Long-running or blocking synchronous loops: dedicated thread (`new Thread`) or `Task.Factory.StartNew(..., TaskCreationOptions.LongRunning)`, not the pool.
- Raise `ThreadPool.SetMinThreads` only after measuring sustained starvation (slow ramp-up under bursts); fix the blocking call first.
- CPU-bound parallelism: `Parallel.For`/`ForEach`, PLINQ; I/O-bound concurrency: `Task.WhenAll`, `Parallel.ForEachAsync`, channels.
- `async void` only for event handlers; exceptions escape to the context and can crash the process.
- Fire-and-forget: capture the task, observe exceptions (`ContinueWith` on fault, or a background queue); unobserved task exceptions are not thrown but are lost.
- `ValueTask` must be awaited once, not stored or awaited twice; call `AsTask()` if you need to await repeatedly or combine.

## Runtime async in .NET 11

- `.NET 11` introduces runtime-native async: the runtime, not compiler-generated state machines, tracks suspension, giving cleaner live stack traces and lower overhead. The runtime libraries themselves are compiled with it.
- Opt in per project on `net11.0`: `<Features>runtime-async=on</Features>` (no `EnablePreviewFeatures` needed); opt out with `<UseRuntimeAsync>false</UseRuntimeAsync>`. The `DOTNET_RuntimeAsync` environment variables were removed.
- Source semantics are unchanged: keep the same `async`/`await` patterns, `ConfigureAwait` guidance and cancellation rules.
- It supports Native AOT and ReadyToRun, tiered compilation of async versions, and factory intrinsics for `Task.FromResult`, `Task.CompletedTask` and `ValueTask.FromResult`.

## Pitfalls

| Smell | Fix |
|---|---|
| `.Result` / `.Wait()` / `GetAwaiter().GetResult()` | `await`, propagate async up the stack |
| `async void` | `async Task` (except event handlers) |
| `Task.Run(() => asyncCall())` in a request path | Call the async method directly |
| `lock` around `await` | `SemaphoreSlim`, or restructure so the lock covers only synchronous code |
| `new TaskCompletionSource<T>()` without options | `RunContinuationsAsynchronously` |
| `Task.WhenAll` with unthrottled thousands of tasks | `Parallel.ForEachAsync` or a bounded channel |
| Ignoring the token inside loops | `token.ThrowIfCancellationRequested()`, pass the token to every await |
| `DateTime.UtcNow` in testable logic | Inject `TimeProvider` |
| Undisposed `CancellationTokenSource` / timers | `using` declarations |
| `Thread.Sleep` in async code | `await Task.Delay(delay, timeProvider, token)` |

## Sources

- https://learn.microsoft.com/en-us/dotnet/core/whats-new/dotnet-9/libraries
- https://learn.microsoft.com/en-us/dotnet/core/whats-new/dotnet-11/runtime
- https://learn.microsoft.com/en-us/dotnet/api/system.threading.lock
- https://learn.microsoft.com/en-us/dotnet/api/system.timeprovider
- https://learn.microsoft.com/en-us/dotnet/api/system.threading.channels
- https://learn.microsoft.com/en-us/dotnet/api/system.threading.periodictimer
- https://learn.microsoft.com/en-us/dotnet/api/system.threading.cancellationtokensource
- https://learn.microsoft.com/en-us/dotnet/standard/asynchronous-programming-patterns/task-based-asynchronous-pattern-tap

Verified against .NET SDK 11.0.100 documentation (C# 15, .NET 11) on 2026-12-02.
