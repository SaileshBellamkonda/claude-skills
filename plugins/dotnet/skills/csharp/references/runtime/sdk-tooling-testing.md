# SDK, Tooling and Test Platforms

SDK selection and global.json, CLI changes, file-based apps, .NET tools, analyzers and code style, NuGet audit, VSTest versus Microsoft.Testing.Platform, coverage, watch and Hot Reload.
Applies to: .NET 5–11

## Contents

- [SDK versions and global.json](#sdk-versions-and-globaljson)
- [CLI essentials](#cli-essentials)
- [File-based apps](#file-based-apps)
- [.NET tools](#net-tools)
- [Analyzers and code style](#analyzers-and-code-style)
- [NuGet audit and package hygiene](#nuget-audit-and-package-hygiene)
- [Test platforms](#test-platforms)
- [Running tests with dotnet test](#running-tests-with-dotnet-test)
- [Test frameworks and MTP](#test-frameworks-and-mtp)
- [Coverage and reports](#coverage-and-reports)
- [dotnet watch and Hot Reload](#dotnet-watch-and-hot-reload)
- [Additions by release](#additions-by-release)
- [Sources](#sources)

This skill never runs build, test, publish or restore; the commands below are for the user or the build system. Test authoring conventions: [../style/testing.md](../style/testing.md).

## SDK versions and global.json

The SDK version (CLI and MSBuild) is independent of the runtime a project targets: SDK 10 builds `net8.0` projects. Pin the SDK per repository so local and CI builds agree.

```json
{
  "sdk": {
    "version": "10.0.100",
    "rollForward": "latestFeature",
    "allowPrerelease": false
  },
  "test": {
    "runner": "Microsoft.Testing.Platform"
  }
}
```

| `rollForward` | Behavior |
|---|---|
| `patch` (default when `version` is set) | Exact version, else latest patch of the same feature band |
| `latestPatch` | Highest installed patch in the same feature band, not below the requested version |
| `feature` / `latestFeature` | Next or highest feature band within the same major and minor |
| `minor` / `latestMinor` | Allows a higher minor |
| `major` / `latestMajor` | Allows a higher major (`latestMajor` needs no `version`) |
| `disable` | Exact match only (use with package lock files) |

- `version` must be a full version number (`10.0.100`); `10`, `10.0`, `10.0.x` and ranges are invalid.
- `allowPrerelease`: not set means prerelease SDKs are considered outside Visual Studio; set `false` in CI so a preview SDK never gets picked silently.
- `paths` (`.NET 10` SDK): extra locations searched for an SDK, relative to `global.json` or absolute; `$host$` is the running `dotnet` location. `errorMessage` (`.NET 10` SDK) customizes the failure text, for example pointing to an install script. `paths` only affects SDK commands such as `dotnet run`, not `dotnet app.dll` or the apphost.
- `test.runner` (`.NET 10` SDK) selects the test runner for `dotnet test`: see [Running tests with dotnet test](#running-tests-with-dotnet-test).
- `msbuild-sdks` pins project SDK versions in one place.
- Lookup: the `dotnet` muxer searches upward from the current directory; the MSBuild SDK resolver starts at the solution directory (or the project directory). Comments are allowed.
- Create one: `dotnet new globaljson --sdk-version 10.0.100 --roll-forward latestFeature`. List installs: `dotnet --list-sdks`, `dotnet --list-runtimes`, `dotnet --info`.
- Release support dates and which SDK matches which TFM: [versions.md](versions.md).

## CLI essentials

- Noun-first forms (`.NET 10`): `dotnet package add|list|remove`, `dotnet reference add|list|remove` (verb-first forms still work; prefer noun-first in scripts).
- `--interactive` is on by default in interactive terminals (`.NET 10`); pass `--interactive false` in CI.
- `dotnet completions script <shell>` generates tab completion (`.NET 10`); `--cli-schema` prints a machine-readable command tree (`.NET 10`).
- `.NET 11`: `dotnet new slnf` and `dotnet sln <filter> add|remove|list` manage solution filters; `dotnet run -e KEY=VALUE` passes environment variables; the `Configuration` environment variable supplies the default for `-c` (explicit options win); the MSBuild server is enabled by default (opt out with `DOTNET_CLI_USE_MSBUILD_SERVER=false` or `MSBUILDUSESERVER=0`); `dotnet format --framework` for multi-targeted projects.
- Use `-c Release` consistently, `--no-restore` and `--no-build` where a previous step already did the work, and `-bl` for a binary log when diagnosing builds.
- Build speed: one `dotnet build` of the solution beats per-project builds; keep wildcard-heavy folders (`node_modules`, large output trees) out of project directories; `dotnet restore` once, then `--no-restore`; the `.NET 11` MSBuild server and faster wildcard evaluation help repeated invocations. Do not parallelize builds that share an output directory.
- Central package versions (`Directory.Packages.props` with `ManagePackageVersionsCentrally`), shared properties (`Directory.Build.props`) and lock files (`RestorePackagesWithLockFile`, `restore --locked-mode`) belong in repository-level files, not repeated per project.

## File-based apps

A single `.cs` file runs without a project: `.NET 10`.

```csharp
#!/usr/bin/env dotnet
#:package Example.Library@1.0.0
#:property PublishAot=false

Console.WriteLine(args.Length);
```

- Run with `dotnet run app.cs` (also `dotnet app.cs` and the shebang form on Unix; extensionless shebang files work).
- Directives (`#:` lines at the top, before code): `#:package Name@Version`, `#:property Name=Value`, `#:sdk Name@Version`, `#:project path/to/Project.csproj`. Syntax details and the language-side description: [../language/program-structure.md](../language/program-structure.md).
- File-based apps target Native AOT by default `.NET 10` (publish with `dotnet publish app.cs`); set `#:property PublishAot=false` when a package needs reflection or dynamic code.
- App file and directory paths are available at runtime through `AppContext.GetData`.
- Convert to a project when it outgrows a script: `dotnet project convert app.cs` (`.NET 10`; creates a new folder with a project file and the code, turns `#:` directives into project elements; supports `--dry-run`, `--force`, `--interactive` and an output option).
- Keep loose scripts out of an existing project's directory tree: that project's implicit build files (`Directory.Build.props`, default globbing) can interfere.
- `.NET 11` additions: `#:include other.cs` (split across files, including prebuilt `.dll` references), quoted `#:property` values (`#:property Company="Contoso Tools"`), trailing `Name=Value` metadata tokens on `#:package`, `#:project` and `#:ref`, duplicates of `#:sdk`, `#:property` and `#:package` across included files when values match, `dotnet reference add --file app.cs`, `dotnet format app.cs`, reuse of cached Native AOT build output, and `:` is no longer allowed in `#:property` names.
- Scripts are for tools and prototypes; production services belong in projects.

## .NET tools

| Scope | Commands |
|---|---|
| Local (per repository, preferred) | `dotnet new tool-manifest`, `dotnet tool install <id>` (writes `.config/dotnet-tools.json`), `dotnet tool restore`, `dotnet <tool>` |
| Global | `dotnet tool install -g <id>` |
| One-shot (`.NET 10`) | `dotnet tool exec <id> -- args` or `dnx <id> args` |

- Commit the local tool manifest so everyone runs the same tool versions; one-shot execution uses the manifest version when a manifest is nearby, otherwise the latest version (`.NET 11` drops the extra approval prompt that `dotnet tool exec` and `dnx` showed).
- Tools run arbitrary code with your privileges: pin versions, prefer trusted sources and package source mapping.
- Tool authors (`.NET 10`): one package can carry several RIDs (framework-dependent, self-contained, trimmed or AOT, plus an `any` RID); `PackAsTool` projects with a custom `.nuspec` raise NETSDK1235 `.NET 11`.
- Diagnostics tools (`dotnet-counters`, `dotnet-trace`, `dotnet-dump`) install the same way: [logging-diagnostics-telemetry.md](logging-diagnostics-telemetry.md).

## Analyzers and code style

The SDK ships the .NET analyzers (`CA` rules) and the code-style analyzers (`IDE` rules).

```xml
<PropertyGroup>
  <AnalysisLevel>latest</AnalysisLevel>
  <AnalysisMode>Recommended</AnalysisMode>
  <EnforceCodeStyleInBuild>true</EnforceCodeStyleInBuild>
  <TreatWarningsAsErrors Condition="'$(ContinuousIntegrationBuild)' == 'true'">true</TreatWarningsAsErrors>
</PropertyGroup>
```

| Property | Meaning |
|---|---|
| `AnalysisLevel` | Which rule set version is active (`latest`, `10.0`, `preview`, with an optional `-<mode>` suffix such as `latest-recommended`) |
| `AnalysisMode` | `Default`, `None`, `Minimum`, `Recommended`, `All`; sets how many rules are enabled as warnings |
| `EnableNETAnalyzers` | On by default for .NET 5 and later targets |
| `EnforceCodeStyleInBuild` | Runs `IDE` rules during `dotnet build`, not only in the IDE |
| `TreatWarningsAsErrors`, `WarningsAsErrors`, `NoWarn` | Build gates; scope `NoWarn` narrowly and comment why |

Severity lives in `.editorconfig` or `.globalconfig`:

```ini
[*.cs]
dotnet_diagnostic.CA1822.severity = warning
dotnet_diagnostic.CA2007.severity = none
dotnet_analyzer_diagnostic.category-Security.severity = error
csharp_style_var_elsewhere = false:suggestion
```

- `dotnet format` applies fixes: `dotnet format whitespace|style|analyzers`, `--verify-no-changes` in CI, `--severity`, `--include`. `.NET 11`: configuration discovery walks only the ancestors of included files (use `.globalconfig` for settings that must apply everywhere) and accepts file-based apps.
- `AnalysisLevel=latest` previously resolved to the .NET 9 rule set under SDK 11; that was fixed in the `.NET 11` SDK.
- CA1873 (potentially expensive logging arguments) reports less noise in the `.NET 11` SDK; logging rules: [logging-diagnostics-telemetry.md](logging-diagnostics-telemetry.md).
- Put the shared settings in `Directory.Build.props` and a root `.editorconfig`; project-local overrides win over this skill's style defaults.
- Third-party analyzers: `PackageReference` with `PrivateAssets="all"`.
- Prefer fixing the warning; if you suppress, use a targeted `#pragma` or `SuppressMessage` with a justification.

## NuGet audit and package hygiene

NuGet audit reports known vulnerabilities in restored packages (on by default from the `.NET 8` SDK).

```xml
<PropertyGroup>
  <NuGetAudit>true</NuGetAudit>
  <NuGetAuditMode>all</NuGetAuditMode>
  <NuGetAuditLevel>moderate</NuGetAuditLevel>
</PropertyGroup>
<ItemGroup>
  <NuGetAuditSuppress Include="https://github.com/advisories/GHSA-xxxx-xxxx-xxxx" />
</ItemGroup>
```

- `NuGetAuditMode`: `direct` (direct references) or `all` (transitive too). Projects targeting `.NET 10` or later audit transitive packages by default; older targets default to `direct`.
- Warnings are `NU1901` to `NU1904`; gate with `TreatWarningsAsErrors` or `WarningsAsErrors` in CI, and suppress an advisory only with a recorded reason.
- Package pruning (`.NET 10`, on by default for targets of .NET 10 and later) drops framework-provided package references from restore, reducing noise; disable with `RestoreEnablePackagePruning=false`.
- List and fix: `dotnet package list --vulnerable --include-transitive`, `dotnet package update --vulnerable`; check `dotnet package list --deprecated`.
- Minimum package age (`.NET 11`): `dotnet nuget add source ... --min-publish-age-hours 24` sets `minPublishAgeHours`; `dotnet package add` and `dotnet package update` honor it when picking versions, an explicit version bypasses it, and restore fails floating references with NU1020 when a source has a nonzero minimum age.
- Prefer package source mapping, lock files and central package management for supply-chain control.

## Test platforms

| Platform | What it is |
|---|---|
| VSTest | Classic runner (`vstest.console`, `dotnet test`, adapters such as `xunit.runner.visualstudio`) |
| Microsoft.Testing.Platform (MTP) | Lightweight runner embedded in the test project; a test project is an executable |

MTP properties:

- Determinism: no reflection or isolated load contexts to coordinate the run; extensions are registered at compile time.
- Zero dependencies in the core (`Microsoft.Testing.Platform.dll`), hostable in any .NET app, Native AOT friendly.
- Supports .NET 8 and later, .NET Framework 4.6.2 and later, and .NET Standard 2.0.
- MTP follows semantic versioning; Microsoft supports only the latest released version. Keep the platform and its extension packages on the same release line (extensions constrain `Microsoft.Testing.Platform` to the current major).
- Test frameworks: MSTest (MSTest runner), NUnit (NUnit runner), xUnit.net (v2 and v3), TUnit (MTP only, no VSTest).
- `Microsoft.Testing.Platform.MSBuild` generates the entry point and registers installed extensions; disable generation with `GenerateTestingPlatformEntryPoint=false`, and then register extensions manually.

Choosing: new projects use MTP; keep VSTest where a needed adapter or tool still requires it. Migration guide: [Migrate from VSTest to MTP](https://learn.microsoft.com/en-us/dotnet/core/testing/migrating-vstest-microsoft-testing-platform).

## Running tests with dotnet test

Opt in per repository through `global.json` (`.NET 10` SDK, see the JSON above), or per session with the `DOTNET_TEST_RUNNER` environment variable (`.NET 11`, value `VSTest` or `Microsoft.Testing.Platform`, overrides `global.json`).

```bash
dotnet test                                   # discovers and runs through the configured runner
dotnet test --filter "FullyQualifiedName~Orders"
dotnet test --no-build -c Release
dotnet test --timeout 90s --maximum-failed-tests 5      # .NET 11, MTP
dotnet test --results-directory-layout per-module       # .NET 11, MTP
```

- Test filter syntax depends on the runner and framework (VSTest-style `--filter` for VSTest, MSTest and NUnit; xUnit.net v3 has its own filter switches): check the framework's MTP documentation before scripting filters.
- Before the .NET 10 SDK, run MTP test projects as executables (`dotnet run --project <proj>` or the built executable).
- `.NET 11` MTP options: `--no-dependencies`, `--use-current-runtime` (`--ucr`), `--artifacts-path`, `--test-modules` with `!` exclude patterns, `--nologo` (maps to `--no-banner`), live display of in-flight tests, two-stage Ctrl+C (the second press kills child test processes), per-assembly counts.
- Run-level policy options go before `--`; options after `--` are forwarded to each test application. `--timeout` accepts `ms`, `s`, `m`; a timeout returns exit code 3 and `--maximum-failed-tests` returns 13.
- Reports and diagnostics default under the SDK artifacts layout (`<ArtifactsPath>/test/<project>/<pivot>`) when it is enabled; `--results-directory` always wins.
- Traversal projects (`Microsoft.Build.Traversal`) are supported (`dotnet test dirs.proj`), and mobile test projects (Android, iOS, macOS, Mac Catalyst) can select a device with `--device` `.NET 11`.
- Templates (`.NET 11` SDK): `dotnet new xunit --xunit-version v3` (defaults to MTP; add `--test-runner VSTest` to opt out) and `dotnet new nunit --test-runner Microsoft.Testing.Platform`. On earlier SDKs use the xUnit project's template pack instead (`dotnet new install xunit.v3.templates`, then `dotnet new xunit3`): [../testing-recipes.md](../testing-recipes.md).
- In CI, run `dotnet test --no-build` against the artifacts of the build step, one project per step where filters differ.

## Test frameworks and MTP

| Framework | Notes |
|---|---|
| xUnit.net v3 | Test projects are executables; the template defaults to MTP on the .NET 11 SDK |
| MSTest | MSTest runner (MTP); the MSTest SDK simplifies project setup |
| NUnit | NUnit runner opts in to MTP (`--test-runner Microsoft.Testing.Platform` in the template) |
| TUnit | Built on MTP only |

- Enable the runner through the framework's documented project property or SDK, not by editing generated entry points.
- Keep one test project per production project, mirroring the source layout; share fixtures through a helper project.
- Use `TimeProvider`, fake `HttpMessageHandler`s and injected clocks instead of real time and network: [async-threading-time.md](async-threading-time.md), [networking-http.md](networking-http.md).
- ASP.NET Core integration tests: [../aspnetcore/testing.md](../aspnetcore/testing.md).

## Coverage and reports

- Under MTP use `Microsoft.Testing.Extensions.CodeCoverage` (`--coverage`, Cobertura or Microsoft formats); installing the package registers it. Under VSTest, `coverlet.collector` (`--collect:"XPlat Code Coverage"`) or the built-in code coverage collector.
- TRX output: `Microsoft.Testing.Extensions.TrxReport` (`--report-trx`). Hang and crash dumps, and retry-failed-tests, are separate MTP extension packages; see the MTP features page for the exact switches.
- Coverage is a signal, not a goal: assert behavior, and exclude generated code (`[ExcludeFromCodeCoverage]`, generated-file filters).
- Publish test results from CI as artifacts; avoid committing result folders.

## dotnet watch and Hot Reload

- `dotnet watch` (also `dotnet watch run`, `dotnet watch test`) rebuilds or hot reloads on file changes; unsupported ("rude") edits restart the app.
- Hot Reload applies many edits to the running process without a restart; it is a debug-time feature and does not apply to Native AOT or trimmed publishes.
- `.NET 11`: Aspire app host integration, automatic relaunch after a crash on the next relevant file change, Windows desktop Ctrl+C handling, device selection for MAUI and mobile projects (`dotnet watch --device <id>`), and Blazor static SSR browser refresh fixes.
- In containers and on network shares, file watching can miss changes; set `DOTNET_USE_POLLING_FILE_WATCHER=1`.
- `dotnet run` honors `launchSettings.json`; the "Using launch settings" message goes to stderr in `.NET 11`.

## Additions by release

| Release | SDK, tooling, testing |
|---|---|
| .NET 8 | NuGet audit on by default, `--artifacts-path`, container publish improvements |
| .NET 9 | No additions tagged in this file; `NuGetAuditMode` still defaults to `direct` for targets before .NET 10, so set it explicitly |
| .NET 10 | `dotnet test` with MTP via `global.json`, file-based apps with publish, `#:project`, shebang, `dotnet project convert`, `dotnet tool exec` and `dnx`, noun-first CLI forms, `global.json` `paths` and `errorMessage`, package pruning, transitive audit default |
| .NET 11 | `DOTNET_TEST_RUNNER`, MTP run-level options and per-module layout, `#:include`, solution filter CLI, `dotnet run -e`, `--min-publish-age-hours`, MSBuild server default, xUnit v3 and NUnit MTP templates |

## Sources

- [global.json overview](https://learn.microsoft.com/en-us/dotnet/core/tools/global-json)
- [Microsoft.Testing.Platform overview](https://learn.microsoft.com/en-us/dotnet/core/testing/microsoft-testing-platform-intro)
- [What's new in the SDK and tooling for .NET 10](https://learn.microsoft.com/en-us/dotnet/core/whats-new/dotnet-10/sdk)
- [What's new in the SDK and tooling for .NET 11](https://learn.microsoft.com/en-us/dotnet/core/whats-new/dotnet-11/sdk)
- [dotnet project convert](https://learn.microsoft.com/en-us/dotnet/core/tools/dotnet-project-convert)
- [File-based apps](https://learn.microsoft.com/en-us/dotnet/core/sdk/file-based-apps)
- [NuGet audit transitive packages (.NET 10 breaking change)](https://learn.microsoft.com/en-us/dotnet/core/compatibility/sdk/10.0/nugetaudit-transitive-packages)
- [Auditing package dependencies for security vulnerabilities](https://learn.microsoft.com/en-us/nuget/concepts/auditing-packages)

Verified against .NET SDK 11.0.100 documentation (C# 15, .NET 11) on 2026-12-02.
