# Toolchain decision guides

How to choose between the toolchain's overlapping tools and settings, with a default for each choice.

Applies to: TypeScript 7.0, Node.js 24, pnpm 12, oxlint 1.x with oxlint-tsgolint 7.x, Vitest 5, Vite 8, tsdown 0.23

## Contents

- [How to use these guides](#how-to-use-these-guides)
- [Running a TypeScript file](#running-a-typescript-file)
- [The type-check gate](#the-type-check-gate)
- [The lint step](#the-lint-step)
- [Bundler for a package or an app](#bundler-for-a-package-or-an-app)
- [Where the Vitest config lives](#where-the-vitest-config-lives)
- [Internal import aliases](#internal-import-aliases)
- [Types shared between workspace packages](#types-shared-between-workspace-packages)
- [Tools that need the TypeScript JavaScript API](#tools-that-need-the-typescript-javascript-api)
- [Pinning Node and pnpm](#pinning-node-and-pnpm)
- [Installing pnpm and Node in GitHub Actions](#installing-pnpm-and-node-in-github-actions)
- [CI job layout](#ci-job-layout)
- [Test runner](#test-runner)
- [Sources](#sources)

## How to use these guides

Each table is **Options**, **Choose when**, **Avoid when**, **Link**. The first row is the default; pick another only
when its "Choose when" holds. Choices that sit inside one tool (tsconfig options, rule sets, mocks, plugins, pnpm
settings) belong to the sibling skill: `typescript`, `nodejs`, `pnpm`, `oxlint`, `vitest`, `vite` or `tsdown`.

## Running a TypeScript file

| Options | Choose when | Avoid when | Link |
|---|---|---|---|
| `node file.ts` (type stripping) | Node 24.12 or later, where type stripping is stable; a script, tool or server written in erasable syntax | `enum`, namespaces with runtime code, parameter properties or decorators; `tsconfig` `paths` aliases; the file lives under `node_modules` | [scripts](integration.md#scripts) |
| Compile first (tsdown or `tsc` emit), then run `dist` | The code is published or deployed, or it needs syntax that must be transformed | A throwaway script: the build step adds nothing | [single-package layout](integration.md#project-layout-single-package) |
| `node --experimental-transform-types file.ts` | A local script needs `enum` or parameter properties and a compile step is unwanted | Anything that ships: the flag carries `experimental` in its name and the docs call it a release candidate | [scripts](integration.md#scripts) |
| A third-party runner such as ts-node or tsx | Node older than 24.12, or syntax Node cannot strip in tooling you will not compile | A runner that type-checks through the project's `typescript` package (ts-node does by default) while TypeScript 7 is installed: 7.0 ships no JavaScript API | [cross-tool compatibility](version-matrix.md#cross-tool-compatibility) |

Node 24 does not type-check, ignores `tsconfig.json`, and refuses `.ts` files under `node_modules`. Keep `tsc
--noEmit` as the gate whichever row you pick.

## The type-check gate

| Options | Choose when | Avoid when | Link |
|---|---|---|---|
| `tsc --noEmit` | One tsconfig: the default `typecheck` script | Several projects that reference each other | [scripts](integration.md#scripts) |
| `tsc -b` with project references | Packages type each other through built `.d.ts`; one command builds referenced projects in dependency order (`--builders` runs projects in parallel; experimental in 7.0) | A single project: `composite` forces `declaration` and every file must match `include` or `files` | [order and why](integration.md#order-and-why) |
| `oxlint --type-aware --type-check` | You want TypeScript diagnostics next to lint output | It is the only gate: it reports type errors only in files oxlint lints, so run `tsc --noEmit` for the whole project | [responsibilities](integration.md#responsibilities) |
| The build, the tests or `node file.ts` | Never as the type gate: Vite only transpiles, Node strips types, Vitest checks types only with `--typecheck` | Always | [responsibilities](integration.md#responsibilities) |

## The lint step

| Options | Choose when | Avoid when | Link |
|---|---|---|---|
| oxlint with `--type-aware` (needs `oxlint-tsgolint`) | A new project or a TypeScript 7 project; type-aware rules are wanted (60 of the 62 type-aware typescript-eslint rules are supported) | A rule you rely on is not ported to oxlint yet | [performance: oxlint](performance.md#oxlint) |
| oxlint first, then ESLint (`oxlint && eslint`, with `eslint-plugin-oxlint` switching off duplicates) | A missing oxlint rule still blocks a full migration; ESLint keeps only that rule | As a permanent state: the oxlint docs recommend moving fully to oxlint once the rules you need exist | [cross-tool compatibility](version-matrix.md#cross-tool-compatibility) |
| ESLint with typescript-eslint alone | The project stays on a TypeScript inside typescript-eslint's supported range (`>=4.8.4 <6.1.0` when read) | TypeScript 7 is the project's `typescript` package | [cross-tool compatibility](version-matrix.md#cross-tool-compatibility) |

## Bundler for a package or an app

| Options | Choose when | Avoid when | Link |
|---|---|---|---|
| tsdown | A library or Node CLI: it is a library bundler built on Rolldown; the Vite docs name it for non-browser libraries | A browser app with an HTML entry | [responsibilities](integration.md#responsibilities) |
| Vite (`vite build`) | An app with an HTML entry and a dev server | A non-browser library | [responsibilities](integration.md#responsibilities) |
| Vite library mode (`build.lib`) | A browser-oriented or framework library already built with Vite | A non-browser library or an advanced build flow; the Vite docs point those to tsdown or Rolldown | [shared engines](integration.md#shared-engines) |
| Plain `tsc` emit | The package needs no bundling: one `.js` per `.ts` plus declarations | You need a bundle, dual formats, or tsdown's generated `exports` with publint or attw validation | [single-package layout](integration.md#project-layout-single-package) |

## Where the Vitest config lives

| Options | Choose when | Avoid when | Link |
|---|---|---|---|
| `vitest.config.ts` alone (no `vite.config.ts`) | A library, or tests that must not inherit app plugins | The app's Vite plugins or aliases must apply in tests | [config files](integration.md#config-files) |
| `test` key in `vite.config.ts` (`defineConfig` from `vitest/config`) | An app: one config for dev, build and test | Tests need different plugins from the build and you do not want `process.env.VITEST` or `mode` conditionals | [config files](integration.md#config-files) |
| `vitest.config.ts` that calls `mergeConfig(viteConfig, defineConfig({ test }))` | An app that wants test-only overrides on top of its Vite config | Adding a bare `vitest.config.ts` instead: once one exists, Vitest ignores `vite.config.ts` entirely | [pitfalls](pitfalls.md#workspaces-and-config) |

## Internal import aliases

| Options | Choose when | Avoid when | Link |
|---|---|---|---|
| `package.json` `imports` (`#lib/*`) | Code that Node runs directly, tests run, and `tsc` checks: Node documents subpath imports as the alternative to `paths` | You need an alias without a `#` prefix: subpath imports must start with `#` | [single-package layout](integration.md#project-layout-single-package) |
| `tsconfig` `paths` | Only `tsc` and a tool you have configured to read `paths` handle the code; TypeScript 7 has no `baseUrl`, so entries are relative to the tsconfig | Anything run with `node file.ts`: Node does not transform `paths` and the import fails | [pitfalls](pitfalls.md#running-typescript-directly) |

## Types shared between workspace packages

| Options | Choose when | Avoid when | Link |
|---|---|---|---|
| Build dependencies first (`pnpm -r --filter "<pkg>^..." run build`) | Sibling types come from built `dist/*.d.ts`; type-aware lint needs the `.d.ts` files to exist | The inner loop: every edit to a dependency needs a rebuild before checking | [order and why](integration.md#order-and-why) |
| `tsc -b` with project references | The packages are TypeScript projects that can be `composite` | Packages you cannot mark `composite` | [CI monorepos](ci.md#monorepos) |
| Source-condition exports (`customConditions` in tsconfig) | Checking should read sibling source with no build | `moduleResolution` is not `node16`, `nodenext` or `bundler`: the option is only valid there | [order and why](integration.md#order-and-why) |

## Tools that need the TypeScript JavaScript API

TypeScript 7.0 does not ship a programmatic API (`createProgram`, `transpileModule`, language-service plugins). Its
announcement says a new, different API is expected in 7.1; plan on the alias until a release ships it.

| Options | Choose when | Avoid when | Link |
|---|---|---|---|
| Two aliases: `typescript` as `npm:@typescript/typescript6@^6.0.2`, `@typescript/native` as `npm:typescript@^7.0.2` | A tool imports `typescript` through peer dependencies and the project also wants the 7.0 `tsc` (`npx tsc` then runs 7.0) | The tool has an oxlint equivalent: drop it instead | [cross-tool compatibility](version-matrix.md#cross-tool-compatibility) |
| TypeScript 6 only (`typescript` as `npm:@typescript/typescript6`) | The project is not ready for 7.0; the only executable left is `tsc6` | You want the native compiler in CI | [upgrading](upgrading.md#order-of-upgrades) |
| Replace the tool (for example oxlint for typescript-eslint) | The job has an oxlint rule: type-aware rules run on typescript-go, not on the `typescript` package | A rule you depend on is not ported yet | [the lint step](#the-lint-step) |

## Pinning Node and pnpm

| Options | Choose when | Avoid when | Link |
|---|---|---|---|
| `devEngines.packageManager` (a range) | Contributors and CI must resolve one pnpm; pnpm stores the resolved version in the lockfile, and `pnpm/setup` and `pnpm/action-setup` read it | A tool reads only the `packageManager` field | [engines and devEngines](version-matrix.md#engines-devengines-and-typesnode) |
| `packageManager` (an exact version such as `pnpm@12.0.0`) | An exact pin string is required; pnpm switches to the pinned version when another runs | You want a range: pnpm points ranges to `devEngines.packageManager` | [engines and devEngines](version-matrix.md#engines-devengines-and-typesnode) |
| `devEngines.runtime` | pnpm should install the pinned Node and run scripts with it (`onFail: "download"`) | CI already provides the right Node and nothing should download | [engines and devEngines](version-matrix.md#engines-devengines-and-typesnode) |
| `engines.node` | Consumers of a published package should see the supported Node range | You expect it to block installs: without `engineStrict` pnpm only warns for the project itself | [pitfalls](pitfalls.md#versions-peers-and-engines) |

## Installing pnpm and Node in GitHub Actions

| Options | Choose when | Avoid when | Link |
|---|---|---|---|
| `pnpm/setup` with `runtime: node@24`, `cache: true`, `install: false` | pnpm 11 or later on GitHub Actions: one step installs pnpm and Node and caches the store; run the frozen install yourself | The CI service is not GitHub Actions | [CI install](ci.md#install) |
| `pnpm/action-setup`, then `actions/setup-node` with `cache: pnpm` | The workflow keeps `actions/setup-node`; pnpm must be installed before setup-node caches | pnpm newer than 12: the action documents support for pnpm 12 and earlier | [CI install](ci.md#install) |

Both setups cache the pnpm store; `actions/setup-node` states that it does not cache `node_modules`, and the pnpm docs
say a cache does not guarantee faster installs, so measure.

## CI job layout

| Options | Choose when | Avoid when | Link |
|---|---|---|---|
| One job: install, lint, typecheck, test, build | The pipeline takes a few minutes or less; install runs once | The total exceeds a few minutes and one step dominates | [pipeline order](ci.md#pipeline-order) |
| Parallel jobs per step | The total exceeds a few minutes and the pnpm store is cached, so each job's install stays cheap | A small or medium repo: every job pays for install again | [pipeline order](ci.md#pipeline-order) |
| Sharded Vitest (`--shard=i/n --reporter=blob`, then `--merge-reports`) | The test step dominates and the files share the load: shards are made of files, not test cases | A few large files hold most tests; shards also cannot be combined with watch mode | [sharding](ci.md#sharding) |
| Affected-only on pull requests (`pnpm -F "...[origin/main]" run test`) | A pnpm workspace pull request; the checkout needs history (`fetch-depth: 0`, the default depth is 1) | main and release branches: run everything | [monorepos](ci.md#monorepos) |

## Test runner

| Options | Choose when | Avoid when | Link |
|---|---|---|---|
| Vitest | Tests need mocking helpers, projects, a Vite plugin pipeline or coverage with v8 or istanbul | The package has no other use for Vite: Vitest 5 requires `vite` as a peer dependency | [responsibilities](integration.md#responsibilities) |
| `node:test` (`node --test`) | Dependency-free tests for Node-only code; the module is stable in Node 24 and finds `*.test.ts` files unless `--no-strip-types` is set | You need coverage: Node's test coverage is experimental | [responsibilities](integration.md#responsibilities) |

## Sources

- https://nodejs.org/docs/latest-v24.x/api/typescript.html
- https://nodejs.org/docs/latest-v24.x/api/cli.html
- https://nodejs.org/docs/latest-v24.x/api/test.html
- https://devblogs.microsoft.com/typescript/announcing-typescript-7-0/
- https://www.typescriptlang.org/docs/handbook/project-references.html
- https://www.typescriptlang.org/tsconfig/
- https://oxc.rs/docs/guide/usage/linter/type-aware
- https://oxc.rs/docs/guide/usage/linter/migrate-from-eslint
- https://typescript-eslint.io/users/dependency-versions
- https://vite.dev/guide/features
- https://vite.dev/guide/build
- https://vitest.dev/config/
- https://vitest.dev/guide/testing-types
- https://vitest.dev/guide/improving-performance
- https://vitest.dev/guide/migration
- https://tsdown.dev/
- https://tsdown.dev/options/package-exports
- https://pnpm.io/package_json
- https://pnpm.io/continuous-integration
- https://pnpm.io/filtering
- https://github.com/pnpm/action-setup
- https://github.com/actions/setup-node
- https://github.com/actions/checkout

Verified against TypeScript 7.0.2, Vitest 5.0.5, Vite 8.3.5, tsdown 0.23.4, oxlint 1.90.0, oxlint-tsgolint 7.0.2005, Node.js 24.23.0 and pnpm 12.15.0 on 2026-12-03.
