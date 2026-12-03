# Cross-tool performance

Scope: making install, lint, typecheck, test and build fast together, locally and in CI. Tool-specific tuning lives in each tool's skill.

Applies to: TypeScript 7.0, Node.js 24, pnpm 12, oxlint 1.x with oxlint-tsgolint 7.x, Vitest 5, Vite 8, tsdown 0.23

## Contents

- [Where time goes](#where-time-goes)
- [TypeScript 7 (tsc)](#typescript-7-tsc)
- [oxlint](#oxlint)
- [Vitest](#vitest)
- [tsdown / Rolldown](#tsdown--rolldown)
- [pnpm](#pnpm)
- [Memory-capped runners](#memory-capped-runners)
- [Sources](#sources)

## Where time goes

Measure before tuning: time each step (`time pnpm run lint`, etc.) or read the CI step durations. Typical order on a mid-size repo, slowest first: tests > install (cold) > typecheck > build > lint.

## TypeScript 7 (tsc)

| Lever | How | Note |
|---|---|---|
| Native compiler | TS 7 `tsc` is the Go port; Microsoft's published benchmarks show roughly an order of magnitude faster checks than 5.x/6.x | Nothing to configure; drop `tsgo` preview scripts |
| Parallel checking | `--checkers <n>` (default 4) per project; `--builders <n>` projects at once under `-b` | Checkers x builders = threads; lower on small runners (`--checkers 2 --builders 1`) |
| Incremental | `"incremental": true` (works with `--noEmit`; writes `.tsbuildinfo`) or `composite` + `tsc -b` | Cache `*.tsbuildinfo` in CI keyed on lockfile + tsconfig hashes if checks are slow; git-ignore it |
| Smaller programs | Tight `include`, `"types": ["node"]` (TS 7 default `[]`), `skipLibCheck: true` | Wide `include` slows both `tsc` and type-aware lint |
| Debug | `--extendedDiagnostics`, `--singleThreaded` to compare | See the `typescript` skill |

## oxlint

| Lever | How |
|---|---|
| Replace ESLint | oxlint is a native Rust linter; the oxc project reports 50-100x faster than ESLint. Migrate with `@oxlint/migrate` (see the `oxlint` skill); drop typescript-eslint, which also needs the TS JS API that TS 7 lacks. |
| Type-aware cost | `--type-aware` builds TS programs via tsgolint (TS 7 Go). Still fast, but it scales with program size: keep tsconfig `include` tight. |
| Parallelism | Multi-threaded by default; `--threads <n>` to cap on shared runners. |
| Scope | `ignorePatterns` for `dist`, `coverage`, generated code; check with `oxlint --debug=files`. |

## Vitest

| Lever | How | Trade-off |
|---|---|---|
| Pool | `pool: 'forks'` (default, safest); `'threads'` faster for many small files | threads: no `process.chdir`, some native addons crash |
| Isolation | `isolate: false` reuses the module graph per worker | Module state and mocks leak between files; only for pure unit tests |
| Workers | `maxWorkers: '50%'` or a number; `--maxWorkers` on CLI | Too many workers on a 2-4 core runner thrashes; cap memory-heavy suites |
| Environment | `environment: 'node'` unless DOM needed; `happy-dom` over `jsdom` | - |
| Split suites | `test.projects` (unit vs integration) and run them as separate CI jobs | - |
| Sharding | `vitest run --shard=i/n --reporter=blob`, then `vitest --merge-reports` | Splits by file; many small files balance better |
| Changed only | `vitest run --changed=origin/main` locally / on PRs | Still run the full suite on main |
| Diagnose | Default reporter prints the duration breakdown; `vitest --clearCache` if the cache is stale | See the `vitest` skill |

Coverage (`--coverage`) with v8 adds modest overhead; run it in CI, not in watch mode.

## tsdown / Rolldown

| Lever | How |
|---|---|
| Bundler | Rolldown (Rust) with Oxc transforms; no esbuild/Rollup/Babel layer |
| Declarations | `isolatedDeclarations: true` -> `oxc` dts generator (fastest, no type check). Without it and with TS 7 installed, tsdown uses the experimental `tsgo` generator. Keep `tsc --noEmit` for checking either way. |
| Externals | Leave dependencies external (default for `dependencies`/`peerDependencies`) so they are not re-bundled |
| Workspace | Build changed projects, their dependents and dependencies: `pnpm -F "...[origin/main]..." run build` |

Vite apps get the same Rolldown/Oxc speed for `vite build`; see the `vite` skill for dev-server cold start.

## pnpm

| Lever | How |
|---|---|
| Content-addressed store | Packages are hard-linked from one store; warm installs mostly link |
| CI store cache | `pnpm/setup` with `cache: true`, or `actions/setup-node` with `cache: pnpm`; key on `pnpm-lock.yaml` + OS. Measure: a cache restore is not always faster than a download |
| Never cache `node_modules` | Restore the store, then `pnpm install --frozen-lockfile` |
| Docker | `pnpm fetch` from the lockfile in an early layer, then `pnpm install --offline --frozen-lockfile` |
| Repeat installs | `optimisticRepeatInstall` (default) makes a no-op install near-instant |
| Prune | `pnpm store prune` before saving a cache |

## Memory-capped runners

Native tools run in parallel by default; on small containers combine: `tsc --checkers 2`, `oxlint --threads 2`, `vitest --maxWorkers=2`, and do not run lint, typecheck and tests concurrently in one job.

## Sources
- https://devblogs.microsoft.com/typescript/
- https://oxc.rs/docs/guide/usage/linter
- https://vitest.dev/guide/improving-performance
- https://vitest.dev/guide/parallelism
- https://tsdown.dev/options/dts
- https://pnpm.io/continuous-integration
- https://pnpm.io/motivation

Verified against TypeScript 7.0.2, Vitest 5.0.5, tsdown 0.23.4, oxlint 1.90.0 and pnpm 12.15.0 on 2026-12-02.
