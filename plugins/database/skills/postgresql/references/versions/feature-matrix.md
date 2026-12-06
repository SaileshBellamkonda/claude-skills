# Feature matrix and version detection

Which PostgreSQL version introduced each feature this skill uses, what to write on an older server, and how a script detects and asserts the server version; open it before using a feature newer than 15 or when a script must run on several majors.

Applies to: PostgreSQL 15 to 19 (current to 19.0)

## Contents

- [Rules](#rules)
- [Detecting the server version](#detecting-the-server-version)
- [Features from 13 and 14](#features-from-13-and-14)
- [Features from 15](#features-from-15)
- [Features from 16](#features-from-16)
- [Features from 17](#features-from-17)
- [Features from 18](#features-from-18)
- [Features from 19](#features-from-19)
- [Writing one script for several majors](#writing-one-script-for-several-majors)
- [Sources](#sources)

## Rules

- Floor: 15. Anything marked 15 or older may be used unconditionally; anything newer needs either a stated minimum
  version in the script header or a fallback.
- Tag every newer feature in code comments and answers: `(since 16)`, `(since 17)`, `(since 18)`, `(since 19)`.
- Prefer the portable form when it costs nothing (for example `jsonb_build_object()` instead of `JSON_OBJECT()` when
  15 must work); use the new form when the script states its minimum version.
- A version-specific statement that cannot parse on an older server must go through `EXECUTE` (see the last section).

## Detecting the server version

```sql
SHOW server_version;                                   -- '19.0' text, from a client
SELECT current_setting('server_version') AS version_text,
	current_setting('server_version_num')::INT AS version_num;   -- 190000 for 19.0, 150020 for 15.20
SELECT version();                                      -- full banner, not for comparisons
```

`server_version_num` is `major * 10000 + minor` since 10: 15.x is `15xxxx`, 18.0 is `180000`. Compare numbers, never text.
Applications read it from the driver (`PQserverVersion()` in libpq, the connection's server version in most drivers).

Assert the minimum at the top of a script:

```sql
DO $$
BEGIN
	IF current_setting('server_version_num')::INT < 150000 THEN
		RAISE EXCEPTION 'PostgreSQL 15 or later is required, found %', current_setting('server_version')
			USING ERRCODE = 'feature_not_supported';
	END IF;
END
$$;
```

Require a feature, not only a number, when it also needs an extension or a setting:

```sql
DO $$
BEGIN
	IF current_setting('server_version_num')::INT < 180000 THEN
		RAISE EXCEPTION 'uuidv7() needs PostgreSQL 18 or later, found %', current_setting('server_version')
			USING ERRCODE = 'feature_not_supported';
	END IF;
END
$$;
```

## Features from 13 and 14

| Feature | Since | Fallback on older |
|---|---|---|
| `gen_random_uuid()` in core (version 4 UUIDs) | 13 | `uuid_generate_v4()` from `uuid-ossp`, or `pgcrypto` |
| `total_exec_time`, `mean_exec_time` in `pg_stat_statements` (earlier `total_time`, `mean_time`) | 13 | Use the old names only on 12 and below |
| Insert-triggered autovacuum | 13 | Scheduled `VACUUM` on append-only tables |
| Parallel `VACUUM` of indexes (`PARALLEL` option) | 13 | Serial vacuum |
| `DROP DATABASE ... FORCE` | 13 | Terminate sessions with `pg_terminate_backend()` first |
| `CREATE OR REPLACE TRIGGER` | 14 | `DROP TRIGGER IF EXISTS` then `CREATE TRIGGER` in one transaction |
| `OUT` parameters in procedures | 14 | `INOUT` parameters (the skill uses `INOUT` anyway) |
| `BEGIN ATOMIC` (SQL-standard function bodies) | 14 | Dollar-quoted body |
| Multirange types | 14 | Several range rows, or application logic |
| `ALTER TABLE ... DETACH PARTITION ... CONCURRENTLY` | 14 | Plain `DETACH PARTITION` (takes `ACCESS EXCLUSIVE` on the partition path) |
| `jsonb` subscripting `data['k']` | 14 | `data -> 'k'` |
| `date_bin()` | 14 | `date_trunc()` plus arithmetic |
| `idle_session_timeout` | 14 | A pooler's idle timeout |
| `scram-sha-256` default `password_encryption` | 14 | Set it explicitly |
| Predefined roles `pg_read_all_data`, `pg_write_all_data` | 14 | Grant per schema |
| `vacuum_failsafe_age` | 14 | Manual anti-wraparound vacuum |

## Features from 15

| Feature | Since | Fallback on older |
|---|---|---|
| `MERGE` | 15 | `INSERT ... ON CONFLICT`, or a CTE with `UPDATE ... RETURNING` then `INSERT` |
| `UNIQUE NULLS NOT DISTINCT` | 15 | Unique index on `COALESCE(col, sentinel)` or one partial unique index per nullable column |
| `security_invoker` views (`WITH (security_invoker = true)`) | 15 | Views run with the owner's rights; use row level security or a `SECURITY INVOKER` function |
| Publication row filters, column lists, `FOR TABLES IN SCHEMA` | 15 | Whole-table publications |
| `ALTER SUBSCRIPTION ... SKIP` | 15 | Advance the replication origin with `pg_replication_origin_advance()` |
| `regexp_count()`, `regexp_instr()`, `regexp_like()`, `regexp_substr()` | 15 | `regexp_matches()` and array length |
| `range_agg()` over multiranges, `COPY ... HEADER` in text format | 15 | `range_agg()` over ranges only; add the header in the client |
| `pg_basebackup --target`, server-side compression | 15 | Client-side compression |
| `pg_walinspect` | 15 | `pg_waldump` |
| Statistics in shared memory, `pg_stat_reset_single_table_counters()` on shared tables | 15 | n/a |
| `hash_mem_multiplier` default 2.0, `log_checkpoints` on | 15 | Set explicitly |

## Features from 16

| Feature | Since | Fallback on older |
|---|---|---|
| `JSON_ARRAY()`, `JSON_OBJECT()`, `JSON_ARRAYAGG()`, `JSON_OBJECTAGG()`, `IS JSON` | 16 | `jsonb_build_array()`, `jsonb_build_object()`, `jsonb_agg()`, `jsonb_object_agg()`, `jsonb_typeof()` after a guarded cast |
| `pg_input_is_valid()`, `pg_input_error_info()` | 16 | A function with an `EXCEPTION` block around the cast |
| `pg_stat_io` | 16 | `pg_stat_bgwriter`, `pg_statio_*` views |
| `EXPLAIN (GENERIC_PLAN)` | 16 | `PREPARE`, `SET plan_cache_mode = force_generic_plan`, `EXPLAIN EXECUTE` |
| `ANY_VALUE()` | 16 | `min()`, or `(array_agg(x))[1]` |
| `array_sample()`, `array_shuffle()`, `random_normal()` | 16 | `ORDER BY random()` on `unnest()` |
| `vacuum_buffer_usage_limit`, `BUFFER_USAGE_LIMIT` | 16 | Cost-based delay settings only |
| Logical decoding on standbys, parallel apply (`streaming = parallel`), `origin = none` | 16 | Decode on the primary |
| `GRANT ... WITH INHERIT`, `WITH SET`, `createrole_self_grant`, `pg_create_subscription` | 16 | Per-role `INHERIT`/`NOINHERIT` attribute |
| Regular expressions and `include` in `pg_hba.conf` | 16 | One line per role and database |
| `pg_dump --compress=lz4` or `zstd` | 16 | `gzip` |
| `SYSTEM_USER` | 16 | `session_user` plus `current_setting('application_name')` |

## Features from 17

| Feature | Since | Fallback on older |
|---|---|---|
| `MERGE ... RETURNING`, `merge_action()`, `WHEN NOT MATCHED BY SOURCE` | 17 | Separate statements or a CTE chain |
| `JSON_TABLE()`, `JSON_EXISTS()`, `JSON_QUERY()`, `JSON_VALUE()`, `JSON()`, `JSON_SCALAR()`, `JSON_SERIALIZE()` | 17 | `jsonb_to_recordset()`, `jsonb_path_exists()`, `jsonb_path_query_first()`, `->>` |
| `MAINTAIN` privilege and `pg_maintain` role | 17 | Table ownership or membership in the owning role |
| `transaction_timeout` | 17 | `idle_in_transaction_session_timeout` plus `statement_timeout` |
| Incremental backup: `pg_basebackup --incremental`, `pg_combinebackup`, `summarize_wal` | 17 | Full `pg_basebackup` plus WAL archive |
| `pg_dump --filter` (also `pg_dumpall`, `pg_restore`) | 17 | Repeated `--table`, `--exclude-table`, `--schema` |
| `COPY ... ON_ERROR ignore`, `LOG_VERBOSITY` | 17 | Load into a staging table of `TEXT` columns and validate with SQL |
| `EXPLAIN (MEMORY)`, `EXPLAIN (SERIALIZE)` | 17 | Not available |
| Failover logical slots (`failover`, `sync_replication_slots`, `synchronized_standby_slots`), `pg_createsubscriber` | 17 | Recreate slots after failover; build subscribers with `pg_dump` and a snapshot |
| `pg_upgrade` keeps logical slots and subscriptions | 17 | Recreate them |
| `ALTER TABLE ... ALTER COLUMN ... SET EXPRESSION`, `SET STATISTICS DEFAULT` | 17 | Drop and re-add the generated column; `SET STATISTICS -1` |
| Identity columns and exclusion constraints on partitioned tables | 17 | Sequence defaults on the partitions; unique indexes |
| `random(min, max)`, `uuid_extract_timestamp()`, `uuid_extract_version()`, `to_bin()`, `to_oct()` | 17 | `floor(random() * n)`; decode the UUID in the application |
| `pg_stat_statements.shared_blk_read_time` (was `blk_read_time`), `pg_stat_checkpointer` | 17 | Use the old names on 16 and below |
| `allow_alter_system`, `event_triggers` setting | 17 | Configuration management |
| `pg_stat_progress_vacuum` `indexes_total`, `indexes_processed` | 17 | n/a |

## Features from 18

| Feature | Since | Fallback on older |
|---|---|---|
| `uuidv7()`, `uuidv4()` | 18 | `uuid_generate_v4()` from `uuid-ossp` (random, not time-ordered), or an application-generated UUIDv7 |
| Virtual generated columns (default for `GENERATED ALWAYS AS`) | 18 | `STORED` generated column, or a view |
| `RETURNING OLD.col, NEW.col` | 18 | `SELECT ... FOR UPDATE` before the change, or an audit trigger |
| `WITHOUT OVERLAPS` primary and unique keys, `PERIOD` foreign keys | 18 | `EXCLUDE USING gist (key WITH =, period WITH &&)` (needs `btree_gist`), triggers for the foreign key |
| `NOT ENFORCED` check and foreign key constraints | 18 | Not available; omit or enforce in the application |
| `NOT NULL` as a named constraint, `ADD CONSTRAINT ... NOT NULL col NOT VALID` then `VALIDATE CONSTRAINT` | 18 | `CHECK (col IS NOT NULL) NOT VALID`, `VALIDATE CONSTRAINT`, then `SET NOT NULL` (skips the scan) |
| `ALTER CONSTRAINT ... [NO] INHERIT`, `NOT VALID` foreign keys on partitioned tables | 18 | Drop and re-add |
| B-tree skip scan | 18 | An index led by the filtered column |
| Asynchronous I/O (`io_method`, `io_combine_limit`, `pg_aios`) | 18 | Synchronous reads (`io_method = sync` behavior) |
| OAuth authentication (`oauth_validator_libraries`, `oauth` in `pg_hba.conf`) | 18 | SCRAM, certificates, GSSAPI or LDAP |
| `BUFFERS` implied by `EXPLAIN ANALYZE`, `Index Searches` line | 18 | Write `EXPLAIN (ANALYZE, BUFFERS)` |
| `autovacuum_vacuum_max_threshold`, `autovacuum_worker_slots`, eager freezing, `vacuum_truncate`, `VACUUM (ONLY)` | 18 | Per-table scale factors; restart to change workers |
| `pg_upgrade` keeps statistics, `--swap`, `--no-statistics`, `initdb` checksums on by default | 18 | `vacuumdb --analyze-in-stages`; `--link`; `initdb --data-checksums` |
| `vacuumdb --missing-stats-only` | 18 | `--analyze-in-stages` over everything |
| `pg_dump --statistics`, `--no-statistics`, `--statistics-only`, `--no-data`, `--no-schema`, `--no-policies` | 18 | `ANALYZE` after restore; `--schema-only` and `--data-only` |
| `array_sort()`, `array_reverse()`, `casefold()`, `crc32()`, `crc32c()`, `gamma()`, `lgamma()`, `pg_get_acl()` | 18 | `ARRAY(SELECT x FROM unnest(a) AS x ORDER BY x)`, `lower()`, application code |
| `pg_stat_io` byte columns `read_bytes`, `write_bytes`, `extend_bytes` (and `op_bytes` removed), per-backend I/O | 18 | `reads * block_size` |
| `publish_generated_columns`, conflict columns in `pg_stat_subscription_stats`, `idle_replication_slot_timeout` | 18 | Column lists; `max_slot_wal_keep_size` |
| `CREATE SUBSCRIPTION` `streaming` default `parallel` | 18 | Set `streaming = parallel` explicitly |

## Features from 19

| Feature | Since | Fallback on older |
|---|---|---|
| `INSERT ... ON CONFLICT DO SELECT ... RETURNING` (optional `FOR UPDATE`/`FOR SHARE`) | 19 | `ON CONFLICT DO UPDATE SET col = EXCLUDED.col ... RETURNING` (writes a row version and fires update triggers), or a CTE that selects then inserts where absent |
| `IGNORE NULLS` / `RESPECT NULLS` on `lead()`, `lag()`, `first_value()`, `last_value()`, `nth_value()` | 19 | Fill-forward: `max(x) OVER (PARTITION BY g)` where `g = count(x) OVER (ORDER BY ts)` |
| `REPACK`, `REPACK (CONCURRENTLY)`, `pg_stat_progress_repack` | 19 | `VACUUM FULL`, `CLUSTER`, or `pg_repack` |
| `COPY ... TO` JSON format, `FORCE_ARRAY`; `COPY FROM` `ON_ERROR SET_NULL`, several header lines | 19 | Select `to_jsonb()` rows and write them in the client (text-format `COPY` escapes backslashes) |
| `EXPLAIN (ANALYZE, IO)` | 19 | `track_io_timing` and `pg_stat_io` |
| Parallel autovacuum (`autovacuum_max_parallel_workers`, `autovacuum_parallel_workers`), `pg_stat_autovacuum_scores`, score weights | 19 | Manual `VACUUM (PARALLEL n)` |
| JIT off by default | 19 | Set `jit = off` explicitly on 18 and below for short queries |
| Logical replication of sequences (`FOR ALL SEQUENCES`, `REFRESH SEQUENCES`), `EXCEPT` in publications | 19 | `setval()` from `max(id)` after switch-over; list tables explicitly |
| Logical replication from `wal_level = replica` (`effective_wal_level`) | 19 | `wal_level = logical` with a restart |
| `WAIT FOR LSN` | 19 | Poll `pg_last_wal_replay_lsn() >= target` on the standby |
| `random(min, max)` for `date`, `timestamp`, `timestamptz`; `error_on_null()`; `encode()` with `base64url`, `base32hex` | 19 | Arithmetic on `random()`; `replace()` of `+` and `/` after `base64` |
| `jsonpath` string methods (`lower()`, `upper()`, `replace()`, `split_part()`, `ltrim()`, ...), `IS JSON` on domains | 19 | Apply the SQL string functions after extraction |
| `pg_plan_advice`, `pg_stash_advice`, `auto_explain.log_io` | 19 | Planner settings (`SET LOCAL enable_*`) |
| `GRANT ... GRANTED BY`, `CREATE SCHEMA` forward foreign keys, `CHECKPOINT (MODE ...)` | 19 | Order statements by hand |
| `pg_clear_extended_stats()`, extended statistics in `pg_dump` | 19 | `DROP STATISTICS`, recreate and `ANALYZE` |

## Writing one script for several majors

- State the minimum version in the script header and assert it as shown above; do not silently degrade.
- When one script must serve 15 to 19, branch on `server_version_num` and put version-specific SQL in `EXECUTE`;
  static SQL in a function body is parsed when the function is created (with `check_function_bodies = on`), so syntax
  an old server does not know fails at `CREATE FUNCTION`, even in a branch that never runs.

```sql
DO $$
DECLARE
	v_default TEXT;
BEGIN
	IF current_setting('server_version_num')::INT >= 180000 THEN
		v_default := 'uuidv7()';
	ELSE
		v_default := 'uuid_generate_v4()';           -- needs: CREATE EXTENSION IF NOT EXISTS "uuid-ossp"
	END IF;

	EXECUTE format(
		'CREATE TABLE IF NOT EXISTS sales.orders (
			order_id UUID NOT NULL DEFAULT %s,
			CONSTRAINT pk_orders PRIMARY KEY (order_id)
		)', v_default);
END
$$;
```

- `CREATE TABLE IF NOT EXISTS` checks the name only; a different existing definition is left untouched. See
  [migrations.md](../operations/migrations.md).
- Keep optional features in separate, versioned script files rather than one conditional file when the divergence is
  large (for example virtual generated columns, `WITHOUT OVERLAPS`).
- Related: [releases-15-19.md](releases-15-19.md) for dates and incompatible changes;
  [deprecations.md](../deprecations.md) for what to stop using.

## Sources

- https://www.postgresql.org/docs/release/13.0/
- https://www.postgresql.org/docs/release/14.0/
- https://www.postgresql.org/docs/release/15.0/
- https://www.postgresql.org/docs/release/16.0/
- https://www.postgresql.org/docs/release/17.0/
- https://www.postgresql.org/docs/release/18.0/
- https://www.postgresql.org/docs/release/19.0/
- https://www.postgresql.org/docs/19/sql-altertable.html
- https://www.postgresql.org/docs/19/sql-explain.html
- https://www.postgresql.org/docs/19/sql-createpublication.html
- https://www.postgresql.org/docs/19/sql-repack.html

Verified against PostgreSQL 19.0 on 2026-12-06.
