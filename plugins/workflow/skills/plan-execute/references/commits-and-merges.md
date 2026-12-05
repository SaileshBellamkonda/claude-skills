# Commits and merges

How verified work becomes history: one commit per task with explicit staging, what is never staged, commit-message rules,
shared files, rebasing lanes forward, fast-forward-only merges at group end, and why nothing is pushed.

Applies to: Claude Code 2.1+ plan sets (plan.py 1.0.0), git 2.5+

## Contents

- [Per-task commits](#per-task-commits)
- [Explicit staging and the never-stage list](#explicit-staging-and-the-never-stage-list)
- [Commit messages](#commit-messages)
- [Unasked commits by sub-agents](#unasked-commits-by-sub-agents)
- [Shared files](#shared-files)
- [Rebase-forward cadence](#rebase-forward-cadence)
- [Merging at group end](#merging-at-group-end)
- [No push](#no-push)
- [Commit and merge performance notes](#commit-and-merge-performance-notes)
- [Sources](#sources)

## Per-task commits

One logical change per commit, one commit per task, made by the coordinator in the lane worktree after the task's Verify
held. A task whose report proposes several commits (a code change plus a build-file change) becomes several small
commits in the proposed order. History stays reviewable: a reader can revert one task. The lane agent proposes commits in
its report (subject, body, exact paths); you review and apply them, you do not forward its text blindly.

## Explicit staging and the never-stage list

- Stage by explicit path: `git add <path> <path>`. Never `git add -A`, `git add .` or `git commit -a`.
- Read `git diff --staged` and `git status --short` before every commit; the staged set equals the task's `Paths` plus
  files the task legitimately created. A stray file means stop and investigate.
- Never stage: `<never-stage list>`. The project's instructions define it (typically local settings and tool
  configuration, secrets and environment files, generated output, and the plan root, which is git-ignored anyway). When
  the project names none, treat every file you did not intend to change as off-limits.

## Commit messages

Follow the project's commit style (the usual default is Conventional Commits: `<type>(<scope>): <imperative summary>`,
summary at most 50 characters and hard limit 72, a blank line, a body wrapped at 72). Whatever the style:

- Describe the change itself. Never cite the plan: no plan path, group or task key, decision or requirement id.
  Restate the idea instead. Committed files follow the same rule.
- When history matters (a revert, a follow-up, a fix of an earlier change), cite the earlier commit by its SHA: every
  clone resolves it, unlike a plan id or a local path.
- Committed content stands alone: no link to, citation of, or build or test dependency on a git-ignored, local-only or
  out-of-repo path (absolute paths, home directories, sibling clones). A stray one in the staged diff means stop and
  restate it before committing.
- One scope per commit: the project or product touched.

## Unasked commits by sub-agents

Lane agents are told git is read-only, and some commit or push anyway. After every agent turn:

1. `git log --oneline <base>..HEAD` and `git branch -vv` in the lane; `git stash list`; remote-tracking state.
2. If a commit appeared: inspect it. Keep it only when it is exactly the task's change with a message that follows the
   style above; otherwise unwind it with the owner's agreement, never silently. Log the finding.
3. If anything was pushed, tell the owner at once; do not try to undo it yourself.

## Shared files

Files many groups legitimately touch (lock files, project or solution lists, index and barrel files, changelogs, docs
indexes) are listed in the plan's `shared-files` block and are exempt from the overlap check, so their edits collide at
merge time instead of at planning time.

- Prefer one lane owns each shared file's edits for a wave: others list the change in their report, and the owner lane
  or you apply it.
- When two lanes both edit one, resolve it yourself at the merge: append only, never reorder or reformat, keep both
  additions. A lane agent never resolves a conflict.
- Re-run the later group's Verify after resolving.

## Rebase-forward cadence

After each group merges into the default branch, bring every other live lane forward before it receives its next task:

1. In the lane worktree: `git rebase <default-branch>`. Resolve conflicts yourself; abort and re-cut if the rebase is
   large or confused (a lane that outlives two waves is re-cut instead).
2. `group Gnnn --base <new-sha>`; re-run the lane's last Verify; if it fails, the rebase broke something: fix first.
3. Do it before dispatching the lane's next task, so a lane never drifts far from the integration branch.

A huge rebase is a symptom: the lane ran too long, held too many tasks or touched a shared file. Shorten lanes rather
than get better at resolving conflicts.

## Merging at group end

Preconditions: every task `[x]` or `[-]`, the lane branch clean, the gate green on the lane. Merge one group at a time,
smallest first.

1. In the lane worktree rebase on the base (the default branch tip) and re-run the group's last Verify and the gate.
2. In the main checkout, on the default branch and clean: `git merge --ff-only track/worktree/<lane>`. A sub-agent
   working in the main checkout for a `coordinator` group must have finished and been committed first. If the checkout
   is on another branch, never switch it: ask. If git refuses, the default branch moved: rebase the lane again,
   re-verify, retry. Never use a merge commit or `--no-ff` unless the
   plan's rules say so.
3. `group Gnnn --status done:<sha>` with the tip you merged (`git rev-parse HEAD` in the main checkout). `done` without a
   commit is a validate warning.
4. Retire the lane: `git worktree remove <abs-path>`, then `git branch -d track/worktree/<lane>`; ask the owner first when
   deletion is policy-gated, and queue the cleanup for them when a delete command is denied.
5. Rebase the other live lanes forward (above), then check whether the wave is complete (wave close).

## No push

Never push, never merge into a shared branch another person uses, never force anything, unless the owner says so in the
current session; an earlier approval does not carry over. Publishing is the owner's act. Fetching to see the remote is
fine; pulling into the integration branch is a merge and needs the owner's word.

## Commit and merge performance notes

- **Small commits review fast.** A per-task commit lets the owner read the run as a sequence of single ideas.
- **Rebase early.** Conflicts grow with the age of the lane; the cheapest rebase is the one done at the next merge.
- **Explicit staging is cheap insurance.** It costs one extra command and prevents the stray-file commit.

## Sources

- https://code.claude.com/docs/en/worktrees
- https://code.claude.com/docs/en/sub-agents

Verified against Claude Code 2.1.335 on 2026-12-03.
