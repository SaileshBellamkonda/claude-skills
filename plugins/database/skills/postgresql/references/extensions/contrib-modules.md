# Contrib modules

Catalog of every module shipped in PostgreSQL contrib with trust status, load method and "use core instead" notes, plus
detail on the modules that matter most; open it when choosing, installing or calling an extension.

Applies to: PostgreSQL 15 to 19 (current to 19.0). Tags such as `(since 18)` mark features newer than 15.

## Contents

- [Module catalog](#module-catalog)
- [Installing and updating extensions](#installing-and-updating-extensions)
- [Calling extension objects from SECURITY DEFINER routines](#calling-extension-objects-from-security-definer-routines)
- [pgcrypto](#pgcrypto)
- [pg_trgm](#pg_trgm)
- [unaccent](#unaccent)
- [citext](#citext)
- [hstore](#hstore)
- [btree_gin and btree_gist](#btree_gin-and-btree_gist)
- [pg_stat_statements](#pg_stat_statements)
- [auto_explain](#auto_explain)
- [postgres_fdw and dblink](#postgres_fdw-and-dblink)
- [pgstattuple](#pgstattuple)
- [pg_buffercache](#pg_buffercache)
- [pg_prewarm](#pg_prewarm)
- [amcheck and pg_amcheck](#amcheck-and-pg_amcheck)
- [tablefunc](#tablefunc)
- [ltree](#ltree)
- [cube and earthdistance](#cube-and-earthdistance)
- [intarray](#intarray)
- [fuzzystrmatch](#fuzzystrmatch)
- [pg_walinspect](#pg_walinspect)
- [uuid-ossp](#uuid-ossp)
- [Sources](#sources)

## Module catalog

Load: `ext` is `CREATE EXTENSION`; `preload` is `shared_preload_libraries` (restart); `LOAD` is a loadable module with no
SQL objects. Trusted means any role with CREATE on the database may install it; all others need a superuser.
The trusted list is exactly: btree_gin, btree_gist, citext, cube, dict_int, fuzzystrmatch, hstore, intarray, isn, lo,
ltree, pgcrypto, pg_trgm, seg, tablefunc, tcn, tsm_system_rows, tsm_system_time, unaccent, uuid-ossp.

| Module | Purpose | Trusted | Load | Use core instead or note |
|---|---|---|---|---|
| amcheck | verify table and index consistency | no | ext | `gin_index_check()` since 18 |
| auth_delay | pause after a failed login | no | preload | slows brute force only; does not stop denial of service |
| auto_explain | log plans of slow queries | no | LOAD or preload | no SQL objects |
| basebackup_to_shell | example `shell` target for `pg_basebackup` | no | preload | example code |
| basic_archive | example WAL archive module | no | `archive_library` | example code |
| bloom | Bloom filter index access method | no | ext | equality only, lossy |
| btree_gin | B-tree-like GIN operator classes | yes | ext | for multicolumn GIN; not faster than B-tree alone |
| btree_gist | B-tree-like GiST operator classes | yes | ext | needed for `EXCLUDE` mixing `=` and `&&`; `inet` and `cidr` opclasses deprecated in 19 |
| citext | case-insensitive text type | yes | ext | docs suggest nondeterministic collations instead |
| cube | multi-dimensional cube type | yes | ext | |
| dblink | query other databases | no | ext | prefer `postgres_fdw` |
| dict_int | example full-text dictionary for integers | yes | ext | example |
| dict_xsyn | example synonym dictionary | no | ext | example |
| earthdistance | great-circle distance | no | ext | needs `cube`; spherical earth, use PostGIS for accuracy |
| file_fdw | read server-side files as tables | no | ext | read-only; `filename` changes need superuser or `pg_read_server_files` |
| fuzzystrmatch | soundex, levenshtein, metaphone | yes | ext | multibyte caveats below |
| hstore | flat text key/value type | yes | ext | `jsonb` for nested or typed data |
| intagg | integer aggregator and enumerator | no | ext | obsolete: `array_agg` and `unnest` |
| intarray | null-free integer array functions and indexes | yes | ext | |
| isn | ISBN, EAN, UPC and similar types | yes | ext | prefix tables can be out of date |
| lo | large-object cleanup trigger | yes | ext | `vacuumlo` for leftovers |
| ltree | hierarchical label paths | yes | ext | |
| pageinspect | raw page inspection | no | ext | superuser only |
| passwordcheck | reject weak passwords | no | preload | cannot check pre-hashed passwords; `min_password_length` since 18 |
| pg_buffercache | shared buffer contents | no | ext | |
| pgcrypto | hashing, encryption, `crypt()` | yes | ext | `gen_random_uuid()` is core since 13 |
| pg_freespacemap | free space map | no | ext | |
| pg_logicalinspect | inspect logical decoding snapshots | no | ext | since 18 |
| pg_overexplain | extra `EXPLAIN` debug options | no | LOAD or preload | since 18; planner development |
| pg_plan_advice | stabilize and steer planner choices | no | LOAD or preload | since 19; no SQL objects |
| pg_prewarm | load relations into cache | no | ext | autoprewarm needs preload |
| pgrowlocks | row lock information | no | ext | |
| pg_stash_advice | store plan advice by query id | no | preload and ext | since 19; applies advice strings keyed by query id |
| pg_stat_statements | per-statement planning and execution stats | no | preload and ext | |
| pgstattuple | tuple-level bloat statistics | no | ext | |
| pg_surgery | edit heap tuples | no | ext | "unsafe by design"; last resort |
| pg_trgm | trigram similarity and indexes | yes | ext | reindex after upgrading to 18 or 19 |
| pg_visibility | visibility map inspection | no | ext | |
| pg_walinspect | read WAL through SQL | no | ext | `pg_read_server_files` required |
| postgres_fdw | foreign tables on PostgreSQL | no | ext | |
| seg | line segments and float intervals | yes | ext | |
| sepgsql | SELinux mandatory access control | no | preload | Linux with SELinux only |
| spi | example SPI triggers: `refint`, `autoinc`, `insert_username`, `moddatetime` | no | ext per module | `refint` is superseded by foreign keys; the docs say it will be removed in PostgreSQL 20 |
| sslinfo | client certificate details | no | ext | overlaps `pg_stat_ssl` |
| tablefunc | `crosstab`, `connectby`, `normal_rand` | yes | ext | |
| tcn | notify on table changes | yes | ext | |
| test_decoding | example logical decoding plugin | no | slot plugin name | example |
| tsm_system_rows | `TABLESAMPLE SYSTEM_ROWS` | yes | ext | |
| tsm_system_time | `TABLESAMPLE SYSTEM_TIME` | yes | ext | |
| unaccent | strip diacritics | yes | ext | `STABLE`, not `IMMUTABLE` |
| uuid-ossp | v1, v3, v5 UUIDs and `uuid_generate_v4()` | yes | ext | `gen_random_uuid()` (13) and `uuidv7()` (18) are core |
| xml2 | XPath and XSLT | no | ext | superseded by SQL/XML; the docs plan its removal |

## Installing and updating extensions

```sql
CREATE EXTENSION IF NOT EXISTS pg_trgm WITH SCHEMA public;
CREATE EXTENSION IF NOT EXISTS "uuid-ossp" WITH SCHEMA public;
ALTER EXTENSION pg_trgm UPDATE;
```

- Installing registers objects in the current database only; run it per database (or in `template1`).
- `SCHEMA` must already exist and cannot override a schema fixed in the control file; the default is the current
  creation schema. `ALTER EXTENSION ... SET SCHEMA` works only for relocatable extensions
  (`pg_catalog.pg_extension.extrelocatable`).
- `IF NOT EXISTS` only checks the name: the installed extension may be another version or live in another schema.
- A trusted extension installs for any role with CREATE on the database; the extension is owned by the caller and its
  member objects by the bootstrap superuser. Anything else needs a superuser, who trusts the author's install script.
- `VERSION` picks a version; `CASCADE` installs dependencies (for example `earthdistance` needs `cube`).
- `ALTER EXTENSION name UPDATE [TO version]` applies update scripts. After `pg_upgrade` or a package upgrade, installed
  versions stay old until updated. Pending updates:

```sql
SELECT e.name, e.installed_version, e.default_version
FROM pg_catalog.pg_available_extensions AS e
WHERE e.installed_version IS NOT NULL
	AND e.installed_version <> e.default_version;
```

- `pg_available_extensions` lists what the server can install; `location` (since 19) shows the directory to superusers.
  `extension_control_path` (since 18) sets where control files are searched.
- Contrib normally ships in a separate OS package; a missing control file means the package is not installed.

## Calling extension objects from SECURITY DEFINER routines

A definer routine runs with its own pinned `search_path`. Names in the body resolve at run time against that path, so an
extension living in `public` is invisible when the path is `sales, pg_temp`. Functions fail loudly; operators and
`citext` fail silently.

- Schema-qualify extension functions: `public.uuid_generate_v4()`, `public.crypt(...)`, `public.similarity(...)`.
- Qualify operators with `OPERATOR(schema.op)`: `c.name OPERATOR(public.%) p_term`.
- Trap with `citext`: when the schema holding the citext operators is not on the path, `=` quietly becomes the
  case-sensitive `text` comparison and the query returns fewer rows. Add the extension schema to the pinned path, or cast
  and compare with `lower()`.
- Defaults and index expressions are resolved when created, so they are not affected; routine bodies and dynamic SQL are.
- Do not add a schema that untrusted roles can write to; keep extension schemas without CREATE for ordinary roles.

```sql
CREATE OR REPLACE FUNCTION sales.fn_search_customers(p_term TEXT)
RETURNS SETOF sales.customers
LANGUAGE plpgsql
STABLE
SECURITY DEFINER
SET search_path = sales, pg_temp
AS $BODY$
BEGIN
	RETURN QUERY
	SELECT c.*
	FROM sales.customers AS c
	WHERE c.name OPERATOR(public.%) p_term
	ORDER BY public.similarity(c.name, p_term) DESC;
END;
$BODY$;

ALTER FUNCTION sales.fn_search_customers(TEXT) OWNER TO contoso_owner;
REVOKE ALL ON FUNCTION sales.fn_search_customers(TEXT) FROM PUBLIC;
GRANT EXECUTE ON FUNCTION sales.fn_search_customers(TEXT) TO contoso_app;
```

See [routines.md](../conventions/routines.md) and [roles-privileges.md](../security/roles-privileges.md).

## pgcrypto

- Password hashing: `crypt(password, gen_salt('bf'))` stores the hash; check with `hash = crypt($1, hash)`. Salt types:
  `bf` (max 72 password bytes, iteration count 4 to 31, default 6), `md5`, `xdes`, `des`, and `sha256crypt` and
  `sha512crypt` (since 18; default 5000 iterations, which the docs call too low for modern hardware).
- `digest(data, type)` and `hmac(data, key, type)` return `bytea`; types `md5`, `sha1`, `sha224`, `sha256`, `sha384`,
  `sha512`. Prefer `hmac` over `digest` for keyed hashes.
- `pgp_sym_encrypt(data, psw [, options])` and `pgp_sym_decrypt(msg, psw)` (text); use the `_bytea` variants for binary.
  Options are comma separated (`cipher-algo=aes256`); `s2k-mode=0` is marked dangerous. Raw `encrypt()`/`decrypt()` are
  discouraged (no integrity check, you manage the IV); `ecb` mode is for testing only. CFB mode is available since 18.
- `gen_random_bytes(n)` returns at most 1024 bytes. `gen_random_uuid()` in pgcrypto is obsolete and calls the core one.
- Key handling: the docs state that all data and passwords reach pgcrypto in clear text, so use TLS or a local
  connection and trust the system and database administrators; otherwise encrypt in the client. Pass keys and passwords
  as bind parameters, never as literals in SQL text.
- Every function returns NULL on a NULL argument, so a missing key can silently store NULL. Since 18: `fips_mode()` and
  the setting `pgcrypto.builtin_crypto_enabled` (`on`, `off`, `fips`) can disable `gen_salt()` and `crypt()`.

## pg_trgm

- Functions: `similarity(a, b)`, `word_similarity(a, b)`, `strict_word_similarity(a, b)`, `show_trgm(text)`.
  `set_limit()` and `show_limit()` are deprecated; set `pg_trgm.similarity_threshold` (default 0.3).
- Operators: `%` (similarity above the threshold), `<%` and `%>` (word similarity, threshold 0.6), `<<%` and `%>>`
  (strict word similarity, threshold 0.5); distance operators `<->`, `<<->`, `<<<->`.
- `gin_trgm_ops` serves `%`, `LIKE`, `ILIKE`, `~`, `~*` and `=`; `gist_trgm_ops` also supports distance ordering
  (`ORDER BY name <-> 'x'`), which GIN does not.
- `LIKE '%x%'` is not left-anchored and still uses the index; a pattern with no extractable trigram (for example
  `'%a%'`) degrades to a full index scan. Comparisons are case-insensitive in a default build.
- Reindex pg_trgm indexes after upgrading to 18 or 19: both releases changed the collation or locale provider used for
  character classification, so some results can change.

```sql
CREATE INDEX idx_customers_name_trgm ON sales.customers USING GIN (name gin_trgm_ops);
SELECT c.id FROM sales.customers AS c WHERE c.name ILIKE '%acme%';
```

## unaccent

- `unaccent([dictionary regdictionary,] text)` is `STABLE STRICT PARALLEL SAFE` (extension script), so it cannot be used
  in an index expression directly. Wrap it, naming the dictionary and schema explicitly:

```sql
CREATE OR REPLACE FUNCTION app.fn_unaccent(p_text TEXT)
RETURNS TEXT
LANGUAGE sql
IMMUTABLE
PARALLEL SAFE
STRICT
AS $BODY$
	SELECT public.unaccent('public.unaccent'::regdictionary, p_text);
$BODY$;

CREATE INDEX idx_customers_name_unaccent ON sales.customers (app.fn_unaccent(lower(name)));
```

- Declaring it `IMMUTABLE` is a promise: if the rules file or dictionary changes, rebuild every index that uses it.
- It is a filtering dictionary for text search configurations (`ALTER TEXT SEARCH CONFIGURATION ... WITH unaccent,
  french_stem`). The rules file lives under the server's `tsearch_data` directory.

## citext

- Compares as if `lower()` were applied to both sides; `UNIQUE` and `PRIMARY KEY` then ignore case.
- Folding follows the database `LC_CTYPE` fixed at creation and is not full Unicode case folding; it is slower than
  `text`, and only `text` supports B-tree deduplication.
- Regex operators and `replace`, `split_part`, `strpos`, `translate` and the `regexp_*` functions are case-insensitive
  on it.
- Nondeterministic collations handle more Unicode cases and are the docs' suggested alternative; see
  [data-types.md](../schema/data-types.md).
- The operators must be visible on the `search_path`, or the query silently uses case-sensitive `text` operators.

## hstore

- Flat text key/value pairs; keys unique, values may be NULL. Operators: `->`, `||`, `?`, `?&`, `?|`, `@>`, `<@`, `-`.
- Indexes: GIN (default opclass) and GiST `gist_hstore_ops` (`siglen`, default 16) serve `@> ? ?& ?|`; B-tree and hash
  serve `=` only.
- `hstore_to_jsonb()` converts. For new designs use `jsonb` ([json-and-search.md](../schema/json-and-search.md)).

## btree_gin and btree_gist

- `btree_gist` adds `<>` and distance (`<->`) for scalar types so they can join range types in a GiST index. It is
  the standard route to a no-overlap rule per key:

```sql
CREATE TABLE sales.reservations (
	reservation_id UUID NOT NULL DEFAULT uuidv7(),
	room_id INTEGER NOT NULL,
	during TSTZRANGE NOT NULL,
	CONSTRAINT pk_reservations PRIMARY KEY (reservation_id),
	CONSTRAINT ex_reservations_room_during EXCLUDE USING GIST (room_id WITH =, during WITH &&)
);
```

- `btree_gin` allows one multicolumn GIN index over GIN-only and B-tree-only columns; it cannot enforce uniqueness and
  does not beat a plain B-tree.
- 19: `gist_inet_ops` and `gist_cidr_ops` were found unreliable (searches can miss rows). They are no longer the default
  opclasses; the built-in GiST `inet_ops` is. `pg_upgrade` fails on a cluster with such indexes; replace them with
  `CREATE INDEX ... USING GIST (addr inet_ops)` and drop the old ones first.

## pg_stat_statements

- Add it to `shared_preload_libraries`, restart, then `CREATE EXTENSION pg_stat_statements;` in each database that
  queries it. `compute_query_id` must be `auto` (the default) or `on` for the module to be active.
- Columns: `queryid`, `query`, `toplevel`, `calls`, `rows`, `plans`, `total_plan_time`, `total_exec_time`,
  `mean_exec_time`, `min_exec_time`, `max_exec_time`, `stddev_exec_time`, `shared_blks_hit`, `shared_blks_read`,
  `temp_blks_written`, `wal_bytes`, `stats_since`, `minmax_stats_since`; `wal_buffers_full`,
  `parallel_workers_to_launch` and `parallel_workers_launched` (since 18); `generic_plan_calls` and `custom_plan_calls`
  (since 19). The old `total_time` and `mean_time` names no longer exist: use `total_exec_time` and `mean_exec_time`.
- Settings: `pg_stat_statements.max` (5000, restart), `.track` (`top`), `.track_utility` (on), `.track_planning` (off,
  costs performance), `.save` (on). `pg_stat_statements_reset(userid, dbid, queryid, minmax_only)` is superuser only.
- `queryid` is not stable across major versions. Other roles' query text is visible only with `pg_read_all_stats`.

```sql
SELECT s.queryid, s.calls, round(s.total_exec_time::NUMERIC, 1) AS total_ms,
	round(s.mean_exec_time::NUMERIC, 2) AS mean_ms, left(s.query, 80) AS query
FROM public.pg_stat_statements AS s
ORDER BY s.total_exec_time DESC
LIMIT 10;
```

## auto_explain

- `LOAD 'auto_explain'` (superuser) in one session, or `session_preload_libraries` or `shared_preload_libraries`.
  Nothing is logged until `auto_explain.log_min_duration` is set (milliseconds; -1 disabled, 0 logs everything).
- Useful settings: `log_analyze`, `log_buffers`, `log_wal`, `log_timing`, `log_triggers`, `log_verbose`,
  `log_format` (`text`, `xml`, `json`, `yaml`), `log_nested_statements`, `sample_rate`; `log_io` and
  `log_extension_options` (both since 19).
- `log_analyze` times every node of every statement, not only the slow ones; turn off `log_timing` to cut the cost.

## postgres_fdw and dblink

- `postgres_fdw`: `CREATE SERVER ... FOREIGN DATA WRAPPER postgres_fdw OPTIONS (host, port, dbname)`,
  `CREATE USER MAPPING`, `CREATE FOREIGN TABLE` or `IMPORT FOREIGN SCHEMA`. Options: `use_remote_estimate`,
  `fetch_size`, `batch_size`, `async_capable`, `use_scram_passthrough` (since 18), `import_stats` (since 19).
- Non-superusers must supply a `password` in the user mapping (or use GSSAPI delegated credentials);
  `password_required 'false'` is superuser-only and must never be set for `public`.
- The remote session runs with `search_path = pg_catalog`: schema-qualify names in remote functions. 19 passes `READ ONLY`
  and `DEFERRABLE` transaction state to the remote session.
- `dblink(connstr or name, sql)` needs a column definition list; `dblink_connect_u` lets non-superusers connect with any
  authentication method and is revoked from PUBLIC for that reason. Prefer `postgres_fdw`.

## pgstattuple

- `pgstattuple(regclass)` scans the whole table (`dead_tuple_percent`, `free_percent`); `pgstattuple_approx(regclass)`
  uses the visibility map to avoid the full scan; `pgstatindex(regclass)` gives `avg_leaf_density` and
  `leaf_fragmentation`.
- It takes only a read lock, so figures are not a snapshot. Execute rights default to `pg_stat_scan_tables`; grant that
  role to monitoring users.

## pg_buffercache

- View `pg_buffercache` (`bufferid`, `relfilenode`, `reldatabase`, `isdirty`, `usagecount`, `pinning_backends`); filter
  `reldatabase` by the current database or 0. `pg_buffercache_summary()` and `pg_buffercache_usage_counts()` (since 16)
  are far cheaper than the view.
- Developer tools: `pg_buffercache_evict()` (since 17), `pg_buffercache_evict_relation()` and
  `pg_buffercache_evict_all()` (since 18), `pg_buffercache_mark_dirty*()` and `pg_buffercache_os_pages()` (since 19).
  Evict and dirty functions are superuser only. Read access needs superuser or `pg_monitor`.

## pg_prewarm

- `pg_prewarm(regclass, mode, fork, first_block, last_block)` returns blocks loaded; modes `prefetch`, `read`,
  `buffer` (default). Prewarmed blocks get no protection from eviction.
- Autoprewarm needs `shared_preload_libraries = 'pg_prewarm'`; `pg_prewarm.autoprewarm` (on) and
  `pg_prewarm.autoprewarm_interval` (300 s) dump buffers to `autoprewarm.blocks` and reload them after a restart.

## amcheck and pg_amcheck

- `bt_index_check(index, heapallindexed, checkunique)` (`checkunique` since 17) takes `AccessShareLock` and is the routine production check;
  `bt_index_parent_check(...)` takes `ShareLock` (blocks writes) and cannot run on a hot standby.
- `verify_heapam(relation, on_error_stop, check_toast, skip, startblock, endblock)` returns problems as rows;
  `gin_index_check(index)` (since 18).
- amcheck proves corruption, never its absence, and there is no general repair; `REINDEX` may not help.
  `pg_amcheck` runs the checks across a cluster (`--heapallindexed`, `--parent-check`, `--jobs`, `--install-missing`).

## tablefunc

- `crosstab(source_sql)` needs an output column list in the caller and `ORDER BY 1,2` in the source;
  `crosstab(source_sql, category_sql)` pivots to fixed categories and tolerates missing ones with NULLs.

```sql
SELECT * FROM crosstab(
	'SELECT s.region, s.quarter, s.total FROM sales.quarterly AS s ORDER BY 1, 2',
	'SELECT q FROM generate_series(1, 4) AS q ORDER BY 1'
) AS ct (region TEXT, q1 NUMERIC, q2 NUMERIC, q3 NUMERIC, q4 NUMERIC);
```

- `connectby(...)` walks a parent-child table (slow without an index on the parent key); `normal_rand(n, mean, stddev)`.
  For recursive trees prefer `WITH RECURSIVE`; psql has `\crosstabview`.

## ltree

- Types `ltree`, `lquery`, `ltxtquery`; operators `@>`, `<@`, `~`, `?`, `@`, `||`; functions `subpath`, `nlevel`, `lca`,
  `index`. Labels are alphanumerics, `_` and `-`, up to 1000 characters; a path holds up to 65535 labels.
- Indexes: B-tree and hash for equality, GiST `gist_ltree_ops` (`siglen`) for `@>`, `<@`, `~`, `?`; `gist__ltree_ops`
  for `ltree[]`. The docs list no GIN opclass.

## cube and earthdistance

- `cube` stores up to 100 dimensions as 64-bit floats; GiST serves `&&`, `@>`, `<@` and KNN ordering by `<->`.
- `earthdistance`: `ll_to_earth(lat, lon)` (latitude first), `earth_distance(a, b)` in metres, `earth_box(earth, radius)`
  for an indexed `@>` prefilter, plus the point operator `<@>` in statute miles. The box includes points beyond the
  radius, so recheck with `earth_distance`. For accuracy or projections use PostGIS
  ([postgis.md](../libs/postgis/postgis.md)).

## intarray

- Works on null-free `integer[]`; adds `&&`, `@>`, `<@`, `@@` (query_int), `+`, `-`, `|`, `&`, and functions `sort`,
  `uniq`, `idx`, `subarray`, `icount`.
- Opclasses: `gist__int_ops` (default), `gist__intbig_ops` (`siglen`; large or many-distinct sets), `gin__int_ops`
  (non-default). A NULL element raises an error. See [indexes.md](../schema/indexes.md) for array indexing in core.

## fuzzystrmatch

- `levenshtein(a, b [, ins, del, sub])` (inputs up to 255 characters), `levenshtein_less_equal(a, b, max_d)`,
  `soundex`, `difference` (0 to 4), `metaphone`, `dmetaphone`, `daitch_mokotoff` (returns `text[]`; match with `&&`).
- The docs warn that `soundex`, `metaphone` and `dmetaphone` do not work well with multibyte encodings such as UTF-8.
- 19 release note: "dmetaphone() and dmetaphone_alt() now upper-case their input using the database's default
  collation rather than always using libc, and soundex(), metaphone(), and difference() now treat only ASCII letters as
  letters". Results can differ from 18.

## pg_walinspect

- `pg_get_wal_record_info(lsn)`, `pg_get_wal_records_info(start_lsn, end_lsn)`, `pg_get_wal_stats(start_lsn, end_lsn
  [, per_record])`, `pg_get_wal_block_info(start_lsn, end_lsn [, show_data])`.
- Restricted to superusers and `pg_read_server_files`. `end_lsn` may be in the future; `FFFFFFFF/FFFFFFFF` means the
  current LSN. It reads the server's current timeline.

## uuid-ossp

- `uuid_generate_v1()`, `v1mc()`, `v3(ns, name)`, `v4()`, `v5(ns, name)` and `uuid_ns_dns()`, `uuid_ns_url()`,
  `uuid_ns_oid()`, `uuid_ns_x500()`, `uuid_nil()`. v1 exposes the MAC address and time; prefer `v5` over `v3`.
- The extension name has a hyphen: `CREATE EXTENSION "uuid-ossp"`. The docs say it is needed only for needs beyond core.
- Use core instead: `gen_random_uuid()` (13) or `uuidv4()` (since 18) for random keys, `uuidv7()` (since 18) for
  time-ordered keys. The skill default for UUID keys before 18 is `uuid_generate_v4()`; `gen_random_uuid()` is the
  dependency-free equivalent. Namespace-based v3 and v5 still need this module.

## Sources

- https://www.postgresql.org/docs/current/contrib.html
- https://www.postgresql.org/docs/current/sql-createextension.html
- https://www.postgresql.org/docs/current/sql-alterextension.html
- https://www.postgresql.org/docs/current/view-pg-available-extensions.html
- https://www.postgresql.org/docs/current/pgcrypto.html
- https://www.postgresql.org/docs/current/pgtrgm.html
- https://www.postgresql.org/docs/current/unaccent.html
- https://www.postgresql.org/docs/current/citext.html
- https://www.postgresql.org/docs/current/hstore.html
- https://www.postgresql.org/docs/current/btree-gin.html
- https://www.postgresql.org/docs/current/btree-gist.html
- https://www.postgresql.org/docs/current/pgstatstatements.html
- https://www.postgresql.org/docs/current/auto-explain.html
- https://www.postgresql.org/docs/current/postgres-fdw.html
- https://www.postgresql.org/docs/current/dblink.html
- https://www.postgresql.org/docs/current/pgstattuple.html
- https://www.postgresql.org/docs/current/pgbuffercache.html
- https://www.postgresql.org/docs/current/pgprewarm.html
- https://www.postgresql.org/docs/current/amcheck.html
- https://www.postgresql.org/docs/current/app-pgamcheck.html
- https://www.postgresql.org/docs/current/tablefunc.html
- https://www.postgresql.org/docs/current/ltree.html
- https://www.postgresql.org/docs/current/cube.html
- https://www.postgresql.org/docs/current/earthdistance.html
- https://www.postgresql.org/docs/current/intarray.html
- https://www.postgresql.org/docs/current/intagg.html
- https://www.postgresql.org/docs/current/fuzzystrmatch.html
- https://www.postgresql.org/docs/current/pgwalinspect.html
- https://www.postgresql.org/docs/current/uuid-ossp.html
- https://www.postgresql.org/docs/current/contrib-spi.html
- https://www.postgresql.org/docs/release/13.0/
- https://www.postgresql.org/docs/release/18.0/
- https://www.postgresql.org/docs/release/19.0/
- https://github.com/postgres/postgres/blob/master/contrib/unaccent/unaccent--1.1.sql

Verified against PostgreSQL 19.0 on 2026-12-06.
