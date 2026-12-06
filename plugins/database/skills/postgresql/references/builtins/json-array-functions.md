# JSON, SQL/JSON and array functions

Lookup catalog of the jsonb operators, jsonb and SQL/JSON functions, jsonpath and the array functions and operators,
with NULL behaviour and version gates; open it when writing queries over jsonb or arrays. Storage and indexing choices
are in [json-and-search.md](../schema/json-and-search.md).

Applies to: PostgreSQL 15 to 19 (current to 19.0)

## Contents

- [jsonb operators](#jsonb-operators)
- [Build and aggregate](#build-and-aggregate)
- [Modify and strip](#modify-and-strip)
- [Expand and convert](#expand-and-convert)
- [jsonpath functions](#jsonpath-functions)
- [Subscripting](#subscripting)
- [SQL/JSON constructors and predicates](#sqljson-constructors-and-predicates)
- [SQL/JSON query functions and JSON_TABLE](#sqljson-query-functions-and-json_table)
- [Array constructors and operators](#array-constructors-and-operators)
- [Array functions](#array-functions)
- [ANY, ALL and unnest](#any-all-and-unnest)
- [Sources](#sources)

## jsonb operators

| Operator | Right operand | Returns | Gotcha |
|---|---|---|---|
| `->` | `integer` or `text` | `jsonb` | Array index is 0-based, negative counts from the end; NULL (not an error) when the shape does not match |
| `->>` | `integer` or `text` | `text` | A JSON `null` becomes SQL NULL |
| `#>` / `#>>` | `text[]` path | `jsonb` / `text` | `data #>> '{a,b}'` |
| `@>` / `<@` | `jsonb` | boolean | Containment; arrays match as sets, so `[1,2,[1,3]] @> [1,3]` is false but `@> [[1,3]]` is true; uses GIN |
| `?` | `text` | boolean | Top-level key or string array element only; `{"a":{"b":1}} ? 'b'` is false |
| `?\|` / `?&` | `text[]` | boolean | Any / all of the keys exist |
| `\|\|` | `jsonb` | `jsonb` | Objects merge shallowly, right side wins; arrays concatenate; not recursive |
| `-` | `text`, `text[]`, `integer` | `jsonb` | Delete a key, keys or array element; `- integer` errors on a non-array |
| `#-` | `text[]` | `jsonb` | Delete at path |
| `@?` | `jsonpath` | boolean | True if the path returns any item; suppresses structural errors |
| `@@` | `jsonpath` | boolean | Predicate check; NULL if the result is not a single boolean |

- `json` keeps text, key order and duplicates; `jsonb` is parsed, drops whitespace and order, keeps the last duplicate
  key, prints numbers via `numeric` and rejects `\u0000`. Only `->`, `->>`, `#>` and `#>>` exist for `json`; the
  containment, existence, `||`, `-`, `#-`, jsonpath operators and `=`/`<` are `jsonb` only. Use `jsonb`.
- GIN default opclass serves `@>`, `?`, `?|`, `?&`, `@?`, `@@`; `jsonb_path_ops` serves only `@>`, `@?`, `@@` and is
  smaller. An expression index on `(data -> 'tags')` does not serve `data @> '{...}'`, and `data -> 'tags' ? 'x'` cannot
  use a GIN index on `data`; index the expression you query. See [indexes.md](../schema/indexes.md).
- To append an array as one element: `arr || jsonb_build_array(other_arr)`.
- `jsonb` comparison order is Object > Array > Boolean > Number > String > null.
- Casting a `jsonb` null to a scalar type returns SQL NULL (since 18); before 18 it raised an error.

```sql
SELECT o.id FROM sales.orders o WHERE o.meta @> '{"channel": "web"}';
SELECT o.meta ->> 'channel', (o.meta #>> '{ship,city}') FROM sales.orders o;
UPDATE sales.orders o SET meta = o.meta - 'draft' WHERE o.id = $1;
```

## Build and aggregate

| Name | Signature | Gotcha |
|---|---|---|
| `to_jsonb` / `to_json` | `to_jsonb(anyelement)` | Arrays and composites recurse; a registered cast to json wins; otherwise the text form |
| `row_to_json` / `array_to_json` | `row_to_json(record [, pretty boolean])` | The boolean adds line feeds only |
| `jsonb_build_object` | `jsonb_build_object(VARIADIC "any")` | Alternating key and value; odd argument count errors; keys coerced to text; NULL key errors |
| `jsonb_build_array` | `jsonb_build_array(VARIADIC "any")` | |
| `jsonb_object` | `jsonb_object(text[])`, `jsonb_object(keys text[], values text[])` | All values become JSON strings |
| `jsonb_agg` | `jsonb_agg(anyelement ORDER BY ...)` | NULL rows become `null`; zero rows gives SQL NULL, so wrap in `COALESCE(..., '[]'::jsonb)`; add `ORDER BY` for a stable order |
| `jsonb_agg_strict` | | Skips NULL inputs |
| `jsonb_object_agg` | `jsonb_object_agg(key, value)` | Key cannot be NULL; duplicate keys keep only the last in `jsonb` |
| `jsonb_object_agg_strict` | | Skips NULL values |
| `jsonb_object_agg_unique` | | Duplicate key raises an error |
| `jsonb_object_agg_unique_strict` | | Skips NULL values; a duplicate key (even with a NULL value) raises an error |

Every function has a `json_` twin (`json_build_object`, `json_agg`, ...) returning `json`. The `_strict` and `_unique`
aggregates are listed in the current docs; the release notes of 16 to 19 do not state their version.

```sql
SELECT jsonb_build_object(
		'id', o.id,
		'lines', COALESCE((SELECT jsonb_agg(jsonb_build_object('sku', l.sku, 'qty', l.qty) ORDER BY l.line_no)
							FROM sales.order_lines l WHERE l.order_id = o.id), '[]'::jsonb))
FROM sales.orders o;
```

## Modify and strip

| Name | Signature | Gotcha |
|---|---|---|
| `jsonb_set` | `jsonb_set(target, path text[], new_value jsonb [, create_if_missing boolean DEFAULT true])` | Strict: a NULL `new_value` returns NULL for the whole document; every path step before the last must exist or the input comes back unchanged; `new_value` must be `jsonb`, so a string needs `to_jsonb('x'::text)` or `'"x"'` |
| `jsonb_set_lax` | `jsonb_set_lax(target, path, new_value [, create_if_missing [, null_value_treatment text]])` | Since 13. `null_value_treatment` is `'raise_exception'`, `'use_json_null'` (default), `'delete_key'` or `'return_target'`; only applies when `new_value` is NULL |
| `jsonb_insert` | `jsonb_insert(target, path, new_value [, insert_after boolean DEFAULT false])` | Inserts before (or after) an array element; for an object it inserts only when the key is absent |
| `jsonb_strip_nulls` | `jsonb_strip_nulls(target [, strip_in_arrays boolean DEFAULT false])` | Recursive over object fields; `strip_in_arrays` (since 18) also removes `null` array elements; a bare top-level `null` is never stripped. `json_strip_nulls` takes the same parameter |
| `jsonb_pretty` | `jsonb_pretty(jsonb)` | `text` |
| `jsonb_typeof` | `jsonb_typeof(jsonb)` | `object`, `array`, `string`, `number`, `boolean`, `null`; the string `'null'` is not SQL NULL |

```sql
UPDATE sales.orders o
SET meta = jsonb_set(o.meta, '{ship,city}', to_jsonb(p_city), true)
WHERE o.id = p_id;
```

For a path that may not exist yet, `jsonb_set` does not create intermediate objects; set the parent first or use
subscripting (below).

## Expand and convert

| Name | Returns | Gotcha |
|---|---|---|
| `jsonb_each(jsonb)` / `jsonb_each_text(jsonb)` | `setof (key text, value jsonb or text)` | Top-level object only |
| `jsonb_object_keys(jsonb)` | `setof text` | Top level only |
| `jsonb_array_elements(jsonb)` / `jsonb_array_elements_text(jsonb)` | `setof jsonb` / `setof text` | Top-level array only; add `WITH ORDINALITY` for the position |
| `jsonb_array_length(jsonb)` | integer | `[]` is 0 |
| `jsonb_extract_path(jsonb, VARIADIC text[])` / `_text` | `jsonb` / `text` | Same as `#>` and `#>>` |
| `jsonb_populate_record(base anyelement, jsonb)` | row | Pass `NULL::sales.orders`; unmatched keys are ignored; JSON `null` becomes SQL NULL |
| `jsonb_populate_recordset(base anyelement, jsonb)` | `setof` row | Top-level array of objects |
| `jsonb_to_record(jsonb)` / `jsonb_to_recordset(jsonb)` | `record` | Needs a column definition list; unmatched columns are NULL |

```sql
SELECT l.sku, l.qty
FROM sales.orders o
CROSS JOIN LATERAL jsonb_to_recordset(o.meta -> 'lines') AS l (sku TEXT, qty INTEGER);
```

## jsonpath functions

| Name | Returns | Gotcha |
|---|---|---|
| `jsonb_path_exists(target, path [, vars jsonb [, silent boolean]])` | boolean | `vars` must be a JSON object |
| `jsonb_path_match(...)` | boolean | The path must produce one boolean, else error or NULL |
| `jsonb_path_query(...)` | `setof jsonb` | |
| `jsonb_path_query_array(...)` | `jsonb` | |
| `jsonb_path_query_first(...)` | `jsonb` | NULL when there is no item |

Each has a `_tz` twin (`jsonb_path_exists_tz`, ...). The plain functions are immutable and raise errors on comparisons
that need the session time zone; the `_tz` functions are stable, so they cannot be used in indexes.

- Path starts with `$`; `@` is the current item in `? (...)`; `$name` reads `vars`. Arrays are 0-based; `last` is the
  last index. Default mode is `lax` (structural errors give no match, arrays auto-unwrap); `strict` raises. Use `.**`
  only in strict mode (lax visits some items twice).
- `like_regex` needs doubled backslashes. Comparison with `null` works normally, unlike in SQL.
- Methods: `.type() .size() .abs() .floor() .ceiling() .keyvalue() .double() .datetime()`; type conversions
  `.bigint() .boolean() .date() .decimal([p[, s]]) .integer() .number() .string() .time() .time_tz() .timestamp()
  .timestamp_tz()` (since 17); string methods `.ltrim() .rtrim() .btrim() .lower() .upper() .initcap() .replace()
  .split_part()` (since 19, immutable).
- Filters: `jsonb_path_exists(data, '$.lines[*] ? (@.qty > $min)', jsonb_build_object('min', 5))` or `data @? '$.lines[*]
  ? (@.qty > 5)'`; `@?` and `@@` can use the GIN indexes above, the functions cannot.

## Subscripting

Since 14, `jsonb` supports subscripts for reading and assignment.

```sql
SELECT (o.meta)['ship']['city'] FROM sales.orders o;             -- jsonb, NULL if missing
UPDATE sales.orders o SET meta['ship']['city'] = '"London"' WHERE o.id = $1;   -- RHS must be jsonb
```

- Subscripts are 0-based for arrays, negative from the end, and slices are not supported; the result is always `jsonb`.
- Assigning into a NULL value builds the object or array implied by the subscripts; assigning past an array's end pads
  with `null`; if an intermediate value is a scalar, the statement errors.
- Wrap a column in parentheses before subscripting: `(o.meta)['a']`.

## SQL/JSON constructors and predicates

Standard syntax. Without `RETURNING` the result is `json`; add `RETURNING jsonb`.

| Construct | Syntax | Since | Gotcha |
|---|---|---|---|
| `json_object` | `json_object([k {VALUE \| ':'} v, ...] [{NULL \| ABSENT} ON NULL] [{WITH \| WITHOUT} UNIQUE [KEYS]] [RETURNING type])` | 16 | Default keeps the key with `null`; `ABSENT ON NULL` drops pairs; key cannot be NULL |
| `json_array` | `json_array([v [FORMAT JSON], ...] [{NULL \| ABSENT} ON NULL] [RETURNING type])` and `json_array(query)` | 16 | Default for the value list is `ABSENT ON NULL`; the query form always ignores NULLs; the query form returns `[]` on zero rows (since 19; it returned NULL before) |
| `json_objectagg` | `json_objectagg(k VALUE v [{NULL \| ABSENT} ON NULL] [{WITH \| WITHOUT} UNIQUE] [RETURNING type])` | 16 | |
| `json_arrayagg` | `json_arrayagg(v [ORDER BY ...] [{NULL \| ABSENT} ON NULL] [RETURNING type])` | 16 | Zero rows gives NULL, like other aggregates |
| `IS JSON` | `expr IS [NOT] JSON [VALUE \| SCALAR \| ARRAY \| OBJECT] [{WITH \| WITHOUT} UNIQUE [KEYS]]` | 16 | Works on `text`, `json`, `jsonb`, `bytea`; domains over them (since 19); `'abc' IS JSON` is false |
| `json` | `json(expr [FORMAT JSON] [{WITH \| WITHOUT} UNIQUE [KEYS]])` | 17 | Parses text or UTF8 bytea; NULL stays NULL |
| `json_scalar` | `json_scalar(expr)` | 17 | Numbers and booleans become JSON numbers and booleans; anything else becomes a string |
| `json_serialize` | `json_serialize(expr [FORMAT JSON] [RETURNING type])` | 17 | Returns `text` by default, or `bytea` |

The default `ON NULL` for `json_array` is `ABSENT ON NULL` per the SQL standard; the docs page does not spell it out,
so write the clause explicitly.

```sql
SELECT json_object('id' VALUE o.id, 'note' VALUE o.note ABSENT ON NULL RETURNING jsonb) FROM sales.orders o;
SELECT json_arrayagg(l.sku ORDER BY l.line_no RETURNING jsonb) FROM sales.order_lines l;
CHECK (payload IS JSON OBJECT WITH UNIQUE KEYS)
```

## SQL/JSON query functions and JSON_TABLE

The context item is `jsonb` or text castable to `jsonb`; parse errors are thrown regardless of `ON ERROR`. All since
17. `PASSING value AS name` supplies jsonpath variables.

| Function | Default result | Clauses | Gotcha |
|---|---|---|---|
| `json_exists(ctx, path [PASSING ...] [{ERROR \| TRUE \| FALSE \| UNKNOWN} ON ERROR])` | boolean | | Default `FALSE ON ERROR`; `UNKNOWN` is NULL |
| `json_value(ctx, path [PASSING ...] [RETURNING type] [ON EMPTY] [ON ERROR])` | `text` | `ERROR`, `NULL`, `DEFAULT expr` | One scalar only; string results are unquoted; multiple items error; JSON `null` becomes SQL NULL |
| `json_query(ctx, path [PASSING ...] [RETURNING type] [wrapper] [quotes] [ON EMPTY] [ON ERROR])` | `jsonb` | `{WITHOUT \| WITH [CONDITIONAL \| UNCONDITIONAL]} [ARRAY] WRAPPER`, `{KEEP \| OMIT} QUOTES` | Default `WITHOUT WRAPPER` (multiple items error) and `KEEP QUOTES`; `OMIT QUOTES` cannot combine with `WITH WRAPPER`; `EMPTY ARRAY` and `EMPTY OBJECT` are valid `ON EMPTY`/`ON ERROR` values |

```sql
SELECT json_value(o.meta, '$.ship.city' RETURNING TEXT DEFAULT 'n/a' ON EMPTY) FROM sales.orders o;
SELECT json_query(o.meta, 'lax $.lines[*].sku' WITH CONDITIONAL WRAPPER) FROM sales.orders o;
```

`json_table` converts JSON to a relation, usable in `FROM` of `SELECT`, `UPDATE`, `DELETE` and as a `MERGE` source:

```sql
SELECT t.*
FROM sales.orders o
CROSS JOIN LATERAL json_table(
	o.meta, '$.lines[*]'
	COLUMNS (
		line_no FOR ORDINALITY,
		sku TEXT PATH '$.sku',
		qty INTEGER PATH '$.qty' DEFAULT 1 ON EMPTY,
		has_note BOOLEAN EXISTS PATH '$.note',
		NESTED PATH '$.tags[*]' COLUMNS (tag TEXT PATH '$')
	)
	ERROR ON ERROR
) AS t;
```

- A column without `PATH` reads `$.<column name>`. Column-level `ON EMPTY` and `ON ERROR` default to `NULL`; the
  table-level `{ERROR | EMPTY [ARRAY]} ON ERROR` does not cover errors inside columns.
- Sibling `NESTED PATH` clauses are combined with UNION; each has its own `FOR ORDINALITY` counter. There is no `PLAN`
  clause.
- `json_table` is a convenience, not an index-friendly construct; use `@>` or `@?` for filtering.

## Array constructors and operators

| Item | Syntax | Gotcha |
|---|---|---|
| Literal | `ARRAY[1, 2, 3]`, `'{1,2,3}'::INTEGER[]` | Unquoted `NULL` in a literal is a NULL element; quote `"NULL"` for the text |
| Subquery | `ARRAY(SELECT x FROM ...)` | Returns `{}` for no rows, unlike `array_agg` |
| Index | `arr[1]` | 1-based; out of range returns NULL, no error |
| Slice | `arr[2:3]`, `arr[:2]`, `arr[2:]` | Out of range gives an empty array; if any dimension uses a colon, all are slices, so `arr[2]` there means `arr[1:2]` |
| `@>` `<@` | `a @> b` | Duplicates are ignored (`ARRAY[1]` and `ARRAY[1,1]` contain each other); uses GIN |
| `&&` | `a && b` | Overlap; uses GIN |
| `\|\|` | `a \|\| b`, `a \|\| elem`, `elem \|\| a` | Concatenate, append, prepend; `ARRAY[1,2] \|\| NULL` is `{1,2}` but `array_append(ARRAY[1,2], NULL)` is `{1,2,NULL}`; an untyped string literal operand errors |
| `=` `<` | element-wise | B-tree order |

- Declared sizes (`INTEGER[3]`) and dimension counts are not enforced.
- `x = ANY(arr)` cannot use a GIN index; `arr @> ARRAY[x]` can. Arrays are not sets: if you search elements often,
  a child table is usually the better design.
- Bind a list parameter as one array: `WHERE o.id = ANY($1::UUID[])` instead of building `IN (...)` strings.

## Array functions

| Name | Signature | Returns | Since | Gotcha |
|---|---|---|---|---|
| `array_agg` | `array_agg(expr ORDER BY ...)` | array | all | Includes NULLs; zero rows gives NULL, not `{}`: `COALESCE(array_agg(x), '{}')`; array inputs must have equal dimensions |
| `array_append` / `array_prepend` / `array_cat` | `array_append(arr, elem)` | array | all | Typed element avoids the `\|\|` ambiguity |
| `array_remove` | `array_remove(arr, elem)` | array | all | One-dimensional; removes every match, `elem` may be NULL |
| `array_replace` | `array_replace(arr, from, to)` | array | all | |
| `array_position` | `array_position(arr, elem [, start])` | integer | all | 1-based, NULL when absent; uses `IS NOT DISTINCT FROM`, so it can find NULL |
| `array_positions` | `array_positions(arr, elem)` | `integer[]` | all | Empty array when absent |
| `cardinality` | `cardinality(arr)` | integer | all | Total element count; 0 for an empty array |
| `array_length` | `array_length(arr, dim)` | integer | all | NULL (not 0) for an empty array; prefer `cardinality` for emptiness checks |
| `array_dims` `array_ndims` `array_lower` `array_upper` | | text, integer | all | `array_dims` gives `[1:3]` |
| `array_to_string` | `array_to_string(arr, delim [, null_string])` | text | all | NULL elements are skipped unless `null_string` is given |
| `array_fill` | `array_fill(value, dims int[] [, lower_bounds int[]])` | array | all | |
| `trim_array` | `trim_array(arr, n)` | array | 14 | Removes the last `n` elements of the first dimension |
| `array_sample` | `array_sample(arr, n)` | array | 16 | `n` cannot exceed the first dimension's length; random order |
| `array_shuffle` | `array_shuffle(arr)` | array | 16 | |
| `array_sort` | `array_sort(arr [, descending boolean [, nulls_first boolean]])` | array | 18 | `nulls_first` defaults to the value of `descending`; sorts the first dimension |
| `array_reverse` | `array_reverse(arr)` | array | 18 | First dimension |
| `min` / `max` | `max(anyarray)` | array | all | Arrays work on every supported major; composite (row) inputs since 18 |

## ANY, ALL and unnest

| Item | Behaviour |
|---|---|
| `x op ANY (arr)` (`SOME` is a synonym) | True if any comparison is true; false for an empty array; NULL array gives NULL; a NULL element with no true match gives NULL |
| `x op ALL (arr)` | True if all comparisons are true; true for an empty array; a NULL element with no false match gives NULL |
| `NOT IN (subquery)` | A single NULL in the subquery makes the result NULL; use `NOT EXISTS`; the wiki lists this under "Don't use NOT IN" |
| `unnest(arr)` | `setof anyelement` in storage order |
| `unnest(a, b [, ...])` | Multi-array form, only in `FROM`; shorter inputs are padded with NULL |
| `... WITH ORDINALITY` | Adds a `bigint` column from 1: `FROM unnest(arr) WITH ORDINALITY AS u (elem, pos)` |

```sql
SELECT u.sku, u.qty
FROM unnest(p_skus, p_qtys) AS u (sku, qty);

SELECT u.elem, u.pos
FROM unnest(ARRAY['a', 'b', 'c']) WITH ORDINALITY AS u (elem, pos);
```

## Sources

- https://www.postgresql.org/docs/current/functions-json.html
- https://www.postgresql.org/docs/current/datatype-json.html
- https://www.postgresql.org/docs/current/functions-array.html
- https://www.postgresql.org/docs/current/arrays.html
- https://www.postgresql.org/docs/current/functions-comparisons.html
- https://www.postgresql.org/docs/current/functions-aggregate.html
- https://www.postgresql.org/docs/current/queries-table-expressions.html
- https://www.postgresql.org/docs/release/16.0/
- https://www.postgresql.org/docs/release/17.0/
- https://www.postgresql.org/docs/release/18.0/
- https://www.postgresql.org/docs/release/19.0/

Verified against PostgreSQL 19.0 on 2026-12-06.
