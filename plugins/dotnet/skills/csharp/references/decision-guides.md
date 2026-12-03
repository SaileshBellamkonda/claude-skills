# Decision Guides

Short decision tables for the choices that recur in C# and ASP.NET Core code: type kinds, abstractions, error models, hosting, serialization, caching, lifetimes and logging.
Applies to: C# 1–15, .NET 8–11, ASP.NET Core 8–11

## Contents

- [How to use these tables](#how-to-use-these-tables)
- [Class, record, struct or record struct](#class-record-struct-or-record-struct)
- [Interface or abstract class](#interface-or-abstract-class)
- [Exceptions or result types](#exceptions-or-result-types)
- [Minimal APIs or controllers](#minimal-apis-or-controllers)
- [Sync or async](#sync-or-async)
- [Task or ValueTask](#task-or-valuetask)
- [Collection types](#collection-types)
- [JSON: reflection or source generation](#json-reflection-or-source-generation)
- [Native AOT, ReadyToRun or JIT](#native-aot-readytorun-or-jit)
- [IMemoryCache, HybridCache or IDistributedCache](#imemorycache-hybridcache-or-idistributedcache)
- [DI lifetime](#di-lifetime)
- [Options interfaces](#options-interfaces)
- [HttpClient registration](#httpclient-registration)
- [Logging approach](#logging-approach)
- [Sources](#sources)

## How to use these tables

- Each table lists the options, when to choose each, when to avoid it, and where the detail lives.
- The project's existing conventions win over these defaults: find a sibling implementation first.
- Gate every option on the effective language version and target framework ([language/versions.md](language/versions.md)).
  Tags: `C# 15` needs SDK 11.0.100 and `net11.0`; `.NET 9` means that release or later.
- When two options both fit, pick the simpler and the one the team already uses; measure before choosing for speed.

## Class, record, struct or record struct

| Option | Choose when | Avoid when |
|---|---|---|
| `sealed class` | Identity and mutable state matter; services, handlers, entities, anything with behavior | A small immutable value; a pure data carrier that needs value equality |
| `record` (class) | Immutable data with value equality and `with` copies: DTOs, messages, events, API models, domain values | Persistence entities that need identity-based change tracking; large mutable state |
| `struct` | Under about 16 bytes, one logical value, immutable, rarely boxed; stored in arrays or embedded in other objects | Mutable, large, boxed often (interfaces, non-generic collections), or needs identity or inheritance |
| `readonly record struct` | Small value objects with value equality: money, points, strongly typed ids | Larger than the copy cost allows; frequently boxed; needs inheritance |
| `ref struct` | Stack-only buffers and parsers over `Span<T>`; no heap storage allowed | Anything captured by lambdas, stored in fields of classes, boxed, or kept as a field of a non-ref type |

- Microsoft's guideline: avoid a struct unless it represents a single value, is under 16 bytes, is immutable and is not
  boxed frequently; otherwise use a class.
- Records on EF Core entities: value equality conflicts with identity-based tracking; keep entities as classes and use
  records for the DTO side ([efcore/modeling.md](efcore/modeling.md)).
- Default new data carriers to `record` with `required` and `init` members; default new services to `sealed class`
  with a primary constructor.
- Detail: [language/types-and-records.md](language/types-and-records.md#records), [language/types-and-records.md](language/types-and-records.md#structs),
  [language/memory-ref-and-unsafe.md](language/memory-ref-and-unsafe.md).

## Interface or abstract class

| Option | Choose when | Avoid when |
|---|---|---|
| Interface | A capability or boundary several unrelated types satisfy; a seam for DI and tests; plug-in contracts | A single implementation with no seam needed (extra indirection); sharing state or code |
| Interface with default members | Evolving a published interface without breaking implementers | The default needs state; the default hides a required behavior |
| Interface with `static abstract` members (C# 11) | Generic math, factories (`T.Create()`), parsing (`T.Parse`) over type parameters | Runtime polymorphism (static abstract members cannot be called through the interface type) |
| Abstract class | Shared state, a template method, invariants enforced in a base constructor; a closed family you own | Callers need to implement several contracts at once (single inheritance) |
| `sealed class` only | Internal code with no variation; concrete type injected directly | Public extension points consumers must replace |
| `closed` hierarchy (C# 15) | A fixed set of subtypes in one assembly with exhaustive `switch` | Consumers must add cases; projects below `net11.0` |

- Define an interface at the consumer's boundary, not for every class; interface-per-class with one implementation
  adds files, not value.
- Adding a member to a published interface breaks implementers unless it has a default implementation; adding an
  abstract member to an abstract class breaks derived classes.
- Detail: [language/types-and-records.md](language/types-and-records.md#interfaces), [language/generics.md](language/generics.md),
  [language/unions-and-closed-hierarchies.md](language/unions-and-closed-hierarchies.md#closed-hierarchies).

## Exceptions or result types

| Option | Choose when | Avoid when |
|---|---|---|
| Exceptions | Unexpected failures, broken invariants, programmer errors, I/O and infrastructure faults; the caller usually cannot recover locally | Expected outcomes such as "not found" or "validation failed" on hot paths; every call site must branch |
| `TryXxx` with `bool` and `out` | A parse or lookup where failure is routine and a single success value is returned | Several distinct failure reasons the caller must tell apart |
| `Result<T>` or an error object | A business operation with named failure cases the caller must handle; pipelines of fallible steps | Truly unexpected faults (let them throw); libraries where a consumer expects exceptions |
| Pre-C# 15 closed alternative | `net10.0` or lower: sealed records with a private base constructor and an exhaustive `switch` | A project that can use C# 15 unions |
| `union` (C# 15, `net11.0`) | `union Result<T>(T, Error)`: exactly one of several case types with compiler-checked exhaustive matching | Anything below `net11.0` or a project that has not opted in to C# 15 |
| `null` or `Nullable<T>` | Absence is the only failure and nullable annotations make it visible | The reason for failure matters |

- Throwing is far costlier than returning a value; do not use exceptions for routine control flow, and measure before
  assuming either way.
- Boundaries translate: domain results become HTTP responses in one place (`TypedResults`, `ProblemDetails`); unexpected
  exceptions reach `IExceptionHandler`.
- Detail: [language/statements-and-exceptions.md](language/statements-and-exceptions.md#choosing-exception-types),
  [language/unions-and-closed-hierarchies.md](language/unions-and-closed-hierarchies.md#decide-first),
  [aspnetcore/errors-problem-details-health.md](aspnetcore/errors-problem-details-health.md#iexceptionhandler).

## Minimal APIs or controllers

| Option | Choose when | Avoid when |
|---|---|---|
| Minimal APIs | Small, flat, handler-focused endpoints; startup, memory or Native AOT matter; `TypedResults` end to end; new services | The app needs MVC filters with ordering, `ModelState`, custom model binders or XML content negotiation |
| Controllers | An existing MVC code base; rich binding and validation hooks; action, result and resource filters; `ApiExplorer` customizations | Native AOT or trimming (controllers raise trim warnings); tiny services where the ceremony outweighs the value |
| Both in one app | Migrating gradually; they share routing, auth, OpenAPI and `ProblemDetails` | Two styles for the same feature area |

- Group minimal endpoints with `MapGroup` per feature and extension methods per file; avoid one giant `Program.cs`.
- Validation: `AddValidation()` for minimal APIs (`ASP.NET Core 10`); `[ApiController]` for controllers.
- Detail: [aspnetcore/minimal-apis.md](aspnetcore/minimal-apis.md), [aspnetcore/controllers-web-api.md](aspnetcore/controllers-web-api.md#controllers-or-minimal-apis),
  [aot/aspnetcore-and-hosting-aot.md](aot/aspnetcore-and-hosting-aot.md#compatibility-table),
  [migration/aspnetcore-modernization.md](migration/aspnetcore-modernization.md).

## Sync or async

| Option | Choose when | Avoid when |
|---|---|---|
| `async` method | The work is I/O bound: network, disk, database, waiting on another system | Pure CPU work that finishes in microseconds; trivial pass-through that adds a state machine |
| Synchronous method | CPU-bound and short; constructors, property getters, `Dispose`, pure functions | Anything that blocks on I/O inside a request or UI thread |
| `Task.Run` | Offloading long CPU work from a UI thread | ASP.NET Core request paths (it hands the work to another pool thread and gains nothing) |
| Sync wrapper over async | Never in libraries; at most at a process entry point with no synchronization context | Request handlers, library code (deadlocks, thread-pool starvation) |
| Async wrapper over sync (`Task.Run`) | Never presented as "async I/O" by a library | Public APIs: callers cannot tell it consumes a thread |

- If a method awaits, the whole call chain is async and passes a `CancellationToken`.
- Both a sync and an async overload are justified only when a caller truly cannot await; implement them independently
  rather than one over the other.
- Detail: [language/async-and-iterators.md](language/async-and-iterators.md#the-async-model), [language/async-and-iterators.md](language/async-and-iterators.md#sync-over-async),
  [runtime/async-threading-time.md](runtime/async-threading-time.md#thread-pool-guidance).

## Task or ValueTask

| Option | Choose when | Avoid when |
|---|---|---|
| `Task` / `Task<T>` | The default for every async method; results are awaited, stored, combined or awaited twice | Never wrong, only occasionally allocation-heavy on hot synchronous paths |
| `ValueTask<T>` | The method often completes synchronously (cache hit, buffered read) and a measurement shows allocation matters; implementing pooled completion | Public APIs without a measured need (changing later is breaking); results awaited more than once |
| Cached `Task<T>` | A small set of results returned repeatedly | Results that vary per call |

- A `ValueTask` is awaited exactly once; to await twice, store, or pass to `Task.WhenAll`, call `.AsTask()` once.
- Analyzer CA2012 flags incorrect use.
- Detail: [language/async-and-iterators.md](language/async-and-iterators.md#valuetask).

## Collection types

| Need | Choose | Avoid |
|---|---|---|
| Ordered, index access, mutable (internal) | `List<T>` | Exposing it from a public API |
| Fixed size, interop, tight loops | `T[]` | Growing arrays by hand |
| Immutable snapshot, no allocation wrapper | `ImmutableArray<T>` | `default(ImmutableArray<T>)` unchecked (uninitialized), frequent builds without a builder |
| Key lookup, mutable | `Dictionary<TKey,TValue>` | Sharing across threads without synchronization |
| Key lookup, built once, read many | `FrozenDictionary<TKey,TValue>` (`.NET 8`) | Frequently rebuilt data (creation is slow) |
| Unique membership | `HashSet<T>`; read-only static: `FrozenSet<T>` | `List<T>.Contains` on large sets |
| Insertion order plus key lookup | `OrderedDictionary<TKey,TValue>` (`.NET 9`) | A plain `Dictionary` when order matters |
| Thread-safe map | `ConcurrentDictionary<TKey,TValue>` | Side effects in `GetOrAdd` factories |
| Producer and consumer | `Channel<T>` | `BlockingCollection<T>` in async code |
| Public return, read-only view | `IReadOnlyList<T>`, `IReadOnlyCollection<T>`, `IReadOnlyDictionary<TKey,TValue>` | `List<T>`, `IList<T>`, `ICollection<T>` unless callers must mutate |
| Public parameter | `IEnumerable<T>` for one forward pass; `IReadOnlyCollection<T>` when `Count` helps; `ReadOnlySpan<T>` for synchronous, allocation-free calls | Concrete collection types |

- Collection expressions (`[1, 2, 3]`) work for all of these; the target type picks the collection.
- Return empty collections, never `null`.
- Detail: [runtime/collections-and-linq.md](runtime/collections-and-linq.md#choosing-a-collection), [runtime/collections-and-linq.md](runtime/collections-and-linq.md#frozen-collections),
  [runtime/collections-and-linq.md](runtime/collections-and-linq.md#immutable-collections), [language/collections-tuples-ranges.md](language/collections-tuples-ranges.md).

## JSON: reflection or source generation

| Option | Choose when | Avoid when |
|---|---|---|
| Source generation (`JsonSerializerContext`) | Native AOT or trimming; startup and throughput matter; the set of serialized types is known at compile time; new code by default | Types discovered at run time (plug-ins, open-ended `object` graphs) |
| Reflection-based `System.Text.Json` | Dynamic or unknown types, prototypes, tests | Native AOT, trimmed apps, cold-start sensitive services |
| `JsonNode` or `JsonDocument` | Reading a few fields from a payload without a model; patching documents | Hot paths over large payloads (allocations) |
| `Utf8JsonReader` and `Utf8JsonWriter` | Streaming, very large or latency-critical payloads | Ordinary DTO mapping |
| Newtonsoft.Json | A legacy dependency or a feature `System.Text.Json` lacks and you cannot work around | New code; AOT and trimming |

- Set `JsonSerializerIsReflectionEnabledByDefault` to `false` to catch generator misses early (`PublishAot` sets it).
- ASP.NET Core: insert the context into `ConfigureHttpJsonOptions` with `TypeInfoResolverChain`.
- Detail: [runtime/json-serialization.md](runtime/json-serialization.md#source-generation), [aot/aot-friendly-patterns.md](aot/aot-friendly-patterns.md#systemtextjson-source-generation),
  [migration/aspnetcore-modernization.md](migration/aspnetcore-modernization.md#newtonsoftjson-to-systemtextjson).

## Native AOT, ReadyToRun or JIT

| Option | Property | Choose when | Avoid when |
|---|---|---|---|
| JIT (default) | none | Long-running servers; reflection, dynamic loading or dynamic code; fastest iteration; peak throughput with tiered PGO | Cold start or image size dominate |
| ReadyToRun | `PublishReadyToRun` | Faster startup while keeping the JIT and full reflection; CLI tools and cold-start-sensitive services | The smallest size; targets older than the baseline CPU assumptions (`.NET 11` raised them) |
| Trimmed self-contained | `PublishTrimmed` | Smaller output when the code is annotated for trimming | Reflection-heavy code without annotations |
| Native AOT | `PublishAot` | Fast start, small footprint, many instances, serverless, no JIT allowed; you control dependencies and can fix warnings | Plug-ins, `Reflection.Emit`, MVC and other unsupported web features; one binary for several OS or CPU targets |

- Unit tests run on the JIT: prove AOT compatibility with a published smoke executable
  ([testing-recipes.md](testing-recipes.md#h-test-native-aot-compatibility)).
- Measure the real workload on both; for one long-running server the JIT often wins on throughput.
- Detail: [aot/overview-and-setup.md](aot/overview-and-setup.md#when-to-choose-native-aot), [runtime/deployment-publishing.md](runtime/deployment-publishing.md#publish-models),
  [aot/aspnetcore-and-hosting-aot.md](aot/aspnetcore-and-hosting-aot.md).

## IMemoryCache, HybridCache or IDistributedCache

| Option | Choose when | Avoid when |
|---|---|---|
| `HybridCache` | The default for new code that reads from a slower source: in-process L1 plus optional shared L2, stampede protection, serialization, tags | You need direct access to cache entries and eviction callbacks |
| `IMemoryCache` | One process, simple values held by reference, eviction callbacks, size limits | Several instances that must share data; mutable cached objects |
| `IDistributedCache` | A shared byte-array store (Redis, SQL Server) behind your own layer; legacy code | New code that also wants L1 speed and stampede protection (use `HybridCache` over it) |
| Output caching | Whole HTTP responses | Per-user data without vary rules |
| Frozen collection | Immutable lookup data built once | Data that expires or changes |

- Never put user-controlled input directly into a cache key without normalizing it.
- Detail: [runtime/caching-resilience.md](runtime/caching-resilience.md#choosing-a-cache), [runtime/caching-resilience.md](runtime/caching-resilience.md#hybridcache),
  [aspnetcore/performance-caching-rate-limiting.md](aspnetcore/performance-caching-rate-limiting.md#output-caching).

## DI lifetime

| Lifetime | Choose when | Avoid when |
|---|---|---|
| Singleton | Stateless and thread safe, expensive to create, shared configuration, caches, `HttpClient` handlers | It captures scoped services (captive dependency); holds per-request state |
| Scoped | A unit of work: one web request, one message; `DbContext`, unit-of-work objects | Resolved from the root provider (silently becomes a singleton) |
| Transient | Light, stateless, cheap to create; each consumer needs its own instance | Disposable types resolved from the root provider (they live until shutdown) |
| Keyed (`.NET 8`) | Several implementations of one service type chosen by key | Magic strings scattered across files; `AnyKey` typos |
| Factory (`Func<T>` or `IServiceScopeFactory`) | A singleton or hosted service needs scoped work per iteration | Anything resolvable by plain constructor injection |

- Turn on `ValidateScopes` and `ValidateOnBuild` in tests and CI; they default to on only in `Development`.
- On `net11.0` scope disposal continues after a failing `Dispose` and aggregates exceptions.
- Detail: [runtime/hosting-di-configuration.md](runtime/hosting-di-configuration.md#dependency-injection), [runtime/hosting-di-configuration.md](runtime/hosting-di-configuration.md#di-pitfalls),
  [runtime/hosting-di-configuration.md](runtime/hosting-di-configuration.md#keyed-services).

## Options interfaces

| Interface | Choose when | Avoid when |
|---|---|---|
| `IOptions<T>` | Settings read once at startup; singleton consumers | The values must reflect configuration changes |
| `IOptionsSnapshot<T>` | Scoped consumers that want a fresh value per request | Singleton consumers (not available there) |
| `IOptionsMonitor<T>` | Singletons and background services that react to changes (`OnChange`) | Values that must not change mid-flight |

- Validate with `ValidateDataAnnotations` or a generated validator and `ValidateOnStart`.
- Detail: [runtime/hosting-di-configuration.md](runtime/hosting-di-configuration.md#options-pattern), [runtime/hosting-di-configuration.md](runtime/hosting-di-configuration.md#options-validation).

## HttpClient registration

| Option | Choose when | Avoid when |
|---|---|---|
| Typed client (`AddHttpClient<T>`) | One client per remote service with its own class; the default for application code | Capturing it in a singleton (handler rotation is lost) |
| Named client (`CreateClient("name")`) | A singleton or middleware that needs fresh clients; several configurations | Names built from unbounded input |
| Keyed client (`AddAsKeyed`, `.NET 9`) | Injecting a named client straight into constructors | Transient lifetime; `ConfigureHttpClientDefaults` with `AddAsKeyed` (every name resolves) |
| Static or singleton `HttpClient` with `SocketsHttpHandler` | No DI (tools, small apps); set `PooledConnectionLifetime` | Apps that need handler pipelines or per-service configuration |
| `new HttpClient()` per call | Never on a hot path | Socket exhaustion, no DNS refresh |

- Add `AddStandardResilienceHandler()` once per client; disable retries for non-idempotent methods.
- Detail: [runtime/networking-http.md](runtime/networking-http.md#httpclient-lifetime), [runtime/networking-http.md](runtime/networking-http.md#ihttpclientfactory),
  [runtime/networking-http.md](runtime/networking-http.md#http-resilience).

## Logging approach

| Option | Choose when | Avoid when |
|---|---|---|
| `[LoggerMessage]` source generator | Library code, hot paths, anything with stable event ids and many call sites; AOT | One-off messages in startup code where a plain call reads better |
| `logger.LogInformation("... {Name}", name)` | Infrequent application-level messages with a structured template | Hot paths (boxing, template parsing per call) |
| String interpolation or concatenation in the message | Never | It destroys structure and allocates even when the level is off |
| `Activity` and `Meter` (OpenTelemetry) | Traces and metrics across services; request timing; counts | Free-text diagnostics (use logs) |
| Redaction (`Microsoft.Extensions.Compliance.Redaction`) | Values classified as sensitive that must appear in logs masked or hashed | Secrets (never log them at all) |
| Third-party sink (Serilog and similar) | A project already standardized on it, via the `ILogger` abstraction | Replacing `ILogger` in library signatures |
| `Console.WriteLine` | Output of a command-line tool | Diagnostics in services |

- Libraries depend on `Microsoft.Extensions.Logging.Abstractions` only; the host chooses providers.
- Detail: [runtime/logging-diagnostics-telemetry.md](runtime/logging-diagnostics-telemetry.md#loggermessage-source-generator), [runtime/logging-diagnostics-telemetry.md](runtime/logging-diagnostics-telemetry.md#redaction-and-compliance),
  [style/security.md](style/security.md#logging), [aot/aot-friendly-patterns.md](aot/aot-friendly-patterns.md#logging-and-regex-generators).

## Sources

- [Choosing between class and struct](https://learn.microsoft.com/en-us/dotnet/standard/design-guidelines/choosing-between-class-and-struct)
- [Records (C# reference)](https://learn.microsoft.com/en-us/dotnet/csharp/language-reference/builtin-types/record)
- [Interfaces, including default and static abstract members](https://learn.microsoft.com/en-us/dotnet/csharp/fundamentals/types/interfaces)
- [Compare minimal APIs and controller-based APIs](https://learn.microsoft.com/en-us/aspnet/core/fundamentals/apis)
- [ValueTask consumption rules](https://learn.microsoft.com/en-us/dotnet/api/system.threading.tasks.valuetask-1)
- [Collections and data structures](https://learn.microsoft.com/en-us/dotnet/standard/collections/)
- [How to use source generation in System.Text.Json](https://learn.microsoft.com/en-us/dotnet/standard/serialization/system-text-json/source-generation)
- [Native AOT deployment](https://learn.microsoft.com/en-us/dotnet/core/deploying/native-aot/)
- [HybridCache library in ASP.NET Core](https://learn.microsoft.com/en-us/aspnet/core/performance/caching/hybrid)
- [Dependency injection in .NET: service lifetimes](https://learn.microsoft.com/en-us/dotnet/core/extensions/dependency-injection/service-lifetimes)
- [Options pattern in .NET](https://learn.microsoft.com/en-us/dotnet/core/extensions/options)
- [IHttpClientFactory with .NET](https://learn.microsoft.com/en-us/dotnet/core/extensions/httpclient-factory)
- [Logging source generation](https://learn.microsoft.com/en-us/dotnet/core/extensions/logger-message-generator)

Verified against .NET SDK 11.0.100 documentation (C# 15, .NET 11) on 2026-12-02.
