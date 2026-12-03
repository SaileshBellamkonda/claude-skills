# Diagnostics and troubleshooting

Reading evaluated values without building, preprocessing, binary logs, verbosity, the inspection script, and a catalog of common NuGet, MSBuild, compiler and SDK errors.

Applies to: .NET SDK 8–10+ (MSBuild)

## Contents

- [Start with evaluation, not a build](#start-with-evaluation-not-a-build)
- [msbuild-inspect.cs](#msbuild-inspectcs)
- [Preprocessing](#preprocessing)
- [Binary logs](#binary-logs)
- [Verbosity and file logs](#verbosity-and-file-logs)
- [Symptom to first step](#symptom-to-first-step)
- [Error catalog](#error-catalog)
- [Build-performance notes](#build-performance-notes)
- [Prefer and avoid](#prefer-and-avoid)
- [Sources](#sources)

## Start with evaluation, not a build

`dotnet msbuild` evaluates a project and prints values **without executing a build** when you use the `-get*` switches. These need no build
gate; anything that executes targets does.

| Switch | Prints | Runs targets? |
|---|---|---|
| `-getProperty:A,B` | Final values of properties after evaluation (a bare value for one property, JSON for several) | No |
| `-getItem:Compile` | Items of that type with all metadata, including the well-known ones (`FullPath`, `DefiningProjectFullPath`) | No |
| `-getTargetResult:Name` | The return value of a target | **Yes**: send it through the build gate |
| `-getResultOutputFile:file` | Redirects the `-get*` output into a file | n/a |
| `-targets` (`-ts`) | The list of available targets | No |
| `-preprocess` (`-pp`) | The project with every import inlined | No |
| `-profileEvaluation:file` | Where evaluation time goes (a `.md` extension writes markdown) | No |
| `-check` | Runs BuildCheck rules during a build | Yes |

```text
dotnet msbuild src/storage/MyProduct.Storage.csproj -getProperty:RootNamespace,AssemblyName,IsPackable,IsAotCompatible
dotnet msbuild src/storage/MyProduct.Storage.csproj -getItem:PackageReference
dotnet msbuild src/storage/MyProduct.Storage.csproj -p:Configuration=Release -getProperty:Optimize,DefineConstants
```

Verified on SDK 10.0.401: values print **unescaped** (a stored `%3B` shows as `;`), global properties given with `-p:` take part in
evaluation, and item metadata includes `DefiningProjectFullPath`, which names the file that declared the item. Values depend on the
configuration, the target framework and any `-p:` property, so pass the same ones the build uses; for a multi-targeting project add
`-p:TargetFramework=<tfm>` to see an inner build.

## msbuild-inspect.cs

`scripts/msbuild-inspect.cs` wraps these queries for the two questions that come up most: **where does this value come from** and **what is imported**. It
evaluates only (`dotnet msbuild` with `-getProperty`, `-getItem` or `-pp`); it never builds, so it needs no gate. It uses the SDK that the working directory's
`global.json` selects, like any `dotnet msbuild` call.

```text
dotnet run --file <skill-dir>/scripts/msbuild-inspect.cs -- <csproj> imports
dotnet run --file <skill-dir>/scripts/msbuild-inspect.cs -- <csproj> origin <Property>
dotnet run --file <skill-dir>/scripts/msbuild-inspect.cs -- <csproj> props RootNamespace,AssemblyName,IsPackable
dotnet run --file <skill-dir>/scripts/msbuild-inspect.cs -- <csproj> items Using
```

| Command | Answers |
|---|---|
| `imports` | The ordered import chain of the project, one file per line, indented by import depth: which `Directory.Build.props`, hook files and SDK props and targets load, in order. Paths below the working directory print relative to it |
| `origin <Property>` | Every `<Property>` assignment in evaluation order, each as `file:line`, its `Condition` (the property group's and the element's, joined by `AND`) and its value, then `Final value: <Property> = ...`. A later unconditional assignment overrides an earlier one; a guarded one (`== ''`) applies only while the property is still empty. The line is found in the source file (`?` when it cannot be) |
| `props A,B` | One `Name = value` line per property (an unset property prints an empty value) |
| `items T` | One line per item of type `T`: its `Identity`, the number of custom metadata (the well-known ones are not counted) and the file that defined it |

Typical use: a project gets the wrong `RootNamespace`. `origin RootNamespace` and `origin MSBuildProjectNameForNamespace` show the assignment
chain; if the csproj body is listed **after** the derivation file, the value arrived too late
([evaluation-and-import-order.md](evaluation-and-import-order.md)). Move it to the folder's `Directory.Build.props` and confirm with `props`.

## Preprocessing

`dotnet msbuild <proj> -pp:out.xml` writes one file with every import inlined. Each imported file's content is preceded by a comment
block (a line of `=` characters, the `<Import ...>` element that pulled it in, the file's path, a line of `=` characters) and followed by
a closing block with `</Import>`, so nesting can be traced.

```text
dotnet msbuild src/storage/MyProduct.Storage.csproj -pp:artifacts/pp.xml
```

Search the output for the property name: the **last** assignment whose condition holds wins, and the comment block above it names the file.
Add `-p:Configuration=Release` or a framework to see the conditions the build would take. The output can be large (tens of thousands of
lines for an SDK project); search it, do not read it. Write it to a scratch or artifacts folder, never into the source tree.

## Binary logs

A binary log records the whole build: evaluation, imports, properties, items, targets, tasks, messages and timings. Create one with `-bl`
on any build, through the gate:

```text
dotnet run --file <skill-dir>/scripts/dotnet-gate.cs -- run -- dotnet build <solution> -c Release -bl:artifacts/build.binlog
```

Open it with the MSBuild Structured Log Viewer (https://msbuildlog.com/) and use:

- **Search** for a property (`$RootNamespace`), an item type, a target name or a file name; results jump to the assignment or the task.
- The **Properties and items** view of an evaluation and the **Imports** tree to see which file set what and why a condition was false.
- **Target and task performance** summaries for the slowest targets, and per-project time for an overview of the critical path.
- The log for each task: its parameters, outputs and messages, including the `Exec` command line and its output.

Binary logs embed project files and import contents, so treat them like source: do not attach one to a public issue without checking for
paths, secrets in properties or credentials in feed URLs. `-bl:out.binlog;ProjectImports=None` omits embedded project files when a smaller log is wanted.
Add `-nodeReuse:false` only when a stale build node is suspected (node reuse and the gate: [build-gate.md](build-gate.md)).

## Verbosity and file logs

| Setting | Use |
|---|---|
| `-v:q`, `-v:m` (default), `-v:n` | Console verbosity; `m` shows warnings and errors with a short summary |
| `-v:diag` | Everything, including property and item evaluation messages; very large, prefer a binary log |
| `-clp:ErrorsOnly`, `-clp:Summary`, `-clp:PerformanceSummary` | Console logger parameters: only errors, an error and warning summary, a target and task timing summary |
| `-fl -flp:logfile=artifacts/build.log;verbosity=diagnostic` | A diagnostic **file** log while the console stays quiet |
| `-tl:off` | Turns the terminal logger off so plain text appears in CI logs and in captured output |
| `-warnaserror`, `-warnnotaserror:CODE` | Treat warnings as errors for a run, or exempt one code |

`-v:diag` on the whole solution is rarely the right first step; narrow to one project and one configuration, or take a binary log.

## Symptom to first step

| Symptom | First step |
|---|---|
| A property has an unexpected value | `msbuild-inspect.cs <csproj> origin <Property>`, then `-pp` |
| A setting in the csproj has no effect | The consumer read it before the project body: see [evaluation-and-import-order.md](evaluation-and-import-order.md) |
| An import or hook file seems ignored | `imports`; check the hook list property and that the path exists (case-sensitive on Linux and macOS) |
| A target does not run | `-targets`; check its `Condition`, the anchor target (a hook on a target that does not run never fires) and `Inputs` and `Outputs` up-to-date skipping |
| A file is missing from a package | Pack, then `unzip -l` the `.nupkg`; see [packaging-and-versioning.md](packaging-and-versioning.md) |
| Which package pulls in a vulnerable or old dependency | `dotnet nuget why <proj> <Package>` after a restore |
| A restore result looks stale | Delete the project's `obj/` folder; `dotnet nuget locals all --list` shows the caches (clearing them forces re-download) |
| A solution builds fewer projects than expected | `dotnet sln <file> list` and `lint-build-files.cs`; see [solutions-slnx-slnf.md](solutions-slnx-slnf.md) |
| A build is slow | A binary log (target and task performance), then `-profileEvaluation` for evaluation cost |
| Build output differs between machines | [signing-and-reproducibility.md](signing-and-reproducibility.md) |

## Error catalog

Messages below were checked against the SDK 10.0.401 resources and the official error lists.

### NuGet

| Id | Message (short) | Cause and fix |
|---|---|---|
| NU1605 | Detected package downgrade: X from A to B. Reference the package directly from the project to select a different version | A direct reference is lower than a transitive requirement. Raise the version to at least A, or add a direct reference |
| NU1109 | Detected package downgrade: X from A to **centrally defined** B | Same, with central package management: raise the `PackageVersion` entry; move a whole package family in one edit |
| NU1608 | Detected package version outside of dependency constraint | A pinned version does not satisfy a dependency's range; align the family or relax the pin |
| NU1604 | Project dependency does not contain an inclusive lower bound | A `ProjectReference` or a package dependency without a lower bound; give the dependency a version floor |
| NU1008 | A project that uses central package management defines the version on the `PackageReference` | Remove `Version` from the reference, put it in `Directory.Packages.props` (use `VersionOverride` for a one-off) |
| NU1010 | `PackageReference` items have no corresponding `PackageVersion` | Add the missing `PackageVersion` item |
| NU1009 | A `PackageVersion` for a package the SDK adds implicitly (a runtime or compiler pack) | Remove it; override the pack version through the SDK's pack metadata ([publish-aot-trimming.md](publish-aot-trimming.md)) |
| NU1507 | Several package sources are configured and central package management is on, with no package source mapping | Add a `packageSourceMapping` section or reduce to one source ([nuget-configuration.md](nuget-configuration.md)) |
| NU1101, NU1102 | Unable to find package, or the version, in the configured sources | A wrong id or version, a missing source, or authentication; check `dotnet nuget list source` |
| NU1301 | Unable to load the service index of a source | Network or credentials; see [nuget-configuration.md](nuget-configuration.md) |
| NU1901 to NU1904 | Known vulnerability (low, moderate, high, critical) in a direct or transitive package | Update, or pin the transitive package forward in `Directory.Packages.props` ([common-build-settings.md](common-build-settings.md)) |
| NU5104 | A stable release of a package should not have a prerelease dependency | A bounded range `[x, N.0.0-0)` has a prerelease upper bound; expected for sibling ranges, suppress with a comment ([packaging-and-versioning.md](packaging-and-versioning.md)) |

### MSBuild

| Id | Message (short) | Cause and fix |
|---|---|---|
| MSB4019 | The imported project was not found | A wrong path, a case mismatch on Linux or macOS, or a generated file deleted by a clean. Guard generated imports with `Exists()`; confirm with `imports` |
| MSB4130 | The condition may have been evaluated incorrectly in an earlier version of MSBuild | `And` and `Or` in one condition without parentheses. Add parentheses: `( A And B ) Or C` (verified) |
| MSB4099 | A reference to an item list is not allowed in this condition | An `@(Item)` in a `PropertyGroup` or property condition. Item lists are legal in item and target conditions only (verified) |
| MSB4092, MSB4113, MSB4184 | An unexpected token, a condition that is not boolean, or mismatched quotes or parentheses | Fix the condition syntax; quote both sides and pad with spaces |
| MSB4057 | The target does not exist in the project | A misspelled target, or a hook on a target name that no longer exists after an SDK update |
| MSB4036 | The task was not found | A `UsingTask` missing, or the task assembly path is wrong |
| MSB4018 | The task failed unexpectedly | A bug or bad input in a task; the stack trace in the log names it (take a binary log) |
| MSB4025 | The project file could not be loaded | Invalid XML. A frequent cause: `--` inside an XML comment (a command-line flag written in a comment); the message names the line and position (verified) |
| MSB4126 | The specified solution configuration is invalid | A `Configuration` and `Platform` pair the solution does not declare ([solutions-slnx-slnf.md](solutions-slnx-slnf.md)) |
| MSB1009, MSB1011 | Project file does not exist, or a folder holds more than one project or solution | Pass the file explicitly |
| MSB3202 | The project file was not found | A solution or project reference to a file that moved |

### Compiler

| Id | Cause and fix |
|---|---|
| CS0579 | Duplicate attribute: a parent project swept up a nested project's generated assembly info; exclude the nested folder ([directory-build-layering.md](directory-build-layering.md)) |
| CS0234, CS0246 | A namespace or type is missing: a `Using` item names an assembly that is not referenced (an exported `Project.props` of a removed reference, or a transitive import) |
| CS0104 | A name clash between two imported namespaces |
| CS1591 | Missing XML comment when `GenerateDocumentationFile` is on |

### .NET SDK

| Id | Message (short) | Fix |
|---|---|---|
| NETSDK1004, NETSDK1005, NETSDK1047 | Assets file not found, or without a target for the framework or runtime | Restore; add the framework or `RuntimeIdentifiers` to the project; restore and build with the same properties |
| NETSDK1013 | The `TargetFramework` value was not recognized | A misspelled moniker |
| NETSDK1022 | Duplicate items were included | A default glob plus an explicit include; remove the explicit item |
| NETSDK1045 | The current SDK does not support targeting that framework | Install a newer SDK or lower the framework; check `global.json` ([common-build-settings.md](common-build-settings.md)) |
| NETSDK1100 | Building a Windows-targeting project on another OS | Set `EnableWindowsTargeting` `true` |
| NETSDK1138 | The target framework is out of support | Move to a supported framework ([deprecations.md](deprecations.md)) |
| NETSDK1141 | Unable to resolve the SDK version in `global.json` | Install that SDK or fix `rollForward` |
| NETSDK1152 | Several publish files share one relative path | Remove the duplicate `Content` or `None` item |
| NETSDK1194, NETSDK1134 | `--output` or a runtime identifier with a solution | Publish or build per project |
| NETSDK1199 | `ArtifactsPath` set in a project file | Set it in a `Directory.Build.props` or on the command line |
| NETSDK1210, NETSDK1212 | `IsAotCompatible` or `IsTrimmable` on a framework without analyzers | Multi-target to `net8.0` or later and condition the property |

More: the SDK error list and the NuGet error list in [Sources](#sources).

## Build-performance notes

- `-get*` and `-pp` evaluate once and do not build; prefer them to a build for any question about values.
- A binary log costs a few percent of build time and a few megabytes to hundreds of megabytes of disk; take one when diagnosing, not by default.
- `-v:diag` to the console is slow because the console is slow; write it to a file or take a binary log.
- `-profileEvaluation` finds expensive globs and property functions; typical findings are a missing `DefaultItemExcludes` for a large nested
  tree and a property function that reads a file for every project.
- `-check` (BuildCheck) adds analysis time; use it on demand, not in the inner loop.

## Prefer and avoid

| Prefer | Avoid |
|---|---|
| `-getProperty` and `msbuild-inspect.cs` for values | A full build to read a property |
| A binary log plus the viewer for build questions | Scrolling a `-v:diag` console log |
| `-pp` to find the winning assignment | Guessing the import order from memory |
| Parenthesized `And`/`Or` conditions | Mixed `And` and `Or` without parentheses (MSB4130) |
| `Exists()` on generated imports | An import of a file a clean can delete (MSB4019) |
| Sharing a binary log only after checking its contents | Attaching a log with credentials or paths to a public issue |

Related failures: [pitfalls.md](pitfalls.md).

## Sources

- https://learn.microsoft.com/en-us/visualstudio/msbuild/msbuild-command-line-reference
- https://learn.microsoft.com/en-us/visualstudio/msbuild/obtaining-build-logs-with-msbuild
- https://learn.microsoft.com/en-us/visualstudio/msbuild/msbuild-conditions
- https://learn.microsoft.com/en-us/nuget/reference/errors-and-warnings
- https://learn.microsoft.com/en-us/dotnet/core/tools/sdk-errors/
- https://learn.microsoft.com/en-us/dotnet/core/tools/dotnet-nuget-why
- https://msbuildlog.com/

Verified against .NET SDK 10.0.401 (MSBuild) on 2026-12-02.
