# Errors, Problem Details, Health Checks and Request Telemetry

Exception handling, `ProblemDetails`, status code pages, health checks, HTTP and W3C logging, and built-in metrics for ASP.NET Core APIs.
Applies to: ASP.NET Core 6–11

## Contents

- [Exception handling pipeline](#exception-handling-pipeline)
- [IExceptionHandler](#iexceptionhandler)
- [Problem details](#problem-details)
- [Status code pages](#status-code-pages)
- [Binding failures](#binding-failures)
- [Health checks](#health-checks)
- [HTTP logging](#http-logging)
- [W3C logging](#w3c-logging)
- [Built-in metrics](#built-in-metrics)
- [Tracing](#tracing)
- [Performance](#performance)
- [Pitfalls](#pitfalls)
- [Sources](#sources)

## Exception handling pipeline

```csharp
builder.Services.AddProblemDetails();
builder.Services.AddExceptionHandler<GlobalExceptionHandler>();

WebApplication app = builder.Build();
app.UseExceptionHandler();      // first: wraps everything after it
app.UseStatusCodePages();       // problem details for empty 4xx/5xx
```

- Development: the developer exception page (on by default with `WebApplication.CreateBuilder` in `Development`)
  shows stack, query, cookies, headers and endpoint metadata. Never enable it elsewhere; it leaks internals. For an
  `Accept: text/plain` request it returns plain text; with `AddProblemDetails` it can return problem details when the
  `Accept` header excludes `text/html`.
- Production: `UseExceptionHandler()` with no argument uses `IProblemDetailsService` (needs `AddProblemDetails`) and any
  registered `IExceptionHandler`. `UseExceptionHandler("/error")` re-executes a path; for APIs prefer the
  argument-free form. Delegate form: `UseExceptionHandler(app => app.Run(async context => await Results.Problem().ExecuteAsync(context)))`.
- The handler middleware does not run once the response has started; a failure mid-stream cannot become a clean error
  response (see [pitfalls](#pitfalls)).
- `ASP.NET Core 9+`: choose the status code per exception without a custom handler:

```csharp
app.UseExceptionHandler(new ExceptionHandlerOptions
{
    StatusCodeSelector = exception => exception is TimeoutException
        ? StatusCodes.Status503ServiceUnavailable
        : StatusCodes.Status500InternalServerError
});
```

## IExceptionHandler

`ASP.NET Core 8+`: central, DI-aware handlers. Registered handlers run in registration order; return `true` to stop.

```csharp
public sealed class GlobalExceptionHandler(IProblemDetailsService problemDetails, ILogger<GlobalExceptionHandler> logger) : IExceptionHandler
{
    public async ValueTask<bool> TryHandleAsync(HttpContext httpContext, Exception exception, CancellationToken cancellationToken)
    {
        (int status, string title) = exception switch
        {
            KeyNotFoundException => (StatusCodes.Status404NotFound, "Resource not found"),
            ValidationException => (StatusCodes.Status400BadRequest, "Validation failed"),
            BadHttpRequestException bad => (bad.StatusCode, "Bad request"),
            _ => (StatusCodes.Status500InternalServerError, "An unexpected error occurred")
        };

        if (status >= StatusCodes.Status500InternalServerError)
        {
            logger.LogError(exception, "Unhandled exception for {Path}", httpContext.Request.Path);
        }

        httpContext.Response.StatusCode = status;
        return await problemDetails.TryWriteAsync(new ProblemDetailsContext
        {
            HttpContext = httpContext,
            Exception = exception,
            ProblemDetails = new ProblemDetails { Status = status, Title = title }
        });
    }
}
```

- `ASP.NET Core 10` (behavioral breaking change): when a handler returns `true`, the middleware no longer logs the
  exception or emits diagnostics, so log inside the handler as above. Restore the old behavior with
  `ExceptionHandlerOptions.SuppressDiagnosticsCallback = context => false`.
- `ASP.NET Core 11`: `UseExceptionHandler` preserves `BadHttpRequestException.StatusCode` in problem details. In
  `.NET 10` and earlier such exceptions became 500 unless the handler copied the status itself (as the `bad.StatusCode`
  arm does); keep that arm for portability.
- Do not expose `exception.Message` or stack traces to clients outside Development; log them with the trace id and
  return the id in the problem details (`AddProblemDetails` adds `traceId`).
- Prefer exceptions for unexpected failures and `TypedResults`/`Results<…>` for expected business outcomes
  ([minimal-apis.md](minimal-apis.md#results-and-typedresults)).
- Exception types and filters in MVC: exception filters are an alternative, but the middleware also sees
  failures outside controllers ([controllers-web-api.md](controllers-web-api.md#filters)).

## Problem details

RFC 9457 (formerly 7807) `application/problem+json` responses through `IProblemDetailsService` (`.NET 7+`).

```csharp
builder.Services.AddProblemDetails(options =>
{
    options.CustomizeProblemDetails = context =>
    {
        context.ProblemDetails.Extensions["traceId"] = Activity.Current?.Id ?? context.HttpContext.TraceIdentifier;
        context.ProblemDetails.Instance ??= context.HttpContext.Request.Path;
    };
});
```

- With `AddProblemDetails()` registered, these middleware emit problem details automatically (only when the request
  `Accept` allows JSON or wildcards): exception handler (when no custom handler path is defined), status code pages,
  and the developer exception page when `Accept` excludes `text/html`.
- Return them explicitly with `TypedResults.Problem(...)`, `TypedResults.ValidationProblem(errors)` (minimal APIs) or
  `Problem()`/`ValidationProblem()` (controllers). Document them with `.ProducesProblem(...)` (on groups since `.NET 9`)
  and `ProducesValidationProblem()`.
- Fallback when the service cannot write (for example `Accept: application/xml`): `TryWriteAsync` returns `false`; write
  your own text. The default writer supports `application/json`, `application/problem+json` and wildcards only.
- Customize: `CustomizeProblemDetails` (shared), a replaced `IProblemDetailsService`/`IProblemDetailsWriter`, or for
  MVC a `ProblemDetailsFactory` and `ApiBehaviorOptions.ClientErrorMapping`.
- `ASP.NET Core 10`: the built-in minimal API validation (`AddValidation()`) responds through `IProblemDetailsService`,
  so one customization covers validation too.

## Status code pages

```csharp
app.UseStatusCodePages();                                  // empty 4xx/5xx -> problem details when AddProblemDetails
app.UseStatusCodePages(async statusContext =>
    await Results.Problem(statusCode: statusContext.HttpContext.Response.StatusCode).ExecuteAsync(statusContext.HttpContext));
```

- It fills only responses with no body. Use `UseStatusCodePagesWithReExecute`/`WithRedirects` for page-style apps
  (Razor, out of scope).
- Routing misses (404) are covered, so API clients get a consistent shape.

## Binding failures

`RouteHandlerOptions.ThrowOnBadRequest` controls minimal API binding errors: `true` in Development (throws
`BadHttpRequestException`, visible to exception handlers) and `false` elsewhere (writes 400/415 directly, bypassing
`IExceptionHandler`). To route every binding failure through your handlers in all environments:

```csharp
builder.Services.Configure<RouteHandlerOptions>(options => options.ThrowOnBadRequest = true);
```

Handle `BadHttpRequestException` explicitly in the handler (see the `bad.StatusCode` arm above) or clients see 500s on
`.NET 10` and earlier. Parameter details: [minimal-apis.md](minimal-apis.md#parameter-binding).

## Health checks

```csharp
builder.Services.AddHealthChecks()
    .AddCheck("self", () => HealthCheckResult.Healthy(), tags: ["live"])
    .AddCheck<DatabaseHealthCheck>("database", failureStatus: HealthStatus.Unhealthy, tags: ["ready"])
    .AddCheck<CacheHealthCheck>("cache", failureStatus: HealthStatus.Degraded, tags: ["ready"], timeout: TimeSpan.FromSeconds(2));

app.MapHealthChecks("/health/live", new HealthCheckOptions { Predicate = registration => registration.Tags.Contains("live") })
    .DisableHttpMetrics();                                  // .NET 9: keep probes out of request metrics
app.MapHealthChecks("/health/ready", new HealthCheckOptions { Predicate = registration => registration.Tags.Contains("ready") })
    .RequireHost("*:8081");                                 // bind probes to an internal port

public sealed class DatabaseHealthCheck(IDbConnectionFactory factory) : IHealthCheck
{
    public async Task<HealthCheckResult> CheckHealthAsync(HealthCheckContext context, CancellationToken cancellationToken = default)
    {
        try
        {
            await using DbConnection connection = await factory.OpenAsync(cancellationToken);
            return HealthCheckResult.Healthy();
        }
        catch (Exception exception)
        {
            return HealthCheckResult.Unhealthy("Database unreachable", exception);
        }
    }
}
```

| Probe | Question | Rule |
|---|---|---|
| Liveness | Is the process wedged? | Cheap, no dependencies; failure restarts the container |
| Readiness | Can it take traffic now? | Checks critical dependencies; failure removes it from the load balancer, no restart |
| Startup | Has initialization finished? | Used while warming caches or running migrations |

- Status mapping: `Healthy` and `Degraded` return 200, `Unhealthy` returns 503 by default (`ResultStatusCodes`).
  Use `Degraded` for optional dependencies so a flaky cache does not take the service out of rotation.
- Keep checks fast and bounded: per-check `timeout`, no heavy queries, cache expensive results. Never let a readiness
  check depend on the service's own downstream fan-out.
- The default response body is just the status text. Do not publish exception details or connection strings on a public
  route; restrict by host/port (`RequireHost`) or `RequireAuthorization()`, and keep any detailed JSON writer on an
  internal endpoint.
- `IHealthCheckPublisher` with `HealthCheckPublisherOptions` pushes results on a schedule to a monitoring system.
- Entity Framework: `AddDbContextCheck<TContext>()` from `Microsoft.Extensions.Diagnostics.HealthChecks.EntityFrameworkCore`.
- gRPC services: `MapGrpcHealthChecks` ([realtime-signalr-grpc.md](realtime-signalr-grpc.md#grpc)).
- Health endpoints are still pipeline endpoints: authentication, rate limiting and request logging apply unless
  disabled. Suppress noisy request logs for probes.

## HTTP logging

`ASP.NET Core 6+` (`.NET 8` extensibility). Logs request and response properties, headers and optionally bodies.

```csharp
builder.Services.AddHttpLogging(options =>
{
    options.LoggingFields = HttpLoggingFields.RequestPropertiesAndHeaders
        | HttpLoggingFields.ResponsePropertiesAndHeaders
        | HttpLoggingFields.Duration;                       // .NET 8
    options.RequestHeaders.Add("X-Correlation-Id");          // headers are redacted unless allow-listed
    options.CombineLogs = true;                              // .NET 8: one log per request
});
builder.Services.AddHttpLoggingInterceptor<RedactingInterceptor>();   // .NET 8

app.UseHttpLogging();
```

- The middleware logs at `Information` under `Microsoft.AspNetCore.HttpLogging.HttpLoggingMiddleware`; that category is
  `Warning` by default, so enable it in logging configuration.
- Sensitive: header values are redacted by default; body logging is off by default and capped (`RequestBodyLogLimit`,
  `ResponseBodyLogLimit`, 32 KB). Never log `Authorization`, cookies, tokens or request bodies that contain personal
  or credential data. Prefer allow-listing headers over logging all.
- `IHttpLoggingInterceptor` (`.NET 8`) receives per-request and per-response callbacks to toggle fields, trim bodies or add
  custom fields; endpoint-level settings apply first, the interceptor can override them. Use it for redaction rather
  than logging everything and scrubbing later.
- Endpoint-level control: `[HttpLogging(...)]`/`.WithHttpLogging(...)`. Compliance-grade redaction of structured log
  arguments: [../runtime/logging-diagnostics-telemetry.md](../runtime/logging-diagnostics-telemetry.md).
- Body logging buffers and costs allocations; keep it off in production unless investigating.

## W3C logging

`ASP.NET Core 6+`: IIS-style W3C extended log files.

```csharp
builder.Services.AddW3CLogging(options =>
{
    options.LoggingFields = W3CLoggingFields.All;
    options.LogDirectory = "/var/log/app";
    options.FlushInterval = TimeSpan.FromSeconds(2);
});

app.UseW3CLogging();
```

Use it when a downstream log pipeline expects W3C files. Otherwise prefer structured logs plus metrics and traces.

## Built-in metrics

`ASP.NET Core 8+`: `System.Diagnostics.Metrics` instruments, OpenTelemetry-aligned, collected by the OpenTelemetry SDK,
`dotnet-counters` or the Aspire dashboard.

| Meter | Examples |
|---|---|
| `Microsoft.AspNetCore.Hosting` | `http.server.request.duration`, `http.server.active_requests` |
| `Microsoft.AspNetCore.Server.Kestrel` | connection counts, TLS handshakes, queue length |
| `Microsoft.AspNetCore.Http.Connections` | SignalR connection and transport metrics |
| `Microsoft.AspNetCore.Routing` | route match attempts |
| `Microsoft.AspNetCore.Diagnostics` | handled and unhandled exceptions |
| `Microsoft.AspNetCore.RateLimiting` | leases, queued requests, rejections |
| `Microsoft.AspNetCore.Identity` (`.NET 10`) | user create/update/delete, sign-ins, password checks |
| `Microsoft.AspNetCore.MemoryPool` (`.NET 10`) | pool usage and eviction |

```csharp
builder.Services.AddOpenTelemetry()
    .WithMetrics(metrics => metrics.AddMeter("Microsoft.AspNetCore.Hosting", "Microsoft.AspNetCore.Server.Kestrel"))
    .WithTracing(tracing => tracing.AddSource("Microsoft.AspNetCore"));
```

- Enrich the request duration metric with `IHttpMetricsTagsFeature.Tags.Add(...)`; keep tag cardinality bounded (never
  add user ids or raw paths). The feature is present only when something listens: null-check it.
- `ASP.NET Core 9+`: opt noisy endpoints out with `.DisableHttpMetrics()` or `[DisableHttpMetrics]` (controllers, hubs,
  gRPC services); `IHttpMetricsTagsFeature.MetricsDisabled = true` does it dynamically.
- Create app metrics with `IMeterFactory` from DI (registered by default) so tests can isolate them; assert with
  `MetricCollector<T>` from `Microsoft.Extensions.Diagnostics.Testing` ([testing.md](testing.md)).
- `ASP.NET Core 11`: the HTTP server request activity natively carries the required OpenTelemetry HTTP semantic-convention
  attributes (`http.request.method`, `url.path`, `http.response.status_code`, `server.address`), so
  `OpenTelemetry.Instrumentation.AspNetCore` is no longer needed to get them; subscribe with `AddSource("Microsoft.AspNetCore")`.
  Compare what the library adds beyond the required attributes before dropping it. Suppress the attributes with the
  `Microsoft.AspNetCore.Hosting.SuppressActivityOpenTelemetryData` `AppContext` switch set to `true`.
- OpenTelemetry wiring, exporters and `ActivitySource` design: [../runtime/logging-diagnostics-telemetry.md](../runtime/logging-diagnostics-telemetry.md).

## Tracing

- The HTTP server activity source is `Microsoft.AspNetCore`; register it with `AddSource` to collect the built-in request
  activity (with `.NET 11` it already carries the required semantic-convention attributes, so no instrumentation package
  is needed for them).
- SignalR emits activities from `Microsoft.AspNetCore.SignalR.Server` and `Microsoft.AspNetCore.SignalR.Client`
  (`ASP.NET Core 9+`), one activity per hub method call with context propagation between client and server.

## Performance

- Exceptions are expensive; do not use them for expected outcomes (not found, validation, conflicts). Return
  `TypedResults`/`Results<…>` and keep `IExceptionHandler` for the unexpected.
- Keep probes cheap: `.DisableHttpMetrics()` on health endpoints (`.NET 9`), per-check timeouts, cached results for
  slow dependencies, and `ShortCircuit()` or a separate internal port so probes skip the middleware pipeline.
- `CombineLogs = true` (`.NET 8`) writes one HTTP log entry per request instead of several. Leave request and response
  body logging off outside diagnostics; it buffers bodies. `.NET 11` pools the response buffering stream used by HTTP
  logging.
- Use `LoggerMessage`/the logging source generator for hot-path logs and check `IsEnabled` before building expensive
  arguments ([../runtime/logging-diagnostics-telemetry.md](../runtime/logging-diagnostics-telemetry.md)).
- Metrics are cheap when nobody listens (`IHttpMetricsTagsFeature` is absent); keep custom tag sets small and bounded.
- Sample traces in production (`ParentBased` samplers) rather than recording every request; HTTP request activities are
  created per request.

## Pitfalls

- Throwing after the response has started yields a truncated body and a connection error; stream defensively and
  surface errors before the first write.
- `ProblemDetails` for 5xx must not include exception text; add a trace id and look the detail up in logs.
- `UseExceptionHandler` before `UseHsts`/`UseHttpsRedirection`/routing; after them it misses their failures.
- Health checks that call the same slow dependency on every probe become the outage; cache and time-box them.
- Logging both in `IExceptionHandler` and in `UseHttpLogging` bodies duplicates sensitive data; log once, redacted.
- Metrics tags with unbounded values (ids, URLs) explode series counts.

## Sources

- [Handle errors in ASP.NET Core APIs](https://learn.microsoft.com/en-us/aspnet/core/fundamentals/error-handling-api)
- [Handle errors in ASP.NET Core](https://learn.microsoft.com/en-us/aspnet/core/fundamentals/error-handling)
- [Health checks in ASP.NET Core](https://learn.microsoft.com/en-us/aspnet/core/host-and-deploy/health-checks)
- [HTTP logging in ASP.NET Core](https://learn.microsoft.com/en-us/aspnet/core/fundamentals/http-logging/)
- [ASP.NET Core metrics](https://learn.microsoft.com/en-us/aspnet/core/log-mon/metrics/metrics)
- [What's new in ASP.NET Core 8](https://learn.microsoft.com/en-us/aspnet/core/release-notes/aspnetcore-8.0)
- [What's new in ASP.NET Core 9](https://learn.microsoft.com/en-us/aspnet/core/release-notes/aspnetcore-9.0)
- [What's new in ASP.NET Core 10](https://learn.microsoft.com/en-us/aspnet/core/release-notes/aspnetcore-10.0)
- [What's new in ASP.NET Core 11](https://learn.microsoft.com/en-us/aspnet/core/release-notes/aspnetcore-11)

Verified against .NET SDK 11.0.100 documentation (C# 15, .NET 11) on 2026-12-02.
