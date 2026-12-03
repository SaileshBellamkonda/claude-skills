# Deprecations

Skill-related features that were merged, renamed, changed or fixed, with the version and what to use now.

Applies to: Claude Code 2.1+ skills (Agent Skills specification)

## Contents

- [How to use this list](#how-to-use-this-list)
- [Merged, renamed and restricted](#merged-renamed-and-restricted)
- [Behavior fixed by a release](#behavior-fixed-by-a-release)
- [This skill's scaffolder and linter](#this-skills-scaffolder-and-linter)
- [Sources](#sources)

## How to use this list

Each row is **Item**, **Status**, **Since**, **Replacement**. Never generate an item marked merged, renamed or restricted for new
work. Only items that an official source confirms are listed; **Since** says "not stated" where the source gives no version,
and the source of each row is named in its Item cell. Re-check the sources before adding a row (see
portability-and-maintenance.md). The last table is the exception: its source is this skill's own bundled tools, so it has no
external URL.

## Merged, renamed and restricted

| Item | Status | Since | Replacement |
|---|---|---|---|
| Custom commands in `.claude/commands/<name>.md` (Skills docs) | Merged into skills; existing command files keep working and Claude can invoke them; command files accept the same fields as skills except `name` and `paths` | not stated in the docs | A folder `.claude/skills/<name>/SKILL.md`; add `disable-model-invocation: true` to keep it manual-only; the docs say to prefer a skill for new work |
| The Task tool name, in settings, agent definitions and skill text (Sub-agents docs) | Renamed to Agent; existing `Task(...)` references still work as aliases | 2.1.63 | Write Agent (`Agent(subagent-name)` in permission rules, `Agent(agent_type)` in an agent's `tools`); say "sub-agent" in prose |
| Frontmatter keys other than `name`, `description`, `license`, `compatibility`, `metadata`, `allowed-tools` outside Claude Code (Skills docs) | Rejected on upload or packaging with "Unexpected key(s) in SKILL.md frontmatter" | not stated in the docs | Drop the key (`paths`, `argument-hint`, `when_to_use` and the rest) for a skill that is uploaded to claude.ai or the API; keep it only in Claude-Code-only skills |
| `allowed-tools` in the Agent Skills specification (specification page) | Marked experimental; support varies between agent products | not stated | Treat the grant as a convenience; Claude Code applies it for the invoking turn only and does not restrict tools |
| `allowed-tools` in project and personal skills under a policy that allows only managed permission rules (Skills docs) | Ignored | 2.1.282 | Put the rule in managed settings |

## Behavior fixed by a release

| Item | Status | Since | Replacement |
|---|---|---|---|
| Rules, skills, commands, agents and output styles with Windows line endings (changelog) | The header (`paths`, `name`) was ignored before the fix | 2.1.333 | Upgrade Claude Code; write new skills with LF line endings |
| A `manifest.json` file in the personal skills folder (Skills docs) | Before the fix it caused Claude Code to move the skill folders the file listed into a timestamped folder under `.trash` | 2.1.280 | Do not keep that file there; restore skills from `~/.claude/skills/.trash/` |
| The `/context` Skills row (Skills docs) | Counted the full text of every description, so it could show a value several times the configured budget | 2.1.196 | Read the row after upgrading; it now reports the listing after the budget is applied |

## This skill's scaffolder and linter

| Item | Status | Since | Replacement |
|---|---|---|---|
| `new_skill.py` choosing Python when `--lang` is omitted (this skill) | Changed: no language is the default; no `--lang` writes no script, like `--lang none` | not stated | Pass the language(s) the user picked: `--lang bash,typescript`, repeated `--lang`, or `NAME:EXT:COMMENT:RUN` |
| `new_skill.py --lang` limited to `python`, `csharp` or `none` (this skill) | Widened: any number of languages, built-in profiles with aliases, custom specs and `--profiles FILE` | not stated | `--list-langs` for the built-in names |
| `assets/templates/scripts/script.py.template` and `script.cs.template` (this skill) | Removed; merged into one generic template | not stated | `assets/templates/scripts/script.template` plus the language profiles in `assets/script-languages.json` |
| `assets/templates/scripts/csharp-isolation/` (this skill) | Moved | not stated | `assets/templates/scripts/isolation/csharp/`, copied by the C# profile |
| `lint_skill.py` checking only `.py` and `.cs` script headers and five interpreters (this skill) | Widened: any extension, a `#!` first line or any invoked `${CLAUDE_SKILL_DIR}/scripts/<file>` is a script; any command word counts for `ref-command` | not stated | Nothing to change; expect new `script-header` and `script-not-allowed` warnings for scripts in other languages |

## Sources

- https://code.claude.com/docs/en/skills
- https://code.claude.com/docs/en/sub-agents
- https://agentskills.io/specification
- https://github.com/anthropics/claude-code/blob/main/CHANGELOG.md

Verified against Claude Code 2.1.335 on 2026-12-03.
