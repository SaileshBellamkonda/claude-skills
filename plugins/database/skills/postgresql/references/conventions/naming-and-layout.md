# Naming and layout

The default house style for `.pgsql` scripts: casing, name prefixes, header blocks, layout and comments, and how a
project overrides each rule. Open it before writing or reviewing any script.

Applies to: PostgreSQL 15 to 19 (current to 19.0)

## Contents

- [Precedence: who decides the style](#precedence-who-decides-the-style)
- [Casing](#casing)
- [Name prefixes](#name-prefixes)
- [Header blocks](#header-blocks)
- [Layout](#layout)
- [COMMENT ON](#comment-on)
- [Overriding the defaults](#overriding-the-defaults)
- [Sources](#sources)

## Precedence: who decides the style

Every rule here is a default. Before writing, look for the project's own rules and apply the first that exists:

1. An explicit instruction from the user in the conversation.
2. Project instruction files: `CLAUDE.md`, `AGENTS.md`, `.claude/rules/*.md` whose `paths` match `*.pgsql` or `*.sql`,
   and any SQL standards document they link to.
3. `.pgsql-lint.json` in the repository (machine-readable; the linter reads it too).
4. The surrounding `.pgsql` files, when they agree with each other.
5. This skill's defaults.

When the result differs from a default, say which source decided it.

## Casing

PostgreSQL folds every unquoted identifier to lower case, so `CORE.USERS`, `core.users` and `Core.Users` are the same
object and the catalog stores `core.users`. A quoted identifier keeps its case and must then be quoted everywhere.

| Element | Default | Example |
|---|---|---|
| SQL keywords, type names | UPPERCASE | `CREATE TABLE IF NOT EXISTS`, `TEXT`, `TIMESTAMPTZ`, `NOT NULL` |
| Keyword-like expressions | UPPERCASE (they are grammar, not functions) | `COALESCE`, `NULLIF`, `GREATEST`, `LEAST`, `CAST`, `EXTRACT`, `EXISTS`, `CURRENT_TIMESTAMP` |
| Identifiers | lower snake_case, never quoted | `sales.orders`, `customer_id`, `pk_orders` |
| Built-in functions | lowercase (they are identifiers) | `now()`, `uuidv7()`, `char_length()`, `jsonb_build_object()` |
| Table aliases | short lowercase | `o`, `c`, `ra` |
| Catalog lookups | lowercase literals, or `to_regclass()` and friends | `to_regclass('sales.orders')` |

- Never compare catalog names with uppercase literals (`nspname = 'CORE'` never matches). Use
  [`to_reg*`](script-structure.md#dependency-verification) or lowercase literals.
- Identifiers are limited to 63 bytes (`NAMEDATALEN - 1`); longer names are silently truncated, so two long index names
  can collide.
- Do not use reserved words as column names (`order`, `user`, `timestamp`, `level` force quoting or confuse readers).

## Name prefixes

| Object | Pattern | Example |
|---|---|---|
| Schema | domain noun | `sales`, `audit` |
| Table | plural noun, snake_case | `orders`, `order_lines` |
| Column | descriptive noun; booleans `is_`/`has_`; times `_at`; actors `_by` | `customer_id`, `is_active`, `created_at` |
| Primary key | `pk_<table>` | `pk_orders` |
| Foreign key | `fk_<table>_<relationship>` | `fk_orders_customer` |
| Unique constraint | `uq_<table>_<columns>` | `uq_customers_email` |
| Check constraint | `chk_<table>_<column_or_rule>` | `chk_orders_total` |
| Exclusion constraint | `ex_<table>_<rule>` | `ex_bookings_room_period` |
| Index | `idx_<table>_<columns>` | `idx_orders_customer_id` |
| Trigger | `tr_<table>_<purpose>` | `tr_orders_audit_columns` |
| Utility function | `verb_noun` | `audit.set_audit_columns()`, `audit.get_actor()` |
| Query function (read API) | `fn_<verb>_<noun>` | `fn_get_order`, `fn_list_customer_orders`, `fn_search_orders` |
| Claim function | `fn_claim_<noun>` | `fn_claim_job` |
| Procedure (write API) | `sp_<verb>_<noun>` | `sp_create_order`, `sp_update_order_status` |
| Parameter | `p_<name>` | `p_customer_id`, `p_include_inactive` |
| Variable | `v_<name>` | `v_primary_keys` |
| Roles | `<product>_owner` (NOLOGIN, owns objects), `<product>_app` (EXECUTE only) | `contoso_owner`, `contoso_app` |

Standard optional parameters keep one name everywhere: `p_include_inactive BOOLEAN DEFAULT FALSE`, `p_after_id` (keyset
cursor), `p_limit INTEGER DEFAULT 50`.

## Header blocks

A file header opens every script; an object header sits directly above every `CREATE` of a schema, table, index,
trigger, type, function or procedure. The banner is `--` followed by 100 `=`.

```sql
-- ====================================================================================================
-- Sales Schema - Customers and orders for MyProduct
-- Purpose:        What this script creates and why.
-- Version:        1.0.0
-- Dependencies:   Scripts, roles and extensions that must exist first
-- Last Updated:   2026-12-06
-- ====================================================================================================
```

```sql
-- ====================================================================================================
-- Table:   sales.orders
-- Purpose: Orders placed by customers.
-- Columns:
--      id           - Primary key (UUID, default uuidv7())
--      customer_id  - Ordering customer (UUID, FK to sales.customers)
-- Constraints:
--      pk_orders           - Primary key on id
--      fk_orders_customer  - customer_id references sales.customers (id), ON DELETE RESTRICT
-- ====================================================================================================
```

Use the same shape with `Function:`, `Procedure:` (plus `Parameters:`, `Returns:`, `Errors:`), `Index:`, `Trigger:`
(plus `Usage:`), `Type:` (plus `Values:`), `Schema:`. An append-only or hot-path table says so in its header and in
`COMMENT ON TABLE` ([audit-and-access.md](audit-and-access.md)).

## Layout

- Tabs for indentation inside table bodies and routine bodies; align column definitions in tab columns.
- One clause keyword per line in long queries (`SELECT`, `FROM`, `WHERE`, `AND`); a short query may stay on one line.
- Every statement ends with `;`.
- Routine bodies use `$BODY$ ... $BODY$`; `DO` blocks use `$$ ... $$`; a quote nested inside a body uses its own tag.
- `LANGUAGE plpgsql` is never quoted (`LANGUAGE 'plpgsql'` is accepted only for backward compatibility).
- Constraints are named and listed after the columns, one per line; never rely on generated names.
- Order inside a script: dependency check, roles and extensions, schema, types, tables (with comments, indexes and
  triggers right after each table), then routines with their `ALTER ... OWNER`, `REVOKE`, `GRANT` and `COMMENT`.

## COMMENT ON

- Every table, column, constraint, index, trigger, type, function, procedure and schema gets a `COMMENT ON` right after
  it is created, including every column even when the header already describes it.
- Comments are readable by every user of the database (and comments on roles and databases by every user of the
  cluster): never put secrets or internal hostnames in them.
- Routines are commented with their argument types: `COMMENT ON FUNCTION sales.fn_get_order(UUID, BOOLEAN) IS '...';`.

## Overriding the defaults

A project states its own choices in its instruction files, and the machine-readable ones in `.pgsql-lint.json` at the
repository root or near the scripts (template: `assets/templates/pgsql-lint.json.template`). The linter reads the
nearest file above each script; command-line flags win over the file.

| Rule | Key | Values (default first) |
|---|---|---|
| Target server major | `pg_version` | `19`, any supported major |
| Identifier casing | `identifier_case` | `lower`, `upper` |
| Built-in function casing | `function_case` | `lower`, `upper` |
| UUID key generator | `uuid_default` | `auto` (uuidv7 on 18+, uuid-ossp below), or a function name |
| Header blocks | `header_style` | `doc`, `none` |
| COMMENT ON for every object | `require_comments` | `true`, `false` |
| Audit columns and trigger | `require_audit_columns` | `true`, `false` |
| Row-access auditing in query functions | `require_row_access_audit` | `true`, `false` |
| Name of the row-access call | `row_access_call` | `record_row_access`, any substring |
| SECURITY DEFINER on API routines | `security_definer` | `required`, `allowed`, `forbidden` |
| Unit test framework | `test_framework` | `pgtap`, or the project's choice |
| Lint codes to skip | `disable` | list of codes |

A project that keeps UPPERCASE identifiers sets `"identifier_case": "upper"` and `"function_case": "upper"`; the
linter then enforces that instead, and Claude writes UPPERCASE for that project.

## Sources

- https://www.postgresql.org/docs/current/sql-syntax-lexical.html
- https://www.postgresql.org/docs/current/sql-comment.html
- https://www.postgresql.org/docs/current/sql-keywords-appendix.html
- https://www.postgresql.org/docs/current/functions-conditional.html
- https://www.postgresql.org/docs/current/sql-createfunction.html
- https://wiki.postgresql.org/wiki/Don%27t_Do_This

Verified against PostgreSQL 19.0 on 2026-12-06.
