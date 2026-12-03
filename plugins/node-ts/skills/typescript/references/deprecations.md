# Deprecations and removals (up to 7.0)

Scope: options, values, syntax and APIs that are deprecated or gone at TypeScript 7.0, with the replacement. Never generate anything in the left column.

Applies to: TypeScript 7.0 (native `tsc`), with `since` versions back to 4.4

## Contents
- Removed in 7.0 (deprecated in 6.0)
- Removed in 5.5 (deprecated in 5.0)
- Syntax removals
- Default flips that look like removals
- Tooling / API removals
- `ignoreDeprecations`

## Removed in 7.0 (deprecated in 6.0)

Error codes at 7.0: TS5102 "Option 'X' has been removed", TS5108 "Option 'X=Y' has been removed".

| Removed | Replacement |
|---|---|
| `"baseUrl"` | Delete it; make `paths` entries relative to the tsconfig: `"@app/*": ["./src/*"]`. For bare-name lookup emulate with `"*": ["./src/*"]` (avoid). For Node prefer package.json `imports` (`#/*`). |
| `"outFile"` | A bundler (Rolldown, esbuild, tsdown, Vite). For bundled `.d.ts` use a declaration bundler. |
| `"downlevelIteration"` | Nothing; targets are ES2015+ so native iteration is used. |
| `"target": "es5"` (and `es3`) | `es2015` minimum; for ES5 output transpile with another tool (Babel/SWC). |
| `"moduleResolution": "node"` / `"node10"` | `nodenext` (Node) or `bundler` (bundlers, Bun). |
| `"moduleResolution": "classic"` | `nodenext` or `bundler`. |
| `"module": "amd"` / `"umd"` / `"system"` / `"none"` | `esnext`/`preserve` + a bundler, or `nodenext`. `/// <amd-module />` has no effect. |
| `"esModuleInterop": false` | Remove (always on). Fix `import * as x` calls of CJS functions to default imports. |
| `"allowSyntheticDefaultImports": false` | Remove (always on). |
| `"alwaysStrict": false` | Remove; code is always strict. Rename reserved-word identifiers (`let`, `static`, `implements`...), fix sloppy `this`. |
| `/// <reference no-default-lib="true"/>` | `noLib` or `libReplacement`. |
| `stableTypeOrdering: false` | Ignored; ordering is always stable in 7.0. |

## Removed in 5.5 (deprecated in 5.0)

Unknown at 7.0 (TS5023 "Unknown compiler option").

| Removed | Replacement |
|---|---|
| `importsNotUsedAsValues` | `verbatimModuleSyntax: true` |
| `preserveValueImports` | `verbatimModuleSyntax: true` |
| `out` | `outDir` (or a bundler) |
| `charset` | Nothing (UTF-8 assumed) |
| `keyofStringsOnly` | Use `Extract<keyof T, string>` / `keyof T & string` |
| `noImplicitUseStrict` | Nothing (always strict) |
| `noStrictGenericChecks` | Fix the generic errors |
| `suppressExcessPropertyErrors` | Fix or use `satisfies`/explicit types |
| `suppressImplicitAnyIndexErrors` | Add index signatures or `Record<string, T>`; narrow keys with `keyof` |
| `target: "ES3"` | `es2015`+ |
| `prepend` in project references | A bundler |

## Syntax removals

| Removed | Replacement | Error |
|---|---|---|
| `module Foo { }` (namespace via `module`) | `namespace Foo { }`; ambient `declare module "pkg" { }` stays valid | TS1540 |
| Import assertions `import x from "./a.json" assert { type: "json" }` (also in `import()`) | Import attributes `with { type: "json" }` (since 5.3) | TS2880 |
| JS/JSDoc special cases in `.js` checking: `@enum`, `@class`, Closure function types, standalone `?`, postfix `!`, value-as-type | See language-features.md "JSDoc / JavaScript checking" | 7.0 |

## Default flips that look like removals

These are not errors but change behaviour silently when upgrading from 5.x:
- `types` defaults to `[]` -> add `"types": ["node"]` (or `["*"]` for old behaviour).
- `rootDir` defaults to the tsconfig directory -> set `"rootDir": "./src"` (TS5011 otherwise when emitting).
- `strict` defaults to `true`; `module` to `esnext`; `target` to `es2025`; `noUncheckedSideEffectImports` to `true`; `libReplacement` to `false`.
- `moduleResolution` defaults to `bundler` unless `module` is a node mode.
- `dom.iterable` / `dom.asynciterable` merged into `dom` (old names still accepted but empty).
- Passing files on the command line with a `tsconfig.json` present -> TS5112; use `-p` or `--ignoreConfig`.

## Legacy but still valid (prefer the modern form)

| Still accepted | Prefer |
|---|---|
| `experimentalDecorators` / `emitDecoratorMetadata` | Standard decorators (no flag). Keep legacy only for frameworks that require parameter decorators / reflect-metadata. |
| `enum`, `namespace`, parameter properties | Union of string literals / `as const` objects, ES modules, explicit fields (required with `erasableSyntaxOnly`). |
| `module: node16` | `nodenext` or `node20`. |
| `isolatedModules` alone | `verbatimModuleSyntax` (+ `isolatedModules`). |
| `paths` aliases for internal imports | package.json `imports` (`#/*`). |
| `typesVersions` | `exports` with `types` conditions. |

## Tooling / API removals

- The JS compiler API (`ts.createProgram`, `ts.transpileModule`, language service plugins) is not in the 7.0 `typescript` package. Use `@typescript/typescript6` for tools that need it (see compiler-cli.md).
- `tsgo` binary name (preview package `@typescript/native-preview`) -> `tsc` from `typescript@7`.

## `ignoreDeprecations`

- `"ignoreDeprecations": "5.0"` silenced 5.0 deprecations until 5.5; `"6.0"` silences 6.0 deprecations in 6.x only.
- In 7.0 it does not re-enable any removed option. Delete it after migrating; never add it in new configs.

## Sources
- https://devblogs.microsoft.com/typescript/announcing-typescript-6-0/
- https://devblogs.microsoft.com/typescript/announcing-typescript-7-0/
- https://www.typescriptlang.org/docs/handbook/release-notes/typescript-5-0.html
- https://www.typescriptlang.org/docs/handbook/release-notes/typescript-5-5.html

Verified against TypeScript 7.0.2 on 2026-12-02.
