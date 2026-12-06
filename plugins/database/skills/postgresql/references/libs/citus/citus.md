# Citus

Distributed PostgreSQL with the Citus extension: distributed and reference tables, colocation, schema-based sharding, columnar storage, and when sharding is the wrong tool.

Applies to: Citus 14.4 on PostgreSQL 16 to 18 (13.x is the line for PostgreSQL 15; no release supports PostgreSQL 19)

## Contents

- [What it is and when to choose it](#what-it-is-and-when-to-choose-it)
- [Version, support and licence](#version-support-and-licence)
- [Setup](#setup)
- [Distributed tables and the distribution column](#distributed-tables-and-the-distribution-column)
- [Colocation and reference tables](#colocation-and-reference-tables)
- [Schema-based sharding](#schema-based-sharding)
- [Rebalancing and moving data](#rebalancing-and-moving-data)
- [Columnar access method](#columnar-access-method)
- [Limits and gotchas](#limits-and-gotchas)
- [Sharding or something simpler](#sharding-or-something-simpler)
- [Sources](#sources)

## What it is and when to choose it

Citus turns PostgreSQL into a cluster: a coordinator holds metadata and routes queries, workers hold hash-sharded rows.
It fits two workloads: multi-tenant SaaS (nearly every query filters on a tenant id) and real-time analytics over
high-volume append-only events. Everything else should stay on one node first; see
[Sharding or something simpler](#sharding-or-something-simpler).

## Version, support and licence

| Fact | Value |
|---|---|
| Latest release | 14.4.1 (2026-12-04); older lines 13.6.0, 14.3.0 |
| PostgreSQL | Citus 14.x accepts 16, 17, 18; Citus 14.0 dropped 15 and added 18; Citus 13.x covers 15 to 17; 19 is only in the unreleased development branch |
| Licence | AGPL v3 (the whole database is open source) |
| Docs site | `docs.citusdata.com/en/stable` is labelled 13.0.1 and lags the code; signatures below follow the source |

Because PostgreSQL 19 has no Citus release, a cluster that needs Citus stays on 18 until a Citus release lists 19. Check
the supported majors before planning a major upgrade.

## Setup

```sql
-- postgresql.conf on every node (restart)
-- shared_preload_libraries = 'citus'
-- wal_level = logical          -- needed for non-blocking rebalancing and shard moves

CREATE EXTENSION citus;
SELECT citus_version();

SELECT citus_set_coordinator_host('coord.contoso.example', 5432);   -- single-node cluster: coordinator also holds shards
SELECT citus_add_node('worker-1.contoso.example', 5432);            -- superuser, on the coordinator
```

Packages follow `postgresql-<pg>-citus-<major>.<minor>`. A node added later gets shards of new tables only until you
rebalance. Reference tables are copied to a new node on add.

## Distributed tables and the distribution column

```sql
SELECT create_distributed_table('sales.orders', 'tenant_id');
SELECT create_distributed_table_concurrently('sales.order_lines', 'tenant_id');   -- avoids blocking writes (11.1+)
SELECT undistribute_table('sales.orders');                                        -- back to a local table
SELECT alter_distributed_table('sales.orders', shard_count := 64, cascade_to_colocated := true);
```

Signature: `create_distributed_table(table_name regclass, distribution_column text, distribution_type citus.distribution_type DEFAULT 'hash', colocate_with text DEFAULT 'default', shard_count int DEFAULT NULL)`.
Default `citus.shard_count` is 32.

Choosing the distribution column:

- Multi-tenant: the tenant id, present in every table including join tables. All queries filter on it so each routes to one node.
- Analytics: a high-cardinality entity id (user, device, site) with an even spread; never a low-cardinality status column.
- Time series: never the timestamp. Partition natively by time and distribute by tenant or entity id.
- Primary keys, unique constraints and foreign keys between distributed tables must include the distribution column.
  A `UUID` or identity column alone cannot be the primary key; use `PRIMARY KEY (tenant_id, id)`.

```sql
CREATE TABLE sales.orders (
	tenant_id UUID NOT NULL,
	id UUID NOT NULL DEFAULT uuidv7(),
	placed_at TIMESTAMPTZ NOT NULL DEFAULT now(),
	CONSTRAINT pk_orders PRIMARY KEY (tenant_id, id)
);
```

(`uuidv7()` since 18; use `uuid_generate_v4()` before that.) The distribution column's type cannot be altered in place;
`alter_distributed_table(..., distribution_column := ...)` re-shards.

## Colocation and reference tables

Tables with the same distribution column type and shard count form a colocation group: shards covering the same hash range
live on the same node and move together. That enables local joins, foreign keys and pushed-down `INSERT ... SELECT`.

```sql
SELECT create_distributed_table('sales.order_lines', 'tenant_id', colocate_with => 'sales.orders');
SELECT create_distributed_table('audit.events', 'tenant_id', colocate_with => 'none');   -- new group
SELECT update_distributed_table_colocation('audit.events', colocate_with => 'sales.orders');
SELECT create_reference_table('sales.currencies');
```

- The default `colocate_with => 'default'` colocates with any table of the same type and shard count; use `'none'` for
  unrelated tables so rebalancing is not coupled.
- A reference table has one shard replicated to every node, for small lookup tables joined everywhere. Writes use two-phase
  commit. A distributed table may reference it with a foreign key; a reference table cannot reference a distributed table.
- Joins between distributed tables not colocated need repartition joins (`citus.enable_repartition_joins`, off by default,
  slow) or a reference table. Joining an `INTEGER` to a `BIGINT` distribution column is not colocated.

## Schema-based sharding

Citus 12.0+. A schema is the unit of distribution, no shard key and no query changes (point `search_path` at the schema).

```sql
SET citus.enable_schema_based_sharding TO ON;          -- new schemas are distributed
CREATE SCHEMA tenant_a;
CREATE TABLE tenant_a.users (id UUID PRIMARY KEY, name TEXT);

SELECT citus_schema_distribute('tenant_b');            -- convert an existing schema (no distributed or reference tables inside)
SELECT citus_schema_undistribute('tenant_b');
SELECT citus_schema_move('tenant_a', 'worker-2.contoso.example', 5432);
```

| Row-based (shard key) | Schema-based |
|---|---|
| tenant column in every table and every query | schema per tenant, any schema shape |
| 1 to 1M+ tenants, best density | about 1 to 10 thousand tenants |
| parallel cross-tenant queries, `isolate_tenant_to_new_shard` | no foreign keys across distributed schemas, no parallel cross-tenant queries |

## Rebalancing and moving data

Every distributed table needs a replica identity (a primary key counts) for logical-replication based moves.

```sql
SELECT * FROM get_rebalance_table_shards_plan();   -- dry run
SELECT citus_rebalance_start();                    -- background job, returns a job id
SELECT citus_rebalance_wait();
SELECT citus_move_shard_placement(102008, 'worker-1.contoso.example', 5432, 'worker-2.contoso.example', 5432);
SELECT isolate_tenant_to_new_shard('sales.orders', '8d6f1a34-0000-0000-0000-000000000000'::uuid, 'CASCADE');   -- one large tenant
```

`citus_rebalance_start(rebalance_strategy name DEFAULT NULL, drain_only boolean DEFAULT false, shard_transfer_mode DEFAULT 'auto', ...)`
has no `threshold` argument in the source. The older `rebalance_table_shards()` (with `threshold`) is deprecated since 11.2
but still present. Reads and writes continue during a rebalance since 11.0 (`shard_transfer_mode` `auto`,
`force_logical`, `block_writes`).

## Columnar access method

Append-only compressed storage for analytics; mix with row partitions under one parent.

```sql
CREATE TABLE sales.events_archive (LIKE sales.events) USING columnar;
ALTER TABLE sales.events_archive SET (columnar.compression = zstd, columnar.compression_level = 5);
SELECT alter_table_set_access_method('sales.events_archive', 'columnar');   -- converting drops indexes
```

| Option | Default |
|---|---|
| `columnar.compression` | `zstd` (also `none`, `pglz`, `lz4`, `lz4hc`) |
| `columnar.stripe_row_limit` | 150000 |
| `columnar.chunk_group_row_limit` | 10000 |

Options affect new data only. Load in bulk (`COPY`, `INSERT ... SELECT`); single-row inserts make small stripes (repair with
`VACUUM (FULL)`). Not supported: `UPDATE`, `DELETE`, foreign keys, `ON CONFLICT` (except `DO NOTHING` with no target), tuple
locks (`FOR UPDATE`), TOAST, unlogged tables, logical decoding, GiST/GIN/BRIN indexes. B-tree and hash indexes work.
From 13.2 columnar ships as `citus_columnar`.

## Limits and gotchas

| Mistake | Fix |
|---|---|
| Distributing by a low-cardinality or time column | Pick a high-cardinality entity or tenant id; partition time natively |
| Primary key without the distribution column | Use a composite key that starts with it |
| Foreign key from a reference table to a distributed table | Not supported; reverse it or distribute both colocated |
| `UPDATE` that changes the distribution column | Rejected; delete and insert, or re-shard with `alter_distributed_table` |
| Reading `pg_total_relation_size` for cluster size | It sees the coordinator only; use `citus_table_size(regclass)` |
| Multi-shard transactions assumed snapshot-consistent | There is no cross-shard snapshot isolation; concurrent multi-shard reads can see partial commits |
| `CREATE ROLE`, `CREATE DATABASE` expected on workers | Not propagated; run with `run_command_on_workers` |
| Queries without the tenant filter | They fan out to all shards and aggregate on the coordinator; add the filter |
| Following the 13.0 docs for rebalance arguments | Use the source signatures above; docs lag |
| Planning a PostgreSQL 19 upgrade | No Citus release supports 19 yet |

## Sharding or something simpler

| Option | Choose when | Avoid when | Link |
|---|---|---|---|
| Single node, bigger machine and tuned indexes | data and write rate fit one node with headroom; most systems | one node's disk, memory or write throughput is the measured limit | [performance-explain.md](../../operations/performance-explain.md) |
| Native partitioning | one huge time or key ranged table; need cheap retention and pruning | work is bound by CPU or write throughput of the single node | [partitioning.md](../../schema/partitioning.md) |
| Citus | measured single-node limit, a shard key present in almost every query, and the app can adopt composite keys | ad hoc queries across all rows dominate, or constraints cannot include a shard key | this file |

## Sources

- https://docs.citusdata.com/en/stable/sharding/data_modeling.html
- https://docs.citusdata.com/en/stable/sharding/colocation.html
- https://docs.citusdata.com/en/stable/develop/api_udf.html
- https://docs.citusdata.com/en/stable/develop/api_guc.html
- https://docs.citusdata.com/en/stable/get_started/concepts.html
- https://docs.citusdata.com/en/stable/admin_guide/cluster_management.html
- https://docs.citusdata.com/en/stable/admin_guide/table_management.html
- https://docs.citusdata.com/en/stable/use_cases/multi_tenant.html
- https://docs.citusdata.com/en/stable/use_cases/realtime_analytics.html
- https://github.com/citusdata/citus

Verified against Citus 14.4.1 on 2026-12-06.
