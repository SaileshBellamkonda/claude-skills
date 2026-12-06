# pgTAP

pgTAP unit tests for schemas, routines, privileges and row level security, run with `pg_prove`; open it when writing or
running database tests and no project-level framework has been chosen.

Applies to: pgTAP 1.3.4 on PostgreSQL 15 to 19 (pgTAP states support for PostgreSQL 9.1 or later and gives no upper bound)

## Contents

- [Install](#install)
- [Test file anatomy](#test-file-anatomy)
- [Assertions](#assertions)
- [Testing as another role](#testing-as-another-role)
- [xUnit style](#xunit-style)
- [pg_prove](#pg_prove)
- [TAP output](#tap-output)
- [Complete example](#complete-example)
- [Sources](#sources)

## Install

- pgTAP is the default test framework of this skill; a project-level choice of another framework overrides it
  ([test-strategy.md](test-strategy.md#alternatives)).
- Current release: pgTAP 1.3.4 (2025-10-04, per its PGXN listing). It must be installed on the database server host
  (it cannot be installed from a remote client); with Docker, install inside the container.
- Source: `make`, `make install`, `make installcheck` (use `PG_CONFIG=/path/to/pg_config` when several versions are
  installed). Packages: Debian and Ubuntu publish pgTAP packages (the pgtap.org page names `apt-get install pgtap`; PGDG
  packages are per major version, typically `postgresql-NN-pgtap`; check with `apt-cache search pgtap`).
- Enable in a throwaway test database only, as a superuser: `CREATE EXTENSION IF NOT EXISTS pgtap;`. Never in production.
- Run the pgTAP suite itself as a superuser (`must be owner of database regression` otherwise).
- `pg_prove` is a separate Perl program (see [pg_prove](#pg_prove)) that runs on the client.

## Test file anatomy

```sql
BEGIN;
SELECT plan(3);

SELECT has_table('sales', 'orders', 'sales.orders exists');
SELECT is(1 + 1, 2, 'arithmetic works');
SELECT lives_ok($$SELECT 1$$, 'query runs');

SELECT * FROM finish();
ROLLBACK;
```

- Everything runs inside a transaction that ends in `ROLLBACK`, so tests leave no data, roles or objects behind.
- `plan(n)` declares the count up front; a mismatch fails the file. `SELECT * FROM no_plan();` skips the count (the docs
  say to avoid it); `finish()` reports failures, and `finish(true)` raises an exception when a test failed.
- Always call `finish()` before `ROLLBACK`. Every assertion returns TAP text; only `SELECT` it.
- A statement error aborts the transaction: later assertions fail with "current transaction is aborted". Test failure paths
  with `throws_ok`, which wraps the statement in a subtransaction.
- Use `$$ ... $$` for the SQL under test; escape nested quotes with `$q$ ... $q$` when the SQL itself contains `$$`.

## Assertions

General and result assertions:

| Assertion | Purpose |
|---|---|
| `ok(boolean, description)` | any boolean |
| `is(have, want, description)`, `isnt(...)` | equality; `NULL` compares correctly |
| `matches(have, regex, description)`, `imatches`, `alike`, `ialike` | regex and `LIKE` |
| `results_eq(sql, sql_or_array_or_cursor, description)` | ordered result equality |
| `set_eq(sql, sql_or_array, description)` | same rows ignoring order and duplicates |
| `bag_eq(sql, sql_or_array, description)` | same rows ignoring order, counting duplicates |
| `is_empty(sql, description)`, `isnt_empty(...)` | no rows / some rows |
| `row_eq(sql, record, description)` | a single row |
| `lives_ok(sql, description)` | statement runs without error |
| `throws_ok(sql, errcode, errmsg, description)` | statement raises that error |
| `performs_ok(sql, milliseconds, description)` | statement finishes within the time |
| `diag(text)`, `skip(reason, n)`, `todo_start(reason)` / `todo_end()` | diagnostics, skips, expected failures |

`throws_ok` forms: `(sql)`, `(sql, errcode)`, `(sql, errcode, errmsg)`, `(sql, errcode, errmsg, description)`,
`(sql, errmsg)` and `(sql, errmsg, description)`.

- Assert the SQLSTATE, not the message: `throws_ok($$...$$, '23505', NULL, 'duplicate rejected')`. A `NULL` third argument
  skips the message check (messages are localized), and the description stays in the fourth position.
- With two or three arguments, a second argument exactly five bytes long is read as an error code. To test a five-byte
  message, use the four-argument form.
- `results_eq` is order sensitive: add `ORDER BY` to both sides, or use `set_eq` / `bag_eq`.
- Compare queries as SQL text: `set_eq('SELECT id FROM sales.orders', ARRAY['a', 'b'])`. Prepared statement names also work.

Schema assertions (a trailing `description` is optional, but see the ambiguity rule below):

| Assertion | Arguments |
|---|---|
| `has_schema` | `(schema)` |
| `has_table`, `has_view`, `has_materialized_view`, `has_type` | `(schema, name)` or `(name)` |
| `has_column` | `(schema, table, column, description)` or `(table, column)` |
| `col_type_is` | `(schema, table, column, type, description)` or `(table, column, type)` |
| `col_not_null`, `col_is_pk`, `col_is_unique` | `(schema, table, column, description)` |
| `col_default_is` | `(schema, table, column, default, description)`; literal default as its plain value (`'open'`), function default as a string (`'now()'`), expected `NULL` cast (`NULL::TEXT`); special SQL functions print as `CURRENT_USER` |
| `has_pk` | `(schema, table, description)` |
| `has_fk` | `(schema, table, description)`; `fk_ok(fk_schema, fk_table, fk_columns, pk_schema, pk_table, pk_columns)` checks the targets |
| `has_index`, `index_is_unique` | `(schema, table, index, columns, description)`; `(schema, table, index, description)` |
| `has_trigger`, `trigger_is` | `(schema, table, trigger, description)`; `(schema, table, trigger, func_schema, function, description)` |
| `has_function`, `function_returns` | `(schema, function, args NAME[])`; `(schema, function, args, type)` |
| `is_definer`, `volatility_is` | `(schema, function, args)`; `(schema, function, args, 'stable')` |
| `has_role`, `has_extension` | `(role)`; `(schema, extension)` |
| `tables_are`, `columns_are`, `functions_are`, `schemas_are` | exact set; fails on extras, which catches drift |

Ambiguity rule: the schema-qualified and unqualified forms overload on the same text arguments, so a call such as
`col_not_null('sales', 'orders', 'tenant_id')` can be read as `(table, column, description)`. Always pass a description
(or a typed `NAME[]`) on schema-qualified calls.

Arguments for routines are `NAME[]` of argument types: `ARRAY['uuid', 'text']`, or `ARRAY[]::NAME[]` for none.

Privilege, ownership and policy assertions:

| Assertion | Arguments |
|---|---|
| `table_privs_are` | `(schema, table, role, ARRAY['SELECT'])`; empty array means none |
| `column_privs_are` | `(schema, table, column, role, privileges)` |
| `function_privs_are` | `(schema, function, args, role, privileges)` |
| `schema_privs_are`, `database_privs_are` | `(schema, role, privileges)`; `(database, role, privileges)` |
| `table_owner_is`, `function_owner_is`, `schema_owner_is`, `db_owner_is` | owner checks |
| `is_member_of` | `(role, member)` or `(role, ARRAY[members])` |
| `policies_are` | `(schema, table, ARRAY[policy names])` exact set |
| `policy_roles_are`, `policy_cmd_is` | `(schema, table, policy, roles)`; `(schema, table, policy, 'ALL')` |

- `*_privs_are` compares the privileges the role holds directly or through `PUBLIC`; the check for "`PUBLIC` cannot execute
  this routine" is clearer with `has_function_privilege('public', 'sales.fn_get_order(uuid, boolean)', 'EXECUTE')` inside `ok(NOT ...)`.
- Prefer `*_are` (exact sets) for security objects: a new unreviewed policy or grant fails the test instead of passing silently.

## Testing as another role

pgTAP's documentation does not cover running tests under a restricted role; the pattern below is plain PostgreSQL. For
grant checks prefer `*_privs_are` and `has_function_privilege()` over switching role; switch only to prove RLS and
routed access.

```sql
SET LOCAL ROLE contoso_app;           -- the connecting role needs the SET option on contoso_app (since 16)
SET LOCAL app.tenant_id = '00000000-0000-0000-0000-0000000000a1';
DO $$
BEGIN
	PERFORM set_config('t.seen', (SELECT count(*) FROM sales.rls_probe)::TEXT, true);
END
$$;
RESET ROLE;
SELECT is(current_setting('t.seen'), '1', 'tenant A sees one row');
```

- Capture while switched, assert after `RESET ROLE`: the assertion then does not depend on the restricted role reaching
  pgTAP's functions and session temp tables. `set_config(..., true)` keeps the value for the transaction.
- To capture an error, catch it in the `DO` block (`EXCEPTION WHEN OTHERS THEN PERFORM set_config('t.sqlstate',
  SQLSTATE, true);`) and assert the stored SQLSTATE (`42501` for a missing grant).
- `SET LOCAL ROLE` ends with the transaction; `RESET ROLE` returns to the connecting role. `SET ROLE` does not re-apply the
  role's `ALTER ROLE ... SET` defaults (they apply at login), so set `app.*` settings explicitly.
- The test connection is usually a superuser or the owner, who bypass RLS (the owner unless `FORCE ROW LEVEL SECURITY`).
  An RLS test that never switches role proves nothing.
- A `SECURITY DEFINER` routine reads the table as its owner, so the policy must name `contoso_owner` and the table must be
  `FORCE`d; a policy `TO contoso_app` alone never applies inside it and the routine returns no rows.
- Test the negative: a role without the grant gets SQLSTATE `42501`; no tenant setting returns no rows (fail closed); a
  second tenant sees none of the first tenant's rows; an insert with another tenant's id fails `WITH CHECK` (`42501`).
- The templates' `sales` schema has no RLS, so the complete example below creates a throwaway table with a policy inside
  its own transaction (DDL rolls back with the rest).

## xUnit style

Put test functions in a schema and run them with `runtests()`; each returns `SETOF TEXT` and `RETURN NEXT`s assertions.

```sql
CREATE SCHEMA IF NOT EXISTS tests;

CREATE OR REPLACE FUNCTION tests.setup_customer()
RETURNS SETOF TEXT
LANGUAGE plpgsql
AS $BODY$
BEGIN
	INSERT INTO sales.customers (id, email, name)
	VALUES ('01938a6e-0000-7000-8000-000000000001', 'buyer@contoso.example', 'Contoso Buyer');
END;
$BODY$;

CREATE OR REPLACE FUNCTION tests.test_negative_total_rejected()
RETURNS SETOF TEXT
LANGUAGE plpgsql
AS $BODY$
BEGIN
	RETURN NEXT throws_ok(
		$$INSERT INTO sales.orders (customer_id, total) VALUES ('01938a6e-0000-7000-8000-000000000001', -1)$$,
		'23514', NULL, 'negative total violates chk_orders_total');
END;
$BODY$;

SELECT * FROM runtests('tests'::NAME);
```

| Name pattern | Runs |
|---|---|
| `startup*` | once before all tests, alphabetical |
| `setup*` | before each test |
| `test*` | the tests (default pattern for `runtests()`) |
| `teardown*` | after each test (not run after a test that died) |
| `shutdown*` | once after all tests |

- `runtests()`, `runtests(schema)`, `runtests(pattern)`, `runtests(schema, pattern)`; cast a lone schema to `NAME` so it is
  not read as a pattern (`text` is a pattern).
- It prints the plan itself: do not call `plan()` or `finish()`. All tests run in one transaction, each in a subtransaction
  with its setup and teardown, rolled back after each test. Sequences are not rolled back.
- Use files for structure and privilege checks and xUnit for behaviour that needs shared setup.

## pg_prove

`pg_prove` runs test files (or xUnit functions) through `psql` and summarizes the TAP.

| Flag | Meaning |
|---|---|
| `-d`, `--dbname` | database (default `$PGDATABASE` or the OS user name) |
| `-U`, `-h`, `-p` | user (`$PGUSER`), host (`$PGHOST`; a leading slash is a socket directory), port (`$PGPORT`) |
| `-r`, `--recurse` | descend into subdirectories |
| `--ext EXT` | extension pg_prove treats as SQL tests, for directory scans and for named files alike; default `.pg`; repeatable |
| `-R`, `--runtests` | run `runtests()` instead of files; `-s`, `--schema SCHEMA` and `-x`, `--match REGEX` imply it |
| `-S`, `--set VAR=VALUE`, `-P`, `--pset OPT=VAL` | psql `\set` and `\pset` |
| `-j N`, `--shuffle`, `-D`, `--dry` | parallel jobs, random order, list without running |
| `-v`, `-f` (`--failures`), `-t` (`--timer`), `-c`/`--nocolor`, `-b`/`--psql-bin` | output and psql path |

```
pg_prove -U postgres -d contoso_test --ext .pgsql -r tests/
pg_prove -U postgres -d contoso_test --ext .pgsql tests/orders.pgsql tests/privileges.pgsql
pg_prove -U postgres -d contoso_test --runtests --schema tests
```

- Always pass `--ext .pgsql`, even for files named on the command line: without it pg_prove runs a file with an
  unknown extension as a Perl test ("Can't locate object method ...", "Dubious, test returned 255"). Checked with
  pg_prove from the PGDG `postgresql-19-pgtap` package.
- Exit status is non-zero when any file fails or its plan does not match: use it as the CI gate.
- The pg_prove page's option list reuses `-r` and `-f` for two options each; use the long names in scripts.
- Connection options can also come from `PGHOST`, `PGPORT`, `PGUSER`, `PGDATABASE`, `PGPASSWORD`/`PGPASSFILE`.
- Without `pg_prove`: `psql -X -d contoso_test -f tests/orders.pgsql` prints TAP lines; add `\pset tuples_only true`,
  `\pset format unaligned` and `\set ON_ERROR_STOP true` at the top for clean TAP.

## TAP output

```
1..3
ok 1 - sales.orders exists
not ok 2 - arithmetic works
# Failed test 2: "arithmetic works"
#         have: 3
#         want: 2
ok 3 - query runs
```

`pg_prove` prints per-file results and a summary: `All tests successful.`, `Files=5, Tests=216`, `Result: PASS`. A
`not ok` line is followed by `#` diagnostics with `have`/`want`; read those before editing the test.

## Complete example

`tests/orders.pgsql`, written against the skill's `sales` templates: `sales.customers`, `sales.orders` (`customer_id`
`NOT NULL` with `fk_orders_customer`, `status` defaulting to `'pending'` with `chk_orders_status`, `total` with
`chk_orders_total`), the trigger `tr_orders_audit_columns`, and the definer routines `sales.fn_get_order` and
`sales.sp_create_order` owned by `contoso_owner`. Run as a superuser or the schema owner.

```sql
BEGIN;
SELECT plan(20);

-- structure
SELECT has_table('sales', 'orders', 'sales.orders exists');
SELECT col_type_is('sales', 'orders', 'id', 'uuid', 'orders.id is a UUID');
SELECT col_not_null('sales', 'orders', 'customer_id', 'customer_id is required');
SELECT col_default_is('sales', 'orders', 'status', 'pending', 'status defaults to pending');
SELECT has_pk('sales', 'orders', 'orders has a primary key');
SELECT fk_ok('sales', 'orders', 'customer_id', 'sales', 'customers', 'id', 'orders.customer_id references customers.id');
SELECT has_index('sales', 'orders', 'idx_orders_customer_id', 'the FK column customer_id is indexed');
SELECT has_trigger('sales', 'orders', 'tr_orders_audit_columns', 'orders has the audit trigger');

-- routine contract and privileges
SELECT is_definer('sales', 'fn_get_order', ARRAY['uuid', 'boolean'], 'fn_get_order is SECURITY DEFINER');
SELECT function_owner_is('sales', 'fn_get_order', ARRAY['uuid', 'boolean'], 'contoso_owner', 'fn_get_order is owned by contoso_owner');
SELECT ok(has_function_privilege('contoso_app', 'sales.fn_get_order(uuid, boolean)', 'EXECUTE'), 'contoso_app can execute fn_get_order');
SELECT ok(NOT has_function_privilege('public', 'sales.fn_get_order(uuid, boolean)', 'EXECUTE'), 'PUBLIC cannot execute fn_get_order');
SELECT ok(NOT has_table_privilege('contoso_app', 'sales.orders', 'SELECT'), 'contoso_app has no direct SELECT on sales.orders');

-- fixture and behaviour
INSERT INTO sales.customers (id, email, name)
VALUES ('01938a6e-0000-7000-8000-000000000001', 'buyer@contoso.example', 'Contoso Buyer');

SELECT lives_ok(
	$$CALL sales.sp_create_order('01938a6e-0000-7000-8000-000000000001', 42.50, '{"channel": "web"}', NULL, NULL)$$,
	'sp_create_order succeeds for an active customer');
SELECT throws_ok(
	$$CALL sales.sp_create_order('00000000-0000-0000-0000-000000000000', 1, '{}', NULL, NULL)$$,
	'P0002', NULL, 'sp_create_order raises no_data_found for an unknown customer');
SELECT throws_ok(
	$$INSERT INTO sales.orders (customer_id, total) VALUES ('01938a6e-0000-7000-8000-000000000001', -1)$$,
	'23514', NULL, 'negative total violates chk_orders_total');

-- row level security: a throwaway table, created and rolled back with the test
CREATE TABLE sales.rls_probe (id INTEGER NOT NULL, tenant_id UUID NOT NULL);
ALTER TABLE sales.rls_probe ENABLE ROW LEVEL SECURITY;
ALTER TABLE sales.rls_probe FORCE ROW LEVEL SECURITY;
CREATE POLICY pol_rls_probe_tenant ON sales.rls_probe
	USING (tenant_id = NULLIF(current_setting('app.tenant_id', true), '')::UUID);
GRANT SELECT ON sales.rls_probe TO contoso_app;
INSERT INTO sales.rls_probe (id, tenant_id) VALUES
	(1, '00000000-0000-0000-0000-0000000000a1'),
	(2, '00000000-0000-0000-0000-0000000000b2'),
	(3, '00000000-0000-0000-0000-0000000000b2');

SET LOCAL ROLE contoso_app;
SET LOCAL app.tenant_id = '00000000-0000-0000-0000-0000000000a1';
DO $$ BEGIN PERFORM set_config('t.seen_a', (SELECT count(*) FROM sales.rls_probe)::TEXT, true); END $$;
SET LOCAL app.tenant_id = '00000000-0000-0000-0000-0000000000b2';
DO $$ BEGIN PERFORM set_config('t.seen_b', (SELECT count(*) FROM sales.rls_probe)::TEXT, true); END $$;
SET LOCAL app.tenant_id = '';
DO $$ BEGIN PERFORM set_config('t.seen_none', (SELECT count(*) FROM sales.rls_probe)::TEXT, true); END $$;
RESET ROLE;

SELECT policies_are('sales', 'rls_probe', ARRAY['pol_rls_probe_tenant'], 'exactly one policy');
SELECT is(current_setting('t.seen_a'), '1', 'tenant A sees one row');
SELECT is(current_setting('t.seen_b'), '2', 'tenant B sees two rows');
SELECT is(current_setting('t.seen_none'), '0', 'no tenant context returns nothing');

SELECT * FROM finish();
ROLLBACK;
```

## Sources

- https://pgtap.org/
- https://pgtap.org/documentation.html
- https://pgtap.org/pg_prove.html
- https://www.postgresql.org/docs/current/sql-set-role.html
- https://www.postgresql.org/docs/current/ddl-rowsecurity.html
- https://www.postgresql.org/docs/current/functions-admin.html

Verified against pgTAP 1.3.4 on 2026-12-06.
