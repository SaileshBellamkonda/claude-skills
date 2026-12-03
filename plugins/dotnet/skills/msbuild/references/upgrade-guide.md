# Upgrade guide

Step-by-step migrations: `packages.config` to `PackageReference`, legacy project files to SDK-style, `.sln` to `.slnx`, adopting central package management, and bumping the target framework.

Applies to: .NET SDK 8–10+ (MSBuild, NuGet)

## Contents

- [Order of upgrades](#order-of-upgrades)
- [packages.config to PackageReference](#packagesconfig-to-packagereference)
- [Legacy csproj to SDK-style](#legacy-csproj-to-sdk-style)
- [.sln to .slnx](#sln-to-slnx)
- [Adopting central package management](#adopting-central-package-management)
- [Target-framework bump checklist](#target-framework-bump-checklist)
- [Verification](#verification)
- [Build-performance notes](#build-performance-notes)
- [Sources](#sources)

## Order of upgrades

Do one migration per change, build and test between them, and keep each change revertible.

| Step | Migration | Why this order |
|---|---|---|
| 1 | `packages.config` to `PackageReference` | SDK-style projects and central package management both need it |
| 2 | Legacy project file to SDK-style | A thin project file is what shared `Directory.Build.*` files assume |
| 3 | Central package management | Needs `PackageReference` items without versions |
| 4 | `.sln` to `.slnx` | Independent of the others; do it when every tool in the chain reads `.slnx` |
| 5 | Target-framework bump | Last, in its own change, so failures have one cause |

## packages.config to PackageReference

`packages.config` is the legacy format; SDK-style projects always use `PackageReference`, and `dotnet restore` does not restore `packages.config` (`msbuild -t:restore -p:RestorePackagesConfig=true` does, from MSBuild 16.5).

**With Visual Studio** (2017 15.7 or later):

1. Open the solution. Right-click **References** or `packages.config` and choose **Migrate packages.config to PackageReference...**. If the entry is missing, run any NuGet action first (open the package manager, restore, or build); it never appears for ASP.NET and C++ projects.
2. The migrator sorts packages into **top-level** and **transitive**. Packages with assets that do not flow transitively (`build`, `buildCrossTargeting`, `contentFiles`, `analyzers`) and development dependencies are kept top-level automatically; mark others top-level by hand when you want them pinned.
3. Review the compatibility report, then confirm. A backup lands in `MigrationBackup\<guid>\<project>\` together with the report.
4. Build and test. To roll back, copy the project file and `packages.config` from the backup, delete `obj`, and run `update-package -reinstall` in the Package Manager Console.

**Without Visual Studio**: add a `PackageReference` for each top-level package (not for its dependencies), delete `packages.config`, remove the `HintPath` references into the old `packages` folder and the imports of package props and targets from it, then restore with the `dotnet` CLI.

**Packages that behave differently** under `PackageReference` (the migrator reports them):

| Package feature | Under `PackageReference` |
|---|---|
| `install.ps1`, `uninstall.ps1` | Not run |
| `content` folder | Ignored; packages need `contentFiles` |
| XDT transforms (`web.config.install.xdt`) | Not applied |
| Assemblies at the root of `lib` | Ignored; a target-framework folder is required |

After migrating a packable project, move the `.nuspec` metadata into MSBuild properties and pack with MSBuild; on Visual Studio 2022 and earlier a non-SDK project also needs the `NuGet.Build.Tasks.Pack` package (remove it on Visual Studio 2026).

## Legacy csproj to SDK-style

SDK-style also works for .NET Framework projects, so Microsoft recommends converting before any port to .NET. The .NET Upgrade Assistant is officially deprecated; use the GitHub Copilot modernization chat agent (Visual Studio 2026, or Visual Studio 2022 17.14.16 and later) or convert by hand. Review any converter's output; none replaces the checklist below.

| Legacy | SDK-style |
|---|---|
| `<Project ToolsVersion=... xmlns=...>` plus imports of `Microsoft.Common.props` and `.targets` | `<Project Sdk="Microsoft.NET.Sdk">` |
| `TargetFrameworkVersion` (`v4.7.2`) | `TargetFramework` (`net472`) |
| One `Compile Include` per file | Delete them: default globs include `**/*.cs`; leftover explicit items give NETSDK1022 |
| `Properties\AssemblyInfo.cs` | Generated from project properties (`GenerateAssemblyInfo` defaults to `true`); delete the file, or set the property to `false` to keep it, or hit duplicate-attribute errors |
| `packages.config` | `PackageReference`; see above |
| `PreBuildEvent`, `PostBuildEvent` with `$(ProjectDir)` macros | Targets named `PreBuild` or `PostBuild` with `BeforeTargets` or `AfterTargets` |
| Per-project copies of shared settings | `Directory.Build.props`; [layering](directory-build-layering.md#chaining-props-parent-first) |
| ASP.NET apps for .NET Framework | Only limited `PackageReference` support; check before converting |

Converting without losing settings:

1. Before editing, record the effective values with evaluation only: `dotnet msbuild <csproj> -getProperty:TargetFramework,OutputType,AssemblyName,RootNamespace,Nullable,LangVersion` (add `-getItem:Compile` to compare the source lists).
2. Convert, then record the same values and compare.
3. Delete every property that now equals the SDK default or a value in `Directory.Build.props`; keep an opt-out only with a reason comment. See [project kinds](project-kinds-and-sdks.md#the-thin-csproj).

## .sln to .slnx

`dotnet new sln` creates an `.slnx` from the .NET 10 SDK on; an `.sln` is not deprecated. Migrate with:

```text
dotnet sln <file>.sln migrate
```

It writes an `.slnx` beside the `.sln` and fails when you pass an `.slnx`, or when an `.slnx` of that name already exists.

1. Compare `dotnet sln <file>.sln list` with `dotnet sln <file>.slnx list`.
2. Update every solution filter (`.slnf`) to point at the new file and check it with `dotnet sln <filter>.slnf list` (supported since SDK 9.0.3xx).
3. Point CI and scripts at the `.slnx`; build it once through the gate (see [Verification](#verification)).
4. Delete the `.sln` only after every IDE and tool in your chain opens the `.slnx`.

Format details and sync checks: [solutions](solutions-slnx-slnf.md#migrating-from-sln).

## Adopting central package management

1. **Inventory.** List every version in use: `grep -rhoE 'PackageReference Include="[^"]+"[^>]*Version="[^"]+"' --include=*.csproj --include=*.props .`. Include references injected by shared props files.
2. **Reconcile.** For a package with several versions, pick one version that all projects accept. If a target framework needs another, plan a conditional `PackageVersion`; if one project truly differs, plan a `VersionOverride` with a comment.
3. **Create the file.** `Directory.Packages.props` at the repository root with `ManagePackageVersionsCentrally` set to `true` (`dotnet new packagesprops` creates a starting file), one `PackageVersion` per package, grouped and labelled; see [central package management](central-package-management.md#file-layout).
4. **Strip versions.** Remove the `Version` attribute, or a child `<Version>` element, from every `PackageReference` (NU1008 otherwise). `PrivateAssets`, `IncludeAssets` and similar stay on the reference. Find leftovers with `grep -rnE 'PackageReference[^>]*Version=' --include=*.csproj --include=*.props .`.
5. **Repository-wide development packages** (analyzers, versioning) become `GlobalPackageReference` items; see [decision guides](decision-guides.md#globalpackagereference-or-injected-packagereference).
6. **Transitive pinning** is opt-in (`CentralPackageTransitivePinningEnabled`). Pins cannot downgrade (NU1109) and become explicit dependencies of packed libraries.
7. **Several package sources** raise NU1507; add [package source mapping](nuget-configuration.md#package-source-mapping) or keep one source.
8. **Nested `Directory.Packages.props`** files must import their parent; only the nearest file loads.
9. **Lock files** (if you use them) change in every project, so regenerate them in this commit.
10. **Prove the graph did not change.** Before step 3 and after step 4, capture `dotnet list <solution> package --include-transitive` and compare. A difference you did not intend is a version you reconciled differently.

Error codes for the whole migration: [errors at a glance](central-package-management.md#errors-at-a-glance).

## Target-framework bump checklist

Change the target framework in the shared props, not in each project. For libraries that serve older consumers add the new TFM beside the old one.

| Item | Action | Check |
|---|---|---|
| `global.json` | Raise `sdk.version`; keep `rollForward` as the policy dictates | CI installs it through `global-json-file` or `useGlobalJson`; see [common build settings](common-build-settings.md#globaljson) |
| Target framework | Replace out-of-support TFMs; see [deprecations](deprecations.md#target-frameworks-and-support) | `dotnet msbuild <csproj> -getProperty:TargetFramework` |
| Package majors | Move the family version properties (`Microsoft.Extensions.*` and the like) to the new major | NU1605, NU1202 and NU1109 first |
| Packages the framework now provides | Delete the reference when NU1510 asks (`net10.0` and higher) | A clean restore |
| Analyzer and language wave | Review `AnalysisLevel`, `AnalysisMode` and a pinned `LangVersion`; new rules add warnings | A build with `TreatWarningsAsErrors` as in CI |
| Test platform | Decide VSTest or Microsoft.Testing.Platform; update test package majors; the new runner needs MTP 1.7 or later | [test projects](test-projects.md#runner-and-coverage) |
| Container images | Re-pin base images; the default .NET images moved to Ubuntu in .NET 10 | A local image build |
| Audit | `NuGetAuditMode` defaults to `all` at `net10.0`: expect new NU1901 to NU1904 | [nuget-configuration.md](nuget-configuration.md#nuget-audit) |
| Version-less references | An NU1015 error replaces the NU1604 warning on the .NET 10 SDK | Add versions or central management |
| TFM conditions | Replace `DefineConstants` tests with `IsTargetFrameworkCompatible` | Grep for `DefineConstants.Contains` |
| Runtime identifiers | Version- or distro-specific RIDs are not found by default from .NET 8 (NETSDK1206) | [publish and AOT](publish-aot-trimming.md#single-file-self-contained-and-runtime-identifiers) |
| CI | Caches and lock files key on `global.json`; implicit package versions follow the SDK | [CI recipes](ci-pipelines.md#nuget-caching) |
| Breaking changes | Read the list for the new version | https://learn.microsoft.com/en-us/dotnet/core/compatibility/10.0 |

## Verification

Run every build, test and restore through the [build gate](build-gate.md); evaluation-only commands need no gate.

```text
dotnet run --file <skill-dir>/scripts/lint-build-files.cs -- <repo-root>
dotnet run --file <skill-dir>/scripts/dotnet-gate.cs -- run -- dotnet restore <solution>
dotnet run --file <skill-dir>/scripts/dotnet-gate.cs -- run -- dotnet build <solution> -c Release --no-restore
dotnet run --file <skill-dir>/scripts/dotnet-gate.cs -- run -- dotnet test <solution> -c Release --no-build
```

- In the Microsoft.Testing.Platform mode of `dotnet test`, pass the solution as `--solution <solution>` (or `--project <csproj>`); the positional form belongs to the VSTest mode, fails on SDK 10.0.201 ("should be via '--solution'") and was still accepted by 10.0.401, so only the explicit switches are portable.
- The .NET 10 SDK makes `dotnet package list` restore first. The gate classes it as a command that needs no slot, so wrap it with `--class build`: `dotnet run --file <skill-dir>/scripts/dotnet-gate.cs -- run --class build -- dotnet package list ...`.
- When a migration fails and the cause is not obvious, build with `-bl` and read the log; see [diagnostics](diagnostics-and-troubleshooting.md#binary-logs).

## Build-performance notes

- **Adopting central package management touches the restore inputs of every project.** Land it in one change, then expect one slow restore.
- **Regenerate lock files once**, in the same commit, rather than letting each project rewrite its own on the next restore.
- **Do not bump the target framework and package majors in the same change as a format migration.** A cache miss and a failing build then have several suspects.

## Sources

- https://learn.microsoft.com/en-us/nuget/consume-packages/migrate-packages-config-to-package-reference
- https://learn.microsoft.com/en-us/nuget/consume-packages/package-references-in-project-files
- https://learn.microsoft.com/en-us/nuget/reference/msbuild-targets
- https://learn.microsoft.com/en-us/nuget/consume-packages/central-package-management
- https://learn.microsoft.com/en-us/nuget/reference/errors-and-warnings/nu1008
- https://learn.microsoft.com/en-us/dotnet/core/porting/framework-overview
- https://learn.microsoft.com/en-us/dotnet/core/porting/upgrade-assistant-overview
- https://learn.microsoft.com/en-us/dotnet/core/project-sdk/overview
- https://learn.microsoft.com/en-us/dotnet/core/project-sdk/msbuild-props
- https://learn.microsoft.com/en-us/dotnet/core/tools/dotnet-sln
- https://learn.microsoft.com/en-us/dotnet/core/compatibility/10.0
- https://learn.microsoft.com/en-us/dotnet/core/compatibility/sdk/10.0/nugetaudit-transitive-packages
- https://learn.microsoft.com/en-us/dotnet/core/testing/unit-testing-with-dotnet-test
- https://learn.microsoft.com/en-us/dotnet/core/tools/sdk-errors/

Verified against .NET SDK 10.0.401 (MSBuild) on 2026-12-02.
