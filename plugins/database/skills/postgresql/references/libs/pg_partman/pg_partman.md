# pg_partman

Automated creation and retention of declarative partitions with pg_partman 5.x; open it when a time or ID partitioned
table needs partitions created ahead of time and old ones detached or dropped on a schedule.

Applies to: pg_partman 5.5.1 on PostgreSQL 15 to 18 (the README requires PostgreSQL 14 or later and states no upper
bound; PostgreSQL 19 is not stated)

## Contents

- [When to choose it](#when-to-choose-it)
- [Install and enable](#install-and-enable)
- [Create a partitioned parent](#create-a-partitioned-parent)
- [Configuration table](#configuration-table)
- [Maintenance and scheduling](#maintenance-and-scheduling)
- [Retention](#retention)
- [Default partition and existing data](#default-partition-and-existing-data)
- [Template table](#template-table)
- [Names and case folding](#names-and-case-folding)
- [Gotchas](#gotchas)
- [Sources](#sources)

## When to choose it

Native partitioning (see [partitioning.md](../../schema/partitioning.md)) never creates partitions for you. Choose
pg_partman when new partitions must exist before data arrives and old ones must leave on a schedule, on stock
PostgreSQL. Write a small procedure with `CREATE TABLE ... PARTITION OF` plus pg_cron instead when one table has a fixed
scheme and extensions cannot be installed. Use TimescaleDB ([timescaledb.md](../timescaledb/timescaledb.md)) when you
also want compression and continuous aggregates.

## Install and enable

```sql
CREATE SCHEMA partman;
CREATE EXTENSION pg_partman SCHEMA partman;
```

- The extension schema cannot be changed later.
- 5.0.0 removed trigger-based partitioning: pg_partman manages **declarative partitioning only**. It also dropped named
  intervals (`daily`, `weekly`); use `'1 day'`, `'1 week'`, `'3 months'`. Upgrading from 4.x follows
  `doc/pg_partman_5.0.1_upgrade.md` in the repository.
- Non-superuser use is supported since 5.2.0. `make NO_BGW=1 install` builds without the background worker.
- Optional background worker: `shared_preload_libraries = 'pg_partman_bgw'` (restart) with these settings:

| Setting | Default | Notes |
|---|---|---|
| `pg_partman_bgw.dbname` | none | required; "If not set, BGW will do nothing" |
| `pg_partman_bgw.role` | `partman_maintainer` (since 5.5.0) | required; a non-superuser role is highly recommended |
| `pg_partman_bgw.interval` | 3600 | seconds between runs |
| `pg_partman_bgw.analyze` | off | |
| `pg_partman_bgw.jobmon` | on | |

The worker runs `run_maintenance_proc()` and only for sets whose `automatic_maintenance` is on.

## Create a partitioned parent

The parent must already be declared partitioned before pg_partman touches it. The partition key must be part of every
primary key and unique constraint.

```sql
CREATE TABLE sales.events (
	id          BIGINT      GENERATED ALWAYS AS IDENTITY,
	occurred_at TIMESTAMPTZ NOT NULL,
	payload     JSONB       NOT NULL,
	CONSTRAINT pk_events PRIMARY KEY (id, occurred_at)
) PARTITION BY RANGE (occurred_at);

CREATE INDEX idx_events_occurred_at ON sales.events (occurred_at);

SELECT partman.create_partition(
	p_parent_table := 'sales.events',
	p_control      := 'occurred_at',
	p_interval     := '1 month',
	p_premake      := 4
);
```

`create_partition()` (since 5.4.0) replaces `create_parent()`; `create_sub_partition()` replaces `create_sub_parent()`. The
old names are kept for backward compatibility "until at least the next major release", so existing scripts still run;
write new ones with the new names.

```
partman.create_partition(
	p_parent_table text, p_control text, p_interval text, p_type text DEFAULT 'range',
	p_epoch text DEFAULT 'none', p_premake int DEFAULT 4, p_start_partition text DEFAULT NULL,
	p_default_table boolean DEFAULT true, p_automatic_maintenance text DEFAULT 'on',
	p_constraint_cols text[] DEFAULT NULL, p_template_table text DEFAULT NULL,
	p_jobmon boolean DEFAULT true, p_date_trunc_interval text DEFAULT NULL,
	p_control_not_null boolean DEFAULT true, p_time_encoder text DEFAULT NULL,
	p_time_decoder text DEFAULT NULL, p_offset_id bigint DEFAULT 0
) RETURNS boolean
```

| Argument | Meaning |
|---|---|
| `p_parent_table` | schema-qualified parent, lowercase (`'sales.events'`) |
| `p_control` | the partition key column: a time, integer, text or uuid column |
| `p_interval` | `'1 day'`, `'1 month'` for time; an integer string for an integer control column |
| `p_type` | "Currently only range and list are supported"; the default is `'range'` |
| `p_premake` | partitions created ahead of now (default 4) |
| `p_start_partition` | first partition to create; use it to cover older data |
| `p_default_table` | create a default partition (default true) |
| `p_automatic_maintenance` | `'on'` lets `run_maintenance()` and the background worker handle this set |
| `p_template_table` | template table; defaults to one created in the partman schema (see below) |

## Configuration table

`partman.part_config` holds one row per managed parent; change behaviour by updating it.

| Column | Effect |
|---|---|
| `premake` | partitions ahead |
| `automatic_maintenance` | whether unattended maintenance handles the set |
| `retention` | interval (time) or integer (ID); NULL keeps everything |
| `retention_keep_table` | default true: only detach, do not drop |
| `retention_keep_index` | default true |
| `retention_schema` | move expired partitions to this schema instead of dropping |
| `retention_keep_publication` | default false |
| `detach_before_drop` | for sets referenced by foreign keys (since 5.5.0) |
| `ignore_default_data` | how maintenance treats rows in the default partition |

```sql
UPDATE partman.part_config
SET retention = '13 months', retention_keep_table = false
WHERE parent_table = 'sales.events';
```

## Maintenance and scheduling

Partitions are created and retired only when maintenance runs.

| Call | Use |
|---|---|
| `partman.run_maintenance(p_parent_table text DEFAULT NULL, p_analyze boolean DEFAULT false, p_jobmon boolean DEFAULT true)` | one parent, or all when NULL |
| `CALL partman.run_maintenance_proc(p_wait int DEFAULT 0, p_analyze boolean DEFAULT false, p_jobmon boolean DEFAULT true)` | preferred, because it commits after each partition set's maintenance; the background worker uses it |

- Since 5.5.0 an error in one set no longer stops the others (a warning is raised and the set's `last_run` stays NULL).
- Without the background worker, schedule it, for example with pg_cron (see [pg_cron.md](../pg_cron/pg_cron.md)):

```sql
SELECT cron.schedule('partman-maintenance', '0 * * * *', $$CALL partman.run_maintenance_proc()$$);
```

## Retention

- Set `retention` and `retention_keep_table` in `partman.part_config`; maintenance applies them.
- `retention_keep_table = true` (the default) only **detaches** the expired partition; the table and its disk usage stay
  until you drop it. Set it to false to drop, or use `retention_schema` to move expired partitions elsewhere.
- Maintenance always keeps at least one child partition.
- `retention_schema` must be owned by the owner of the child tables (since 5.5.0).

## Default partition and existing data

- `p_default_table => true` (the default) creates a default partition. New child partitions ignore data in the default
  by default; if a new child's range would cover rows in the default, maintenance errors.
- Move such rows out with `partman.partition_data_proc`, `partition_data_time` or `partition_data_id`;
  `partman.check_default()` reports rows sitting in defaults.
- To convert an existing table, create the new partitioned parent, register it, then move the data with
  `partition_data_proc`.

## Template table

On PostgreSQL 14 and later:

| Managed by the template table | Managed by the parent |
|---|---|
| a primary key or unique index that does not include the partition column, tablespace, relation options (autovacuum and so on), unlogged state | non-unique indexes, privileges and ownership, identity columns (17 and later) |

The template is applied to **new** partitions only; existing children are not changed retroactively.

## Names and case folding

The functions take `text` arguments, so nothing folds the case: `'sales.events'` must match the stored lowercase name,
and `'SALES.EVENTS'` or `'Sales.Events'` does not. Quote only for a genuinely mixed-case name, as
`'"Sales"."Events"'`. Use `to_regclass('sales.events')` to test a name.

## Gotchas

| Mistake | Fix |
|---|---|
| Registering a plain table | create it `PARTITION BY RANGE (...)` first |
| Trigger-based or named-interval setup from a 4.x guide | removed in 5.0.0; declarative parent and `'1 day'` style intervals |
| Primary key without the partition column | include it: `PRIMARY KEY (id, occurred_at)` |
| Nothing creates partitions | maintenance never runs on its own; use the background worker or pg_cron |
| `retention` set but disk grows | `retention_keep_table` defaults to true (detach only); set false or drop detached tables |
| Rows in the default partition block a new child | `check_default()`, then `partition_data_proc` |
| Background worker does nothing | `pg_partman_bgw.dbname` is required |
| Mixed-case name in an argument | pass the exact stored name, normally lowercase |

## Sources

- https://github.com/pgpartman/pg_partman
- https://github.com/pgpartman/pg_partman/blob/development/CHANGELOG.md
- https://github.com/pgpartman/pg_partman/blob/development/doc/pg_partman.md
- https://github.com/pgpartman/pg_partman/blob/development/doc/pg_partman_5.0.1_upgrade.md

Verified against pg_partman 5.5.1 on 2026-12-06.
