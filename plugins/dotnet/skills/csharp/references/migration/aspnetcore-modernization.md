# ASP.NET Core Modernization

Moving an older ASP.NET Core application onto the current stack: minimal hosting, System.Text.Json, built-in OpenAPI, `IHttpClientFactory`, resilience, `HybridCache`, source-generated logging, and the obsolete APIs and breaking changes to expect.
Applies to: ASP.NET Core 5–11 to `net10.0` and `net11.0`, C# 9–15

## Contents

- [Order of work](#order-of-work)
- [Startup to minimal hosting](#startup-to-minimal-hosting)
- [Controllers to minimal APIs](#controllers-to-minimal-apis)
- [Newtonsoft.Json to System.Text.Json](#newtonsoftjson-to-systemtextjson)
- [Swashbuckle to Microsoft.AspNetCore.OpenApi](#swashbuckle-to-microsoftaspnetcoreopenapi)
- [IHttpClientFactory adoption](#ihttpclientfactory-adoption)
- [Polly v7 to v8 and the resilience package](#polly-v7-to-v8-and-the-resilience-package)
- [IMemoryCache to HybridCache](#imemorycache-to-hybridcache)
- [ILogger interpolation to LoggerMessage](#ilogger-interpolation-to-loggermessage)
- [Authentication handler changes](#authentication-handler-changes)
- [Obsolete APIs per release](#obsolete-apis-per-release)
- [ASP.NET Core breaking changes 8 to 11](#aspnet-core-breaking-changes-8-to-11)
- [Sources](#sources)

Razor views, Razor Pages and Blazor components are out of scope; use the `razor` skill when it is installed. This skill never
runs build or test commands; each step ends with a check the user (or the `msbuild` skill's gated runner) can run. The
target-framework bump itself is in [dotnet-upgrades.md](dotnet-upgrades.md).

## Order of work

| Step | Change | Why this position |
|---|---|---|
| 1 | Move the SDK and target framework | Everything else assumes a current runtime |
| 2 | `Startup` to `WebApplication` | One mechanical change; unlocks `WebApplicationFactory<Program>` tests |
| 3 | Replace obsolete APIs ([deprecations.md](../deprecations.md)) | Clears warnings before new work starts |
| 4 | JSON: System.Text.Json, then source generation | Biggest behavior risk; needs contract tests |
| 5 | OpenAPI, `HttpClient`, resilience, caching, logging | Independent; one concern per commit |
| 6 | Controllers to minimal APIs | Only when it pays; never as part of the others |

Keep integration tests green between steps ([../testing-recipes.md](../testing-recipes.md#d-aspnet-core-integration-test)) and
snapshot real request and response payloads before touching serialization or routing.

## Startup to minimal hosting

`ASP.NET Core 6+` hosts with `WebApplication`: one `Program.cs`, no `Startup`.

```csharp
// Before: Program.Main builds a host and delegates to Startup.
Host.CreateDefaultBuilder(args)
    .ConfigureWebHostDefaults(webBuilder => webBuilder.UseStartup<Startup>())
    .Build()
    .Run();
```

```csharp
// After: Program.cs
WebApplicationBuilder builder = WebApplication.CreateBuilder(args);

builder.Services.AddControllers();            // every former ConfigureServices line moves here unchanged
builder.Services.AddProblemDetails();

WebApplication app = builder.Build();         // every former Configure line moves below, in the same order

if (!app.Environment.IsDevelopment())
{
    app.UseExceptionHandler();
    app.UseHsts();
}

app.UseHttpsRedirection();
app.UseAuthentication();
app.UseAuthorization();
app.MapControllers();
app.Run();
```

| Before | After |
|---|---|
| `Startup.ConfigureServices(IServiceCollection)` | `builder.Services` |
| `Startup.Configure(IApplicationBuilder, IWebHostEnvironment)` | Statements on `app` after `Build()`; `app.Environment` |
| `Startup(IConfiguration)` constructor | `builder.Configuration`, `builder.Environment` |
| `ConfigureAppConfiguration`, `ConfigureLogging`, `UseUrls`, `UseKestrel` | `builder.Configuration`, `builder.Logging`, `builder.WebHost` |
| `UseRouting()` and `UseEndpoints(...)` | Implicit; `app.MapXxx` registers endpoints |
| `ConfigureContainer<T>` (third-party container) | `builder.Host.UseServiceProviderFactory(...)` |
| `WebHostBuilder`, `IWebHost`, `WebHost` | Obsolete since `.NET 10` (`ASPDEPR004`, `ASPDEPR008`); use `WebApplicationBuilder` or `HostBuilder` |
| Test hosts built from `CreateHostBuilder` | `WebApplicationFactory<Program>` |

- `WebApplication` inserts `UseRouting` at the start and endpoints at the end of the pipeline and adds authentication and
  authorization middleware when the services are registered. Call `UseRouting()` yourself only to control where matching
  happens (for example middleware that must run before routing), and call `UseAuthentication` and `UseAuthorization`
  explicitly whenever `UseCors` is present ([../aspnetcore/hosting-middleware-routing.md](../aspnetcore/hosting-middleware-routing.md#builders)).
- The generic host with `ConfigureWebHostDefaults` and `UseStartup` is a workable intermediate step; `WebApplication` is
  the target and the model the new templates use.
- `ASP.NET Core 10+` generates `public partial class Program` for tests; on older versions keep your own declaration
  ([../aspnetcore/testing.md](../aspnetcore/testing.md#setup-and-program-visibility)).
- Development enables `ValidateScopes` and `ValidateOnBuild`; expect captive-dependency errors to surface on first run
  ([../runtime/hosting-di-configuration.md](../runtime/hosting-di-configuration.md#di-pitfalls)).
- Check: the app starts, the routes and middleware order are unchanged (compare an endpoint listing before and after).

## Controllers to minimal APIs

Controllers and minimal APIs share routing, authentication, OpenAPI and `ProblemDetails` and can live in one app, so move
by feature, never in one sweep. The decision table is in [../decision-guides.md](../decision-guides.md#minimal-apis-or-controllers).

Worth moving when startup, memory or Native AOT matter (controllers are not AOT-compatible), when endpoints are small and
flat, or when you want `TypedResults` end to end. Not worth moving when the app relies on MVC filter ordering,
`ModelState`, custom model binders, XML content negotiation or heavy `ApiExplorer` customization.

| Controllers | Minimal APIs |
|---|---|
| `[Route]`, `[HttpGet]` | `MapGroup("/orders")` plus `MapGet`, one extension method per feature |
| `ActionResult<T>`, `IActionResult` | `TypedResults` and `Results<T1,T2>` |
| `[Authorize]`, `[AllowAnonymous]` | `RequireAuthorization()`, `AllowAnonymous()` |
| `[ApiController]` automatic 400 | `AddValidation()` (`ASP.NET Core 10`) or an endpoint filter |
| Action and result filters | Endpoint filters (`AddEndpointFilter`, `IEndpointFilter`) |
| `[FromBody]`, `[FromQuery]`, `[FromRoute]` | Parameter binding, `[AsParameters]`, `[FromForm]` with antiforgery (`ASP.NET Core 8`) |
| `[ProducesResponseType]` | `Produces<T>()`, `TypedResults` metadata, `ProducesProblem` on groups |
| `IExceptionFilter` | `IExceptionHandler` and `UseExceptionHandler` |

Method: extract business logic from controller actions into services first; move one controller at a time; keep route,
status-code and payload contracts identical; compare the OpenAPI document before and after; keep the integration tests as
the safety net. Detail: [../aspnetcore/minimal-apis.md](../aspnetcore/minimal-apis.md), [../aspnetcore/controllers-web-api.md](../aspnetcore/controllers-web-api.md).

## Newtonsoft.Json to System.Text.Json

ASP.NET Core has used `System.Text.Json` by default since 3.0; Newtonsoft support is the opt-in package
`Microsoft.AspNetCore.Mvc.NewtonsoftJson` (`AddNewtonsoftJson()`). Migrate for Native AOT, speed and fewer dependencies;
stay on Newtonsoft only for a feature with no workaround (for example JSONPath) in code that is not on a hot or AOT path.

1. Inventory what the code uses: `JObject`, `[JsonProperty]`, custom converters, `TypeNameHandling`, contract resolvers.
2. Start from the web defaults: `JsonSerializerOptions.Web` (`.NET 9`) or `new JsonSerializerOptions(JsonSerializerDefaults.Web)`
   (camelCase, case-insensitive reads, numbers from strings). ASP.NET Core uses these defaults already.
3. Replace attributes and converters; write contract tests with real payloads captured before the change.
4. Add a `JsonSerializerContext` and wire it in ([../runtime/json-serialization.md](../runtime/json-serialization.md#source-generation)).
5. Remove `AddNewtonsoftJson()` and the package.

| Behavior | Newtonsoft.Json | System.Text.Json | Fix |
|---|---|---|---|
| Property-name case on read | Insensitive | Sensitive (insensitive in Web defaults) | `PropertyNameCaseInsensitive = true` |
| Naming on write | As declared, or camelCase with a resolver | As declared | `PropertyNamingPolicy = JsonNamingPolicy.CamelCase` |
| Comments, trailing commas | Accepted | Throw | `ReadCommentHandling = Skip`, `AllowTrailingCommas = true` |
| Single quotes, unquoted names | Accepted | Rejected (strict JSON) | Fix the payload; no option |
| Numbers in strings | Coerced | Rejected | `NumberHandling = AllowReadingFromString` (in Web defaults) |
| Enums | Numbers unless `StringEnumConverter` | Numbers unless `JsonStringEnumConverter` | Add `JsonStringEnumConverter<T>` for AOT |
| Public fields, private setters | Fields written; attribute for setters | Fields ignored; setters ignored | `IncludeFields`, `[JsonInclude]` |
| Nulls and defaults | `NullValueHandling`, `DefaultValueHandling` | `DefaultIgnoreCondition` | `WhenWritingNull`, `WhenWritingDefault` |
| Dates | Flexible parsing | ISO 8601-1:2019 only | Custom `JsonConverter<DateTime>` |
| Unknown members | Ignored | Ignored | `UnmappedMemberHandling = Disallow` (`.NET 8`) to reject |
| Cycles | `ReferenceLoopHandling` | Throws past `MaxDepth` | `ReferenceHandler.IgnoreCycles` (`.NET 6`) |
| Polymorphism | `TypeNameHandling` | Unsupported by design | `[JsonPolymorphic]`, `[JsonDerivedType]` (`.NET 7`); an allow list is also the safe choice |
| Dynamic JSON | `JObject`, `JToken`, `dynamic` | `JsonNode`, `JsonObject`, `JsonElement`; no `dynamic` | Port call sites |
| JSONPath | `SelectToken` | Not supported | LINQ over `JsonNode`, or keep Newtonsoft there |
| Required | `Required.Always`, `[JsonRequired]` | `[JsonRequired]` or C# `required` (`.NET 7`) | |
| Callbacks | `[OnDeserialized]` | `IJsonOnDeserialized`, `IJsonOnSerializing` (`.NET 6`) | |
| Contract customization | `IContractResolver` | `TypeInfoResolver` modifiers (`.NET 7`) | [../runtime/json-serialization.md](../runtime/json-serialization.md#contract-customization) |
| Escaping | Non-ASCII written as is | HTML-sensitive and non-ASCII escaped | Leave it for HTML contexts |
| Exceptions | `JsonSerializationException` | `System.Text.Json.JsonException` | Update `catch` blocks |

```csharp
builder.Services.ConfigureHttpJsonOptions(static (Microsoft.AspNetCore.Http.Json.JsonOptions options) =>
{
    options.SerializerOptions.TypeInfoResolverChain.Insert(0, AppJsonContext.Default);
});
builder.Services.AddControllers().AddJsonOptions(static (Microsoft.AspNetCore.Mvc.JsonOptions options) =>
{
    options.JsonSerializerOptions.Converters.Add(new LegacyDateConverter());
});

public sealed class LegacyDateConverter : JsonConverter<DateTime>
{
    public override DateTime Read(ref Utf8JsonReader reader, Type typeToConvert, JsonSerializerOptions options)
    {
        return DateTime.ParseExact(reader.GetString()!, "dd/MM/yyyy", CultureInfo.InvariantCulture);
    }

    public override void Write(Utf8JsonWriter writer, DateTime value, JsonSerializerOptions options)
    {
        writer.WriteStringValue(value.ToString("dd/MM/yyyy", CultureInfo.InvariantCulture));
    }
}
```

- Check: golden-file tests of real payloads pass; clients that tolerate sloppy JSON still parse the output; `object`-typed
  properties now arrive as `JsonElement`.
- Detail: [../runtime/json-serialization.md](../runtime/json-serialization.md#basics-and-options), [../aot/aot-friendly-patterns.md](../aot/aot-friendly-patterns.md#systemtextjson-source-generation).

## Swashbuckle to Microsoft.AspNetCore.OpenApi

`ASP.NET Core 9+` generates OpenAPI documents with `Microsoft.AspNetCore.OpenApi`; Swashbuckle left the templates in `.NET 9`
but existing apps keep working. Migrate generation first and the UI later; run both side by side while you compare.

| Swashbuckle | Built-in |
|---|---|
| `AddSwaggerGen`, `SwaggerDoc("v1", info)` | `AddOpenApi("v1")` plus a document transformer for `Info` |
| `UseSwagger()` (`/swagger/v1/swagger.json`) | `MapOpenApi()` (`/openapi/v1.json`) |
| `UseSwaggerUI()` | Scalar (`Scalar.AspNetCore`, `MapScalarApiReference()`) or Swagger UI pointed at the new document |
| `IDocumentFilter`, `IOperationFilter`, `ISchemaFilter` | `IOpenApiDocumentTransformer`, `IOpenApiOperationTransformer`, `IOpenApiSchemaTransformer` |
| `AddSecurityDefinition`, `AddSecurityRequirement` | A document transformer that adds `Components.SecuritySchemes` |
| `IncludeXmlComments` | XML documentation comments support (`ASP.NET Core 10`) |
| `[SwaggerOperation]`, `[SwaggerResponse]` | `WithSummary`, `WithDescription`, `Produces<T>()`, `[ProducesResponseType]` |
| `swagger tofile` CLI | Build-time generation with `Microsoft.Extensions.ApiDescription.Server` |
| `WithOpenApi(...)` | Deprecated in `.NET 10`: metadata methods or transformers |

```csharp
builder.Services.AddOpenApi();                     // new
// builder.Services.AddSwaggerGen();               // remove after the diff is clean

WebApplication app = builder.Build();
if (app.Environment.IsDevelopment())
{
    app.MapOpenApi();
}
```

- Document versions move with the release: OpenAPI 3.0 (`ASP.NET Core 9`), 3.1 (10), 3.2 by default (11, with
  `Microsoft.OpenApi` 3.x, which breaks custom transformers at source level). Pin `OpenApiVersion` if client generators lag.
  Schema ids and nullability output differ from Swashbuckle.
- `Microsoft.OpenApi.Models` usings become `Microsoft.OpenApi` from `Microsoft.OpenApi` 2.0.
- Check: diff the old and new documents, regenerate clients from the new one, then remove the Swashbuckle packages.
- Detail: [../aspnetcore/openapi.md](../aspnetcore/openapi.md#migration-notes), [../aspnetcore/openapi.md](../aspnetcore/openapi.md#transformers).

## IHttpClientFactory adoption

Replace `new HttpClient()` per call, ad-hoc static clients, `WebClient` and `HttpWebRequest` (both obsolete).

```csharp
builder.Services.AddHttpClient<GitHubClient>(static (HttpClient client) =>
{
    client.BaseAddress = new Uri("https://api.github.com/");
});
builder.Services.ConfigureHttpClientDefaults(static (IHttpClientBuilder defaults) => defaults.AddStandardResilienceHandler());
```

- Typed clients take `HttpClient` in the constructor and own one remote service; do not capture one in a singleton.
- Clients that need cookies should not use the factory (pooled handlers share a `CookieContainer`).
- `.NET 9`: the factory's primary handler is `SocketsHttpHandler` and logging redacts header values by default.
- Check: no `new HttpClient()` remains on request paths; resilience is added once per client.
- Detail: [../runtime/networking-http.md](../runtime/networking-http.md#httpclient-lifetime), [../runtime/networking-http.md](../runtime/networking-http.md#ihttpclientfactory).

## Polly v7 to v8 and the resilience package

Polly 8 keeps running v7 policies, so upgrade the package first and migrate call sites one at a time; reference
`Polly.Core` only after the legacy code is gone.

| Polly v7 | Polly v8 |
|---|---|
| `IAsyncPolicy`, `ISyncPolicy` (and `<T>`) | `ResiliencePipeline`, `ResiliencePipeline<T>` built with `ResiliencePipelineBuilder` |
| `Policy.Handle<T>().WaitAndRetryAsync(...)` | `AddRetry(new RetryStrategyOptions { ShouldHandle, MaxRetryAttempts, Delay, BackoffType })` |
| `PolicyWrap` | Ordered `Add*` calls; the first added is outermost |
| Circuit breaker, advanced | `AddCircuitBreaker(FailureRatio, SamplingDuration, MinimumThroughput, BreakDuration)`; the consecutive-failure breaker is not supported |
| Timeout (optimistic) | `AddTimeout`; pessimistic timeouts are not supported |
| Bulkhead, rate limit | `AddConcurrencyLimiter`, `AddRateLimiter` (package `Polly.RateLimiting`) |
| `Context` | `ResilienceContext` from `ResilienceContextPool.Shared` |
| `ExecuteAndCaptureAsync` | `ExecuteOutcomeAsync` |
| `PolicyRegistry` | `ResiliencePipelineRegistry<TKey>`; in DI `AddResiliencePipeline("name", ...)` |

- HTTP: `Microsoft.Extensions.Http.Polly` (`AddPolicyHandler`, `AddTransientHttpErrorPolicy`) is deprecated; use
  `Microsoft.Extensions.Http.Resilience`: `AddStandardResilienceHandler()` for the default stack, or
  `AddResilienceHandler("name", builder => ...)` for a custom one.
- Do not stack a Polly retry on a client that already retries; disable retries for non-idempotent methods.
- Detail: [../runtime/caching-resilience.md](../runtime/caching-resilience.md#resilience-pipelines-with-polly-v8), [../runtime/networking-http.md](../runtime/networking-http.md#http-resilience).

## IMemoryCache to HybridCache

`HybridCache` (package `Microsoft.Extensions.Caching.Hybrid`, `services.AddHybridCache()`) adds an in-process L1, an optional
shared L2 through `IDistributedCache`, stampede protection and tags.

```csharp
// Before
Product? product = await memoryCache.GetOrCreateAsync($"product:{id}", async (ICacheEntry entry) =>
{
    entry.AbsoluteExpirationRelativeToNow = TimeSpan.FromMinutes(5);
    return await store.LoadAsync(id, cancellationToken);
});

// After
Product product = await hybridCache.GetOrCreateAsync(
    $"product:{id}",
    async (CancellationToken token) => await store.LoadAsync(id, token),
    new HybridCacheEntryOptions { Expiration = TimeSpan.FromMinutes(5) },
    cancellationToken: cancellationToken);
```

| Difference | Effect |
|---|---|
| Stampede protection | One factory call per key per instance; the factory token cancels only when all waiters cancel |
| Copies, not references | With serialization each hit deserializes a fresh object (mark a type `sealed` and `[ImmutableObject(true)]` to reuse instances) |
| Serialization | Needed for L2; System.Text.Json by default; configure a source-generated serializer for AOT |
| Limits | Entries over `MaximumPayloadBytes` (1 MB) or keys over `MaximumKeyLength` (1024) bypass the cache |
| No eviction callbacks or size limits | Keep `IMemoryCache` for those cases and for non-serializable values |
| Invalidation | `RemoveAsync` and tags (`RemoveByTagAsync`); L1 invalidation is per server |

Detail: [../runtime/caching-resilience.md](../runtime/caching-resilience.md#hybridcache); choice table:
[../decision-guides.md](../decision-guides.md#imemorycache-hybridcache-or-idistributedcache).

## ILogger interpolation to LoggerMessage

```csharp
// Before: allocates and loses structure
logger.LogInformation($"Order {order.Id} shipped to {order.Customer}");

// Step 1: structured template
logger.LogInformation("Order {OrderId} shipped to {Customer}", order.Id, order.Customer);

// Step 2: source-generated (hot paths, libraries, stable event ids); the class must be partial
[LoggerMessage(EventId = 2001, Level = LogLevel.Information, Message = "Order {OrderId} shipped to {Customer}")]
private static partial void LogOrderShipped(ILogger logger, int orderId, string customer);
```

- Turn on analyzers to drive the migration: CA2254 (the template must be constant), CA1848 (use `LoggerMessage` for
  performance), CA1873 (avoid expensive argument evaluation) ([../diagnostics/analyzers-ca-ide.md](../diagnostics/analyzers-ca-ide.md)).
- Pass exceptions as the exception parameter, keep event ids unique, and never log secrets; classify sensitive values and
  redact them ([../runtime/logging-diagnostics-telemetry.md](../runtime/logging-diagnostics-telemetry.md#loggermessage-source-generator)).
- Check: logging analyzers are clean and a test asserts the important events ([../testing-recipes.md](../testing-recipes.md#g-logging-assertions-with-fakelogger)).

## Authentication handler changes

| Release | Change | Action |
|---|---|---|
| 8 | `ISystemClock` is obsolete | Use `TimeProvider`; custom `AuthenticationHandler<T>` subclasses use the constructor without a clock |
| 8 | Security token events return a `JsonWebToken` | Update casts in JWT bearer event handlers that assumed `JwtSecurityToken` |
| 8 | `MapIdentityApi<TUser>` added | Optional for new Identity endpoints |
| 9 | `DefaultKeyResolution.ShouldGenerateNewKey` altered meaning | Review custom Data Protection key resolution |
| 10 | Cookie authentication returns 401 or 403 for known API endpoints instead of redirecting | Update clients that expected a 302 login redirect |
| 10 | Passkeys (WebAuthn) in Identity; Identity and authentication metrics | Optional; add alerts on the metrics |
| 11 | Identity external login keys use ordinal equality; passkey sign-in enforces email or phone confirmation and lockout; OpenID Connect `max_age` validates `auth_time`; Identity lockout honors a registered `TimeProvider` | Re-test sign-in flows and custom stores |

Custom handlers derive from `AuthenticationHandler<TOptions>` (constructor takes `IOptionsMonitor<TOptions>`,
`ILoggerFactory`, `UrlEncoder`) and implement `HandleAuthenticateAsync`. Prefer the framework handlers (JWT bearer, cookies,
OpenID Connect) over custom ones. Detail: [../aspnetcore/security-auth.md](../aspnetcore/security-auth.md).

## Obsolete APIs per release

Full catalogue with replacements: [../deprecations.md](../deprecations.md). ASP.NET Core items:

| Release | Obsolete, deprecated or removed | Replacement |
|---|---|---|
| 8 | `ConcurrencyLimiterMiddleware` (obsolete), `ISystemClock` | Rate limiter concurrency limiter; `TimeProvider` |
| 10 | `WithOpenApi`; MVC API analyzers and `IncludeOpenAPIAnalyzers` | Metadata methods and transformers |
| 10 | `IActionContextAccessor`, `ActionContextAccessor` | Resolve what you need from `HttpContext` or endpoint metadata |
| 10 | `IPNetwork`, `ForwardedHeadersOptions.KnownNetworks` | `System.Net.IPNetwork`, `KnownIPNetworks` |
| 10 | `WebHostBuilder`, `IWebHost`, `WebHost` | `WebApplicationBuilder` or `HostBuilder` |
| 10 | Razor runtime compilation; `Microsoft.Extensions.ApiDescription.Client` package | Build-time compilation (`razor` skill); generate clients another way |
| 11 | `ConcurrencyLimiter` middleware removed; MVC compatibility options removed; `ModelMetadataIdentity.ForProperty` overload removed | Rate limiter; remove the options; use the supported overload |
| — | `Microsoft.AspNetCore.Grpc.Swagger` (experimental package) deprecated, no direct replacement; the release was not verified | Swashbuckle for OpenAPI over transcoded endpoints; see [../aspnetcore/realtime-signalr-grpc.md](../aspnetcore/realtime-signalr-grpc.md) |

## ASP.NET Core breaking changes 8 to 11

Overview pages: [8](https://learn.microsoft.com/en-us/aspnet/core/breaking-changes/8/overview),
[9](https://learn.microsoft.com/en-us/aspnet/core/breaking-changes/9/overview),
[10](https://learn.microsoft.com/en-us/aspnet/core/breaking-changes/10/overview),
[11](https://learn.microsoft.com/en-us/aspnet/core/breaking-changes/11/overview). Behavioral unless noted; the list for each
release is not exhaustive.

| Release | Change | What to check |
|---|---|---|
| 8 | Forwarded headers middleware ignores `X-Forwarded-*` from unknown proxies | Set `KnownProxies` or `KnownIPNetworks` behind a proxy |
| 8 | HTTP logging needs `AddHttpLogging()`; rate limiting needs `AddRateLimiter` | Register the services |
| 8 | `IFormFile` parameters in minimal APIs require antiforgery checks | Add antiforgery or `DisableAntiforgery()` for token-authenticated APIs |
| 9 | `HostBuilder` enables `ValidateOnBuild` and `ValidateScopes` in Development | Fix captive dependencies |
| 9 | Middleware types with multiple constructors; dev cert export no longer creates a folder | Mark the constructor used; fix scripts |
| 10 | Cookie login redirects disabled for known API endpoints | Clients expecting 302 |
| 10 | Exception diagnostics suppressed when `TryHandleAsync` returns `true` | Log inside the handler; `SuppressDiagnosticsCallback` customizes it |
| 10 | `WithOpenApi`, `IActionContextAccessor`, `IPNetwork`, `WebHostBuilder`, Razor runtime compilation (source incompatible) | [Obsolete APIs](#obsolete-apis-per-release) |
| 11 | `OpenApiVersion` defaults to 3.2; `Microsoft.OpenApi` 3.x (source incompatible); every `ProducesResponseType` per status code is emitted; no trailing slash on the server URL when `PathBase` is empty | Pin the version; port transformers; regenerate clients |
| 11 | `ConcurrencyLimiter` removed; MVC compatibility options removed (binary and source incompatible) | Use the rate limiter; delete the options |
| 11 | Kestrel tightens HTTP protocol compliance; HTTP.sys exposes the TLS channel-binding token by default | Re-test unusual clients and proxies |
| 11 | Response compression always emits `Vary: Accept-Encoding`; hosting emits OpenTelemetry HTTP semantic-convention tags by default | Check CDN cache keys and dashboards that match tag names |
| 11 | Passkey sign-in enforces confirmation and lockout; OpenID Connect `max_age` validates `auth_time`; Identity external login keys use ordinal equality | [Authentication handler changes](#authentication-handler-changes) |
| 11 | SqlClient Active Directory authentication moved to a separate package | Add the package for Entra authentication |

Blazor-only changes in the same lists belong to the `razor` skill. Feature index per release:
[../aspnetcore/versions.md](../aspnetcore/versions.md).

## Sources

- [Migrate from ASP.NET Core 5.0 to 6.0 (minimal hosting)](https://learn.microsoft.com/en-us/aspnet/core/migration/50-to-60)
- [WebHostBuilder, IWebHost, and WebHost are obsolete](https://learn.microsoft.com/en-us/aspnet/core/breaking-changes/10/webhostbuilder-deprecated)
- [Breaking changes in ASP.NET Core 8](https://learn.microsoft.com/en-us/aspnet/core/breaking-changes/8/overview)
- [Breaking changes in ASP.NET Core 9](https://learn.microsoft.com/en-us/aspnet/core/breaking-changes/9/overview)
- [Breaking changes in ASP.NET Core 10](https://learn.microsoft.com/en-us/aspnet/core/breaking-changes/10/overview)
- [Breaking changes in ASP.NET Core 11](https://learn.microsoft.com/en-us/aspnet/core/breaking-changes/11/overview)
- [Compare minimal APIs and controller-based APIs](https://learn.microsoft.com/en-us/aspnet/core/fundamentals/apis)
- [Migrate from Newtonsoft.Json to System.Text.Json](https://learn.microsoft.com/en-us/dotnet/standard/serialization/system-text-json/migrate-from-newtonsoft)
- [Generate OpenAPI documents](https://learn.microsoft.com/en-us/aspnet/core/fundamentals/openapi/aspnetcore-openapi)
- [IHttpClientFactory with .NET](https://learn.microsoft.com/en-us/dotnet/core/extensions/httpclient-factory)
- [Resilience in .NET (deprecation of Microsoft.Extensions.Http.Polly)](https://learn.microsoft.com/en-us/dotnet/core/resilience/)
- [Polly: migration from v7 to v8](https://www.pollydocs.org/migration-v8.html)
- [HybridCache library in ASP.NET Core](https://learn.microsoft.com/en-us/aspnet/core/performance/caching/hybrid)
- [High-performance logging with LoggerMessage](https://learn.microsoft.com/en-us/dotnet/core/extensions/high-performance-logging)

Verified against .NET SDK 11.0.100 documentation (C# 15, .NET 11) on 2026-12-02.
