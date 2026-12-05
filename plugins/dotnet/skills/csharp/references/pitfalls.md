# Common Pitfalls

Cross-cutting index of the most common C# and .NET mistakes, each with a one-line fix and a link to the detail file.
Applies to: C# 1–15 / .NET 5–11 / ASP.NET Core 5–11

## Contents

- [How to use](#how-to-use)
- [Async and threading](#async-and-threading)
- [Nullability](#nullability)
- [Collections and LINQ](#collections-and-linq)
- [Strings and culture](#strings-and-culture)
- [Dates and time](#dates-and-time)
- [Disposal and resources](#disposal-and-resources)
- [Exceptions](#exceptions)
- [DI and hosting](#di-and-hosting)
- [HttpClient and networking](#httpclient-and-networking)
- [JSON](#json)
- [ASP.NET Core](#aspnet-core)
- [Performance](#performance)
- [AOT and trimming](#aot-and-trimming)
- [Security](#security)
- [Language gotchas](#language-gotchas)
- [Sources](#sources)

## How to use

- **During a review or a bug hunt**, scan only the group that matches the code under review; each row is
  **Mistake** then **Fix** then the file with the depth.
- **Before generating code**, check [deprecations.md](deprecations.md) for removed APIs and the
  [diagnostics tables](diagnostics/compiler-cs.md) when a build code is involved.
- A row names a diagnostic id only where an analyzer or compiler reports the same mistake; the lookup tables are in
  [diagnostics/analyzers-ca-ide.md](diagnostics/analyzers-ca-ide.md).
- For a full review pass use [review-checklist.md](review-checklist.md); this file is the index of what goes wrong most often.

## Async and threading

| Mistake | Fix | Detail |
|---|---|---|
| `ConfigureAwait(false)`, `CancelAsync`, `DateTime.UtcNow` or `Guid.NewGuid()` in a Durable Task orchestrator (nondeterminism, deadlocks) | No `ConfigureAwait`; `Cancel()`; `context.CurrentUtcDateTime`; `context.NewGuid()` | [replay-safe code](libs/durabletask/replay-safe-code.md#skill-defaults-that-flip-in-orchestrator-code) |
| `.Result`, `.Wait()` or `GetAwaiter().GetResult()` on a task | `await`; make the caller async all the way | [sync over async](language/async-and-iterators.md#sync-over-async) |
| `async void` outside event handlers; an `async` lambda passed as `Action` | Return `Task`; accept `Func<Task>` | [async void](language/async-and-iterators.md#async-void-and-fire-and-forget) |
| `Task.Run(async () => ...)` as fire-and-forget in a request or host path; the exception is never observed | Await it, or hand work to a `Channel<T>` consumed by a hosted service | [channels](runtime/async-threading-time.md#channels) |
| Token accepted but not forwarded (CA2016) or ignored inside loops | Pass it to every awaited call; `ThrowIfCancellationRequested()` in loops | [cancellation](language/async-and-iterators.md#cancellation) |
| `await` inside `lock` (does not compile) or blocking calls inside async code | `SemaphoreSlim.WaitAsync`; hold locks only over synchronous code | [locks](runtime/async-threading-time.md#locks-and-atomics) |
| `Task.WhenAll` over thousands of unthrottled tasks; reading only the first exception | `Parallel.ForEachAsync` or a bounded channel; inspect each `task.Exception` | [combining tasks](language/async-and-iterators.md#combining-tasks) |
| A `ValueTask` awaited twice or stored | Await once; call `.AsTask()` to keep it | [ValueTask](language/async-and-iterators.md#valuetask) |
| `new TaskCompletionSource<T>()` without options | `TaskCreationOptions.RunContinuationsAsynchronously` | [TaskCompletionSource](runtime/async-threading-time.md#taskcompletionsource) |
| `Thread.Sleep` in async code | `await Task.Delay(delay, timeProvider, cancellationToken)` | [async smells](runtime/async-threading-time.md#pitfalls) |
| Library awaits without `ConfigureAwait(false)` (or an app adds it everywhere out of habit) | Libraries: `ConfigureAwait(false)` on every await; ASP.NET Core app code needs none | [ConfigureAwait](language/async-and-iterators.md#configureawait) |

## Nullability

| Mistake | Fix | Detail |
|---|---|---|
| `!` used to silence a warning | Add the check or an attribute; keep `!` only with a reason comment | [null-forgiving](language/nullability.md#the-null-forgiving-operator) |
| A non-nullable property is `null` at run time after JSON, EF or reflection populated it | Validate at the trust boundary; `required`; `RespectNullableAnnotations` | [json nullability](runtime/json-serialization.md#required-members-and-nullability) |
| A helper `IsValid(x)` that does not teach the compiler | `[NotNullWhen(true)]` and friends | [attributes](language/nullability.md#nullable-attributes) |
| `string?[]` read as `string[]?`; `List<string>?` read as `List<string?>` | Read the `?` position; it annotates the element or the container | [annotations](language/nullability.md#annotations-and-null-state) |
| Generated or migrated files without `#nullable enable` (CS8669 in generated code) | Put an explicit directive in the generated source | [context](language/nullability.md#nullable-context) |
| `= null!` on properties that DI or the caller always sets | Constructor injection, or `required` | [required members](language/nullability.md#required-members-and-initialization) |

## Collections and LINQ

| Mistake | Fix | Detail |
|---|---|---|
| An `IEnumerable<T>` enumerated several times (CA1851) | Materialize once, or accept `IReadOnlyCollection<T>` | [deferred execution](runtime/collections-and-linq.md#deferred-execution-pitfalls) |
| `Count() > 0`, `Any()` on a list or array (CA1827, CA1829, CA1860) | Use `Count` or `Length`; `Any()` only for lazy sources | [LINQ](runtime/collections-and-linq.md#performance-tips) |
| `ToDictionary` with duplicate keys; `Single` where `First` is meant | `ToLookup` or `GroupBy`; pick the operator by the zero or many case | [deferred execution](runtime/collections-and-linq.md#deferred-execution-pitfalls) |
| Mutating a collection inside `foreach` (`InvalidOperationException`) | Iterate a copy, `RemoveAll`, or build a new collection | [iteration](language/statements-and-exceptions.md#iteration-statements) |
| `List<T>.Contains` inside a loop (quadratic) | `HashSet<T>`, `FrozenSet<T>` for read-mostly data | [frozen collections](runtime/collections-and-linq.md#frozen-collections) |
| `List<T>` in a public API (CA1002) or a settable collection property (CA2227) | Return `IReadOnlyList<T>`; get-only collection property | [choosing a collection](runtime/collections-and-linq.md#choosing-a-collection) |
| A lazy `IEnumerable<T>` returned from a method that disposes its context or stream | Materialize before the `using` ends | [deferred execution](runtime/collections-and-linq.md#deferred-execution-pitfalls) |
| Mutating the result of `[..]` assigned to an interface type | Declare `List<T>` when you will mutate | [collection expressions](language/collections-tuples-ranges.md#collection-expressions) |

## Strings and culture

| Mistake | Fix | Detail |
|---|---|---|
| `Compare`, `StartsWith(string)`, `IndexOf(string)` with the current culture (CA1307, CA1310) | Pass `StringComparison.Ordinal` or `OrdinalIgnoreCase` for identifiers and protocol text | [comparison](runtime/text-strings-regex-globalization.md#string-comparison) |
| `ToLower()` or `ToUpper()` to compare (CA1308, CA1862, CA1311) | `string.Equals(a, b, StringComparison.OrdinalIgnoreCase)` | [culture APIs](runtime/text-strings-regex-globalization.md#culture-sensitive-apis-to-avoid-by-default) |
| `int.Parse`, `ToString()` or `$"{value}"` for data or protocols (CA1305) | `CultureInfo.InvariantCulture` | [parsing and formatting](runtime/numerics-dates.md#parsing-and-formatting-with-culture) |
| `+=` on a string in a loop | `StringBuilder` or `string.Join` | [StringBuilder](runtime/text-strings-regex-globalization.md#stringbuilder) |
| `$"{(ok ? a : b)}"` without parentheses; JSON inside a single-`$` raw literal | Parenthesize; use `$$"""` or serialize | [literal pitfalls](language/strings-and-literals.md#pitfalls) |
| `Uri.EscapeUriString` (SYSLIB0013) or URLs built by concatenation | `Uri.EscapeDataString`, `UriBuilder` | [Uri pitfalls](runtime/networking-http.md#uri-pitfalls) |
| `new Regex(...)` per call, or user-supplied patterns without a timeout | `[GeneratedRegex]`; match timeout or non-backtracking mode | [Regex](runtime/text-strings-regex-globalization.md#regex) |
| A user-supplied pattern run on the backtracking engine with only a timeout | Avoid untrusted patterns (`Regex.Escape`); when unavoidable, cap the length and construct with `NonBacktracking` first; fall back to backtracking plus timeout only on `NotSupportedException` | [regex safety](runtime/text-strings-regex-globalization.md#safety-and-performance) |

## Dates and time

| Mistake | Fix | Detail |
|---|---|---|
| `DateTime.Now` for stored or compared instants | `DateTimeOffset.UtcNow`, or `TimeProvider.GetUtcNow()` | [date types](runtime/numerics-dates.md#datetime-datetimeoffset-dateonly-timeonly) |
| `DateTime` with `Kind.Unspecified` crossing a boundary | `DateTimeOffset`; store UTC, convert at the edge | [date types](runtime/numerics-dates.md#datetime-datetimeoffset-dateonly-timeonly) |
| A birthday or due date stored as midnight `DateTime` | `DateOnly`; `TimeOnly` for clock times | [date types](runtime/numerics-dates.md#datetime-datetimeoffset-dateonly-timeonly) |
| `TimeSpan.Seconds` where `TotalSeconds` is meant | Use the `Total*` members for durations | [TimeSpan](runtime/numerics-dates.md#timespan-and-clocks) |
| Clock reads inside testable logic | Inject `TimeProvider`; use a fake in tests | [TimeProvider](runtime/async-threading-time.md#timeprovider) |
| Ignoring daylight-saving gaps and overlaps when converting local times | `TimeZoneInfo.IsInvalidTime`, `IsAmbiguousTime`; schedule in UTC | [time zones](runtime/numerics-dates.md#time-zones) |

## Disposal and resources

| Mistake | Fix | Detail |
|---|---|---|
| `IDisposable` or `IAsyncDisposable` created without `using` or `await using` (CA2000, CA2213) | `using` declarations | [resource management](style/code-quality.md#resource-management) |
| Disposing a service resolved from DI, or leaking a transient resolved from the root | Dispose only what you create; resolve inside a scope | [DI pitfalls](runtime/hosting-di-configuration.md#di-pitfalls) |
| A `CancellationTokenSource` with `CancelAfter`, or a timer, never disposed | `using CancellationTokenSource cts = new();` | [CTS](runtime/async-threading-time.md#cancellationtokensource) |
| Finalizer or full dispose pattern on a type with no unmanaged resource (CA1063, CA1816) | Sealed class with a simple `Dispose`; `SafeHandle` for native handles | [finalizers](language/types-and-records.md#finalizers) |
| A wrapper closes a stream the caller still needs | `leaveOpen: true` on readers, writers and compression streams | [streams](runtime/io-files-compression.md#stream-best-practices) |
| Long-lived events or static handlers keep objects alive | Unsubscribe in `Dispose`; return an `IDisposable` subscription | [events](language/members-and-properties.md#events) |

## Exceptions

| Mistake | Fix | Detail |
|---|---|---|
| `throw ex;` (CA2200) | `throw;` keeps the stack trace | [rethrowing](language/statements-and-exceptions.md#rethrowing-and-wrapping) |
| `catch (Exception)` that swallows (CA1031) | Catch specific types; filter with `when`; log once where handled | [filters](language/statements-and-exceptions.md#exception-filters) |
| Exceptions as control flow (`int.Parse` in `try`) | `TryParse`, `TryGetValue`, result types | [choosing exception types](language/statements-and-exceptions.md#choosing-exception-types) |
| Throwing `Exception` or `SystemException` (CA2201); wrong parameter name (CA2208) | A specific type; `ArgumentNullException.ThrowIfNull(arg)` | [guard clauses](language/nullability.md#guard-clauses) |
| A `finally` block that can throw, replacing the in-flight exception | Keep cleanup code non-throwing | [pitfalls](language/statements-and-exceptions.md#pitfalls) |
| Argument validation inside `async` or iterator methods fires late | Validate in a non-async wrapper that calls a private async method | [async pitfalls](language/async-and-iterators.md#pitfalls) |
| `Assert.Skip` in an xUnit v3 fixture's `InitializeAsync` (reported as a fixture failure, every test fails) | Record the reason in the fixture; skip from a member the test calls | [Testcontainers recipe](testing-recipes.md#e-testcontainers-for-a-real-database) |

## DI and hosting

| Mistake | Fix | Detail |
|---|---|---|
| Captive dependency: a singleton holds a scoped service | `IServiceScopeFactory`; scope validation catches it (on in Development for `HostBuilder` from ASP.NET Core 9) | [DI pitfalls](runtime/hosting-di-configuration.md#di-pitfalls) |
| `BuildServiceProvider()` while configuring services (ASP0000) | `Func<IServiceProvider, T>` overloads or `IConfigureOptions<T>` | [dependency injection](runtime/hosting-di-configuration.md#dependency-injection) |
| A scoped service injected into a `BackgroundService` | Create a scope per unit of work | [hosted services](runtime/hosting-di-configuration.md#hosted-services) |
| `IServiceProvider` injected as a service locator | Constructor injection | [DI pitfalls](runtime/hosting-di-configuration.md#di-pitfalls) |
| An unhandled exception in `ExecuteAsync` stops the host; from .NET 11 `RunAsync` and `StopAsync` throw when it fails | Catch, log and retry inside the loop | [hosted services](runtime/hosting-di-configuration.md#hosted-services) |
| `IOptions<T>` for values that must reload; no `ValidateOnStart()` | `IOptionsMonitor<T>` or `IOptionsSnapshot<T>`; validate at startup | [options](runtime/hosting-di-configuration.md#options-validation) |
| `required` or `init` members on an options class bound by the configuration generator (CS9035 in generated code, or the value silently unbound) | `{ get; set; }` properties on options classes | [binding generator](runtime/hosting-di-configuration.md#binding-and-source-generation) |
| A `Startup` class or `WebHost.CreateDefaultBuilder` in a new app (ASPDEPR004, ASPDEPR008) | `WebApplication.CreateBuilder` | [deprecations](deprecations.md#aspnet-core) |

## HttpClient and networking

| Mistake | Fix | Detail |
|---|---|---|
| Assuming the resilience handler's 30 s / 10 s timeouts bound a slow body download | They end at the headers; bound the body with `HttpClient.Timeout` (buffered) or a token with `CancelAfter` (streamed) | [resilience](runtime/networking-http.md#http-resilience) |
| Expecting `MaxDelay` to cap a server's `Retry-After` (a 120 s header waits until the total timeout fails the call) | Clamp it in your own `options.Retry.DelayGenerator` below the total budget | [resilience](runtime/networking-http.md#http-resilience) |
| `new HttpClient()` per request (socket exhaustion) | `IHttpClientFactory` typed client, or one shared instance with `PooledConnectionLifetime` | [lifetime](runtime/networking-http.md#httpclient-lifetime) |
| Relying on the default timeout and no token | Pass the token; set `Timeout`; add a resilience handler | [timeouts](runtime/networking-http.md#timeouts-and-cancellation) |
| Buffering large bodies; unchecked status codes | `HttpCompletionOption.ResponseHeadersRead`; `EnsureSuccessStatusCode`; dispose the response | [sending requests](runtime/networking-http.md#sending-requests-correctly) |
| Certificate validation turned off with a callback returning `true` (CA5359) | Trust a private CA through `X509ChainPolicy` | [certificates](runtime/security-cryptography.md#x509-certificates-and-pem) |
| `DefaultRequestHeaders` mutated per request on a shared client | Set headers on each `HttpRequestMessage` | [sending requests](runtime/networking-http.md#sending-requests-correctly) |
| `WebClient`, `HttpWebRequest`, `ServicePointManager` (SYSLIB0014) | `HttpClient` | [deprecations](deprecations.md#networking) |
| Hand-written retry loops without backoff or idempotency checks | `AddStandardResilienceHandler()` | [resilience](runtime/networking-http.md#http-resilience) |

## JSON

| Mistake | Fix | Detail |
|---|---|---|
| A new `JsonSerializerOptions` per call (CA1869) | Cache one instance or a source-generated context | [options](runtime/json-serialization.md#basics-and-options) |
| Reflection-based serialization in a trimmed or AOT app | `JsonSerializerContext` with every type registered | [source generation](runtime/json-serialization.md#source-generation) |
| Missing properties silently become defaults | `required`, `[JsonRequired]`, `RespectNullableAnnotations` | [required members](runtime/json-serialization.md#required-members-and-nullability) |
| `Deserialize<object>` or open polymorphism on untrusted input | Concrete DTOs; `[JsonDerivedType]` allow-list | [polymorphism](runtime/json-serialization.md#polymorphism) |
| Reading a `JsonDocument` element after the document is disposed | `Clone()` the element or copy values out | [JsonNode and JsonDocument](runtime/json-serialization.md#jsonnode-jsondocument-utf8jsonreader-and-utf8jsonwriter) |
| Mixing Newtonsoft and System.Text.Json attributes in one model; `TypeNameHandling` other than `None` (CA2326) | One serializer per model; never type names from untrusted data | [strict mode](runtime/json-serialization.md#strict-mode-and-untrusted-input) |

## ASP.NET Core

| Mistake | Fix | Detail |
|---|---|---|
| Middleware in the wrong order (auth before routing, CORS after auth) | Follow the documented order | [middleware order](aspnetcore/hosting-middleware-routing.md#middleware-order) |
| EF entities returned from endpoints or actions | Map to DTOs | [minimal API pitfalls](aspnetcore/minimal-apis.md#pitfalls) |
| A handler returning plain `Task` sends an empty 200 | Return `TypedResults` | [results](aspnetcore/minimal-apis.md#results-and-typedresults) |
| `TypedResults.Problem(statusCode: 501)` expected to document a 501 response | `.ProducesProblem(501)`; `ProblemHttpResult` adds no response metadata | [results](aspnetcore/minimal-apis.md#results-and-typedresults) |
| `HttpContext` captured by background work | Copy the needed values | [HttpContext rules](aspnetcore/hosting-middleware-routing.md#httpcontext-rules) |
| Reading `Request.Body` twice, or synchronous request I/O | `EnableBuffering()`; async reads | [avoid synchronous IO](aspnetcore/performance-caching-rate-limiting.md#avoid-synchronous-io) |
| Exception text in 5xx `ProblemDetails` | Trace id in the response, detail in logs | [problem details](aspnetcore/errors-problem-details-health.md#problem-details) |
| Trusting `X-Forwarded-*` from anyone | Set `KnownProxies` or `KnownIPNetworks` (ASPDEPR005 flags `KnownNetworks`) | [forwarded headers](aspnetcore/hosting-middleware-routing.md#forwarded-headers-behind-proxies) |
| `[ApiController]` action with two complex parameters | One request DTO | [controller pitfalls](aspnetcore/controllers-web-api.md#pitfalls) |
| `AllowAnyOrigin()` combined with credentials | Explicit origins | [CORS](aspnetcore/security-auth.md#cors) |

## Performance

| Mistake | Fix | Detail |
|---|---|---|
| LINQ chains and `ToList()` in hot loops | `foreach`, spans, one materialization | [avoiding allocations](runtime/memory-spans-performance.md#avoiding-allocations) |
| Capturing lambdas on hot paths | `static` lambdas | [closures](language/expressions-and-lambdas.md#static-lambdas-and-closures) |
| Interpolated log messages (CA2254, CA1848) | `[LoggerMessage]` source generator | [LoggerMessage](runtime/logging-diagnostics-telemetry.md#loggermessage-source-generator) |
| `stackalloc` in a loop (CA2014) or with unbounded size | `ArrayPool<T>`; cap the size | [stackalloc](runtime/memory-spans-performance.md#stackalloc-and-arraypool) |
| Constant arrays created per call (CA1861); `Substring` where a span works | `static readonly` array; `AsSpan` | [span rules](runtime/memory-spans-performance.md#span-and-memory-rules) |
| Optimizing from intuition | Measure with BenchmarkDotNet first | [benchmarks](runtime/memory-spans-performance.md#benchmarkdotnet-basics) |
| N+1 queries and tracking read-only data | `Include`, projection, `AsNoTracking` | [EF Core performance](efcore/performance-and-testing.md) |

## AOT and trimming

| Mistake | Fix | Detail |
|---|---|---|
| `Activator.CreateInstance(Type)`, `Type.GetType(string)`, assembly scanning | Explicit registration or a source generator | [replacement table](aot/aot-friendly-patterns.md#replacement-table) |
| `Enum.GetValues(typeof(T))` | `Enum.GetValues<T>()` | [enums and generics](aot/aot-friendly-patterns.md#enums-and-generics) |
| Silencing IL warnings with `UnconditionalSuppressMessage` and no proof | Annotate the source of the type or restructure | [suppression](aot/trimming-annotations-and-warnings.md#unconditionalsuppressmessage) |
| `Assembly.Location` in a single-file app (IL3000) | `AppContext.BaseDirectory` | [warning codes](aot/trimming-annotations-and-warnings.md#warning-families-and-common-codes) |
| `CreateBuilder` in an AOT web app | `CreateSlimBuilder`; check the compatibility table | [slim builder](aot/aspnetcore-and-hosting-aot.md#createslimbuilder-versus-createbuilder) |

## Security

| Mistake | Fix | Detail |
|---|---|---|
| SQL built by concatenation or plain interpolation | Parameters; interpolated `FromSql` for EF | [parameterized queries](style/security.md#parameterized-queries) |
| `Random` or `Guid.NewGuid()` for tokens and secrets | `RandomNumberGenerator` | [random numbers](runtime/security-cryptography.md#random-numbers) |
| Fast hashes (MD5, SHA-1, plain SHA-256) for passwords | `Rfc2898DeriveBytes.Pbkdf2` or the Identity hasher | [password hashing](runtime/security-cryptography.md#password-hashing) |
| Secrets in source, config files, logs or URLs | User secrets in development; a key vault in production | [secrets](runtime/security-cryptography.md#secrets-handling) |
| `BinaryFormatter`, `NetDataContractSerializer` or open type names on untrusted data | `System.Text.Json` with concrete DTOs | [deprecations](deprecations.md#serialization-and-remoting) |
| `Redirect(returnUrl)` with user input | `LocalRedirect`, `Url.IsLocalUrl` | [security-auth](aspnetcore/security-auth.md#pipeline-basics) |
| `Path.Combine(root, userInput)` (an absolute second argument wins) | `Path.GetFullPath`, then verify the prefix | [paths](runtime/io-files-compression.md#paths) |
| A `LinkTarget` check treated as proof a path stays under the root | It misses hard links and check-then-open swaps; confine by OS means when others can write the tree | [paths](runtime/io-files-compression.md#paths) |
| Token validation relaxed (CA5404) or a policy that passes on a missing claim | Validate issuer, audience, lifetime, signature | [JWT bearer](aspnetcore/security-auth.md#jwt-bearer) |
| `RequireClaim("scp", "orders.write")` against Entra's space-separated `scp` claim (never matches a multi-scope token) | `RequireAssertion` that splits the claim value (`scope` too) | [authorization policies](aspnetcore/security-auth.md#authorization-policies) |
| XML with DTD processing enabled (CA3075) | Prohibit DTDs; never resolve external entities | [OWASP review](security-owasp.md) |

## Language gotchas

| Mistake | Fix | Detail |
|---|---|---|
| Closure over a `for` loop variable (one shared variable) | Copy to a local inside the body; `foreach` variables are per iteration | [closures](language/expressions-and-lambdas.md#static-lambdas-and-closures) |
| Mutating a struct copy (list indexer, `foreach` variable, `readonly` field) | Immutable structs, or index and write back | [structs](language/memory-ref-and-unsafe.md#value-and-reference-semantics) |
| Expecting record `==` to compare collection members | Compare contents explicitly or use immutable collections | [records](language/types-and-records.md#records) |
| `==` on `object` is reference equality; `Equals` without `GetHashCode` | Compare typed values; override both or neither | [equality](language/operators-and-conversions.md#equality) |
| Calling a default interface member on the class type | Call through the interface; do not rely on inheritance | [interfaces](language/types-and-records.md#interfaces) |
| `params object[]` swallowing an `object[]` argument; a new span overload changing binding | Cast to `object`; steer with `OverloadResolutionPriority` | [params](language/members-and-properties.md#params-collections) |
| A member or local named `field` inside a property accessor (C# 14) | Rename, or write `@field` or `this.field` | [field keyword](language/members-and-properties.md#the-field-keyword) |
| Collection expressions: the target type decides what is built | Spell the target type; know the eager and stack-allocated cases | [collection expressions](language/collections-tuples-ranges.md#collection-expressions) |
| Span overloads win more often in C# 14 (ambiguities, covariant arrays) | `.AsSpan()` or a cast; see the breaking-change entry | [deprecations](deprecations.md#c-language-breaking-changes-that-change-generated-code) |
| `with(...)` in a collection expression at `LangVersion` 15 means constructor arguments | `@with(...)` to call a method named `with` | [versions](language/versions.md) |

### Closure and struct examples

```csharp
List<Action> actions = [];
for (int i = 0; i < 3; i++)
{
    int copy = i;                    // without this, every action prints 3
    actions.Add(() => Console.WriteLine(copy));
}

List<Counter> counters = [new Counter()];
counters[0].Increment();             // mutates a temporary copy; Value stays 0

public struct Counter
{
    public int Value;

    public void Increment()
    {
        Value++;
    }
}
```

### Equality and params examples

```csharp
object a = 1;
object b = 1;
bool same = a == b;                  // false: two different boxes
bool equal = a.Equals(b);            // true

Order first = new(1, ["a"]);
Order second = new(1, ["a"]);
bool recordsEqual = first == second; // false: List<string> compares by reference

static void Log(string template, params object[] args)
{
}

object[] values = ["a", "b"];
Log("x", values);                    // values IS the args array
Log("x", (object)values);            // one argument: the array

public sealed record Order(int Id, List<string> Tags);
```

### Default interface member, field keyword and collection expressions

```csharp
English english = new();
IGreeter greeter = english;
string text = greeter.Greet();       // english.Greet() does not compile

IEnumerable<int> eager = [.. Expensive()];   // runs Expensive() immediately, not lazily
Span<int> items = [1, 2, 3];                 // may live on the stack; never return or store it

static IEnumerable<int> Expensive()
{
    yield return 1;
}

public interface IGreeter
{
    string Greet() => "hi";
}

public sealed class English : IGreeter
{
}

public sealed class User
{
    private string field = "";       // a member named 'field': a bare 'field' in an accessor binds to the backing field (CS9258)

    public string Name
    {
        get => this.field;           // this.field (or @field) keeps the member
        set => this.field = value;
    }
}
```

## Sources

- [C# compiler breaking changes since C# 13](https://learn.microsoft.com/en-us/dotnet/csharp/whats-new/breaking-changes/compiler%20breaking%20changes%20-%20dotnet%2010)
- [C# compiler breaking changes since C# 14](https://learn.microsoft.com/en-us/dotnet/csharp/whats-new/breaking-changes/compiler%20breaking%20changes%20-%20dotnet%2011)
- [Breaking change: C# 14 overload resolution with span parameters](https://learn.microsoft.com/en-us/dotnet/core/compatibility/core-libraries/10.0/csharp-overload-resolution)
- [Breaking changes in ASP.NET Core 9](https://learn.microsoft.com/en-us/aspnet/core/breaking-changes/9/overview)
- [Breaking changes in .NET 11](https://learn.microsoft.com/en-us/dotnet/core/compatibility/11)
- [Nullable reference type warnings](https://learn.microsoft.com/en-us/dotnet/csharp/language-reference/compiler-messages/nullable-warnings)
- [Code quality rules](https://learn.microsoft.com/en-us/dotnet/fundamentals/code-analysis/quality-rules/)
- [ASP.NET Core diagnostic code analysis](https://learn.microsoft.com/en-us/aspnet/core/diagnostics/code-analysis)
- [Obsolete features in .NET 5+ (SYSLIB obsoletions)](https://learn.microsoft.com/en-us/dotnet/fundamentals/syslib-diagnostics/obsoletions-overview)
- [HttpClient guidelines](https://learn.microsoft.com/en-us/dotnet/fundamentals/networking/http/httpclient-guidelines)

Verified against .NET SDK 11.0.100 documentation (C# 15, .NET 11) on 2026-12-02.
