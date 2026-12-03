# Program structure

Namespaces, using directives, implicit usings, top-level statements, `Main`, file-based apps, preprocessor directives, assembly attributes and `InternalsVisibleTo`.

Applies to: C# 1–15

## Contents

- [Namespaces](#namespaces)
- [Using directives](#using-directives)
- [Implicit usings](#implicit-usings)
- [Top-level statements](#top-level-statements)
- [Main signatures](#main-signatures)
- [File-based apps](#file-based-apps)
- [Preprocessor directives](#preprocessor-directives)
- [Assembly attributes and InternalsVisibleTo](#assembly-attributes-and-internalsvisibleto)
- [Pitfalls](#pitfalls)
- [Sources](#sources)

## Namespaces

`C# 10` A **file-scoped** namespace applies to the whole file and removes one indent level. One per file; it must precede all type declarations.

```csharp
namespace Contoso.Orders;

public sealed class OrderService
{
}
```

- Prefer file-scoped namespaces; use block namespaces only when one file must declare more than one namespace (rare, avoid).
- The namespace mirrors the folder path under the project root: root namespace (MSBuild `RootNamespace`, default the project name) plus folders.
- One public type per file, file named after the type.
- Types in a namespace are visible without qualification inside it and its children; `global::System.String` names a type from the global namespace when a name collides.
- `C# 11` `file` types (`file class Helper`) are visible only in their file: [types-and-records.md](types-and-records.md).
- Namespaces carry no accessibility; use `internal`/`public` on types.

## Using directives

| Form | Example | Since |
|---|---|---|
| namespace import | `using System.Text;` | 1 |
| alias | `using Json = System.Text.Json.JsonSerializer;` | 1 |
| static import | `using static System.Math;` (static members and nested types) | 6 |
| global | `global using System.Text;` | 10 |
| alias any type | `using Point = (int X, int Y);`, `using Matrix = int[,];` | 12 |

```csharp
global using System.Text;                          // C# 10: applies to every file in the compilation (put in one GlobalUsings.cs)
global using Json = System.Text.Json.JsonSerializer;

using System.Collections.Immutable;
using static System.Math;
using Coordinates = (double Latitude, double Longitude);   // C# 12: tuple alias
using Grid = int[,];                                       // array alias

namespace Contoso.Mapping;

public sealed class Locator
{
    public Coordinates Origin { get; } = (51.5, -0.12);
}
```

- Place `using` directives **outside** the namespace, `System` namespaces first, then others alphabetically, then aliases and statics (the style default; `.editorconfig` enforces it).
- `global using` must appear before other declarations; put them in one file (`GlobalUsings.cs`) or in the project file with `<Using Include="..." />`.
- Prefer a normal `using` over `global using` for namespaces used in a handful of files; global ones hide where a name comes from.
- A `using static` import brings members into scope (`Sqrt(2)`), which hurts readability when overused; keep to small, well-known sets (`Math`, `Console` in scripts).
- `C# 12` An alias can name tuples, arrays, pointers and other constructed types, not only named types. An alias is a compile-time name only: it does not create a new type, and
  tuple element names inside an alias are compile-time as always.
- Unused usings are removed by `dotnet format` and IDE0005.

## Implicit usings

`<ImplicitUsings>enable</ImplicitUsings>` (templates since .NET 6) makes the SDK generate a hidden `global using` file per project.

| SDK | Namespaces added |
|---|---|
| `Microsoft.NET.Sdk` | `System`, `System.Collections.Generic`, `System.IO`, `System.Linq`, `System.Net.Http`, `System.Threading`, `System.Threading.Tasks` |
| `Microsoft.NET.Sdk.Web` | the above plus ASP.NET Core and `Microsoft.Extensions.*` hosting namespaces |
| `Microsoft.NET.Sdk.Worker` | the base set plus `Microsoft.Extensions.*` configuration, DI, hosting and logging |

Adjust through MSBuild items:

```xml
<PropertyGroup>
    <ImplicitUsings>enable</ImplicitUsings>
</PropertyGroup>
<ItemGroup>
    <Using Include="System.Text.Json" />
    <Using Include="System.Math" Static="true" />
    <Using Include="System.Text.Json.JsonSerializer" Alias="Json" />
    <Using Remove="System.Net.Http" />
</ItemGroup>
```

- Set `ImplicitUsings` once in `Directory.Build.props`.
- Code copied between projects with different `ImplicitUsings` settings fails to compile; library code intended for NuGet reuse should list needed namespaces explicitly or the project must
  enable the same set.
- With implicit usings on, do not add duplicate `using System;` lines (IDE0005 flags them).

## Top-level statements

`C# 9` A file with statements outside a type becomes the entry point; the compiler generates `Program` and `<Main>$`. **One file per project** may use them.

```csharp
if (args.Length == 0)
{
    Console.Error.WriteLine("Usage: tool <file>");
    return 1;
}

await using Runner runner = new();
return await runner.RunAsync(args[0]);

internal sealed class Runner : IAsyncDisposable
{
    public Task<int> RunAsync(string path) => Task.FromResult(0);

    public ValueTask DisposeAsync() => ValueTask.CompletedTask;
}
```

- `args` is available; `await` is allowed (the generated `Main` is `async Task`/`Task<int>`); `return int` sets the exit code.
- Statements come first, then type declarations. Types declared after the statements are in the global namespace; put types that need a namespace in their own files.
- Local functions can be declared anywhere among the statements.
- Tests that need the entry point type (`WebApplicationFactory<Program>`) add `public partial class Program { }` in a file (or the project exposes it); ASP.NET Core 10 and later generate the public partial `Program` (analyzer ASP0027 flags a redundant declaration).
- Use for small tools, samples, minimal-API hosts and file-based apps. For larger CLIs with several commands, an explicit `Program` class with a `Main` that delegates to
  testable types is easier to unit-test.
- Variables declared at the top level are locals of the generated `Main`; they are **not** accessible from other types.

## Main signatures

| Signature | Notes |
|---|---|
| `static void Main()` / `static void Main(string[] args)` | exit code 0 |
| `static int Main(string[] args)` | returns the exit code |
| `static async Task Main(string[] args)` | `C# 7.1` async entry point |
| `static async Task<int> Main(string[] args)` | async with exit code |

- `Main` may be `public` or `private` (it is found by the compiler) and lives in any class; with several candidates set `<StartupObject>` or remove the extras.
- Do not return `async void` from `Main`.
- Exit codes: 0 success; non-zero failure. Return codes, do not call `Environment.Exit` from library or deep code.
- Do not combine top-level statements with an explicit `Main` in one project.

## File-based apps

`.NET 10 SDK` A single `.cs` file can be built, run and published without a project file. The SDK generates a virtual project from `#:` directives. (Commands below are for
the user; this skill never runs `dotnet build`, `publish`, `pack` or `restore`.)

```csharp
#!/usr/bin/env -S dotnet --
#:sdk Microsoft.NET.Sdk
#:property TargetFramework=net10.0
#:property PublishAot=false
#:package Spectre.Console@*
#:project ../Shared/Shared.csproj

using Spectre.Console;

AnsiConsole.MarkupLine("[green]Hello[/]");
```

```text
dotnet run app.cs                 # or: dotnet run --file app.cs, or: dotnet app.cs
dotnet run app.cs -- arg1 arg2    # arguments after --
dotnet build app.cs               # output under the temp directory unless --output or OutputPath is set
dotnet publish app.cs             # native AOT by default
dotnet pack app.cs                # PackAsTool=true by default
dotnet project convert app.cs     # copy to a directory with a generated .csproj
dotnet clean file-based-apps      # delete cached outputs (--days N sets the unused age, default 30)
```

| Directive | Purpose | Availability |
|---|---|---|
| `#:sdk Name[@version]` | SDK to use; default `Microsoft.NET.Sdk` (for example `Microsoft.NET.Sdk.Web`) | .NET 10 SDK |
| `#:property Name=Value` | MSBuild property; property functions and `$(ENV)` allowed | .NET 10 SDK |
| `#:package Id[@version]` | NuGet package; omit the version only with central package management in `Directory.Packages.props`, or write `@*` for latest | .NET 10 SDK |
| `#:project path` | reference another project file or directory | .NET 10 SDK |
| `#:include path` | add `.cs` (and other mapped files); literal paths, globs, MSBuild properties; included files cannot add top-level statements | .NET 11 and SDK 10.0.300 and later |
| `#:ref path` | reference another file-based app or library as a separate project (`#:property OutputType=Library` in the referenced file) | .NET 11 and later |
| quoted property values, item metadata (`Aliases=Shared`) on `#:package`/`#:project`/`#:ref` | for example `#:property AssemblyTitle="My App"` | .NET 11 and later |

- The compiler ignores any line starting with `#:` or `#!`; the build system parses `#:`. In a **project-based** compilation these directives produce warnings.
- Directives go at the top of the file; `#:sdk`, `#:property` and `#:package` may repeat across included files when the values match.
- Shebang: `#!/usr/bin/env -S dotnet --` (the `--` stops `dotnet` from consuming your arguments; `-S` splits the arguments; if `-S` is unsupported use `#!/usr/bin/env dotnet`).
  Use LF line endings and no BOM; `chmod +x app.cs`, then `./app.cs`.
- Defaults that differ from projects: `PublishAot=true` and `PackAsTool=true`; disable with `#:property PublishAot=false` and `#:property PackAsTool=false`.
- File-based apps inherit `Directory.Build.props`, `Directory.Build.targets`, `Directory.Packages.props`, `nuget.config` and `global.json` from parent directories. Keep them out of a `.csproj`'s folder tree.
  Concurrent runs of one file can collide on build outputs: build first, then `dotnet run app.cs --no-build`.
- Pipe code on stdin with `dotnet run -`; user secrets and launch profiles (`app.run.json`) are supported.
- .NET 11 adds `dotnet reference add|list|remove --file app.cs` (manages `#:project` and `#:ref`), `dotnet format app.cs`, and reuse of cached native AOT outputs for unchanged apps.
- Move to a project (`dotnet project convert`) when the app needs several source files (before `#:include`), tests or multi-targeting.
- Further SDK tooling: the runtime reference `runtime/sdk-tooling-testing.md`.

## Preprocessor directives

The compiler has no separate preprocessor and no macros. A directive occupies its own line.

| Directive | Use |
|---|---|
| `#if` / `#elif` / `#else` / `#endif` | conditional compilation on symbols (boolean only; `!`, `&&`, `||`, `==`, `!=`, parentheses) |
| `#define X` / `#undef X` | define a symbol for this file; must precede any code; no values |
| `#nullable ...` | nullable context ([nullability.md](nullability.md#nullable-context)) |
| `#pragma warning disable/restore CS1234` | scope a warning off and back on |
| `#region` / `#endregion` | editor folding; avoid: it hides structure that should be separate types |
| `#error text` / `#warning text` | user-defined diagnostics (CS1029, CS1030) |
| `#line ...` | remap reported positions (generated code) |

```csharp
#if NET6_0_OR_GREATER
    ArgumentNullException.ThrowIfNull(value);
#else
    if (value is null)
    {
        throw new ArgumentNullException(nameof(value));
    }
#endif
```

SDK-style projects predefine target-framework symbols:

| Target | Exact symbols | Range symbols |
|---|---|---|
| .NET 5 and later | `NET`, `NET11_0`, `NET10_0`, `NET9_0`, `NET8_0` ... `NET5_0` | `NET11_0_OR_GREATER` ... `NET5_0_OR_GREATER` |
| .NET Core | `NETCOREAPP`, `NETCOREAPP3_1` ... | `NETCOREAPP3_1_OR_GREATER` ... |
| .NET Standard | `NETSTANDARD`, `NETSTANDARD2_1`, `NETSTANDARD2_0` | `NETSTANDARD2_0_OR_GREATER` ... |
| .NET Framework | `NETFRAMEWORK`, `NET48`, `NET472` ... | `NET48_OR_GREATER` ... |
| OS-specific TFM only | `WINDOWS`, `MACOS`, `IOS`, `ANDROID`, `BROWSER`, `MACCATALYST`, `TVOS`, plus `[OS][version]` and `_OR_GREATER` forms | |

- Versionless symbols (`NET`, `NETCOREAPP`, `NETFRAMEWORK`) are defined for every version of that family; version-specific ones only for the target. `_OR_GREATER` symbols are defined for the
  target and every earlier version in the family.
- Also predefined: `DEBUG` and `TRACE` (from the configuration). Add your own with `<DefineConstants>$(DefineConstants);MY_FLAG</DefineConstants>`.
- Prefer `*_OR_GREATER` over exact symbols for feature gates in multi-targeted libraries.
- Prefer `[Conditional("DEBUG")]` on a `void` method over `#if` around call sites; the compiler removes the calls.
- `#error version` makes the compiler report CS8304 with the compiler and language versions (remove it afterwards).
- `#pragma warning disable` takes effect on the next line and lasts to the next `restore` or end of file. Always restore, name the specific IDs, and add a reason comment. Prefer `.editorconfig`
  severity or `[SuppressMessage]` with a justification for repeated suppressions.
- `#pragma warning disable format` / `restore format` stops Visual Studio formatting in a block.
- `#line (1, 1) - (5, 60) 10 "file.razor"`, `#line 200 "Special"`, `#line hidden` and `#line default` are for generators, not hand-written code.
- A `#region` cannot overlap an `#if` block but can be nested inside one (and the reverse).

## Assembly attributes and InternalsVisibleTo

Assembly-level attributes use the `assembly:` target and may appear in any file before the type declarations.

```csharp
using System.Reflection;
using System.Runtime.CompilerServices;

[assembly: InternalsVisibleTo("Contoso.Orders.Tests")]
[assembly: InternalsVisibleTo("DynamicProxyGenAssembly2")]     // mocking libraries that generate proxies (NSubstitute, Moq)
[assembly: AssemblyMetadata("RepositoryUrl", "https://example.com/repo")]
```

The SDK can generate the same attributes from MSBuild items, which keeps them in the project file:

```xml
<ItemGroup>
    <InternalsVisibleTo Include="Contoso.Orders.Tests" />
    <InternalsVisibleTo Include="DynamicProxyGenAssembly2" />
    <AssemblyAttribute Include="System.Reflection.AssemblyMetadataAttribute">
        <_Parameter1>RepositoryUrl</_Parameter1>
        <_Parameter2>https://example.com/repo</_Parameter2>
    </AssemblyAttribute>
</ItemGroup>
```

- SDK-style projects generate `AssemblyInfo` from properties (`Version`, `Company`, `Product`); do not also maintain a hand-written `AssemblyInfo.cs` with the same attributes (duplicate attribute errors) unless
  `GenerateAssemblyInfo` is `false`.
- Grant `InternalsVisibleTo` to test assemblies and, rarely, a sibling library; prefer testing through public API. A signed assembly needs the friend's full public key in the attribute.
- Other common assembly attributes: `[assembly: CLSCompliant(true)]`, `[assembly: SupportedOSPlatform("windows")]`, `[assembly: DisableRuntimeMarshalling]`, `[assembly: Experimental(...)]` on an experimental assembly
  (see [attributes-and-compiler-features.md](attributes-and-compiler-features.md)).

## Pitfalls

- A `global using` inside one file silently affects the whole project; centralize them.
- Changing `ImplicitUsings` or the namespace root breaks code that relied on generated imports.
- Two files with top-level statements in one project is an error.
- `#define` after the first line of code is an error (CS1032).
- `#if NET10_0` (exact) fails to match `net11.0`; use `NET10_0_OR_GREATER`.
- A `#pragma warning disable` without `restore` lasts to the end of the file; keep scopes narrow.
- `InternalsVisibleTo` for a tests assembly in a signed library without the key fails with a build error.
- `#:package` without a version fails unless central package management is configured.

## Sources

- https://learn.microsoft.com/en-us/dotnet/core/sdk/file-based-apps
- https://learn.microsoft.com/en-us/dotnet/csharp/language-reference/preprocessor-directives
- https://learn.microsoft.com/en-us/dotnet/csharp/whats-new/csharp-14
- https://learn.microsoft.com/en-us/dotnet/csharp/whats-new/csharp-version-history
- https://learn.microsoft.com/en-us/dotnet/csharp/language-reference/keywords/using-directive
- https://learn.microsoft.com/en-us/dotnet/csharp/language-reference/attributes/general
- https://learn.microsoft.com/en-us/dotnet/csharp/language-reference/compiler-messages/nullable-warnings

Verified against .NET SDK 11.0.100 documentation (C# 15, .NET 11) on 2026-12-02.
