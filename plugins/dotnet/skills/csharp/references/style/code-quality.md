# C# Code Quality

Guard clauses, async and cancellation, resource management, error handling, performance defaults, code organization
and a pointer to the XML documentation profile.

Applies to: C# 12+ / .NET 8+ (editorconfig-based style). These are defaults; a project's own conventions win.

## Contents

- [Guard clauses](#guard-clauses)
- [Async and cancellation](#async-and-cancellation)
- [Resource management](#resource-management)
- [Error handling](#error-handling)
- [Performance defaults](#performance-defaults)
- [Code organization](#code-organization)
- [DTOs and records](#dtos-and-records)
- [XML documentation](#xml-documentation)
- [Comments](#comments)
- [Sources](#sources)

## Guard clauses

Validate parameters at the very start of a public or protected method, before any other logic, with the throw helpers.
Private methods trust their callers.

| Helper | Use |
|---|---|
| `ArgumentNullException.ThrowIfNull(arg)` | any reference or nullable parameter that must not be `null` |
| `ArgumentException.ThrowIfNullOrWhiteSpace(arg)` | string that must carry real text (.NET 8+) |
| `ArgumentException.ThrowIfNullOrEmpty(arg)` | string that may be whitespace but not empty (.NET 7+) |
| `ArgumentOutOfRangeException.ThrowIfNegative(v)`, `ThrowIfZero`, `ThrowIfNegativeOrZero` | numeric lower bounds (.NET 8+) |
| `ArgumentOutOfRangeException.ThrowIfGreaterThan(v, max)`, `ThrowIfLessThan`, `ThrowIfGreaterThanOrEqual`, `ThrowIfLessThanOrEqual` | numeric ranges (.NET 8+) |
| `ArgumentOutOfRangeException.ThrowIfEqual(v, other)`, `ThrowIfNotEqual` | forbidden or required exact values (.NET 8+) |
| `ObjectDisposedException.ThrowIf(_disposed, this)` | any member of a disposable type (.NET 7+) |

The helpers capture the argument expression through `CallerArgumentExpression`, so no `nameof` is needed.

```csharp
public void Process(Customer customer, string orderId, int quantity)
{
    ArgumentNullException.ThrowIfNull(customer);
    ArgumentException.ThrowIfNullOrWhiteSpace(orderId);
    ArgumentOutOfRangeException.ThrowIfNegativeOrZero(quantity);

    // rest of the method
}
```

- Guard the parameters of public methods even when nullable annotations say non-null; callers can ignore warnings.
- Collections: `ThrowIfNull` for the reference, then an explicit `ArgumentException` for an empty collection when
  empty is invalid.
- Constructors guard too. With a primary constructor, validate in a field initializer:
  `private readonly IOrderRepository _repository = repository ?? throw new ArgumentNullException(nameof(repository));`
- An iterator or `async` iterator runs its guards lazily, on the first `MoveNext`. Validate in a public wrapper
  method and return a private iterator, or use a local function.
- Guards fail fast on the first bad argument; validating a whole input (a configuration section, a request body, a
  definition file) is different: check every rule, collect every problem, and fail once with all of them, so the
  caller fixes the input in one round. Built-in shapes: `ValidateOptionsResultBuilder`, `ValidationProblem` with an
  error dictionary, `Validator.TryValidateObject(..., validateAllProperties: true)`.

## Async and cancellation

| Rule | Reason |
|---|---|
| Every async method takes `CancellationToken cancellationToken = default` as the **last** parameter; only a method whose signature a framework dictates (an override, an event handler, a framework callback) is exempt | callers can opt in without breaking call sites, and no method has to be changed later to become cancellable |
| Pass the token to every downstream async call | cancellation propagates end to end |
| Name the method with the `Async` suffix | the signature tells callers it returns an awaitable |
| `ConfigureAwait(false)` on every `await` in library code | avoids capturing a synchronization context and deadlocks; analyzer CA2007 flags omissions |
| Never `async void`, except an event handler | exceptions in `async void` crash the process and cannot be awaited |
| Never `.Result`, `.Wait()` or `.GetAwaiter().GetResult()` on a task | sync-over-async blocks threads and deadlocks under a synchronization context |
| Return `Task.CompletedTask` or `ValueTask.CompletedTask`, never `null` | callers await the result |

```csharp
public async Task<Customer?> GetCustomerAsync(
    string customerId,
    CancellationToken cancellationToken = default)
{
    ArgumentException.ThrowIfNullOrWhiteSpace(customerId);

    return await _dbContext.Customers
        .FirstOrDefaultAsync(c => c.Id == customerId, cancellationToken)
        .ConfigureAwait(false);
}
```

- Application code on ASP.NET Core has no synchronization context, so `ConfigureAwait(false)` is optional there. UI
  code that touches controls after an `await` must not use it. Libraries always use it.
- Async iterators declare `[EnumeratorCancellation] CancellationToken cancellationToken = default` so a token passed
  to `WithCancellation` flows in.
- A method that only forwards another task may return it directly (`return _inner.RunAsync(token);`) instead of
  `async`/`await`. Keep `async`/`await` when the call sits inside a `try` or `using`, or when the scope must outlive
  the call.
- Document cancellation with the fixed `cancellationToken` `<param>` text and the cancellation sentence in `<remarks>`;
  see [xml-documentation.md](xml-documentation.md#async-and-cancellation-wording).
- Use `ValueTask<T>` for hot paths that often complete synchronously. Await a `ValueTask` exactly once; never read
  `.Result` unless it is known complete.
- Do not wrap I/O in `Task.Run`. Reserve it for pushing CPU-bound work off a UI or request thread.
- Use `IAsyncEnumerable<T>` for paginated or streaming results. Use `long` for offsets and totals that can
  exceed `int.MaxValue` (for example an `X-Total-Count` header), and parse them with `CultureInfo.InvariantCulture`.

## Resource management

- Implement `IDisposable` when a type owns disposable fields or unmanaged resources, and `IAsyncDisposable` when
  cleanup is asynchronous (streams, connections).
- Keep a `private bool _disposed` flag. `Dispose` is idempotent, and members call
  `ObjectDisposedException.ThrowIf(_disposed, this)` first.
- Use `using` declarations for synchronous and `await using` for asynchronous disposables.
- A `sealed` class needs only the simple pattern. Use the full `protected virtual Dispose(bool disposing)` plus
  `GC.SuppressFinalize(this)` only for non-sealed types. Add a finalizer only when the type directly owns an
  unmanaged handle, and prefer a `SafeHandle`.
- If a type implements `IAsyncDisposable`, also implement `IDisposable` when callers may dispose it synchronously.
- Use `try`/`finally` for cleanup that is not an `IDisposable` (for example releasing a semaphore).

```csharp
public sealed class OrderCache : IDisposable
{
    private readonly SemaphoreSlim _gate = new(1, 1);
    private bool _disposed;

    public async Task RefreshAsync(CancellationToken cancellationToken = default)
    {
        ObjectDisposedException.ThrowIf(_disposed, this);

        await _gate.WaitAsync(cancellationToken).ConfigureAwait(false);
        try
        {
            // refresh
        }
        finally
        {
            _gate.Release();
        }
    }

    public void Dispose()
    {
        if (_disposed)
        {
            return;
        }

        _disposed = true;
        _gate.Dispose();
    }
}

// Consuming disposables inside a method
await using DbConnection connection = await dataSource.OpenConnectionAsync(cancellationToken).ConfigureAwait(false);
using StreamReader reader = new(path);
```

When `Dispose` can be called concurrently, flip the flag with `Interlocked.Exchange`.

## Error handling

- Throw the most specific exception that fits: `ArgumentNullException`, `ArgumentOutOfRangeException`,
  `InvalidOperationException` (wrong object state), `NotSupportedException`, `ObjectDisposedException`,
  `KeyNotFoundException`, `FormatException`. Never throw `Exception`, `SystemException`, `ApplicationException`,
  `NullReferenceException` or `IndexOutOfRangeException`.
- Define a custom exception only for a failure callers will handle by type. Derive from `Exception`, end the name
  with `Exception`, and keep the message actionable.
- Never swallow an exception: no empty `catch`, no `catch { return default; }`. A catch-all
  (`catch (Exception)`) belongs only at a boundary (request pipeline, background loop, top-level handler), and it logs
  with context.
- Rethrow with `throw;`. `throw ex;` resets the stack trace (analyzer CA2200). To add context, wrap:
  `throw new OrderProcessingException("...", ex);`.
- Filter with `when` instead of catching and rethrowing; the filter runs before the stack unwinds, so a non-matching
  exception keeps its original context.
- Do not use exceptions for expected control flow; expose a `TryXxx` method instead.
- Log structured, once, where the exception is handled: `_logger.LogError(ex, "Failed to load {OrderId}", orderId);`.
  Do not log at every layer it passes through.
- Cancellation is not a failure: `catch (OperationCanceledException) when (cancellationToken.IsCancellationRequested)`
  and stop quietly.
- Document each exception a method throws on purpose, guard clauses included, with `<exception cref="...">`.
  Put them on implementations rather than interfaces.

```csharp
try
{
    return await _client.GetAsync(id, cancellationToken).ConfigureAwait(false);
}
catch (HttpRequestException ex) when (ex.StatusCode == HttpStatusCode.NotFound)
{
    return null;
}
catch (Exception ex)
{
    _logger.LogError(ex, "Failed to get entity {Id}", id);
    throw;
}
```

## Performance defaults

- `List<T>` for collections of known size you mutate; `IEnumerable<T>` for streaming; `IReadOnlyList<T>` and
  `IReadOnlyCollection<T>` for return types that must not be modified.
- `StringBuilder` for concatenation in loops; interpolated strings for a single expression.
- `[GeneratedRegex]` (source-generated, AOT-safe) instead of `new Regex(...)` or the static `Regex` methods.
- `ValueTask<T>` on hot paths that often finish synchronously; `IAsyncEnumerable<T>` for streams and pagination.
- Source generators over reflection (JSON, logging, configuration binding): faster and trim-safe.
- Do not guess: measure with a benchmark or a profiler before replacing clear code with clever code.
- Avoid allocating in hot paths: `static` lambdas, `Span<T>`, pooled buffers, `FrozenDictionary` for read-mostly
  lookups. Treat these as optimizations to justify, not defaults.

## Code organization

- `sealed` by default. Unseal only for a deliberate extension point, and then document it.
- One top-level type per file, named after the type. Order members: constants and fields, constructors, properties,
  methods, nested types; public before private within a kind.
- Use `required` for mandatory properties and `init` for immutable ones.
- Prefer `record` over `class` for DTOs and value objects.
- Return early with guard clauses; avoid deep nesting.
- An internal class that is only instantiated by reflection or dependency injection triggers CA1812; suppress it with
  a justification: `[SuppressMessage("Performance", "CA1812", Justification = "Instantiated by dependency injection")]`.
- When an implementation must be swappable, one option: interfaces in an abstractions package
  (`Contoso.Orders.Abstractions`), an internal implementation registered through an `Add{Feature}` extension, and the
  choice made in the composition root (the host's `Program.cs`).

## DTOs and records

```csharp
/// <summary>
/// Represents a customer as the ordering API exchanges it.
/// </summary>
/// <remarks>
/// Instances are immutable; create a changed copy with a <see langword="with"/> expression.
/// </remarks>
public sealed record Customer
{
    /// <summary>Gets the unique customer identifier.</summary>
    /// <value>A non-empty identifier assigned by the customer store.</value>
    public required string Id { get; init; }

    /// <summary>Gets the name shown on invoices and in the portal.</summary>
    /// <value>A non-empty display name.</value>
    public required string Name { get; init; }

    /// <summary>Gets the address that receives order confirmations.</summary>
    /// <value>A valid email address, or <see langword="null"/> when none was provided.</value>
    public string? Email { get; init; }
}
```

- `sealed record` for immutability; `required` on every mandatory property; `init` accessors.
- Document every property on a public DTO, and say what `null` means for each optional one.
- One simple partial-update shape makes every changeable property nullable, with `null` meaning "no change"; only the
  key is `required` (XML documentation omitted for brevity). JSON Merge Patch or an optional wrapper are alternatives:

```csharp
public sealed record UpdateCustomerRequest
{
    public required string Id { get; init; }
    public string? Name { get; init; }  // null = no change
    public string? Email { get; init; } // null = no change
}
```

  When a field must also be clearable, `null` cannot carry both meanings: use a separate flag or an optional wrapper.

## XML documentation

Every public and protected type and member is documented, with `<summary>` and `<remarks>` on every type, `<value>` on
properties, a fixed tag order and fixed wording for cancellation and task results. The full profile, its prohibited
phrasing and complete examples are in [xml-documentation.md](xml-documentation.md); write the comment in the same change
as the code.

## Comments

- Comment why, not what: complex algorithms, business rules and non-obvious constraints.
- A TODO carries its owner and date: `// TODO: replace the polling loop - <author> - <date>`.
- Delete commented-out code; version control remembers it.

## Sources

- [Argument validation helpers (ArgumentNullException.ThrowIfNull)](https://learn.microsoft.com/en-us/dotnet/api/system.argumentnullexception.throwifnull)
- [Task-based asynchronous pattern](https://learn.microsoft.com/en-us/dotnet/standard/asynchronous-programming-patterns/task-based-asynchronous-pattern-tap)
- [Implement a Dispose method](https://learn.microsoft.com/en-us/dotnet/standard/garbage-collection/implementing-dispose)
- [Implement a DisposeAsync method](https://learn.microsoft.com/en-us/dotnet/standard/garbage-collection/implementing-disposeasync)
- [Exception handling best practices](https://learn.microsoft.com/en-us/dotnet/standard/exceptions/best-practices-for-exceptions)
- [CA2007: do not directly await a task](https://learn.microsoft.com/en-us/dotnet/fundamentals/code-analysis/quality-rules/ca2007)
- [CA2200: rethrow to preserve stack details](https://learn.microsoft.com/en-us/dotnet/fundamentals/code-analysis/quality-rules/ca2200)
- [XML documentation comments](https://learn.microsoft.com/en-us/dotnet/csharp/language-reference/xmldoc/)
- [Recommended XML tags](https://learn.microsoft.com/en-us/dotnet/csharp/language-reference/xmldoc/recommended-tags)
- [ValidateOptionsResultBuilder](https://learn.microsoft.com/en-us/dotnet/api/microsoft.extensions.options.validateoptionsresultbuilder)
- [Validator.TryValidateObject](https://learn.microsoft.com/en-us/dotnet/api/system.componentmodel.dataannotations.validator.tryvalidateobject)

Verified against .NET SDK 11.0.100 documentation (C# 15, .NET 11) on 2026-12-02.
