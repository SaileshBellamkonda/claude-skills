---
name: oxlint
description: Configure and run oxlint, the Rust-based JavaScript/TypeScript linter, and its type-aware backend oxlint-tsgolint. Use when writing or fixing .oxlintrc.json / .oxlintrc.jsonc / oxlint.config.ts, choosing lint rules and categories, enabling plugins (typescript, unicorn, import, node, promise, vitest, jsdoc), turning on type-aware linting (--type-aware, no-floating-promises, no-misused-promises), fixing lint errors or disable comments, wiring oxlint into CI or VS Code, or replacing ESLint with oxlint (@oxlint/migrate).
---

# oxlint

Write correct oxlint configs, rule selections, CLI invocations and CI steps for TS/Node projects.

Requires oxlint >= 1.90.0 and oxlint-tsgolint >= 7.0.2005. Coverage ends at oxlint 1.90.0 / oxlint-tsgolint 7.0.2005; if the project is older, check `since` markers; if newer, verify against current docs.

## When to use

- Creating or editing `.oxlintrc.json`, `.oxlintrc.jsonc` or `oxlint.config.ts`.
- Picking rules/categories/plugins, setting rule options, writing `overrides`.
- Enabling type-aware rules (`oxlint-tsgolint`), or `--type-check`.
- Explaining or fixing an oxlint diagnostic, config parse error or disable comment.
- Adding oxlint to CI, pre-commit or editors.
- Migrating from ESLint / typescript-eslint.

Not for: tsconfig design (`typescript` skill), test config (`vitest` skill), formatting.

## Workflow

1. Check versions: `oxlint --version`; `oxlint-tsgolint` version in `package.json`. Both must be installed locally as devDependencies for type-aware linting.
2. Write or edit the config. Read [`references/config.md`](references/config.md) for every top-level key, nested-config and `extends` semantics, and rule option syntax. Start from `assets/.oxlintrc.json` for a strict TS + Node project.
3. Choose rules. Read [`references/rules-by-plugin.md`](references/rules-by-plugin.md); confirm a rule exists with `oxlint --rules` (or `--rules -f json`) before writing it. Unknown built-in rules are a config error.
4. For type-aware rules, read [`references/type-aware.md`](references/type-aware.md) (install, `options.typeAware`, tsconfig constraints, rule options).
5. For commands, fixes, output formats, CI and editors, read [`references/cli-and-ci.md`](references/cli-and-ci.md).
6. When something behaves unexpectedly (rule silently not running, files linted that shouldn't be, nested config ignoring the root), read [`references/pitfalls.md`](references/pitfalls.md).
7. Before emitting a flag/option from memory or an older tutorial, check [`references/deprecations.md`](references/deprecations.md).
8. Verify: `oxlint --print-config` (resolved config), `oxlint --debug=files` (files that will be linted), then run `oxlint` (plus `--type-aware` if not set in config).

## Reference index

| File | Read when |
|---|---|
| [`references/config.md`](references/config.md) | Writing any config key: plugins, categories, rules, overrides, env, globals, settings, options, ignorePatterns, extends, jsPlugins, oxlint.config.ts |
| [`references/rules-by-plugin.md`](references/rules-by-plugin.md) | Selecting rules; mapping ESLint/typescript-eslint rule names; finding category of a rule |
| [`references/type-aware.md`](references/type-aware.md) | Enabling oxlint-tsgolint; type-aware rule list and options; tsconfig requirements; `--type-check` |
| [`references/cli-and-ci.md`](references/cli-and-ci.md) | CLI flags, `--fix` variants, exit codes, formats, disable comments, CI, editor/LSP, ESLint migration |
| [`references/pitfalls.md`](references/pitfalls.md) | Error message or surprising behavior -> cause -> fix |
| [`references/deprecations.md`](references/deprecations.md) | Removed/renamed flags and options; things never to generate |
| [`references/decision-guides.md`](references/decision-guides.md) | Choosing between config formats, rule categories, severity gates, type-aware modes, fix levels, output formats or an ESLint migration path |

## Assets

| File | What it is | How to use |
|---|---|---|
| `assets/.oxlintrc.json` | Strict TypeScript + Node preset (JSONC comments; oxlint accepts them), type-aware on, Vitest override | Copy to project root; adjust `ignorePatterns`, test globs, drop rules that don't fit; install `oxlint-tsgolint` or set `typeAware` to false |

## Worked examples

**1. "Add oxlint to this TS Node package and make floating promises fail CI."**
Expected: `pnpm add -D oxlint oxlint-tsgolint`; copy `assets/.oxlintrc.json` (keeps `options.typeAware: true`, `typescript/no-floating-promises: "error"`); add script `"lint": "oxlint --deny-warnings"`; CI step `pnpm lint` (GitHub annotations are automatic in Actions).

**2. "I set `"import/no-cycle": "error"` but cycles are not reported."**
Expected: Rules of a plugin that is not enabled are dropped silently. Add `"import"` to `plugins`; because setting `plugins` replaces the defaults, list `"typescript", "unicorn", "oxc"` too. Confirm with `oxlint --print-config | grep no-cycle`.

**3. "Allow `any` in tests only."**
Expected: Add `overrides: [{ "files": ["**/*.test.ts"], "rules": { "typescript/no-explicit-any": "off" } }]`; for a single line use `// oxlint-disable-next-line typescript/no-explicit-any -- reason`.
