# Toolchain pitfalls

Frequent mistakes where the toolchain's tools meet, each with the fix and the reference that explains it.

Applies to: TypeScript 7.0, Node.js 24, pnpm 12, oxlint 1.x with oxlint-tsgolint 7.x, Vitest 5, Vite 8, tsdown 0.23

## Contents

- [How to use this list](#how-to-use-this-list)
- [Type checking and types](#type-checking-and-types)
- [Versions, peers and engines](#versions-peers-and-engines)
- [Running TypeScript directly](#running-typescript-directly)
- [CI](#ci)
- [Workspaces and config](#workspaces-and-config)
- [Sources](#sources)

## How to use this list

Each row is **Mistake**, **Fix**, **Link**. Scan the category that matches the task before reviewing or fixing.
Mistakes inside one tool are in that tool's own pitfalls file: the sibling skills `typescript`, `nodejs`, `pnpm`,
`oxlint`, `vitest`, `vite` and `tsdown`.

## Type checking and types

| Mistake | Fix | Link |
|---|---|---|
| Counting a green `vite build`, Vitest run or `node file.ts` as a type check: Vite only transpiles `.ts`, Vitest checks types only with `--typecheck`, and Node erases types, so type errors reach production | Run `tsc --noEmit` as its own `typecheck` step | [responsibilities](integration.md#responsibilities) |
| Using `oxlint --type-check` as the only gate: it reports type errors only in files oxlint lints | Keep `tsc --noEmit` for the whole project | [responsibilities](integration.md#responsibilities) |
| `process` and `Buffer` are untyped after moving to TypeScript 7: `types` now defaults to `[]` | Add `"types": ["node"]` to the tsconfig | [engines and devEngines](version-matrix.md#engines-devengines-and-typesnode) |
| `@types/node` major differs from the Node runtime major: the checker accepts APIs the runtime lacks or hides ones it has (DefinitelyTyped keeps one folder per Node major) | Pin `@types/node` to the Node major (`^24`) | [engines and devEngines](version-matrix.md#engines-devengines-and-typesnode) |
| A tsconfig that still carries options TypeScript 6 deprecated and 7.0 removed (`baseUrl`, `moduleResolution: node`): `tsc` errors, and type-aware lint needs the migrated config too | Migrate the tsconfig once (the `typescript` skill); `tsc` and oxlint-tsgolint read the same file | [cross-tool compatibility](version-matrix.md#cross-tool-compatibility) |
| typescript-eslint or another tool that calls the TypeScript API, installed against TypeScript 7 as `typescript`: 7.0 ships no JavaScript API, and typescript-eslint's supported range was `>=4.8.4 <6.1.0` when read | Alias `typescript` to `@typescript/typescript6` and the 7.0 package to `@typescript/native`, or move the lint to oxlint | [cross-tool compatibility](version-matrix.md#cross-tool-compatibility) |
| Expecting the project's `typescript` version to decide what type-aware lint understands: oxlint-tsgolint embeds typescript-go and needs no separate TypeScript install | Upgrade `oxlint-tsgolint` together with `typescript`; tsgolint releases are numbered as the TypeScript version plus a patch suffix (`v7.0.2001` is TypeScript 7.0.2, patch 001) | [order of upgrades](upgrading.md#order-of-upgrades) |

## Versions, peers and engines

| Mistake | Fix | Link |
|---|---|---|
| `vite` missing from `devDependencies` of a library that uses Vitest: Vitest 5 lists `vite` as a required peer (`^6.4.0 \|\| ^7.0.0 \|\| ^8.0.0`), and a package manager that does not install peers leaves it out | Add `vite` (this stack uses `^8.3.5`) | [cross-tool compatibility](version-matrix.md#cross-tool-compatibility) |
| `@vitest/coverage-v8` at a different version from `vitest`: the coverage package peers on `vitest` with a `workspace:*` range, which pnpm publishes as the exact version | Upgrade both in one commit to the same version | [cross-tool compatibility](version-matrix.md#cross-tool-compatibility) |
| `engines.node` of `>=24`, a runner older than 24.11, or Node 25 in the CI matrix: tsdown 0.23 supports `^22.18.0 \|\| ^24.11.0 \|\| >=26.0.0` and says odd-numbered releases are unsupported | Use `>=24.11.0` and Node 24 in CI | [cross-tool compatibility](version-matrix.md#cross-tool-compatibility) |
| Expecting `engines.node` to block an install on the wrong Node: pnpm only warns for the project itself unless `engineStrict` is on | Pin the runtime with `devEngines.runtime`, or enable `engineStrict` (the `pnpm` skill) | [engines and devEngines](version-matrix.md#engines-devengines-and-typesnode) |
| A version range in the `packageManager` field: it takes one exact version | Put the range in `devEngines.packageManager` | [engines and devEngines](version-matrix.md#engines-devengines-and-typesnode) |
| CI installs an older pnpm major than the one that wrote `pnpm-lock.yaml`: pnpm fails on a lockfile from a newer major instead of rewriting it | Pin the same pnpm in `devEngines.packageManager` so local and CI agree | [CI install](ci.md#install) |

## Running TypeScript directly

| Mistake | Fix | Link |
|---|---|---|
| `node file.ts` on an `enum`, a namespace with runtime code, a parameter property or an import alias fails with `ERR_UNSUPPORTED_TYPESCRIPT_SYNTAX`; decorators are a parse error | Write erasable syntax and set `erasableSyntaxOnly` so `tsc` flags the rest; use a union or `as const` object for `enum` | [scripts](integration.md#scripts) |
| A type import without the `type` keyword, or an import without the `.ts` extension: Node treats the first as a value import (runtime error) and requires extensions | Use `import type` or inline `type`, write `./file.ts`, and set `verbatimModuleSyntax` and `allowImportingTsExtensions` (or `rewriteRelativeImportExtensions` when emitting) | [single-package layout](integration.md#project-layout-single-package) |
| A `tsconfig` `paths` alias in code that Node runs: Node ignores `tsconfig.json`, does not transform `paths` and the import errors | Use `package.json` `imports` (`#lib/*`) | [single-package layout](integration.md#project-layout-single-package) |
| Shipping a package whose entry is `.ts`: Node refuses `.ts` files under `node_modules` | Publish compiled JavaScript and declarations (tsdown) | [single-package layout](integration.md#project-layout-single-package) |

## CI

| Mistake | Fix | Link |
|---|---|---|
| Setting Vitest `reporters` explicitly and losing failure annotations: a configured list replaces the default list, and `github-actions` is only added automatically when no list is configured | List `'github-actions'` next to `'default'` and the file reporters | [test reporters](ci.md#test-reporters) |
| Uploading the shard blobs without hidden files: Vitest 5 writes them to `.vitest/blob/`, a dot-directory | Set `include-hidden-files: true` on the upload, as the Vitest docs do for the `.vitest` path | [sharding](ci.md#sharding) |
| `actions/setup-node` with `cache: pnpm` before pnpm exists: it expects the package manager to be installed already | Install pnpm first (`pnpm/action-setup`), or use `pnpm/setup` | [CI install](ci.md#install) |
| `pnpm install` fails in CI with `ERR_PNPM_IGNORED_BUILDS`: dependency build scripts not listed in `allowBuilds` are unreviewed, and `strictDepBuilds` defaults to `true` | Review each package and list it in `allowBuilds` (the `pnpm` skill) | [CI install](ci.md#install) |
| Running the affected-only filter `pnpm -F "...[origin/main]"` on a default checkout: pnpm compares against the merge base with `origin/main`, and `actions/checkout` fetches a single commit unless told otherwise, so that history may be missing | Set `fetch-depth: 0` on the checkout | [monorepos](ci.md#monorepos) |

## Workspaces and config

| Mistake | Fix | Link |
|---|---|---|
| Type-aware lint or `tsc` run before sibling packages are built: types come from `dist/*.d.ts` that do not exist yet | Build dependencies first, use `tsc -b` references, or point `exports` at source with `customConditions` | [order and why](integration.md#order-and-why) |
| A root tsconfig with a broad `include` (`**/*`) behind type-aware lint: linting slows down significantly | Keep `include` tight | [performance: oxlint](performance.md#oxlint) |
| A new `vitest.config.ts` beside an app's `vite.config.ts`: Vitest then ignores `vite.config.ts` entirely, so app plugins and aliases vanish in tests | Move the settings into a `test` key in `vite.config.ts`, or call `mergeConfig` with the Vite config | [config files](integration.md#config-files) |
| Running `vitest` from a package directory and expecting the root config: Vitest 5 does not look up parent directories for config | Pass `--config` or run from the root; use `test.projects` for one run across packages | [monorepos](ci.md#monorepos) |

## Sources

- https://devblogs.microsoft.com/typescript/announcing-typescript-7-0/
- https://nodejs.org/docs/latest-v24.x/api/typescript.html
- https://www.typescriptlang.org/tsconfig/
- https://oxc.rs/docs/guide/usage/linter/type-aware
- https://github.com/oxc-project/tsgolint
- https://typescript-eslint.io/users/dependency-versions
- https://vite.dev/guide/features
- https://vitest.dev/guide/migration
- https://vitest.dev/guide/reporters
- https://vitest.dev/guide/improving-performance
- https://vitest.dev/guide/testing-types
- https://vitest.dev/config/
- https://raw.githubusercontent.com/vitest-dev/vitest/main/packages/vitest/package.json
- https://raw.githubusercontent.com/vitest-dev/vitest/main/packages/coverage-v8/package.json
- https://tsdown.dev/guide/getting-started
- https://pnpm.io/workspaces
- https://pnpm.io/package_json
- https://pnpm.io/continuous-integration
- https://pnpm.io/settings/build
- https://pnpm.io/filtering
- https://github.com/actions/setup-node
- https://github.com/actions/checkout
- https://github.com/DefinitelyTyped/DefinitelyTyped/tree/master/types/node

Verified against TypeScript 7.0.2, Vitest 5.0.5, Vite 8.3.5, tsdown 0.23.4, oxlint 1.90.0, oxlint-tsgolint 7.0.2005, Node.js 24.23.0 and pnpm 12.15.0 on 2026-12-03.
