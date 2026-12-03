# Performance, Caching, Compression, Timeouts and Rate Limiting

Output and response caching, response compression, request timeouts, rate limiting, synchronous I/O, pooling and streaming responses.
Applies to: ASP.NET Core 6–11 (features tagged by version)

## Contents

- [Output caching](#output-caching)
- [Response caching](#response-caching)
- [HybridCache](#hybridcache)
- [Response compression](#response-compression)
- [Request timeouts](#request-timeouts)
- [Rate limiting](#rate-limiting)
- [Avoid synchronous IO](#avoid-synchronous-io)
- [Pooling and allocations](#pooling-and-allocations)
- [Streaming responses](#streaming-responses)
- [Checklist](#checklist)
- [Sources](#sources)

## Output caching

`ASP.NET Core 7+`: server-side response cache you control (unlike client-driven response caching), usable from minimal
APIs, controllers and Razor Pages.

```csharp
builder.Services.AddOutputCache(options =>
{
    options.AddBasePolicy(policy => policy.Expire(TimeSpan.FromSeconds(10)));          // applies to every endpoint
    options.AddPolicy("Products", policy => policy
        .Expire(TimeSpan.FromMinutes(5))
        .SetVaryByQuery("category", "page")
        .Tag("products"));
});

WebApplication app = builder.Build();
app.UseCors();
app.UseOutputCache();                                                                   // after UseCors (and UseRouting if explicit)

app.MapGet("/products", ListProductsAsync).CacheOutput("Products");
app.MapGet("/config", GetConfigAsync).CacheOutput(policy => policy.Expire(TimeSpan.FromHours(1)));
app.MapPost("/products", async (CreateProduct body, IOutputCacheStore cache, IProductService products, CancellationToken cancellationToken) =>
{
    Product created = await products.CreateAsync(body, cancellationToken);
    await cache.EvictByTagAsync("products", cancellationToken);                         // invalidate on write
    return TypedResults.Created($"/products/{created.Id}", created);
});
```

- Controllers and groups: `[OutputCache(PolicyName = "Products")]`, `.CacheOutput()` on a group.
- Defaults: only `200` responses to `GET`/`HEAD` are cached; responses that set cookies are not cached; requests with an
  `Authorization` header or authenticated user context are not cached. Default expiry is 60 seconds. Do not override these
  safety rules without a policy that varies by user.
- Vary rules: `SetVaryByQuery`, `SetVaryByHeader`, `SetVaryByRouteValue`, `VaryByValue(...)` (custom key from request
  state), `NoCache()` to opt an endpoint out. A cache key that ignores a variable that changes the response serves wrong
  data to other users.
- Invalidate with tags (`EvictByTagAsync`) after writes; time-based expiry alone gives stale reads.
- Resource locking is on by default: concurrent identical requests wait for one origin call, which prevents stampedes.
- Storage: in-memory by default (per instance). `ASP.NET Core 8+`: Redis store for a shared cache across instances
  (`AddStackExchangeRedisOutputCache`, package `Microsoft.Extensions.Caching.StackExchangeRedis`).
- Custom policies implement `IOutputCachePolicy` (`.AddPolicy<T>()`); `ASP.NET Core 11` adds `IOutputCachePolicyProvider`
  (`GetBasePolicies()` and `GetPolicyAsync(name)`) to resolve policies dynamically.
- Do not cache responses containing per-user data, and put `UseCors` before `UseOutputCache` so cached responses keep
  CORS headers. The OpenAPI document endpoint is a good candidate ([openapi.md](openapi.md#serving-securing-and-caching-the-document)).

## Response caching

Header-based caching middleware (`AddResponseCaching`, `UseResponseCaching`, `[ResponseCache]`) honors client and proxy
`Cache-Control` semantics: a client can send `no-cache` to bypass it. It is legacy for API scenarios.

- Use `[ResponseCache]` mostly to emit `Cache-Control`/`Vary` headers for browsers and CDNs:
  `[ResponseCache(Duration = 60, Location = ResponseCacheLocation.Any, VaryByHeader = "Accept")]`; `NoStore = true`
  for sensitive responses.
- Prefer output caching for server-controlled caching, and CDN or browser caching headers for public, immutable
  content. `UseCors` must precede `UseResponseCaching`.

## HybridCache

For caching data (not HTTP responses) in handlers and services, use `HybridCache`: a two-level (in-process plus
distributed) cache with stampede protection and tag-based invalidation, introduced in `ASP.NET Core 9` as a
`Microsoft.Extensions.Caching.Hybrid` library. Use it for expensive lookups inside endpoints; use output caching when the
whole HTTP response is cacheable. API, serialization and status:
[../runtime/caching-resilience.md](../runtime/caching-resilience.md).

## Response compression

```csharp
builder.Services.AddResponseCompression(options =>
{
    options.EnableForHttps = false;                                  // default; read the caution below before enabling
    options.Providers.Add<BrotliCompressionProvider>();
    options.Providers.Add<GzipCompressionProvider>();
    options.MimeTypes = ResponseCompressionDefaults.MimeTypes.Concat(["image/svg+xml"]);
});
builder.Services.Configure<BrotliCompressionProviderOptions>(options => options.Level = CompressionLevel.Optimal);   // default: Fastest
builder.Services.AddRequestDecompression();                          // .NET 7: accept Content-Encoding on request bodies

app.UseRequestDecompression();
app.UseResponseCompression();
```

- Prefer compression at the reverse proxy or CDN. In-app compression is for apps that serve clients directly.
- `EnableForHttps` is off by default because compressing responses over TLS can enable CRIME and BREACH attacks when a
  response both reflects attacker-controlled input and contains a secret (a CSRF token, a session identifier). If you
  enable it, do not compress responses that mix secrets with user-controlled content, and keep antiforgery tokens out of
  compressible payloads.
- Compression levels trade ratio for CPU. The built-in providers default to `Fastest`; `Optimal` and `SmallestSize` cost
  noticeably more CPU on dynamic content, so raise them only after measuring and prefer them for build-time or cached
  content.
- Static assets: use `MapStaticAssets` build-time compression instead of compressing on every request
  ([hosting-middleware-routing.md](hosting-middleware-routing.md#static-files-and-mapstaticassets)).
- Do not compress already-compressed media (images, video, archives); exclude `text/event-stream` so server-sent
  events flush promptly.
- `ASP.NET Core 11`: Zstandard request decompression and response compression through `AddRequestDecompression()`,
  `AddResponseCompression()` and `ZstandardCompressionProviderOptions` (`Quality` 1 to 22); the middleware now always adds
  `Vary: Accept-Encoding`, even for uncompressed responses, so shared caches do not mix representations (behavioral
  change).
- Order against caching decides what is stored: caching before compression keeps one entry per encoding, compression
  before caching compresses on every miss.

## Request timeouts

`ASP.NET Core 8+`: per-endpoint request deadlines. When a timeout elapses, `HttpContext.RequestAborted` is cancelled;
the handler must observe it.

```csharp
builder.Services.AddRequestTimeouts(options =>
{
    options.DefaultPolicy = new RequestTimeoutPolicy { Timeout = TimeSpan.FromSeconds(30), TimeoutStatusCode = StatusCodes.Status504GatewayTimeout };
    options.AddPolicy("short", TimeSpan.FromSeconds(2));
});

app.UseRouting();
app.UseRequestTimeouts();                                            // after UseRouting

app.MapGet("/report", GenerateReportAsync).WithRequestTimeout("short");
app.MapGet("/export", ExportAsync).DisableRequestTimeout();          // streaming or long-running
```

- Controllers: `[RequestTimeout("short")]`, `[DisableRequestTimeout]`.
- A timeout only cancels the token. Code that ignores the `CancellationToken`, or already started the response, keeps
  running; pass the token to every awaited call.
- Timeouts are not enforced while a debugger is attached. Long-lived endpoints (SSE, WebSockets, SignalR, large uploads)
  need an opt-out.
- Combine with Kestrel limits (`RequestHeadersTimeout`, minimum data rates) for slow-client protection
  ([hosting-middleware-routing.md](hosting-middleware-routing.md#kestrel)).

## Rate limiting

`ASP.NET Core 7+`: `Microsoft.AspNetCore.RateLimiting` (built on `System.Threading.RateLimiting`).

```csharp
builder.Services.AddRateLimiter(options =>
{
    options.RejectionStatusCode = StatusCodes.Status429TooManyRequests;       // default is 503

    options.AddFixedWindowLimiter("api", limiter =>
    {
        limiter.PermitLimit = 100;
        limiter.Window = TimeSpan.FromMinutes(1);
        limiter.QueueProcessingOrder = QueueProcessingOrder.OldestFirst;
        limiter.QueueLimit = 0;
    });

    options.GlobalLimiter = PartitionedRateLimiter.Create<HttpContext, string>(context =>
        RateLimitPartition.GetTokenBucketLimiter(
            partitionKey: context.User.Identity?.Name ?? context.Connection.RemoteIpAddress?.ToString() ?? "anonymous",
            factory: _ => new TokenBucketRateLimiterOptions
            {
                TokenLimit = 50,
                TokensPerPeriod = 10,
                ReplenishmentPeriod = TimeSpan.FromSeconds(1),
                QueueLimit = 0,
                AutoReplenishment = true
            }));

    options.OnRejected = async (context, cancellationToken) =>
    {
        if (context.Lease.TryGetMetadata(MetadataName.RetryAfter, out TimeSpan retryAfter))
        {
            context.HttpContext.Response.Headers.RetryAfter = ((int)retryAfter.TotalSeconds).ToString();
        }

        await context.HttpContext.Response.WriteAsJsonAsync(new { error = "rate_limited" }, cancellationToken);
    };
});

app.UseRouting();
app.UseRateLimiter();                                                          // after UseRouting for endpoint policies
app.MapGroup("/api").RequireRateLimiting("api");
```

| Algorithm | Behavior | Good for |
|---|---|---|
| Fixed window | N requests per window, resets at the boundary | Simple quotas |
| Sliding window | Window split into segments; smoother edges | Avoiding boundary bursts |
| Token bucket | Tokens refill continuously; allows bursts | Typical API limits |
| Concurrency | At most N in flight | Expensive endpoints, protecting a dependency |

- Apply per endpoint with `.RequireRateLimiting("api")`, `[EnableRateLimiting("api")]`, `[DisableRateLimiting]`; a
  `GlobalLimiter` applies to every request. Endpoint attributes need `UseRateLimiter` after `UseRouting`.
- Partition by something the client cannot trivially rotate: authenticated user id first, then client IP. Behind a proxy
  the remote IP is the proxy until forwarded headers are applied, which makes every client share one bucket
  ([hosting-middleware-routing.md](hosting-middleware-routing.md#forwarded-headers-behind-proxies)).
- The default rejection status is 503, not 429; set `RejectionStatusCode`. `ASP.NET Core 11`: fixed-window limiters report
  an accurate `RetryAfter` for the next window, and token-bucket and chained-limiter fixes landed in
  `System.Threading.RateLimiting`.
- Limits are per process and in memory. Across instances each enforces its own count; use a gateway or a shared
  store for global quotas. Partitioned limiters allocate state per key, so use bounded keys (not raw URLs) and rely on
  idle eviction.
- `ASP.NET Core 11` removed the old `ConcurrencyLimiter` middleware; use `AddConcurrencyLimiter` from the rate limiter.
- Rate limit credential and token endpoints hardest ([security-auth.md](security-auth.md)). Metrics: the
  `Microsoft.AspNetCore.RateLimiting` meter ([errors-problem-details-health.md](errors-problem-details-health.md#built-in-metrics)).

## Avoid synchronous IO

- `KestrelServerOptions.AllowSynchronousIO` is `false` by default. Synchronous `Request.Body.Read`, `Response.Body.Write`,
  `StreamWriter.Write` and `Request.Form` access throw `InvalidOperationException` or starve the thread pool.
- Use the async surface: `await Response.WriteAsync(...)`, `Request.ReadFormAsync(cancellationToken)`,
  `JsonSerializer.SerializeAsync`, `Request.ReadFromJsonAsync<T>(cancellationToken)`, `Response.WriteAsJsonAsync(value, cancellationToken)`,
  `Response.BodyWriter` (`PipeWriter`) with `FlushAsync`.
- Wrap writers in `await using` so buffered data is flushed asynchronously; a plain `using` on a `StreamWriter` flushes
  synchronously on dispose.
- Never block on tasks (`.Result`, `.Wait()`, `GetAwaiter().GetResult()`) in handlers or middleware. See
  [../language/async-and-iterators.md](../language/async-and-iterators.md).
- Enabling `AllowSynchronousIO` is a last resort for a library you cannot change; the framework docs warn that blocking
  I/O at scale causes thread pool starvation.

## Pooling and allocations

- `Microsoft.Extensions.ObjectPool` pools expensive reusable objects (`ObjectPool<T>`); types implementing `IResettable`
  (`ASP.NET Core 8+`) are reset automatically on return.
- `ASP.NET Core 10+`: Kestrel, IIS and HTTP.sys release idle memory-pool blocks automatically. Custom components can
  take pools from the injected `IMemoryPoolFactory<byte>` to get the same eviction; a self-made pool does not evict.
  Observe it through the `Microsoft.AspNetCore.MemoryPool` meter.
- Use `ArrayPool<byte>`/`MemoryPool<byte>` and `Span<T>` for buffer work; avoid `new byte[contentLength]` driven by
  untrusted headers. Techniques: [../runtime/memory-spans-performance.md](../runtime/memory-spans-performance.md).
- Source-generated JSON contexts avoid reflection metadata building at startup and per type
  ([../runtime/json-serialization.md](../runtime/json-serialization.md)).
- Avoid capturing `HttpContext` or large closures in per-request lambdas that live beyond the request.
- Prefer `ValueTask` only when profiling shows allocation pressure on hot, usually synchronously completing paths.

## Streaming responses

```csharp
app.MapGet("/events", (IEventStore store, CancellationToken cancellationToken) => store.StreamAsync(cancellationToken));

app.MapGet("/download/{id:guid}", async (Guid id, IBlobStore blobs, CancellationToken cancellationToken) =>
{
    Stream? stream = await blobs.OpenReadAsync(id, cancellationToken);
    return stream is null ? Results.NotFound() : Results.Stream(stream, "application/octet-stream", enableRangeProcessing: true);
});
```

- Return `IAsyncEnumerable<T>` to stream a JSON array as items are produced rather than buffering a `List<T>`; pass and
  honor the `CancellationToken`.
- `Results.Stream`/`Results.File` stream from disk or blobs and support range requests with `enableRangeProcessing`.
  The result disposes the stream; do not dispose it yourself.
- Server-sent events: `TypedResults.ServerSentEvents` (`.NET 10`, [minimal-apis.md](minimal-apis.md#server-sent-events)).
  Bidirectional or fan-out: SignalR ([realtime-signalr-grpc.md](realtime-signalr-grpc.md)).
- Read large uploads incrementally from `Stream`/`PipeReader` and enforce size limits before allocating; avoid
  `Request.EnableBuffering()` for large bodies.
- Do not buffer the whole response to set `Content-Length` unless it is small; chunked transfer is fine.

## Checklist

1. Cache whole responses with output caching and invalidate by tag; cache data with `HybridCache`.
2. Compress at the edge; if in-app, leave `EnableForHttps` off unless the BREACH conditions are ruled out.
3. Give every outbound-dependent endpoint a request timeout and pass `CancellationToken` everywhere.
4. Rate limit by user, then IP, with forwarded headers configured; set `RejectionStatusCode` to 429.
5. Stay async, stream large data, keep `AllowSynchronousIO` off.
6. Measure with the built-in metrics and traces before tuning
   ([errors-problem-details-health.md](errors-problem-details-health.md#built-in-metrics)).

## Sources

- [Output caching middleware in ASP.NET Core](https://learn.microsoft.com/en-us/aspnet/core/performance/caching/output)
- [Response caching middleware in ASP.NET Core](https://learn.microsoft.com/en-us/aspnet/core/performance/caching/middleware)
- [Response compression in ASP.NET Core](https://learn.microsoft.com/en-us/aspnet/core/performance/response-compression)
- [Request timeouts middleware in ASP.NET Core](https://learn.microsoft.com/en-us/aspnet/core/performance/timeouts)
- [Rate limiting middleware in ASP.NET Core](https://learn.microsoft.com/en-us/aspnet/core/performance/rate-limit)
- [Configure options for the Kestrel web server](https://learn.microsoft.com/en-us/aspnet/core/fundamentals/servers/kestrel/options)
- [What's new in ASP.NET Core 8](https://learn.microsoft.com/en-us/aspnet/core/release-notes/aspnetcore-8.0)
- [What's new in ASP.NET Core 10](https://learn.microsoft.com/en-us/aspnet/core/release-notes/aspnetcore-10.0)
- [What's new in ASP.NET Core 11](https://learn.microsoft.com/en-us/aspnet/core/release-notes/aspnetcore-11)
- [Breaking changes in ASP.NET Core 11](https://learn.microsoft.com/en-us/aspnet/core/breaking-changes/11/overview)

Verified against .NET SDK 11.0.100 documentation (C# 15, .NET 11) on 2026-12-02.
