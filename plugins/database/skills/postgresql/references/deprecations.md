# PostgreSQL deprecations

What PostgreSQL has deprecated, renamed or removed in the releases a supported server can run (13 to 19), and what to
write instead; plus the house replacements, which are style choices rather than PostgreSQL deprecations. Open it before
emitting a setting, function, column or syntax you remember from older releases.

Applies to: PostgreSQL 15 to 19 (current to 19.0)

## Contents

- [How to use this table](#how-to-use-this-table)
- [SQL, PL/pgSQL and functions](#sql-plpgsql-and-functions)
- [Monitoring views and statistics](#monitoring-views-and-statistics)
- [Settings](#settings)
- [Authentication and security](#authentication-and-security)
- [Backup, replication and tools](#backup-replication-and-tools)
- [Extensions](#extensions)
- [House replacements](#house-replacements)
- [Sources](#sources)

## How to use this table

Each row is **Item**, **Status**, **Since**, **Replacement**. "Since" is the major in whose release notes (or
documentation) the change appears; "not stated" means the docs mark the item without a version. Never emit a removed
item for a server at or above its "Since"; avoid deprecated items in new code everywhere.

## SQL, PL/pgSQL and functions

| Item | Status | Since | Replacement |
|---|---|---|---|
| `LANGUAGE 'plpgsql'` (quoted language name) | Accepted for backward compatibility only | not stated | `LANGUAGE plpgsql` |
| `txid_current()`, `txid_current_snapshot()`, `txid_status()` and the other `txid_*` functions | Deprecated, "may be removed from a future release" | not stated | `pg_current_xact_id()`, `pg_current_snapshot()`, `pg_xact_status()` (`xid8`) |
| `obj_description(oid)` (one argument) | Deprecated: OIDs are not unique across catalogs | not stated | `obj_description(oid, 'pg_class')` |
| `pg_get_viewdef(text)` | Deprecated | not stated | `pg_get_viewdef(oid)` / `pg_get_viewdef('v'::regclass)` |
| `standard_conforming_strings = off` | Forced `on`; the setting can no longer be turned off | 19 | Standard strings; `E'...'` for escapes |
| Rule privileges in `GRANT`/`REVOKE` | Removed | 18 | Rules are not used; use triggers |
| `json_array()` over a subquery with no rows returning `NULL` | Changed: returns `[]` | 19 | Review `IS NULL` checks |
| `CREATE OR REPLACE VIEW` changing an output column's collation | Disallowed | 15 | Drop and recreate the view |

## Monitoring views and statistics

| Item | Status | Since | Replacement |
|---|---|---|---|
| `pg_stat_statements.total_time`, `mean_time`, `min_time`, `max_time`, `stddev_time` | Renamed | 13 | `total_exec_time`, `mean_exec_time`, ... (plus `*_plan_time`) |
| `pg_stat_statements.blk_read_time`, `blk_write_time` | Renamed | 17 | `shared_blk_read_time`, `shared_blk_write_time` |
| `pg_stat_bgwriter.buffers_backend`, `buffers_backend_fsync`; checkpoint columns | Removed / moved | 17 | `pg_stat_io`; `pg_stat_checkpointer` |
| `pg_stat_io.op_bytes` | Removed | 18 | `read_bytes`, `write_bytes`, `extend_bytes` |
| `pg_stat_wal.wal_write`, `wal_sync`, `wal_write_time`, `wal_sync_time` | Removed | 18 | WAL rows in `pg_stat_io` |
| `pg_backend_memory_contexts.parent` | Removed (`level` is one-based) | 18 | `path` |
| `pg_stat_subscription_stats.sync_error_count` | Renamed | 19 | `sync_table_error_count` |
| Wait event type `BUFFERPIN`; events `BufferPin`, `BufferContent` | Renamed / replaced | 19 | `BUFFER`; `BufferCleanup`; `BufferShared`, `BufferShareExclusive`, `BufferExclusive` |

## Settings

| Item | Status | Since | Replacement |
|---|---|---|---|
| `wal_keep_segments` | Removed | 13 | `wal_keep_size` |
| `stats_temp_directory` | Removed | 15 | Nothing: statistics live in shared memory |
| `force_parallel_mode` | Renamed | 16 | `debug_parallel_query` |
| `vacuum_defer_cleanup_age`, `promote_trigger_file` | Removed | 16 | `hot_standby_feedback` / replication slots; `pg_ctl promote` or `pg_promote()` |
| `old_snapshot_threshold`, `db_user_namespace`, `trace_recovery_messages` | Removed | 17 | Drop the settings |
| `ssl_ecdh_curve` | Renamed | 18 | `ssl_groups` |
| `escape_string_warning` | Removed | 19 | Drop the setting |
| `io_workers` | Removed | 19 | `io_min_workers`, `io_max_workers`, `io_worker_idle_timeout`, `io_worker_launch_interval` |
| `jit` default `on` | Default changed to `off` | 19 | Set `jit = on` only where analytic queries benefit |
| `max_locks_per_transaction` default 64 | Default 128, allocation changed | 19 | Review explicit values |

## Authentication and security

| Item | Status | Since | Replacement |
|---|---|---|---|
| MD5 password authentication | Deprecated; `CREATE/ALTER ROLE` with MD5 passwords warn (`md5_password_warnings`) | 18 | `scram-sha-256` |
| MD5 login | Warns at login | 19 | `scram-sha-256` |
| RADIUS authentication | Removed | 19 | LDAP, certificates, OAuth (since 18) or another method |
| `CREATE` on schema `public` for `PUBLIC` | No longer granted in new databases | 15 | An application schema with explicit grants |

## Backup, replication and tools

| Item | Status | Since | Replacement |
|---|---|---|---|
| Exclusive backup mode, `pg_start_backup()`, `pg_stop_backup()` | Removed / renamed | 15 | `pg_backup_start()`, `pg_backup_stop()` (non-exclusive) |
| `pg_backup_start_time()`, `pg_is_in_backup()` | Removed | 15 | Track backups in the backup tool |
| `pg_dump --no-synchronized-snapshots` | Removed | 15 | Drop the flag |
| `VACUUM FULL`, `CLUSTER` | Retained; superseded | 19 | `REPACK`, `REPACK (CONCURRENTLY)` |
| Unlogged partitioned tables | Disallowed | 18 | Remove `UNLOGGED` from partitioned parents |
| `MULE_INTERNAL` encoding | Removed | 19 | Dump and restore into UTF8 |
| `pg_verifybackup --wal-directory` | Deprecated | 19 | `--wal-path` |

## Extensions

| Item | Status | Since | Replacement |
|---|---|---|---|
| `plpythonu`, `plpython2u` | Removed | 15 | `plpython3u` |
| `adminpack` | Removed | 17 | Server file functions (`pg_read_file`, ...) with grants |
| `pg_walinspect` `*_till_end_of_wal()` functions | Removed | 16 | `pg_get_wal_records_info()`, `pg_get_wal_stats()` |
| `btree_gist` `gist_inet_ops`, `gist_cidr_ops` | Deprecated; core `inet_ops` is the default; `pg_upgrade` refuses clusters with such indexes | 19 | Recreate the indexes with the core opclass before upgrading |
| `pg_trgm` `set_limit()`, `show_limit()` | Deprecated | not stated | `SET pg_trgm.similarity_threshold` |
| pgcrypto `gen_random_uuid()` | Obsolete wrapper of the core function | 13 | Core `gen_random_uuid()` (or `uuidv7()` on 18+) |
| pgcrypto raw `encrypt()`/`decrypt()` | Discouraged | not stated | `pgp_sym_encrypt()` / `pgp_sym_decrypt()` |

## House replacements

Style choices this skill makes by default (not PostgreSQL deprecations); a project may keep the old form.

| Item | Status | Since | Replacement |
|---|---|---|---|
| `serial`, `bigserial` | Avoid (wiki "Don't Do This") | not stated | `GENERATED ALWAYS AS IDENTITY` or `UUID DEFAULT uuidv7()` |
| `uuid-ossp` / `gen_random_uuid()` for new keys | Superseded on 18+ | 18 | `uuidv7()` |
| `varchar(n)`, `char(n)`, `money`, `timestamp`, `timetz` | Avoid (wiki "Don't Do This") | not stated | `TEXT` + `CHECK`, `NUMERIC`, `TIMESTAMPTZ` |
| `citext` for new designs | Prefer collations | 18 | Nondeterministic ICU collation (`LIKE` supported since 18) |
| Table inheritance, rules | Avoid (wiki "Don't Do This") | not stated | Declarative partitioning; triggers |

## Sources

- https://www.postgresql.org/docs/release/13.0/
- https://www.postgresql.org/docs/release/15.0/
- https://www.postgresql.org/docs/release/16.0/
- https://www.postgresql.org/docs/release/17.0/
- https://www.postgresql.org/docs/release/18.0/
- https://www.postgresql.org/docs/release/19.0/
- https://www.postgresql.org/docs/current/sql-createfunction.html
- https://www.postgresql.org/docs/current/functions-info.html
- https://www.postgresql.org/docs/current/pgcrypto.html
- https://www.postgresql.org/docs/current/pgtrgm.html
- https://www.postgresql.org/docs/current/btree-gist.html
- https://wiki.postgresql.org/wiki/Don%27t_Do_This

Verified against PostgreSQL 19.0 on 2026-12-06.
