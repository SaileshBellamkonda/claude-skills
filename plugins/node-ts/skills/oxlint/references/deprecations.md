# oxlint deprecations and removals

Flags, options and behaviors removed or renamed up to oxlint 1.90.0 -- never generate the left column.

Applies to: oxlint 1.90.0, oxlint-tsgolint 7.0.2005

## Contents

- [Removed / renamed (do not generate)](#removed--renamed-do-not-generate)
- [Behavior changes to remember](#behavior-changes-to-remember)
- [Experimental / unstable at 1.90 (use with care)](#experimental--unstable-at-190-use-with-care)
- [Sources](#sources)

## Removed / renamed (do not generate)

| Do not use | Status | Use instead |
|---|---|---|
| `--experimental-js-plugins` CLI flag | Renamed to `--js-plugins` in 1.17, removed in 1.19 | `"jsPlugins": [...]` in config |
| `--js-plugins` CLI flag | Removed in 1.19 | `"jsPlugins"` |
| JS plugins listed in `"plugins"` | Moved to separate key in 1.19 | `"jsPlugins"` (`"plugins"` takes built-in names only) |
| `--experimental-nested-config` | Nested config on by default since 0.16 | Nothing; opt out with `--disable-nested-config` |
| `allowRuleToRunWithoutStrictNullChecksIKnowWhatIAmDoing` rule option | Removed in 1.49 | Enable `strictNullChecks` / `strict` in tsconfig |
| `ignores` inside `overrides` | Added 1.64, undocumented right after; rejected by the 1.90 schema | `excludeFiles` |
| `security` plugin | Removed in 0.15 | none |
| `react/react-compiler` single rule | Split into per-category React Compiler rules in 1.79 (e.g. `react/purity`, `react/immutability`) | The specific rules listed by `oxlint --rules` |
| `extends: ["eslint:recommended"]`, `"plugin:..."`, package names | Never supported | File paths (JSON) or imported objects (`oxlint.config.ts`); use `categories` instead of recommended presets |
| ESLint keys `parser`, `parserOptions`, `languageOptions`, `root`, top-level `files`/`ignores` | Not part of the oxlint schema (parse error) | Parser is built in; `ignorePatterns`; `overrides[].files` |
| `env` values other than booleans, `globals` as `true`/`false` | Schema expects booleans for `env`, `"readonly"`/`"writable"`/`"off"` for `globals` | As stated |

## Behavior changes to remember

| Since | Change | Consequence |
|---|---|---|
| 0.17 | `react` removed from default plugins | Add `"react"` explicitly |
| 1.13 | Hidden dot-directories no longer ignored by default | Add to `ignorePatterns` if needed |
| 1.25 | tsgolint fixes requested only when fixing | none for users |
| 1.36 | `.gitignore` respected even outside a git repo | - |
| 1.52 | `--type-check` without `--type-aware` is an error | Pass both |
| 1.52 | `github` format auto-enabled on GitHub Actions | Pass `-f` to override |
| 1.55 | Root-only `options` ignored in nested configs | Put `options` in root |
| 1.58 | Unknown built-in rule names are errors | Fix names |
| 1.59 | LSP shows/fixes safe suggestions by default | - |
| 1.60 | No matched files -> exit 1 | `--no-error-on-unmatched-pattern` |
| 1.61 | `gitlab` format no longer auto-enabled | `-f gitlab` |
| 1.64 | LSP `fixAll` no longer applies suggestions | Use `source.fixAllDangerous.oxc` or CLI `--fix-suggestions` |
| 1.64 | Root config searched in parent directories | Use `-c` to pin |
| 1.66 | `agent` format auto-selected for detected AI agents | Pass `-f` to override |
| 1.74 | `ignorePatterns` resolved relative to config dir; `..` rejected | Rewrite patterns |

## Experimental / unstable at 1.90 (use with care)

- `oxlint.config.ts` / JS configs (experimental label still present in 1.90 help).
- `--type-check` / `options.typeCheck`.
- `jsPlugins` (alpha, not covered by semver).
- `nursery` category rules (e.g. `typescript/no-unnecessary-condition`, `typescript/prefer-optional-chain`, `no-undef`).

## Sources
- https://github.com/oxc-project/oxc/blob/main/apps/oxlint/CHANGELOG.md
- https://oxc.rs/docs/guide/usage/linter/config-file-reference.html

Verified against oxlint 1.90.0 on 2026-12-02.
