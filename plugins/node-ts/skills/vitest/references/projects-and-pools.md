# Projects, pools and speed

Scope: `test.projects` (multiple configs in one run), worker pools, isolation, parallelism, sharding, and how to make suites faster.

Applies to: Vitest 5.0.5 (Vite >= 6.4, Node >= 22.12)

## Contents
- Projects
- Root-only options
- Pools
- Isolation and parallelism
- Sharding
- Speed checklist

## Projects

`workspace` / `vitest.workspace.ts` / `defineWorkspace` are gone (removed in 4.0) — use `test.projects` in the root config.

```ts
import { defineConfig } from 'vitest/config'

export default defineConfig({
  test: {
    projects: [
      'packages/*',                       // glob: each matched dir/config file is a project
      './e2e/vitest.config.ts',           // explicit config file
      {
        test: {                           // inline project
          name: 'unit',
          include: ['src/**/*.test.ts'],
          environment: 'node',
        },
      },
      {
        test: {
          name: { label: 'dom', color: 'magenta' },
          include: ['src/**/*.dom.test.ts'],
          environment: 'happy-dom',
          setupFiles: ['./test/dom-setup.ts'],
        },
      },
    ],
  },
})
```
- Inline projects **inherit the root config by default** (since 5.0, including Vite `plugins`/`resolve.alias`). `extends: false` opts out; `extends: './other.config.ts'` inherits another file.
- A referenced config that declares its own `projects` becomes a container of nested projects (since 5.0). Inline configs cannot declare `projects`.
- In package-level config files use `defineProject` (rejects root-only options at type level).
- Every project needs a unique `name` (defaults to package.json name or folder).
- Filter: `vitest --project unit` / `-p unit`, repeatable, wildcards `--project "pkg-*"`, negation `--project "!e2e"`.
- `sharedViteServer` (since 5.0, default `true`, root only): inline projects that don't change Vite-level options share one Vite server. A project gets its own server if it sets `plugins`, `resolve`, `alias`, `browser`, `css`, `deps.optimizer`, `deps.moduleDirectories`, `mode`, `root`, or a different `extends`.
- Order projects: `sequence: { groupOrder: 0 }` per project — lower groups run first; same group runs in parallel. Use to run integration after unit.
- Pool, `maxWorkers`, `isolate`, `environment`, timeouts, `setupFiles`, `globalSetup` can be set per project.

## Root-only options

Set these only in the root config (ignored or type errors in projects): `coverage`, `reporters`, `outputFile`, `shard`, `watch`, `update`, `cache`, `silent`, `testNamePattern`, `teardownTimeout`, `forceRerunTriggers`, `passWithNoTests`, `onConsoleLog`, `onStackTrace`, `dangerouslyIgnoreUnhandledErrors`, `slowTestThreshold`, `inspect`, `inspectBrk`, `ui`, `open`, `snapshotFormat`, `resolveSnapshotPath`, `watchTriggerPatterns`, `tagsFilter`, `sharedViteServer`, `uiBase`, and `sequence.sequencer` / `sequence.seed` / `sequence.shuffle.files` (projects may set `sequence.shuffle.tests`, `hooks`, `groupOrder`).

## Pools

| `pool` | Runs files in | Use when | Caveats |
|---|---|---|---|
| `forks` (default) | `child_process` | Safest; native addons, `process.chdir`, signals | slightly slower startup |
| `threads` | `worker_threads` | Faster for many small files | no `process.chdir`; some native modules (e.g. canvas, prisma, bcrypt) crash/segfault |
| `vmThreads` | VM contexts in threads | Very fast startup with DOM envs | `isolate` ignored; leaks memory → `vmMemoryLimit`; globals differ (`instanceof` across realms fails) |
| `vmForks` | VM contexts in forks | like vmThreads with process isolation | same VM caveats |

Since 4.0 there is no `poolOptions`, `maxThreads`, `maxForks`, `minWorkers`, `singleThread`, `singleFork`, `useAtomics`. Options are top-level:

```ts
test: {
  pool: 'threads',
  maxWorkers: '50%',        // number or percentage of available CPUs
  isolate: true,
  execArgv: ['--expose-gc'],
  vmMemoryLimit: '300Mb',   // vm pools only; recycle worker above limit
}
```
- Single worker, shared module graph (old `singleFork`): `maxWorkers: 1, isolate: false`.
- Env var: `VITEST_MAX_WORKERS`. Worker ids (`VITEST_POOL_ID`, `VITEST_WORKER_ID`) are 1-based since 5.0.
- `vmThreads`/`vmForks` reuse compiled code and support `require(esm)` (since 5.0).

## Isolation and parallelism

- `isolate: true` (default): each test file gets a fresh module graph/environment. `isolate: false` reuses it per worker — faster (often large win for barrel-heavy code) but module state and mocks leak between files. Only use if tests do not rely on module-level state; add `vi.resetModules()` in `beforeAll` of a setup file if needed.
- `fileParallelism: false` (CLI `--no-file-parallelism`) runs files one at a time (forces `maxWorkers: 1`). Use for suites sharing an external resource (one DB) or to debug.
- Tests inside a file run sequentially unless `concurrent`.
- Debugging: `--inspect-brk --no-file-parallelism` (inspect requires `fileParallelism: false`).

## Sharding

```sh
vitest run --shard=1/3 --reporter=blob
vitest run --shard=2/3 --reporter=blob
vitest run --shard=3/3 --reporter=blob
vitest --merge-reports            # reads .vitest/blob (since 5.0 path), prints combined report
vitest --merge-reports --coverage # merge coverage too (each shard must run with --coverage)
```
- Sharding splits **files**, not tests. Cannot be used with watch. Each shard is a separate machine/process.
- Custom splitting: `sequence.sequencer` class with `shard(files)` and `sort(files)` (extend `BaseSequencer` from `vitest/node`).
- Blob output dir default `.vitest/blob`; set `--reporter=blob --outputFile=.vitest/blob/blob-1.json` for custom names.

## Speed checklist

1. Measure: the default reporter prints a duration breakdown (environment/import/transform/setup/tests) since 5.0; enable `experimental.importDurations: { print: true }` to see slow imports; run `vitest doctor`.
2. Keep `fsModuleCache` on (default) for warm starts; `vitest --clearCache` if stale.
3. Narrow `include` and set `dir`; avoid scanning `dist`, fixtures, generated code.
4. Use `environment: 'node'` unless DOM is needed; prefer `happy-dom` over `jsdom` when compatible; consider `vmThreads` for many DOM test files.
5. Try `pool: 'threads'` and `isolate: false` for pure unit tests (verify no state leaks).
6. Avoid barrel imports in hot paths; mock heavy modules.
7. Replace real `setTimeout` waits with fake timers or `expect.poll`.
8. Split slow integration tests into their own project; run unit tests on every change and integration in CI.
9. `vitest related src/changed.ts` / `vitest --changed` to run only affected tests.
10. Heed printed performance hints (`experimental.diagnostics`).

## Sources
- https://vitest.dev/guide/projects
- https://vitest.dev/config/pool
- https://vitest.dev/guide/parallelism
- https://vitest.dev/guide/improving-performance
- https://vitest.dev/guide/migration
- https://vitest.dev/blog/vitest-5

Verified against Vitest 5.0.5 on 2026-12-02.
