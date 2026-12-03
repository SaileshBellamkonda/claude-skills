# oxlint decision guides

How to choose between the config formats, rule sets, severity gates, type-aware modes, fix levels, output formats and ESLint migration paths oxlint offers, with a default for each choice.

Applies to: oxlint 1.90.0, oxlint-tsgolint 7.0.2005

## Contents

- [How to use these guides](#how-to-use-these-guides)
- [Config file format](#config-file-format)
- [Which rule categories to enable](#which-rule-categories-to-enable)
- [How findings fail the build](#how-findings-fail-the-build)
- [Where a plugin is enabled](#where-a-plugin-is-enabled)
- [One config, overrides or nested configs](#one-config-overrides-or-nested-configs)
- [Ignore files or exclude them from an override](#ignore-files-or-exclude-them-from-an-override)
- [How to silence a diagnostic](#how-to-silence-a-diagnostic)
- [Type-aware mode: where to switch it on](#type-aware-mode-where-to-switch-it-on)
- [Which type-aware rules to turn on](#which-type-aware-rules-to-turn-on)
- [Type diagnostics: oxlint or tsc](#type-diagnostics-oxlint-or-tsc)
- [Fix level](#fix-level)
- [Output format](#output-format)
- [Where lint runs](#where-lint-runs)
- [Native rule, JS plugin or ESLint](#native-rule-js-plugin-or-eslint)
- [Migration path from ESLint](#migration-path-from-eslint)
- [Lint-performance notes](#lint-performance-notes)
- [Sources](#sources)

## How to use these guides

Each table is **Options**, **Choose when**, **Avoid when**, **Link**. The first row is the default; pick another only
when its "Choose when" holds. A working config already in the repository wins over these defaults: change it only for a
stated reason. Rule lists, flag tables and option shapes live in the linked files; these tables only route to them.

## Config file format

| Options | Choose when | Avoid when | Link |
|---|---|---|---|
| `.oxlintrc.json` (comments and trailing commas accepted) | The config is static, or oxlint runs as the standalone binary | Config must be computed, or must extend config objects imported from a shared package | [config files](config.md#config-files-and-discovery) |
| `.oxlintrc.jsonc` (since 1.52) | The file carries comments and editors or tools that choose a parser by extension should treat it as JSONC | The project pins oxlint older than 1.52 | [config files](config.md#config-files-and-discovery) |
| `oxlint.config.ts` with `defineConfig` (since 1.43) | Config is computed, or `extends` must take imported config objects instead of file paths; Node.js 22.18 or later is available | Standalone binary, older Node.js, or a stable surface is required: it is listed as experimental | [oxlint.config.ts](config.md#oxlintconfigts), [experimental list](deprecations.md#experimental--unstable-at-190-use-with-care) |

## Which rule categories to enable

| Options | Choose when | Avoid when | Link |
|---|---|---|---|
| `correctness` only (the default) | Adopting oxlint on an existing codebase: only outright wrong or useless code is reported | You expect findings to fail CI: at the default `warn` severity the exit code stays 0 | [categories](rules-by-plugin.md#categories) |
| `correctness` + `suspicious` at `error` | The codebase is clean or new, and "most likely wrong" code must fail the build | A large legacy codebase on the first run: start at `warn` and promote later | [categories in config](config.md#categories) |
| `perf` at `warn` | You want speed hints that never fail a plain `oxlint` run | CI runs `--deny-warnings`: every perf hit then fails the build | [exit codes](cli-and-ci.md#exit-codes-and-warning-gates) |
| Individual `pedantic`, `style` or `restriction` rules (e.g. `eqeqeq`, `no-console`) | One specific opinionated rule is wanted | Enabling the whole category: it produces many opinionated hits | [eslint core rules](rules-by-plugin.md#eslint-core) |
| `nursery` rules | Evaluating one unstable rule locally | CI or shared config: nursery rules are unstable | [categories in config](config.md#categories) |

A category only applies to plugins that are enabled; see [where a plugin is enabled](#where-a-plugin-is-enabled).
An entry in `rules` wins over a category.

## How findings fail the build

| Options | Choose when | Avoid when | Link |
|---|---|---|---|
| Severity `error` in `categories` or `rules` | The finding must fail every run, local and CI | The rule is still being adopted and existing hits are not fixed yet | [rules and severities](config.md#rules-and-severities) |
| `--deny-warnings` or `options.denyWarnings` (since 1.52) | Warnings are tolerated locally but CI must be clean | CI relies on `warn` as a non-blocking tier: every warning would fail | [exit codes](cli-and-ci.md#exit-codes-and-warning-gates) |
| `--max-warnings <n>` or `options.maxWarnings` (since 1.52) | Existing warnings are tolerated up to a fixed count that is lowered over time | The target is zero warnings: `--deny-warnings` states that directly | [exit codes](cli-and-ci.md#exit-codes-and-warning-gates) |
| `--quiet` | Output should list errors only, warnings hidden | You need warnings visible to triage them | [flags](cli-and-ci.md#flags) |

CI that stays green despite findings is almost always the default `warn` severity; see
[CI and exit codes](pitfalls.md#ci-and-exit-codes).

## Where a plugin is enabled

| Options | Choose when | Avoid when | Link |
|---|---|---|---|
| Top-level `plugins` listing the full set | A plugin's rules apply project-wide (`import`, `node`, `promise`) | The list omits `typescript`, `unicorn` or `oxc`: setting `plugins` replaces the default set | [plugins](config.md#plugins) |
| `plugins` inside an `overrides` entry | A plugin is wanted only for a glob, e.g. `vitest` for test files; list the base set plus the extra one, because the override replaces the list for matching files | The override omits a base plugin whose rules the matching files still need | [overrides](config.md#overrides) |
| `vitest` plugin | Tests run on Vitest | Tests run on Jest | [vitest / jest](rules-by-plugin.md#vitest--jest) |
| `jest` plugin | Tests run on Jest | Tests run on Vitest | [vitest / jest](rules-by-plugin.md#vitest--jest) |
| A CLI plugin flag (`--import-plugin`, `--node-plugin`, ...) | One-off local run or experiment | Anything the editor, CI or teammates must reproduce: the flag is not stored in the config | [flags](cli-and-ci.md#flags) |

A rule from a plugin that is not enabled is dropped without a warning; see
[rules that silently do nothing](pitfalls.md#rules-that-silently-do-nothing).

## One config, overrides or nested configs

| Options | Choose when | Avoid when | Link |
|---|---|---|---|
| One root config with `overrides` | Different rules per glob in one repository (tests, scripts, config files) | A package needs `categories`, `ignorePatterns` or `settings` of its own: overrides cannot carry them | [overrides](config.md#overrides) |
| A nested config per package that `extends` the root | A package needs keys overrides cannot carry, or its owners maintain their own file | The nested file has no `extends`: it replaces the parent config, so root rules vanish. `options` belong to the root config only | [extends](config.md#extends), [nested configs](pitfalls.md#nested-configs-and-extends) |
| One root config plus `--disable-nested-config` | Exactly one config must apply everywhere and stray nested files must be ignored | Packages rely on their own nested configs | [flags](cli-and-ci.md#flags) |

## Ignore files or exclude them from an override

| Options | Choose when | Avoid when | Link |
|---|---|---|---|
| `ignorePatterns` in the config | Files are never linted for anyone: `dist`, generated code, `*.d.ts` | The files should only skip one override's rules | [ignorePatterns](config.md#ignorepatterns) |
| `.gitignore` entries | Build output is already ignored by git; oxlint respects `.gitignore` | `node_modules` or `dist` is not in any ignore file: then nothing excludes them | [file selection](pitfalls.md#file-selection) |
| `excludeFiles` inside an override | One override must skip some files while the rest of the config still lints them | The files must not be linted at all: `excludeFiles` is not a global ignore | [overrides](config.md#overrides) |
| `--ignore-pattern` or `--ignore-path` | A script or one-off run needs extra ignores, or an existing `.eslintignore`-format file is reused | A permanent project rule: it belongs in the config | [flags](cli-and-ci.md#flags) |

## How to silence a diagnostic

| Options | Choose when | Avoid when | Link |
|---|---|---|---|
| `oxlint-disable-next-line <rule>` or `oxlint-disable-line <rule>` | One known exception on a single line | The same rule fires across a file or glob | [disable comments](cli-and-ci.md#disable-comments) |
| `oxlint-disable <rule>` ... `oxlint-enable <rule>` | A contiguous region (a vendored snippet, a generated block) | A single line, or no matching `oxlint-enable` follows: the rule then stays off until the end of the file | [disable comments](cli-and-ci.md#disable-comments) |
| An override with the rule set to `off` | The rule does not fit a glob (e.g. `typescript/no-explicit-any` in tests) | One isolated line | [overrides](config.md#overrides) |
| `oxlint-disable` with no rule names | A whole file must be exempt and it cannot go in `ignorePatterns` | Anything else: it disables every rule from that point on | [disable comments](cli-and-ci.md#disable-comments) |
| Existing `eslint-disable*` comments | Mid-migration: they are honored by default | Migration is done: set `options.respectEslintDisableDirectives` to `false` (since 1.62) | [disable comments](cli-and-ci.md#disable-comments) |

Directives turn rules on or off but cannot change rule options; options belong in the config. Find stale directives with
`--report-unused-disable-directives` or `options.reportUnusedDisableDirectives`.

## Type-aware mode: where to switch it on

| Options | Choose when | Avoid when | Link |
|---|---|---|---|
| `options.typeAware: true` in the root config (since 1.51) | Every run (CLI, editor, CI) should include type-aware rules | A nested config is the only place it is set: `options` are root-only. Or `oxlint-tsgolint` is not installed | [install and enable](type-aware.md#install-and-enable) |
| `--type-aware` on selected runs only | Type-aware rules are wanted in one place, e.g. a CI job, while pre-commit stays fast | Local runs must match CI: a plain `oxlint` skips type-aware rules silently | [install and enable](type-aware.md#install-and-enable) |
| Neither (syntax-only) | No type-aware rule is wanted, or the tsconfigs cannot resolve types yet | A `typescript/no-floating-promises` or similar entry is set to `error`: it never fires | [rules that silently do nothing](pitfalls.md#rules-that-silently-do-nothing) |
| VS Code `oxc.typeAware` setting | The editor must differ from the config, e.g. off in the editor for speed | The config already says what you want: when the setting is unset, the editor follows `options.typeAware` | [editors and LSP](cli-and-ci.md#editors-and-lsp) |

## Which type-aware rules to turn on

| Options | Choose when | Avoid when | Link |
|---|---|---|---|
| The default set (the `correctness` type-aware rules, e.g. `no-floating-promises`, `await-thenable`) | Type-aware mode was just enabled; nothing else needs configuring | You also want `no-misused-promises` or the `no-unsafe-*` rules: they are pedantic and off by default | [type-aware rules](type-aware.md#type-aware-rules-61) |
| `no-misused-promises` plus `no-floating-promises` at `error` | Async-heavy Node code where unawaited or mis-passed promises are the main bug source | Callback-style code that cannot adopt `checksVoidReturn` yet: tune its options first | [rule options](type-aware.md#rule-options-common) |
| The `no-unsafe-*` family at `error` | The codebase avoids `any` and every dependency's types resolve | Types are unresolved (missing `@types/node`, unbuilt workspace packages): the `error` type floods the output | [tsconfig requirements](type-aware.md#tsconfig-requirements), [type-aware problems](pitfalls.md#type-aware-problems) |
| `prefer-nullish-coalescing`, `strict-boolean-expressions`, `no-unnecessary-condition` | The tsconfig has `"strict": true` | `strictNullChecks` is off: these rules misbehave | [tsconfig requirements](type-aware.md#tsconfig-requirements) |
| Nursery type-aware rules (`no-unnecessary-condition`, `prefer-optional-chain`) | Evaluating them locally | Shared config or CI: nursery rules are unstable | [typescript rules](rules-by-plugin.md#typescript) |

## Type diagnostics: oxlint or tsc

| Options | Choose when | Avoid when | Link |
|---|---|---|---|
| `tsc --noEmit` kept as its own CI step | Whole-project type checking or declaration emit is needed | You need TypeScript errors in the same pass as lint output and nothing else | [type checking](type-aware.md#type-checking---type-check) |
| `--type-check` together with `--type-aware` (or `options.typeCheck`, since 1.51) | TypeScript compiler errors should appear next to lint results for the files oxlint lints | It is meant to replace `tsc`: it checks only linted files. Or type-aware mode is off: `--type-check` alone is an error (since 1.52) | [type checking](type-aware.md#type-checking---type-check), [experimental list](deprecations.md#experimental--unstable-at-190-use-with-care) |

## Fix level

| Options | Choose when | Avoid when | Link |
|---|---|---|---|
| `--fix` | Routine runs, pre-commit and editor save: safe fixes only | You expect every finding to be fixed: some rules offer only suggestions or dangerous fixes | [fixing](cli-and-ci.md#fixing) |
| `--fix-suggestions` | A person reviews the diff afterwards; suggestions may change behavior | Unattended runs such as pre-commit | [fixing](cli-and-ci.md#fixing) |
| `--fix-dangerously` | A one-off cleanup with tests and a reviewed diff; it applies dangerous fixes and suggestions | Anything automatic. Some rules ship only dangerous fixes (e.g. `prefer-optional-chain`) | [fixing](cli-and-ci.md#fixing) |
| Editor fix on save (`source.fixAll.oxc`) | Safe fixes should apply while typing and saving | You expect suggestions to apply on save: fixAll stopped applying them in 1.64 | [editors and LSP](cli-and-ci.md#editors-and-lsp) |

Type-aware fixes also need type-aware mode on the same run.

## Output format

| Options | Choose when | Avoid when | Link |
|---|---|---|---|
| `default` (or `stylish`) | A person reads the terminal | A tool parses the output | [output formats](cli-and-ci.md#output-formats) |
| `github` (selected automatically in GitHub Actions since 1.52) | CI runs on GitHub Actions and inline annotations are wanted: no flag needed | A script parses the CI log as plain text: pass `-f` explicitly | [output formats](cli-and-ci.md#output-formats) |
| `sarif` (since 1.63) | Results are uploaded to GitHub code scanning | Annotations alone are enough | [CI](cli-and-ci.md#ci) |
| `gitlab` | GitLab Code Quality reports; pass `-f gitlab` because it is not auto-enabled since 1.61 | The pipeline is not on GitLab | [CI](cli-and-ci.md#ci) |
| `junit` or `checkstyle` | A CI dashboard already ingests that format | No consumer exists for it | [output formats](cli-and-ci.md#output-formats) |
| `json` | Custom tooling needs structured diagnostics | A person reads it | [output formats](cli-and-ci.md#output-formats) |
| `agent` (since 1.63; auto-selected for detected AI agents since 1.66) | An agent session wants one line per diagnostic | A script expects the default layout under an agent: pass `-f default` | [CI and exit codes](pitfalls.md#ci-and-exit-codes) |

## Where lint runs

| Options | Choose when | Avoid when | Link |
|---|---|---|---|
| A CI step (`oxlint --deny-warnings`) | Always: it is the authoritative gate | Type-aware rules in a monorepo whose packages are not built first | [CI](cli-and-ci.md#ci) |
| The editor through `oxlint --lsp` (VS Code extension `oxc.oxc-vscode`) | You want diagnostics and safe fixes while editing | `oxlint` is installed only globally: editors run the project's local binary | [editors and LSP](cli-and-ci.md#editors-and-lsp) |
| lint-staged with `oxlint --fix --no-error-on-unmatched-pattern` | Fast syntax-only checks on staged files | Type-aware rules: even a few files build the whole tsconfig program | [CI](cli-and-ci.md#ci) |

## Native rule, JS plugin or ESLint

| Options | Choose when | Avoid when | Link |
|---|---|---|---|
| A native plugin rule (`typescript/`, `unicorn/`, `import/`, ...) | The rule exists; confirm with `oxlint --rules` | The rule is not built in (e.g. `import/order`, `import/no-unresolved`, `typescript/naming-convention`) | [rules by plugin](rules-by-plugin.md#how-to-look-rules-up) |
| `jsPlugins` (an ESLint-compatible plugin run in Node) | A needed rule has no native version and the plugin is plain rule code | The rule needs type information or a custom parser (Svelte, Vue, Angular), or a native version of the same rule exists. Also when semver stability is required: `jsPlugins` is alpha | [jsPlugins](config.md#jsplugins) |
| ESLint kept alongside oxlint | Rules that need type information or a parser JS plugins lack must stay in ESLint | Every rule in use is covered by oxlint or a JS plugin | [migrating from ESLint](cli-and-ci.md#migrating-from-eslint) |

## Migration path from ESLint

| Options | Choose when | Avoid when | Link |
|---|---|---|---|
| `npx @oxlint/migrate`, then remove ESLint | An ESLint flat config exists and `--details` lists few unmigrated rules | Only a legacy `.eslintrc.*` exists: convert it with `@eslint/migrate-config` first | [migrating from ESLint](cli-and-ci.md#migrating-from-eslint) |
| `@oxlint/migrate --merge` | A `.oxlintrc.json` already exists and must keep its entries | Starting fresh: a plain run writes the file | [migrating from ESLint](cli-and-ci.md#migrating-from-eslint) |
| `@oxlint/migrate --type-aware` | The ESLint setup uses typescript-eslint type-aware rules | `oxlint-tsgolint` is not installed or the tsconfigs cannot resolve types | [type-aware linting](type-aware.md#install-and-enable) |
| Transitional: `oxlint && eslint` with `eslint-plugin-oxlint` | Some rules or plugins have no oxlint equivalent yet; run oxlint first because it is faster | Nothing is left for ESLint to do | [migrating from ESLint](cli-and-ci.md#migrating-from-eslint) |
| `--js-plugins=false` on the migrate command | Carrying ESLint plugins over as `jsPlugins` is not wanted | The plugins' rules have no native equivalent and must keep running | [jsPlugins](config.md#jsplugins) |

Local plugins imported by path are not migrated automatically; add them to `jsPlugins` by hand.

## Lint-performance notes

- **Type-aware cost follows program size.** Keep tsconfig `include` narrow; see
  [tsconfig requirements](type-aware.md#tsconfig-requirements). Very large codebases can use a lot of memory.
- **Find the slow rules before dropping any.** `--debug=timings` and `OXC_LOG=debug` are described in
  [performance and debugging](type-aware.md#performance-and-debugging).
- **Type-aware runs in pre-commit still build the tsconfig program** for the whole project, even for a few staged
  files; see [CI](cli-and-ci.md#ci).
- **`--threads` caps the thread count**; `--threads 1` uses one core. See [flags](cli-and-ci.md#flags).

## Sources

- https://oxc.rs/docs/guide/usage/linter/config.html
- https://oxc.rs/docs/guide/usage/linter/config-file-reference.html
- https://oxc.rs/docs/guide/usage/linter/nested-config.html
- https://oxc.rs/docs/guide/usage/linter/type-aware.html
- https://oxc.rs/docs/guide/usage/linter/cli.html
- https://oxc.rs/docs/guide/usage/linter/ignore-comments.html
- https://oxc.rs/docs/guide/usage/linter/ci.html
- https://oxc.rs/docs/guide/usage/linter/editors.html
- https://oxc.rs/docs/guide/usage/linter/js-plugins.html
- https://oxc.rs/docs/guide/usage/linter/migrate-from-eslint.html
- https://github.com/oxc-project/oxlint-migrate
- https://raw.githubusercontent.com/oxc-project/oxc/main/apps/oxlint/CHANGELOG.md

Verified against oxlint 1.90.0 and oxlint-tsgolint 7.0.2005 on 2026-12-03.
