# Union types and closed hierarchies

C# 15 union types and `closed` class hierarchies, exhaustive matching, and the alternatives that work before C# 15.

Applies to: C# 15 (alternatives C# 9–14)

## Contents

- [Decide first](#decide-first)
- [Union types](#union-types)
- [Union patterns, null and exhaustiveness](#union-patterns-null-and-exhaustiveness)
- [Custom union types](#custom-union-types)
- [Closed hierarchies](#closed-hierarchies)
- [Alternatives before C# 15](#alternatives-before-c-15)
- [Sources](#sources)

## Decide first

| Situation | Use |
|---|---|
| `net11.0`, a value is exactly one of several unrelated types (`int`, `string`, a record) | `union` |
| `net11.0`, a hierarchy you own with data-carrying subtypes in one assembly | `closed` class or record |
| `net11.0`, success or error | `union Result<T>(T, Exception)` or a domain error type |
| `net10.0` or lower, project not opted in to C# 15 | nested sealed records with a private base constructor, a Result type, or a OneOf-style library |
| project already forced C# 15 on `net10.0` | `closed` is compiler-only (state it is unsupported); `union` only with a project-declared `UnionAttribute` and `IUnion` |

The rules for C# 15 on older targets live in [versions.md](versions.md#c-15-on-net100). Never raise `LangVersion` to reach these features.

## Union types

`C# 15 · SDK 11.0.100+ · net11.0`. A union is a value that is exactly one of its **case types**.

```csharp
public record class Cat(string Name);
public record class Dog(string Name, string Breed);
public record class Bird(string Name);

public union Pet(Cat, Dog, Bird);
public union IntOrString(int, string);

public record class None;
public record class Some<T>(T Value);
public union Option<T>(None, Some<T>);

Pet pet = new Dog("Rex", "Labrador");   // implicit union conversion from a case type
object? contents = pet.Value;           // the boxed case value
```

- Case types: any type convertible to `object`: classes, structs, interfaces, type parameters, nullable types, other unions.
- The compiler turns the declaration into a **struct** marked `[Union]` that implements `IUnion`, with a public constructor per case type and a
  `Value` property of type `object?`. Value-type cases are boxed. A `default` union holds `null`.
- A union adds no equality, cloning or deconstruction; it answers "which case is it?".
- The runtime types `UnionAttribute` and `IUnion` (namespace `System.Runtime.CompilerServices`) ship with the .NET 11 runtime. On
  `net10.0` they do not exist: see [versions.md](versions.md#c-15-on-net100).

A body is allowed, with restrictions:

```csharp
public record class Meters(double Value);
public record class Feet(double Value);

public union Length(Meters, Feet)
{
    public double TotalMeters => this switch
    {
        Meters m => m.Value,
        Feet f => f.Value * 0.3048,
        _ => throw new InvalidOperationException("The Length has no value."),
    };

    public Length Add(Length other) => new Meters(TotalMeters + other.TotalMeters);
}
```

- No instance fields, auto-properties or field-like events; no public single-parameter constructors (those are the generated creation
  members). Your own constructors must chain with `this(...)` to a generated one.
- Conversions: an implicit conversion exists from each case type. A user-defined implicit operator for the same type wins over the union
  conversion; if several case types fit equally well the conversion is ambiguous and the compiler reports an error. `Pet? maybe = new Dog(...)` works.
- Prefer unions with distinct, non-overlapping case types. Avoid recursive unions (`union Pet(Cat, Dog, Pet)`): patterns become easy to misread.
- Check serializer and framework support before putting a union in a wire contract or an entity; support is not implied by the language feature.

## Union patterns, null and exhaustiveness

Most patterns test the **contents** (`Value`), not the union instance:

| Pattern | Behavior on a union |
|---|---|
| type or declaration: `Dog`, `Dog d` | tests the contents against the type |
| property/positional **with** a type: `Dog { Breed: "Labrador" }` | tests the contents, then the nested patterns on the case value |
| property/positional **without** a type: `{ Name: "Rex" }` | uses the union's own properties or `Deconstruct` |
| list pattern | uses the union's own count and indexer |
| `var`, `_` | binds or matches the union instance, no unwrapping |
| constant, relational, `null` | tests the contents; `null` also matches a null union reference or null nullable wrapper |

```csharp
string Describe(Pet pet) => pet switch
{
    Dog d => d.Name,
    Cat c => c.Name,
    Bird b => b.Name,
    null => "no pet",          // default union: Value is null
};
```

- A `switch` that handles every case type is exhaustive. Handle null contents with a `null` arm rather than `_` or `var`: a catch-all also
  swallows any case added later, so the compiler can no longer warn about the missing arm.
- **Null states**: the tracked state of `Value` starts "maybe null" if any case type is nullable, else "not null". Creating from a case
  copies the incoming state. `HasValue`/`TryGetValue` queries make it "not null" on the `true` branch.
- **CS8655** (maybe-null contents, no `null` arm) appears when a case type is nullable (`union NullablePet(Cat?, Dog, Bird)`).
- When all case types are non-nullable, omitting the `null` arm produces **no** warning, yet a `default` union (uninitialized field,
  array element) still reaches the switch and throws `SwitchExpressionException`. Handle `null` whenever default values can occur.
- **CS8121**: `pet is Pet` is an error because no case type can match `Pet`; test contents with `pet is not null` or `pet.Value is not null`.
- `pet is not null` tests the contents; the empty property pattern `pet is { }` tests the union instance and always matches a struct union,
  even when `Value` is null.
- A union type can expose its own members (such as `Name`), which untyped property patterns then read: `pet is { Name: "Rex" }` matches a cat or a dog.

## Custom union types

For non-boxing storage, a class-based union, private constructors, or giving existing union-like types language support, write the union by hand.
Any class or struct with `[Union]` is a union type when it follows the **basic union pattern**:

- the `[Union]` attribute;
- one or more public constructors, each with a single by-value or `in` parameter (its type is a case type);
- a public `Value` property of type `object?` with a getter.

```csharp
using System.Runtime.CompilerServices;

[Union]
public readonly struct Quantity : IUnion
{
    private readonly double _value;
    private readonly bool _isCount;

    public Quantity(int count) => (_value, _isCount) = (count, true);
    public Quantity(double measure) => (_value, _isCount) = (measure, false);

    public object? Value => _isCount ? (int)_value : _value;

    public bool HasValue => true;
    public bool TryGetValue(out int value)
    {
        value = (int)_value;
        return _isCount;
    }

    public bool TryGetValue(out double value)
    {
        value = _value;
        return !_isCount;
    }
}

string Describe(Quantity quantity) => quantity switch
{
    int count => $"{count} items",
    double measure => $"{measure:F2} units",
};
```

- The **non-boxing access pattern** (`HasValue` plus one `TryGetValue(out T)` per case) lets type patterns call `TryGetValue` and null patterns call
  `HasValue`; each member serves its own pattern kind, and a missing one falls back to `Value`.
- A class-based union works the same way; its `null` pattern matches a null reference and a null `Value`.
- A **union member provider**: a public nested `IUnionMembers` interface the union implements, with static `Create` methods per case, a `Value`
  property and optional `TryGetValue`/`HasValue`. Use it when the union needs a private constructor or factory creation (for example a `record class` union).
- The compiler assumes soundness (`Value` is `null` or a case type, also for `default`), stability (creating from a case keeps that case), creation
  equivalence (a value convertible to two cases behaves the same either way) and access-pattern consistency (`HasValue`/`TryGetValue` agree with `Value`).
  Break these and matching misbehaves.

## Closed hierarchies

`C# 15 · SDK 11.0.100+ · net11.0`. `closed` fixes the direct subtypes of a class at compile time.

```csharp
// Assembly 1
public closed record class JobStatus;
public record class Queued : JobStatus;
public record class Running(int PercentComplete) : JobStatus;
public record class Completed(TimeSpan Elapsed) : JobStatus;
public record class Failed(string Error) : JobStatus;

public static string Describe(JobStatus status) => status switch
{
    Queued => "waiting to start",
    Running(var percent) => $"{percent}% complete",
    Completed(var elapsed) => $"finished in {elapsed.TotalSeconds:F1}s",
    Failed(var error) => $"failed: {error}",
    // no warning: every direct descendant is handled
};
```

Rules:

- A `closed` class is implicitly `abstract`; do not combine with `sealed`, `static` or an explicit `abstract`. It cannot be instantiated.
- Direct subtypes must live in the same assembly and module; another assembly cannot add one (`public record class Paused : JobStatus;` there is an error).
- Not transitive: a non-closed subtype can be derived from in other assemblies. Mark intermediate subtypes `closed` (or `sealed`) to extend or stop
  exhaustiveness down the hierarchy.
- `closed` is a contextual keyword: a type or alias named `closed` is an error (CS9380); write `@closed` where you need that identifier. An existing type named `union` likewise needs `@union`, or the declaration can be reported as an empty union (CS9370).
- A generic subtype of a closed class must use every one of its type parameters in the base specification (`Leaf<T> : Tree<T>` is fine,
  `Constant<U> : Tree<int>` is an error).
- A type parameter constrained to a closed class is switched exhaustively on the same terms (`where X : JobStatus`).
- A nullable governing type (`JobStatus?`) also needs a `null` arm.
- A direct subtype less accessible than the base (for example `internal` under a `public closed` base) is invisible to other assemblies: their switch
  warns CS8509. Make every direct subtype as accessible as the base, or accept a discard arm there.
- Arm order still matters: an arm for a subtype after an arm for its base is CS8510 (unreachable).
- Adding a direct subtype later makes every non-exhaustive switch warn: that is the point of the feature, and a source-breaking change for consumers.

## Alternatives before C# 15

**1. Abstract record with a private constructor and nested sealed records** (closed set, data-carrying cases):

```csharp
public abstract record JobStatus
{
    private JobStatus()
    {
    }

    public sealed record Queued : JobStatus;
    public sealed record Running(int PercentComplete) : JobStatus;
    public sealed record Completed(TimeSpan Elapsed) : JobStatus;
    public sealed record Failed(string Error) : JobStatus;
}

string text = status switch
{
    JobStatus.Queued => "queued",
    JobStatus.Running running => $"{running.PercentComplete}%",
    JobStatus.Completed done => $"done in {done.Elapsed}",
    JobStatus.Failed failed => failed.Error,
    _ => throw new UnreachableException(),
};
```

Only nested types can reach the private constructor, so the set is closed. The compiler cannot prove exhaustiveness: the `_` arm is required to
silence CS8509 and hides new cases. Compensate with a test that enumerates the nested types and asserts each is handled.

**2. Result type** for success or failure (expected failures only; exceptions stay for programmer errors and unexpected faults):

```csharp
public abstract record Result<T>
{
    private Result()
    {
    }

    public sealed record Success(T Value) : Result<T>;
    public sealed record Failure(string Error) : Result<T>;
}
```

For hot paths use a `readonly struct` holding `T? Value`, `string? Error` and a `Match<TOut>(Func<T, TOut>, Func<string, TOut>)` method; no allocation per result.

**3. OneOf-style libraries**: third-party generic structs such as `OneOf<T0, T1>` with `Match`/`Switch`. Quick for a few unrelated types; costs a
dependency, positional case names, and exhaustiveness only through `Match`.

| Need | Pre-C# 15 choice |
|---|---|
| closed set of related subtypes with data | abstract record + private constructor + nested sealed records |
| two outcomes, success or failure | Result type (record hierarchy, or struct on hot paths) |
| a few unrelated types (`int` or `string`) | OneOf-style library or a small hand-written wrapper |
| polymorphic JSON | hierarchy + serializer derived-type attributes; verify serializer support before choosing a union |
| failure is truly exceptional | exceptions, not a Result |

Migration to C# 15 (only on `net11.0`): remove the private constructor, add `closed`, move subtypes out of nesting if desired, delete the `_` arms;
replace success-or-error wrappers with `union Result<T>(T, Exception)`.

## Sources

- https://learn.microsoft.com/en-us/dotnet/csharp/language-reference/builtin-types/union
- https://learn.microsoft.com/en-us/dotnet/csharp/whats-new/tutorials/unions
- https://learn.microsoft.com/en-us/dotnet/csharp/language-reference/keywords/closed
- https://learn.microsoft.com/en-us/dotnet/csharp/language-reference/operators/patterns
- https://learn.microsoft.com/en-us/dotnet/csharp/whats-new/csharp-15
- https://learn.microsoft.com/en-us/dotnet/csharp/language-reference/configure-language-version

Verified against .NET SDK 11.0.100 documentation (C# 15, .NET 11) on 2026-12-02.
