# Polly v8 Resilience Pipelines

Retry, timeout, circuit breaker, hedging, fallback and rate-limiter strategies composed with `ResiliencePipelineBuilder`,
DI registration and telemetry. Polly is a third-party library; `Microsoft.Extensions.Resilience` and the HTTP standard
handler build on it (see [caching-resilience.md](../../runtime/caching-resilience.md#microsoftextensionsresilience)).

Applies to: Polly 8.x on .NET 6+

## Contents

- [Building a pipeline](#building-a-pipeline)
- [Strategies](#strategies)
- [Rules](#rules)
- [Sources](#sources)

## Building a pipeline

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

## Strategies

| Strategy | Purpose | Notes |
|---|---|---|
| Retry (`AddRetry`) | Transient faults | Exponential backoff plus jitter; cap attempts and total time; idempotent operations only |
| Timeout (`AddTimeout`) | Bound latency | Throws `TimeoutRejectedException`, not `TimeoutException`; cooperative via the token |
| Circuit breaker (`AddCircuitBreaker`) | Stop hammering a failing dependency | Tune `MinimumThroughput` so a few failures do not open it; handle `BrokenCircuitException` |
| Hedging (`AddHedging`) | Cut tail latency with parallel attempts | Idempotent reads only; adds load |
| Fallback (`AddFallback`) | Substitute a value or call | Keep it cheap and safe |
| Rate limiter (`AddRateLimiter`, `AddConcurrencyLimiter`) | Protect a dependency or yourself | Wraps `System.Threading.RateLimiting` |

## Rules

- Order matters: strategies run outer to inner. Typical order: rate limiter, total timeout, retry, circuit breaker, attempt timeout (the order the HTTP standard handler uses; see [networking-http.md](../../runtime/networking-http.md)).
- Pipelines are thread safe and cheap to execute; build once and reuse (store in a field or register in DI), never build per call.
- Pass the real `CancellationToken`; the callback receives the pipeline's linked token, use it.
- Retry only what is safe: HTTP `GET`, idempotent keyed writes. Do not retry on caller cancellation, validation errors or non-transient 4xx (408 and 429 are the usual transient exceptions).
- Register pipelines in DI with `services.AddResiliencePipeline("orders", builder => builder.AddRetry(...))` and resolve with `ResiliencePipelineProvider<string>.GetPipeline("orders")`. Pipelines registered this way emit Polly telemetry (metrics and logs).
- Generic pipelines (`ResiliencePipelineBuilder<HttpResponseMessage>`) let `ShouldHandle` inspect results, not just exceptions.
- Honour a `Retry-After` response header with a `DelayGenerator` that reads it and caps it: `MaxDelay` caps only the computed backoff, never a `DelayGenerator` result, and returning `null` keeps the computed delay. The HTTP standard handler reads the header by default ([networking-http.md](../../runtime/networking-http.md#http-resilience)).
- Avoid stacking two retry layers (for example a Polly retry around a client that already retries); multiply attempts and delays accidentally otherwise.

## Sources

- [Polly documentation](https://www.pollydocs.org/)
- [Build resilient HTTP apps](https://learn.microsoft.com/en-us/dotnet/core/resilience/http-resilience)
- [Polly retry strategy source (DelayGenerator and MaxDelay)](https://github.com/App-vNext/Polly/blob/main/src/Polly.Core/Retry/RetryResilienceStrategy.cs)

Verified against Polly 8 documentation on 2026-12-02.
