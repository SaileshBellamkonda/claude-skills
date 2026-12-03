# C# Language Preferences

Every `dotnet_style_*`, `csharp_style_*` and related code-style preference in the default editorconfig, grouped by
topic, with value, severity, rule ID and a short example.

Applies to: C# 12+ / .NET 8+ (editorconfig-based style). These are defaults; a project's own .editorconfig wins.

## Contents

- [Reading the tables](#reading-the-tables)
- [Explicit types instead of var](#explicit-types-instead-of-var)
- [Expression-bodied members](#expression-bodied-members)
- [Pattern matching and null checking](#pattern-matching-and-null-checking)
- [Code blocks and declarations](#code-blocks-and-declarations)
- [Expression-level preferences](#expression-level-preferences)
- [Collection expressions and initializers](#collection-expressions-and-initializers)
- [Modifiers](#modifiers)
- [this, predefined types and parentheses](#this-predefined-types-and-parentheses)
- [Fields, parameters and suppressions](#fields-parameters-and-suppressions)
- [Primary constructors](#primary-constructors)
- [using statements, locks and discards](#using-statements-locks-and-discards)
- [IDE-only options](#ide-only-options)
- [Minimum language version per feature](#minimum-language-version-per-feature)
- [Sources](#sources)

## Reading the tables

- **Value** is what the editorconfig sets; **Severity** is the suffix after the colon. `unset` means no suffix, so
  the rule keeps its default severity (usually hidden: IDE hint and cleanup only, no build message).
- Nothing here fails a build as shipped: every severity is `suggestion` or `unset`. See
  [formatting.md](formatting.md#enforcement). Gate every feature on the project's effective C# version (last table).

## Explicit types instead of var

All three `var` options are `false`: declare the type everywhere, even when it is obvious.

| Key | Value | Severity | Rule |
|---|---|---|---|
| `csharp_style_var_for_built_in_types` | `false` | suggestion | IDE0008 |
| `csharp_style_var_when_type_is_apparent` | `false` | suggestion | IDE0008 |
| `csharp_style_var_elsewhere` | `false` | suggestion | IDE0008 |
| `csharp_style_implicit_object_creation_when_type_is_apparent` | `true` | unset | IDE0090 |

```csharp
// Correct
int count = items.Count;
OrderService service = new(repository, logger);
Dictionary<string, int> totals = [];
foreach (OrderLine line in order.Lines)
{
    total += line.Quantity;
}

var count = items.Count;                        // incorrect: var is disabled
```

Target-typed `new()` and `[]` are the one allowed inference, because the type is written on the left. Use `var`
only where the type cannot be named (anonymous types).

## Expression-bodied members

| Key | Value | Severity | Rule |
|---|---|---|---|
| `csharp_style_expression_bodied_methods` | `true` | suggestion | IDE0022 |
| `csharp_style_expression_bodied_properties` | `true` | suggestion | IDE0025 |
| `csharp_style_expression_bodied_accessors` | `true` | suggestion | IDE0027 |
| `csharp_style_expression_bodied_indexers` | `true` | suggestion | IDE0026 |
| `csharp_style_expression_bodied_lambdas` | `true` | suggestion | IDE0053 |
| `csharp_style_expression_bodied_local_functions` | `true` | suggestion | IDE0061 |
| `csharp_style_expression_bodied_constructors` | `false` | unset | IDE0021 |
| `csharp_style_expression_bodied_operators` | `false` | unset | IDE0023, IDE0024 |

Use `=>` for a single-expression body. Constructors and operators keep block bodies. Use a block body when a method
needs several statements, a guard clause or a `try`.

```csharp
public string FullName => $"{FirstName} {LastName}";
public bool IsEmpty() => Count == 0;
```

## Pattern matching and null checking

| Key | Value | Severity | Rule |
|---|---|---|---|
| `csharp_style_prefer_pattern_matching` | `true` | suggestion | IDE0078 |
| `csharp_style_pattern_matching_over_as_with_null_check` | `true` | unset | IDE0019, IDE0260 |
| `csharp_style_pattern_matching_over_is_with_cast_check` | `true` | unset | IDE0020, IDE0038 |
| `csharp_style_prefer_switch_expression` | `true` | unset | IDE0066 |
| `csharp_style_prefer_extended_property_pattern` | `true` | unset | IDE0170 |
| `csharp_style_prefer_not_pattern` | `true` | unset | IDE0083 |
| `csharp_style_prefer_null_check_over_type_check` | `true` | unset | IDE0150 |
| `csharp_style_conditional_delegate_call` | `true` | unset | IDE1005 |
| `dotnet_style_null_propagation` | `true` | unset | IDE0031 |
| `dotnet_style_coalesce_expression` | `true` | unset | IDE0029, IDE0030, IDE0270 |
| `dotnet_style_prefer_is_null_check_over_reference_equality_method` | `true` | unset | IDE0041 |
| `csharp_style_throw_expression` | `true` | unset | IDE0016 |

```csharp
if (shape is Circle circle)                                 // not: as + null check, not: is + cast
{
    Draw(circle.Radius);
}

string label = status switch                                // not: a switch statement that only returns
{
    OrderStatus.Paid => "Paid",
    _ => "Unknown",
};

bool dutch = order is { Customer.Address.Country: "NL" };   // extended property pattern
bool notText = value is not string;                         // not: !(value is string)
bool present = instance is not null;                        // not: instance is object, not: != null
handler?.Invoke(this, EventArgs.Empty);                     // not: if (handler != null) handler(...)
string? city = customer?.Address?.City;                     // null propagation
string name = input ?? "default";                           // coalesce
```

Combine patterns (`and`, `or`, `not`, relational) instead of chained comparisons against constants. For parameter
guards prefer `ArgumentNullException.ThrowIfNull(x)` ([code-quality.md](code-quality.md)); a throw expression
(`x ?? throw new ...`) suits assignments and `??` chains.

## Code blocks and declarations

| Key | Value | Severity | Rule |
|---|---|---|---|
| `csharp_prefer_braces` | `true` | suggestion | IDE0011 |
| `csharp_style_namespace_declarations` | `file_scoped` | suggestion | IDE0160, IDE0161 |
| `csharp_using_directive_placement` | `outside_namespace` | suggestion | IDE0065 |
| `csharp_style_prefer_method_group_conversion` | `true` | suggestion | IDE0200 |
| `csharp_style_prefer_top_level_statements` | `false` | unset | IDE0210, IDE0211 |
| `dotnet_style_namespace_match_folder` | `true` | unset | IDE0130 |

- Braces on every block, file-scoped namespaces, directives outside the namespace: [formatting.md](formatting.md).
- Method group over a forwarding lambda: `names.Select(ToUpper)`, not `names.Select(n => ToUpper(n))`.
- Namespace matches the folder: `Orders/Models/Order.cs` in a project with root namespace `Contoso.Shop` declares
  `Contoso.Shop.Orders.Models`.
- An entry point is a class with a `Main` method, not top-level statements.

## Expression-level preferences

Severity is `unset` unless the value shows a suffix.

| Key | Value | Rule | Prefer |
|---|---|---|---|
| `csharp_style_inlined_variable_declaration` | `true` | IDE0018 | `int.TryParse(s, out int n)` over a separate declaration |
| `csharp_style_deconstructed_variable_declaration` | `true` | IDE0042 | `(string a, int b) = Get();` |
| `csharp_prefer_simple_default_expression` | `true` | IDE0034 | `default` over `default(T)` |
| `csharp_style_prefer_index_operator` | `true` | IDE0056 | `items[^1]` over `items[items.Length - 1]` |
| `csharp_style_prefer_range_operator` | `true` | IDE0057 | `text[1..3]` over `Substring` or `Slice` calls |
| `csharp_style_prefer_tuple_swap` | `true` | IDE0180 | `(a, b) = (b, a);` |
| `csharp_style_prefer_local_over_anonymous_function` | `true` | IDE0039 | a local function over a lambda stored in a variable |
| `csharp_style_prefer_implicitly_typed_lambda_expression` | `true` | IDE0350 | `(x, y) => x + y` over `(int x, int y) => x + y` |
| `csharp_style_prefer_unbound_generic_type_in_nameof` | `true` | IDE0340 | `nameof(List<>)` over `nameof(List<int>)` |
| `csharp_style_prefer_utf8_string_literals` | `true` | IDE0230 | `"abc"u8` over `Encoding.UTF8.GetBytes("abc")` |
| `dotnet_style_prefer_auto_properties` | `true:suggestion` | IDE0032 | auto-property over a trivial backing field |
| `dotnet_style_object_initializer` | `true` | IDE0017 | `new() { A = 1 }` over assigning after construction |
| `dotnet_style_prefer_compound_assignment` | `true` | IDE0054, IDE0074 | `x += 1`, `x ??= y` |
| `dotnet_style_prefer_conditional_expression_over_assignment` | `true` | IDE0045 | `x = c ? a : b;` over if/else assigning |
| `dotnet_style_prefer_conditional_expression_over_return` | `true` | IDE0046 | `return c ? a : b;` over if/else returning |
| `dotnet_style_prefer_simplified_boolean_expressions` | `true` | IDE0075 | `a \|\| b` over `a ? true : b` |
| `dotnet_style_prefer_simplified_interpolation` | `true` | IDE0071 | `$"{x}"` over `$"{x.ToString()}"` |
| `dotnet_style_explicit_tuple_names` | `true` | IDE0033 | `pair.Name` over `pair.Item1` for a named tuple |
| `dotnet_style_prefer_inferred_tuple_names` | `true` | IDE0037 | `(name, age)` over `(name: name, age: age)` |
| `dotnet_style_prefer_inferred_anonymous_type_member_names` | `true` | IDE0037 | `new { name, age }` |
| `dotnet_prefer_system_hash_code` | `true` | IDE0070 | `HashCode.Combine(Id, Name)` over hand-rolled arithmetic |
| `dotnet_style_prefer_foreach_explicit_cast_in_source` | `when_strongly_typed` | IDE0220 | make a hidden element cast visible |

```csharp
List<object> items = GetItems();
foreach (string item in items.Cast<string>())    // explicit cast, not: foreach (string item in items)
{
    Use(item);
}
```

## Collection expressions and initializers

| Key | Value | Rule |
|---|---|---|
| `dotnet_style_prefer_collection_expression` | `when_types_loosely_match` | IDE0300 to IDE0306 |
| `dotnet_style_collection_initializer` | `true` | IDE0028 |

`when_types_loosely_match` accepts `[...]` even when the target type differs from the created type (an interface
target, for example). Other values: `true`, `when_types_exactly_match`, `never`.

```csharp
int[] ids = [1, 2, 3];
List<string> names = [];
IReadOnlyList<int> view = [.. ids, 4];          // spread; avoid new List<string>(), new[] { 1, 2 }, Array.Empty<int>()
```

Collection expressions need C# 12. Use an initializer where the target has no collection-expression form, for
example a `Dictionary<TKey, TValue>` on C# 12 to 14: `new() { ["a"] = 1 }`.

## Modifiers

| Key | Value | Severity | Rule |
|---|---|---|---|
| `dotnet_style_require_accessibility_modifiers` | `for_non_interface_members` | unset | IDE0040 |
| `csharp_preferred_modifier_order` | see below | unset | IDE0036 |
| `csharp_prefer_static_local_function` | `true` | unset | IDE0062 |
| `csharp_prefer_static_anonymous_function` | `true` | unset | IDE0320 |
| `csharp_style_prefer_readonly_struct` | `true` | unset | IDE0250 |
| `csharp_style_prefer_readonly_struct_member` | `true` | unset | IDE0251 |

Exact modifier order:

```text
public, private, protected, internal, file, static, extern, new, virtual, abstract, sealed, override, readonly,
unsafe, required, volatile, async
```

```csharp
public static readonly TimeSpan DefaultTimeout = TimeSpan.FromSeconds(30);
protected internal virtual void OnChanged() { }
public sealed override string ToString() => Name;
public override async Task RunAsync(CancellationToken cancellationToken) { }
public required string Name { get; init; }
public sealed partial class OrderParser { }     // partial is outside the list: put it before the type keyword
static public readonly int Max = 3;             // incorrect: accessibility comes first
```

- Write an accessibility modifier on every type and member except interface members (implicitly public).
- A local function or lambda that captures nothing is `static`: `static int Square(int x) => x * x;`,
  `orders.Select(static o => o.Id)`.
- Mark a struct `readonly` when no field mutates; mark non-mutating members of a mutable struct `readonly`.

## this, predefined types and parentheses

| Key | Value | Severity | Rule |
|---|---|---|---|
| `dotnet_style_qualification_for_field` | `false` | unset | IDE0003, IDE0009 |
| `dotnet_style_qualification_for_property` | `false` | suggestion | IDE0003, IDE0009 |
| `dotnet_style_qualification_for_method` | `false` | suggestion | IDE0003, IDE0009 |
| `dotnet_style_qualification_for_event` | `false` | suggestion | IDE0003, IDE0009 |
| `dotnet_style_predefined_type_for_locals_parameters_members` | `true` | suggestion | IDE0049 |
| `dotnet_style_predefined_type_for_member_access` | `true` | suggestion | IDE0049 |
| `dotnet_style_parentheses_in_arithmetic_binary_operators` | `always_for_clarity` | suggestion | IDE0047, IDE0048 |
| `dotnet_style_parentheses_in_relational_binary_operators` | `always_for_clarity` | suggestion | IDE0047, IDE0048 |
| `dotnet_style_parentheses_in_other_binary_operators` | `always_for_clarity` | suggestion | IDE0047, IDE0048 |
| `dotnet_style_parentheses_in_other_operators` | `never_if_unnecessary` | suggestion | IDE0047, IDE0048 |

```csharp
string name = _name;                                          // not: this._name
int parsed = int.Parse(text, CultureInfo.InvariantCulture);   // not: Int32.Parse, not: Int32 parsed
int total = price + (quantity * rate);                        // arithmetic
bool same = (left < right) == (a < b);                        // relational
bool ok = isPaid || (isTrial && hasCard);                     // other binary: && || ??
int length = customer.Name.Length;                            // other operators: nothing redundant
```

Use `this.` only to pass the current instance or to disambiguate (rare: parameters are camelCase and private fields
start with `_`). Use `string`, `int`, `bool`, `object`, `decimal`, never `String`, `Int32`, `Boolean`.

## Fields, parameters and suppressions

| Key | Value | Rule | Effect |
|---|---|---|---|
| `dotnet_style_readonly_field` | `true` | IDE0044 | a field assigned only at declaration or in a constructor is `readonly` |
| `dotnet_code_quality_unused_parameters` | `all` | IDE0060 | an unused parameter is reported at every accessibility (`non_public` narrows it) |
| `dotnet_remove_unnecessary_suppression_exclusions` | `none` | IDE0079 | no suppression is exempt from the unnecessary-suppression check |

Remove a parameter nobody reads, or name it `_` in a lambda. Keep one an interface, override or event signature
forces on you. Delete `#pragma warning disable` and `[SuppressMessage]` entries that no longer suppress anything,
and give every remaining one a justification.

## Primary constructors

| Key | Value | Rule |
|---|---|---|
| `csharp_style_prefer_primary_constructors` | `true` | IDE0290 |

Use a primary constructor for dependency-injected classes whose constructor only stores its parameters.

```csharp
public sealed class OrderService(IOrderRepository repository, ILogger<OrderService> logger)
{
    public async Task<Order?> GetAsync(string id, CancellationToken cancellationToken = default)
    {
        ArgumentException.ThrowIfNullOrWhiteSpace(id);
        return await repository.FindAsync(id, cancellationToken).ConfigureAwait(false);
    }
}
```

- Primary-constructor parameters are camelCase with no underscore and are mutable captured state; never reassign them.
- To validate or derive a value, copy the parameter into a `readonly` field initializer.
- A conventional constructor keeps a block body (`csharp_style_expression_bodied_constructors = false`).

## using statements, locks and discards

| Key | Value | Rule |
|---|---|---|
| `csharp_prefer_simple_using_statement` | `true` | IDE0063 |
| `csharp_prefer_system_threading_lock` | `true` | IDE0330 |
| `csharp_style_unused_value_assignment_preference` | `discard_variable` | IDE0059 |
| `csharp_style_unused_value_expression_statement_preference` | `discard_variable` | IDE0058 |

```csharp
using StreamReader reader = new(path);          // disposed at the end of the enclosing scope
_ = _cache.TryAdd(key, value);                  // value deliberately ignored
bool valid = int.TryParse(text, out _);

private readonly Lock _gate = new();            // .NET 9+: System.Threading.Lock
lock (_gate)
{
    _orders.Add(order);
}
```

Use a `using (...) { }` block only when disposal must happen before the scope ends. Before .NET 9 use a private
`object` as the lock.

## IDE-only options

These shape IDE code generation and search; they never produce a build diagnostic.

| Key | Value | Effect |
|---|---|---|
| `dotnet_hide_advanced_members` | `false` | IntelliSense shows advanced members |
| `dotnet_member_insertion_location` | `with_other_members_of_the_same_kind` | generated members land beside similar ones |
| `dotnet_property_generation_behavior` | `prefer_throwing_properties` | generated properties throw `NotImplementedException` |
| `dotnet_search_reference_assemblies` | `true` | symbol search includes reference assemblies |

The blank-line and embedded-statement options (`dotnet_style_allow_*`, `csharp_style_allow_*`) are in
[formatting.md](formatting.md#blank-lines).

## Minimum language version per feature

| Feature | C# |
|---|---|
| Tuple swap, deconstruction | 7 |
| Index and range operators, `readonly` struct members, static local functions | 8 |
| Target-typed `new()`, `static` lambdas, `is not`, `and`/`or` patterns | 9 |
| File-scoped namespaces, extended property patterns | 10 |
| `"..."u8` UTF-8 literals | 11 |
| Primary constructors on classes, collection expressions | 12 |
| `System.Threading.Lock` recognized by `lock` (needs .NET 9+) | 13 |
| Unbound generic type in `nameof` | 14 |

If `LangVersion` is lower than a feature needs, turn the matching preference off in the project's editorconfig.

## Sources

- [Code-style rules overview and index](https://learn.microsoft.com/en-us/dotnet/fundamentals/code-analysis/style-rules/)
- [Language and unnecessary-code rules](https://learn.microsoft.com/en-us/dotnet/fundamentals/code-analysis/style-rules/language-rules)
- [IDE0007 and IDE0008 var preferences](https://learn.microsoft.com/en-us/dotnet/fundamentals/code-analysis/style-rules/ide0007-ide0008)
- [IDE0036 order modifiers](https://learn.microsoft.com/en-us/dotnet/fundamentals/code-analysis/style-rules/ide0036)
- [IDE0290 primary constructor](https://learn.microsoft.com/en-us/dotnet/fundamentals/code-analysis/style-rules/ide0290)
- [Code-style rule options](https://learn.microsoft.com/en-us/dotnet/fundamentals/code-analysis/code-style-rule-options)

Verified against .NET SDK 11.0.100 documentation (C# 15, .NET 11) on 2026-12-02.
