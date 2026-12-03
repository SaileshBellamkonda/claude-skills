# Evaluation and import order

How MSBuild evaluates a project, the order in which the .NET SDK imports files, and which hook property to use for which job.

Applies to: .NET SDK 8–10+ (MSBuild)

## Contents

- [Phases and evaluation passes](#phases-and-evaluation-passes)
- [Import sequence of an SDK-style project](#import-sequence-of-an-sdk-style-project)
- [Hook properties](#hook-properties)
- [Choosing a hook](#choosing-a-hook)
- [The csproj body is too late](#the-csproj-body-is-too-late)
- [What exists at each point](#what-exists-at-each-point)
- [Outer and inner builds](#outer-and-inner-builds)
- [Inspecting the order](#inspecting-the-order)
- [Build-performance notes](#build-performance-notes)
- [Prefer and avoid](#prefer-and-avoid)
- [Sources](#sources)

## Phases and evaluation passes

A build has three phases: startup (command line, environment), **evaluation** (read every XML file, build the in-memory
project) and **execution** (run targets and tasks). Evaluation never runs a task. Within evaluation, elements are processed
in file order, and the passes run one after another:

| Pass | What it does | Consequence |
|---|---|---|
| 1. Environment | Environment variables become properties | Anything in the environment is a property named like the variable |
| 2. Imports and properties | Imports are expanded in place; top-level properties are assigned in order | A property sees only properties assigned **earlier**; items cannot be read |
| 3. Item definitions | `ItemDefinitionGroup` | Defaults for item metadata |
| 4. Items | Top-level items, in order | Items see **every** property, even one assigned later in the file; only earlier items |
| 5. `UsingTask` | Task declarations | |
| 6. Targets | Target objects are created | Nothing runs |

Properties set on the command line (`-p:X=1`) are global properties: they override every assignment in every file,
whatever the guard, and they flow to referenced projects.

```xml
<Project>
	<PropertyGroup>
		<!-- Empty: Later is assigned further down, and a property condition sees only earlier assignments. -->
		<SeesLater Condition=" '$(Later)' == 'set' ">yes</SeesLater>
		<!-- Literal text: items are not expanded in the property pass outside a target. -->
		<ItemText>@(It)</ItemText>
		<!-- The last assignment wins. -->
		<Dup>first</Dup>
		<Dup>second</Dup>
	</PropertyGroup>
	<ItemGroup>
		<It Include="x" />
		<!-- Present: the items pass runs after every property is final. -->
		<Seen Include="y" Condition=" '$(Later)' == 'set' " />
	</ItemGroup>
	<PropertyGroup>
		<Later>set</Later>
	</PropertyGroup>
</Project>
```

Verified on SDK 10.0.401: `SeesLater` is empty, `ItemText` is `@(It)`, `Dup` is `second`, `Seen` exists.

Inside a target the rule changes: properties and items are processed together, in order, at execution time.

## Import sequence of an SDK-style project

Verified with `dotnet msbuild <proj> -pp:out.xml` on SDK 10.0.401 for a project that uses a repository `Directory.Build.props`,
`Directory.Packages.props` and the four hooks registered by the root templates in this skill. The table is the inner build of a
project that sets `TargetFramework`: steps 1 to 6 load before the project body, steps 7 to 10 after it.

| # | File imported | Hook or switch | Typical content |
|---|---|---|---|
| 1 | `Sdk.props` (from `Sdk="Microsoft.NET.Sdk"`) | | `UsingMicrosoftNETSdk` flags |
| 2 | `Microsoft.Common.props`: nearest `Directory.Build.props`, then the parents it imports | `CustomBeforeDirectoryBuildProps` before, `CustomAfterDirectoryBuildProps` after; `ImportDirectoryBuildProps`, `DirectoryBuildPropsPath` | Defaults, naming inputs, hook registration |
| 3 | Still `Microsoft.Common.props`: `BaseIntermediateOutputPath` and `MSBuildProjectExtensionsPath` are defined; `obj/<proj>.csproj.*.props` wildcard (skipped while restoring) | `ImportProjectExtensionProps` | NuGet-generated props |
| 4 | Still `Microsoft.Common.props`: `CustomBeforeMicrosoftCommonProps`, then `CustomAfterMicrosoftCommonProps` | both | Derived names, generated imports |
| 5 | `NuGet.props`, then `Directory.Packages.props` | `ImportDirectoryPackagesProps`, `DirectoryPackagesPropsPath` | Central package versions |
| 6 | `Microsoft.NET.Sdk.props`: default item globs, SourceLink props, language props; **last** `AfterMicrosoftNetSdkProps` | `AfterMicrosoftNetSdkProps` | Configuration and packaging defaults |
| – | **The project body** | | Per-project values |
| 7 | `Sdk.targets`: **first** `BeforeMicrosoftNETSdkTargets`; then the SDK decides `IsCrossTargetingBuild`, imports default assembly info and framework inference targets | `BeforeMicrosoftNETSdkTargets` | Target frameworks, injected references, usings |
| 8 | Language targets, `Microsoft.Common.targets`, `Microsoft.Common.CurrentVersion.targets` (`CustomBeforeMicrosoftCommonTargets` at its top, `NuGet.targets` inside, `CustomAfterMicrosoftCommonTargets` at its end) | both | Generated targets import |
| 9 | `obj/<proj>.csproj.*.targets` wildcard, then `Directory.Build.targets` | `CustomBeforeDirectoryBuildTargets`, `CustomAfterDirectoryBuildTargets`, `ImportDirectoryBuildTargets`, `DirectoryBuildTargetsPath` | Repository targets |
| 10 | `Microsoft.NET.Sdk.targets` and its children (publish, pack, assembly info, analyzers); **last** `AfterMicrosoftNETSdkTargets` | `AfterMicrosoftNETSdkTargets` | |

Two consequences of the order:

- `Directory.Build.targets` loads **before** the bulk of the SDK's own targets (step 10). A target of the same name defined
  later by the SDK replaces yours; hook SDK targets with `BeforeTargets` or `AfterTargets`, never redefine them.
- A nested `Directory.Build.props` chain loads root first, then the nested bodies (each nested file imports its parent as
  its first element, see [directory-build-layering.md](directory-build-layering.md)). `Directory.Packages.props` loads after the whole chain
  but before the project body.

## Hook properties

Each hook is an ordinary property that the SDK later imports with an `Import` element. Register a file by **appending** to the
property, in a `Directory.Build.props`:

```xml
<PropertyGroup Label="SDK hooks">
	<CustomAfterMicrosoftCommonProps>$(CustomAfterMicrosoftCommonProps);$(MSBuildThisFileDirectory)build/AfterMicrosoftCommonProps.props</CustomAfterMicrosoftCommonProps>
	<AfterMicrosoftNetSdkProps>$(AfterMicrosoftNetSdkProps);$(MSBuildThisFileDirectory)build/AfterMicrosoftNetSdkProps.props</AfterMicrosoftNetSdkProps>
	<BeforeMicrosoftNETSdkTargets>$(BeforeMicrosoftNETSdkTargets);$(MSBuildThisFileDirectory)build/BeforeMicrosoftNETSdkTargets.props</BeforeMicrosoftNETSdkTargets>
	<CustomAfterMicrosoftCommonTargets>$(CustomAfterMicrosoftCommonTargets);$(MSBuildThisFileDirectory)build/AfterMicrosoftCommonProps.targets</CustomAfterMicrosoftCommonTargets>
</PropertyGroup>
```

| Property | Imported at | Notes |
|---|---|---|
| `CustomBeforeMicrosoftCommonProps`, `CustomAfterMicrosoftCommonProps` | Around `Microsoft.Common.props` content, after the `Directory.Build.props` chain | The SDK assigns a machine-wide default only when the property is empty; appending first replaces that default |
| `AfterMicrosoftNetSdkProps` | End of `Microsoft.NET.Sdk.props` | SDK-specific, no `Before` twin: the `Directory.Build.props` chain is the "before" |
| `BeforeMicrosoftNETSdkTargets`, `AfterMicrosoftNETSdkTargets` | Start of `Sdk.targets`, end of `Microsoft.NET.Sdk.targets` | The `Before` file is the first file after the project body, and it still precedes the `IsCrossTargetingBuild` decision |
| `CustomBeforeMicrosoftCommonTargets`, `CustomAfterMicrosoftCommonTargets` | Start and end of `Microsoft.Common.CurrentVersion.targets` | Not loaded by the outer build of a multi-targeting project |

Property names are case-insensitive, so `AfterMicrosoftNetSdkProps` and `AfterMicrosoftNETSdkProps` are the same property.
The value is a semicolon list; the leading `;` of an empty start is harmless. Verified: with two entries in a hook, both files
load, and the SDK's own `Exists()` guard accepts the list.

## Choosing a hook

| You need | Use | Why |
|---|---|---|
| A default that a project, folder or command line may override | `Directory.Build.props`, with a guard at the root only | Loads first; every later assignment wins |
| A value other props-phase files read (naming prefix, version) | `Directory.Build.props` | Must exist before the hooks run |
| Names derived from other properties (RootNamespace, AssemblyName, PackageId) | `CustomAfterMicrosoftCommonProps` | After the whole `Directory.Build.props` chain, before the project body, so a folder override is honoured |
| Defaults gated on configuration or packability | `AfterMicrosoftNetSdkProps` | `Configuration` exists by then; before the project body |
| Anything that must see project-body values (a `UseXxx` flag, `OutputType`) | `BeforeMicrosoftNETSdkTargets` (items) or `Directory.Build.targets` | After the body; items see final properties |
| Target frameworks defaulted in one place | `BeforeMicrosoftNETSdkTargets` | After the body, before the SDK decides cross-targeting |
| Targets, or properties no project may redefine | `Directory.Build.targets` | Last word before the SDK's remaining targets |
| Imports of files under `obj/` | `CustomAfterMicrosoftCommonProps` / `Targets` | `MSBuildProjectExtensionsPath` is not defined yet inside `Directory.Build.props` |

## The csproj body is too late

Everything before the project body is consumed by files that run before it. A value set in the csproj reaches only what is
evaluated afterwards. Verified on SDK 10.0.401 with the root templates:

| Set in the csproj body | Result |
|---|---|
| `MSBuildProjectNameForNamespace` | Ignored: `RootNamespace` was derived in the props phase |
| `AssemblyName` | Changes, but `PackageId` keeps the value derived from the old name |
| `IsPackable` = `false` | `IsPackable` is false, but a props-phase group gated on `IsPackable` already applied (symbols, license) |
| `RootNamespace` | Works (last assignment wins) but bypasses prefix, suffix and stripping |
| `DefaultItemExcludes` | Works: default item globs are items, evaluated after every property |

Rule: set SDK-consumed inputs (namespace and assembly naming inputs, packability, `BaseIntermediateOutputPath`) in a
`Directory.Build.props`, per folder. Use the csproj for values only the project itself consumes later. When a value must be set
after every default and cannot live in a props file, replace `Sdk="..."` with explicit `Sdk.props` and `Sdk.targets` imports and put the
element after the last import.

```xml
<!-- Wrong: evaluated after the naming hook has already run. -->
<PropertyGroup>
	<MSBuildProjectNameForNamespace>MyProduct</MSBuildProjectNameForNamespace>
</PropertyGroup>
```

## What exists at each point

Verified by probe files on SDK 10.0.401 (a global `Configuration` was not passed):

| Property | In `Directory.Build.props` | At `AfterMicrosoftNetSdkProps` | In the project body |
|---|---|---|---|
| `MSBuildProjectName`, `MSBuildThisFileDirectory` | yes | yes | yes |
| `Configuration` | **empty** (the `Debug` default is not assigned yet) | `Debug` | `Debug` |
| `MSBuildProjectExtensionsPath` | **empty** | set | set |
| `AssemblyName`, `RootNamespace`, `PackageId` | empty (until the naming hook) | derived | derived |
| `TargetFramework` | empty | empty | the project's own |
| `IsPackable` | empty | empty unless a props file set it | the project's own |

Consequences: a `Configuration`-gated group in `Directory.Build.props` fires only when `-c` was passed; put per-configuration
defaults in `AfterMicrosoftNetSdkProps`. `IsPackable` is defaulted by the SDK only in its pack targets, so a props file that gates on it must
assign a default first.

## Outer and inner builds

A project that sets `TargetFrameworks` (plural, even with one value) is cross-targeting: MSBuild evaluates an **outer** project
(`IsCrossTargetingBuild=true`) that dispatches one **inner** build per framework with `TargetFramework` as a global property.
Verified: `TargetFrameworks=net10.0` still gives `IsCrossTargetingBuild=true`.

| | Outer build | Inner build |
|---|---|---|
| `Directory.Build.props`, `Directory.Packages.props`, `BeforeMicrosoftNETSdkTargets` | loaded | loaded |
| `Directory.Build.targets` | loaded | loaded |
| `Microsoft.Common.CurrentVersion.targets` and `CustomAfterMicrosoftCommonTargets` | **not loaded** | loaded |
| Compile, pack-asset resolution | no | yes |

A file imported through `CustomAfterMicrosoftCommonTargets` therefore never runs in the outer build. Set `TargetFramework`
(singular) for a single-framework project; see the performance notes.

## Inspecting the order

```text
dotnet msbuild <proj> -pp:preprocessed.xml          # every import, in order, with the file name above each block
dotnet msbuild <proj> -getProperty:RootNamespace -getProperty:PackageId
dotnet msbuild <proj> -p:TargetFramework=net10.0 -pp:inner.xml   # force the inner build of a multi-targeting project
```

Search the preprocessed file for the property to see every assignment and the file it came from; the last one wins. Evaluation only:
none of these commands builds. The skill's `msbuild-inspect` script wraps the same calls; see
[diagnostics-and-troubleshooting.md](diagnostics-and-troubleshooting.md).

## Build-performance notes

- **Every file is read at every evaluation.** A project is evaluated once for restore, once per outer build and once per
  inner build, and referenced projects are evaluated again unless they share global properties. Keep shared props free of file-system
  globs, `Exists()` on slow paths and `File` property functions.
- **One framework means `TargetFramework`.** `TargetFrameworks` with a single value still creates an outer project and an
  inner project (verified). Use the plural form only when a project really multi-targets.
- **No clock in the props phase.** A `FileVersion` or `Version` built from `UtcNow` changes the SDK's assembly-info input hash
  on every evaluation (`CreateGeneratedAssemblyInfoInputsCacheFile` hashes the attribute values), so the generated file is rewritten and the
  compile step reruns on every build. Also breaks `Deterministic`.
- **Incremental checks do not watch shared props.** `$(MSBuildAllProjects)` evaluates to the project file (and one SDK-internal targets file), not to
  `Directory.Build.props` (verified), so after editing a shared property `dotnet build` may report up to date. Verify a shared-setting
  change with a non-incremental build through the gate. A custom target that depends on a shared file lists it in `Inputs`
  (see `$(MSBuildThisFileFullPath)` in the root `Directory.Build.targets` template).
- **Extra global properties fork project instances.** An `MSBuild` task call with `Properties=` makes MSBuild create another instance
  of every referenced project, so another evaluation. Omit `Properties` unless the child really needs different values.
- **Generated imports lag one evaluation.** A file written during execution is read at the next evaluation; hook its writer on
  `Restore` so `dotnet build` (restore, re-evaluate, build) sees it in the same run.

## Prefer and avoid

| Prefer | Avoid |
|---|---|
| Defaults in `.props`, dependent values and overrides in `.targets` | Reading in a props file a property a project may customize later |
| Items in props, conditioned on a flag: the project can still `Remove` or `Update` them | Item groups that read a value assigned after the item's own file only to be right by luck |
| `-pp` to find where a value comes from before moving it | Guessing the import order from memory |
| One hook file per concern, listed by its real name | Hooks that import other hooks |
| Properties evaluated at evaluation time | Setting properties inside a target for values a design-time tool needs |

Failure modes seen in practice (stale generated imports, duplicate hook entries, wrong-phase defaults) are catalogued in
[pitfalls.md](pitfalls.md); retired APIs and patterns in [deprecations.md](deprecations.md).

## Sources

- https://learn.microsoft.com/en-us/visualstudio/msbuild/build-process-overview
- https://learn.microsoft.com/en-us/visualstudio/msbuild/comparing-properties-and-items
- https://learn.microsoft.com/en-us/visualstudio/msbuild/customize-your-build
- https://learn.microsoft.com/en-us/visualstudio/msbuild/customize-by-directory
- https://learn.microsoft.com/en-us/visualstudio/msbuild/msbuild-command-line-reference
- https://learn.microsoft.com/en-us/dotnet/core/project-sdk/overview

Verified against .NET SDK 10.0.401 (MSBuild) on 2026-12-02.
