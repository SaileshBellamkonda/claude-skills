# String functions and pattern matching

Lookup catalog of the built-in text, bytea and pattern-matching functions with exact signatures, NULL behaviour and
version gates; open it when writing string manipulation, dynamic SQL quoting, regexes or hashing in SQL or PL/pgSQL.

Applies to: PostgreSQL 15 to 19 (current to 19.0)

## Contents

- [Format, concatenation and NULL](#format-concatenation-and-null)
- [Split, join and aggregate](#split-join-and-aggregate)
- [Trim, pad, slice, search](#trim-pad-slice-search)
- [Length, case and Unicode](#length-case-and-unicode)
- [Quoting for dynamic SQL](#quoting-for-dynamic-sql)
- [Hashing, encode and decode](#hashing-encode-and-decode)
- [LIKE, SIMILAR TO and POSIX operators](#like-similar-to-and-posix-operators)
- [Regexp functions](#regexp-functions)
- [Collation notes](#collation-notes)
- [Sources](#sources)

## Format, concatenation and NULL

| Name | Signature | Does | Since | Gotcha |
|---|---|---|---|---|
| `\|\|` | `text \|\| text`, `anynonarray \|\| text` | Concatenate; the non-text side is cast to text | all | Any NULL operand makes the result NULL; array types are excluded from the `anynonarray` forms |
| `concat` | `concat(val1 "any" [, ...])` | Concatenate any types | all | NULL arguments are ignored; `concat('a', NULL)` is `a` |
| `concat_ws` | `concat_ws(sep text, val1 "any" [, ...])` | Concatenate with a separator | all | NULL arguments are skipped without a separator; a NULL separator gives NULL |
| `format` | `format(formatstr text [, formatarg "any" ...])` | sprintf-style formatting | all | See specifier table |

`concat`, `concat_ws` and `format` are variadic: a NULL `VARIADIC` array makes `concat`/`concat_ws` return NULL, but
`format` treats it as zero arguments.

`format` specifier syntax is `%[position][flags][width]type`.

| Part | Values | Notes |
|---|---|---|
| position | `n$` | 1-based after the format string; positional and plain specifiers may be mixed, and not every argument has to be used |
| flags | `-` | Left-justify; no effect without a width |
| width | integer, `*`, `*n$` | Never truncates; a negative `*` width left-aligns |
| type `s` | | NULL becomes an empty string |
| type `I` | | Quotes like `quote_ident`; a NULL argument raises an error |
| type `L` | | Quotes like `quote_nullable`; NULL becomes the unquoted word `NULL` |
| `%%` | | A literal percent sign |

```sql
SELECT format('INSERT INTO %I.%I (note) VALUES (%L)', 'sales', 'order notes', E'O\'Reilly');
-- INSERT INTO sales."order notes" (note) VALUES ('O''Reilly')
SELECT format('%2$s, %1$s', 'one', 'two');  -- two, one
SELECT format('|%-10s|', 'foo');            -- |foo       |
```

Always build dynamic SQL with `format(... %I ... %L ...)` plus `USING` for values; see
[language.md](../plpgsql/language.md) and [owasp.md](../security/owasp.md).

## Split, join and aggregate

| Name | Signature | Does | Since | Gotcha |
|---|---|---|---|---|
| `string_agg` | `string_agg(expr text, delim text ORDER BY ...)` | Join non-NULL values with a delimiter | all | Order is unspecified without `ORDER BY` inside the call; returns NULL (not '') on zero rows; also exists for bytea |
| `split_part` | `split_part(string, delimiter, n integer)` | The n-th field, 1-based | all | A negative `n` counts from the end (since 14); `n = 0` errors; a missing field gives an empty string |
| `string_to_array` | `string_to_array(string, delimiter [, null_string])` | Split to `text[]` | all | NULL delimiter splits into characters; empty delimiter gives one element; fields equal to `null_string` become NULL |
| `string_to_table` | `string_to_table(string, delimiter [, null_string])` | Same, one row per field | 14 | Use instead of `unnest(string_to_array(...))` |
| `regexp_split_to_table` | `regexp_split_to_table(string, pattern [, flags])` | Split on a regex, one row per piece | all | Zero-length matches at the start, end or right after a match are ignored |
| `regexp_split_to_array` | `regexp_split_to_array(string, pattern [, flags])` | Same, as `text[]` | all | Same |
| `array_to_string` | `array_to_string(arr, delimiter [, null_string])` | Join array elements | all | NULL elements are omitted unless `null_string` is given |

```sql
SELECT split_part('a,b,c', ',', -1);                           -- c (since 14)
SELECT string_agg(o.order_no, ', ' ORDER BY o.order_no) FROM sales.orders o;
SELECT t.piece FROM string_to_table('xx~^~yy~^~zz', '~^~') t (piece);
```

## Trim, pad, slice, search

| Name | Signature | Does | Gotcha |
|---|---|---|---|
| `btrim` / `ltrim` / `rtrim` | `btrim(string [, characters])` | Strip the longest run of any listed character | The second argument is a character set, not a substring; default is a space |
| `trim` | `trim([LEADING \| TRAILING \| BOTH] [chars] FROM string)` | SQL-standard form of the above | `BOTH` is the default |
| `lpad` / `rpad` | `lpad(string, length integer [, fill])` | Pad to a length | A longer string is truncated on the right in both functions |
| `left` / `right` | `left(string, n integer)` | First or last n characters | A negative `n` means all but the last or first `|n|` |
| `repeat` / `reverse` | `repeat(string, n)`, `reverse(text)` | | `reverse(bytea)` is new in 18 |
| `replace` | `replace(string, from, to)` | Replace all occurrences | Literal match, not a regex |
| `translate` | `translate(string, from, to)` | Character-for-character mapping | Characters in `from` with no counterpart in `to` are deleted |
| `overlay` | `overlay(string PLACING new FROM start [FOR count])` | Replace a slice | `count` defaults to `char_length(new)` |
| `position` / `strpos` | `position(sub IN string)`, `strpos(string, sub)` | 1-based index | Return 0, not NULL, when absent |
| `substring` | `substring(string FROM start [FOR count])` | Slice | `FROM` and `FOR` are 1-based; one of them is required |
| `substring` (regex) | `substring(string FROM pattern)` | First match, or first parenthesised group | Returns NULL without a match |
| `substr` | `substr(string, start [, count])` | Function form of the slice | |
| `starts_with` | `starts_with(string, prefix)` or `string ^@ prefix` | Prefix test | `^@` can use an SP-GiST index (see [indexes.md](../schema/indexes.md)); the page does not promise btree use |
| `ascii` / `chr` | `ascii(text)`, `chr(integer)` | Code point conversion | `chr(0)` is not allowed |
| `to_ascii` | `to_ascii(string [, encoding])` | Strip accents | Only from LATIN1, LATIN2, LATIN9 and WIN1250; not for UTF8 text |
| `parse_ident` | `parse_ident(str [, strict boolean DEFAULT true])` | Split a qualified name into `text[]` | Trailing junk is an error unless `strict` is false; does not truncate long identifiers |

## Length, case and Unicode

| Name | Signature | Does | Since | Gotcha |
|---|---|---|---|---|
| `length` / `char_length` | `char_length(text)` | Characters | all | `character_length` is an alias; `char_length('x'::char(5))` is 1 because `char(n)` is converted to text first and trailing spaces are stripped |
| `octet_length` | `octet_length(text)` | Bytes | all | `octet_length('josé')` is 5 in UTF8; the `character` overload does not strip trailing spaces |
| `bit_length` | `bit_length(text)` | 8 times `octet_length` | all | |
| `lower` / `upper` | `lower(text)` | Case mapping | all | Follows the column or database collation; full case mapping in 18 (since 18) can change the length |
| `initcap` | `initcap(text)` | Capitalise words | all | Word boundaries depend on the locale provider; "the specific result should not be relied upon" |
| `casefold` | `casefold(text)` | Caseless-match folding | 18 | UTF8 databases only; may change length (`ß` folds to `ss` under `PG_UNICODE_FAST`); with the libc provider it equals `lower` |
| `normalize` | `normalize(text [, NFC \| NFD \| NFKC \| NFKD])` | Unicode normalisation | 13 | UTF8 only; default form NFC |
| `IS NORMALIZED` | `text IS [NOT] [form] NORMALIZED` | Test normalisation | 13 | Usually faster than normalising |
| `unicode_assigned` | `unicode_assigned(text)` | All code points assigned? | 17 | UTF8 only; `unicode_version()` and `icu_unicode_version()` also arrived in 17 |
| `unistr` | `unistr(text)` | Decode `\XXXX`, `\+XXXXXX`, `\uXXXX`, `\UXXXXXXXX` escapes | 14 | Write `\\` for a literal backslash |
| `to_hex` | `to_hex(integer or bigint)` | Hex text | all | Negative values print as two's complement (`to_hex(-1)` is `ffffffff`); `to_bin` and `to_oct` (since 17) behave the same |

Compare text case-insensitively with a nondeterministic collation or `casefold(a) = casefold(b)` on 18+; avoid
`lower(a) = lower(b)` for non-ASCII text. Index the same expression you filter on.

## Quoting for dynamic SQL

| Name | Signature | NULL input | Notes |
|---|---|---|---|
| `quote_ident` | `quote_ident(text)` | NULL | Quotes only when needed and doubles embedded quotes |
| `quote_literal` | `quote_literal(text)` or `(anyelement)` | NULL | Doubles quotes and backslashes; result is NULL for NULL input, so concatenating it drops the whole statement |
| `quote_nullable` | `quote_nullable(text)` or `(anyelement)` | the word `NULL` | Prefer this or `format('%L')` |

Prefer `format('%I', ...)` and `format('%L', ...)`: they are the same quoting with NULL handled. For identifiers taken
from the catalog use `%I` on the unqualified name and the schema separately, never one concatenated string.

## Hashing, encode and decode

| Name | Signature | Returns | Since | Gotcha |
|---|---|---|---|---|
| `md5` | `md5(text)` or `md5(bytea)` | hex `text` | all | Not for passwords; the odd one out: SHA-2 functions return `bytea` |
| `sha224` `sha256` `sha384` `sha512` | `sha256(bytea)` | `bytea` | 11 | Hash text with `sha256(convert_to(t, 'UTF8'))`; show with `encode(..., 'hex')` |
| `crc32` / `crc32c` | `crc32(bytea)` | `bigint` | 18 | Checksums, not security hashes |
| `encode` | `encode(bytes bytea, format text)` | `text` | all | Formats below |
| `decode` | `decode(string text, format text)` | `bytea` | all | Same formats |
| `convert_to` / `convert_from` | `convert_to(text, encoding)` | `bytea` / `text` | all | Use to move between text and bytes explicitly |
| `get_byte` `set_byte` | `get_byte(bytes, n)` | integer | all | Bytes are 0-based; `get_bit`/`set_bit` number bits from the right within each byte |
| `bit_count` | `bit_count(bytes bytea)` | `bigint` | 14 | Popcount |

| `encode`/`decode` format | Notes |
|---|---|
| `hex` | Lowercase output; decode accepts either case; odd length is an error |
| `base64` | RFC 2045; encode wraps lines at 76 characters; decode ignores CR, LF, space and tab |
| `escape` | Zero and high-bit bytes become `\nnn`, backslashes are doubled |
| `base64url` (since 19) | RFC 4648 section 5: `-` and `_`, no `=` padding |
| `base32hex` (since 19) | RFC 4648 section 7: alphabet `0-9A-V`, padded on encode, retains sort order; use `COLLATE "C"` to keep that order in SQL |

Integer to bytea casts (since 18) store two's complement: `1234::smallint::bytea` is `\x04d2`. `bytea` to `uuid` casts
(since 19). Use [pgcrypto](../extensions/contrib-modules.md) for password hashing, not `md5`.

## LIKE, SIMILAR TO and POSIX operators

| Operator | Matches | Notes |
|---|---|---|
| `LIKE` / `NOT LIKE` | `_` one character, `%` any run | Whole-string match; operator names `~~` and `!~~` appear in EXPLAIN |
| `ILIKE` / `NOT ILIKE` | Case-insensitive `LIKE` | PostgreSQL extension; follows the active locale; rejects nondeterministic collations |
| `LIKE ... ESCAPE 'c'` | | Default escape is the backslash (nonstandard); `ESCAPE ''` disables escaping; not allowed with `op ANY (subquery)` |
| `SIMILAR TO` | LIKE plus `\|` `*` `+` `?` `{m,n}` `()` `[...]` | Whole-string match; `.` is not a metacharacter; avoid it in new code |
| `~` `~*` `!~` `!~*` | POSIX regex, case-sensitive or not | Matches anywhere unless anchored with `^` / `$` |
| `^@` | Prefix | Same as `starts_with` |

```sql
SELECT 1 WHERE 'a_b' LIKE 'a\_b';          -- true, backslash escapes the underscore
SELECT 1 WHERE 'a_b' LIKE 'a#_b' ESCAPE '#';
SELECT 1 WHERE 'Thomas' ~* '^tho';
```

- User input in a `LIKE` pattern must have `\`, `%` and `_` escaped (`replace(replace(replace(p, '\', '\\'), '%', '\%'),
  '_', '\_')`), or use `starts_with` or `strpos` for plain containment.
- Regexes can take arbitrary time and memory; set `statement_timeout` when patterns come from untrusted users.
- `LIKE 'abc%'` and `starts_with` use a plain btree only with the `C` collation or a `text_pattern_ops` index; trigram
  GIN or GiST serves `%abc%` and `ILIKE` (see [indexes.md](../schema/indexes.md)).

## Regexp functions

All since 15 unless noted; `regexp_match` since 10. Named arguments work on all of them (since 18); quote `"N"` since
the name is case-sensitive.

| Name | Signature | Returns | Gotcha |
|---|---|---|---|
| `regexp_like` | `regexp_like(string, pattern [, flags])` | boolean | Same as `~`, or `~*` with flag `i` |
| `regexp_count` | `regexp_count(string, pattern [, start [, flags]])` | integer | |
| `regexp_instr` | `regexp_instr(string, pattern [, start [, N [, endoption [, flags [, subexpr]]]]])` | integer | 0 when there is no match; `endoption` 0 is the start, 1 is the position after the match |
| `regexp_substr` | `regexp_substr(string, pattern [, start [, N [, flags [, subexpr]]]])` | text | NULL without a match |
| `regexp_match` | `regexp_match(string, pattern [, flags])` | `text[]` | NULL without a match; one element per capture group; `(?:...)` is not reported |
| `regexp_matches` | `regexp_matches(string, pattern [, flags])` | `setof text[]` | Without `g` at most one row; with `g` one per match; no rows when nothing matches, which silently drops the outer row in a cross join |
| `regexp_replace` | `regexp_replace(string, pattern, replacement [, flags])` | text | Replaces only the first match unless flag `g` |
| `regexp_replace` | `regexp_replace(string, pattern, replacement, start [, N [, flags]])` | text | `N = 0` replaces all from `start`; when `N` is given the `g` flag is ignored |

- Replacement tokens: `\1` to `\9`, `\&` (whole match), `\\`.
- Flags: `i` case-insensitive, `g` global (only where listed above), `n` newline-sensitive, `x` expanded syntax, `q`
  literal pattern, `c`/`s`/`m`/`p`/`w` as in the POSIX options table.
- `(?i)` style embedded options at the start of the pattern override the flags argument.
- Prefer `regexp_match(...)[1]` or `regexp_substr` for a single capture; prefer `regexp_like` over `regexp_match IS NOT
  NULL`.

```sql
SELECT regexp_replace('Contoso  Ltd', '\s+', ' ', 'g');               -- Contoso Ltd
SELECT (regexp_match('SO-2024-0042', '^SO-(\d{4})-(\d+)$'))[2];       -- 0042
SELECT regexp_substr('ABCDEF', 'c(.)(..)', 1, 1, 'i', 2);             -- EF
```

## Collation notes

- `LIKE` and the text position functions work with nondeterministic collations (since 18); `ILIKE`, `SIMILAR TO` and
  POSIX regex do not.
- Full text search and `pg_trgm` read configuration and dictionaries with the cluster's default collation provider
  (since 18) and classify characters with the database locale provider (since 19): reindex such indexes and recompute
  stored `tsvector` values after `pg_upgrade` when the provider is not libc.
- `fuzzystrmatch` (since 19): `dmetaphone()` upper-cases with the database collation; `soundex()`, `metaphone()` and
  `difference()` treat only ASCII letters as letters.
- `standard_conforming_strings` is always on (since 19), so `'\n'` is two characters; use `E'...'` for escapes.
- Case mapping, `casefold` and `normalize` need a UTF8 database; Unicode data is 16.0.0 in 18 and 17.0.0 in 19.

## Sources

- https://www.postgresql.org/docs/current/functions-string.html
- https://www.postgresql.org/docs/current/functions-binarystring.html
- https://www.postgresql.org/docs/current/functions-matching.html
- https://www.postgresql.org/docs/current/functions-formatting.html
- https://www.postgresql.org/docs/release/18.0/
- https://www.postgresql.org/docs/release/19.0/
- https://www.postgresql.org/docs/release/17.0/

Verified against PostgreSQL 19.0 on 2026-12-06.
