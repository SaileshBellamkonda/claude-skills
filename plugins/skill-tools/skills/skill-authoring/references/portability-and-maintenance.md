# Portability and maintenance

Keeping a skill free of repo coupling, re-verifying it on a schedule, bumping version metadata, packaging it, and moving skills
to a central repository.

Applies to: Claude Code 2.1+ skills (Agent Skills specification)

## Contents

- [No repo coupling](#no-repo-coupling)
- [Placeholders in examples](#placeholders-in-examples)
- [Conditional cross-skill mentions](#conditional-cross-skill-mentions)
- [Portability grep](#portability-grep)
- [Re-verification cadence](#re-verification-cadence)
- [Bumping version metadata](#bumping-version-metadata)
- [Packaging](#packaging)
- [Moving skills to a central repository](#moving-skills-to-a-central-repository)
- [Secrets](#secrets)
- [Sources](#sources)

## No repo coupling

A portable skill reads the same in any repository and any session. It must not name or depend on:

- the repository, product, team or people that first needed it;
- absolute paths, home folders or machine-specific temp folders (write `~/.claude/skills` for the personal folder);
- ids from local plans, tickets or tools that a reader cannot see;
- another skill's internals, only its published behavior;
- project tools the skill does not install (a custom runner, an index server).

When the project's own conventions matter, the skill says so in its "Project conventions win" workflow step and in the
"(defaults; the project overrides them)" heading of its rules, and lets the project's files supply the specifics.

## Placeholders in examples

Use `Contoso` for organizations and `MyProduct` for products in every example, template and eval prompt. Use obvious dummy
paths (`src/Billing/Billing.csproj`) and dummy domains (`docs.contoso.example`). Never paste a real configuration, log line or
customer name.

## Conditional cross-skill mentions

Mention a sibling skill only as an optional collaborator: "use the msbuild skill's gated runner when that skill is installed;
otherwise run the command directly" or "leave compile verification to the user when no build skill is installed". The skill must
work, with a stated fallback, when the sibling is absent. Sub-agents run on `sonnet`, or `haiku` for mechanical sweeps,
never `opus` or `fable`; a skill names the alias, never a full model id.

## Portability grep

Run the linter with one `--forbid` regular expression per repo-specific token before every commit: the repository name, the
product names, local path prefixes, plan-id shapes, tool names. The linter has no built-in repo-specific patterns; the list
comes from the host project, so the skill itself stays generic. A hit anywhere in the skill (including evals and scripts) is
an error. When a project enforces its own scan of committed files, run that scan's patterns through `--forbid` as well.

One scan is built in: an absolute home path (`/home/<name>/`, `/Users/<name>/` or a Windows user-profile path
(`%USERPROFILE%\...`) with a real user name) in any text file is the warning `absolute-path`, an error under `--strict`.
A placeholder in angle brackets or braces, such as `/home/<user>/`, never fires; write that form in examples. See
[linting.md](linting.md).

## Re-verification cadence

- Re-verify every reference when the tool ships a major or minor release that touches the skill's domain, and at least every
  quarter.
- Re-verify a single file when a pitfall is reported or a deprecation lands.
- Procedure: re-read each URL in `## Sources`, update changed numbers, limits and statuses, add new deprecations (verified
  only), then update the Verified line of exactly the files you re-read.
- Never bump a Verified date without re-reading; the date is a claim that someone checked.
- Research official documentation through sub-agents when available (one per topic, on `sonnet`, asked for exact numbers
  and URLs) and read only their summaries; spot-check the claims that drive a rule.

## Bumping version metadata

| What | Where | When |
|---|---|---|
| `metadata.content-current-to` | SKILL.md frontmatter, `"<tool> <version> (YYYY-MM)"` | After a full re-verification of the skill |
| `Verified against ...` | last line of each reference | After re-reading that file's sources |
| `min-<tool>` metadata | SKILL.md frontmatter | When the skill starts needing a newer tool |
| `compatibility` | SKILL.md frontmatter | When runtimes or tool versions required change |

The metadata date and the newest Verified date should agree after a full pass; a file with an older date is a file not yet
re-read.

## Packaging

- Claude.ai and the API take a zip whose top level is the skill folder (`zip -r my-skill.zip my-skill/`, run from the parent
  folder); confirm with a listing that every entry starts with the folder name. A `SKILL.md` at the zip root is not recognized.
- Outside Claude Code only six frontmatter keys are accepted; remove `paths` and every other key first (see
  frontmatter-and-description.md).
- Validate before upload: the Agent Skills reference validator, or the plugin validator from Claude Code.
- For Claude Code distribution, commit `.claude/skills/` to version control (project scope), copy the folder into the
  personal skills folder, or put it under a plugin's `skills/` folder and share the plugin (invoked as `/plugin-name:name`).
- Managed deployment is possible through managed settings for organization-wide skills.

## Moving skills to a central repository

1. Lint with `--forbid` patterns for the old repo's names and paths; fix every hit.
2. Replace repo-specific examples with placeholders and every cross-skill reference with a conditional mention.
3. Check that no file outside the skill folder is needed (links, templates, scripts); copy the whole folder, not parts.
4. Keep one skill per folder and one commit per skill; the history of a skill should be reviewable on its own.
5. Re-run lint in the new location; the name must still equal the folder name.
6. Test with `/name` from the personal skills folder, then run the evals; compare against the previous version as a baseline.
7. If the repo keeps a committed scan, add the skill to its scope rather than exempting it.

## Secrets

Never put secrets in a skill: no API keys, passwords, tokens, internal hostnames or customer data in `SKILL.md`, references,
templates, scripts or evals. Everyone the skill is shared with receives its files. When a script must reach a service, have
Claude use a connector so each person signs in with their own account.

## Sources

- https://code.claude.com/docs/en/skills
- https://claude.com/docs/skills/how-to.md
- https://agentskills.io/specification
- https://agentskills.io/skill-creation/best-practices

Verified against Claude Code 2.1.335 on 2026-12-03.
