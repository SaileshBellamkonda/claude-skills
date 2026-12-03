---
name: skill-authoring
description: Scaffold, write, lint and evaluate Claude Code skills in the house layout - SKILL.md with routing tables and worked examples, reference files with pitfalls, deprecations and decision guides that end in Sources and a verified line, templates, isolated helper scripts in any language (one or several per skill), and skill-creator style trigger and output evals. Bundles a scaffolder and a linter that check the standard. Use when creating a new skill, adding reference files or evals to an existing skill, reviewing a skill against the standard and fixing the findings, fixing Sources footers and verified dates, writing or tuning a skill description, or porting and centralizing skills so they carry no repo coupling.
compatibility: Claude Code 2.1+; Python 3.10+ for the bundled scaffolder and linter (scripts in the skills it creates can be in any language)
metadata:
  content-current-to: "Claude Code 2.1.335 (2026-12)"
  min-python: "3.10"
allowed-tools: Bash(python3 -I ${CLAUDE_SKILL_DIR}/scripts/new_skill.py *) Bash(python3 -I ${CLAUDE_SKILL_DIR}/scripts/lint_skill.py *)
---

# Skill authoring

House standard for Claude Code skills: a small SKILL.md that routes to reference files, templates, isolated scripts and
evals, so a skill loads progressively, triggers reliably and can move between repositories unchanged. Load reference files
on demand; never load a whole folder.

## Requirements

- Claude Code 2.1+ and Python 3.10+ for this skill's own two tools, which use only the standard library. That is how the
  bundled tools are built, not a rule for the skills you create: their scripts use whatever runtime the user picks, and
  each runtime is needed only by the skills that ship a script in it.
- Sub-agents and web fetch are optional: they keep research for reference files out of the main context.
- The skill-creator skill or plugin is optional: when it is installed, use it to run eval loops and description
  optimization (see [evals.md](references/evals.md)).

## Workflow

1. **Scope the skill and check for siblings.** One coherent unit of work. List the skills already installed (project
   `.claude/skills/`, `~/.claude/skills/`, installed plugins), decide one skill or several, and note which sibling owns each nearby request;
   those become the near-miss evals. See [decision-guides.md](references/decision-guides.md).
2. **Project conventions win.** If the host project documents how skills are laid out, named, committed or linted, follow
   that over this skill's defaults, and match a sibling skill before adding a new pattern.
3. **Pick the script languages, then scaffold.** No language is preferred: ask the user which runtime(s) the skill's
   scripts should use (usually the one the skill's users already have), or none.
   `python3 -I ${CLAUDE_SKILL_DIR}/scripts/new_skill.py --root <skills-dir> --name <name> --lang <lang>[,<lang>...]`
   creates SKILL.md, four reference files, 10 evals plus the mirrored trigger file, and one starter script, one
   `allowed-tools` rule and one Scripts row per language. `--lang` repeats or takes a comma list; `--list-langs` shows
   the built-in profiles; any other language is `NAME:EXT:COMMENT:RUN` or a `--profiles` file; no `--lang` or
   `--lang none` writes no script. It refuses an existing non-empty folder unless you pass `--force`, and the reserved
   names `synced` and `anthropic-skills*`. The findings left are `placeholder` markers and `sources-empty` warnings
   (the Sources stubs) to replace, including each Verified date, which starts as `YYYY-MM-DD`.
4. **Write the description and routing.** One line, at most 1,024 characters, key use case first, "Use when ...", no `<`
   or `>`. One routing row per reference with a "Load when" trigger. See
   [frontmatter-and-description.md](references/frontmatter-and-description.md) and
   [skill-md-body.md](references/skill-md-body.md).
5. **Write references, each with Sources and a Verified line.** Research official documentation through sub-agents when
   available (one per topic, on `sonnet`, ask for exact numbers and URLs, read only summaries). Write only what
   Claude would get wrong without it; keep gotchas in the always-on rules. Layout in
   [reference-files.md](references/reference-files.md); the Verified date is the day you read the sources.
6. **Add templates and scripts** only where Claude would otherwise reinvent them:
   [templates-and-assets.md](references/templates-and-assets.md), [scripts.md](references/scripts.md).
7. **Write evals.** About 10: 6 should-trigger, 4 near misses taken from the territory of sibling skills, realistic
   prompts. The trigger file mirrors the evals. When the skill-creator skill is installed, use it to run the eval loops and
   description optimization; otherwise run each prompt in a fresh session and compare against a baseline. See
   [evals.md](references/evals.md).
8. **Lint, then the portability grep.** `python3 -I ${CLAUDE_SKILL_DIR}/scripts/lint_skill.py <skill-dir> --forbid '<regex>'`
   with one `--forbid` per repo-specific token (repo and product names, local path prefixes); absolute home paths are
   always reported (`absolute-path`). Fix errors first, then read every warning; repeat until 0 errors.
9. **Commit one skill per commit,** in the project's commit style, with no secrets and no unrelated files.
10. **Load only what the task needs** from the routing table below.

## Always-on rules (defaults; the project overrides them)

- Folder name equals the frontmatter `name` (1-64 chars of `[a-z0-9-]`). Keep SKILL.md at about 160-220 lines; the hard cap
  is 500, and after compaction only the first 5,000 tokens of a skill survive.
- The description is a plain one-line YAML scalar: no `<` or `>` (Claude Code shows them escaped), no `: ` or ` #` inside
  it, no em dash. A broken frontmatter loads the skill with no metadata at all.
- `${CLAUDE_SKILL_DIR}` is substituted only in SKILL.md and in `allowed-tools` Bash rules. Write each runnable command in
  SKILL.md exactly as its rule says; references describe flags and never hold a runnable command.
- Claude Code accepts more frontmatter keys than claude.ai and the API: only `name`, `description`, `license`,
  `compatibility`, `metadata` and `allowed-tools` upload. Omit `paths` when the first trigger touches no existing file.
- Every reference file ends with `## Sources` (official URLs only), a blank line and
  `Verified against <tool> <version> on YYYY-MM-DD.` The pitfalls, deprecations and decision-guides files are mandatory.
- Deprecation rows are verified against an official source; write "not stated" instead of guessing a version.
- Defaults, not menus. Teach a method, not one answer. Do not explain what Claude already knows.
- Scripts are small and deterministic, in any language and one skill may mix several: a header with `Usage:` and the exit
  codes (0 ok, 1 findings, 64 usage), run through their interpreter with `${CLAUDE_SKILL_DIR}`, never `./x` (CRLF
  checkouts break shebangs), isolated from the host project's settings, no network or secrets unless that is the job.
- Portable by construction: no repo names, paths, people or ids; `Contoso` and `MyProduct` in examples; sibling skills are
  mentioned only as "when that skill is installed; otherwise ...". Never put a secret in a skill.
- A rule that must hold every time is a hook, not skill text; always-on rules for a repository belong in its project
  instructions.

## Routing (`references/`)

| Load when the task involves | File |
|---|---|
| Folder layout, what goes in SKILL.md versus references, templates, scripts or evals; progressive disclosure, listing and compaction budgets | [skill-anatomy.md](references/skill-anatomy.md) |
| Any frontmatter field and its limits, name rules, writing or tuning a description, trigger design, `allowed-tools`, `${CLAUDE_SKILL_DIR}` scope, fields that fail on upload | [frontmatter-and-description.md](references/frontmatter-and-description.md) |
| SKILL.md section order, the routing table, worked-example format, always-on rules, length budget, writing style | [skill-md-body.md](references/skill-md-body.md) |
| A reference file's layout, Contents, Sources, the Verified line, table schemas of the mandatory files, performance notes | [reference-files.md](references/reference-files.md) |
| `.template` naming, the header comment, placeholders, JSON templates, what the scaffolder fills | [templates-and-assets.md](references/templates-and-assets.md) |
| Writing or testing a script in any language: choosing languages, mixing several, isolation from the host per runtime (Python, bash, Node.js, PowerShell, C#, Go and others), the scaffolder's `--lang` syntax and profiles, exact-match `allowed-tools`, CRLF, exit codes | [scripts.md](references/scripts.md) |
| `evals.json` and `trigger-evals.json` schemas, near misses, the 6/4 split, description tuning, skill-creator, validators | [evals.md](references/evals.md) |
| Removing repo coupling, re-verifying references, bumping version metadata, packaging as a zip or plugin, moving skills to a central repo | [portability-and-maintenance.md](references/portability-and-maintenance.md) |
| Reviewing a skill or fixing a lint finding; common mistakes and their fixes | [pitfalls.md](references/pitfalls.md) |
| What a lint code means, its level and strict behaviour, the linter's flags and exit codes | [linting.md](references/linting.md) |
| Anything renamed, merged, rejected or fixed in Claude Code skills; what to use instead | [deprecations.md](references/deprecations.md) |
| Choosing: one skill or several, flat or nested references, which script language or several, `paths`, `context: fork`, distribution | [decision-guides.md](references/decision-guides.md) |

## Templates (`assets/templates/`)

Each ends in `.template` and starts with a header comment ending "Copy, drop .template, rename." JSON cannot hold a comment,
so the two JSON templates and `global.json.template` carry no header: copy, drop `.template`, rename; the scaffolder fills
`{{SKILL_NAME}}` and writes the trigger file from the evals. The scaffolder fills every other placeholder and strips the
header comments. The language profiles that fill `script.template` (extension, comment prefix, run command, runtime,
header lines, starter body, extra files) live in [script-languages.json](assets/script-languages.json).

| Template | Purpose |
|---|---|
| [SKILL.md.template](assets/templates/SKILL.md.template) | SKILL.md in the house section order; delete its header comment so frontmatter is line 1 |
| [reference.md.template](assets/templates/reference.md.template) | Reference file with Contents, Sources and the Verified line |
| [pitfalls.md.template](assets/templates/pitfalls.md.template) | Mistake, Fix, Link tables |
| [deprecations.md.template](assets/templates/deprecations.md.template) | Item, Status, Since, Replacement table |
| [decision-guides.md.template](assets/templates/decision-guides.md.template) | Options, Choose when, Avoid when, Link tables |
| [evals.json.template](assets/templates/evals.json.template) | 10 evals (6 should-trigger, 4 near misses), valid JSON with placeholder strings. Copy, drop .template, rename. |
| [trigger-evals.json.template](assets/templates/trigger-evals.json.template) | The mirrored trigger file, valid JSON with placeholder strings. Copy, drop .template, rename. |
| [scripts/script.template](assets/templates/scripts/script.template) | Starter script for any language: header with Usage, Requires and exit codes in the profile's comment syntax, then the profile's body |
| [scripts/isolation/csharp/global.json.template](assets/templates/scripts/isolation/csharp/global.json.template) | C# profile extra: SDK pin for C# scripts (JSON, no header). Copy, drop .template, rename. |
| [scripts/isolation/csharp/.editorconfig.template](assets/templates/scripts/isolation/csharp/.editorconfig.template) | C# profile extra: stops the editorconfig cascade at the scripts folder |
| [scripts/isolation/csharp/Directory.Build.props.template](assets/templates/scripts/isolation/csharp/Directory.Build.props.template) | C# profile extra: empty props so the host's never apply |
| [scripts/isolation/csharp/Directory.Build.targets.template](assets/templates/scripts/isolation/csharp/Directory.Build.targets.template) | C# profile extra: empty targets so the host's never apply |
| [scripts/isolation/csharp/Directory.Packages.props.template](assets/templates/scripts/isolation/csharp/Directory.Packages.props.template) | C# profile extra: empty central package versions so the host's never apply |

## Worked examples

**1. "Create a skill that checks Contoso invoice PDFs"**
Expected: scope it (check installed siblings for overlap), ask which runtimes the team has (here bash for the wrapper and
TypeScript on Node.js for the parser), scaffold with both, then replace every `placeholder` finding with real content:
description, rules, routing rows, three examples, references with official Sources, 10 evals, the real scripts. Lint until
0 errors, then commit that skill alone.

```text
python3 -I ${CLAUDE_SKILL_DIR}/scripts/new_skill.py --root .claude/skills --name invoice-check --lang bash,typescript
```

**2. "Add a reference file about quoted fields to the csv-tools skill"**
Expected: write the file in the house layout, list it in Contents order, add a routing row with a "Load when" trigger, and end
it with official Sources and a Verified line dated the day the sources were read.

```markdown
## Sources

- https://docs.contoso.example/csv/reference

Verified against Contoso CSV 4.2 on 2026-12-03.
```

**3. "Review the invoice-check skill against our standards and fix the findings"**
Expected: lint with the old repo's tokens as `--forbid` patterns, fix every error before any warning, rewrite hits as
`Contoso` and `MyProduct` placeholders, re-run until 0 errors, and report any warning left on purpose.

```text
python3 -I ${CLAUDE_SKILL_DIR}/scripts/lint_skill.py .claude/skills/invoice-check --forbid 'Contoso\.Internal'
```

## Scripts

| Script | Purpose | Exit codes |
|---|---|---|
| `new_skill.py --root <skills-dir> --name <name> [--lang LANG]... [--profiles FILE]... [--force]`, or `--list-langs` | Create the folder from the templates, fill every computable placeholder, write the mirrored trigger evals and one starter script per language (`LANG`: profile names or a comma list, `NAME:EXT:COMMENT:RUN`, or `none`) | 0 created, 1 refused or template missing, 64 usage |
| `lint_skill.py <skill-dir>... [--forbid REGEX]... [--strict] [--json]` | Check frontmatter, limits, links, reference footers, evals and forbidden patterns; prints `LEVEL code path:line: message` and a summary | 0 no errors, 1 errors, 64 usage |

Both tools are Python because that is how this skill's own tooling is built; the skills they create and check can use
any script language. Run them as written in the allowed-tools rules:

```text
python3 -I ${CLAUDE_SKILL_DIR}/scripts/new_skill.py --root <skills-dir> --name <name> --lang <lang> --lang '<name>:<ext>:<comment>:<run>'
python3 -I ${CLAUDE_SKILL_DIR}/scripts/new_skill.py --list-langs
python3 -I ${CLAUDE_SKILL_DIR}/scripts/lint_skill.py <skill-dir> --forbid '<regex>' --strict
```

The linter errors on a missing or unparseable frontmatter, a bad or mismatched name, a description over 1,024 characters or
with angle brackets, a body over 500 lines, broken links, a reference without Sources or with a missing or invalid Verified
date, missing or unmirrored evals, a missing mandatory reference and every `--forbid` hit. It warns on a body over 250
lines, a dash in the description, a file under `references/` or `assets/templates/` that `SKILL.md` never links or lists, an
example count other than three, an eval split away from 6 and 4, a runnable `${CLAUDE_SKILL_DIR}` command in a reference,
unknown keys, scripts in any language without a matching `allowed-tools` rule or without `Usage:` and exit codes in the
header, absolute home paths, and leftover placeholders. `--strict` turns warnings into errors; every code is in
[linting.md](references/linting.md).
