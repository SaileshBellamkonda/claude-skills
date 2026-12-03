# Skill anatomy

The folder layout of a skill, how progressive disclosure decides what loads when, and which content belongs in which
file.

Applies to: Claude Code 2.1+ skills (Agent Skills specification)

## Contents

- [Folder layout](#folder-layout)
- [What goes where](#what-goes-where)
- [Progressive disclosure](#progressive-disclosure)
- [Where skills live](#where-skills-live)
- [Lifecycle](#lifecycle)
- [When a skill is the wrong tool](#when-a-skill-is-the-wrong-tool)
- [Sources](#sources)

## Folder layout

```text
<name>/                             # folder name == frontmatter name
├── SKILL.md                        # ~160-220 lines (hard cap 500), wrapped at ~120 columns
├── references/                     # one level deep from SKILL.md; flat, or category subfolders
│   ├── <topic>.md
│   ├── decision-guides.md          # mandatory: Options | Choose when | Avoid when | Link
│   ├── pitfalls.md                 # mandatory: Mistake | Fix | Link
│   └── deprecations.md             # mandatory: Item | Status | Since | Replacement
├── assets/templates/*.template     # starting points Claude copies and fills in
├── scripts/                        # small deterministic helpers, invoked from SKILL.md
└── evals/
    ├── evals.json                  # output evals: prompt, expected output, expectations
    └── trigger-evals.json          # trigger evals: query and should_trigger, mirroring evals.json
```

Only `SKILL.md` is required by the specification; every other folder is optional there. The house standard makes the
three reference files and both eval files mandatory, because a skill without them cannot be reviewed or measured.

## What goes where

| Content | Home | Why |
|---|---|---|
| Name, description, tool grants | `SKILL.md` frontmatter | Read at startup for every skill; the description is the only trigger signal |
| Workflow, always-on rules, routing, three worked examples | `SKILL.md` body | Loaded in full on activation; must stay small |
| A gotcha that matters on every task | `SKILL.md` always-on rules | A separate file may never be opened because Claude does not recognize the trigger |
| Detail needed only for some tasks | `references/<topic>.md` | Loaded on demand through the routing table |
| Mistakes, deprecations, choices | the three mandatory reference files | Same table schema in every skill, so reviewers know where to look |
| Files Claude copies or fills in | `assets/templates/` | Claude copies them rather than reading them for guidance |
| Logic Claude would reinvent on every run | `scripts/` | A tested script is more reliable than instructions |
| Measurements of triggering and output quality | `evals/` | Lets a change be judged against a baseline |
| Rules for every conversation | project instructions, not a skill | A skill loads only when a task matches |
| Live data from another service | a connector, not a skill | A skill cannot reach the service itself |

## Progressive disclosure

Agents load a skill in three levels:

| Level | What loads | Budget |
|---|---|---|
| 1. Metadata | `name` and `description` of every skill, at startup | about 100 tokens per skill |
| 2. Instructions | the full `SKILL.md` body, when the skill activates | under 5,000 tokens and under 500 lines recommended |
| 3. Resources | files in `references/`, `assets/`, `scripts/`, only when a step needs them | as needed |

Consequences for authors:

- Claude Code lists every skill name but drops descriptions when the listing exceeds its budget (1% of the model's context
  window by default, least-used skills first), and caps each entry's description plus `when_to_use` at 1,536 characters.
  Put the key use case first.
- After compaction, Claude Code re-attaches the most recent invocation of each skill and keeps only the first 5,000
  tokens of it; re-attached skills share a 25,000-token budget. Put the instructions that matter most near the top.
- Claude Code does not re-read the skill file on later turns. Word guidance so it applies to the whole task ("run the tests
  after every edit"), and move a rule that must hold every time into a hook.
- Keep references one level deep from `SKILL.md`; avoid chains where one reference points to another that points to a
  third.
- Tell Claude when to open each file. "Read `references/api-errors.md` if the API returns a non-200 status code" works;
  "see references/ for details" does not.

## Where skills live

| Scope | Path |
|---|---|
| Enterprise | `.claude/skills/<name>/SKILL.md` in the managed settings directory |
| Personal | `~/.claude/skills/<name>/SKILL.md` |
| Project | `.claude/skills/<name>/SKILL.md` |
| Nested | `<subdir>/.claude/skills/<name>/SKILL.md` |
| Plugin | `<plugin>/skills/<name>/SKILL.md`, invoked as `/plugin-name:name` |
| claude.ai account | synced into `~/.claude/skills/synced/` |

Name conflicts resolve enterprise over personal over project; a project-root skill and a nested skill both load. Claude
Code watches skill directories and picks up edits; run `/reload-skills` when a new skill does not appear.

## Lifecycle

1. At startup the name and description enter the listing.
2. A request matches the description, or the user types `/name`; Claude Code adds the body to the conversation.
3. Steps point Claude to references, templates and scripts, which load or run only when reached.
4. Compaction keeps the start of the body; invoking the skill again restores all of it.

## When a skill is the wrong tool

- A one-off task: describe it in the conversation.
- Rules that apply to every conversation: put them in project instructions.
- Live data: use a connector; a skill can only teach Claude how to use one.
- A rule that must hold every single time: use a hook; Claude can skip skill guidance.

## Sources

- https://code.claude.com/docs/en/skills
- https://agentskills.io/specification
- https://agentskills.io/skill-creation/best-practices
- https://claude.com/docs/skills/how-to.md

Verified against Claude Code 2.1.335 on 2026-12-03.
