# Vitest configuration

Scope: `vitest.config.ts` / `vite.config.ts` `test` block — file discovery, environment, setup, timeouts, mock hygiene, caching, tags. Pools/projects are in `projects-and-pools.md`, coverage in `coverage.md`.

Applies to: Vitest 5.0.5 (Vite >= 6.4, Node >= 22.12)

## Contents
- Config file and helpers
- Defaults that matter
- Discovery
- Environment and globals
- Setup files and provide/inject
- Timeouts, retries, bail
- Mock hygiene options
- Sequencing
- Caching and performance
- Tags
- Misc options
- CLI overrides

## Config file and helpers

```ts
// vitest.config.ts
import { defineConfig, configDefaults } from 'vitest/config'

export default defineConfig({
  test: {
    include: ['src/**/*.test.ts'],
    exclude: [...configDefaults.exclude, 'src/**/fixtures/**'],
  },
})
```

- Lookup order: `vitest.config.*` beats `vite.config.*` (both in the root). Since 5.0 parent directories are **not** searched; pass `--config <path>` (`-c`) otherwise.
- `vitest.config.ts` replaces `vite.config.ts` entirely; to reuse Vite plugins/aliases use `mergeConfig(viteConfig, defineConfig({ test: {...} }))`.
- Exports from `vitest/config`: `defineConfig`, `defineProject`, `mergeConfig`, `configDefaults`, `coverageConfigDefaults`, `defaultInclude`, `defaultExclude`.
- Add types for the `test` key in `vite.config.ts`: import `defineConfig` from `vitest/config` instead of `vite`.
- `configLoader: 'bundle' | 'runner' | 'native'` (CLI `--configLoader`) controls how the config file is loaded.

## Defaults that matter

| Option | Default | Note |
|---|---|---|
| `include` | `['**/*.{test,spec}.?(c|m)[jt]s?(x)']` | |
| `exclude` | `['**/node_modules/**', '**/.git/**']` | Since 4.0 `dist`, `cypress` etc. are no longer excluded — set `dir` or extend `exclude` |
| `environment` | `'node'` | |
| `pool` | `'forks'` | |
| `isolate` | `true` | |
| `globals` | `false` | |
| `testTimeout` / `hookTimeout` / `teardownTimeout` | 5000 / 10000 / 10000 ms | |
| `clearMocks` | **`true`** (since 5.0) | call history reset before each test |
| `mockReset` / `restoreMocks` / `unstubGlobals` / `unstubEnvs` | `false` | |
| `watch` | `!process.env.CI && process.stdin.isTTY && !isAgent` | `vitest run` always disables |
| `allowOnly` | `!process.env.CI` | `.only` fails on CI |
| `reporters` | `['default']` (+ `'github-actions'` on GitHub Actions) | `agent` reporter auto-selected for AI agents |
| `maxConcurrency` | 5 | for `test.concurrent` |
| `slowTestThreshold` | 300 ms | |
| `fsModuleCache` | `true` | |
| `taskTitleValueFormatTruncate` | 40 | `test.each`/`for` title values |

## Discovery

| Option | Purpose |
|---|---|
| `include`, `exclude` | Globs (tinyglobby) relative to `root`/`dir` |
| `dir` | Base directory to scan (default `root`) |
| `includeSource` | In-source tests: files that contain `if (import.meta.vitest) {...}` |
| `root` | Project root (default `process.cwd()`) |
| `passWithNoTests` | Exit 0 when nothing matches |

In-source testing:
```ts
// src/sum.ts
export const sum = (a: number, b: number) => a + b
if (import.meta.vitest) {
  const { it, expect } = import.meta.vitest
  it('adds', () => expect(sum(1, 2)).toBe(3))
}
```
Config: `includeSource: ['src/**/*.ts']`, plus `define: { 'import.meta.vitest': 'undefined' }` in the production build. Types: `"types": ["vitest/importMeta"]` in tsconfig.

## Environment and globals

- `environment`: `'node' | 'jsdom' | 'happy-dom' | 'edge-runtime'` or a custom `vitest-environment-<name>` package. Install `jsdom` / `happy-dom` yourself.
- Per-file override with a docblock at the top of the file: `// @vitest-environment jsdom`.
- `environmentOptions: { jsdom: {...}, happyDOM: {...} }`.
- Since 5.0, DOM environments propagate global assignments to the underlying `window`.
- `globals: true` exposes `describe/it/expect/vi/...` without imports; add `"types": ["vitest/globals"]` to tsconfig. Prefer explicit imports.
- `injectCjsGlobals` (since 5.0, default `true`): set `false` to stop injecting `module`, `exports`, `require`, `__filename`, `__dirname` into ESM (matches real Node behaviour).
- `env: { TZ: 'UTC' }` assigns `process.env` before tests. `mode` overrides Vite mode (default `'test'`).
- `alias` merges into `resolve.alias`.
- `server.deps.inline: ['pkg']` / `server.deps.external` / `server.deps.fallbackCJS` — transform or externalize dependencies (fixes ESM-only packages shipped as `.js` that Node cannot load).
- `deps.optimizer.client | ssr` (`{ enabled, include }`), `deps.interopDefault` (default `true`), `deps.moduleDirectories` (default `['node_modules']`).
- `css: boolean | { include, exclude, modules: { classNameStrategy } }` — CSS is not processed by default.

## Setup files and provide/inject

- `setupFiles: ['./test/setup.ts']` — runs **in every test file's context** before it (register matchers, `afterEach` cleanup, polyfills). `sequence.setupFiles: 'list' | 'parallel'`.
- `globalSetup: ['./test/global-setup.ts']` — runs **once in the main process** (start DB/containers). Export `setup`/`teardown` or a default function returning teardown. Cannot share variables with tests except via `provide`:

```ts
// test/global-setup.ts
import type { TestProject } from 'vitest/node'
export default async function setup(project: TestProject) {
  const url = await startDb()
  project.provide('dbUrl', url)
  return async () => stopDb()
}
declare module 'vitest' {
  export interface ProvidedContext { dbUrl: string }
}
// in a test
import { inject } from 'vitest'
const url = inject('dbUrl')
```
- Static values: `provide: { apiBase: 'http://localhost' }` in config.

## Timeouts, retries, bail

| Option | Notes |
|---|---|
| `testTimeout`, `hookTimeout`, `teardownTimeout` | ms. Per test: `test(name, { timeout }, fn)` or last numeric arg |
| `retry` | number or `{ count, delay, condition: RegExp }` (object since 4.1). Function `condition` only in test files |
| `repeats` | run each test N extra times regardless of result (CLI `--repeats`, since 5.0) — flaky hunting |
| `bail` | stop after N failures |
| `expect.requireAssertions` | fail tests with no `expect` calls |
| `expect.poll: { timeout: 1000, interval: 50 }` | defaults for `expect.poll` |

## Mock hygiene options

| Option | Effect before each test |
|---|---|
| `clearMocks` (default `true`) | `mockClear()` on all mocks — clears `.mock.calls/results` |
| `mockReset` | `mockReset()` — also resets implementation to the original passed to `vi.fn(impl)` |
| `restoreMocks` | `mockRestore()` — restores `vi.spyOn` originals |
| `unstubGlobals` / `unstubEnvs` | undo `vi.stubGlobal` / `vi.stubEnv` |

Recommended: `restoreMocks: true, unstubGlobals: true, unstubEnvs: true` (keep `clearMocks` default).

## Sequencing

`sequence: { shuffle: boolean | { files, tests }, seed, concurrent, hooks: 'stack' | 'list' | 'parallel', setupFiles, groupOrder, sequencer }`.
- `hooks: 'stack'` (default) runs `after*` hooks in reverse.
- `shuffle` + fixed `seed` reproduces order-dependent failures (`--sequence.shuffle --sequence.seed=123`).
- `groupOrder` orders projects (see projects doc).

## Caching and performance

- `cache` (default on) stores timings to run failed/slow files first; directory is Vite `cacheDir`. `cache.dir` is deprecated.
- `fsModuleCache` (since 5.0 stable, default `true`) persists transformed modules; `fsModuleCachePath` (default `node_modules/.vitest-cache`). Clear with `vitest --clearCache`.
- `experimental.diagnostics` (default on) prints performance hints; `experimental.importDurations: { print: true | 'on-warn', limit, failOnDanger, thresholds: { warn, danger } }`.
- `detectAsyncLeaks` (since 4.1, CLI `--detect-async-leaks`) reports leaked timers/handles; debugging only (overhead).
- `vitest doctor` (since 5.0) runs the suite with alternative configs and recommends faster ones.

## Tags

Since 4.1.
```ts
test: {
  tags: [
    { name: 'db', description: 'needs a database', timeout: 60_000 },
    { name: 'flaky', retry: 3 },
  ],
  strictTags: true, // default: unknown tag throws
}
```
Test: `test('migrates', { tags: ['db'] }, fn)`. Filter: `vitest --tags-filter="db && !flaky"` (`and/&&`, `or/||`, `not/!`, `*`, parentheses). `vitest --list-tags`.

## Misc options

- `onConsoleLog(log, type, entity)` return `false` to drop a log; `silent: true | 'passed-only'`; `disableConsoleIntercept`; `printConsoleTrace`.
- `onUnhandledError(err)` return `false` to ignore; `dangerouslyIgnoreUnhandledErrors` (avoid).
- `onStackTrace(error, frame)` filter frames.
- `snapshotFormat`, `snapshotSerializers`, `resolveSnapshotPath`, `expandSnapshotDiff`, `update: true | 'new' | 'all' | 'none'`.
- `fakeTimers: { toFake, toNotFake, loopLimit, shouldAdvanceTime, advanceTimeDelta, now, shouldClearNativeTimers }`.
- `chaiConfig: { truncateThreshold, includeStack, showDiff }`.
- `includeTaskLocation`, `attachmentsDir` (default `.vitest/attachments`), `logHeapUsage`, `hideSkippedTests`.
- `typecheck` — see `type-testing-and-bench.md`; `benchmark` — same.
- `experimental.viteModuleRunner: false` (since 4.1) runs tests via native Node `import` (no Vite transforms/aliases/`import.meta.env`).
- `ui`/`api`/`open`/`uiBase` — `vitest --ui` (requires `@vitest/ui`; token auth since 5.0).

## CLI overrides

Most options map to flags: `--environment jsdom`, `--globals`, `--testTimeout=10000`, `--retry=2`, `--no-isolate`, `--maxWorkers=50%`, `--no-file-parallelism`, `--sequence.shuffle`, `--coverage.enabled`, `--project unit` (`-p`), `-t "<name pattern>"`, `-u` (update snapshots), `--dir src`, `--clearCache`, `--standalone`, `--passWithNoTests`, `--silent=passed-only`. Commands: `vitest` (watch on TTY), `vitest run`, `vitest watch`/`dev`, `vitest related <files>`, `vitest list [--json]`, `vitest bench`, `vitest init browser`, `vitest doctor`.

## Sources
- https://vitest.dev/config/
- https://vitest.dev/guide/cli
- https://vitest.dev/guide/migration
- https://vitest.dev/blog/vitest-5
- https://vitest.dev/blog/vitest-4-1

Verified against Vitest 5.0.5 on 2026-12-02.
