# pgaudit

Statement and object audit logging with the pgaudit extension: which release matches which PostgreSQL major, session versus object logging, the log classes, and what the log does and does not guarantee.

Applies to: pgaudit 19.0 on PostgreSQL 15 to 19

## Contents

- [What it is and when to choose it](#what-it-is-and-when-to-choose-it)
- [Version per PostgreSQL major](#version-per-postgresql-major)
- [Install and enable](#install-and-enable)
- [Log classes](#log-classes)
- [Settings](#settings)
- [Session audit logging](#session-audit-logging)
- [Object audit logging](#object-audit-logging)
- [Log line format](#log-line-format)
- [Secrets and parameters](#secrets-and-parameters)
- [Gotchas](#gotchas)
- [Relation to row-level audit columns](#relation-to-row-level-audit-columns)
- [Sources](#sources)

## What it is and when to choose it

pgaudit writes audit entries to the normal server log, one entry per statement (session mode) or per relation touched by a
granted privilege (object mode). Unlike `log_statement = 'all'`, it records what was executed, including statements run
inside functions and `DO` blocks (dynamic DDL), with the command, object type and schema-qualified object name.

Choose it when a compliance rule asks who ran which statement against which object. It does not replace audit columns:
see [Relation to row-level audit columns](#relation-to-row-level-audit-columns).

## Version per PostgreSQL major

One release line per PostgreSQL major; each major has its own stable branch. Use the line that matches the server.

| PostgreSQL | pgaudit line | Latest on 2026-12-06 |
|---|---|---|
| 19 | 19.x | 19.0 (2026-11-17) |
| 18 | 18.x | 18.1 |
| 17 | 17.x | 17.2 |
| 16 | 16.x | 16.2 |
| 15 | 1.7.x | 1.7.2 |
| 14 (end of life) | 1.6.x | 1.6.4 |

The 1.x numbering ended with PostgreSQL 15; from 16 the pgaudit major equals the PostgreSQL major. The README states
support for PostgreSQL 14 and later; this skill covers 15 to 19. Package and branch names follow the same major
(a source build checks out the stable branch for the server's major).

## Install and enable

1. Install the package for the server major (or build with PGXS against the matching stable branch).
2. Add `pgaudit` to `shared_preload_libraries` and restart. Without it the library errors at load and nothing is logged.
3. Create the extension in each database to be audited, before setting `pgaudit.log`. Its event triggers supply the
   object type and name for DDL entries; without it DDL entries lack them.
4. To drop and recreate the extension, set `pgaudit.log` to `none` first or the drop raises an error.

```sql
-- postgresql.conf
-- shared_preload_libraries = 'pgaudit'

CREATE EXTENSION pgaudit;

ALTER DATABASE contoso_sales SET pgaudit.log = 'ddl, role, write';
ALTER ROLE contoso_app SET pgaudit.log = 'read, write';
```

Only superusers can change pgaudit settings. They can be set globally (`postgresql.conf`, `ALTER SYSTEM`), per database
(`ALTER DATABASE ... SET`) or per role (`ALTER ROLE ... SET`). Role settings are not inherited through role membership,
and `SET ROLE` does not change them.

## Log classes

`pgaudit.log` takes a comma-separated list; prefix a class with `-` to subtract it. Default `none`.

| Class | Logs |
|---|---|
| `read` | `SELECT` and `COPY` when the source is a relation or a query |
| `write` | `INSERT`, `UPDATE`, `DELETE`, `TRUNCATE`, and `COPY` when the destination is a relation |
| `function` | function calls and `DO` blocks |
| `role` | `GRANT`, `REVOKE`, `CREATE/ALTER/DROP ROLE` |
| `ddl` | all DDL not in `role` |
| `misc` | `DISCARD`, `FETCH`, `CHECKPOINT`, `VACUUM`, `SET` and similar |
| `misc_set` | miscellaneous `SET` commands such as `SET ROLE` |
| `all` | everything above |

```sql
SET pgaudit.log = 'all, -misc';      -- everything except the misc class
SET pgaudit.log = 'write, ddl';
```

Starting point for most systems: `ddl, role, write` (plus `read` only for tables that need it, through object logging).

## Settings

| Setting | Default | Effect |
|---|---|---|
| `pgaudit.log` | `none` | classes for session logging |
| `pgaudit.log_catalog` | `on` | also log statements whose relations are all in `pg_catalog`; turn off to cut psql and GUI-client noise |
| `pgaudit.log_client` | `off` | send entries to the client too; debugging only |
| `pgaudit.log_level` | `log` | severity of entries; `ERROR`, `FATAL`, `PANIC` not allowed; only honoured when `log_client` is on |
| `pgaudit.log_parameter` | `off` | append bind parameters as CSV after the statement text |
| `pgaudit.log_parameter_max_size` | `0` | bytes; longer values become a suppressed marker; 0 = no limit (pgaudit 16.0+) |
| `pgaudit.log_relation` | `off` | one entry per relation referenced by a `SELECT` or DML statement |
| `pgaudit.log_rows` | `off` | add rows retrieved or affected after the parameter field |
| `pgaudit.log_statement` | `on` | include statement text and parameters; off gives shorter entries |
| `pgaudit.log_statement_once` | `off` | print text and parameters only in the first entry of a statement and substatement pair |
| `pgaudit.role` | unset | the role whose privileges drive object logging |

## Session audit logging

Logs every statement of the chosen classes for the sessions the setting applies to.

```sql
SET pgaudit.log = 'read, ddl';

CREATE TABLE sales.account (
	id INTEGER,
	name TEXT,
	secret TEXT
);
INSERT INTO sales.account (id, name, secret) VALUES (1, 'user1', 'HASH1');   -- not logged: write not enabled
SELECT * FROM sales.account;
```

```text
AUDIT: SESSION,1,1,DDL,CREATE TABLE,TABLE,sales.account,CREATE TABLE sales.account (...);,<not logged>
AUDIT: SESSION,2,1,READ,SELECT,,,SELECT * FROM sales.account;,<not logged>
```

## Object audit logging

Finer grained than `read` and `write`: only relations (or columns) on which the audit role holds a privilege are logged,
for `SELECT`, `INSERT`, `UPDATE` and `DELETE` (not `TRUNCATE`). A relation is logged when the `pgaudit.role` role has
the privilege for the command, directly or through inheritance. Session and object logging can run together.

```sql
CREATE ROLE contoso_auditor NOLOGIN;
ALTER SYSTEM SET pgaudit.role = 'contoso_auditor';
SELECT pg_reload_conf();

GRANT SELECT (secret) ON sales.account TO contoso_auditor;      -- log reads of that column only
GRANT UPDATE (name, secret) ON sales.account TO contoso_auditor;
```

```sql
SELECT id, name FROM sales.account;     -- not logged: no grant on those columns
SELECT secret FROM sales.account;       -- logged
UPDATE sales.account SET secret = 'HASH2';   -- logged
```

```text
AUDIT: OBJECT,1,1,READ,SELECT,TABLE,sales.account,SELECT secret FROM sales.account;,<not logged>
AUDIT: OBJECT,2,1,WRITE,UPDATE,TABLE,sales.account,UPDATE sales.account SET secret = 'HASH2';,<not logged>
```

A join over several granted relations yields one entry per relation with the same statement id. New tables are not audited
until the grant is added; plan the grant in the migration that creates the table.

## Log line format

After `AUDIT: `, comma separated:

| Field | Meaning |
|---|---|
| audit type | `SESSION` or `OBJECT` |
| statement id | per-session counter; keeps counting for unlogged statements; several entries can share one id |
| substatement id | sequence inside a statement (for example a function called from a query) |
| class | `READ`, `WRITE`, `DDL`, ... |
| command | `SELECT`, `ALTER TABLE`, ... |
| object type, object name | `TABLE` and `sales.account`; filled for `SELECT`, DML and most DDL |
| statement | the statement as executed |
| parameter | quoted CSV when `pgaudit.log_parameter` is on, `<none>` if none, `<not logged>` when off |

`log_rows` adds a field after the parameter. The output is valid CSV only after stripping `log_line_prefix`.

## Secrets and parameters

- With `pgaudit.log_parameter = on`, every bind value is written to the server log verbatim. Passwords, tokens and personal
  data passed as parameters then sit in log files, log shippers and backups. Leave it off unless a rule requires it.
- If it must be on, set `pgaudit.log_parameter_max_size` to bound the size (pgaudit 16.0+).
- Statement text can contain secrets too (`CREATE ROLE ... PASSWORD '...'`, `ALTER ROLE`). pgaudit 16.0 redacts the password in
  `CREATE/ALTER USER MAPPING`; do not rely on redaction elsewhere. Keep the `role` class off a shared log sink unless it is
  access controlled, or use `pgaudit.log_statement = off` and rely on object name and class only.
- Restrict the log directory and the aggregator to the audit team.

## Gotchas

| Mistake | Fix |
|---|---|
| Expecting a log entry for every committed transaction | Audit logging is best effort and not transactional: a crash or full log destination loses entries, and rolled-back work can still be logged |
| Treating superuser activity as audited | Superusers can change settings and cannot be reliably audited; restrict superuser use and escalate through a tool such as `set_user` |
| Setting `pgaudit.log` before `CREATE EXTENSION` | Create the extension first; DDL entries need its event triggers for object type and name |
| Application role tries to `SET pgaudit.log` to switch auditing off or on | Only superusers change pgaudit settings; set them in a migration run by an admin role |
| Expecting autovacuum or autoanalyze in the log | They are not logged |
| Statements after an error in a transaction | After the transaction is aborted, later statements are not audit logged; they appear as errors in the normal log |
| One statement, several lines | A command such as `CREATE TABLE` with a primary key also logs the index; correlate on the statement id |
| Renamed objects | Entries use the new name, so join audit history on object ids or keep the migration history |
| Huge logs on bulk loads | Use object logging, drop `read`, or scope the setting to the roles that need it; size the log storage first |

## Relation to row-level audit columns

They answer different questions and do not replace each other.

| Need | Tool |
|---|---|
| Who last changed this row, and when | audit columns (`created_by`, `updated_by`, `updated_at`) filled from the identity expression in [audit-and-access.md](../../conventions/audit-and-access.md) |
| Who ran which statement against which object, including reads and DDL | pgaudit |
| History of values | audit table or temporal design, not pgaudit (it logs statement text, not row images) |

The audit columns record the application user (`app.user`, set per transaction). pgaudit records the database session
user and the statement text, so a pooled application login appears as `contoso_app` unless `application_name` or the
statement itself carries the user. Pair them: set `application_name` per connection (see
[client-drivers.md](../drivers/client-drivers.md)) and keep `log_line_prefix` including `%a` so the log shows it.

## Sources

- https://github.com/pgaudit/pgaudit
- https://github.com/pgaudit/pgaudit/releases

Verified against pgaudit 19.0 on 2026-12-06.
