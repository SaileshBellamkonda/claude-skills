# OWASP guidance applied to PostgreSQL

How the OWASP Top 10:2025 and the OWASP cheat sheets (SQL injection, query parameterization, database security, password
storage) translate into PostgreSQL controls; open it when writing dynamic SQL, secrets handling, logging or a security
review.

Applies to: PostgreSQL 15 to 19 (current to 19.0)

## Contents

- [Category map](#category-map)
- [Bind parameters](#bind-parameters)
- [Dynamic SQL in PL/pgSQL](#dynamic-sql-in-plpgsql)
- [Identifier allow-lists](#identifier-allow-lists)
- [Least privilege and definer routines](#least-privilege-and-definer-routines)
- [Passwords and secrets](#passwords-and-secrets)
- [Encryption in transit and authentication](#encryption-in-transit-and-authentication)
- [Logging and audit](#logging-and-audit)
- [Metadata, keys and enumeration](#metadata-keys-and-enumeration)
- [Sources](#sources)

## Category map

OWASP Top 10:2025 (released; ids and names as published). Injection moved to A05 in this edition.

| OWASP category | PostgreSQL control | Reference |
|---|---|---|
| A01:2025 Broken Access Control | `REVOKE ... FROM PUBLIC`, per-role grants, RLS (`ENABLE` + `FORCE`), `security_invoker` views, ownership checks inside routines | [roles-privileges.md](roles-privileges.md) |
| A02:2025 Security Misconfiguration | no `trust` over TCP, `listen_addresses`, `CREATE` on `public` revoked (default since 15), default `PUBLIC` `EXECUTE` on functions, no superuser for apps | [auth-connections.md](auth-connections.md) |
| A03:2025 Software Supply Chain Failures | install extensions from official packages, review third-party extensions before `CREATE EXTENSION`, pin versions in migrations | [contrib-modules.md](../extensions/contrib-modules.md) |
| A04:2025 Cryptographic Failures | `sslmode=verify-full`, SCRAM, Argon2id or bcrypt for app passwords, `pgcrypto` only when hashing must be in the database | [Passwords and secrets](#passwords-and-secrets) |
| A05:2025 Injection | bind parameters, `format('%I', ...)` / `%L`, `EXECUTE ... USING`, allow-lists | [Bind parameters](#bind-parameters) |
| A06:2025 Insecure Design | API routines instead of table grants, constraints as invariants, least-privilege role split | [routines.md](../conventions/routines.md) |
| A07:2025 Authentication Failures | `scram-sha-256`, `VALID UNTIL`, `password_expiration_warning_threshold` (since 19), no shared logins | [auth-connections.md](auth-connections.md) |
| A08:2025 Software or Data Integrity Failures | `CHECK`/FK constraints, audit columns, `pgaudit`, data checksums, reviewed migrations | [audit-and-access.md](../conventions/audit-and-access.md) |
| A09:2025 Security Logging and Alerting Failures | `log_connections`, `log_disconnections`, `pgaudit`, careful `log_statement` | [Logging and audit](#logging-and-audit) |
| A10:2025 Mishandling of Exceptional Conditions | `RAISE EXCEPTION ... USING ERRCODE`, fail closed, never swallow errors in authorization paths | [language.md](../plpgsql/language.md) |

## Bind parameters

OWASP: parameterized queries are the primary defense; manual escaping is "strongly discouraged"; validation is additional.

- Drivers must send values separately from SQL text (extended protocol, `$1`, `$2`). libpq `PQexecParams` accepts one
  SQL command per call, which is an extra injection barrier; `PQexec` accepts several.
- The OWASP parameterization sheet notes that parameterization must happen server-side: a client library that
  interpolates strings before sending is not parameterizing. Check the driver mode (see
  [client-drivers.md](../libs/drivers/client-drivers.md)).
- Parameters carry data values only. They cannot stand for table names, column names, `ASC`/`DESC` or other keywords.
- Binding arguments of a routine call protects the call, not dynamic SQL built inside the routine.

## Dynamic SQL in PL/pgSQL

Never concatenate input with `||`. Use `format()` with `%I` for identifiers and `%L` for literals, and pass values with
`USING`.

| Pattern | Verdict |
|---|---|
| `EXECUTE 'SELECT ... WHERE name = ' \|\| p_name` | injectable |
| `EXECUTE format('SELECT ... WHERE name = %L', p_name)` | safe, but values lose their type; prefer `USING` |
| `EXECUTE format('SELECT ... FROM %I.%I WHERE id = $1', v_schema, v_table) USING p_id` | preferred: identifiers quoted, value bound |
| `quote_literal(NULL)` inside concatenation | returns `NULL` and nulls the whole string; use `quote_nullable` or `%L` |
| `$$ ... $$` around a value | breaks if the value contains `$$`; dollar quoting is for fixed text only |

- `%I` quotes only when needed and raises an error on `NULL`; `%L` renders `NULL` as an unquoted `NULL`.
- `USING` parameters work only in optimizable commands (`SELECT`, `INSERT`, `UPDATE`, `DELETE`, `MERGE`). Utility
  statements (`CREATE`, `ALTER`, `GRANT`) need values inserted as text with `%L`.
- `%I` stops injection but does not authorize: a caller who may pass any table name can still read any table the
  definer role can read. Allow-list identifiers first.

## Identifier allow-lists

OWASP: map the user's choice to a small set of application-owned values and reject everything else; map the sort
direction to the literals `ASC` or `DESC`.

```sql
CREATE OR REPLACE FUNCTION sales.fn_list_orders(p_sort TEXT, p_dir TEXT, p_limit INTEGER)
RETURNS SETOF sales.orders
LANGUAGE plpgsql
STABLE
SECURITY DEFINER
SET search_path = sales, pg_temp
AS $BODY$
DECLARE
	v_col TEXT;
	v_dir TEXT;
BEGIN
	v_col := CASE p_sort
		WHEN 'created_at' THEN 'created_at'
		WHEN 'total' THEN 'total'
		ELSE NULL
	END;
	IF v_col IS NULL THEN
		RAISE EXCEPTION 'unsupported sort key: %', p_sort USING ERRCODE = '22023';
	END IF;
	v_dir := CASE lower(p_dir) WHEN 'desc' THEN 'DESC' ELSE 'ASC' END;
	RETURN QUERY EXECUTE format('SELECT * FROM sales.orders ORDER BY %I %s LIMIT $1', v_col, v_dir)
		USING p_limit;
END;
$BODY$;

ALTER FUNCTION sales.fn_list_orders(TEXT, TEXT, INTEGER) OWNER TO contoso_owner;
REVOKE ALL ON FUNCTION sales.fn_list_orders(TEXT, TEXT, INTEGER) FROM PUBLIC;
GRANT EXECUTE ON FUNCTION sales.fn_list_orders(TEXT, TEXT, INTEGER) TO contoso_app;
```

When the set of names is data (tables chosen at runtime), validate against the catalog with `to_regclass()` and a schema
allow-list, not against user text. See [catalogs-views.md](../builtins/catalogs-views.md).

## Least privilege and definer routines

OWASP: no DBA or admin rights for application accounts; "rarely, if ever, grant create or delete access"; one database
account per application; views to limit columns and rows; the application account must not own the database objects.

| Rule | PostgreSQL form |
|---|---|
| Owner never logs in | `CREATE ROLE contoso_owner NOLOGIN;` owns tables and routines |
| App role gets routines only | `GRANT EXECUTE ON FUNCTION ... TO contoso_app`; no table `INSERT`/`UPDATE`/`DELETE` grants |
| No `GRANT ALL` | grant the exact privilege per object; `ALL` on a schema or table drifts as objects are added |
| Close the `PUBLIC` default | `REVOKE ALL ON FUNCTION ... FROM PUBLIC` in the same script that creates the function |
| Definer routines are hardened | `SECURITY DEFINER SET search_path = <schema>, pg_temp`; the `pg_temp` entry last |
| One account per environment | separate roles for dev, test and production; never reuse a production password |

`SECURITY DEFINER` without a pinned `search_path` is the CVE-2018-1058 class of bug: an attacker who can create objects
in a schema earlier on the path (or in `pg_temp`) shadows what the routine calls. Pin the path, qualify every object, and
revoke `PUBLIC` execute. Full checklist: [roles-privileges.md](roles-privileges.md#security-definer-checklist).

Row level security is defense in depth, not the first line: it filters rows but does not stop a role with table
privileges from calling anything else. Owners and `BYPASSRLS` roles skip it; see
[roles-privileges.md](roles-privileges.md#row-level-security).

## Passwords and secrets

Preferred place to hash: the application, with Argon2id. OWASP order: Argon2id, then scrypt, then bcrypt (legacy), then
PBKDF2 (FIPS-140 only).

| Algorithm | OWASP minimum |
|---|---|
| Argon2id | `m=19456` KiB (19 MiB), `t=2`, `p=1` |
| scrypt | `N=2^17`, `r=8`, `p=1` |
| bcrypt | work factor 10 or more; 72-byte password limit, so reject or handle longer input |
| PBKDF2 | HMAC-SHA256 with 600,000 iterations |

Use `pgcrypto` only when hashing must happen in the database:

```sql
CREATE EXTENSION IF NOT EXISTS pgcrypto;

-- store (assumes a sales.accounts table with a pw_hash column)
UPDATE sales.accounts SET pw_hash = crypt(p_password, gen_salt('bf', 12)) WHERE id = p_id;

-- verify (salt and cost are read back from the stored hash)
SELECT a.pw_hash = crypt(p_password, a.pw_hash) AS ok FROM sales.accounts a WHERE a.id = p_id;
```

- `gen_salt('bf', n)`: cost 4 to 31, default 6, which is low; use 10 or more. `bf` truncates at 72 bytes.
  `sha256crypt` and `sha512crypt` (since 18) have no length limit; their default of 5000 rounds is documented as too low.
- `md5`, `des` and `xdes` salts are legacy; do not use them for new data.
- The plaintext reaches the server and can land in logs when `log_statement` or `log_min_duration_statement` records
  bound values. Connect over TLS, set `log_parameter_max_length = 0`, and never pass a password in a
  `CREATE ROLE`/`ALTER ROLE` statement from a logged script (the docs say it is sent in cleartext and may be logged);
  use `\password` in psql.
- A pepper (secret outside the database, for example in a vault) is defense in depth on top of the salt, not a
  replacement for it. Store the algorithm and parameters with each hash so they can be upgraded at next login.
- Role passwords are separate: keep `password_encryption = scram-sha-256` (the default). See
  [auth-connections.md](auth-connections.md).
- Do not keep secrets (API keys, tokens) in plain columns when the application can hold them in a vault; if they must
  be stored, encrypt in the application, and never log the column through `RAISE NOTICE` or audit triggers.

## Encryption in transit and authentication

OWASP: allow encrypted connections only, TLS 1.2 or later, clients verify the server certificate.

- Client: `sslmode=verify-full` (verifies chain and host name; `require` encrypts but does not protect against a man in
  the middle). Details and the settings table: [auth-connections.md](auth-connections.md).
- Server: `hostssl` lines in `pg_hba.conf`, `ssl = on`, `ssl_min_protocol_version = 'TLSv1.2'` (the default).
- Authentication: `scram-sha-256`; MD5 is deprecated (since 18).
- Encryption at rest is a storage or filesystem concern: PostgreSQL has no built-in transparent data encryption.

## Logging and audit

| Setting | Guidance |
|---|---|
| `log_connections`, `log_disconnections` | on for production; failed authentication is always logged |
| `log_statement` | `none` (default), `ddl`, `mod`, `all`; the docs warn that logged statements may contain plaintext passwords |
| `log_parameter_max_length` | default `-1` logs bound values in full; set to `0` to keep values out of statement logs |
| `log_parameter_max_length_on_error` | default `0`: bound values are left out of error messages; keep it |
| `log_min_error_statement` | default `ERROR`; failing statements are logged with their text |
| `log_line_prefix` | include user, database, application and session (`%m [%p] %q%u@%d/%a `) so entries are attributable |

- `log_statement = all` records `INSERT`s that carry personal data and hashes; prefer `pgaudit` object or role auditing
  for scoped, structured records: [pgaudit.md](../libs/pgaudit/pgaudit.md).
- Log files default to mode `0600`; keep them restricted and ship them to a store the database admins cannot edit.
- Row-level audit columns and the `app.user` identity pattern: [audit-and-access.md](../conventions/audit-and-access.md).
- OWASP A09 is also about alerting: route failed-login and privilege-change log lines to a monitor, not only to disk.

## Metadata, keys and enumeration

- `COMMENT ON` text is visible to every user connected to the database (comments on roles, databases and tablespaces to
  every user of the cluster). Never put passwords, tokens or customer data in a comment.
- Sequential integer keys leak counts and invite enumeration. `uuidv7()` (since 18) and `uuid_generate_v4()` keys are
  not guessable in bulk, but v7 embeds a creation timestamp. Unguessable keys are not an access control: every
  routine that takes an id must still check that the caller may see that row (broken object-level access is A01).
- Error text: `RAISE EXCEPTION` messages reach the client; do not include other tenants' values, SQL text or secrets.

## Sources

- https://owasp.org/Top10/2025/
- https://top10.owasp.org/2025
- https://cheatsheetseries.owasp.org/cheatsheets/SQL_Injection_Prevention_Cheat_Sheet.html
- https://cheatsheetseries.owasp.org/cheatsheets/Query_Parameterization_Cheat_Sheet.html
- https://cheatsheetseries.owasp.org/cheatsheets/Database_Security_Cheat_Sheet.html
- https://cheatsheetseries.owasp.org/cheatsheets/Password_Storage_Cheat_Sheet.html
- https://www.postgresql.org/docs/current/plpgsql-statements.html
- https://www.postgresql.org/docs/current/functions-string.html
- https://www.postgresql.org/docs/current/libpq-exec.html
- https://www.postgresql.org/docs/current/sql-createfunction.html
- https://www.postgresql.org/docs/current/ddl-schemas.html
- https://www.postgresql.org/docs/current/pgcrypto.html
- https://www.postgresql.org/docs/current/runtime-config-logging.html
- https://www.postgresql.org/docs/current/sql-comment.html
- https://www.postgresql.org/docs/current/sql-createrole.html
- https://www.postgresql.org/docs/release/18.0/
- https://www.postgresql.org/docs/release/19.0/

Verified against PostgreSQL 19.0 on 2026-12-06.
