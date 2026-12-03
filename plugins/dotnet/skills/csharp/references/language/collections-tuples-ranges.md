# Collections, tuples and ranges

Object and collection initializers, collection expressions and `with(...)` arguments, dictionary initializers, tuples and deconstruction, indices and ranges.

Applies to: C# 3–15

## Contents

- [Object initializers](#object-initializers)
- [Collection initializers and dictionaries](#collection-initializers-and-dictionaries)
- [Collection expressions](#collection-expressions)
- [Collection builders](#collection-builders)
- [Collection expression arguments](#collection-expression-arguments)
- [Tuples](#tuples)
- [Deconstruction](#deconstruction)
- [Indices and ranges](#indices-and-ranges)
- [Pitfalls](#pitfalls)
- [Performance notes](#performance-notes)
- [Sources](#sources)

## Object initializers

`C# 3` Set accessible fields, properties and indexers right after construction.

```csharp
Customer customer = new("Ada") { Email = "ada@example.com", Tags = { "vip", "beta" } };
Matrix identity = new() { [0, 0] = 1.0, [1, 1] = 1.0, [2, 2] = 1.0 };
```

| Form | Meaning |
|---|---|
| `Order = new() { Id = 1 }` | creates a new instance and **replaces** the property value |
| `Order = { Id = 1 }` | initializes members of the **existing** instance (works with get-only properties) |
| `Items = { a, b }` | calls `Add` on the existing collection (get-only collection property) |
| `required` member | must be set in the initializer (CS9035 otherwise); see [members-and-properties.md](members-and-properties.md#required-members) |
| `init` accessor | settable in an initializer only |

- The initializer runs after the constructor, so constructor logic that reads a property sees the default value.
- `C# 13` `^` (from-the-end) is allowed in an initializer for single-dimension collections:

```csharp
public sealed class TimerRemaining
{
    public int[] Buffer { get; set; } = new int[10];
}

TimerRemaining countdown = new()
{
    Buffer =
    {
        [^1] = 0,
        [^2] = 1,
        [^3] = 2,
    },
};
```

- Initializer on a nested get-only property that is `null` throws `NullReferenceException` (and warns CS8670 when it may be null).
- Prefer positional constructors for required invariants; object initializers for optional configuration.

## Collection initializers and dictionaries

`C# 3` A type that implements `IEnumerable` and has an accessible `Add` method (instance or extension) accepts `{ }` element lists. Elements can call
multi-parameter `Add` overloads with an inner brace.

```csharp
List<int> digits = new() { 0, 1, 2 };
Dictionary<int, string> viaAdd = new() { { 19, "nineteen" }, { 23, "twenty-three" } };
Dictionary<int, string> viaIndexer = new() { [7] = "seven", [9] = "nine" };
```

| Syntax | Compiles to | On duplicate key |
|---|---|---|
| `{ { k, v } }` | `Add(k, v)` | throws `ArgumentException` |
| `{ [k] = v }` (index initializer, `C# 6`) | indexer `this[k] = v` | overwrites silently |

- Choose the indexer form when later entries intentionally override earlier ones; choose `Add` when a duplicate is a bug.
- A read-only collection property takes `Prop = { a, b }` (adds to the existing instance), not `Prop = new List<T> { ... }`.
- For new code prefer collection expressions (`[...]`) for lists, arrays, sets and spans; keep `{ }` for dictionaries and custom `Add` shapes.

## Collection expressions

`C# 12` `[a, b, ..other]` creates a collection; the **target type** decides what is built.

```csharp
int[] array = [1, 2, 3];
List<string> list = ["a", "b"];
Span<int> span = [1, 2, 3];                            // may be stack allocated
ReadOnlySpan<char> vowels = ['a', 'e', 'i'];
IReadOnlyList<int> readOnlyList = [1, 2, 3];
ImmutableArray<string> months = ["Jan", "Feb"];       // via CollectionBuilder
HashSet<int> set = [.. first, .. second, 99];          // spread elements
string[] merged = [.. head, "separator", .. tail];
int[] empty = [];
```

| Target | Notes |
|---|---|
| arrays, `Span<T>`, `ReadOnlySpan<T>` | direct; span storage can live on the stack |
| types with a collection initializer (`IEnumerable` + `Add`), e.g. `List<T>`, `HashSet<T>` | `Add` per element |
| types with `[CollectionBuilder]` | calls the `Create(ReadOnlySpan<T>)` method (for example `ImmutableArray<T>`) |
| `IEnumerable<T>`, `IReadOnlyCollection<T>`, `IReadOnlyList<T>` | compiler-chosen read-only implementation |
| `ICollection<T>`, `IList<T>` | a mutable `List<T>` |

- The spread element `..e` must be enumerable with `foreach`; each element must convert implicitly to the element type.
- A collection expression always builds a **complete in-memory collection**, even for an `IEnumerable<T>` target: it is not lazy and cannot express an infinite sequence.
- `[]` can become `Array.Empty<T>()` when the target is never mutated; mutate only through `List<T>` or arrays you asked for.
- Not allowed where a compile-time constant is required: `const` fields and **default parameter values**. Inline arrays use different initialization syntax.
- Declare the target type explicitly; this skill's style already prefers `List<int> x = [1, 2];` over `var`.
- Overload resolution when several collection types fit: better element conversion wins over better collection type; `Span`/`ReadOnlySpan`/`ref struct`
  targets beat non-ref-struct targets; non-interface targets beat interface targets. Add a cast to disambiguate.
- Spans created from a collection expression take their safe context from the elements; do not return a span built from locals.
- Prefer `[]` over `new List<T>()`, `Array.Empty<T>()` and `Enumerable.Empty<T>()` when the element type is known from the target.
- Pass `params` collections via [members-and-properties.md](members-and-properties.md#params-collections).

## Collection builders

`C# 12` A type opts in with `[CollectionBuilder(typeof(Builder), "Create")]`. The type must be a well-behaved collection (`Count`/`Length` matches the number of
enumerated elements; `AddRange(x)` equals adding each item).

```csharp
using System.Collections;
using System.Runtime.CompilerServices;

[CollectionBuilder(typeof(LineBufferBuilder), nameof(LineBufferBuilder.Create))]
public sealed class LineBuffer : IEnumerable<char>
{
    private readonly char[] _buffer;

    public LineBuffer(ReadOnlySpan<char> buffer)
    {
        _buffer = buffer.ToArray();
    }

    public int Count => _buffer.Length;

    public IEnumerator<char> GetEnumerator()
    {
        foreach (char c in _buffer)
        {
            yield return c;
        }
    }

    IEnumerator IEnumerable.GetEnumerator() => GetEnumerator();
}

public static class LineBufferBuilder
{
    public static LineBuffer Create(ReadOnlySpan<char> values) => new(values);
}

LineBuffer line = ['H', 'i', '!'];
```

- The builder method is `static`, accessible, returns the collection type, and takes the elements as its **last** parameter, `ReadOnlySpan<T>`
  (generic collections use a generic `Create<T>`).
- `C# 15 · SDK 11.0.100+ · net11.0` the method may take extra parameters **before** the span, filled from `with(...)` (next section).
- The element type comes from the `IEnumerable<T>` the type implements.

## Collection expression arguments

`C# 15 · SDK 11.0.100+ · net11.0` A leading `with(...)` element passes arguments to the collection's constructor or builder method.

```csharp
string[] values = ["one", "two", "three"];

List<string> names = [with(capacity: values.Length * 2), .. values];
HashSet<string> set = [with(StringComparer.OrdinalIgnoreCase), "Hello", "HELLO", "hello"];   // one element
IList<int> numbers = [with(capacity: 100), 1, 2, 3];                                            // List<int> with capacity

public class NamedValues(string name) : List<int>
{
    public string Name { get; } = name;
}

NamedValues readings = [with("temperature"), 18, 21, 24];                                       // constructor argument is required
```

| Rule | Detail |
|---|---|
| position | `with(...)` must be the **first** element |
| class or struct target (`IEnumerable` + `Add`) | arguments go to a constructor; overload resolution picks it |
| `[CollectionBuilder]` target | arguments are passed to `Create` **before** the `ReadOnlySpan<T>` parameter |
| `IEnumerable<T>`, `IReadOnlyCollection<T>`, `IReadOnlyList<T>` | `with()` only (no arguments) |
| `ICollection<T>`, `IList<T>` | `with()` or `with(int capacity)` (uses `List<T>`) |
| arrays, `Span<T>`, `ReadOnlySpan<T>` | not supported |
| argument type | cannot be `dynamic` |
| needed when | the type has no accessible parameterless constructor |

- The arguments do **not** influence whether a conversion exists, so they do not help overload resolution or generic inference of an enclosing call:
  `Print([with(StringComparer.OrdinalIgnoreCase), "a"])` with `List<string>` and `HashSet<string>` overloads is CS0121; `Use([with(10)])` with `List<T>` is CS0411.
  Assign to a typed variable first, or specify the type argument.
- Evaluation order is left to right (arguments, then elements). A spread's source expression is evaluated at its position, but enumeration may be delayed
  until after later elements: do not depend on side effects of enumeration.
- Use it for capacity and comparers; it replaces `new HashSet<string>(StringComparer.OrdinalIgnoreCase) { ... }` and `new List<T>(capacity)` followed by `AddRange`.
- On `net10.0` the default is C# 14 and `with(...)` does not compile; for a project that already forces C# 15 see [versions.md](versions.md#c-15-on-net100) first.
- Dictionary initializers still use `{ [k] = v }` or `{ { k, v } }`; `with(...)` applies to collection expressions only.

## Tuples

`C# 7` Value tuples (`System.ValueTuple`) are mutable structs with element names that exist only at compile time.

```csharp
(string Name, int Age) person = ("Ada", 36);
Console.WriteLine($"{person.Name} is {person.Age}");

(int Min, int Max) Range(IReadOnlyList<int> values) => (values.Min(), values.Max());

string name = "Bob";
int age = 40;
var inferred = (name, age);                // C# 7.1: element names inferred as name and age (var shown: inference is the point)
bool same = (1, "a") == (1, "a");          // C# 7.3: == and != compare element-wise
```

- Tuple element names are erased: at run time the type is `ValueTuple<string, int>`, and names are carried only by attributes for the compiler.
  Reflection, serialization and `ToString()` show `Item1`/`Item2` or `(Ada, 36)`.
- Assigning tuples with different element names compiles (names are ignored) but warns when explicit names conflict (CS8123).
- Tuples are the right shape for private helpers and short-lived return pairs, `GroupBy`/`Select` projections, and multi-key dictionary keys
  (`Dictionary<(string Tenant, int Id), Order>`; value equality and hashing are structural).
- Prefer a `record` or `record struct` for a public API, a persisted shape, or more than three elements: names then exist at run time and the type can evolve.
- Tuples are mutable value types: assignment copies, so changing a copy never changes the original.
- `System.Tuple<...>` (reference type, `Item1`...) is the legacy form; avoid it in new code.
- Use `LINQ` projection to a named record when results flow across layers.

## Deconstruction

`C# 7` Split a tuple or a type with a `Deconstruct` method into variables.

```csharp
(string name, int age) = person;                // declare both
(int min, int max) = Range(values);             // deconstruct a returned tuple
(string first, _) = person;                     // discard: _ ignores a value
(min, max) = (max, min);                        // swap into existing variables
string existingName;
(existingName, int newAge) = person;            // C# 10: mix existing variable and new declaration

foreach ((string key, int count) in counts)     // KeyValuePair<,> has Deconstruct (.NET Core 2.0 and later)
{
    Console.WriteLine($"{key}: {count}");
}

public readonly record struct Point(int X, int Y);   // positional records generate Deconstruct
(int x, int y) = new Point(3, 4);

public static class SizeExtensions
{
    public static void Deconstruct(this Size size, out int width, out int height)   // extension Deconstruct is allowed
    {
        width = size.Width;
        height = size.Height;
    }
}
```

- The `Deconstruct` method is an instance or extension method with `out` parameters, one per element; overloads with different arity are allowed.
- Positional `record`/`record struct` types produce `Deconstruct`; deconstruct them freely, and use positional patterns for matching
  ([pattern-matching.md](pattern-matching.md#positional-and-tuple-patterns)).
- Mixed declaration and assignment in one deconstruction requires C# 10.
- The left side evaluates operands left to right before assigning, so `(a, b) = (b, a)` swaps correctly.

## Indices and ranges

`C# 8` `System.Index` (`^n` counts from the end) and `System.Range` (`start..end`, end exclusive). Needs `netcoreapp3.0`/`netstandard2.1` or later types.

```csharp
int[] numbers = [0, 1, 2, 3, 4, 5, 6, 7, 8, 9];
int last = numbers[^1];                 // 9
int[] middle = numbers[2..5];           // [2, 3, 4]
int[] tail = numbers[^3..];             // [7, 8, 9]
int[] all = numbers[..];                // copy
Index lastIndex = ^1;
Range firstThree = ..3;
string word = "hello"[1..^1];           // "ell"
ReadOnlySpan<int> view = numbers.AsSpan(2..5);   // slice without copying
int offset = lastIndex.GetOffset(numbers.Length);
```

| Expression | Meaning |
|---|---|
| `^0` | one past the last element (the length); reading it throws |
| `^1` | last element |
| `a..b` | from `a` up to but not including `b` |
| `..b`, `a..`, `..` | open start, open end, whole sequence |
| `Index.FromEnd(n)`, `Index.Start`, `Index.End` | named forms |

- Array and `string` ranges **copy** the elements (`RuntimeHelpers.GetSubArray`, `Substring`); `Span<T>`/`ReadOnlySpan<T>` ranges slice **without copying**.
  Slice spans when a copy matters: `text.AsSpan()[1..^1]`.
- Bounds are checked: an invalid array index throws `IndexOutOfRangeException`; an invalid range throws `ArgumentOutOfRangeException`.
- Multidimensional arrays do not support ranges.
- Index and range work in list patterns: `[var first, .., var last]` ([pattern-matching.md](pattern-matching.md#list-and-slice-patterns)).

### Custom type support

A type is **implicitly** index- and range-capable without declaring `Index` or `Range` parameters when it follows the pattern:

| Capability | Requirement |
|---|---|
| `x[^n]` | accessible `Count` or `Length` and an accessible `int` indexer |
| `x[a..b]` | accessible `Count` or `Length` and an accessible `Slice(int start, int length)` |

```csharp
public sealed class Ring
{
    private readonly int[] _items = [10, 20, 30, 40];

    public int Count => _items.Length;

    public int this[int i] => _items[i];

    public Ring Slice(int start, int length) => new(_items.AsSpan(start, length).ToArray());   // enables ring[1..3]

    private Ring(int[] items)
    {
        _items = items;
    }

    public Ring()
    {
    }
}

Ring ring = new();
int lastItem = ring[^1];     // compiler rewrites to ring[ring.Count - 1]
Ring part = ring[1..3];
```

- Declare `this[Index]` or `this[Range]` explicitly to take over the behavior (for example to forbid `^0`); the explicit indexer wins over the pattern.
- `List<T>` and `string` support the patterns; `IEnumerable<T>` has no indexer, so `source.ElementAt(^1)` (`Enumerable.ElementAt(Index)`) is the LINQ form.

## Pitfalls

- `new[] { 1, 2 }` and `new List<int> { 1, 2 }` still work; in new code prefer collection expressions, except where `{ }` carries `Add` semantics.
- `IEnumerable<int> items = [..]` gives a materialized collection, not a deferred query: expensive spreads run immediately.
- A collection expression assigned to `ReadOnlySpan<T>` or `Span<T>` can use stack storage; never return it or store it in a field.
- Mutating a list that was produced from `[]` of an interface target type is not guaranteed to be supported: declare `List<T>` when you need to mutate.
- A tuple used as a dictionary key is mutable: do not mutate a variable after using it as a key.
- A range on an array copies; a range inside a hot loop allocates each time.
- `with(...)` is C# 15 only and cannot configure arrays or spans; the Base Class Library collections still need constructor calls on older language versions.

## Performance notes

- Target a span (`Span<T>`, `ReadOnlySpan<T>`) for short-lived data: the storage might be stack allocated, which avoids a heap allocation.
- Pre-size lists when the count is known: `[with(capacity: n), .. source]` (C# 15) or `new List<T>(n)`; it avoids repeated growth and copying.
- Prefer `[]` for an empty read-only result: the compiler can reuse a cached empty instance instead of allocating.
- Value tuples are structs and do not allocate, but large tuples are copied on every pass: use a `readonly record struct` or `in` for more than a few fields.
- Hot paths: slice spans (`text.AsSpan()[1..^1]`) rather than array or string ranges, and avoid collection expressions inside inner loops that build a new collection per iteration.

## Sources

- https://learn.microsoft.com/en-us/dotnet/csharp/language-reference/operators/collection-expressions
- https://learn.microsoft.com/en-us/dotnet/csharp/programming-guide/classes-and-structs/object-and-collection-initializers
- https://learn.microsoft.com/en-us/dotnet/csharp/whats-new/csharp-15
- https://learn.microsoft.com/en-us/dotnet/csharp/whats-new/csharp-13
- https://learn.microsoft.com/en-us/dotnet/csharp/language-reference/builtin-types/value-tuples
- https://learn.microsoft.com/en-us/dotnet/csharp/language-reference/operators/member-access-operators
- https://learn.microsoft.com/en-us/dotnet/csharp/whats-new/csharp-version-history

Verified against .NET SDK 11.0.100 documentation (C# 15, .NET 11) on 2026-12-02.
