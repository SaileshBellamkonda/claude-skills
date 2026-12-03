# Linting

Every code the bundled linter reports, with its level, what it checks and the usual fix, plus the command-line flags and
exit codes.

Applies to: the bundled `lint_skill.py` and Claude Code 2.1+ skills (Agent Skills specification)

## Contents

- [Command line](#command-line)
- [Output and exit codes](#output-and-exit-codes)
- [Error codes](#error-codes)
- [Warning codes](#warning-codes)
- [Working through a report](#working-through-a-report)
- [Sources](#sources)

## Command line

The linter reads each skill folder as plain text: nothing in it is imported or executed. The linter itself needs Python 3.10
and the standard library only; the skills it checks can ship scripts in any language. Run it through `python3 -I` exactly
as `SKILL.md` and its `allowed-tools` rule write the command.

| Argument | Meaning |
|---|---|
| `<skill-dir>...` | One or more skill folders (the folder that holds `SKILL.md`); each is linted on its own and the findings are grouped per skill |
| `--forbid REGEX` | Error `forbidden-match` for every line of any text file in the skill that matches the regular expression (Python syntax); repeat for several patterns. No repo-specific pattern is built in; the host project supplies them |
| `--strict` | Report every warning as an error, so the exit code is 1 on any finding |
| `--json` | Print one JSON document instead of text lines |

Without `--strict`, warnings never change the exit code. Run the linter with `--strict` as the last step before a commit; the
default run is for working through a report.

## Output and exit codes

Text output is one line per finding, `LEVEL code path:line: message`, sorted by path and line, then a summary line
`Summary: N error(s), M warning(s) in K skill(s)`. With `--json` the document is `{"findings": [...], "summary": {...}}`:
each finding has `level`, `code`, `path`, `line` and `message`; the summary has `errors`, `warnings` and `skills`. Under
`--strict` a warning is reported with level `ERROR`.

| Exit code | Meaning |
|---|---|
| 0 | no errors, and no warnings when `--strict` is set |
| 1 | at least one error (or, under `--strict`, any finding) |
| 64 | usage error: unknown option, a folder that does not exist, an invalid `--forbid` regular expression |

## Error codes

The level column reads default level, then level under `--strict`.

| Code | Level | What it checks | Usual fix |
|---|---|---|---|
| `skill-md-missing` | error / error | The folder has no `SKILL.md` | Create it, or pass the folder that holds it |
| `frontmatter-missing` | error / error | Line 1 of `SKILL.md` is not `---` | Put the opening `---` first; remove any comment or blank line above it |
| `frontmatter-invalid` | error / error | The frontmatter is not closed by `---`, or the linter's YAML subset rejects it: a duplicate key, a tab indent, an unterminated quote, ` #` or `: ` inside a plain value, a flow map, nesting deeper than one level, a list item without `- ` | Quote or rephrase the value; keep `metadata` one level deep |
| `name-invalid` | error / error | `name` is missing, empty, longer than 64 characters or not `[a-z0-9-]` with single hyphens | Rewrite it as 1-64 lowercase letters, digits and single hyphens |
| `name-mismatch` | error / error | `name` differs from the folder name | Rename the folder or the field so they are equal |
| `description-empty` | error / error | `description` is missing or blank | Write one line that says what and when |
| `description-too-long` | error / error | `description` is over 1,024 characters | Trim; put the key use case first |
| `description-angle-brackets` | error / error | `description` contains `<` or `>` | Write `[x]` for a placeholder |
| `body-too-long` | error / error | The body after the frontmatter is over 500 lines | Move detail into references behind routing rows |
| `link-broken` | error / error | A relative markdown link in `SKILL.md` (outside code) points to a missing file or folder | Fix the path, relative to `SKILL.md` |
| `mandatory-reference-missing` | error / error | `references/` has no top-level `pitfalls.md`, `deprecations.md` or `decision-guides.md` | Create the missing file from its template |
| `ref-sources-missing` | error / error | A `.md` file under `references/` (any depth) is empty or has no `## Sources` section | Add `## Sources` with official URLs |
| `ref-verified-missing` | error / error | The last non-empty line of a reference is not `Verified against <tool> <version> on YYYY-MM-DD.`, or that line comes before `## Sources` | Make the Verified line the last line, after Sources |
| `ref-verified-invalid-date` | error / error | The Verified date has the `YYYY-MM-DD` shape but is not a real calendar date (`2026-13-45`) | Set the day the sources were read |
| `evals-missing` | error / error | `evals/evals.json` does not exist | Create it from the evals template |
| `evals-invalid` | error / error | Invalid JSON; top level not an object; `skill_name` not equal to `name`; `evals` not a non-empty array; an eval not an object; `id` not an integer; `prompt` or `expected_output` not a non-empty string; `should_trigger` not a boolean; `files` or `expectations` not an array of strings. A missing `files` or `expectations` key is the same code as a warning | Repair the field the message names |
| `trigger-evals-missing` | error / error | `evals/trigger-evals.json` does not exist | Generate it from the evals |
| `trigger-evals-invalid` | error / error | Invalid JSON, not an array, or an entry without a string `query` and a boolean `should_trigger` | Repair the entry the message names |
| `trigger-mismatch` | error / error | The trigger file has another count than the evals, or entry N differs from eval N in `query` or `should_trigger` | Regenerate the trigger file from the evals |
| `forbidden-match` | error / error | A line of a text file matches a `--forbid` pattern | Rewrite the line with `Contoso` and `MyProduct` placeholders |

## Warning codes

Every warning is an error under `--strict`. Unless the row says otherwise, a warning is fixed in the file and line it names.

| Code | Level | What it checks | Usual fix |
|---|---|---|---|
| `bom` | warning / error | `SKILL.md` starts with a UTF-8 byte-order mark | Save without a BOM so `---` is the first thing in the file |
| `unknown-key` | warning / error | A frontmatter key outside the documented Claude Code and Agent Skills fields (`name`, `description`, `when_to_use`, `argument-hint`, `arguments`, `disable-model-invocation`, `user-invocable`, `allowed-tools`, `disallowed-tools`, `model`, `effort`, `context`, `agent`, `background`, `hooks`, `paths`, `shell`, `metadata`, `license`, `compatibility`) | Correct the spelling or remove the key; claude.ai upload rejects unknown keys |
| `name-reserved` | warning / error | `name` or the folder is `synced` or starts with `anthropic-skills` | Choose another name |
| `description-multiline` | warning / error | The description is a folded or literal block, or spans several lines | Make it one plain or quoted line |
| `description-no-use-when` | warning / error | The description has no "Use when" clause (any letter case) | Add a trigger clause with the words a request would use |
| `description-emdash` | warning / error | The description contains an em dash (U+2014) or an en dash (U+2013) | Use a plain hyphen with spaces, or reword |
| `listing-truncated` | warning / error | `description` plus `when_to_use` is over 1,536 characters | Trim; the listing cuts the rest |
| `compatibility-too-long` | warning / error | `compatibility` is over 500 characters | Shorten it to what the skill needs to run |
| `metadata-invalid` | warning / error | `metadata` is not a map of string keys to string values | Write a block map such as `content-current-to: "..."` |
| `body-long` | warning / error | The body is over 250 lines | Aim for about 160-220 lines; move detail into references |
| `examples-count` | warning / error | There is no `## Worked examples` section, or it holds a number of `**N. ...` examples other than three | Keep exactly three examples |
| `script-not-allowed` | warning / error | `SKILL.md` writes a `${CLAUDE_SKILL_DIR}/scripts/<file>` path (any file name or extension, any interpreter or none, subfolders included) on a line that holds no `allowed-tools` Bash rule's command written the same way | Copy the rule text into the body character for character |
| `routing-missing` | warning / error | A file under `references/`, at any depth, that no link in `SKILL.md` points to; a link to a folder covers the files below it | Add a routing row with a "Load when" trigger, or delete the file |
| `template-unlisted` | warning / error | A file under `assets/templates/`, at any depth, that the `SKILL.md` Templates section mentions neither by link nor by name | Add a `Template` and `Purpose` row for it |
| `sources-empty` | warning / error | A reference's `## Sources` section lists no URL | List the official URLs that were read |
| `ref-frontmatter` | warning / error | A reference file starts with `---` | Remove the frontmatter; references carry none |
| `ref-layout` | warning / error | A reference has no `Applies to:` line in its first 12 lines, or no `## Contents` section | Follow the reference layout |
| `ref-command` | warning / error | A reference holds a runnable `${CLAUDE_SKILL_DIR}` script command (the variable is not substituted there): the variable followed by `/scripts/` after any command word or flag or at the start of a line, or any concrete `${CLAUDE_SKILL_DIR}/scripts/<file>` path | Move the command to `SKILL.md` and describe the flags in the reference |
| `ref-link-broken` | warning / error | A relative markdown link in a reference points to a missing file or folder | Fix the path, relative to that reference |
| `eval-split` | warning / error | The evals hold fewer than 5 or more than 7 should-trigger cases, or fewer than 3 or more than 5 near misses | Rebalance toward about 6 and 4 |
| `eval-id-sequence` | warning / error | Eval ids are not 1..N in file order | Renumber the ids |
| `eval-name-format` | warning / error | `eval_name` is missing or not lowercase words (`[a-z0-9 -]`) | Write lowercase words such as `near miss csv quoting` |
| `evals-invalid` | warning / error | A missing `files` or `expectations` key in an eval (the other causes are errors) | Add the key as an array |
| `placeholder` | warning / error | A `{{NAME}}` marker, or `TODO`, `FIXME` or `TBD` followed by a colon, parenthesis, bracket or the line end, in a `.md` or `.json` file outside code spans, `assets/` and `scripts/`; also a Verified date that is still the literal `YYYY-MM-DD` | Fill it, delete it, or move the mention into backticks |
| `script-header` | warning / error | A script, in any language, whose first 60 lines have no `Usage:` line, or do not contain the words "exit code" or "exit codes" in any letter case; the check ignores the comment syntax. A script is a top-level file in `scripts/` with a common script extension (`.sh`, `.py`, `.mjs`, `.ts`, `.ps1`, `.cs`, `.go`, `.rb`, `.pl` and others) or a `#!` first line, or any file below `scripts/` that `SKILL.md` or `allowed-tools` names as `${CLAUDE_SKILL_DIR}/scripts/<file>`; configuration files such as `global.json` are not scripts. The linter does not check which codes the script returns | Add `Usage:` and the exit codes (0 ok, 1 findings, 64 usage) to the header |
| `absolute-path` | warning / error | An absolute home path in any text file of the skill: `/home/<name>/`, `/Users/<name>/` or a Windows user-profile path (`%USERPROFILE%\...`) followed by a real user name. A placeholder in angle brackets or braces, or a path inside a URL, never matches | Use a relative path, `~`, or a placeholder such as `/home/<user>/` |

## Working through a report

1. Run the linter without `--strict` and fix every error first; an error is a broken skill, a warning a standard not met.
2. Read every warning. A scaffolded skill starts with `placeholder` and `sources-empty` warnings by design; each stands for
   content only the author can write, including the Verified date after the sources are read.
3. Fix at the source: `routing-missing` and `template-unlisted` are fixed in `SKILL.md`, not by moving the file.
4. Repeat until the run reports 0 errors, then run it with `--strict` and the project's `--forbid` patterns before
   committing. A warning that stays on purpose is reported to the reviewer.

## Sources

- https://code.claude.com/docs/en/skills
- https://agentskills.io/specification
- https://agentskills.io/skill-creation/best-practices
- https://claude.com/docs/skills/how-to.md
- https://docs.python.org/3/library/datetime.html

Verified against Claude Code 2.1.335 on 2026-12-03.
