# Build-file style guide

Formatting, header comments, labels, group order, WHY comments, and naming of properties, items and targets for csproj, props, targets and solution files.

Applies to: .NET SDK 8–10+ (MSBuild)

## Contents

- [Principle](#principle)
- [Formatting](#formatting)
- [Header comment](#header-comment)
- [Conditions and values](#conditions-and-values)
- [Labels](#labels)
- [Group order](#group-order)
- [Items and metadata](#items-and-metadata)
- [WHY comments](#why-comments)
- [Naming](#naming)
- [Targets](#targets)
- [Paths](#paths)
- [Solution and filter files](#solution-and-filter-files)
- [Checking style](#checking-style)
- [Build-performance notes](#build-performance-notes)
- [Prefer and avoid](#prefer-and-avoid)
- [Sources](#sources)

## Principle

A build file is read far more often than it is written, and by people who are debugging a failure. Make each file answer three questions at a
glance: what is this file for, why is this setting here, and what breaks if it moves. **Match the siblings first**: the repository's existing
style overrides this guide wherever they differ (see the rule in the skill's `SKILL.md`).

## Formatting

Configure the editor once, in `.editorconfig`, so every tool agrees:

```ini
[*.{csproj,sln,props,targets}]
charset = utf-8
indent_style = tab
indent_size = 4
tab_width = 4
trim_trailing_whitespace = true
end_of_line = crlf
insert_final_newline = true
```

| Rule | Detail |
|---|---|
| Encoding | UTF-8 without a byte-order mark (the XML declaration says `utf-8`) |
| Indentation | Tabs, width 4, in `.csproj`, `.props` and `.targets`; the line endings follow `.editorconfig` (CRLF in this configuration; the skill's templates are LF, convert on copy) |
| XML declaration | First line: `<?xml version="1.0" encoding="utf-8"?>`, on every file including nested props |
| Root | `<Project>` without an `xmlns` attribute, or `<Project Sdk="...">` for a project |
| Whitespace | No trailing whitespace; a final newline; one blank line between groups; no blank line inside a group |
| Line length | About 130 characters for comments and conditions; attributes of a long element go one per line |
| Self-closing | `<Using Include="X" />`, with a space before `/>` |
| Solution files | `.slnx` and `.slnf` are written by tools with two-space indentation; do not fight the tool, and leave them out of the tab rule |

## Header comment

Every shared file (`Directory.Build.*`, hook files in `build/`, `Directory.Packages.props`, folder props) starts with a comment after the XML
declaration:

```xml
<?xml version="1.0" encoding="utf-8"?>
<!--
	src/Directory.Build.props
	Folder-level overrides for every project below this folder.

	Purpose:
	- What this file sets and for whom.
	- What it deliberately does not set.

	Import Logic:
	- When MSBuild imports it, what it imports (parent first or last), and what runs before and after it.
	- Any ordering trap a reader needs (for example: the csproj body is evaluated after this file).

	For more information, see:
	https://learn.microsoft.com/en-us/visualstudio/msbuild/customize-your-build
-->
<Project>
```

- First line: the path or file name. Then one sentence. Then `Purpose:` and `Import Logic:` bullets. The link line is optional.
- Tab-indented inside the comment, so the comment lines up with the code below.
- **An XML comment cannot contain two consecutive hyphens, and cannot end with one.** MSBuild stops with MSB4025 ("An XML comment cannot contain
  '--'", verified). A command-line flag such as `--no-build` or a `-->` typed inside a comment breaks the file: describe the flag in words
  (the no-build switch) or put it in a doc.
- A project file (csproj) needs a header only when it is not obvious from the name: one short paragraph under the name of the project.
- A `Project.props` template-style exports file needs a header only when its list is deliberately partial (say what is left out and why).

## Conditions and values

- **Pad conditions** and quote both sides: `Condition=" '$(X)' == 'true' "`. Padding makes the expression stand out; quoting avoids empty-value
  syntax errors (MSB4092, MSB4113).
- **Booleans are lowercase**: `true` and `false`. Compare with `== 'true'` for flags and `!= 'true'` for opt-outs that default to on.
- **Parenthesize** any condition that mixes `And` and `Or`: `( A And B ) Or C`. Unparenthesized mixing warns with MSB4130.
- Use property functions for string tests (`$(MSBuildProjectName.EndsWith('.Tests'))`), not `Contains` for suffix or whole-segment rules.
- **Guards belong in the root file**: `Condition=" '$(X)' == '' "` sets a default that a command line or an earlier import can override. A nested file
  imports its parent and then assigns **unconditionally**; a guard there would never fire ([directory-build-layering.md](directory-build-layering.md)).
- Use `Condition` on the group when every item shares it; put it on the item when only that item differs.
- Prefer conditions on groups to `Choose` and `When`, which add nesting and no fall-through.
- Append, never overwrite, list properties: `<NoWarn>$(NoWarn);NU5104</NoWarn>`, `<DefineConstants>$(DefineConstants);FLAG</DefineConstants>`.

## Labels

Put a `Label` on every `PropertyGroup` and `ItemGroup` in a shared file, and on the groups of a csproj that have a vocabulary.

| Kind | Labels used in this skill |
|---|---|
| Property groups | Sentence case: `Naming`, `Version`, `Language and analysis`, `CI`, `Metadata`, `SDK hooks`, `Target frameworks`, `Packability`, `Release packaging`, `Package metadata`, `NuGet audit` |
| Using groups | `System Usings`, `Package Usings`, `Project Usings` (in this order) |
| Package groups | `Runtime Dependencies`, `Dev Dependencies`, `Test Dependencies`, `Transitive`, `Per-project versions` |
| Flag groups | The flag name: `UseOptions`, `UseLogging` |

A label is documentation for the reader and a handle for tools (a script can find a group by label); keep each unique within a file where practical.
Pick one casing convention per repository and keep it. An empty labelled group (`Label="System Usings"` with no items) is a reserved slot and
is fine; remove one that will never be used.

## Group order

**csproj**, top to bottom:

1. `PropertyGroup`: `Description`, reasoned opt-outs (`IsAotCompatible` `false`), project-specific properties, `AdditionalTargetFrameworks`.
2. `ItemGroup` of `PackageReference` and `FrameworkReference`, sorted by name, with no `Version`.
3. `ItemGroup` of `ProjectReference`, sorted by path.
4. `ItemGroup` of `InternalsVisibleTo`.
5. Other items: `Content`, `None`, `EmbeddedResource`, `AdditionalFiles`, `Compile Remove` for nested projects, `AssemblyAttribute`.
6. `System Usings`, `Package Usings`, `Project Usings`.
7. `Target` elements, last.

**Root `Directory.Build.props`**: `Naming`, `Version`, `Language and analysis`, `CI`, generator settings, `Metadata`, then `SDK hooks`
last (hook lists are appends). **`Directory.Packages.props`**: central management switches, `NuGet_<Family>_Version` properties, then
item groups by purpose (`Runtime`, `Dev`, `Test`, `Transitive`), each sorted by package id.

## Items and metadata

- Order attributes: `Include`, `Update` or `Remove` first, then `Condition`, then metadata attributes.
- Metadata as **attributes** when there are one or two short values (`PrivateAssets="all"`); as **child elements** when there are several or a value is long.
- Group related items together and sort them; a reader scans for a package or project by name.
- `Remove` and `Update` act only on items declared **earlier** in evaluation order; place them in a file that loads after the declaration
  ([usings-and-transitive-build-files.md](usings-and-transitive-build-files.md)).
- `NoWarn` entries are added with the code and the reason in a comment on the line above.

## WHY comments

A comment states **why**, not what; the element already says what. Place it on its own line directly above the element, indented the same.

```xml
<!-- WHY false: Razor Components hosting is not trimming or Native AOT safe (IL2026, IL3050). -->
<IsAotCompatible>false</IsAotCompatible>
```

- Name the error code, advisory or tool behavior that forced the setting (CS0579, NU1009, MSB4019, IL2026, `GHSA-...`). A code is searchable and
  tells the next reader when the setting can go.
- Every **opt-out** (`IsAotCompatible` `false`, `EnablePackageValidation` `false`, `NoWarn`, `SuppressDependenciesWhenPacking`) has a reason comment; an
  opt-out without one is a review finding.
- Every workaround for an SDK, NuGet or tool bug names the symptom and the way it was found, so it can be re-tested after an update.
- Do not leave commented-out code. A deliberately **disabled alternative** gets a heading comment that says when to enable it.
- No references to documents or places that are not committed with the repository.
- Comments are free at build time; long ones are fine when the reason is subtle, short ones are better when it is not.

## Naming

| Kind | Convention | Examples |
|---|---|---|
| Opt-in flag | `UseXxx`, lowercase boolean, set per project or folder | `UseOptions`, `UseLogging` |
| Opt-out | `DisableXxx`, default off | `DisableAutoUsings`, `DisableDefaultTargetFrameworks` |
| Capability switch | `EnableXxx`, `EmbedsXxx`, `IncludeXxx` | `EnablePackageValidation`, `EmbedsSharedAssets` |
| Private property, item or target | Leading underscore | `_Frameworks`, `_PackageFilesCandidate`, `_StampBuildInfoCore` |
| Naming inputs | `...Prefix` and `...Suffix` | `RootNamespacePrefix`, `AssemblyNameSuffix` |
| Version family | `NuGet_<Family>_Version` in `Directory.Packages.props` | `NuGet_Microsoft_Extensions_Version` |
| Computed path | Ends in `Dir`, `Directory`, `Path` or `File` | `_AppProjectDir`, `RepoRoot` |

Rules: one concept per property; never invert a boolean's meaning between two properties; give a flag the same name in every file that reads it;
do not reuse an SDK property name for a different meaning; prefer the SDK's own property when one exists. Item types and metadata are PascalCase.

## Targets

```xml
<Target Name="BuildAndEmbedClient"
		BeforeTargets="BeforeBuild"
		Inputs="$(MSBuildProjectFullPath);@(ClientSource)"
		Outputs="$(IntermediateOutputPath)client.stamp"
		Condition=" $(Configuration.StartsWith('Release')) And '$(BuildClient)' != 'false' ">
	<!-- tasks -->
</Target>
```

- `Name` in PascalCase, starting with a verb. One attribute per line when there are more than two.
- Order of attributes: `Name`, hooks (`BeforeTargets`, `AfterTargets`, `DependsOnTargets`), `Inputs`, `Outputs`, `Condition`.
- A comment above the target gives the hook choice and the ordering reason; see [custom-targets-and-tasks.md](custom-targets-and-tasks.md).
- Targets go last in a csproj and in a targets file, after the item groups they use.

## Paths

- Use `$(MSBuildThisFileDirectory)` for paths relative to the file that contains them, `$(MSBuildProjectDirectory)` for the project, and a root property
  (`$(RepoRoot)`) for repository-wide files. Never an absolute or machine-specific path.
- New files use forward slashes; the SDK and property functions accept them on every operating system. When the siblings use backslashes
  (`..\Other\Other.csproj` in a `ProjectReference`), match them: both resolve, and a consistent file is easier to scan.
- Use `$([MSBuild]::NormalizeDirectory(...))` to build absolute paths that cross a shell or baked-metadata boundary
  ([test-projects.md](test-projects.md)).
- Paths in `.slnx` and `.slnf` are forward slashes ([solutions-slnx-slnf.md](solutions-slnx-slnf.md)).

## Solution and filter files

`.slnx`: two-space indentation as the CLI writes it, `Folder` names with leading and trailing `/`, `/_/` for shared files, no hand-edited
ordering that `dotnet sln` would rewrite. `.slnf`: JSON with two-space indentation, forward slashes, one project per line, sorted as in the solution.

## Checking style

`scripts/lint-build-files.cs` checks a subset of these rules and the solution sync, without building, and prints `file:line rule message`:

```text
dotnet run --file <skill-dir>/scripts/lint-build-files.cs -- <repo-root>
```

The rest (header content, WHY comments, group order) is a review item. `dotnet format` applies `.editorconfig` whitespace rules to build files in
repositories that enable it; check the diff, since it can reformat the XML declaration and indentation.

## Build-performance notes

- Comments, labels and blank lines cost nothing at build time; items, conditions and property functions do. A long header is free; a
  property function that reads a file on every evaluation is not.
- Put a `Condition` on a **group** rather than repeating it on each item: the group is evaluated once.
- A condition that calls `Exists()` touches the file system on every evaluation; keep such conditions in files that few projects import, or
  guard them with a cheaper property test first.
- Sorting and grouping make large item lists faster to review but do not change build speed.

## Prefer and avoid

| Prefer | Avoid |
|---|---|
| Tabs, width 4, UTF-8, final newline, `.editorconfig` | Mixed indentation and trailing whitespace |
| `Condition=" '$(X)' == 'true' "`, lowercase booleans | `Condition="$(X)==True"` |
| A header with Purpose and Import Logic on every shared file | An undocumented `Directory.Build.props` |
| A `Label` on every shared group | Unlabelled groups in shared files |
| WHY comments naming the code | Comments that restate the element |
| One reason comment per opt-out | A silent `false` or `NoWarn` |
| `UseXxx` and `DisableXxx` flags | Project-name conditions for what a flag could say |
| Groups in the documented order | Targets in the middle of item groups |
| Matching the sibling's style | Reformatting a whole file in a functional change |

Related: [pitfalls.md](pitfalls.md) for the failures these rules prevent, and [decision-guides.md](decision-guides.md) for where a setting lives.

## Sources

- https://learn.microsoft.com/en-us/visualstudio/msbuild/msbuild-conditions
- https://learn.microsoft.com/en-us/visualstudio/msbuild/msbuild-project-file-schema-reference
- https://learn.microsoft.com/en-us/visualstudio/msbuild/customize-your-build
- https://learn.microsoft.com/en-us/dotnet/core/project-sdk/msbuild-props
- https://learn.microsoft.com/en-us/dotnet/fundamentals/code-analysis/code-style-rule-options
- https://editorconfig.org/

Verified against .NET SDK 10.0.401 (MSBuild) on 2026-12-02.
