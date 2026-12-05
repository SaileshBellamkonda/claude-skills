# Execution rules - Add CSV export to the Contoso reporting service

These rules bind every agent working this plan. The Owner may change them; record the change in `decisions.md` and
`log.md`.

## Roles

- **Owner** (the user): decides, answers questions, opens integration windows, says when to push.
- **Coordinator** (the main session): reads the plan, dispatches lane agents, reviews their reports, commits, runs the
  gate, ticks tasks, merges lanes and keeps `log.md`. It is the only role that commits.
- **Lane agent** (`agent:<role>`): holds one group at a time on one lane inside that lane's worktree and works that
  group's task keys in order. It never commits and edits no plan file. It writes its report to
  `.lane-reports/<key>.md` in its own worktree and the coordinator moves it into `reports/` (the plan root is under
  the project's `.claude` folder, a protected path whose writes prompt or are denied); it returns a summary of at most
  60 lines.
- **Research, writer, reviewer and pre-mortem agents**: read-only except for their output files, written to the scratch
  folder the brief names (outside the project's `.claude` folder); the coordinator moves them into `research/`,
  `groups/` or `reports/`. Return caps: research 30 lines, writer 20, reviewer 40, pre-mortem 30. Only the coordinator
  edits plan bookkeeping (decisions, log, README, group headers).

## Lanes and worktrees

- A group's `Worktree:` is `coordinator` (the coordinator does it on the integration branch) or a lane name.
- A lane's branch is `track/worktree/<lane>` (plan-config `branch-prefix` + lane). Its worktree is `worktrees/<lane>`
  under the project's `.claude` folder, so lanes never share a checkout. This plan uses `lane-a` and `lane-b`.
- Check that no branch named exactly `track/worktree` exists before cutting the first lane: it blocks the namespace.
- Cut a lane from `default-branch` (or from another lane for a stacked group) and record the commit it was cut from
  with `plan.py group Gnnn --base <sha>`.
- Groups on the same lane run one after another; groups on different lanes run in parallel.
- Once per repository, add `/.lane-reports/` to the shared exclude file that `git rev-parse --git-path info/exclude`
  prints, then move each lane's `.lane-reports/<key>.md` into `reports/` when you collect it.

## Commits

- Only the coordinator commits, one commit per logical change, Conventional Commits: `<type>(<scope>): <imperative
  summary>` (50 characters, hard limit 72), then a blank line and a body wrapped at 72.
- Commit messages and committed files never cite this plan, its folder, or any group, task, decision or requirement id.
  Cite an earlier commit by SHA when history matters.
- Committed content stands alone: no link to, citation of, or build or test dependency on a git-ignored, local-only or
  out-of-repo path (absolute paths, home directories, sibling clones). An external checkout is reached through a named
  opt-in environment variable, and the test skips when it is unset.
- Never push, and never merge into a shared branch, unless the Owner says so in this session.
- A lane agent proposes commits in its report (subject, body, exact paths); the coordinator reviews and applies them.

## Gate and verification

- The gate is the one command that builds and tests the project: `make check`.
- Lane agents run only the gate (or the narrower command a task's Verify names). Nothing else builds, installs or
  deploys.
- A task is `[x]` only after its Verify ran and passed; the evidence goes into its Result line through `plan.py tick`.
- Tests added for a fix fail on the old code first, for the right reason.

## Start and merge

- **Strict start (default).** A dependent group starts only after the groups in its Needs are merged and verified.
- **Relaxed start (opt-in).** A dependent group may start when its Needs have every live task at `[~]` or better, and
  merges only when they are `[x]`. Enable it only with a `P<n>` entry in `decisions.md` and `start-rule: relaxed` in
  the plan-config block. This plan does not.
- A lane merges when every task in its group is `[x]` and the gate is green on the merged result. Then run
  `plan.py group Gnnn --status done:<sha>`.

## WIP and wave close

- At most `wip-groups` groups hold a `[~]` task at once, and a `[~]` older than `wip-age-days` is verified, ticked or
  reset; `plan.py validate` warns about both.
- At wave close: merge the wave's lanes, run the integration build on the merged result, fix what breaks, then log the
  wave and start the next one.

## Rebase cadence

After each merge into `default-branch`, rebase every other live lane forward before dispatching its next task, so lanes
never drift far from the integration branch. Conflicts are resolved by the coordinator, not by a lane agent.

## User-away policy

When the Owner is away, park every question that needs a decision in `PENDING.md` (one entry per question, with the
recommended answer), keep working on tasks that do not depend on it, and never decide Owner questions, push, or merge
into a shared branch. On return, walk `PENDING.md` first and record each answer as a `D<n>` in `decisions.md`.

## Shared files

Files that several groups may touch concurrently are listed here. They are exempt from the overlap check (O), so their
edits must be small and merged in turn.

<!-- shared-files:begin -->
- `docs/index.md`
<!-- shared-files:end -->

## Forbidden tokens

One regular expression per line. A plan file that matches one fails validation (K).

<!-- forbidden-tokens:begin -->
- `\bTODO\b`
<!-- forbidden-tokens:end -->

## Plan config

Read by `plan.py`; one `key: value` per line.

<!-- plan-config:begin -->
key-width: 3
task-cap: 12
lanes: 3
wip-groups: 3
wip-age-days: 7
start-rule: strict
branch-prefix: track/worktree/
default-branch: main
<!-- plan-config:end -->
