# Reference files

The layout every file under `references/` follows, the Sources and Verified footer, and the table schemas of the three
mandatory files.

Applies to: Claude Code 2.1+ skills (Agent Skills specification)

## Contents

- [Layout](#layout)
- [Contents section](#contents-section)
- [Sources](#sources-section)
- [The Verified line](#the-verified-line)
- [Mandatory files and their table schemas](#mandatory-files-and-their-table-schemas)
- [Performance notes](#performance-notes)
- [Writing the body](#writing-the-body)
- [Flat or subfolders](#flat-or-subfolders)
- [Sources](#sources)

## Layout

A reference file has no frontmatter and always follows this order:

1. `# Title`
2. one summary sentence
3. `Applies to: <scope and versions>`
4. `## Contents`: anchor bullets, ending with the performance-notes section where present and with `Sources`
5. the body
6. an optional `## <Area>-performance notes` section
7. `## Sources`: official URLs only, as a bullet list
8. a blank line, then the last line: `Verified against <tool> <version> [(scope)] on YYYY-MM-DD.`

Lint requires `## Sources` and a last non-empty line matching `Verified against .+ on YYYY-MM-DD.` in every `.md` file under
`references/`, subfolders included; it warns about a missing `Applies to:` line or `## Contents` section and about a Sources
list without a URL. Every file under `references/` must also be linked from SKILL.md (`routing-missing`, see
[skill-md-body.md](skill-md-body.md#routing-table)). The full list of codes is in [linting.md](linting.md).

## Contents section

Anchor bullets to every `##` section, in file order. A reader (and Claude) uses it to jump to a section instead of loading the
rest; for a file over about 100 lines it is mandatory in practice.

## Sources section

- Official URLs only: vendor documentation, the specification, the vendor's own changelog or repository. No blogs, forums or
  mirrors.
- One bullet per URL; the same URL may appear in several files.
- A claim that needs a source gets one: numbers, limits, versions, dates, error messages.
- Cite what was actually read. If a page could not be fetched, say so in the work log, do not list it.

## The Verified line

`Verified against <tool> <version> on YYYY-MM-DD.`, optionally `(scope)` before `on`.

- The date is the day the sources were checked, not the day the file was created or the day a template was filled.
- The tool and version are the ones the content is true for (`Claude Code 2.1.335`).
- It is the last line of the file; nothing follows it.
- When re-verifying, change the date (and version) only after re-reading the sources; see portability-and-maintenance.md.
- Lint treats a missing or malformed line as an error, because an unverified reference is worse than none. The date must be
  a real calendar date: `2026-13-45` is the error `ref-verified-invalid-date`. The scaffolder writes the literal `YYYY-MM-DD`
  as the date, which lint reports as a `placeholder` warning until the author sets the day the sources were read.

## Mandatory files and their table schemas

Each of the three opens, after Contents, with a `## How to use this list` (or "How to read") section, then the tables.

| File | Columns | Content rule |
|---|---|---|
| `pitfalls.md` | Mistake \| Fix \| Link | One concrete mistake per row with its symptom; the fix is the exact action; the link points to the reference section that explains it. Group rows under category headings. Mark entries you reproduced as "verified" |
| `deprecations.md` | Item \| Status \| Since \| Replacement | Only items an official source confirms; write "not stated" in Since when the source gives no version; Replacement names what to use now |
| `decision-guides.md` | Options \| Choose when \| Avoid when \| Link | The first row of each table is the default; "Choose when" and "Avoid when" are testable conditions, not adjectives |

Row-writing rules:

- Concrete beats general: "`./x.sh` fails on a CRLF checkout" is a pitfall; "scripts can be fragile" is not.
- A cell holds one idea; split a row that needs "and".
- Link to a section anchor, not just a file.
- Do not number the headings in decision-guides.md; title each table by the choice it settles.

## Performance notes

Where the domain has speed, size or cost tips, add `## <Area>-performance notes` after the body and list it in Contents.
Tips that matter on every task stay in the SKILL.md always-on rules; the section holds the rest. Skip the section when the
skill has none.

## Writing the body

- Open a file only for something Claude needs on some tasks, not all; otherwise it belongs in `SKILL.md`.
- Tables for lookups; short bullets for rules; one runnable example per concept; no tutorial prose for things Claude knows.
- Describe script flags and behavior in prose; never put a runnable `${CLAUDE_SKILL_DIR}` command here, because the variable
  is not substituted in a file read later. Runnable commands live in `SKILL.md`.
- Tell Claude when to open each file in the routing table of `SKILL.md`; the file itself starts from the summary sentence.
- Keep a file focused on one topic; smaller files cost less context.
- Wrap prose at about 120 columns; tables may run longer.

## Flat or subfolders

Keep `references/` flat up to about a dozen files. Past that, group by area (`references/syntax/`, `references/components/`)
and split the routing table into one `## Routing: <area>` table per folder. The three mandatory files stay at the top level
of `references/`; every file, nested or not, keeps the same layout and footer.

## Sources

- https://agentskills.io/specification
- https://agentskills.io/skill-creation/best-practices
- https://code.claude.com/docs/en/skills

Verified against Claude Code 2.1.335 on 2026-12-03.
