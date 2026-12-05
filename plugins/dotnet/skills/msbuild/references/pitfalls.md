# Common pitfalls

Frequent mistakes in MSBuild, NuGet and solution files, each with the fix and the reference that explains it.

Applies to: .NET SDK 8–10+ (MSBuild, NuGet)

## Contents

- [How to use this list](#how-to-use-this-list)
- [Evaluation order](#evaluation-order)
- [Layering](#layering)
- [Conditions and property functions](#conditions-and-property-functions)
- [Central package management](#central-package-management)
- [Naming and namespaces](#naming-and-namespaces)
- [Items and globs](#items-and-globs)
- [Targets and incrementality](#targets-and-incrementality)
- [Packaging and versioning](#packaging-and-versioning)
- [Test projects](#test-projects)
- [Native AOT, trimming and runtime identifiers](#native-aot-trimming-and-runtime-identifiers)
- [Solutions and filters](#solutions-and-filters)
- [CI and restore](#ci-and-restore)
- [Build-performance notes](#build-performance-notes)
- [Sources](#sources)

## How to use this list

Each row is **Mistake**, **Fix**, **Link**. Entries marked "verified" were reproduced locally, most with `dotnet msbuild -getProperty` on SDK
10.0.401, which evaluates without building; a row names its version when it differs. Check a suspect value with `dotnet run --file <skill-dir>/scripts/msbuild-inspect.cs -- <csproj> origin <Property>`
before changing anything, and run `dotnet run --file <skill-dir>/scripts/lint-build-files.cs -- <repo-root>` after.

## Evaluation order

| Mistake | Fix | Link |
|---|---|---|
| Setting a value the SDK reads in its props phase (naming inputs, packability-gated groups) in the csproj body | Put it in a `Directory.Build.props`; the body is evaluated after the SDK props | [the csproj body is too late](evaluation-and-import-order.md#the-csproj-body-is-too-late) |
| Reading `$(Configuration)` in a `Directory.Build.props` and expecting `Debug`: the value is empty unless `-c` or `-p:Configuration=` was passed (verified: `[]` without, `[Release]` with) | Branch on `Configuration` in `Directory.Build.targets` (it sees `Debug` there) or in a target | [what exists at each point](evaluation-and-import-order.md#what-exists-at-each-point) |
| Reading `$(TargetFramework)` in a `Directory.Build.props` (verified empty: the csproj sets it later) | Move the TFM-conditioned group to `Directory.Build.targets` or a hook that loads after the body | [hook properties](evaluation-and-import-order.md#hook-properties) |
| Reading `$(PackageId)` in a `Directory.Build.targets` (verified empty: the SDK computes the default later) | Read it inside a target, or derive the value from `$(AssemblyName)`, which is already set | [what exists at each point](evaluation-and-import-order.md#what-exists-at-each-point) |
| Defining a same-named target in `Directory.Build.targets` to replace an SDK target. The file loads after `Microsoft.Common.CurrentVersion.targets` but before `Microsoft.NET.Sdk.targets` (verified), so the SDK's later definition wins | Hook with `BeforeTargets` or `AfterTargets`, or change the properties the target reads | [import sequence](evaluation-and-import-order.md#import-sequence-of-an-sdk-style-project) |
| Setting `ArtifactsPath` or `UseArtifactsOutput` in a csproj: NETSDK1199, the SDK needs them before the body | Set them in a `Directory.Build.props` or on the command line | [evaluation order](evaluation-and-import-order.md#the-csproj-body-is-too-late) |
| Testing TFM constants such as `$(DefineConstants.Contains('NET9_0_OR_GREATER'))` in a `Condition`: not computed at evaluation time since the .NET 10 SDK | `$([MSBuild]::IsTargetFrameworkCompatible('$(TargetFramework)', 'net9.0'))` | [deprecations](deprecations.md#msbuild-and-sdk-behavior) |
| Reading a property before its definition: an undefined property is the empty string, with no warning | Find the real definition order with `msbuild-inspect.cs origin`; reorder or use a later hook | [diagnostics](diagnostics-and-troubleshooting.md#start-with-evaluation-not-a-build) |

## Layering

| Mistake | Fix | Link |
|---|---|---|
| A nested `Directory.Build.props` that does not import its parent: MSBuild stops at the nearest file, so the parent settings vanish | First element: `<Import Project="$([MSBuild]::GetPathOfFileAbove('Directory.Build.props', '$(MSBuildThisFileDirectory)../'))" />` | [chaining props](directory-build-layering.md#chaining-props-parent-first) |
| A nested `Directory.Build.targets` that imports its parent first, so parent targets cannot see the child's overrides | Import the parent last | [chaining targets](directory-build-layering.md#chaining-targets-parent-last) |
| Default-if-unset guards (`Condition=" '$(X)' == '' "`) in a nested props file: the imported parent already assigned `X`, so the guard never fires | Guards belong in the root file; a nested file assigns unconditionally after the import | [folder overrides](directory-build-layering.md#folder-overrides) |
| Two hook files setting the same property: the later import wins silently | One hook file per concern; check the winner with `msbuild-inspect.cs origin` | [one hook file per concern](directory-build-layering.md#one-hook-file-per-concern) |
| Name-segment conditions with `Contains('Tests')`, which also match `Contests` | Anchor on the segment: `EndsWith('.Tests')` or an exact segment test | [name-segment conditions](directory-build-layering.md#name-segment-conditions) |
| Per-configuration defaults set in a props file that loads before `Configuration` exists | Condition them in the targets-phase file | [per-configuration defaults](directory-build-layering.md#per-configuration-defaults) |

## Conditions and property functions

| Mistake | Fix | Link |
|---|---|---|
| Mixing `And` and `Or` without parentheses: warning MSB4130; `And` binds tighter than `Or` (verified) | `( A And B ) Or C`; treat MSB4130 as a bug, especially with warnings as errors | [conditions](properties-items-conditions.md#conditions) |
| Comparing two-part versions with `>` or `<`: both parse as decimals, so `'1.10' > '1.9'` is false (verified) | `$([MSBuild]::VersionGreaterThan('1.10', '1.9'))` (verified true); four-part strings compare as `System.Version` | [conditions](properties-items-conditions.md#conditions) |
| Mixing part counts: `'1.1' < '1.1.0'` is true because `System.Version` treats the missing parts as -1 (verified) | Always compare with the `[MSBuild]::Version*` functions, or write the same number of parts | [property functions](properties-items-conditions.md#property-functions) |
| `$(S.TrimEnd('.Tests'))` to cut a suffix: it trims a character set, so `MyProduct.Tests` becomes `MyProduc` (verified) | `Substring` with the suffix length, or an anchored regex | [stripping suffixes](naming-and-namespace-derivation.md#stripping-suffixes) |
| `'$(Flag)' != 'false'` to mean "on": also true when the property is unset | Compare to the positive value: `'$(Flag)' == 'true'` | [conditions](properties-items-conditions.md#conditions) |
| Unquoted or unpadded operands, `Condition="$(X)==''"`, which break on empty values and spaces | Quote both sides and pad: `Condition=" '$(X)' == '' "` | [style](style.md#conditions-and-values) |
| Using `@(Item)` in a property condition outside a target: items are evaluated after properties | Move the logic into a target, or condition an item | [conditions](properties-items-conditions.md#conditions) |

## Central package management

| Mistake | Fix | Link |
|---|---|---|
| A `Version` on a `PackageReference` under central management: NU1008 | Remove it; add a `PackageVersion` | [errors at a glance](central-package-management.md#errors-at-a-glance) |
| A bare `PackageReference` with no `PackageVersion`: NU1010 | Add the `PackageVersion` with the same id | [errors at a glance](central-package-management.md#errors-at-a-glance) |
| A `PackageReference` with no version when central management is off: an NU1015 error since the .NET 10 SDK (it was warning NU1604) | Add a version, or turn central management on | [deprecations](deprecations.md#nuget-and-restore-behavior) |
| Several package sources with central management and no source mapping: warning NU1507 | Add package source mapping or keep one source | [nuget-configuration.md](nuget-configuration.md#package-source-mapping) |
| Assuming `Directory.Packages.props` chains like `Directory.Build.props`: only the nearest file loads | Import the parent explicitly with `GetPathOfFileAbove` | [nested files](central-package-management.md#nested-files-and-lock-files) |
| `VersionOverride` scattered across projects (an error when `CentralPackageVersionOverrideEnabled` is false) | A conditional `PackageVersion` for the exception | [conditional versions](central-package-management.md#conditional-versions) |
| Transitive pins in a library: pinned packages become explicit nuspec dependencies, and a pin below a dependency's floor is NU1109 | Pin only with a reason; prefer pins in applications | [transitive pinning](central-package-management.md#transitive-pinning) |
| A `PackageVersion` for an implicit SDK package: NU1009 | Delete it; override the SDK metadata | [NU1009](central-package-management.md#implicit-sdk-pack-references-nu1009) |

## Naming and namespaces

| Mistake | Fix | Link |
|---|---|---|
| `AssemblyName` set in the csproj body while a props-phase hook derived `PackageId` from the project name: `PackageId` stays `Contoso.b` while `AssemblyName` is `Custom.Name` (verified) | Override the derivation input in the folder's `Directory.Build.props`, not the output in the csproj | [why the csproj is too late](naming-and-namespace-derivation.md#why-the-csproj-is-too-late) |
| Deriving from `$(AssemblyName)` in a `Directory.Build.props`: it is still empty there (verified) | Derive from `$(MSBuildProjectName)`, which exists from the start | [the model](naming-and-namespace-derivation.md#the-model) |
| Plain SDK expectations in a layered repo: without a hook, `PackageId` does follow `AssemblyName` (verified) | Know which layer owns the derivation before debugging | [inputs and outputs](naming-and-namespace-derivation.md#inputs-and-outputs) |

## Items and globs

| Mistake | Fix | Link |
|---|---|---|
| A project folder nested inside another project's folder: the outer default globs include the inner `obj/*.cs` and the build fails with CS0579 duplicate attributes | Exclude the nested folders in a shared props file, or stop nesting | [glob hygiene](directory-build-layering.md#nested-projects-glob-hygiene) |
| An explicit `<Compile Include="**/*.cs" />` in an SDK project: NETSDK1022 duplicate items | Use `Remove` or `Update`, or set `EnableDefaultCompileItems` to false | [properties, items, conditions](properties-items-conditions.md#items) |
| `<PackageReference Update=...>` in a shared file imported before the csproj declares the item: `Update` touches only items that already exist | Declare metadata with `Include` in the shared file, or import the shared file later | [injected references](usings-and-transitive-build-files.md#centrally-injected-references) |
| A target that writes generated sources into the source tree, which the next evaluation then globs twice | Write under `$(IntermediateOutputPath)` and add the file as `Compile` inside the target | [generating files](custom-targets-and-tasks.md#generating-files) |

## Targets and incrementality

| Mistake | Fix | Link |
|---|---|---|
| Two targets with `BeforeTargets="CoreCompile"` that assume an order: no order is guaranteed | Chain with `DependsOnTargets`, or merge them into one target | [ordering rules](custom-targets-and-tasks.md#ordering-rules) |
| No `Inputs` and `Outputs`: the target runs on every build | Declare both; list the project file as an input | [incremental targets](custom-targets-and-tasks.md#incremental-targets) |
| Expecting edits to shared props to invalidate an incremental target: `$(MSBuildAllProjects)` lists the project file but no shared props file (verified) | Add the shared file to `Inputs` explicitly, or touch the project file | [incremental targets](custom-targets-and-tasks.md#incremental-targets) |
| Side effects (`Exec`, `Copy`) hooked before `CoreCompile` without a guard: they also run in IDE design-time builds | `Condition=" '$(DesignTimeBuild)' != 'true' "`, the guard the SDK itself uses | [scoping a target](custom-targets-and-tasks.md#scoping-a-target) |
| `Exec` with shell-specific syntax (`cmd /c`, `bash -c`): breaks on the other operating system | Built-in tasks (`Copy`, `WriteLinesToFile`, `Delete`) or a `dotnet` tool | [built-in tasks](custom-targets-and-tasks.md#built-in-tasks) |
| Hooking underscore-prefixed targets (`_Something`): private, renamed without notice | Hook documented targets such as `CoreCompile`, `Build`, `Pack` | [choosing a hook target](custom-targets-and-tasks.md#choosing-a-hook-target) |
| A task assembly built for .NET only, loaded by `msbuild.exe` or Visual Studio: it works since .NET 10 only with `Runtime="NET"` and `TaskFactory="TaskHostFactory"` on the `UsingTask` | Declare both attributes, or multi-target the task | [inline and compiled tasks](custom-targets-and-tasks.md#inline-and-compiled-tasks) |

## Packaging and versioning

| Mistake | Fix | Link |
|---|---|---|
| `PackageLicenseUrl` (NU5125) or `PackageIconUrl` (NU5048) | `PackageLicenseExpression` or `PackageLicenseFile`; `PackageIcon` plus a packed file | [deprecations](deprecations.md#packaging-metadata) |
| `PackageIcon`, `PackageReadmeFile` or `PackageLicenseFile` set but the file not packed | `<None Include="..." Pack="true" PackagePath="" />` for each | [pack metadata](packaging-and-versioning.md#pack-metadata) |
| More than one of `PackageLicenseExpression`, `PackageLicenseFile`, `PackageLicenseUrl` | Keep exactly one | [license file](packaging-and-versioning.md#license-file) |
| `IncludeSymbols` without `SymbolPackageFormat=snupkg`: you get the legacy `.symbols.nupkg`, and the nuget.org symbol server accepts only `.snupkg` | Set both properties | [signing-and-reproducibility.md](signing-and-reproducibility.md#symbol-packages) |
| `PublishRepositoryUrl` left unset: the repository URL is not written to the package (the SDK flows it only on opt-in) | Set it to `true` in the repository defaults | [SourceLink and symbols](packaging-and-versioning.md#sourcelink-symbols-and-deterministic-paths) |
| A time-based `FileVersion` or `AssemblyVersion` (`$([System.DateTime]::Now)`): the inputs change on every build, breaking incrementality and determinism | Derive versions from `VersionPrefix`, a tag or the commit | [version properties](packaging-and-versioning.md#version-properties) |
| Everything packable by default: tests, hosts and tools get packed | `IsPackable` false by folder, true only where intended | [packability by folder](packaging-and-versioning.md#packability-by-folder) |
| Different `-c` or `-p:` values for build and pack: pack with `--no-build` reuses the earlier output as it is | Pass the same values to every step, or keep them in props | [CI recipes](ci-pipelines.md#building-testing-and-packing) |

## Test projects

| Mistake | Fix | Link |
|---|---|---|
| `dotnet test MySolution.sln` after enabling the Microsoft.Testing.Platform mode: the positional form is the VSTest mode, and SDK 10.0.201 fails with "should be via '--solution'" (10.0.401 still accepted it) | `dotnet test --solution MySolution.sln` or `--project <csproj>`, which work on every band | [test projects](test-projects.md#runner-and-coverage) |
| Mixing VSTest and Microsoft.Testing.Platform projects under one runner: unsupported; with the `global.json` opt-in a VSTest-only project is an error | Move every test project to one platform | [deprecations](deprecations.md#testing) |
| `--report-trx` or `--coverage` without the extension package: the run fails with exit code 5 | Reference `Microsoft.Testing.Extensions.TrxReport` or `Microsoft.Testing.Extensions.CodeCoverage` | [CI recipes](ci-pipelines.md#test-results-and-coverage) |
| Leaving `TestingPlatformDotnetTestSupport` set after switching to the new mode | Remove it (and the capture and show-failure properties) | [deprecations](deprecations.md#testing) |
| A test module with zero tests fails with exit code 8 | Fix discovery or filters; `--ignore-exit-code 8` only on purpose | [test projects](test-projects.md#running-tests) |
| Reading repeated `--filter-trait` values as AND (`Category=Docker` plus `Leg=Linux`): they are OR, so the leg runs both sets (verified, xUnit.net 4.0.1) | One leg trait per class; exclude with `--filter-not-trait` | [tiers and filters](test-projects.md#tiers-and-filters) |

## Native AOT, trimming and runtime identifiers

| Mistake | Fix | Link |
|---|---|---|
| `IsAotCompatible` on a project that targets `netstandard2.0` or an old TFM: NETSDK1210 | Condition it on `IsTargetFrameworkCompatible(..., 'net8.0')` | [publish, AOT, trimming](publish-aot-trimming.md#isaotcompatible-as-a-repository-default) |
| `RuntimeIdentifier` in a shared props file and a solution build: NETSDK1134 | Set the RID per project, or pass it at publish time | [runtime identifiers](publish-aot-trimming.md#single-file-self-contained-and-runtime-identifiers) |
| Expecting a RID to make the app self-contained (not so for net8.0 and later) or `PublishAot` to apply to `build` | Set `SelfContained` or `PublishSelfContained` explicitly; AOT and single-file imply it on publish only | [deprecations](deprecations.md#sdk-properties-and-switches) |
| An unconditional `KnownILCompilerPack` pin kept after an SDK update: it rolls the newer bundled ILCompiler pack back to the pinned version | Apply the pin only while the bundled `ILCompilerPackVersion` is older (`VersionLessThan`) | [pinning the AOT compiler pack](publish-aot-trimming.md#pinning-the-aot-compiler-pack) |
| `PublishAot` build errors surfacing only at publish | Run the analyzers during build with `IsAotCompatible` and triage with `aot-warnings.cs` | [triage](publish-aot-trimming.md#triage-with-aot-warningscs) |

## Solutions and filters

| Mistake | Fix | Link |
|---|---|---|
| A project on disk missing from the `.slnx`, or a `.slnf` that lists a project the solution lacks | Run `lint-build-files.cs`; add the project with `dotnet sln add` | [keeping solutions in sync](solutions-slnx-slnf.md#keeping-solutions-in-sync) |
| Running `dotnet sln <filter>.slnf add` on the .NET 10 SDK: `.slnf` support for `add` and `remove` arrives in the .NET 11 SDK (`list` works from 9.0.3xx) | Edit the filter JSON by hand | [solution filters](solutions-slnx-slnf.md#solution-filters-slnf) |
| `dotnet build -o <dir>` on a solution: NETSDK1194, every project would write to one folder | Use `--artifacts-path` or the artifacts output layout | [solution filters](solutions-slnx-slnf.md#solution-filters-slnf) |
| Hand-editing `.sln` during a migration | `dotnet sln <file>.sln migrate`, then review the `.slnx` | [upgrade-guide.md](upgrade-guide.md#sln-to-slnx) |

## CI and restore

| Mistake | Fix | Link |
|---|---|---|
| `msbuild -t:restore,build` in one call: restore and build evaluate with different global properties | `-restore` with the build target, or `dotnet build` | [CI recipes](ci-pipelines.md#building-testing-and-packing) |
| `cache: true` in `actions/setup-dotnet` with no `packages.lock.json`: the action fails | Commit lock files, or use `actions/cache` keyed on `Directory.Packages.props` | [CI recipes](ci-pipelines.md#github-actions) |
| Locked-mode restore failing after an SDK bump: implicit package versions changed | Pin the SDK in `global.json` with `rollForward` set to `disable` | [common build settings](common-build-settings.md#globaljson) |
| Committing lock files for libraries that no one ships directly: NuGet does not use them for consumers | Commit them for applications and tools only | [nuget-configuration.md](nuget-configuration.md#lock-files) |
| Audit warnings as errors everywhere: a new advisory breaks unrelated builds | `WarningsNotAsErrors` for NU1901 to NU1904 and a dedicated audit job | [nuget-configuration.md](nuget-configuration.md#nuget-audit) |
| `ContinuousIntegrationBuild` on in local builds: it turns on `DeterministicSourcePaths` (verified), so source paths are remapped and debugging can lose the source | Enable it only when a CI environment variable is present | [signing-and-reproducibility.md](signing-and-reproducibility.md#reproducible-build-settings) |
| `No test projects were found.` (exit code 1) from `dotnet test --no-build` in a fresh test job (MTP mode, verified on SDK 10.0.404 and 11.0.100): the package cache is empty and `--no-build` implies `--no-restore` | `dotnet restore <project>` before the test step | [fanning tests out](ci-pipelines.md#fanning-tests-out-across-jobs) |
| `dotnet test` after a build without `--no-build`: it compiles again under a test slot and the test CPU limit | Build once, then `dotnet test --no-build`, both through the gate | [build-gate.md](build-gate.md#classification) |

## Build-performance notes

- **Time-based values defeat every cache.** A version or file stamp that changes per build forces recompilation, repacking and re-hashing.
- **Shared props are evaluation inputs, not target inputs.** Editing them re-evaluates every project but does not rerun incremental targets (`$(MSBuildAllProjects)` lists no shared props file, verified).
- **Nested project folders multiply globbing.** Each outer project walks the inner tree before the excludes apply.
- **Churn in `Directory.Packages.props` invalidates the restore of every project**, so batch version bumps.
- **Two restore runs per job** (once explicit, once implicit) double the audit and feed traffic; restore once and pass `--no-restore`.

## Sources

- https://learn.microsoft.com/en-us/visualstudio/msbuild/msbuild-conditions
- https://learn.microsoft.com/en-us/visualstudio/msbuild/property-functions
- https://learn.microsoft.com/en-us/visualstudio/msbuild/build-process-overview
- https://learn.microsoft.com/en-us/dotnet/core/tools/sdk-errors/
- https://learn.microsoft.com/en-us/dotnet/core/compatibility/sdk/10.0/defineconstants-not-available-at-evaluation
- https://learn.microsoft.com/en-us/dotnet/core/compatibility/10.0
- https://learn.microsoft.com/en-us/nuget/consume-packages/central-package-management
- https://learn.microsoft.com/en-us/nuget/reference/errors-and-warnings/nu1008
- https://learn.microsoft.com/en-us/nuget/reference/errors-and-warnings/nu1010
- https://learn.microsoft.com/en-us/nuget/reference/msbuild-targets
- https://learn.microsoft.com/en-us/nuget/create-packages/symbol-packages-snupkg
- https://learn.microsoft.com/en-us/dotnet/core/tools/dotnet-test-mtp
- https://learn.microsoft.com/en-us/dotnet/core/tools/dotnet-sln
- https://learn.microsoft.com/en-us/dotnet/core/whats-new/dotnet-10/sdk
- https://github.com/actions/setup-dotnet

Verified against .NET SDK 10.0.401 (MSBuild) on 2026-12-02.
