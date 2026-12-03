# Deprecated and removed tsdown options

Names that must not be generated for tsdown 0.23.4, with replacements. Covers removals in 0.23.0, deprecated-but-accepted options, and tsup names.

Applies to: tsdown 0.23.4 (baseline 0.23.0)

## Contents

- [Removed in 0.23.0 (do not use)](#removed-in-0230-do-not-use)
- [Changed defaults in 0.23.0](#changed-defaults-in-0230)
- [Deprecated, still accepted (warn)](#deprecated-still-accepted-warn)
- [tsup -> tsdown](#tsup---tsdown)
- [Newer than 0.23.4 (do not generate for this version)](#newer-than-0234-do-not-generate-for-this-version)
- [Rolldown passthrough](#rolldown-passthrough)
- [Sources](#sources)

## Removed in 0.23.0 (do not use)

| Old | Replacement |
|---|---|
| `bundle: false` | `unbundle: true` (`bundle: true` just delete) |
| `outExtension` | `outExtensions` |
| `publicDir`, `--public-dir` | `copy`, `--copy` |
| `removeNodeProtocol: true` | `nodeProtocol: 'strip'` |
| `injectStyle` | `css: { inject: true }` (needs `@tsdown/css`) |
| `inlineOnly`, `deps.onlyAllowBundle` | `deps.onlyBundle` |
| `skipNodeModulesBundle: true` | `deps: { neverBundle: true }` |
| `dts: { oxc: true }` | `dts: { generator: 'oxc' }` (`dts.oxc` now only holds oxc options) |
| `dts: { tsgo: true }` | `dts: { generator: 'tsgo' }` (`dts.tsgo` now only holds `{ path }`) |
| `dts.volarPlugins` | `dts.customLanguages`; each `create` hook -> `createVolarPlugins` |
| `dts.cjsReexport` | Removed; dual builds emit `.d.cts` in a separate pass automatically |
| Other tsup-compat options | Removed; see tsup table |

## Changed defaults in 0.23.0

| Item | Before | Now |
|---|---|---|
| `attw.profile` | `'strict'` | `'esm-only'` |
| `deps.resolveDepSubpath` | `true` | `false` |
| `build()` return value | — | `{ bundles, watch }` |
| Supported Node | incl. 25 | `^22.18.0 \|\| ^24.11.0 \|\| >=26.0.0` |

## Deprecated, still accepted (warn)

| Deprecated | Replacement | Note |
|---|---|---|
| `external` | `deps.neverBundle` | Setting both throws |
| `noExternal` | `deps.alwaysBundle` | Setting both throws |
| `--external <mod>` style flag | `--deps.never-bundle <mod>` | |
| `tsdown create` | `npx create-tsdown` | |
| `tsdown migrate` | `npx tsdown-migrate` | |

## tsup -> tsdown

| tsup | tsdown |
|---|---|
| `entryPoints` | `entry` |
| `cjsInterop` | `cjsDefault` (default `true`) |
| `esbuildPlugins` | `plugins` (Rolldown / Rollup / unplugin `.rolldown()`) |
| `outExtension` | `outExtensions` |
| `skipNodeModulesBundle` | `deps: { neverBundle: true }` |
| `publicDir` | `copy` |
| `bundle: false` | `unbundle: true` |
| `removeNodeProtocol: true` | `nodeProtocol: 'strip'` |
| `injectStyle: true` | `css: { inject: true }` |
| `external` / `noExternal` | `deps.neverBundle` / `deps.alwaysBundle` |
| `tsup.config.ts` | `tsdown.config.ts` with `import { defineConfig } from 'tsdown'` |

Default differences: `format` `cjs` -> `esm`; `clean` `false` -> `true`; `dts` off -> auto (on with `types` field / `declaration: true`); `target` none -> from `engines.node`.

Migration: `npx tsdown-migrate` (it pins tsdown 0.22.14, the last version accepting old names). Clear all its warnings, then upgrade to 0.23.x and apply the tables above.

## Newer than 0.23.4 (do not generate for this version)

These appear in current docs but do not exist at 0.23.4:
- `dts.tsc: { build, incremental, parallel, eager, newContext, vue }` nesting (0.23.5). At 0.23.4 these sit directly on `dts`.
- `dts.dtsOnly` (0.23.7). At 0.23.4 use `dts.emitDtsOnly` / `dts.dtsInput`.
- `css: false` (0.23.5).

## Rolldown passthrough

`outputOptions.legalComments` is deprecated in Rolldown 1.2; use `outputOptions.comments` (`boolean` or `{ legal, ... }`).

## Sources
- https://github.com/rolldown/tsdown/releases/tag/v0.23.0
- https://github.com/rolldown/tsdown/releases
- https://tsdown.dev/guide/migrate-from-tsup
- https://tsdown.dev/options/dependencies

Verified against tsdown 0.23.4 on 2026-12-02.
