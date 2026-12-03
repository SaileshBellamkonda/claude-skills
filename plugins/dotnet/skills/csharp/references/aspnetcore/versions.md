# ASP.NET Core Versions and Feature Index

Which ASP.NET Core release introduced which feature, with a pointer to the reference file that covers it.
Applies to: ASP.NET Core 5–11

## Contents

- [Release model](#release-model)
- [ASP.NET Core 5](#aspnet-core-5)
- [ASP.NET Core 6](#aspnet-core-6)
- [ASP.NET Core 7](#aspnet-core-7)
- [ASP.NET Core 8](#aspnet-core-8)
- [ASP.NET Core 9](#aspnet-core-9)
- [ASP.NET Core 10](#aspnet-core-10)
- [ASP.NET Core 11](#aspnet-core-11)
- [Minimal APIs evolution](#minimal-apis-evolution)
- [OpenAPI evolution](#openapi-evolution)
- [Notable breaking changes](#notable-breaking-changes)
- [Sources](#sources)

## Release model

- ASP.NET Core ships in lockstep with .NET: ASP.NET Core 10 is `net10.0`, ASP.NET Core 11 is `net11.0`.
- .NET 10 is the LTS release (GA 2025-11). .NET 11 reached GA on 2026-11-10. Support dates and TFM guidance:
  [../runtime/versions.md](../runtime/versions.md).
- Razor views, Razor Pages and Blazor components are out of scope for this skill; use the `razor` skill when it is
  installed. Items in release notes that only concern Blazor are not indexed here.
- Native AOT status of each web feature: [../aot/aspnetcore-and-hosting-aot.md](../aot/aspnetcore-and-hosting-aot.md).

## ASP.NET Core 5

| Feature | File |
|---|---|
| `HttpRequest.ReadFromJsonAsync` and `HttpResponse.WriteAsJsonAsync` JSON helpers | [minimal-apis.md](minimal-apis.md) |
| Swagger UI (Swashbuckle) added to the Web API template | [openapi.md](openapi.md) |
| `Startup`-based generic host remains the template model | [hosting-middleware-routing.md](hosting-middleware-routing.md) |

## ASP.NET Core 6

| Feature | File |
|---|---|
| Minimal hosting model: `WebApplication`, `WebApplicationBuilder`, top-level `Program.cs`, implicit `UseRouting` and `UseEndpoints` | [hosting-middleware-routing.md](hosting-middleware-routing.md) |
| Minimal APIs: `MapGet`, `MapPost`, lambda handlers, `Results` helpers | [minimal-apis.md](minimal-apis.md) |
| HTTP logging middleware (`UseHttpLogging`) and W3C logging | [errors-problem-details-health.md](errors-problem-details-health.md) |
| HTTP/3 in Kestrel as a preview feature | [hosting-middleware-routing.md](hosting-middleware-routing.md) |

## ASP.NET Core 7

| Feature | File |
|---|---|
| Endpoint filters (`AddEndpointFilter`, `IEndpointFilter`) | [minimal-apis.md](minimal-apis.md) |
| `MapGroup` route groups | [minimal-apis.md](minimal-apis.md) |
| `TypedResults` and `Results<T1,T2>` union return types | [minimal-apis.md](minimal-apis.md) |
| `[AsParameters]`, `IFormFile`, `Stream` and `PipeReader` binding | [minimal-apis.md](minimal-apis.md) |
| Rate limiting middleware, output caching, request decompression | [performance-caching-rate-limiting.md](performance-caching-rate-limiting.md) |
| `AddProblemDetails` and `IProblemDetailsService` | [errors-problem-details-health.md](errors-problem-details-health.md) |
| gRPC JSON transcoding | [realtime-signalr-grpc.md](realtime-signalr-grpc.md) |
| HTTP/3 fully supported (still opt-in) | [hosting-middleware-routing.md](hosting-middleware-routing.md) |
| `dotnet user-jwts` development tokens | [security-auth.md](security-auth.md) |

## ASP.NET Core 8

| Feature | File |
|---|---|
| `[FromForm]` binding and the antiforgery middleware (`AddAntiforgery`, `UseAntiforgery`) | [minimal-apis.md](minimal-apis.md), [security-auth.md](security-auth.md) |
| `MapIdentityApi<TUser>` Identity API endpoints | [security-auth.md](security-auth.md) |
| `IExceptionHandler` | [errors-problem-details-health.md](errors-problem-details-health.md) |
| `IAuthorizationRequirementData` | [security-auth.md](security-auth.md) |
| Keyed services (`[FromKeyedServices]`) | [minimal-apis.md](minimal-apis.md) |
| `ShortCircuit()` and `MapShortCircuit` | [hosting-middleware-routing.md](hosting-middleware-routing.md) |
| `CreateSlimBuilder`, `CreateEmptyBuilder`, Request Delegate Generator, `webapiaot` template | [hosting-middleware-routing.md](hosting-middleware-routing.md) |
| `HTTP_PORTS` and `HTTPS_PORTS` configuration keys | [hosting-middleware-routing.md](hosting-middleware-routing.md) |
| Built-in `System.Diagnostics.Metrics` meters | [errors-problem-details-health.md](errors-problem-details-health.md) |
| `IHttpLoggingInterceptor`, `HttpLoggingFields.Duration`, `CombineLogs` | [errors-problem-details-health.md](errors-problem-details-health.md) |
| Request timeouts middleware, Redis output cache store | [performance-caching-rate-limiting.md](performance-caching-rate-limiting.md) |
| SignalR stateful reconnect | [realtime-signalr-grpc.md](realtime-signalr-grpc.md) |
| Kestrel named pipes, certificate file watching, SNI host name | [hosting-middleware-routing.md](hosting-middleware-routing.md) |

## ASP.NET Core 9

| Feature | File |
|---|---|
| `MapStaticAssets` (build-time compression, content ETags) | [hosting-middleware-routing.md](hosting-middleware-routing.md) |
| Built-in OpenAPI document generation (`Microsoft.AspNetCore.OpenApi`); Swashbuckle removed from templates | [openapi.md](openapi.md) |
| `ExceptionHandlerOptions.StatusCodeSelector` | [errors-problem-details-health.md](errors-problem-details-health.md) |
| `TypedResults.InternalServerError`; `ProducesProblem` on route groups | [minimal-apis.md](minimal-apis.md) |
| `DisableHttpMetrics`; improved Kestrel connection metrics | [errors-problem-details-health.md](errors-problem-details-health.md) |
| SignalR: trimming and Native AOT, polymorphic hub parameters, `ActivitySource` | [realtime-signalr-grpc.md](realtime-signalr-grpc.md) |
| Middleware keyed DI; Data Protection key deletion (`IDeletableKeyManager`) | [hosting-middleware-routing.md](hosting-middleware-routing.md), [security-auth.md](security-auth.md) |
| OpenID Connect Pushed Authorization Requests; ASP0026 analyzer | [security-auth.md](security-auth.md) |
| `HybridCache` library (`Microsoft.Extensions.Caching.Hybrid`), documented for ASP.NET Core 9 and later | [../runtime/caching-resilience.md](../runtime/caching-resilience.md) |

## ASP.NET Core 10

| Feature | File |
|---|---|
| `AddValidation()` built-in validation for Minimal APIs; `DisableValidation()` | [minimal-apis.md](minimal-apis.md) |
| `TypedResults.ServerSentEvents` | [minimal-apis.md](minimal-apis.md) |
| OpenAPI 3.1 default, YAML endpoint, XML doc comments, `GetOrCreateSchemaAsync`, Microsoft.OpenApi 2.0 | [openapi.md](openapi.md) |
| Cookie auth returns 401/403 (not redirects) for API endpoints | [security-auth.md](security-auth.md) |
| Passkeys (WebAuthn) in ASP.NET Core Identity; Identity and auth metrics | [security-auth.md](security-auth.md) |
| `public partial class Program` source-generated for tests; `WebApplicationFactory.UseKestrel` | [testing.md](testing.md) |
| `.localhost` TLD support in Kestrel; memory pool eviction; PipeReader JSON parsing | [hosting-middleware-routing.md](hosting-middleware-routing.md) |
| `ExceptionHandlerOptions.SuppressDiagnosticsCallback` | [errors-problem-details-health.md](errors-problem-details-health.md) |
| `Microsoft.AspNetCore.JsonPatch.SystemTextJson` | [controllers-web-api.md](controllers-web-api.md) |
| `RedirectHttpResult.IsLocalUrl` | [security-auth.md](security-auth.md) |

## ASP.NET Core 11

| Feature | File |
|---|---|
| OpenAPI 3.2 default (Microsoft.OpenApi 3.x), HTTP QUERY, multiple responses per status code, binary responses | [openapi.md](openapi.md) |
| Async validation, validation localization, `[ShortCircuit]`, filters run on binding failure | [minimal-apis.md](minimal-apis.md) |
| C# union types as JSON request bodies | [minimal-apis.md](minimal-apis.md) |
| SignalR authentication refresh without reconnect; cancellable invocations | [realtime-signalr-grpc.md](realtime-signalr-grpc.md) |
| Zstandard request and response compression; `Vary: Accept-Encoding` always emitted; accurate `Retry-After` | [performance-caching-rate-limiting.md](performance-caching-rate-limiting.md) |
| `IOutputCachePolicyProvider` | [performance-caching-rate-limiting.md](performance-caching-rate-limiting.md) |
| Native OpenTelemetry HTTP semantic conventions without the instrumentation package | [errors-problem-details-health.md](errors-problem-details-health.md) |
| Non-throwing HTTP/1.1 parser; trailer header timeouts; TLS channel binding; `UseTlsClientHelloListener` | [hosting-middleware-routing.md](hosting-middleware-routing.md) |
| `UseExceptionHandler` preserves `BadHttpRequestException.StatusCode` | [errors-problem-details-health.md](errors-problem-details-health.md) |
| `WebApplicationFactory` early configuration hook (`ConfigureWebApplicationBuilder`) | [testing.md](testing.md) |
| `Microsoft.AspNetCore.Grpc.Swagger` deprecated | [realtime-signalr-grpc.md](realtime-signalr-grpc.md) |
| Identity uses `TimeProvider`; experimental device-bound sessions | [security-auth.md](security-auth.md) |

## Minimal APIs evolution

| Release | Additions |
|---|---|
| 6 | `MapGet`/`MapPost`/`MapPut`/`MapDelete`, lambda handlers, `Results.*`, `WebApplication` |
| 7 | Endpoint filters, `MapGroup`, `TypedResults`, `Results<T1,T2>`, `[AsParameters]`, `IFormFile`/`Stream`/`PipeReader` binding |
| 8 | `[FromForm]` with antiforgery, complex form types, `[FromKeyedServices]`, `ShortCircuit`, Request Delegate Generator (AOT) |
| 9 | `TypedResults.InternalServerError`, `ProducesProblem` on groups, built-in OpenAPI |
| 10 | `AddValidation()`, `TypedResults.ServerSentEvents`, empty-string form values bind to `null` for nullable value types |
| 11 | Async validation, validation localization, `[ShortCircuit]`, endpoint filters see binding failures, union-type bodies |

## OpenAPI evolution

| Release | Change |
|---|---|
| 5–8 | Third-party only (Swashbuckle, NSwag); Swashbuckle shipped in templates |
| 9 | `Microsoft.AspNetCore.OpenApi`: `AddOpenApi`, `MapOpenApi`, transformers, multiple documents; Swashbuckle dropped from templates |
| 10 | OpenAPI 3.1 default, JSON Schema 2020-12, YAML via `.yaml` route, XML doc comments, Microsoft.OpenApi 2.0; `WithOpenApi()` deprecated |
| 11 | OpenAPI 3.2 default, Microsoft.OpenApi 3.x, `OpenApiGenerationEnvironment`, `[Obsolete]` mapped to `deprecated` |

Details and migration notes: [openapi.md](openapi.md).

## Notable breaking changes

ASP.NET Core 10 (behavioral unless noted):

- Cookie login redirects disabled for known API endpoints (401/403 instead of 302).
- `WithOpenApi` extension deprecated (source incompatible); MVC API analyzers and `IncludeOpenAPIAnalyzers` deprecated.
- Exception diagnostics suppressed when `IExceptionHandler.TryHandleAsync` returns `true`.
- `IActionContextAccessor` obsolete; `IPNetwork` and `ForwardedHeadersOptions.KnownNetworks` obsolete (use `KnownIPNetworks`).
- `WebHostBuilder`, `IWebHost` and `WebHost` obsolete; Razor runtime compilation obsolete;
  `Microsoft.Extensions.ApiDescription.Client` deprecated.

ASP.NET Core 11:

- `OpenApiVersion` defaults to `OpenApi3_2`; Microsoft.OpenApi upgraded to 3.x (source incompatible for custom transformers);
  every `ProducesResponseType` entry per status code is emitted; server URL has no trailing slash when `PathBase` is empty.
- `ConcurrencyLimiter` middleware removed (binary and source incompatible); use the rate limiter's concurrency limiter.
- MVC compatibility options removed; obsolete `ModelMetadataIdentity.ForProperty` overload removed.
- Kestrel tightens HTTP protocol compliance; response compression always emits `Vary: Accept-Encoding`.
- Hosting emits OpenTelemetry HTTP semantic-convention tags by default.
- Passkey sign-in enforces email/phone confirmation and lockout; OpenID Connect `max_age` validates `auth_time`;
  Identity external login keys use ordinal equality.
- HTTP.sys enables TLS channel binding token exposure by default.

Microsoft states its .NET 11 list is not exhaustive; check the breaking-changes pages before upgrading.

## Sources

- [What's new in ASP.NET Core 9](https://learn.microsoft.com/en-us/aspnet/core/release-notes/aspnetcore-9.0)
- [What's new in ASP.NET Core 8](https://learn.microsoft.com/en-us/aspnet/core/release-notes/aspnetcore-8.0)
- [What's new in ASP.NET Core 10](https://learn.microsoft.com/en-us/aspnet/core/release-notes/aspnetcore-10.0)
- [What's new in ASP.NET Core 11](https://learn.microsoft.com/en-us/aspnet/core/release-notes/aspnetcore-11)
- [Breaking changes in ASP.NET Core 10](https://learn.microsoft.com/en-us/aspnet/core/breaking-changes/10/overview)
- [Breaking changes in ASP.NET Core 11](https://learn.microsoft.com/en-us/aspnet/core/breaking-changes/11/overview)
- [Generate OpenAPI documents](https://learn.microsoft.com/en-us/aspnet/core/fundamentals/openapi/aspnetcore-openapi)

Verified against .NET SDK 11.0.100 documentation (C# 15, .NET 11) on 2026-12-02.
