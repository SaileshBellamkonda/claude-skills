# Pitfalls

Frequent mistakes when writing, packaging and maintaining skills, each with the fix and the reference that explains it.

Applies to: Claude Code 2.1+ skills (Agent Skills specification)

## Contents

- [How to use this list](#how-to-use-this-list)
- [Frontmatter and description](#frontmatter-and-description)
- [SKILL.md body](#skillmd-body)
- [References](#references)
- [Scripts and tool grants](#scripts-and-tool-grants)
- [Evals](#evals)
- [Portability and safety](#portability-and-safety)
- [Sources](#sources)

## How to use this list

Each row is **Mistake**, **Fix**, **Link**. Scan the category that matches the task before reviewing a skill, then run the
bundled linter: its error and warning codes cover most rows below (the code is named where one applies; every code is
described in [linting.md](linting.md)). Rows that cite a Claude Code version describe behavior fixed in that release.

## Frontmatter and description

| Mistake | Fix | Link |
|---|---|---|
| `<` or `>` in the description (a placeholder such as a path in angle brackets) | Claude Code shows them as `&lt;` and `&gt;`, and the standard forbids them; write `[x]` (lint: `description-angle-brackets`) | [description](frontmatter-and-description.md#writing-the-description) |
| `name` differs from the folder name, or has uppercase, `--` or a leading or trailing hyphen | Rename one to match; use 1-64 chars of `[a-z0-9-]` (lint: `name-mismatch`, `name-invalid`) | [name rules](frontmatter-and-description.md#name-rules) |
| A `: ` or ` #` inside an unquoted description (for example "Use when: ..."), or a value starting with `[` | The YAML no longer parses and the skill loads with no fields set; rephrase or quote the value (lint: `frontmatter-invalid`) | [parsing rules](frontmatter-and-description.md#parsing-rules) |
| A comment or blank line above the opening `---` | Frontmatter is read only when `---` is the first line; remove what precedes it (the scaffolder strips the template header for this reason) | [parsing rules](frontmatter-and-description.md#parsing-rules) |
| Keys outside `name`, `description`, `license`, `compatibility`, `metadata`, `allowed-tools` in a skill that is uploaded to claude.ai or the API | The upload fails with "Unexpected key(s) in SKILL.md frontmatter"; drop `paths`, `argument-hint` and the other Claude Code keys first (lint: `unknown-key` for undocumented ones) | [hard-error fields](frontmatter-and-description.md#fields-that-hard-error-outside-claude-code) |
| `paths` set on a skill whose first trigger touches no existing file (a new skill, a new plan) | Omit `paths`; the docs describe globs relative to the primary working directory and troubleshoot skills that do not activate, and a file that does not exist yet matches nothing | [fields](frontmatter-and-description.md#fields) |
| A vague description ("Helps with skills") or one that lists what the skill is, not when to use it | Lead with the key use case, name the topics, add "Use when ..." with the words a request would use (lint: `description-no-use-when`) | [trigger design](frontmatter-and-description.md#trigger-design) |
| An em dash or en dash in the description | Use a plain hyphen with spaces or reword; the standard forbids both (lint: `description-emdash`) | [description](frontmatter-and-description.md#writing-the-description) |
| A description plus `when_to_use` over 1,536 characters, or over 1,024 characters | Claude Code cuts it in the listing and the specification caps the description at 1,024; trim and put the key use case first (lint: `description-too-long`) | [fields](frontmatter-and-description.md#fields) |
| An unescaped dollar amount (`$5,000`) in the body | `$5` can be read as an argument placeholder; write `\$5,000` or `USD 5,000` | [substitution scope](frontmatter-and-description.md#variable-substitution-scope) |

## SKILL.md body

| Mistake | Fix | Link |
|---|---|---|
| A 400-line SKILL.md | Keep about 160-220 lines; move detail into references behind routing rows; after compaction only the first 5,000 tokens survive (lint: `body-long`, `body-too-long`) | [length budget](skill-md-body.md#length-budget) |
| Telling Claude to load or read whole folders ("read everything in references/") | Add a routing row per file with a "Load when" trigger, and end the workflow with "Load only what the task needs" | [routing table](skill-md-body.md#routing-table) |
| Generic advice ("follow best practices", "handle errors appropriately") | Replace with the concrete gotcha: the exact value, command or condition Claude gets wrong | [always-on rules](skill-md-body.md#always-on-rules) |
| Menus without defaults ("use pypdf, pdfplumber, PyMuPDF or pdf2image") | Name one default and mention the alternative in a clause with its trigger | [writing style](skill-md-body.md#writing-style) |
| A gotcha that matters every time buried in a reference | Move it to the always-on rules; Claude may not recognize the trigger for opening the file | [always-on rules](skill-md-body.md#always-on-rules) |
| A rule that must hold every single time written only as skill guidance | Claude can skip skill guidance after the first response; enforce it with a hook | [skill anatomy](skill-anatomy.md#when-a-skill-is-the-wrong-tool) |
| Not exactly three worked examples, or examples that cover one path | Keep three that show the most different paths (lint: `examples-count`) | [worked examples](skill-md-body.md#worked-examples) |

## References

| Mistake | Fix | Link |
|---|---|---|
| A reference file with no `## Sources` or no final Verified line | Add both; the last line reads `Verified against <tool> <version> on YYYY-MM-DD.` (lint: `ref-sources-missing`, `ref-verified-missing`) | [Verified line](reference-files.md#the-verified-line) |
| A Verified date bumped without re-reading the sources, or set to the day the file was scaffolded | Re-read each URL first; the date is the day it was checked | [re-verification](portability-and-maintenance.md#re-verification-cadence) |
| Sources that are blogs, forums or mirrors | List official vendor documentation, the specification, the vendor's own changelog or repository only | [Sources section](reference-files.md#sources-section) |
| A deprecation row filled from memory (version or replacement) | Keep only items an official source confirms; write "not stated" when no version is given | [mandatory files](reference-files.md#mandatory-files-and-their-table-schemas) |
| `pitfalls.md`, `deprecations.md` or `decision-guides.md` missing | Create them from the templates; lint errors on a missing one (`mandatory-reference-missing`) | [mandatory files](reference-files.md#mandatory-files-and-their-table-schemas) |
| A file under `references/` (any depth) that SKILL.md never links to | Claude only loads files a routing row points to; add a row with a "Load when" trigger, or delete the file (lint: `routing-missing`) | [routing table](skill-md-body.md#routing-table) |
| A file under `assets/templates/` missing from the SKILL.md Templates table | Add a row that links the file or names it (lint: `template-unlisted`) | [templates and scripts sections](skill-md-body.md#templates-and-scripts-sections) |
| A Verified date that is not a real day (`2026-13-45`) or is still `YYYY-MM-DD` | Set the day the sources were read; the scaffolder leaves `YYYY-MM-DD` on purpose (lint: `ref-verified-invalid-date`, `placeholder`) | [Verified line](reference-files.md#the-verified-line) |
| A routing or relative link that does not resolve | Fix the path relative to the file that holds the link (lint: `link-broken`, `ref-link-broken`) | [routing table](skill-md-body.md#routing-table) |

## Scripts and tool grants

| Mistake | Fix | Link |
|---|---|---|
| `${CLAUDE_SKILL_DIR}` used in a reference file | It is substituted only in SKILL.md and `allowed-tools`; move the runnable command to SKILL.md and describe flags in the reference (lint: `ref-command`) | [substitution scope](frontmatter-and-description.md#variable-substitution-scope) |
| A relative script path (`scripts/x.py`) in SKILL.md | The current directory is the user's project; use the skill-directory variable | [invocation](scripts.md#invocation-and-allowed-tools) |
| Running a script directly (`./x.py`, `./x.sh`) on a CRLF checkout | The carriage return after the shebang breaks execution; invoke through the interpreter (`python3 -I`, `bash`, `node`, `pwsh -File`, `dotnet run --file`) | [CRLF and shebangs](scripts.md#crlf-shebangs-and-bom) |
| The command in the body differs from the `allowed-tools` rule (flag order, interpreter, path form) | `Bash(...)` rules with the variable match the exact command the body gives; copy the rule text into the body (lint: `script-not-allowed`) | [exact match](frontmatter-and-description.md#allowed-tools-exact-match) |
| Treating one language as the house default (every skill gets a Python script) | Ask which runtime the skill's users have; pick per script, and scaffold several with `--lang a,b` when the jobs differ | [choosing a language](scripts.md#choosing-a-language) |
| A runtime the scripts need missing from Requirements and `compatibility` | List every runtime and minimum version, one per language the skill ships | [several languages](scripts.md#several-languages-in-one-skill) |
| A script that relies on the host's packages (a host `node_modules`, a user site-packages, a NuGet feed) | Use the standard library or built-ins only (`node:` imports in Node.js) | [isolation](scripts.md#isolation-from-the-host-project) |
| Running a Python script without `-I` | A neighboring module or a `PYTHON*` variable can change behavior; run `python3 -I` and keep each script one file | [Python scripts](scripts.md#python-scripts) |
| A `.js` or `.ts` script under a host `package.json` with another `type` | Node.js loads it as the wrong module kind; use `.mjs` or `.mts` | [per-language examples](scripts.md#per-language-examples) |
| `pwsh -File x.ps1` without `-NoProfile` | The user's profile scripts run first and can change behavior; run `pwsh -NoProfile -NonInteractive -File` | [per-language examples](scripts.md#per-language-examples) |
| A `go run` script expected to return 64 | `go run` reports a non-zero exit as 1; build the binary, or choose another runtime for scripts that need exact codes | [per-language examples](scripts.md#per-language-examples) |
| `dotnet run x.cs` without `--file` in a folder that holds a project | The project runs and the path becomes its argument; always use `--file` | [C# file-based apps](scripts.md#c-file-based-apps) |
| C# scripts without isolation files | The host's `Directory.Build.*`, `Directory.Packages.props` and `global.json` apply; add the five isolation files | [isolation files](scripts.md#c-isolation-files) |
| A script header, in any language, with no `Usage:` line or no exit-codes text, or exit codes other than 0, 1 and 64 | Document both in the header and use 0 ok, 1 findings, 64 usage (Python's argparse and many shell scripts exit 2 on bad usage unless changed); lint checks only that the header has a `Usage:` line and the words "exit codes" (`script-header`), the codes themselves are a review item | [exit codes](scripts.md#exit-codes) |

## Evals

| Mistake | Fix | Link |
|---|---|---|
| `trigger-evals.json` typed by hand and drifting from `evals.json` | Generate it from the evals; same count, order and text (lint: `trigger-mismatch`) | [two eval files](evals.md#two-eval-files) |
| Near misses that are not plausible (no shared keyword, or nobody would ask) | Take them from a sibling skill's territory with a real shared keyword | [near-miss design](evals.md#near-miss-design) |
| Expectations that are vague or brittle ("output is good", an exact phrase) | Write verifiable, observable checks | [expectations](evals.md#writing-expectations) |
| Tuning the description on every query and shipping the last iteration | Split about 60/40, pick the best iteration by validation pass rate | [upstream tuning](evals.md#upstream-tuning-guidance) |
| Mixing the skill-creator and `claude plugin eval` file formats | They are not interchangeable; keep `evals/evals.json` in the skill-creator format | [skill-creator](evals.md#using-skill-creator) |

## Portability and safety

| Mistake | Fix | Link |
|---|---|---|
| Repo-specific paths, names or ids leaking into a skill | Use `Contoso` and `MyProduct` and dummy paths; run lint with `--forbid` for the old repo's tokens (lint: `forbidden-match`) | [portability grep](portability-and-maintenance.md#portability-grep) |
| A hard dependency on another skill | Mention siblings conditionally and state the fallback | [cross-skill mentions](portability-and-maintenance.md#conditional-cross-skill-mentions) |
| Secrets, tokens or internal hostnames in a skill | Remove them and use a connector; everyone the skill is shared with receives its files | [secrets](portability-and-maintenance.md#secrets) |
| A zip with `SKILL.md` at the root | Zip the folder from its parent so every entry starts with the folder name | [packaging](portability-and-maintenance.md#packaging) |
| A skill folder named `synced` or `anthropic-skills*` | Pick another name; `synced` is where claude.ai skills are downloaded; the scaffolder exits 64 and lint warns (`name-reserved`) | [name rules](frontmatter-and-description.md#name-rules) |
| An absolute home path (`/home/<name>/`, `/Users/<name>/`, a Windows user-profile path (`%USERPROFILE%\...`) with a real name) in any file | Use a relative path, `~`, or a placeholder in angle brackets (lint: `absolute-path`) | [portability grep](portability-and-maintenance.md#portability-grep) |
| Placeholders (`{{...}}`, `TODO:`) left in a finished skill | Fill or delete them (lint: `placeholder`) | [placeholders](templates-and-assets.md#placeholders) |

## Sources

- https://code.claude.com/docs/en/skills
- https://agentskills.io/specification
- https://agentskills.io/skill-creation/best-practices
- https://agentskills.io/skill-creation/optimizing-descriptions
- https://agentskills.io/skill-creation/evaluating-skills
- https://claude.com/docs/skills/how-to.md
- https://learn.microsoft.com/en-us/dotnet/core/sdk/file-based-apps
- https://docs.python.org/3/using/cmdline.html
- https://nodejs.org/api/packages.html
- https://learn.microsoft.com/en-us/powershell/module/microsoft.powershell.core/about/about_pwsh
- https://pkg.go.dev/cmd/go

Verified against Claude Code 2.1.335 on 2026-12-03.
