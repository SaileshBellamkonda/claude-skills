# Coordinator loop

The plan-execute loop one step at a time: what to read, run and check at resume, dispatch, collect, verify, commit,
tick, merge, wave close, plan close and session end, and which tool answers which question so the coordinator's context stays small.

Applies to: Claude Code 2.1+ plan sets (plan.py 1.0.0)

## Contents

- [The loop at a glance](#the-loop-at-a-glance)
- [Resume checklist](#resume-checklist)
- [Dispatch checklist](#dispatch-checklist)
- [Collect checklist](#collect-checklist)
- [Verify and commit checklist](#verify-and-commit-checklist)
- [Tick checklist](#tick-checklist)
- [Group-end checklist](#group-end-checklist)
- [Wave-close checklist](#wave-close-checklist)
- [Plan-close checklist](#plan-close-checklist)
- [Session-end checklist](#session-end-checklist)
- [Loop performance notes](#loop-performance-notes)
- [Sources](#sources)

## The loop at a glance

| Step | Question it answers | Output you keep |
|---|---|---|
| Resume | Is the plan valid, and does git agree with it? | Clean `validate`, a list of live lanes |
| Dispatch | What starts now, on which lane, from which base? | `Base:` recorded, `[~]` with an agent id |
| Collect | What did the lane do? | The capped summary; the report moved into `reports/` |
| Verify | Does the work actually pass? | Gate output you ran yourself |
| Commit | What is the change, per task? | One commit per task |
| Tick | Is the task done in the plan? | `[x]` with evidence in a `Result:` line |
| Merge | Is the group on the default branch? | `Status: done`, `Commit: <sha>` |
| Close wave | Do the groups compose? | A green integration build and a log entry |

You are the only plan editor: lane agents read plan files and write only their report, so no two writers touch one plan
file. Run the loop per ready task, not per plan: several lanes are at different steps at once. `ready` says what starts,
`status` what is open, `graph` what is critical; none of them needs a group file open.

## Resume checklist

1. Read the plan README's Resume steps and Start prompt, `01-execution-rules.md` and the last log entries. The rules
   file is the contract for this plan: gate, commit style, push policy, start rule, config keys.
2. `validate`: errors are zero before anything else. A stale README table (R) is fixed by `validate --write`; any other
   code is a plan amendment (plan-create when installed, otherwise ask the owner), except the re-chain after a `[!]`.
3. `git status`, `git log --oneline -10`, `git fetch` if a remote exists (read-only), `git worktree list`,
   `git branch --list 'track/worktree*'`. Compare with the plan: every `[~]` has a lane worktree whose branch carries its
   work, and every lane worktree has a `[~]`.
4. Read `PENDING.md` if it exists: answered items become decisions through the plan-create skill when installed, or
   by the owner.
5. `status`, then `ready`. Check `version` against the stamp of the plan-create skill when it is installed.
6. Anything inconsistent (a `[~]` with no lane, a lane with unticked commits, a dirty main checkout) is recovery work,
   handled before new dispatches: see [resume-and-recovery.md](resume-and-recovery.md).

## Dispatch checklist

1. Filter the picks from `ready` (it ignores gates, WIP and open waves): drop tasks at or after an unanswered gate's due
   point; hold every pick whose Wave is above an open wave until its integration build is green. Then choose by Priority
   (core, adjacent, later), Wave, key. Stop at the `lanes` config key and at the WIP limit
   ([verification-and-gates.md](verification-and-gates.md#the-wip-limit)).
2. A pick on `coordinator` goes to a sub-agent working in the main checkout, one at a time; it still goes through
   Verify, commit and tick. You do inline only plan edits and merge-conflict resolution.
3. For a lane pick follow [dispatch-and-lanes.md](dispatch-and-lanes.md#cutting-a-lane): branch check, base, worktree,
   `group --base`, premises re-verified, brief, `tick --mark '~' --agent <id>`.
4. Spawn lane agents in one message when several are ready, each with `model: sonnet` (or `haiku` for a mechanical
   task), never `opus` or `fable`; when you need a stronger judgement, consult the advisor or the owner instead. Give
   each its own worktree path, report path (`<WT>/.lane-reports/<key>.md`) and gate command; nothing else about the plan.
5. Record anything you corrected (a stale premise, a changed path) in the plan with the date.

## Collect checklist

1. Read the agent's returned summary only. `mv <WT>/.lane-reports/<key>.md <PLAN>/reports/<key>.md` (a lane's write under
   a `.claude` plan root is a protected-path write), then open the report by heading for the one part you need.
2. Audit: `git status --short` and `git log --oneline <base>..HEAD` in the lane worktree, `git status --short` in the main
   checkout, `git branch -vv`, `git stash list`. Only files inside the task's `Paths` may have changed; no commit, push,
   stash or branch may exist unasked.
3. A `STOP:` line or open question is escalated, not answered: [escalation-and-user-away.md](escalation-and-user-away.md).
4. If the lane exited without a report (none in `.lane-reports/` either), treat the task as unfinished and use the
   recovery steps.

## Verify and commit checklist

1. In the lane worktree run each Verify item of the task exactly as written, through the plan's gate. `manual:` items
   need your own check or the owner's.
2. Compare the result with `→ expect:`. A mismatch sends the task back to the lane with the failing output, still `[~]`.
3. Commit per task: stage explicit paths, read `git diff --staged`, write the Conventional Commit in the project's style
   with no plan reference. Edits to build files, shared files and docs get their own small commit.
4. Record the commit sha: it goes into the `Result:` line.

## Tick checklist

1. `tick Gnnn.i --mark x --result "<what ran, outcome, commit sha>"`. The tool refuses an out-of-order tick; do not work
   around it.
2. A result is evidence, not narrative: the Verify commands that ran and their outcome, one line.
3. The next task of the group becomes ready only after this tick; dispatch it or continue the same lane.

## Group-end checklist

1. Every task `[x]` or `[-]`, the lane branch clean, nothing unticked.
2. Rebase on the base, re-run the group's last Verify and the gate, merge fast-forward only, record
   `group --status done:<sha>`, remove the lane, rebase the other live lanes forward:
   [commits-and-merges.md](commits-and-merges.md).

## Wave-close checklist

1. Every group of the wave is `done`. Run the gate on the integrated default branch.
2. Red: file coordinator-group tasks (through the plan-create skill when installed, otherwise ask the owner to amend),
   fix first, re-run. Green: `validate --write`, `status` for WIP warnings, log entry.
3. Only then dispatch picks of a higher Wave, even those `ready` already lists.

## Plan-close checklist

After the last wave closes:

1. `status` shows every group `done` or dropped and `validate` is clean; the last log entry records the final gate
   result and the merged shas.
2. A built-in plan-mode file that this plan set grew out of is now a duplicate of it. Offer to delete it; delete only
   with the owner's word, because it sits in a folder the harness manages (its location is a setting, so do not
   assume one).
3. The plan set itself stays until its tracker marks every group done; after that, retiring or archiving it is the
   owner's call. Never copy its content back into a plan-mode file or into the repository.
4. No lane worktree or `track/worktree/<lane>` branch is left; queue any cleanup the harness denied for the owner.

## Session-end checklist

1. No unverified `[~]` older than `wip-age-days`; if work is mid-flight, note in the log which lanes are live and which
   agent ids hold them.
2. Append a `log.md` entry headed `## YYYY-MM-DD — <summary>`: shas merged, gate results, decisions applied, anything
   parked in `PENDING.md`, live lanes with their agent ids.
3. `validate --write` is clean; `git status` in the main checkout shows no stray file; nothing was pushed.
4. Tell the owner what is parked and what needs their word.

## Loop performance notes

- **Ask the tool, not the files.** `ready`, `status` and `graph` answer routine questions; open a group file only for the
  task you are briefing.
- **Summaries in, files out.** A 60-line cap on lane replies keeps a long run inside the context window; the report file
  keeps the detail across a restart.
- **Write down early.** The log entry, the `Result:` evidence and the recorded `Base:` are the memory of the run; a
  restart loses only what was never written.

## Sources

- https://code.claude.com/docs/en/sub-agents
- https://code.claude.com/docs/en/worktrees

Verified against Claude Code 2.1.335 on 2026-12-03.
