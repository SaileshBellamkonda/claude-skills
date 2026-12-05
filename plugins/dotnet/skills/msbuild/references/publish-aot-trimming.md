# Publish, Native AOT and trimming

`IsAotCompatible` defaults and opt-outs, Native AOT and trimming properties, feature switches, single-file, self-contained, runtime identifiers, containers, and the AOT warning workflow.

Applies to: .NET SDK 8–10+ (MSBuild)

## Contents

- [The properties and what they switch on](#the-properties-and-what-they-switch-on)
- [IsAotCompatible as a repository default](#isaotcompatible-as-a-repository-default)
- [Triage with aot-warnings.cs](#triage-with-aot-warningscs)
- [Native AOT smoke host](#native-aot-smoke-host)
- [Pinning the AOT compiler pack](#pinning-the-aot-compiler-pack)
- [Feature switches](#feature-switches)
- [Single-file, self-contained and runtime identifiers](#single-file-self-contained-and-runtime-identifiers)
- [Containers](#containers)
- [Build-performance notes](#build-performance-notes)
- [Prefer and avoid](#prefer-and-avoid)
- [Sources](#sources)

## The properties and what they switch on

Verified in the SDK 10.0.401 targets and in the ILLink and ILCompiler packs that the SDK restores (they need an analysis level of 5.0 or higher, which every current default satisfies):

| Property | Default | Effect |
|---|---|---|
| `IsAotCompatible` | unset | A **library** declares itself AOT-safe: sets `IsTrimmable`, then `EnableTrimAnalyzer`, `EnableSingleFileAnalyzer` and `EnableAotAnalyzer` to `true`; the analyzers run during a normal build |
| `IsTrimmable` | `true` when `IsAotCompatible` is `true` | Marks the assembly as trimmable and enables the trim analyzer |
| `PublishTrimmed` | `true` when `PublishAot` is `true` | Trims at publish; also enables the trim analyzer and disables trim-incompatible features |
| `PublishAot` | unset | Native AOT compilation at publish; also enables the dynamic-code analyzers at build and edit time |
| `PublishSingleFile` | unset | One executable; enables the single-file analyzer; needs a runtime identifier (NETSDK1097) |
| `PublishReadyToRun` | unset | Precompiled IL for startup; needs a runtime identifier (NETSDK1094) |
| `TrimmerSingleWarn` | `true` | Collapses trim warnings from a package to one per assembly; `false` lists every warning |
| `IlcTreatWarningsAsErrors` | unset | Makes AOT compiler (ILC) warnings fail the publish |
| `ILLinkTreatWarningsAsErrors` | unset | Same for the trimmer; `false` keeps trim warnings out of `TreatWarningsAsErrors` |
| `VerifyReferenceAotCompatibility` | `false` | Warns (IL3058) about referenced assemblies without the `IsAotCompatible` assembly metadata (.NET 10 and later libraries) |
| `InvariantGlobalization` | unset | Drops ICU and culture data; needed for the smallest images |
| `SatelliteResourceLanguages` | all | `en` keeps only the neutral resources of packages |
| `StripSymbols` | `true` on Unix | `false` keeps debug information inside the native binary |

`IsAotCompatible` is for the **analysis** of a library; `PublishAot` is for an **application** that is compiled natively. A library
does not set `PublishAot`. A project that targets `netstandard2.0` or `net472` cannot use the analyzers (NETSDK1210 for
`IsAotCompatible`, NETSDK1212 for `IsTrimmable`): multi-target to `net8.0` or later and set the property for compatible frameworks only
([project-kinds-and-sdks.md](project-kinds-and-sdks.md)).

## IsAotCompatible as a repository default

A repository that wants every library analyzed sets the default once and opts out with a **reason**:

```xml
<!-- Root Directory.Build.props: the default for every project. -->
<IsAotCompatible Condition=" '$(IsAotCompatible)' == '' ">true</IsAotCompatible>
```

Opt-outs live at the narrowest level that is true, each with a reason comment that names the code:

| Level | Example | Why that level |
|---|---|---|
| Folder (`Directory.Build.props`) | A product folder whose projects use dynamic proxies | Every project below shares the cause; unconditional `false` |
| Name segment (root props) | `$(MSBuildProjectName.EndsWith('.Proxies'))` or `Contains('.Proxies.')` | One rule covers projects scattered across folders, and a new project needs no edit |
| csproj | `<IsAotCompatible>false</IsAotCompatible>` with a comment | One project uses reflection-mode serialization (IL2026, IL3050) |
| Test and sample folders | `false` in their folder props | Not shipped; avoids analyzer noise on test code |
| Restore | `true` in a nested folder props | A sub-folder with no such dependency is analyzed again |

```xml
<!-- src/proxies/Directory.Build.props, after importing the parent first -->
<!--
	WHY unconditional: the root default is already set, so a guard on an empty value would never fire and the folder would silently
	keep true. A csproj still wins (it is evaluated after every Directory.Build.props).
	WHY false: dynamic proxies generate types at run time and the framework is not trim-annotated (IL2026, IL3050).
-->
<PropertyGroup>
	<IsAotCompatible>false</IsAotCompatible>
</PropertyGroup>
```

Evaluation order is the reason for these rules: guarded defaults belong in the root file, nested files assign unconditionally
([directory-build-layering.md](directory-build-layering.md)). Every `false` carries a reason; an opt-out without one is a review finding.
Remove an opt-out when its cause is gone, and re-run the warning triage below.

## Triage with aot-warnings.cs

`scripts/aot-warnings.cs <csproj>` builds the project **through the build gate** with `--no-incremental` and the trim, AOT and single-file analyzers turned on
(`-p:IsAotCompatible=true -p:EnableTrimAnalyzer=true -p:EnableAotAnalyzer=true -p:EnableSingleFileAnalyzer=true`) and groups the
`warning IL####` lines by code. It does **not** publish. It is the cheap first look: it shows what the analyzers say about the
project's own code. The build writes to the project's normal `bin` and `obj` folders.

```text
dotnet run --file <skill-dir>/scripts/aot-warnings.cs -- src/storage/MyProduct.Storage.csproj
```

The output is a table of code, count and the first three locations (`file:line`, sorted; a warning counts once per file, line and code),
then `Details: references/publish-aot-trimming.md`. Exit code 0 means no IL warnings, 1 means warnings were found, 2 means the build failed
(its error lines are printed), 64 is a usage error. If the repository turns warnings into errors, the IL warnings arrive as build errors and the
exit code is 2; set `-p:TreatWarningsAsErrors=false` in a direct gated build to see them.

Read the output as follows, using the documented fix order (eliminate reflection, then annotate with `DynamicallyAccessedMembers`, then
mark with `RequiresUnreferencedCode`, and suppress only as a last resort):

| Code | Meaning | Usual fix |
|---|---|---|
| IL2026 | Calls a member marked `RequiresUnreferencedCode` | Replace it (a source generator), or propagate the attribute to the caller |
| IL2067 to IL2072, IL2075 to IL2077 | A `Type` flows into reflection without the required member annotation | Annotate the parameter, field or generic parameter with `DynamicallyAccessedMembers` |
| IL2087, IL2091 | Generic parameter annotation mismatch | Annotate the type parameter along the call chain |
| IL3050 | Calls a member marked `RequiresDynamicCode` (for example reflection-mode `System.Text.Json`, `MakeGenericType`) | Use a source-generated serializer or avoid runtime code generation |
| IL3000 | An API unreliable in single-file apps (`Assembly.Location`) | Use `AppContext.BaseDirectory` |
| IL3058 | A referenced assembly lacks the AOT-compatible metadata | Check the package; this warning is opt-in |

A **full ILC check** is a publish: the analyzers see only your code, while the native compiler also analyzes the dependency graph.

```text
dotnet run --file <skill-dir>/scripts/dotnet-gate.cs -- run -- dotnet publish <project> -c Release -r <rid> -p:PublishAot=true
```

Run it through the gate; it needs the platform prerequisites (clang and the zlib development headers on Linux, the C++ workload on
Windows, the Command Line Tools on macOS). In CI, check them in a step before the publish and fail naming what is missing, rather than
reading a linker error at the end of a long publish. Add `-p:TrimmerSingleWarn=false` to list every package warning instead of one per assembly.
Suppress a trim or AOT warning in code with `UnconditionalSuppressMessage` (it survives compilation); `#pragma warning disable` and
`SuppressMessage` are invisible to the trimmer.

## Native AOT smoke host

Analyzer cleanliness is not proof. A **smoke host** is a console program that exercises the risky code paths (dependency injection, options
binding, serializers, regular expressions, resource loading) and is published natively, then **run**; the exit code and its output are the
verdict.

```xml
<Project Sdk="Microsoft.NET.Sdk">
	<PropertyGroup>
		<OutputType>Exe</OutputType>
		<IsPackable>false</IsPackable>
		<!--
			Native AOT. A trim or AOT warning of this host, of a library or of a package fails the publish (IlcTreatWarningsAsErrors), and every
			distinct warning is listed (TrimmerSingleWarn=false). IsAotCompatible also switches the analyzers on for this project; the test
			folder's default (off) is overridden here.
		-->
		<IsAotCompatible>true</IsAotCompatible>
		<PublishAot>true</PublishAot>
		<TrimmerSingleWarn>false</TrimmerSingleWarn>
		<IlcTreatWarningsAsErrors>true</IlcTreatWarningsAsErrors>
		<InvariantGlobalization>true</InvariantGlobalization>
		<SatelliteResourceLanguages>en</SatelliteResourceLanguages>
	</PropertyGroup>
</Project>
```

- **Name it so a test runner never picks it up**: no `.Tests` suffix means no test runner and no test framework reference
  ([test-projects.md](test-projects.md)).
- Reference **exactly** the projects that must be AOT-safe; assert the set in an architecture test so a new reference is a deliberate edit.
- CI: `dotnet publish <host> -c Release -f <tfm> -r <rid> -o artifacts/aot-smoke`, run the binary, and diff its output with a committed
  expected-output file (ignore line-ending differences). The same program built with `PublishAot` `false` must print the same lines.
- Give each failure class its own exit code, so the CI log says which one happened without reading output: a check failed, the run hit
  its own deadline, the binary was meant to be native but `RuntimeFeature.IsDynamicCodeSupported` is `true` (a JIT build ran; Native AOT
  does not support dynamic code).
- Triage an expected-output diff by comparing the two runs:

  | Diff | Meaning |
  |---|---|
  | Both outputs differ from the file but match each other | The expected-output file is stale; update it |
  | Only the native output differs | An AOT or trimming finding |
  | Only the managed output differs | A managed bug |

- On failure, list the `IL2xxx` and `IL3xxx` warnings from the publish log in the job summary (`$GITHUB_STEP_SUMMARY` on GitHub Actions),
  and always upload the publish log and both outputs.
- Use `ConfigurationBinder` and options validation **source generators** and `JsonSerializerContext` instead of reflection in the code
  under test; the smoke host fails on the reflective paths that remain.

## Pinning the AOT compiler pack

The SDK adds the ILCompiler runtime pack as an *implicit* package reference. A `PackageVersion` item for it fails restore with **NU1009**
(see [central-package-management.md](central-package-management.md)), so pin it through the SDK's own pack metadata, before the framework
references are processed:

```xml
<!--
	WHY: the pack version the SDK bundles carries a NuGet advisory; a PackageVersion item cannot override an implicit reference. The pin
	applies only while the bundled pack is older, so a later SDK's newer pack is never rolled back.
-->
<Target Name="PinIlCompilerPack" BeforeTargets="ProcessFrameworkReferences" Condition=" '$(NuGet_ILCompilerPack_Version)' != '' ">
	<ItemGroup>
		<KnownILCompilerPack Condition=" '%(KnownILCompilerPack.TargetFramework)' == '$(TargetFramework)' And $([MSBuild]::VersionLessThan('%(KnownILCompilerPack.ILCompilerPackVersion)', '$(NuGet_ILCompilerPack_Version)')) ">
			<ILCompilerPackVersion>$(NuGet_ILCompilerPack_Version)</ILCompilerPackVersion>
		</KnownILCompilerPack>
	</ItemGroup>
</Target>
```

Keep the version in a property in `Directory.Packages.props` so one edit updates it, and add an audit note for why it is pinned. An
unconditional pin also replaces the newer pack that a later SDK bundles, silently rolling it back; the version comparison above makes the
pin retire itself (verified on SDK 11.0.100 against its bundled 10.0.15 pack: a 10.0.16 pin applied, a 10.0.14 pin did not). The hook
is anchored on a private SDK target: re-check it after an SDK update.

## Feature switches

Feature switches turn framework features off so the trimmer can remove their code. Use the documented MSBuild properties:

| Property | Removes |
|---|---|
| `InvariantGlobalization` `true` | Culture and ICU data and code |
| `UseSystemResourceKeys` `true` | Exception message text of `System.*` assemblies |
| `EventSourceSupport` `false` | EventSource code |
| `MetadataUpdaterSupport` `false` | Hot reload logic |
| `DebuggerSupport` `false` | Debugger support; also strips symbols |
| `StackTraceSupport` `false` | Runtime stack trace generation (.NET 8 and later) |
| `Http3Support` `false` | HTTP/3 code (.NET 10 and later) |
| `HttpActivityPropagationSupport` `false` | Diagnostic propagation in `System.Net.Http` |
| `UseSizeOptimizedLinq` `true` | Throughput-oriented LINQ paths (.NET 10; the default with `PublishAot`) |

These properties both trim the code and write the matching switch into `runtimeconfig.json`. For **your own** feature switch, declare a
runtime host configuration item with `Trim="true"` so the trimmer treats it as a constant:

```xml
<ItemGroup>
	<RuntimeHostConfigurationOption Include="Contoso.MyProduct.EnableTelemetry" Value="false" Trim="true" />
</ItemGroup>
```

```csharp
internal static class Features
{
	[FeatureSwitchDefinition("Contoso.MyProduct.EnableTelemetry")]
	internal static bool TelemetryEnabled => AppContext.TryGetSwitch("Contoso.MyProduct.EnableTelemetry", out bool on) ? on : true;
}
```

`FeatureSwitchDefinition` (.NET 9 and later) tells the trimmer and the AOT compiler which property reads the switch, so a guarded branch
is removed as dead code. Incompatible-by-default features (built-in COM, custom resource types, startup hooks) stay off in trimmed apps
unless a property enables them; enabling them is at your own risk.

## Single-file, self-contained and runtime identifiers

A runtime identifier (RID) selects a platform: `linux-x64`, `linux-arm64`, `win-x64`, `osx-arm64`, `linux-musl-x64`. Use portable RIDs;
version- or distribution-specific RIDs (`ubuntu.24.04-x64`) no longer find assets from .NET 8 (NETSDK1206).

| Situation | Rule | Code |
|---|---|---|
| Self-contained app | Needs a RID, or set `SelfContained` `false` | NETSDK1031 |
| A RID alone | Since .NET 8 does **not** imply self-contained: set `SelfContained` `true` | NETSDK1201 |
| `dotnet publish --runtime <rid>` | Also pass `--self-contained` or `--no-self-contained` | NETSDK1179 |
| Single-file | Needs a RID; the apphost must stay on | NETSDK1097, NETSDK1098 |
| Compression in a single file | Only for self-contained apps | NETSDK1176 |
| ReadyToRun | Needs a RID and a restore with the property set | NETSDK1094 |
| Native AOT | Restore with `PublishAot` set; a supported RID | NETSDK1183, NETSDK1203 |
| Solution-level publish with a RID | Not supported; publish each project | NETSDK1134 |
| Solution-level `--output` | Not supported | NETSDK1194 |
| Multi-targeting project | Publish with `-f <tfm>` | NETSDK1129 |
| RID set at build but not at restore | The restored runtime pack differs | NETSDK1061, NETSDK1047, NETSDK1112 |

Declare `RuntimeIdentifiers` (plural) in the project when restore must fetch packs for several platforms, and pass `-r` at publish for one.
A RID in a props file applies to **every** project below it, including tests and libraries; set it per project or on the command line.
`PublishSingleFile` with `IncludeNativeLibrariesForSelfExtract` packs native libraries into the file.

## Containers

The SDK can publish a container image without a Dockerfile. Web projects publish a container with the `PublishContainer` target
(`dotnet publish -t:PublishContainer`); other project types can use it with container support enabled. Properties of the image:

| Property or item | Meaning |
|---|---|
| `ContainerRepository` | Image name; defaults to the assembly name |
| `ContainerImageTag` or `ContainerImageTags` | One tag, or a semicolon list that creates one image per tag |
| `ContainerBaseImage`, `ContainerFamily` | Base image, or a family such as `alpine` appended to the inferred tag |
| `ContainerRuntimeIdentifier(s)` | Platform; several (a subset of `RuntimeIdentifiers`) create a multi-architecture image |
| `ContainerRegistry` | Destination registry; the local daemon by default |
| `ContainerPort`, `ContainerUser`, `ContainerWorkingDirectory` | Exposed ports, user and working directory |
| Image labels, `ContainerEnvironmentVariable` | Items with `Include` and `Value` metadata |
| `ContainerArchiveOutputPath` | Write a `tar.gz` instead of pushing |

A semicolon inside `-p:ContainerImageTags=a;b` needs quoting in a shell (Bash: `/p:ContainerImageTags='"1.2.3;latest"'`). A Native AOT
or self-contained project infers the smaller `runtime-deps` base image. Run container publishes through the gate like any publish.

## Build-performance notes

- The trim and AOT analyzers run in **every** build of a project with `IsAotCompatible` `true`. A solution-wide default costs analysis time on
  every library; opt out where the answer is known (tests, hosts) so the analyzers run where they inform.
- A Native AOT publish is the most expensive operation in this reference: it compiles the whole program natively. Run it in one CI job per
  smoke host, on one RID, not in every leg.
- `TrimmerSingleWarn` `false` and `IlcTreatWarningsAsErrors` `true` make the first publish noisy but keep later ones green; triage with
  `aot-warnings.cs` first, which is a normal build.
- `PublishReadyToRun` and `PublishAot` make restore download runtime packs; restore with the property set so build and publish agree.
- `SatelliteResourceLanguages` `en` and `InvariantGlobalization` `true` shrink publish output and copy time.

## Prefer and avoid

| Prefer | Avoid |
|---|---|
| `IsAotCompatible` for libraries, `PublishAot` for applications | `PublishAot` on a library |
| An opt-out at the narrowest level with a reason comment naming the code | A silent `false` or a project-wide opt-out for one file |
| Unconditional assignment in a nested props file | A guarded default in a nested file (it never fires) |
| `UnconditionalSuppressMessage` with a justification | `#pragma warning disable` for IL codes |
| `dotnet publish -r <rid> -p:PublishAot=true` through the gate for the full check | Treating a clean analyzer build as proof |
| Source generators for JSON, options and configuration binding | Reflection-mode serialization in AOT-compatible code |
| Portable RIDs per project | A RID in a root props file |

Related failures: [pitfalls.md](pitfalls.md); the gate: [build-gate.md](build-gate.md).

## Sources

- https://learn.microsoft.com/en-us/dotnet/core/deploying/native-aot/
- https://learn.microsoft.com/en-us/dotnet/core/deploying/trimming/trimming-options
- https://learn.microsoft.com/en-us/dotnet/core/deploying/trimming/fixing-warnings
- https://learn.microsoft.com/en-us/dotnet/core/deploying/trimming/prepare-libraries-for-trimming
- https://learn.microsoft.com/en-us/dotnet/core/deploying/single-file/overview
- https://learn.microsoft.com/en-us/dotnet/core/rid-catalog
- https://learn.microsoft.com/en-us/dotnet/core/containers/publish-configuration
- https://learn.microsoft.com/en-us/dotnet/core/tools/sdk-errors/
- https://learn.microsoft.com/en-us/dotnet/api/system.runtime.compilerservices.runtimefeature.isdynamiccodesupported
- https://learn.microsoft.com/en-us/dotnet/core/runtime-config/compilation
- https://docs.github.com/en/actions/reference/workflows-and-actions/workflow-commands

Verified against .NET SDK 10.0.401 (MSBuild) on 2026-12-02.
