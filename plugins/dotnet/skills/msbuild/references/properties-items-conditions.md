# Properties, items, metadata and conditions

The syntax core of MSBuild project files: properties, items, metadata, conditions, property and item functions, reserved properties and escaping.

Applies to: .NET SDK 8–10+ (MSBuild)

## Contents

- [Properties](#properties)
- [Property functions](#property-functions)
- [Items](#items)
- [Metadata](#metadata)
- [Item functions and transforms](#item-functions-and-transforms)
- [Conditions](#conditions)
- [Reserved and well-known properties](#reserved-and-well-known-properties)
- [Escaping](#escaping)
- [Build-performance notes](#build-performance-notes)
- [Prefer and avoid](#prefer-and-avoid)
- [Sources](#sources)

## Properties

A property is a named string, written `$(Name)`. Assign in a `PropertyGroup`; the last assignment in evaluation order wins
(see [evaluation-and-import-order.md](evaluation-and-import-order.md)). Names are case-insensitive. An undefined property reads as the empty string, so
"unset" and "set to empty" are the same to a condition.

```xml
<PropertyGroup Label="Defaults">
	<Greeting Condition=" '$(Greeting)' == '' ">hello</Greeting>
	<Greeting>$(Greeting), world</Greeting>
	<Paths>a;b</Paths>
	<Paths>$(Paths);c</Paths>
</PropertyGroup>
```

| Kind | Source | Note |
|---|---|---|
| Global | `-p:Name=value`, response files | Overrides every file assignment and flows to referenced projects |
| Environment | Process environment | Visible as properties; any later assignment overrides it |
| Reserved | MSBuild itself | Cannot be assigned (`MSBuildProjectName`, `MSBuildThisFileDirectory`) |
| Project | `PropertyGroup` | Order matters; a property sees only earlier ones |

Rules and conventions:

- Booleans are lowercase `true` and `false`; comparisons are case-insensitive, so `True` also works, but one spelling keeps diffs clean.
- A list is a semicolon-joined string; append with `$(List);new`.
- Append-or-default idiom for a hook property starts from its current value: `<Hook>$(Hook);path</Hook>`.
- Do not read an item in a property outside a target: `@(It)` stays literal text in the property pass (verified).
- Prefer a `Label` on every group so a reader (and a `-pp` search) finds it.

## Property functions

Syntax: `$(Prop.Method(args))` for an instance method of the string value, `$([Namespace.Type]::Method(args))` for a static method, and
`$([MSBuild]::Method(args))` for MSBuild's own functions. Calls nest, strings take single quotes, and an array result can be indexed.

| Need | Expression | Result (verified) |
|---|---|---|
| Prefix test | `$(S.StartsWith('My'))` | `True` (case-sensitive: `'my'` gives `False`) |
| Replace | `$(S.Replace('.', '_'))` | `MyProduct_Tests` |
| Slice | `$(S.Substring(2))`, `$(S.Substring(0, $([MSBuild]::Subtract($(S.Length), 6))))` | `Product.Tests`, `MyProduct` |
| Split and index | `$(S.Split('.')[0])` | `MyProduct` |
| Lowercase | `$(S.ToLowerInvariant())` | `myproduct.tests` |
| Default for empty | `$([MSBuild]::ValueOrDefault('$(Undefined)', 'fallback'))` | `fallback` |
| Arithmetic | `$([MSBuild]::Add(1, 2))`, `Subtract`, `Multiply`, `Divide`, `Modulo` | `3` |
| Regex | `$([System.Text.RegularExpressions.Regex]::Replace('$(S)', '\.Tests$', ''))` | `MyProduct` |
| Path pieces | `$([System.IO.Path]::GetFileNameWithoutExtension('/a/b/c.txt'))`, `Combine`, `GetDirectoryName` | `c` |
| Path helpers | `$([MSBuild]::EnsureTrailingSlash('a/b'))`, `NormalizePath('/a/b', '..', 'c')`, `MakeRelative('/a/b/', '/a/c/d.txt')` | `a/b/`, `/a/c`, `../c/d.txt` |
| Walk up for a file | `$([MSBuild]::GetPathOfFileAbove('Directory.Build.props', '$(MSBuildThisFileDirectory)../'))`, `GetDirectoryNameOfFileAbove` | path or empty |
| Versions | `$([MSBuild]::VersionGreaterThanOrEquals('10.0.1', '8.0'))` | `True` |
| Framework parts | `$([MSBuild]::GetTargetFrameworkIdentifier('net10.0'))`, `GetTargetFrameworkVersion`, `GetTargetPlatformIdentifier('net10.0-windows')` | `.NETCoreApp`, `10.0`, `windows` |
| OS test | `$([MSBuild]::IsOSPlatform('Linux'))` | `True` |
| Environment | `$([System.Environment]::GetEnvironmentVariable('NAME'))` | value or empty |
| Escape | `$([MSBuild]::Escape('a;b'))`, `Unescape('a%3Bb')` | see [Escaping](#escaping) |
| Hash | `$([MSBuild]::StableStringHash('abc'))` | stable across runs |

Only a whitelist of .NET types is callable (string, math, path, regex, version, a few file and environment members and `MSBuild`); an
unlisted type fails evaluation with MSB4212 (verified for `System.Diagnostics.Process`). Write arguments with quotes (`'x'`); `$(Prop)` inside a
quoted argument is expanded first.

Pitfalls:

- **`TrimEnd` removes characters, not a suffix.** `$(S.TrimEnd('.Tests'))` turned `MyProduct.Tests` into `MyProduc` (verified): the `t` was in the character set.
  Strip a suffix with `Substring` and the length, or with a `$` anchored regex.
- Instance methods are culture- and case-sensitive by default; compare ignoring case with
  `$([System.String]::Equals('$(A)', '$(B)', System.StringComparison.OrdinalIgnoreCase))` (verified).
- A function that reads the disk or the clock runs on **every evaluation**; keep such calls out of shared props.

## Items

An item is a typed entry with a path or name (its `Include`) and metadata. Item types are open: any name works. Common SDK types:
`Compile`, `EmbeddedResource`, `None`, `Content`, `PackageReference`, `PackageVersion`, `ProjectReference`, `Using`, `InternalsVisibleTo`.

| Operation | Meaning | Order |
|---|---|---|
| `Include="a;b;**/*.cs"` | Add items; `*` any characters in a segment, `**` any folders, `?` one character | In place |
| `Exclude="..."` | Skip matches **of this `Include` only** | Same element |
| `Remove="..."` | Delete matching items already in the list | Items added later are not affected |
| `Update="..."` | Change metadata of existing items, add nothing | Items added later are not affected |
| `Condition="..."` | Per element | Sees every final property |

```xml
<ItemGroup Label="Files">
	<Compile Include="gen/**/*.cs" Exclude="gen/skip/**" />
	<Compile Remove="gen/legacy/**" />
	<None Update="appsettings.json" CopyToOutputDirectory="PreserveNewest" />
	<PackageReference Include="Contoso.Example" />
	<InternalsVisibleTo Include="$(AssemblyNamePrefix)MyProduct.Core.Tests$(AssemblyNameSuffix)" />
</ItemGroup>
```

Verified: `Include="a;b;c;d" Exclude="b;d"` yields `a;c`; a later `Remove="b"` yields `a;c;d`.

Rules: `Remove` and `Update` act only on items **above** them, in evaluation order, which is why a project body can undo an item that a props file added.
`Include` with an empty property (`Include="$(Missing)"`) adds nothing. A glob that matches nothing is not an error. Duplicate `Include` values stay
duplicates; add `KeepDuplicates="false"` to drop them. An `ItemDefinitionGroup` sets default metadata for an item type.

## Metadata

Metadata is a name/value pair on an item, written as an attribute or a child element, and read as `%(Name)`.

```xml
<ItemGroup>
	<Asset Include="logo.png" Pack="true">
		<PackagePath>images/</PackagePath>
	</Asset>
</ItemGroup>
<ItemGroup>
	<PackedAsset Include="@(Asset->WithMetadataValue('Pack', 'true'))" />
</ItemGroup>
```

Well-known metadata exists on every item that names a file:

| Name | For `a/b/c.txt` relative to `/repo/` | Name | Value |
|---|---|---|---|
| `Identity` | `a/b/c.txt` | `RelativeDir` | `a/b/` |
| `FullPath` | `/repo/a/b/c.txt` | `Directory` | `repo/a/b/` (no root) |
| `RootDir` | `/` | `RecursiveDir` | folder matched by `**` |
| `Filename` | `c` | `Extension` | `.txt` |
| `ModifiedTime`, `CreatedTime`, `AccessedTime` | file times | | |

Referencing `%(Name)` inside a task or target batches over the distinct values; outside a target, `%(Name)` in an `ItemGroup` element applies to each item in turn.

## Item functions and transforms

A transform maps each item through a template: `@(Compile->'%(FullPath)')`, `@(Compile->'%(Filename).obj')`. A separator joins the list:
`@(Compile, ' ')`. Item functions use the same arrow:

| Function | Example | Note (verified where marked) |
|---|---|---|
| `Distinct()` | `@(X->Distinct())` | Case-insensitive; `a/one.cs` and `A/ONE.cs` collapse to one |
| `WithMetadataValue('M', 'v')` | `@(X->WithMetadataValue('Pack', 'true'))` | Case-insensitive value |
| `WithoutMetadataValue('M', 'v')` | | MSBuild 17.8 and later |
| `HasMetadata('M')` | `@(X->HasMetadata('Pack'))` | Items that carry the metadata |
| `Metadata('M')` | `@(X->Metadata('Pack'))` | Values; keeps the source metadata, so duplicates need `RemoveMetadata` |
| `Count()` | `@(X->Count())` | |
| `Reverse()` | `@(X->Reverse())` | Verified |
| `Exists()` | `@(X->Exists())` | Only items present on disk |
| `DirectoryName()`, `Combine('p')` | | Full directory; path appended |
| `AnyHaveMetadataValue('M', 'v')` | | `true` or `false` |
| `ClearMetadata()` | | Keeps only the identity |
| String methods | `@(X->Replace('a', 'b'))`, `@(X->get_Length())` | Applied to each identity |

Item functions and transforms work in an `ItemGroup` outside a target (evaluation) and inside targets. Chain them:
`@(X->WithMetadataValue('Extension', '.cs')->Distinct())` (verified).

## Conditions

A condition is a string on an element or attribute (`PropertyGroup`, `ItemGroup`, an item or property, `Import`, `Target`, a task).

| Form | Meaning |
|---|---|
| `'$(X)' == 'a'`, `!=` | String comparison, case-insensitive |
| `$(X) == true` | Boolean comparison; the quoted form `'$(X)' == 'true'` is preferred |
| `<`, `>`, `<=`, `>=` | Numeric when both sides parse as numbers |
| `And`, `Or`, `!`, parentheses | Boolean logic; `And` binds tighter than `Or`, and mixing them without parentheses raises warning MSB4130 (verified) |
| `Exists('path')` | File or folder exists; a relative path is relative to the project folder |
| `HasTrailingSlash('x')` | Ends with a path separator |
| `$(S.EndsWith('.Tests'))` | A boolean property function used bare |

```xml
<PropertyGroup Condition=" '$(ContinuousIntegrationBuild)' == 'true' And '$(Configuration)' != 'Debug' ">
	<TreatWarningsAsErrors>true</TreatWarningsAsErrors>
</PropertyGroup>
<ItemGroup Condition=" Exists('$(MSBuildProjectDirectory)/data') ">
	<None Include="data/**" CopyToOutputDirectory="PreserveNewest" />
</ItemGroup>
```

Style: pad the condition with one space inside the quotes (`Condition=" '$(X)' == 'true' "`); root default guards may use
`Condition=" '$(X)' == '' "`. Always quote both sides of a string comparison: an empty or space-containing value then still parses.

Verified: `'ABC' == 'abc'` is true; `'True' == 'true'` is true; `Exists('/tmp') And ...` works; `'10' > '9'` is true.

**Versions are not numbers.** `'1.10' > '1.9'` is **false** (both parse as decimals, 1.1 < 1.9). Compare versions with
`$([MSBuild]::VersionGreaterThanOrEquals('$(A)', '$(B)'))`, `VersionGreaterThan`, `VersionLessThan` (verified: `VersionGreaterThan('1.10', '1.9')` is true).

A condition on a property element sees only **earlier** properties; on an item element, every final property (see the first reference). A
condition on a `Target` runs when the target is about to execute; on a task, before each execution. `Choose`, `When` and `Otherwise` select
one branch at evaluation time and are rarely worth the nesting; separate conditioned groups read better.

## Reserved and well-known properties

| Property | Meaning |
|---|---|
| `MSBuildProjectName`, `MSBuildProjectFile`, `MSBuildProjectExtension` | Project name without extension, file name, extension |
| `MSBuildProjectDirectory`, `MSBuildProjectFullPath` | Project folder (no trailing slash) and full path |
| `MSBuildThisFile`, `MSBuildThisFileName`, `MSBuildThisFileDirectory`, `MSBuildThisFileFullPath` | The **file the expression is written in**; the directory ends with a slash |
| `MSBuildStartupDirectory` | Folder the build was started from |
| `MSBuildToolsPath`, `MSBuildExtensionsPath`, `MSBuildSDKsPath` | Installed MSBuild locations |
| `MSBuildProjectExtensionsPath` | `obj/` by default; defined after `Directory.Build.props` |
| `MSBuildRuntimeType`, `MSBuildNodeCount`, `MSBuildVersion` | Runtime facts |
| `Configuration`, `Platform` | Global when passed; defaults assigned late |

`MSBuildThisFileDirectory` is what hook registration uses (`$(MSBuildThisFileDirectory)build/X.props`), because the value is the folder of the
file that contains it, not of the project that imports it. Relative paths in `Include`, `Exists` and `Import` are relative to the **project** folder, not the imported file
(verified: `Exists('build/Project.props')` in a shared props file tests the importing project's `build/` folder), so build
cross-project paths from `$(MSBuildThisFileDirectory)` or a root property.

## Escaping

Characters with meaning in MSBuild escape as `%` plus hex: `;` is `%3B`, `*` is `%2A`, `?` is `%3F`, `%` is `%25`, `@` is `%40`,
`$` is `%24`, `'` is `%27`. A semicolon separates list entries, so a literal semicolon in an item needs `%3B`. In XML text, `&lt;`, `&gt;`,
`&amp;` and `&quot;` are separate and apply first.

Verified: `<Esc Include="a%3Bb%3Bc" />` is one item `a;b;c`, while `Include="a;b;c"` is three items.

## Build-performance notes

- Top-level properties, conditions and item globs are re-evaluated for every evaluation of every project. A shared `**/*` glob, an `Exists()` on a
  network path or a regex over a long list costs time once per project and per target framework.
- `Distinct()` and `Remove` on very large item lists are linear passes; filter early with `Condition` or a narrower `Include` pattern.
- Inside targets, an item transform over thousands of items is cheap compared with a task that touches the disk; the cost is in `Exists()` and
  file-system functions, so cache a result in a property when it is used more than once.
- A target that creates item lists for a generated file should declare `Inputs` and `Outputs` and write with `WriteOnlyWhenDifferent`, so unchanged
  output keeps its timestamp and later incremental checks stay valid (see [custom-targets-and-tasks.md](custom-targets-and-tasks.md)).

## Prefer and avoid

| Prefer | Avoid |
|---|---|
| Quoted, padded conditions with lowercase booleans | `$(X) == true` and unpadded `Condition="'$(X)'=='true'"` |
| `Substring` or anchored regex for a suffix | `TrimEnd('.Tests')` |
| `VersionGreaterThanOrEquals` for versions | `>=` on dotted versions |
| `$(MSBuildThisFileDirectory)` for paths to sibling files | Paths relative to the project inside shared files |
| `Update` and `Remove` to adjust inherited items | Copying an inherited item list into the project |
| `%3B` for a literal semicolon | Splitting a path on a semicolon by accident |

See also [pitfalls.md](pitfalls.md) and [deprecations.md](deprecations.md).

## Sources

- https://learn.microsoft.com/en-us/visualstudio/msbuild/msbuild-properties
- https://learn.microsoft.com/en-us/visualstudio/msbuild/property-functions
- https://learn.microsoft.com/en-us/visualstudio/msbuild/msbuild-items
- https://learn.microsoft.com/en-us/visualstudio/msbuild/item-functions
- https://learn.microsoft.com/en-us/visualstudio/msbuild/msbuild-conditions
- https://learn.microsoft.com/en-us/visualstudio/msbuild/msbuild-reserved-and-well-known-properties
- https://learn.microsoft.com/en-us/visualstudio/msbuild/msbuild-well-known-item-metadata
- https://learn.microsoft.com/en-us/visualstudio/msbuild/msbuild-special-characters
- https://learn.microsoft.com/en-us/visualstudio/msbuild/comparing-properties-and-items

Verified against .NET SDK 10.0.401 (MSBuild) on 2026-12-02.
