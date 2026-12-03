---
name: pnpm
description: 'Configure and use pnpm 12 for Node/TypeScript projects and monorepos. Use when editing pnpm-workspace.yaml (packages, catalog/catalogs, catalogMode, overrides, allowBuilds, patchedDependencies, minimumReleaseAge, trustPolicy, nodeLinker, settings moved out of .npmrc), setting up monorepo workspaces with the workspace: or catalog: protocol, filtering (--filter, pkg..., ...pkg, ^..., [origin/main]) and recursive runs (pnpm -r run, exec, dlx, pnx), overriding or patching dependencies (pnpm patch / patch-commit), allowing or blocking dependency build scripts (approve-builds, ERR_PNPM_IGNORED_BUILDS), fixing peer dependency issues or hoisting, pinning pnpm via devEngines.packageManager or packageManager, pnpm CI install (--frozen-lockfile, pnpm ci, store caching, GitHub Actions, Docker with pnpm fetch / pnpm deploy), publishing with workspace:/catalog: replaced, or migrating from pnpm 10/11 (onlyBuiltDependencies, pnpm field in package.json).'
---

# pnpm

Produce correct pnpm 12 configuration, commands and CI steps for Node/TypeScript repos and monorepos.

Requires pnpm >= 12.0.0. Coverage ends at 12.15.0; if the project is older, check `since` markers; if newer, verify against current docs.

pnpm 12 is a native (Rust) CLI. Settings are camelCase keys in `pnpm-workspace.yaml`; only auth, registry, TLS, proxy and local-address settings are still read from `.npmrc`.

## When to use

- Creating or editing `pnpm-workspace.yaml`, or moving settings out of `.npmrc` / the `package.json` `pnpm` field.
- Monorepo layout: `packages` globs, `workspace:` ranges, catalogs.
- Selecting projects with `--filter`, running scripts recursively, `exec`, `dlx`/`pnx`.
- Forcing versions (`overrides`), fixing broken packages (`packageExtensions`, `pnpm patch`).
- Approving dependency build scripts (`allowBuilds`), peer warnings, hoisting / `nodeLinker`.
- Supply-chain settings (`minimumReleaseAge`, `trustPolicy`, `blockExoticSubdeps`).
- CI installs, caching, Docker, `pnpm deploy`, `pnpm publish`.
- Explaining an `ERR_PNPM_*` error.

Not for: tsconfig (`typescript` skill), test config (`vitest`), bundling (`vite`, `tsdown`), lint (`oxlint`), Node runtime APIs (`nodejs`), cross-tool setup (`ts-toolchain`).

## Workflow

1. Check the version: `pnpm -v`, and `devEngines.packageManager` / `packageManager` in the root `package.json`. If the pin is below a feature's `since` marker, do not use that feature.
2. Locate config: root `pnpm-workspace.yaml` (create one even for single-package repos). Read [`references/workspace-and-catalogs.md`](references/workspace-and-catalogs.md) for where each setting lives, `packages`, `workspace:` and catalogs. Start new files from `assets/pnpm-workspace.yaml`.
3. Changing what gets installed (overrides, patches, build approval, peers, hoisting, injected packages): read [`references/dependency-control.md`](references/dependency-control.md).
4. Selecting projects or running scripts: read [`references/filtering-and-scripts.md`](references/filtering-and-scripts.md).
5. Release-age, trust policy, registries, credentials, audit: read [`references/security-settings.md`](references/security-settings.md).
6. CI, lockfile modes, pinning pnpm/Node, Docker, deploy, publish: read [`references/ci.md`](references/ci.md).
7. Before writing any setting or flag from memory or an old tutorial, check [`references/deprecations.md`](references/deprecations.md) (pnpm 10 names like `onlyBuiltDependencies` are ignored now).
8. On an error or surprising behaviour, read [`references/pitfalls.md`](references/pitfalls.md).
9. Verify: `pnpm config list` (prints effective settings; unknown keys are reported with "did you mean"), then `pnpm install` and commit `pnpm-lock.yaml`. In CI: `pnpm install --frozen-lockfile`.

## Rules

- Never put pnpm settings in `.npmrc` or `package.json#pnpm`; never put tokens in `pnpm-workspace.yaml`.
- Never invent keys: with a satisfied pnpm pin an unknown key fails every command.
- Use `workspace:^` (or `workspace:*`) for internal deps and `catalog:` for shared versions; publish with `pnpm publish` so both get replaced.
- Approve builds per package in `allowBuilds`; do not suggest `dangerouslyAllowAllBuilds`.
- Keep `minimumReleaseAge`, `blockExoticSubdeps` and `strictDepBuilds` on; use exclude lists rather than disabling.
- Prefer declaring a missing dependency (or `packageExtensions`) over `shamefullyHoist`/`publicHoistPattern`.
- Mark 12.x-only features with their version when recommending them.

## Reference index

| File | Read when |
|---|---|
| [`references/workspace-and-catalogs.md`](references/workspace-and-catalogs.md) | Settings locations, `pnpm-workspace.yaml` basics, `packages`, `workspace:` protocol and publish rewrite, workspace settings, `catalog`/`catalogs`/`catalogMode`/`catalogPrune`, `packageConfigs`, `include`, `configDependencies` |
| [`references/dependency-control.md`](references/dependency-control.md) | `overrides` syntax, `packageExtensions`, `pnpm patch`/`patch-commit`/`patchedDependencies`, `allowBuilds`/`approve-builds`/`permissions`, peers and `peerDependencyRules`, optional/platform deps, `nodeLinker`/hoisting, injected deps, dedupe |
| [`references/filtering-and-scripts.md`](references/filtering-and-scripts.md) | `--filter` selector syntax, `-r` flags, `pnpm run`/`exec`/`dlx`/`pnx`/`create`/`with`, `verifyDepsBeforeRun`, task concurrency and pipelines |
| [`references/security-settings.md`](references/security-settings.md) | `minimumReleaseAge*`, `trustPolicy*`, `blockExoticSubdeps`, lockfile verification, `trustLockfile`, `registries`, credentials, audit/sbom |
| [`references/ci.md`](references/ci.md) | `devEngines`/`packageManager`/`pmOnFail`, lockfile flags, `pnpm ci`, GitHub Actions, caching, Docker `pnpm fetch`, `pnpm deploy`, publishing |
| [`references/pitfalls.md`](references/pitfalls.md) | An `ERR_PNPM_*` code or unexpected behaviour -> cause -> fix |
| [`references/deprecations.md`](references/deprecations.md) | Removed/renamed settings, flags and commands up to 12.15, and changed defaults |
| [`references/decision-guides.md`](references/decision-guides.md) | Choosing between options: where a setting lives, catalog vs per-project range and `catalogMode`, `workspace:` forms, `overrides` vs `packageExtensions` vs patch, declaring vs hoisting, build approval, release-age and trust gates, `--filter` selectors, `-r` vs `--parallel` vs `pnpm pipeline`, `run` vs `exec` vs `dlx`, pinning pnpm, CI install command, Docker, publish vs pack vs deploy |

## Assets

| File | What it is | How to use |
|---|---|---|
| `assets/pnpm-workspace.yaml` | Commented template: packages, catalogs, `allowBuilds`, supply-chain policy, overrides, patches, peers, layout, workspace linking. Validated with `pnpm config list` on 12.15 (no unknown keys). | Copy to repo root; delete sections not needed; replace example packages/versions; run `pnpm config list` and `pnpm install`. |

## Worked examples

**1. "Set up a pnpm monorepo with apps/ and packages/, shared TypeScript and Vitest versions."**
Expected: Root `package.json` with `"private": true`, `devEngines.packageManager` `{ "name": "pnpm", "version": "^12.15.0", "onFail": "download" }`; `pnpm-workspace.yaml` with `packages: ["apps/*", "packages/*"]` and `catalog: { typescript: ..., vitest: ... }`; each project uses `"typescript": "catalog:"`; internal deps `"@acme/core": "workspace:^"`; root tools via `pnpm add -D -w`; commit `pnpm-lock.yaml`.

**2. "CI fails: `ERR_PNPM_IGNORED_BUILDS` for esbuild and core-js after upgrading from pnpm 10; we had `onlyBuiltDependencies: [esbuild]`."**
Expected: `onlyBuiltDependencies` is removed; replace with `allowBuilds: { esbuild: true, core-js: false }` in `pnpm-workspace.yaml` (or run `pnpm approve-builds esbuild !core-js`), then `pnpm install` and commit. Keep `strictDepBuilds` on.

**3. "Only test packages affected by this PR and build what they need."**
Expected: `pnpm -F "...[origin/main]..." run build` (changed projects, their dependents and their dependencies, topological order), then `pnpm -F "...[origin/main]" run test` (changed + dependents). In GitHub Actions use `actions/checkout` with `fetch-depth: 0` so the base ref exists.
