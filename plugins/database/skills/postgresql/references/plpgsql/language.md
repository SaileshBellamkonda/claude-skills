# PL/pgSQL and SQL routines

PL/pgSQL syntax and traps, dynamic SQL, errors and SQLSTATE, cursors, transaction control, SQL-standard function bodies
and volatility labels. Open it when writing or reviewing any function, procedure or DO block.

Applies to: PostgreSQL 15 to 19 (current to 19.0)

## Contents

- [Block structure and variables](#block-structure-and-variables)
- [Querying into variables](#querying-into-variables)
- [Returning rows](#returning-rows)
- [Name conflicts with columns](#name-conflicts-with-columns)
- [Errors: RAISE, SQLSTATE and handlers](#errors-raise-sqlstate-and-handlers)
- [Dynamic SQL](#dynamic-sql)
- [Cursors](#cursors)
- [Transaction control](#transaction-control)
- [LANGUAGE sql and SQL-standard bodies](#language-sql-and-sql-standard-bodies)
- [Volatility and parallel labels](#volatility-and-parallel-labels)
- [Static checking](#static-checking)
- [Sources](#sources)

## Block structure and variables

```
[ <<label>> ]
[ DECLARE declarations ]
BEGIN
	statements
END [ label ];
```

- No semicolon right after `BEGIN` (a syntax error). A nested block needs `END;`; the function's final `END` may omit it.
- Prefix variables `v_` and parameters `p_` so they never collide with column names. A subblock variable masks an
  outer one; qualify with the block label, or with the function name for parameters (the hidden outer block carries
  the function's name).
- `v_status sales.orders.status%TYPE;` copies a column or variable type; `v_row sales.orders%ROWTYPE;` (or just
  `sales.orders`) holds a whole row. Array forms `%TYPE[]` work; since 17 `%TYPE` and `%ROWTYPE` can represent arrays
  of non-array types and `%TYPE` can reference a composite column.
- `LANGUAGE plpgsql` is never quoted (`LANGUAGE 'plpgsql'` is accepted only for backward compatibility).
- Use `$BODY$` for routine bodies and `$$` for `DO` blocks so quotes inside need no escaping.

## Querying into variables

| Statement | Behaviour |
|---|---|
| `SELECT ... INTO v_x FROM ...` | First row, or NULLs when no row (and rows past the first are silently discarded; "first" is undefined without `ORDER BY`) |
| `SELECT ... INTO STRICT v_x FROM ...` | Exactly one row or an error: `NO_DATA_FOUND` (`P0002`) or `TOO_MANY_ROWS` (`P0003`). Use for lookups that must exist |
| `INSERT/UPDATE/DELETE/MERGE ... RETURNING cols INTO v_x` | Errors on more than one returned row even without `STRICT` |
| `INSERT/UPDATE/DELETE ... RETURNING` with no `INTO` | Fails: "query has no destination for result data". Add `INTO`, or use `RETURN QUERY` or a `FOR ... IN ... LOOP` |
| `PERFORM query;` | Runs a query and discards rows (the only way to call a `SELECT` for effect, such as `PERFORM pg_notify(...)`) |

`FOUND` and diagnostics:

- `FOUND` is set by `SELECT INTO` (row assigned), `PERFORM`, `UPDATE`/`INSERT`/`DELETE`/`MERGE` (at least one row
  affected), `FETCH`, `MOVE`, `FOR`/`FOREACH` (set when the loop exits) and `RETURN QUERY`. `EXECUTE` changes `GET
  DIAGNOSTICS` but not `FOUND`.
- `GET [CURRENT] DIAGNOSTICS v_n = ROW_COUNT` (bigint), `PG_CONTEXT` (call stack text), `PG_ROUTINE_OID` (oid of the
  running routine, since 16). Read `ROW_COUNT` right after the statement it counts.
- Insert-or-update is `INSERT ... ON CONFLICT`, never `IF EXISTS ... UPDATE ELSE INSERT` or `UPDATE; IF NOT FOUND THEN
  INSERT` under concurrency (see [dml-upsert-copy.md](../sql/dml-upsert-copy.md)).

## Returning rows

```sql
CREATE OR REPLACE FUNCTION sales.fn_list_orders(p_customer_id UUID)
RETURNS TABLE (id UUID, total NUMERIC)
LANGUAGE plpgsql
STABLE
SECURITY DEFINER
SET search_path = sales, pg_temp
AS $BODY$
BEGIN
	RETURN QUERY
	SELECT o.id, o.total
	FROM sales.orders o
	WHERE o.customer_id = p_customer_id
	ORDER BY o.created_at DESC, o.id DESC;
END;
$BODY$;

ALTER FUNCTION sales.fn_list_orders(UUID) OWNER TO contoso_owner;
REVOKE ALL ON FUNCTION sales.fn_list_orders(UUID) FROM PUBLIC;
GRANT EXECUTE ON FUNCTION sales.fn_list_orders(UUID) TO contoso_app;
```

- `RETURN NEXT expr`, `RETURN QUERY query` and `RETURN QUERY EXECUTE text [USING ...]` append rows and do not exit;
  they can be mixed. A bare `RETURN;` (or reaching `END`) finishes. The whole set is materialized before the caller
  reads it, so very large sets are better returned as a cursor or paged.
- `RETURNS TABLE (...)` is exactly OUT parameters plus `RETURNS SETOF`. Several OUT parameters need `SETOF record`.
- Procedures return values through `INOUT` parameters (`CALL` returns them as one row), never `RETURNS`.

## Name conflicts with columns

`RETURNS TABLE (id UUID)` creates a variable `id` in scope, so an unqualified `id` in the body is ambiguous. By default
PL/pgSQL "will report an error if a name in an SQL statement could refer to either a variable or a table column"
("column reference is ambiguous"). The same can hit `ON CONFLICT (id)` when an OUT parameter is named `id`.

| Fix | How |
|---|---|
| Qualify every column | Table alias on all column references (the house default) |
| Qualify the variable | `fn_list_orders.id` (function name or block label) |
| Rename the OUT column | `o_id` (changes the client-visible column name) |
| Name a constraint | `ON CONFLICT ON CONSTRAINT uq_orders_number` |
| Per-function directive | First line of the body: `#variable_conflict use_column` (or `use_variable`, or `error`) |

`plpgsql.variable_conflict` sets the default for the whole server and is superuser-only; the directive is local to one
function. `use_column` silently prefers the column, so a typo'd variable can read a column: keep qualification as the
primary fix.

## Errors: RAISE, SQLSTATE and handlers

```sql
RAISE EXCEPTION 'order % is already shipped', p_order_id
	USING ERRCODE = 'U0001', DETAIL = 'status is shipped', HINT = 'Create a return instead.';
```

| Form | Notes |
|---|---|
| `RAISE [level] 'format', args [USING ...]` | `%` consumes the next argument, `%%` is a literal percent; the count must match or compilation fails |
| `RAISE [level] condition_name` / `RAISE [level] SQLSTATE '23505'` | Name or five-character code |
| `RAISE [level] USING MESSAGE = ..., ERRCODE = ...` | |
| `RAISE;` | Re-raise inside a handler |

- Levels: `DEBUG`, `LOG`, `INFO`, `NOTICE`, `WARNING`, `EXCEPTION` (the default). `USING` options: `MESSAGE`, `DETAIL`,
  `HINT`, `ERRCODE`, `COLUMN`, `CONSTRAINT`, `DATATYPE`, `TABLE`, `SCHEMA`. `MESSAGE` is invalid with the format form;
  `ERRCODE` is invalid with the condition-name and `SQLSTATE` forms.
- Without `ERRCODE`, `RAISE EXCEPTION` is `P0001` (`raise_exception`).
- Always give business errors an `ERRCODE` so callers branch on it rather than parsing message text.
- Custom codes: any five digits or upper-case letters except `00000`. Do not end in `000` (category codes can only be
  trapped as the whole category). By SQL-standard convention classes beginning `0`-`4` or `A`-`H` belong to the
  standard, and PostgreSQL uses its own classes (`P0` PL/pgSQL, `XX` internal, `53` to `58`, `F0`, `HV`): pick a
  private class such as `U0001`, document the list in one place, and map it in the application.
- Standard codes worth catching by name: `23505` unique_violation, `23503` foreign_key_violation, `23502`
  not_null_violation, `23514` check_violation, `40001` serialization_failure, `40P01` deadlock_detected, `55P03`
  lock_not_available, `57014` query_canceled, `P0002` no_data_found, `P0003` too_many_rows.

Handlers:

```sql
BEGIN
	INSERT INTO sales.orders (id, number) VALUES (v_id, p_number);
EXCEPTION
	WHEN unique_violation THEN
		GET STACKED DIAGNOSTICS v_constraint = CONSTRAINT_NAME;
		RAISE EXCEPTION 'duplicate order number %', p_number USING ERRCODE = 'U0002';
END;
```

- A block with an `EXCEPTION` clause is a subtransaction: "significantly more expensive to enter and exit". Wrap only
  the statement that can fail, and prefer `ON CONFLICT` or an existence check over catching `unique_violation`.
- On catch, database changes inside the block are rolled back, but local variables keep their values.
- `WHEN OTHERS` matches everything except `QUERY_CANCELED` and `ASSERT_FAILURE`; trapping those by name is "often
  unwise". An error raised inside a handler propagates out of that block. Condition names are case-insensitive;
  `WHEN SQLSTATE '22012'` is equivalent to the name.
- `GET STACKED DIAGNOSTICS` (handlers only): `RETURNED_SQLSTATE`, `MESSAGE_TEXT`, `PG_EXCEPTION_DETAIL`,
  `PG_EXCEPTION_HINT`, `PG_EXCEPTION_CONTEXT`, `COLUMN_NAME`, `CONSTRAINT_NAME`, `PG_DATATYPE_NAME`, `TABLE_NAME`,
  `SCHEMA_NAME`. Unset items are empty strings.
- `ASSERT cond, 'msg';` raises `ASSERT_FAILURE` (`P0004`) for program bugs, controlled by `plpgsql.check_asserts`.

## Dynamic SQL

```sql
EXECUTE format('SELECT count(*) FROM %I.%I WHERE created_at >= $1', 'app', p_table)
	INTO v_count
	USING p_since;
```

- Values go through `USING` ($1, $2, in their native types). Identifiers cannot be parameters: insert them with `%I`.
  `%I` is `quote_ident`; `%L` is `quote_nullable` (renders NULL as `NULL`). Plain `%s` does no quoting: never use it for
  untrusted text. Positional form: `%1$I`.
- Allowlist or `to_regclass(p_name)` the identifier before use. `to_regclass` returns NULL for a missing name instead of
  raising, and it folds an unquoted name to lowercase like any identifier.
- `EXECUTE ... INTO` takes the first row (no `STRICT`: use `INTO STRICT`); `SELECT INTO` inside the string is not
  supported. `EXECUTE` does not set `FOUND`.
- `RETURN QUERY EXECUTE` and `FOR rec IN EXECUTE text [USING ...] LOOP` are the set-returning forms.
- A dynamic statement does not see the function's variables by name, only what you pass.
- Dynamic SQL inside `SECURITY DEFINER` runs with the owner's rights: validate everything, set `search_path`, and
  qualify every object (see [owasp.md](../security/owasp.md)).

## Cursors

```sql
DO $$
DECLARE
	curs CURSOR (p_min NUMERIC) FOR SELECT o.id FROM sales.orders o WHERE o.total >= p_min;
	v_rec RECORD;
BEGIN
	FOR v_rec IN curs (p_min := 100) LOOP
		RAISE NOTICE 'order %', v_rec.id;
	END LOOP;
END;
$$;
```

- Declaration: `name [ [NO] SCROLL ] CURSOR [ (args) ] FOR query`. `OPEN`, `FETCH [direction] FROM c INTO ...`, `MOVE`,
  `CLOSE`. Unbound: `refcursor` variable with `OPEN c FOR query` or `OPEN c FOR EXECUTE text USING ...`. `SCROLL`
  is not allowed with `FOR UPDATE`/`FOR SHARE` queries.
- Named arguments accept `:=` and, since 18, `=>`.
- Returning a `refcursor` from a function works only inside the same transaction: portals close at transaction end.
  The caller runs `BEGIN; SELECT fn(...); FETCH ALL IN name; COMMIT;`.
- Since 16, a bound cursor variable receives its portal name at `OPEN` (it used to equal the variable name at
  assignment). To keep the old behaviour, assign the desired name before `OPEN`.
- Prefer set-based SQL; use a cursor to stream large results or when a loop needs `COMMIT` between batches.

## Transaction control

`COMMIT` and `ROLLBACK` (and `COMMIT AND CHAIN`, `ROLLBACK AND CHAIN`) are available only in procedures called with
`CALL` and in `DO` blocks. A new transaction begins automatically.

| Rule | Consequence |
|---|---|
| Only a `CALL`/`DO` at the top level, or nested `CALL`/`DO` with no other command between | `SELECT fn()` that calls a procedure, or a procedure called from a function or trigger, cannot commit |
| Not inside an explicit transaction block | `BEGIN; CALL sp_x(); ...` fails with "invalid transaction termination" (`2D000`) when `sp_x` commits |
| Not with a `SET` clause on the procedure | A procedure with `SET search_path = ...` cannot commit |
| Not in a `SECURITY DEFINER` procedure | Run the batch procedure as `SECURITY INVOKER` and grant `EXECUTE` to the maintenance role |
| Not inside a block with an `EXCEPTION` clause | That block is a subtransaction |
| Cursor loops | The first `COMMIT` turns the loop cursor into a holdable one (fully evaluated) and releases its row locks. Not allowed in loops over non-read-only commands such as `UPDATE ... RETURNING` |

Batched purge, committing per batch:

```sql
CREATE OR REPLACE PROCEDURE app.sp_purge_events(p_before TIMESTAMPTZ, INOUT p_deleted BIGINT DEFAULT 0)
LANGUAGE plpgsql
AS $BODY$
DECLARE
	v_rows BIGINT;
BEGIN
	LOOP
		DELETE FROM app.events e
		WHERE e.id IN (SELECT x.id FROM app.events x WHERE x.created_at < p_before ORDER BY x.id LIMIT 10000);
		GET DIAGNOSTICS v_rows = ROW_COUNT;
		EXIT WHEN v_rows = 0;
		p_deleted := p_deleted + v_rows;
		COMMIT;
	END LOOP;
END;
$BODY$;
```

SQL functions cannot use transaction control at all. A function's work is all-or-nothing with the caller's
transaction; use a procedure when you need to commit part-way.

## LANGUAGE sql and SQL-standard bodies

```sql
CREATE FUNCTION sales.fn_add_tax(p_amount NUMERIC, p_rate NUMERIC)
RETURNS NUMERIC
LANGUAGE sql
IMMUTABLE
RETURN p_amount * (1 + p_rate);

CREATE FUNCTION sales.fn_open_order_count(p_customer_id UUID)
RETURNS BIGINT
LANGUAGE sql
STABLE
BEGIN ATOMIC
	SELECT count(*) FROM sales.orders o WHERE o.customer_id = p_customer_id AND o.status = 'open';
END;
```

- `RETURN expr` and `BEGIN ATOMIC ... END` (since 14) are the SQL-standard body. It works only for `LANGUAGE sql`
  (the default when `sql_body` is given), is parsed at definition time (so it needs the objects to exist and a
  fixed search path at creation) and tracks dependencies between the function and the objects it uses, so `DROP ... CASCADE`
  works correctly.
- It cannot use polymorphic argument types or anything not resolvable at definition time. The string-body form
  (`AS $BODY$ ... $BODY$`) is parsed at execution time and works for every language.
- A string-body SQL function runs statements separated by `;`; the last must be a `SELECT` (or DML with `RETURNING`)
  unless the function returns `void`. Parameters are `p_name` or `$1`.
- Use a SQL function for a single query; PL/pgSQL when you need variables, loops or error handling.

## Volatility and parallel labels

| Label | Meaning | Use for |
|---|---|---|
| `VOLATILE` (default) | May modify the database; re-evaluated for every row; takes a fresh snapshot for each query it runs | anything that writes, `random()`, `nextval()` |
| `STABLE` | No writes; same result for same arguments within one statement; uses the calling query's snapshot; usable in index conditions | lookups, `now()`, anything reading tables or settings |
| `IMMUTABLE` | No writes; same result for same arguments forever; may be pre-evaluated at plan time | pure math or string logic; required for expression-index functions |

- `STABLE` and `IMMUTABLE` bodies may contain only `SELECT` commands.
- A wrong `IMMUTABLE` is a silent wrong-answer bug (constant folding, stale index). Anything that reads a table, a
  setting, the time zone or `search_path`-dependent names is at most `STABLE`; "a common error is to label a function
  `IMMUTABLE` when its results depend on a configuration parameter".
- `PARALLEL UNSAFE` (default) forces a serial plan. `PARALLEL RESTRICTED` runs only in the leader. `PARALLEL SAFE` may
  run in workers without restriction; label it only when you know the body is safe there.
  "If in doubt, functions should be labeled as UNSAFE."
- `LEAKPROOF` is for superusers and is a security claim, not a performance flag.
- `SET configuration_parameter { TO value | = value | FROM CURRENT }` attaches a setting for the call; `SET LOCAL` in
  the body is restored at exit. `SECURITY DEFINER` functions need `SET search_path = ..., pg_temp` (with `pg_temp`
  last) and `REVOKE ALL ... FROM PUBLIC`: `EXECUTE` is granted to `PUBLIC` by default.

## Static checking

`CREATE FUNCTION` only checks PL/pgSQL syntax, so most mistakes surface at run time: cover routines with tests (see
[pgtap.md](../testing/pgtap.md)). The third-party extension `plpgsql_check` (https://github.com/okbob/plpgsql_check) is
a static analyzer for PL/pgSQL; it is out of scope for this skill, so use it only when the project already does.

## Sources

- https://www.postgresql.org/docs/current/plpgsql-structure.html
- https://www.postgresql.org/docs/current/plpgsql-declarations.html
- https://www.postgresql.org/docs/current/plpgsql-statements.html
- https://www.postgresql.org/docs/current/plpgsql-control-structures.html
- https://www.postgresql.org/docs/current/plpgsql-errors-and-messages.html
- https://www.postgresql.org/docs/current/plpgsql-implementation.html
- https://www.postgresql.org/docs/current/plpgsql-cursors.html
- https://www.postgresql.org/docs/current/plpgsql-transactions.html
- https://www.postgresql.org/docs/current/errcodes-appendix.html
- https://www.postgresql.org/docs/current/sql-createfunction.html
- https://www.postgresql.org/docs/current/sql-createprocedure.html
- https://www.postgresql.org/docs/current/xfunc-sql.html
- https://www.postgresql.org/docs/current/xfunc-volatility.html
- https://www.postgresql.org/docs/release/18.0/
- https://www.postgresql.org/docs/release/17.0/
- https://www.postgresql.org/docs/release/16.0/

Verified against PostgreSQL 19.0 on 2026-12-06.
