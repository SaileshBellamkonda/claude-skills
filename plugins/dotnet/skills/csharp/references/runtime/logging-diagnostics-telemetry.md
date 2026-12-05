# Logging, Diagnostics and Telemetry

ILogger and structured logging, the LoggerMessage source generator, redaction, Activity tracing, Meter metrics, OpenTelemetry wiring, EventSource and the diagnostics tools.
Applies to: .NET 5–11

## Contents

- [ILogger basics](#ilogger-basics)
- [LoggerMessage source generator](#loggermessage-source-generator)
- [Where log methods live and message hygiene](#where-log-methods-live-and-message-hygiene)
- [Scopes](#scopes)
- [Filtering and providers](#filtering-and-providers)
- [Redaction and compliance](#redaction-and-compliance)
- [Tracing with Activity](#tracing-with-activity)
- [Metrics with Meter](#metrics-with-meter)
- [OpenTelemetry wiring](#opentelemetry-wiring)
- [EventSource and EventPipe](#eventsource-and-eventpipe)
- [Diagnostics tools](#diagnostics-tools)
- [Health checks](#health-checks)
- [Additions by release](#additions-by-release)
- [Sources](#sources)

## ILogger basics

Inject `ILogger<T>` (the category is the full type name of `T`). Inject `ILoggerFactory` only to create loggers with a computed category.

| Level | Typical use |
|---|---|
| `Trace`, `Debug` | Development detail; may contain sensitive data; off in production |
| `Information` | Normal flow milestones |
| `Warning` | Unexpected but handled |
| `Error` | Operation failed; always pass the exception |
| `Critical` | Process or data-integrity threatening |

Rules:

- Use message templates with named placeholders, not interpolation: `logger.LogInformation("Order {OrderId} shipped", orderId);`. The template is a constant, values stay as structured properties, and filtering and indexing work.
- Never write `logger.LogInformation($"Order {orderId}")`; it allocates every time and loses structure (analyzers CA2254 and CA1848 flag it).
- Pass exceptions as the first argument: `logger.LogError(ex, "Import failed for {File}", file);`.
- Do not log secrets, tokens, passwords or personal data; see [Redaction and compliance](#redaction-and-compliance) and [../style/security.md](../style/security.md).
- Guard expensive argument computation: `if (logger.IsEnabled(LogLevel.Debug)) { ... }`. Analyzer CA1873 flags potentially expensive arguments (from `.NET 11` it reports only Information level and below and names the reason).
- Placeholders bind by position, not name; keep argument order identical to the template.
- Avoid logging in tight loops at `Information`; log batches or counts.

## LoggerMessage source generator

`[LoggerMessage]` (`.NET 6`) generates the implementation of a `partial` method. It removes boxing and temporary allocations, caches the parsed template, produces compile-time diagnostics and is trim and AOT friendly (no reflection).

```csharp
public sealed partial class ImportService(ILogger<ImportService> logger)
{
    [LoggerMessage(EventId = 1001, Level = LogLevel.Information, Message = "Imported {Count} rows from {File}")]
    private partial void LogImported(int count, string file);

    [LoggerMessage(EventId = 1002, Level = LogLevel.Error, Message = "Import failed for {File}")]
    private partial void LogFailed(Exception exception, string file);

    [LoggerMessage(EventId = 1003, Message = "Retry {Attempt}")]
    private partial void LogRetry(LogLevel level, int attempt);   // dynamic level
}
```

- Constraints: the method is `partial` and returns `void`; names and parameter names must not start with an underscore; no `params`, `scoped`, `out` or `ref struct` parameters. A `static` method needs an `ILogger` parameter (use `this ILogger logger` for an extension method).
- The first `ILogger`, `LogLevel` and `Exception` parameters are special; later ones are ordinary template values. Do not put a placeholder for the exception in the template.
- Template placeholders match parameter names case-insensitively (`{File}` binds `file`). Parameters without a placeholder raise SYSLIB1015 and appear only in structured state.
- Instance methods take the logger from an `ILogger` field; since `.NET 9` also from an `ILogger` primary-constructor parameter (the field wins when both exist).
- Constructor overloads (`.NET 8`): `LoggerMessage(LogLevel level, string message)`, `(LogLevel level)`, `(string message)`; the event id is generated if omitted. `EventName` sets the event name.
- Use unique event ids (the generator warns on duplicates within a type); see the next section for ranges per library.
- Generic logging methods are supported `.NET 11`, mainly to avoid boxing; `allows ref struct` is not (SYSLIB1011).
- Format specifiers work: `"Value is {Value:E}"`.
- The rendered message uses the invariant culture whatever `CurrentCulture` is (`1234.5` under `de-DE` too), in the generator and `LoggerMessage.Define` alike; the text is never localized.
- A fixed-level message with no placeholders is emitted exactly as written: `"Literal {{braces}}"` logs the doubled braces, while the same escape renders `{braces}` once the message has a placeholder or a dynamic level. Avoid literal braces in argument-less messages.
- Prefer the generator for every hot or repeated message; `LoggerMessage.Define` supports at most six parameters and no dynamic level.
- In Native AOT projects use the generator exclusively; see [../aot/aot-friendly-patterns.md](../aot/aot-friendly-patterns.md).

## Where log methods live and message hygiene

- A log method (`[LoggerMessage]`, or a scope helper) lives in the `partial` class that is its only caller. When several
  types share it, gather the shared methods in one internal static partial class (for example `Log`) in the library's
  own namespace, never in a namespace another library owns.
- When dashboards, alerts or tests key on event ids, assign them explicitly and keep them unique across the library
  (not only per type); ranges per component help, and a unit test that reflects over the assembly's `[LoggerMessage]`
  attributes can enforce uniqueness.
- Do not start a message with a level word (`INFO:`, `Error -`); every provider records the level already.
- Template arguments are scalars, enums or types that override `ToString` (or implement `IFormattable`); any other type
  logs its type name (collections render their items). Use `[LogProperties]` for a complex object.
- Event id and name are a message's stable identity: queries, alerts and tests key on them and on structured values,
  never on the rendered text, which changes with wording and localization.

## Scopes

`logger.BeginScope` attaches properties to every entry written inside the `using` block (providers must have scopes enabled, for example `IncludeScopes` on the console formatter).

```csharp
using (logger.BeginScope(new Dictionary<string, object> { ["OrderId"] = orderId }))
{
    LogProcessing();   // entries carry OrderId
}
```

- Scope state flows with `AsyncLocal`; it follows `await`s but not work started on unrelated queues.
- Keep scopes small and stable; do not allocate a scope per tiny operation on a hot path.
- Activities (below) also flow into logs through `ActivityTrackingOptions` when configured, giving trace and span ids per entry.

## Filtering and providers

```json
{
  "Logging": {
    "LogLevel": { "Default": "Information", "Microsoft": "Warning", "System.Net.Http": "Warning" },
    "Console": { "LogLevel": { "Default": "Information" } }
  }
}
```

```csharp
builder.Logging.ClearProviders();
builder.Logging.AddJsonConsole();
builder.Logging.AddFilter("MyApp.Noisy", LogLevel.Warning);
```

- The default host adds Console, Debug, EventSource and (Windows) EventLog providers; configuration under `Logging:` is read automatically and reloads for file providers.
- Provider-specific sections override `Logging:LogLevel` for that provider; the most specific category prefix wins.
- Production: structured output (`AddJsonConsole`) to stdout and let the platform ship it. Third-party sinks (Serilog and similar) plug in through `ILoggerFactory`; keep call sites on `ILogger<T>`.
- Serilog (`Serilog.Extensions.Logging`) takes the template from the `{OriginalFormat}` state entry, re-parses it and renders it with its own formatting, binding placeholders to state entries by exact, case-sensitive name. The generator and `LoggerMessage.Define` key each entry by the placeholder's spelling, so the generator's case-insensitive parameter match is safe; hand-built state (`IReadOnlyList<KeyValuePair<string, object?>>`) must match the template's casing.
- Unit tests: `NullLogger<T>.Instance`, or a fake provider; see [../style/testing.md](../style/testing.md).

## Redaction and compliance

Packages: `Microsoft.Extensions.Compliance.Abstractions` (data classification types), `Microsoft.Extensions.Compliance.Redaction` (redactors, `AddRedaction`), `Microsoft.Extensions.Telemetry` (`EnableRedaction` for logging).

1. Define a taxonomy of `DataClassification` values (for example `Private`, `Personal`, `Public`), exposed as attributes you can place on log parameters.
2. Register redactors per classification: `services.AddRedaction(b => b.SetRedactor<StarRedactor>(Taxonomy.Private));`.
3. Enable it in logging: `builder.Logging.EnableRedaction();`.
4. Mark sensitive parameters of `[LoggerMessage]` methods with the classification attribute.

```csharp
[LoggerMessage(0, LogLevel.Information, "User SSN: {SSN}")]
public static partial void LogUser(this ILogger logger, [Taxonomy.Private] string SSN);   // prints "User SSN: ****"
```

- Built-in redactors: `ErasingRedactor` (the default fallback; replaces with an empty string) and `HmacRedactor` (HMAC-SHA256 with `KeyId`; still experimental, warning EXTEXP0002). Keys must be secret, base64, at least 44 characters, and rotated.
- Custom redactors derive from `Redactor` (`GetRedactedLength`, `Redact`); a custom `IRedactorProvider` can replace the default provider. A redactor never throws for any input and writes exactly the length `GetRedactedLength` reports; decide on purpose whether a mask keeps the input length (a fixed-length mask hides it).
- Outside `[LoggerMessage]` (exception messages, span tags, HTTP traces) redact before building the text: `redactorProvider.GetRedactor(classification).Redact(value)`.
- Take `IRedactorProvider` from DI. A component that must also work in a host that never called `AddRedaction` needs a safe fallback that erases unknown classifications rather than passing them through.
- Add a new kind of sensitive data together with its classification, its attribute, a redactor mapping and a test of the mask.
- `[LogProperties]` (with `[TagName]` and `[LogPropertyIgnore]`; namespace `Microsoft.Extensions.Logging`, package `Microsoft.Extensions.Telemetry.Abstractions`) logs the public properties of a complex parameter as tags (`OmitReferenceName`, `SkipNullProperties`, `Transitive` options). The API reference shows experimental markers on parts of this surface, so expect an experimental-diagnostic warning and verify the exact ID before suppressing it.
- Redaction operates on strings, so classify scalar values; do not rely on it for object graphs.
- Redaction is a safety net. The first rule remains: do not put secrets into log arguments.

## Tracing with Activity

`System.Diagnostics.ActivitySource` and `Activity` are the .NET model of OpenTelemetry spans; no extra package is needed to emit them.

```csharp
public sealed class OrderProcessor
{
    private static readonly ActivitySource s_source = new("MyApp.Orders", "1.0.0");

    public async Task ProcessAsync(int orderId, CancellationToken cancellationToken)
    {
        using Activity? activity = s_source.StartActivity("ProcessOrder", ActivityKind.Internal);
        activity?.SetTag("order.id", orderId);
        try
        {
            await SubmitAsync(orderId, cancellationToken).ConfigureAwait(false);
        }
        catch (Exception ex)
        {
            activity?.SetStatus(ActivityStatusCode.Error, ex.Message);
            throw;
        }
    }
}
```

- `StartActivity` returns `null` when nobody listens; always use `activity?.`.
- Create one static `ActivitySource` per component; its name is what exporters subscribe to.
- `Activity.Current` flows through `AsyncLocal`; parent and child spans link automatically, and `HttpClient` and ASP.NET Core propagate W3C `traceparent` headers.
- Use `ActivityKind.Client`, `Server`, `Producer`, `Consumer` for remote operations; follow OpenTelemetry semantic-convention tag names.
- Keep tags low in cardinality and free of secrets or personal data.
- Span (activity) names are low in cardinality: the operation (`ProcessOrder`), never an instance, execution or user id (`ProcessOrder/314159`); put the id in a tag.
- `StartActivity` without an explicit parent context uses `Activity.Current`, which is an `AsyncLocal` and so flows into a long-running loop from whatever was current when it started. A worker loop that starts one root span per iteration sets `Activity.Current = null` first, or every iteration nests under an unrelated parent.
- `Activity.AddLink` after creation `.NET 9`; `ActivitySourceOptions` and `TelemetrySchemaUrl` (also on `Meter`) `.NET 10`.
- `.NET 10`: out-of-process serialization now includes activity events and links; rate-limited sampling of root activities is available (`[AS]*/-ParentRateLimitingSampler(100)` in `FilterAndPayloadSpecs`).
- `.NET 11`: `AddTracing` in `Microsoft.Extensions.Diagnostics` with `EnableTracing` and `DisableTracing` rules (also from configuration); `ActivitySourceFactory` is new and `ActivitySource` is unsealed.

## Metrics with Meter

`System.Diagnostics.Metrics`.

| Instrument | Use |
|---|---|
| `Counter<T>` | Monotonic count (requests, errors) |
| `UpDownCounter<T>` | Value that rises and falls (queue depth changes) |
| `Histogram<T>` | Distributions (latency, sizes) |
| `ObservableCounter<T>`, `ObservableUpDownCounter<T>`, `ObservableGauge<T>` | Sampled through a callback |
| `Gauge<T>` `.NET 9` | Record a non-additive value when it changes |

```csharp
public sealed class OrderMetrics
{
    private readonly Counter<long> _orders;
    private readonly Histogram<double> _duration;

    public OrderMetrics(IMeterFactory meterFactory)
    {
        Meter meter = meterFactory.Create("MyApp.Orders");   // IMeterFactory: .NET 8
        _orders = meter.CreateCounter<long>("myapp.orders.created", unit: "{order}");
        _duration = meter.CreateHistogram<double>("myapp.orders.duration", unit: "s");
    }

    public void Created(string channel) => _orders.Add(1, new KeyValuePair<string, object?>("channel", channel));

    public void Timed(double seconds) => _duration.Record(seconds);
}
```

- Register the factory with `services.AddMetrics()` (included by the default host) and create meters through `IMeterFactory` so tests and containers get isolated meters; `new Meter(...)` is for static, process-wide instrumentation.
- Names: lower-case, dot separated, with units (`s`, `By`, `{request}`). Tags must have bounded cardinality: values from a small, fixed set (status, outcome, provider, a registered operation name). Never tag with user ids, per-request or per-operation ids, URLs or exception messages, not even in one code path: a backend keeps a time series per tag combination for its whole retention period. Put such ids on the `Activity` (span) instead.
- Map a value outside the known set to one fixed fallback rather than tagging it verbatim (OpenTelemetry semantic conventions use `_OTHER`). A cardinality leak has no runtime signal; consider a review rule or a test that checks tag keys and values.
- An in-flight count (`UpDownCounter<T>`) increments when the work starts and decrements in `finally`, so a throw cannot leave it raised:

```csharp
_active.Add(1);
try
{
    await ProcessAsync(order, cancellationToken).ConfigureAwait(false);
}
finally
{
    _active.Add(-1);
}
```
- `MeterOptions` and instrument tags are available `.NET 8`; use `TagList` to avoid allocations on hot paths.
- Test with `MetricCollector<T>` (`Microsoft.Extensions.Diagnostics.Testing`) `.NET 8`.
- Out-of-process listeners can use wildcards such as `MyApp*` `.NET 9`.
- `MemoryCache` built-in metrics (`TrackStatistics = true`): see [caching-resilience.md](caching-resilience.md) `.NET 11`.

## OpenTelemetry wiring

OpenTelemetry for .NET is third-party (CNCF); versions are independent of the runtime. Typical packages: `OpenTelemetry.Extensions.Hosting`, `OpenTelemetry.Exporter.OpenTelemetryProtocol`, `OpenTelemetry.Instrumentation.AspNetCore`, `OpenTelemetry.Instrumentation.Http`, `OpenTelemetry.Instrumentation.Runtime`.

```csharp
builder.Services.AddOpenTelemetry()
    .ConfigureResource(r => r.AddService("orders-api"))
    .WithTracing(t => t
        .AddSource("MyApp.Orders")
        .AddAspNetCoreInstrumentation()
        .AddHttpClientInstrumentation())
    .WithMetrics(m => m
        .AddMeter("MyApp.Orders")
        .AddAspNetCoreInstrumentation()
        .AddRuntimeInstrumentation())
    .UseOtlpExporter();   // endpoint and headers come from OTEL_EXPORTER_OTLP_* variables
```

- Each `ActivitySource` and `Meter` must be added by name; unlisted sources produce nothing.
- Configure through standard environment variables (`OTEL_SERVICE_NAME`, `OTEL_EXPORTER_OTLP_ENDPOINT`, `OTEL_TRACES_SAMPLER`) so deployment, not code, chooses the backend.
- Sample in production for high-volume services; log correlation comes from `Activity.Current` trace ids.
- Native AOT: check each instrumentation package's AOT status before enabling it in an AOT app.

## EventSource and EventPipe

`System.Diagnostics.Tracing.EventSource` is the low-overhead ETW and EventPipe event mechanism used by the runtime (GC, thread pool, `System.Net.Http`, `System.Runtime` counters).

```csharp
[EventSource(Name = "MyApp-Orders")]
public sealed class OrdersEventSource : EventSource
{
    public static readonly OrdersEventSource Log = new();

    [Event(1, Level = EventLevel.Informational)]
    public void OrderShipped(int orderId) => WriteEvent(1, orderId);
}
```

- Consume in-process with `EventListener`; out-of-process with EventPipe, which needs no restart or special privileges.
- Start EventPipe at launch with environment variables: `DOTNET_EnableEventPipe=1`, `DOTNET_EventPipeConfig=<provider:keywords:level>`, `DOTNET_EventPipeOutputPath=<file>.nettrace`.
- Prefer `ActivitySource` and `Meter` for application telemetry; use `EventSource` for runtime-level or library diagnostics that must be near zero cost when disabled.
- `Microsoft-Diagnostics-DiagnosticSource` is the event source that serializes `Activity` and `Meter` data to out-of-process tools.

## Diagnostics tools

Install as .NET tools: `dotnet tool install --global dotnet-counters` (or run one-shot with `dotnet tool exec` or `dnx` since `.NET 10`).

| Tool | Command | Use |
|---|---|---|
| `dotnet-counters` | `monitor`, `collect` | Live and recorded runtime and `Meter` metrics (`System.Runtime`, `Microsoft.AspNetCore.Hosting`, custom meters) |
| `dotnet-trace` | `collect`, `convert` | CPU sampling and event traces (`.nettrace`, convert to speedscope or Chromium format) |
| `dotnet-dump` | `collect`, `analyze` | Full process dumps and `dumpheap`, `clrstack` analysis |
| `dotnet-gcdump` | `collect` | Managed heap snapshot for leak hunting (no native memory) |
| `dotnet-monitor` | service | Expose traces, dumps and metrics over HTTP in containers |
| `dotnet-stack` | `report` | Managed stacks of a live process (deadlock triage) |

- Find the target with `dotnet-counters ps`; the tools attach through a diagnostic IPC channel. In containers, share the `/tmp` diagnostic socket directory or use `dotnet-monitor`.
- Production crash capture: `DOTNET_DbgEnableMiniDump=1` with `DOTNET_DbgMiniDumpType`; `.NET 11` adds in-process crash reports (`DOTNET_EnableCrashReport=1` or `DOTNET_EnableCrashReportOnly=1`) on Linux and macOS.
- `DOTNET_EnableDiagnostics=0` disables the diagnostic channel; leave it enabled unless policy requires otherwise.
- Memory and GC investigations: [memory-spans-performance.md](memory-spans-performance.md).

## Health checks

Health checks are not ASP.NET Core-only. `IHealthCheck` and `IHealthCheckPublisher` (package `Microsoft.Extensions.Diagnostics.HealthChecks.Abstractions`), `AddHealthChecks`, `HealthCheckService` and the publisher hosted service (`Microsoft.Extensions.Diagnostics.HealthChecks`) work in any generic host, a worker included: inject `HealthCheckService` and call `CheckHealthAsync`. Ready-made checks: `AddResourceUtilizationHealthCheck` (`Microsoft.Extensions.Diagnostics.HealthChecks.ResourceUtilization`), `AddApplicationLifecycleHealthCheck` (`Microsoft.Extensions.Diagnostics.HealthChecks.Common`).

Only the HTTP endpoints (`MapHealthChecks`, liveness and readiness probes) need ASP.NET Core: see [../aspnetcore/errors-problem-details-health.md](../aspnetcore/errors-problem-details-health.md).

## Additions by release

| Release | Logging, diagnostics, telemetry |
|---|---|
| .NET 6 | `[LoggerMessage]` generator |
| .NET 8 | `IMeterFactory`, `MeterOptions` and tags, `LoggerMessage` constructor overloads, `MetricCollector<T>` |
| .NET 9 | `Gauge<T>`, `Activity.AddLink`, out-of-process meter wildcards, `ILogger` primary-constructor support in the generator |
| .NET 10 | `ActivitySourceOptions`, `TelemetrySchemaUrl`, activity events and links out of process, rate-limited trace sampling |
| .NET 11 | `AddTracing` rules, `ActivitySourceFactory`, generic `[LoggerMessage]` methods, CA1873 refinements, in-process crash reports |

## Sources

- [Compile-time logging source generation](https://learn.microsoft.com/en-us/dotnet/core/extensions/logging/source-generation)
- [Data redaction in .NET](https://learn.microsoft.com/en-us/dotnet/core/extensions/data-redaction)
- [Creating metrics (instrument types, tags and cardinality)](https://learn.microsoft.com/en-us/dotnet/core/diagnostics/metrics-instrumentation)
- [What's new in .NET 8 runtime](https://learn.microsoft.com/en-us/dotnet/core/whats-new/dotnet-8/runtime)
- [What's new in .NET libraries for .NET 9](https://learn.microsoft.com/en-us/dotnet/core/whats-new/dotnet-9/libraries)
- [What's new in .NET libraries for .NET 10](https://learn.microsoft.com/en-us/dotnet/core/whats-new/dotnet-10/libraries)
- [What's new in .NET libraries for .NET 11](https://learn.microsoft.com/en-us/dotnet/core/whats-new/dotnet-11/libraries)
- [What's new in .NET 11 runtime](https://learn.microsoft.com/en-us/dotnet/core/whats-new/dotnet-11/runtime)
- [What's new in the SDK and tooling for .NET 11](https://learn.microsoft.com/en-us/dotnet/core/whats-new/dotnet-11/sdk)
- [OpenTelemetry .NET](https://opentelemetry.io/docs/languages/dotnet/)
- [OpenTelemetry trace API: span names](https://github.com/open-telemetry/opentelemetry-specification/blob/main/specification/trace/api.md)
- [.NET app health checks](https://learn.microsoft.com/en-us/dotnet/core/diagnostics/diagnostic-health-checks)
- [Health checks packages source](https://github.com/dotnet/aspnetcore/tree/main/src/HealthChecks)
- [LoggerMessage generator emitter source](https://github.com/dotnet/runtime/blob/main/src/libraries/Microsoft.Extensions.Logging.Abstractions/gen/LoggerMessageGenerator.Emitter.cs)
- [LogValuesFormatter source](https://github.com/dotnet/runtime/blob/main/src/libraries/Microsoft.Extensions.Logging.Abstractions/src/LogValuesFormatter.cs)
- [ActivitySource source (parent from Activity.Current)](https://github.com/dotnet/runtime/blob/main/src/libraries/System.Diagnostics.DiagnosticSource/src/System/Diagnostics/ActivitySource.cs)
- [Activity source (Activity.Current is AsyncLocal)](https://github.com/dotnet/runtime/blob/main/src/libraries/System.Diagnostics.DiagnosticSource/src/System/Diagnostics/Activity.cs)
- [Serilog.Extensions.Logging: SerilogLogger](https://github.com/serilog/serilog-extensions-logging/blob/dev/src/Serilog.Extensions.Logging/Extensions/Logging/SerilogLogger.cs)

Verified against .NET SDK 11.0.100 documentation (C# 15, .NET 11) on 2026-12-02.
