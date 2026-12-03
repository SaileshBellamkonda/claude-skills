# tsdown config options

Every `UserConfig` option at tsdown 0.23.4, with types and defaults, plus config-file loading rules.

Applies to: tsdown 0.23.4 (baseline 0.23.0)

## Contents
- Config files and loading
- defineConfig forms, arrays, mergeConfig
- Input and output
- Formats, platform, target
- Dependencies (`deps`)
- Code transforms
- Addons, copy, assets
- Post-build features
- Watch, hooks, logging
- Rolldown passthrough
- Plugins
- Workspace mode
- Experimental options

## Config files and loading

Searched in cwd then parent directories, first match wins:
`tsdown.config.ts`, `.mts`, `.cts`, `.js`, `.mjs`, `.cjs`, `.json`, then the `tsdown` field of `package.json`.

| Item | Rule |
|---|---|
| `tsdown.config.json` / `package.json#tsdown` | Parsed with `JSON.parse`: no comments, no functions, no RegExp |
| `$schema` in JSON | `"https://raw.githubusercontent.com/rolldown/tsdown/main/schema.json"` (schema since 0.23.2; tracks `main`, may list newer options) |
| `-c, --config <file>` | Explicit file; its directory becomes cwd. A directory path sets cwd only |
| `--no-config` | Skip config files; CLI flags + defaults only |
| `--config-loader` | `auto` (default: `native` when the runtime can strip TS — Node >= 22.18, Deno, Bun — else `unrun`), `native`, `tsx`, `unrun`. `tsx`/`unrun` are optional peers you install |

## defineConfig forms

```ts
import { defineConfig } from 'tsdown'

export default defineConfig({ entry: 'src/index.ts' })                 // object
export default defineConfig([{ entry: 'src/a.ts' }, { entry: 'src/b.ts', platform: 'browser' }]) // array = several builds
export default defineConfig((inlineConfig, { ci, watch, rootConfig }) => ({ minify: ci })) // function (top level only)
```

- A function may return an object or array; a function nested inside an array throws.
- `inlineConfig` = CLI flags / `build()` argument. CLI flags override config-file values.
- `mergeConfig(defaults, ...overrides)` (from `tsdown` or `tsdown/config`): deep merge; arrays are replaced, except `plugins` (top-level, `inputOptions.plugins`, `outputOptions.plugins`) which concatenate.

## Input and output

| Option | Type | Default | Notes |
|---|---|---|---|
| `entry` | `string \| string[] \| Record<string, string \| string[]>` | `{ index: 'src/index.ts' }` if it exists | Globs allowed; `!` negation in arrays; object keys may contain `*`: `{ 'hooks/*': ['./src/hooks/*.ts', '!./src/hooks/index.ts'] }` |
| `root` | `string` | common ancestor of entries | Like tsc `rootDir`; controls output layout |
| `outDir` | `string` | `'dist'` | |
| `clean` | `boolean \| string[]` | `true` | `true` = empty `outDir` before build; array = globs to remove (relative to cwd). Cleaning cwd throws |
| `write` | `boolean` | `true` | `false` keeps output in memory; incompatible with watch |
| `unbundle` | `boolean` | `false` | Mirror source tree (Rolldown `preserveModules` rooted at `root`) |
| `hash` | `boolean` | `true` | Hash in shared/non-entry chunk names only (`[name]-[hash]`); entry names never hashed |
| `fixedExtension` | `boolean` | `platform === 'node'` | `true`: always `.mjs`/`.cjs` (+ `.d.mts`/`.d.cts`). `false`: `.js` for the format matching `package.json#type` |
| `outExtensions` | `({ options, format, pkgType }) => { js?: string; dts?: string } \| undefined` | — | Overrides `fixedExtension`. Values include the dot: `{ js: '.js', dts: '.d.ts' }` |
| `sourcemap` | `boolean \| 'inline' \| 'hidden'` | `false` | Forced on if tsconfig `declarationMap: true` |
| `minify` | `boolean \| 'dce-only' \| MinifyOptions` | `'dce-only'` | Oxc minifier |
| `treeshake` | `boolean \| TreeshakingOptions` | `true` | Rolldown treeshake options |
| `tsconfig` | `string \| boolean` | `true` (auto-find `tsconfig.json`) | Path or `false` |
| `cwd` | `string` | `process.cwd()` (package dir in workspace) | |
| `name` | `string` | package name in workspace mode | Label in logs; used by `--filter` |
| `globalName` | `string` | — | IIFE/UMD global |

Output file naming (no `outExtensions`): ESM `.mjs` unless `fixedExtension: false` and `type: "module"` (then `.js`); CJS `.cjs` unless `fixedExtension: false` and type is commonjs (then `.js`); IIFE/UMD `[name].iife.js` / `[name].umd.js`.

## Formats, platform, target

| Option | Type | Default | Notes |
|---|---|---|---|
| `format` | `'esm' \| 'cjs' \| 'iife' \| 'umd'` (aliases `'es'`, `'module'`, `'commonjs'`), array, or per-format object | `'esm'` | Object form overrides options per format: `format: { esm: { target: 'node20' }, cjs: { target: 'node18' } }` |
| `platform` | `'node' \| 'neutral' \| 'browser'` | `'node'` | CJS output is always built for `node`; `platform: 'browser'` + cjs warns (since 0.23.4). Use `inputOptions: { platform: 'browser' }` to force |
| `target` | `string \| string[] \| false` | from `engines.node` minimum (e.g. `node20.19.0`), else no lowering | `'es2022'`, `'node20'`, `'chrome120'`, `'baseline-widely-available'`, comma lists; `false` disables syntax lowering |
| `cjsDefault` | `boolean` | `true` | Single default export of a CJS entry becomes `module.exports` (and `export =` in `.d.cts`) |
| `checks` | Rolldown `ChecksOptions` + `legacyCjs?: boolean` | — | `legacyCjs` (default true) warns when emitting CJS for a Node target that supports `require(esm)` (`^20.19.0 \|\| >=22.12.0`) |

## Dependencies (`deps`)

Default: `dependencies`, `peerDependencies`, `optionalDependencies` stay external (imports kept). Anything else resolved from `node_modules` (devDependencies, phantom deps) is bundled if imported, with an info hint.

| Option | Type | Notes |
|---|---|---|
| `deps.neverBundle` | `true \| string \| RegExp \| (string\|RegExp)[] \| fn` (Rolldown `ExternalOption`) | `true`: every bare npm specifier external without resolving; `#imports`/aliases still resolved and bundled if local |
| `deps.alwaysBundle` | `string \| RegExp \| array \| (id, importer) => boolean \| null \| void` | Force-inline even listed deps; combine with `neverBundle: true` |
| `deps.onlyBundle` | `string \| RegExp \| array \| false` | Allow-list of bundled `node_modules` packages; others throw. `false` silences hint and checks. Include transitive deps |
| `deps.onlyImport` | `string \| RegExp \| array` | Allow-list of packages the output may import (ESM/dynamic import only; node built-ins allowed on node) |
| `deps.resolveDepSubpath` | `boolean` (default `false`) | Rewrite `pkg/sub` to real file for packages without `exports` |
| `deps.dts` | `{ alwaysBundle?, neverBundle? }` | Overrides for declaration bundling only |

`external` / `noExternal` still work but warn; combining with `deps.*` throws.

## Code transforms

| Option | Type | Default | Notes |
|---|---|---|---|
| `alias` | `Record<string, string>` | — | Rolldown `resolve.alias` |
| `define` | `Record<string, string>` | — | Raw expression strings: `{ __DEV__: 'false' }` |
| `env` | `Record<string, any>` | `{}` | Replaces `process.env.X` and `import.meta.env.X` (JSON-stringified) |
| `envFile` | `string \| string[]` | — | Array since 0.23.4; later files win; missing files skipped |
| `envPrefix` | `string \| string[]` | `'TSDOWN_'` | Filters vars from env files and `process.env`. `''` injects everything — leak risk |
| `shims` | `boolean` | `false` | Adds `__dirname`/`__filename` to ESM output (node platform only). `import.meta.url/dirname/filename` are always shimmed in CJS |
| `nodeProtocol` | `boolean \| 'strip'` | `false` | `true` adds `node:`; `'strip'` removes it |
| `loader` | Rolldown `ModuleTypes` | `.node` -> `copy` | `{ '.png': 'base64', '.txt': 'text' }` |
| `globImport` | `boolean` | `true` | `import.meta.glob` (add `/// <reference types="tsdown/client" />` for types) |

## Addons, copy, assets

| Option | Type | Notes |
|---|---|---|
| `banner` / `footer` | `string \| { js?, css?, dts? } \| ({ format, fileName }) => string \| object \| undefined` | Applied as Rolldown `postBanner`/`postFooter` (after minification, so not stripped) |
| `copy` | `string \| CopyEntry \| array \| (resolvedConfig) => ...` | `CopyEntry = { from: string \| string[], to?: string (default outDir), flatten?: boolean (default true), verbose?: boolean, rename?: string \| (name, ext, fullPath) => string }`. Globs allowed. Runs once per config (first format) |
| `css` | `@tsdown/css` options (experimental) | Requires `@tsdown/css`; importing CSS without it throws |

## Post-build features

All accept `boolean`, `'ci-only'`, `'local-only'`, or an options object with `enabled?: boolean \| 'ci-only' \| 'local-only'`.

| Option | Default | Requires | Notes |
|---|---|---|---|
| `dts` | auto (see dts.md) | `typescript` for tsc/tsgo | rolldown-plugin-dts options |
| `exports` | `false` | `package.json` | Rewrites `package.json` (see package-exports.md) |
| `publint` | `false` | `publint` | Runs on a packed tarball |
| `attw` | `false` | `@arethetypeswrong/core` | `profile` default `'esm-only'` |
| `unused` | `false` | `unplugin-unused` | Flags unused `dependencies` |
| `report` | `true` | — | `{ gzip: true, brotli: false, maxCompressSize: 1_000_000, summary: false }` (`summary` since 0.23.0) |
| `exe` | `false` | Node >= 25.7 runtime; `@tsdown/exe` for cross targets | Experimental Node SEA; single entry; output dir `build` |
| `devtools` | `false` | `@vitejs/devtools` | Experimental |

## Watch, hooks, logging

| Option | Type | Notes |
|---|---|---|
| `watch` | `boolean \| string \| string[]` | Paths to watch; default watches the module graph + config deps |
| `ignoreWatch` | `string \| RegExp \| array` | |
| `onSuccess` | `string \| (config, signal: AbortSignal) => void \| Promise<void>` | Shell command or fn after each successful build; previous run aborted/killed on rebuild; first format only |
| `hooks` | `{ 'build:prepare'?, 'build:before'?, 'build:done'? }` or `(hooks: Hookable) => void` | `build:before` gets `buildOptions` (per format); `build:done` gets `chunks` |
| `logLevel` | `'info' \| 'warn' \| 'error' \| 'silent'` | default `'info'` |
| `failOnWarn` | `boolean \| 'ci-only' \| 'local-only'` | default `false` |
| `suppressWarnings` | `string \| RegExp \| array \| (msg) => boolean` | Applied before `failOnWarn` |
| `customLogger` | `Logger` | |
| `fromVite` | `boolean \| 'vitest'` | Experimental: reuse `resolve.alias` (object form) and `plugins` from `vite.config.*` / `vitest.config.*` |

```ts
hooks: {
  'build:done': async ({ chunks, options }) => { /* post-process */ },
},
```

## Rolldown passthrough

```ts
inputOptions: { /* any Rolldown InputOptions */ },
outputOptions(options, format, { cjsDts }) {
  if (format === 'cjs' && !cjsDts) options.comments = false // Rolldown OutputOptions.comments
  return options
},
```

- Object form is deep-merged over tsdown's computed options; function form receives them and may mutate/return. Called for the extra CJS-declaration pass too (`cjsDts: true`).
- Overriding `input`, `dir`, `format`, `entryFileNames`, `preserveModules` breaks tsdown features (exports, dts, report). Prefer first-class options.

## Plugins

`plugins` accepts Rolldown plugins, most Rollup plugins, unplugin `.rolldown()` variants, nested arrays, promises and falsy values.

```ts
import Raw from 'unplugin-raw/rolldown'
plugins: [Raw(), process.env.X && somePlugin()],
```

tsdown-only plugin hooks: `tsdownConfig(config, inlineConfig)` (mutate or return a partial config before resolution) and `tsdownConfigResolved(resolvedConfig)` (once per format, read-only).

## Workspace mode (experimental)

Root config:

```ts
export default defineConfig({
  workspace: { include: ['packages/*'], exclude: ['**/fixtures/**'], config: true },
  // shared options here are merged into every package config
  dts: true,
})
```

- `workspace: true` = `{ include: 'auto' }` (every `package.json` below cwd, excluding `node_modules`, `dist`, `test(s)`, `t(e)mp`). String/array = `include`.
- Each package's own `tsdown.config.*` (or `config: 'path'`) is loaded with cwd = package dir and merged over root options; `name` defaults to the package name.
- Build a subset with `--filter` / `-F` (name or relative cwd; `/regex/`).

## Experimental options

`workspace`, `exe`, `css`, `devtools`, `fromVite` are marked experimental at 0.23.4.

## Sources
- https://tsdown.dev/options/config-file
- https://tsdown.dev/options/dependencies
- https://tsdown.dev/options/platform
- https://tsdown.dev/options/shims
- https://tsdown.dev/options/target
- https://github.com/rolldown/tsdown/releases

Verified against tsdown 0.23.4 on 2026-12-02.
