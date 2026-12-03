# Database crates

sqlx, diesel (+ diesel-async), sea-orm, rusqlite, tokio-postgres/deadpool, and redis: choice, idioms, pooling, and
testing.

Applies to: Rust 1.85-1.100.1, edition 2024; crate versions as of 2026-12.

## Contents

- Decision table
- sqlx
- Compile-time checked queries and offline mode
- Migrations and transactions
- diesel and diesel-async
- Other crates
- Pooling, statements, N+1
- Testing
- Feature flags
- Pitfalls
- Recent breaking changes
- Performance notes
- Sources

## Decision table

Default: `sqlx` (async, SQL-first, optional compile-time checking). Project conventions win.

| Crate | Version (2026-12) | MSRV | Use for |
|---|---|---|---|
| sqlx | 0.9.1 | 1.94 | async PostgreSQL/MySQL/SQLite, raw SQL, migrations |
| diesel | 2.4.0 | 1.88 | typed query DSL, schema-as-code; sync (async via `diesel-async` 0.10.0) |
| sea-orm | 2.0.4 | 1.94 | ActiveRecord-style ORM on sqlx 0.9 / SeaQuery 1.0 |
| rusqlite | 0.43.0 | 1.89 | embedded SQLite, sync |
| tokio-postgres | 0.7.18 | 1.85 | low-level async PostgreSQL (+ `deadpool-postgres` 0.15.0 pooling) |
| redis | 1.8.3 | 1.88 | Redis client (2.0 is rc only; stay on 1.8.x) |

Pick one data-access style per service. Diesel has several RustSec `unsound` advisories from 2026
(RUSTSEC-2026-0111/0134/0135/0172; diesel-async RUSTSEC-2026-0138): confirm the patched ranges before pinning.

## sqlx

Default features pull `any`, `macros`, `migrate`, `json` but no runtime, TLS, or driver. Choose them explicitly:
`default-features = false, features = ["runtime-tokio", "tls-rustls-aws-lc-rs", "postgres", "derive", "migrate"]`. Add
`uuid`, `time`/`chrono`, `json` per column types. 0.9 removed the combined `runtime-tokio-rustls` style features.

```rust
use std::time::Duration;

use sqlx::postgres::{PgConnectOptions, PgPoolOptions, PgSslMode};
use sqlx::{AssertSqlSafe, FromRow, PgPool};

#[derive(Debug, FromRow)]
pub struct User {
    pub id: i64,
    pub email: String,
}

pub async fn connect(url: &str) -> Result<PgPool, sqlx::Error> {
    let opts: PgConnectOptions = url.parse::<PgConnectOptions>()?.ssl_mode(PgSslMode::VerifyFull);
    PgPoolOptions::new()
        .max_connections(10) // size to the database's connection budget, not to task count
        .acquire_timeout(Duration::from_secs(3))
        .idle_timeout(Duration::from_secs(300))
        .connect_with(opts)
        .await
}

pub async fn find_user(pool: &PgPool, email: &str) -> Result<Option<User>, sqlx::Error> {
    sqlx::query_as::<_, User>("SELECT id, email FROM users WHERE email = $1")
        .bind(email) // bind values; never format them into SQL
        .fetch_optional(pool)
        .await
}

// 0.9: only `&'static str` passes bare; dynamic SQL must be wrapped (identifiers cannot be bound).
pub async fn count_in(pool: &PgPool, table: &str) -> Result<i64, sqlx::Error> {
    assert!(matches!(table, "users" | "accounts"), "allow-list identifiers");
    sqlx::query_scalar(AssertSqlSafe(format!("SELECT count(*) FROM {table}"))).fetch_one(pool).await
}
```

Use `fetch_optional` / `fetch_one` / `fetch_all` / `fetch` (stream, for large results). Use `PgSslMode::VerifyFull` (or
`require` at minimum) for any non-local database.

## Compile-time checked queries and offline mode

`query!`, `query_as!`, and `query_scalar!` check SQL and column types at build time against a live database
(`DATABASE_URL`). For CI and builds without a database, use offline mode:

```text
cargo install sqlx-cli --no-default-features --features rustls,postgres   # 0.9 repo has no tracked Cargo.lock: no --locked
cargo sqlx prepare --workspace        # writes .sqlx/ query metadata; commit it
cargo sqlx prepare --workspace --check  # CI: fail when metadata is stale
SQLX_OFFLINE=true cargo build --locked
```

```rust,ignore
// needs DATABASE_URL (or committed .sqlx/) at compile time
let row = sqlx::query!("SELECT id, email FROM users WHERE id = $1", id).fetch_one(&pool).await?;
let user = sqlx::query_as!(User, "SELECT id, email FROM users WHERE id = $1", id).fetch_one(&pool).await?;
```

Prefer the non-macro functions when no build-time database is available; prefer the macros when you can keep `.sqlx/`
current, since they turn a column rename into a compile error.

## Migrations and transactions

Put forward-only SQL files in `migrations/` (`cargo sqlx migrate add <name>`); embed with `static MIGRATOR:
sqlx::migrate::Migrator = sqlx::migrate!();` (default `./migrations`) and run `MIGRATOR.run(&pool).await?` at startup
or in a dedicated deploy step. Transactions: `let mut tx = pool.begin().await?;` pass `&mut *tx` as the executor, then
`tx.commit().await?`; dropping without commit rolls back. Keep transactions short (no network calls inside) and retry
serialization failures at the transaction boundary.

## diesel and diesel-async

Pick diesel when you want the schema and queries checked by the type system (`table!`/`schema.rs` from `diesel
print-schema`), and are fine with a DSL. `diesel` is sync; `diesel-async` adds `AsyncPgConnection` plus
`deadpool`/`bb8` pooling. With `diesel-async`, enable diesel's `postgres_backend` (no `libpq`); diesel's own `postgres`
feature links `libpq`.

```rust
use diesel::prelude::*;
use diesel_async::{AsyncPgConnection, RunQueryDsl};

diesel::table! {
    users (id) {
        id -> Int8,
        email -> Text,
    }
}

#[derive(Debug, Queryable, Selectable)]
#[diesel(table_name = users)]
pub struct User {
    pub id: i64,
    pub email: String,
}

pub async fn find_user(conn: &mut AsyncPgConnection, email: &str) -> QueryResult<Option<User>> {
    users::table.filter(users::email.eq(email)).select(User::as_select()).first(conn).await.optional()
}
```

In a sync diesel app called from async code, run queries on `tokio::task::spawn_blocking`. Migrations:
`diesel_migrations` (embedded) or the `diesel` CLI.

## Other crates

- sea-orm 2.0.4: entities, `ActiveModel`, relations, migrations crate; built on sqlx 0.9 (a sea-orm app pins sqlx
  through it). Features `sqlx-postgres` + `runtime-tokio-rustls`; `Database::connect(url).await` returns a
  `DatabaseConnection` (compile-checked). 2.0 renamed `ActiveHasOne`/`ActiveHasMany` and unified `DatabaseExecutor`.
- rusqlite 0.43.0: sync SQLite; feature `bundled` compiles SQLite (reproducible, no system lib). Minor versions break;
  0.43 fixes three use-after-free bugs, so update. Use WAL mode and one writer connection for concurrent apps.
- tokio-postgres 0.7.18 + deadpool-postgres 0.15.0: direct driver, `prepare_cached`, `Config`/`Pool` with
  `Runtime::Tokio1` (feature `rt_tokio_1`); supply a rustls connector instead of `NoTls` outside tests.
- redis 1.8.3: feature `tokio-comp`; `Client::open(url)?.get_multiplexed_async_connection().await?` returns a
  connection that is cheap to clone per task; use `AsyncCommands` (`set_ex`, `get`) and always set a TTL on cache keys.

```rust
use redis::AsyncCommands;

pub async fn cached(url: &str) -> redis::RedisResult<Option<String>> {
    let mut con = redis::Client::open(url)?.get_multiplexed_async_connection().await?;
    let _: () = con.set_ex("k", "v", 60).await?;
    con.get("k").await
}
```

## Pooling, statements, N+1

| Topic | Default |
|---|---|
| Pool size | total across instances must stay under the server's `max_connections` minus admin headroom; start small (single digits per instance) and raise on measured wait time |
| Timeouts | set `acquire_timeout`; a pool with unbounded acquire turns an outage into a pile-up |
| Prepared statements | parameterized queries are prepared and cached per connection (sqlx statement cache); behind PgBouncer in transaction mode, avoid server-side prepared statements (`statement_cache_capacity(0)`) |
| N+1 | fetch with one `JOIN` or `WHERE id = ANY($1)` (bind a `Vec<i64>`) instead of a query per row |
| Connection lifetime | set `max_lifetime`/`idle_timeout` so failovers and credential rotation are picked up |

## Testing

Give each test process its own database container (testcontainers) instead of a shared long-lived instance, apply every
schema the suite needs itself, and keep tests independent of cargo's test-binary ordering. See
`references/testing/integration-environments.md`. In sqlx, `#[sqlx::test]` gives each test its own database and runs
migrations (needs `DATABASE_URL` and feature `migrate`).

## Feature flags

- sqlx: pick one runtime (`runtime-tokio`), one TLS (`tls-rustls-aws-lc-rs`; `-native-roots` variants load OS roots;
  `tls-rustls-ring*` for ring; `tls-native-tls`; `tls-none`), and only the drivers you use. Library crates should not
  select the runtime or TLS: leave it to the binary.
- diesel: `postgres_backend` (no libpq) vs `postgres` (libpq); `r2d2` for sync pools. rusqlite: `bundled`.
- redis: choose `tokio-comp` (or another runtime feature) and a TLS feature if connecting to `rediss://`.

## Pitfalls

- String-formatting values into SQL: use binds; use `AssertSqlSafe` only for allow-listed identifiers.
- Holding a transaction (or pool connection) across slow external calls starves the pool.
- Mixing sqlx `Pool` and long-lived `PoolConnection`s leaks connections; scope them tightly.
- `SELECT *` into a struct breaks when columns are added; list columns.
- Long migrations that lock hot tables: apply expand/contract steps and set a `lock_timeout`.

## Recent breaking changes

| Change | Migration |
|---|---|
| sqlx 0.8 -> 0.9: `query*` take `impl SqlSafeStr` (dynamic SQL needs `AssertSqlSafe`); combined `runtime-*-tls` features removed; `Migrate` trait changed; `PgConnectOptions::options()` escapes | add `runtime-tokio` + `tls-rustls-aws-lc-rs`; wrap dynamic SQL |
| sea-orm 1.x -> 2.0 (on sqlx 0.9, SeaQuery 1.0) | follow the 2.0 migration notes |
| rusqlite 0.43 | update; fixes use-after-free bugs |
| redis 2.0 is release-candidate only | stay on 1.8.x |

## Performance notes

- Batch writes (multi-row `INSERT ... SELECT unnest($1::int[], ..)` or `COPY`) instead of per-row round trips.
- Stream (`fetch`) large result sets rather than `fetch_all`.
- Index for the filters you bind; check plans with `EXPLAIN (ANALYZE)` on production-like data.
- Reuse the pool; opening a connection per request costs a TLS handshake and auth round trips.
- `max_connections` above the CPU-bound optimum adds contention in the database, not throughput.

## Sources

- https://docs.rs/sqlx/0.9.1/sqlx/ ; https://github.com/transact-rs/sqlx/blob/main/CHANGELOG.md
- https://docs.rs/diesel/2.4.0/diesel/ ; https://docs.rs/diesel-async/0.10.0/diesel_async/
- https://docs.rs/sea-orm/2.0.4/sea_orm/ ; https://docs.rs/rusqlite/0.43.0/rusqlite/
- https://docs.rs/tokio-postgres/0.7.18/tokio_postgres/ ; https://docs.rs/deadpool-postgres/0.15.0/deadpool_postgres/
- https://docs.rs/redis/1.8.3/redis/

Verified against Rust 1.100.1, sqlx 0.9.1, diesel 2.4.0, diesel-async 0.10.0, sea-orm 2.0.4, rusqlite 0.43.0, tokio-postgres 0.7.18, deadpool-postgres 0.15.0, redis 1.8.3 on 2026-12-03.
