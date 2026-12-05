# Custom targets and tasks

Writing MSBuild targets: attributes and ordering rules, choosing a hook, incremental builds, built-in tasks, running tools, generating files, and verify targets that fail loudly.

Applies to: .NET SDK 8–10+ (MSBuild)

## Contents

- [When a target is the right tool](#when-a-target-is-the-right-tool)
- [Anatomy of a target](#anatomy-of-a-target)
- [Ordering rules](#ordering-rules)
- [Choosing a hook target](#choosing-a-hook-target)
- [Incremental targets](#incremental-targets)
- [Built-in tasks](#built-in-tasks)
- [Running tools with Exec](#running-tools-with-exec)
- [Passing data between targets](#passing-data-between-targets)
- [Generating files](#generating-files)
- [Verify targets that fail loudly](#verify-targets-that-fail-loudly)
- [Inline and compiled tasks](#inline-and-compiled-tasks)
- [Scoping a target](#scoping-a-target)
- [Build-performance notes](#build-performance-notes)
- [Prefer and avoid](#prefer-and-avoid)
- [Sources](#sources)

## When a target is the right tool

A property or item group (evaluation) cannot run a program, write a file or read the output of another step; a target (execution)
can. Use a target when the work needs a task: generating a file, checking a precondition, running `node`, adding items that depend on
build output. Use properties and items when a value is known at evaluation time (see
[properties-items-conditions.md](properties-items-conditions.md)); evaluation is cheaper and visible to `-getProperty`.

## Anatomy of a target

```xml
<Target Name="StampBuildInfo"
		BeforeTargets="CoreCompile"
		Inputs="$(MSBuildProjectFullPath);@(BuildInfoSource)"
		Outputs="$(IntermediateOutputPath)BuildInfo.g.cs"
		Condition=" '$(IsCrossTargetingBuild)' != 'true' ">
	<!-- tasks and item/property groups run here, in order -->
</Target>
```

| Attribute | Meaning |
|---|---|
| `Name` | Unique per project; a later definition with the same name **replaces** the earlier one (an SDK target redefined in a props or targets file loses its original body) |
| `BeforeTargets`, `AfterTargets` | Run this target around public targets you do not own; a list runs it around the first listed target that runs |
| `DependsOnTargets` | Targets that must finish first; use it when this target consumes their output |
| `Condition` | Skips the target; targets hooked around a skipped target still run |
| `Inputs`, `Outputs` | Incremental check: skip the body when every output is newer than every input |
| `Returns` | Items returned to callers of the `MSBuild` or `CallTarget` task |

Prefix private helper targets and properties with an underscore (`_StampBuildInfoCore`, `_BuildInfoPath`); a name without it reads as
public. Never hook a private SDK target (`_GetPackageFiles`, `_GetProjectReferenceVersions`) without a verify target; see
[Verify targets that fail loudly](#verify-targets-that-fail-loudly).

## Ordering rules

The order of `Target` elements in the file decides nothing. MSBuild runs a target in this order (documented rules):

1. The target's `Condition` is evaluated; a false condition skips it, but its hooks still fire.
2. Its `DependsOnTargets` run first.
3. Targets that list it in `BeforeTargets` run.
4. Its `Inputs` and `Outputs` are compared; the body runs only when an output is out of date.
5. Targets that list it in `AfterTargets` run.

Consequences that cause real bugs:

- **Two targets hooked to the same point have no guaranteed order.** Two targets with `BeforeTargets="CoreCompile"` may run in either
  order, and a target that must see the result of the other fails intermittently. Chain them with `DependsOnTargets` or fold them into
  one target.
- **`DependsOnTargets` runs before `BeforeTargets`.** A target hooked `BeforeTargets="GenerateNuspec"` runs after `GenerateNuspec`'s
  own dependencies (which include the private target that collects package files), so items it adds for packing arrive too late. Hook
  the collector instead (see [packaging-and-versioning.md](packaging-and-versioning.md)).
- **A hook runs only if its anchor runs.** `AfterTargets="Publish"` does nothing during `dotnet build`; `AfterTargets` on a target
  that already ran earlier in the build is not guaranteed to run.
- **`BeforeTargets="CoreCompile"` is too late for items the SDK gathered earlier.** Embedded resources are turned into manifest
  resource names well before `CoreCompile`; a target that adds `EmbeddedResource` items there can produce an assembly with zero
  resources and no warning. Use `BeforeTargets="BeforeBuild"`, the dedicated early extension point (it runs before the core build
  chain, so before the SDK reads `@(EmbeddedResource)`).
- A target runs **once per project instance** per build. A target in `Directory.Build.targets` also runs in the outer build of a
  multi-targeting project unless it is conditioned on the inner build (see [Scoping a target](#scoping-a-target)).

## Choosing a hook target

| Hook | Use for | Notes |
|---|---|---|
| `BeforeBuild` | Add `Compile`, `EmbeddedResource`, `None` items; run a SPA build; check tools | Empty extension target at the head of the build chain; reliable and early |
| `AfterBuild` | Post-build verification of outputs | Runs after `CoreBuild`; not run by `dotnet publish --no-build` |
| `BeforeCompile`, `AfterCompile` | Generate a source file in `obj/` and add it to `Compile` | `BeforeCompile` runs before `CoreCompile`; still after resource names are created |
| `BeforeResolveReferences` | Add `Reference` or `ProjectReference` items | Late for restore: package assets are already resolved |
| `CoreClean`, `BeforeClean`, `AfterClean` | Add generated files to the `Clean` item so `dotnet clean` removes them | `BeforeTargets="CoreClean"` is the usual choice |
| `ComputeFilesToPublish`, `BeforePublish`, `AfterPublish` | Add items to `ResolvedFileToPublish`; copy extra files into the publish folder | Set `CopyToPublishDirectory` and `RelativePath` metadata |
| `Restore` (anchor only) | Run before restore evaluates, for example to write a generated import | Keep it tiny; restore runs in its own evaluation |
| `PrepareForBuild` | Create output folders | Early in the build, before most inputs exist |
| `CollectPackageReferences` | Add `PackageReference` items from a computed list | Runs for restore and build |

`CoreCompile` as an anchor is the busiest hook point in a repository; avoid it for new targets unless the target needs the compiler
inputs and nothing else can be anchored earlier. Hooks for packing and dependency ranges are in
[packaging-and-versioning.md](packaging-and-versioning.md).

## Incremental targets

A target without `Inputs` and `Outputs` runs every build. Declare both; list every file that can change the result as an input.

```xml
<Target Name="GenerateVersionFile"
		BeforeTargets="BeforeBuild"
		Inputs="$(MSBuildProjectFullPath);$(MSBuildThisFileFullPath)"
		Outputs="$(IntermediateOutputPath)Version.g.txt">
	<WriteLinesToFile File="$(IntermediateOutputPath)Version.g.txt" Lines="$(PackageVersion)" Overwrite="true" WriteOnlyWhenDifferent="true" />
	<ItemGroup>
		<FileWrites Include="$(IntermediateOutputPath)Version.g.txt" />
	</ItemGroup>
</Target>
```

- **The project file is an input.** Properties and shared props files are not inputs of an incremental target (`$(MSBuildAllProjects)`
  lists the project file but no shared props file in an SDK build). Without `$(MSBuildProjectFullPath)` in `Inputs`, removing a `ProjectReference` leaves
  every other input older than the generated output, the target is skipped, and stale output stays in use.
- **`WriteOnlyWhenDifferent="true"`** keeps the file's timestamp when the content is unchanged, so nothing downstream looks out of date.
- **Files written under `obj/` belong in `FileWrites`** so incremental clean knows them, or in `Clean` items hooked to `CoreClean`, so
  `dotnet clean` deletes them.
- An up-to-date target is *skipped*, so items and properties it would create do not exist on that build. Put an `ItemGroup` that later
  targets need in a separate target without `Inputs`, or recompute it from the output file.
- Generated files that are read during **evaluation** (an `Import` of a file in `obj/`) are written during **execution**, so they lag
  one build behind; hooking the writer on `Restore` closes the gap for `dotnet build`
  ([usings-and-transitive-build-files.md](usings-and-transitive-build-files.md)).

## Built-in tasks

| Task | Use | Parameters worth knowing |
|---|---|---|
| `Message`, `Warning`, `Error` | Diagnostics; `Error` fails the build | `Importance`, `Code`, `Condition` on `Error` |
| `Exec` | Run a command | `Command`, `WorkingDirectory`, `IgnoreExitCode`, `ConsoleToMSBuild`, `Output ExitCode` |
| `WriteLinesToFile`, `ReadLinesFromFile` | Generate or read text files | `Overwrite`, `WriteOnlyWhenDifferent` |
| `XmlPeek`, `XmlPoke` | Query or edit XML such as a nuspec | `Query` (XPath), `Output TaskParameter="Result"` |
| `Copy` | Copy files | `SkipUnchangedFiles="true"` for incremental copies |
| `Touch`, `MakeDir`, `Delete`, `RemoveDir` | File system | `Touch` forces a project reload by changing the project's timestamp |
| `GetFileHash` | Hash inputs for a custom cache key | `Algorithm`, `Output TaskParameter="Items"` |
| `MSBuild` | Run targets in other projects | `Projects`, `Targets`, `Properties`, `SkipNonexistentTargets` |
| `CallTarget` | Run targets of this project in a fresh scope | Last resort; prefer `DependsOnTargets` |

Tasks inside a target read item metadata with batching (`%(Item.Identity)`) and transforms (`@(Item->'%(FullPath)')`); see
[properties-items-conditions.md](properties-items-conditions.md).

## Running tools with Exec

Check that a tool exists before a long step, and fail with an actionable message:

```xml
<Target Name="BuildSpa" BeforeTargets="BeforeBuild" Condition=" $(Configuration.StartsWith('Release')) And '$(BuildSpa)' != 'false' ">
	<Exec Command="node --version" ContinueOnError="true" StandardOutputImportance="low">
		<Output TaskParameter="ExitCode" PropertyName="_NodeExitCode" />
	</Exec>
	<Error Condition=" '$(_NodeExitCode)' != '0' "
			Text="Node.js is required to build the web client in app/. Install the current LTS, restart the shell, or pass -p:BuildSpa=false to skip the client." />
	<Exec WorkingDirectory="$(SpaRoot)" Command="npm ci" />
	<Exec WorkingDirectory="$(SpaRoot)" Command="npm run build" />
</Target>
```

- `Exec` fails the build on a non-zero exit code unless `IgnoreExitCode="true"`; `ContinueOnError="true"` logs a warning instead of an
  error, which `TreatWarningsAsErrors` turns back into a failure in CI. To capture the code without a warning, use
  `IgnoreExitCode="true"` with `Output TaskParameter="ExitCode"`.
- Provide a documented opt-out property (`BuildSpa=false`) so a developer without the tool can still build the .NET parts.
- Quote paths in `Command` with `&quot;`; use `$([MSBuild]::NormalizePath(...))` for paths that cross a shell boundary. An `Exec` runs
  through the platform shell, so a command written for `cmd` fails on Linux; call a tool that exists on every platform.
- `Exec` output goes to the log at normal importance; set `StandardOutputImportance="low"` for chatty tools.

## Passing data between targets

| Mechanism | Visible to | Use when |
|---|---|---|
| Property or item created in a target | Every target that runs **later** in the same project | Targets run in a known order (`DependsOnTargets`) |
| `Returns` on a target and `Output TaskParameter="TargetOutputs"` | The `MSBuild` or `CallTarget` task's caller | Collecting results from other projects |
| `DependsOnTargets` | The dependent target | Default choice |
| `CallTarget` | Nothing from the calling target: the called target runs in a **new scope** | Rare; item and property changes of the called target are not visible to the caller, so pass results through `TargetOutputs` |

Pass no `Properties` to a recursive `MSBuild` task unless you need them: an extra global property makes MSBuild create a second
instance of every referenced project (a second evaluation), and set `SkipNonexistentTargets="true"` so a referenced project that does
not define the target is skipped instead of failing. A runnable collector example is in
[../assets/templates/root/Directory.Build.targets.template](../assets/templates/root/Directory.Build.targets.template).

## Generating files

When item lines become the lines of a generated file, escape every character MSBuild treats specially. Verified on SDK 10.0.401:

| Character | In an XML attribute | In an item `Include` |
|---|---|---|
| `<` `>` `"` `&` | `&lt;` `&gt;` `&quot;` `&amp;` | same, written in the attribute |
| `;` | not special | **splits the item**: write `%3B` |
| `%`, `*`, `?`, `@`, `$`, `'` | not special | write `%25`, `%2A`, `%3F`, `%40`, `%24`, `%27` when literal |
| leading whitespace | kept | **trimmed**: `&#9;a` becomes `a`; `%09a` keeps the tab |

```xml
<ItemGroup>
	<_Lines Include="&lt;Project&gt;" />
	<!-- %3B keeps a semicolon inside one line; %09 keeps the indentation tab. -->
	<_Lines Include="%09&lt;Import Project=&quot;%(_Files.Identity)&quot; Condition=&quot;Exists('%(_Files.Identity)')&quot; /&gt;" />
	<_Lines Include="&lt;/Project&gt;" />
</ItemGroup>
<WriteLinesToFile File="$(IntermediateOutputPath)Generated.props" Lines="@(_Lines)" Overwrite="true" WriteOnlyWhenDifferent="true" />
```

`$([MSBuild]::Escape('a;b'))` escapes a property value for use inside an item; `Unescape` reverses it. `-getProperty` prints
values unescaped, so a `%3B` in a stored value shows as `;`.

## Verify targets that fail loudly

A hook on a private SDK target works until an SDK update renames the target; then the hook silently stops firing. Pair every such
hook with a target that re-reads the result and fails the build.

```xml
<!-- Hook: rewrite each sibling package dependency into a bounded range before the nuspec is generated. -->
<Target Name="BoundSiblingDependencyVersions" AfterTargets="_GetProjectReferenceVersions" BeforeTargets="GenerateNuspec" Condition=" '$(IsPackable)' == 'true' ">
	<!-- ... rewrite @(_ProjectReferencesWithVersions) ... -->
</Target>

<!-- Verify: read the generated nuspec and fail if the rewrite did not apply. -->
<Target Name="VerifySiblingDependencyVersions" AfterTargets="GenerateNuspec" Condition=" '$(IsPackable)' == 'true' ">
	<PropertyGroup>
		<_NuspecPath>$(NuspecOutputPath)$(PackageId).$(PackageVersion).nuspec</_NuspecPath>
	</PropertyGroup>
	<XmlPeek XmlInputPath="$(_NuspecPath)" Query="//*[local-name()='dependency' and starts-with(@id,'$(RootNamespacePrefix)')]/@version" Condition=" Exists('$(_NuspecPath)') ">
		<Output TaskParameter="Result" ItemName="_DependencyVersions" />
	</XmlPeek>
	<ItemGroup>
		<_Unbounded Include="%(_DependencyVersions.Identity)" Condition=" !$([MSBuild]::ValueOrDefault('%(_DependencyVersions.Identity)', '').Contains(',')) " />
	</ItemGroup>
	<Error Condition=" '@(_Unbounded)' != '' " Text="Dependency ranges were not applied in $(_NuspecPath): @(_Unbounded). The hook on the private target _GetProjectReferenceVersions may no longer fire; see the build file that defines it." />
</Target>
```

Rules for a verify target: read the **artifact** (the nuspec, the generated file, the assembly), not the intermediate state; run `AfterTargets`
of the step it checks; name the likely cause and the file to open in the `Error` text; give the error a `Code` when the
repository publishes a diagnostics catalogue. The full range rewrite is in [packaging-and-versioning.md](packaging-and-versioning.md).

## Inline and compiled tasks

When no built-in task fits, prefer a property function (`$([System.IO.File]::ReadAllText(...))` runs at evaluation) or an `Exec` of a
script. For logic that needs several statements, an inline task compiled by `RoslynCodeTaskFactory` avoids a separate assembly:

```xml
<UsingTask TaskName="CountLines" TaskFactory="RoslynCodeTaskFactory" AssemblyFile="$(MSBuildToolsPath)/Microsoft.Build.Tasks.Core.dll">
	<ParameterGroup>
		<Path ParameterType="System.String" Required="true" />
		<Count ParameterType="System.Int32" Output="true" />
	</ParameterGroup>
	<Task>
		<Code Type="Fragment" Language="cs"><![CDATA[Count = System.IO.File.ReadAllLines(Path).Length;]]></Code>
	</Task>
</UsingTask>
```

A compiled task assembly cannot be used in the build that produces it (MSBuild loads and locks it); keep it in a separate repository or
pre-built package and reference it with `UsingTask AssemblyFile`.

## Scoping a target

| Concern | Condition |
|---|---|
| Skip the outer build of a multi-targeting project (needs inner-build state) | `Condition=" '$(IsCrossTargetingBuild)' != 'true' "` |
| Skip IDE design-time builds | `'$(DesignTimeBuild)' != 'true'` |
| Packable projects only | `'$(IsPackable)' == 'true'` |
| One configuration family | `$(Configuration.StartsWith('Release'))` |
| One project or family | `'$(MSBuildProjectName)' == 'Name'` or a `UseXxx` flag set per folder |

Gate a target on the flag that opts a project in, not on a project name, so a new member of the family needs no change; use the project
name only for a single package (see [directory-build-layering.md](directory-build-layering.md)).

## Build-performance notes

- Every target without `Inputs` and `Outputs` runs on every build of every project it applies to; a repository-wide target in
  `Directory.Build.targets` multiplies that by the project count. Condition it, make it incremental, and keep the body to cheap tasks.
- Do not `Exec` a heavy tool (a package manager, a code generator) unconditionally. Gate it on configuration and an opt-out property, or
  on an input hash, as in the SPA example.
- `Message` with `Importance="high"` costs nothing but clutters logs; keep diagnostic messages at `low`.
- A target that writes a file should use `WriteOnlyWhenDifferent`; a rewritten file with a new timestamp invalidates every downstream
  incremental target.
- Hooking `Restore` runs the target during restore evaluation too; keep such targets free of build-output assumptions.
- Measure with a binary log: the target performance summary lists the slowest targets per project
  ([diagnostics-and-troubleshooting.md](diagnostics-and-troubleshooting.md)).

## Prefer and avoid

| Prefer | Avoid |
|---|---|
| `BeforeTargets` or `AfterTargets` on a documented public target | Redefining an SDK target (the later definition replaces it) |
| `DependsOnTargets` when this target consumes another's output | Relying on the order of two targets hooked to the same point |
| `Inputs` and `Outputs`, with the project file as an input | A target that runs on every build for no reason |
| `WriteOnlyWhenDifferent` for generated files | Timestamps that change on every build |
| A verify target next to every hook on a private target | A silent hook on `_`-prefixed SDK internals |
| `Exec` with a tool check, an actionable `Error` and an opt-out property | `ContinueOnError="true"` that hides a failed step |
| `%3B` and `%09` in generated item lines | Raw `;` in a generated line, `&#9;` for leading indentation |
| Properties read in conditions that exist at that phase | Conditions on a property a later import sets (see [evaluation-and-import-order.md](evaluation-and-import-order.md)) |

Related failures: [pitfalls.md](pitfalls.md).

## Sources

- https://learn.microsoft.com/en-us/visualstudio/msbuild/msbuild-targets
- https://learn.microsoft.com/en-us/visualstudio/msbuild/target-build-order
- https://learn.microsoft.com/en-us/visualstudio/msbuild/incremental-builds
- https://learn.microsoft.com/en-us/visualstudio/msbuild/calltarget-task
- https://learn.microsoft.com/en-us/visualstudio/msbuild/msbuild-task
- https://learn.microsoft.com/en-us/visualstudio/msbuild/exec-task
- https://learn.microsoft.com/en-us/visualstudio/msbuild/writelinestofile-task
- https://learn.microsoft.com/en-us/visualstudio/msbuild/xmlpeek-task
- https://learn.microsoft.com/en-us/visualstudio/msbuild/error-task
- https://learn.microsoft.com/en-us/visualstudio/msbuild/msbuild-special-characters
- https://learn.microsoft.com/en-us/visualstudio/msbuild/msbuild-inline-tasks
- https://learn.microsoft.com/en-us/visualstudio/msbuild/how-to-extend-the-visual-studio-build-process

Verified against .NET SDK 10.0.401 (MSBuild) on 2026-12-02.
