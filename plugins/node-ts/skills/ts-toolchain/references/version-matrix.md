# Version matrix

Scope: the version floor for each tool, what its current major brings, and the compatibility constraints between the tools.

Applies to: TypeScript 7.0, Node.js 24, pnpm 12, oxlint 1.x with oxlint-tsgolint 7.x, Vitest 5, Vite 8, tsdown 0.23

## Contents

- [Floor table](#floor-table)
- [What each major brings](#what-each-major-brings)
- [Cross-tool compatibility](#cross-tool-compatibility)
- [engines, devEngines and @types/node](#engines-devengines-and-typesnode)
- [Checking a project](#checking-a-project)
- [Sources](#sources)

## Floor table

Minimum = the version to pin (`^min`). Ceiling = where this skill family's coverage stops.

| Tool | Package | Minimum | Ceiling | Binary |
|---|---|---|---|---|
| TypeScript | `typescript` | 7.0.2 | 7.0.2 | `tsc` |
| Vitest | `vitest` | 5.0.5 | 5.0.5 | `vitest` |
| Vitest coverage | `@vitest/coverage-v8` | 5.0.5 | 5.0.5 | (plugin) |
| Vite | `vite` | 8.3.5 | 8.3.5 | `vite` |
| tsdown | `tsdown` | 0.23.4 | 0.23.4 | `tsdown` |
| oxlint | `oxlint` | 1.90.0 | 1.90.0 | `oxlint` |
| oxlint type-aware backend | `oxlint-tsgolint` | 7.0.2005 | 7.0.2005 | `tsgolint` (spawned by oxlint) |
| Node.js | runtime | 24.11.0 | 24.23.0 | `node` |
| pnpm | package manager | 12.0.0 | 12.15.0 | `pnpm` |
| Node types | `@types/node` | 24.x | 24.x | - |

## What each major brings

| Tool | Major highlights | Skill |
|---|---|---|
| TypeScript 7.0 | Native (Go) compiler shipped as `typescript`, binary `tsc` (the preview was `tsgo`). Parallel checking (`--checkers`, `--builders`). Removed `baseUrl`, `outFile`, `moduleResolution: node`/`classic`, `target: es5`. **No JS compiler API**: `import ts from "typescript"` exposes only version info. | `typescript` |
| Vitest 5 | Vite is a required peer. Inline `projects` inherit root config; shared Vite server for projects; `clearMocks` default `true`; `junit` default output file; `--merge-reports` also merges non-sharded runs; nested `vi.mock` throws. | `vitest` |
| Vite 8 | Rolldown bundles dev pre-bundling and builds; Oxc transforms and minifies; `build.rolldownOptions` replaces `rollupOptions`; `oxc` replaces `esbuild` options; esbuild is an optional peer. | `vite` |
| tsdown 0.23 | Rolldown-based library bundler. 0.23.0 renamed many options (`deps.neverBundle`, `unbundle`, `outExtensions`, `dts.generator`); `attw.profile` default `esm-only`; Node `^22.18.0 \|\| ^24.11.0 \|\| >=26`. | `tsdown` |
| oxlint 1.x | Rust linter, ESLint-compatible rule names by plugin; `options.typeAware` in config; type-aware rules via `oxlint-tsgolint`; `github` output auto-selected in Actions. | `oxlint` |
| oxlint-tsgolint 7.0.x | Version `7.0.2005` = TypeScript `7.0.2` + tsgolint patch `005`; embeds the TS 7 Go compiler. | `oxlint` |
| Node 24 LTS | 24.11.0 is the first LTS release. `require(esm)`, built-in type stripping (stable since 24.12), `URLPattern` global, `node --run`, `fs.glob`. | `nodejs` |
| pnpm 12 | Native CLI; all settings camelCase in `pnpm-workspace.yaml` (since pnpm 11 only auth, registry, TLS, proxy and local-address settings are still read from `.npmrc`); `allowBuilds` replaces `onlyBuiltDependencies` (removed in pnpm 11); `devEngines.packageManager` pinning; catalogs. | `pnpm` |

## Cross-tool compatibility

| Constraint | Detail | Consequence |
|---|---|---|
| Vitest needs Vite | `vitest@5.0.5` peer `vite: ^6.4.0 \|\| ^7.0.0 \|\| ^8.0.0`; required since 5.0. | Declare `vite@^8.3.5` explicitly (even in a library repo) so Vitest and any Vite app share one Rolldown/Oxc stack. |
| Coverage plugin lockstep | `@vitest/coverage-v8@5.0.5` peers `vitest: 5.0.5` exactly. | Upgrade `vitest` and `@vitest/coverage-v8` in the same commit to the same version. |
| tsdown on Rolldown | tsdown and Vite 8 both bundle with Rolldown and transform with Oxc. | Same plugin model (Rolldown/Rollup/unplugin plugins); no esbuild needed. |
| tsdown + TypeScript 7 | tsdown peers `typescript: ^5 \|\| ^6 \|\| ^7`. With TS 7 installed, declarations use the experimental `tsgo` generator unless `isolatedDeclarations` (then `oxc`). | Prefer `isolatedDeclarations: true` (fast `oxc` dts) and keep `tsc --noEmit` as the type gate. |
| TS 7 has no JS API | Tools that `import ts from "typescript"` and call `createProgram`, `transpileModule`, language-service plugins, typescript-eslint. | Give them TS 6 via alias: `"typescript": "npm:@typescript/typescript6@^6.0.2"` and run the 7.0 CLI from another alias (`"@typescript/native": "npm:typescript@^7.0.2"`). See the `typescript` skill. |
| tsgolint is TS 7 | `oxlint-tsgolint` embeds typescript-go; the project's `typescript` package is not used for linting. | tsconfig must be valid for TS 7 (no `baseUrl`, no `moduleResolution: node`). oxlint 1.90 peers `oxlint-tsgolint >=7.0.2005`; upgrade both together. |
| Node floor | tsdown 0.23 needs Node `^24.11.0` on the 24 line; Vitest 5 `^22.12 \|\| ^24 \|\| >=26`; Vite 8 `^20.19 \|\| >=22.12`; oxlint `^20.19 \|\| >=22.12`. | Node 24.11.0 satisfies every tool; it is the effective floor. |
| pnpm and Node | pnpm 12 is a native binary; `devEngines.runtime` lets pnpm download the pinned Node. | CI can install Node through pnpm (`pnpm/setup` with `runtime`). |

## engines, devEngines and @types/node

```json
{
  "engines": { "node": ">=24.11.0" },
  "devEngines": {
    "runtime": { "name": "node", "version": ">=24.11.0", "onFail": "error" },
    "packageManager": { "name": "pnpm", "version": "^12.0.0", "onFail": "download" }
  },
  "devDependencies": { "@types/node": "^24.0.0" }
}
```

| Field | Audience | Rule |
|---|---|---|
| `engines.node` | Consumers of a published package; pnpm enforces it for the project itself | Lowest Node you test on: `>=24.11.0` |
| `devEngines.runtime` | Contributors (checked before install/run) | Same floor; `onFail: "error"` (pnpm also accepts `download`) |
| `devEngines.packageManager` | Contributors | `^12.0.0`; pnpm records the resolved version in the lockfile |
| `packageManager` | Corepack-style exact pin (`pnpm@12.15.0`) | Optional; pnpm 12 does not need Corepack |
| `@types/node` | Type checking | **Major = Node runtime major** (`^24`). `@types/node@25` types APIs Node 24 does not have; `@types/node@22` hides 24 APIs. Add `"types": ["node"]` in tsconfig (TS 7 defaults `types` to `[]`). |

## Checking a project

Run the bundled script (see SKILL.md): it reads declared ranges (resolving `catalog:` from `pnpm-workspace.yaml`), installed versions, `process.version` and `pnpm --version`, and exits 1 if anything is below the floor.

## Sources
- https://devblogs.microsoft.com/typescript/
- https://vitest.dev/blog/vitest-5
- https://vitest.dev/guide/migration
- https://vite.dev/blog/announcing-vite8
- https://tsdown.dev/
- https://oxc.rs/docs/guide/usage/linter/type-aware
- https://github.com/oxc-project/tsgolint
- https://nodejs.org/en/about/previous-releases
- https://pnpm.io/package_json
- https://pnpm.io/settings
- https://pnpm.io/blog/releases/11.0

Verified against TypeScript 7.0.2, Vitest 5.0.5, Vite 8.3.5, tsdown 0.23.4, oxlint 1.90.0, oxlint-tsgolint 7.0.2005, Node.js 24.23.0 and pnpm 12.15.0 on 2026-12-02.
