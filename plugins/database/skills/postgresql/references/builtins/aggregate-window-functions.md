# Aggregate and window functions

Lookup catalog for aggregates, ordered-set aggregates, GROUPING SETS, window functions and frame clauses; open it when
writing reporting SQL or checking a return type, a NULL rule or a version gate.

Applies to: PostgreSQL 15 to 19 (current to 19.0). In the Since column, `-` means available in every supported version.

## Contents

- [Aggregate call syntax](#aggregate-call-syntax)
- [General-purpose aggregates](#general-purpose-aggregates)
- [Return types and NULL rules](#return-types-and-null-rules)
- [Ordered-set and hypothetical-set aggregates](#ordered-set-and-hypothetical-set-aggregates)
- [Statistical aggregates](#statistical-aggregates)
- [GROUPING SETS, ROLLUP and CUBE](#grouping-sets-rollup-and-cube)
- [Window functions](#window-functions)
- [Null treatment](#null-treatment)
- [Frame clauses](#frame-clauses)
- [Named windows](#named-windows)
- [Pitfalls](#pitfalls)
- [Sources](#sources)

## Aggregate call syntax

```sql
SELECT
	o.customer_id,
	count(*) AS order_count,
	count(*) FILTER (WHERE o.status = 'shipped') AS shipped_count,
	string_agg(o.order_no, ', ' ORDER BY o.placed_at DESC) AS order_nos,
	jsonb_agg(jsonb_build_object('id', o.order_id, 'total', o.total) ORDER BY o.placed_at) AS orders_json
FROM sales.orders AS o
GROUP BY o.customer_id;
```

- Forms: `agg(expr [, ...] [ORDER BY ...])`, `agg(ALL ...)`, `agg(DISTINCT ...)`, `agg(*)`, and
  `agg([args]) WITHIN GROUP (ORDER BY ...)`; each accepts a trailing `FILTER (WHERE ...)`.
- The in-call `ORDER BY` goes after all arguments (`string_agg(a, ',' ORDER BY a)`), takes expressions only (no output
  column names or ordinals), and with `DISTINCT` may only reference the DISTINCT list.
- Only aggregates whose result depends on input order accept `ORDER BY` (`array_agg`, `string_agg`, `jsonb_agg`,
  `json_arrayagg`, `xmlagg`, ...). `sum` and `count` do not need it.
- `FILTER` is the portable replacement for `CASE` inside an aggregate and keeps the plan to one scan.

## General-purpose aggregates

| Name | Signature | Does | Since | Gotcha |
|---|---|---|---|---|
| count | `count(*)`, `count(expr)`, `count(DISTINCT expr)` | rows, or rows where expr IS NOT NULL | - | `bigint`; the only aggregate that returns 0, not NULL, on empty input |
| sum | `sum(expr)` | total | - | NULL on empty input: `coalesce(sum(x), 0)` |
| avg | `avg(expr)` | mean | - | integer inputs give `numeric`, `real`/`double precision` give `double precision` |
| min, max | `min(expr)`, `max(expr)` | extreme value | composite (row) types (since 18) | arrays work on every supported major; rows fail before 18 with "record type has not been registered" (checked on 13 to 18) |
| bool_and, bool_or, every | `bool_and(boolean)` | all true, any true | - | `every` is the SQL-standard name of `bool_and`; NULL on empty input |
| bit_and, bit_or, bit_xor | `bit_and(int)` | bitwise fold | - | NULL inputs ignored |
| string_agg | `string_agg(text, delimiter text ORDER BY ...)`, `string_agg(bytea, bytea)` | concatenate | - | NULL values skipped; the delimiter is mandatory; no rows gives NULL |
| array_agg | `array_agg(expr ORDER BY ...)` | collect into an array | - | keeps NULL elements; no rows gives NULL, not `{}` |
| jsonb_agg, json_agg | `jsonb_agg(expr ORDER BY ...)` | JSON array | - | NULL inputs become JSON `null`; the `_strict` variants skip them |
| jsonb_object_agg | `jsonb_object_agg(key, value)` | JSON object | - | for duplicate-key handling see the `jsonb_object_agg_unique` variants |
| json_arrayagg | `json_arrayagg(expr [ORDER BY ...] [{NULL \| ABSENT} ON NULL] [RETURNING type])` | SQL/JSON array | since 16 | state `NULL ON NULL` or `ABSENT ON NULL` explicitly instead of relying on the default |
| json_objectagg | `json_objectagg(key VALUE val [{NULL \| ABSENT} ON NULL] [{WITH \| WITHOUT} UNIQUE [KEYS]])` | SQL/JSON object | since 16 | `WITH UNIQUE KEYS` raises on duplicates |
| any_value | `any_value(anyelement)` | an arbitrary non-null input | since 16 | no ordering guarantee; use it to satisfy GROUP BY, not as "first" |
| range_agg | `range_agg(range)`, `range_agg(multirange)` | union as a multirange | - | multirange input needs 15 or later |
| range_intersect_agg | `range_intersect_agg(range)` | intersection | - | works on ranges and multiranges; no rows gives NULL |

## Return types and NULL rules

| Input | `sum` | `avg` |
|---|---|---|
| smallint, integer | `bigint` | `numeric` |
| bigint | `numeric` | `numeric` |
| numeric | `numeric` | `numeric` |
| real | `real` | `double precision` |
| double precision | `double precision` | `double precision` |
| interval, money | same type | `interval` (money has no `avg`) |

- Most aggregates ignore NULL inputs; except `count`, they return NULL when no row is selected.
- `count(*)` counts rows; `count(col)` counts non-null values; `count(DISTINCT col)` counts distinct non-null values.
  Over `(1),(3),(4),(3),(2),(NULL)` they return 6, 5 and 4.
- Dividing two `bigint` aggregates truncates; cast one operand to `numeric` first.

## Ordered-set and hypothetical-set aggregates

All take `WITHIN GROUP (ORDER BY ...)`, are never partial and cannot be used as window functions.

| Name | Signature | Does | Gotcha |
|---|---|---|---|
| percentile_cont | `percentile_cont(fraction) WITHIN GROUP (ORDER BY double precision \| interval)` | interpolated percentile | result may not be an input value; the array form takes `double precision[]` fractions |
| percentile_disc | `percentile_disc(fraction) WITHIN GROUP (ORDER BY anyelement)` | first value at or past the fraction | always an input value; works on any sortable type |
| mode | `mode() WITHIN GROUP (ORDER BY anyelement)` | most frequent value | write `()` for the empty direct-argument list, not `(*)` |
| rank, dense_rank | `rank(args) WITHIN GROUP (ORDER BY ...)` | rank a hypothetical row | same names as the window functions, different call shape |
| percent_rank, cume_dist | `percent_rank(args) WITHIN GROUP (ORDER BY ...)` | relative rank | returns `double precision` |

```sql
SELECT percentile_cont(0.95) WITHIN GROUP (ORDER BY r.duration_ms) AS p95_ms,
	percentile_cont(ARRAY[0.5, 0.9]) WITHIN GROUP (ORDER BY r.duration_ms) AS p50_p90
FROM app.request_log AS r;
```

## Statistical aggregates

`corr`, `covar_pop`, `covar_samp`, `regr_avgx`, `regr_avgy`, `regr_count` (`bigint`), `regr_intercept`, `regr_r2`,
`regr_slope`, `regr_sxx`, `regr_sxy`, `regr_syy` take `(Y, X)` as `double precision`. `stddev` is the historical alias of
`stddev_samp`, `variance` of `var_samp`; `stddev_pop` and `var_pop` divide by N. Results are `double precision` for
`real`/`double precision` input, otherwise `numeric`.

## GROUPING SETS, ROLLUP and CUBE

| Construct | Expands to |
|---|---|
| `GROUPING SETS ((a), (b), ())` | exactly the listed sets; `()` is the grand total |
| `ROLLUP (a, b, c)` | `(a,b,c), (a,b), (a), ()` (all prefixes) |
| `CUBE (a, b)` | `(a,b), (a), (b), ()` (power set) |
| `GROUP BY DISTINCT ROLLUP (a, b), ROLLUP (a, c)` | removes duplicate sets that the Cartesian product produces |

- `grouping(a, b)` returns an `integer` bit mask of the arguments that are NOT in the current set (rightmost argument is
  the least significant bit). Its arguments must match GROUP BY expressions exactly and are not evaluated.
- Columns missing from a set come out as NULL, so a real NULL and a subtotal row look alike; test `grouping()` instead.
- `GROUP BY (a, b)` at the top level is a list of two expressions, not a row; write `ROW(a, b)` for a row constructor.

```sql
SELECT
	CASE WHEN grouping(o.region) = 1 THEN 'ALL' ELSE o.region END AS region,
	CASE WHEN grouping(o.product) = 1 THEN 'ALL' ELSE o.product END AS product,
	sum(o.total) AS total
FROM sales.orders AS o
GROUP BY ROLLUP (o.region, o.product);
```

## Window functions

A window function needs `OVER`. Allowed only in the SELECT list and the query's ORDER BY; filter on the result with a
subquery or CTE. `DISTINCT` and in-call `ORDER BY` are not allowed in the argument list; `FILTER` works only on
aggregates used as window functions.

| Name | Signature | Does | Since | Gotcha |
|---|---|---|---|---|
| row_number | `row_number()` | position in the partition from 1 | - | ties get arbitrary but distinct numbers; add a unique tie-breaker |
| rank | `rank()` | rank with gaps | - | row_number of the first peer |
| dense_rank | `dense_rank()` | rank without gaps | - | counts peer groups |
| percent_rank | `percent_rank()` | `(rank - 1) / (rows - 1)` | - | `double precision` |
| cume_dist | `cume_dist()` | share of rows at or before the peer group | - | `double precision` |
| ntile | `ntile(num_buckets integer)` | bucket 1 to n | - | divides the partition "as equally as possible" |
| lag, lead | `lag(value [, offset integer [, default]])` | value N rows before or after | null treatment (since 19) | offset 1 and default NULL if omitted; `default` must be type compatible |
| first_value | `first_value(value)` | first row of the frame | null treatment (since 19) | depends on the frame, not the partition |
| last_value | `last_value(value)` | last row of the frame | null treatment (since 19) | default frame trap below |
| nth_value | `nth_value(value, n integer)` | n-th row of the frame | null treatment (since 19) | `FROM FIRST` / `FROM LAST` is not implemented; NULL if the frame is shorter |

The default-frame trap (docs): `first_value`, `last_value` and `nth_value` consider only the rows within the window
frame, "which by default contains the rows from the start of the partition through the last peer of the current row.
This is likely to give unhelpful results for last_value".

```sql
SELECT o.order_id,
	last_value(o.total) OVER w AS wrong_last,
	last_value(o.total) OVER (w ROWS BETWEEN UNBOUNDED PRECEDING AND UNBOUNDED FOLLOWING) AS last_total,
	lag(o.total) OVER w AS previous_total
FROM sales.orders AS o
WINDOW w AS (PARTITION BY o.customer_id ORDER BY o.placed_at, o.order_id);
```

An aggregate with `ORDER BY` and the default frame is a running total; omit `ORDER BY` or use
`ROWS BETWEEN UNBOUNDED PRECEDING AND UNBOUNDED FOLLOWING` for a whole-partition value. Ordered-set aggregates cannot be
windowed.

## Null treatment

`lag`, `lead`, `first_value`, `last_value` and `nth_value` accept `RESPECT NULLS` (default) or `IGNORE NULLS` (since 19)
after the argument list, before `FILTER` and `OVER`. No other function accepts it.

```sql
SELECT s.ts, last_value(s.reading) IGNORE NULLS OVER (PARTITION BY s.sensor_id ORDER BY s.ts) AS filled
FROM app.sensor_readings AS s;
```

On 15 to 18 the clause is a syntax error. Portable fill-forward: number the groups with `count(col)`, then take the
group's `max`.

```sql
SELECT t.ts, max(t.reading) OVER (PARTITION BY t.sensor_id, t.grp) AS filled
FROM (
	SELECT s.sensor_id, s.ts, s.reading,
		count(s.reading) OVER (PARTITION BY s.sensor_id ORDER BY s.ts) AS grp
	FROM app.sensor_readings AS s
) AS t;
```

## Frame clauses

```
{ RANGE | ROWS | GROUPS } frame_start [ frame_exclusion ]
{ RANGE | ROWS | GROUPS } BETWEEN frame_start AND frame_end [ frame_exclusion ]
frame_start, frame_end: UNBOUNDED PRECEDING | offset PRECEDING | CURRENT ROW | offset FOLLOWING | UNBOUNDED FOLLOWING
frame_exclusion: EXCLUDE CURRENT ROW | EXCLUDE GROUP | EXCLUDE TIES | EXCLUDE NO OTHERS
```

| Mode | Offset means | Requires |
|---|---|---|
| `ROWS` | physical rows (non-null, non-negative integer) | nothing |
| `RANGE` | value distance from the current row's ORDER BY value | exactly one ORDER BY column for offsets; dates and timestamps take an `interval` such as `INTERVAL '7 days'` |
| `GROUPS` | peer groups | an ORDER BY |

- Default frame: `RANGE UNBOUNDED PRECEDING`, that is `RANGE BETWEEN UNBOUNDED PRECEDING AND CURRENT ROW`. Without
  `ORDER BY` every row is a peer, so the frame is the whole partition.
- `frame_end` defaults to `CURRENT ROW`. `frame_start` cannot be `UNBOUNDED FOLLOWING`; `frame_end` cannot be
  `UNBOUNDED PRECEDING` or sit earlier than `frame_start`.
- `EXCLUDE CURRENT ROW` removes the row; `EXCLUDE GROUP` removes it and its peers; `EXCLUDE TIES` removes only the peers;
  `EXCLUDE NO OTHERS` is the default.
- `RANGE` frames include peers of the current row, so a running `sum` over a non-unique ORDER BY repeats the same total
  on tied rows. Use `ROWS` with a unique tie-breaker for a strict running total.

## Named windows

- `WINDOW w AS (PARTITION BY ... ORDER BY ...)` after HAVING; reference it as `OVER w`.
- `OVER (w ROWS BETWEEN ...)` copies `w` and adds a frame, but is rejected when `w` already has a frame clause.
  `OVER w` is not equivalent to `OVER (w)`.
- One shared definition per distinct partition and ordering lets the planner reuse a single sort.

## Pitfalls

| Mistake | Fix |
|---|---|
| `last_value(x) OVER (ORDER BY ts)` returns the current row (or its last peer) | add `ROWS BETWEEN UNBOUNDED PRECEDING AND UNBOUNDED FOLLOWING` or use `first_value` with a reversed ORDER BY |
| `avg(int_col)` expected as integer | it is `numeric`; cast the result |
| `sum(x)` over an empty set used in arithmetic | `coalesce(sum(x), 0)` |
| `array_agg` result compared to `'{}'` | empty input gives NULL; `coalesce(array_agg(x), '{}')` |
| `WHERE row_number() OVER (...) = 1` | window functions cannot appear in WHERE; wrap in a subquery or use `DISTINCT ON` |
| Subtotal rows confused with NULL data | test `grouping(col)` instead of `col IS NULL` |
| `IGNORE NULLS` on 18 or older | syntax error; use the `count(col)` group trick above |

See [queries.md](../sql/queries.md) for CTE and `DISTINCT ON` patterns and [json-array-functions.md](json-array-functions.md)
for the JSON builders used inside aggregates.

## Sources

- https://www.postgresql.org/docs/current/functions-aggregate.html
- https://www.postgresql.org/docs/current/functions-window.html
- https://www.postgresql.org/docs/current/sql-expressions.html
- https://www.postgresql.org/docs/current/queries-table-expressions.html
- https://www.postgresql.org/docs/release/16.0/
- https://www.postgresql.org/docs/release/18.0/
- https://www.postgresql.org/docs/release/19.0/

Verified against PostgreSQL 19.0 on 2026-12-06.
