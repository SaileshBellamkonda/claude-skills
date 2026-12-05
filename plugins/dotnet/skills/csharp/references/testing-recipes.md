# Testing Recipes

Step-by-step recipes for the test setups a .NET project needs: xUnit v3 on Microsoft.Testing.Platform, test doubles, fake time and logging, integration tests, containers, coverage and an AOT smoke test.

Applies to: .NET 8–11 (xUnit v3 needs `net8.0` or later), ASP.NET Core 8–11

## Contents

- [Ground rules](#ground-rules)
- [A. xUnit v3 test project on Microsoft.Testing.Platform](#a-xunit-v3-test-project-on-microsofttestingplatform)
- [B. Unit test with NSubstitute and AAA](#b-unit-test-with-nsubstitute-and-aaa)
- [C. TimeProvider and FakeTimeProvider](#c-timeprovider-and-faketimeprovider)
- [D. ASP.NET Core integration test](#d-aspnet-core-integration-test)
- [E. Testcontainers for a real database](#e-testcontainers-for-a-real-database)
- [F. Code coverage](#f-code-coverage)
- [G. Logging assertions with FakeLogger](#g-logging-assertions-with-fakelogger)
- [H. Test Native AOT compatibility](#h-test-native-aot-compatibility)
- [CI order of operations](#ci-order-of-operations)
- [Sources](#sources)

## Ground rules

- This skill never runs `dotnet build`, `dotnet test` or `dotnet publish`. Every command below is for the user or CI; in
  an agent session use the `msbuild` skill's gated runner if it is installed.
- Authoring conventions (naming, AAA, doubles, determinism) live in [style/testing.md](style/testing.md); this file is
  setup and wiring.
- Versions belong in `Directory.Packages.props`, so snippets show `PackageReference` without versions. Use the latest
  stable release of each package.
- On Microsoft.Testing.Platform (MTP) the test framework owns the filter syntax: xUnit v3 uses `--filter-*` switches,
  MSTest and NUnit keep `--filter`. `--filter "Category!=Integration"` does not apply to xUnit v3 on MTP.

## A. xUnit v3 test project on Microsoft.Testing.Platform

xUnit v3 test projects are executables that carry their own runner. `xunit.v3` follows the platform version of its release
line: on the 4.x line (4.0.3 was the latest stable on 2026-12-02) it depends on `xunit.v3.mtp-v2`; `xunit.v3.mtp-v1` and
`xunit.v3.mtp-off` pin or disable the platform.

```xml
<PropertyGroup>
  <OutputType>Exe</OutputType>
  <TargetFramework>net10.0</TargetFramework>
  <IsPackable>false</IsPackable>
</PropertyGroup>
<ItemGroup>
  <PackageReference Include="xunit.v3" />
  <PackageReference Include="NSubstitute" />
  <Using Include="Xunit" />
  <ProjectReference Include="..\..\src\Orders\Orders.csproj" />
</ItemGroup>
```

With the .NET 10 SDK or later, add this to the repository's `global.json` (next to the `sdk` section) so `dotnet test`
uses MTP:

```json
{ "test": { "runner": "Microsoft.Testing.Platform" } }
```

- `.NET 11` SDK: `DOTNET_TEST_RUNNER=Microsoft.Testing.Platform` overrides `global.json` for one process.
- .NET 8 or 9 SDK: set `<TestingPlatformDotnetTestSupport>true</TestingPlatformDotnetTestSupport>` once in
  `Directory.Build.props` and put platform arguments after `--`. That mode is legacy; the native mode needs SDK 10.
- `Microsoft.NET.Test.Sdk` and `xunit.runner.visualstudio` are optional for MTP-only projects; keep them if a tool still
  discovers tests through VSTest. Avoid mixing VSTest and MTP projects in one solution (Microsoft calls it unsupported).
- Start fresh from the framework template: `dotnet new install xunit.v3.templates`, then `dotnet new xunit3 -o test/Orders.Tests`
  (on the .NET 11 SDK, the built-in `dotnet new xunit --xunit-version v3` works too).

Commands for the user:

```bash
dotnet test                                                   # all test projects, MTP mode
dotnet test --project test/Orders.Tests/Orders.Tests.csproj   # one project; --solution for a solution
dotnet run --project test/Orders.Tests                        # the test project is an executable
dotnet test --filter-class Contoso.Orders.OrderServiceTests   # also --filter-method, --filter-namespace, --filter-query
dotnet test --filter-not-trait "Category=Integration"         # xUnit v3 trait filter
dotnet test --report-trx                                      # needs Microsoft.Testing.Extensions.TrxReport
dotnet test --no-build -c Release                             # reuse the build output in CI
```

- A run that executes zero tests exits with code 8 (VSTest tolerated it); fix discovery, or pass `--ignore-exit-code 8`
  on purpose.
- Extension switches (`--report-trx`, `--coverage`, `--hangdump`) exist only in projects that reference the extension;
  for mixed frameworks route arguments per project with the `TestingPlatformCommandLineArguments` property.
- `.NET 11` adds `--timeout`, `--maximum-failed-tests` and `--results-directory-layout per-module`
  ([runtime/sdk-tooling-testing.md](runtime/sdk-tooling-testing.md#running-tests-with-dotnet-test)). In containers using
  VSTest mode, set `VSTEST_ARTIFACTS_BASE_DIRECTORY` (for example `/tmp`); official SDK images already do.

## B. Unit test with NSubstitute and AAA

Package: `NSubstitute`. Substitute interfaces you own; construct everything else.

```csharp
namespace Contoso.Orders;

public sealed class OrderServiceTests
{
    private readonly IOrderRepository _repository = Substitute.For<IOrderRepository>();
    private readonly OrderService _sut;

    public OrderServiceTests()
    {
        _sut = new OrderService(_repository);
    }

    [Fact]
    public async Task GetOrderAsync_KnownId_ReturnsOrder()
    {
        // Arrange
        Order expected = new() { Id = "o-1", Status = OrderStatus.Open };
        _repository.FindAsync("o-1", Arg.Any<CancellationToken>()).Returns(expected);

        // Act
        Order? actual = await _sut.GetOrderAsync("o-1", TestContext.Current.CancellationToken);

        // Assert
        Assert.Same(expected, actual);
        await _repository.DidNotReceive().SaveAsync(Arg.Any<Order>(), Arg.Any<CancellationToken>());
    }
}
```

- xUnit creates one class instance per test, so fields start fresh; share nothing mutable.
- Match tokens with `Arg.Any<CancellationToken>()` unless propagation is the behavior; pass
  `TestContext.Current.CancellationToken` into the code under test (analyzer xUnit1051).
- Verify only side effects that matter (`Received`, `DidNotReceive`), not calls that merely supplied input.
- Do not substitute `HttpClient` or vendor clients: fake the `HttpMessageHandler` or wrap the client in your own
  interface ([runtime/networking-http.md](runtime/networking-http.md)). Use `[Theory]` for input variations.

## C. TimeProvider and FakeTimeProvider

Package: `Microsoft.Extensions.TimeProvider.Testing`. Production code takes `TimeProvider` (`.NET 8`) instead of reading
`DateTime.UtcNow`; tests inject `FakeTimeProvider` and move time by hand.

```csharp
// Code under test: TokenCache.Set(token, lifetime) and Get() compare timeProvider.GetUtcNow() with an expiry.
public sealed class TokenCacheTests
{
    [Fact]
    public void Get_AfterLifetimeElapses_ReturnsNull()
    {
        // Arrange
        FakeTimeProvider time = new(new DateTimeOffset(2026, 1, 1, 0, 0, 0, TimeSpan.Zero));
        TokenCache cache = new(time);
        cache.Set("abc", TimeSpan.FromMinutes(10));

        // Act and assert
        time.Advance(TimeSpan.FromMinutes(9));
        Assert.Equal("abc", cache.Get());
        time.Advance(TimeSpan.FromMinutes(2));
        Assert.Null(cache.Get());
    }
}
```

- A new `FakeTimeProvider` starts at 2000-01-01T00:00:00Z unless given a start time; `SetUtcNow` and
  `SetLocalTimeZone` set exact scenarios.
- Time-aware APIs take the provider: `Task.Delay(delay, timeProvider)`, `timeProvider.CreateTimer(...)`,
  `new PeriodicTimer(period, timeProvider)`, `new CancellationTokenSource(timeout, timeProvider)`
  ([runtime/async-threading-time.md](runtime/async-threading-time.md#timeprovider)). For a delayed task: start it, assert it
  is incomplete, `Advance`, then `await` it.
- In DI tests use `services.AddSingleton<TimeProvider>(fake)`; in integration tests replace it in `ConfigureTestServices`
  ([D](#d-aspnet-core-integration-test)).
- Dispose timers the code creates; never mix `TimeProvider.System` and the fake in one test; never sleep to wait for time.

## D. ASP.NET Core integration test

Package: `Microsoft.AspNetCore.Mvc.Testing`, next to a `ProjectReference` to the web project. The factory hosts the real app
(middleware, DI, routing, serialization) in memory and returns `HttpClient`s without sockets. Full reference:
[aspnetcore/testing.md](aspnetcore/testing.md).

```csharp
using Microsoft.AspNetCore.Mvc.Testing;
using Microsoft.AspNetCore.TestHost;
using Microsoft.Extensions.DependencyInjection.Extensions;

public sealed class OrderWebFactory : WebApplicationFactory<Program>
{
    public FakeTimeProvider Time { get; } = new(new DateTimeOffset(2026, 1, 1, 0, 0, 0, TimeSpan.Zero));

    protected override void ConfigureWebHost(IWebHostBuilder builder)
    {
        builder.UseEnvironment("Testing");
        builder.ConfigureTestServices((IServiceCollection services) =>
        {
            services.RemoveAll<TimeProvider>();
            services.AddSingleton<TimeProvider>(Time);
            services.RemoveAll<IEmailSender>();
            services.AddSingleton<IEmailSender, FakeEmailSender>();
        });
    }
}

public sealed class OrderEndpointTests(OrderWebFactory factory) : IClassFixture<OrderWebFactory>
{
    [Fact]
    public async Task GetOrder_UnknownId_ReturnsNotFound()
    {
        HttpClient client = factory.CreateClient();

        HttpResponseMessage response = await client.GetAsync("/orders/999", TestContext.Current.CancellationToken);

        Assert.Equal(HttpStatusCode.NotFound, response.StatusCode);
    }
}
```

- `TEntryPoint` is the app's `Program`. `ASP.NET Core 10` and later generate `public partial class Program`; on 6 to 9 add
  it yourself or grant `InternalsVisibleTo`.
- Replace outbound boundaries (email, payments, external HTTP) in `ConfigureTestServices`, which runs after the app's
  registrations; do not mock the app's own services.
- Config overrides: `ConfigureAppConfiguration` (after the app is built) or, on `ASP.NET Core 11`, the early
  `ConfigureWebApplicationBuilder` hook ([aspnetcore/testing.md](aspnetcore/testing.md#configuration-overrides)).
- Authenticated endpoints: a test authentication handler, not real tokens
  ([aspnetcore/testing.md](aspnetcore/testing.md#test-authentication)). Databases: a container
  ([E](#e-testcontainers-for-a-real-database)) over the EF Core in-memory provider.
- Assert status, headers and a deserialized body (and the `ProblemDetails` shape for errors), not whole strings.

## E. Testcontainers for a real database

Testcontainers for .NET is third party and needs a Docker-compatible engine. Packages: `Testcontainers.PostgreSql` or
`Testcontainers.MsSql` (one module per database; they bring the core library) and `Testcontainers.XunitV3` for xUnit v3
(`Testcontainers.Xunit` targets xUnit v2).

```csharp
public static class ContainerEngine
{
    private static readonly ConcurrentDictionary<string, Lazy<Task<string?>>> s_probes = new();

    // null when an engine answers; otherwise the first failed observation. Runs once per process and DOCKER_HOST.
    public static Task<string?> ProbeAsync()
    {
        string key = Environment.GetEnvironmentVariable("DOCKER_HOST") ?? "(default)";
        return s_probes.GetOrAdd(key, _ => new Lazy<Task<string?>>(ProbeCoreAsync)).Value;
    }

    private static async Task<string?> ProbeCoreAsync()
    {
        ProcessStartInfo info = new("docker", "info --format {{.ServerVersion}}")
        {
            RedirectStandardOutput = true,
            RedirectStandardError = true,
        };
        try
        {
            using Process process = Process.Start(info)!;
            using CancellationTokenSource limit = new(TimeSpan.FromSeconds(10));
            try
            {
                Task<string> error = process.StandardError.ReadToEndAsync(limit.Token);
                await process.StandardOutput.ReadToEndAsync(limit.Token);
                await process.WaitForExitAsync(limit.Token);
                return process.ExitCode == 0 ? null : $"docker info exited with {process.ExitCode}: {(await error).Trim()}";
            }
            catch (OperationCanceledException)
            {
                process.Kill(entireProcessTree: true);
                return "docker info did not answer within 10 seconds";
            }
        }
        catch (Win32Exception ex)
        {
            return $"docker CLI not found: {ex.Message}";
        }
    }
}

public sealed class PostgresFixture : IAsyncLifetime
{
    private PostgreSqlContainer? _container;
    private string? _skipReason;

    public string ConnectionString => _container!.GetConnectionString();

    public async ValueTask InitializeAsync()
    {
        _skipReason = await ContainerEngine.ProbeAsync();
        if (_skipReason is null)
        {
            // Pin the tag to the major version production runs. Build() needs a reachable engine, so it runs after the probe.
            _container = new PostgreSqlBuilder("postgres:15.1").Build();
            await _container.StartAsync();   // an engine answered: a failure here is a defect and fails every test
        }
    }

    // Assert.Skip counts only inside a test; thrown from InitializeAsync it is reported as a fixture failure.
    public void SkipWhenNoEngine()
    {
        Assert.SkipWhen(_skipReason is not null, $"No container engine: {_skipReason}");
    }

    public ValueTask DisposeAsync()
    {
        return _container?.DisposeAsync() ?? ValueTask.CompletedTask;
    }
}

[Trait("Category", "Integration")]
public sealed class OrderRepositoryTests(PostgresFixture postgres) : IClassFixture<PostgresFixture>
{
    [Fact]
    public async Task SaveAsync_NewOrder_CanBeReadBack()
    {
        postgres.SkipWhenNoEngine();
        DbContextOptions<OrdersDbContext> options = new DbContextOptionsBuilder<OrdersDbContext>()
            .UseNpgsql(postgres.ConnectionString)
            .Options;
        await using OrdersDbContext context = new(options);
        await context.Database.EnsureCreatedAsync(TestContext.Current.CancellationToken);

        context.Orders.Add(new Order { Id = "o-1", Status = OrderStatus.Open });
        await context.SaveChangesAsync(TestContext.Current.CancellationToken);

        Assert.Equal(1, await context.Orders.CountAsync(TestContext.Current.CancellationToken));
    }
}
```

- One container per class (`IClassFixture`) or per run (a collection fixture shared by several classes), never per test:
  startup takes seconds. Reset data between tests by deleting rows (the third-party Respawn library automates it) or by
  rolling back a transaction per test.
- `Testcontainers.XunitV3` also ships `ContainerFixture<TBuilder,TContainer>` and `ContainerTest<TBuilder,TContainer>` if
  you prefer them to a hand-written `IAsyncLifetime`.
- Use real migrations (`MigrateAsync`) when the schema matters ([efcore/performance-and-testing.md](efcore/performance-and-testing.md)).
  Feed the connection string to a `WebApplicationFactory` through `ConfigureAppConfiguration` for end-to-end tests.
- Tag these tests so the default run stays fast and offline: `dotnet test --filter-not-trait "Category=Integration"`; run
  them where a container engine exists with `--filter-trait "Category=Integration"`.
- Probe the engine once per process (cached per `DOCKER_HOST`), with a short limit, and never let the probe throw: it
  returns the first failed observation as the skip reason, naming the engine endpoint it tried (the `DOCKER_HOST`
  value or the default socket), so the reader knows which setting to change without rerunning. When no engine answers,
  skip; when an engine answers but the container fails to start, fail: that is a real defect, not a missing
  prerequisite. Apply the same rule to every optional prerequisite (a CLI, a device, a privileged runtime): skip on the
  first failed observation, naming it. In CI, run `docker info` as its own step before the integration tests, so a
  broken runner fails early and loudly instead of skipping everything.
- xUnit v3 wraps any exception from a fixture's constructor or `InitializeAsync` as "Class fixture type … threw in
  InitializeAsync", so `Assert.Skip` there fails every test in the class instead of skipping it. Record the reason in
  the fixture and call `Assert.Skip`/`Assert.SkipWhen` from a member the test invokes first, as above.
- Testcontainers' `Build()` throws `DockerUnavailableException` when it finds no engine; build containers after the
  probe, not in a field initializer.
- Publish container ports without a fixed host port (`WithPortBinding(5432, assignRandomHostPort: true)`) and read the
  mapped port back with `GetMappedPublicPort(5432)`; the PostgreSQL module already does. A fixed host port collides with
  parallel runs and other local services.
- Create a bind mount's host source before the container starts. The Docker CLI's `-v` silently creates a missing
  source as an empty directory on the engine's host, and `--mount` fails with `bind source path does not exist`;
  neither gives the test the files it expected.
- Check readiness inside the container (`UntilInternalTcpPortIsAvailable`, `UntilCommandIsCompleted`, a log message or
  a health check), not with a TCP connect from the host: an external port answers as soon as the host-side proxy is
  mapped, before the service listens.
- Engine settings: `TESTCONTAINERS_HOST_OVERRIDE` (properties key `host.override`, "the host that exposes Docker's
  ports") tells Testcontainers where the mapped ports are. Set it in the environment or `~/.testcontainers.properties`,
  never in test code: it describes the machine, not the test. Symptom when the resolved host is wrong:
  `ResourceReaperException: Initialization has been cancelled.` on the first container start, because Testcontainers
  could not reach the resource reaper's mapped port within the initialization timeout. With Rancher Desktop, its own
  page sets the override to `rdctl info --field ip-address` on macOS and Linux, and needs no variables in a WSL2
  distribution with Rancher's WSL integration enabled; set it there only when that symptom appears. Rancher Desktop
  also needs the `moby` (dockerd) engine, since `containerd` has no Docker API. Disabling the resource reaper
  (`TESTCONTAINERS_RYUK_DISABLED`) is not a fix for connection errors: the resolved host is used for every mapped port,
  so the next failure is the first connection to the service itself (for example the database driver's connect error
  to the same wrong address), and disabled reaping leaves containers behind. Testcontainers labels every container it
  creates `org.testcontainers=true` (and `org.testcontainers.lang=dotnet`), so
  `docker ps -aq --filter label=org.testcontainers=true` lists the leftovers for `docker rm -f`. `docker container prune`
  is no substitute: it removes every stopped container on the machine and misses the ones still running.

## F. Code coverage

Under MTP use the Microsoft extension. Package: `Microsoft.Testing.Extensions.CodeCoverage`. When
`Microsoft.Testing.Platform.MSBuild` is active (default for the xUnit v3, MSTest and NUnit runners), installing the package
registers it; no code change is needed.

```bash
dotnet add test/Orders.Tests package Microsoft.Testing.Extensions.CodeCoverage
dotnet test --coverage --coverage-output-format cobertura
dotnet test --results-directory-layout per-module --coverage --coverage-output-format cobertura --coverage-output orders.xml   # .NET 11 SDK
```

- Options: `--coverage`, `--coverage-output-format` (`coverage` default, `xml`, `cobertura`), `--coverage-output` (relative
  paths resolve from the test results directory), `--coverage-settings` (XML include and exclude rules).
- In a multi-project run omit `--coverage-output` so each project gets a unique file; one fixed name in the flat layout is
  overwritten without a warning.
- Keep the extension and the platform on the same line (extension 18.1.x pairs with MTP 2.0.x, 18.0.x with 1.8.x). The
  package ships under Microsoft's closed-source, free-to-use .NET library license.
- Test assemblies are excluded by default; exclude generated code with `[ExcludeFromCodeCoverage]` or settings filters.
- Coverlet's classic collector is not supported on MTP; the native alternative is `coverlet.MTP` with `--coverlet` and
  `--coverlet-output-format` (`json`, `lcov`, `opencover`, `cobertura`, `teamcity`).
- Legacy VSTest-mode runs (SDK 9 or earlier) need the separator: `dotnet test -- --coverage`. Collectors that publish
  thresholds make a failed threshold exit with code 14 (MTP 2.4 and later); `--ignore-exit-code 14` suppresses it.

## G. Logging assertions with FakeLogger

Package: `Microsoft.Extensions.Diagnostics.Testing` (namespace `Microsoft.Extensions.Logging.Testing`). It captures log
records in memory. Use `NullLogger<T>.Instance` when a test does not care about logs.

```csharp
[Fact]
public async Task ChargeAsync_GatewayDeclines_LogsWarningWithOrderId()
{
    FakeLogCollector collector = new();
    FakeLogger<PaymentProcessor> logger = new(collector);
    IPaymentGateway gateway = Substitute.For<IPaymentGateway>();
    gateway.ChargeAsync("o-1", Arg.Any<CancellationToken>()).Returns(PaymentResult.Declined);
    PaymentProcessor sut = new(gateway, logger);

    await sut.ChargeAsync("o-1", TestContext.Current.CancellationToken);

    FakeLogRecord record = Assert.Single(collector.GetSnapshot());
    Assert.Equal(LogLevel.Warning, record.Level);
    Assert.Equal("o-1", record.GetStructuredStateValue("OrderId"));
}
```

- Through DI: `services.AddFakeLogging()` (or `AddLogging(b => b.AddFakeLogging())`), then
  `provider.GetFakeLogCollector()`; in a `WebApplicationFactory` call it in `ConfigureTestServices` and read
  `factory.Services.GetFakeLogCollector()`.
- `FakeLogCollector`: `GetSnapshot()` (pass `true` to clear), `Clear()`, `Count`, `LatestRecord`, `GetLogsAsync(...)`.
  `FakeLogRecord`: `Level`, `Id`, `Message`, `Exception`, `Category`, `Scopes`, `StructuredState`, `Timestamp`,
  `GetStructuredStateValue(name)`.
- Assert level, event id and structured values, not the formatted text. Event ids from `[LoggerMessage]` make stable
  assertions ([runtime/logging-diagnostics-telemetry.md](runtime/logging-diagnostics-telemetry.md#loggermessage-source-generator)).
- Assert logs only when logging is the behavior (security events, audit entries)
  ([style/testing.md](style/testing.md#one-behaviour-per-test)).

## H. Test Native AOT compatibility

Unit tests run on the JIT and prove nothing about AOT. Add a smoke executable that references the library, publish it with
`PublishAot`, run the binary, and fail on a non-zero exit code. Full variant with the `Program` sample:
[aot/aot-friendly-patterns.md](aot/aot-friendly-patterns.md#testing-aot-compatibility).

```xml
<!-- test/AotSmoke/AotSmoke.csproj: OutputType Exe, plus -->
<PropertyGroup>
  <PublishAot>true</PublishAot>
  <TrimmerSingleWarn>false</TrimmerSingleWarn>
  <TreatWarningsAsErrors>true</TreatWarningsAsErrors>
</PropertyGroup>
<ItemGroup>
  <ProjectReference Include="..\..\src\Orders\Orders.csproj" />
  <TrimmerRootAssembly Include="Orders" />
</ItemGroup>
```

Commands for the user or CI (`Main` returns 0 after a serialization round trip, non-zero on a mismatch or exception):

```bash
dotnet publish test/AotSmoke -r linux-x64 -c Release -o artifacts/aot-smoke
./artifacts/aot-smoke/AotSmoke; echo "exit code: $?"
```

- Publishing reports the real trim and AOT warnings (`IL2026`, `IL3050` and friends); `TreatWarningsAsErrors` fails the
  build on them. Fix them with [aot/trimming-annotations-and-warnings.md](aot/trimming-annotations-and-warnings.md).
- Exercise every JSON path, DI registration and configuration binding the app uses; reflection failures appear only when
  that code runs. Test each TFM that supports AOT: warnings can differ per target.
- Prerequisites per OS: [aot/overview-and-setup.md](aot/overview-and-setup.md#prerequisites); libraries also set
  `IsAotCompatible` ([aot/overview-and-setup.md](aot/overview-and-setup.md#libraries-isaotcompatible)).
- Web apps: publish the real host (`WebApplication.CreateSlimBuilder`), start it, call a health and a JSON endpoint, then
  stop it by the recorded process id ([aot/aspnetcore-and-hosting-aot.md](aot/aspnetcore-and-hosting-aot.md)).
- Keep APIs that defeat AOT or determinism out of production code at build time: the `Microsoft.CodeAnalysis.BannedApiAnalyzers`
  package with a `BannedSymbols.txt` of documentation ids, one per line with an optional `;reason` (for example
  `P:System.DateTime.Now;Use TimeProvider`, `M:System.Type.GetType(System.String)`), reports every use as a warning. Where an analyzer does not fit (a rule about folders or file contents), a unit test that scans
  the project's source files for the banned pattern and lists every hit with its path does the same job. Give that test
  a negative control: assert that each pattern matches a known offending sample, so a broken pattern or a wrong scan
  root cannot pass by finding nothing.

## CI order of operations

Restore with `--locked-mode`, build once in Release, run unit tests with `--no-build` and
`--filter-not-trait "Category=Integration"`, run container tests in their own job, keep coverage and TRX as artifacts,
run the AOT smoke job, pack last.

## Sources

- [xUnit.net v3: Microsoft.Testing.Platform](https://xunit.net/docs/getting-started/v3/microsoft-testing-platform)
- [xUnit.net v3: getting started](https://xunit.net/docs/getting-started/v3/getting-started)
- [Testing with dotnet test](https://learn.microsoft.com/en-us/dotnet/core/testing/unit-testing-with-dotnet-test)
- [Microsoft.Testing.Platform overview](https://learn.microsoft.com/en-us/dotnet/core/testing/microsoft-testing-platform-intro)
- [Migrate from VSTest to Microsoft.Testing.Platform](https://learn.microsoft.com/en-us/dotnet/core/testing/migrating-vstest-microsoft-testing-platform)
- [Microsoft.Testing.Platform code coverage](https://learn.microsoft.com/en-us/dotnet/core/testing/microsoft-testing-platform-code-coverage)
- [Testing with FakeTimeProvider](https://learn.microsoft.com/en-us/dotnet/core/extensions/timeprovider-testing)
- [FakeLogCollector class](https://learn.microsoft.com/en-us/dotnet/api/microsoft.extensions.logging.testing.fakelogcollector)
- [FakeLogger&lt;T&gt; class](https://learn.microsoft.com/en-us/dotnet/api/microsoft.extensions.logging.testing.fakelogger-1)
- [Integration tests in ASP.NET Core](https://learn.microsoft.com/en-us/aspnet/core/test/integration-tests)
- [Testcontainers for .NET: PostgreSQL module](https://dotnet.testcontainers.org/modules/postgres/)
- [Testcontainers for .NET: xUnit.net](https://dotnet.testcontainers.org/test_frameworks/xunit_net/)
- [Native AOT deployment](https://learn.microsoft.com/en-us/dotnet/core/deploying/native-aot/)
- [BannedApiAnalyzers (BannedSymbols.txt format)](https://github.com/dotnet/roslyn-analyzers/blob/main/src/Microsoft.CodeAnalysis.BannedApiAnalyzers/BannedApiAnalyzers.Help.md)
- [Testcontainers for .NET: custom configuration](https://dotnet.testcontainers.org/custom_configuration/)
- [Testcontainers for .NET: resource reaper](https://dotnet.testcontainers.org/api/resource_reaper/)
- [Rancher Desktop: using Testcontainers](https://docs.rancherdesktop.io/how-to-guides/using-testcontainers/)
- [Testcontainers for .NET: create a container (random host ports)](https://dotnet.testcontainers.org/api/create_docker_container/)
- [Testcontainers for .NET: wait strategies](https://dotnet.testcontainers.org/api/wait_strategies/)
- [Testcontainers PostgreSqlBuilder source (random host port)](https://github.com/testcontainers/testcontainers-dotnet/blob/develop/src/Testcontainers.PostgreSql/PostgreSqlBuilder.cs)
- [Testcontainers IWaitForContainerOS source (UntilCommandIsCompleted, UntilInternalTcpPortIsAvailable)](https://github.com/testcontainers/testcontainers-dotnet/blob/develop/src/Testcontainers/Configurations/WaitStrategies/IWaitForContainerOS.cs)
- [Testcontainers ResourceReaper source (ResourceReaperException)](https://github.com/testcontainers/testcontainers-dotnet/blob/develop/src/Testcontainers/Containers/ResourceReaper.cs)
- [Testcontainers AbstractBuilder source (DockerUnavailableException from Build)](https://github.com/testcontainers/testcontainers-dotnet/blob/develop/src/Testcontainers/Builders/AbstractBuilder%604.cs)
- [Testcontainers DefaultLabels source (org.testcontainers labels)](https://github.com/testcontainers/testcontainers-dotnet/blob/develop/src/Testcontainers/Clients/DefaultLabels.cs)
- [Docker: bind mounts (missing source with -v and --mount)](https://docs.docker.com/engine/storage/bind-mounts/)
- [xUnit.net v3 fixture mapping source (fixture exceptions wrapped)](https://github.com/xunit/xunit/blob/main/src/xunit.v3.core/Utility/FixtureMappingManager_reflection.cs)
- [xUnit.net assertions source (Assert.Skip, SkipUnless, SkipWhen)](https://github.com/xunit/assert.xunit/blob/main/SkipAsserts.cs)
- [xUnit.net v3 dynamic skip handling source](https://github.com/xunit/xunit/blob/main/src/xunit.v3.core/Runners/Core/CoreTestRunnerContext.cs)

Verified against .NET SDK 11.0.100 documentation (C# 15, .NET 11) on 2026-12-02.
