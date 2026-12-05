# C# and .NET Code Review Checklist

A grouped checklist for reviewing C#, .NET and ASP.NET Core changes, plus the format for reporting findings.
Applies to: C# 1–15, .NET 8–11, ASP.NET Core 8–11

## Contents

- [How to use this checklist](#how-to-use-this-checklist)
- [How to report findings](#how-to-report-findings)
- [Scope and version gating](#scope-and-version-gating)
- [Correctness](#correctness)
- [API design](#api-design)
- [Nullability](#nullability)
- [Async and cancellation](#async-and-cancellation)
- [Disposal](#disposal)
- [Exceptions](#exceptions)
- [Concurrency](#concurrency)
- [Performance and allocation](#performance-and-allocation)
- [Data access](#data-access)
- [Logging](#logging)
- [Security](#security)
- [Testing](#testing)
- [AOT and trim readiness](#aot-and-trim-readiness)
- [Style](#style)
- [Documentation](#documentation)
- [Sources](#sources)

## How to use this checklist

1. Read the diff once for intent, then walk the sections that match what changed. Do not tick every box on every
   change: a pure refactor needs Correctness, Style and Testing; a new endpoint needs API design, Security, Logging.
2. Establish the effective language version and target framework first ([Scope and version gating](#scope-and-version-gating)).
3. The project's `.editorconfig`, analyzers and existing patterns outrank the style defaults in this skill.
4. Prefer evidence over taste: cite the line, state the failure mode, propose the fix. Known bug patterns with their
   fixes are in [pitfalls.md](pitfalls.md); obsolete APIs in [deprecations.md](deprecations.md).
5. This skill never runs `dotnet build`, `dotnet test` or `dotnet publish`. Where a finding needs a compile or a test
   run to confirm, say so and give the command for the user (or the `msbuild` skill's gated runner, if installed).

## How to report findings

Severity:

| Severity | Meaning | Merge gate |
|---|---|---|
| `bug` | Wrong result, crash, data loss, deadlock, security hole, or a build break on a supported target | Fix before merge |
| `risk` | Works today but fails under load, concurrency, cancellation, bad input, a later upgrade, or on another target | Fix, or justify in the review thread |
| `nit` | Naming, formatting, minor readability, optional simplification the analyzers do not enforce | Optional; batch them in one comment |

Format, one finding per entry, most severe first:

```text
<path>:<line> [bug|risk|nit] <what is wrong, in one sentence>
  Why: <failure mode or rule, with a link to the detail file>
  Fix: <concrete change; a 1-5 line snippet when it helps>
```

Example:

```text
src/Orders/OrderService.cs:57 [bug] `.Result` blocks a thread-pool thread and can deadlock under a synchronization context.
  Why: sync-over-async, see language/async-and-iterators.md#sync-over-async.
  Fix: make the caller async: `Order? order = await _repository.FindAsync(id, cancellationToken);`
```

Rules for the reviewer:

- Cite `file:line` for every finding; quote the smallest snippet that shows the problem.
- Suggest only features at or below the project's effective C# version and APIs present on every target framework.
- Do not flag what the project's configuration permits (an `.editorconfig` that disables a rule, a documented
  exception). Do not restate analyzer output the build already reports unless it is suppressed without a reason.
- Separate verified facts from suspicion: "this throws on `null` input" (read the code) versus "this might be slow"
  (needs a benchmark). Mark the second kind `risk`, never `bug`.
- End with a summary: counts per severity, what was not reviewed (generated code, unchanged callers, tests not run),
  and any command the user should run to confirm.
- Keep nits to a handful; if there are many, point to the formatter or analyzer that would fix them in bulk.

## Scope and version gating

- [ ] Every language feature is at or below the effective `LangVersion`, and every API exists on the lowest target
  framework (or sits behind `#if`) — [language/versions.md](language/versions.md), [runtime/versions.md](runtime/versions.md#multi-targeting)
- [ ] C# 15 or `net11.0` features appear only where the project already targets them; `LangVersion` was not raised to
  make code compile — [language/versions.md](language/versions.md)
- [ ] No obsolete or removed API was added (`BinaryFormatter`, `WebClient`, `Thread.Abort`, `Startup` hosting for new
  apps, `WebHostBuilder`) — [deprecations.md](deprecations.md)
- [ ] New package references use central versions, are needed (not already in the shared framework on `net11.0`) and
  have no known advisory — [runtime/sdk-tooling-testing.md](runtime/sdk-tooling-testing.md#nuget-audit-and-package-hygiene)

## Correctness

- [ ] Boundaries handled: empty, single, `null`, maximum, off-by-one on indices and ranges — [language/collections-tuples-ranges.md](language/collections-tuples-ranges.md)
- [ ] LINQ is enumerated once; deferred queries are not re-run, captured loop variables are intended, and the source is
  not mutated while enumerated — [runtime/collections-and-linq.md](runtime/collections-and-linq.md#deferred-execution-pitfalls)
- [ ] `switch` over enums and unions is exhaustive; the discard arm throws instead of silently continuing — [language/pattern-matching.md](language/pattern-matching.md)
- [ ] Equality and hashing agree (`Equals` and `GetHashCode` together; value equality on records is intended; `==` on
  reference types is not accidental) — [language/operators-and-conversions.md](language/operators-and-conversions.md)
- [ ] Structs are not mutated through copies (`readonly struct`, no mutable struct in a `readonly` field) — [language/types-and-records.md](language/types-and-records.md#structs)
- [ ] Strings: explicit `StringComparison` for identifiers and keys (`Ordinal`), culture only for display; no
  `ToLower()` comparisons — [runtime/text-strings-regex-globalization.md](runtime/text-strings-regex-globalization.md)
- [ ] Numbers: `decimal` for money, overflow considered (`checked` where it matters), no float equality — [runtime/numerics-dates.md](runtime/numerics-dates.md), [language/statements-and-exceptions.md](language/statements-and-exceptions.md#checked-and-unchecked)
- [ ] Time: UTC and `DateTimeOffset` in storage and logic, `TimeProvider` injected instead of `DateTime.Now` or
  `DateTime.UtcNow` — [runtime/numerics-dates.md](runtime/numerics-dates.md), [runtime/async-threading-time.md](runtime/async-threading-time.md#timeprovider)
- [ ] Culture-sensitive parse and format calls pass `CultureInfo.InvariantCulture` when the data is not for display
- [ ] Configuration and options are validated at startup (`ValidateOnStart`), not at first use — [runtime/hosting-di-configuration.md](runtime/hosting-di-configuration.md#options-validation)
- [ ] Options classes bound by the configuration generator use `{ get; set; }`, not `required` or `init` — [runtime/hosting-di-configuration.md](runtime/hosting-di-configuration.md#binding-and-source-generation)
- [ ] Behavior matches the issue or spec, including the failure paths, not only the happy path

## API design

- [ ] The public surface is the minimum needed; types are `sealed` unless designed for inheritance — [language/types-and-records.md](language/types-and-records.md#access-modifiers-sealed-and-abstract)
- [ ] Parameters take the least specific type that works (`IEnumerable<T>`, `IReadOnlyCollection<T>`,
  `ReadOnlySpan<T>`); returns are concrete or read-only interfaces, never `null` collections — [runtime/collections-and-linq.md](runtime/collections-and-linq.md#choosing-a-collection)
- [ ] Async methods end in `Async`, take `CancellationToken cancellationToken = default` last — [language/async-and-iterators.md](language/async-and-iterators.md#signature-rules), [style/naming.md](style/naming.md)
- [ ] Boolean flag parameters, long parameter lists and optional parameters on public APIs were replaced by options
  records or overloads (optional parameters are baked into callers) — [language/members-and-properties.md](language/members-and-properties.md)
- [ ] DTOs are separate from persistence entities; request models use `required` and `init`, so binding cannot
  over-post into entities — [style/code-quality.md](style/code-quality.md#dtos-and-records)
- [ ] Public API changes are source and binary compatible, or marked `[Obsolete]` with a diagnostic id and a
  migration message first — [language/attributes-and-compiler-features.md](language/attributes-and-compiler-features.md)
- [ ] Dependencies arrive by constructor injection; no service locator, no static state, no `BuildServiceProvider()`
  during registration — [runtime/hosting-di-configuration.md](runtime/hosting-di-configuration.md#di-pitfalls)
- [ ] HTTP endpoints: correct verbs and status codes, `ProblemDetails` for errors, versioning and idempotency
  considered — [aspnetcore/errors-problem-details-health.md](aspnetcore/errors-problem-details-health.md#problem-details), [aspnetcore/controllers-web-api.md](aspnetcore/controllers-web-api.md#api-versioning)
- [ ] The type and abstraction choices match these defaults or the project's own — [decision-guides.md](decision-guides.md)

## Nullability

- [ ] The project has `Nullable` enabled and the change adds no warnings; each `!` carries a reason — [language/nullability.md](language/nullability.md#the-null-forgiving-operator)
- [ ] Try-pattern and out parameters carry `[NotNullWhen]` or `[MaybeNullWhen]`; generics use `T?` deliberately — [language/nullability.md](language/nullability.md#nullable-attributes), [language/nullability.md](language/nullability.md#generics-and-t)
- [ ] Public entry points guard first with `ArgumentNullException.ThrowIfNull` and friends — [language/nullability.md](language/nullability.md#guard-clauses), [style/code-quality.md](style/code-quality.md#guard-clauses)
- [ ] Null checks use `is null` and `is not null`, not `==` (user-defined operators can lie) — [style/language-preferences.md](style/language-preferences.md)
- [ ] Deserialized types mark mandatory members `required`; JSON null into a non-nullable property is handled —
  [runtime/json-serialization.md](runtime/json-serialization.md#required-members-and-nullability)
- [ ] `default!`, `null!` and `#nullable disable` are not used to silence a real design problem

## Async and cancellation

- [ ] No `.Result`, `.Wait()` or `GetAwaiter().GetResult()` on a task that may be incomplete — [language/async-and-iterators.md](language/async-and-iterators.md#sync-over-async)
- [ ] No `async void` outside event handlers; fire-and-forget work is owned, awaited at shutdown or logged on failure —
  [language/async-and-iterators.md](language/async-and-iterators.md#async-void-and-fire-and-forget)
- [ ] The `CancellationToken` reaches every awaited call that accepts one; linked sources are disposed — [language/async-and-iterators.md](language/async-and-iterators.md#cancellation), [runtime/async-threading-time.md](runtime/async-threading-time.md#cancellationtokensource)
- [ ] Library code uses `ConfigureAwait(false)`; application and ASP.NET Core code does not need it — [language/async-and-iterators.md](language/async-and-iterators.md#configureawait)
- [ ] `ValueTask` is awaited once and has a measured reason; otherwise `Task` — [language/async-and-iterators.md](language/async-and-iterators.md#valuetask)
- [ ] Independent awaits run concurrently (`Task.WhenAll`), unbounded fan-out is capped (`Parallel.ForEachAsync`,
  `SemaphoreSlim`, channels) — [runtime/async-threading-time.md](runtime/async-threading-time.md#task-combinators)
- [ ] No `Task.Run` wrapper around I/O in a request path; no synchronous file, stream or `HttpClient` calls on request threads —
  [aspnetcore/performance-caching-rate-limiting.md](aspnetcore/performance-caching-rate-limiting.md#avoid-synchronous-io)
- [ ] `HttpContext` and request-scoped services are not captured by background work that outlives the request —
  [aspnetcore/hosting-middleware-routing.md](aspnetcore/hosting-middleware-routing.md#httpcontext-rules)
- [ ] Async iterators accept `[EnumeratorCancellation]` and honor it — [language/async-and-iterators.md](language/async-and-iterators.md#async-streams)
- [ ] Long operations have a timeout (`CancelAfter`, `WaitAsync`, request timeouts) and tests can drive it with
  `TimeProvider`
- [ ] Orchestrator code (Durable Task, Durable Functions) never uses `ConfigureAwait(false)` and takes time, ids and delays
  from the context; activities deduplicate on a key built in the orchestrator — [libs/durabletask/replay-safe-code.md](libs/durabletask/replay-safe-code.md#replay-and-determinism)

## Disposal

- [ ] `IDisposable` and `IAsyncDisposable` locals use `using` or `await using` — [language/statements-and-exceptions.md](language/statements-and-exceptions.md#using-statement-and-declaration), [style/code-quality.md](style/code-quality.md#resource-management)
- [ ] Ownership is clear: the creator disposes; injected and container-created services are never disposed by hand —
  [runtime/hosting-di-configuration.md](runtime/hosting-di-configuration.md#di-pitfalls)
- [ ] Types that own disposables implement the interface; types with async cleanup implement `IAsyncDisposable`;
  finalizers exist only for unmanaged handles — [language/types-and-records.md](language/types-and-records.md#finalizers)
- [ ] `HttpClient` is long-lived or factory-created, never created per call — [runtime/networking-http.md](runtime/networking-http.md#httpclient-lifetime)
- [ ] Event handlers, timers, `CancellationTokenSource` and `Activity` objects are unsubscribed or disposed
- [ ] No captive dependencies: singletons do not hold scoped services; scopes are created for background work — [runtime/hosting-di-configuration.md](runtime/hosting-di-configuration.md#di-pitfalls)
- [ ] `Dispose` and `DisposeAsync` do not throw; on `net11.0` the container now disposes every captured service and
  aggregates failures — [migration/dotnet-upgrades.md](migration/dotnet-upgrades.md)

## Exceptions

- [ ] Specific exception types are thrown and caught; no empty `catch`, no `catch (Exception)` that swallows — [language/statements-and-exceptions.md](language/statements-and-exceptions.md#choosing-exception-types)
- [ ] Rethrow with `throw;` (never `throw ex;`); wrapping keeps the inner exception; filters use `when` — [language/statements-and-exceptions.md](language/statements-and-exceptions.md#rethrowing-and-wrapping), [language/statements-and-exceptions.md](language/statements-and-exceptions.md#exception-filters)
- [ ] Expected failures use `TryXxx`, result types or unions, not exceptions on hot paths — [decision-guides.md](decision-guides.md#exceptions-or-result-types)
- [ ] `OperationCanceledException` is not logged as an error and not swallowed when cancellation was requested
- [ ] One place translates exceptions to HTTP responses (`IExceptionHandler`, `ProblemDetails`); no stack traces or
  internals in responses — [aspnetcore/errors-problem-details-health.md](aspnetcore/errors-problem-details-health.md#iexceptionhandler)
- [ ] Failures fail closed: an exception inside an authorization or validation step denies, never allows — [security-owasp.md](security-owasp.md#a102025-mishandling-of-exceptional-conditions)
- [ ] `finally` and disposal code cannot throw and mask the original exception
- [ ] `await Task.WhenAll(...)` failure handling accounts for several faulted tasks (only the first is thrown by `await`)

## Concurrency

- [ ] Shared mutable state is guarded: `lock` on a private object or `System.Threading.Lock` (`.NET 9`), `Interlocked`,
  or an immutable snapshot — [runtime/async-threading-time.md](runtime/async-threading-time.md#locks-and-atomics), [language/statements-and-exceptions.md](language/statements-and-exceptions.md#lock)
- [ ] No `lock` held across an `await`; use `SemaphoreSlim` or restructure — [runtime/async-threading-time.md](runtime/async-threading-time.md#locks-and-atomics)
- [ ] `ConcurrentDictionary.GetOrAdd` factories are side-effect free (they can run more than once) — [runtime/collections-and-linq.md](runtime/collections-and-linq.md#concurrent-collections)
- [ ] Singleton services are thread safe; `DbContext` and other per-unit-of-work objects are never shared across
  threads — [efcore/setup-and-lifetime.md](efcore/setup-and-lifetime.md)
- [ ] Producer and consumer hand-offs use `Channel<T>`; periodic work uses `PeriodicTimer` instead of overlapping
  `Timer` callbacks — [runtime/async-threading-time.md](runtime/async-threading-time.md#channels), [runtime/async-threading-time.md](runtime/async-threading-time.md#periodictimer)
- [ ] `AsyncLocal` and thread-static data are not relied on across pool hops without care — [runtime/async-threading-time.md](runtime/async-threading-time.md#asynclocal)
- [ ] Hosted services handle their own exceptions, honor the stopping token and create a scope per unit of work —
  [runtime/hosting-di-configuration.md](runtime/hosting-di-configuration.md#hosted-services)

## Performance and allocation

- [ ] Optimizations are justified by a measurement or a hot-path argument; otherwise the simpler code wins — [runtime/memory-spans-performance.md](runtime/memory-spans-performance.md#benchmarkdotnet-basics)
- [ ] Hot paths avoid needless allocation: `Span<T>`, pooling, `string.Create`, `StringBuilder`, no closures or boxing in
  loops — [runtime/memory-spans-performance.md](runtime/memory-spans-performance.md#avoiding-allocations), [runtime/memory-spans-performance.md](runtime/memory-spans-performance.md#span-and-memory-rules)
- [ ] `stackalloc` sizes are bounded and constant; rented arrays are returned — [runtime/memory-spans-performance.md](runtime/memory-spans-performance.md#stackalloc-and-arraypool)
- [ ] LINQ in hot paths is deliberate: one materialization, `Any()` instead of `Count() > 0`, no repeated enumeration —
  [runtime/collections-and-linq.md](runtime/collections-and-linq.md#performance-tips)
- [ ] The collection fits the access pattern (frozen for build-once lookups, capacity set when the size is known) —
  [runtime/collections-and-linq.md](runtime/collections-and-linq.md#choosing-a-collection)
- [ ] Regular expressions are source generated with a timeout where input is untrusted; searches use `SearchValues` —
  [runtime/text-strings-regex-globalization.md](runtime/text-strings-regex-globalization.md), [runtime/memory-spans-performance.md](runtime/memory-spans-performance.md#searchvalues)
- [ ] Large payloads stream (`IAsyncEnumerable<T>`, `PipeReader`, `Stream`) instead of buffering whole bodies —
  [aspnetcore/performance-caching-rate-limiting.md](aspnetcore/performance-caching-rate-limiting.md#streaming-responses)
- [ ] Expensive reads use a cache with stampede protection (`HybridCache`) and a bounded lifetime — [runtime/caching-resilience.md](runtime/caching-resilience.md#hybridcache)
- [ ] Response compression, output caching and request timeouts are considered for new endpoints — [aspnetcore/performance-caching-rate-limiting.md](aspnetcore/performance-caching-rate-limiting.md)

## Data access

- [ ] No N+1: related data is loaded with `Include`, projection or a single query; read-only queries use
  `AsNoTracking` — [efcore/querying-and-tracking.md](efcore/querying-and-tracking.md), [efcore/performance-and-testing.md](efcore/performance-and-testing.md)
- [ ] Queries are parameterized; raw SQL uses `FromSql` with interpolation or explicit parameters, never string
  concatenation — [style/security.md](style/security.md#parameterized-queries)
- [ ] `DbContext` lifetime and pooling match the host (scoped per request or a factory for background work) —
  [efcore/setup-and-lifetime.md](efcore/setup-and-lifetime.md)
- [ ] Migrations are reviewed as code, are reversible or have a rollout plan — [efcore/migrations-and-deployment.md](efcore/migrations-and-deployment.md)

## Logging

- [ ] Messages use structured templates with named placeholders, not interpolation or concatenation; hot and library
  paths use `[LoggerMessage]` — [runtime/logging-diagnostics-telemetry.md](runtime/logging-diagnostics-telemetry.md#loggermessage-source-generator)
- [ ] The exception goes in the exception parameter, not `ex.Message` in the template; each failure is logged once at
  the boundary, not at every layer
- [ ] Levels fit (`Information` for business events, `Warning` for recoverable, `Error` for failed operations);
  expected cancellation is not an error
- [ ] No secrets, tokens, credentials or personal data in messages, scopes or exception text; sensitive values are
  redacted — [runtime/logging-diagnostics-telemetry.md](runtime/logging-diagnostics-telemetry.md#redaction-and-compliance), [style/security.md](style/security.md#logging)
- [ ] Correlation flows: trace ids on `Activity`, scopes for request ids, metric tags have low cardinality —
  [runtime/logging-diagnostics-telemetry.md](runtime/logging-diagnostics-telemetry.md#tracing-with-activity), [runtime/logging-diagnostics-telemetry.md](runtime/logging-diagnostics-telemetry.md#metrics-with-meter)
- [ ] Event ids are stable and unique per message
- [ ] No log call split or squeezed into an object to stay under six arguments: SYSLIB1023 is not reported and the
  generator supports more — [diagnostics/platform-syslib-asp-il.md](diagnostics/platform-syslib-asp-il.md)

## Security

Full mapping to the OWASP Top 10: [security-owasp.md](security-owasp.md).

- [ ] Every endpoint is authenticated and authorized by default (fallback policy); object-level access is checked per
  resource, not only per role — [aspnetcore/security-auth.md](aspnetcore/security-auth.md#authorization-policies), [aspnetcore/security-auth.md](aspnetcore/security-auth.md#resource-based-authorization)
- [ ] Scope policies split the space-separated `scp` (and `scope`) claim value instead of `RequireClaim("scp", value)`; JWT bearer
  sets `Audience` or `ValidAudiences` — [aspnetcore/security-auth.md](aspnetcore/security-auth.md#authorization-policies), [aspnetcore/security-auth.md](aspnetcore/security-auth.md#jwt-bearer)
- [ ] Queries, commands and file paths built from input are parameterized, allow-listed or canonicalized — [style/security.md](style/security.md#parameterized-queries), [style/security.md](style/security.md#input-validation)
- [ ] Path confinement does not rely on a prefix or `LinkTarget` check alone where others can write the tree; untrusted
  regex patterns are avoided (`Regex.Escape`) or length-capped and tried with `NonBacktracking` before a timed fallback — [runtime/io-files-compression.md](runtime/io-files-compression.md#paths), [runtime/text-strings-regex-globalization.md](runtime/text-strings-regex-globalization.md#safety-and-performance)
- [ ] Secrets come from user secrets, environment or a vault, never from source or committed settings — [style/security.md](style/security.md#secrets), [runtime/hosting-di-configuration.md](runtime/hosting-di-configuration.md#secrets)
- [ ] Cryptography uses current algorithms and APIs: `RandomNumberGenerator`, AES-GCM, `Rfc2898DeriveBytes.Pbkdf2`,
  `CryptographicOperations.FixedTimeEquals`; no MD5, SHA-1 or custom schemes for security — [runtime/security-cryptography.md](runtime/security-cryptography.md)
- [ ] Cookies, CORS, antiforgery, HTTPS redirection and HSTS are configured deliberately — [aspnetcore/security-auth.md](aspnetcore/security-auth.md#cors), [aspnetcore/security-auth.md](aspnetcore/security-auth.md#antiforgery), [aspnetcore/security-auth.md](aspnetcore/security-auth.md#https-and-hsts)
- [ ] No untrusted deserialization into polymorphic or arbitrary types; no `BinaryFormatter` — [style/security.md](style/security.md#serialization-and-untrusted-data)
- [ ] Outbound requests built from user input are validated against an allow list (SSRF); redirects use local URLs only —
  [security-owasp.md](security-owasp.md#a012025-broken-access-control)
- [ ] Login, token and expensive endpoints are rate limited — [aspnetcore/performance-caching-rate-limiting.md](aspnetcore/performance-caching-rate-limiting.md#rate-limiting)
- [ ] New dependencies are from trusted sources and clear of advisories — [security-owasp.md](security-owasp.md#a032025-software-supply-chain-failures)

## Testing

- [ ] New behavior has a test; a bug fix has a test that failed before the fix — [style/testing.md](style/testing.md#what-to-cover)
- [ ] Tests are arranged, acted and asserted clearly, one behavior each, named `Method_Scenario_Expected` — [style/testing.md](style/testing.md#arrange-act-assert), [style/testing.md](style/testing.md#naming)
- [ ] Tests are deterministic: `TimeProvider` or `FakeTimeProvider`, no sleeps, no network, no ordering dependence —
  [style/testing.md](style/testing.md#determinism), [testing-recipes.md](testing-recipes.md#c-timeprovider-and-faketimeprovider)
- [ ] Test doubles sit at boundaries only; types the project does not own are wrapped or faked at the handler level —
  [style/testing.md](style/testing.md#test-doubles-with-nsubstitute)
- [ ] The pipeline has integration coverage (`WebApplicationFactory`) for routing, auth, serialization and error
  shapes — [aspnetcore/testing.md](aspnetcore/testing.md), [testing-recipes.md](testing-recipes.md#d-aspnet-core-integration-test)
- [ ] Async tests pass `TestContext.Current.CancellationToken` (xUnit v3) — [style/testing.md](style/testing.md#async-tests-and-cancellation)
- [ ] Slow or Docker-backed tests carry a trait so the default run stays fast — [testing-recipes.md](testing-recipes.md#e-testcontainers-for-a-real-database)
- [ ] A missing container engine skips from inside the test (not from a fixture's `InitializeAsync`); a container that
  fails to start on a present engine fails — [testing-recipes.md](testing-recipes.md#e-testcontainers-for-a-real-database)
- [ ] Waits use a signal with `WaitAsync` when the code can raise one, a deadline-bounded poll only for external state —
  [style/testing.md](style/testing.md#determinism)

## AOT and trim readiness

Applies when the project sets `PublishAot`, `PublishTrimmed` or `IsAotCompatible`.

- [ ] JSON uses a `JsonSerializerContext` and `JsonTypeInfo<T>` overloads, not reflection options — [aot/aot-friendly-patterns.md](aot/aot-friendly-patterns.md#systemtextjson-source-generation)
- [ ] Logging, regex, configuration binding and P/Invoke use their source generators — [aot/aot-friendly-patterns.md](aot/aot-friendly-patterns.md#logging-and-regex-generators)
- [ ] No `Assembly.Load`, `Type.GetType(string)`, `Activator.CreateInstance(Type)`, `MakeGenericType` or assembly
  scanning without annotations — [aot/trimming-annotations-and-warnings.md](aot/trimming-annotations-and-warnings.md)
- [ ] Libraries set `IsAotCompatible` and keep the analyzers clean — [aot/overview-and-setup.md](aot/overview-and-setup.md#libraries-isaotcompatible)
- [ ] ASP.NET Core features in use are supported (no MVC controllers, `CreateSlimBuilder`) — [aot/aspnetcore-and-hosting-aot.md](aot/aspnetcore-and-hosting-aot.md#compatibility-table)
- [ ] A published smoke executable exercises the changed paths — [testing-recipes.md](testing-recipes.md#h-test-native-aot-compatibility)

## Style

- [ ] The change follows the project's `.editorconfig`; formatting is mechanical (`dotnet format --verify-no-changes`
  in CI) — [style/formatting.md](style/formatting.md)
- [ ] Explicit types instead of `var`, file-scoped namespaces, braces on every block, `sealed` classes, `readonly`
  fields — [style/language-preferences.md](style/language-preferences.md)
- [ ] Names follow the conventions: `_camelCase` fields, `Async` suffix, `I` prefix, no abbreviations — [style/naming.md](style/naming.md)
- [ ] Analyzer suppressions are scoped (`#pragma`, `SuppressMessage`) and carry a reason — [runtime/sdk-tooling-testing.md](runtime/sdk-tooling-testing.md#analyzers-and-code-style), [diagnostics/analyzers-ca-ide.md](diagnostics/analyzers-ca-ide.md)
- [ ] No dead code, commented-out code or `TODO` without an owner; compiler warnings are not added — [diagnostics/compiler-cs.md](diagnostics/compiler-cs.md)

## Documentation

- [ ] Every public type and member has XML documentation in the default profile: `<summary>` and `<remarks>` on types, `<value>` on properties, `<exception>` on implementations, the fixed cancellation and task wording, canonical tag order — [style/xml-documentation.md](style/xml-documentation.md)
- [ ] Comments explain why, not what — [style/code-quality.md](style/code-quality.md#comments)
- [ ] New or changed endpoints carry OpenAPI metadata (summary, responses, auth) — [aspnetcore/openapi.md](aspnetcore/openapi.md#endpoint-metadata)
- [ ] Every status a `TypedResults.Problem(...)` can return is declared with `.ProducesProblem(status)` — [aspnetcore/minimal-apis.md](aspnetcore/minimal-apis.md#results-and-typedresults)
- [ ] Behavior changes, new settings and migrations are noted where users will look (README, changelog, release notes)

## Sources

- [C# coding conventions](https://learn.microsoft.com/en-us/dotnet/csharp/fundamentals/coding-style/coding-conventions)
- [.NET design guidelines](https://learn.microsoft.com/en-us/dotnet/standard/design-guidelines/)
- [Nullable reference types](https://learn.microsoft.com/en-us/dotnet/csharp/nullable-references)
- [Asynchronous programming scenarios](https://learn.microsoft.com/en-us/dotnet/csharp/asynchronous-programming/async-scenarios)
- [Implement a Dispose method](https://learn.microsoft.com/en-us/dotnet/standard/garbage-collection/implementing-dispose)
- [Best practices for exceptions](https://learn.microsoft.com/en-us/dotnet/standard/exceptions/best-practices-for-exceptions)
- [Logging in .NET](https://learn.microsoft.com/en-us/dotnet/core/extensions/logging)
- [Secure coding guidelines](https://learn.microsoft.com/en-us/dotnet/standard/security/secure-coding-guidelines)
- [ASP.NET Core security](https://learn.microsoft.com/en-us/aspnet/core/security/)

Verified against .NET SDK 11.0.100 documentation (C# 15, .NET 11) on 2026-12-02.
