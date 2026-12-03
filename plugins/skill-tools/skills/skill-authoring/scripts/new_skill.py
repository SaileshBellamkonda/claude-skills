#!/usr/bin/env python3
"""new_skill.py - scaffold a Claude Code skill in the house layout from the bundled templates.

Creates <root>/<name>/ with SKILL.md, references/ (one topic file plus the mandatory pitfalls, deprecations and
decision-guides files), evals/evals.json and a mirrored evals/trigger-evals.json, and optionally one starter script
per chosen language. The templates are read from ../assets/templates relative to this script, so the script works
from any install location. Everything that can be computed is filled in (name, title, the allowed-tools rules, the
compatibility line and the script commands); what only the author knows is left as [TODO] or TODO: markers, and the
Verified date of every reference file is the literal YYYY-MM-DD until the author has read the sources. lint_skill.py
reports all of these as `placeholder` findings.

This tool itself is Python 3.10+ standard library only, one self-contained file; run it with `python3 -I` so the
script's own folder is not put on sys.path. The skills it creates can bundle scripts in any language.

Usage:
    python3 -I new_skill.py --root <skills-dir> --name <name> [--lang LANG]... [--profiles FILE]... [--force]
    python3 -I new_skill.py --list-langs [--profiles FILE]...

Options:
    --root DIR       folder that holds skills (for example a project's .claude/skills); created when missing.
    --name NAME      skill name: 1-64 chars of [a-z0-9-], no leading, trailing or double hyphen; also the folder name.
                     The reserved names `synced` and `anthropic-skills*` are refused.
    --lang LANG      starter script language(s). Repeat the option, give a comma list, or both:
                     `--lang python --lang bash` equals `--lang python,bash`. Each name is a language profile or one
                     of its aliases (see --list-langs). For a language without a profile give one spec per option,
                     NAME:EXT:COMMENT:RUN, for example `--lang 'perl:pl:#:perl'` or `--lang 'lua:lua:--:lua {script}'`:
                     EXT is the file extension without a dot (may be empty), COMMENT the line-comment prefix (no colon)
                     and RUN the command before the script's arguments, where {script} marks the script path (appended
                     when absent). A spec's starter holds the header and a TODO body. `none`, or no --lang at all,
                     creates no script. No language is the default.
    --profiles FILE  extra language profiles: a JSON file with the schema of assets/script-languages.json; repeatable.
                     A profile there replaces a built-in profile of the same name.
    --list-langs     print the known languages (name, aliases, extension, run command, runtime) and exit.
    --force          write into an existing non-empty folder, overwriting the files this script creates.

Each language gets one starter script, scripts/check.<ext> (scripts/check-<language>.<ext> when two languages share an
extension), built from assets/templates/scripts/script.template plus the profile's header lines, body and extra files
(for C#, the MSBuild isolation files), one allowed-tools Bash rule and one row in the SKILL.md Scripts section.

Output: one `created <relative path>` line per file, then a final `Created skill ...` line.

Exit codes: 0 created (or languages listed); 1 refused (existing non-empty folder without --force) or a template or
the bundled profiles file is missing; 64 usage error (bad option, invalid or reserved name, unknown language, bad spec
or profiles file).
"""

from __future__ import annotations

import argparse
import json
import os
import re
import sys
from dataclasses import dataclass, field

NAME_RE = re.compile(r"^[a-z0-9]+(?:-[a-z0-9]+)*$")
RESERVED_NAME_RE = re.compile(r"^(?:synced|anthropic-skills.*)$")
LANG_NAME_RE = re.compile(r"^[a-z0-9][a-z0-9+#._-]*$")
EXTENSION_RE = re.compile(r"^[A-Za-z0-9_+-]*$")
DATE_PLACEHOLDER = "YYYY-MM-DD"
MARKER = "Copy, drop .template, rename."
CLAUDE_CODE_VERSION = "Claude Code 2.1+"
SCRIPT_STEM = "check"
SCRIPT_ARGS = "<file>..."
SCRIPT_TEMPLATE = "scripts/script.template"
PROFILES_FILE = "script-languages.json"
SPEC_BODY = (
    "TODO: implement the script in this language. Print the Usage line to stderr and exit 64 when it is called",
    "without arguments or with a bad option; exit 1 when there are findings and 0 otherwise.",
)


class UsageError(Exception):
    """A bad command-line value; reported with exit code 64."""


class UsageParser(argparse.ArgumentParser):
    """argparse exits 2 on bad arguments; this house standard uses 64."""

    def error(self, message: str) -> None:  # type: ignore[override]
        self.print_usage(sys.stderr)
        print(f"error: {message}", file=sys.stderr)
        sys.exit(64)


@dataclass
class Language:
    """One resolved script language: a profile from a JSON file, or a NAME:EXT:COMMENT:RUN spec."""

    name: str
    extension: str
    comment: str
    run: str
    requires: str = ""
    aliases: list[str] = field(default_factory=list)
    shebang: str = ""
    header: list[str] = field(default_factory=list)
    body: list[str] = field(default_factory=list)
    files: dict[str, str] = field(default_factory=dict)
    notes: str = ""
    base: str = ""
    custom: bool = False


def validate_run(run: str, where: str) -> str:
    """Normalize a run command so it holds exactly one {script}; reject text that breaks an allowed-tools rule."""
    run = run.strip()
    if not run:
        raise UsageError(f"{where}: the run command is empty")
    if "(" in run or ")" in run or "\n" in run:
        raise UsageError(f"{where}: the run command may not contain parentheses or newlines (they break the Bash(...) rule)")
    count = run.count("{script}")
    if count == 0:
        run += " {script}"
    elif count > 1:
        raise UsageError(f"{where}: the run command holds {{script}} more than once")
    if run.startswith("{script}"):
        raise UsageError(f"{where}: the run command must name the interpreter before {{script}} (never run ./script)")
    return run


def profile_from_json(name: str, data: object, base: str, where: str) -> Language:
    """Build a Language from one profile object of a profiles file."""
    if not isinstance(data, dict):
        raise UsageError(f"{where}: profile '{name}' must be an object")
    if not LANG_NAME_RE.match(name):
        raise UsageError(f"{where}: profile name '{name}' must be lowercase letters, digits and + # . _ -")
    for key in ("extension", "comment", "run"):
        if not isinstance(data.get(key), str):
            raise UsageError(f"{where}: profile '{name}' needs a string '{key}'")
    extension = data["extension"].lstrip(".")
    if not EXTENSION_RE.match(extension):
        raise UsageError(f"{where}: profile '{name}' has an invalid extension '{extension}'")
    if not data["comment"].strip():
        raise UsageError(f"{where}: profile '{name}' needs a non-empty 'comment' prefix")
    lists = {key: data.get(key, []) for key in ("aliases", "header", "body")}
    for key, value in lists.items():
        if not isinstance(value, list) or not all(isinstance(item, str) for item in value):
            raise UsageError(f"{where}: profile '{name}': '{key}' must be an array of strings")
    files = data.get("files", {})
    if not isinstance(files, dict) or not all(isinstance(k, str) and isinstance(v, str) for k, v in files.items()):
        raise UsageError(f"{where}: profile '{name}': 'files' must map output names to template paths")
    for key in ("requires", "shebang", "notes"):
        if not isinstance(data.get(key, ""), str):
            raise UsageError(f"{where}: profile '{name}': '{key}' must be a string")
    return Language(
        name=name, extension=extension, comment=data["comment"].strip(),
        run=validate_run(data["run"], f"{where}: profile '{name}'"), requires=data.get("requires", ""),
        aliases=[alias.lower() for alias in lists["aliases"]], shebang=data.get("shebang", ""), header=lists["header"],
        body=lists["body"], files=files, notes=data.get("notes", ""), base=base,
    )


def load_profiles(path: str, base: str) -> dict[str, Language]:
    """Read a profiles file: {"profiles": {name: profile}}. Raises OSError or UsageError."""
    with open(path, "rb") as handle:
        try:
            doc = json.loads(handle.read().decode("utf-8-sig"))
        except (json.JSONDecodeError, UnicodeDecodeError) as exc:
            raise UsageError(f"{path}: invalid JSON: {exc}") from exc
    profiles = doc.get("profiles") if isinstance(doc, dict) else None
    if not isinstance(profiles, dict):
        raise UsageError(f"{path}: the top level must be an object with a 'profiles' object")
    return {name.lower(): profile_from_json(name.lower(), data, base, path) for name, data in profiles.items()}


def parse_spec(spec: str) -> Language:
    """Parse NAME:EXT:COMMENT:RUN; RUN keeps any further colons."""
    parts = spec.split(":", 3)
    if len(parts) != 4:
        raise UsageError(f"--lang '{spec}': a custom language is NAME:EXT:COMMENT:RUN, for example 'perl:pl:#:perl'")
    name, extension, comment, run = (part.strip() for part in parts)
    name = name.lower()
    if "," in name:
        raise UsageError(f"--lang '{spec}': give a NAME:EXT:COMMENT:RUN spec in its own --lang, not in a comma list")
    extension = extension.lstrip(".")
    if not LANG_NAME_RE.match(name) or name == "none":
        raise UsageError(f"--lang '{spec}': NAME must be lowercase letters, digits and + # . _ - (and not 'none')")
    if not EXTENSION_RE.match(extension):
        raise UsageError(f"--lang '{spec}': EXT '{extension}' may hold only letters, digits, _ + -")
    if not comment:
        raise UsageError(f"--lang '{spec}': COMMENT, the line-comment prefix, is empty")
    run = validate_run(run, f"--lang '{spec}'")
    return Language(name=name, extension=extension, comment=comment, run=run, requires=run.split()[0], custom=True)


def resolve_languages(values: list[str], profiles: dict[str, Language]) -> list[Language]:
    """Turn the --lang values into an ordered, de-duplicated list of languages; [] means no script."""
    lookup: dict[str, Language] = {}
    for language in profiles.values():
        for key in [language.name, *language.aliases]:
            lookup.setdefault(key, language)
    chosen: list[Language] = []
    saw_none = False
    for value in values:
        items = [value.strip()] if ":" in value else [item.strip() for item in value.split(",")]
        for item in items:
            if not item:
                raise UsageError(f"--lang '{value}': empty language name")
            if ":" in item:
                language = parse_spec(item)
            elif item.lower() == "none":
                saw_none = True
                continue
            elif item.lower() in lookup:
                language = lookup[item.lower()]
            else:
                known = ", ".join(sorted(profiles))
                raise UsageError(f"unknown language '{item}'; known: {known}, none; or give NAME:EXT:COMMENT:RUN")
            if any(existing.name == language.name for existing in chosen):
                if language.custom:
                    raise UsageError(f"language '{language.name}' is given twice")
                continue
            chosen.append(language)
    if saw_none and chosen:
        raise UsageError("--lang none cannot be combined with other languages")
    return chosen


def script_names(languages: list[Language]) -> list[str]:
    """check.<ext> per language; check-<name>.<ext> for languages that share an extension."""
    def name(stem: str, extension: str) -> str:
        return f"{stem}.{extension}" if extension else stem

    names = []
    for language in languages:
        shared = sum(1 for other in languages if other.extension == language.extension) > 1
        safe = re.sub(r"[^a-z0-9_-]", "-", language.name)
        names.append(name(f"{SCRIPT_STEM}-{safe}" if shared else SCRIPT_STEM, language.extension))
    if len(set(names)) != len(names):
        raise UsageError("two languages would write the same script file; give them different names or extensions")
    return names


def yaml_scalar(text: str) -> str:
    """Quote a frontmatter value when a plain scalar would not parse."""
    if not text or re.search(r":(?:\s|$)|\s#", text) or text[0] in "[]{}&*!|>'\"%@`#,?-":
        return json.dumps(text, ensure_ascii=False)
    return text


def strip_template_header(text: str) -> str:
    """Remove the template's own header comment (the block that contains the 'Copy, drop' marker)."""
    index = text.find(MARKER)
    if index < 0 or index > 3000:
        return text
    start = text.rfind("<!--", 0, index)
    end = text.find("-->", index)
    if start >= 0 and end >= 0 and text.rfind("-->", start, index) < 0:
        rest = text[end + 3:].lstrip("\n")
        return text[:start] + rest
    lines = text.split("\n")
    hit = next(i for i, line in enumerate(lines) if MARKER in line)
    tokens = lines[hit].split()
    prefix = tokens[0] if tokens and not lines[hit].lstrip().startswith(MARKER) else ""
    if not prefix:
        return "\n".join(lines[:hit] + lines[hit + 1:])
    first = hit
    while first > 0 and lines[first - 1].lstrip().startswith(prefix):
        first -= 1
    last = hit
    while last + 1 < len(lines) and lines[last + 1].lstrip().startswith(prefix):
        last += 1
    rest = lines[last + 1:]
    while rest and not rest[0].strip():
        rest.pop(0)
    return "\n".join(lines[:first] + rest)


def fill(text: str, values: dict[str, str]) -> str:
    """Replace {{KEY}} placeholders; a placeholder alone on its line vanishes with the line when its value is empty."""
    for key, value in values.items():
        token = "{{" + key + "}}"
        if value == "":
            text = re.sub(r"^[ \t]*" + re.escape(token) + r"[ \t]*\n", "", text, flags=re.MULTILINE)
        text = text.replace(token, value)
    return text


def read_text(path: str) -> str:
    """Read one file as text with LF newlines."""
    with open(path, "rb") as handle:
        return handle.read().decode("utf-8-sig").replace("\r\n", "\n")


@dataclass
class Script:
    """One starter script to write: its language, file name and commands."""

    language: Language
    file: str

    @property
    def rule_command(self) -> str:
        """The command up to and including the script path, as the allowed-tools rule writes it."""
        head = self.language.run.split("{script}")[0].rstrip()
        return f"{head} ${{CLAUDE_SKILL_DIR}}/scripts/{self.file}".strip()

    @property
    def tail(self) -> str:
        """Text the run command puts between the script path and the script's arguments (for example `--`)."""
        return self.language.run.split("{script}", 1)[1].rstrip()

    @property
    def command(self) -> str:
        """The full SKILL.md command line."""
        return f"{self.rule_command}{self.tail} {SCRIPT_ARGS}"

    @property
    def usage(self) -> str:
        """The usage line written into the script itself (script name without the skill-directory variable)."""
        return f"{self.language.run.replace('{script}', self.file).rstrip()} {SCRIPT_ARGS}"


def scripts_section(scripts: list[Script]) -> str:
    """Build the '## Scripts' section for the chosen languages."""
    if not scripts:
        return "## Scripts\n\nThis skill ships no scripts.\n"
    rows = "".join(f"| `{s.file} {SCRIPT_ARGS}` | TODO: what the script does |\n" for s in scripts)
    commands = "\n".join(s.command for s in scripts)
    lead = ("Run it as written in its allowed-tools rule:" if len(scripts) == 1
            else "Run them as written in their allowed-tools rules:")
    notes = []
    for script in scripts:
        language = script.language
        if language.notes:
            note = fill(language.notes, {"SCRIPT_FILE": script.file})
        else:
            interpreter = language.run.split()[0]
            note = (f"Run `{script.file}` through `{interpreter}` as written above, never as `./{script.file}` (a CRLF "
                    "checkout breaks shebangs). TODO: say how the script stays isolated from the host project (the "
                    "configuration files, environment variables and package folders its runtime reads).")
        notes.append(f"`{script.file}` ({language.name}): {note}")
    body = "\n\n".join(notes)
    return (f"## Scripts\n\n| Script | Purpose |\n|---|---|\n{rows}\n{lead}\n\n```text\n{commands}\n```\n\n{body}\n\n"
            "Exit codes: 0 ok, 1 findings, 64 usage.\n")


def render_script(templates: str, script: Script) -> str:
    """Fill the generic script template for one language."""
    language = script.language
    comment = language.comment

    def commented(lines: list[str] | tuple[str, ...]) -> str:
        return "\n".join(f"{comment} {line}".rstrip() for line in lines)

    text = strip_template_header(read_text(os.path.join(templates, *SCRIPT_TEMPLATE.split("/"))))
    body = "\n".join(language.body) if language.body else commented(SPEC_BODY)
    text = fill(text, {"BODY": body, "PROFILE_HEADER": commented(language.header) if language.header else ""})
    values = {
        "COMMENT": comment,
        "SHEBANG": language.shebang,
        "SCRIPT_FILE": script.file,
        "USAGE": script.usage,
        "REQUIRES": language.requires or language.run.split()[0],
    }
    return fill(text, values).rstrip("\n") + "\n"


def extra_file(templates: str, language: Language, source: str) -> str:
    """Path of a profile's extra file: under assets/templates for bundled profiles, else relative to its profiles file."""
    if os.path.isabs(source):
        return source
    root = language.base or templates
    return os.path.normpath(os.path.join(root, *source.split("/")))


def build_files(templates: str, name: str, languages: list[Language]) -> dict[str, str]:
    """Return {relative output path: text} for the whole scaffold."""
    title = name.replace("-", " ").title()
    scripts = [Script(language, file) for language, file in zip(languages, script_names(languages))]
    runtimes: list[str] = []
    for script in scripts:
        runtime = script.language.requires or script.language.run.split()[0]
        if runtime not in runtimes:
            runtimes.append(runtime)
    compatibility = CLAUDE_CODE_VERSION
    if runtimes:
        joined = runtimes[0] if len(runtimes) == 1 else ", ".join(runtimes[:-1]) + " and " + runtimes[-1]
        compatibility += f"; {joined} for the bundled scripts"
    rules = " ".join(f"Bash({script.rule_command} *)" for script in scripts)
    values = {
        "SKILL_NAME": name,
        "SKILL_TITLE": title,
        "DATE": DATE_PLACEHOLDER,
        "COMPATIBILITY": yaml_scalar(compatibility),
        "ALLOWED_TOOLS_LINE": f"allowed-tools: {yaml_scalar(rules)}" if scripts else "",
        "SCRIPTS_SECTION": scripts_section(scripts).rstrip("\n"),
    }

    def render(relative: str, **extra: str) -> str:
        return fill(strip_template_header(read_text(os.path.join(templates, *relative.split("/")))), {**values, **extra})

    files = {
        "SKILL.md": render("SKILL.md.template") + "\n",
        "references/overview.md": render("reference.md.template", TITLE=f"{title} overview"),
        "references/pitfalls.md": render("pitfalls.md.template", TITLE=title),
        "references/deprecations.md": render("deprecations.md.template", TITLE=title),
        "references/decision-guides.md": render("decision-guides.md.template", TITLE=title),
        "evals/evals.json": render("evals.json.template"),
    }
    evals = json.loads(files["evals/evals.json"])
    mirror = [{"query": item["prompt"], "should_trigger": item["should_trigger"]} for item in evals["evals"]]
    files["evals/trigger-evals.json"] = json.dumps(mirror, indent=2, ensure_ascii=False) + "\n"
    for script in scripts:
        files[f"scripts/{script.file}"] = render_script(templates, script)
        for output, source in script.language.files.items():
            target = f"scripts/{output}"
            text = fill(strip_template_header(read_text(extra_file(templates, script.language, source))), values)
            if target in files and files[target] != text:
                raise UsageError(f"two languages write different content to {target}")
            files[target] = text
    return files


def list_languages(profiles: dict[str, Language]) -> None:
    """Print one line per known language."""
    for language in sorted(profiles.values(), key=lambda item: item.name):
        aliases = ", ".join(language.aliases) or "-"
        extension = f".{language.extension}" if language.extension else "(none)"
        print(f"{language.name:<12} aliases: {aliases:<20} {extension:<6} {language.run}  [{language.requires or '-'}]")
    print("Any other language: --lang NAME:EXT:COMMENT:RUN, or --profiles FILE.")


EPILOG = """examples:
  --lang python                        one starter script, scripts/check.py
  --lang bash,typescript               two starters in one skill (same as --lang bash --lang typescript)
  --lang bash --lang 'perl:pl:#:perl'  a built-in language plus one without a profile
  --lang 'lua:lua:--:lua {script}'     {script} marks where the script path goes in the run command
  --lang none                          no script (the same as leaving --lang out)

A custom language is NAME:EXT:COMMENT:RUN: EXT is the extension without a dot (may be empty), COMMENT the
line-comment prefix (no colon), RUN the command before the script's arguments. Its starter holds the header
(Usage, exit codes) and a TODO body; give a runnable body with a --profiles file instead.

built-in languages: {languages}

exit codes: 0 created or listed; 1 refused or a template missing; 64 usage error."""


def main(argv: list[str]) -> int:
    """Entry point; returns the process exit code."""
    assets = os.path.normpath(os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "assets"))
    templates = os.path.join(assets, "templates")
    try:
        profiles = load_profiles(os.path.join(assets, PROFILES_FILE), "")
        profiles_error = ""
    except (OSError, UsageError) as exc:
        profiles, profiles_error = {}, str(exc)
    names = ", ".join(f"{p.name} ({', '.join(p.aliases)})" if p.aliases else p.name
                      for p in sorted(profiles.values(), key=lambda item: item.name)) or "(profiles file missing)"
    parser = UsageParser(prog="new_skill.py", description="Scaffold a Claude Code skill from the bundled templates.",
                         epilog=EPILOG.replace("{languages}", names), formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--root", help="folder that holds skills")
    parser.add_argument("--name", help="skill name ([a-z0-9-], 1-64 chars)")
    parser.add_argument("--lang", action="append", default=[], metavar="LANG",
                        help="starter script language(s): profile names or aliases (repeatable, comma list), "
                             "NAME:EXT:COMMENT:RUN for any other language, or none (the default: no script)")
    parser.add_argument("--profiles", action="append", default=[], metavar="FILE",
                        help="extra language profiles (JSON, schema of assets/script-languages.json)")
    parser.add_argument("--list-langs", action="store_true", help="print the known languages and exit")
    parser.add_argument("--force", action="store_true", help="write into an existing non-empty folder")
    args = parser.parse_args(argv)
    if profiles_error:
        print(f"error: cannot use the bundled language profiles: {profiles_error}", file=sys.stderr)
        return 1
    try:
        for path in args.profiles:
            try:
                profiles.update(load_profiles(path, os.path.dirname(os.path.abspath(path))))
            except OSError as exc:
                raise UsageError(f"cannot read --profiles file: {exc}") from exc
        if args.list_langs:
            list_languages(profiles)
            return 0
        if not args.root or not args.name:
            raise UsageError("--root and --name are required (or pass --list-langs)")
        if len(args.name) > 64 or not NAME_RE.match(args.name):
            raise UsageError(f"invalid skill name {args.name!r}: use 1-64 chars of [a-z0-9-] with no leading, trailing "
                             "or double hyphen")
        if RESERVED_NAME_RE.match(args.name):
            raise UsageError(f"skill name {args.name!r} is reserved ('synced' and 'anthropic-skills*'); choose another name")
        languages = resolve_languages(args.lang, profiles)
        if not os.path.isdir(templates):
            print(f"error: templates folder not found: {templates}", file=sys.stderr)
            return 1
        target = os.path.join(args.root, args.name)
        if os.path.isdir(target) and os.listdir(target) and not args.force:
            print(f"error: {target} exists and is not empty; use --force to overwrite the scaffold files", file=sys.stderr)
            return 1
        try:
            files = build_files(templates, args.name, languages)
        except OSError as exc:
            print(f"error: cannot read a template: {exc}", file=sys.stderr)
            return 1
    except UsageError as exc:
        print(f"error: {exc}", file=sys.stderr)
        return 64
    for relative, text in files.items():
        path = os.path.join(target, *relative.split("/"))
        os.makedirs(os.path.dirname(path), exist_ok=True)
        with open(path, "w", encoding="utf-8", newline="\n") as handle:
            handle.write(text if text.endswith("\n") else text + "\n")
        print(f"created {os.path.join(args.name, *relative.split('/'))}")
    print(f"Created skill '{args.name}' at {target}")
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
