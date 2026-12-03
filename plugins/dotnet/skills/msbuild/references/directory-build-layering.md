# Directory.Build layering

Nested `Directory.Build.props` and `Directory.Build.targets`: how MSBuild finds them, how to chain them, how folder overrides and name-based conditions work, and how to keep a project that contains another project clean.

Applies to: .NET SDK 8–10+ (MSBuild)

## Contents

- [How MSBuild finds the files](#how-msbuild-finds-the-files)
- [Chaining props: parent first](#chaining-props-parent-first)
- [Chaining targets: parent last](#chaining-targets-parent-last)
- [Folder overrides](#folder-overrides)
- [Choosing folder boundaries](#choosing-folder-boundaries)
- [Name-segment conditions](#name-segment-conditions)
- [Per-configuration defaults](#per-configuration-defaults)
- [One hook file per concern](#one-hook-file-per-concern)
- [Nested projects: glob hygiene](#nested-projects-glob-hygiene)
- [Build-performance notes](#build-performance-notes)
- [Prefer and avoid](#prefer-and-avoid)
- [Sources](#sources)

## How MSBuild finds the files

`Microsoft.Common.props` walks up from the project directory and imports the **first** `Directory.Build.props` it finds, then stops.
`Microsoft.Common.targets` does the same for `Directory.Build.targets`. The solution location is irrelevant. Files in parent folders are
never merged automatically: a nested file that does not import its parent **replaces** the parent.

| File | Scope | Imported |
|---|---|---|
| `Directory.Build.props` | Projects below the folder | Early, in `Microsoft.Common.props` |
| `Directory.Build.targets` | Projects below the folder | Late, in `Microsoft.Common.targets` |
| `Directory.Packages.props` | Projects below the folder (central package versions) | After the props chain, before the project body |
| `Directory.Build.rsp` | Command-line builds only | Command-line processor |
| `Directory.Solution.props`, `Directory.Solution.targets` | Solution builds only | Solution build |

Switches: `ImportDirectoryBuildProps` and `ImportDirectoryBuildTargets` (default `true`) turn the search off;
`DirectoryBuildPropsPath` and `DirectoryBuildTargetsPath` name a file explicitly. On Linux and macOS the file name is case-sensitive.

## Chaining props: parent first

A nested file imports its parent as its **first element**. `GetPathOfFileAbove` starts one folder above the importing file, so a chain
walks up one parent at a time to the repository root.

```text
/repo
  Directory.Build.props          (1) repository defaults
  src/
    Directory.Build.props        (2) imports (1), then src overrides
    shipping/
      Directory.Build.props      (3) imports (2), then folder overrides
  tests/
    Directory.Build.props        (2') imports (1), then test overrides
```

```xml
<Project>
	<!-- Import the parent Directory.Build.props chain (must be the first element) -->
	<Import Project="$([MSBuild]::GetPathOfFileAbove('Directory.Build.props', '$(MSBuildThisFileDirectory)../'))" />

	<PropertyGroup Label="Folder defaults">
		<GenerateDocumentationFile>true</GenerateDocumentationFile>
	</PropertyGroup>
</Project>
```

Verified on SDK 10.0.401: for a project under `src/`, the preprocessed output shows `src/Directory.Build.props` starting, the root file
imported in place at its first element, then the rest of the `src` file.

The documented form adds a guard for a file that might not have a parent:

```xml
<Import Project="$([MSBuild]::GetPathOfFileAbove('Directory.Build.props', '$(MSBuildThisFileDirectory)../'))"
		Condition=" '' != $([MSBuild]::GetPathOfFileAbove('Directory.Build.props', '$(MSBuildThisFileDirectory)../')) " />
```

Use the guarded form for a file that may be copied into a repository with no root file; without it, an empty path fails the import. In a
repository that always has a root file, the unguarded form is shorter and fails loudly if the root file disappears.

Why first: a later assignment wins, so importing the parent first lets every line below it override a parent value. A nested file
whose import is not first sees parent values only after its own earlier lines have run.

## Chaining targets: parent last

A nested `Directory.Build.targets` imports its parent as its **last** element:

```xml
<Project>
	<PropertyGroup>
		<FolderTargetsFlag>true</FolderTargetsFlag>
	</PropertyGroup>

	<!-- Import the parent Directory.Build.targets chain (must be the last element) -->
	<Import Project="$([MSBuild]::GetPathOfFileAbove('Directory.Build.targets', '$(MSBuildThisFileDirectory)../'))" />
</Project>
```

Targets files describe behaviour added on top of the SDK. The folder's property assignments must exist before the repository-wide targets-phase
logic reads them in conditions (the property pass is ordered), and the repository file keeps the last word on shared targets. A folder that must replace a
repository target declares its replacement **after** the import line. `Directory.Build.targets` itself loads before most SDK targets (see
[evaluation-and-import-order.md](evaluation-and-import-order.md)), so never redefine an SDK target there; hook it.

## Folder overrides

The effective value of a property is the last assignment in evaluation order:

| Order | Source | Wins over |
|---|---|---|
| 1 | Repository root defaults (guarded `'$(X)' == ''`) | nothing |
| 2 | Nested `Directory.Build.props`, outer to inner (unconditional) | 1 |
| 3 | Hook files (naming, configuration defaults), written as guards | nothing: they fill only what is still unset |
| 4 | The project body | 1 to 3 |
| 5 | `Directory.Build.targets` and SDK targets, where they assign unconditionally | 1 to 4 |
| 6 | Command line `-p:` (global property) | everything |

**Guards belong in the root only.** A nested file imports its parent first, so the parent has already assigned the property: a guard
`Condition=" '$(X)' == '' "` in the nested file can never fire. Assign unconditionally.

```xml
<!-- Root Directory.Build.props: default only when unset -->
<IsAotCompatible Condition=" '$(IsAotCompatible)' == '' ">true</IsAotCompatible>

<!-- Nested Directory.Build.props, after the parent import: dead guard, the parent value is already there -->
<IsAotCompatible Condition=" '$(IsAotCompatible)' == '' ">false</IsAotCompatible>

<!-- Nested, correct: assign the folder value -->
<IsAotCompatible>false</IsAotCompatible>
```

A project body still wins over every `Directory.Build.props`, so a project can opt out of a folder rule; give every opt-out a reason
comment. An inner folder can restore what an outer folder turned off by assigning the original value.

## Choosing folder boundaries

Split folders by what projects have **in common as build artifacts**, not by organisation chart.

| Folder kind | Typical overrides |
|---|---|
| Shipped libraries | `GenerateDocumentationFile` true, `IsPackable` true |
| Executables and hosts | `OutputType` `Exe`, `IsPackable` false |
| Tests | `IsPackable` false, `IsAotCompatible` false, runner properties |
| Samples and demos | `OutputType` `Exe`, `IsPackable` false, AOT off |
| One product or family | `MSBuildProjectNameForNamespace`, a family opt-in flag |
| One project that deviates | A `Directory.Build.props` in its own folder, or a csproj value if the SDK consumes it late |

A file in a folder where one project deviates is cheaper than a name condition in a shared file, but a folder per exception does not scale: past a
few, use a name-segment condition.

## Name-segment conditions

The project name is available from the first line of `Directory.Build.props`, so a naming convention can select a group without touching a csproj.

```xml
<!-- Suffix: every test project -->
<PropertyGroup Condition=" $(MSBuildProjectName.EndsWith('.Tests')) ">
	<IsPackable>false</IsPackable>
</PropertyGroup>

<!-- A segment anywhere in the name: Legacy, Legacy.X, X.Legacy, X.Legacy.Y -->
<PropertyGroup Condition=" '$(MSBuildProjectName)' == 'Legacy' Or $(MSBuildProjectName.StartsWith('Legacy.')) Or $(MSBuildProjectName.EndsWith('.Legacy')) Or $(MSBuildProjectName.Contains('.Legacy.')) ">
	<IsAotCompatible>false</IsAotCompatible>
</PropertyGroup>
```

Verified: `StartsWith`, `EndsWith` and `Contains` are **case-sensitive**; the four-part segment test matches whole segments only, so
`Contest` never matches a `Test` rule. `Contains('Tests')` alone matches `Contests` and `Tests.Helpers`. A segment rule set in a
`Directory.Build.props` sits before the project body, so a project can still override it.

## Per-configuration defaults

Use `$(Configuration.StartsWith('Debug'))` and `$(Configuration.StartsWith('Release'))` rather than `== 'Release'`, so custom
configurations such as `ReleaseDocker` inherit the defaults.

```xml
<PropertyGroup Condition=" $(Configuration.StartsWith('Release')) ">
	<IncludeSymbols Condition=" '$(IncludeSymbols)' == '' ">true</IncludeSymbols>
</PropertyGroup>
```

`Configuration` is **empty** inside `Directory.Build.props` unless `-c` or `-p:Configuration` was given (verified: the `Debug` default is assigned
later). Put per-configuration groups in a hook file that loads after the SDK props (`AfterMicrosoftNetSdkProps`), where `Configuration` is `Debug`
by default.

## One hook file per concern

Keep the root `Directory.Build.props` short and register one file per concern in `build/`, named after the hook it is registered on
(`AfterMicrosoftCommonProps.props`, `AfterMicrosoftNetSdkProps.props`, `BeforeMicrosoftNETSdkTargets.props`). A dedicated concern with its own
logic (pack-time notices, dependency range rewriting) gets its own file appended to the same hook property:

```xml
<BeforeMicrosoftNETSdkTargets>$(BeforeMicrosoftNETSdkTargets);$(MSBuildThisFileDirectory)build/BeforeMicrosoftNETSdkTargets.props;$(MSBuildThisFileDirectory)build/PackageNotices.targets</BeforeMicrosoftNETSdkTargets>
```

The list order is the import order. Every file carries a header comment with Purpose and Import Logic bullets (see [style.md](style.md)).
The root props files and the templates in this skill follow this layout; see
[../assets/templates/root/Directory.Build.props.template](../assets/templates/root/Directory.Build.props.template).

## Nested projects: glob hygiene

When a project folder contains another project (a `Client` or `Abstractions` folder with its own csproj), the parent's default item globs sweep up
the child's files, including the child's `obj/` output. The parent excludes only its **own** `obj/`, so the child's generated `AssemblyInfo.cs` is compiled into the parent
as well, and the build fails with **CS0579** (duplicate attribute), often together with CS0234 or CS0246 (missing usings, because the child's
global usings and references are not the parent's).

Verified on SDK 10.0.401 with a parent project and a child folder holding a csproj, a `.cs` file, a `.resx`, a `.json` file and a generated
`obj/Debug/net10.0/Child.AssemblyInfo.cs`:

| Parent csproj | `Compile` items from the child | `EmbeddedResource` | `None` |
|---|---|---|---|
| No exclusion | 2 (source and generated assembly info) | 1 | 1 |
| `Remove` for the five item types | 0 | 0 | 0 |
| `DefaultItemExcludes` | 0 | 0 | 0 |

Fix, in the **parent** csproj (the item types are removed together; list `Content` and `Resource` too, since some SDKs default-glob them):

```xml
<!-- Child/ is a separate project nested under this one: keep its files, and its obj/ output, out of every default glob. -->
<ItemGroup>
	<Compile Remove="Child\**\*" />
	<Content Remove="Child\**\*" />
	<EmbeddedResource Remove="Child\**\*" />
	<None Remove="Child\**\*" />
	<Resource Remove="Child\**\*" />
</ItemGroup>
```

or one line, which feeds the exclude list of every default glob:

```xml
<PropertyGroup>
	<DefaultItemExcludes>$(DefaultItemExcludes);Child/**</DefaultItemExcludes>
</PropertyGroup>
```

Prefer `Remove` for a repository that already uses it (a reader sees five explicit types); prefer `DefaultItemExcludes` for a new project. Both work in the
project body because items are evaluated after every property. List several children in one pattern with semicolons (`Abstractions\**\*;Jobs\**\*`).
The cleanest fix is to avoid the nesting: sibling folders need no exclusion. A `Directory.Build.props` in the child's folder applies to the child
only; the parent keeps using the file above it, so it cannot stand in for the exclusion.

## Build-performance notes

- Each level of nesting adds one small file read per evaluation, and every project is evaluated several times (restore, outer, inner); the cost is the content, not the depth. Keep nested files to assignments and
  conditions on cheap values.
- Exclusions can help evaluation too: the default globs enumerate the project folder, so a large nested tree (a `node_modules` folder or a child
  project's `obj/` output) is a candidate for a one-line `DefaultItemExcludes`. The saving depends on the tree; measure evaluation time
  before and after (a binary log shows it) rather than assuming it.
- `Directory.Build.targets` and shared props files are inputs of **evaluation**, not of incremental targets: `$(MSBuildAllProjects)` lists the project file but no shared props file
  here (verified). After changing a shared value, verify with a non-incremental build through the gate.
- A repository-wide target runs in every project: give it `Inputs` and `Outputs`, and keep it out of the outer build when it needs inner-build state
  (see [evaluation-and-import-order.md](evaluation-and-import-order.md)).

## Prefer and avoid

| Prefer | Avoid |
|---|---|
| Parent import as the first element of a nested props file | Copying the parent's settings into the nested file |
| Unconditional folder assignments | `'$(X)' == ''` guards in a nested file |
| `.Tests`-style suffix or whole-segment conditions | `Contains('Tests')` and other partial matches |
| `Configuration.StartsWith` in a hook that loads after the SDK props | Configuration conditions in `Directory.Build.props` |
| Sibling folders for projects | A project folder holding another project |
| An explicit `Remove` or `DefaultItemExcludes` when nesting is unavoidable | Relying on the build to "just work" and finding CS0579 in CI |

Related failures and retired patterns: [pitfalls.md](pitfalls.md), [deprecations.md](deprecations.md).

## Sources

- https://learn.microsoft.com/en-us/visualstudio/msbuild/customize-by-directory
- https://learn.microsoft.com/en-us/visualstudio/msbuild/customize-your-build
- https://learn.microsoft.com/en-us/visualstudio/msbuild/property-functions
- https://learn.microsoft.com/en-us/visualstudio/msbuild/msbuild-response-files
- https://learn.microsoft.com/en-us/dotnet/core/project-sdk/msbuild-props

Verified against .NET SDK 10.0.401 (MSBuild) on 2026-12-02.
