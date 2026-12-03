# Decision guides

Choices a plan run forces and a default for each: how many lanes, stacked or independent lanes, strict or relaxed start,
fresh agent or resume, coordinator or lane, closing a wave early, and when to stop and ask the owner.

Applies to: Claude Code 2.1+ plan sets (plan.py 1.0.0)

## Contents

- [How to use these guides](#how-to-use-these-guides)
- [Number of lanes](#number-of-lanes)
- [Stacked or independent lanes](#stacked-or-independent-lanes)
- [Strict or relaxed start](#strict-or-relaxed-start)
- [Fresh agent or resume](#fresh-agent-or-resume)
- [Coordinator or lane](#coordinator-or-lane)
- [Closing a wave early](#closing-a-wave-early)
- [When to stop and ask](#when-to-stop-and-ask)
- [Sources](#sources)

## How to use these guides

Take the bold default unless a Choose-when condition holds; each Avoid-when is a reason to pick another row. A choice that
changes the plan's rules (lane count, start rule) is the owner's: record it as a `P<n>` through the plan-create skill when
installed, otherwise ask the owner.

## Number of lanes

| Options | Choose when | Avoid when | Link |
|---|---|---|---|
| **3 lanes (default)** | Waves are 2-3 groups wide and one machine runs the gate | Fewer ready groups than lanes, or builds are slow | [dispatch-and-lanes.md](dispatch-and-lanes.md#the-lane-cap) |
| 1-2 lanes | Groups are long and independent, the gate is heavy, or you verify slowly | Waves are wide and groups are short | [verification-and-gates.md](verification-and-gates.md#the-gate) |
| 4+ lanes | Waves are wide, groups are short, and the gate is cheap and parallel-safe | You cannot verify and merge as fast as lanes finish; unverified work piles up | [verification-and-gates.md](verification-and-gates.md#the-wip-limit) |

Never more lanes than the widest wave, than the gate can run at once, or than you can verify: merging is serial.

## Stacked or independent lanes

| Options | Choose when | Avoid when | Link |
|---|---|---|---|
| **Independent lanes (default)** | Every Needs group is merged before the next starts (strict start) | Waiting would idle a lane for a long time | [dispatch-and-lanes.md](dispatch-and-lanes.md#cutting-a-lane) |
| Stacked lane, one level | Relaxed start is on, and group B only needs group A's code, not its final form | A's design is still moving, or B would be stacked on a stacked lane | [dispatch-and-lanes.md](dispatch-and-lanes.md#stacked-lanes) |

## Strict or relaxed start

| Options | Choose when | Avoid when | Link |
|---|---|---|---|
| **Strict (default)** | You cannot afford rework on unverified foundations | Never a mistake, only sometimes slow | [verification-and-gates.md](verification-and-gates.md#strict-and-relaxed-start) |
| Relaxed (opt-in) | The owner agrees, waiting costs more than rework, and the gate is quick enough to keep up | The Needs group is a contracts group or has open design questions | [verification-and-gates.md](verification-and-gates.md#the-wip-limit) |

Relaxed start needs the owner's explicit opt-in, a recorded `P<n>`, `start-rule: relaxed`, and a low `wip-groups`.

## Fresh agent or resume

| Options | Choose when | Avoid when | Link |
|---|---|---|---|
| **Fresh agent per task (default)** | The next task is independent, or the earlier context is large or stale | The task is a fix of the same code the agent just wrote | [dispatch-and-lanes.md](dispatch-and-lanes.md#briefing-a-lane) |
| `SendMessage` to the lane agent | A failed Verify needs a fix, or the next task builds directly on what the agent just did | The agent went off track, its context is large, or the session was restarted | [resume-and-recovery.md](resume-and-recovery.md#resuming-a-lane-agent) |

## Coordinator or lane

| Options | Choose when | Avoid when | Link |
|---|---|---|---|
| **Sub-agent (default)** | A task edits code: a lane agent in its worktree, or for a `coordinator` group (including a wave-close fix) one agent in the main checkout, one at a time | A task is a one-line plan edit or a merge-time conflict | [dispatch-and-lanes.md](dispatch-and-lanes.md#coordinator-groups) |
| Coordinator inline | A plan edit, a merge-conflict resolution, or no sub-agents exist (SKILL.md step 12) | Any implementation while a sub-agent is available: it fills your context and loses the plan's facts | [coordinator-loop.md](coordinator-loop.md#dispatch-checklist) |

## Closing a wave early

| Options | Choose when | Avoid when | Link |
|---|---|---|---|
| **Close at the last merge (default)** | Always, before any dependent group starts | Never skipped under strict start | [verification-and-gates.md](verification-and-gates.md#the-wave-close-integration-build) |
| Close early (some groups of the wave unmerged) | The remaining groups are dormant or dropped, or the owner asks for a checkpoint | A dependent group would start on the open part of the wave | [coordinator-loop.md](coordinator-loop.md#wave-close-checklist) |

An early close runs the full gate on the default branch with only the merged groups, logs which groups were still open,
and does not release their dependents.

## When to stop and ask

| Options | Choose when | Avoid when | Link |
|---|---|---|---|
| **Park and continue (default when away)** | The owner is away and other ready work exists | The question blocks every ready task | [escalation-and-user-away.md](escalation-and-user-away.md#when-the-owner-is-away) |
| Ask now, batched | The owner is present; anything you would otherwise guess on a design fork, a gate or an owner-only action | The plan or code already answers it | [escalation-and-user-away.md](escalation-and-user-away.md#when-the-owner-is-present) |
| Consult the advisor, else the owner | A fork or a review needs stronger judgement than a `sonnet` sub-agent gives, and the session has an advisor | You would spawn an `opus` or `fable` sub-agent: never do that | [lane-hard-limits.md](lane-hard-limits.md#a-custom-lane-sub-agent) |
| Stop the run | Validate fails in a way you cannot fix, the gate is unknown, or a lane pushed or deleted something | A failure a re-dispatch can fix | [pitfalls.md](pitfalls.md) |

## Sources

- https://code.claude.com/docs/en/sub-agents
- https://code.claude.com/docs/en/worktrees

Verified against Claude Code 2.1.335 on 2026-12-03.
