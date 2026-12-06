# Constraints and keys

Primary, foreign, unique, check, not-null and exclusion constraints, temporal keys, NOT ENFORCED, NOT VALID and deferral;
open it when declaring keys, adding a constraint to a live table or reviewing integrity rules.

Applies to: PostgreSQL 15 to 19 (current to 19.0)

## Contents

- [Naming and syntax](#naming-and-syntax)
- [Primary keys](#primary-keys)
- [Foreign keys](#foreign-keys)
- [Check constraints](#check-constraints)
- [Unique constraints](#unique-constraints)
- [Not-null constraints](#not-null-constraints)
- [Exclusion constraints](#exclusion-constraints)
- [Temporal constraints](#temporal-constraints)
- [NOT ENFORCED](#not-enforced)
- [NOT VALID and VALIDATE](#not-valid-and-validate)
- [Deferrable constraints](#deferrable-constraints)
- [Logical references across schemas](#logical-references-across-schemas)
- [Sources](#sources)

## Naming and syntax

Name every key, foreign key, check, unique and exclusion constraint with `CONSTRAINT <name>`; generated names
(`orders_pkey`, `orders_customer_id_fkey`) differ per tool and break migrations that need to drop them. Not-null is the
exception: write it as an unnamed column constraint (`col TEXT NOT NULL`).

| Kind | Prefix | Example |
|---|---|---|
| Primary key | `pk_` | `pk_orders` |
| Foreign key | `fk_` | `fk_order_lines_order_id` |
| Check | `chk_` | `chk_orders_status` |
| Unique | `uq_` | `uq_customers_email` |
| Exclusion | `ex_` | `ex_room_bookings_no_overlap` |

- A constraint name only needs to be unique per table, except that PRIMARY KEY, UNIQUE and EXCLUDE create an index with the
  same name, which must be unique per schema (it shares the namespace with tables, views and sequences). Include the table
  name in the constraint name.
- Constraint names are never schema-qualified (`ALTER TABLE sales.orders DROP CONSTRAINT chk_orders_status`).
- Names longer than 63 bytes are truncated; check the result.
- `NOT VALID` is not part of the `CREATE TABLE` grammar; it exists only on `ALTER TABLE ... ADD`.

## Primary keys

```sql
CREATE TABLE sales.order_lines (
	order_id UUID NOT NULL,
	line_no INTEGER NOT NULL,
	sku TEXT NOT NULL,
	CONSTRAINT pk_order_lines PRIMARY KEY (order_id, line_no),
	CONSTRAINT fk_order_lines_order_id FOREIGN KEY (order_id) REFERENCES sales.orders (id) ON DELETE RESTRICT
);
```

- One per table; implies `NOT NULL` and a unique B-tree index.
- Composite keys fit association tables and child rows; a surrogate key (see [data-types.md](data-types.md#surrogate-keys))
  fits referenced entities.
- On a partitioned table the key must contain every partition key column, none of them an expression
  ([partitioning.md](partitioning.md#primary-keys-and-unique-constraints)).
- Swap a key without a long lock: build `CREATE UNIQUE INDEX CONCURRENTLY` first, then
  `ALTER TABLE ... ADD CONSTRAINT pk_x PRIMARY KEY USING INDEX idx_name` (the index must be a plain, non-partial B-tree
  with default ordering; the index is renamed to the constraint name; not supported on partitioned tables).
- A primary key and its foreign keys must have deterministic collations or the same nondeterministic collation (since 18).

## Foreign keys

The server default is `NO ACTION` (deferrable, checked at end of statement or transaction). This skill's convention is to
write `ON DELETE RESTRICT` explicitly: an immediate check that cannot be deferred.

```sql
ALTER TABLE sales.order_lines
	ADD CONSTRAINT fk_order_lines_sku FOREIGN KEY (sku) REFERENCES sales.products (sku) ON DELETE RESTRICT NOT VALID;
ALTER TABLE sales.order_lines VALIDATE CONSTRAINT fk_order_lines_sku;
CREATE INDEX idx_order_lines_sku ON sales.order_lines (sku);
```

- **Index the referencing columns.** A foreign key does not create one; the docs call indexing them "often a good idea".
  Without it, every delete or key update on the parent scans the child table.
- The target must be a primary key, a unique constraint or a non-partial unique index, and must not be deferrable.
- A NULL in any referencing column (`MATCH SIMPLE`, the default) skips the check; add `NOT NULL` when the reference is
  mandatory. `MATCH PARTIAL` is not implemented.
- Actions: `NO ACTION`, `RESTRICT`, `CASCADE`, `SET NULL [(cols)]`, `SET DEFAULT [(cols)]`; a column list is allowed only
  on `ON DELETE`. `SET DEFAULT` fails when the default does not satisfy the key.
- RESTRICT violations raise SQLSTATE `23001` (`restrict_violation`) since 18; earlier they raised `23503`
  (`foreign_key_violation`). Handlers that match only `23503` miss them.
- Temporal foreign keys (see below) reject `RESTRICT`, `CASCADE`, `SET NULL` and `SET DEFAULT`; use `NO ACTION` there.
- `ADD FOREIGN KEY` takes `SHARE ROW EXCLUSIVE` on both tables; `NOT VALID` skips the scan of existing rows.
- Foreign keys on partitioned tables may be `NOT VALID` (since 18); `ALTER TABLE ONLY` for constraints works only while a
  partitioned table has no partitions, apart from unique and primary keys.
- Cross-schema references: see [Logical references across schemas](#logical-references-across-schemas).

## Check constraints

```sql
ALTER TABLE sales.orders
	ADD CONSTRAINT chk_orders_total CHECK (total >= 0) NOT VALID;
```

- A row passes when the expression is TRUE **or NULL**; combine with `NOT NULL` when NULL must fail.
- No subqueries and no reference to other rows or tables: use `UNIQUE`, `EXCLUDE`, a foreign key or a trigger.
- The expression is assumed immutable; if a function it calls changes behaviour, existing rows are not rechecked (drop the
  constraint, change the function, add it again).
- Several checks run in alphabetical order by name, after `NOT NULL`.
- Not deferrable. Adding or validating takes no table rewrite.
- `ALTER TABLE ... ALTER CONSTRAINT c [NOT] ENFORCED` works on checks (since 19).

## Unique constraints

- `UNIQUE (a, b)` creates a B-tree index of the same name; NULLs are distinct by default, so repeated NULLs are allowed.
- `UNIQUE NULLS NOT DISTINCT (a)` (since 15) treats NULLs as equal; `NULLS NOT DISTINCT` is not allowed on primary keys
  (since 16, and a primary key is `NOT NULL` anyway).
- Uniqueness over a subset of rows needs a partial unique index, not a constraint:

```sql
CREATE UNIQUE INDEX uq_accounts_email_active ON sales.accounts (email) WHERE is_active;
```

- A unique index can use expressions (`lower(email)`); a constraint cannot.
- A `DEFERRABLE` unique constraint cannot be the arbiter of `ON CONFLICT`
  ([dml-upsert-copy.md](../sql/dml-upsert-copy.md)).
- Non-deferrable uniqueness is checked per row, not per statement; swapping two values in one `UPDATE` can fail unless the
  constraint is `DEFERRABLE INITIALLY IMMEDIATE` (slower).

## Not-null constraints

Write not-null as an unnamed column constraint. Since 18 it is a real `pg_constraint` entry: it gets a generated name
(`<table>_<column>_not_null`), can be marked `NOT VALID` and can have its inheritance changed.

```sql
-- 18+: add without scanning, then validate with a weak lock
ALTER TABLE sales.orders ADD NOT NULL shipped_to NOT VALID;
ALTER TABLE sales.orders VALIDATE CONSTRAINT orders_shipped_to_not_null;

-- 15 to 17: a validated CHECK lets SET NOT NULL skip its table scan
ALTER TABLE sales.orders ADD CONSTRAINT chk_orders_shipped_to_nn CHECK (shipped_to IS NOT NULL) NOT VALID;
ALTER TABLE sales.orders VALIDATE CONSTRAINT chk_orders_shipped_to_nn;
ALTER TABLE sales.orders ALTER COLUMN shipped_to SET NOT NULL;
ALTER TABLE sales.orders DROP CONSTRAINT chk_orders_shipped_to_nn;
```

- Column form: `col TEXT NOT NULL` (a name is possible with `CONSTRAINT name NOT NULL`, not used here); table form:
  `NOT NULL col`. A column has at most one explicit not-null constraint.
- `SET NOT NULL` scans the table unless a valid `CHECK` proves no NULL exists. On a column that already has an invalid
  (`NOT VALID`) not-null constraint it validates that constraint.
- `ALTER TABLE ... ALTER CONSTRAINT c [NO] INHERIT` applies to not-null constraints (since 18).
- Not-null constraints are never deferrable and cannot be `NOT ENFORCED`.

## Exclusion constraints

For "no two rows conflict" rules that `UNIQUE` cannot express (overlapping periods, one animal per cage).

```sql
CREATE EXTENSION IF NOT EXISTS btree_gist;

CREATE TABLE sales.room_bookings (
	id BIGINT GENERATED ALWAYS AS IDENTITY,
	room_id BIGINT NOT NULL,
	during TSTZRANGE NOT NULL,
	CONSTRAINT pk_room_bookings PRIMARY KEY (id),
	CONSTRAINT ex_room_bookings_no_overlap EXCLUDE USING gist (room_id WITH =, during WITH &&)
);
```

- Needs an index method that supports `amgettuple`: GiST or SP-GiST (not GIN). Operators must be commutative.
- `btree_gist` supplies GiST operator classes for scalars (`=` on integers, text, uuid, ...) so they can combine with
  `&&`; it is a trusted extension (non-superusers with `CREATE` on the database can install it).
- Optional `WHERE (predicate)` makes it partial (parentheses required).
- Exclusion constraints on partitioned tables are allowed (since 17) when they include every partition key column compared
  with equality.
- The index behind it cannot be rebuilt with `REINDEX CONCURRENTLY`
  ([indexes.md](indexes.md#reindex-concurrently)).
- Deferrable is allowed; it cannot be an `ON CONFLICT` arbiter.
- `gist_inet_ops` / `gist_cidr_ops` from `btree_gist` are deprecated (since 19); use `inet_ops`.

## Temporal constraints

Since 18, a primary key or unique constraint may end with a range column `WITHOUT OVERLAPS`, and a foreign key with
`PERIOD`:

```sql
CREATE TABLE sales.price_list (
	sku TEXT NOT NULL,
	valid_during DATERANGE NOT NULL,
	price NUMERIC(19, 4) NOT NULL,
	CONSTRAINT pk_price_list PRIMARY KEY (sku, valid_during WITHOUT OVERLAPS)
);

CREATE TABLE sales.price_overrides (
	sku TEXT NOT NULL,
	valid_during DATERANGE NOT NULL,
	CONSTRAINT fk_price_overrides_price_list FOREIGN KEY (sku, PERIOD valid_during)
		REFERENCES sales.price_list (sku, PERIOD valid_during)
);
```

- `WITHOUT OVERLAPS` applies to the **last** key column, which must be a range or multirange; empty ranges are rejected.
  `UNIQUE (id, p WITHOUT OVERLAPS)` behaves like `EXCLUDE USING gist (id WITH =, p WITH &&)`; scalar columns of types
  without GiST support need `btree_gist`.
- The foreign key is satisfied when the referenced rows' periods together cover the referencing period. At least one
  non-`PERIOD` column is required; the referenced key must itself be `WITHOUT OVERLAPS`.
- Foreign key actions other than `NO ACTION` are not supported for temporal foreign keys.
- Pre-18: write the `EXCLUDE USING gist` form and enforce coverage in a trigger.

## NOT ENFORCED

Since 18, `CHECK` and foreign key constraints may be `NOT ENFORCED`: the server stops checking them (the optimizer may
still assume they hold), and `pg_constraint.conenforced` records it. Use it for documented-but-unchecked relationships.

```sql
ALTER TABLE sales.order_lines ALTER CONSTRAINT fk_order_lines_sku NOT ENFORCED;
ALTER TABLE sales.order_lines ALTER CONSTRAINT fk_order_lines_sku ENFORCED;   -- checks existing rows, then new ones
```

- `ALTER CONSTRAINT ... [NOT] ENFORCED`: foreign keys since 18, check constraints since 19.
- `VALIDATE CONSTRAINT` errors on a `NOT ENFORCED` constraint; re-enable it first.
- Primary key, unique, exclusion and not-null constraints cannot be `NOT ENFORCED`.

## NOT VALID and VALIDATE

`ADD table_constraint NOT VALID` is allowed for foreign key, `CHECK` and (since 18) not-null constraints. New and updated
rows are always checked; existing rows are not.

| Step | Lock |
|---|---|
| `ADD CONSTRAINT ... NOT VALID` (check, not-null) | `ACCESS EXCLUSIVE`, brief (no scan) |
| `ADD FOREIGN KEY ... NOT VALID` | `SHARE ROW EXCLUSIVE` on both tables, brief |
| `VALIDATE CONSTRAINT` | `SHARE UPDATE EXCLUSIVE` on the table (plus `ROW SHARE` on the referenced table for a foreign key) |

- `VALIDATE` does nothing for an already valid constraint.
- A parent constraint cannot be validated unless its descendants are.
- For domains the same pattern is `ALTER DOMAIN ... ADD CONSTRAINT ... NOT VALID` then `VALIDATE CONSTRAINT`.
- Reliable sequence for domains: add `NOT VALID`, commit, wait for older transactions, then validate.

## Deferrable constraints

- Only `UNIQUE`, `PRIMARY KEY`, `EXCLUDE` and foreign keys accept `DEFERRABLE [INITIALLY DEFERRED | INITIALLY IMMEDIATE]`
  at creation; `CHECK` and not-null never defer. After creation, `ALTER CONSTRAINT` changes deferral for foreign keys only.
- `SET CONSTRAINTS { ALL | name [, ...] } { DEFERRED | IMMEDIATE }` affects the current transaction only; outside a
  transaction block it warns and does nothing. Moving to `IMMEDIATE` runs pending checks at once.
- Referential actions (`CASCADE` and the rest) always run with the statement, even when the check is deferred.
- `SET CONSTRAINTS name` acts on every constraint with that name in any table.

## Logical references across schemas

House convention: a column that refers to a row owned by another schema or service has no foreign key, so schemas stay
independently deployable and restorable. Guard the value instead, and index it:

```sql
ALTER TABLE sales.orders ADD COLUMN created_by UUID NOT NULL;
ALTER TABLE sales.orders
	ADD CONSTRAINT chk_orders_created_by CHECK (created_by <> '00000000-0000-0000-0000-000000000000'::UUID);
COMMENT ON COLUMN sales.orders.created_by IS 'Logical reference to app.users.id; no foreign key by design.';
```

- The check blocks the nil UUID default but not a dangling id; validate existence in the API routine or a scheduled audit.
- Inside one schema, use real foreign keys.

## Sources

- https://www.postgresql.org/docs/current/ddl-constraints.html
- https://www.postgresql.org/docs/current/sql-createtable.html
- https://www.postgresql.org/docs/current/sql-altertable.html
- https://www.postgresql.org/docs/current/sql-alterdomain.html
- https://www.postgresql.org/docs/current/sql-set-constraints.html
- https://www.postgresql.org/docs/current/btree-gist.html
- https://www.postgresql.org/docs/current/ddl-partitioning.html
- https://www.postgresql.org/docs/release/17.0/
- https://www.postgresql.org/docs/release/18.0/
- https://www.postgresql.org/docs/release/19.0/

Verified against PostgreSQL 19.0 on 2026-12-06.
