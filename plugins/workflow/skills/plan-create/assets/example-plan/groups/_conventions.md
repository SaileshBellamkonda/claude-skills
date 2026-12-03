# Group conventions

This file is normative. `plan.py validate` enforces it; when the two disagree, fix the file or the tool, not the plan.

## Task format

A group file is one H1, a header block, then `## Tasks`:

```text
# Gnnn — Title
Name: short name
Goal: end state in one sentence
Needs: —                                  (or: G002, G004)
Wave: 1                                   (1 + the largest Wave of Needs)
Worktree: coordinator                     (or a lane name such as lane-a; branch = branch-prefix + lane)
Base: —                                   (or the SHA the lane branch was cut from)
Status: todo      Commit: —               (exactly 6 spaces before Commit:)
User gate: —                              (or: 1 decision, Gnnn.i, default x, due before Gnnn)
Conventions: _conventions.md#family-anchor
Priority: core; critical path             (core | adjacent | later, then free notes)
Risk: —                                   (text from the pre-mortem)
Rollback: —                               (text from the pre-mortem)

## Tasks

- [ ] **Gnnn.1** — imperative summary
  Objective: one sentence end state
  Traces: R1, D2, AS1
  Deps: —
  Owner: agent:implementer
  Size: S
  Paths: `src/a.py`; new: `src/b.py`
  Details:
    - bullet
  Accept: observable end state
  Verify: `python -m pytest tests/test_a.py` → expect: 3 passed
  Refs: research/topic.md
```

Rules:

- The H1 uses an em dash. The header block is the lines up to the first blank line, in exactly the order shown.
- Keys are `G` plus `key-width` digits (default 3), and task keys are `Gnnn.i`. Keys are never renumbered or reused; a
  new task takes the next free number, a dropped task keeps its key.
- Task line: `- [ ] **Gnnn.i** — imperative summary`. Fields are indented 2 spaces, continuation lines 4. Tasks are
  separated by one blank line.
- Field order: Trigger, Objective, Traces, Deps, Owner, Size, Paths, Details, Accept, Verify, Refs, Open question,
  Dropped, Result. Required: Objective, Deps, Owner, Size, Paths, Accept, Verify. `Trigger` only and always on `[!]`;
  `Dropped` only and always on `[-]`. `Result` lines (oldest first) are written only by `plan.py tick`.
- Marks: `[ ]` todo, `[~]` dispatched or coded but unverified (at most one per group), `[x]` done (Verify held), `[!]`
  blocked (dormant, skipped by the chain), `[-]` dropped.
- Status values: `todo`, `in progress`, `blocked`, `done`, `dropped`. The header Status must equal the status derived
  from the marks; `tick` keeps it in step and `plan.py group` records the Commit.
- Owner: `coordinator`, `agent:<role>`, `user` or `infra`. Size: `S` or `M`; split anything larger. At most `task-cap`
  task keys per group (dropped keys count); split a larger group into `-part1`, `-part2` files whose titles end
  `(part i of n)`.
- Traces: ids of requirements (`R`), owner decisions (`D`), planner choices (`P`) and assumptions (`AS`), or `—`; no
  other id family. Cite hazards (`HZ`) and risks (`RK`) in Details or in the group's Risk. A task must not trace an
  entry marked `(superseded by …)`.
- Paths: backticked entries separated by `;` or `,`. Entries after `new:` are created by the task; the others must exist
  in the repository, match a future-roots glob, or be listed after `new:` by any task of the plan (order is not
  checked). `—` means no file.
- Verify: one line, or a `-` bullet list. Each item is a backticked command followed by `→ expect: …` (ASCII `->` is
  accepted), or `manual: …` (counted and reported by `plan.py status`). Nothing else is valid.
- Chain rule: every non-first, non-`[!]` task names its nearest earlier non-`[!]` task in Deps as
  `Gnnn.i (predecessor)`. The first non-`[!]` task names, for each group in Needs, that group's last non-`[!]` task as
  `Gnnn.i (closes Gnnn)`. Any other cross-group key must belong to a group in the transitive Needs. A task never depends
  on a later task.
- Dormant group: the file slug ends `-dormant`, every task is `[!]`, and no live group lists it in Needs.
- Concurrent groups (neither in the other's transitive Needs) must not share a Paths entry unless the entry is under
  shared-files in `01-execution-rules.md`.

## Definition of Ready

A task may be dispatched only when all of these hold:

1. Paths are named and exist (or are marked `new:`), and no concurrent group claims them.
2. Verify is executable (a command with an expected result) or an explicit `manual:` check.
3. Every Deps key is `[x]` or `[-]`, and the group's Needs are done under the plan's start rule.
4. No `Open question:` field is present and no question in `decisions.md` blocks it.
5. No requirement, decision or assumption it traces is superseded.

## Definition of Done

A task is `[x]` only when all of these hold:

1. Its Verify ran and passed; the evidence is in its `Result:` line.
2. `plan.py tick` wrote the mark and the Result (never by hand), and the README tables were regenerated.
3. The lane's changes are reviewed by the coordinator and the gate is green on them.
4. Nothing outside the task's Paths changed, except files listed under shared-files.

## Contracts

Family rules for the contracts group: the coordinator writes every task itself on the integration branch. A contract
file holds interfaces and plain data types only, no behaviour, and ships with one test that pins its public surface.
The contracts note in `docs/export.md` is updated in the same commit as the interface it describes.

## Export

Family rules for the export groups: mirror `src/export/contracts.py` for naming and typing, one test module per source
module under `tests/export/`, and never import across the writer and the endpoint (they meet only through the
contracts). Every task ends with `make check` green. A formatter yields bytes in chunks; none builds the whole file in
memory.
