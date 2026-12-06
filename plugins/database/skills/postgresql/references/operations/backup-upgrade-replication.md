# Backup, upgrade and replication

Logical and physical backups, incremental backup and point-in-time recovery, minor and major upgrades with pg_upgrade, logical replication (publications, filters, failover slots, sequences) and physical streaming replicas; open it when planning a backup, restore, upgrade or replica.

Applies to: PostgreSQL 15 to 19 (current to 19.0)

## Contents

- [Rules](#rules)
- [Logical backup: pg_dump and pg_restore](#logical-backup-pg_dump-and-pg_restore)
- [Physical backup: pg_basebackup](#physical-backup-pg_basebackup)
- [Incremental backup](#incremental-backup)
- [Point-in-time recovery](#point-in-time-recovery)
- [Minor and major upgrades](#minor-and-major-upgrades)
- [Major upgrade: pg_upgrade](#major-upgrade-pg_upgrade)
- [Logical replication](#logical-replication)
- [Physical streaming replicas](#physical-streaming-replicas)
- [Sources](#sources)

## Rules

- A backup is untested until restored: restore into a scratch cluster and run `ANALYZE` plus a smoke query.
- `pg_dump` is a logical backup of one database; it is not a file-system backup and cannot give point-in-time recovery.
  Cluster-wide objects (roles, tablespaces) need `pg_dumpall --globals-only`.
- Never copy a running data directory with `cp` or `rsync` without `pg_backup_start()`/`pg_backup_stop()`; use
  `pg_basebackup`.
- Replication is not a backup: a `DROP TABLE` replicates. Keep archived WAL or dumps as well.
- Restrict the replication role: `REPLICATION LOGIN` only, a `pg_hba.conf` line with `replication` in the database
  column, and `scram-sha-256`. See [auth-connections.md](../security/auth-connections.md).

## Logical backup: pg_dump and pg_restore

| Need | Option |
|---|---|
| Format | `-F p` plain (default), `-F c` custom (compressed), `-F d` directory (compressed, the only format that allows `-j`), `-F t` tar (no compression) |
| Parallel dump | `-j N`, directory format only; opens N+1 connections, so check `max_connections` |
| Compression | `--compress=gzip:5`, `lz4`, `zstd`, `none`; plain output is uncompressed unless asked |
| Schema or data only | `--schema-only`, `--data-only`; since 18 also `--no-schema`, `--no-data`, `--statistics-only` |
| Optimizer statistics | `--statistics` includes them (since 18); `--no-statistics` is the default per the 19 docs |
| Exclude data of a table | `--exclude-table-data=sales.audit_log`; `--exclude-table-data-and-children` for partitions |
| Select objects from a file | `--filter=file` (since 17), also on `pg_dumpall` and `pg_restore` |
| Skip ownership and grants | `--no-owner`, `--no-privileges` (for archive formats pass them to `pg_restore`) |
| Drop first | `--clean --if-exists`; `--create` starts with `CREATE DATABASE` (for archive formats pass to `pg_restore`) |
| Consistent snapshot shared with a slot | `--snapshot=name`; `--serializable-deferrable` for a read-only reporting copy |
| Disable row level security during dump | `--no-policies` (since 18, also on `pg_dumpall` and `pg_restore`) |
| Sequence values | `--sequence-data` (default except with `--no-data`, `--schema-only`, `--statistics-only`) |

Filter file (`--filter`, since 17): one rule per line, `#` starts a comment, `-` reads standard input.

```text
# dump.filter
include table sales.orders*
exclude table sales.orders_archive
exclude table_data audit.event_log
include schema sales
```

`pg_dump` and `pg_dumpall` objects: `extension`, `foreign_data` (include only), `table`, `table_and_children`, `schema`,
and `table_data`, `table_data_and_children` (exclude only). `pg_restore` objects: `function`, `index`, `table`,
`trigger` (include only) and `schema`.

```bash
pg_dump --format=directory --jobs=4 --file=/backups/contoso_2026-12-06 contoso
pg_restore --dbname=contoso_restore --jobs=4 --exit-on-error --no-owner /backups/contoso_2026-12-06
pg_restore --list /backups/contoso_2026-12-06 > restore.list        # edit, then: pg_restore --use-list=restore.list
```

`pg_restore` rules:

- `--jobs` works only with custom and directory archives read from a file, and cannot be combined with
  `--single-transaction`.
- `--single-transaction` (`-1`) implies `--exit-on-error`; `--transaction-size=N` (since 17) commits every N objects,
  a middle path for big restores.
- The default is to continue after errors and report a count; add `--exit-on-error` for scripted restores.
- After a restore, run `ANALYZE` unless statistics came with the archive.
- Dumps taken with a pre-19 `pg_dump` fail to load into 19 if they were made with `standard_conforming_strings = off`
  (since 19 the server forces it on); dump with the 19 tools.

## Physical backup: pg_basebackup

```bash
pg_basebackup --pgdata=/backups/base_2026-12-06 --format=tar --compress=zstd:level=3 \
	--wal-method=stream --checkpoint=fast --write-recovery-conf --label=contoso_weekly
pg_verifybackup /backups/base_2026-12-06
```

| Option | Default | Notes |
|---|---|---|
| `--pgdata=dir` (`-D`) | required | Must be empty or absent |
| `--format` | `plain` | `tar` writes `base.tar` and one tar per extra tablespace |
| `--wal-method` (`-X`) | `stream` | `fetch` needs `wal_keep_size` large enough; `stream` uses a second replication connection |
| `--checkpoint` | `spread` | `fast` starts at once and loads the server |
| `--compress` | none | `[client\|server]-method:detail`, methods `gzip`, `lz4`, `zstd`; server-side compression since 15 |
| `--write-recovery-conf` (`-R`) | off | Creates `standby.signal` and appends connection settings to `postgresql.auto.conf` |
| `--slot`, `--create-slot` | temporary slot | `--slot` only with `-X stream` |
| `--manifest-checksums` | `CRC32C` | Verify with `pg_verifybackup` |
| `--target` (since 15) | `client` | `server:/path` needs superuser or `pg_write_server_files`; combine with `-X fetch` or `none` |
| `--incremental=manifest` (since 17) | off | See next section |

- The role needs `REPLICATION`; `max_wal_senders` must allow one connection for the backup plus one for streamed WAL.
- The exclusive low-level backup mode was removed in 15: use `pg_backup_start()` and `pg_backup_stop()` (renamed from
  `pg_start_backup`/`pg_stop_backup`) and keep the session open until the stop call.

## Incremental backup

Since 17. Needs WAL summarization on the server before the first (full) backup.

```text
summarize_wal = on                # default off; wal_level must not be minimal
wal_summary_keep_time = 10d       # default; 0 disables automatic deletion of summaries
```

```bash
pg_basebackup --pgdata=/backups/full --checkpoint=fast
pg_basebackup --pgdata=/backups/incr1 --incremental=/backups/full/backup_manifest
pg_combinebackup /backups/full /backups/incr1 --output=/backups/restore_1
```

- `pg_combinebackup` takes the backups oldest first and writes a synthetic full backup to `--output` (required). It
  checks that they form a chain but not that each is intact: run `pg_verifybackup` on each.
- Do not delete a backup that a later incremental depends on. Page checksums are not recomputed; do not mix backups
  from before and after enabling checksums.
- The server must still hold the WAL summaries covering the interval since the previous backup, otherwise the
  incremental backup fails. Introspection: `pg_available_wal_summaries()`, `pg_get_wal_summarizer_state()`. In 19
  `pg_stat_progress_basebackup.backup_type` reports `full` or `incremental`.
- `pg_basebackup --incremental` works against servers 17 and later only.

## Point-in-time recovery

Base backup plus continuous WAL archive.

```text
# postgresql.conf on the primary
wal_level = replica                # default
archive_mode = on                  # start only
archive_command = 'test ! -f /wal_archive/%f && cp %p /wal_archive/%f'
archive_timeout = 300              # optional: bound the data loss window to the last switch
```

- `archive_command` must return zero only when the file is safely stored; `archive_library` (since 15) is the
  alternative, and setting both is an error. `%p` is the path of the file, `%f` its name.
- Recovery: stop the server, restore the base backup (run `pg_combinebackup` first for incrementals), clear `pg_wal`,
  set the parameters, create `recovery.signal`, start.

```text
# postgresql.conf (or postgresql.auto.conf) on the restored cluster
restore_command = 'cp /wal_archive/%f %p'
recovery_target_time = '2026-12-05 14:30:00+00'     # or recovery_target_lsn, recovery_target_name, recovery_target_xid
recovery_target_action = 'promote'                  # default 'pause'; 'shutdown' also allowed
```

- At most one `recovery_target*` parameter may be set (`recovery_target = 'immediate'` stops at consistency).
  `recovery_target_inclusive` is on by default; `recovery_target_timeline` defaults to `latest`.
- With the default `pause`, check the data, then `SELECT pg_wal_replay_resume();` or promote. If `standby.signal` also
  exists, standby mode wins.
- Name a restore point before a risky change: `SELECT pg_create_restore_point('before_contoso_migration');`.

## Minor and major upgrades

| Kind | Example | Method | Downtime |
|---|---|---|---|
| Minor | 18.6 to 18.7 | Replace the binaries while the server is stopped, restart; the data directory is unchanged | Restart only |
| Major | 18 to 19 | `pg_upgrade`, dump and restore (`pg_dumpall`), or logical replication | See below |

- Minor releases never change the storage format and are compatible both ways within a major; always run the latest
  minor of your major. Read the release notes for the few that need an action (reindex, `ALTER EXTENSION UPDATE`).
- Major methods: `pg_upgrade` (minutes with `--link`), dump and restore (hours, simplest, also changes encoding or
  locale if wanted), logical replication to a new cluster (seconds of switch-over, needs the replication restrictions
  below to be acceptable).
- Check the incompatible-change list for every skipped major: [releases-15-19.md](../versions/releases-15-19.md).

## Major upgrade: pg_upgrade

Order: install the new binaries; `initdb` the new cluster (same locale, encoding and checksum setting, not started);
install the extensions' shared objects for the new version (do not run `CREATE EXTENSION`); stop both servers;
`pg_upgrade --check`; `pg_upgrade`; start; run the generated scripts; regenerate statistics; keep the old cluster until
satisfied.

```bash
pg_upgrade --old-datadir=/pg/18/data --new-datadir=/pg/19/data \
	--old-bindir=/usr/lib/postgresql/18/bin --new-bindir=/usr/lib/postgresql/19/bin \
	--jobs=8 --link --check
# rerun without --check to upgrade
vacuumdb --all --analyze-in-stages --missing-stats-only
vacuumdb --all --analyze-only
```

| Mode | Effect | Rollback |
|---|---|---|
| `--copy` (default) | Copies files | Old cluster untouched |
| `--link` (`-k`) | Hard links; fastest and smallest | Safe only until the new cluster starts (remove the `.old` suffix of `global/pg_control` in the old cluster); after that restore from backup |
| `--clone` | Reflink copy (Btrfs, XFS with reflink, APFS) | Old cluster stays usable |
| `--copy-file-range` | `copy_file_range` call (Linux, FreeBSD) | Old cluster untouched |
| `--swap` (since 18) | Moves the data directories; can be fastest with many relations | The old cluster is destructively modified once transfer starts; restore from backup |

- `--check` first, with the same mode option, and it may run while the old server is up. `--jobs` parallelizes file
  transfer and (since 18) the database checks. Use `--sync-method=fsync` with `--swap`.
- Statistics: since 18 `pg_upgrade` carries over most optimizer statistics (`--no-statistics` turns it off); extended
  statistics are not preserved and statistics collected by extensions are not transferred. Still run
  `vacuumdb --all --analyze-in-stages --missing-stats-only` (since 18) for relations without statistics, then
  `vacuumdb --all --analyze-only` so autovacuum has its counters.
- Checksums: `initdb` enables data checksums by default since 18 and `pg_upgrade` needs the same setting on both
  clusters; create the new cluster with `initdb --no-data-checksums` to upgrade a cluster without them, or enable
  checksums offline on the old one first.
- Logical slots and subscriptions are carried over (since 17) only when every member of the old cluster is 17 or
  later; disable subscriptions first, and the new cluster needs `wal_level` of `replica` or higher and enough
  `max_replication_slots`.
- Standbys are not upgraded: rebuild them with `pg_basebackup` or use `rsync` with the documented link-mode procedure.
- Extra checks for 19: `pg_upgrade` refuses clusters with `btree_gist` indexes on `inet`/`cidr` and with CR or LF in
  database, role or tablespace names; reindex full text search and `pg_trgm` indexes and recompute stored `tsvector`
  values afterwards; reindex `fuzzystrmatch`-dependent indexes. See
  [releases-15-19.md](../versions/releases-15-19.md#postgresql-19).
- Test the whole path (extensions, application, `pg_upgrade --check`) on a restored copy before the real window.

## Logical replication

Row-level replication of selected tables between clusters, including across majors. `wal_level = logical` on the
publisher (since 19, `wal_level = replica` is enough: logical decoding switches on while a logical slot exists, and
`effective_wal_level` shows the level in force).

```sql
-- Publisher
CREATE PUBLICATION pub_sales
	FOR TABLE sales.orders (order_id, customer_id, status, created_at) WHERE (status <> 'draft'),
		sales.customers
	WITH (publish = 'insert, update, delete', publish_via_partition_root = TRUE);

CREATE PUBLICATION pub_app FOR TABLES IN SCHEMA app;                          -- since 15
CREATE PUBLICATION pub_all FOR ALL TABLES EXCEPT (TABLE sales.scratch);       -- EXCEPT since 19
CREATE PUBLICATION pub_seq FOR ALL SEQUENCES;                                 -- since 19

-- Subscriber (schema must already exist: DDL is not replicated)
CREATE SUBSCRIPTION sub_sales
	CONNECTION 'host=primary.contoso.example dbname=contoso user=contoso_repl'
	PUBLICATION pub_sales
	WITH (copy_data = TRUE, failover = TRUE);
```

| Feature | Since | Rule |
|---|---|---|
| Row filter `WHERE (...)` | 15 | Rows where the filter is false or null are not published; for `UPDATE`/`DELETE` it may use only replica identity columns; no user-defined functions or non-immutable functions; does not affect `TRUNCATE` |
| Column list | 15 | Must include the replica identity columns when `UPDATE`/`DELETE` are published; cannot be combined with `FOR TABLES IN SCHEMA` |
| `FOR TABLES IN SCHEMA` | 15 | Superuser only (as are `ALL TABLES` and `ALL SEQUENCES`); later tables in the schema join automatically |
| Skip a failing transaction | 15 | `ALTER SUBSCRIPTION ... SKIP (lsn = '...')` |
| Parallel apply | 16 | Subscription `streaming = parallel` (default since 18) |
| Logical decoding on a standby | 16 | Needs `hot_standby_feedback` and `pg_log_standby_snapshot()` for slot creation |
| `origin = none` | 16 | Avoids loops in bidirectional setups |
| Failover slots | 17 | `failover = TRUE` on the subscription; see below |
| `pg_createsubscriber` | 17 | Turns a physical standby into a logical subscriber |
| Generated columns | 18 | `publish_generated_columns` (`none` default, `stored`), or list them in a column list |
| `ALL SEQUENCES`, `EXCEPT`, `REFRESH SEQUENCES` | 19 | See the sequences bullet below |

- Only persistent base and partitioned tables are published; views, materialized views, foreign and unlogged tables
  are not. Large objects and DDL are not replicated: apply schema changes to the subscriber first for additive changes,
  and keep migration scripts in step on both sides.
- `UPDATE` and `DELETE` need a replica identity (primary key by default). `REPLICA IDENTITY FULL` works only if the
  column types have default btree or hash operator classes.
- Partitioned tables replicate per leaf partition unless `publish_via_partition_root = TRUE`.
- Sequences: before 19 only the table rows replicate, so after switch-over set sequences from `max(id)` or copy them
  with `pg_dump`. Since 19: publish them with `FOR ALL SEQUENCES`; `ALTER SUBSCRIPTION ... REFRESH PUBLICATION` adds
  new ones and `ALTER SUBSCRIPTION ... REFRESH SEQUENCES` re-synchronizes the subscribed ones (publisher must be 19 or
  later).
- Failover slots (since 17): create the subscription with `failover = TRUE`; on the primary set
  `synchronized_standby_slots` to the physical slot(s) of the standbys; on each standby set `sync_replication_slots =
  on`, `hot_standby_feedback = on`, `primary_slot_name`, and a `dbname` in `primary_conninfo`. A synced slot is ready
  after failover when `synced AND NOT temporary AND invalidation_reason IS NULL` in `pg_replication_slots`.
- Since 16 subscriptions apply changes as the table owner (the subscription owner needs `SET ROLE` on it); since 15
  tables with row level security need a subscription owner with `BYPASSRLS` or table ownership.
- Monitor with `pg_stat_subscription`, `pg_stat_subscription_stats` (conflict counters since 18), `pg_replication_slots`
  (`restart_lsn`, `wal_status`) and `pg_stat_replication_slots`. An inactive slot retains WAL without limit; cap with
  `max_slot_wal_keep_size` and `idle_replication_slot_timeout` (since 18).
- Upgrade pattern: build the new major, restore the schema with `pg_dump --schema-only`, create publication and
  subscription, wait for sync, stop writes, refresh sequences, switch clients.

## Physical streaming replicas

```sql
-- Primary
CREATE ROLE contoso_repl WITH LOGIN REPLICATION PASSWORD 'change-me';
SELECT pg_create_physical_replication_slot('standby_a_slot');
```

```text
# pg_hba.conf on the primary
host replication contoso_repl 192.0.2.10/32 scram-sha-256
```

```bash
pg_basebackup --host=primary.contoso.example --username=contoso_repl --pgdata=/pg/19/data \
	--wal-method=stream --slot=standby_a_slot --write-recovery-conf
```

```text
# standby postgresql.conf (written or extended by -R into postgresql.auto.conf)
primary_conninfo = 'host=primary.contoso.example user=contoso_repl'
primary_slot_name = 'standby_a_slot'
hot_standby = on
hot_standby_feedback = on          # fewer query conflicts, but a long standby query holds back vacuum on the primary
```

- `standby.signal` in the data directory makes the server a standby; `pg_promote()` or `pg_ctl promote` ends it. The
  `promote_trigger_file` setting was removed in 16.
- Without a slot protect against WAL being recycled with `wal_keep_size` or a WAL archive and `restore_command`. With a
  slot set `max_slot_wal_keep_size` so a dead standby cannot fill `pg_wal`.
- Synchronous replication: `synchronous_standby_names = 'FIRST 1 (standby_a, standby_b)'` (priority) or
  `'ANY 1 (standby_a, standby_b)'` (quorum), with `synchronous_commit` as `on` (default; the standby has flushed),
  `remote_write` or `remote_apply` (visible to queries on the standby). A commit blocks when no listed standby is
  available.
- Read-your-writes on a standby (since 19): after committing on the primary get `pg_current_wal_insert_lsn()`, then on
  the standby run `WAIT FOR LSN '0/0306EE20' WITH (MODE 'standby_replay', TIMEOUT '5s');` as a top-level statement
  (not inside a function, procedure or `DO` block, and not while holding a snapshot). Modes: `standby_replay`
  (default), `standby_write`, `standby_flush`, `primary_flush`; `NO_THROW` returns a status instead of an error.
- Poolers and routing for read replicas: [pgbouncer.md](../libs/pgbouncer/pgbouncer.md); monitoring replication lag
  with `pg_stat_replication` is covered in [catalogs-views.md](../builtins/catalogs-views.md).

## Sources

- https://www.postgresql.org/docs/19/app-pgdump.html
- https://www.postgresql.org/docs/19/app-pgrestore.html
- https://www.postgresql.org/docs/19/app-pgbasebackup.html
- https://www.postgresql.org/docs/19/app-pgcombinebackup.html
- https://www.postgresql.org/docs/19/continuous-archiving.html
- https://www.postgresql.org/docs/19/runtime-config-wal.html
- https://www.postgresql.org/docs/19/upgrading.html
- https://www.postgresql.org/docs/19/pgupgrade.html
- https://www.postgresql.org/docs/19/logical-replication-upgrade.html
- https://www.postgresql.org/docs/19/sql-createpublication.html
- https://www.postgresql.org/docs/19/logical-replication-failover.html
- https://www.postgresql.org/docs/19/logical-replication-restrictions.html
- https://www.postgresql.org/docs/19/logical-replication-sequences.html
- https://www.postgresql.org/docs/19/warm-standby.html
- https://www.postgresql.org/docs/19/sql-wait.html
- https://www.postgresql.org/docs/release/17.0/
- https://www.postgresql.org/docs/release/18.0/
- https://www.postgresql.org/docs/release/19.0/

Verified against PostgreSQL 19.0 on 2026-12-06.
