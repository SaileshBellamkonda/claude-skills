# Publishing checks

Choose output shape and validate a package built with tsdown 0.23.4: ESM-only vs dual, exports/types maps, publint, attw, unbundle, `files`.

Applies to: tsdown 0.23.4 (baseline 0.23.0)

## Contents
- ESM-only vs dual
- Exports and types maps
- The files field
- publint
- attw
- unbundle
- Pre-publish checklist

## ESM-only vs dual

| | ESM-only (default) | Dual ESM + CJS |
|---|---|---|
| Config | `format: 'esm'` | `format: ['esm', 'cjs']` |
| Output (node) | `.mjs` + `.d.mts` | adds `.cjs` + `.d.cts` |
| Consumers | Node >= 20.19 / 22.12 can `require()` ESM; all bundlers | Also legacy Node / CJS-only tools |
| Risks | Old CJS consumers break | Dual-package hazard (two module instances, `instanceof` / singleton bugs); bigger tarball |
| tsdown hint | — | `checks.legacyCjs` warning when target supports `require(esm)` |
| attw profile | `esm-only` (default) | `node16` (or `strict` if you also care about `node10`) |

Default to ESM-only. Add CJS only when a known consumer needs it. Set `engines.node` (e.g. `">=20.19"`) so `target` is derived and consumers see the requirement.

## Exports and types maps

Hand-written equivalents of what `exports: true` produces:

```jsonc
// ESM-only
{
  "type": "module",
  "exports": { ".": "./dist/index.mjs", "./package.json": "./package.json" },
  "types": "./dist/index.d.mts"          // optional; only for tools that ignore exports
}
```

```jsonc
// Dual, explicit types conditions (also valid; types should come first in each block)
{
  "exports": {
    ".": {
      "import": { "types": "./dist/index.d.mts", "default": "./dist/index.mjs" },
      "require": { "types": "./dist/index.d.cts", "default": "./dist/index.cjs" }
    }
  }
}
```

Rules:
- Each JS file needs a declaration of the matching module kind (`.d.mts` for `.mjs`, `.d.cts` for `.cjs`); one `.d.ts` for both formats is "Masquerading as ESM/CJS" in attw.
- `"types"` should come first inside a condition object (TypeScript 4.7 notes: "should always come first in `exports`"; conditions match in object order).
- Subpaths not in `exports` are unreachable for consumers (`ERR_PACKAGE_PATH_NOT_EXPORTED`).
- Consumers need `moduleResolution: "bundler"`, `"node16"` or `"nodenext"` to read `exports`.

## The files field

```json
{ "files": ["dist"] }
```

- tsdown does not edit `files`. Without it npm ships the whole folder (src, tests, configs).
- `package.json`, `README*`, `LICENSE*` are always included.
- With `devExports: true` or declaration maps that should resolve, include `src` too.
- If `copy` writes outside `outDir`, add those paths.
- Check with `npm pack --dry-run` / `pnpm pack --dry-run`.

## publint

Install `publint` (dev), then:

```ts
publint: true                              // log errors/warnings/suggestions
publint: { level: 'error' }                // publint's own option: only report errors
publint: 'ci-only'
```

- Runs against a tarball tsdown packs with the detected package manager (not Deno), after all formats finish.
- Error-level messages set the process exit code to 1. Warnings fail only with `failOnWarn`.
- Other options are passed to publint (`strict`, `level`); `pack` and `pkgDir` are controlled by tsdown.

## attw (Are the types wrong)

Install `@arethetypeswrong/core` (dev), then:

```ts
attw: true                                                  // profile 'esm-only', level 'warn'
attw: { profile: 'node16', level: 'error', ignoreRules: ['cjs-resolves-to-esm'] }
attw: { enabled: 'ci-only', profile: 'strict', level: 'error' }
```

| `profile` | Ignored resolutions |
|---|---|
| `strict` | none |
| `node16` | `node10` |
| `esm-only` (default since 0.23.0) | `node10`, `node16-cjs` |

- `level: 'error'` fails the build (exit code 1); `'warn'` logs.
- `ignoreRules` values: `no-resolution`, `untyped-resolution`, `false-cjs`, `false-esm`, `cjs-resolves-to-esm`, `fallback-condition`, `cjs-only-exports-default`, `named-exports`, `false-export-default`, `missing-export-equals`, `unexpected-module-syntax`, `internal-resolution-error`. Unknown names warn.
- "Package has no types" -> enable `dts`.

## unbundle

```ts
unbundle: true      // one output file per source module, mirroring src/ (relative to `root`)
```

Use when consumers deep-import, for tree-shaking-sensitive libraries, or to keep `import.meta.url`-relative paths. Notes:
- Only `entry` files are exported by `exports: true`; set `exports.all: true` to export everything, or add globs to `entry` (`entry: ['src/**/*.ts', '!src/**/*.test.ts']`).
- Set `root: 'src'` if entries span directories and the layout comes out nested.
- `report: { summary: true }` (since 0.23.0) keeps logs short.
- With `shims: true`, shims are inlined per file instead of shared.

## Pre-publish checklist

1. `dts` on; one declaration per JS format.
2. `exports` covers every public subpath; `./package.json` exported.
3. `files: ["dist"]` (plus anything else needed at runtime).
4. Runtime imports are all in `dependencies`/`peerDependencies` (use `deps.onlyImport` to enforce, `deps.onlyBundle` to whitelist inlined code).
5. `publint` and `attw` clean at `level: 'error'` in CI.
6. `bin` files have a shebang; `npm pack --dry-run` lists them.

## Sources
- https://tsdown.dev/options/lint
- https://tsdown.dev/options/package-exports
- https://publint.dev/rules
- https://github.com/arethetypeswrong/arethetypeswrong.github.io
- https://nodejs.org/api/packages.html
- https://devblogs.microsoft.com/typescript/announcing-typescript-4-7/
- https://docs.npmjs.com/cli/v11/configuring-npm/package-json#files

Verified against tsdown 0.23.4 on 2026-12-02.
