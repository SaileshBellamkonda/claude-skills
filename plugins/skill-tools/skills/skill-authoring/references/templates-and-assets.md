# Templates and assets

How a skill ships starting points: `.template` naming, the header comment, placeholders, and what the scaffolder fills in.

Applies to: Claude Code 2.1+ skills (Agent Skills specification)

## Contents

- [What belongs in assets](#what-belongs-in-assets)
- [Naming](#naming)
- [Header comment](#header-comment)
- [Placeholders](#placeholders)
- [JSON templates](#json-templates)
- [What the scaffolder fills](#what-the-scaffolder-fills)
- [Writing good templates](#writing-good-templates)
- [Sources](#sources)

## What belongs in assets

`assets/` holds static resources Claude copies or fills in rather than reads for guidance: document and configuration
templates, schemas, lookup tables, images. House skills keep their templates under `assets/templates/`, one file per
starting point. Short templates (a few lines) can live inline in `SKILL.md`; longer ones, or ones needed only sometimes,
belong in `assets/` and are linked from the Templates table so they load only when used.

## Naming

- Every template ends in `.template`, so editors, MSBuild, linters and test runners ignore it; copy it, drop the suffix and
  rename it.
- Keep the target name before the suffix: `SKILL.md.template`, `Directory.Build.props.template`,
  `.editorconfig.template`. Dotfiles keep their leading dot.
- Group by purpose in subfolders (`scripts/`, `scripts/isolation/<language>/`); a link in the Templates table spells the
  subfolder.
- Anonymize: use `Contoso` for organizations and `MyProduct` for products; never a real repo, path, person or id.

## Header comment

A template starts with a comment that names the file, states its purpose in one line and ends with the sentence
`Copy, drop .template, rename.`:

```text
<!--
reference.md.template
Starter reference file: summary, Applies to, Contents, body, Sources and the Verified line.
Copy, drop .template, rename.
-->
```

Use the comment syntax of the target format: `<!-- -->` for Markdown and XML, `#` for editorconfig and `#`-comment
languages (bash, Python, PowerShell, Perl), `//` for `//`-comment languages (C#, Go, JavaScript, TypeScript), `--` for
Lua or SQL. A template meant for any language writes `{{COMMENT}}` where the prefix goes, and the scaffolder fills it from
the language profile. Two cases need care:

- `SKILL.md.template`: frontmatter must be line 1 of the real file, so the header says to delete the comment after copying.
- XML files: keep the XML declaration first and the comment after it.

The scaffolder strips the header block automatically (it finds the block that holds the `Copy, drop` sentence: an HTML
comment, or the run of lines that start with the same prefix as that sentence's line).

## Placeholders

- Style: `{{UPPER_SNAKE_CASE}}` for values a tool fills (`{{SKILL_NAME}}`, `{{DATE}}`); `[TODO]` or `TODO:` for text only
  the author can write.
- A leftover `{{...}}` or `TODO` marker in a finished skill is a lint warning (`placeholder`), outside templates, scripts and
  code spans. Mention a placeholder in docs inside backticks so lint ignores it.
- Never leave a placeholder where a lint rule needs a real value: the evals mirror must already be valid in the scaffold. The
  Verified date is the one deliberate exception: the scaffold writes the literal `YYYY-MM-DD`, which lint reports as a
  `placeholder` warning until the author has read the sources and set the real date.

## JSON templates

JSON cannot hold a comment, so a JSON template carries no header. State its copy instructions in the Templates table of
`SKILL.md` instead (`Copy, drop .template, rename.` plus what the scaffolder fills) and keep the file valid JSON with
placeholder strings. The same applies to `global.json.template`.

## What the scaffolder fills

| Placeholder | Filled with |
|---|---|
| `{{SKILL_NAME}}` | the `--name` value |
| `{{SKILL_TITLE}}` | the name with hyphens replaced by spaces, title-cased |
| `{{TITLE}}` | the title of a generated reference file |
| `{{DATE}}` | the literal `YYYY-MM-DD` in every Verified line, never today's date; the author sets the day the sources were read |
| `{{COMPATIBILITY}}` | the compatibility sentence: Claude Code plus the runtime of every chosen `--lang` |
| `{{ALLOWED_TOOLS_LINE}}` | the whole `allowed-tools:` line, one Bash rule per starter script, or nothing when no script is chosen |
| `{{SCRIPTS_SECTION}}` | the whole `## Scripts` section: one row and one command per script, each command written exactly as its allowed-tools rule, plus each language's notes |
| `{{SCRIPT_FILE}}` | in `script.template`: the starter script's file name (`check.<ext>`) |
| `{{COMMENT}}` | in `script.template`: the language's line-comment prefix |
| `{{SHEBANG}}` | in `script.template`: the profile's `#!` line, or nothing |
| `{{PROFILE_HEADER}}` | in `script.template`: the profile's extra header lines, commented |
| `{{REQUIRES}}` | in `script.template`: the runtime the script needs |
| `{{USAGE}}` | in `script.template` and the body: the run command with the script name and `<file>...` |
| `{{BODY}}` | in `script.template`: the profile's starter code, or a commented TODO for a `NAME:EXT:COMMENT:RUN` spec |

The language profiles are data, not templates: `assets/script-languages.json` holds each built-in language's extension,
comment prefix, run command, runtime, header lines, body, extra files and notes, and `--profiles FILE` adds more with the
same schema. Add a language there (or in a profiles file) instead of adding a per-language script template.

`trigger-evals.json` is generated from the filled `evals.json`, so the mirror cannot drift. The author fills the rest
(description topics, rules, routing rows, examples, evals, references, Sources) and re-runs lint until only real content
remains.

## Writing good templates

- A template is a valid starting point: it already satisfies every structural lint check, so the only findings left are
  the author's to write (`placeholder` and `sources-empty` warnings).
- Every file under `assets/templates/` needs a row in the SKILL.md Templates table, by link or by name; lint warns about an
  unlisted one (`template-unlisted`).
- Show the output format Claude should produce, with realistic field names, not abstract slots.
- Comment why a non-obvious line exists, naming the error or reason, but keep comments out of files that cannot hold them.
- Keep one concept per template; a template that needs five conditionals is two templates.

## Sources

- https://agentskills.io/specification
- https://agentskills.io/skill-creation/best-practices
- https://claude.com/docs/skills/how-to.md

Verified against Claude Code 2.1.335 on 2026-12-03.
