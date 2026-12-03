# Deprecations

Renamed tools, changed behaviour and tempting-but-wrong assumptions that touch a plan run, each checked against the Claude
Code documentation. Do not generate the old form.

Applies to: Claude Code 2.1+ plan sets (plan.py 1.0.0)

## Contents

- [How to use this table](#how-to-use-this-table)
- [Deprecations](#deprecations-table)
- [Sources](#sources)

## How to use this table

Check an item before writing a sub-agent definition, a permission rule, a hook or a recovery step from memory. `Since` is
filled only with a version a documentation page states; "not stated" means the page gives none.

## Deprecations table

| Item | Status | Since | Replacement |
|---|---|---|---|
| The `Task` tool name | Renamed to `Agent`; `Task(...)` references in settings and agent definitions still work as aliases | 2.1.63 | `Agent` in permission rules, `tools` and `disallowedTools` |
| `TodoWrite` for session checklists | Disabled by default in favour of `TaskCreate`, `TaskGet`, `TaskList`, `TaskUpdate`; `CLAUDE_CODE_ENABLE_TASKS=0` re-enables it; on newer models neither set is offered unless opted in | not stated | The Task tools where present; the plan's `[~]` and `[x]` marks and `Result:` lines remain the run's record, written with `tick` |
| Re-invoking a sub-agent to continue its work | Each invocation creates a new instance | not stated | `SendMessage` to the agent id (or name) resumes it with its full history |
| Resuming a sub-agent by name after a restart | A name did not survive a restart before 2.1.299; the docs describe resuming only in the same session | 2.1.299 | Use the agent id read from the task's dispatch `Result:` line |
| Assuming `SendMessage` reaches only sub-agents | It also reaches teammates and other local or cloud sessions | 2.1.224 | Address the lane agent by id; never use it to get an action done that your own permissions refused |
| `Bash(cmd:*)` permission suffix | Still accepted and equal to `Bash(cmd *)`; the permission dialog writes the space form | not stated | `Bash(cmd *)` |
| Allow rule with `*` before the subcommand, such as `Bash(git * main)` | Honoured, with a startup warning: the `*` also approves options inserted there | not stated | Put `*` after the subcommand or use exact values; for plan.py use a rule scoped to the project directory |
| Treating skill `allowed-tools` as a restriction | It pre-approves tools for the invoking turn only; every tool stays callable and permission settings still apply | not stated | `disallowed-tools` to remove tools while a skill is active; a sub-agent's `disallowedTools` for a lane agent |
| A misspelled sub-agent frontmatter field | Ignored without an error; `claude --debug` can report it | 2.1.296 | Use the documented camelCase names (`disallowedTools`, `maxTurns`, `permissionMode`) |
| Exit code 1 from a hook to block a tool call | Exit 1 is a non-blocking error unless the hook is set to block on failure; the call proceeds | not stated | Exit 2 (stderr to the agent) or a deny decision in the hook's JSON output |
| `model: inherit` (or no `model`) in a lane agent definition | A sub-agent then runs on the conversation's model, whatever it is, breaking the never-`opus`-or-`fable` rule; the Agent call's own `model` outranks the definition | not stated | `model: sonnet` (or `haiku` for a mechanical lane) in the definition and on every Agent call |
| Assuming a hook gets `agent_id` in a session started with `--agent` | The hooks page documents `agent_id` for sub-agents and in-process teammates and gives only `agent_type` for `--agent` | not stated | Run `lane_guard.py` with `--any-caller` for such a session; see [lane-hard-limits.md](lane-hard-limits.md#the-lane_guardpy-hook) |
| Pre-approving writes to the plan root with `Edit(...)` allow rules | A protected path (the `.claude` folder) is not pre-approved by allow rules: the safety check runs first | not stated | Reports in `<WT>/.lane-reports/`, moved by the coordinator; see [dispatch-and-lanes.md](dispatch-and-lanes.md#lane-reports-and-the-protected-plan-root) |
| Delegating with a fork sub-agent and expecting `model` to apply | A fork runs on the parent conversation's model (the Agent tool description says a `model` override is ignored; the sub-agents page says a fork stays on the parent's model when `CLAUDE_CODE_SUBAGENT_MODEL_FORCE` is on, which also ignores every `model`) | not stated | A fresh sub-agent with `model: sonnet` (or `haiku`); never a fork for delegated work |
| `Bash(git push *)` as a boundary | Matches the command text Claude writes; other forms such as `git -C . push` are not matched | not stated | Pair with the hook and the audit; see [lane-hard-limits.md](lane-hard-limits.md#deny-rules) |

## Sources

- https://code.claude.com/docs/en/sub-agents
- https://code.claude.com/docs/en/tools-reference
- https://code.claude.com/docs/en/permissions
- https://code.claude.com/docs/en/permission-modes
- https://code.claude.com/docs/en/skills
- https://code.claude.com/docs/en/hooks
- https://code.claude.com/docs/en/error-reference

Verified against Claude Code 2.1.335 on 2026-12-03.
