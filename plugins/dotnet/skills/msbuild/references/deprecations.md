# Deprecations and removals

Formats, properties, switches, tools and target frameworks that are deprecated, removed or changed through .NET SDK 10, with the replacement for each.

Applies to: .NET SDK 8–10+ (MSBuild, NuGet)

## Contents

- [How to read the tables](#how-to-read-the-tables)
- [Project and file formats](#project-and-file-formats)
- [Packaging metadata](#packaging-metadata)
- [NuGet and restore behavior](#nuget-and-restore-behavior)
- [SDK properties and switches](#sdk-properties-and-switches)
- [MSBuild and SDK behavior](#msbuild-and-sdk-behavior)
- [Target frameworks and support](#target-frameworks-and-support)
- [Testing](#testing)
- [Checklist before generating build files](#checklist-before-generating-build-files)
- [Build-performance notes](#build-performance-notes)
- [Sources](#sources)

## How to read the tables

- **Status** says what the owner states, not what is convenient: "deprecated" means the owner uses that word, "legacy" means superseded but not announced for removal.
- **Since** is a version only when an official page gives it; a dash means no source states one.
- Support dates are the ones on the .NET support policy page as read on 2026-12-02. Re-check them; they move.

## Project and file formats

| Item | Status | Since | Replacement |
|---|---|---|---|
| `packages.config` | Legacy. SDK-style projects always use `PackageReference`. `dotnet restore` does not restore it; `msbuild -t:restore -p:RestorePackagesConfig=true` (MSBuild 16.5+) does | `PackageReference`: NuGet 4.0; Visual Studio migrator: VS 2017 15.7 | `PackageReference`; [steps](upgrade-guide.md#packagesconfig-to-packagereference) |
| Non-SDK-style (legacy) project files | Legacy, still the format of many .NET Framework projects. Microsoft recommends upgrading the project file to SDK-style even before porting; SDK-style works with .NET Framework | - | SDK-style project; [steps](upgrade-guide.md#legacy-csproj-to-sdk-style) |
| `project.json` | Deprecated since 2017. `dotnet restore` ignores `project.json` projects | Ignored by restore: .NET 10 SDK | A `PackageReference` csproj. `dotnet migrate` was removed in the .NET Core 3.0 SDK; only old SDKs can still run it |
| `.sln` | Not deprecated. `dotnet new sln` creates `.slnx` from the .NET 10 SDK on (an `.sln` before) | .NET 10 SDK | `.slnx` via `dotnet sln <file>.sln migrate`; [steps](upgrade-guide.md#sln-to-slnx) |
| Explicit `NETStandard.Library` reference in `netstandard1.0` to `netstandard2.0` projects | Not recommended: the SDK references it implicitly | - | Delete the reference; use `NetStandardImplicitPackageVersion` to pin a version |
| .NET Upgrade Assistant | Officially deprecated | - | The GitHub Copilot modernization chat agent (Visual Studio 2026, or Visual Studio 2022 17.14.16 and later) |

## Packaging metadata

| Item | Status | Since | Replacement |
|---|---|---|---|
| `PackageLicenseUrl`, nuspec `licenseUrl` | Deprecated, warning NU5125 | - | `PackageLicenseExpression` (SPDX id) or `PackageLicenseFile`. Set only one license property |
| `PackageIconUrl`, nuspec `iconUrl` | Deprecated, warning NU5048 when it is the only icon metadata | NuGet 5.3, VS 2019 16.3 | `PackageIcon` plus the image packed with `Pack="true"` (PNG or JPEG, 1 MB at most, 128x128 recommended); set both for older clients |
| `PackageRequireLicenseAcceptance` | Current, not deprecated; default `false` | - | Keep it when consumers must accept the license |
| Legacy `.symbols.nupkg` (the default `SymbolPackageFormat`) | Supported for compatibility only; the nuget.org symbol server accepts only `.snupkg` | `.snupkg`: NuGet 4.9, .NET CLI 2.2 | `SymbolPackageFormat` set to `snupkg`; [symbol packages](signing-and-reproducibility.md#symbol-packages) |
| `Owners`, `Summary` nuspec fields | Not supported by MSBuild pack | - | `Authors`, `Description` |
| `NuGet.Build.Tasks.Pack` package in non-SDK projects | Needed with Visual Studio 2022 and earlier; remove on Visual Studio 2026, where pack is built in | VS 2026 | Remove the package reference |

## NuGet and restore behavior

| Item | Status | Since | Replacement |
|---|---|---|---|
| `PackageReference` with no `Version` (central management off) | Now error NU1015; it was warning NU1604 | .NET 10 | Add a version (`0.0.0` for the lowest). `SdkAnalysisLevel` of `9.0.300` or lower restores the warning but also reverts every gated feature |
| `NuGetAuditMode` default | `all` when a project targets `net10.0` or higher (`direct` before): transitive advisories now warn | .NET 10 SDK, NuGet 7.0 | Keep it; `direct` reverts; [audit settings](nuget-configuration.md#nuget-audit) |
| Audit sources over plain HTTP | Error NU1302 unless `allowInsecureConnections="true"` is set on the source | .NET 10.0.400 SDK | An `https` source |
| `dotnet nuget sign` with a SHA-1 `--certificate-fingerprint` | Warning NU3043 in .NET 9, an error in .NET 10 | .NET 9, .NET 10 | A SHA-256, SHA-384 or SHA-512 fingerprint |
| Direct package references that the framework already provides | Warning NU1510 when the reference can be removed from every framework of a .NET 10 project; NU1511 for a project reference | .NET 10 | Delete the reference; pruning is on by default for `net10.0` and higher (`RestoreEnablePackagePruning`) |
| `PackageTargetFallback` | "Fundamentally broken and should not be used" | - | `AssetTargetFallback` (rename the property) |
| `nuget.exe` on Mono, Linux, macOS | Unsupported; supported on Windows only | - | The `dotnet` CLI; keep `nuget.exe` for non-SDK-style .NET Framework projects on Windows |
| Azure Pipelines `NuGetCommand@2` | No new features, only critical fixes; hosted Ubuntu 24.04 images do not ship Mono | - | `NuGetAuthenticate@1` plus `dotnet` in a script step |
| Azure Pipelines `NuGetInstaller@0`, `NuGetRestore@1` | Deprecated | - | `NuGetCommand@2`, then the row above |
| Encrypted passwords in `nuget.config` | Work on Windows only, for the same user and machine | - | A credential provider or `NuGetPackageSourceCredentials_<name>`; [feeds](nuget-configuration.md#authenticated-feeds) |
| `-p` as the short form of `--project` | Deprecated, NETSDK1174 | - | `--project` |
| Verb-first `dotnet add package`, `dotnet list package`, `dotnet add reference` | Still work; noun-first forms are preferred | .NET 10 | `dotnet package add\|list\|remove`, `dotnet reference add\|list\|remove` |

## SDK properties and switches

| Item | Status | Since | Replacement |
|---|---|---|---|
| `RuntimeIdentifier` implying `SelfContained` | Changed: for `net8.0` and later a RID no longer implies self-contained; NETSDK1201 warns when you upgrade | .NET 8 Preview 5 | Set `SelfContained` or `PublishSelfContained` explicitly |
| `--runtime` without `--self-contained` or `--no-self-contained` | Warning NETSDK1179 | .NET 6 RC 1 | Pass one of the two with a value |
| `PublishSingleFile`, `PublishAot`, `PublishTrimmed` implying `SelfContained` | Now only during `dotnet publish`, not build or restore; `PublishReadyToRun` no longer implies it for .NET 8+ | .NET 8 | State `SelfContained` explicitly; `msbuild /t:Publish` needs it set |
| `SelfContained` | Not obsolete; the docs prefer `PublishSelfContained` where possible | - | `PublishSelfContained` |
| `EnableUnsafeBinaryFormatterSerialization` | The project property still exists (it controls the compile-time obsoletion and the run-time switch), but from .NET 9 it alone is not enough: BinaryFormatter throws `PlatformNotSupportedException` unless the unsupported `System.Runtime.Serialization.Formatters` package is installed and the AppContext switch `System.Runtime.Serialization.EnableUnsafeBinaryFormatterSerialization` is true | .NET 9 | Migrate away from BinaryFormatter |
| `PreBuildEvent`, `PostBuildEvent` properties | Not recommended in SDK-style projects: macros such as `$(ProjectDir)` are not resolved | - | Targets named `PreBuild` or `PostBuild` with `BeforeTargets` or `AfterTargets` |
| `DOTNET_SKIP_FIRST_TIME_EXPERIENCE` | No longer supported since .NET Core 3.0 | .NET Core 3.0 | `DOTNET_NOLOGO` |
| `DOTNET_MULTILEVEL_LOOKUP` | Applies only to apps that target .NET 6 or earlier | .NET 7 | `DOTNET_ROOT` and one install location |
| `GenerateAssemblyInfo` | Current, default `true` | - | Set `false` only when you supply your own assembly attributes |
| `ImplicitUsings` | Current: opt-in per project, C# 10 and .NET 6, on in the templates; add namespaces with `Using Include` | .NET 6 | See [usings](usings-and-transitive-build-files.md#global-using-items) |
| `IncludeSourceRevisionInInformationalVersion` | The commit hash is appended to `InformationalVersion` by default | .NET 8 Preview 4 | `false` turns it off |

## MSBuild and SDK behavior

| Item | Status | Since | Replacement |
|---|---|---|---|
| Target-framework constants (`NET9_0_OR_GREATER` and the like) in `Condition` through `DefineConstants` | No longer computed at evaluation time | .NET 10 | `$([MSBuild]::IsTargetFrameworkCompatible('$(TargetFramework)', 'net9.0'))` |
| Source Link tooling | Included in the SDK | .NET 8 Preview 4 | Check the provider before you remove an explicit `Microsoft.SourceLink.*` reference; [details](signing-and-reproducibility.md#sourcelink) |
| `--interactive` | Defaults to true in interactive terminals | .NET 10 | `--interactive false` in scripts |
| `dotnet` command messages | Non-command data goes to stderr | .NET 10 | Read results from stdout only |
| `ArtifactsPath`, `UseArtifactsOutput` in a project file | Error NETSDK1199 | - | A `Directory.Build.props` or the command line |
| `--output` on a solution build | Warning NETSDK1194 (verified on SDK 10.0.401: the build still runs, with every project writing to one folder) | - | `--artifacts-path` |

## Target frameworks and support

Support dates from the .NET support policy page, read 2026-12-02.

| Target | Status | End of support | Guidance |
|---|---|---|---|
| `netcoreapp3.1` and every other `netcoreapp*` | Out of support | 3.1: 2022-12-13 | Retarget to a supported `net*` TFM |
| `net5.0`, `net6.0`, `net7.0` | Out of support | 2022-05-10, 2024-11-12, 2024-05-14 | Retarget |
| `net8.0`, `net9.0` | Out of support | 2026-11-10 | Retarget to `net10.0`; keep them only inside a multi-targeted library that serves older consumers |
| `net10.0` | Supported, LTS | 2028-11-14 | The default for new projects in this skill |
| `net11.0` | Released 2026-11-10, supported per the policy page | 2028-11-14 | Evaluate before adopting; check the page for the release type |
| `netstandard1.x` | Not recommended: warning NETSDK1215 | .NET 9 Preview 6 | `netstandard2.0` or a modern TFM; `CheckNotRecommendedTargetFramework` set to `false` or `NoWarn` silences it |
| `netstandard2.0` | Not deprecated: the way to share code with .NET Framework | - | Keep for reach; multi-target with a modern TFM |
| `netstandard2.1` | Not deprecated; no new .NET Standard versions follow it | - | Skip it and use a modern TFM unless Mono or .NET Core 3.x need it |

- **Warnings:** an out-of-support TFM raises NETSDK1138. With the .NET 11 SDK and later, an end-of-life SDK, an SDK with known vulnerabilities, or an SDK with a newer release in its band raise NETSDK1239, NETSDK1238 and NETSDK1240; the check is opt-in through `CheckSdkVulnerabilities` (default `false`) and `DOTNET_SDK_VULNERABILITY_CHECK_DISABLE` turns it off.
- **Not generated for new projects:** out-of-support TFMs, `netcoreapp*`, `netstandard1.x`.

## Testing

| Item | Status | Since | Replacement |
|---|---|---|---|
| VSTest mode of `dotnet test` | The default and, before .NET 10, the only mode; not removed | - | Opt into the Microsoft.Testing.Platform mode with `global.json` for MTP-based frameworks |
| Running MTP projects through VSTest mode (`TestingPlatformDotnetTestSupport`) | Legacy; support is removed in MTP version 2 when run with the .NET 10 SDK | .NET 10 | The `global.json` opt-in; remove the property |
| `dotnet test <solution>`, `<project>` or `<dll>` as a positional argument | Changed in MTP mode: SDK 10.0.201 rejects a positional solution ("should be via '--solution'"); 10.0.401 still accepted a positional solution and project in a small test; the docs name `--solution`, `--project`, `--test-modules` | .NET 10 | `--solution`, `--project`, `--test-modules`, which work on every .NET 10 SDK band |
| VSTest options such as `--logger` for MTP projects | Silently ignored in the legacy mode (warning MTP0001 from MTP 1.9) | - | Extension options after the runner is switched; [CI recipes](ci-pipelines.md#test-results-and-coverage) |
| `TestingPlatformCaptureOutput`, `TestingPlatformShowTestsFailure` | No longer used in the new mode | .NET 10 | Remove them |

```json
{
	"test": {
		"runner": "Microsoft.Testing.Platform"
	}
}
```

- The new mode needs the .NET 10 SDK and MTP 1.7 or later, and every test project must support MTP; a VSTest-only project is an error.
- Starting with .NET 11, the `DOTNET_TEST_RUNNER` environment variable can select the runner instead of `global.json`.

## Checklist before generating build files

1. SDK-style project, `PackageReference`, `.slnx` for a new solution.
2. A supported `net*` TFM; `netstandard2.0` only for .NET Framework reach.
3. License as an expression or file; icon as `PackageIcon`.
4. `SelfContained` explicit wherever a RID is set.
5. Conditions on TFMs through `IsTargetFrameworkCompatible`, never `DefineConstants`.

Related: [pitfalls.md](pitfalls.md), [upgrade-guide.md](upgrade-guide.md), [decision-guides.md](decision-guides.md).

## Build-performance notes

- **The Microsoft.Testing.Platform mode runs test applications directly**; the `dotnet test` reference states it operates faster than the VSTest mode. Moving to it is a speed change as well as a deprecation fix.
- **Package pruning (`net10.0` and higher) removes redundant references** (NU1510), so restore resolves, downloads and audits fewer packages. Delete the reference instead of suppressing the warning.
- **Each legacy target framework kept in `TargetFrameworks` is another inner build** (restore, compile, analyzers, pack). Dropping out-of-support frameworks removes whole evaluations, not only warnings.
- **A single `TargetFramework` avoids the outer build entirely**; see [evaluation-and-import-order.md](evaluation-and-import-order.md#outer-and-inner-builds).

## Sources

- https://dotnet.microsoft.com/platform/support/policy/dotnet-core
- https://learn.microsoft.com/en-us/nuget/reference/errors-and-warnings/nu5125
- https://learn.microsoft.com/en-us/nuget/reference/errors-and-warnings/nu5048
- https://learn.microsoft.com/en-us/nuget/reference/msbuild-targets
- https://learn.microsoft.com/en-us/nuget/consume-packages/migrate-packages-config-to-package-reference
- https://learn.microsoft.com/en-us/nuget/install-nuget-client-tools
- https://learn.microsoft.com/en-us/dotnet/core/compatibility/sdk/6.0/runtimeidentifier-self-contained
- https://learn.microsoft.com/en-us/dotnet/core/compatibility/sdk/8.0/runtimespecific-app-default
- https://learn.microsoft.com/en-us/dotnet/core/compatibility/sdk/8.0/source-link
- https://learn.microsoft.com/en-us/dotnet/core/compatibility/sdk/9.0/netstandard-warning
- https://learn.microsoft.com/en-us/dotnet/core/compatibility/10.0
- https://learn.microsoft.com/en-us/dotnet/core/compatibility/sdk/10.0/nugetaudit-transitive-packages
- https://learn.microsoft.com/en-us/dotnet/core/compatibility/sdk/10.0/nuget-audit-source-http-disallowed
- https://learn.microsoft.com/en-us/dotnet/core/tools/sdk-errors/netsdk1238
- https://learn.microsoft.com/en-us/dotnet/core/tools/dotnet-test-mtp
- https://learn.microsoft.com/en-us/dotnet/core/compatibility/sdk/10.0/dotnet-restore-project-json-unsupported
- https://learn.microsoft.com/en-us/dotnet/core/compatibility/sdk/10.0/defineconstants-not-available-at-evaluation
- https://learn.microsoft.com/en-us/dotnet/core/tools/dotnet-nuget-sign
- https://learn.microsoft.com/en-us/dotnet/core/tools/sdk-errors/
- https://learn.microsoft.com/en-us/dotnet/core/tools/dotnet-environment-variables
- https://learn.microsoft.com/en-us/dotnet/core/tools/dotnet-sln
- https://learn.microsoft.com/en-us/dotnet/core/whats-new/dotnet-10/sdk
- https://learn.microsoft.com/en-us/dotnet/core/testing/unit-testing-with-dotnet-test
- https://learn.microsoft.com/en-us/dotnet/core/project-sdk/overview
- https://learn.microsoft.com/en-us/dotnet/core/project-sdk/msbuild-props
- https://learn.microsoft.com/en-us/dotnet/core/porting/upgrade-assistant-overview
- https://learn.microsoft.com/en-us/dotnet/core/porting/framework-overview
- https://learn.microsoft.com/en-us/dotnet/standard/net-standard
- https://learn.microsoft.com/en-us/dotnet/standard/serialization/binaryformatter-migration-guide/compatibility-package
- https://learn.microsoft.com/en-us/nuget/create-packages/symbol-packages-snupkg
- https://learn.microsoft.com/en-us/nuget/consume-packages/package-references-in-project-files
- https://learn.microsoft.com/en-us/azure/devops/pipelines/tasks/reference/nuget-command-v2

Verified against .NET SDK 10.0.401 (MSBuild) on 2026-12-02.
