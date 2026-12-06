# PostgreSQL pitfalls

Frequent mistakes in PostgreSQL scripts, SQL and PL/pgSQL, each with the symptom or error text, the fix and the
reference that explains it. Scan the category that matches the task before writing, reviewing or fixing.

Applies to: PostgreSQL 15 to 19 (current to 19.0)

## Contents

- [How to use this list](#how-to-use-this-list)
- [Scripts and conventions](#scripts-and-conventions)
- [Schema and types](#schema-and-types)
- [Indexes](#indexes)
- [SQL](#sql)
- [PL/pgSQL and routines](#plpgsql-and-routines)
- [Transactions and concurrency](#transactions-and-concurrency)
- [Security](#security)
- [Performance and monitoring](#performance-and-monitoring)
- [Migrations and operations](#migrations-and-operations)
- [Testing and tooling](#testing-and-tooling)
- [Sources](#sources)

## How to use this list

Each row is **Mistake**, **Fix**, **Link**. Error texts are quoted as the server prints them, so a search for the message
lands on the row.

## Scripts and conventions

| Mistake | Fix | Link |
|---|---|---|
| Catalog lookup with uppercase literals (`WHERE nspname = 'CORE'`, `UPPER(nspname) = 'CORE'`): never matches, or matches by accident, because unquoted names are stored lower case | `to_regnamespace('core') IS NULL`, `to_regclass('core.users')`; lowercase literals otherwise | [script-structure.md](conventions/script-structure.md#dependency-verification) |
| Quoted mixed-case identifiers (`"CustomerId"`): every later reference must quote and match case | Lower snake_case, never quoted | [naming-and-layout.md](conventions/naming-and-layout.md#casing) |
| `CREATE TABLE IF NOT EXISTS` with a changed column list: the change is silently skipped on an existing table | Change existing tables with `ALTER TABLE ... ADD COLUMN IF NOT EXISTS` or a migration | [script-structure.md](conventions/script-structure.md#idempotent-ddl) |
| `CREATE OR REPLACE FUNCTION` with a new return type or renamed parameter: "cannot change return type of existing function" / "cannot change name of input parameter" | `DROP FUNCTION` the old signature, recreate, re-run its `ALTER OWNER`, `REVOKE`, `GRANT`, `COMMENT` | [script-structure.md](conventions/script-structure.md#idempotent-ddl) |
| Changing a routine's argument list with `CREATE OR REPLACE`: creates an overload, the old one stays callable | Drop the old signature explicitly in the same script | [routines.md](conventions/routines.md) |
| `CREATE TYPE` / `CREATE DOMAIN` in a re-run script: "type ... already exists" | Guard in a `DO` block with `to_regtype(...) IS NULL` | [script-structure.md](conventions/script-structure.md#idempotent-ddl) |
| Running scripts with plain `psql -f`: psql continues after an error and exits 0 | `psql -X -v ON_ERROR_STOP=1 -f`; add `-1` when the script has no `CONCURRENTLY` | [script-structure.md](conventions/script-structure.md#running-scripts) |
| `SET app.user = 'x'`: "syntax error at or near "user"" (`user` is reserved; also in `ALTER ROLE ... SET`) | `SELECT set_config('app.user', 'x', true)` or `SET "app.user" = 'x'` | [audit-and-access.md](conventions/audit-and-access.md#the-actor-chain-and-appuser) |
| `current_setting('app.user')` without `missing_ok`: "unrecognized configuration parameter "app.user"" when the app never set it (in defaults, triggers, RLS policies) | `NULLIF(current_setting('app.user', true), '')` | [audit-and-access.md](conventions/audit-and-access.md#the-actor-chain-and-appuser) |
| Session-level `SET`/`set_config(..., false)` for the actor behind a transaction-mode pooler: the value leaks to the next client | `set_config('app.user', $1, true)` per transaction | [pgbouncer.md](libs/pgbouncer/pgbouncer.md) |
| `uuidv7()` on a server below 18: "function uuidv7() does not exist" | Assert the version; below 18 use `uuid_generate_v4()` from `uuid-ossp` | [script-structure.md](conventions/script-structure.md#extensions) |
| `CREATE EXTENSION uuid-ossp` without quotes: syntax error at the hyphen | `CREATE EXTENSION IF NOT EXISTS "uuid-ossp"` | [script-structure.md](conventions/script-structure.md#extensions) |

## Schema and types

| Mistake | Fix | Link |
|---|---|---|
| `varchar(n)` by default: arbitrary limits fail in production, and changing them needs DDL | `TEXT` plus a named `CHECK (char_length(col) <= n)` where the limit is a real rule | [data-types.md](schema/data-types.md) |
| `char(n)`: values are space-padded and comparisons ignore trailing spaces | `TEXT`, with a `CHECK` for fixed length | [data-types.md](schema/data-types.md) |
| `timestamp` (without time zone) for events: wrong across time zones and DST | `TIMESTAMPTZ` | [data-types.md](schema/data-types.md) |
| `money`: output and input depend on `lc_monetary`; fractional cents are rounded | `NUMERIC(p, s)` plus a currency column | [data-types.md](schema/data-types.md) |
| `serial`/`bigserial`: separate sequence ownership and grants, extra privileges to manage | `GENERATED ALWAYS AS IDENTITY`, or `UUID DEFAULT uuidv7()` | [data-types.md](schema/data-types.md) |
| Enum for a value set that changes: values cannot be removed, and adding one in a transaction cannot be used in that transaction | `TEXT` + `CHECK (... IN (...))`, or a lookup table | [decision-guides.md](decision-guides.md#value-sets) |
| Foreign keys across schemas: couples schema lifecycles and blocks rebuilding one schema | Logical reference plus a non-nil UUID `CHECK`, documented in the comment | [audit-and-access.md](conventions/audit-and-access.md#cross-schema-references) |
| A table with `updated_at` but no update trigger: the column keeps its insert value | `CREATE OR REPLACE TRIGGER tr_<table>_audit_columns BEFORE UPDATE ... WHEN (OLD.* IS DISTINCT FROM NEW.*)` | [audit-and-access.md](conventions/audit-and-access.md#the-audit-column-trigger) |
| "Use `NOW()` only with `TIMESTAMPTZ`" advice in triggers: `now()` is `CURRENT_TIMESTAMP`, the transaction start, for any type | Use `now()`; `clock_timestamp()` only for wall-clock time inside long transactions | [audit-and-access.md](conventions/audit-and-access.md#audit-columns) |
| citext for case-insensitive keys on 18+ without considering collations | A nondeterministic ICU collation (LIKE works on them since 18), or a unique index on `lower(col)` | [data-types.md](schema/data-types.md) |
| Relying on the default foreign-key action: it is `NO ACTION`, not `RESTRICT`. Since 18, `ON DELETE RESTRICT` violations raise SQLSTATE 23001 ("violates RESTRICT setting"), not 23503 | Write `ON DELETE RESTRICT` explicitly; handle 23001 and 23503 | [constraints-keys.md](schema/constraints-keys.md#foreign-keys) |
| `PRIMARY KEY (id)` on a partitioned table: "... constraint on partitioned table must include all partitioning columns" | Include every partition key column in primary and unique keys | [partitioning.md](schema/partitioning.md#primary-keys-and-unique-constraints) |
| A default partition on a table you detach online: `DETACH PARTITION ... CONCURRENTLY` fails | No default partition; pre-create partitions ahead of time | [partitioning.md](schema/partitioning.md#default-partition) |
| Partition bounds written without a zone (`'2026-12-01'`): read in the session `TimeZone` | Explicit UTC bounds: `'2026-12-01 00:00:00+00'` | [partitioning.md](schema/partitioning.md#creating-partitions) |
| `GENERATED ALWAYS AS (expr)` without a kind: VIRTUAL since 18 (STORED was the only kind before) | Write `STORED` for anything indexed, constrained or replicated | [json-and-search.md](schema/json-and-search.md#generated-columns) |
| `SET NOT NULL` on a large table scans it under `ACCESS EXCLUSIVE` | 15 to 17: add a `CHECK (col IS NOT NULL) NOT VALID`, validate it, then `SET NOT NULL`; 18+: add the not-null constraint `NOT VALID` and validate it | [constraints-keys.md](schema/constraints-keys.md#not-null-constraints) |

## Indexes

| Mistake | Fix | Link |
|---|---|---|
| Foreign key without an index on the referencing columns: slow joins, and every parent delete or key update scans the child | `CREATE INDEX ... ON child (fk_cols)`; the linter reports `fk-index` | [indexes.md](schema/indexes.md) |
| Index on `(data->'status')` expected to serve `data @> '{"status":"x"}'`: it does not | GIN on `data` (`jsonb_path_ops` for containment only), or an expression index matched by `data->>'status' = 'x'` | [json-and-search.md](schema/json-and-search.md) |
| `'x' = ANY(tags)` expected to use a GIN index on `tags`: it cannot | `tags @> ARRAY['x']` | [json-and-search.md](schema/json-and-search.md) |
| Partial index whose predicate the query does not repeat (`WHERE is_active` missing in the query): the index is not used | Repeat the predicate literally in the query or function | [indexes.md](schema/indexes.md) |
| `lower(email) = $1` with an index on `email`: not used | Expression index on `lower(email)` | [indexes.md](schema/indexes.md) |
| A failed `CREATE INDEX CONCURRENTLY` left behind: the index is `INVALID`, still maintained on writes, never used | `DROP INDEX CONCURRENTLY` and recreate, or `REINDEX INDEX CONCURRENTLY`; find them with `pg_index.indisvalid = false` | [indexes.md](schema/indexes.md) |
| Random UUID v4 keys on a large, write-heavy table: scattered B-tree inserts and WAL | `uuidv7()` (time-ordered) on 18+ | [data-types.md](schema/data-types.md) |
| `CREATE INDEX sales.idx_x ON sales.t (...)`: syntax error at "." | Qualify only the table; the index lands in the table's schema. Qualify the name in `DROP INDEX`, `REINDEX`, `COMMENT ON INDEX` | [indexes.md](schema/indexes.md#naming) |
| Autovacuum never analyzes a partitioned parent: planner estimates for the parent go stale | Run `ANALYZE` on the parent after large loads or on a schedule | [partitioning.md](schema/partitioning.md#statistics-and-maintenance) |

## SQL

| Mistake | Fix | Link |
|---|---|---|
| `NOT IN (SELECT ...)` when the subquery can return NULL: no rows at all | `NOT EXISTS (SELECT 1 ... WHERE ...)` | [queries.md](sql/queries.md#not-exists-versus-not-in) |
| `BETWEEN` on timestamps: both ends included, so midnight rows count twice across days | `col >= start AND col < end` | [queries.md](sql/queries.md#time-ranges) |
| `UPDATE t AS o SET o.status = ...`: "column "o" of relation "t" does not exist" (hint: SET target columns cannot be qualified) | `SET status = ...`; qualify only in `WHERE`, `FROM` and expressions | [routines.md](conventions/routines.md#write-procedures) |
| Upsert by `IF EXISTS` then `UPDATE` else `INSERT`: two sessions both insert, one gets a unique violation | `INSERT ... ON CONFLICT (key) DO UPDATE SET col = EXCLUDED.col` | [dml-upsert-copy.md](sql/dml-upsert-copy.md) |
| `ON CONFLICT DO UPDATE` with duplicate keys in one statement's input: "ON CONFLICT DO UPDATE command cannot affect row a second time" | De-duplicate the input (`SELECT DISTINCT ON (key)`) first | [audit-and-access.md](conventions/audit-and-access.md#row-access-auditing) |
| Large `OFFSET` for paging: reads and discards every skipped row | Keyset pagination on an indexed, unique ordering | [queries.md](sql/queries.md#pagination) |
| `last_value()` returns the current row: the default frame ends at the current row | `ROWS BETWEEN UNBOUNDED PRECEDING AND UNBOUNDED FOLLOWING` | [queries.md](sql/queries.md#window-functions) |
| `IN (...)` lists built by concatenating values: injection risk and a new plan per list length | One array parameter: `= ANY($1::uuid[])` | [queries.md](sql/queries.md#values-lists-and-array-parameters) |
| `MERGE` for concurrent single-key upserts: can still raise 23505 | `INSERT ... ON CONFLICT`; keep `MERGE` for set-based synchronization | [dml-upsert-copy.md](sql/dml-upsert-copy.md#merge) |
| `to_tsquery()` on raw user input: syntax errors on ordinary text | `websearch_to_tsquery()` (or `plainto_tsquery()`) | [json-and-search.md](schema/json-and-search.md#query-parsers) |
| `json_array(SELECT ...)` with no rows tested with `IS NULL`: returns `[]` since 19 (NULL before) | Test the row count, not NULL | [json-and-search.md](schema/json-and-search.md#sqljson-constructors) |
| `jsonb_set(doc, path, NULL)`: the whole result is NULL | `jsonb_set_lax(..., null_value_treatment)` or `COALESCE` the value | [json-array-functions.md](builtins/json-array-functions.md#modify-and-strip) |
| `jsonb_agg`/`array_agg` over zero rows return NULL, not an empty array | `COALESCE(jsonb_agg(x), '[]'::jsonb)` | [json-array-functions.md](builtins/json-array-functions.md#build-and-aggregate) |
| `array_length(arr, 1)` on an empty array: NULL | `cardinality(arr)` (0) | [json-array-functions.md](builtins/json-array-functions.md#array-functions) |
| `'text' \|\| NULL` or `quote_literal(NULL)` in dynamic SQL: the whole string becomes NULL | `format('%L', v)`, `quote_nullable()`, `concat()` | [string-functions.md](builtins/string-functions.md#quoting-for-dynamic-sql) |
| `timestamptz + interval '1 day'` vs `'24 hours'` across a DST change: different results | Choose deliberately; pin `TimeZone`; pass a zone to `date_trunc`, `generate_series` | [datetime-functions.md](builtins/datetime-functions.md#interval-arithmetic-and-dst) |
| `LIKE` with unescaped user input: `%`, `_` and `\` act as wildcards | Escape them, or use `starts_with()` / `strpos()` | [string-functions.md](builtins/string-functions.md#like-similar-to-and-posix-operators) |

## PL/pgSQL and routines

| Mistake | Fix | Link |
|---|---|---|
| `INSERT/UPDATE ... RETURNING id;` in a PL/pgSQL body: "query has no destination for result data" | `RETURNING id INTO v_id` (or `RETURN QUERY`, `FOR ... IN`) | [routines.md](conventions/routines.md#write-procedures) |
| Unqualified column names in a `RETURNS TABLE (id ...)` function: "column reference "id" is ambiguous" | Qualify every column with its table alias (`o.id`) | [routines.md](conventions/routines.md#query-functions) |
| `RETURN QUERY` whose column types differ from the declaration (for example a `varchar` column declared `TEXT`, or `NUMERIC` declared `INTEGER`): "structure of query does not match function result type" | Cast in the select list (`c.name::TEXT`); a type modifier alone (`NUMERIC(12,2)` vs `NUMERIC`) is fine | [routines.md](conventions/routines.md#query-functions) |
| `RAISE EXCEPTION 'text'` without `ERRCODE`: every error is `P0001`, callers cannot branch | `USING ERRCODE = 'no_data_found'` (or another condition name), plus `DETAIL`/`HINT` | [routines.md](conventions/routines.md#errors-and-sqlstates) |
| Custom SQLSTATE class in the standard-reserved range (`0`-`4`, `A`-`H`) or in a PostgreSQL class | One project class starting `5`-`9` or `I`-`Z`, not used by PostgreSQL, documented | [routines.md](conventions/routines.md#errors-and-sqlstates) |
| `LANGUAGE 'plpgsql'` (quoted): accepted only for backward compatibility | `LANGUAGE plpgsql` | [deprecations.md](deprecations.md) |
| A function marked `STABLE` or `IMMUTABLE` that writes or calls a procedure: "UPDATE is not allowed in a non-volatile function" | Leave it `VOLATILE` (the default) | [routines.md](conventions/routines.md#volatility-parallel-and-sql-bodies) |
| A wrong `IMMUTABLE` label on a function that reads tables or settings: results are cached in plans and indexes go stale | Label with the strictest correct volatility | [routines.md](conventions/routines.md#volatility-parallel-and-sql-bodies) |
| `EXCEPTION WHEN OTHERS` in a loop: a subtransaction per iteration, slow and burns xids | Handle specific conditions, outside the loop when possible | [routines.md](conventions/routines.md#errors-and-sqlstates) |

## Transactions and concurrency

| Mistake | Fix | Link |
|---|---|---|
| `COMMIT`/`ROLLBACK` inside a block with an `EXCEPTION` clause: "cannot commit while a subtransaction is active" | Move the handler into an inner block that does not contain the `COMMIT`, or drop it | [routines.md](conventions/routines.md#transaction-control) |
| `COMMIT` in a SECURITY DEFINER procedure or one with a `SET` clause: "invalid transaction termination" | Batch procedures that commit are invoker, with no `SET` clause; API procedures never commit | [routines.md](conventions/routines.md#transaction-control) |
| `CALL` of a committing procedure inside `BEGIN ... COMMIT` or from a function: "invalid transaction termination" | Call it as a top-level statement in autocommit mode | [routines.md](conventions/routines.md#transaction-control) |
| Adding `COMMIT`/`ROLLBACK` to make one API call atomic | Nothing to add: a statement or `CALL` is atomic and rolls back on error | [routines.md](conventions/routines.md#transaction-control) |
| Taking row locks in different orders in different routines: deadlocks (40P01) | Lock in one key order (`ORDER BY id FOR UPDATE`) | [concurrency-locking.md](sql/concurrency-locking.md) |
| Ignoring 40001/40P01 under `SERIALIZABLE`/`REPEATABLE READ`: user-facing failures | Retry the whole transaction in the client | [concurrency-locking.md](sql/concurrency-locking.md) |
| Retrying a 40001 inside the same transaction | Roll back and retry the whole transaction from the client | [concurrency-locking.md](sql/concurrency-locking.md#isolation-levels) |
| Session-level advisory locks, `LISTEN` or session `SET` through a transaction-mode pooler | `pg_advisory_xact_lock`, `set_config(..., true)`, a direct connection for `LISTEN` | [pgbouncer.md](libs/pgbouncer/pgbouncer.md#what-breaks-under-transaction-pooling) |
| Treating `NOTIFY` as durable delivery | Notify with an id and read the table; missed notifications are lost | [concurrency-locking.md](sql/concurrency-locking.md#listen-and-notify) |

## Security

| Mistake | Fix | Link |
|---|---|---|
| SECURITY DEFINER routines without `REVOKE ... FROM PUBLIC`: every role can execute them with the owner's rights | `REVOKE ALL ON FUNCTION ... FROM PUBLIC; GRANT EXECUTE ... TO app_role;` plus `ALTER DEFAULT PRIVILEGES ... REVOKE EXECUTE ON ROUTINES FROM PUBLIC` | [routines.md](conventions/routines.md#security-definer-checklist) |
| SECURITY DEFINER without a pinned `search_path` (or with `pg_temp` not last): callers can shadow objects with their own | `SET search_path = <schema>, pg_temp` | [roles-privileges.md](security/roles-privileges.md) |
| Definer body calling an extension function unqualified after pinning `search_path`: "function uuid_generate_v4() does not exist" | Schema-qualify: `public.uuid_generate_v4()` | [script-structure.md](conventions/script-structure.md#extensions) |
| App role granted `EXECUTE` but not `USAGE` on the schema: "permission denied for schema ..." | `GRANT USAGE ON SCHEMA <schema> TO app_role` | [script-structure.md](conventions/script-structure.md#ownership-and-grants) |
| Definer routines owned by the table owner with RLS enabled: the owner bypasses every policy | `ALTER TABLE ... FORCE ROW LEVEL SECURITY`, or a separate owner | [roles-privileges.md](security/roles-privileges.md) |
| Dynamic SQL built with `||` from parameters (`EXECUTE 'SELECT ... ORDER BY ' \|\| p_sort`): SQL injection | Allow-list the identifier and use `format('%I', ...)`; pass values with `EXECUTE ... USING` | [owasp.md](security/owasp.md) |
| Secrets in `COMMENT ON`, column defaults or `RAISE` messages: readable by every user or written to logs | Keep secrets out of the database text; store hashes; log identifiers, not values | [owasp.md](security/owasp.md) |

## Performance and monitoring

| Mistake | Fix | Link |
|---|---|---|
| `pg_stat_statements.total_time` / `mean_time`: "column does not exist" | `total_exec_time`, `mean_exec_time` (and `*_plan_time`) | [performance-explain.md](operations/performance-explain.md) |
| Claiming a speed-up ("about 80 % faster") without measuring | Measured `EXPLAIN (ANALYZE, BUFFERS)` before and after, in the optimization report | [performance-explain.md](operations/performance-explain.md) |
| `EXPLAIN ANALYZE` on a data-changing statement in production: it really runs | Wrap it in `BEGIN; ... ROLLBACK;` or use plain `EXPLAIN` | [performance-explain.md](operations/performance-explain.md) |
| `pg_stat_statements.blk_read_time`/`blk_write_time` on 17+: "column does not exist" | `shared_blk_read_time`, `shared_blk_write_time` (fill only with `track_io_timing`) | [performance-explain.md](operations/performance-explain.md#finding-slow-and-wasteful-objects) |
| Vacuum runs but dead rows stay: an old transaction, replication slot or prepared transaction holds the xmin horizon | Find it via `pg_stat_activity.backend_xmin`, `pg_replication_slots`, `pg_prepared_xacts` | [maintenance.md](operations/maintenance.md#why-vacuum-cannot-clean) |
| `VACUUM FULL` or `CLUSTER` on a live table: `ACCESS EXCLUSIVE` for the whole rewrite | `REPACK (CONCURRENTLY)` (since 19, with limits) or pg_repack | [maintenance.md](operations/maintenance.md#rebuilding-tables) |
| pgvector query with `ORDER BY 1 - (a <=> b) DESC`, no `LIMIT`, or a filter: exact scan, or fewer rows than `LIMIT` | `ORDER BY a <=> b LIMIT n` (raw operator, ascending); partial index, partitioning or iterative scans for filters | [pgvector.md](libs/pgvector/pgvector.md) |
| PostGIS `WHERE ST_Distance(a, b) < x`: no index use | `ST_DWithin(a, b, x)` | [postgis.md](libs/postgis/postgis.md) |

## Migrations and operations

| Mistake | Fix | Link |
|---|---|---|
| `CREATE INDEX CONCURRENTLY` inside a transaction (including a migration tool's): "CREATE INDEX CONCURRENTLY cannot run inside a transaction block" | Run it in autocommit mode, in its own migration with the tool's transaction turned off | [migrations.md](operations/migrations.md) |
| DDL on a busy table without `lock_timeout`: the `ACCESS EXCLUSIVE` request queues behind a long query and blocks every later query | `SET lock_timeout = '5s'` and retry | [migrations.md](operations/migrations.md) |
| Adding a validated constraint on a large table in one step: long `ACCESS EXCLUSIVE`/full scan under lock | `ADD CONSTRAINT ... NOT VALID`, then `VALIDATE CONSTRAINT` | [migrations.md](operations/migrations.md) |
| `ADD COLUMN` with a volatile default, or `ALTER COLUMN ... TYPE`: table rewrite under `ACCESS EXCLUSIVE` | Add the column nullable, backfill in batches; expand and contract for type changes | [migrations.md](operations/migrations.md#adding-columns) |
| Named prepared statements behind PgBouncer in transaction mode fail | `max_prepared_statements` in PgBouncer (1.21+), or the driver's unnamed-statement mode | [client-drivers.md](libs/drivers/client-drivers.md#pooler-and-prepared-statements) |
| pg_partman retention set but disk keeps growing: `retention_keep_table` defaults to true (detach only) | Set it to false, or drop detached tables | [pg_partman.md](libs/pg_partman/pg_partman.md) |
| `cron.job_run_details` grows forever (not cleaned automatically) | Schedule a delete job, or `cron.log_run = off` | [pg_cron.md](libs/pg_cron/pg_cron.md) |
| `pgaudit.log_parameter = on`: bind values, including secrets, written to the log | Leave it off, or bound it with `pgaudit.log_parameter_max_size` | [pgaudit.md](libs/pgaudit/pgaudit.md) |

## Testing and tooling

| Mistake | Fix | Link |
|---|---|---|
| `.pgsql` files mounted into the postgres image's `/docker-entrypoint-initdb.d`: not run (only `*.sql`, `*.sql.gz`, `*.sh`) | Mount a `*.sh` wrapper that runs `psql -v ON_ERROR_STOP=1 -f` on the `.pgsql` files | [script-structure.md](conventions/script-structure.md#the-pgsql-suffix-and-tools) |
| Flyway with `.pgsql` migrations: ignored, because `sqlMigrationSuffixes` defaults to `.sql` | `sqlMigrationSuffixes = [".sql", ".pgsql"]` | [script-structure.md](conventions/script-structure.md#the-pgsql-suffix-and-tools) |
| pgTAP file without `BEGIN ... ROLLBACK`: fixtures persist and the next run fails | Wrap each file: `BEGIN; SELECT plan(n); ... SELECT * FROM finish(); ROLLBACK;` | [pgtap.md](testing/pgtap.md) |
| Plan count not updated after adding assertions: "Looks like you planned N tests but ran M" | Update `plan(n)`, or use `no_plan()` while drafting | [pgtap.md](testing/pgtap.md) |
| `pg_prove` on `.pgsql` files without `--ext`: a folder yields no tests (default extension `.pg`), and a named file is run as Perl ("Dubious, test returned 255") | Always `pg_prove --ext .pgsql` | [pgtap.md](testing/pgtap.md) |
| Declaring a script done after it applied once | Apply it twice to a fresh server of the target major (`check-sql.sh`) | [script-structure.md](conventions/script-structure.md#running-scripts) |

## Sources

- https://www.postgresql.org/docs/current/sql-syntax-lexical.html
- https://www.postgresql.org/docs/current/functions-info.html
- https://www.postgresql.org/docs/current/functions-admin.html
- https://www.postgresql.org/docs/current/sql-createfunction.html
- https://www.postgresql.org/docs/current/plpgsql-statements.html
- https://www.postgresql.org/docs/current/plpgsql-transactions.html
- https://www.postgresql.org/docs/current/plpgsql-errors-and-messages.html
- https://www.postgresql.org/docs/current/errcodes-appendix.html
- https://www.postgresql.org/docs/current/sql-update.html
- https://www.postgresql.org/docs/current/sql-insert.html
- https://www.postgresql.org/docs/current/sql-createindex.html
- https://www.postgresql.org/docs/current/ddl-rowsecurity.html
- https://www.postgresql.org/docs/current/pgstatstatements.html
- https://www.postgresql.org/docs/current/app-psql.html
- https://wiki.postgresql.org/wiki/Don%27t_Do_This
- https://hub.docker.com/_/postgres
- https://documentation.red-gate.com/fd/reference/configuration/flyway-namespace/flyway-sql-migration-suffixes-setting
- https://pgtap.org/pg_prove.html

Verified against PostgreSQL 19.0 on 2026-12-06.
