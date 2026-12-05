---
name: plan-create
description: Create, amend and validate multi-group plan sets that several agents can work on in parallel - requirements in EARS form, a decisions register, groups of sequential tasks with dependencies and waves, lane and worktree layout, execution rules, and a bundled validator that checks structure, links, dependencies, overlapping paths and generated status tables. Researches open questions with sub-agents first and asks only the questions research cannot settle. Writes a lightweight single-file plan for a small change only when the owner asks for a tracked plan file. Use when asked to write a plan set from a spec or design doc, break work into groups and tasks for parallel agents, add, split or merge a group, record answers to plan questions, or validate a plan set. Not for a quick plan of a small edit in built-in plan mode.
compatibility: Claude Code 2.1+; Python 3.10+ for the bundled script (standard library only).
metadata:
  content-current-to: "Claude Code 2.1.335 (2026-12)"
  plan-tool-version: "1.0.0"
  min-python: "3.10"
allowed-tools: Bash(python3 -I ${CLAUDE_SKILL_DIR}/scripts/plan.py *)
---

# Plan sets for parallel agents

Builds plan sets that survive long, multi-agent work: a folder of plain Markdown (design, requirements, decisions,
groups of sequential tasks) whose structure a bundled validator checks and whose status tables it generates.
`<plan-root>` is `plans/<slug>/` under the project's `.claude` folder unless the project says otherwise; it is
git-ignored. Load reference files on demand; never load a whole folder.

## Requirements

- Python 3.10+ as `python3`. The script is one stdlib-only file; always run it as `python3 -I` (never `./plan.py`:
  CRLF checkouts break shebangs).
- Run every command in this file as written: the skill copy of the tool creates and validates plan sets. A plan set
  carries its own `scripts/plan.py` (copied by `new`) for the agents that run it later; a plan README cannot use the
  skill-directory variable, which is substituted only in this file.
- Sub-agents and AskUserQuestion are optional. Without them, follow the fallback in step 6.
- The plan root sits under the project's `.claude` folder, a protected path: a Write or Edit there prompts (default and
  acceptEdits modes) or is denied (dontAsk) in any session, and allow rules cannot pre-approve it; a sub-agent's calls
  follow its parent's decision order. So sub-agents write to a scratch folder you name outside that folder and you move
  the files in; lanes report inside their own worktree. Source, limits and alternatives:
  [subagent-orchestration.md](references/subagent-orchestration.md#protected-plan-root).

## Workflow

`new`, `validate`, `ready`, `status`, `graph`, `tick` and `group` below are `plan.py` subcommands, run in the form shown
under Scripts and in the worked examples.

1. **Triage.** Small change (one agent, one group, a few tasks) that the owner wants tracked in a plan file ->
   `new --small`. Several groups or agents -> new plan set. An existing `<plan-root>` -> amend mode. A small or
   one-step change with no request for a plan file needs no plan set at all (built-in plan mode).
2. **Project conventions win.** Read the project's instructions first: plan location, commit style, build and test
   gate, branch and worktree naming, forbidden words. They override this skill's defaults; record each as a `P<n>`.
3. **Scaffold.** `new` creates the folder from the templates (empty `research/` and `reports/`, a first group
   `G001-setup.md`, the tool and lane brief, the detected default branch) and validates; its K warnings list what is
   still unfilled. In plan mode keep your notes in the plan-mode file until the plan is approved, then scaffold.
4. **Capture the request.** Quote the owner's words verbatim and dated in decisions.md; list every open question as
   `Q<n> [open]` with a recommended answer.
5. **Research first.** You are the coordinator: research, summarizing and group writing go to sub-agents, at most 3 in
   parallel, on `sonnet` (or `haiku` for mechanical sweeps). Each writes its full output to the scratch folder named in
   its brief and returns at most 30 lines; you move the file to `research/<topic>.md`. Never read transcripts; record
   agent ids. In plan mode, research sub-agents return summaries only; the files are written after approval (see
   [authoring-workflow.md](references/authoring-workflow.md)).
6. **Ask only what research cannot settle.** Batch the remaining questions into AskUserQuestion, at most 4 per call,
   recommended option first. Record answers as `D<n>`; record defaults you chose as `P<n>` or `AS<n>`. Fallback when
   sub-agents or AskUserQuestion are unavailable (for example when running as a sub-agent): work inline, take the
   recommended defaults and record each as an `AS<n>` with a validate-by task.
7. **Requirements and structure.** Write `R<n>` requirements in EARS form in 02-target-structure.md. Put shared
   contracts in the contracts group (G001 after its setup tasks, or G002) so feature groups can run in parallel.
8. **Outline.** Lay out groups and tasks. Tasks inside a group run in file order; groups run in parallel. A group that
   depends on another names it in `Needs` and puts the closing key in its first task's `Deps` as `Gnnn.i (closes Gnnn)`.
   Check chain, overlap and caps (12 keys, Size S or M) before writing anything.
9. **Write groups.** Run the project's gate once (or one representative test command) before writing any Verify
   expectation, and never predict a count you did not observe; when the gate cannot run use `→ expect: exit 0` or
   `manual:` and record an `RK<n>`. Writer sub-agents write batches of groups on disjoint files from the writer brief;
   you move the files in and merge nothing by hand but the decisions and log.
10. **Validate.** Loop `validate --write` until errors are 0; every `{{FILL_…}}` warning is prose still to write. Fix
    the file, never the check.
11. **Review and pre-mortem.** An independent read-only reviewer plus a read-only pre-mortem, both on `sonnet`; you
    write the pre-mortem's Risk and Rollback text and `RK<n>` entries into the plan. Without sub-agents still run the
    review in a fresh pass and write `reports/review-<YYYY-MM-DD>.md`.
12. **Strict validate.** `validate --write --strict` turns every warning into an error and needs Risk and Rollback text
    in every group, so it passes only after the review and with no placeholder or coverage warning left.
13. **Hand off.** Review and adjust the Start prompt `new` wrote, add a log entry and a short summary. When the
    plan-execute skill is installed, it runs the plan; otherwise the README's Resume steps do.
14. **Load only what the task needs** from the routing table.

**Amend mode:** read README, decisions and the affected groups; add a group, split or merge groups, drop tasks with
`[-]`, supersede a decision with a new entry, or refresh `scripts/plan.py` when its stamp is older than this skill's.
Never renumber or reuse a key or id. **Small-change mode:** one group file, same task format, checked with
`validate --file`.

## Always-on rules (defaults; the project overrides them)

- The plan root is git-ignored. Committed code, docs and commit messages never cite plan paths, keys or ids, and never
  depend on a git-ignored or out-of-repo path (absolute, home directory, sibling clone).
- Keys and ids are never renumbered or reused; a changed decision adds a new entry and marks the old one
  `(superseded by …)`. Keys are 3 digits unless `new --key-width` says otherwise.
- Within a group every task names its predecessor in `Deps`; across groups only the closing key of a Needs group. Two
  concurrent groups never share a `Paths` entry unless it is in the shared-files registry.
- Every task has `Size: S` or `M`, a Verify that is a backticked command plus `→ expect: …` or a `manual:` line, and an
  Accept that is an observable end state. A group holds at most 12 keys.
- Never hand-edit generated README tables, write `Result:` lines or change a task mark by hand: use `validate --write`
  and `tick`.
- Ask nothing research can answer. Never weaken a requirement silently: ask, or record an `AS<n>`. `P<n>` is a planner
  choice made on evidence or convention; `AS<n>` is a default taken in place of an owner answer, with a validate-by
  task and a break trigger.
- Sub-agents run on `sonnet`, or `haiku` for mechanical sweeps, never `opus` or `fable`; name the alias, never a full
  model id. For a stronger judgement consult the advisor (when the session has one) or the owner instead of spawning a
  stronger sub-agent.
- Sub-agents write reports to files and return capped summaries: lane 60 lines, reviewer 40, research 30, pre-mortem 30,
  writer 20. Files go to a scratch folder outside the project's `.claude` folder (a lane: its own worktree) and you move
  them into the plan root. Only you edit plan bookkeeping. After any sub-agent with shell access, audit `git status`
  and `git log`: sub-agents can commit or push unasked.
- Run plan tools by absolute path from the main checkout; ignored plan files do not exist in worktrees.

## Routing (`references/`)

| Load when the task involves | File |
|---|---|
| Looking up the folder, a file's role and writer, marker blocks, id families or entry formats (the plan's own `groups/_conventions.md` already carries the task format) | [plan-set-format.md](references/plan-set-format.md) |
| Edge cases of group header fields, task fields, marks, Deps chain, `-partN`, caps, Verify, Traces, Ready and Done (skip for routine tasks: the plan's own `groups/_conventions.md` carries the format) | [group-and-task-format.md](references/group-and-task-format.md) |
| Triage, each workflow step in detail, plan-mode lifecycle, amend operations, hand-off | [authoring-workflow.md](references/authoring-workflow.md) |
| EARS requirements, decision and question ids, assumptions, supersede, S, Q and C checks | [requirements-and-decisions.md](references/requirements-and-decisions.md) |
| Needs, waves, critical path, contracts-first, overlap, lanes, `Base:`, start rule, wave-close build | [dependencies-and-parallelism.md](references/dependencies-and-parallelism.md) |
| Briefing and supervising sub-agents, report-to-file, the protected plan root, caps, models, auditing, token budget | [subagent-orchestration.md](references/subagent-orchestration.md) |
| Changing the rules or plan-config keys after `new` (it already assembled the defaults): gates, commit rules, lane hard limits | [execution-rules-catalog.md](references/execution-rules-catalog.md) |
| Every plan.py subcommand and flag, check codes and fixes, exit codes, the version stamp | [validation-and-scripts.md](references/validation-and-scripts.md) |
| Independent review, review checklist, pre-mortem, Risk and Rollback | [review-and-premortem.md](references/review-and-premortem.md) |
| Git-ignore, committed-content boundary, secrets, scratch output | [security-and-privacy.md](references/security-and-privacy.md) |
| Only when choosing between options: plan set or small change, lane count, split or merge, strict or relaxed start, contracts-first, dormant or blocked | [decision-guides.md](references/decision-guides.md) |
| Reviewing a plan or a plan run that misbehaves; common mistakes and their fixes | [pitfalls.md](references/pitfalls.md) |
| Renamed Claude Code tools, what not to generate | [deprecations.md](references/deprecations.md) |

## Templates (`assets/templates/`)

Each template ends in `.template`: copy it, drop the suffix and fill the `{{…}}` placeholders. `new` does this for you;
the briefs below are used by the coordinator when it briefs sub-agents. `assets/example-plan/` is a valid sample.

| Template | Purpose |
|---|---|
| [README.md.template](assets/templates/README.md.template) | Plan README: purpose, Start prompt, generated tables |
| [01-execution-rules.md.template](assets/templates/01-execution-rules.md.template) | Rule blocks, `plan-config`, shared files, forbidden tokens |
| [02-target-structure.md.template](assets/templates/02-target-structure.md.template) | Design, `R<n>` requirements, future roots |
| [decisions.md.template](assets/templates/decisions.md.template) | Decisions, choices, assumptions, risks, questions |
| [log.md.template](assets/templates/log.md.template) | Dated, append-only log |
| [groups/_conventions.md.template](assets/templates/groups/_conventions.md.template) | Task format, Ready and Done definitions |
| [groups/group.md.template](assets/templates/groups/group.md.template) | One group file with a sample task |
| [research/note.md.template](assets/templates/research/note.md.template) | Research note with the precedence banner |
| [small-plan.md.template](assets/templates/small-plan.md.template) | Single-file small-change plan |
| [briefs/lane-brief.md.template](assets/templates/briefs/lane-brief.md.template) | Brief for one lane's group, task keys in order (copied into the plan) |
| [briefs/research.md.template](assets/templates/briefs/research.md.template) | Brief for a research sub-agent |
| [briefs/writer.md.template](assets/templates/briefs/writer.md.template) | Brief for a group-writer sub-agent |
| [briefs/reviewer.md.template](assets/templates/briefs/reviewer.md.template) | Brief for the read-only reviewer |
| [briefs/premortem.md.template](assets/templates/briefs/premortem.md.template) | Brief for the pre-mortem |

## Worked examples

**1. "Plan the billing export feature from this spec so three agents can build it in parallel"**
Expected: triage as a new plan set; scaffold with `new`; record the request; fan out up to 3 research sub-agents on
`sonnet`; ask only the unresolved questions; write EARS requirements; put contracts in the contracts group; outline
groups with Needs, Deps and disjoint Paths; have writer sub-agents fill the groups, validate, review, validate with
`--strict`, then adjust the Start prompt.

```text
python3 -I ${CLAUDE_SKILL_DIR}/scripts/plan.py new --root <plan-root> --slug billing-export --title "Billing export"
python3 -I ${CLAUDE_SKILL_DIR}/scripts/plan.py validate --root <plan-root> --write
```

**2. "Add a group for the audit log to the plan set and wire its dependencies"**
Expected: amend mode. Read the README and decisions, take the next free key, copy the group template, set Needs and
Wave, put `Gnnn.i (closes Gnnn)` in the first task's Deps, check overlap against concurrent groups, then validate.

```text
python3 -I ${CLAUDE_SKILL_DIR}/scripts/plan.py validate --root <plan-root> --write
python3 -I ${CLAUDE_SKILL_DIR}/scripts/plan.py graph --root <plan-root>
```

**3. "Write a tracked plan for renaming the retry setting; one agent will do it"**
Expected: small-change mode. One group file with a few S tasks, each with a command Verify; no folder, no sub-agents.

```text
python3 -I ${CLAUDE_SKILL_DIR}/scripts/plan.py new --root <plan-root> --slug retry-rename --title "Retry rename" --small
python3 -I ${CLAUDE_SKILL_DIR}/scripts/plan.py validate --file <plan-root>.md
```

## Scripts

Invoke as `python3 -I ${CLAUDE_SKILL_DIR}/scripts/plan.py <sub> --root <plan-root> …`. `selftest` and `version` take no
`--root`. Flags and check codes: [validation-and-scripts.md](references/validation-and-scripts.md).

| Subcommand | Purpose | Writes? |
|---|---|---|
| `new` | Create a plan set (or `--small` file): templates, tool and lane brief copied, empty `research/` and `reports/`, detected `default-branch`, then validate | Yes |
| `validate` | Check structure, ids, paths, links; `--write` regenerates README tables; `--strict`; `--file F` | With `--write` |
| `ready` | Dispatchable tasks, one line per pick, by Priority, Wave and key, capped at `--lanes` and `wip-groups`; when none, `nothing is ready` plus a reason per group | No |
| `status` | Dashboard, open questions, manual Verify count, WIP warnings | No |
| `graph` | Waves, critical path, tied zero-slack groups, slack per group | No |
| `tick` | Change a task mark; add or replace `Result:` lines; refresh README tables | Yes |
| `group` | Set a group's Status and Commit, or its `Base:` SHA; refresh README tables | Yes |
| `selftest` / `version` | Self-check on built fixtures; print the tool version stamp | No |
