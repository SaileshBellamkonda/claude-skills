# Testing ASP.NET Core Apps

Integration tests with `WebApplicationFactory<TEntryPoint>`: exposing `Program`, replacing services, test authentication, databases, testing handlers and filters directly, and in-memory versus Kestrel hosting.
Applies to: ASP.NET Core 6–11 (features tagged by version)

## Contents

- [Setup and Program visibility](#setup-and-program-visibility)
- [A basic integration test](#a-basic-integration-test)
- [Custom factory and replacing services](#custom-factory-and-replacing-services)
- [Configuration overrides](#configuration-overrides)
- [Test authentication](#test-authentication)
- [Databases](#databases)
- [Testing handlers and filters directly](#testing-handlers-and-filters-directly)
- [TestServer or Kestrel](#testserver-or-kestrel)
- [Time, logs and metrics](#time-logs-and-metrics)
- [Performance](#performance)
- [Pitfalls](#pitfalls)
- [Sources](#sources)

## Setup and Program visibility

Add `Microsoft.AspNetCore.Mvc.Testing` to the test project. `WebApplicationFactory<TEntryPoint>` boots the real app
(`Program.cs`, DI, middleware, routing) in memory on a `TestServer` and hands out `HttpClient`s that call it without
sockets.

`TEntryPoint` is the app's `Program` class. Top-level statements generate it as `internal`, so the test project needs
access:

| Release | How |
|---|---|
| `ASP.NET Core 6–9` | Add `public partial class Program { }` to the app, or `InternalsVisibleTo` for the test assembly |
| `ASP.NET Core 10+` | A source generator emits `public partial class Program` when you do not declare it; an analyzer tells you to remove an explicit declaration |

Unit-test style rules, naming and test doubles: [../style/testing.md](../style/testing.md).

## A basic integration test

```csharp
public sealed class TodoApiTests(WebApplicationFactory<Program> factory) : IClassFixture<WebApplicationFactory<Program>>
{
    [Fact]
    public async Task GetTodo_UnknownId_ReturnsNotFound()
    {
        // Arrange
        HttpClient client = factory.CreateClient();

        // Act
        HttpResponseMessage response = await client.GetAsync("/todos/999", TestContext.Current.CancellationToken);   // xUnit v3

        // Assert
        Assert.Equal(HttpStatusCode.NotFound, response.StatusCode);
    }

    [Fact]
    public async Task CreateTodo_ValidBody_ReturnsCreated()
    {
        HttpClient client = factory.CreateClient();

        HttpResponseMessage response = await client.PostAsJsonAsync("/todos", new { title = "write tests" }, TestContext.Current.CancellationToken);

        Assert.Equal(HttpStatusCode.Created, response.StatusCode);
        Todo? created = await response.Content.ReadFromJsonAsync<Todo>(TestContext.Current.CancellationToken);
        Assert.NotNull(created);
    }
}
```

- `IClassFixture<WebApplicationFactory<Program>>` creates one factory (one host) per test class and disposes it afterwards.
  Use a collection fixture to share one host across classes.
- `CreateClient()` defaults: `AllowAutoRedirect = true`, `HandleCookies = true`, `BaseAddress = http://localhost`, up
  to 7 redirects. Pass `WebApplicationFactoryClientOptions { AllowAutoRedirect = false }` to assert a 302 and its
  `Location`, and `HandleCookies = false` to control cookies yourself.
- If the environment is not set, the app runs as `Development`; call `builder.UseEnvironment(...)` deliberately
  (Development-only code such as the OpenAPI mapping or developer exception page changes with it).
- The content root is the app project's directory, found through `WebApplicationFactoryContentRootAttribute` or the
  solution layout, so `appsettings*.json` and static files resolve.
- Assert on status code, headers and a deserialized body; avoid asserting on whole response strings.

## Custom factory and replacing services

```csharp
public sealed class ApiFactory : WebApplicationFactory<Program>
{
    public FakeTimeProvider Time { get; } = new(DateTimeOffset.Parse("2026-01-01T00:00:00Z"));

    protected override void ConfigureWebHost(IWebHostBuilder builder)
    {
        builder.UseEnvironment("Testing");
        builder.ConfigureTestServices(services =>
        {
            services.RemoveAll<IEmailSender>();
            services.AddSingleton<IEmailSender, FakeEmailSender>();

            services.RemoveAll<TimeProvider>();
            services.AddSingleton<TimeProvider>(Time);
        });
    }
}

// per-test overrides without changing the shared factory
HttpClient client = factory.WithWebHostBuilder(builder =>
        builder.ConfigureTestServices(services => services.AddScoped<IQuoteService, StubQuoteService>()))
    .CreateClient();
```

- `ConfigureTestServices` runs after the app's own registrations, so it wins; for minimal-hosting apps the plain
  `ConfigureServices` also runs after `Program.cs`. Replace by removing the existing descriptor first
  (`RemoveAll<T>()` from `Microsoft.Extensions.DependencyInjection.Extensions`) and then adding the fake; adding a second
  registration only works when the consumer resolves the last one.
- `WithWebHostBuilder` returns a new derived factory and builds another host. Use it for a handful of scenario tests,
  not per assertion.
- Replace outbound dependencies at the boundary: register fake `IHttpClientFactory` handlers, stub gateways, or use an
  in-process HTTP stub for external APIs. Do not mock the app's own services in integration tests; that defeats the
  point.
- Background services start with the host. Remove the ones that would interfere:
  `services.RemoveAll<IHostedService>()` removes framework ones too, so target yours by implementation type:
  `ServiceDescriptor? descriptor = services.SingleOrDefault(d => d.ImplementationType == typeof(NightlyJob));`.

## Configuration overrides

| Hook | When values are visible |
|---|---|
| `ConfigureAppConfiguration` | After the app is built; code in `Program.cs` that reads `builder.Configuration` eagerly does not see them |
| `ConfigureHostConfiguration` in an overridden `CreateHost` | Early, but `Program.cs` must pass `args` to `WebApplication.CreateBuilder(args)` |
| `ConfigureWebApplicationBuilder` (`ASP.NET Core 11`) | Immediately after `WebApplication.CreateBuilder` returns |
| Environment variables set before the factory starts | Early; remember to clear them afterwards |

```csharp
builder.ConfigureAppConfiguration((context, configuration) =>
    configuration.AddInMemoryCollection(new Dictionary<string, string?>
    {
        ["ConnectionStrings:Db"] = connectionString,
        ["Features:Beta"] = "true"
    }));
```

Prefer binding options and registering services over reading raw configuration in `Program.cs`; then
`ConfigureTestServices` plus `Configure<TOptions>` overrides work without ordering tricks.

## Test authentication

Replace real authentication with a handler that authenticates from a test header.

```csharp
public sealed class TestAuthHandler(IOptionsMonitor<AuthenticationSchemeOptions> options, ILoggerFactory loggerFactory, UrlEncoder encoder)
    : AuthenticationHandler<AuthenticationSchemeOptions>(options, loggerFactory, encoder)
{
    public const string SchemeName = "Test";

    protected override Task<AuthenticateResult> HandleAuthenticateAsync()
    {
        if (!Request.Headers.TryGetValue("X-Test-User", out StringValues user))
        {
            return Task.FromResult(AuthenticateResult.NoResult());
        }

        Claim[] claims =
        [
            new Claim(ClaimTypes.NameIdentifier, user.ToString()),
            new Claim(ClaimTypes.Name, user.ToString()),
            new Claim(ClaimTypes.Role, Request.Headers["X-Test-Role"].ToString())
        ];
        ClaimsIdentity identity = new(claims, SchemeName);
        AuthenticationTicket ticket = new(new ClaimsPrincipal(identity), SchemeName);
        return Task.FromResult(AuthenticateResult.Success(ticket));
    }
}

builder.ConfigureTestServices(services =>
{
    services.AddAuthentication(options =>
        {
            options.DefaultAuthenticateScheme = TestAuthHandler.SchemeName;
            options.DefaultChallengeScheme = TestAuthHandler.SchemeName;
        })
        .AddScheme<AuthenticationSchemeOptions, TestAuthHandler>(TestAuthHandler.SchemeName, _ => { });
});

HttpClient client = factory.CreateClient();
client.DefaultRequestHeaders.Add("X-Test-User", "alice");
client.DefaultRequestHeaders.Add("X-Test-Role", "Admin");
```

- With no header the handler returns `NoResult`, so you can test the anonymous path (expect 401) as well as the
  authorized paths (expect 200, or 403 for a missing policy).
- If endpoints name schemes explicitly (`[Authorize(AuthenticationSchemes = "Bearer")]`), register the test handler under
  those names or the explicit scheme still runs the real handler.
- Assert authorization rules through the real policies; only the identity is faked. For JWT behavior itself, test with
  tokens issued by a test signing key configured through `JwtBearerOptions`, in a few dedicated tests.
- The handler base class constructor takes `IOptionsMonitor`, `ILoggerFactory` and `UrlEncoder` on current releases;
  the old `ISystemClock` parameter is obsolete.

Guard against an endpoint that ships without an authorization decision by enumerating the real endpoint table:

```csharp
public sealed class EndpointAuthorizationTests(WebApplicationFactory<Program> factory) : IClassFixture<WebApplicationFactory<Program>>
{
    [Fact]
    public void Endpoints_All_DeclareAuthorizationOrAnonymous()
    {
        EndpointDataSource endpoints = factory.Services.GetRequiredService<EndpointDataSource>();

        string[] undeclared = endpoints.Endpoints
            .OfType<RouteEndpoint>()
            .Where(endpoint => endpoint.Metadata.GetMetadata<IAuthorizeData>() is null
                && endpoint.Metadata.GetMetadata<AuthorizationPolicy>() is null
                && endpoint.Metadata.GetMetadata<IAllowAnonymous>() is null)
            .Select(endpoint => endpoint.RoutePattern.RawText ?? endpoint.DisplayName ?? "(unnamed)")
            .ToArray();

        Assert.Empty(undeclared);
    }
}
```

- Every `RequireAuthorization` overload and `[Authorize]` add `IAuthorizeData` (a policy object is also added as
  `AuthorizationPolicy`); `AllowAnonymous()` adds `IAllowAnonymous`. A fallback policy covers undeclared endpoints at
  run time, but this test makes every exception to it a reviewed line.

## Databases

- Prefer a real engine over mocks for data access tests: Testcontainers (`Testcontainers.PostgreSql`,
  `Testcontainers.MsSql`, ...) runs the production database in Docker. SQLite in-memory is faster but differs in SQL
  dialect, types and concurrency semantics; use it only when the production provider behaves compatibly.
- Start the container once per fixture and share it; isolate tests by unique data or by resetting state between tests
  (truncate, transaction rollback, or a reset tool such as Respawn, third party) rather than restarting containers.

```csharp
public sealed class DatabaseFixture : IAsyncLifetime
{
    private readonly PostgreSqlContainer _container = new PostgreSqlBuilder("postgres:17-alpine").Build();   // pin the tag

    public string ConnectionString => _container.GetConnectionString();

    public ValueTask InitializeAsync() => new(_container.StartAsync());

    public ValueTask DisposeAsync() => _container.DisposeAsync();
}

// in the factory
builder.ConfigureTestServices(services =>
{
    services.RemoveAll<DbContextOptions<AppDbContext>>();
    services.AddDbContext<AppDbContext>(options => options.UseNpgsql(fixture.ConnectionString));
});
```

- When replacing a provider, remove every registration `AddDbContext` created (`DbContextOptions<TContext>` and, on
  current EF Core versions, its options-configuration service) or the original provider can still be configured.
- Run migrations or schema creation once in the fixture, not per test. Never point tests at a shared or production
  database.
- Docker-backed tests need a container runtime on the CI agent; keep them in a separate category so unit tests stay
  runnable everywhere.

## Testing handlers and filters directly

Static handler methods returning `TypedResults` and `Results<…>` are plain functions: call them, inspect the typed
result.

```csharp
// handler is internal static in the app; the app grants InternalsVisibleTo to the test assembly
Results<Ok<Todo>, NotFound> result = await TodoEndpoints.GetAsync(1, store, TestContext.Current.CancellationToken);

Ok<Todo> ok = Assert.IsType<Ok<Todo>>(result.Result);
Assert.Equal(1, ok.Value?.Id);
```

Endpoint filters (`IEndpointFilter`) run against a hand-built context:

```csharp
IdempotencyFilter filter = new(new FakeIdempotencyStore());
DefaultHttpContext httpContext = new();
EndpointFilterInvocationContext context = EndpointFilterInvocationContext.Create(httpContext, new CreateTodo("title", 1));

object? result = await filter.InvokeAsync(context, _ => ValueTask.FromResult<object?>("next-called"));

Assert.Equal("next-called", result);
```

- Direct tests are fast and precise; keep integration tests for routing, binding, serialization, auth and middleware
  interaction. Binding, content negotiation and status codes are only truly tested through the pipeline.
- Controllers: instantiate with fakes and assert `ActionResult<T>`; use the factory for filters, model validation and
  `[ApiController]` behaviors.
- `IExceptionHandler` and `IProblemDetailsService` behavior is easiest to assert end to end: trigger a failing
  endpoint, assert the status and `application/problem+json` body.

## TestServer or Kestrel

| | In-memory `TestServer` (default) | Kestrel-backed (`UseKestrel`, `.NET 10`) |
|---|---|---|
| Transport | Direct in-process handler; no ports or sockets | Real sockets on a real (optionally dynamic) port |
| Speed and isolation | Fastest; many hosts in parallel | Slower; port allocation, firewalls |
| Use for | HTTP APIs, middleware, auth, validation | Browser tests (Playwright), HTTP/2 and HTTP/3, gRPC over real h2, SignalR with the real transport, anything needing a URL a separate process can call |

```csharp
public sealed class KestrelApiFactory : WebApplicationFactory<Program>
{
    public KestrelApiFactory()
    {
        UseKestrel(0);                  // 0 = pick a free port; must be called before the factory initializes
    }

    // read after StartServer() or CreateClient() has initialized the host
    public string Address => Services.GetRequiredService<IServer>().Features.Get<IServerAddressesFeature>()!.Addresses.First();
}
```

- `UseKestrel()`, `UseKestrel(int port)` and `UseKestrel(Action<KestrelServerOptions>)` exist on
  `WebApplicationFactory<TEntryPoint>` in `Microsoft.AspNetCore.Mvc.Testing` 10.0.0 and later. Call them before the
  factory is initialized through `CreateClient()` or `StartServer()`; afterwards they throw `InvalidOperationException`.
- Before `.NET 10` the built-in factory hosts only `TestServer`; real-socket tests needed a custom host or a separate
  process.
- With the in-memory server, SignalR and WebSocket clients must use the test handler
  (`factory.Server.CreateHandler()` for `HttpMessageHandlerFactory`, `factory.Server.CreateWebSocketClient()`); TLS,
  HTTP/2 negotiation and Kestrel limits are not exercised.
- `TestServer` builds the request from the client's `Uri`, not from a request line: `IHttpRequestFeature.RawTarget`
  stays empty and Kestrel's own path decoding and dot-segment removal never run. Test ids that contain `%2F` or dot
  segments against Kestrel ([hosting-middleware-routing.md](hosting-middleware-routing.md#endpoint-routing)).
  `System.Uri` already removes `..` and `%2E%2E` on the client; to send them as written, create the request `Uri` with
  `new UriCreationOptions { DangerousDisablePathAndQueryCanonicalization = true }`.

## Time, logs and metrics

- Time: inject `TimeProvider` in the app and swap in `FakeTimeProvider` (`Microsoft.Extensions.TimeProvider.Testing`)
  as above; advance it with `Time.Advance(TimeSpan.FromHours(1))`. `ASP.NET Core 11`: Identity itself uses
  `TimeProvider`, so one fake clock covers token and lockout expiry.
- Logs: `Microsoft.Extensions.Diagnostics.Testing` provides a fake logger (`AddFakeLogging`) whose collector you read to
  assert that a warning or error was written, instead of parsing console output
  ([../runtime/logging-diagnostics-telemetry.md](../runtime/logging-diagnostics-telemetry.md)).
- Metrics: create a `MetricCollector<T>` from `factory.Services.GetRequiredService<IMeterFactory>()` with the meter and
  instrument name, call the app, then `await collector.WaitForMeasurementsAsync(minCount: 1).WaitAsync(TimeSpan.FromSeconds(5))`
  and assert tags such as `http.route` and `http.request.method`
  ([errors-problem-details-health.md](errors-problem-details-health.md#built-in-metrics)).

## Performance

- Reuse the host: one factory per class (`IClassFixture`) or per collection, not per test. Each `WithWebHostBuilder`,
  `new WebApplicationFactory` and container start builds a full host or process.
- The in-memory `TestServer` skips sockets and port allocation; use Kestrel only for the few tests that need it.
- Start database containers once per fixture, and reset data instead of recreating containers.
- Run tests in parallel by isolating data per test (unique keys or tenants) instead of serializing everything; use
  collection fixtures only where state is truly shared.
- Wait on a signal the app raises (collectors, `TaskCompletionSource`) with a `WaitAsync` timeout; poll with a deadline
  only for external state (a container, a file, a remote service); never a bare `Task.Delay`
  ([../style/testing.md](../style/testing.md#determinism)).
- Keep integration tests for pipeline behavior and direct handler or filter tests for logic; the latter run in
  microseconds.

## Pitfalls

- Shared state leaks between tests that share a factory (in-memory stores, singletons). Reset it or isolate data.
- `UseEnvironment("Testing")` disables `IsDevelopment()` paths (developer exception page, mapped OpenAPI); set the
  environment on purpose, and configure `Testing` settings explicitly.
- HTTPS redirection can answer 307 in tests when no HTTPS port is known; configure `https_port` or disable the
  middleware in the test environment.
- Reading configuration eagerly in `Program.cs` ignores `ConfigureAppConfiguration` overrides (see the table above).
- A fake authentication handler that always succeeds hides authorization bugs; test the anonymous and wrong-role paths too.

## Sources

- [Integration tests in ASP.NET Core](https://learn.microsoft.com/en-us/aspnet/core/test/integration-tests)
- [Test Minimal API apps](https://learn.microsoft.com/en-us/aspnet/core/fundamentals/minimal-apis/test-min-api)
- [WebApplicationFactory.UseKestrel](https://learn.microsoft.com/en-us/dotnet/api/microsoft.aspnetcore.mvc.testing.webapplicationfactory-1.usekestrel)
- [ASP.NET Core metrics](https://learn.microsoft.com/en-us/aspnet/core/log-mon/metrics/metrics)
- [What's new in ASP.NET Core 10](https://learn.microsoft.com/en-us/aspnet/core/release-notes/aspnetcore-10.0)
- [What's new in ASP.NET Core 11](https://learn.microsoft.com/en-us/aspnet/core/release-notes/aspnetcore-11)
- [TestServer ClientHandler source (request built from the Uri)](https://github.com/dotnet/aspnetcore/blob/main/src/Hosting/TestHost/src/ClientHandler.cs)
- [IHttpRequestFeature.RawTarget source](https://github.com/dotnet/aspnetcore/blob/main/src/Http/Http.Features/src/IHttpRequestFeature.cs)
- [UriCreationOptions.DangerousDisablePathAndQueryCanonicalization](https://learn.microsoft.com/en-us/dotnet/api/system.uricreationoptions.dangerousdisablepathandquerycanonicalization)
- [Authorization endpoint conventions source (RequireAuthorization, AllowAnonymous metadata)](https://github.com/dotnet/aspnetcore/blob/main/src/Security/Authorization/Policy/src/AuthorizationEndpointConventionBuilderExtensions.cs)

Verified against .NET SDK 11.0.100 documentation (C# 15, .NET 11) on 2026-12-02.
