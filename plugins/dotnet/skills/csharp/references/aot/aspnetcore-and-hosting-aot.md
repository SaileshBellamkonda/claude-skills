# ASP.NET Core and Hosting with Native AOT

Native AOT for ASP.NET Core and the generic host: the `webapiaot` template, `CreateSlimBuilder`, JSON source generation, the feature compatibility table, SignalR, gRPC, OpenAPI, worker services, EF Core status and common runtime failures.
Applies to: .NET 8–11

## Contents

- [Setup](#setup)
- [Web API (Native AOT) template](#web-api-native-aot-template)
- [CreateSlimBuilder versus CreateBuilder](#createslimbuilder-versus-createbuilder)
- [JSON source generation](#json-source-generation)
- [Request Delegate Generator](#request-delegate-generator)
- [Compatibility table](#compatibility-table)
- [SignalR](#signalr)
- [gRPC](#grpc)
- [OpenAPI and validation](#openapi-and-validation)
- [Worker services](#worker-services)
- [EF Core](#ef-core)
- [Common runtime failures](#common-runtime-failures)
- [Performance notes](#performance-notes)
- [Additions by release](#additions-by-release)
- [Sources](#sources)

General AOT setup and limits: [overview-and-setup.md](overview-and-setup.md). Warnings and annotations: [trimming-annotations-and-warnings.md](trimming-annotations-and-warnings.md). Source-generator patterns: [aot-friendly-patterns.md](aot-friendly-patterns.md). Web basics: [../aspnetcore/hosting-middleware-routing.md](../aspnetcore/hosting-middleware-routing.md), [../aspnetcore/minimal-apis.md](../aspnetcore/minimal-apis.md). Razor views, Razor Pages and Razor components are out of scope here; use the razor skill when it is installed.

## Setup

```xml
<Project Sdk="Microsoft.NET.Sdk.Web">

  <PropertyGroup>
    <TargetFramework>net10.0</TargetFramework>
    <PublishAot>true</PublishAot>
    <InvariantGlobalization>true</InvariantGlobalization>
  </PropertyGroup>

</Project>
```

- `.NET 8`: ASP.NET Core supports Native AOT for **Minimal APIs**, **gRPC** and **worker services**. MVC, Blazor Server and several middleware features are not supported (see the [table](#compatibility-table)).
- `PublishAot` makes the analyzers run during build and editing; `dotnet run` and `dotnet build` still use the JIT, so only `dotnet publish -r <RID> -c Release` shows the real behavior. The user runs it; to collect warnings from an agent session, use the msbuild skill's aot-warnings script if it is installed.
- An app that publishes with AOT warnings may not work correctly; one with no warnings is expected to behave like the JIT build. Test the published binary.
- Native AOT code is trimmed: unbounded reflection at run time cannot work; use source generators.
- Inspect generated code with `<EmitCompilerGeneratedFiles>true</EmitCompilerGeneratedFiles>` and `dotnet build`; the files appear under `obj/<configuration>/<tfm>/generated/`.
- Libraries used in an AOT web app must be AOT-compatible; many popular libraries (reflection-based inspection, conditional library loading, run-time code generation) are not yet.
- Container publishing: [../runtime/deployment-publishing.md](../runtime/deployment-publishing.md#container-publishing) (with `PublishAot` and a musl RID the SDK chooses a chiseled AOT runtime-deps image).

## Web API (Native AOT) template

`dotnet new webapiaot` (template name Web API (Native AOT)) differs from the standard Web API template:

- Minimal APIs only (MVC is not compatible).
- `WebApplication.CreateSlimBuilder(args)` instead of `CreateBuilder`.
- HTTP only: HTTPS is commonly terminated by an ingress or proxy in cloud-native deployments.
- No IIS or IIS Express launch profile; an `.http` file with sample requests; a sample `Todo` API.
- `PublishAot` set, and the JSON source generator enabled.
- `.NET 10`: includes OpenAPI document generation by default (`Microsoft.AspNetCore.OpenApi`); pass `--no-openapi` to omit it.

## CreateSlimBuilder versus CreateBuilder

| Feature | `CreateBuilder` | `CreateSlimBuilder` |
|---|---|---|
| `appsettings.json` and `appsettings.{Environment}.json` | Yes | Yes |
| User secrets | Yes | Yes |
| Console logging and logging configuration | Yes | Yes |
| Hosting startup assemblies, `UseStartup` | Yes | No |
| Windows EventLog, Debug and EventSource logging providers | Yes | No |
| `UseStaticWebAssets`, IIS integration | Yes | No |
| Kestrel HTTPS endpoint configuration, HTTP/3 (QUIC) | Yes | No |
| Regex and alpha route constraints | Yes | No |

```csharp
WebApplicationBuilder builder = WebApplication.CreateSlimBuilder(args);

builder.WebHost.UseKestrelHttpsConfiguration();   // opt back in to HTTPS endpoints
builder.WebHost.UseQuic();                        // opt in to HTTP/3
```

- `WebApplication.CreateEmptyBuilder(...)` (.NET 8) starts with nothing at all, for the smallest hosts.
- Fewer included features also reduce trimmed (non-AOT) size.
- Behind a TLS-terminating proxy the slim defaults are what you want; enable HTTPS only when Kestrel terminates TLS itself.

## JSON source generation

All types sent or received in the HTTP body, or returned from request delegates, must be registered on a `JsonSerializerContext` and added to the serializer options. Without it System.Text.Json falls back to reflection, which is unsupported. Types not bound to the body (for example a query parameter implementing `IParsable<T>`) need not be serializable. Generator details: [../runtime/json-serialization.md](../runtime/json-serialization.md).

```csharp
using System.Text.Json.Serialization;

WebApplicationBuilder builder = WebApplication.CreateSlimBuilder(args);

builder.Services.ConfigureHttpJsonOptions(options =>
{
    options.SerializerOptions.TypeInfoResolverChain.Insert(0, AppJsonSerializerContext.Default);
});

WebApplication app = builder.Build();

Todo[] sampleTodos =
[
    new(1, "Walk the dog"),
    new(2, "Do the dishes", DateOnly.FromDateTime(DateTime.Now)),
];

RouteGroupBuilder todoRoutes = app.MapGroup("/todos");
todoRoutes.MapGet("/", () => sampleTodos);
todoRoutes.MapGet("/{id}", (int id) =>
    sampleTodos.FirstOrDefault(todo => todo.Id == id) is { } found
        ? Results.Ok(found)
        : Results.NotFound());

app.Run();

public sealed record Todo(int Id, string? Title, DateOnly? DueBy = null, bool IsComplete = false);

[JsonSerializable(typeof(Todo))]
[JsonSerializable(typeof(Todo[]))]
internal partial class AppJsonSerializerContext : JsonSerializerContext
{
}
```

- `TypeInfoResolverChain.Insert(0, ...)` puts the generated context first so it wins over the default resolvers; add one `[JsonSerializable]` per root type and per generic instantiation (`List<Todo>`, `Dictionary<string, Todo>`).
- Register error and envelope types you return (for example a custom problem payload) too.
- Result helpers such as `Results.Ok(x)` and `TypedResults.Ok(x)` serialize `x` with this chain; an unregistered type fails at run time, not build time.

## Request Delegate Generator

- The Request Delegate Generator (RDG) is a source generator that compiles each `MapGet`, `MapPost`, `MapPut`, `MapPatch` and `MapDelete` handler to a `RequestDelegate` at build time; the delegate is compiled into the native image and its types are rooted so they are not trimmed.
- It is enabled automatically with `PublishAot` or `PublishTrimmed` (.NET 8+). Enable it manually with `<EnableRequestDelegateGenerator>true</EnableRequestDelegateGenerator>` to evaluate AOT compatibility or to skip run-time delegate compilation at start-up.
- For unsupported scenarios the generator emits build warnings (it does not fail the build); treat them as AOT blockers.
- Without AOT, handlers are compiled in memory when the app starts.

## Compatibility table

Status on the ASP.NET Core Native AOT page for .NET 9, 10 and 11 (the table is shared across these releases). Re-check the page when upgrading; support grows each release.

| Feature | Native AOT |
|---|---|
| Minimal APIs | Partial (JSON through source generators; see RDG warnings) |
| gRPC | Supported |
| JWT authentication | Supported |
| Other authentication | Not supported (only JWT is listed) |
| CORS | Supported |
| HealthChecks | Supported |
| HttpLogging | Supported |
| Localization | Supported |
| OutputCaching | Supported |
| RateLimiting | Supported |
| RequestDecompression | Supported |
| ResponseCaching | Supported |
| ResponseCompression | Supported |
| Rewrite | Supported |
| StaticFiles | Supported |
| WebSockets | Supported |
| SignalR | Partial (.NET 9+); not supported in .NET 8 |
| MVC | Not supported |
| Blazor Server | Not supported |
| OData | Not supported |
| Session | Not supported |
| SPA | Not supported |

- Razor Pages and Razor components are not listed on the page; do not assume support. Blazor WebAssembly has its own AOT guidance in the Blazor build-tools documentation.
- For features marked partial or unsupported, either avoid them in the AOT host or split the app: an AOT API service plus a JIT host for MVC or Blazor Server.
- Known issues are tracked in the dotnet/core repository (issue 8288).

## SignalR

`.NET 9` adds trimming and Native AOT support for the SignalR client and server. Limitations:

- Only the JSON protocol; use System.Text.Json source generation (same approach as Minimal APIs).
- Server hub method parameters of type `IAsyncEnumerable<T>` or `ChannelReader<T>` with a value-type `T` are not supported (runtime exception at startup).
- Strongly typed hubs are not supported with `PublishAot` (build and publish warnings plus a runtime exception); they are supported with trimming only. Use `SendAsync` and copy names from `[HubMethodName]`.
- Only `Task`, `Task<T>`, `ValueTask` and `ValueTask<T>` are supported as async return types.

More on hubs: [../aspnetcore/realtime-signalr-grpc.md](../aspnetcore/realtime-signalr-grpc.md).

## gRPC

- gRPC client and server apps support Native AOT (.NET 8+). Add `<PublishAot>true</PublishAot>` to a `Microsoft.NET.Sdk.Web` project referencing `Grpc.AspNetCore` and `Google.Protobuf`, or scaffold with `dotnet new grpc --aot`.
- Create the host with `CreateSlimBuilder` to reduce size:

```csharp
WebApplicationBuilder builder = WebApplication.CreateSlimBuilder(args);
builder.Services.AddGrpc();

WebApplication app = builder.Build();
app.MapGrpcService<GreeterService>();
app.Run();
```

- Protobuf-generated code is reflection-free; reflection-based code-first contracts are the risk, check each library.

## OpenAPI and validation

- `.NET 9`: `Microsoft.AspNetCore.OpenApi` supports trimming and Native AOT: `builder.Services.AddOpenApi();` and `app.MapOpenApi();`. Details: [../aspnetcore/openapi.md](../aspnetcore/openapi.md).
- `.NET 10`: Minimal API validation uses a source generator through `AddValidation`; it discovers validatable types only in the assembly that calls it, so call it from the assembly that holds the endpoints and models. Blazor form validation has the same generator-based option (annotate the root model with `[ValidatableType]`).
- Prefer `[OptionsValidator]` for options, and keep reflection-based DataAnnotations validation out of AOT hosts.

## Worker services

`dotnet new worker -o MyWorker --aot` (Visual Studio: "Enable Native AOT publish") adds `PublishAot` to a `Microsoft.NET.Sdk.Worker` project:

```xml
<Project Sdk="Microsoft.NET.Sdk.Worker">

  <PropertyGroup>
    <TargetFramework>net10.0</TargetFramework>
    <Nullable>enable</Nullable>
    <ImplicitUsings>enable</ImplicitUsings>
    <InvariantGlobalization>true</InvariantGlobalization>
    <PublishAot>true</PublishAot>
  </PropertyGroup>

  <ItemGroup>
    <PackageReference Include="Microsoft.Extensions.Hosting" Version="10.0.0" />
  </ItemGroup>

</Project>
```

```csharp
using Microsoft.Extensions.Options;

HostApplicationBuilder builder = Host.CreateApplicationBuilder(args);

builder.Services.AddHostedService<Worker>();
builder.Services.AddOptionsWithValidateOnStart<WorkerOptions>()
    .Bind(builder.Configuration.GetSection(WorkerOptions.SECTION_NAME));

IHost host = builder.Build();
host.Run();

public sealed class WorkerOptions
{
    public const string SECTION_NAME = "Worker";

    public TimeSpan Interval { get; set; } = TimeSpan.FromSeconds(30);
}

public sealed partial class Worker(ILogger<Worker> logger, IOptions<WorkerOptions> options) : BackgroundService
{
    protected override async Task ExecuteAsync(CancellationToken stoppingToken)
    {
        using PeriodicTimer timer = new(options.Value.Interval);

        while (await timer.WaitForNextTickAsync(stoppingToken))
        {
            LogTick(DateTimeOffset.UtcNow);
        }
    }

    [LoggerMessage(EventId = 2001, Level = LogLevel.Information, Message = "Worker tick at {Time}")]
    private partial void LogTick(DateTimeOffset time);
}
```

- `IHostedService`, `BackgroundService` and `AddHostedService<T>()` need no reflection; scoped work inside a singleton hosted service uses `IServiceScopeFactory.CreateScope()` as usual ([../runtime/hosting-di-configuration.md](../runtime/hosting-di-configuration.md#hosted-services)).
- Enable the configuration binding generator explicitly (`EnableConfigurationBindingGenerator`) so `Bind(section)` is rewritten at compile time; bind to concrete types only. Use `AddOptionsWithValidateOnStart<T>()` plus an `[OptionsValidator]` class for AOT-safe validation ([aot-friendly-patterns.md](aot-friendly-patterns.md#configuration-binding-and-options-validation)).
- Hosted services registered in a web app (`WebApplicationBuilder.Services`) behave the same way.

## EF Core

- Native AOT with EF Core is **experimental and not recommended for production** according to the EF Core documentation (page last updated 2026). It relies on query precompilation: a build step that finds EF LINQ queries and generates C# interceptors containing the final SQL and materialization code, plus a compiled model.
- Required pieces: `PublishAot`, the experimental interceptors opt-in, and the `Microsoft.EntityFrameworkCore.Tasks` package so publish runs precompilation.

```xml
<PropertyGroup>
  <PublishAot>true</PublishAot>
  <InterceptorsNamespaces>$(InterceptorsNamespaces);Microsoft.EntityFrameworkCore.GeneratedInterceptors</InterceptorsNamespaces>
</PropertyGroup>

<ItemGroup>
  <PackageReference Include="Microsoft.EntityFrameworkCore.Tasks" Version="9.0.0">
    <PrivateAssets>all</PrivateAssets>
    <IncludeAssets>runtime; build; native; contentfiles; analyzers; buildtransitive</IncludeAssets>
  </PackageReference>
</ItemGroup>
```

- Inspect generated sources without publishing: `dotnet ef dbcontext optimize --precompile-queries --nativeaot`. Any source change invalidates interceptors; run it in the publish pipeline, not the inner loop.
- Limitations: dynamic queries (operators composed conditionally) cannot be precompiled; query-expression syntax is unsupported; generated model and interceptors can be large and slow to generate; providers must support precompiled queries; value converters with captured state are unsupported. Publishing still reports trimming and AOT warnings.
- Rewrite conditional queries as separate fully static queries so each can be precompiled.
- `dotnet ef dbcontext optimize --precompile-queries` also works **without** Native AOT: you keep dynamic queries and still cut start-up time.
- Publish error `CS9137` can be worked around by referencing newer `Microsoft.CodeAnalysis.CSharp.Workspaces` and `Microsoft.CodeAnalysis.Workspaces.MSBuild` packages explicitly.
- For production AOT services today, weigh a data-access layer without run-time LINQ translation; ADO.NET-level access is reflection-free.
- Check the EF Core page on each upgrade: this status is expected to change.

## Common runtime failures

| Symptom | Cause | Fix |
|---|---|---|
| Exception that reflection-based JSON serialization is disabled, or metadata missing for a type | Type not on the `JsonSerializerContext`, or the context was not inserted into the options | Add `[JsonSerializable]` for each root and generic instantiation; `TypeInfoResolverChain.Insert(0, ...)` |
| HTTPS endpoint or certificate settings ignored with `CreateSlimBuilder` | Slim builder omits Kestrel HTTPS configuration | `builder.WebHost.UseKestrelHttpsConfiguration()` or terminate TLS upstream |
| Route with a regex or alpha constraint fails | Not available in the slim builder | Validate in the handler, or use `CreateBuilder` |
| `UseStartup` or a hosting startup assembly has no effect | Not available in the slim builder | Configure in `Program.cs` |
| Exception at startup naming a strongly typed hub | Strongly typed hubs unsupported with `PublishAot` | `SendAsync` with explicit method names |
| Exception at startup for a hub with `IAsyncEnumerable<struct>` or `ChannelReader<struct>` | Value-type streaming unsupported | Use reference types |
| IL2026 and IL3050 warnings from `AddControllers`, sessions, or Blazor Server | Feature not AOT-compatible | Move to Minimal APIs, or keep that part of the system on JIT |
| Config binding returns defaults or fails | Binding through `object` or `Type`, custom `TypeConverter` types | Bind to concrete types; the generator skips `TypeConverter` conversions |
| Works with `dotnet run`, fails when published | Local runs use the JIT; AOT compiles only what analysis found | Publish early; run the binary; fix every AOT warning |
| App crashes on a minimal image about ICU | ICU libraries missing on the target | `InvariantGlobalization=true` (no ICU needed) or install the platform dependencies |
| Stack traces lack file and line | Native AOT reads no symbol files | `.NET 11`: `StackTraceLineNumberSupport`; keep the separate debug file for debuggers |
| Library warning IL2104 or IL3053 at publish | A dependency is not annotated | `TrimmerSingleWarn=false`, then upgrade or replace the package |
| Dynamic EF Core query slow or unsupported | Query not precompilable | Split into static queries; see [EF Core](#ef-core) |

## Performance notes

- Native AOT ASP.NET Core apps show lower disk size, memory use and start-up time than trimmed and untrimmed JIT apps in the benchmark on the ASP.NET Core Native AOT page; gains are largest in container fleets and fast-scaling services.
- The request delegate generator removes run-time delegate compilation; with source-generated JSON the first request avoids reflection warm-up.
- `CreateSlimBuilder` and `CreateEmptyBuilder` keep the binary small by omitting providers and Kestrel features you may not need.
- `InvariantGlobalization`, `UseSystemResourceKeys` and disabled `EventSourceSupport` reduce size further at a diagnosability cost ([overview-and-setup.md](overview-and-setup.md#size-and-startup)).
- `.NET 11` improves interface and generic-virtual dispatch in Native AOT, which helps middleware-heavy pipelines built on interfaces.
- Measure on the real target (container image size, resident memory, time to first request) before and after; throughput characteristics can change because there is no JIT tiering.

## Additions by release

| Release | ASP.NET Core and hosting AOT |
|---|---|
| .NET 8 | AOT support for Minimal APIs, gRPC and worker services; `CreateSlimBuilder`, `CreateEmptyBuilder`; `webapiaot` template; Request Delegate Generator; configuration binding and options validation generators |
| .NET 9 | SignalR trimming and AOT (JSON protocol only); OpenAPI (`AddOpenApi`, `MapOpenApi`) supports trimming and AOT |
| .NET 10 | `AddValidation` source generator for Minimal APIs and Blazor forms; `webapiaot` includes OpenAPI by default (`--no-openapi`) |
| .NET 11 | No change to the compatibility table is documented; runtime-level AOT work (dispatch, stack-trace line numbers) applies to web apps |

## Sources

- [ASP.NET Core support for Native AOT](https://learn.microsoft.com/en-us/aspnet/core/fundamentals/native-aot?view=aspnetcore-11.0)
- [ASP.NET Core Request Delegate Generator for Native AOT](https://learn.microsoft.com/en-us/aspnet/core/fundamentals/aot/request-delegate-generator/rdg?view=aspnetcore-11.0)
- [gRPC and Native AOT](https://learn.microsoft.com/en-us/aspnet/core/grpc/native-aot?view=aspnetcore-11.0)
- [Background tasks with hosted services (Native AOT section)](https://learn.microsoft.com/en-us/aspnet/core/fundamentals/host/hosted-services?view=aspnetcore-11.0)
- [What's new in ASP.NET Core in .NET 9](https://learn.microsoft.com/en-us/aspnet/core/release-notes/aspnetcore-9.0?view=aspnetcore-9.0)
- [What's new in ASP.NET Core in .NET 10](https://learn.microsoft.com/en-us/aspnet/core/release-notes/aspnetcore-10.0?view=aspnetcore-10.0)
- [Native AOT deployment overview](https://learn.microsoft.com/en-us/dotnet/core/deploying/native-aot/)
- [Trimming options](https://learn.microsoft.com/en-us/dotnet/core/deploying/trimming/trimming-options)
- [EF Core NativeAOT support and precompiled queries (experimental)](https://learn.microsoft.com/en-us/ef/core/performance/nativeaot-and-precompiled-queries)
- [Native AOT known issues for ASP.NET Core](https://github.com/dotnet/core/issues/8288)

Verified against .NET SDK 11.0.100 documentation (C# 15, .NET 11) on 2026-12-02.
