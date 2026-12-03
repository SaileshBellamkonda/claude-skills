# Dispatch and lanes

How a ready task becomes work in a lane: choosing picks, the lane branch and worktree, the base and the recorded Base
SHA, stacked lanes, the lane cap, coordinator groups, where lane reports go, and why plan tools run by absolute path
from the main checkout.

Applies to: Claude Code 2.1+ plan sets (plan.py 1.0.0), git 2.5+ worktrees

## Contents

- [What a lane is](#what-a-lane-is)
- [Reading ready](#reading-ready)
- [Cutting a lane](#cutting-a-lane)
- [Branch naming](#branch-naming)
- [The Base SHA](#the-base-sha)
- [Stacked lanes](#stacked-lanes)
- [The lane cap](#the-lane-cap)
- [Plan files are absent in worktrees](#plan-files-are-absent-in-worktrees)
- [Lane reports and the protected plan root](#lane-reports-and-the-protected-plan-root)
- [Briefing a lane](#briefing-a-lane)
- [Coordinator groups](#coordinator-groups)
- [Retiring a lane](#retiring-a-lane)
- [Lane performance notes](#lane-performance-notes)
- [Sources](#sources)

## What a lane is

A lane is one worktree and one branch working one group at a time. The group header `Worktree:` names it (`lane-a`) or
says `coordinator`. The branch is the plan-config `branch-prefix` plus the lane (default `track/worktree/lane-a`); the
worktree is `worktrees/<lane>` under the project's `.claude` folder, an absolute path in every command. A branch can be
checked out in only one worktree, so a lane serves one group at a time and is short-lived: one group, merged, removed.

## Reading ready

`ready` prints one line per pick: `Gnnn.i  <lane>  branch <branch>  base <sha or default-branch>  - summary`, or
`Gnnn.i  coordinator  - summary`. Its rules, so you do not second-guess it:

- A group is offered only when its Needs satisfy the start rule and no other group on the lane is in progress. A group
  with a `[~]` task in flight is not offered again until that task is verified.
- Tasks with `Owner: user` and tasks with an `Open question:` are skipped; so are blocked and dormant groups.
- `base` is the group's recorded `Base:` SHA, or the plan-config `default-branch` name while `Base:` is `—`.
- Picks are ordered by Priority (core, adjacent, later), then Wave, then key, before the `--lanes` cap applies. The
  number of groups holding a `[~]`, counting the new picks, never exceeds plan-config `wip-groups`; stderr says when that
  cap holds a pick back. Prefer critical-path groups (`graph`) when lanes are scarce.
- When nothing is dispatchable, stdout starts with `nothing is ready` followed by one indented reason line per group:
  in flight, waiting on named Needs, lane busy, `Owner: user`, open question, WIP cap, dormant or done. Act on the
  reasons. Never force a pick past them.
- `ready` treats `User gate` as advisory and does not look at open waves. Check the README `user-gates` table and
  `status` yourself before dispatching, and filter the picks:
  - Drop the tasks at or after the gate's due point (the `due before` target of `User gate`); tasks before it may
    still run, so a gated group is not dropped whole.
  - Hold every pick whose Wave is above any open wave until that wave's integration build is green, even when `ready`
    offers it: `ready` checks only each group's own Needs, not whether the wave below has been closed.

## Cutting a lane

1. `git branch --list track/worktree` must print nothing. Check once before the first lane.
2. The main checkout must be on `default-branch` (`git rev-parse --abbrev-ref HEAD`), because group-end merges are
   fast-forwards there. If it is on another branch, never switch the owner's checkout: ask.
3. Make sure the worktrees folder under the project's `.claude` folder is git-ignored, or the main-checkout audit shows
   every lane as clutter. Test a path inside it (`git check-ignore -q <abs path of the folder>/x` exits 0): a pattern
   such as `folder/*` ignores the contents but not the bare folder.
4. Resolve the base to a SHA: for `default-branch` use `git rev-parse <default-branch>` on the integrated tip; for a group
   that Needs another, the merge commit recorded in that group's `Commit:` is at or below the tip, so the tip is correct
   unless the plan says a stacked base.
5. Create branch and worktree in one command, with the worktree path absolute:
   `git worktree add -b track/worktree/<lane> <abs-path-of-worktrees/<lane>> <base-sha>`.
6. Once per repository, before the first dispatch of any kind, exclude lane reports from git (see
   [lane reports](#lane-reports-and-the-protected-plan-root)): add `/.lane-reports/` to the shared exclude file.
7. `group Gnnn --base <base-sha>` records the cut point in the plan.
8. In the new worktree, check the project builds the way the plan's gate expects; install dependencies per the project's
   instructions. A fresh worktree holds tracked files only, so git-ignored local files (env files, caches) are absent.
9. Re-verify the task's premises against this tree before briefing; correct a stale premise in the plan with the date.

Reuse of a lane for the next group: remove and re-cut (cheap, clean base) unless the plan says otherwise.

## Branch naming

Git stores a branch as a file in the refs tree, so a branch named exactly `track/worktree` and a branch
`track/worktree/<lane>` cannot coexist. Check before cutting the first lane, and rename a stray `track/worktree`
branch only with the owner's word. A different `branch-prefix` in `plan-config` replaces `track/worktree/`; the same
check applies to its bare form.

## The Base SHA

`group Gnnn --base <sha>` writes the commit the lane was cut from into the group header. It anchors review diffs
(`git diff <base>..HEAD`), tells a recovering coordinator what the branch is built on, and is what `ready` prints. Set it
at the cut and again after every rebase.

## Stacked lanes

A stacked lane is cut from another lane's branch so group B can start while group A is unmerged; it exists only under
`start-rule: relaxed`. Cut from the parent's branch tip, record that SHA in B's `Base:` and in the log, merge A first, then
rebase B on the default branch and record the new base. One level only; if A changes after B started, rebase B now.
When to allow it: [decision-guides.md](decision-guides.md#stacked-or-independent-lanes).

## The lane cap

The `lanes` config key caps picks per dispatch; the default is 3. At most 3 sub-agents run in parallel unless the project
says otherwise. Do not exceed the widest wave, the number of builds the machine runs at once through the gate, or what
you can verify and merge without falling behind: merging is serial. Parallel agents multiply token use; spawn for
independent work, not for one-read lookups.

## Plan files are absent in worktrees

The plan root is git-ignored, so a lane worktree does not contain it. Consequences:

- Run `plan.py` by absolute path, from the main checkout (`python3 -I <plan-root>/scripts/plan.py ...` with `--root`).
- Give the lane agent absolute paths: `WT` (its worktree) and `PLAN` (the plan root in the main checkout) in the dispatch
  brief. It reads plan files by absolute path and edits none; its report goes to `<WT>/.lane-reports/<key>.md`, not
  into the plan root (next section).
- Copying ignored files into a worktree (the `.worktreeinclude` file) is documented for worktrees Claude Code itself
  creates; lanes are cut with `git worktree add`, so do not rely on it.
- A sub-agent's shell may start outside its worktree. The lane brief tells it to use absolute paths under `WT` for every
  read, search, edit and write.
- The sub-agent frontmatter field `isolation: worktree` makes Claude Code create its own worktree and branch, not
  `track/worktree/<lane>`; do not combine it with this layout.

## Lane reports and the protected plan root

The plan root sits under the project's `.claude` folder, which Claude Code treats as a protected path. Per the
permission-modes page, a Write or Edit to a protected path prompts the owner in `default` and `acceptEdits`, goes to the
classifier in `auto` and is denied in `dontAsk`; an allow rule in settings does not pre-approve it, because the safety
check runs before allow rules. The permissions page adds that a Bash `>`, `>>` or `tee` target is checked against
protected paths too; it does not say how `mv` into one is treated, so expect at worst an ordinary prompt for the
coordinator's move. The permission-modes page exempts "Claude's own git worktrees" in the worktrees folder
under `.claude`; it does not say whether that goes by path or by who created the worktree, so confirm on the first lane:
a prompt on its first report write means lanes are not exempt, and the alternatives below apply. A lane writing
`<PLAN>/reports/<key>.md` would therefore stall on a prompt or fail.

Default: the lane writes `<WT>/.lane-reports/<key>.md`, an untracked file git ignores, and you move it.

1. Before the first dispatch of any kind (a lane or a coordinator group), add the line `/.lane-reports/` to the shared
   exclude file unless `grep -qxF` finds it. Find the file with `git -C <WT> rev-parse --git-path info/exclude`: in a
   linked worktree `<WT>/.git` is a file, and this prints the main repository's `info/exclude` as an absolute path,
   which every worktree and the main checkout read, so one line covers all lanes. From the main checkout the command
   prints `.git/info/exclude` relative to it: resolve it against that checkout. Confirm with
   `git -C <WT> check-ignore -q .lane-reports/x.md`. The append is a write into `.git`, a protected path, and the
   permissions page checks `>>` targets against protected paths: it prompts once, or in `dontAsk` is refused, and then
   the owner adds the line.
2. The dispatch brief names `<WT>/.lane-reports/<key>.md` as the report path and says it replaces the path in the
   standing brief.
3. At Collect, read only the summary, then `mv <WT>/.lane-reports/<key>.md <PLAN>/reports/<key>.md` (make `reports/`
   if missing). Do it before retiring the lane. A leftover report is ignored by git, so `git worktree remove` does not
   refuse over it and deletes it with the worktree.
4. After a crash the report may still be at the `.lane-reports` path: look there first
   ([resume-and-recovery.md](resume-and-recovery.md)).

Alternatives, each the owner's choice:

- Accept the permission prompt's session-scoped option once, when it is offered for the protected path, so lanes write
  straight to `<PLAN>/reports/`. The docs list file edits as "until session end" but do not say a protected-path prompt
  carries that option; it does not survive a restart.
- Keep the plan root outside the project's `.claude` folder (`plan.py new --root`) and keep it git-ignored; the lane
  then writes its report there directly and nothing moves.

Either way you read only the summary; the report is for the file system, not for your context.

## Briefing a lane

Send the dispatch brief template, filled in, as the agent's prompt: it wraps the plan's standing
`briefs/lane-brief.md` and adds lane, absolute `WT` and `PLAN`, the task key, base, gate commands, premises to verify and
the report path. One task key per dispatch, because only one `[~]` per group is allowed. Continue the same lane agent for
the group's next task with `SendMessage` when its context is still relevant; start a fresh agent when it is not. Spawn
it with the Agent tool's `model` set to `sonnet` (or `haiku` for a mechanical task); see the model rule in
[SKILL.md](../SKILL.md#always-on-rules-defaults-the-project-overrides-them).

## Coordinator groups

A group whose `Worktree:` is `coordinator` edits the main checkout, but you do not implement it. Hand each task to a
sub-agent working in the main checkout, one at a time, with the dispatch brief (`WT` is the main checkout, the report
goes to `<main checkout>/.lane-reports/<key>.md`; add the exclude line first, even when no lane has been cut). The
main checkout is shared, so while it works start no lane merge,
rebase or build, and never fast-forward the default branch under its uncommitted edits. You verify, commit and tick as
for a lane. You do inline only plan edits and merge-conflict resolution.

## Retiring a lane

After the merge, and after its report has been moved into the plan root: `git worktree remove <abs-path>` (never
`--force` on a dirty tree without the owner's word), then delete the lane branch with `git branch -d`. If deletion is policy-gated or a command is denied, ask the owner or queue the
cleanup for them; never fall back to `rm -rf`. Claude Code takes a worktree lock only on worktrees it creates itself, so a
lane worktree needs no unlock. Claude Code runs a periodic sweep of its own agent worktrees older than `cleanupPeriodDays`
and keeps worktrees that hold unpushed commits; the docs do not say whether it ignores a git-created worktree in the
`worktrees` folder, so keep lanes short-lived and never leave finished work uncommitted in one.

## Lane performance notes

- **Short lanes rebase cheaply.** A lane that outlives two waves is re-cut.
- **One checkout per lane keeps builds apart,** but each carries its own build output; remove retired lanes promptly.
- **`sonnet` by default, `haiku` for mechanical lanes.** Lane implementation never runs on `opus` or `fable`. When a
  lane's output proved insufficient, tighten the brief or consult the advisor or the owner; do not spawn a stronger
  sub-agent.

## Sources

- https://code.claude.com/docs/en/permission-modes
- https://code.claude.com/docs/en/permissions
- https://code.claude.com/docs/en/worktrees
- https://code.claude.com/docs/en/sub-agents

Verified against Claude Code 2.1.335 on 2026-12-03.
