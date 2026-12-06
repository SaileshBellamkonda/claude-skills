# Routines

How the house writes functions and procedures: read API as `fn_*` functions, write API as `sp_*` procedures, claims as
`fn_claim_*`, all SECURITY DEFINER with a pinned search path, owned by a NOLOGIN role and revoked from PUBLIC; plus
results, errors, transaction rules and volatility. Open it when writing, reviewing or calling a routine.

Applies to: PostgreSQL 15 to 19 (current to 19.0)

## Contents

- [Which kind of routine](#which-kind-of-routine)
- [SECURITY DEFINER checklist](#security-definer-checklist)
- [Query functions](#query-functions)
- [Write procedures](#write-procedures)
- [Claim functions](#claim-functions)
- [Errors and SQLSTATEs](#errors-and-sqlstates)
- [Transaction control](#transaction-control)
- [Volatility, PARALLEL and SQL bodies](#volatility-parallel-and-sql-bodies)
- [Sources](#sources)

## Which kind of routine

| Need | Write | Called with |
|---|---|---|
| Read rows | `fn_<verb>_<noun>` function, `RETURNS TABLE (...)` | `SELECT * FROM sales.fn_get_order($1)` |
| Insert, update, delete | `sp_<verb>_<noun>` procedure, results in `INOUT` parameters | `CALL sales.sp_create_order($1, $2, $3, NULL, NULL)` |
| Atomically take one work item | `fn_claim_<noun>` function with `FOR UPDATE SKIP LOCKED` | `SELECT * FROM jobs.fn_claim_job($1, $2)` |
| Pure computation, no table access | `LANGUAGE sql` with a `RETURN`/`BEGIN ATOMIC` body, `IMMUTABLE` or `STABLE` | inline in queries |
| Maintain columns on write | trigger function `RETURNS TRIGGER`, SECURITY INVOKER | `CREATE OR REPLACE TRIGGER ... EXECUTE FUNCTION` |
| Commit in batches (backfills, purges) | procedure with no `SET` clause, not SECURITY DEFINER, no `EXCEPTION` block around `COMMIT` | top-level `CALL`, autocommit |

A procedure cannot return a result set; it returns values through `INOUT` (and since 14 `OUT`) parameters. Drivers pass
`NULL` (or a typed placeholder) for each output position.

## SECURITY DEFINER checklist

API routines run with the owner's privileges, so the application role needs `EXECUTE` and nothing on the tables. Each
one gets all of:

- [ ] `SECURITY DEFINER` and `SET search_path = <own_schema>, pg_temp` (`pg_temp` last, so a caller's temporary objects
  cannot shadow yours; `pg_catalog` is always searched first, so built-ins still resolve).
- [ ] Every object outside the own schema schema-qualified in the body: `audit.sp_record_row_access(...)`,
  `public.uuid_generate_v4()`.
- [ ] `ALTER FUNCTION ... OWNER TO contoso_owner` (NOLOGIN, never a superuser).
- [ ] `REVOKE ALL ON FUNCTION ... FROM PUBLIC` (functions are executable by `PUBLIC` by default) and
  `GRANT EXECUTE ON FUNCTION ... TO contoso_app`, in the same script.
- [ ] `GRANT USAGE ON SCHEMA <schema> TO contoso_app` exists once per schema.
- [ ] No dynamic SQL built by concatenating input; use `format('%I', ...)`, `%L` or `EXECUTE ... USING`
  ([owasp.md](../security/owasp.md)).
- [ ] The owner owns the tables too, so row-level security does not apply inside the routine unless the table has
  `FORCE ROW LEVEL SECURITY` ([roles-privileges.md](../security/roles-privileges.md)).

Internal helpers called only by other routines (`audit.sp_record_row_access`) are revoked from `PUBLIC` and granted to
nobody.

## Query functions

```sql
CREATE OR REPLACE FUNCTION sales.fn_get_order(
	p_id				UUID,
	p_include_inactive	BOOLEAN DEFAULT FALSE
)
RETURNS TABLE (id UUID, customer_id UUID, status TEXT, total NUMERIC)
LANGUAGE plpgsql
SECURITY DEFINER
SET search_path = sales, pg_temp
AS $BODY$
...
$BODY$;
```

- `RETURNS TABLE` columns are PL/pgSQL variables. An unqualified `id` in the body is ambiguous with a table column and
  raises "column reference is ambiguous": qualify every column with its alias (`o.id`).
- `RETURN QUERY` column types must match the declared types ("structure of query does not match function result
  type"): a `varchar` or `varchar(n)` column returned as `TEXT` needs `::TEXT`. A type modifier alone does not matter
  (`NUMERIC(12,2)` returns fine as `NUMERIC`).
- Follow the row-access pattern ([audit-and-access.md](audit-and-access.md#row-access-auditing)): aggregate keys, return
  early when empty, audit, then `RETURN QUERY`.
- Keyset pagination (`p_after_id`, `p_limit` with a bound check) instead of `OFFSET`
  ([queries.md](../sql/queries.md)).
- Sensitive columns only on request: `CASE WHEN p_include_data THEN t.secret_data END AS secret_data`.

## Write procedures

```sql
CREATE OR REPLACE PROCEDURE sales.sp_update_order_status(
	p_id				UUID,
	p_status			TEXT,
	INOUT p_updated_at	TIMESTAMPTZ DEFAULT NULL
)
LANGUAGE plpgsql
SECURITY DEFINER
SET search_path = sales, pg_temp
AS $BODY$
BEGIN
	UPDATE sales.orders AS o
	SET status = p_status                     -- target columns are never qualified
	WHERE o.id = p_id AND o.is_active
	RETURNING o.updated_at INTO p_updated_at; -- RETURNING needs INTO in PL/pgSQL

	IF NOT FOUND THEN
		RAISE EXCEPTION 'No active order with the given id.'
			USING ERRCODE = 'no_data_found', DETAIL = format('order_id = %s', p_id);
	END IF;
END;
$BODY$;
```

- Write, then test `FOUND`: one statement, no race. "Check with `IF EXISTS`, then write" lets another transaction slip in
  between.
- Partial update: `SET name = COALESCE(p_name, c.name)`; `NULL` means "keep".
- Upsert with `INSERT ... ON CONFLICT (key) DO UPDATE SET col = EXCLUDED.col RETURNING ... INTO`, never `IF EXISTS`
  then `UPDATE` else `INSERT` ([dml-upsert-copy.md](../sql/dml-upsert-copy.md)).
- Batch input as arrays: `UNNEST(p_ids, p_values) AS u(id, value)`; de-duplicate before `ON CONFLICT DO UPDATE`.
- Lock the parent row you depend on with `FOR KEY SHARE` (or `FOR NO KEY UPDATE` when you change it), and take
  multi-row locks in one key order ([concurrency-locking.md](../sql/concurrency-locking.md)).
- `RETURNING` exposes only what callers need: `id`, status and timestamps, never secrets.

## Claim functions

The one exception to "reads are functions, writes are procedures": a claim must lock a candidate and mark it owned in one
call and return it, which a procedure cannot do while returning rows.

```sql
SELECT j.id INTO v_id
FROM jobs.queue AS j
WHERE j.visible_at <= now()
ORDER BY j.visible_at
FOR UPDATE SKIP LOCKED
LIMIT 1;

IF v_id IS NULL THEN
	RETURN;
END IF;

UPDATE jobs.queue AS q
SET locked_by = p_worker, locked_until = now() + p_lease, dequeue_count = q.dequeue_count + 1
WHERE q.id = v_id
RETURNING q.id, q.locked_until INTO id, locked_until;
RETURN NEXT;
```

- A claim writes lease columns only (`locked_by`, `locked_until`, `lock_token`, `dequeue_count`), never business data.
- `SKIP LOCKED` lets concurrent workers pass each other without blocking or double-claiming.
- `pg_notify(channel, payload)` after the lease write is delivered only if the transaction commits.

## Errors and SQLSTATEs

Every `RAISE EXCEPTION` carries an `ERRCODE` and, where useful, `DETAIL`/`HINT`, so callers branch on the code, not the
text. A bare `RAISE EXCEPTION 'text'` is `P0001` (`raise_exception`) and tells the caller nothing.

| Situation | Condition name | SQLSTATE |
|---|---|---|
| Row not found or not active | `no_data_found` | `P0002` |
| More than one row where one was expected | `too_many_rows` | `P0003` |
| Bad argument | `invalid_parameter_value` | `22023` |
| Duplicate business key | `unique_violation` | `23505` |
| Rule violated | `check_violation` | `23514` |
| Missing parent | `foreign_key_violation` | `23503` |
| Caller not allowed | `insufficient_privilege` | `42501` |
| Lost a race, retry | `serialization_failure` | `40001` |
| Prerequisite object missing (setup scripts) | `undefined_object`, `undefined_table`, `undefined_function` | `42704`, `42P01`, `42883` |
| Server too old | `feature_not_supported` | `0A000` |

- Custom codes: five characters, digits and upper-case letters. Pick one project class whose first character is `5`-`9`
  or `I`-`Z` (the SQL standard reserves `0`-`4` and `A`-`H`), avoid PostgreSQL's own classes (`53`, `54`, `55`, `57`, `58`,
  `72`, `F0`, `HV`, `P0`, `XX`), and do not end a code in `000`. Document the codes in the script header.
- Re-raise with a bare `RAISE;` inside a handler. Read details with `GET STACKED DIAGNOSTICS v_state = RETURNED_SQLSTATE`.
- An `EXCEPTION` block makes a subtransaction on every entry: noticeably slower in loops. Use it only to handle a
  specific condition.

## Transaction control

A single `CALL` or function call is already atomic: if it raises, everything it did is rolled back. Do not add
`COMMIT`/`ROLLBACK` to make it atomic.

`COMMIT` and `ROLLBACK` inside a routine are allowed only in a procedure (or `DO` block) that is:

- called by a top-level `CALL` (or nested `CALL`/`DO` with nothing in between), not from a function or a `SELECT`;
- not run inside an explicit transaction block (`BEGIN ... CALL ...` forbids it);
- free of a `SET` clause and not SECURITY DEFINER;
- not inside a block with an `EXCEPTION` clause (that block is a subtransaction: "cannot commit while a subtransaction
  is active").

So API procedures (definer, pinned `search_path`) never commit. Batch procedures that commit run as a separate,
invoker-rights maintenance routine called by an operator or a scheduler. Functions can never end a transaction.

## Volatility, PARALLEL and SQL bodies

- Label each function with its strictest correct volatility: `IMMUTABLE` (same inputs, same result, no table access),
  `STABLE` (reads, but no writes, within a statement), `VOLATILE` (default; anything that writes, calls a procedure, or
  uses `clock_timestamp()`/`random()`). A wrong `IMMUTABLE` lets the planner fold the call into a constant.
- `PARALLEL UNSAFE` is the default and right for anything that writes; mark pure helpers `PARALLEL SAFE`.
- For simple `LANGUAGE sql` helpers prefer the SQL-standard body (`RETURN expr` or `BEGIN ATOMIC ... END`, since 14): it
  is parsed at creation and tracks dependencies, so a dropped column or table is caught. It cannot use polymorphic
  argument types.
- Name routine bodies with `$BODY$`; never quote the language name.

## Sources

- https://www.postgresql.org/docs/current/sql-createfunction.html
- https://www.postgresql.org/docs/current/sql-createprocedure.html
- https://www.postgresql.org/docs/current/sql-call.html
- https://www.postgresql.org/docs/current/plpgsql-transactions.html
- https://www.postgresql.org/docs/current/plpgsql-errors-and-messages.html
- https://www.postgresql.org/docs/current/plpgsql-statements.html
- https://www.postgresql.org/docs/current/plpgsql-control-structures.html
- https://www.postgresql.org/docs/current/plpgsql-implementation.html
- https://www.postgresql.org/docs/current/errcodes-appendix.html
- https://www.postgresql.org/docs/current/xfunc-volatility.html
- https://www.postgresql.org/docs/current/sql-update.html
- https://www.postgresql.org/docs/current/sql-select.html

Verified against PostgreSQL 19.0 on 2026-12-06.
