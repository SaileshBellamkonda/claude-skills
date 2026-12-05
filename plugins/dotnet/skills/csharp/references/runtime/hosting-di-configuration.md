# Generic Host, Dependency Injection, Options and Configuration

Host builders, hosted services, DI lifetimes and keyed services, the Options pattern with validation, and configuration providers and binding.
Applies to: .NET 5–11

## Contents

- [Generic Host](#generic-host)
- [Hosted services](#hosted-services)
- [Dependency injection](#dependency-injection)
- [Keyed services](#keyed-services)
- [DI pitfalls](#di-pitfalls)
- [Options pattern](#options-pattern)
- [Options validation](#options-validation)
- [Configuration](#configuration)
- [Binding and source generation](#binding-and-source-generation)
- [Secrets](#secrets)
- [Additions by release](#additions-by-release)
- [Sources](#sources)

## Generic Host

Package `Microsoft.Extensions.Hosting`. Use `Host.CreateApplicationBuilder` (`HostApplicationBuilder`, `.NET 7`) for new code; `Host.CreateDefaultBuilder` (`IHostBuilder`, callback style) is for existing code and libraries that need it. ASP.NET Core's `WebApplicationBuilder` is covered in [../aspnetcore/hosting-middleware-routing.md](../aspnetcore/hosting-middleware-routing.md).

```csharp
HostApplicationBuilder builder = Host.CreateApplicationBuilder(args);
builder.Services.AddHostedService<Worker>();
builder.Services.AddSingleton<IClock, SystemClock>();

using IHost host = builder.Build();
await host.RunAsync();
```

What the default builder wires up:

- Content root = current directory; host settings from `DOTNET_`-prefixed environment variables and command-line arguments.
- App configuration (low to high precedence): `appsettings.json`, `appsettings.{Environment}.json`, user secrets (Development only), environment variables, command-line arguments.
- Logging providers: Console, Debug, EventSource, and EventLog on Windows.
- In the `Development` environment: scope validation and `ValidateOnBuild` are enabled.
- Registered services: `IHostApplicationLifetime`, `IHostLifetime`, `IHostEnvironment`.

Shutdown: `ConsoleLifetime` handles SIGINT, SIGQUIT and SIGTERM and triggers a graceful stop. To stop from code call `IHostApplicationLifetime.StopApplication()`, not `Environment.Exit` (which skips `finally` blocks and hosted-service shutdown). `HostOptions.ShutdownTimeout` bounds graceful stop (default 30 seconds).

Lifecycle order: `StartingAsync` → `StartAsync` → `StartedAsync` → `ApplicationStarted`; on stop: `ApplicationStopping` → `StoppingAsync` → `StopAsync` → `StoppedAsync` → `ApplicationStopped`.

## Hosted services

| Type | Use |
|---|---|
| `IHostedService` | Start and stop hooks only |
| `BackgroundService` | Long-running loop in `ExecuteAsync(CancellationToken)` |
| `IHostedLifecycleService` `.NET 8` | Adds `StartingAsync`, `StartedAsync`, `StoppingAsync`, `StoppedAsync` around the classic hooks |

```csharp
public sealed class QueueWorker(
    IServiceScopeFactory scopeFactory,
    ILogger<QueueWorker> logger) : BackgroundService
{
    protected override async Task ExecuteAsync(CancellationToken stoppingToken)
    {
        using PeriodicTimer timer = new(TimeSpan.FromSeconds(5));
        while (await timer.WaitForNextTickAsync(stoppingToken).ConfigureAwait(false))
        {
            try
            {
                await using AsyncServiceScope scope = scopeFactory.CreateAsyncScope();
                IJobRunner runner = scope.ServiceProvider.GetRequiredService<IJobRunner>();
                await runner.RunAsync(stoppingToken).ConfigureAwait(false);
            }
            catch (Exception ex) when (ex is not OperationCanceledException)
            {
                logger.LogError(ex, "Job iteration failed");   // keep the loop alive
            }
        }
    }
}
```

- Exception behavior (since `.NET 6`): an unhandled exception from `ExecuteAsync` is logged and stops the host (`BackgroundServiceExceptionBehavior.StopHost`, the default). Opt out with `services.Configure<HostOptions>(o => o.BackgroundServiceExceptionBehavior = BackgroundServiceExceptionBehavior.Ignore);` only if the service handles its own failures. Catch per iteration, as above, to keep a loop alive.
- Startup blocking: before `.NET 10` the code before the first `await` in `ExecuteAsync` ran on the startup thread and delayed other services. From `.NET 10` the whole method runs as a background task. Do synchronous setup in the constructor, in `IHostedLifecycleService`, or in a plain `IHostedService`.
- Hosted services are singletons: inject `IServiceScopeFactory` and create a scope per unit of work to use scoped services (DbContext and similar).
- Honor `stoppingToken` in every awaited call; the host waits up to `ShutdownTimeout` for `StopAsync`.
- Register with `AddHostedService<T>()`; register a service as both a singleton and a hosted service by registering the singleton first and then `AddHostedService(sp => sp.GetRequiredService<T>())`.
- Timers and `PeriodicTimer`: [async-threading-time.md](async-threading-time.md). Native AOT constraints for hosting: [../aot/aspnetcore-and-hosting-aot.md](../aot/aspnetcore-and-hosting-aot.md).

## Dependency injection

Built-in container: `Microsoft.Extensions.DependencyInjection` (`IServiceCollection`, `IServiceProvider`).

| Lifetime | Instance per | Disposed |
|---|---|---|
| Transient | resolution | end of the owning scope (root scope: at shutdown) |
| Scoped | scope (a web request, or `CreateScope`) | end of scope |
| Singleton | container | container disposal |

```csharp
services.AddSingleton<IClock, SystemClock>();
services.AddScoped<IOrderService, OrderService>();
services.AddTransient<IValidator, OrderValidator>();
services.AddSingleton<IConnectionPool>(static (IServiceProvider sp) =>
    new ConnectionPool(sp.GetRequiredService<IOptions<PoolOptions>>().Value));   // factory registration
services.TryAddSingleton<IClock, SystemClock>();           // skip if already registered
services.TryAddEnumerable(ServiceDescriptor.Singleton<IHandler, AuditHandler>());   // multi-registration, no duplicates
```

- Never inject `IConfiguration` into a service; bind a section and take `IOptions<T>`, `IOptionsSnapshot<T>` or
  `IOptionsMonitor<T>` (see [options](#options-pattern)). Reading `IConfiguration` belongs to composition time only.

- Prefer constructor injection with primary constructors (C# 12); expose dependencies as `IFoo`, not concrete types.
- Factory delegates must be fast, synchronous and side-effect free; never block on a `Task` inside one (deadlock risk). The container does not support async resolution.
- `IServiceScopeFactory.CreateScope()` / `CreateAsyncScope()` (`.NET 6`) for work outside a request. Dispose scopes with `using` or `await using`.
- `ActivatorUtilities.CreateInstance<T>(serviceProvider, extraArgs)` builds a type that mixes container services and explicit arguments; `[ActivatorUtilitiesConstructor]` marks the constructor to use and is always honored since `.NET 9`.
- Resolve enumerables with `IEnumerable<T>` (last registration wins for a single `T`).
- Replacement containers (Autofac and similar) only when you need property injection, child containers, convention registration or custom lifetimes.

### Validation

```csharp
builder.Host.UseDefaultServiceProvider(static (ServiceProviderOptions options) =>
{
    options.ValidateScopes = true;    // catches singleton -> scoped captive dependencies
    options.ValidateOnBuild = true;   // catches missing registrations at Build()
});
```

Both are on by default only in `Development`; turn them on in tests and CI so production surprises surface early. For a manually built provider: `services.BuildServiceProvider(new ServiceProviderOptions { ValidateScopes = true, ValidateOnBuild = true })`. `ValidateOnBuild` cannot check keyed `AnyKey` registrations or open generics fully.

## Keyed services

`.NET 8`. Register several implementations of one service type under keys.

```csharp
services.AddKeyedSingleton<ICache, BigCache>("big");
services.AddKeyedSingleton<ICache, SmallCache>("small");

public sealed class Report([FromKeyedServices("big")] ICache cache) { }

ICache small = provider.GetRequiredKeyedService<ICache>("small");
```

- Registration: `AddKeyedSingleton`, `AddKeyedScoped`, `AddKeyedTransient`; lookup: `GetKeyedService`, `GetRequiredKeyedService`, `IKeyedServiceProvider`.
- Library registration methods for clients that exist once per tenant, region or remote system take the service key as a
  parameter and use `TryAddKeyedSingleton` / `TryAddKeyedScoped` / `TryAddKeyedTransient`, so a second call with the same
  key keeps the first registration and the host can pre-register its own.
- `[FromKeyedServices(key)]` binds a constructor or minimal-API parameter; `[ServiceKey]` injects the key used to resolve the service into the factory or constructor.
- `KeyedService.AnyKey` registers a service for every key (used by keyed `HttpClient`, see [networking-http.md](networking-http.md)); a typo then silently resolves a wrong instance.
- Keys are compared with `Equals`; use constants or enums, not magic strings spread across files.

## DI pitfalls

- Captive dependency: a singleton holding a scoped or transient service keeps it forever. Fix the lifetime, or inject `IServiceScopeFactory` and resolve per call.
- Scoped service resolved from the root provider silently becomes a singleton. Always resolve from a created scope.
- Service locator: avoid injecting `IServiceProvider` to call `GetService` in business code; limit it to factories, hosted services and middleware plumbing.
- Disposable transients resolved from the root provider leak until shutdown. Use a factory or a scope.
- The container disposes what it creates; it does not dispose instances you register with `AddSingleton(instance)`, and you must never dispose services you resolved.
- `BuildServiceProvider()` while configuring services creates a second container with duplicate singletons; use the `Func<IServiceProvider, T>` overloads or `IConfigureOptions<T>` instead.
- Thread safety: resolution is thread safe; the resolved singleton instance must be thread safe itself.
- Do not register data or per-request state as services; configuration belongs in options.
- Performance: resolution of singletons is cheap, transients and scoped services allocate per resolve; avoid resolving from `IServiceProvider` in hot loops, cache the resolved singleton, and keep constructors free of I/O. `ValidateOnBuild` adds startup cost, so restrict it to Development, tests and CI. The source-generated configuration binder and `[OptionsValidator]` avoid reflection at startup and in AOT.

## Options pattern

Typed access to a configuration section. The options class must be non-abstract with a public parameterless constructor (or a single public parameterized constructor for binding) and public settable properties (fields are not bound).

| Interface | Lifetime | Reloads | Named | Inject into |
|---|---|---|---|---|
| `IOptions<T>` | singleton | no | no | any lifetime |
| `IOptionsSnapshot<T>` | scoped | per scope | yes | scoped or transient only |
| `IOptionsMonitor<T>` | singleton | yes (`CurrentValue`, `OnChange`) | yes | any lifetime |

```csharp
public sealed class MailOptions
{
    public const string SECTION_NAME = "Mail";

    [Required]
    public string Host { get; set; } = string.Empty;

    [Range(1, 65535)]
    public int Port { get; set; } = 25;
}

services.AddOptions<MailOptions>()
    .Bind(builder.Configuration.GetSection(MailOptions.SECTION_NAME))
    .ValidateDataAnnotations()
    .ValidateOnStart();

public sealed class Mailer(IOptions<MailOptions> options)
{
    private readonly MailOptions _options = options.Value;
}
```

- Use `IOptionsMonitor<T>` in singletons that must see reloads; use `IOptions<T>` when a restart is acceptable.
- Reload notifications only work for file-based providers (JSON, INI, XML, key-per-file, user secrets). In containers and on network shares set `DOTNET_USE_POLLING_FILE_WATCHER=1` (polls every 4 seconds).
- Named options: `services.Configure<T>("name", section)` and `snapshot.Get("name")`; names are case sensitive; `ConfigureAll`/`PostConfigureAll` target every name.
- `PostConfigure<T>` runs after all `Configure<T>` calls; use it for overrides and normalization.
- Configure options from other services without building a provider: `AddOptions<T>().Configure<IFoo>((o, foo) => o.X = foo.Y)` (up to five dependencies).
- Bind constructor-based records with a single public constructor (`.NET 7`): options classes with `init`-only members and records work with the reflection binder; the generator differs ([below](#binding-and-source-generation)).

## Options validation

| Mechanism | Use |
|---|---|
| `ValidateDataAnnotations()` (`Microsoft.Extensions.Options.DataAnnotations`) | `[Required]`, `[Range]`, `[RegularExpression]` on properties |
| `Validate(Func<T, bool>, message)` | One-off rule |
| `IValidateOptions<T>` | Class with injected dependencies and complex rules; register with `TryAddEnumerable` |
| `ValidateOnStart()` `.NET 6` / `AddOptionsWithValidateOnStart<T>()` `.NET 8` | Fail at host start instead of first use |
| `[OptionsValidator]` source generator `.NET 8` | Compile-time validation, no reflection, trim and AOT safe |

```csharp
[OptionsValidator]
public sealed partial class MailOptionsValidator : IValidateOptions<MailOptions>
{
}

services.AddSingleton<IValidateOptions<MailOptions>, MailOptionsValidator>();
services.AddOptionsWithValidateOnStart<MailOptions>()
    .Bind(builder.Configuration.GetSection(MailOptions.SECTION_NAME));
```

- Without `ValidateOnStart`, validation runs on first `.Value` access and throws `OptionsValidationException` mid-request.
- DataAnnotations do not recurse by default: add `[ValidateObjectMembers]` on nested objects and `[ValidateEnumeratedItems]` on collections (both work with the generator).
- Build multi-error results with `ValidateOptionsResultBuilder` `.NET 8`.
- The reflection-based DataAnnotations path is not AOT-safe; prefer the generator (`ValidationContext` has an AOT-safe constructor taking `displayName` `.NET 10`). See [../aot/aot-friendly-patterns.md](../aot/aot-friendly-patterns.md).
- `.NET 11`: `OptionsBuilder<T>.Validate<TValidator>()` registers a DI-backed `IValidateOptions<T>`; `IAsyncValidateOptions<T>` (`ValidateAsync`, also source-generated) runs under `IAsyncStartupValidator`, and `IStartupValidator` is obsolete; async DataAnnotations validation (`AsyncValidationAttribute`, `IAsyncValidatableObject`, `Validator.TryValidateObjectAsync`).

## Configuration

`IConfiguration` is a read-only, flattened key/value view over providers; later providers override earlier ones. Hierarchy uses `:` (`Mail:Host`); in environment variables use `__` (`Mail__Host`). Arrays use indexes (`Hosts:0`).

Default precedence from `Host.CreateApplicationBuilder`, highest first:

1. Command-line arguments
2. Environment variables
3. User secrets (`Development` only)
4. `appsettings.{Environment}.json`
5. `appsettings.json`

```csharp
builder.Configuration.AddEnvironmentVariables(prefix: "MYAPP_");   // MYAPP_Mail__Host
builder.Configuration.AddJsonFile("features.json", optional: true, reloadOnChange: true);

string? host = builder.Configuration["Mail:Host"];
int port = builder.Configuration.GetValue<int>("Mail:Port", 25);
IConfigurationSection section = builder.Configuration.GetSection("Mail");
```

- Prefer binding to options over scattered `GetValue` calls; use `IConfiguration` directly only at composition time.
- Provider order is the precedence: add custom providers (Azure App Configuration, Key Vault) after the defaults to override them.
- Host (not app) configuration comes from `DOTNET_`-prefixed variables; ASP.NET Core adds `ASPNETCORE_`. `DOTNET_ENVIRONMENT` selects the environment name.
- Dictionary keys cannot contain `:`; use another delimiter and map it.
- `IReadOnlyList<T>` and `IReadOnlyDictionary<K,V>` properties are not bound; bind a `List<T>` and expose a read-only view.
- Binding onto an existing collection or array property appends to its default items instead of replacing them; initialize collection properties empty, or bind into a fresh instance.

## Binding and source generation

The default binder uses reflection. The configuration binding generator rewrites `Bind`, `Get<T>` and `Configure<T>(section)` calls at compile time.

```xml
<PropertyGroup>
  <EnableConfigurationBindingGenerator>true</EnableConfigurationBindingGenerator>
</PropertyGroup>
```

- `.NET 8`: opt in with the property above; no source changes are needed. With `PublishAot` (or other AOT warnings) on and the property `false`, the reflection binder raises IL2026.
- The generated binder does not apply `TypeConverter` conversions for custom types; the reflection binder does.
- Options classes bound by the generator use `{ get; set; }` properties. On a type created through its parameterless
  constructor, a `required` member breaks the build (CS9035 inside the generated `BindingExtensions.g.cs`) and an
  `init` accessor is silently never bound; the reflection binder sets both. `required`/`init` work only through a
  single public parameterized constructor, which `IOptions<T>` cannot create (it needs a parameterless one).
- Only types visible to the call site are generated; binding through `object` or `Type` at runtime still needs reflection.
- `.NET 11`: `[ConfigurationIgnore]` excludes a property from binding; binding an empty array to a constructor parameter no longer throws.
- Trim and AOT guidance: [../aot/trimming-annotations-and-warnings.md](../aot/trimming-annotations-and-warnings.md).

## Secrets

- Never commit secrets; keep them out of `appsettings.json`, source and container images.
- Development: `dotnet user-secrets init` then `dotnet user-secrets set "Mail:Password" "value"`. Stored unencrypted in the user profile and loaded only in `Development`; it is a convenience, not a vault.
- Production: environment variables injected by the platform, or a secret store (Azure Key Vault, AWS Secrets Manager) through its configuration provider and managed identity.
- Never log options objects that contain secrets; see [logging-diagnostics-telemetry.md](logging-diagnostics-telemetry.md) for redaction and [../style/security.md](../style/security.md).

## Additions by release

| Release | Hosting, DI, options, configuration |
|---|---|
| .NET 6 | `BackgroundServiceExceptionBehavior.StopHost` default, `ValidateOnStart`, `CreateAsyncScope` |
| .NET 7 | `Host.CreateApplicationBuilder`, binding to single-constructor types |
| .NET 8 | Keyed services, `IHostedLifecycleService`, `[OptionsValidator]`, `AddOptionsWithValidateOnStart`, `EnableConfigurationBindingGenerator`, `ValidateOptionsResultBuilder` |
| .NET 9 | `[ActivatorUtilitiesConstructor]` always honored, keyed `HttpClient` |
| .NET 10 | `BackgroundService` runs all of `ExecuteAsync` in the background, AOT-safe `ValidationContext` constructor |
| .NET 11 | `[ConfigurationIgnore]`, `Validate<TValidator>()`, `IAsyncStartupValidator`, async DataAnnotations, `ChangeToken.OnChange` with `Func<Task>` overloads; behavioral breaks: `IHost.RunAsync` and `StopAsync` throw when a `BackgroundService` fails, DI scope disposal aggregates exceptions, empty strings in chained configuration override earlier providers |

## Sources

- [TryAddKeyedSingleton and the other TryAddKeyed methods](https://learn.microsoft.com/en-us/dotnet/api/microsoft.extensions.dependencyinjection.extensions.servicecollectiondescriptorextensions.tryaddkeyedsingleton)
- [.NET Generic Host](https://learn.microsoft.com/en-us/dotnet/core/extensions/generic-host)
- [Dependency injection guidelines](https://learn.microsoft.com/en-us/dotnet/core/extensions/dependency-injection/guidelines)
- [Options pattern](https://learn.microsoft.com/en-us/dotnet/core/extensions/options)
- [Configuration](https://learn.microsoft.com/en-us/dotnet/core/extensions/configuration)
- [What's new in .NET 8 runtime](https://learn.microsoft.com/en-us/dotnet/core/whats-new/dotnet-8/runtime)
- [What's new in .NET libraries for .NET 9](https://learn.microsoft.com/en-us/dotnet/core/whats-new/dotnet-9/libraries)
- [What's new in .NET libraries for .NET 11](https://learn.microsoft.com/en-us/dotnet/core/whats-new/dotnet-11/libraries)
- [BackgroundService ExecuteAsync breaking change (.NET 10)](https://learn.microsoft.com/en-us/dotnet/core/compatibility/extensions/10.0/backgroundservice-executeasync-task)
- [Configuration binding generator source: required and init-only properties](https://github.com/dotnet/runtime/blob/main/src/libraries/Microsoft.Extensions.Configuration.Binder/gen/Specs/Members/PropertySpec.cs)
- [Configuration binding generator source: instantiation and Initialize methods](https://github.com/dotnet/runtime/blob/main/src/libraries/Microsoft.Extensions.Configuration.Binder/gen/Emitter/CoreBindingHelpers.cs)
- [OptionsFactory source (Activator.CreateInstance)](https://github.com/dotnet/runtime/blob/main/src/libraries/Microsoft.Extensions.Options/src/OptionsFactory.cs)

Verified against .NET SDK 11.0.100 documentation (C# 15, .NET 11) on 2026-12-02.
