# Statements and exceptions

Selection and iteration statements, labeled `break`/`continue`, `goto`, `using`, `lock`, `checked`, and exception handling.

Applies to: C# 1–15

## Contents

- [Selection statements](#selection-statements)
- [Iteration statements](#iteration-statements)
- [Labeled break and continue](#labeled-break-and-continue)
- [goto](#goto)
- [using statement and declaration](#using-statement-and-declaration)
- [lock](#lock)
- [checked and unchecked](#checked-and-unchecked)
- [fixed and yield](#fixed-and-yield)
- [Exceptions](#exceptions)
- [Exception filters](#exception-filters)
- [Rethrowing and wrapping](#rethrowing-and-wrapping)
- [Choosing exception types](#choosing-exception-types)
- [Pitfalls](#pitfalls)
- [Sources](#sources)

## Selection statements

```csharp
if (order is null)
{
    return;
}
else if (order.Lines.Count == 0)
{
    throw new InvalidOperationException("Order has no lines.");
}

switch (status)
{
    case OrderStatus.Pending:
    case OrderStatus.Processing:
        Process(order);
        break;
    case OrderStatus.Shipped when order.IsExpress:
        NotifyExpress(order);
        goto case OrderStatus.Pending;     // explicit "fall through" via goto case
    default:
        throw new ArgumentOutOfRangeException(nameof(status), status, null);
}
```

- Always use braces, even for one statement (style default).
- A `switch` section may not fall through: it must end with `break`, `return`, `throw`, `continue`, or `goto`. Several `case` labels can share a section.
- `case` labels accept patterns and `when` guards. For switch **expressions**, exhaustiveness, and pattern forms see [pattern-matching.md](pattern-matching.md).
- Prefer a `switch` expression for value-producing branches; use the statement for side effects.
- A `switch` on an enum without a `default` that throws silently ignores new enum members; add `default => throw` (or rely on exhaustiveness warnings).

## Iteration statements

| Statement | Use |
|---|---|
| `for` | index-based loops, loops that modify the index |
| `foreach` | enumerate any collection; preferred for reads |
| `while` / `do` | condition-driven loops; `do` runs at least once |
| `await foreach` | async streams, see [async-and-iterators.md](async-and-iterators.md#async-streams) |

```csharp
foreach (Order order in orders)
{
    Process(order);
}

Span<int> storage = stackalloc int[10];
foreach (ref int item in storage)               // ref iteration: the enumerator's Current returns a ref
{
    item = Compute();
}

foreach (ref readonly Point p in points)        // no copy of large structs, no mutation
{
    Draw(p);
}
```

- `foreach` works on any type with an accessible `GetEnumerator()` returning a type with `Current` and `MoveNext()`; `IEnumerable<T>` is not required.
  `C# 9` `GetEnumerator` may be an **extension method**, so you can make a type enumerable from outside (for example to make `Range` iterable).
- The iteration variable is read-only. Modifying a collection (`Add`, `Remove`) during `foreach` throws `InvalidOperationException` on BCL collections;
  iterate over a copy (`[.. list]`), use a `for` loop going backwards, or `RemoveAll`.
- `foreach` over `null` throws `NullReferenceException`; check or use `?? []`. The loop disposes the enumerator when it ends, on `break` and on exceptions (since C# 1.2).
- Prefer `foreach` over `for` unless you need the index or to avoid the enumerator; `CollectionsMarshal.AsSpan(list)` gives a span for fast loops on `List<T>`
  (do not add or remove items while you hold it).
- Each `foreach` iteration gets a fresh variable (safe to capture in a lambda); a `for` loop variable is shared.
- An explicit iteration type performs a cast at run time (`foreach (Derived d in baseList)` throws `InvalidCastException`); use `OfType<T>()` to filter.
- Use `Parallel.ForEachAsync` or `Task.WhenAll` for concurrency, not a `foreach` with `async void`.

## Labeled break and continue

`C# 15 · SDK 11.0.100+ · net11.0` `break` and `continue` can name a label on an enclosing loop (or, for `break`, a `switch`).

```csharp
outer: for (int row = 0; row < grid.Height; row++)
{
    for (int column = 0; column < grid.Width; column++)
    {
        if (grid[row, column].IsBlocked)
        {
            continue outer;          // next row
        }

        if (grid[row, column].IsGoal)
        {
            break outer;             // leave both loops
        }
    }
}
```

| Rule | Detail |
|---|---|
| label placement | directly on the target loop or `switch` statement (`outer: for (...)`) |
| `break label;` | exits the labeled loop or `switch` |
| `continue label;` | starts the next iteration of the labeled **loop**; a `switch` is not a valid `continue` target |
| stacked labels | in `a: b: while (...)` only `b` labels the loop |
| unlabeled `break`/`continue` | unchanged: innermost applicable statement |

- Replaces a Boolean flag checked at every level, a `goto` past the loops, or a helper method used only for early exit. Style rule IDE0410 flags those patterns.
- Prefer extracting a method with `return` when the inner logic is non-trivial; use labels when the loops are short and the exit is the point.
- Before C# 15 (and on `net10.0` unless `LangVersion=15` is already set, see [versions.md](versions.md#c-15-on-net100)): extract a method and `return`, or use `goto`.
- A jump cannot leave a lambda, local function or `finally` block; labels are local to the method.

## goto

- `goto label;` jumps to a label in the same method scope; `goto case X;` and `goto default;` work inside `switch`.
- Cannot jump into a nested scope or out of a function member.
- Acceptable uses: `goto case` in a `switch`, retry labels in low-level code. Prefer a loop, an extracted method or (C# 15) a labeled `break`/`continue`.

## using statement and declaration

`C# 1` `using` disposes an `IDisposable`; `C# 8` adds the declaration form and `await using` for `IAsyncDisposable`.

```csharp
public async Task<string> ReadFirstLineAsync(string path, CancellationToken cancellationToken = default)
{
    await using FileStream stream = File.OpenRead(path);              // disposed at end of the method (declaration)
    using StreamReader reader = new(stream);                          // disposed in reverse order
    return await reader.ReadLineAsync(cancellationToken).ConfigureAwait(false) ?? string.Empty;
}

using (StreamReader first = File.OpenText("a.txt"), second = File.OpenText("b.txt"))   // classic block, same type, reverse disposal
{
    Compare(first, second);
}
```

| Rule | Detail |
|---|---|
| scope | declaration form disposes at the end of the enclosing block; use a block `{ }` when disposal must be earlier |
| variable | read-only; cannot be reassigned or passed as `ref`/`out` |
| order | resources are disposed in reverse order of declaration |
| `null` | allowed; nothing is disposed |
| `ref struct` | works when the type has an accessible parameterless `void Dispose()` (pattern based); C# 13 ref structs may also implement `IDisposable` |
| `return` inside | still disposes: the compiler lowers to `try`/`finally` |
| `using (expression)` | disposes an existing variable; the variable stays in scope after disposal, so prefer a declaration |

- `await using` calls `DisposeAsync()`. Library code that must not capture the context writes
  `await using ConfiguredAsyncDisposable scope = resource.ConfigureAwait(false);` or the block form `await using (resource.ConfigureAwait(false)) { }`.
- A type that owns `IAsyncDisposable` fields must implement `IAsyncDisposable` itself (and `IDisposable` only when it can dispose synchronously).
- Returning a disposable from a method that created it inside `using` returns a disposed object; transfer ownership explicitly instead.
- Prefer the declaration form: less nesting, same guarantee.

## lock

```csharp
public sealed class Counter
{
    private readonly Lock _gate = new();        // System.Threading.Lock, .NET 9 and C# 13
    private int _count;

    public int Increment()
    {
        lock (_gate)
        {
            return ++_count;
        }
    }
}
```

- `C# 13` / .NET 9 When the target's compile-time type is `System.Threading.Lock`, `lock (x) { }` compiles to `using (x.EnterScope()) { }` (`EnterScope` returns a
  `ref struct` with `Dispose`). Otherwise it uses `Monitor.Enter` and `Monitor.Exit` in `try`/`finally`. Change the field type from `object` to `Lock`; no other code changes.
- Casting a known `Lock` to `object` (or another type) and locking it uses `Monitor` semantics; the compiler warns.
- Lock a **dedicated private** instance (`private readonly Lock _gate = new();`, or `object` before .NET 9). Never lock `this`, a `Type` (`typeof(X)`), or a string
  (strings can be interned).
- `await` is **not allowed** inside a `lock` body. For async critical sections use `SemaphoreSlim.WaitAsync` or a channel; see the runtime reference
  `runtime/async-threading-time.md`.
- Hold a lock briefly; do not call unknown code (callbacks, events, virtual methods) while holding it.
- Lock one object per shared resource; reusing one lock for unrelated resources invites contention and deadlock.
- Use the same lock for every read and write of the guarded state, or use `Interlocked` for single-variable atomic updates.

## checked and unchecked

Integer overflow is **unchecked** by default for non-constant expressions (wraps silently); constant expressions that overflow are compile errors.

```csharp
int a = int.MaxValue;
int wrapped = a + 1;                          // -2147483648, no exception
int safe = checked(a + 1);                    // OverflowException

checked
{
    int total = Sum(values);                  // whole block is checked
}

byte narrowed = checked((byte)someInt);       // explicit narrowing conversion checked
int constant = unchecked(int.MaxValue + 1);   // constant overflow allowed only inside unchecked(...)
```

- `<CheckForOverflowUnderflow>true</CheckForOverflowUnderflow>` makes the whole project checked by default; `unchecked` then opts out (hash computations).
- Use `checked` for money-like counters, sizes and indices derived from external input; use `unchecked` for hashing and bit mixing.
- `checked` affects integer arithmetic and conversions, not floating-point, `decimal` (always checked) or `Math.Abs(int.MinValue)`.
- Checked user-defined operators (`operator checked +`) are in [operators-and-conversions.md](operators-and-conversions.md#checked-user-defined-operators).

## fixed and yield

- `fixed (int* p = array) { }` pins a managed variable to take its address. It belongs to unsafe code: see [memory-ref-and-unsafe.md](memory-ref-and-unsafe.md#fixed-statements-and-fixed-size-buffers).
- `yield return` and `yield break` build iterators: see [async-and-iterators.md](async-and-iterators.md#iterators).

## Exceptions

```csharp
try
{
    Order order = await repository.GetAsync(id, cancellationToken).ConfigureAwait(false);
    Ship(order);
}
catch (OrderNotFoundException ex)
{
    logger.LogWarning(ex, "Order {OrderId} not found", id);
}
catch (OperationCanceledException) when (cancellationToken.IsCancellationRequested)
{
    throw;                               // cancellation is not an error
}
catch (Exception ex) when (ex is not OutOfMemoryException)
{
    logger.LogError(ex, "Shipping failed for {OrderId}", id);
    throw;
}
finally
{
    metrics.Decrement();
}
```

- Catch clauses are checked top to bottom; at most one runs. Put the most specific first (a base type before a derived type is a compile error).
- A `catch` without a type (or `catch (Exception)`) must be the last clause for its type.
- `finally` runs on normal exit, `return`/`break`/`continue`/`goto`, and exception propagation. It does not run for `Environment.FailFast`, fatal stack overflow, or process kill.
- `C# 6` `await` is allowed in `catch` and `finally`.
- An exception thrown in an `async` method is stored in the returned `Task` and surfaces at `await`; in an iterator it surfaces when the consumer advances.
- Catch only what you can handle. Catch `Exception` only at boundaries (top level, request pipeline, background-loop iteration) and always log or rethrow.
- Do not swallow: an empty `catch { }` hides defects. If ignoring is correct, comment why and catch the narrowest type.
- Do not use exceptions for expected control flow; use `TryParse`-style APIs, `TryGetValue`, or return a result.
- Do not throw from `finally` or a `Dispose` that is called during exception propagation; it replaces the original exception.

## Exception filters

`C# 6` `when (condition)` decides whether a `catch` handles the exception. The filter runs **before** the stack unwinds: locals and the original call stack are intact, and a
filter that returns `false` leaves the stack trace unchanged.

```csharp
catch (HttpRequestException ex) when (ex.StatusCode == HttpStatusCode.NotFound)
{
    return null;
}
catch (IOException ex) when (IsTransient(ex))
{
    await Task.Delay(delay, cancellationToken).ConfigureAwait(false);
}
catch (Exception ex) when (LogAndReturnFalse(ex))
{
    // never entered: the filter logs with the stack intact and lets the exception continue
}
```

- Keep filters fast, side-effect free (except logging), and exception-free: an exception thrown inside a filter is swallowed and treated as `false`.
- Multiple `catch` clauses of the same type are allowed when distinguished by filters; an unfiltered clause for that type must come last.
- Prefer `catch (X) when (...)` over `catch (X) { if (...) throw; }`: the `throw;` form unwinds first and loses debugger state.
- Common filter: `catch (Exception ex) when (ex is not OperationCanceledException)`.

## Rethrowing and wrapping

| Statement | Effect |
|---|---|
| `throw;` | rethrows the current exception and **preserves** its original stack trace |
| `throw ex;` | rethrows but **resets** the stack trace to this line: do not use |
| `throw new X("message", ex)` | wraps; the original is `InnerException` |
| `ExceptionDispatchInfo.Capture(ex).Throw()` | rethrow later or on another thread with the original stack preserved |

```csharp
using System.Runtime.ExceptionServices;

ExceptionDispatchInfo? captured = null;
try
{
    Work();
}
catch (Exception ex)
{
    captured = ExceptionDispatchInfo.Capture(ex);
}

CleanUp();
captured?.Throw();                              // original stack trace, plus this throw site
```

- `throw;` is valid only inside a `catch` block.
- Wrap when crossing an abstraction boundary (data access to domain) and keep the cause: `throw new OrderStoreException("Load failed.", ex);`. Do not wrap just to add a message.
- `Task`-based code: `await` rethrows the first exception of an aggregate; inspect `task.Exception.InnerExceptions` after `Task.WhenAll` faults to see all (see
  [async-and-iterators.md](async-and-iterators.md#combining-tasks)).
- `C# 7` Throw expressions (`?? throw`, `? : throw`) are in [expressions-and-lambdas.md](expressions-and-lambdas.md#throw-expressions).

## Choosing exception types

| Situation | Throw |
|---|---|
| argument is null | `ArgumentNullException` (`ArgumentNullException.ThrowIfNull`) |
| argument value invalid | `ArgumentException`; out of the valid range: `ArgumentOutOfRangeException` |
| object state does not allow the call | `InvalidOperationException` |
| object already disposed | `ObjectDisposedException` (`ObjectDisposedException.ThrowIf`) |
| operation not supported | `NotSupportedException`; not yet written: `NotImplementedException` (never in shipped code) |
| operation canceled | `OperationCanceledException` (`cancellationToken.ThrowIfCancellationRequested()`) |
| key or item missing | `KeyNotFoundException`, `FileNotFoundException` |
| domain failure the caller can handle | a custom exception |

- Never throw `Exception`, `SystemException`, `ApplicationException`, `NullReferenceException`, `IndexOutOfRangeException`, `AccessViolationException` or `StackOverflowException`.
- Custom exceptions derive from `Exception` (not `ApplicationException`), end in `Exception`, are `public`, and provide a parameterless constructor, a `(string message)` constructor,
  and a `(string message, Exception innerException)` constructor. Add properties for data callers need; keep messages for developers, not users.
- A custom exception that carries information (an `OrderId`) stores it in a read-only property set by the constructor.

```csharp
public sealed class OrderStoreException : Exception
{
    public OrderStoreException()
    {
    }

    public OrderStoreException(string message)
        : base(message)
    {
    }

    public OrderStoreException(string message, Exception innerException)
        : base(message, innerException)
    {
    }
}
```

## Pitfalls

- `catch (Exception) { throw ex; }` and `throw ex;` destroy the stack trace; use `throw;`.
- An `async void` method's exception cannot be caught by the caller and tears down the process.
- `foreach` over a list while another code path mutates it throws `InvalidOperationException`; copy first.
- `using` on an expression variable leaves a disposed object in scope.
- A `lock` on a `string` or `typeof(T)` can collide with unrelated code in the process.
- `checked` does not cover floating-point or `decimal`; `decimal` already throws on overflow.
- A `finally` that throws replaces the in-flight exception; keep cleanup code safe.
- Logging the same exception at every layer produces duplicate noise: log where it is handled.

## Sources

- https://learn.microsoft.com/en-us/dotnet/csharp/language-reference/statements/jump-statements
- https://learn.microsoft.com/en-us/dotnet/csharp/language-reference/statements/iteration-statements
- https://learn.microsoft.com/en-us/dotnet/csharp/language-reference/statements/using
- https://learn.microsoft.com/en-us/dotnet/csharp/language-reference/statements/lock
- https://learn.microsoft.com/en-us/dotnet/csharp/language-reference/statements/exception-handling-statements
- https://learn.microsoft.com/en-us/dotnet/csharp/whats-new/csharp-15
- https://learn.microsoft.com/en-us/dotnet/csharp/whats-new/csharp-13
- https://learn.microsoft.com/en-us/dotnet/csharp/whats-new/csharp-version-history

Verified against .NET SDK 11.0.100 documentation (C# 15, .NET 11) on 2026-12-02.
