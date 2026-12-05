# Hosting, Middleware and Routing

`WebApplication` builders, the middleware pipeline and its order, writing middleware, endpoint routing, Kestrel, environments, forwarded headers and `HttpContext` rules.
Applies to: ASP.NET Core 6–11

## Contents

- [Builders](#builders)
- [Middleware order](#middleware-order)
- [Static files and MapStaticAssets](#static-files-and-mapstaticassets)
- [Writing middleware](#writing-middleware)
- [Endpoint routing](#endpoint-routing)
- [Kestrel](#kestrel)
- [Environments and configuration](#environments-and-configuration)
- [Forwarded headers behind proxies](#forwarded-headers-behind-proxies)
- [Application lifetime](#application-lifetime)
- [HttpContext rules](#httpcontext-rules)
- [Performance](#performance)
- [Sources](#sources)

## Builders

`ASP.NET Core 6+`: one `Program.cs`, no `Startup`. Pick the lightest builder that fits.

| Factory | Version | Includes |
|---|---|---|
| `WebApplication.CreateBuilder(args)` | 6 | Kestrel with HTTPS and HTTP/3 support, full configuration chain, logging providers, IIS integration, default DI validation in Development |
| `WebApplication.CreateSlimBuilder(args)` | 8 | `appsettings*.json`, user secrets, console logging, logging configuration; no HTTPS or HTTP/3 until added |
| `WebApplication.CreateEmptyBuilder(options)` | 8 | Nothing; every service and middleware is explicit |

```csharp
WebApplicationBuilder builder = WebApplication.CreateBuilder(args);
builder.Services.AddProblemDetails();

WebApplication app = builder.Build();
app.UseExceptionHandler();
app.MapGet("/", () => "ok");
app.Run();
```

```csharp
// Slim: add back only what is needed (typical for Native AOT behind a TLS-terminating proxy).
WebApplicationBuilder builder = WebApplication.CreateSlimBuilder(args);
builder.WebHost.UseKestrelHttpsConfiguration();   // HTTPS
builder.WebHost.UseQuic();                         // HTTP/3

// Empty: nothing is registered for you.
WebApplicationBuilder empty = WebApplication.CreateEmptyBuilder(new WebApplicationOptions());
empty.WebHost.UseKestrelCore();
```

- Prefer `CreateBuilder` unless binary size or startup is a measured concern. `CreateSlimBuilder` and
  `CreateEmptyBuilder` exist for Native AOT: [../aot/aspnetcore-and-hosting-aot.md](../aot/aspnetcore-and-hosting-aot.md).
- `WebHostBuilder`, `IWebHost` and `WebHost` are obsolete since `.NET 10`; use `WebApplication`.
- Services, options and configuration are the generic-host topics in
  [../runtime/hosting-di-configuration.md](../runtime/hosting-di-configuration.md).
- `WebApplication` adds middleware for you: the developer exception page in Development, `UseRouting` at the start of the
  pipeline and endpoints at the end, and `UseAuthentication`/`UseAuthorization` when the respective services are
  registered. Routes added directly to `app` run at the end of the pipeline. Call `UseRouting()` yourself only to
  control where route matching happens, and call `UseAuthentication`/`UseAuthorization` explicitly whenever `UseCors`
  is present so the order stays correct.

## Middleware order

Middleware runs in registration order on the request and in reverse on the response. Order is a security and
correctness concern, not style.

```csharp
WebApplication app = builder.Build();

app.UseForwardedHeaders();                      // 1. only when behind a proxy; first
if (app.Environment.IsDevelopment())
{
    app.UseDeveloperExceptionPage();            //    implicit in Development with WebApplication
}
else
{
    app.UseExceptionHandler();                  // 2. catches everything below
    app.UseHsts();                              //    adds Strict-Transport-Security
}

app.UseHttpsRedirection();
app.UseStatusCodePages();                       //    optional, ProblemDetails for empty 4xx/5xx
app.MapStaticAssets();                          //    .NET 9; or UseStaticFiles() earlier in the pipeline
app.UseRouting();                               // 3. route matching
app.UseRequestLocalization();                   //    before anything that reads the culture
app.UseRateLimiter();                           //    after UseRouting when endpoint policies are used
app.UseCors();                                  // 4. CORS, then authn, then authz, in this order
app.UseAuthentication();
app.UseAuthorization();
app.UseAntiforgery();                           //    .NET 8; after authn and authz
app.UseResponseCompression();
app.UseOutputCache();                           //    after UseCors (and UseRouting)
app.UseRequestTimeouts();                       //    .NET 8; after UseRouting

app.MapControllers();                           // 5. endpoints last
app.Run();
```

Rules from the framework documentation:

- Exception handling first so it wraps everything after it; HSTS and HTTPS redirection before anything that serves content.
- `UseCors`, `UseAuthentication`, `UseAuthorization` must appear in that order, and `UseCors` before response caching so
  cached responses still carry CORS headers.
- `UseRateLimiter` goes after `UseRouting` when `[EnableRateLimiting]`/`RequireRateLimiting` is used; a global limiter
  alone may run before routing.
- `UseRequestLocalization` before middleware that reads the culture (for example static files).
- Authentication does not short-circuit anonymous requests; authorization is applied when the endpoint is selected.
- Compression and caching order depends on intent: caching before compression stores one compressed representation per
  algorithm, compression before caching stores one body and compresses per request.
- Forwarded headers run before middleware that reads scheme, host or client IP (HTTPS redirection, auth redirects, rate
  limit partitions).
- Antiforgery after authentication and authorization.

## Static files and MapStaticAssets

`ASP.NET Core 9+`: `MapStaticAssets()` is an endpoint-based replacement for `UseStaticFiles()` for assets known at
build or publish time.

| | `MapStaticAssets` (9) | `UseStaticFiles` |
|---|---|---|
| Compression | Build-time: gzip in development, gzip plus brotli on publish | None (use response compression) |
| ETag | Content-based (SHA-256 of the file) | Last-modified based |
| Source | Assets the build knows about | Any file provider: disk, embedded, `wwwroot` at runtime |

- Use both when an app serves assets from outside the build output. Order `UseStaticFiles` before routing so it
  short-circuits early; `MapStaticAssets` is mapped like an endpoint.
- Disable or filter build-time compression with `<CompressionEnabled>false</CompressionEnabled>` or
  `<CompressionExcludePatterns>$(CompressionExcludePatterns);**\*.js</CompressionExcludePatterns>`.
- `UseCors` interacts with `UseStaticFiles` order; see [security-auth.md](security-auth.md#cors).

## Writing middleware

Prefer a middleware class over large inline lambdas. Two shapes exist.

Convention-based (default; one instance for the app lifetime):

```csharp
public sealed class RequestTimingMiddleware(RequestDelegate next, ILogger<RequestTimingMiddleware> logger)
{
    public async Task InvokeAsync(HttpContext context, TimeProvider timeProvider)
    {
        long start = timeProvider.GetTimestamp();
        try
        {
            await next(context);
        }
        finally
        {
            TimeSpan elapsed = timeProvider.GetElapsedTime(start);
            logger.LogInformation("{Path} took {Elapsed} ms", context.Request.Path, elapsed.TotalMilliseconds);
        }
    }
}

app.UseMiddleware<RequestTimingMiddleware>();
```

- Constructor parameters are singleton-safe services. Scoped and transient services go on `Invoke`/`InvokeAsync` after
  `HttpContext`. `ASP.NET Core 9+`: both support `[FromKeyedServices("key")]`.
- The method must return `Task` (or `ValueTask`) and take `HttpContext` first.

`IMiddleware` (factory-activated, per request, DI-managed lifetime):

```csharp
public sealed class TenantMiddleware(ITenantStore store) : IMiddleware
{
    public async Task InvokeAsync(HttpContext context, RequestDelegate next)
    {
        context.Items["tenant"] = await store.ResolveAsync(context.Request.Host.Host, context.RequestAborted);
        await next(context);
    }
}

builder.Services.AddScoped<TenantMiddleware>();   // registration is required
app.UseMiddleware<TenantMiddleware>();
```

| Choose | When |
|---|---|
| Convention class | Default; no per-request allocation; scoped deps via `InvokeAsync` parameters |
| `IMiddleware` | Middleware itself needs a scoped lifetime or must be swapped in tests |
| `app.Use(...)` lambda | Tiny, local cross-cutting logic |
| `app.Run`, `Map`, `MapWhen`, `UseWhen` | Terminal delegate; branch by path or predicate (`UseWhen` rejoins the main pipeline) |

Pitfalls:

- Never call `next` after the response has started writing the body, and never change status or headers once
  `context.Response.HasStarted` is `true`; use `context.Response.OnStarting(...)` to set headers late.
- Do not write to the response and also call `next`; short-circuit by not calling it.
- Pass `context.RequestAborted` to async calls so abandoned requests stop work.
- Per-endpoint behavior belongs on endpoint metadata (`WithMetadata`, filters), read with
  `context.GetEndpoint()?.Metadata.GetMetadata<T>()`, not on path string checks.

## Endpoint routing

Route templates: `{name}` parameter, `{id?}` optional, `{id=5}` default, `{**slug}` catch-all (slashes preserved),
`{name:constraint}`. Parameters need a literal between them. Literals match case-insensitively.

| Constraint | Example |
|---|---|
| `int`, `long`, `bool`, `guid`, `datetime`, `decimal`, `double`, `float` | `{id:int}` |
| `min(n)`, `max(n)`, `range(a,b)` | `{age:range(18,120)}` |
| `minlength(n)`, `maxlength(n)`, `length(a,b)` | `{code:length(8,16)}` |
| `alpha`, `regex(...)`, `file`, `nonfile`, `required` | `{name:alpha}` |

- Constraints disambiguate routes; they are not validation. A failed constraint yields 404, not 400. Validate in the
  handler or with [minimal API validation](minimal-apis.md#built-in-validation).
- Pass a timeout to any regex that touches untrusted input.
- A literal segment outranks a parameter: with `/runs/{id}/terminate` and `/runs/{id}/{executionId}`, the execution id
  `terminate` can never reach the second route. Keep literal action segments out of a parameter's value space.
- Ids that can contain `/` or be `.`/`..` do not survive as path segments. Kestrel decodes the path except `%2F`, then
  removes dot segments (`%2E%2E` included); route values are raw substrings of that path, so a handler sees the literal
  text `%2F`. A proxy that normalizes before forwarding (nginx `proxy_pass` with a URI part) turns `%2F` into `/`, and
  the route stops matching. Carry such ids in the query string or body, or encode them (Base64Url).
- Custom constraint: implement `IRouteConstraint`, register `services.AddRouting(o => o.ConstraintMap.Add("noZeroes", typeof(NoZeroesConstraint)))`.
  Parameter transformers implement `IOutboundParameterTransformer` and register the same way (for kebab-case URLs).
- Group endpoints with `MapGroup` (prefix, auth, filters, tags): [minimal-apis.md](minimal-apis.md#route-groups).
- Host and port matching: `.RequireHost("contoso.com")`, `.RequireHost("*:8080")`. The `Host` header can be spoofed; do
  not treat it as authorization.
- Name endpoints (`.WithName("GetTodo")`) and build URLs with the singleton `LinkGenerator`
  (`GetPathByName`, `GetUriByName`); names must be unique or startup throws.
- Short-circuit routing (`ASP.NET Core 8+`) runs the endpoint immediately, skipping the rest of the pipeline:

```csharp
app.MapGet("/ping", () => "pong").ShortCircuit();
app.MapShortCircuit(404, "robots.txt", "favicon.ico");   // cheap 404 for common probes
```

  It throws `InvalidOperationException` when the endpoint carries `[Authorize]` or CORS metadata. `ASP.NET Core 11`:
  `[ShortCircuit]` (optionally `[ShortCircuit(404)]`) as an attribute on controllers and handlers.

## Kestrel

Endpoints, in order of precedence: code (`Listen*`) over `ASPNETCORE_URLS`/`urls` over `HTTP_PORTS`/`HTTPS_PORTS`.

```csharp
builder.WebHost.ConfigureKestrel(options =>
{
    options.ListenAnyIP(8080);                                        // HTTP
    options.ListenAnyIP(8443, listen =>
    {
        listen.Protocols = HttpProtocols.Http1AndHttp2AndHttp3;       // HTTP/3 is opt-in
        listen.UseHttps();
    });
    options.Limits.MaxRequestBodySize = 10_000_000;                   // default 30,000,000 bytes
    options.Limits.RequestHeadersTimeout = TimeSpan.FromSeconds(30);  // default 30 s
    options.Limits.KeepAliveTimeout = TimeSpan.FromMinutes(2);        // default 2 min
});
```

```json
{
  "Kestrel": {
    "Endpoints": {
      "Http": { "Url": "http://*:8080" },
      "Https": { "Url": "https://*:8443", "Protocols": "Http1AndHttp2" }
    }
  }
}
```

- `ASPNETCORE_HTTP_PORTS=8080;8081` and `ASPNETCORE_HTTPS_PORTS=8443` (`ASP.NET Core 8+`) bind all interfaces with only a port
  number. Do not confuse `HTTPS_PORTS` (what Kestrel listens on) with `HTTPS_PORT` (the target of HTTPS redirection).
  Official container images listen on port 8080 from `.NET 8`; see
  [../runtime/deployment-publishing.md](../runtime/deployment-publishing.md).
- HTTP/3 needs HTTPS, MsQuic on the host and is advertised through `Alt-Svc`; the first request still uses HTTP/1.1 or
  HTTP/2. Always enable it next to HTTP/1.1 and HTTP/2. `UseQuic(...)` tunes the transport. If the platform lacks QUIC
  support Kestrel silently falls back. `.NET 11`: Kestrel starts HTTP/3 requests without waiting for the control stream.
- Limits worth setting deliberately: `MaxRequestBodySize` (override per endpoint with `[RequestSizeLimit]` or
  `IHttpMaxRequestBodySizeFeature`, only before the body is read), `MinRequestBodyDataRate` (default 240 bytes/s,
  5 s grace) and `MinResponseDataRate`, `MaxConcurrentConnections` (default unlimited), `Http2.MaxStreamsPerConnection`
  (default 100). Timeouts and data-rate limits are not enforced while a debugger is attached. `.NET 11`:
  `RequestHeadersTimeout` also covers fragmented HTTP/2 and HTTP/3 trailers.
- `AllowSynchronousIO` is `false` by default; keep it that way. Synchronous request or response I/O risks thread-pool
  starvation. See [performance-caching-rate-limiting.md](performance-caching-rate-limiting.md#avoid-synchronous-io).
- TLS certificates configured by path reload on change when `reloadOnChange` is used (`ASP.NET Core 8+`).
  `ITlsHandshakeFeature.HostName` exposes the SNI host name (`.NET 8`); `.NET 11` adds
  `ITlsHandshakeFeature.Exception` and `ListenOptions.UseTlsClientHelloListener` (call before `UseHttps()`).
- `.NET 10`: `*.localhost` endpoints bind to loopback and the dev certificate covers `*.dev.localhost`
  (`dotnet dev-certs https --trust`). Kestrel releases idle memory-pool blocks automatically.
- `.NET 11`: the HTTP/1.1 parser no longer throws `BadHttpRequestException` on malformed input and Kestrel enforces
  stricter protocol compliance; custom front ends that sent borderline requests may now be rejected.
- Behind IIS out-of-process or another proxy, the proxy owns some limits (IIS sets the body limit).
- HTTP.sys is Windows-only and specialized; `RequestQueueSecurityDescriptor` is available from `.NET 10`.

## Environments and configuration

- `ASPNETCORE_ENVIRONMENT` (or `DOTNET_ENVIRONMENT`); default is `Production`. Branch on `app.Environment.IsDevelopment()`,
  not on strings. Development enables the developer exception page, DI scope validation and OpenAPI mapping in the
  templates; never enable the developer exception page elsewhere.
- Configuration order (later wins): `appsettings.json`, `appsettings.{Environment}.json`, user secrets (Development),
  environment variables, command line. Details: [../runtime/hosting-di-configuration.md](../runtime/hosting-di-configuration.md).
- Read configuration in `Program.cs` through `builder.Configuration`; bind sections to options with validation instead of
  reading `IConfiguration` in handlers.
- Test hosts default to `Development` unless overridden: [testing.md](testing.md).

## Forwarded headers behind proxies

Behind a load balancer or reverse proxy the app sees the proxy's IP and scheme unless forwarded headers are applied.

```csharp
builder.Services.Configure<ForwardedHeadersOptions>(options =>
{
    options.ForwardedHeaders = ForwardedHeaders.XForwardedFor | ForwardedHeaders.XForwardedProto;
    options.KnownIPNetworks.Add(IPNetwork.Parse("10.0.0.0/8"));   // .NET 10: System.Net.IPNetwork
    options.ForwardLimit = 1;
});

WebApplication app = builder.Build();
app.UseForwardedHeaders();   // first in the pipeline
```

- By default only loopback proxies are trusted. Header values from untrusted sources are ignored, which is the safe
  default; do not clear `KnownProxies`/`KnownIPNetworks` to "make it work".
- `.NET 10`: `ForwardedHeadersOptions.KnownNetworks` and `Microsoft.AspNetCore.HttpOverrides.IPNetwork` are obsolete
  (warning `ASPDEPR005`); use `KnownIPNetworks` and `System.Net.IPNetwork`.
- Setting `ASPNETCORE_FORWARDEDHEADERS_ENABLED=true` turns the middleware on without code, for containers whose proxy
  address is not known statically.
- Rate-limit partitions, HTTPS redirection and OIDC redirect URIs all depend on the corrected scheme, host and client IP.

## Application lifetime

```csharp
IHostApplicationLifetime lifetime = app.Lifetime;
lifetime.ApplicationStarted.Register(() => app.Logger.LogInformation("started"));
lifetime.ApplicationStopping.Register(() => app.Logger.LogInformation("draining"));
```

- `ApplicationStarted`, `ApplicationStopping`, `ApplicationStopped` tokens; `StopApplication()` requests shutdown.
- On SIGTERM Kestrel stops accepting connections and drains in-flight requests up to `HostOptions.ShutdownTimeout`.
  Make long handlers honor `HttpContext.RequestAborted` and `ApplicationStopping`; align the orchestrator's termination
  grace period with the timeout. Background services: [../runtime/hosting-di-configuration.md](../runtime/hosting-di-configuration.md).

## HttpContext rules

- `HttpContext` is not thread-safe. Do not use it from multiple threads at once or after the request completes. Do not
  capture it in a field, a static, a `Task.Run` or a background queue; copy the values you need first (user id, headers,
  trace id).
- Avoid `IHttpContextAccessor` (`AddHttpContextAccessor`) in domain code; pass values explicitly. It returns `null` outside
  a request, including hosted services.
- Request bodies are forward-only. Use `Request.EnableBuffering()` only when a second read is unavoidable, and note the
  cost; prefer binding once.
- Do not read `Request.Form` synchronously or touch the body after `Response.HasStarted`.
- Per-request extensions live on the feature collection: `context.Features.Get<IHttpMaxRequestBodySizeFeature>()`,
  `IHttpResponseBodyFeature`, `IHttpMetricsTagsFeature` (add metric tags, see
  [errors-problem-details-health.md](errors-problem-details-health.md#built-in-metrics)). Use `context.Items` for
  request-scoped data shared between middleware.
- JSON helpers on the request and response: `ReadFromJsonAsync<T>(cancellationToken)` and `WriteAsJsonAsync(value, cancellationToken)`.
  `.NET 10`: parsing uses `PipeReader`; custom `JsonConverter`s must handle `Utf8JsonReader.HasValueSequence` or the
  `Microsoft.AspNetCore.UseStreamBasedJsonParsing` switch can be set as a stop-gap.
- Always pass `context.RequestAborted` (or the handler's `CancellationToken`) downstream.

## Performance

- Put cheap short-circuiting work first: `MapStaticAssets` (precompressed, content-hash ETags) or `UseStaticFiles`
  ahead of routing, and `ShortCircuit()`/`MapShortCircuit` for probes and well-known 404s so they skip authentication,
  CORS and the rest of the pipeline.
- Prefer `CreateSlimBuilder` plus explicit services when startup time or binary size is measured; add HTTPS and HTTP/3
  only when the app terminates TLS itself.
- Enable `EnableRequestDelegateGenerator` to move minimal API delegate construction to compile time (faster startup).
- Keep `AllowSynchronousIO` off, read and write asynchronously, and bind large bodies as `Stream`/`PipeReader` instead of
  buffering them ([minimal-apis.md](minimal-apis.md#parameter-binding)).
- Put per-endpoint behavior in endpoint metadata read once per request rather than inspecting paths with string
  comparisons in middleware.
- Convention middleware is allocated once; `IMiddleware` is resolved per request. Use the convention shape on hot paths.
- Runtime improvements arrive with the target framework: Kestrel memory-pool eviction (`.NET 10`), the non-throwing HTTP/1.1
  parser and `runtime-async` compilation of shared-framework libraries (`.NET 11`) need only a retarget.
- Use HTTP/2 for multiplexed clients and HTTP/3 for lossy mobile networks; always keep HTTP/1.1 and HTTP/2 enabled next
  to HTTP/3.
- Allocation and pooling guidance: [../runtime/memory-spans-performance.md](../runtime/memory-spans-performance.md);
  caching, compression and rate limiting: [performance-caching-rate-limiting.md](performance-caching-rate-limiting.md).

## Sources

- [ASP.NET Core middleware](https://learn.microsoft.com/en-us/aspnet/core/fundamentals/middleware/)
- [Routing in ASP.NET Core](https://learn.microsoft.com/en-us/aspnet/core/fundamentals/routing)
- [Configure options for the Kestrel web server](https://learn.microsoft.com/en-us/aspnet/core/fundamentals/servers/kestrel/options)
- [Use HTTP/3 with Kestrel](https://learn.microsoft.com/en-us/aspnet/core/fundamentals/servers/kestrel/http3)
- [What's new in ASP.NET Core 8](https://learn.microsoft.com/en-us/aspnet/core/release-notes/aspnetcore-8.0)
- [What's new in ASP.NET Core 9](https://learn.microsoft.com/en-us/aspnet/core/release-notes/aspnetcore-9.0)
- [What's new in ASP.NET Core 10](https://learn.microsoft.com/en-us/aspnet/core/release-notes/aspnetcore-10.0)
- [What's new in ASP.NET Core 11](https://learn.microsoft.com/en-us/aspnet/core/release-notes/aspnetcore-11)
- [Breaking change: IPNetwork and KnownNetworks obsolete](https://learn.microsoft.com/en-us/aspnet/core/breaking-changes/10/ipnetwork-knownnetworks-obsolete)
- [Configure ASP.NET Core to work with proxy servers and load balancers](https://learn.microsoft.com/en-us/aspnet/core/host-and-deploy/proxy-load-balancer)
- [Kestrel PathDecoder source (decoding and dot-segment removal)](https://github.com/dotnet/aspnetcore/blob/main/src/Servers/Kestrel/Core/src/Internal/Http/PathDecoder.cs)
- [UrlDecoder source (%2F left encoded)](https://github.com/dotnet/aspnetcore/blob/main/src/Shared/UrlDecoder/UrlDecoder.cs)
- [DfaMatcher source (route values taken from the path)](https://github.com/dotnet/aspnetcore/blob/main/src/Http/Routing/src/Matching/DfaMatcher.cs)
- [nginx proxy_pass](https://nginx.org/en/docs/http/ngx_http_proxy_module.html#proxy_pass)
- [nginx location (normalized URI)](https://nginx.org/en/docs/http/ngx_http_core_module.html#location)

Verified against .NET SDK 11.0.100 documentation (C# 15, .NET 11) on 2026-12-02.
