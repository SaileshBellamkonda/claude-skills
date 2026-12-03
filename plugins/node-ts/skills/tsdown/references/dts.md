# Declaration files (dts)

How tsdown 0.23.4 emits `.d.ts`/`.d.mts`/`.d.cts` through rolldown-plugin-dts 0.28.x.

Applies to: tsdown 0.23.4 (baseline 0.23.0)

## Contents
- When dts is on
- Generators: tsc, oxc, tsgo
- isolatedDeclarations
- Options
- Output naming and dual format
- Declaration maps
- Dependencies in declarations
- Recipes

## When dts is on

`dts` unset is auto-detected, in this order:
1. `exe` enabled -> off.
2. `package.json` has `types` or `typings`, or any `types` condition inside `exports` -> on.
3. Resolved tsconfig has `compilerOptions.declaration: true` -> on.
4. Otherwise off.

Set `dts: true` (or an options object) explicitly in library configs; do not rely on detection. `dts: 'ci-only'` / `'local-only'` and `{ enabled: ... }` also work.

## Generators

`dts.generator: 'tsc' | 'oxc' | 'tsgo'` (since 0.23.0 the only way to pick one). If omitted:

| Condition | Generator |
|---|---|
| tsconfig `isolatedDeclarations: true` | `oxc` |
| TypeScript 7.x installed | `tsgo` (experimental; warns; needs a tsconfig file) |
| otherwise | `tsc` (needs `typescript` 5–6 API) |

| Generator | Speed | Requirements / limits |
|---|---|---|
| `tsc` | slowest | Full type system; supports `vue` / Volar `customLanguages`; tsc-only options below |
| `oxc` | fastest | Source must satisfy `isolatedDeclarations` (explicit return/export types). Does not type-check |
| `tsgo` | fast | TypeScript 7 native compiler; experimental API; no custom languages; requires `tsconfig`; `dts.tsgo.path` to point at a binary |

If TypeScript 7 is installed and tsgo fails, either enable `isolatedDeclarations` (-> oxc), set `generator: 'oxc'`, or install TypeScript 6 for `tsc`.

## isolatedDeclarations

```jsonc
// tsconfig.json
{ "compilerOptions": { "isolatedDeclarations": true, "declaration": true } }
```

- Every exported function/const/class member needs an explicit type annotation; `tsc --noEmit` reports violations (TS9xxx errors).
- Enables the `oxc` generator automatically. Tune with `dts: { oxc: { stripInternal: true } }` (defaults to tsconfig `stripInternal`).
- Run `tsc --noEmit` separately: oxc emits declarations without checking types.

## Options (`dts: { ... }`)

General:

| Option | Type | Default | Purpose |
|---|---|---|---|
| `generator` | `'tsc' \| 'oxc' \| 'tsgo'` | inferred | See above |
| `entry` | `string \| string[]` | — | Globs (with `!`) of extra files to emit declarations for |
| `cwd` | `string` | `process.cwd()` | Base for globs / tsconfig lookup |
| `tsconfig` | `string \| boolean` | tsdown's `tsconfig` | |
| `tsconfigRaw` | tsconfig object (no compilerOptions) | — | Merged over loaded tsconfig |
| `compilerOptions` | `CompilerOptions` | — | Merged over tsconfig: `{ stripInternal: true }` |
| `sourcemap` | `boolean` | tsconfig `declarationMap` | Emit `.d.ts.map` |
| `resolver` | `'oxc' \| 'tsc'` | `'oxc'` | Use `'tsc'` for awkward `@types/*` resolution |
| `dtsInput` | `boolean` | `false` | Entries are already `.d.ts` files |
| `emitDtsOnly` | `boolean` | `false` | Drop JS output, keep declarations |
| `cjsDefault` | `boolean` | `false` (tsdown sets it from top-level `cjsDefault` for CJS declarations) | `export default` -> `export =` |
| `sideEffects` | `boolean` | `false` | |
| `oxc` | Oxc `IsolatedDeclarationsOptions` | — | oxc generator only |
| `tsgo` | `{ path?: string }` | — | tsgo generator only |
| `customLanguages` | `CustomLanguage[]` | — | Experimental, Volar languages (tsc only) |

tsc-only (top level of `dts` at 0.23.4):

| Option | Default | Purpose |
|---|---|---|
| `build` | `false` | `tsc -b` mode, follow project references |
| `incremental` | tsconfig `incremental`/`tsBuildInfoFile` | Persist `.tsbuildinfo` |
| `vue` | `false` | Vue SFC declarations via `vue-tsc` |
| `parallel` | `false` | Run tsc in a child process |
| `eager` | `false` | Load every file in tsconfig into the program |
| `newContext` | `false` | Isolated TS cache |
| `emitJs` | on when `allowJs`/`checkJs` | Declarations for JS + JSDoc |

## Output naming and dual format

| Format(s) | JS | Declarations |
|---|---|---|
| `esm`, platform node (fixedExtension) | `index.mjs` | `index.d.mts` |
| `cjs`, platform node | `index.cjs` | `index.d.cts` |
| `esm`, `fixedExtension: false`, `type: "module"` | `index.js` | `index.d.ts` |

- ESM declarations are produced in the ESM build. When `cjs` is in `format`, a separate declaration-only pass emits `.d.cts` (since 0.23.0; `dts.cjsReexport` was removed).
- Custom names: `outExtensions: () => ({ js: '.js', dts: '.d.ts' })`.
- Shared declaration chunks are hashed when `hash: true`.

## Declaration maps

`declarationMap: true` in tsconfig (or `dts.sourcemap: true`) emits `.d.*.map` and also forces JS `sourcemap` on. Ship `src/` in `files` if maps should resolve for consumers.

## Dependencies in declarations

Same rules as JS: types from `dependencies`/`peerDependencies` are imported, not inlined. Override only for declarations with `deps.dts: { alwaysBundle: [...], neverBundle: [...] }`. A type imported from a devDependency gets inlined into the `.d.ts` — move it to `dependencies` or `peerDependencies` if it must stay an import.

## Recipes

```ts
dts: true                                             // default generator choice
dts: { generator: 'oxc' }                             // force oxc (needs isolatedDeclarations-clean code)
dts: { sourcemap: true, compilerOptions: { stripInternal: true } }
dts: { resolver: 'tsc' }                              // fix unresolvable third-party types
dts: { build: true }                                  // project references (tsc)
dts: { vue: true }                                    // Vue library (tsc + vue-tsc)
```

## Sources
- https://tsdown.dev/options/dts
- https://github.com/sxzz/rolldown-plugin-dts
- https://github.com/rolldown/tsdown/releases/tag/v0.23.0
- https://www.typescriptlang.org/tsconfig/#isolatedDeclarations

Verified against tsdown 0.23.4 on 2026-12-02.
