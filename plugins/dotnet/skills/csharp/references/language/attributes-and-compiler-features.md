# Attributes and compiler features

Attributes and targets, caller info, compiler-interpreted attributes, interpolated string handlers, interceptors, source generators, partial members for generators.

Applies to: C# 1–15

## Contents

- [Attribute basics](#attribute-basics)
- [Custom attributes](#custom-attributes)
- [Caller info attributes](#caller-info-attributes)
- [Compiler-interpreted attributes](#compiler-interpreted-attributes)
- [Obsolete, Experimental and Conditional](#obsolete-experimental-and-conditional)
- [ModuleInitializer](#moduleinitializer)
- [OverloadResolutionPriority](#overloadresolutionpriority)
- [Interpolated string handlers](#interpolated-string-handlers)
- [Interceptors](#interceptors)
- [Source generators](#source-generators)
- [Partial members for generators](#partial-members-for-generators)
- [Pitfalls](#pitfalls)
- [Sources](#sources)

## Attribute basics

An attribute adds declarative metadata to an assembly, type, member, parameter or return value. The `Attribute` suffix is optional at the use site.

```csharp
[Obsolete("Use NewMethod.")]
[return: NotNull]
public string? OldMethod([DisallowNull] string? text) => text;

[assembly: InternalsVisibleTo("Contoso.Tests")]
```

| Target specifier | Applies to |
|---|---|
| `assembly:`, `module:` | assembly or module (top of a file) |
| `type:`, `method:`, `property:`, `field:`, `event:` | the named kind (default is the declaration it precedes) |
| `param:`, `return:`, `typevar:` | parameter, return value, type parameter |

- Arguments are compile-time constants: literals, `const` values, `typeof(...)`, `nameof(...)`, enum values, arrays of those, and constant interpolated strings (C# 10).
- Positional arguments come first, then named ones: `[AttributeUsage(AttributeTargets.Class, AllowMultiple = true)]`.
- On an auto-property, the attribute binds to the property; use `[field: NonSerialized]` (`C# 7.3`) for the compiler-generated backing field. Positional records use `property:`, `field:`, `param:`.
- `C# 9` Attributes may be applied to local functions (and their parameters and return values).
- On a type with a primary constructor the attribute binds to the type; use `[method: ...]` to target the constructor.
- Attributes on **lambdas** are visible to analyzers and reflection but do not run at invocation; `[Conditional]` is not allowed on a lambda
  ([expressions-and-lambdas.md](expressions-and-lambdas.md#natural-type-return-type-and-attributes)).
- Generic attributes (`C# 11`, `class Attr<T> : Attribute`) are covered in [generics.md](generics.md#generic-attributes).

## Custom attributes

```csharp
[AttributeUsage(AttributeTargets.Class | AttributeTargets.Method, AllowMultiple = false, Inherited = true)]
public sealed class AuditedAttribute : Attribute
{
    public AuditedAttribute(string category)
    {
        ArgumentException.ThrowIfNullOrWhiteSpace(category);
        Category = category;
    }

    public string Category { get; }

    public bool IncludePayload { get; init; }
}

[Audited("billing", IncludePayload = true)]
public sealed class InvoiceService
{
}

AuditedAttribute? audited = typeof(InvoiceService).GetCustomAttribute<AuditedAttribute>();
```

- Name the class `XxxAttribute`, make it `sealed` (faster lookup), and always add `[AttributeUsage]` with the narrowest targets.
- Defaults: `AttributeTargets.All`, `AllowMultiple = false`, `Inherited = true`.
- Constructor parameters carry required data; named properties carry optional data (use `init` or `set`).
- Reading attributes uses reflection; cache the result. Under Native AOT and trimming, reflection over attributes needs preserved metadata; prefer a source generator that reads them at build time.

## Caller info attributes

`System.Runtime.CompilerServices`. Apply to **optional parameters**; the compiler substitutes values as literals at the call site (obfuscation-safe, unlike stack traces). An explicit argument overrides them.

| Attribute | Value | Since |
|---|---|---|
| `[CallerMemberName]` | calling method, property or event name | 5 |
| `[CallerFilePath]` | full compile-time path of the source file | 5 |
| `[CallerLineNumber]` | line number of the call | 5 |
| `[CallerArgumentExpression("p")]` | the source text of the argument passed for parameter `p` | 10 |

```csharp
public static void Trace(
    string message,
    [CallerMemberName] string member = "",
    [CallerFilePath] string file = "",
    [CallerLineNumber] int line = 0)
{
    Console.WriteLine($"{Path.GetFileName(file)}:{line} {member}: {message}");
}

public static void Require(bool condition, [CallerArgumentExpression(nameof(condition))] string? expression = null)
{
    if (!condition)
    {
        throw new ArgumentException($"Condition failed: <{expression}>");
    }
}

Require(items.Count > 0);        // message: Condition failed: <items.Count > 0>
```

| `CallerMemberName` inside | Result |
|---|---|
| method, property, event | its name |
| constructor / static constructor | `.ctor` / `.cctor` |
| finalizer | `Finalize` |
| operator or conversion | generated name such as `op_Addition` |
| attribute constructor | the member the attribute is applied to |
| no containing member | the parameter's default value |

- The attributes do not make a parameter optional: you must give an explicit default.
- `CallerArgumentExpression` also works for the **receiver** of an extension member: `extension<T>(IEnumerable<T> sequence) { public IEnumerable<T> Sample(int n, [CallerArgumentExpression(nameof(sequence))] string? expr = null) ... }`.
- It powers `ArgumentNullException.ThrowIfNull` and friends, so you rarely pass `nameof(x)` any more.
- `[CallerFilePath]` embeds build-machine paths; builds with deterministic path mapping (`PathMap`) normalize them.
- `[CallerMemberName]` is the standard way to implement `INotifyPropertyChanged.OnPropertyChanged([CallerMemberName] string? name = null)`.

## Compiler-interpreted attributes

| Attribute | Purpose | Details |
|---|---|---|
| `[Conditional("SYMBOL")]` | remove calls when the symbol is undefined | `void` methods and attribute classes |
| `[Obsolete]`, `[Experimental]` | lifecycle signals | below |
| `[SetsRequiredMembers]` (`C# 11`) | a constructor sets every `required` member; callers need no initializer | the compiler trusts it; see [members-and-properties.md](members-and-properties.md#required-members) |
| `[ModuleInitializer]` (`C# 9`) | method run when the module loads | below |
| `[SkipLocalsInit]` (`C# 9`) | skip zeroing locals | [memory-ref-and-unsafe.md](memory-ref-and-unsafe.md#skiplocalsinit) |
| `[UnscopedRef]` | let a `ref` escape where `scoped` is implied | [memory-ref-and-unsafe.md](memory-ref-and-unsafe.md#ref-fields-scoped-and-unscopedref) |
| `[InlineArray(n)]` (`C# 12`) | inline array struct | [memory-ref-and-unsafe.md](memory-ref-and-unsafe.md#inline-arrays) |
| `[CollectionBuilder]` (`C# 12`) | collection expression factory | [collections-tuples-ranges.md](collections-tuples-ranges.md#collection-builders) |
| `[EnumeratorCancellation]` (`C# 8`) | token for an async iterator | [async-and-iterators.md](async-and-iterators.md#async-streams) |
| `[AsyncMethodBuilder]` (`C# 10` on methods) | custom async return type or builder | advanced; builder must expose `Create`, `Task`, `Start`, `SetResult`, `SetException`, `AwaitOnCompleted`, `AwaitUnsafeOnCompleted`, `SetStateMachine` |
| `[InterpolatedStringHandler]`, `[InterpolatedStringHandlerArgument]` (`C# 10`) | custom interpolation | below |
| `[OverloadResolutionPriority]` (`C# 13`) | overload tiebreaker | below |
| nullable attributes | null-state contracts | [nullability.md](nullability.md#nullable-attributes) |
| `[StringSyntax("regex")]` | tell tools the string's format | `StringSyntaxAttribute.Regex`, `Json`, `Uri`, `Xml`, `DateTimeFormat`, `CompositeFormat` |
| `[ConstantExpected]` | a parameter should receive a constant | analyzer-checked (CA1857) |

```csharp
public static Regex Build([StringSyntax(StringSyntaxAttribute.Regex)] string pattern) => new(pattern);
```

- `[StringSyntax]` on a parameter, field or property lets Visual Studio and C# Dev Kit validate and color JSON and regex content; a `// lang=json` or `// lang=regex` comment does the same for a declaration.
- `[ConstantExpected(Min = 0, Max = 64)]` documents that a hot-path parameter must be a compile-time constant (the JIT folds it); analyzers flag non-constants.

## Obsolete, Experimental and Conditional

```csharp
[Obsolete($"Use {nameof(NewMethod)} instead.", error: true)]
public void OldMethod()
{
}

[Obsolete("Replaced by Foo2.", DiagnosticId = "CONTOSO001", UrlFormat = "https://contoso.example/docs/{0}")]
public void Foo()
{
}

[Experimental("CONTOSO_EXP001")]                    // C# 12
public sealed class PreviewFeature
{
}

[Conditional("DEBUG")]
private static void DumpState()
{
}
```

- `Obsolete`: the first argument is shown in the diagnostic (use a constant interpolated string with `nameof`); `error: true` turns uses into compile errors. `DiagnosticId` and `UrlFormat` give the
  diagnostic its own ID and help link so consumers can suppress and look it up individually.
- `Experimental` (`C# 12`, `System.Diagnostics.CodeAnalysis`): the required diagnostic ID is reported at every use of the type, member or assembly; consumers opt in by suppressing that ID
  (`#pragma warning disable CONTOSO_EXP001` or `<NoWarn>`). The APIs may change or be removed.
- `Conditional` makes the compiler drop calls (and argument evaluation) when the symbol is undefined; the method must be `void` and in a class or struct. Several `[Conditional]` attributes are OR-ed.

## ModuleInitializer

`C# 9` `[ModuleInitializer]` marks a method the runtime calls when the module (assembly) loads, before any other code in it runs.

```csharp
internal static class StartupRegistration
{
    [ModuleInitializer]
    internal static void Register()
    {
        Registry.Add(typeof(StartupRegistration).Assembly);
    }
}
```

- The method must be `static`, parameterless, return `void`, be `internal` or `public`, not be generic, not sit in a generic class, and not be a local function.
- Multiple module initializers run in a deterministic but unspecified order.
- Intended for generators that need registration code and for one-time setup. In ordinary code use a static constructor or explicit initialization: module initializers run implicitly, are hard to test and
  slow startup if heavy.
- It runs when the module loads, not at process start: code that never touches the assembly never triggers it. Keep it tiny.

## OverloadResolutionPriority

`C# 13` For library authors adding a better overload without breaking source compatibility or creating ambiguity. Higher priority wins; all lower-priority applicable overloads are removed. Unattributed methods have priority 0.

```csharp
public sealed class Printer
{
    [OverloadResolutionPriority(1)]
    public void Print(params ReadOnlySpan<int> values) => Console.WriteLine("span");

    public void Print(params int[] values) => Console.WriteLine("array");
}

new Printer().Print(1, 2, 3);        // span
new Printer().Print([1, 2, 3]);      // span
```

- A last resort: prefer distinct names or clearer parameter types. It changes which method existing callers bind to when they recompile.
- Common use: add a `ReadOnlySpan<T>`/`params ReadOnlySpan<T>` overload beside an array overload.

## Interpolated string handlers

`C# 10` When an interpolated string converts to a parameter of a handler type, the compiler calls the handler's methods instead of `string.Format`. This lets an API skip formatting or avoid allocations
(`Debug.Assert`, `StringBuilder.Append($"...")`, `string.Create(provider, $"...")`).

```csharp
using System.Runtime.CompilerServices;
using System.Text;

[InterpolatedStringHandler]
public ref struct LogHandler
{
    private readonly StringBuilder? _text;

    public LogHandler(int literalLength, int formattedCount, Logger logger, out bool isEnabled)
    {
        isEnabled = logger.IsEnabled;                       // false: the compiler skips every Append call
        _text = isEnabled ? new StringBuilder(literalLength) : null;
    }

    public void AppendLiteral(string value) => _text?.Append(value);

    public void AppendFormatted<T>(T value) => _text?.Append(value);

    public override string ToString() => _text?.ToString() ?? string.Empty;
}

public sealed class Logger
{
    public bool IsEnabled { get; init; }

    public void Debug([InterpolatedStringHandlerArgument("")] ref LogHandler handler)
    {
        if (IsEnabled)
        {
            Console.WriteLine(handler.ToString());
        }
    }
}

logger.Debug($"Loaded {count} rows in {elapsed:g}");    // formatting work is skipped when disabled
```

| Handler shape | Rule |
|---|---|
| attribute | `[InterpolatedStringHandler]` on the type (often a `ref struct`) |
| constructor | `(int literalLength, int formattedCount)` plus the parameters named in `[InterpolatedStringHandlerArgument]`, optionally ending with `out bool` (skip the appends when it is false) |
| `AppendLiteral(string)` | called for each literal segment |
| `AppendFormatted<T>(T value[, int alignment][, string? format])` | called for each hole |
| `[InterpolatedStringHandlerArgument("")]` | passes the receiver (`this`) to the constructor; named arguments pass other parameters |

- Because a handler may skip holes, **expressions inside the hole may not run**; keep them side-effect free.
- `string`-typed targets use `DefaultInterpolatedStringHandler` automatically; handlers are for API authors, not application code.
- Handlers that return `bool` from `Append*` methods can stop evaluation when a buffer is full.

## Interceptors

An interceptor is a method that replaces a specific call at compile time. It exists for **source generators** that must rewrite calls in user code (for example to replace reflection with generated code), not for hand-written code.

| Aspect | Detail |
|---|---|
| status | introduced as an experimental preview with C# 12 (needed `InterceptorsPreviewNamespaces`); the Roslyn documentation states stable support in the .NET 9.0.2xx SDK and later |
| opt-in | the consuming project lists the allowed generated namespaces: `<InterceptorsNamespaces>$(InterceptorsNamespaces);MyLibrary.Generated</InterceptorsNamespaces>` (`InterceptorsPreviewNamespaces` is an accepted alias) |
| attribute | `[InterceptsLocation(int version, string data)]` on the interceptor method; `data` is an opaque, versioned location token |
| creation | generators call the compiler's `GetInterceptableLocation` API; do not hand-encode the token |

- Only ordinary member method calls can be intercepted: not constructors, delegates, properties, local functions or operators; not non-invocation uses (delegate conversion, address-of).
- An interceptor cannot be declared in a generic type at any nesting level; parameters and return types (including `this`) must match the intercepted method by type and ref kind (names, default values and `params` need not match).
- Two interceptors for one call, or a location that is not an explicit call, is a compile error. The interceptor must be accessible at the call site; file-local interceptors may target calls in other files.
- Intercepted code differs from what the source shows; debugging and code review need the generated output. Use sparingly and only from a generator, with the namespace opt-in documented.
- On SDKs before 9.0.2xx the opt-in property is `InterceptorsPreviewNamespaces`. The language version-history page still describes interceptors as the C# 12 preview, so check the SDK in use before relying on them.

## Source generators

A source generator is a compiler component that reads the compilation (syntax, semantics, additional files, analyzer config) and **adds** new source files. It cannot modify or delete existing source.

| Practice | Rule |
|---|---|
| API | write an incremental generator: implement `IIncrementalGenerator` (see the Roslyn incremental-generators cookbook) |
| project | a class library targeting `netstandard2.0` that references `Microsoft.CodeAnalysis.CSharp` with `PrivateAssets="all"`; set `IsRoslynComponent` and `EnforceExtendedAnalyzerRules` to `true`; ship under `analyzers/dotnet/cs` |
| consuming | `ProjectReference` with `OutputItemType="Analyzer" ReferenceOutputAssembly="false"` (or a NuGet package) |
| inspecting output | `<EmitCompilerGeneratedFiles>true</EmitCompilerGeneratedFiles>` with `CompilerGeneratedFilesOutputPath` writes the generated `.g.cs` files to disk |
| pipeline | keep models small and value-equatable (records, `ImmutableArray`); never hold `Compilation`, `ISymbol` or `SyntaxNode` in cached pipeline output; filter with `ForAttributeWithMetadataName` |
| generated code | start with `// <auto-generated/>`, add `#nullable enable` (generated files default to a disabled nullable context), mark types `partial`, use fully qualified names |

- Generators run inside the compiler (and the IDE), so they run with the user's privileges: load only generators from trusted sources.
- Generators cannot see each other's output and cannot change existing code; to extend a user type, require it to be `partial` and add members.
- Consuming generated code is ordinary: the generated types and members are part of the compilation, usable and visible to IntelliSense. Declare the user's side `partial` and keep attribute names stable.
- Prefer built-in generators over reflection and `Expression.Compile`: `[GeneratedRegex]`, `[LoggerMessage]`, `System.Text.Json` source generation (`JsonSerializerContext`), `[LibraryImport]` and the
  configuration-binding generator. They start faster and are Native AOT and trimming safe (see the AOT references).
- Report problems with a `DiagnosticDescriptor` and a stable ID; unit-test generators with `CSharpGeneratorDriver`.
- Hint names passed to `AddSource` must be unique per generator and are compared case-insensitively: `Order.g.cs` and
  `order.g.cs` collide, `AddSource` throws `ArgumentException`, and the generator fails with CS8785. Derive hint names
  from the fully qualified type name plus arity or another disambiguator.
- Mark each generated member: methods, properties and constructors get `[GeneratedCode("Tool", "version")]`,
  `[DebuggerNonUserCode]` and `[ExcludeFromCodeCoverage]`; events get `[GeneratedCode]` and `[ExcludeFromCodeCoverage]`,
  with `[DebuggerNonUserCode]` on their `add`/`remove` accessors; fields get `[GeneratedCode]` only. The other targets
  are not allowed (CS0592). A type the generator owns outright can carry them too, but never the generated half of a
  type the user also declares `partial`: attributes on any part apply to the whole type, so they would hide the user's
  own code from coverage and the debugger, and a user who already applied one gets CS0579 (duplicate attribute).
- A generator compiled against a newer Roslyn than the consuming compiler is not loaded (warning CS9057), and every
  partial member it would implement then fails with CS8795 (method), CS9248 (property) or CS9275 (constructor, event). Fix the first warning, not
  the errors; reference the `Microsoft.CodeAnalysis.CSharp` version of the oldest SDK the generator supports.

## Partial members for generators

Generators and humans split a member into a **declaring declaration** and an **implementing declaration** in different files.

| Member | Since | Notes |
|---|---|---|
| partial class, struct, interface | 2 | all parts `partial`, same assembly |
| partial method | 3 (void, private); `C# 9` extended: any accessibility, non-void return, `out` | extended partial methods **must** have an implementation |
| partial property and indexer | `C# 13` | one declaring (no body) and one implementing declaration; the implementing declaration cannot be an auto-property |
| partial constructor and event | `C# 14` | constructor initializer only on the implementing declaration; implementing event declares `add` and `remove` |

```csharp
public partial class Person
{
    [Observable]
    public partial string Name { get; set; }          // declaring declaration written by the user
}

// generated file
public partial class Person
{
    private string _name = string.Empty;

    public partial string Name
    {
        get => _name;
        set
        {
            if (_name != value)
            {
                _name = value;
                OnPropertyChanged();
            }
        }
    }
}
```

- Signatures of the two declarations must match; the compiler reports a missing implementation.
- Partial properties let generators implement a user-declared property; with the `field` keyword (C# 14) the user part can often stay a plain property instead.
- Details: [members-and-properties.md](members-and-properties.md#partial-members).

## Pitfalls

- An attribute argument must be a constant: `[Audited(Environment.MachineName)]` does not compile.
- `[Conditional]` removes the call **and** its argument evaluation; side effects in arguments vanish when the symbol is undefined.
- `[CallerMemberName]` inside a lambda reports the enclosing member, not the lambda.
- A hand-written `[InterceptsLocation]` token breaks when the file changes; only generators should create them.
- `[SetsRequiredMembers]` is trusted, not verified: a constructor that skips a required member compiles but breaks the guarantee.

## Sources

- https://learn.microsoft.com/en-us/dotnet/csharp/language-reference/attributes/general
- https://learn.microsoft.com/en-us/dotnet/csharp/language-reference/attributes/caller-information
- https://learn.microsoft.com/en-us/dotnet/csharp/language-reference/attributes/nullable-analysis
- https://learn.microsoft.com/en-us/dotnet/csharp/language-reference/tokens/interpolated
- https://learn.microsoft.com/en-us/dotnet/csharp/whats-new/csharp-version-history
- https://learn.microsoft.com/en-us/dotnet/csharp/whats-new/csharp-13
- https://learn.microsoft.com/en-us/dotnet/csharp/whats-new/csharp-14
- https://learn.microsoft.com/en-us/dotnet/csharp/roslyn-sdk/
- https://github.com/dotnet/roslyn/blob/main/docs/features/interceptors.md
- https://github.com/dotnet/roslyn/blob/main/docs/features/incremental-generators.cookbook.md
- https://github.com/dotnet/roslyn/blob/main/src/Compilers/Core/Portable/SourceGeneration/AdditionalSourcesCollection.cs
- https://github.com/dotnet/roslyn/blob/main/src/Compilers/CSharp/Portable/CSharpResources.resx
- https://github.com/dotnet/runtime/blob/main/src/libraries/System.Private.CoreLib/src/System/CodeDom/Compiler/GeneratedCodeAttribute.cs
- https://github.com/dotnet/runtime/blob/main/src/libraries/System.Private.CoreLib/src/System/Diagnostics/DebuggerNonUserCodeAttribute.cs
- https://github.com/dotnet/runtime/blob/main/src/libraries/System.Private.CoreLib/src/System/Diagnostics/CodeAnalysis/ExcludeFromCodeCoverageAttribute.cs

Verified against .NET SDK 11.0.100 documentation (C# 15, .NET 11) on 2026-12-02.
