---
name: plan-execute
description: Run an existing plan set as the coordinator - resume it, list the ready groups, dispatch groups to lane worktrees (branch track/worktree/[lane]) with sub-agent briefs, tick and verify tasks through the plan's gate, commit, merge each finished group, close waves with an integration build, keep the log and status tables current and recover lanes after a restart. Uses the plan's own scripts/plan.py. Use when asked to continue, resume or execute a plan set, dispatch the next ready groups, tick or verify a task, merge a finished group, close a wave or recover lanes. Not for creating or amending a plan; that belongs to the plan-create skill.
compatibility: Claude Code 2.1+; Python 3.10+ (plan.py and lane_guard.py, standard library only); git 2.5+ with worktrees.
metadata:
  content-current-to: "Claude Code 2.1.335 (2026-12)"
  plan-tool-version: "1.0.0"
  min-python: "3.10"
allowed-tools: Bash(python3 -I ${CLAUDE_SKILL_DIR}/scripts/lane_guard.py *)
---

# Run a plan set as coordinator

Drives a plan set written by the plan-create skill: it picks what is ready, dispatches lane agents into worktrees,
verifies their work itself, commits, ticks, merges and closes waves, and keeps the plan files true. `<plan-root>` is
`plans/<slug>/` under the project's `.claude` folder unless the project says otherwise; it is git-ignored. You never
implement a task yourself while sub-agents are available: you coordinate and read summaries. Load reference files on
demand; never load a whole folder.

## Requirements

- Python 3.10+ as `python3`, git 2.5+ (worktrees), and a plan set with its own `<plan-root>/scripts/plan.py`. Run it as
  `python3 -I`, by absolute path from the main checkout: the plan root is git-ignored, so lane worktrees do not hold it.
- `allowed-tools` pre-approves only the guard's `--selftest`. plan.py runs prompt for permission: a Bash rule's `*`
  matches any text, spaces included, so a mid-path wildcard would also approve unrelated `python3 -I` commands. To stop
  the prompts, the owner adds an exact rule to project settings: `Bash(python3 -I <absolute plan root>/scripts/plan.py *)`.
- Sub-agents, `SendMessage` and `AskUserQuestion` are optional. Without them follow step 12.
- When the plan-create skill is installed, use it to amend the plan (add or split a group, record an answer) and to
  refresh `scripts/plan.py` when `version` prints an older stamp than that skill's. Otherwise ask the owner.

## Workflow

`validate`, `ready`, `status`, `graph`, `tick`, `group` and `version` are plan.py subcommands, run in the form shown
under Scripts. Write the marks `~` and `!` quoted (`--mark '~'`): an unquoted `~` expands to the home folder.

1. **Resume.** Read `<plan-root>/README.md` (Resume steps), `01-execution-rules.md`, the tail of `log.md` and
   `PENDING.md` if present. Run `validate` and clear every error before anything else (`validate --write` for a stale
   table; any other error is a plan amendment: plan-create when installed, else the owner). Then `git status`, `git log
   --oneline -10`, `git fetch` when a remote exists (never pull or push), `git worktree list` and
   `git branch --list 'track/worktree*'`. Run `status`, then `ready`. A `[~]` with no live lane, or lane commits nobody
   ticked, means a lost lane: go to step 11.
2. **Project conventions win.** Read the project's instructions: gate command, commit style, push and deletion policy,
   forbidden words. The plan's `01-execution-rules.md` always wins over this skill; when the project and the plan
   disagree, follow the plan, tell the owner and log it.
3. **Dispatch.** `ready` orders by Wave and key and ignores user gates, `wip-groups` and open waves: list all picks with
   a large `--lanes`, then filter them:
   - Drop the tasks at or after each gate's due point (README `user-gates`, the `due before` target); earlier tasks of
     a gated group may still run.
   - Hold every pick whose Wave is above any open wave until that wave's integration build is green, even when
     `ready` offers it: `ready` checks only each group's own Needs.
   - Take the rest by Priority (core, adjacent, later), Wave, key: at most `lanes` of them, within `wip-groups`.

   A `coordinator` pick goes to a sub-agent working in the main checkout, one at a time (steps 5-7 still apply). You do
   inline only plan edits and merge-conflict resolution, and you still commit. For a lane pick:
   - Confirm `git branch --list track/worktree` prints nothing: a branch named exactly that blocks every lane.
   - Cut `track/worktree/<lane>` from the base (the merged default branch tip, or the Needs merge point), with its
     worktree at `worktrees/<lane>` under the project's `.claude` folder; run `group Gnnn --base <sha>`. If the main
     checkout is not on the default branch, never switch it: ask. Cutting details:
     [dispatch-and-lanes.md](references/dispatch-and-lanes.md#cutting-a-lane).
   - Re-verify the task's premises (paths, names, versions) against the live lane tree; correct a stale premise in the
     plan with the date. Then send the dispatch brief wrapping `<plan-root>/briefs/lane-brief.md`.
   - As soon as the agent id is known run `tick Gnnn.i --mark '~' --agent <id>`. One task per group is in flight and at
     most 3 agents run in parallel, each spawned with the Agent tool's `model` set per the model rule below.
4. **Collect.** The lane writes its report inside its own worktree, `<WT>/.lane-reports/<key>.md` (untracked,
   git-excluded), and returns at most 60 lines. A lane's write under a `.claude` plan root is a protected-path write
   that prompts or is denied, so you `mv` the report into `<plan-root>/reports/`; alternatives are in
   [dispatch-and-lanes.md](references/dispatch-and-lanes.md#lane-reports-and-the-protected-plan-root). Read only the
   summary, then audit `git status` and `git log` in the lane worktree and the main checkout, and the branch list:
   sub-agents have committed or pushed unasked. Never read a transcript.
5. **Verify.** Re-run the task's Verify yourself in the lane worktree through the plan's gate (01-execution-rules "Gate
   and verification"), one build or test at a time. Never trust a lane's "all pass". The task stays `[~]` until Verify
   actually ran. A red result is re-run alone: green alone is a flake to log, red alone is real.
6. **Commit.** One Conventional Commit per task, staged by explicit path in the lane worktree, `git diff --staged`
   reviewed first. No plan paths, keys or ids in a message or committed file, never `git add -A`.
7. **Tick.** `tick Gnnn.i --mark x --result "<evidence and commit sha>"`. A failed Verify goes back to the lane
   (`SendMessage`) and stays `[~]`. A blocker is `--mark '!' --result "<trigger>"`, then `validate` and re-chain `Deps`.
8. **Merge at group end.** When every task is `[x]`: rebase the lane on the base, re-run the last Verify and the gate,
   then `git merge --ff-only` in the main checkout. Run `group Gnnn --status done:<sha>`, remove the lane worktree and
   branch (ask the owner first when deletion is policy-gated), rebase the other live lanes forward and update their
   `group --base`. Merge one group at a time, smallest first. Never push.
9. **Close the wave.** When every group of the wave is done, run the gate on the integrated default branch before any
   pick of a higher Wave starts, whether or not `ready` offers it; failures become coordinator-group tasks. Then
   `validate --write`, read `status` (enforce the WIP warnings) and append a `log.md` entry: date, what merged (shas),
   gate result, deviations, agent ids.
10. **Blocked work and user-away.** A STOP marker, an `Owner: user` task or a `User gate` is never self-resolved. With
    the owner present batch questions into AskUserQuestion (at most 4 per call, recommended option first); away, park
    each in `PENDING.md` with the recommended default, apply it only when reversible and record an `AS<n>`, and carry on
    with other ready work. A denied command stays denied: a chat approval does not lift it. Never push without the
    owner's word.
11. **Recover after a restart.** Read agent ids from the `Result: dispatched ... agent <id>` lines. In the same session
    resume a lane with `SendMessage`; otherwise read `reports/<key>.md` (or the lane's `.lane-reports/<key>.md` if it
    was never moved) and the lane worktree diff, audit, and re-dispatch from the diff. Details:
    [resume-and-recovery.md](references/resume-and-recovery.md).
12. **Fallback.** Without sub-agent or ask-user capability (for example when running as a sub-agent), work the lane
    inline in its worktree, take the recommended defaults and record each as an `AS<n>`; every other rule still holds.
    An installed `lane_guard.py` hook blocks such a coordinator from commits: see
    [lane-hard-limits.md](references/lane-hard-limits.md#installing-the-hook).
13. **Load only what the task needs** from the routing table.

## Always-on rules (defaults; the project overrides them)

- You are the only plan editor and the only one who commits, ticks, merges or deletes. Never hand-edit generated README
  tables, `Result:`, marks, `Status`, `Commit` or `Base`: use `tick`, `group` and `validate --write`.
- Run builds and tests only through the plan's gate, one at a time. Stop background runs by recorded PID, never by name
  pattern. A filter alone does not keep container-bound tests away: they run only in a window the owner opens.
- Sub-agents (lanes, research, summaries, reviews, coordinator-group tasks) run on the `sonnet` alias, or `haiku` for
  mechanical sweeps; never `opus` or `fable`. Set `model` on every Agent call: it outranks the agent definition and the
  session's model. Never delegate through a fork: it runs on the parent's model. When a stronger judgement is needed,
  consult the advisor when the session has one, or the owner.
- Keep unverified work small: at most `wip-groups` groups hold a `[~]`; verify or re-queue one older than `wip-age-days`.
- Never delete with `rm -rf`; queue cleanup for the owner. Never name a branch exactly `track/worktree`.
- Committed content stands alone: no plan ids or paths, no local-only or out-of-repo paths; cite earlier commits by
  SHA. Append to `log.md` after every working session.

## Routing (`references/`)

| Load when the task involves | File |
|---|---|
| The loop step by step, checklists per step, closing a finished plan, when a session ends | [coordinator-loop.md](references/coordinator-loop.md) |
| Worktrees, `track/worktree/<lane>`, stacked lanes, Base SHA, lane cap, absent plan files | [dispatch-and-lanes.md](references/dispatch-and-lanes.md) |
| The gate, strict or relaxed start, WIP limit, wave-close build, flaky triage, `[~]` rules | [verification-and-gates.md](references/verification-and-gates.md) |
| Per-task commits, staging, rebase-forward, shared files, ff-only merges, no push | [commits-and-merges.md](references/commits-and-merges.md) |
| Agent ids, `SendMessage`, transcripts, `reports/`, re-dispatch | [resume-and-recovery.md](references/resume-and-recovery.md) |
| STOP markers, `[!]` with Trigger, `PENDING.md`, batching questions, owner-only actions | [escalation-and-user-away.md](references/escalation-and-user-away.md) |
| A custom lane sub-agent, `disallowedTools`, `maxTurns`, the `lane_guard.py` hook | [lane-hard-limits.md](references/lane-hard-limits.md) |
| Lane count, stacked or independent, relaxed opt-in, closing a wave early, when to ask | [decision-guides.md](references/decision-guides.md) |
| A run that misbehaves; common mistakes and their fixes | [pitfalls.md](references/pitfalls.md) |
| Renamed tools and changed behaviour, what not to generate | [deprecations.md](references/deprecations.md) |

## Templates (`assets/templates/`)

Copy, drop `.template`, fill the `<placeholders>`. The standing lane brief is the plan's own `briefs/lane-brief.md`.

| Template | Purpose |
|---|---|
| [dispatch-brief.template](assets/templates/dispatch-brief.template) | Per-dispatch message wrapping the lane brief: keys, lane, worktree, base, gate, report |
| [PENDING.md.template](assets/templates/PENDING.md.template) | Questions parked while the owner is away, with recommended defaults |
| [plan-lane.agent.md.template](assets/templates/plan-lane.agent.md.template) | Optional custom lane sub-agent: `tools`, `disallowedTools`, `maxTurns`, guard hook |
| [settings-hook.json.template](assets/templates/settings-hook.json.template) | PreToolUse registration for `lane_guard.py`; merge into project settings (JSON has no comments) |

`settings-hook.json.template`: copy `scripts/lane_guard.py` into a hooks folder of the project first, replace
`<hooks-folder>` in the command with that folder, and merge the `hooks` object into the project's settings file. It
then blocks every sub-agent's git mutations in any repository; add `--lanes-only` to limit it to lane worktrees. Both
installs change project settings: do them only with the owner's approval.

## Worked examples

**1. "Resume the export plan and dispatch whatever is ready"**
Expected: read README, rules and log tail; `validate` is clean; git and worktree state match the plan; `ready` lists two
groups on different lanes. For each: no `track/worktree` branch exists, cut the lane from the default branch, record
`group --base`, brief with the dispatch template, tick `[~]` with the agent id, then wait for summaries.

```text
python3 -I <plan-root>/scripts/plan.py ready --root <plan-root>
python3 -I <plan-root>/scripts/plan.py group Gnnn --base <sha> --root <plan-root>
python3 -I <plan-root>/scripts/plan.py tick Gnnn.i --mark '~' --agent <id> --root <plan-root>
```

**2. "Lane A is finished: verify it, commit, merge and close the wave"**
Expected: read only the summary, move the lane's report into `reports/`, audit git, re-run each Verify through the gate,
commit per task by explicit path, tick `x` with evidence, rebase, ff-only merge, `group --status done:<sha>`, remove the
lane, rebase the other lane forward.
When the wave's last group merged: run the gate on the default branch, `validate --write`, log the wave.

```text
python3 -I <plan-root>/scripts/plan.py tick Gnnn.i --mark x --result "gate green; commit <sha>" --root <plan-root>
python3 -I <plan-root>/scripts/plan.py group Gnnn --status done:<sha> --root <plan-root>
python3 -I <plan-root>/scripts/plan.py validate --write --root <plan-root>
```

**3. "The session restarted and I do not know where the lanes are"**
Expected: `validate`, `status`, `git worktree list`, branch list. For each `[~]`, read its dispatch Result line for the
agent id, try `SendMessage`; if that fails read the report (`reports/` or the lane's `.lane-reports/`) and diff the lane
worktree, audit for unasked commits,
then re-dispatch from the diff or re-queue with `tick Gnnn.i --mark open`. Log the recovery.

```text
python3 -I <plan-root>/scripts/plan.py status --root <plan-root>
python3 -I <plan-root>/scripts/plan.py tick Gnnn.i --mark open --result "re-queued after restart" --root <plan-root>
```

## Scripts

Invoke every plan command as `python3 -I <plan-root>/scripts/plan.py <sub> --root <plan-root> …`; `version` takes no
`--root`. Flags and check codes: load the plan-create skill when installed, else `plan.py <sub> --help`.

```text
python3 -I <plan-root>/scripts/plan.py ready --root <plan-root> --lanes 99
python3 -I <plan-root>/scripts/plan.py graph --root <plan-root>
python3 -I <plan-root>/scripts/plan.py validate --root <plan-root>
python3 -I <plan-root>/scripts/plan.py version
```

| Script | Purpose | Writes? |
|---|---|---|
| `plan.py validate` | Check the plan; `--write` regenerates README tables; `--strict`; `--fixture` | With `--write` |
| `plan.py ready` | Dispatchable tasks, `Gnnn.i  lane  branch  base  - summary`, capped by `--lanes` | No |
| `plan.py status` / `graph` | Dashboard, open questions, WIP warnings / waves and critical path | No |
| `plan.py tick` | Set a mark (`x`, `~`, `!`, `-`, `open`), add `Result:` lines, refresh README | Yes |
| `plan.py group` | Set a group's `Status` and `Commit`, or its `Base`; refresh README | Yes |
| `lane_guard.py` | Optional PreToolUse hook blocking sub-agent git mutations (exit 2); `--any-caller`, `--lanes-only` | No |

Self-check the guard with `python3 -I ${CLAUDE_SKILL_DIR}/scripts/lane_guard.py --selftest`; it prints
`selftest: N passed`. Details: [lane-hard-limits.md](references/lane-hard-limits.md).
