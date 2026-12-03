# EF Core versions, .NET pairing and provider notes

Which EF Core release needs which .NET, how long it is supported, and which release introduced which feature.

Applies to: EF Core 5–11

## Contents

- [Release and support table](#release-and-support-table)
- [Pairing rules](#pairing-rules)
- [Headline features by release](#headline-features-by-release)
- [Notable breaking changes by release](#notable-breaking-changes-by-release)
- [Provider notes](#provider-notes)
- [Version gating checklist](#version-gating-checklist)
- [Sources](#sources)

## Release and support table

Support dates as of 2026-12-02. EF Core releases and support follow the .NET schedule.

| EF Core | Released | Required .NET | Support type | End of support |
|---|---|---|---|---|
| 5 | Nov 2020 | netstandard2.1 (.NET 5+, .NET Core 3.1) | STS | Expired May 10, 2022 |
| 6 | Nov 2021 | .NET 6 | LTS | Expired Nov 12, 2024 |
| 7 | Nov 2022 | .NET 6 (runs on .NET 6 and 7) | STS | Expired May 14, 2024 |
| 8 | Nov 2023 | .NET 8 | LTS | Nov 10, 2026 (expired) |
| 9 | Nov 2024 | targets .NET 8 (runs on .NET 8 and 9) | STS | Nov 10, 2026 (expired) |
| 10 | Nov 2025 | .NET 10 only | LTS | Nov 10, 2028 |
| 11 | Nov 2026 (with .NET 11) | .NET 11 only | STS | follows .NET 11: Nov 14, 2028 |

- EF Core 10 and 11 are the only releases in support on 2026-12-02. EF Core 8 and 9 reached end of support on Nov 10, 2026.
- EF Core 10 and 11 need the matching SDK to build and the matching runtime to run. They do not run on earlier .NET versions or on .NET Framework.
- EF Core 11: the EF Core releases page still lists it only as "planned, November 2026" and the what's-new page still says
  "in development" (both were last updated before GA), while the .NET support policy lists .NET 11 as released on Nov 10, 2026
  (STS, to Nov 14, 2028). EF Core releases and support follow .NET, so treat EF Core 11 as released with .NET 11 and
  supported to the .NET 11 date; re-check the EF Core releases page before quoting an exact EF Core 11 date.
- The EF Core releases page lists EF Core 10 as supported until Nov 10, 2028, while the .NET support policy lists .NET 10 until
  Nov 14, 2028; quote the date from the page for the product you are discussing.
- Always use the latest patch of the release (for example `10.0.x`). Major updates often carry breaking changes; minor updates rarely do.

## Pairing rules

| Project target | EF Core to use | Note |
|---|---|---|
| `net8.0` | 8 (or 9) | Both out of support; plan an upgrade to `net10.0` and EF Core 10 |
| `net9.0` | 9 | Out of support; EF Core 9 targets .NET 8, so it also runs here |
| `net10.0` | 10 (LTS) | Default choice for new work |
| `net11.0` | 11 (STS) | Needs SDK 11.0.100 or later |

- Keep every `Microsoft.EntityFrameworkCore.*` package, the provider package and `dotnet-ef` on the same major version.
- Provider packages usually do not work across EF Core major versions: a provider built for EF Core 8 does not work with EF Core 9.
- With centralized package management, set the version once in `Directory.Packages.props`; never in a `.csproj`.
- A multi-targeted project (`TargetFrameworks`) must pass `--framework` to every `dotnet ef` command (EF Core 10+).
- Never emit an API tagged above the project's EF Core version. Read the installed package version before using a tagged feature.

## Headline features by release

Links point to the file that covers the feature.

### EF Core 5

- Many-to-many with skip navigations, TPT inheritance, shared-type entities and property bags: [modeling.md](modeling.md)
- `AsSplitQuery`, filtered `Include`, `AsNoTrackingWithIdentityResolution`: [querying-and-tracking.md](querying-and-tracking.md)
- `LogTo`, `ToQueryString`, `ChangeTracker.DebugView`, event counters: [performance-and-testing.md](performance-and-testing.md)
- `AddDbContextFactory`, `AddPooledDbContextFactory`, `SaveChanges` interception, savepoints: [setup-and-lifetime.md](setup-and-lifetime.md)
- `ChangeTracker.Clear()`, `[Index]`, `[Keyless]`, collations, SQLite table rebuilds in migrations.

### EF Core 6

- SQL Server temporal tables, pre-convention model configuration (`ConfigureConventions`): [modeling.md](modeling.md)
- Migration bundles, compiled models (`dotnet ef dbcontext optimize`): [migrations-and-deployment.md](migrations-and-deployment.md)
- `TagWithCallSite`, `[Unicode]`, `[Precision]`, `[EntityTypeConfiguration]`; fully annotated nullability.

### EF Core 7

- `ExecuteUpdate` and `ExecuteDelete`, `FromSql` and `ExecuteSql` (interpolated): [querying-and-tracking.md](querying-and-tracking.md)
- JSON columns for owned types, TPC inheritance, stored procedure mapping: [modeling.md](modeling.md)
- Faster `SaveChanges` (fewer round trips and transactions): [performance-and-testing.md](performance-and-testing.md)
- Customizable conventions (`ConfigureConventions`), custom scaffolding templates.

### EF Core 8 (LTS)

- Complex types, primitive collections, JSON column enhancements, JSON on SQLite: [modeling.md](modeling.md)
- `SqlQuery<T>` for unmapped types, `Contains` over primitive collections as JSON: [querying-and-tracking.md](querying-and-tracking.md)
- `HasSentinel`, numeric `rowversion`, `HierarchyId`, `DateOnly` and `TimeOnly` on SQL Server: [modeling.md](modeling.md)
- `dotnet ef migrations has-pending-model-changes`: [migrations-and-deployment.md](migrations-and-deployment.md)
- `ExecuteUpdate` across entity types mapped to one table; `IN` instead of `EXISTS` for subquery `Contains`.

### EF Core 9

- `UseSeeding` and `UseAsyncSeeding`: [modeling.md](modeling.md)
- Migration locking, exception on pending model changes, auto-discovered compiled models: [migrations-and-deployment.md](migrations-and-deployment.md)
- Experimental NativeAOT and precompiled queries: [migrations-and-deployment.md](migrations-and-deployment.md)
- `System.Diagnostics.Metrics` meter `Microsoft.EntityFrameworkCore`: [performance-and-testing.md](performance-and-testing.md)
- `EF.Constant` and `EF.Parameter`, `ToHashSetAsync`, aggregate and `GroupBy` improvements: [querying-and-tracking.md](querying-and-tracking.md)
- `ConfigureDbContext`: [setup-and-lifetime.md](setup-and-lifetime.md)
- Read-only primitive collections, `ApplyConfigurationsFromAssembly` with non-public constructors: [modeling.md](modeling.md)

### EF Core 10 (LTS)

- Named query filters, optional/struct/JSON-mapped complex types and complex collections: [modeling.md](modeling.md)
- `LeftJoin` and `RightJoin`, parameterized collections as multiple parameters, `ExecuteUpdate` with a plain lambda and on JSON: [querying-and-tracking.md](querying-and-tracking.md)
- SQL Server `json` and `vector` types (SQL Server 2025, Azure SQL), `EF.Functions.VectorDistance`; Cosmos full-text and hybrid search.
- Redaction of inlined constants in logs, analyzer warning for string concatenation in `FromSqlRaw`: [setup-and-lifetime.md](setup-and-lifetime.md)
- `--framework` required for multi-targeted projects; migrations no longer share one transaction: [migrations-and-deployment.md](migrations-and-deployment.md)

### EF Core 11 (STS)

- Complex types and JSON columns with TPT and TPC, `Property(e => e.Complex.Prop)`, keys and indexes on complex properties: [modeling.md](modeling.md)
- `FullJoin` (needs the .NET 11 operator), `MaxBy`/`MinBy`, `GroupBy` improvements, leaner SQL for to-one joins: [querying-and-tracking.md](querying-and-tracking.md)
- `DbQueryConcurrencyException` for inconsistent split queries: [querying-and-tracking.md](querying-and-tracking.md)
- SQL Server: default compatibility level 160, `VectorSearch` and vector indexes (experimental), full-text catalogs and table functions, `JSON_CONTAINS`, JSON indexes, temporal period columns as CLR properties.
- Migrations tooling: `database update --add`, `.config/dotnet-ef.json`, `--context "*"`, `ExcludeForeignKeyFromMigrations`, latest migration id in the snapshot: [migrations-and-deployment.md](migrations-and-deployment.md)
- Cosmos: complex types, transactional batches, bulk execution, `System.Text.Json` serializer (breaking).

## Notable breaking changes by release

| Release | Change | Mitigation |
|---|---|---|
| 9 | `Migrate`/`MigrateAsync`/`database update` throw on pending model changes | Add the migration; fix non-deterministic `HasData`; `has-pending-model-changes` in CI |
| 9 | `Migrate` inside an explicit transaction throws | Remove the wrapping transaction |
| 9 | Cosmos: synchronous I/O blocked by default | Use async APIs |
| 10 | Parameterized collections use one parameter per value | `UseParameterizedCollectionMode`, `EF.Constant`, `EF.Parameter` per query |
| 10 | Complex type columns are uniquified and use the full path | Set `HasColumnName` explicitly to keep old names |
| 10 | SQL parameter names simplified (`@city` not `@__city_0`) | Update SQL-text snapshot tests and loggers; expect a plan-cache recompile spike |
| 10 | `ExecuteUpdate` takes a `Func`, not an expression tree | Replace hand-built expression trees with a plain lambda |
| 10 | `json` type used on Azure SQL and compatibility level 170 | Lower the compatibility level or set `nvarchar(max)` explicitly |
| 11 | Cosmos: unmapped JSON properties not preserved; sync I/O fully removed | Map every property or use `CosmosClient`; async only |
| 11 | `Microsoft.Data.SqlClient` 7.0: Entra ID auth in a separate package | Add `Microsoft.Data.SqlClient.Extensions.Azure` |
| 11 | SQL Server compatibility level defaults to 160 | `UseCompatibilityLevel(150)` for SQL Server 2019 or older |
| 11 | `Migrate` throws when no migrations exist | Remove the call or ignore `RelationalEventId.MigrationsNotFound` |
| 11 | Scaffolded migration class names include the id (CA1707 noise) | Disable CA1707 for migration files |
| 11 | `EFOptimizeContext` removed; tools packages no longer pull `Design` | Use `EFScaffoldModelStage` and `EFPrecompileQueriesStage`; reference `Design` directly |
| 11 | `Property` no longer configures primitive collections | Use `PrimitiveCollection` |

## Provider notes

Provider versions track EF Core majors: pick the provider release built for your EF Core major.

| Provider package | Notes |
|---|---|
| `Microsoft.EntityFrameworkCore.SqlServer` | Ships with EF Core (10, 11). SQL Server 2012 onwards and Azure SQL. Default compatibility level 150 through EF Core 10, 160 from EF Core 11. `UseAzureSql` selects Azure SQL defaults |
| `Npgsql.EntityFrameworkCore.PostgreSQL` | Maintained by the Npgsql team, lists EF Core 10 and 11; its docs live at npgsql.org/efcore |
| `Microsoft.EntityFrameworkCore.Sqlite` | Ships with EF Core (10, 11); SQLite 3.46.1 onwards. `Microsoft.Data.Sqlite` 10 reads timestamps without an offset as UTC (breaking) |
| `Microsoft.EntityFrameworkCore.Cosmos` | Ships with EF Core (10, 11). Async only; EF Core 11 moves to `System.Text.Json` and drops `__jObject` |
| `Microsoft.EntityFrameworkCore.InMemory` | Ships with EF Core; testing use is discouraged, see [performance-and-testing.md](performance-and-testing.md#testing) |
| MySQL and MariaDB | `Pomelo.EntityFrameworkCore.MySql` lists EF Core 8 and 9 only; `Microting.EntityFrameworkCore.MySql` lists 9, 10, 11 |
| Oracle, MongoDB | `Oracle.EntityFrameworkCore` and `MongoDB.EntityFrameworkCore` list 8, 9, 10 |

- Non-Microsoft providers have their own release cadence: read each provider's compatibility notes before upgrading EF Core.
- A relational provider pulls `Microsoft.EntityFrameworkCore.Relational` transitively; reference the patch version you want directly so bug fixes arrive.
- Some features are provider-specific: SQL Server temporal tables, `HierarchyId`, vector and full-text APIs; Cosmos partition-key and
  indexing-policy APIs. Check the provider before using one.

## Version gating checklist

1. Read the project's `TargetFramework` and the `Microsoft.EntityFrameworkCore` package version (csproj and `Directory.Packages.props`).
2. Check the feature's tag in this file or the covering file; do not emit anything newer than the installed major.
3. For EF Core 8 and 9 projects, state that support ended on Nov 10, 2026 and offer the upgrade path ([../migration/dotnet-upgrades.md](../migration/dotnet-upgrades.md)).
4. Never raise the EF Core version, the TFM or `LangVersion` on your own; propose it.
5. Name the provider before using provider-specific APIs, and confirm it supports the feature.

Related: [../runtime/versions.md](../runtime/versions.md), [../deprecations.md](../deprecations.md), [../pitfalls.md](../pitfalls.md).

## Sources

- https://learn.microsoft.com/en-us/ef/core/what-is-new/
- https://learn.microsoft.com/en-us/ef/core/what-is-new/ef-core-5.0/whatsnew
- https://learn.microsoft.com/en-us/ef/core/what-is-new/ef-core-6.0/whatsnew
- https://learn.microsoft.com/en-us/ef/core/what-is-new/ef-core-7.0/whatsnew
- https://learn.microsoft.com/en-us/ef/core/what-is-new/ef-core-8.0/whatsnew
- https://learn.microsoft.com/en-us/ef/core/what-is-new/ef-core-9.0/whatsnew
- https://learn.microsoft.com/en-us/ef/core/what-is-new/ef-core-10.0/whatsnew
- https://learn.microsoft.com/en-us/ef/core/what-is-new/ef-core-11.0/whatsnew
- https://learn.microsoft.com/en-us/ef/core/what-is-new/ef-core-9.0/breaking-changes
- https://learn.microsoft.com/en-us/ef/core/what-is-new/ef-core-10.0/breaking-changes
- https://learn.microsoft.com/en-us/ef/core/what-is-new/ef-core-11.0/breaking-changes
- https://learn.microsoft.com/en-us/ef/core/providers/
- https://dotnet.microsoft.com/en-us/platform/support/policy/dotnet-core

Verified against .NET SDK 11.0.100 documentation (C# 15, .NET 11) on 2026-12-02.
