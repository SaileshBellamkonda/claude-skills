# tsdown decision guides

How to choose between the options tsdown 0.23.4 offers, with a default for each choice.

Applies to: tsdown 0.23.4 (baseline 0.23.0)

## Contents

- [How to use these guides](#how-to-use-these-guides)
- [Output format](#output-format)
- [Declaration generator](#declaration-generator)
- [Output file names](#output-file-names)
- [Bundled or unbundle](#bundled-or-unbundle)
- [Dependency policy](#dependency-policy)
- [package.json exports](#packagejson-exports)
- [Platform](#platform)
- [Target](#target)
- [`__dirname` and `__filename`](#__dirname-and-__filename)
- [Which checks run where](#which-checks-run-where)
- [attw profile](#attw-profile)
- [Config file format](#config-file-format)
- [One build, per-format overrides, array or workspace](#one-build-per-format-overrides-array-or-workspace)
- [Entry shape](#entry-shape)
- [CLI distribution: npm package or single executable](#cli-distribution-npm-package-or-single-executable)
- [Migrating from tsup](#migrating-from-tsup)
- [Build-performance notes](#build-performance-notes)
- [Sources](#sources)

## How to use these guides

Each table is **Options**, **Choose when**, **Avoid when**, **Link**. The first row is the default; pick another only
when its "Choose when" holds. A project's existing config wins over these defaults.

## Output format

| Options | Choose when | Avoid when | Link |
|---|---|---|---|
| ESM-only (`format: 'esm'`, the default) | A new library: the docs call CJS maintenance-only and encourage new libraries to publish ESM-only. Node 20.19 and 22.12 and later load it with `require()` | A known consumer runs a Node without `require(esm)` (before 20.19 / 22.12) and cannot use `import()` | [ESM-only vs dual](publishing-checks.md#esm-only-vs-dual) |
| Dual (`format: ['esm', 'cjs']`) | A known consumer must `require()` on such a Node, or on CJS-only tooling | No such consumer: `checks.legacyCjs` warns when the target supports `require(esm)`, and the `import` and `require` conditions can lead to hazards | [legacy CJS warning](pitfalls.md#output-shape) |
| `iife` or `umd` | The output loads from a `<script>` tag (`iife`) or must work with AMD, CommonJS and globals (`umd`); files are named `index.iife.js` / `index.umd.js` | A Node-only library | [formats](config-options.md#formats-platform-target) |

`require()` of an ESM graph that contains top-level `await` throws `ERR_REQUIRE_ASYNC_MODULE`; those callers need
`import()` whichever format you ship.

## Declaration generator

Without `isolatedDeclarations`, tsdown falls back to `tsc`; the first row is the recommended path, not what an
unconfigured project gets.

| Options | Choose when | Avoid when | Link |
|---|---|---|---|
| `oxc` (set `isolatedDeclarations: true`) | Exported values and functions can carry explicit types; build speed matters | You rely on inferred export types, or expect the generator to report type errors: it does not type-check | [isolatedDeclarations](dts.md#isolateddeclarations) |
| `tsc` (the fallback; needs `typescript` installed) | The code uses inferred export types, project references (`dts.build`) or a Vue library (`dts.vue`) | Build time dominates: it is the slower generator | [generators](dts.md#generators) |
| `tsgo` | TypeScript 7 is installed and an experimental generator is acceptable | You need a stable pipeline, Volar/Vue support (needs `tsc`), or have no tsconfig file | [generators](dts.md#generators) |
| `dts.resolver: 'tsc'` | Third-party types that the default Oxc resolver handles poorly | The default resolves everything: this one is slower | [recipes](dts.md#recipes) |

Set `dts: true` explicitly in library configs. Auto-detection turns it on when `package.json` has `types` or `typings`.

## Output file names

| Options | Choose when | Avoid when | Link |
|---|---|---|---|
| Fixed extensions (`fixedExtension`, default on `platform: 'node'`) | Node libraries: files are always `.mjs` / `.cjs` and `exports` points at them | A consumer or tool needs `.js` names | [output shape](pitfalls.md#output-shape) |
| `fixedExtension: false` | You need `.js` and `.d.ts` names; `.js` goes to the format that matches `package.json#type` | `package.json#type` does not match the format that should own `.js` | [output naming](dts.md#output-naming-and-dual-format) |
| `outExtensions` | One-off naming such as `{ js: '.js', dts: '.d.ts' }`; it overrides `fixedExtension` | A custom `dts` name can make attw report "Masquerading as CJS" or "Masquerading as ESM"; values must include the dot | [output shape](pitfalls.md#output-shape) |

## Bundled or unbundle

| Options | Choose when | Avoid when | Link |
|---|---|---|---|
| Bundled (the default) | One file per entry and consumers import entry points only | Consumers deep-import individual modules | [config options](config-options.md#input-and-output) |
| `unbundle: true` | Output should mirror the source tree: a transform-only build, or consumers import single modules; `root` sets the base directory | You want one file per entry; `exports: true` lists only entries unless `exports.all` is set | [unbundle](publishing-checks.md#unbundle) |

## Dependency policy

| Options | Choose when | Avoid when | Link |
|---|---|---|---|
| Default (no `deps` setting) | Runtime imports are in `dependencies`, `peerDependencies` or `optionalDependencies`: those stay external | A `devDependency` or a phantom dependency is imported: it is bundled, with an info hint | [dependencies](config-options.md#dependencies-deps) |
| `deps.neverBundle: true` | Every bare npm import must stay external; no resolution, so it works without installed dependencies | Something must be inlined: pair it with `deps.alwaysBundle` | [dependencies](config-options.md#dependencies-deps) |
| `deps.neverBundle` as a list | A few packages or a whole scope must stay external | All of them must: use `true` | [dependencies](config-options.md#dependencies-deps) |
| `deps.alwaysBundle` | A listed runtime dependency should be inlined, or it is the exception to `neverBundle: true` | The dependency is a `peerDependencies` entry: users are expected to install it themselves | [dependencies](config-options.md#dependencies-deps) |
| `deps.onlyBundle` | A large project must catch unexpected inlining; any other bundled package errors | You will not keep the list in sync: transitive dependencies must be listed too | [pitfalls](pitfalls.md#dependencies) |
| `deps.onlyImport` | Published code may import only approved packages; checked after each build | Your CJS output loads dependencies with `require()`: those calls are not detected | [dependencies](config-options.md#dependencies-deps) |

## package.json exports

| Options | Choose when | Avoid when | Link |
|---|---|---|---|
| `exports: true` | tsdown should own `exports`: entries drive the keys and you commit the result; review it or enable `publint` | Another tool writes `package.json`, or it must not change on build | [what gets generated](package-exports.md#what-gets-generated) |
| `exports.customExports` | Mostly generated, plus a few added or changed entries (object or function) | You replace the whole map: write it by hand | [options](package-exports.md#exportsoptions) |
| Hand-written `exports` | The map needs a layout tsdown does not generate, or the file is fixed | Entries change often: paths drift without a build step | [exports and types maps](publishing-checks.md#exports-and-types-maps) |
| `exports.devExports: true` | Editors and debuggers should see source while you develop; built paths go to `publishConfig` | You publish with npm: it does not apply `publishConfig` exports | [devExports](package-exports.md#devexports-and-publishconfig) |
| `exports.devExports: '<condition>'` | Source linking only under a custom condition, paired with TypeScript `customConditions` | Consumers do not set the condition | [devExports](package-exports.md#devexports-and-publishconfig) |
| `exports.legacy: true` | A tool that ignores `exports` must find `main`, `module` and `types` (on by default when CJS is built) | ESM-only packages whose consumers read `exports` | [options](package-exports.md#exportsoptions) |

## Platform

| Options | Choose when | Avoid when | Link |
|---|---|---|---|
| `node` (the default) | Node.js and compatible runtimes (Deno, Bun); built-ins like `fs` resolve; main fields are `main`, `module` | The output runs in browsers | [platform](config-options.md#formats-platform-target) |
| `browser` | A front-end library; main fields are `browser`, `module`, `main` | You also build CJS: CJS is always built for `node`, and tsdown warns since 0.23.4 | [output shape](pitfalls.md#output-shape) |
| `neutral` | Code for several runtimes with no assumptions; it uses no main fields and relies on `exports` | A dependency has no `exports`: it may fail to resolve; set `inputOptions.resolve.mainFields` | [platform](config-options.md#formats-platform-target) |

## Target

| Options | Choose when | Avoid when | Link |
|---|---|---|---|
| Derived from `engines.node` (the default) | A Node library with an accurate minimum: `>=18.0.0` becomes `node18.0.0` | `engines.node` is wider than the syntax you want to keep; lowering follows the minimum | [formats, platform, target](config-options.md#formats-platform-target) |
| Explicit `target` (`'es2022'`, `['chrome100', 'node20.18']`, `'baseline-widely-available'`) | Browser or mixed targets, or a floor that differs from `engines.node` | You expect polyfills: it only transforms syntax | [formats, platform, target](config-options.md#formats-platform-target) |
| `target: false` | Modern syntax must be kept as written; also what you get with no `engines.node` | Consumers run an older runtime than the source syntax | [pitfalls](pitfalls.md#output-shape) |
| `format: { esm: { target }, cjs: { target } }` | ESM and CJS builds have different floors | One floor fits both: use the top-level `target` | [formats, platform, target](config-options.md#formats-platform-target) |

## `__dirname` and `__filename`

| Options | Choose when | Avoid when | Link |
|---|---|---|---|
| `import.meta.dirname` / `import.meta.filename` in source | ESM on Node 20.11+ / 21.2+ loaded from `file:` URLs | Older Node, or modules not loaded through `file:` | [runtime pitfalls](pitfalls.md#runtime-behaviour) |
| `shims: true` | The source reads `__dirname` or `__filename` in ESM output on `platform: 'node'` | Another platform: shims apply to node only | [code transforms](config-options.md#code-transforms) |
| No shims (the default) | The source uses neither; CJS output already shims `import.meta.url`, `dirname` and `filename`, and ESM on node gets `require` through `createRequire` regardless | ESM output reads `__dirname`: it throws `ReferenceError` | [runtime pitfalls](pitfalls.md#runtime-behaviour) |

## Which checks run where

| Options | Choose when | Avoid when | Link |
|---|---|---|---|
| `publint: true` and `attw: true` | A published library; install `publint` and `@arethetypeswrong/core` | No `package.json` is found: both log a warning and skip | [publint](publishing-checks.md#publint) |
| `'ci-only'` on each | You want checks enforced in CI and local builds kept quick | A release is cut from a laptop and nothing re-runs the checks | [attw](publishing-checks.md#attw-are-the-types-wrong) |
| attw `level: 'error'` | Type-resolution problems must fail the build (the default `'warn'` only logs) | A known problem is accepted and not listed in `ignoreRules`: the build fails on it | [attw](publishing-checks.md#attw-are-the-types-wrong) |

## attw profile

| Options | Choose when | Avoid when | Link |
|---|---|---|---|
| `esm-only` (the default since 0.23.0) | An ESM-only package; ignores the `node10` and `node16-cjs` resolutions | The package ships CJS: it hides `node16-cjs` failures | [attw](publishing-checks.md#attw-are-the-types-wrong) |
| `node16` | A dual package; ignores `node10` only | Consumers still use `node10` resolution | [ESM-only vs dual](publishing-checks.md#esm-only-vs-dual) |
| `strict` | Every resolution must pass, `node10` included; it was the default before 0.23.0 | You do not target `node10` consumers | [deprecations](deprecations.md#changed-defaults-in-0230) |

## Config file format

| Options | Choose when | Avoid when | Link |
|---|---|---|---|
| `tsdown.config.ts` | Functions, plugins, hooks or callbacks are needed; the `auto` loader uses native TypeScript loading on Node 22.18+, Deno and Bun | An older Node without `tsx` or `unrun` installed: the loader falls back to `unrun`, which you install yourself | [config loading](config-options.md#config-files-and-loading) |
| `tsdown.config.json` with `$schema` | Plain option values and editor completion | Plugins, hooks, RegExp or comments | [config loading](config-options.md#config-files-and-loading) |
| `tsdown` field in `package.json` | A few plain options and no extra file | Anything beyond JSON values, or a monorepo with shared config | [config loading](config-options.md#config-files-and-loading) |

## One build, per-format overrides, array or workspace

| Options | Choose when | Avoid when | Link |
|---|---|---|---|
| One config object | One package, one set of options | Entries or platforms differ between outputs | [defineConfig forms](config-options.md#defineconfig-forms) |
| `format: { esm: {...}, cjs: {...} }` | Same entries, per-format overrides such as `target` or `outDir` | Entries or `platform` must differ: use an array | [formats, platform, target](config-options.md#formats-platform-target) |
| Array of configs | Separate entries with different `platform` or options in one run | Several configs write one `package.json` with different `exports` options: "Conflicting exports options" | [exports pitfalls](pitfalls.md#packagejson--exports) |
| `workspace` (`-W`, experimental) | Several packages in a monorepo; root options are inherited and `-F` narrows the build | One package, or CI that cannot accept an experimental option | [workspace mode](config-options.md#workspace-mode-experimental) |

## Entry shape

| Options | Choose when | Avoid when | Link |
|---|---|---|---|
| String or array of files | Output names follow source names; `root` defaults to the common base directory | Entries in several directories without `root`: output nests | [input and output](config-options.md#input-and-output) |
| Object (`{ main: 'src/index.ts' }`) | Output names or paths must differ from source names | An array entry shares an output name: the object entry takes precedence | [input and output](config-options.md#input-and-output) |
| Glob key (`'hooks/*': ['src/hooks/*.ts', '!src/hooks/index.ts']`) | Many files map to one output pattern | One value mixes base directories: it throws | [input and output](config-options.md#input-and-output) |
| Glob with `!` negation in an array | Many entries keep the source layout | Windows-style backslashes: use `/` | [input and output](config-options.md#input-and-output) |

## CLI distribution: npm package or single executable

| Options | Choose when | Avoid when | Link |
|---|---|---|---|
| npm package with `bin` | Consumers have Node.js; several entries and declarations are fine | The target machine has no Node.js | [bin generation](package-exports.md#bin-generation) |
| `exe: true` (experimental) | Users have no Node.js; one entry; needs a Node 25.7+ runtime to build (in practice 26+), not Bun or Deno | Several entries, a stable API requirement, or `dts`: it is off by default and code splitting is disabled | [post-build features](config-options.md#post-build-features) |
| `exe` with `targets` | Cross-platform executables; needs the `@tsdown/exe` package | A single host platform: the default targets it | [exe pitfalls](pitfalls.md#watch-hooks-workspace) |

## Migrating from tsup

| Options | Choose when | Avoid when | Link |
|---|---|---|---|
| `npx tsdown-migrate` (monorepo: `npx tsdown-migrate packages/*`) | A tsup config exists. It installs tsdown 0.22.14, the last version that accepts old tsup names; clear its warnings, then upgrade to 0.23.x | Unsaved changes: it edits files and installs dependencies | [tsup to tsdown](deprecations.md#tsup---tsdown) |
| Manual renames | A small config; use the rename table | You rely on tsup defaults: tsdown defaults `format` to `esm`, `clean` to `true`, `dts` to auto and `target` to `engines.node` | [tsup to tsdown](deprecations.md#tsup---tsdown) |

## Build-performance notes

- **`oxc` is the fast generator.** The docs call it extremely fast and `tsc` relatively slower; `isolatedDeclarations`
  enables it.
- **`deps.neverBundle: true` skips resolution** of npm imports, so it is fast and works without installed dependencies.
- **`dts.resolver: 'tsc'` is slower** than the default; use it only for packages the default cannot resolve.
- **`'ci-only'` keeps `publint` and `attw` out of local builds.**

## Sources

- https://tsdown.dev/options/dts
- https://tsdown.dev/options/dependencies
- https://tsdown.dev/options/package-exports
- https://tsdown.dev/options/lint
- https://tsdown.dev/options/output-format
- https://tsdown.dev/options/platform
- https://tsdown.dev/options/target
- https://tsdown.dev/options/shims
- https://tsdown.dev/options/unbundle
- https://tsdown.dev/options/config-file
- https://tsdown.dev/options/entry
- https://tsdown.dev/options/exe
- https://tsdown.dev/guide/migrate-from-tsup
- https://tsdown.dev/reference/cli
- https://tsdown.dev/reference/api/Interface.UserConfig
- https://github.com/rolldown/tsdown/releases
- https://github.com/rolldown/tsdown/releases/tag/v0.23.0
- https://github.com/sxzz/rolldown-plugin-dts
- https://nodejs.org/api/modules.html#loading-ecmascript-modules-using-require
- https://nodejs.org/api/packages.html
- https://nodejs.org/api/esm.html#importmetadirname

Verified against tsdown 0.23.4 on 2026-12-03.
