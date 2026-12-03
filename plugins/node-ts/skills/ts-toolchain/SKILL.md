---
name: ts-toolchain
description: Hub for a TypeScript + Node.js 24 toolchain (pnpm 12, TypeScript 7 tsc, oxlint + oxlint-tsgolint, Vitest 5, Vite 8, tsdown). Use when setting up or auditing a TS/Node project's toolchain, choosing or upgrading tool versions, checking whether a project meets the minimum versions (check-versions script, engines, devEngines, @types/node), writing package.json scripts (lint, typecheck, test, build), building a CI pipeline (GitHub Actions, pnpm install --frozen-lockfile, oxlint --type-aware, tsc --noEmit, vitest reporters junit/github-actions, sharding, caching), explaining how vite, vitest, tsdown, oxlint and tsc fit together (Rolldown, Oxc, typescript-go), speeding up lint/typecheck/test/build, or deciding which tool-specific skill to use.
allowed-tools:
  - Bash(node ${CLAUDE_SKILL_DIR}/scripts/check-versions.mjs *)
---

# TypeScript + Node toolchain hub

Wire pnpm, Node 24, TypeScript 7, oxlint, Vitest, Vite and tsdown into one consistent project and CI pipeline, check versions, and route tool-specific work to the right skill.

Requires TypeScript >= 7.0.2, Vitest >= 5.0.5, Vite >= 8.3.5, tsdown >= 0.23.4, oxlint >= 1.90.0, oxlint-tsgolint >= 7.0.2005, Node.js >= 24.11.0, pnpm >= 12.0.0. Coverage ends at the same versions except Node 24.23.0 and pnpm 12.15.0; if the project is older, check `since` markers; if newer, verify against current docs.

## When to use

- Starting a new TS/Node package or workspace and choosing the tool set.
- Auditing an existing project: versions, scripts, `engines`/`devEngines`, missing peers.
- "Does this project meet the minimum versions?" / upgrading tools to the floor.
- Writing the `lint`/`typecheck`/`test`/`build` scripts or a CI workflow.
- Questions that span tools: what type-checks vs only transpiles, why Vitest needs Vite, TS 7 and tools needing the TS API.
- Making the whole pipeline faster.

Not for single-tool detail: route with the table below.

## Routing

| Task | Skill |
|---|---|
| tsconfig, type errors, `tsc` flags, TS coding standards, TS 7 migration | `typescript` |
| Lint rules, `.oxlintrc.json`, type-aware rules, ESLint migration | `oxlint` |
| Writing tests, mocking, `vitest.config.ts`, coverage, pools | `vitest` |
| App dev server, `vite.config.ts`, Vite plugins, env files | `vite` |
| Library/CLI bundling, `.d.ts` output, `exports`, publint/attw | `tsdown` |
| Node APIs, ESM/CJS, `node:test`, security, process lifecycle | `nodejs` |
| `pnpm-workspace.yaml`, catalogs, filters, `allowBuilds`, publishing | `pnpm` |
| Several of the above at once, versions, scripts, CI | `ts-toolchain` (this skill) |

## Workflow

1. **Check versions.** Run `node ${CLAUDE_SKILL_DIR}/scripts/check-versions.mjs [projectDir]` (default: cwd; add `--json` for machine output). It prints `tool | declared | installed | floor | status` (OK / BELOW / MISSING / NOT USED; ABOVE for `@types/node` newer than the Node major) and exits 1 if anything is BELOW. Interpret results and compatibility rules with [`references/version-matrix.md`](references/version-matrix.md).
2. **Design the wiring.** Read [`references/integration.md`](references/integration.md): who type-checks (only `tsc`), config files per tool, scripts, step order, ESM-only layout for a single package or a workspace. Start `package.json` from `assets/package.json`.
3. **Per-tool config.** Hand off to the routed skill for tsconfig, `.oxlintrc.json`, `vitest.config.ts`, `tsdown.config.ts`, `pnpm-workspace.yaml`.
4. **CI.** Read [`references/ci.md`](references/ci.md); start from `assets/github-actions-ci.yml`. Order: install (frozen) -> lint -> typecheck -> test -> build.
5. **Speed.** For slow steps read [`references/performance.md`](references/performance.md).
6. **Upgrading** a project: follow [`references/upgrading.md`](references/upgrading.md), then rerun the checker.
7. **Verify.** Run `pnpm run lint && pnpm run typecheck && pnpm run test && pnpm run build` (or the project's equivalents) and the checker; report actual results.

## Reference index

| File | Read when |
|---|---|
| [`references/version-matrix.md`](references/version-matrix.md) | Floor/ceiling table, what each major brings, peer/engine constraints, `engines`/`devEngines`/`@types/node` |
| [`references/integration.md`](references/integration.md) | How the tools relate, shared Rolldown/Oxc/typescript-go engines, scripts, order, project layout |
| [`references/ci.md`](references/ci.md) | Pipeline steps, frozen install, caching, Vitest reporters, sharding, monorepo CI, version gate |
| [`references/performance.md`](references/performance.md) | Slow lint/typecheck/test/build/install; memory-capped runners |
| [`references/upgrading.md`](references/upgrading.md) | Upgrading a project; upgrade order |
| [`references/decision-guides.md`](references/decision-guides.md) | Choosing between tools or settings: `node file.ts` or compile, the type-check gate, oxlint or ESLint, tsdown or Vite, where the Vitest config lives, import aliases, pinning Node and pnpm, CI setup and job layout, test runner |
| [`references/pitfalls.md`](references/pitfalls.md) | Reviewing or debugging the toolchain: type errors that slip through, peer and engine mismatches, `node file.ts` failures, CI reporter, shard and install failures, workspace and config mistakes |
| [`references/deprecations.md`](references/deprecations.md) | Replaced or changed tools and wiring: `tsgo` to `tsc`, no TypeScript API in 7.0, ESLint to oxlint, `tsup` to `tsdown`, `ts-node` and type stripping, Vitest 5 report paths |

## Assets

| File | What it is | How to use |
|---|---|---|
| `assets/package.json` | ESM-only package manifest: scripts, `engines`, `devEngines`, devDependencies at `^floor` | Copy, rename, adjust `exports`/`files`; drop tools you do not use (keep `vite` if you keep `vitest`) |
| `assets/github-actions-ci.yml` | Commented GitHub Actions workflow: checkout, pnpm + Node 24 with store cache, frozen install, type-aware oxlint, `tsc --noEmit`, Vitest with junit + github-actions reporters, tsdown, report upload | Copy to `.github/workflows/ci.yml`; swap `tsc --noEmit` for `tsc -b` with project references; re-check action majors |
| `scripts/check-versions.mjs` | Zero-dependency version checker (Node >= 24) | Run as in workflow step 1; copy into a repo to use as a CI gate; floors are in the `FLOORS` constant at the top |

`assets/package.json` explained (JSON, no comments allowed):

- `"type": "module"`, `exports` with `types` first, `.mjs`/`.d.mts` paths (tsdown's default output names on `platform: 'node'`); `files: ["dist"]`. Remove `"private": true` to publish.
- `scripts`: `lint` = `oxlint --type-aware --deny-warnings`; `typecheck` = `tsc --noEmit`; `test` = `vitest run`; `build` = `tsdown`; `check` runs all four in pipeline order.
- `engines.node` `>=24.11.0` (first Node 24 LTS; tsdown 0.23 needs it). `devEngines.runtime` same floor, `onFail: error`; `devEngines.packageManager` pnpm `^12.0.0`, `onFail: download` (pnpm fetches the matching version).
- `devDependencies` at `^floor`: `vite` is listed because Vitest 5 requires it as a peer; `@vitest/coverage-v8` must equal the `vitest` version; `@types/node` major stays at the Node major (24). In a pnpm workspace move the ranges into the `catalog` and use `"catalog:"`.

## Worked examples

**1. "Does this repo meet our toolchain minimums?"**
Expected: Run the checker on the repo root. Report each BELOW/MISSING row with the fix (e.g. `vitest 4.1.2 < 5.0.5`: bump `vitest` and `@vitest/coverage-v8` together to `^5.0.5`, ensure `vite@^8.3.5`, then apply the `vitest` skill's migration items). Mention "declared range allows < floor" notes and the exit code.

**2. "Set up lint, typecheck, test and build for a new Node 24 TypeScript library, plus CI."**
Expected: Copy `assets/package.json` and `assets/github-actions-ci.yml`; create tsconfig (via `typescript`), `.oxlintrc.json` (via `oxlint`), `vitest.config.ts` (via `vitest`), `tsdown.config.ts` (via `tsdown`, `isolatedDeclarations` for oxc dts), `pnpm-workspace.yaml` (via `pnpm`). Explain that only `tsc` type-checks. Run `pnpm run check`.

**3. "CI is slow: 9 minutes for lint, typecheck and tests."**
Expected: Read step timings; apply [`references/performance.md`](references/performance.md): drop ESLint for oxlint, TS 7 `tsc` with `incremental`, tight `include`, Vitest `threads`/`isolate: false` where safe, shard tests with blob + `--merge-reports`, cache the pnpm store (not `node_modules`), affected-only runs on PRs.
