# Group and task format

The exact shape of a group file: header fields and their order, task fields and their order, marks, the Deps chain and
closing rule, dormant and split groups, caps, Size, the Verify grammar, Traces, and the Definitions of Ready and Done.
A plan's own `groups/_conventions.md` already carries the task format; open this file for the edge cases.

Applies to: Claude Code 2.1+ plan sets (plan.py 1.0.0)

## Contents

- [A complete group](#a-complete-group)
- [Header fields](#header-fields)
- [Status values](#status-values)
- [Task record](#task-record)
- [Marks](#marks)
- [The Deps chain and closing keys](#the-deps-chain-and-closing-keys)
- [Dormant groups and splits](#dormant-groups-and-splits)
- [Caps and Size](#caps-and-size)
- [Verify grammar](#verify-grammar)
- [Traces](#traces)
- [Definition of Ready and Done](#definition-of-ready-and-done)
- [Format performance notes](#format-performance-notes)
- [Sources](#sources)

## A complete group

```text
# G002 — Export endpoint
Name: export api
Goal: the export endpoint returns a signed CSV for a billing period
Needs: G001
Wave: 2
Worktree: lane-a
Base: —
Status: todo      Commit: —
User gate: —
Conventions: _conventions.md#api
Priority: core; critical path
Risk: —
Rollback: —

## Tasks

- [ ] **G002.1** — Add the export route
  Objective: GET /exports/{period} answers 200 with an empty CSV body
  Traces: R1, D2
  Deps: G001.3 (closes G001)
  Owner: agent:implementer
  Size: S
  Paths: `src/api/exports.py`; new: `tests/test_exports.py`
  Details:
    - Register the route next to the invoice routes.
  Accept: the route exists and returns an empty CSV for a valid period
  Verify: `python -m pytest tests/test_exports.py` → expect: 2 passed
  Refs: research/csv-signing.md

- [ ] **G002.2** — Fill the CSV rows
  Objective: the body lists every invoice of the period
  Traces: R1
  Deps: G002.1 (predecessor)
  Owner: agent:implementer
  Size: M
  Paths: `src/api/exports.py`
  Accept: a period with 3 invoices yields 3 rows
  Verify: `python -m pytest tests/test_exports.py` → expect: 4 passed
```

## Header fields

The header is the block of lines after the H1 up to the first blank line. The H1 is `# Gnnn — Title` with an em dash.
Fields appear in exactly this order; a missing, extra or reordered field is an H error.

| Field | Content | Rule |
|---|---|---|
| `Name` | Short name for tables | A few words |
| `Goal` | End state in one sentence | Observable, not a task list |
| `Needs` | `—` or a comma list such as `G002, G004` | Acyclic; every key must exist |
| `Wave` | A number | 1 + the largest Wave among Needs, 1 when none; any other value is an N error |
| `Worktree` | `coordinator` or a lane name such as `lane-a` | Lowercase letters, digits, `.`, `_`, `-`; the branch is `branch-prefix` plus the lane |
| `Base` | `—` or the SHA the lane branch was cut from | 7 to 40 hex characters; set by `group --base` |
| `Status` | One status value, then 6 spaces, then `Commit: —` or a SHA | Must equal the derived status |
| `User gate` | `—` or a gate, for example `1 decision, G001.3, default <x>, due before G004` | Listed in the README `user-gates` block; advisory only, `ready` ignores it, so a task that needs the owner uses `Owner: user` |
| `Conventions` | `_conventions.md#anchor` | The anchor must be a `##` heading of `groups/_conventions.md` (H error otherwise); the template has `## Setup`, add one section per family of groups |
| `Priority` | `core`, `adjacent` or `later`, then free notes | `core; critical path` is typical; `ready` offers core before adjacent before later, then by Wave and key |
| `Risk` | `—` or text from the pre-mortem | An empty value is an error; `--strict` rejects `—` |
| `Rollback` | `—` or text from the pre-mortem | Same as Risk |

Only the key of a group is fixed. The first group `new` writes is `G001-setup`; rename its file slug (with `mv`), its
H1 title, `Name` and `Goal` as the plan needs (for example `G001-contracts`), keeping the key `G001` in the file name
and the H1. `validate --write` regenerates the README tables and links; fix any `Conventions:` anchor that no longer
exists.

## Status values

`todo`, `in progress`, `blocked`, `done`, `dropped`. The header value must equal the status derived from the marks (an H
error otherwise). `tick` rewrites the header Status to the derived value and keeps `Commit`; `group --status <s>` sets
it explicitly, with a commit when the group closes:

| Derived status | When |
|---|---|
| `done` | Every key is `[x]` or `[-]`; `dropped` when every key is `[-]` |
| `blocked` | The group is dormant, or every open key is `[!]` |
| `in progress` | Any `[~]`, or any `[x]` while open keys remain |
| `todo` | Otherwise |

`done` with `Commit: —` is an H warning: record the merge commit with `group --status done:<sha>`.

## Task record

A task line is `- [ ] **Gnnn.i** — imperative summary` (the mark is one of the five below, the dash is an em dash).
Field lines indent 2 spaces, continuation lines 4 or deeper, and one blank line separates tasks. Fields appear in this
order; an unknown or out-of-order field is a T error.

| Order | Field | Required | Content |
|---|---|---|---|
| 1 | `Trigger` | only on `[!]` | The event that unblocks the task |
| 2 | `Objective` | yes | One sentence, the end state |
| 3 | `Traces` | no | `R`, `D`, `P`, `AS` ids only (cite `HZ`/`RK` ids in Details or the group's Risk); `—` is a C warning |
| 4 | `Deps` | yes | `—`, or the keys this task waits for |
| 5 | `Owner` | yes | `coordinator`, `agent:<role>`, `user` or `infra` |
| 6 | `Size` | yes | `S` or `M`; `L` is a Z error |
| 7 | `Paths` | yes | Backticked paths; entries after `new:` are created by the task |
| 8 | `Details` | no | Bullet list of how, with decisions already made |
| 9 | `Accept` | yes | An observable end state |
| 10 | `Verify` | yes | See the grammar below |
| 11 | `Refs` | no | Research notes or docs to read |
| 12 | `Open question` | no | Makes the task not Ready |
| 13 | `Dropped` | only on `[-]` | Why it was dropped |
| 14 | `Result` | no | Zero or more lines, oldest first, written only by `tick` |

`Paths` entries that are not under `new:` must exist relative to the repository root (the git toplevel of the plan
root), match a `future-roots` glob, or be listed after `new:` by any task of the plan; otherwise P is an error. There
is no ordering check for `new:`: a task that runs before the creator may name the file, so put the creating task earlier
yourself.

## Marks

| Mark | Meaning | Rule |
|---|---|---|
| `[ ]` | Todo | |
| `[~]` | Dispatched, or coded but not yet verified | At most one per group |
| `[x]` | Done: the Verify held | Refused while an earlier non-`[!]` task is open |
| `[!]` | Blocked, dormant | Needs a `Trigger:`; skipped by the chain |
| `[-]` | Dropped | Needs a `Dropped:` reason |

Keys are never renumbered or reused; a new task takes the next free number. Drop with `[-]` instead of deleting.

## The Deps chain and closing keys

- Every non-first, non-`[!]` task names its nearest earlier non-`[!]` task in `Deps`, annotated `(predecessor)`.
- The first non-`[!]` task names, for every group in `Needs`, that group's closing key (its last non-`[!]` task) as
  `Gnnn.i (closes Gnnn)`. With no Needs it writes `—`.
- Any other cross-group key must belong to a group in the transitive Needs.
- Every Deps key must exist, and no task depends on a later task in its own group.

Tasks inside a group therefore run strictly in file order, and groups run in parallel. A violation is a D error.

## Dormant groups and splits

- **Dormant:** the file slug ends in `-dormant`, every task is `[!]`, and no live group lists it in Needs. Use it for
  deferred work whose trigger has not fired; see [decision-guides.md](decision-guides.md#dormant-group-or-blocked-task).
- **Split:** when a group would exceed the cap, split it. Each part's slug ends in `-partN` and its H1 ends in
  `(part i of n)`; part 2 lists part 1 in Needs and puts part 1's closing key in its first Deps.

## Caps and Size

A group holds at most `task-cap` keys (default 12), dropped keys included. `Size: L` is forbidden: a task that needs L
is split into two tasks. Size S is a focused change with one Verify; M touches a few files in one concern.

## Verify grammar

Verify is one line or a `-` bullet list. Each item is one of:

- a backticked command followed by `→ expect: …` (the ASCII form `-> expect:` is accepted);
- `manual: …`, accepted but counted and flagged by `status` as manual.

Anything else is a V error. Write the command so another agent can run it from the lane worktree, and make the
expectation specific (a count, an exit code, a string), not "passes".

Observe before you predict: run the project's gate once, or one representative test command, before writing Verify
expectations, and copy only what it printed. Never write a count nobody saw. When the gate cannot run, write
`→ expect: exit 0` or a `manual:` item and record an `RK<n>` saying why.

```text
  Verify:
    - `python -m pytest tests/test_exports.py` → expect: 4 passed
    - manual: open the CSV in a spreadsheet and check the header row
```

## Traces

`Traces:` lists the `R`, `D`, `P` and `AS` ids a task serves, and no other family: an `HZ` or `RK` id there is a T error
(cite hazards and risks in Details or in the group's Risk). Every traced id must exist: an `R<n>` in
02-target-structure.md, a `D`, `P` or `AS` in decisions.md (a T error otherwise). Coverage (C, warnings) flags a
requirement no task traces and a task with `Traces: —`. A task that traces an id whose decisions.md entry carries
`(superseded by <id>)` is an S error: re-point the trace and re-check the Verify. See
[requirements-and-decisions.md](requirements-and-decisions.md).

## Definition of Ready and Done

A task is Ready when all of these hold (the tool checks the first five; the rest are conventions in `_conventions.md`):

1. Its group is not done, dropped, blocked or dormant, and its Needs groups satisfy the start rule.
2. It is the group's first task that is not `[x]`, `[-]` or `[!]`, it is `[ ]`, and no `[~]` task is in flight in the
   group.
3. Every Deps key is `[x]` or `[-]`; under `start-rule: relaxed`, a key written `(closes Gnnn)` at `[~]` also counts as
   satisfied.
4. Its Owner is not `user`, and it has no `Open question:`.
5. The lane is free (no other group on that lane is in progress), unless the group runs on the coordinator.
6. Its premises (paths, names, versions) were re-checked against the live tree at dispatch, and corrected in place with
   a date when they had drifted.

A task is Done when its Verify held, the gate named in the execution rules is green, the coordinator committed it, and
`tick --mark x --result <evidence>` recorded the outcome. A group is Done when every key is `[x]` or `[-]`, its
Commit is set, and the wave-close build passed.

## Format performance notes

- **Small groups parallelize better.** Six to ten keys per group keeps lanes busy and merges small.
- **One Verify per task.** A single command with one expectation is cheap for a lane agent and for the reviewer.
- **Sequential tasks are cheap to hand off.** The chain means a fresh agent can start at `Next` with no extra context.

## Sources

- https://code.claude.com/docs/en/sub-agents
- https://www.anthropic.com/engineering/effective-harnesses-for-long-running-agents
- https://alistairmavin.com/ears/

Verified against Claude Code 2.1.335 on 2026-12-03.
