# EF Core modeling

Entity configuration, keys, relationships, owned and complex types, JSON columns, collections, converters, inheritance, filters, temporal tables and seeding.

Applies to: EF Core 6–11 (version tags inline)

## Contents

- [Configuration styles](#configuration-styles)
- [Keys and generated values](#keys-and-generated-values)
- [Relationships](#relationships)
- [Owned types and complex types](#owned-types-and-complex-types)
- [JSON columns](#json-columns)
- [Primitive collections](#primitive-collections)
- [Value converters and comparers](#value-converters-and-comparers)
- [Inheritance](#inheritance)
- [Shadow and indexer properties](#shadow-and-indexer-properties)
- [Concurrency tokens](#concurrency-tokens)
- [Query filters](#query-filters)
- [Temporal tables](#temporal-tables)
- [Seeding](#seeding)
- [Entity shape, records and nullability](#entity-shape-records-and-nullability)
- [Performance notes](#performance-notes)
- [Pitfalls](#pitfalls)
- [Sources](#sources)

## Configuration styles

Three layers, strongest last: conventions, data annotations, Fluent API. A Fluent API call overrides an attribute, which overrides a convention.

- Put configuration in `IEntityTypeConfiguration<T>` classes, one per entity, and apply them in `OnModelCreating`.
- Keep entities free of persistence attributes where practical; use Fluent API for relational detail (table names, indexes, column types).

```csharp
internal sealed class OrderConfiguration : IEntityTypeConfiguration<Order>
{
    public void Configure(EntityTypeBuilder<Order> builder)
    {
        builder.ToTable("orders");
        builder.HasKey(o => o.Id);
        builder.Property(o => o.Reference).HasMaxLength(40).IsRequired();
        builder.Property(o => o.Total).HasPrecision(18, 2);
        builder.HasIndex(o => o.Reference).IsUnique();
        builder.HasOne(o => o.Customer).WithMany(c => c.Orders).HasForeignKey(o => o.CustomerId);
    }
}

protected override void OnModelCreating(ModelBuilder modelBuilder)
{
    modelBuilder.ApplyConfigurationsFromAssembly(typeof(AppDbContext).Assembly);
}
```

- `ApplyConfigurationsFromAssembly` finds configuration types by reflection; since EF Core 9 it also instantiates non-public constructors.
  Experimental Native AOT support relies on a compiled model generated at publish, see
  [migrations-and-deployment.md](migrations-and-deployment.md#compiled-models-and-precompiled-queries) and [../aot/aot-friendly-patterns.md](../aot/aot-friendly-patterns.md).
- Pre-convention configuration (EF Core 6+) sets defaults for a type everywhere:

```csharp
protected override void ConfigureConventions(ModelConfigurationBuilder configurationBuilder)
{
    configurationBuilder.Properties<string>().HaveMaxLength(256);
    configurationBuilder.Properties<decimal>().HavePrecision(18, 2);
    configurationBuilder.Properties<OrderStatus>().HaveConversion<string>();
}
```

- Also from EF Core 6: `[Unicode]`, `[Precision]`, `[EntityTypeConfiguration]`. From EF Core 5: `[Index]`, `[Keyless]`, `[BackingField]`.
- A type in an inheritance hierarchy is mapped only if it has a `DbSet` or a `modelBuilder.Entity<T>()` call; EF does not scan for derived types.

## Keys and generated values

- By convention a property named `Id` or `<Type>Id` is the key; a non-composite `short`, `int`, `long` or `Guid` key gets a value generated on add.
- SQL Server numeric keys become `IDENTITY` columns; `Guid` keys are generated client-side as sequential GUIDs.
- Defaults and computed columns:

```csharp
builder.Property(o => o.CreatedAt).HasDefaultValueSql("now()");           // PostgreSQL; SQL Server: "getutcdate()"
builder.Property(o => o.Status).HasDefaultValue(OrderStatus.Pending).HasSentinel(OrderStatus.Unspecified); // HasSentinel: EF Core 8+
builder.Property(c => c.DisplayName).HasComputedColumnSql("\"LastName\" || ', ' || \"FirstName\"", stored: true);
```

- EF uses the CLR default as the "not set" sentinel: a database default is applied only when the property equals the CLR default. For `bool`, enums and
  numbers whose default is valid data, change the sentinel with `HasSentinel` (EF Core 8+) or use a nullable backing field.
- `ValueGeneratedNever()` turns off generation for a key you assign yourself; `ValueGeneratedOnAddOrUpdate()` plus `SetAfterSaveBehavior(PropertySaveBehavior.Save)` lets you supply values.
- Inserting explicit values into SQL Server identity columns fails by default.
- Keys with value converters can use generated values from EF Core 7. Strongly typed ids are possible but add friction; use them only when the type safety pays off.
- TPC hierarchies need keys unique across tables: a database sequence (SQL Server default), client-generated GUIDs or hi-lo; plain `IDENTITY` does not work.
- Date/time columns get no automatic generation: use `HasDefaultValueSql` for creation time and a trigger or an interceptor for update time ([setup-and-lifetime.md](setup-and-lifetime.md#interceptors)).
- SQL Server: name default constraints with `HasDefaultValueSql(sql, "DF_name")` or `UseNamedDefaultConstraints()` (EF Core 10); the next migration renames every existing default constraint.

## Relationships

```csharp
// One-to-many: required FK, cascade delete by default for required relationships.
builder.HasOne(o => o.Customer).WithMany(c => c.Orders).HasForeignKey(o => o.CustomerId).IsRequired();

// Many-to-many with skip navigations (EF Core 5+): EF creates the join table.
modelBuilder.Entity<Post>().HasMany(p => p.Tags).WithMany(t => t.Posts);

// Many-to-many with a payload on the join entity.
modelBuilder.Entity<Post>()
    .HasMany(p => p.Tags).WithMany(t => t.Posts)
    .UsingEntity<PostTag>(
        right => right.HasOne(pt => pt.Tag).WithMany().HasForeignKey(pt => pt.TagId),
        left => left.HasOne(pt => pt.Post).WithMany().HasForeignKey(pt => pt.PostId));
```

- Required or optional is decided by the foreign key's nullability (or `IsRequired`); with nullable reference types, a non-nullable FK property means required.
- Collection navigations: initialize to an empty collection, keep them non-nullable, never `null`.
- Give every relationship an explicit foreign key property and explicit principal and dependent ends; do not rely on conventions for non-trivial models.
- Set delete behavior deliberately (`OnDelete(DeleteBehavior.Restrict)` where cascades are unwanted).
- Required navigation plus a query filter on the principal can silently drop dependents; see [Query filters](#query-filters).
- `ExcludeForeignKeyFromMigrations()` (EF Core 11): keep the relationship in the model but create no database constraint; the index is still created.
- Prefer eager loading or projections over lazy loading; lazy loading proxies hide N+1 queries ([querying-and-tracking.md](querying-and-tracking.md)).

## Owned types and complex types

Complex types (EF Core 8) model value objects; they are the recommended choice for table splitting and JSON over owned entity types.

| Aspect | Owned entity type | Complex type |
|---|---|---|
| Identity | Hidden key, reference semantics | None, value semantics |
| Share one instance in two properties | Not allowed | Allowed (values are copied) |
| .NET type | Reference types | Class, record, struct (struct: EF Core 10) |
| Storage | Own table, table splitting or JSON | Container table or JSON column |
| Navigations to entities | Allowed | Not allowed |
| `ExecuteUpdate` | Not supported | Supported (EF Core 10 for JSON) |

```csharp
public record Address
{
    public required string Line1 { get; init; }
    public required string City { get; init; }
    public required string PostCode { get; init; }
}

modelBuilder.Entity<Customer>(b =>
{
    b.ComplexProperty(c => c.Address);                         // required, columns Address_City ...
    b.ComplexProperty(c => c.SecondaryAddress);                // optional when nullable (EF Core 10)
});
```

- Complex types are not discovered by convention: use `[ComplexType]` or `ComplexProperty`. They cannot have a `DbSet` and cannot be queried alone.
- Make complex types immutable (`record`, `readonly struct`) and change them with `with`; EF still tracks per-property changes.
- An optional complex type needs at least one required property (or a configured discriminator).
- EF Core 10: optional complex types, structs, `ComplexCollection` (collections of reference types, relational providers require `ToJson`), JSON mapping, `ExecuteUpdate` support;
  column names are uniquified and use the full path (breaking).
- EF Core 11: complex types with TPT and TPC, `Property(e => e.Details.Description)`, keys and indexes on complex properties (`HasIndex(c => c.Address.PostCode)`), Cosmos support.
- EF Core 8 limits (collections, nullable, JSON) are lifted in later releases as listed above; check the project's version.
- Owned types remain the tool when the value needs its own table or navigations: `OwnsOne`, `OwnsMany`. An owned instance can be assigned to only one navigation (EF Core 11 throws otherwise).

## JSON columns

- EF Core 7: owned types mapped with `ToJson()` (call it on the aggregate root of the owned graph); SQL Server first, then providers.
- EF Core 8: JSON on SQLite (`json_extract`, `json_set`), array element access, queries over embedded collections.
- EF Core 10: complex types with `ToJson`; SQL Server 2025 and Azure SQL (`UseAzureSql` or compatibility level 170) use the native `json` type by default.
- EF Core 11: `EF.Functions.JsonPathExists`, JSON indexes on SQL Server 2025.

```csharp
modelBuilder.Entity<Customer>().ComplexProperty(c => c.Address, b => b.ToJson());
modelBuilder.Entity<Distributor>().ComplexCollection(d => d.ShippingCenters, b => b.ToJson());

int updated = await context.Blogs.ExecuteUpdateAsync(
    s => s.SetProperty(b => b.Details.Views, b => b.Details.Views + 1),
    cancellationToken).ConfigureAwait(false);
```

- Provider support differs: SQL Server and SQLite are covered by the EF Core docs; PostgreSQL has its own JSON support in the Npgsql docs. Confirm the provider's notes for the feature and version.
- Existing `nvarchar(max)` JSON columns become `json` on the first migration after moving to compatibility level 170 or `UseAzureSql`; opt out with `HasColumnType("nvarchar(max)")`.
- JSON is a good fit for document-like values read and written with the parent; use tables when you filter, join or index on the data heavily.

## Primitive collections

- EF Core 8: `IEnumerable<T>` (arrays, lists) of primitives map to a JSON column by convention; `Contains` and `Any` translate to JSON functions. EF Core 9 adds read-only collection types.
- Configure facets with `PrimitiveCollection(e => e.Tags)`; since EF Core 11 `Property` no longer turns a collection member into a primitive collection.
- Collections of primitives that need their own table require an owned wrapper type.

## Value converters and comparers

```csharp
builder.Property(o => o.Status).HasConversion<string>().HasMaxLength(20);

builder.Property(p => p.Tags).HasConversion(
    v => JsonSerializer.Serialize(v, AppJsonContext.Default.ListString),
    v => JsonSerializer.Deserialize(v, AppJsonContext.Default.ListString) ?? new List<string>(),
    new ValueComparer<List<string>>(
        (a, b) => a!.SequenceEqual(b!),
        v => v.Aggregate(0, (hash, item) => HashCode.Combine(hash, item.GetHashCode())),
        v => v.ToList()));
```

- A converter maps a model type to a provider type through two expression trees; `HasConversion<TProvider>()` picks a built-in converter.
- Mutable reference types (lists, arrays, `byte[]`) need a `ValueComparer<T>` so change detection and snapshots work.
- Limits: `null` is never passed to a converter; you cannot query into members of the converted type; one property maps to one column; converters cannot use the current `DbContext`.
- Use source-generated JSON ([../runtime/json-serialization.md](../runtime/json-serialization.md)) inside converters for AOT-safe code.
- Prefer a JSON column or complex type over a serializing converter when you need to query inside the value.
- For `DateTime`, store UTC and set `DateTimeKind.Utc` on read with a converter.

## Inheritance

| Strategy | Configure | Use when |
|---|---|---|
| TPH (default) | `HasDiscriminator` | Default; best general performance; nullable derived columns |
| TPT (EF Core 5) | `UseTptMappingStrategy()` | Only when external constraints require it; usually slower |
| TPC (EF Core 7) | `UseTpcMappingStrategy()` | Queries mostly target single leaf types and benchmarks beat TPH |

- TPH is the default and usually fine; do not add TPC complexity without a measured gain. Querying many types through the base type favors TPH.
- TPC: no table for abstract types; every table repeats the base columns; no database foreign key can target the base type.
- Configure the discriminator name, type and values with `HasDiscriminator<string>("kind").HasValue<Cat>("cat")`; mark it `IsComplete(false)` if the column may hold unmapped values.
- Query filters can be defined only on the root type of a hierarchy.

## Shadow and indexer properties

```csharp
builder.Property<DateTime>("LastSeenAt");                       // shadow property, no CLR member
DateTime seen = context.Entry(order).Property<DateTime>("LastSeenAt").CurrentValue;
List<Order> recent = await context.Orders
    .Where(o => EF.Property<DateTime>(o, "LastSeenAt") > cutoff)
    .ToListAsync(cancellationToken).ConfigureAwait(false);
```

- Shadow properties exist only in the model; use them for audit columns and foreign keys you do not want on the entity.
- Shared-type entity types with indexer properties (`Dictionary<string, object>` property bags, EF Core 5) fit dynamic schemas; they have no compile-time safety.

## Concurrency tokens

```csharp
builder.Property(o => o.Version).IsRowVersion();                 // SQL Server rowversion; [Timestamp] on byte[]
builder.Property(o => o.ETag).IsConcurrencyToken();              // application-managed token you assign yourself
```

- On `SaveChanges`, the token is added to the `WHERE` clause; zero rows affected throws `DbUpdateConcurrencyException` (also on deletes).
- EF Core 8: a `long` or `ulong` property configured with `IsRowVersion()` maps to `rowversion` (earlier versions used `HasConversion<byte[]>()`).
- Resolve conflicts by reading `entry.CurrentValues`, `entry.OriginalValues` and `await entry.GetDatabaseValuesAsync(cancellationToken)`, merging, then setting
  `entry.OriginalValues.SetValues(databaseValues)` and retrying; or simply reload and ask the user.
- `ExecuteUpdate` and `ExecuteDelete` do not check tokens: filter on the token yourself and check the returned row count.
- Alternative: repeatable read or snapshot isolation inside a short transaction.

## Query filters

```csharp
modelBuilder.Entity<Blog>().HasQueryFilter(b => !b.IsDeleted);                       // one filter per type before EF Core 10

modelBuilder.Entity<Blog>()                                                          // EF Core 10: named filters
    .HasQueryFilter("SoftDeletionFilter", b => !b.IsDeleted)
    .HasQueryFilter("TenantFilter", b => b.TenantId == _tenantId);

List<Blog> all = await context.Blogs.IgnoreQueryFilters(["SoftDeletionFilter"]).ToListAsync(cancellationToken).ConfigureAwait(false);
```

- A filter applies to every query on the type, including `Include`. `IgnoreQueryFilters()` disables all; pass names to disable some (EF Core 10).
- Before EF Core 10: combine conditions with `&&` in one `HasQueryFilter` call; a second call replaces the first.
- Multi-tenancy: capture the tenant id as a field of the context so the filter reads the current instance's value.
- A filter inside an `IEntityTypeConfiguration` has no context instance: use a dummy context field as a workaround, or configure in `OnModelCreating`.
- Required navigation to a filtered entity makes EF use an inner join, dropping rows; make the navigation optional or add matching filters on both ends.
- Not supported in compiled models; filters only on the hierarchy root; EF does not detect filter cycles.
- Soft delete: convert `Deleted` entries to `Modified` with `IsDeleted = true` in a `SaveChangesAsync` override or interceptor.
- Filters are not a security boundary on their own: raw SQL and `IgnoreQueryFilters` bypass them.

## Temporal tables

SQL Server and Azure SQL only (EF Core 6+).

```csharp
modelBuilder.Entity<Employee>().ToTable("Employees", b => b.IsTemporal(t =>
{
    t.HasPeriodStart("ValidFrom");
    t.HasPeriodEnd("ValidTo");
    t.UseHistoryTable("EmployeeHistory");
}));

List<Employee> asOf = await context.Employees.TemporalAsOf(pointInTimeUtc).ToListAsync(cancellationToken).ConfigureAwait(false);
```

- Operators: `TemporalAsOf`, `TemporalAll`, `TemporalFromTo`, `TemporalBetween`, `TemporalContainedIn`; times are UTC.
- Temporal queries are no-tracking. To restore a row, mark the loaded entity `Added` and save.
- Period columns are shadow properties by default (read with `EF.Property<DateTime>`); EF Core 11 maps them to CLR properties with `HasPeriodStart(e => e.PeriodStart)`.
- Period columns are always generated by SQL Server: never set them.

## Seeding

- Recommended: `UseSeeding` and `UseAsyncSeeding` (EF Core 9) on the options builder. They run on `EnsureCreated`, `Migrate`, `dotnet ef database update` and migration bundles, under the migration lock, and must be idempotent.
- Implement `UseSeeding` even if you use only async APIs: the tools and bundles call the synchronous delegate. SQL scripts run no seeding.
- `HasData` (model-managed data) is for small static reference rows: keys must be supplied, values must be deterministic (no `DateTime.Now`, `Guid.NewGuid()`),
  and changes become `InsertData`/`UpdateData`/`DeleteData` in a migration. Non-deterministic values cause the pending-model-changes error on `Migrate` (EF Core 9+).
- Do not seed from normal application startup on multi-instance deployments; use a migration bundle or a deployment job ([migrations-and-deployment.md](migrations-and-deployment.md)).

```csharp
options.UseNpgsql(connectionString)
    .UseSeeding((context, _) =>
    {
        if (!context.Set<Country>().Any())
        {
            context.Set<Country>().Add(new Country { Name = "Canada" });
            context.SaveChanges();
        }
    })
    .UseAsyncSeeding(async (context, _, cancellationToken) =>
    {
        if (!await context.Set<Country>().AnyAsync(cancellationToken).ConfigureAwait(false))
        {
            context.Set<Country>().Add(new Country { Name = "Canada" });
            await context.SaveChangesAsync(cancellationToken).ConfigureAwait(false);
        }
    });
```

## Entity shape, records and nullability

- Entities are `class`es with `required` or constructor-bound members; the docs use immutable `record`s for complex types (value semantics, `with`), not for entities. Prefer classes for entities.
- Constructor binding is by convention: parameter names and types match mapped properties (camelCase to PascalCase); navigations cannot be bound; private setters keep properties mapped and keys store-generated.
- Nullable reference types: a non-nullable property makes a required column, a nullable one an optional column. Enabling NRT on an existing project flips optional columns to required and generates migrations.
- Initialize with `required` (C# 11+) or constructor binding; initialize navigations with `= null!` only when EF always sets them; collections non-null.
- `DbSet<T>` properties may be left uninitialized (EF Core 7+ suppresses the warning) or written as `=> Set<T>()`.
- Keyless types are never tracked; use them for views and SQL results.

## Performance notes

- Model shape drives query cost: TPH needs no joins across a hierarchy, TPT joins one table per level, and a JSON column avoids joins but cannot use ordinary indexes (except where the provider supports JSON indexes, EF Core 11 on SQL Server 2025).
- Add indexes for columns used in filters, joins and `OrderBy`; every extra index slows writes, so confirm with the query plan.
- Give strings a `HasMaxLength` and decimals a `HasPrecision`: unbounded `nvarchar(max)` columns cannot be indexed and decimals without precision get provider defaults.
- Keep entities small: split rarely read large columns into a related entity or project them out; vector properties are not loaded by default on SQL Server in EF Core 11.
- Large models (hundreds of entity types) pay a startup cost building the model: use a compiled model ([migrations-and-deployment.md](migrations-and-deployment.md#compiled-models-and-precompiled-queries)); small models do not need it.
- Value converters run per row: keep them cheap and avoid serializing converters on hot, wide result sets.

## Pitfalls

| Problem | Fix |
|---|---|
| Rename generated as drop plus add | Edit the migration to `RenameColumn` |
| Mutable converted value not detected as changed | Add a `ValueComparer<T>` |
| Complex type used with `OwnsOne`-style navigation | Use an owned type or an entity |
| Same address instance assigned to two owned navigations | Use complex types |
| Optional complex type with no required property | Add one or configure a discriminator |
| Soft-delete filter hides rows from required joins | Make navigation optional or filter both sides |
| `HasData` with `DateTime.Now` | Static values or `UseSeeding` |
| Collections typed `Property(...)` on EF Core 11 | `PrimitiveCollection(...)` |
| TPT chosen for convenience | Start with TPH, measure |

See also [../pitfalls.md](../pitfalls.md), [../language/nullability.md](../language/nullability.md), [../language/types-and-records.md](../language/types-and-records.md).

## Sources

- https://learn.microsoft.com/en-us/ef/core/modeling/complex-types
- https://learn.microsoft.com/en-us/ef/core/modeling/inheritance
- https://learn.microsoft.com/en-us/ef/core/modeling/value-conversions
- https://learn.microsoft.com/en-us/ef/core/modeling/generated-properties
- https://learn.microsoft.com/en-us/ef/core/modeling/data-seeding
- https://learn.microsoft.com/en-us/ef/core/modeling/constructors
- https://learn.microsoft.com/en-us/ef/core/querying/filters
- https://learn.microsoft.com/en-us/ef/core/saving/concurrency
- https://learn.microsoft.com/en-us/ef/core/providers/sql-server/temporal-tables
- https://learn.microsoft.com/en-us/ef/core/miscellaneous/nullable-reference-types
- https://learn.microsoft.com/en-us/ef/core/what-is-new/ef-core-8.0/whatsnew
- https://learn.microsoft.com/en-us/ef/core/what-is-new/ef-core-10.0/whatsnew
- https://learn.microsoft.com/en-us/ef/core/what-is-new/ef-core-11.0/whatsnew

Verified against .NET SDK 11.0.100 documentation (C# 15, .NET 11) on 2026-12-02.
