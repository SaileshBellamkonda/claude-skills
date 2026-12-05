# Common build settings

Repository-wide defaults for language, nullability, analyzers, warnings, deterministic and CI builds, NuGet audit, generator references and `global.json`.

Applies to: .NET SDK 8–10+ (MSBuild)

## Contents

- [Where the settings live](#where-the-settings-live)
- [Language and nullability](#language-and-nullability)
- [Analyzers and code style](#analyzers-and-code-style)
- [Warnings and CI builds](#warnings-and-ci-builds)
- [Deterministic builds](#deterministic-builds)
- [Package copies in local builds](#package-copies-in-local-builds)
- [Generated files and generators](#generated-files-and-generators)
- [NuGet audit](#nuget-audit)
- [Source-generator and analyzer project references](#source-generator-and-analyzer-project-references)
- [Target frameworks](#target-frameworks)
- [global.json](#globaljson)
- [Build-performance notes](#build-performance-notes)
- [Prefer and avoid](#prefer-and-avoid)
- [Sources](#sources)

## Where the settings live

| Setting kind | Layer | Why |
|---|---|---|
| Language, nullability, analysis, deterministic, CI switches | Root `Directory.Build.props`, written as default-if-unset guards | Loads first; a folder or project can still override |
| Per-configuration and packaging defaults | `AfterMicrosoftNetSdkProps` hook file | `Configuration` exists there; before the project body |
| Target framework default, injected references | `BeforeMicrosoftNETSdkTargets` hook file | After the project body |
| SDK selection and test runner | `global.json` | Read by the `dotnet` host before MSBuild starts |
| Anything only one project needs | That csproj | Project-specific, evaluated last |

A csproj should hold no language version, nullability, target framework, package metadata or analyzer settings: they come from the layers
above (see [project-kinds-and-sdks.md](project-kinds-and-sdks.md)). The layers and templates are described in
[directory-build-layering.md](directory-build-layering.md) and in [../assets/templates/root/Directory.Build.props.template](../assets/templates/root/Directory.Build.props.template).

## Language and nullability

```xml
<PropertyGroup Label="Language and analysis">
	<LangVersion Condition=" '$(LangVersion)' == '' ">latest</LangVersion>
	<Nullable Condition=" '$(Nullable)' == '' ">enable</Nullable>
	<ImplicitUsings Condition=" '$(ImplicitUsings)' == '' ">enable</ImplicitUsings>
</PropertyGroup>
```

- `LangVersion` unset means the default for the target framework; `latest` means the newest released compiler version and moves with the SDK;
  `preview` adds unreleased features. Pin a number only for a package that must stay buildable on an older compiler. Verified: the templates give `latest`.
- `Nullable` `enable` turns on nullable analysis and annotations; promote the CS86xx warnings with `WarningsAsErrors` only after the
  code base is clean.
- `ImplicitUsings` `enable` adds the SDK's global usings per project type; add or remove entries with `Using` items (see
  [usings-and-transitive-build-files.md](usings-and-transitive-build-files.md)).

## Analyzers and code style

| Property | Values | Effect |
|---|---|---|
| `AnalysisLevel` | `latest`, `10.0`, `latest-recommended`, `latest-all`, `<version>-<mode>` | Which rule set version, and the default mode |
| `AnalysisMode` | `None`, `Default`, `Minimum`, `Recommended`, `All` | Which rules are enabled as warnings |
| `EnforceCodeStyleInBuild` | `true`, `false` | Runs the IDE code-style rules in the compiler, not only in the editor |
| `.editorconfig` | per-rule severity | Final say per rule; `dotnet_diagnostic.X.severity = none` turns one off |

Add third-party analyzers centrally, as a development dependency: private (never flows to consumers) and no compile-time assembly.

```xml
<!-- Directory.Packages.props: every project, no PackageReference needed. NuGet adds IncludeAssets and PrivateAssets itself. -->
<ItemGroup Label="Dev Dependencies">
	<GlobalPackageReference Include="Roslynator.Analyzers" Version="$(NuGet_Roslynator_Version)" />
</ItemGroup>
```

```xml
<!-- BeforeMicrosoftNETSdkTargets.props: when a project must be able to opt out, inject a PackageReference with a flag instead. -->
<ItemGroup Label="Analyzers" Condition=" '$(UseAnalyzers)' != 'false' ">
	<PackageReference Include="Roslynator.Analyzers">
		<PrivateAssets>all</PrivateAssets>
		<IncludeAssets>runtime; build; native; contentfiles; analyzers; buildtransitive</IncludeAssets>
	</PackageReference>
</ItemGroup>
```

Verified on SDK 10.0.401: a `GlobalPackageReference` appears as a `PackageReference` with `PrivateAssets=All`, `IncludeAssets=Runtime;Build;Native;contentFiles;Analyzers` and an
empty `Version`, added by the SDK's NuGet targets. The injected form needs a matching `PackageVersion`. Write the central versions once
(see [central-package-management.md](central-package-management.md)). Raise or lower one rule in `.editorconfig`, not by turning the whole analyzer off.

## Warnings and CI builds

```xml
<!-- Local builds keep warnings non-fatal; CI sets -p:ContinuousIntegrationBuild=true and fails on any warning. -->
<PropertyGroup Label="CI" Condition=" '$(ContinuousIntegrationBuild)' == 'true' ">
	<TreatWarningsAsErrors Condition=" '$(TreatWarningsAsErrors)' == '' ">true</TreatWarningsAsErrors>
</PropertyGroup>
```

| Property | Use |
|---|---|
| `TreatWarningsAsErrors` | All compiler warnings (and NuGet warnings) become errors; the SDK does not set it for CI, the guard above does (verified `true` under `ContinuousIntegrationBuild=true` with the root template) |
| `WarningsAsErrors` | Add specific codes (`CS8600;CS8602`) |
| `WarningsNotAsErrors` | Keep specific codes as warnings even when all others fail |
| `NoWarn` | Hide a code; append (`$(NoWarn);CS1591`) and give a reason comment |
| `MSBuildTreatWarningsAsErrors` | MSBuild engine warnings only |

Rules: gate the strictness on CI so the inner loop stays fast; never hide a warning without a comment naming the code and the reason; never set
`NoWarn` to a blanket range. Keep vulnerability warnings from breaking unrelated work:
`<WarningsNotAsErrors>$(WarningsNotAsErrors);NU1901;NU1902;NU1903;NU1904</WarningsNotAsErrors>` (see [NuGet audit](#nuget-audit)).

## Deterministic builds

| Property | Default (verified) | Role |
|---|---|---|
| `Deterministic` | `true` | Same inputs produce the same bytes |
| `ContinuousIntegrationBuild` | unset | Set by the CI command line; with `Deterministic` it turns on `DeterministicSourcePaths` (it also restricts the bundled git reader to the repository-local git configuration) |
| `DeterministicSourcePaths` | `true` only when `Deterministic` and `ContinuousIntegrationBuild` are both `true` | Maps source paths so a build on another machine matches |
| `ProduceReferenceAssembly` | `true` | Dependents recompile only when the public surface changes |
| `EmbedUntrackedSources`, `PublishRepositoryUrl`, `IncludeSymbols` | unset | SourceLink-related packaging (see [packaging-and-versioning.md](packaging-and-versioning.md)) |

Never read the clock, a machine name, a random value or an environment variable into a property that reaches an assembly attribute
(`Version`, `FileVersion`, `InformationalVersion`). A file version built from `UtcNow` changes on every evaluation, breaks determinism and, because the
SDK hashes the assembly attributes, rewrites the generated assembly info and forces a recompile on every build. SourceLink is bundled with the .NET SDK
(the preprocessed output of a plain project already imports the SDK's `Microsoft.SourceLink.GitHub` props): do not add a `Microsoft.SourceLink.*` package
reference just to get repository metadata.

## Package copies in local builds

Every application and test project copies each package assembly it reaches into its own output folder (`CopyLocalLockFileAssemblies` defaults to `true`
for executables, `false` for class libraries), once per project, clone and worktree. Outside the `Release*` configurations, resolve them from the global packages folder instead:

```xml
<!-- WHY: local output probes the global packages folder (through runtimeconfig.dev.json) instead of copying every package per project. -->
<PropertyGroup Label="Local package resolution" Condition=" !$(Configuration.StartsWith('Release')) ">
	<CopyLocalLockFileAssemblies Condition=" '$(CopyLocalLockFileAssemblies)' == '' ">false</CopyLocalLockFileAssemblies>
	<GenerateRuntimeConfigDevFile Condition=" '$(GenerateRuntimeConfigDevFile)' == '' ">true</GenerateRuntimeConfigDevFile>
</PropertyGroup>
```

- Set both in the `AfterMicrosoftNetSdkProps` hook file (`Configuration` is known there, the project body is not yet evaluated); the SDK fills either one
  only when it is still empty. The pair belongs together: since .NET SDK 6.0.100 `<name>.runtimeconfig.dev.json`, which adds the global packages folder
  as a probing path, is no longer written unless `GenerateRuntimeConfigDevFile` is `true`; without it, an application built with copy-local off cannot find its packages.
- The output then depends on the global packages folder of the machine that built it: restore again after clearing that folder, and never copy or deploy
  build output. `dotnet publish` copies every dependency in every configuration, so deploy with it.
- An existing output folder that still holds package copies uses them first: run `dotnet clean` for the configuration once after switching.
- `Release` (CI, pack, publish) keeps the SDK default. A project that must keep its packages beside it sets `CopyLocalLockFileAssemblies` to `true` in its
  own file with a reason comment: a plugin (`EnableDynamicLoading`, which the SDK would otherwise default to `true` but
  this hook pre-empts) or anything that loads assemblies from its output folder by path. The Blazor WebAssembly SDK
  already sets it to `true` in its targets.

## Generated files and generators

| Property | Default | Use |
|---|---|---|
| `EmitCompilerGeneratedFiles` | `false` (verified) | `true` writes source-generator output under `obj/` for debugging |
| `CompilerGeneratedFilesOutputPath` | `$(IntermediateOutputPath)/generated` when emitting (verified in the compiler targets) | Where `EmitCompilerGeneratedFiles` writes |
| `EnableConfigurationBindingGenerator` | package-provided | Source-generated configuration binding (trim and AOT friendly); opt in per project or per folder |

Turning `EmitCompilerGeneratedFiles` on everywhere is convenient for inspection but writes extra files on every compile; enable it
per project while debugging a generator, or accept the cost repository-wide. Generated files under `obj/` must stay out of source control and out of nested-project globs (see
[directory-build-layering.md](directory-build-layering.md)).

## NuGet audit

Restore checks packages against known-vulnerability data and logs `NU1901` to `NU1904` (low to critical), `NU1900` (could not get the data)
and `NU1905` (a source offers no data).

```xml
<PropertyGroup Label="NuGet audit">
	<NuGetAudit Condition=" '$(NuGetAudit)' == '' ">true</NuGetAudit>
	<NuGetAuditMode Condition=" '$(NuGetAuditMode)' == '' ">all</NuGetAuditMode>
	<NuGetAuditLevel Condition=" '$(NuGetAuditLevel)' == '' ">low</NuGetAuditLevel>
</PropertyGroup>
```

| Property | Values | Notes |
|---|---|---|
| `NuGetAudit` | `true`, `false` | Master switch |
| `NuGetAuditMode` | `direct`, `all` | `all` is the default when a project targets `net10.0` or later; otherwise `direct`; one multi-targeted `all` framework applies to all |
| `NuGetAuditLevel` | `low`, `moderate`, `high`, `critical` | Minimum severity reported |
| `NuGetAuditSuppress` | item, `Include` = advisory URL | Last resort; hides the advisory for every package that shares it |

Fix a transitive finding in this order: update the top-level package, update the closest package, add a pin in `Directory.Packages.props` with the advisory
in a comment (transitive pinning, see [central-package-management.md](central-package-management.md)), suppress only if reviewed. Under
`TreatWarningsAsErrors`, new advisories would fail unrelated builds; keep the vulnerability codes warnings in the normal pipeline and make them errors in a
dedicated audit run (`-p:AuditPipeline=true` with `WarningsAsErrors` conditioned on it, as the NuGet documentation shows).

## Source-generator and analyzer project references

A generator or analyzer in the same repository is referenced as an analyzer, not as an assembly:

```xml
<ItemGroup>
	<ProjectReference Include="..\MyProduct.Generators\MyProduct.Generators.csproj">
		<OutputItemType>Analyzer</OutputItemType>
		<ReferenceOutputAssembly>false</ReferenceOutputAssembly>
	</ProjectReference>
</ItemGroup>
```

Inject it centrally behind an opt-in flag and exclude the generator's own project (a project cannot reference itself); a test project
of the generator sets `ReferenceOutputAssembly` back to `true` with an `Update` so it can drive the generator in process.

```xml
<ItemGroup Label="Generators" Condition=" '$(UseGenerators)' == 'true' And '$(MSBuildProjectName)' != 'MyProduct.Generators' ">
	<ProjectReference Include="$(RepoRoot)src/MyProduct.Generators/MyProduct.Generators.csproj" OutputItemType="Analyzer" ReferenceOutputAssembly="false" />
</ItemGroup>
```

A generator loads into whatever compiler runs the build. Compile it against an older `Microsoft.CodeAnalysis` API than the host compiler, target
`netstandard2.0`, and pin its package version per project with a conditional `PackageVersion`. A generator built against a newer API fails to load (CS9057) and
every generated member then reports missing.

## Target frameworks

Default the framework in one place and let a project say so only when it differs:

```xml
<!-- BeforeMicrosoftNETSdkTargets.props: only when the project set neither property -->
<PropertyGroup Condition=" '$(TargetFramework)' == '' And '$(TargetFrameworks)' == '' ">
	<TargetFramework>$(DefaultTargetFramework)</TargetFramework>
</PropertyGroup>
```

Use `TargetFramework` (singular) for one framework: `TargetFrameworks` with one value still creates an outer build (verified), which adds an evaluation per
project. Use `TargetFrameworks` only for real multi-targeting (see [project-kinds-and-sdks.md](project-kinds-and-sdks.md)).

## global.json

`global.json` selects the SDK and the test runner. The `dotnet` host reads it from the current directory upward; the MSBuild SDK resolver starts
at the solution folder, or the project folder when there is no solution.

```json
{
	"sdk": {
		"version": "10.0.100",
		"rollForward": "latestFeature"
	},
	"test": {
		"runner": "Microsoft.Testing.Platform"
	}
}
```

| `rollForward` | Meaning |
|---|---|
| `patch` | Given version, or the latest patch of it (default when a version is given) |
| `feature` | Latest patch of the feature band; else the next higher band in the same minor |
| `minor` | As `feature`, then the next higher minor in the same major |
| `major` | As `minor`, then the next higher major |
| `latestPatch` | Highest installed patch of the requested band, at or above the given patch |
| `latestFeature` | Highest installed feature band and patch of the requested major and minor |
| `latestMinor` | Highest installed minor, band and patch of the requested major |
| `latestMajor` | Highest installed SDK at or above the given version |
| `disable` | Exact version only |

| Field | Notes |
|---|---|
| `sdk.version` | Full version only (`10.0.100`); no wildcards or ranges |
| `sdk.allowPrerelease` | Default `true` outside Visual Studio |
| `sdk.paths`, `sdk.errorMessage` | .NET 10 SDK and later: extra SDK search folders (`$host$` is the running `dotnet`) and a custom failure message |
| `msbuild-sdks` | Pin an MSBuild project SDK version in one place |
| `test.runner` | .NET 10 SDK and later: `Microsoft.Testing.Platform` makes `dotnet test` use the new runner (see [test-projects.md](test-projects.md)) |

Choose `latestFeature` or `latestMinor` so a patched SDK on a build agent still works; use `disable` only with package lock files, so the SDK and the dependency graph stay
in lockstep. The `test` section and `paths` need the .NET 10 SDK, so pin `sdk.version` to 10.0.100 or later in a repository that uses them, and say what to install in
`errorMessage`. Comments are allowed in `global.json`.

## Build-performance notes

- **Analyzers cost compile time.** `AnalysisLevel` `latest-all` and `EnforceCodeStyleInBuild` run more rules inside every compile; measure before turning them on
  everywhere, and consider a narrower `AnalysisMode` for test projects.
- **Leave the compiler server on.** The compiler targets set `UseSharedCompilation` to `true` when it is empty (verified in the compiler targets); do
  not turn it off to "fix" a build problem without a binary log.
- **Reference assemblies make incremental builds cheaper.** `ProduceReferenceAssembly` is on by default (verified); do not turn it off for shipped libraries, because
  dependents then recompile on every implementation change.
- **Nothing dated in the props phase** (see [Deterministic builds](#deterministic-builds)): it forces a recompile of every project each build.
- **A shared-setting change is not seen by incremental checks.** `$(MSBuildAllProjects)` lists the project file (and an SDK-internal file), never a shared props file; verify a change to a shared default with a
  non-incremental build through the gate.
- **Audit needs data.** Restore contacts the vulnerability source; a restore offline or behind a proxy that blocks it logs `NU1900`. Configure
  `auditSources` rather than disabling the audit.
- **One TFM, one `TargetFramework`**: halves the evaluations for single-framework projects.

## Prefer and avoid

| Prefer | Avoid |
|---|---|
| Root default-if-unset guards, folder overrides assigned unconditionally | A language version or `Nullable` in a csproj |
| `TreatWarningsAsErrors` only when `ContinuousIntegrationBuild` is `true` | Always-on warnings as errors, which block local iteration |
| `WarningsNotAsErrors` for audit codes | `NoWarn` for audit codes (hides the finding) |
| `GlobalPackageReference` for repository-wide analyzers | Per-project analyzer references that drift |
| `latestFeature` or `latestMinor` roll-forward | A bare `sdk.version` with the default `patch` policy on build agents |
| A generator referenced with `OutputItemType="Analyzer"` | A generator referenced as a normal assembly |
| Copy-local off plus `GenerateRuntimeConfigDevFile` outside `Release` | Copy-local off without the dev runtime config, or in the configuration that publishes and packs |

See [pitfalls.md](pitfalls.md) and [deprecations.md](deprecations.md) for failures and retired settings.

## Sources

- https://learn.microsoft.com/en-us/dotnet/core/project-sdk/msbuild-props
- https://learn.microsoft.com/en-us/dotnet/csharp/language-reference/compiler-options/language
- https://learn.microsoft.com/en-us/dotnet/csharp/language-reference/compiler-options/errors-warnings
- https://learn.microsoft.com/en-us/dotnet/core/tools/global-json
- https://learn.microsoft.com/en-us/nuget/concepts/auditing-packages
- https://learn.microsoft.com/en-us/nuget/consume-packages/central-package-management
- https://learn.microsoft.com/en-us/dotnet/fundamentals/code-analysis/overview
- https://learn.microsoft.com/en-us/dotnet/core/compatibility/sdk/6.0/runtimeconfigdev-file

Verified against .NET SDK 10.0.401 (MSBuild) on 2026-12-02.
