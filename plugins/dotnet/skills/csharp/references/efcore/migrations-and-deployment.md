# EF Core migrations, deployment, compiled models and AOT

Creating and reviewing migrations, deploying them safely, team workflows, design-time context creation, compiled models, precompiled queries and Native AOT status.

Applies to: EF Core 6–11 (version tags inline). This skill never runs `dotnet ef`; the commands below are for the user to run.

## Contents

- [Tooling setup](#tooling-setup)
- [Command cheat sheet](#command-cheat-sheet)
- [Authoring migrations](#authoring-migrations)
- [Deployment strategies](#deployment-strategies)
- [Scripts and bundles](#scripts-and-bundles)
- [Applying migrations at startup](#applying-migrations-at-startup)
- [Teams and snapshot conflicts](#teams-and-snapshot-conflicts)
- [Design-time context creation](#design-time-context-creation)
- [Compiled models and precompiled queries](#compiled-models-and-precompiled-queries)
- [Native AOT status](#native-aot-status)
- [CI checks](#ci-checks)
- [Pitfalls](#pitfalls)
- [Sources](#sources)

## Tooling setup

- Install `dotnet-ef` as a local tool so the whole team and CI use the same version, and keep it on the same major as `Microsoft.EntityFrameworkCore`:

```text
dotnet new tool-manifest
dotnet tool install dotnet-ef --version <EF Core version>
dotnet ef --version
```

- The startup project must reference `Microsoft.EntityFrameworkCore.Design` (`PrivateAssets="all"`). From EF Core 11 the `Tools` and `Tasks` packages no longer bring `Design` in transitively: reference it directly.
- Multi-targeted projects must pass `--framework <tfm>` (EF Core 10+).
- EF Core 11: a `.config/dotnet-ef.json` file (searched up the directory tree) stores defaults such as `project`, `startupProject`, `framework`, `context`; command-line options win.
- When the `DbContext` lives in a class library, pass `--project <context project> --startup-project <app project>` (or set them in the config file).
- All tool logging goes to standard error from EF Core 11, so `dotnet ef migrations script` output on stdout is pure SQL.

## Command cheat sheet

| Goal | Command |
|---|---|
| Add a migration | `dotnet ef migrations add AddOrderReference` (`--output-dir`, `--namespace` to place it) |
| Remove the last migration | `dotnet ef migrations remove` (`--force` also reverts it locally; `--offline` in EF Core 11) |
| List migrations | `dotnet ef migrations list` (`--context "*"` for all contexts in EF Core 11) |
| Apply to a database (dev) | `dotnet ef database update [Migration]` |
| Create and apply in one step | `dotnet ef database update AddProducts --add` (EF Core 11, compiles the migration with Roslyn) |
| Script | `dotnet ef migrations script [From] [To] --idempotent --output artifacts/migrations.sql` |
| Bundle | `dotnet ef migrations bundle --output artifacts/efbundle` |
| Detect missing migration | `dotnet ef migrations has-pending-model-changes` (EF Core 8+) |
| Compiled model | `dotnet ef dbcontext optimize` |
| Precompiled queries | `dotnet ef dbcontext optimize --precompile-queries` |

Visual Studio equivalents: `Add-Migration`, `Remove-Migration`, `Update-Database`, `Script-Migration`, `Bundle-Migration`, `Optimize-DbContext`.

## Authoring migrations

- Review every generated migration before committing it; the scaffolder warns when an operation can lose data.
- A rename is generated as drop plus add: replace it with `migrationBuilder.RenameColumn(...)` or the data is lost.
- Raw SQL goes in `migrationBuilder.Sql(...)`, for objects EF does not model (views, triggers, procedures, full-text); use `EXEC('...')` when a statement must be first in a batch.
- Data operations: `InsertData`, `UpdateData`, `DeleteData` for fixed keyed rows; `Sql` for values computed from existing rows. Branch on `migrationBuilder.ActiveProvider` and throw for unknown providers.
- Do not use the current `DbContext` or entity classes inside a migration: old migrations must keep compiling after entities change.
- Transforming columns: add the new column nullable, populate it, make it required, then drop the old columns.
- Implement `Down` only when it can be correct; otherwise throw and require a backup restore.
- Most operations run in one transaction per migration; pass `suppressTransaction: true` to `Sql` for statements that cannot run in a transaction. EF Core 9 briefly wrapped all pending migrations in one transaction; EF Core 10 reverted that.
- Define a custom migration operation when a reusable operation needs provider-specific SQL generation.
- Do not edit the model snapshot by hand. Do not delete a migration from the middle of the sequence.
- EF Core 11: scaffolded migration classes are named from the full migration id (for example `_20261118152232_AddBlog`); disable CA1707 for `Migrations/*.cs` in `.editorconfig`.
- EF Core 11: `ExcludeForeignKeyFromMigrations()` keeps a relationship in the model without creating the database constraint.
- Removing a migration: if applied locally, `dotnet ef database update <Previous>` then `migrations remove` (or `remove --force`). Never remove a migration applied to a shared or production database: add a corrective migration.

```csharp
public partial class AddFullName : Migration
{
    protected override void Up(MigrationBuilder migrationBuilder)
    {
        migrationBuilder.AddColumn<string>(name: "FullName", table: "Customers", nullable: true);

        if (migrationBuilder.ActiveProvider == "Npgsql.EntityFrameworkCore.PostgreSQL")
        {
            migrationBuilder.Sql("""UPDATE "Customers" SET "FullName" = "FirstName" || ' ' || "LastName";""");
        }
        else
        {
            throw new NotSupportedException($"Data migration is not implemented for {migrationBuilder.ActiveProvider}.");
        }

        migrationBuilder.AlterColumn<string>(name: "FullName", table: "Customers", nullable: false, oldClrType: typeof(string), oldNullable: true);
    }

    protected override void Down(MigrationBuilder migrationBuilder)
    {
        migrationBuilder.DropColumn(name: "FullName", table: "Customers");
    }
}
```

## Deployment strategies

| Strategy | Use | SQL reviewable | Needs SDK and source | Migration lock | Runs seeding |
|---|---|---|---|---|---|
| SQL script | DBA-controlled or review-gated | Yes | No | No | No |
| Migration bundle | Automated deployment | No | No | Yes | Yes |
| `dotnet ef database update` | Local development and test | No | Yes | Yes | Yes |
| `Migrate` at runtime | Apps that accept the trade-offs | No | No | Yes | Yes |

- Prefer a bundle for automated deployment and an idempotent script when someone must review the SQL.
- Use a separate deployment identity with schema permissions; the application's runtime identity should only read and write data.
- Migration locking (EF Core 9+) is a database-wide lock held for the whole migration including seeding; its mechanism is provider specific (SQLite can leave an abandoned lock table after a crash).
- Always test migrations, including rollback, against a copy of production schema.
- Scripts and bundles update an existing database: provision the database itself separately.

## Scripts and bundles

```text
dotnet ef migrations script --idempotent --output artifacts/migrations.sql
dotnet ef migrations script AddNewTables AddAuditTable           # range
dotnet ef migrations script AddAuditTable AddNewTables           # from newer to older = rollback script
dotnet ef migrations bundle --self-contained --target-runtime linux-x64 --output artifacts/efbundle
```

- Idempotent scripts check the history table and apply only missing migrations; provider support varies (SQLite cannot generate them).
- Deploy the reviewed script itself, not a regenerated one. Generate rollback scripts next to forward scripts; rollbacks run `Down` and cannot restore dropped data.
- A bundle is a single executable that needs no SDK, EF tools or source; `--self-contained` also removes the runtime requirement. `--force` overwrites an existing bundle.
- Run a bundle with `./efbundle --connection "$DEPLOYMENT_CONNECTION_STRING"`; pass a migration name to roll back (`./efbundle PreviousMigration`, `0` reverts all).
- Set `ASPNETCORE_ENVIRONMENT` (or `DOTNET_ENVIRONMENT`) explicitly when generating and running a bundle: without it, design-time tooling uses `Development`, which may load development user secrets.
- Do not embed production connection strings in a bundle or commit them; pass them from the deployment system's secret store. Copy required `appsettings` files next to the bundle.
- Containers and CI/CD: build the bundle in the pipeline and run it as a one-shot job after the database is healthy; do not install the SDK in the application image and do not run migrations from every replica's entrypoint.
- A bundle cannot list its migrations or print its SQL; generate a script when review is required.
- `UseSeeding` runs after bundle and `database update` migrations, also after a downgrade: it must tolerate older schemas (including none when targeting `0`).

## Applying migrations at startup

```csharp
await using AsyncServiceScope scope = app.Services.CreateAsyncScope();
AppDbContext context = scope.ServiceProvider.GetRequiredService<AppDbContext>();
await context.Database.MigrateAsync(cancellationToken).ConfigureAwait(false);
```

- Avoid in multi-instance, high-availability or least-privilege production deployments: the app needs schema rights, nobody reviews the SQL, rollback is awkward, and instances race. A separate deployment step is preferred.
- Acceptable for single-instance apps, local development, tests and tools that accept startup migration.
- EF Core 9+: `MigrateAsync` takes a database-wide lock, so concurrent instances serialize instead of corrupting the database.
- EF Core 9+: `Migrate`, `MigrateAsync` and `database update` throw when the model has pending changes (`RelationalEventId.PendingModelChangesWarning`). Fix by adding a migration, replacing non-deterministic `HasData`
  values (`DateTime.Now`, `Guid.NewGuid()`) with static ones, or generating one migration set per provider.
- EF Core 9+: wrapping `Migrate` in an explicit transaction is not supported.
- EF Core 11: `Migrate` throws when the assembly contains no migrations (`RelationalEventId.MigrationsNotFound`); remove the call when you manage the schema another way.
- Never call `EnsureCreated` before `Migrate`; `EnsureCreated` bypasses migrations and makes `Migrate` fail. Use `EnsureCreated` only for tests and prototypes without migrations.
- Inspect state with `context.Database.GetPendingMigrationsAsync()`, `GetAppliedMigrationsAsync()`; `HasPendingModelChanges()` detects model drift (EF Core 8+).

## Teams and snapshot conflicts

- Migrations include a snapshot of the model: two branches that each add a migration produce a snapshot that omits the other branch's change. Coordinate to avoid parallel migrations.
- EF Core 11 records the latest migration id in the model snapshot, so diverged branches now produce a merge conflict in the snapshot file: treat it as a signal, not noise.
- Resolve diverged trees: abort the merge, remove your migration but keep your model changes (use source control to delete only the generated files), merge your teammate's work, then re-add your migration.
- Do not resolve by renaming or reordering migration files, and do not run `migrations remove` after parallel migrations were already merged into an invalid sequence.
- Reverting a commit does not change any database: roll back the database first (while the migration code still exists) or add a corrective migration.
- Squashing migrations has no automated command: back up, clear `__EFMigrationsHistory`, delete the folder, add a new initial migration, and insert one history row for it in databases that already have the schema.

## Design-time context creation

Tools look for a context in this order: an `IDesignTimeDbContextFactory<T>` (used first when found), the application's host services, a parameterless constructor.

```csharp
public sealed class AppDbContextFactory : IDesignTimeDbContextFactory<AppDbContext>
{
    public AppDbContext CreateDbContext(string[] args)
    {
        string connectionString = Environment.GetEnvironmentVariable("APP_DESIGN_CONNECTION")
            ?? "Host=localhost;Database=app_design";
        DbContextOptionsBuilder<AppDbContext> builder = new();
        builder.UseNpgsql(connectionString);
        return new AppDbContext(builder.Options);
    }
}
```

- A design-time factory suits a separate migrations project, contexts whose dependencies are not in DI, and non-runnable startup projects.
- Configure the same provider, model options and migrations assembly as at runtime, or migrations are scaffolded for a different model. Validate `args` and never assume an optional argument exists.
- Forward arguments to the app with `dotnet ef database update -- --environment Production`.
- Keep real secrets out of the factory; read them from the environment or user secrets.

## Compiled models and precompiled queries

- Compiled models (`dotnet ef dbcontext optimize`, EF Core 6) cut first-use startup time for large models (hundreds to thousands of entity types); small models gain little.
- EF Core 9+: a compiled model in the same assembly as the context is found automatically; before that add `UseModel(...Instance)`.
- The model must be regenerated after any model change. The `Microsoft.EntityFrameworkCore.Tasks` package (EF Core 9+) can regenerate it on build or publish.
- Limits: no global query filters, no lazy-loading or change-tracking proxies, value-converter methods must be public or internal, no custom `IModelCacheKeyFactory`.
- Precompiled queries (EF Core 9, experimental) find static LINQ queries at build time and emit C# interceptors with the final SQL and materializers:

```text
dotnet ef dbcontext optimize --precompile-queries
```

- Dynamic query composition (conditionally appended operators) cannot be precompiled; rewrite as separate static queries. Query expression syntax is unsupported. Value converters that capture state are unsupported.
- Any source change invalidates generated interceptors: generate in publish or CI, not in the inner dev loop. Generated code can be large and slow to produce.
- Precompiled queries without Native AOT are allowed and give the startup gain while keeping dynamic queries working.
- Measure cold start before adopting either: both remove one-time work at first context use (model building, query compilation), not per-request cost. Use `Microsoft.EntityFrameworkCore` metrics ([performance-and-testing.md](performance-and-testing.md#metrics)) to see whether queries still compile at run time.

## Native AOT status

- Native AOT and query precompilation are still labeled experimental and not suited for production in the EF Core documentation (the NativeAOT page was last updated 2026-06); the EF Core 10 and 11 what's-new pages announce no stabilization. Treat it as experimental.
- Typical setup (experimental):

```xml
<PropertyGroup>
  <PublishAot>true</PublishAot>
  <InterceptorsNamespaces>$(InterceptorsNamespaces);Microsoft.EntityFrameworkCore.GeneratedInterceptors</InterceptorsNamespaces>
</PropertyGroup>
<ItemGroup>
  <PackageReference Include="Microsoft.EntityFrameworkCore.Tasks" PrivateAssets="all" />
</ItemGroup>
```

- With `PublishAot` set, the Tasks package generates the compiled model and precompiled queries during publish. Otherwise control it with `EFScaffoldModelStage` and `EFPrecompileQueriesStage` (`publish`, `build` or `none`; default `publish`).
- EF Core 9 and 10 also needed `EFOptimizeContext`; it was removed in EF Core 11.
- Every project that needs generated files must reference the Tasks package (not transitive); set a `RuntimeIdentifier` when generating at publish; the context project must be self-sufficient (use a design-time factory).
- Publishing still reports trimming and AOT warnings; a `CS9137` error may need explicit newer `Microsoft.CodeAnalysis` workspace packages.
- Providers must support precompiled queries: check the provider's docs. For other AOT concerns see [../aot/aspnetcore-and-hosting-aot.md](../aot/aspnetcore-and-hosting-aot.md) and [../aot/aot-friendly-patterns.md](../aot/aot-friendly-patterns.md).

## CI checks

- Run `dotnet ef migrations has-pending-model-changes` in CI, or a test that asserts `context.Database.HasPendingModelChanges()` is false (the test must build the context with the real provider).
- Generate `migrations script --idempotent` as a build artifact and gate deployment on review.
- Apply migrations to a throwaway database (Testcontainers) in CI to prove the whole chain works ([../testing-recipes.md](../testing-recipes.md)).
- Regenerate the compiled model in the pipeline (or via the Tasks package) so it never drifts from the model.

## Pitfalls

| Problem | Fix |
|---|---|
| Column rename lost data | Edit the migration to `RenameColumn` |
| `Migrate()` in every replica at startup | Bundle or script as a deployment job |
| Pending-model-changes exception in production | `has-pending-model-changes` in CI; deterministic `HasData` |
| Migration written with entity types | Use `migrationBuilder` only |
| Bundle loaded development secrets | Set `ASPNETCORE_ENVIRONMENT` explicitly |
| Parallel branches both added migrations | Re-create the later migration after merging |
| Tool and package majors differ | Pin `dotnet-ef` to the EF Core version |
| Compiled model stale after a model edit | Regenerate (or use the Tasks package) |
| Dynamic query under AOT | Split into static queries |

## Sources

- https://learn.microsoft.com/en-us/ef/core/managing-schemas/migrations/managing
- https://learn.microsoft.com/en-us/ef/core/managing-schemas/migrations/applying
- https://learn.microsoft.com/en-us/ef/core/managing-schemas/migrations/teams
- https://learn.microsoft.com/en-us/ef/core/cli/dbcontext-creation
- https://learn.microsoft.com/en-us/ef/core/cli/msbuild
- https://learn.microsoft.com/en-us/ef/core/performance/advanced-performance-topics
- https://learn.microsoft.com/en-us/ef/core/performance/nativeaot-and-precompiled-queries
- https://learn.microsoft.com/en-us/ef/core/what-is-new/ef-core-9.0/whatsnew
- https://learn.microsoft.com/en-us/ef/core/what-is-new/ef-core-9.0/breaking-changes
- https://learn.microsoft.com/en-us/ef/core/what-is-new/ef-core-10.0/breaking-changes
- https://learn.microsoft.com/en-us/ef/core/what-is-new/ef-core-11.0/whatsnew
- https://learn.microsoft.com/en-us/ef/core/what-is-new/ef-core-11.0/breaking-changes

Verified against .NET SDK 11.0.100 documentation (C# 15, .NET 11) on 2026-12-02.
