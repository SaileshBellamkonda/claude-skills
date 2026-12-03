# Code Analysis (CA) and Code Style (IDE) Diagnostics

Lookup table of the CA and IDE rules most often hit with `AnalysisMode` `All`, how to configure severity in `.editorconfig`, and when suppression is acceptable.
Applies to: C# 1–15 / .NET 5–11

## Contents

- [How to use](#how-to-use)
- [Configuring severity](#configuring-severity)
- [Analysis mode and project properties](#analysis-mode-and-project-properties)
- [Argument validation and exceptions](#argument-validation-and-exceptions)
- [API design and naming](#api-design-and-naming)
- [Culture, strings and globalization](#culture-strings-and-globalization)
- [Async, logging and reliability](#async-logging-and-reliability)
- [Performance](#performance)
- [Interop and platform](#interop-and-platform)
- [Security (CA2xxx, CA3xxx, CA5xxx)](#security-ca2xxx-ca3xxx-ca5xxx)
- [IDE code-style rules](#ide-code-style-rules)
- [Suppression](#suppression)
- [Sources](#sources)

## How to use

- Look up the id, apply the fix, and keep the rule enabled; a rule that fires in a project is usually pointing at a real defect or a convention gap.
- The project's `.editorconfig` wins over this skill's defaults; read it before changing code to satisfy a rule: [../style/formatting.md](../style/formatting.md#where-the-rules-live).
- Compiler (CS) ids: [compiler-cs.md](compiler-cs.md). Platform ids (SYSLIB, ASP, IL, NU): [platform-syslib-asp-il.md](platform-syslib-asp-il.md).
- Titles below are the rule titles on the Learn rule index; "Detail" links go to the skill file that explains the fix.

## Configuring severity

```ini
# .editorconfig
root = true

[*.cs]
# Single rule (highest precedence)
dotnet_diagnostic.CA1822.severity = warning

# One category of rules; affects only rules enabled by default
dotnet_analyzer_diagnostic.category-Performance.severity = warning

# Option format for style rules (honored at build from .NET 9)
dotnet_style_require_accessibility_modifiers = always:warning

[tests/**/*.cs]
dotnet_diagnostic.CA1707.severity = none          # underscores in test names
dotnet_diagnostic.CA1062.severity = none

[*.generated.cs]
generated_code = true
```

| Severity | Build effect |
|---|---|
| `error` | Build error |
| `warning` | Build warning (an error under warnings-as-errors) |
| `suggestion` | Message and IDE suggestion |
| `silent` | Hidden; IDE refactorings and code generation still follow the style |
| `none` | Rule suppressed entirely |
| `default` | The rule's built-in default severity |

- **Precedence:** a rule id entry beats a category entry; a category entry beats the all-rules entry (`dotnet_analyzer_diagnostic.severity`). The prefix is `dotnet_diagnostic` for one rule and `dotnet_analyzer_diagnostic` for category or all rules.
- Category and all-rules entries only change rules that are already enabled by default. To enable a whole category use `<AnalysisModeDesign>All</AnalysisModeDesign>` (`<AnalysisMode<Category>>`), not an `.editorconfig` bulk entry.
- When `AnalysisMode` or `AnalysisLevel` enables all rules, bulk `dotnet_analyzer_diagnostic` entries in `.editorconfig` are ignored; per-rule `dotnet_diagnostic.<id>.severity` entries still apply.
- Rule options use `dotnet_code_quality.<option> = value` (quality rules) and `dotnet_style_*` or `csharp_style_*` keys (style rules).
- The documented option-format severity (`option = value:warning`) is honored at build from .NET 9; when a build ignores it, also set the per-rule `dotnet_diagnostic.<id>.severity`, which always applies.
- Generated code is skipped by most analyzers; add `generated_code = true` for extra patterns.

## Analysis mode and project properties

| Property | Values and effect |
|---|---|
| `EnableNETAnalyzers` | On by default for projects that target .NET 5 and later; set `true` to enable for other targets |
| `AnalysisMode` | `None`, `Default`, `Minimum`, `Recommended`, `All` (all rules as build warnings) |
| `AnalysisMode<Category>` | Per-category mode, for example `AnalysisModePerformance` set to `All` |
| `AnalysisLevel` | Pins the rule set to a release (`10.0`) or `latest`; compound forms such as `latest-Recommended` and `latest-all` |
| `EnforceCodeStyleInBuild` | `true` runs IDE rules in command-line builds; each rule also needs a severity of `warning` or `error` |
| `CodeAnalysisTreatWarningsAsErrors` | `false` keeps CA warnings as warnings under `-warnaserror` |

- Default analysis mode enables only a small set of rules as warnings or errors. On .NET 11 these are: CA1416, CA1417, CA1418, CA1420, CA1422, CA1831, CA1856 (error), CA1857, CA2013, CA2014, CA2015, CA2017, CA2018, CA2021, CA2022, CA2023, CA2200, CA2247, CA2252 (error), CA2255, CA2256, CA2257, CA2258, CA2259, CA2260, CA2261, CA2264, CA2265, CA2266, CA2267 (the list grows by release; CA2023 arrived in .NET 10, CA2267 in .NET 11).
- `AnalysisMode` `All` does not enable CA1005, CA1014, CA1017, CA1021, CA1045, CA1060 or the code-metrics rules CA1501, CA1502, CA1505, CA1506, CA1509; enable them one by one if wanted.
- Default rules and severities follow the target framework; to keep the .NET 10 rule set while building with the .NET 11 SDK set `<AnalysisLevel>10.0</AnalysisLevel>`, or use `latest` for the newest rules on any target.
- The `Microsoft.CodeAnalysis.NetAnalyzers` NuGet package decouples rule updates from SDK updates; do not also set `EnableNETAnalyzers` when it is installed.
- A repo-wide setup example: [../runtime/sdk-tooling-testing.md](../runtime/sdk-tooling-testing.md#analyzers-and-code-style).
- Naming rule IDE1006 is configured in the same file; see [../style/naming.md](../style/naming.md#how-the-editorconfig-defines-naming).

## Argument validation and exceptions

| Code | Meaning | Typical fix | Detail |
|---|---|---|---|
| CA1062 | Validate arguments of public methods | `ArgumentNullException.ThrowIfNull(arg)` at public entry points | [guard clauses](../language/nullability.md#guard-clauses) |
| CA1510 | Use ArgumentNullException throw helper | `ArgumentNullException.ThrowIfNull` | [guard clauses](../language/nullability.md#guard-clauses) |
| CA1511 | Use ArgumentException throw helper | `ArgumentException.ThrowIfNullOrEmpty` or `ThrowIfNullOrWhiteSpace` | [guard clauses](../language/nullability.md#guard-clauses) |
| CA1512 | Use ArgumentOutOfRangeException throw helper | `ArgumentOutOfRangeException.ThrowIfNegative` and friends | [guard clauses](../language/nullability.md#guard-clauses) |
| CA1513 | Use ObjectDisposedException throw helper | `ObjectDisposedException.ThrowIf(_disposed, this)` | [guard clauses](../language/nullability.md#guard-clauses) |
| CA2208 | Instantiate argument exceptions correctly | Pass the real parameter name (`nameof(arg)`) | [guard clauses](../language/nullability.md#guard-clauses) |
| CA2201 | Do not raise reserved exception types | Throw a specific type, not `Exception` or `NullReferenceException` | [choosing types](../language/statements-and-exceptions.md#choosing-exception-types) |
| CA1031 | Do not catch general exception types | Catch specific types, filter with `when`, or rethrow at a boundary | [filters](../language/statements-and-exceptions.md#exception-filters) |
| CA2200 | Rethrow to preserve stack details | `throw;` not `throw ex;` | [rethrowing](../language/statements-and-exceptions.md#rethrowing-and-wrapping) |
| CA2219 | Do not raise exceptions in exception clauses | Move the throw out of `finally` or `catch` filters | [statements](../language/statements-and-exceptions.md#pitfalls) |
| CA1065 | Do not raise exceptions in unexpected locations | No throws in property getters, `Equals`, `GetHashCode`, `ToString`, static constructors | [statements](../language/statements-and-exceptions.md#choosing-exception-types) |
| CA2153 | Avoid handling Corrupted State Exceptions | Remove the catch | [statements](../language/statements-and-exceptions.md#exceptions) |
| CA1032 | Implement standard exception constructors | Add the four standard constructors | [exceptions](../language/statements-and-exceptions.md#choosing-exception-types) |
| CA1064 | Exceptions should be public | Make custom exception types public | [exceptions](../language/statements-and-exceptions.md#choosing-exception-types) |

## API design and naming

| Code | Meaning | Typical fix | Detail |
|---|---|---|---|
| CA1002 | Do not expose generic lists | Return `IReadOnlyList<T>` or `Collection<T>` | [collections](../runtime/collections-and-linq.md#choosing-a-collection) |
| CA2227 | Collection properties should be read only | Get-only property; mutate via `Add` or replace the object | [collections](../runtime/collections-and-linq.md#choosing-a-collection) |
| CA1819 | Properties should not return arrays | Return `IReadOnlyList<T>` or an immutable collection | [collections](../runtime/collections-and-linq.md#choosing-a-collection) |
| CA1051 | Do not declare visible instance fields | Use properties | [members](../language/members-and-properties.md#fields) |
| CA1034 | Nested types should not be visible | Move the type out | [types](../language/types-and-records.md#partial-file-local-static-and-nested-types) |
| CA1024 | Use properties where appropriate | Property for cheap, side-effect-free getters | [members](../language/members-and-properties.md#properties) |
| CA1054, CA1055, CA1056 | URI parameters, return values or properties should not be strings | Use `Uri` | [Uri pitfalls](../runtime/networking-http.md#uri-pitfalls) |
| CA2234 | Pass System.Uri objects instead of strings | Overload taking `Uri` | [Uri pitfalls](../runtime/networking-http.md#uri-pitfalls) |
| CA1707 | Identifiers should not contain underscores | PascalCase; relax for test method names | [naming](../style/naming.md#naming-rules) |
| CA1708 | Identifiers should differ by more than case | Rename one | [naming](../style/naming.md#naming-rules) |
| CA1710, CA1711 | Identifiers should have correct suffix, or not the incorrect one | `Collection`, `Dictionary`, `Stream`, `Attribute` only where the base type matches | [naming](../style/naming.md#interfaces-type-parameters-and-special-suffixes) |
| CA1716 | Identifiers should not match keywords | Rename (a member named `Error` or `Event` can clash with other languages) | [naming](../style/naming.md#abbreviations-and-word-choice) |
| CA1720 | Identifiers should not contain type names | `value` not `intValue` for a parameter | [naming](../style/naming.md#abbreviations-and-word-choice) |
| CA1724 | Type names should not match namespaces | Rename the type | [naming](../style/naming.md#naming-rules) |
| CA1725 | Parameter names should match base declaration | Rename the parameter in the override | [naming](../style/naming.md#naming-rules) |
| CA1061 | Do not hide base class methods | Rename, override, or use `new` knowingly | [types](../language/types-and-records.md#classes-and-constructor-order) |
| CA1040 | Avoid empty interfaces | Use an attribute or add members | [interfaces](../language/types-and-records.md#interfaces) |
| CA1008, CA1027, CA1028, CA1069 | Enum rules: zero value, `[Flags]`, `Int32` storage, no duplicate values | Fix the enum declaration | [enums](../language/types-and-records.md#enums) |
| CA1812 | Avoid uninstantiated internal classes | Delete the class; for types created by DI, serializers or reflection, suppress with a reason | [DI](../runtime/hosting-di-configuration.md#dependency-injection) |
| CA1852 | Seal internal types | Add `sealed` | [access modifiers](../language/types-and-records.md#access-modifiers-sealed-and-abstract) |
| CA1822 | Mark members as static | Make it `static` when it uses no instance state | [code quality](../style/code-quality.md) |
| CA1805 | Do not initialize unnecessarily | Drop `= 0`, `= null`, `= false` field initializers | [code quality](../style/code-quality.md) |
| CA1001 | Types that own disposable fields should be disposable | Implement `IDisposable` | [resources](../style/code-quality.md#resource-management) |
| CA2213 | Disposable fields should be disposed | Dispose them in `Dispose` | [resources](../style/code-quality.md#resource-management) |
| CA1063 | Implement IDisposable correctly | Sealed class with simple `Dispose`, or the full pattern when unsealed | [finalizers](../language/types-and-records.md#finalizers) |
| CA1816 | Call GC.SuppressFinalize correctly | Call it from `Dispose()` of types with finalizers | [finalizers](../language/types-and-records.md#finalizers) |
| CA1821 | Remove empty finalizers | Delete the finalizer | [finalizers](../language/types-and-records.md#finalizers) |
| CA2215, CA2216 | Dispose methods should call base dispose; disposable types should declare finalizer | Follow the dispose pattern | [finalizers](../language/types-and-records.md#finalizers) |
| CA1067 | Override Equals when implementing IEquatable | Override `Equals(object)` and `GetHashCode` | [equality](../language/operators-and-conversions.md#equality) |
| CA1815 | Override equals and operator equals on value types | Implement `IEquatable<T>` and operators | [equality](../language/operators-and-conversions.md#equality) |
| CA2231 | Overload operator equals on overriding ValueType.Equals | Add `==` and `!=` | [equality](../language/operators-and-conversions.md#equality) |
| CA2214 | Do not call overridable methods in constructors | Make the method non-virtual or call it elsewhere | [constructors](../language/types-and-records.md#classes-and-constructor-order) |
| CA2211 | Non-constant fields should not be visible | `const`, `readonly` or a property | [members](../language/members-and-properties.md#fields) |
| CA1068 | CancellationToken parameters must come last | Reorder parameters | [cancellation](../language/async-and-iterators.md#cancellation) |
| CA1041 | Provide ObsoleteAttribute message | Add a message naming the replacement | [Obsolete](../language/attributes-and-compiler-features.md#obsolete-experimental-and-conditional) |
| CA2255 | The ModuleInitializer attribute should not be used in libraries | Initialize lazily or explicitly | [ModuleInitializer](../language/attributes-and-compiler-features.md#moduleinitializer) |
| CA2252 | Opt in to preview features | Do not use preview APIs; or enable `EnablePreviewFeatures` knowingly | [versions](../language/versions.md) |

## Culture, strings and globalization

| Code | Meaning | Typical fix | Detail |
|---|---|---|---|
| CA1304 | Specify CultureInfo | Pass `CultureInfo.InvariantCulture` or the intended culture | [culture](../runtime/text-strings-regex-globalization.md#culture-sensitive-apis-to-avoid-by-default) |
| CA1305 | Specify IFormatProvider | Pass a provider to `Parse`, `ToString`, `string.Format`, interpolation | [parsing](../runtime/numerics-dates.md#parsing-and-formatting-with-culture) |
| CA1307 | Specify StringComparison for clarity | Pass `StringComparison.Ordinal` or `OrdinalIgnoreCase` | [comparison](../runtime/text-strings-regex-globalization.md#string-comparison) |
| CA1309 | Use ordinal StringComparison | Replace `InvariantCulture` comparisons with `Ordinal` | [comparison](../runtime/text-strings-regex-globalization.md#string-comparison) |
| CA1310 | Specify StringComparison for correctness | Pass an explicit comparison to `Compare`, `StartsWith`, `EndsWith`, `IndexOf` | [comparison](../runtime/text-strings-regex-globalization.md#string-comparison) |
| CA1311 | Specify a culture or use an invariant version | `ToUpperInvariant` and `ToLowerInvariant`, or pass a culture | [culture](../runtime/text-strings-regex-globalization.md#culture-sensitive-apis-to-avoid-by-default) |
| CA1308 | Normalize strings to uppercase | `ToUpperInvariant` for normalization; compare with `OrdinalIgnoreCase` instead | [normalization](../runtime/text-strings-regex-globalization.md#normalization-and-ordering) |
| CA1862 | Use the StringComparison method overloads for case-insensitive comparisons | `string.Equals(a, b, StringComparison.OrdinalIgnoreCase)` | [comparison](../runtime/text-strings-regex-globalization.md#string-comparison) |
| CA1303 | Do not pass literals as localized parameters | Move text to resources, or disable the rule for non-localized apps | [strings](../runtime/text-strings-regex-globalization.md#formatting-and-interpolation) |
| CA2241 | Provide correct arguments to formatting methods | Match the placeholder count to the arguments | [strings](../runtime/text-strings-regex-globalization.md#formatting-and-interpolation) |
| CA2249 | Consider using String.Contains instead of String.IndexOf | `Contains(value)` | [strings](../runtime/text-strings-regex-globalization.md#string-comparison) |
| CA2251 | Use String.Equals over String.Compare | `string.Equals` | [comparison](../runtime/text-strings-regex-globalization.md#string-comparison) |
| CA1820 | Test for empty strings using string length | `s.Length == 0` or `string.IsNullOrEmpty` | [strings](../runtime/text-strings-regex-globalization.md#string-comparison) |
| CA2242 | Test for NaN correctly | `double.IsNaN(x)` | [numerics](../runtime/numerics-dates.md#decimal-and-floating-point) |

## Async, logging and reliability

| Code | Meaning | Typical fix | Detail |
|---|---|---|---|
| CA2007 | Do not directly await a Task | `ConfigureAwait(false)` in libraries; turn the rule off in ASP.NET Core apps and test projects | [ConfigureAwait](../language/async-and-iterators.md#configureawait) |
| CA2008 | Do not create tasks without passing a TaskScheduler | Pass `TaskScheduler.Default` or use `Task.Run` | [tasks](../runtime/async-threading-time.md#task-combinators) |
| CA2016 | Forward the CancellationToken parameter to methods that take one | Pass the token on | [cancellation](../language/async-and-iterators.md#cancellation) |
| CA1849 | Call async methods when in an async method | Use the `Async` overload and `await` it | [sync over async](../language/async-and-iterators.md#sync-over-async) |
| CA2012 | Use ValueTasks correctly | Await once; do not store or `.Result` an incomplete `ValueTask` | [ValueTask](../language/async-and-iterators.md#valuetask) |
| CA2250 | Use ThrowIfCancellationRequested | `token.ThrowIfCancellationRequested()` | [cancellation](../language/async-and-iterators.md#cancellation) |
| CA2261 | Do not use ConfigureAwaitOptions.SuppressThrowing with Task of T | Use the non-generic `Task` | [ConfigureAwait](../language/async-and-iterators.md#configureawait) |
| CA2000 | Dispose objects before losing scope | `using` or `await using` | [resources](../style/code-quality.md#resource-management) |
| CA1848 | Use the LoggerMessage delegates | `[LoggerMessage]` partial methods | [LoggerMessage](../runtime/logging-diagnostics-telemetry.md#loggermessage-source-generator) |
| CA2254 | Template should be a static expression | Constant template; pass values as arguments | [LoggerMessage](../runtime/logging-diagnostics-telemetry.md#loggermessage-source-generator) |
| CA2253 | Named placeholders should not be numeric values | Use `{OrderId}`, not `{0}` | [ILogger](../runtime/logging-diagnostics-telemetry.md#ilogger-basics) |
| CA1727 | Use PascalCase for named placeholders | `{OrderId}` not `{orderId}` | [ILogger](../runtime/logging-diagnostics-telemetry.md#ilogger-basics) |
| CA2023 | Invalid braces in message template | Balance `{` and `}`; escape literals | [ILogger](../runtime/logging-diagnostics-telemetry.md#ilogger-basics) |
| CA1873 | Avoid potentially expensive logging | Guard with `IsEnabled`, or use `[LoggerMessage]` | [LoggerMessage](../runtime/logging-diagnostics-telemetry.md#loggermessage-source-generator) |
| CA2013 | Do not use ReferenceEquals with value types | Use `==` or `Equals` | [equality](../language/operators-and-conversions.md#equality) |
| CA2014 | Do not use stackalloc in loops | Hoist it, or use `ArrayPool<T>` | [stackalloc](../runtime/memory-spans-performance.md#stackalloc-and-arraypool) |
| CA2017 | Parameter count mismatch | Match placeholders to arguments | [ILogger](../runtime/logging-diagnostics-telemetry.md#ilogger-basics) |
| CA2018 | The count argument to Buffer.BlockCopy should specify the number of bytes | Multiply by the element size | [spans](../runtime/memory-spans-performance.md#span-and-memory-rules) |
| CA2019 | ThreadStatic fields should not use inline initialization | Initialize lazily | [async and threads](../runtime/async-threading-time.md#asynclocal) |
| CA2021 | Do not call Enumerable.Cast or OfType with incompatible types | Fix the element type | [LINQ](../runtime/collections-and-linq.md#linq-operators-by-release) |
| CA2022 | Avoid inexact read with Stream.Read | `ReadExactly` or loop on the return value | [streams](../runtime/io-files-compression.md#stream-best-practices) |
| CA2245, CA2246 | Do not assign a property or symbol to itself or its member | Remove the self-assignment | [code quality](../style/code-quality.md) |
| CA2247 | TaskCompletionSource constructor argument should be TaskCreationOptions | Pass `TaskCreationOptions` | [TCS](../runtime/async-threading-time.md#taskcompletionsource) |
| CA2260 | Implement generic math interfaces correctly | Use the type itself as the type argument | [generic math](../language/generics.md#static-abstract-members-and-generic-math) |
| CA2263 | Prefer generic overload when type is known | `Enum.GetValues<T>()`, `Activator.CreateInstance<T>()` | [AOT enums](../aot/aot-friendly-patterns.md#enums-and-generics) |
| CA2264, CA2265 | Non-nullable passed to `ThrowIfNull`; Span compared to `null` or `default` | Remove the check, or test `IsEmpty` | [nullability](../language/nullability.md#guard-clauses) |
| CA2266, CA2267 | File-based program entry and directive checks | Start with `#!`; quote whitespace in directive values | [file-based apps](../language/program-structure.md#file-based-apps) |

## Performance

| Code | Meaning | Typical fix | Detail |
|---|---|---|---|
| CA1825 | Avoid zero-length array allocations | `Array.Empty<T>()` or `[]` | [collections](../language/collections-tuples-ranges.md#collection-expressions) |
| CA1826 | Use property instead of Linq Enumerable method | `Length`, `Count`, indexer instead of `First()`, `Last()` | [LINQ](../runtime/collections-and-linq.md#performance-tips) |
| CA1827, CA1829 | Count or LongCount where Any or Count property fits | `Any()`, `Count` or `Length` | [LINQ](../runtime/collections-and-linq.md#performance-tips) |
| CA1860 | Avoid using Enumerable.Any() extension method | `Count > 0` or `Length > 0` on collections | [LINQ](../runtime/collections-and-linq.md#performance-tips) |
| CA1836 | Prefer IsEmpty over Count when available | `IsEmpty` | [collections](../runtime/collections-and-linq.md#concurrent-collections) |
| CA1851 | Possible multiple enumerations of IEnumerable | Materialize once | [deferred execution](../runtime/collections-and-linq.md#deferred-execution-pitfalls) |
| CA1854 | Prefer TryGetValue | `dictionary.TryGetValue(key, out value)` | [collections](../runtime/collections-and-linq.md#list-dictionary-hashset-queue-stack) |
| CA1853, CA1864, CA1841 | Redundant `ContainsKey`; prefer `TryAdd`; prefer dictionary `Contains` methods | `Remove`, `TryAdd`, `ContainsKey` directly | [collections](../runtime/collections-and-linq.md#list-dictionary-hashset-queue-stack) |
| CA1868 | Unnecessary call to Contains for sets | Call `Add` or `Remove` directly | [collections](../runtime/collections-and-linq.md#list-dictionary-hashset-queue-stack) |
| CA1861 | Avoid constant arrays as arguments | `static readonly` array field | [allocations](../runtime/memory-spans-performance.md#avoiding-allocations) |
| CA1859 | Use concrete types when possible for improved performance | Declare `List<T>` or arrays for private fields and locals | [allocations](../runtime/memory-spans-performance.md#avoiding-allocations) |
| CA1845, CA1846 | Span-based `Concat`; `AsSpan` over `Substring` | `string.Concat(a.AsSpan(), ...)`, `AsSpan(start)` | [spans](../runtime/memory-spans-performance.md#span-and-memory-rules) |
| CA1831, CA1832, CA1833 | `AsSpan` over range indexers on strings and arrays | `AsSpan(range)` | [spans](../runtime/memory-spans-performance.md#span-and-memory-rules) |
| CA1834, CA1847 | `StringBuilder.Append(char)`; char literal lookup | Single-character overloads | [StringBuilder](../runtime/text-strings-regex-globalization.md#stringbuilder) |
| CA1830 | Prefer strongly-typed Append and Insert overloads on StringBuilder | No `ToString()` before `Append` | [StringBuilder](../runtime/text-strings-regex-globalization.md#stringbuilder) |
| CA1863 | Use CompositeFormat | Cache a `CompositeFormat` for repeated formats | [CompositeFormat](../runtime/memory-spans-performance.md#stringcreate-and-compositeformat) |
| CA1865, CA1866, CA1867 | Use the `char` overload | `StartsWith('x')` and similar | [strings](../runtime/text-strings-regex-globalization.md#string-comparison) |
| CA1858 | Use StartsWith instead of IndexOf | `StartsWith(value, comparison)` | [strings](../runtime/text-strings-regex-globalization.md#string-comparison) |
| CA1870 | Use a cached SearchValues instance | `static readonly SearchValues<char>` | [SearchValues](../runtime/memory-spans-performance.md#searchvalues) |
| CA1871 | Do not pass a nullable struct to ArgumentNullException.ThrowIfNull | Remove the call | [guard clauses](../language/nullability.md#guard-clauses) |
| CA1872 | Prefer Convert.ToHexString and ToHexStringLower | Replace `BitConverter.ToString` chains | [hex](../runtime/text-strings-regex-globalization.md#hex-and-base64url) |
| CA1850 | Prefer static HashData over ComputeHash | `SHA256.HashData(bytes)` | [hashing](../runtime/security-cryptography.md#hashing-and-hmac) |
| CA1869 | Cache and reuse JsonSerializerOptions instances | One static instance or a source-generated context | [JSON options](../runtime/json-serialization.md#basics-and-options) |
| CA1874, CA1875 | `Regex.IsMatch` and `Regex.Count` static helpers | Use them instead of `Match(...).Success` and `Matches(...).Count` | [Regex](../runtime/text-strings-regex-globalization.md#regex) |
| CA1835 | Prefer the Memory-based overloads for `ReadAsync` and `WriteAsync` | Pass `Memory<byte>` | [streams](../runtime/io-files-compression.md#stream-best-practices) |
| CA1844 | Provide memory-based overrides of async methods when subclassing Stream | Override the `Memory<byte>` overloads | [streams](../runtime/io-files-compression.md#stream-best-practices) |
| CA1837, CA1839, CA1840 | `Environment.ProcessId`, `ProcessPath`, `CurrentManagedThreadId` | Use the static members | [runtime](../runtime/sdk-tooling-testing.md) |
| CA1842, CA1843 | `WhenAll` or `WaitAll` with a single task | Await the task directly | [tasks](../runtime/async-threading-time.md#task-combinators) |
| CA1855 | Use `Span<T>.Clear()` instead of `Fill` with default | `Clear()` | [spans](../runtime/memory-spans-performance.md#span-and-memory-rules) |
| CA1856, CA1857 | `ConstantExpected` misuse or a constant needed for the parameter | Pass a literal or `const` | [attributes](../language/attributes-and-compiler-features.md#compiler-interpreted-attributes) |

## Interop and platform

| Code | Meaning | Typical fix | Detail |
|---|---|---|---|
| CA1416 | Validate platform compatibility | Guard with `OperatingSystem.Is*()` or annotate with `[SupportedOSPlatform]` | [platform checks](../runtime/interop-native.md#platform-checks) |
| CA1417 | Do not use `OutAttribute` on string parameters for P/Invokes | Remove `[Out]` | [LibraryImport](../runtime/interop-native.md#libraryimport) |
| CA1418 | Use valid platform string | Fix the platform name in the attribute | [platform checks](../runtime/interop-native.md#platform-checks) |
| CA1420, CA1422 | Runtime marshalling required while disabled; obsoleted platform API | Remove the dependency or enable marshalling | [marshalling](../runtime/interop-native.md#disableruntimemarshalling) |
| CA1838 | Avoid StringBuilder parameters for P/Invokes | Use `char[]` or spans | [marshalling](../runtime/interop-native.md#marshalling-rules) |
| CA1060, CA2101, CA5392, CA5393 | P/Invoke placement, string marshalling and search paths | Use `LibraryImport`, specify marshalling, restrict `DllImportSearchPath` | [interop](../runtime/interop-native.md#choosing-an-interop-mechanism) |

## Security (CA2xxx, CA3xxx, CA5xxx)

Most of these have no clean fix by suppression: redesign the data flow. Wider review: [../security-owasp.md](../security-owasp.md) and [../style/security.md](../style/security.md).

| Code | Meaning | Typical fix | Detail |
|---|---|---|---|
| CA2300, CA2301, CA2302 | Insecure `BinaryFormatter` use | Stop using it | [deprecations](../deprecations.md#serialization-and-remoting) |
| CA2305, CA2310, CA2315 | Insecure `LosFormatter`, `NetDataContractSerializer`, `ObjectStateFormatter` | Use `System.Text.Json` or `DataContractSerializer` | [deprecations](../deprecations.md#serialization-and-remoting) |
| CA2326, CA2327, CA2328, CA2329, CA2330 | `TypeNameHandling` other than `None`, insecure `JsonSerializerSettings` | Disable type names; deserialize to concrete types | [JSON strict mode](../runtime/json-serialization.md#strict-mode-and-untrusted-input) |
| CA2350, CA2351, CA2352, CA2353, CA2354, CA2355, CA2356, CA2361, CA2362 | `DataSet` or `DataTable` reading or deserializing untrusted data | Do not deserialize untrusted `DataSet`; use DTOs | [serialization](../style/security.md#serialization-and-untrusted-data) |
| CA3001, CA3002, CA3003, CA3004, CA3005, CA3006, CA3007, CA3008, CA3009, CA3010, CA3011, CA3012 | Review for SQL, XSS, path, information disclosure, LDAP, command, open redirect, XPath, XML, XAML, DLL, regex injection | Validate and encode input; parameterize | [secure coding](../style/security.md#input-validation) |
| CA3061 | Do not add schema by URL | Load schemas from trusted local sources | [secure coding](../style/security.md#input-validation) |
| CA3075, CA3076, CA3077 | Insecure DTD processing, XSLT script execution, XML reader or document design | `DtdProcessing.Prohibit`, `XmlResolver = null`, no XSLT script | [secure coding](../style/security.md#input-validation) |
| CA3147 | Mark verb handlers with ValidateAntiForgeryToken | `[ValidateAntiForgeryToken]` or global antiforgery filter | [antiforgery](../aspnetcore/security-auth.md#antiforgery) |
| CA5350, CA5351 | Weak or broken cryptographic algorithms | SHA-256 or stronger; AES-GCM | [crypto](../runtime/security-cryptography.md#ground-rules) |
| CA5358 | Unsafe cipher modes | AES-GCM or encrypt-then-MAC | [symmetric](../runtime/security-cryptography.md#symmetric-encryption) |
| CA5359 | Do not disable certificate validation | Trust a custom CA through the chain policy | [certificates](../runtime/security-cryptography.md#x509-certificates-and-pem) |
| CA5364, CA5397, CA5398, CA5386, CA5378 | Deprecated or hard-coded `SslProtocols`, `SecurityProtocolType`; disabled `ServicePointManager` protocols | `SslProtocols.None` and let the OS choose | [TLS](../runtime/networking-http.md#sslstream-and-tls) |
| CA5373, CA5379, CA5387, CA5388 | Obsolete or weak key derivation, or too few iterations | `Rfc2898DeriveBytes.Pbkdf2` with SHA-256 and a current iteration count | [password hashing](../runtime/security-cryptography.md#password-hashing) |
| CA5384, CA5385 | DSA used; RSA key too small | ECDSA or RSA of 2048 bits and more | [asymmetric](../runtime/security-cryptography.md#asymmetric-cryptography) |
| CA5389 | Archive item path added to the target path | Validate with `Path.GetFullPath` and a prefix check | [archives](../runtime/io-files-compression.md#zip-archives) |
| CA5390 | Do not hard-code encryption key | Key vault or secret store | [secrets](../runtime/security-cryptography.md#secrets-handling) |
| CA5391 | Use antiforgery tokens in ASP.NET Core MVC controllers | Antiforgery filter | [antiforgery](../aspnetcore/security-auth.md#antiforgery) |
| CA5382, CA5383 | Secure cookies in ASP.NET Core | `CookieSecurePolicy.Always` | [cookies](../aspnetcore/security-auth.md#cookies) |
| CA5394 | Do not use insecure randomness | `RandomNumberGenerator` for security values | [random](../runtime/security-cryptography.md#random-numbers) |
| CA5399, CA5400 | `HttpClient` certificate revocation check disabled | Keep revocation checking on | [certificates](../runtime/security-cryptography.md#x509-certificates-and-pem) |
| CA5401, CA5402 | `CreateEncryptor` with a non-default or default IV | Generate a random IV per message | [symmetric](../runtime/security-cryptography.md#symmetric-encryption) |
| CA5403 | Do not hard-code certificate | Load from a store or secret manager | [certificates](../runtime/security-cryptography.md#x509-certificates-and-pem) |
| CA5404, CA5405 | Token validation checks disabled or skipped | Validate issuer, audience, lifetime and signature | [JWT](../aspnetcore/security-auth.md#jwt-bearer) |

## IDE code-style rules

IDE rules run in the IDE by default; add `EnforceCodeStyleInBuild` and a severity to run them in `dotnet build`. This skill's style defaults: [../style/language-preferences.md](../style/language-preferences.md).

| Code | Meaning | Skill default or fix | Detail |
|---|---|---|---|
| IDE0005 | Remove unnecessary import | Delete the unused `using` | [using](../style/formatting.md#using-directives) |
| IDE0007 | Use `var` instead of explicit type | Off: explicit types are the default | [explicit types](../style/language-preferences.md#explicit-types-instead-of-var) |
| IDE0008 | Use explicit type instead of `var` | On: write the type, with target-typed `new()` | [explicit types](../style/language-preferences.md#explicit-types-instead-of-var) |
| IDE0010, IDE0072 | Add missing cases to switch statement or expression | Add the arms, or a `_` arm | [switch](../language/pattern-matching.md#switch-statements-and-expressions) |
| IDE0011 | Add braces | On: braces on every block | [braces](../style/formatting.md#braces) |
| IDE0016 | Use throw expression | `x ?? throw new ...` | [expressions](../language/expressions-and-lambdas.md#throw-expressions) |
| IDE0017 | Use object initializers | Initializer syntax | [initializers](../language/collections-tuples-ranges.md#object-initializers) |
| IDE0018 | Inline variable declaration | `out int value` inline | [style](../style/language-preferences.md#code-blocks-and-declarations) |
| IDE0019, IDE0020, IDE0038, IDE0260 | Use pattern matching instead of `as` or `is` plus cast | `is Type name` | [patterns](../style/language-preferences.md#pattern-matching-and-null-checking) |
| IDE0021, IDE0022, IDE0023, IDE0024, IDE0025, IDE0026, IDE0027, IDE0053, IDE0061 | Expression-bodied members, operators, accessors, lambdas, local functions | Per project style | [expression bodies](../style/language-preferences.md#expression-bodied-members) |
| IDE0028 | Use collection initializers | Prefer collection expressions | [collection expressions](../style/language-preferences.md#collection-expressions-and-initializers) |
| IDE0300, IDE0301, IDE0302, IDE0303, IDE0304, IDE0305, IDE0306 | Collection expression for array, empty, `stackalloc`, `Create()`, builder, fluent, `new` | Use `[ ... ]` | [collection expressions](../style/language-preferences.md#collection-expressions-and-initializers) |
| IDE0029, IDE0030, IDE0270 | Null check can be simplified | `??` or `??=` | [null idioms](../language/pattern-matching.md#null-idioms) |
| IDE0031 | Use null propagation | `?.` | [null operators](../language/nullability.md#null-operators) |
| IDE0032 | Use auto property | Auto property, or `field` in C# 14 | [field keyword](../language/members-and-properties.md#the-field-keyword) |
| IDE0036 | Order modifiers | `public static readonly` order per style | [modifiers](../style/language-preferences.md#modifiers) |
| IDE0040 | Add accessibility modifiers | Always write them | [modifiers](../style/language-preferences.md#modifiers) |
| IDE0041 | Use `is null` check | `is null`, `is not null` | [null checks](../style/language-preferences.md#pattern-matching-and-null-checking) |
| IDE0044 | Add readonly modifier | Mark never-reassigned fields `readonly` | [fields](../language/members-and-properties.md#fields) |
| IDE0045, IDE0046 | Use conditional expression for assignment or return | Per project style | [style](../style/language-preferences.md#expression-level-preferences) |
| IDE0051, IDE0052 | Remove unused or unread private member | Delete it | [style](../style/code-quality.md) |
| IDE0055 | Fix formatting | Run `dotnet format` | [formatting](../style/formatting.md#enforcement) |
| IDE0058 | Remove unused expression value | Assign to a discard `_ =` or use the result | [discards](../style/language-preferences.md#using-statements-locks-and-discards) |
| IDE0059 | Remove unnecessary value assignment | Delete the dead store | [style](../style/code-quality.md) |
| IDE0060 | Remove unused parameter | Delete it, or `_` for required signatures | [style](../style/language-preferences.md#fields-parameters-and-suppressions) |
| IDE0062 | Make local function `static` | `static` local function | [local functions](../language/members-and-properties.md#local-functions) |
| IDE0063 | Use simple `using` statement | `using var x = ...;` | [using](../language/statements-and-exceptions.md#using-statement-and-declaration) |
| IDE0065 | `using` directive placement | Outside the namespace | [using](../style/formatting.md#using-directives) |
| IDE0066 | Use switch expression | Switch expression | [switch](../language/pattern-matching.md#switch-statements-and-expressions) |
| IDE0073 | Use file header | Per project template | [file header](../style/formatting.md#file-header) |
| IDE0079 | Remove unnecessary suppression | Delete the stale `#pragma` or `SuppressMessage` | [suppression](#suppression) |
| IDE0090 | Simplify `new` expression | Target-typed `new()` | [target-typed new](../language/expressions-and-lambdas.md#target-typed-new-and-conditional) |
| IDE0130 | Namespace does not match folder structure | Move the file or the namespace | [namespaces](../language/program-structure.md#namespaces) |
| IDE0160, IDE0161 | Block-scoped or file-scoped namespace | File-scoped | [namespaces](../style/formatting.md#namespaces) |
| IDE0200 | Remove unnecessary lambda expression | Method group | [method groups](../language/expressions-and-lambdas.md#method-groups) |
| IDE0210, IDE0211 | Convert to top-level statements or `Program.Main` | Per app template | [top-level statements](../language/program-structure.md#top-level-statements) |
| IDE0230 | Use UTF-8 string literal | `"..."u8` for byte data | [UTF-8 literals](../language/strings-and-literals.md#utf-8-literals) |
| IDE0240, IDE0241 | Nullable directive is redundant or unnecessary | Delete it | [nullable context](../language/nullability.md#nullable-context) |
| IDE0250, IDE0251 | Struct or member can be `readonly` | Add `readonly` | [structs](../language/types-and-records.md#structs) |
| IDE0290 | Use primary constructor | Primary constructors for DI classes | [primary constructors](../language/types-and-records.md#primary-constructors) |
| IDE0320 | Make anonymous function `static` | `static` lambda | [closures](../language/expressions-and-lambdas.md#static-lambdas-and-closures) |
| IDE0330 | Prefer `System.Threading.Lock` | `Lock` type for new locks | [locks](../runtime/async-threading-time.md#locks-and-atomics) |
| IDE0340 | Use unbound generic type | `nameof(List<>)` | [nameof](../language/generics.md#nameof-on-unbound-generic-types) |
| IDE0350 | Use implicitly typed lambda | Drop parameter types | [lambdas](../language/expressions-and-lambdas.md#lambda-forms) |
| IDE0360 | Simplify property accessor | Per project style | [members](../language/members-and-properties.md#properties) |
| IDE0380 | Remove unnecessary `unsafe` modifier | Delete it | [unsafe](../language/memory-ref-and-unsafe.md#unsafe-code-and-pointers) |
| IDE0390, IDE0391 | Make method synchronous | Remove `async` when nothing awaits | [async](../language/async-and-iterators.md#sync-over-async) |
| IDE0410 | Use labeled jump statement | Labeled `break` or `continue` | [labeled jumps](../language/statements-and-exceptions.md#labeled-break-and-continue) |
| IDE1005 | Use conditional delegate call | `handler?.Invoke()` | [events](../language/members-and-properties.md#events) |
| IDE1006 | Naming styles | Follow the `.editorconfig` naming rules | [naming](../style/naming.md#how-the-editorconfig-defines-naming) |
| IDE2000 to IDE2006 | Blank-line and embedded-statement formatting (experimental) | Optional | [formatting](../style/formatting.md#blank-lines) |

## Suppression

- **Acceptable:** a documented false positive, a type created by reflection or DI (CA1812), test projects (CA1707, CA1062), generated code, or a design choice recorded with a reason.
- **Not acceptable:** silencing a security rule (CA2300 to CA5405), a nullable or async warning, or "to get a green build".
- **Narrowest scope first:** `[SuppressMessage("Category", "CA1812:...", Justification = "...")]` on the member, then a `#pragma warning disable CA1812` with a matching `restore`, then an `.editorconfig` entry scoped by folder, last a project-wide `NoWarn`.
- Always write the reason next to the suppression; IDE0079 reports suppressions that no longer fire.
- To turn a rule off for a whole file pattern: `dotnet_diagnostic.CA1707.severity = none` under the matching `[glob]` section.
- Obsolete APIs with custom ids (`SYSLIB0xxx`) are not silenced by `CS0618`; suppress the specific id only when no replacement exists: [../deprecations.md](../deprecations.md).

## Sources

- [Code analysis in .NET](https://learn.microsoft.com/en-us/dotnet/fundamentals/code-analysis/overview)
- [Configure code analysis rules](https://learn.microsoft.com/en-us/dotnet/fundamentals/code-analysis/configuration-options)
- [Code quality rules](https://learn.microsoft.com/en-us/dotnet/fundamentals/code-analysis/quality-rules/)
- [Code-style rules overview](https://learn.microsoft.com/en-us/dotnet/fundamentals/code-analysis/style-rules/)
- [How to suppress code analysis warnings](https://learn.microsoft.com/en-us/dotnet/fundamentals/code-analysis/suppress-warnings)
- [Analyzer releases and default severities](https://github.com/dotnet/sdk/blob/main/src/Microsoft.CodeAnalysis.NetAnalyzers/src/Microsoft.CodeAnalysis.NetAnalyzers/AnalyzerReleases.Shipped.md)
- [MSBuild properties for .NET SDK projects](https://learn.microsoft.com/en-us/dotnet/core/project-sdk/msbuild-props)

Verified against .NET SDK 11.0.100 documentation (C# 15, .NET 11) on 2026-12-02.
