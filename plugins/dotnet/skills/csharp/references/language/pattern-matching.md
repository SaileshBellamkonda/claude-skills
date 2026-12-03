# Pattern matching

Every pattern kind, `is`, switch statements and switch expressions, exhaustiveness, null idioms, ordering pitfalls, performance.

Applies to: C# 7–15

## Contents

- [Pattern catalog](#pattern-catalog)
- [Type, declaration and constant patterns](#type-declaration-and-constant-patterns)
- [Relational and logical patterns](#relational-and-logical-patterns)
- [Property patterns](#property-patterns)
- [Positional and tuple patterns](#positional-and-tuple-patterns)
- [var and discard patterns](#var-and-discard-patterns)
- [List and slice patterns](#list-and-slice-patterns)
- [Switch statements and expressions](#switch-statements-and-expressions)
- [Exhaustiveness and warnings](#exhaustiveness-and-warnings)
- [Null idioms](#null-idioms)
- [Ordering and precedence pitfalls](#ordering-and-precedence-pitfalls)
- [Performance notes](#performance-notes)
- [Sources](#sources)

## Pattern catalog

Patterns work in `is`, `switch` statements (`case`) and `switch` expressions (arms), and nest inside recursive patterns.

| Pattern | Example | Since |
|---|---|---|
| declaration | `shape is Circle c` | 7 |
| type | `Circle => ...` (no variable) | 9 |
| constant | `0`, `null`, `"GET"`, `Color.Red` | 7 |
| relational | `< 0`, `>= 18` | 9 |
| logical | `not null`, `>= 1 and <= 5`, `1 or 2` | 9 |
| parenthesized | `not (float or double)` | 9 |
| property | `{ Length: > 3 }` | 8 |
| extended property | `{ Start.Y: 0 }` | 10 |
| positional | `(0, 0)`, `Point(> 0, > 0)` | 8 |
| `var`, discard | `var x`, `_` | 7 / 8 |
| list, slice | `[1, .., 5]`, `[var first, ..]` | 11 |
| `Span<char>` vs constant string | `span is "abc"` | 11 |
| union, closed hierarchy | see [unions-and-closed-hierarchies.md](unions-and-closed-hierarchies.md) | 15 |

## Type, declaration and constant patterns

A declaration or type pattern matches when the value is **non-null** and its run-time type is the type, derives from it, implements it, is
convertible by boxing, unboxing or a nullable conversion, or is a `Nullable<T>` with a value. User-defined and implicit span conversions are not considered.

```csharp
if (value is string text)
{
    Console.WriteLine(text.Length);
}

if (value is not Order order)
{
    return;
}

decimal toll = vehicle switch
{
    Car => 2.00m,
    Truck => 7.50m,
    null => throw new ArgumentNullException(nameof(vehicle)),
    _ => throw new ArgumentException("Unknown vehicle", nameof(vehicle)),
};

int? maybe = 7;
if (maybe is int number)   // unwraps Nullable<int>
{
    Console.WriteLine(number);
}
```

- Use a type pattern (`Car`) when you do not need the variable; do not write `Car _`.
- Constants may be literals, `const` values, enum members, `null`, `true`/`false`. A `Span<char>` or `ReadOnlySpan<char>` input can match a constant string (C# 11).
- Constant patterns on strings are ordinal and case-sensitive.

```csharp
ReadOnlySpan<char> method = "GET";
bool isGet = method is "GET";
```

## Relational and logical patterns

```csharp
static string Classify(double measurement) => measurement switch
{
    < -40.0 => "Too low",
    >= -40.0 and < 0 => "Low",
    >= 0 and < 10.0 => "Acceptable",
    >= 10.0 and < 20.0 => "High",
    >= 20.0 => "Too high",
    double.NaN => "Unknown",
};

static string Season(int month) => month switch
{
    3 or 4 or 5 => "spring",
    >= 6 and < 9 => "summer",
    9 or 10 or 11 => "autumn",
    12 or 1 or 2 => "winter",
    _ => throw new ArgumentOutOfRangeException(nameof(month)),
};
```

- Relational operands must be constants of integer, floating-point, `char` or enum type. They never match `null` or a value that fails the conversion.
- `NaN` fails every relational comparison; handle `double.NaN` with its own constant arm (above).
- Combinator precedence: `not`, then `and`, then `or`. Add parentheses once a pattern mixes them.

```csharp
bool notLower = c is not (>= 'a' and <= 'z');   // correct: parentheses force `not` over the whole range
// c is not >= 'a' and <= 'z'  parses as  (not >= 'a') and <= 'z'  : wrong
```

## Property patterns

```csharp
static bool IsConferenceDay(DateTime date) => date is { Year: 2026, Month: 5, Day: 19 or 20 or 21 };

record Point(int X, int Y);
record Segment(Point Start, Point End);

static bool TouchesAxis(Segment s) => s is { Start.Y: 0 } or { End.Y: 0 };   // extended property pattern, C# 10

static string Trim5(object input) => input switch
{
    string { Length: >= 5 } s => s[..5],
    string s => s,
    _ => string.Empty,
};
```

- A property pattern requires a **non-null** value; every nested pattern must match.
- `{ }` matches any non-null value; `x is { } y` declares `y` as non-null. On a non-nullable struct it is always true.
- Prefer extended property patterns (`{ A.B: x }`) over nested braces (analyzer IDE0170).
- Fields and properties can both be matched; properties may run code, so keep them cheap.

## Positional and tuple patterns

```csharp
static string Quadrant(Point p) => p switch
{
    (0, 0) => "origin",
    (> 0, > 0) => "first",
    (< 0, > 0) => "second",
    _ => "other",
};

static decimal Discount(int groupSize, DayOfWeek day) => (groupSize, day) switch
{
    (<= 0, _) => throw new ArgumentException("Group size must be positive.", nameof(groupSize)),
    (_, DayOfWeek.Saturday or DayOfWeek.Sunday) => 0.0m,
    (>= 10, DayOfWeek.Monday) => 30.0m,
    (>= 5, _) => 12.0m,
    _ => 0.0m,
};
```

- A positional pattern calls `Deconstruct`; element order must match its parameter order. Positional records and tuples have it built in.
- Name elements when it helps: `(Sum: var sum, Count: > 0)`.
- Combine type, positional and property parts: `WeightedPoint (> 0, > 0) { Weight: > 0.0 } p`.
- Match several inputs at once with a tuple switch instead of nested `if`.

## var and discard patterns

- `var x` matches anything, **including `null`**, and binds the compile-time type. Use for temporaries in `when` guards or conditions.
- `_` matches anything including `null`, but is allowed only as a pattern in a **switch expression** arm. In `is` expressions and switch
  statements write `var _`.

```csharp
Point Transform(Point p) => p switch
{
    var (x, y) when x < y => new Point(-x, y),
    var (x, y) when x > y => new Point(x, -y),
    var (x, y) => new Point(x, y),
};
```

## List and slice patterns

`C# 11`. A list pattern needs a countable, indexable input (array, `string`, `Span<T>`, `List<T>`, any type with `Length`/`Count` and an `int` indexer).
`IEnumerable<T>` alone does not qualify. At most one slice `..` per list pattern; it matches zero or more elements and may hold a nested pattern.

```csharp
int[] numbers = [1, 2, 3];
bool exact = numbers is [1, 2, 3];
bool range = numbers is [0 or 1, <= 2, >= 3];

if (numbers is [var first, _, _])
{
    Console.WriteLine(first);
}

bool startsPositive = new[] { 1, 2, 3, 4, 5 } is [> 0, > 0, ..];
bool endsWithPair = new[] { 1, 2, 3, 4 } is [.., > 0, > 0];
bool framed = "aBBA" is ['a' or 'A', .. var inner, 'a' or 'A'];     // inner is "BB"
bool validLength = new[] { -1, 0, 0, 1 } is [< 0, .. { Length: 2 or 4 }, > 0];
```

- Capturing a slice of an array or string copies it; spans slice without copying.
- Extension `Count`/`Length` and indexers (C# 15) can make a type list-pattern capable: [extension-members.md](extension-members.md).
- A list pattern on a union uses the union's own members, not those of its contents: [unions-and-closed-hierarchies.md](unions-and-closed-hierarchies.md).

## Switch statements and expressions

```csharp
string Describe(object? item) => item switch                // expression: yields a value
{
    null => "nothing",
    int i when i < 0 => "negative",
    int i => $"int {i}",
    string { Length: 0 } => "empty",
    string s => s,
    _ => item.GetType().Name,
};

void Handle(Command command)                                // statement: runs actions
{
    switch (command)
    {
        case Start { Delay: > 0 } start:
            Schedule(start);
            break;
        case Start start:
            Run(start);
            break;
        case Stop:
        case Cancel:
            Halt();
            break;
        default:
            throw new InvalidOperationException();
    }
}
```

| | Switch expression | Switch statement |
|---|---|---|
| Purpose | compute a value | run statements |
| Syntax | `value switch { pattern [when cond] => expr, ... }` | `case pattern [when cond]:` sections |
| Fall-through | not applicable | forbidden: end each section with `break`, `return`, `throw`, `continue` or `goto case`; stacked labels share a body |
| No match | throws `SwitchExpressionException` | falls out of the `switch` |
| Catch-all | `_` | `default:` |

- Arm results unify to one type or a target type; `throw` expressions are allowed as arms.
- Use an expression for mappings and conversions; use a statement for side effects. Do not put side effects in `when` guards.
- Prefer a switch expression with a `return` over assigning a variable in every `case`.

## Exhaustiveness and warnings

| Diagnostic | Meaning | Fix |
|---|---|---|
| CS8509 | switch expression does not handle all possible values | add the missing arms, or `_` when the domain is open |
| CS8524 | an enum switch handles all named members but not other underlying values | add `_ => throw ...` for external input |
| CS8510 | an arm is unreachable: an earlier arm already covers it | reorder: specific before general |
| CS8120 | a `case` of a switch statement is already handled | reorder or remove |

- A run-time miss throws `SwitchExpressionException`; for `default` unions and nullable inputs, handle `null` explicitly.
- A nullable governing type needs a `null` arm to be exhaustive.
- Arms with a `when` guard do not count toward exhaustiveness: the guard may be false.
- Plain class hierarchies are never exhaustive; use `closed` (C# 15), unions, enums, or add `_`.
- Do not add `_ =>` to a switch over a closed hierarchy or union just to silence warnings: it hides every case added later.

## Null idioms

```csharp
if (input is null)
{
    return;
}

if (input is not null)
{
    Use(input);
}

if (GetName() is { } name)          // non-null and bound
{
    Console.WriteLine(name);
}

bool unset = text is null or "";    // constant patterns combined
```

- `is null` and `is not null` never invoke an overloaded `==`; prefer them to `== null`.
- Declaration, type, property and relational patterns never match `null`; `var` and `_` do.
- For nullable value types test with `n is int v`, `n is > 0` or `n is null`.

## Ordering and precedence pitfalls

- Arms and `case` labels run top to bottom: put specific patterns before general ones; the compiler reports CS8510/CS8120 only when an arm is entirely covered.
- `not` binds before `and`, `and` before `or`. Evaluation order among equal-precedence combinators is unspecified: patterns must have no side effects.
- Declaring a pattern variable inside a `not` or `or` pattern is an error (CS8780); split it into separate arms.
- Positional patterns depend on `Deconstruct` parameter order; reordering the parameters silently changes the match.
- `x is Type` is false for `null`; `x is not Type` is true for `null`.
- String constants are case-sensitive and ordinal; use `string.Equals(a, b, StringComparison.OrdinalIgnoreCase)` in a `when` guard when case must be ignored.
- `x is > 0 or < 10` is true for every non-NaN number; a range needs `and` (`x is > 0 and < 10`).

## Performance notes

- The compiler lowers patterns to decision trees: shared type tests, range checks and jump tables for dense integral or enum constants,
  hash-based dispatch for large string sets. A switch is not slower than an `if`/`else if` chain; choose for clarity.
- Type tests are cheapest against `sealed` types (single method-table comparison).
- Test and bind once: `is T t`, not `is T` followed by a cast.
- Patterns over `object` box and unbox value types; keep hot paths typed or generic with constraints.
- Property patterns call the properties; avoid patterns that invoke expensive getters in hot loops.
- Capturing slices of arrays or strings allocates; prefer spans on hot paths.
- Guards (`when`) disable some optimizations and exhaustiveness; use patterns first, guards for what patterns cannot express.

## Sources

- https://learn.microsoft.com/en-us/dotnet/csharp/language-reference/operators/patterns
- https://learn.microsoft.com/en-us/dotnet/csharp/language-reference/keywords/closed
- https://learn.microsoft.com/en-us/dotnet/csharp/language-reference/builtin-types/union
- https://learn.microsoft.com/en-us/dotnet/csharp/whats-new/csharp-version-history

Verified against .NET SDK 11.0.100 documentation (C# 15, .NET 11) on 2026-12-02.
