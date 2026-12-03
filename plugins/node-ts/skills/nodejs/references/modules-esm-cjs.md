# Modules: ESM, CJS and interop

Scope: how Node 24 decides a module's format, `require(esm)`, import attributes, `import.meta`, resolution conditions, and loader hooks.

Applies to: Node.js 24 LTS (>= 24.11.0; coverage ends at 24.23.0)

## Contents

- [Format detection](#format-detection)
- [ESM essentials](#esm-essentials)
- [require(esm)](#requireesm)
- [Import attributes](#import-attributes)
- [import.meta](#importmeta)
- [Conditions](#conditions)
- [Loader hooks](#loader-hooks)
- [Compile cache](#compile-cache)
- [Interop table](#interop-table)
- [Sources](#sources)

## Format detection

| File | Format |
|---|---|
| `.mjs` / `.mts` | always ESM |
| `.cjs` / `.cts` | always CommonJS |
| `.js` / `.ts` | nearest `package.json` `"type"`: `"module"` -> ESM, `"commonjs"` -> CJS |
| `.js` with no `"type"` | syntax detection (since 22.7, unflagged): parsed as CJS; if it fails on ESM syntax (`import`/`export`/top-level `await`), re-run as ESM |

- Always set `"type"` explicitly. Detection costs a double parse and silently changes semantics.
- `--input-type=module|commonjs|module-typescript|commonjs-typescript` applies only to `--eval`/`--print`/stdin.
- `--no-experimental-detect-module` turns detection off.

## ESM essentials

- Relative specifiers need the full extension: `import './util.js'` (or `./util.ts` when running TS directly). No directory index lookup (DEP0151).
- No `require`, `module`, `exports`, `__filename`, `__dirname`. Use `import.meta.filename` / `import.meta.dirname`, or `createRequire(import.meta.url)`.
- Top-level `await` is allowed. An unsettled TLA exits with code 13.
- Builtins: always write `node:fs`, `node:path`, etc. Some (`node:test`, `node:sqlite`, `node:sea`) exist only with the prefix.
- `process.getBuiltinModule('node:fs')` (since 22.3) loads a builtin synchronously from any context, without import.

## require(esm)

`require()` can load an ES module graph that has no top-level `await`.

| Version | Status |
|---|---|
| 22.12 / 20.19 | unflagged (was `--experimental-require-module`) |
| 22.13 | no experimental warning by default |
| 24.15 | no longer experimental; opt-out flag renamed `--no-require-module` |

```js
// point.mjs
export default class Point {}
export function distance(a, b) {}
// consumer.cjs
const ns = require('./point.mjs');  // namespace: { default: [class Point], distance, __esModule: true }
```

- Returns the namespace object; the default export is at `.default`.
- To make `require()` return a value directly: `export { Point as 'module.exports' }` (named exports are then not visible to CJS; attach them as static properties).
- TLA anywhere in the graph -> `ERR_REQUIRE_ASYNC_MODULE`. Use `import()` instead. `--experimental-print-required-tla` prints where the TLA is.
- Feature check: `process.features.require_module === true`.
- `--trace-require-module=all|no-node-modules` logs where it is used.
- Consequence for libraries: an ESM-only package no longer blocks CJS consumers on Node >= 20.19 / 22.12. Ship ESM-only unless you must support older Node.

## Import attributes

```js
import config from './config.json' with { type: 'json' };      // required for JSON
const mod = await import('./data.json', { with: { type: 'json' } });
```

- `with { type: 'json' }` is mandatory for JSON in ESM. The old `assert { }` syntax is removed; do not generate it.
- `with { type: 'text' }` needs `--experimental-import-text` (since 24.19, experimental).
- Importing `.node` addons via `import` (`--experimental-addon-modules`, since 23.6) is enabled by default since 24.19; still release candidate.
- `import.meta.resolve(specifier)` is synchronous and returns a URL string.

## import.meta

| Property | Since | Notes |
|---|---|---|
| `import.meta.url` | — | `file://` URL of the module |
| `import.meta.filename` | 20.11 / 21.2 | absolute path, file: modules only |
| `import.meta.dirname` | 20.11 / 21.2 | directory of the module |
| `import.meta.resolve()` | 20.6 (sync) | returns URL string |
| `import.meta.main` | 24.2 | experimental; `true` when the module is the entry point |

```js
const isMain = import.meta.main;                 // 24.2+, experimental
// portable alternative:
import { fileURLToPath } from 'node:url';
const isMain2 = process.argv[1] === fileURLToPath(import.meta.url);
```

## Conditions

Resolution of `exports`/`imports` picks the first matching key in object order.

- Built-in conditions: `"node"`, `"import"`, `"require"`, `"module-sync"` (matches both `import` and `require(esm)`, since 22.10), `"default"`.
- Custom: `node -C development app.js` or `--conditions=development` (stable since 22.9). Also accepted in `NODE_OPTIONS`.
- `"types"` is ignored by Node; TypeScript reads it. Put it first.
- Package layout details: see `package-json.md`.

## Loader hooks

| API | Since | Status (24.23) | Use |
|---|---|---|---|
| `module.registerHooks({ resolve, load })` | 23.5 / 22.15 | release candidate (since 24.13.1) | synchronous, in-thread; works for `require` and `import` |
| `module.register(url, parentURL, opts)` | 20.6 | **deprecated** (DEP0205, doc-only, 24.15) | async hooks on a separate thread |

```js
// hooks.mjs — preload with: node --import ./hooks.mjs app.js
import { registerHooks } from 'node:module';
const h = registerHooks({
  resolve(specifier, context, nextResolve) {
    if (specifier === 'virtual:cfg') return { url: 'virtual:cfg', shortCircuit: true };
    return nextResolve(specifier, context);
  },
  load(url, context, nextLoad) {
    if (url === 'virtual:cfg') return { format: 'module', source: 'export default 42;', shortCircuit: true };
    return nextLoad(url, context);
  },
});
// h.deregister();
```

- A hook that neither calls `next*()` nor returns `shortCircuit: true` throws.
- Preload with `--import` (ESM, runs before entry) or `--require` (CJS, runs before `--import` modules).
- Prefer `registerHooks` for new code. `initialize` hooks exist only for `register`.

## Compile cache

```js
import module from 'node:module';
module.enableCompileCache();          // or env NODE_COMPILE_CACHE=dir
```

- Added 22.8; stable (no longer experimental) since 24.15. `portable` option since 24.12 (`NODE_COMPILE_CACHE_PORTABLE=1`).
- Speeds up CLI startup. Call `module.flushCompileCache()` before an early `process.exit()`.

## Interop table

| From \ To | ESM | CJS |
|---|---|---|
| ESM | `import` | `import pkg from 'cjs'` (default = `module.exports`; named exports when statically detectable by the merve lexer, which replaced cjs-module-lexer in 24.14) |
| CJS | `require()` (sync graph only) or `await import()` | `require()` |

- `module.createRequire(import.meta.url)` gives ESM code a `require` (for JSON without attributes, `require.resolve`, optional deps).
- `module.isBuiltin('fs')`, `module.builtinModules`, `module.findPackageJSON(spec, base)` (since 22.14, active development).

## Sources
- https://nodejs.org/docs/latest-v24.x/api/esm.html
- https://nodejs.org/docs/latest-v24.x/api/modules.html
- https://nodejs.org/docs/latest-v24.x/api/module.html
- https://nodejs.org/docs/latest-v24.x/api/packages.html
- https://github.com/nodejs/node/blob/main/doc/changelogs/CHANGELOG_V24.md

Verified against Node.js 24.23.0 on 2026-12-02.
