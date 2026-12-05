# Common pitfalls

Frequent mistakes in writing and running multi-group plan sets, each with the fix and the reference that explains it.

Applies to: Claude Code 2.1+ plan sets (plan.py 1.0.0)

## Contents

- [How to use this list](#how-to-use-this-list)
- [Planning and structure](#planning-and-structure)
- [Requirements and decisions](#requirements-and-decisions)
- [Parallel lanes and merging](#parallel-lanes-and-merging)
- [Verification and ticking](#verification-and-ticking)
- [Sub-agents](#sub-agents)
- [Environment and tooling](#environment-and-tooling)
- [Pitfall performance notes](#pitfall-performance-notes)
- [Sources](#sources)

## How to use this list

Each row is **Mistake**, **Fix**, **Link**. Most rows come from real plan runs that went wrong; they are stated without
project detail. Scan the matching section before a review or when a plan run misbehaves. Run `validate --strict` first:
many of these have a check that names them.

## Planning and structure

| Mistake | Fix | Link |
|---|---|---|
| Feature groups start before shared interfaces exist and each invents its own | A contracts group first; every feature group Needs it | [contracts-first](dependencies-and-parallelism.md#contracts-first) |
| Two concurrent groups edited the same file and the merge failed | Keep `Paths` disjoint; the O check finds it; register truly shared files and let the coordinator merge them | [overlap](dependencies-and-parallelism.md#overlap-and-shared-files) |
| A task of Size L, or a group past the cap, with a Verify of "manual: looks fine" | Split into S or M tasks, each with a command Verify; split the group with `-partN` | [caps and Size](group-and-task-format.md#caps-and-size) |
| A live group depends on a dormant group | Move the dependency to a live group, or wake the dormant group by clearing its `[!]` tasks | [dormant groups](group-and-task-format.md#dormant-groups-and-splits) |
| A Needs edge added "for safety" delayed a whole wave | Add Needs only for a real data or contract dependency; read `graph` for the cost | [critical path](dependencies-and-parallelism.md#critical-path-and-slack) |
| A research note was treated as the plan and disagreed with the design | Notes carry the banner that 02-target-structure.md and decisions.md win; fold conclusions into those files | [folder](plan-set-format.md#the-folder) |
| `new --force` on a live set rebuilt it from templates | Refresh the tool by copying the file; use `--force` only on a throwaway root | [version stamp](validation-and-scripts.md#the-version-stamp) |
| A key was reused after its task was dropped, so an old Result pointed at the wrong work | Keys are never renumbered or reused; drop with `[-]` and take the next free number | [marks](group-and-task-format.md#marks) |
| A template's instruction paragraph stayed in the plan and no check noticed | Every instruction paragraph is an HTML comment plus a `{{FILL_<NAME>}}` line; each is a K warning until replaced, and `--strict` fails on it | [step 3 and 10](authoring-workflow.md#steps-in-detail) |
| A hazard or risk id (`HZ<n>`, `RK<n>`) was put in Traces and failed the T check | Traces takes R, D, P and AS ids only; cite hazards and risks in Details or in the group's Risk | [Traces](group-and-task-format.md#traces) |
| A task edited a file its Paths did not list, so the overlap check never saw the clash | The review checks that every edited file is in Paths; list it, and keep concurrent groups disjoint | [review checklist](review-and-premortem.md#review-checklist) |

## Requirements and decisions

| Mistake | Fix | Link |
|---|---|---|
| Requirements were silently weakened to make the plan fit | Ask the owner, or record an `AS<n>` with a validate-by task and a break trigger | [assumptions](requirements-and-decisions.md#assumptions-register) |
| Verify lines went stale after a later decision changed behaviour | Trace every task to its decisions; the S check flags superseded ones; amend the Verify when behaviour changes | [supersede rule](requirements-and-decisions.md#supersede-rule) |
| The owner was asked questions that research could have answered | Research each question first; batch only the unresolved ones, recommended option first | [questions ledger](requirements-and-decisions.md#questions-ledger) |
| A question dialog timed out and the planner proceeded on an unrecorded guess | Treat a timeout as unanswered: take the recommended default and record it as an `AS<n>` | [questions ledger](requirements-and-decisions.md#questions-ledger) |
| A design fork was decided inside a worktree | Lane agents write a STOP marker and return; the coordinator amends the plan and records a `D<n>` | [start rule](execution-rules-catalog.md#start-and-merge) |
| Stale premises: the task named a path or symbol that had since moved | Re-verify premises against the live tree at dispatch and correct them in place with a date | [Ready and Done](group-and-task-format.md#definition-of-ready-and-done) |
| The approved plan-mode outline was kept after the plan set was written, and the two drifted apart | Treat the plan-mode file as obsolete once its content is in the plan set; offer to delete it, never maintain both | [plan-mode lifecycle](authoring-workflow.md#plan-mode-lifecycle) |
| Plan ids and plan paths leaked into code comments, docs and commit messages | Restate the idea in plain words; keep the rule in the commit rules and in doc-writing tasks | [committed content](security-and-privacy.md#committed-content-stands-alone) |
| A committed test or doc pointed at a sibling clone or a home-directory path and broke in every other clone | Reach external checkouts through a named opt-in environment variable and skip when it is unset; the scan reads `git ls-files` and flags absolute paths and links to untracked targets | [committed content](security-and-privacy.md#committed-content-stands-alone) |

## Parallel lanes and merging

| Mistake | Fix | Link |
|---|---|---|
| Unverified `[~]` work piled up for weeks and then failed to build together | Strict start, a WIP limit, and a wave-close integration build before the next wave | [wave close](dependencies-and-parallelism.md#wave-close-integration-build) |
| Huge rebases between long-lived lanes | Short-lived lanes; rebase forward after each wave merge and update `Base:` | [rebase cadence](dependencies-and-parallelism.md#rebase-forward-cadence) |
| A branch named exactly `track/worktree` blocked every lane branch | Check for it before cutting the first lane; delete or rename it | [lanes](dependencies-and-parallelism.md#lanes-branches-and-worktrees) |
| Ignored plan files were missing in a lane worktree and the agent worked blind | Run plan tools by absolute path from the main checkout; put what the lane needs in its brief | [security](security-and-privacy.md#the-plan-root-is-git-ignored) |
| Container-bound tests ran because a filter did not exclude them | The gate refuses them by name; they run only in a window the owner opens | [gate](execution-rules-catalog.md#gate-and-verification) |
| Relaxed start was the default and downstream work built on unproven code | Strict by default; relaxed only as a recorded `P<n>` with a low WIP limit | [strict and relaxed](dependencies-and-parallelism.md#strict-and-relaxed-start) |

## Verification and ticking

| Mistake | Fix | Link |
|---|---|---|
| Ticks were taken from the wrong list in an agent's report | Tick by fully qualified key; parse reports by heading, not by position | [report to file](subagent-orchestration.md#report-to-file) |
| A Result line was inserted in the middle of a multi-line Verify | Never place Result by hand; `tick` appends after the last line of the task block | [tick](validation-and-scripts.md#subcommands-and-flags) |
| The README status table drifted from the group headers | The tables are generated; run `validate --write` and never edit them | [marker blocks](plan-set-format.md#marker-blocks) |
| A task was marked `[x]` because the code was written, not because Verify held | `[~]` until the Verify passes; Accept must be observable | [marks](group-and-task-format.md#marks) |
| Verify expectations predicted counts nobody had seen (`→ expect: 14 passed`) and failed on the first run | Run the gate once before writing expectations and copy what it printed; when it cannot run, use `→ expect: exit 0` or `manual:` and record an `RK<n>` | [step 9](authoring-workflow.md#steps-in-detail) |
| A chat approval did not lift a permission-classifier denial and the lane retried in circles | Add a settings rule, or let the owner run the command; record it in `PENDING.md` | [user-away policy](execution-rules-catalog.md#user-away-policy) |

## Sub-agents

| Mistake | Fix | Link |
|---|---|---|
| Sub-agents committed or pushed unasked | Put "no git mutations" in every brief and audit `git status`, `git log` and the branches after every turn | [audit](subagent-orchestration.md#audit-after-every-run) |
| Agent output was lost after a session restart | Report to files; record agent ids in Result lines and the log | [report to file](subagent-orchestration.md#report-to-file) |
| A sub-agent was expected to ask the owner a question | It cannot: it writes the question into its output file and the coordinator batches it | [limits](subagent-orchestration.md#what-sub-agents-cannot-do) |
| The reviewer was the writer and confirmed its own plan | A fresh, read-only reviewer that never saw the writers' reasoning | [reviewer](review-and-premortem.md#the-independent-reviewer) |
| The coordinator read transcripts and was auto-compacted mid-plan | It reads capped summaries and the files they name; heavy reading goes to sub-agents | [coordinator](subagent-orchestration.md#the-coordinator-role) |
| A sub-agent stalled on a permission prompt, or failed under `dontAsk`, writing its note into the plan root | The plan root is under the protected `.claude` folder and allow rules cannot pre-approve it: sub-agents write to a scratch folder outside it (lanes: `.lane-reports/` in their worktree) and you move the file in | [protected plan root](subagent-orchestration.md#protected-plan-root) |
| A stronger model was spawned for a hard review or a design call | Sub-agents run on `sonnet` (or `haiku` for sweeps), never `opus` or `fable`; consult the advisor or the owner for a stronger judgement | [models by role](subagent-orchestration.md#models-by-role) |

## Environment and tooling

| Mistake | Fix | Link |
|---|---|---|
| Plan mode allows only one writable file, so the research notes and groups could not be written | Put the compact outline in the plan-mode file, exit plan mode, then expand it into files | [plan-mode lifecycle](authoring-workflow.md#plan-mode-lifecycle) |
| The skill-directory variable was written into a plan README and never substituted | The substitution happens only in the skill's own text and allowed-tools; the plan carries its own `scripts/plan.py` | [tool at a glance](validation-and-scripts.md#the-tool-at-a-glance) |
| A checkout with CRLF line endings broke the script's shebang | Always run `python3 -I plan.py`, never `./plan.py` | [tool at a glance](validation-and-scripts.md#the-tool-at-a-glance) |
| Concurrent writers edited decisions.md and lost each other's entries | Only the coordinator writes decisions.md; writers report candidates in their notes | [who writes what](plan-set-format.md#who-writes-what) |
| Scratch findings and downloaded pages were committed | Keep scratch in the session scratch area or the ignored plan root; stage by explicit path | [scratch](security-and-privacy.md#scratch-output-stays-out-of-the-repository) |

## Pitfall performance notes

- **Most failures are late discoveries.** A wave-close build, a strict start and a validator run after each batch move
  the discovery earlier, where a fix is a line edit instead of a rebase.
- **Audit costs seconds,** three git commands per sub-agent turn; an unnoticed push costs a day.
- **Fewer, sharper questions** cost the owner less than any amount of correction later.

## Sources

- https://code.claude.com/docs/en/sub-agents
- https://code.claude.com/docs/en/permission-modes
- https://code.claude.com/docs/en/permissions
- https://code.claude.com/docs/en/tools-reference
- https://www.anthropic.com/engineering/effective-harnesses-for-long-running-agents
- https://www.anthropic.com/engineering/effective-context-engineering-for-ai-agents

Verified against Claude Code 2.1.335 on 2026-12-03.
