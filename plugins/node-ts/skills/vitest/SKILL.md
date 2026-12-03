---
name: vitest
description: Write, fix and configure Vitest 5 tests in TypeScript/JavaScript projects. Use when writing or fixing unit/integration tests, editing vitest.config.ts (or the test block of vite.config.ts), mocking with vi (vi.fn, vi.spyOn, vi.mock, vi.hoisted, vi.when, fake timers, stubGlobal/stubEnv), test.extend fixtures, snapshots, expect.poll, coverage with @vitest/coverage-v8 and thresholds, test projects (unit vs integration), pools (forks/threads/vmThreads), maxWorkers, sharding, browser mode, type tests (expectTypeOf), benchmarks, reporters for CI (junit, github-actions, json), debugging flaky or slow tests, migrating from Vitest 3/4 or Jest, and applying testing standards / TDD.
---

# Vitest

Write correct, fast, non-flaky Vitest tests and configs.

Requires Vitest >= 5.0.5 (Vite >= 6.4, Node >= 22.12). Coverage ends at 5.0.5; if the project is older, check `since` markers; if newer, verify against current docs.

## When to use

- Writing a new test file, or fixing a failing / flaky / slow test.
- Creating or editing `vitest.config.ts`, or the `test` block of `vite.config.ts`.
- Mocking modules, timers, globals, env vars; spying on methods.
- Setting up coverage, thresholds, CI reporters, sharding, test projects.
- Type-level tests, benchmarks, browser-mode component tests.
- Upgrading from Vitest 3/4 (removed options) or porting from Jest.

## Workflow

1. Check the installed version: `vitest --version` or `package.json`. If < 5, read [`references/deprecations.md`](references/deprecations.md) first and avoid 5.x-only features.
2. Config work: read [`references/config.md`](references/config.md). For several suites (unit/integration/browser) or speed work, read [`references/projects-and-pools.md`](references/projects-and-pools.md). Start from `assets/vitest.config.ts` or `assets/vitest.projects.config.ts`.
3. Writing tests: follow [`references/testing-standards.md`](references/testing-standards.md) (naming, AAA, one behaviour per test, TDD loop). Look up API in [`references/test-api.md`](references/test-api.md) (test/describe/each/for, fixtures, hooks, matchers, poll, snapshots).
4. Mocking: read [`references/mocking.md`](references/mocking.md) before any `vi.mock`, timers or global stubbing. Decide what to mock with `testing-standards.md`.
5. Coverage: [`references/coverage.md`](references/coverage.md). CI output, sharding, `--changed`: [`references/reporters-and-ci.md`](references/reporters-and-ci.md).
6. Browser components: [`references/browser-mode.md`](references/browser-mode.md). Types or benchmarks: [`references/type-testing-and-bench.md`](references/type-testing-and-bench.md).
7. On a confusing error, check [`references/pitfalls.md`](references/pitfalls.md). Never emit anything listed in [`references/deprecations.md`](references/deprecations.md).
8. Verify: run the narrowest command (`vitest run path/to/file.test.ts -t "name"`), then the full suite. Report the actual result.

## Reference index

| File | Read when |
|---|---|
| [`references/config.md`](references/config.md) | Editing any config option; defaults; env/setup/globals |
| [`references/test-api.md`](references/test-api.md) | test/describe/each/for, fixtures (`test.extend`), hooks, matchers, asymmetric matchers, `expect.poll`, snapshots, tags |
| [`references/mocking.md`](references/mocking.md) | `vi.fn`, `vi.spyOn`, `vi.mock`/`vi.hoisted`, `vi.when`, timers, `stubGlobal`/`stubEnv`, clear/reset/restore |
| [`references/projects-and-pools.md`](references/projects-and-pools.md) | Multiple projects, pools, isolation, workers, sharding, speeding up runs |
| [`references/coverage.md`](references/coverage.md) | v8 coverage, include/exclude, thresholds, reporters, ignore hints |
| [`references/browser-mode.md`](references/browser-mode.md) | Running tests in a real browser (Playwright/WebdriverIO), locators, `expect.element` |
| [`references/testing-standards.md`](references/testing-standards.md) | Any new test: naming, structure, mocking boundaries, timers, flakiness, TDD |
| [`references/type-testing-and-bench.md`](references/type-testing-and-bench.md) | `expectTypeOf`, `assertType`, typecheck mode, `bench` fixture |
| [`references/reporters-and-ci.md`](references/reporters-and-ci.md) | Reporters, CI flags, `--shard`, `--merge-reports`, `--changed`, output files |
| [`references/pitfalls.md`](references/pitfalls.md) | Errors and surprising behaviour -> cause -> fix |
| [`references/deprecations.md`](references/deprecations.md) | Removed/renamed APIs from v3/v4/v5 and their replacements |
| [`references/decision-guides.md`](references/decision-guides.md) | Choosing between options: environment, pool and isolation, projects, mock style and cleanup, waiting and fixtures, coverage provider, reporters and sharding, browser provider, type tests |

## Assets

| File | What it is | How to use |
|---|---|---|
| `assets/vitest.config.ts` | Single-project Node config: explicit include, mock hygiene, v8 coverage with thresholds, CI reporters | Copy to repo root; adjust `include`, `coverage.include`, thresholds |
| `assets/vitest.projects.config.ts` | Root config with `unit` and `integration` projects, shared coverage, per-project timeouts/pools | Copy as `vitest.config.ts`; adjust globs; run `vitest --project unit` |

## Worked examples

**1. "Add a test for `retry(fn, { attempts })` that waits between attempts."**
Expected: Create `src/retry.test.ts`: import `{ describe, it, expect, vi, afterEach }` from `vitest`; `vi.useFakeTimers()` in the test, `afterEach(() => vi.useRealTimers())`; `fn = vi.fn().mockRejectedValueOnce(new Error('x')).mockResolvedValue('ok')`; start `const p = retry(fn, ...)`, `await vi.advanceTimersByTimeAsync(delay)`, `await expect(p).resolves.toBe('ok')`, `expect(fn).toHaveBeenCalledTimes(2)`. One behaviour per `it`, names like `it('retries after the configured delay')`.

**2. "Our unit tests and DB integration tests need different timeouts and should run separately in CI."**
Expected: Use `assets/vitest.projects.config.ts`: `test.projects` with `{ test: { name: 'unit', include: ['src/**/*.test.ts'] } }` and `{ test: { name: 'integration', include: ['tests/integration/**/*.test.ts'], testTimeout: 30_000, globalSetup: [...], maxWorkers: 1 } }`. CI: `vitest run --project unit` and `vitest run --project integration`; coverage stays in the root config.

**3. "`vi.mock` factory says it cannot access `mockGet` before initialization."**
Expected: `vi.mock` is hoisted above imports and variable declarations. Move the spy into `const { mockGet } = vi.hoisted(() => ({ mockGet: vi.fn() }))` and reference it from the factory; keep `vi.mock` at top level (nested calls throw in v5).
