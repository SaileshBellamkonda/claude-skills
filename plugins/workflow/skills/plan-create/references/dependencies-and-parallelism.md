# Dependencies and parallelism

How groups depend on each other and how that turns into parallel work: Needs, the derived Wave, the critical path and
slack, contracts-first, the overlap rule and shared files, lane count, stacked lanes, the `Base:` SHA, strict and
relaxed start, the wave-close build and the rebase cadence.

Applies to: Claude Code 2.1+ plan sets (plan.py 1.0.0)

## Contents

- [Needs and the derived Wave](#needs-and-the-derived-wave)
- [Critical path and slack](#critical-path-and-slack)
- [Contracts-first](#contracts-first)
- [Overlap and shared files](#overlap-and-shared-files)
- [Choosing a lane count](#choosing-a-lane-count)
- [Lanes, branches and worktrees](#lanes-branches-and-worktrees)
- [Stacked lanes](#stacked-lanes)
- [The Base SHA](#the-base-sha)
- [Strict and relaxed start](#strict-and-relaxed-start)
- [Wave-close integration build](#wave-close-integration-build)
- [Rebase-forward cadence](#rebase-forward-cadence)
- [Parallelism performance notes](#parallelism-performance-notes)
- [Sources](#sources)

## Needs and the derived Wave

`Needs` is a group-level list in the header. `Wave` is derived, never chosen: 1 plus the largest Wave among the Needs,
and 1 for a group with no Needs. A different value is an N error, and so is a cycle. Groups in the same wave can run in
parallel; groups in different waves cannot, because a later wave Needs an earlier one.

`Needs` (groups) and `Deps` (tasks) work together: Needs says which groups must be finished before this one starts, and
the first task's Deps names each of those groups' closing key as `Gnnn.i (closes Gnnn)`. Any other cross-group Deps key
must name a group in the transitive Needs. Add a Needs edge only for a real data or contract dependency: each edge
delays a group by a whole wave.

## Critical path and slack

`graph` prints the waves (groups per wave), the critical path and the slack per group.

- **Critical path:** the longest Needs chain, weighted by each group's count of open tasks (`[ ]` and `[~]`). It sets
  the minimum number of sequential steps left in the plan. Dormant groups are listed but left out of the path.
- **Slack:** how many open tasks a group can absorb before it would lengthen the critical path. Zero slack means the
  group is critical, and `graph` marks it `critical` in the slack list.
- **Ties:** when two chains are equally long, `graph` prints one of them as the critical path and names the other
  chains' groups on a `critical (tie)` line; every zero-slack group with open tasks is critical, not only the printed
  chain.

Use it to schedule: start critical groups first, and put a free lane on them before any group with slack; groups with
slack can wait for a free lane. To shorten the plan, split a critical group or remove a Needs edge; adding lanes to
groups off every critical chain does nothing.

## Contracts-first

The contracts group comes first (G001 after its setup tasks, or G002): interfaces, schemas, types, configuration keys,
fixtures and the shared test helpers that other groups import. Every feature group lists it in Needs, so feature groups
start from a merged, verified contract and run in parallel afterwards. Waves start at 1: the contracts group is wave 1
and the feature groups are wave 2, so the design section that describes it is titled "Contracts first" and no wave is
numbered 0.

- Keep the contracts group small (about six keys) because everything waits for it.
- Put in it only what two or more groups need; one group's private types stay in that group.
- Write the contracts-first note in 02-target-structure.md: what the contracts are, who consumes them, and what may not
  change after the group merges without an amendment.
- A group that cannot run without another group's code but not its contract is a sign the contract is missing.

## Overlap and shared files

Two groups are concurrent when neither is in the other's transitive Needs. Concurrent groups that are not done and not
dormant must not share a `Paths` entry: an identical path, or one entry being a directory prefix of the other. A match
is an O error unless the entry is in the `shared-files` registry.

Fixing an O error, in order of preference:

1. **Move the work.** Give each group its own files; extract the shared part into the contracts group.
2. **Serialize.** Add a Needs edge so one group finishes first (costs a wave).
3. **Register the file** in `shared-files` when many groups legitimately touch it (a lock file, a project or solution
   list, a barrel or index file, a docs index, a changelog). The coordinator resolves those merges, and the rule "append
   only, never reorder" belongs in the execution rules.
4. **Merge the groups** only when they are really one change.

The registry is a short, reviewed list: every entry makes conflicts possible, so each needs a reason in the rules file.

## Choosing a lane count

A lane is one worktree and one branch working one group at a time. Start with 3 (the default) and change it only for a
reason:

- Never more lanes than the widest wave has groups.
- Never more than the machine can build and test at once through the project's gate.
- Never more than the coordinator can merge and review without falling behind: merging is serial.
- Fewer lanes when groups are long and independent, more when waves are wide and groups short.

Set it with the `lanes` config key and cap a dispatch with `ready --lanes N`. The tradeoffs are in
[decision-guides.md](decision-guides.md#number-of-lanes).

## Lanes, branches and worktrees

The group header `Worktree:` holds a lane name such as `lane-a`, or `coordinator` for work done in the main checkout.
The lane branch is the `branch-prefix` plus the lane (default `track/worktree/lane-a`), and the lane worktree is
`worktrees/<lane>` under the project's `.claude` folder.

- Check that no branch named exactly `track/worktree` exists before cutting the first lane: git cannot hold that branch
  and `track/worktree/<lane>` at once, because one is a file in the refs tree and the other needs a directory of the
  same name.
- A branch can be checked out in only one worktree at a time, so one group owns a lane at a time.
- The plan root is git-ignored, so it does not exist in a lane worktree: run plan tools by absolute path from the main
  checkout.
- A lane is short-lived: one group, merged, then the worktree is removed or reused for the next group.

## Stacked lanes

A stacked lane is cut from another lane's branch instead of the default branch, so group B can start while group A is
still unmerged. It exists only under the relaxed start rule.

- Use it for one level only; deeper stacks multiply rebase work and review confusion.
- Record the parent in B's `Base:` SHA and in the log.
- Merge A first, then rebase B onto the default branch and update `Base:`.
- If A changes after B started, rebase B immediately; do not let the divergence age.

## The Base SHA

`group Gnnn --base <sha>` writes the commit a lane branch was cut from into the group header. It anchors the diff for
review and for the wave-close check, and tells the next agent what the branch is built on. Set it when the lane is cut,
and again after every rebase. `ready` prints the `default-branch` it expects the lane to be cut from.

## Strict and relaxed start

| Rule | Meaning | Use |
|---|---|---|
| `strict` (default) | A dependent group starts only when every Needs group is merged and verified (`done`, or `dropped`) | The default: no unverified work becomes a foundation |
| `relaxed` | A dependent group may start when no Needs group holds an unstarted `[ ]` task (every key is `[~]`, `[x]`, `[!]` or `[-]`), and a `(closes Gnnn)` Deps key at `[~]` counts as satisfied; any other Deps key must be `[x]` or `[-]`; merge only at `[x]` | Opt-in, recorded as a `P<n>`, when waiting costs more than rework |

Set it with the `start-rule` config key; hand-editing it leaves the README blocks stale (the dashboard's Next column
depends on it) until `validate --write`. `ready` applies it. Relaxed start is the usual source of piled-up unverified
work; pair it with a low `wip-groups`, a short `wip-age-days` and a wave-close build.

## Wave-close integration build

When every group of a wave is merged, the coordinator runs the project's full gate on the integrated default branch
before any group of the next wave starts. Failures become new tasks on the coordinator's lane, fixed and verified before
the wave is closed in `log.md`. Per-group verification proves a group; only the integration build proves that groups
compose.

## Rebase-forward cadence

After each wave merge, rebase every live lane branch onto the new default-branch tip, update `Base:` with
`group --base`, and re-run the lane's last Verify. Keep lanes short-lived so rebases stay small; a lane that outlives
two waves should be re-cut. Rebasing never pushes anything; publishing is a separate act the owner approves (see
[execution-rules-catalog.md](execution-rules-catalog.md#commits)).

## Parallelism performance notes

- **Width beats depth.** One extra Needs edge costs a wave; one extra lane costs a merge. Prefer more, smaller groups
  that share a contract over fewer, larger ones.
- **Serialize merges, not work.** Agents work in parallel; the coordinator merges one group at a time, smallest first.
- **Watch the gate.** Parallel lanes multiply builds and tests; route every build through one gate so the machine is not
  oversubscribed.

## Sources

- https://git-scm.com/docs/git-worktree
- https://code.claude.com/docs/en/common-workflows
- https://www.anthropic.com/engineering/multi-agent-research-system

Verified against Claude Code 2.1.335 on 2026-12-03.
