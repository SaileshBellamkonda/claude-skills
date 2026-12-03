# How the tools fit together

Scope: which tool owns which job, which config file each reads, recommended package.json scripts and their order, and a generic ESM-only Node 24 project layout.

Applies to: TypeScript 7.0, Node.js 24, pnpm 12, oxlint 1.x with oxlint-tsgolint 7.x, Vitest 5, Vite 8, tsdown 0.23

## Contents

- [Responsibilities](#responsibilities)
- [Shared engines](#shared-engines)
- [Config files](#config-files)
- [Scripts](#scripts)
- [Order and why](#order-and-why)
- [Project layout (single package)](#project-layout-single-package)
- [Project layout (workspace)](#project-layout-workspace)
- [Common wiring mistakes](#common-wiring-mistakes)
- [Sources](#sources)

## Responsibilities

| Job | Tool | Not this tool |
|---|---|---|
| Install, workspaces, catalogs, script runner | pnpm | - |
| Runtime, `.ts` type stripping for scripts | Node 24 | - |
| Type checking (the only full type check) | `tsc` (TypeScript 7) | tsdown, Vite, Vitest and oxlint do **not** type-check |
| Lint (syntax rules + type-aware rules) | oxlint + oxlint-tsgolint | - |
| Unit/integration tests, coverage | Vitest (runs on Vite) | - |
| Library / Node CLI bundle + `.d.ts` | tsdown | Vite (use for apps) |
| App dev server and app bundle | Vite | tsdown |

Rule: every transformer in this stack (Oxc in Vite/Vitest/tsdown, Node type stripping) **erases** types without checking them. `tsc --noEmit` is the type gate.

## Shared engines

| Engine | Used by |
|---|---|
| Rolldown (bundler) | Vite 8 (dev pre-bundle + build), tsdown |
| Oxc (parser/transformer/minifier) | Vite 8, Vitest 5 (through Vite), tsdown, oxlint |
| typescript-go (TS 7) | `tsc`, oxlint-tsgolint, tsdown `tsgo` dts generator |

Consequences: one plugin model for Vite and tsdown; TS syntax the transformers handle is the same everywhere; tsconfig must be valid for TS 7 for both `tsc` and type-aware lint.

## Config files

| File | Read by | Skill |
|---|---|---|
| `package.json` | everything (`type`, `exports`, `engines`, `devEngines`, scripts) | `nodejs`, `pnpm` |
| `pnpm-workspace.yaml` | pnpm (packages, catalogs, settings) | `pnpm` |
| `tsconfig.json` | `tsc`, oxlint-tsgolint (nearest tsconfig per file), tsdown (dts, target hints), Vite/Vitest (only some options, e.g. `paths` if a plugin reads them) | `typescript` |
| `.oxlintrc.json` / `oxlint.config.ts` | oxlint | `oxlint` |
| `vitest.config.ts` (or `test` in `vite.config.ts`) | Vitest | `vitest` |
| `vite.config.ts` | Vite (and Vitest if no `vitest.config.ts`) | `vite` |
| `tsdown.config.ts` | tsdown | `tsdown` |

Keep `vitest.config.ts` separate from `vite.config.ts` in libraries; in apps, Vitest may share `vite.config.ts` via `defineConfig` from `vitest/config`.

## Scripts

```json
{
  "scripts": {
    "lint": "oxlint --type-aware --deny-warnings",
    "lint:fix": "oxlint --type-aware --fix",
    "typecheck": "tsc --noEmit",
    "test": "vitest run",
    "test:watch": "vitest",
    "test:coverage": "vitest run --coverage",
    "build": "tsdown",
    "check": "pnpm run lint && pnpm run typecheck && pnpm run test && pnpm run build"
  }
}
```

| Script | Notes |
|---|---|
| `lint` | `--type-aware` is redundant if `options.typeAware: true` is in the config; harmless. `--deny-warnings` makes warnings fail CI. |
| `typecheck` | Use `tsc -b` (optionally `--noEmit`) with a solution tsconfig and project references. Never let the bundler stand in for this. |
| `test` | `vitest run` (no watch). `vitest` alone watches locally and runs once in CI (`CI` env). |
| `build` | tsdown for libraries/CLIs; `vite build` for apps; plain `tsc` emit is acceptable for simple packages. |
| Workspace root | `pnpm -r run <script>` (topological), or `pnpm -r --parallel run lint` for independent jobs. See the `pnpm` skill for filters. |

Run TS scripts (codegen, release tooling) with `node script.ts` (type stripping, erasable syntax only) instead of `ts-node`/`tsx`.

## Order and why

`install -> lint -> typecheck -> test -> build`

1. **install** with a frozen lockfile: every later step uses exact, reviewed versions.
2. **lint**: seconds; catches floating promises, unused code, import mistakes before slower steps.
3. **typecheck**: catches what transpile-only tests and builds would let through.
4. **test**: behaviour; coverage thresholds gate here.
5. **build**: last, so it only runs on code that passed; then validate package output (publint/attw in tsdown).

Exception (workspaces): if a package's types come from a sibling's built `dist/*.d.ts`, type-aware lint and `tsc` need that build first. Either build dependencies first (`pnpm -r --filter "<pkg>^..." run build`), use `tsc -b` project references, or point `exports` at source under a custom condition (`customConditions` in tsconfig) so no build is needed for checking.

## Project layout (single package)

```
.
├── package.json            "type": "module", exports -> dist, engines/devEngines
├── pnpm-workspace.yaml     pnpm settings (even for one package), optional catalog
├── pnpm-lock.yaml          committed
├── tsconfig.json           module/moduleResolution nodenext, noEmit or rootDir src, types ["node"]
├── .oxlintrc.json
├── vitest.config.ts
├── tsdown.config.ts        entry src/index.ts, dts, exports check
├── src/
│   ├── index.ts            public API
│   ├── cli.ts              optional bin entry (#!/usr/bin/env node)
│   └── *.test.ts           colocated unit tests (or tests/)
└── dist/                   build output, git-ignored, the only thing published ("files": ["dist"])
```

- ESM-only: `"type": "module"`, no CJS output unless consumers need it; Node 24 consumers can `require()` ESM.
- Relative imports carry extensions (`./util.ts` with `rewriteRelativeImportExtensions`, or `./util.js`); internal aliases via `package.json` `imports` (`#lib/*`), not tsconfig `paths`.
- Git-ignore `dist/`, `coverage/`, `reports/`, `*.tsbuildinfo`, `.vitest/`.

## Project layout (workspace)

```
.
├── package.json            private root: shared devDependencies (oxlint, typescript...), root scripts
├── pnpm-workspace.yaml     packages: ["packages/*"], catalog: one version per tool
├── tsconfig.base.json      shared strict options
├── tsconfig.json           optional solution file: "files": [], references
├── .oxlintrc.json          one root config (nested configs only when a package truly differs)
├── vitest.config.ts        optional root with test.projects
└── packages/
    └── <name>/
        ├── package.json    "typescript": "catalog:", internal deps "workspace:^"
        ├── tsconfig.json   extends ../../tsconfig.base.json
        ├── tsdown.config.ts
        └── src/
```

Put each tool version in the `catalog` once; packages reference `catalog:`. The version checker resolves these.

## Common wiring mistakes

| Mistake | Fix |
|---|---|
| Relying on `tsdown`/`vite build`/Vitest to catch type errors | Add `tsc --noEmit` to CI |
| `vite` missing from devDependencies (Vitest 5 peer) | Add `vite@^8.3.5` |
| `@vitest/coverage-v8` version differs from `vitest` | Same exact version |
| `typescript-eslint` or a TS-API tool breaks after TS 7 | Move lint to oxlint; alias TS 6 for tools that need the API |
| `@types/node` major != Node major | Pin `@types/node@^24` |
| Settings in `.npmrc` | Move to `pnpm-workspace.yaml` (since pnpm 11); only auth, registry, TLS, proxy and local-address settings are still read from `.npmrc` |

## Sources
- https://vitest.dev/guide/
- https://vite.dev/guide/
- https://tsdown.dev/guide/
- https://oxc.rs/docs/guide/usage/linter
- https://www.typescriptlang.org/docs/handbook/compiler-options.html
- https://nodejs.org/docs/latest-v24.x/api/typescript.html
- https://pnpm.io/workspaces
- https://pnpm.io/settings

Verified against TypeScript 7.0.2, Vitest 5.0.5, Vite 8.3.5, tsdown 0.23.4, oxlint 1.90.0, Node.js 24.23.0 and pnpm 12.15.0 on 2026-12-02.
