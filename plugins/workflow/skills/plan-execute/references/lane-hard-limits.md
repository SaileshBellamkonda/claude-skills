# Lane hard limits

Optional settings-level limits for lane agents: a custom lane sub-agent (`tools`, `disallowedTools`, `maxTurns`, scoped
hooks), the PreToolUse hook `lane_guard.py` that blocks a sub-agent's git mutations, and project deny rules, with the
hook protocol and the limits of each.

Applies to: Claude Code 2.1+ plan sets (plan.py 1.0.0)

## Contents

- [Instructions versus hard limits](#instructions-versus-hard-limits)
- [Approval and recording](#approval-and-recording)
- [A custom lane sub-agent](#a-custom-lane-sub-agent)
- [The lane_guard.py hook](#the-lane_guardpy-hook)
- [Installing the hook](#installing-the-hook)
- [Deny rules](#deny-rules)
- [What none of this covers](#what-none-of-this-covers)
- [Hard-limit performance notes](#hard-limit-performance-notes)
- [Sources](#sources)

## Instructions versus hard limits

The lane brief says git is read-only for lane agents and that they edit only their worktree. That binds while the agent
obeys it, and sub-agents have committed, pushed and switched branches unasked. Hard limits remove a failure class instead
of relying on obedience. They need project settings, so they are opt-in.

## Approval and recording

Installing a sub-agent definition, a hook or a permission rule changes the project's settings and behaviour for everyone.
Do it only with the owner's approval in the current session, and record it as a `P<n>` through the plan-create skill when
installed (otherwise ask the owner to). Until approved, rely on the brief plus the audit after every turn.

## A custom lane sub-agent

A markdown file in the project's agents folder (template: `plan-lane.agent.md.template`) defines a lane agent with a
limited toolset. Frontmatter field names are camelCase (skill frontmatter is kebab-case). Verified fields:

| Field | Use for a lane agent |
|---|---|
| `name`, `description` | Required. The description says when the coordinator delegates to it |
| `tools` | Allowlist, for example read, search, edit, write and Bash. Omitted means everything is inherited |
| `disallowedTools` | Removed from the pool, applied before `tools`; a tool in both is removed. Put `Agent` here to stop nesting |
| `maxTurns` | Turn budget, so a lost agent stops: about 30 for Size S and 60 for Size M is a sane start |
| `model` | `sonnet`, or `haiku` for a mechanical lane; never `opus` or `fable`, and not `inherit` (it follows the session's model, which may be stronger); no full model ID in a plan |
| `permissionMode` | Leave `default`; do not use `bypassPermissions` for lanes |
| `hooks` | `PreToolUse` scoped to this agent only; runs after the owner accepts workspace trust for project agents |

- A specifier in `disallowedTools` such as `Bash(git push *)` removes the whole Bash tool, not just that command. For
  command-level control use a deny rule or the hook.
- Do not set `isolation: worktree`: Claude Code would create its own worktree and branch instead of `track/worktree/<lane>`.
- `AskUserQuestion` is removed from every sub-agent whatever `tools` says; lanes put questions in their report.
- Agent definitions can be overridden by higher-priority sources (managed settings, the `--agents` flag); the project
  folder ranks above the user's.

## The lane_guard.py hook

`scripts/lane_guard.py` is a PreToolUse hook for the Bash tool. Hook protocol, per the hooks page: Claude Code sends the
event as JSON on stdin with `tool_name`, `tool_input` (for Bash, `command`), `cwd`, `permission_mode`, plus `agent_id`
and `agent_type`. The page describes `agent_id` as the identifier of the sub-agent or in-process teammate the hook
fires in, and `agent_type` as present when the session uses `--agent` or the hook fires inside a sub-agent. For a
session started with `--agent` the page names only `agent_type`: do not assume an `agent_id` there. Exit code 0 means no
objection: silence is not approval, so the normal permission rules still decide. Exit code 2 blocks and shows stderr to
the agent; any other code is a non-blocking error. A blocking hook beats allow rules; it cannot loosen a deny rule.

What the script does:

- Who: by default it blocks only a caller whose input carries `agent_id` (a sub-agent or teammate). The coordinator has
  none, so it rebases lanes and removes worktrees unhindered. A session started with `--agent` has no documented
  `agent_id`, so the default does not guard it: pass `--any-caller`, which blocks every caller.
- Where: a blocked caller may not mutate git in ANY repository path, the main checkout included. `--lanes-only` restores
  the narrow rule: block only when the target is a lane worktree (any path with the segments `.claude`, `worktrees`,
  `<lane>` in a row). Use it when sub-agents other than lanes legitimately run git in other repositories.
- What: commit, push, reset, rebase, merge, checkout, switch, add, mv, rm, restore, cherry-pick, revert, pull, am, clean,
  bisect, filter-branch, update-ref, update-index, read-tree, commit-tree, replace, prune and the write forms of stash,
  tag, branch, worktree, config, symbolic-ref, reflog (expire, delete), submodule, notes, apply (`--index`, `--cached`,
  `--3way`), sparse-checkout and gc (`--prune`). Read forms pass: status, diff, log, show, ls-files, grep, listings
  (`branch --list --sort`, `tag -l -n`), `config --get` or one key, `stash list`, `reflog`, `notes list`.
- How it reads a command: it splits on shell operators and looks inside `bash -c` and its flag clusters (`-lc`, `-xc`,
  `-ec`), `eval`, `$(...)` and backticks, here-document bodies fed to a shell (a body written to a file is plain text and
  passes), `xargs`, `find -exec`, `sudo`, `env` (`-C`, `-S`), and `git -c alias.x=...` (an alias is resolved; an unknown
  subcommand with an alias set is blocked).
- Target in `--lanes-only` mode: the hook `cwd`, `cd <dir>` earlier in the command, `git -C <dir>`, `env -C`,
  `--git-dir`, `--work-tree`, and `GIT_DIR` and `GIT_WORK_TREE` set by `VAR=`, `export` or `env` earlier in the same
  line, which are carried into later commands and nested shells. Variables expand (`WT=<dir>; git -C "$WT" commit`).
- Malformed hook input exits 1 (a visible, non-blocking notice); an unknown option exits 64.
- `--selftest` runs built-in cases and prints `selftest: N passed` (the command is in SKILL.md under Scripts).

## Installing the hook

With the owner's approval:

1. Copy `lane_guard.py` into a hooks folder of the project (the skill-directory variable is not substituted in settings
   files, so the command cannot point at the skill folder).
2. Merge `settings-hook.json.template` into the project's settings: a `PreToolUse` entry with matcher `Bash` and the command
   `python3 -I "${CLAUDE_PROJECT_DIR}/<hooks-folder>/lane_guard.py"`. The project-directory variable stays at the project
   root even when Claude works in a worktree, which is what you want here.
3. Alternatively put the same hook in the lane agent's `hooks` frontmatter so only lane agents are covered (the hooks
   page says subagent-frontmatter hooks run only while that sub-agent runs); use `--any-caller` there if you want no
   dependence on `agent_id`.
4. Try it: pipe a sample event into the script (a blocked and an allowed command) and watch a lane agent's blocked commit.
   The agent sees the reason on stderr and must report instead.

A coordinator that runs as a sub-agent itself (SKILL.md step 12) carries an `agent_id`, so a hook in the project settings
blocks its commits, rebases and merges in every repository, not only in lane worktrees. Teammates carry one too. Pick one:

- Install the hook only in the lane agent's frontmatter, so no other agent is guarded (preferred when this setup can
  occur).
- Leave the settings-level hook out for sessions where the coordinator is a sub-agent; the owner removes it for that run.
- Otherwise list the proposed commits in the final report for the parent or owner to apply. A blocked command is a rule:
  never rebuild it through `bash -lc`, an alias or another tool to get past the hook.

## Deny rules

A permission deny rule in project settings blocks a command for the whole project, for example `Bash(git push *)`. Deny
rules are evaluated first and win over allow rules and hooks. A Bash rule matches the command text Claude writes, so
`git -C . push` is not matched by `Bash(git push *)`: a deny rule is a safety net, not a boundary. Use deny rules for
what nobody should do in this project (push), the hook for what only lane agents must not do.

## What none of this covers

- Git state changed by anything other than a command the guard recognises: a program name built at run time
  (`"$tool" commit`), a script file or interpreter that runs git inside (`python -c`), aliases defined in git config
  files, `GIT_CONFIG_*` variables, commands that change a remote (`fetch`, `remote`) and plain-file writes outside the
  worktree by `cp` or a redirect. The guard reads the command text only.
- With `--lanes-only`, git run in the main checkout is also unguarded.
- A timed-out hook command does not block the call.
- The audit (status, log, branch list, stash list after every turn) stays on whatever is installed.

## Hard-limit performance notes

- **Setup, not tokens.** A guard that refuses a commit costs nothing per turn and removes a recurring audit finding.
- **Scope it.** Settings hooks run for every Bash call; the default `agent_id` condition keeps the coordinator unblocked,
  and agent-frontmatter hooks keep every other agent unguarded.
- **A turn budget bounds a lost agent.** `maxTurns` is cheaper than discovering a runaway after the fact.

## Sources

- https://code.claude.com/docs/en/hooks
- https://code.claude.com/docs/en/sub-agents
- https://code.claude.com/docs/en/permissions
- https://code.claude.com/docs/en/worktrees

Verified against Claude Code 2.1.335 on 2026-12-03.
