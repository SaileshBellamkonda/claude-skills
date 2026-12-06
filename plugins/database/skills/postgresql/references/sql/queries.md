# Query patterns

SELECT patterns Claude gets wrong or must spell exactly: CTEs, LATERAL, DISTINCT ON, windows, pagination, NULL logic and
array parameters. Open it when writing or reviewing a non-trivial SELECT.

Applies to: PostgreSQL 15 to 19 (current to 19.0)

## Contents

- [CTEs](#ctes)
- [Recursive CTEs with SEARCH and CYCLE](#recursive-ctes-with-search-and-cycle)
- [LATERAL and DISTINCT ON](#lateral-and-distinct-on)
- [Window functions](#window-functions)
- [NULL semantics](#null-semantics)
- [NOT EXISTS versus NOT IN](#not-exists-versus-not-in)
- [Time ranges](#time-ranges)
- [Pagination](#pagination)
- [Grouping, FILTER and set operations](#grouping-filter-and-set-operations)
- [VALUES lists and array parameters](#values-lists-and-array-parameters)
- [Sources](#sources)

## CTEs

| Form | Behaviour |
|---|---|
| `WITH w AS (SELECT ...)` | Folded into the parent query when it is non-recursive, side-effect free (no volatile functions) and referenced once; computed separately when referenced more than once |
| `WITH w AS MATERIALIZED (...)` | Forces a separate computation (an optimization fence, as before 12). Use it to evaluate an expensive subquery once |
| `WITH w AS NOT MATERIALIZED (...)` | Forces folding so the parent's filters push in. Ignored for a recursive or non-side-effect-free query |
| `WITH w AS (INSERT ... RETURNING ...)` | Data-modifying CTE: always runs to completion exactly once, whether or not the parent reads it |

- Syntax is `AS [ [ NOT ] MATERIALIZED ] ( select | values | insert | update | delete | merge )`.
- A locking clause in the parent does not reach rows read through a CTE: put `FOR UPDATE` inside the `WITH` query.
- Sub-statements of one statement see the same snapshot, so a data-modifying CTE cannot see rows another CTE in the
  same statement inserted; pass them along with `RETURNING`.

```sql
WITH w AS NOT MATERIALIZED (
	SELECT o.id, o.customer_id, o.total FROM sales.orders o
)
SELECT w1.id FROM w AS w1 JOIN w AS w2 ON w1.customer_id = w2.customer_id
WHERE w2.id = $1;
```

## Recursive CTEs with SEARCH and CYCLE

`SEARCH` and `CYCLE` replace hand-written `depth`, `path` and `is_cycle` columns. Both are valid only on a recursive
`WITH` query that is a `UNION` or `UNION ALL` of two selects (no nested `UNION`).

```sql
WITH RECURSIVE tree(id, parent_id, name) AS (
	SELECT c.id, c.parent_id, c.name
	FROM sales.categories c
	WHERE c.parent_id IS NULL
	UNION ALL
	SELECT c.id, c.parent_id, c.name
	FROM sales.categories c
	JOIN tree t ON c.parent_id = t.id
) SEARCH DEPTH FIRST BY id SET ordercol
	CYCLE id SET is_cycle USING path
SELECT * FROM tree WHERE NOT is_cycle ORDER BY ordercol;
```

- `SEARCH { BREADTH | DEPTH } FIRST BY col [, ...] SET seq_col` adds a sortable column; `ORDER BY seq_col` yields the order.
- `CYCLE col [, ...] SET mark_col [ TO true_value DEFAULT false_value ] USING path_col`: the mark defaults to
  `TRUE`/`FALSE`. The cycle row is returned once, marked, and not expanded further. Filter it with `WHERE NOT is_cycle`.
- With both clauses, the `SEARCH` column comes before the `CYCLE` columns. For depth-first output, `CYCLE` plus
  `ORDER BY path` is cheaper than also adding `SEARCH DEPTH FIRST`.
- Without `CYCLE`, a graph with cycles recurses forever; bound it with a `depth < n` predicate as a belt and braces.
- Prefer `UNION ALL`: plain `UNION` deduplicates every iteration (a sort or hash) and only stops a cycle when whole rows repeat.

## LATERAL and DISTINCT ON

| Need | Use |
|---|---|
| Top N rows per parent | `CROSS JOIN LATERAL (SELECT ... WHERE x.fk = p.id ORDER BY ... LIMIT n)`; `LEFT JOIN LATERAL (...) x ON TRUE` keeps parents with no children |
| One latest row per key | `SELECT DISTINCT ON (key) ... ORDER BY key, ts DESC` |
| Set-returning function per row | `FROM t, LATERAL unnest(t.tags) AS u(tag)` (`LATERAL` is implicit for functions) |

```sql
SELECT DISTINCT ON (o.customer_id) o.customer_id, o.id, o.created_at
FROM sales.orders o
ORDER BY o.customer_id, o.created_at DESC, o.id DESC;
```

- `DISTINCT ON` expressions must match the leftmost `ORDER BY` expressions, and the "first row" is unpredictable
  without `ORDER BY`. Add a unique tie-breaker (`id`) so the pick is deterministic.
- `DISTINCT ON` cannot be combined with `FOR UPDATE` / `FOR SHARE`. When a parent table of keys exists, a `LATERAL ... LIMIT 1`
  per parent with an index on `(fk, created_at DESC)` avoids scanning and sorting the whole child table.

## Window functions

The function catalog is in [aggregate-window-functions.md](../builtins/aggregate-window-functions.md). Rules that bite:

- Window calls are allowed only in the `SELECT` list and `ORDER BY`. To filter on one (`row_number() = 1`), wrap the
  query in a subquery or CTE.
- Default frame with `ORDER BY` is `RANGE BETWEEN UNBOUNDED PRECEDING AND CURRENT ROW`, which includes all peers of the
  current row. `last_value()` and `nth_value()` then give "unhelpful results": add
  `ROWS BETWEEN UNBOUNDED PRECEDING AND UNBOUNDED FOLLOWING`.
- Without `ORDER BY` in the window, the frame is the whole partition.
- Frame modes: `ROWS` (physical rows), `RANGE` (value distance), `GROUPS` (peer groups; requires `ORDER BY`).
  `EXCLUDE CURRENT ROW | GROUP | TIES | NO OTHERS` trims the frame.
- `OVER w` is not the same as `OVER (w ...)`: the latter copies the window and is rejected if `w` has a frame clause.
- `FILTER (WHERE ...)` works only on window functions that are aggregates. `DISTINCT` is not allowed in a window function.
- Name a repeated window once: `WINDOW w AS (PARTITION BY customer_id ORDER BY created_at)`.

```sql
SELECT o.id, o.total,
	sum(o.total) OVER w AS running_total,
	last_value(o.total) OVER (w ROWS BETWEEN UNBOUNDED PRECEDING AND UNBOUNDED FOLLOWING) AS final_total
FROM sales.orders o
WINDOW w AS (PARTITION BY o.customer_id ORDER BY o.created_at, o.id);
```

`OVER (w ROWS ...)` is accepted here only because `w` itself has no frame clause.

### IGNORE NULLS (since 19)

`lag`, `lead`, `first_value`, `last_value` and `nth_value` take `RESPECT NULLS` (default) or `IGNORE NULLS` after the
argument list. No other window function accepts it.

```sql
SELECT r.ts, last_value(r.reading) IGNORE NULLS OVER (ORDER BY r.ts) AS filled
FROM app.readings r;
```

On 15 to 18, forward-fill with a running count of non-NULLs as a group key:

```sql
WITH g AS (
	SELECT r.ts, r.reading, count(r.reading) OVER (ORDER BY r.ts ROWS UNBOUNDED PRECEDING) AS grp
	FROM app.readings r
)
SELECT g.ts, first_value(g.reading) OVER (PARTITION BY g.grp ORDER BY g.ts) AS filled FROM g;
```

## NULL semantics

| Expression | Result |
|---|---|
| `x = NULL`, `x <> NULL` | NULL (never true). Write `x IS NULL` |
| `a IS DISTINCT FROM b` | `<>` that treats two NULLs as equal: false when both NULL, true when exactly one is |
| `a IS NOT DISTINCT FROM b` | `=` that treats two NULLs as equal |
| `x IN (1, NULL)` with no match | NULL, not false |
| `x NOT IN (1, NULL)` | NULL for every x (rows vanish), not true |
| `x = ANY(arr)` | false for an empty array; NULL if no match and the array holds a NULL; NULL for a NULL array |
| `ROW(a, b) IS NULL` | true only when all fields are NULL; `IS NOT NULL` true only when all are non-NULL (not inverses) |

- A `CHECK` constraint passes on NULL; only `FALSE` fails it. A `WHERE` clause keeps only `TRUE`.
- Use `IS DISTINCT FROM` in "changed?" guards: `WHERE t.status IS DISTINCT FROM $1` skips no-op updates safely.
- `ORDER BY ... NULLS FIRST | LAST`: NULLs sort as larger than any value (last in ASC, first in DESC) by default.

## NOT EXISTS versus NOT IN

```sql
-- Wrong: returns zero rows if any sales.blocked.customer_id is NULL.
SELECT c.id FROM sales.customers c
WHERE c.id NOT IN (SELECT b.customer_id FROM sales.blocked b);

-- Right: NULL-safe anti-join.
SELECT c.id FROM sales.customers c
WHERE NOT EXISTS (SELECT 1 FROM sales.blocked b WHERE b.customer_id = c.id);
```

`LEFT JOIN ... WHERE b.customer_id IS NULL` is equivalent and also NULL-safe (filter on a column that is `NOT NULL` in
the right table, such as its key). The planner turns both `NOT EXISTS` and that join into an anti-join; `NOT IN` over a
subquery usually becomes a slower hashed subplan. The wiki's
[Don't Do This](https://wiki.postgresql.org/wiki/Don%27t_Do_This#Don.27t_use_NOT_IN) lists `NOT IN` for both reasons.

## Time ranges

`BETWEEN` includes both ends, so adjacent buckets double-count the boundary instant
([Don't Do This](https://wiki.postgresql.org/wiki/Don%27t_Do_This#Don.27t_use_BETWEEN_.28especially_with_timestamps.29)).
Use half-open ranges.

```sql
SELECT count(*) FROM sales.orders o
WHERE o.created_at >= $1::timestamptz AND o.created_at < $2::timestamptz;
```

- For "the whole day D": `>= D AND < D + interval '1 day'`, evaluated in the intended zone (see
  [datetime-functions.md](../builtins/datetime-functions.md)). Never `<= '2026-12-31 23:59:59'`.
- Range constructors default to half-open bounds `[)`: `tstzrange(lo, hi)`. Use `&&` and an exclusion constraint for
  overlap rules (see [constraints-keys.md](../schema/constraints-keys.md)).

## Pagination

| Method | Cost | Use when | Avoid when |
|---|---|---|---|
| Keyset (seek) | O(page) with a matching index | infinite scroll, APIs, exports | the client must jump to page N |
| `LIMIT ... OFFSET` | O(offset + page): skipped rows are still computed | small bounded lists, admin screens | deep pages or concurrently changing data (rows shift or repeat) |

```sql
SELECT o.id, o.created_at
FROM sales.orders o
WHERE (o.created_at, o.id) < ($1::timestamptz, $2::uuid)
ORDER BY o.created_at DESC, o.id DESC
LIMIT $3;
```

- Keyset needs a total order: end `ORDER BY` with the unique key. The cursor is the last row's `(created_at, id)`.
- The row comparison is one index range scan only when every column sorts in the same direction. Mixed directions need
  an expanded `a < x OR (a = x AND b < y)` predicate or a matching mixed-direction index.
- A nullable sort column breaks row comparison (NULL makes it unknown); keep the sort key `NOT NULL`.
- Time-ordered keys (`uuidv7()`, since 18) can serve as the cursor alone.
- `LIMIT`/`OFFSET` without `ORDER BY` returns an unpredictable subset.
- Ties: `FETCH FIRST n ROWS WITH TIES` returns extra rows that tie with the last row. `ORDER BY` is mandatory and
  `SKIP LOCKED` is not allowed with it. `LIMIT` has no ties form.

```sql
SELECT p.id, p.score FROM app.players p ORDER BY p.score DESC FETCH FIRST 3 ROWS WITH TIES;
```

## Grouping, FILTER and set operations

- `GROUP BY [ ALL | DISTINCT ] ...`: `DISTINCT` (since 14) removes duplicate grouping sets from `ROLLUP`, `CUBE` and
  `GROUPING SETS`; `ALL` is the default. It is not DuckDB's "group by every non-aggregate column".
- `GROUPING(col)` tells super-aggregate rows from real NULLs when using `ROLLUP`/`CUBE`.
- Conditional aggregates: `count(*) FILTER (WHERE o.status = 'paid')` beats `sum(CASE WHEN ... THEN 1 ELSE 0 END)`.
  Rows failing the filter are never fed to the aggregate.
- `UNION`, `INTERSECT`, `EXCEPT` deduplicate (a sort or hash); add `ALL` to skip it. `UNION ALL` is the default choice
  when duplicates are impossible or harmless.
- `INTERSECT` binds tighter than `UNION` and `EXCEPT`: parenthesize mixed chains.
- `ANY_VALUE(expr)` (since 16) picks an arbitrary value per group when it is known to be functionally constant.

## VALUES lists and array parameters

Never build `IN (...)` lists by concatenating text: it is an injection vector and creates one statement shape per list
length (plan cache and `pg_stat_statements` churn). Pass one array parameter.

```sql
SELECT o.id, o.total FROM sales.orders o WHERE o.id = ANY($1::uuid[]);
```

| Need | Form |
|---|---|
| Membership | `col = ANY($1::uuid[])`; negation `col <> ALL($1::uuid[])` (NULL elements make `<> ALL` NULL) |
| Index on an array column | `arr_col @> $1::text[]` can use GIN; `'x' = ANY(arr_col)` cannot (see [indexes.md](../schema/indexes.md)) |
| Inline constants as a table | `FROM (VALUES (1, 'a'), (2, 'b')) AS v(id, code)` |
| Join to parameter rows with order | `unnest($1::uuid[]) WITH ORDINALITY AS u(id, ord)` then `ORDER BY u.ord` |
| Several parallel arrays | `unnest($1::uuid[], $2::int[]) AS u(id, qty)` (multi-argument `unnest` in `FROM`) |

- An empty array makes `= ANY` false (no rows) and is safe; a NULL array yields NULL (no rows). Cast the parameter so
  the driver sends the right element type.
- Bulk writes with arrays: [dml-upsert-copy.md](dml-upsert-copy.md#bulk-operations-with-unnest).

## Sources

- https://wiki.postgresql.org/wiki/Don%27t_Do_This
- https://www.postgresql.org/docs/current/queries-with.html
- https://www.postgresql.org/docs/current/sql-select.html
- https://www.postgresql.org/docs/current/queries-limit.html
- https://www.postgresql.org/docs/current/functions-window.html
- https://www.postgresql.org/docs/current/sql-expressions.html
- https://www.postgresql.org/docs/current/functions-comparison.html
- https://www.postgresql.org/docs/current/functions-comparisons.html
- https://www.postgresql.org/docs/release/19.0/
- https://www.postgresql.org/docs/release/16.0/

Verified against PostgreSQL 19.0 on 2026-12-06.
