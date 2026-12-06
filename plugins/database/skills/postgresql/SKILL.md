---
name: postgresql
description: Write, review, test and optimize PostgreSQL 15 to 19 schema scripts, SQL and PL/pgSQL in .pgsql files - house conventions (naming, headers, audit columns, SECURITY DEFINER routines), data types, constraints, indexes, partitioning, JSON and full-text search, upserts and locking, built-in functions and catalogs, contrib and popular extensions, security and OWASP, pgTAP tests, migrations, EXPLAIN tuning and maintenance. Use when creating or editing .pgsql files, reviewing a function, procedure or migration, fixing PostgreSQL errors such as 'cannot commit while a subtransaction is active' or SQLSTATE codes, reading EXPLAIN ANALYZE output, designing tables, keys, indexes or partitions, writing pgTAP tests, or choosing extensions such as pgvector, PostGIS, pg_partman or PgBouncer.
compatibility: Claude Code (uses file paths and ${CLAUDE_SKILL_DIR}); Python 3.10+ for pgsql_lint; bash and Docker or Podman for check-sql (it pulls the postgres image and, with --pgtap, the pgTAP package).
metadata:
  min-postgresql: "15"
  content-current-to: "PostgreSQL 19.0 (2026-11)"
allowed-tools:
  - Bash(python3 -I ${CLAUDE_SKILL_DIR}/scripts/pgsql_lint.py *)
  - Bash(bash ${CLAUDE_SKILL_DIR}/scripts/check-sql.sh *)
paths:
  - "**/*.pgsql"
---

# PostgreSQL

Guides writing, reviewing, testing and tuning PostgreSQL schema scripts, SQL and PL/pgSQL for every supported major (15
to 19), with a house style that a project can override. Load reference files on demand; never load a whole folder.

## Requirements

- None to write or review SQL. The content is current to PostgreSQL 19.0; features newer than 15 are tagged `(since N)`.
- `pgsql_lint.py`: Python 3.10+, standard library only, offline, reads only the files given.
- `check-sql.sh`: bash plus a running Docker or Podman engine (`DOCKER_HOST` and `CONTAINER_ENGINE` are honoured). It
  pulls `postgres:<major>` once and, with `--pgtap`, installs pgTAP inside the throwaway container. Without an engine it
  exits 3: say the live check was skipped, never that it passed.

## Workflow

1. **Find the target version.** Read it from the project (`docker-compose`, CI image, a version assertion in the
   scripts, `.pgsql-lint.json`), or ask; default to 19. Never emit a feature whose "since" is above it; use the fallbacks
   in [feature-matrix.md](references/versions/feature-matrix.md).
2. **Project conventions win.** Before writing, look in this order and apply the first that decides: the user's
   instruction; `CLAUDE.md`, `AGENTS.md`, `.claude/rules/*.md` matching `*.pgsql` or `*.sql` and any SQL standard they
   link; `.pgsql-lint.json`; consistent sibling `.pgsql` files; then this skill's defaults. Say which source decided any
   convention that differs from the defaults. The same order picks the test framework (default pgTAP).
3. **Route.** Load the one to three references the task needs; [decision-guides.md](references/decision-guides.md)
   for "which should I use", [pitfalls.md](references/pitfalls.md) for "why does this fail".
4. **Write the smallest correct change** from the templates below, in the house layout: header, dependency check,
   idempotent DDL, comments, grants.
5. **Lint, then run.** `pgsql_lint.py` on every changed script; then `check-sql.sh` (apply twice, plus `--pgtap` tests)
   when an engine answers. Fix errors, read every warning, repeat until clean.
6. **Review with the checklist.** Walk [review-checklist.md](references/review-checklist.md) for each touched category;
   report findings in its format.

## Always-on rules (defaults; the project overrides them)

- Keywords and type names UPPERCASE; identifiers and built-in functions lower snake_case and never quoted
  (`sales.orders`, `now()`, `uuidv7()`). `COALESCE`, `NULLIF`, `GREATEST`, `LEAST`, `CAST`, `EXTRACT`, `EXISTS` are
  grammar: UPPERCASE. Unquoted names fold to lower case, so catalog lookups use `to_regclass()` and friends, never
  `UPPER(nspname) = 'X'`.
- Prefixes: `pk_`, `fk_`, `uq_`, `chk_`, `ex_`, `idx_`, `tr_`; `fn_` query functions, `fn_claim_` claims, `sp_`
  procedures; `p_` parameters, `v_` variables. Every object is schema-qualified, re-runnable (`IF NOT EXISTS`,
  `CREATE OR REPLACE`, guarded `DO` blocks) and has a header block and `COMMENT ON` (every column and constraint too).
- Keys: `UUID DEFAULT uuidv7()` on 18+, `uuid_generate_v4()` from `uuid-ossp` below 18; identity columns, never
  `serial`. `TEXT` plus a named `CHECK (char_length(...))`, not `varchar(n)`; `TIMESTAMPTZ`, not `timestamp`;
  `NUMERIC`, not `money`. Value sets: `TEXT` + `CHECK (... IN (...))`; a lookup table when values carry data; an enum
  only for fixed sets.
- Mutable tables carry `created_at`, `created_by`, `updated_at`, `updated_by` and the `audit.set_audit_columns()` BEFORE
  UPDATE trigger; append-only tables say so and carry only `created_*`. The actor is
  `COALESCE(NULLIF(current_setting('app.user', true), ''), NULLIF(current_setting('application_name', true), ''), session_user)`;
  apps set it with `set_config('app.user', $1, true)` (`SET app.user` is a syntax error: `user` is reserved).
- API routines are SECURITY DEFINER with `SET search_path = <schema>, pg_temp`, owned by a NOLOGIN owner role, followed
  by `REVOKE ALL ... FROM PUBLIC` and `GRANT EXECUTE` to the app role. Query functions record row access before
  returning rows. Trigger functions stay INVOKER. Extension calls inside definer bodies are schema-qualified.
- Routines never `COMMIT`/`ROLLBACK` (illegal in functions, in definer or `SET`-clause procedures and inside `EXCEPTION`
  blocks); one call is already atomic. `UPDATE ... SET col` is never alias-qualified; PL/pgSQL `RETURNING` needs
  `INTO`; every `RAISE EXCEPTION` has `USING ERRCODE`; upserts use `ON CONFLICT`, never check-then-write.
- No string-built SQL from input: bind parameters in clients, `format('%I', ...)`/`%L` or `EXECUTE ... USING` in
  PL/pgSQL, allow-lists for identifiers. Never put secrets in comments, logs or `RAISE` text.
- Index every foreign key; no foreign keys across schemas (logical reference plus a non-nil UUID `CHECK`). Use
  `NOT EXISTS`, never `NOT IN (subquery)`; half-open ranges (`>= a AND < b`), never `BETWEEN` on timestamps.
- Migrations set `lock_timeout`, add constraints `NOT VALID` then `VALIDATE`, and run `CONCURRENTLY` outside any
  transaction. Performance claims need a measured `EXPLAIN (ANALYZE, BUFFERS)` before and after.
- Sub-agents run on `sonnet`, or `haiku` for mechanical sweeps, never `opus` or `fable`.

## Routing (`references/`)

| Load when the task involves | File |
|---|---|
| Casing, prefixes, header blocks, layout, `COMMENT ON`, the override precedence and `.pgsql-lint.json` keys | [naming-and-layout.md](references/conventions/naming-and-layout.md) |
| Building a schema script: dependency `DO` block, version gates, idempotent DDL, extensions, ownership, running, `.pgsql` with tools | [script-structure.md](references/conventions/script-structure.md) |
| Audit columns, the actor chain and `app.user`, the audit trigger, append-only and hot-path tables, row-access auditing | [audit-and-access.md](references/conventions/audit-and-access.md) |
| Writing or calling a function, procedure or claim; SECURITY DEFINER, `INOUT`, SQLSTATEs, transaction control, volatility | [routines.md](references/conventions/routines.md) |
| Choosing a column type; text, numeric, time, UUID and identity, domains, enums, ranges, collations and citext | [data-types.md](references/schema/data-types.md) |
| Primary, foreign, unique, check and exclusion constraints; `NOT VALID`, deferrable, temporal keys (18) | [constraints-keys.md](references/schema/constraints-keys.md) |
| Index types and design: B-tree, GIN, GiST, BRIN, hash; partial, expression, covering; unused or duplicate indexes | [indexes.md](references/schema/indexes.md) |
| Declarative partitioning, partition keys, bounds, attach and detach, pruning, retention | [partitioning.md](references/schema/partitioning.md) |
| jsonb design and operators, SQL/JSON and `JSON_TABLE`, full-text search, generated columns, arrays | [json-and-search.md](references/schema/json-and-search.md) |
| CTEs, `LATERAL`, window functions, anti-joins, keyset pagination, set operations, time ranges | [queries.md](references/sql/queries.md) |
| `INSERT ... ON CONFLICT`, `MERGE`, `RETURNING OLD/NEW` (18), batch DML, `COPY` | [dml-upsert-copy.md](references/sql/dml-upsert-copy.md) |
| Isolation levels, row locks, `SKIP LOCKED`, deadlocks, retries on 40001/40P01, advisory locks, `LISTEN`/`NOTIFY` | [concurrency-locking.md](references/sql/concurrency-locking.md) |
| PL/pgSQL blocks, variables, `INTO STRICT`, `FOUND`, loops, exceptions, dynamic SQL, cursors, triggers | [language.md](references/plpgsql/language.md) |
| The built-in type list: families, aliases, storage, operators, pseudo-types, `reg*` types | [types.md](references/builtins/types.md) |
| String functions and operators: `format`, regex, splitting, padding, quoting, hashing, encoding | [string-functions.md](references/builtins/string-functions.md) |
| Date and time functions: `now()` vs `clock_timestamp()`, `date_trunc`, `date_bin`, time zones, intervals | [datetime-functions.md](references/builtins/datetime-functions.md) |
| jsonb and array functions and operators | [json-array-functions.md](references/builtins/json-array-functions.md) |
| Aggregates, `FILTER`, grouping sets, window functions and frames | [aggregate-window-functions.md](references/builtins/aggregate-window-functions.md) |
| Session, settings, object lookup, size, lock, signal, backup and replication functions | [system-admin-functions.md](references/builtins/system-admin-functions.md) |
| `pg_catalog` vs `information_schema`, key catalogs, statistics and monitoring views with ready queries | [catalogs-views.md](references/builtins/catalogs-views.md) |
| Bundled contrib modules: pgcrypto, pg_trgm, citext, btree_gist, pg_stat_statements, auto_explain, postgres_fdw and more | [contrib-modules.md](references/extensions/contrib-modules.md) |
| SQL injection, access control, crypto, logging: OWASP mapped to PostgreSQL | [owasp.md](references/security/owasp.md) |
| Roles, grants, default privileges, the `public` schema, row-level security, `security_invoker` views | [roles-privileges.md](references/security/roles-privileges.md) |
| Authentication (SCRAM, OAuth, certificates), `pg_hba.conf`, TLS and connection settings | [auth-connections.md](references/security/auth-connections.md) |
| Writing or running pgTAP tests, `pg_prove`, TAP output in CI | [pgtap.md](references/testing/pgtap.md) |
| What to test, test data, and alternatives to pgTAP a project may choose | [test-strategy.md](references/testing/test-strategy.md) |
| Online schema changes: lock levels, `lock_timeout`, `NOT VALID`, `CONCURRENTLY`, expand and contract | [migrations.md](references/operations/migrations.md) |
| Slow queries: reading `EXPLAIN`, statistics, pg_stat_statements, settings, the optimization report format | [performance-explain.md](references/operations/performance-explain.md) |
| Vacuum and autovacuum, bloat, `REPACK` (19), reindexing, wraparound | [maintenance.md](references/operations/maintenance.md) |
| Backups, PITR, `pg_upgrade`, logical and physical replication | [backup-upgrade-replication.md](references/operations/backup-upgrade-replication.md) |
| Whether a feature exists on the target major and its fallback | [feature-matrix.md](references/versions/feature-matrix.md) |
| What changed or broke in each major from 15 to 19; support dates | [releases-15-19.md](references/versions/releases-15-19.md) |
| Reviewing a script or a pull request; the review and optimization report formats | [review-checklist.md](references/review-checklist.md) |
| Fixing an error or a review finding; common mistakes and their fixes | [pitfalls.md](references/pitfalls.md) |
| Anything deprecated, renamed or removed; what to use instead | [deprecations.md](references/deprecations.md) |
| Choosing between options; when each fits and when to avoid it | [decision-guides.md](references/decision-guides.md) |

### Third-party extensions and tools (`references/libs/`)

| Load when the task involves | File |
|---|---|
| Vector similarity search, embeddings, HNSW or IVFFlat indexes | [pgvector.md](references/libs/pgvector/pgvector.md) |
| Spatial data, `geometry` vs `geography`, SRIDs, spatial indexes | [postgis.md](references/libs/postgis/postgis.md) |
| Time-series hypertables, compression, continuous aggregates | [timescaledb.md](references/libs/timescaledb/timescaledb.md) |
| Automating partition creation and retention | [pg_partman.md](references/libs/pg_partman/pg_partman.md) |
| Scheduling jobs inside the database | [pg_cron.md](references/libs/pg_cron/pg_cron.md) |
| Statement and object audit logging for compliance | [pgaudit.md](references/libs/pgaudit/pgaudit.md) |
| Rebuilding bloated tables or indexes online | [pg_repack.md](references/libs/pg_repack/pg_repack.md) |
| Sharding and distributed tables | [citus.md](references/libs/citus/citus.md) |
| Connection pooling, pool modes, prepared statements and session state behind a pooler | [pgbouncer.md](references/libs/pgbouncer/pgbouncer.md) |
| Calling the database from Npgsql, node-postgres, postgres.js, psycopg, sqlx, pgx or JDBC: placeholders, `CALL`, `COPY` | [client-drivers.md](references/libs/drivers/client-drivers.md) |

## Templates (`assets/templates/`)

Runnable as written on PostgreSQL 18+ with Contoso names; apply in this order. Copy, drop `.template`, rename to
`.pgsql`. Below 18, replace `uuidv7()` with `public.uuid_generate_v4()` after `CREATE EXTENSION "uuid-ossp"` and lower the
version check.

| Template | Purpose |
|---|---|
| [audit-foundation.pgsql.template](assets/templates/audit-foundation.pgsql.template) | Owner and app roles, default privileges, the `audit` schema, actor function, audit trigger function, row-access log |
| [schema-script.pgsql.template](assets/templates/schema-script.pgsql.template) | File header, dependency block, schema with grants, two audited tables with constraints, indexes, comments |
| [query-function.pgsql.template](assets/templates/query-function.pgsql.template) | `fn_get_*` and keyset `fn_list_*` query functions with row-access auditing |
| [write-procedure.pgsql.template](assets/templates/write-procedure.pgsql.template) | `sp_create_*`, `sp_update_*` procedures with `INOUT` results and SQLSTATEs |
| [migration.pgsql.template](assets/templates/migration.pgsql.template) | `lock_timeout`, add column, `NOT VALID` then `VALIDATE`, `CREATE INDEX CONCURRENTLY` |
| [pgtap-test.pgsql.template](assets/templates/pgtap-test.pgsql.template) | pgTAP file covering schema, definer settings, privileges, errors by SQLSTATE and the audit trail |
| [pgsql-lint.json.template](assets/templates/pgsql-lint.json.template) | Project override file for the linter and for Claude: casing, UUID default, audit, definer policy, test framework |

## Worked examples

**1. "Add an invoices table to db/billing/schema.pgsql"**
Expected: read the project rules and sibling scripts first (step 2); load
[naming-and-layout.md](references/conventions/naming-and-layout.md) and
[audit-and-access.md](references/conventions/audit-and-access.md); write the table from `schema-script.pgsql.template`
with a header, `uuidv7()` key, `TEXT` plus named checks, audit columns and trigger, indexed foreign keys, comments on
every column and constraint; lint, then apply twice with `check-sql.sh`.

**2. "Review sales.fn_search_customers in db/sales/functions.pgsql"**
Expected: load [review-checklist.md](references/review-checklist.md) and [owasp.md](references/security/owasp.md); run
`pgsql_lint.py` on the file; check injection (string-built `EXECUTE`), the definer settings, `REVOKE ... FROM PUBLIC`,
SQLSTATEs and row-access auditing; report findings by severity as `file:line`, rule, fix, citing lint codes.

**3. "This report query takes 4 s; here is the EXPLAIN (ANALYZE, BUFFERS)"**
Expected: load [performance-explain.md](references/operations/performance-explain.md) and
[indexes.md](references/schema/indexes.md); find the dominant node (row estimates, filters removing most rows, sorts
spilling to disk); propose the smallest fix (an index created `CONCURRENTLY`, a rewrite, fresh statistics); report in
the optimization format and ask for the measured plan after the change instead of predicting a percentage.

## Scripts

| Script | Run | Purpose |
|---|---|---|
| pgsql_lint | `python3 -I ${CLAUDE_SKILL_DIR}/scripts/pgsql_lint.py <file-or-dir>... [--pg-version N] [--config FILE] [--disable CODE]... [--json]` | Static checks for the house rules and PostgreSQL traps; reads the nearest `.pgsql-lint.json`; `LEVEL code path:line: message` |
| check-sql | `bash ${CLAUDE_SKILL_DIR}/scripts/check-sql.sh [--pg N \| --image IMAGE] [--no-reapply] [--pgtap TEST]... <file>...` | Apply scripts in order to a throwaway `postgres` container, apply them again to prove idempotency, run pgTAP tests |

`pgsql_lint` exits 0 clean, 1 findings, 64 usage. `check-sql` exits 0 ok, 1 an apply or test failed, 3 no container
engine (skipped), 64 usage; it removes its container on exit and writes nothing on the host. Lint codes are listed in
[review-checklist.md](references/review-checklist.md#lint-codes).
