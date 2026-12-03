# Extension members

Adding methods, properties, operators and indexers to types you do not own: classic extension methods, C# 14 extension blocks, C# 15 extension indexers.

Applies to: C# 3–15 (extension blocks C# 14, extension indexers C# 15)

## Contents

- [Choosing a form](#choosing-a-form)
- [Classic extension methods](#classic-extension-methods)
- [Extension blocks](#extension-blocks)
- [Generic receivers](#generic-receivers)
- [Name resolution and disambiguation](#name-resolution-and-disambiguation)
- [Extension indexers](#extension-indexers)
- [Migrating to extension blocks](#migrating-to-extension-blocks)
- [Naming and placement](#naming-and-placement)
- [Pitfalls](#pitfalls)
- [Sources](#sources)

## Choosing a form

| Need | Form | Version |
|---|---|---|
| a method that reads like an instance method | classic `this` method, or the same method inside an extension block | 3 / 14 |
| a property that reads like an instance property | extension block | 14 |
| a static member or operator that reads like a member of the type (`IEnumerable<int>.Identity`) | extension block with a receiver type only | 14 |
| an indexer | extension block with a named receiver | 15 |

- Below C# 14 (TFM below `net10.0` without an opt-in) only classic extension methods exist.
- Classic methods stay valid and are binary and source compatible with their block form. Do not mass-convert unless asked.
- New extension properties, static members and operators: use blocks.

## Classic extension methods

`C# 3`. A method in a **top-level, non-generic static class** whose first parameter has `this`.

```csharp
public static class StringExtensions
{
    public static bool IsBlank(this string? value) => string.IsNullOrWhiteSpace(value);

    public static string Truncate(this string value, int maxLength)
    {
        ArgumentNullException.ThrowIfNull(value);
        ArgumentOutOfRangeException.ThrowIfNegative(maxLength);

        return value.Length <= maxLength ? value : value[..maxLength];
    }
}

bool blank = name.IsBlank();
string shortName = name.Truncate(10);
```

- Resolved through the enclosing namespace and imported `using` directives; instance members of the type win over extensions.
- An extension call on a `null` receiver does not throw by itself: guard inside (`ThrowIfNull`) or annotate the receiver `string?`.
- Extensions see only public and internal members; they add no state and cannot be virtual.
- `ref` and `in` receivers (C# 7.2) avoid copies for structs; `ref` mutates the caller's variable (value types only).

```csharp
public struct Counter
{
    public int Value;
}

public static class CounterExtensions
{
    public static void Increment(this ref Counter counter) => counter.Value++;
}
```

- Extension methods named `GetEnumerator` (C# 9), `Deconstruct`, `Add`, `GetAwaiter` plug third-party types into `foreach`, deconstruction,
  collection initializers and `await`.
- Span types can be extension receivers (C# 14 implicit span conversions).

## Extension blocks

`C# 14 · SDK 10.0.100+ · net10.0`. An `extension` block names the receiver; members inside read as members of the receiver type.

```csharp
public static class NumericSequences
{
    extension(IEnumerable<int> sequence)
    {
        public IEnumerable<int> AddValue(int operand)
        {
            foreach (int item in sequence)
            {
                yield return item + operand;
            }
        }

        public int Median
        {
            get
            {
                List<int> sorted = sequence.OrderBy(n => n).ToList();
                int middle = sorted.Count / 2;

                return sorted.Count % 2 == 0 ? (sorted[middle - 1] + sorted[middle]) / 2 : sorted[middle];
            }
        }

        public static IEnumerable<int> operator +(IEnumerable<int> left, IEnumerable<int> right)
            => left.Concat(right);
    }

    extension(IEnumerable<int>)    // static members only: no receiver name
    {
        public static IEnumerable<int> Identity => Enumerable.Empty<int>();

        public static IEnumerable<int> Generate(int low, int count, int increment)
        {
            for (int i = 0; i < count; i++)
            {
                yield return low + (i * increment);
            }
        }
    }
}
```

```csharp
IEnumerable<int> numbers = Enumerable.Range(1, 10);
IEnumerable<int> shifted = numbers.AddValue(10);   // instance-style method
int median = numbers.Median;                       // instance-style property
IEnumerable<int> both = numbers + numbers;         // operator
IEnumerable<int> empty = IEnumerable<int>.Identity;        // static-style property
IEnumerable<int> generated = IEnumerable<int>.Generate(5, 10, 2);
```

Rules:

- Declare blocks only in top-level, non-generic `static class` declarations. Any number of blocks and members per class; each block has one receiver.
- Instance members (and indexers) need a **named** receiver parameter; a static-only block may omit the name.
- Members may be methods, properties, operators and (C# 15) indexers. The receiver type may be non-generic, open generic or closed generic.
- A block is **not a scope**: every member in the class needs a unique signature (the receiver is part of it), even across blocks.
- Extension properties have no storage; they run on every access. They cannot add fields.
- Both syntaxes compile to the same IL; callers cannot tell them apart.
- Extension properties and indexers cannot appear in expression trees (`Expression<Func<...>>`), so keep them out of query
  expressions translated by providers.
- XML docs: put `<summary>`, `<typeparam>` and a `<param>` for the receiver on the block; the compiler copies them to the members.

## Generic receivers

- Put a type parameter on `extension<T>(...)` when the receiver uses it.
- Put it on the member when it is distinct from the receiver's parameters.
- Never declare the same type parameter in both places.

```csharp
public static class SequenceExtensions
{
    extension<TSource>(IEnumerable<TSource> source)
    {
        public bool IsEmpty => !source.Any();

        public IEnumerable<TResult> MapTo<TResult>(Func<TSource, TResult> selector)   // TResult is member-level
            => source.Select(selector);

        public static IEnumerable<TSource> Identity => Enumerable.Empty<TSource>();
    }
}
```

The classic equivalent of `MapTo` is `MapTo<TSource, TResult>(this IEnumerable<TSource> source, Func<TSource, TResult> selector)`.

## Name resolution and disambiguation

- A member declared on the type always beats an extension member of the same shape. If the type later adds that member, existing
  calls silently bind to the new instance member.
- Extension members are found through the current namespace and imported `using` directives. Two equally good candidates are an error.
- Resolve with a narrower `using`, a rename, or, for methods, a call through the declaring static class with the receiver as the
  first argument: `NumericSequences.AddValue(numbers, 10)`. Both syntaxes produce the same static method.
- Prefer the member name that cannot collide: avoid names that BCL types may add (`Contains`, `Count`, `IsEmpty`) on BCL receivers.

## Extension indexers

`C# 15 · SDK 11.0.100+ · net11.0` (compiler-only: see [versions.md](versions.md) before using it on a lower TFM).

```csharp
public static class SequenceIndexer
{
    extension(IEnumerable<int> sequence)
    {
        public int this[int index] => sequence.ElementAt(index);
    }
}

int third = numbers[2];
```

- The block needs a named receiver. Extension indexers support `get`, `set`, expression-bodied and ref-returning accessors.
- Extension members can supply what implicit `Index` and `Range` support needs: a `Length` or `Count` property plus an integer
  indexer enables `^1`; a `Slice(int, int)` method enables ranges. The same members enable list patterns.

```csharp
extension(Readings readings)
{
    public int Count => readings.Values.Length;
    public int this[int index] => readings.Values[index];
    public Readings Slice(int start, int length) => new(readings.Values.AsSpan(start, length).ToArray());
}

// readings[^1], readings[1..3], readings is [10, .., 40]
```

Lookup order for `receiver[...]`; the first applicable form wins:

1. an indexer declared on the receiver type;
2. implicit index or range access using instance members;
3. an extension indexer;
4. implicit index or range access using extension members.

Restrictions: extension indexers are never used for `string` or array element access; they cannot appear in expression trees;
extension `Length`/`Count` do not take part in collection-expression spread optimizations.

## Migrating to extension blocks

Only when the project is on C# 14 or later and every target framework supports it. Keep names and signatures for compatibility.

1. Group classic methods of one receiver type (same nullability and `ref`/`in` shape) into one `extension(Receiver name)` block.
2. Remove `this` and the receiver parameter from each method; replace uses of that parameter with the block's receiver name.
3. Move receiver type parameters to `extension<T>(...)`; keep other type parameters on the method.
4. Move the receiver `<param>` and `<typeparam>` docs to the block.
5. Turn getter-like methods into properties only when changing the public API is acceptable (it is a source and binary change).
6. Recompile dependents; ask the user to run the tests.

Before:

```csharp
public static class StringExtensions
{
    public static string Truncate(this string value, int maxLength) => value.Length <= maxLength ? value : value[..maxLength];
}
```

After:

```csharp
public static class StringExtensions
{
    extension(string value)
    {
        public string Truncate(int maxLength) => value.Length <= maxLength ? value : value[..maxLength];
    }
}
```

## Naming and placement

- Class: `<ExtendedType>Extensions` (`StringExtensions`, `EnumerableExtensions`; `FooExtensions` for `IFoo`); feature sets
  `<Feature>Extensions`. File named after the class. One class per extended type; several blocks inside it.
- Namespace: the consumer's feature namespace, not `System` or another framework namespace.
- Keep helper members `internal`; keep the public surface small and unsurprising.

## Pitfalls

- Extending `object` or very common interfaces floods IntelliSense and invites collisions.
- Validate eagerly in iterator-style extensions with a local function: [members-and-properties.md](members-and-properties.md#local-functions).
- Extensions cannot reach private state and are not polymorphic: they bind to the compile-time receiver type.
- An extension on an interface runs for every implementer; do not assume a concrete type.
- Do not hide dependencies (static service lookups) behind extension methods.

## Sources

- https://learn.microsoft.com/en-us/dotnet/csharp/language-reference/keywords/extension
- https://learn.microsoft.com/en-us/dotnet/csharp/whats-new/csharp-14
- https://learn.microsoft.com/en-us/dotnet/csharp/whats-new/csharp-15
- https://learn.microsoft.com/en-us/dotnet/csharp/language-reference/operators/patterns

Verified against .NET SDK 11.0.100 documentation (C# 15, .NET 11) on 2026-12-02.
