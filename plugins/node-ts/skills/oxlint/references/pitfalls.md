# oxlint pitfalls

Symptom -> cause -> fix, for mistakes seen with oxlint 1.90 and oxlint-tsgolint 7.0.

Applies to: oxlint 1.90.0, oxlint-tsgolint 7.0.2005

## Contents
- Rules that silently do nothing
- Config errors
- File selection
- Nested configs and extends
- Type-aware problems
- CI and exit codes

## Rules that silently do nothing

| Symptom | Cause | Fix |
|---|---|---|
| `"import/no-cycle": "error"` reports nothing | Plugin not in `plugins`; rules of disabled plugins are dropped without warning | Add `"import"` to `plugins` |
| Adding `"plugins": ["import"]` makes unicorn/typescript rules vanish | `plugins` replaces the default set | List all: `["eslint","typescript","unicorn","oxc","import"]` |
| `"no-cycle": "error"` (no prefix) does nothing | Bare names resolve to a non-eslint plugin's rule only if that plugin is enabled; otherwise dropped | Always write `plugin/rule` for non-core rules |
| `typescript/no-floating-promises` never fires | Type-aware mode off | `options.typeAware: true` or `--type-aware`; install `oxlint-tsgolint` |
| Vitest rules ignored in tests | `vitest` plugin only listed at top level of a different override, or override `files` don't match | Put `"plugins": [..., "vitest"]` in the test override; check with `--print-config` / a deliberate `it.only` |
| Rule set in a nested `.oxlintrc.json` "loses" root rules | Nested configs replace, not merge | `"extends": ["../.oxlintrc.json"]` in the nested config |
| `options.typeAware` in a package's nested config ignored | `options` are root-only | Move to the root config or pass `--type-aware` |
| Category `pedantic: "error"` doesn't enable import/jsdoc rules | Categories only apply to enabled plugins | Enable the plugin |

## Config errors

| Message | Cause | Fix |
|---|---|---|
| `Rule 'x' not found in plugin 'eslint'` | Typo or unsupported rule (error since 1.58) | Check `oxlint --rules`; prefix non-core rules |
| `Plugin 'n' not found` | ESLint plugin prefix not aliased | Use `node/...` (similarly use `typescript/`, `import/`, `react/`; `@typescript-eslint/`, `import-x/`, `react-hooks/` are accepted aliases) |
| `unknown field 'foo', expected one of ...` | Unknown top-level/override/options key (e.g. `ignores`, `parserOptions`, `languageOptions`, `files` at top level) | Use `ignorePatterns`; overrides use `files`/`excludeFiles`; remove ESLint-only keys |
| `unknown field 'ignores' ... expected one of files, excludeFiles, ...` in overrides | `ignores` is not accepted in 1.90 | `excludeFiles` |
| Error about `ignorePatterns` with `..` | Patterns must stay inside the config dir (since 1.74) | Put a config higher up, or use `--ignore-pattern` |
| `extends` of `"eslint:recommended"` / package name fails | `.oxlintrc.json` `extends` takes file paths only | Relative path to a JSON config; in `oxlint.config.ts` import the object |
| Rule options rejected | Option shape differs (e.g. string vs object) | Copy shape from the rule doc / `configuration_schema.json` |
| TS config fails to import | Node lacks type stripping | Node >= 22.18, or use `.oxlintrc.json` |

## File selection

| Symptom | Cause | Fix |
|---|---|---|
| `node_modules`/`dist` files get linted | Without `.gitignore` entries, nothing excludes them (verified at 1.90 with no ignore file) | Keep them in `.gitignore`, and/or `ignorePatterns` |
| `.github/`, `.storybook/` etc. linted | Hidden directories not ignored by default (since 1.13) | Add to `ignorePatterns` if unwanted |
| `No files found to lint` + exit 1 | All paths ignored or wrong path (error since 1.60) | Fix paths, or `--no-error-on-unmatched-pattern` (lint-staged) |
| Running from a subdirectory picks up an unexpected config | Root config is searched upward through parents (since 1.64) | Pass `-c` explicitly |
| Which files are linted? | - | `oxlint --debug=files` |
| `.d.ts`/generated code noisy | Linted like any TS | `"ignorePatterns": ["**/*.d.ts", "src/generated/**"]` |

## Nested configs and extends

- A subdirectory config is used for its subtree instead of the parent config. Inheritance must be explicit with `extends`.
- `--disable-nested-config` forces one config for everything.
- `extends` paths are relative to the file that declares them; later entries override earlier; the declaring file wins.

## Type-aware problems

| Symptom | Cause | Fix |
|---|---|---|
| `Failed to find tsgolint executable...` | `oxlint-tsgolint` not installed in the project (or global oxlint used) | `pnpm add -D oxlint-tsgolint`; run local `pnpm exec oxlint`; or set `OXLINT_TSGOLINT_PATH` |
| Many `no-unsafe-*` errors "`error` type typed value" | Types unresolved: missing `@types/node`, unbuilt workspace packages, file outside any tsconfig | Install types, build dependencies first, add files to a tsconfig `include` |
| tsconfig option errors / `baseUrl` problems | tsgolint uses TypeScript 7 rules | Remove `baseUrl`, migrate TS6-deprecated options |
| Very slow / huge memory | Broad `include` (`**/*`) creating giant programs | Narrow `include`, exclude `dist`/`coverage`; monorepo root `"files": []`; inspect `OXC_LOG=debug` |
| `--type-check` alone errors | Requires type-aware | Add `--type-aware` |
| Type errors missing for some files | `--type-check` only checks linted files | Keep `tsc --noEmit` in CI |
| `prefer-nullish-coalescing` etc. misbehave | `strictNullChecks` off | `"strict": true` |
| Mismatched versions | oxlint 1.90 needs `oxlint-tsgolint >= 7.0.2005` | Upgrade both together |

## CI and exit codes

| Symptom | Cause | Fix |
|---|---|---|
| CI green despite findings | Default severity is `warn` | `categories.correctness: "error"`, `--deny-warnings`, or `--max-warnings 0` |
| Output looks different locally under an AI agent | `agent` format auto-selected (since 1.66) | Pass `-f default` / `-f stylish` explicitly |
| GitHub log shows `::error` lines | `github` format auto-selected in Actions | Expected; pass `-f stylish` to opt out |
| `eslint-disable` comments still suppress | Honored by default | `options.respectEslintDisableDirectives: false` |
| Stale disable comments accumulate | - | `options.reportUnusedDisableDirectives: "warn"` |
| `--fix` didn't change `==` | Fix is dangerous / a suggestion | `--fix-suggestions` or `--fix-dangerously`; review |

## Sources
- https://oxc.rs/docs/guide/usage/linter/config.html
- https://oxc.rs/docs/guide/usage/linter/type-aware.html
- https://github.com/oxc-project/oxc/blob/main/apps/oxlint/CHANGELOG.md

Verified against oxlint 1.90.0 on 2026-12-02.
