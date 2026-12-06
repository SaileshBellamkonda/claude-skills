# Indexes

Choosing and building PostgreSQL indexes (B-tree, partial, expression, covering, GIN, GiST, SP-GiST, BRIN, hash), building
them online and recovering from failures; open it when adding an index, reviewing a slow query's access path or planning a
migration that creates or rebuilds indexes.

Applies to: PostgreSQL 15 to 19 (current to 19.0)

## Contents

- [Choosing an index type](#choosing-an-index-type)
- [Naming](#naming)
- [B-tree](#b-tree)
- [Multicolumn order](#multicolumn-order)
- [Partial indexes](#partial-indexes)
- [Expression indexes](#expression-indexes)
- [Covering indexes](#covering-indexes)
- [GIN](#gin)
- [GiST and SP-GiST](#gist-and-sp-gist)
- [BRIN](#brin)
- [Hash](#hash)
- [CREATE INDEX CONCURRENTLY](#create-index-concurrently)
- [REINDEX CONCURRENTLY](#reindex-concurrently)
- [Indexes on partitioned tables](#indexes-on-partitioned-tables)
- [Sources](#sources)

## Choosing an index type

| Query shape | Index | Notes |
|---|---|---|
| `=`, `<`, `>`, `BETWEEN`, `IN`, `ORDER BY`, anchored `LIKE 'abc%'` | B-tree (default) | only type that enforces `UNIQUE` |
| `jsonb @>`, `?`; `array @>`, `&&`; full text `@@` | GIN | see [GIN](#gin) |
| `ILIKE '%x%'`, regex, similarity | GIN with `gin_trgm_ops` (`pg_trgm`) | |
| range overlap `&&`, geometry, nearest neighbour `<->` | GiST | also exclusion constraints |
| huge append-only table, column correlates with row order | BRIN | tiny, lossy |
| equality only on a large table | hash | single column, no uniqueness; B-tree is usually enough |

Multicolumn indexes exist for B-tree, GiST, GIN and BRIN only; at most 32 columns including `INCLUDE` columns.
Every index slows writes and takes space: index for a measured query, and drop indexes the planner never uses.

## Naming

`idx_<table>_<cols>` for plain indexes, `uq_<table>_<cols>` for unique ones.

- `CREATE INDEX` takes **no schema in the index name**; the index is created in the table's schema:
  `CREATE INDEX idx_orders_customer_id ON sales.orders (customer_id)`. `CREATE INDEX sales.idx_x ON ...` is a syntax error.
- Later statements (`DROP INDEX`, `ALTER INDEX`, `REINDEX INDEX`, `COMMENT ON INDEX`) do accept the schema-qualified name,
  and the house rule is to qualify them.
- An index shares its namespace with tables, views and sequences in that schema, so a clash with any relation fails.
  Identifiers over 63 bytes are truncated; keep names short enough to stay unique after truncation.
- Without a name PostgreSQL generates one such as `films_lower_idx`; always name them.

```sql
CREATE INDEX idx_orders_customer_id_placed_at ON sales.orders (customer_id, placed_at DESC);
COMMENT ON INDEX sales.idx_orders_customer_id_placed_at IS 'Customer order history, newest first.';
```

`COMMENT ON INDEX ... IS NULL` removes the comment. A comment takes `SHARE UPDATE EXCLUSIVE`.

## B-tree

- Operators `< <= = >= >`, `BETWEEN`, `IN`, `IS [NOT] NULL`, and `LIKE`/`~` only when the pattern is a constant anchored at the
  start (and the index uses a matching operator class or the `C` collation).
- Deduplication is on by default (`deduplicate_items`); it is unsafe, so unused, for nondeterministic-collation text,
  `char(n)`, `numeric`, `jsonb`, floats, composite/array/range columns and any index with `INCLUDE`.
- Skip scan (since 18): a multicolumn index can serve a query with no condition, or a non-equality one, on its leading
  column(s) when later columns are restricted; the planner chooses it only when the leading column has few distinct values.
- `IN (constant list)` lookups are more efficient (since 17).
- An index entry cannot exceed about one third of a page; do not index large text or `bytea` directly (index a hash or
  an expression).
- Default `fillfactor` is 90.
- B-tree, GIN (since 18) and BRIN (since 17) indexes can be built in parallel; range-type GiST and B-tree builds are faster
  (since 18).

## Multicolumn order

- Equality columns first, then the range or sort column: `(customer_id, placed_at)` serves
  `WHERE customer_id = $1 AND placed_at >= $2` and `ORDER BY placed_at` for one customer.
- Equality on leading columns plus an inequality on the first column without equality always limits the scanned part
  of the index; conditions on later columns are only filters.
- Before 18 a query that omits the leading column cannot use the index efficiently; from 18 skip scan may, but a
  separate index on the second column is still better when it has many distinct leading values.
- More than three columns rarely helps unless usage is stylized.

## Partial indexes

```sql
CREATE UNIQUE INDEX uq_accounts_email_active ON sales.accounts (email) WHERE is_active;
CREATE INDEX idx_orders_open ON sales.orders (placed_at) WHERE status = 'open';
```

- Unique partial indexes enforce uniqueness only among rows matching the predicate ("one active row per key"); this is not
  expressible as a `UNIQUE` constraint.
- The planner must prove the query's `WHERE` implies the predicate; "parameterized query clauses do not work with a partial
  index", so `WHERE status = $1` does not match `WHERE status = 'open'` under a generic plan. Use literals in the query,
  or a full index.
- Do not use partial indexes as a substitute for partitioning (one per value); index `(category, data)` instead.

## Expression indexes

```sql
CREATE INDEX idx_customers_lower_email ON sales.customers (lower(email));
```

- The query must repeat the same expression: `WHERE lower(email) = $1`. Functions must be `IMMUTABLE`.
- The expression is recomputed on every insert and non-HOT update; index only what you query.
- A unique expression index enforces rules a plain constraint cannot.
- An index on `(data -> 'status')` serves `data -> 'status' = ...`, **not** `data @> '{"status":"open"}'`; for containment
  use a GIN index on `data` ([json-and-search.md](json-and-search.md#indexing-jsonb)).
- Very large expressions can be indexed (the `pg_index` catalog has a TOAST table since 18).

## Covering indexes

`INCLUDE` stores extra columns in the leaf pages so an index-only scan avoids the heap:

```sql
CREATE UNIQUE INDEX uq_orders_number ON sales.orders (order_number) INCLUDE (status, total);
```

- B-tree, GiST and SP-GiST only; not GIN. Included columns are not searchable and not part of uniqueness. No expressions.
- Index-only scans need the visibility map: it pays off when most heap pages are all-visible (run `VACUUM`), and only if the
  query touches nothing outside the index.
- B-tree deduplication is disabled for indexes with `INCLUDE`.

## GIN

Inverted index for values that contain many keys: arrays, `jsonb`, `tsvector`, trigrams.

| Operator class | Column | Operators | Choose when |
|---|---|---|---|
| `jsonb_ops` (default) | `jsonb` | `@> @? @@ ? ?\| ?&` | key-exists tests, path wildcards (`.*`, `.**`) |
| `jsonb_path_ops` | `jsonb` | `@> @? @@` | containment only; usually much smaller and faster; no entries for empty `{}`/`[]` |
| `array_ops` (default) | arrays | `&& @> <@ =` | tag lists |
| `tsvector_ops` | `tsvector` | `@@` | full text |
| `gin_trgm_ops` | `text` | `LIKE ILIKE ~ ~* =` and `% <% <<%` | substring and fuzzy search (`pg_trgm`) |

```sql
CREATE INDEX idx_events_payload ON sales.events USING gin (payload jsonb_path_ops);
CREATE INDEX idx_products_tags ON sales.products USING gin (tags);
-- uses the index:      WHERE tags @> ARRAY['sale']
-- cannot use the index: WHERE 'sale' = ANY (tags)
```

- `x = ANY (arr)` is not an `array_ops` operator, so it cannot use GIN; write `arr @> ARRAY[x]` or `arr && ARRAY[x]`.
- Writes go through a pending list (`fastupdate`, default on, flushed past `gin_pending_list_limit`, in kilobytes); switch
  `fastupdate` off for consistent insert latency at lower throughput.
- Builds are very sensitive to `maintenance_work_mem`; raise it for the build. Parallel builds since 18.
- GIN cannot do index-only scans and a multicolumn GIN searches equally well on any column.
- A trigram pattern with no extractable trigrams degenerates to a full index scan. `pg_trgm` thresholds:
  `pg_trgm.similarity_threshold` 0.3, `pg_trgm.word_similarity_threshold` 0.6.
- After upgrading to 18 and again to 19, reindex full-text and `pg_trgm` indexes (the character classification and
  collation provider used when parsing text changed); recompute stored `tsvector` values after 19.

## GiST and SP-GiST

| Use | Index |
|---|---|
| Range and multirange overlap, containment, adjacency; exclusion constraints | `USING gist` (default `range_ops`) |
| Geometry, nearest neighbour `ORDER BY a <-> b` | GiST, or SP-GiST `quad_point_ops`, `kd_point_ops` |
| Prefix and radix search on text (`^@`, `<`, `=`) | SP-GiST `text_ops` |
| `inet`/`cidr` containment | `USING gist (col inet_ops)` |
| Full text (smaller, lossy) | `USING gist (tsv)`; GIN is preferred |
| Trigram with `ORDER BY <->` | `gist_trgm_ops` (`siglen` default 12, range 1 to 2024) |

- GiST is lossy for some classes; the executor rechecks rows. GiST and SP-GiST support `INCLUDE`.
- Always name `inet_ops` explicitly for `inet`/`cidr`: the `btree_gist` classes for those types are broken, the default
  moves to the GiST `inet_ops` (since 19), and `pg_upgrade` refuses a cluster that has `gist_inet_ops` or `gist_cidr_ops`
  indexes. Fix: `CREATE INDEX ... USING gist (addr inet_ops)`, then drop the old index.
- `btree_gist` builds are faster with sorted input (since 18).

## BRIN

Block-range index: min/max (or a Bloom filter) per range of heap pages. Minuscule, but only effective when the column
correlates with physical row order.

```sql
CREATE INDEX idx_events_occurred_at ON sales.events USING brin (occurred_at) WITH (pages_per_range = 32, autosummarize = on);
```

- Use for append-only time series or monotonically increasing ids on very large tables. Poor for tables that are updated or
  randomly inserted into.
- `pages_per_range` defaults to 128; smaller values are more precise and larger. `autosummarize` is off by default; without
  it new ranges are summarized by `VACUUM` or `brin_summarize_new_values(regclass)`.
- Operator classes: `minmax` (default), `minmax_multi` (several intervals per range; `values_per_range` 8 to 256, default 32;
  tolerates outliers), `inclusion` (geometry, ranges, `inet`), `bloom` (equality on uncorrelated columns).
- Always lossy: results are rechecked. Parallel builds since 17.

## Hash

Crash-safe and WAL-logged; single column, equality only, no uniqueness, lossy (stores a 4-byte hash). Skewed values create
overflow chains and the index only shrinks through `REINDEX`. Choose B-tree unless profiling shows hash wins.

## CREATE INDEX CONCURRENTLY

```sql
CREATE INDEX CONCURRENTLY idx_orders_customer_id ON sales.orders (customer_id);
```

- Does not block `INSERT`, `UPDATE` or `DELETE`; a plain build blocks writes (reads continue). Costs two table scans and
  waits for older transactions, so it takes longer and needs more total work.
- **Cannot run in a transaction block**: not inside `BEGIN`, a function, procedure or `DO` block, nor a migration tool
  wrapper that opens a transaction. Run it as its own statement.
- Only one concurrent build per table at a time, and no other schema change to that table during it.
- Temporary tables always build non-concurrently.
- Only the first scan runs in parallel when `CONCURRENTLY` is used.

**Failure leaves an INVALID index.** A deadlock, a cancel or a uniqueness violation leaves an invalid index. Queries ignore
it, but it still slows every write, and `psql \d` shows `INVALID`. A failed unique build keeps enforcing uniqueness against
new writes. Find and clean up:

```sql
SELECT i.indexrelid::regclass AS index_name, i.indrelid::regclass AS table_name
FROM pg_index i
WHERE NOT i.indisvalid;

DROP INDEX CONCURRENTLY sales.idx_orders_customer_id;
CREATE INDEX CONCURRENTLY idx_orders_customer_id ON sales.orders (customer_id);
```

`REINDEX INDEX CONCURRENTLY sales.idx_orders_customer_id` is the alternative and is the only form that can rebuild an
invalid index concurrently. Add `IF NOT EXISTS` only with a name; it does not check the existing index matches.

## REINDEX CONCURRENTLY

```sql
REINDEX INDEX CONCURRENTLY sales.idx_orders_customer_id;
REINDEX TABLE CONCURRENTLY sales.orders;
```

- Builds a transient index, swaps names and constraints, then drops the old one; takes a `SHARE UPDATE EXCLUSIVE` session
  lock. Not allowed inside a transaction block. The `SCHEMA`, `DATABASE` and `SYSTEM` forms cannot run in a transaction
  block at all; `SYSTEM` has no `CONCURRENTLY`.
- Leftovers after a failure: `<name>_ccnew` is the invalid new index (drop it and retry); `<name>_ccold` is the old index that
  could not be dropped after a successful swap (just drop it). A digit may be appended.
- Indexes behind **exclusion constraints cannot be reindexed concurrently**; naming one errors, and table-level runs skip it.
  Reindex it without `CONCURRENTLY` in a maintenance window.
- Plain `REINDEX` takes `ACCESS EXCLUSIVE` on the index, blocking reads that use it, and blocks writes to the table.
- Requires `MAINTAIN` on the table (since 17; the owner before that), and database-wide forms need the owner or
  `pg_maintain`.
- Partitioned targets: each partition is rebuilt in its own transaction, so the command cannot run in a transaction block.
- `REINDEX ... TABLESPACE ts` rebuilds into another tablespace.
- `REPACK` (since 19) replaces `VACUUM FULL` and `CLUSTER` for bloated tables; it is not an index command.

## Indexes on partitioned tables

- `CREATE INDEX` on the parent recurses into every partition (and into future ones). `CREATE INDEX CONCURRENTLY` on a
  partitioned parent is not supported.
- Online workaround: create the parent index `ON ONLY`, build each partition's index concurrently, then attach:

```sql
CREATE INDEX idx_measurements_sensor_id ON ONLY sales.measurements (sensor_id);
CREATE INDEX CONCURRENTLY idx_measurements_2026_12_sensor_id ON sales.measurements_2026_12 (sensor_id);
ALTER INDEX sales.idx_measurements_sensor_id ATTACH PARTITION sales.idx_measurements_2026_12_sensor_id;
```

The parent index turns valid when every partition has an attached index. The same works for `UNIQUE` and `PRIMARY KEY` via
`ALTER TABLE ONLY ... ADD PRIMARY KEY` and `ALTER INDEX ... ATTACH PARTITION`.

- A unique index on a partitioned table must include every partition key column; see
  [partitioning.md](partitioning.md#primary-keys-and-unique-constraints).
- Non-B-tree unique indexes can be partition keys when the type supports equality (since 18).

## Sources

- https://www.postgresql.org/docs/current/indexes-types.html
- https://www.postgresql.org/docs/current/indexes-multicolumn.html
- https://www.postgresql.org/docs/current/indexes-partial.html
- https://www.postgresql.org/docs/current/indexes-expressional.html
- https://www.postgresql.org/docs/current/indexes-index-only-scans.html
- https://www.postgresql.org/docs/current/btree.html
- https://www.postgresql.org/docs/current/gin.html
- https://www.postgresql.org/docs/current/gist.html
- https://www.postgresql.org/docs/current/spgist.html
- https://www.postgresql.org/docs/current/brin.html
- https://www.postgresql.org/docs/current/hash-index.html
- https://www.postgresql.org/docs/current/pgtrgm.html
- https://www.postgresql.org/docs/current/sql-createindex.html
- https://www.postgresql.org/docs/current/sql-reindex.html
- https://www.postgresql.org/docs/current/sql-comment.html
- https://www.postgresql.org/docs/current/ddl-partitioning.html
- https://www.postgresql.org/docs/release/17.0/
- https://www.postgresql.org/docs/release/18.0/
- https://www.postgresql.org/docs/release/19.0/

Verified against PostgreSQL 19.0 on 2026-12-06.
