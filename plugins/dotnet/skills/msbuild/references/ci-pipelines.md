# CI pipelines

GitHub Actions and Azure Pipelines recipes for .NET: SDK selection, NuGet caching, one restore, build, test, pack, result upload, per-job solution filters and the build gate.

Applies to: .NET SDK 8–10+ (MSBuild, NuGet)

## Contents

- [Pipeline shape](#pipeline-shape)
- [The gate in CI](#the-gate-in-ci)
- [Building, testing and packing](#building-testing-and-packing)
- [Test results and coverage](#test-results-and-coverage)
- [Fanning tests out across jobs](#fanning-tests-out-across-jobs)
- [NuGet caching](#nuget-caching)
- [GitHub Actions](#github-actions)
- [Azure Pipelines](#azure-pipelines)
- [Audit job](#audit-job)
- [Build-performance notes](#build-performance-notes)
- [Sources](#sources)

## Pipeline shape

| Step | Command or action | Why |
|---|---|---|
| 1. Check out | `actions/checkout` | Full history only when versioning from tags needs it |
| 2. SDK | `actions/setup-dotnet` with `global-json-file`; `UseDotNet@2` with `useGlobalJson` | CI and developers use the SDK the repository pins; see [common build settings](common-build-settings.md#globaljson) |
| 3. Cache | NuGet global packages folder, keyed on `Directory.Packages.props`, lock files and `global.json` | Restore downloads only what changed |
| 4. Restore once | `dotnet restore <solution-or-filter>`, plus `--locked-mode` when lock files are committed | One explicit restore; later steps pass `--no-restore` or `--no-build` |
| 5. Build | `dotnet build ... --no-restore -c Release -p:ContinuousIntegrationBuild=true` | Release output, deterministic paths; see [signing-and-reproducibility.md](signing-and-reproducibility.md#reproducible-build-settings) |
| 6. Test | `dotnet test --no-build` | Never compile twice |
| 7. Pack | `dotnet pack --no-build -c Release` | Packs exactly what was tested |
| 8. Upload | Test results, packages, and the binary log when a step fails | Evidence outside the runner |

Set `DOTNET_CLI_TELEMETRY_OPTOUT` to `1` (`true` also works) and `DOTNET_NOLOGO` to `1` (`true` and `yes` also work) in the workflow environment. `DOTNET_SKIP_FIRST_TIME_EXPERIENCE` is obsolete; `DOTNET_NOLOGO` replaces it.

## The gate in CI

The [build gate](build-gate.md) caps parallel builds and tests machine-wide and waits for free CPU and memory. It protects a **shared** machine. Whether to use it in CI is a trade-off:

| Runner | Use the gate? | Why |
|---|---|---|
| GitHub-hosted or Microsoft-hosted agent (a fresh VM for one job) | No | Nothing else competes for the machine. The gate would add about a second per command and require SDK 10 for `dotnet run --file` before the first build |
| Self-hosted runner or agent, dedicated, one job at a time | No | The same reasoning: a single job already owns the machine |
| Self-hosted machine with several runners or agents | Yes | Several jobs would otherwise start builds at once, slow each other down and risk out-of-memory kills |
| Self-hosted machine that developers or coding agents also use | Yes | The CI job and the interactive builds then share one cap |

- **One variable switches it.** Every command below is written `$GATE dotnet <verb> ...`. Set `GATE` to `dotnet run --file eng/dotnet-gate/dotnet-gate.cs -- run --` to use the gate, and to an empty string to run plain `dotnet`. A runner does not have this skill installed: copy the skill's `scripts/dotnet-gate.cs`, together with the `global.json`, `Directory.*` files and `.editorconfig` beside it, into the repository (for example `eng/dotnet-gate/`) and commit them.
- **Same lock directory.** Every runner on the machine must share the lock directory: set `DOTNET_GATE_DIR`, or pass `--lock-dir` in the `GATE` value. On Windows the default (`%TEMP%`) is per user.
- **Bound the wait.** The default maximum wait is 120 minutes. Add `--max-wait-minutes <N>` below the job timeout in the `GATE` value; a timeout exits with code 75 without running the command.
- **Shared machines:** add `-nodeReuse:false -p:UseSharedCompilation=false` to build commands so MSBuild nodes and the compiler server do not outlive the step, and run `dotnet build-server shutdown` at the end of the job.
- **The gate needs SDK 10** for file-based apps. If `global.json` pins a lower SDK, run the script from its own folder, as the [gate reference](build-gate.md#usage) describes.

## Building, testing and packing

Commands with the gate prefix. `<solution>` is a `.slnx`, or a `.slnf` filter for a per-job subset.

```bash
# restore once; add --locked-mode when packages.lock.json files are committed
$GATE dotnet restore <solution>

# build once, Release, deterministic; write a binary log for failure analysis
mkdir -p artifacts/logs
$GATE dotnet build <solution> --no-restore -c Release -p:ContinuousIntegrationBuild=true -bl:artifacts/logs/build.binlog

# test the build output (Microsoft.Testing.Platform mode, see the next section)
$GATE dotnet test --solution <solution> --no-build -c Release --results-directory artifacts/test-results

# pack the tested output; the property gives every project the same absolute output folder
$GATE dotnet pack <solution> --no-build -c Release -p:PackageOutputPath="$PWD/artifacts/packages"
```

- **Pass the same `-c` and `-p:` values to every step.** `--no-build` reuses the earlier output as it is; `dotnet test --no-build` also implies `--no-restore`.
- **Do not use `-o` on a solution build** (NETSDK1194); use `PackageOutputPath` for packages and `--artifacts-path` for layouts.
- **Per-job filters:** one job per product runs `dotnet build products-a.slnf`, another `products-b.slnf`. Every project in a filter must also be in the solution; see [solutions](solutions-slnx-slnf.md#solution-filters-slnf). The documentation of `--solution` names solution files, but `--solution <filter>.slnf` ran the filtered projects on SDK 10.0.201 and 10.0.401 in a small test (MTP mode).
- **Restore and build in one MSBuild call:** use `msbuild -restore -t:build`, never `-t:restore,build`; the two evaluate with different global properties.

## Test results and coverage

| Mode | Command shape | Needs |
|---|---|---|
| Microsoft.Testing.Platform (runner set in `global.json`; .NET 10 SDK, MTP 1.7 or later) | `dotnet test --solution <solution> --no-build -c Release --results-directory artifacts/test-results -- --report-trx` | Each test project references `Microsoft.Testing.Extensions.TrxReport`; without it the run exits with code 5 |
| Microsoft.Testing.Platform, coverage | add `--coverage` (in MTP mode extension options also work without the `--`) | `Microsoft.Testing.Extensions.CodeCoverage` in each test project |
| VSTest (the default mode) | `dotnet test <solution> --no-build -c Release --logger trx --results-directory artifacts/test-results` | `Microsoft.NET.Test.Sdk` in each test project |

- Do not mix the two modes in one solution; see [deprecations](deprecations.md#testing).
- With the SDK, the default results directory is beneath the directory where you run `dotnet test` (SDK 10.0.200 or later with MTP 2.3.1 or later); pass `--results-directory` so the upload step has a fixed path.
- A module that finds no tests exits with code 8. Fix discovery rather than ignoring it; `--minimum-expected-tests <N>` makes an empty run fail by design.
- Publish TRX files with `actions/upload-artifact` on GitHub and `PublishTestResults@2` on Azure Pipelines (`testResultsFormat: VSTest` means TRX, including TRX written by Microsoft.Testing.Platform).

## Fanning tests out across jobs

When the test suite outgrows one job, build once and let test jobs run from that output:

```text
build (Release, ContinuousIntegrationBuild=true) ──► archive bin/ and obj/ ──┬─► test job A ─┐
                                                                             ├─► test job B ─┼─► pack (needs every job)
                                                                             └─► test job C ─┘
```

- **Build once; never build in a test job.** Only the build job compiles; every test step and the pack step run `--no-build` from the archive, so the
  binaries that passed are the ones that ship. If the output is split across several archives, check that every test project lands in exactly one.
- **Extract at the same workspace path, on the same commit.** The archive holds build output only, so a test job checks out the commit (props files,
  solution filter, fixtures) and extracts at the workspace root. Test projects that bake absolute paths into assembly metadata break on another path.
- **Restore before each `--no-build` test** (`dotnet restore <project>`, which builds nothing): a fresh runner's package cache is empty, and `--no-build`
  implies `--no-restore`, so nothing else fills it. The symptom in MTP mode is `No test projects were found.` with exit code 1 (verified on SDK
  10.0.404 and 11.0.100 with an empty package folder); the restore fixes it.
- **Prefer one project (and one test category) per step**, so a failure names what failed; let the
  next step start after a failure (`if: ${{ !cancelled() }}`) so every project reports while the job stays red.
- **Pair every catch-all leg's exclusions with dedicated legs.** Each `--filter-not-trait` value of the catch-all leg must be selected by some
  `--filter-trait` leg, or those tests never run anywhere; check the pairing with a test that reads the workflow file. Every class in a multi-leg
  tier carries exactly one leg trait: repeated `--filter-trait` values are OR ([test-projects.md](test-projects.md#tiers-and-filters)), so a class
  with two runs in both legs, and a class with none can fall through every leg.
- **A job that needs a container engine runs `docker info` first** and fails when none answers: container-backed tests skip without an engine, and a
  skip shows green.
- **Never select a vendor-gated tier in CI** (tests that skip without a licence, a vendor SDK or hardware the runner lacks): every test skips and the
  job shows green. Run it where the dependency exists, or leave it out of the CI filter and say so.
- **Pre-pull optional images in their own step** and, when a pull fails, write which image and why to the job summary (append Markdown to the file
  named by `$GITHUB_STEP_SUMMARY`), so a skip that follows is explained on the run page.
- **No `continue-on-error` and no `|| true` on a build, test, publish or pack command.** Both turn a failure into a pass (`continue-on-error` on a step
  lets the job pass; on a job it lets the run pass). `|| true` belongs only on a diagnostics-only command (listing processes, dumping a log) that is
  followed by an explicit failure check.
- **Give every job an explicit `timeout-minutes`.** The GitHub Actions default is 360 minutes, so a hung test host or container holds a runner for
  six hours; size the limit at about twice a measured run, plus image pull time.
- **Pack last**, in a job that needs every test job (and any coverage gate), so packages exist only from a green run. Check each package's file list
  against a manifest committed to the repository, so a lost or extra file fails the build instead of reaching consumers.
- **Run a cheap format and encoding check first** (`dotnet format whitespace --folder --verify-no-changes` needs no restore; add
  line-ending and BOM checks), before the build fans out.
- **Self-test the CI gate scripts in the build job** (coverage merge, leg pairing, manifest check) against known-good and known-bad inputs; a gate
  script that passes on everything shows green.
- **A change to a project the CI filter excludes is not tested by CI.** Build and test it locally and say so in the PR
  ([solutions](solutions-slnx-slnf.md#solution-filters-slnf)).

## NuGet caching

| Option | Needs lock files | Key |
|---|---|---|
| `actions/setup-dotnet` with `cache: true` | Yes: the action hashes `packages.lock.json` and fails when none exists; use `cache-dependency-path` for subfolders | The lock file |
| `actions/cache` on `~/.nuget/packages` | No | `Directory.Packages.props`, lock files if any, `global.json` |
| Azure Pipelines `Cache@2` on `NUGET_PACKAGES` | No | The same files, with `Agent.OS` as a key segment |

- The cache holds the global packages folder only; it does not replace the one explicit restore.
- On Azure Pipelines, run restore every time rather than skipping it on a cache hit: a skipped restore can leave `project.assets.json` missing.
- Commit lock files only for applications and tools; see [nuget-configuration.md](nuget-configuration.md#lock-files).

## GitHub Actions

Action majors current on 2026-12-02: `actions/checkout@v7`, `actions/setup-dotnet@v6`, `actions/cache@v6`, `actions/upload-artifact@v7`. Pin the major, or a commit SHA for stricter supply-chain control.

```yaml
name: ci

on:
  push:
    branches: [main]
  pull_request:

env:
  DOTNET_CLI_TELEMETRY_OPTOUT: "1"
  DOTNET_NOLOGO: "1"
  # Gate prefix: points at the copy of the gate committed to the repository; use "" on a dedicated runner.
  GATE: dotnet run --file eng/dotnet-gate/dotnet-gate.cs -- run --
  SOLUTION: ci.slnf

defaults:
  run:
    shell: bash

jobs:
  build:
    runs-on: ${{ matrix.os }}
    strategy:
      fail-fast: false
      matrix:
        os: [ubuntu-latest, windows-latest]
    steps:
      - uses: actions/checkout@v7

      - uses: actions/setup-dotnet@v6
        with:
          global-json-file: global.json

      - uses: actions/cache@v6
        with:
          path: ~/.nuget/packages
          key: nuget-${{ runner.os }}-${{ hashFiles('**/Directory.Packages.props', '**/packages.lock.json', 'global.json') }}
          restore-keys: |
            nuget-${{ runner.os }}-

      - name: Restore
        run: $GATE dotnet restore "$SOLUTION"

      - name: Build
        run: |
          mkdir -p artifacts/logs
          $GATE dotnet build "$SOLUTION" --no-restore -c Release \
            -p:ContinuousIntegrationBuild=true -bl:artifacts/logs/build.binlog

      # Test and pack on one leg; the other operating systems only prove that the build works.
      - name: Test
        if: matrix.os == 'ubuntu-latest'
        run: |
          $GATE dotnet test --solution "$SOLUTION" --no-build -c Release \
            --results-directory artifacts/test-results -- --report-trx

      - name: Pack
        if: matrix.os == 'ubuntu-latest'
        run: |
          $GATE dotnet pack "$SOLUTION" --no-build -c Release \
            -p:PackageOutputPath="$GITHUB_WORKSPACE/artifacts/packages"

      - uses: actions/upload-artifact@v7
        if: always()
        with:
          name: test-results-${{ matrix.os }}
          path: artifacts/test-results
          if-no-files-found: ignore

      - uses: actions/upload-artifact@v7
        if: failure()
        with:
          name: binlog-${{ matrix.os }}
          path: artifacts/logs
          if-no-files-found: ignore

      - uses: actions/upload-artifact@v7
        if: success() && matrix.os == 'ubuntu-latest'
        with:
          name: packages
          path: artifacts/packages
```

- On a shared self-hosted machine, use `runs-on: [self-hosted, linux]`, keep `GATE`, and add the `DOTNET_GATE_DIR` environment variable at the job level.
- `GITHUB_ACTIONS` is `true` in every workflow run; condition `ContinuousIntegrationBuild` on it in props, as shown in [signing-and-reproducibility.md](signing-and-reproducibility.md#reproducible-build-settings), and the `-p:` switch becomes redundant.

## Azure Pipelines

```yaml
trigger:
  branches:
    include: [main]

pool:
  vmImage: ubuntu-latest

variables:
  DOTNET_CLI_TELEMETRY_OPTOUT: '1'
  DOTNET_NOLOGO: '1'
  NUGET_PACKAGES: $(Pipeline.Workspace)/.nuget/packages
  SOLUTION: ci.slnf
  # Gate prefix: points at the copy of the gate committed to the repository; use an empty string on a dedicated agent.
  GATE: dotnet run --file eng/dotnet-gate/dotnet-gate.cs -- run --

steps:
  - task: UseDotNet@2
    displayName: SDK from global.json
    inputs:
      packageType: sdk
      useGlobalJson: true

  - task: Cache@2
    displayName: NuGet cache
    inputs:
      key: 'nuget | "$(Agent.OS)" | **/Directory.Packages.props,**/packages.lock.json,global.json,!**/bin/**,!**/obj/**'
      restoreKeys: |
        nuget | "$(Agent.OS)"
      path: $(NUGET_PACKAGES)

  # Only for private Azure Artifacts feeds; call dotnet from script steps afterwards.
  - task: NuGetAuthenticate@1

  - script: $(GATE) dotnet restore $(SOLUTION)
    displayName: Restore

  - script: |
      mkdir -p $(Build.ArtifactStagingDirectory)/logs
      $(GATE) dotnet build $(SOLUTION) --no-restore -c Release -p:ContinuousIntegrationBuild=true -bl:$(Build.ArtifactStagingDirectory)/logs/build.binlog
    displayName: Build

  - script: $(GATE) dotnet test --solution $(SOLUTION) --no-build -c Release --results-directory $(Build.ArtifactStagingDirectory)/test-results -- --report-trx
    displayName: Test

  - task: PublishTestResults@2
    condition: succeededOrFailed()
    inputs:
      testResultsFormat: VSTest
      searchFolder: $(Build.ArtifactStagingDirectory)
      testResultsFiles: 'test-results/**/*.trx'
      failTaskOnFailedTests: true

  - script: $(GATE) dotnet pack $(SOLUTION) --no-build -c Release -p:PackageOutputPath=$(Build.ArtifactStagingDirectory)/packages
    displayName: Pack

  - publish: $(Build.ArtifactStagingDirectory)/packages
    artifact: packages

  - publish: $(Build.ArtifactStagingDirectory)/logs
    artifact: binlog
    condition: failed()
```

- `TF_BUILD` is `True` in Azure Pipelines; use it, like `GITHUB_ACTIONS`, to switch `ContinuousIntegrationBuild` on in props.
- `NuGetCommand@2` takes no new features and needs Mono, which hosted Ubuntu 24.04 images lack; use `NuGetAuthenticate@1` and `dotnet` in script steps. See [deprecations](deprecations.md#nuget-and-restore-behavior).

## Audit job

New advisories should not break unrelated builds, so keep the audit warnings non-fatal in normal jobs and fatal in one dedicated job:

```xml
<!-- WHY: a new advisory must not fail an unrelated build; one pipeline opts in to failing on them. -->
<PropertyGroup Label="NuGet audit severity">
	<NuGetAuditCodes>NU1900;NU1901;NU1902;NU1903;NU1904;NU1905</NuGetAuditCodes>
	<WarningsAsErrors Condition=" '$(AuditPipeline)' == 'true' ">$(WarningsAsErrors);$(NuGetAuditCodes)</WarningsAsErrors>
	<WarningsNotAsErrors Condition=" '$(AuditPipeline)' != 'true' ">$(WarningsNotAsErrors);$(NuGetAuditCodes)</WarningsNotAsErrors>
</PropertyGroup>
```

```bash
$GATE dotnet restore <solution> -p:AuditPipeline=true
```

Background and settings: [nuget-configuration.md](nuget-configuration.md#nuget-audit).

## Build-performance notes

- **Restore once, then use `--no-restore` and `--no-build`.** Each skipped restore saves the graph walk and the audit round trip.
- **Cache the packages folder, not `obj`.** `obj` holds restore and build state tied to paths and properties.
- **Per-job solution filters** cut both restore and build time because fewer projects are evaluated.
- **Keep the build and the test step in separate gate calls.** A plain `dotnet test` compiles under a test slot and the test CPU limit.
- **A binary log costs little**; write it on every build and upload it only on failure.
- **Matrix legs multiply cost.** Build on every operating system, test and pack on one.

## Sources

- https://docs.github.com/en/actions/use-cases-and-examples/building-and-testing/building-and-testing-net
- https://docs.github.com/en/actions/reference/workflows-and-actions/variables
- https://docs.github.com/en/actions/reference/workflows-and-actions/workflow-syntax
- https://docs.github.com/en/actions/reference/workflows-and-actions/workflow-commands
- https://github.com/actions/setup-dotnet
- https://github.com/actions/cache/blob/main/examples.md
- https://learn.microsoft.com/en-us/azure/devops/pipelines/tasks/reference/use-dotnet-v2
- https://learn.microsoft.com/en-us/azure/devops/pipelines/tasks/reference/cache-v2
- https://learn.microsoft.com/en-us/azure/devops/pipelines/tasks/reference/nuget-authenticate-v1
- https://learn.microsoft.com/en-us/azure/devops/pipelines/tasks/reference/nuget-command-v2
- https://learn.microsoft.com/en-us/azure/devops/pipelines/tasks/reference/publish-test-results-v2
- https://learn.microsoft.com/en-us/azure/devops/pipelines/tasks/reference/publish-pipeline-artifact-v1
- https://learn.microsoft.com/en-us/azure/devops/pipelines/artifacts/caching-nuget
- https://learn.microsoft.com/en-us/azure/devops/pipelines/build/variables
- https://learn.microsoft.com/en-us/dotnet/core/tools/dotnet-test-mtp
- https://learn.microsoft.com/en-us/dotnet/core/testing/unit-testing-with-dotnet-test
- https://learn.microsoft.com/en-us/dotnet/core/tools/dotnet-environment-variables
- https://learn.microsoft.com/en-us/nuget/consume-packages/package-references-in-project-files
- https://learn.microsoft.com/en-us/nuget/concepts/auditing-packages
- https://learn.microsoft.com/en-us/nuget/reference/msbuild-targets
- https://learn.microsoft.com/en-us/dotnet/core/tools/sdk-errors/

Verified against .NET SDK 10.0.401 (MSBuild) on 2026-12-02.
