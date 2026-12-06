# Script structure

How a `.pgsql` schema script is built so it can run in order, fail early and run again safely: dependency checks,
version gates, idempotent DDL, extensions, ownership and how the file is executed. Open it when creating or changing a
schema script.

Applies to: PostgreSQL 15 to 19 (current to 19.0)

## Contents

- [Anatomy of a script](#anatomy-of-a-script)
- [Dependency verification](#dependency-verification)
- [Idempotent DDL](#idempotent-ddl)
- [Extensions](#extensions)
- [Ownership and grants](#ownership-and-grants)
- [Running scripts](#running-scripts)
- [The .pgsql suffix and tools](#the-pgsql-suffix-and-tools)
- [Sources](#sources)

## Anatomy of a script

1. File header ([naming-and-layout.md](naming-and-layout.md#header-blocks)).
2. Dependency verification `DO` block: server version, roles, schemas, tables and functions from earlier scripts.
3. Roles and extensions this script owns (guarded).
4. `CREATE SCHEMA IF NOT EXISTS ... AUTHORIZATION <owner_role>`, `ALTER SCHEMA ... OWNER TO`, `GRANT USAGE`.
5. Types, then tables, each followed by its comments, indexes and triggers.
6. Routines, each followed by `ALTER ... OWNER TO`, `REVOKE ALL ... FROM PUBLIC`, `GRANT EXECUTE` and `COMMENT ON`.

`assets/templates/schema-script.pgsql.template` is a runnable example of the whole shape.

## Dependency verification

Every script except the first checks what it needs and stops with a clear message. Use the `to_reg*` functions: they
return NULL instead of raising when the object is missing, resolve names the way the server does (case folding,
schema qualification), and need no catalog joins.

```sql
DO $$
BEGIN
	IF current_setting('server_version_num')::int < 180000 THEN
		RAISE EXCEPTION 'The sales schema requires PostgreSQL 18 or later.'
			USING ERRCODE = 'feature_not_supported';
	END IF;

	IF to_regnamespace('audit') IS NULL
		OR to_regprocedure('audit.set_audit_columns()') IS NULL THEN
		RAISE EXCEPTION 'Run audit-foundation.pgsql first.'
			USING ERRCODE = 'undefined_object';
	END IF;
END
$$;
```

| Check | Function |
|---|---|
| Schema | `to_regnamespace('sales')` |
| Table, view, index, sequence | `to_regclass('sales.orders')` |
| Function or procedure with arguments | `to_regprocedure('audit.sp_record_row_access(text, text, jsonb[])')` |
| Function by name only (NULL if ambiguous) | `to_regproc('audit.get_actor')` |
| Type | `to_regtype('sales.order_status')` |
| Role | `to_regrole('contoso_app')` |
| Server version | `current_setting('server_version_num')::int` (e.g. `190000`); never parse `version()` |

Use `RAISE WARNING` instead of `RAISE EXCEPTION` for an optional dependency.

## Idempotent DDL

A script must run twice with no error and no change the second time. `IF NOT EXISTS` checks the name only; it does not
compare the definition, so a changed column list in `CREATE TABLE IF NOT EXISTS` is silently ignored. Change an existing
table with an explicit migration ([migrations.md](../operations/migrations.md)).

| Object | Re-runnable form |
|---|---|
| Schema, table, index, sequence, extension | `CREATE ... IF NOT EXISTS` |
| Column | `ALTER TABLE ... ADD COLUMN IF NOT EXISTS` |
| Function, procedure, view, trigger | `CREATE OR REPLACE` (`CREATE OR REPLACE TRIGGER` exists since 14) |
| Constraint added later | a `DO` block that checks `pg_constraint` (`conrelid = 'sales.orders'::regclass AND conname = '...'`) |
| Type, domain | a `DO` block: `IF to_regtype('sales.order_status') IS NULL THEN CREATE TYPE ...; END IF;` |
| Role | a `DO` block with `to_regrole(...) IS NULL` |
| Enum value | `ALTER TYPE ... ADD VALUE IF NOT EXISTS` |

`CREATE OR REPLACE FUNCTION` cannot change the return type, the names of input parameters or the type of an `OUT`/`INOUT`
parameter; that needs `DROP FUNCTION` first, which also drops grants and comments, so re-run those statements after it.
Changing a function's arguments creates a new overload; drop the old signature explicitly.

## Extensions

```sql
CREATE EXTENSION IF NOT EXISTS "uuid-ossp" WITH SCHEMA public;  -- PostgreSQL 17 and older only
```

- On 18 and later use the core `uuidv7()` and install no UUID extension. Below 18 the house default is
  `uuid_generate_v4()` from `uuid-ossp` (the quotes are required because of the hyphen).
- A SECURITY DEFINER routine pins `search_path` to its own schema, so it must call extension functions schema-qualified:
  `public.uuid_generate_v4()`, `public.crypt(...)`. Column defaults are resolved when the table is created and are not
  affected.
- Check availability with `SELECT name, default_version, installed_version FROM pg_available_extensions`.
- Extension and module details: [contrib-modules.md](../extensions/contrib-modules.md).

## Ownership and grants

- Objects are owned by a dedicated NOLOGIN role (`contoso_owner`), never by the login that runs the script and never by a
  superuser: a SECURITY DEFINER routine runs with its owner's rights.
- Follow each object with `ALTER ... OWNER TO contoso_owner` (the runner must be a member of that role or a superuser).
- `GRANT USAGE ON SCHEMA sales TO contoso_app` is required before any `EXECUTE` grant in that schema works.
- Routines get `EXECUTE` for `PUBLIC` by default: `REVOKE ALL ON FUNCTION ... FROM PUBLIC` after every routine, and set
  `ALTER DEFAULT PRIVILEGES REVOKE EXECUTE ON ROUTINES FROM PUBLIC` (for the runner) and
  `ALTER DEFAULT PRIVILEGES FOR ROLE contoso_owner REVOKE EXECUTE ON ROUTINES FROM PUBLIC` once.
- Since 15, new databases no longer let `PUBLIC` create objects in schema `public`; do not rely on `public` for
  application objects. Details: [roles-privileges.md](../security/roles-privileges.md).

## Running scripts

- `psql -X -v ON_ERROR_STOP=1 -f script.pgsql`: `-X` skips `~/.psqlrc`; without `ON_ERROR_STOP` psql continues after an
  error and exits 0.
- Add `--single-transaction` (`-1`) to make a script all-or-nothing, except when it contains `CREATE INDEX
  CONCURRENTLY`, `REINDEX ... CONCURRENTLY`, `DETACH PARTITION ... CONCURRENTLY`, `VACUUM` or `ALTER TYPE ... ADD VALUE`
  followed by use of the value; those run in autocommit mode.
- Scripts run in the order their dependency blocks imply; record the order in the project's setup documentation.
- Before reporting a script done, apply it twice to a throwaway server (the bundled `check-sql.sh` does this when a
  container engine is available) and lint it.

## The .pgsql suffix and tools

- The official `postgres` container image runs only `*.sql`, `*.sql.gz` and `*.sh` files from
  `/docker-entrypoint-initdb.d`, and only on an empty data directory; a `.pgsql` file there is not run. Mount a small
  `*.sh` wrapper that runs `psql -v ON_ERROR_STOP=1 -f` on the `.pgsql` files in order.
- Migration tools look for their own suffix. Flyway's `sqlMigrationSuffixes` defaults to `[".sql"]`; add `".pgsql"`
  (`sqlMigrationSuffixes = [".sql", ".pgsql"]`). Flyway also runs each migration in a transaction by default
  (`executeInTransaction`), which `CONCURRENTLY` statements cannot use; turn it off for that migration and set
  `postgresql.transactionalLock = false`, as Flyway's docs say for `CREATE INDEX CONCURRENTLY`. Sqitch's `extension` defaults to `sql` and can be
  set to `pgsql`. For other tools, check the suffix setting before renaming files.
- Editors and linters that key on `.sql` need the `.pgsql` association added.

## Sources

- https://www.postgresql.org/docs/current/functions-info.html
- https://www.postgresql.org/docs/current/sql-createtable.html
- https://www.postgresql.org/docs/current/sql-createfunction.html
- https://www.postgresql.org/docs/current/sql-createextension.html
- https://www.postgresql.org/docs/current/sql-alterdefaultprivileges.html
- https://www.postgresql.org/docs/current/ddl-schemas.html
- https://www.postgresql.org/docs/current/app-psql.html
- https://www.postgresql.org/docs/current/uuid-ossp.html
- https://hub.docker.com/_/postgres
- https://sqitch.org/docs/manual/sqitch-configuration/
- https://documentation.red-gate.com/fd/reference/configuration/flyway-namespace/flyway-sql-migration-suffixes-setting
- https://documentation.red-gate.com/fd/reference/configuration/flyway-namespace/flyway-execute-in-transaction-setting
- https://documentation.red-gate.com/fd/flyway-postgresql-transactional-lock-setting-277579114.html

Verified against PostgreSQL 19.0 on 2026-12-06.
