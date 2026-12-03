# Resume and recovery

How to pick a plan run back up after a restart, a crash or a lost lane: what survives, finding agent ids, resuming a lane
agent with SendMessage, falling back to reports and the lane diff, and re-dispatching.

Applies to: Claude Code 2.1+ plan sets (plan.py 1.0.0)

## Contents

- [What survives a restart](#what-survives-a-restart)
- [Finding agent ids](#finding-agent-ids)
- [Resuming a lane agent](#resuming-a-lane-agent)
- [When resume is not possible](#when-resume-is-not-possible)
- [Recovery procedure](#recovery-procedure)
- [Re-dispatching from a diff](#re-dispatching-from-a-diff)
- [Recovery performance notes](#recovery-performance-notes)
- [Sources](#sources)

## What survives a restart

| Thing | Survives? | Where to look |
|---|---|---|
| Plan files, `log.md`, `Result:` lines, `Base:`, `PENDING.md` | Yes (files) | The plan root |
| Lane worktrees, branches, uncommitted edits | Yes (git) | `git worktree list`, `git status` in each |
| Lane reports | Yes if the lane wrote them | `reports/<key>.md`; before the coordinator moved it, `.lane-reports/<key>.md` in the lane worktree |
| Sub-agent transcripts | Within their session, 30 days by default | The session's `subagents` folder under the user's `.claude` project data |
| A sub-agent's returned summary | No, unless you wrote it down | Chat only: ticks and log entries are your memory |
| Background runs (builds, tests) | Not reliably | Check for stray processes by recorded PID |

Claude Code stores each sub-agent's transcript at `subagents/agent-<agentId>.jsonl` in its session folder, with a name map
`agent-<agentId>.meta.json`, and deletes transcripts after `cleanupPeriodDays` (30 by default). The docs describe resuming a
sub-agent after restarting Claude Code by resuming the same session; they do not document resuming one in a different
session, so treat a fresh session as unable to resume and plan the fallback.

## Finding agent ids

`tick Gnnn.i --mark '~' --agent <id>` writes `Result: dispatched <date> agent <id>` under the task, so the id of every
in-flight lane agent is in the group file. Read it with `grep -n 'dispatched' <group file>` or `status` plus the group
file for the one task. A name may not survive a restart (before Claude Code 2.1.299 no name did): use the agent id. An
agent you stopped yourself does not resume automatically.

## Resuming a lane agent

In the same session, or in a resumed session of the same project:

1. `SendMessage` with `to` set to the agent id and a message saying what you need: finish the task, report where it
   stopped, or fix a failed Verify with the output pasted in. The agent keeps its full conversation history.
2. Wait for its summary; then audit git in the lane (the same audit as any turn) and continue at Verify.
3. A resumed agent counts toward the parallel cap of three.

When the agent's context is no longer relevant (the task changed, the diff is large, the agent went off track), a fresh
brief is cheaper than a resume.

## When resume is not possible

New session, expired transcript, an id that does not resolve, or a lane that exited without a report:

1. Read the task's group-file block and its report if it exists: the lane's `<WT>/.lane-reports/<key>.md` first (it
   survives a crash until moved), then `reports/<key>.md` in the plan root.
2. Read the lane worktree: `git status --short`, `git log --oneline <base>..HEAD`, `git diff <base>` for committed and
   uncommitted work, where `<base>` is the group's recorded `Base:`.
3. Decide per task: the diff already satisfies it (run Verify, then commit and tick); partly done (re-dispatch from the
   diff); useless (reset the lane to the base with the owner's word if it holds commits, and re-dispatch fresh).

## Recovery procedure

1. `validate`, `status`, `git worktree list`, `git branch --list 'track/worktree*'`, `git status` in the main checkout.
2. Build a table per `[~]` task: group, lane, agent id, report present, diff present, unasked commits. Add lanes with no
   `[~]` (work nobody recorded) and `[~]` with no lane.
3. Audit every lane for unasked commits, pushes, stashes and stray branches before trusting any of it.
4. Resume or re-dispatch per task as above; keep at most `lanes` agents live and the WIP limit.
5. For a task you cannot place, set `tick Gnnn.i --mark open --result "re-queued after restart: <why>"` so the plan says
   the truth; `ready` offers it again.
6. Append a `log.md` entry: what was lost, what was recovered, which agent ids are now live.

## Re-dispatching from a diff

Brief a fresh agent with the dispatch template plus three lines: the lane already contains partial work (name the diff
range), keep what the task's Verify supports and fix the rest, and do not discard committed work. Re-verify the task's
premises first: the tree moved while the lane was dormant. Tick `~ --agent <new id>` (the earlier dispatch line stays as
history).

## Recovery performance notes

- **Reports and Result lines are the cheap path.** A restart that finds a report per finished task costs one read each.
- **Do not read transcripts** to learn what an agent did: read the diff and the report; a transcript costs the window you
  are trying to protect.
- **Write the id at dispatch.** A missing id means a re-dispatch instead of a resume.

## Sources

- https://code.claude.com/docs/en/sub-agents
- https://code.claude.com/docs/en/tools-reference

Verified against Claude Code 2.1.335 on 2026-12-03.
