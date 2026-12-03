---
name: msbuild
description: Author, review and debug MSBuild and solution files - .csproj, .props, .targets, Directory.Build.props and Directory.Build.targets layering, Directory.Packages.props central package management, per-project build props, SDK hook points, custom targets, packaging and versioning, test-project settings, Native AOT and trimming properties, and .slnx solutions and .slnf solution filters. Runs every dotnet build, test, publish, pack and restore through a cross-platform, CPU- and memory-aware build gate. Use when editing project or build files, centralizing build settings or package versions, diagnosing evaluation order or import problems, adding a project to a solution, or building, testing or publishing .NET code.
compatibility: Requires .NET SDK 10.0.100 or later (dotnet msbuild, .slnx support, dotnet run file-based apps for the scripts). The build gate runs on Linux, macOS and Windows.
metadata:
  min-dotnet-sdk: "10.0.100"
  content-current-to: ".NET SDK 10 (2026-11)"
allowed-tools: Bash(dotnet run --file ${CLAUDE_SKILL_DIR}/scripts/dotnet-gate.cs *) Bash(dotnet run --file ${CLAUDE_SKILL_DIR}/scripts/verify-snippet.cs *) Bash(dotnet run --file ${CLAUDE_SKILL_DIR}/scripts/aot-warnings.cs *) Bash(dotnet run --file ${CLAUDE_SKILL_DIR}/scripts/msbuild-inspect.cs *) Bash(dotnet run --file ${CLAUDE_SKILL_DIR}/scripts/lint-build-files.cs *)
paths:
  - "**/*.props"
  - "**/*.targets"
  - "**/*.csproj"
  - "**/*.slnx"
  - "**/*.slnf"
---

# MSBuild, project and solution files

Guidance for layered, centralized MSBuild setups: thin project files, shared settings in `Directory.Build.*` and
`build/*.props`, versions in `Directory.Packages.props`, and solutions that stay in sync with the disk. Load reference
files on demand; never load a whole folder.

## Requirements

- .NET SDK **10.0.100+**. The scripts are `dotnet run` file-based apps; the first run of each compiles it once.
- **Every** `dotnet build`, `dotnet test`, `dotnet publish`, `dotnet pack`, `dotnet restore`, and every `dotnet run` of
  an application, goes through the build gate. Run this skill's own scripts directly: the ones that build already send
  their inner builds through the gate.

  ```text
  dotnet run --file ${CLAUDE_SKILL_DIR}/scripts/dotnet-gate.cs -- run -- dotnet build <project-or-solution> -c Release
  ```

  The gate caps parallel builds and tests machine-wide and waits for free CPU and memory first. Policy, flags and
  status: [build-gate.md](references/build-gate.md).

## Workflow

1. **Inspect before editing.** Find where a value comes from with
   `dotnet run --file ${CLAUDE_SKILL_DIR}/scripts/msbuild-inspect.cs -- <csproj> origin <Property>` and the import chain with
   `... imports`. Evaluation only; it never builds.
2. **Put each setting at the right layer.** A value the SDK consumes during the props phase (namespace and assembly
   naming inputs, packability-gated groups) must be set in a `Directory.Build.props`, not in the csproj body; see
   [evaluation-and-import-order.md](references/evaluation-and-import-order.md).
3. **Project conventions win.** The repository's existing layering, labels, naming and comment style override this
   skill's defaults; match a sibling file before adding a new pattern.
4. **Lint after editing.** `dotnet run --file ${CLAUDE_SKILL_DIR}/scripts/lint-build-files.cs -- <repo-root>` checks the
   conventions below and solution sync.
5. **Verify through the gate** with a build of the affected projects.
6. **Load only what the task needs** from the routing table below.

## Always-on rules (defaults; the repository overrides them)

- Run builds, tests, publishes and packs only through the gate; never start them in parallel outside it.
- With central package management on, `PackageReference` items carry no `Version`; versions live in
  `Directory.Packages.props`.
- Keep csproj files thin: no LangVersion, Nullable, TargetFramework, versions, package metadata or naming overrides;
  those live in the shared layers.
- Set SDK-consumed inputs in a `Directory.Build.props`; a csproj body is evaluated too late for them.
- A nested `Directory.Build.props` imports its parent as its first element; a nested `Directory.Build.targets` imports
  its parent last.
- Default-if-unset guards (`Condition=" '$(X)' == '' "`) belong in the root file only; a nested file assigns
  unconditionally after importing its parent.
- Pad conditions (`Condition=" '$(X)' == 'true' "`), write booleans in lowercase, label groups, and explain every
  non-obvious setting with a comment that names the error code or reason.
- Every opt-out (for example `IsAotCompatible` set to false) carries a reason comment.
- Custom targets declare `Inputs` and `Outputs`, hook public targets with `BeforeTargets` or `AfterTargets`, and never
  rely on the order between two targets hooked to the same point.
- Every project on disk is in the solution; every solution filter lists only projects in its solution.
- Never generate deprecated forms, for example `packages.config`, `PackageLicenseUrl` or `PackageIconUrl`, non-SDK
  (legacy) project files, or out-of-support target frameworks for new projects. The full list, with replacements, is
  in [deprecations.md](references/deprecations.md).

## Routing (`references/`)

| Load when the task involves | File |
|---|---|
| Running dotnet build, test, publish, pack or restore; gate policy, flags, status, exit codes | [build-gate.md](references/build-gate.md) |
| Evaluation passes, SDK import sequence, hook properties, why a csproj-body value is too late | [evaluation-and-import-order.md](references/evaluation-and-import-order.md) |
| Nested `Directory.Build.props` and `.targets`, parent imports, folder overrides, name-based conditions | [directory-build-layering.md](references/directory-build-layering.md) |
| Property, item and metadata syntax, conditions, property functions, item transforms, escaping | [properties-items-conditions.md](references/properties-items-conditions.md) |
| LangVersion, Nullable, analyzers, warnings as errors, deterministic and CI builds, NuGet audit, source-generator references, global.json | [common-build-settings.md](references/common-build-settings.md) |
| `Directory.Packages.props`, version properties, transitive pinning, conditional versions, VersionOverride | [central-package-management.md](references/central-package-management.md) |
| RootNamespace, AssemblyName and PackageId derivation, prefixes and suffixes, namespace overrides | [naming-and-namespace-derivation.md](references/naming-and-namespace-derivation.md) |
| Global `Using` items, per-project build props that flow to consumers, InternalsVisibleTo, injected references, opt-in flags | [usings-and-transitive-build-files.md](references/usings-and-transitive-build-files.md) |
| Writing targets, incremental builds, choosing hook targets, built-in tasks, verify targets | [custom-targets-and-tasks.md](references/custom-targets-and-tasks.md) |
| Versions, pack metadata, SourceLink, license, package validation, dependency ranges, analyzer and tool packages | [packaging-and-versioning.md](references/packaging-and-versioning.md) |
| Test-project settings, test runners, coverage, fixtures, build-file architecture tests | [test-projects.md](references/test-projects.md) |
| What belongs in a csproj; skeletons per project kind; Web, Razor, WebAssembly and Worker SDKs; multi-targeting | [project-kinds-and-sdks.md](references/project-kinds-and-sdks.md) |
| PublishAot, IsAotCompatible, trimming, feature switches, single-file, self-contained, RIDs, containers; AOT warning triage | [publish-aot-trimming.md](references/publish-aot-trimming.md) |
| `-getProperty`, `-pp`, binary logs, verbosity; NU and MSB error catalog | [diagnostics-and-troubleshooting.md](references/diagnostics-and-troubleshooting.md) |
| `.slnx` format, `dotnet sln`, `.slnf` filters, Directory.Solution files, keeping solutions in sync | [solutions-slnx-slnf.md](references/solutions-slnx-slnf.md) |
| Formatting, comments, labels, group order, property naming in build files | [style.md](references/style.md) |
| Reviewing build files or fixing a build that misbehaves; common mistakes and their fixes | [pitfalls.md](references/pitfalls.md) |
| Legacy project formats, obsolete properties, NuGet metadata or CLI behavior, out-of-support target frameworks; everything deprecated or removed through .NET SDK 10 | [deprecations.md](references/deprecations.md) |
| Choosing where a setting lives (csproj, Directory.Build.props, `build/*.props`, targets); CPM or not; `.slnx` or `.sln`; single or multi-targeting | [decision-guides.md](references/decision-guides.md) |
| CI pipelines (GitHub Actions, Azure Pipelines): restore, build, test, pack through the gate; NuGet caching; per-job solution filters | [ci-pipelines.md](references/ci-pipelines.md) |
| `nuget.config`, package sources, package source mapping, authenticated feeds, lock files, audit sources | [nuget-configuration.md](references/nuget-configuration.md) |
| Upgrading: packages.config to PackageReference, `.sln` to `.slnx`, adopting CPM, bumping the target framework | [upgrade-guide.md](references/upgrade-guide.md) |
| Deterministic and reproducible builds, SourceLink, strong naming, package signing and verification | [signing-and-reproducibility.md](references/signing-and-reproducibility.md) |

## Templates (`assets/templates/`)

Anonymized starting points with `Contoso` and `MyProduct` placeholders. Each ends in `.template` so MSBuild and
editors ignore it; copy it, drop the suffix and replace the placeholders.

| Template | Purpose |
|---|---|
| [root/Directory.Build.props.template](assets/templates/root/Directory.Build.props.template) | Repository defaults with default-if-unset guards and SDK hook registration |
| [root/Directory.Build.targets.template](assets/templates/root/Directory.Build.targets.template) | Repository targets: per-project build props for project references |
| [root/Directory.Packages.props.template](assets/templates/root/Directory.Packages.props.template) | Central package versions with labelled groups and version properties |
| [root/build/AfterMicrosoftCommonProps.props.template](assets/templates/root/build/AfterMicrosoftCommonProps.props.template) | Naming derivation and generated-import hook (props phase) |
| [root/build/AfterMicrosoftCommonProps.targets.template](assets/templates/root/build/AfterMicrosoftCommonProps.targets.template) | Generated-import hook (targets phase) |
| [root/build/AfterMicrosoftNetSdkProps.props.template](assets/templates/root/build/AfterMicrosoftNetSdkProps.props.template) | Configuration and packaging defaults and the central `Using` list, after the SDK props |
| [root/build/BeforeMicrosoftNETSdkTargets.props.template](assets/templates/root/build/BeforeMicrosoftNETSdkTargets.props.template) | Target frameworks, injected references, flag-driven usings and pack items, after the csproj body |
| [nested-Directory.Build.props.template](assets/templates/nested-Directory.Build.props.template) | Folder-level overrides that import the parent first |
| [test-Directory.Build.props.template](assets/templates/test-Directory.Build.props.template) | Test-folder defaults |
| [test-Directory.Build.targets.template](assets/templates/test-Directory.Build.targets.template) | Test-folder packages and usings |
| [Project.props.template](assets/templates/Project.props.template) | Per-project build props exported to consumers |
| [csproj/library.csproj.template](assets/templates/csproj/library.csproj.template) | Class library |
| [csproj/contract.csproj.template](assets/templates/csproj/contract.csproj.template) | Dependency-free contract (abstractions) library |
| [csproj/test.csproj.template](assets/templates/csproj/test.csproj.template) | Test project |
| [csproj/web-host.csproj.template](assets/templates/csproj/web-host.csproj.template) | ASP.NET Core host |
| [csproj/razor-library.csproj.template](assets/templates/csproj/razor-library.csproj.template) | Razor class library |
| [csproj/tool.csproj.template](assets/templates/csproj/tool.csproj.template) | Packable .NET tool |
| [solution/solution.slnx.template](assets/templates/solution/solution.slnx.template) | Solution with folders mirroring the disk |
| [solution/ci.slnf.template](assets/templates/solution/ci.slnf.template) | Solution filter for a CI subset |

## Worked examples

**1. "Upgrade Serilog for every project"**
Expected: change only the version property or `PackageVersion` in `Directory.Packages.props`, never a csproj; run
`lint-build-files.cs`; then build the solution through the gate.

**2. "Why does this project get the wrong RootNamespace?"**
Expected: run `msbuild-inspect.cs <csproj> origin RootNamespace` and `origin MSBuildProjectNameForNamespace`; explain
that a value set in the csproj body is evaluated after the derivation ran; move the override into the folder's
`Directory.Build.props` and confirm with `msbuild-inspect.cs <csproj> props RootNamespace`.

**3. "Run the tests"**
Expected: build once through the gate, then test without rebuilding, also through the gate:

```text
dotnet run --file ${CLAUDE_SKILL_DIR}/scripts/dotnet-gate.cs -- run -- dotnet build <solution> -c Release
dotnet run --file ${CLAUDE_SKILL_DIR}/scripts/dotnet-gate.cs -- run -- dotnet test --solution <solution> -c Release --no-build
```

## Scripts

| Script | Purpose | Builds? |
|---|---|---|
| `dotnet-gate.cs run [options] -- <command>` / `status` | Machine-wide gate for dotnet commands: slots, CPU and memory admission, global locks | Runs the command it wraps |
| `verify-snippet.cs <file.cs> [--lang N] [--tfm netX.0]` | Compile a C# snippet against a language version and target framework | Yes, through the gate |
| `aot-warnings.cs <csproj>` | Collect trim and AOT analyzer warnings, grouped by code | Yes, through the gate |
| `msbuild-inspect.cs <csproj> imports\|origin P\|props A,B\|items T` | Import chain, where a property is set, evaluated values | No (evaluation only) |
| `lint-build-files.cs [root]` | Check a few build-file conventions and solution sync; prints `file:line rule message` | No (file parsing only) |

Invoke each as `dotnet run --file ${CLAUDE_SKILL_DIR}/scripts/<script> -- <arguments>` (the `--file` form also works when
the current directory holds a project file). Reference files write this skill's folder as `<skill-dir>`, because the
skill-directory variable is substituted only in this file: run their commands in the form above. If the current
directory's `global.json` pins an SDK below 10, run from `${CLAUDE_SKILL_DIR}/scripts` with absolute paths. The `scripts/` folder
carries empty `Directory.Build.*` and `Directory.Packages.props` files plus its own `global.json` and `.editorconfig`,
so the host repository's build settings never apply to the scripts.
