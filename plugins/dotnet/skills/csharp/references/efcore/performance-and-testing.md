# EF Core performance and testing

Finding and fixing slow data access, diagnostics, metrics, and how to test code that uses EF Core.

Applies to: EF Core 6–11 (version tags inline)

## Contents

- [Performance checklist](#performance-checklist)
- [Fixing N+1 and over-fetching](#fixing-n1-and-over-fetching)
- [Diagnosing](#diagnosing)
- [Metrics](#metrics)
- [Compiled queries and caching](#compiled-queries-and-caching)
- [Context pooling and runtime overhead](#context-pooling-and-runtime-overhead)
- [Writes: batching and bulk operations](#writes-batching-and-bulk-operations)
- [Indexes](#indexes)
- [Resiliency costs](#resiliency-costs)
- [Testing](#testing)
- [Pitfalls](#pitfalls)
- [Sources](#sources)

## Performance checklist

Measure first (logs, metrics, database query plans); EF overhead is usually small next to round trips, missing indexes and over-fetching.

| Do | Why |
|---|---|
| Add indexes for filter, join and order columns | Query plans decide speed; table scans dominate slow queries |
| `Select` only needed columns into DTOs | Less data, no tracking |
| `AsNoTracking()` for read-only queries | Skips snapshots and the identity map |
| Page every list; keyset when possible | Unbounded results grow with data |
| Eager load or project; never lazy load in loops | Avoids N+1 |
| `AsSplitQuery()` for several collection includes | Avoids cartesian explosion |
| `ExecuteUpdate` / `ExecuteDelete` for set-based changes | One statement, no entity loading |
| Short-lived contexts; pooling only when measured | Bounded tracker size |
| Always async | Frees threads under load |
| Keep queries parameterized | Reuses EF's query cache and the database plan cache |

## Fixing N+1 and over-fetching

```csharp
// Slow: one query for blogs, then one per blog when Posts is touched (lazy loading) or per loop iteration.
foreach (Blog blog in await context.Blogs.ToListAsync(cancellationToken).ConfigureAwait(false))
{
    List<Post> posts = await context.Posts.Where(p => p.BlogId == blog.Id).ToListAsync(cancellationToken).ConfigureAwait(false);
}

// Fast: one query, only the needed columns, no tracking.
List<BlogWithPosts> result = await context.Blogs
    .AsNoTracking()
    .Select(b => new BlogWithPosts(b.Url, b.Posts.Select(p => p.Title).ToList()))
    .ToListAsync(cancellationToken)
    .ConfigureAwait(false);
```

- Turn on statement logging to see repeated near-identical queries: that pattern is N+1.
- Include chains: each collection `Include` can multiply rows; prefer projections, or `AsSplitQuery()`, or separate queries by key.
- Large columns (blobs, long text) are duplicated per joined child row: exclude them with a projection.
- Use `Take` or paging on every query that can grow; use `AnyAsync` instead of `CountAsync() > 0`.
- Entity returned to a caller that only reads two fields is waste: project.
- Details: [querying-and-tracking.md](querying-and-tracking.md).

## Diagnosing

```csharp
// Development only.
options.LogTo(Console.WriteLine, LogLevel.Information)
    .EnableSensitiveDataLogging()
    .EnableDetailedErrors();

string sql = context.Orders.Where(o => o.Total > 100m).ToQueryString();   // EF Core 5+: SQL without running the query

List<Order> tagged = await context.Orders
    .TagWith("Dashboard: top orders")                                     // comment in the SQL
    .TagWithCallSite()                                                    // EF Core 6: file and line of the query
    .OrderByDescending(o => o.Total).Take(10)
    .ToListAsync(cancellationToken).ConfigureAwait(false);
```

- `LogTo` is for development: filter by level, event id, category (`DbLoggerCategory.Database.Command.Name`) or a custom predicate; filtering is cheaper than filtering in the delegate.
- Production: use `Microsoft.Extensions.Logging`; set the `Microsoft.EntityFrameworkCore.Database.Command` category to `Information` to see SQL, then back off. Log wiring: [../runtime/logging-diagnostics-telemetry.md](../runtime/logging-diagnostics-telemetry.md).
- `EnableSensitiveDataLogging` writes data values to logs and exceptions: development only ([setup-and-lifetime.md](setup-and-lifetime.md#sensitive-data-logging)).
- `ConfigureWarnings(w => w.Throw(RelationalEventId.MultipleCollectionIncludeWarning))` turns a performance hint into an error.
- `ChangeTracker.DebugView.LongView` shows tracked entities; `ToQueryString` plus the database's execution plan is the standard way to find a missing index.
- Query tags make slow-query reports from the database traceable back to code.
- Logging exposes inlined constants only when sensitive logging is on (EF Core 10 redacts them as `?`).

## Metrics

- EF Core 9+ reports through `System.Diagnostics.Metrics`; the meter name is `Microsoft.EntityFrameworkCore`.
- Instruments: `microsoft.entityframeworkcore.active_dbcontexts`, `.queries`, `.savechanges`, `.compiled_query_cache_hits`, `.compiled_query_cache_misses`,
  `.execution_strategy_operation_failures`, `.optimistic_concurrency_failures`.
- Compiled-query cache hit rate should settle near 100% after warm-up; a persistently lower rate means queries are recompiling (often dynamic expression trees with constants).
- A growing `active_dbcontexts` suggests contexts are not disposed (pooled contexts count too).
- Export with OpenTelemetry (`AddMeter("Microsoft.EntityFrameworkCore")`) or inspect with `dotnet-counters monitor --counters Microsoft.EntityFrameworkCore -p <PID>` (the legacy event counters, which are the option for EF Core versions before 9).
- Wiring: [../runtime/logging-diagnostics-telemetry.md](../runtime/logging-diagnostics-telemetry.md), [../aspnetcore/errors-problem-details-health.md](../aspnetcore/errors-problem-details-health.md).

## Compiled queries and caching

- EF caches compiled LINQ by expression shape; the first run of a shape is the expensive one. Parameterized queries share one entry; queries with different constants each compile.
- `EF.CompileAsyncQuery` removes the cache lookup for hot, simple queries. Use it only when profiling shows the lookup matters (docs benchmark: about 16% faster on a single-row query).

```csharp
private static readonly Func<AppDbContext, int, IAsyncEnumerable<Blog>> _blogsByLength =
    EF.CompileAsyncQuery((AppDbContext context, int length) =>
        context.Blogs.Where(b => b.Url.StartsWith("https://") && b.Url.Length == length));

await foreach (Blog blog in _blogsByLength(context, 24).WithCancellation(cancellationToken))
{
    // use blog
}
```

- Compiled queries work against one model only and accept only simple scalar parameters; `EF.Constant` and `EF.Parameter` do not work inside them (EF Core 9+). The delegate is thread-safe.
- Dynamic filters: build the predicate with captured variables; `Expression.Constant` recompiles per value and pollutes the cache. Prefer plain `Where` chains over the Expression API.
- Precompiled queries and compiled models cut startup, not steady-state, cost: [migrations-and-deployment.md](migrations-and-deployment.md#compiled-models-and-precompiled-queries).
- EF's internal `IMemoryCache` defaults to a size limit of 10240 (a compiled query costs 10, the built model 100); change it with `UseMemoryCache` if you have very many distinct query shapes.

## Context pooling and runtime overhead

- `AddDbContextPool` or `AddPooledDbContextFactory` reuse context instances (default `poolSize` 1024); the docs' single-row benchmark halved per-call cost. Rules for pooled state: [setup-and-lifetime.md](setup-and-lifetime.md#pooled-context-state).
- `PooledDbContextFactory` avoids the small DI overhead of pooled injection.
- `EnableThreadSafetyChecks(false)` removes the concurrent-use detector; only after tests prove there are no concurrency bugs.
- ADO.NET connection pooling is separate and configured in the connection string; EF opens connections just before each operation and closes right after, so connections return to the pool quickly.
- Do not hold a transaction or an open reader across slow work.

## Writes: batching and bulk operations

- `SaveChanges` batches statements into one round trip; SQL Server batches up to 42 statements by default. Tune only with benchmarks:

```csharp
options.UseSqlServer(connectionString, sql => sql.MinBatchSize(1).MaxBatchSize(100));
```

- Add many rows with `AddRange` and one `SaveChangesAsync`; avoid a save per entity.
- Set-based changes: `ExecuteUpdateAsync` and `ExecuteDeleteAsync` (EF Core 7+) instead of loading, mutating and saving thousands of entities. They bypass the tracker, are not batched, and are not transactional unless you wrap them ([querying-and-tracking.md](querying-and-tracking.md#executeupdate-and-executedelete)).
- Client-generated keys (`Guid`, hi-lo) let EF insert a parent and children in fewer round trips (EF Core 7+).
- Truly massive imports (millions of rows) belong to provider bulk-copy APIs, not EF.

## Indexes

```csharp
builder.HasIndex(o => new { o.CustomerId, o.PlacedAt });                 // composite: leftmost column first
builder.HasIndex(o => o.Reference).IsUnique();
builder.HasIndex(o => o.PlacedAt).HasFilter("\"IsArchived\" = false");     // filtered index limits write cost
```

- An index helps filters, joins and orders on its leftmost columns; an index on (A, B) does not help a filter on B alone.
- A function on a column (`price / 2`, `ToUpper()`) prevents index use: store a computed, persisted column and index that, or use expression indexes where the database has them.
- `StartsWith` can use an index; `EndsWith` and `Contains` generally cannot.
- Every index slows writes: index what queries need and use filtered indexes to shrink them.
- Foreign key columns are indexed by convention; keep it that way unless a convention is deliberately removed.
- EF Core 11: indexes can target nested complex-type properties (`HasIndex(c => c.Address.PostCode)`); EF Core 11 also strips redundant `CAST`s so indexes on value-converted columns are usable.
- Provider options (clustering, fill factor, included columns) are provider-specific; see the provider docs.

## Resiliency costs

- `EnableRetryOnFailure` makes EF buffer result sets, so streaming queries lose their memory benefit, and a user-started transaction needs an execution-strategy wrapper ([setup-and-lifetime.md](setup-and-lifetime.md#connection-resiliency)).
- Retrying a non-idempotent write after an ambiguous commit failure can duplicate data: prefer client-generated keys or state verification.
- Split queries are also buffered (unless SQL Server MARS is enabled).
- Resilience beyond EF (HTTP, caches): [../runtime/caching-resilience.md](../runtime/caching-resilience.md).

## Testing

| Approach | Verdict from the EF docs |
|---|---|
| Real database (same engine as production) | Recommended; provides real behavior, transactions, raw SQL, provider translations |
| SQLite in-memory | Acceptable fake if a double is unavoidable; behaves differently from other providers |
| EF Core InMemory provider | Highly discouraged; supported only for legacy applications |
| Mock `DbSet` for queries | Avoid; queries run in memory and mislead |
| Repository over EF, mocked in tests | The reliable double, at an architectural cost |

- Prefer a real database in a container (Testcontainers, see [../testing-recipes.md](../testing-recipes.md)) or a local instance. Databases are fast enough locally; isolation is the real work.
- SQLite differs from SQL Server and PostgreSQL in case sensitivity, supported SQL, provider functions and raw SQL; a green SQLite suite does not prove production behavior.
- InMemory is not relational: no transactions, no raw SQL, fewer query shapes, slower than SQLite in-memory, and queries can pass there and fail in production.
- A mocked `DbContext` is fine for verifying `Add` and `SaveChanges` calls, not for queries.
- A repository must return materialized results (`IReadOnlyList<T>`), never `IQueryable<T>`, so tests can stub it; keep real-database tests for the repository's queries.
- Create the schema once per test run: migrations (`MigrateAsync`) when production uses migrations, `EnsureCreated` otherwise; seed deterministic data.

Read-only tests share a database freely. Tests that write use one of:

- Transaction per test: begin a transaction, run the code, `ChangeTracker.Clear()` to force real reads, dispose (rolls back). Disable `EnableRetryOnFailure` in tests, or the user-started transaction throws.
- Cleanup between tests (Respawn or `DELETE`) for tests that manage their own transactions; run them in a non-parallel collection.
- A separate database per test class to keep parallelism.

```csharp
public sealed class OrdersTests(DatabaseFixture fixture) : IClassFixture<DatabaseFixture>
{
    [Fact]
    public async Task PlaceOrder_PersistsOrder()
    {
        CancellationToken cancellationToken = TestContext.Current.CancellationToken;
        await using AppDbContext context = fixture.CreateContext();
        await using IDbContextTransaction transaction = await context.Database.BeginTransactionAsync(cancellationToken);

        OrderService service = new(context);
        await service.PlaceOrderAsync(new NewOrder("A-1"), cancellationToken);

        context.ChangeTracker.Clear();
        Order saved = await context.Orders.SingleAsync(o => o.Reference == "A-1", cancellationToken);
        Assert.Equal("A-1", saved.Reference);
    }
}

public sealed class DatabaseFixture : IAsyncLifetime
{
    private string _connectionString = string.Empty;

    public async ValueTask InitializeAsync()
    {
        _connectionString = await StartContainerAsync();                  // see testing-recipes.md for the container setup
        await using AppDbContext context = CreateContext();
        await context.Database.MigrateAsync();
    }

    public AppDbContext CreateContext()
    {
        DbContextOptions<AppDbContext> options = new DbContextOptionsBuilder<AppDbContext>().UseNpgsql(_connectionString).Options;
        return new AppDbContext(options);
    }

    public ValueTask DisposeAsync() => ValueTask.CompletedTask;
}
```

- A class fixture runs once per test class: when several classes share a database, create it exactly once (a static lock, or an assembly or collection fixture); collection fixtures serialize those classes.
- Each test should arrange its own data or use a stable seed, and never depend on test order.
- Web tests: point the app at the test database through configuration so the same provider is used. Read the connection string when the options are built, not at startup, so test overrides apply:

```csharp
builder.Services.AddDbContext<AppDbContext>((serviceProvider, options) =>
    options.UseNpgsql(serviceProvider.GetRequiredService<IConfiguration>().GetConnectionString("Default")));
```

- Then override `ConnectionStrings:Default` in `WebApplicationFactory<Program>` configuration; see [../aspnetcore/testing.md](../aspnetcore/testing.md). If you must swap a registration, remove the existing context registration before adding the new one: a second provider call does not replace the first.
- EF 9 and later compose configuration (`ConfigureDbContext`), so stale per-context configuration can survive a partial removal: prefer the configuration override above.
- Test structure and doubles in general: [../style/testing.md](../style/testing.md), [../testing-recipes.md](../testing-recipes.md).
- Include a test that fails when a migration is missing (`HasPendingModelChanges()` is false) and a test that applies all migrations to an empty database.

## Pitfalls

| Problem | Fix |
|---|---|
| Tests pass on InMemory or SQLite, fail in production | Test against the real engine |
| Tests interfere through shared data | Transaction per test, cleanup, or separate databases |
| Transaction-per-test throws with retry on | Disable `EnableRetryOnFailure` in tests |
| Test reads stale tracked data | `ChangeTracker.Clear()` before the assertion query |
| Repository exposes `IQueryable` | Return materialized collections |
| Slow query with no obvious cause | `ToQueryString`, logs, then the execution plan |
| Cache hit rate below 100% | Remove constants from dynamic expression trees |
| Pooled context leaks tenant state | Scoped factory over a pooled factory |
| Sensitive data logging in production | Gate on the environment |

## Sources

- https://learn.microsoft.com/en-us/ef/core/performance/efficient-querying
- https://learn.microsoft.com/en-us/ef/core/performance/efficient-updating
- https://learn.microsoft.com/en-us/ef/core/performance/advanced-performance-topics
- https://learn.microsoft.com/en-us/ef/core/logging-events-diagnostics/simple-logging
- https://learn.microsoft.com/en-us/ef/core/logging-events-diagnostics/metrics
- https://learn.microsoft.com/en-us/ef/core/testing/choosing-a-testing-strategy
- https://learn.microsoft.com/en-us/ef/core/testing/testing-with-the-database
- https://learn.microsoft.com/en-us/ef/core/dbcontext-configuration/
- https://learn.microsoft.com/en-us/ef/core/what-is-new/ef-core-6.0/whatsnew
- https://learn.microsoft.com/en-us/ef/core/what-is-new/ef-core-11.0/whatsnew

Verified against .NET SDK 11.0.100 documentation (C# 15, .NET 11) on 2026-12-02.
