# Built-in data types catalog

Lookup catalog of every built-in type family with aliases, storage size, range, key operators and the types to avoid;
open it to confirm an exact type name, size or operator. Which type to choose for a column is in
[data-types.md](../schema/data-types.md).

Applies to: PostgreSQL 15 to 19 (current to 19.0)

## Contents

- [Numeric](#numeric)
- [Character and binary](#character-and-binary)
- [Boolean and UUID](#boolean-and-uuid)
- [Date and time](#date-and-time)
- [JSON, arrays and composite](#json-arrays-and-composite)
- [Ranges and multiranges](#ranges-and-multiranges)
- [Network, bit, XML, text search](#network-bit-xml-text-search)
- [Geometric](#geometric)
- [Object identifier and system types](#object-identifier-and-system-types)
- [Pseudo-types](#pseudo-types)
- [Types to avoid](#types-to-avoid)
- [Sources](#sources)

## Numeric

| Type | Aliases | Storage | Range or precision | Gotcha |
|---|---|---|---|---|
| `smallint` | `int2` | 2 bytes | -32768 to 32767 | Overflow raises an error, no wraparound |
| `integer` | `int`, `int4` | 4 bytes | -2147483648 to 2147483647 | Default integer type |
| `bigint` | `int8` | 8 bytes | -9223372036854775808 to 9223372036854775807 | Use for keys that can pass 2 billion rows |
| `numeric(p, s)` | `decimal(p, s)` | variable (2 bytes per 4 digits plus 3 to 8) | up to 131072 digits before and 16383 after the point; declared precision up to 1000 | Exact; slower than floats; unconstrained `numeric` accepts any precision; negative scale (`numeric(2, -3)`) is valid since 15; NaN and Infinity must be quoted and Infinity needs an unconstrained column |
| `real` | `float4`, `float(1..24)` | 4 bytes | about 6 decimal digits | Inexact; equality comparison is unreliable |
| `double precision` | `float8`, `float`, `float(25..53)` | 8 bytes | about 15 decimal digits | Same; never for money |
| `smallserial` `serial` `bigserial` | `serial2`, `serial4`, `serial8` | 2, 4, 8 bytes | 1 to the integer maximum | Not types: shorthand for integer plus sequence plus default; use identity columns |

- Identity: `id BIGINT GENERATED ALWAYS AS IDENTITY` (SQL standard, owned sequence, permissions follow the table).
  `ALWAYS` rejects explicit values unless `OVERRIDING SYSTEM VALUE`; `BY DEFAULT` accepts them (use it for imports).
  Sequences leave gaps after rollbacks and crashes; never rely on contiguity.
- Rounding: `numeric` rounds ties away from zero; `real` and `double precision` round ties to even.
- Division of two integers truncates (`5 / 2` is 2); cast one side to `numeric` for fractions.
- Operators: `+ - * / % ^`, `div(y, x)`, `abs()`, `round(numeric, int)`, `trunc()`, `gcd()`, `lcm()`; `NaN` sorts as equal
  to itself and above every other value. Underscores and `0x`, `0o`, `0b` integer literals work since 16.
- Casts between integer types and `bytea` exist since 18 (two's complement).

## Character and binary

| Type | Aliases | Storage | Notes |
|---|---|---|---|
| `text` | | 1 byte plus data (up to 126 bytes), else 4 bytes overhead; about 1 GB max | Default string type; TOASTed when large |
| `character varying(n)` | `varchar(n)` | same | Length cap up to 10485760; avoid, see below |
| `character(n)` | `char(n)`, `bpchar(n)` | same, padded to `n` | Avoid; trailing spaces are insignificant in comparisons |
| `"char"` | | 1 byte | Internal single-byte type, not `char(1)` |
| `name` | | 64 bytes | Identifier type used by the catalogs |
| `bytea` | | 1 or 4 bytes plus data | `bytea_output` is `hex` by default; the `escape` format "should probably be avoided" |

- `text`, `varchar` and `char(n)` have no performance difference except the extra padding storage. Constrain length
  with `CHECK (char_length(col) BETWEEN 1 AND n)`.
- A zero byte (`\0`) cannot be stored in text types.
- `bytea` operators: `||`, `=`, `<`; functions are in [string-functions.md](string-functions.md#hashing-encode-and-decode).
- Trailing spaces are significant in `varchar` and `text`, ignored by `char(n)` comparison and dropped when a `char(n)`
  is cast to text.

## Boolean and UUID

| Type | Storage | Notes |
|---|---|---|
| `boolean` (`bool`) | 1 byte | Input `true/false/t/f/yes/no/on/off/1/0`; three-valued with NULL; `IS TRUE`, `IS NOT FALSE`, `IS UNKNOWN` |
| `uuid` | 16 bytes | RFC 9562; output is lowercase with hyphens; input also accepts braces, upper case and missing hyphens |

- Generate with `uuidv7()` (since 18, timestamp-ordered, index friendly), `uuidv4()` (since 18 alias of
  `gen_random_uuid()`), `gen_random_uuid()` (v4, core since 13); `uuid-ossp` is only for other versions or legacy use.
- `uuid_extract_timestamp()` and `uuid_extract_version()` exist since 17.
- Casts between `bytea` and `uuid` are allowed (since 19).
- `uuid` has comparison operators and a btree opclass only; there is no arithmetic.

## Date and time

| Type | Storage | Range | Resolution | Notes |
|---|---|---|---|---|
| `timestamp [(p)]` | 8 bytes | 4713 BC to 294276 AD | 1 microsecond | Wall clock without zone; avoid |
| `timestamptz [(p)]` | 8 bytes | 4713 BC to 294276 AD | 1 microsecond | `timestamp with time zone`; stored UTC; the default for instants |
| `date` | 4 bytes | 4713 BC to 5874897 AD | 1 day | |
| `time [(p)]` | 8 bytes | 00:00:00 to 24:00:00 | 1 microsecond | |
| `timetz [(p)]` | 12 bytes | 00:00:00+1559 to 24:00:00-1559 | 1 microsecond | `time with time zone`; avoid, the docs themselves discourage it |
| `interval [fields] [(p)]` | 16 bytes | -178000000 to 178000000 years | 1 microsecond | Stored as months, days, microseconds; `infinity` allowed since 17 |

- `p` is 0 to 6 fractional digits. `infinity` and `-infinity` are valid for `date`, `timestamp`, `timestamptz` and
  (since 17) `interval`.
- Operators: `ts - ts` gives `interval` (days and time, never months); `ts +/- interval`; `date - date` gives integer
  days; `date + integer`; `interval * double precision`; `OVERLAPS`. Detail and DST rules in
  [datetime-functions.md](datetime-functions.md).
- `interval` field restrictions: `interval YEAR TO MONTH`, `DAY TO SECOND`, and so on.

## JSON, arrays and composite

| Type | Storage | Notes |
|---|---|---|
| `json` | text copy | Keeps whitespace, key order, duplicates; no equality operator; avoid |
| `jsonb` | binary, decomposed | Parsed once; indexable (GIN); drops duplicate keys (last wins); rejects `\u0000`; the default JSON type |
| `jsonpath` | | Path expression type for `@?`, `@@` and `jsonb_path_*` |
| `type[]` | array header plus elements | Any built-in or user type; 1-based; dimensions and sizes in the declaration are not enforced |
| composite (row) types | | One per table; `CREATE TYPE ... AS (...)`; `ROW(...)`, `(r).field`, `row IS NULL` is true only if every field is NULL |
| `enum` | 4 bytes | `CREATE TYPE ... AS ENUM`; values can be added but not removed; use only for fixed sets |
| `domain` | base type | `CREATE DOMAIN` plus constraints; reuse one `CHECK` across columns |

Operators and functions: [json-array-functions.md](json-array-functions.md). Choosing JSON versus columns and indexing:
[json-and-search.md](../schema/json-and-search.md).

## Ranges and multiranges

| Range | Element | Multirange | Canonical form |
|---|---|---|---|
| `int4range` | `integer` | `int4multirange` | `[)` |
| `int8range` | `bigint` | `int8multirange` | `[)` |
| `numrange` | `numeric` | `nummultirange` | none (continuous) |
| `tsrange` | `timestamp` | `tsmultirange` | none |
| `tstzrange` | `timestamptz` | `tstzmultirange` | none |
| `daterange` | `date` | `datemultirange` | `[)` |

| Operator | Meaning | Operator | Meaning |
|---|---|---|---|
| `@>` `<@` | contains, contained by (ranges or elements) | `&&` | overlap |
| `<<` `>>` | strictly left, strictly right | `-\|-` | adjacent |
| `+` | union (must overlap or touch for ranges) | `*` | intersection |
| `-` | difference (second must not split the first) | `&<` `&>` | does not extend right, left |

- Constructors: `tstzrange(lo, hi [, '[)'])`; the third argument is `()`, `(]`, `[)` or `[]`. A NULL bound is
  unbounded. `'empty'` is the empty range; every range contains it, and `<<`, `>>` and `-|-` are false with it.
- Functions: `lower()`, `upper()` (NULL if empty or unbounded), `isempty()`, `lower_inc()`, `upper_inc()`,
  `lower_inf()`, `upper_inf()`, `range_merge()`, `multirange(range)`, `unnest(multirange)`.
- `range_minus_multi(a, b)` and `multirange_minus_multi(a, b)` return the pieces of a subtraction that leaves gaps
  (since 19).
- GiST and SP-GiST indexes serve the operators above; btree only helps equality. Overlap prevention uses
  `EXCLUDE USING gist (room WITH =, during WITH &&)`; temporal primary and foreign keys with `WITHOUT OVERLAPS` and
  `PERIOD` arrived in 18 (see [constraints-keys.md](../schema/constraints-keys.md)).

## Network, bit, XML, text search

| Type | Storage | Notes |
|---|---|---|
| `inet` | 7 or 19 bytes | Host or network, IPv4 and IPv6; accepts nonzero bits right of the mask; IPv4 sorts before IPv6 |
| `cidr` | 7 or 19 bytes | Network only; rejects nonzero host bits (`192.168.0.1/24` errors) |
| `macaddr` | 6 bytes | MAC address |
| `macaddr8` | 8 bytes | EUI-64; accepts 6-byte input; `macaddr8_set7bit()` converts EUI-48 |
| `bit(n)` | 1 byte per 8 bits plus 5 or 8 | Fixed length, input must match `n` exactly; `bit` alone is `bit(1)` |
| `bit varying(n)` | same | `varbit(n)`; unlimited without `n` |
| `xml` | | Needs `--with-libxml`; no comparison operators, so no btree or `DISTINCT`; `IS DOCUMENT`, `xmlparse`, `xpath()` |
| `tsvector` | | Sorted distinct lexemes with positions 1 to 16383 (larger are clamped) and weights A to D |
| `tsquery` | | Operators `&`, `\|`, `!`, `<->` (same as `<1>`), `<N>`, prefix `:*`; precedence `!`, `<->`, `&`, `\|` |

- Network operators: `<<` (contained in), `<<=`, `>>`, `>>=`, `&&`, `~`, `&`, `|`, `+` and `-` with integers;
  functions `host()`, `masklen()`, `netmask()`, `network()`, `set_masklen()`, `abbrev()`. Use `inet`/`cidr` instead of
  `text` for addresses; since 19 their default opclass is the GiST one.
- Full text search: `to_tsvector('english', t) @@ websearch_to_tsquery('english', q)`; details in
  [json-and-search.md](../schema/json-and-search.md). Stemmer output changed in 19; recompute stored `tsvector`
  values after `pg_upgrade` (see the collation notes in [string-functions.md](string-functions.md#collation-notes)).

## Geometric

| Type | Storage | Representation |
|---|---|---|
| `point` | 16 bytes | `(x,y)` |
| `line` | 24 bytes | `{A,B,C}` |
| `lseg` | 32 bytes | `[(x1,y1),(x2,y2)]` |
| `box` | 32 bytes | `(x1,y1),(x2,y2)`; corners are reordered to upper-right and lower-left |
| `path` | 16 + 16n bytes | closed `((x1,y1),...)`, open `[(x1,y1),...]` |
| `polygon` | 40 + 16n bytes | `((x1,y1),...)` |
| `circle` | 24 bytes | `<(x,y),r>` |

Coordinates are `double precision`, so equality is inexact. Operators include `<->` (distance), `@>`, `<@`, `&&`,
`<<`, `>>`, `+` (translate), `*` (scale); GiST indexes serve them. For real geography use PostGIS
([postgis.md](../libs/postgis/postgis.md)).

## Object identifier and system types

| Type | Size | References | Notes |
|---|---|---|---|
| `oid` | 4 bytes unsigned | any catalog | Not unique database-wide in large databases; wraps |
| `oid8` | 8 bytes unsigned | | 64-bit variant of `oid` (since 19) |
| `regclass` | | `pg_class` | Table, index, sequence, view by name: `'sales.orders'::regclass` |
| `regcollation` | | `pg_collation` | Collation |
| `regconfig` | | `pg_ts_config` | Text search configuration, `'english'::regconfig` |
| `regdatabase` | | `pg_database` | Database name to OID (since 19) |
| `regdictionary` | | `pg_ts_dict` | Text search dictionary |
| `regnamespace` | | `pg_namespace` | Schema |
| `regoper` / `regoperator` | | `pg_operator` | Operator, with argument types for `regoperator` |
| `regproc` / `regprocedure` | | `pg_proc` | Function, with argument types for `regprocedure`: `'sum(int4)'` |
| `regrole` | | `pg_authid` | Role |
| `regtype` | | `pg_type` | Type: `'integer'::regtype` |
| `xid` / `cid` | 4 bytes | | Transaction and command ids (32-bit) |
| `xid8` | 8 bytes | | 64-bit transaction id, strictly increasing, never reused; use `pg_current_xact_id()` |
| `tid` | 6 bytes | | Row location `(block, offset)`; `tid_block()` and `tid_offset()` extract parts (since 19) |
| `pg_lsn` | 8 bytes | | WAL position, printed `16/B374D848`; `lsn - lsn` gives bytes (numeric), `lsn +/- numeric` shifts |

- Casting text to a `reg*` type resolves through `search_path` and raises an error if the object is missing. For
  run-time lookups use the `to_regclass()` family (`to_regtype()`, `to_regproc()`, `to_regnamespace()`, `to_regrole()`,
  ...), which return NULL when missing. Unquoted names fold to lowercase, so `'USERS'::regclass` misses `users`; pass
  `'"Users"'` only when the table was created quoted.
- A `reg*` value prints schema-qualified only if the object is not visible on the current `search_path`; pin it with
  `SET search_path` inside definer routines.

## Pseudo-types

| Name | Meaning |
|---|---|
| `any` | Accepts any input type |
| `anyelement` | Any type; all `anyelement` arguments and result share one type |
| `anyarray` | Any array type; its element type matches `anyelement` |
| `anynonarray` | Any non-array type |
| `anyenum` | Any enum type |
| `anyrange` / `anymultirange` | Any range or multirange type |
| `anycompatible` | Any type, with automatic promotion of multiple arguments to a common type |
| `anycompatiblearray` / `anycompatiblenonarray` | The array and non-array forms, same promotion |
| `anycompatiblerange` / `anycompatiblemultirange` | The range and multirange forms, same promotion |
| `record` | A row of unspecified type (function argument or result; needs a column definition list in `FROM`) |
| `trigger` | Result type of a trigger function |
| `event_trigger` | Result type of an event trigger function |
| `void` | Function returns no value |
| `cstring` | Null-terminated C string (C-language functions) |
| `internal` | Server-internal type; C-language functions only |
| `language_handler` `fdw_handler` `table_am_handler` `index_am_handler` `tsm_handler` | Handler result types for languages, foreign-data wrappers and access methods |
| `pg_ddl_command` | DDL command representation for event triggers |
| `unknown` | Unresolved type such as an undecorated literal |

Procedural languages may use pseudo-types only as their implementation allows: most forbid them as argument types and
allow only `void` and `record` as result types, plus `trigger` and `event_trigger` for trigger functions. Use
`anycompatible` rather than `anyelement` when callers may pass mixed `integer` and `numeric` arguments. Define
reusable constraints as domains and constrain the base type, not as a pseudo-type.

## Types to avoid

Wiki list: https://wiki.postgresql.org/wiki/Don%27t_Do_This (section titles "Don't use ...", including `CURRENT_TIME`, which returns `timetz`).

| Type | Use instead | Why |
|---|---|---|
| `varchar(n)` | `text` plus `CHECK (char_length(col) BETWEEN 1 AND n)` | No speed or space benefit over `text`; lowering `n` later needs an exclusive-lock table check, while a named check is easy to replace: [wiki](https://wiki.postgresql.org/wiki/Don%27t_Do_This#Don.27t_use_varchar.28n.29_by_default) |
| `char(n)` | `text` | Blank-padded, comparison and cast semantics surprise, wastes space ([wiki](https://wiki.postgresql.org/wiki/Don%27t_Do_This#Don.27t_use_char.28n.29)) |
| `timestamp` (without time zone) | `timestamptz` | Wall clock with no zone cannot identify an instant and shifts on DST ([wiki](https://wiki.postgresql.org/wiki/Don%27t_Do_This#Don.27t_use_timestamp_.28without_time_zone.29)) |
| `timestamp(0)` / `timestamptz(0)` | `timestamptz` and `date_trunc` / `to_char` for display | Precision 0 rounds, so `23:59:59.9` becomes the next day (precision 0 and 2 are listed as a wiki pitfall; see the page) |
| `timetz` | `timestamptz`, or `time` plus a zone column | A zone without a date cannot apply DST; the docs say they do not recommend it ([wiki](https://wiki.postgresql.org/wiki/Don%27t_Do_This#Don.27t_use_timetz)) |
| `money` | `numeric(p, s)` plus a currency code column | Locale-dependent (`lc_monetary`) input, output and restore; fixed fractional digits ([wiki](https://wiki.postgresql.org/wiki/Don%27t_Do_This#Don.27t_use_money)) |
| `real` / `double precision` for amounts | `numeric` | Inexact storage and comparison |
| `serial` / `bigserial` | `GENERATED ... AS IDENTITY` | Ownership and permissions of the sequence are separate; not standard ([wiki](https://wiki.postgresql.org/wiki/Don%27t_Do_This#Don.27t_use_serial)) |
| `json` | `jsonb` | No operators for containment, indexing or equality |
| `xml` columns for new data | `jsonb` or relational columns | No comparison operators, requires libxml |

- Also from the wiki: do not use `BETWEEN` with timestamps (use a half-open range), do not use `NOT IN (subquery)`
  (use `NOT EXISTS`), do not use uppercase table or column names, and do not use `SQL_ASCII` encoding.
- Temporal comparisons on `timestamptz` with `BETWEEN` include the upper bound; `ts >= a AND ts < b` does not.

## Sources

- https://www.postgresql.org/docs/current/datatype.html
- https://www.postgresql.org/docs/current/datatype-numeric.html
- https://www.postgresql.org/docs/current/datatype-character.html
- https://www.postgresql.org/docs/current/datatype-binary.html
- https://www.postgresql.org/docs/current/datatype-datetime.html
- https://www.postgresql.org/docs/current/datatype-money.html
- https://www.postgresql.org/docs/current/datatype-uuid.html
- https://www.postgresql.org/docs/current/datatype-net-types.html
- https://www.postgresql.org/docs/current/datatype-bit.html
- https://www.postgresql.org/docs/current/datatype-xml.html
- https://www.postgresql.org/docs/current/datatype-textsearch.html
- https://www.postgresql.org/docs/current/datatype-geometric.html
- https://www.postgresql.org/docs/current/datatype-oid.html
- https://www.postgresql.org/docs/current/datatype-pg-lsn.html
- https://www.postgresql.org/docs/current/datatype-pseudo.html
- https://www.postgresql.org/docs/current/rangetypes.html
- https://www.postgresql.org/docs/current/functions-range.html
- https://www.postgresql.org/docs/release/18.0/
- https://www.postgresql.org/docs/release/19.0/
- https://wiki.postgresql.org/wiki/Don%27t_Do_This

Verified against PostgreSQL 19.0 on 2026-12-06.
