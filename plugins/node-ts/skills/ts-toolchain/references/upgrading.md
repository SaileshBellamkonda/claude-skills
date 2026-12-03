# Upgrading a project

Scope: upgrading a project to the version floor, and the order to upgrade the tools in.

Applies to: TypeScript 7.0, Node.js 24, pnpm 12, oxlint 1.x with oxlint-tsgolint 7.x, Vitest 5, Vite 8, tsdown 0.23

## Contents

- [Project upgrade](#project-upgrade)
- [Order of upgrades](#order-of-upgrades)
- [Sources](#sources)

## Project upgrade

1. Run the version checker (SKILL.md, workflow step 1) to list what is below the floor.
2. Update ranges in one place: the pnpm `catalog` (workspaces) or root `devDependencies`. Use `^<floor>`.
3. `pnpm update <pkgs>` (or edit and `pnpm install`), commit `pnpm-lock.yaml`.
4. Apply each tool's migration items (its skill's `deprecations.md`): tsconfig options removed in TS 7, Vite `rollupOptions` -> `rolldownOptions`, tsdown 0.23 renames, pnpm settings out of `.npmrc`, Vitest removed options.
5. Run the full pipeline: lint -> typecheck -> test -> build. Fix in that order.
6. Rerun the checker; expect exit 0.

## Order of upgrades

| Step | Packages (same commit) | Reason |
|---|---|---|
| 1 | Node runtime, `@types/node` (same major), `engines`/`devEngines` | Other tools' engine ranges depend on it |
| 2 | pnpm (`devEngines.packageManager`) | Install behaviour and lockfile format |
| 3 | `typescript`, `oxlint-tsgolint` (its `7.0.x` tracks TS `7.0.x`), `oxlint` | tsconfig must stay valid for both `tsc` and tsgolint |
| 4 | `vite` | Vitest peer |
| 5 | `vitest` + `@vitest/coverage-v8` (identical versions) | Exact peer |
| 6 | `tsdown` | Peers `typescript`; dts generator depends on TS major |

## Sources
- https://github.com/microsoft/TypeScript/releases
- https://devblogs.microsoft.com/typescript/
- https://github.com/vitest-dev/vitest/releases
- https://github.com/vitejs/vite/blob/main/packages/vite/CHANGELOG.md
- https://github.com/rolldown/tsdown/releases
- https://github.com/oxc-project/oxc/releases
- https://github.com/oxc-project/tsgolint/releases
- https://github.com/nodejs/node/blob/main/doc/changelogs/CHANGELOG_V24.md
- https://github.com/pnpm/pnpm/releases

Verified against TypeScript 7.0.2, Vitest 5.0.5, Vite 8.3.5, tsdown 0.23.4, oxlint 1.90.0, oxlint-tsgolint 7.0.2005, Node.js 24.23.0 and pnpm 12.15.0 on 2026-12-02.
