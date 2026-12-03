# Toolchain deprecations

Tools, workflows and cross-tool wiring replaced or changed in this toolchain, with the version and replacement.

Applies to: TypeScript 7.0, Node.js 24, pnpm 12, oxlint 1.x with oxlint-tsgolint 7.x, Vitest 5, Vite 8, tsdown 0.23

## Contents

- [How to use this list](#how-to-use-this-list)
- [Replaced tools and workflows](#replaced-tools-and-workflows)
- [Changed wiring](#changed-wiring)
- [Sources](#sources)

## How to use this list

Each row is **Item**, **Status**, **Since**, **Replacement**. Never generate an item marked deprecated, removed or
replaced for new work. List only items an official source confirms, and write "not stated" in **Since** when the
source gives no version. A status of "not deprecated" means the owner's page carries no deprecation notice and the
tool is replaced only inside this toolchain.

Removals inside one tool (tsconfig options, oxlint flags, tsdown options, Vite options, Vitest options, pnpm settings,
Node APIs) are in that tool's own deprecations file: the sibling skills `typescript`, `oxlint`, `tsdown`, `vite`,
`vitest`, `pnpm` and `nodejs`.

## Replaced tools and workflows

| Item | Status | Since | Replacement |
|---|---|---|---|
| `tsgo` command and the `@typescript/native-preview` package | Preview names: the README of the typescript-go staging repo (closed and archived; development continues in `microsoft/TypeScript`) says that for TypeScript 7.0 RC and later the command name is `tsc` | 7.0 RC | `tsc` from the `typescript` package; replace `tsgo` in scripts and CI. See [scripts](integration.md#scripts) |
| `import ts from "typescript"` as a programmatic API (`createProgram`, `transpileModule`, language-service plugins) | Not shipped in 7.0; the announcement expects a new, different API in 7.1 | 7.0 | A TypeScript 6 alias (`@typescript/typescript6`) for the tools that need it. See [cross-tool compatibility](version-matrix.md#cross-tool-compatibility) |
| typescript-eslint against TypeScript 7 as the project's `typescript` | Not deprecated; 7.0 is outside its supported range (`>=4.8.4 <6.1.0` when read) | 7.0 | The TypeScript 6 alias, or oxlint. See [the lint step](decision-guides.md#the-lint-step) |
| ESLint as the lint step | Not deprecated; replaced inside this toolchain | not stated | oxlint with oxlint-tsgolint. `@oxlint/migrate` converts ESLint v9 and v10 flat configs; a legacy `.eslintrc` must become a flat config first; `oxlint && eslint` bridges the move |
| `ts-node` for running erasable TypeScript scripts | Not deprecated (its README carries no notice); replaced for erasable syntax by built-in type stripping | Node 24.12.0 (type stripping stable) | `node file.ts` with `erasableSyntaxOnly`, plus `tsc --noEmit` for types. See [running a TypeScript file](decision-guides.md#running-a-typescript-file) |
| `tsup` | Its README says it is no longer actively maintained and recommends tsdown | not stated | tsdown: run `npx tsdown-migrate`, clear its warnings on tsdown 0.22.14, then upgrade to 0.23 or later (the `tsdown` skill) |
| `pnpm/action-setup` plus `actions/setup-node` | Not deprecated; the action documents support for pnpm 12 and earlier, and `pnpm/setup` can replace `actions/setup-node` | `pnpm/setup`: pnpm 11 | `pnpm/setup` with `runtime: node@24`. See [CI install](ci.md#install) |
| `packageManager` field for a version range | Legacy field in the pnpm docs: it names one exact version | not stated | `devEngines.packageManager`. See [engines and devEngines](version-matrix.md#engines-devengines-and-typesnode) |

## Changed wiring

| Item | Status | Since | Replacement |
|---|---|---|---|
| `vite` installed as a direct dependency of `vitest` | Changed: now a required peer dependency; Vitest 5 needs Vite 6.4.0 or later and Node 22.12.0 or later | Vitest 5.0 | Declare `vite` in the project. See [cross-tool compatibility](version-matrix.md#cross-tool-compatibility) |
| Blob reports in `.vitest-reports/blob-*.json` | Moved | Vitest 5.0 | `.vitest/blob/blob-*.json`; update the artifact upload and download steps. See [sharding](ci.md#sharding) |
| JUnit and JSON reporters writing to stdout | Changed: output goes to a file by default | Vitest 5.0 | `.vitest/junit/output.xml` and `.vitest/json/output.json`; set `outputFile`, or the reporter's `stdout` option to keep stdout. See [test reporters](ci.md#test-reporters) |
| Node 25 (and other odd releases) as a tsdown runtime | Removed: Node 25 support dropped | tsdown 0.23.0 | Node `^22.18.0`, `^24.11.0` or `>=26.0.0`; this stack uses Node 24. See [cross-tool compatibility](version-matrix.md#cross-tool-compatibility) |

## Sources

- https://github.com/microsoft/typescript-go
- https://github.com/microsoft/TypeScript/releases
- https://devblogs.microsoft.com/typescript/announcing-typescript-7-0/
- https://typescript-eslint.io/users/dependency-versions
- https://oxc.rs/docs/guide/usage/linter/migrate-from-eslint
- https://nodejs.org/docs/latest-v24.x/api/typescript.html
- https://github.com/TypeStrong/ts-node
- https://github.com/egoist/tsup
- https://tsdown.dev/guide/migrate-from-tsup
- https://tsdown.dev/guide/getting-started
- https://github.com/rolldown/tsdown/releases/tag/v0.23.0
- https://github.com/pnpm/action-setup
- https://pnpm.io/continuous-integration
- https://pnpm.io/package_json
- https://vitest.dev/guide/migration

Verified against TypeScript 7.0.2, Vitest 5.0.5, Vite 8.3.5, tsdown 0.23.4, oxlint 1.90.0, oxlint-tsgolint 7.0.2005, Node.js 24.23.0 and pnpm 12.15.0 on 2026-12-03.
