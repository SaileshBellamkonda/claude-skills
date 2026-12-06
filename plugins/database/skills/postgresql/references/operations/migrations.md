# Schema migrations

Writing safe, repeatable migrations: versioned versus idempotent scripts, lock levels of each `ALTER TABLE` form, online patterns for columns, constraints and indexes, backfills, and how migration tools and container images pick up script files; open it before writing or reviewing any DDL that runs against a live database.

Applies to: PostgreSQL 15 to 19 (current to 19.0)

## Contents

- [Rules](#rules)
- [Versioned versus idempotent scripts](#versioned-versus-idempotent-scripts)
- [Script header: timeouts](#script-header-timeouts)
- [Lock levels per ALTER TABLE form](#lock-levels-per-alter-table-form)
- [Adding columns](#adding-columns)
- [Constraints without long locks](#constraints-without-long-locks)
- [Indexes online](#indexes-online)
- [Renames and type changes: expand and contract](#renames-and-type-changes-expand-and-contract)
- [Enum values](#enum-values)
- [Backfills in batches](#backfills-in-batches)
- [Partitions](#partitions)
- [Tools and file extensions](#tools-and-file-extensions)
- [Finding what blocks a migration](#finding-what-blocks-a-migration)
- [Sources](#sources)

## Rules

- Every schema change is a script in version control; never change a live schema by hand.
- Set `lock_timeout` at the top of every migration and retry, instead of letting a DDL wait indefinitely in the lock
  queue (where it also blocks every later query on the table).
- Split a migration by lock type: quick metadata changes in one script, `CREATE INDEX CONCURRENTLY` and validations in
  their own scripts (they cannot or should not share a transaction).
- Prefer additive changes (expand), deploy the code, then remove the old shape (contract). Never rename or retype in
  one step on a table with traffic.
- Test each migration on a copy with production-sized data and read the lock and timing, not only the result.
- DDL is transactional in PostgreSQL (except `CREATE INDEX CONCURRENTLY`, `REINDEX CONCURRENTLY`, `VACUUM`, `REPACK`
  and a few more); wrap multi-statement changes in `BEGIN ... COMMIT` so a failure leaves nothing half-applied.

## Versioned versus idempotent scripts

| Style | Use for | How it stays safe |
|---|---|---|
| Versioned (numbered, applied once, recorded in a history table) | Production schema changes | The tool records the version; a changed applied file is an error |
| Idempotent (`IF NOT EXISTS`, `CREATE OR REPLACE`, guarded `DO` blocks) | Seed data, routines, grants, repeatable objects, and bootstrap scripts that may rerun | The script converges to the same state when run again |

`IF NOT EXISTS` checks the name only. `CREATE TABLE IF NOT EXISTS sales.orders (...)` leaves an existing table
untouched even if its columns, defaults or constraints differ, and reports a notice, not an error. The same holds for
`CREATE INDEX IF NOT EXISTS` (a same-named index with different columns survives) and `CREATE SCHEMA`/`CREATE EXTENSION
IF NOT EXISTS`. Consequences:

- A changed table definition needs an `ALTER TABLE` migration; editing the `CREATE TABLE` script does nothing on an
  existing database.
- Columns: `ALTER TABLE sales.orders ADD COLUMN IF NOT EXISTS note TEXT;` (still name only).
- Constraints have no `IF NOT EXISTS`; guard them with a catalog lookup. Use `to_regclass()` and lowercase constraint
  names (unquoted identifiers fold to lowercase, so a lookup for `'USERS'` misses `users`).

```sql
DO $$
BEGIN
	IF NOT EXISTS (
		SELECT 1
		FROM pg_constraint AS c
		WHERE c.conrelid = to_regclass('sales.orders')
			AND c.conname = 'chk_orders_total_amount'
	) THEN
		ALTER TABLE sales.orders
			ADD CONSTRAINT chk_orders_total_amount CHECK (total_amount >= 0) NOT VALID;
	END IF;
END
$$;
```

- Routines are naturally idempotent with `CREATE OR REPLACE FUNCTION`/`PROCEDURE`; changing a function's return type or
  parameter list needs `DROP FUNCTION` first. Triggers: `CREATE OR REPLACE TRIGGER` (since 14).
- Do not use `IF EXISTS ... UPDATE ... ELSE INSERT` for seed rows: it races. Use `INSERT ... ON CONFLICT DO NOTHING` or
  `DO UPDATE` (see [dml-upsert-copy.md](../sql/dml-upsert-copy.md)).

## Script header: timeouts

```sql
SET lock_timeout = '5s';          -- give up instead of queuing behind a long transaction
SET statement_timeout = '15min';  -- cap runaway statements; 0 disables
SET idle_in_transaction_session_timeout = '1min';
```

- `lock_timeout` applies to each lock attempt separately, explicit or implicit; it is useless when set to the same or a
  larger value than a nonzero `statement_timeout`.
- Use `SET LOCAL` inside the migration transaction when the connection is pooled in transaction mode; a plain `SET`
  would leak to the next client.
- `transaction_timeout` (since 17) bounds the whole transaction.
- Do not put these in `postgresql.conf`; they would affect every session.
- On `lock timeout` errors (SQLSTATE `55P03`) the runner retries the migration, ideally with a back-off, after the
  blocking transaction ends (find it with `pg_stat_activity`, see [concurrency-locking.md](../sql/concurrency-locking.md)).

## Lock levels per ALTER TABLE form

Rule from the docs: `ACCESS EXCLUSIVE` unless noted; with several subcommands the strictest applies. Only an
`ACCESS EXCLUSIVE` lock blocks plain `SELECT`.

| Form | Lock | Scans or rewrites the table |
|---|---|---|
| `ADD COLUMN` (nullable, no default, or non-volatile default) | `ACCESS EXCLUSIVE` (brief) | No rewrite |
| `ADD COLUMN` with volatile default, `GENERATED ... STORED`, identity, or domain with constraints | `ACCESS EXCLUSIVE` | Full rewrite |
| `ADD COLUMN ... GENERATED ALWAYS AS (...)` virtual (since 18) | `ACCESS EXCLUSIVE` (brief) | Never rewrites |
| `DROP COLUMN` | `ACCESS EXCLUSIVE` (brief) | No rewrite; space reclaimed later by a rewrite |
| `ALTER COLUMN SET DEFAULT` / `DROP DEFAULT` | `ACCESS EXCLUSIVE` (brief) | No; affects only later rows |
| `ALTER COLUMN SET NOT NULL` | `ACCESS EXCLUSIVE` | Scans, unless a valid `CHECK (col IS NOT NULL)` proves it |
| `ADD CONSTRAINT ... CHECK` (valid) | `ACCESS EXCLUSIVE` | Scans |
| `ADD CONSTRAINT ... CHECK ... NOT VALID` | `ACCESS EXCLUSIVE` (brief) | No scan |
| `ADD CONSTRAINT ... FOREIGN KEY` (valid) | `SHARE ROW EXCLUSIVE` on both tables | Scans and checks every row |
| `ADD CONSTRAINT ... FOREIGN KEY ... NOT VALID` | `SHARE ROW EXCLUSIVE` on both tables | No scan, commits at once |
| `VALIDATE CONSTRAINT` | `SHARE UPDATE EXCLUSIVE` (plus `ROW SHARE` on the referenced table for a foreign key) | Scans, does not block writes |
| `ADD PRIMARY KEY` / `UNIQUE` | `ACCESS EXCLUSIVE` | Builds an index |
| `ADD PRIMARY KEY / UNIQUE USING INDEX` | `ACCESS EXCLUSIVE` (brief) | No index build; primary key may still scan for nulls |
| `ALTER COLUMN TYPE` | `ACCESS EXCLUSIVE` | Rewrite unless binary-coercible; indexes rebuilt |
| `ALTER COLUMN SET EXPRESSION` | `ACCESS EXCLUSIVE` | Stored column rewritten; virtual (since 18) not |
| `ADD GENERATED AS IDENTITY` | `ACCESS EXCLUSIVE` | Rewrite when added to a table with rows |
| `SET STATISTICS`, `SET (n_distinct = ...)` | `SHARE UPDATE EXCLUSIVE` | No |
| `SET (fillfactor/autovacuum_*/toast_*/parallel_workers = ...)` | `SHARE UPDATE EXCLUSIVE` | No |
| `ENABLE`/`DISABLE TRIGGER` | `SHARE ROW EXCLUSIVE` | No |
| `SET TABLESPACE`, `SET LOGGED`/`UNLOGGED`, `SET ACCESS METHOD` | `ACCESS EXCLUSIVE` | Rewrite |
| `RENAME`, `SET SCHEMA` | `ACCESS EXCLUSIVE` (brief) | No; cannot combine with other subcommands |
| `ATTACH PARTITION` | `SHARE UPDATE EXCLUSIVE` on the parent, `ACCESS EXCLUSIVE` on the attached table and the default partition | Scans the new partition unless a matching valid `CHECK` exists |
| `DETACH PARTITION CONCURRENTLY` | `SHARE UPDATE EXCLUSIVE` first, `ACCESS EXCLUSIVE` on the partition only at the end | No; not with a default partition, not in a transaction block |
| `CREATE INDEX` | `SHARE` (blocks writes) | Builds |
| `CREATE INDEX CONCURRENTLY`, `REINDEX CONCURRENTLY` | `SHARE UPDATE EXCLUSIVE` | Two scans, waits for old transactions |

Notes: "brief" locks are still queued behind running transactions; a long-running `SELECT` before your `ALTER` blocks
the `ALTER`, and the `ALTER` then blocks everything behind it. That is why `lock_timeout` is mandatory. Rewriting forms
can need up to double the disk space and are not MVCC-safe for snapshots taken before the rewrite.

## Adding columns

```sql
-- No rewrite: nullable, or a constant/non-volatile default (stored in metadata)
ALTER TABLE sales.orders ADD COLUMN currency_code TEXT NOT NULL DEFAULT 'USD';

-- Rewrites the whole table: volatile default
ALTER TABLE sales.orders ADD COLUMN touched_at TIMESTAMPTZ NOT NULL DEFAULT clock_timestamp();
```

- For a volatile value, add the column nullable with no default, backfill in batches, then add the default and the
  constraint (below).
- A non-volatile default such as `now()` evaluates once at `ALTER` time and applies the same value to existing rows.
- `ADD COLUMN ... GENERATED ALWAYS AS (expr) STORED` and identity columns rewrite the table; the virtual form (since
  18) never does. Before 18 add a nullable column, backfill, and keep it current with a trigger or generated stored
  column on a new table.
- Use `GENERATED ALWAYS AS IDENTITY` instead of `SERIAL`/`BIGSERIAL` for new tables.

## Constraints without long locks

Pattern: add `NOT VALID` (brief lock, no scan), then `VALIDATE CONSTRAINT` (scan under `SHARE UPDATE EXCLUSIVE`, writes
continue). New rows are checked from the moment the constraint exists.

```sql
-- Foreign key
ALTER TABLE sales.order_lines
	ADD CONSTRAINT fk_order_lines_orders FOREIGN KEY (order_id)
	REFERENCES sales.orders (order_id) NOT VALID;
ALTER TABLE sales.order_lines VALIDATE CONSTRAINT fk_order_lines_orders;

-- Check
ALTER TABLE sales.orders
	ADD CONSTRAINT chk_orders_total_amount CHECK (total_amount >= 0) NOT VALID;
ALTER TABLE sales.orders VALIDATE CONSTRAINT chk_orders_total_amount;
```

`NOT NULL` on an existing column:

```sql
-- 15 to 17, and works everywhere: a valid CHECK lets SET NOT NULL skip its scan
ALTER TABLE sales.orders ADD CONSTRAINT chk_orders_customer_id_nn CHECK (customer_id IS NOT NULL) NOT VALID;
ALTER TABLE sales.orders VALIDATE CONSTRAINT chk_orders_customer_id_nn;
ALTER TABLE sales.orders ALTER COLUMN customer_id SET NOT NULL;       -- no scan: the CHECK proves it
ALTER TABLE sales.orders DROP CONSTRAINT chk_orders_customer_id_nn;

-- Since 18: NOT NULL is a named constraint that can itself be NOT VALID
ALTER TABLE sales.orders ADD NOT NULL customer_id NOT VALID;          -- named orders_customer_id_not_null
ALTER TABLE sales.orders VALIDATE CONSTRAINT orders_customer_id_not_null;
```

- `NOT VALID` is allowed only for foreign key, `CHECK` and (since 18) not-null constraints.
- Unique and primary keys: build the index first, then attach it.

```sql
CREATE UNIQUE INDEX CONCURRENTLY uq_orders_order_no ON sales.orders (order_no);
ALTER TABLE sales.orders ADD CONSTRAINT uq_orders_order_no UNIQUE USING INDEX uq_orders_order_no;
```

  `USING INDEX` cannot use an expression or partial index and is not supported on partitioned tables; a primary key
  still scans once for nulls unless the columns are already `NOT NULL`.
- `NOT ENFORCED` (since 18) records a check or foreign key without checking it; `ALTER TABLE ... ALTER CONSTRAINT ...
  [NOT] ENFORCED` switches it (foreign keys since 18, `CHECK` constraints since 19).

## Indexes online

```sql
-- Outside a transaction block, own script
CREATE INDEX CONCURRENTLY idx_orders_customer_id ON sales.orders (customer_id);
```

- `CREATE INDEX CONCURRENTLY` cannot run inside a transaction block (so not inside a migration tool's wrapping
  transaction, and not inside a function or `DO` block). It does two table scans and waits for older transactions; it
  needs `SHARE UPDATE EXCLUSIVE` only. Only one concurrent build per table at a time; no concurrent build on a
  partitioned parent (build on each partition, then create the parent index with `ONLY` and attach).
- If it fails or is cancelled it leaves an `INVALID` index (visible as `INVALID` in `\d`, `pg_index.indisvalid = false`)
  that still costs write overhead. Drop it and retry, or `REINDEX INDEX CONCURRENTLY`:

```sql
SELECT c.relname
FROM pg_index AS i
JOIN pg_class AS c ON c.oid = i.indexrelid
WHERE NOT i.indisvalid;

DROP INDEX CONCURRENTLY IF EXISTS sales.idx_orders_customer_id;
CREATE INDEX CONCURRENTLY idx_orders_customer_id ON sales.orders (customer_id);
```

- A failed unique build keeps enforcing uniqueness while invalid, which can reject inserts; clean it up promptly.
- `IF NOT EXISTS` on `CREATE INDEX` matches only the name: an invalid index of that name makes the retry a no-op. Drop
  the invalid one first.
- `REINDEX CONCURRENTLY` leftovers are named `..._ccnew` or `..._ccold`; see
  [maintenance.md](maintenance.md#reindex). Choice of index types: [indexes.md](../schema/indexes.md).
- Replace an index online: create the new one concurrently, switch, `DROP INDEX CONCURRENTLY` the old one. Dropping an
  index that backs a constraint needs `ALTER TABLE ... DROP CONSTRAINT`.

## Renames and type changes: expand and contract

Renaming a column or table breaks every running statement that mentions the old name, and `ALTER COLUMN TYPE` usually
rewrites the table under `ACCESS EXCLUSIVE`. Do it in phases:

1. Expand: add the new column (nullable); deploy code that writes both and reads the old one.
2. Keep both in step: a trigger, or the application, copies old to new for new writes.
3. Backfill existing rows in batches (next section).
4. Validate: add `NOT NULL` or `CHECK` via `NOT VALID` then `VALIDATE`; compare counts.
5. Switch reads to the new column; deploy.
6. Contract: drop the old column in a later release (`DROP COLUMN` is cheap but the code must be gone).

```sql
-- Phase 1 for a rename status -> order_status
ALTER TABLE sales.orders ADD COLUMN order_status TEXT;
-- Phase 2: trigger function tr_orders_sync_status keeps order_status = status on INSERT/UPDATE
```

- A direct `ALTER COLUMN TYPE` is safe when it is binary coercible with no `USING` change (for example
  `varchar(n)` to `TEXT`): no table rewrite, and indexes are not rebuilt when the collation is unchanged. A collation
  change always rebuilds the indexes.
- Views, generated columns, policies and routines that reference a column block its retype; drop and recreate them in
  the same transaction.
- A `RENAME` of a table is metadata only but breaks callers; offer a view with the old name during the transition
  (see [naming-and-layout.md](../conventions/naming-and-layout.md)).

## Enum values

```sql
ALTER TYPE sales.order_status ADD VALUE IF NOT EXISTS 'refunded' AFTER 'shipped';
```

- A value added inside a transaction block cannot be used until that transaction commits; put the `ADD VALUE` in its
  own script and use the value in a later one. (Since 17, a value added by `ALTER TYPE` can be used in the same
  transaction if the type was created in that transaction.)
- Values cannot be removed; `ALTER TYPE ... RENAME VALUE old TO new` renames in place. For value sets that change,
  prefer `TEXT` with a named `CHECK` (change it with `NOT VALID` then `VALIDATE`); see
  [data-types.md](../schema/data-types.md).

## Backfills in batches

One `UPDATE` over a large table holds row locks for the whole run, bloats the table and floods WAL. Update in bounded
batches, commit between them, and throttle.

```sql
-- Run outside a transaction block so COMMIT works (a DO block called at top level may commit)
DO $$
DECLARE
	v_rows BIGINT;
BEGIN
	LOOP
		WITH batch AS (
			SELECT o.order_id
			FROM sales.orders AS o
			WHERE o.order_status IS NULL
			ORDER BY o.order_id
			LIMIT 5000
			FOR UPDATE
		)
		UPDATE sales.orders AS o
		SET order_status = o.status
		FROM batch AS b
		WHERE o.order_id = b.order_id;

		GET DIAGNOSTICS v_rows = ROW_COUNT;
		EXIT WHEN v_rows = 0;
		COMMIT;
		PERFORM pg_sleep(0.1);
	END LOOP;
END
$$;
```

- Needs an index (or a cheap scan) on the predicate so each batch is fast; the loop ends when no row matches.
- Never put `COMMIT` in a `SECURITY DEFINER` or `SET`-clause procedure or inside an `EXCEPTION` block.
- Do not hold the migration in a tool-managed transaction: the batches would not release locks. Run it as a separate
  non-transactional script or from application code.
- Watch dead tuples and replication lag; `VACUUM` between large phases ([maintenance.md](maintenance.md)).
- For a one-off bulk load into a new table use `COPY`, then create indexes and constraints after
  ([dml-upsert-copy.md](../sql/dml-upsert-copy.md)).

## Partitions

- Attach without a long lock: create the table like the parent, load it, add a `CHECK` matching the bound
  (`NOT VALID`, then `VALIDATE`), then `ATTACH PARTITION`; the valid `CHECK` lets the attach skip its scan, and the
  `CHECK` can be dropped afterwards.
- Detach online with `DETACH PARTITION ... CONCURRENTLY` (not with a default partition, not in a transaction block);
  if cancelled, finish with `DETACH PARTITION ... FINALIZE`. At most one partition per table can be pending detach.
- More in [partitioning.md](../schema/partitioning.md).

## Tools and file extensions

- Migration tools choose files by extension, so configure the tool for `.pgsql` rather than renaming files: Flyway's
  `sqlMigrationSuffixes` defaults to `[".sql"]` (set `[".sql", ".pgsql"]`); Sqitch's `extension` defaults to `sql`.
  Details in [script-structure.md](../conventions/script-structure.md#the-pgsql-suffix-and-tools).
- The official `postgres` container image runs scripts mounted in `/docker-entrypoint-initdb.d/` only when it
  initializes an empty data directory, and only for `*.sh`, `*.sql` and `*.sql.gz` (newer image documentation may list
  more compressed variants); other extensions, including `.pgsql`, are ignored, so a seed script with another suffix
  silently does nothing. Existing data volumes skip the folder entirely. Check the image's README for the current list.
- A tool that wraps each migration in a transaction cannot run `CREATE INDEX CONCURRENTLY`, `REINDEX CONCURRENTLY`,
  `VACUUM`, `REPACK` or batch `COMMIT` loops: mark those migrations non-transactional in the tool, or run them
  separately.
- Keep a history table written by the tool, never edit an applied migration, and fix mistakes with a new migration.
- Review each new table against the wiki's "Don't Do This" list before merging: `timestamptz` not `timestamp`; identity
  columns not `serial`; `TEXT` (with a named `CHECK` for a real limit) not `char(n)` or default `varchar(n)`;
  `numeric` not `money`; lower-case unquoted identifiers; no rules and no table inheritance (use triggers and native
  partitioning); `NOT EXISTS` not `NOT IN`; half-open ranges not `BETWEEN` on timestamps; no `trust` authentication
  over TCP. The `schemalint` tool listed on the wiki's development articles page checks a schema against that list.
- Down migrations are rarely safe for data changes; prefer forward fixes and tested restores
  ([backup-upgrade-replication.md](backup-upgrade-replication.md)).

## Finding what blocks a migration

When a DDL hangs or hits `lock_timeout`, find the blocker before retrying:

```sql
SELECT a.pid, pg_blocking_pids(a.pid) AS blocked_by, a.state, a.wait_event_type,
	now() - a.xact_start AS xact_age, left(a.query, 80) AS query
FROM pg_stat_activity AS a
WHERE cardinality(pg_blocking_pids(a.pid)) > 0;

SELECT l.relation::regclass AS relation, l.mode, l.pid FROM pg_locks AS l WHERE NOT l.granted;
```

- For intermittent lock problems set `log_lock_waits = on` and tune `deadlock_timeout` so slow lock acquisition is
  logged; set `application_name` per transaction to trace a blocker to its code path.
- Terminate a blocker only deliberately (`pg_cancel_backend()` first, then `pg_terminate_backend()`).

## Sources

- https://www.postgresql.org/docs/19/sql-altertable.html
- https://www.postgresql.org/docs/19/sql-createindex.html
- https://www.postgresql.org/docs/19/sql-reindex.html
- https://www.postgresql.org/docs/19/explicit-locking.html
- https://www.postgresql.org/docs/19/runtime-config-client.html
- https://www.postgresql.org/docs/19/sql-altertype.html
- https://www.postgresql.org/docs/release/17.0/
- https://www.postgresql.org/docs/release/18.0/
- https://hub.docker.com/_/postgres
- https://documentation.red-gate.com/fd/reference/configuration/flyway-namespace/flyway-sql-migration-suffixes-setting
- https://sqitch.org/docs/manual/sqitch-configuration/
- https://wiki.postgresql.org/wiki/Performance_Optimization
- https://wiki.postgresql.org/wiki/Development_Articles
- https://wiki.postgresql.org/wiki/Don%27t_Do_This
- https://wiki.postgresql.org/wiki/Lock_Monitoring

Verified against PostgreSQL 19.0 on 2026-12-06.
