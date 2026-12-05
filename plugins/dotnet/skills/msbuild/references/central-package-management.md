# Central package management

`Directory.Packages.props`: one place for every package version, with family version properties, transitive pins, conditional and overridden versions, global references and the implicit-pack caveat.

Applies to: .NET SDK 8–10+ (MSBuild)

## Contents

- [Enabling it](#enabling-it)
- [File layout](#file-layout)
- [Family version properties](#family-version-properties)
- [Transitive pinning](#transitive-pinning)
- [Conditional versions](#conditional-versions)
- [VersionOverride](#versionoverride)
- [GlobalPackageReference](#globalpackagereference)
- [Implicit SDK pack references (NU1009)](#implicit-sdk-pack-references-nu1009)
- [Nested files and lock files](#nested-files-and-lock-files)
- [Bumping versions](#bumping-versions)
- [Build-performance notes](#build-performance-notes)
- [Errors at a glance](#errors-at-a-glance)
- [Prefer and avoid](#prefer-and-avoid)
- [Sources](#sources)

## Enabling it

Create `Directory.Packages.props` at the repository root and set `ManagePackageVersionsCentrally` to `true`. Projects then declare **bare**
`PackageReference` items (no `Version`); the version comes from the `PackageVersion` item of the same id.

```xml
<!-- Directory.Packages.props -->
<Project>
	<PropertyGroup>
		<ManagePackageVersionsCentrally>true</ManagePackageVersionsCentrally>
		<CentralPackageTransitivePinningEnabled>true</CentralPackageTransitivePinningEnabled>
	</PropertyGroup>
	<ItemGroup Label="Runtime Dependencies">
		<PackageVersion Include="Microsoft.Extensions.Options" Version="$(NuGet_Microsoft_Extensions_Version)" />
	</ItemGroup>
</Project>

<!-- A csproj -->
<ItemGroup>
	<PackageReference Include="Microsoft.Extensions.Options" />
</ItemGroup>
```

MSBuild imports only the **nearest** `Directory.Packages.props`. Verified on SDK 10.0.401: it is imported by `NuGet.props`, after the whole
`Directory.Build.props` chain and its hooks, and before the project body. Consequences: a `PropertyGroup` condition in it sees only properties assigned earlier; an
**item** condition sees the final value of every property, including ones set in the csproj; `$(MSBuildProjectName)` is always available.

Turn it off for one project with `<ManagePackageVersionsCentrally>false</ManagePackageVersionsCentrally>` in that csproj. Metadata such as
`PrivateAssets` and `IncludeAssets` stays on the `PackageReference`, not on the `PackageVersion`.

## File layout

Group `PackageVersion` items in labelled `ItemGroup`s and keep each group alphabetical, one package per line:

| Label | Content |
|---|---|
| `Runtime Dependencies` | Packages a shipped assembly needs at run time |
| `Dev Dependencies` | Analyzers, generators, build-time packages, `GlobalPackageReference` items |
| `Test Dependencies` | Test frameworks, test hosts, coverage, containers used only by tests |
| `Transitive` | Pins for packages no project references directly, each with a comment |

A package that moves from test-only to shipped moves group with a comment saying why. Comments sit on their own line above the item, and
name the reason, the advisory or error code and the date a version was checked.

## Family version properties

Packages released together must move together. Put one property per family in a labelled `PropertyGroup` and use it in every member:

```xml
<PropertyGroup Label="Nuget Versions">
	<!--
		Extensions packages ship on one servicing band. A newer package whose dependency floor is above this band fails restore
		with NU1605 or NU1109, so change every package of the family in one edit, or none.
	-->
	<NuGet_Microsoft_Extensions_Version>10.0.15</NuGet_Microsoft_Extensions_Version>
	<NuGet_XUnit_V3_Version>4.0.3</NuGet_XUnit_V3_Version>
</PropertyGroup>
```

- Name: `NuGet_<Family>_Version`, underscores for dots. A family that ships on its own release train gets its own property, even when its
  name matches another family's prefix; a comment says which train.
- Pair a family with the packages it pulls in: with transitive pinning on, a pin below a dependency's floor is an error (below), so raising a
  consumer without raising its dependency family fails restore.
- A property in `Directory.Packages.props` is a normal property: a project, folder or command line can override it, which is useful for a
  one-off experiment (`-p:NuGet_Microsoft_Extensions_Version=10.0.14`) and dangerous in a project file.

## Transitive pinning

`CentralPackageTransitivePinningEnabled` promotes a `PackageVersion` entry to a top-level dependency when the package appears **transitively**, so
a security fix needs only a pin, not a direct reference. One entry therefore pins that package in every project under the
`Directory.Packages.props` whose graph pulls it in, not only in the project that needed the fix.

```xml
<ItemGroup Label="Transitive">
	<!--
		ExamplePackage 2.0.0 is pulled in by SomeDependency and carries advisory GHSA-xxxx (NU1903). Pinned forward within the same
		major version; remove the pin when SomeDependency ships a fixed dependency.
	-->
	<PackageVersion Include="ExamplePackage" Version="2.1.0" />
</ItemGroup>
```

Rules: a pin may not be lower than the version a dependency asks for (restore raises `NU1109`); keep a pin within the same major version unless the consumer
was verified; each pin carries the advisory id and the dependency that drags the old version in; revisit pins whenever the dependency is bumped. For a **library that
is packed**, a pinned transitive package becomes an explicit dependency in the nuspec (the NuGet documentation shows both packages in the dependency group),
so a pin also changes what consumers restore: review pins before packing a library.

## Conditional versions

Item conditions can use reserved properties and the final value of any property:

```xml
<!-- One project needs an older build of a package: the first line names it, the second covers everyone else. -->
<PackageVersion Include="ExamplePackage" Version="1.4.0" Condition=" '$(MSBuildProjectName)' == 'MyProduct.Legacy' " />
<PackageVersion Include="ExamplePackage" Version="2.1.0" Condition=" '$(MSBuildProjectName)' != 'MyProduct.Legacy' " />

<!-- Different versions per target framework of a multi-targeting project -->
<PackageVersion Include="ExamplePackage" Version="1.0.0" Condition=" '$(TargetFramework)' == 'netstandard2.0' " />
<PackageVersion Include="ExamplePackage" Version="2.0.0" Condition=" '$(TargetFramework)' == 'net10.0' " />
```

Typical reason for a per-project version: a source generator that must compile against an older compiler API than the rest of the repository (see
[common-build-settings.md](common-build-settings.md)). Give the exception a comment with the error code it prevents.

## VersionOverride

A single project can ignore the central version with `VersionOverride` on its `PackageReference`:

```xml
<PackageReference Include="ExamplePackage" VersionOverride="3.0.0" />
```

Use it rarely and with a reason comment. Forbid it repository-wide with `<CentralPackageVersionOverrideEnabled>false</CentralPackageVersionOverrideEnabled>`
in `Directory.Packages.props` or `Directory.Build.props`; a `VersionOverride` then fails restore. Prefer a conditional `PackageVersion`, which keeps every exception visible in one file.

## GlobalPackageReference

`GlobalPackageReference` in `Directory.Packages.props` adds a package to **every** project, as a development dependency: private to the project and
without compile-time assets. Use it for analyzers and build-extending packages, not for runtime libraries.

```xml
<ItemGroup Label="Dev Dependencies">
	<GlobalPackageReference Include="Roslynator.Analyzers" Version="$(NuGet_Roslynator_Version)" />
</ItemGroup>
```

Verified in the SDK's `NuGet.targets`: each item is added as a `PackageReference` with `IncludeAssets` `Runtime;Build;Native;contentFiles;Analyzers`,
`PrivateAssets` `All` and no version, and as a `PackageVersion` with the given version; the switch `RestoreEnableGlobalPackageReference=false` turns it off.
Needs NuGet 6.4 or later and `ManagePackageVersionsCentrally`. When a project must be able to opt out, use an injected `PackageReference` behind a flag instead (see
[usings-and-transitive-build-files.md](usings-and-transitive-build-files.md)).

## Implicit SDK pack references (NU1009)

The SDK adds some packages itself (runtime packs, the ILCompiler pack for Native AOT, apphost packs). A `PackageVersion` for such a package fails restore:

```text
NU1009: The following PackageReference items are implicitly defined and cannot define a PackageVersion item: <PackageName>.
```

The SDK owns that version. If a security finding (`NU1903`) forces a different pack version than the SDK bundles, do not add a `PackageVersion`: override the
SDK's own metadata, in a target that runs before the SDK resolves its packs. Sketch, to be confirmed against the SDK in use (the verified SDK carries the version as the
`ILCompilerPackVersion` metadata of `KnownILCompilerPack`, and resolves packs in `ProcessFrameworkReferences`):

```xml
<!-- Remove this target when the SDK bundles the fixed pack version. -->
<Target Name="PinIlCompilerPack" BeforeTargets="ProcessFrameworkReferences" Condition=" '$(PublishAot)' == 'true' ">
	<ItemGroup>
		<KnownILCompilerPack Update="@(KnownILCompilerPack)" ILCompilerPackVersion="$(NuGet_ILCompilerPack_Version)" />
	</ItemGroup>
</Target>
```

Hold the version in a family property with a comment that names the advisory and the removal condition.

## Nested files and lock files

A nested `Directory.Packages.props` replaces the root one unless it imports it; change a parent version with `Update`, not `Include`:

```xml
<Project>
	<Import Project="$([MSBuild]::GetPathOfFileAbove('Directory.Packages.props', '$(MSBuildThisFileDirectory)../'))" />
	<ItemGroup>
		<PackageVersion Update="ExamplePackage" Version="1.4.0" />
	</ItemGroup>
</Project>
```

Several package sources under central management raise `NU1507`: map sources with package source mapping or use one source. `packages.lock.json`
(`RestorePackagesWithLockFile`, `RestoreLockedMode` in CI) pins the full resolved graph per project; with it, pin the SDK exactly too
(`rollForward` `disable`) so the SDK and the graph stay in lockstep (see [common-build-settings.md](common-build-settings.md)). Floating versions (`1.*`) are rejected unless
`CentralPackageFloatingVersionsEnabled` is on, and they cost reproducibility; avoid them.

## Bumping versions

1. Look up the version on the package feed; do not guess one. Check the package's dependency floor against the family property.
2. Change the family property or the single `PackageVersion`; remove any pin that the new version makes unnecessary.
3. Restore and build through the gate (see [build-gate.md](build-gate.md)); read `NU1605`, `NU1109`, `NU1202` first.
4. Re-run the audit (restore logs `NU1901` to `NU1904`) and update advisory comments.
5. Batch bumps into one change, for the reason below.

## Build-performance notes

- **Every project carries the whole file.** Verified in a restored project's `obj/project.assets.json`: a `centralPackageVersions` map lists every `PackageVersion` in scope
  (sixty entries in a project that had six direct dependencies), and `obj/project.nuget.cache` stores a `dgSpecHash` of the restore inputs. Editing any
  `PackageVersion` therefore changes the restore inputs of **every** project, and the next restore is no longer a no-op anywhere. Batch version bumps, and do not
  churn the file with formatting-only edits.
- **Keep the file lean.** Unused `PackageVersion` entries are still copied into every project's restore graph; delete the ones nothing references.
- **Transitive pinning adds graph work.** Each project resolves the pins over its whole graph; the cost is small per project but is paid in every project. Keep pins to
  the ones with a reason.
- **Property indirection is free** at the scale of one repository; the cost is in the restore graph, not in `$(NuGet_..._Version)` expansion.
- **Lock files add churn.** A change to a version rewrites the lock file in every project; use `RestoreLockedMode` in CI to catch drift without rewriting.

## Errors at a glance

| Code | Meaning | Fix |
|---|---|---|
| `NU1008` | A `PackageReference` has a `Version` under central management | Remove `Version` from the csproj; add a `PackageVersion` |
| `NU1010` | A `PackageReference` has no matching `PackageVersion` | Add the `PackageVersion`; check the package id spelling |
| `NU1009` | A `PackageVersion` names an implicit SDK package | Delete it; override the SDK metadata |
| `NU1109` | A transitive pin is below a dependency's floor | Raise the pin; pins cannot downgrade |
| `NU1605` | A direct or pinned version is below a dependency's floor | Raise the version, or the family property |
| `NU1507` | Several package sources without mapping | Add package source mapping |
| `NU1903` and friends | Audit advisory | See [common-build-settings.md](common-build-settings.md#nuget-audit) |

## Prefer and avoid

| Prefer | Avoid |
|---|---|
| Bare `PackageReference` plus central `PackageVersion` | `Version` or `VersionOverride` in csproj files |
| One family property, one edit | The same version number typed in several lines |
| Pins with advisory id and removal condition | Silent pins nobody dares to remove |
| Conditional `PackageVersion` for exceptions | Per-project `VersionOverride` scattered across the tree |
| `GlobalPackageReference` for repository-wide analyzers | Runtime libraries as global references |

More failure modes: [pitfalls.md](pitfalls.md); retired patterns: [deprecations.md](deprecations.md).

## Sources

- https://learn.microsoft.com/en-us/nuget/consume-packages/central-package-management
- https://learn.microsoft.com/en-us/nuget/reference/errors-and-warnings/nu1008
- https://learn.microsoft.com/en-us/nuget/reference/errors-and-warnings/nu1009
- https://learn.microsoft.com/en-us/nuget/reference/errors-and-warnings/nu1010
- https://learn.microsoft.com/en-us/nuget/reference/errors-and-warnings/nu1605
- https://learn.microsoft.com/en-us/nuget/reference/errors-and-warnings/nu1109
- https://learn.microsoft.com/en-us/nuget/reference/errors-and-warnings/nu1507
- https://learn.microsoft.com/en-us/nuget/concepts/auditing-packages
- https://learn.microsoft.com/en-us/nuget/consume-packages/package-references-in-project-files

Verified against .NET SDK 10.0.401 (MSBuild) on 2026-12-02.
