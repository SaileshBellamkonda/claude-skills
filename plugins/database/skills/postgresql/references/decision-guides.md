# PostgreSQL decision guides

How to choose between the options PostgreSQL offers for keys, types, routines, writes, indexes, partitioning, extensions
and tests, with a default for each choice. Open it for any "which should I use" question.

Applies to: PostgreSQL 15 to 19 (current to 19.0)

## Contents

- [How to use these guides](#how-to-use-these-guides)
- [Primary keys](#primary-keys)
- [Text and value sets](#value-sets)
- [Routine kind](#routine-kind)
- [Definer or invoker](#definer-or-invoker)
- [Upsert and merge](#upsert-and-merge)
- [Isolation and locking](#isolation-and-locking)
- [Online table rebuild](#online-table-rebuild)
- [Connection pooling](#connection-pooling)
- [Index type](#index-type)
- [Partition or not](#partition-or-not)
- [jsonb or columns](#jsonb-or-columns)
- [Case-insensitive text](#case-insensitive-text)
- [Core feature or extension](#core-feature-or-extension)
- [Test approach](#test-approach)
- [Sources](#sources)

## How to use these guides

Each table is **Options**, **Choose when**, **Avoid when**, **Link**; the first row is the default. A project rule beats
the default ([naming-and-layout.md](conventions/naming-and-layout.md#precedence-who-decides-the-style)).

## Primary keys

| Options | Choose when | Avoid when | Link |
|---|---|---|---|
| `UUID DEFAULT uuidv7()` (since 18) | Default: ids are generated in several places, exposed in APIs, or merged across databases; time-ordered, so B-tree inserts stay local | The server is below 18 | [data-types.md](schema/data-types.md) |
| `UUID DEFAULT uuid_generate_v4()` (`uuid-ossp`) or `gen_random_uuid()` | Below 18, where the house default is `uuid-ossp` | 18 and later; very write-heavy tables (random inserts scatter the index) | [script-structure.md](conventions/script-structure.md#extensions) |
| `BIGINT GENERATED ALWAYS AS IDENTITY` | Internal tables, compact keys, strict insert order | Ids leave the database or must not be guessable | [data-types.md](schema/data-types.md) |
| `serial` / `bigserial` | Never in new code | Always | [deprecations.md](deprecations.md) |

## Value sets

| Options | Choose when | Avoid when | Link |
|---|---|---|---|
| `TEXT` + named `CHECK (col IN (...))` | Default: a short list that changes rarely and carries no data | Values need labels, ordering or other attributes | [data-types.md](schema/data-types.md) |
| Lookup table + foreign key | Values carry data (label, sort order, active flag) or change at runtime | A fixed handful of codes, where the join is pure cost | [constraints-keys.md](schema/constraints-keys.md) |
| `CREATE TYPE ... AS ENUM` (guarded by `to_regtype`) | A truly fixed set where compact storage and enum ordering help | Values may be removed or renamed; a value added must be usable in the same transaction | [data-types.md](schema/data-types.md) |
| `CREATE DOMAIN` with a `CHECK` | The same rule repeats on many columns (email, positive amount) | One column only: a named table `CHECK` is clearer | [data-types.md](schema/data-types.md) |
| `TEXT` + `CHECK (char_length(col) <= n)` | A length limit that is a real business rule | Adding a limit "just in case" | [data-types.md](schema/data-types.md) |

## Routine kind

| Options | Choose when | Avoid when | Link |
|---|---|---|---|
| `fn_*` function `RETURNS TABLE` | Reads: the caller gets rows | It writes business data | [routines.md](conventions/routines.md#query-functions) |
| `sp_*` procedure with `INOUT` results | Writes: insert, update, delete, with generated values returned | The caller needs a result set | [routines.md](conventions/routines.md#write-procedures) |
| `fn_claim_*` function with `FOR UPDATE SKIP LOCKED` | A worker must lock, lease and receive one item atomically | Anything beyond lease columns would change | [routines.md](conventions/routines.md#claim-functions) |
| `LANGUAGE sql` with `RETURN` / `BEGIN ATOMIC` | Small pure helpers: inlined, dependency-tracked | Control flow, dynamic SQL, polymorphic arguments | [routines.md](conventions/routines.md#volatility-parallel-and-sql-bodies) |
| Invoker procedure that commits in batches | Backfills and purges run by an operator or scheduler | API calls; anything called inside a transaction | [routines.md](conventions/routines.md#transaction-control) |

## Definer or invoker

| Options | Choose when | Avoid when | Link |
|---|---|---|---|
| SECURITY DEFINER + pinned `search_path` + `REVOKE FROM PUBLIC` | Default for API routines: the app role gets `EXECUTE` only, no table rights | Trigger functions; batch procedures that commit; projects that set `security_definer: forbidden` | [routines.md](conventions/routines.md#security-definer-checklist) |
| SECURITY INVOKER (default) | Trigger functions, helpers, maintenance; projects that grant table rights and rely on RLS per caller | The routine must reach tables the caller may not touch | [roles-privileges.md](security/roles-privileges.md) |

## Upsert and merge

| Options | Choose when | Avoid when | Link |
|---|---|---|---|
| `INSERT ... ON CONFLICT (key) DO UPDATE / DO NOTHING` | Default: insert-or-update on a unique key; concurrency-safe | Matching on something other than a unique constraint | [dml-upsert-copy.md](sql/dml-upsert-copy.md) |
| `MERGE` (with `RETURNING` since 17) | Synchronizing a target from a source with insert, update and delete branches | High concurrency on the same keys: `MERGE` can still raise unique violations | [dml-upsert-copy.md](sql/dml-upsert-copy.md) |
| Write, then check `FOUND` | Update-only or delete-only paths | Insert-or-update (races) | [routines.md](conventions/routines.md#write-procedures) |

## Isolation and locking

| Options | Choose when | Avoid when | Link |
|---|---|---|---|
| READ COMMITTED with atomic statements and row locks | Default: single-statement writes, `FOR UPDATE`/`FOR NO KEY UPDATE` on the rows you change | An invariant spans rows no single lock protects | [concurrency-locking.md](sql/concurrency-locking.md#isolation-levels) |
| SERIALIZABLE with a client retry on 40001 | Invariants across many rows (balances, quotas) | Long transactions; clients that cannot retry | [concurrency-locking.md](sql/concurrency-locking.md#isolation-levels) |
| `pg_advisory_xact_lock(key)` | Mutual exclusion when no row exists to lock | A row could be locked instead; session-level locks behind a pooler | [concurrency-locking.md](sql/concurrency-locking.md#advisory-locks) |

## Online table rebuild

| Options | Choose when | Avoid when | Link |
|---|---|---|---|
| `REPACK (CONCURRENTLY)` (since 19) | A bloated logged table with a primary key, rebuilt while it serves traffic | Partitioned, unlogged or catalog tables; servers below 19 | [maintenance.md](operations/maintenance.md#rebuilding-tables) |
| pg_repack | Servers 15 to 18, or 19 where core REPACK does not fit (partitioned tables); the table has a primary key or unique not-null index | 19, where the core command fits | [pg_repack.md](libs/pg_repack/pg_repack.md) |
| `VACUUM FULL` / plain `REPACK` | Small tables or a maintenance window | The table serves traffic (`ACCESS EXCLUSIVE` throughout) | [maintenance.md](operations/maintenance.md#rebuilding-tables) |

## Connection pooling

| Options | Choose when | Avoid when | Link |
|---|---|---|---|
| PgBouncer transaction pooling | Many clients, all state set per transaction (`set_config(..., true)`) | Session `SET`, `LISTEN`, session advisory locks, `WITH HOLD` cursors | [pgbouncer.md](libs/pgbouncer/pgbouncer.md) |
| Session pooling or direct connections | Session features are needed, or few long-lived clients | Thousands of mostly idle clients | [pgbouncer.md](libs/pgbouncer/pgbouncer.md) |

## Index type

| Options | Choose when | Avoid when | Link |
|---|---|---|---|
| B-tree | Default: equality, ranges, sorting, uniqueness, `LIKE 'prefix%'` with `text_pattern_ops` or C collation | Containment, full-text, overlap | [indexes.md](schema/indexes.md) |
| GIN | jsonb containment, arrays (`@>`, `&&`), full-text `tsvector`, trigram `LIKE '%x%'` | Heavily updated columns where pending-list cost hurts; range scans | [indexes.md](schema/indexes.md) |
| GiST / SP-GiST | Ranges and exclusion constraints, geometry, nearest-neighbour ordering | Plain equality and sorting | [indexes.md](schema/indexes.md) |
| BRIN | Very large append-only tables whose rows arrive in key order (time series) | Randomly ordered data; selective point lookups | [indexes.md](schema/indexes.md) |
| Hash | Equality only on long values, where it is smaller than B-tree | Ranges, sorting, uniqueness, multicolumn | [indexes.md](schema/indexes.md) |
| Partial / expression / covering (`INCLUDE`) | Queries filter on a fixed predicate, a function of a column, or need index-only scans | The predicate or expression differs from the queries | [indexes.md](schema/indexes.md) |

## Partition or not

| Options | Choose when | Avoid when | Link |
|---|---|---|---|
| No partitioning | Default: tables that fit comfortably and whose data is not dropped by age | Retention by age on hundreds of millions of rows | [partitioning.md](schema/partitioning.md) |
| Range partitioning by time | Retention or archiving by period; queries filter on the time key | Queries rarely filter on the key (every partition is scanned) | [partitioning.md](schema/partitioning.md) |
| List or hash partitioning | Tenants or regions (list); spreading write load evenly (hash) | Small tables; many tiny partitions | [partitioning.md](schema/partitioning.md) |
| pg_partman for automation | Creating future partitions and dropping old ones on a schedule | One-off static partitions | [pg_partman.md](libs/pg_partman/pg_partman.md) |

## jsonb or columns

| Options | Choose when | Avoid when | Link |
|---|---|---|---|
| Typed columns | Default: attributes every row has, that you filter, join, constrain or index | The attributes are open-ended per row | [data-types.md](schema/data-types.md) |
| jsonb column + `CHECK (jsonb_typeof(...) = 'object')` + GIN | Sparse, schemaless or client-defined attributes | Values needing foreign keys, uniqueness or frequent updates of one key | [json-and-search.md](schema/json-and-search.md) |
| `json` | Preserving the exact input text and key order | Querying or indexing | [json-and-search.md](schema/json-and-search.md) |

## Case-insensitive text

| Options | Choose when | Avoid when | Link |
|---|---|---|---|
| Unique index on `lower(col)`, queries use `lower(col)` | Default: emails, user names | Many queries forget the `lower()` | [indexes.md](schema/indexes.md) |
| Nondeterministic ICU collation | Case- or accent-insensitive comparison everywhere for a column; `LIKE` works since 18 | Below 18 when `LIKE` is needed; pattern-heavy columns | [data-types.md](schema/data-types.md) |
| `citext` | Existing schemas that already use it | New designs on 18+ | [contrib-modules.md](extensions/contrib-modules.md) |

## Core feature or extension

| Options | Choose when | Avoid when | Link |
|---|---|---|---|
| Core feature | It covers the need: `uuidv7()`, `gen_random_uuid()`, declarative partitioning, SQL/JSON, `REPACK` (19) | It lacks a capability you need | [feature-matrix.md](versions/feature-matrix.md) |
| Bundled contrib module | `pg_trgm`, `btree_gist`, `pg_stat_statements`, `pgcrypto` and similar fill the gap | The managed service does not offer it | [contrib-modules.md](extensions/contrib-modules.md) |
| Third-party extension | A capability core lacks (vectors, spatial, scheduling, sharding) | It ties you to one host or major; check support for the target major first | [pgvector.md](libs/pgvector/pgvector.md), [postgis.md](libs/postgis/postgis.md), [pg_cron.md](libs/pg_cron/pg_cron.md), [citus.md](libs/citus/citus.md) |

## Test approach

| Options | Choose when | Avoid when | Link |
|---|---|---|---|
| pgTAP in the database | Default: routines, constraints, privileges and audit behaviour, tested where they live | The project has chosen another framework | [pgtap.md](testing/pgtap.md) |
| Application-side tests against a throwaway container | The project already runs integration tests in its own language | You need to assert catalog facts (privileges, definer settings) cheaply | [test-strategy.md](testing/test-strategy.md) |
| `pg_regress`-style expected-output files | Extensions and output-format checks | Application schemas | [test-strategy.md](testing/test-strategy.md) |

## Sources

- https://www.postgresql.org/docs/current/functions-uuid.html
- https://www.postgresql.org/docs/current/ddl-identity-columns.html
- https://www.postgresql.org/docs/current/datatype-enum.html
- https://www.postgresql.org/docs/current/sql-createdomain.html
- https://www.postgresql.org/docs/current/sql-createfunction.html
- https://www.postgresql.org/docs/current/sql-insert.html
- https://www.postgresql.org/docs/current/sql-merge.html
- https://www.postgresql.org/docs/current/indexes-types.html
- https://www.postgresql.org/docs/current/ddl-partitioning.html
- https://www.postgresql.org/docs/current/datatype-json.html
- https://www.postgresql.org/docs/current/collation.html
- https://www.postgresql.org/docs/current/citext.html
- https://pgtap.org/documentation.html

Verified against PostgreSQL 19.0 on 2026-12-06.
