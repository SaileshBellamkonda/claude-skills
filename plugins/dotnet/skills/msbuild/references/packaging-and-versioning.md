# Packaging and versioning

Version properties, pack metadata, SourceLink and symbols, license files, package validation, sibling dependency ranges, third-party notices, and analyzer and tool packages.

Applies to: .NET SDK 8–10+ (MSBuild)

## Contents

- [Version properties](#version-properties)
- [Packability by folder](#packability-by-folder)
- [Pack metadata](#pack-metadata)
- [SourceLink, symbols and deterministic paths](#sourcelink-symbols-and-deterministic-paths)
- [License file](#license-file)
- [Package validation](#package-validation)
- [When pack items are collected](#when-pack-items-are-collected)
- [Sibling dependency ranges](#sibling-dependency-ranges)
- [Third-party notices](#third-party-notices)
- [Analyzer and source-generator packages](#analyzer-and-source-generator-packages)
- [Tool packages](#tool-packages)
- [Build files inside a package](#build-files-inside-a-package)
- [Packing and inspecting](#packing-and-inspecting)
- [Build-performance notes](#build-performance-notes)
- [Prefer and avoid](#prefer-and-avoid)
- [Sources](#sources)

## Version properties

| Property | Default | Meaning |
|---|---|---|
| `VersionPrefix` | `1.0.0` | The `major.minor.patch` part; set once in the root `Directory.Build.props` |
| `VersionSuffix` | empty | The prerelease label (`rc`, `preview.1`) |
| `Version` | `VersionPrefix`, plus `-VersionSuffix` when set | The one value the other versions derive from |
| `PackageVersion` | `Version` | The NuGet package version |
| `AssemblyVersion` | `Version` without the label | Binding version; changes break strong-name binding |
| `FileVersion` | `AssemblyVersion` | The Win32 file version |
| `InformationalVersion` | `Version` plus `+<commit>` when SourceLink is active | Shown by tools |

Set `VersionPrefix` and `VersionSuffix`, never `Version` and `PackageVersion` separately: the SDK joins them. A release candidate is a
suffix, switched by a flag, not a second version number:

```xml
<!-- Root Directory.Build.props -->
<PropertyGroup Label="Version">
	<VersionPrefix Condition=" '$(VersionPrefix)' == '' ">2.4.0</VersionPrefix>
</PropertyGroup>

<!-- Hook file loaded after the SDK props (see evaluation-and-import-order.md) -->
<PropertyGroup Label="Version" Condition=" '$(IsReleaseCandidate)' == 'true' ">
	<VersionSuffix Condition=" '$(VersionSuffix)' == '' ">rc</VersionSuffix>
</PropertyGroup>
```

One version for every packable project of a repository keeps sibling dependency ranges simple; the CI job overrides it with
`-p:VersionPrefix=<x.y.z>` and `-p:VersionSuffix=<label>` (a command-line global property beats the file). Do not derive `FileVersion` from the
current time: it changes every build and breaks byte-for-byte reproducibility
([signing-and-reproducibility.md](signing-and-reproducibility.md)).

## Packability by folder

`IsPackable` selects which projects `dotnet pack` packs. The SDK defaults it to `true` only late (in the NuGet pack targets), so any
property group that is gated on `IsPackable` and evaluated before the project body sees an empty value unless a props file sets it:

```xml
<!-- Hook file loaded after the SDK props: make IsPackable known in the props phase -->
<PropertyGroup Label="Packability">
	<IsPackable Condition=" '$(IsPackable)' == '' ">true</IsPackable>
</PropertyGroup>
```

Set `IsPackable` per folder in a nested `Directory.Build.props` (applications and tests `false`), never in a csproj: the license,
symbol, validation and audit defaults are evaluated before the project body and would miss a csproj value
([evaluation-and-import-order.md](evaluation-and-import-order.md)). A tool in an applications folder is made packable by a
`Directory.Build.props` in **its own folder** (it imports the parent first, then sets `IsPackable` `true`); the same csproj value would
build, but the package would lack the packable-only defaults. Set `WarnOnPackingNonPackableProject` to `false` for non-packable
projects so a solution-wide `dotnet pack` stays quiet.
`GeneratePackageOnBuild` `true` makes every build pack; leave it unset and pack in a dedicated step (see
[Build-performance notes](#build-performance-notes)).

## Pack metadata

Shared metadata lives in `Directory.Build.props`, guarded so a project or the command line wins; a project sets only what is its own.

| Property | Where | Notes |
|---|---|---|
| `Authors`, `Company`, `Product`, `Copyright` | root props | `Authors` is required by NuGet; `Copyright` is free text |
| `Description` | root props fallback, **every packable project overrides it** | Shown on the feed page; the SDK packs the placeholder `Package Description` when unset; one sentence specific to the package |
| `PackageTags` | root props | Semicolon list |
| `PackageProjectUrl` | root props or a late target | Falls back to `RepositoryUrl` (see below) |
| `RepositoryUrl`, `RepositoryType` | **not set**: SourceLink derives them from the git remote | Setting them invites drift |
| `PackageReadmeFile` | csproj, with a `None` item that packs the file | Shown on the feed page |
| `PackageIcon` | csproj, with a `None` item that packs the file | PNG or JPG |
| `PackageLicenseExpression` or `PackageLicenseFile` | root props | Mutually exclusive; see [License file](#license-file) |

Without a `Description` the SDK packs the placeholder `Package Description`, and a root fallback hides the gap the same way. Guard it with a test that
fails when a packable project's `Description` is empty, equals the root fallback or equals `Package Description` ([test-projects.md](test-projects.md)).

`PackageLicenseUrl` and `PackageIconUrl` are deprecated ([deprecations.md](deprecations.md)). `RepositoryUrl` is only known inside a build
target when SourceLink derives it, so a fallback that copies it must be a target, not a property:

```xml
<!-- WHY a target: SourceLink sets RepositoryUrl from the git remote inside a target; a property group is evaluated before any target runs. -->
<Target Name="SetFallbackPackageProjectUrl" BeforeTargets="GenerateNuspec" Condition=" '$(IsPackable)' == 'true' And '$(PackageProjectUrl)' == '' ">
	<PropertyGroup>
		<PackageProjectUrl>$(RepositoryUrl)</PackageProjectUrl>
	</PropertyGroup>
</Target>
```

## SourceLink, symbols and deterministic paths

The .NET SDK bundles SourceLink for GitHub, Azure Repos, GitLab and Bitbucket; no `Microsoft.SourceLink.*` package reference is needed
for a current SDK. Typical settings for a packable project in a Release build, written as guarded defaults in a hook file:

```xml
<PropertyGroup Label="Release packaging" Condition=" $(Configuration.StartsWith('Release')) And '$(IsPackable)' == 'true' ">
	<PublishRepositoryUrl Condition=" '$(PublishRepositoryUrl)' == '' ">true</PublishRepositoryUrl>
	<IncludeSymbols Condition=" '$(IncludeSymbols)' == '' ">true</IncludeSymbols>
	<SymbolPackageFormat Condition=" '$(SymbolPackageFormat)' == '' ">snupkg</SymbolPackageFormat>
	<EmbedUntrackedSources Condition=" '$(EmbedUntrackedSources)' == '' ">true</EmbedUntrackedSources>
</PropertyGroup>
```

`StartsWith('Release')` keeps custom configurations such as `ReleaseDocker` on the Release defaults. `ContinuousIntegrationBuild`
`true` (set by the CI job, never by a developer's machine) rewrites source paths to deterministic ones
([common-build-settings.md](common-build-settings.md)). `EmbedAllSources` embeds every source file in the pdb; leave it `false` unless
symbols must be self-contained.

## License file

Use `PackageLicenseExpression` for an SPDX identifier (`MIT`). Use `PackageLicenseFile` when the license is a file, and pack the file:

```xml
<PropertyGroup Condition=" '$(IsPackable)' == 'true' ">
	<PackageLicenseFile Condition=" '$(PackageLicenseFile)' == '' ">LICENSE</PackageLicenseFile>
</PropertyGroup>
<ItemGroup Condition=" '$(IsPackable)' == 'true' ">
	<None Include="$(MSBuildThisFileDirectory)../LICENSE" Pack="true" PackagePath="" />
</ItemGroup>
```

The file name in `PackageLicenseFile` must equal the packed file's path inside the package; an empty `PackagePath` puts it at the root.
Setting both an expression and a file is an error. Put the `None` item in the items-phase hook file, the property in the props-phase one.

## Package validation

`EnablePackageValidation` `true` runs after pack and checks the package for compatibility across its target frameworks; with
`PackageValidationBaselineVersion` (or `PackageValidationBaselinePath`) it also compares the public API with an earlier release and
fails on a breaking change. Enable it in the packable-only property group. Turn it **off** for packages with no `lib/` assembly
(analyzer packages, tool packages): there is nothing to compare. Validation adds time to every pack
([Build-performance notes](#build-performance-notes)).

## When pack items are collected

Static items need no target: a `None` or `Content` item with `Pack="true"` and `PackagePath` declared in a props or targets file is
picked up automatically. Items produced during the build need a target, and its anchor matters:

- `GenerateNuspec` has `_GetPackageFiles` (the private target that copies `Content`, `None`, `Compile` and `EmbeddedResource` items
  with `Pack="true"` into `_PackageFiles`) in its `DependsOnTargets`. `DependsOnTargets` run **before** `BeforeTargets` hooks
  ([custom-targets-and-tasks.md](custom-targets-and-tasks.md)), so a target with `BeforeTargets="GenerateNuspec"` adds its items after the
  collector has run and they are silently left out of the package.
- Add generated pack items with `BeforeTargets="_GetPackageFiles"`. The anchor is private; confirm the file ended up in the package
  (see [Packing and inspecting](#packing-and-inspecting)) and re-check after an SDK update.
- Properties and `_ProjectReferencesWithVersions` edits are read by `GenerateNuspec` itself, so `BeforeTargets="GenerateNuspec"` is
  correct for those (the fallback URL above, the range rewrite below).
- A dedicated build file per pack-time concern (notices, ranges) registered as one more entry of the hook list keeps the general props
  files small ([directory-build-layering.md](directory-build-layering.md)).

## Sibling dependency ranges

When one packable project references another in the same repository, `dotnet pack` writes the dependency with the sibling's bare
version (`2.4.0`), which NuGet reads as "2.4.0 or higher, no upper bound". A later major line built from another branch can then float
into a 2.x package's graph. No supported setting emits a bounded range for a `ProjectReference` (NuGet/Home issues 5556 and 5540), so
rewrite the private `_ProjectReferencesWithVersions` item between its creation and the nuspec:

```xml
<!-- Root Directory.Build.props: the exclusive upper bound, computed once. -->
<NextMajorVersion Condition=" '$(NextMajorVersion)' == '' ">$([MSBuild]::Add($(VersionPrefix.Split('.')[0]), 1))</NextMajorVersion>

<!-- A packable-only build file registered on the BeforeMicrosoftNETSdkTargets hook list. -->
<PropertyGroup Condition=" '$(IsPackable)' == 'true' ">
	<!-- WHY: the upper bound carries a prerelease marker, so NuGet warns NU5104 for every sibling dependency of a stable package. -->
	<NoWarn>$(NoWarn);NU5104</NoWarn>
</PropertyGroup>

<Target Name="BoundSiblingDependencyVersions" AfterTargets="_GetProjectReferenceVersions" BeforeTargets="GenerateNuspec" Condition=" '$(IsPackable)' == 'true' ">
	<ItemGroup>
		<_ProjectReferencesWithVersions>
			<ProjectVersion Condition=" '%(_ProjectReferencesWithVersions.ProjectVersion)' != '' ">[%(ProjectVersion), $(NextMajorVersion).0.0-0)</ProjectVersion>
		</_ProjectReferencesWithVersions>
	</ItemGroup>
</Target>
```

Verified on SDK 10.0.401: `VersionPrefix` `2.4.1` gives the range `[2.4.1, 3.0.0-0)`. Why `-0`: SemVer sorts every prerelease of `3.0.0`
below `3.0.0` itself, so a plain `3.0.0` upper bound still admits `3.0.0-preview.1`; `3.0.0-0` is the lowest possible prerelease and
excludes them all. Because `_GetProjectReferenceVersions` and `_ProjectReferencesWithVersions` are undocumented SDK internals, pair the
hook with the verify target in [custom-targets-and-tasks.md](custom-targets-and-tasks.md): it reads the generated nuspec after
`GenerateNuspec` and fails when a sibling dependency (matched by the package id prefix) has no comma, that is no range. External package
dependencies stay bare on purpose.

## Third-party notices

A package that embeds third-party content ships the notice for **that content only**, not the repository-wide file. A target extracts the
matching section of a repository-wide notices file into `obj/`, then packs it at the package root:

```xml
<Target Name="GenerateVendorXNotices" BeforeTargets="_GetPackageFiles" Condition=" '$(UseVendorX)' == 'true' And '$(IsPackable)' == 'true' ">
	<PropertyGroup>
		<_VendorXNoticesPath>$(IntermediateOutputPath)THIRD-PARTY-NOTICES.md</_VendorXNoticesPath>
	</PropertyGroup>
	<!-- The script copies one section (matched by exact heading text) of the repository notices file; a failure fails the pack.
	     extract-notice-section stands for your own script; this skill does not ship one. -->
	<Exec Command="&quot;$(RepoRoot)scripts/extract-notice-section&quot; --source &quot;$(RepoRoot)THIRD-PARTY-NOTICES.md&quot; --heading &quot;Vendor X&quot; --output &quot;$(_VendorXNoticesPath)&quot;" />
	<ItemGroup>
		<None Include="$(_VendorXNoticesPath)" Pack="true" PackagePath="THIRD-PARTY-NOTICES.md" Visible="false" />
	</ItemGroup>
</Target>
```

Three gating styles exist; pick by how many packages share the notice:

| Style | Gate | Use when |
|---|---|---|
| Opt-in property | `UseVendorX` (the property that already pulls the dependency in) | The notice follows a dependency a project turns on |
| Family property | `EmbedsVendorY`, set **centrally** in the props-phase hook file from a path convention | Several packages ship the same section; a new member needs no edit |
| Project name | `'$(MSBuildProjectName)' == 'Contoso.MyProduct.Foo'` | One package, no opt-in property; never invent a property only to carry a notice |

```xml
<!-- Props-phase hook file: a project that has this folder belongs to the family; a value from the command line is kept. -->
<PropertyGroup Condition=" '$(EmbedsVendorY)' == '' And Exists('$(MSBuildProjectDirectory)/vendor/VENDOR_Y_VERSION') ">
	<EmbedsVendorY>true</EmbedsVendorY>
</PropertyGroup>
```

Rules: every target writes **its own file name** into `obj/` and packs it under its own `PackagePath`; two targets that match one project and
write the same file silently overwrite each other, so a project that needs two notices uses `THIRD-PARTY-NOTICES.<Section>.md` for the
second. Enforce one section per target and one file per section with an architecture test
([test-projects.md](test-projects.md)). Anchor on `_GetPackageFiles`, not `GenerateNuspec`.

A pack-time `Exec` makes its tool (a script host such as `pwsh`, for example) a prerequisite of every build that produces a package:
`dotnet pack`, and any build, publish or run with `GeneratePackageOnBuild` on. Probe for the tool first and fail with a message that names it
([custom-targets-and-tasks.md](custom-targets-and-tasks.md#running-tools-with-exec)); a build that produces no package never runs the target.

## Analyzer and source-generator packages

A package that carries a Roslyn analyzer or generator puts the assembly under `analyzers/dotnet/cs`, not `lib/`, and ships no runtime
dependency:

```xml
<PropertyGroup>
	<!-- Roslyn loads analyzers in hosts that run netstandard2.0; keep the default framework off this project. -->
	<AdditionalTargetFrameworks>netstandard2.0</AdditionalTargetFrameworks>
	<DisableDefaultTargetFrameworks>true</DisableDefaultTargetFrameworks>
	<IsRoslynComponent>true</IsRoslynComponent>
	<EnforceExtendedAnalyzerRules>true</EnforceExtendedAnalyzerRules>
	<!-- The analyzer targets netstandard2.0, which has no AOT analysis (NETSDK1210); not a library consumers run. -->
	<IsAotCompatible>false</IsAotCompatible>

	<IncludeBuildOutput>false</IncludeBuildOutput>
	<DevelopmentDependency>true</DevelopmentDependency>
	<SuppressDependenciesWhenPacking>true</SuppressDependenciesWhenPacking>
	<EnablePackageValidation>false</EnablePackageValidation>
	<TargetsForTfmSpecificContentInPackage>$(TargetsForTfmSpecificContentInPackage);PackGeneratorAssembly</TargetsForTfmSpecificContentInPackage>
</PropertyGroup>

<Target Name="PackGeneratorAssembly">
	<ItemGroup>
		<TfmSpecificPackageFile Include="$(TargetPath)" PackagePath="analyzers/dotnet/cs" />
	</ItemGroup>
</Target>

<ItemGroup>
	<PackageReference Include="Microsoft.CodeAnalysis.CSharp" PrivateAssets="all" />
</ItemGroup>
```

| Setting | Effect |
|---|---|
| `IncludeBuildOutput` `false` | Nothing goes to `lib/` |
| `DevelopmentDependency` `true` | Consumers add the package with `PrivateAssets="all"`; it never flows to their consumers |
| `SuppressDependenciesWhenPacking` `true` | The nuspec lists no dependencies |
| `TargetsForTfmSpecificContentInPackage` and `TfmSpecificPackageFile` | Adds the built assembly at a chosen `PackagePath` |
| `EnforceExtendedAnalyzerRules` | Flags banned APIs in analyzer code (RS1035 and related) |

A `PackageReference` with `PrivateAssets="all"` is left out of the packed nuspec's dependencies (verified on SDK 11.0.100), so the Roslyn
reference above never reaches consumers. The same holds in an ordinary library: mark a reference `all` only when the packed code does not
need it at run time, or consumers restore without it and fail when the code loads.

Inside the repository the generator is consumed as a project reference that is analyzer-only:

```xml
<ProjectReference Include="$(RepoRoot)src/Contoso.CodeTools/Contoso.CodeTools.csproj" OutputItemType="Analyzer" ReferenceOutputAssembly="false" />
```

A project that must also call the generator's types (its own tests) opts in with an `Update` item that sets `ReferenceOutputAssembly`
`true`, driven by a flag property. The `build/<PackageId>.targets` file of the generator ships through the shared pack rule in
[usings-and-transitive-build-files.md](usings-and-transitive-build-files.md).

When generated code needs runtime types (attributes, helpers), either ship them in a separate ordinary package, or ship one package with both
`lib/` and `analyzers/` that is not a development dependency. With the separate package, remember that the generator package is a development
dependency and never reaches the consumers of a package that uses it: a packed library that uses the generator references the runtime package
directly, or its consumers compile against generated code whose helpers they do not have. A generator can also emit its attributes itself
(`RegisterPostInitializationOutput`).

Analyzer release-tracking files
(`AnalyzerReleases.Shipped.md`, `AnalyzerReleases.Unshipped.md`) are `AdditionalFiles`.

## Tool packages

```xml
<!-- The tool's csproj -->
<PropertyGroup>
	<PackAsTool>true</PackAsTool>
	<ToolCommandName>myproduct</ToolCommandName>
</PropertyGroup>

<!-- Directory.Build.props next to that csproj, after importing the parent first -->
<PropertyGroup>
	<IsPackable>true</IsPackable>
</PropertyGroup>
```

A folder of applications normally sets `OutputType` `Exe` and `IsPackable` `false`; the one tool opts back in **in folder props**, because
the packaging defaults are evaluated before the csproj (see
[../assets/templates/csproj/tool.csproj.template](../assets/templates/csproj/tool.csproj.template)). Constraints from the SDK:
NETSDK1053 (a tool cannot be self-contained) and NETSDK1146 (a tool cannot set a target platform such as `net10.0-windows`). Since
.NET 10 a tool can ship platform-specific builds: list them in `ToolPackageRuntimeIdentifiers` and the SDK packs one package per
runtime plus a pointer package. Disable package validation when the tool exposes no library API. Install and run:
`dotnet tool install --global <PackageId>` or `dotnet tool install --tool-path <dir> <PackageId>`.

## Build files inside a package

A project's `build/Project.props` ships as `build/<PackageId>.props` **and** `buildTransitive/<PackageId>.props` so package consumers
receive the same global usings that project-reference consumers get; remove the default `None` item for the file so it is not
listed twice. Full group and mechanics: [usings-and-transitive-build-files.md](usings-and-transitive-build-files.md).

**A Razor class library** gets props files from the static web assets SDK at pack time: `build/`, `buildMultiTargeting/` and
`buildTransitive/<PackageId>.props`, a chain that ends in `build/Microsoft.AspNetCore.StaticWebAssets.props` (the list of the package's assets) and
`build/Microsoft.AspNetCore.StaticWebAssetEndpoints.props`. A library that packs its own `<PackageId>.props` must not ship both: the SDK's pack targets
expect it to turn the generated chain off and import the asset lists itself. Without the imports a consumer gets none of the package's static web assets.

```xml
<!-- Project file or folder props of the Razor class library: the library's own build/Project.props replaces the generated chain. -->
<PropertyGroup>
	<StaticWebAssetsDisableProjectBuildPropsFileGeneration>true</StaticWebAssetsDisableProjectBuildPropsFileGeneration>
	<StaticWebAssetsDisableProjectBuildMultiTargetingPropsFileGeneration>true</StaticWebAssetsDisableProjectBuildMultiTargetingPropsFileGeneration>
	<StaticWebAssetsDisableProjectBuildTransitivePropsFileGeneration>true</StaticWebAssetsDisableProjectBuildTransitivePropsFileGeneration>
</PropertyGroup>

<!-- build/Project.props, packed to build/ and buildTransitive/: ../build/ resolves from both; the guard skips project-reference consumers. -->
<Import Project="$(MSBuildThisFileDirectory)../build/Microsoft.AspNetCore.StaticWebAssets.props"
		Condition=" Exists('$(MSBuildThisFileDirectory)../build/Microsoft.AspNetCore.StaticWebAssets.props') " />
<Import Project="$(MSBuildThisFileDirectory)../build/Microsoft.AspNetCore.StaticWebAssetEndpoints.props"
		Condition=" Exists('$(MSBuildThisFileDirectory)../build/Microsoft.AspNetCore.StaticWebAssetEndpoints.props') " />
```

Check the packed `.nupkg` for both asset lists and the `staticwebassets/` folder ([Packing and inspecting](#packing-and-inspecting)); consider guarding
the import with a test. The SDK's JSON-manifest packaging for `net11.0` and later emits `.targets` files instead: re-check the names there.

## Packing and inspecting

Pack through the gate, after a Release build, without rebuilding:

```text
dotnet run --file <skill-dir>/scripts/dotnet-gate.cs -- run -- dotnet build <solution> -c Release
dotnet run --file <skill-dir>/scripts/dotnet-gate.cs -- run -- dotnet pack <solution> -c Release --no-build -o artifacts/packages
```

A `.nupkg` is a zip: list it with `unzip -l <file>.nupkg` and read the `.nuspec` inside to check dependencies, license, tags and
the `analyzers/` or `lib/` layout. Check after any change to a pack hook that the expected file is present and that
dependency ranges are bounded.

## Build-performance notes

- `GeneratePackageOnBuild` `true` packs on every Release build of every packable project; with a solution-wide default that doubles the
  cost of a CI build that packs again later. Prefer `dotnet pack --no-build` as its own step.
- `EnablePackageValidation` adds an analysis pass per package; run it in the pack step, not in inner-loop builds (gate it on
  `$(Configuration.StartsWith('Release'))`).
- `GenerateNuspec` is incremental on `NuGetPackInput` and `NuGetPackOutput`, which include the project file; a rewritten generated
  file (a notice, a props file) invalidates it, so write those with `WriteOnlyWhenDifferent`.
- Notice generation runs an external process per packable project of a family; gate it on the family property and on `IsPackable` so
  only packing builds pay for it.
- Symbols packages (`snupkg`) roughly double pack output; enable them in Release only.

## Prefer and avoid

| Prefer | Avoid |
|---|---|
| `VersionPrefix` and `VersionSuffix` | Writing `Version` and `PackageVersion` by hand in several places |
| Guarded defaults in the root props, project values only for what is its own | Copying metadata into every csproj |
| `PackageLicenseExpression` or one `PackageLicenseFile` with the file packed | Both, or the deprecated `PackageLicenseUrl` |
| `BeforeTargets="_GetPackageFiles"` plus a content check for generated pack items | `BeforeTargets="GenerateNuspec"` for items |
| A bounded range for sibling packages and a verify target | Bare sibling versions in a multi-major repository |
| `DevelopmentDependency` and `analyzers/dotnet/cs` for generators | A generator in `lib/` with runtime dependencies |
| `IsPackable` per folder, a tool opts in in a props file next to it | `IsPackable` in a csproj when props-phase packaging defaults depend on it |
| Deterministic `FileVersion` | A timestamp-based `FileVersion` in a reproducible build |

Related failures: [pitfalls.md](pitfalls.md); retired metadata: [deprecations.md](deprecations.md); signing and reproducible builds:
[signing-and-reproducibility.md](signing-and-reproducibility.md); package sources: [nuget-configuration.md](nuget-configuration.md).

## Sources

- https://learn.microsoft.com/en-us/nuget/reference/msbuild-targets
- https://learn.microsoft.com/en-us/nuget/consume-packages/package-references-in-project-files
- https://learn.microsoft.com/en-us/dotnet/core/project-sdk/msbuild-props
- https://learn.microsoft.com/en-us/dotnet/fundamentals/apicompat/package-validation/overview
- https://learn.microsoft.com/en-us/nuget/guides/analyzers-conventions
- https://learn.microsoft.com/en-us/nuget/concepts/package-versioning
- https://learn.microsoft.com/en-us/dotnet/standard/library-guidance/nuget
- https://learn.microsoft.com/en-us/dotnet/standard/library-guidance/sourcelink
- https://learn.microsoft.com/en-us/dotnet/core/tools/global-tools-how-to-create
- https://learn.microsoft.com/en-us/dotnet/core/tools/sdk-errors/
- https://github.com/dotnet/sdk/blob/main/src/StaticWebAssetsSdk/Targets/Microsoft.NET.Sdk.StaticWebAssets.Pack.targets

Verified against .NET SDK 10.0.401 (MSBuild) on 2026-12-02.
