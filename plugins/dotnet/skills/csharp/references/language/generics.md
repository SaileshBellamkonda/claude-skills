# Generics

Generic types and methods, constraints, variance, static abstract members and generic math, generic attributes, type inference.

Applies to: C# 2–15

## Contents

- [Basics](#basics)
- [Constraints](#constraints)
- [allows ref struct](#allows-ref-struct)
- [Nullability of T](#nullability-of-t)
- [Variance](#variance)
- [Static abstract members and generic math](#static-abstract-members-and-generic-math)
- [Generic attributes](#generic-attributes)
- [nameof on unbound generic types](#nameof-on-unbound-generic-types)
- [Type inference and practical tips](#type-inference-and-practical-tips)
- [Performance notes](#performance-notes)
- [Sources](#sources)

## Basics

- Type parameters: `T` for a single parameter, otherwise a descriptive name starting with `T` (`TKey`, `TValue`, `TResult`, `TEntity`).
- Generics are reified: `List<int>` and `List<string>` are distinct runtime types; value-type instantiations are specialized by the
  JIT (no boxing), reference-type instantiations share code.
- Static fields and static constructors exist once per closed type: `Cache<int>.Count` and `Cache<string>.Count` are different fields.
- Keep generic APIs small: more than two or three type parameters usually signals a missing abstraction.

```csharp
public sealed class Cache<TKey, TValue>
    where TKey : notnull
{
    private readonly Dictionary<TKey, TValue> _items = [];

    public bool TryGet(TKey key, out TValue? value) => _items.TryGetValue(key, out value);

    public void Set(TKey key, TValue value) => _items[key] = value;
}
```

## Constraints

| Constraint | Meaning | Since |
|---|---|---|
| `where T : class` | reference type; `class?` also allows nullable reference types | 2, 8 |
| `where T : struct` | non-nullable value type | 2 |
| `where T : notnull` | non-nullable reference or value type | 8 |
| `where T : unmanaged` | value type with no managed references (pointers, `stackalloc`, interop) | 7.3 |
| `where T : new()` | public parameterless constructor | 2 |
| `where T : BaseClass`, `IFoo`, `U` | derives from, implements, or is another type parameter | 2 |
| `where T : Enum`, `Delegate`, `MulticastDelegate` | enum or delegate type | 7.3 |
| `where T : default` | in overrides and explicit interface implementations, disambiguates an unconstrained `T?` | 9 |
| `where T : allows ref struct` | anti-constraint: `T` may be a `ref struct` | 13 |

- Order inside one `where`: a primary constraint (`class`, `struct`, `unmanaged`, `notnull` or a base class) first, interfaces next,
  `new()` after them, `allows ref struct` last.
- Constrain only what the body uses; every constraint narrows callers. Prefer an interface constraint over `class` + casts.
- Combine for numbers: `where T : struct, INumber<T>`.
- `new T()` compiles to `Activator.CreateInstance<T>()`, slower than a direct call; prefer a factory delegate `Func<T>` or a static abstract `T.Create()`.
- Self-referencing constraints give curiously-recurring forms: `where TSelf : IFoo<TSelf>`.

## allows ref struct

`C# 13`. Lets a generic API accept `Span<T>`-like types.

```csharp
public sealed class Visitor<T>
    where T : allows ref struct
{
    public void Visit(scoped T value)
    {
        // value follows ref safety rules: not boxed, not stored in fields
    }
}
```

- The compiler applies ref-safety rules to every use of such a `T`: no boxing, no storage in fields of ordinary types, no conversion
  to `object` or a non-`ref struct` interface type, no use as a type argument for a type parameter that lacks the anti-constraint.
- A `ref struct` may implement interfaces (C# 13) but cannot convert to the interface type; call its members through a type
  parameter that `allows ref struct`. Memory rules: [memory-ref-and-unsafe.md](memory-ref-and-unsafe.md).

## Nullability of T

| Declaration | `T?` means |
|---|---|
| `where T : struct` | `Nullable<T>` |
| `where T : class` | a nullable reference |
| unconstrained or `notnull` (C# 9) | annotation only: may be `default`; for a value-type `T` it is still `T`, not `Nullable<T>` |

- Use `default!` only with a comment saying why. `where T : notnull` for dictionary keys. Details: [nullability.md](nullability.md).

## Variance

Only interfaces and delegates are variant, and only for reference-type arguments.

```csharp
public interface IProducer<out T>
{
    T Produce();
}

public interface IConsumer<in T>
{
    void Consume(T item);
}

IEnumerable<string> names = ["a", "b"];
IEnumerable<object> objects = names;      // covariance (out): producers

Action<object> logObject = o => Console.WriteLine(o);
Action<string> logString = logObject;     // contravariance (in): consumers
```

- `out T`: `T` appears only in output positions (return values). `in T`: only in input positions (parameters).
- Examples: `IEnumerable<out T>`, `IReadOnlyList<out T>`, `Func<out TResult>`, `IComparer<in T>`, `IEqualityComparer<in T>`, `Action<in T>`.
- Classes, structs and collections such as `List<T>` are invariant. Arrays are covariant at runtime and unsafe:
  `object[] items = new string[1]; items[0] = 1;` throws `ArrayTypeMismatchException`.
- Variance does not apply to value-type arguments (`IEnumerable<int>` is not an `IEnumerable<object>`).

## Static abstract members and generic math

`C# 11`, runtime .NET 7+. Interfaces can require static members and operators. The members are callable only through a type parameter.

```csharp
public static T Sum<T>(IEnumerable<T> values)
    where T : INumber<T>
{
    T total = T.Zero;
    foreach (T value in values)
    {
        total += value;
    }

    return total;
}

public interface IParseDefault<TSelf>
    where TSelf : IParseDefault<TSelf>
{
    static abstract TSelf Parse(string text);
    static virtual TSelf Fallback => TSelf.Parse("0");
}
```

- `static abstract` members must be implemented by the type (`public static`); `static virtual` provide defaults.
- `T.Parse(...)` through `IParsable<T>` and operators through `IAdditionOperators<TSelf, TOther, TResult>` need no reflection.
- Choose the narrowest interface: `INumber<T>` for general arithmetic, `IAdditionOperators<T, T, T>` plus `IAdditiveIdentity<T, T>`
  for sums, `IBinaryInteger<T>` for bit work, `IParsable<T>`/`ISpanParsable<T>` for parsing.
- Convert between numeric types with `T.CreateChecked(x)` (throws on overflow), `CreateSaturating`, `CreateTruncating`.
- Cannot call a static abstract member on the interface type itself: `IParseDefault<X>.Parse(...)` does not compile.
- Operators in interfaces use the same pairing and checked rules: [operators-and-conversions.md](operators-and-conversions.md).
- Interface-side rules (default and static members): [types-and-records.md](types-and-records.md). Numeric type catalog: the runtime
  numerics reference.

## Generic attributes

`C# 11`. Attribute classes may be generic; the use site supplies concrete type arguments.

```csharp
public sealed class ConverterAttribute<TConverter> : Attribute
    where TConverter : class, new()
{
}

[Converter<UpperCaseConverter>]
public sealed class Customer
{
}
```

- Type arguments at the use site must be fully known: no type parameters of the enclosing type, no `dynamic`, no annotated nullable
  reference types such as `string?`.
- Prefer the generic form over `Type`-valued parameters (`[Converter(typeof(UpperCaseConverter))]`) in new code: constraints are checked
  by the compiler.
- Attribute rules and compiler-support attributes: [attributes-and-compiler-features.md](attributes-and-compiler-features.md).

## nameof on unbound generic types

`C# 14`. `nameof(List<>)` evaluates to `"List"` and `nameof(Dictionary<,>)` to `"Dictionary"`. Before C# 14 you had to write a closed
form such as `nameof(List<int>)`. Use it in diagnostics and registrations; it needs `LangVersion` 14, so do not use it on `net9.0` or
lower.

## Type inference and practical tips

- Inference uses the arguments only, never the return type or constraints: `Create<T>()` always needs `Create<Order>()`.
- Conflicting argument types make inference fail; cast one argument or write the type arguments.
- Lambdas and method groups participate in inference (`items.Select(x => x.Id)`, natural function types since C# 10).
- Open generics in registrations and reflection: `typeof(IRepository<>)`, `typeof(Repository<>)`, `typeof(Dictionary<,>)`.
- Type tests on a type parameter: `value is int i` (C# 7.1 patterns on generics) or `typeof(T) == typeof(int)`. The JIT folds the latter
  for value types, so each instantiation keeps only its branch.
- Avoid boxing: constrain with `IEquatable<T>`/`IComparable<T>` and use `EqualityComparer<T>.Default`, not `object.Equals`.
- Use `default` for the default value (`T value = default;`); `default(T)` when no target type exists.
- Avoid `MakeGenericType` and `MakeGenericMethod` in Native AOT or trimmed code (value-type instantiations may be missing): see the AOT references.
- A generic method that only forwards its type parameter to one `object` use should not be generic.
- Do not add a type parameter just to avoid a cast in one place; add an overload or a constraint instead.

## Performance notes

- Value-type instantiations get their own JIT-specialized code: no boxing, inlinable calls. Reference-type instantiations share one body, so a call through a constrained interface on a reference type is an interface dispatch.
- A `struct` implementing a constraint interface (`where TComparer : struct, IComparer<T>`) is called without boxing or virtual dispatch; this is the pattern for allocation-free strategy parameters.
- `static abstract` generic math (`T.Zero`, `a + b`) compiles to direct calls for primitives; it is faster than `Func<T, T, T>` delegates or `dynamic`.
- Avoid `new T()`, `Activator.CreateInstance` and reflection in hot paths; pass a factory or use a static abstract `Create`.
- Each closed generic instantiation over a value type adds code size and startup cost (more so under Native AOT): do not instantiate one API over dozens of value types without need.

## Sources

- https://learn.microsoft.com/en-us/dotnet/csharp/language-reference/keywords/where-generic-type-constraint
- https://learn.microsoft.com/en-us/dotnet/csharp/whats-new/csharp-13
- https://learn.microsoft.com/en-us/dotnet/csharp/whats-new/csharp-14
- https://learn.microsoft.com/en-us/dotnet/csharp/whats-new/csharp-version-history

Verified against .NET SDK 11.0.100 documentation (C# 15, .NET 11) on 2026-12-02.
