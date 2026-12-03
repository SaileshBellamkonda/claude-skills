# Usings and transitive build files

Global `Using` items, per-project `build/Project.props` files that flow to consumers, centrally injected references with `UseXxx` flags, and `InternalsVisibleTo`.

Applies to: .NET SDK 8–10+ (MSBuild)

## Contents

- [Global Using items](#global-using-items)
- [Who can remove a using](#who-can-remove-a-using)
- [Per-project build files that flow to consumers](#per-project-build-files-that-flow-to-consumers)
- [How the files reach a consumer](#how-the-files-reach-a-consumer)
- [Packed projects](#packed-projects)
- [Centrally injected references](#centrally-injected-references)
- [InternalsVisibleTo](#internalsvisibleto)
- [Build-performance notes](#build-performance-notes)
- [Prefer and avoid](#prefer-and-avoid)
- [Sources](#sources)

## Global Using items

A `Using` item becomes a `global using` directive. The SDK target `GenerateGlobalUsings` passes `@(Using)` to a task, writes
`<IntermediateOutputPath><ProjectName>.GlobalUsings.g.cs` with `WriteOnlyWhenDifferent`, and adds it to `Compile` before every compile (verified in the SDK targets).
`ImplicitUsings` `enable` fills the list with the SDK's defaults for the project type; your items add to it.

```xml
<ItemGroup Label="Usings">
	<Using Include="System.Text.Json" />
	<Using Include="Microsoft.Extensions.Logging.ILogger" Alias="ILogger" />
	<Using Include="Contoso.MyProduct.Constants" Static="true" />
	<Using Remove="System.Net.Http" />
</ItemGroup>
```

| Metadata | Generated directive |
|---|---|
| none | `global using global::Namespace;` |
| `Alias="Name"` | `global using Name = global::Namespace.Type;` |
| `Static="true"` | `global using static global::Namespace.Type;` |
| `Remove` | Drops an item **above** it (see below) |

Group usings with labels so a reader sees their origin: `System Usings`, `Package Usings`, `Project Usings`. Guard every export group
with an opt-out so a consumer that hits a name clash can turn the whole set off: `Condition=" '$(DisableAutoUsings)' != 'true' "`.

A namespace that is **not** referenced produces CS0234 or CS0246 at the directive; a clash between two namespaces produces CS0104 at use. When a repository wants
every namespace folder with public types to be importable, enforce it with an architecture test that compares folders with the `Using` items in
the project's `build/Project.props` (see [test-projects.md](test-projects.md)).

## Who can remove a using

`Remove` acts only on items **above** it in evaluation order. Verified on SDK 10.0.401 with the root templates:

| Where the `Using` is declared | Loads | A csproj `Remove` | A nested `Directory.Build.props` `Remove` |
|---|---|---|---|
| SDK implicit set (`ImplicitUsings`) | SDK props, before the body | works | no effect (the SDK item comes later) |
| Central list in `AfterMicrosoftNetSdkProps.props` | before the body | works | no effect |
| Flag group in `BeforeMicrosoftNETSdkTargets.props` | after the body | **no effect** | no effect |
| A consumed project's `Project.props` | `CustomAfterMicrosoftCommonProps`, before the body | works | no effect |

Rules: put items a project may drop in a file that loads before the body (`AfterMicrosoftNetSdkProps.props`) and tell projects to use `Remove` in the
csproj; put items the layer owns, or that depend on a flag, in `BeforeMicrosoftNETSdkTargets.props` and opt out by not setting the flag. A folder-level removal needs a flag or a name
condition, not a `Remove`. Items evaluate after **all** properties, so a flag set in a csproj body still controls an item group in any file.

## Per-project build files that flow to consumers

A project can export build logic to every project that references it: a file `build/Project.props` (and optionally `build/Project.targets`) next to the csproj.
It is **not** imported into the project itself; it is imported into each consumer, directly and transitively. Typical content is the export surface of the project:

```xml
<!-- src/MyProduct.Core/build/Project.props -->
<Project>
	<ItemGroup Label="Package Usings" Condition=" '$(DisableAutoUsings)' != 'true' ">
		<Using Include="Microsoft.Extensions.Logging" />
		<Using Include="Microsoft.Extensions.Logging.ILogger" Alias="ILogger" />
	</ItemGroup>

	<ItemGroup Label="Project Usings" Condition=" '$(DisableAutoUsings)' != 'true' ">
		<Using Include="Contoso.MyProduct" />
		<Using Include="Contoso.MyProduct.Abstractions" />
	</ItemGroup>
</Project>
```

Use it for: the project's own namespaces, the BCL or package namespaces its public API exposes, and conventions every consumer needs. The project's own source declares its usings in its
csproj. Keep exports minimal: every `Using` is imported into every transitive consumer, and a consumer cannot see which reference added it. Do not export `PackageReference` items; dependencies
travel as package or project dependencies, not as build files.

Because the file is imported before the consumer's body, the consumer can `Remove` an exported item or set `DisableAutoUsings`.

## How the files reach a consumer

The SDK only imports `$(MSBuildProjectFile).*.props` from the project's own `obj/` folder, and that wildcard cannot see a referenced project's source folder. A layered build
bridges it with a generated file:

1. A target in the root `Directory.Build.targets` runs before restore and build (`BeforeTargets="Restore;ResolveProjectReferences;..."`), recursively asks each
   `ProjectReference` for its `build/Project.props` and `build/Project.targets` through the `MSBuild` task, de-duplicates, and writes
   `obj/ProjectReferenceImports.g.props` and `.g.targets`: lists of `<Import ... Condition="Exists('...')" />` lines.
2. Two hook files import the generated files with an explicit `Exists()` condition: the props one through `CustomAfterMicrosoftCommonProps`, the targets one through
   `CustomAfterMicrosoftCommonTargets` (see [evaluation-and-import-order.md](evaluation-and-import-order.md)). Directory.Build.props itself cannot do it:
   it loads before `MSBuildProjectExtensionsPath` exists.

Templates: [../assets/templates/root/Directory.Build.targets.template](../assets/templates/root/Directory.Build.targets.template),
[../assets/templates/root/build/AfterMicrosoftCommonProps.props.template](../assets/templates/root/build/AfterMicrosoftCommonProps.props.template) and
[../assets/templates/root/build/AfterMicrosoftCommonProps.targets.template](../assets/templates/root/build/AfterMicrosoftCommonProps.targets.template).

Verified on SDK 10.0.401: a generated `ProjectReferenceImports.g.props` that imports an existing `build/Project.props` and a missing one adds the existing file's `Using`
items and raises no error for the missing file. The inner build loads the generated targets file; the outer build of a multi-targeting project does not.

Why an explicit import with `Exists()` and a fixed name: the name does not match the SDK wildcard, and a glob-based import can, under node reuse, list a file that `dotnet clean`
just deleted and fail with MSB4019, while `Exists()` checks the disk at evaluation time and skips a missing file.

Mechanics that matter:

- The generated file is **written during execution but read during evaluation**, so it lags one evaluation behind. Hooking the writer on `Restore` makes `dotnet build` (restore,
  re-evaluate, build) pick up a changed reference in the same run; a bare `dotnet build --no-restore` right after editing a `ProjectReference` still sees the old imports.
- The project file is an **input** of the target (`Inputs` lists `@(ProjectReference)`, the targets file and `$(MSBuildProjectFullPath)`). Without it, removing a
  `ProjectReference` leaves every input older than the output, the target is skipped, and the removed project's usings stay imported (CS0234 on a using of an assembly that is no longer
  referenced).
- `WriteOnlyWhenDifferent="true"` keeps the file's timestamp when nothing changed, so nothing downstream looks out of date.
- Pass no `Properties` to the recursive `MSBuild` task (a different global property set forks another instance of every referenced project) and set `SkipNonexistentTargets="true"`
  so a referenced project that does not import the targets file is skipped, not failed.

## Packed projects

A project that ships as a package must hand the same file to package consumers. Pack it under `build/` and `buildTransitive/`, named after the package id (NuGet imports
`build/<PackageId>.props` automatically; `buildTransitive` extends that to consumers further down the graph). Because `PackageId` equals `AssemblyName` by derivation (see
[naming-and-namespace-derivation.md](naming-and-namespace-derivation.md)), the name is `$(AssemblyName)`:

```xml
<ItemGroup Condition=" '$(IsPackable)' == 'true' ">
	<None Remove="build/Project.props" />
	<Content Include="build/Project.props" PackagePath="build/$(AssemblyName).props;buildTransitive/$(AssemblyName).props" Condition=" Exists('build/Project.props') " />
</ItemGroup>
```

Verified: the item evaluates to `PackagePath` `build/Contoso.MyProduct.Core.props;buildTransitive/Contoso.MyProduct.Core.props`, and the `None Remove` keeps the default
`None` glob from listing the file twice. Full group in
[../assets/templates/root/build/BeforeMicrosoftNETSdkTargets.props.template](../assets/templates/root/build/BeforeMicrosoftNETSdkTargets.props.template); packaging rules in
[packaging-and-versioning.md](packaging-and-versioning.md).

## Centrally injected references

A reference many projects need is added once, behind an opt-in flag, instead of in every csproj.

```xml
<!-- BeforeMicrosoftNETSdkTargets.props -->
<ItemGroup Label="UseOptions" Condition=" '$(UseOptions)' == 'true' ">
	<PackageReference Include="Microsoft.Extensions.Options" />
	<Using Include="Microsoft.Extensions.Options" />
</ItemGroup>

<ItemGroup Label="UseCore" Condition=" '$(UseCore)' == 'true' And '$(MSBuildProjectName)' != 'MyProduct.Core' ">
	<ProjectReference Include="$(RepoRoot)src/MyProduct.Core/MyProduct.Core.csproj" />
</ItemGroup>
```

```xml
<!-- A folder's Directory.Build.props opts a whole family in; a csproj can opt in one project -->
<PropertyGroup>
	<UseOptions>true</UseOptions>
	<UseCore>true</UseCore>
</PropertyGroup>
```

Verified: `UseOptions` set in a folder props file and `UseCore` set in a csproj body both add the items; the injected `ProjectReference` is seen by the collector, so the referenced
project's `build/Project.props` flows to the consumer without further wiring.

| Rule | Reason |
|---|---|
| Name flags `Use<Thing>`, booleans lowercase, one flag per concern | A reader finds the group by its label and the flag by its name |
| Exclude the project that provides the thing (`MSBuildProjectName` condition) | A project cannot reference itself |
| Keep the `PackageVersion` central; the injected `PackageReference` is bare | See [central-package-management.md](central-package-management.md) |
| Give a flag a default only in the root, set it in the folder that needs it | Folder props assign unconditionally; no dead guards |
| Keep an injected reference small and dependency-light | It becomes a dependency of every opted-in project, and a node every one of them waits for |
| Opt-out for a rarely excluded thing: `Condition=" '$(UseAnalyzers)' != 'false' "` | Analyzers are on by default and a project can switch them off |

Analyzers: prefer `GlobalPackageReference` (repository-wide, private, no flag) or an injected `PackageReference` with `PrivateAssets` `all` and `IncludeAssets` `runtime; build; native; contentfiles; analyzers; buildtransitive`
when an opt-out flag is needed (see [common-build-settings.md](common-build-settings.md)). Generator projects are injected as `ProjectReference` with `OutputItemType` `Analyzer` and `ReferenceOutputAssembly` `false`.

## InternalsVisibleTo

`InternalsVisibleTo` is an item the SDK turns into an assembly attribute (`GenerateInternalsVisibleToAttributes`, optional `PublicKey` metadata). Build the friend name from the prefix and suffix properties so it
tracks the derived assembly name; grant only the tests that need internals, and say in a comment when a project deliberately has none:

```xml
<ItemGroup>
	<InternalsVisibleTo Include="$(AssemblyNamePrefix)MyProduct.Core.Tests$(AssemblyNameSuffix)" />
</ItemGroup>
```

Details and the prefix-rename rule: [naming-and-namespace-derivation.md](naming-and-namespace-derivation.md#internalsvisibleto-and-prefixes).

## Build-performance notes

- The collector visits each project reference once per evaluation of the consumer and recurses through its references; with the shared global properties the visited projects reuse the instances
  the normal build already created, so the extra cost is the walk, not new evaluations. An extra `Properties` value on the `MSBuild` task breaks that sharing.
- `Inputs` and `Outputs` on the writer plus `WriteOnlyWhenDifferent` mean an unchanged reference set rewrites nothing, so `Compile` inputs and the generated usings file keep their timestamps
  and `CoreCompile` stays up to date. The SDK writes the generated usings file with `WriteOnlyWhenDifferent` for the same reason.
- An injected `ProjectReference` to a project that many others consume is a build-order edge for all of them; keep that project small, and keep its own references minimal so the graph start does not serialise.
- More global usings do not slow the compiler measurably, but each added namespace is a chance for an ambiguity (CS0104) in every consumer; export what the API needs.
- Editing a `Project.props` changes every consumer's evaluation but not their incremental inputs (`$(MSBuildAllProjects)` lists no shared props file, verified): after changing an export, verify with a non-incremental
  build through the gate.

## Prefer and avoid

| Prefer | Avoid |
|---|---|
| A `Using` per exported namespace in the project's `Project.props` | Typed `using` lines repeated in every consumer |
| Items a project may drop declared before the body | Items declared after the body that a csproj tries to `Remove` |
| Explicit generated imports guarded by `Exists()` | The SDK wildcard import for a generated, renamed or deleted file |
| `Use<Thing>` flags set per folder | The same `PackageReference` copied into dozens of csproj files |
| `DisableAutoUsings` guard on every exported group | Exports a consumer cannot switch off |
| Exports limited to what the API exposes | `PackageReference` items exported through `Project.props` |

See [pitfalls.md](pitfalls.md) and [deprecations.md](deprecations.md).

## Sources

- https://learn.microsoft.com/en-us/dotnet/core/project-sdk/msbuild-props
- https://learn.microsoft.com/en-us/dotnet/core/project-sdk/overview
- https://learn.microsoft.com/en-us/nuget/concepts/msbuild-props-and-targets
- https://learn.microsoft.com/en-us/visualstudio/msbuild/msbuild-task
- https://learn.microsoft.com/en-us/visualstudio/msbuild/customize-by-directory
- https://learn.microsoft.com/en-us/dotnet/standard/assembly/friend-assemblies
- https://github.com/dotnet/msbuild/issues/5797

Verified against .NET SDK 10.0.401 (MSBuild) on 2026-12-02.
