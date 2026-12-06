# Database test strategy

What to test in a PostgreSQL schema and its routines, how to isolate and run the tests, and which alternatives to pgTAP
exist; open it when planning a test suite, setting up CI for database code or choosing a framework.

Applies to: PostgreSQL 15 to 19 (current to 19.0)

## Contents

- [Framework choice](#framework-choice)
- [What to test](#what-to-test)
- [Isolation](#isolation)
- [Test data](#test-data)
- [Script and migration checks](#script-and-migration-checks)
- [Throwaway database](#throwaway-database)
- [CI](#ci)
- [Alternatives](#alternatives)
- [Sources](#sources)

## Framework choice

- Default: pgTAP with `pg_prove`, in `.pgsql` files, see [pgtap.md](pgtap.md).
- A project-level choice of test framework overrides pgTAP: if the repository already tests the database through an
  application test runner, a different SQL framework or `pg_regress`, follow it and apply the checklist below with that
  tool. Do not add a second framework next to an established one.
- Whatever the tool, test against the same major version as production (and, for libraries, every supported major, 15 to
  19), on a real PostgreSQL server. An embedded or emulated database does not exercise roles, RLS, `SECURITY DEFINER`,
  `search_path` or extensions.

## What to test

| Area | Assert | Why |
|---|---|---|
| Constraints | valid rows are accepted; each `NOT NULL`, `CHECK`, `UNIQUE`, foreign key rejects with the exact SQLSTATE (`23502`, `23514`, `23505`, `23503`) | constraints are the invariants; a dropped one must fail a test |
| Defaults and types | column types, defaults, nullability (`col_type_is`, `col_default_is`, `col_not_null`) | catches silent drift in a re-applied script |
| Routines, happy path | return values, `INOUT` outputs, rows written, idempotent `INSERT ... ON CONFLICT` | the contract the application depends on |
| Routines, error path | each `RAISE EXCEPTION ... USING ERRCODE` fires with its SQLSTATE; bad input is rejected; `NULL` arguments | assert SQLSTATE, not message text (messages are localized) |
| Routine metadata | `is_definer`, owner, `volatility_is`, return type, pinned `search_path` (`proconfig`) | a missing `SET search_path` is a security bug |
| Privileges | `PUBLIC` has no `EXECUTE` on API routines (the `REVOKE ... FROM PUBLIC` took effect); `contoso_app` has `EXECUTE` and no table privileges; no `GRANT ALL`; schema `USAGE` present | grants drift silently |
| RLS | per role: owner and `BYPASSRLS` behaviour as designed, each tenant sees only its rows, no tenant setting returns nothing, `WITH CHECK` blocks cross-tenant writes | see [roles-privileges.md](../security/roles-privileges.md#row-level-security) |
| Triggers and audit columns | the trigger fires on insert and update, audit columns and identity (`app.user`, `application_name`, `session_user` fallback) are set | see [audit-and-access.md](../conventions/audit-and-access.md) |
| Idempotency | applying each script twice succeeds and changes nothing | scripts are re-run in every environment |
| Migrations | up migrations apply on a copy of the production schema and pass the suite; data migrations are run on representative rows | the only test that matches production shape |
| Indexes and plans | needed indexes exist (`has_index`); a plan check only when a regression was observed | plan tests are brittle; see [performance-explain.md](../operations/performance-explain.md) |

- One concern per file: structure, privileges, rls, one file per routine group. Name them so the run order is readable
  (`010_structure.pgsql`, `020_privileges.pgsql`).
- Use exact-set assertions (`policies_are`, `tables_are`, `functions_are`) for security-relevant objects so additions are
  reviewed.
- Test the negative as much as the positive: a role without a grant gets SQLSTATE `42501`.

## Isolation

- Each test file or function runs in a transaction that is rolled back. PostgreSQL DDL is transactional, so tests may
  create tables, roles and policies without cleanup.
- Never `COMMIT` in a test or in the routine under test (a procedure that commits ends the isolation). Test such routines
  in a disposable database, not by rollback.
- Rollback does not undo sequence advances, so assert on values you set, not on generated ones.
- `now()` is the transaction start time and is constant inside the test transaction: a trigger that sets `updated_at =
  now()` produces `updated_at = created_at`. Assert with `clock_timestamp()` inputs, explicit timestamps, or two
  separate transactions.
- Tests that need real concurrency (locks, `SKIP LOCKED`, serialization failures) need separate sessions committing to a
  scratch database; rollback isolation cannot express them. See [concurrency-locking.md](../sql/concurrency-locking.md).
- Role-based tests: `SET LOCAL ROLE contoso_app` inside the transaction; the connecting role needs the `SET` option on it
  (since 16). `RESET ROLE` before structural assertions.

## Test data

- Builders: small SQL functions in a `tests` schema that insert one valid row with sensible defaults and take overrides
  (`tests.fn_make_order(p_customer_id UUID, p_total NUMERIC DEFAULT 10)` returns the new id). Tests call builders instead of
  repeating `INSERT` lists, so a new `NOT NULL` column is fixed in one place.
- Deterministic keys for fixtures that tests refer to (`'00000000-0000-0000-0000-0000000000a1'`); `uuidv7()` /
  `gen_random_uuid()` for rows whose key does not matter.
- Fixtures: a minimal seed file (reference data, one or two tenants) loaded once per test database; per-test data stays
  inside the test transaction.
- No production data in tests; copy structure, not rows, or use generated data.
- Keep every test independent of row order: use `ORDER BY` or `set_eq`/`bag_eq`.

## Script and migration checks

- Idempotent re-apply: run the full install script on an empty database, run it again on the same database, then run
  the suite. Any error on the second run is a bug (`CREATE` without `IF NOT EXISTS` or `OR REPLACE`, `ALTER ... ADD` without
  `IF NOT EXISTS`).
- Drift check: dump the schema after the first and second run (`pg_dump --schema-only`) and compare; a diff means the
  re-run changed something.
- Migrations: restore a schema-only dump of production into the throwaway database, apply pending migrations, run the
  suite. For data migrations, add a small representative data set including the awkward cases (nulls, duplicates, old
  enum-like values). Rules for migrations: [migrations.md](../operations/migrations.md).
- Downgrade path is a separate decision; if rollbacks are supported, test them the same way.
- Upgrade checks across majors (15 to 19) belong in [backup-upgrade-replication.md](../operations/backup-upgrade-replication.md).

## Throwaway database

```
# one container per test run; the image tag is the production major
docker run --rm -d --name contoso-test -e POSTGRES_PASSWORD=test -p 54329:5432 postgres:<major> \
	-c fsync=off -c synchronous_commit=off -c full_page_writes=off
```

- `fsync = off` and `full_page_writes = off` risk unrecoverable corruption after a crash; the docs allow them only when
  the whole database can be recreated from external data, which is the case for a test instance and never for anything
  else. `synchronous_commit = off` cannot corrupt (it can lose the latest commits). Keep these flags out of any shared
  or production configuration.
- Put the data directory on tmpfs for speed when the image allows it.
- Create the database per run, install the extension (`CREATE EXTENSION pgtap`) and the roles the suite expects
  (`contoso_owner`, `contoso_app`) in the setup step, load the schema, then run the tests.
- Wait for readiness before connecting (`pg_isready`), and tear the container down even on failure.
- Without Docker: `initdb`, then `pg_ctl` on a scratch directory and a non-default port; `initdb --no-sync` skips fsyncs
  while creating the cluster.

## CI

1. Matrix over the supported majors (15 to 19) for shared libraries, or only the production major for an application.
2. Start the database, create roles and the test database, install pgTAP.
3. Apply the schema scripts twice (idempotency), then load fixtures.
4. Run the suite (`pg_prove --ext .pgsql -r tests/`); the non-zero exit status fails the job.
5. Upload the TAP output or `pg_prove --timer` summary as an artifact; keep failures readable (`--verbose` or `-f`).

- Run tests as a role that is not a superuser where possible, switching with `SET LOCAL ROLE` for the privileged checks;
  a superuser connection hides missing grants.
- Fail the build on lint of the SQL (style, `search_path` pinning) in the same job if the project has a linter.

## Alternatives

| Option | Choose when | Avoid when |
|---|---|---|
| pgTAP with `pg_prove` (default) | the tests target schema, routines, privileges and RLS in SQL | the repository standard is another framework |
| Application integration tests against a real PostgreSQL in a container (for example Testcontainers) | database access goes through an ORM or data layer whose behaviour matters; the team already runs such tests | the schema, privilege or RLS logic needs direct assertions that the data layer hides |
| `pg_regress` (`make installcheck`) | testing an extension: `sql/*.sql` scripts compared with `expected/*.out`, listed in `REGRESS` (`REGRESS_OPTS` adds switches; `TAP_TESTS` adds Perl TAP tests) | plain schema tests: output diffs are brittle against locale and version differences |
| Plain `psql -f` scripts with `\set ON_ERROR_STOP` | a smoke check with no framework available | anything needing assertions or reports |

- With an application-side suite, still cover privileges, RLS and routine metadata with at least a few catalog checks
  executed as `contoso_app`.
- With `pg_regress`, outputs containing `now()`, OIDs, generated UUIDs or locale-dependent messages produce spurious diffs;
  select only deterministic columns.
- Mixing is acceptable when the roles are distinct: pgTAP for the schema contract, the application suite for behaviour.

## Sources

- https://pgtap.org/documentation.html
- https://pgtap.org/pg_prove.html
- https://www.postgresql.org/docs/current/extend-pgxs.html
- https://www.postgresql.org/docs/current/runtime-config-wal.html
- https://www.postgresql.org/docs/current/sql-set-role.html
- https://www.postgresql.org/docs/current/ddl-priv.html
- https://www.postgresql.org/docs/current/ddl-rowsecurity.html

Verified against PostgreSQL 19.0 on 2026-12-06.
