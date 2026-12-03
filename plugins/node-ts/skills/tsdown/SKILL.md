---
name: tsdown
description: Configure and run tsdown, the Rolldown-powered bundler for TypeScript/JavaScript libraries and Node CLIs. Use when writing or fixing tsdown.config.ts / tsdown.config.json (or the "tsdown" field in package.json), bundling a TypeScript library or Node CLI, generating .d.ts/.d.mts/.d.cts declaration files (rolldown-plugin-dts, isolatedDeclarations, oxc/tsc/tsgo), choosing ESM-only vs dual ESM+CJS output, generating package.json exports/main/types/bin, running publint or attw (are the types wrong) after a build, externalizing or bundling dependencies (deps.neverBundle, alwaysBundle, onlyBundle), unbundle mode, shims, banners, copy, watch, hooks, plugins, workspace (monorepo) builds, tsdown CLI flags, or migrating a build from tsup, tsc, rollup or unbuild to tsdown.
---

# tsdown

Produce correct tsdown configs, CLI invocations and package.json wiring for publishing TypeScript libraries and Node CLIs.

Requires tsdown >= 0.23.4. Coverage ends at 0.23.4; if the project is older, check `since` markers (baseline is 0.23.0, which renamed many options — see [`references/deprecations.md`](references/deprecations.md)); if newer, verify against current docs at https://tsdown.dev.

## When to use

- Creating or editing `tsdown.config.{ts,mts,cts,js,mjs,cjs,json}` or a `tsdown` key in `package.json`.
- Building a library (ESM-only or dual) or a Node CLI with a shebang entry.
- Emitting declaration files, wiring `exports`/`types`/`bin`, validating with publint/attw.
- Deciding what gets bundled vs left as an import; debugging "why is X bundled / not found".
- Migrating from tsup (`npx tsdown-migrate`), plain `tsc`, rollup or unbuild.
- Not for: app bundling with a dev server (see the `vite` skill), tsconfig design (see the `typescript` skill), tests (`vitest`), lint (`oxlint`), workspace/package-manager setup (`pnpm`).

## Workflow

1. Inspect `package.json` (`type`, `engines.node`, `dependencies`/`peerDependencies`, `types`, `exports`, `bin`, `files`) and `tsconfig.json` (`declaration`, `isolatedDeclarations`). These drive tsdown defaults (target from `engines.node`, dts auto-detection, externals).
2. Decide output shape: ESM-only (default, recommended) or dual ESM+CJS; bundled or `unbundle`. Read [`references/publishing-checks.md`](references/publishing-checks.md).
3. Write the config. Start from `assets/tsdown.config.ts` (or `assets/tsdown.config.json` when no functions/plugins/RegExp are needed). Check every option name against [`references/config-options.md`](references/config-options.md). Never use names in [`references/deprecations.md`](references/deprecations.md).
4. Configure declarations: read [`references/dts.md`](references/dts.md) (generator choice, isolatedDeclarations, TS 7 / tsgo behaviour).
5. Wire package metadata: read [`references/package-exports.md`](references/package-exports.md) before enabling `exports: true` (it rewrites `package.json`).
6. Add scripts / CI invocations: read [`references/cli.md`](references/cli.md).
7. Add `publint` and `attw` checks and a `files` field: [`references/publishing-checks.md`](references/publishing-checks.md).
8. On errors or surprising output (`.mjs` instead of `.js`, bundled deps, missing types), consult [`references/pitfalls.md`](references/pitfalls.md).
9. Verify: run the build, inspect `dist/`, run `npm pack --dry-run` (or `pnpm pack`) and confirm every path in `exports`/`bin`/`types` exists in the tarball.

## Reference index

| File | Read when |
|---|---|
| [`references/config-options.md`](references/config-options.md) | Writing any config; looking up an option name, type or default |
| [`references/dts.md`](references/dts.md) | Generating `.d.ts`; choosing `tsc`/`oxc`/`tsgo`; declaration maps; CJS declarations |
| [`references/package-exports.md`](references/package-exports.md) | Using `exports: true`, `devExports`, `bin`, `legacy`, `customExports` |
| [`references/publishing-checks.md`](references/publishing-checks.md) | ESM-only vs dual, exports/types maps, publint, attw, unbundle, `files` |
| [`references/cli.md`](references/cli.md) | Writing package scripts, one-off builds, watch, workspace filters |
| [`references/pitfalls.md`](references/pitfalls.md) | Build errors, unexpected file extensions, wrong externals, config load failures |
| [`references/deprecations.md`](references/deprecations.md) | Migrating from tsup or tsdown < 0.23; before emitting any older option name |
| [`references/decision-guides.md`](references/decision-guides.md) | Choosing between options: ESM-only vs dual, `oxc`/`tsc`/`tsgo` declaration generator, bundled vs `unbundle`, `deps.*` policy, `exports` generation, `platform`/`target`, attw profile, config file format, npm `bin` vs `exe`, tsup migration route |

## Assets

| File | What it is | How to use |
|---|---|---|
| `assets/tsdown.config.ts` | Commented TypeScript config for an ESM-first library with an optional CLI entry, dts, exports, publint/attw, deps policy | Copy to project root; delete sections not needed; adjust `entry` |
| `assets/tsdown.config.json` | Minimal JSON config (ESM library, dts, exports, publint, attw) | Copy as `tsdown.config.json`. tsdown parses it with `JSON.parse`, so it must stay comment-free. `$schema` points at the schema in the tsdown repo (added 0.23.2) for editor completion; that schema tracks the latest release, so it may suggest options newer than your version. JSON cannot express plugins, hooks, functions or RegExp patterns — use the `.ts` form for those |

## Worked examples

**1. "Bundle my TS library for npm, ESM only, with types."**
Expected: Produce `tsdown.config.ts` with `entry: ['src/index.ts']`, `format: 'esm'` (default), `platform: 'node'`, `dts: true`, `exports: true`, `publint: true`, `attw: { profile: 'esm-only' }`. Tell the user outputs are `dist/index.mjs` + `dist/index.d.mts` (fixedExtension defaults to true on node), add `"files": ["dist"]`, `"type": "module"`, `"scripts": { "build": "tsdown" }`, and install `publint @arethetypeswrong/core` as devDependencies.

**2. "Ship a CLI `mytool` plus a library API, CJS consumers too."**
Expected: `entry: { index: 'src/index.ts', cli: 'src/cli.ts' }`, `format: ['esm', 'cjs']`, `dts: true`, `exports: { bin: { mytool: './src/cli.ts' } }`. Ensure `src/cli.ts` starts with `#!/usr/bin/env node` (tsdown keeps it and marks the output executable). Expect a legacy-CJS warning if the target Node supports `require(esm)`; suggest ESM-only, or silence with `checks: { legacyCjs: false }`. Set `attw: { profile: 'node16' }` for dual output.

**3. "Migrate from tsup."**
Expected: Run `npx tsdown-migrate`, then rename per [`references/deprecations.md`](references/deprecations.md): `entryPoints` -> `entry`, `bundle: false` -> `unbundle: true`, `external` -> `deps.neverBundle`, `noExternal` -> `deps.alwaysBundle`, `skipNodeModulesBundle` -> `deps: { neverBundle: true }`, `publicDir` -> `copy`, `outExtension` -> `outExtensions`, `cjsInterop` -> `cjsDefault`, `esbuildPlugins` -> `plugins` (Rolldown/Rollup/unplugin). Flag default changes: format `esm` (tsup: `cjs`), `clean: true`, target read from `engines.node`.
