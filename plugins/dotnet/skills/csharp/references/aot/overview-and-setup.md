# Native AOT and Trimming Overview

What Native AOT, trimming, single-file and ReadyToRun do, when to pick Native AOT, project properties, prerequisites, platform limits and what changed per release.
Applies to: .NET 8–11 (trimming since .NET 6, Native AOT since .NET 7)

## Contents

- [Deployment models compared](#deployment-models-compared)
- [When to choose Native AOT](#when-to-choose-native-aot)
- [Enable Native AOT](#enable-native-aot)
- [Properties](#properties)
- [Libraries: IsAotCompatible](#libraries-isaotcompatible)
- [Prerequisites](#prerequisites)
- [Cross-compilation](#cross-compilation)
- [Supported platforms](#supported-platforms)
- [Limitations](#limitations)
- [Size and startup](#size-and-startup)
- [Debug information and stack traces](#debug-information-and-stack-traces)
- [Additions by release](#additions-by-release)
- [Sources](#sources)

This skill never runs publish. `dotnet publish -r <RID> -c Release` (with `PublishAot` in the project) is the command the user runs; to collect AOT warnings from an agent session, use the msbuild skill's aot-warnings script if it is installed. Deployment mechanics shared with other models (RIDs, single-file, containers) are in [../runtime/deployment-publishing.md](../runtime/deployment-publishing.md).

## Deployment models compared

| Model | Property | What it does | JIT at run time | Reflection | Needs RID |
|---|---|---|---|---|---|
| Trimming | `PublishTrimmed` | Removes unreachable IL from a self-contained app | Yes | Only for rooted or annotated code | Yes (self-contained) |
| Single-file | `PublishSingleFile` | Bundles managed assemblies into one executable | Yes | Unchanged | Yes |
| ReadyToRun | `PublishReadyToRun` | Adds precompiled native code beside the IL to cut JIT time | Yes (hot methods re-JIT) | Unchanged | Yes |
| Native AOT | `PublishAot` | Compiles all code to a native executable at publish; trimming is built in | No | Statically analyzable subset | Yes |

- Native AOT is self-contained, trimmed and single-file by definition: it inherits trimming limits and single-file API incompatibilities (see [Limitations](#limitations)). It is not combined with ReadyToRun; R2R keeps the IL and the JIT.
- Trimming only works for self-contained apps and only on `net6.0` and later (fully supported since .NET 6; experimental in .NET Core 3.1 and .NET 5).
- A non-AOT stack for tools that need reflection: self-contained, `PublishTrimmed`, `PublishReadyToRun`, `PublishSingleFile` together.

## When to choose Native AOT

| Choose it when | Avoid it when |
|---|---|
| Startup time matters (CLI tools, serverless, short-lived jobs) | The app loads plug-ins or assemblies dynamically |
| Memory footprint and image size matter (many container instances, hyper-scale) | The app depends on reflection-heavy libraries with no AOT story (legacy serializers, runtime proxies) |
| JIT is not allowed in the environment | The app uses `Reflection.Emit`, `dynamic`-heavy code or runtime expression compilation on hot paths |
| You control the dependency set and can fix warnings | You need MVC, Blazor Server, sessions or other [unsupported web features](aspnetcore-and-hosting-aot.md) |
| The target OS and CPU are fixed per build | One binary must run on several OS or CPU targets |

- The gain is largest for workloads with many deployed instances; for a single long-running server, measure before migrating.
- There is no JIT, so JIT-only optimizations (tiered compilation, dynamic PGO) do not apply at run time; peak throughput can differ from JIT. Measure the real workload on both.
- Trimming alone (no AOT) is the lighter step when only size matters and the runtime must keep reflection and the JIT.

## Enable Native AOT

```xml
<PropertyGroup>
  <TargetFramework>net10.0</TargetFramework>
  <PublishAot>true</PublishAot>
  <InvariantGlobalization>true</InvariantGlobalization>
</PropertyGroup>
```

```bash
dotnet publish -r linux-x64 -c Release
```

- Put `PublishAot` in the project file, not only on the command line: it also enables the dynamic-code analyzers during build and editing, and `dotnet build` and `dotnet run` still use the JIT.
- At publish the whole app and its NuGet dependencies are analyzed again, so publish early and often to catch warnings.
- A Linux binary runs on the same or a newer OS version than the build machine (a binary built on Ubuntu 20.04 runs on 20.04 and later, not 18.04). Use `linux-musl-*` RIDs for Alpine.
- Features incompatible with Native AOT are disabled and throw at run time; an app that publishes with no AOT warnings is expected to behave like the JIT build, one that warns must be tested thoroughly.

## Properties

| Property | Since | Effect |
|---|---|---|
| `PublishAot` | .NET 7 | Native AOT compilation at publish; enables analyzers at build and edit time; sets trimming and switches off features that need dynamic code |
| `IsAotCompatible` | .NET 8 (library TFM `net8.0`+) | Library flag; defaults `IsTrimmable`, `EnableTrimAnalyzer`, `EnableSingleFileAnalyzer`, `EnableAotAnalyzer` to `true`; from .NET 10 also stamps assembly metadata `IsAotCompatible` |
| `IsTrimmable` | .NET 6 | Marks the assembly trimmable and enables trim warnings for it |
| `EnableTrimAnalyzer` | .NET 6 | Roslyn analyzer for a subset of trim warnings, without marking the assembly trimmable |
| `EnableAotAnalyzer` | .NET 8 | Roslyn analyzer for AOT warnings (IL3050 family); needs `net8.0`+ |
| `EnableSingleFileAnalyzer` | .NET 6 | Roslyn analyzer for single-file warnings (IL3000 family) |
| `VerifyReferenceAotCompatibility` | .NET 10 | Warns (IL3058) about referenced assemblies lacking `IsAotCompatible` metadata; opt-in because many compatible libraries predate the metadata |
| `VerifyReferenceTrimCompatibility` | .NET 10 | Warns (IL2125) about referenced assemblies lacking `IsTrimmable` metadata; opt-in |
| `PublishTrimmed` | .NET 6 | Trim self-contained output; turns off trim-incompatible features; in .NET 8+ ASP.NET Core also turns on the request-delegate generator (it does so for `PublishAot` as well) |
| `TrimMode` | .NET 5 | `full` trims all assemblies, `partial` only assemblies opted in (`IsTrimmable` or a `TrimmableAssembly` item). `full` is the default for console apps since .NET 7 and for the Web SDK since .NET 8 |
| `TrimmerSingleWarn` | .NET 6 | `false` expands the single per-assembly warning (IL2104, IL3053) into every detailed warning |
| `InvariantGlobalization` | any | Removes ICU and culture data; the target machine then needs no ICU package |
| `UseSystemResourceKeys` | any | `System.*` exception messages become resource keys: smaller output, terse messages |
| `OptimizationPreference` | any | `Size` or `Speed`; the default blends both |
| `StripSymbols` | any | Unix-like platforms: `false` keeps debug information inside the native binary instead of a separate file |
| `StackTraceSupport` | .NET 8 | `false` removes stack-trace generation (`Environment.StackTrace`, `Exception.ToString`) |
| `StackTraceLineNumberSupport` | .NET 11 | `PublishAot` only: `true` embeds file and line information into stack traces at run time |
| `UseSizeOptimizedLinq` | .NET 10 | Drops LINQ throughput optimizations that add size; defaults to `true` with `PublishAot` |
| `EventSourceSupport` | any | `false` removes EventSource code; the Native AOT targets default it to `false` |
| `IlcTreatWarningsAsErrors` | .NET 7 | Native compiler warnings as errors; defaults to `TreatWarningsAsErrors` |
| `IlcInstructionSet` | any | Instruction sets the native compiler may assume (for example `native` or `x86-x64-v3`): faster code, but the binary may fail on older CPUs. Defined in the Native AOT build targets, not on Microsoft Learn; verify against the SDK in use |
| `IlcFoldIdenticalMethodBodies` | any | Folds methods that compile to identical machine code into one (smaller binary; stack traces and profilers can show the folded twin). Same caveat as `IlcInstructionSet` |

More framework feature switches (`MetricsSupport`, `Http3Support`, `EnableUnsafeBinaryFormatterSerialization`, `XmlResolverIsNetworkingEnabledByDefault` and others) are listed in [trimming-annotations-and-warnings.md](trimming-annotations-and-warnings.md#framework-feature-switches).

## Libraries: IsAotCompatible

Libraries should set `IsAotCompatible`, fix every warning, and prove it with a publish of a small host (see [aot-friendly-patterns.md](aot-friendly-patterns.md#testing-aot-compatibility)).

```xml
<PropertyGroup>
  <TargetFrameworks>netstandard2.0;net8.0;net10.0</TargetFrameworks>
  <IsAotCompatible Condition=" $([MSBuild]::IsTargetFrameworkCompatible('$(TargetFramework)', 'net8.0')) ">true</IsAotCompatible>
</PropertyGroup>
```

- Target `net8.0` or later: AOT analysis warnings do not exist on older TFMs. If the library also targets `netstandard2.0` or `net472`, multi-target and enable the flag only for the `net8.0`-compatible TFMs (the condition above) so consumers on `net8.0`+ get an analyzed build.
- Trim analysis alone needs `net6.0` or later; use the same pattern with `IsTrimmable` and `net6.0`.
- Do not use `SuppressMessage` or `#pragma` for trim and AOT warnings; they are invisible to the trimmer. See [trimming-annotations-and-warnings.md](trimming-annotations-and-warnings.md#unconditionalsuppressmessage).
- Introducing a new trim or AOT warning in a library update is a breaking change for consumers that publish trimmed or AOT.

## Prerequisites

| Build OS | Needs |
|---|---|
| Windows | Visual Studio 2022 or later with the **Desktop development with C++** workload (default components) |
| Ubuntu 18.04+ | `clang` (`sudo apt-get install clang`) |
| Fedora 39+, RHEL 8+ | `clang` (`sudo dnf install clang`) |
| Alpine 3.15+ | `clang` and `build-base` (`sudo apk add clang build-base`) |
| macOS (.NET 8+) | Command Line Tools for Xcode |

- The machine that runs the app needs the same dependencies as a self-contained app, except `libgcc` and `libstdc++` (`libgcc-s1` and `libstdc++6` on Ubuntu). ICU packages are not needed when globalization-invariant mode is on.
- Container builds: install the toolchain in the build stage and publish into a runtime-deps image; the SDK container tooling picks AOT-appropriate base images for `linux-musl-*` ([../runtime/deployment-publishing.md](../runtime/deployment-publishing.md#container-publishing)).

## Cross-compilation

- Cross-OS compilation is not supported (there is no standard way to get a macOS, Windows or Linux native SDK on another OS). Use a VM, WSL or a CI runner for the target OS.
- Cross-architecture builds between `x64` and `arm64` work on Windows, macOS and Linux when the target toolchain is installed.
- Windows: install "VS 2022 C++ ARM64/ARM64EC build tools (Latest)" to target Arm64, or "VS 2022 C++ x64/x86 build tools (Latest)" to target x64.
- macOS: the default Xcode install carries both x64 and arm64 toolchains.
- Linux needs a cross-linker (`clang` can emit for the target), a target-compatible `objcopy` or `strip` when `StripSymbols` is on, and C runtime and zlib object files for the target architecture.
- A glibc to musl switch counts as a platform difference too.

## Supported platforms

| OS | .NET 8 | .NET 9 and later |
|---|---|---|
| Windows | x64, Arm64 | x64, Arm64, x86 |
| Linux | x64, Arm64 | x64, Arm64, Arm |
| macOS | x64, Arm64 | x64, Arm64 |
| iOS, tvOS, MacCatalyst (and simulators) | Experimental | Supported |
| Android | Experimental, no built-in Java interop | Experimental, no built-in Java interop |

## Limitations

- No dynamic loading (`Assembly.LoadFile`, `Assembly.LoadFrom`) and no runtime code generation (`System.Reflection.Emit`).
- No C++/CLI; on Windows no built-in COM (use source-generated COM: [../runtime/interop-native.md](../runtime/interop-native.md#source-generated-com)).
- Trimming rules apply: unbounded reflection breaks; see [trimming-annotations-and-warnings.md](trimming-annotations-and-warnings.md).
- Single-file incompatibilities apply (`Assembly.Location` is empty; use `AppContext.BaseDirectory`).
- `System.Linq.Expressions` always runs in interpreted form: `Expression.Compile()` works but is slower than compiled delegates.
- Generics over struct type arguments get a native instantiation each, all generated at publish; generic virtual and generic instance methods get one per implementing or overriding type. Heavy generic use over value types grows the binary.
- `Type.MakeGenericType` and `MethodInfo.MakeGenericMethod` need native code for the instantiation to exist; the statically visible forms are fine from .NET 9 ([aot-friendly-patterns.md](aot-friendly-patterns.md#intrinsic-patterns-that-do-not-warn)).
- Not every runtime library is fully annotated, so some warnings are not actionable by app authors.
- Diagnostics (debugging, profiling) work with limits; ASP.NET Core supports a subset of features ([aspnetcore-and-hosting-aot.md](aspnetcore-and-hosting-aot.md)).
- Libraries can be published as native shared libraries exposing `[UnmanagedCallersOnly(EntryPoint = "...")]` methods; static libraries are not officially supported and unloading is not supported.
- `BinaryFormatter` is removed from the shared framework and always throws; do not plan around it.

## Size and startup

- Startup and memory gains come from skipping JIT and type loading; ASP.NET Core benchmarks of the template apps show lower size, memory and start time than trimmed and untrimmed JIT runs.
- Set `OptimizationPreference` to `Size` for container and edge targets, to `Speed` for peak throughput; measure both, the default is a deliberate blend.
- `InvariantGlobalization=true` removes ICU and culture data (large) at the cost of culture-aware comparison and formatting ([../runtime/text-strings-regex-globalization.md](../runtime/text-strings-regex-globalization.md)).
- `UseSystemResourceKeys`, `StackTraceSupport=false` and `EventSourceSupport=false` shave size; they reduce diagnosability, so keep stack traces in services you need to debug.
- Every reflection-heavy dependency pulled in grows the binary and adds warnings; review package references before adding them to an AOT app.
- Avoid wide generic instantiation over structs in hot libraries (each instantiation is native code).
- Size analysis: the compiler can emit a native map file (`IlcGenerateMapFile`) and a managed size-statistics file (`IlcGenerateMstatFile`) for external size tools; both are defined in the build targets and undocumented on Learn.
- .NET 11 routes interface dispatch through a shared helper, which reduces the binary size of interface call sites and improves throughput for interface-heavy code.
- Treat startup claims as hypotheses: compare `dotnet publish` outputs with and without `PublishAot` on the real target machine.

## Debug information and stack traces

- Debug information is produced in a separate file: `.dbg` (Linux), `.pdb` (Windows), `.dSYM` folder (macOS). Keep it for debuggers and crash dumps; ship it to a symbol store, not to production.
- Unix-like: `<StripSymbols>false</StripSymbols>` embeds it, at a size cost.
- Stack traces come from the runtime's own metadata, not from the symbol files. `.NET 11` adds `StackTraceLineNumberSupport` (file and line in `Exception.ToString()`); with `StackTraceSupport=false`, APIs that need stack data such as `Assembly.GetCallingAssembly()` throw `NotSupportedException` in .NET 11 and later, and that API works under Native AOT only when stack-trace data is present.

## Additions by release

| Release | Native AOT and trimming |
|---|---|
| .NET 6 | Trimming fully supported; trim analyzer and `IsTrimmable`; per-assembly single warning |
| .NET 7 | Native AOT introduced; `[RequiresDynamicCode]` and IL3050; `TrimMode=full` default for console apps; all assemblies trimmed |
| .NET 8 | ASP.NET Core Native AOT (minimal APIs, gRPC, worker services), `CreateSlimBuilder`; `IsAotCompatible`; macOS support; `StackTraceSupport`; `PublishTrimmed` turns on binding and request-delegate generators; Web SDK `TrimMode=full` |
| .NET 9 | Windows x86 and Linux Arm; iOS-family out of experimental; `MakeGenericType` and `MakeGenericMethod` analyzable patterns; `[FeatureGuard]` and `[FeatureSwitchDefinition]`; SignalR and OpenAPI support trimming and AOT |
| .NET 10 | `IsAotCompatible` and `IsTrimmable` assembly metadata, `VerifyReference*Compatibility`; `UseSizeOptimizedLinq`; `Http3Support` switch; type preinitializer handles `conv.*` and `neg`; Minimal API validation generator; `webapiaot` includes OpenAPI |
| .NET 11 | `StackTraceLineNumberSupport`; faster interface and generic virtual dispatch; `Assembly.GetCallingAssembly()` works with stack data; Runtime Async supports Native AOT; `UseOptimizedPublish` opt-in ([../runtime/deployment-publishing.md](../runtime/deployment-publishing.md#trimming-and-native-aot)); CPU baseline raised ([../runtime/deployment-publishing.md](../runtime/deployment-publishing.md#hardware-baseline-for-net-11)) |

## Sources

- [Native AOT deployment overview](https://learn.microsoft.com/en-us/dotnet/core/deploying/native-aot/)
- [Optimizing AOT deployments](https://learn.microsoft.com/en-us/dotnet/core/deploying/native-aot/optimizing)
- [Native AOT cross-compilation](https://learn.microsoft.com/en-us/dotnet/core/deploying/native-aot/cross-compile)
- [Building native libraries](https://learn.microsoft.com/en-us/dotnet/core/deploying/native-aot/libraries)
- [IL3058: referenced assembly is not annotated for AOT compatibility](https://learn.microsoft.com/en-us/dotnet/core/deploying/native-aot/warnings/il3058)
- [Trim self-contained applications](https://learn.microsoft.com/en-us/dotnet/core/deploying/trimming/trim-self-contained)
- [Trimming options](https://learn.microsoft.com/en-us/dotnet/core/deploying/trimming/trimming-options)
- [Prepare .NET libraries for trimming](https://learn.microsoft.com/en-us/dotnet/core/deploying/trimming/prepare-libraries-for-trimming)
- [Breaking change: all assemblies trimmed by default (.NET 7)](https://learn.microsoft.com/en-us/dotnet/core/compatibility/deployment/7.0/trim-all-assemblies)
- [Breaking change: TrimMode defaults to full for Web SDK projects (.NET 8)](https://learn.microsoft.com/en-us/dotnet/core/compatibility/aspnet-core/8.0/trimmode-full)
- [What's new in the .NET 10 runtime](https://learn.microsoft.com/en-us/dotnet/core/whats-new/dotnet-10/runtime)
- [What's new in the .NET 11 runtime](https://learn.microsoft.com/en-us/dotnet/core/whats-new/dotnet-11/runtime)
- [Native AOT build targets in dotnet/runtime](https://github.com/dotnet/runtime/blob/main/src/coreclr/nativeaot/BuildIntegration/Microsoft.NETCore.Native.targets)

Verified against .NET SDK 11.0.100 documentation (C# 15, .NET 11) on 2026-12-02.
