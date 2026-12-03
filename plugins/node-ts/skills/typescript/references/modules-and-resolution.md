# Modules and module resolution

Scope: choosing `module` / `moduleResolution`, module format detection, import specifiers and extensions, `package.json` `exports`/`imports`, and CommonJS interop, as of TypeScript 7.0.

Applies to: TypeScript 7.0 (native `tsc`), with `since` versions back to 4.4

## Contents
- Choosing settings
- `module` values
- `moduleResolution` values
- How a file's format is decided (nodenext)
- Import specifiers and extensions
- `verbatimModuleSyntax` and type-only imports
- package.json `exports` / `imports`
- CommonJS interop
- `paths` without `baseUrl`
- Debugging resolution

## Choosing settings

| Code is run by | `module` | `moduleResolution` | Extensions in relative imports |
|---|---|---|---|
| Node directly (tsc emits JS) | `nodenext` (floating) or `node20` (stable) | implied | `.js` (or `.ts` + `rewriteRelativeImportExtensions`) |
| Node type stripping (`node file.ts`) | `nodenext` | implied | `.ts` + `allowImportingTsExtensions` + `noEmit` |
| A bundler (Vite, Rolldown, esbuild, webpack) | `preserve` (or `esnext`) | `bundler` (implied) | optional |
| A library consumed by both Node and bundlers | `nodenext` | implied | `.js` — code valid under nodenext also works in bundlers; the reverse is not true |
| Bun | `preserve` | `bundler` | optional |

Rule: libraries must type-check under `nodenext`; `bundler` resolution hides errors Node users will hit.

## `module` values (7.0)

`commonjs`, `es2015`/`es6`, `es2020`, `es2022`, `esnext`, `node16`, `node18` (since 5.8), `node20` (since 5.9), `nodenext`, `preserve` (since 5.4).
Removed: `amd`, `umd`, `system`, `none`.

| Value | Models | Notes |
|---|---|---|
| `node16` | Node 16 | No import attributes; no `require(esm)`. |
| `node18` | Node 18 | Import attributes; no `require(esm)`. |
| `node20` | Node 20+ | Stable; `require(esm)` allowed; implies `target: es2023`. |
| `nodenext` | latest Node | Floats with new TS versions; implies `target: esnext`; `require(esm)` allowed. |
| `preserve` | bundlers | Keeps `import`/`export` and `import x = require()` as written; implies `moduleResolution: bundler`, `esModuleInterop`, `resolveJsonModule`. |
| `esnext` | ESM output | Default at 7.0; needed for `import defer`. |
| `commonjs` | CJS output | Since 6.0 may be combined with `moduleResolution: bundler`. |

## `moduleResolution` values (7.0)

Only `node16`, `nodenext`, `bundler`. (`node`/`node10`, `classic` removed.)
- `module: nodenext` requires `moduleResolution: nodenext` (or unset) — TS5109/TS5110 otherwise.
- `bundler` requires `module` `preserve`, `commonjs`, or `es2015`+ (TS5095).
- `bundler`: honours `exports`/`imports` with `import` + `types` + `default` conditions (`require` for `require()` calls), does not require extensions, allows `require()` in TS files under `preserve`.
- `customConditions`: extra conditions (e.g. `["development"]` or a monorepo `"source"` condition pointing at `.ts`). Works with `bundler`/`node16`/`nodenext`.
- `resolvePackageJsonExports` / `resolvePackageJsonImports`: default `true` for all three modes; leave alone.

## How a file's format is decided (nodenext / node16-20)

| File | Format |
|---|---|
| `.mts` / `.mjs` / `.d.mts` | ESM |
| `.cts` / `.cjs` / `.d.cts` | CJS |
| `.ts` / `.tsx` / `.js` | nearest `package.json` `"type"`: `"module"` -> ESM; missing or `"commonjs"` -> CJS |

- Missing `"type": "module"` is the #1 cause of surprise CJS: TS2856 "Import attributes are not allowed on statements that compile to CommonJS 'require' calls", TS1287 with `verbatimModuleSyntax`, or `import.meta` errors.
- `moduleDetection` is `force` under node16+ modes (every non-declaration file is a module).
- Emit follows format: ESM files keep `import`; CJS files get `require`.

## Import specifiers and extensions

- Under nodenext, relative ESM imports need a full extension: write `./util.js` (resolved to `util.ts` at check time). Directory imports (`./dir`) and extensionless imports fail in ESM (TS2835 suggests the fix).
- `.mts` -> import as `.mjs`; `.cts` -> `.cjs`.
- `rewriteRelativeImportExtensions` (since 5.7): write `./util.ts`; emit rewrites to `./util.js` (also `.mts`->`.mjs`, `.cts`->`.cjs`). Only rewrites *relative* paths; does not rewrite `paths` aliases or bare specifiers. Dynamic `import(expr)` with a non-literal expression gets a runtime `__rewriteRelativeImportExtension` helper.
- `allowImportingTsExtensions`: allows `./util.ts` without rewriting; requires `noEmit` or `emitDeclarationOnly`.
- `node:` built-ins: always use the `node:` prefix; types come from `@types/node` listed in `types`.
- JSON: under nodenext ESM, `import data from "./d.json" with { type: "json" }` is required (since 5.7) and only default import is allowed. Needs `resolveJsonModule`.
- Side-effect imports (`import "./polyfill.js"`) are resolved and checked by default (`noUncheckedSideEffectImports: true` since 6.0). For CSS etc. add an ambient `declare module "*.css";`.

## `verbatimModuleSyntax` and type-only imports

Since 5.0. What you write is what is emitted: imports without `type` are kept even if only types are used.

```ts
import type { Config } from "./config.js";          // erased
import { load, type Options } from "./load.js";     // `load` kept, `Options` erased
export type { Config };                              // type re-export must be marked
import fs = require("node:fs");                      // CJS-only form; error in ESM files
```
- Replaces removed `importsNotUsedAsValues` / `preserveValueImports`.
- In CommonJS-format files, ESM syntax is an error (TS1287): either make the file ESM (`.mts` / `"type": "module"`) or use `import x = require()` / `export =`.
- Required in practice for Node type stripping and for single-file transpilers (esbuild, swc, oxc).

## package.json `exports` / `imports`

TS resolves the same conditions Node does, plus `types`.

```jsonc
{
  "name": "my-lib",
  "type": "module",
  "exports": {
    ".": {
      "types": "./dist/index.d.ts",     // should come first within its block
      "default": "./dist/index.js"
    },
    "./feature": { "types": "./dist/feature.d.ts", "default": "./dist/feature.js" },
    "./package.json": "./package.json"
  },
  "imports": {
    "#internal/*": "./src/internal/*",   // subpath imports must start with '#'
    "#/*": "./src/*"                      // '#/' prefix allowed since 6.0
  }
}
```
- Condition order matters: first matching key wins. Put `"types"` before `"import"`/`"require"`/`"default"`.
- Dual package (rare; prefer ESM-only + `require(esm)`): give each branch its own types: `"import": { "types": "./dist/index.d.ts", "default": "./dist/index.js" }, "require": { "types": "./dist/index.d.cts", "default": "./dist/index.cjs" }`. A `.d.ts` describing CJS but served for ESM causes "masquerading as ESM/CJS" bugs.
- When `exports` exists, `typesVersions`, `main`, `types` are ignored by node16+/bundler resolution for that package; keep `types` for older tooling only.
- Self-reference by package name works once `exports` is defined.
- `imports` targets may point at `.ts` source when `allowImportingTsExtensions`/type stripping is used; for emitted packages point at `dist`, or use conditions: `{ "#x": { "source": "./src/x.ts", "default": "./dist/x.js" } }` + `customConditions: ["source"]`.

## CommonJS interop

- `esModuleInterop` and `allowSyntheticDefaultImports` are always on (cannot be `false` since 6.0/7.0).
- ESM importing CJS (nodenext): `import pkg from "cjs-pkg"` gives `module.exports`; named imports work only for properties Node's static export detection (merve) finds. When types and runtime disagree, use the default import and destructure.
- CJS importing ESM: `require("esm-pkg")` allowed under `nodenext`/`node20` (Node 20.19+/22.12+ support `require(esm)`), not under `node16`/`node18` (TS1479 there: use dynamic `import()`).
- `export =` / `import x = require()` are TS-only (forbidden by `erasableSyntaxOnly`); only for CJS-format files and declaration files of CJS packages.
- `export default` in a CJS-format file emits `exports.default`; consumers in CJS need `.default`. Avoid default exports in libraries that may be required.

## `paths` without `baseUrl`

`baseUrl` is removed in 7.0. `paths` values are resolved relative to the tsconfig that declares them:

```jsonc
"paths": { "@app/*": ["./src/*"] }       // was: baseUrl "." + "@app/*": ["src/*"]
"paths": { "*": ["./src/*"] }            // emulates old baseUrl lookup (avoid)
```
- `paths` only affects type resolution; tsc does not rewrite them in emitted JS. Runtime needs the same mapping (bundler alias, or better, package.json `imports` `#` subpaths, which Node understands natively).
- Prefer `imports` (`#/*`) over `paths` for Node projects.

## Debugging resolution

- `tsc --traceResolution | grep "my-module"` — every lookup step.
- `tsc --explainFiles` — why each file is in the program.
- `tsc --listFilesOnly` — just the file list.
- `tsc --showConfig` — effective `module`/`moduleResolution`.
- For published packages run "Are the types wrong?" (`npx @arethetypeswrong/cli --pack`) to catch exports/condition mistakes.

## Sources
- https://www.typescriptlang.org/docs/handbook/modules/reference.html
- https://www.typescriptlang.org/docs/handbook/modules/guides/choosing-compiler-options.html
- https://www.typescriptlang.org/docs/handbook/modules/appendices/esm-cjs-interop.html
- https://nodejs.org/api/packages.html
- https://nodejs.org/docs/latest-v24.x/api/esm.html
- https://devblogs.microsoft.com/typescript/announcing-typescript-4-7/
- https://devblogs.microsoft.com/typescript/announcing-typescript-6-0/

Verified against TypeScript 7.0.2 on 2026-12-02.
