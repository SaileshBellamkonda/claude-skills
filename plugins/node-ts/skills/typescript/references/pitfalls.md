# Pitfalls and confusing errors

Scope: frequent TypeScript 7.0 mistakes and error messages, with cause and fix. Grouped: config, modules, types, upgrade from 5.x/6.x, tooling.

Applies to: TypeScript 7.0 (native `tsc`), with `since` versions back to 4.4

## Contents

- [Config](#config)
- [Modules](#modules)
- [Types](#types)
- [Upgrading to 7.0](#upgrading-to-70)
- [Tooling](#tooling)
- [Sources](#sources)

## Config

| Symptom | Cause | Fix |
|---|---|---|
| TS2591 `Cannot find name 'process'` / `Cannot find name 'node:fs'` | `types` defaults to `[]` since 6.0 | `"types": ["node"]` and install `@types/node` for the runtime major |
| `describe`/`it` unknown in tests | same | `"types": ["vitest/globals"]` (or import from `vitest`) in the test config |
| TS5011 `The common source directory ... is './src'. The 'rootDir' setting must be explicitly set` | `rootDir` now defaults to tsconfig dir | `"rootDir": "./src"` |
| Output appears in `dist/src/...` | same, or `include` pulls in files outside `src` | set `rootDir`; move configs/scripts out of `include` |
| TS6059 `File ... is not under 'rootDir'` | a source imports outside `rootDir` (e.g. `../package.json`) | move the file, or read it at runtime with `fs`, or widen `rootDir` |
| TS5102 / TS5108 `Option '...' has been removed` | 5.x-era config | see deprecations.md |
| TS5023 `Unknown compiler option` | option removed in 5.5 or a typo | see deprecations.md |
| TS5112 `tsconfig.json is present but will not be loaded if files are specified on commandline` | `tsc file.ts` in a project | `tsc -p .` or `tsc --ignoreConfig file.ts` |
| Child config "loses" files | `include`/`files` are replaced, not merged, by `extends` | repeat `include` in each leaf |
| Paths in shared base resolve to the base's folder | relative paths resolve from the declaring file | use `${configDir}/...` |
| Settings seem ignored | wrong config picked by editor or script | `tsc -p <file> --showConfig`; check editor's project |
| `lib: ["es2025"]` but `Symbol.dispose` missing | `using` types are in `esnext.disposable` | add `"esnext.disposable"` (or `"esnext"`) |
| DOM types leak into Node code (`fetch` returns DOM `Response` mix-ups, `setTimeout` returns `number`) | `lib` includes `dom` | drop `dom` from Node projects |

## Modules

| Symptom | Cause | Fix |
|---|---|---|
| TS2835 `Relative import paths need explicit file extensions ... Did you mean './m.js'?` | nodenext ESM file, extensionless import | write `./m.js` (or `./m.ts` + `rewriteRelativeImportExtensions`) |
| TS5097 `An import path can only end with a '.ts' extension when 'allowImportingTsExtensions' is enabled` | `.ts` specifier while emitting | `rewriteRelativeImportExtensions: true`, or `allowImportingTsExtensions` with `noEmit` |
| TS1287 `A top-level 'export' modifier cannot be used on value declarations in a CommonJS module when 'verbatimModuleSyntax' is enabled` | file is CJS (no `"type": "module"`, or `.cts`, or `module: commonjs`) | add `"type": "module"` to package.json or rename to `.mts` |
| TS2856 `Import attributes are not allowed on statements that compile to CommonJS 'require' calls` | same: file treated as CJS | same |
| TS1543 `Importing a JSON file into an ECMAScript module requires a 'type: "json"' import attribute` | nodenext ESM JSON import | `import d from "./d.json" with { type: "json" }` (default import only) |
| TS1479 `The current file is a CommonJS module ... cannot be imported with 'require'` | CJS importing ESM under `node16`/`node18` | use `module: nodenext`/`node20` (supports `require(esm)`) or `await import()` |
| Type-checks but crashes at runtime `ERR_MODULE_NOT_FOUND` | `moduleResolution: bundler` for code run by Node, or `paths` aliases not mapped at runtime | use `nodenext`; replace `paths` with package.json `imports` |
| `ERR_UNSUPPORTED_DIR_IMPORT` | `import "./dir"` in ESM | import `./dir/index.js` |
| `x is not a function` on `import * as x from "cjs"` then `x()` | namespace import of a callable CJS export | `import x from "cjs"` |
| Named import from CJS package undefined at runtime | Node can't statically detect the export | default import + destructure |
| Consumers get `any` / "Could not find a declaration file" for your package | `exports` lacks `types`, or `types` not first in a condition block | put `"types"` first; validate with `@arethetypeswrong/cli` |
| Side-effect import errors `Cannot find module './styles.css'` | `noUncheckedSideEffectImports` default `true` | add `declare module "*.css";` (in a `.d.ts` that is included) |
| TS18060 `Deferred imports are only supported when the '--module' flag is set to 'esnext' or 'preserve'` | `import defer` under nodenext | use `esnext`/`preserve`, or a plain dynamic `import()` |

## Types

| Symptom | Cause | Fix |
|---|---|---|
| `as` silences a real mismatch | assertion, not check | use `satisfies` or an annotation |
| `obj[key]` is `T` but is undefined at runtime | no `noUncheckedIndexedAccess` | enable it; handle `undefined` |
| `{ a?: string }` accepts `{ a: undefined }` | no `exactOptionalPropertyTypes` | enable it; type as `a?: string \| undefined` where intended |
| `catch (e)` then `e.message` errors | `useUnknownInCatchVariables` (strict) | narrow: `e instanceof Error ? e.message : String(e)` (or `Error.isError(e)` with `esnext.error`) |
| `JSON.parse` result trusted | returns `any` | parse to `unknown`, validate (see boundary-validation.md) |
| `Object.keys(o)` is `string[]` | by design (objects may have extra keys) | iterate a known key tuple or use `Object.entries` with a validated type |
| `.filter(Boolean)` doesn't narrow | `Boolean` is not a predicate | `.filter((x) => x !== undefined)` (inferred predicate since 5.5) or `.filter((x): x is T => !!x)` |
| Inferred predicate not inferred | function also excludes truthy values (e.g. `x => !!x` over numbers excludes `0`) | write an explicit predicate |
| TS2345 `Argument of type 'Buffer' / 'Uint8Array<ArrayBufferLike>' is not assignable to 'ArrayBuffer' / 'BufferSource'` | TypedArrays generic over buffer (5.7, stricter in 5.9) | update `@types/node`; use `Uint8Array<ArrayBuffer>`; pass `.buffer` where an `ArrayBuffer` is needed |
| Generic call now needs explicit type args after upgrade | 5.9/6.0 inference fixes | add `<T>` explicitly |
| Union order in errors / `.d.ts` changed after upgrade | 7.0 stable type ordering | expected; update snapshots once |
| Template-literal type splitting emoji differently | 7.0 code-point-aware inference | update UTF-16 based type utilities |
| `enum` / `namespace` / parameter property rejected (TS1294) | `erasableSyntaxOnly` | `as const` object + union type; ES module; explicit field + assignment |
| Decorators: `Unable to resolve signature of method decorator` | legacy decorator signature used with standard decorators | use `(value, context)` signature, or set `experimentalDecorators` only if the framework demands it |
| TS9007/TS9008/TS9010 `... must have an explicit ... annotation with --isolatedDeclarations` | exported API lacks types | annotate return types and exported variables |
| `this` implicitly any in callbacks | `noImplicitThis` | arrow functions or `this:` parameter |
| `Type instantiation is excessively deep and possibly infinite` (TS2589) | recursive conditional/mapped types | add a depth counter, use tail-recursive conditional types, simplify |

## Upgrading to 7.0

1. Upgrade to 6.0, fix all deprecation errors with `ignoreDeprecations` removed.
2. Set `"stableTypeOrdering": true` on 6.0 and fix the differences.
3. Add explicit `types`, `rootDir`, `target`, `module`.
4. Swap to 7.0; replace `tsgo` with `tsc` in scripts.
5. Keep `@typescript/typescript6` for tools that need the JS API (typed linting, ts-morph, ts-jest, framework editor tooling).
6. Pin `--checkers` across dev and CI.

## Tooling

| Symptom | Cause | Fix |
|---|---|---|
| `typescript-eslint` / `ts-morph` / `ts-jest` crash: `ts.createProgram is not a function` | 7.0 has no JS API | alias `typescript` to `@typescript/typescript6`; run 7.0 via a second alias |
| `tsc: cannot find platform binary` | optional dependency not installed | reinstall without `--no-optional`; check `os`/`cpu` filters in the package manager |
| CI OOM / slow on small runners | default 4 checkers (x builders) | `--checkers 2 --builders 1` or `--singleThreaded` |
| Editor shows different errors than CLI | editor using a different TS (6.x built-in vs 7.0) or another tsconfig | select workspace version / enable the TypeScript 7 extension; open the file that belongs to the right project |
| Stale `tsc -b` output | buildinfo says up to date after manual `dist` deletion | `tsc -b --clean` or delete `*.tsbuildinfo` |
| Vitest/bundler passes but `tsc` fails (or vice versa) | transpilers strip types without checking | run `tsc --noEmit` in CI separately |

## Sources
- https://www.typescriptlang.org/docs/handbook/modules/reference.html
- https://www.typescriptlang.org/tsconfig
- https://devblogs.microsoft.com/typescript/announcing-typescript-6-0/
- https://devblogs.microsoft.com/typescript/announcing-typescript-7-0/
- https://arethetypeswrong.github.io/

Verified against TypeScript 7.0.2 on 2026-12-02.
