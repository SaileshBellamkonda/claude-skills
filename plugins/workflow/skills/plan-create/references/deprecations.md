# Deprecations and removals

Claude Code changes that matter when authoring plans and sub-agent briefs, with the replacement for each.

Applies to: Claude Code 2.1+ plan sets (plan.py 1.0.0)

## Contents

- [How to read the tables](#how-to-read-the-tables)
- [Claude Code changes that matter for plans](#claude-code-changes-that-matter-for-plans)
- [Checklist before generating plan files](#checklist-before-generating-plan-files)
- [Sources](#sources)

## How to read the tables

- **Status** says what happens now.
- **Since** is a version only when an official page gives it; a dash means no source states one.
- The Claude Code rows come from the documentation pages listed under Sources, read on 2026-12-03. The changelog was
  read for its newest entries only (2.1.332 to 2.1.335) and carries no rename in that range, so every rename below is
  attributed to the documentation page that states it. Re-check them: Claude Code moves.

## Claude Code changes that matter for plans

| Item | Status | Since | Replacement |
|---|---|---|---|
| The `Task` tool that spawns sub-agents | Renamed to `Agent`. `Task(...)` in settings and agent definitions still works as an alias | 2.1.63 | Write `Agent` in briefs, settings and agent definitions |
| `TodoWrite` for the session checklist | Disabled by default in favour of `TaskCreate`, `TaskGet`, `TaskList` and `TaskUpdate`; `CLAUDE_CODE_ENABLE_TASKS=0` re-enables it where the task-tracking tools exist | - | Do not make a plan depend on either: the plan's marks and `tick` are the tracker; the session checklist is local |
| Task-tracking tools on newer models | Left out by default on models outside a documented set; `CLAUDE_CODE_ENABLE_TODO_TOOLS=1` opts in | 2.1.233 (the variable) | Never assume a session checklist exists when writing a brief |
| Resuming a finished sub-agent | Current docs describe `SendMessage`, addressed by agent id (or name), and say nothing of a resume parameter on the Agent tool | - | Record agent ids; continue an agent with `SendMessage` |
| `AskUserQuestion` inside a sub-agent | Removed from every sub-agent, even if listed in its tools | - | The coordinator asks; the sub-agent writes questions to its output file |
| Sub-agents spawning sub-agents | Allowed to three layers by default (`CLAUDE_CODE_MAX_SUBAGENT_SPAWN_DEPTH`; 1 turns nesting off) | - | Plan briefs still forbid nesting: one coordinator keeps the cap and audit countable |
| Limit on concurrent sub-agents | At least 20 by default; `CLAUDE_CODE_MAX_CONCURRENT_SUBAGENTS` changes it | 2.1.217 (the variable) | The plan's cap of 3 is a skill policy, not a platform limit |
| Custom slash commands | Merged into skills; command files in the commands folder keep working | - | A skill folder with `SKILL.md`; use `disable-model-invocation` to stop automatic use |
| Frontmatter field names | Case-sensitive; an unrecognized field is ignored without an error. Sub-agent fields are camelCase (`disallowedTools`, `maxTurns`); skill fields are kebab-case (`allowed-tools`) | - | Use the exact spelling for the file type; check that a limit took effect |

## Checklist before generating plan files

- Briefs say `Agent`, name a model alias (`sonnet`, or `haiku` for sweeps) never a full model id, forbid nesting and
  git mutations, and name an output file.
- Keys use the plan's key width; tasks use `Objective:` and `Details:`; `User gate:` appears only for owner decisions.
- Counts and tables are generated, never typed.
- Commands in plan files use the plan's own `scripts/plan.py`.

## Sources

- https://code.claude.com/docs/en/sub-agents
- https://code.claude.com/docs/en/tools-reference
- https://code.claude.com/docs/en/env-vars
- https://code.claude.com/docs/en/skills
- https://github.com/anthropics/claude-code/blob/main/CHANGELOG.md

Verified against Claude Code 2.1.335 on 2026-12-03.
