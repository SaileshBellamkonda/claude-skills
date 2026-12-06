# Maintenance: vacuum, bloat, reindex

Tuning autovacuum, preventing transaction ID wraparound, measuring and removing bloat, rebuilding tables and indexes, and the monitoring views for all of it; open it when a table grows, vacuum lags or a rebuild is needed.

Applies to: PostgreSQL 15 to 19 (current to 19.0)

## Contents

- [Rules](#rules)
- [Autovacuum thresholds](#autovacuum-thresholds)
- [Per-table settings](#per-table-settings)
- [Autovacuum changes by version](#autovacuum-changes-by-version)
- [Wraparound](#wraparound)
- [Why vacuum cannot clean](#why-vacuum-cannot-clean)
- [Bloat](#bloat)
- [Rebuilding tables](#rebuilding-tables)
- [REINDEX](#reindex)
- [ANALYZE and bulk loads](#analyze-and-bulk-loads)
- [Manual VACUUM](#manual-vacuum)
- [Monitoring](#monitoring)
- [Sources](#sources)

## Rules

- Leave autovacuum on. Tune it per table; never disable it globally or per table to "speed up" a load (disable it only
  for a bounded window and re-enable it).
- Plain `VACUUM` is the maintenance tool. `VACUUM FULL` and `CLUSTER` hold `ACCESS EXCLUSIVE` and need free space equal
  to the table; avoid them on live tables.
- Fix the cause of bloat (long transactions, abandoned slots, a too-lazy autovacuum), not only the symptom.
- Run `ANALYZE` after bulk loads and large deletes.

## Autovacuum thresholds

A table is vacuumed when the dead tuples since the last vacuum exceed:

```text
vacuum threshold  = Minimum(autovacuum_vacuum_max_threshold,
                            autovacuum_vacuum_threshold + autovacuum_vacuum_scale_factor * reltuples)
insert threshold  = autovacuum_vacuum_insert_threshold
                    + autovacuum_vacuum_insert_scale_factor * reltuples * (fraction of the table not frozen)
analyze threshold = autovacuum_analyze_threshold + autovacuum_analyze_scale_factor * reltuples
```

| Setting | Default | Notes |
|---|---|---|
| `autovacuum` | on | Needs `track_counts` |
| `autovacuum_naptime` | 1min | Launcher wake-up per database |
| `autovacuum_max_workers` | 3 | Raise on many busy tables; each worker may use `autovacuum_work_mem` (default: `maintenance_work_mem`) |
| `autovacuum_vacuum_threshold` / `scale_factor` | 50 / 0.2 | 20% dead rows: far too lazy for a 100-million-row table |
| `autovacuum_vacuum_max_threshold` (since 18) | 100000000 | Caps the dead-tuple trigger; `-1` disables the cap |
| `autovacuum_vacuum_insert_threshold` / `scale_factor` | 1000 / 0.2 | Insert-triggered vacuum (since 13) freezes and sets visibility bits on append-only tables; `-1` disables |
| `autovacuum_analyze_threshold` / `scale_factor` | 50 / 0.1 | |
| `autovacuum_vacuum_cost_delay` / `_cost_limit` | 2ms / -1 (uses `vacuum_cost_limit`, 200) | Throttle; raise the limit if vacuum cannot keep up |
| `autovacuum_freeze_max_age` | 200 million | Forces an anti-wraparound vacuum; start only |

- Autovacuum does not process partitioned parents, only their partitions; analyze the parent by hand.
- A manual `VACUUM` has no cost delay by default (`vacuum_cost_delay = 0`).
- `log_autovacuum_min_duration` defaults to 10 minutes since 15; set it to `0` temporarily to see every run. Since 19
  it logs vacuum only; analyze has its own `log_autoanalyze_min_duration` (since 19).

## Per-table settings

Large and hot tables need their own triggers. Storage parameters override the globals and take only a
`SHARE UPDATE EXCLUSIVE` lock.

```sql
ALTER TABLE sales.orders SET (
	autovacuum_vacuum_scale_factor = 0.02,
	autovacuum_vacuum_threshold = 1000,
	autovacuum_analyze_scale_factor = 0.01,
	autovacuum_vacuum_cost_limit = 1000
);

-- Append-only table: rely on insert-triggered vacuum, skip the dead-tuple trigger
ALTER TABLE audit.event_log SET (autovacuum_vacuum_insert_scale_factor = 0.05);

-- Remove an override
ALTER TABLE sales.orders RESET (autovacuum_vacuum_scale_factor);
```

- A per-table `autovacuum_freeze_max_age` larger than the server value is ignored; per-table
  `autovacuum_freeze_min_age` above half of `autovacuum_freeze_max_age` is ignored.
- Check overrides in `pg_class.reloptions`.

## Autovacuum changes by version

| Change | Version |
|---|---|
| Insert-triggered autovacuum (`autovacuum_vacuum_insert_*`) | 13 |
| `log_autovacuum_min_duration` default 10 min | 15 |
| `vacuum_buffer_usage_limit` and `BUFFER_USAGE_LIMIT` option | since 16 |
| Vacuum no longer capped at 1GB of dead-tuple memory; new memory structure; `pg_stat_progress_vacuum` columns `max_dead_tuple_bytes`, `num_dead_item_ids`, `indexes_total`, `indexes_processed`; default `vacuum_buffer_usage_limit` 2MB | since 17 |
| `autovacuum_vacuum_max_threshold`; `autovacuum_worker_slots` (change `autovacuum_max_workers` without restart, up to the slots); eager freezing of all-visible pages (`vacuum_max_eager_freeze_failure_rate`, default 0.03); `vacuum_truncate` GUC; `total_vacuum_time`, `total_autovacuum_time`, `total_analyze_time`, `total_autoanalyze_time` in `pg_stat_all_tables`; `VACUUM (ONLY)`; `pg_signal_autovacuum_worker` role | since 18 |
| Parallel autovacuum: `autovacuum_max_parallel_workers` (default 0, so off until set) and the `autovacuum_parallel_workers` storage parameter (-1 default, 0 disables) | since 19 |
| Autovacuum table ordering by score (`autovacuum_freeze_score_weight`, `autovacuum_multixact_freeze_score_weight`, `autovacuum_vacuum_score_weight`, `autovacuum_vacuum_insert_score_weight`, `autovacuum_analyze_score_weight`, all 1.0); view `pg_stat_autovacuum_scores`; set all five to 0.0 for the old order | since 19 |
| Parallel vacuum leader and workers share the cost-based delay limit (a parallel `VACUUM` with a delay can be slower) | since 19 |
| `pg_stat_progress_vacuum` and `pg_stat_progress_analyze` gain `started_by`; `pg_stat_progress_vacuum` gains `mode` | since 19 |

Parallel autovacuum (since 19) needs a table with at least 2 indexes larger than `min_parallel_index_scan_size`, one
worker per index, capped by `autovacuum_max_parallel_workers` and `max_parallel_workers`. Manual `VACUUM (PARALLEL n)`
(available long before 19) is capped by `max_parallel_maintenance_workers` and cannot be combined with `FULL`.

## Wraparound

Transaction IDs are 32-bit; a table whose oldest unfrozen XID nears 2 billion forces the server to stop writing.

| Setting | Default | Role |
|---|---|---|
| `vacuum_freeze_min_age` | 50 million | Row age at which vacuum freezes it |
| `vacuum_freeze_table_age` | 150 million | Table age that makes a manual vacuum scan the whole table |
| `autovacuum_freeze_max_age` | 200 million | Table age that forces an anti-wraparound autovacuum even with autovacuum tuning off |
| `vacuum_failsafe_age` | 1.6 billion | Vacuum skips index cleanup and throttling to finish fast |
| `autovacuum_multixact_freeze_max_age` | 400 million | Same for multixact IDs |

- The server warns when fewer than 100 million transactions remain (since 19; it was 40 million) and refuses new
  transaction IDs when about 3 million remain.
- Anti-wraparound autovacuums are not interrupted by conflicting lock requests; a `DDL` statement queued behind one
  waits. Keep tables young with per-table settings instead of waiting for the forced run.

```sql
SELECT d.datname, age(d.datfrozenxid) AS xid_age, mxid_age(d.datminmxid) AS mxid_age
FROM pg_database AS d
ORDER BY age(d.datfrozenxid) DESC;

SELECT c.oid::regclass AS relation, age(c.relfrozenxid) AS xid_age
FROM pg_class AS c
WHERE c.relkind IN ('r', 'm', 't')
ORDER BY age(c.relfrozenxid) DESC
LIMIT 20;
```

Alert when `xid_age` stays above `autovacuum_freeze_max_age` after an autovacuum should have finished, or keeps growing
between samples (see the next section for the usual cause).

## Why vacuum cannot clean

Vacuum only removes rows no snapshot can still see. Find what holds the horizon back:

```sql
-- Old transactions
SELECT a.pid, a.state, a.xact_start, a.backend_xmin, left(a.query, 60) AS query
FROM pg_stat_activity AS a
WHERE a.backend_xmin IS NOT NULL
ORDER BY age(a.backend_xmin) DESC
LIMIT 10;

-- Replication slots (abandoned slots keep xmin and WAL)
SELECT s.slot_name, s.slot_type, s.active, s.xmin, s.catalog_xmin, s.restart_lsn
FROM pg_replication_slots AS s;

-- Forgotten prepared transactions
SELECT p.gid, p.prepared, p.owner FROM pg_prepared_xacts AS p;
```

Also `hot_standby_feedback = on` on a standby with a long query holds the primary's horizon. Fixes: end the session,
set `idle_in_transaction_session_timeout` and `transaction_timeout` (since 17), drop abandoned slots, `ROLLBACK
PREPARED`.

## Bloat

- Estimate with the `pgstattuple` extension (see [contrib-modules.md](../extensions/contrib-modules.md)):
  `pgstattuple('sales.orders'::regclass)` reads the whole table (live, dead, free space); `pgstattuple_approx()` is
  faster and skips all-visible pages; `pgstatindex('sales.idx_orders_created_at'::regclass)` reports B-tree
  `avg_leaf_density` and `leaf_fragmentation`. By default only superusers and `pg_stat_scan_tables` members may call
  them.
- A high `n_dead_tup` with a recent `last_autovacuum` means vacuum runs but cannot remove the rows (previous section).
- Plain vacuum makes free space reusable but returns it to the OS only for empty pages at the end of the table
  (`TRUNCATE` option; `vacuum_truncate` since 18). Shrinking a table needs a rewrite (next section).
- A `fillfactor` below 100 on update-heavy tables leaves room for HOT updates and reduces bloat.

## Rebuilding tables

| Method | Lock | Notes |
|---|---|---|
| `VACUUM (FULL)` | `ACCESS EXCLUSIVE` for the whole run | Marked deprecated in the 19 docs (behaves like `REPACK` without `USING INDEX`); needs disk space for a full copy |
| `CLUSTER sales.orders USING idx_orders_created_at;` | `ACCESS EXCLUSIVE` | Rewrites in index order; the 19 docs define it as `REPACK ... USING INDEX` |
| `REPACK` (since 19) | `ACCESS EXCLUSIVE` | Replaces both of the above |
| `REPACK (CONCURRENTLY)` (since 19) | `SHARE UPDATE EXCLUSIVE`, `ACCESS EXCLUSIVE` only for the final swap | Uses logical decoding |
| `pg_repack` extension | brief locks | Works before 19 and covers tables `REPACK CONCURRENTLY` rejects; see [pg_repack.md](../libs/pg_repack/pg_repack.md) |

```sql
-- Since 19
REPACK (VERBOSE) sales.orders;                                    -- like VACUUM FULL
REPACK sales.orders USING INDEX idx_orders_created_at;            -- like CLUSTER
REPACK (CONCURRENTLY) sales.orders;                               -- online
REPACK (CONCURRENTLY, ANALYZE) sales.orders;                      -- ANALYZE only for one non-partitioned table
```

Synopsis: `REPACK [ ( option [, ...] ) ] [ table_name [ ( column_name [, ...] ) ] [ USING INDEX [ index_name ] ] ]` and
`REPACK [ ( option [, ...] ) ] USING INDEX`; options `VERBOSE`, `ANALYZE`, `CONCURRENTLY`. It needs the `MAINTAIN`
privilege (since 17); without a table name it processes every table the caller may maintain.

When a rewrite is justified (from the wiki's `VACUUM FULL` page): most of the table was deleted, space must go back to
the OS, or earlier under-tuned autovacuum left real bloat. It is not routine maintenance: the table is locked for the
whole run, the rewrite is slow and I/O heavy, it produces a lot of WAL (load on streaming replicas), and freed space is
often reused soon anyway. Cheaper alternatives:

- Tune autovacuum for the table so bloat does not return; set `fillfactor` below 100 for update-heavy tables.
- Replace `DELETE FROM t;` followed by `VACUUM FULL` with `TRUNCATE` (read its caveats first).
- Index the referencing columns of a foreign key before big deletes on the parent.
- Rebuild one bloated index without `REINDEX`: `CREATE INDEX CONCURRENTLY` a copy, `ALTER INDEX ... RENAME`, then
  `DROP INDEX CONCURRENTLY` the old one (an index backing a primary key or constraint cannot simply be dropped; use
  `REINDEX INDEX CONCURRENTLY`).

`REPACK (CONCURRENTLY)` limits:

- Not for materialized views, `UNLOGGED` tables, partitioned tables, system or TOAST tables, tables whose access method
  is not `heap`, or tables with `user_catalog_table`.
- Needs a primary key or an index-based replica identity, `max_repack_replication_slots` free, and no enclosing
  transaction block.
- Not MVCC-safe; fails if more than about 104 million rows are changed concurrently; refuses a table with an invalid
  index.
- Needs free disk for a copy of the table and its indexes; it counts as one long transaction, so do not use it to fight
  wraparound (use `VACUUM`).
- Progress: `pg_stat_progress_repack` (since 19), which also reports `CLUSTER` and `VACUUM FULL`.

## REINDEX

- `REINDEX INDEX CONCURRENTLY sales.idx_orders_created_at;` rebuilds online with `SHARE UPDATE EXCLUSIVE` and can run
  only outside a transaction block. Table, schema and database forms also take `CONCURRENTLY`; `REINDEX SYSTEM` does
  not.
- A failed run leaves an invalid index named `<index>_ccnew` (or `_ccold`); drop it (`DROP INDEX CONCURRENTLY
  sales.idx_orders_created_at_ccnew;`) and retry. Only `REINDEX INDEX` can rebuild an index already invalid.
- Indexes backing exclusion constraints cannot be rebuilt concurrently.
- Plain `REINDEX` locks out writes (and reads that would use the index); use it only in a maintenance window.
- After a collation or ICU library change, reindex every index on text columns. After `pg_upgrade` to 19, reindex
  indexes that use full text search or `pg_trgm`, and recompute stored `tsvector` values (they use the database locale
  provider since 19).
- Since 17 maintenance commands (`ANALYZE`, `CREATE INDEX`, `REINDEX`, `VACUUM`, `CLUSTER`, `REFRESH MATERIALIZED
  VIEW`) run with a safe `search_path`: a function used by an expression index or materialized view that refers to
  objects outside `pg_catalog` must schema-qualify them or `SET search_path` on the function, or the rebuild fails.
- `REINDEX ... (TABLESPACE ts)` and `(VERBOSE)` are available; `REINDEX DATABASE` skips system catalogs since 16.

## ANALYZE and bulk loads

- After `COPY` or a large `INSERT ... SELECT` into an existing table, run `ANALYZE sales.orders;` (autovacuum will, but
  later). After loading a new table, also consider `VACUUM (FREEZE, ANALYZE)` once so later anti-wraparound work does
  not rewrite it.
- `COPY ... (FREEZE)` into a table created or truncated in the same transaction skips freezing later.
- Bulk-load checklist (wiki): follow the manual's "Populating a Database" chapter; turn autovacuum off only for the
  load window and re-enable it; relax `synchronous_commit` if durability of the load itself is not needed;
  `fsync = off` is acceptable only for a throwaway first load (a crash means starting over, and the cluster must be
  re-initialized); afterwards run `ANALYZE`, and optionally `VACUUM` to set hint bits.
- Index bloat from sparse deletes is the usual reason to `REINDEX`; the wiki's duplicate-index and size queries are in
  [performance-explain.md](performance-explain.md#finding-slow-and-wasteful-objects).
- `ANALYZE` takes `SHARE UPDATE EXCLUSIVE`; `ANALYZE (VERBOSE)` shows sample sizes.
- Statistics survive `pg_upgrade` since 18 except extended statistics; see
  [backup-upgrade-replication.md](backup-upgrade-replication.md#major-upgrade-pg_upgrade).

## Manual VACUUM

```sql
VACUUM (VERBOSE, ANALYZE) sales.orders;
VACUUM (SKIP_LOCKED, INDEX_CLEANUP OFF) sales.orders;         -- emergency, wraparound is close
VACUUM (PARALLEL 4) sales.orders;                             -- index vacuum in parallel workers
VACUUM (BUFFER_USAGE_LIMIT '256MB') sales.orders;             -- since 16
VACUUM (ONLY) sales.parent_table;                             -- since 18, without children
```

Options: `FREEZE`, `VERBOSE`, `ANALYZE`, `DISABLE_PAGE_SKIPPING`, `SKIP_LOCKED`, `INDEX_CLEANUP { AUTO | ON | OFF }`,
`PROCESS_MAIN`, `PROCESS_TOAST`, `TRUNCATE`, `PARALLEL n`, `SKIP_DATABASE_STATS`, `ONLY_DATABASE_STATS`,
`BUFFER_USAGE_LIMIT size` (128kB to 16GB), `FULL`. `VACUUM` cannot run inside a transaction block and needs `MAINTAIN`
on the table (since 17; before 17 ownership).

## Monitoring

```sql
SELECT s.relname, s.n_live_tup, s.n_dead_tup,
	round(100.0 * s.n_dead_tup / NULLIF(s.n_live_tup + s.n_dead_tup, 0), 1) AS dead_pct,
	s.last_autovacuum, s.last_autoanalyze, s.autovacuum_count
FROM pg_stat_user_tables AS s
ORDER BY s.n_dead_tup DESC
LIMIT 20;
```

| View | Use |
|---|---|
| `pg_stat_user_tables` | `n_live_tup`, `n_dead_tup`, `n_mod_since_analyze`, `n_ins_since_vacuum`, `last_vacuum`, `last_autovacuum`, `last_analyze`, `last_autoanalyze`, counts |
| `pg_stat_progress_vacuum` | Running vacuum phase and heap blocks scanned (autovacuum workers included) |
| `pg_stat_progress_create_index` | `CREATE INDEX` and `REINDEX` |
| `pg_stat_progress_analyze` | Running `ANALYZE` |
| `pg_stat_progress_repack` (since 19) | `REPACK`, `CLUSTER`, `VACUUM FULL` |
| `pg_stat_progress_cluster` | Backward-compatibility view for `CLUSTER` and `VACUUM FULL` |
| `pg_stat_autovacuum_scores` (since 19) | Per-table autovacuum score and ordering |
| `pg_stat_activity` where `backend_type = 'autovacuum worker'` | Which tables workers are on; `query` shows `autovacuum: VACUUM ... (to prevent wraparound)` |

Related: sizes and activity queries in [performance-explain.md](performance-explain.md); locks taken by each command in
[concurrency-locking.md](../sql/concurrency-locking.md); partitions and `DETACH ... CONCURRENTLY` in
[partitioning.md](../schema/partitioning.md).

## Sources

- https://www.postgresql.org/docs/19/routine-vacuuming.html
- https://www.postgresql.org/docs/19/sql-vacuum.html
- https://www.postgresql.org/docs/19/sql-repack.html
- https://www.postgresql.org/docs/19/sql-cluster.html
- https://www.postgresql.org/docs/19/sql-reindex.html
- https://www.postgresql.org/docs/19/runtime-config-vacuum.html
- https://www.postgresql.org/docs/19/pgstattuple.html
- https://www.postgresql.org/docs/19/progress-reporting.html
- https://www.postgresql.org/docs/19/sql-createtable.html
- https://www.postgresql.org/docs/19/populate.html
- https://wiki.postgresql.org/wiki/VACUUM_FULL
- https://wiki.postgresql.org/wiki/Bulk_Loading_and_Restores
- https://www.postgresql.org/docs/release/17.0/
- https://www.postgresql.org/docs/release/18.0/
- https://www.postgresql.org/docs/release/19.0/
- https://wiki.postgresql.org/wiki/Performance_Optimization
- https://wiki.postgresql.org/wiki/Index_Maintenance
- https://wiki.postgresql.org/wiki/Introduction_to_VACUUM,_ANALYZE,_EXPLAIN,_and_COUNT

Verified against PostgreSQL 19.0 on 2026-12-06.
