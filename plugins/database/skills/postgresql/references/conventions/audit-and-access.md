# Audit and access tracking

The house audit model: who-and-when columns on every row, the trigger that maintains them, the actor chain behind
them, row-access auditing in query functions, append-only tables and the hot-path exemption. Open it when adding a
table, a query function or anything that reads application data.

Applies to: PostgreSQL 15 to 19 (current to 19.0)

## Contents

- [Audit columns](#audit-columns)
- [The actor chain and app.user](#the-actor-chain-and-appuser)
- [The audit-column trigger](#the-audit-column-trigger)
- [Append-only tables](#append-only-tables)
- [Row-access auditing](#row-access-auditing)
- [Hot-path tables](#hot-path-tables)
- [Cross-schema references](#cross-schema-references)
- [Sources](#sources)

## Audit columns

| Column | Definition | Mutable tables | Append-only tables |
|---|---|---|---|
| `created_at` | `TIMESTAMPTZ NOT NULL DEFAULT now()` | yes | yes |
| `created_by` | `TEXT NOT NULL DEFAULT audit.get_actor()` | yes | yes |
| `updated_at` | `TIMESTAMPTZ NOT NULL DEFAULT now()` | yes | no |
| `updated_by` | `TEXT NOT NULL DEFAULT audit.get_actor()` | yes | no |

- `now()` (= `CURRENT_TIMESTAMP`) is the transaction start time, so every row written in one transaction gets the same
  stamp. Use `clock_timestamp()` only when wall-clock time inside a long transaction matters.
- Soft deletes use `is_active BOOLEAN NOT NULL DEFAULT TRUE`, with partial indexes `WHERE is_active`
  ([indexes.md](../schema/indexes.md)).

## The actor chain and app.user

```sql
CREATE OR REPLACE FUNCTION audit.get_actor()
RETURNS TEXT
LANGUAGE sql
STABLE
RETURN COALESCE(
	NULLIF(current_setting('app.user', true), ''),
	NULLIF(current_setting('application_name', true), ''),
	session_user::TEXT
);
```

1. `app.user`: the end user, set by the application per transaction.
2. `application_name`: the client application, set in the connection string.
3. `session_user`: the database login. It cannot be spoofed, and it does not change inside SECURITY DEFINER routines
   (`current_user` does).

Setting `app.user`:

- `SET app.user = '...'` is a **syntax error**: `user` is a reserved word, so the dotted name must be quoted
  (`SET "app.user" = '...'`). The same applies to `ALTER ROLE ... SET`. Applications use
  `SELECT set_config('app.user', $1, true);`, which takes the name as a string.
- `is_local = true` scopes the value to the current transaction, which is what transaction-mode connection pools need: a
  session-level `SET` leaks to the next client of the pooled connection ([pgbouncer.md](../libs/pgbouncer/pgbouncer.md)).
- `current_setting('app.user', true)` returns NULL (or `''` once a transaction has set and ended it) instead of raising
  when the setting was never defined; always pass `missing_ok = true` and wrap it in `NULLIF(..., '')`.
- Any client can set `app.user` and `application_name`; they are labels for the audit trail, not authentication.
  Authorization comes from roles and grants ([roles-privileges.md](../security/roles-privileges.md)).

## The audit-column trigger

```sql
CREATE OR REPLACE TRIGGER tr_orders_audit_columns
	BEFORE UPDATE ON sales.orders
	FOR EACH ROW
	WHEN (OLD.* IS DISTINCT FROM NEW.*)
	EXECUTE FUNCTION audit.set_audit_columns();
```

- One shared trigger function, `audit.set_audit_columns()`, sets `updated_at` and `updated_by` unless the statement set
  them itself. It stays SECURITY INVOKER: it only touches the row being updated.
- `WHEN (OLD.* IS DISTINCT FROM NEW.*)` skips no-op updates, so an `UPDATE` that changes nothing does not move
  `updated_at`.
- Every mutable table has this trigger. `assets/templates/audit-foundation.pgsql.template` creates the function.

## Append-only tables

A table that is only ever inserted into (logs, events, history) has `created_at`/`created_by` only, no update trigger,
and says so: `-- Append-only: no updated_* columns, no update trigger` in its header and `Append-only` in
`COMMENT ON TABLE`. Enforce it with privileges (grant no `UPDATE`/`DELETE`), not only with convention. For high-volume
append-only data, consider partitioning by time ([partitioning.md](../schema/partitioning.md)).

## Row-access auditing

Every query function that returns application rows records which rows it returned, before it returns them:

```sql
SELECT array_agg(jsonb_build_object('id', o.id))
INTO v_primary_keys
FROM sales.orders AS o
WHERE o.id = p_id AND (p_include_inactive OR o.is_active);

IF v_primary_keys IS NULL THEN
	RETURN;                                   -- nothing found: nothing to audit
END IF;

CALL audit.sp_record_row_access('sales', 'orders', v_primary_keys);

RETURN QUERY SELECT ...;                      -- same predicate as the key query
```

- `audit.sp_record_row_access(text, text, jsonb[])` upserts one row per `(table_schema, table_name, primary_key)` with
  first and last access. It is internal: owned by the owner role, `REVOKE ALL ... FROM PUBLIC`, no grant to the app.
- Composite keys go into the JSON object: `jsonb_build_object('order_id', l.order_id, 'line_no', l.line_no)`.
- The upsert de-duplicates its input (`SELECT DISTINCT`): `ON CONFLICT DO UPDATE` cannot touch the same row twice in one
  statement and fails with "command cannot affect row a second time".
- For keyset pages, collect the page's ids first, audit them, then return the rows by `id = ANY (v_ids)`, so the audit
  matches exactly the rows returned (see `assets/templates/query-function.pgsql.template`).
- Exception: aggregates (`fn_count_*`, trends) return no row a caller can see; auditing every counted row would write one
  audit row per counted row on each dashboard refresh. State the exception in the function's header.
- A function that calls `CALL` writes, so it is `VOLATILE` (the default); never mark it `STABLE`.

## Hot-path tables

A table written by a runtime dispatch loop (not by user or API actions), at a write rate an order of magnitude above
ordinary tables, may skip the audit trigger and row-access auditing on its dispatch path only, and only when all hold:

- every human- or API-readable field on it is also reachable through an audited `fn_*` query function;
- the exemption is declared in the table's header and in `COMMENT ON TABLE`;
- the script's file header lists the exempt tables.

It keeps every audit column and sets `updated_at`/`updated_by` explicitly in each `sp_*` that writes it. Claim routines
on such tables follow [routines.md](routines.md#claim-functions).

## Cross-schema references

Do not declare foreign keys across schema boundaries: they couple the schemas' lifecycles and block schema-level
rebuilds. Store the UUID, document it, and reject the nil UUID:

```sql
	customer_id		UUID	NOT NULL,	-- Logical reference to sales.customers.id (no FK: cross-schema)

	CONSTRAINT chk_invoices_customer_id CHECK (customer_id <> '00000000-0000-0000-0000-000000000000'::UUID)
```

Within one schema, use real foreign keys with an index on the referencing columns
([constraints-keys.md](../schema/constraints-keys.md)).

## Sources

- https://www.postgresql.org/docs/current/functions-admin.html
- https://www.postgresql.org/docs/current/functions-info.html
- https://www.postgresql.org/docs/current/runtime-config-custom.html
- https://www.postgresql.org/docs/current/sql-set.html
- https://www.postgresql.org/docs/current/sql-keywords-appendix.html
- https://www.postgresql.org/docs/current/sql-createtrigger.html
- https://www.postgresql.org/docs/current/functions-datetime.html
- https://www.postgresql.org/docs/current/sql-insert.html

Verified against PostgreSQL 19.0 on 2026-12-06.
