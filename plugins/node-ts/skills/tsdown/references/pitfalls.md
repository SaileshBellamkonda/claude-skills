# tsdown pitfalls

Common mistakes and confusing errors with tsdown 0.23.4: symptom -> cause -> fix.

Applies to: tsdown 0.23.4 (baseline 0.23.0)

## Contents
- Output shape
- Declarations
- Dependencies
- Config loading
- package.json / exports
- Runtime behaviour
- Watch, hooks, workspace

## Output shape

| Symptom | Cause | Fix |
|---|---|---|
| Output is `index.mjs` although `"type": "module"` | `fixedExtension` defaults to `true` on `platform: 'node'` | Accept it (exports point to `.mjs`), or `fixedExtension: false` for `.js`/`.d.ts` |
| Output is `index.js` on browser/neutral | `fixedExtension` is `false` off node | Set `fixedExtension: true` or `outExtensions` |
| `outExtensions` returns `{ js: 'js' }` -> `indexjs` | Values must include the dot | `{ js: '.js', dts: '.d.ts' }` |
| Entry file got a hash | It did not; shared chunks did (`index-AbC123.mjs` is a shared chunk) | `hash: false` for stable chunk names |
| Output nested as `dist/src/...` or `dist/a/b/...` | Entries in several dirs; `root` = common ancestor | Set `root: 'src'` or use object `entry` |
| `platform: 'browser'` ignored for CJS | CJS is always built for node (warns since 0.23.4) | `platform: 'neutral'`, or `inputOptions: { platform: 'browser' }` |
| Syntax not lowered | No `target` and no `engines.node` | Set `target` or `engines.node` |
| Unexpected syntax lowering | `target` derived from `engines.node` minimum | Set `target` explicitly or `false` |
| "We recommend using the ESM format instead of CommonJS" | `checks.legacyCjs`: CJS + target supporting `require(esm)` | Drop CJS, or `checks: { legacyCjs: false }` |
| dist has stale files from other tools | — | `clean: true` (default) empties `outDir`; extra paths via `clean: ['types/**']` |
| "Cannot clean the current working directory" | `outDir: '.'` with clean | Use a sub-directory |

## Declarations

| Symptom | Cause | Fix |
|---|---|---|
| No `.d.*` files | dts auto-detection off (no `types` field, no `declaration: true`) | `dts: true` |
| "TypeScript 7.0 does not yet have a stable API and is experimental" / tsgo errors | TS 7 installed -> generator `tsgo` | `isolatedDeclarations: true` (-> oxc), `dts: { generator: 'oxc' }`, or TypeScript 6 + `tsc` |
| "The `tsgo` generator requires a tsconfig file" | No tsconfig found | Add `tsconfig.json` or `tsconfig: 'path'` |
| oxc errors about missing type annotations | `isolatedDeclarations` rules | Add explicit return/export types, or `generator: 'tsc'` |
| attw "Masquerading as ESM/CJS" | One `.d.ts` shared by `.mjs` and `.cjs`, or custom `outExtensions.dts` | Let tsdown emit `.d.mts` + `.d.cts` |
| Third-party types unresolved / `any` | Oxc resolver edge case | `dts: { resolver: 'tsc' }` |
| Types of a devDependency inlined into `.d.ts` | Same bundling rules as JS | Move it to `dependencies`/`peerDependencies` or `deps.dts.neverBundle` |
| Volar/Vue dts errors with oxc/tsgo | Custom languages need `tsc` | `dts: { vue: true }` without forcing a generator |
| `dts.oxc: true` / `dts.tsgo: true` / `dts.cjsReexport` rejected | Removed in 0.23.0 | `dts.generator: 'oxc' \| 'tsgo'` |

## Dependencies

| Symptom | Cause | Fix |
|---|---|---|
| Info hint "bundled dependencies from node_modules" | A devDependency/phantom dep is imported | Move to `dependencies`, or whitelist with `deps.onlyBundle: [...]`, or silence with `onlyBundle: false` |
| `onlyBundle` throws for a package you did not import | Transitive dependency also bundled | Add it to `onlyBundle` |
| Runtime "Cannot find package" for consumers | Import of a package not in `dependencies` that was left external (`neverBundle`) | Add to `dependencies` or bundle it; enforce with `deps.onlyImport` |
| "`external` is deprecated" warning | Old option | `deps.neverBundle` |
| "Cannot be used with `deps.neverBundle`" TypeError | `external` + `deps.neverBundle` both set | Keep only `deps.neverBundle` (same for `noExternal` / `deps.alwaysBundle`) |
| `pkg/sub` import broken in output | Package has no `exports`; subpath kept as written (default since 0.23.0) | `deps.resolveDepSubpath: true` |
| `#internal` or `~/` alias externalized | They resolve into `node_modules` | Expected; local targets are bundled |

## Config loading

| Symptom | Cause | Fix |
|---|---|---|
| "Failed to load the config file ... not supported in strip-only mode" | `enum`, `namespace`, parameter properties in config under native TS stripping | Remove TS-only syntax or `--config-loader unrun` / `tsx` (install it) |
| "Cannot find module" when loading config | Native loader + extensionless/odd imports | `--config-loader tsx` or `unrun` |
| JSON config error | Comments or trailing commas in `tsdown.config.json` (`JSON.parse`) | Remove them; use `.ts` for comments |
| "Function should not be nested within multiple tsdown configurations" | `[() => ({...})]` | `defineConfig(() => [...])` |
| "No input files, try \"tsdown <your-file>\"" | No `entry` and no `src/index.ts` | Set `entry` |
| Wrong config picked | Search walks up to parent dirs | Pass `-c` or add a local config |
| Option silently ignored | Misspelled / removed name (e.g. `bundle`, `publicDir`) | Check `config-options.md`; use `defineConfig` for type errors |

## package.json / exports

| Symptom | Cause | Fix |
|---|---|---|
| `package.json` changes on every build | `exports: true` writes it | Intended; commit it. Disable to hand-manage |
| "`package.json` not found, cannot write exports" | No package.json at config cwd | Add one or drop `exports` |
| "Package name is required when using string form for `bin`" even without a CLI | At 0.23.4 the bin step requires `name` whenever `exports` runs | Add `"name"` to `package.json` or `exports: { bin: false }` |
| "Multiple entry chunks with shebangs found" | Several entries start with `#!` | `exports.bin: { cmd: './src/cli.ts' }` |
| "Conflicting exports options" | Array configs with different `exports` for one package | Use identical `exports` in each, or only on one config |
| Published package points to `src/*.ts` | `devExports: true` + npm (ignores `publishConfig.exports`) | Publish with pnpm/yarn, or `devExports: '<condition>'` |
| No `main`/`module` fields | `legacy` defaults false for ESM-only | `exports: { legacy: true }` if needed |
| `exports` misses deep files in unbundle mode | Only entries exported | `exports.all: true` or glob `entry` |

## Runtime behaviour

| Symptom | Cause | Fix |
|---|---|---|
| `__dirname is not defined` in ESM output | No shims by default | `shims: true` (node platform), or use `import.meta.dirname` |
| `import.meta.url` undefined in CJS | — | Already shimmed automatically in CJS output |
| `process.env.X` not replaced | `envPrefix` filter (`TSDOWN_`) | Use `env: { X: ... }` or rename to `TSDOWN_X` / set `envPrefix` |
| Secrets in bundle | `envPrefix: ''` injects all env | Never use an empty prefix |
| CJS consumers get `{ default: fn }` | `cjsDefault: false` or mixed named+default exports | Keep `cjsDefault: true` and only a default export in the CJS entry |
| CSS import throws "`@tsdown/css` is not installed" | CSS handling needs the add-on | Install `@tsdown/css` |
| CLI not executable | Shebang missing in source entry | First line `#!/usr/bin/env node` |

## Watch, hooks, workspace

| Symptom | Cause | Fix |
|---|---|---|
| `--no-write` + watch error | Incompatible | Drop one |
| `onSuccess`/`copy` ran once with `format: ['esm','cjs']` | Run for the first format only | Expected |
| `--concurrency` ignored | Not supported in watch | — |
| "No workspace packages found" | `include` globs match nothing / excluded (`test`, `tmp`, `dist`) | Fix `workspace.include` / `exclude` |
| `exe` errors | Needs running Node >= 25.7 (not Bun/Deno), single entry, single chunk | Separate `exe` config; disable `dts` there |

## Sources
- https://tsdown.dev/options/dependencies
- https://tsdown.dev/options/config-file
- https://tsdown.dev/options/shims
- https://github.com/rolldown/tsdown/releases

Verified against tsdown 0.23.4 on 2026-12-02.
