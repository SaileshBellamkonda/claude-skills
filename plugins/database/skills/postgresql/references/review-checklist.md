# Review checklist

What to check when reviewing a PostgreSQL script, migration or routine, category by category, plus the formats for a
review report and an optimization report and the meaning of every `pgsql_lint` code. Open it for any review, and before
declaring your own script done.

Applies to: PostgreSQL 15 to 19 (current to 19.0)

## Contents

- [How to review](#how-to-review)
- [Conventions](#conventions)
- [Schema and types](#schema-and-types)
- [Constraints and indexes](#constraints-and-indexes)
- [Routines](#routines)
- [Security](#security)
- [Queries and performance](#queries-and-performance)
- [Migrations](#migrations)
- [Tests](#tests)
- [Review report format](#review-report-format)
- [Optimization report format](#optimization-report-format)
- [Lint codes](#lint-codes)
- [Sources](#sources)

## How to review

1. Establish the target major and the project's conventions first
   ([naming-and-layout.md](conventions/naming-and-layout.md#precedence-who-decides-the-style)); a project rule beats a
   default here, so do not report a deviation the project chose.
2. Run the linter on the changed files and keep its codes for the report; it finds the mechanical issues, the checklist
   below finds the rest.
3. Walk only the categories the change touches. Read every changed routine body; most real defects hide there.
4. Where a container engine is available, apply the scripts twice and run the tests (`check-sql.sh`); report "not run"
   otherwise.
5. Report each finding once, at the line that needs the change, with a concrete fix.

## Conventions

- [ ] File header and an object header above every `CREATE`; `COMMENT ON` for every table, column, constraint, index,
  trigger, type and routine.
- [ ] Casing and prefixes as the project decides (default: UPPERCASE keywords, lower snake_case identifiers, `pk_`,
  `fk_`, `uq_`, `chk_`, `idx_`, `tr_`, `fn_`, `sp_`, `p_`, `v_`); no quoted identifiers.
- [ ] Every object schema-qualified; every statement re-runnable (`IF NOT EXISTS`, `CREATE OR REPLACE`, guarded `DO`).
- [ ] Dependency `DO` block with `to_reg*` checks and a version assertion when the script needs 16+ features.
- [ ] Catalog lookups use `to_reg*` or lowercase literals, never uppercase names.

## Schema and types

- [ ] `TEXT` with named `CHECK (char_length(...))` instead of `varchar(n)`; no `char(n)`, `money`, `timestamp`, `timetz`,
  `serial` ([data-types.md](schema/data-types.md)).
- [ ] Keys: `uuidv7()` on 18+, identity columns otherwise; never a random v4 key on a write-heavy B-tree without reason.
- [ ] Money in `NUMERIC(p, s)` with the currency stored beside it.
- [ ] Mutable tables have the four audit columns and the audit trigger; append-only tables say so.
- [ ] `NOT NULL` wherever a value is required; defaults that match the business rule.
- [ ] Value sets as `TEXT` + `CHECK`, a lookup table, or a guarded enum, per
  [decision-guides.md](decision-guides.md).
- [ ] jsonb only for genuinely schemaless data, with a `CHECK (jsonb_typeof(...) = 'object')` and a fitting GIN index.

## Constraints and indexes

- [ ] Named constraints only; primary key on every table.
- [ ] Every foreign key has an index leading with its columns; `ON DELETE` chosen deliberately (default `RESTRICT`).
- [ ] No foreign keys across schemas; logical references have a non-nil UUID check.
- [ ] Unique rules enforced by a constraint or unique index, not by application checks; `NULLS NOT DISTINCT` where NULL
  must count once (since 15).
- [ ] Indexes match real predicates and sort orders; partial indexes repeat the predicate the queries use; no duplicate
  or prefix-redundant index ([indexes.md](schema/indexes.md)).
- [ ] Exclusion constraints (with `btree_gist`) for "no overlap" rules instead of triggers.

## Routines

- [ ] Reads are `fn_*` with `RETURNS TABLE`; writes are `sp_*` with `INOUT` results; claims use `SKIP LOCKED`
  ([routines.md](conventions/routines.md)).
- [ ] SECURITY DEFINER with `SET search_path = <schema>, pg_temp`, owner role, `REVOKE ALL ... FROM PUBLIC`,
  `GRANT EXECUTE`, schema `USAGE`; extension calls schema-qualified.
- [ ] No `COMMIT`/`ROLLBACK` in API routines; batch procedures that commit are invoker, have no `SET` clause and no
  `EXCEPTION` block around the commit.
- [ ] Columns in the body qualified by alias (no clash with `RETURNS TABLE` names); `SET` targets unqualified;
  `RETURNING ... INTO`; `INTO STRICT` where exactly one row is expected.
- [ ] Every `RAISE EXCEPTION` has `USING ERRCODE`; custom codes in one documented project class.
- [ ] Write-then-check-`FOUND`, `ON CONFLICT` upserts; no check-then-write races.
- [ ] Volatility labels correct (`VOLATILE` for anything that writes or calls a procedure).
- [ ] Query functions record row access before returning rows (aggregates excepted, and stated).

## Security

- [ ] No SQL built by concatenating input: `format('%I', ...)`/`%L`, `quote_ident`, `EXECUTE ... USING`, allow-lists
  for identifiers ([owasp.md](security/owasp.md)).
- [ ] Least privilege: the app role has `EXECUTE` and schema `USAGE`, not table rights, unless the project chose
  otherwise ([roles-privileges.md](security/roles-privileges.md)).
- [ ] RLS policies use `current_setting(..., true)` and the table has `FORCE ROW LEVEL SECURITY` when its owner runs
  definer routines.
- [ ] No secrets in comments, defaults, `RAISE` messages, or logged statements; passwords hashed in the application.
- [ ] `ALTER DEFAULT PRIVILEGES` revokes routine `EXECUTE` from `PUBLIC`.

## Queries and performance

- [ ] `NOT EXISTS` instead of `NOT IN (subquery)`; half-open time ranges; no functions on indexed columns unless an
  expression index matches.
- [ ] Keyset pagination instead of large `OFFSET`; a bound on every caller-supplied limit.
- [ ] No row-by-row loops where one set-based statement works; batch DML with arrays.
- [ ] Locks taken in one key order; long transactions avoided
  ([concurrency-locking.md](sql/concurrency-locking.md)).
- [ ] Performance claims backed by a measured `EXPLAIN (ANALYZE, BUFFERS)` before and after
  ([performance-explain.md](operations/performance-explain.md)).

## Migrations

- [ ] `SET lock_timeout` (and a `statement_timeout`) before DDL on busy tables.
- [ ] New constraints `NOT VALID`, then `VALIDATE CONSTRAINT`; `NOT NULL` via a validated check where the table is large.
- [ ] `CREATE INDEX CONCURRENTLY`, `REINDEX CONCURRENTLY`, `DETACH PARTITION ... CONCURRENTLY` outside any transaction
  (including the migration tool's).
- [ ] Column type changes and defaults reviewed for table rewrites; expand and contract for renames
  ([migrations.md](operations/migrations.md)).
- [ ] Backfills batched; the migration re-runs safely after a partial failure.

## Tests

- [ ] Tests for each routine's happy path and each error path by SQLSTATE, for privileges (`PUBLIC` cannot execute, the
  app role can) and for the audit trail ([pgtap.md](testing/pgtap.md), [test-strategy.md](testing/test-strategy.md)).
- [ ] Each test file isolated (`BEGIN ... ROLLBACK`) with a plan count that matches.
- [ ] The scripts apply twice on a fresh server of the target major.

## Review report format

```text
## Review: db/sales/functions.pgsql (PostgreSQL 19, project rules: CLAUDE.md + .pgsql-lint.json)

Lint: 2 errors, 3 warnings (pgsql_lint). Live check: applied twice, 20 pgTAP tests passed | not run (no engine).

### Critical
1. db/sales/functions.pgsql:42 - SQL injection [owasp A05]: ORDER BY built with || p_sort.
   Fix: map p_sort through an allow-list CASE to a column name and use format('... ORDER BY %I', v_col).

### High
2. db/sales/functions.pgsql:12 - definer-revoke: sales.fn_search_customers is executable by PUBLIC.
   Fix: REVOKE ALL ON FUNCTION sales.fn_search_customers(TEXT, TEXT) FROM PUBLIC; GRANT EXECUTE ... TO contoso_app;

### Medium / Low
3. ...

### Good
- Keyset pagination with a bounded p_limit.
```

Severity: **Critical** (exploitable, data loss or corruption, wrong results), **High** (privilege leak, race, migration
that blocks production), **Medium** (performance, missing test, missing audit), **Low** (style, comments).

## Optimization report format

```text
## Query: monthly paid-order report (db/sales/reports.pgsql:18)

Measured before: 4,120 ms; Seq Scan on orders, 2.1 M rows read, 19 k kept; Sort external merge, 48 MB on disk.
Cause: no index serves status = 'paid' AND created_at >= ...; the sort spills because all 19 k wide rows are sorted.

Change:
  CREATE INDEX CONCURRENTLY IF NOT EXISTS idx_orders_paid_created_at
      ON sales.orders (created_at DESC) WHERE status = 'paid';

Expected plan: Index Scan using idx_orders_paid_created_at, no Sort node.
Cost: one partial index (~1 % of rows), slight write overhead on paid orders.
Measured after: <run EXPLAIN (ANALYZE, BUFFERS) again and paste it here; do not estimate a percentage>.
```

## Lint codes

`pgsql_lint.py` reports `LEVEL code path:line: message`. Disable a code per project with `"disable"` in
`.pgsql-lint.json` or `--disable CODE`.

| Code | Level | Finds |
|---|---|---|
| `header-missing` | WARNING | No file banner with a `Purpose:` line in the first 40 lines |
| `object-header` | WARNING | A top-level `CREATE` without a banner block directly above it |
| `create-not-idempotent` | WARNING | `CREATE TABLE/INDEX/SCHEMA/SEQUENCE` without `IF NOT EXISTS`; routine, view or trigger without `OR REPLACE`; unguarded `CREATE TYPE/DOMAIN` |
| `unqualified-name` | WARNING | A created object (or the table of an index or trigger) without a schema |
| `comment-missing` | WARNING | A table, column, constraint, index, trigger, routine, type or schema without `COMMENT ON` in the file |
| `audit-columns` | WARNING | A table without `created_at`/`created_by`, with only one `updated_*` column, or without `updated_*` and not marked append-only |
| `audit-trigger` | WARNING | A table with `updated_at` and no `BEFORE UPDATE` trigger in the file |
| `fk-index` | WARNING | A foreign key without an index leading with its columns in the file |
| `identifier-case` | WARNING | A created name, column or constraint not in the configured case |
| `quoted-identifier` | WARNING | A double-quoted identifier (extension names exempt) |
| `function-case` | WARNING | A common built-in function not in the configured case |
| `definer-search-path` | ERROR | SECURITY DEFINER without `SET search_path = ..., pg_temp` |
| `definer-revoke` | ERROR | SECURITY DEFINER without `REVOKE ... FROM PUBLIC` in the file |
| `definer-owner` | WARNING | SECURITY DEFINER without `ALTER ... OWNER TO` in the file |
| `definer-policy` | WARNING/ERROR | An `fn_`/`sp_` routine that is not definer when the policy is `required`, or one that is when it is `forbidden` |
| `language-quoted` | WARNING | `LANGUAGE 'plpgsql'` |
| `txn-control` | ERROR | `COMMIT`/`ROLLBACK` in a function, a definer or `SET`-clause procedure, or a procedure with an `EXCEPTION` block |
| `row-access-audit` | WARNING | A plpgsql `fn_*` returning rows without the configured row-access call (`fn_count_*`, `fn_claim_*` exempt) |
| `update-set-qualified` | ERROR | `SET alias.col = ...` in `UPDATE` or `ON CONFLICT DO UPDATE` |
| `returning-no-into` | ERROR | DML with `RETURNING` and no `INTO` inside a PL/pgSQL body |
| `raise-errcode` | WARNING | `RAISE [EXCEPTION] '...'` without `ERRCODE` |
| `not-in-subquery` | WARNING | `NOT IN (SELECT ...)` |
| `concurrently-in-transaction` | ERROR | `CONCURRENTLY` after `BEGIN` or inside a routine or `DO` body |
| `type-varchar`, `type-char`, `type-timestamp`, `type-timetz`, `type-money`, `type-serial` | WARNING | The types the house style avoids |
| `uuid-default` | WARNING/ERROR | A UUID generator that does not match `uuid_default` or the target major (`uuidv7()` below 18 is an error) |

The linter is a text scanner, not a parser: it can miss issues in unusual formatting and can flag a deliberate choice.
Treat a finding as a prompt to look, and say why when you keep the code.

## Sources

- https://www.postgresql.org/docs/current/sql-createfunction.html
- https://www.postgresql.org/docs/current/plpgsql-transactions.html
- https://www.postgresql.org/docs/current/sql-createindex.html
- https://www.postgresql.org/docs/current/sql-altertable.html
- https://www.postgresql.org/docs/current/using-explain.html
- https://www.postgresql.org/docs/current/ddl-rowsecurity.html
- https://wiki.postgresql.org/wiki/Don%27t_Do_This
- https://owasp.org/Top10/2025/
- https://cheatsheetseries.owasp.org/cheatsheets/SQL_Injection_Prevention_Cheat_Sheet.html

Verified against PostgreSQL 19.0 on 2026-12-06.
