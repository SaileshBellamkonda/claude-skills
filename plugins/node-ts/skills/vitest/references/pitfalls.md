# Pitfalls

Scope: common mistakes and confusing errors in Vitest 5 -> cause -> fix.

Applies to: Vitest 5.0.5 (Vite >= 6.4, Node >= 22.12)

## Contents
- Mocking
- Async and timers
- Config and discovery
- Environment and modules
- Coverage
- Snapshots and matchers
- Performance and stability

## Mocking

| Symptom | Cause | Fix |
|---|---|---|
| `ReferenceError: Cannot access 'x' before initialization` in a `vi.mock` factory | `vi.mock` is hoisted above your `const` | Create values in `vi.hoisted(() => ...)` or import inside the factory |
| Error: `vi.mock` / `vi.hoisted` must be at the top level (5.0) | Called inside a function, test or hook | Move to module top level; use `vi.doMock` + dynamic `import()` for per-test mocks |
| Mock not applied to a function called from the same module | Internal calls use the local binding, not the export | Split into separate modules or inject the dependency |
| `vi.spyOn(moduleNamespace, 'fn')` throws / has no effect | ESM namespaces are immutable (browser mode, native ESM) | `vi.mock(path, { spy: true })` or a factory |
| `[vitest] No "default" export is defined on the mock` | Factory returned named exports only | Return `{ default: ..., ...named }` or spread `importOriginal()` |
| `TypeError: ... is not a constructor` on `new Mocked()` | Arrow function implementation (4.0+) | Use `vi.fn(function () {...})` or `vi.fn(class {...})` |
| Call counts look reset between tests, assertions on earlier calls fail | `clearMocks` defaults to `true` (5.0) | Assert within the same test; set `clearMocks: false` only if needed |
| Spy from `vi.spyOn` leaks into the next test | Spies are not restored by default | `restoreMocks: true` or `afterEach(() => vi.restoreAllMocks())` |
| `vi.restoreAllMocks()` did not clear a `vi.fn` | Since 4.0 it only restores `vi.spyOn` spies | Use `vi.resetAllMocks()` / `mockReset()` |
| Mocked path not matched | Path differs from the imported specifier resolution (extension, alias) | Use the same specifier as the source, or `vi.mock(import('./x.js'))` for type-safe resolution |
| Env/global change leaks | `process.env.X =` / `globalThis.x =` assigned directly | `vi.stubEnv` / `vi.stubGlobal` + `unstubEnvs` / `unstubGlobals: true` |

## Async and timers

| Symptom | Cause | Fix |
|---|---|---|
| Test fails with "unawaited assertion" / passes before checking | `expect(p).resolves...` not awaited (fails since 5.0) | `await expect(p).resolves...` |
| `Test timed out in 5000ms` with fake timers | Code awaits a timer you never advance, or uses sync `advanceTimersByTime` with promises | `await vi.advanceTimersByTimeAsync(ms)`; install timers before scheduling |
| `Aborting after running 10000 timers` | `runAllTimers` with `setInterval` | `runOnlyPendingTimers` or advance by time; `fakeTimers.loopLimit` |
| `expect.poll` rejects with timeout (5.0) | Condition never met in `timeout` (default 1000 ms) | Increase `{ timeout }`; check the polled function returns a fresh value |
| `process.nextTick cannot be mocked inside child_process` | `toFake: ['nextTick']` with `pool: 'forks'` | Use `pool: 'threads'` for that project or don't fake `nextTick` |
| `Temporal.Now` returns fake time unexpectedly (5.0) | Fake timers now include `Temporal` | `toNotFake: ['Temporal']` |
| Hanging after tests: "close timed out" | Open handles (servers, intervals, DB pools) | Close in `afterAll`/`onTestFinished`; `--reporter=hanging-process`; `detectAsyncLeaks` |
| Unhandled rejection fails the run with "Unhandled errors" | Promise rejected outside a test's await chain | Await it, or handle it in the code; `onUnhandledError` only for known third-party noise |

## Config and discovery

| Symptom | Cause | Fix |
|---|---|---|
| `No test files found` | `include` / `dir` / `root` wrong; config in a parent dir not found (5.0 no longer searches parents) | Fix globs; run from root or pass `--config` |
| Tests from `dist/` run twice | Since 4.0 default `exclude` is only `node_modules` and `.git` | Set `dir: 'src'` or add `'**/dist/**'` to `exclude` |
| `workspace` / `poolOptions` / `maxThreads` ignored or type error | Removed in 4.0 | `projects`; top-level `maxWorkers`, `isolate`, `execArgv` |
| Inline project unexpectedly picks up root plugins/setup | Inline projects inherit root config by default (5.0) | `extends: false` on that project |
| `-t "suite test"` matches nothing (5.0) | Full name is joined with `' > '` | `-t "suite > test"`, one segment, or regex `.*` |
| `.only` test fails on CI | `allowOnly` is false when `CI` set | Remove `.only` |
| Type error on `test` key in `vite.config.ts` | `defineConfig` imported from `vite` | Import from `vitest/config` |
| `Cannot find package 'vite'` | Vite is a required peer (5.0) | Install `vite` (>= 6.4) |
| `test.sequential is not a function` | Removed in 5.0 | `{ concurrent: false }` |
| Custom matcher types missing | Augmented `jest.Matchers` (no longer read in 5.0) or old 1-param generic | `declare module 'vitest' { interface Matchers<R = unknown, T = unknown> {...} }` |

## Environment and modules

| Symptom | Cause | Fix |
|---|---|---|
| `document is not defined` | Default env is `node` | `// @vitest-environment happy-dom` or project with `environment` |
| `require is not defined` / `__dirname` undefined | `injectCjsGlobals: false` or native ESM | Use `import.meta.dirname`, `createRequire` |
| `SyntaxError: Cannot use import statement` from a dependency | Package ships untranspiled ESM/TS that Node can't load as external | `server.deps.inline: ['pkg']` |
| `instanceof Error` false in vm pools | Different realm | Use `pool: 'forks'`/`threads`, or compare by `name` |
| Segfault / `Module did not self-register` | Native addon under `threads` | `pool: 'forks'` |
| Module state leaks between files | `isolate: false` | Re-enable `isolate` for that project or reset state in setup |
| `Vitest failed to access its internal state` | Importing `vitest` in config or `globalSetup` | Use `setupFiles` for test APIs; import types only in global setup |
| Values from `globalSetup` undefined in tests | Global setup runs in another process | `project.provide(key, value)` + `inject(key)` |

## Coverage

| Symptom | Cause | Fix |
|---|---|---|
| Untested files missing from report | `coverage.include` not set (`all` removed in 4.0) | Set `include: ['src/**/*.ts']` |
| `Failed to load coverage provider` / version warning | `@vitest/coverage-v8` missing or different version | Install the exact same version as `vitest` |
| Ignore comments have no effect | Comments stripped by transpiler | Add `-- @preserve`: `/* v8 ignore next -- @preserve */` |
| Glob threshold not per-file anymore (5.0) | Globs don't inherit top-level `perFile` | Set `perFile` on each glob |
| `coverage.exclude: ['src/legacy']` now excludes the whole dir (5.0) | Non-wildcard patterns are directories; matching is root-relative | Write precise globs |

## Snapshots and matchers

| Symptom | Cause | Fix |
|---|---|---|
| Snapshot not written on CI, test fails | CI never writes new snapshots | Run `vitest -u` locally and commit |
| `toThrow('')` passes for any error (5.0) | Empty string matches any message | `toThrow(/^$/)` for an empty message |
| `toHaveTextContent(/re/)` errors in browser mode (5.0) | Strict equality, no RegExp | `toMatchTextContent(/re/)` |
| Snapshots differ after upgrade | pretty-format titles (5.0), `vi.fn()` mock name (4.0), shadow roots printed (4.0) | Review and update with `-u` |
| Concurrent test snapshot mismatch | Global `expect` in concurrent tests | Use `({ expect })` from context |
| `toBe` fails on equal objects | Identity comparison | `toEqual` |

## Performance and stability

| Symptom | Cause | Fix |
|---|---|---|
| Suite slow to start | Heavy imports/barrels, jsdom per file | Check import durations / `vitest doctor`; `happy-dom`; `isolate: false` where safe |
| Random OOM in CI | Too many workers / vm pool leaks | `--maxWorkers=2`; `vmMemoryLimit`; use `forks` |
| Flaky only in parallel | Shared port/file/DB between files | Unique resources per worker (`VITEST_POOL_ID`, 1-based), or `fileParallelism: false` for that project |
| Stale transform results | fs module cache | `vitest --clearCache` |

## Sources
- https://vitest.dev/guide/common-errors
- https://vitest.dev/guide/migration
- https://vitest.dev/guide/mocking
- https://vitest.dev/guide/coverage

Verified against Vitest 5.0.5 on 2026-12-02.
