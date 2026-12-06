# Concurrency and locking

Isolation levels, row and table locks, queue claims, deadlock avoidance, retry loops, advisory locks, LISTEN/NOTIFY and
the timeout settings. Open it when two sessions can touch the same rows, or when writing a queue, counter or
migration.

Applies to: PostgreSQL 15 to 19 (current to 19.0)

## Contents

- [Isolation levels](#isolation-levels)
- [Lost updates](#lost-updates)
- [Row locks](#row-locks)
- [SKIP LOCKED queues and NOWAIT](#skip-locked-queues-and-nowait)
- [Deadlocks and lock ordering](#deadlocks-and-lock-ordering)
- [Retry loops in PL/pgSQL](#retry-loops-in-plpgsql)
- [Table lock levels](#table-lock-levels)
- [Advisory locks](#advisory-locks)
- [LISTEN and NOTIFY](#listen-and-notify)
- [Timeouts](#timeouts)
- [Version notes](#version-notes)
- [Sources](#sources)

## Isolation levels

| Level | Snapshot | Failure to expect | Use when |
|---|---|---|---|
| READ COMMITTED (default) | New snapshot per statement | Lost updates from read-then-write; `40P01` deadlocks | Single-statement writes, `FOR UPDATE` row locks, atomic `SET x = x + 1` |
| REPEATABLE READ | One snapshot from the first statement | `40001` "could not serialize access due to concurrent update" when it touches a row changed (updated, deleted or locked-and-changed) since the snapshot | Consistent multi-statement reads (reports, exports) |
| SERIALIZABLE | Snapshot plus predicate tracking (SSI) | `40001` "could not serialize access due to read/write dependencies among transactions" | Invariants spanning several rows that no single lock can protect |

- Retry the whole transaction on `40001` (and on `40P01`) from the client, from the beginning, including reads. At
  REPEATABLE READ and SERIALIZABLE an in-transaction retry reuses the same snapshot and fails again.
- SERIALIZABLE only protects when every transaction involved runs SERIALIZABLE. Its predicate locks never block, so
  they cannot cause deadlocks. Keep these transactions short and use `SET TRANSACTION READ ONLY, DEFERRABLE` for long
  read-only work.
- Set the level per transaction: `BEGIN ISOLATION LEVEL SERIALIZABLE;` or `SET TRANSACTION ISOLATION LEVEL ...` before
  the first query. `transaction_isolation` cannot be changed in the middle of a transaction.
- Under READ COMMITTED, `UPDATE`, `DELETE`, `MERGE` and `SELECT ... FOR UPDATE` that meet a row just changed by a
  committed transaction re-evaluate their `WHERE` against the new row version and act on it.

## Lost updates

The race is `SELECT qty` in the application, compute, then `UPDATE ... SET qty = $new`. Fix in this order:

| Fix | Example |
|---|---|
| Atomic expression | `UPDATE sales.stock s SET qty = s.qty - $2 WHERE s.product_id = $1 AND s.qty >= $2` and check the row count |
| Lock then read | `SELECT ... WHERE id = $1 FOR UPDATE`, compute, `UPDATE` in the same transaction |
| Version column | `UPDATE ... SET ..., version = version + 1 WHERE id = $1 AND version = $2`; zero rows means conflict |
| Isolation | REPEATABLE READ or SERIALIZABLE with client retries |

## Row locks

| Lock | Taken by | Blocks |
|---|---|---|
| `FOR UPDATE` | `SELECT ... FOR UPDATE`; every `DELETE`; an `UPDATE` that changes columns of a unique index usable by a foreign key | all four row modes |
| `FOR NO KEY UPDATE` | `UPDATE` not touching those key columns; `SELECT ... FOR NO KEY UPDATE` | `FOR SHARE`, `FOR NO KEY UPDATE`, `FOR UPDATE` |
| `FOR SHARE` | `SELECT ... FOR SHARE` | `FOR NO KEY UPDATE`, `FOR UPDATE` |
| `FOR KEY SHARE` | `SELECT ... FOR KEY SHARE`; foreign-key checks on the referenced row | `FOR UPDATE` only |

- Row locks block only writers and other lockers of the same row, never plain reads.
- Prefer `FOR NO KEY UPDATE` when you will not change key columns: `FOR UPDATE` blocks inserts into child tables that
  reference the row, `FOR NO KEY UPDATE` does not.
- Syntax: `FOR lock_strength [ OF alias [, ...] ] [ NOWAIT | SKIP LOCKED ]`. Without `OF`, every table in `FROM` is
  locked; name the one you mean when joining.
- Not allowed with `DISTINCT`, `GROUP BY`, `HAVING`, `WINDOW`, aggregates, or any `UNION`/`INTERSECT`/`EXCEPT` input.
- Rows skipped by `OFFSET` are locked; with `LIMIT`, locking stops once enough rows are returned.
- Locks do not reach a `WITH` query referenced by the main query: put the clause inside the CTE.
- Locks are released at transaction end, or when the subtransaction that took them rolls back (`ROLLBACK TO`, or a
  caught PL/pgSQL exception).

## SKIP LOCKED queues and NOWAIT

```sql
UPDATE app.jobs j
SET status = 'running', claimed_at = now()
WHERE j.id = (
	SELECT x.id
	FROM app.jobs x
	WHERE x.status = 'queued'
	ORDER BY x.created_at, x.id
	LIMIT 1
	FOR UPDATE SKIP LOCKED
)
RETURNING j.id, j.payload;
```

- `SKIP LOCKED` "provides an inconsistent view of the data" and is only suitable for queue-like tables with many
  consumers, never for general reads.
- Keep the scalar `= (subquery)` form: it runs once. A join or `IN` form can lock more rows than the `LIMIT`.
- Back it with a partial index, for example `ON app.jobs (created_at, id) WHERE status = 'queued'`.
- Claim in a short transaction; do the work outside it, then mark done. A crashed worker leaves `running` rows: store
  `claimed_at` and requeue stale ones.
- `NOWAIT` raises `55P03` (`lock_not_available`) instead of waiting; use it for "someone else is processing this".
  `lock_timeout` raises the same code after a wait.
- `WITH TIES` and `SKIP LOCKED` cannot be combined.

## Deadlocks and lock ordering

PostgreSQL detects a deadlock and aborts one transaction with `40P01`. A transaction waiting on a lock otherwise waits
indefinitely. The only reliable defense is the docs' rule: acquire locks on multiple objects in a consistent order.

- Lock rows of one table in ascending key order before changing them. A multi-row `UPDATE ... FROM` or
  `DELETE ... USING` locks rows in plan order, which is not guaranteed to be key order.
- Across tables, always lock in one fixed table order (parents before children).

```sql
DO $$
DECLARE
	v_id UUID;
BEGIN
	FOR v_id IN
		SELECT a.id FROM sales.accounts a
		WHERE a.id = ANY (ARRAY['0191a000-0000-7000-8000-000000000001', '0191a000-0000-7000-8000-000000000002']::uuid[])
		ORDER BY a.id
		FOR NO KEY UPDATE
	LOOP
		UPDATE sales.accounts a SET balance = a.balance + 1 WHERE a.id = v_id;
	END LOOP;
END;
$$;
```

`PERFORM 1 FROM ... ORDER BY a.id FOR NO KEY UPDATE;` takes the same locks up front without a loop; follow it with one
set-based `UPDATE`.

- Update inside a loop only when the per-row logic needs it; one set-based statement after the ordered lock is cheaper.
- Keep transactions short, and do not call out to the network while holding locks.
- Diagnose waits with `pg_blocking_pids()` and `pg_locks` (see [catalogs-views.md](../builtins/catalogs-views.md)). A
  first look: `SELECT relation::regclass, * FROM pg_locks WHERE NOT granted;`. Set `application_name` per connection
  so the blocker is identifiable, and keep `log_lock_waits` on (default since 19) with a sensible `deadlock_timeout` to
  catch intermittent waits in the log.

## Retry loops in PL/pgSQL

A `BEGIN ... EXCEPTION` block is a subtransaction. When it catches an error, changes and row locks taken inside the
block are rolled back and released, but local variables keep the values they had at the error, and locks taken before
the block stay held.

```sql
CREATE OR REPLACE FUNCTION sales.fn_adjust_stock(p_product_id UUID, p_delta INTEGER)
RETURNS INTEGER
LANGUAGE plpgsql
SECURITY DEFINER
SET search_path = sales, pg_temp
AS $BODY$
DECLARE
	v_attempt INTEGER := 0;
	v_qty INTEGER;
BEGIN
	LOOP
		v_attempt := v_attempt + 1;
		BEGIN
			UPDATE sales.stock s SET qty = s.qty + p_delta
			WHERE s.product_id = p_product_id
			RETURNING s.qty INTO v_qty;
			RETURN v_qty;
		EXCEPTION
			WHEN SQLSTATE '40P01' OR SQLSTATE '55P03' OR SQLSTATE '40001' THEN
				IF v_attempt >= 3 THEN
					RAISE;
				END IF;
				PERFORM pg_sleep(0.05 * v_attempt);
		END;
	END LOOP;
END;
$BODY$;

ALTER FUNCTION sales.fn_adjust_stock(UUID, INTEGER) OWNER TO contoso_owner;
REVOKE ALL ON FUNCTION sales.fn_adjust_stock(UUID, INTEGER) FROM PUBLIC;
GRANT EXECUTE ON FUNCTION sales.fn_adjust_stock(UUID, INTEGER) TO contoso_app;
```

- Cap attempts and re-raise with a bare `RAISE;` (or `RAISE ... USING ERRCODE = ...`).
- The block is "significantly more expensive to enter and exit": wrap only the contended statement.
- This loop helps at READ COMMITTED for `40P01`, `55P03` and `23505` races. For `40001` at REPEATABLE READ or
  SERIALIZABLE the retry reuses the transaction snapshot and fails again, so surface the error and let the client
  restart the transaction.
- A deadlock whose cycle includes locks taken before the block cannot be cleared by retrying inside it.
- Never `COMMIT` or `ROLLBACK` inside an `EXCEPTION` block (see [language.md](../plpgsql/language.md#transaction-control)).

## Table lock levels

Row-level writers take `ROW EXCLUSIVE`; the dangerous modes come from DDL.

| Mode | Taken by | Conflicts with |
|---|---|---|
| ACCESS SHARE | `SELECT` | ACCESS EXCLUSIVE |
| ROW SHARE | `SELECT ... FOR UPDATE/SHARE` | EXCLUSIVE, ACCESS EXCLUSIVE |
| ROW EXCLUSIVE | `INSERT`, `UPDATE`, `DELETE`, `MERGE` | SHARE, SHARE ROW EXCLUSIVE, EXCLUSIVE, ACCESS EXCLUSIVE |
| SHARE UPDATE EXCLUSIVE | `VACUUM` (no FULL), `ANALYZE`, `CREATE INDEX CONCURRENTLY` | itself, SHARE, SHARE ROW EXCLUSIVE, EXCLUSIVE, ACCESS EXCLUSIVE |
| SHARE | `CREATE INDEX` (no CONCURRENTLY) | ROW EXCLUSIVE and everything stronger (blocks writes) |
| SHARE ROW EXCLUSIVE | `CREATE TRIGGER`, some `ALTER TABLE` | everything except ACCESS SHARE and ROW SHARE |
| EXCLUSIVE | `REFRESH MATERIALIZED VIEW CONCURRENTLY` | everything except ACCESS SHARE |
| ACCESS EXCLUSIVE | `DROP TABLE`, `TRUNCATE`, `REINDEX`, `CLUSTER`, `VACUUM FULL`, most `ALTER TABLE`, default for `LOCK TABLE` | all modes, including plain `SELECT` |

- A waiting `ACCESS EXCLUSIVE` request queues behind a long-running transaction and then blocks every later query on
  the table. Set `lock_timeout` for DDL (see [migrations.md](../operations/migrations.md)).
- `LOCK TABLE` outside a transaction block is an error; explicit table locks are rarely the right tool.
- Since 16, a role may take any weaker lock mode than the ones it already has privilege for; since 17 the `MAINTAIN`
  privilege covers `LOCK TABLE` (see [roles-privileges.md](../security/roles-privileges.md)).

## Advisory locks

Application-defined locks on `bigint` or `(int, int)` keys, held in the same shared lock table as regular locks.

| Function | Scope |
|---|---|
| `pg_advisory_xact_lock(key)` / `pg_try_advisory_xact_lock(key)` | Until transaction end; no unlock call. The default choice |
| `pg_advisory_lock(key)` / `pg_try_advisory_lock(key)` | Until `pg_advisory_unlock(key)` or session end; requests stack, so unlock as many times as you locked |
| `..._shared` variants | Shared locks conflict only with exclusive ones |
| `pg_advisory_unlock_all()` | Releases all session-level locks |

- Session-level locks ignore transaction rollback and leak through connection pools (a transaction-pooled connection is
  not "your" session). Use transaction-level locks unless a long single-session job needs them.
- Use them for "only one job instance runs" or serializing work on a key with no row to lock. When a row exists, lock
  the row instead.
- Two-int keys: use `(namespace_int, id_int)` so unrelated features cannot collide on one `bigint`.
- Danger with `LIMIT`: `SELECT pg_advisory_lock(id) FROM t WHERE ... LIMIT 100` may lock more than 100 keys because the
  limit is not guaranteed to be applied before the function runs. Lock inside a subselect that already has the limit.
- Inspect with `pg_locks` where `locktype = 'advisory'`.

## LISTEN and NOTIFY

```sql
LISTEN orders_changed;
SELECT pg_notify('orders_changed', '0191a000-0000-7000-8000-000000000001');
```

| Fact | Detail |
|---|---|
| Delivery | Notifications from a transaction are delivered only after it commits; a rollback discards them |
| Payload | A string shorter than 8000 bytes (default config). `NOTIFY ch, 'literal'` needs a literal; `pg_notify(text, text)` takes expressions |
| Deduplication | Same channel and identical payload within one transaction is delivered once; distinct payloads stay distinct |
| Durability | None. A disconnected listener misses events: send an id, then read the table, and poll to catch up |
| Queue | About 8 GB; at half full the log warns, when full `NOTIFY` fails at commit. A session that `LISTEN`s and then sits in a long transaction blocks queue cleanup. Check `pg_notification_queue_usage()` |
| `LISTEN` timing | Takes effect at commit of the transaction that issued it |
| Prepared transactions | A transaction that ran `NOTIFY` or `LISTEN` cannot be prepared |
| Pooling | `LISTEN` is per session: use a dedicated direct connection, not a transaction-pooled one |

- Notify from a trigger or at the end of a writing procedure; payload an id or a small JSON, never the row.
- `notify_buffers` (since 17) sizes the notification SLRU cache. Since 19, `NOTIFY` wakes only backends listening to
  that channel.

## Timeouts

All are integer settings in milliseconds when unitless; `0` (the default) disables each.

| Setting | Aborts | Error |
|---|---|---|
| `lock_timeout` | A statement waiting for a lock (table, index, row, other object) | `55P03` lock_not_available |
| `statement_timeout` | A statement running longer than the limit, measured from arrival at the server | `57014` query_canceled |
| `idle_in_transaction_session_timeout` | Terminates a session idle inside an open transaction | `25P03` |
| `idle_session_timeout` | Terminates a session idle outside a transaction | `57P05` |
| `transaction_timeout` (since 17) | Terminates a session whose transaction runs longer than the limit; prepared transactions exempt | `25P04` |

- Set per role or database for application defaults (`ALTER ROLE contoso_app SET statement_timeout = '30s'`), per
  transaction with `SET LOCAL` or `set_config('lock_timeout', '2s', true)`, and in migrations with `SET lock_timeout`.
- `idle_in_transaction_session_timeout` is the guard against a forgotten `BEGIN` holding locks and blocking vacuum.
- Behind a pooler, session settings made with plain `SET` may leak or vanish; prefer `SET LOCAL` inside the
  transaction (see [pgbouncer.md](../libs/pgbouncer/pgbouncer.md)).

## Version notes

- 17: `transaction_timeout`; `MAINTAIN` privilege includes `LOCK TABLE`.
- 18: `log_lock_failures` logs `SELECT ... NOWAIT` lock failures; faster locking for queries over many relations.
- 19: `log_lock_waits` on by default; `max_locks_per_transaction` default 128 (was 64, and lock sizing changed, so
  settings should effectively double); new view `pg_stat_lock`; `INSERT ... ON CONFLICT DO SELECT` can lock the
  returned row with `FOR UPDATE`/`FOR SHARE`.

## Sources

- https://www.postgresql.org/docs/current/transaction-iso.html
- https://www.postgresql.org/docs/current/explicit-locking.html
- https://www.postgresql.org/docs/current/sql-select.html
- https://www.postgresql.org/docs/current/functions-admin.html
- https://www.postgresql.org/docs/current/sql-notify.html
- https://www.postgresql.org/docs/current/sql-listen.html
- https://www.postgresql.org/docs/current/runtime-config-client.html
- https://www.postgresql.org/docs/current/errcodes-appendix.html
- https://www.postgresql.org/docs/current/plpgsql-control-structures.html
- https://wiki.postgresql.org/wiki/Lock_Monitoring
- https://www.postgresql.org/docs/release/19.0/
- https://www.postgresql.org/docs/release/18.0/
- https://www.postgresql.org/docs/release/17.0/
- https://www.postgresql.org/docs/release/16.0/

Verified against PostgreSQL 19.0 on 2026-12-06.
