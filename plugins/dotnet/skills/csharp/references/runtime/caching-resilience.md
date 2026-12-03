# Caching and Resilience

IMemoryCache, IDistributedCache, HybridCache, Polly v8 resilience pipelines, Microsoft.Extensions.Resilience and System.Threading.RateLimiting.
Applies to: .NET 5–11

## Contents

- [Choosing a cache](#choosing-a-cache)
- [IMemoryCache](#imemorycache)
- [IDistributedCache](#idistributedcache)
- [HybridCache](#hybridcache)
- [Cache key and security rules](#cache-key-and-security-rules)
- [Resilience pipelines with Polly v8](#resilience-pipelines-with-polly-v8)
- [Microsoft.Extensions.Resilience](#microsoftextensionsresilience)
- [Rate limiting](#rate-limiting)
- [Additions by release](#additions-by-release)
- [Sources](#sources)

## Choosing a cache

| Need | Use |
|---|---|
| One process, simple values | `IMemoryCache` |
| Shared across instances | `IDistributedCache` (Redis, SQL Server) |
| In-process speed plus shared backing store, stampede protection, tags | `HybridCache` `.NET 9` timeframe |
| Whole HTTP responses | Output caching: [../aspnetcore/performance-caching-rate-limiting.md](../aspnetcore/performance-caching-rate-limiting.md) |
| Immutable lookup data built once | Frozen collections, not a cache: [collections-and-linq.md](collections-and-linq.md) |

Default to `HybridCache` for new code that fetches data from a slower source; it covers the stampede and serialization gaps of the two older abstractions.

## IMemoryCache

Package `Microsoft.Extensions.Caching.Memory`; register with `services.AddMemoryCache()`. Values are held by reference (no serialization), so cached objects must be immutable or treated as read-only.

```csharp
MemoryCacheEntryOptions options = new()
{
    AbsoluteExpirationRelativeToNow = TimeSpan.FromMinutes(10),
    SlidingExpiration = TimeSpan.FromMinutes(2),
    Size = 1,
    Priority = CacheItemPriority.Normal
};
cache.Set("user:42", user, options);

if (cache.TryGetValue("user:42", out User? cached))
{
    return cached;
}
```

- Always set an expiration. Sliding-only entries can live forever; combine `SlidingExpiration` with an absolute limit.
- Size limits: set `MemoryCacheOptions.SizeLimit` (in your own units) for any cache fed by variable input. When a limit is set, every entry must specify `Size` or `Set` throws `InvalidOperationException`. Without a limit the cache grows unbounded; there is no automatic eviction under memory pressure.
- `MemoryCache` does not evict on its own threads in real time; expired entries are removed lazily and by a periodic scan (`ExpirationScanFrequency`).
- Eviction callbacks (`RegisterPostEvictionCallback`) run on a thread-pool thread after eviction; keep them short.
- Change tokens (`AddExpirationToken`) tie entries to files or custom invalidation signals.

### GetOrCreateAsync stampede caveat

`GetOrCreateAsync` is not atomic: when many callers miss at once, each runs the factory. For expensive factories use `HybridCache`, or add per-key locking:

```csharp
private readonly ConcurrentDictionary<string, SemaphoreSlim> _locks = new();

public async Task<Product> GetAsync(int id, CancellationToken cancellationToken = default)
{
    string key = $"product:{id}";
    if (cache.TryGetValue(key, out Product? hit) && hit is not null)
    {
        return hit;
    }

    SemaphoreSlim gate = _locks.GetOrAdd(key, static _ => new SemaphoreSlim(1, 1));
    await gate.WaitAsync(cancellationToken).ConfigureAwait(false);
    try
    {
        if (cache.TryGetValue(key, out hit) && hit is not null)
        {
            return hit;
        }

        Product product = await LoadAsync(id, cancellationToken).ConfigureAwait(false);
        cache.Set(key, product, TimeSpan.FromMinutes(5));
        return product;
    }
    finally
    {
        gate.Release();
    }
}
```

The lock dictionary itself grows with distinct keys; for a bounded key set that is fine, otherwise prefer `HybridCache`.

### Statistics and metrics

- `MemoryCacheOptions.TrackStatistics = true` enables `GetCurrentStatistics()` (hits, misses, size).
- `.NET 11`: with `TrackStatistics`, the cache publishes OpenTelemetry-compatible metrics (`dotnet.cache.requests` with `dotnet.cache.request.result` of `hit` or `miss`, `dotnet.cache.evictions`, `dotnet.cache.entries`, `dotnet.cache.estimated_size`). Construct with `IMeterFactory` for per-instance meters; otherwise metrics aggregate process-wide.

## IDistributedCache

Byte-array based key/value store shared by all instances; entries carry `DistributedCacheEntryOptions` (absolute, relative, sliding expiration).

| Implementation | Package and registration |
|---|---|
| Redis | `Microsoft.Extensions.Caching.StackExchangeRedis`, `AddStackExchangeRedisCache(o => o.Configuration = connectionString)` |
| SQL Server | `Microsoft.Extensions.Caching.SqlServer`, `AddDistributedSqlServerCache(...)` |
| In-memory (dev and tests only) | `AddDistributedMemoryCache()` |

```csharp
byte[]? bytes = await cache.GetAsync("report:2026-11", cancellationToken).ConfigureAwait(false);
if (bytes is null)
{
    bytes = JsonSerializer.SerializeToUtf8Bytes(await BuildReportAsync(cancellationToken).ConfigureAwait(false), ReportContext.Default.Report);
    await cache.SetAsync("report:2026-11", bytes,
        new DistributedCacheEntryOptions { AbsoluteExpirationRelativeToNow = TimeSpan.FromHours(1) },
        cancellationToken).ConfigureAwait(false);
}
```

- You own serialization (use the System.Text.Json source generator: [json-serialization.md](json-serialization.md)) and key naming; the abstraction has no tags, no stampede protection and no typed API.
- Network calls fail: treat cache errors as misses where correctness allows, and put timeouts and retries around the client.
- Never store secrets or unencrypted personal data in a shared cache without a policy; entries are readable by anything with access to the backend.
- `AddDistributedMemoryCache` is process-local; do not use it as a stand-in for a shared cache in multi-instance production.

## HybridCache

Package `Microsoft.Extensions.Caching.Hybrid`; `services.AddHybridCache()`. Two levels: L1 in-process (`MemoryCache`) and optional L2 through the registered `IDistributedCache` (Redis or SQL Server; the `AddDistributedMemoryCache` registration is ignored as L2). Works down to .NET Standard 2.0 and .NET Framework 4.7.2; documented for ASP.NET Core 9 and later.

```csharp
public sealed class ProductService(HybridCache cache, IProductStore store)
{
    public ValueTask<Product> GetAsync(int id, CancellationToken cancellationToken = default)
    {
        return cache.GetOrCreateAsync(
            $"product:{id}",
            async (CancellationToken ct) => await store.LoadAsync(id, ct).ConfigureAwait(false),
            new HybridCacheEntryOptions
            {
                Expiration = TimeSpan.FromMinutes(5),
                LocalCacheExpiration = TimeSpan.FromMinutes(1)
            },
            tags: ["products"],
            cancellationToken: cancellationToken);
    }
}
```

| Capability | Notes |
|---|---|
| Stampede protection | One concurrent factory call per key per `HybridCache` instance; others await it. The factory token cancels only when all waiters cancel. Not coordinated across instances or servers |
| `GetOrCreateAsync` overloads | Stateless (recommended) and state-passing (`static` lambda, fewer captures) |
| `SetAsync`, `RemoveAsync(key or keys)` | Write-through and explicit invalidation (removes from L1 and L2 of the current server) |
| Tags and `RemoveByTagAsync(tag or tags)` | Logical invalidation: marks entries created before now as stale; values stay until they expire. `RemoveByTagAsync("*")` invalidates everything. Other servers' L1 is not affected |
| Options | `HybridCacheOptions`: `MaximumPayloadBytes` (1 MB default), `MaximumKeyLength` (1024 default), `DefaultEntryOptions`; entry options `Expiration` (L2) and `LocalCacheExpiration` (L1) |
| `.NET 11` | `GetOrCreateAsync` overloads with a mutable factory context so the callback can set expiration and local cache size per entry |

Serialization (needed for L2):

- `string` and `byte[]` are handled internally; everything else uses System.Text.Json by default.
- Add type-specific or general serializers with `AddSerializer<T, TSerializer>()` and `AddSerializerFactory<TFactory>()` chained from `AddHybridCache`.
- Native AOT: configure source-generated System.Text.Json (or an AOT-safe serializer) for cached types; reflection serialization fails. See [../aot/aot-friendly-patterns.md](../aot/aot-friendly-patterns.md).

Performance and safety:

- By default each hit deserializes a fresh instance (safe for mutable types). To reuse instances, make the type `sealed` and mark it `[ImmutableObject(true)]`, and never mutate it.
- L2 backends that implement `IBufferDistributedCache` let `HybridCache` avoid `byte[]` allocations; the docs list preview releases of the Redis, SQL Server and Postgres cache packages for this. The state-passing `GetOrCreateAsync` overload with a `static` lambda avoids closure allocations on hot paths.
- Entries over `MaximumPayloadBytes` or keys over `MaximumKeyLength` bypass the cache (logged), they do not throw.
- With no L2 registered, `HybridCache` still provides in-process caching and stampede protection; entries are not shared between servers. Register Redis (or another `IDistributedCache`) to share.
- Tag invalidation is per server for L1; for strict multi-server freshness use short `LocalCacheExpiration`.

## Cache key and security rules

- Build keys from trusted, internally generated identifiers plus a delimiter: `$"orders/{region}/{orderId}"`. Without delimiters, `order42123` is ambiguous (customer 42 order 123 versus customer 421 order 23).
- Never use raw user input as a key; attackers can flood the cache with arbitrary keys or collide entries. Whitelist, hash or bound the input.
- Include everything that changes the value (tenant, culture, version) in the key; leaking one tenant's data through a shared key is a security bug.
- Interpolated strings passed directly to the `HybridCache` key parameter keep room for allocation-free keys in future releases.
- Do not cache per-user or authorized data under shared keys.

## Resilience pipelines with Polly v8

Packages: `Polly.Core` (`ResiliencePipelineBuilder`, strategies), `Polly.Extensions` (DI registration and telemetry), `Polly.RateLimiting`, `Polly.Testing`. Polly v8 replaces the v7 policy API.

```csharp
ResiliencePipeline pipeline = new ResiliencePipelineBuilder()
    .AddTimeout(TimeSpan.FromSeconds(30))                 // outermost: total budget
    .AddRetry(new RetryStrategyOptions
    {
        MaxRetryAttempts = 3,
        Delay = TimeSpan.FromMilliseconds(500),
        BackoffType = DelayBackoffType.Exponential,
        UseJitter = true,
        ShouldHandle = new PredicateBuilder().Handle<IOException>().Handle<TimeoutRejectedException>()
    })
    .AddCircuitBreaker(new CircuitBreakerStrategyOptions
    {
        FailureRatio = 0.5,
        MinimumThroughput = 20,
        SamplingDuration = TimeSpan.FromSeconds(30),
        BreakDuration = TimeSpan.FromSeconds(15)
    })
    .AddTimeout(TimeSpan.FromSeconds(5))                  // innermost: per attempt
    .Build();

Result result = await pipeline.ExecuteAsync(
    async (CancellationToken ct) => await client.FetchAsync(ct).ConfigureAwait(false),
    cancellationToken);
```

| Strategy | Purpose | Notes |
|---|---|---|
| Retry (`AddRetry`) | Transient faults | Exponential backoff plus jitter; cap attempts and total time; idempotent operations only |
| Timeout (`AddTimeout`) | Bound latency | Throws `TimeoutRejectedException`, not `TimeoutException`; cooperative via the token |
| Circuit breaker (`AddCircuitBreaker`) | Stop hammering a failing dependency | Tune `MinimumThroughput` so a few failures do not open it; handle `BrokenCircuitException` |
| Hedging (`AddHedging`) | Cut tail latency with parallel attempts | Idempotent reads only; adds load |
| Fallback (`AddFallback`) | Substitute a value or call | Keep it cheap and safe |
| Rate limiter (`AddRateLimiter`, `AddConcurrencyLimiter`) | Protect a dependency or yourself | Wraps `System.Threading.RateLimiting` |

- Order matters: strategies run outer to inner. Typical order: rate limiter, total timeout, retry, circuit breaker, attempt timeout (the order the HTTP standard handler uses; see [networking-http.md](networking-http.md)).
- Pipelines are thread safe and cheap to execute; build once and reuse (store in a field or register in DI), never build per call.
- Pass the real `CancellationToken`; the callback receives the pipeline's linked token, use it.
- Retry only what is safe: HTTP `GET`, idempotent keyed writes. Do not retry on caller cancellation, validation errors or non-transient 4xx (408 and 429 are the usual transient exceptions).
- Register pipelines in DI with `services.AddResiliencePipeline("orders", builder => builder.AddRetry(...))` and resolve with `ResiliencePipelineProvider<string>.GetPipeline("orders")`. Pipelines registered this way emit Polly telemetry (metrics and logs).
- Generic pipelines (`ResiliencePipelineBuilder<HttpResponseMessage>`) let `ShouldHandle` inspect results, not just exceptions.
- Avoid stacking two retry layers (for example a Polly retry around a client that already retries); multiply attempts and delays accidentally otherwise.

## Microsoft.Extensions.Resilience

`Microsoft.Extensions.Resilience` builds on Polly for hosting scenarios: DI registration, telemetry enrichment and test helpers. `Microsoft.Extensions.Http.Resilience` is its HTTP layer (`AddStandardResilienceHandler`, `AddStandardHedgingHandler`, `AddResilienceHandler`; defaults in [networking-http.md](networking-http.md)).

- Prefer the standard handler for `HttpClient`; write custom pipelines for non-HTTP calls (databases, message brokers, SDK clients).
- Dynamic reload: `AddResilienceHandler` overloads expose `ResilienceHandlerContext` so `context.EnableReloads<TOptions>("name")` re-reads options from configuration.
- Avoid wrapping SDK clients that already implement retries (cloud SDKs); configure the SDK's own policy instead.

## Rate limiting

`System.Threading.RateLimiting` (`.NET 7`; NuGet package of the same name). A limiter hands out leases; check `IsAcquired`, dispose the lease.

| Limiter | Behavior |
|---|---|
| `ConcurrencyLimiter` | Max simultaneous operations |
| `FixedWindowRateLimiter` | N permits per window |
| `SlidingWindowRateLimiter` | Window split into segments for smoother limits |
| `TokenBucketRateLimiter` | Bursts allowed, tokens replenished over time |
| `PartitionedRateLimiter` | One limiter per key (user, tenant, IP) |

```csharp
using RateLimiter limiter = new TokenBucketRateLimiter(new TokenBucketRateLimiterOptions
{
    TokenLimit = 100,
    TokensPerPeriod = 20,
    ReplenishmentPeriod = TimeSpan.FromSeconds(1),
    QueueLimit = 50,
    QueueProcessingOrder = QueueProcessingOrder.OldestFirst,
    AutoReplenishment = true
});

using RateLimitLease lease = await limiter.AcquireAsync(permitCount: 1, cancellationToken).ConfigureAwait(false);
if (!lease.IsAcquired)
{
    if (lease.TryGetMetadata(MetadataName.RetryAfter, out TimeSpan retryAfter))
    {
        // tell the caller to retry after retryAfter
    }

    return;
}
```

- `AttemptAcquire` never waits; `AcquireAsync` queues up to `QueueLimit` and then rejects.
- Partition with `PartitionedRateLimiter.Create<TResource, TKey>(resource => RateLimitPartition.GetFixedWindowLimiter(key, _ => options))`; partitions with unbounded keys grow memory, so derive keys from authenticated identity, not raw input.
- Limiters are disposable and hold timers; create once, share, dispose at shutdown.
- ASP.NET Core exposes the same primitives as middleware: [../aspnetcore/performance-caching-rate-limiting.md](../aspnetcore/performance-caching-rate-limiting.md).

## Additions by release

| Release | Caching and resilience |
|---|---|
| .NET 7 | `System.Threading.RateLimiting`, `MemoryCache` statistics |
| .NET 8 | `AddStandardResilienceHandler`, `Microsoft.Extensions.Http.Resilience` |
| .NET 9 | `HybridCache` (`Microsoft.Extensions.Caching.Hybrid`) documented for ASP.NET Core 9 and later |
| .NET 11 | `MemoryCache` built-in metrics, `HybridCache` mutable factory context overloads |

## Sources

- [HybridCache library in ASP.NET Core](https://learn.microsoft.com/en-us/aspnet/core/performance/caching/hybrid)
- [Build resilient HTTP apps](https://learn.microsoft.com/en-us/dotnet/core/resilience/http-resilience)
- [HttpClient guidelines (resilience with static clients)](https://learn.microsoft.com/en-us/dotnet/fundamentals/networking/http/httpclient-guidelines)
- [What's new in .NET libraries for .NET 11](https://learn.microsoft.com/en-us/dotnet/core/whats-new/dotnet-11/libraries)
- [Polly documentation](https://www.pollydocs.org/)
- [System.Threading.RateLimiting namespace](https://learn.microsoft.com/en-us/dotnet/api/system.threading.ratelimiting)

Verified against .NET SDK 11.0.100 documentation (C# 15, .NET 11) on 2026-12-02.
