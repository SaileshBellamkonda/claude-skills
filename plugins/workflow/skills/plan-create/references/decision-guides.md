# Decision guides

Choosing between the options that come up when shaping a plan: plan set or small change, how many lanes, split or merge
groups, strict or relaxed start, stacked lanes, contracts-first, dormant group or blocked task, key width, and research
inline or by sub-agent.

Applies to: Claude Code 2.1+ plan sets (plan.py 1.0.0)

## Contents

- [How to use these guides](#how-to-use-these-guides)
- [Plan set, small change or built-in plan mode](#plan-set-small-change-or-built-in-plan-mode)
- [Number of lanes](#number-of-lanes)
- [Split or merge groups](#split-or-merge-groups)
- [Strict or relaxed start](#strict-or-relaxed-start)
- [Stacked or independent lanes](#stacked-or-independent-lanes)
- [Contracts-first or not](#contracts-first-or-not)
- [Dormant group or blocked task](#dormant-group-or-blocked-task)
- [Key width](#key-width)
- [Research inline or by sub-agent](#research-inline-or-by-sub-agent)
- [Planning performance notes](#planning-performance-notes)
- [Sources](#sources)

## How to use these guides

Columns: **Options**, **Choose when**, **Avoid when**, **Link**. Pick the row whose "Choose when" fits, check its "Avoid
when", and record the choice as a `P<n>` when it departs from the default. The project's own conventions win over these
defaults. Open this file only when you are choosing between options; once the choice is made, skip it.

## Plan set, small change or built-in plan mode

| Options | Choose when | Avoid when | Link |
|---|---|---|---|
| Plan set | Several agents or lanes, several concerns, a spec to break down, decisions to record, work that spans sessions | One agent and a handful of steps: the folder, validator and ceremony cost more than they save | [authoring workflow](authoring-workflow.md#triage) |
| Small change (`new --small`) | One agent, one concern, two to six tasks, and you still want tracked marks and command Verify lines | The work may need a second agent, a decision, or research: start a set instead | [small-change mode](authoring-workflow.md#small-change-mode) |
| Built-in plan mode, no plan set | A one-step or exploratory plan the owner approves in chat and nobody tracks afterwards | Work that must survive a session restart or be handed to another agent | [plan-mode lifecycle](authoring-workflow.md#plan-mode-lifecycle) |

## Number of lanes

| Options | Choose when | Avoid when | Link |
|---|---|---|---|
| 1 lane (or coordinator only) | Tightly sequential work, a fragile area, or a machine that cannot build twice at once | Waves with several independent groups: lanes would idle | [lane count](dependencies-and-parallelism.md#choosing-a-lane-count) |
| 2 lanes | One long critical-path group plus one side group at a time, or a modest machine | Wide waves that wait on two lanes | [critical path](dependencies-and-parallelism.md#critical-path-and-slack) |
| 3 lanes (default) | Typical waves of three independent groups and a coordinator who can merge and review them | The widest wave has fewer than three groups | [lane count](dependencies-and-parallelism.md#choosing-a-lane-count) |
| 4 or more lanes | Waves at least that wide, groups short, merging and review fast, build gate with capacity | Merging is the bottleneck; every extra lane adds rebase and review load | [rebase cadence](dependencies-and-parallelism.md#rebase-forward-cadence) |

## Split or merge groups

| Options | Choose when | Avoid when | Link |
|---|---|---|---|
| Split into `-partN` groups | A group nears the 12-key cap, holds two concerns, or sits on the critical path and parts could run on different lanes | The parts would edit the same files (they would then conflict as concurrent groups) | [splits](group-and-task-format.md#dormant-groups-and-splits) |
| Keep as one group | Tasks are tightly sequential and share files | The group is long and a slice of it could start earlier | [caps](group-and-task-format.md#caps-and-size) |
| Merge groups | Two tiny groups always run back to back on one lane and touch the same files | Either already has `[x]` tasks, or other groups Need them by key | [amend mode](authoring-workflow.md#amend-mode) |

## Strict or relaxed start

| Options | Choose when | Avoid when | Link |
|---|---|---|---|
| Strict (default) | Almost always: dependents build on merged, verified work | Waiting for a long verification keeps most lanes idle for days | [start rule](dependencies-and-parallelism.md#strict-and-relaxed-start) |
| Relaxed | The upstream group's remaining work is only verification and rework risk is low; recorded as a `P<n>` | Upstream is still changing its contract, or WIP is already piling up | [WIP rules](execution-rules-catalog.md#wip-and-wave-close) |

## Stacked or independent lanes

| Options | Choose when | Avoid when | Link |
|---|---|---|---|
| Independent lanes cut from the default branch | Always by default: each lane merges on its own | The dependent group needs the other lane's unmerged code | [lanes](dependencies-and-parallelism.md#lanes-branches-and-worktrees) |
| Stacked lane (one level, relaxed start) | The dependent group must start before its parent merges and the parent is stable | The parent is still changing, or the stack would be two deep | [stacked lanes](dependencies-and-parallelism.md#stacked-lanes) |

## Contracts-first or not

| Options | Choose when | Avoid when | Link |
|---|---|---|---|
| Contracts group first | Two or more groups share interfaces, schemas, types, configuration keys or fixtures | One lane, or groups with truly no shared surface | [contracts-first](dependencies-and-parallelism.md#contracts-first) |
| No contracts group | A single group, or independent groups that exchange nothing | A group would otherwise need to read another's unmerged code | [overlap](dependencies-and-parallelism.md#overlap-and-shared-files) |
| A spike group before contracts | The shape of the contract is unknown until something is tried | The contract is already clear: a spike only delays the first wave | [authoring workflow](authoring-workflow.md#steps-in-detail) |

## Dormant group or blocked task

| Options | Choose when | Avoid when | Link |
|---|---|---|---|
| Dormant group (`-dormant` slug) | A whole body of work is deferred until a trigger fires and nothing live Needs it | Only one task waits: the group's other tasks are live | [dormant groups](group-and-task-format.md#dormant-groups-and-splits) |
| `[!]` task with a Trigger | One task inside a live group waits for an external event or a decision | The whole group is waiting; a dormant group is clearer | [marks](group-and-task-format.md#marks) |
| Drop with `[-]` | The work is no longer wanted, with a reason | It may return: keep it `[!]` or dormant | [amend mode](authoring-workflow.md#amend-mode) |

## Key width

| Options | Choose when | Avoid when | Link |
|---|---|---|---|
| 3 digits (default) | New plans; room for hundreds of groups; keeps keys sortable | The project's committed-content scan or house style rules out three-digit keys | [plan config](execution-rules-catalog.md#plan-config-keys) |
| 2 digits (`new --key-width 2`) | The project's conventions or sibling plans already use two-digit keys and fewer than 100 groups are expected | Amendments may push the plan past 99 groups | [format](group-and-task-format.md#header-fields) |

The width is fixed when the set is created; changing it later renames every group and every key, so decide once.

## Research inline or by sub-agent

| Options | Choose when | Avoid when | Link |
|---|---|---|---|
| Inline | The answer is one or two file reads or one documentation page and fits in a sentence | The reading would add thousands of tokens to the coordinator's window | [coordinator role](subagent-orchestration.md#the-coordinator-role) |
| Sub-agent | Many files, many sources, a broad search, or a result worth keeping as a note | A trivial lookup: spawning costs more than reading | [brief anatomy](subagent-orchestration.md#brief-anatomy) |
| Several sub-agents (up to 3) | Independent topics that decide the design and can be answered in parallel | Topics depend on each other's answers: run them in sequence | [parallel cap](subagent-orchestration.md#parallel-cap) |
| Inline only (no sub-agents available) | Running as a sub-agent or without the Agent tool: work inline and record defaults as `AS<n>` | You can delegate: keep the coordinator's context small | [without sub-agents](authoring-workflow.md#working-without-sub-agents-or-questions) |

## Planning performance notes

- **Default to the cheapest structure that works.** A small plan, three lanes, strict start and one contracts group suit
  most work; every departure should buy something you can name.
- **Decide once, record once.** Each departure from a default is one `P<n>`, so nobody re-argues it mid-run.
- **Revisit at wave close.** The wave-close build is the cheapest moment to change the lane count or the start rule.

## Sources

- https://code.claude.com/docs/en/common-workflows
- https://code.claude.com/docs/en/sub-agents
- https://www.anthropic.com/engineering/multi-agent-research-system

Verified against Claude Code 2.1.335 on 2026-12-03.
