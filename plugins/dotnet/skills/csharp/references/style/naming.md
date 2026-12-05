# C# Naming

Every naming rule, symbol group and naming style in the default editorconfig, plus the generic naming guidance that
the editorconfig cannot express.

Applies to: C# 12+ / .NET 8+ (editorconfig-based style). A project's own .editorconfig wins over these defaults.

## Contents

- [Quick reference](#quick-reference)
- [How the editorconfig defines naming](#how-the-editorconfig-defines-naming)
- [Naming rules](#naming-rules)
- [Symbol groups](#symbol-groups)
- [Naming styles](#naming-styles)
- [Symbols the config does not cover](#symbols-the-config-does-not-cover)
- [Constants](#constants)
- [Async methods](#async-methods)
- [Interfaces, type parameters and special suffixes](#interfaces-type-parameters-and-special-suffixes)
- [Extension classes and registration methods](#extension-classes-and-registration-methods)
- [Abbreviations and word choice](#abbreviations-and-word-choice)
- [Worked example](#worked-example)
- [Enforcement](#enforcement)
- [Sources](#sources)

## Quick reference

| Symbol | Style | Example | Origin |
|---|---|---|---|
| Class, struct, record, enum | PascalCase | `OrderService`, `Money` | editorconfig `types` |
| Interface | `I` + PascalCase | `IOrderRepository` | editorconfig `interface` |
| Method, property, event, delegate, local function | PascalCase | `GetOrderAsync`, `IsActive` | editorconfig `non_field_members` |
| Parameter (incl. primary-constructor parameter) | camelCase | `orderId`, `cancellationToken` | editorconfig `parameters` |
| Private or internal instance or static field | `_camelCase` | `_httpClient`, `_disposed` | editorconfig `private_or_internal_field` |
| Constant field (any accessibility) | `UPPER_SNAKE_CASE` | `MAX_PAGE_SIZE` | editorconfig `constant` |
| Constant local | camelCase | `const string cacheKey = "orders";` | no rule; ordinary local |
| Async method | ends with `Async` | `SendEmailAsync` | .NET convention |
| Type parameter | `T` or `T` + PascalCase | `TKey`, `TResult` | .NET convention |
| Namespace | PascalCase, dot separated | `Contoso.Shop.Orders` | .NET convention |
| Public or protected non-const field | PascalCase (prefer a property) | `DefaultTimeout` | no rule |

## How the editorconfig defines naming

A naming rule joins three named entities, all written as `<kind>.<name>.<property> = <value>`:

| Entity | Kind prefix | Properties |
|---|---|---|
| Naming rule | `dotnet_naming_rule` | `symbols`, `style`, `severity` (all required) |
| Symbol group | `dotnet_naming_symbols` | `applicable_kinds`, `applicable_accessibilities`, `required_modifiers` |
| Naming style | `dotnet_naming_style` | `capitalization` (required), `required_prefix`, `required_suffix`, `word_separator` |

- `applicable_kinds`: `*`, `namespace`, `class` (includes records), `struct`, `interface`, `enum`, `property`,
  `method`, `field`, `event`, `delegate`, `parameter`, `type_parameter`, `local`, `local_function`.
- `applicable_accessibilities`: `*`, `public`, `internal`, `private`, `protected`, `protected_internal`,
  `private_protected`, `local`.
- `required_modifiers`: `abstract`, `async`, `const`, `readonly`, `static`. A symbol must carry all of them.
- `capitalization`: `pascal_case`, `camel_case`, `first_word_upper`, `all_upper`, `all_lower`.
- Rule order in the file does not matter. More specific rules (accessibility, modifiers, symbol kind) take
  precedence over broader ones. An overlap that resolves wrongly is fixed with an extra, more specific rule.

## Naming rules

All six rules have severity `suggestion`.

| Rule | Symbol group | Style |
|---|---|---|
| `constant_should_be_all_upper` | `constant` | `constant_style` |
| `interface_should_be_begins_with_i` | `interface` | `begins_with_i` |
| `types_should_be_pascal_case` | `types` | `pascal_case` |
| `parameters_should_be_camel_case` | `parameters` | `camel_case` |
| `non_field_members_should_be_pascal_case` | `non_field_members` | `pascal_case` |
| `private_or_internal_field_should_be_begins_with_underscore` | `private_or_internal_field` | `begins_with_underscore` |

## Symbol groups

| Group | Kinds | Accessibilities | Required modifiers |
|---|---|---|---|
| `constant` | `field` | all six | `const` |
| `interface` | `interface` | all six | none |
| `types` | `class`, `struct`, `interface`, `enum` | all six | none |
| `non_field_members` | `property`, `event`, `method`, `delegate`, `local_function` | all six | none |
| `parameters` | `parameter` | all six | none |
| `private_or_internal_field` | `field` | `internal`, `private`, `private_protected` | none |

"All six" is `public, internal, private, protected, protected_internal, private_protected`.

Consequences worth remembering:

- `delegate` types fall under `non_field_members`, so they are PascalCase like methods. Local functions are PascalCase
  too, not camelCase.
- `private_or_internal_field` has no modifier filter, so `private static` and `private static readonly` fields are
  `_camelCase` too. There is no `s_` prefix.
- `protected`, `protected internal` and `public` fields that are not `const` match no group.
- Only the `field` kind is in `constant`, so a `const` local is an ordinary local and stays camelCase.

## Naming styles

| Style | `required_prefix` | `required_suffix` | `word_separator` | `capitalization` | Result |
|---|---|---|---|---|---|
| `pascal_case` | none | none | none | `pascal_case` | `OrderService` |
| `camel_case` | none | none | none | `camel_case` | `orderId` |
| `begins_with_i` | `I` | none | none | `pascal_case` | `IOrderRepository` |
| `begins_with_underscore` | `_` | none | none | `camel_case` | `_orderCache` |
| `constant_style` | none | none | `_` | `all_upper` | `MAX_PAGE_SIZE` |

## Symbols the config does not cover

No editorconfig rule exists for these, so the conventional .NET style applies and the tooling stays silent.

| Symbol | Convention |
|---|---|
| Namespaces | PascalCase segments; the namespace mirrors the folder path (`dotnet_style_namespace_match_folder`) |
| Local variables and constant locals | camelCase |
| Type parameters | `T`, or `T` + descriptive PascalCase when there is more than one (`TKey`, `TValue`) |
| Enum members | PascalCase, singular enum name; `[Flags]` enums use a plural name |
| Public or protected fields | prefer a property; if a field is required, PascalCase |
| Attributes | PascalCase with an `Attribute` suffix |
| Exceptions | PascalCase with an `Exception` suffix |
| Events and handlers | event is a verb phrase (`OrderShipped`); raising method `OnOrderShipped` |
| Files | one top-level type per file, file named after the type |

## Constants

- Every `const` field is `UPPER_SNAKE_CASE`, whatever its accessibility: `private const int MAX_RETRIES = 3;`.
- A `const` local is camelCase: `const string cacheKey = "orders";`.
- `static readonly` is not `const`. A private one is `_camelCase`; a public one is PascalCase
  (`public static readonly TimeSpan DefaultTimeout`).
- Public identifiers containing an underscore trigger CA1707 ("identifiers should not contain underscores"). That
  rule only inspects externally visible members, but with analysis mode `All` it is a warning. A public
  `UPPER_SNAKE_CASE` constant needs a justified suppression, for example
  `[SuppressMessage("Naming", "CA1707:Identifiers should not contain underscores", Justification = "Constant style")]`;
  a private or internal one needs none. Prefer not to make a constant public.
- Overlap: a `private const` field matches both the `constant` group and the `private_or_internal_field` group. The
  intended result is `UPPER_SNAKE_CASE`. If the IDE reports it as `_camelCase`, add a more specific rule for private
  constants (group: `field`, `private`, `internal`, `private_protected`, modifier `const`, style `constant_style`).

## Async methods

- A method that returns `Task`, `Task<T>`, `ValueTask`, `ValueTask<T>` or `IAsyncEnumerable<T>` ends with `Async`:
  `GetOrderAsync`, `SendEmailAsync`, `StreamOrdersAsync`.
- The editorconfig has no rule for this (an `async` required-modifier rule only matches the keyword, not return
  types). It is a convention you apply by hand.
- Exceptions: event handlers, interface implementations or overrides whose name is dictated elsewhere, `Main`, and
  test methods (see [testing.md](testing.md)).
- If a synchronous and an asynchronous overload coexist, the async one carries the suffix (`Save`, `SaveAsync`).
- Pair every `Async` method with a trailing `CancellationToken cancellationToken = default` (see
  [code-quality.md](code-quality.md)).

## Interfaces, type parameters and special suffixes

- Interfaces: `I` prefix, then PascalCase. The next letter is uppercase: `IOrderRepository`, never `Iorder`.
- Abstract base classes may carry `Base` (`OrderHandlerBase`) when it removes ambiguity; do not add `Abstract`.
- Type parameters: `T` for a single parameter; `TKey`, `TValue`, `TInput`, `TResult` for several.
- Do not prefix type names with the company or product name when the namespace already carries it
  (`Taxonomy`, not `ContosoTaxonomy`).
- Name classes with descriptive nouns and methods with verbs; booleans read as questions (`IsActive`, `HasItems`,
  `CanRetry`).

## Extension classes and registration methods

| Element | Convention | Example |
|---|---|---|
| Extension class | `{Feature}Extensions` | `StringExtensions`, `HttpClientExtensions` |
| DI registration class | `{Feature}ServiceCollectionExtensions`; an area prefix (`{Area}{Feature}ServiceCollectionExtensions`) when two assemblies would otherwise declare the same class name in one namespace | `OrderServiceCollectionExtensions`, `StorageOrderServiceCollectionExtensions` |
| DI registration method | `Add{Feature}` | `AddOrders(this IServiceCollection services)` |
| Builder extension class | `{Feature}BuilderExtensions` | `OrderBuilderExtensions` |

The class is `static` (and `static partial` when it also hosts source-generated members). Extension blocks (C# 14)
live in the same kind of class and follow the same naming.

## Abbreviations and word choice

- Write whole words. No `Mgr`, `Svc`, `Cfg`; accepted short forms are `Id`, `Ok`, `Url`, `Xml`, `Json`, `Http`, `Db`.
- Acronyms of two letters keep both capitals (`IOException`, `UIElement`); longer acronyms capitalize only the first
  letter (`HtmlParser`, `JsonOptions`, `HttpClient`). `Id` and `Ok` are words: `CustomerId`, not `CustomerID`.
- The `pascal_case` and `camel_case` styles do not police acronym casing; apply the rule by hand.
- No Hungarian notation (`strName`, `iCount`), no type names inside member names (`GetOrderList`), no leading
  underscore except on private or internal fields, no underscores in other names.
- Use the same word for the same concept everywhere (`Remove`, not `Delete` in one type and `Drop` in another).

## Worked example

```csharp
namespace Contoso.Shop.Orders;

public interface IOrderRepository
{
    Task<Order?> FindAsync(string orderId, CancellationToken cancellationToken = default);
}

public sealed class OrderService(IOrderRepository repository)             // parameter: camelCase, no underscore
{
    private const int MAX_PAGE_SIZE = 100;                                // const field: UPPER_SNAKE_CASE
    private static readonly TimeSpan _retryDelay = TimeSpan.FromSeconds(1);   // static readonly: _camelCase
    private readonly Dictionary<string, Order> _cache = [];               // private field: _camelCase

    public bool IsEnabled { get; init; }                                  // property: PascalCase

    public async Task<Order?> GetOrderAsync(string orderId, CancellationToken cancellationToken = default)
    {
        const string cacheKey = "orders";                                 // const local: camelCase
        string key = $"{cacheKey}:{orderId}";
        if (_cache.TryGetValue(key, out Order? cached))
        {
            return cached;
        }

        Order? order = await repository.FindAsync(orderId, cancellationToken).ConfigureAwait(false);
        return order;
    }

    public int ClampPageSize(int requested) => Math.Min(requested, MAX_PAGE_SIZE);
}

public static class StringExtensions
{
    public static string Truncate(this string value, int maxLength)
    {
        ArgumentNullException.ThrowIfNull(value);
        return value.Length <= maxLength ? value : value[..maxLength];
    }
}
```

## Enforcement

- Severity inside a `dotnet_naming_rule` is honored by IDEs only. The compilers do not read it, so a naming
  violation never appears at build time through it.
- Every naming violation has rule ID `IDE1006` ("Naming rule violation"). To enforce naming in the build, set
  `dotnet_diagnostic.IDE1006.severity = warning` (or `error`) and run the build with `EnforceCodeStyleInBuild=true`.
- As shipped, all six rules are `suggestion`, so nothing fails a build. Review names by hand, or raise IDE1006 to
  `warning` temporarily to list every violation in one build. The IDE1006 code fix renames one symbol across the
  solution but may not support "Fix All"; a large rename sweep is a deliberate, separate change.

## Sources

- [Code-style naming rules](https://learn.microsoft.com/en-us/dotnet/fundamentals/code-analysis/style-rules/naming-rules)
- [Naming guidelines (Framework Design Guidelines)](https://learn.microsoft.com/en-us/dotnet/standard/design-guidelines/naming-guidelines)
- [Capitalization conventions](https://learn.microsoft.com/en-us/dotnet/standard/design-guidelines/capitalization-conventions)
- [C# identifier naming rules and conventions](https://learn.microsoft.com/en-us/dotnet/csharp/fundamentals/coding-style/identifier-names)
- [CA1707: identifiers should not contain underscores](https://learn.microsoft.com/en-us/dotnet/fundamentals/code-analysis/quality-rules/ca1707)
- [Names of asynchronous methods (TAP)](https://learn.microsoft.com/en-us/dotnet/standard/asynchronous-programming-patterns/task-based-asynchronous-pattern-tap)

Verified against .NET SDK 11.0.100 documentation (C# 15, .NET 11) on 2026-12-02.
