# Async and iterators

`async`/`await`, return types, cancellation, `ConfigureAwait`, `ValueTask`, async streams, iterators, `ref` and `unsafe` in async and iterators, runtime async.

Applies to: C# 2–15

## Contents

- [The async model](#the-async-model)
- [Signature rules](#signature-rules)
- [ConfigureAwait](#configureawait)
- [Cancellation](#cancellation)
- [async void and fire-and-forget](#async-void-and-fire-and-forget)
- [Sync over async](#sync-over-async)
- [ValueTask](#valuetask)
- [Combining tasks](#combining-tasks)
- [Async streams](#async-streams)
- [Iterators](#iterators)
- [ref, unsafe and ref structs in async and iterators](#ref-unsafe-and-ref-structs-in-async-and-iterators)
- [Runtime async in .NET 11](#runtime-async-in-net-11)
- [Pitfalls](#pitfalls)
- [Performance notes](#performance-notes)
- [Sources](#sources)

## The async model

`C# 5` An `async` method runs synchronously until its first `await` of an incomplete operation, then returns a task to the caller. The rest of the method resumes
as a continuation (on the captured context or thread pool). The compiler builds a state machine; no thread is blocked while waiting.

| Return type | Use |
|---|---|
| `Task` | async operation with no result |
| `Task<T>` | async operation with a result (default choice) |
| `ValueTask`, `ValueTask<T>` | hot paths that usually complete synchronously; see [ValueTask](#valuetask) |
| `IAsyncEnumerable<T>` | async stream (`C# 8`) |
| `void` | event handlers only |
| custom task-like type | needs `[AsyncMethodBuilder]` on the type; `C# 10` also allows it on a single method (advanced) |

```csharp
public async Task<Order> LoadOrderAsync(int id, CancellationToken cancellationToken = default)
{
    ArgumentOutOfRangeException.ThrowIfNegativeOrZero(id);      // runs inside the task: see Pitfalls

    string json = await _http.GetStringAsync($"orders/{id}", cancellationToken).ConfigureAwait(false);
    Order? order = JsonSerializer.Deserialize<Order>(json);
    return order ?? throw new InvalidOperationException($"Order {id} was empty.");
}
```

- `await` on an already completed task continues synchronously.
- Exceptions are stored in the returned task and rethrown at `await`; with several faulted tasks `await` rethrows the first.
- `C# 7.1` `async Task Main` is a valid entry point; top-level statements may `await` directly (see [program-structure.md](program-structure.md)).
- An `async` method cannot have `ref`, `in` or `out` parameters. `ref` locals are allowed since C# 13 but not across an `await`.
- `await` is not allowed inside a `lock` body (use `SemaphoreSlim.WaitAsync` or a channel), nor in an `unsafe` context.
- Do not mark a method `async` merely to forward a task: `return _inner.GetAsync(ct);` skips the state machine. Keep `async`/`await` when the call sits inside `using`,
  `try`/`catch` or `finally` (an elided task returns before the work finishes, so the resource is disposed or the handler exits too early) or when the method awaits several operations.
- Return `Task.CompletedTask`, `Task.FromResult(value)` or `ValueTask.CompletedTask` for already-complete results.

## Signature rules

- Suffix `Async` on every task-returning method (not on event handlers or `Main`).
- `CancellationToken cancellationToken = default` is the **last** parameter of every async method, public or not; only a
  method whose signature a framework dictates (an override, an event handler, a framework callback) goes without.
- Pass the token to every awaited call that accepts one; do not store tokens in fields.
- Return `Task<T>`/`Task` (never `async void`, never a `Task<Task>`); do not return `null` for a `Task`.
- Prefer one overload with an optional token over a pair of overloads.
- Async interface members follow the same rules so implementations can honor cancellation.

```csharp
public interface IOrderStore
{
    Task<Order?> FindAsync(int id, CancellationToken cancellationToken = default);

    Task SaveAsync(Order order, CancellationToken cancellationToken = default);
}
```

## ConfigureAwait

`ConfigureAwait(false)` tells the awaiter not to resume on the captured `SynchronizationContext` or `TaskScheduler`.

| Code | Rule |
|---|---|
| library or shared code | `await ... .ConfigureAwait(false);` on **every** await |
| ASP.NET Core application code | no `SynchronizationContext`; the call is harmless but unnecessary |
| UI, Blazor, desktop event handlers | do not use it where the next line touches UI state |
| `await foreach` | `await foreach (T x in stream.ConfigureAwait(false))` |
| `await using` | `await using (resource.ConfigureAwait(false)) { }` |

- It does not move work to another thread by itself and does not make blocking code safe.
- `.NET 8` `ConfigureAwait(ConfigureAwaitOptions)` adds `SuppressThrowing` and `ForceYielding`.
- Analyzer CA2007 enforces it; enable per project (libraries on, apps off) via `.editorconfig`.
- Apply it to the await, not to an inner call that returns before the await: `await Task.Run(...).ConfigureAwait(false)`.
- Exception: replayed orchestrator code (Durable Task, Durable Functions) never uses `ConfigureAwait(false)`; see [../libs/durabletask/replay-safe-code.md](../libs/durabletask/replay-safe-code.md#awaits-in-an-orchestrator).

## Cancellation

```csharp
public async Task ProcessAsync(IAsyncEnumerable<Message> messages, CancellationToken cancellationToken = default)
{
    await foreach (Message message in messages.WithCancellation(cancellationToken).ConfigureAwait(false))
    {
        cancellationToken.ThrowIfCancellationRequested();       // cheap check in CPU-bound loops
        await HandleAsync(message, cancellationToken).ConfigureAwait(false);
    }
}

public async Task RunWithTimeoutAsync(CancellationToken cancellationToken = default)
{
    using CancellationTokenSource timeout = new(TimeSpan.FromSeconds(5));
    using CancellationTokenSource linked = CancellationTokenSource.CreateLinkedTokenSource(cancellationToken, timeout.Token);
    await DoWorkAsync(linked.Token).ConfigureAwait(false);
}
```

- Cancellation is cooperative: the callee observes the token. Honor it at awaits and in long loops; throw `OperationCanceledException` (via `ThrowIfCancellationRequested`),
  which marks the task `Canceled` rather than `Faulted`.
- Catch cancellation selectively: `catch (OperationCanceledException) when (cancellationToken.IsCancellationRequested)`; do not treat it as an error or log it as one.
- `CancellationTokenSource` is `IDisposable`: dispose it (timer-based `CancelAfter` or linked sources hold resources).
- `CancellationToken.None` and `default` are the same: "cannot be canceled". Passing it from a public API with no token is acceptable only when the work is short.
- `Task.WaitAsync(TimeSpan, CancellationToken)` (.NET 6) adds a timeout or cancellation to any task without changing the underlying operation.
- Register cleanup with `token.Register(...)`; dispose the registration. Prefer `await` plus the token over callbacks.
- Analyzer CA2016 flags a method that has a token but does not forward it.

## async void and fire-and-forget

- `async void` is only for event handlers and framework callbacks. Exceptions go to the `SynchronizationContext` (or crash the process) and completion cannot be awaited.
- A lambda converted to `Action` is `async void`; use `Func<Task>` ([expressions-and-lambdas.md](expressions-and-lambdas.md#async-lambdas)).
- Avoid fire-and-forget: an unobserved exception is lost, and the work outlives its owner. Hand work to a hosted service, channel or queue. If unavoidable:

```csharp
_ = Task.Run(async () =>
{
    try
    {
        await FlushAsync().ConfigureAwait(false);
    }
    catch (Exception ex)
    {
        _logger.LogError(ex, "Background flush failed");
    }
});
```

- Wrapping an async call in `Task.Run` to "make it async" adds a thread hop. Use `Task.Run` only to move CPU-bound work off a UI or request thread.
- `TaskCompletionSource<T>`: create with `TaskCreationOptions.RunContinuationsAsynchronously` so a `SetResult` caller does not run the continuation inline.

## Sync over async

`.Result`, `.Wait()` and `.GetAwaiter().GetResult()` block a thread until the task finishes.

- With a single-threaded context (UI, classic ASP.NET) the continuation waits for the blocked thread: **deadlock**. On the thread pool it causes starvation.
- Go async all the way up; `Main`, controllers, handlers and hosted services can all be async.
- If a synchronous bridge is unavoidable (legacy interface), keep it at the outermost layer, document it, and never call it on a UI thread or in a library.
- Avoid `Task.Run(() => AsyncMethod()).GetAwaiter().GetResult()` as a "fix": it hides the problem and burns a thread.
- Analyzers: CA1849 (call the async overload from async code), VSTHRD002 (avoid synchronous waits).

## ValueTask

`ValueTask<T>` avoids a `Task` allocation when the result is often available synchronously (cache hits, buffered reads) or when the implementation pools its completion source.

| Rule | Why |
|---|---|
| `await` it **exactly once** | a pooled instance is recycled after completion |
| never await it twice, in parallel, or from two consumers | undefined behavior |
| never call `.Result` or `GetAwaiter().GetResult()` before it completes | not supported for incomplete instances |
| need to await twice, store it, or pass to `Task.WhenAll`/`WhenAny` | call `.AsTask()` once and use the task |
| default to `Task`/`Task<T>` | only choose `ValueTask` after measuring or in a pooling/synchronous-fast-path library API |

```csharp
public ValueTask<string?> GetAsync(string key, CancellationToken cancellationToken = default)
{
    return _cache.TryGetValue(key, out string? hit)
        ? ValueTask.FromResult<string?>(hit)
        : new ValueTask<string?>(LoadAsync(key, cancellationToken));
}
```

- Analyzer CA2012 flags incorrect `ValueTask` use.
- Public library APIs: returning `ValueTask` is a commitment; changing it later is a breaking change.

## Combining tasks

```csharp
Task<User> userTask = GetUserAsync(id, cancellationToken);
Task<Order[]> ordersTask = GetOrdersAsync(id, cancellationToken);
await Task.WhenAll(userTask, ordersTask).ConfigureAwait(false);
User user = await userTask.ConfigureAwait(false);
Order[] orders = await ordersTask.ConfigureAwait(false);

Task winner = await Task.WhenAny(primary, fallback).ConfigureAwait(false);
```

- `Task.WhenAll` completes when all complete; awaiting it rethrows the **first** exception. Inspect each task's `Exception` (an `AggregateException`) to see all failures.
- `Task.WhenAny` returns the first completed task and **does not cancel the others**; cancel the losers with a shared `CancellationTokenSource` and observe their exceptions.
- Start all tasks before awaiting to run concurrently: `await GetAAsync(); await GetBAsync();` is sequential.
- Throttle fan-out (`SemaphoreSlim`, `Parallel.ForEachAsync`, channels) instead of `WhenAll` over thousands of tasks.
- Details of `Task` APIs, channels, `Parallel`, timers and `TimeProvider` are in the runtime reference `runtime/async-threading-time.md`.

## Async streams

`C# 8` `IAsyncEnumerable<T>` produces items asynchronously; consume with `await foreach`, produce with an `async` iterator.

```csharp
public async IAsyncEnumerable<Row> ReadRowsAsync(
    string sql,
    [EnumeratorCancellation] CancellationToken cancellationToken = default)
{
    await using DbDataReader reader = await _db.ExecuteReaderAsync(sql, cancellationToken).ConfigureAwait(false);
    while (await reader.ReadAsync(cancellationToken).ConfigureAwait(false))
    {
        yield return Map(reader);
    }
}

public async Task ConsumeAsync(CancellationToken cancellationToken = default)
{
    await foreach (Row row in ReadRowsAsync("select 1", cancellationToken).ConfigureAwait(false))
    {
        Handle(row);
    }

    IAsyncEnumerable<Row> rows = ReadRowsAsync("select 2");
    await foreach (Row row in rows.WithCancellation(cancellationToken).ConfigureAwait(false))   // token reaches the [EnumeratorCancellation] parameter
    {
        Handle(row);
    }
}
```

- `[EnumeratorCancellation]` (in `System.Runtime.CompilerServices`) makes the compiler merge the token passed to `WithCancellation` with the argument passed to the method.
- `await foreach` also works on any type with a `GetAsyncEnumerator` whose enumerator has `Current` and `MoveNextAsync` (`Task<bool>`, `ValueTask<bool>` or another awaitable of `bool`).
- Disposing the enumerator is automatic at the end of `await foreach`; breaking out of the loop disposes it and runs the iterator's `finally` blocks.
- The same restrictions as iterators apply: no `yield return` inside `try` with a `catch`, no `ref` parameters, no `yield` in `finally`.
- Stream only data that really arrives over time. For a finite page of results `Task<List<T>>` or `Task<T[]>` is simpler and often faster.
- ASP.NET Core can return `IAsyncEnumerable<T>` and serialize it incrementally; see the ASP.NET Core references.
- `await using` and `IAsyncDisposable`: [statements-and-exceptions.md](statements-and-exceptions.md#using-statement-and-declaration).

## Iterators

`C# 2` A method returning `IEnumerable<T>`, `IEnumerator<T>`, `IEnumerable` or `IEnumerator` that uses `yield return` or `yield break` is an iterator; the compiler turns it into a
state machine. Execution is **lazy**: the body starts at the first `MoveNext()`.

```csharp
public static IEnumerable<T> Where<T>(IEnumerable<T> source, Func<T, bool> predicate)
{
    ArgumentNullException.ThrowIfNull(source);          // runs at the call, because the iterator is a separate local function
    ArgumentNullException.ThrowIfNull(predicate);
    return Iterate(source, predicate);

    static IEnumerable<T> Iterate(IEnumerable<T> source, Func<T, bool> predicate)
    {
        foreach (T item in source)
        {
            if (predicate(item))
            {
                yield return item;
            }
        }
    }
}
```

| Rule | Detail |
|---|---|
| lazy | nothing runs until enumeration; argument validation inside the iterator is deferred, so wrap it (as above) |
| re-enumeration | each `foreach` runs the whole body again (side effects, I/O and costs repeat); materialize with `[.. source]` or `ToList()` once if reused |
| `yield return` placement | allowed in `try` with `finally`; not allowed in `try` with `catch`, in a `catch` or `finally` block, in anonymous functions, or in an `unsafe` context |
| parameters | no `ref`, `in` or `out` parameters |
| disposal | `foreach` disposes the enumerator, so `finally` and `using` inside the iterator run on early `break` |
| captured state | locals and parameters are read when the iterator advances, not when it is called |

- Prefer an iterator over building a `List<T>` only when the consumer may stop early or the sequence is large; for small known sizes return `List<T>`/`T[]`.
- Return `IEnumerable<T>` (or `IReadOnlyList<T>` when materialized) from public APIs, not `List<T>`.
- A method that is both an iterator and needs eager validation uses the wrapper plus local iterator pattern shown above.
- `yield break` ends the sequence; falling off the end does the same.
- Do not mutate the source collection while an iterator over it is active.

## ref, unsafe and ref structs in async and iterators

`C# 13` Iterators and `async` methods may declare `ref` locals and `ref struct` locals (for example `Span<T>`), and iterators may use `unsafe` code, with limits.

```csharp
public async Task<int> CountAsync(Stream stream, CancellationToken cancellationToken = default)
{
    byte[] buffer = new byte[4096];
    int read = await stream.ReadAsync(buffer, cancellationToken).ConfigureAwait(false);

    Span<byte> span = buffer.AsSpan(0, read);       // ref struct local, allowed; used only in the code before the next await
    int zeros = 0;
    foreach (byte b in span)
    {
        if (b == 0)
        {
            zeros++;
        }
    }

    return zeros;
}
```

- A `ref` local or `ref struct` local **cannot be used across** an `await` or a `yield return`; the compiler reports an error when its lifetime would span one.
- Before C# 13 these locals were not allowed at all in async methods and iterators; keep the `Span<T>` work in a synchronous helper if you must support older versions.
- `unsafe` contexts are allowed in iterators (C# 13), but every `yield return` and `yield break` must be in a safe context. Keep `await` outside `unsafe` blocks too.
- `async` methods still cannot have `ref`, `in` or `out` parameters. Use `Memory<T>` instead of `Span<T>` across awaits.

## Runtime async in .NET 11

Documented in the .NET 11 runtime what's-new article (updated for GA): **runtime-native async (Runtime Async V2)** moves async suspension and resumption from compiler-generated state
machines into the runtime. Source code is unchanged.

```xml
<PropertyGroup>
    <TargetFramework>net11.0</TargetFramework>
    <Features>runtime-async=on</Features>
</PropertyGroup>
```

- Enabled per project with `<Features>runtime-async=on</Features>` for a project that targets `net11.0`; `EnablePreviewFeatures` is no longer required.
- Opt out per project with `<UseRuntimeAsync>false</UseRuntimeAsync>`. The `DOTNET_RuntimeAsync` and `UNSUPPORTED_RuntimeAsync` environment variables were removed.
- The .NET runtime libraries are themselves compiled with `runtime-async=on`; the benefits documented are cleaner live stack traces (the real call chain instead of
  state-machine frames), better debugging (breakpoints, stepping through `await`), lower overhead, NativeAOT and ReadyToRun support.
- Exception stack traces already look the same with or without it; the difference is live stacks seen by profilers, debuggers and `new StackTrace()`.
- The article does not describe the setting for earlier target frameworks: do not add it to a project below `net11.0`. Measure before enabling in production.
- Write async code exactly as before: `async`/`await`, `Task`, `ValueTask` and `ConfigureAwait` rules in this file are unchanged.

## Pitfalls

- Inside an `async` method an argument exception is captured in the returned task (seen at `await`), not thrown at the call; inside an iterator it is deferred to the first
  `MoveNext()`. To fail fast, validate in a non-async wrapper (see Iterators) that then calls a private async method or local iterator.
- `async void` in a lambda passed as `Action` swallows exceptions; use `Func<Task>`.
- `Task.Run(async () => ...)` without awaiting the returned task hides failures.
- `await Task.WhenAll(tasks)` throws only one exception; read each task's `Exception`.
- `ValueTask` awaited twice, or `Task.WhenAll` of `ValueTask`s without `.AsTask()`.
- Forgetting `.ConfigureAwait(false)` in a library on one await re-captures the context there.
- Blocking calls inside async code (`Thread.Sleep`, `.Result`, `Monitor`, `lock` over I/O) starve the thread pool; use `Task.Delay`, `await`, `SemaphoreSlim.WaitAsync`.
- A `CancellationTokenSource` with `CancelAfter` that is never disposed leaks its timer.
- Capturing the loop variable or `this` in a long-lived async lambda keeps objects alive.

## Performance notes

- Every `async` method that actually suspends allocates a state machine and a task; skip `async` for pure forwarding (see the signature rules above) and return cached completed tasks (`Task.CompletedTask`, `Task.FromResult`) for synchronous results.
- Choose `ValueTask<T>` only after measuring, for APIs that complete synchronously most of the time; otherwise `Task<T>` is simpler and safe to await more than once.
- `Task.WhenAll` over many tasks allocates and aggregates exceptions; bound the fan-out and prefer `Parallel.ForEachAsync` or a channel for large work lists.
- An `await foreach` pays an async `MoveNextAsync` per item: batch items (page or chunk) when each element is tiny.
- An iterator allocates one enumerator object per call and its `foreach` goes through interface calls; in a hot path over a known collection, a plain `for`/`foreach` over the concrete type (struct enumerator) is faster.
- `static` lambdas and local functions avoid closure allocations in async pipelines; keep `AsyncLocal<T>` use sparing, because it makes each continuation capture and restore the execution context.

## Sources

- https://learn.microsoft.com/en-us/dotnet/csharp/asynchronous-programming/
- https://learn.microsoft.com/en-us/dotnet/csharp/language-reference/statements/iteration-statements
- https://learn.microsoft.com/en-us/dotnet/csharp/language-reference/attributes/general
- https://learn.microsoft.com/en-us/dotnet/csharp/whats-new/csharp-13
- https://learn.microsoft.com/en-us/dotnet/csharp/language-reference/builtin-types/ref-struct
- https://learn.microsoft.com/en-us/dotnet/core/whats-new/dotnet-11/runtime

Verified against .NET SDK 11.0.100 documentation (C# 15, .NET 11) on 2026-12-02.
