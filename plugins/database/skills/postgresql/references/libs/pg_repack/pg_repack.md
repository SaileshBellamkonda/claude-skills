# pg_repack

Online table and index rebuilds with the pg_repack extension, and the core `REPACK (CONCURRENTLY)` command that arrived in PostgreSQL 19: when to use which.

Applies to: pg_repack 1.5.3 on PostgreSQL 15 to 19; core REPACK on PostgreSQL 19

## Contents

- [What it is and when to choose it](#what-it-is-and-when-to-choose-it)
- [Choose: REPACK, pg_repack or VACUUM FULL](#choose-repack-pg_repack-or-vacuum-full)
- [Requirements](#requirements)
- [Install](#install)
- [Command line](#command-line)
- [How it works and what it locks](#how-it-works-and-what-it-locks)
- [Core REPACK in PostgreSQL 19](#core-repack-in-postgresql-19)
- [Gotchas](#gotchas)
- [Sources](#sources)

## What it is and when to choose it

pg_repack removes table and index bloat while the table stays readable and writable, and can restore physical order by an
index or columns. It is a separate extension plus a client program (`pg_repack`). It replaces `VACUUM FULL` and `CLUSTER`
for tables that cannot take a long `ACCESS EXCLUSIVE` lock. Plain `VACUUM` and a sane autovacuum come first; repack only
when bloat is measured (see [maintenance.md](../../operations/maintenance.md)).

On PostgreSQL 19 the server has its own `REPACK` command with a `CONCURRENTLY` option. On 15 to 18 pg_repack is the
online option.

## Choose: REPACK, pg_repack or VACUUM FULL

| Option | Choose when | Avoid when |
|---|---|---|
| `REPACK (CONCURRENTLY)` (since 19) | server is 19; table is a plain logged heap table with a primary key or index-based replica identity; no extension install wanted | table is partitioned, unlogged, non-heap or a catalog; table has neither primary key nor replica identity; you need MVCC-safe snapshots for long-running readers during the run |
| `pg_repack` | server is 15 to 18 (or 19 where core REPACK does not fit); table needs online rebuild; table has a primary key or a unique index on NOT NULL columns | server is 19 and core REPACK fits (one less extension and binary to keep in step); table is a temp table or clusters on a GiST index |
| `VACUUM FULL` or `REPACK` without `CONCURRENTLY` | maintenance window exists; the table is small; the whole table is blocked anyway | the table serves traffic: `ACCESS EXCLUSIVE` is held for the whole rewrite |

## Requirements

- Superuser, or the owner of the table and indexes with `--no-superuser-check` (`-k`); non-superuser use since 1.5.2.
- Target table has a PRIMARY KEY or a UNIQUE index on NOT NULL columns; otherwise the error is
  `relation "<table>" must have a primary key or not-null unique keys`.
- Free disk of about twice the size of the target table plus its indexes (1 GB of table and indexes needs 2 GB extra).
- The extension is installed in each target database and its version equals the client binary version.
- Supported PostgreSQL per the published docs: 9.5 to 18; the master docs also list 19. The PGDG repository ships
  `postgresql-19-repack` 1.5.3, and it rebuilds a keyed table on 19.0 (checked 2026-12-06). On 19, prefer core `REPACK`
  where it fits.
- Not repacked: temp tables, unlogged tables; no clustering by GiST indexes.

## Install

```sql
CREATE EXTENSION pg_repack;
```

Install the package for the server major, run the same pg_repack version as client and server extension. A mismatch fails
with `program 'pg_repack V1' does not match database library 'pg_repack V2'` or
`extension 'pg_repack V1' required, found 'pg_repack V2'`; after upgrading the package run `DROP EXTENSION pg_repack;` then
`CREATE EXTENSION pg_repack;` in each database. If the extension is missing the client reports it is not installed.

## Command line

Synopsis: `pg_repack [OPTION]... [DBNAME]`. Examples use placeholders; connection options mirror libpq (`-h -p -U -d -w -W`).

```bash
pg_repack -d contoso_sales -t sales.orders                     # full table, online
pg_repack -d contoso_sales -t sales.orders --only-indexes      # indexes of one table
pg_repack -d contoso_sales -i sales.idx_orders_created_at      # one index
pg_repack -d contoso_sales -t sales.orders -o created_at       # order by columns
pg_repack -d contoso_sales --dry-run -t sales.orders           # list what would happen
```

Short options that are easy to swap:

| Long | Short | Meaning |
|---|---|---|
| `--table` | `-t` | table (repeatable); omit for all eligible tables in the database |
| `--parent-table` | `-I` | table and its inheritors or partitions |
| `--schema` | `-c` | tables in a schema |
| `--index` | `-i` | one index (repeatable) |
| `--only-indexes` | `-x` | indexes of the tables given by `-t` or `-I` |
| `--order-by` | `-o` | online `CLUSTER` by the given columns |
| `--no-order` | `-n` | `VACUUM FULL` style pack, no ordering |
| `--tablespace` | `-s` | move table to a tablespace |
| `--moveidx` | `-S` | also move the indexes to the `-s` tablespace |
| `--jobs` | `-j` | extra connections to rebuild indexes in parallel (full-table repack only) |
| `--wait-timeout` | `-T` | seconds to wait for the exclusive locks (default 60) |
| `--no-kill-backend` | `-D` | skip the table instead of cancelling conflicting queries after the timeout |
| `--no-analyze` | `-Z` | skip the `ANALYZE` after a full repack |
| `--no-superuser-check` | `-k` | allow non-superuser owner |
| `--dry-run` | `-N` | print the plan only |
| `--switch-threshold` | none | switch tables when this many rows remain in the log table (write-heavy tables that never catch up; 1.5.0+) |
| `--apply-count` | none | rows applied per transaction during replay (1.5.1+) |
| `--exclude-extension` | `-C` | skip tables owned by an extension |
| `--no-error-on-invalid-index` | none | repack even when an invalid index exists; refusing is the default since 1.5.2 |

`--error-on-invalid-index` is deprecated because it is now the default.

## How it works and what it locks

Full table: create a log table, add a trigger on the original that logs `INSERT`, `UPDATE` and `DELETE`, copy all rows to a
new table, build indexes on it, apply the logged changes, swap the tables (including indexes and TOAST), drop the original.

| Phase | Lock on the table |
|---|---|
| setup (log table and trigger) | `ACCESS EXCLUSIVE`, short |
| copy, index build, replay | `SHARE UPDATE EXCLUSIVE` since 1.5.3 (earlier versions `ACCESS SHARE`); DML and reads proceed; concurrent DDL, `VACUUM` and `ANALYZE` on the table wait |
| swap and drop | `ACCESS EXCLUSIVE`, short |

`-T` and `-D` govern the wait for the two `ACCESS EXCLUSIVE` windows. Long transactions on the table delay them and, past the
timeout, queries are cancelled unless `-D` is set. Index-only mode creates new indexes concurrently and swaps them in the
catalog.

## Core REPACK in PostgreSQL 19

`REPACK` (since 19) replaces `VACUUM FULL` and `CLUSTER`; the old commands remain for compatibility.

```sql
REPACK (VERBOSE) sales.orders;                          -- rewrite, ACCESS EXCLUSIVE for the whole run
REPACK (CONCURRENTLY, VERBOSE) sales.orders;            -- online (since 19)
REPACK (ANALYZE) sales.orders;                          -- ANALYZE after; single non-partitioned table only
REPACK sales.orders USING INDEX idx_orders_created_at;  -- order by index and record it as the clustering index
REPACK USING INDEX;                                     -- every table with a clustering index you may maintain
```

| Rule | Detail |
|---|---|
| Privilege | `MAINTAIN` on the table; with no table name, every table and materialized view you hold it on (not allowed with `CONCURRENTLY`, not in a transaction block) |
| Locks with `CONCURRENTLY` | `SHARE UPDATE EXCLUSIVE` for the bulk; `ACCESS EXCLUSIVE` only for the final file swap |
| Locks without it | `ACCESS EXCLUSIVE` from start to end |
| `CONCURRENTLY` refused for | non-tables, `UNLOGGED`, partitioned, no primary key and no index-based replica identity, catalogs and TOAST tables, non-`heap` access method, `user_catalog_table`, inside a transaction block, no free `max_repack_replication_slots` |
| Server setting | `max_repack_replication_slots` (since 19) bounds concurrent online repacks |
| MVCC | `CONCURRENTLY` is not MVCC-safe: after commit the table can look empty to snapshots taken before the run |
| Volume limit | the command fails if more than about 104 million rows are concurrently updated or deleted during the run |
| Disk | a temporary copy of the table and all its indexes (free space at least the sum of their sizes); `USING INDEX` with a sort plan can add up to the table size |
| Ordering | `CONCURRENTLY` with `USING INDEX` does not order rows inserted after the run started |
| Progress | `pg_stat_progress_repack` (since 19), also for `CLUSTER` and `VACUUM FULL` |
| Partitioned table | repacks each partition (cannot run in a transaction block) |

Set `maintenance_work_mem` high before a repack. REPACK temporarily sets `search_path` to `pg_catalog, pg_temp`. It is not a
wraparound remedy; use `VACUUM`. It counts as one long-running transaction for wraparound, so watch `backend_xid` on very
large tables.

## Gotchas

| Mistake | Fix |
|---|---|
| Repacking a table with no key and getting `must have a primary key or not-null unique keys` | Add a PRIMARY KEY or UNIQUE NOT NULL index first; on 19 core REPACK needs a primary key or index-based replica identity |
| Using `-S` for the tablespace | `-s` is the tablespace and `-S` is `--moveidx` |
| Client and extension versions differ after a package upgrade | Drop and recreate the extension in each database, then rerun |
| Running DDL on the table during the repack | It waits behind `SHARE UPDATE EXCLUSIVE`; schedule migrations outside repack windows |
| Interrupted run leaves `repack_trigger` and an `index_xxxxx` invalid index | Drop the extension with `CASCADE` and recreate it; drop the leftover invalid index by name |
| Assuming 2x disk is optional | Plan free space of table plus indexes (REPACK) or twice that (pg_repack); a full disk aborts the run |
| Lock queue behind a long transaction at the swap | Set `-T`, keep `-D` when queries must not be cancelled, and run off-peak |
| Expecting `REPACK (CONCURRENTLY)` on a partitioned table | Repack partitions one by one, or use pg_repack `-I` |

## Sources

- https://reorg.github.io/pg_repack/
- https://github.com/reorg/pg_repack
- https://github.com/reorg/pg_repack/tags
- https://www.postgresql.org/docs/19/sql-repack.html
- https://www.postgresql.org/docs/release/19.0/

Verified against pg_repack 1.5.3 and PostgreSQL 19.0 on 2026-12-06.
