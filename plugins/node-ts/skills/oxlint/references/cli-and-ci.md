# oxlint CLI, disable comments, CI, editors, migration

Command-line flags, exit codes, output formats, inline directives, CI recipes, editor/LSP setup and moving from ESLint.

Applies to: oxlint 1.90.0, oxlint-tsgolint 7.0.2005

## Contents
- Invocation
- Flags
- Fixing
- Exit codes and warning gates
- Output formats
- Disable comments
- CI
- Editors and LSP
- Migrating from ESLint

## Invocation

```bash
oxlint                       # lint cwd with discovered config
oxlint src test              # paths (files or dirs)
oxlint -c ./config/.oxlintrc.json src
oxlint --type-aware          # + type-aware rules (needs oxlint-tsgolint)
oxlint --rules               # list rules; --rules -f json for machine output
oxlint --print-config        # resolved config, no lint
oxlint --debug=files         # print files that would be linted, then exit (since 1.67)
oxlint --init                # write a starter .oxlintrc.json
```

package.json:

```json
"scripts": {
  "lint": "oxlint --deny-warnings",
  "lint:fix": "oxlint --fix"
}
```

## Flags

| Flag | Purpose |
|---|---|
| `-c, --config <file>` | Config file (`.json`/`.jsonc`; JS/TS configs need Node) |
| `--tsconfig <file>` | tsconfig for import resolution (import plugin). Auto-discovered per file; use only for non-standard names |
| `--init` | Create config |
| `-A/-W/-D <rule\|category>` | Allow/warn/deny; accumulate left to right: `-A all -D no-debugger`, `-D correctness -A no-debugger`. `all` = every category except nursery |
| `--import-plugin`, `--vitest-plugin`, `--jest-plugin`, `--jsdoc-plugin`, `--promise-plugin`, `--node-plugin`, `--react-plugin`, `--react-perf-plugin`, `--jsx-a11y-plugin`, `--nextjs-plugin`, `--vue-plugin` | Enable a plugin from CLI |
| `--disable-typescript-plugin`, `--disable-unicorn-plugin`, `--disable-oxc-plugin` | Disable a default plugin |
| `--fix`, `--fix-suggestions`, `--fix-dangerously` | See Fixing |
| `--ignore-path <file>` | Alternate ignore file (`.eslintignore` format) |
| `--ignore-pattern <pat>` | Extra ignore glob (repeatable) |
| `--no-ignore` | Disable `.gitignore`/`.eslintignore`/ignore flags |
| `--quiet` | Report errors only |
| `--deny-warnings` | Warnings make exit code non-zero |
| `--max-warnings <n>` | Fail when warnings > n |
| `-f, --format <fmt>` | Output format |
| `--debug=files`, `--debug=timings` | List files / per-rule timings (since 1.65) |
| `--silent` | No diagnostics output |
| `--no-error-on-unmatched-pattern` | Exit 0 when no files are selected |
| `--threads <n>` | Thread count (`1` = single core) |
| `--print-config` | Print resolved config |
| `--report-unused-disable-directives` | Warn on directives that suppress nothing |
| `--report-unused-disable-directives-severity <sev>` | Same with chosen severity (mutually exclusive with the above) |
| `--disable-nested-config` | Ignore `.oxlintrc.json` files in subdirectories |
| `--type-aware` | Enable type-aware rules |
| `--type-check` | Also report TypeScript errors (requires type-aware) |
| `--lsp` | Start the language server |
| `-V, --version` | Version |

## Fixing

| Flag | Applies |
|---|---|
| `--fix` | Safe fixes only |
| `--fix-suggestions` | Safe fixes + suggestions (may change behavior) |
| `--fix-dangerously` | Dangerous fixes and suggestions too (since 1.62 fully as documented) |

- Combine: `oxlint --fix --fix-suggestions`.
- Fixability per rule: `oxlint --rules -f json` -> `fix` field. Some fixes are dangerous: e.g. `eqeqeq` was not changed by `--fix` (verified).
- Type-aware fixes need `--type-aware` too.
- Review the diff; run tests after `--fix-suggestions`/`--fix-dangerously`.

## Exit codes and warning gates

- `0`: no errors (warnings allowed unless gated).
- `1`: any error-level diagnostic; warnings with `--deny-warnings` or above `--max-warnings`; config parse errors; unknown flag; no files matched (since 1.60, unless `--no-error-on-unmatched-pattern`).
- Config equivalents: `options.denyWarnings`, `options.maxWarnings` (since 1.52).
- Default severity for un-configured projects is `warn` -> exit 0. Set `"categories": { "correctness": "error" }` or use `--deny-warnings` in CI.

## Output formats

`-f` values: `default`, `stylish`, `unix`, `json`, `checkstyle`, `junit`, `sarif` (since 1.63), `github`, `gitlab`, `agent` (since 1.63).

- Auto-selected: `github` inside GitHub Actions (since 1.52, emits `::error file=...` annotations + summary); `agent` when an AI coding agent is detected from the environment (since 1.66) -- one line per diagnostic: `file:line:col: severity plugin(rule): message help: ...`.
- `gitlab` is not auto-enabled (since 1.61); pass `-f gitlab > gl-code-quality-report.json`.
- `json`: `{ "diagnostics": [{ message, code, severity, url, help, filename, labels... }], number_of_files, number_of_rules, threads_count, start_time }`.
- `sarif` for GitHub code scanning upload; `junit`/`checkstyle` for CI dashboards.
- `NO_COLOR` is respected for `stylish`.

## Disable comments

```ts
// oxlint-disable-next-line no-console -- reason after two dashes
console.log(x);

debugger; // oxlint-disable-line no-debugger

/* oxlint-disable typescript/no-explicit-any, no-console */
...
/* oxlint-enable typescript/no-explicit-any, no-console */

/* oxlint-disable */          // whole file from here (all rules)
```

- Directives: `oxlint-disable`, `oxlint-enable`, `oxlint-disable-line`, `oxlint-disable-next-line`.
- `eslint-disable*` / `eslint-enable*` comments are honored by default; turn off with `options.respectEslintDisableDirectives: false` (since 1.62).
- Rule names: same as config (`typescript/...` or `@typescript-eslint/...`, bare core names).
- Find stale directives: `--report-unused-disable-directives` or `options.reportUnusedDisableDirectives: "warn"`.
- Works for type-aware rules (since 1.20).

## CI

GitHub Actions:

```yaml
- uses: actions/checkout@v7
- uses: pnpm/setup@v3            # pnpm 11+; installs pnpm and Node, caches the store
  with: { runtime: node@24, cache: true, install: false }
- run: pnpm install --frozen-lockfile
- run: pnpm exec oxlint --deny-warnings        # github format is automatic
# type-aware in monorepo: build deps first
# - run: pnpm -r build && pnpm exec oxlint --type-aware --deny-warnings
```

SARIF upload:

```yaml
- run: pnpm exec oxlint -f sarif > oxlint.sarif || true
- uses: github/codeql-action/upload-sarif@v3
  with: { sarif_file: oxlint.sarif }
```

GitLab:

```yaml
lint:
  script: npx oxlint -f gitlab > gl-code-quality-report.json
  artifacts: { reports: { codequality: gl-code-quality-report.json } }
```

lint-staged / pre-commit:

```json
"lint-staged": { "*.{js,mjs,cjs,ts,mts,cts,tsx}": "oxlint --fix --no-error-on-unmatched-pattern" }
```

Type-aware rules in lint-staged see the whole program; passing a few files still builds the tsconfig program (slower than syntax-only).

## Editors and LSP

- Editors run the project's local `oxlint --lsp`; install oxlint as a devDependency.
- VS Code / Cursor: extension `oxc.oxc-vscode`.
  ```jsonc
  // .vscode/extensions.json
  { "recommendations": ["oxc.oxc-vscode"] }
  // .vscode/settings.json
  {
    "editor.codeActionsOnSave": { "source.fixAll.oxc": "always" },
    "oxc.typeAware": true
  }
  ```
  `source.fixAll.oxc` applies safe fixes (suggestions are not applied by fixAll since 1.64); `source.fixAllDangerous.oxc` also exists (since 1.59).
- Zed: Oxc extension. JetBrains: Oxc plugin. Neovim: `vim.lsp.enable('oxlint')` (nvim-lspconfig) or `coc-oxc`. Others: configure `oxlint --lsp` as the language server.

## Migrating from ESLint

```bash
npx @oxlint/migrate                     # reads eslint.config.* in cwd -> .oxlintrc.json
npx @oxlint/migrate ./eslint.config.mjs --type-aware --details
```

| `@oxlint/migrate` flag | Effect |
|---|---|
| `--merge` | Merge into existing `.oxlintrc.json` |
| `--type-aware` | Include type-aware rules and set `options.typeAware` |
| `--with-nursery` | Include nursery rules |
| `--js-plugins[=false]` | Carry unsupported ESLint plugins into `jsPlugins` (default on) |
| `--details` | List rules that could not be migrated |
| `--output-file <file>` | Output path (default `.oxlintrc.json`) |
| `--replace-eslint-comments` | Rewrite `eslint-disable` comments to `oxlint-disable` |

- Input must be a flat config (ESLint v9+). Convert legacy `.eslintrc.*` first with `npx @eslint/migrate-config .eslintrc.json`.
- Transitional setup: keep ESLint for uncovered rules, add `eslint-plugin-oxlint` (turns off ESLint rules oxlint covers), run `oxlint && eslint`.
- Move `.eslintignore` entries into `ignorePatterns` (oxlint still reads `.eslintignore`).
- Name mapping: `@typescript-eslint/x` -> `typescript/x`, `n/x` -> `node/x`, `import-x/x` -> `import/x`, `jsx-a11y/x` unchanged, `react-hooks/x` -> `react/x`.
- Not built in: `import/order`, `import/no-unresolved`, `typescript/naming-convention`; formatting rules (use a formatter).

## Sources
- https://oxc.rs/docs/guide/usage/linter/cli.html
- https://oxc.rs/docs/guide/usage/linter/ignore-comments.html
- https://oxc.rs/docs/guide/usage/linter/ci.html
- https://oxc.rs/docs/guide/usage/linter/editors.html
- https://oxc.rs/docs/guide/usage/linter/migrate-from-eslint.html
- https://github.com/oxc-project/oxlint-migrate

Verified against oxlint 1.90.0 on 2026-12-02.
