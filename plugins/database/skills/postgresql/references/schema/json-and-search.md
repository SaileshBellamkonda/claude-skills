# JSON and full-text search

Querying and indexing `jsonb` (operators, jsonpath, SQL/JSON constructors and query functions, `JSON_TABLE`), generated
columns, and full-text search with `tsvector`; open it when storing documents, writing JSON queries or adding search.

Applies to: PostgreSQL 15 to 19 (current to 19.0)

## Contents

- [jsonb operators](#jsonb-operators)
- [Indexing jsonb](#indexing-jsonb)
- [jsonpath](#jsonpath)
- [SQL/JSON constructors](#sqljson-constructors)
- [SQL/JSON query functions](#sqljson-query-functions)
- [JSON_TABLE](#json_table)
- [Generated columns](#generated-columns)
- [Full-text search](#full-text-search)
- [Query parsers](#query-parsers)
- [Ranking and weights](#ranking-and-weights)
- [Arrays with GIN](#arrays-with-gin)
- [Sources](#sources)

## jsonb operators

| Operator | Meaning | Notes |
|---|---|---|
| `->` / `->>` | field or element as `jsonb` / as `text` | int index (0-based, negative from end) or text key; NULL when the shape does not match |
| `#>` / `#>>` | path as `text[]` | `'{a,b,1}'` |
| `@>` / `<@` | contains / is contained | `'[1,2,3]' @> '[1,3]'` true; `'[1,2,[1,3]]' @> '[1,3]'` false (nesting matters) |
| `?` / `?\|` / `?&` | top-level key or string element exists / any / all | `?` does not look inside nested objects |
| `\|\|` | concatenate | not recursive |
| `-` / `#-` | delete key or element / delete at path | |
| `@?` / `@@` | jsonpath returns any item / jsonpath predicate result | suppress structural and datetime errors |

- Subscripting works for reads and writes: `payload['customer']['id']`, `UPDATE sales.events SET payload['status'] = '"paid"'`.
  The value assigned must be `jsonb`; a NULL source becomes an empty object or array; an intermediate scalar errors.
- `->>` returns text: compare with a cast (`(payload ->> 'qty')::INTEGER`) and expect NULL for a missing key.
- `jsonb` comparison operators exist; `json` has none.
- `jsonb_strip_nulls` takes an optional parameter to also remove null array elements (since 18).
- A `jsonb` null casts to a scalar type as SQL NULL (since 18); before, it raised an error.
- A single update rewrites and locks the whole row; keep frequently updated fields out of large documents.

## Indexing jsonb

```sql
CREATE INDEX idx_events_payload ON sales.events USING gin (payload);                   -- jsonb_ops
CREATE INDEX idx_events_payload_path ON sales.events USING gin (payload jsonb_path_ops);
CREATE INDEX idx_events_status ON sales.events ((payload ->> 'status'));                -- B-tree on one key
```

| Query | Needs |
|---|---|
| `payload @> '{"status": "open"}'` | GIN on `payload` (either class) |
| `payload ? 'refund'` | GIN with `jsonb_ops` only |
| `payload ->> 'status' = 'open'` | expression B-tree on `(payload ->> 'status')` |
| `payload -> 'tags' ? 'sale'` | GIN on `((payload -> 'tags'))`, or rewrite as `@>` against a GIN on `payload` |

- **An expression index on `(data -> 'status')` does not serve `data @> '{"status": ...}'`**; the index is used only when
  the query repeats the indexed expression. Likewise `jdoc -> 'tags' ? 'x'` cannot use a GIN on `jdoc`.
- `jsonb_path_ops` is "usually much smaller and more specific", supports `@> @? @@` only, has no entries for empty
  structures such as `{"a": {}}`, and cannot serve `?` or the `.*` and `.**` accessors.
- B-tree and hash on a whole `jsonb` column help only equality of entire documents.
- `jsonb_path_*_tz` functions are `STABLE` and cannot be used in indexes; the plain versions are `IMMUTABLE`.

## jsonpath

- `$` is the context item (must come first), `@` the current item in a filter `? (@.qty > 1)`, `$name` a passed variable.
- Accessors: `.key`, `."odd key"`, `.*`, `.**` (recursive), `[n]`, `[n to m]`, `[*]`, `last`.
- `lax` (default) auto-wraps and unwraps arrays; `strict` raises errors for missing keys and wrong shapes. Use `strict`
  with `.**`; in `lax` mode each match can come back twice.
- Filters: `== != < <= > >= && || !`, `like_regex "pat" flag "i"`, `starts with`, `exists (path)`, `is unknown`.
- Methods: `type() size() double() number() integer() bigint() decimal(p, s) ceiling() floor() abs() keyvalue()
  datetime()`; string methods `ltrim() rtrim() btrim() lower() upper() initcap() replace() split_part()` (since 19).
- Functions: `jsonb_path_exists`, `jsonb_path_match`, `jsonb_path_query`, `jsonb_path_query_array`,
  `jsonb_path_query_first(target, path [, vars [, silent]])`. `jsonb_path_match` needs a predicate;
  `jsonb_path_exists` needs a path that is not a predicate.
- Quote carefully in SQL: `jsonb_path_query(doc, '$.items[*] ? (@.qty > $min)', jsonb_build_object('min', 2))`; a backslash in
  a regex is doubled.

## SQL/JSON constructors

Standard syntax, since 16 unless marked. `JSON_*` names are grammar keywords, so they are written in uppercase.

| Construct | Since | Notes |
|---|---|---|
| `JSON_OBJECT(k VALUE v, ... [NULL \| ABSENT ON NULL] [WITH \| WITHOUT UNIQUE KEYS] [RETURNING t])` | 16 | keys must not be NULL |
| `JSON_ARRAY(v, ... [NULL \| ABSENT ON NULL] [RETURNING t])`, `JSON_ARRAY(query)` | 16 | query must return one column |
| `JSON_OBJECTAGG(...)`, `JSON_ARRAYAGG(...)` | 16 | aggregates |
| `expr IS [NOT] JSON [VALUE \| SCALAR \| ARRAY \| OBJECT] [WITH \| WITHOUT UNIQUE KEYS]` | 16 | |
| `JSON(expr)`, `JSON_SCALAR(expr)`, `JSON_SERIALIZE(expr [RETURNING t])` | 17 | |

```sql
SELECT JSON_OBJECT('id' VALUE o.id, 'total' VALUE o.total RETURNING jsonb) FROM sales.orders o;
```

- `RETURNING` takes `json`, `jsonb`, `bytea`, a character type or anything castable; the default is `json`, so add
  `RETURNING jsonb` when the result is stored in a `jsonb` column.
- **`JSON_ARRAY(query)` and `json_array()` over a query returning no rows return `[]` since 19; before they returned NULL.**
  Code that tested `IS NULL` for "no rows" changes behaviour on upgrade.
- `IS JSON` works on domains over `TEXT`, `JSON`, `JSONB`, `BYTEA` (since 19). `COPY ... TO` can output JSON, one array
  with `FORCE_ARRAY` (since 19).

## SQL/JSON query functions

All since 17. The context item is `jsonb` or text castable to it; a parse error there is always thrown, whatever
`ON ERROR` says.

| Function | Returns by default | `ON ERROR` default | Notes |
|---|---|---|---|
| `JSON_EXISTS(ctx, path [PASSING v AS n])` | boolean | `FALSE` | options `ERROR`, `TRUE`, `FALSE`, `UNKNOWN` |
| `JSON_QUERY(ctx, path ... [WRAPPER] [QUOTES] [RETURNING t])` | `jsonb` | `NULL` | `WITH [UNCONDITIONAL \| CONDITIONAL] WRAPPER`; `OMIT QUOTES` cannot combine with `WITH WRAPPER` |
| `JSON_VALUE(ctx, path [RETURNING t])` | `text` | `NULL` | one scalar only, strings unquoted; JSON null becomes SQL NULL |

```sql
SELECT JSON_VALUE(e.payload, '$.customer.id' RETURNING BIGINT DEFAULT 0 ON EMPTY)
FROM sales.events e
WHERE JSON_EXISTS(e.payload, 'strict $.items[*] ? (@.qty > $min)' PASSING 2 AS min);
```

- `ON EMPTY` and `ON ERROR` accept `ERROR`, `NULL`, `EMPTY [ARRAY | OBJECT]` or `DEFAULT expr`.
- A multi-item result in `JSON_VALUE` is an error (handled by `ON ERROR`).

## JSON_TABLE

Since 17; turns a document into rows, laterally joined to the source row; allowed in `FROM` of `SELECT`, `UPDATE`, `DELETE`
and as a `MERGE` source.

```sql
SELECT jt.line_no, jt.sku, jt.qty
FROM sales.events e,
	JSON_TABLE(e.payload, '$.items[*]' COLUMNS (
		line_no FOR ORDINALITY,
		sku TEXT PATH '$.sku',
		qty INTEGER PATH '$.qty' DEFAULT 0 ON EMPTY,
		has_discount BOOLEAN EXISTS PATH '$.discount',
		NESTED PATH '$.tags[*]' COLUMNS (tag TEXT PATH '$')
	)) AS jt;
```

- Column kinds: `FOR ORDINALITY`, typed `PATH`, `EXISTS PATH`, `NESTED [PATH] ... COLUMNS (...)`. Without `PATH`, a column
  reads `$.<name>`.
- Per-column `WRAPPER`, `QUOTES`, `ON EMPTY`, `ON ERROR`; a table-level `{ERROR | EMPTY [ARRAY]} ON ERROR` follows the
  `COLUMNS` list.
- Indexes do not apply to the generated rows; filter with `@>` or `JSON_EXISTS` on the source column first.

## Generated columns

| | `STORED` | `VIRTUAL` |
|---|---|---|
| Computed | on write, occupies storage | on read, no storage |
| Default | before 18 | **since 18** |
| Logical replication | supported (`publish_generated_columns`, since 18) | not supported |
| Indexing | the docs' full-text example indexes a stored one | not stated in the docs; do not assume |
| User-defined types or functions in the expression | allowed | not allowed |

- Write the kind explicitly (`STORED` or `VIRTUAL`); on 18 and later an omitted kind silently gives `VIRTUAL`, which changes
  behaviour for code written against 15 to 17.
- **Use `STORED` for any generated column you index, constrain or replicate.**
- The expression may use only immutable functions and columns of the same row, never another generated column or a
  subquery. A generated column cannot have a default or identity, cannot be written directly (`DEFAULT` is allowed) and cannot
  be part of a partition key.
- `ALTER TABLE ... ALTER COLUMN c SET EXPRESSION AS (expr)` (since 17) rewrites a stored column, scans for a virtual column with
  a constraint; `DROP EXPRESSION` works on stored columns only. `SET EXPRESSION` on a virtual column with a `CHECK` works
  (since 19). Extended statistics on virtual columns (since 19).

## Full-text search

Add a `STORED` generated `tsvector` column and a GIN index. The docs describe the older `tsvector_update_trigger` as
"obsoleted by the use of stored generated columns".

```sql
ALTER TABLE sales.products
	ADD COLUMN search_vector TSVECTOR GENERATED ALWAYS AS (
		setweight(to_tsvector('english', coalesce(name, '')), 'A') ||
		setweight(to_tsvector('english', coalesce(description, '')), 'B')
	) STORED;

CREATE INDEX idx_products_search_vector ON sales.products USING gin (search_vector);

SELECT p.id, p.name, ts_rank(p.search_vector, q.query) AS rank
FROM sales.products p
CROSS JOIN websearch_to_tsquery('english', 'red "running shoes" -kids') AS q(query)
WHERE p.search_vector @@ q.query
ORDER BY rank DESC
LIMIT 20;
```

- **Pass the configuration name.** `to_tsvector('english', col)` can be indexed or generated; the one-argument form depends on
  `default_text_search_config` and cannot. Query with the same configuration the column was built with.
- GIN is the preferred index for `tsvector`; GiST is lossy (`siglen` default 124 bytes, maximum 2024). GIN does not store weights, so
  queries restricted to a weight recheck the row.
- Index build time with GIN depends on `maintenance_work_mem`.
- After upgrading to 18 and to 19, reindex full-text and `pg_trgm` indexes; after 19 also recompute stored `tsvector` values
  (stemmers changed: new Polish and Esperanto, a different Dutch algorithm, with `dutch_porter` for the old one).
- `ts_headline(config, document, query, options)` works on the original text and is slow, and its output is not safe to
  insert into a web page unescaped.

## Query parsers

| Function | Input handling | Use for |
|---|---|---|
| `websearch_to_tsquery` | "will never raise syntax errors"; unquoted words ANDed, `"quoted"` phrase (`<->`), `or` becomes `\|`, `-` negates | raw user search boxes |
| `plainto_tsquery` | words ANDed, punctuation dropped, no operators | simple keyword input |
| `phraseto_tsquery` | words joined by `<->` | exact phrase input |
| `to_tsquery` | requires valid tsquery syntax; "will generate a syntax error" for words not joined by `&`, `\|` or `<->` | trusted, programmatic queries only |

`to_tsquery('english', 'fat rat')` raises an error and so does any user text with stray operators or quotes; never pass raw
user input to it.

## Ranking and weights

- `setweight(tsvector, 'A' | 'B' | 'C' | 'D')` labels every lexeme position; `D` is the default. Default `ts_rank` weights
  are `{D, C, B, A} = {0.1, 0.2, 0.4, 1.0}`.
- `ts_rank` counts frequency; `ts_rank_cd` also uses proximity. Both accept an optional weights array and a
  normalization bitmask: `1` divide by `1 + log(length)`, `2` by length, `4` by mean harmonic distance (`ts_rank_cd` only),
  `8` by unique words, `16` by `1 + log(unique words)`, `32` rank / (rank + 1).
- Ranking reads each matching row's `tsvector`, so cost grows with matches; apply `LIMIT` after a selective `@@`.

## Arrays with GIN

- Array searches that can use GIN: `col @> ARRAY['a']`, `col && ARRAY['a', 'b']`, `col <@`, `col =`. `'a' = ANY (col)` cannot.
- Prefer a child table when elements need constraints, foreign keys or per-element attributes
  ([data-types.md](data-types.md#arrays)).

## Sources

- https://www.postgresql.org/docs/current/functions-json.html
- https://www.postgresql.org/docs/current/datatype-json.html
- https://www.postgresql.org/docs/current/datatype-textsearch.html
- https://www.postgresql.org/docs/current/textsearch-controls.html
- https://www.postgresql.org/docs/current/textsearch-tables.html
- https://www.postgresql.org/docs/current/textsearch-indexes.html
- https://www.postgresql.org/docs/current/ddl-generated-columns.html
- https://www.postgresql.org/docs/current/sql-altertable.html
- https://www.postgresql.org/docs/current/arrays.html
- https://www.postgresql.org/docs/current/gin.html
- https://www.postgresql.org/docs/release/16.0/
- https://www.postgresql.org/docs/release/17.0/
- https://www.postgresql.org/docs/release/18.0/
- https://www.postgresql.org/docs/release/19.0/

Verified against PostgreSQL 19.0 on 2026-12-06.
