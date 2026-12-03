#!/usr/bin/env python3
"""lint_skill.py - check Claude Code skill folders against the house skill standard.

Reads each skill folder as plain text (nothing in it is imported or executed) and reports frontmatter, name and
description limits, SKILL.md length, worked examples and links, routing coverage of references/ and the Templates table,
the footer and Verified date of every reference file, the script headers, the eval files, absolute home paths and an
optional forbidden-pattern scan. Scripts in the linted skill may be in any language: a script is a top-level file in
scripts/ with a known script extension or a `#!` first line, or any file below scripts/ that SKILL.md invokes as
`${CLAUDE_SKILL_DIR}/scripts/<file>`, with any interpreter or none. This linter itself is Python 3.10+ standard library
only, one self-contained file; run it with `python3 -I` so the script's own folder is not on sys.path.

Usage:
    python3 -I lint_skill.py <skill-dir>... [--forbid REGEX]... [--strict] [--json]

Options:
    --forbid REGEX   error `forbidden-match` for every line of any text file in the skill that matches the regular
                     expression (Python syntax); repeat the option for several patterns. The only built-in pattern is
                     the absolute home path warning (`absolute-path`); repo and product names are never built in.
    --strict         report warnings as errors.
    --json           print one JSON document ({"findings": [...], "summary": {...}}) instead of text lines.

Output: one line per finding, `LEVEL code path:line: message`, then a summary line. Findings are grouped per skill and
sorted by path and line.

Exit codes: 0 no errors (and no warnings under --strict); 1 at least one error; 64 usage error (bad option, missing
folder, invalid regex).
"""

from __future__ import annotations

import argparse
import datetime
import json
import os
import re
import sys
from dataclasses import asdict, dataclass

KNOWN_KEYS = {
    "name", "description", "when_to_use", "argument-hint", "arguments", "disable-model-invocation", "user-invocable",
    "allowed-tools", "disallowed-tools", "model", "effort", "context", "agent", "background", "hooks", "paths",
    "shell", "metadata", "license", "compatibility",
}
NAME_RE = re.compile(r"^[a-z0-9]+(?:-[a-z0-9]+)*$")
VERIFIED_RE = re.compile(r"^Verified against .+ on (\S+)\.$")
DATE_SHAPE_RE = re.compile(r"[0-9]{4}-[0-9]{2}-[0-9]{2}")
DATE_PLACEHOLDER = "YYYY-MM-DD"
SOURCES_RE = re.compile(r"^##\s+Sources\s*$")
EXAMPLE_RE = re.compile(r"^\*\*\d+\.\s")
LINK_RE = re.compile(r"\[[^\]]*\]\(\s*<?([^)\s>]+)>?(?:\s+\"[^\"]*\")?\s*\)")
# A script path written with the skill-directory variable: any file name or extension, optionally in a subfolder.
SCRIPT_RE = re.compile(r"\$\{CLAUDE_SKILL_DIR\}/scripts/(?:[\w.-]+/)*[\w.-]*\w")
# In a reference: a command word or flag right before the variable (any interpreter, or a direct `${...}/scripts/x`
# call at the start of a line), or any concrete script path written with the variable.
REF_COMMAND_RE = re.compile(
    r"(?:[\w.+-]\s+|^\s*|\$\s+)\$\{CLAUDE_SKILL_DIR\}/scripts/|\$\{CLAUDE_SKILL_DIR\}/scripts/(?:[\w.-]+/)*[\w.-]*\w")
# Extensions treated as scripts in scripts/ even when SKILL.md does not invoke them; anything else needs a shebang.
SCRIPT_EXTENSIONS = {
    "awk", "bash", "bat", "cjs", "cmd", "cs", "csx", "cts", "dart", "exs", "fish", "fsx", "go", "groovy", "java", "jl",
    "js", "kts", "lua", "mjs", "mts", "nu", "php", "pl", "ps1", "py", "r", "rb", "rs", "sh", "swift", "tcl", "ts", "zsh",
}
PLACEHOLDER_RE = re.compile(r"\{\{[A-Za-z0-9_]+\}\}|(?<![\w`])(?:TODO|FIXME|TBD)(?=[:(\]]|\s*$)")
RESERVED_NAME_RE = re.compile(r"^(?:synced|anthropic-skills.*)$")
ABSOLUTE_PATH_RE = re.compile(
    r"(?<![\w.~/-])/(?:home|Users)/[A-Za-z0-9._-]+/|(?<!\w)[A-Za-z]:\\{1,2}Users\\{1,2}[A-Za-z0-9._-]+\\")
MAX_DESCRIPTION = 1024
MAX_LISTING = 1536
MAX_COMPATIBILITY = 500
MAX_NAME = 64
BODY_ERROR_LINES = 500
BODY_WARN_LINES = 250
MANDATORY_REFERENCES = ("pitfalls.md", "deprecations.md", "decision-guides.md")
SKIP_DIRS = {".git", "__pycache__", "node_modules"}


@dataclass
class Finding:
    """One lint result."""

    level: str
    code: str
    path: str
    line: int
    message: str


class Report:
    """Collects findings for one skill; `base` is the skill folder as the user typed it."""

    def __init__(self, base: str) -> None:
        self.base = base
        self.findings: list[Finding] = []

    def add(self, level: str, code: str, rel: str, line: int, message: str) -> None:
        self.findings.append(Finding(level, code, os.path.join(self.base, rel) if rel else self.base, line, message))

    def error(self, code: str, rel: str, line: int, message: str) -> None:
        self.add("ERROR", code, rel, line, message)

    def warn(self, code: str, rel: str, line: int, message: str) -> None:
        self.add("WARN", code, rel, line, message)


class UsageParser(argparse.ArgumentParser):
    """argparse exits 2 on bad arguments; this house standard uses 64."""

    def error(self, message: str) -> None:  # type: ignore[override]
        self.print_usage(sys.stderr)
        print(f"error: {message}", file=sys.stderr)
        sys.exit(64)


def read_lines(path: str) -> list[str]:
    """Read a text file with universal newlines and no BOM; drops the empty element after a final newline."""
    with open(path, "rb") as handle:
        text = handle.read().decode("utf-8-sig")
    lines = text.replace("\r\n", "\n").replace("\r", "\n").split("\n")
    if lines and lines[-1] == "":
        lines.pop()
    return lines


def strip_code(lines: list[str]) -> list[str]:
    """Blank fenced code blocks and remove inline code spans, keeping line numbers stable."""
    out: list[str] = []
    fence = ""
    for line in lines:
        stripped = line.strip()
        marker = re.match(r"^(`{3,}|~{3,})", stripped)
        if fence:
            if marker and marker.group(1)[0] == fence[0] and len(marker.group(1)) >= len(fence):
                fence = ""
            out.append("")
            continue
        if marker:
            fence = marker.group(1)
            out.append("")
            continue
        out.append(re.sub(r"(`+)(?:(?!\1).)+?\1", "", line))
    return out


# ----------------------------------------------------------------------------------------------------------------
# Minimal YAML subset for frontmatter: scalars, flow lists, block lists, one-level maps, folded/literal blocks.
# ----------------------------------------------------------------------------------------------------------------

def parse_quoted(text: str) -> tuple[str, str] | None:
    """Parse a leading quoted scalar; returns (value, remainder) or None when unterminated."""
    quote = text[0]
    out: list[str] = []
    i = 1
    escapes = {"n": "\n", "t": "\t", '"': '"', "\\": "\\", "/": "/"}
    while i < len(text):
        char = text[i]
        if quote == '"' and char == "\\" and i + 1 < len(text):
            out.append(escapes.get(text[i + 1], text[i + 1]))
            i += 2
            continue
        if quote == "'" and char == "'" and text[i + 1:i + 2] == "'":
            out.append("'")
            i += 2
            continue
        if char == quote:
            return "".join(out), text[i + 1:]
        out.append(char)
        i += 1
    return None


def parse_scalar(text: str, line_no: int, errors: list[tuple[int, str]]) -> tuple[str, str]:
    """Parse one scalar; returns (value, style) with style in {'quoted', 'plain'}."""
    text = text.strip()
    if text[:1] in ("'", '"'):
        parsed = parse_quoted(text)
        if parsed is None:
            errors.append((line_no, "unterminated quoted string"))
            return text, "plain"
        value, rest = parsed
        rest = rest.strip()
        if rest and not rest.startswith("#"):
            errors.append((line_no, "unexpected text after a quoted string"))
        return value, "quoted"
    if re.search(r"\s#", text):
        errors.append((line_no, "' #' starts a YAML comment inside a plain value; quote the value"))
    if re.search(r":(?:\s|$)", text):
        errors.append((line_no, "': ' inside a plain value is invalid YAML; quote the value"))
    return text, "plain"


def parse_frontmatter(lines: list[str]) -> tuple[dict, dict, list[tuple[int, str]]]:
    """Parse frontmatter lines; returns (data, info, errors) with 0-based line numbers relative to `lines`."""
    data: dict = {}
    info: dict = {}
    errors: list[tuple[int, str]] = []
    key_re = re.compile(r"^([A-Za-z0-9_.-]+):(?: +(.*))?$")
    count = len(lines)
    i = 0
    while i < count:
        raw = lines[i]
        if not raw.strip() or raw.lstrip().startswith("#") and raw[0] not in " \t":
            i += 1
            continue
        if "\t" in raw[: len(raw) - len(raw.lstrip())]:
            errors.append((i, "tab character used for indentation"))
        if raw[0] in " \t":
            errors.append((i, "unexpected indentation"))
            i += 1
            continue
        match = key_re.match(raw.rstrip())
        if not match:
            errors.append((i, "line is not 'key: value'"))
            i += 1
            continue
        key = match.group(1)
        value = (match.group(2) or "").strip()
        block: list[tuple[int, str]] = []
        j = i + 1
        while j < count and (not lines[j].strip() or lines[j][0] in " \t"):
            block.append((j, lines[j]))
            j += 1
        while block and not block[-1][1].strip():
            block.pop()
        if key in data:
            errors.append((i, f"duplicate key '{key}'"))
        style = "plain"
        result: object
        if re.fullmatch(r"[>|][+-]?\d*", value):
            texts = [text.strip() for _, text in block]
            if value[0] == ">":
                result = re.sub(r"\n{2,}", "\n", " ".join(texts).replace("  ", " ")).strip()
                style = "folded"
            else:
                result = "\n".join(texts).strip()
                style = "literal"
        elif value == "":
            content = [(n, t) for n, t in block if t.strip()]
            if not content:
                result, style = "", "empty"
            elif re.match(r"^\s+-(?:\s|$)", content[0][1]):
                items = []
                for n, text in content:
                    item = re.match(r"^\s+-(?:\s+(.*))?$", text)
                    if not item:
                        errors.append((n, "list items must all start with '- '"))
                        continue
                    items.append(parse_scalar(item.group(1) or "", n, errors)[0])
                result, style = items, "list"
            else:
                mapping = {}
                for n, text in content:
                    entry = re.match(r"""^\s+("[^"]+"|'[^']+'|[A-Za-z0-9_.-]+):(?: +(.*))?$""", text)
                    if not entry:
                        errors.append((n, "map entries must be 'key: value' (one level only)"))
                        continue
                    sub = entry.group(1).strip("\"'")
                    sub_value = (entry.group(2) or "").strip()
                    if sub_value == "":
                        errors.append((n, f"nested value under '{sub}' is not supported"))
                    mapping[sub] = parse_scalar(sub_value, n, errors)[0] if sub_value else ""
                result, style = mapping, "map"
        elif value.startswith("["):
            if not value.endswith("]"):
                errors.append((i, "flow list must close on the same line"))
                result = []
            else:
                inner = value[1:-1].strip()
                result = [parse_scalar(p, i, errors)[0] for p in inner.split(",") if p.strip()]
            style = "list"
        elif value.startswith("{"):
            errors.append((i, "flow mappings are not supported; use a block map"))
            result = {}
            style = "map"
        elif value[:1] in ("'", '"'):
            joined = " ".join([value] + [t.strip() for _, t in block])
            result, style = parse_scalar(joined, i, errors)
            if block:
                style = "quoted-multiline"
        else:
            result, style = parse_scalar(value, i, errors)
            if block:
                folded = " ".join([value] + [t.strip() for _, t in block if t.strip()])
                result, style = folded, "plain-multiline"
        data[key] = result
        info[key] = {"line": i, "style": style}
        i = j
    return data, info, errors


# ----------------------------------------------------------------------------------------------------------------
# Checks
# ----------------------------------------------------------------------------------------------------------------

def parse_allowed_tools(value: object) -> list[str]:
    """Return the command text of each Bash rule in `allowed-tools`, without the trailing wildcard."""
    text = " ".join(value) if isinstance(value, list) else str(value or "")
    commands = []
    for token in re.findall(r"[A-Za-z_][\w:-]*\([^)]*\)|\S+", text):
        match = re.fullmatch(r"Bash\((.*)\)", token)
        if match:
            commands.append(re.sub(r"(?: \*|:\*)$", "", match.group(1)))
    return commands


def check_skill_md(root: str, report: Report) -> tuple[dict, list[str]]:
    """Check SKILL.md; returns (frontmatter data, body lines) for later checks."""
    rel = "SKILL.md"
    path = os.path.join(root, rel)
    if not os.path.isfile(path):
        report.error("skill-md-missing", rel, 1, "SKILL.md not found")
        return {}, []
    with open(path, "rb") as handle:
        if handle.read(3) == b"\xef\xbb\xbf":
            report.warn("bom", rel, 1,
                        "SKILL.md starts with a UTF-8 BOM; save it without one so '---' is the first thing in the file")
    lines = read_lines(path)
    if not lines or lines[0].strip() != "---":
        report.error("frontmatter-missing", rel, 1, "SKILL.md must start with a '---' frontmatter line")
        return {}, lines
    end = next((i for i in range(1, len(lines)) if lines[i].strip() == "---"), -1)
    if end < 0:
        report.error("frontmatter-invalid", rel, 1, "frontmatter is not closed by a '---' line")
        return {}, lines
    data, info, errors = parse_frontmatter(lines[1:end])
    for number, message in errors:
        report.error("frontmatter-invalid", rel, number + 2, message)
    body = lines[end + 1:]
    body_start = end + 2
    folder = os.path.basename(os.path.abspath(root))

    for key in data:
        if key not in KNOWN_KEYS:
            report.warn("unknown-key", rel, info[key]["line"] + 2,
                        f"frontmatter key '{key}' is not a documented Claude Code or Agent Skills field "
                        "(unknown keys are ignored by Claude Code and rejected by claude.ai upload)")

    name = data.get("name")
    name_line = info.get("name", {"line": 0})["line"] + 2
    if not isinstance(name, str) or not name:
        report.error("name-invalid", rel, name_line, "name is missing or empty")
    else:
        if len(name) > MAX_NAME or not NAME_RE.match(name):
            report.error("name-invalid", rel, name_line,
                         f"name '{name}' must be 1-{MAX_NAME} chars of [a-z0-9-], no leading, trailing or double hyphen")
        if name != folder:
            report.error("name-mismatch", rel, name_line, f"name '{name}' differs from the folder name '{folder}'")
        if RESERVED_NAME_RE.match(name) or RESERVED_NAME_RE.match(folder):
            report.warn("name-reserved", rel, name_line, "names 'synced' and 'anthropic-skills*' are reserved")

    description = data.get("description")
    desc_line = info.get("description", {"line": 0})["line"] + 2
    if not isinstance(description, str) or not description.strip():
        report.error("description-empty", rel, desc_line, "description is missing or empty")
    else:
        if len(description) > MAX_DESCRIPTION:
            report.error("description-too-long", rel, desc_line,
                         f"description is {len(description)} characters; the limit is {MAX_DESCRIPTION}")
        if "<" in description or ">" in description:
            report.error("description-angle-brackets", rel, desc_line,
                         "description contains '<' or '>' (Claude Code shows them escaped); use [x] instead")
        if "\u2014" in description or "\u2013" in description:
            report.warn("description-emdash", rel, desc_line,
                        "description contains an em or en dash; use a plain hyphen with spaces or reword")
        if info["description"]["style"] not in ("plain", "quoted"):
            report.warn("description-multiline", rel, desc_line, "description should be a single line")
        if "use when" not in description.lower():
            report.warn("description-no-use-when", rel, desc_line, "description has no 'Use when ...' trigger clause")
        extra = data.get("when_to_use")
        if isinstance(extra, str) and len(description) + len(extra) > MAX_LISTING:
            report.warn("listing-truncated", rel, desc_line,
                        f"description plus when_to_use is over {MAX_LISTING} characters and is cut in the skill listing")

    compat = data.get("compatibility")
    if isinstance(compat, str) and len(compat) > MAX_COMPATIBILITY:
        report.warn("compatibility-too-long", rel, info["compatibility"]["line"] + 2,
                    f"compatibility is {len(compat)} characters; the limit is {MAX_COMPATIBILITY}")
    if "metadata" in data and not isinstance(data["metadata"], dict):
        report.warn("metadata-invalid", rel, info["metadata"]["line"] + 2,
                    "metadata must be a map of string keys to string values")

    body_len = len(body)
    if body_len > BODY_ERROR_LINES:
        report.error("body-too-long", rel, body_start, f"SKILL.md body is {body_len} lines; the hard cap is {BODY_ERROR_LINES}")
    elif body_len > BODY_WARN_LINES:
        report.warn("body-long", rel, body_start, f"SKILL.md body is {body_len} lines; aim for about 160-220")

    check_examples(body, body_start, report)
    check_links(root, rel, body, body_start, report, error=True)
    check_script_rules(data, body, body_start, report)
    return data, body


def check_examples(body: list[str], start: int, report: Report) -> None:
    """Warn unless the 'Worked examples' section holds exactly three numbered examples."""
    plain = strip_code(body)
    section_start = next((i for i, line in enumerate(plain) if re.match(r"^##\s+Worked examples\b", line)), -1)
    if section_start < 0:
        report.warn("examples-count", "SKILL.md", start, "no '## Worked examples' section (expected exactly 3 examples)")
        return
    count = 0
    for line in plain[section_start + 1:]:
        if line.startswith("## "):
            break
        if EXAMPLE_RE.match(line):
            count += 1
    if count != 3:
        report.warn("examples-count", "SKILL.md", start + section_start, f"found {count} worked examples; expected exactly 3")


def relative_links(lines: list[str]) -> list[tuple[int, str]]:
    """Return (0-based line offset, target) for every relative markdown link outside code, without fragment or query."""
    found: list[tuple[int, str]] = []
    for offset, line in enumerate(strip_code(lines)):
        for target in LINK_RE.findall(line):
            if re.match(r"^[a-zA-Z][a-zA-Z0-9+.-]*:", target) or target.startswith("#") or "${" in target:
                continue
            clean = re.split(r"[#?]", target, maxsplit=1)[0]
            if clean:
                found.append((offset, clean))
    return found


def check_links(root: str, rel: str, lines: list[str], start: int, report: Report, error: bool) -> None:
    """Check that every relative markdown link resolves to a file or folder."""
    folder = os.path.dirname(os.path.join(root, rel))
    for offset, clean in relative_links(lines):
        if not os.path.exists(os.path.normpath(os.path.join(folder, clean))):
            code = "link-broken" if error else "ref-link-broken"
            (report.error if error else report.warn)(code, rel, start + offset, f"link target '{clean}' does not exist")


def walk_files(folder: str, skip_hidden: bool) -> list[str]:
    """Return every file below `folder` as a path relative to it with '/' separators, sorted."""
    found: list[str] = []
    for current, dirs, files in os.walk(folder):
        dirs[:] = sorted(d for d in dirs if d not in SKIP_DIRS)
        for name in sorted(files):
            if not (skip_hidden and name.startswith(".")):
                found.append(os.path.relpath(os.path.join(current, name), folder).replace(os.sep, "/"))
    return sorted(found)


def check_routing(root: str, body: list[str], report: Report) -> None:
    """Warn for every file below references/ that no SKILL.md link points to (a link to a folder covers its files)."""
    ref_root = os.path.join(os.path.abspath(root), "references")
    if not os.path.isdir(ref_root):
        return
    targets = {os.path.normpath(os.path.join(os.path.abspath(root), clean)) for _, clean in relative_links(body)}
    folders = [t for t in targets if os.path.isdir(t)]
    for name in walk_files(ref_root, skip_hidden=True):
        path = os.path.normpath(os.path.join(ref_root, *name.split("/")))
        if path not in targets and not any(path.startswith(folder + os.sep) for folder in folders):
            report.warn("routing-missing", f"references/{name}", 1,
                        "no link in SKILL.md points to this file; add a routing row with a 'Load when' trigger")


def templates_section(body: list[str]) -> str:
    """Return the text of the SKILL.md '## Templates' section, or of the whole body when there is none."""
    plain = strip_code(body)
    begin = next((i for i, line in enumerate(plain) if re.match(r"^##\s+Templates\b", line)), -1)
    if begin < 0:
        return "\n".join(body)
    end = next((i for i in range(begin + 1, len(plain)) if plain[i].startswith("## ")), len(plain))
    return "\n".join(body[begin:end])


def check_templates_listed(root: str, body: list[str], report: Report) -> None:
    """Warn for every file below assets/templates/ that the Templates table does not mention by path or name."""
    folder = os.path.join(root, "assets", "templates")
    if not os.path.isdir(folder):
        return
    names = walk_files(folder, skip_hidden=False)
    text = templates_section(body)
    for name in names:
        base = name.rsplit("/", 1)[-1]
        candidates = [name] + ([base] if sum(1 for n in names if n.rsplit("/", 1)[-1] == base) == 1 else [])
        if not any(re.search(r"(?<![\w.-])" + re.escape(c) + r"(?![\w-])", text) for c in candidates):
            report.warn("template-unlisted", f"assets/templates/{name}", 1,
                        "the SKILL.md Templates table does not mention this file by name or link")


def check_script_rules(data: dict, body: list[str], start: int, report: Report) -> None:
    """Warn when a script invoked in the body has no `allowed-tools` rule that matches the written command."""
    commands = parse_allowed_tools(data.get("allowed-tools"))
    for offset, line in enumerate(body):
        for script in sorted(set(SCRIPT_RE.findall(line))):
            if not any(script in command and command in line for command in commands):
                report.warn("script-not-allowed", "SKILL.md", start + offset,
                            f"'{script}' is invoked without a matching allowed-tools Bash rule written the same way")


def check_verified_date(date: str, rel: str, line: int, report: Report) -> None:
    """The scaffold's literal YYYY-MM-DD is an unfilled placeholder; any other date must be a real calendar date."""
    if date == DATE_PLACEHOLDER:
        report.warn("placeholder", rel, line,
                    "the Verified date is still YYYY-MM-DD; set it to the day the sources were read")
        return
    try:
        datetime.date.fromisoformat(date)
    except ValueError:
        report.error("ref-verified-invalid-date", rel, line, f"the Verified date '{date}' is not a real calendar date")


def check_references(root: str, report: Report) -> None:
    """Check the footer layout of every reference file and the three mandatory files."""
    ref_root = os.path.join(root, "references")
    found: list[str] = []
    for folder, dirs, files in os.walk(ref_root):
        dirs[:] = sorted(d for d in dirs if d not in SKIP_DIRS)
        for name in sorted(files):
            if name.endswith(".md"):
                found.append(os.path.join(folder, name))
    top = {os.path.basename(p) for p in found if os.path.dirname(p) == ref_root}
    for mandatory in MANDATORY_REFERENCES:
        if mandatory not in top:
            report.error("mandatory-reference-missing", f"references/{mandatory}", 1,
                         f"mandatory reference file '{mandatory}' is missing")
    for path in found:
        rel = os.path.relpath(path, root).replace(os.sep, "/")
        lines = read_lines(path)
        content = [(i, text) for i, text in enumerate(lines) if text.strip()]
        if not content:
            report.error("ref-sources-missing", rel, 1, "reference file is empty")
            continue
        sources = next((i for i, text in enumerate(lines) if SOURCES_RE.match(text)), -1)
        if sources < 0:
            report.error("ref-sources-missing", rel, len(lines), "no '## Sources' section")
        elif not any("http" in text for text in lines[sources + 1:]):
            report.warn("sources-empty", rel, sources + 1, "'## Sources' lists no URL")
        last_index, last_text = content[-1]
        verified = VERIFIED_RE.match(last_text.rstrip())
        if not verified or not (verified.group(1) == DATE_PLACEHOLDER or DATE_SHAPE_RE.fullmatch(verified.group(1))):
            report.error("ref-verified-missing", rel, last_index + 1,
                         "last line must read 'Verified against <tool> <version> on YYYY-MM-DD.'")
        else:
            if sources >= 0 and last_index < sources:
                report.error("ref-verified-missing", rel, last_index + 1,
                             "the Verified line must come after '## Sources'")
            check_verified_date(verified.group(1), rel, last_index + 1, report)
        if lines[0].strip() == "---":
            report.warn("ref-frontmatter", rel, 1, "reference files carry no frontmatter")
        if not any(text.startswith("Applies to:") for text in lines[:12]):
            report.warn("ref-layout", rel, 1, "no 'Applies to:' line near the top")
        if not any(re.match(r"^##\s+Contents\s*$", text) for text in lines):
            report.warn("ref-layout", rel, 1, "no '## Contents' section")
        for number, text in enumerate(lines, start=1):
            if REF_COMMAND_RE.search(text):
                report.warn("ref-command", rel, number,
                            "runnable ${CLAUDE_SKILL_DIR} command in a reference file (the variable is not substituted there)")
        check_links(root, rel, lines, 1, report, error=False)


def line_of(lines: list[str], needle: str) -> int:
    """Best-effort 1-based line of the first line containing `needle`."""
    return next((i + 1 for i, text in enumerate(lines) if needle in text), 1)


def load_json(path: str, rel: str, code_missing: str, code_invalid: str, report: Report) -> tuple[object, list[str]] | None:
    """Load a JSON file or report why it cannot be used."""
    if not os.path.isfile(path):
        report.error(code_missing, rel, 1, f"{rel} not found")
        return None
    lines = read_lines(path)
    try:
        return json.loads("\n".join(lines)), lines
    except json.JSONDecodeError as exc:
        report.error(code_invalid, rel, exc.lineno, f"invalid JSON: {exc.msg}")
        return None


def check_evals(root: str, name: str, report: Report) -> None:
    """Validate evals/evals.json and evals/trigger-evals.json."""
    evals_rel, trigger_rel = "evals/evals.json", "evals/trigger-evals.json"
    loaded = load_json(os.path.join(root, evals_rel), evals_rel, "evals-missing", "evals-invalid", report)
    prompts: list[tuple[str, bool]] = []
    if loaded:
        doc, lines = loaded
        if not isinstance(doc, dict):
            report.error("evals-invalid", evals_rel, 1, "top level must be an object with skill_name and evals")
        else:
            if doc.get("skill_name") != name:
                report.error("evals-invalid", evals_rel, line_of(lines, "skill_name"),
                             f"skill_name must equal '{name}', found {doc.get('skill_name')!r}")
            items = doc.get("evals")
            if not isinstance(items, list) or not items:
                report.error("evals-invalid", evals_rel, 1, "'evals' must be a non-empty array")
                items = []
            for index, item in enumerate(items, start=1):
                prompts.append(check_eval_item(item, index, lines, evals_rel, report))
    trigger = load_json(os.path.join(root, trigger_rel), trigger_rel, "trigger-evals-missing", "trigger-evals-invalid", report)
    if trigger:
        doc, lines = trigger
        if not isinstance(doc, list):
            report.error("trigger-evals-invalid", trigger_rel, 1, "top level must be an array of {query, should_trigger}")
        else:
            for index, entry in enumerate(doc, start=1):
                valid = (isinstance(entry, dict) and isinstance(entry.get("query"), str)
                         and isinstance(entry.get("should_trigger"), bool))
                if not valid:
                    report.error("trigger-evals-invalid", trigger_rel, 1,
                                 f"entry {index} needs a string 'query' and a boolean 'should_trigger'")
            if loaded and prompts:
                if len(doc) != len(prompts):
                    report.error("trigger-mismatch", trigger_rel, 1, f"{len(doc)} trigger queries but {len(prompts)} evals")
                else:
                    for index, (entry, (prompt, flag)) in enumerate(zip(doc, prompts), start=1):
                        if isinstance(entry, dict) and (entry.get("query") != prompt or entry.get("should_trigger") != flag):
                            report.error("trigger-mismatch", trigger_rel, line_of(lines, str(entry.get("query"))[:40]),
                                         f"entry {index} does not mirror eval {index} (same order, query equals prompt)")
    positives = sum(1 for _, flag in prompts if flag)
    negatives = len(prompts) - positives
    if prompts and not (5 <= positives <= 7 and 3 <= negatives <= 5):
        report.warn("eval-split", evals_rel, 1,
                    f"{positives} should-trigger and {negatives} near-miss evals; aim for about 6 and 4")


def check_eval_item(item: object, index: int, lines: list[str], rel: str, report: Report) -> tuple[str, bool]:
    """Validate one eval object; returns (prompt, should_trigger) for the mirror check."""
    if not isinstance(item, dict):
        report.error("evals-invalid", rel, 1, f"eval {index} is not an object")
        return "", False
    line = line_of(lines, f'"id": {item.get("id")}') if "id" in item else 1
    if not isinstance(item.get("id"), int) or isinstance(item.get("id"), bool):
        report.error("evals-invalid", rel, line, f"eval {index}: 'id' must be an integer")
    elif item["id"] != index:
        report.warn("eval-id-sequence", rel, line, f"eval {index} has id {item['id']}; ids run 1..N in order")
    for key in ("prompt", "expected_output"):
        if not isinstance(item.get(key), str) or not item[key].strip():
            report.error("evals-invalid", rel, line, f"eval {index}: '{key}' must be a non-empty string")
    if not isinstance(item.get("should_trigger"), bool):
        report.error("evals-invalid", rel, line, f"eval {index}: 'should_trigger' must be true or false")
    eval_name = item.get("eval_name")
    if not isinstance(eval_name, str) or not eval_name:
        report.warn("eval-name-format", rel, line, f"eval {index}: add an 'eval_name' in lowercase words")
    elif eval_name != eval_name.lower() or not re.fullmatch(r"[a-z0-9 -]+", eval_name):
        report.warn("eval-name-format", rel, line, f"eval {index}: 'eval_name' should be lowercase words")
    for key in ("files", "expectations"):
        if key not in item:
            report.warn("evals-invalid", rel, line, f"eval {index}: add '{key}' (an array)")
        elif not isinstance(item[key], list) or not all(isinstance(x, str) for x in item[key]):
            report.error("evals-invalid", rel, line, f"eval {index}: '{key}' must be an array of strings")
    prompt = item.get("prompt") if isinstance(item.get("prompt"), str) else ""
    return prompt, item.get("should_trigger") is True


def check_placeholders(root: str, report: Report) -> None:
    """Warn about unfilled placeholders and TODO-style markers outside templates, scripts and code spans."""
    for folder, dirs, files in os.walk(root):
        dirs[:] = sorted(d for d in dirs if d not in SKIP_DIRS and d not in ("assets", "scripts"))
        for name in sorted(files):
            if not name.endswith((".md", ".json")):
                continue
            path = os.path.join(folder, name)
            rel = os.path.relpath(path, root).replace(os.sep, "/")
            lines = read_lines(path)
            checked = strip_code(lines) if name.endswith(".md") else lines
            for number, text in enumerate(checked, start=1):
                found = PLACEHOLDER_RE.search(text)
                if found:
                    report.warn("placeholder", rel, number, f"unfilled placeholder or marker '{found.group(0)}'")


def script_files(root: str, data: dict, body: list[str]) -> list[str]:
    """Return the scripts below scripts/ as paths relative to it: top-level files with a script extension or a shebang,
    plus every existing file that SKILL.md or its allowed-tools rules name as `${CLAUDE_SKILL_DIR}/scripts/<file>`."""
    scripts = os.path.join(root, "scripts")
    if not os.path.isdir(scripts):
        return []
    found: set[str] = set()
    for name in os.listdir(scripts):
        path = os.path.join(scripts, name)
        if not os.path.isfile(path):
            continue
        extension = os.path.splitext(name)[1].lstrip(".").lower()
        if extension in SCRIPT_EXTENSIONS:
            found.add(name)
            continue
        try:
            with open(path, "rb") as handle:
                if handle.read(2) == b"#!":
                    found.add(name)
        except OSError:
            continue
    texts = list(body) + parse_allowed_tools(data.get("allowed-tools"))
    for text in texts:
        for match in SCRIPT_RE.findall(text):
            relative = match.split("/scripts/", 1)[1]
            if os.path.isfile(os.path.join(scripts, *relative.split("/"))):
                found.add(relative)
    return sorted(found)


def check_script_headers(root: str, data: dict, body: list[str], report: Report) -> None:
    """Warn when a script header has no `Usage:` line or no exit-codes text, whatever its language and comment style."""
    for name in script_files(root, data, body):
        try:
            head = read_lines(os.path.join(root, "scripts", *name.split("/")))[:60]
        except (UnicodeDecodeError, OSError):
            continue
        if not any("Usage:" in text for text in head):
            report.warn("script-header", f"scripts/{name}", 1, "script header has no 'Usage:' line")
        if not re.search(r"exit\s+codes?", "\n".join(head), re.IGNORECASE):
            report.warn("script-header", f"scripts/{name}", 1,
                        "script header documents no exit codes (0 ok, 1 findings, 64 usage)")


def check_portability(root: str, report: Report) -> None:
    """Warn about absolute home paths; angle-bracket or brace placeholders such as `/home/<user>/` never match."""
    for name in walk_files(root, skip_hidden=False):
        try:
            lines = read_lines(os.path.join(root, *name.split("/")))
        except (UnicodeDecodeError, OSError):
            continue
        for number, text in enumerate(lines, start=1):
            found = ABSOLUTE_PATH_RE.search(text)
            if found:
                report.warn("absolute-path", name, number,
                            f"absolute home path '{found.group(0)}' is not portable; use a placeholder or a relative path")


def check_forbidden(root: str, patterns: list[re.Pattern[str]], report: Report) -> None:
    """Report every line of every text file that matches a --forbid pattern."""
    for folder, dirs, files in os.walk(root):
        dirs[:] = sorted(d for d in dirs if d not in SKIP_DIRS)
        for name in sorted(files):
            path = os.path.join(folder, name)
            try:
                lines = read_lines(path)
            except (UnicodeDecodeError, OSError):
                continue
            rel = os.path.relpath(path, root).replace(os.sep, "/")
            for number, text in enumerate(lines, start=1):
                for pattern in patterns:
                    found = pattern.search(text)
                    if found:
                        report.error("forbidden-match", rel, number, f"matches --forbid /{pattern.pattern}/ at '{found.group(0)}'")


def lint_skill(root: str, patterns: list[re.Pattern[str]], base: str) -> list[Finding]:
    """Run every check against one skill folder."""
    report = Report(base)
    data, body = check_skill_md(root, report)
    if os.path.isfile(os.path.join(root, "SKILL.md")):
        check_routing(root, body, report)
        check_templates_listed(root, body, report)
    check_references(root, report)
    name = data.get("name") if isinstance(data.get("name"), str) else os.path.basename(os.path.abspath(root))
    check_evals(root, name, report)
    check_placeholders(root, report)
    check_script_headers(root, data, body, report)
    check_portability(root, report)
    if patterns:
        check_forbidden(root, patterns, report)
    return sorted(report.findings, key=lambda f: (f.path, f.line, f.code))


def main(argv: list[str]) -> int:
    """Entry point; returns the process exit code."""
    parser = UsageParser(prog="lint_skill.py", description="Lint Claude Code skill folders against the house standard.")
    parser.add_argument("skills", nargs="+", metavar="skill-dir", help="skill folder (the one that holds SKILL.md)")
    parser.add_argument("--forbid", action="append", default=[], metavar="REGEX", help="error on any line matching REGEX")
    parser.add_argument("--strict", action="store_true", help="treat warnings as errors")
    parser.add_argument("--json", action="store_true", help="print JSON instead of text lines")
    args = parser.parse_intermixed_args(argv)
    patterns: list[re.Pattern[str]] = []
    for text in args.forbid:
        try:
            patterns.append(re.compile(text))
        except re.error as exc:
            print(f"error: invalid --forbid regex {text!r}: {exc}", file=sys.stderr)
            return 64
    for skill in args.skills:
        if not os.path.isdir(skill):
            print(f"error: not a directory: {skill}", file=sys.stderr)
            return 64
    findings: list[Finding] = []
    for skill in args.skills:
        findings.extend(lint_skill(skill, patterns, skill.rstrip("/\\") or skill))
    if args.strict:
        for finding in findings:
            finding.level = "ERROR"
    errors = sum(1 for f in findings if f.level == "ERROR")
    warnings = len(findings) - errors
    if args.json:
        summary = {"errors": errors, "warnings": warnings, "skills": len(args.skills)}
        print(json.dumps({"findings": [asdict(f) for f in findings], "summary": summary}, indent=2))
    else:
        for finding in findings:
            print(f"{finding.level} {finding.code} {finding.path}:{finding.line}: {finding.message}")
        print(f"Summary: {errors} error(s), {warnings} warning(s) in {len(args.skills)} skill(s)")
    return 1 if errors else 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
