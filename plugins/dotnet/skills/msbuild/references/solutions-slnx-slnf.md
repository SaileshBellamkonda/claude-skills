# Solutions: .slnx and .slnf

The `.slnx` XML solution format, the `dotnet sln` commands, `.slnf` solution filters, `Directory.Solution.*` files, and keeping solutions in sync with the disk.

Applies to: .NET SDK 8–10+ (MSBuild)

## Contents

- [Which format](#which-format)
- [The .slnx format](#the-slnx-format)
- [dotnet sln commands](#dotnet-sln-commands)
- [Solution folders mirror the disk](#solution-folders-mirror-the-disk)
- [Solution filters (.slnf)](#solution-filters-slnf)
- [Directory.Solution files](#directorysolution-files)
- [Keeping solutions in sync](#keeping-solutions-in-sync)
- [Migrating from .sln](#migrating-from-sln)
- [Build-performance notes](#build-performance-notes)
- [Prefer and avoid](#prefer-and-avoid)
- [Sources](#sources)

## Which format

| Format | Status | Use |
|---|---|---|
| `.slnx` | XML, readable diffs, one line per project; `dotnet` CLI support since SDK 9.0.200, MSBuild support since 17.12; **default format of `dotnet new sln` from .NET 10** (earlier SDKs create `.sln`) | New solutions and migrated ones |
| `.sln` | Legacy text format with GUIDs and per-project configuration blocks | Only while a tool or older IDE cannot open `.slnx` |
| `.slnf` | JSON filter over one solution: a subset of its projects | CI jobs and focused work on a part of a large solution |

Visual Studio 17.14 made the `.slnx` setting generally available; older IDE versions need the preview setting or cannot open the file. A folder
must hold **one** solution file for `dotnet build` with no argument: with both a `.sln` and a `.slnx` the command fails (MSB1011).

## The .slnx format

`dotnet new sln` writes an empty `<Solution>` element (verified on SDK 10.0.401); the shape this skill's template uses, with the platforms, folders and shared files
filled in ([../assets/templates/solution/solution.slnx.template](../assets/templates/solution/solution.slnx.template)):

```xml
<Solution>
  <Configurations>
    <Platform Name="Any CPU" />
    <Platform Name="x64" />
  </Configurations>
  <Folder Name="/src/">
    <Project Path="src/MyProduct.Core/MyProduct.Core.csproj" />
  </Folder>
  <Folder Name="/_/">
    <File Path="Directory.Build.props" />
  </Folder>
</Solution>
```

| Element | Meaning |
|---|---|
| `Solution` | Root |
| `Configurations` with `Platform` entries | The solution platforms; a `Configuration` and `Platform` pair that the solution does not declare fails with MSB4126 |
| `Folder Name="/a/b/"` | A **solution folder**, a virtual folder in the IDE; the name starts and ends with `/`; nesting is expressed in the path |
| `Project Path` | A project, relative to the solution file, written with **forward slashes** |
| `File Path` | A solution item: a file shown in a folder that is not a project (props, targets, editor config, license) |

Rules: paths are relative to the solution file; the CLI writes forward slashes and so should any hand edit. Verified on SDK 10.0.401: `dotnet sln add`
keeps an XML comment in the file and inserts the project into its folder in sorted order. Further elements exist for per-project build and
deploy settings and build dependencies; add them only when a project needs them. The IDE reads and writes them.

## dotnet sln commands

```text
dotnet new sln --name MyProduct                         # .slnx on .NET 10; add -f sln for the legacy format
dotnet sln MyProduct.slnx add src/Core/MyProduct.Core.csproj
dotnet sln MyProduct.slnx add src/Core/MyProduct.Core.csproj --solution-folder libs
dotnet sln MyProduct.slnx add tools/Cli/MyProduct.Cli.csproj --in-root
dotnet sln MyProduct.slnx remove src/Core/MyProduct.Core.csproj
dotnet sln MyProduct.slnx list
dotnet sln MyProduct.sln migrate
```

| Behavior | Detail |
|---|---|
| Solution folders from the path | Folders of the project path that contain the project folder become solution folders; `--in-root`, or `-s` and `--solution-folder <path>`, override |
| `--include-references` | Adds the project's referenced projects recursively; the default is **true** on SDK 10 (available since 9.0.300). Verified: adding a project that references another also registered the referenced one. Pass `--include-references false` when only the named project should be added |
| `remove` | By path. The docs add removal by project name (without extension) since .NET 10, but a name-only `remove` answered "could not be found in the solution" on SDK 10.0.401 in a small test: prefer the path |
| `list` | Works for `.sln`, `.slnx` and, since 9.0.3xx, `.slnf` |
| `add` and `remove` on `.slnf` | Supported from .NET 11; before that edit the JSON |
| `migrate` | Generates the `.slnx` from a `.sln`; fails when the `.slnx` already exists |

`dotnet sln list` is evaluation-free and needs no build gate. After a `dotnet sln` edit, review the file diff: the CLI writes its own
formatting, so the first edit of a hand-written file can show whitespace changes.

## Solution folders mirror the disk

A solution folder is virtual, but a solution that mirrors the disk is easy to navigate and to check by a rule:

- One `Folder` per directory that holds projects, named `/<path>/` from the repository root: `/src/foo/` for `src/foo/Bar.csproj`.
- Declare an empty parent (`<Folder Name="/src/" />`) when it keeps the hierarchy visible; a child folder name implies its parents.
- Put the repository's shared build files in a folder whose name sorts first (`/_/` for the root files, `/_/build/` for hook files) so the IDE
  shows them above the projects. List: `Directory.Build.props`, `Directory.Build.targets`, `Directory.Packages.props`, `global.json`,
  `nuget.config`, `.editorconfig`, `.gitignore`, `LICENSE`, and every file under `build/`.
- Mirror the test tree under `/test/` the same way as `src/`, so a test project sits in the folder of the project it tests.
- Register **every** project on disk: examples, samples and tools included. A project that is not in the solution is never restored, built,
  analyzed or packed by a solution-level command, so it rots unnoticed.

## Solution filters (.slnf)

A filter is JSON that points at one solution and lists a subset of its projects:

```json
{
  "solution": {
    "path": "MyProduct.slnx",
    "projects": [
      "src/MyProduct.Core/MyProduct.Core.csproj",
      "test/MyProduct.Core.Tests/MyProduct.Core.Tests.csproj"
    ]
  }
}
```

([../assets/templates/solution/ci.slnf.template](../assets/templates/solution/ci.slnf.template).)

- `solution.path` is relative to the filter file; every `projects` entry is relative to the **solution** file and must exist in it.
- `dotnet build`, `dotnet test`, `dotnet restore` and `dotnet pack` accept a filter in place of the solution; the same build gate rules apply
  ([build-gate.md](build-gate.md)). A project that a listed project references is still built as its dependency; it just is not a member of the filter.
- A filter is **include-only**: it cannot say "everything except". A CI filter is therefore *the solution minus a declared exclusion set*, and
  the exclusion set lives in an architecture test so that neither a forgotten new project nor a stale exclusion goes unnoticed
  ([test-projects.md](test-projects.md)).
- Typical excluded sets: projects that need a platform the CI image lacks (Windows-only, a vendor SDK that cannot be redistributed),
  and slow tiers that run in their own job. Use several filters (`ci.slnf`, `windows.slnf`) instead of one with conditions.
- `-getProperty`, `-getItem` and `-getTargetResult` do not work on a solution or filter (MSB1063: properties and items are available
  only for individual projects); query a project instead ([diagnostics-and-troubleshooting.md](diagnostics-and-troubleshooting.md)).

## Directory.Solution files

MSBuild translates a solution into a generated project and builds it. That solution build does **not** import `Directory.Build.props`
or `Directory.Build.targets`; the matching hooks are:

| File | When |
|---|---|
| `Directory.Solution.props` | Imported at the **start** of the solution build |
| `Directory.Solution.targets` | Imported at the **end** of the solution build |
| `before.<name>.slnx.targets`, `after.<name>.slnx.targets` | One solution; `.slnx` since MSBuild 17.14 (the `.sln.targets` names work too) |

Properties `ImportDirectorySolutionProps`, `ImportDirectorySolutionTargets`, `DirectorySolutionPropsPath` and `DirectorySolutionTargetsPath` switch
or relocate the files. Solution-level customization applies only to command-line builds, not to builds inside the IDE, and it does not
reach the projects (the solution build is separate from the project builds), so prefer `Directory.Build.*` for anything every project should see. Use
`Directory.Solution.*` only for solution-level work such as a final summary message.

## Keeping solutions in sync

Three drifts happen: a project on disk that is not in the solution, a solution entry whose file is gone, and a filter that lists a project
the solution no longer has. This skill's `scripts/lint-build-files.cs` checks all three from the command line, without building. The root
defaults to the current directory; the walk skips `bin`, `obj`, `node_modules` and every directory whose name starts with a dot:

```text
dotnet run --file <skill-dir>/scripts/lint-build-files.cs -- <repo-root>
```

| Rule id | Meaning | Fix |
|---|---|---|
| `project-not-in-solution` | A csproj under the root that no `.slnx` under the root lists (checked only when at least one `.slnx` exists); the project is invisible to solution-level commands | `dotnet sln add` it, in the folder that mirrors its path |
| `missing-solution-path` | A `.slnx` `Project Path` or a `.slnf` `projects` entry points to a missing file, or a `.slnf` `solution.path` does not exist; a moved or deleted project left a dead entry | `dotnet sln remove` it, or fix the path |
| `filter-entry-not-in-solution` | A `.slnf` entry that the filter's `.slnx` solution does not list (a `.sln` solution is not checked for membership); a removed or renamed project is still listed | Edit the filter; keep the entry set equal to the solution minus the declared exclusions |

`.slnf` entries are relative to the solution file, not to the filter. The script also applies three rules to build files, `package-version-in-csproj`,
`central-property-in-csproj` and `missing-xml-declaration`, so one run covers the conventions in [SKILL.md](../SKILL.md) too.

Output lines have the form `relative/path:line rule message`, sorted by path and line, followed by a count line (`N finding(s) in M file(s)`); the exit code is 1
when there are findings. Run it after every `dotnet sln` command, project move or rename. A repository that wants the
rules enforced for everyone also writes them as architecture tests that run in CI ([test-projects.md](test-projects.md)); the two checks agree
because both compare the solution file with the file system.

Checklist when adding a project:

1. Create the project in the folder that mirrors its tier and product.
2. `dotnet sln <solution> add <csproj>`; check the solution folder it landed in.
3. Add it to the filters that should build it (or to the declared exclusion set).
4. If it is a library with public types, add its `build/Project.props` exports ([usings-and-transitive-build-files.md](usings-and-transitive-build-files.md)).
5. Run `lint-build-files.cs`, then a build through the gate.

## Migrating from .sln

`dotnet sln <file>.sln migrate` writes the `.slnx` next to the `.sln`. Then: review the generated folders against the disk, delete the `.sln`, point
every `.slnf` `solution.path`, CI step, script, IDE launch setting and documentation at the new file, and rebuild. The step-by-step guide is in
[upgrade-guide.md](upgrade-guide.md); the choice between formats is in [decision-guides.md](decision-guides.md).

## Build-performance notes

- A solution-level command restores and evaluates every project it lists; a filter that lists only what the job needs cuts evaluation and
  restore time directly. Use one filter per CI job.
- `dotnet sln add --include-references` (the default) is convenient but can pull in many projects; adding them one by one keeps a focused
  filter focused.
- Evaluation cost scales with project count, not with solution format; `.slnx` and `.sln` build the same way.
- A solution with Windows-only projects that is restored on Linux needs `EnableWindowsTargeting`, or those projects belong in a filter
  that Linux jobs skip ([project-kinds-and-sdks.md](project-kinds-and-sdks.md)).

## Prefer and avoid

| Prefer | Avoid |
|---|---|
| `.slnx` for new solutions | Two solution files of different formats in one folder |
| Forward slashes in every path | Backslashes in a hand-edited `.slnx` or `.slnf` |
| Solution folders that mirror the disk, with the shared files in `/_/` | A flat project list with no folders |
| Every project on disk registered | An unregistered project that never builds |
| A CI filter equal to the solution minus a declared exclusion set | A filter edited by hand with no rule behind it |
| Rules in the lint script and architecture tests | Conventions that live only in a comment inside the `.slnx` |
| `Directory.Build.*` for project settings | `Directory.Solution.*` for settings every project needs |

Related failures: [pitfalls.md](pitfalls.md).

## Sources

- https://learn.microsoft.com/en-us/dotnet/core/tools/dotnet-sln
- https://devblogs.microsoft.com/dotnet/introducing-slnx-support-dotnet-cli/
- https://learn.microsoft.com/en-us/visualstudio/msbuild/solution-filters
- https://learn.microsoft.com/en-us/visualstudio/msbuild/customize-solution-build
- https://learn.microsoft.com/en-us/visualstudio/ide/solutions-and-projects-in-visual-studio
- https://learn.microsoft.com/en-us/dotnet/core/tools/dotnet-new-sdk-templates

Verified against .NET SDK 10.0.401 (MSBuild) on 2026-12-02.
