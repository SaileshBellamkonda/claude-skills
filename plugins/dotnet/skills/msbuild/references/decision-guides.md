# Decision guides

Choosing between the options that come up when you shape a repository's build files: where a setting lives, packages, references, solutions, targets, tasks and lock files.

Applies to: .NET SDK 8–10+ (MSBuild, NuGet)

## Contents

- [Where a setting lives](#where-a-setting-lives)
- [Central package management or not](#central-package-management-or-not)
- [GlobalPackageReference or injected PackageReference](#globalpackagereference-or-injected-packagereference)
- [PackageReference or ProjectReference](#packagereference-or-projectreference)
- [.slnx or .sln](#slnx-or-sln)
- [Solution filter or separate solution](#solution-filter-or-separate-solution)
- [Single targeting, multi-targeting or netstandard2.0](#single-targeting-multi-targeting-or-netstandard20)
- [VersionOverride or conditional PackageVersion](#versionoverride-or-conditional-packageversion)
- [Custom target, inline task, Exec or compiled task](#custom-target-inline-task-exec-or-compiled-task)
- [Lock files or not](#lock-files-or-not)
- [Framework-dependent, self-contained or Native AOT](#framework-dependent-self-contained-or-native-aot)
- [One nuget.config or several](#one-nugetconfig-or-several)
- [Test runner](#test-runner)
- [Organizing a multi-project solution](#organizing-a-multi-project-solution)
- [Build-performance notes](#build-performance-notes)
- [Sources](#sources)

Columns: **Options**, **Choose when**, **Avoid when**, **Link**. The repository's existing layering wins over these defaults.

## Where a setting lives

Order of evaluation, earliest first (verified with `-preprocess`): command-line and environment values, `Directory.Build.props` (imported at the very top of the SDK props), the remaining SDK props with their hooks, the csproj body, `Directory.Build.targets`, then the SDK targets.

| Options | Choose when | Avoid when | Link |
|---|---|---|---|
| csproj body | The value is truly project-specific: references, a description, an opt-out with a reason comment | Shared settings, versions, target frameworks, naming. The body is evaluated after the SDK props, so it is too late for SDK-consumed inputs | [project kinds](project-kinds-and-sdks.md#the-thin-csproj) |
| Folder `Directory.Build.props` (nested) | A subtree (tests, samples, hosts) needs different defaults; import the parent first, then assign unconditionally | Default-if-unset guards: after the parent import they never fire | [layering](directory-build-layering.md#folder-overrides) |
| Root `Directory.Build.props` | Repository-wide defaults with guards (`'$(X)' == ''`) and the registration of the SDK hook properties | Values that depend on the csproj body or on SDK-computed values: they are empty or stale at this point | [evaluation order](evaluation-and-import-order.md#what-exists-at-each-point) |
| `build/*.props` hook (for example the after-SDK-props file) | You need an exact slot in the SDK import sequence: naming derivation before the SDK reads it, or defaults right after the SDK props | A plain `Directory.Build.props` is enough; every hook is one more file to trace | [hook properties](evaluation-and-import-order.md#hook-properties) |
| `Directory.Build.targets` | Targets, and properties that read csproj-body or SDK-computed values; it loads after the body | Defaults a project should be able to override: this file assigns last and wins. It also cannot replace SDK targets, which load after it | [chaining targets](directory-build-layering.md#chaining-targets-parent-last) |
| `build/*.targets` hook (for example the before-SDK-targets file) | Injecting items or references after the body but before the SDK targets consume them | Anything a `Directory.Build.targets` already reaches | [choosing a hook](evaluation-and-import-order.md#choosing-a-hook) |
| Per-project `Project.props` exported to consumers | A project's settings must flow to every consumer: global `Using` items, `InternalsVisibleTo` | Settings that only the project itself needs | [transitive build files](usings-and-transitive-build-files.md#per-project-build-files-that-flow-to-consumers) |
| Command line `-p:` or an environment variable | CI-only switches such as `ContinuousIntegrationBuild`; MSBuild reads an environment variable for a property not yet defined | Settings that must match local builds; secrets. A global property also wins over a file assignment | [CI recipes](ci-pipelines.md#building-testing-and-packing) |
| `global.json` | The SDK version, `rollForward`, and the `dotnet test` runner | Build settings: it is not an MSBuild file | [common build settings](common-build-settings.md#globaljson) |

## Central package management or not

| Options | Choose when | Avoid when | Link |
|---|---|---|---|
| Central management (`ManagePackageVersionsCentrally`) | More than one project shares packages; you want one place to bump, transitive pinning, and global references. It works for every `PackageReference` project, legacy CSPROJ included | A single project, or a sample that must build standalone after a copy (it would lose the central file) | [central package management](central-package-management.md#enabling-it) |
| Versions in each csproj | One project, or throwaway code | Several projects: versions drift and a bump touches every file | [pitfalls](pitfalls.md#central-package-management) |
| Nested `Directory.Packages.props` | A subtree needs its own versions; import the parent with `GetPathOfFileAbove` and use `Update` for the differences | You only need one exception: a conditional `PackageVersion` is lighter | [nested files](central-package-management.md#nested-files-and-lock-files) |
| Off for one project (`ManagePackageVersionsCentrally` false) | A tool or fixture project with its own pinned dependencies | The project is part of the shipped graph | [central package management](central-package-management.md#enabling-it) |

## GlobalPackageReference or injected PackageReference

| Options | Choose when | Avoid when | Link |
|---|---|---|---|
| `GlobalPackageReference` in `Directory.Packages.props` | A development-only package every project needs (analyzers, a versioning tool). NuGet adds `IncludeAssets="Runtime;Build;Native;contentFiles;Analyzers"` and `PrivateAssets="All"`. Needs NuGet 6.4 or the .NET 7.0.100 SDK and later | Runtime libraries: a global reference would reach projects that must not carry them | [GlobalPackageReference](central-package-management.md#globalpackagereference) |
| `PackageReference` injected from a hook file | The set depends on the project kind (tests, hosts, packable libraries) or on an opt-in flag | Packages for all projects: a global reference is simpler | [injected references](usings-and-transitive-build-files.md#centrally-injected-references) |
| Explicit `PackageReference` in the csproj | The dependency is a real part of that project's contract | Boilerplate every project repeats | [central package management](central-package-management.md#file-layout) |

## PackageReference or ProjectReference

| Options | Choose when | Avoid when | Link |
|---|---|---|---|
| `ProjectReference` | The code is in the same repository and builds together. When the referencing project is packed, NuGet turns it into a package dependency | The referenced project is an application, or a layering rule forbids the edge | [packaging](packaging-and-versioning.md#sibling-dependency-ranges) |
| `PackageReference` | The dependency is external, or consumed from a feed at a pinned version, or built by another repository | A sibling project in the same solution: you would build and version the same code twice | [central package management](central-package-management.md#enabling-it) |
| `PackageReference` with `PrivateAssets="all"` | Build-time-only tools and analyzers that must not flow to consumers | A dependency consumers need at run time | [injected references](usings-and-transitive-build-files.md#centrally-injected-references) |

## .slnx or .sln

| Options | Choose when | Avoid when | Link |
|---|---|---|---|
| `.slnx` | A new solution: `dotnet new sln` creates it from the .NET 10 SDK, and `dotnet sln` edits it | A tool in your chain cannot read `.slnx`: check each IDE and CI tool before migrating | [solutions](solutions-slnx-slnf.md#which-format) |
| `.sln` | A tool in the chain still needs the classic format | New solutions without that constraint | [upgrade guide](upgrade-guide.md#sln-to-slnx) |
| Both side by side | Only for a short migration window | Long term: two files to keep in sync | [keeping solutions in sync](solutions-slnx-slnf.md#keeping-solutions-in-sync) |

## Solution filter or separate solution

| Options | Choose when | Avoid when | Link |
|---|---|---|---|
| Solution filter (`.slnf`) | A CI job or a team builds a subset of one solution: `dotnet build <file>.slnf`. Every project listed must also be in the solution | The subset needs projects the main solution does not contain | [solution filters](solutions-slnx-slnf.md#solution-filters-slnf) |
| Separate solution | The subset has its own lifecycle, folders or solution-level settings | You only want fewer projects in a job: a filter is cheaper to maintain | [which format](solutions-slnx-slnf.md#which-format) |
| Editing a filter | Add or remove projects by hand on the .NET 10 SDK; `dotnet sln` handles `.slnf` for `add` and `remove` only from .NET 11 (`list` from 9.0.3xx) | Scripts that assume `dotnet sln <filter> add` works today | [dotnet sln commands](solutions-slnx-slnf.md#dotnet-sln-commands) |

## Single targeting, multi-targeting or netstandard2.0

| Options | Choose when | Avoid when | Link |
|---|---|---|---|
| Single modern TFM (`net10.0`) | Applications and internal libraries; keep every project of an application on one .NET version | A library that must reach .NET Framework consumers | [project kinds](project-kinds-and-sdks.md#multi-targeting) |
| `netstandard2.0` only | Sharing code with .NET Framework and every other .NET with one build; the .NET Standard guidance still recommends it for that | You need modern APIs: nothing newer than 2.1 will be released | [deprecations](deprecations.md#target-frameworks-and-support) |
| Multi-target `netstandard2.0` plus a modern TFM | A published library: reach plus current APIs, which most widely used libraries do | A short-lived or internal library: every TFM adds an inner build, and per-TFM package versions | [project kinds](project-kinds-and-sdks.md#multi-targeting) |
| `netstandard2.1` | Sharing between Mono and .NET Core 3.x | .NET Framework is a target (it does not support 2.1), or you can use a modern TFM | [deprecations](deprecations.md#target-frameworks-and-support) |
| `netstandard1.x` | Never for new code: warning NETSDK1215 since .NET 9 | Always | [deprecations](deprecations.md#target-frameworks-and-support) |

## VersionOverride or conditional PackageVersion

| Options | Choose when | Avoid when | Link |
|---|---|---|---|
| Conditional `PackageVersion` in `Directory.Packages.props` | The version differs by target framework, for example a package that dropped `netstandard2.0` | A single project is the only exception | [conditional versions](central-package-management.md#conditional-versions) |
| `VersionOverride` on one `PackageReference` | One project must differ and the reason is documented in a comment | It spreads: set `CentralPackageVersionOverrideEnabled` to false to make it an error | [VersionOverride](central-package-management.md#versionoverride) |
| A pin through transitive pinning | A vulnerable or conflicting transitive version must be raised for the whole graph | A library: pins become explicit dependencies in its package | [transitive pinning](central-package-management.md#transitive-pinning) |

## Custom target, inline task, Exec or compiled task

| Options | Choose when | Avoid when | Link |
|---|---|---|---|
| Built-in tasks in a target (`Copy`, `WriteLinesToFile`, `Delete`, `Error`) | File work and verification: cross-platform, no process | The built-ins cannot express the logic | [built-in tasks](custom-targets-and-tasks.md#built-in-tasks) |
| Property function or item transform | String, path or version logic with no side effects | Anything with I/O or branching that gets hard to read | [property functions](properties-items-conditions.md#property-functions) |
| `Exec` | You must run an existing tool; always quote paths and declare `Inputs` and `Outputs` | Shell syntax (`cmd /c`, `bash -c`) that differs between operating systems | [running tools](custom-targets-and-tasks.md#running-tools-with-exec) |
| Inline task | A small amount of C# used by one repository | Large logic or reuse: it has no tests and compiles at build time | [inline and compiled tasks](custom-targets-and-tasks.md#inline-and-compiled-tasks) |
| Compiled task assembly | Reusable or tested logic. Since .NET 10, `msbuild.exe` and Visual Studio 2026 can run .NET tasks declared with `Runtime="NET"` | A one-off: packaging and loading cost more than the logic | [inline and compiled tasks](custom-targets-and-tasks.md#inline-and-compiled-tasks) |

## Lock files or not

| Options | Choose when | Avoid when | Link |
|---|---|---|---|
| `RestorePackagesWithLockFile` with the file committed | An application or tool at the start of the dependency chain, and CI should fail on drift (`--locked-mode`) | A library that nobody ships directly: consumers do not use its lock file | [nuget-configuration.md](nuget-configuration.md#lock-files) |
| No lock file, central management with exact versions | Libraries, and repositories where exact `PackageVersion` entries already fix the graph | Floating versions (`4.*`): the graph can change on any restore | [central package management](central-package-management.md#bumping-versions) |
| Lock file plus a pinned SDK | You want locked mode to survive SDK updates: implicit package versions change with the SDK, so set `rollForward` to `disable` in `global.json` | A team that updates the SDK often | [common build settings](common-build-settings.md#globaljson) |

## Framework-dependent, self-contained or Native AOT

| Options | Choose when | Avoid when | Link |
|---|---|---|---|
| Framework-dependent (the default; a runtime identifier no longer implies self-contained for `net8.0` and later) | The runtime is installed or managed outside the app: smaller output, and runtime security updates reach the app without a rebuild | The target machine has no .NET runtime | [runtime identifiers](publish-aot-trimming.md#single-file-self-contained-and-runtime-identifiers) |
| Self-contained (`SelfContained` or `PublishSelfContained` true, with a runtime identifier) | You must ship the runtime with the app | You rely on the host to service the runtime: an app with its own copy gets no runtime security updates until you republish | [deprecations](deprecations.md#sdk-properties-and-switches) |
| Native AOT (`PublishAot`) | Startup time and size matter and the code is trim- and AOT-safe; it implies self-contained during `dotnet publish` | Reflection-heavy code without annotations | [publish, AOT, trimming](publish-aot-trimming.md#the-properties-and-what-they-switch-on) |

## One nuget.config or several

| Options | Choose when | Avoid when | Link |
|---|---|---|---|
| One repository-root `nuget.config` with `<clear />` | Always the baseline: every machine and CI job restores from the same sources | Never skip the `<clear />`: user and machine sources would leak in | [nuget-configuration.md](nuget-configuration.md#a-repository-nugetconfig) |
| An extra `nuget.config` in a subtree | A subtree (samples, a fixture) needs another feed; collections merge, so add `<clear />` to replace | Casual use: a file in a project folder does not apply to that project when you restore its solution, and restoring the project alone behaves differently | [hierarchy](nuget-configuration.md#hierarchy-and-clear) |
| User-level file | Credentials and per-developer settings such as a proxy | Sources and mappings that the whole team must share | [authenticated feeds](nuget-configuration.md#authenticated-feeds) |

## Test runner

| Options | Choose when | Avoid when | Link |
|---|---|---|---|
| Microsoft.Testing.Platform mode (`global.json` runner) | Every test project uses a framework that supports MTP 1.7 or later; you want `--solution`, `--project` and extension options | A VSTest-only project is in scope: it becomes an error | [test projects](test-projects.md#runner-and-coverage) |
| VSTest mode (the default) | Some framework or tool still needs VSTest | MTP projects run through the legacy bridge: support ends in MTP version 2 with the .NET 10 SDK | [deprecations](deprecations.md#testing) |

## Organizing a multi-project solution

| Options | Choose when | Avoid when | Link |
|---|---|---|---|
| Feature- or product-first folders (`src/<Area>/...`, with shared code and hosts in folders of their own) | Several products or bounded areas share one repository: each area owns its projects, and a few dependency rules keep areas apart | One product: a flat `src/` is enough | [architecture tests](test-projects.md#architecture-tests-that-parse-build-files) |
| Layer-first folders (`src/Core`, `src/Infrastructure`, `src/Web`) | One product whose layers are the main axis of change | Several products: every layer folder mixes products, and cross-product edges hide inside a layer | [solution folders](solutions-slnx-slnf.md#solution-folders-mirror-the-disk) |

- Classify projects by convention (folder, or a suffix such as `.Abstractions`) rather than per-project metadata, so an
  architecture test can enforce dependency direction for every project.
- Keep package id = assembly name = root namespace, derived from the path ([naming](naming-and-namespace-derivation.md)).
- `test/` mirrors `src/` with a `.Tests` suffix; an acyclic graph and the dependency rules are architecture tests, not
  review comments.

## Build-performance notes

- **Each target framework is another inner build.** Multi-target only where consumers need it.
- **Filters and per-job solutions cut restore and build time** because the project set is smaller; keep them in sync with the solution.
- **Lock files and central versions churn restore.** A version edit invalidates the restore of every project; see [central package management](central-package-management.md#build-performance-notes).
- **Hook files are cheap to evaluate but costly to understand.** Add one only for a slot a `Directory.Build.*` file cannot reach.

## Sources

- https://learn.microsoft.com/en-us/visualstudio/msbuild/customize-by-directory
- https://learn.microsoft.com/en-us/nuget/consume-packages/central-package-management
- https://learn.microsoft.com/en-us/nuget/consume-packages/package-references-in-project-files
- https://learn.microsoft.com/en-us/nuget/reference/msbuild-targets
- https://learn.microsoft.com/en-us/dotnet/standard/net-standard
- https://learn.microsoft.com/en-us/dotnet/core/tools/dotnet-sln
- https://learn.microsoft.com/en-us/dotnet/core/testing/unit-testing-with-dotnet-test
- https://learn.microsoft.com/en-us/dotnet/core/whats-new/dotnet-10/sdk
- https://learn.microsoft.com/en-us/dotnet/core/tools/global-json

Verified against .NET SDK 10.0.401 (MSBuild) on 2026-12-02.
