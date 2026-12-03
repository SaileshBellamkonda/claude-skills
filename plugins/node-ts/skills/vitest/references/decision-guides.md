# Vitest decision guides

How to choose between the options the skill covers, with a default for each choice.

Applies to: Vitest 5.0.5 (Vite >= 6.4, Node >= 22.12)

## Contents

- [How to use these guides](#how-to-use-these-guides)
- [Test environment](#test-environment)
- [Config file location](#config-file-location)
- [Single config or test projects](#single-config-or-test-projects)
- [Worker pool](#worker-pool)
- [Isolation, parallelism and test concurrency](#isolation-parallelism-and-test-concurrency)
- [Splitting a CI run](#splitting-a-ci-run)
- [Replacing a dependency](#replacing-a-dependency)
- [Module mock shape and location](#module-mock-shape-and-location)
- [Mock cleanup between tests](#mock-cleanup-between-tests)
- [Waiting for asynchronous work](#waiting-for-asynchronous-work)
- [Setup and cleanup](#setup-and-cleanup)
- [Comparing values and snapshots](#comparing-values-and-snapshots)
- [Parking a test that cannot run](#parking-a-test-that-cannot-run)
- [Handling a flaky test](#handling-a-flaky-test)
- [Coverage provider and thresholds](#coverage-provider-and-thresholds)
- [Reporters for CI](#reporters-for-ci)
- [Type tests](#type-tests)
- [Browser mode](#browser-mode)
- [Benchmarks](#benchmarks)
- [Sources](#sources)

## How to use these guides

Each table is **Options**, **Choose when**, **Avoid when**, **Link**. The first row is the default; pick another only
when its "Choose when" holds. The project's existing config and testing conventions win over these defaults.

## Test environment

| Options | Choose when | Avoid when | Link |
|---|---|---|---|
| `node` (default) | The code under test uses no DOM: libraries, services, CLIs, utilities | The code touches `document` or `window`: it fails with `document is not defined` | [environment](config.md#environment-and-globals) |
| `happy-dom` | DOM logic without layout, across many test files; the Vitest docs call it faster than `jsdom` | The code needs an API `happy-dom` lacks | [environment](config.md#environment-and-globals) |
| `jsdom` | DOM logic that needs an API `happy-dom` lacks | `happy-dom` already passes: creating the environment costs more per file | [environment](config.md#environment-and-globals) |
| Browser mode, as its own project | Layout, real events, CSS, focus or Web APIs decide the result | Simple DOM logic, or the test needs Node APIs (`fs`, `process`) | [browser mode](browser-mode.md#install-and-config) |

Set the environment for all files with `environment`, for one file with a `// @vitest-environment <name>` docblock, or for
a group of files with a project; `environmentMatchGlobs` is gone ([removed in 4.0](deprecations.md#config-options)).

## Config file location

| Options | Choose when | Avoid when | Link |
|---|---|---|---|
| `vitest.config.ts` with `defineConfig` from `vitest/config` | Test settings differ from the app build, or there is no Vite config; it has priority over `vite.config.ts` | You expect the app's Vite plugins and aliases: it does not read `vite.config.ts` unless you merge it | [config file](config.md#config-file-and-helpers) |
| `vitest.config.ts` with `mergeConfig(viteConfig, defineConfig({ test: {...} }))` | Tests reuse the app's plugins and aliases but need their own `test` options | The app config has plugins that must not run under test | [config file](config.md#config-file-and-helpers) |
| `test` block in `vite.config.ts` | One file serves build and tests; import `defineConfig` from `vitest/config` for the types | A `vitest.config.*` exists in the same root: it wins and the `test` block is ignored | [config file](config.md#config-file-and-helpers) |

## Single config or test projects

| Options | Choose when | Avoid when | Link |
|---|---|---|---|
| One config, no projects | One environment, timeout and pool fit every test file | Unit and integration suites need different timeouts, environments, setup files or `globalSetup` | [defaults](config.md#defaults-that-matter) |
| Inline project (object in `test.projects`) | Small variations of one config, such as `unit` and `integration`; since 5.0 it inherits the root config, plugins and aliases included | A variant must not inherit root settings: add `extends: false` | [projects](projects-and-pools.md#projects) |
| Glob (`'packages/*'`) | A folder-based monorepo; every matched folder becomes a project, with or without its own config file | Folders that are not projects match the glob: narrow it or negate with `!` | [projects](projects-and-pools.md#projects) |
| Config-file path (`./e2e/vitest.config.ts`) | A project needs its own config file; use `defineProject` there | You expect root options to carry over: referenced files do not inherit them, so merge a shared config with `mergeConfig` | [projects](projects-and-pools.md#projects) |
| Separate jobs with `--project <name>` | CI runs each suite as its own job and report | One invocation must produce a combined coverage report: `coverage` is root-only and covers only the projects that ran | [root-only options](projects-and-pools.md#root-only-options) |

## Worker pool

| Options | Choose when | Avoid when | Link |
|---|---|---|---|
| `forks` (default) | Unsure; native addons (Prisma, bcrypt, canvas), `process.chdir()`, or `process.env.TZ` changes in tests | Many small files where startup dominates and the suite already runs clean on `threads`: communication with the main process is slower | [pools](projects-and-pools.md#pools) |
| `threads` | Pure JavaScript or TypeScript with no `process.chdir()` and no native addons; it may cut run time | Native modules (segfaults, `Module did not self-register`), or tests that set `process.env.TZ`: it has no effect in a worker thread | [segfaults](pitfalls.md#environment-and-modules) |
| `vmThreads` | Per-file DOM environment cost dominates and the VM caveats are acceptable | Assertions use `instanceof Error` or `toStrictEqual` against Node API results (`response.json()`, `structuredClone()`, `path.parse()`), or you need `isolate: false`: `vmThreads` ignores it | [pools](projects-and-pools.md#pools) |
| `vmForks` | Large suites on a VM pool that recycle workers often: the docs prefer it, because recycling only ends a child process | The same VM caveats; communication with the main process is slower than `vmThreads` | [pools](projects-and-pools.md#pools) |

## Isolation, parallelism and test concurrency

| Options | Choose when | Avoid when | Link |
|---|---|---|---|
| `isolate: true` (default) | Any suite not yet proven stateless: each file gets a fresh module graph and environment | Pure unit tests in a `node` environment where start-up cost dominates | [isolation](projects-and-pools.md#isolation-and-parallelism) |
| `isolate: false` (`--no-isolate`), ideally for one project | Pure unit tests in `node` that clean up their own state; often a large win for barrel-heavy code | Tests rely on module-level state, mock registrations or a clean `window` | [isolation](projects-and-pools.md#isolation-and-parallelism) |
| `fileParallelism: false` (`--no-file-parallelism`) | Files share one external resource (one database, a fixed port), or you debug with `--inspect-brk` | Files are independent: it forces `maxWorkers: 1` and serializes the run | [isolation](projects-and-pools.md#isolation-and-parallelism) |
| `maxWorkers` (number or percentage) | A container has a CPU or memory limit, or CI runs out of memory (`--maxWorkers=2`) | The cap only hides state shared between files: give each worker unique resources instead | [pitfalls](pitfalls.md#performance-and-stability) |
| `test.concurrent` or `describe.concurrent` | Tests in one file mostly wait on I/O or timers; use the `expect` from the test context | Tests are synchronous (they still run one after another), or share spies, env or module state | [concurrency](test-api.md#concurrency) |

## Splitting a CI run

| Options | Choose when | Avoid when | Link |
|---|---|---|---|
| One job with `vitest run` | The suite finishes in acceptable time on one machine | Run time is dominated by files you could distribute | [CI behaviour](reporters-and-ci.md#ci-behaviour-and-flags) |
| `--shard=<i>/<n>` with the `blob` reporter, then `--merge-reports` | One machine is too slow; shards split files, not tests | Watch mode (not allowed), or a few very large files that balance poorly | [sharding](projects-and-pools.md#sharding) |
| `--changed=<ref>` | Pull-request feedback limited to tests affected by the diff | The checkout is shallow (the ref has no history), or a `forceRerunTriggers` file changed: a full run happens anyway | [changed tests](reporters-and-ci.md#changed--related-tests) |
| `vitest related <files> --run` | A hook such as lint-staged passes explicit files; `--run` lets the command exit | You also pass `--changed`: `related` cannot be combined with it | [changed tests](reporters-and-ci.md#changed--related-tests) |

## Replacing a dependency

| Options | Choose when | Avoid when | Link |
|---|---|---|---|
| Dependency injection (pass the clock, client or logger in) | You own the code and can add a parameter or constructor argument | The dependency is an import from a module you cannot change | [what to mock](testing-standards.md#what-to-mock-and-what-not-to) |
| In-memory fake | Several calls interact (a repository, a queue) and a chain of `mockReturnValueOnce` would be fragile | A single call with one answer: `vi.fn()` is enough | [what to mock](testing-standards.md#what-to-mock-and-what-not-to) |
| `vi.spyOn(obj, 'method')` | An object method or a global (`console`, `Date.now`); it calls through unless you set an implementation | An ES module namespace export: it fails in browser mode and with native ESM, so use `vi.mock(path, { spy: true })` | [vi.spyOn](mocking.md#vispyon) |
| `vi.mock(path, factory)` | A whole module must be replaced in every test of the file | Only one test needs it: `vi.mock` is hoisted and nested calls throw since 5.0 | [vi.mock](mocking.md#module-mocking-vimock-and-hoisting) |
| `vi.doMock` with `vi.resetModules()` and a dynamic `import()` | One test needs a different mock, or the module reads env at import time | The module is imported statically: `vi.doMock` does not affect modules already imported | [vi.doMock](mocking.md#vidomock-and-dynamic-imports) |

## Module mock shape and location

| Options | Choose when | Avoid when | Link |
|---|---|---|---|
| `vi.mock(path, factory)` | You know which exports the code under test uses | The factory needs file-level variables: create them with `vi.hoisted` | [vi.hoisted](mocking.md#vihoisted) |
| `vi.mock(import(path), async (importOriginal) => ({ ...await importOriginal(), x: vi.fn() }))` | Replace one export and keep the rest, with types checked | The code calls the replaced export from inside the same module: internal calls use the local binding and are not intercepted | [partial mocks](mocking.md#partial-mocks-spy-true-automock) |
| `vi.mock(path, { spy: true })` | Real behaviour stays but calls are tracked, or ESM exports need spying in browser mode | The test must stop real code from running (network, disk) | [partial mocks](mocking.md#partial-mocks-spy-true-automock) |
| `vi.mock(path)` (automock) | A heavy module only has to be inert: functions return `undefined`, arrays are emptied, primitives stay | The code uses return values or getters: getters return `undefined` | [partial mocks](mocking.md#partial-mocks-spy-true-automock) |
| `vi.mock` in a `setupFiles` entry | Every test file needs the module mocked | Only some files do: each other file needs `vi.unmock(path)` | [vi.mock](mocking.md#module-mocking-vimock-and-hoisting) |

## Mock cleanup between tests

| Options | Choose when | Avoid when | Link |
|---|---|---|---|
| `clearMocks` (default `true` since 5.0) plus `restoreMocks`, `unstubGlobals` and `unstubEnvs` set to `true` | A new suite: call history, spies, stubbed globals and env never leak; `restoreMocks` restores `vi.spyOn` spies only | Concurrent tests share spies: one finishing test restores them for the tests still running | [mock hygiene](config.md#mock-hygiene-options) |
| `mockReset: true` | Implementations set with `mockReturnValue` must not survive into the next test; it resets to the one passed to `vi.fn(impl)` | Concurrent async tests: it can clear mocks that other running tests use | [clear, reset, restore](mocking.md#clear--reset--restore) |
| `clearMocks: false` | A Vitest 4 suite relies on call history carried across tests and cannot change yet | A new suite: it hides order dependence | [pitfalls](pitfalls.md#mocking) |

## Waiting for asynchronous work

| Options | Choose when | Avoid when | Link |
|---|---|---|---|
| `await` the promise (`resolves`, `rejects`) | The code under test returns or resolves a promise | Completion is visible only through a side effect | [async assertions](test-api.md#async-resolvesrejects-poll-waitfor) |
| Fake timers with `advanceTimersByTimeAsync(ms)` | The code schedules timers (debounce, retry delay); install them before the code schedules | Real I/O is involved, or `runAllTimers` meets `setInterval`: it throws at the `loopLimit` of 10000, so use `runOnlyPendingTimersAsync` | [fake timers](mocking.md#fake-timers-and-dates) |
| `expect.poll(fn)` | Observable state settles later (queue drained, status `ready`); under fake timers it advances time by the interval after each failed attempt | Snapshot matchers, `.resolves`, `.rejects` and `toThrow`: unsupported | [poll](test-api.md#async-resolvesrejects-poll-waitfor) |
| `vi.waitFor(cb)` | Retry a callback or block of assertions until it stops throwing | A plain truthiness check: use `vi.waitUntil` | [poll](test-api.md#async-resolvesrejects-poll-waitfor) |
| `vi.waitUntil(cb)` | Wait for a value to become truthy; a throw aborts the wait at once | The callback may throw while the state settles | [poll](test-api.md#async-resolvesrejects-poll-waitfor) |

A real `setTimeout` sleep is never the answer; see the [flaky-test rules](testing-standards.md#flaky-test-rules).

## Setup and cleanup

| Options | Choose when | Avoid when | Link |
|---|---|---|---|
| Arrange inside the test, with a builder function | One test needs it, or the arrangement is a few lines | The same 10 or more lines repeat across tests | [Arrange-Act-Assert](testing-standards.md#arrange-act-assert) |
| `beforeEach` and `afterEach` | Every test in a file or `describe` needs the same setup; `beforeEach` may return its teardown | Only some tests need it: a fixture initializes only what a test uses | [hooks](test-api.md#hooks) |
| `test.extend` fixtures (builder form since 4.1) | A resource with teardown is reused across files and built only when used; the docs recommend the builder form for type inference | The setup must run for every test even if unused: add `{ auto: true }` or use a hook | [fixtures](test-api.md#fixtures-testextend) |
| `onTestFinished` | Cleanup of something created inside one test, such as a temp directory; safe with concurrency | Every test creates the same resource | [test context](test-api.md#test-context) |
| `setupFiles` | Register matchers, polyfills or cleanup in every test file's context before it runs | Expensive one-time work: it runs once per file | [setup files](config.md#setup-files-and-provideinject) |
| `globalSetup` with `project.provide` and `inject` | A database or container starts once in the main process and tests receive a serializable value such as a URL | A test needs a live object: only values cross the process boundary | [provide and inject](config.md#setup-files-and-provideinject) |
| File or worker `scope` on a fixture | A resource is built once per test file or once per worker process | It depends on test-scoped fixtures, or tests mutate it | [fixtures](test-api.md#fixtures-testextend) |

## Comparing values and snapshots

| Options | Choose when | Avoid when | Link |
|---|---|---|---|
| `toEqual` | Plain data compared structurally; `undefined` properties are ignored | Class type, `undefined` properties or sparse arrays must matter | [matchers](test-api.md#expect-core-matchers) |
| `toStrictEqual` | `undefined` properties, sparse arrays and class instances versus plain objects must differ | The value comes from a VM pool: prototypes differ and equal data can fail | [pools](projects-and-pools.md#pools) |
| `toMatchObject` or asymmetric matchers (`expect.any`, `expect.objectContaining`) | A subset of fields, or ids and dates that vary per run | The whole object is the contract: use an exact `toEqual` | [asymmetric matchers](test-api.md#asymmetric-matchers) |
| `toMatchInlineSnapshot` | Small values, with the expected output visible in the test | Large output that would swamp the test file | [snapshots](test-api.md#snapshots) |
| `toMatchSnapshot` (`.snap` file) | Large, stable output that is reviewed like code | Fields vary per run and have no property matchers, or you would run `-u` without reading the diff | [snapshots](test-api.md#snapshots) |
| `await toMatchFileSnapshot(path)` | The expected output is a whole file with its own extension (HTML, SQL) | The path is one Vitest manages (`__snapshots__/*.snap`), or the call is not awaited | [snapshots](test-api.md#snapshots) |

CI does not write snapshots: missing, mismatched and obsolete ones fail the run. Update locally and commit.

## Parking a test that cannot run

| Options | Choose when | Avoid when | Link |
|---|---|---|---|
| `test.todo` | A behaviour is planned and has no body yet | The behaviour exists and fails: use `test.fails` with an issue link | [modifiers](test-api.md#test--describe-and-modifiers) |
| `test.fails` | A known bug: it passes only while the body fails, and the summary tracks it (since 4.1) | The test fails only sometimes: that is flakiness, not a known bug | [flaky-test rules](testing-standards.md#flaky-test-rules) |
| `test.skipIf(cond)` or `test.runIf(cond)` | The test is tied to a platform or environment | The condition exists only to silence a failure | [modifiers](test-api.md#test--describe-and-modifiers) |
| `test.skip` or `test.only` | Locally, while debugging | Anything committed: `.only` fails on CI because `allowOnly` is `false` | [flaky-test rules](testing-standards.md#flaky-test-rules) |

## Handling a flaky test

| Options | Choose when | Avoid when | Link |
|---|---|---|---|
| Fix the cause: inject a clock, await, isolate state, poll for a condition | Always first | The only change is a larger `testTimeout` | [flaky-test rules](testing-standards.md#flaky-test-rules) |
| `--repeats=<n>` | Reproducing: every test runs `n` times regardless of result and any failure fails it | Normal runs: it multiplies run time | [timeouts and retries](config.md#timeouts-retries-bail) |
| `--sequence.shuffle --sequence.seed=<seed>` | You suspect order dependence; the seed reproduces the order | You set `sequence.seed` or `sequence.shuffle.files` inside a project: both are root-only | [sequencing](config.md#sequencing) |
| `--no-file-parallelism` or `--maxWorkers=1` | Ruling out contention between files (ports, files, a database) | The failure also happens with one worker: the cause is inside the test | [parallelism](projects-and-pools.md#isolation-and-parallelism) |
| `retry` with `{ count, condition }`, or a `flaky` tag (object form since 4.1) | A genuinely nondeterministic external system; narrow `condition`, for example `/ECONNRESET/` | Deterministic unit tests: retries hide the defect | [timeouts and retries](config.md#timeouts-retries-bail) |

## Coverage provider and thresholds

| Options | Choose when | Avoid when | Link |
|---|---|---|---|
| `v8` (default, `@vitest/coverage-v8`) | Tests run on Node or a Chromium-based browser; faster with lower memory use than `istanbul` | The runtime is not V8-based, such as Firefox or Bun | [setup](coverage.md#setup) |
| `istanbul` (`@vitest/coverage-istanbul`) | Any JavaScript runtime, or a suite that loads many modules where `v8` is slower | General Node runs: instrumentation makes execution slower | [setup](coverage.md#setup) |
| Top-level `thresholds` numbers | The whole project must stay above a floor | A few untested files hide in the average | [thresholds](coverage.md#thresholds) |
| `perFile: true` (an object since 5.0) | Every file needs a minimum; with an object the aggregate uses the top-level numbers and each file the per-file minimums | A legacy codebase with many low-coverage files: use per-glob entries for the modules that matter | [thresholds](coverage.md#thresholds) |
| Per-glob entry (`'src/core/**': { 100: true }`) | Critical modules need stricter limits | You expect the top-level `perFile` to apply: since 5.0 each glob sets its own | [thresholds](coverage.md#thresholds) |

## Reporters for CI

| Options | Choose when | Avoid when | Link |
|---|---|---|---|
| `default` plus the automatic `github-actions` reporter | GitHub Actions with `reporters` unset: annotations and a job summary appear on their own | You set `reporters` yourself: it replaces the defaults, so list `default` and `github-actions` again | [configuring reporters](reporters-and-ci.md#configuring-reporters-and-output) |
| `junit` | The CI system reads JUnit XML; default file `.vitest/junit/output.xml` | A script needs the results: use `json` | [reporters](reporters-and-ci.md#built-in-reporters) |
| `json` | Scripts or tools read Jest-compatible JSON; default file `.vitest/json/output.json` | You parse stdout: `stdout: true` can interleave with other output | [reporter options](reporters-and-ci.md#reporter-options) |
| `blob` with `--merge-reports` | Sharded or multi-environment runs that merge into one report | Watch mode (`blob` does not work there), or a single job that nothing merges | [sharding and merging](reporters-and-ci.md#sharding-and-merging) |
| `agent` (alias `minimal`) | An AI coding agent reads the output: only failures print | People who want the full progress view | [reporters](reporters-and-ci.md#built-in-reporters) |

## Type tests

| Options | Choose when | Avoid when | Link |
|---|---|---|---|
| `expectTypeOf` in a `*.test-d.ts` file with typecheck mode | Public API types: exact equality (`toEqualTypeOf`) and navigation (`.parameter(0)`, `.returns`) | You expect the file to run: type test files are statically analysed, never executed | [type assertions](type-testing-and-bench.md#type-assertions) |
| `assertType<T>(value)` | A simple assignability check; add `// @ts-expect-error` for negative cases | Exact type equality: use `toEqualTypeOf` | [type assertions](type-testing-and-bench.md#type-assertions) |
| `expectTypeOf` in a regular `.test.ts` file | The check sits beside runtime assertions; it is a no-op at runtime | Vitest must fail the run: without typecheck mode only `tsc` reports the error | [type assertions](type-testing-and-bench.md#type-assertions) |
| `--typecheck` | CI runs type tests alongside runtime tests | Only type tests should run: use `--typecheck.only` | [typecheck mode](type-testing-and-bench.md#typecheck-mode) |

## Browser mode

| Options | Choose when | Avoid when | Link |
|---|---|---|---|
| `playwright()` from `@vitest/browser-playwright` | The default start: Chromium, Firefox and WebKit, parallel execution, CI-ready | You need Safari or Edge: only WebdriverIO lists them | [install and config](browser-mode.md#install-and-config) |
| `webdriverio()` from `@vitest/browser-webdriverio` | The project already uses WebdriverIO, or Safari or Edge must be covered | Playwright traces or WebKit are required | [install and config](browser-mode.md#install-and-config) |
| `preview()` from `@vitest/browser-preview` | A quick local look at how tests render | CI: it needs Playwright or WebdriverIO, and `preview` simulates events instead of using the Chrome DevTools Protocol | [install and config](browser-mode.md#install-and-config) |
| `await expect.element(locator)` | DOM state in browser mode: it retries until it passes or times out | A value that is already resolved: use plain `expect` | [assertions](browser-mode.md#assertions) |
| `toHaveTextContent('exact')` | The whole text must equal the string (strict since 5.0; no RegExp) | A partial or RegExp match: use `toMatchTextContent` | [assertions](browser-mode.md#assertions) |

## Benchmarks

| Options | Choose when | Avoid when | Link |
|---|---|---|---|
| `bench.compare(a, b)` with `toBeFasterThan(other, { delta })` | Comparing implementations; runs are interleaved to reduce bias | Hard thresholds on shared CI machines: results are noisy | [benchmarks](type-testing-and-bench.md#benchmarks-50-api) |
| `writeResult` with `bench.from(name, path)` | Comparing against a stored baseline produced in one designated environment | Regenerating baselines on laptops: results vary between environments | [benchmarks](type-testing-and-bench.md#benchmarks-50-api) |
| `vitest bench` | Benchmarks run on demand and regular tests are skipped | You want benchmarks after every regular run: set `benchmark.enabled` | [config and CLI](type-testing-and-bench.md#benchmark-config-and-cli) |

## Sources

- https://vitest.dev/config/
- https://vitest.dev/config/pool
- https://vitest.dev/config/retry
- https://vitest.dev/config/repeats
- https://vitest.dev/config/restoremocks
- https://vitest.dev/config/mockreset
- https://vitest.dev/config/typecheck
- https://vitest.dev/config/browser
- https://vitest.dev/config/coverage
- https://vitest.dev/guide/environment
- https://vitest.dev/guide/projects
- https://vitest.dev/guide/improving-performance
- https://vitest.dev/guide/parallelism
- https://vitest.dev/guide/cli
- https://vitest.dev/guide/mocking
- https://vitest.dev/guide/mocking/modules
- https://vitest.dev/guide/test-context
- https://vitest.dev/guide/coverage
- https://vitest.dev/guide/reporters
- https://vitest.dev/guide/browser/
- https://vitest.dev/guide/testing-types
- https://vitest.dev/guide/snapshot
- https://vitest.dev/guide/benchmarking
- https://vitest.dev/guide/migration
- https://vitest.dev/blog/vitest-5
- https://vitest.dev/api/vi
- https://vitest.dev/api/test
- https://vitest.dev/api/hooks
- https://vitest.dev/api/browser/assertions
- https://vitest.dev/api/expect

Verified against Vitest 5.0.5 on 2026-12-03.
