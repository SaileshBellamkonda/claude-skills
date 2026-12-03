# Types and records

Declaring classes, structs, records, interfaces, enums, delegates and their modifiers, constructors and finalizers.

Applies to: C# 1–15

## Contents

- [Classes and constructor order](#classes-and-constructor-order)
- [Structs](#structs)
- [Records](#records)
- [Primary constructors](#primary-constructors)
- [Interfaces](#interfaces)
- [Enums](#enums)
- [Delegates](#delegates)
- [Partial, file-local, static and nested types](#partial-file-local-static-and-nested-types)
- [Access modifiers, sealed and abstract](#access-modifiers-sealed-and-abstract)
- [Finalizers](#finalizers)
- [Sources](#sources)

## Classes and constructor order

Seal classes unless inheritance is the point. Mark base classes `abstract` when they are never instantiated.

Object construction order for `new Derived()`:

1. Derived field initializers, then the base constructor chain (base field initializers, then base body), then the derived body.
2. `this(...)` chaining runs the other constructor first; the initializers run only once, in the constructor that calls `base`.
3. Object-initializer assignments run after all constructors finish.

```csharp
public abstract class Shape
{
    protected Shape()
    {
        Describe(); // pitfall: runs before the derived constructor body
    }

    protected abstract void Describe();
}

public sealed class Circle : Shape
{
    private readonly double _radius = 2.0; // initializer already ran; the constructor body below has not

    public Circle(double radius)
    {
        _radius = radius;
    }

    protected override void Describe() => Console.WriteLine(_radius); // prints 2.0, not radius
}
```

- Never call virtual members from a constructor.
- A static constructor runs once per closed type, before first use; keep it trivial (exceptions poison the type).
- Static field initializers run in textual order.

## Structs

`C# 1`, extended in 7.2, 8, 10, 11.

| Feature | Version | Notes |
|---|---|---|
| `readonly struct` | 7.2 | all fields readonly; avoids defensive copies; prefer for value types |
| `readonly` members | 8 | per-member `readonly` on a mutable struct |
| `ref struct` | 7.2 | stack-only; see [memory-ref-and-unsafe.md](memory-ref-and-unsafe.md) |
| parameterless constructors, field initializers, `with` | 10 | field initializers need an explicit constructor; `default(T)` and arrays skip the parameterless constructor |
| auto-default structs | 11 | unassigned fields are zeroed automatically; no CS0171 |
| `record struct` | 10 | see [Records](#records) |

```csharp
public readonly struct Money : IEquatable<Money>
{
    public Money(decimal amount, string currency)
    {
        Amount = amount;
        Currency = currency;
    }

    public decimal Amount { get; }
    public string Currency { get; }

    public bool Equals(Money other) => Amount == other.Amount && Currency == other.Currency;
    public override bool Equals(object? obj) => obj is Money other && Equals(other);
    public override int GetHashCode() => HashCode.Combine(Amount, Currency);
}
```

- Use a struct for small (about 16 bytes or less), immutable values with value semantics. Use a class otherwise.
- Avoid mutable structs: copies hide mutation (`list[0].X = 1` fails; `foreach` variables are copies).
- Pass big readonly structs as `in` parameters; see [memory-ref-and-unsafe.md](memory-ref-and-unsafe.md).
- Implement `IEquatable<T>`, `Equals` and `GetHashCode` yourself or use `record struct`; the inherited reflection-based equality is slow.

## Records

`C# 9` (record class), `C# 10` (record struct, sealed `ToString`).

```csharp
public sealed record Person(string Name, int Age);                // record class, init-only properties
public readonly record struct Point(int X, int Y);                // immutable record struct
public record struct Counter(int Value);                          // mutable: positional properties get set
public abstract record Shape(string Id);
public sealed record Circle(string Id, double Radius) : Shape(Id);
```

Compiler-generated members: constructor, positional properties, `Deconstruct`, value-based `Equals`/`GetHashCode`/`==`/`!=`,
`ToString`, copy constructor and a hidden clone method for `with`.

| Aspect | Rule |
|---|---|
| Equality | same runtime type (record classes) and all instance fields equal via `EqualityComparer<T>.Default` per field |
| Reference-typed members | compared with their own `Equals`; collections compare by reference, so two records holding equal lists are unequal |
| `with` | shallow copy then apply initializers; preserves the runtime type: a `Circle` held as `Shape` stays a `Circle` |
| Printing | `Person { Name = Ann, Age = 3 }`, built by a protected `PrintMembers`; seal an override with `public sealed override string ToString()` |
| Inheritance | records derive only from records (or `object`); classes cannot derive from records; record structs cannot inherit |
| Positional attributes | target the property: `[property: JsonPropertyName("n")] string Name` |
| Members | add bodies, methods, extra properties and extra constructors (which must call `this(...)`) freely |

```csharp
Person ann = new("Ann", 30);
Person older = ann with { Age = 31 };
(string name, int age) = ann;                 // Deconstruct
bool same = ann == new Person("Ann", 30);     // true
```

- Prefer records for DTOs, messages, value objects and immutable data. Prefer classes for entities with identity and lifecycle.
- Do not put mutable state into a record used as a dictionary key or in a `HashSet<T>`: the hash changes.
- A positional record class generates `init` properties; a plain `record struct` generates mutable properties. Prefer
  `readonly record struct`.
- With `required`/`init` instead of positional syntax, `with` still works; see [members-and-properties.md](members-and-properties.md).
- Closed record hierarchies (C# 15): [unions-and-closed-hierarchies.md](unions-and-closed-hierarchies.md).

## Primary constructors

`C# 12` (classes and structs; records had positional syntax since C# 9).

```csharp
public sealed class OrderService(IOrderRepository repository, ILogger<OrderService> logger)
{
    public async Task<Order?> FindAsync(int id, CancellationToken cancellationToken = default)
    {
        logger.LogDebug("Finding order {Id}", id);
        return await repository.FindAsync(id, cancellationToken);
    }
}
```

Semantics:

- The parameters are in scope in the whole type body but are **not members**: no property is generated, `this.repository` does not compile.
  Only records synthesize public properties for their parameters.
- A parameter used inside an instance member is **captured** into a compiler-generated mutable field. Parameters are not readonly:

```csharp
public sealed class Counter(int start)
{
    public int Next() => start++; // mutates the hidden field; legal and surprising
}
```

- Use a parameter either in member initializers or in member bodies, not both: mixing warns (CS9124) because the value is
  stored twice.
- Expose or protect state explicitly when it matters:

```csharp
public sealed class Mailer(ISender sender)
{
    private readonly ISender _sender = sender ?? throw new ArgumentNullException(nameof(sender));

    public void Send(string message) => _sender.Send(message); // uses the field, never the parameter
}
```

- Every other constructor must chain with `this(...)`. A derived class passes arguments in its base list: `class Derived(int x) : Base(x)`.
- Only one part of a partial type may declare the primary constructor.
- A class with a primary constructor and no other constructor has no parameterless constructor.

| Choose | When |
|---|---|
| Primary constructor | dependency-injected services, simple immutable classes, parameters used as-is |
| Positional record | immutable data carriers wanting equality, `with` and `Deconstruct` |
| Explicit constructor | validation beyond a null check, `_camelCase` field naming required by the project, multiple construction paths |

Project naming rules (for example `_camelCase` private fields) win: if they forbid bare captured parameters, assign a field explicitly.

## Interfaces

`C# 1`; default members `C# 8`; static abstract/virtual members `C# 11`; non-virtual static members on older runtimes `C# 15`.

```csharp
public interface IAuditLog
{
    void Write(string message);

    void WriteError(string message) => Write($"ERROR: {message}"); // default implementation, C# 8

    static string Format(string message) => message.Trim(); // static member, callable as IAuditLog.Format(...)
}
```

- Default members need a runtime with default-interface-method support (.NET Core 3.0+, .NET Standard 2.1+; not .NET Framework).
  They are reachable only through the interface type: `((IAuditLog)impl).WriteError(...)`, not `impl.WriteError(...)`.
- Use default members to add members to a published interface without breaking implementers. Avoid them for new designs; use
  an abstract base class or an extension method instead.
- Implement explicitly (`void IAuditLog.Write(...)`) to hide members or resolve name clashes.
- Static abstract and virtual members (C# 11, runtime .NET 7+) let an interface require static members, operators and
  factories. They are callable only through a type parameter:

```csharp
public interface IDefaultValue<TSelf>
    where TSelf : IDefaultValue<TSelf>
{
    static abstract TSelf Default { get; }
}

public static class Defaults
{
    public static T Create<T>()
        where T : IDefaultValue<T> => T.Default; // `IDefaultValue<X>.Default` is not allowed
}
```

- C# 15 lets you declare and call **non-virtual** static interface members (like `Format` above) when the target runtime lacks
  default-interface-method support. Instance default implementations, `static abstract`/`static virtual` members and protected
  interface members still need runtime support. This is a C# 15 feature: see [versions.md](versions.md) for TFM rules.
- Generic math builds on static abstract members: [generics.md](generics.md).

## Enums

```csharp
public enum OrderStatus
{
    Pending = 1,
    Shipped,
    Delivered,
}

[Flags]
public enum FileModes
{
    None = 0,
    Read = 1 << 0,
    Write = 1 << 1,
    ReadWrite = Read | Write,
}
```

- Name plural for `[Flags]`, singular otherwise. Give `None = 0`. Use powers of two or `1 << n` for flags.
- Choose the underlying type only when it matters (`enum Mode : byte`).
- Any underlying value can be cast to the enum: validate external input with `Enum.IsDefined<TEnum>(value)`, and give
  `switch` over an enum a fallback arm (CS8524 warns when unnamed values are unhandled). See [pattern-matching.md](pattern-matching.md).
- Test flags with `(modes & FileModes.Read) != 0` or `modes.HasFlag(FileModes.Read)` (cheap on modern .NET). The pattern
  `modes is FileModes.Read` tests exact equality, not "contains Read".
- Do not add behavior to enums; use extension methods ([extension-members.md](extension-members.md)).

## Delegates

- Prefer `Action`, `Func<>` and `Predicate<T>`. Declare a custom delegate only for `ref`/`out`/`in`/`params` parameters or a
  meaningful public name: `public delegate bool TryParse<T>(string text, out T result);`.
- Events use `EventHandler<TEventArgs>`; see [members-and-properties.md](members-and-properties.md).
- Invoke possibly-null delegates with `handler?.Invoke(args)` (reads the field once, so it is thread-safe against unsubscribe).
- Lambdas, method groups and natural delegate types: [expressions-and-lambdas.md](expressions-and-lambdas.md).
- Function pointers (`delegate*`): [memory-ref-and-unsafe.md](memory-ref-and-unsafe.md).

## Partial, file-local, static and nested types

**Partial types** (`C# 2`): one type split across files, mainly for generated code. Every part carries `partial`; accessibility,
base types and interfaces combine. Members: [members-and-properties.md](members-and-properties.md#partial-members).

```csharp
public partial class Customer
{
    public required string Name { get; init; }
}

public partial class Customer // generated part
{
    partial void OnCreated();
}
```

**File-local types** (`C# 11`): `file` limits a top-level type to its source file.

```csharp
file sealed class ParserHelper
{
    public static int Parse(string text) => int.Parse(text);
}
```

- Same name may exist in two files. A `file` type cannot appear in the signature of a non-`file` member.
- Use for source-generator output and private helpers; `file` cannot combine with other accessibility modifiers.

**Static classes** (`C# 2`): `static class` is implicitly `abstract sealed`, holds only static members, and hosts extension
methods and blocks. Do not create "Utils" dumping grounds; group by purpose.

**Nested types**: private by default. Use for implementation details (builders, enumerators). Avoid public nested types
except for tightly bound helpers and closed-hierarchy cases.

## Access modifiers, sealed and abstract

| Modifier | Visible to | Default for |
|---|---|---|
| `public` | everything | interface members |
| `internal` | same assembly | top-level types |
| `private` | containing type | members, nested types |
| `protected` | containing and derived types | |
| `protected internal` | derived types or same assembly | |
| `private protected` | derived types in the same assembly (C# 7.2) | |
| `file` | same source file, types only (C# 11) | |

- `sealed class` stops inheritance; `sealed override` stops further overriding. `abstract` cannot combine with `sealed`
  or `static`. A `closed` class (C# 15) is implicitly `abstract` and limits direct subtypes to its assembly:
  [unions-and-closed-hierarchies.md](unions-and-closed-hierarchies.md).
- Covariant return types (`C# 9`): an override may return a more derived type than the base method.
- Hide with `new` only to resolve a base clash; prefer renaming. Mark overrides explicitly; do not make members `virtual`
  by habit.

## Finalizers

```csharp
public sealed class NativeBuffer : IDisposable
{
    private IntPtr _handle;

    ~NativeBuffer() => Release();

    public void Dispose()
    {
        Release();
        GC.SuppressFinalize(this);
    }

    private void Release() => _handle = IntPtr.Zero; // free the native resource here
}
```

- Add a finalizer only when the type directly owns an unmanaged resource; prefer `SafeHandle` and no finalizer.
- Finalizers run non-deterministically on a finalizer thread, take no modifiers or parameters, cannot be inherited or called explicitly, and cannot be declared on structs.
- Pair with `IDisposable` and `GC.SuppressFinalize`. Disposal patterns: [statements-and-exceptions.md](statements-and-exceptions.md).

## Sources

- https://learn.microsoft.com/en-us/dotnet/csharp/whats-new/csharp-version-history
- https://learn.microsoft.com/en-us/dotnet/csharp/whats-new/csharp-15
- https://learn.microsoft.com/en-us/dotnet/csharp/language-reference/keywords/partial-member

Verified against .NET SDK 11.0.100 documentation (C# 15, .NET 11) on 2026-12-02.
