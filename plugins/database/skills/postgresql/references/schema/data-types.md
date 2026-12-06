# Data types

Which PostgreSQL type a column should use (text, time, numbers, keys, JSON, arrays, ranges, domains, enums, case-insensitive
text, binary, network); open it when writing or reviewing `CREATE TABLE` or choosing a type for a new column.

Applies to: PostgreSQL 15 to 19 (current to 19.0)

## Contents

- [Quick chooser](#quick-chooser)
- [Text](#text)
- [Time](#time)
- [Numbers and money](#numbers-and-money)
- [Surrogate keys](#surrogate-keys)
- [JSON](#json)
- [Arrays](#arrays)
- [Ranges and multiranges](#ranges-and-multiranges)
- [Domains](#domains)
- [Composite types](#composite-types)
- [Value sets](#value-sets)
- [Case-insensitive text](#case-insensitive-text)
- [Binary and network types](#binary-and-network-types)
- [Sources](#sources)

## Quick chooser

| Data | Use | Not |
|---|---|---|
| Free text, names, codes | `TEXT` + named `CHECK` on `char_length()` | `VARCHAR(n)`, `CHAR(n)` |
| Instant in time | `TIMESTAMPTZ` | `TIMESTAMP` (without time zone) |
| Calendar date, no time | `DATE` | `TIMESTAMPTZ` at midnight |
| Exact amounts | `NUMERIC(p, s)` (store the currency in its own column) | `MONEY`, `REAL`, `DOUBLE PRECISION` |
| Counters, surrogate ids | `BIGINT GENERATED ALWAYS AS IDENTITY` | `SERIAL`, `BIGSERIAL` |
| Distributed or public ids | `UUID DEFAULT uuidv7()` (18+) | random v4 as clustered key on big tables |
| Document with varying shape | `JSONB` | `JSON` |
| Validity period | `TSTZRANGE` + exclusion or temporal constraint | two columns and application checks |
| Small closed value set | `TEXT` + `CHECK (col IN (...))` | enum |
| Value set with attributes | lookup table + foreign key | enum, `CHECK` |
| IP address or network | `INET` / `CIDR` | `TEXT` |
| Raw bytes | `BYTEA` | `TEXT` with base64 |

## Text

`TEXT` and `VARCHAR(n)` perform the same; the docs state "There is no performance difference among these three types,
apart from increased storage space when using the blank-padded type, and a few extra CPU cycles to check the length when
storing into a length-constrained column", and that `character(n)` is "usually the slowest of the three". Pad-and-trim
semantics of `CHAR(n)` surprise (trailing spaces are ignored in comparisons). The wiki lists `varchar(n)` under "Don't use
varchar(n) by default" (see Sources).

Use `TEXT` with a named `CHECK` so the rule is explicit, nameable and can be changed with `NOT VALID` then
`VALIDATE CONSTRAINT` (see [constraints-keys.md](constraints-keys.md#not-valid-and-validate)):

```sql
CREATE TABLE sales.customers (
	id BIGINT GENERATED ALWAYS AS IDENTITY,
	name TEXT NOT NULL,
	email TEXT NOT NULL,
	CONSTRAINT pk_customers PRIMARY KEY (id),
	CONSTRAINT chk_customers_name CHECK (char_length(name) BETWEEN 1 AND 200),
	CONSTRAINT chk_customers_email CHECK (char_length(email) BETWEEN 3 AND 320)
);
```

- `VARCHAR(n)` counts characters, not bytes, and an over-length value errors "unless the excess characters are all spaces";
  an explicit cast (`'too long'::VARCHAR(5)`) truncates silently.
- `n` is capped at 10,485,760; any text value tops out near 1 GB; a NUL character cannot be stored in any text type.
- `char_length()` counts characters; `octet_length()` counts bytes. A byte limit needs `octet_length()`.
- Use `VARCHAR(n)` only to match an existing schema, or when a driver or generator needs a declared length.

## Time

| Type | Rule |
|---|---|
| `TIMESTAMPTZ` | stored as UTC; the original zone is "not retained and cannot be retrieved later"; output is converted to the session `TimeZone` |
| `TIMESTAMP` | silently ignores any zone in the input, so `TIMESTAMP '2004-10-19 10:23:54+02'` loses the offset; avoid |
| `DATE` | calendar day with no zone meaning (birthday, invoice date) |
| `TIME WITH TIME ZONE` | the docs "do not recommend" it; store a `TIMESTAMPTZ` or a `TIME` plus a zone name |
| `INTERVAL` | durations; month and day parts are not fixed-length |

- A `TIMESTAMPTZ` literal without an offset is read in the session `TimeZone`. Write explicit offsets
  (`'2026-12-01 00:00:00+00'`) in DDL and scripts so the result does not depend on the session.
- `now()` is the transaction start time. The literals `'now'`, `'today'`, `'tomorrow'` and `'yesterday'` are resolved
  when parsed, which gives "surprising behavior" in views, prepared statements and function definitions. Use `now()` or
  `CURRENT_DATE + 1`.
- Precision is `0` to `6` fractional digits (`TIMESTAMPTZ(3)`); resolution is 1 microsecond; range 4713 BC to 294276 AD.

## Numbers and money

- `NUMERIC(p, s)`: exact. Declared precision is at most 1000; unconstrained `NUMERIC` holds up to 131072 digits before
  and 16383 after the decimal point. Scale may be negative (since 15): `NUMERIC(2, -3)` rounds to thousands.
- `REAL` (6 digits) and `DOUBLE PRECISION` (15 digits) are inexact; equality comparisons "might not always work as
  expected". Never for amounts.
- `NUMERIC` rounds ties away from zero; floats round ties to even on most machines.
- `MONEY`: 8 bytes, fractional digits come from `lc_monetary`, so loading into a database with a different setting can
  misread values; division by an integer truncates. Use `NUMERIC(19, 4)` plus a `currency` code column instead.
- `NUMERIC` accepts `'NaN'` and `'Infinity'` (only in an unconstrained column); decide whether a `CHECK` should reject them.
- `INTEGER` ends at 2147483647; choose `BIGINT` for any key that can grow.

## Surrogate keys

| Option | Use when | Notes |
|---|---|---|
| `BIGINT GENERATED ALWAYS AS IDENTITY` | default for internal keys | implicit sequence, implicitly `NOT NULL`; not automatically unique, so declare the PK |
| `UUID DEFAULT uuidv7()` (since 18) | ids leave the database, or are generated by clients | time-ordered, so index inserts stay local |
| `UUID DEFAULT uuid_generate_v4()` (before 18) | same, on 15 to 17 | needs `CREATE EXTENSION "uuid-ossp"`; `gen_random_uuid()` is the core v4 function |
| `GENERATED BY DEFAULT AS IDENTITY` | importing rows that carry their own id | `ALWAYS` rejects a supplied value unless `OVERRIDING SYSTEM VALUE` is given |

```sql
CREATE TABLE sales.orders (
	id UUID NOT NULL DEFAULT uuidv7(),
	customer_id BIGINT NOT NULL,
	placed_at TIMESTAMPTZ NOT NULL DEFAULT now(),
	CONSTRAINT pk_orders PRIMARY KEY (id)
);
```

- `SERIAL` is shorthand for `integer NOT NULL DEFAULT nextval(...)` with an owned sequence; it does not add a key
  constraint, and the sequence can leave gaps. Use identity columns instead.
- An identity column on a partitioned table also fills rows inserted directly into a partition (since 17); before 17 insert
  through the parent.
- `uuidv7([shift INTERVAL])` (since 18) generates a version 7 UUID from the Unix time in milliseconds plus sub-millisecond
  data and random bits; `shift` moves the embedded timestamp (infinite intervals and results past year 10889 error).
  `uuidv4()` (since 18) is an alias for `gen_random_uuid()`.
- `uuid_extract_timestamp(uuid)` (since 17) works on versions 1 and 7 and returns NULL otherwise;
  `uuid_extract_version(uuid)` (since 17). The extracted time is not guaranteed to equal the generation time.
- Casts between `BYTEA` and `UUID` exist (since 19).
- Version 7 ids expose approximate creation time; do not use them where that is sensitive.
- Without `uuid-ossp`, `gen_random_uuid()` is the version 4 default on every supported release.

## JSON

- Use `JSONB`. `JSON` stores the exact text (whitespace, key order, duplicate keys); `JSONB` normalizes, keeps the last
  duplicate key, supports containment and indexing, and rejects `\u0000` and numbers outside the `numeric` range.
- Any update to a `JSONB` column rewrites and locks the whole row, so keep documents small and put hot, queried or
  constrained fields in real columns.
- A `JSONB` null cast to a scalar type yields SQL NULL (since 18); it used to raise an error.
- Operators, indexing and SQL/JSON functions: [json-and-search.md](json-and-search.md).

## Arrays

- Subscripts start at 1. Declared sizes and dimensions (`INTEGER[3]`) are documentation only and are not enforced.
- Use for small, value-like lists that are read and written whole (tags, ids). The docs warn that searching for specific
  elements "can be a sign of database misdesign": use a child table with a foreign key when elements have identity,
  need constraints or are joined.
- Index with GIN and query with `@>`, `<@` or `&&`; `'x' = ANY (col)` cannot use a GIN index
  ([indexes.md](indexes.md#gin)).
- `array_sort()` and `array_reverse()` (since 18); `min()`/`max()` accept composite (row) values (since 18; arrays always worked).

## Ranges and multiranges

| Subtype | Range | Multirange |
|---|---|---|
| `INTEGER` / `BIGINT` | `int4range` / `int8range` | `int4multirange` / `int8multirange` |
| `NUMERIC` | `numrange` | `nummultirange` |
| `DATE` | `daterange` | `datemultirange` |
| `TIMESTAMPTZ` | `tstzrange` | `tstzmultirange` |
| `TIMESTAMP` | `tsrange` | `tsmultirange` |

- Bounds: `[` and `]` inclusive, `(` and `)` exclusive; the constructor default is `[)`. Discrete types
  (`int4range`, `int8range`, `daterange`) are canonicalized to `[)`. `'[4,4)'` normalizes to `empty`.
- A multirange is "an ordered list of non-contiguous, non-empty, non-null ranges".
- `UNIQUE` is "usually unsuitable" for ranges; use an exclusion constraint, or a temporal key (since 18):
  [constraints-keys.md](constraints-keys.md#exclusion-constraints).
- Index with GiST (all operators) or SP-GiST; B-tree and hash only help equality.
- `range_minus_multi()` and `multirange_minus_multi()` return the pieces left after subtraction (since 19).
- Prefer `tstzrange` over a `valid_from` / `valid_to` pair when periods must not overlap.

## Domains

A domain is a base type with a reusable default and constraints. Name the constraint:

```sql
CREATE DOMAIN app.email_address AS TEXT
	CONSTRAINT chk_email_address CHECK (char_length(VALUE) BETWEEN 3 AND 320 AND position('@' IN VALUE) > 1);
```

- `NOT NULL` on the domain leaks: it is checked only on conversion to the domain, so a nominally non-null column can read
  as NULL (outer join, empty scalar sub-select). The docs advise a domain that allows NULL plus column-level `NOT NULL`.
- `CHECK` runs on conversion, not on stored data, and is assumed immutable; a function that changes behaviour is not
  re-checked. Expressions that are TRUE or UNKNOWN pass; no subqueries.
- `ALTER DOMAIN ... ADD CONSTRAINT ... NOT VALID` then `VALIDATE CONSTRAINT` avoids the full check under load. `NOT VALID`
  is accepted for `CHECK` only. `ADD CONSTRAINT`, `VALIDATE CONSTRAINT` and `SET NOT NULL` fail if the domain is used in
  a composite, array or range column anywhere in the database.
- A domain over a composite type is the way to attach constraints to a composite.
- `IS JSON` accepts domains over `TEXT`, `JSON`, `JSONB` and `BYTEA` (since 19).

## Composite types

- `CREATE TYPE app.money_amount AS (amount NUMERIC, currency TEXT)`: fields and types only; no constraints, so wrap it in a
  domain to constrain it.
- Field access needs parentheses: `(item).name`; `item.name` is read as a table reference.
- Comparing two composites is not the same as comparing two `ROW()` constructors: a NULL field makes a row-constructor
  comparison NULL, but composite values treat two NULL fields as equal.
- Prefer separate columns; use composites for routine arguments and return types.

## Value sets

| Option | Choose when | Avoid when |
|---|---|---|
| `TEXT` + named `CHECK (col IN (...))` | small set, changes with a migration | the values carry attributes or are user-managed |
| Lookup table + FK | values have attributes, are referenced from many tables, or are edited at runtime | the set is tiny and fixed |
| `ENUM` | the set is fixed and an order matters | the set may shrink or be renamed often |

- Enum values "cannot be removed" and their order cannot change without dropping and re-creating the type. A value
  occupies 4 bytes; a label is at most 63 bytes; labels are case-sensitive.
- `ALTER TYPE app.order_state ADD VALUE [IF NOT EXISTS] 'x' [BEFORE | AFTER 'y']`: inside a transaction block the new
  value "cannot be used until after the transaction has been committed". `BEFORE`/`AFTER` can make comparisons slower
  until the type is rebuilt. `ALTER TYPE ... RENAME VALUE old TO new` keeps the position.
- Changing a `CHECK` list: drop and re-add the constraint, or add the new one `NOT VALID`, validate it, then drop the old.
- Different enum types cannot be compared (`operator does not exist`); cast through `TEXT`.

```sql
CONSTRAINT chk_orders_status CHECK (status IN ('open', 'paid', 'shipped', 'cancelled'))
```

## Case-insensitive text

| Option | Choose when | Avoid when |
|---|---|---|
| `lower(col)` unique or expression index, queries use `lower(col)` | default: one lookup path (email, login), any version | many queries would forget `lower()` |
| Nondeterministic ICU collation | the column is compared case-insensitively everywhere; handles Unicode special cases; `LIKE` since 18 | the build lacks ICU, you need B-tree deduplication, or `LIKE` below 18 |
| `citext` | legacy schemas already using it | new designs: the docs say to consider nondeterministic collations instead |

```sql
CREATE COLLATION app.case_insensitive (provider = icu, locale = 'und-u-ks-level2', deterministic = false);

CREATE TABLE sales.accounts (
	id BIGINT GENERATED ALWAYS AS IDENTITY,
	login TEXT NOT NULL COLLATE app.case_insensitive,
	CONSTRAINT pk_accounts PRIMARY KEY (id),
	CONSTRAINT uq_accounts_login UNIQUE (login)
);
```

- User-defined collations are deterministic unless you write `deterministic = false`.
- Nondeterministic collations cost performance, B-tree cannot deduplicate them, and some pattern matching is not possible.
  `LIKE` works with them (since 18); text position search functions work too (since 18). ILIKE is not covered by the
  release note: test it.
- A primary key and its foreign keys must use deterministic collations or the same nondeterministic collation (since 18);
  otherwise a `pg_dump` restore (and `pg_upgrade`) fails.
- `citext` folds case with the database `LC_CTYPE`, compares by `lower()`, is less efficient than `text` (no deduplication)
  and mishandles one-to-many case mappings. `casefold()` (since 18) supports case-insensitive matching functions.

## Binary and network types

- `BYTEA`: hex output by default (`\xDEADBEEF`); the escape format "should probably be avoided". Casts between integers
  and `bytea` (since 18) and between `bytea` and `uuid` (since 19).
- `INET`: host address with optional netmask; `CIDR`: network only. `192.168.0.1/24` is valid for `inet` and an error for
  `cidr`. Use `cidr` to accept only networks; 7 bytes (IPv4) or 19 bytes (IPv6) each.
- GiST indexes on `inet`/`cidr`: always name `inet_ops` (`USING gist (addr inet_ops)`); the `btree_gist` opclasses for these
  types are unreliable and `pg_upgrade` refuses clusters that have them (since 19).

## Sources

- https://www.postgresql.org/docs/current/datatype-character.html
- https://www.postgresql.org/docs/current/datatype-datetime.html
- https://www.postgresql.org/docs/current/datatype-numeric.html
- https://www.postgresql.org/docs/current/datatype-money.html
- https://www.postgresql.org/docs/current/datatype-uuid.html
- https://www.postgresql.org/docs/current/functions-uuid.html
- https://www.postgresql.org/docs/current/uuid-ossp.html
- https://www.postgresql.org/docs/current/datatype-json.html
- https://www.postgresql.org/docs/current/arrays.html
- https://www.postgresql.org/docs/current/rangetypes.html
- https://www.postgresql.org/docs/current/sql-createdomain.html
- https://www.postgresql.org/docs/current/sql-alterdomain.html
- https://www.postgresql.org/docs/current/rowtypes.html
- https://www.postgresql.org/docs/current/datatype-enum.html
- https://www.postgresql.org/docs/current/sql-altertype.html
- https://www.postgresql.org/docs/current/citext.html
- https://www.postgresql.org/docs/current/collation.html
- https://www.postgresql.org/docs/current/datatype-net-types.html
- https://www.postgresql.org/docs/current/datatype-binary.html
- https://www.postgresql.org/docs/release/16.0/
- https://www.postgresql.org/docs/release/17.0/
- https://www.postgresql.org/docs/release/18.0/
- https://www.postgresql.org/docs/release/19.0/
- https://wiki.postgresql.org/wiki/Don%27t_Do_This#Don.27t_use_varchar.28n.29_by_default

Verified against PostgreSQL 19.0 on 2026-12-06.
