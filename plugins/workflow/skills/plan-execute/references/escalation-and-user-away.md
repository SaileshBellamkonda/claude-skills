# Escalation and user-away

What the coordinator does when work needs a decision it may not make: STOP markers from lanes, blocking a task with a
Trigger, user gates and owner tasks, parking questions in `PENDING.md`, batching questions, provisional defaults, and the
actions only the owner may take.

Applies to: Claude Code 2.1+ plan sets (plan.py 1.0.0)

## Contents

- [What must be escalated](#what-must-be-escalated)
- [STOP markers from lanes](#stop-markers-from-lanes)
- [Blocking a task](#blocking-a-task)
- [User gates and owner tasks](#user-gates-and-owner-tasks)
- [When the owner is present](#when-the-owner-is-present)
- [When the owner is away](#when-the-owner-is-away)
- [Provisional defaults](#provisional-defaults)
- [Owner-only actions](#owner-only-actions)
- [Denied commands](#denied-commands)
- [Escalation performance notes](#escalation-performance-notes)
- [Sources](#sources)

## What must be escalated

A design fork the plan does not settle, a contradiction with a recorded decision, a task that cannot be done as written, a
`User gate`, a task with `Owner: user`, any action in the owner-only list below, and anything a lane marked `STOP:`. The
coordinator does not choose for the owner; it asks (present) or parks (away) and keeps working on what does not depend on
the answer.

## STOP markers from lanes

A lane that meets a fork writes a line starting `STOP:` (the question, the options, its recommendation) in its report and
moves to the next independent task; it never picks silently. In the returned summary look for `STOP:` and for the report's
open concerns. For each: decide whether the plan or a recorded decision already answers it (then restate the answer and
re-dispatch); otherwise escalate. Never let a lane's recommendation stand as a decision without the owner's word unless
the user-away policy below applies and the default is reversible.

## Blocking a task

`tick Gnnn.i --mark '!' --result "<what unblocks it>"` marks the task `[!]` and inserts the text as a `Trigger:` line. A
blocked task is skipped by the chain and by `ready`. Consequences to handle:

- When the task sits mid-chain, `tick` prints a note that the Deps chain around it changed. Run `validate`, then re-chain:
  the next live task's `Deps` must name the nearest earlier non-blocked task. That edit to a `Deps` line is a plan edit;
  you make it (it is the one hand edit besides the log and decisions), then `validate --write` again.
- If every open task in the group is blocked the group becomes `blocked` and drops out of `ready`; the README dashboard
  shows it.
- Unblocking later: `tick Gnnn.i --mark open`, restore the chain, `validate --write`.
- Dropping needs the owner's word: `tick Gnnn.i --mark - --result "<why>"` writes `Dropped:`. Quote `-` and `'!'` in the
  shell.

## User gates and owner tasks

A group header `User gate:` reads like `1 decision, Gnnn.i, default <x>, due before Gnnn`: the owner owes an answer before
the named task or group. `ready` does not read it, so check the README `user-gates` table and each group's header before
dispatching, and treat the gate as closed until the answer is recorded: drop the tasks at or after the gate's due point
(the `due before` target), and let earlier tasks of that group run. A task with `Owner: user` is skipped by `ready`
and is never self-resolved or done by an agent. Record the owner's answer as a new decision entry (plan-create when
installed, otherwise append it to `decisions.md` yourself with the next free `D<n>`), update the dependent tasks, then
dispatch.

## When the owner is present

Batch what you cannot settle into one AskUserQuestion call, at most 4 questions per call, the recommended option first with
the reason in its label. Ask only what research, the plan and the code could not answer. Record each answer in
`decisions.md` the same session. A sub-agent cannot ask the user: AskUserQuestion is removed from every sub-agent, so a
lane writes questions into its report and you ask.

## When the owner is away

Never block on a question. For each one:

1. Park it in `PENDING.md` (copy the template): date, the task key, the question, the options, the recommended default and
   whether the default is reversible.
2. Apply the recommended default provisionally only if it is reversible and no user gate or owner task depends on it.
3. Skip tasks that depend on an unanswered gate or have `Owner: user`; continue with other ready tasks.
4. On the owner's return, walk `PENDING.md` first. Record each answer as a decision, remove the entry (or mark it answered)
   and revisit anything built on a provisional default.

## Provisional defaults

A default you applied is recorded as an assumption in `decisions.md`: `- **AS<n>** - <statement>. Default: <x>. Validate
by: <task key>. Break trigger: <y>.`, with the next free number (ids are never reused). The validate-by task is where the
default gets checked or replaced. A default that is not reversible is not applied: park it and skip the work.

## Owner-only actions

Only the owner decides or does these, every time, in the current session: pushing or publishing; merging into a branch
other people use; answering a user gate or an owner task; opening an integration window for container-bound or heavy tests;
approving settings changes (the guard hook, a custom sub-agent, permission rules); rewriting history already committed;
choosing relaxed start; dropping a task or group; deleting anything when deletion is policy-gated.

## Denied commands

A command the permission system denies stays denied. An approval given in chat does not lift a deny rule or classifier
refusal: deny rules are checked first and win over allow rules and hooks. Ask the owner to add a settings rule or to run
the command, and queue the work for them (for example folder cleanup when `rm -rf` is denied). Do not route the denied action
through a sub-agent or another session: that bypasses the owner's decision.

## Escalation performance notes

- **Batch.** One call with up to four questions costs the owner one interruption instead of four.
- **Park early, apply late.** A parked question with a recommendation lets the run continue and the owner answer at their
  pace; apply a default only when undoing it is cheap.
- **Questions carry evidence.** State what you checked, so the owner answers instead of researching.

## Sources

- https://code.claude.com/docs/en/sub-agents
- https://code.claude.com/docs/en/permissions

Verified against Claude Code 2.1.335 on 2026-12-03.
