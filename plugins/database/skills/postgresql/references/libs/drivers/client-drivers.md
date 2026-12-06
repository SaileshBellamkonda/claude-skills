# Client drivers

Database-side view of popular PostgreSQL client libraries: placeholders, application_name, per-transaction settings, procedure and cursor calls, COPY, LISTEN, pooling and type mapping.

Applies to: PostgreSQL 15 to 19; drivers at the versions in the table below (ORM and application-side code stay with the language skills when installed)

## Contents

- [Versions and comparison](#versions-and-comparison)
- [Database-side patterns that work on any driver](#database-side-patterns-that-work-on-any-driver)
- [Pooler and prepared statements](#pooler-and-prepared-statements)
- [Npgsql](#npgsql)
- [node-postgres](#node-postgres)
- [postgres.js](#postgresjs)
- [psycopg 3](#psycopg-3)
- [sqlx and tokio-postgres](#sqlx-and-tokio-postgres)
- [pgx](#pgx)
- [PgJDBC](#pgjdbc)
- [Gotchas](#gotchas)
- [Sources](#sources)

## Versions and comparison

| Driver | Version (date) | Placeholders | application_name | Built-in pool |
|---|---|---|---|---|
| Npgsql (.NET) | 11.0.0 (2026-11-20) | `$1` (recommended since 6.0); `@name` is rewritten to positional | `Application Name=Contoso.Api` | yes, `NpgsqlDataSource`, max 100 |
| node-postgres `pg` | 8.23.1 (2026-09-30) | `$1` | `application_name` option or URL parameter | `pg.Pool`, max 10 |
| postgres.js | 4.2.0 (2026-11-29) | tagged template, each `${}` becomes a parameter | `connection: { application_name }` or `PGAPPNAME` | yes, max 10 |
| psycopg 3 | 3.3.9 (2026-11-12), pool 3.3.3 | `%s`, `%(name)s`, literal `%%` | libpq keyword `application_name=...` | separate package `psycopg_pool` |
| sqlx (Rust) | 0.9.1 (2026-11-18) | `$1` with `.bind()` | `PgConnectOptions::application_name` | `PgPool` |
| tokio-postgres (Rust) | 0.7.19 (2026-12-03) | `$1` | `Config::application_name` | none (external crates) |
| pgx v5 (Go) | v5.13.0 (2026-11-11) | `$1`; `@name` with `pgx.NamedArgs` | URL `?application_name=` or runtime params | `pgxpool`, max = greater of 4 and CPU count |
| PgJDBC | 42.7.15 (2026-11-23) | `?` | `ApplicationName=...` (default is the driver name) | none good; use an external pool |

| Driver | COPY | LISTEN (needs a dedicated, never pooled connection) |
|---|---|---|
| Npgsql | `BeginBinaryImport` and `BeginBinaryExport`; call `Complete()` or the import rolls back | `Notification` event plus `WaitAsync()` |
| node-postgres | package `pg-copy-streams` on a checked-out client | `client.on('notification')` after `LISTEN` |
| postgres.js | `.writable()` for `COPY ... FROM STDIN`, `.readable()` for `TO STDOUT` | `sql.listen(channel, fn)` opens its own connection |
| psycopg 3 | `cursor.copy(...)`, `write_row`, `rows()` | autocommit connection, `conn.notifies()` |
| sqlx | `copy_in_raw` (must `finish` or `abort`), `copy_out_raw` | `PgListener` |
| tokio-postgres | `copy_in` (must finish) and `copy_out` | drive the connection with `poll_message` |
| pgx | `CopyFrom` (binary only; register column types) | `WaitForNotification` on an acquired conn |
| PgJDBC | `PGConnection.getCopyAPI()` then `copyIn`, `copyOut` | `getNotifications()` polls; no push |

## Database-side patterns that work on any driver

Per-request identity inside the transaction (see [audit-and-access.md](../../conventions/audit-and-access.md)):

```sql
BEGIN;
SELECT set_config('app.user', $1, true);
CALL sales.sp_close_order($2, NULL);
COMMIT;
```

- Open one transaction on one connection and run both statements on it; with a pool, never `pool.query` for this.
- Procedure with `INOUT` or `OUT` parameters: the driver sends `CALL sales.sp_x($1, NULL)` as a query. The server returns one
  row with a column per output parameter; arguments for `OUT` parameters are not evaluated, so `NULL` is customary.
  Read that row; do not look for a return value or output-parameter API.
- A procedure that issues `COMMIT` must be called outside a transaction block (autocommit), and cannot be a `SECURITY DEFINER`
  procedure or have a `SET` clause (see [routines.md](../../conventions/routines.md)).
- Refcursor: the routine returns the cursor name; in the same transaction run `FETCH ALL IN "<name>"`. The portal closes at
  commit or rollback, so keep the transaction open until fetched.
- Types: send explicit casts when the driver sends untyped or text values: `$1::uuid`, `$2::timestamptz`, `$3::jsonb`,
  `$4::int[]`. Match arrays with `col = ANY($1)`; there is no `IN ($1)` for a list.
- Identifiers cannot be parameters; build them with the driver's identifier quoting, never string concatenation.

## Pooler and prepared statements

Drivers prepare statements by name per connection. Behind PgBouncer transaction pooling that needs `max_prepared_statements`
(PgBouncer 1.21+, default 200 from 1.24); see [pgbouncer.md](../pgbouncer/pgbouncer.md). Otherwise use the unnamed or
simple mode:

| Driver | Setting for a pooler without prepared-statement tracking |
|---|---|
| Npgsql | `Pooling=false`, or `No Reset On Close=true` with transaction pooling (skips `DISCARD ALL`); `Max Auto Prepare` defaults to 0 |
| node-postgres | do not pass `name` in the query config (named statements are per connection) |
| postgres.js | `prepare: false`; also cannot `LISTEN` (use a direct connection) |
| psycopg 3 | `prepare_threshold=None`; 3.2+ works with PgBouncer 1.22+ when `max_prepared_statements` is above 0 and libpq is 17+ |
| sqlx | `.persistent(false)` on the query |
| tokio-postgres | named statements `s0`, `s1`; use `simple_query` or `batch_execute`, or session pooling |
| pgx | `QueryExecModeExec` for old PgBouncer; default `QueryExecModeCacheStatement` needs 1.21+ with the setting on; `DescribeExec` not for transaction pooling; avoid `SimpleProtocol` |
| PgJDBC | `prepareThreshold=0` disables server-prepared statements (default 5) |

Session state set at connect (`SET search_path`, `SET ROLE`) is lost under transaction pooling and leaks between requests
in a driver pool; per-request state belongs in `set_config(..., true)`.

## Npgsql

- Build one `NpgsqlDataSource` and reuse it; `new NpgsqlConnection` is discouraged since 7.0. Closing a pooled connection resets
  state with `DISCARD ALL` on next use.
- Multiplexing was removed in 11.0; delete `Multiplexing` from connection strings and do not recommend it.
- `CommandType.StoredProcedure` emits `CALL` since 7.0 (docs prefer writing the `CALL` yourself). Docs show only `CALL proc($1, $2)`;
  the INOUT row semantics are those of the database, not documented by Npgsql.
- `timestamptz` needs a UTC `DateTime` or `DateTimeOffset` with offset 0; a non-UTC `DateTime` throws. `date` and `time` map to
  `DateOnly` and `TimeOnly` since 10.0. `uuid` maps to `Guid`.
- A `string` sent for `jsonb` must set `NpgsqlDbType.Jsonb`, otherwise it is sent as `text` and fails; POCO mapping needs
  `EnableDynamicJson()` (8.0+). Arrays: `NpgsqlDbType.Array | NpgsqlDbType.Integer`.
- `Maximum Pool Size` 100, `Connection Lifetime` 3600 s since 9.0. Plan against the server `max_connections` across instances.

## node-postgres

- `pool.query` for single statements; for transactions check out a client (`pool.connect()`), run `BEGIN`, the statements and
  `COMMIT` on that client, release in `finally`. Never run a transaction through `pool.query`.
- `bigint` and `numeric` return as strings by default (no 64-bit integer in JS); override with `types.setTypeParser(20, ...)`.
  `timestamptz` returns a `Date` (millisecond precision); `date` and `timestamp` convert using the process time zone.
- Parameters: arrays become a Postgres array literal (use `= ANY($1)`); objects are `JSON.stringify`ed; add `$1::jsonb` casts.
- Add an `error` listener on the pool for idle-client errors; keep `max` small (default 10) and size it across instances.
- Streaming and cursors need `pg-query-stream` or `pg-cursor` on a checked-out client.

## postgres.js

- v4 default `infer: false`: the server decides parameter types. A `Date` sent where the type is not determined needs a cast
  (`${ d }::timestamptz`); a `Date` written to `timestamp` is treated as UTC. `infer: true` restores v3 behavior.
- `sql.array()` was removed in v4 (it throws); pass the array and cast: ``${ ids }::int[]``. There is no `sql.json`; cast text
  to `jsonb` in SQL.
- `bigint` and `numeric` come back as strings; opt in with `types: { bigint: postgres.BigInt }`.
- Per-transaction work uses `sql.begin(async sql => { ... })` (rolls back on error); it holds one connection.
- ESM only in v4 and Node 20+. Identifiers via `sql(name)`; `sql.unsafe` is for trusted text only.

## psycopg 3

- Server-side binding: SET, NOTIFY and DDL cannot take parameters; use `SELECT set_config(%s, %s, true)` and
  `SELECT pg_notify(%s, %s)`, or `psycopg.sql` composition. `ClientCursor` binds client-side (no binary, no prepared statements).
- `IN %s` with a tuple fails; use `= ANY(%s)` with a list. A Python `int` is sent as the smallest fitting type; cast
  `%s::bigint` when index use matters.
- jsonb needs the wrapper: `Jsonb(obj)`. Aware `datetime` goes to `timestamptz`, naive to `timestamp`; `timestamptz` loads in the
  connection `TimeZone`. `uuid.UUID` maps to `uuid`.
- Default is not autocommit: a bare `SELECT` opens a transaction. Use `with conn.transaction():` (savepoint when nested).
- Call a procedure as `cur.execute("CALL sales.sp_x(%s, NULL)", (v,))` then `cur.fetchone()`. A refcursor is read by
  `conn.cursor('<name>')` with no `execute`, in the same transaction.
- Pool: `psycopg_pool`; `configure` runs per new connection, `reset` on return; open it explicitly.

## sqlx and tokio-postgres

- sqlx: `query!` checks SQL at compile time against `DATABASE_URL` or a committed `.sqlx` directory (`cargo sqlx prepare`).
  Bind a slice for `= ANY($1)`; `NOT IN` becomes `!= ALL($1)`. Per-transaction state: `pool.begin()` then `set_config(..., true)`.
  `after_connect` is for session defaults only.
- sqlx types need Cargo features: `uuid`, `chrono` or `time`, `json`. `DateTime<Utc>` and `OffsetDateTime` map to `timestamptz`;
  `NaiveDateTime` to `timestamp`. `rust_decimal::Decimal` has a smaller range than `NUMERIC`.
- sqlx `PgListener` reconnects and re-subscribes but notifications sent while disconnected are lost.
- tokio-postgres: spawn the `Connection` future or nothing runs. Type support is feature gated (`with-uuid-1`,
  `with-chrono-0_4`, `with-time-0_3`, `with-serde_json-1`). Prepare once and keep the `Statement`; there is no query cache.
  `client.transaction()` rolls back unless you call `commit`.

## pgx

- `pgxpool.New` returns before connections exist; `Acquire` or `Ping` to verify. Per-request state: `pool.Begin` then
  `set_config(..., true)`.
- Hooks: `AfterConnect` for session defaults, `PrepareConn` before each acquire (replaces the deprecated `BeforeAcquire`),
  `AfterRelease` returning false destroys a dirtied connection.
- `time.Time` maps to `date`, `timestamp` and `timestamptz`; `pgtype.UUID` for uuid; arrays scan into slices; numeric via
  `pgtype.Numeric`. `CopyFrom` is binary only, so register enum and composite types first.
- Use v5.9.2 or later: an SQL injection in `QueryExecModeSimpleProtocol` handling of dollar-quoted strings was fixed there.
- `NamedArgs` rewrites `@name` to `$n`.

## PgJDBC

- `{call proc(?, ?)}` with `escapeSyntaxCallMode=callIfNoReturn` (recommended for new applications; default `select`) invokes
  procedures; `select` mode only works for functions. SETOF functions use a normal statement.
- Refcursor: `registerOutParameter(1, Types.OTHER)`, `getObject(1)` as a `ResultSet`, autocommit off; the driver caches all rows.
- Fetch size only streams when autocommit is off, the result set is forward only and the statement is a single query.
- `stringtype=unspecified` sends strings untyped so `setString` binds to `uuid`, `jsonb` and enum columns; `OffsetDateTime` maps to
  `timestamptz` (always offset 0), `LocalDateTime` to `timestamp`; `ZonedDateTime` and `Instant` are not supported.
- `reWriteBatchedInserts=true` speeds batched inserts; `options=-c statement_timeout=5min` sets startup parameters (a pooler must
  allow them via `ignore_startup_parameters`).

## Gotchas

| Mistake | Fix |
|---|---|
| Per-request `SET app.user` on a pooled connection | `set_config('app.user', $1, true)` in the transaction on the same connection |
| `pool.query` for a transaction (node-postgres, sqlx pool executor) | check out a connection or begin a transaction object |
| Sending `Date` or text for a uuid, timestamptz or jsonb column and getting a type error | explicit `$n::type` cast, or `stringtype=unspecified` in PgJDBC |
| Treating `CALL` as returning a value | read the single result row of output columns |
| Named prepared statements failing behind a pooler | see the table in [Pooler and prepared statements](#pooler-and-prepared-statements) |
| `LISTEN` on a pooled connection | dedicated direct connection; reconnect and re-`LISTEN`, and catch up after downtime |
| Leaving the default `application_name` | set it per service so `pg_stat_activity` and [pgaudit.md](../pgaudit/pgaudit.md) logs identify the caller |

## Sources

- https://www.npgsql.org/doc/
- https://www.npgsql.org/doc/basic-usage.html
- https://www.npgsql.org/doc/connection-string-parameters.html
- https://www.npgsql.org/doc/compatibility.html
- https://www.npgsql.org/doc/types/basic.html
- https://www.npgsql.org/doc/types/datetime.html
- https://www.npgsql.org/doc/copy.html
- https://www.npgsql.org/doc/wait.html
- https://node-postgres.com
- https://node-postgres.com/features/queries
- https://node-postgres.com/apis/pool
- https://node-postgres.com/features/types
- https://github.com/porsager/postgres
- https://www.psycopg.org/psycopg3/docs/
- https://docs.rs/sqlx/latest/sqlx/
- https://docs.rs/tokio-postgres/latest/tokio_postgres/
- https://pkg.go.dev/github.com/jackc/pgx/v5
- https://pkg.go.dev/github.com/jackc/pgx/v5/pgxpool
- https://jdbc.postgresql.org/documentation/
- https://jdbc.postgresql.org/documentation/use/
- https://jdbc.postgresql.org/documentation/callproc/
- https://jdbc.postgresql.org/documentation/server-prepare/
- https://www.postgresql.org/docs/current/sql-call.html
- https://www.pgbouncer.org/config.html

Verified against PostgreSQL 19.0 and the driver versions listed on 2026-12-06.
