# Pitfalls

Mistakes that make a plan run slow, wrong or unrecoverable, each with its fix and the reference that explains it.

Applies to: Claude Code 2.1+ plan sets (plan.py 1.0.0)

## Contents

- [How to read this table](#how-to-read-this-table)
- [Pitfalls](#pitfalls-table)
- [Sources](#sources)

## How to read this table

Scan the Mistake column for the symptom you see or the step you are about to take, apply the Fix, and follow the Link for
the reasoning. Open it when a run misbehaves, before dispatching in a new plan, or when reviewing a lane's work.

## Pitfalls table

| Mistake | Fix | Link |
|---|---|---|
| Unverified pile-up: many `[~]` tasks, lanes dispatched faster than they are verified | Verify before dispatching more; stay within `wip-groups`; re-queue anything older than `wip-age-days` | [verification-and-gates.md](verification-and-gates.md#the-wip-limit) |
| Lane agents commit, push, stash or switch branches unasked | Audit `git status`, `git log`, branch and stash lists after every turn; consider the guard hook with the owner's approval | [lane-hard-limits.md](lane-hard-limits.md#the-lane_guardpy-hook) |
| The guard hook installed in project settings blocks a sub-agent coordinator from every commit | Put the hook in the lane agent's frontmatter instead, or leave it out for that run; list proposed commits for the parent | [lane-hard-limits.md](lane-hard-limits.md#installing-the-hook) |
| Trusting a lane's "all pass" | Re-run each Verify yourself through the gate; tick only from your own run | [verification-and-gates.md](verification-and-gates.md#running-a-verify) |
| Lost output after a restart: no report, no agent id, only a chat summary | Write ids with `tick --agent`, require a report per task (`.lane-reports/<key>.md`, then moved to `reports/`), log each session; recover from reports and the lane diff | [resume-and-recovery.md](resume-and-recovery.md#recovery-procedure) |
| Huge rebases because a lane lived too long or touched shared files | Keep lanes to one group, rebase after every merge, re-cut a lane that outlives two waves | [commits-and-merges.md](commits-and-merges.md#rebase-forward-cadence) |
| Ticking from the wrong report list: a key ticked `x` from a report about another task | Tick each key from its own Verify and put the evidence in its `Result:` line | [coordinator-loop.md](coordinator-loop.md#tick-checklist) |
| A name or category filter that does not keep container-bound or network tests away | Confirm the gate refuses them by name; run them only in a window the owner opens | [verification-and-gates.md](verification-and-gates.md#the-gate) |
| A chat approval does not lift a permission denial | Ask for a settings rule or let the owner run the command; do not route it through another agent | [escalation-and-user-away.md](escalation-and-user-away.md#denied-commands) |
| A delete command such as `rm -rf` is denied, so a lane folder or scratch folder stays | Use `git worktree remove` and `git branch -d`; queue the leftover cleanup for the owner and use fresh names meanwhile | [dispatch-and-lanes.md](dispatch-and-lanes.md#retiring-a-lane) |
| Killing background runs by name pattern instead of by recorded PID | Record the PID when you start a background run and stop that PID only | [verification-and-gates.md](verification-and-gates.md#the-gate) |
| Plan files absent in worktrees: `scripts/plan.py` not found from inside a lane | Run plan tools by absolute path from the main checkout; give the lane absolute `WT` and `PLAN` paths | [dispatch-and-lanes.md](dispatch-and-lanes.md#plan-files-are-absent-in-worktrees) |
| A lane writes its report under the plan root (a `.claude` folder) and stalls on a permission prompt or is denied | Reports go to `<WT>/.lane-reports/<key>.md` (git-excluded) and the coordinator moves them; or one session grant, or a plan root outside `.claude` | [dispatch-and-lanes.md](dispatch-and-lanes.md#lane-reports-and-the-protected-plan-root) |
| A sub-agent spawned without `model`, on `inherit`, or as a fork runs on the session's model and can break the never-`opus`-or-`fable` rule | Set `model: sonnet` (or `haiku` for a mechanical sweep) on every Agent call and in the lane agent definition; use a fresh agent, never a fork; never `opus` or `fable` | [lane-hard-limits.md](lane-hard-limits.md#a-custom-lane-sub-agent) |
| The coordinator implements a `coordinator`-group task itself and fills its context | Hand it to a sub-agent in the main checkout, one at a time; inline only plan edits and merge-conflict resolution | [dispatch-and-lanes.md](dispatch-and-lanes.md#coordinator-groups) |
| A branch named exactly `track/worktree` blocks every lane | `git branch --list track/worktree` before the first lane; rename a stray one with the owner's word | [dispatch-and-lanes.md](dispatch-and-lanes.md#branch-naming) |
| `Base:` not recorded, or stale after a rebase | `group Gnnn --base <sha>` at the cut and after every rebase | [dispatch-and-lanes.md](dispatch-and-lanes.md#the-base-sha) |
| A finished plan lingers as a plan-mode file and a plan set holding the same content, and a later session works from the stale copy | At plan close offer to delete the plan-mode file (owner's word); the plan set stays until every group is done | [coordinator-loop.md](coordinator-loop.md#plan-close-checklist) |
| Concurrent edits to one plan file by two writers | One plan editor, the coordinator; lanes read plan files and write only their report | [coordinator-loop.md](coordinator-loop.md#the-loop-at-a-glance) |
| Running two heavy builds or tests at once | Everything goes through the gate, one at a time, machine-wide | [verification-and-gates.md](verification-and-gates.md#the-gate) |
| Unquoted `--mark ~` or `--mark !` expands in the shell | Write `--mark '~'` and `--mark '!'` | [escalation-and-user-away.md](escalation-and-user-away.md#blocking-a-task) |
| Hand-editing `start-rule` or another config line: README shows a stale `Next` column and `validate` reports R | `validate --write` after any hand edit; prefer amending through plan-create | [verification-and-gates.md](verification-and-gates.md#strict-and-relaxed-start) |
| `[!]` on a mid-chain task leaves D findings | Run `validate` and re-chain the next live task's `Deps` to the nearest earlier live task | [escalation-and-user-away.md](escalation-and-user-away.md#blocking-a-task) |
| Reopening a task of a `done` group resets its `Commit` to `—` | Run `group Gnnn --status done:<sha>` again once the group is done again | [verification-and-gates.md](verification-and-gates.md#leaving-the-in-progress-mark) |
| `ready` offers a task at or after an unanswered `User gate` | Read the README `user-gates` table before dispatching and drop the tasks from the gate's due point on; earlier tasks may run | [escalation-and-user-away.md](escalation-and-user-away.md#user-gates-and-owner-tasks) |
| The next wave starts before the wave-close build, because `ready` offers its picks | Hold every pick whose Wave is above an open wave until the gate is green on the integrated default branch; failures become coordinator-group tasks | [verification-and-gates.md](verification-and-gates.md#the-wave-close-integration-build) |
| A commit message or committed file cites the plan | Rewrite it to describe the change; never name a plan path, key or id | [commits-and-merges.md](commits-and-merges.md#commit-messages) |
| A lane agent works in a directory that is not its worktree | Put absolute `WT` paths in the brief; check `git status` in the main checkout after each turn | [dispatch-and-lanes.md](dispatch-and-lanes.md#plan-files-are-absent-in-worktrees) |
| Merging with a merge commit, or after the default branch moved | `git merge --ff-only`; if refused, rebase again, re-verify, retry | [commits-and-merges.md](commits-and-merges.md#merging-at-group-end) |

## Sources

- https://code.claude.com/docs/en/sub-agents
- https://code.claude.com/docs/en/permissions
- https://code.claude.com/docs/en/permission-modes
- https://code.claude.com/docs/en/worktrees

Verified against Claude Code 2.1.335 on 2026-12-03.
