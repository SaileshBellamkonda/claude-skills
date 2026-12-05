# WebAssembly AOT Compilation and Trimming

Ahead-of-time compilation for Blazor WebAssembly, the IL trimmer, trim pitfalls, globalization data, native
dependencies, and where Native AOT does and does not apply.
Applies to: .NET 8–10 (standalone Blazor WebAssembly and the `.Client` project of a Blazor Web App).

## Contents

- [Execution modes](#execution-modes)
- [Adding packages](#adding-packages)
- [Build tools workload](#build-tools-workload)
- [AOT compilation](#aot-compilation)
- [IL trimming](#il-trimming)
- [Common trim pitfalls](#common-trim-pitfalls)
- [Globalization and size properties](#globalization-and-size-properties)
- [Native dependencies](#native-dependencies)
- [Native AOT (PublishAot) support](#native-aot-publishaot-support)
- [What .NET 10 changed](#what-net-10-changed)
- [Sources](#sources)

## Execution modes

| Mode | What runs | Trade-off |
|---|---|---|
| Default (interpreted) | IL interpreter implemented in WebAssembly, with partial JIT support informally called the *jiterpreter* (`.NET 8+`) | smallest download, slowest for CPU-heavy code |
| AOT (`RunAOTCompilation`) | managed code compiled to WebAssembly at publish | faster at runtime, about **2x** larger download |
| IL trimming | unused IL removed at publish | smaller download; breaks reflection if used carelessly |

- Interpreted code is generally slower than server-side JIT; most UI work is fine. CPU-bound work (parsing, image or
  data processing, heavy loops) benefits from AOT.
- AOT and trimming apply to the browser-hosted code only: standalone WebAssembly, or `.Client` of a Blazor Web App.
  Server-rendered components are ordinary server code.
- Interactive Server needs none of this; prefer `InteractiveAuto` to hide the cold start of a large bundle
  ([performance.md](performance.md)).

## Adding packages

Framework packages for the browser project (`Microsoft.AspNetCore.Components.WebAssembly.*`) are versioned with .NET
(10.0.x targets `net10.0`). Add them with `dotnet add package <id> --version <version>`, the version's major matching
the target framework (a `net9.0` project takes `9.0.x`). Without `--version` the newest version is chosen, which can
belong to a later .NET release than the project targets.

## Build tools workload

AOT, runtime relinking and native dependencies need the Emscripten-based workload:

```text
dotnet workload install wasm-tools
```

(Visual Studio: ".NET WebAssembly build tools".) Workloads are per SDK:

| SDK | Targeting | Workload |
|---|---|---|
| .NET 10 SDK | net10.0 | `wasm-tools` |
| .NET 10 SDK | net9.0 / net8.0 | `wasm-tools-net9` / `wasm-tools-net8` |
| .NET 9 SDK | net9.0 / net8.0 | `wasm-tools` / `wasm-tools-net8` |
| .NET 8 SDK | net8.0 | `wasm-tools` |

- `.NET 10` did not remove the requirement. On Linux, Python must be on `PATH`.
- Tools only run at publish; `dotnet run` and Debug builds stay interpreted.

## AOT compilation

```xml
<PropertyGroup>
  <RunAOTCompilation>true</RunAOTCompilation>
  <WasmStripILAfterAOT>true</WasmStripILAfterAOT>
</PropertyGroup>
```

Then publish in Release: `dotnet publish -c Release`.

- Runs **only at publish** (never in development): it takes minutes or longer, and Release publish also runs IL trimming.
- Size: most AOT apps are about twice the IL-only size, because more code is needed and AOT does not trim managed DLLs
  (Blazor needs them for reflection metadata). It trades load time for runtime speed.
- `WasmStripILAfterAOT` (`.NET 8+`, needs `RunAOTCompilation`) removes IL of AOT-compiled methods and shrinks
  `_framework`; some methods cannot be stripped because the interpreter still needs them. Set it to `false` if the app
  breaks.
- Blazor Web App: put the properties in the `.Client` project file.
- `WasmEnableExceptionHandling` is on by default since `.NET 8`; `WasmEnableSIMD` is on by default since `.NET 8`
  (set `false` for browsers without SIMD).
- `EmccMaximumHeapSize` defaults to 2,147,483,648 bytes; lower it for mobile Safari.
- Measure: AOT helps hot loops, not DOM-bound UI. Compare startup and bundle size before and after.
- Edge's enhanced-security mode can slow the interpreter; users can add a site exception.

## IL trimming

- Runs on **publish** (Release) for WebAssembly and for the `.Client` project of a Blazor Web App.
- Default granularity is `partial`: only the core framework libraries and libraries that opted in are trimmed. Full
  trimming is not supported.
- Class libraries opt in with `<IsTrimmable>true</IsTrimmable>`.
- Surface reflection warnings with `<SuppressTrimAnalysisWarnings>false</SuppressTrimAnalysisWarnings>`; disable trimming
  entirely with `<PublishTrimmed>false</PublishTrimmed>` (diagnosis only; it increases size).
- Options and their semantics are in the .NET trimming options article linked in Sources; the Blazor page covers only the
  items above plus root descriptors.

Keep a type, member or whole assembly the trimmer cannot see being used:

```csharp
[DynamicDependency(DynamicallyAccessedMemberTypes.PublicConstructors, typeof(Tuple<string, string>))]
private static void KeepTuple()
{
}
```

```xml
<ItemGroup>
  <TrimmerRootDescriptor Include="$(MSBuildThisFileDirectory)ILLink.Descriptors.xml" />
</ItemGroup>
```

```xml
<!-- ILLink.Descriptors.xml -->
<linker>
  <assembly fullname="System.Private.CoreLib">
    <type fullname="System.Tuple`2" preserve="all" />
  </assembly>
</linker>
```

Order of preference from the docs: use custom types (never trimmed), then `[DynamicDependency]`, then a root descriptor.
(`.NET 8` also documents `<_ExtraTrimmerArgs>--keep-metadata parametername</_ExtraTrimmerArgs>` for that parameter-name
case.)

## Common trim pitfalls

| Pitfall | Symptom | Fix |
|---|---|---|
| Reflection-based `System.Text.Json` on framework types | `NotSupportedException` such as `ConstructorContainsNullParameterNames` for `Tuple<string,string>` | DTOs you own, or source-generated `JsonSerializerContext`, or `[DynamicDependency]` |
| JS interop serialization | same errors at the interop boundary (Blazor JSON interop always uses reflection, even with source generation) | custom types; test the published build |
| `[JSInvokable]` instance methods | not found at runtime | runtime relinking trims instance JS-invokable methods unless preserved; keep them referenced, or use static methods |
| Types resolved by name (`Type.GetType`, `DynamicComponent`, plugin loading, DI by reflection) | missing type or constructor | root descriptor or `[DynamicallyAccessedMembers]` annotations |
| `[PersistentState]` and persistent services (`.NET 10`) | state not restored | public properties are required; default JSON serialization is not trimmer safe, preserve the types |
| Form validation (`.NET 10`) | nested objects not validated | the source-generated validation system is AOT friendly: `AddValidation()`, `[ValidatableType]` ([forms-binding-validation.md](forms-binding-validation.md)) |
| Works in Debug, fails when published | trimming only runs on publish | test the published output frequently (`dotnet publish -c Release` then serve `wwwroot`) |

- Treat every trim or AOT warning in your own code as a likely runtime bug; do not blanket-suppress.
- Prefer System.Text.Json source generation for API payloads and `Microsoft.Extensions.*` APIs that are trim annotated.
- Reflection-heavy libraries (some mappers, serializers, ORMs) usually need roots or replacement.

## Globalization and size properties

| Property | Effect |
|---|---|
| `<InvariantGlobalization>true</InvariantGlobalization>` | drops ICU data and culture behavior (equivalent: runtimeconfig `System.Globalization.Invariant`, env `DOTNET_SYSTEM_GLOBALIZATION_INVARIANT`) |
| `<BlazorWebAssemblyLoadAllGlobalizationData>true</BlazorWebAssemblyLoadAllGlobalizationData>` | load every culture's data instead of the subset for the app's culture |
| `<BlazorIcuDataFileName>icudt_no_CJK.dat</BlazorIcuDataFileName>` | pick one ICU file: `icudt.dat` (full), `icudt_EFIGS.dat`, `icudt_CJK.dat`, `icudt_no_CJK.dat`; default depends on the app culture (en-US gets EFIGS, zh-CN gets CJK) |
| `<InvariantTimezone>true</InvariantTimezone>` | `.NET 8+`; trims time zone code and data (remove `BlazorEnableTimeZoneSupport`, which overrides it) |
| `<WasmEnableWebcil>false</WasmEnableWebcil>` | assemblies ship as `.wasm` Webcil files by default (`.NET 8+`); `false` reverts to `.dll` |
| `<CompressionEnabled>false</CompressionEnabled>` | disables Brotli/gzip made at publish (`.NET 8+`) |
| `<WasmEnableSIMD>false</WasmEnableSIMD>` | for browsers without SIMD |

- By default a data subset covering the app's culture is loaded; invariant globalization gives the largest size win and
  makes runtime relinking most effective. Check culture-sensitive code (formatting, sorting, casing) before turning it on.
- Runtime relinking (automatic on Release publish with `wasm-tools`) trims unused parts of `dotnet.wasm`; the win is
  largest with globalization disabled.

## Native dependencies

```xml
<ItemGroup>
  <NativeFileReference Include="Test.c" />
</ItemGroup>
```

```csharp
[DllImport("Test")]
private static extern int Add(int a, int b);
```

- Inputs: `.c` sources, or prebuilt `.o`, `.a`, `.bc`, `.wasm` (prebuilt files must match the runtime's Emscripten version).
  Compiled and linked into `dotnet.wasm`; needs `wasm-tools`.
- Managed callbacks from native code use `[UnmanagedCallersOnly]` static methods with `IntPtr` signatures.
- NuGet packages ship natives under `browser-wasm` with a `.props` adding `NativeFileReference`.
- MSBuild property documentation for this area is incomplete upstream; check the runtime repo's WebAssembly targets.

## Native AOT (PublishAot) support

`<PublishAot>true</PublishAot>` (ASP.NET Core Native AOT) is a different feature from WebAssembly AOT. Status from the
ASP.NET Core Native AOT support table (the same in `.NET 9` and `.NET 10`):

| Status | Features |
|---|---|
| Supported | gRPC, CORS, HealthChecks, HttpLogging, JWT authentication, Localization, OutputCaching, RateLimiting, RequestDecompression, ResponseCaching, ResponseCompression, Rewrite, StaticFiles, WebSockets |
| Partial | Minimal APIs, SignalR (`SignalR` moved from not supported to partial after `.NET 8`) |
| Not supported | **Blazor Server**, **MVC**, OData, other authentication, Session, Spa |

- Razor Pages and Razor components rendered on the server are not in the supported list. Do not publish a Blazor Web
  App (server project), Razor Pages or MVC app with `PublishAot`.
- Blazor WebAssembly's "AOT" is `RunAOTCompilation` (above), not `PublishAot`.
- App types supported for Native AOT: Minimal APIs, gRPC, worker services. The `webapiaot` template uses
  `WebApplication.CreateSlimBuilder` and requires System.Text.Json source generation; `.NET 10`'s template includes
  `Microsoft.AspNetCore.OpenApi` by default (`--no-openapi` to drop it).
- A Blazor Web App can still call a Native AOT API as a separate service.

## What .NET 10 changed

- `blazor.boot.json` is gone: the boot config is inlined in `dotnet.js` with a fingerprinted manifest; tooling that read
  the file must change. `BlazorCacheBootResources` is removed. Details: [performance.md](performance.md).
- Standalone fingerprinting is opt-in (`OverrideHtmlAssetPlaceholders`); `WasmApplicationEnvironmentName` sets the
  environment (the `Blazor-Environment` header no longer does).
- `WasmBundlerFriendlyBootConfig` produces bundler-friendly output at publish (not directly runnable).
- `HttpClient` response streaming is on by default (`WasmEnableStreamingResponse`).
- Browser diagnostics and profilers: `EnableDiagnostics`, `WasmProfilers` and console helpers (needs `wasm-tools`; never
  ship enabled). `WasmEnableHotReload` is on by default for the `Debug` configuration.
- Validation source generator and `[PersistentState]` are trim aware; see the pitfall table.
- No change to the AOT enablement (`RunAOTCompilation`) or to the partial trim default.

## Sources

- https://learn.microsoft.com/en-us/aspnet/core/blazor/webassembly-build-tools-and-aot?view=aspnetcore-10.0
- https://learn.microsoft.com/en-us/aspnet/core/blazor/host-and-deploy/configure-trimmer?view=aspnetcore-10.0
- https://learn.microsoft.com/en-us/aspnet/core/blazor/performance/app-download-size?view=aspnetcore-10.0
- https://learn.microsoft.com/en-us/aspnet/core/blazor/performance/webassembly-runtime-performance?view=aspnetcore-10.0
- https://learn.microsoft.com/en-us/aspnet/core/blazor/webassembly-native-dependencies?view=aspnetcore-10.0
- https://learn.microsoft.com/en-us/aspnet/core/fundamentals/native-aot?view=aspnetcore-10.0
- https://learn.microsoft.com/en-us/dotnet/core/deploying/trimming/trimming-options
- https://learn.microsoft.com/en-us/dotnet/core/tools/dotnet-package-add
- https://www.nuget.org/packages/Microsoft.AspNetCore.Components.WebAssembly
- https://learn.microsoft.com/en-us/aspnet/core/release-notes/aspnetcore-10.0

Verified against ASP.NET Core 10.0 documentation (.NET SDK 10.0.100) on 2026-12-02.
