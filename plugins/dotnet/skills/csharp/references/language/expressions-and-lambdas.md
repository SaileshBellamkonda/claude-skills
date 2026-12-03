# Expressions and lambdas

Lambdas, method groups, closures, target-typed `new` and conditional, `with`, `nameof`, throw expressions, `default`, the conditional operator, expression trees.

Applies to: C# 2–15

## Contents

- [Lambda forms](#lambda-forms)
- [Parameters](#parameters)
- [Static lambdas and closures](#static-lambdas-and-closures)
- [Natural type, return type and attributes](#natural-type-return-type-and-attributes)
- [Method groups](#method-groups)
- [Async lambdas](#async-lambdas)
- [Target-typed new and conditional](#target-typed-new-and-conditional)
- [with expressions](#with-expressions)
- [nameof](#nameof)
- [Throw expressions](#throw-expressions)
- [default literal](#default-literal)
- [Conditional operator](#conditional-operator)
- [switch expressions](#switch-expressions)
- [Anonymous types and var](#anonymous-types-and-var)
- [Expression trees](#expression-trees)
- [Performance notes](#performance-notes)
- [Sources](#sources)

## Lambda forms

`C# 3` A lambda is an anonymous function converted to a delegate or an expression tree. `C# 2` anonymous methods (`delegate (int x) { return x; }`) are
superseded; use lambdas.

| Form | Example |
|---|---|
| expression lambda | `x => x * x`, `(a, b) => a + b`, `() => Console.WriteLine()` |
| statement lambda | `name => { string greeting = $"Hi {name}"; Console.WriteLine(greeting); }` |

```csharp
Func<int, int> square = x => x * x;
Action<string> greet = name =>
{
    string greeting = $"Hello {name}!";
    Console.WriteLine(greeting);
};
```

- Single parameter: parentheses optional. Zero or several: required.
- Keep statement lambdas short (2 to 3 statements); extract a named method or local function beyond that.
- A `return` inside a lambda returns from the lambda only. `goto`, `break` and `continue` cannot cross the lambda boundary.
- `Func<...>` for results, `Action<...>` for none, `Predicate<T>` and `Comparison<T>` in older APIs; define a named delegate only when it adds meaning or
  needs `ref`/`out`/default parameters.
- Local functions (see [members-and-properties.md](members-and-properties.md#local-functions)) beat lambdas for named, recursive, generic or iterator logic.

## Parameters

| Feature | Syntax | Since |
|---|---|---|
| inferred or explicit types | `(x, y) => ...` / `(int x, int y) => ...`; all inferred or all explicit (CS0748 otherwise) | 3 |
| shadowing enclosing locals | a lambda parameter may reuse an outer name | 8 |
| discards | `(_, _) => 42`; one lone `_` is still the parameter name | 9 |
| default values | `(int source, int increment = 1) => source + increment` | 12 |
| `params` array | `(params int[] values) => values.Sum()` | 12 |
| `params` collection | `(params IEnumerable<int> values) => ...` | 13 |
| modifiers without types | `(text, out result) => int.TryParse(text, out result)` | 14 |

```csharp
delegate bool TryParse<T>(string text, out T result);

TryParse<int> parse = (text, out result) => int.TryParse(text, out result);            // C# 14: no types needed
Func<int, int, int> constant = (_, _) => 42;                                           // discards
var incrementBy = (int source, int increment = 1) => source + increment;               // C# 12; var infers a synthesized delegate
int sum = incrementBy(5);
```

- Modifiers `ref`, `in`, `out`, `ref readonly`, `scoped` can omit the type (C# 14). `params` still needs an explicitly typed parameter list.
- Before C# 14, any modifier forced explicit types on every parameter.
- A lambda with default values or `params` has **no** `Func<>` or `Action<>` natural type; use `var` (compiler synthesizes a delegate) or a named delegate type.
- Use `_` for unused parameters (event handlers: `(_, _) => Refresh()`).

## Static lambdas and closures

A lambda that uses an outer local, parameter or `this` captures it in a compiler-generated closure object (heap allocation). The closure keeps
captured variables alive as long as the delegate is reachable.

```csharp
int offset = 10;
Func<int, int> capturing = x => x + offset;        // allocates a closure
Func<int, int> noCapture = static x => x * 2;      // C# 9: cannot capture; may reference static members and constants
```

| Rule | Detail |
|---|---|
| capture is by variable, not by value | later changes to `offset` are seen by the lambda |
| `static` lambda | compile error when it touches locals, parameters or `this`; also `static delegate { }` |
| cannot capture | `ref`, `in`, `out` parameters, `ref struct` locals (`Span<T>`) |
| `foreach` variable | a **fresh** variable per iteration (since C# 5): capturing it is safe |
| `for` variable | one variable for the whole loop: capturing `i` sees the final value; copy it into a local inside the loop |
| lifetime | the delegate keeps captured objects (including `this`) alive; subscribe and unsubscribe event handlers symmetrically |

```csharp
List<Action> actions = [];
for (int i = 0; i < 3; i++)
{
    int copy = i;                       // required: otherwise every action prints 3
    actions.Add(() => Console.WriteLine(copy));
}
```

- Prefer `static` on lambdas in hot paths and library code so a stray capture becomes a compile error.
- Avoid capturing in tight loops or per-request paths: pass state through an argument (`Task.Factory.StartNew(static state => ..., arg)`, or an API overload that
  takes a `TState` such as `ConcurrentDictionary.GetOrAdd(key, static (k, arg) => ..., arg)`).
- Lambdas created in the same scope share one closure instance: one long-lived lambda can keep every variable captured by any sibling lambda alive.
- Capturing `this` implicitly (a lambda using an instance field) is the most common leak with long-lived delegates and events.

## Natural type, return type and attributes

`C# 10` A lambda or single-overload method group can have a **natural type**, so `var` works.

```csharp
var parse = (string s) => int.Parse(s);                  // Func<string, int>
object boxed = (string s) => int.Parse(s);               // Delegate stored in object
Delegate d = (string s) => int.Parse(s);

var choose = object (bool b) => b ? 1 : "two";           // explicit return type; parameters must be parenthesized
var ok = [DebuggerStepThrough] (string? s) => s is not null; // attributes need parentheses
var inc = [return: NotNullIfNotNull(nameof(s))] (int? s) => s;
var bad = s => int.Parse(s);                             // error: no parameter type to infer
```

- `var` with a lambda needs explicit parameter types; otherwise declare the delegate type. The samples above use `var` only because natural typing is the feature shown.
- Natural type chooses `Func` or `Action` when one fits; with `ref` parameters the compiler synthesizes a delegate type.
- Explicit return type is for cases where inference fails (ternary with different types); the parameter list must be parenthesized.
- Attributes on lambdas are visible to analyzers and reflection but do **not** change invocation: `[Conditional]` cannot be applied to a lambda.
- Assigning a lambda to `Expression` or `LambdaExpression` gives `Expression<TDelegate>` with the natural delegate type.

## Method groups

A method group is a method name without arguments. It converts to any compatible delegate.

```csharp
List<string> numbers = ["1", "2", "3"];
IEnumerable<int> parsed = numbers.Select(int.Parse);     // method group conversion; no lambda allocation of a wrapper lambda
Func<int> read = Console.Read;                           // C# 10: one overload, natural type Func<int>
// var write = Console.Write;                            // error: many overloads, no natural type
```

- `C# 11` conversion of a method group to a delegate is cached when possible (fewer allocations for static methods).
- `C# 13` natural type determination prunes inapplicable candidates (wrong generic arity, unmet constraints) scope by scope instead of building the full set,
  so more method groups now have a natural type.
- Prefer a method group over `x => M(x)` when it is just forwarding and the overload is unambiguous; prefer the lambda when it clarifies or when overloads
  cause ambiguity.
- Extension methods and instance methods can both form method groups (`instance.Method` binds the receiver).
- A method group with a default parameter or `params` converts to a lambda-like delegate that keeps the same default (C# 12).

## Async lambdas

```csharp
Func<Task> run = async () =>
{
    await Task.Delay(100);
};

button.Click += async (_, _) => await RefreshAsync();     // event handler: async void is acceptable only here
```

- `async` goes before the parameter list. The delegate type decides the return: `Func<Task>`, `Func<CancellationToken, Task>`, `Func<Task<int>>`.
- **Pitfall**: an async lambda passed where `Action` is expected compiles as `async void`; exceptions crash the process and completion is unobservable.
  Declare the parameter as `Func<Task>` (for example `Task.Run(async () => ...)` binds to `Func<Task>`, but `List<T>.ForEach(async x => ...)` binds to `Action<T>`).
- Rules for cancellation and `ConfigureAwait`: [async-and-iterators.md](async-and-iterators.md).

## Target-typed new and conditional

`C# 9` The target type supplies the type to `new()` and to a conditional with no natural type.

```csharp
Dictionary<string, List<int>> map = new();
List<Order> orders = new() { Capacity = 16 };
Customer customer = new("Ada") { Email = "ada@example.com" };
ConfigureOptions(new() { Timeout = TimeSpan.FromSeconds(5) });   // works when overload resolution has one candidate

int? maybe = condition ? 1 : null;                               // target type int? makes this legal
IEnumerable<int> source = flag ? [1, 2, 3] : [];                 // collection expressions in both branches (C# 12)
```

- Prefer `Type x = new();` over `var x = new Type();` (this skill prefers explicit types).
- Not allowed with `var`, `dynamic`, anonymous types, or when the target type is an interface/abstract type; `new()` needs an accessible constructor.
- A target-typed `new` in an argument position with several overloads is ambiguous; name the type there.
- Fields and properties: `private readonly List<string> _items = new();` or `= [];` (collection expression, preferred for collections).

## with expressions

`C# 9` (records), `C# 10` (structs and anonymous types) Non-destructive mutation: copy, then assign the listed `init` or settable members.

```csharp
public sealed record Point(int X, int Y);

Point origin = new(0, 0);
Point moved = origin with { X = 3 };       // origin unchanged; X = 3, Y = 0

public readonly struct Money
{
    public decimal Amount { get; init; }

    public string Currency { get; init; }
}

Money price = new() { Amount = 10m, Currency = "EUR" };
Money discounted = price with { Amount = 8m };   // C# 10: any struct
```

- Works on records, `record struct`, any struct, and anonymous types; **not** on a plain class.
- It is a shallow copy: reference-typed members are shared with the original (a `List<T>` property is the same list in both).
- For records, the copy goes through a compiler-generated clone and the object initializer part sets members; `init` members are legal there.
- Members must be accessible and settable (`set` or `init`).
- Details of records, `init` and equality: [types-and-records.md](types-and-records.md).

## nameof

`C# 6` `nameof(x)` is a compile-time string of the simple name; rename-safe.

```csharp
ArgumentNullException.ThrowIfNull(order);                              // preferred: uses CallerArgumentExpression
throw new ArgumentOutOfRangeException(nameof(count), count, "Must be positive.");
[return: NotNullIfNotNull(nameof(path))]
public static string? Normalize(string? path) => path;                  // C# 11: parameter names usable in attributes on the method and its parameters
```

- Operand forms: a type, member, local, parameter, namespace, or `instance.Member`. The result is the last identifier (`nameof(System.Collections.Generic)` is `Generic`).
- `C# 11` Parameter and type-parameter names are in scope inside attributes on the method, its parameters and its type parameters (`[CallerArgumentExpression(nameof(value))]`).
- `C# 14` `nameof(List<>)` accepts an unbound generic type; see [generics.md](generics.md#nameof-on-unbound-generic-types).
- Use `nameof` for property-change notifications, log scopes and attribute arguments instead of string literals; `[CallerMemberName]` is the alternative inside a member.

## Throw expressions

`C# 7` `throw` is allowed as an expression in `??`, `?:` and expression-bodied members and lambdas.

```csharp
public Order(string id) => Id = id ?? throw new ArgumentNullException(nameof(id));

string first = args.Length >= 1 ? args[0] : throw new ArgumentException("Supply at least one argument.");

Func<int, int> failing = _ => throw new NotSupportedException();
public DateTime ToDateTime(IFormatProvider? provider) => throw new InvalidCastException("Not supported.");
```

- Allowed only as the second or third operand of `?:`, the right operand of `??`, an expression body, or a lambda body.
- Prefer the guard helpers (`ArgumentNullException.ThrowIfNull`) for parameter validation on .NET 6 and later; throw expressions fit assignments and lookups.
- A throw expression has no type; the conditional takes the type of the other branch.

## default literal

`C# 7.1` `default` infers its type from the target; `default(T)` remains for places with no target type.

```csharp
int count = default;                                   // 0
string? text = default;                                // null
CancellationToken cancellationToken = default;         // parameter default
List<int>? list = condition ? new() : default;
Task<Order?> none = Task.FromResult<Order?>(default);
```

- Use `default` for optional struct parameters (`CancellationToken cancellationToken = default`), `default(T)` returns in generic code, and clearing struct fields.
- Prefer `null` for reference types and `0`/`false` for primitives when the intent is that value; use `default` when the type is a generic `T` or a struct.
- On an unconstrained `T`, `default` is maybe-null; see [nullability.md](nullability.md#generics-and-t).

## Conditional operator

`a ? b : c` evaluates one branch. `C# 9` target-typed: with no natural type, the target type decides. `C# 7.2` `ref` conditionals return a reference.

```csharp
string label = count == 1 ? "item" : "items";
ref int target = ref (useLeft ? ref left : ref right);   // both branches must be ref
double ratio = flag ? 1 : 2.5;                           // natural type double
```

- Nested conditionals in one line hurt readability: use a `switch` expression or `if`/`else` beyond one level.
- Inside an interpolation hole a conditional needs parentheses, because `:` starts a format string: `$"{(age == 1 ? "year" : "years")}"`.
- A branch of `null` and a value type needs a nullable target: `int? x = flag ? 1 : null;` (C# 9).

## switch expressions

`C# 8` A `switch` expression is an expression with pattern arms; it replaces long conditional chains and returns a value. Full pattern syntax, exhaustiveness
and ordering rules live in [pattern-matching.md](pattern-matching.md#switch-statements-and-expressions).

```csharp
string kind = value switch
{
    < 0 => "negative",
    0 => "zero",
    _ => "positive",
};
```

## Anonymous types and var

`C# 3` An anonymous type is an immutable, compiler-named class created with `new { ... }`; only `var` can name it.

```csharp
var pet = new { Name = "Fluffy", Age = 10 };                 // read-only properties, value equality, readable ToString
var summary = orders.Select(o => new { o.Id, o.Total });     // projection; member names inferred from the expression
```

- Two anonymous types with the same member names, types and order are the same type; `with` works on them (C# 10).
- They cannot appear in a public signature: return a `record`, a named tuple or a DTO instead.
- `var` is compile-time inference, not `dynamic`. This style prefers explicit types, so `var` remains only for anonymous types and natural-typed lambdas.

## Expression trees

`C# 3` Assigning a lambda to `Expression<TDelegate>` produces a data structure the provider can translate (LINQ providers such as EF Core).

```csharp
Expression<Func<Order, bool>> expensive = order => order.Total > 100m;
IQueryable<Order> query = dbContext.Orders.Where(expensive);          // provider translates to SQL
Func<Order, bool> compiled = expensive.Compile();                      // runs in memory
```

- Only **expression** lambdas convert to trees; a statement lambda cannot (CS0834).
- Trees reject many modern constructs: null-conditional operators (CS8072), `async`, `dynamic`, assignments, and optional-argument calls; keep tree lambdas simple.
- A provider can only translate methods it knows; calls to arbitrary methods fail at run time.
- `Compile()` and tree rewriting need dynamic code generation; they are not Native AOT friendly. Prefer source generators or plain delegates when AOT matters.
- Prefer `Func<>` (delegate) parameters for in-memory APIs and `Expression<Func<>>` only for providers that need the tree.

## Performance notes

- A lambda that captures state allocates a closure and a delegate per creation; a non-capturing (`static`) lambda can be cached by the compiler. Hoist capturing lambdas out of loops or pass state as an argument.
- Delegate invocation is an indirect call and blocks inlining: in inner loops prefer a plain loop, a local function, or a generic method with a struct `TStruct : IFunc` constraint over a `Func<>` call per element.
- LINQ lambdas allocate enumerators and closures; use them for clarity, and use loops on measured hot paths (see `runtime/collections-and-linq.md`).
- Build an expression tree once and cache the compiled delegate: `Compile()` is expensive and must not run per call.
- `switch` expressions compile to jump tables or decision trees and are not slower than `if` chains.

## Sources

- https://learn.microsoft.com/en-us/dotnet/csharp/language-reference/operators/lambda-expressions
- https://learn.microsoft.com/en-us/dotnet/csharp/whats-new/csharp-14
- https://learn.microsoft.com/en-us/dotnet/csharp/whats-new/csharp-13
- https://learn.microsoft.com/en-us/dotnet/csharp/whats-new/csharp-version-history
- https://learn.microsoft.com/en-us/dotnet/csharp/language-reference/statements/exception-handling-statements
- https://learn.microsoft.com/en-us/dotnet/csharp/language-reference/attributes/nullable-analysis

Verified against .NET SDK 11.0.100 documentation (C# 15, .NET 11) on 2026-12-02.
