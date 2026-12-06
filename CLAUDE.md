# claude-skills

A Claude Code plugin marketplace. Each plugin bundles skills: `dotnet` (C#, ASP.NET Core, EF Core, MSBuild, Razor),
`node-ts` (TypeScript and Node.js tooling), `rust`, `database` (PostgreSQL), `workflow` (plan creation and execution) and
`skill-tools` (skill authoring and linting). Installation and the plugin list for people: [README.md](README.md).

## Layout

- `.claude-plugin/marketplace.json`: the marketplace; one entry per plugin.
- `plugins/<plugin>/.claude-plugin/plugin.json`: plugin manifest, including `version`.
- `plugins/<plugin>/skills/<skill>/`: `SKILL.md`, `references/`, `assets/templates/`, `scripts/`, `evals/`.
- `.claude/settings.json` registers this checkout as a local marketplace and enables `skill-tools`.

## Editing a skill

Load the `skill-tools:skill-authoring` skill first; it holds the house standard. The short version:

- `SKILL.md` stays small (about 160-220 lines, hard cap 500) and routes to reference files with "Load when" rows. Every
  reference file is linked from `SKILL.md`.
- Every reference ends with `## Sources` (official URLs only), a blank line and
  `Verified against <tool> <version> on YYYY-MM-DD.` Bump that date only after re-reading all of the file's sources.
- Portable by construction: `Contoso` and `MyProduct` in examples; no repository, product, people, ids or local paths.
- References describe commands; runnable `${CLAUDE_SKILL_DIR}` commands live only in `SKILL.md`.
- Scripts are isolated from the host project (their own `global.json`, `Directory.Build.*`, `.editorconfig` where the
  runtime needs it), small and deterministic, with `Usage:` and exit codes in the header.

## Reference folder conventions

- A platform folder holds the platform only. In `dotnet/skills/csharp/references/`, `runtime/` covers the .NET runtime,
  the BCL and `Microsoft.Extensions.*`.
- A third-party library gets `references/libs/<library>/` (for example `libs/polly/`, `libs/refit/`) and a row in the
  skill's third-party routing table; a platform file only points to it.
- Other plugins follow the same split.

## Verify

```bash
python3 -I plugins/skill-tools/skills/skill-authoring/scripts/lint_skill.py plugins/<plugin>/skills/<skill> --strict --forbid '<repo-specific token regex>'
claude plugin validate .
```

Lint to 0 errors and read every warning. C# snippets in the `dotnet` skills compile with
`dotnet run --file plugins/dotnet/skills/msbuild/scripts/verify-snippet.cs -- <file.cs> [--lang N] [--tfm netX.0]`.

## Releasing

Bump `version` in the plugin's `plugin.json` with every user-visible skill change; installed plugins update only when the
version changes. Register a new plugin in `marketplace.json` and the README.

## Commits

- Imperative subject, wrapped body, and the attribution trailer used in the existing history; one skill or one concern
  per commit.
- Never commit before the user has reviewed the change.
- `.claude/plans/` holds local plan files; do not commit them.
