# Plan-set format

The folder a plan set lives in, what each file is for and who may write it, the marker blocks the tool owns, the id
families and the entry formats.

Applies to: Claude Code 2.1+ plan sets (plan.py 1.0.0)

## Contents

- [How to read this file](#how-to-read-this-file)
- [The folder](#the-folder)
- [Who writes what](#who-writes-what)
- [Marker blocks](#marker-blocks)
- [Id families](#id-families)
- [Entry formats](#entry-formats)
- [Small-change plan](#small-change-plan)
- [Format performance notes](#format-performance-notes)
- [Sources](#sources)

## How to read this file

`<plan-root>` is `plans/<slug>/` under the project's `.claude` folder; `--root` overrides it. The format is a contract
shared with the plan-execute skill, when that skill is installed: a field renamed here breaks its reader. Group and task
fields are in [group-and-task-format.md](group-and-task-format.md); the checks that enforce all of it are in
[validation-and-scripts.md](validation-and-scripts.md). Open this file to look something up; the plan's own
`groups/_conventions.md` already carries the task format and the rules agents follow.

## The folder

| Path | Required | Role |
|---|---|---|
| `README.md` | yes | Purpose, Resume steps, the paste-able Start prompt, order and lanes, verification, risks, deferred work, a task-format pointer, and the generated tables |
| `01-execution-rules.md` | yes | Rule blocks assembled from [the catalog](execution-rules-catalog.md) plus the `plan-config`, `shared-files` and `forbidden-tokens` marker blocks |
| `02-target-structure.md` | yes | The design source of truth, a `## Requirements` section of `R<n>` EARS lines, the contracts-first note and the `future-roots` block |
| `decisions.md` | yes | Owner decisions, planner choices, assumptions, risks, hazards, open questions, the owner's own words, glossary |
| `log.md` | yes | One `## YYYY-MM-DD — summary` entry per working session, newest at the bottom |
| `groups/_conventions.md` | yes | Task format, Definition of Ready and Done, family rules |
| `groups/G<key>-<slug>.md` | at least one | One group per file; the key in the file name equals the key in the H1 |
| `research/<topic>.md` | no | Sub-agent findings, with the banner that 02-target-structure.md and decisions.md win; `new` creates the empty folder |
| `reports/<key-or-name>.md` | no | Every sub-agent's full report: a lane agent's `reports/<Gnnn.i>.md`, `reports/review-<YYYY-MM-DD>.md`, `reports/premortem-<YYYY-MM-DD>.md`; the coordinator reads only the capped summary and moves each file in from the sub-agent's scratch folder or lane worktree; `new` creates the empty folder |
| `briefs/lane-brief.md` | yes | The lane brief, copied by `new` |
| `scripts/plan.py` | yes | The tool, copied by `new`, carrying `PLAN_TOOL_VERSION` |
| `PENDING.md` | no | Questions parked while the owner is away (written by the plan-execute skill, when it is installed) |

A file directly in `groups/` that is not `_conventions.md` and does not match `G<digits>-<slug>.md` is an F error.

## Who writes what

| File | Written by | Rule |
|---|---|---|
| README prose | Coordinator | Keep it short; the dashboard is the status source |
| README generated blocks | `validate --write`, `tick`, `group` | Never hand-edit; a stale block is an R error |
| `01-execution-rules.md`, `02-target-structure.md` | Coordinator | Writers and reviewers propose; the coordinator decides |
| `decisions.md` | Coordinator only | Sub-agents report candidate decisions in their research notes |
| `log.md` | Coordinator | Append only; never edit an old entry |
| Group files | Writer sub-agents or the coordinator | Disjoint files per writer; `Result:` lines only via `tick` |
| `research/*.md`, `reports/*.md` | The sub-agent that produced them, moved in by the coordinator | Full text on disk, capped summary in chat; the plan root is a protected path, so the sub-agent writes to a scratch folder and the coordinator moves the file; the coordinator turns any candidate decision, risk or rollback text into plan entries |
| `scripts/plan.py`, `briefs/lane-brief.md` | `new` | Refresh by copying the skill's newer tool, never by editing |

## Marker blocks

A marker is an HTML comment on its own line: `<!-- name:begin -->` ... `<!-- name:end -->`. Text outside a block is
prose; text inside a generated block is owned by the tool.

| Block | File | Content | Owner |
|---|---|---|---|
| `groups-table` | README | A counts line, then `Wave, Group, Short name, Worktree, Needs, Tasks, Status` rows sorted by Wave then key | Tool |
| `dashboard` | README | `Group, Status, Done, Open, Blocked, Next` per group | Tool |
| `user-gates` | README | One row per group whose `User gate` is not `—`, or a `_none_` row | Tool |
| `coverage` | README | One row per `R<n>`: the tasks that trace it, or `—` | Tool |
| `plan-config` | 01-execution-rules.md | `key: value` lines; see [the config keys](execution-rules-catalog.md#plan-config-keys) | Planner |
| `shared-files` | 01-execution-rules.md | One backticked path or glob per line, exempt from the overlap check | Planner |
| `forbidden-tokens` | 01-execution-rules.md | One backticked regex per line; a match elsewhere in the plan is a K error | Planner |
| `future-roots` | 02-target-structure.md | One backticked glob per line; a `Paths` entry matching one need not exist yet | Planner |

The counts line has the form `N groups, M task keys (x done, y in progress, z blocked, w dropped).` Counts are never
typed by hand.

## Id families

| Family | Meaning | Lives in | Notes |
|---|---|---|---|
| `Gnnn` | Group key (3 digits by default) | `groups/` | Never renumbered or reused |
| `Gnnn.i` | Task key | A group file | Next free number for a new task |
| `R<n>` | Requirement | 02-target-structure.md | EARS form |
| `D<n>` | Owner decision | decisions.md | Dated |
| `P<n>` | Planner choice | decisions.md | Approved with the plan |
| `AS<n>` | Assumption | decisions.md | Default taken in place of an owner answer, validate-by task, break trigger |
| `RK<n>` | Risk | decisions.md | With a mitigation |
| `HZ<n>` | Hazard, a standing condition | decisions.md | |
| `Q<n>` | Open question | decisions.md | `[open]` or `[answered → D<n>]` (also `P<n>`, `AS<n>`) |

Ids are sparse and never reused. A changed decision adds a new entry and marks the old one `(superseded by <id>)`. A
task's `Traces` takes `R`, `D`, `P` and `AS` ids only: cite `HZ` and `RK` ids in Details or in the group's Risk.

## Entry formats

```text
## Owner decisions
- **D1** (2026-12-03) — text.
- **D2** (2026-12-03) — text. (superseded by D5)
## Assumptions
- **AS1** — statement. Default: x. Validate by: G002.3. Break trigger: y.
## Open questions
- **Q1** [open] — question. Recommended: x. Research: research/topic.md
- **Q2** [answered → D3] — question.
```

Other sections are Planner choices (`- **P1** — text (approved with the plan).`), Risks, Hazards, the owner's own words
(verbatim, dated Markdown blockquotes) and a Glossary. A requirement line is
`- **R1** — WHEN <trigger> THE <system> SHALL <response>.`; see
[requirements-and-decisions.md](requirements-and-decisions.md). A research note starts with a banner saying that
02-target-structure.md and decisions.md win over it.

## Small-change plan

`new --small` writes one file, `<root>.md`: a single group in the standard task format, with no folder, no README and no
generated tables. Check it with `validate --file`, which runs only the group-file checks (H, T, D, V, Z, Q, K; K there
includes the unfilled `{{FILL_…}}` placeholders). When a
small change grows past one agent or one group, run `new` for a full set and move the tasks across by key.

## Format performance notes

- **One file per group keeps context small.** A writer or a lane agent loads its group, `_conventions.md` and the
  README dashboard, never the whole set.
- **Generated blocks replace reading.** The dashboard answers "what is next" without opening a group.
- **Append-only logs stay cheap.** Read the last entries of `log.md`, not the file.

## Sources

- https://code.claude.com/docs/en/common-workflows
- https://www.anthropic.com/engineering/effective-harnesses-for-long-running-agents
- https://www.anthropic.com/engineering/effective-context-engineering-for-ai-agents

Verified against Claude Code 2.1.335 on 2026-12-03.
