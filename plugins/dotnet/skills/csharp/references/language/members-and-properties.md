# Members and properties

Fields, properties, indexers, events, methods, local functions, partial members, constructors and overload selection.

Applies to: C# 1–15

## Contents

- [Fields](#fields)
- [Properties](#properties)
- [The field keyword](#the-field-keyword)
- [Indexers](#indexers)
- [Events](#events)
- [Methods, optional and named arguments](#methods-optional-and-named-arguments)
- [params collections](#params-collections)
- [Local functions](#local-functions)
- [Partial members](#partial-members)
- [Constructors](#constructors)
- [Overloading and OverloadResolutionPriority](#overloading-and-overloadresolutionpriority)
- [Sources](#sources)

## Fields

- Private fields: `_camelCase`, `readonly` whenever never reassigned. Never expose public fields; use properties.
- `const` is a compile-time literal baked into every caller's IL: changing it needs recompiling dependents. For values that may
  change in a library, use `static readonly`. Constants: `UPPER_SNAKE_CASE`.
- `volatile` and `Interlocked`/`Lock` for shared mutable state: [statements-and-exceptions.md](statements-and-exceptions.md).
- `required` also applies to fields (see [required](#required-members)).

```csharp
private const int MAX_ATTEMPTS = 3;
private static readonly TimeSpan _delay = TimeSpan.FromSeconds(1);
private readonly List<Exception> _errors = [];
```

## Properties

| Form | Version | Use |
|---|---|---|
| auto `{ get; set; }` | 3 | simple state |
| get-only auto `{ get; }` and initializer `= value` | 6 | immutable, set in constructor or initializer |
| accessor accessibility `{ get; private set; }` | 2 | restrict mutation |
| expression-bodied `=> expr` | 6 / 7 | computed, side-effect free |
| `init` | 9 | set during construction, object initializers and `with` only |
| `required` | 11 | caller must set it |
| `field` | 14 | accessor body over the compiler backing field |

```csharp
public sealed class Customer
{
    public required string Id { get; init; }
    public string Name { get; set => field = value?.Trim() ?? string.Empty; } = string.Empty;
    public decimal Balance { get; private set; }
    public bool IsOverdrawn => Balance < 0m;
}
```

- Getters must be cheap and never throw; use a method for expensive work or side effects.
- Return copies or read-only views of mutable collections (`IReadOnlyList<T>`), not the backing list.
- Attributes on an auto-property's backing field: `[field: NonSerialized]` (C# 7.3).
- `init` needs the `IsExternalInit` type: shipped with net5.0+; targets older than that declare it themselves (internal polyfill).

### Required members

`C# 11`. `required` forces callers to set a field or property in an object initializer (or via a constructor marked
`[SetsRequiredMembers]` from `System.Diagnostics.CodeAnalysis`).

```csharp
public sealed class EmailMessage
{
    public required string To { get; init; }
    public required string Subject { get; init; }
    public string Body { get; init; } = string.Empty;
}

EmailMessage message = new() { To = "a@b.example", Subject = "Hi" };   // omitting To is a compile error
```

- A required member must be at least as accessible as its containing type.
- Derived types inherit the obligation; an override of a required property stays required.
- Types with required members do not satisfy a `new()` constraint.
- `required` + `init` is the default for DTOs without a positional record. Positional records: [types-and-records.md](types-and-records.md).
- The compiler needs `RequiredMemberAttribute` and `CompilerFeatureRequiredAttribute` (ship with .NET 7+); older targets need polyfills.

## The field keyword

`C# 14` (preview in C# 13 behind `LangVersion=preview`, not usable by default there).

`field` inside an accessor refers to the compiler-generated backing field, so no declared field is needed. Either accessor may
have a body; the other may stay automatic.

```csharp
public string Email
{
    get;
    set => field = value?.Trim().ToLowerInvariant() ?? string.Empty;
}

public HttpClient Client => field ??= new HttpClient();   // lazy; not thread-safe
```

- Prefer `field` over a hand-declared backing field when the field is used by exactly one property.
- Keep an explicit field when several members touch it, or you need `volatile`/`readonly` semantics on it.
- A member or variable already named `field` is shadowed inside accessors. Use `@field` for the identifier or `this.field`
  for a member; better, rename it.
- A non-nullable reference property needs an initializer (`= string.Empty`) or `required` to avoid nullable warnings.
- `field ??= ...` is not thread-safe; use `Lazy<T>` when concurrent first access matters.

## Indexers

```csharp
public sealed class Grid(int width, int height)
{
    private readonly int[] _cells = new int[width * height];

    public int this[int row, int column]
    {
        get => _cells[(row * width) + column];
        set => _cells[(row * width) + column] = value;
    }
}
```

- A type with `Count` or `Length` and an `int` indexer supports `^1` (index from end) implicitly; adding `Slice(int, int)` adds
  range support (`grid[1..3]`). Details: [collections-tuples-ranges.md](collections-tuples-ranges.md).
- Indexers can be overloaded by parameter type and can be partial (C# 13).
- Add an indexer to an existing type you do not own with an extension indexer (C# 15):
  [extension-members.md](extension-members.md).

## Events

```csharp
public sealed class OrderPublisher
{
    public event EventHandler<OrderShippedEventArgs>? OrderShipped;

    private void OnOrderShipped(OrderShippedEventArgs e)
    {
        OrderShipped?.Invoke(this, e);   // single read of the delegate: safe against concurrent unsubscribe
    }
}

public sealed class OrderShippedEventArgs(int orderId) : EventArgs
{
    public int OrderId { get; } = orderId;
}
```

- Use `EventHandler<TEventArgs>`; raise from a `protected virtual void OnX` in unsealed types.
- Custom accessors (`add`/`remove`) only to forward, lock or store weakly.
- Pitfalls: a subscription keeps the subscriber alive (unsubscribe or use weak events); `static` events leak; an exception
  from one handler aborts the rest; `async void` is acceptable only for handlers.
- **Partial events (C# 14)**: the defining declaration is field-like (`public partial event EventHandler? Changed;`); the
  implementing declaration must supply `add` and `remove`. See [Partial members](#partial-members).

## Methods, optional and named arguments

```csharp
public Task SendAsync(
    string to,
    string subject = "",
    bool highPriority = false,
    CancellationToken cancellationToken = default)
{
    return Task.CompletedTask;
}

await SendAsync("a@b.example", highPriority: true);                    // named, skipping an optional
await SendAsync(to: "a@b.example", subject: "Hi", cancellationToken: ct); // named in any order
```

- Optional values are copied into the **call site** at compile time. Changing a default in a library does not change
  already-compiled callers. In public library APIs, prefer overloads when the default may change.
- Defaults must be compile-time constants, `default` or `new()` for structs.
- Non-trailing named arguments (C# 7.2): a named argument may precede positional ones only if it is in its correct position.
- Use named arguments for boolean and literal arguments at call sites.
- `out var`, `ref`, `in`: [memory-ref-and-unsafe.md](memory-ref-and-unsafe.md). Expression-bodied methods: use for one-liners only.
- Return `Task`/`ValueTask` for async members: [async-and-iterators.md](async-and-iterators.md).

## params collections

`C# 13`. Before C# 13 `params` accepted only arrays. Now it accepts arrays, `Span<T>`, `ReadOnlySpan<T>`, any type usable with a
collection expression (implements `IEnumerable<T>` with an `Add` method), and the interfaces `IEnumerable<T>`,
`IReadOnlyCollection<T>`, `IReadOnlyList<T>`, `ICollection<T>`, `IList<T>`.

```csharp
public static int Sum(params ReadOnlySpan<int> values)   // no array allocation for the call
{
    int total = 0;
    foreach (int value in values)
    {
        total += value;
    }

    return total;
}

int a = Sum(1, 2, 3);
int b = Sum([4, 5]);
```

- Prefer `params ReadOnlySpan<T>` for new hot-path APIs: the compiler can stack-allocate the arguments. The span must not escape the call.
- With an interface type, the compiler synthesizes the storage; expect an allocation.
- `params` is last, one per method. When both `params T[]` and `params ReadOnlySpan<T>` overloads exist, the span overload is
  the better target for new code; steer with `OverloadResolutionPriority` (below).

## Local functions

`C# 7`; `static` local functions `C# 8`; attributes on local functions `C# 9`.

```csharp
public static IEnumerable<int> Evens(IEnumerable<int> source)
{
    ArgumentNullException.ThrowIfNull(source);    // runs eagerly, not at first MoveNext
    return Iterate(source);

    static IEnumerable<int> Iterate(IEnumerable<int> items)
    {
        foreach (int item in items)
        {
            if (item % 2 == 0)
            {
                yield return item;
            }
        }
    }
}
```

- Make a local function `static` unless it needs the enclosing state: `static` prevents accidental captures and the closure.
- A non-static local function that captures uses a struct closure (no heap allocation) unless converted to a delegate.
- Local functions may be `async`, generic, iterators, and declared after use.
- Use them for eager-validate-then-iterate (above), recursion helpers, and local algorithms. Do not nest deeply.

## Partial members

A partial member has one **defining declaration** (no body) and, usually, one **implementing declaration** (with body).
Both start with `partial` and must have matching signatures.

| Member | Allowed since | Implementation required |
|---|---|---|
| method | 3 (void, private, no `out`, no virtual/override/sealed/new/extern); extended in 9 | optional only in the original restricted form; any other form (accessibility, return value, `out`, ...) must be implemented |
| property, indexer | 13 | yes; implementing declaration cannot be an auto-property |
| event | 14 | yes; implementing declaration has `add` and `remove` |
| instance constructor | 14 | yes; only the implementing declaration has `this(...)`/`base(...)` |

`partial` is not allowed on static constructors, finalizers or operators.

```csharp
public partial class Widget
{
    public partial string Name { get; set; }          // defining
    public partial Widget(string name);               // defining constructor, C# 14
}

public partial class Widget
{
    private string _name = string.Empty;

    public partial string Name                          // implementing
    {
        get => _name;
        set => _name = value;
    }

    public partial Widget(string name) : base()         // implementing constructor
    {
        _name = name;
    }
}
```

- The implementing accessor of a partial property may use the `field` keyword.
- Signatures must match (accessibility, parameter types, ref kinds, return type, tuple names). Differences in default
  values, parameter names and some nullable annotations are warnings.
- Caller-info attributes belong on the defining declaration; those on the implementing one are ignored with a warning.
- Only one part of a partial type may use primary-constructor syntax.
- Typical use: source generators, for example `[GeneratedRegex("cat|dog")] private static partial Regex CatOrDog();`.

## Constructors

```csharp
public sealed class Connection
{
    private Connection(string host, int port)
    {
        Host = host;
        Port = port;
    }

    public Connection(string host)
        : this(host, 443)
    {
    }

    public string Host { get; }
    public int Port { get; }

    public static Connection Create(string host) => new(host, 443);   // factory over a private constructor
}
```

- Chain with `this(...)` to avoid duplicated initialization; the most specific constructor does the work.
- A static constructor takes no modifiers or parameters and runs once per closed type; avoid unless field initializers
  cannot express the setup.
- Validate arguments first (`ArgumentNullException.ThrowIfNull`), before assigning fields.
- Construction order and primary constructors: [types-and-records.md](types-and-records.md).
- Use a static factory when construction can fail, needs a name, or is async.

## Overloading and OverloadResolutionPriority

- Overloads should differ meaningfully in parameter types. Avoid overloads that differ only by optional parameters, by
  `ref`/`out`/`in`, or by `params` vs array in the same type.
- Optional-parameter methods lose to otherwise-equal overloads without defaults; the expanded `params` form loses to the normal form.

`C# 13`: `OverloadResolutionPriorityAttribute` lets a **library author** add a better overload without breaking source
that recompiles; the highest priority wins, the default is 0. Use it sparingly and only in libraries.

```csharp
using System.Runtime.CompilerServices;

public static class Totals
{
    public static int Sum(params int[] values) => Sum(values.AsSpan());

    [OverloadResolutionPriority(1)]
    public static int Sum(params ReadOnlySpan<int> values)   // preferred when both apply
    {
        int total = 0;
        foreach (int value in values)
        {
            total += value;
        }

        return total;
    }
}
```

## Sources

- https://learn.microsoft.com/en-us/dotnet/csharp/whats-new/csharp-14
- https://learn.microsoft.com/en-us/dotnet/csharp/whats-new/csharp-13
- https://learn.microsoft.com/en-us/dotnet/csharp/whats-new/csharp-version-history
- https://learn.microsoft.com/en-us/dotnet/csharp/language-reference/keywords/partial-member
- https://learn.microsoft.com/en-us/dotnet/csharp/language-reference/keywords/extension

Verified against .NET SDK 11.0.100 documentation (C# 15, .NET 11) on 2026-12-02.
