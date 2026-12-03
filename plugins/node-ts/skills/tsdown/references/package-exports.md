# Generating package.json exports

What `exports: true` writes into `package.json` at tsdown 0.23.4, and how to shape it.

Applies to: tsdown 0.23.4 (baseline 0.23.0)

## Contents
- Enabling
- What gets generated
- ExportsOptions
- bin generation
- devExports and publishConfig
- Examples

## Enabling

```ts
exports: true                     // or { ...ExportsOptions }, 'ci-only', 'local-only'
```

- Off by default. Requires a `package.json` next to the config (else the build throws).
- tsdown rewrites `package.json` after every build, keeping indentation and EOL. Commit the result; re-run the build when entries change.
- Several configs targeting one `package.json` must share identical `exports` options, or the build throws "Conflicting exports options".

## What gets generated

Rules (from the 0.23.4 implementation):
- Only ESM and CJS entry chunks are exported (IIFE/UMD ignored). Non-entry chunks only with `all: true`.
- Export key: entry named `index`, or the only entry -> `"."`; `foo/index` -> `"./foo"`; `foo` -> `"./foo"`.
- One format: the value is a string. ESM + CJS: `{ "import": ..., "require": ... }`.
- No `types` condition is written: TypeScript finds `index.d.mts` next to `index.mjs` and `index.d.cts` next to `index.cjs`. Keep declarations beside their JS (default layout).
- `"./package.json": "./package.json"` is added (`packageJson: false` to skip; `all: true` writes `"./*": "./*"` instead).
- Legacy top-level fields: `main`, `module`, `types` are written only when `legacy` is true (default: false for ESM-only, true when CJS is built).
- `inlinedDependencies`: map of bundled `node_modules` packages to exact versions, written by default.
- CSS: the bundled stylesheet is exported when `@tsdown/css` produces one file.

ESM-only, single entry, platform node:

```json
{
  "exports": {
    ".": "./dist/index.mjs",
    "./package.json": "./package.json"
  }
}
```

Dual ESM + CJS, entries `index` and `utils`:

```json
{
  "main": "./dist/index.cjs",
  "module": "./dist/index.mjs",
  "types": "./dist/index.d.cts",
  "exports": {
    ".": { "import": "./dist/index.mjs", "require": "./dist/index.cjs" },
    "./utils": { "import": "./dist/utils.mjs", "require": "./dist/utils.cjs" },
    "./package.json": "./package.json"
  }
}
```

## ExportsOptions

| Option | Type | Default | Effect |
|---|---|---|---|
| `devExports` | `boolean \| string` | — | `true`: exports point to `src/*.ts`, built paths go to `publishConfig.exports`. String: adds that custom condition pointing at source |
| `packageJson` | `boolean` | `true` | Add `./package.json` export |
| `all` | `boolean` | `false` | Export every output chunk + `"./*": "./*"` |
| `exclude` | `(string \| RegExp)[]` | — | Globs/regex on export names relative to outDir, no extension: `['cli', '**/*.test', /internal/]` |
| `legacy` | `boolean` | `!esmOnly` | Write `main`/`module`/`types` |
| `customExports` | `object \| (exports, { pkg, chunks, isPublish }) => exports` | — | Add/modify entries (object is shallow-merged) |
| `inlinedDependencies` | `boolean` | `true` | Write `inlinedDependencies` field |
| `extensions` | `boolean` | `false` | Subpath keys get `.js`: `"./utils.js"` |
| `bin` | `boolean \| string \| Record<string, string>` | auto | See below |

```ts
exports: {
  exclude: ['cli'],
  customExports(exports) {
    exports['./worker.js'] = './dist/worker.mjs'
    return exports
  },
},
```

## bin generation

| `exports.bin` | Behaviour |
|---|---|
| unset | Scan entry chunks for a shebang. Exactly one -> `bin` = that file (command = package name without scope). Several -> warn, no `bin`. None -> nothing |
| `true` | Same, but several shebang entries throw and none warns |
| `false` | Never write `bin` |
| `'./src/cli.ts'` | That source entry; command = unscoped package name; warns if no shebang |
| `{ tool: './src/cli.ts' }` | Explicit command map (source paths relative to cwd) |

- Entries with a shebang (`#!/usr/bin/env node` as the first line) are emitted with the shebang kept and file mode 0755.
- The path must be an `entry`; otherwise "Could not find output chunk for bin entry".

## devExports and publishConfig

```ts
exports: { devExports: true }
```

writes `"exports": { ".": "./src/index.ts" }` and `"publishConfig": { "exports": { ".": "./dist/index.mjs", ... } }` (and `bin`/`publishConfig.bin` likewise).
- pnpm and yarn apply `publishConfig.exports` on pack/publish. npm does not: with npm, publishing would ship source paths. Use `devExports: 'source'` (a custom condition) instead, plus `customConditions: ["source"]` in the consumer tsconfig.

## Examples

Library + CLI with explicit bin:

```ts
export default defineConfig({
  entry: { index: 'src/index.ts', cli: 'src/cli.ts' },
  dts: true,
  exports: { bin: { mytool: './src/cli.ts' }, exclude: ['cli'] },
})
```

Monorepo source condition:

```ts
exports: { devExports: '@acme/source' }
```

## Sources
- https://tsdown.dev/options/package-exports
- https://nodejs.org/api/packages.html#conditional-exports
- https://nodejs.org/api/packages.html#extensions-in-subpaths
- https://docs.npmjs.com/cli/v11/configuring-npm/package-json#bin

Verified against tsdown 0.23.4 on 2026-12-02.
