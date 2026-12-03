# tsconfig.json

Scope: the compiler options that matter for modern projects, the recommended strict set, Node ESM settings, and what 6.0/7.0 changed by default or removed.

Applies to: TypeScript 7.0 (native `tsc`), with `since` versions back to 4.4

## Contents
- File format and inheritance
- 7.0 defaults (changed in 6.0)
- Recommended strict set
- Environment: target, lib, types
- File layout: rootDir, outDir, include
- Emit options
- Interop constraints
- Recipes (Node app, Node library, bundler app, typecheck-only)
- Removed options (do not generate)

## File format and inheritance

- JSONC: comments and trailing commas are allowed.
- `extends` accepts a string or an array (since 5.0); later entries win. Packages work: `"extends": "@tsconfig/node24/tsconfig.json"`.
- `files`, `include`, `exclude` are NOT merged across `extends`; the child replaces them. `references` is never inherited.
- Paths in an extended config resolve relative to the file that declares them, except `${configDir}` (since 5.5) which resolves relative to the config that is actually loaded. Use `${configDir}` in shared bases.
- `tsc --showConfig` prints the effective merged config (also shows implied `moduleResolution`/`moduleDetection`).
- `tsc --init` (minimal since 5.9) writes: `module: nodenext`, `target: esnext`, `types: []`, `sourceMap`, `declaration`, `declarationMap`, `noUncheckedIndexedAccess`, `exactOptionalPropertyTypes`, `strict`, `jsx: react-jsx`, `verbatimModuleSyntax`, `isolatedModules`, `noUncheckedSideEffectImports`, `moduleDetection: force`, `skipLibCheck`.

## 7.0 defaults (introduced in 6.0)

| Option | Default at 7.0 | Before 6.0 | Restore old behaviour |
|---|---|---|---|
| `strict` | `true` | `false` | `"strict": false` |
| `module` | `esnext` | `commonjs` (target-dependent) | set explicitly |
| `target` | `es2025` (latest stable ES) | `es5` | set explicitly |
| `moduleResolution` | `nodenext` if `module: nodenext`; `node16` if `module: node16`/`node18`/`node20`; otherwise `bundler` | varied | set explicitly |
| `types` | `[]` (no automatic `@types/*` globals) | all `node_modules/@types/*` | `"types": ["*"]` or list them: `["node"]` |
| `rootDir` | directory containing `tsconfig.json` | common root of inputs | `"rootDir": "./src"` |
| `noUncheckedSideEffectImports` | `true` | `false` | `false` |
| `libReplacement` | `false` | `true` | `true` |
| `stableTypeOrdering` | always on in 7.0 | n/a | cannot be disabled |
| `esModuleInterop`, `allowSyntheticDefaultImports` | always `true` | `false` | cannot be `false` |
| `alwaysStrict` | always `true` | follows `strict` | cannot be `false` |
| `forceConsistentCasingInFileNames` | `true` | `true` (since 5.0) | |
| `useDefineForClassFields` | `true` for target >= ES2022 | same | |

Consequences:
- Missing `"types": ["node"]` -> TS2591 `Cannot find name 'process'` and even `Cannot find name 'node:fs'` on `import ... from "node:fs"`.
- `tsconfig.json` at repo root with sources in `src/` and no `rootDir` -> TS5011 ("The common source directory ... is './src'. The 'rootDir' setting must be explicitly set"), and output would land in `dist/src/`.

## Recommended strict set

`strict: true` (default) enables: `noImplicitAny`, `noImplicitThis`, `strictNullChecks`, `strictFunctionTypes`, `strictBindCallApply`, `strictPropertyInitialization`, `useUnknownInCatchVariables`, `strictBuiltinIteratorReturn` (since 5.6), `alwaysStrict`.

Add on top (not in `strict`):

| Option | Why |
|---|---|
| `noUncheckedIndexedAccess` | `arr[i]` / `record[k]` include `undefined`. |
| `exactOptionalPropertyTypes` | `{ a?: string }` rejects explicit `a: undefined`. |
| `noImplicitOverride` | Requires `override` on overriding members. |
| `noImplicitReturns` | All code paths return. |
| `noFallthroughCasesInSwitch` | Non-empty case fallthrough is an error. |
| `noPropertyAccessFromIndexSignature` | Forces `obj["k"]` for index-signature keys (optional; some teams find it noisy). |
| `noUnusedLocals`, `noUnusedParameters` | Optional; many teams leave this to the linter. |
| `verbatimModuleSyntax` | Imports/exports emitted as written; forces `import type`. |
| `isolatedModules` | Each file transpilable alone (implied by `verbatimModuleSyntax` for most checks; keep it explicit for tools). |
| `erasableSyntaxOnly` (since 5.8) | No enums / namespaces / parameter properties; required for Node type stripping. |
| `isolatedDeclarations` (since 5.5) | Libraries only; explicit export types for fast `.d.ts` emit. |
| `skipLibCheck` | Speed; skips checking `.d.ts` in `node_modules` and your own `.d.ts`. |

## Environment: target, lib, types

- `target`: values `es2015`...`es2025`, `esnext` (no `es3`, `es5`). Match the oldest runtime: Node 24 -> `es2025` is safe; Node 20 -> `es2023` (what `module: node20` implies).
- `lib`: defaults from `target`. Add pieces only when needed: `["es2025", "esnext.disposable"]` for `using` on Node 24. Browser: add `"dom"` (includes iterable/asynciterable since 6.0). Never add `dom` to a Node-only project.
- `types`: list ambient packages explicitly: `["node"]`, `["node", "vitest/globals"]`. Must install `@types/node` matching the runtime major.
- `typeRoots`: rarely needed; for local ambient folders prefer `include`.

## File layout

- `rootDir`: set explicitly (`"./src"`) when emitting. Everything included must be under it (TS6059 otherwise).
- `outDir`: `"./dist"`. With `declaration`, `.d.ts` goes next to `.js` unless `declarationDir`.
- `include`: `["src"]`. Tests either in `include` of a separate `tsconfig.test.json` or a typecheck-only root config.
- `tsBuildInfoFile`: with `incremental`/`composite`; default sits next to output (or next to tsconfig with `noEmit`).

## Emit options

| Option | Use |
|---|---|
| `declaration`, `declarationMap` | Libraries; map enables go-to-source in consumers. |
| `sourceMap` / `inlineSources` | Debuggable stack traces. |
| `noEmit` | Type-check only (bundler / runtime does transpile). |
| `emitDeclarationOnly` | JS by another tool, `.d.ts` by tsc. |
| `noEmitOnError` | Don't write output on errors (CI builds). |
| `noCheck` (since 5.6) | Emit without type-checking (fast emit job; run `--noEmit` check separately). |
| `stripInternal` | Drop `/** @internal */` declarations from `.d.ts`. |
| `importHelpers` | Use `tslib` instead of inline helpers (needs `tslib` dependency). |
| `removeComments` | Keep false for libraries (TSDoc lives in `.d.ts`). |
| `rewriteRelativeImportExtensions` (since 5.7) | Write `./x.ts` in source, emit `./x.js`. |

## Interop constraints

| Option | Note |
|---|---|
| `verbatimModuleSyntax` | With `module: commonjs` (or CJS files under nodenext) ESM syntax is an error (TS1287); write `import x = require()` / `export =` or switch file to ESM. |
| `isolatedModules` | Errors on re-exporting types without `type`, `const enum` across files, etc. |
| `erasableSyntaxOnly` | TS1294 on `enum`, `namespace`, parameter properties, `import =`. |
| `allowImportingTsExtensions` | `import "./x.ts"` with `noEmit`/`emitDeclarationOnly` (works with `bundler` and `nodenext`). |
| `resolveJsonModule` | JSON imports; under nodenext ESM needs `with { type: "json" }` (since 5.7). |
| `allowArbitraryExtensions` (since 5.0) | `import "./x.css"` if `x.d.css.ts` exists. |

## Recipes

Node 24 ESM app or library (emits with tsc): see `assets/tsconfig.base.json` + `assets/tsconfig.node-library.json`.

```jsonc
// Bundler-based app (Vite etc.): tsc only type-checks
{
  "extends": "./tsconfig.base.json",
  "compilerOptions": {
    "module": "preserve",          // implies moduleResolution bundler
    "noEmit": true,
    "allowImportingTsExtensions": true,
    "lib": ["es2025", "dom"],
    "types": ["vite/client"]
  },
  "include": ["src"]
}
```

```jsonc
// Code run directly by Node 24 type stripping (node file.ts)
{
  "compilerOptions": {
    "module": "nodenext",
    "noEmit": true,
    "erasableSyntaxOnly": true,
    "verbatimModuleSyntax": true,
    "allowImportingTsExtensions": true,   // or rewriteRelativeImportExtensions when also emitting
    "types": ["node"]
  }
}
```

## Removed options (never generate)

Hard errors at 7.0 (TS5102/TS5108): `baseUrl`, `outFile`, `downlevelIteration`, `target: es5`, `moduleResolution: node`/`node10`/`classic`, `module: amd`/`umd`/`system`/`none`, `esModuleInterop: false`, `allowSyntheticDefaultImports: false`, `alwaysStrict: false`.
Unknown options (removed in 5.5, TS5023): `importsNotUsedAsValues`, `preserveValueImports`, `out`, `charset`, `keyofStringsOnly`, `noImplicitUseStrict`, `noStrictGenericChecks`, `suppressExcessPropertyErrors`, `suppressImplicitAnyIndexErrors`, project-reference `prepend`. `ignoreDeprecations: "6.0"` does not revive anything in 7.0. Details and replacements: deprecations.md.

## Sources
- https://www.typescriptlang.org/tsconfig
- https://www.typescriptlang.org/docs/handbook/modules/reference.html
- https://devblogs.microsoft.com/typescript/announcing-typescript-6-0/
- https://devblogs.microsoft.com/typescript/announcing-typescript-7-0/
- https://github.com/tsconfig/bases

Verified against TypeScript 7.0.2 on 2026-12-02.
