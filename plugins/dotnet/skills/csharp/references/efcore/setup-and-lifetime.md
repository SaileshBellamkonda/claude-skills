# DbContext setup, lifetime, resiliency and transactions

Designing a `DbContext`, registering it, choosing pooling or a factory, thread-safety rules, options, interceptors, saving, transactions and multi-tenancy.

Applies to: EF Core 6–11 (version tags inline)

## Contents

- [Design rules](#design-rules)
- [Registration: AddDbContext, pooling, factory](#registration-adddbcontext-pooling-factory)
- [Configuration and DbContextOptionsBuilder](#configuration-and-dbcontextoptionsbuilder)
- [Thread safety](#thread-safety)
- [Pooled context state](#pooled-context-state)
- [Interceptors](#interceptors)
- [Saving: SaveChanges vs SaveChangesAsync](#saving-savechanges-vs-savechangesasync)
- [Transactions](#transactions)
- [Connection resiliency](#connection-resiliency)
- [Multi-tenancy](#multi-tenancy)
- [Sensitive data logging](#sensitive-data-logging)
- [Performance notes](#performance-notes)
- [Pitfalls](#pitfalls)
- [Sources](#sources)

## Design rules

- One `DbContext` instance per unit of work: create, track, change, `SaveChanges`, dispose. The lifetime is short.
- Dispose the context; undisposed contexts leak unmanaged resources and event hooks.
- A `DbContext` is not thread-safe. Never share an instance across threads or parallel tasks.
- An `InvalidOperationException` thrown by EF Core can leave the context unusable: discard it, never retry on the same instance.
- Seal context classes; expose a public constructor taking `DbContextOptions<TContext>` (the generic form, so DI resolves the right options).
- Keep configuration out of the constructor body: use `OnModelCreating` for the model and the options builder for providers.

```csharp
public sealed class AppDbContext(DbContextOptions<AppDbContext> options) : DbContext(options)
{
    public DbSet<Order> Orders => Set<Order>();

    protected override void OnModelCreating(ModelBuilder modelBuilder)
    {
        modelBuilder.ApplyConfigurationsFromAssembly(typeof(AppDbContext).Assembly);
    }
}
```

- A context meant to be inherited needs a `protected` constructor taking the non-generic `DbContextOptions`; each concrete subclass
  passes its own `DbContextOptions<TSubclass>`.
- Do not register a `DbContext` as a singleton. Do not store entities or contexts in static fields.

## Registration: AddDbContext, pooling, factory

| API | Lifetime | Use when |
|---|---|---|
| `AddDbContext<T>` | Scoped (one per request) | Default for ASP.NET Core request handling |
| `AddDbContextPool<T>` | Pooled instances reused across scopes | High-throughput APIs with no per-request context state |
| `AddDbContextFactory<T>` (EF Core 5+) | Singleton factory (or `ServiceLifetime.Scoped`) | Blazor, background services, several units of work per scope, parallel work |
| `AddPooledDbContextFactory<T>` (EF Core 5+) | Singleton pooled factory | Factory use with pooling |

```csharp
string connectionString = builder.Configuration.GetConnectionString("Default")
    ?? throw new InvalidOperationException("Connection string 'Default' not found.");

builder.Services.AddDbContext<AppDbContext>(options =>
    options.UseNpgsql(connectionString, npgsql =>
    {
        npgsql.EnableRetryOnFailure();
        npgsql.CommandTimeout(30);
    }));
```

- Read connection strings from configuration or a secret store ([../runtime/hosting-di-configuration.md](../runtime/hosting-di-configuration.md)); never hard-code them.
- `UseSqlServer(...)` takes the same pattern: `sql => sql.EnableRetryOnFailure()`; `CommandTimeout` is on the provider options builder.
- Contexts created by a factory are not managed by DI: dispose each one (`await using`).

```csharp
public sealed class OrderPurgeService(IDbContextFactory<AppDbContext> contextFactory) : BackgroundService
{
    protected override async Task ExecuteAsync(CancellationToken stoppingToken)
    {
        while (!stoppingToken.IsCancellationRequested)
        {
            await using AppDbContext context = await contextFactory.CreateDbContextAsync(stoppingToken)
                .ConfigureAwait(false);
            await context.Orders
                .Where(o => o.IsArchived)
                .ExecuteDeleteAsync(stoppingToken)
                .ConfigureAwait(false);
            await Task.Delay(TimeSpan.FromMinutes(5), stoppingToken).ConfigureAwait(false);
        }
    }
}
```

- A hosted service is a singleton: it cannot take a scoped `DbContext`. Inject `IDbContextFactory<T>` (or `IServiceScopeFactory`) and create a context per iteration.
- Prefer a plain scoped `AddDbContext` unless you measured context construction cost; pooling brings state rules (below).

## Configuration and DbContextOptionsBuilder

| Option | Effect |
|---|---|
| `UseQueryTrackingBehavior` | Default tracking mode for queries, see [querying-and-tracking.md](querying-and-tracking.md) |
| `UseQuerySplittingBehavior` | Default single or split query mode (provider options builder) |
| `LogTo`, `UseLoggerFactory` | EF logging, see [performance-and-testing.md](performance-and-testing.md) |
| `EnableSensitiveDataLogging`, `EnableDetailedErrors` | Data in logs and exceptions; development only |
| `ConfigureWarnings` | Ignore, log or throw for specific events |
| `AddInterceptors` | Registers interceptors |
| `UseMemoryCache` | Replaces EF's internal memory cache |
| `EnableThreadSafetyChecks(false)` | Removes the concurrent-use detector; only after proving there are no concurrency bugs |
| `UseModel` | Uses a compiled model, see [migrations-and-deployment.md](migrations-and-deployment.md) |

- `OnConfiguring` always runs, even with `AddDbContext`; later configuration for conflicting options wins.
- `ConfigureDbContext<T>` (EF Core 9+) composes extra options before or after `AddDbContext`; later calls win for conflicting options.
  A second `Use*` provider call does not remove the first provider: remove the registration and re-add it to swap providers.
- `AddDbContext` also has an `(IServiceProvider, DbContextOptionsBuilder)` overload for options that need DI services.
- Logging and metrics wiring: [../runtime/logging-diagnostics-telemetry.md](../runtime/logging-diagnostics-telemetry.md).

## Thread safety

- EF Core does not support parallel operations on one context, including parallel async queries. Await each call immediately.
- Detected misuse throws `InvalidOperationException` ("A second operation started on this context..."); undetected misuse corrupts data.
- For parallel work, give each task its own context: a factory, or an `IServiceScopeFactory` scope per task.
- `AddDbContext` with `ServiceLifetime.Transient` also gives a new instance per injection.
- Blazor Server: the circuit is one long scope, so a scoped context lives as long as the circuit. Use a factory and create a context per operation.

```csharp
// Wrong: two operations on one context at the same time.
Task<List<Order>> orders = context.Orders.ToListAsync(cancellationToken);
Task<List<Customer>> customers = context.Customers.ToListAsync(cancellationToken);
await Task.WhenAll(orders, customers);

// Right: await in sequence, or use one context per task.
List<Order> ordersResult = await context.Orders.ToListAsync(cancellationToken).ConfigureAwait(false);
List<Customer> customersResult = await context.Customers.ToListAsync(cancellationToken).ConfigureAwait(false);
```

## Pooled context state

- A pooled context is effectively a singleton reused across requests. `OnConfiguring` runs once, so it cannot hold per-request state (for example a tenant id).
- EF resets its own state on return to the pool; it does not reset driver state. If you manually opened a `DbConnection`, restore it before disposing.
- Pooled contexts must not depend on scoped services in the constructor.
- For per-request state: register `AddPooledDbContextFactory<T>`, then register a scoped factory that gets a pooled context and sets the property (tenant id) before handing it out.
- `poolSize` defaults to 1024; beyond it EF creates unpooled instances. DbContext pooling is separate from ADO.NET connection pooling.
- Benchmark before adopting pooling: the docs' single-row benchmark showed about 2x for context setup cost on a local database.

## Interceptors

Interceptors observe, change or suppress EF operations; they are different from logging.

| Interface | Intercepts | Singleton |
|---|---|---|
| `IDbCommandInterceptor` | Creating and executing commands, failures | No |
| `IDbConnectionInterceptor` | Opening and closing connections | No |
| `IDbTransactionInterceptor` | Transactions and savepoints | No |
| `ISaveChangesInterceptor` | `SavingChanges`, `SavedChanges`, failures, concurrency | No |
| `IMaterializationInterceptor` | Creating and initializing entity instances | Yes |
| `IQueryExpressionInterceptor` | The LINQ expression tree before compilation | Yes |
| `IIdentityResolutionInterceptor` | Identity conflicts when tracking | Yes |

```csharp
public sealed class AuditInterceptor(TimeProvider timeProvider) : SaveChangesInterceptor
{
    public override ValueTask<InterceptionResult<int>> SavingChangesAsync(
        DbContextEventData eventData,
        InterceptionResult<int> result,
        CancellationToken cancellationToken = default)
    {
        Stamp(eventData.Context);
        return base.SavingChangesAsync(eventData, result, cancellationToken);
    }

    public override InterceptionResult<int> SavingChanges(DbContextEventData eventData, InterceptionResult<int> result)
    {
        Stamp(eventData.Context);
        return base.SavingChanges(eventData, result);
    }

    private void Stamp(DbContext? context)
    {
        if (context is null)
        {
            return;
        }

        DateTimeOffset now = timeProvider.GetUtcNow();
        foreach (EntityEntry<IAuditable> entry in context.ChangeTracker.Entries<IAuditable>())
        {
            if (entry.State == EntityState.Added)
            {
                entry.Entity.CreatedAt = now;
            }

            if (entry.State is EntityState.Added or EntityState.Modified)
            {
                entry.Entity.UpdatedAt = now;
            }
        }
    }
}

builder.Services.AddSingleton<AuditInterceptor>();
builder.Services.AddDbContext<AppDbContext>((serviceProvider, options) =>
    options.UseNpgsql(connectionString)
        .AddInterceptors(serviceProvider.GetRequiredService<AuditInterceptor>()));
```

- Override both the sync and async methods; tools and sync call sites use the sync path.
- Register each interceptor instance once even if it implements several interfaces; stateless instances can be shared across contexts.
- Use a diagnostic listener when you need events for every context in the process.

## Saving: SaveChanges vs SaveChangesAsync

- Use `SaveChangesAsync(cancellationToken)` in async code; never `.Result` or `.Wait()`; do not wrap sync calls in `Task.Run`.
- Do not mix sync and async database calls in one application: it invites thread-pool starvation.
- The token is passed to the provider, which may or may not honor it ([../language/async-and-iterators.md](../language/async-and-iterators.md)).
- All changes in one `SaveChanges` run in a transaction when the provider supports it; a failure rolls everything back.
- EF batches statements into one round trip; SQL Server defaults to at most 42 statements per batch.
- Async LINQ operators (`ToListAsync`, `SingleAsync`) live in the `Microsoft.EntityFrameworkCore` namespace.

```csharp
public async Task<Guid> PlaceOrderAsync(NewOrder request, CancellationToken cancellationToken = default)
{
    ArgumentNullException.ThrowIfNull(request);

    Order order = Order.Create(request);
    context.Orders.Add(order);
    await context.SaveChangesAsync(cancellationToken).ConfigureAwait(false);
    return order.Id;
}
```

## Transactions

- `SaveChanges` is already atomic. Add an explicit transaction only to group several saves, queries and raw commands.
- `Database.AutoTransactionBehavior`: `WhenNeeded` (default), `Always` (always opens a transaction, extra round trips), `Never` (partial commits possible; use with care).
- `ExecuteUpdate` and `ExecuteDelete` do not start a transaction and are not part of `SaveChanges`: group them in `BeginTransactionAsync` when they must be atomic.
- Savepoints: when a transaction is already open, `SaveChanges` creates a savepoint and rolls back to it on failure; `CreateSavepointAsync` and
  `RollbackToSavepointAsync` are available. Savepoints are not created on SQL Server connections with MARS enabled.

```csharp
await using IDbContextTransaction transaction = await context.Database
    .BeginTransactionAsync(cancellationToken)
    .ConfigureAwait(false);

context.Orders.Add(order);
await context.SaveChangesAsync(cancellationToken).ConfigureAwait(false);
await context.Database
    .ExecuteSqlAsync($"UPDATE stock SET quantity = quantity - {quantity} WHERE sku = {sku}", cancellationToken)
    .ConfigureAwait(false);

await transaction.CommitAsync(cancellationToken).ConfigureAwait(false);
```

- Disposing an uncommitted transaction rolls it back.
- With a retrying execution strategy, a user-started transaction must run inside the strategy delegate (next section).
- `TransactionScope` with async code needs `TransactionScopeAsyncFlowOption.Enabled`; it cannot commit or roll back asynchronously.
  Distributed transactions work only on Windows (.NET 7+).
- `Migrate` or `MigrateAsync` inside an explicit transaction throws (EF Core 9+).
- Share a transaction across contexts only on relational providers: share one `DbConnection` and call `UseTransactionAsync`.

## Connection resiliency

- `EnableRetryOnFailure()` (provider options builder) retries transient failures per query and per `SaveChangesAsync` call.
- Retry makes EF buffer the whole result set internally: large streaming queries lose their streaming benefit and use more memory.
- With retry enabled, `BeginTransactionAsync` outside the strategy throws `InvalidOperationException`. Wrap the unit of work:

```csharp
IExecutionStrategy strategy = context.Database.CreateExecutionStrategy();

await strategy.ExecuteAsync(async () =>
{
    await using AppDbContext inner = await contextFactory.CreateDbContextAsync(cancellationToken).ConfigureAwait(false);
    await using IDbContextTransaction transaction = await inner.Database
        .BeginTransactionAsync(cancellationToken)
        .ConfigureAwait(false);

    inner.Orders.Add(order);
    await inner.SaveChangesAsync(cancellationToken).ConfigureAwait(false);
    await transaction.CommitAsync(cancellationToken).ConfigureAwait(false);
}).ConfigureAwait(false);
```

- The delegate may run more than once: create the context inside it and keep it free of other side effects.
- A connection drop during `COMMIT` leaves the outcome unknown and the strategy retries as if it rolled back. Prefer client-generated keys
  (GUIDs) so a duplicate insert fails instead of duplicating, or use `ExecuteInTransactionAsync` with a `verifySucceeded` delegate.
- Custom strategies: provider `ExecutionStrategy(...)` option. Resilience for HTTP and other clients: [../runtime/caching-resilience.md](../runtime/caching-resilience.md).

## Multi-tenancy

| Approach | EF Core support |
|---|---|
| Tenant column (shared schema) | Global query filter on the tenant id |
| Database per tenant | Per-tenant connection string, set when the context is created |
| Schema per tenant | Not directly supported; avoid |

- Tenant column: capture the tenant id on the context and filter in `OnModelCreating`; see [modeling.md](modeling.md#query-filters). Also validate the tenant id on writes.
- Database per tenant: look up the connection string in `OnConfiguring` (or a scoped factory) from the current tenant. If a user can switch
  tenants inside one scope, resolve the context transiently so options are rebuilt.
- Blazor Server with a tenant-aware factory: register the factory as `ServiceLifetime.Scoped` so it can depend on the tenant service.
- Pooling and tenant state: use the scoped-factory pattern in [Pooled context state](#pooled-context-state).
- Determine the tenant from authenticated claims, never from a request value the client controls ([../security-owasp.md](../security-owasp.md)).

## Sensitive data logging

- `EnableSensitiveDataLogging()` writes parameter values and key values to logs and exceptions: development only, never production.
  Guard it: `if (builder.Environment.IsDevelopment()) { options.EnableSensitiveDataLogging(); }`.
- `EnableDetailedErrors()` adds try/catch around column reads for clearer materialization errors, at a small performance cost.
- EF Core 10+ redacts constants that EF inlines into SQL (for example `EF.Constant(roles)`) as `?` in logs unless sensitive logging is on.
- Never log connection strings or tokens; see [../style/security.md](../style/security.md) and [../security-owasp.md](../security-owasp.md).

## Performance notes

- Creating a context is cheap: the model is built once per context type per process and cached. Do not keep a context alive to "save" construction cost; long-lived contexts accumulate tracked entities and slow `DetectChanges`.
- For read-mostly contexts set `UseQueryTrackingBehavior(QueryTrackingBehavior.NoTracking)` and opt in with `AsTracking()` where you edit.
- One `SaveChangesAsync` per unit of work lets EF batch statements into few round trips; a save inside a loop pays a round trip per entity.
- `EnableRetryOnFailure` buffers result sets and `AutoTransactionBehavior.Always` adds round trips: enable them for the reason they exist, not by default everywhere.
- Pooling and factories only pay off after measurement (the docs' single-row benchmark showed about 2x on context setup against a local database; real gains depend on latency and query cost).

## Pitfalls

| Problem | Fix |
|---|---|
| Scoped context captured by a singleton or hosted service | Inject `IDbContextFactory<T>` |
| `Task.WhenAll` over queries on one context | One context per task, or sequential awaits |
| Per-request state set in `OnConfiguring` of a pooled context | Scoped factory over a pooled factory |
| `BeginTransactionAsync` with `EnableRetryOnFailure` | Run inside `CreateExecutionStrategy().ExecuteAsync` |
| Large result sets plus retry | Expect internal buffering; page or project |
| `EnsureCreated` before `Migrate` | Pick one; migrations need `Migrate` |
| Sensitive logging left on | Gate on the environment |
| Mixing `ExecuteUpdate` and tracked saves | Keep them separate; the tracker is not updated |

## Sources

- https://learn.microsoft.com/en-us/ef/core/dbcontext-configuration/
- https://learn.microsoft.com/en-us/ef/core/performance/advanced-performance-topics
- https://learn.microsoft.com/en-us/ef/core/saving/transactions
- https://learn.microsoft.com/en-us/ef/core/miscellaneous/connection-resiliency
- https://learn.microsoft.com/en-us/ef/core/miscellaneous/async
- https://learn.microsoft.com/en-us/ef/core/miscellaneous/multitenancy
- https://learn.microsoft.com/en-us/ef/core/logging-events-diagnostics/interceptors
- https://learn.microsoft.com/en-us/ef/core/logging-events-diagnostics/simple-logging
- https://learn.microsoft.com/en-us/ef/core/what-is-new/ef-core-10.0/whatsnew

Verified against .NET SDK 11.0.100 documentation (C# 15, .NET 11) on 2026-12-02.
