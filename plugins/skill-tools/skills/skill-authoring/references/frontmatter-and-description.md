# Frontmatter and description

Every SKILL.md frontmatter field with its limits, how to write a description that triggers reliably, and what breaks
outside Claude Code.

Applies to: Claude Code 2.1+ skills (Agent Skills specification)

## Contents

- [Parsing rules](#parsing-rules)
- [Fields](#fields)
- [Name rules](#name-rules)
- [Writing the description](#writing-the-description)
- [Trigger design](#trigger-design)
- [Fields that hard-error outside Claude Code](#fields-that-hard-error-outside-claude-code)
- [Variable substitution scope](#variable-substitution-scope)
- [allowed-tools exact match](#allowed-tools-exact-match)
- [Sources](#sources)

## Parsing rules

- Frontmatter is read only when the opening `---` is the very first line of the file; a comment or blank line above it
  disables it.
- Field names must match exactly. Claude Code ignores unrecognized fields without an error.
- If the YAML does not parse, the skill still loads, but with no fields set: `/name` works while Claude cannot match the
  description. Run with `--debug` to see the parse error, or run the plugin validator on the skills folder (Claude Code
  2.1.233 or later) to list every file whose frontmatter does not parse.
- Booleans accept `true`, `false`, `yes`, `no`, `on`, `off`, `1` and `0` in any letter case.
- Write the description as a YAML plain scalar that is valid for strict parsers: no `: ` (colon and space) and no ` #`
  inside an unquoted value, no leading `[`, `{`, `*`, `&`, `!`, `|`, `>`, quote or `%`. Lead-ins such as "Use when: ..."
  break strict parsers; write "Use when ..." instead.
- Use LF line endings. A fix for skill files with CRLF line endings whose header was ignored shipped in 2.1.333 (see
  deprecations.md).

## Fields

| Field | Required | Format and limit | Notes |
|---|---|---|---|
| `name` | spec: yes | 1-64 chars, `[a-z0-9-]` | Defaults to the folder name in Claude Code; must equal the folder name |
| `description` | recommended | spec: 1-1024 chars | If omitted, Claude Code uses the first non-empty line of the body |
| `when_to_use` | no | appended to `description` | The only field name with an underscore; counts toward the 1,536-character listing cap |
| `argument-hint` | no | text such as `[issue-number]` | Autocomplete hint; not accepted outside Claude Code |
| `arguments` | no | space-separated string or YAML list | Names map to positions and are used as `$name` |
| `disable-model-invocation` | no | boolean, default `false` | `true` stops Claude loading the skill itself; also blocks subagent preloading |
| `user-invocable` | no | boolean, default `true` | `false` hides it from the `/` menu; Claude can still invoke it |
| `allowed-tools` | no | space- or comma-separated string, or YAML list | Pre-approves tools for the invoking turn only; does not restrict tools |
| `disallowed-tools` | no | same formats | Removes tools from Claude's pool while the skill is active |
| `model` | no | a `/model` value or `inherit` | Applies to the turn; with `context: fork`, the subagent's model |
| `effort` | no | `low`, `medium`, `high`, `xhigh`, `max` | Depends on the model; does not override the effort environment variable |
| `context` | no | only `fork` | Runs the skill in a subagent |
| `agent` | no | `Explore`, `Plan`, `general-purpose` or a custom agent | The subagent type for `context: fork`; defaults to `general-purpose` |
| `background` | no | boolean, default `true` | Only with `context: fork`; `false` waits for the result |
| `hooks` | no | YAML map keyed by event name | Hooks scoped to the skill |
| `paths` | no | glob patterns, comma-separated string or YAML list | Relative to the primary working directory |
| `shell` | no | `bash` or `powershell` | For inline shell blocks in the body |
| `license` | no | short name or bundled file name | Accepted, not acted on |
| `compatibility` | no | 1-500 chars | What the skill needs to run; accepted, not acted on |
| `metadata` | no | map of string keys to string values | Free-form; a non-map value is dropped. House keys: `content-current-to`, `min-<tool>` per runtime the scripts need, such as `min-node: "22.18"` or `min-python: "3.10"` |

House defaults: always set `name`, `description`, `compatibility`, `metadata.content-current-to` (for example
`"Claude Code 2.1.335 (2026-12)"`) and, when the skill ships scripts, `allowed-tools`. Omit `paths`: the docs describe it
as file globs and give a troubleshooting entry for a skill that does not activate, and a skill whose first trigger touches
no existing file (a new plan, a new skill) matches nothing yet.

## Name rules

- 1-64 characters, lowercase letters, digits and single hyphens; no leading, trailing or double hyphen; equal to the
  folder name.
- Claude Code refuses a name containing zero-width or control characters, private-use or unassigned characters,
  direction-changing characters, a blank other than one plain space between words, or `<` or `>`.
- Reserved folder names: `synced` (Claude Code downloads claude.ai skills into `~/.claude/skills/synced/`) and, by house
  standard, `anthropic-skills*`. The scaffolder refuses them with exit 64; lint warns (`name-reserved`).
- Prefer a verb-led or topic-led noun phrase (`skill-authoring`, `plan-create`); avoid a name that matches a sibling's.

## Writing the description

The description is the only text Claude reads before deciding to load the skill, so it carries the whole trigger burden.

House shape: "Verb, verb and verb X - topic, topic, topic. [What the scripts do.] Use when ...".

- One line, at most 1,024 characters; Claude Code truncates description plus `when_to_use` at 1,536 in the listing, so put
  the key use case first.
- Plain hyphen with spaces, no em dash (U+2014) or en dash (U+2013), no colon-led lists. Lint warns about either dash in
  the description (`description-emdash`).
- No `<` or `>`: Claude Code shows them as `&lt;` and `&gt;`; write `[x]` for a placeholder.
- Imperative and intent-led: describe what the user is trying to achieve, then when to act ("Use when creating, reviewing
  or fixing ..."), not how the skill works inside.
- Include the words a request would use, including requests that never name the domain.
- Cover scope and boundary: name what is in, and let the sibling skills' territory stay out.
- Re-count the length after every edit; descriptions grow during tuning.

Before and after:

```yaml
# weak: no trigger words, no boundary
description: Helps with skills.

# strong: what, topics, scripts, when
description: Scaffold, write, lint and evaluate Claude Code skills - frontmatter, routing, references, templates and evals. Use when creating a skill, adding references, or reviewing a skill against the standard.
```

## Trigger design

- Agents consult skills mainly for tasks beyond what they can do with basic tools; a trivial one-step request may not
  trigger even a perfect description.
- Write 8-10 should-trigger and 8-10 should-not-trigger queries when tuning (see evals.md); negatives that share keywords
  with the skill test precision.
- Fix a missed trigger by widening the category, not by pasting the failed query's words; fix a false trigger by naming the
  boundary.
- If the skill triggers too often, make the description more specific or set `disable-model-invocation: true`.
- A rule that must hold every time does not belong in a skill's trigger path; use a hook.

## Fields that hard-error outside Claude Code

Outside Claude Code (claude.ai upload, the Skills API, packaging) only six fields are accepted: `name`, `description`,
`license`, `compatibility`, `metadata`, `allowed-tools`. Any other key fails with a message of this form:
`Unexpected key(s) in SKILL.md frontmatter: argument-hint. Allowed properties are: allowed-tools, compatibility,
description, license, metadata, name`. The house skills use only those six keys, plus `paths` where a skill is bound to
file types. Remove `paths` and every Claude-Code-only key before uploading elsewhere.

## Variable substitution scope

Claude Code substitutes `${CLAUDE_SKILL_DIR}` and `${CLAUDE_PROJECT_DIR}` in exactly two places: the markdown content of
`SKILL.md`, and Bash rules in the `allowed-tools` frontmatter. A file read later (a reference, a template) keeps the
literal text. So every runnable command lives in `SKILL.md`, and reference files describe flags and behavior only.

- Other variables: `$ARGUMENTS`, `$ARGUMENTS[N]`, `$N`, `$name`, `${CLAUDE_SESSION_ID}`, `${CLAUDE_EFFORT}`; plugin skills
  also get `${CLAUDE_PLUGIN_ROOT}` and `${CLAUDE_PLUGIN_DATA}`.
- Escape a literal dollar sign with a backslash (`\$5,000`) in the body, and keep the backslash out of the description;
  otherwise `$5` can be read as an argument placeholder.
- In claude.ai chat the whole skill folder is copied into a sandbox, so keep a script path readable relative to
  `SKILL.md` as well when the skill must run there.

## allowed-tools exact match

`allowed-tools` pre-approves tools for the turn that invoked the skill; the grant clears on the next user message and does
not restrict which tools remain callable. A Bash rule containing `${CLAUDE_SKILL_DIR}` matches the exact command the skill
body tells Claude to run. So:

- Write the command in the body character for character as in the rule (interpreter, flags, path, then arguments); the
  trailing ` *` in the rule covers the arguments.
- One rule per script; a wildcard before the path would approve more than intended.
- Under managed settings that allow only managed permission rules (Claude Code 2.1.282 or later), `allowed-tools` is ignored
  in project and personal skills.
- `Skill(name)` matches exactly; `Skill(name *)` matches as a prefix.

## Sources

- https://code.claude.com/docs/en/skills
- https://agentskills.io/specification
- https://agentskills.io/skill-creation/optimizing-descriptions
- https://claude.com/docs/skills/how-to.md

Verified against Claude Code 2.1.335 on 2026-12-03.
