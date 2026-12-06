# System catalogs and statistics views

Lookup catalog for pg_catalog tables, information_schema, the statistics views and ready diagnostic queries; open it
when inspecting schema metadata, finding blockers, unused indexes or insecure routines.

Applies to: PostgreSQL 15 to 19 (current to 19.0). Per-column pages carry no version notes; tags come from release notes.

## Contents

- [pg_catalog or information_schema](#pg_catalog-or-information_schema)
- [Key catalogs](#key-catalogs)
- [Roles and privileges](#roles-and-privileges)
- [Statistics views](#statistics-views)
- [Settings and configuration views](#settings-and-configuration-views)
- [Ready queries](#ready-queries)
- [Catalog changes in 16 to 19](#catalog-changes-in-16-to-19)
- [Pitfalls](#pitfalls)
- [Sources](#sources)

## pg_catalog or information_schema

| Aspect | `pg_catalog` | `information_schema` |
|---|---|---|
| Portability | PostgreSQL specific, shaped by the implementation | SQL standard, "portable and remain stable" |
| Completeness | everything, including indexes, extensions, policies, partitions, RLS, generated columns | no PostgreSQL-specific features |
| Visibility | all rows (a few columns hidden, such as role passwords) | only objects the current role owns or has some privilege on; `table_constraints` needs ownership or a privilege other than SELECT |
| Constraint names | `conname` "not necessarily unique" | the standard assumes names unique per schema, so a lookup by name can return several rows |
| On the search path | always implicitly first | no; schema-qualify it |

Default to `pg_catalog` for tooling and checks, and to `information_schema` only for code that must run on several
engines. Join `information_schema` constraint views on schema and table name, not on constraint name alone.
Always schema-qualify catalog objects in examples (`pg_catalog.pg_class`) so a user schema cannot shadow them.

## Key catalogs

| Catalog | Columns and codes that matter |
|---|---|
| `pg_class` | `relkind`: `r` table, `i` index, `S` sequence, `t` TOAST, `v` view, `m` matview, `c` composite, `f` foreign table, `p` partitioned table, `I` partitioned index. `relpersistence`: `p` permanent, `u` unlogged, `t` temporary. `relispartition`, `relrowsecurity`, `relforcerowsecurity`, `reloptions`, `reltuples` (-1 until first vacuum or analyze), `relallfrozen` (since 18) |
| `pg_namespace` | `nspname`, `nspowner`, `nspacl` |
| `pg_attribute` | one row per column. Filter `attnum > 0 AND NOT attisdropped` (system columns are negative, dropped columns stay). `attnotnull`, `attidentity` (`a` always, `d` by default), `attgenerated` (`s` stored, `v` virtual since 18), `atthasdef` |
| `pg_constraint` | `contype`: `c` check, `f` foreign key, `n` not-null (since 18), `p` primary key, `u` unique, `t` constraint trigger, `x` exclusion. `conkey` and `confkey` are `smallint[]` of `attnum`; `convalidated`, `conenforced` (since 18), `confdeltype` (`a` no action, `r` restrict, `c` cascade, `n` set null, `d` set default), `conperiod` (18) |
| `pg_index` | `indrelid`, `indexrelid`, `indkey` (`int2vector`, 0 means expression), `indnkeyatts`, `indisunique`, `indisprimary`, `indisexclusion`, `indisvalid`, `indisready`, `indpred` (partial), `indnullsnotdistinct` (15), `indisreplident` |
| `pg_proc` | `prokind`: `f` function, `p` procedure, `a` aggregate, `w` window. `prosecdef` (definer), `proconfig` (per-function settings such as `search_path=...`), `proacl`, `proowner`, `provolatile` (`i`, `s`, `v`), `proparallel` (`s`, `r`, `u`), `proleakproof`, `prosqlbody` |
| `pg_depend` | `deptype`: `n` normal, `a` auto, `i` internal, `P`/`S` partition, `e` extension member, `x` auto-extension |
| `pg_extension` | `extname`, `extversion`, `extnamespace`, `extrelocatable` |
| `pg_type` | `typtype`: `b` base, `c` composite, `d` domain, `e` enum, `p` pseudo, `r` range, `m` multirange; `typcategory` letters |
| `pg_description` | `objoid`, `classoid`, `objsubid` (column number for column comments); shared objects use `pg_shdescription` |
| `pg_trigger` | `tgenabled`: `O` origin and local, `D` disabled, `R` replica, `A` always; `tgisinternal` marks constraint triggers |
| `pg_policy` | `polcmd`: `r` select, `a` insert, `w` update, `d` delete, `*` all; applies only while `pg_class.relrowsecurity` is set |

Several `pg_class` booleans are maintained lazily (`relhasindex` stays true after `DROP INDEX` until VACUUM clears it).
Use `pg_get_constraintdef()` and `pg_get_indexdef()` instead of parsing `conbin` or `indexprs`
([system-admin-functions.md](system-admin-functions.md#definitions-comments-and-privileges)).

## Roles and privileges

| Object | Notes |
|---|---|
| `pg_roles` | public view of `pg_authid` with the password masked (`********`); has `rolconfig`, which `pg_authid` lacks |
| `pg_authid` | `rolpassword`, `rolcanlogin`, `rolbypassrls`; readable only by superusers; MD5 passwords are deprecated, SCRAM stores `SCRAM-SHA-256$...` |
| `pg_auth_members` | `roleid`, `member`, `grantor`, `admin_option`, `inherit_option` and `set_option` (grant options since 16) |
| `pg_db_role_setting` | per-role and per-database settings behind `ALTER ROLE ... SET` |

See [roles-privileges.md](../security/roles-privileges.md).

## Statistics views

Dynamic views describe live activity; collected views accumulate counters until reset.

| View | Use | Since |
|---|---|---|
| `pg_stat_activity` | sessions: `pid`, `leader_pid`, `usename`, `application_name`, `state`, `wait_event_type`, `wait_event`, `xact_start`, `query_start`, `state_change`, `backend_xid`, `backend_xmin`, `query_id`, `query`, `backend_type` | - |
| `pg_locks` | held and awaited locks; `granted`, `fastpath`, `waitstart`; pair with `pg_blocking_pids()` | - |
| `pg_stat_user_tables` | `seq_scan`, `idx_scan`, `n_live_tup`, `n_dead_tup`, `n_mod_since_analyze`, `last_autovacuum`, `last_autoanalyze`, `n_tup_newpage_upd` (16), `last_seq_scan` and `last_idx_scan` (16), `total_vacuum_time` and siblings (18), `stats_reset` (19) | - |
| `pg_stat_user_indexes` | `idx_scan`, `last_idx_scan` (16), `idx_tup_read`, `idx_tup_fetch`, `stats_reset` (19) | - |
| `pg_statio_user_tables` | `heap_blks_read`, `heap_blks_hit`, `idx_blks_*`, `toast_blks_*` | - |
| `pg_stat_database` | commits, rollbacks, deadlocks, `temp_bytes`, session times; `parallel_workers_to_launch` and `parallel_workers_launched` (18) | - |
| `pg_stat_io` | I/O by `backend_type`, `object`, `context`: reads, writes, hits, evictions, fsyncs; `read_bytes`, `write_bytes`, `extend_bytes` replace `op_bytes` (18); times need `track_io_timing` | since 16 |
| `pg_stat_checkpointer` | `num_timed`, `num_requested`, `num_done` (18), `write_time`, `sync_time`, `buffers_written`, `slru_written` (18) | since 17 |
| `pg_stat_bgwriter` | `buffers_clean`, `maxwritten_clean`, `buffers_alloc`; checkpoint columns moved out in 17 | - |
| `pg_stat_wal` | `wal_records`, `wal_fpi`, `wal_bytes`, `wal_buffers_full`, `wal_fpi_bytes` (19); the write and sync columns went to `pg_stat_io` in 18 | - |
| `pg_stat_lock` | per lock type: `waits`, `wait_time`, `fastpath_exceeded` | since 19 |
| `pg_stat_recovery` | one row on a standby: replay LSNs, `pause_state`, `promote_triggered` | since 19 |
| `pg_stat_progress_vacuum` | `phase`, `heap_blks_scanned`, `delay_time` (18), `mode` and `started_by` (19) | - |
| `pg_stat_progress_create_index` | `command`, `phase`, `blocks_done`, `tuples_done`, `lockers_done` | - |
| `pg_stat_progress_copy` | `bytes_processed`, `tuples_processed`, `tuples_skipped` (17) | - |
| `pg_stat_progress_repack` | progress of REPACK, CLUSTER and VACUUM FULL; `pg_stat_progress_cluster` stays for compatibility | since 19 |
| `pg_stat_autovacuum_scores` | per-table autovacuum scores and decisions | since 19 |
| `pg_stat_replication`, `pg_stat_replication_slots`, `pg_stat_subscription_stats` | replication lag and slot counters (19 renames `sync_error_count` to `sync_table_error_count`) | - |
| `pg_stat_statements` | extension view, see [contrib-modules.md](../extensions/contrib-modules.md#pg_stat_statements) | - |

Reset functions are in [system-admin-functions.md](system-admin-functions.md#statistics-control). Counters are cumulative
since the last reset or crash; compare two samples rather than reading one absolute value, and read `stats_reset`
(`pg_stat_database`, and the per-table views since 19) to know the window. `pg_stat_user_tables.n_live_tup` and
`reltuples` are estimates.

## Settings and configuration views

| View | Use |
|---|---|
| `pg_settings` | `name`, `setting`, `unit`, `context`, `source`, `sourcefile`, `pending_restart`; `context` runs `internal`, `postmaster`, `sighup`, `superuser-backend`, `backend`, `superuser`, `user` |
| `pg_file_settings` | contents of the config files and parse errors (`error`, `applied`); superuser only |
| `pg_hba_file_rules` | parsed `pg_hba.conf` with `error` per line; check before `pg_reload_conf()` |
| `pg_available_extensions` | `name`, `default_version`, `installed_version`, `comment`; `location` since 19 |
| `pg_prepared_xacts` | forgotten two-phase transactions that hold locks and block vacuum |
| `pg_stats` | planner statistics per column; 19 adds `tableid` and `attnum` |

## Ready queries

Blocking chains (a blocker with PID 0 is a prepared transaction):

```sql
SELECT a.pid AS blocked_pid,
	a.usename,
	pg_catalog.pg_blocking_pids(a.pid) AS blocked_by,
	now() - a.query_start AS waiting_for,
	a.wait_event_type,
	left(a.query, 80) AS query
FROM pg_catalog.pg_stat_activity AS a
WHERE cardinality(pg_catalog.pg_blocking_pids(a.pid)) > 0
ORDER BY waiting_for DESC;
```

Long-running transactions (they hold back vacuum through `backend_xmin`):

```sql
SELECT a.pid, a.usename, a.state, now() - a.xact_start AS xact_age, a.backend_xmin, left(a.query, 80) AS query
FROM pg_catalog.pg_stat_activity AS a
WHERE a.xact_start IS NOT NULL
	AND a.pid <> pg_catalog.pg_backend_pid()
ORDER BY a.xact_start
LIMIT 20;
```

Unused indexes (counters restart on reset or crash; check `last_idx_scan`, since 16, and `stats_reset`, since 19, and
observe a full business cycle before dropping):

```sql
SELECT s.schemaname, s.relname, s.indexrelname, s.idx_scan, s.last_idx_scan,
	pg_catalog.pg_size_pretty(pg_catalog.pg_relation_size(s.indexrelid)) AS index_size
FROM pg_catalog.pg_stat_user_indexes AS s
JOIN pg_catalog.pg_index AS i ON i.indexrelid = s.indexrelid
WHERE s.idx_scan = 0
	AND NOT i.indisunique
	AND NOT i.indisprimary
	AND NOT i.indisexclusion
	AND NOT i.indisreplident
ORDER BY pg_catalog.pg_relation_size(s.indexrelid) DESC;
```

Foreign keys without a supporting index (`indkey` is an `int2vector`: cast with `::int2[]`; the index prefix of the same
length must cover the FK columns):

```sql
SELECT c.conrelid::regclass AS table_name, c.conname
FROM pg_catalog.pg_constraint AS c
WHERE c.contype = 'f'
	AND NOT EXISTS (
		SELECT 1
		FROM pg_catalog.pg_index AS i
		WHERE i.indrelid = c.conrelid
			AND i.indpred IS NULL
			AND i.indnkeyatts >= cardinality(c.conkey)
			AND c.conkey @> (
				SELECT array_agg(u.attnum)
				FROM unnest(i.indkey::int2[]) WITH ORDINALITY AS u(attnum, ord)
				WHERE u.ord <= cardinality(c.conkey)
			)
	);
```

Definer routines without a pinned `search_path` (see [routines.md](../conventions/routines.md)):

```sql
SELECT p.oid::regprocedure AS routine, pg_catalog.pg_get_userbyid(p.proowner) AS owner
FROM pg_catalog.pg_proc AS p
JOIN pg_catalog.pg_namespace AS n ON n.oid = p.pronamespace
WHERE p.prosecdef
	AND n.nspname NOT IN ('pg_catalog', 'information_schema')
	AND NOT EXISTS (
		SELECT 1
		FROM unnest(coalesce(p.proconfig, ARRAY[]::TEXT[])) AS c(setting)
		WHERE c.setting LIKE 'search_path=%'
	);
```

Routines that PUBLIC can execute (the default grant), excluding extension members:

```sql
SELECT p.oid::regprocedure AS routine, p.prokind
FROM pg_catalog.pg_proc AS p
JOIN pg_catalog.pg_namespace AS n ON n.oid = p.pronamespace
WHERE n.nspname NOT IN ('pg_catalog', 'information_schema')
	AND pg_catalog.has_function_privilege('public', p.oid, 'EXECUTE')
	AND NOT EXISTS (
		SELECT 1
		FROM pg_catalog.pg_depend AS d
		WHERE d.classid = 'pg_catalog.pg_proc'::regclass
			AND d.objid = p.oid
			AND d.deptype = 'e'
	);
```

Invalid indexes left by a failed `CREATE INDEX CONCURRENTLY` (drop and recreate them):

```sql
SELECT i.indexrelid::regclass AS index_name, i.indrelid::regclass AS table_name
FROM pg_catalog.pg_index AS i
WHERE NOT i.indisvalid;
```

## Catalog changes in 16 to 19

| Change | Version |
|---|---|
| `pg_auth_members.inherit_option` and `set_option` from `GRANT ... WITH INHERIT` and `WITH SET` | 16 |
| `pg_stat_io`, `last_seq_scan`, `last_idx_scan`, `n_tup_newpage_upd` | 16 |
| `pg_stat_checkpointer` created; checkpoint columns leave `pg_stat_bgwriter`; `pg_wait_events` added | 17 |
| `pg_constraint.contype = 'n'`: NOT NULL constraints are stored and nameable; `attnotnull` now means "possibly invalid" | 18 |
| `pg_constraint.conenforced` (`NOT ENFORCED` for CHECK and foreign keys) | 18 |
| `pg_attribute.attgenerated = 'v'`: virtual generated columns, now the default for generated columns | 18 |
| `pg_class.relallfrozen`; `pg_attribute.attcacheoff` removed; `pg_stat_io` byte columns replace `op_bytes`; `pg_aios` view | 18 |
| `pg_stat_lock`, `pg_stat_recovery`, `pg_stat_progress_repack`, `pg_stat_autovacuum_scores`, `stats_reset` on table and index views, `location` on `pg_available_extensions` | 19 |
| wait event type `BUFFERPIN` renamed `BUFFER`, event `BufferPin` renamed `BufferCleanup` | 19 |

On 18 and later `attnotnull` can be true for a not-null constraint that is not yet validated; read `pg_constraint`
(`contype = 'n'`) for its name and `convalidated`. Code that assumes `attgenerated` is `s` breaks on virtual columns.

## Pitfalls

| Mistake | Fix |
|---|---|
| `WHERE relname = 'USERS'` matches nothing | identifiers fold to lowercase; use `to_regclass('sales.users')` or compare the exact stored name |
| Counting columns without `attnum > 0 AND NOT attisdropped` | system and dropped columns are in `pg_attribute` |
| Looking up a constraint by name in `information_schema` returns two rows | match schema and table as well |
| `information_schema.columns` misses columns of tables the role cannot touch | use `pg_catalog` for audits run by an unprivileged role |
| Dropping an index with `idx_scan = 0` after a restart | the counters were reset; check `stats_reset` and `last_idx_scan` |
| `pg_stat_statements` queried before it is created | add it to `shared_preload_libraries`, restart, then `CREATE EXTENSION` |
| Reading `pg_stat_activity.query` for other roles as a non-superuser | the text is hidden unless `pg_read_all_stats` |

## Sources

- https://www.postgresql.org/docs/current/catalogs-overview.html
- https://www.postgresql.org/docs/current/catalog-pg-class.html
- https://www.postgresql.org/docs/current/catalog-pg-attribute.html
- https://www.postgresql.org/docs/current/catalog-pg-constraint.html
- https://www.postgresql.org/docs/current/catalog-pg-index.html
- https://www.postgresql.org/docs/current/catalog-pg-proc.html
- https://www.postgresql.org/docs/current/catalog-pg-depend.html
- https://www.postgresql.org/docs/current/view-pg-roles.html
- https://www.postgresql.org/docs/current/catalog-pg-auth-members.html
- https://www.postgresql.org/docs/current/information-schema.html
- https://www.postgresql.org/docs/current/monitoring-stats.html
- https://www.postgresql.org/docs/current/progress-reporting.html
- https://www.postgresql.org/docs/current/view-pg-locks.html
- https://www.postgresql.org/docs/current/view-pg-settings.html
- https://www.postgresql.org/docs/current/pgstatstatements.html
- https://www.postgresql.org/docs/release/16.0/
- https://www.postgresql.org/docs/release/17.0/
- https://www.postgresql.org/docs/release/18.0/
- https://www.postgresql.org/docs/release/19.0/

Verified against PostgreSQL 19.0 on 2026-12-06.
