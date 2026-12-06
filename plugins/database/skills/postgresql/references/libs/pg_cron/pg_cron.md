# pg_cron

In-database job scheduling with pg_cron: setup, the scheduling functions, run history and its cleanup, permissions and
limits; open it when SQL or a procedure call must run on a schedule from inside PostgreSQL.

Applies to: pg_cron 1.6.8 on PostgreSQL 15 to 19 (the README says PostgreSQL 10 or higher; 1.6.6 added PostgreSQL 18 and
1.6.8 added PostgreSQL 19)

## Contents

- [When to choose it](#when-to-choose-it)
- [Install and enable](#install-and-enable)
- [Scheduling](#scheduling)
- [Schedule syntax](#schedule-syntax)
- [Calling procedures](#calling-procedures)
- [Run history and cleanup](#run-history-and-cleanup)
- [Permissions and identity](#permissions-and-identity)
- [Settings](#settings)
- [Limits and gotchas](#limits-and-gotchas)
- [Sources](#sources)

## When to choose it

Choose pg_cron for periodic database work: partition maintenance, materialized view refresh, retention deletes,
rollups, calling a `sp_` procedure every few minutes. Choose an external scheduler (cron, a job runner, a Kubernetes
CronJob) when the job needs the file system or network, retries, dependencies between jobs, sub-second timing or high job
volume.

## Install and enable

```ini
# postgresql.conf (restart required)
shared_preload_libraries = 'pg_cron'
cron.database_name = 'contoso'      # default is postgres
```

```sql
-- in the database named by cron.database_name
CREATE EXTENSION pg_cron;
```

- The extension "may only be installed to one database in a cluster". To run a job in another database use
  `cron.schedule_in_database()`.
- Jobs do not run on a hot standby; schedule on the primary.
- Regular users need `GRANT USAGE ON SCHEMA cron TO <role>;`.
- Connection mode: by default each job connects through libpq to `localhost`, so `pg_hba.conf` must allow it. Alternatives
  are `cron.host` (for example a socket directory) or `cron.use_background_workers = on`, which needs a higher
  `max_worker_processes` (default 8).

## Scheduling

| Function | Returns | Purpose |
|---|---|---|
| `cron.schedule(schedule text, command text)` | `bigint` job id | anonymous job |
| `cron.schedule(job_name text, schedule text, command text)` | `bigint` | named job |
| `cron.schedule_in_database(job_name text, schedule text, command text, database text, username text DEFAULT NULL, active boolean DEFAULT true)` | `bigint` | run in another database |
| `cron.unschedule(job_name text)` / `cron.unschedule(job_id bigint)` | `boolean` | remove a job |
| `cron.alter_job(job_id bigint, schedule text DEFAULT NULL, command text DEFAULT NULL, database text DEFAULT NULL, username text DEFAULT NULL, active boolean DEFAULT NULL)` | `void` | change a job; `active => false` pauses it |

```sql
SELECT cron.schedule(
	'sales-refresh-daily',
	'30 3 * * *',
	$$REFRESH MATERIALIZED VIEW CONCURRENTLY sales.mv_daily_totals$$
);

SELECT cron.schedule_in_database(
	'sales-purge', '0 4 * * *',
	$$DELETE FROM sales.events e WHERE e.occurred_at < now() - INTERVAL '90 days'$$,
	'contoso_sales'
);

SELECT cron.alter_job(job_id := j.jobid, active := false)
FROM cron.job j
WHERE j.jobname = 'sales-purge';

SELECT cron.unschedule('sales-purge');
```

- Give every job a stable name so deployment scripts can find, alter and unschedule it.
- Use `$$` quoting for the command. It is text sent to a normal session, so schema-qualify objects and keep the logic in
  a procedure rather than a long inline script.

## Schedule syntax

Five fields: `minute hour day-of-month month day-of-week` (day-of-week 0 to 6, 7 is also Sunday, names accepted).

| Form | Meaning |
|---|---|
| `'*/5 * * * *'` | every 5 minutes |
| `'30 seconds'` | every 30 seconds; the interval is 1 to 59 seconds and cannot be combined with other units |
| `'0 3 * * 1-5'` | 03:00 on weekdays |
| `'0 12 $ * *'` | 12:00 on the last day of the month (`$` in day-of-month means the last day) |

- Schedules use `cron.timezone` (default `GMT`); it is a postmaster setting, so changing it needs a restart. There is no
  per-job time zone.
- 1.6.8 added a setting for jobs that restrict both day-of-month and day-of-week; on 1.6.8 it is named
  `cron.match_dom_and_dow` (default `off`, reloadable). The README does not document it, so test the behaviour before
  relying on it.

## Calling procedures

```sql
SELECT cron.schedule(
	'sales-rollup',
	'*/10 * * * *',
	$$CALL sales.sp_rollup_orders()$$
);
```

- Keep the command to a single `CALL` of a procedure; the logic, error handling and transaction control live in the
  procedure.
- A SECURITY DEFINER procedure runs as its owner (`contoso_owner`), not as the job user; grant the job user `EXECUTE`.
- Procedures called by jobs should be safe to run twice and to run late (see the overlap rule below).

## Run history and cleanup

`cron.job_run_details` records every run and is **not cleaned automatically**.

| Column | Meaning |
|---|---|
| `jobid`, `runid`, `job_pid` | job, run and backend identity |
| `database`, `username`, `command` | what ran, where and as whom |
| `status` | `running`, `succeeded` or `failed` |
| `return_message` | command tag or error text |
| `start_time`, `end_time` | timestamps |

Schedule its own cleanup, or set `cron.log_run = off`:

```sql
SELECT cron.schedule(
	'delete-job-run-details',
	'0 12 * * *',
	$$DELETE FROM cron.job_run_details WHERE end_time < now() - INTERVAL '7 days'$$
);
```

- Find failures with `SELECT * FROM cron.job_run_details WHERE status = 'failed' ORDER BY start_time DESC LIMIT 20;`.
- `cron.job` holds `jobid`, `schedule`, `command`, `nodename`, `nodeport`, `database`, `username`, `active` and `jobname`.

## Permissions and identity

- A job runs in the database in which `cron.schedule` was called, with the same permissions as the user who scheduled it;
  it is stored in `cron.job.username`.
- Users see only their own jobs (row level security on the cron tables) unless they are a superuser or have
  `BYPASSRLS`.
- Use a least-privilege login role to schedule routine work, not a superuser. `cron.enable_superuser_jobs` (default
  `on`) controls whether jobs may run as a superuser.
- The README does not say who may set another `username` in `schedule_in_database` or `alter_job`; test it before
  relying on it.
- A job's session has no `app.user`; an audit trigger that reads it falls back to `session_user` (see
  [audit-and-access.md](../../conventions/audit-and-access.md)). Set one inside the called procedure when attribution
  matters.

## Settings

| Setting | Default | Notes |
|---|---|---|
| `cron.database_name` | `postgres` | restart |
| `cron.timezone` | `GMT` | restart |
| `cron.use_background_workers` | `off` | restart; raise `max_worker_processes` |
| `cron.host` | `localhost` | restart |
| `cron.max_running_jobs` | 32 | restart; total concurrency cap |
| `cron.log_run` | `on` | restart; write `cron.job_run_details` |
| `cron.log_statement` | `on` | restart; log each command |
| `cron.enable_superuser_jobs` | `on` | restart |
| `cron.launch_active_jobs` | `on` | reload; `off` pauses every job |
| `cron.log_min_messages` | `WARNING` | reload |

Set them in `postgresql.conf` or with `ALTER SYSTEM SET cron.timezone = 'UTC';`.

## Limits and gotchas

| Mistake | Fix |
|---|---|
| Extension created in the wrong database | install it in `cron.database_name` only; use `schedule_in_database` for other databases |
| `shared_preload_libraries` or a `cron.*` setting changed without a restart | restart the server (only `cron.launch_active_jobs` and `cron.log_min_messages` reload) |
| Schedule written in local time | schedules use `cron.timezone`, `GMT` by default |
| `job_run_details` grows forever | schedule a delete job or set `cron.log_run = off` |
| Slow job overlaps its next slot | only one instance of a job runs at a time; a second trigger is queued and starts when the first finishes, so keep jobs shorter than their interval |
| Jobs fail to connect | `pg_hba.conf` must allow `localhost`, or set `cron.host` or `cron.use_background_workers = on` |
| Scheduling on a standby | not supported; schedule on the primary |
| Sub-second or very high-volume jobs | use an external scheduler or a queue |
| Expecting retries | none documented; make the job idempotent and alert on `status = 'failed'` |

## Sources

- https://github.com/citusdata/pg_cron
- https://github.com/citusdata/pg_cron/blob/main/CHANGELOG.md

Verified against pg_cron 1.6.8 on 2026-12-06.
