# Naming and namespace derivation

How a layered build derives RootNamespace, AssemblyName and PackageId from the project name, prefix and suffix properties, and how to override the namespace per folder.

Applies to: .NET SDK 8–10+ (MSBuild)

## Contents

- [The model](#the-model)
- [Inputs and outputs](#inputs-and-outputs)
- [The derivation file](#the-derivation-file)
- [Stripping suffixes](#stripping-suffixes)
- [Overriding the namespace per folder](#overriding-the-namespace-per-folder)
- [Why the csproj is too late](#why-the-csproj-is-too-late)
- [InternalsVisibleTo and prefixes](#internalsvisibleto-and-prefixes)
- [Renaming the prefix](#renaming-the-prefix)
- [Side effects of RootNamespace](#side-effects-of-rootnamespace)
- [Build-performance notes](#build-performance-notes)
- [Prefer and avoid](#prefer-and-avoid)
- [Sources](#sources)

## The model

One rule, written once: package id = assembly name = root namespace prefix + project name. The csproj names the project (file name) and nothing else;
folders and the hook file compute the rest. A project called `MyProduct.Storage.Sql` in a repository with prefix `Contoso.` becomes assembly and package
`Contoso.MyProduct.Storage.Sql`, and its namespace is `Contoso.MyProduct.Storage.Sql` unless a folder says the family shares one.

Why derive: renaming the company prefix, adding a suffix for a fork or changing a shared namespace is one edit, and a new project needs no naming
properties at all.

## Inputs and outputs

| Property | Role | Set in |
|---|---|---|
| `RootNamespacePrefix`, `RootNamespaceSuffix` | Wrap the namespace source name | Root `Directory.Build.props`, default-if-unset |
| `AssemblyNamePrefix`, `AssemblyNameSuffix` | Wrap the project name for the assembly | Root `Directory.Build.props`; default to the namespace values |
| `MSBuildProjectName` | File name without extension (reserved) | MSBuild |
| `MSBuildProjectNameForNamespace` | The name the namespace is derived from; defaults to the project name | A `Directory.Build.props` that overrides it, else the derivation file |
| `RootNamespace` | Prefix + namespace name (suffix-stripped) + suffix | Derivation file, only when empty |
| `AssemblyName` | Prefix + project name + suffix | Derivation file, only when empty |
| `PackageId` | The assembly name | Derivation file, only when empty |

Verified on SDK 10.0.401 with the root templates: project `MyProduct.Storage.Sql` under a folder that sets
`MSBuildProjectNameForNamespace` to `MyProduct` evaluates to `RootNamespace=Contoso.MyProduct`, `AssemblyName=Contoso.MyProduct.Storage.Sql`, `PackageId=Contoso.MyProduct.Storage.Sql`. The family
override changes the **namespace only**; the assembly name always follows the project name.

## The derivation file

Register it on `CustomAfterMicrosoftCommonProps` (see [evaluation-and-import-order.md](evaluation-and-import-order.md)): that hook runs after
the whole `Directory.Build.props` chain, so folder overrides are visible, and before the project body, so everything the SDK consumes later sees the result.

```xml
<Project>
	<PropertyGroup Label="Namespace source name">
		<MSBuildProjectNameForNamespace Condition=" '$(MSBuildProjectNameForNamespace)' == '' ">$(MSBuildProjectName)</MSBuildProjectNameForNamespace>
	</PropertyGroup>
	<PropertyGroup Label="Derived names">
		<RootNamespace Condition=" '$(RootNamespace)' == '' ">$(RootNamespacePrefix)$(MSBuildProjectNameForNamespace)$(RootNamespaceSuffix)</RootNamespace>
		<AssemblyName Condition=" '$(AssemblyName)' == '' ">$(AssemblyNamePrefix)$(MSBuildProjectName)$(AssemblyNameSuffix)</AssemblyName>
		<PackageId Condition=" '$(PackageId)' == '' ">$(AssemblyName)</PackageId>
	</PropertyGroup>
</Project>
```

The `== ''` guards let a command-line value or an earlier file win. The full file, with suffix stripping and the generated-import line, is
[../assets/templates/root/build/AfterMicrosoftCommonProps.props.template](../assets/templates/root/build/AfterMicrosoftCommonProps.props.template).

## Stripping suffixes

Test projects and contract projects usually share the namespace of the code they belong to: `MyProduct.Core.Tests` and `MyProduct.Core.Abstractions` both use `MyProduct.Core`.

```xml
<!-- WHY Substring: TrimEnd('.Tests') removes a set of characters, not a suffix, and turned MyProduct.Tests into MyProduc. 6 is the length of .Tests. -->
<MSBuildProjectNameForNamespace Condition=" $(MSBuildProjectNameForNamespace.EndsWith('.Tests')) ">$(MSBuildProjectNameForNamespace.Substring(0, $([MSBuild]::Subtract($(MSBuildProjectNameForNamespace.Length), 6))))</MSBuildProjectNameForNamespace>
```

| Technique | Example | Verified result |
|---|---|---|
| One group per suffix, longest chain first | `.Tests` group, then `.Abstractions` group | `Foo.Abstractions.Tests` becomes `Foo.Abstractions` becomes `Foo` |
| One anchored regex | `$([System.Text.RegularExpressions.Regex]::Replace('$(N)', '(\.Tests\|\.Abstractions)+$', ''))` | `Foo.Abstractions.Tests` and `Foo.Tests.Abstractions` give `Foo`; `Foo.Testsuite` and `Tests` are unchanged |
| `TrimEnd` | `$(N.TrimEnd('.Tests'))` | Wrong: `MyProduct.Tests` gives `MyProduc` |

Use one `PropertyGroup` per suffix when readers must follow the order; use the regex when the suffix list grows. Both are cheap.
Apply suffix stripping to the namespace source name only; the assembly name keeps `.Tests` and `.Abstractions` so assemblies stay distinct.

## Overriding the namespace per folder

A family of projects often shares one namespace, or a project name has a part (an infix) that the suffix rules cannot reach. Override
`MSBuildProjectNameForNamespace` in a `Directory.Build.props` for the folder, **never** by assigning `RootNamespace` in each csproj:

```xml
<!-- src/Notifications/Directory.Build.props -->
<Project>
	<Import Project="$([MSBuild]::GetPathOfFileAbove('Directory.Build.props', '$(MSBuildThisFileDirectory)../'))" />

	<!-- Every adapter shares Contoso.MyProduct.Notifications; the vendor in the project name is an internal detail. -->
	<PropertyGroup>
		<MSBuildProjectNameForNamespace>MyProduct.Notifications</MSBuildProjectNameForNamespace>
	</PropertyGroup>
</Project>
```

| Situation | Override |
|---|---|
| Whole product shares one namespace | `MyProduct` in the product folder's props |
| A family of adapters per vendor | `MyProduct.Notifications` in the family folder |
| An infix in the name (`MyProduct.Data.TestingKit` should use `MyProduct.Data.Testing`) | The exact namespace name, in that project's folder |
| One child that must not follow its siblings | `Condition=" '$(MSBuildProjectName)' != 'MyProduct.Workers.Jobs' "` on the shared group |
| Test projects that mirror production | The same override in the matching test folder, so `.Tests` stripping leaves the same name |

Rules: assign unconditionally (the root default is already set, see [directory-build-layering.md](directory-build-layering.md)); one override per folder; a
sub-family that differs gets its own nested file; say in a comment what the override drops from the name. The `.Tests`/`.Abstractions` stripping still runs on the override.

## Why the csproj is too late

The derivation runs before the project body. Verified on SDK 10.0.401:

| In the csproj body | Result |
|---|---|
| `MSBuildProjectNameForNamespace` = `Foo` | Ignored; `RootNamespace` stays `Contoso.<ProjectName>` |
| `AssemblyName` = `Custom.Asm` | `AssemblyName` is `Custom.Asm`, but `PackageId` stays `Contoso.<ProjectName>` (stale) |
| `RootNamespace` = `Explicit` | Works, and bypasses prefix, suffix and stripping |

So: never set `AssemblyName` or `PackageId` in a csproj in a layered build. If one project truly needs a different assembly name, set `AssemblyName` in a
`Directory.Build.props` in its own folder: the derivation keeps a value that is already set, and `PackageId` then follows it. An explicit `RootNamespace` in a csproj still
works but defeats the single rule; architecture tests can pin the derived names (see [test-projects.md](test-projects.md)).

## InternalsVisibleTo and prefixes

`InternalsVisibleTo` items grant friend assemblies by assembly name; the SDK turns each into an attribute (the `InternalsVisibleTo` item with optional `PublicKey`
metadata, switch `GenerateInternalsVisibleToAttributes`; verified in the SDK targets). Build the name from the same prefix and suffix properties as the derivation, so a prefix
change cannot break the grant:

```xml
<ItemGroup>
	<InternalsVisibleTo Include="$(AssemblyNamePrefix)MyProduct.Core.Tests$(AssemblyNameSuffix)" />
</ItemGroup>
```

Give a project a grant only when its tests need internals; say in a comment when a project deliberately has none (tests then see what a host sees). Signed assemblies add the
public key through `PublicKey` metadata or the `PublicKey` property.

## Renaming the prefix

Change only `RootNamespacePrefix` (and `AssemblyNamePrefix` if it was set separately) in the root props. Everything derived follows:
assembly names, package ids, default namespaces for new files and the `InternalsVisibleTo` names built from the properties. What does **not** follow: namespaces typed in source
files, global `Using` items that name a namespace (see [usings-and-transitive-build-files.md](usings-and-transitive-build-files.md)), documentation and external consumers of the old package id. A
rename is a one-line build change and a repository-wide source change; plan them together.

## Side effects of RootNamespace

`RootNamespace` is not only a name for new files. The SDK builds manifest resource names for embedded resources from it plus the folder path, so changing a namespace changes the
resource names that `ResourceManager` looks up; a resx-backed class generated under a new namespace needs its base name to match. After a namespace change, run the tests
that load embedded resources. A family namespace override changes resource names for every project in the family.

## Build-performance notes

- The derivation is a handful of string operations per evaluation; its cost is negligible next to file-system globs.
- A **rename is a full rebuild**: assembly name, namespace and package id feed compiler inputs, generated assembly info and every dependent's references, so nothing
  is up to date afterwards. Batch the rename with other breaking changes.
- Do not make the namespace depend on the clock, the machine or an environment variable that differs between developers and CI: it breaks
  deterministic builds and incremental checks (see [common-build-settings.md](common-build-settings.md)).

## Prefer and avoid

| Prefer | Avoid |
|---|---|
| Prefix and suffix properties in the root props | A company name typed in many csproj files |
| `MSBuildProjectNameForNamespace` overrides in a folder's `Directory.Build.props` | `RootNamespace` in each csproj |
| `Substring` or an anchored regex for suffixes | `TrimEnd` with a suffix string |
| `InternalsVisibleTo` built from `$(AssemblyNamePrefix)` and `$(AssemblyNameSuffix)` | A typed full assembly name that breaks on a prefix change |
| One folder override with a reason comment | Overrides in both a folder file and a csproj for the same project |

See [pitfalls.md](pitfalls.md) and [deprecations.md](deprecations.md).

## Sources

- https://learn.microsoft.com/en-us/dotnet/core/project-sdk/msbuild-props
- https://learn.microsoft.com/en-us/visualstudio/msbuild/property-functions
- https://learn.microsoft.com/en-us/visualstudio/msbuild/customize-by-directory
- https://learn.microsoft.com/en-us/dotnet/standard/assembly/friend-assemblies
- https://learn.microsoft.com/en-us/nuget/reference/msbuild-targets

Verified against .NET SDK 10.0.401 (MSBuild) on 2026-12-02.
