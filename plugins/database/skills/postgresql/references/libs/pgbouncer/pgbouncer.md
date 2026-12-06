# PgBouncer

Connection pooling with PgBouncer: pool modes, what breaks under transaction pooling, prepared statements, authentication, sizing and the admin console.

Applies to: PgBouncer 1.26 on PostgreSQL 15 to 19

## Contents

- [What it is and when to choose it](#what-it-is-and-when-to-choose-it)
- [Pool modes](#pool-modes)
- [What breaks under transaction pooling](#what-breaks-under-transaction-pooling)
- [Safe per-request state](#safe-per-request-state)
- [Prepared statements](#prepared-statements)
- [Authentication](#authentication)
- [Sizing](#sizing)
- [application_name and startup parameters](#application_name-and-startup-parameters)
- [Admin console](#admin-console)
- [Version notes](#version-notes)
- [Gotchas](#gotchas)
- [Sources](#sources)

## What it is and when to choose it

PgBouncer is a lightweight pooler that multiplexes many client connections onto few server connections. Choose it when
the number of application connections (many instances, serverless, long-lived idle clients) exceeds what
`max_connections` can serve. If the application already holds a small bounded pool (tens of connections in total), a
pooler adds a failure point and the session-state limits below for no gain.

## Pool modes

`pool_mode` (default `session`), settable globally, per database or per user.

| Mode | A server connection returns to the pool when |
|---|---|
| `session` | the client disconnects; all session features work |
| `transaction` | the transaction ends; the usual choice for large client counts |
| `statement` | each query ends; multi-statement transactions are rejected (autocommit only; meant for PL/Proxy style routing) |

## What breaks under transaction pooling

The feature map has two columns, session and transaction pooling:

| Feature | Session | Transaction |
|---|---|---|
| Startup parameters (a tracked set) | yes | yes |
| `SET` / `RESET` | yes | never |
| `LISTEN` | yes | never |
| `NOTIFY` | yes | yes |
| `WITHOUT HOLD` cursor | yes | yes |
| `WITH HOLD` cursor | yes | never |
| Protocol-level prepared statements | yes | yes, if `max_prepared_statements` is non-zero |
| SQL `PREPARE` / `DEALLOCATE` | yes | never |
| `ON COMMIT DROP` temp tables | yes | yes |
| `PRESERVE ROWS` / `DELETE ROWS` temp tables | yes | never |
| `LOAD` | yes | never |
| Session-level advisory locks | yes | never |

Consequences: use `pg_advisory_xact_lock`, not `pg_advisory_lock`; run `LISTEN` on a direct or session-pooled connection;
create temp tables with `ON COMMIT DROP`; do not rely on a session `SET search_path` or `SET ROLE` (use a `SET search_path`
clause on the routine, or `SET LOCAL` inside the transaction). `server_reset_query` is not used in transaction mode, so
state leaks to the next client if the application sets session state anyway; `server_reset_query_always = 1` resets after
every transaction and is a workaround, not a design.

## Safe per-request state

Everything per request must live inside the transaction, so the server connection can be reused by anyone afterwards.

```sql
BEGIN;
SELECT set_config('app.user', 'alice@contoso.example', true);   -- true = local to this transaction
CALL sales.sp_close_order($1, NULL);
COMMIT;
```

`SET LOCAL app.user = '...'` is equivalent but cannot take a bind parameter; `set_config(..., true)` can, so prefer it. Read
it with `current_setting('app.user', true)`. Outside a transaction block `is_local = true` lasts one statement only. This is the
audit identity pattern in [audit-and-access.md](../../conventions/audit-and-access.md).

## Prepared statements

`max_prepared_statements` makes PgBouncer track protocol-level named prepared statements (the Parse, Bind, Execute messages
drivers use) and replay them on whichever server connection a transaction lands on. The value is the per-server-connection
LRU size.

| Release | Behavior |
|---|---|
| PgBouncer 1.21 | introduced, default `0` (off) |
| PgBouncer 1.22 | `DEALLOCATE ALL` and `DISCARD ALL` supported |
| PgBouncer 1.24 | default `200` (on) |

- SQL-level `PREPARE`, `EXECUTE`, `DEALLOCATE` are not tracked; do not use them through transaction pooling.
- A migration that changes a result type can yield `cached plan must not change result type`; run `RECONNECT` on the pool.
- Older PgBouncer or `max_prepared_statements = 0`: configure the driver for unnamed statements (see
  [client-drivers.md](../drivers/client-drivers.md)).

## Authentication

| `auth_type` | Use |
|---|---|
| `scram-sha-256` | clients authenticate with SCRAM; `auth_file` or `auth_query` holds SCRAM secrets (preferred) |
| `md5` (default) | uses SCRAM automatically when the stored secret is SCRAM |
| `hba` | methods per `auth_hba_file` |
| `cert`, `ldap`, `pam` | certificate, LDAP (1.25+), PAM |
| `plain` | clear text, deprecated |
| `trust`, `any` | no authentication; never on a reachable port |

`auth_user` is the account that runs `auth_query` for users missing from `auth_file`. Prefer a `SECURITY DEFINER` function
over direct `pg_authid` access.

```sql
CREATE FUNCTION app.fn_pooler_auth(p_username TEXT)
RETURNS TABLE (usename TEXT, passwd TEXT)
LANGUAGE plpgsql
SECURITY DEFINER
SET search_path = pg_catalog, pg_temp
AS $BODY$
BEGIN
	RETURN QUERY
	SELECT r.rolname::TEXT, r.rolpassword
	FROM pg_catalog.pg_authid r
	WHERE r.rolname = p_username
		AND r.rolcanlogin
		AND (r.rolvaliduntil IS NULL OR r.rolvaliduntil > now());
END;
$BODY$;

ALTER FUNCTION app.fn_pooler_auth(TEXT) OWNER TO contoso_owner;   -- the owner must be able to read pg_authid (superuser or equivalent)
REVOKE ALL ON FUNCTION app.fn_pooler_auth(TEXT) FROM PUBLIC;
GRANT EXECUTE ON FUNCTION app.fn_pooler_auth(TEXT) TO contoso_pooler_auth;
```

```ini
[pgbouncer]
auth_type = scram-sha-256
auth_user = contoso_pooler_auth
auth_query = SELECT usename, passwd FROM app.fn_pooler_auth($1)
```

The default `auth_query` honours `VALID UNTIL` since 1.24.1. SCRAM passthrough (server login reuses the stored secret) works
only when client auth is SCRAM, the database entry has no forced `user`, and the secrets match exactly (salt and
iterations). On a managed service that hides `pg_authid`, store the SCRAM secret in the userlist.

## Sizing

| Setting | Default | Meaning |
|---|---|---|
| `max_client_conn` | 100 | client connections accepted; raise the OS file descriptor limit with it |
| `default_pool_size` | 20 | server connections per user and database pair (`0` = unlimited since 1.24) |
| `min_pool_size` | 0 | pool kept warm |
| `reserve_pool_size`, `reserve_pool_timeout` | 0, 5.0 s | extra connections when clients wait |
| `max_db_connections` | 0 | cap per database across pools |
| `max_user_connections` | 0 | cap per user across pools |
| `query_wait_timeout` | 120 s | queued client is disconnected after this |
| `server_idle_timeout`, `server_lifetime` | 600 s, 3600 s | recycle idle and old server connections |

Rule: `(pools per database) x default_pool_size` plus direct connections (admin, migrations, replication) must stay under
the server's `max_connections` minus reserved superuser slots. Size pools to what the server can run concurrently (about
2 to 4 times CPU cores), not to the number of clients. Rising `maxwait` in `SHOW POOLS` means the pool is too small or
transactions are too long.

## application_name and startup parameters

- `application_name` is a tracked parameter: set it as a startup parameter (connection string key) and PgBouncer forwards and
  re-applies it per server connection. `SET application_name` outside the tracked set is not safe in transaction mode.
- Other unknown startup parameters (`options`, `extra_float_digits`) are rejected unless listed in `ignore_startup_parameters`.
  Use `track_extra_parameters` to add parameters to the tracked set.
- `application_name_add_host = 1` appends the client host and port at connection start, so the server log and
  `pg_stat_activity` show the real client, not the pooler (otherwise `pg_hba.conf` and logs only see PgBouncer's address).
  Later `SET` is not altered.

## Admin console

`psql -p 6432 pgbouncer` as a user in `admin_users` (all commands) or `stats_users` (`SHOW` only); simple query protocol only.

| Command | Use |
|---|---|
| `SHOW POOLS`, `SHOW STATS`, `SHOW SERVERS`, `SHOW CLIENTS`, `SHOW DATABASES`, `SHOW CONFIG` | state and counters |
| `RELOAD` | re-read config, `auth_file`, `auth_hba_file` |
| `PAUSE [db]` then `RESUME [db]` | drain server connections for a failover or restart of the server |
| `RECONNECT [db]` | close server connections after release (after a migration changed result types) |
| `KILL [db]`, `KILL_CLIENT id` | drop clients (`KILL_CLIENT` is admin only) |
| `SHUTDOWN WAIT_FOR_CLIENTS` | graceful stop (SIGTERM does this since 1.23) |

## Version notes

Current release 1.26.1 (2026-10-14).

| Release | Change |
|---|---|
| 1.21 | `max_prepared_statements` |
| 1.22 | per-database `auth_query` |
| 1.23 | SIGTERM is a safe shutdown (use SIGQUIT for immediate) |
| 1.24 | prepared statements on by default; `KILL_CLIENT`; `default_pool_size = 0` unlimited |
| 1.25 | LDAP auth; `transaction_timeout`; `query_wait_notify` |
| 1.26 | all server-reported parameters tracked by default; `pool_idle_timeout`; removed `-R` online restart, `SUSPEND` and `SHOW FDS` |

Several 1.24 to 1.26 releases fix security issues in authentication parsing; keep to the latest patch release.

## Gotchas

| Mistake | Fix |
|---|---|
| `SET app.user = ...` on a transaction-pooled connection | Use `set_config('app.user', $1, true)` inside the transaction |
| Session advisory lock through transaction pooling | `pg_advisory_xact_lock`, or a session-pooled or direct connection |
| `LISTEN` through transaction pooling | Use a direct connection or a session-mode pool for listeners |
| Named prepared statements fail after a restart or with `max_prepared_statements = 0` | Enable it (1.21+) or set the driver to unnamed or simple statements |
| `unsupported startup parameter: options` | Add it to `ignore_startup_parameters` or use `SET LOCAL` in the transaction |
| Pool exhaustion shows as app timeouts | Check `SHOW POOLS` `maxwait`; shorten transactions before raising `default_pool_size` |
| Server `pg_hba.conf` and log show only the pooler | Use `application_name_add_host`, and authenticate clients at the pooler |
| Using `-R`, `SUSPEND` or `SHOW FDS` scripts on 1.26 | Removed; use multiple processes with `so_reuseport` and `PAUSE`/`RESUME` |
| `auth_type = plain` | Deprecated; use `scram-sha-256` |

## Sources

- https://www.pgbouncer.org/config.html
- https://www.pgbouncer.org/features.html
- https://www.pgbouncer.org/usage.html
- https://www.pgbouncer.org/changelog.html
- https://www.pgbouncer.org/install.html

Verified against PgBouncer 1.26.1 on 2026-12-06.
