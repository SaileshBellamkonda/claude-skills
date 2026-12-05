---
name: csharp
description: Write, review and modernize C# and .NET code, C# 1 through C# 15 and .NET 5 through .NET 11. Covers language features, runtime and BCL APIs, ASP.NET Core, Native AOT and trimming, and an editorconfig-based coding style (naming, formatting, explicit types, async, null-check and documentation conventions). Use when creating or editing .cs files, choosing a language feature or library API, checking which C# or .NET version a feature needs, making code AOT or trim safe, building web APIs with ASP.NET Core, writing replay-safe Durable Task or Durable Functions orchestrations, or applying C# naming, formatting and code-quality rules.
compatibility: Requires .NET SDK 10.0.100 or later (C# 14, net10.0); the helper script is a dotnet run file-based app. C# 15 and .NET 11 items need .NET SDK 11.0.100 or later and net11.0. This skill never builds, tests, publishes, packs or restores the user's projects; dotnet run compiles only its own helper script.
metadata:
  min-dotnet-sdk: "10.0.100"
  content-current-to: "C# 15 / .NET 11 (2026-11)"
allowed-tools: Bash(dotnet run --file ${CLAUDE_SKILL_DIR}/scripts/project-info.cs *)
paths:
  - "**/*.cs"
---

# C# and .NET

Guidance for writing C# that compiles against the project's real language version and target framework, uses current
.NET APIs, and follows a consistent style. Load reference files on demand; never load a whole folder.

## Requirements

- .NET SDK **10.0.100+** (C# 14, `net10.0`, `dotnet run file.cs`). Items tagged `C# 15 · SDK 11.0.100+ · net11.0` or
  `.NET 11` need SDK 11.0.100+ and a `net11.0` target.
- This skill **never builds, tests, publishes, packs or restores** the user's projects (`dotnet build`, `test`,
  `publish`, `pack`, `restore`), in scripts or on its own initiative; `dotnet run --file` compiles only the helper
  script itself. Compile or test verification belongs to the `msbuild` skill's gated runner when
  that skill is installed; otherwise leave it to the user.

## Workflow

1. **Establish the target.** Run
   `dotnet run --file ${CLAUDE_SKILL_DIR}/scripts/project-info.cs -- <project-dir-or-csproj>` (evaluation only; it never
   builds). If the current directory's `global.json` pins an SDK below 10, run it from `${CLAUDE_SKILL_DIR}/scripts`
   with an absolute project path. Without the script, read the csproj, every `Directory.Build.props` above it and
   `global.json`.
2. **Gate every feature and API.** Never emit a language feature above the effective C# version or an API above the
   target framework. For multi-targeted projects, the lowest TFM wins unless the code is behind `#if`.
3. **Never raise `LangVersion` on your own.** C# 15 on `net10.0` is unsupported by Microsoft; if a project already
   opted in, see [language/versions.md](references/language/versions.md) before using any C# 15 feature.
4. **Project conventions win.** The project's `.editorconfig`, analyzer settings and existing code patterns override
   this skill's style defaults. Use the `style/` files only where the project is silent.
5. **Load only what the task needs** from the routing tables below.

## Always-on rules (defaults; the project overrides them)

- Use only features at or below the effective C# version and APIs available on every target framework.
- Nullable reference types enabled; check with `is null` or `is not null`; no `!` suppression without a reason comment.
- Guard public inputs first: `ArgumentNullException.ThrowIfNull`, `ArgumentException.ThrowIfNullOrWhiteSpace`,
  `ArgumentOutOfRangeException.ThrowIfNegative` and friends.
- Async all the way: `Async` suffix, `CancellationToken cancellationToken = default` as the last parameter of every
  async method (only framework-dictated signatures are exempt) and passed downstream, `ConfigureAwait(false)` in library
  code, no `async void` outside event handlers, no `.Result` or `.Wait()`.
- Declare explicit types instead of `var`; use target-typed `new()` and collection expressions (`[]`) instead.
- File-scoped namespaces; `using` directives outside the namespace, `System` first.
- Allman braces and braces on every block, even single statements.
- Classes `sealed` unless designed for inheritance; fields `readonly` when never reassigned; DTOs as records with
  `required` and `init` (options classes bound by the configuration generator use `{ get; set; }`).
- Primary constructors for dependency-injected classes (C# 12+).
- `using` declarations and `await using`; implement `IDisposable` or `IAsyncDisposable` correctly.
- Throw specific exception types, never swallow, rethrow with `throw;`, filter with `when`.
- Prefer source generators over reflection (JSON, logging, Regex, configuration binding): faster and AOT-safe.
- XML documentation on every public type and member, in the default profile: `<summary>` and `<remarks>` on types,
  `<value>` on properties, fixed cancellation and task wording; see
  [style/xml-documentation.md](references/style/xml-documentation.md).
- Parameterized queries only; never log secrets or personal data.
- Never generate deprecated or removed APIs, for example `BinaryFormatter`, `WebClient`, `HttpWebRequest`,
  `Thread.Abort`, `SecureString` for new code, `Rfc2898DeriveBytes` constructors, `new X509Certificate2(...)` loaders,
  `Startup`-class hosting for new apps, or Swashbuckle where the built-in OpenAPI package fits. The full list, with
  replacements, is in [deprecations.md](references/deprecations.md).

## Routing: cross-cutting (`references/`)

| Load when the task involves | File |
|---|---|
| Reviewing code, fixing a bug, or a "why does this misbehave" question; common mistakes and their fixes | [pitfalls.md](references/pitfalls.md) |
| Touching legacy code, upgrading a target framework, or any API you are unsure is still current; everything obsolete or removed through C# 15 and .NET 11 | [deprecations.md](references/deprecations.md) |
| "Review this code" requests: a correctness, async, nullability, disposal, security and performance checklist | [review-checklist.md](references/review-checklist.md) |
| Choosing between options: record, class or struct; minimal APIs or controllers; collection type; exceptions or results; Native AOT or not | [decision-guides.md](references/decision-guides.md) |
| Security review of a web app or API against the OWASP Top 10 | [security-owasp.md](references/security-owasp.md) |
| Setting up or writing tests: xUnit v3 on Microsoft.Testing.Platform, test doubles, WebApplicationFactory, Testcontainers, coverage | [testing-recipes.md](references/testing-recipes.md) |
| A compiler error or warning code (CSxxxx) and its fix | [diagnostics/compiler-cs.md](references/diagnostics/compiler-cs.md) |
| A code-analysis or code-style code (CAxxxx, IDExxxx) and its fix | [diagnostics/analyzers-ca-ide.md](references/diagnostics/analyzers-ca-ide.md) |
| A platform code (SYSLIBxxxx, ASPxxxx, ILxxxx, NUxxxx) and its fix | [diagnostics/platform-syslib-asp-il.md](references/diagnostics/platform-syslib-asp-il.md) |
| Upgrading .NET 8 to 10 to 11: checklist and breaking changes | [migration/dotnet-upgrades.md](references/migration/dotnet-upgrades.md) |
| Modernizing an ASP.NET Core app: Startup to minimal hosting, Newtonsoft to System.Text.Json, Swashbuckle to built-in OpenAPI | [migration/aspnetcore-modernization.md](references/migration/aspnetcore-modernization.md) |

## Routing: Entity Framework Core (`references/efcore/`)

| Load when the task involves | File |
|---|---|
| Which EF Core version added a feature; EF Core and .NET version pairing | [versions.md](references/efcore/versions.md) |
| DbContext configuration, lifetime, pooling, providers, connection resiliency | [setup-and-lifetime.md](references/efcore/setup-and-lifetime.md) |
| Entity configuration, relationships, owned and complex types, JSON columns, value conversions, inheritance | [modeling.md](references/efcore/modeling.md) |
| LINQ queries, tracking, Include and split queries, raw SQL, ExecuteUpdate and ExecuteDelete | [querying-and-tracking.md](references/efcore/querying-and-tracking.md) |
| Migrations, migration bundles, scripts, compiled models, precompiled queries and AOT | [migrations-and-deployment.md](references/efcore/migrations-and-deployment.md) |
| Query performance, N+1, compiled queries, batching, logging SQL; testing data access | [performance-and-testing.md](references/efcore/performance-and-testing.md) |

## Routing: language (`references/language/`)

| Load when the task involves | File |
|---|---|
| Which C# version, SDK or TFM a feature needs; LangVersion values; C# 15 on net10.0 | [versions.md](references/language/versions.md) |
| Classes, structs, records, interfaces (default and static abstract members), enums, delegates, primary constructors, partial or file-local types | [types-and-records.md](references/language/types-and-records.md) |
| Fields, properties (`init`, `required`, `field` keyword), indexers, events, methods, params collections, local functions, partial members, constructors | [members-and-properties.md](references/language/members-and-properties.md) |
| Operator overloading, checked and compound-assignment operators, conversions, equality, casts | [operators-and-conversions.md](references/language/operators-and-conversions.md) |
| Extension methods, extension blocks (C# 14), extension indexers (C# 15) | [extension-members.md](references/language/extension-members.md) |
| Generic types and methods, constraints, variance, generic math, generic attributes | [generics.md](references/language/generics.md) |
| Union types, closed hierarchies, exhaustive matching, pre-C# 15 alternatives | [unions-and-closed-hierarchies.md](references/language/unions-and-closed-hierarchies.md) |
| Patterns, switch statements and expressions, list patterns | [pattern-matching.md](references/language/pattern-matching.md) |
| Nullable reference types, nullable attributes, null operators, guard clauses | [nullability.md](references/language/nullability.md) |
| Lambdas, method groups, target-typed expressions, `with`, `nameof`, throw expressions | [expressions-and-lambdas.md](references/language/expressions-and-lambdas.md) |
| Initializers, collection expressions, tuples, deconstruction, indices and ranges | [collections-tuples-ranges.md](references/language/collections-tuples-ranges.md) |
| Interpolated, raw, verbatim and UTF-8 strings, escapes, numeric literals | [strings-and-literals.md](references/language/strings-and-literals.md) |
| Control flow, labeled break and continue, `using`, `foreach`, `lock`, exceptions, `checked` | [statements-and-exceptions.md](references/language/statements-and-exceptions.md) |
| async and await, Task and ValueTask, async streams, cancellation, iterators | [async-and-iterators.md](references/language/async-and-iterators.md) |
| ref, in, ref readonly, ref struct, scoped, spans, stackalloc, inline arrays, unsafe, pointers | [memory-ref-and-unsafe.md](references/language/memory-ref-and-unsafe.md) |
| Namespaces, using directives, top-level statements, file-based app directives, preprocessor | [program-structure.md](references/language/program-structure.md) |
| Attributes, caller info, interceptors, source generators, compiler-support attributes | [attributes-and-compiler-features.md](references/language/attributes-and-compiler-features.md) |

## Routing: style (`references/style/`)

| Load when the task involves | File |
|---|---|
| Indentation, line endings, braces, spacing, wrapping, file header, using placement | [formatting.md](references/style/formatting.md) |
| Explicit types vs `var`, expression bodies, pattern-matching and null-check preferences, modifier order | [language-preferences.md](references/style/language-preferences.md) |
| Naming types, members, fields, parameters, async methods, constants, extension classes | [naming.md](references/style/naming.md) |
| Guard clauses, async and cancellation patterns, disposal, error handling, performance, DTOs, swappable implementations | [code-quality.md](references/style/code-quality.md) |
| Writing or reviewing XML documentation comments: required tags per element, tag order, async and cancellation wording, prohibited phrasing | [xml-documentation.md](references/style/xml-documentation.md) |
| Unit-test structure, naming, test doubles | [testing.md](references/style/testing.md) |
| Secrets, input validation, query parameterization, sensitive logging | [security.md](references/style/security.md) |

An `.editorconfig` with these defaults: [assets/editorconfig.template](assets/editorconfig.template). Copy it only when
a project has none and the user asks for one.

## Routing: runtime and libraries (`references/runtime/`)

| Load when the task involves | File |
|---|---|
| .NET release, support status, TFMs, netstandard, multi-targeting | [versions.md](references/runtime/versions.md) |
| Collections, frozen and immutable collections, LINQ operators | [collections-and-linq.md](references/runtime/collections-and-linq.md) |
| Span and Memory, pooling, SearchValues, vectorization, GC, allocation-free code | [memory-spans-performance.md](references/runtime/memory-spans-performance.md) |
| Tasks, channels, Parallel, locks, timers, TimeProvider, cancellation sources | [async-threading-time.md](references/runtime/async-threading-time.md) |
| String APIs, StringBuilder, Regex (source generated), encodings, culture and comparison | [text-strings-regex-globalization.md](references/runtime/text-strings-regex-globalization.md) |
| System.Text.Json, source generation, polymorphism, contracts, schema export | [json-serialization.md](references/runtime/json-serialization.md) |
| Files, paths, streams, pipelines, compression (Brotli, ZLib, Zstandard), archives | [io-files-compression.md](references/runtime/io-files-compression.md) |
| HttpClient, IHttpClientFactory, HTTP resilience, HTTP/3, sockets, WebSockets | [networking-http.md](references/runtime/networking-http.md) |
| Generic host, BackgroundService, dependency injection, keyed services, options, configuration | [hosting-di-configuration.md](references/runtime/hosting-di-configuration.md) |
| ILogger, LoggerMessage generator, redaction, Activity tracing, metrics, OpenTelemetry, diagnostics tools | [logging-diagnostics-telemetry.md](references/runtime/logging-diagnostics-telemetry.md) |
| Memory and distributed caching, HybridCache, Microsoft.Extensions.Resilience, rate limiting | [caching-resilience.md](references/runtime/caching-resilience.md) |
| Hashing, encryption, random numbers, certificates, post-quantum algorithms | [security-cryptography.md](references/runtime/security-cryptography.md) |
| Generic math, Int128, Half, BigInteger, decimal, DateTime, DateOnly, TimeOnly, time zones | [numerics-dates.md](references/runtime/numerics-dates.md) |
| P/Invoke, LibraryImport, marshalling, function pointers, COM, native libraries | [interop-native.md](references/runtime/interop-native.md) |
| Self-contained, single-file, ReadyToRun, containers, runtime configuration, RIDs | [deployment-publishing.md](references/runtime/deployment-publishing.md) |
| SDK, global.json, file-based apps, dotnet tools, analyzers, test platforms | [sdk-tooling-testing.md](references/runtime/sdk-tooling-testing.md) |

## Routing: third-party libraries (`references/libs/`)

`runtime/` covers only the .NET runtime, the BCL and `Microsoft.Extensions.*`; a third-party library has its own folder here.

| Load when the task involves | File |
|---|---|
| Refit REST clients: interface attributes, typed and raw-JSON overloads, keyed registration over `IHttpClientFactory`, pagination | [refit/refit-clients.md](references/libs/refit/refit-clients.md) |
| Polly v8 resilience pipelines: strategies and their order, `ResiliencePipelineBuilder`, DI registration, telemetry | [polly/resilience-pipelines.md](references/libs/polly/resilience-pipelines.md) |
| Durable Task SDK, Durable Functions or DTFx orchestrators: replay determinism, no `ConfigureAwait(false)`, idempotent activities, defaults that flip (`TimeProvider`, timed regex, `CancelAsync`), AOT, framework log ids | [durabletask/replay-safe-code.md](references/libs/durabletask/replay-safe-code.md) |

## Routing: Native AOT and trimming (`references/aot/`)

| Load when the task involves | File |
|---|---|
| Choosing Native AOT, trimming, single-file or ReadyToRun; AOT properties, prerequisites, limits | [overview-and-setup.md](references/aot/overview-and-setup.md) |
| IL2xxx or IL3xxx warnings, trimming annotations, feature switches | [trimming-annotations-and-warnings.md](references/aot/trimming-annotations-and-warnings.md) |
| Replacing reflection with source generators; AOT hazards in ordinary code | [aot-friendly-patterns.md](references/aot/aot-friendly-patterns.md) |
| AOT for ASP.NET Core and hosted services; which web features support AOT | [aspnetcore-and-hosting-aot.md](references/aot/aspnetcore-and-hosting-aot.md) |

## Routing: ASP.NET Core (`references/aspnetcore/`)

Razor views, Razor Pages and Razor components are out of scope; use the `razor` skill when it is installed.

| Load when the task involves | File |
|---|---|
| Which ASP.NET Core version added a feature | [versions.md](references/aspnetcore/versions.md) |
| WebApplication, middleware order, Kestrel, routing, static assets, configuration | [hosting-middleware-routing.md](references/aspnetcore/hosting-middleware-routing.md) |
| Minimal API endpoints, route groups, binding, TypedResults, filters, validation, server-sent events | [minimal-apis.md](references/aspnetcore/minimal-apis.md) |
| Controllers, ApiController, model binding, MVC filters, content negotiation | [controllers-web-api.md](references/aspnetcore/controllers-web-api.md) |
| OpenAPI documents, transformers, XML comments, UI tools | [openapi.md](references/aspnetcore/openapi.md) |
| Authentication, authorization, Identity, CORS, antiforgery, data protection | [security-auth.md](references/aspnetcore/security-auth.md) |
| Exception handling, ProblemDetails, health checks, HTTP logging, metrics | [errors-problem-details-health.md](references/aspnetcore/errors-problem-details-health.md) |
| Output caching, response compression, request timeouts, rate limiting | [performance-caching-rate-limiting.md](references/aspnetcore/performance-caching-rate-limiting.md) |
| SignalR, gRPC, WebSockets | [realtime-signalr-grpc.md](references/aspnetcore/realtime-signalr-grpc.md) |
| Integration tests, WebApplicationFactory, test authentication | [testing.md](references/aspnetcore/testing.md) |

## Worked examples

**1. "Add a method that fetches an order by id" (library, `net10.0`)**
Expected: an async method on a typed `HttpClient` wrapper; guard first; cancellation threaded; JSON through a
source-generated context; explicit types; XML docs in the default profile.

```csharp
/// <summary>Gets an order by its identifier.</summary>
/// <param name="id">The order identifier; must not be <see cref="Guid.Empty"/>.</param>
/// <param name="cancellationToken">A <see cref="CancellationToken"/> to observe while waiting for the task to complete.</param>
/// <returns>A <see cref="Task{TResult}"/> that returns the order, or <see langword="null"/> when the response body is the JSON literal "null".</returns>
/// <exception cref="ArgumentOutOfRangeException">Thrown when <paramref name="id"/> is <see cref="Guid.Empty"/>.</exception>
/// <remarks>
/// <para>This method is asynchronous and supports cancellation via the <paramref name="cancellationToken"/> parameter.</para>
/// </remarks>
public async Task<Order?> GetOrderAsync(Guid id, CancellationToken cancellationToken = default)
{
    ArgumentOutOfRangeException.ThrowIfEqual(id, Guid.Empty);
    return await _httpClient.GetFromJsonAsync($"orders/{id}", OrderJsonContext.Default.Order, cancellationToken)
        .ConfigureAwait(false);
}
```

**2. "Use a union type for the payment result" (project targets `net10.0`)**
Expected: run `project-info.cs`, report the effective C# 14, explain that unions need C# 15 with SDK 11.0.100+ and
`net11.0`, and offer the pre-C# 15 alternative (an abstract record hierarchy with exhaustive `switch`) from
[unions-and-closed-hierarchies.md](references/language/unions-and-closed-hierarchies.md). `LangVersion` stays untouched.

**3. "Make this service Native AOT compatible"**
Expected: load the `aot/` files. Replace reflection-based JSON with a `JsonSerializerContext`, scanning-based DI with
explicit registrations, and `Enum.GetValues(typeof(T))` with `Enum.GetValues<T>()`; annotate what must stay dynamic.
Then ask the user to collect trim and AOT warnings (the `msbuild` skill's AOT-warnings script, if installed) instead of
building yourself.

## Script

`scripts/project-info.cs` (evaluation only: `dotnet msbuild -getProperty`, no targets, no restore):

```text
dotnet run --file ${CLAUDE_SKILL_DIR}/scripts/project-info.cs -- <project-dir-or-csproj>
```

It prints the SDK version, target frameworks, effective C# version per TFM (lowest wins), LangVersion, Nullable,
ImplicitUsings, analysis and AOT/trim settings, SDK flavor, central package management, the `.editorconfig` chain,
and a warning when a project sets C# 15 on `net10.0`. Exit code 0 on success, 1 on bad arguments or a failed
evaluation. The `scripts/` folder carries empty `Directory.Build.*` and `Directory.Packages.props` files plus its own
`global.json` and `.editorconfig`, so the host repository's build settings never apply to the script.
