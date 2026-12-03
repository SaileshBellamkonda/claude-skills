# SKILL.md body

The section order of a house SKILL.md, the routing table, the worked-example format, always-on rules and the length
budget.

Applies to: Claude Code 2.1+ skills (Agent Skills specification)

## Contents

- [Section order](#section-order)
- [Intro and requirements](#intro-and-requirements)
- [Workflow](#workflow)
- [Always-on rules](#always-on-rules)
- [Routing table](#routing-table)
- [Templates and scripts sections](#templates-and-scripts-sections)
- [Worked examples](#worked-examples)
- [Length budget](#length-budget)
- [Writing style](#writing-style)
- [Sources](#sources)

## Section order

1. `# Title` and one intro paragraph ending "Load reference files on demand; never load a whole folder."
2. `## Requirements`
3. `## Workflow`
4. `## Always-on rules (defaults; the project overrides them)`
5. ``## Routing (`references/`)``
6. ``## Templates (`assets/templates/`)``
7. `## Worked examples`
8. `## Script` or `## Scripts`

Lint checks the length, the links, the example count, the routing coverage and the Templates table; the order is a review
item. Drop a section that has no content (no templates, no scripts) rather than leaving it empty.

## Intro and requirements

- The intro says what the skill guides in one or two sentences and ends with the load-on-demand line.
- Requirements list what must be installed or permitted: tool versions, scripts' runtimes, whether the skill builds or
  runs anything. State boundaries too ("this skill never builds the user's projects").

## Workflow

- Numbered steps, each with a bold lead phrase and the command or file to use.
- Always include a step "**Project conventions win.**" (the project's existing layout, naming and style override the
  skill's defaults; match a sibling before adding a new pattern) and end with "**Load only what the task needs**".
- Order steps so each ends in a check that proves it worked; for multi-step work with dependencies, an explicit checklist
  helps Claude track progress.
- Use validate, fix, repeat loops: do the work, run the validator, fix, repeat until it passes.
- For batch or destructive operations: write an intermediate plan, validate it against a source of truth, then execute.
- Mention another skill only conditionally: "use the msbuild skill's runner when that skill is installed; otherwise ...".
- Sub-agents run on `sonnet`, or `haiku` for mechanical sweeps, never `opus` or `fable`; name the alias, never a full
  model id. The main agent reads only summaries; for a stronger judgement it consults the advisor (when the session has
  one) or the owner instead of spawning a stronger sub-agent.

## Always-on rules

The heading is `## Always-on rules (defaults; the project overrides them)`. Bullets are rules that matter on every task,
stated so that a wrong guess is impossible, plus gotchas: concrete, environment-specific corrections to mistakes Claude
makes without being told. Not general advice ("handle errors appropriately").

- Keep gotchas here, not only in a reference: Claude may not recognize the trigger for opening the reference.
- When Claude makes a mistake you have to correct, add the correction here.
- End the list with a rule that points to the deprecations file when the domain has deprecated forms.
- A rule that must hold every time belongs in a hook, not only in a bullet.

## Routing table

``## Routing (`references/`)`` holds a table `| Load when the task involves | File |` with relative links
`[x.md](references/x.md)`. The "Load when" text is the load guidance: write it from the task's side, with the words a task
would use.

- One row per reference file; every file is reachable from the table. Lint warns about a file under `references/`, at any
  depth, that no SKILL.md link points to (`routing-missing`); a link to a folder covers the files below it.
- When references have category subfolders, split into several `## Routing: <area>` tables, each heading naming its
  folder.
- List the mandatory pitfalls, deprecations and decision-guides rows with a trigger of their own ("Reviewing work or fixing a
  mistake", "Anything deprecated or removed", "Choosing between options").
- Lint resolves every relative link in `SKILL.md`; a broken link is an error.

## Templates and scripts sections

- Templates: table `| Template | Purpose |` with relative links, one row per file under `assets/templates/` at any depth
  (lint: `template-unlisted` for a file the section mentions neither by link nor by name); a JSON template cannot hold a
  header comment, so state its copy instructions in the table (see templates-and-assets.md).
- Scripts: table `| Script | Purpose | ... |` or a short paragraph. Every runnable command is written in the body exactly as
  its `allowed-tools` rule, with `${CLAUDE_SKILL_DIR}` and the interpreter (see scripts.md).

## Worked examples

Exactly three. Each is:

```text
**1. "request text" (optional context)**
Expected: what Claude does, wrapped at about 120 columns.
```

optionally followed by a short code block. Pick three that show the three most different paths through the workflow, with a
request in the user's words, not the skill's. Show the commands or the output shape that is easy to get wrong.

## Length budget

| Measure | Target | Limit |
|---|---|---|
| Lines | 160-220 | 500 (error); lint warns above 250 |
| Tokens | well under 5,000 | after compaction only the first 5,000 tokens of a re-attached skill survive |
| Line width | about 120 columns | tables may run longer |

When the body grows, move detail into a reference and keep a routing row; do not delete gotchas. A 400-line SKILL.md crowds
the context on every activation.

## Writing style

- Add what Claude lacks (project conventions, non-obvious edge cases, the exact tool); omit what it knows. Ask of each
  line: would Claude get this wrong without it?
- Defaults, not menus: pick one tool and mention an alternative in a clause.
- Match specificity to fragility: give freedom where several approaches work, and an exact command where the operation
  is fragile ("run exactly this sequence").
- Favor procedures over declarations: teach a method that generalizes, not the answer to one instance.
- Explain the why for judgment calls; rigid ALWAYS and NEVER lists work worse than reasons.
- A working example beats exhaustive coverage; moderate detail beats an encyclopedia.
- Show the output format as a template when the format matters.

## Sources

- https://agentskills.io/specification
- https://agentskills.io/skill-creation/best-practices
- https://code.claude.com/docs/en/skills
- https://claude.com/docs/skills/how-to.md

Verified against Claude Code 2.1.335 on 2026-12-03.
