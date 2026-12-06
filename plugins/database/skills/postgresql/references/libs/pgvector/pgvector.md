# pgvector

Vector similarity search in PostgreSQL: column types, distance operators, HNSW and IVFFlat indexes, filtered search and
build settings; open it for embeddings, nearest-neighbour queries or ANN index tuning.

Applies to: pgvector 0.8.7 on PostgreSQL 15 to 19 (the README says Postgres 13+; the changelog does not name 19, but
PGDG ships `postgresql-19-pgvector` 0.8.7 and HNSW indexes work on 19.0, checked 2026-12-06)

## Contents

- [When to choose it](#when-to-choose-it)
- [Install and enable](#install-and-enable)
- [Types and dimension limits](#types-and-dimension-limits)
- [Distance operators and operator classes](#distance-operators-and-operator-classes)
- [Schema and queries](#schema-and-queries)
- [HNSW](#hnsw)
- [IVFFlat](#ivfflat)
- [Filtering and iterative scans](#filtering-and-iterative-scans)
- [Index builds](#index-builds)
- [Gotchas](#gotchas)
- [Sources](#sources)

## When to choose it

pgvector keeps embeddings next to the relational data: one transaction, joins, row level security, backups. Choose it
when the corpus fits one PostgreSQL node and queries mix similarity with ordinary filters. Look at a dedicated vector
store only when ANN latency on a very large corpus is the whole workload. Exact search (no index) is always correct and
is the right choice when a filter already narrows the candidates to a small set.

## Install and enable

```sql
CREATE EXTENSION IF NOT EXISTS vector;   -- extension name is vector, not pgvector
```

- After upgrading the package, run `ALTER EXTENSION vector UPDATE;` in each database that uses it.
- Source builds default to `-march=native`; build with `make OPTFLAGS=""` for a binary that must run on other CPUs.
- **Unreleased 1.0.0 changes are not current.** The top changelog section "1.0.0 (unreleased)" drops PostgreSQL 13 and
  14, turns HNSW iterative scans on by default and changes the IVFFlat `probes` default to `sqrt(lists)`. In 0.8.x none
  of that applies; set the values explicitly.

## Types and dimension limits

| Type | Stores | Max dimensions stored | Max dimensions indexed |
|---|---|---|---|
| `vector(n)` | 4 byte floats | 16,000 | 2,000 (HNSW and IVFFlat) |
| `halfvec(n)` | 2 byte floats | 16,000 | 4,000 (HNSW and IVFFlat) |
| `bit(n)` | bits | see README | 64,000 (HNSW and IVFFlat) |
| `sparsevec(n)` | non-zero elements only | 16,000 non-zero elements | 1,000 non-zero elements (HNSW only; IVFFlat does not support it) |

- Declare the dimension: `vector(1536)`. A column that is indexed directly needs a fixed dimension.
- Above 2,000 dimensions, index a `halfvec` cast of the column (see below) or reduce dimensions at the embedding model.

## Distance operators and operator classes

| Operator | Distance | Operator class (`vector`) | Notes |
|---|---|---|---|
| `<->` | L2 (Euclidean) | `vector_l2_ops` | HNSW and IVFFlat |
| `<#>` | negative inner product | `vector_ip_ops` | HNSW and IVFFlat; negative because Postgres only supports ASC order index scans on operators, multiply by -1 for the real inner product |
| `<=>` | cosine distance | `vector_cosine_ops` | HNSW and IVFFlat; cosine similarity is `1 - (a <=> b)` |
| `<+>` | L1 (taxicab) | `vector_l1_ops` | HNSW only |
| `<~>` | Hamming (`bit`) | `bit_hamming_ops` | HNSW and IVFFlat |
| `<%>` | Jaccard (`bit`) | `bit_jaccard_ops` | HNSW only |

- `halfvec` and `sparsevec` use the same suffixes with a `halfvec_` or `sparsevec_` prefix (`halfvec_cosine_ops`).
- The operator class in `CREATE INDEX` must match the operator in `ORDER BY`; otherwise the planner cannot use the index
  and runs an exact scan with no error.
- For vectors normalised to length 1 (OpenAI embeddings are), inner product `<#>` gives the best performance. The README
  does not tell you to normalise for cosine.

## Schema and queries

```sql
CREATE TABLE sales.documents (
	id          UUID         NOT NULL DEFAULT uuidv7(),   -- 18+; else uuid_generate_v4()
	tenant_id   UUID         NOT NULL,
	title       TEXT         NOT NULL,
	embedding   vector(1536) NOT NULL,
	created_at  TIMESTAMPTZ  NOT NULL DEFAULT now(),
	CONSTRAINT pk_documents PRIMARY KEY (id),
	CONSTRAINT chk_documents_title CHECK (char_length(title) BETWEEN 1 AND 500)
);

-- k nearest neighbours: ORDER BY <distance operator> ASC plus LIMIT is required for the index to be used
SELECT d.id, d.title, d.embedding <=> $1 AS distance
FROM sales.documents d
WHERE d.tenant_id = $2
ORDER BY d.embedding <=> $1
LIMIT 10;
```

- `$1` is a vector literal (`'[0.1,0.2,...]'`) or a driver parameter cast `$1::vector`.
- The index is used only for `ORDER BY <distance operator> ... ASC LIMIT n`. `ORDER BY 1 - (embedding <=> $1) DESC`
  does not use it: order by the raw operator and compute the similarity in the select list.
- A distance range in `WHERE` uses the index only together with `ORDER BY` and `LIMIT`.

```sql
-- Index a halfvec cast to go past 2,000 dimensions (query with the same cast)
CREATE INDEX idx_documents_embedding ON sales.documents
	USING hnsw ((embedding::halfvec(3072)) halfvec_cosine_ops);

SELECT d.id FROM sales.documents d
ORDER BY d.embedding::halfvec(3072) <=> $1::halfvec(3072)
LIMIT 10;

-- Binary quantisation: coarse Hamming search, then re-rank exactly
CREATE INDEX idx_documents_bq ON sales.documents
	USING hnsw ((binary_quantize(embedding)::bit(1536)) bit_hamming_ops);

SELECT x.id FROM (
	SELECT d.id, d.embedding
	FROM sales.documents d
	ORDER BY binary_quantize(d.embedding)::bit(1536) <~> binary_quantize($1::vector)
	LIMIT 100
) x
ORDER BY x.embedding <=> $1::vector
LIMIT 10;
```

## HNSW

Graph index; it can be built on an empty table.

```sql
CREATE INDEX idx_documents_embedding ON sales.documents
	USING hnsw (embedding vector_cosine_ops)
	WITH (m = 16, ef_construction = 64);

SET LOCAL hnsw.ef_search = 100;   -- inside a transaction, scoped to the query
```

| Parameter | Default | Effect |
|---|---|---|
| `m` (build) | 16 | links per node; higher means better recall, larger index |
| `ef_construction` (build) | 64 | build candidate list; higher means better recall, slower build |
| `hnsw.ef_search` (query) | 40 | candidates per query; higher means better recall, slower |

- Tune `hnsw.ef_search` first; raise `m` and `ef_construction` only when recall is still short at a high `ef_search`.
- Use `SET LOCAL` inside a transaction so a transaction pooler does not leak the setting to another client (see
  [pgbouncer.md](../pgbouncer/pgbouncer.md)).

## IVFFlat

Inverted lists over k-means centroids. Create it **after** the data is loaded: the centroids are computed from the rows
present at build time.

```sql
CREATE INDEX idx_documents_embedding_ivf ON sales.documents
	USING ivfflat (embedding vector_l2_ops) WITH (lists = 1000);

SET ivfflat.probes = 32;
```

| Setting | Default | Guidance |
|---|---|---|
| `lists` (build) | none | start with rows / 1000 up to 1M rows, `sqrt(rows)` above 1M |
| `ivfflat.probes` (query) | 1 | start near `sqrt(lists)`; `probes = lists` is an exact search and the planner will not use the index |

| Choose | When |
|---|---|
| HNSW | default: the data changes continuously, or the table starts empty |
| IVFFlat | the data is loaded in bulk first and index build time or size matters more than recall at a given speed |
| No index (exact) | a filter or B-tree already narrows the candidates to a small set |

## Filtering and iterative scans

The `WHERE` clause is applied **after** the index scan. With a filter that matches 10 percent of rows and
`hnsw.ef_search = 40`, a query returns about 4 rows instead of 10.

| Situation | Approach |
|---|---|
| Very selective filter | B-tree on the filter column; the planner uses exact search over the few matches |
| Few distinct filter values (tenant, status) | partial index per value: `CREATE INDEX ... USING hnsw (embedding vector_cosine_ops) WHERE (tenant_id = '...')` |
| Many distinct values | `LIST` partitioning on the filter column, one index per partition (see [partitioning.md](../../schema/partitioning.md)) |
| Moderate selectivity | iterative scan (below) |

Iterative index scans (since 0.8.0) keep scanning until enough rows pass the filter. Enable them explicitly in 0.8.x:

```sql
SET hnsw.iterative_scan = relaxed_order;   -- strict_order | relaxed_order
SET hnsw.max_scan_tuples = 20000;          -- default 20000: scan limit
SET hnsw.scan_mem_multiplier = 2;          -- default 1: multiple of work_mem the scan may use

SET ivfflat.iterative_scan = relaxed_order;
SET ivfflat.max_probes = 100;              -- cap on probed lists
```

- `strict_order` keeps exact distance order. `relaxed_order` can return results slightly out of order; to restore the
  order, wrap the query in a materialised CTE and sort (the `+ 0` is needed on PostgreSQL 17 and later):

```sql
WITH nearest AS MATERIALIZED (
	SELECT d.id, d.embedding <=> $1 AS distance
	FROM sales.documents d
	WHERE d.tenant_id = $2
	ORDER BY d.embedding <=> $1
	LIMIT 10
)
SELECT n.id, n.distance FROM nearest n ORDER BY n.distance + 0;
```

- Check plans with `EXPLAIN (ANALYZE, BUFFERS)`; a sequential scan or a separate sort means the index was skipped (see
  [performance-explain.md](../../operations/performance-explain.md)).

## Index builds

- Builds are much faster when the graph fits in `maintenance_work_mem`; set it for the build session and do not
  exhaust RAM: `SET maintenance_work_mem = '8GB';`.
- Parallel build: `max_parallel_maintenance_workers` defaults to 2; the README suggests `SET max_parallel_maintenance_workers = 7;`
  for a large build.
- Use `CREATE INDEX CONCURRENTLY` on a live table.
- Vacuuming an HNSW index is slow: run `REINDEX INDEX CONCURRENTLY` first, then `VACUUM`.

## Gotchas

| Mistake | Fix |
|---|---|
| `ORDER BY 1 - (embedding <=> $1) DESC` | order by the raw operator ascending and compute similarity in the select list |
| Operator class does not match the query operator | rebuild with `vector_cosine_ops` for `<=>`, `vector_l2_ops` for `<->`, `vector_ip_ops` for `<#>` |
| Filtered query returns fewer than `LIMIT` rows | partial index, partition, B-tree, or iterative scans |
| IVFFlat built on an empty or tiny table | load the data first, then create the index |
| Default `ivfflat.probes = 1` | set it, starting near `sqrt(lists)` |
| Relying on 1.0 behaviour (iterative scans on, `probes = sqrt(lists)`) | not released; set values explicitly |
| `<#>` result used as an inner product | it is the negative inner product |

## Sources

- https://github.com/pgvector/pgvector
- https://github.com/pgvector/pgvector/blob/master/CHANGELOG.md

Verified against pgvector 0.8.7 on 2026-12-06.
