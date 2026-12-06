# TimescaleDB

Hypertables, columnstore compression, continuous aggregates and retention in TimescaleDB, plus when native partitioning
is enough; open it for time-series tables with high ingest and long retention.

Applies to: TimescaleDB 2.32.2 on PostgreSQL 16 to 18 (2.29.0 removed PostgreSQL 15; no release supports PostgreSQL 19
yet: the changelog never names it, and there is no `-pg19` image or PGDG package as of 2026-12-06)

## Contents

- [When to choose it](#when-to-choose-it)
- [Install and enable](#install-and-enable)
- [Hypertables](#hypertables)
- [Columnstore compression](#columnstore-compression)
- [Continuous aggregates](#continuous-aggregates)
- [Retention](#retention)
- [Licensing](#licensing)
- [Gotchas](#gotchas)
- [Sources](#sources)

## When to choose it

Choose TimescaleDB for append-mostly time-series or event data that needs at least one of: automatic chunk creation,
compression of old data, incrementally refreshed rollups (continuous aggregates), or policy driven retention, without
writing that maintenance yourself. Choose native declarative partitioning (see
[partitioning.md](../../schema/partitioning.md) and [pg_partman.md](../pg_partman/pg_partman.md)) when you only need
partition pruning and cheap `DROP` or `DETACH` of old data, you want stock PostgreSQL on any managed service, or the table
is not time-series shaped. Check which PostgreSQL majors the installed TimescaleDB supports before planning an upgrade:
the supported range moves with each release.

## Install and enable

```ini
# postgresql.conf (restart required)
shared_preload_libraries = 'timescaledb'
```

```sql
CREATE EXTENSION IF NOT EXISTS timescaledb;
SELECT extversion FROM pg_extension WHERE extname = 'timescaledb';
```

## Hypertables

A hypertable is a table automatically partitioned by time into chunks. Create one with `CREATE TABLE` and the `tsdb.*`
options:

```sql
CREATE TABLE app.readings (
	device_id   UUID             NOT NULL,
	recorded_at TIMESTAMPTZ      NOT NULL,
	temperature DOUBLE PRECISION,
	CONSTRAINT pk_readings PRIMARY KEY (device_id, recorded_at)
) WITH (
	tsdb.hypertable,
	tsdb.partition_column = 'recorded_at',
	tsdb.segmentby = 'device_id',
	tsdb.orderby = 'recorded_at DESC'
);
```

- Without `tsdb.partition_column`, the partition column is "the first column with a timestamp data type" (since 2.23.0).
  Name it explicitly anyway.
- `tsdb.segmentby` and `tsdb.orderby` set the columnstore layout (see below).
- `create_hypertable()` is the original function and remains "for backward compatibility"; the docs say to use
  `CREATE TABLE` for new hypertables. Its signature is not given here: read the hypertable API page for the installed
  version.
- The default chunk interval is 7 days (observed in `timescaledb_information.dimensions` on 2.32.2); set it explicitly
  to fit the ingest rate rather than relying on the default.
- Every unique index and primary key must include the partition column: `PRIMARY KEY (id)` alone is rejected; use
  `(id, recorded_at)`.
- Use `TIMESTAMPTZ` for the time column (house rule).

## Columnstore compression

"Compression" was renamed "columnstore"; the old names are deprecated (since 2.18.0) and "will be removed with the next
major release".

| Old name | Current name |
|---|---|
| `add_compression_policy` | `add_columnstore_policy` |
| `remove_compression_policy` | `remove_columnstore_policy` |
| `compress_chunk` | `convert_to_columnstore` (a procedure) |
| setting `timescaledb.compress` | `timescaledb.enable_columnstore` |

- Convert a chunk by hand with `CALL convert_to_columnstore(ch, recompress := true)`; `convert_to_rowstore` reverses it.
- To change a policy's `after` or `created_before`, remove the policy and add it again.
- Write new code with the columnstore names; look up the policy function's argument list in the API docs for the
  installed version, it is not repeated here.

## Continuous aggregates

Incrementally maintained materialized rollups over a hypertable.

```sql
CREATE MATERIALIZED VIEW app.readings_hourly
WITH (timescaledb.continuous) AS
SELECT
	r.device_id,
	time_bucket(INTERVAL '1 hour', r.recorded_at) AS bucket,
	avg(r.temperature) AS avg_temperature,
	count(*) AS samples
FROM app.readings r
GROUP BY r.device_id, time_bucket(INTERVAL '1 hour', r.recorded_at)
WITH NO DATA;

SELECT add_continuous_aggregate_policy('app.readings_hourly',
	start_offset      => INTERVAL '3 hours',
	end_offset        => INTERVAL '1 hour',
	schedule_interval => INTERVAL '1 hour');
```

- Syntax: `CREATE MATERIALIZED VIEW v WITH (timescaledb.continuous [, timescaledb.<opt> = <val>]) AS <select>
  [WITH [NO] DATA]`; `WITH DATA` is the default.
- `timescaledb.materialized_only` defaults to **true** (real-time aggregation is off by default since 2.13.0): queries
  return only materialized buckets. Pass `timescaledb.materialized_only = false` in the `WITH` list for real-time results.
- `timescaledb.chunk_interval` (the aggregate's own chunk size) defaults to 10 times the hypertable's. It was renamed from
  `chunk_time_interval` in 2.20 and the old name is rejected.
- The refresh policy only covers the window between `start_offset` and `end_offset`; data changed outside it is not
  refreshed by the policy.

## Retention

Drop old chunks as a whole (cheap, no bloat):

```sql
SELECT drop_chunks('app.readings', INTERVAL '3 months');
```

A retention policy function exists for scheduling the same drop; take its signature from the API docs for the installed
version.

## Licensing

The repository is Apache-2.0 except the files under `tsl/`, which are under the Timescale License (TSL). Features
implemented in `tsl/` are therefore not Apache 2. Read the `LICENSE` file for the installed version, and confirm which
edition a managed service ships before relying on columnstore, continuous aggregates or policies.

## Gotchas

| Mistake | Fix |
|---|---|
| `PRIMARY KEY (id)` on a hypertable | include the partition column |
| `add_compression_policy` or `compress_chunk` in new code | `add_columnstore_policy`, `convert_to_columnstore` |
| Continuous aggregate shows no recent data | `materialized_only` defaults to true; set it false for real-time results or shorten `end_offset` |
| `timescaledb.chunk_time_interval` on a continuous aggregate | renamed `timescaledb.chunk_interval` in 2.20; the old name is rejected |
| Relying on the default chunk interval (7 days on 2.32.2) | set it explicitly for the table's ingest rate |
| Changing a policy's `after` in place | remove the policy and add it again |
| Managing a hypertable's chunks with partitioning tools | use the TimescaleDB functions (`drop_chunks`, policies) |

## Sources

- https://github.com/timescale/timescaledb
- https://github.com/timescale/timescaledb/blob/main/CHANGELOG.md
- https://github.com/timescale/timescaledb/blob/main/LICENSE
- https://www.tigerdata.com/docs/
- https://www.tigerdata.com/docs/api/latest/hypertable
- https://www.tigerdata.com/docs/api/latest/continuous-aggregates/create_materialized_view

Verified against TimescaleDB 2.32.2 on 2026-12-06.
