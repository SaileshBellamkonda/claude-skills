#!/usr/bin/env python3
# pgsql_lint.py - Static checks for PostgreSQL scripts against the skill's house rules and known PostgreSQL traps.
#
# Python 3.10+ standard library only, one self-contained file. Run it with `python3 -I` so the script's own
# folder is not put on sys.path.
# Requires: Python 3.10+. No network access, no secrets, no database; reads only the files it is given.
#
# Usage:  python3 -I pgsql_lint.py <file-or-dir>... [--pg-version N] [--config FILE] [--disable CODE]... [--json]
#         Directories are searched for *.pgsql, *.sql and *.pgsql.template files.
#         Project overrides come from the nearest .pgsql-lint.json above each file (or --config); flags win.
# Output: one line per finding, "LEVEL code path:line: message", then a summary line; --json prints a list.
# Exit codes: 0 no findings; 1 findings; 64 usage (bad flag, unreadable path or config).

from __future__ import annotations

import argparse
import bisect
import json
import os
import re
import sys
from dataclasses import dataclass, field

DEFAULTS: dict = {
    "pg_version": 19,
    "identifier_case": "lower",  # lower | upper
    "function_case": "lower",  # lower | upper
    "uuid_default": "auto",  # auto | a function name such as gen_random_uuid
    "header_style": "doc",  # doc | none
    "require_comments": True,
    "require_audit_columns": True,
    "require_row_access_audit": True,
    "row_access_call": "record_row_access",
    "security_definer": "required",  # required | allowed | forbidden
    "test_framework": "pgtap",
    "disable": [],
}

EXTENSIONS = (".pgsql", ".sql", ".pgsql.template")

BUILTINS = {
    "now", "uuidv7", "uuidv4", "gen_random_uuid", "uuid_generate_v4", "uuid_generate_v7", "char_length",
    "length", "octet_length", "lower", "upper", "btrim", "ltrim", "rtrim", "format", "concat", "concat_ws",
    "string_agg", "array_agg", "jsonb_build_object", "jsonb_build_array", "jsonb_agg", "jsonb_object_agg",
    "jsonb_typeof", "jsonb_set", "to_jsonb", "json_build_object", "unnest", "cardinality", "array_length",
    "current_setting", "set_config", "count", "sum", "avg", "min", "max", "date_trunc", "date_bin", "to_char",
    "to_tsvector", "plainto_tsquery", "websearch_to_tsquery", "to_tsquery", "ts_rank", "strpos", "replace",
    "split_part", "regexp_replace", "generate_series", "pg_notify", "to_regclass", "to_regnamespace",
    "to_regprocedure", "to_regproc", "to_regtype", "to_regrole", "row_number", "rank", "dense_rank", "lag",
    "lead", "clock_timestamp", "statement_timestamp", "age", "md5", "encode", "decode", "has_function_privilege",
    "has_table_privilege", "has_schema_privilege", "pg_advisory_xact_lock", "pg_try_advisory_xact_lock",
}

CREATE_KINDS = r"(TABLE|UNLOGGED\s+TABLE|VIEW|MATERIALIZED\s+VIEW|FUNCTION|PROCEDURE|TRIGGER|INDEX|UNIQUE\s+INDEX|TYPE|SCHEMA|DOMAIN|SEQUENCE)"
CREATE_RE = re.compile(
    r"^\s*CREATE\s+(?P<replace>OR\s+REPLACE\s+)?(?P<temp>(?:GLOBAL\s+|LOCAL\s+)?(?:TEMP|TEMPORARY)\s+)?"
    r"(?P<constraint>CONSTRAINT\s+)?(?P<kind>" + CREATE_KINDS[1:-1] + r")\b(?P<rest>.*)$",
    re.I | re.S,
)
NAME = r'(?:"[^"]+"|[A-Za-z_][\w$]*)(?:\.(?:"[^"]+"|[A-Za-z_][\w$]*))*'
BANNER_RE = re.compile(r"^\s*--\s*={10,}\s*$")


@dataclass
class Finding:
    level: str
    code: str
    path: str
    line: int
    message: str


@dataclass
class Stmt:
    start: int
    end: int
    code: str
    raw: str
    line: int
    bodies: list = field(default_factory=list)  # (start, end) spans of code-dollar bodies inside the statement


class Scanned:
    """The file with comments and string contents blanked (same length), plus structure found while scanning."""

    def __init__(self, text: str):
        self.text = text
        self.line_starts = [0] + [m.end() for m in re.finditer(r"\n", text)]
        self.code, self.semis, self.bodies, self.quoted = self._scan(text)

    def line_of(self, pos: int) -> int:
        return bisect.bisect_right(self.line_starts, pos)

    @staticmethod
    def _prev_word(out: list[str], i: int) -> str:
        j = i - 1
        while j >= 0 and out[j].isspace():
            j -= 1
        k = j
        while k >= 0 and (out[k].isalnum() or out[k] == "_"):
            k -= 1
        return "".join(out[k + 1 : j + 1]).upper()

    def _scan(self, text: str):
        out = list(text)
        n = len(text)
        semis: list[tuple[int, int]] = []  # (pos, depth)
        bodies: list[tuple[int, int, int]] = []  # (start, end, depth)
        quoted: list[tuple[int, str]] = []
        stack: list[tuple[str, int]] = []  # open code-dollar bodies: (tag, content start)
        i = 0

        def blank(a: int, b: int) -> None:
            for k in range(a, b):
                if out[k] != "\n":
                    out[k] = " "

        while i < n:
            c = text[i]
            if text.startswith("--", i):
                j = text.find("\n", i)
                j = n if j < 0 else j
                blank(i, j)
                i = j
            elif text.startswith("/*", i):
                depth, j = 1, i + 2
                while j < n and depth:
                    if text.startswith("/*", j):
                        depth, j = depth + 1, j + 2
                    elif text.startswith("*/", j):
                        depth, j = depth - 1, j + 2
                    else:
                        j += 1
                blank(i, j)
                i = j
            elif c == "'":
                escape = i > 0 and text[i - 1] in "eE" and (i < 2 or not (text[i - 2].isalnum() or text[i - 2] == "_"))
                j = i + 1
                while j < n:
                    if escape and text[j] == "\\":
                        j += 2
                        continue
                    if text[j] == "'":
                        if j + 1 < n and text[j + 1] == "'":
                            j += 2
                            continue
                        break
                    j += 1
                blank(i + 1, j)
                i = j + 1
            elif c == '"':
                j = text.find('"', i + 1)
                j = n - 1 if j < 0 else j
                quoted.append((i, text[i + 1 : j]))
                i = j + 1
            elif c == "$" and (i == 0 or not (text[i - 1].isalnum() or text[i - 1] == "_")):
                m = re.match(r"\$([A-Za-z_][A-Za-z_0-9]*)?\$", text[i:])
                if not m:
                    i += 1
                    continue
                tag = m.group(0)
                if stack and stack[-1][0] == tag:
                    start = stack.pop()[1]
                    bodies.append((start, i, len(stack) + 1))
                    blank(i, i + len(tag))
                    i += len(tag)
                elif self._prev_word(out, i) in ("AS", "DO"):
                    blank(i, i + len(tag))
                    stack.append((tag, i + len(tag)))
                    i += len(tag)
                else:
                    j = text.find(tag, i + len(tag))
                    j = n - len(tag) if j < 0 else j
                    blank(i, j + len(tag))
                    out[i] = "'"
                    out[j + len(tag) - 1] = "'"
                    i = j + len(tag)
            else:
                if c == ";":
                    semis.append((i, len(stack)))
                i += 1
        return "".join(out), semis, bodies, quoted

    def statements(self, start: int = 0, end: int | None = None, depth: int = 0) -> list[Stmt]:
        end = len(self.text) if end is None else end
        cuts = [p for p, d in self.semis if d == depth and start <= p < end]
        result, a = [], start
        for b in cuts + [end]:
            chunk = self.code[a:b]
            if chunk.strip():
                lead = len(chunk) - len(chunk.lstrip())
                spans = [(s, e) for s, e, d in self.bodies if d == depth + 1 and a <= s and e <= b]
                result.append(Stmt(a + lead, b, chunk.strip(), self.text[a + lead : b], self.line_of(a + lead), spans))
            a = b + 1
        return result


def split_top(s: str, sep: str = ",") -> list[str]:
    parts, depth, cur = [], 0, []
    for ch in s:
        if ch == "(":
            depth += 1
        elif ch == ")":
            depth -= 1
        if ch == sep and depth == 0:
            parts.append("".join(cur))
            cur = []
        else:
            cur.append(ch)
    parts.append("".join(cur))
    return [p for p in parts if p.strip()]


def paren_body(s: str, open_at: int) -> tuple[str, int]:
    depth = 0
    for k in range(open_at, len(s)):
        if s[k] == "(":
            depth += 1
        elif s[k] == ")":
            depth -= 1
            if depth == 0:
                return s[open_at + 1 : k], k
    return s[open_at + 1 :], len(s)


def norm(name: str) -> str:
    return ".".join(p[1:-1] if p.startswith('"') else p.lower() for p in re.findall(r'"[^"]+"|[^.]+', name.strip()))


def last(name: str) -> str:
    return norm(name).split(".")[-1]


class Linter:
    def __init__(self, path: str, text: str, cfg: dict):
        self.path, self.cfg = path, cfg
        self.s = Scanned(text)
        self.findings: list[Finding] = []
        self.disabled = set(cfg.get("disable", []))

    def add(self, level: str, code: str, pos_or_line: int, message: str, is_line: bool = False) -> None:
        if code in self.disabled:
            return
        line = pos_or_line if is_line else self.s.line_of(pos_or_line)
        self.findings.append(Finding(level, code, self.path, line, message))

    # ---------------------------------------------------------------- collection
    def run(self) -> list[Finding]:
        top = self.s.statements()
        inner: list[Stmt] = []  # statements inside top-level DO and routine bodies
        for st in top:
            for a, b in st.bodies:
                inner.extend(self.s.statements(a, b, depth=1))
        everything = top + inner
        self.check_header()
        self.check_objects(top, inner, everything)
        self.check_routines(top)
        self.check_statements(everything)
        self.check_transactions(top)
        self.check_tokens()
        return sorted(self.findings, key=lambda f: (f.line, f.code))

    # ---------------------------------------------------------------- file header
    def check_header(self) -> None:
        if self.cfg.get("header_style") == "none":
            return
        lines = self.s.text.splitlines()[:40]
        for k, ln in enumerate(lines):
            if BANNER_RE.match(ln) and any(re.match(r"^\s*--\s*Purpose:", x) for x in lines[k + 1 : k + 6]):
                return
        self.add("WARNING", "header-missing", 1, "file header missing: a '-- ====' banner followed by a 'Purpose:' line", True)

    # ---------------------------------------------------------------- objects, comments, audit, FK indexes
    def check_objects(self, top: list[Stmt], inner: list[Stmt], everything: list[Stmt]) -> None:
        comments: set[tuple] = set()
        table_comment_text: dict[str, str] = {}
        revokes, owners, triggers, indexes = set(), set(), {}, {}
        schema_revokes = set()
        for st in everything:
            m = re.match(r"COMMENT\s+ON\s+(MATERIALIZED\s+VIEW|\w+)\s+(.+?)\s+IS\b", st.code, re.I | re.S)
            if m:
                kind = re.sub(r"\s+", " ", m.group(1).upper())
                target = m.group(2)
                if kind in ("TRIGGER", "CONSTRAINT", "POLICY"):
                    mm = re.match(r"(" + NAME + r")\s+ON\s+(?:DOMAIN\s+)?(" + NAME + r")", target, re.I)
                    if mm:
                        comments.add((kind, last(mm.group(1)), last(mm.group(2))))
                else:
                    comments.add((kind, norm(target.split("(")[0])))
                    if kind == "TABLE":
                        table_comment_text[norm(target)] = st.raw
            m = re.match(r"REVOKE\s+.*?\bON\s+(FUNCTION|PROCEDURE|ROUTINE)\s+(" + NAME + r").*\bFROM\b.*\bPUBLIC\b", st.code, re.I | re.S)
            if m:
                revokes.add(norm(m.group(2)))
            m = re.match(r"REVOKE\s+.*?\bON\s+ALL\s+(?:FUNCTIONS|PROCEDURES|ROUTINES)\s+IN\s+SCHEMA\s+(\w+).*\bFROM\b.*\bPUBLIC\b", st.code, re.I | re.S)
            if m:
                schema_revokes.add(m.group(1).lower())
            m = re.match(r"ALTER\s+(?:FUNCTION|PROCEDURE|ROUTINE)\s+(" + NAME + r")\s*(?:\([^)]*\))?\s+OWNER\s+TO\b", st.code, re.I | re.S)
            if m:
                owners.add(norm(m.group(1)))
            m = re.match(r"CREATE\s+(?:OR\s+REPLACE\s+)?(?:CONSTRAINT\s+)?TRIGGER\s+\S+\s+BEFORE\s+(.*?)\bON\s+(" + NAME + r")", st.code, re.I | re.S)
            if m and re.search(r"\bUPDATE\b", m.group(1), re.I):
                triggers[norm(m.group(2))] = True
            m = re.match(r"CREATE\s+(?:UNIQUE\s+)?INDEX\b.*?\bON\s+(?:ONLY\s+)?(" + NAME + r")\s*(?:USING\s+\w+\s*)?\(", st.code, re.I | re.S)
            if m:
                cols, _ = paren_body(st.code, m.end() - 1)
                indexes.setdefault(norm(m.group(1)), []).append([c.strip().split()[0].lower() for c in split_top(cols) if c.strip()])
        self.revokes, self.owners, self.schema_revokes = revokes, owners, schema_revokes

        need_comments = self.cfg.get("require_comments", True)
        for st in everything:
            nested = st in inner
            cm = CREATE_RE.match(st.code)
            if cm:
                self.check_create(st, cm, nested, comments, table_comment_text, triggers, indexes, need_comments)
            am = re.match(r"ALTER\s+TABLE\s+(?:IF\s+EXISTS\s+)?(?:ONLY\s+)?(" + NAME + r")\s+(.*)$", st.code, re.I | re.S)
            if am and need_comments:
                table = norm(am.group(1))
                for action in split_top(am.group(2)):
                    m = re.match(r"\s*ADD\s+(?:COLUMN\s+)?(?:IF\s+NOT\s+EXISTS\s+)?(?!CONSTRAINT\b)(" + NAME + r")\s", action, re.I)
                    if m and not re.match(r"\s*ADD\s+(PRIMARY|FOREIGN|UNIQUE|CHECK|EXCLUDE)\b", action, re.I):
                        col = last(m.group(1))
                        if ("COLUMN", f"{table}.{col}") not in comments:
                            self.add("WARNING", "comment-missing", st.start, f"column {table}.{col} has no COMMENT ON COLUMN")
                    m = re.match(r"\s*ADD\s+CONSTRAINT\s+(" + NAME + r")", action, re.I)
                    if m and ("CONSTRAINT", last(m.group(1)), last(table)) not in comments:
                        self.add("WARNING", "comment-missing", st.start, f"constraint {last(m.group(1))} has no COMMENT ON CONSTRAINT")
            if am:
                for action in split_top(am.group(2)):
                    fk = re.search(r"FOREIGN\s+KEY\s*\(([^)]*)\)", action, re.I)
                    if fk:
                        self.check_fk_index(st, norm(am.group(1)), fk.group(1), indexes, [])

    def check_create(self, st, cm, nested, comments, table_comment_text, triggers, indexes, need_comments) -> None:
        kind = re.sub(r"\s+", " ", cm.group("kind").upper())
        rest = cm.group("rest")
        temp = bool(cm.group("temp"))
        if_not_exists = bool(re.match(r"\s*IF\s+NOT\s+EXISTS\b", rest, re.I))
        rest_name = re.sub(r"^\s*IF\s+NOT\s+EXISTS\s+", "", rest, flags=re.I)
        if kind in ("INDEX", "UNIQUE INDEX"):
            rest_name = re.sub(r"^\s*CONCURRENTLY\s+", "", rest_name, flags=re.I)
            rest_name = re.sub(r"^\s*IF\s+NOT\s+EXISTS\s+", "", rest_name, flags=re.I)
            if_not_exists = if_not_exists or bool(re.match(r"\s*CONCURRENTLY\s+IF\s+NOT\s+EXISTS\b", rest, re.I))
        nm = re.match(r"\s*(" + NAME + r")", rest_name)
        name = nm.group(1) if nm else ""
        if kind == "SCHEMA" and re.match(r"\s*AUTHORIZATION\b", rest_name, re.I):
            name = ""

        # Header block above every top-level object.
        if not nested and self.cfg.get("header_style") != "none":
            k = st.line - 2
            lines = self.s.text.splitlines()
            while k >= 0 and not lines[k].strip():
                k -= 1
            if k < 0 or not BANNER_RE.match(lines[k]):
                self.add("WARNING", "object-header", st.start, f"CREATE {kind} {name} has no header block (-- ==== banner) above it")

        # Idempotency of top-level DDL.
        if not nested and not temp:
            if kind in ("TABLE", "UNLOGGED TABLE", "INDEX", "UNIQUE INDEX", "SCHEMA", "SEQUENCE", "MATERIALIZED VIEW") and not if_not_exists:
                self.add("WARNING", "create-not-idempotent", st.start, f"CREATE {kind} without IF NOT EXISTS")
            if kind in ("FUNCTION", "PROCEDURE", "TRIGGER", "VIEW") and not cm.group("replace"):
                self.add("WARNING", "create-not-idempotent", st.start, f"CREATE {kind} without OR REPLACE")
            if kind in ("TYPE", "DOMAIN"):
                self.add("WARNING", "create-not-idempotent", st.start, f"CREATE {kind} is not re-runnable; guard it in a DO block with to_regtype(...) IS NULL")

        # Schema-qualified names.
        if kind in ("INDEX", "UNIQUE INDEX", "TRIGGER"):
            on = re.search(r"\bON\s+(?:ONLY\s+)?(" + NAME + r")", rest_name, re.I)
            if on and "." not in on.group(1) and not temp:
                self.add("WARNING", "unqualified-name", st.start, f"CREATE {kind} {name} ON {on.group(1)}: schema-qualify the table")
        elif kind != "SCHEMA" and name and "." not in name and not temp:
            self.add("WARNING", "unqualified-name", st.start, f"CREATE {kind} {name}: schema-qualify the name")

        names_to_case = name.split(".") if name else []
        if kind in ("TABLE", "UNLOGGED TABLE") and name:
            self.check_table(st, norm(name), rest_name, nm, comments, table_comment_text, triggers, indexes, need_comments, names_to_case, temp)

        for n in names_to_case:
            self.check_case(st.start, n)

        if need_comments and name and not temp:
            key_kind = {"UNIQUE INDEX": "INDEX", "UNLOGGED TABLE": "TABLE"}.get(kind, kind)
            if key_kind == "TRIGGER":
                on = re.search(r"\bON\s+(?:ONLY\s+)?(" + NAME + r")", rest_name, re.I)
                ok = on and ("TRIGGER", last(name), last(on.group(1))) in comments
            elif key_kind in ("FUNCTION", "PROCEDURE"):
                ok = any((k, norm(name)) in comments for k in ("FUNCTION", "PROCEDURE", "ROUTINE"))
            elif key_kind == "INDEX":
                ok = any(k[0] == "INDEX" and k[1].split(".")[-1] == last(name) for k in comments)
            else:
                ok = (key_kind, norm(name)) in comments
            if not ok:
                self.add("WARNING", "comment-missing", st.start, f"{kind} {name} has no COMMENT ON")

    def check_table(self, st, table, rest_name, nm, comments, table_comment_text, triggers, indexes, need_comments, names_to_case, temp) -> None:
        after = rest_name[nm.end():]
        if re.match(r"\s*PARTITION\s+OF\b", after, re.I):
            return
        open_at = after.find("(")
        if open_at < 0:
            return
        body, _ = paren_body(after, open_at)
        columns, pk_cols, fks = [], [], []
        for item in split_top(body):
            item = item.strip()
            head = item.split()[0].upper() if item.split() else ""
            if head in ("CONSTRAINT", "PRIMARY", "FOREIGN", "UNIQUE", "CHECK", "EXCLUDE", "LIKE"):
                cn = re.match(r"CONSTRAINT\s+(" + NAME + r")", item, re.I)
                if cn:
                    names_to_case.append(last(cn.group(1)))
                    if need_comments and not temp and ("CONSTRAINT", last(cn.group(1)), last(table)) not in comments:
                        self.add("WARNING", "comment-missing", st.start, f"constraint {last(cn.group(1))} has no COMMENT ON CONSTRAINT")
                pk = re.search(r"(?:PRIMARY\s+KEY|UNIQUE)\s*\(([^)]*)\)", item, re.I)
                if pk:
                    pk_cols.append([c.strip().lower() for c in pk.group(1).split(",")])
                fk = re.search(r"FOREIGN\s+KEY\s*\(([^)]*)\)", item, re.I)
                if fk:
                    fks.append(fk.group(1))
                continue
            col = item.split()[0]
            columns.append(norm(col))
            names_to_case.append(col)
            if re.search(r"\bPRIMARY\s+KEY\b", item, re.I):
                pk_cols.append([norm(col)])
            if re.search(r"\bREFERENCES\b", item, re.I):
                fks.append(col)
        if need_comments and not temp:
            for col in columns:
                if ("COLUMN", f"{table}.{col}") not in comments:
                    self.add("WARNING", "comment-missing", st.start, f"column {table}.{col} has no COMMENT ON COLUMN")
        for fk in fks:
            self.check_fk_index(st, table, fk, indexes, pk_cols)
        if self.cfg.get("require_audit_columns", True) and not temp:
            cols = set(columns)
            missing = [c for c in ("created_at", "created_by") if c not in cols]
            if missing:
                self.add("WARNING", "audit-columns", st.start, f"table {table} lacks {', '.join(missing)}")
            if ("updated_at" in cols) != ("updated_by" in cols):
                self.add("WARNING", "audit-columns", st.start, f"table {table} has only one of updated_at/updated_by")
            if "updated_at" in cols and table not in triggers:
                self.add("WARNING", "audit-trigger", st.start, f"table {table} has updated_at but no BEFORE UPDATE trigger in this file")
            if "updated_at" not in cols and "append-only" not in table_comment_text.get(table, "").lower():
                self.add("WARNING", "audit-columns", st.start, f"table {table} has no updated_at/updated_by; if it is append-only, say 'Append-only' in COMMENT ON TABLE")

    def check_fk_index(self, st, table, fk_cols, indexes, pk_cols) -> None:
        want = [norm(c) for c in fk_cols.split(",") if c.strip()]
        candidates = indexes.get(table, []) + pk_cols
        if not any(idx[: len(want)] == want for idx in candidates):
            self.add("WARNING", "fk-index", st.start, f"foreign key {table}({', '.join(want)}) has no index leading with those columns in this file")

    def check_case(self, pos: int, ident: str) -> None:
        if ident.startswith('"'):
            return
        mode = self.cfg.get("identifier_case", "lower")
        if mode == "lower" and re.search(r"[A-Z]", ident):
            self.add("WARNING", "identifier-case", pos, f"identifier {ident} is not lower snake_case")
        elif mode == "upper" and re.search(r"[a-z]", ident):
            self.add("WARNING", "identifier-case", pos, f"identifier {ident} is not UPPERCASE")

    # ---------------------------------------------------------------- routines
    def check_routines(self, top: list[Stmt]) -> None:
        policy = self.cfg.get("security_definer", "required")
        call = self.cfg.get("row_access_call", "record_row_access")
        for st in top:
            m = re.match(r"CREATE\s+(?:OR\s+REPLACE\s+)?(FUNCTION|PROCEDURE)\s+(" + NAME + r")", st.code, re.I)
            if not m:
                continue
            kind, name = m.group(1).upper(), norm(m.group(2))
            body = self.s.code[st.bodies[0][0] : st.bodies[0][1]] if st.bodies else ""
            header = st.code if not st.bodies else self.s.code[st.start : st.bodies[0][0]] + self.s.code[st.bodies[0][1] : st.end]
            definer = bool(re.search(r"\bSECURITY\s+DEFINER\b", header, re.I))
            has_set = bool(re.search(r"\bSET\s+\w+\s*(=|\bTO\b)", header, re.I))
            plpgsql = bool(re.search(r"\bLANGUAGE\s+plpgsql\b", header, re.I))
            api = bool(re.match(r"(fn|sp)_", name.split(".")[-1], re.I))
            if definer:
                sp = re.search(r"\bSET\s+search_path\s*(?:=|\bTO\b)\s*([^\n]*)", header, re.I)
                if not sp or sp.group(1).replace(" ", "").rstrip(",").split(",")[-1].lower() != "pg_temp":
                    self.add("ERROR", "definer-search-path", st.start, f"SECURITY DEFINER {name} needs SET search_path = <schema>, pg_temp")
                schema = name.split(".")[0] if "." in name else ""
                if name not in self.revokes and schema not in self.schema_revokes:
                    self.add("ERROR", "definer-revoke", st.start, f"SECURITY DEFINER {name}: REVOKE ALL ON {kind} ... FROM PUBLIC in the same script")
                if name not in self.owners:
                    self.add("WARNING", "definer-owner", st.start, f"SECURITY DEFINER {name}: ALTER {kind} ... OWNER TO the NOLOGIN owner role")
                if policy == "forbidden":
                    self.add("ERROR", "definer-policy", st.start, f"{name} is SECURITY DEFINER; the project forbids it")
            elif api and policy == "required":
                self.add("WARNING", "definer-policy", st.start, f"API routine {name} is not SECURITY DEFINER")
            if re.search(r"\bLANGUAGE\s+'", header, re.I):
                self.add("WARNING", "language-quoted", st.start, "quoted LANGUAGE name is backward-compatibility syntax; write LANGUAGE plpgsql")
            if body and re.search(r"(?<![\w.])(COMMIT|ROLLBACK)\s*(?:AND\s+(?:NO\s+)?CHAIN\s*)?;", body, re.I):
                if kind == "FUNCTION":
                    self.add("ERROR", "txn-control", st.start, f"function {name} uses COMMIT/ROLLBACK; functions cannot end transactions")
                elif definer or has_set:
                    self.add("ERROR", "txn-control", st.start, f"procedure {name} is SECURITY DEFINER or has a SET clause, so it cannot COMMIT/ROLLBACK")
                elif re.search(r"\bEXCEPTION\b", body, re.I):
                    self.add("ERROR", "txn-control", st.start, f"procedure {name} has COMMIT/ROLLBACK and an EXCEPTION block; a block with handlers cannot end the transaction")
            if (
                kind == "FUNCTION" and plpgsql and self.cfg.get("require_row_access_audit", True)
                and re.match(r"fn_", name.split(".")[-1]) and not re.match(r"fn_(count|claim)_", name.split(".")[-1])
                and re.search(r"\bRETURNS\s+(TABLE|SETOF)\b", header, re.I) and call.lower() not in body.lower()
                and "aggregate" not in st.raw.lower()
            ):
                self.add("WARNING", "row-access-audit", st.start, f"query function {name} does not call {call} before returning rows")

    # ---------------------------------------------------------------- per statement
    def own_code(self, st: Stmt) -> str:
        """The statement's code with nested bodies blanked, so body statements are checked once, on their own."""
        code = self.s.code[st.start : st.end]
        for a, b in st.bodies:
            code = code[: a - st.start] + " " * (b - a) + code[b - st.start :]
        return code

    def check_statements(self, everything: list[Stmt]) -> None:
        for st in everything:
            code = self.own_code(st)
            for m in re.finditer(r"\bUPDATE\s+(?:ONLY\s+)?(" + NAME + r")(?:\s+(?:AS\s+)?(?!SET\b)([A-Za-z_]\w*))?\s+SET\s+", code, re.I):
                self.check_set_list(st, code[m.end():], {last(m.group(1)), (m.group(2) or "").lower()} - {""})
            for m in re.finditer(r"\bDO\s+UPDATE\s+SET\s+", code, re.I):
                self.check_set_list(st, code[m.end():], None)
            for m in re.finditer(r"\bRAISE\s+(?:EXCEPTION\s+)?'", code, re.I):
                if not re.search(r"\bERRCODE\b", code[m.start():], re.I):
                    self.add("WARNING", "raise-errcode", self.pos_in(st, m.start()), "RAISE EXCEPTION without USING ERRCODE (callers cannot branch on P0001)")
            for m in re.finditer(r"(?:^|\b(?:THEN|ELSE|LOOP|BEGIN)\s+)(INSERT|UPDATE|DELETE|MERGE)\b", code, re.I):
                if st.code.upper().startswith(("CREATE", "DO ")):
                    break
                tail = code[m.start(1):]
                ret = re.search(r"\bRETURNING\b", tail, re.I)
                if ret and not re.search(r"\bINTO\b", tail[ret.end():], re.I) and self.in_plpgsql_body(st):
                    self.add("ERROR", "returning-no-into", self.pos_in(st, m.start(1)), "DML with RETURNING in PL/pgSQL needs INTO (or RETURN QUERY / FOR ... IN)")
            if re.search(r"\bNOT\s+IN\s*\(\s*SELECT\b", code, re.I):
                self.add("WARNING", "not-in-subquery", st.start, "NOT IN (SELECT ...) returns no rows when the subquery yields a NULL; use NOT EXISTS")

    def pos_in(self, st: Stmt, offset: int) -> int:
        return st.start + offset

    def in_plpgsql_body(self, st: Stmt) -> bool:
        for outer in self.s.statements():
            for a, b in outer.bodies:
                if a <= st.start < b:
                    head = self.s.code[outer.start : a]
                    return bool(re.match(r"DO\b", outer.code, re.I)) or bool(re.search(r"\bLANGUAGE\s+plpgsql\b", head + self.s.code[b : outer.end], re.I))
        return False

    def check_set_list(self, st: Stmt, tail: str, quals) -> None:
        stop = re.search(r"\b(FROM|WHERE|RETURNING)\b", tail, re.I)
        for item in split_top(tail[: stop.start()] if stop else tail):
            m = re.match(r"\s*([A-Za-z_]\w*)\.([A-Za-z_]\w*)\s*=", item)
            if m and (quals is None or m.group(1).lower() in quals):
                self.add("ERROR", "update-set-qualified", st.start, f"SET {m.group(1)}.{m.group(2)} = ...: target columns in SET are never qualified")

    # ---------------------------------------------------------------- transactions and CONCURRENTLY
    def check_transactions(self, top: list[Stmt]) -> None:
        in_txn = False
        conc = re.compile(r"\b(?:CREATE\s+(?:UNIQUE\s+)?INDEX|REINDEX\b.*?|DROP\s+INDEX|DETACH\s+PARTITION\b.*?)\s*\bCONCURRENTLY\b", re.I | re.S)
        for st in top:
            if re.match(r"(BEGIN|START\s+TRANSACTION)\b", st.code, re.I) and not re.match(r"BEGIN\s+ATOMIC\b", st.code, re.I):
                in_txn = True
            elif re.match(r"(COMMIT|END|ROLLBACK|ABORT)\b", st.code, re.I) and not re.match(r"ROLLBACK\s+TO\b", st.code, re.I):
                in_txn = False
            elif conc.search(st.code) and in_txn:
                self.add("ERROR", "concurrently-in-transaction", st.start, "CONCURRENTLY cannot run inside a transaction block")
            for a, b in st.bodies:
                if conc.search(self.s.code[a:b]):
                    self.add("ERROR", "concurrently-in-transaction", st.start, "CONCURRENTLY cannot run inside a function, procedure or DO block")

    # ---------------------------------------------------------------- tokens anywhere in code
    def check_tokens(self) -> None:
        code = self.s.code
        pg = int(self.cfg.get("pg_version", 19))
        rules = [
            (r"\b(?:VARCHAR|CHARACTER\s+VARYING)\s*\(\s*\d", "type-varchar", "varchar(n): use TEXT with a named CHECK (char_length(...))"),
            (r"\b(?:CHAR|CHARACTER|BPCHAR)\b(?!\s+VARYING)", "type-char", "char(n) pads with spaces: use TEXT"),
            (r"\bTIMESTAMP\b(?!\s*(?:\(\s*\d\s*\)\s*)?WITH\s+TIME\s+ZONE)", "type-timestamp", "timestamp without time zone: use TIMESTAMPTZ"),
            (r"\bTIMETZ\b|\bTIME\s+WITH\s+TIME\s+ZONE\b", "type-timetz", "timetz: use TIMESTAMPTZ"),
            (r"\bMONEY\b", "type-money", "money depends on lc_monetary: use NUMERIC(p, s)"),
            (r"\b(?:SMALL|BIG)?SERIAL[248]?\b", "type-serial", "serial: use GENERATED ALWAYS AS IDENTITY (or a UUID key)"),
        ]
        for pattern, rule, message in rules:
            for m in re.finditer(pattern, code, re.I):
                self.add("WARNING", rule, m.start(), message)
        uuid_default = str(self.cfg.get("uuid_default", "auto")).lower()
        for m in re.finditer(r"\b(uuid_generate_v[1-5]|gen_random_uuid|uuidv[47])\s*\(", code, re.I):
            fn = m.group(1).lower()
            if uuid_default != "auto":
                if fn != uuid_default:
                    self.add("WARNING", "uuid-default", m.start(), f"{fn}(): this project uses {uuid_default}()")
            elif pg >= 18 and fn != "uuidv7":
                self.add("WARNING", "uuid-default", m.start(), f"{fn}(): use uuidv7() on PostgreSQL 18+ (time-ordered keys)")
            elif pg < 18 and fn in ("uuidv7", "uuidv4"):
                self.add("ERROR", "uuid-default", m.start(), f"{fn}() needs PostgreSQL 18; below 18 use uuid_generate_v4() from uuid-ossp")
            elif pg < 18 and fn == "gen_random_uuid":
                self.add("WARNING", "uuid-default", m.start(), "below PostgreSQL 18 the house default is uuid_generate_v4() from uuid-ossp")
        fmode = self.cfg.get("function_case", "lower")
        for m in re.finditer(r"\b([A-Za-z_][A-Za-z0-9_]*)\s*\(", code):
            word = m.group(1)
            if word.lower() in BUILTINS and word != (word.lower() if fmode == "lower" else word.upper()):
                self.add("WARNING", "function-case", m.start(), f"built-in {word}(): write it {'lowercase' if fmode == 'lower' else 'UPPERCASE'}")
        for pos, ident in self.s.quoted:
            stmt_start = code.rfind(";", 0, pos)
            if re.search(r"CREATE\s+EXTENSION\b|ALTER\s+EXTENSION\b|DROP\s+EXTENSION\b", code[stmt_start + 1 : pos], re.I):
                continue
            self.add("WARNING", "quoted-identifier", pos, f'quoted identifier "{ident}": quoted names are case-sensitive; use unquoted snake_case')


# -------------------------------------------------------------------- driver
class UsageParser(argparse.ArgumentParser):
    """argparse exits 2 on bad arguments; the house standard uses 64."""

    def error(self, message: str) -> None:  # type: ignore[override]
        self.print_usage(sys.stderr)
        print(f"error: {message}", file=sys.stderr)
        sys.exit(64)


def find_config(path: str, cache: dict) -> str | None:
    d = os.path.dirname(os.path.abspath(path))
    while True:
        if d in cache:
            return cache[d]
        candidate = os.path.join(d, ".pgsql-lint.json")
        if os.path.isfile(candidate):
            cache[d] = candidate
            return candidate
        parent = os.path.dirname(d)
        if parent == d:
            cache[d] = None
            return None
        d = parent


def load_config(path: str | None) -> dict:
    cfg = dict(DEFAULTS)
    if path:
        with open(path, encoding="utf-8") as handle:
            data = json.load(handle)
        if not isinstance(data, dict):
            raise ValueError(f"{path}: top level must be a JSON object")
        cfg.update(data)
    return cfg


def collect(paths: list[str]) -> list[str]:
    files = []
    for p in paths:
        if os.path.isdir(p):
            for root, dirs, names in os.walk(p):
                dirs[:] = sorted(d for d in dirs if not d.startswith("."))
                files.extend(os.path.join(root, n) for n in sorted(names) if n.endswith(EXTENSIONS))
        elif os.path.isfile(p):
            files.append(p)
        else:
            raise FileNotFoundError(p)
    return files


def main(argv: list[str]) -> int:
    parser = UsageParser(prog="pgsql_lint.py", description="Lint PostgreSQL scripts against the house rules.")
    parser.add_argument("paths", nargs="+", metavar="file-or-dir")
    parser.add_argument("--pg-version", type=int, help="target PostgreSQL major (default 19, or the config's)")
    parser.add_argument("--config", help="use this JSON config instead of the nearest .pgsql-lint.json")
    parser.add_argument("--disable", action="append", default=[], metavar="CODE", help="skip a finding code; repeatable")
    parser.add_argument("--json", action="store_true", help="print findings as a JSON list")
    args = parser.parse_args(argv)

    try:
        files = collect(args.paths)
    except FileNotFoundError as exc:
        print(f"error: no such file or directory: {exc}", file=sys.stderr)
        return 64

    cache: dict = {}
    findings: list[Finding] = []
    for path in files:
        try:
            cfg = load_config(args.config or find_config(path, cache))
            with open(path, encoding="utf-8-sig") as handle:
                text = handle.read().replace("\r\n", "\n")
        except (OSError, ValueError) as exc:
            print(f"error: {exc}", file=sys.stderr)
            return 64
        if args.pg_version is not None:
            cfg["pg_version"] = args.pg_version
        cfg["disable"] = list(cfg.get("disable", [])) + args.disable
        findings.extend(Linter(path, text, cfg).run())

    if args.json:
        print(json.dumps([f.__dict__ for f in findings], indent=2))
    else:
        for f in findings:
            print(f"{f.level} {f.code} {f.path}:{f.line}: {f.message}")
        errors = sum(f.level == "ERROR" for f in findings)
        print(f"{len(files)} file(s), {errors} error(s), {len(findings) - errors} warning(s)")
    return 1 if findings else 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
