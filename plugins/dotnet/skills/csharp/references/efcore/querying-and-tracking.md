# EF Core querying and change tracking

LINQ translation, tracking modes, related data, split queries, projections, pagination, raw SQL, bulk updates, joins and saving behavior.

Applies to: EF Core 6–11 (version tags inline)

## Contents

- [LINQ translation and client evaluation](#linq-translation-and-client-evaluation)
- [Tracking](#tracking)
- [Loading related data](#loading-related-data)
- [Single vs split queries](#single-vs-split-queries)
- [Projections to DTOs](#projections-to-dtos)
- [Pagination](#pagination)
- [Parameterization and collections](#parameterization-and-collections)
- [Raw SQL](#raw-sql)
- [ExecuteUpdate and ExecuteDelete](#executeupdate-and-executedelete)
- [Joins and newer operators](#joins-and-newer-operators)
- [Streaming and buffering](#streaming-and-buffering)
- [SaveChanges and the change tracker](#savechanges-and-the-change-tracker)
- [Pitfalls](#pitfalls)
- [Sources](#sources)

## LINQ translation and client evaluation

- EF translates the query to SQL. Only the final projection (`Select`) may run .NET code on the client; anywhere else an untranslatable expression throws.
- Switch to client evaluation deliberately, after filtering in the database: `AsAsyncEnumerable()` (streams) or `AsEnumerable()`.
- Avoid `ToList()` followed by more LINQ: it buffers everything first. Filter, order and page in the database.
- Use only operators and members the provider translates; provider-specific functions (`EF.Functions.*`) tie the query to that provider.
- Async executors (`ToListAsync`, `FirstOrDefaultAsync`, `AnyAsync`, `CountAsync`, `ToHashSetAsync` in EF Core 9) live in `Microsoft.EntityFrameworkCore`.
- Pass the `CancellationToken` to every executor; keep queries side-effect free ([../language/async-and-iterators.md](../language/async-and-iterators.md)).
- Query expression syntax cannot express `LeftJoin`/`RightJoin`; use method syntax (and precompiled queries do not support query syntax).

```csharp
List<OrderSummary> orders = await context.Orders
    .Where(o => o.CustomerId == customerId && o.PlacedAt >= since)
    .OrderByDescending(o => o.PlacedAt)
    .Select(o => new OrderSummary(o.Id, o.Reference, o.Total))
    .ToListAsync(cancellationToken)
    .ConfigureAwait(false);
```

## Tracking

| API | Behavior | Use |
|---|---|---|
| default (tracking) | Entities tracked; identity resolution; `SaveChanges` persists edits | Load to modify |
| `AsNoTracking()` | No tracking, no identity resolution (duplicates materialize as separate instances) | Read-only queries, most reads |
| `AsNoTrackingWithIdentityResolution()` (EF Core 5) | No tracking, but one instance per key within the result | Read-only graphs with shared references |
| `UseQueryTrackingBehavior(NoTracking)` | Context-wide default; `AsTracking()` opts a query back in | Read-heavy contexts |
| `ChangeTracker.Clear()` (EF Core 5) | Detaches everything | Reset a long-lived context, tests |

- Tracking costs memory (snapshots) and time (identity map). In the docs' 10-by-20 graph benchmark, no-tracking was about 29% faster and allocated less; measure your own queries.
- Entities inside a projection are tracked; a projection of scalars only is not. Keyless types are never tracked.
- A tracked query does not overwrite current values of an entity that is already tracked.
- Temporal queries are no-tracking by default.
- Update a detached entity by loading it, changing it and saving; or `Attach` plus marking properties modified for the advanced case.
- `DetectChanges` runs at `SaveChanges`; on large tracked graphs prefer no-tracking reads plus `ExecuteUpdate`.

## Loading related data

```csharp
Blog? blog = await context.Blogs
    .Include(b => b.Posts.Where(p => p.IsPublished).OrderByDescending(p => p.PublishedAt).Take(5)) // filtered include (EF Core 5)
        .ThenInclude(p => p.Comments)
    .AsSplitQuery()
    .SingleOrDefaultAsync(b => b.Id == id, cancellationToken)
    .ConfigureAwait(false);
```

- Eager loading (`Include`, `ThenInclude`) is the default choice: one round trip (or a few for split queries).
- Filtered includes allow `Where`, `OrderBy`, `Skip`, `Take`; apply each navigation once.
- Explicit loading (`Entry(x).Collection(...).LoadAsync(cancellationToken)`) loads on demand with a visible database call.
- Lazy loading proxies (`UseLazyLoadingProxies`) cause N+1 queries silently; avoid them. N+1: a query per parent row when a loop touches a navigation.
- Project instead of including when you need a few columns: it avoids loading whole entities.
- EF Core 11: queries that include to-one navigations get leaner SQL (pruned joins in split queries, no redundant `ORDER BY` keys).

## Single vs split queries

- One query with several collection `Include`s joins them as a cross product (cartesian explosion): rows multiply per sibling collection. `Include` plus `ThenInclude` along one path does not.
- Data duplication: the parent's columns repeat per child row; avoid selecting large columns you do not need.
- `AsSplitQuery()` runs one SQL query per included collection; `AsSingleQuery()` forces the single form; set a default with `UseQuerySplittingBehavior(QuerySplittingBehavior.SplitQuery)` on the provider options builder.
- EF logs `MultipleCollectionIncludeWarning` when a query loads several collections and no mode is configured; setting a mode silences it. Throw on it with `ConfigureWarnings(w => w.Throw(...))` to catch it in development.
- Split query costs: no consistency guarantee between statements (wrap in a serializable or snapshot transaction if it matters), one round trip per query, results are buffered, and reference-navigation joins repeat in each query (improved in EF Core 11).
- Order by a fully unique key when using `Skip`/`Take` with split queries: the docs scope their warning about inconsistent results to versions before EF Core 10, and a unique key is correct on every version.
- EF Core 11: a split query whose child rows cannot be correlated because data changed between statements throws `DbQueryConcurrencyException` instead of returning empty collections. Retry, use a serializable or snapshot transaction, or `AsSingleQuery()`.
- One-to-one related entities always load by join.

## Projections to DTOs

- `Select` into a DTO (record or class) to fetch only needed columns; the query becomes untracked and cannot be saved back.
- Use constructor or object initializers inside `Select`; avoid calling your own methods there unless the final projection (client evaluation) is acceptable.
- Project collections with their own `Select` to avoid loading parent entities: `o.Lines.Select(l => new LineDto(l.Sku, l.Quantity))`.
- Do not return entities from public APIs; project to DTOs ([../aspnetcore/controllers-web-api.md](../aspnetcore/controllers-web-api.md)).

## Pagination

| Method | Use | Problem |
|---|---|---|
| Offset (`Skip`/`Take`) | Random page access | Database still reads skipped rows; concurrent changes skip or repeat rows |
| Keyset (seek) | Next/previous navigation | No random page jump |

```csharp
// Keyset pagination on (PlacedAt, Id); unique ordering is mandatory.
List<Order> page = await context.Orders
    .AsNoTracking()
    .OrderBy(o => o.PlacedAt).ThenBy(o => o.Id)
    .Where(o => o.PlacedAt > lastPlacedAt || (o.PlacedAt == lastPlacedAt && o.Id > lastId))
    .Take(pageSize)
    .ToListAsync(cancellationToken)
    .ConfigureAwait(false);
```

- Always order by a fully unique key (add the primary key as a tiebreaker); databases give no default order, even by primary key.
- Back keyset ordering with a composite index matching the order columns.
- EF cannot express row-value comparison `(a, b) > (@a, @b)` yet; use the expanded form above.
- Always cap `pageSize` on APIs; never return unbounded result sets.

## Parameterization and collections

- Variables become SQL parameters; constants stay inline. Keep value-dependent logic in variables so the query shape (and plan) is reused.
- `EF.Constant(value)` forces inlining, `EF.Parameter(value)` forces a parameter (EF Core 9). Inlined constants are redacted in logs by default from EF Core 10.
- Collections in `Contains`: EF Core 8 sent one JSON array parameter; EF Core 10 sends one parameter per element, padded to reduce distinct SQL shapes.
  Control it with `UseParameterizedCollectionMode(ParameterTranslationMode.Constant | Parameter | MultipleParameters)` or per query with
  `EF.Constant(ids)`, `EF.Parameter(ids)`, `EF.MultipleParameters(ids)` (EF Core 10).
- Large `Contains` lists can still hurt plans; join against a table-valued parameter or temp table for very large sets.
- Dynamic expression trees: build with captured variables, not `Expression.Constant`, or every value compiles a new query and pollutes caches.

## Raw SQL

```csharp
string pattern = $"%{term}%";                                              // value, not SQL text

List<Blog> blogs = await context.Blogs
    .FromSql($"SELECT * FROM blogs WHERE name ILIKE {pattern}")               // FromSql: interpolation is parameterized (EF Core 7+)
    .Where(b => b.Rating > 3)                                                  // composes over the SQL as a subquery
    .AsNoTracking()
    .ToListAsync(cancellationToken)
    .ConfigureAwait(false);

List<int> ids = await context.Database
    .SqlQuery<int>($"SELECT id AS \"Value\" FROM blogs")                       // scalars (EF Core 7); output column must be named Value to compose
    .ToListAsync(cancellationToken).ConfigureAwait(false);

List<BlogPostRow> rows = await context.Database
    .SqlQuery<BlogPostRow>($"SELECT p.id, p.title FROM posts p WHERE p.blog_id = {blogId}")   // unmapped types (EF Core 8)
    .ToListAsync(cancellationToken).ConfigureAwait(false);

int changed = await context.Database
    .ExecuteSqlAsync($"UPDATE blogs SET url = NULL WHERE id = {blogId}", cancellationToken)
    .ConfigureAwait(false);
```

- `FromSql`, `SqlQuery`, `ExecuteSql` take a `FormattableString`: each interpolated value becomes a `DbParameter`. This is safe against injection.
- `FromSqlRaw`, `SqlQueryRaw`, `ExecuteSqlRaw` take a plain string: interpolating values into it is SQL injection. An analyzer warns on concatenation (EF Core 10).
  Identifiers (table or column names) cannot be parameters: validate them against an allow-list before concatenating.
- `FromSql` works only directly on a `DbSet`. The SQL must return all mapped columns, with names matching the mapped column names.
- To compose with LINQ the SQL must be composable: starts with `SELECT`, no trailing semicolon, no query-level hints, no un-limited `ORDER BY` on SQL Server. Stored procedures cannot be composed: call `AsEnumerable()` right after.
- Unmapped result types have no key and no relationships. Complex-type columns bind from `Address_City`-style column names.
- Parameters of value-converted types cannot be used in raw SQL APIs.
- Raw SQL is a last resort: it ties code to one dialect and skips query filters ([../security-owasp.md](../security-owasp.md), [../style/security.md](../style/security.md)).

## ExecuteUpdate and ExecuteDelete

EF Core 7+: set-based `UPDATE` and `DELETE` without loading entities. Relational providers only.

```csharp
int hidden = await context.Blogs
    .Where(b => b.Rating < 3)
    .ExecuteUpdateAsync(s => s
        .SetProperty(b => b.IsVisible, false)
        .SetProperty(b => b.Rating, b => b.Rating + 1), cancellationToken)
    .ConfigureAwait(false);

int removed = await context.Tags.Where(t => !t.Posts.Any()).ExecuteDeleteAsync(cancellationToken).ConfigureAwait(false);

// EF Core 10: ordinary lambda, so setters can be conditional (no expression-tree building).
await context.Blogs.ExecuteUpdateAsync(s =>
{
    s.SetProperty(b => b.Views, 8);
    if (nameChanged)
    {
        s.SetProperty(b => b.Name, "foo");
    }
}, cancellationToken).ConfigureAwait(false);
```

- They run immediately, one statement per call, and are not batched. They do not start a transaction: wrap related calls in `BeginTransactionAsync`.
- They bypass the change tracker: tracked entities keep stale values, and a later `SaveChanges` may overwrite the bulk change. Do not mix both on the same rows in one unit of work.
- No concurrency-token check: filter on the token yourself and test the returned row count.
- One table per statement. EF Core 8 allows several entity types that share one table (owned types, table splitting, TPT leaf tables as long as updated columns share a table).
- Navigations cannot be referenced in `SetProperty`; project the value first (`Select` into an anonymous type, then `ExecuteUpdate`).
- EF Core 10: JSON columns mapped as complex types can be updated in place (`b.Details.Views`); owned JSON mappings are not supported. Complex type assignment is supported.
- Insert is not supported: use `Add` plus `SaveChanges`.
- `SaveChanges` interceptors (for example audit stamps) do not run for these statements; set those columns in the statement.
- `TagWith` works on these commands.

## Joins and newer operators

```csharp
IQueryable<StudentRow> students = context.Students.LeftJoin(                // EF Core 10, needs the .NET 10 operator
    context.Departments,
    s => s.DepartmentId,
    d => d.Id,
    (s, d) => new StudentRow(s.FirstName, d == null ? "[none]" : d.Name));

IQueryable<CustomerOrder> everything = context.Customers.FullJoin(          // EF Core 11, needs the .NET 11 operator
    context.Orders,
    c => c.Id,
    o => o.CustomerId,
    (c, o) => new CustomerOrder(c == null ? null : c.Name, o == null ? null : o.Id));
```

- `LeftJoin` and `RightJoin` (EF Core 10) replace the `GroupJoin` + `SelectMany` + `DefaultIfEmpty` idiom. `FullJoin` (EF Core 11) keeps unmatched rows from both sides and translates to `FULL JOIN`.
- Project the join result into a named record (as above); the unmatched side is `null`, so make those record members nullable.
- EF Core 11 also translates `MaxBy` and `MinBy`; EF Core 9 translates `Order` and `OrderDescending`.
- Query syntax cannot use these operators.

## Streaming and buffering

- `ToListAsync` and `ToArrayAsync` buffer; `await foreach` over `AsAsyncEnumerable()` streams one row at a time (fixed memory).
- Keep the connection short: do not do slow work per row while streaming; one active reader per connection.
- EF buffers internally when a retrying execution strategy is on, and for split queries (unless SQL Server MARS is on).
- `IAsyncEnumerable<T>` operators are in .NET 10+; earlier targets need `System.Linq.Async`. EF Core 11 adds an analyzer that flags `ToAsyncEnumerable` on EF queries; use `AsAsyncEnumerable`.

```csharp
await foreach (Order order in context.Orders.AsNoTracking().Where(o => !o.IsExported).AsAsyncEnumerable().WithCancellation(cancellationToken))
{
    await exporter.ExportAsync(order, cancellationToken).ConfigureAwait(false);
}
```

## SaveChanges and the change tracker

- `SaveChanges` calls `DetectChanges`, orders statements by dependency and sends them in batches (SQL Server: up to 42 statements per batch; configurable `MinBatchSize`/`MaxBatchSize`).
- EF Core 7 reduced round trips: no explicit transaction for a single statement, `OUTPUT INSERTED` for identity inserts, one `MERGE` for multi-row inserts (tables with triggers use older SQL; declare them with `HasTrigger`).
- Graph inserts take fewer round trips when keys are client-generated (`Guid`, hi-lo).
- `SaveChangesAsync(acceptAllChangesOnSuccess: false, ...)` supports retry flows; call `ChangeTracker.AcceptAllChanges()` afterwards.
- `Find`/`FindAsync` checks tracked entities first and only then queries; `Local` reads tracked entities without a query.
- Global query filters apply to every query unless `IgnoreQueryFilters()` is used ([modeling.md](modeling.md#query-filters)).
- Long-lived contexts accumulate tracked entities and slow `DetectChanges`: keep contexts short-lived.

## Pitfalls

| Problem | Fix |
|---|---|
| N+1 from lazy loading or per-row queries in a loop | `Include`, projection, or one batched query |
| Several collection `Include`s in one query | `AsSplitQuery()` or separate queries |
| `FromSqlRaw` with interpolated user input | `FromSql` with interpolation, or an allow-list |
| `Skip`/`Take` without a unique `OrderBy` | Add the key as a tiebreaker |
| Entity returned from an API | Project to a DTO |
| `ToList()` then filter in memory | Filter before materializing |
| `ExecuteUpdate` plus tracked edits to the same rows | Pick one mechanism |
| Tracking enabled on read-only paths | `AsNoTracking()` |
| `Expression.Constant` in dynamic filters | Capture a variable so the value is parameterized |
| Un-awaited queries on a shared context | One operation at a time per context |

See also [performance-and-testing.md](performance-and-testing.md), [../pitfalls.md](../pitfalls.md), [../runtime/collections-and-linq.md](../runtime/collections-and-linq.md).

## Sources

- https://learn.microsoft.com/en-us/ef/core/querying/tracking
- https://learn.microsoft.com/en-us/ef/core/querying/single-split-queries
- https://learn.microsoft.com/en-us/ef/core/querying/pagination
- https://learn.microsoft.com/en-us/ef/core/querying/sql-queries
- https://learn.microsoft.com/en-us/ef/core/saving/execute-insert-update-delete
- https://learn.microsoft.com/en-us/ef/core/performance/efficient-querying
- https://learn.microsoft.com/en-us/ef/core/performance/efficient-updating
- https://learn.microsoft.com/en-us/ef/core/miscellaneous/async
- https://learn.microsoft.com/en-us/ef/core/what-is-new/ef-core-8.0/whatsnew
- https://learn.microsoft.com/en-us/ef/core/what-is-new/ef-core-10.0/whatsnew
- https://learn.microsoft.com/en-us/ef/core/what-is-new/ef-core-11.0/whatsnew
- https://learn.microsoft.com/en-us/ef/core/what-is-new/ef-core-11.0/breaking-changes

Verified against .NET SDK 11.0.100 documentation (C# 15, .NET 11) on 2026-12-02.
