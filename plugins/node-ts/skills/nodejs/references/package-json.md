# package.json fields Node reads (and the ones tooling reads)

Scope: `type`, `exports`, `imports`, conditions, `engines`, `devEngines`, `files`, `bin`, and related fields for Node 24 libraries, CLIs and apps. Template: `assets/package.json`.

Applies to: Node.js 24 LTS (>= 24.11.0; coverage ends at 24.23.0)

## Contents

- [Fields Node itself reads](#fields-node-itself-reads)
- [exports](#exports)
- [imports (#subpath)](#imports-subpath)
- [Conditions](#conditions)
- [engines and devEngines](#engines-and-devengines)
- [files](#files)
- [bin](#bin)
- [Library checklist](#library-checklist)
- [Dual packages](#dual-packages)
- [Sources](#sources)

## Fields Node itself reads

| Field | Effect |
|---|---|
| `type` | `"module"` -> `.js`/`.ts` are ESM; `"commonjs"` (default) -> CJS |
| `exports` | public entry points; anything not listed is unreachable (`ERR_PACKAGE_PATH_NOT_EXPORTED`) |
| `imports` | private `#` aliases, resolvable only inside the package |
| `main` | fallback entry when `exports` is absent (needs full extension for ESM) |
| `name` | enables self-reference `import 'my-pkg/sub'` from inside the package (requires `exports`) |
| `scripts` | used by `node --run` |

Everything else (`engines`, `devEngines`, `files`, `bin`, `types`, `packageManager`, `sideEffects`) is for package managers, TypeScript or bundlers.

## exports

```json
{
  "exports": {
    ".": { "types": "./dist/index.d.ts", "default": "./dist/index.js" },
    "./cli": "./dist/cli.js",
    "./features/*": "./dist/features/*.js",
    "./features/internal/*": null,
    "./package.json": "./package.json"
  }
}
```

- Targets must start with `./`. Keys are `.` or `./subpath`.
- `*` patterns substitute the matched string (may contain `/`). Trailing-slash folder mappings (`"./x/": "./x/"`) are removed — use `"./x/*"`.
- `null` blocks a path.
- Object keys are conditions, matched in object order; first match wins. Put `"types"` first and `"default"` last.
- Adding `exports` to an existing package is a breaking change (blocks deep imports). Export `./package.json` for tools that read it.
- Directory/extension lookup doesn't happen for ESM targets: `"./dist/index.js"`, not `"./dist"`.

## imports (#subpath)

```json
{
  "imports": {
    "#config": "./src/config.js",
    "#lib/*.js": { "development": "./src/lib/*.ts", "default": "./dist/lib/*.js" },
    "#db": { "node": "./src/db-node.js", "default": "./src/db-browser.js" }
  }
}
```

```ts
import { load } from '#lib/load.js';
```

- Keys must start with `#`. Targets may be relative (`./`) or external package names.
- Replaces tsconfig `paths` (Node doesn't read tsconfig). TypeScript (`moduleResolution` `nodenext`/`bundler`) understands `imports`.
- Pattern with a custom condition lets source run directly in dev: `node -C development src/main.ts`, and TypeScript `customConditions: ["development"]`.
- `*` is replaced verbatim: with key `"#lib/*"` and target `./src/lib/*.ts`, `#lib/load.js` resolves to `load.js.ts`. Put the extension in the key (`"#lib/*.js"`) so `#lib/load.js` maps to `./src/lib/load.ts` in dev and `./dist/lib/load.js` in production.
- Avoid keys starting `#/` — not portable across Node versions.

## Conditions

| Condition | Matches |
|---|---|
| `"import"` | loaded via `import` / `import()` |
| `"require"` | loaded via `require()` |
| `"module-sync"` | (22.10) both `import` and `require(esm)` — ESM without TLA |
| `"node"` | any Node environment |
| `"default"` | always; must be last |
| `"types"` | TypeScript only |
| custom (`"development"`, `"production"`, ...) | only with `-C name` / `--conditions=name` |

Order matters: `{ "import": ..., "require": ..., "default": ... }`, `types` before everything.

## engines and devEngines

```json
{
  "engines": { "node": ">=24.11.0" },
  "devEngines": {
    "runtime": { "name": "node", "version": ">=24.11.0", "onFail": "error" },
    "packageManager": { "name": "pnpm", "version": ">=10.0.0", "onFail": "warn" }
  }
}
```

- `engines`: advisory for consumers (warning on install) unless they set `engine-strict`; pnpm enforces `engines` of the *project itself*. Declare the minimum you test on. Node 24 LTS floor is `24.11.0` (first LTS release).
- `devEngines` (npm 10.9+/11; pnpm 10.x): checked for contributors before `install`/`ci`/`run`. Keys: `cpu`, `os`, `libc`, `runtime`, `packageManager`; each `{ name, version?, onFail? }` or an array; `onFail`: `error` (default), `warn`, `ignore` (pnpm also supports `download` for `runtime`; see the `pnpm` skill).
- `packageManager: "pnpm@10.x.y"` is read by Corepack (shipped with Node 24, disabled until `corepack enable`).
- CI: also pin the runtime via `.nvmrc` / `.node-version` / the CI setup action.

## files

```json
{ "files": ["dist", "!dist/**/*.test.*", "!dist/**/*.map"] }
```

- Allowlist of what gets published. Always included: `package.json`, `README*`, `LICENSE*`, the `main` file. Never included: `.git`, `node_modules`, `.npmrc`, lockfiles of dependencies.
- Prefer `files` over `.npmignore`. Verify with `npm pack --dry-run` / `pnpm pack`.
- Never publish `.env`, test fixtures with secrets, or raw `src/*.ts` as runtime entries (type stripping refuses files under `node_modules`).

## bin

```json
{ "bin": { "my-tool": "./dist/cli.js" } }
```

```js
#!/usr/bin/env node
// dist/cli.js — first line must be the shebang
import { main } from './main.js';
main(process.argv.slice(2)).catch((err) => { console.error(err); process.exitCode = 1; });
```

- Package managers create the link and set the executable bit on install; for local runs `chmod +x`.
- With `"type": "module"`, `.js` bins are ESM. A bin file name without extension follows `type` too.
- Single command: `"bin": "./dist/cli.js"` uses the package name.
- Don't point `bin` at a `.ts` file for published packages.

## Library checklist

1. `"type": "module"`, ESM-only output (consumers on Node >= 20.19 / 22.12 can `require()` it).
2. `exports` with `types` + `default`; export `./package.json`.
3. `imports` for internal aliases.
4. `engines.node` = lowest tested version; `files` = `["dist"]`.
5. `sideEffects: false` if modules have no import-time side effects (bundlers).
6. No top-level `await` in the entry graph (keeps `require(esm)` working).
7. Check with `npm pack --dry-run`, `publint`, `@arethetypeswrong/cli`.

## Dual packages

Only if you must support Node < 20.19 / < 22.12 CJS consumers:

```json
{
  "exports": {
    ".": {
      "import": { "types": "./dist/index.d.ts", "default": "./dist/index.js" },
      "require": { "types": "./dist/index.d.cts", "default": "./dist/index.cjs" }
    }
  }
}
```

Hazard: two copies of module state (`instanceof` failures, duplicate singletons). Keep stateful code in one format and wrap it, or go ESM-only. For bundling dual output see the `tsdown` skill.

## Sources
- https://nodejs.org/docs/latest-v24.x/api/packages.html
- https://docs.npmjs.com/cli/v11/configuring-npm/package-json
- https://pnpm.io/package_json
- https://nodejs.org/docs/latest-v24.x/api/corepack.html

Verified against Node.js 24.23.0 on 2026-12-02.
