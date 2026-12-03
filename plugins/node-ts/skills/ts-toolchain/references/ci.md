# CI pipelines

Scope: the lint/typecheck/test/build pipeline for a TS + Node 24 + pnpm project: step order, install and caching, reporters, sharding, monorepo variants. Template: `assets/github-actions-ci.yml`.

Applies to: TypeScript 7.0, Node.js 24, pnpm 12, oxlint 1.x with oxlint-tsgolint 7.x, Vitest 5, Vite 8, tsdown 0.23

## Contents

- [Pipeline order](#pipeline-order)
- [Install](#install)
- [Steps and flags](#steps-and-flags)
- [Test reporters](#test-reporters)
- [Sharding](#sharding)
- [Monorepos](#monorepos)
- [Version gate](#version-gate)
- [Checklist](#checklist)
- [Sources](#sources)

## Pipeline order

`checkout -> setup pnpm + Node 24 -> pnpm install --frozen-lockfile -> lint -> typecheck -> test -> build -> upload reports`

- One job is simplest and fastest for small/medium repos (install once).
- Split into parallel jobs (lint, typecheck, test shards, build) only when the total exceeds a few minutes; each job pays for install, so cache the store.
- Fail fast: lint before typecheck before tests. Keep build last; a release/publish job `needs:` the CI job.

## Install

| Item | Recommendation |
|---|---|
| Lockfile | `pnpm install --frozen-lockfile` (fails on drift; pnpm also defaults to frozen when it detects CI). `pnpm ci` = clean + frozen install. |
| pnpm + Node on GitHub | `pnpm/setup@v3` with `runtime: node@24`, `cache: true`, `install: false` (then run the frozen install yourself). It reads the pnpm version from `devEngines.packageManager`/`packageManager`. |
| Alternative | Install pnpm first, then `actions/setup-node@v7` with `node-version: 24` and `cache: pnpm` (setup-node needs pnpm already on PATH). |
| Other CI | `npm i -g pnpm@12` or the official install script; Node 24 image (`node:24` / `node:24-slim`). |
| Cache | Store only (`pnpm store path`), keyed on OS + `pnpm-lock.yaml` hash. Never cache `node_modules`. |
| Build scripts | Dependency builds must be approved in `allowBuilds` (pnpm 12) or install fails with `ERR_PNPM_IGNORED_BUILDS`. See the `pnpm` skill. |

## Steps and flags

| Step | Command | Why |
|---|---|---|
| Lint | `pnpm exec oxlint --type-aware --deny-warnings` | Type-aware rules need `oxlint-tsgolint` installed. Output format `github` (annotations) is auto-selected in GitHub Actions; `-f sarif` for code scanning, `-f junit` for dashboards. |
| Typecheck | `pnpm exec tsc --noEmit` or `pnpm exec tsc -b` | `-b` for project references (emits declarations into referenced outDirs). Small runner: `--checkers 2`. |
| Test | `pnpm exec vitest run --coverage ...reporters` | `run` disables watch. Coverage thresholds in `vitest.config.ts` fail the step. |
| Build | `pnpm exec tsdown` (libraries) / `pnpm exec vite build` (apps) | tsdown can run `publint`/`attw` checks as part of the build. |
| Package check | `pnpm pack --dry-run` (optional) | Confirms every `exports`/`bin` path ships. |

Use `pnpm exec <bin>` (or `pnpm run <script>`) so the project-local binary runs, never a global one.

## Test reporters

```bash
vitest run --coverage \
  --reporter=default --reporter=junit --reporter=github-actions \
  --outputFile.junit=reports/junit.xml
```

| Reporter | Purpose |
|---|---|
| `default` | Console output. Must be listed when any `--reporter` is given (setting reporters replaces the defaults). |
| `junit` | JUnit XML for test-result UIs; default file `.vitest/junit/output.xml` (5.0) unless `--outputFile.junit` is set. |
| `github-actions` | Failure annotations + job summary. Auto-added when `GITHUB_ACTIONS=true` **and** no reporters are configured; listing reporters explicitly drops it, so add it back. |
| `blob` | Per-shard results for `--merge-reports`. |
| `json` | Machine-readable results (`--outputFile.json=...`). |

Config alternative (root config only):

```ts
reporters: process.env.CI ? ['default', ['junit', { outputFile: 'reports/junit.xml' }], 'github-actions'] : ['default'],
```

Upload `reports/` and `coverage/` with `actions/upload-artifact@v7` under `if: ${{ !cancelled() }}` so failures still upload.

## Sharding

```yaml
strategy:
  matrix: { shard: [1, 2, 3] }
steps:
  # ...setup + frozen install...
  - run: pnpm exec vitest run --shard=${{ matrix.shard }}/3 --reporter=blob --coverage
  - uses: actions/upload-artifact@v7
    with: { name: blob-${{ matrix.shard }}, path: .vitest/blob, include-hidden-files: true }
# merge job (needs: test):
  - uses: actions/download-artifact@v8   # current major at the time of writing; recheck
    with: { pattern: blob-*, path: .vitest/blob, merge-multiple: true }
  - run: pnpm exec vitest --merge-reports --reporter=default --reporter=junit --reporter=github-actions --outputFile.junit=reports/junit.xml --coverage
```

- Shards split test files, not tests; shard only when the suite takes minutes.
- Lint, typecheck and build run once, not per shard.
- `include-hidden-files: true` is needed because `.vitest/` is a dot-directory.

## Monorepos

| Need | Command |
|---|---|
| All packages, dependency order | `pnpm -r run build` / `pnpm -r run test` |
| Independent scripts in parallel | `pnpm -r --parallel run lint` (lint usually runs once from the root instead) |
| Affected only (PRs) | `pnpm -F "...[origin/main]" run test`; build with `pnpm -F "...[origin/main]..." run build`. Needs `fetch-depth: 0` on checkout. |
| Type-aware lint / tsc need sibling `.d.ts` | Build dependencies first, or use `tsc -b` references, or source-condition exports. |
| One Vitest run for all packages | Root `vitest.config.ts` with `test.projects`; one coverage report. |

## Version gate

Add a first step that fails if the toolchain is below the floor (Node >= 24.11 runner, bundled script copied into the repo, e.g. `scripts/check-versions.mjs`):

```yaml
- run: node scripts/check-versions.mjs
```

It exits 1 on any `BELOW`; `--json` for machine output.

## Checklist

- [ ] Frozen lockfile install; store cached, `node_modules` not cached.
- [ ] Node 24 from `devEngines.runtime` / explicit `node@24`; pnpm version from `devEngines.packageManager`.
- [ ] `oxlint --deny-warnings` (type-aware) -> `tsc` -> `vitest run` -> build.
- [ ] Reporters: `default` + `junit` file + `github-actions`; reports uploaded on failure.
- [ ] `permissions: contents: read`; `concurrency` cancels superseded runs.
- [ ] Action majors checked on their release pages; SHA-pinned if policy requires.

## Sources
- https://github.com/pnpm/setup
- https://github.com/actions/setup-node
- https://github.com/actions/checkout
- https://github.com/actions/upload-artifact
- https://github.com/actions/download-artifact
- https://pnpm.io/continuous-integration
- https://vitest.dev/guide/reporters
- https://vitest.dev/guide/improving-performance
- https://oxc.rs/docs/guide/usage/linter/ci.html

Verified against Vitest 5.0.5, oxlint 1.90.0, TypeScript 7.0.2, tsdown 0.23.4 and pnpm 12.15.0 on 2026-12-02.
