# Execution-rules catalog

Rule blocks the planner assembles into a plan's 01-execution-rules.md: roles, commit rules, the gate, start and merge,
WIP and wave close, rebase cadence, the user-away policy, shared files, forbidden tokens, the config keys, and optional
hard limits for lane agents. `new` already assembles the defaults into the plan's rules file, so open this file only to
change a rule or a plan-config key.

Applies to: Claude Code 2.1+ plan sets (plan.py 1.0.0)

## Contents

- [How to assemble the rules file](#how-to-assemble-the-rules-file)
- [Roles](#roles)
- [Lanes and worktrees](#lanes-and-worktrees)
- [Commits](#commits)
- [Gate and verification](#gate-and-verification)
- [Start and merge](#start-and-merge)
- [WIP and wave close](#wip-and-wave-close)
- [Rebase cadence](#rebase-cadence)
- [User-away policy](#user-away-policy)
- [Shared files](#shared-files)
- [Forbidden tokens](#forbidden-tokens)
- [Plan-config keys](#plan-config-keys)
- [Optional lane hard limits](#optional-lane-hard-limits)
- [Rules performance notes](#rules-performance-notes)
- [Sources](#sources)

## How to assemble the rules file

Copy the blocks you need into 01-execution-rules.md under the same section names, so the agents that run the plan can
find them; the plan template already carries these section names, and the `plan-config` block sits under
`## Plan config`. Replace every `<placeholder>` and `{{GATE_COMMAND}}` with the project's real value (found in the
project's own instructions in step 2 of the workflow, "Project conventions win") and record each adopted convention as
a `P<n>`. A block the project does not need is deleted,
not left half-filled. Rules are imperative one-liners a lane agent can follow without asking. The three marker blocks
(`plan-config`, `shared-files`, `forbidden-tokens`) must exist even when empty.

## Roles

```text
## Roles
- Coordinator: owns the plan files, decisions, log and README; dispatches lane agents; reviews, merges, ticks and
  commits.
- Lane agent: holds one group at a time in its lane worktree and works that group's task keys in order, runs each task's
  Verify, writes its report to .lane-reports/<Gnnn.i>.md in its own worktree (the first key it was given; the
  coordinator moves it into reports/) and returns a summary of at most 60 lines. It never commits, ticks, pushes, edits
  plan files, or decides a design fork.
- Reviewer: read-only, fresh context; writes findings to its scratch file review-<date>.md, changes nothing else; the
  coordinator moves it to reports/.
- Pre-mortem: read-only; returns Risk and Rollback text and candidate RK entries in premortem-<date>.md (scratch file;
  the coordinator moves it to reports/); the coordinator writes them into the plan.
- User: owns decisions, user gates and publishing.
```

## Lanes and worktrees

```text
## Lanes and worktrees
- Lane branch: track/worktree/<lane>. Lane worktree: worktrees/<lane> under the project's .claude folder.
- Before cutting the first lane, confirm no branch named exactly track/worktree exists.
- One group per lane at a time. Coordinator groups run in the main checkout.
- Record the cut point with `group Gnnn --base <sha>`.
- Run plan tools by absolute path from the main checkout; the git-ignored plan root is absent in lane worktrees.
- Once per repository, add `/.lane-reports/` to the shared exclude file that `git rev-parse --git-path info/exclude`
  prints; move each lane's `.lane-reports/<key>.md` into `reports/` when you collect it.
```

## Commits

```text
## Commits
- Only the coordinator commits. One Conventional Commit per task: `<type>(<scope>): <imperative summary>`, summary at
  most 50 characters, body wrapped at 72.
- Stage by explicit path, never `git add -A` or `git add .`. Review `git diff --staged` before committing.
- Commit messages and committed files never cite the plan: no plan paths, group or task keys, decision or requirement
  ids. Cite an earlier commit by SHA when history matters.
- Committed content stands alone: no link to, citation of, or build or test dependency on a git-ignored, local-only or
  out-of-repo path (absolute paths, home directories, sibling clones). An external checkout is reached through a named
  opt-in environment variable, and the test skips when it is unset.
- Never push. Publishing is the user's act.
```

## Gate and verification

The gate is the project's single entry point for builds and tests. Put its real command here; if the project has none,
name the build and test commands and require them to run one at a time.

```text
## Gate and verification
- Run builds and tests only through `<gate command>`; never start them in parallel outside it.
- A task is Done only when its Verify held and `<gate command>` is green on the lane branch.
- Tests that need containers, network services or other heavy fixtures run only in a window the user opens. The gate
  refuses them by name; do not rely on a filter alone to keep them out.
```

## Start and merge

```text
## Start and merge
- Strict (default): a group starts only after every Needs group is merged and verified.
- At dispatch, re-verify the task's premises (paths, names, versions) against the live tree. Correct a stale premise in
  place and add the date; never work from a premise you did not check.
- A design fork is not decided in a worktree: write a STOP marker in the report and return. The coordinator amends the
  plan.
- Merge one group at a time, smallest first, only when its tasks are [x] and the gate is green on the lane branch.
- After the merge: `group Gnnn --status done:<sha>`, then remove or reuse the lane worktree.
```

Relaxed start (`[~]` is enough to start, merge only at `[x]`) is an opt-in recorded as a `P<n>` and
`start-rule: relaxed`.

## WIP and wave close

```text
## WIP and wave close
- At most <wip-groups> groups hold a [~] task; a [~] older than <wip-age-days> days is treated as stale: verify it or
  re-queue it.
- When every group of a wave is merged, run `<gate command>` on the integrated default branch before any group of the
  next wave starts. Failures become coordinator tasks, fixed first. Log the result.
```

## Rebase cadence

```text
## Rebase cadence
- After each wave merge, rebase every live lane onto the new default-branch tip, run `group Gnnn --base <sha>` and
  re-run the lane's last Verify.
- Lanes are short-lived: one group each. A lane that outlives two waves is re-cut.
```

## User-away policy

```text
## User-away policy
- When the user is away, never block: park each question in PENDING.md (date, task key, question, recommended default).
- Take the recommended default only when it is reversible; record it as an AS<n> with a validate-by task.
- Skip tasks whose Owner is user and groups with an unmet user gate; continue with other ready tasks.
- A denied command stays denied: ask for a settings rule or let the user run it. A chat approval does not lift a
  permission-classifier denial.
```

## Shared files

```text
## Shared files
- The `shared-files` block lists paths many groups may touch (lock files, project lists, indexes, changelogs). The
  coordinator resolves merges of them: append only, never reorder or reformat.
```

The block itself (one backticked path or glob per line) is exempt from the overlap check:

```text
<!-- shared-files:begin -->
- `docs/index.md`
<!-- shared-files:end -->
```

## Forbidden tokens

A regex per line; any match in a plan file outside the block is a K error. Use it to keep plan files portable and
clean:

```text
<!-- forbidden-tokens:begin -->
- `(?i)(password|secret|token)\s*[:=]\s*\S`
- `AKIA[0-9A-Z]{16}`
- `-----BEGIN [A-Z ]*PRIVATE KEY-----`
<!-- forbidden-tokens:end -->
```

Add the project's own forbidden words (internal host names, product names that must not leak) here, not in the prose.

## Plan-config keys

The `plan-config` marker block holds `key: value` lines in 01-execution-rules.md. Defaults are in brackets.

| Key | Default | Meaning |
|---|---|---|
| `key-width` | 3 | Digits in group keys; set by `new --key-width` |
| `task-cap` | 12 | Most task keys in one group (Z error above it) |
| `lanes` | 3 | Lanes and the default cap of `ready` |
| `wip-groups` | 3 | Most groups holding a `[~]` at once; above it is a W warning |
| `wip-age-days` | 7 | A `[~]` older than this, counted from its dispatch Result date, is a W warning |
| `start-rule` | strict | `strict` or `relaxed`; see [dependencies-and-parallelism.md](dependencies-and-parallelism.md#strict-and-relaxed-start) |
| `branch-prefix` | `track/worktree/` | Lane branch = prefix + lane |
| `default-branch` | detected by `new` | The branch lanes are cut from; `new` writes origin's HEAD branch, else the current branch, else `main` |

## Optional lane hard limits

The rules above are instructions; they bind only while an agent obeys. Hard limits need project settings, so they are
opt-in and recorded as a `P<n>`:

- **A custom sub-agent for lane work.** An agent definition in the project's agents folder can set `tools` (an
  allowlist), `disallowedTools` (removed even if allowed) and `maxTurns` (a turn budget). These frontmatter fields are
  camelCase; skill frontmatter uses kebab-case names such as `allowed-tools`. Limit the agent to the tools the task
  needs and give it a turn budget scaled to Size.
- **A PreToolUse hook.** A hook on the `Bash` tool receives the command as JSON on stdin and blocks it by exiting with
  code 2 or by printing a deny decision (`hookSpecificOutput` with `permissionDecision: "deny"` and a reason). Use it to
  refuse `git commit`, `git push`, `git stash` and branch switches for lane agents. Hooks configured in project settings
  apply to every Bash call, the coordinator's included, so scope the script to lane worktrees (check the working
  directory in the hook's input) or attach the hook to the lane agent definition.
- **Deny rules.** A permission rule in project settings can deny single commands for the whole project.

```text
{ "hooks": { "PreToolUse": [ { "matcher": "Bash",
  "hooks": [ { "type": "command", "command": "${CLAUDE_PROJECT_DIR}/.claude/hooks/<your-guard-script>" } ] } ] } }
```

Whatever is configured, keep the audit in [subagent-orchestration.md](subagent-orchestration.md#audit-after-every-run).

## Rules performance notes

- **Short rules get followed.** Ten crisp lines per block beat a page; delete rules the project already enforces
  elsewhere.
- **One gate, one place.** Naming the gate once avoids each lane agent inventing a build command.
- **Hard limits cost setup, not tokens.** A guard that refuses `git push` costs nothing per turn and removes a failure
  class; add it when a plan will run unattended.

## Sources

- https://code.claude.com/docs/en/hooks
- https://code.claude.com/docs/en/sub-agents
- https://code.claude.com/docs/en/skills

Verified against Claude Code 2.1.335 on 2026-12-03.
