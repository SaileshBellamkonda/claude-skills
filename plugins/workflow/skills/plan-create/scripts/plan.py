"""plan.py - create, check and drive a plan set (groups of sequential tasks, no phases).

A plan set is a folder of Markdown files: README.md, 01-execution-rules.md, 02-target-structure.md, decisions.md,
log.md, groups/_conventions.md and one groups/Gnnn-<slug>.md per group. This single-file tool (Python 3.10+, standard
library only) creates the folder, validates it, regenerates the README tables, answers "what can start now" and edits
task marks without touching any field it does not own. Run it as `python3 -I plan.py ...`, never as `./plan.py`.

Usage:
  python3 -I plan.py new --slug S --title T [--root DIR] [--key-width 3] [--small] [--force]
  python3 -I plan.py validate [--root DIR | --file F] [--write] [--strict] [--fixture] [--codes F,H,...]
  python3 -I plan.py ready [--root DIR] [--lanes N]
  python3 -I plan.py status [--root DIR]
  python3 -I plan.py graph [--root DIR]
  python3 -I plan.py tick KEY --mark x|~|!|-|open [--result TEXT] [--replace-result] [--agent ID] [--date YYYY-MM-DD]
                      [--dry-run] [--root DIR]
  python3 -I plan.py group GKEY [--status S[:COMMIT]] [--base SHA] [--root DIR]
  python3 -I plan.py selftest
  python3 -I plan.py version

Subcommands:
  new       Scaffold a plan folder from ../assets/templates (skill copy only), copy this script to scripts/plan.py and
            the lane brief to briefs/lane-brief.md, create empty research/ and reports/ folders, write the repository's
            default branch into plan-config default-branch (origin/HEAD, else the current branch, else main with a
            stderr note), then run validate --write. --small writes one <root>.md instead. Without --root the folder
            is the .claude folder's plans/<slug> under the current directory.
  validate  Check the plan set (or one group file with --file) and print `CODE path:line: message` per finding, then
            `errors: N, warnings: M`. --write regenerates the README marker blocks first. --strict turns warnings
            into errors and also requires Risk and Rollback text. --fixture skips Paths existence and the presence
            checks for scripts/plan.py and briefs/lane-brief.md (the bundled example plan has neither).
  ready     Print the dispatchable tasks, one per line, ordered by Priority, Wave and key, capped at --lanes (default:
            plan-config lanes) and so that groups holding a [~] never exceed plan-config wip-groups. When nothing is
            ready it prints `nothing is ready ...` on stdout, then one indented reason line per group.
  status    Dashboard table, open questions, manual Verify count, WIP warnings.
  graph     Waves, critical path (longest Needs chain weighted by open tasks), a `critical (tie)` line for zero-slack
            groups off that chain, and slack per group (zero-slack groups are marked critical).
  tick      Mark one task (x done, ~ dispatched, ! blocked, - dropped, open) and write Result lines. Keeps every other
            field byte for byte, keeps the group header Status in step, regenerates the README tables. A repeated ~
            with --agent records a re-dispatch (a new Result line and a stderr note).
  group     Rewrite one group's header Status/Commit and/or Base line, then regenerate the README tables.
  selftest  Build fixtures in a temp directory and assert every check code fires; prints `selftest: N passed`.
  version   Print the tool version.

Check codes: F file set, H group header, T task fields and marks, D chain and Deps, N Needs graph and Wave, R README
tables, P Paths, O overlap, V Verify, S superseded decisions, Q open questions, C coverage (warning), Z caps and Size,
K forbidden tokens and unfilled placeholders (a warning), L links and anchors, W WIP (warning).

Exit codes: 0 ok (warnings allowed unless --strict), 1 errors or findings, 64 usage.
"""
from __future__ import annotations

import argparse
import contextlib
import datetime
import difflib
import fnmatch
import glob
import io
import os
import re
import shutil
import subprocess
import sys
import tempfile
from urllib.parse import unquote

PLAN_TOOL_VERSION = "1.0.0"

EM = "—"
ARROW = "→"
STATUSES = ("todo", "in progress", "blocked", "done", "dropped")
FIELD_ORDER = ("Trigger", "Objective", "Traces", "Deps", "Owner", "Size", "Paths", "Details", "Accept", "Verify",
               "Refs", "Open question", "Dropped", "Result")
REQUIRED_FIELDS = ("Objective", "Deps", "Owner", "Size", "Paths", "Accept", "Verify")
HEAD_ORDER = ("Name", "Goal", "Needs", "Wave", "Worktree", "Base", "Status", "User gate", "Conventions", "Priority",
              "Risk", "Rollback")
DEFAULT_CFG = {"key-width": "3", "task-cap": "12", "lanes": "3", "wip-groups": "3", "wip-age-days": "7",
               "start-rule": "strict", "branch-prefix": "track/worktree/", "default-branch": "main"}
CFG_INT = ("key-width", "task-cap", "lanes", "wip-groups", "wip-age-days")
README_BLOCKS = ("groups-table", "dashboard", "user-gates", "coverage")
REQUIRED_FILES = ("README.md", "01-execution-rules.md", "02-target-structure.md", "decisions.md", "log.md",
                  os.path.join("groups", "_conventions.md"))

TASK_RE = re.compile(r"^- \[( |~|x|!|-)\] \*\*(G\d+\.\d+)\*\* — (.+)$")
TASKLIKE_RE = re.compile(r"^- \[[^\]]*\] \*\*")
H1_RE = re.compile(r"^# (G\d+) — (.+?)\s*$")
GFILE_RE = re.compile(r"^(G\d+)-([a-z0-9][a-z0-9-]*)\.md$")
FIELD_RE = re.compile(r"^  ([A-Z][A-Za-z]*(?: [A-Za-z]+)?):(?: (.*))?$")
HEAD_LINE_RE = re.compile(r"^(Name|Goal|Needs|Wave|Worktree|Base|Status|User gate|Conventions|Priority|Risk|Rollback):"
                          r"(?: (.*))?$")
STATUS_LINE_RE = re.compile(r"^Status: (todo|in progress|blocked|done|dropped) {6}Commit: (—|[0-9a-f]{7,40})$")
KEY_RE = re.compile(r"^G\d+\.\d+$")
GKEY_RE = re.compile(r"^G\d+$")
FENCE_RE = re.compile(r"^ {0,3}(`{3,}|~{3,})")
HEADING_RE = re.compile(r"^ {0,3}#{1,6}\s+(.*?)\s*$")
LINK_RE = re.compile(r"\[[^\]]*\]\(([^)\s]*)(?:\s+\"[^\"]*\")?\)")
ENTRY_RE = re.compile(r"^- \*\*([A-Z]+\d+)\*\*(.*)$")
REQ_RE = re.compile(r"^- \*\*(R\d+)\*\*(.*)$")
VERIFY_CMD_RE = re.compile(r"^`[^`]+`\s*(?:→|->)\s*expect:\s*\S.*$")
VERIFY_MANUAL_RE = re.compile(r"^manual:\s*\S.*$")
DEP_ITEM_RE = re.compile(r"^(G\d+\.\d+)(?: \((predecessor|closes (G\d+))\))?$")
OWNER_RE = re.compile(r"^(coordinator|user|infra|agent:[a-z0-9][a-z0-9._-]*)$")
TRACE_RE = re.compile(r"^(R|D|P|AS)\d+$")
LANE_RE = re.compile(r"^[a-z0-9][a-z0-9._-]*$")
SHA_RE = re.compile(r"^[0-9a-f]{7,40}$")
DISPATCH_RE = re.compile(r"^dispatched (\d{4}-\d{2}-\d{2})\b")
DATE_RE = re.compile(r"^\d{4}-\d{2}-\d{2}$")

# Internal injection points (selftest only): "today" and the repository root used by the P check.
_ctx = {"today": None, "repo": None}


def today() -> datetime.date:
    return _ctx["today"] or datetime.date.today()


# ------------------------------------------------------------------------------------------------ diagnostics
class Diag:
    """Collects findings as (code, path, line, text, is_warning)."""

    def __init__(self):
        self.items = []

    def err(self, code, path, line, text):
        self.items.append((code, path, line or 0, text, False))

    def warn(self, code, path, line, text):
        self.items.append((code, path, line or 0, text, True))

    def result(self, strict=False, codes=None):
        """Returns (errors, warnings) as sorted lists of items after --strict promotion and --codes filtering."""
        errors, warnings = [], []
        for it in sorted(self.items, key=lambda x: (x[1], x[2], x[0], x[3])):
            if codes and it[0] not in codes:
                continue
            if it[4] and not strict:
                warnings.append(it)
            else:
                errors.append((it[0], it[1], it[2], it[3], False))
        return errors, warnings


def fmt_item(it):
    code, path, line, text, warn = it
    loc = f"{path}:{line}" if line else path
    return f"{code} {loc}: {'warning: ' if warn else ''}{text}"


# ------------------------------------------------------------------------------------------------ file I/O
class TextFile:
    """A text file as lines with the dominant line ending and BOM remembered for the write-back."""

    def __init__(self, text, eol="\n", bom=False):
        self.lines = text.split("\n")
        self.eol = eol
        self.bom = bom

    @property
    def text(self):
        return "\n".join(self.lines)


def read_text_file(path):
    """Returns (TextFile, None) or (None, message). Reads universal newlines and remembers the dominant ending."""
    try:
        with open(path, "rb") as fh:
            raw = fh.read()
    except OSError as exc:
        return None, f"cannot read: {exc.strerror or exc}"
    try:
        text = raw.decode("utf-8")
        problem = None
    except UnicodeDecodeError:
        text = raw.decode("utf-8", "replace")
        problem = "not valid UTF-8; re-save the file as UTF-8"
    bom = text.startswith("﻿")
    if bom:
        text = text[1:]
    crlf = text.count("\r\n")
    lf_only = text.count("\n") - crlf
    eol = "\r\n" if crlf > lf_only else "\n"
    text = text.replace("\r\n", "\n").replace("\r", "\n")
    return TextFile(text, eol, bom), problem


def write_text_file(path, text, eol="\n", bom=False):
    data = text.replace("\n", eol).encode("utf-8")
    if bom:
        data = b"\xef\xbb\xbf" + data
    parent = os.path.dirname(path)
    if parent:
        os.makedirs(parent, exist_ok=True)
    tmp = path + ".tmp"
    with open(tmp, "wb") as fh:
        fh.write(data)
    os.replace(tmp, path)


def relpath(root, path):
    return os.path.relpath(path, root).replace(os.sep, "/")


def walk_md(root):
    """All .md files under root as relative posix paths, sorted."""
    out = []
    for dirpath, dirnames, filenames in os.walk(root):
        dirnames[:] = sorted(d for d in dirnames if d not in (".git", "node_modules", "__pycache__"))
        for name in sorted(filenames):
            if name.endswith(".md"):
                out.append(relpath(root, os.path.join(dirpath, name)))
    return out


def git_toplevel(path):
    """Git toplevel of path, or None when git is missing or path is outside a repository."""
    try:
        res = subprocess.run(["git", "-C", path, "rev-parse", "--show-toplevel"], capture_output=True, text=True,
                             timeout=20)
    except (OSError, subprocess.SubprocessError):
        return None
    if res.returncode != 0:
        return None
    top = res.stdout.strip()
    return top or None


# ------------------------------------------------------------------------------------------------ markdown helpers
def fence_flags(lines):
    """True for every line inside a fenced code block, fence lines included."""
    flags = [False] * len(lines)
    fence = None
    for i, line in enumerate(lines):
        m = FENCE_RE.match(line)
        if m:
            tok = m.group(1)
            if fence is None:
                fence = (tok[0], len(tok))
                flags[i] = True
                continue
            if tok[0] == fence[0] and len(tok) >= fence[1] and line.strip() == tok:
                flags[i] = True
                fence = None
                continue
        flags[i] = fence is not None
    return flags


def skip_flags(lines):
    """True for lines inside fenced code or inside a multi-line HTML comment."""
    flags = fence_flags(lines)
    in_comment = False
    for i, line in enumerate(lines):
        if flags[i]:
            continue
        if in_comment:
            flags[i] = True
            if "-->" in line:
                in_comment = False
        elif "<!--" in line and "-->" not in line.split("<!--", 1)[1]:
            flags[i] = True
            in_comment = True
    return flags


def find_block(lines, name, flags):
    """(begin_index, end_index) of a marker block, or None when the pair is missing or unbalanced."""
    begin, end = f"<!-- {name}:begin -->", f"<!-- {name}:end -->"
    bi = None
    for i, line in enumerate(lines):
        if flags[i]:
            continue
        s = line.strip()
        if s == begin and bi is None:
            bi = i
        elif s == end and bi is not None:
            return bi, i
    return None


def gh_slug(text):
    text = re.sub(r"\[([^\]]*)\]\([^)]*\)", r"\1", text)
    text = re.sub(r"\s+#+\s*$", "", text).replace("`", "").replace("*", "").lower()
    return "".join(c for c in text if c.isalnum() or c in " -_").replace(" ", "-")


def md_anchors(lines):
    flags = fence_flags(lines)
    seen, out = {}, set()
    for i, line in enumerate(lines):
        if flags[i]:
            continue
        m = HEADING_RE.match(line)
        if m:
            s = gh_slug(m.group(1))
            n = seen.get(s, 0)
            seen[s] = n + 1
            out.add(s if n == 0 else f"{s}-{n}")
    return out


def strip_inline_code(line):
    return re.sub(r"(`+)(?:(?!\1).)+?\1", lambda m: " " * len(m.group(0)), line)


def cell(text):
    return str(text).replace("|", "\\|")


def norm_path(p):
    p = p.strip().replace("\\", "/")
    while p.startswith("./"):
        p = p[2:]
    return p.rstrip("/")


def has_glob(p):
    return any(ch in p for ch in "*?[")


def paths_overlap(a, b):
    a, b = norm_path(a), norm_path(b)
    if not a or not b:
        return False
    if a == b or a.startswith(b + "/") or b.startswith(a + "/"):
        return True
    if has_glob(a) and fnmatch.fnmatchcase(b, a):
        return True
    return has_glob(b) and fnmatch.fnmatchcase(a, b)


# ------------------------------------------------------------------------------------------------ model
class Field:
    __slots__ = ("name", "idx", "end", "value", "cont")

    def __init__(self, name, idx, value):
        self.name = name
        self.idx = idx
        self.end = idx
        self.value = (value or "").strip()
        self.cont = []

    @property
    def line(self):
        return self.idx + 1

    def text(self):
        return " ".join([self.value] + [c.strip() for c in self.cont]).strip()


class Task:
    def __init__(self, key, mark, summary, idx, group):
        self.key = key
        self.mark = mark
        self.summary = summary
        self.idx = idx
        self.end = idx
        self.group = group
        self.fields = []
        self.pre = []

    @property
    def line(self):
        return self.idx + 1

    def field(self, name):
        for f in self.fields:
            if f.name == name:
                return f
        return None

    def all(self, name):
        return [f for f in self.fields if f.name == name]

    def text(self, name):
        f = self.field(name)
        return f.text() if f else None


class Group:
    def __init__(self, key, slug, rel, path, tf):
        self.key = key
        self.slug = slug
        self.rel = rel
        self.path = path
        self.tf = tf
        self.title = ""
        self.hdr = {}
        self.hdr_raw = {}
        self.hdr_line = {}
        self.needs = []
        self.tasks = []
        self.tasks_idx = None
        self.dormant = bool(slug and slug.endswith("-dormant"))

    def value(self, name, default=None):
        return self.hdr.get(name, default)

    @property
    def derived(self):
        return derive_status([t.mark for t in self.tasks], self.dormant)

    @property
    def num(self):
        return int(self.key[1:])


def derive_status(marks, dormant=False):
    """Status derived from task marks: done, dropped, blocked, in progress or todo."""
    if not marks:
        return "todo"
    if all(m in "x-" for m in marks):
        return "dropped" if all(m == "-" for m in marks) else "done"
    open_marks = [m for m in marks if m not in "x-"]
    if dormant or all(m == "!" for m in open_marks):
        return "blocked"
    if "~" in marks or "x" in marks:
        return "in progress"
    return "todo"


# ------------------------------------------------------------------------------------------------ loader
class Plan:
    """A parsed plan set (or, with small=True, one group file). Findings from parsing land in self.diag."""

    def __init__(self, root, strict=False, fixture=False, overlay=None):
        self.root = root
        self.strict = strict
        self.fixture = fixture
        self.overlay = overlay or {}
        self.diag = Diag()
        self.small = False
        self.cfg = dict(DEFAULT_CFG)
        self.shared = []
        self.forbidden = []
        self.future = []
        self.groups = {}
        self.tasks = {}
        self.reqs = {}
        self.decs = {}
        self.files = {}
        self.conv_anchors = set()
        self.needs = {}
        self.trans = {}
        self.waves = {}
        self.cycle = []
        self.order = []

    # -- file access
    def exists(self, rel):
        path = os.path.join(self.root, rel)
        return path in self.overlay or os.path.isfile(path)

    def read(self, rel):
        if rel in self.files:
            return self.files[rel]
        path = os.path.join(self.root, rel)
        tf = self.overlay.get(path)
        if tf is None:
            if not os.path.isfile(path):
                return None
            tf, problem = read_text_file(path)
            if tf is None:
                self.diag.err("F", rel, 0, problem)
                return None
            if problem:
                self.diag.err("F", rel, 0, problem)
        self.files[rel] = tf
        return tf

    @property
    def cfg_int(self):
        out = {}
        for k in CFG_INT:
            try:
                out[k] = int(self.cfg[k])
            except (KeyError, ValueError):
                out[k] = int(DEFAULT_CFG[k])
        return out

    # -- loading
    def load(self):
        d = self.diag
        for name in REQUIRED_FILES:
            rel = name.replace(os.sep, "/")
            if not self.exists(rel):
                d.err("F", rel, 0, "missing; create it from the matching template in assets/templates")
        if not self.fixture:
            for rel, what in (("scripts/plan.py", "run `plan.py new` or copy the script from the skill"),
                              ("briefs/lane-brief.md", "copy briefs/lane-brief.md.template from the skill")):
                if not self.exists(rel):
                    d.err("F", rel, 0, f"missing; {what}")
        self.parse_config()
        self.parse_shared_forbidden()
        self.parse_future()
        self.parse_decisions()
        self.parse_requirements()
        self.parse_conventions()
        self.load_groups()
        self.build_graph()

    def block(self, rel, name):
        tf = self.read(rel)
        if tf is None:
            return None
        found = find_block(tf.lines, name, fence_flags(tf.lines))
        if found is None:
            self.diag.err("F", rel, 0, f"marker block '{name}' is missing or unbalanced; restore the lines "
                          f"<!-- {name}:begin --> and <!-- {name}:end -->")
        return found

    def block_items(self, rel, name):
        """Backticked list items of a marker block as (value, line)."""
        found = self.block(rel, name)
        if not found:
            return None
        tf = self.read(rel)
        out = []
        for i in range(found[0] + 1, found[1]):
            m = re.match(r"^\s*-\s+`(.+)`\s*$", tf.lines[i])
            if m:
                out.append((m.group(1), i + 1))
        return out

    def parse_config(self):
        rel = "01-execution-rules.md"
        found = self.block(rel, "plan-config")
        if not found:
            return
        tf = self.read(rel)
        for i in range(found[0] + 1, found[1]):
            s = re.sub(r"\s+#.*$", "", tf.lines[i]).strip()
            if not s or s.startswith("<!--"):
                continue
            m = re.match(r"^([a-z-]+):\s*(.*)$", s)
            if not m or m.group(1) not in DEFAULT_CFG:
                self.diag.err("F", rel, i + 1, f"plan-config line '{s[:50]}' is not 'key: value' with a known key "
                              f"({', '.join(DEFAULT_CFG)})")
                continue
            key, val = m.group(1), m.group(2).strip()
            if key in CFG_INT and not (val.isdigit() and int(val) >= 1):
                self.diag.err("F", rel, i + 1, f"plan-config {key} must be a positive integer (got '{val}')")
                continue
            if key == "start-rule" and val not in ("strict", "relaxed"):
                self.diag.err("F", rel, i + 1, "plan-config start-rule must be 'strict' or 'relaxed'")
                continue
            if not val:
                self.diag.err("F", rel, i + 1, f"plan-config {key} needs a value")
                continue
            self.cfg[key] = val

    def parse_shared_forbidden(self):
        rel = "01-execution-rules.md"
        items = self.block_items(rel, "shared-files")
        self.shared = [norm_path(v) for v, _ in (items or [])]
        items = self.block_items(rel, "forbidden-tokens")
        for val, line in items or []:
            try:
                self.forbidden.append((val, re.compile(val)))
            except re.error as exc:
                self.diag.err("F", rel, line, f"forbidden-tokens regex `{val}` does not compile ({exc}); fix or "
                              "remove it")

    def parse_future(self):
        items = self.block_items("02-target-structure.md", "future-roots")
        self.future = [norm_path(v) for v, _ in (items or [])]

    def parse_decisions(self):
        tf = self.read("decisions.md")
        if tf is None:
            return
        lines = tf.lines
        flags = skip_flags(lines)
        section, cur = "", None
        for i, line in enumerate(lines):
            if flags[i]:
                cur = None
                continue
            hm = re.match(r"^#{1,6}\s+(.*?)\s*$", line)
            if hm:
                section, cur = hm.group(1), None
                continue
            em = ENTRY_RE.match(line)
            if em:
                did = em.group(1)
                if did in self.decs:
                    self.diag.err("S", "decisions.md", i + 1, f"{did} is defined twice; ids are never reused, give "
                                  "the new entry the next free number")
                    cur = None
                    continue
                cur = {"id": did, "line": i + 1, "text": em.group(2).strip(), "section": section}
                self.decs[did] = cur
                continue
            if not line.strip():
                cur = None
            elif cur is not None and line[:1] in (" ", "\t"):
                cur["text"] += " " + line.strip()
        for did, e in self.decs.items():
            sm = re.search(r"\(superseded by ([A-Z]+\d+)\)", e["text"])
            e["superseded"] = sm.group(1) if sm else None
            qm = re.match(r"^\s*\[(open|answered[^\]]*)\]", e["text"])
            e["qstate"] = None
            e["answer"] = None
            if did.startswith("Q") and qm:
                e["qstate"] = "open" if qm.group(1) == "open" else "answered"
                am = re.search(r"([A-Z]+\d+)", qm.group(1))
                e["answer"] = am.group(1) if am else None
            if e["superseded"] and e["superseded"] not in self.decs:
                self.diag.err("S", "decisions.md", e["line"], f"{did} is superseded by {e['superseded']}, which is "
                              "not in decisions.md; add that entry")
            if e["answer"] and e["answer"] not in self.decs:
                self.diag.err("S", "decisions.md", e["line"], f"{did} points at {e['answer']}, which is not in "
                              "decisions.md; record the answer as a D entry")

    def parse_requirements(self):
        tf = self.read("02-target-structure.md")
        if tf is None:
            return
        flags = skip_flags(tf.lines)
        for i, line in enumerate(tf.lines):
            if flags[i]:
                continue
            m = REQ_RE.match(line)
            if m:
                if m.group(1) in self.reqs:
                    self.diag.err("S", "02-target-structure.md", i + 1, f"{m.group(1)} is defined twice; ids are "
                                  "never reused")
                else:
                    self.reqs[m.group(1)] = i + 1

    def parse_conventions(self):
        tf = self.read("groups/_conventions.md")
        if tf is not None:
            self.conv_anchors = md_anchors(tf.lines)

    def load_groups(self):
        gdir = os.path.join(self.root, "groups")
        names = []
        if os.path.isdir(gdir):
            names = sorted(os.listdir(gdir))
        keyed = []
        for name in names:
            rel = f"groups/{name}"
            if name == "_conventions.md":
                continue
            m = GFILE_RE.match(name)
            if not m or not os.path.isfile(os.path.join(gdir, name)):
                self.diag.err("F", rel, 0, "unknown entry in groups/; only _conventions.md and Gnnn-<slug>.md "
                              "files belong here (move notes to research/)")
                continue
            keyed.append((int(m.group(1)[1:]), name, m.group(1), m.group(2)))
        keyed.sort()
        width = self.cfg_int["key-width"]
        for _, name, fkey, fslug in keyed:
            rel = f"groups/{name}"
            if fkey in self.groups:
                self.diag.err("F", rel, 0, f"another file already holds group {fkey}; keys are unique")
                continue
            if len(fkey) - 1 != width:
                self.diag.err("F", rel, 0, f"key {fkey} has {len(fkey) - 1} digits but plan-config key-width is "
                              f"{width}; renumber the group or change key-width")
            tf = self.read(rel)
            if tf is None:
                continue
            g = parse_group(self, os.path.join(self.root, rel), rel, tf, fkey, fslug)
            self.groups[fkey] = g
        if not self.groups:
            self.diag.err("F", "groups/", 0, "no groups/Gnnn-<slug>.md file; a plan set needs at least one group")

    def build_graph(self):
        keys = list(self.groups)
        self.needs = {k: [n for n in self.groups[k].needs if n in self.groups] for k in keys}
        rev = {k: [] for k in keys}
        indeg = {k: len(self.needs[k]) for k in keys}
        for k in keys:
            for n in self.needs[k]:
                rev[n].append(k)
        queue = sorted(k for k in keys if indeg[k] == 0)
        order = []
        while queue:
            k = queue.pop(0)
            self.waves[k] = 1 + max((self.waves[n] for n in self.needs[k]), default=0)
            order.append(k)
            for s in rev[k]:
                indeg[s] -= 1
                if indeg[s] == 0:
                    queue.append(s)
            queue.sort()
        self.cycle = [k for k in keys if k not in self.waves]
        self.topo = order
        for k in keys:
            seen, stack = set(), list(self.needs[k])
            while stack:
                n = stack.pop()
                if n in seen:
                    continue
                seen.add(n)
                stack.extend(self.needs.get(n, []))
            self.trans[k] = seen
        self.order = sorted(keys, key=lambda k: (self.wave_of(k), k))

    def wave_of(self, key):
        if key in self.waves:
            return self.waves[key]
        w = self.groups[key].value("Wave", "")
        return int(w) if str(w).isdigit() else 10 ** 6

    def next_task(self, g):
        """First open ([ ]) task of g if its group may start and the task's Deps are closed, else None."""
        if g.derived in ("done", "dropped", "blocked") or g.dormant or not self.needs_met(g):
            return None
        for t in g.tasks:
            if t.mark in "x-!":
                continue
            if t.mark == "~":
                return None
            return t if self.deps_closed(t) else None
        return None

    def needs_met(self, g):
        relaxed = self.cfg["start-rule"] == "relaxed"
        for n in g.needs:
            ng = self.groups.get(n)
            if ng is None:
                return False
            if relaxed:
                if any(t.mark == " " for t in ng.tasks):
                    return False
            elif ng.derived not in ("done", "dropped"):
                return False
        return True

    def deps_closed(self, t):
        """True when every Deps key is [x] or [-]; under relaxed start a `(closes ...)` key may also be [~]."""
        relaxed = self.cfg["start-rule"] == "relaxed"
        deps, _ = parse_deps(t.text("Deps") or EM)
        for key, ann, _closes in deps or []:
            dt = self.tasks.get(key)
            if dt is None:
                return False
            if dt.mark not in "x-" and not (relaxed and ann == "closes" and dt.mark == "~"):
                return False
        return True


def parse_group(plan, path, rel, tf, fkey, fslug):
    """Parse one group file; structural findings (H, T) go to plan.diag."""
    d = plan.diag
    lines = tf.lines
    g = Group(fkey, fslug, rel, path, tf)
    h1 = H1_RE.match(lines[0]) if lines else None
    if not h1:
        d.err("H", rel, 1, "the first line must be `# Gnnn — Title` (em dash); fix the heading")
        g.h1_key = None
    else:
        g.h1_key, g.title = h1.group(1), h1.group(2)
        if fkey and g.h1_key != fkey:
            d.err("H", rel, 1, f"H1 key {g.h1_key} does not match the file key {fkey}; make them equal")
    if not g.key:
        g.key = g.h1_key
    # header block: lines after the H1 up to the first blank line
    i, hdr_lines = 1, []
    while i < len(lines) and lines[i].strip() != "":
        hdr_lines.append((i, lines[i]))
        i += 1
    file_order = []
    for idx, text in hdr_lines:
        hm = HEAD_LINE_RE.match(text)
        if hm:
            name = hm.group(1)
            if name in g.hdr:
                d.err("H", rel, idx + 1, f"header field '{name}:' appears twice; keep one")
                continue
            g.hdr[name] = (hm.group(2) or "").strip()
            g.hdr_raw[name] = text
            g.hdr_line[name] = idx + 1
            file_order.append(name)
        else:
            d.err("H", rel, idx + 1, f"unexpected header line '{text[:50]}'; the header holds exactly: "
                  f"{', '.join(HEAD_ORDER)}")
    expected = [n for n in HEAD_ORDER if n in g.hdr]
    if file_order != expected:
        bad = next((n for n, e in zip(file_order, expected) if n != e), file_order[0] if file_order else "")
        d.err("H", rel, g.hdr_line.get(bad, 2), "header fields are out of order; the order is "
              + ", ".join(HEAD_ORDER))
    for name in HEAD_ORDER:
        if name not in g.hdr:
            d.err("H", rel, 2, f"header field '{name}:' is missing; add it in its place "
                  f"({', '.join(HEAD_ORDER)})")
    needs = g.hdr.get("Needs", EM)
    g.needs = []
    if needs not in (EM, ""):
        g.needs = [x.strip() for x in needs.split(",") if GKEY_RE.match(x.strip())]
    # tasks
    for j, line in enumerate(lines):
        if line.strip() == "## Tasks":
            g.tasks_idx = j
            break
    if g.tasks_idx is None:
        d.err("T", rel, 1, "no `## Tasks` heading; add it after the header block")
        return g
    flags = fence_flags(lines)
    end = len(lines)
    for j in range(g.tasks_idx + 1, len(lines)):
        if not flags[j] and re.match(r"^#{1,2} ", lines[j]):
            end = j
            break
    cur = last = None
    for j in range(g.tasks_idx + 1, end):
        line = lines[j]
        if line.strip() == "":
            cur = last = None
            continue
        tm = TASK_RE.match(line)
        if tm:
            mark, tkey, summary = tm.groups()
            cur = Task(tkey, mark, summary, j, g)
            last = None
            expect = fkey or g.h1_key
            if expect and tkey.split(".")[0] != expect:
                d.err("T", rel, j + 1, f"{tkey} does not belong in the file of {expect}; keys start with the group key")
            if tkey in plan.tasks:
                d.err("T", rel, j + 1, f"{tkey} is listed twice; task keys are unique and never reused")
            else:
                plan.tasks[tkey] = cur
            g.tasks.append(cur)
            continue
        if TASKLIKE_RE.match(line):
            d.err("T", rel, j + 1, "malformed task line; use `- [ ] **Gnnn.i** — summary` with the mark one of "
                  "space, ~, x, !, -")
            cur = last = None
            continue
        if cur is None:
            d.err("T", rel, j + 1, "unexpected text in the Tasks section; it holds only task blocks separated by "
                  "blank lines (put prose above the Tasks heading)")
            continue
        cur.end = j
        if line.startswith("    "):
            if last is None:
                cur.pre.append(line)
                d.err("T", rel, j + 1, "continuation line before any field; indent fields by 2 spaces")
            else:
                last.cont.append(line)
                last.end = j
            continue
        fm = FIELD_RE.match(line)
        if fm:
            last = Field(fm.group(1), j, fm.group(2))
            cur.fields.append(last)
            continue
        d.err("T", rel, j + 1, f"unexpected line '{line.strip()[:50]}' in a task block; fields are indented 2 "
              "spaces and continuation lines 4")
        if last is not None:
            last.cont.append(line)
            last.end = j
        else:
            cur.pre.append(line)
    return g


# ------------------------------------------------------------------------------------------------ field parsers
def parse_deps(text):
    """([(key, annotation, closes_group)], error) for a Deps value."""
    t = text.strip()
    if t in (EM, ""):
        return [], None
    out = []
    for part in t.split(","):
        m = DEP_ITEM_RE.match(part.strip())
        if not m:
            return None, (f"Deps entry '{part.strip()[:40]}' must be a task key, optionally followed by "
                          "(predecessor) or (closes Gnnn)")
        out.append((m.group(1), m.group(2) and ("predecessor" if m.group(2) == "predecessor" else "closes"),
                    m.group(3)))
    return out, None


def parse_paths(text):
    """([(path, is_new)], error) for a Paths value: backticked entries, `;` or `,` separators, optional `new:`."""
    t = text.strip()
    if t in (EM, ""):
        return [], None
    out, pos, is_new = [], 0, False
    while pos < len(t):
        m = re.compile(r"[\s;,]+").match(t, pos)
        if m:
            pos = m.end()
            continue
        if t.startswith("new:", pos):
            is_new = True
            pos += 4
            continue
        m = re.compile(r"`([^`]+)`").match(t, pos)
        if not m:
            return None, f"Paths has unexpected text near '{t[pos:pos + 25]}'; use backticked paths and `new:`"
        out.append((m.group(1).strip(), is_new))
        pos = m.end()
    return out, None


def verify_items(field):
    items = []
    if field.value:
        items.append(field.value)
    for c in field.cont:
        s = c.strip()
        if not s:
            continue
        if s.startswith("- "):
            items.append(s[2:].strip())
        elif items:
            items[-1] += " " + s
        else:
            items.append(s)
    return items


def trace_ids(text):
    t = text.strip()
    if t in (EM, ""):
        return []
    return [x.strip() for x in t.split(",") if x.strip()]


# ------------------------------------------------------------------------------------------------ checks
def check_headers(plan):
    d = plan.diag
    for g in plan.groups.values():
        rel, hv = g.rel, g.hdr
        line = lambda name: g.hdr_line.get(name, 2)  # noqa: E731
        for name in ("Name", "Goal", "User gate"):
            if name in hv and not hv[name]:
                d.err("H", rel, line(name), f"'{name}:' is empty; write the value or {EM}")
        if "Needs" in hv and hv["Needs"] not in (EM,):
            bad = [x.strip() for x in hv["Needs"].split(",") if not GKEY_RE.match(x.strip())]
            if bad or not hv["Needs"]:
                d.err("H", rel, line("Needs"), f"Needs must be {EM} or a comma list of group keys like G002, G004 "
                      f"(got '{hv['Needs'][:40]}')")
        if "Wave" in hv and not hv["Wave"].isdigit():
            d.err("H", rel, line("Wave"), f"Wave must be a whole number (got '{hv['Wave'][:20]}')")
        if "Worktree" in hv and not (hv["Worktree"] == "coordinator" or LANE_RE.match(hv["Worktree"])):
            d.err("H", rel, line("Worktree"), "Worktree must be 'coordinator' or a lane name of lowercase letters, "
                  "digits, '.', '_' and '-' (the branch is branch-prefix + lane)")
        if "Base" in hv and not (hv["Base"] == EM or SHA_RE.match(hv["Base"])):
            d.err("H", rel, line("Base"), f"Base must be {EM} or a commit SHA (7-40 hex characters); set it with "
                  "`plan.py group Gnnn --base SHA`")
        g.status_hdr = g.commit = None
        if "Status" in hv:
            m = STATUS_LINE_RE.match(g.hdr_raw["Status"])
            if not m:
                d.err("H", rel, line("Status"), "Status line must read `Status: <todo|in progress|blocked|done|"
                      f"dropped>` + exactly 6 spaces + `Commit: <sha|{EM}>`")
            else:
                g.status_hdr, g.commit = m.group(1), m.group(2)
                derived = g.derived
                if g.status_hdr != derived:
                    d.err("H", rel, line("Status"), f"Status says '{g.status_hdr}' but the task marks derive "
                          f"'{derived}'; run `plan.py group {g.key} --status {derived}` (tick does this itself)")
                if g.status_hdr == "done" and g.commit == EM:
                    d.warn("H", rel, line("Status"), f"{g.key} is done without a Commit; record it with `plan.py "
                           f"group {g.key} --status done:<sha>`")
        if "Conventions" in hv:
            v = hv["Conventions"]
            m = re.fullmatch(r"_conventions\.md#([a-z0-9_-]+)", v)
            if plan.small and v == EM:
                pass
            elif not m:
                d.err("H", rel, line("Conventions"), "Conventions must read `_conventions.md#<anchor>` where the "
                      "anchor is a '##' heading of groups/_conventions.md")
            elif not plan.small and plan.exists("groups/_conventions.md") and m.group(1) not in plan.conv_anchors:
                d.err("H", rel, line("Conventions"), f"anchor '{m.group(1)}' matches no '##' heading in "
                      "groups/_conventions.md; add the family section or fix the anchor")
        if "Priority" in hv and not re.match(r"^(core|adjacent|later)\b", hv["Priority"]):
            d.err("H", rel, line("Priority"), "Priority must start with core, adjacent or later (then free notes)")
        for name in ("Risk", "Rollback"):
            if name in hv:
                if not hv[name]:
                    d.err("H", rel, line(name), f"'{name}:' is empty; write the pre-mortem text, or {EM} until it runs")
                elif hv[name] == EM and plan.strict:
                    d.err("H", rel, line(name), f"--strict: '{name}:' still {EM}; fill it from the pre-mortem")
        pm = re.search(r"-part(\d+)$", g.slug or "")
        if pm:
            tm = re.search(r"\(part (\d+) of (\d+)\)$", g.title)
            if not tm or int(tm.group(1)) != int(pm.group(1)) or int(tm.group(2)) < int(tm.group(1)):
                d.err("H", rel, 1, f"a -part{pm.group(1)} group's title must end with `(part {pm.group(1)} of n)` "
                      "where n is the number of parts")


def check_tasks(plan):
    d = plan.diag
    cap = plan.cfg_int["task-cap"]
    have_dec = plan.exists("decisions.md")
    have_req = plan.exists("02-target-structure.md")
    for g in plan.groups.values():
        rel = g.rel
        if not g.tasks:
            d.err("T", rel, g.tasks_idx + 1 if g.tasks_idx is not None else 1, f"{g.key} holds no task; add at least "
                  "one task block under `## Tasks`")
        if len(g.tasks) > cap:
            d.err("Z", rel, g.tasks[cap].line, f"{g.key} has {len(g.tasks)} task keys (cap {cap}, dropped keys "
                  f"count); split it into -part groups")
        tilde = [t for t in g.tasks if t.mark == "~"]
        for t in tilde[1:]:
            d.err("T", rel, t.line, f"{t.key} is a second [~] in {g.key}; at most one task per group is in flight")
        for pos, t in enumerate(g.tasks):
            if g.dormant and t.mark != "!":
                d.err("T", rel, t.line, f"{t.key} sits in a dormant group, so its mark must be [!]; rename the file "
                      "or mark it blocked")
            if t.mark in "x~":
                for e in g.tasks[:pos]:
                    if e.mark in " ~":
                        d.err("T", rel, t.line, f"{t.key} is marked '{t.mark}' while earlier task {e.key} is still "
                              f"open; tasks run in file order (reopen {t.key} or finish {e.key})")
                        break
            seen, last_pos, ordered = set(), -1, True
            for f in t.fields:
                if f.name not in FIELD_ORDER:
                    d.err("T", rel, f.line, f"unknown field '{f.name}:'; allowed fields are "
                          + ", ".join(FIELD_ORDER))
                    continue
                p = FIELD_ORDER.index(f.name)
                if f.name != "Result" and f.name in seen:
                    d.err("T", rel, f.line, f"field '{f.name}:' appears twice in {t.key}")
                if p < last_pos and ordered:
                    ordered = False
                    d.err("T", rel, f.line, f"field '{f.name}:' is out of order in {t.key}; the order is "
                          + ", ".join(FIELD_ORDER))
                seen.add(f.name)
                last_pos = max(last_pos, p)
            for name in REQUIRED_FIELDS:
                if name not in seen:
                    d.err("T", rel, t.line, f"{t.key} is missing the required field '{name}:'")
            trig, drop = t.field("Trigger"), t.field("Dropped")
            if t.mark == "!" and trig is None:
                d.err("T", rel, t.line, f"{t.key} is blocked [!] and needs a `Trigger:` field that says what wakes "
                      "it (use `tick --mark ! --result TEXT`)")
            if t.mark != "!" and trig is not None:
                d.err("T", rel, trig.line, f"{t.key} has a Trigger but is not [!]; remove the Trigger or mark the "
                      "task blocked")
            if t.mark == "-" and drop is None:
                d.err("T", rel, t.line, f"{t.key} is dropped [-] and needs a `Dropped:` field with the reason (use "
                      "`tick --mark - --result TEXT`)")
            if t.mark != "-" and drop is not None:
                d.err("T", rel, drop.line, f"{t.key} has a Dropped field but is not [-]; remove it or drop the task")
            for name in ("Objective", "Accept"):
                f = t.field(name)
                if f is not None and not f.text():
                    d.err("T", rel, f.line, f"'{name}:' is empty; state the observable end state")
            f = t.field("Owner")
            if f is not None and not OWNER_RE.match(f.text()):
                d.err("T", rel, f.line, "Owner must be coordinator, user, infra or agent:<role> (lowercase)")
            f = t.field("Size")
            if f is not None:
                if f.text() == "L":
                    d.err("Z", rel, f.line, f"{t.key} is Size L; split it into S or M tasks")
                elif f.text() not in ("S", "M"):
                    d.err("T", rel, f.line, "Size must be S or M (L is forbidden: split the task)")
            f = t.field("Paths")
            if f is not None:
                _, perr = parse_paths(f.text())
                if perr:
                    d.err("T", rel, f.line, perr)
            f = t.field("Traces")
            if f is not None:
                for tid in trace_ids(f.text()):
                    if not TRACE_RE.match(tid):
                        d.err("T", rel, f.line, f"Traces entry '{tid}' must be an R, D, P or AS id (or {EM}); cite "
                              "hazards and risks in Details or Risk")
                    elif plan.small:
                        continue
                    elif tid.startswith("R"):
                        if have_req and tid not in plan.reqs:
                            d.err("T", rel, f.line, f"{tid} is not a requirement in 02-target-structure.md; add it "
                                  "or fix the trace")
                    elif have_dec and tid not in plan.decs:
                        d.err("T", rel, f.line, f"{tid} is not in decisions.md; record it or fix the trace")
                    elif have_dec and plan.decs[tid]["superseded"]:
                        d.err("S", rel, f.line, f"{t.key} traces {tid}, which decisions.md marks (superseded by "
                              f"{plan.decs[tid]['superseded']}); trace the new entry instead")
            f = t.field("Verify")
            if f is not None:
                items = verify_items(f)
                if not items:
                    d.err("V", rel, f.line, f"{t.key} has an empty Verify; write `` `command` {ARROW} expect: "
                          "result`` or `manual: what to check`")
                for it in items:
                    if not (VERIFY_CMD_RE.match(it) or VERIFY_MANUAL_RE.match(it)):
                        d.err("V", rel, f.line, f"Verify item '{it[:70]}' is not executable; write `` `command` "
                              f"{ARROW} expect: result`` or `manual: what to check`")
            f = t.field("Open question")
            if f is not None:
                if t.mark in " ~":
                    d.warn("Q", rel, f.line, f"{t.key} has an open question and is not Ready; answer it (record a D "
                           "entry), then remove the field")
                if not plan.small and have_dec:
                    for qid in re.findall(r"\bQ\d+\b", f.text()):
                        if qid not in plan.decs:
                            d.err("Q", rel, f.line, f"{qid} is not in decisions.md; add it under Open questions")


def check_deps(plan):
    d = plan.diag
    fm = plan.small
    for g in plan.groups.values():
        rel = g.rel
        live = [t for t in g.tasks if t.mark != "!"]
        pos_of = {t.key: i for i, t in enumerate(g.tasks)}
        if not g.dormant:
            for n in g.needs:
                ng = plan.groups.get(n)
                if ng is not None and ng.dormant and not fm:
                    d.err("D", rel, g.hdr_line.get("Needs", 2), f"{g.key} lists dormant group {n} in Needs; a dormant "
                          "group blocks nothing, remove the edge")
        for t in g.tasks:
            f = t.field("Deps")
            if f is None:
                continue
            deps, perr = parse_deps(f.text())
            if perr:
                d.err("D", rel, f.line, perr)
                continue
            for key, ann, closes in deps:
                dt = plan.tasks.get(key)
                if dt is None:
                    if not (fm and key.split(".")[0] != g.key):
                        d.err("D", rel, f.line, f"Deps names {key}, which does not exist; fix the key")
                    continue
                if dt.group is g:
                    if pos_of[key] >= pos_of[t.key]:
                        d.err("D", rel, f.line, f"{t.key} depends on {key}, which is not earlier in the group; Deps "
                              "may only name earlier tasks")
                elif not fm and dt.group.key not in plan.trans.get(g.key, set()):
                    d.err("D", rel, f.line, f"{key} belongs to {dt.group.key}, which is not in the (transitive) "
                          f"Needs of {g.key}; add the Needs edge or drop the dependency")
            if t.mark == "!":
                continue
            li = live.index(t)
            if li > 0:
                pred = live[li - 1]
                hit = [x for x in deps if x[0] == pred.key]
                if not hit:
                    d.err("D", rel, f.line, f"{t.key} must name its predecessor {pred.key} in Deps; add "
                          f"`{pred.key} (predecessor)`")
                elif hit[0][1] != "predecessor":
                    d.err("D", rel, f.line, f"annotate {pred.key} as `{pred.key} (predecessor)` in {t.key}")
                for key, ann, closes in deps:
                    if ann == "predecessor" and key != pred.key:
                        d.err("D", rel, f.line, f"{key} is annotated (predecessor) but {t.key}'s nearest earlier "
                              f"open task is {pred.key}")
                    if ann == "closes":
                        d.err("D", rel, f.line, f"(closes ...) belongs on the group's first task, not on {t.key}")
                continue
            if fm:
                continue
            closing = {}
            for n in g.needs:
                ng = plan.groups.get(n)
                if ng is None:
                    continue
                nlive = [x for x in ng.tasks if x.mark != "!"]
                if not nlive:
                    d.err("D", rel, f.line, f"Needs group {n} has no live task to close; fix the Needs or the group")
                    continue
                closing[n] = nlive[-1].key
                hit = [x for x in deps if x[0] == closing[n]]
                if not hit or hit[0][1] != "closes" or hit[0][2] != n:
                    d.err("D", rel, f.line, f"the first task of {g.key} must name the closing key of {n}; add "
                          f"`{closing[n]} (closes {n})` to Deps")
            for key, ann, closes in deps:
                if ann == "predecessor":
                    d.err("D", rel, f.line, f"{t.key} is the group's first task and has no predecessor; remove "
                          f"'({ann})' from {key}")
                elif ann == "closes" and closing.get(closes) != key:
                    d.err("D", rel, f.line, f"{key} is not the closing key of {closes} (its last non-[!] task)")


def check_graph(plan):
    d = plan.diag
    for g in plan.groups.values():
        for n in [x.strip() for x in g.hdr.get("Needs", EM).split(",")]:
            if GKEY_RE.match(n) and n not in plan.groups:
                d.err("N", g.rel, g.hdr_line.get("Needs", 2), f"Needs names {n}, which has no group file; fix the "
                      "key or add the group")
    if plan.cycle:
        first = plan.groups[plan.cycle[0]]
        d.err("N", first.rel, first.hdr_line.get("Needs", 2), "Needs graph has a cycle among "
              + ", ".join(plan.cycle) + "; remove an edge so waves can be derived")
    for k, g in plan.groups.items():
        w = g.hdr.get("Wave", "")
        if k in plan.waves and w.isdigit() and int(w) != plan.waves[k]:
            d.err("N", g.rel, g.hdr_line["Wave"], f"Wave is {w} but 1 + the largest Wave of Needs is "
                  f"{plan.waves[k]}; set `Wave: {plan.waves[k]}`")


def live_paths(g):
    out = []
    for t in g.tasks:
        if t.mark in " ~":
            f = t.field("Paths")
            if f is not None:
                paths, _ = parse_paths(f.text())
                out.extend((p, t.line) for p, _n in (paths or []))
    return out


def is_shared(plan, p):
    p = norm_path(p)
    for s in plan.shared:
        if p == s or fnmatch.fnmatchcase(p, s) or p.startswith(s.rstrip("/") + "/"):
            return True
    return False


def check_overlap(plan):
    d = plan.diag
    keys = [k for k in plan.order if plan.groups[k].derived not in ("done", "dropped") and not plan.groups[k].dormant]
    sets = {k: live_paths(plan.groups[k]) for k in keys}
    for i, a in enumerate(keys):
        for b in keys[i + 1:]:
            if a in plan.trans.get(b, ()) or b in plan.trans.get(a, ()):
                continue
            hits = []
            for pa, la in sets[a]:
                for pb, _lb in sets[b]:
                    if paths_overlap(pa, pb) and not is_shared(plan, pa) and not is_shared(plan, pb):
                        hits.append((pa, pb, la))
            if hits:
                ga = plan.groups[a]
                shown = "; ".join(sorted({f"`{pa}` vs `{pb}`" for pa, pb, _ in hits})[:3])
                d.err("O", ga.rel, hits[0][2], f"{a} and {b} run concurrently but share paths ({shown}); add a "
                      "Needs edge, split the paths, or list the file under shared-files")


def under_new(entry, news):
    for n in news:
        if entry == n or entry.startswith(n + "/") or n.startswith(entry + "/"):
            return True
        if has_glob(entry) and fnmatch.fnmatchcase(n, entry):
            return True
    return False


def under_future(plan, entry):
    for gl in plan.future:
        if fnmatch.fnmatchcase(entry, gl):
            return True
        base = re.split(r"[*?\[]", gl)[0].rstrip("/") if has_glob(gl) else gl
        if entry == base or entry.startswith(base + "/"):
            return True
    return False


def check_paths(plan):
    if plan.fixture or plan.small:
        return
    d = plan.diag
    news, entries = set(), []
    for g in plan.groups.values():
        finished = hdr_status(g) in ("done", "dropped")  # finished work may move later; its Paths are not rechecked
        for t in g.tasks:
            f = t.field("Paths")
            if f is None:
                continue
            paths, _ = parse_paths(f.text())
            for p, is_new in paths or []:
                if is_new:
                    news.add(norm_path(p))
                elif not finished:
                    entries.append((g.rel, f.line, norm_path(p)))
    if not entries:
        return
    if _ctx["repo"] is not None:
        repo = _ctx["repo"] or None
    else:
        repo = git_toplevel(plan.root)
    if not repo:
        d.warn("P", ".", 0, "Paths existence not checked: no git repository found above the plan root")
        return
    for rel, line, p in entries:
        if os.path.isabs(p):
            d.err("P", rel, line, f"`{p}` is absolute; use a path relative to the repository root")
            continue
        if under_new(p, news) or under_future(plan, p):
            continue
        full = os.path.join(repo, p)
        ok = bool(glob.glob(full, recursive=True)) if has_glob(p) else os.path.exists(full)
        if not ok:
            d.err("P", rel, line, f"`{p}` does not exist; fix the path, put it after `new:` if the task creates it, "
                  "or add a future-roots glob")


def check_coverage(plan):
    d = plan.diag
    traced = {}
    for g in plan.groups.values():
        for t in g.tasks:
            if t.mark == "-":
                continue
            ids = trace_ids(t.text("Traces") or EM)
            if not ids and t.field("Traces") is not None:
                d.warn("C", g.rel, t.field("Traces").line, f"{t.key} traces nothing; add the R, D, P or AS ids it "
                       "serves")
            for tid in ids:
                traced.setdefault(tid, []).append(t.key)
    for rid, line in sorted(plan.reqs.items(), key=lambda kv: int(kv[0][1:])):
        if rid not in traced:
            d.warn("C", "02-target-structure.md", line, f"{rid} is traced by no task; add a task or drop the "
                   "requirement")


def check_wip(plan):
    d = plan.diag
    holders = [g for g in plan.groups.values() if any(t.mark == "~" for t in g.tasks)]
    limit = plan.cfg_int["wip-groups"]
    if len(holders) > limit:
        d.warn("W", "README.md", 0, f"{len(holders)} groups hold a [~] task (wip-groups is {limit}): "
               + ", ".join(g.key for g in holders) + "; finish or park some before dispatching more")
    age = plan.cfg_int["wip-age-days"]
    for g in holders:
        for t in g.tasks:
            if t.mark != "~":
                continue
            dates = [DISPATCH_RE.match(f.text()) for f in t.all("Result")]
            dates = [m for m in dates if m]
            if not dates:
                continue
            try:
                since = datetime.date.fromisoformat(dates[-1].group(1))
            except ValueError:
                continue
            days = (today() - since).days
            if days > age:
                d.warn("W", g.rel, t.line, f"{t.key} has been in progress since {since} ({days} days, wip-age-days "
                       f"is {age}); verify and tick it, or reset it with `tick {t.key} --mark open`")


def check_forbidden(plan):
    d = plan.diag
    if plan.small or not plan.forbidden:
        return
    blk = None
    tf0 = plan.read("01-execution-rules.md")
    if tf0 is not None:
        blk = find_block(tf0.lines, "forbidden-tokens", fence_flags(tf0.lines))
    for rel in walk_md(plan.root):
        if rel.startswith(("briefs/", "scripts/")):
            continue
        tf = plan.read(rel)
        if tf is None:
            continue
        for i, line in enumerate(tf.lines):
            if rel == "01-execution-rules.md" and blk and blk[0] <= i <= blk[1]:
                continue
            for val, rx in plan.forbidden:
                if rx.search(line):
                    d.err("K", rel, i + 1, f"matches forbidden token `{val}`; reword the line (plan files must not "
                          "carry it)")


PLACEHOLDER_RE = re.compile(r"\{\{[A-Z][A-Z0-9_]*\}\}")
PLACEHOLDER_FILES = ("README.md", "01-execution-rules.md", "02-target-structure.md", "decisions.md", "log.md")


def placeholder_hint(token, rel):
    """What to do about one unfilled `{{NAME}}` token found in the plan file `rel`."""
    name = token[2:-2]
    if name == "GATE_COMMAND":
        return f"fill `{token}` in {rel} with the project's build/test command"
    if name.startswith("FILL_"):
        return f"replace the line `{token}` in {rel} with the text the comment above it asks for"
    return f"replace `{token}` in {rel} with its real value"


def check_placeholders(plan):
    """Warn about every `{{UPPER_SNAKE}}` token left in a plan file (briefs/ and scripts/ are exempt); a small plan
    file is scanned on its own."""
    d = plan.diag
    if plan.small:
        names = [name for name in plan.files if name.endswith(".md")]
    else:
        names = [rel for rel in walk_md(plan.root)
                 if rel in PLACEHOLDER_FILES or rel.startswith(("groups/", "research/"))]
    for rel in names:
        tf = plan.read(rel)
        if tf is None:
            continue
        for i, line in enumerate(tf.lines):
            for m in PLACEHOLDER_RE.finditer(line):
                d.warn("K", rel, i + 1, f"unfilled placeholder `{m.group(0)}`; {placeholder_hint(m.group(0), rel)}")


def check_links(plan):
    d = plan.diag
    cache = {}

    def anchors_of(path):
        if path not in cache:
            tf, _ = read_text_file(path)
            cache[path] = md_anchors(tf.lines) if tf else set()
        return cache[path]

    for rel in walk_md(plan.root):
        if rel.startswith("reports/"):
            continue  # sub-agent outputs: a broken link in a report must not fail validate
        tf = plan.read(rel)
        if tf is None:
            continue
        base = os.path.dirname(os.path.join(plan.root, rel))
        flags = skip_flags(tf.lines)
        for i, line in enumerate(tf.lines):
            if flags[i]:
                continue
            for m in LINK_RE.finditer(strip_inline_code(line)):
                tgt = m.group(1).strip("<>")
                if not tgt or re.match(r"^[A-Za-z][A-Za-z0-9+.-]*:", tgt) or tgt.startswith("/") or "{{" in tgt:
                    continue
                path_part, _, frag = tgt.partition("#")
                path_part = unquote(path_part)
                full = os.path.normpath(os.path.join(base, path_part)) if path_part \
                    else os.path.join(plan.root, rel)
                if not os.path.exists(full):
                    d.err("L", rel, i + 1, f"link target '{tgt}' does not exist; fix the path")
                elif frag and full.endswith(".md") and os.path.isfile(full):
                    if unquote(frag).lower() not in anchors_of(full):
                        d.err("L", rel, i + 1, f"link anchor '#{frag}' matches no heading in {os.path.basename(full)}"
                              "; fix the anchor (GitHub heading slug)")


def check_readme(plan):
    tf = plan.read("README.md")
    if tf is None:
        return
    flags = fence_flags(tf.lines)
    gen = generate_blocks(plan)
    for name in README_BLOCKS:
        found = find_block(tf.lines, name, flags)
        if found is None:
            plan.diag.err("F", "README.md", 0, f"marker block '{name}' is missing or unbalanced; restore the lines "
                          f"<!-- {name}:begin --> and <!-- {name}:end -->")
            continue
        old = [ln.rstrip() for ln in tf.lines[found[0] + 1:found[1]]]
        if old != gen[name]:
            plan.diag.err("R", "README.md", found[0] + 1, f"the '{name}' table is stale; run `plan.py validate "
                          "--write` to regenerate it")


def run_checks(plan):
    """Run every check applicable to the plan (file mode runs the group-file subset only)."""
    if plan.small:
        check_headers(plan)
        check_tasks(plan)
        check_deps(plan)
        check_forbidden(plan)
        check_placeholders(plan)
        return
    check_headers(plan)
    check_tasks(plan)
    check_graph(plan)
    check_deps(plan)
    check_overlap(plan)
    check_paths(plan)
    check_coverage(plan)
    check_wip(plan)
    check_forbidden(plan)
    check_placeholders(plan)
    check_links(plan)
    check_readme(plan)


# ------------------------------------------------------------------------------------------------ README generation
class Usage(Exception):
    """A command-line usage problem (exit 64)."""


def hdr_status(g):
    m = STATUS_LINE_RE.match(g.hdr_raw.get("Status", ""))
    if m:
        return m.group(1)
    return g.hdr.get("Status", "").split("  ")[0].replace("Status:", "").strip() or "?"


def generate_blocks(plan):
    """Content lines of the four README marker blocks, computed from the group files."""
    groups = [plan.groups[k] for k in plan.order]

    def count(mark):
        return sum(1 for g in groups for t in g.tasks if t.mark == mark)

    total = sum(len(g.tasks) for g in groups)
    gt = [f"{len(groups)} groups, {total} task keys ({count('x')} done, {count('~')} in progress, "
          f"{count('!')} blocked, {count('-')} dropped).", "",
          "| Wave | Group | Short name | Worktree | Needs | Tasks | Status |", "|---|---|---|---|---|---|---|"]
    for g in groups:
        wave = plan.wave_of(g.key)
        wave = g.hdr.get("Wave", "?") if wave >= 10 ** 6 else wave
        gt.append(f"| {wave} | [{g.key}](groups/{os.path.basename(g.path)}) | {cell(g.hdr.get('Name', ''))} | "
                  f"{cell(g.hdr.get('Worktree', ''))} | {', '.join(sorted(g.needs)) or EM} | {len(g.tasks)} | "
                  f"{cell(hdr_status(g))} |")
    db = ["| Group | Status | Done | Open | Blocked | Next |", "|---|---|---|---|---|---|"]
    for g in groups:
        closed = sum(1 for t in g.tasks if t.mark in "x-")
        opened = sum(1 for t in g.tasks if t.mark in " ~")
        blocked = sum(1 for t in g.tasks if t.mark == "!")
        nxt = plan.next_task(g)
        db.append(f"| {g.key} | {g.derived} | {closed}/{len(g.tasks)} | {opened} | {blocked} | "
                  f"{nxt.key if nxt else EM} |")
    ug = ["| Group | Gate |", "|---|---|"]
    gated = [g for g in groups if g.hdr.get("User gate", EM) not in (EM, "")]
    for g in gated:
        ug.append(f"| {g.key} | {cell(g.hdr['User gate'])} |")
    if not gated:
        ug.append(f"| _none_ | {EM} |")
    traced = {}
    for g in groups:
        for t in g.tasks:
            if t.mark == "-":
                continue
            for tid in trace_ids(t.text("Traces") or EM):
                traced.setdefault(tid, []).append(t.key)
    cv = ["| Requirement | Tasks |", "|---|---|"]
    for rid in sorted(plan.reqs, key=lambda r: int(r[1:])):
        cv.append(f"| {rid} | {', '.join(traced.get(rid, [])) or EM} |")
    return {"groups-table": gt, "dashboard": db, "user-gates": ug, "coverage": cv}


def regen_readme(plan):
    """New README text with the generated blocks replaced, or None when nothing changes or a block is missing."""
    tf = plan.read("README.md")
    if tf is None:
        return None
    lines = list(tf.lines)
    gen = generate_blocks(plan)
    for name in README_BLOCKS:
        found = find_block(lines, name, fence_flags(lines))
        if found is None:
            continue
        lines[found[0] + 1:found[1]] = gen[name]
    new = "\n".join(lines)
    return None if new == tf.text else new


def write_readme(plan, text):
    tf = plan.read("README.md")
    write_text_file(os.path.join(plan.root, "README.md"), text, tf.eol, tf.bom)


# ------------------------------------------------------------------------------------------------ roots and loading
def default_root():
    here = os.path.dirname(os.path.realpath(__file__))
    if os.path.basename(here) == "scripts":
        parent = os.path.dirname(here)
        if os.path.isfile(os.path.join(parent, "01-execution-rules.md")):
            return parent
    return None


def resolve_root(arg):
    root = arg or default_root()
    if not root:
        raise Usage("--root DIR is required (this script does not sit in <plan root>/scripts/)")
    root = os.path.abspath(root)
    if not os.path.isdir(root):
        raise Usage(f"--root '{arg}' is not a directory")
    return root


def load_file_mode(path, strict=False):
    path = os.path.abspath(path)
    name = os.path.basename(path)
    plan = Plan(os.path.dirname(path), strict=strict, fixture=True)
    plan.small = True
    tf = plan.read(name)
    if tf is None:
        if not os.path.isfile(path):
            raise Usage(f"--file '{name}' does not exist")
        return plan
    m = GFILE_RE.match(name)
    stem = m.group(2) if m else name[:-3] if name.endswith(".md") else name
    g = parse_group(plan, path, name, tf, None, stem)
    plan.groups[g.key or "G000"] = g
    plan.build_graph()
    return plan


def load_plan(root, strict=False, fixture=False, overlay=None):
    plan = Plan(root, strict=strict, fixture=fixture, overlay=overlay)
    plan.load()
    return plan


def load_quiet(root_arg):
    root = resolve_root(root_arg)
    plan = load_plan(root, fixture=True)
    n = sum(1 for it in plan.diag.items if not it[4])
    if n:
        print(f"note: the plan has {n} structural error(s); run `validate` (results may be incomplete)",
              file=sys.stderr)
    return plan


# ------------------------------------------------------------------------------------------------ validate
def cmd_validate(a):
    codes = {c.strip().upper() for c in a.codes.split(",") if c.strip()} if a.codes else None
    if a.file:
        plan = load_file_mode(a.file, a.strict)
        run_checks(plan)
    else:
        root = resolve_root(a.root)
        plan = load_plan(root, a.strict, a.fixture)
        run_checks(plan)
        if a.write:
            new = regen_readme(plan)
            if new is not None:
                write_readme(plan, new)
                print("README.md: regenerated the marker blocks", file=sys.stderr)
                plan = load_plan(root, a.strict, a.fixture)
                run_checks(plan)
    errors, warnings = plan.diag.result(a.strict, codes)
    for it in sorted(errors + warnings, key=lambda x: (x[1], x[2], x[0], x[3])):
        print(fmt_item(it))
    print(f"errors: {len(errors)}, warnings: {len(warnings)}")
    return 1 if errors else 0


# ------------------------------------------------------------------------------------------------ ready, status, graph
def lane_of(g):
    return g.hdr.get("Worktree", "coordinator") or "coordinator"


PRIORITY_RANK = {"core": 0, "adjacent": 1, "later": 2}


def priority_rank(g):
    """0 core, 1 adjacent, 2 later (the first word of the Priority header); anything else sorts last."""
    m = re.match(r"^(core|adjacent|later)\b", g.hdr.get("Priority", ""))
    return PRIORITY_RANK[m.group(1)] if m else len(PRIORITY_RANK)


def lane_state(plan):
    """(holders, busy): how many groups hold a [~] task, and which groups occupy each lane (a lane is occupied by a
    group that is in progress or holds a [~])."""
    busy = {}
    holders = 0
    for g in plan.groups.values():
        if any(t.mark == "~" for t in g.tasks):
            holders += 1
        if lane_of(g) != "coordinator" and (g.derived == "in progress" or any(t.mark == "~" for t in g.tasks)):
            busy.setdefault(lane_of(g), set()).add(g.key)
    return holders, busy


def ready_picks(plan, limit):
    """Dispatchable tasks ordered by Priority, then Wave, then key, truncated at `limit` and so that the groups
    holding a [~] (new picks included) never exceed plan-config wip-groups. Returns (picks, wip_capped)."""
    holders, busy = lane_state(plan)
    wip_limit = plan.cfg_int["wip-groups"]
    picks, taken, capped = [], set(), False
    for k in sorted(plan.order, key=lambda key: (priority_rank(plan.groups[key]), plan.wave_of(key), key)):
        if len(picks) >= limit:
            break
        g = plan.groups[k]
        t = plan.next_task(g)
        if t is None or (t.text("Owner") or "") == "user" or t.field("Open question") is not None:
            continue
        lane = lane_of(g)
        if lane != "coordinator":
            if busy.get(lane, set()) - {g.key} or lane in taken:
                continue
        if holders + len(picks) >= wip_limit:
            capped = True
            break
        if lane != "coordinator":
            taken.add(lane)
        picks.append((t, g, lane))
    return picks, capped


def waiting_reason(plan, g, holders, busy):
    """Why group g offers no dispatchable task right now, in one line (checks run in the order `ready` applies
    them)."""
    if g.dormant:
        return "dormant: every task is [!] (a dormant group never starts)"
    if g.derived in ("done", "dropped"):
        return g.derived
    if g.derived == "blocked":
        return "blocked: every open task is [!]"
    flying = [t.key for t in g.tasks if t.mark == "~"]
    if flying:
        return "in flight: " + ", ".join(flying) + " is [~]; verify it, then `tick` it"
    if not plan.needs_met(g):
        relaxed = plan.cfg["start-rule"] == "relaxed"
        waits = []
        for n in g.needs:
            ng = plan.groups.get(n)
            if ng is None:
                waits.append(f"{n} (missing)")
            elif relaxed and any(t.mark == " " for t in ng.tasks):
                waits.append(f"{n} (has open tasks)")
            elif not relaxed and ng.derived not in ("done", "dropped"):
                waits.append(f"{n} ({ng.derived})")
        return f"waiting on Needs ({plan.cfg['start-rule']} start): " + ", ".join(waits)
    t = next((t for t in g.tasks if t.mark not in "x-!"), None)
    if t is None:
        return "no open task"
    if not plan.deps_closed(t):
        deps, _ = parse_deps(t.text("Deps") or EM)
        open_deps = [key for key, _ann, _c in deps or [] if key not in plan.tasks or plan.tasks[key].mark not in "x-"]
        return f"waiting on Deps of {t.key}: " + ", ".join(open_deps)
    if (t.text("Owner") or "") == "user":
        return f"Owner user: {t.key} is the owner's to do"
    if t.field("Open question") is not None:
        return f"open question: {t.key} waits for an answer (see `status`)"
    lane = lane_of(g)
    if lane != "coordinator" and busy.get(lane, set()) - {g.key}:
        return f"lane busy: {lane} is held by " + ", ".join(sorted(busy[lane] - {g.key}))
    if holders >= plan.cfg_int["wip-groups"]:
        return f"WIP cap: wip-groups ({plan.cfg_int['wip-groups']}) reached"
    return "ready"


def cmd_ready(a):
    plan = load_quiet(a.root)
    limit = a.lanes if a.lanes else plan.cfg_int["lanes"]
    picks, capped = ready_picks(plan, limit)
    if capped:
        print(f"ready: wip-groups ({plan.cfg_int['wip-groups']}) reached: finish, tick or reset a group holding a [~] "
              "before dispatching more", file=sys.stderr)
    if not picks:
        holders, busy = lane_state(plan)
        print("nothing is ready (see `status` for the dashboard); per group:")
        for k in plan.order:
            print(f"  {k}  {waiting_reason(plan, plan.groups[k], holders, busy)}")
    prefix = plan.cfg["branch-prefix"]
    for t, g, lane in picks:
        if lane == "coordinator":
            print(f"{t.key}  coordinator  {EM} {t.summary}")
        else:
            base = g.hdr.get("Base", EM)
            base = plan.cfg["default-branch"] if base in (EM, "") else base
            print(f"{t.key}  {lane}  branch {prefix}{lane}  base {base}  {EM} {t.summary}")
    return 0


def cmd_status(a):
    plan = load_quiet(a.root)
    gen = generate_blocks(plan)
    print("dashboard")
    print("\n".join(gen["dashboard"]))
    print()
    print(gen["groups-table"][0])
    qs = [e for e in plan.decs.values() if e["qstate"] == "open"]
    print("open questions: " + ("none" if not qs else str(len(qs))))
    for e in qs:
        question = re.sub(r"^\s*\[open\]\s*(—\s*)?", "", e["text"])
        question = question if len(question) <= 110 else question[:107] + "..."
        print(f"  {e['id']}: {question}")
    manual = opened = 0
    for g in plan.groups.values():
        for t in g.tasks:
            f = t.field("Verify")
            n = sum(1 for it in verify_items(f) if VERIFY_MANUAL_RE.match(it)) if f else 0
            manual += n
            if t.mark in " ~":
                opened += n
    print(f"manual Verify items: {manual} ({opened} on open tasks)")
    plan.diag = Diag()
    check_wip(plan)
    warns = [it for it in plan.diag.items if it[0] == "W"]
    print("WIP: ok" if not warns else "WIP:")
    for it in warns:
        print("  " + fmt_item(it))
    return 0


def cmd_graph(a):
    plan = load_quiet(a.root)
    live = [k for k in plan.order if not plan.groups[k].dormant]
    weight = {k: sum(1 for t in plan.groups[k].tasks if t.mark in " ~") for k in live}
    print("waves")
    by_wave = {}
    for k in live:
        by_wave.setdefault(plan.wave_of(k), []).append(k)
    for w in sorted(by_wave):
        label = "?" if w >= 10 ** 6 else w
        print(f"  wave {label}: " + ", ".join(f"{k} ({plan.groups[k].derived}, {weight[k]} open)" for k in by_wave[w]))
    dormant = [k for k in plan.order if plan.groups[k].dormant]
    if dormant:
        print("  dormant: " + ", ".join(dormant))
    if plan.cycle:
        print("note: Needs cycle among " + ", ".join(plan.cycle) + "; critical path skipped", file=sys.stderr)
        return 0
    order = [k for k in plan.topo if k in weight]
    es, ef = {}, {}
    for k in order:
        preds = [n for n in plan.needs[k] if n in weight]
        es[k] = max((ef[p] for p in preds), default=0)
        ef[k] = es[k] + weight[k]
    end = max(ef.values(), default=0)
    succ = {k: [s for s in order if k in plan.needs[s]] for k in order}
    ls = {}
    for k in reversed(order):
        lf = min((ls[s] for s in succ[k]), default=end)
        ls[k] = lf - weight[k]
    path = []
    if end > 0:
        k = min((k for k in order if ef[k] == end))
        while True:
            path.append(k)
            preds = [n for n in plan.needs[k] if n in weight and ef[n] == es[k]]
            if not preds or es[k] == 0:
                break
            k = min(preds)
        path.reverse()
    print(f"critical path ({end} open task(s)): " + (" -> ".join(path) if path else "none"))
    critical = [k for k in order if weight[k] > 0 and ls[k] == es[k]]
    tied = [k for k in critical if k not in path]
    if tied:
        print("critical (tie): " + ", ".join(tied) + " (zero slack, but not on the chain printed above)")
    print("slack (open-task units)")
    for k in order:
        print(f"  {k}  {ls[k] - es[k]}" + ("  critical" if k in critical else ""))
    return 0


# ------------------------------------------------------------------------------------------------ tick and group
def unified(old_lines, new_lines, label):
    return "".join(difflib.unified_diff([x + "\n" for x in old_lines], [x + "\n" for x in new_lines], label,
                                        label + " (after)", n=2))


def cmd_tick(a):
    if not KEY_RE.match(a.key):
        raise Usage("KEY must be a fully qualified task key such as G002.1")
    mark = {"x": "x", "~": "~", "!": "!", "-": "-", "open": " "}[a.mark]
    date = a.date or today().isoformat()
    if not DATE_RE.match(date):
        raise Usage("--date must be YYYY-MM-DD")
    if a.agent and a.mark != "~":
        raise Usage("--agent only goes with --mark ~")
    if a.mark in ("!", "-") and not a.result:
        raise Usage(f"--mark {a.mark} needs --result TEXT ("
                    + ("the Trigger that wakes the task" if a.mark == "!" else "why the task is dropped") + ")")
    text = " ".join(a.result.split()) if a.result else ""
    root = resolve_root(a.root)
    plan = load_plan(root, fixture=True)
    t = plan.tasks.get(a.key)
    if t is None:
        print(f"tick: task {a.key} not found under groups/", file=sys.stderr)
        return 1
    g = t.group
    pos = g.tasks.index(t)
    refusal = None
    if mark in "x~":
        if t.mark in "!-":
            refusal = f"{t.key} is [{t.mark}]; reopen it first with `tick {t.key} --mark open`"
        for e in g.tasks[:pos]:
            if refusal is None and e.mark in " ~":
                refusal = f"earlier task {e.key} is not [x] or [-]; tasks run in file order"
        if refusal is None and mark == "~":
            for e in g.tasks:
                if e.mark == "~" and e is not t:
                    refusal = f"{e.key} is already [~] in {g.key}; at most one task per group is in flight"
    if refusal:
        print(f"tick: refused: {refusal}", file=sys.stderr)
        return 1
    lines = list(g.tf.lines)
    chunks = [[f.name, lines[f.idx:f.end + 1]] for f in t.fields]
    notes = []

    def drop(name, why):
        kept = []
        for nm, body in chunks:
            if nm == name:
                notes.append(f"dropped {name}: {body[0].strip()[:80]} ({why})")
            else:
                kept.append([nm, body])
        chunks[:] = kept

    if mark != "!" and t.mark == "!":
        drop("Trigger", "no longer blocked")
    if mark != "-" and t.mark == "-":
        drop("Dropped", "no longer dropped")
    if a.replace_result:
        drop("Result", "--replace-result")
    if mark == "!":
        for ch in chunks:
            if ch[0] == "Trigger":
                ch[1] = ["  Trigger: " + text]
                break
        else:
            chunks.insert(0, ["Trigger", ["  Trigger: " + text]])
    if mark == "-":
        for ch in chunks:
            if ch[0] == "Dropped":
                ch[1] = ["  Dropped: " + text]
                break
        else:
            at = next((i for i, ch in enumerate(chunks) if ch[0] == "Result"), len(chunks))
            chunks.insert(at, ["Dropped", ["  Dropped: " + text]])
    if mark == "~" and a.agent:
        chunks.append(["Result", [f"  Result: dispatched {date} agent {a.agent}"]])
        if t.mark == "~":
            notes.append(f"re-dispatch recorded: {t.key} was already [~]; a new dispatched Result line names agent "
                         f"{a.agent}")
    elif mark == "~" and t.mark == "~":
        notes.append(f"{t.key} is already [~]; nothing changed (pass --agent ID to record a re-dispatch)")
    if text and mark not in "!-":
        chunks.append(["Result", [f"  Result: {date} {text}"]])
    if mark == "x" and not text:
        notes.append("no Result written; the Definition of Done expects the Verify evidence in a Result line "
                     "(--result TEXT)")
    head = lines[t.idx][:3] + mark + lines[t.idx][4:]
    block = [head] + t.pre + [ln for _nm, body in chunks for ln in body]
    new_lines = lines[:t.idx] + block + lines[t.end + 1:]
    marks = [mark if x is t else x.mark for x in g.tasks]
    derived = derive_status(marks, g.dormant)
    hidx = g.hdr_line.get("Status", 0) - 1
    sm = STATUS_LINE_RE.match(g.hdr_raw.get("Status", "")) if hidx >= 0 else None
    if sm:
        commit = sm.group(2)
        if sm.group(1) == "done" and derived != "done":
            commit = EM
            notes.append(f"{g.key} left done; its Commit was reset to {EM}")
        new_lines[hidx] = f"Status: {derived}      Commit: {commit}"
        if derived == "done" and commit == EM:
            notes.append(f"{g.key} is closed; record its commit with `group {g.key} --status done:<sha>`")
    else:
        notes.append("the group header Status line is missing or malformed; fix it, then run `validate --write`")
    if "!" in (t.mark, mark):
        notes.append(f"the Deps chain around {t.key} changed (blocked tasks are skipped); run `validate` and fix any "
                     "D findings")
    ntf = TextFile("\n".join(new_lines), g.tf.eol, g.tf.bom)
    plan2 = load_plan(root, fixture=True, overlay={g.path: ntf})
    readme = regen_readme(plan2)
    if a.dry_run:
        print(unified(g.tf.lines, ntf.lines, g.rel), end="")
        if readme is not None:
            print(unified(plan2.read("README.md").lines, readme.split("\n"), "README.md"), end="")
    else:
        write_text_file(g.path, ntf.text, ntf.eol, ntf.bom)
        if readme is not None:
            write_readme(plan2, readme)
        elif plan2.read("README.md") is None:
            notes.append("README.md is missing; the tables were not refreshed")
        print(f"tick: {t.key} [{t.mark}] -> [{mark}]; {g.key} status {derived}")
    for n in notes:
        print(f"tick: note: {n}", file=sys.stderr)
    return 0


def cmd_group(a):
    if not GKEY_RE.match(a.key):
        raise Usage("GKEY must be a group key such as G002")
    if a.status is None and a.base is None:
        raise Usage("give --status S[:COMMIT] and/or --base SHA")
    root = resolve_root(a.root)
    plan = load_plan(root, fixture=True)
    g = plan.groups.get(a.key)
    if g is None:
        print(f"group: {a.key} not found under groups/", file=sys.stderr)
        return 1
    lines = list(g.tf.lines)
    notes = []
    if a.status is not None:
        st, _, commit = a.status.partition(":")
        st, commit = st.strip(), commit.strip()
        if st not in STATUSES:
            raise Usage("--status must be one of " + ", ".join(STATUSES) + " (optionally :COMMIT)")
        if commit and not (commit == EM or SHA_RE.match(commit)):
            raise Usage("COMMIT must be a SHA of 7-40 hex characters")
        hidx = g.hdr_line.get("Status", 0) - 1
        if hidx < 0:
            print(f"group: {g.rel} has no Status header line", file=sys.stderr)
            return 1
        old = STATUS_LINE_RE.match(g.hdr_raw["Status"])
        if not commit:
            commit = old.group(2) if (old and st == "done") else EM
        lines[hidx] = f"Status: {st}      Commit: {commit}"
        if st != g.derived:
            notes.append(f"the task marks derive '{g.derived}', not '{st}'; validate will report H")
    if a.base is not None:
        if not (a.base == EM or SHA_RE.match(a.base)):
            raise Usage("--base must be a commit SHA of 7-40 hex characters")
        bidx = g.hdr_line.get("Base", 0) - 1
        if bidx < 0:
            print(f"group: {g.rel} has no Base header line; add `Base: {EM}` after Worktree", file=sys.stderr)
            return 1
        lines[bidx] = f"Base: {a.base}"
    ntf = TextFile("\n".join(lines), g.tf.eol, g.tf.bom)
    write_text_file(g.path, ntf.text, ntf.eol, ntf.bom)
    plan2 = load_plan(root, fixture=True)
    readme = regen_readme(plan2)
    if readme is not None:
        write_readme(plan2, readme)
    print(f"group: {g.key} updated")
    for n in notes:
        print(f"group: note: {n}", file=sys.stderr)
    return 0


# ------------------------------------------------------------------------------------------------ new
SETUP_GROUP = """# {key} — Setup
Name: Setup
Goal: The plan is reviewed, its gate command and lane count are set, and the lane branches can be cut.
Needs: —
Wave: 1
Worktree: coordinator
Base: —
Status: todo      Commit: —
User gate: —
Conventions: _conventions.md#setup
Priority: core; critical path
Risk: —
Rollback: —

## Tasks

- [ ] **{key}.1** — Fill in the gate command and plan config
  Objective: 01-execution-rules.md names the project's real gate command, lane count and default branch.
  Traces: P1
  Deps: —
  Owner: coordinator
  Size: S
  Paths: —
  Accept: No placeholder token is left in 01-execution-rules.md.
  Verify: manual: read 01-execution-rules.md and confirm the gate command, lanes and default-branch are right.

- [ ] **{key}.2** — Check the plan folder is git-ignored and the lane namespace is free
  Objective: The plan folder is ignored by git and no branch named exactly like the branch prefix blocks the lanes.
  Traces: P1
  Deps: {key}.1 (predecessor)
  Owner: coordinator
  Size: S
  Paths: —
  Accept: git ignores the plan folder and the lane branch namespace is free.
  Verify:
    - `git branch --list track/worktree` → expect: no output
    - manual: `git check-ignore` reports the plan folder as ignored
"""

NEW_FILES = (("README.md.template", "README.md"), ("01-execution-rules.md.template", "01-execution-rules.md"),
             ("02-target-structure.md.template", "02-target-structure.md"), ("decisions.md.template", "decisions.md"),
             ("log.md.template", "log.md"), ("groups/_conventions.md.template", "groups/_conventions.md"),
             ("briefs/lane-brief.md.template", "briefs/lane-brief.md"))


def strip_template_header(text):
    return re.sub(r"\A<!--.*?-->[ \t]*\n(?:[ \t]*\n)?", "", text, count=1, flags=re.S)


def fill_tokens(text, tokens):
    for k, v in tokens.items():
        text = text.replace(k, v)
    return text


def read_template(tdir, name):
    tf, problem = read_text_file(os.path.join(tdir, *name.split("/")))
    if tf is None or problem:
        raise Usage(f"template {name} is missing or unreadable in {tdir}")
    return strip_template_header(tf.text)


def git_ignored(path):
    """True/False from `git check-ignore`, None when git or a repository is unavailable."""
    try:
        res = subprocess.run(["git", "-C", os.path.dirname(path), "check-ignore", "-q", path], capture_output=True,
                             timeout=20)
    except (OSError, subprocess.SubprocessError):
        return None
    return {0: True, 1: False}.get(res.returncode)


def detect_default_branch(root):
    """(branch, note): the branch origin's HEAD names, else the current branch, else `main`. `note` is a line for
    stderr when the answer is a guess (None when origin/HEAD named the branch)."""
    probe = os.path.abspath(root)
    while not os.path.isdir(probe) and os.path.dirname(probe) != probe:
        probe = os.path.dirname(probe)

    def git(*args):
        try:
            res = subprocess.run(["git", "-C", probe, *args], capture_output=True, text=True, timeout=20)
        except (OSError, subprocess.SubprocessError):
            return None
        out = res.stdout.strip()
        return out if res.returncode == 0 and out else None

    ref = git("symbolic-ref", "--short", "refs/remotes/origin/HEAD")
    if ref:
        return (ref[len("origin/"):] if ref.startswith("origin/") else ref), None
    cur = git("symbolic-ref", "--short", "HEAD")
    if cur:
        return cur, (f"new: origin/HEAD is not set; default-branch is the current branch '{cur}' (edit plan-config "
                     "in 01-execution-rules.md if lanes should be cut from another branch)")
    return "main", ("new: could not detect the repository's default branch; wrote default-branch: main (edit "
                    "plan-config in 01-execution-rules.md to change it)")


def cmd_new(a):
    if not re.fullmatch(r"[a-z0-9][a-z0-9-]*", a.slug or ""):
        raise Usage("--slug must be lowercase letters, digits and '-'")
    if not (a.title or "").strip():
        raise Usage("--title must not be empty")
    if not 2 <= a.key_width <= 6:
        raise Usage("--key-width must be between 2 and 6")
    tdir = os.path.normpath(os.path.join(os.path.dirname(os.path.realpath(__file__)), "..", "assets", "templates"))
    if not os.path.isdir(tdir):
        print("new: needs the skill copy of plan.py (assets/templates must sit next to its scripts folder)",
              file=sys.stderr)
        return 1
    root = a.root or os.path.join(".claude", "plans", a.slug)
    key = f"G{1:0{a.key_width}d}"
    # Lanes run the plan tools by absolute path (the plan root does not exist inside a lane worktree), so every path
    # the README prints is absolute.
    tokens = {"{{PLAN_TITLE}}": a.title.strip(), "{{PLAN_SLUG}}": a.slug,
              "{{PLAN_ROOT}}": os.path.abspath(root).replace(os.sep, "/"),
              "{{DATE}}": today().isoformat(), "{{PLAN_TOOL_VERSION}}": PLAN_TOOL_VERSION,
              "{{KEY_WIDTH}}": str(a.key_width)}
    if a.small:
        path = root if root.endswith(".md") else root + ".md"
        if os.path.exists(path) and not a.force:
            print(f"new: {path} already exists; pass --force to overwrite it", file=sys.stderr)
            return 1
        text = fill_tokens(read_template(tdir, "small-plan.md.template"), tokens).replace("Gnnn", key)
        write_text_file(path, text)
        if git_ignored(os.path.abspath(path)) is False:
            print(f"warning: {path} is not git-ignored; add it to .gitignore (the plan holds working notes that "
                  "nothing committed may cite)", file=sys.stderr)
        print(f"new: wrote {path}")
        return cmd_validate(argparse.Namespace(root=None, file=path, write=False, strict=False, fixture=False,
                                               codes=None))
    if os.path.isfile(root):
        print(f"new: {root} is a file; choose another --root", file=sys.stderr)
        return 1
    if os.path.isdir(root) and os.listdir(root) and not a.force:
        print(f"new: {root} is not empty; pass --force to write into it", file=sys.stderr)
        return 1
    branch, note = detect_default_branch(root)
    if note:
        print(note, file=sys.stderr)
    tokens["{{DEFAULT_BRANCH}}"] = branch
    for tpl, out in NEW_FILES:
        text = fill_tokens(read_template(tdir, tpl), tokens)
        write_text_file(os.path.join(root, *out.split("/")), text)
    group_path = os.path.join(root, "groups", f"{key}-setup.md")
    write_text_file(group_path, SETUP_GROUP.format(key=key))
    for sub in ("research", "reports"):
        os.makedirs(os.path.join(root, sub), exist_ok=True)
    script_dst = os.path.join(root, "scripts", "plan.py")
    os.makedirs(os.path.dirname(script_dst), exist_ok=True)
    shutil.copyfile(os.path.realpath(__file__), script_dst)
    ignored = git_ignored(os.path.abspath(os.path.join(root, "README.md")))
    if ignored is False:
        print(f"warning: {root} is not git-ignored; add it to .gitignore (the plan holds working notes that nothing "
              "committed may cite)", file=sys.stderr)
    print(f"new: wrote {root} ({key}-setup.md, scripts/plan.py, briefs/lane-brief.md, empty research/ and reports/; "
          f"default-branch {branch})")
    return cmd_validate(argparse.Namespace(root=root, file=None, write=True, strict=False, fixture=False,
                                           codes=None))


# ------------------------------------------------------------------------------------------------ selftest
def _task(key, mark, summary, deps, traces, paths, verify=" `echo ok` → expect: ok", extra=""):
    return (f"- [{mark}] **{key}** — {summary}\n{extra}  Objective: obj {key}\n  Traces: {traces}\n  Deps: {deps}\n"
            f"  Owner: coordinator\n  Size: S\n  Paths: {paths}\n  Accept: acc {key}\n  Verify:{verify}\n")


def _group(key, name, needs, wave, lane, status, tasks):
    return (f"# {key} — {name}\nName: {name.lower()}\nGoal: goal of {key}\nNeeds: {needs}\nWave: {wave}\n"
            f"Worktree: {lane}\nBase: —\nStatus: {status}      Commit: —\nUser gate: —\n"
            "Conventions: _conventions.md#core\nPriority: core\nRisk: low\nRollback: revert\n\n## Tasks\n\n"
            + "\n".join(tasks))


def _base_files():
    blocks = "".join(f"<!-- {n}:begin -->\n<!-- {n}:end -->\n\n" for n in README_BLOCKS)
    multi = "\n    - `echo one` → expect: one\n    - manual: look at it"
    return {
        "README.md": "# Base\n\n" + blocks,
        "01-execution-rules.md": (
            "# Execution rules\n\n<!-- plan-config:begin -->\nkey-width: 3\ntask-cap: 12\nlanes: 3\nwip-groups: 3\n"
            "wip-age-days: 7\nstart-rule: strict\nbranch-prefix: track/worktree/\ndefault-branch: main\n"
            "<!-- plan-config:end -->\n\n<!-- shared-files:begin -->\n- `docs/shared.md`\n<!-- shared-files:end -->\n\n"
            "<!-- forbidden-tokens:begin -->\n- `\\bFORBIDDEN_TOKEN\\b`\n<!-- forbidden-tokens:end -->\n"),
        "02-target-structure.md": (
            "# Target\n\n## Requirements\n\n- **R1** — WHEN a user asks THE service SHALL answer.\n"
            "- **R2** — THE service SHALL log each answer.\n\n<!-- future-roots:begin -->\n- `src/later/**`\n"
            "<!-- future-roots:end -->\n"),
        "decisions.md": (
            "# Decisions\n\n## Owner decisions\n- **D1** (2026-12-03) — Use CSV.\n\n## Planner choices\n"
            "- **P1** — Strict start (approved with the plan).\n\n## Assumptions\n- **AS1** — Rows fit memory. "
            "Default: yes. Validate by: G002.1. Break trigger: huge input.\n\n## Open questions\n"
            "- **Q1** [open] — Which delimiter? Recommended: comma.\n"),
        "log.md": "# Log\n\n## 2026-12-03 — created\n",
        "groups/_conventions.md": "# Conventions\n\n## Core\n\nRules for the core family.\n",
        "groups/G001-core.md": _group("G001", "Core", EM, 1, "coordinator", "todo", [
            _task("G001.1", " ", "one", EM, "R1", "new: `src/a.py`"),
            _task("G001.2", " ", "two", "G001.1 (predecessor)", "D1", "`src/existing.py`", verify=multi)]),
        "groups/G002-left.md": _group("G002", "Left", "G001", 2, "lane-a", "todo", [
            _task("G002.1", " ", "three", "G001.2 (closes G001)", "R2", "new: `src/b.py`"),
            _task("G002.2", " ", "four", "G002.1 (predecessor)", "R2", "`src/b.py`")]),
        "groups/G003-right.md": _group("G003", "Right", "G001", 2, "lane-b", "todo", [
            _task("G003.1", " ", "five", "G001.2 (closes G001)", "P1", "new: `src/c.py`")]),
        "groups/G004-later-dormant.md": _group("G004", "Later", EM, 1, "coordinator", "blocked", [
            _task("G004.1", "!", "six", EM, "AS1", "new: `src/d.py`", extra="  Trigger: when asked\n")]),
    }


def _write_tree(root, files):
    for rel, text in files.items():
        write_text_file(os.path.join(root, *rel.split("/")), text)


def _edit(root, rel, old, new, count=1):
    path = os.path.join(root, *rel.split("/"))
    tf, _ = read_text_file(path)
    text = tf.text
    if old not in text:
        raise AssertionError(f"selftest fixture drift: {old!r} not in {rel}")
    write_text_file(path, text.replace(old, new, count), tf.eol)


def _run(argv):
    out, err = io.StringIO(), io.StringIO()
    with contextlib.redirect_stdout(out), contextlib.redirect_stderr(err):
        try:
            rc = main(argv)
        except SystemExit as exc:
            rc = exc.code if isinstance(exc.code, int) else 1
    return rc, out.getvalue(), err.getvalue()


def _tree_bytes(root):
    out = {}
    for dirpath, _dirs, names in os.walk(root):
        for n in names:
            p = os.path.join(dirpath, n)
            with open(p, "rb") as fh:
                out[os.path.relpath(p, root)] = fh.read()
    return out


def _to_crlf(root):
    for dirpath, _dirs, names in os.walk(root):
        for n in names:
            if n.endswith(".md"):
                p = os.path.join(dirpath, n)
                with open(p, "rb") as fh:
                    data = fh.read().replace(b"\r\n", b"\n").replace(b"\n", b"\r\n")
                with open(p, "wb") as fh:
                    fh.write(data)


def cmd_selftest(_a):
    passed, failed = [], []

    def check(name, cond, detail=""):
        if cond:
            passed.append(name)
        else:
            failed.append(name)
            print(f"FAIL {name} {detail}".rstrip())

    old_ctx = dict(_ctx)
    tmp = tempfile.mkdtemp(prefix="plan-selftest-")
    try:
        _ctx["today"] = datetime.date(2026, 12, 3)
        repo = os.path.join(tmp, "repo")
        os.makedirs(os.path.join(repo, "src"))
        with open(os.path.join(repo, "src", "existing.py"), "w", encoding="utf-8") as fh:
            fh.write("x = 1\n")
        _ctx["repo"] = repo
        base = os.path.join(tmp, "base")
        _write_tree(base, _base_files())
        rc, out, _ = _run(["validate", "--root", base, "--fixture", "--write"])
        check("base: validate --write succeeds", rc == 0, out)
        rc, out, _ = _run(["validate", "--root", base, "--fixture", "--strict"])
        check("base: clean under --strict", rc == 0 and "errors: 0, warnings: 0" in out, out)
        rc, out, _ = _run(["validate", "--root", base])
        check("base: scripts/plan.py and briefs/lane-brief.md are required without --fixture",
              rc == 1 and "F scripts/plan.py" in out and "F briefs/lane-brief.md" in out, out)

        counter = [0]

        def neg(name, code, mutate, warning=False, extra=(), fixture=True):
            counter[0] += 1
            d = os.path.join(tmp, f"neg{counter[0]}")
            shutil.copytree(base, d)
            mutate(d)
            rc, out, _ = _run(["validate", "--root", d, *(["--fixture"] if fixture else []), *extra])
            hits = [ln for ln in out.splitlines() if ln.startswith(code + " ")]
            if warning:
                ok = any("warning:" in ln for ln in hits) and rc == 0
            else:
                ok = any("warning:" not in ln for ln in hits) and rc == 1
            check(f"{code} fires: {name}", ok, "\n" + out)

        def delete(rel):
            return lambda d: os.remove(os.path.join(d, *rel.split("/")))

        def add(rel, text):
            return lambda d: write_text_file(os.path.join(d, *rel.split("/")), text)

        def edit(rel, old, new, count=1):
            return lambda d: _edit(d, rel, old, new, count)

        def seq(*fns):
            return lambda d: [f(d) for f in fns]

        neg("missing log.md", "F", delete("log.md"))
        neg("unknown file in groups/", "F", add("groups/notes.md", "# notes\n"))
        neg("marker block missing", "F", edit("README.md", "<!-- coverage:end -->\n", ""))
        neg("header out of order", "H", edit("groups/G001-core.md", "Worktree: coordinator\nBase: —\n",
                                              "Base: —\nWorktree: coordinator\n"))
        neg("status differs from derived", "H", edit("groups/G001-core.md", "Status: todo ", "Status: done "))
        neg("unknown anchor", "H", edit("groups/G001-core.md", "_conventions.md#core", "_conventions.md#nope"))
        neg("unknown task field", "T", edit("groups/G001-core.md", "**G001.1** — one\n",
                                             "**G001.1** — one\n  Bogus: x\n"))
        neg("missing required field", "T", edit("groups/G003-right.md", "  Accept: acc G003.1\n", ""))
        neg("trigger on a non-blocked task", "T", edit("groups/G003-right.md", "**G003.1** — five\n",
                                                        "**G003.1** — five\n  Trigger: x\n"))
        neg("missing predecessor", "D", edit("groups/G001-core.md", "Deps: G001.1 (predecessor)", f"Deps: {EM}"))
        neg("missing closing key", "D", edit("groups/G002-left.md", "Deps: G001.2 (closes G001)", f"Deps: {EM}"))
        neg("dormant group listed in Needs", "D", edit("groups/G002-left.md", "Needs: G001\n", "Needs: G001, G004\n"))
        neg("dep outside Needs", "D", edit("groups/G003-right.md", "Deps: G001.2 (closes G001)",
                                           "Deps: G001.2 (closes G001), G002.1"))
        neg("Traces takes no hazard or risk id", "T", edit("groups/G001-core.md", "Traces: R1\n", "Traces: HZ1\n"))
        d = os.path.join(tmp, "hz-trace")
        shutil.copytree(base, d)
        _edit(d, "groups/G001-core.md", "Traces: R1\n", "Traces: HZ1\n")
        rc, out, _ = _run(["validate", "--root", d, "--fixture"])
        check("the Traces message points hazards and risks to Details or Risk",
              "cite hazards and risks in Details or Risk" in out, out)
        neg("non-executable Verify", "V", edit("groups/G003-right.md", "`echo ok` → expect: ok", "it works"))
        neg("Size L", "Z", edit("groups/G003-right.md", "Size: S", "Size: L"))
        neg("task cap", "Z", edit("01-execution-rules.md", "task-cap: 12", "task-cap: 1"))
        neg("wave differs", "N", edit("groups/G002-left.md", "Wave: 2", "Wave: 3"))
        neg("needs cycle", "N", edit("groups/G001-core.md", f"Needs: {EM}", "Needs: G002"))
        neg("stale README", "R", edit("README.md", "<!-- dashboard:begin -->\n", "<!-- dashboard:begin -->\nstale\n"))
        neg("missing path", "P", edit("groups/G001-core.md", "`src/existing.py`", "`src/missing.py`"), fixture=False)
        neg("concurrent groups share a path", "O", edit("groups/G003-right.md", "new: `src/c.py`", "new: `src/b.py`"))
        neg("traced decision superseded", "S", edit("decisions.md", "Use CSV.", "Use CSV. (superseded by D2)\n"
                                                    "- **D2** (2026-12-03) — Use TSV."))
        neg("open question (strict)", "Q", edit("groups/G001-core.md", "  Verify: `echo ok` → expect: ok\n",
                                                 "  Verify: `echo ok` → expect: ok\n  Open question: Q1\n"),
            extra=("--strict",))
        neg("open question warns", "Q", edit("groups/G001-core.md", "  Verify: `echo ok` → expect: ok\n",
                                              "  Verify: `echo ok` → expect: ok\n  Open question: Q1\n"),
            warning=True)
        neg("requirement without a task", "C", edit("02-target-structure.md", "- **R2**",
                                                    "- **R3** — THE service SHALL be fast.\n- **R2**"),
            warning=True, extra=("--write",))
        neg("forbidden token", "K", edit("log.md", "created", "created FORBIDDEN_TOKEN"))
        neg("unfilled placeholder warns", "K", edit("log.md", "created", "created {{GATE_COMMAND}}"), warning=True)
        neg("unfilled placeholder is an error under --strict", "K",
            edit("log.md", "created", "created {{GATE_COMMAND}}"), extra=("--strict",))
        neg("unfilled placeholder in a group file", "K", edit("groups/G003-right.md", "obj G003.1",
                                                              "obj {{TOPIC}}"), warning=True)
        neg("broken link", "L", edit("README.md", "# Base\n", "# Base\n\nSee [x](groups/nope.md).\n"))
        neg("broken anchor", "L", edit("README.md", "# Base\n", "# Base\n\nSee [x](groups/_conventions.md#nope).\n"))
        neg("risk required by --strict", "H", edit("groups/G001-core.md", "Risk: low", f"Risk: {EM}"),
            extra=("--strict",))

        # placeholders are only checked in plan files: briefs/ is filled per dispatch
        d = os.path.join(tmp, "briefs-exempt")
        shutil.copytree(base, d)
        write_text_file(os.path.join(d, "briefs", "writer.md"), "# Brief\n\nTopic: {{TOPIC}}\n")
        rc, out, _ = _run(["validate", "--root", d, "--fixture", "--strict"])
        check("placeholders in briefs/ are not reported", rc == 0 and "{{" not in out, out)

        # WIP: a stale dispatch date warns
        d = os.path.join(tmp, "wip")
        shutil.copytree(base, d)
        rc, _, _ = _run(["tick", "G001.1", "--mark", "~", "--agent", "abc", "--date", "2020-01-01", "--root", d])
        rc2, out, _ = _run(["validate", "--root", d, "--fixture"])
        check("W fires: stale dispatch date", rc == 0 and rc2 == 0 and "W groups/G001-core.md" in out, out)

        # LF and CRLF: --write is idempotent
        for label, conv in (("LF", False), ("CRLF", True)):
            d = os.path.join(tmp, "idem" + label)
            shutil.copytree(base, d)
            if conv:
                _to_crlf(d)
            _edit(d, "README.md", "<!-- dashboard:begin -->", "<!-- dashboard:begin -->\nstale")
            _run(["validate", "--root", d, "--fixture", "--write"])
            first = _tree_bytes(d)
            rc, _, _ = _run(["validate", "--root", d, "--fixture", "--write"])
            check(f"--write is idempotent ({label})", rc == 0 and _tree_bytes(d) == first)
            readme = first["README.md"]
            check(f"--write keeps the {label} line endings",
                  (b"\r\n" in readme and b"\n" not in readme.replace(b"\r\n", b"")) if conv
                  else b"\r\n" not in readme)

        # tick: multi-line Verify stays intact, Result lands last, README refreshes, status follows
        d = os.path.join(tmp, "tick")
        shutil.copytree(base, d)
        gpath = os.path.join(d, "groups", "G001-core.md")
        before = read_text_file(gpath)[0].lines
        verify_block = [ln for ln in before if ln.startswith("    - ") and "G001" not in ln][:2]
        rc, _, err = _run(["tick", "G001.2", "--mark", "x", "--result", "r", "--root", d])
        check("tick refuses x while an earlier task is open", rc == 1 and "refused" in err, err)
        rc, out, _ = _run(["tick", "G001.1", "--mark", "~", "--agent", "abc", "--root", d])
        check("tick ~ --agent writes the dispatch Result", rc == 0 and "dispatched" in read_text_file(gpath)[0].text)
        rc, _, err = _run(["tick", "G001.1", "--mark", "~", "--agent", "def", "--root", d])
        check("tick ~ again is accepted for the same task", rc == 0, err)
        check("tick ~ again prints the re-dispatch note", "re-dispatch recorded" in err, err)
        gtext = read_text_file(gpath)[0].text
        check("tick ~ again appends a new dispatched Result line", "agent abc" in gtext and "agent def" in gtext
              and gtext.count("Result: dispatched") == 2, gtext)
        rc, _, _ = _run(["tick", "G001.1", "--mark", "x", "--result", "ok: checked", "--root", d])
        rc, _, _ = _run(["tick", "G001.2", "--mark", "~", "--agent", "abc", "--root", d])
        rc, _, _ = _run(["tick", "G001.2", "--mark", "x", "--result", "all good", "--root", d])
        lines = read_text_file(gpath)[0].lines
        start = next(i for i, ln in enumerate(lines) if "**G001.2**" in ln)
        block = []
        for ln in lines[start:]:
            if ln.strip() == "":
                break
            block.append(ln)
        check("tick keeps the multi-line Verify intact",
              all(v in block for v in verify_block) and len(verify_block) == 2)
        check("tick writes Result at the end of the block",
              block[-1].startswith("  Result: ") and "all good" in block[-1])
        vi = [i for i, ln in enumerate(block) if ln.startswith("  Verify:")][0]
        check("Verify stays before Result", all(not ln.startswith("  Result") for ln in block[vi:vi + 3]))
        rc, out, _ = _run(["validate", "--root", d, "--fixture"])
        check("plan stays valid after ticks (status header follows)", rc == 0 and "errors: 0" in out, out)
        check("README dashboard refreshed by tick", "| G001 | done | 2/2 |" in read_text_file(
            os.path.join(d, "README.md"))[0].text)
        rc, _, _ = _run(["tick", "G001.2", "--mark", "open", "--root", d])
        lines = read_text_file(gpath)[0].lines
        check("tick open keeps Result lines and Verify", any("all good" in ln for ln in lines))
        rc, out, _ = _run(["tick", "G003.1", "--mark", "!", "--result", "waits on X", "--root", d, "--dry-run"])
        check("tick --dry-run prints a diff and writes nothing", rc == 0 and "Trigger: waits on X" in out
              and "Trigger" not in read_text_file(os.path.join(d, "groups", "G003-right.md"))[0].text)
        rc, _, _ = _run(["tick", "G003.1", "--mark", "!", "--result", "waits on X", "--root", d])
        txt = read_text_file(os.path.join(d, "groups", "G003-right.md"))[0].lines
        i = next(i for i, ln in enumerate(txt) if "**G003.1**" in ln)
        check("tick ! inserts Trigger right under the task line", txt[i + 1] == "  Trigger: waits on X")
        rc, _, _ = _run(["tick", "G003.1", "--mark", "open", "--root", d])
        check("tick open removes the Trigger", "Trigger" not in read_text_file(
            os.path.join(d, "groups", "G003-right.md"))[0].text)
        rc, _, _ = _run(["tick", "G003.1", "--mark", "-", "--result", "not needed", "--root", d])
        gtxt = read_text_file(os.path.join(d, "groups", "G003-right.md"))[0].text
        check("tick - writes Dropped and the group becomes dropped", "  Dropped: not needed" in gtxt
              and "Status: dropped      Commit: —" in gtxt)
        rc, _, err = _run(["tick", "G001.2", "--mark", "!", "--root", d])
        check("tick ! without --result is a usage error", rc == 64)

        # ready, status, graph, group
        d = os.path.join(tmp, "flow")
        shutil.copytree(base, d)
        rc, out, _ = _run(["ready", "--root", d])
        check("ready starts with the first group's first task", rc == 0 and out.startswith("G001.1  coordinator"), out)
        for k in ("G001.1", "G001.2"):
            _run(["tick", k, "--mark", "x", "--result", "ok", "--root", d])
        rc, out, _ = _run(["ready", "--root", d])
        check("ready offers both parallel groups after the Needs close",
              "G002.1  lane-a  branch track/worktree/lane-a  base main" in out
              and "G003.1  lane-b  branch track/worktree/lane-b  base main" in out, out)
        rc, out, _ = _run(["ready", "--root", d, "--lanes", "1"])
        check("ready honours --lanes", len(out.strip().splitlines()) == 1, out)
        rc, out, _ = _run(["group", "G001", "--status", "done:abc1234", "--base", "def5678", "--root", d])
        gtext = read_text_file(os.path.join(d, "groups", "G001-core.md"))[0].text
        check("group rewrites Status/Commit and Base",
              rc == 0 and "Status: done      Commit: abc1234" in gtext and "Base: def5678" in gtext)
        rc, out, _ = _run(["validate", "--root", d, "--fixture", "--strict"])
        check("plan is clean after group --status", rc == 0, out)
        rc, out, _ = _run(["status", "--root", d])
        check("status prints the dashboard and open questions",
              rc == 0 and "| Group | Status |" in out and "Q1" in out, out)
        rc, out, _ = _run(["graph", "--root", d])
        check("graph prints waves and the critical path", rc == 0 and "wave 2:" in out and "critical path" in out, out)
        rc, out, _ = _run(["version"])
        check("version prints the stamp", rc == 0 and out.strip() == PLAN_TOOL_VERSION)

        # ready: Priority, then Wave, then key; the groups holding a [~] never exceed wip-groups
        d = os.path.join(tmp, "prio")
        shutil.copytree(base, d)
        _edit(d, "groups/G001-core.md", "Priority: core", "Priority: later")
        write_text_file(os.path.join(d, "groups", "G005-urgent.md"),
                        _group("G005", "Urgent", EM, 1, "lane-c", "todo", [_task("G005.1", " ", "nine", EM, "R1", EM)])
                        .replace("Priority: core", "Priority: core; first"))
        write_text_file(os.path.join(d, "groups", "G006-middle.md"),
                        _group("G006", "Middle", EM, 1, "lane-d", "todo", [_task("G006.1", " ", "ten", EM, "R1", EM)])
                        .replace("Priority: core", "Priority: adjacent"))
        rc, out, _ = _run(["ready", "--root", d])
        order = [ln.split()[0] for ln in out.splitlines()]
        check("ready orders picks by Priority before Wave and key", order == ["G005.1", "G006.1", "G001.1"], out)
        rc, out, _ = _run(["ready", "--root", d, "--lanes", "2"])
        check("ready truncates after ordering", [ln.split()[0] for ln in out.splitlines()] == ["G005.1", "G006.1"], out)
        d = os.path.join(tmp, "wipcap")
        shutil.copytree(base, d)
        _edit(d, "01-execution-rules.md", "wip-groups: 3", "wip-groups: 1")
        for k in ("G001.1", "G001.2"):
            _run(["tick", k, "--mark", "x", "--result", "ok", "--root", d])
        rc, out, err = _run(["ready", "--root", d])
        check("ready never offers more groups than wip-groups", [ln.split()[0] for ln in out.splitlines()] == [
            "G002.1"] and "wip-groups" in err, out + err)
        _run(["tick", "G002.1", "--mark", "~", "--agent", "abc", "--root", d])
        rc, out, err = _run(["ready", "--root", d])
        check("ready offers nothing while the groups holding a [~] fill wip-groups", out.startswith("nothing is ready")
              and "wip-groups (1) reached" in err and "G003  WIP cap: wip-groups (1) reached" in out, out + err)
        _edit(d, "01-execution-rules.md", "wip-groups: 1", "wip-groups: 2")
        rc, out, _ = _run(["ready", "--root", d])
        check("ready counts a running [~] group against wip-groups", [ln.split()[0] for ln in out.splitlines()] == [
            "G003.1"], out)

        # ready: when nothing is ready, stdout says so and gives one reason per group
        def reasons(d):
            _rc, out, _err = _run(["ready", "--root", d])
            lines = out.splitlines()
            return lines[0] if lines else "", {ln.split()[0]: ln.split(None, 1)[1] for ln in lines[1:]}

        d = os.path.join(tmp, "why-flight")
        shutil.copytree(base, d)
        _run(["tick", "G001.1", "--mark", "~", "--agent", "abc", "--root", d])
        head, why = reasons(d)
        check("ready explains an in-flight group", head.startswith("nothing is ready")
              and why.get("G001", "").startswith("in flight: G001.1"), str(why))
        check("ready names the Needs a group waits on (strict start)",
              why.get("G002") == "waiting on Needs (strict start): G001 (in progress)", str(why))
        check("ready explains a dormant group", why.get("G004", "").startswith("dormant"), str(why))
        d = os.path.join(tmp, "why-user")
        shutil.copytree(base, d)
        _edit(d, "groups/G001-core.md", "  Owner: coordinator\n", "  Owner: user\n")
        head, why = reasons(d)
        check("ready explains a task the owner does", why.get("G001", "").startswith("Owner user: G001.1"), str(why))
        d = os.path.join(tmp, "why-question")
        shutil.copytree(base, d)
        _edit(d, "groups/G001-core.md", "  Verify: `echo ok` → expect: ok\n",
              "  Verify: `echo ok` → expect: ok\n  Open question: Q1\n")
        head, why = reasons(d)
        check("ready explains an open question", why.get("G001", "").startswith("open question: G001.1"), str(why))
        d = os.path.join(tmp, "why-lane")
        shutil.copytree(base, d)
        write_text_file(os.path.join(d, "groups", "G005-twin.md"),
                        _group("G005", "Twin", EM, 1, "lane-a", "todo", [_task("G005.1", " ", "eleven", EM, "R1", EM)]))
        for k in ("G001.1", "G001.2", "G003.1"):
            _run(["tick", k, "--mark", "x", "--result", "ok", "--root", d])
        _run(["tick", "G002.1", "--mark", "~", "--agent", "abc", "--root", d])
        head, why = reasons(d)
        check("ready explains a busy lane", head.startswith("nothing is ready")
              and why.get("G005") == "lane busy: lane-a is held by G002", str(why))
        check("ready explains a done group", why.get("G003") == "done" and why.get("G001") == "done", str(why))

        # graph: every zero-slack group is critical; a tie with the printed chain gets its own line
        d = os.path.join(tmp, "tie")
        shutil.copytree(base, d)
        _run(["tick", "G002.1", "--mark", "x", "--result", "ok", "--root", d])
        rc, out, _ = _run(["graph", "--root", d])
        check("graph lists a tied zero-slack group as critical", rc == 0 and "critical (tie): G003" in out
              and "  G003  0  critical" in out and "  G002  0  critical" in out, out)
        rc, out, _ = _run(["graph", "--root", base])
        check("graph marks only zero-slack groups critical", "  G002  0  critical" in out and "  G003  1\n" in out
              and "critical (tie)" not in out, out)

        # L skips reports/, P skips done and dropped groups
        d = os.path.join(tmp, "reports-links")
        shutil.copytree(base, d)
        write_text_file(os.path.join(d, "reports", "G001.1.md"), "# Report\n\nSee [x](groups/nope.md).\n")
        rc, out, _ = _run(["validate", "--root", d, "--fixture"])
        check("L skips a broken link inside reports/", rc == 0 and "L " not in out, out)
        d = os.path.join(tmp, "done-paths")
        shutil.copytree(base, d)
        for k in ("G001.1", "G001.2"):
            _run(["tick", k, "--mark", "x", "--result", "ok", "--root", d])
        _run(["group", "G001", "--status", "done:abc1234", "--root", d])
        _edit(d, "groups/G001-core.md", "`src/existing.py`", "`src/moved.py`")
        rc, out, _ = _run(["validate", "--root", d, "--codes", "P"])
        check("P skips the Paths of a done group", rc == 0 and "P groups" not in out, out)
        _edit(d, "groups/G001-core.md", "Status: done      Commit: abc1234", "Status: todo      Commit: —")
        rc, out, _ = _run(["validate", "--root", d, "--codes", "P"])
        check("P still checks a group that is not done", rc == 1 and "P groups/G001-core.md" in out, out)

        # relaxed start: a Needs group coded but unverified ([~] on its closing task) is enough to start
        d = os.path.join(tmp, "relaxed")
        shutil.copytree(base, d)
        _edit(d, "01-execution-rules.md", "start-rule: strict", "start-rule: relaxed")
        _run(["tick", "G001.1", "--mark", "x", "--result", "ok", "--root", d])
        _run(["tick", "G001.2", "--mark", "~", "--agent", "abc", "--root", d])
        rc, out, _ = _run(["ready", "--root", d])
        check("relaxed start offers dependents while the closing task is [~]", "G002.1  lane-a" in out and
              "G003.1  lane-b" in out, out)
        rc, out, _ = _run(["ready", "--root", base])
        check("strict start offers only the first group", "G002.1" not in out and "G001.1" in out, out)

        # file mode
        sp = os.path.join(tmp, "small.md")
        write_text_file(sp, _group("G001", "Small", EM, 1, "coordinator", "todo",
                                   [_task("G001.1", " ", "a", EM, EM, EM), _task("G001.2", " ", "b",
                                                                                "G001.1 (predecessor)", EM, EM)])
                        .replace("_conventions.md#core", EM))
        rc, out, _ = _run(["validate", "--file", sp])
        check("validate --file accepts a single group file", rc == 0, out)
        _edit(tmp, "small.md", "Deps: G001.1 (predecessor)", f"Deps: {EM}")
        rc, out, _ = _run(["validate", "--file", sp])
        check("validate --file reports D", rc == 1 and "D small.md" in out, out)

        # usage and robustness
        if default_root() is None:
            rc, _, _ = _run(["validate"])
            check("validate without a root is a usage error", rc == 64)
        rc, _, _ = _run(["tick", "bogus", "--mark", "x", "--root", base])
        check("tick with a malformed key is a usage error", rc == 64)
        rc, out, _ = _run(["validate", "--root", tmp, "--fixture"])
        check("an unrelated folder is reported, not a crash", rc == 1 and "F README.md" in out, out)
        garbage = os.path.join(tmp, "garbage")
        _write_tree(garbage, {"README.md": "\x00\xff", "groups/G001-x.md": "# nothing\n", "groups/_conventions.md": "",
                              "01-execution-rules.md": "x", "02-target-structure.md": "x", "decisions.md": "x",
                              "log.md": "x"})
        with open(os.path.join(garbage, "groups", "G002-bin.md"), "wb") as fh:
            fh.write(b"\xff\xfe# bad bytes\n")
        rc, out, err = _run(["validate", "--root", garbage, "--fixture"])
        check("malformed files give findings, not a traceback", rc == 1 and "Traceback" not in out + err, out + err)

        # skill copy only: templates and the bundled example
        here = os.path.dirname(os.path.realpath(__file__))
        tdir = os.path.join(here, "..", "assets", "templates")
        example = os.path.join(here, "..", "assets", "example-plan")
        if os.path.isdir(example):
            rc, out, _ = _run(["validate", "--root", example, "--fixture"])
            check("example plan is clean", rc == 0 and "warnings: 0" in out, out)
            d = os.path.join(tmp, "example")
            shutil.copytree(example, d)
            _run(["validate", "--root", d, "--fixture", "--write"])
            check("example plan: --write changes nothing", _tree_bytes(d) == _tree_bytes(example))
        if os.path.isdir(tdir):
            for w in (3, 2):
                d = os.path.join(tmp, f"new{w}")
                rc, out, _ = _run(["new", "--root", d, "--slug", "demo", "--title", "Demo", "--key-width", str(w)])
                check(f"new (key width {w}) validates cleanly", rc == 0 and "errors: 0" in out, out)
                check(f"new (key width {w}) copies the tools", os.path.isfile(os.path.join(d, "scripts", "plan.py"))
                      and os.path.isfile(os.path.join(d, "briefs", "lane-brief.md")))
            rc, out, _ = _run(["new", "--root", os.path.join(tmp, "new3"), "--slug", "demo", "--title", "Demo"])
            check("new refuses a non-empty root", rc == 1)
            rc, out, _ = _run(["validate", "--root", os.path.join(tmp, "new3")])
            check("a new plan validates without --fixture", rc == 0, out)
            check("a fresh scaffold warns about the unfilled gate command",
                  "K 01-execution-rules.md" in out and "warning:" in out and "{{GATE_COMMAND}}" in out, out)
            rc, out, _ = _run(["validate", "--root", os.path.join(tmp, "new3"), "--strict"])
            check("a fresh scaffold fails --strict until the placeholders are filled", rc == 1 and any(
                ln.startswith("K 01-execution-rules.md") and "warning:" not in ln and "{{GATE_COMMAND}}" in ln
                for ln in out.splitlines()), out)
            readme = read_text_file(os.path.join(tmp, "new3", "README.md"))[0].text
            abs_root = os.path.abspath(os.path.join(tmp, "new3")).replace(os.sep, "/")
            check("new writes the absolute plan root into the README",
                  f"Folder: `{abs_root}`" in readme and f"python3 -I {abs_root}/scripts/plan.py validate" in readme
                  and "{{PLAN_ROOT}}" not in readme)
            rc, out, _ = _run(["new", "--root", os.path.join(tmp, "tiny"), "--slug", "tiny", "--title", "Tiny",
                               "--small"])
            check("new --small writes one valid file", rc == 0 and os.path.isfile(os.path.join(tmp, "tiny.md")), out)
            check("new --small lists the unfilled FILL placeholders as K warnings", "K tiny.md" in out
                  and "{{FILL_GOAL}}" in out and "{{FILL_CONTEXT}}" in out and "{{FILL_OBJECTIVE}}" in out, out)

            # a fresh scaffold: the K warnings say what to fill, and every instruction paragraph is a FILL placeholder
            rc, out, err = _run(["validate", "--root", os.path.join(tmp, "new3")])
            check("the gate-command warning names the file and says what goes in",
                  "fill `{{GATE_COMMAND}}` in 01-execution-rules.md with the project's build/test command" in out, out)
            for token, owner in (("{{FILL_PURPOSE}}", "README.md"), ("{{FILL_ORDER_AND_LANES}}", "README.md"),
                                 ("{{FILL_VERIFICATION}}", "README.md"), ("{{FILL_RISKS}}", "README.md"),
                                 ("{{FILL_DEFERRED}}", "README.md"), ("{{FILL_GOALS_AND_NON_GOALS}}",
                                                                      "02-target-structure.md"),
                                 ("{{FILL_DESIGN}}", "02-target-structure.md"),
                                 ("{{FILL_CONTRACTS}}", "02-target-structure.md"),
                                 ("{{FILL_REQUIREMENTS}}", "02-target-structure.md"),
                                 ("{{FILL_CONTEXT}}", "decisions.md"), ("{{FILL_GOALS}}", "decisions.md"),
                                 ("{{FILL_OWNER_WORDS}}", "decisions.md")):
                check(f"a fresh scaffold flags {token}", any(
                    ln.startswith(f"K {owner}:") and token in ln and "warning:" in ln for ln in out.splitlines()), out)
            rules_text = read_text_file(os.path.join(tmp, "new3", "01-execution-rules.md"))[0].text
            check("new fills the DEFAULT_BRANCH token", "{{DEFAULT_BRANCH}}" not in rules_text)
            for sub_dir in ("research", "reports"):
                path = os.path.join(tmp, "new3", sub_dir)
                check(f"new creates an empty {sub_dir}/ folder", os.path.isdir(path) and os.listdir(path) == [])
            if git_toplevel(tmp) is None:  # skipped when the system temp folder happens to sit inside a repository
                check("new falls back to default-branch main outside a repository",
                      "default-branch: main\n" in rules_text)
                rc, out, err = _run(["new", "--root", os.path.join(tmp, "new-nogit"), "--slug", "demo", "--title",
                                     "Demo"])
                check("new says so on stderr when it cannot detect the default branch",
                      "could not detect the repository's default branch" in err, err)
            if shutil.which("git"):
                def git_repo(name, *refs):
                    """A throwaway repository under tmp with the given symbolic refs; None when git refuses."""
                    path = os.path.join(tmp, name)
                    os.makedirs(path)
                    try:
                        subprocess.run(["git", "-C", path, "init", "-q"], capture_output=True, check=True)
                        for ref, target in refs:
                            subprocess.run(["git", "-C", path, "symbolic-ref", ref, target], capture_output=True,
                                           check=True)
                    except (OSError, subprocess.SubprocessError):
                        return None
                    return path

                def branch_of(root):
                    return re.search(r"^default-branch: (.*)$", read_text_file(
                        os.path.join(root, "01-execution-rules.md"))[0].text, re.M).group(1)

                repo = git_repo("trunk-repo", ("HEAD", "refs/heads/trunk"))
                if repo is None:
                    print("selftest: git could not build a throwaway repository; skipped the default-branch checks")
                else:
                    root = os.path.join(repo, "plans", "demo")
                    rc, out, err = _run(["new", "--root", root, "--slug", "demo", "--title", "Demo"])
                    check("new takes the current branch as default-branch when origin/HEAD is not set",
                          rc == 0 and branch_of(root) == "trunk" and "current branch 'trunk'" in err, out + err)
                    rc, out, _ = _run(["validate", "--root", root])
                    check("a plan made on a custom default branch validates", rc == 0 and "errors: 0" in out, out)
                    repo = git_repo("origin-repo", ("HEAD", "refs/heads/work"),
                                    ("refs/remotes/origin/HEAD", "refs/remotes/origin/develop"))
                    root = os.path.join(repo, "plans", "demo") if repo else None
                    if root is not None:
                        rc, out, err = _run(["new", "--root", root, "--slug", "demo", "--title", "Demo"])
                        check("new prefers the branch origin/HEAD names, without the origin/ prefix",
                              rc == 0 and branch_of(root) == "develop" and "current branch" not in err, out + err)
        else:
            print("selftest: assets/templates not found; skipped the example plan and new checks")
    except AssertionError as exc:
        failed.append(str(exc))
        print(f"FAIL {exc}")
    finally:
        _ctx.update(old_ctx)
        shutil.rmtree(tmp, ignore_errors=True)
    print(f"selftest: {len(passed)} passed" + (f", {len(failed)} FAILED" if failed else ""))
    return 1 if failed else 0


# ------------------------------------------------------------------------------------------------ command line
class Parser(argparse.ArgumentParser):
    def error(self, message):
        raise Usage(message)


def build_parser():
    p = Parser(prog="plan.py", description="Create, validate and drive a plan set (see the file header).")
    sub = p.add_subparsers(dest="cmd", required=True)
    n = sub.add_parser("new", help="scaffold a plan folder (skill copy only)")
    n.add_argument("--root", help="plan folder or file to create (default: plans/<slug> under .claude)")
    n.add_argument("--slug", required=True, help="plan slug: lowercase letters, digits and '-'")
    n.add_argument("--title", required=True, help="human title written into the plan files")
    n.add_argument("--key-width", type=int, default=3, help="digits in group and task keys, 2 to 6 (default 3)")
    n.add_argument("--small", action="store_true", help="write one small-change plan file instead of a folder")
    n.add_argument("--force", action="store_true", help="write into a non-empty folder or overwrite the file")
    v = sub.add_parser("validate", help="check the plan set or one group file")
    v.add_argument("--root", help="plan folder (default: the plan this script sits in)")
    v.add_argument("--file", help="validate one group file (small-change plan) instead of a folder")
    v.add_argument("--write", action="store_true", help="regenerate the README marker blocks first")
    v.add_argument("--strict", action="store_true", help="promote warnings to errors; require Risk and Rollback")
    v.add_argument("--fixture", action="store_true", help="skip Paths existence and the scripts/briefs presence checks")
    v.add_argument("--codes", help="report only these check codes, comma-separated (for example D,T)")
    r = sub.add_parser("ready", help="list the dispatchable tasks, one line per pick")
    r.add_argument("--root", help="plan folder (default: the plan this script sits in)")
    r.add_argument("--lanes", type=int, help="maximum picks (default: the plan-config lanes)")
    for name, text in (("status", "print the dashboard, open questions, manual Verify count and WIP warnings"),
                       ("graph", "print waves, the critical path and slack per group")):
        s = sub.add_parser(name, help=text)
        s.add_argument("--root", help="plan folder (default: the plan this script sits in)")
    t = sub.add_parser("tick", help="mark a task and write Result lines")
    t.add_argument("key", help="task key such as G001.2")
    t.add_argument("--mark", required=True, choices=("x", "~", "!", "-", "open"),
                   help="x done, ~ dispatched, ! blocked, - dropped, open reopen")
    t.add_argument("--result", help="Result text; for ! the Trigger text, for - the Dropped text")
    t.add_argument("--replace-result", action="store_true", help="replace the existing Result lines")
    t.add_argument("--agent", help="agent id for the dispatch Result line (only with ~)")
    t.add_argument("--date", help="dispatch date YYYY-MM-DD (default: today)")
    t.add_argument("--dry-run", action="store_true", help="print the diff and write nothing")
    t.add_argument("--root", help="plan folder (default: the plan this script sits in)")
    g = sub.add_parser("group", help="rewrite a group's Status/Commit and Base lines")
    g.add_argument("key", help="group key such as G001")
    g.add_argument("--status", help="new Status, optionally with a commit: done:abc1234")
    g.add_argument("--base", help="Base commit SHA of the group's worktree")
    g.add_argument("--root", help="plan folder (default: the plan this script sits in)")
    sub.add_parser("selftest", help="build fixtures in a temp directory and assert every check code fires")
    sub.add_parser("version", help="print the tool version stamp")
    return p


def main(argv=None):
    try:
        a = build_parser().parse_args(argv)
        if a.cmd == "validate" and a.root and a.file:
            raise Usage("use --root or --file, not both")
        if a.cmd == "version":
            print(PLAN_TOOL_VERSION)
            return 0
        handler = {"new": cmd_new, "validate": cmd_validate, "ready": cmd_ready, "status": cmd_status,
                   "graph": cmd_graph, "tick": cmd_tick, "group": cmd_group, "selftest": cmd_selftest}[a.cmd]
        return handler(a)
    except Usage as exc:
        print(f"plan.py: error: {exc}", file=sys.stderr)
        return 64
    except KeyboardInterrupt:
        return 1
    except BrokenPipeError:
        return 1
    except Exception as exc:  # a crash is a bug: say so in one line, never a traceback
        print(f"plan.py: internal error: {type(exc).__name__}: {exc}; please report it", file=sys.stderr)
        return 1


if __name__ == "__main__":
    for stream in (sys.stdout, sys.stderr):
        with contextlib.suppress(Exception):
            stream.reconfigure(encoding="utf-8")
    sys.exit(main())
