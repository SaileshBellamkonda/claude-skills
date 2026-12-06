# Roles, privileges and row level security

Role design, GRANT/REVOKE and default privileges, predefined roles, row level security, `security_invoker` views and the
`SECURITY DEFINER` checklist; open it when creating roles, writing grants or reviewing who can reach what.

Applies to: PostgreSQL 15 to 19 (current to 19.0)

## Contents

- [Role model](#role-model)
- [Role membership options](#role-membership-options)
- [Default privileges](#default-privileges)
- [ALTER DEFAULT PRIVILEGES](#alter-default-privileges)
- [Schemas and the public schema](#schemas-and-the-public-schema)
- [Predefined roles](#predefined-roles)
- [REVOKE patterns](#revoke-patterns)
- [Column privileges](#column-privileges)
- [Row level security](#row-level-security)
- [security_invoker views](#security_invoker-views)
- [SECURITY DEFINER checklist](#security-definer-checklist)
- [Inspecting privileges](#inspecting-privileges)
- [Sources](#sources)

## Role model

Roles and users are the same object. `CREATE USER` is `CREATE ROLE ... LOGIN`; plain `CREATE ROLE` defaults to `NOLOGIN`.

| Role | Attributes | Purpose |
|---|---|---|
| `contoso_owner` | `NOLOGIN` | owns schemas, tables and routines; nobody connects as it, so its rights cannot be abused through a session |
| `contoso_app` | `LOGIN`, `CONNECTION LIMIT n` | the application; `EXECUTE` on API routines only |
| group roles (`contoso_readonly`) | `NOLOGIN` | bundles of grants; members get them through membership |

```sql
CREATE ROLE contoso_owner NOLOGIN;
CREATE ROLE contoso_app LOGIN CONNECTION LIMIT 50;   -- set the password with \password, not in SQL text
CREATE SCHEMA IF NOT EXISTS sales AUTHORIZATION contoso_owner;

REVOKE ALL ON DATABASE contoso FROM PUBLIC;
GRANT CONNECT ON DATABASE contoso TO contoso_app;
GRANT USAGE ON SCHEMA sales TO contoso_app;
```

- Defaults of `CREATE ROLE`: `NOSUPERUSER NOCREATEDB NOCREATEROLE INHERIT NOLOGIN NOREPLICATION NOBYPASSRLS`,
  `CONNECTION LIMIT -1`. The limit is never enforced for superusers and counts only normal connections.
- `LOGIN`, `SUPERUSER`, `CREATEDB`, `CREATEROLE` are never inherited through membership; a session must `SET ROLE` to use them.
- No password means password authentication always fails for that role. `VALID UNTIL` limits the password, not the role,
  and is not enforced for non-password authentication.
- An application role never gets `SUPERUSER`, `CREATEROLE`, `CREATEDB`, `BYPASSRLS` or `REPLICATION`, and never owns objects.
- `CREATEROLE` (restructured in 16): such a role can manage only roles it has `ADMIN` on, cannot create `SUPERUSER` or
  `REPLICATION` roles and cannot grant or revoke `BYPASSRLS`. Role changes, including adding members, need `ADMIN OPTION`.
  A non-superuser creating a role is recorded as `WITH ADMIN TRUE, SET FALSE, INHERIT FALSE`; `createrole_self_grant`
  (since 16) changes that.
- Before `DROP ROLE`, run `REASSIGN OWNED BY` and `DROP OWNED BY` (the latter also removes default-privilege entries).

## Role membership options

```sql
GRANT contoso_readonly TO contoso_app WITH INHERIT TRUE, SET FALSE;   -- since 16
GRANT contoso_readonly TO contoso_ops WITH ADMIN TRUE, INHERIT FALSE, SET TRUE;
```

| Option (since 16) | Meaning | Default |
|---|---|---|
| `INHERIT` | the member automatically uses the granted role's privileges | the member's `INHERIT`/`NOINHERIT` attribute |
| `SET` | the member may `SET ROLE` to the granted role | `TRUE` |
| `ADMIN` | the member may grant and revoke this membership to others | `FALSE` |

- Before 16 only `WITH ADMIN OPTION` and role-level `INHERIT` existed; membership could not control `SET ROLE` per grant.
- `OPTION` is a synonym for `TRUE`. Omitted options keep their current value when an existing membership is altered.
- `INHERIT FALSE, SET TRUE` gives a break-glass role: privileges apply only after an explicit `SET ROLE`.
- Membership cannot be granted to `PUBLIC`. `GRANTED BY` records the grantor; the grantor needs `ADMIN OPTION`.
- `SET ROLE` changes `current_user`, not `session_user`; it cannot run inside a `SECURITY DEFINER` function, and it does not
  apply the role's `ALTER ROLE ... SET` settings (those apply at login only). `SET LOCAL ROLE` lasts to transaction end.
- `GRANT`/`REVOKE` on objects accept `GRANTED BY` to name the effective role (since 19).

## Default privileges

What `PUBLIC` receives without any `GRANT`:

| Object | Default for `PUBLIC` |
|---|---|
| Databases | `CONNECT`, `TEMPORARY` |
| Functions and procedures | `EXECUTE` |
| Languages, types (including domains) | `USAGE` |
| Tables, columns, sequences, schemas, tablespaces, large objects, foreign servers, parameters | nothing |

- The owner always has all rights on its objects. Table `ALL` is `arwdDxtm` (select, insert, update, delete, truncate,
  references, trigger, maintain); schema `ALL` is `UC` (usage, create).
- Table privilege `MAINTAIN` (since 17): `VACUUM`, `ANALYZE`, `CLUSTER`, `REPACK` (since 19), `REFRESH MATERIALIZED VIEW`,
  `REINDEX`, `LOCK TABLE`. `TRUNCATE` is its own privilege, and `REFERENCES` and `TRUNCATE` are not subject to RLS.
- Granting on a table does not extend to its sequences (including `SERIAL` sequences); grant `USAGE` on them.
- Without schema `USAGE`, object names are still visible in the catalogs but cannot be used: every schema the app
  touches needs `GRANT USAGE ON SCHEMA`.

## ALTER DEFAULT PRIVILEGES

```sql
ALTER DEFAULT PRIVILEGES FOR ROLE contoso_owner REVOKE EXECUTE ON ROUTINES FROM PUBLIC;
ALTER DEFAULT PRIVILEGES FOR ROLE contoso_owner IN SCHEMA sales GRANT EXECUTE ON ROUTINES TO contoso_app;
ALTER DEFAULT PRIVILEGES FOR ROLE contoso_owner IN SCHEMA audit GRANT SELECT ON TABLES TO contoso_readonly;
```

- Applies only to objects created later, and only by the named role (`FOR ROLE`, default: the current role). Defaults are
  not inherited from roles the creator belongs to.
- `IN SCHEMA` adds to the global defaults and cannot revoke them: "you cannot revoke privileges per-schema if they are
  granted globally". To remove the global `PUBLIC` `EXECUTE`, use the form without `IN SCHEMA`.
- `IN SCHEMA` is not allowed for `ON SCHEMAS` and `ON LARGE OBJECTS`.
- `ON ROUTINES` is preferred over `ON FUNCTIONS` (it also covers procedures; defaults cannot be set for functions and
  procedures separately). `ON TYPES` covers domains too.
- Large objects can have default privileges (since 18).
- Inspect with `\ddp`. Explicit `REVOKE ... FROM PUBLIC` in each creating script stays the safer habit; defaults are a
  net for objects created outside the script.

## Schemas and the public schema

- Since 15, `PUBLIC` no longer has `CREATE` on `public`, and `public` is owned by `pg_database_owner` (the implicit member
  is the current database owner). `USAGE` is still granted to everyone. Databases upgraded from 14 or earlier keep the old
  state: run `REVOKE CREATE ON SCHEMA public FROM PUBLIC;`.
- Adding a schema to `search_path` trusts everyone who has `CREATE` on it. The docs call granting `CREATE` on `public`
  while keeping the default path "never a secure pattern".
- Application pattern: own schemas (`sales`, `audit`) owned by `contoso_owner`, qualified names everywhere, and
  `ALTER ROLE contoso_app SET search_path = sales` if unqualified names are unavoidable.
- `pg_temp` is searched first for relations and types unless listed; it is never searched for functions or operators.

## Predefined roles

| Role | Grants |
|---|---|
| `pg_read_all_data` | `SELECT` on all tables, views, sequences plus schema `USAGE`; does not bypass RLS; large objects too (since 19) |
| `pg_write_all_data` | `INSERT`, `UPDATE`, `DELETE` on all tables; does not bypass RLS; large objects too (since 19) |
| `pg_maintain` (since 17) | `VACUUM`, `ANALYZE`, `CLUSTER`, `REPACK` (since 19), `REFRESH MATERIALIZED VIEW`, `REINDEX`, `LOCK TABLE` on all relations |
| `pg_monitor` | member of `pg_read_all_settings`, `pg_read_all_stats`, `pg_stat_scan_tables` |
| `pg_signal_backend` | cancel queries and terminate sessions, except those of superusers |
| `pg_signal_autovacuum_worker` (since 18) | signal autovacuum workers |
| `pg_create_subscription` (since 16) | `CREATE SUBSCRIPTION` for users with `CREATE` on the database |
| `pg_use_reserved_connections` (since 16) | use slots reserved by `reserved_connections` |
| `pg_checkpoint` | run `CHECKPOINT` |
| `pg_read_server_files`, `pg_write_server_files`, `pg_execute_server_program` | server-side file and program access; "could be used to gain superuser-level access" |
| `pg_database_owner` | implicit single member: the database owner; cannot be granted or be a member |

Use `pg_monitor` for observability agents and `pg_maintain` for maintenance jobs instead of a superuser; never grant the
file/program roles to an application.

## REVOKE patterns

```sql
REVOKE ALL ON DATABASE contoso FROM PUBLIC;
REVOKE CREATE ON SCHEMA public FROM PUBLIC;                          -- databases upgraded from 14 or earlier
REVOKE ALL ON FUNCTION sales.fn_list_orders(TEXT, TEXT, INTEGER) FROM PUBLIC;
ALTER DEFAULT PRIVILEGES FOR ROLE contoso_owner REVOKE USAGE ON TYPES FROM PUBLIC;   -- optional hardening
REVOKE GRANT OPTION FOR SELECT ON sales.orders FROM contoso_ops CASCADE;
```

- `REVOKE ... FROM PUBLIC` removes only the `PUBLIC` entry; privileges granted to a named role stay.
- Revoking at table level after granting columns (or the reverse) does not behave symmetrically; see
  [Column privileges](#column-privileges).
- A `REVOKE ALL ON FUNCTION ... FROM PUBLIC` in the same transaction as the `CREATE FUNCTION` closes the window in which
  anyone could execute it.

## Column privileges

```sql
GRANT SELECT (id, status), UPDATE (status) ON sales.orders TO contoso_support;
```

- Allowed per column: `SELECT`, `INSERT`, `UPDATE`, `REFERENCES`.
- A column privilege is satisfied by the column grant or the table grant. Granting at table level then revoking one column
  "will not do what one might wish": revoke the table privilege, then grant the wanted columns.
- `SELECT *` fails for a role that lacks one column; list columns explicitly. A view or a routine is usually simpler.

## Row level security

The examples assume a tenant-scoped table `sales.documents` with a `tenant_id UUID NOT NULL` column.

```sql
ALTER TABLE sales.documents ENABLE ROW LEVEL SECURITY;
ALTER TABLE sales.documents FORCE ROW LEVEL SECURITY;

CREATE POLICY pol_orders_tenant ON sales.documents
	AS PERMISSIVE FOR ALL TO contoso_owner, contoso_app
	USING (tenant_id = NULLIF(current_setting('app.tenant_id', true), '')::UUID)
	WITH CHECK (tenant_id = NULLIF(current_setting('app.tenant_id', true), '')::UUID);
```

| Rule | Detail |
|---|---|
| Default deny | RLS enabled and no applicable policy: no rows visible or modifiable |
| Who bypasses | superusers and `BYPASSRLS` roles always; the table owner unless `FORCE ROW LEVEL SECURITY` |
| Definer routines | a `SECURITY DEFINER` routine runs as its owner (`contoso_owner`): without `FORCE` it skips policies; with `FORCE` the policy must list `contoso_owner` in `TO`, or default-deny returns no rows. A policy `TO contoso_app` alone is never exercised through a definer routine |
| Combining | permissive policies are ORed, restrictive ones ANDed with the result; restrictive alone grants nothing |
| `FOR SELECT` | `USING` only; filters silently |
| `FOR INSERT` | `WITH CHECK` only; violation raises an error |
| `FOR UPDATE` | `USING` picks rows, `WITH CHECK` validates the new row; with only `USING` it serves both; the role also needs `SELECT` policies when `UPDATE` reads columns |
| `FOR DELETE` | `USING` only |
| `INSERT ... ON CONFLICT` | `WITH CHECK` on the proposed row is always checked; an existing row that fails `USING` on the `DO UPDATE` path raises an error |
| `MERGE` | uses the `SELECT`, `INSERT`, `UPDATE`, `DELETE` policies per action; needs `SELECT` on source and target |
| Constraint checks | unique, primary key and foreign key checks bypass RLS and can leak existence through error messages |
| `row_security = off` | raises an error instead of filtering when a policy would apply; `pg_dump` sets it so backups never silently drop rows |

- `current_setting('app.tenant_id')` without `missing_ok` raises an error when unset. With `missing_ok` true it returns
  `NULL` only if the setting was never set in the session; after `set_config('app.tenant_id', ..., true)` has run in an
  earlier transaction, the value reads as an empty string, hence `NULLIF(..., '')` before the cast. Either way the policy
  then yields no rows (fail closed).
- Set the context per transaction: `SELECT set_config('app.tenant_id', $1, true);` (`is_local = true`). A pooled connection
  must never carry a tenant between transactions; see [pgbouncer.md](../libs/pgbouncer/pgbouncer.md).
- Policy expressions are evaluated per row before the user's own conditions; index the columns they test. A policy that
  reads other rows can race under `READ COMMITTED`; the docs suggest `FOR SHARE` or a security-definer helper function.
- `pg_dump`/`pg_dumpall`/`pg_restore --no-policies` skip policy processing (since 18).
- Only the table owner can create, alter or drop policies. Expressions cannot contain aggregates or window functions.

## security_invoker views

By default a view reads its base tables with the view owner's privileges and the owner's RLS. `security_invoker = true`
(since 15) checks the base relations as the calling user, so the caller's RLS policies apply.

```sql
CREATE VIEW sales.v_pending_orders WITH (security_invoker = true) AS
SELECT o.id, o.customer_id, o.status FROM sales.orders o WHERE o.status = 'pending';
```

- The caller needs privileges on both the view and the base relations. `CURRENT_USER` in a view already returns the
  invoker; a plain view is not a `SECURITY DEFINER` function.
- Use `security_barrier = true` when the view is meant as a security boundary: its conditions and `LEAKPROOF` operators run
  before the caller's conditions. Only a superuser can mark a function `LEAKPROOF`.
- Set it with `ALTER VIEW ... SET (security_invoker = true)`; `CREATE OR REPLACE VIEW` keeps owner and grants.

## SECURITY DEFINER checklist

1. `ALTER FUNCTION ... OWNER TO contoso_owner` (a `NOLOGIN` role that owns only what routines need).
2. `SET search_path = <schema>, pg_temp` on the function itself, `pg_temp` last, no schema that untrusted roles can write to.
   A plain `SET` inside the body overrides the clause; `SET LOCAL` is limited to the function.
3. Qualify every object (`sales.orders`, `audit.log_event()`); do not rely on the path.
4. `REVOKE ALL ON FUNCTION ... FROM PUBLIC;` then `GRANT EXECUTE ... TO contoso_app;` in the same transaction as the create.
5. Validate every argument; build dynamic SQL only with `format('%I', ...)`/`%L` or `USING`
   ([owasp.md](owasp.md#dynamic-sql-in-plpgsql)).
6. Authorize inside the routine: it runs with the owner's rights, so check the caller (`session_user`, an `app.user`
   setting or a membership test) against the target row.
7. Do not `COMMIT`/`ROLLBACK` inside a definer procedure; `SET ROLE` is not allowed in one.
8. If the routine creates roles as a non-superuser, set `createrole_self_grant` with the `SET` clause (since 16).
9. Test as the application role (`SET LOCAL ROLE contoso_app`), including the failure for an unprivileged role; see
   [pgtap.md](../testing/pgtap.md).

Routine layout and `RAISE` conventions: [routines.md](../conventions/routines.md).

## Inspecting privileges

| Need | Tool |
|---|---|
| Table, function and schema ACLs | `\dp`, `\df+`, `\dn+`; `aclexplode()` on `relacl` |
| Default privileges | `\ddp` |
| Roles and attributes | `\du`; `pg_roles` |
| Role membership with options (since 16) | `\drg`; `pg_auth_members` columns `inherit_option`, `set_option`, `admin_option` |
| One check | `has_table_privilege()`, `has_function_privilege()`, `has_schema_privilege()`, `pg_has_role()` |
| Policies | `\d+ sales.orders`; `pg_policies` |

```sql
SELECT has_function_privilege('contoso_app', 'sales.fn_list_orders(text, text, integer)', 'EXECUTE') AS can_run;
```

## Sources

- https://www.postgresql.org/docs/current/role-attributes.html
- https://www.postgresql.org/docs/current/role-membership.html
- https://www.postgresql.org/docs/current/predefined-roles.html
- https://www.postgresql.org/docs/current/sql-createrole.html
- https://www.postgresql.org/docs/current/sql-grant.html
- https://www.postgresql.org/docs/current/ddl-priv.html
- https://www.postgresql.org/docs/current/sql-alterdefaultprivileges.html
- https://www.postgresql.org/docs/current/ddl-schemas.html
- https://www.postgresql.org/docs/current/ddl-rowsecurity.html
- https://www.postgresql.org/docs/current/sql-createpolicy.html
- https://www.postgresql.org/docs/current/sql-createview.html
- https://www.postgresql.org/docs/current/sql-createfunction.html
- https://www.postgresql.org/docs/current/sql-set-role.html
- https://www.postgresql.org/docs/current/functions-admin.html
- https://www.postgresql.org/docs/release/15.0/
- https://www.postgresql.org/docs/release/16.0/
- https://www.postgresql.org/docs/release/17.0/
- https://www.postgresql.org/docs/release/18.0/
- https://www.postgresql.org/docs/release/19.0/

Verified against PostgreSQL 19.0 on 2026-12-06.
