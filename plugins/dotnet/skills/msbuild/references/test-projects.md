# Test projects

Test-project build settings: the `.Tests` discriminator, the Microsoft Testing Platform runner, coverage, fixtures and baked paths, no linked sources, and architecture tests that parse the build files.

Applies to: .NET SDK 8–10+ (MSBuild)

## Contents

- [What makes a project a test project](#what-makes-a-project-a-test-project)
- [Test-folder layering](#test-folder-layering)
- [Runner and coverage](#runner-and-coverage)
- [Coverage gate](#coverage-gate)
- [Layout and naming](#layout-and-naming)
- [Fixtures and baked paths](#fixtures-and-baked-paths)
- [No linked source files](#no-linked-source-files)
- [Hosts and heavy references](#hosts-and-heavy-references)
- [Tiers and filters](#tiers-and-filters)
- [Architecture tests that parse build files](#architecture-tests-that-parse-build-files)
- [Running tests](#running-tests)
- [Build-performance notes](#build-performance-notes)
- [Prefer and avoid](#prefer-and-avoid)
- [Sources](#sources)

## What makes a project a test project

Discriminate on the **name suffix**, not on the folder: a project whose name ends in `.Tests` is a test project. A helper library that
lives in the test tree (a shared fixture or test-double project) is a library, has no runner and no `OutputType` `Exe`, and keeps its
own name without the suffix.

```xml
<!-- test/Directory.Build.props, after importing the parent -->
<PropertyGroup Condition=" $(MSBuildProjectName.EndsWith('.Tests')) ">
	<UseMicrosoftTestingPlatformRunner>true</UseMicrosoftTestingPlatformRunner>
	<OutputType>Exe</OutputType>
</PropertyGroup>
```

Use `EndsWith('.Tests')` (a whole segment), never `Contains('Tests')`, which also matches `Contoso.Testsupport`. The naming derivation strips the
same suffix, so a test project shares the namespace of the project it tests
([naming-and-namespace-derivation.md](naming-and-namespace-derivation.md)).

## Test-folder layering

Two files in the root of the test tree carry everything shared; the csproj of a test project stays almost empty.

| File | Holds | Template |
|---|---|---|
| `test/Directory.Build.props` | Imports the parent first; `IsPackable` `false`; `IsAotCompatible` `false`; the `.Tests` group above | [../assets/templates/test-Directory.Build.props.template](../assets/templates/test-Directory.Build.props.template) |
| `test/Directory.Build.targets` | Test framework, coverage and TRX-report `PackageReference` items and `Using Include="Xunit"`, gated on the suffix; imports the parent **last** | [../assets/templates/test-Directory.Build.targets.template](../assets/templates/test-Directory.Build.targets.template) |

Packages go in the `.targets` file because package items belong to the items phase and are read after the project body, so every test
project gets them without opting in. Versions stay in `Directory.Packages.props`
([central-package-management.md](central-package-management.md)). A nested file imports its parent as the rule says in
[directory-build-layering.md](directory-build-layering.md). The trim and AOT analyzers (switched on by `IsAotCompatible`) are
off for tests with a reason comment; a Native AOT smoke host sets the property back to `true` in its own csproj and states why
([publish-aot-trimming.md](publish-aot-trimming.md)).

## Runner and coverage

xUnit.net v3 test projects are executables that can run on the Microsoft Testing Platform (MTP). Settings that matter:

| Setting | Where | Effect |
|---|---|---|
| `"test": { "runner": "Microsoft.Testing.Platform" }` | `global.json` | .NET SDK 10: `dotnet test` runs MTP projects natively and accepts their options directly |
| `TestingPlatformDotnetTestSupport` `true` | Test props, SDK 8 or 9 | Makes `dotnet test` use MTP on older SDKs |
| `UseMicrosoftTestingPlatformRunner` `true` | Test props | xUnit.net replaces its own command line with the MTP one |
| `OutputType` `Exe` | Test props | An MTP test project is a standalone executable |
| Package `xunit.v3.mtp-v2` (or `xunit.v3`) | Test targets | `mtp-v2` selects MTP v2 explicitly; from xUnit 4.0.0 the default is MTP v2 and v1 is gone |
| Package `Microsoft.Testing.Extensions.CodeCoverage` | Test targets | Adds `--coverage`, `--coverage-output`, `--coverage-output-format` (`coverage`, `xml`, `cobertura`) |
| Package `Microsoft.Testing.Extensions.TrxReport` | Test targets | Adds `--report-trx`; without it the option is unknown and the run exits with code 5 (the xUnit.net packages reference only its abstractions) |

The classic `coverlet.collector` experience is not supported on MTP; use the Microsoft extension or `coverlet.MTP`. Coverage
extensions register themselves when their package is installed. Without the `global.json` entry (or the property on older SDKs),
`dotnet test` falls back to VSTest and needs `xunit.runner.visualstudio` and `Microsoft.NET.Test.Sdk`. Extension arguments follow the
form the coverage page documents (for example `dotnet test --coverage --coverage-output-format cobertura`); run a test project's
executable with `--help` to list what its installed extensions accept.

## Coverage gate

If you gate coverage:

- Write one Cobertura file per test run (`--coverage --coverage-output-format cobertura --coverage-output <path>`), each
  with a unique absolute path so runs never overwrite each other.
- Merge and check them with a tool or script against minimums committed to the repository; consider a ratchet that only
  raises the minimums.
- **Declare per package which test legs feed it**, plus an ignored list (hosts, samples, generated code). A package that is neither
  listed nor ignored is an error, so a new project cannot slip past the gate unmeasured.
- **Merge per file and line, keeping the highest hit count** across the reports. Branch coverage cannot be unioned: Cobertura records how many of
  a line's branches were taken, not which, so keep the highest single report's branch figure as a conservative value.
- **The ratchet reads the base branch's committed thresholds**, not the PR's own file, so a PR that lowers a minimum fails on that PR.
- Make packing depend on the gate.

## Layout and naming

- **Mirror the source tree 1:1** under the test folder: `src/storage/MyProduct.Storage.csproj` is tested by
  `test/storage/MyProduct.Storage.Tests.csproj`. One test project per tested project keeps `InternalsVisibleTo` pairs obvious.
- Expose internals to exactly the matching test assembly, built from the naming properties so a prefix rename follows:
  `<InternalsVisibleTo Include="$(AssemblyNamePrefix)MyProduct.Storage.Tests$(AssemblyNameSuffix)" />` in the tested project
  ([usings-and-transitive-build-files.md](usings-and-transitive-build-files.md)).
- A test project references the project under test, never copies its files. Test-only packages are `PackageReference` items in the
  test csproj; shared ones are in the folder `.targets` file.

## Fixtures and baked paths

| Need | Do this | Why |
|---|---|---|
| Small data files read at run time | `<Content Include="Fixtures\**" CopyToOutputDirectory="PreserveNewest" />` | Copies only changed files, so incremental builds stay cheap |
| Large data (hundreds of KB or more) | Bake the **path** into the assembly and read it from there | Copying into every test output costs build time and disk |
| A path outside the project (a source folder, a package cache path) | `AssemblyMetadata` | Independent of the runner's working directory and of the layout guess |

```xml
<!-- Item form: bake a computed path. A top-level group, not a target. -->
<PropertyGroup>
	<_AppProjectDir>$([MSBuild]::NormalizeDirectory('$(MSBuildThisFileDirectory)', '..', '..', 'src', 'MyProduct.App'))</_AppProjectDir>
</PropertyGroup>
<ItemGroup>
	<AssemblyMetadata Include="AppProjectDirectory" Value="$(_AppProjectDir)" />
</ItemGroup>

<!-- Attribute form: the same result with explicit parameters. -->
<ItemGroup>
	<AssemblyAttribute Include="System.Reflection.AssemblyMetadataAttribute">
		<_Parameter1>TestsDirectory</_Parameter1>
		<_Parameter2>$([MSBuild]::NormalizeDirectory('$(MSBuildThisFileDirectory)'))</_Parameter2>
	</AssemblyAttribute>
</ItemGroup>
```

Read it back with `Assembly.GetExecutingAssembly().GetCustomAttributes<AssemblyMetadataAttribute>()` and match on `Key`.

- **Declare the items at the top level of the project, not inside a target.** The `AssemblyMetadata` to attribute transformation runs inside a
  dependency of `CoreGenerateAssemblyInfo`; a target hooked `BeforeTargets="CoreGenerateAssemblyInfo"` (or `GenerateAssemblyInfo`)
  still runs after that dependency completed, and its items are silently dropped from the generated file. Static declarations avoid
  target ordering ([custom-targets-and-tasks.md](custom-targets-and-tasks.md)).
- `NormalizeDirectory` gives absolute paths with a trailing separator on every operating system; a path written with backslashes also
  resolves on Linux inside property functions (verified), but write forward slashes in new files.
- A baked path is a plain string, not a build dependency. If the test needs the other project **built**, start that build from the
  test (through the build gate), not through a reference.
- Do not bake machine-specific paths into a package or a committed artifact; test assemblies are never packed.

## No linked source files

A `Compile` item that links a file from another project (`Include="..\Other\Helper.cs" Link="Helper.cs"`, or any `Include` that points out of the project folder)
compiles the file into every project that links it, which duplicates its types and statics. Share code through a project reference to a
helper library (with `InternalsVisibleTo` where it needs internals). Enforce the rule with an architecture test that scans every
project and shared build file under the test tree; `Remove`, `Update`, plain globs and non-source `None` links are fine.

## Hosts and heavy references

- A test of an ASP.NET Core host that uses `WebApplicationFactory<Program>` is itself an `Microsoft.NET.Sdk.Web` project with a
  `Microsoft.AspNetCore.Mvc.Testing` reference; the host exposes its entry type to the test.
- A package whose `build/` targets change `RunCommand` (a dev server) can hijack `dotnet test`. Reference it with
  `ExcludeAssets="build"` and, when only its location is needed, `GeneratePathProperty="true"`, which defines `$(PkgPackage_Id)` (dots become underscores).
- A `ProjectReference` imports the referenced project's `build/Project.props` (and, transitively, everything it references) into the
  test even with `ReferenceOutputAssembly` `false`; its global usings then name assemblies the test never links, and the build fails
  with CS0234. For a project that must be built but not compiled against (a WebAssembly app served by a browser test), shell out to the
  build and bake its output path instead of referencing it.
- Browser tests (Selenium, Playwright) belong to a tier of their own (below) and need the host built first; do not hide that build
  inside a `ProjectReference`.

## Tiers and filters

Split tests by cost: unit tests need nothing; integration tests need processes or containers; container-backed and browser tests need an engine
or a browser. Mark them with xUnit traits (for example `Category`) and select a tier with the trait filter of the runner at the command
line. Container-backed fixtures should detect the engine themselves and skip with a clear message when it is absent, with no
environment switch to forget; an engine that answers but cannot start the container (or whose published port stays unreachable) is a
**failure**, never a skip. A skip shows green, so a CI job that needs the engine runs `docker info` first and fails when none answers.

xUnit.net v3 filter options on MTP (each has a `--filter-not-*` twin that excludes; one switch takes several values of its kind, as in
`--filter-class Foo Bar`):

| Option | Selects |
|---|---|
| `--filter-trait "Category=Docker"` (for example) | Tests with that trait |
| `--filter-not-trait "Category=Docker"` | Everything else: the tests that need no external resources |
| `--filter-class "*Rules*"`, `--filter-method`, `--filter-namespace` | By class, method or namespace name |

Verified with xUnit.net 4.0.1 on MTP v2: repeated `--filter-trait` values are **OR**, even across trait names (`Category=A` and `Leg=X`
select tests that carry either); each `--filter-not-trait` value excludes on its own; a mix runs the included tests minus the excluded ones.
`*` is a wildcard at the start or end of a trait name or value (`--filter-not-trait "Category=*"` keeps only tests with no `Category`).

```text
dotnet test --project <csproj> --filter-not-trait "Category=Docker"
dotnet test --project <csproj> --filter-trait "Category=Docker"
```

CI can run one project and one category per step from one shared build output (`--no-build`); see
[ci-pipelines.md](ci-pipelines.md).

## Architecture tests that parse build files

Rules about the build system itself are tests, so a violation is found when the suite runs. They load csproj, props, `.slnx` and
`.slnf` with `XDocument` or `JsonNode` and assert on the result. A rule set worth having:

| Rule | Checks |
|---|---|
| Solution sync | Every project under `src/` on disk is registered in the `.slnx`, and every registration exists on disk |
| CI filter sync | The `.slnf` is the solution minus a **declared exclusion set**; neither a missing entry nor a stale exclusion passes |
| References resolve | Every `ProjectReference` points at an existing file |
| Layering | Centrally injected `ProjectReference` items target only the dependency-sink projects; the project graph is acyclic and follows the allowed edges |
| No linked sources | No `Compile` item in a test project or test build file links or leaves the project folder |
| Package shape | An analyzer package has `IncludeBuildOutput` `false`, `DevelopmentDependency` `true`, `analyzers/dotnet/cs` content and no dependencies |
| Namespace exports | Every folder that holds public types has a `Using` in the project's `build/Project.props` |
| Dependency allow-list | A project meant to stay light (for example `*.Abstractions`) references only an allowed set, checked on evaluated items (`dotnet msbuild -getItem:PackageReference`), not the raw project file, so references injected by `Directory.Build.*` count |
| Package description | Every packable project sets a `Description` of its own, not the root fallback ([packaging-and-versioning.md](packaging-and-versioning.md)) |
| Notice rules (if the repository packs per-package notices) | At most one notice target matches a project; two matching targets write different files |

```csharp
[Fact]
public void SourceProjectsOnDisk_ShouldExactlyMatchTheSolutionRegistrations()
{
	// Arrange
	string root = FindRepositoryRoot(); // walk up to global.json or the solution file
	HashSet<string> registered = [.. XDocument.Load(Path.Combine(root, "MyProduct.slnx"))
		.Descendants("Project")
		.Select(static e => e.Attribute("Path")!.Value.Replace('\\', '/'))
		.Where(static p => p.StartsWith("src/", StringComparison.Ordinal))];
	HashSet<string> onDisk = [.. Directory.EnumerateFiles(Path.Combine(root, "src"), "*.csproj", SearchOption.AllDirectories)
		.Select(f => Path.GetRelativePath(root, f).Replace('\\', '/'))
		.Where(static p => !p.Contains("/obj/", StringComparison.Ordinal))];

	// Act
	List<string> violations = [.. onDisk.Except(registered), .. registered.Except(onDisk)];

	// Assert
	Assert.True(violations.Count == 0, string.Join(Environment.NewLine, violations));
}
```

Guidance for such rules:

- Add a **control test** for each scan that proves it sees real files (it finds a known project and ignores `obj/` and `bin/`), so a moved
  folder cannot make a rule pass on an empty set; and a negative control with a tiny XML string that the rule must flag.
- A rule that must evaluate a `Condition` (does this item apply to that project?) needs a small evaluator for the subset of condition
  syntax the repository uses; keep conditions simple enough to evaluate statically, and cover the evaluator with its own tests.
- Locate the repository root by walking up to a marker file (`global.json`, the solution file) or from a baked `AssemblyMetadata` path,
  never from the working directory.
- `lint-build-files.cs` (this skill) checks the same solution-sync rules from the command line without a test project
  ([solutions-slnx-slnf.md](solutions-slnx-slnf.md)).

## Running tests

Build once through the gate, then test the build output, also through the gate:

```text
dotnet run --file <skill-dir>/scripts/dotnet-gate.cs -- run -- dotnet build <solution> -c Release
dotnet run --file <skill-dir>/scripts/dotnet-gate.cs -- run -- dotnet test --solution <solution> -c Release --no-build
```

The second form is the Microsoft.Testing.Platform mode of the .NET 10 SDK: `--solution <solution>`, `--project <csproj>` or `--test-modules <dll>`
select what runs and work on every .NET 10 SDK band. In the VSTest mode (the default without the `global.json` opt-in) the target is positional
(`dotnet test <solution>`); a positional solution or project in the MTP mode fails on SDK 10.0.201 and was still accepted by 10.0.401, so do not rely on it.
The gate admits up to 20 test runs at once machine-wide by default, each under the test CPU limit ([build-gate.md](build-gate.md)).
Extension options such as `--report-trx` and `--coverage` go straight on the command line; a literal `--` before them is optional and only
keeps forwarded arguments unambiguous. Filter options belong to the test framework: xUnit.net v3 takes `--filter-trait "Category=Unit"`, MSTest takes
`--filter`, and a solution that mixes frameworks fails with exit code 5 on an option one of them does not know. Route per-framework arguments with the
`TestingPlatformCommandLineArguments` property in the test folder props.

## Build-performance notes

- `--no-build` after one Release build avoids rebuilding the solution for every test step; a separate build per test project repeats
  the whole dependency graph.
- Collect coverage in the CI test steps that feed a gate, not in the inner loop: instrumentation slows every test.
- Copy fixtures with `PreserveNewest`; bake paths instead of copying large trees (copied trees are repeated in every test output).
- Every test project that references a host project builds the host and its dependencies; reference the smallest project that exposes the
  test seam, or a shared test-double library.
- `SatelliteResourceLanguages` set to `en` in a test or smoke project stops localized resource folders of packages from being copied into
  every output.

## Prefer and avoid

| Prefer | Avoid |
|---|---|
| `EndsWith('.Tests')` in folder props and targets | `Contains('Tests')` or folder-only detection |
| Packages and usings in `test/Directory.Build.targets` | The same `PackageReference` in every test csproj |
| `AssemblyMetadata` at the top level of the project | `AssemblyMetadata` items added inside a target hooked to assembly-info generation |
| A project reference to a shared test library | `Compile Include` with `Link` across projects |
| Control tests for every file-scanning rule | Scans that pass when they find nothing |
| One project and one tier per CI step, `--no-build` | `dotnet test` of the whole solution rebuilding every time |
| A shell-out build for a project that must not be compiled against | A `ProjectReference` with `ReferenceOutputAssembly` `false` that still imports usings |

Related failures: [pitfalls.md](pitfalls.md).

## Sources

- https://learn.microsoft.com/en-us/dotnet/core/testing/microsoft-testing-platform-intro
- https://learn.microsoft.com/en-us/dotnet/core/testing/unit-testing-with-dotnet-test
- https://learn.microsoft.com/en-us/dotnet/core/testing/microsoft-testing-platform-extensions-code-coverage
- https://xunit.net/docs/getting-started/v3/microsoft-testing-platform
- https://learn.microsoft.com/en-us/dotnet/core/testing/microsoft-testing-platform-code-coverage
- https://learn.microsoft.com/en-us/dotnet/core/project-sdk/msbuild-props
- https://learn.microsoft.com/en-us/visualstudio/msbuild/customize-by-directory

Verified against .NET SDK 10.0.401 (MSBuild) on 2026-12-02.
