# Performance and EXPLAIN

Reading query plans, fixing slow queries, finding hot and unused objects with the statistics views, the memory settings that matter, and the report format for an optimization; open it before changing a query, an index or a setting for speed.

Applies to: PostgreSQL 15 to 19 (current to 19.0)

## Contents

- [Rules](#rules)
- [EXPLAIN options](#explain-options)
- [Reading a plan](#reading-a-plan)
- [Common fixes](#common-fixes)
- [Keyset pagination](#keyset-pagination)
- [Statistics and the planner](#statistics-and-the-planner)
- [Collecting information for a slow query](#collecting-information-for-a-slow-query)
- [Finding slow and wasteful objects](#finding-slow-and-wasteful-objects)
- [Memory and I/O settings](#memory-and-io-settings)
- [Connection pooling](#connection-pooling)
- [Optimization report format](#optimization-report-format)
- [Sources](#sources)

## Rules

- Measure first: `EXPLAIN (ANALYZE, BUFFERS)` on realistic data volumes, before and after every change. Plans on an
  empty or tiny table prove nothing.
- Never state a percentage or a "x times faster" figure without a before and an after `EXPLAIN (ANALYZE)` of the same
  query on the same data. Say "not measured" instead.
- `EXPLAIN ANALYZE` executes the statement. For `INSERT`, `UPDATE`, `DELETE`, `MERGE`, `CREATE TABLE AS` and
  `EXECUTE`, wrap it: `BEGIN; EXPLAIN (ANALYZE) ...; ROLLBACK;`.
- Run `ANALYZE sales.orders;` before judging a plan when the table was just loaded; stale statistics are the first
  suspect for a bad plan.
- Change one thing at a time; keep the index only if the plan after uses it and the measured effect justifies the write
  cost.
- `EXPLAIN ANALYZE` timing adds overhead (the wiki reports 30% or more on some plans): compare plans and buffer counts,
  not absolute speed, and use `TIMING OFF` when row counts are enough.
- A large gap between estimated and actual rows usually means stale or too coarse statistics; fix that before
  tuning anything else.

## EXPLAIN options

```sql
EXPLAIN (ANALYZE, BUFFERS, SETTINGS)
SELECT o.order_id, o.total_amount
FROM sales.orders AS o
WHERE o.customer_id = 42
ORDER BY o.created_at DESC
LIMIT 20;
```

| Option | Default | Needs ANALYZE | Notes |
|---|---|---|---|
| `ANALYZE` | false | n/a | Runs the statement; adds actual time, rows, loops |
| `BUFFERS` | on with `ANALYZE` (since 18); off otherwise | no | Shared/local/temp hit, read, dirtied, written; without `ANALYZE` only planning buffers |
| `VERBOSE` | false | no | Output columns, schema-qualified names, per-worker detail |
| `COSTS` | true | no | Turn off for stable diffs |
| `SETTINGS` | false | no | Lists planner settings that differ from the default; shows why a plan changed |
| `TIMING` | true | yes | `TIMING OFF` cuts clock overhead when row counts are enough |
| `SUMMARY` | on with `ANALYZE` | no | Planning and execution time |
| `WAL` | false | yes | WAL records, full-page images, bytes for DML |
| `GENERIC_PLAN` (since 16) | false | cannot be combined | Plan of a parameterized statement (`$1`) without supplying values |
| `MEMORY` (since 17) | false | no | Memory used by the planner |
| `SERIALIZE` (since 17) | `NONE` | yes | Cost of converting the result to wire format; `TEXT` or `BINARY` |
| `IO` (since 19) | false | yes | Asynchronous I/O activity of the scan nodes |
| `FORMAT` | `TEXT` | no | `JSON`, `YAML`, `XML` for tools |

- Since 18, `BUFFERS` is implied by `ANALYZE`; on 15 to 17 always write `(ANALYZE, BUFFERS)`.
- `EXPLAIN (GENERIC_PLAN)` is the way to inspect a prepared-statement plan: `EXPLAIN (GENERIC_PLAN) SELECT * FROM
  sales.orders WHERE order_id = $1;`.
- `auto_explain` (see [contrib-modules.md](../extensions/contrib-modules.md)) logs plans of slow statements; since 19
  it has `auto_explain.log_io`.

## Reading a plan

Read from the innermost, most-indented node outward; cost and time are cumulative per node.

| Look at | Meaning | Action |
|---|---|---|
| `rows=` estimate vs `actual ... rows=` | A large gap (10x or more) means bad statistics or correlated columns | `ANALYZE`; raise the column target; `CREATE STATISTICS` |
| `loops=N` | `actual time` and `rows` are averages per loop | Multiply by `loops` for the total; a nested loop with a large `loops` over a slow inner node is the usual culprit |
| `Rows Removed by Filter` | Rows read then discarded | An index on the filter column, or a partial index |
| `Seq Scan` on a large table with a selective filter | No usable index, or the planner thinks a scan is cheaper | Add the index; check `Rows Removed by Filter` and the estimate |
| `Buffers: shared read` high | Cold cache or too much data touched | Narrow the query; covering index; compare `hit` vs `read` |
| `Buffers: temp read/written` | Sort or hash spilled to disk | See the spill row below |
| Sort node reporting an on-disk method with a `Disk` figure | The sort exceeded `work_mem` | Index that provides the order, or raise `work_mem` for the session or role |
| Hash node with `Batches` above 1 | The hash table exceeded `work_mem * hash_mem_multiplier` and spilled | Raise `work_mem` or `hash_mem_multiplier`; reduce the rows hashed |
| `Heap Fetches` on an Index Only Scan | Visibility map out of date, rows still read from the table | `VACUUM` the table; see [maintenance.md](maintenance.md) |
| `Index Searches` (since 18) | Index descents per index scan node (skip scan and `IN` lists show several) | Many searches on a wide `IN` list is expected |
| `Planning Time` large vs `Execution Time` | Many partitions or joins, or no plan cache reuse | Prune partitions; use prepared statements |

Rules of thumb:

- `Index Scan` is not automatically good: check `actual rows` and `loops`.
- The `actual` row count under a `LIMIT` can be lower than the estimate because the node stopped early.
- `Bitmap And`/`Bitmap Or` nodes always report zero actual rows; judge the bitmap heap scan above them.
- Parallel nodes report per-worker averages; use `VERBOSE` for worker detail.

## Common fixes

| Symptom in the plan | Fix | Link |
|---|---|---|
| Seq Scan, selective `WHERE` | B-tree index on the filter columns, equality columns first | [indexes.md](../schema/indexes.md) |
| Index exists but is not used | Function or cast on the column in the predicate (`WHERE lower(email) = ...`); create an expression index or rewrite the predicate | [indexes.md](../schema/indexes.md) |
| `data @> '{...}'` slow | GIN on `data`; an expression index on `(data->'k')` does not serve `@>` | [json-and-search.md](../schema/json-and-search.md) |
| `'x' = ANY(arr)` slow | `arr @> ARRAY['x']` with a GIN index | [json-and-search.md](../schema/json-and-search.md) |
| Sort of the whole result for `ORDER BY ... LIMIT` | Index whose column order and direction matches `ORDER BY` | [indexes.md](../schema/indexes.md) |
| `OFFSET` with a large value | Keyset pagination (below) | below |
| `SELECT *` over wide rows | Select needed columns; allow Index Only Scan with `INCLUDE` columns | [indexes.md](../schema/indexes.md) |
| `NOT IN (subquery)` | `NOT EXISTS`; `NOT IN` returns nothing when the subquery yields a NULL and often plans badly | [queries.md](../sql/queries.md) |
| `BETWEEN` on timestamps | Half-open range `>= start AND < end`; `BETWEEN` includes both ends and double-counts a boundary value | [queries.md](../sql/queries.md) |
| `count(*)` to test existence, or exact counts on big tables | `EXISTS (SELECT 1 ...)`; for a rough size read `pg_class.reltuples` (as of the last `ANALYZE`); an exact count must scan the table because visibility lives in the heap | [queries.md](../sql/queries.md) |
| Row by row loop from the application (N+1) | One set-based statement, `ANY($1)`, or a join | [queries.md](../sql/queries.md) |
| Many small `INSERT`s | Multi-row `INSERT` or `COPY` | [dml-upsert-copy.md](../sql/dml-upsert-copy.md) |
| Scans of old data in a huge table | Range partitioning with pruning | [partitioning.md](../schema/partitioning.md) |
| Multicolumn index not usable when the leading column is unconstrained | Skip scan (since 18) can use it; before 18 add an index led by the filtered column | [indexes.md](../schema/indexes.md) |
| `Sort Method: external merge  Disk: ...` | Raise `work_mem` for that session or role (it applies per sort or hash node, so multiply by concurrency), or remove the sort with a matching index | [indexes.md](../schema/indexes.md) |
| Dead rows keep a table slow | Tune autovacuum for the table | [maintenance.md](maintenance.md) |

## Keyset pagination

`OFFSET n` reads and discards n rows. Page from the last seen key instead, with a unique tiebreaker.

```sql
CREATE INDEX idx_orders_created_at_order_id
	ON sales.orders (created_at DESC, order_id DESC);

SELECT o.order_id, o.created_at, o.total_amount
FROM sales.orders AS o
WHERE (o.created_at, o.order_id) < ($1, $2)
ORDER BY o.created_at DESC, o.order_id DESC
LIMIT 50;
```

- First page: omit the `WHERE`. Next page: pass the last row's `created_at` and `order_id`.
- The sort key must be unique as a whole; without `order_id` ties skip or repeat rows.
- Keyset paging cannot jump to page N; that is the trade-off.

## Statistics and the planner

| Tool | Use |
|---|---|
| `ANALYZE sales.orders;` | Refresh planner statistics; run after bulk loads and big deletes |
| `ALTER TABLE sales.orders ALTER COLUMN status SET STATISTICS 500;` | Per-column sample size (default from `default_statistics_target`, 100); then `ANALYZE` |
| `CREATE STATISTICS` | Extended statistics for correlated columns or an expression |

```sql
CREATE STATISTICS sales.stx_orders_city_zip (dependencies, ndistinct, mcv)
	ON city, zip_code FROM sales.orders;
ANALYZE sales.orders;
```

- Kinds: `ndistinct` (group-by counts), `dependencies` (functional dependency, one column implies another), `mcv`
  (most common value combinations). Omit the kind list to build all of them.
- A single expression can have statistics: `CREATE STATISTICS sales.stx_orders_month ON (date_trunc('month',
  created_at)) FROM sales.orders;`. This avoids the write cost of an expression index when only estimates are wrong.
- Extended statistics are not used by the planner for join selectivity.
- Since 18, `VACUUM` and `ANALYZE` on an inheritance parent also process its children; `ONLY` restores the old
  behavior and lets either command process a partitioned table without its partitions.
- Autovacuum never analyzes a partitioned parent itself (only the partitions), so run `ANALYZE` on the parent by hand
  after large changes.

## Collecting information for a slow query

Before asking for help or opening a performance ticket, gather (from the wiki's slow-query checklist):

| Item | How |
|---|---|
| Exact server version and OS | `SELECT version();` |
| Schema of every table, view and index in the query | `\d sales.orders` in psql |
| Table size and flags | `SELECT relname, relpages, reltuples, relallvisible, relkind, reloptions, pg_table_size(oid) FROM pg_class WHERE oid = 'sales.orders'::regclass;` |
| Table behavior | Many `UPDATE`/`DELETE`s, fast growth, many indexes, triggers, large objects, many NULLs |
| The plan | `EXPLAIN (ANALYZE, BUFFERS, SETTINGS)`; `SET track_io_timing = on;` first for I/O times; if the query never finishes, say so instead of running it |
| History | Always slow, or slower over time; any older plan; what changed besides data volume |
| Maintenance | Is autovacuum running and with which settings; last vacuum and analyze (`pg_stat_user_tables`) |
| Non-default settings | Every changed GUC (`pg_settings WHERE source <> 'default'`), not the whole config file |
| Hardware | CPU, RAM, storage type; where the WAL and temp files live |

Logging that finds slow statements without a profiler: `log_min_duration_statement` (milliseconds; `0` logs every
statement), `log_lock_waits = on`, `log_temp_files = 0` (every spill), `log_checkpoints = on`,
`log_autovacuum_min_duration`, `pg_stat_statements` and `auto_explain` (see
[contrib-modules.md](../extensions/contrib-modules.md)). Plan visualizers that help read big plans: explain.dalibo.com
and explain.depesz.com. Save plans over time to see how they change as data grows.

## Finding slow and wasteful objects

`pg_stat_statements` needs `shared_preload_libraries = 'pg_stat_statements'` (restart), `compute_query_id` set to
`auto` or `on`, and `CREATE EXTENSION pg_stat_statements;` in each database.

```sql
SELECT s.queryid,
	s.calls,
	round(s.total_exec_time::NUMERIC, 1) AS total_ms,
	round(s.mean_exec_time::NUMERIC, 2) AS mean_ms,
	s.rows,
	s.shared_blks_hit,
	s.shared_blks_read,
	left(s.query, 80) AS query
FROM pg_stat_statements AS s
ORDER BY s.total_exec_time DESC
LIMIT 20;
```

- Columns: `total_exec_time`, `mean_exec_time`, `calls`, `rows`, `shared_blks_hit`, `shared_blks_read`, `temp_blks_*`,
  `wal_bytes`. The pre-13 names `total_time` and `mean_time` do not exist; planning time is `total_plan_time` and is
  collected only with `pg_stat_statements.track_planning = on`.
- Since 17 the I/O timings are `shared_blk_read_time` and `shared_blk_write_time` (formerly `blk_read_time`,
  `blk_write_time`); they fill only when `track_io_timing = on`. Update dashboards and queries written for 16.
- `pg_stat_statements_reset()` takes `(userid, dbid, queryid, minmax_only)`, all optional; it is superuser only unless
  granted.

I/O by backend type and object (`pg_stat_io`, since 16): columns `backend_type`, `object`, `context`, `reads`,
`writes`, `hits`, `evictions`, `reuses`, `fsyncs`; the time columns fill with `track_io_timing`. Use it to see whether
reads come from client backends, autovacuum or the checkpointer.

```sql
SELECT i.backend_type, i.object, i.context, i.reads, i.writes, i.hits, i.evictions
FROM pg_stat_io AS i
WHERE i.reads > 0 OR i.writes > 0
ORDER BY i.reads DESC;
```

Unused indexes (check on every replica too, and keep unique and constraint indexes):

```sql
SELECT s.schemaname, s.relname, s.indexrelname, s.idx_scan,
	pg_size_pretty(pg_relation_size(s.indexrelid)) AS index_size
FROM pg_stat_user_indexes AS s
JOIN pg_index AS i ON i.indexrelid = s.indexrelid
WHERE s.idx_scan = 0
	AND NOT i.indisunique
	AND NOT i.indisprimary
ORDER BY pg_relation_size(s.indexrelid) DESC;
```

Counters reset with `pg_stat_reset()` and after a crash; look at `stats_reset` in `pg_stat_database` before trusting a
zero.

Duplicate indexes (same table, operator classes, columns, expressions and predicate; from the wiki's index maintenance
page). It finds exact duplicates only, not prefix-redundant pairs such as `(a)` and `(a, b)`; check which index backs a
constraint before dropping either:

```sql
SELECT pg_size_pretty(sum(pg_relation_size(sub.idx))::BIGINT) AS size,
	(array_agg(sub.idx))[1] AS idx1,
	(array_agg(sub.idx))[2] AS idx2
FROM (
	SELECT i.indexrelid::regclass AS idx,
		i.indrelid::TEXT || E'\n' || i.indclass::TEXT || E'\n' || i.indkey::TEXT || E'\n'
			|| coalesce(i.indexprs::TEXT, '') || E'\n' || coalesce(i.indpred::TEXT, '') AS key
	FROM pg_index AS i
) AS sub
GROUP BY sub.key
HAVING count(*) > 1
ORDER BY sum(pg_relation_size(sub.idx)) DESC;
```

Every extra index slows every write to the table; remove unused and duplicate ones only after checking all nodes.

Table and index sizes:

```sql
SELECT c.relname,
	pg_size_pretty(pg_table_size(c.oid)) AS table_size,
	pg_size_pretty(pg_indexes_size(c.oid)) AS indexes_size,
	pg_size_pretty(pg_total_relation_size(c.oid)) AS total_size
FROM pg_class AS c
WHERE c.relnamespace = to_regnamespace('sales')
	AND c.relkind IN ('r', 'p')
ORDER BY pg_total_relation_size(c.oid) DESC;
```

Sessions (`pg_stat_activity`): `state` is `active`, `idle`, `idle in transaction`, `idle in transaction (aborted)`,
`fastpath function call` or `disabled`; `wait_event_type` and `wait_event` say what an active backend waits for.

```sql
SELECT a.pid, a.usename, a.state, a.wait_event_type, a.wait_event,
	now() - a.xact_start AS xact_age,
	left(a.query, 80) AS query
FROM pg_stat_activity AS a
WHERE a.state <> 'idle'
	AND a.pid <> pg_backend_pid()
ORDER BY a.xact_start;
```

- Long `idle in transaction` sessions hold locks and pin `backend_xmin`, which stops vacuum from removing dead rows.
  Set `idle_in_transaction_session_timeout` for application roles.
- More views: [catalogs-views.md](../builtins/catalogs-views.md); lock waits: [concurrency-locking.md](../sql/concurrency-locking.md).

## Memory and I/O settings

| Setting | Default | Notes |
|---|---|---|
| `shared_buffers` | 128MB | About 25% of RAM on a dedicated server; start only |
| `work_mem` | 4MB | Per sort or hash node per query, not per connection; raise per role or `SET LOCAL` for a reporting transaction |
| `hash_mem_multiplier` | 2.0 | Hash limit is `work_mem * hash_mem_multiplier` (default raised to 2.0 in 15) |
| `maintenance_work_mem` | 64MB | `CREATE INDEX`, `VACUUM`; autovacuum uses `autovacuum_work_mem` (default -1, meaning this value) per worker |
| `effective_cache_size` | 4GB | Planner hint only; set to the memory available for caching |
| `random_page_cost` | 4.0 | Lower toward 1.1 on SSD storage when plans prefer scans wrongly |
| `default_statistics_target` | 100 | Sample size; override per column |
| `io_method` (since 18) | `worker` | `worker`, `io_uring` (needs a liburing build) or `sync`; start only. 19 replaces `io_workers` with `io_min_workers`, `io_max_workers`, `io_worker_idle_timeout`, `io_worker_launch_interval` |
| `effective_io_concurrency` | 16 (since 18) | Prefetch depth; was 1 before 18 |
| `jit` | off (since 19) | Enabled by default before 19; turn it on only for long analytical queries |
| `temp_file_limit` | -1 | Cap on temp files per process |

- Total memory use is roughly `connections * (work_mem * nodes)`; do not raise `work_mem` globally to fix one query.
- Starting points from the wiki tuning guide (an old page, last edited 2021; the defaults above come from the current
  docs): `shared_buffers` about a quarter of RAM and rarely better above 40%; `effective_cache_size` one half of RAM
  as a conservative value and three quarters as an aggressive one (reload only); `maintenance_work_mem` can be set
  well above `work_mem`; `random_page_cost` is the last knob to touch, after autovacuum, statistics and memory;
  "a few hundred" connections is the practical ceiling without a pooler.
- Detect spills with `log_temp_files` or `EXPLAIN (ANALYZE, BUFFERS)` before raising `work_mem`.
- Before 19, JIT often slowed short queries; check `JIT:` lines in the plan and `SET jit = off`.
- Change a setting for one query with `SET LOCAL` inside a transaction, not in `postgresql.conf`.

## Connection pooling

Many short-lived connections cost memory and fork time; a pooler in front of the server fixes that without touching
queries. See [pgbouncer.md](../libs/pgbouncer/pgbouncer.md) for modes, session-state caveats and prepared statements.

## Optimization report format

Every optimization answer uses these headings, in order:

| Section | Content |
|---|---|
| Original query | The query as given, unchanged |
| Plan before (measured) | `EXPLAIN (ANALYZE, BUFFERS)` output, trimmed to the key nodes, with data volume noted |
| Issues | Each problem tied to a plan line (for example "Seq Scan, 98% rows removed by filter") |
| Change | The new query and or DDL, runnable |
| Plan after (measured) | The same `EXPLAIN (ANALYZE, BUFFERS)` on the same data |
| Indexes added | Each index with its columns, type, predicate and write-cost remark |
| Measured effect | Execution time and buffer counts before and after; "not measured" if no run was possible |

If no database was available to run `EXPLAIN ANALYZE`, say so in "Plan before" and present reasoning as expected, not
measured, and give no figures.

## Sources

- https://www.postgresql.org/docs/19/sql-explain.html
- https://www.postgresql.org/docs/19/using-explain.html
- https://www.postgresql.org/docs/19/pgstatstatements.html
- https://www.postgresql.org/docs/19/monitoring-stats.html
- https://www.postgresql.org/docs/19/runtime-config-resource.html
- https://www.postgresql.org/docs/19/runtime-config-query.html
- https://www.postgresql.org/docs/19/sql-createstatistics.html
- https://www.postgresql.org/docs/release/18.0/
- https://wiki.postgresql.org/wiki/Slow_Query_Questions
- https://wiki.postgresql.org/wiki/Using_EXPLAIN
- https://wiki.postgresql.org/wiki/Tuning_Your_PostgreSQL_Server
- https://wiki.postgresql.org/wiki/Introduction_to_VACUUM,_ANALYZE,_EXPLAIN,_and_COUNT
- https://www.postgresql.org/docs/release/19.0/
- https://wiki.postgresql.org/wiki/Performance_Optimization
- https://wiki.postgresql.org/wiki/Logging_Difficult_Queries
- https://wiki.postgresql.org/wiki/Index_Maintenance
- https://wiki.postgresql.org/wiki/Don%27t_Do_This

Verified against PostgreSQL 19.0 on 2026-12-06.
