# Deprecations and removals

Scope: APIs, options, flags and entrypoints removed or deprecated up to Vitest 5.0.5, with replacements. Never generate the left column.

Applies to: Vitest 5.0.5 (Vite >= 6.4, Node >= 22.12)

## Contents
- Config options
- Pools and workers
- Projects / workspace
- Coverage
- Test and mock APIs
- Matchers
- Benchmarks
- Browser mode
- Entrypoints and packages
- Reporters and output paths
- Behaviour changes to remember

## Config options

| Removed / deprecated | Replacement | Since |
|---|---|---|
| `poolMatchGlobs` | `projects` with `pool` per project | removed 4.0 |
| `environmentMatchGlobs` | `projects` with `environment`, or `// @vitest-environment` docblock | removed 4.0 |
| `deps.external`, `deps.inline`, `deps.fallbackCJS` | `server.deps.external/inline/fallbackCJS` | removed 4.0 |
| `deps.optimizer.web` | `deps.optimizer.client` | 4.0 |
| `cache.dir` | Vite `cacheDir` | deprecated |
| `experimental.fsModuleCache` | `fsModuleCache` (stable) | 5.0 |
| Default `exclude` with `dist`, `cypress`, config files | Only `node_modules`, `.git`; add patterns or `dir` | 4.0 |
| Config files found in parent directories | Pass `--config` | 5.0 |
| `VITE_NODE_DEPS_MODULE_DIRECTORIES` | `VITEST_MODULE_DIRECTORIES` | 4.0 |

## Pools and workers

| Removed | Replacement | Since |
|---|---|---|
| `poolOptions: { threads: {...}, forks: {...}, vmThreads: {...} }` | top-level `maxWorkers`, `isolate`, `execArgv`, `vmMemoryLimit` | 4.0 |
| `maxThreads`, `maxForks`, `minThreads`, `minForks`, `minWorkers` | `maxWorkers` | 4.0 |
| `singleThread`, `singleFork` | `maxWorkers: 1, isolate: false` | 4.0 |
| `threads.useAtomics` | none | 4.0 |
| `memoryLimit` (vm pools) | `vmMemoryLimit` | 4.0 |
| `VITEST_MAX_THREADS`, `VITEST_MAX_FORKS` | `VITEST_MAX_WORKERS` | 4.0 |
| Tinypool-based custom pools | new custom pool API (`PoolRunnerInitializer`) | 4.0 |
| 0-based `VITEST_POOL_ID` / `VITEST_WORKER_ID` | 1-based | 5.0 |

## Projects / workspace

| Removed | Replacement | Since |
|---|---|---|
| `test.workspace` option | `test.projects` | renamed 3.2, removed 4.0 |
| `vitest.workspace.ts` / `.json` file | `projects` in root `vitest.config.ts` | 4.0 |
| `defineWorkspace` | `defineConfig({ test: { projects } })`; `defineProject` for project files | 4.0 |
| `extends: true` needed on inline projects | Inherit by default; `extends: false` to opt out | 5.0 |

## Coverage

| Removed | Replacement | Since |
|---|---|---|
| `coverage.all` | set `coverage.include` | 4.0 |
| `coverage.extensions` | globs in `coverage.include` | 4.0 |
| `coverage.ignoreEmptyLines` | always on (no option) | 4.0 |
| `coverage.experimentalAstAwareRemapping` | default and only mode | 4.0 |
| Types `CoverageV8Options`, `CoverageIstanbulOptions`, `BaseCoverageOptions`, `CustomProviderOptions` | `CoverageOptions` | deprecated |
| Glob thresholds inheriting top-level `perFile` | set `perFile` per glob | 5.0 |
| `vitest/coverage` entrypoint | `vitest/node` | 5.0 |

## Test and mock APIs

| Removed / deprecated | Replacement | Since |
|---|---|---|
| `test(name, fn, { options })` (options as 3rd arg) | `test(name, { options }, fn)` | 4.0 |
| `test.sequential`, `describe.sequential`, `sequential` option | `{ concurrent: false }` | 5.0 |
| `test.scoped(...)` | `test.override(...)` | deprecated 5.0 |
| Nested `vi.mock` / `vi.unmock` / `vi.hoisted` (warned) | top level only (now throws) | 5.0 |
| `vi.fn().getMockName()` returning `'spy'` | returns `'vi.fn()'` | 4.0 |
| `vi.restoreAllMocks()` resetting `vi.fn` state | restores `vi.spyOn` only; use `vi.resetAllMocks()` | 4.0 |
| Arrow-function implementations for `new`-called mocks | `function` / `class` implementations | 4.0 |
| `beforeAll`/`afterAll` first arg = `Suite` | first arg is fixture context; suite is 2nd | 4.1 |
| `clearMocks: false` default | `true` | 5.0 |
| `Assertion<T>`, `Matchers<T>` single generic; global `jest.Matchers` augmentation | `Assertion<R, T>`, `Matchers<R, T>` augmented on `vitest` | 5.0 |
| `TestRunnerConfig` type | `SerializedConfig` | deprecated |
| `experimental_defineCacheKeyGenerator` (plugin API) | `defineCacheKeyGenerator` | 5.0 |

## Matchers

Deprecated aliases (still work, do not generate): `toBeCalled` -> `toHaveBeenCalled`, `toBeCalledTimes` -> `toHaveBeenCalledTimes`, `toBeCalledWith` -> `toHaveBeenCalledWith`, `toReturn` -> `toHaveReturned`, `toReturnTimes` -> `toHaveReturnedTimes`, `toReturnWith` -> `toHaveReturnedWith`, `toThrowError` -> `toThrow`.
expect-type: `toMatchTypeOf` -> `toExtend` / `toMatchObjectType`.

## Benchmarks

| Removed | Replacement | Since |
|---|---|---|
| `import { bench } from 'vitest'` at top level | `test('x', async ({ bench }) => { await bench('a', fn).run() })` | 5.0 |
| `bench.skip`, `bench.only`, `bench.todo` | `test.skip/only/todo` | 5.0 |
| `benchmark.reporters`, `benchmark.outputFile` | top-level `reporters` / `outputFile` | 5.0 |
| `benchmark.compare`, `--compare` | `writeResult` option + `bench.from()` | 5.0 |
| `benchmark.outputJson`, `--outputJson` | `--reporter=json --outputFile=<path>` | 5.0 |

## Browser mode

| Removed / deprecated | Replacement | Since |
|---|---|---|
| `browser.provider: 'playwright'` (string), `browser.name` | `provider: playwright()` from `@vitest/browser-playwright`, `instances: [{ browser }]` | 4.0 |
| `@vitest/browser` package, `/// <reference types="@vitest/browser/...">` | provider packages; not needed | 4.0 |
| `@vitest/browser/context`, `@vitest/browser/utils` | `vitest/browser` (`utils` export) | 4.0 |
| `browser.testerScripts` | `browser.testerHtmlPath` | removed 4.0 |
| `browser.api` | top-level `api` | deprecated 5.0 (no effect) |
| `browser.isolate` | top-level `isolate` | deprecated 5.0 |
| `browser.screenshotDirectory` for reference images | `browser.expect.toMatchScreenshot.screenshotDirectory` | 5.0 |
| `toHaveTextContent(/re/)` / partial match | `toMatchTextContent` | 5.0 |
| `locators.exact: false` default | `true` | 5.0 |
| String locators in custom commands | `SerializedLocator` object (`selector`, `locator`) | 5.0 |

## Entrypoints and packages

| Removed | Replacement | Since |
|---|---|---|
| `vitest/execute`, `vite-node` | built-in module runner | 4.0 |
| `vitest/coverage`, `vitest/reporters` | `vitest/node` | 5.0 |
| `vitest/environments`, `vitest/snapshot` | `vitest/runtime` | 5.0 |
| `vitest/runners` | `TestRunner` from `vitest` | 5.0 |
| `vitest/suite` | `TestRunner` static methods (`TestRunner.getCurrentTest()`) | 5.0 |
| `vitest/mocker` | `@vitest/mocker` | 5.0 |
| `@vitest/expect` direct use | `expect`, `chai` from `vitest` | 5.0 |
| `@vitest/runner`, `@vitest/ws-client` | deprecated (security fixes only) | 5.0 |
| `resolveConfig` returning `{ viteConfig, vitestConfig }` | returns Vite config; read `.test` | 5.0 |

## Reporters and output paths

| Removed / changed | Replacement | Since |
|---|---|---|
| `basic` reporter | `['default', { summary: false }]` | 4.0 |
| Old nested `verbose` output | `tree` reporter | 4.0 |
| Reporter hooks `onCollected`, `onSpecsCollected`, `onPathsCollected`, `onTaskUpdate`, `onFinished` | `onTestModule*`, `onTestCase*`, `onTestRunEnd` | 4.0 |
| `html` reporter `outputFile`; `html/index.html` | `outputDir`; `.vitest/index.html` | 5.0 |
| `.vitest-reports/` blob dir | `.vitest/blob/` | 5.0 |
| `.vitest-attachements/` | `.vitest/attachments/` | 5.0 |
| `json` / `junit` printing to stdout by default | files under `.vitest/json/`, `.vitest/junit/`; `stdout: true` to print | 5.0 |

## Behaviour changes to remember

- `-t` / `testNamePattern` matches full names joined with `' > '` (5.0).
- Unawaited `resolves`/`rejects`/`toMatchFileSnapshot` fail (5.0); `expect.poll` rejects on timeout (5.0).
- Fake timers fake `Temporal` (5.0).
- UI requires a token (5.0).
- Requirements: Node >= 22.12, Vite >= 6.4 as a peer dependency (5.0).

## Sources
- https://vitest.dev/guide/migration
- https://v4.vitest.dev/guide/migration
- https://vitest.dev/blog/vitest-5
- https://vitest.dev/blog/vitest-4-1

Verified against Vitest 5.0.5 on 2026-12-02.
