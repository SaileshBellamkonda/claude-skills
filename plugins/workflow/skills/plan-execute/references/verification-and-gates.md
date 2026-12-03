# Verification and gates

What "verified" means in a plan run: the project's gate, running each Verify yourself, when a task may leave `[~]`,
strict and relaxed start, the WIP limit, the wave-close integration build, and how to triage a failure that may be a flake.

Applies to: Claude Code 2.1+ plan sets (plan.py 1.0.0)

## Contents

- [The gate](#the-gate)
- [Running a Verify](#running-a-verify)
- [Leaving the in-progress mark](#leaving-the-in-progress-mark)
- [Flaky-test triage](#flaky-test-triage)
- [Strict and relaxed start](#strict-and-relaxed-start)
- [The WIP limit](#the-wip-limit)
- [The wave-close integration build](#the-wave-close-integration-build)
- [Gate and verification performance notes](#gate-and-verification-performance-notes)
- [Sources](#sources)

## The gate

The gate is the project's own single entry point for building and testing, named in the plan's `01-execution-rules.md`
under "Gate and verification" (a script, a make target, a build command). It is not something this skill defines.

- Use the command the plan names, exactly as written. If the plan names none, stop and ask: do not invent a build command
  or let lanes invent their own. When the plan-create skill is installed, its rules catalog describes how the gate is
  recorded.
- Run builds and tests one at a time, machine-wide. Two heavy builds at once oversubscribe the machine and produce
  failures that are not real. Parallel lanes mean parallel work, not parallel builds.
- Tests that need containers, network services or another heavy fixture run only in a window the owner opens; the plan
  says how the gate refuses them. A name or category filter alone is not a guarantee they stay out: confirm the gate
  excludes them, and never start them yourself to "just check".
- The coordinator runs the gate; lane agents run it only for their own checks and list anything they could not run as a
  copy-pasteable command.
- A background build or test is recorded with its PID when started and stopped by that PID only. Never stop runs by a
  name pattern: it can kill the wrong process, the coordinator's own shell included.

## Running a Verify

Each Verify item is a backticked command followed by `→ expect: <outcome>`, or a `manual:` line.

1. Run the command exactly as written, in the lane worktree for lane work, through the gate when it is a build or test.
2. Compare the real output with the expectation: exit code, counts, a string. "Looks fine" is not a result.
3. `manual:` items are checked by you where you can (read the output, open the file) and otherwise handed to the owner
   as a question in `PENDING.md` or an AskUserQuestion; the task stays open until they are answered. `status` counts
   manual items so none is forgotten.
4. A lane report's "all pass" is a claim, not evidence. Re-run, always.

## Leaving the in-progress mark

- `[~]` means dispatched or coded but unverified. It stays until the task's Verify actually ran and held: a report, a
  clean diff or a green lane build elsewhere do not count.
- `tick Gnnn.i --mark x --result "<evidence>"` is the only way to `[x]`, and the evidence names what ran and the outcome.
- `tick --mark '~'` on a task that is already `[~]` succeeds and appends a second dispatch line; use it only for a real
  re-dispatch. Reopening a task of a `done` group (`--mark open`) resets that group's `Commit` to `—`.
- A failed Verify keeps the task `[~]` and goes back to the lane with the output. Repeated failure, or a problem the plan
  cannot answer, becomes `--mark '!'` with a Trigger (see [escalation-and-user-away.md](escalation-and-user-away.md)).
- Never tick `[x]` from a list of "passing" tasks in a report; tick each key from its own verified Verify.

## Flaky-test triage

A red result is not yet a verdict. Re-run the failing test or command alone, with no other build or test running.

| Alone | Meaning | Action |
|---|---|---|
| Green | A flake or an ordering or load effect | Log it (key, test name, both outcomes) and continue; two flakes of one test open a coordinator task |
| Red | A real failure | Send it back to the lane with the output; the task stays `[~]` |

Never loosen an expectation, skip a test or widen a filter to get green. Never retry in a loop: one clean re-run decides.

## Strict and relaxed start

| Rule | A dependent group may start when | Merge | Use |
|---|---|---|---|
| `strict` (default) | every Needs group is `done` or `dropped` | at `[x]` | Default: no unverified work becomes a foundation |
| `relaxed` | no Needs group holds an unstarted `[ ]` task, so a `[~]` closing key counts as satisfied | only at `[x]` | Opt-in recorded as a `P<n>` in the plan, when waiting costs more than rework |

`ready` applies the `start-rule` config key. Under `relaxed` the dependent group builds on code that may still fail
Verify, so pair it with a low `wip-groups`, a short `wip-age-days`, stacked lanes of one level at most, and the wave-close
build. If the Needs group's work changes after the dependent started, rebase the dependent at once. Editing `start-rule`
changes the README `Next` column: run `validate --write` afterwards or `validate` reports a stale table.

## The WIP limit

The plan-config keys `wip-groups` (default 3) and `wip-age-days` (default 7) bound unverified work. `status` and
`validate` print a W warning when more groups than `wip-groups` hold a `[~]`, or when a `[~]` is older than
`wip-age-days` counted from its dispatch Result date. `ready` does not enforce either: you do, by not dispatching past the
limit and by verifying or re-queueing a stale `[~]` (`tick --mark open`, or `--mark '~'` after re-dispatch). Close out
verification before dispatching more; a pile of unverified lanes is the usual way a plan run goes wrong.

## The wave-close integration build

When every group of a wave is `done`, run the plan's full gate on the integrated default branch before any group of the
next wave starts. Per-group verification proves a group; only the integrated build proves that groups compose. `ready`
does not know a wave is open: it checks only each group's own Needs, so hold every pick whose Wave is above any open
wave until this build is green, even when `ready` offers it.

1. Run the gate on the default branch tip (the main checkout), not on a lane.
2. Red: the failures become coordinator-group tasks, fixed and verified first (amend the plan through the plan-create
   skill when installed, otherwise ask the owner); then re-run.
3. Green: `validate --write`, read `status` and clear WIP warnings, append the log entry with the date, the shas merged and
   the gate result. Then dispatch the next wave. Closing a wave early is a decision: see
   [decision-guides.md](decision-guides.md#closing-a-wave-early).

## Gate and verification performance notes

- **One clean re-run beats a loop.** Triage a red result once; do not spend a session re-running.
- **Run the narrow Verify first,** then the gate on the whole lane: failures in the narrow command are cheaper to read.
- **Evidence in the `Result:` line** saves re-running after a restart: the next coordinator reads it instead of repeating
  the work.

## Sources

- https://code.claude.com/docs/en/permissions
- https://code.claude.com/docs/en/sub-agents

Verified against Claude Code 2.1.335 on 2026-12-03.
