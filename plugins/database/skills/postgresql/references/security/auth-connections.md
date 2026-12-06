# Authentication, TLS and connection settings

`pg_hba.conf`, password methods, OAuth, TLS and libpq connection parameters, and the server settings that bound
connections; open it when configuring access, hardening a connection string or planning the move off MD5.

Applies to: PostgreSQL 15 to 19 (current to 19.0)

## Contents

- [pg_hba.conf](#pg_hbaconf)
- [Password methods](#password-methods)
- [OAuth](#oauth)
- [TLS](#tls)
- [Client connection string](#client-connection-string)
- [Connection and session limits](#connection-and-session-limits)
- [Version changes](#version-changes)
- [Sources](#sources)

## pg_hba.conf

Records are matched top to bottom on connection type, address, database and user; the first match decides and there is no
fall-through. No match means the connection is denied.

```
# TYPE      DATABASE  USER         ADDRESS         METHOD
local       all       postgres                     peer
hostnossl   all       all          0.0.0.0/0       reject
hostssl     contoso   contoso_app  10.20.0.0/24    scram-sha-256
host        all       all          0.0.0.0/0       reject
```

| Type | Matches |
|---|---|
| `local` | Unix-domain socket |
| `host` | TCP, with or without TLS or GSS encryption |
| `hostssl` / `hostnossl` | TCP with / without TLS (a `hostssl` line is ignored with a warning when `ssl = off`) |
| `hostgssenc` / `hostnogssenc` | TCP with / without GSSAPI encryption |

| Method | Notes |
|---|---|
| `scram-sha-256` | the default choice; RFC 7677; needs a client library that supports it |
| `md5` | deprecated (since 18), to be removed in a future release; warns (see [Version changes](#version-changes)) |
| `password` | cleartext on the wire; only inside TLS, and avoid |
| `peer` / `ident` | OS user for local sockets / ident server |
| `cert` | client certificate; `clientname=CN\|DN` |
| `gss`, `sspi`, `ldap`, `pam`, `bsd` | external systems |
| `oauth` (since 18) | bearer tokens, see [OAuth](#oauth) |
| `reject` | explicit deny; use as the closing catch-all |
| `radius` | removed in 19 |
| `trust` | no authentication |

- Never `trust` over TCP, never `host ... 0.0.0.0/0` without a method that authenticates, and keep `local ... trust` out of
  production. Default-deny with a final `reject` line.
- `clientcert=verify-ca|verify-full` on `hostssl` lines requires a client certificate in addition to the method.
- Include files (since 16): `include`, `include_if_exists`, `include_dir` (files ending `.conf`, C-locale name order).
  Database and user fields accept a leading slash for a regular expression (since 16).
- After editing: query `pg_hba_file_rules` and look for non-null `error` values, then `SELECT pg_reload_conf();` and read
  the server log to confirm the new rules were loaded.
- Order from specific to general. A broad `host all all` line above a restricting `hostssl` line wins.

## Password methods

- `password_encryption` defaults to `scram-sha-256` (default since 14); the other value is `md5`. `scram_iterations`
  (since 16, default 4096) sets the SCRAM cost for new hashes.
- A stored SCRAM verifier works with the `scram-sha-256` and `password` methods; a stored MD5 verifier works only with
  `md5` and `password`. An `md5` line with a SCRAM verifier switches to SCRAM automatically, so migrate in this order:
  set `password_encryption = scram-sha-256`, re-set every role's password, then change `md5` lines to `scram-sha-256`.
- Find old verifiers as a superuser: `SELECT rolname FROM pg_authid WHERE rolpassword LIKE 'md5%';`
- Set passwords with `\password` (psql hashes client side) or `PQchangePassword()` (libpq, since 17); a `PASSWORD 'text'`
  literal is sent in cleartext and can be logged.
- `VALID UNTIL 'timestamp'` expires the password only; non-password methods ignore it. `password_expiration_warning_threshold`
  (since 19, default 7 days) warns at login when the password is near expiry.
- `CREATE ROLE ... PASSWORD ''` stores a null password; no password means password authentication always fails.

## OAuth

Since 18. PostgreSQL validates bearer tokens; it is not an authorization server and ships no validator.

- Server: a validator library listed in `oauth_validator_libraries` (postgresql.conf only; empty refuses OAuth logins; with
  several libraries each `oauth` line needs `validator`). Client-side OAuth support in libpq needs a build with libcurl
  (`--with-libcurl`).
- `pg_hba.conf` options: `issuer` (HTTPS, required), `scope` (required), `validator`, `validator.<option>`, `map`,
  `delegate_ident_mapping=1` (incompatible with `map`). Validators may register custom hba options (since 19).
- libpq: `oauth_issuer` (must exactly match the server's `issuer`), `oauth_client_id`, `oauth_client_secret`,
  `oauth_scope`, `oauth_ca_file` (since 19).
- Bearer tokens travel in the clear unless TLS is on: use `hostssl` lines only.

## TLS

| Setting (server) | Default | Note |
|---|---|---|
| `ssl` | `off` | turn on and provide `ssl_cert_file`, `ssl_key_file` |
| `ssl_min_protocol_version` | `TLSv1.2` | keep |
| `ssl_ciphers` | `HIGH:MEDIUM:+3DES:!aNULL` | TLS 1.2 and below only |
| `ssl_tls13_ciphers` | | TLS 1.3 suites, colon separated (since 18) |
| `ssl_groups` | `X25519:prime256v1` | renamed from `ssl_ecdh_curve` in 18; the old name still works |
| `ssl_prefer_server_ciphers` | `on` | |
| `ssl_sni` | `off` | host-name based certificate selection through `pg_hosts.conf` (since 19) |

| libpq `sslmode` | Eavesdropping | Man in the middle |
|---|---|---|
| `disable` | no | no |
| `allow`, `prefer` (default) | maybe | no |
| `require` | protected | no |
| `verify-ca` | protected | depends on CA policy |
| `verify-full` | protected | protected |

- Always `sslmode=verify-full`. The default `prefer` is "not recommended in secure deployments".
- `sslrootcert=system` (since 16) uses the operating system trust store and makes the default `sslmode` `verify-full`.
- `sslnegotiation=direct` (since 17) starts TLS immediately (no negotiation round trip); requires ALPN, `sslmode=require` or
  higher and a 17+ server. Default is `postgres`.
- `channel_binding=require` (needs SCRAM over TLS) stops a relay of the authentication exchange; default `prefer`.
- `sslcertmode` (`disable`, `allow`, `require`) controls client certificates; `sslkeylogfile` (since 18) dumps TLS key
  material for debugging and must not be set in production.
- Client key files must be mode `0600`.
- Verify an established session with `SELECT ssl, version, cipher FROM pg_stat_ssl WHERE pid = pg_backend_pid();`

## Client connection string

```
postgresql://contoso_app@db.contoso.example:5432/contoso?sslmode=verify-full&sslrootcert=system&require_auth=scram-sha-256&channel_binding=require&connect_timeout=5
```

- `require_auth` (since 16): comma list of acceptable methods; the server must use exactly one of them, so a hostile
  server cannot downgrade to `password`. Values: `password`, `md5`, `gss`, `sspi`, `scram-sha-256`, `oauth`, `none`.
  A `!` prefix negates (`!password,!md5`, and `none` can be negated); negated and plain forms cannot be mixed.
- `connect_timeout` (seconds) applies per host; unset waits indefinitely. Always set it.
- `target_session_attrs` (`any`, `read-write`, `read-only`, `primary`, `standby`, `prefer-standby`) with several hosts;
  `load_balance_hosts=random` spreads connections.
- `min_protocol_version` / `max_protocol_version` select the wire protocol version (since 18); leave defaults.
- Keep passwords out of connection strings and logs: `PGPASSFILE`, a secret store or `PGPASSWORD` from a secure channel.

## Connection and session limits

| Setting | Default | Guidance |
|---|---|---|
| `listen_addresses` | `localhost` | widen only to the interfaces that need it, behind a firewall |
| `max_connections` | 100 (initdb detection) | size to the pooler, not to the number of clients; see [pgbouncer.md](../libs/pgbouncer/pgbouncer.md) |
| `superuser_reserved_connections` | 3 | slots for superusers |
| `reserved_connections` (since 16) | 0 | slots for members of `pg_use_reserved_connections` (monitoring, break-glass) |
| `ALTER ROLE ... CONNECTION LIMIT n` | -1 | per-role cap; the app role gets a finite limit |
| `authentication_timeout` | `1min` | |
| `idle_session_timeout` | `0` (off) | closes idle sessions outside a transaction; the docs warn about pooler sessions |
| `idle_in_transaction_session_timeout` | `0` (off) | closes sessions stuck in a transaction; they hold locks and bloat tables |
| `transaction_timeout` (since 17) | `0` (off) | caps total transaction time; a value at or below the other timeouts makes them moot |
| `statement_timeout` | `0` (off) | per statement; set per role: `ALTER ROLE contoso_app SET statement_timeout = '30s'` |
| `lock_timeout` | `0` (off) | per lock wait; at or above a nonzero `statement_timeout` it is pointless |
| `client_connection_check_interval` | `0` (off) | polls the client socket during long queries so abandoned clients stop the query |
| `tcp_keepalives_idle`, `_interval`, `_count` | `0` (OS default) | detect dead peers |
| `scram_iterations` (since 16) | 4096 | SCRAM cost for new hashes |

- Per-role and per-database timeouts: `ALTER ROLE ... SET`, `ALTER DATABASE ... SET`. `SET ROLE` does not re-apply a role's
  settings; they apply at login.
- Tune timeouts in layers: the pooler's own timeouts first, then server settings as a backstop.
- A low `max_connections` plus `reserved_connections` keeps an operator able to connect during a connection storm.

## Version changes

| Item | Release |
|---|---|
| `GRANT`-style membership options, `require_auth`, `sslrootcert=system`, `reserved_connections`, `scram_iterations`, `include` in `pg_hba.conf` | 16 |
| `sslnegotiation=direct`, `transaction_timeout`, `PQchangePassword()` | 17 |
| MD5 deprecated: `CREATE ROLE`/`ALTER ROLE` warn when setting an MD5 password, `md5_password_warnings` (default `on`) turns warnings off | 18 |
| OAuth (`oauth` method, `oauth_validator_libraries`), `ssl_groups`, `ssl_tls13_ciphers`, `sslkeylogfile`, protocol version parameters | 18 |
| Warning after successful MD5 authentication; RADIUS removed (it supported only UDP, "unfixably insecure") | 19 |
| `password_expiration_warning_threshold`, `ssl_sni` with `pg_hosts.conf`, `oauth_ca_file`, validator-defined hba options | 19 |

Plan around the MD5 removal now: new roles get SCRAM verifiers by default, and clients that cannot do SCRAM must be
upgraded.

## Sources

- https://www.postgresql.org/docs/current/auth-pg-hba-conf.html
- https://www.postgresql.org/docs/current/auth-password.html
- https://www.postgresql.org/docs/current/auth-oauth.html
- https://www.postgresql.org/docs/current/runtime-config-connection.html
- https://www.postgresql.org/docs/current/runtime-config-client.html
- https://www.postgresql.org/docs/current/libpq-ssl.html
- https://www.postgresql.org/docs/current/libpq-connect.html
- https://www.postgresql.org/docs/current/sql-createrole.html
- https://www.postgresql.org/docs/release/16.0/
- https://www.postgresql.org/docs/release/17.0/
- https://www.postgresql.org/docs/release/18.0/
- https://www.postgresql.org/docs/release/19.0/

Verified against PostgreSQL 19.0 on 2026-12-06.
