# .NET Upgrade Checklists

Upgrade checklists for .NET 8 to .NET 10 (LTS to LTS) and .NET 10 to .NET 11, with the breaking changes that most often bite and a verification list.
Applies to: .NET 8–11, C# 12–15, ASP.NET Core 8–11

## Contents

- [Choose the path](#choose-the-path)
- [Tooling status](#tooling-status)
- [Checklist: .NET 8 to .NET 10](#checklist-net-8-to-net-10)
- [Breaking changes, .NET 9 and .NET 10](#breaking-changes-net-9-and-net-10)
- [Checklist: .NET 10 to .NET 11](#checklist-net-10-to-net-11)
- [Breaking changes, .NET 11](#breaking-changes-net-11)
- [Container images](#container-images)
- [Analyzer and warning waves](#analyzer-and-warning-waves)
- [Test platform changes](#test-platform-changes)
- [Verification checklist](#verification-checklist)
- [Sources](#sources)

This skill never runs `dotnet build`, `dotnet test` or `dotnet publish`; the commands below are for the user (or the
`msbuild` skill's gated runner, if installed). Release dates and support status:
[../runtime/versions.md](../runtime/versions.md). Obsolete and removed APIs: [../deprecations.md](../deprecations.md).

## Choose the path

| From | To | Guidance |
|---|---|---|
| .NET 8 | .NET 10 (LTS) | The default move. .NET 8 left support on 2026-11-10; go straight to 10, but read the .NET 9 and the .NET 10 breaking-change lists together: the 9 changes still apply |
| .NET 9 | .NET 10 (LTS) | .NET 9 also left support on 2026-11-10; read the .NET 10 list |
| .NET 10 | .NET 11 (STS) | Only when a .NET 11 API, runtime or C# 15 feature is needed; otherwise stay on the LTS. Check the support policy page for the end date |
| .NET 6 or 7 | .NET 10 | Out of support; upgrade in one hop only after reading the 8, 9 and 10 lists |

- Library authors: keep `net8.0` or `netstandard2.0` targets only while consumers need them; add `net10.0`
  ([../runtime/versions.md](../runtime/versions.md#multi-targeting)).
- Upgrade the SDK and the target framework in separate commits so a failure points at one cause.

## Tooling status

| Tool | Status | Use |
|---|---|---|
| .NET Upgrade Assistant (Visual Studio extension and `upgrade-assistant` CLI) | Officially deprecated by Microsoft; no longer actively developed | Only when the replacement is not an option |
| GitHub Copilot modernization chat agent | The documented replacement; included with Visual Studio 2026 and Visual Studio 2022 17.14.16 or later | Plans, edits and commits each step; review every change |
| `dotnet` CLI | No built-in upgrade command | `dotnet package list --outdated`, `--vulnerable`, `--deprecated`, `dotnet format`, analyzers |
| Community tools (for example `dotnet-bumper`) | Third party, experimental | Optional; review the diff |
| This checklist | Manual, repeatable | Works in any editor and in CI |

Whatever tool edits the code, the verification list at the end still applies.

## Checklist: .NET 8 to .NET 10

1. **Baseline.** On the current target, record the build warnings and the test results (user commands:
   `dotnet build -c Release`, `dotnet test`). Do not start from a red tree.
2. **SDK.** Install SDK 10.0.100 or later. Pin it per repository:
   ```json
   {
     "sdk": { "version": "10.0.100", "rollForward": "latestFeature", "allowPrerelease": false },
     "test": { "runner": "Microsoft.Testing.Platform" }
   }
   ```
   Omit the `test` section until the test projects are ready for MTP ([Test platform changes](#test-platform-changes)).
   Details: [../runtime/sdk-tooling-testing.md](../runtime/sdk-tooling-testing.md#sdk-versions-and-globaljson).
3. **Target framework.** Change `net8.0` to `net10.0` in `Directory.Build.props` or each project; keep multi-targets
   deliberate. Leave `LangVersion` unset: the default follows the target (C# 12 on `net8.0`, C# 14 on `net10.0`).
4. **Language effects (C# 13 and 14).**
   - Overload resolution prefers span overloads in more places (`params ReadOnlySpan<T>`, built-in span conversions):
     recompile and watch for changed binding, especially in expression trees
     ([breaking change](https://learn.microsoft.com/en-us/dotnet/core/compatibility/core-libraries/10.0/csharp-overload-resolution)).
   - `field` is a contextual keyword inside property accessors in C# 14: a member or local named `field` there needs
     `@field` or `this.field`. `extension` blocks and the `System.Threading.Lock` `lock` pattern are new in C# 14 and
     C# 13. Feature index: [../language/versions.md](../language/versions.md).
5. **Packages.** Move `Microsoft.Extensions.*`, ASP.NET Core and EF Core packages to the 10.x line; update third-party
   packages to versions that list `net10.0` support (`dotnet package list --outdated`).
   - Remove a direct `System.Linq.Async` reference, or upgrade it to 7.0.0; `System.Linq.AsyncEnumerable` is now in the
     core libraries and causes ambiguity errors otherwise
     ([breaking change](https://learn.microsoft.com/en-us/dotnet/core/compatibility/core-libraries/10.0/asyncenumerable)).
   - A `PackageReference` without a version is an error under the .NET 10 SDK; NU1510 flags references the framework
     already provides ([../runtime/sdk-tooling-testing.md](../runtime/sdk-tooling-testing.md#nuget-audit-and-package-hygiene)).
   - NuGet audit now covers transitive packages for `net10.0` targets, so new `NU1901` to `NU1904` warnings appear.
   - Refresh lock files once: `dotnet restore --force-evaluate`.
6. **Breaking changes.** Walk [the table below](#breaking-changes-net-9-and-net-10) and the ASP.NET Core lists
   ([../aspnetcore/versions.md](../aspnetcore/versions.md#notable-breaking-changes),
   [aspnetcore-modernization.md](aspnetcore-modernization.md#aspnet-core-breaking-changes-8-to-11)).
7. **EF Core.** Upgrade to EF Core 10 with the provider package; read its breaking-changes page and regenerate
   migrations only if the model snapshot changes ([../efcore/versions.md](../efcore/versions.md)).
8. **Containers and CI.** Update base images and CI images ([Container images](#container-images)); install the 10 SDK
   on build agents.
9. **Warnings.** Introduce new analyzer rules in waves ([Analyzer and warning waves](#analyzer-and-warning-waves)).
10. **Verify** with the [verification checklist](#verification-checklist), then remove temporary `NoWarn` entries.

## Breaking changes, .NET 9 and .NET 10

Only the changes that commonly affect applications; Microsoft states each list is not exhaustive. Pages are under
`https://learn.microsoft.com/en-us/dotnet/core/compatibility/` (list pages: [.NET 9](https://learn.microsoft.com/en-us/dotnet/core/compatibility/9.0),
[.NET 10](https://learn.microsoft.com/en-us/dotnet/core/compatibility/10.0)).

| Area | Change | Release | Action |
|---|---|---|---|
| Serialization | `BinaryFormatter` always throws | 9 | Replace with `System.Text.Json` or another safe serializer ([../deprecations.md](../deprecations.md)) |
| Serialization | `System.Text.Json` validates property-name conflicts | 10 | Fix duplicate JSON names across members and naming policies |
| Cryptography | Some `X509Certificate2` and `X509Certificate` constructors are obsolete | 9 | Load with `X509CertificateLoader` |
| Cryptography | OpenSSL 1.1.1 or later required on Unix | 10 | Update base images and hosts |
| Networking | `HttpClientFactory` uses `SocketsHttpHandler` as the primary handler and redacts header values in logs | 9 | Re-check handler customizations; opt in per header if values are needed |
| Networking | HTTP/3 disabled by default with `PublishTrimmed` | 10 | Set the feature switch if trimmed apps need it |
| Hosting | `BackgroundService` runs all of `ExecuteAsync` on a background thread | 10 | Move startup-blocking work to the constructor, `StartAsync` or `IHostedLifecycleService` |
| Hosting | `HostBuilder` enables `ValidateScopes` and `ValidateOnBuild` in Development | 9 | Fix captive dependencies and missing registrations surfaced at startup |
| Configuration | Null values are preserved in configuration | 10 | Review code that assumed null became empty or was skipped |
| Dependency injection | `FromKeyedServicesAttribute` no longer injects a non-keyed parameter | 9 | Register the keyed service explicitly |
| Core libraries | `params` span overloads preferred; C# 14 span overload resolution | 9, 10 | Recompile; cast arguments or call static methods explicitly where binding changed |
| Core libraries | `System.Linq.AsyncEnumerable` is in the core libraries | 10 | Remove the community package ([step 5](#checklist-net-8-to-net-10)); `SelectAwait` becomes `Select` |
| Core libraries | The runtime no longer installs a default `SIGTERM` handler | 10 | Hosts using `UseConsoleLifetime` are unaffected; plain `Main` apps register `PosixSignalRegistration` |
| Core libraries | Default trace context propagator is W3C; `ActivitySource` sampling behavior changed | 10 | Check cross-service tracing and sampling expectations |
| Core libraries | `String.Trim(params ReadOnlySpan<char>)` overload removed; new integer `TimeSpan.From*` overloads | 9 | Recompile; use explicit types for ambiguous calls |
| SDK | `dotnet restore` audits transitive packages; `dotnet package list` performs a restore | 10 | Expect new audit warnings; adjust CI timing |
| SDK | `dotnet new sln` creates `.slnx` by default; `--interactive` defaults to true in terminals | 10 | Pass `--interactive false` in CI; keep `.sln` only where tools need it |
| SDK | Terminal Logger is the default console logger | 9 | Use `--tl:off` or `-bl` for log parsing |
| SDK | Code coverage `EnableDynamicNativeInstrumentation` defaults to false | 10 | Set it explicitly if native coverage is required |
| Containers | Container images no longer install `zlib` | 9 | Install it in a custom image if native code needs it |
| Containers | Default tags use Ubuntu; no Debian images for .NET 10 | 10 | [Container images](#container-images) |

## Checklist: .NET 10 to .NET 11

1. **Decide.** .NET 11 is STS (GA 2026-11-10). Stay on .NET 10 unless a .NET 11 feature is needed; the C# 15 features
   (unions, `closed` hierarchies) and runtime-async need `net11.0` and SDK 11.0.100
   ([../language/versions.md](../language/versions.md)).
2. **SDK and target.** Install SDK 11.0.100; set `net11.0`. C# 15 becomes the default for `net11.0`. Never set C# 15
   on `net10.0`: Microsoft does not support it. `DOTNET_TEST_RUNNER` can select the test runner per process.
3. **Packages.** Move `Microsoft.Extensions.*`, ASP.NET Core and EF Core packages to the 11.x line.
   - Nine `Microsoft.Extensions.*` libraries (caching, configuration, dependency injection, diagnostics, file providers,
     hosting and logging abstractions, options, primitives) are now in the shared framework: remove explicit
     `PackageReference`s when targeting only `net11.0` (NU1510); multi-targeted projects keep them for older targets
     ([breaking change](https://learn.microsoft.com/en-us/dotnet/core/compatibility/extensions/11/extensions-in-shared-framework)).
     Recompile dependent libraries against the 11 reference assemblies to avoid `MissingMethodException`.
   - SqlClient Active Directory authentication moved to a separate package (ASP.NET Core 11 list); check data access
     projects that use Entra authentication.
4. **Breaking changes.** Walk [the table below](#breaking-changes-net-11) and the ASP.NET Core 11 list.
5. **Container and CI.** New SDK images; `VSTEST_ARTIFACTS_BASE_DIRECTORY` for VSTest in containers
   ([Test platform changes](#test-platform-changes)); hardware baseline raised for ReadyToRun and the JIT
   ([../runtime/deployment-publishing.md](../runtime/deployment-publishing.md#hardware-baseline-for-net-11)).
6. **Verify** with the [verification checklist](#verification-checklist).

## Breaking changes, .NET 11

List page: [Breaking changes in .NET 11](https://learn.microsoft.com/en-us/dotnet/core/compatibility/11) (a work in
progress). ASP.NET Core 11 changes: [aspnetcore-modernization.md](aspnetcore-modernization.md#aspnet-core-breaking-changes-8-to-11).

| Area | Change | Action |
|---|---|---|
| Hosting | `IHost.RunAsync`, `StopAsync` and `WaitForShutdownAsync` throw when a `BackgroundService` fails with `StopHost` | The process now exits non-zero on a service failure; wrap in `try`/`catch` only if the old exit code is required |
| Dependency injection | Scope and root-provider disposal attempts every service and aggregates failures into an `AggregateException` | Make `Dispose` and `DisposeAsync` non-throwing; handle `AggregateException` where disposal errors are caught |
| Configuration | Empty strings in chained configuration override earlier providers; `FileConfigurationProvider` reload and `OnLoadException` changes | Review layered configuration that relied on empty values being skipped |
| Options | The options validation generator reports SYSLIB1205 for explicit `Validate` implementations | Fix the validator declarations |
| Core libraries | Named mutexes default to user scope on Unix (also shipped in servicing releases 8.0.32, 9.0.21 and 10.0.13) | For cross-user mutexes pass `NamedWaitHandleOptions.None` to a `Mutex` constructor that takes `NamedWaitHandleOptions` (.NET 10 and later), or set the `System.Threading.Mutex.UnsafeDefaultMutexScopeGlobal` runtime option |
| Core libraries | `Math.Round`, decimal and `BigInteger` floating-point conversions are correctly rounded; `Complex` special values follow C23 Annex G | Re-run numeric tests; update expected values |
| Core libraries | `DateOnly` and `TimeOnly` `TryParse` methods throw for invalid input; TAR checksums and ZIP CRC32 are validated on read; `ZipArchive.CreateAsync` loads entries eagerly | Adjust error handling around archive and parse code |
| Core libraries | `Environment.GetCommandLineArgs()[0]` preserves the apphost invocation name | Use `Environment.ProcessPath` for the executable path |
| JIT | Floating-point conversions to small integral types saturate; minimum hardware requirements raised | Re-test numeric edge cases; check the CPU baseline of target hosts |
| Networking | `Uri` parsing and `UriBuilder` validation changes; server-side `SslStream` AIA downloads disabled; `HttpClient` high-cardinality metrics use observable counters | Re-test URL handling and certificate chains; check dashboards that read the metrics |
| Cryptography | DSA removed on macOS; HKDF on Windows uses CNG; Linux AIA fetching limited to two per chain build | Check platform-specific crypto paths |
| Interop | Native AOT rejects non-blittable `UnmanagedCallersOnly` signatures; native library outputs use the `lib` prefix on Unix | Fix signatures; update packaging scripts |
| SDK | `dnx` scripts bypass `global.json`; NuGet locks directory moved on Linux; restore does not search the global packages folder for a higher version; template packages verify signatures; container runtime selection prefers platform-native tools | Review CI scripts and caches |
| Deployment | `configProperties` in `.runtimeconfig.dev.json` override `.runtimeconfig.json` | Check local run configuration |
| Obsolete APIs | Obsoletions with non-default diagnostic IDs | [../deprecations.md](../deprecations.md), [../diagnostics/platform-syslib-asp-il.md](../diagnostics/platform-syslib-asp-il.md) |

Each row links from the list page above; mobile and MAUI changes (CoreCLR replaces Mono, Android API level 24) are outside
this skill.

## Container images

| Change | Release | Action |
|---|---|---|
| Default tags such as `mcr.microsoft.com/dotnet/sdk:10.0` use Ubuntu 24.04 (`-noble`); Debian images are not shipped for .NET 10 | 10 | Test on Ubuntu; for Debian, build and maintain a custom image |
| Images no longer install `zlib` | 9 | Add it explicitly if native code needs it |
| Rootless `app` user is the default in Microsoft images | 8 | Keep data directories writable by that user |
| Alpine and chiseled variants are selected with `ContainerFamily` or the `-alpine` tags; musl RIDs for Alpine | 8+ | Use `linux-musl-*` RIDs ([../runtime/deployment-publishing.md](../runtime/deployment-publishing.md#container-publishing)) |
| SDK container publishing needs no `EnableSdkContainerSupport` for console apps | 10 | Remove the property |
| `VSTEST_ARTIFACTS_BASE_DIRECTORY` needed for VSTest in custom containers (set in the official SDK images) | SDK 8.0.134 and 8.0.428, 9.0.124 and 9.0.321, 10.0.115 and 10.0.404, 11.0.100, and later | Set it to a writable directory such as `/tmp` |

```dockerfile
FROM mcr.microsoft.com/dotnet/sdk:10.0 AS build
# restore, publish ...
FROM mcr.microsoft.com/dotnet/aspnet:10.0 AS final
```

## Analyzer and warning waves

Raising the target raises the default analysis level (`AnalysisLevel` `latest`), so new rules appear all at once.

1. Before the bump, pin the rule set to the old release (`<AnalysisLevel>8.0</AnalysisLevel>` or the current value) so the
   target change alone adds no warnings.
2. After the build is green, move to `latest` (or `10.0`, `11.0`) and triage new warnings by category; fix quickly, suppress
   rarely with a scoped `#pragma` and a reason.
3. Gate with `TreatWarningsAsErrors` only after the baseline is clean; use `WarningsAsErrors` for a short list first.
4. New diagnostics to expect: `ASPDEPR004` and `ASPDEPR008` (`WebHostBuilder`, `WebHost`; `.NET 10`), `NU1510`, `NU1901` to
   `NU1904`, `SYSLIB` obsoletions per release, `CA1873` (expensive logging arguments). Codes and fixes:
   [../diagnostics/analyzers-ca-ide.md](../diagnostics/analyzers-ca-ide.md), [../diagnostics/platform-syslib-asp-il.md](../diagnostics/platform-syslib-asp-il.md),
   [../diagnostics/compiler-cs.md](../diagnostics/compiler-cs.md).
5. Run `dotnet format --verify-no-changes` in CI so style rules stay mechanical
   ([../runtime/sdk-tooling-testing.md](../runtime/sdk-tooling-testing.md#analyzers-and-code-style)).

## Test platform changes

| Change | Release | Action |
|---|---|---|
| `dotnet test` runs Microsoft.Testing.Platform natively when `global.json` has `"test": { "runner": "Microsoft.Testing.Platform" }` | SDK 10 | Opt in per repository; remove `TestingPlatformDotnetTestSupport` and the extra `--` |
| `DOTNET_TEST_RUNNER` selects the runner for one process and overrides `global.json` | SDK 11 | Use for experiments and CI switches |
| MTP-mode argument forms: `--project`, `--solution`, `--test-modules` replace positional paths; a run with zero tests exits with code 8 | SDK 10 | Update scripts; use `--ignore-exit-code 8` deliberately |
| xUnit.net v3 is the MTP-capable xUnit line; filters are `--filter-*` switches | xUnit 3.x, 4.x | [../testing-recipes.md](../testing-recipes.md#a-xunit-v3-test-project-on-microsofttestingplatform) |
| Coverage under MTP uses `Microsoft.Testing.Extensions.CodeCoverage`; keep it on the same release line as the platform | MTP | [../testing-recipes.md](../testing-recipes.md#f-code-coverage) |
| `Microsoft.NET.Test.Sdk` and VSTest no longer bring `Newtonsoft.Json` | SDK 11 | Add an explicit `Newtonsoft.Json` reference to test projects that use it |
| `EnableDynamicNativeInstrumentation` defaults to false for code coverage | SDK 10 | Set it if native code coverage is needed |

- MTP supports the latest released version only; update the platform and its extensions together.
- Migration guide: [Migrate from VSTest to MTP](https://learn.microsoft.com/en-us/dotnet/core/testing/migrating-vstest-microsoft-testing-platform).
  Details: [../runtime/sdk-tooling-testing.md](../runtime/sdk-tooling-testing.md#test-platforms).

## Verification checklist

Commands for the user or CI, in order:

```bash
dotnet --list-sdks                                          # the pinned SDK is installed
dotnet restore --force-evaluate                             # refresh lock files after the bump
dotnet build -c Release -warnaserror                        # no new warnings (after the baseline is clean)
dotnet test --no-build -c Release                           # unit tests
dotnet package list --vulnerable --include-transitive       # advisories
dotnet package list --deprecated                            # deprecated packages
dotnet format --verify-no-changes                           # style gate
dotnet publish -c Release                                   # the real publish path; run the output
```

- [ ] Every project targets the intended framework; no stray `net8.0` references remain in tests, tools or Docker files
- [ ] Build is warning-free or the new warnings are triaged and recorded
- [ ] Unit and integration tests pass on the new target, including container-backed tests
- [ ] The app starts and shuts down cleanly (`SIGTERM` handled by the host; `BackgroundService` failures surface)
- [ ] Serialization, configuration and caching behavior spot-checked against the breaking-change tables
- [ ] EF Core migrations: no unintended model changes (`dotnet ef migrations has-pending-model-changes`)
- [ ] Native AOT or trimmed apps published and smoke-tested ([../testing-recipes.md](../testing-recipes.md#h-test-native-aot-compatibility))
- [ ] Container image builds, starts as the non-root user, and passes a health check
- [ ] Telemetry (trace propagation, metrics names) and dashboards still work
- [ ] CI images, build agents and `global.json` agree on the SDK; docs and the README state the new minimum

## Sources

- [Breaking changes in .NET 9](https://learn.microsoft.com/en-us/dotnet/core/compatibility/9.0)
- [Breaking changes in .NET 10](https://learn.microsoft.com/en-us/dotnet/core/compatibility/10.0)
- [Breaking changes in .NET 11](https://learn.microsoft.com/en-us/dotnet/core/compatibility/11)
- [Default .NET container tags now use Ubuntu](https://learn.microsoft.com/en-us/dotnet/core/compatibility/containers/10.0/default-images-use-ubuntu)
- [BackgroundService runs all of ExecuteAsync as a Task](https://learn.microsoft.com/en-us/dotnet/core/compatibility/extensions/10.0/backgroundservice-executeasync-task)
- [System.Linq.AsyncEnumerable in .NET 10](https://learn.microsoft.com/en-us/dotnet/core/compatibility/core-libraries/10.0/asyncenumerable)
- [Runtime no longer provides a default termination signal handler](https://learn.microsoft.com/en-us/dotnet/core/compatibility/core-libraries/10.0/sigterm-signal-handler)
- [IHost.RunAsync and StopAsync throw when a BackgroundService fails](https://learn.microsoft.com/en-us/dotnet/core/compatibility/extensions/11/ihost-runasync-stopasync-throw-backgroundservice-failure)
- [Dependency injection scope disposal aggregates exceptions](https://learn.microsoft.com/en-us/dotnet/core/compatibility/extensions/11/dependency-injection-disposal-exceptions)
- [Some Microsoft.Extensions packages included in the shared framework](https://learn.microsoft.com/en-us/dotnet/core/compatibility/extensions/11/extensions-in-shared-framework)
- [VSTest removes the Newtonsoft.Json dependency](https://learn.microsoft.com/en-us/dotnet/core/compatibility/sdk/11/vstest-removes-newtonsoft-json)
- [dotnet test needs a writable VSTest artifacts base directory in containers](https://learn.microsoft.com/en-us/dotnet/core/compatibility/containers/11/vstest-artifacts-base-directory)
- [.NET Upgrade Assistant overview (deprecation notice)](https://learn.microsoft.com/en-us/dotnet/core/porting/upgrade-assistant-overview)
- [Testing with dotnet test](https://learn.microsoft.com/en-us/dotnet/core/testing/unit-testing-with-dotnet-test)
- [.NET support policy](https://dotnet.microsoft.com/platform/support/policy/dotnet-core)

Verified against .NET SDK 11.0.100 documentation (C# 15, .NET 11) on 2026-12-02.
