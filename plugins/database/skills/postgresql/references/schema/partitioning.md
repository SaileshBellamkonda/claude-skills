# Partitioning

Declarative RANGE, LIST and HASH partitioning: designing keys, creating and pre-creating partitions, attaching and
detaching without long locks, pruning, and when not to partition; open it when a table is expected to outgrow memory or
needs cheap bulk removal of old data.

Applies to: PostgreSQL 15 to 19 (current to 19.0)

## Contents

- [When to partition](#when-to-partition)
- [Choosing the method and key](#choosing-the-method-and-key)
- [Creating partitions](#creating-partitions)
- [Primary keys and unique constraints](#primary-keys-and-unique-constraints)
- [Default partition](#default-partition)
- [Pre-creating partitions](#pre-creating-partitions)
- [Attach without a scan](#attach-without-a-scan)
- [Detach and drop](#detach-and-drop)
- [Indexes per partition](#indexes-per-partition)
- [Pruning](#pruning)
- [Statistics and maintenance](#statistics-and-maintenance)
- [Limitations](#limitations)
- [Sources](#sources)

## When to partition

The docs: the benefits "will normally be worthwhile only when a table would otherwise be very large"; a rule of thumb is that
the table should exceed the server's physical memory. Partition for one of these reasons, not for tidiness:

- old data is removed or archived in bulk (detach and drop a partition instead of a huge `DELETE` and `VACUUM`);
- most queries filter on the partition key, so pruning cuts the scanned data;
- the hot partition's indexes fit in memory while the whole table's do not.

Do not partition when:

- the table fits in memory and queries use indexes well (partitioning adds planning cost and constraints);
- queries rarely filter on the key (every query then visits every partition);
- you need a primary key or foreign target that cannot contain the partition key;
- you would create thousands of partitions: the planner copes with "up to a few thousand" only if queries prune to a few,
  and every session that touches a partition loads its metadata ("Never just assume that more partitions are better").

Partitioning by the column most common in `WHERE` clauses is the usual best choice. Partial indexes are not a substitute.
For automated creation and retention, see [pg_partman.md](../libs/pg_partman/pg_partman.md).

## Choosing the method and key

| Method | Choose when | Bounds |
|---|---|---|
| `RANGE` | time series, ids, anything with retention | `FROM (inclusive) TO (exclusive)`; `MINVALUE`/`MAXVALUE` |
| `LIST` | a small set of discrete values (tenant, region) | `IN (...)`; one key column; one `NULL` partition at most |
| `HASH` | even spread when no natural range exists | `WITH (MODULUS m, REMAINDER r)`; each modulus is a factor of the next larger |

- Range and hash keys take up to 32 columns or expressions by default; list takes exactly one. Range and list need a B-tree
  operator class, hash a hash operator class.
- A generated column cannot be part of the partition key.
- Consider hash over list when the number of key values may grow. Splitting hash partitions means detaching one and
  creating two with doubled moduli.
- An update that changes the key moves the row to another partition.
- `BEFORE ROW INSERT` triggers cannot change the target partition.

## Creating partitions

Write timestamp bounds with an explicit UTC offset. A zoneless `TIMESTAMPTZ` literal is read in the session `TimeZone`, and a
bound is evaluated once, when the partition is created, so the same script run under another session setting would create
different partitions.

```sql
CREATE TABLE sales.events (
	id UUID NOT NULL DEFAULT uuidv7(),
	occurred_at TIMESTAMPTZ NOT NULL,
	payload JSONB NOT NULL,
	CONSTRAINT pk_events PRIMARY KEY (id, occurred_at)
) PARTITION BY RANGE (occurred_at);

CREATE TABLE sales.events_2026_12 PARTITION OF sales.events
	FOR VALUES FROM ('2026-12-01 00:00:00+00') TO ('2027-01-01 00:00:00+00');

CREATE TABLE sales.events_by_region (
	region TEXT NOT NULL,
	id BIGINT NOT NULL
) PARTITION BY LIST (region);

CREATE TABLE sales.events_by_region_eu PARTITION OF sales.events_by_region FOR VALUES IN ('eu', 'uk');

CREATE TABLE sales.accounts (
	id BIGINT GENERATED ALWAYS AS IDENTITY,
	CONSTRAINT pk_accounts PRIMARY KEY (id)
) PARTITION BY HASH (id);

CREATE TABLE sales.accounts_h0 PARTITION OF sales.accounts FOR VALUES WITH (MODULUS 4, REMAINDER 0);
```

- Bound expressions must be variable-free; they may be volatile (`CURRENT_TIMESTAMP` is evaluated once) but write literals.
- Once `MINVALUE` or `MAXVALUE` is used for one column, later columns must use it too: `(10, MINVALUE, MINVALUE)`.
- Sub-partition by adding `PARTITION BY` to a `PARTITION OF` statement.
- Partitions must have exactly the parent's columns; `CHECK` and `NOT NULL` are inherited and cannot be `NO INHERIT`.
- `PARTITION OF` takes `ACCESS EXCLUSIVE` on the parent. `ATTACH PARTITION` takes only `SHARE UPDATE EXCLUSIVE` on it.
- Unlogged partitioned tables are disallowed (since 18); storage parameters are set on leaf partitions, not the parent.
- An identity column on a partitioned table also fills rows inserted directly into a partition (since 17); before 17 only
  inserts through the parent get a value, and a direct insert into the partition fails with a not-null violation.

## Primary keys and unique constraints

A `PRIMARY KEY`, `UNIQUE` constraint or unique index on a partitioned table must include every partition key column, and no
partition key may be an expression or function call. The key `(id)` on a table partitioned by `occurred_at` is rejected;
use `(id, occurred_at)`.

- Uniqueness is therefore per partition key value: two rows with the same `id` but different `occurred_at` are both
  allowed. When `id` must be globally unique, rely on `uuidv7()`/identity generation, not on the constraint.
- The same rule covers multi-level hierarchies: include every partition key of the target and every descendant.
- `EXCLUDE` constraints must include the partition key columns compared with equality (since 17).
- A foreign key from another table to `(id)` cannot reference the composite key; reference the full key or use a logical
  reference ([constraints-keys.md](constraints-keys.md#logical-references-across-schemas)).
- Foreign keys may be `NOT VALID` on partitioned tables (since 18).

## Default partition

`DEFAULT` catches rows that match no partition (list and range only, never hash); without it such rows raise an error.

- Creating or attaching a partition scans the default partition under `ACCESS EXCLUSIVE` to prove it holds no rows for the
  new bounds; add a `CHECK` on the default that excludes the new bounds to skip the scan.
- **`DETACH PARTITION ... CONCURRENTLY` is not allowed when the table has a default partition.** If the table must be
  detached online, do not create a default partition; instead pre-create enough partitions and alert on insert errors.
- A default partition hides missing-partition bugs by absorbing rows into one growing partition.

## Pre-creating partitions

- Create partitions ahead of time (a scheduled job, a migration, or [pg_partman.md](../libs/pg_partman/pg_partman.md)); an
  insert with no matching partition and no default fails.
- Create them as plain tables first, load or check, then attach; build the indexes concurrently on the standalone table
  ([indexes.md](indexes.md#indexes-on-partitioned-tables)).

```sql
DO $$
DECLARE
	v_start TIMESTAMPTZ;
	v_month INTEGER;
BEGIN
	FOR v_month IN 0..3 LOOP
		v_start := date_trunc('month', now() AT TIME ZONE 'UTC') AT TIME ZONE 'UTC' + make_interval(months => v_month);
		EXECUTE format(
			'CREATE TABLE IF NOT EXISTS sales.%I PARTITION OF sales.events FOR VALUES FROM (%L) TO (%L)',
			'events_' || to_char(v_start AT TIME ZONE 'UTC', 'YYYY_MM'),
			to_char(v_start AT TIME ZONE 'UTC', 'YYYY-MM-DD') || ' 00:00:00+00',
			to_char((v_start AT TIME ZONE 'UTC') + INTERVAL '1 month', 'YYYY-MM-DD') || ' 00:00:00+00');
	END LOOP;
END
$$;
```

The `AT TIME ZONE 'UTC'` conversions keep month boundaries on UTC whatever the session `TimeZone` is.

## Attach without a scan

`ATTACH PARTITION` validates every row against the bound unless a valid `CHECK` constraint already proves it.

```sql
CREATE TABLE sales.events_2027_01 (LIKE sales.events INCLUDING DEFAULTS INCLUDING CONSTRAINTS);
ALTER TABLE sales.events_2027_01
	ADD CONSTRAINT chk_events_2027_01_bounds
	CHECK (occurred_at >= '2027-01-01 00:00:00+00' AND occurred_at < '2027-02-01 00:00:00+00');
-- load and verify data, create indexes
ALTER TABLE sales.events ATTACH PARTITION sales.events_2027_01
	FOR VALUES FROM ('2027-01-01 00:00:00+00') TO ('2027-02-01 00:00:00+00');
ALTER TABLE sales.events_2027_01 DROP CONSTRAINT chk_events_2027_01_bounds;
```

- Locks: `SHARE UPDATE EXCLUSIVE` on the parent, `ACCESS EXCLUSIVE` on the table being attached and on any default partition.
- The shortcut fails when a partition key is an expression and the partition does not accept `NULL`. For a list partition
  that rejects `NULL`, add `NOT NULL` on the key column too (unless the key is an expression).
- The attached table needs the parent's `NOT NULL` and `CHECK` constraints (not marked `NO INHERIT`), and you must own it.
- Foreign tables are not verified; foreign key constraints are not considered.
- `ATTACH` and `DETACH` cannot be combined with other subcommands in one `ALTER TABLE`.

## Detach and drop

```sql
ALTER TABLE sales.events DETACH PARTITION sales.events_2026_01 CONCURRENTLY;
-- after an interrupted run:
ALTER TABLE sales.events DETACH PARTITION sales.events_2026_01 FINALIZE;
```

| Form | Lock | Restrictions |
|---|---|---|
| `DETACH PARTITION p` | `ACCESS EXCLUSIVE` on the parent; `SHARE` on tables with foreign keys to the parent | none |
| `DETACH PARTITION p CONCURRENTLY` (since 14) | `SHARE UPDATE EXCLUSIVE` on the parent; `ACCESS EXCLUSIVE` on the partition only in a second transaction | not in a transaction block, so not from a function, procedure or `DO` block, and not when the table has a default partition |
| `... FINALIZE` | completes an interrupted concurrent detach | at most one partition per table can be pending detach |

- `CONCURRENTLY` waits for transactions that could see the partition, in two internal transactions; a cancelled run leaves the
  partition pending, finished by `FINALIZE`.
- Run it as its own statement from a migration or job, never wrapped in `BEGIN`. A tool that wraps every migration in a
  transaction fails here.
- `DROP TABLE` on a partition takes `ACCESS EXCLUSIVE` on the parent; detach first, archive or aggregate, then drop.

## Indexes per partition

- An index created on the parent is created on every partition and on later ones; the parent index is virtual.
- A partition may carry extra indexes of its own (for example a BRIN on the newest partition only).
- Build online with `ON ONLY` plus per-partition `CONCURRENTLY` and `ALTER INDEX ... ATTACH PARTITION`
  ([indexes.md](indexes.md#indexes-on-partitioned-tables)); `CREATE INDEX CONCURRENTLY` on the parent is not supported.
- Indexes on the key are not needed for pruning; pruning uses the bounds.

## Pruning

`enable_partition_pruning` is on by default. Pruning compares the query's conditions on the key with the partition bounds.

- Plan-time pruning removes partitions for constants; `EXPLAIN` shows `Subplans Removed`. Partitions removed at plan time are
  still locked at the start of execution.
- Execution-time pruning handles values known only at run time (prepared parameters, subquery results, parameterized
  nested-loop joins); `EXPLAIN ANALYZE` shows pruned nodes as `(never executed)`.
- A condition that wraps the key in a function or cast (`date_trunc('day', occurred_at) = ...`) does not prune; compare the
  raw column to range bounds.
- `constraint_exclusion` (default `partition`) is the older mechanism based on `CHECK` constraints and works only at plan
  time with constants or external parameters.

## Statistics and maintenance

- Autovacuum never processes the partitioned parent, only its leaves. Run `ANALYZE sales.events` on the parent yourself so
  parent-level statistics exist.
- `VACUUM` and `ANALYZE` on a partitioned table process its children too (since 18); add `ONLY` to process just the parent.
- Dropping old data is detach then drop; there is no row-level cleanup to vacuum.
- `COPY ... TO` accepts a partitioned table (since 19); before, use `COPY (SELECT ...)`.

## Limitations

- `TRUNCATE ONLY` on a partitioned table always errors; `ONLY` for constraints works only while no partitions exist, except
  for `UNIQUE` and `PRIMARY KEY`.
- `ALTER TABLE ... ADD ... USING INDEX` is not supported on partitioned tables.
- Temporary and permanent relations cannot mix in one partition tree; a partition has only one parent.
- `MERGE PARTITIONS` and `SPLIT PARTITION` were not found in the pages read for versions 15 to 19; treat them as unavailable
  and use detach, create and attach.

## Sources

- https://www.postgresql.org/docs/current/ddl-partitioning.html
- https://www.postgresql.org/docs/current/sql-createtable.html
- https://www.postgresql.org/docs/current/sql-altertable.html
- https://www.postgresql.org/docs/current/sql-createindex.html
- https://www.postgresql.org/docs/current/datatype-datetime.html
- https://www.postgresql.org/docs/release/17.0/
- https://www.postgresql.org/docs/release/18.0/
- https://www.postgresql.org/docs/release/19.0/

Verified against PostgreSQL 19.0 on 2026-12-06.
