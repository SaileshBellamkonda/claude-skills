# Operators and conversions

User-defined operators, checked and compound-assignment operators, shifts, conversions, equality, casts, type operators, precedence.

Applies to: C# 1–15

## Contents

- [Operator overloading rules](#operator-overloading-rules)
- [Checked user-defined operators](#checked-user-defined-operators)
- [Shifts](#shifts)
- [Compound assignment and instance increment](#compound-assignment-and-instance-increment)
- [Conversions](#conversions)
- [Casts, is and as](#casts-is-and-as)
- [dynamic](#dynamic)
- [typeof, sizeof and nameof](#typeof-sizeof-and-nameof)
- [Equality](#equality)
- [Precedence](#precedence)
- [Sources](#sources)

## Operator overloading rules

- Declare with `public static ... operator <op>(...)`; at least one parameter must be the containing type `T` or `T?`.
  Exceptions (C# 14): compound assignment operators and instance `++`/`--` are `public`, **not** `static`.
- Overload in pairs: `==` with `!=`, `<` with `>`, `<=` with `>=`; `true` with `false`.
- Overloadable: unary `+ - ! ~ ++ -- true false`, binary `+ - * / % & | ^ << >> >>>`, comparisons, and (C# 14) compound assignments.
- Not overloadable: `&&`, `||` (overload `&`, `|`, `true`, `false` instead), `a[i]` (write an indexer), `(T)x` (write a conversion
  operator), `??`, `?.`, `?:`, `=`, `..`, `^x`, `is`, `as`, `new`, `typeof`, `sizeof`, `nameof`, `with`, `switch`.
- Prefer implementing `IEquatable<T>`, `IComparable<T>` and the generic-math operator interfaces
  (`IAdditionOperators<TSelf, TOther, TResult>`, `IComparisonOperators<TSelf, TOther, TResult>`) so generic code works:
  [generics.md](generics.md).
- Overload only where the meaning is obvious (numbers, vectors, money, durations). Otherwise add a named method.

```csharp
public readonly struct Meters : IEquatable<Meters>, IComparable<Meters>
{
    public Meters(double value) => Value = value;

    public double Value { get; }

    public static Meters operator +(Meters left, Meters right) => new(left.Value + right.Value);
    public static Meters operator -(Meters value) => new(-value.Value);
    public static bool operator ==(Meters left, Meters right) => left.Equals(right);
    public static bool operator !=(Meters left, Meters right) => !left.Equals(right);
    public static bool operator <(Meters left, Meters right) => left.Value < right.Value;
    public static bool operator >(Meters left, Meters right) => left.Value > right.Value;

    public bool Equals(Meters other) => Value == other.Value;
    public override bool Equals(object? obj) => obj is Meters other && Equals(other);
    public override int GetHashCode() => Value.GetHashCode();
    public int CompareTo(Meters other) => Value.CompareTo(other.Value);
}
```

## Checked user-defined operators

`C# 11`. Provide an overflow-checking variant used inside `checked` contexts.

```csharp
public readonly struct Count8
{
    private readonly byte _value;

    public Count8(byte value) => _value = value;

    public static Count8 operator +(Count8 left, Count8 right)
        => new((byte)(left._value + right._value));                       // wraps in unchecked contexts

    public static Count8 operator checked +(Count8 left, Count8 right)
        => new(checked((byte)(left._value + right._value)));              // throws OverflowException
}

Count8 total = checked(new Count8(200) + new Count8(100));                // calls the checked operator
```

- Allowed for unary `-`, `++`, `--`, binary `+ - * /`, and explicit conversions (`explicit operator checked`).
- A `checked` operator requires the regular operator of the same shape; the compiler uses the regular one when no checked
  variant exists, including inside `checked` contexts.
- Checked contexts: `checked(expr)`, a `checked { }` block, or the `CheckForOverflowUnderflow` compiler option.

## Shifts

```csharp
int x = -8;
int arithmetic = x >> 1;     // -4: sign bit copied
int logical = x >>> 1;       // 2147483644: zeros shifted in (C# 11)
```

- `>>>` (unsigned right shift) and `>>>=` arrived in C# 11. For unsigned operand types it equals `>>`. Use it instead of casting through
  `uint` to get a logical shift on signed values.
- Relaxed shift (C# 11): the right operand of a **user-defined** `<<`, `>>` or `>>>` may be any type, no longer only `int`.
- Shift counts are masked by operand width (`1 << 33` equals `1 << 1` for `int`); shifts bind looser than `+`: `1 << 2 + 3` is `1 << 5`.

## Compound assignment and instance increment

`C# 14`. Before C# 14, defining `+` implicitly defined `+=` as `x = x + y`. Now a type can define in-place operators.

```csharp
public sealed class Histogram
{
    private readonly int[] _buckets = new int[10];
    private int _total;

    public static Histogram operator +(Histogram left, int value)         // binary: returns a modified copy
    {
        Histogram copy = new();
        left._buckets.CopyTo(copy._buckets, 0);
        copy._total = left._total;
        copy.Add(value);
        return copy;
    }

    public void operator +=(int value) => Add(value);                    // instance: mutates, no allocation
    public void operator ++() => _total++;                                // instance increment, no parameters

    private void Add(int value)
    {
        _buckets[Math.Clamp(value, 0, 9)]++;
        _total++;
    }
}
```

Rules:

| Operator | Declaration |
|---|---|
| `+= -= *= /= %= &= \|= ^= <<= >>= >>>=` | `public void operator +=(T right)`, not `static`, return `void`, exactly one parameter |
| `++`, `--` | static unary form, or `public void operator ++()` instance form with no parameters |

- For `x op= y` where `x` is a variable, instance operators win over static ones; otherwise the static operator is used.
- Postfix `x++` as a statement prefers the instance operator; when the value is used (`y = x++`) the instance form is ignored,
  because the old value cannot be captured. Prefix `++x` on a variable prefers the instance form.
- Use for large or reference types where a copy per operation is costly (matrices, accumulators, big numbers).
- **Pitfall**: in-place mutation of a reference type changes every alias (`b = a; a += 1;` also changes `b`). Keep value-like
  types immutable and let the compiler derive `+=` from `+`. Keep `+=` observably equal to `x = x + y`.
- Null-conditional compound assignment (`obj?.Count += 1`, C# 14) is a different feature: [nullability.md](nullability.md).

## Conversions

```csharp
public readonly struct Celsius
{
    public Celsius(double degrees) => Degrees = degrees;

    public double Degrees { get; }

    public static implicit operator double(Celsius value) => value.Degrees;      // lossless, cannot throw
    public static explicit operator Celsius(double degrees) => new(degrees);     // caller opts in
}
```

- `implicit` only when the conversion always succeeds, loses no information and does no surprising work; otherwise `explicit`.
- Either the source or the target must be the containing type; no user-defined conversions to or from a base class or an interface,
  or between a type and itself. They are `public static`.
- Overflow-checked explicit conversion: `public static explicit operator checked Celsius(double d)` (C# 11).
- A user-defined implicit conversion beats the C# 15 union conversion for the same type:
  [unions-and-closed-hierarchies.md](unions-and-closed-hierarchies.md).
- Built-in conversions: implicit numeric widening, explicit narrowing (silently wraps unless in a `checked` context), explicit enum to
  and from integers, lifted conversions over `T?`, boxing and unboxing, reference conversions.
- Unboxing needs the exact type: `(int)(object)5L` throws `InvalidCastException`.
- Patterns do not use user-defined conversions: [pattern-matching.md](pattern-matching.md).
- Prefer a named factory (`Celsius.FromKelvin(k)`) over a third conversion; too many conversions make overload resolution
  ambiguous.

## Casts, is and as

| Form | On failure | Use when |
|---|---|---|
| `(T)x` | throws `InvalidCastException` | failure is a bug |
| `x as T` | `null` (reference or nullable `T` only) | a null result is handled right away |
| `x is T t` | `false` | preferred: tests and binds in one step |
| `x is not T t` | `true` | guard clauses; `t` is definitely assigned afterwards |

```csharp
if (value is not Order order)
{
    return;
}

Console.WriteLine(order.Id);   // order is definitely assigned here
```

- `as` with a value type needs the nullable form (`x as int?`). Avoid `as` followed by a null check; use `is T t`.
- `is`, `as` and declaration patterns do not apply user-defined conversions.
- `x is null` never calls an overloaded `==`; use `is null`/`is not null` for null checks.
- Casts bind tighter than binary operators: `(int)x / y` casts first.

## dynamic

`C# 4`. `dynamic` converts implicitly to and from any type and defers member binding to run time.

- Use only for COM and DLR-based interop. Prefer generics, interfaces, `JsonElement` or source-generated code.
- It costs run-time binding, loses compile-time checking, and is not trim or Native AOT friendly.

## typeof, sizeof and nameof

- `typeof(T)` returns the compile-time type; `x.GetType()` the runtime type. Unbound forms: `typeof(List<>)`, `typeof(Dictionary<,>)`.
- `sizeof(int)` is a constant for built-in primitives. `sizeof` on other unmanaged types needs an `unsafe` context (relaxed only
  under the C# 15 memory-safety preview); prefer `Unsafe.SizeOf<T>()`. See [memory-ref-and-unsafe.md](memory-ref-and-unsafe.md).
- `nameof(expr)` yields a compile-time string: `ArgumentNullException.ThrowIfNull(value)` uses the caller expression automatically;
  use `nameof` in messages and attributes. C# 14: `nameof(List<>)` returns `"List"`. See [generics.md](generics.md) and
  [expressions-and-lambdas.md](expressions-and-lambdas.md).
- `??`, `??=` and `?.` belong to [nullability.md](nullability.md).

## Equality

| Type kind | `==` | `Equals` |
|---|---|---|
| class | reference equality unless overloaded | override with `IEquatable<T>` for value semantics |
| `string` | ordinal content comparison | `string.Equals(a, b, StringComparison.Ordinal)` |
| struct | undefined until you declare it | inherited reflection-based `ValueType.Equals`: slow |
| record, record struct | synthesized, value-based | synthesized |

```csharp
public sealed class ProductKey(string sku) : IEquatable<ProductKey>
{
    public string Sku { get; } = sku;

    public bool Equals(ProductKey? other) => other is not null && Sku == other.Sku;
    public override bool Equals(object? obj) => Equals(obj as ProductKey);
    public override int GetHashCode() => Sku.GetHashCode();

    public static bool operator ==(ProductKey? left, ProductKey? right) => left?.Equals(right) ?? right is null;
    public static bool operator !=(ProductKey? left, ProductKey? right) => !(left == right);
}
```

- Override `Equals(object)` and `GetHashCode` together; equal objects must hash equally. The compiler warns CS0659 (`Equals` without `GetHashCode`), CS0660 (`==`/`!=` without `Equals`) and CS0661 (`==`/`!=` without `GetHashCode`).
- Implement `IEquatable<T>` for structs and for classes used as dictionary keys; combine fields with `HashCode.Combine`.
- Never hash on mutable fields of objects stored in hash sets or used as keys.
- `NaN != NaN` for floating point: use `double.IsNaN`.
- `ReferenceEquals(a, b)` forces identity comparison.
- Compare strings with an explicit `StringComparison`; see the runtime text reference.

## Precedence

Highest to lowest:

| Level | Operators |
|---|---|
| Primary | `x.y`, `x?.y`, `f(x)`, `a[i]`, `x++`, `x--`, `x!`, `new`, `typeof`, `checked`, `default`, `nameof`, `sizeof`, `stackalloc` |
| Unary | `+x`, `-x`, `!x`, `~x`, `++x`, `--x`, `^x`, `(T)x`, `await`, `&x`, `*x` |
| Range | `x..y` |
| `switch`, `with` | `x switch { ... }`, `x with { ... }` |
| Multiplicative | `* / %` |
| Additive | `+ -` |
| Shift | `<< >> >>>` |
| Relational, type testing | `< > <= >= is as` |
| Equality | `== !=` |
| Logical | `&`, then `^`, then `\|` |
| Conditional | `&&`, then `\|\|` |
| Null-coalescing | `?? ??=` (right-associative) |
| Conditional | `?:` (right-associative) |
| Assignment, lambda | `= += -= ... =>` (right-associative) |

Pitfalls:

- `a ?? b + c` adds first; `a + b ?? c` coalesces `b`. Parenthesize mixed `??`.
- `!x is string` negates `x` first; write `x is not string`.
- `a & b == c` compares `b == c` first; parenthesize bitwise masks: `(a & b) == c`.
- Pattern combinators bind `not`, then `and`, then `or`: [pattern-matching.md](pattern-matching.md).
- The order in which patterns of equal precedence are evaluated is unspecified; no side effects in them.

## Sources

- https://learn.microsoft.com/en-us/dotnet/csharp/language-reference/operators/operator-overloading
- https://learn.microsoft.com/en-us/dotnet/csharp/whats-new/csharp-14
- https://learn.microsoft.com/en-us/dotnet/csharp/whats-new/csharp-version-history
- https://learn.microsoft.com/en-us/dotnet/csharp/language-reference/operators/patterns
- https://learn.microsoft.com/en-us/dotnet/csharp/language-reference/builtin-types/union

Verified against .NET SDK 11.0.100 documentation (C# 15, .NET 11) on 2026-12-02.
