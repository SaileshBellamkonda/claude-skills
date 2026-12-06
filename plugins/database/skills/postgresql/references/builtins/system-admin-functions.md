# System information and administration functions

Lookup catalog for session info, settings, object lookup, size, lock, signal, backup, replication, statistics, UUID and
random functions; open it when a task needs an exact name, signature, privilege rule or version gate.

Applies to: PostgreSQL 15 to 19 (current to 19.0). In the Since column, `-` means available in every supported version.

## Contents

- [Session information](#session-information)
- [Settings](#settings)
- [Transaction IDs](#transaction-ids)
- [Object lookup](#object-lookup)
- [Definitions, comments and privileges](#definitions-comments-and-privileges)
- [Input validation](#input-validation)
- [Sizes](#sizes)
- [Advisory locks](#advisory-locks)
- [Signals and blocking](#signals-and-blocking)
- [Notify and sleep](#notify-and-sleep)
- [Server control, backup and replication](#server-control-backup-and-replication)
- [Statistics control](#statistics-control)
- [UUID and random](#uuid-and-random)
- [Built-in procedures](#built-in-procedures)
- [Pitfalls](#pitfalls)
- [Sources](#sources)

## Session information

| Name | Signature | Does | Since | Gotcha |
|---|---|---|---|---|
| current_user | `current_user` | role used for permission checks | - | no parentheses; changes under `SET ROLE` and inside `SECURITY DEFINER` routines |
| session_user | `session_user` | role that connected | - | unchanged by `SET ROLE` and by definer routines; the safe audit identity |
| current_role, user | `current_role` | same as `current_user` | - | PostgreSQL does not distinguish them |
| system_user | `system_user` | `auth_method:identity` presented at login | since 16 | NULL under `trust`; keyword, no parentheses |
| current_schema, current_schemas | `current_schema`, `current_schemas(include_implicit boolean)` | first schema on the path, all schemas on the path | - | `current_schema` may carry parentheses; the others may not |
| current_database, current_catalog | `current_database()` | database name | - | `current_catalog` is the standard spelling, no parentheses |
| version | `version()` | descriptive string | - | parse `server_version_num`, not this string |
| pg_backend_pid | `pg_backend_pid()` | PID of this session | - | |
| inet_client_addr, inet_client_port | `inet_client_addr()` | client address and port | - | NULL on a Unix-domain socket |
| pg_postmaster_start_time, pg_conf_load_time | `pg_postmaster_start_time()` | server start, last config load | - | `timestamptz` |
| pg_trigger_depth | `pg_trigger_depth()` | trigger nesting level | - | 0 outside triggers; use it to stop recursive triggers |
| pg_get_loaded_modules | `pg_get_loaded_modules()` | loaded shared-library modules | since 18 | `module_name`, `version` NULL unless the module sets them |

## Settings

| Name | Signature | Does | Gotcha |
|---|---|---|---|
| current_setting | `current_setting(name TEXT [, missing_ok BOOLEAN])` | value of a setting (same as `SHOW`) | unknown name raises an error unless `missing_ok` is true; then NULL |
| set_config | `set_config(name TEXT, new_value TEXT, is_local BOOLEAN)` | set a setting (same as `SET`), returns the value | `is_local = true` lasts to the end of the transaction, `false` to the end of the session; a NULL value resets to default |

- `SET` and `set_config(..., false)` last for the session; `SET LOCAL` and `set_config(..., true)` for the
  transaction; `RESET` returns to the default. Under a transaction-mode pooler only the transaction-local form is safe.
- A custom name such as `app.user` is a placeholder setting: it reads as `''` or NULL after a rollback or on a new
  session, so wrap it: `NULLIF(current_setting('app.user', true), '')`. See
  [audit-and-access.md](../conventions/audit-and-access.md).

```sql
SELECT set_config('app.user', 'alice', true);
SELECT NULLIF(current_setting('app.user', true), '') AS app_user;
```

## Transaction IDs

| Name | Signature | Does | Since | Gotcha |
|---|---|---|---|---|
| pg_current_xact_id | `pg_current_xact_id()` returns `xid8` | current transaction ID | 13 | assigns an ID if none exists; in a subtransaction returns the top-level ID |
| pg_current_xact_id_if_assigned | `pg_current_xact_id_if_assigned()` | same, NULL if unassigned | 13 | use in read-only paths to avoid burning an XID |
| pg_xact_status | `pg_xact_status(xid8)` returns `text` | `in progress`, `committed`, `aborted` | - | NULL when the ID is too old; prepared transactions show as `in progress` |
| pg_current_snapshot | `pg_current_snapshot()` | `pg_snapshot` | 13 | helpers: `pg_snapshot_xmin`, `pg_snapshot_xmax`, `pg_snapshot_xip`, `pg_visible_in_snapshot` |
| txid_current and the `txid_*` family | `txid_current()` returns `bigint` | legacy forms | deprecated | docs: "may be removed from a future release"; use `pg_current_xact_id()` |

## Object lookup

All `to_reg*` functions take `TEXT` and return NULL instead of raising when the object is not found. The text is parsed
as an identifier, so it folds to lowercase unless double-quoted inside the string.

| Name | Returns | Gotcha |
|---|---|---|
| `to_regclass(text)` | `regclass` | tables, views, indexes, sequences; `to_regclass('"Users"')` for a mixed-case name |
| `to_regnamespace(text)` | `regnamespace` | |
| `to_regproc(text)` | `regproc` | NULL if not found or ambiguous |
| `to_regprocedure(text)` | `regprocedure` | give the argument types: `to_regprocedure('sales.fn_total(uuid)')` |
| `to_regoper(text)`, `to_regoperator(text)` | `regoper`, `regoperator` | `to_regoper` is NULL when ambiguous |
| `to_regtype(text)` | `regtype` | a syntax error still raises; a valid but unknown name gives NULL |
| `to_regtypemod(text)` | `integer` (since 17) | -1 when there is no modifier; pair with `format_type()` |
| `to_regrole(text)` | `regrole` | |
| `to_regcollation(text)`, `to_regdatabase(text)` | `regcollation`, `regdatabase` | |

```sql
SELECT to_regclass('sales.orders') IS NOT NULL AS has_orders,
	format_type(to_regtype('varchar(32)'), to_regtypemod('varchar(32)')) AS type_text;
```

A plain cast (`'USERS'::regclass`) raises on a missing name and folds case the same way; use `to_regclass()` in
existence checks. `pg_typeof(expr)` returns the `regtype` of a value.

## Definitions, comments and privileges

| Name | Signature | Does | Gotcha |
|---|---|---|---|
| pg_get_functiondef | `pg_get_functiondef(func oid)` | full `CREATE OR REPLACE FUNCTION` or `PROCEDURE` text | no `pretty` argument; a reconstruction, not the original text |
| pg_get_indexdef | `pg_get_indexdef(index oid [, column integer, pretty boolean])` | `CREATE INDEX` text | pass 0 as `column` for the whole index |
| pg_get_constraintdef | `pg_get_constraintdef(constraint oid [, pretty boolean])` | constraint text | the supported way to read a CHECK expression |
| pg_get_viewdef | `pg_get_viewdef(view oid [, pretty boolean])` | view or matview query | the `text` variant is deprecated |
| pg_get_expr | `pg_get_expr(expr pg_node_tree, relation oid [, pretty])` | decompile a stored expression | pass 0 as the relation when there are no Vars |
| pg_get_serial_sequence | `pg_get_serial_sequence(table text, column text)` | sequence of a serial or identity column | table part folds case, column part is literal |
| pg_get_acl | `pg_get_acl(classid oid, objid oid, objsubid integer)` | ACL of any object | since 18 |
| obj_description, col_description | `obj_description(oid, catalog name)`, `col_description(table oid, column integer)` | comments | the one-argument `obj_description` is deprecated |
| has_table_privilege | `has_table_privilege([user,] table, privilege)` | boolean | privileges: `SELECT`, `INSERT`, `UPDATE`, `DELETE`, `TRUNCATE`, `REFERENCES`, `TRIGGER`, `MAINTAIN` (since 17) |
| has_function_privilege | `has_function_privilege([user,] function, 'EXECUTE')` | boolean | the user `'public'` tests the PUBLIC pseudo-role |
| has_schema_privilege | `has_schema_privilege([user,] schema, 'USAGE')` | boolean | `CREATE` or `USAGE`; comma-separated lists mean "any" |
| pg_has_role | `pg_has_role([user,] role, 'MEMBER' \| 'USAGE' \| 'SET')` | membership | `SET` tests `SET ROLE`; 16 split inherit and set into separate grant options |

Other `has_*_privilege` functions exist for column, database, sequence, type, language, server, tablespace, parameter and
large objects (`has_largeobject_privilege` since 18). `pg_function_is_visible(oid)` and `pg_table_is_visible(oid)` test
search-path visibility; `row_security_active(table)` tests whether RLS applies to the current role.

## Input validation

| Name | Signature | Since | Gotcha |
|---|---|---|---|
| pg_input_is_valid | `pg_input_is_valid(value text, type text)` returns `boolean` | since 16 | `false` for "42000000000" as `integer`; only soft-error-aware types avoid aborting the transaction |
| pg_input_error_info | `pg_input_error_info(value text, type text)` returns `message`, `detail`, `hint`, `sql_error_code` | since 16 | all NULL when the input is valid |

## Sizes

| Name | Signature | Does | Gotcha |
|---|---|---|---|
| pg_total_relation_size | `pg_total_relation_size(regclass)` returns `bigint` | table + TOAST + indexes | equals `pg_table_size + pg_indexes_size` |
| pg_table_size | `pg_table_size(regclass)` | table, TOAST, free space map, visibility map | excludes indexes |
| pg_relation_size | `pg_relation_size(regclass [, fork text])` | one fork | forks: `main`, `fsm`, `vm`, `init`; main fork only by default |
| pg_indexes_size | `pg_indexes_size(regclass)` | all indexes of a table | |
| pg_database_size | `pg_database_size(name \| oid)` | database size | needs CONNECT or `pg_read_all_stats`; raises if missing |
| pg_size_pretty | `pg_size_pretty(bigint \| numeric)` | `kB`, `MB`, `GB` ... | units are powers of 2 (1 kB = 1024 bytes) |
| pg_size_bytes | `pg_size_bytes(text)` | parse `'10 MB'` | valid units: `bytes`, `B`, `kB`, `MB`, `GB`, `TB`, `PB` |

## Advisory locks

Keys are one `bigint` or two `integer` values (separate key spaces). Variants exist for each form.

| Name | Scope | Behaviour |
|---|---|---|
| `pg_advisory_lock(key)` | session | waits; exclusive; calls stack and need as many unlocks |
| `pg_try_advisory_lock(key)` | session | returns `boolean` immediately |
| `pg_advisory_unlock(key)` | session | `boolean`; false plus a warning if not held; `pg_advisory_unlock_all()` releases all |
| `pg_advisory_xact_lock(key)` | transaction | waits; released at commit or rollback; no unlock function |
| `pg_try_advisory_xact_lock(key)` | transaction | `boolean` immediately |
| `*_shared` forms | either | shared mode: does not conflict with other shared locks |

Prefer the `xact` forms: a session-level lock leaks when the pooler hands the connection to another client. Map a
string name to a stable `bigint` key in one place in the code. See
[concurrency-locking.md](../sql/concurrency-locking.md).

## Signals and blocking

| Name | Signature | Does | Gotcha |
|---|---|---|---|
| pg_cancel_backend | `pg_cancel_backend(pid integer)` | cancels the running query | allowed for members of the target role or `pg_signal_backend`; superuser backends only by superusers |
| pg_terminate_backend | `pg_terminate_backend(pid integer, timeout bigint DEFAULT 0)` | ends the session | `timeout` in milliseconds; 0 returns after sending the signal; on timeout warns and returns false |
| pg_blocking_pids | `pg_blocking_pids(pid integer)` returns `integer[]` | sessions blocking this PID | includes soft blocks (queue order); a prepared transaction shows as PID 0; parallel workers can duplicate PIDs |
| pg_safe_snapshot_blocking_pids | `pg_safe_snapshot_blocking_pids(pid integer)` | blockers of a `SERIALIZABLE READ ONLY DEFERRABLE` snapshot | |
| pg_reload_conf | `pg_reload_conf()` | SIGHUP to all processes | validate first with `pg_file_settings` and `pg_hba_file_rules` |
| pg_rotate_logfile | `pg_rotate_logfile()` | switch log file | only with the logging collector |
| pg_log_backend_memory_contexts | `pg_log_backend_memory_contexts(pid integer)` | logs memory contexts | level is one-based since 18 |

Frequent `pg_blocking_pids` calls take the lock manager briefly; poll, do not call per row at high rate.

## Notify and sleep

| Name | Signature | Gotcha |
|---|---|---|
| pg_notify | `pg_notify(channel text, payload text)` | payload under 8000 bytes by default; delivered only at commit; identical channel and payload in one transaction collapse to one event; a transaction that notified cannot be prepared |
| pg_sleep | `pg_sleep(seconds double precision)` | holds all locks while sleeping |
| pg_sleep_for | `pg_sleep_for(interval)` | |
| pg_sleep_until | `pg_sleep_until(timestamptz)` | never wakes early, may wake late |

## Server control, backup and replication

| Name | Signature | Since | Gotcha |
|---|---|---|---|
| pg_backup_start | `pg_backup_start(label text [, fast boolean])` returns `pg_lsn` | 15 | replaced `pg_start_backup`; exclusive mode and `pg_backup_start_time()` were removed in 15 |
| pg_backup_stop | `pg_backup_stop([wait_for_archive boolean])` returns `lsn`, `labelfile`, `spcmapfile` | 15 | write the returned files into the backup, never the live data directory |
| pg_create_restore_point | `pg_create_restore_point(name text)` | - | reuse of a name stops recovery at the first match |
| pg_current_wal_lsn | `pg_current_wal_lsn()` | - | write location; `_insert_lsn` and `_flush_lsn` variants exist |
| pg_wal_lsn_diff | `pg_wal_lsn_diff(lsn1 pg_lsn, lsn2 pg_lsn)` returns `numeric` | - | bytes; use with `pg_stat_replication` for lag |
| pg_is_in_recovery | `pg_is_in_recovery()` | - | true on a standby |
| pg_create_logical_replication_slot | `pg_create_logical_replication_slot(slot_name, plugin [, temporary, twophase, failover])` | `failover` since 17 | the name `pg_conflict_detection` is reserved |
| pg_create_physical_replication_slot | `pg_create_physical_replication_slot(slot_name [, immediately_reserve, temporary])` | - | |
| pg_drop_replication_slot | `pg_drop_replication_slot(slot_name)` | - | an unused slot retains WAL until dropped |
| pg_replication_slot_advance | `pg_replication_slot_advance(slot_name, upto_lsn)` | - | never moves backwards |
| pg_sync_replication_slots | `pg_sync_replication_slots()` | since 17 | standby only; 19 waits for completion; fails while the slotsync worker runs |
| pg_promote | `pg_promote([wait boolean DEFAULT true, wait_seconds integer DEFAULT 60])` | - | standby only |

Slot functions need superuser or `REPLICATION`. See
[backup-upgrade-replication.md](../operations/backup-upgrade-replication.md).

## Statistics control

| Name | Signature | Since | Gotcha |
|---|---|---|---|
| pg_stat_reset | `pg_stat_reset()` | - | resets the current database only and also the counters autovacuum uses: run `ANALYZE` afterwards |
| pg_stat_reset_shared | `pg_stat_reset_shared([target text])` | NULL resets all since 17 | targets: `archiver`, `bgwriter`, `checkpointer`, `io`, `lock` (19), `recovery_prefetch`, `slru`, `wal` |
| pg_stat_reset_single_table_counters | `pg_stat_reset_single_table_counters(oid)` | - | table, index, sequence or matview |
| pg_restore_relation_stats | `pg_restore_relation_stats(VARIADIC kwargs "any")` | since 18 | pairs of name and value: `schemaname`, `relname`, `relpages`, `reltuples`, `relallvisible`, `relallfrozen`; needs `MAINTAIN` or ownership |
| pg_restore_attribute_stats | `pg_restore_attribute_stats(VARIADIC kwargs "any")` | since 18 | needs `schemaname`, `relname`, `attname` or `attnum`, `inherited` |
| pg_clear_relation_stats, pg_clear_attribute_stats | `pg_clear_relation_stats(schemaname, relname)` | since 18 | |
| pg_restore_extended_stats, pg_clear_extended_stats | `pg_restore_extended_stats(VARIADIC kwargs "any")` | since 19 | |

Restored statistics are temporary: autovacuum, `VACUUM` or `ANALYZE` overwrites them. The view side is in
[catalogs-views.md](catalogs-views.md#statistics-views).

## UUID and random

| Name | Signature | Since | Gotcha |
|---|---|---|---|
| gen_random_uuid | `gen_random_uuid()` | 13 | version 4; the pgcrypto copy is obsolete and calls this one |
| uuidv4 | `uuidv4()` | since 18 | alias of `gen_random_uuid()` |
| uuidv7 | `uuidv7([shift interval])` | since 18 | time-ordered; the optional `shift` is documented in 19 (first release not verified); out-of-range results raise |
| uuid_extract_timestamp | `uuid_extract_timestamp(uuid)` returns `timestamptz` | since 17 | versions 1 and 7 only, else NULL; not exactly the creation time |
| uuid_extract_version | `uuid_extract_version(uuid)` returns `smallint` | since 17 | NULL for non-RFC 9562 variants |
| random | `random()` returns `double precision` in [0, 1) | - | not cryptographic; use pgcrypto `gen_random_bytes()` |
| random (range) | `random(min, max)` for `integer`, `bigint`, `numeric` | since 17 | inclusive bounds |
| random (date range) | `random(min, max)` for `date`, `timestamp`, `timestamptz` | since 19 | |
| random_normal | `random_normal([mean double precision [, stddev double precision]])` | since 16 | defaults 0.0 and 1.0 |
| setseed | `setseed(double precision)` | - | argument in [-1, 1]; makes `random*` repeatable per session |

`uuidv7()` keys are index-friendly because they sort by creation time; the default is `DEFAULT uuidv7()` on 18 and later,
`uuid_generate_v4()` from `uuid-ossp` before that. See [data-types.md](../schema/data-types.md).

## Built-in procedures

The documentation lists no built-in procedure that is called with `CALL`: the `pg_*` administration and maintenance
routines are functions invoked with `SELECT`. The `CALL` page uses only a user-defined placeholder. To check a given
server, which also shows procedures that extensions add:

```sql
SELECT p.oid::regprocedure AS routine
FROM pg_catalog.pg_proc AS p
WHERE p.prokind = 'p'
	AND p.pronamespace = 'pg_catalog'::regnamespace;
```

## Pitfalls

| Mistake | Fix |
|---|---|
| `current_setting('app.user')` errors when the setting was never defined | pass `true` as `missing_ok` and wrap in `NULLIF(..., '')` |
| `to_regclass('USERS')` misses `"Users"` | quote inside the string: `to_regclass('"Users"')` |
| `txid_current()` in new code | `pg_current_xact_id()` (returns `xid8`) |
| `pg_advisory_lock` behind a transaction-mode pooler | use `pg_advisory_xact_lock` |
| `pg_terminate_backend(pid)` reports true but the session is still there | pass a timeout in ms and check the result |
| `pg_size_pretty` output parsed as decimal units | units are powers of 2 |
| `pg_stat_reset()` followed by silence | run `ANALYZE`; autovacuum lost its counters |

## Sources

- https://www.postgresql.org/docs/current/functions-info.html
- https://www.postgresql.org/docs/current/functions-admin.html
- https://www.postgresql.org/docs/current/functions-uuid.html
- https://www.postgresql.org/docs/current/functions-math.html
- https://www.postgresql.org/docs/current/functions-datetime.html
- https://www.postgresql.org/docs/current/sql-notify.html
- https://www.postgresql.org/docs/current/sql-call.html
- https://www.postgresql.org/docs/current/monitoring-stats.html
- https://www.postgresql.org/docs/release/15.0/
- https://www.postgresql.org/docs/release/16.0/
- https://www.postgresql.org/docs/release/17.0/
- https://www.postgresql.org/docs/release/18.0/
- https://www.postgresql.org/docs/release/19.0/

Verified against PostgreSQL 19.0 on 2026-12-06.
