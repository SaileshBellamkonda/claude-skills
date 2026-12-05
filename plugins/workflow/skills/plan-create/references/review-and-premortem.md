# Review and pre-mortem

How to get an independent review of a finished plan set, the checklist the reviewer uses, and the pre-mortem that
proposes the text of each group's Risk and Rollback fields.

Applies to: Claude Code 2.1+ plan sets (plan.py 1.0.0)

## Contents

- [The independent reviewer](#the-independent-reviewer)
- [Review checklist](#review-checklist)
- [Triage of findings](#triage-of-findings)
- [The pre-mortem](#the-pre-mortem)
- [Risk and Rollback fields](#risk-and-rollback-fields)
- [Review performance notes](#review-performance-notes)
- [Sources](#sources)

## The independent reviewer

Run the reviewer after the validator reports `errors: 0`, so no tokens go on findings a tool already reports.

- **Fresh context.** A new sub-agent, never the writer or an agent that saw the writers' reasoning. Its value is that it
  reads the plan as a stranger does; a reviewer who remembers why a choice was made will not question it.
- **Read-only.** It may read the plan root and the repository and run read-only commands; it writes nothing except its
  own findings file, `review-<YYYY-MM-DD>.md`, in the scratch folder the brief names (outside the project's `.claude`
  folder, a protected path); you move it to `reports/`. Say "no git mutations, no edits to the plan" in the brief and
  audit afterwards (see [subagent-orchestration.md](subagent-orchestration.md#audit-after-every-run)).
- **Skips style.** Formatting, wording taste and Markdown layout belong to the validator and the project's formatter. It
  reviews substance: will this plan, run as written, produce the requirements?
- **Findings capped.** At most 25, ranked by severity, each with a location (`file:line` or a task key), what is wrong,
  why it matters and a suggested fix. It returns a summary of at most 40 lines and writes the full list to its findings
  file; once moved, `reports/review-<YYYY-MM-DD>.md` sits inside the ignored plan root.
- **Right model.** The reviewer runs on `sonnet`, never on a stronger model, whatever the size of the set. When you
  doubt a review, consult the advisor (when the session has one) or the owner. Without sub-agents the review is still
  written to `reports/review-<YYYY-MM-DD>.md`: re-read the validator output and the checklist in a fresh pass and record
  each finding as accepted, rejected or deferred.

Give it the plan root, `02-target-structure.md`, the checklist below and the brief template; give it nothing else.

## Review checklist

| Area | Questions |
|---|---|
| Requirements | Does every `R<n>` have a task that satisfies it and a Verify that would fail without it? Any requirement weakened without a `D<n>` or `AS<n>`? |
| Structure | Is there a genuine contracts group (G001 after its setup tasks, or G002) that every feature group Needs? Does every Needs edge reflect a real dependency, and is any missing? |
| Parallelism | Do concurrent groups touch disjoint files? Is every shared file justified? Is the lane count no wider than the widest wave? |
| Chain | Does each group read in file order without surprises? Are the closing keys what the next group actually needs? |
| Verify quality | Is each command runnable from the lane worktree, specific in its expectation, and able to fail? Any `manual:` that could be a command? |
| Accept | Is each Accept an observable end state, not "code written"? |
| Size and cap | Any task that is really two? Any group that should split? |
| Premises | Are named paths, symbols and versions real today, or marked `new:` or under a future root? |
| Decisions | Is every `D<n>`, `P<n>` and `AS<n>` reflected in tasks? Does each assumption have a validate-by task and a break trigger? |
| User gates | Is every task that needs the owner marked, with a default and a deadline group? |
| Risk and Rollback | Does each group say how to undo it? Is the riskiest group early, where failure is cheap? |
| Commit and scan hygiene | Do tasks avoid naming plan ids, plan paths or local-only paths (absolute, home, sibling clones) in committed content? Does a test that needs an external checkout use an opt-in environment variable and skip without it? Is anything secret or personal in the plan files? |
| Gate | Does the rules file name a real gate, and does every Verify fit it? Were Verify counts written from a gate run, not predicted? |
| Paths | Is every file a task edits listed in that task's Paths? |
| Verify per clause | Does every requirement clause (each WHEN, WHILE or SHALL part) have a Verify that checks it? |

## Triage of findings

The coordinator reads the summary and the findings file, then for each finding: accept (fix the plan, validate), reject
(one line of reason) or defer (a `Q<n>` or an `RK<n>`). Record the outcome in `log.md`. A finding the reviewer repeats
on a second pass was not understood: rewrite the plan text so the answer is visible there.

## The pre-mortem

A pre-mortem assumes the plan already failed and asks why. Run it as a sub-agent on `sonnet` after the review, or fold
it into the reviewer's brief for small sets. It is read-only on the plan: it writes only
`premortem-<YYYY-MM-DD>.md` in its scratch folder (you move it to `reports/`), returns at most 30 lines, and proposes
the text; the coordinator writes it into the plan. It reads the plan and answers:

1. **Imagine it is the end, and the work failed or was reverted. What are the five most likely reasons?** Order them by
   likelihood times damage.
2. **For each, what early signal would have shown it?** That becomes a Verify, a gate or a wave-close check.
3. **For each, what is the cheapest mitigation now?** That becomes a task, a Needs edge, a `P<n>` or an `RK<n>`.
4. **For each group, how is it undone?** That becomes the group's Rollback.

Typical findings: an unverified assumption the whole plan rests on, a contract that will change under feature groups, a
hidden shared file, a long chain with no early signal, a user gate with no default, a premise that decays before
dispatch.

## Risk and Rollback fields

The pre-mortem proposes the text of each group header's `Risk:` and `Rollback:` lines and the coordinator writes it into
the group files; both accept `—`, but `validate --strict` requires text, so write something true even for a low-risk
group. A plan with `—` in either field cannot pass `--strict`: the review is what fills them.

- **Risk:** one line: the top failure for this group, its signal, and the `RK<n>` it maps to. Example:
  `export drift if the contract changes; signal: G001 Verify fails after merge; RK2`.
- **Rollback:** one line: how to undo the group and what state remains. Example:
  `revert the merge commit recorded in Commit; no schema change to undo`. For irreversible work (data migrations,
  published artifacts, external side effects) say so, and gate the task with a `User gate`.

The coordinator adds each candidate risk the pre-mortem returned to decisions.md as `RK<n>` with a Mitigation (the
pre-mortem never edits decisions.md), then runs `validate --write --strict`.

## Review performance notes

- **Review once, late, after validation,** then again only on the groups that changed.
- **Cap findings** so the coordinator's triage fits in one pass.
- **Cheap to fix on paper:** every finding caught here saves a lane agent's failed attempt and a rebase later.

## Sources

- https://code.claude.com/docs/en/sub-agents
- https://www.anthropic.com/engineering/multi-agent-research-system
- https://www.anthropic.com/engineering/effective-harnesses-for-long-running-agents

Verified against Claude Code 2.1.335 on 2026-12-03.
