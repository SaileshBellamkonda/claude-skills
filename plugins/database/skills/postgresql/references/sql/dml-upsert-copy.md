# DML, upsert, MERGE and COPY

Exact syntax and gotchas for INSERT ... ON CONFLICT, MERGE, RETURNING, multi-table UPDATE/DELETE, bulk loads with
UNNEST and COPY. Open it when writing any write path or a bulk load.

Applies to: PostgreSQL 15 to 19 (current to 19.0)

## Contents

- [Choosing the write statement](#choosing-the-write-statement)
- [INSERT ... ON CONFLICT](#insert--on-conflict)
- [ON CONFLICT DO SELECT (since 19)](#on-conflict-do-select-since-19)
- [MERGE](#merge)
- [RETURNING and OLD/NEW](#returning-and-oldnew)
- [UPDATE FROM, DELETE USING and data-modifying CTEs](#update-from-delete-using-and-data-modifying-ctes)
- [Bulk operations with UNNEST](#bulk-operations-with-unnest)
- [COPY](#copy)
- [Sources](#sources)

## Choosing the write statement

| Need | Use |
|---|---|
| Insert, or update if the key exists, under concurrency | `INSERT ... ON CONFLICT (key) DO UPDATE` |
| Insert if missing, ignore otherwise | `INSERT ... ON CONFLICT (key) DO NOTHING` |
| Get or create: return the existing row on conflict | `ON CONFLICT (key) DO SELECT ... RETURNING` (since 19); earlier, `DO UPDATE SET k = EXCLUDED.k` plus `RETURNING` |
| Sync a table with a source: insert, update and delete in one pass | `MERGE` (batch jobs, not concurrent key races) |
| Update or delete using another table's columns | `UPDATE ... FROM` / `DELETE ... USING` |
| Load many rows from a file or stream | `COPY` |
| Load many rows from application arrays | `INSERT ... SELECT ... FROM unnest($1, $2)` |

Never write `IF EXISTS (...) THEN UPDATE ... ELSE INSERT ...`: two sessions both see "missing" and one fails or
duplicates. A single `INSERT ... ON CONFLICT` is atomic.

## INSERT ... ON CONFLICT

```sql
INSERT INTO sales.stock AS s (product_id, qty, updated_at)
VALUES ($1, $2, now())
ON CONFLICT (product_id) DO UPDATE
SET qty = s.qty + EXCLUDED.qty,
	updated_at = EXCLUDED.updated_at
WHERE s.qty + EXCLUDED.qty IS DISTINCT FROM s.qty
RETURNING s.product_id, s.qty;
```

| Rule | Detail |
|---|---|
| Conflict target | Required for `DO UPDATE` (and `DO SELECT`): `(col, ...) [WHERE index_predicate]` or `ON CONSTRAINT name`. Optional for `DO NOTHING` (then any usable unique constraint or index counts) |
| `EXCLUDED` | The row proposed for insertion. The existing row is the table name, or the alias given in `INSERT INTO t AS s` (the alias hides the table name) |
| Target columns in `SET` | Never qualified: `SET s.qty = 1` and `SET sales.stock.qty = 1` are syntax errors. The right-hand side may qualify |
| `DO UPDATE ... WHERE` | Skips the update (no new row version, no triggers) when false. A skipped row is not returned by `RETURNING` |
| `RETURNING` | Returns only rows inserted or updated. A `DO NOTHING` conflict returns nothing, so a get-or-create needs `DO UPDATE` (pre-19) or `DO SELECT` (19) |
| Duplicate keys in one statement | `ON CONFLICT DO UPDATE command cannot affect row a second time` (SQLSTATE 21000, cardinality violation) when the input proposes the same key twice |
| Atomicity | "One of those two outcomes is guaranteed" (insert or update) under READ COMMITTED, barring unrelated errors |

- Deduplicate multi-row input before the upsert, keeping one row per key:

```sql
INSERT INTO sales.stock AS s (product_id, qty)
SELECT DISTINCT ON (u.product_id) u.product_id, u.qty
FROM unnest($1::uuid[], $2::int[]) WITH ORDINALITY AS u(product_id, qty, ord)
ORDER BY u.product_id, u.ord DESC
ON CONFLICT (product_id) DO UPDATE SET qty = EXCLUDED.qty;
```

- `DO NOTHING` may still consume identity or sequence values for rejected rows: sequence changes are never rolled
  back. Do not assume gap-free keys.
- To learn whether a row was inserted or updated: since 18, `RETURNING (old.id IS NULL) AS inserted` (old values are
  NULL for a fresh insert); before 18, use a dedicated statement per case or compare a column the update always
  changes. Do not rely on `xmax = 0`, an undocumented implementation detail.
- BEFORE INSERT row triggers fire for every proposed row even when it ends up as an update.

## ON CONFLICT DO SELECT (since 19)

```sql
INSERT INTO app.tenants (slug, name)
VALUES ($1, $2)
ON CONFLICT (slug) DO SELECT
RETURNING id, slug;
```

Synopsis from the INSERT page: `DO SELECT [ FOR { UPDATE | NO KEY UPDATE | SHARE | KEY SHARE } ] [ WHERE condition ]`.

- Returns the conflicting row without modifying it (the "idempotent insert" or "get or create" case), and can lock it
  with `FOR UPDATE` or `FOR SHARE` so it cannot change before the transaction ends.
- A conflict target is required, as with `DO UPDATE`.
- On 15 to 18 the equivalent is a no-op `DO UPDATE SET slug = EXCLUDED.slug RETURNING ...`, which writes a new row
  version each time; prefer `INSERT ... ON CONFLICT DO NOTHING` followed by a `SELECT` when write amplification matters.

## MERGE

Since 15. `WHEN NOT MATCHED BY SOURCE`, `RETURNING` and `merge_action()` are since 17; `OLD`/`NEW` in `RETURNING` is since 18.

```sql
MERGE INTO sales.stock AS t
USING (SELECT u.product_id, u.qty FROM unnest($1::uuid[], $2::int[]) AS u(product_id, qty)) AS s
	ON t.product_id = s.product_id
WHEN MATCHED AND s.qty = 0 THEN
	DELETE
WHEN MATCHED THEN
	UPDATE SET qty = s.qty, updated_at = now()
WHEN NOT MATCHED THEN
	INSERT (product_id, qty) VALUES (s.product_id, s.qty)
WHEN NOT MATCHED BY SOURCE THEN
	DELETE
RETURNING merge_action(), t.product_id, t.qty;
```

| Clause | Since | Notes |
|---|---|---|
| `WHEN MATCHED [AND cond] THEN UPDATE \| DELETE \| DO NOTHING` | 15 | |
| `WHEN NOT MATCHED [BY TARGET] [AND cond] THEN INSERT \| DO NOTHING` | 15 | `BY TARGET` is the optional default spelling |
| `WHEN NOT MATCHED BY SOURCE [AND cond] THEN UPDATE \| DELETE \| DO NOTHING` | 17 | Target rows with no source row; the clause cannot reference source columns |
| `RETURNING`, `merge_action()` | 17 | `merge_action()` yields `'INSERT'`, `'UPDATE'` or `'DELETE'` and is valid only in `MERGE ... RETURNING` |
| Updatable views as target | 17 | |

- WHEN clauses are tried in order; the first that applies runs. Put guarded (`AND cond`) clauses before the plain one.
- Join so each target row matches at most one source row. A repeat `UPDATE`/`DELETE` raises a cardinality violation; a
  repeat `INSERT` raises a unique violation. Deduplicate the source.
- In `UPDATE SET`, target columns are unqualified, as in `UPDATE`.
- No `ON CONFLICT` inside `MERGE`.
- Concurrency (13.2.1): if a duplicate row is inserted concurrently, `MERGE` raises a unique violation and does not
  restart evaluation of `MATCHED` conditions. A concurrently updated row that still joins is processed in its new
  version, like `UPDATE`. The docs state `INSERT ... ON CONFLICT` and `MERGE` "are not interchangeable": use
  `ON CONFLICT` for concurrent single-key upserts, `MERGE` for set-based synchronization where a retry on `23505` is
  acceptable. Order the source (`ORDER BY` in a subquery) to avoid deadlocks between concurrent merges.

## RETURNING and OLD/NEW

`INSERT`, `UPDATE`, `DELETE` and `MERGE` all accept `RETURNING`. In PL/pgSQL, `RETURNING` without `INTO` fails with
"query has no destination for result data"; use `RETURNING ... INTO` (see [language.md](../plpgsql/language.md)).

Since 18, `RETURNING [ WITH ( { OLD | NEW } AS alias [, ...] ) ] ...` exposes both versions. The default aliases are
`old` and `new`; rename them if a column or table has that name.

```sql
UPDATE sales.orders o SET status = 'shipped' WHERE o.id = $1
RETURNING old.status AS previous_status, new.status AS current_status;
```

- Unqualified columns return new values for `INSERT`/`UPDATE` and old values for `DELETE`.
- `OLD` is all NULL on a plain `INSERT`; `NEW` is all NULL on `DELETE`. For `INSERT ... ON CONFLICT DO UPDATE`, old
  may be non-NULL.
- On 15 to 17, get the pre-update value by joining a locked subselect:

```sql
UPDATE sales.orders o SET status = 'shipped'
FROM (SELECT x.id, x.status FROM sales.orders x WHERE x.id = $1 FOR UPDATE) AS prev
WHERE o.id = prev.id
RETURNING prev.status AS previous_status, o.status AS current_status;
```

## UPDATE FROM, DELETE USING and data-modifying CTEs

- `UPDATE t SET ... FROM other WHERE t.k = other.k` and `DELETE FROM t USING other WHERE ...` are PostgreSQL
  extensions. Do not repeat the target in `FROM`/`USING` unless a self-join is intended.
- If the join yields more than one row per target row, only one is used and "which one will be used is not readily
  predictable", silently. Aggregate or `DISTINCT ON` the source first.
- `UPDATE ... SET (a, b) = (SELECT ...)` assigns from a one-row subquery; `SET t.col` (qualified) is invalid.
- Moving a row between partitions can raise `40001` (serialization failure) when it races a concurrent update.

```sql
WITH moved AS (
	DELETE FROM sales.orders o
	WHERE o.status = 'closed' AND o.closed_at < $1
	RETURNING o.*
)
INSERT INTO audit.orders_archive SELECT m.* FROM moved m;
```

A data-modifying CTE always runs to completion exactly once. Both statements share one snapshot, so the outer
statement cannot see the CTE's changes except through `RETURNING`.

## Bulk operations with UNNEST

Pass one array per column and unnest them together. The statement text is constant regardless of row count, which
keeps one prepared plan and one `pg_stat_statements` entry.

```sql
INSERT INTO sales.order_lines (order_id, product_id, qty)
SELECT $1::uuid, u.product_id, u.qty
FROM unnest($2::uuid[], $3::int[]) AS u(product_id, qty);
```

- Multi-argument `unnest(a, b, ...)` is allowed only in `FROM`; shorter arrays are padded with NULL, so keep array
  lengths equal (assert with `cardinality`).
- Add `WITH ORDINALITY` to keep input order, as in the dedupe example above.
- For record-shaped input, `jsonb_to_recordset($1::jsonb) AS x(a int, b text)` works the same way (see
  [json-array-functions.md](../builtins/json-array-functions.md)).
- Beyond tens of thousands of rows per statement, use `COPY`.

## COPY

```sql
COPY sales.orders (id, customer_id, total) FROM STDIN WITH (FORMAT csv, HEADER true, ON_ERROR ignore, LOG_VERBOSITY verbose);
COPY (SELECT o.id, o.total FROM sales.orders o WHERE o.created_at >= '2026-01-01') TO STDOUT WITH (FORMAT csv, HEADER true);
```

| Option | Since | Notes |
|---|---|---|
| `FORMAT text \| csv \| binary` | all | Default `text` |
| `FORMAT json` | 19 | `COPY TO` only; one JSON object per row. `FORCE_ARRAY` (19) wraps rows in `[ ... ]` with commas. `DELIMITER`, `NULL`, `HEADER`, `DEFAULT` not allowed. SQL NULL and JSON `null` are indistinguishable in the output |
| `ON_ERROR stop \| ignore` | 17 | `ignore` discards rows whose column input fails type conversion (text and csv only); a NOTICE reports the count. Constraint violations still abort |
| `ON_ERROR set_null` | 19 | Replaces the bad field with NULL and keeps the row |
| `LOG_VERBOSITY default \| verbose` | 17 | `verbose` emits a NOTICE per skipped row. `silent` (since 18) suppresses messages |
| `REJECT_LIMIT n` | 18 | Needs `ON_ERROR ignore`; fails the command once more than `n` errors occur. Unset means unlimited |
| `HEADER true \| MATCH \| n` | 15 (`MATCH`), 19 (`n`) | `MATCH` checks header names; an integer skips that many lines, `COPY FROM` only |
| `DEFAULT 'str'` | 16 | Input field equal to `str` uses the column default; `COPY FROM`, not binary or json |
| `FORCE_NULL`, `FORCE_NOT_NULL` `(cols)` or `*` | `*` since 17 | csv only |
| `FREEZE` | all | `COPY FROM` only; table must be created or truncated in the same subtransaction; not for partitioned or foreign tables |

- 18: `COPY TO` accepts populated materialized views; unquoted `\.` is no longer an end-of-data marker in csv input.
  19: `COPY TO` accepts partitioned tables directly (before, use `COPY (SELECT ...) TO`).
- `COPY ... FROM ... WHERE cond` filters rows; subqueries, generated columns and (since 19, explicitly) system columns
  are not allowed. `COPY` takes no bind parameters: build the query text safely or use `INSERT ... SELECT`.
- `COPY ... FROM 'file'` and `TO 'file'` or `PROGRAM` read and write on the server and require superuser or the roles
  `pg_read_server_files`, `pg_write_server_files`, `pg_execute_server_program`. A `TO` file must be an absolute path.
- psql `\copy` runs `COPY ... FROM STDIN` or `TO STDOUT` and moves the file on the client with the client's file
  permissions; no superuser is needed, and it is slower through the connection. The whole rest of the line is the
  command: no variable interpolation, and it cannot span lines.
- `PROGRAM` runs through the shell: never include user input in the command string.
- Triggers and constraints run per row; `COPY` is not a way around them. Load into a staging table, then
  `INSERT ... SELECT ... ON CONFLICT` or `MERGE` when keys may collide.

## Sources

- https://www.postgresql.org/docs/current/sql-insert.html
- https://www.postgresql.org/docs/current/sql-merge.html
- https://www.postgresql.org/docs/current/sql-update.html
- https://www.postgresql.org/docs/current/sql-delete.html
- https://www.postgresql.org/docs/current/sql-copy.html
- https://www.postgresql.org/docs/current/app-psql.html
- https://www.postgresql.org/docs/current/functions-merge-support.html
- https://www.postgresql.org/docs/current/transaction-iso.html
- https://www.postgresql.org/docs/current/queries-with.html
- https://www.postgresql.org/docs/release/19.0/
- https://www.postgresql.org/docs/release/18.0/
- https://www.postgresql.org/docs/release/17.0/
- https://www.postgresql.org/docs/release/16.0/

Verified against PostgreSQL 19.0 on 2026-12-06.
