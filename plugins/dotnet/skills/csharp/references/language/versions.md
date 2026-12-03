# C# language versions

Cross-file index of every C# version (1.0 to 15): features, release, shipping SDK or IDE, target-framework defaults, `LangVersion` rules.

Applies to: C# 1–15

## Contents

- [Default language version per TFM](#default-language-version-per-tfm)
- [LangVersion values](#langversion-values)
- [Check the effective version](#check-the-effective-version)
- [C# 15 on net10.0](#c-15-on-net100)
- [Feature index by version](#feature-index-by-version)
- [Sources](#sources)

## Default language version per TFM

The compiler picks the default from the target framework. The default is the newest version Microsoft supports for that TFM.

| Target | Default C# | Notes |
|---|---|---|
| `net11.0` | 15 | .NET 11 SDK 11.0.100 |
| `net10.0` | 14 | .NET 10 SDK 10.0.100 |
| `net9.0` | 13 | |
| `net8.0` | 12 | |
| `net7.0` | 11 | |
| `net6.0` | 10 | |
| `net5.0` | 9 | |
| `netcoreapp3.x`, `netstandard2.1` | 8 | default interface members, ranges, async streams need these runtimes |
| `netcoreapp2.x`, `netstandard2.0`, `netstandard1.x` | 7.3 | |
| .NET Framework (`net4x`) | 7.3 | all versions |

- A preview TFM with a matching preview language version uses that preview version.
- Multi-targeting: each TFM gets its own default; code shared across TFMs must stay within the lowest one, or sit behind `#if`.
- Visual Studio shows no language-version dropdown; change the TFM to change the default.
- Language features are not the whole story: many need runtime or library types (`Index`, `Range`, `IAsyncEnumerable<T>`,
  `System.Threading.Lock`, `UnionAttribute`). A newer `LangVersion` on an older TFM can compile yet fail at run time.

## LangVersion values

| Value | Meaning |
|---|---|
| omitted | the TFM default from the table above |
| `default` or `latestMajor` | latest major version of the installed compiler, ignoring the TFM |
| `latest` | latest released version of the installed compiler, including minor versions |
| `preview` | everything in the latest preview; may change before release |
| `15.0`, `14.0` ... `7.3`, `7`, `6` ... `3`, `ISO-2`/`2`, `ISO-1`/`1` | only that version's syntax and below |

- `LangVersion=default` is **not** the same as omitting it: a `net6.0` project with no value gets C# 10; with `default` it gets
  the installed compiler's newest major version.
- Do not set `latest` (Microsoft's warning): it changes from machine to machine, builds stop being reproducible, and it
  enables features whose runtime or library support the target may lack. `latestMajor`/`default` have the same TFM-blind flaw.
- If an override is unavoidable, pin an explicit number and set it once in `Directory.Build.props`:

```xml
<Project>
    <PropertyGroup>
        <LangVersion>13.0</LangVersion>
    </PropertyGroup>
</Project>
```

- Do not put one `Directory.Build.props` `LangVersion` over folders holding both C# and Visual Basic projects (version numbers differ).

## Check the effective version

- Add `#error version` (case sensitive) to a source file. The compiler reports CS8304 with the compiler version and the
  selected language version. Remove the line afterwards.
- Visual Studio: project properties, Build, Advanced pane shows the selected version (read-only when defaulted).
- The skill's project-info script reports the effective version per TFM without building.

## C# 15 on net10.0

Verified facts:

- Microsoft: "Using a C# language version newer than the version associated with your target TFM isn't supported."
  ([configure-language-version](https://learn.microsoft.com/dotnet/csharp/language-reference/configure-language-version))
- Microsoft: C# 15 "is supported only on .NET 11 and newer versions"; C# 14 only on .NET 10 and newer; C# 13 only on .NET 9
  and newer ([language-versioning](https://learn.microsoft.com/dotnet/csharp/language-reference/language-versioning)).
- C# 15 is the default for `net11.0` with SDK 11.0.100. Only the memory-safety preview needs `LangVersion=preview`.
- An SDK older than 11.0.100 does not know `15`.

What that means per C# 15 feature when `LangVersion=15` is forced on `net10.0`:

| Feature | Runtime types named | On net10.0 |
|---|---|---|
| Union types (`union`) | `System.Runtime.CompilerServices.UnionAttribute` and `IUnion`; the .NET 11 runtime ships them | needs a hand-declared copy of both types (unofficial polyfill) |
| Closed hierarchies (`closed`) | none | compiler-only; expected to compile; unsupported and untested |
| Collection expression arguments (`with(...)`) | none | same |
| Extension indexers | none | same |
| Labeled `break` / `continue` | none | same |
| Non-virtual static interface members | none | same (the feature targets runtimes without default interface members) |
| Memory-safety rules | `MemorySafetyRulesAttribute` | preview only (`LangVersion=preview` plus the `updated-memory-safety-rules` feature flag); never in production |

"Expected to compile" is an inference from the features naming no new runtime types, not a Microsoft guarantee. If a build
reports a missing well-known type, stop using that feature.

Rules for this skill:

1. **Never raise `LangVersion` yourself.** Not to `15`, `latest`, `latestMajor`, `default` or `preview`.
2. If the project **already** opted into C# 15 on a TFM below `net11.0`, compiler-only features (`closed`, `with(...)`,
   extension indexers, labeled `break`/`continue`, non-virtual static interface members) may be used. State in the answer
   that the combination is unsupported by Microsoft and untested.
3. Use `union` only when the target is `net11.0`, or the project already declares its own `UnionAttribute` and `IUnion`
   in `System.Runtime.CompilerServices`. Otherwise use the pre-C# 15 alternatives in
   [unions-and-closed-hierarchies.md](unions-and-closed-hierarchies.md).
4. A polyfill is unofficial: write it only when the user asks for it, mark it for removal when the project retargets to
   `net11.0`, and never ship it in a public library.
5. Never use the memory-safety preview syntax (`unsafe(expression)`, `safe`, pointer relaxations) unless `preview` is
   already set; see [memory-ref-and-unsafe.md](memory-ref-and-unsafe.md).

## Feature index by version

Format: feature, then the file that covers it. Query expressions and LINQ APIs belong to the runtime references, not this folder.

### C# 1.0 (Jan 2002, Visual Studio .NET 2002) and 1.2 (Apr 2003, Visual Studio .NET 2003)

- Classes, structs, interfaces, delegates: [types-and-records.md](types-and-records.md)
- Properties, events, methods: [members-and-properties.md](members-and-properties.md)
- Operators and expressions: [operators-and-conversions.md](operators-and-conversions.md)
- Statements, `foreach` disposing its enumerator (1.2): [statements-and-exceptions.md](statements-and-exceptions.md)
- Attributes: [attributes-and-compiler-features.md](attributes-and-compiler-features.md)

### C# 2.0 (Nov 2005, Visual Studio 2005)

- Generics, generic delegate variance: [generics.md](generics.md)
- Partial types, static classes: [types-and-records.md](types-and-records.md)
- Anonymous methods, method group conversions: [expressions-and-lambdas.md](expressions-and-lambdas.md)
- Nullable value types: [nullability.md](nullability.md)
- Iterators: [async-and-iterators.md](async-and-iterators.md)
- Separate accessor accessibility: [members-and-properties.md](members-and-properties.md)

### C# 3.0 (Nov 2007, Visual Studio 2008)

- Lambdas, expression trees, anonymous types, `var`: [expressions-and-lambdas.md](expressions-and-lambdas.md)
- Extension methods: [extension-members.md](extension-members.md)
- Auto-implemented properties, partial methods: [members-and-properties.md](members-and-properties.md)
- Object and collection initializers: [collections-tuples-ranges.md](collections-tuples-ranges.md)

### C# 4.0 (Apr 2010, Visual Studio 2010)

- Named and optional arguments: [members-and-properties.md](members-and-properties.md)
- Generic covariance and contravariance: [generics.md](generics.md)
- `dynamic`: [operators-and-conversions.md](operators-and-conversions.md)

### C# 5.0 (Aug 2012, Visual Studio 2012)

- `async` and `await`: [async-and-iterators.md](async-and-iterators.md)
- Caller info attributes: [attributes-and-compiler-features.md](attributes-and-compiler-features.md)

### C# 6.0 (Jul 2015, Visual Studio 2015, Roslyn)

- `using static`: [program-structure.md](program-structure.md)
- Exception filters, `await` in `catch`/`finally`: [statements-and-exceptions.md](statements-and-exceptions.md)
- Auto-property initializers, getter-only auto-properties, expression-bodied members: [members-and-properties.md](members-and-properties.md)
- Null-conditional operators: [nullability.md](nullability.md)
- String interpolation: [strings-and-literals.md](strings-and-literals.md)
- `nameof`: [expressions-and-lambdas.md](expressions-and-lambdas.md)
- Index initializers: [collections-tuples-ranges.md](collections-tuples-ranges.md)

### C# 7.0 (Mar 2017, Visual Studio 2017)

- Pattern matching (`is` patterns, `case` patterns), discards: [pattern-matching.md](pattern-matching.md)
- Tuples and deconstruction: [collections-tuples-ranges.md](collections-tuples-ranges.md)
- `out` variables, local functions, expanded expression-bodied members: [members-and-properties.md](members-and-properties.md)
- Ref locals and ref returns: [memory-ref-and-unsafe.md](memory-ref-and-unsafe.md)
- Binary literals, digit separators: [strings-and-literals.md](strings-and-literals.md)
- Throw expressions: [expressions-and-lambdas.md](expressions-and-lambdas.md)

### C# 7.1 (Aug 2017, Visual Studio 2017 15.3), 7.2 (Nov 2017, 15.5), 7.3 (May 2018, 15.7)

- `LangVersion` selection (7.1): this file
- `async Main` (7.1): [program-structure.md](program-structure.md)
- `default` literal (7.1): [expressions-and-lambdas.md](expressions-and-lambdas.md)
- Inferred tuple names (7.1), tuple `==` (7.3): [collections-tuples-ranges.md](collections-tuples-ranges.md)
- Pattern matching on generic type parameters (7.1): [pattern-matching.md](pattern-matching.md)
- `readonly struct`, `private protected` (7.2): [types-and-records.md](types-and-records.md)
- `in`, `ref readonly` returns, `ref struct`, conditional `ref`, `stackalloc` initializers, `fixed` pattern, ref reassignment (7.2/7.3): [memory-ref-and-unsafe.md](memory-ref-and-unsafe.md)
- Non-trailing named arguments (7.2): [members-and-properties.md](members-and-properties.md)
- Leading underscores in numeric literals (7.2): [strings-and-literals.md](strings-and-literals.md)
- `unmanaged`, `Enum`, `Delegate` constraints (7.3): [generics.md](generics.md)
- Attributes on auto-property backing fields (7.3): [attributes-and-compiler-features.md](attributes-and-compiler-features.md)

### C# 8.0 (Sep 2019, Visual Studio 2019 16.3, .NET Core 3.0)

- Nullable reference types, `??=`: [nullability.md](nullability.md)
- Switch expressions, property/tuple/positional patterns: [pattern-matching.md](pattern-matching.md)
- Default interface members, readonly members: [types-and-records.md](types-and-records.md)
- Static local functions: [members-and-properties.md](members-and-properties.md)
- `using` declarations: [statements-and-exceptions.md](statements-and-exceptions.md)
- Async streams: [async-and-iterators.md](async-and-iterators.md)
- Indices and ranges: [collections-tuples-ranges.md](collections-tuples-ranges.md)
- Unmanaged constructed types: [generics.md](generics.md)
- Disposable ref structs, nested `stackalloc`: [memory-ref-and-unsafe.md](memory-ref-and-unsafe.md)
- Parameter shadowing in lambdas: [expressions-and-lambdas.md](expressions-and-lambdas.md)
- `@$` interpolated verbatim strings: [strings-and-literals.md](strings-and-literals.md)

### C# 9.0 (Nov 2020, Visual Studio 2019 16.8, .NET 5)

- Records, covariant returns: [types-and-records.md](types-and-records.md)
- `init` setters, extended partial methods: [members-and-properties.md](members-and-properties.md)
- Top-level statements: [program-structure.md](program-structure.md)
- Relational, logical, type, parenthesized patterns, `is not null`: [pattern-matching.md](pattern-matching.md)
- Target-typed `new` and conditional, static anonymous functions, lambda discards: [expressions-and-lambdas.md](expressions-and-lambdas.md)
- Extension `GetEnumerator`: [statements-and-exceptions.md](statements-and-exceptions.md)
- `nint`/`nuint`, function pointers, `SkipLocalsInit`: [memory-ref-and-unsafe.md](memory-ref-and-unsafe.md)
- Module initializers, attributes on local functions: [attributes-and-compiler-features.md](attributes-and-compiler-features.md)

### C# 10 (Nov 2021, Visual Studio 2022 17.0, .NET 6)

- Record structs, struct parameterless constructors and field initializers, `with` on structs, sealed record `ToString`: [types-and-records.md](types-and-records.md)
- `global using`, file-scoped namespaces, `#line` format: [program-structure.md](program-structure.md)
- Extended property patterns: [pattern-matching.md](pattern-matching.md)
- Lambda natural type, return type, attributes: [expressions-and-lambdas.md](expressions-and-lambdas.md)
- Interpolated string handlers, `const` interpolated strings: [strings-and-literals.md](strings-and-literals.md)
- Mixed declaration and assignment in deconstruction: [collections-tuples-ranges.md](collections-tuples-ranges.md)
- `AsyncMethodBuilder` on methods: [async-and-iterators.md](async-and-iterators.md)
- `CallerArgumentExpression`: [attributes-and-compiler-features.md](attributes-and-compiler-features.md)

### C# 11 (Nov 2022, Visual Studio 2022 17.4, .NET 7)

- Static abstract and virtual interface members: [types-and-records.md](types-and-records.md), [generics.md](generics.md)
- Generic math, generic attributes: [generics.md](generics.md)
- Checked user-defined operators, relaxed shift, `>>>`: [operators-and-conversions.md](operators-and-conversions.md)
- List patterns, `Span<char>` pattern on a constant string: [pattern-matching.md](pattern-matching.md)
- File-local types, auto-default structs: [types-and-records.md](types-and-records.md)
- `required` members: [members-and-properties.md](members-and-properties.md)
- Raw string literals, UTF-8 literals, newlines in interpolations: [strings-and-literals.md](strings-and-literals.md)
- Extended `nameof` scope, improved method group conversion: [expressions-and-lambdas.md](expressions-and-lambdas.md)
- `ref` fields, `scoped`, `nint`/`nuint` aliases: [memory-ref-and-unsafe.md](memory-ref-and-unsafe.md)

### C# 12 (Nov 2023, Visual Studio 2022 17.8, .NET 8 SDK)

- Primary constructors: [types-and-records.md](types-and-records.md)
- Collection expressions: [collections-tuples-ranges.md](collections-tuples-ranges.md)
- Inline arrays, `ref readonly` parameters: [memory-ref-and-unsafe.md](memory-ref-and-unsafe.md)
- Default parameter values in lambdas: [expressions-and-lambdas.md](expressions-and-lambdas.md)
- Alias any type: [program-structure.md](program-structure.md)
- `Experimental` attribute: [attributes-and-compiler-features.md](attributes-and-compiler-features.md)
- Interceptors: shipped as an experimental preview in C# 12 (opt-in `InterceptorsPreviewNamespaces`); the Roslyn documentation states stable support from the
  .NET 9.0.2xx SDK via `InterceptorsNamespaces`, with `InterceptorsPreviewNamespaces` kept as an alias. The language version-history page still describes only the
  preview. Generator-only feature: [attributes-and-compiler-features.md](attributes-and-compiler-features.md#interceptors)

### C# 13 (Nov 2024, Visual Studio 2022 17.12, .NET 9 SDK)

- `params` collections, partial properties and indexers, `OverloadResolutionPriority`: [members-and-properties.md](members-and-properties.md)
- `System.Threading.Lock` in `lock`: [statements-and-exceptions.md](statements-and-exceptions.md)
- `\e` escape: [strings-and-literals.md](strings-and-literals.md)
- Method group natural type improvements: [expressions-and-lambdas.md](expressions-and-lambdas.md)
- `^` index in object initializers: [collections-tuples-ranges.md](collections-tuples-ranges.md)
- `ref` locals and `unsafe` in iterators and async, `ref struct` interfaces: [memory-ref-and-unsafe.md](memory-ref-and-unsafe.md)
- `allows ref struct`: [generics.md](generics.md)
- `field` keyword (preview in 13): [members-and-properties.md](members-and-properties.md)

### C# 14 (Nov 2025, Visual Studio 2026, .NET 10 SDK 10.0.100)

- Extension members (`extension` blocks): [extension-members.md](extension-members.md)
- `field` keyword, partial events and constructors: [members-and-properties.md](members-and-properties.md)
- User-defined compound assignment and instance `++`/`--`: [operators-and-conversions.md](operators-and-conversions.md)
- `nameof` on unbound generic types: [generics.md](generics.md)
- Null-conditional assignment: [nullability.md](nullability.md)
- Implicit `Span<T>`/`ReadOnlySpan<T>` conversions: [memory-ref-and-unsafe.md](memory-ref-and-unsafe.md)
- Modifiers on simple lambda parameters: [expressions-and-lambdas.md](expressions-and-lambdas.md)
- File-based app preprocessor directives: [program-structure.md](program-structure.md)

### C# 15 (Nov 2026, .NET 11 SDK 11.0.100, Visual Studio 2026)

- Union types: [unions-and-closed-hierarchies.md](unions-and-closed-hierarchies.md)
- Closed hierarchies: [unions-and-closed-hierarchies.md](unions-and-closed-hierarchies.md)
- Extension indexers: [extension-members.md](extension-members.md)
- Collection expression arguments (`with(...)`): [collections-tuples-ranges.md](collections-tuples-ranges.md)
- Labeled `break` and `continue`: [statements-and-exceptions.md](statements-and-exceptions.md)
- Non-virtual static interface members on older runtimes: [types-and-records.md](types-and-records.md)
- Memory safety (preview only): [memory-ref-and-unsafe.md](memory-ref-and-unsafe.md)
- Related SDK feature, not a language feature: file-based apps gain `#:include` (also in SDK 10.0.300), `#:ref`, quoted `#:property` values,
  item metadata on `#:package`/`#:project`/`#:ref`, `dotnet reference` and `dotnet format app.cs` in .NET 11: [program-structure.md](program-structure.md#file-based-apps)

## Sources

- https://learn.microsoft.com/en-us/dotnet/csharp/whats-new/csharp-version-history
- https://learn.microsoft.com/en-us/dotnet/csharp/language-reference/language-versioning
- https://learn.microsoft.com/en-us/dotnet/csharp/language-reference/configure-language-version
- https://learn.microsoft.com/en-us/dotnet/csharp/whats-new/csharp-15
- https://learn.microsoft.com/en-us/dotnet/csharp/whats-new/csharp-14
- https://learn.microsoft.com/en-us/dotnet/csharp/whats-new/csharp-13
- https://learn.microsoft.com/en-us/dotnet/core/sdk/file-based-apps
- https://github.com/dotnet/roslyn/blob/main/docs/features/interceptors.md

Verified against .NET SDK 11.0.100 documentation (C# 15, .NET 11) on 2026-12-02.
