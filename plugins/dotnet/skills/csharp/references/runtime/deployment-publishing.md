# Deployment and Publishing

Framework-dependent and self-contained publish, runtime identifiers, single-file, ReadyToRun, container publishing, runtime configuration knobs, DOTNET_ environment variables and size tips.
Applies to: .NET 5–11

## Contents

- [Publish models](#publish-models)
- [Runtime identifiers](#runtime-identifiers)
- [Single-file](#single-file)
- [ReadyToRun](#readytorun)
- [Trimming and Native AOT](#trimming-and-native-aot)
- [Container publishing](#container-publishing)
- [Runtime configuration](#runtime-configuration)
- [DOTNET environment variables](#dotnet-environment-variables)
- [Size and startup tips](#size-and-startup-tips)
- [Hardware baseline for .NET 11](#hardware-baseline-for-net-11)
- [Additions by release](#additions-by-release)
- [Sources](#sources)

This skill never runs publish; the commands below are for the user or the build system.

## Publish models

| Model | Output | Needs on target | Pick when |
|---|---|---|---|
| Framework-dependent (default) | App plus dependencies | Matching .NET runtime | Shared runtime, small artifacts, servers you control |
| Self-contained (`SelfContained=true`, needs a RID) | App plus runtime | Nothing | Isolated installs, no runtime on the machine |
| Single-file | One executable (optionally framework-dependent) | See [Single-file](#single-file) | Simple distribution of CLI tools |
| ReadyToRun | IL plus precompiled native code | Same as base model | Faster startup, larger files |
| Native AOT | Native executable, no JIT | Nothing | Fast start, small footprint, no reflection: [../aot/overview-and-setup.md](../aot/overview-and-setup.md) |

```bash
dotnet publish -c Release                                   # framework-dependent
dotnet publish -c Release -r linux-x64 --self-contained     # self-contained
dotnet publish -c Release -r linux-x64 --no-self-contained  # RID-specific, framework-dependent
```

- Since the `.NET 8` SDK, setting a `RuntimeIdentifier` alone no longer makes an app self-contained: set `SelfContained` explicitly. `PublishTrimmed` still implies self-contained at publish; `PublishReadyToRun` no longer does when targeting .NET 8 or later. With `msbuild /t:Publish` always set `SelfContained`.
- Framework-dependent apps roll forward to a newer runtime within the same major by default; control it with `<RollForward>` in the project or `DOTNET_ROLL_FORWARD`. Support and servicing dates: [versions.md](versions.md).
- Self-contained apps do not receive runtime security patches until you republish; framework-dependent apps get them from the installed runtime.
- Prefer `--no-restore` and `--no-build` in CI steps that already restored and built; keep `-c Release` consistent across steps.
- Redirect output with `-o <dir>` or the SDK artifacts layout (`--artifacts-path`).

## Runtime identifiers

RIDs select the OS and CPU for RID-specific output.

- Since the `.NET 8` SDK, projects targeting .NET 8 or later use the smaller portable RID graph. Use portable RIDs: `win-x64`, `win-arm64`, `linux-x64`, `linux-arm64`, `linux-musl-x64`, `linux-musl-arm64`, `osx-x64`, `osx-arm64`.
- Version-specific or distro-specific RIDs (`win10-x64`, `ubuntu.22.04-x64`) are not recognized by default and fail with NETSDK1083; switch to the portable RID.
- `RuntimeIdentifier` (single) versus `RuntimeIdentifiers` (restore for several, publish one by `-r`). `dotnet publish --os linux --arch x64` is shorthand for the RID.
- Alpine and other musl distributions need the `linux-musl-*` RIDs and a musl base image.
- Native libraries come from `runtimes/<rid>/native/` in NuGet packages; a RID mismatch is a common `DllNotFoundException`: [interop-native.md](interop-native.md).
- .NET tools can bundle several RIDs (including the `any` RID) in one package `.NET 10`.

## Single-file

```xml
<PropertyGroup>
  <PublishSingleFile>true</PublishSingleFile>
  <SelfContained>true</SelfContained>
  <RuntimeIdentifier>linux-x64</RuntimeIdentifier>
  <IncludeNativeLibrariesForSelfExtract>true</IncludeNativeLibrariesForSelfExtract>
  <DebugType>embedded</DebugType>
</PropertyGroup>
```

- Single-file works for framework-dependent and self-contained apps, is always OS and architecture specific, and can combine with ReadyToRun and trimming. `PublishSingleFile` in the project also turns on single-file analyzer warnings during build.
- Managed DLLs are bundled and loaded from memory; the runtime's own native binaries stay separate unless `IncludeNativeLibrariesForSelfExtract` is true, in which case they are extracted at startup.
- Extraction directory: `DOTNET_BUNDLE_EXTRACT_BASE_DIR` if set, otherwise `$HOME/.net` on Linux and macOS and `%TEMP%/.net` on Windows. The directory must not be writable by other principals; do not use `/tmp`. Under `systemd`, `$HOME` may be unset: set the variable explicitly (for example `%h/.net`).
- `IncludeAllContentForSelfExtract` extracts everything, including managed assemblies; it is a .NET Core 3.1 compatibility mode and not recommended.
- `EnableCompressionInSingleFile` shrinks the file but adds startup latency and committed memory (ReadyToRun code is decompressed into private working set). Measure before using it in memory-limited containers.
- `ExcludeFromSingleFile` metadata keeps a file next to the executable (plug-ins, configuration).
- API behavior: `Assembly.Location` returns an empty string, `Assembly.CodeBase` throws `PlatformNotSupportedException`. Use `AppContext.BaseDirectory` for files next to the app and `Environment.ProcessPath` for the executable path. From `.NET 11`, `Environment.GetCommandLineArgs()` preserves the invocation name, which can differ from the executable path.
- IIS in-process hosting does not support single-file ASP.NET Core apps; use folder publish or out-of-process hosting.
- Signing or post-processing binaries: hook `PrepareForBundle` and the `FilesToBundle` item group before `GenerateSingleFileBundle`.
- `.NET 11` fixes repeated single-file publishes removing native DLLs.

## ReadyToRun

`PublishReadyToRun` precompiles IL to native code (crossgen2) to reduce JIT time at startup and warm-up; the JIT still tiers hot methods up.

```xml
<PropertyGroup>
  <PublishReadyToRun>true</PublishReadyToRun>
  <RuntimeIdentifier>linux-x64</RuntimeIdentifier>
</PropertyGroup>
```

- Requires a RID. Output is larger (IL plus native). Combine with single-file and trimming for CLI tools and cold-start-sensitive services.
- Not a replacement for Native AOT: it keeps IL, the JIT and reflection.
- `.NET 11`: R2R images target newer instruction sets (`x86-64-v3` on Windows and Linux, `armv8.0-a + LSE` on Linux Arm64, `armv8.2-a + RCPC` on Windows Arm64), which can add JIT overhead on older hardware; default `Comparer<T>.Default` and `EqualityComparer<T>.Default` are now specialized in R2R images.
- Details: [https://learn.microsoft.com/en-us/dotnet/core/deploying/ready-to-run](https://learn.microsoft.com/en-us/dotnet/core/deploying/ready-to-run).

## Trimming and Native AOT

- Trimming (`PublishTrimmed`) removes unused framework and library code from self-contained output. It breaks reflection-heavy code unless annotated: warnings, annotations and feature switches live in [../aot/trimming-annotations-and-warnings.md](../aot/trimming-annotations-and-warnings.md).
- Native AOT (`PublishAot`) compiles to a native executable; prerequisites, limits and properties are in [../aot/overview-and-setup.md](../aot/overview-and-setup.md); source-generator replacements for reflection in [../aot/aot-friendly-patterns.md](../aot/aot-friendly-patterns.md); web hosts in [../aot/aspnetcore-and-hosting-aot.md](../aot/aspnetcore-and-hosting-aot.md).
- `.NET 11`: `UseOptimizedPublish` (which skips the full build target chain for Native AOT publish) defaults to `false` and is opt-in (`<PublishAot>true</PublishAot><UseOptimizedPublish>true</UseOptimizedPublish>`); it is planned to become the default in the release after .NET 11, so custom targets that hook the full build should be reviewed.
- The SDK's own NativeAOT `dotnet` CLI host (`.NET 11`, opt out with `DOTNET_CLI_ENABLEAOT=false`) is an SDK internal and does not change how your apps publish.

## Container publishing

The SDK builds OCI images without a Dockerfile: ASP.NET Core and worker projects, and console apps (no `EnableSdkContainerSupport` needed since the `.NET 10` SDK).

```bash
dotnet publish --os linux --arch x64 /t:PublishContainer \
  -p ContainerRepository=my-app \
  -p ContainerRegistry=registry.example.com \
  -p ContainerImageTags='"1.2.3;latest"'
```

| Property or item | Meaning |
|---|---|
| `ContainerRepository` | Image name; defaults to `AssemblyName`; lowercase |
| `ContainerRegistry` | Destination registry; without it the image goes to the local daemon |
| `ContainerImageTag` / `ContainerImageTags` | Tags; default is `latest` (since .NET 8); semicolon list needs shell quoting |
| `ContainerBaseImage` | Override; default is `runtime-deps` (self-contained), `aspnet` (ASP.NET Core) or `runtime`, tagged from the target framework |
| `ContainerFamily` `.NET 8` | Appended to the base tag, for example `alpine`; Ubuntu chiseled variants also exist (check the tag list for your TFM); ignored when `ContainerBaseImage` is set |
| `ContainerRuntimeIdentifier(s)` | Target OS and CPU; several RIDs build a multi-architecture OCI index (SDK 8.0.405 and later); must be a subset of `RuntimeIdentifiers` |
| `ContainerUser` | Default user; for Microsoft images on .NET 8 and later it is the rootless `app` user (`APP_UID`); set `root` only when required |
| `ContainerPort` | Inferred from `ASPNETCORE_URLS`, `ASPNETCORE_HTTP_PORTS`, `ASPNETCORE_HTTPS_PORTS` (.NET 8) |
| `ContainerEnvironmentVariable` | Item with `Include` and `Value` |
| `ContainerAppCommand`, `ContainerAppCommandArgs`, `ContainerDefaultArgs` | Entry point and arguments (`ContainerEntrypoint` is deprecated) |
| `ContainerImageFormat` | `Docker` or `OCI` (multi-arch is always OCI) |
| `ContainerArchiveOutputPath` | Write a `tar.gz` instead of pushing (scan before push) |
| `ContainerWorkingDirectory` | Defaults to `/app` |
| `LocalRegistry` | `Docker`, `Podman`, `Wslc`, `MacOSContainer`; `.NET 11` prefers `wslc` on Windows and Apple `container` on macOS before Docker or Podman |

- No `RUN` equivalent: to install OS packages, build a custom base image and point `ContainerBaseImage` at it, or use a Dockerfile.
- For `linux-musl-*` RIDs the SDK (8.0.200 and later) picks Alpine variants; with `PublishAot` it uses a chiseled AOT runtime-deps variant, and `InvariantGlobalization=false` selects the `-extra` variants so ICU is present.
- Reproducible images `.NET 11`: set `SOURCE_DATE_EPOCH` (for example `$(git log -1 --pretty=%ct)`); remote pushes skip layers whose manifest already exists unless `ContainerPushNoCache=true`. Multi-arch builds work with Podman `.NET 11`.
- Set `ContainerUser`-compatible file permissions: a non-root user cannot write to root-owned paths; use an explicit writable data directory.
- Labels: OCI labels come from project properties (`Description`, `Authors`, `PackageProjectUrl`, `SourceRevisionId`); disable with `ContainerGenerateLabels=false`.
- Never bake secrets into the image; inject at runtime ([hosting-di-configuration.md](hosting-di-configuration.md)).

## Runtime configuration

MSBuild properties flow into `*.runtimeconfig.json` `configProperties`; `runtimeconfig.template.json` adds arbitrary settings.

| MSBuild property | runtimeconfig key | Effect |
|---|---|---|
| `ServerGarbageCollection` | `System.GC.Server` | Server GC (per-core heaps; throughput) |
| `ConcurrentGarbageCollection` | `System.GC.Concurrent` | Background GC; disable to save a thread |
| `TieredPGO` | `System.Runtime.TieredPGO` | Dynamic PGO; on by default since .NET 8 |
| `TieredCompilation` | `System.Runtime.TieredCompilation` | Tiered JIT |
| `InvariantGlobalization` | `System.Globalization.Invariant` | No ICU; ordinal-style culture data |
| none | `System.GC.ConserveMemory`, `System.GC.HeapHardLimit` | GC memory behavior |

```xml
<PropertyGroup>
  <ServerGarbageCollection>false</ServerGarbageCollection>
  <ConcurrentGarbageCollection>true</ConcurrentGarbageCollection>
  <InvariantGlobalization>true</InvariantGlobalization>
</PropertyGroup>
```

- Containers: the runtime respects cgroup CPU and memory limits; the GC heap hard limit defaults to a fraction of the container memory limit. `GC.RefreshMemoryLimit()` (`.NET 8`) re-reads a changed limit at runtime. GC modes, DATAS and tuning: [memory-spans-performance.md](memory-spans-performance.md).
- `InvariantGlobalization=true` removes the ICU dependency (smaller images, required on bare chiseled images) but changes culture-aware comparison, casing and formatting: [text-strings-regex-globalization.md](text-strings-regex-globalization.md).
- Settings supplied as environment variables override `runtimeconfig.json`; GC settings in `DOTNET_` variables are parsed as hexadecimal.
- Do not hand-edit `runtimeconfig.json` in the publish output; set properties in the project so the build reproduces them.

## DOTNET environment variables

| Variable | Use |
|---|---|
| `DOTNET_ENVIRONMENT` | Host environment name (`Production`, `Development`) |
| `DOTNET_gcServer`, `DOTNET_gcConcurrent` | Server and background GC without rebuilding |
| `DOTNET_GCHeapHardLimit` | Heap cap (hex value) |
| `DOTNET_TieredPGO`, `DOTNET_TieredCompilation` | `0` disables |
| `DOTNET_SYSTEM_GLOBALIZATION_INVARIANT` | `1` runs without ICU |
| `DOTNET_ROLL_FORWARD` | Runtime roll-forward policy for framework-dependent apps |
| `DOTNET_USE_POLLING_FILE_WATCHER` | Reliable file-change tokens in containers |
| `DOTNET_BUNDLE_EXTRACT_BASE_DIR` | Single-file extraction path |
| `DOTNET_EnableDiagnostics` | `0` disables the diagnostic IPC channel |
| `DOTNET_EnableCrashReport`, `DOTNET_DbgEnableMiniDump` | Crash diagnostics (`.NET 11` adds in-process crash reports): [logging-diagnostics-telemetry.md](logging-diagnostics-telemetry.md) |
| `DOTNET_CLI_TELEMETRY_OPTOUT`, `DOTNET_NOLOGO` | SDK behavior in CI |
| `DOTNET_SYSTEM_NET_SECURITY_USENETWORKFRAMEWORK` | Opt-in client TLS 1.3 on macOS `.NET 10` |
| `DOTNET_SYSTEM_IO_DISABLEFILELOCKING` | iOS and tvOS advisory file locking `.NET 11` |

Prefer project properties for anything that must be reproducible; use environment variables for per-deployment tuning.

## Size and startup tips

- Prefer framework-dependent for servers; self-contained plus trimming for tools. Measure with and without each switch.
- `InvariantGlobalization` and `UseSystemResourceKeys` shrink the app when culture data and exception text are not needed.
- `SatelliteResourceLanguages` (for example `en`) drops unused localized satellite assemblies from package references.
- `DebugType=embedded` bundles symbols (single-file); `none` removes them (hurts diagnostics).
- Remove unused package references; trimming only removes unreferenced code, not unreferenced packages.
- Compression in single-file trades size for startup and memory; ReadyToRun trades size for startup.
- Startup-critical: avoid heavy static initialization, use source generators instead of reflection (JSON, logging, Regex, configuration binding), and consider ReadyToRun or Native AOT.

## Hardware baseline for .NET 11

.NET 11 raises minimum CPU requirements: x86 and x64 require `x86-64-v2` (adds `CX16`, `POPCNT`, `SSE3` through `SSE4.2`); Windows Arm64 requires the `LSE` instruction set (Linux Arm64 and Apple are unchanged). On unsupported CPUs the runtime refuses to start and prints "The current CPU is missing one or more of the baseline instruction sets." Check fleet hardware and any emulation layers before moving production workloads to `net11.0`.

## Additions by release

| Release | Publishing and deployment |
|---|---|
| .NET 6 | Trimmed publish documented for self-contained single-file apps |
| .NET 8 | Portable RID graph, RID no longer implies self-contained, container publishing with `ContainerFamily`, non-root `app` user, default `latest` tag, `GC.RefreshMemoryLimit` |
| .NET 9 | Multi-RID container publish (SDK 8.0.405, 9.0.102 and later), `ContainerPublishInParallel` (SDK 8.0.408, 9.0.300, 10.0 and later; set `false` for sequential multi-RID publishes) |
| .NET 10 | Console apps publish containers without extra properties, `ContainerImageFormat`, platform-specific and one-shot .NET tools, file-based apps publish (`dotnet publish app.cs`) |
| .NET 11 | `LocalRegistry` platform runtimes, reproducible container digests, Podman multi-arch, `UseOptimizedPublish` opt-in, new CPU baseline, R2R target changes |

## Sources

- [Single-file deployment](https://learn.microsoft.com/en-us/dotnet/core/deploying/single-file/overview)
- [Container publish configuration reference](https://learn.microsoft.com/en-us/dotnet/core/containers/publish-configuration)
- [Runtime-specific apps no longer self-contained (.NET 8 breaking change)](https://learn.microsoft.com/en-us/dotnet/core/compatibility/sdk/8.0/runtimespecific-app-default)
- [.NET SDK uses a smaller RID graph (.NET 8 breaking change)](https://learn.microsoft.com/en-us/dotnet/core/compatibility/sdk/8.0/rid-graph)
- [What's new in the SDK and tooling for .NET 10](https://learn.microsoft.com/en-us/dotnet/core/whats-new/dotnet-10/sdk)
- [What's new in the SDK and tooling for .NET 11](https://learn.microsoft.com/en-us/dotnet/core/whats-new/dotnet-11/sdk)
- [What's new in .NET 11 runtime](https://learn.microsoft.com/en-us/dotnet/core/whats-new/dotnet-11/runtime)
- [.NET runtime configuration settings](https://learn.microsoft.com/en-us/dotnet/core/runtime-config/)

Verified against .NET SDK 11.0.100 documentation (C# 15, .NET 11) on 2026-12-02.
