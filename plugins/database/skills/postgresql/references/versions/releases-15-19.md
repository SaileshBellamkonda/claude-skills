# PostgreSQL releases 15 to 19

Release and end-of-life dates, latest minors, the highlights a developer or operator uses and the incompatible changes of each major from 15 to 19; open it when choosing a target version, planning an upgrade or checking whether a feature or break applies.

Applies to: PostgreSQL 15 to 19 (current to 19.0)

## Contents

- [Support status](#support-status)
- [Versions 13 and 14](#versions-13-and-14)
- [PostgreSQL 15](#postgresql-15)
- [PostgreSQL 16](#postgresql-16)
- [PostgreSQL 17](#postgresql-17)
- [PostgreSQL 18](#postgresql-18)
- [PostgreSQL 19](#postgresql-19)
- [Upgrade checklist across majors](#upgrade-checklist-across-majors)
- [Sources](#sources)

## Support status

The project supports a major for five years after its first release and recommends always running the current minor of
the major. Every major needs a dump and restore, `pg_upgrade` or logical replication to move to; minors only replace
binaries. Dates from the versioning policy page on 2026-12-06:

| Major | First release | Final release (EOL) | Latest minor | Supported |
|---|---|---|---|---|
| 19 | 2026-11-19 | 2031-11-19 | 19.0 | yes |
| 18 | 2025-09-25 | 2030-11-14 | 18.7 | yes |
| 17 | 2024-09-26 | 2029-11-08 | 17.12 | yes |
| 16 | 2023-09-14 | 2028-11-09 | 16.16 | yes |
| 15 | 2022-10-13 | 2027-11-11 | 15.20 | yes |
| 14 | 2021-09-30 | 2026-11-12 | 14.25 | no |
| 13 | 2020-09-24 | 2025-11-13 | 13.23 | no |

- Target 18 or 19 for new systems; 17 and 16 for conservative fleets; plan to leave 15 before 2027-11-11.
- The skill assumes 15 as the floor. Features newer than 15 are tagged `(since N)`; a fallback per feature is in
  [feature-matrix.md](feature-matrix.md).

## Versions 13 and 14

- 13 reached end of life on 2025-11-13 and 14 on 2026-11-12: no more security or bug fixes. Upgrade them to a supported
  major rather than writing code for them.
- Features first available in 13 and 14 are assumed present everywhere in this skill: insert-triggered autovacuum,
  `gen_random_uuid()` in core, `pg_stat_statements.total_exec_time`/`mean_exec_time` (13), `CREATE OR REPLACE TRIGGER`,
  `OUT` parameters in procedures, `BEGIN ATOMIC` bodies, multiranges, `DETACH PARTITION ... CONCURRENTLY` (14).
- When a user is stuck on 13 or 14, point to [feature-matrix.md](feature-matrix.md) for what to avoid and to
  [backup-upgrade-replication.md](../operations/backup-upgrade-replication.md) for the move.

## PostgreSQL 15

Released 2022-10-13. Final release 2027-11-11. Latest minor 15.20.

Highlights:

- `MERGE` command.
- Logical replication row filters, column lists and `FOR TABLES IN SCHEMA`.
- `UNIQUE NULLS NOT DISTINCT`.
- `security_invoker` views (privileges of the caller instead of the view owner).
- Server-side compression (gzip, LZ4, Zstandard) and `--target` in `pg_basebackup`; `jsonlog` log format.
- Faster in-memory and on-disk sorts; cumulative statistics moved to shared memory (no stats collector process).
- `COPY` accepts `HEADER` in text format; `regexp_count()`, `regexp_instr()`, `regexp_like()`, `regexp_substr()`,
  `range_agg()` over multiranges, `pg_walinspect`.

Incompatible changes (Migration to Version 15):

| Change | Action |
|---|---|
| `PUBLIC` no longer has `CREATE` on the `public` schema and the schema is owned by `pg_database_owner` (new clusters and new databases; upgrades keep the old state) | Grant `CREATE` explicitly or create an app schema; see [roles-privileges.md](../security/roles-privileges.md) |
| Exclusive backup mode removed: `pg_start_backup()`/`pg_stop_backup()` renamed `pg_backup_start()`/`pg_backup_stop()`; `pg_backup_start_time()` and `pg_is_in_backup()` removed | Update backup scripts |
| `hash_mem_multiplier` default 2.0 | Re-check memory budgets |
| `plpython2u` and `plpythonu` removed | Port to `plpython3u` |
| `interval` output function is `STABLE`, not `IMMUTABLE` | Indexes and generated columns that rely on the text form of an `interval` fail to create |
| Numeric literals reject trailing characters (`123abc`); zero-length Unicode identifiers `U&""` rejected; JSON numeric literals follow SQL/JSON | Fix generated SQL |
| `interval` input with fractional units larger than months rounds to the nearest month | Review date arithmetic inputs |
| `array_to_tsvector()` and `chr()` reject empty-string elements and negative arguments with an error | |
| `CREATE OR REPLACE VIEW` cannot change an output column's collation | Drop and recreate |
| Login roles lose the implicit `ADMIN OPTION` on their own membership | Grant explicitly if needed |
| Logical replication applies as the subscription owner; with row level security only superusers, `BYPASSRLS` roles and table owners can replicate into the table; `UPDATE`/`DELETE` need `SELECT` for the subscription owner | Adjust subscription ownership |
| `EXPLAIN` shows the session's temporary schema as `pg_temp`; `pg_statio_all_tables` sums TOAST indexes | Update plan parsers |
| `stats_temp_directory` removed | Drop the setting |
| `random()` uses a new algorithm | Seeded test data changes |
| libpq `PQsendQuery()` unsupported in pipeline mode; libpq reads `HOME` first for `~/.pgpass` | Use `PQsendQueryParams()` |
| `pg_dump --no-synchronized-snapshots` removed; `xml2` `xml_is_well_formed()` removed; `psql --single-transaction` commits unless `ON_ERROR_STOP` set | |
| Custom variable names matching an installed extension but not declared by it are removed at extension load | Rename custom GUCs |

Also changed: `log_checkpoints` defaults to `on`; `log_autovacuum_min_duration` defaults to 10 minutes;
`pg_dump` and `psql` support servers from 9.2.

## PostgreSQL 16

Released 2023-09-14. Final release 2028-11-09. Latest minor 16.16.

Highlights:

- `pg_stat_io` view; `EXPLAIN (GENERIC_PLAN)`.
- SQL/JSON constructors `JSON_ARRAY()`, `JSON_ARRAYAGG()`, `JSON_OBJECT()`, `JSON_OBJECTAGG()` and `IS JSON` predicates.
- Logical replication from standbys, parallel apply of large transactions, `origin = none`, binary initial sync.
- `vacuum_buffer_usage_limit` and `BUFFER_USAGE_LIMIT`; faster freezing.
- Regular expressions in `pg_hba.conf` and `pg_ident.conf`; `include` directives; `load_balance_hosts`, `require_auth` in libpq.
- `ANY_VALUE()`, `array_sample()`, `array_shuffle()`, `random_normal()`, `pg_input_is_valid()`, `pg_input_error_info()`.
- `CREATE COLLATION ... RULES`, `unicode` collation, `GRANT ... WITH INHERIT/SET`, `createrole_self_grant`, `pg_create_subscription` role.
- `pg_dump` LZ4 and Zstandard compression; `COPY` maps a value to a column `DEFAULT`; parallel `FULL` and right hash joins.

Incompatible changes (Migration to Version 16):

| Change | Action |
|---|---|
| `NULLS NOT DISTINCT` indexes cannot back a primary key | Use `UNIQUE NULLS NOT DISTINCT` plus `NOT NULL` where needed |
| `REINDEX DATABASE` and `reindexdb` skip system catalogs | Use `REINDEX SYSTEM` |
| `GENERATED` columns in inherited and partitioned tables: parent and child must agree on generated or not (expressions may differ) | Align definitions |
| `force_parallel_mode` renamed `debug_parallel_query` | Update configs |
| Views cannot be created with `ON SELECT` rules by hand | Use `CREATE VIEW` |
| `vacuum_defer_cleanup_age`, `promote_trigger_file`, read-only `lc_collate` and `lc_ctype` removed | Use `pg_ctl promote` or `pg_promote()`; use `pg_database` |
| Role inheritance is chosen per grant (`GRANT ... WITH INHERIT`); `CREATEROLE` needs `ADMIN OPTION` to change other roles and cannot grant privileges it lacks | Re-check role scripts; see [roles-privileges.md](../security/roles-privileges.md) |
| PL/pgSQL bound cursor variables take the portal name at `OPEN` | Assign a name before `OPEN` to keep the old behavior |
| `pg_walinspect` `..._till_end_of_wal()` functions removed | Use `pg_get_wal_records_info()`/`pg_get_wal_stats()` |
| Postmaster binary symlinks removed; extension shared libraries no longer export symbols by default | Mark exports `PGDLLEXPORT` |

## PostgreSQL 17

Released 2024-09-26. Final release 2029-11-08. Latest minor 17.12.

Highlights:

- Incremental backup (`pg_basebackup --incremental`, `pg_combinebackup`, `summarize_wal`).
- `MERGE ... RETURNING` with `merge_action()`, `WHEN NOT MATCHED BY SOURCE`, `MERGE` on updatable views.
- `JSON_TABLE()`, `JSON()`, `JSON_SCALAR()`, `JSON_SERIALIZE()`, `JSON_EXISTS()`, `JSON_QUERY()`, `JSON_VALUE()`.
- New `VACUUM` memory structure (no 1GB limit), `pg_stat_progress_vacuum` index counters.
- `MAINTAIN` privilege and `pg_maintain` role; `transaction_timeout`; `allow_alter_system`; `event_triggers` setting.
- Failover logical slots (`failover`, `sync_replication_slots`, `synchronized_standby_slots`), `pg_createsubscriber`,
  `pg_upgrade` keeps logical slots and subscriptions.
- `COPY ... ON_ERROR ignore` and `LOG_VERBOSITY`; `EXPLAIN (MEMORY, SERIALIZE)`; `pg_dump --filter`; identity columns and
  exclusion constraints on partitioned tables; `interval` infinity; `random(min, max)`; `uuid_extract_timestamp()`.
- `sslnegotiation=direct`; `pg_stat_checkpointer`; `pg_wait_events`.

Incompatible changes (Migration to Version 17):

| Change | Action |
|---|---|
| Maintenance operations (`ANALYZE`, `CLUSTER`, `CREATE INDEX`, `CREATE MATERIALIZED VIEW`, `REFRESH MATERIALIZED VIEW`, `REINDEX`, `VACUUM`) run with a safe `search_path` | Functions behind expression indexes and materialized views must schema-qualify objects or set `search_path` on the function |
| `pg_stat_statements.blk_read_time`/`blk_write_time` renamed `shared_blk_read_time`/`shared_blk_write_time` | Update queries and dashboards |
| `pg_stat_progress_vacuum`: `max_dead_tuples` is `max_dead_tuple_bytes`, `num_dead_tuples` is `num_dead_item_ids`, new `dead_tuple_bytes` | Update monitoring |
| `pg_stat_bgwriter` loses `buffers_backend` and `buffers_backend_fsync` (use `pg_stat_io`); checkpoint columns moved to `pg_stat_checkpointer`; `pg_stat_slru` columns renamed | Update monitoring |
| `old_snapshot_threshold`, `trace_recovery_messages`, `db_user_namespace` removed; `adminpack` removed; `wal_sync_method = fsync_writethrough` removed on Windows | Drop the settings |
| `ago` only at the end of `interval` input; duplicate empty units rejected | Fix literals |
| `SET SESSION AUTHORIZATION` follows the superuser status at the time of the command | Review privileged scripts |
| `pg_walfile_name()` and `pg_walfile_name_offset()` return the current segment at a segment boundary | Update archive tooling |
| `pg_attribute.attstattarget`, `pg_statistic_ext.stxstattarget` use NULL for the default target; `pg_collation.colliculocale` is `colllocale`, `pg_database.daticulocale` is `datlocale` | Update catalog queries |
| `information_schema.element_types.domain_default` removed; `pgrowlocks` labels changed | |
| pgbench `-d` is now the database name (`--debug` for debug) | Update scripts |

Also changed: `vacuum_buffer_usage_limit` default 2MB; user-defined type receive functions no longer get null-terminated data.

## PostgreSQL 18

Released 2025-09-25. Final release 2030-11-14. Latest minor 18.7.

Highlights:

- Asynchronous I/O (`io_method`, `io_combine_limit`, `pg_aios`); `effective_io_concurrency` default 16.
- `pg_upgrade` keeps optimizer statistics, `--swap`, parallel checks; `initdb` enables data checksums by default.
- B-tree skip scan.
- `uuidv7()` and `uuidv4()`.
- Virtual generated columns (the default for `GENERATED ALWAYS AS`).
- `RETURNING OLD/NEW` in `INSERT`, `UPDATE`, `DELETE`, `MERGE`.
- Temporal constraints: `WITHOUT OVERLAPS` on primary and unique keys, `PERIOD` on foreign keys.
- `NOT ENFORCED` check and foreign key constraints; `NOT NULL` constraints stored in `pg_constraint`, can be `NOT VALID`,
  named, and `ALTER CONSTRAINT ... [NO] INHERIT`.
- OAuth authentication (`oauth_validator_libraries`); `EXPLAIN ANALYZE` includes `BUFFERS`.
- `autovacuum_vacuum_max_threshold`, `autovacuum_worker_slots`, eager freezing, `vacuum_truncate`.
- `array_sort()`, `array_reverse()`, `casefold()`, `crc32()`, `crc32c()`, `gamma()`, `lgamma()`, `pg_get_acl()`; logical
  replication of generated columns and conflict logging; `idle_replication_slot_timeout`; `pg_dump --statistics`.

Incompatible changes (Migration to Version 18):

| Change | Action |
|---|---|
| `initdb` enables data checksums by default (`--no-data-checksums` to opt out); `pg_upgrade` needs matching settings | Create the new cluster to match the old one |
| MD5 password authentication deprecated; `CREATE ROLE`/`ALTER ROLE` warn (`md5_password_warnings`) | Move to SCRAM; see [auth-connections.md](../security/auth-connections.md) |
| `VACUUM` and `ANALYZE` process inheritance children by default (`ONLY` for the old behavior) | Use `ONLY` where children must be skipped |
| `COPY FROM` no longer treats `\.` as end of file in CSV; older `psql` `\copy` may break | Update clients |
| Unlogged partitioned tables disallowed; `ALTER TABLE ... SET [UN]LOGGED` on them no longer silently does nothing | Remove `UNLOGGED` from partitioned parents |
| `AFTER` triggers run as the role active when the event was queued, not at commit | Review `SECURITY DEFINER` trigger assumptions |
| `RESTRICT` foreign key violations report SQLSTATE `23001` (`restrict_violation`) instead of `23503` | Update error handling |
| Time zone abbreviations of the session are checked before `timezone_abbreviations` | Retest abbreviation parsing |
| Full text search reads configuration with the cluster default collation provider | Reindex full text search and `pg_trgm` indexes after `pg_upgrade` |
| Rule privileges in `GRANT`/`REVOKE` removed; `pg_backend_memory_contexts.parent` removed and `level` is one-based | |
| Primary and foreign keys need deterministic collations or the same nondeterministic collation | Check before `pg_upgrade` |
| `pg_stat_io.op_bytes` removed, `pg_stat_wal` write and sync columns removed (WAL I/O is in `pg_stat_io`) | Update monitoring |

Also changed: `CREATE SUBSCRIPTION` `streaming` defaults to `parallel`; `jsonb` `null` casts to scalar types as SQL
`NULL`; cancel request keys are 256 bits and need protocol 3.2; `ssl_ecdh_curve` renamed `ssl_groups`.

## PostgreSQL 19

Released 2026-11-19. Final release 2031-11-19. Latest minor 19.0.

Highlights:

- `REPACK` and `REPACK (CONCURRENTLY)` replace `VACUUM FULL` and `CLUSTER`.
- `INSERT ... ON CONFLICT DO SELECT ... RETURNING` (with `FOR UPDATE`/`FOR SHARE`).
- `IGNORE NULLS` / `RESPECT NULLS` for `lead()`, `lag()`, `first_value()`, `last_value()`, `nth_value()`.
- `COPY TO` JSON output (`FORCE_ARRAY` for one array), `COPY FROM` `ON_ERROR SET_NULL`, multiple header lines, SIMD speedups.
- Logical replication of sequences (`FOR ALL SEQUENCES`, `REFRESH SEQUENCES`), `EXCEPT` in publications, logical
  replication enabled without restart from `wal_level = replica`, `retain_dead_tuples`.
- Parallel autovacuum and score-based table ordering; `pg_stat_autovacuum_scores`; `WAIT FOR LSN` for read-your-writes on standbys.
- `EXPLAIN (ANALYZE, IO)`; JIT off by default; `pg_plan_advice` and `pg_stash_advice` extensions.
- `random(min, max)` for dates and timestamps, `base64url` and `base32hex` in `encode()`/`decode()`, `error_on_null()`,
  more `jsonpath` string methods, `IS JSON` on domains, `range_minus_multi()`, `oid8`, `bytea` to `uuid` casts.
- `pg_stat_lock`, `pg_stat_recovery`, `pg_stat_progress_repack`, `pg_clear_extended_stats()`, restorable extended
  statistics in `pg_dump`.

Incompatible changes (Migration to Version 19):

| Change | Action |
|---|---|
| `standard_conforming_strings` forced `on`; `escape_string_warning` removed | Dump with 19 tools; pre-19 dumps made with it off do not load |
| JIT disabled by default | Set `jit = on` for analytic workloads that benefit |
| `max_locks_per_transaction` default 128 (was 64) and lock allocation changed | Existing explicit values effectively need doubling |
| `io_workers` removed; replaced by `io_min_workers`, `io_max_workers`, `io_worker_idle_timeout`, `io_worker_launch_interval` | Update `io_method = worker` tuning |
| Parallel vacuum leader and workers share the cost-based delay limit | A parallel `VACUUM` with a delay can run slower |
| MD5 login now warns (`md5_password_warnings`); `password_expiration_warning_threshold` added (7 days); RADIUS removed | Move to SCRAM; replace RADIUS |
| `json_array()` over a subquery with no rows returns `[]` instead of `NULL` | Review `NULL` checks |
| `COPY FROM ... WHERE` cannot use system columns | Rewrite |
| Default `inet` and `cidr` GiST operator classes are the core ones, not `btree_gist` | `pg_upgrade` refuses clusters with `btree_gist` indexes on `inet`/`cidr`; recreate them first |
| Carriage returns and line feeds forbidden in database, role and tablespace names | Rename before `pg_upgrade` |
| Full text search and `pg_trgm` use the database locale provider; `fuzzystrmatch` case and letter handling changed | Reindex those indexes and recompute stored `tsvector` values after `pg_upgrade` |
| `MULE_INTERNAL` encoding removed | Dump and restore into another encoding |
| `postgres_fdw` passes `READ ONLY` and `DEFERRABLE` to remote sessions | Read-only transactions can no longer modify remote rows |
| `pg_stat_subscription_stats.sync_error_count` is `sync_table_error_count`; wait event type `BUFFERPIN` is `BUFFER`, `BufferPin` is `BufferCleanup`, `BufferContent` replaced by `BufferShared`, `BufferShareExclusive`, `BufferExclusive` | Update monitoring |
| psql `\crosstabview` honors `\pset null`; index access method handlers and `get_relation_info_hook` changed | Extension authors adapt |

Also changed (outside the Migration list): `log_autovacuum_min_duration` governs vacuum only (`log_autoanalyze_min_duration`
is new); `log_lock_waits` is on; `default_toast_compression` is `lz4`; `wal_compression = on` picks the best method;
wraparound warnings start at 100 million remaining; `pg_createsubscriber` stores recovery parameters in
`pg_createsubscriber.conf`; `vacuumdb --analyze-only` includes partitioned tables; `pg_verifybackup --wal-directory` is
deprecated for `--wal-path`.

## Upgrade checklist across majors

1. Read the incompatible-change table of every major you skip, newest first.
2. Search code, jobs and dashboards for removed names: `total_time`/`mean_time` (13), `pg_start_backup` (15),
   `force_parallel_mode` (16), `blk_read_time` (17), `pg_stat_bgwriter.buffers_backend` (17), `io_workers` (19).
3. Check the cluster with `pg_upgrade --check` using the target binaries.
4. Rebuild after upgrade where locale providers changed (full text search, `pg_trgm`, `fuzzystrmatch` on 18 and 19).
5. Run `vacuumdb --all --analyze-in-stages --missing-stats-only` then `--analyze-only`, then compare plans of the top
   `pg_stat_statements` queries with [performance-explain.md](../operations/performance-explain.md).
6. Update client drivers to versions that support the target (see [client-drivers.md](../libs/drivers/client-drivers.md)).

## Sources

- https://www.postgresql.org/support/versioning/
- https://www.postgresql.org/docs/release/15.0/
- https://www.postgresql.org/docs/release/16.0/
- https://www.postgresql.org/docs/release/17.0/
- https://www.postgresql.org/docs/release/18.0/
- https://www.postgresql.org/docs/release/19.0/

Verified against PostgreSQL 19.0 on 2026-12-06.
