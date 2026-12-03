# Testing with node:test

Scope: the built-in test runner (`node --test`, `node:test`, `node:assert`) in Node 24 — writing tests, mocking, snapshots, coverage, CLI flags. For Vitest see the `vitest` skill.

Applies to: Node.js 24 LTS (>= 24.11.0; coverage ends at 24.23.0)

## Contents

- [Basics](#basics)
- [Discovery](#discovery)
- [Structure and options](#structure-and-options)
- [Context API (`t`)](#context-api-t)
- [Assertions (`node:assert/strict`)](#assertions-nodeassertstrict)
- [Mocking](#mocking)
- [Snapshots](#snapshots)
- [Coverage (X)](#coverage-x)
- [CLI flags](#cli-flags)
- [Programmatic run()](#programmatic-run)
- [Config file](#config-file)
- [Gotchas](#gotchas)
- [Sources](#sources)

## Basics

```ts
// src/sum.test.ts — run: node --test
import { describe, it, test, before, after, beforeEach, mock } from 'node:test';
import assert from 'node:assert/strict';
import { sum } from './sum.ts';

describe('sum', () => {
  it('adds', () => assert.equal(sum(1, 2), 3));
  it('async', async () => assert.deepEqual(await load(), { ok: true }));
});
```

- `node:test` is stable (since 20.0). Import only as `node:test`.
- Use `node:assert/strict` (strict equality by default).
- Any failure sets exit code 1.
- TS test files run directly via type stripping (see `typescript-support.md`).

## Discovery

`node --test` with no args runs, from cwd: `**/*.test.{cjs,mjs,js}`, `**/*-test.*`, `**/*_test.*`, `**/test-*.*`, `**/test.*`, `**/test/**/*.*` — TS extensions included. `node_modules` is skipped.

Pass globs quoted so Node expands them: `node --test "src/**/*.test.ts"`.

## Structure and options

`test(name, options, fn)` / `it` / `describe` / `suite`. Options:

| Option | Meaning |
|---|---|
| `concurrency` | number or `true`; default `false` (sequential) within a file |
| `only` | with `--test-only` (or isolation `none`), run only these |
| `skip`, `todo` | `true` or a reason string; `todo` failures don't fail the run |
| `timeout` | ms, inherited by subtests |
| `signal` | AbortSignal |
| `plan` | expected number of assertions |
| `expectFailure` | (24.14) `true`, reason string, or matcher (`{ label, match: /re/ }`) — test passes only if it throws |
| `tags` | (24.19, X) string array; filter with `--experimental-test-tag-filter='db and not slow'` |

Shorthands: `it.skip`, `it.todo`, `it.only`, `describe.skip` etc.

Hooks: `before`, `after`, `beforeEach`, `afterEach` (module-level or `t.before()`...). Subtests via `t.test()` **must be awaited**; un-awaited subtests are cancelled and fail.

## Context API (`t`)

| Member | Since | Use |
|---|---|---|
| `t.assert.*` | 22.2 | assertions bound to the test (counted by `plan`) |
| `t.plan(n, { wait })` | 22.2; `wait` 22.15 | assert count; `wait: ms` waits for async assertions |
| `t.mock` | 18.13 | auto-restored after the test |
| `t.signal` | 18.7 | aborted when the test finishes/times out — pass to your I/O |
| `t.waitFor(fn, { interval, timeout })` | 22.14 | poll until `fn` doesn't throw |
| `t.after(fn)` | 18.13 | per-test cleanup |
| `t.diagnostic(msg)` | 18.0 | reporter-visible note |
| `t.log(msg, data)` | 24.20 | structured log event (`test:log`) |
| `t.name`, `t.fullName`, `t.filePath` | — / 22.3 / 22.6 | |
| `t.skip()`, `t.todo()`, `t.runOnly()` | 18.0 | |
| `t.workerId` | 24.15 | id of the isolation worker (per-worker ports/dirs) |
| `getTestContext()` | 24.19 | import from `node:test`; current context from helpers |

```js
test('server', async (t) => {
  const srv = await start();
  t.after(() => srv.close());
  const res = await fetch(srv.url, { signal: t.signal });
  t.assert.equal(res.status, 200);
});
```

## Assertions (`node:assert/strict`)

`equal`, `notEqual`, `deepEqual`, `partialDeepStrictEqual` (22.13; subset match), `match`, `throws(fn, /re/ | ErrorClass | { code })`, `rejects(promise, ...)`, `ok`, `fail`, `ifError`. `new assert.Assert({ diff: 'full' })` instance (24.6). `assert.CallTracker` is deprecated — use `mock.fn()`.

## Mocking

```js
const fn = mock.fn((x) => x * 2);
fn(2); assert.equal(fn.mock.callCount(), 1); assert.deepEqual(fn.mock.calls[0].arguments, [2]);

t.mock.method(console, 'error', () => {});        // spy/replace; restored after test
t.mock.property(config, 'debug', true);           // 24.3
t.mock.timers.enable({ apis: ['setTimeout', 'Date'], now: 0 });
t.mock.timers.tick(1_000);                        // also runAll(), setTime(ms), reset()
```

- `mock.timers` APIs: `setTimeout`, `setInterval`, `setImmediate`, `Date` (S since 23.1). Does not mock `node:timers` destructured imports or `timers/promises` semantics you destructured early — call via the global.
- Module mocking (X, needs `--experimental-test-module-mocks`):
  ```js
  const m = t.mock.module('./db.ts', { exports: { default: fakeDb, query: () => [] } });
  const { query } = await import('./service.ts');   // import AFTER mocking
  m.restore();
  ```
  Use `exports`; `defaultExport` / `namedExports` are deprecated. `cache: true` to share across imports.
- `mock.restoreAll()`, `mock.reset()`.

## Snapshots

```js
test('render', (t) => { t.assert.snapshot(render(data)); });
test('file', (t) => { t.assert.fileSnapshot(html, './fixtures/out.html'); });   // 22.14
```

- Stable since 23.4/22.13. Snapshot file: `<testfile>.snapshot`. Update: `node --test --test-update-snapshots`.
- `snapshot.setDefaultSnapshotSerializers([...])`, `snapshot.setResolveSnapshotPath(fn)`.

## Coverage (X)

```bash
node --test --experimental-test-coverage \
  --test-coverage-include='src/**' --test-coverage-exclude='**/*.test.ts' \
  --test-coverage-lines=80 --test-coverage-branches=70 --test-coverage-functions=80
node --test --experimental-test-coverage --test-reporter=lcov --test-reporter-destination=lcov.info
```

- Thresholds (22.8) fail the run with exit 1.
- `--test-coverage-include-all` (24.23) reports never-loaded files as 0%.
- Ignore: `/* node:coverage ignore next */`, `/* node:coverage disable */ ... /* node:coverage enable */`.

## CLI flags

| Flag | Since | Notes |
|---|---|---|
| `--test` | 18.1 | run tests |
| `--test-name-pattern=re` / `--test-skip-pattern=re` | 18.11 / 22.1 | filter by name, repeatable |
| `--test-only` | — | honour `only` |
| `--test-concurrency=n` | 21.0 | files in parallel |
| `--test-isolation=process\|none` | 22.8 (renamed 23.6) | `none` runs all files in one process (faster, shared globals) |
| `--test-timeout=ms` | 21.2 | default per-test timeout |
| `--test-reporter=spec\|tap\|dot\|junit\|lcov\|<module>` + `--test-reporter-destination=stdout\|stderr\|file` | 19.6 | pair them for multiple reporters |
| `--test-shard=i/n` | 20.5 | CI sharding |
| `--test-force-exit` | 22.0 | exit even if handles remain open |
| `--test-update-snapshots` | 22.3 | |
| `--test-global-setup=file` | 24.0 (X) | module exporting `globalSetup` / `globalTeardown` |
| `--test-rerun-failures=state.json` | 24.7 | rerun only failed tests |
| `--test-randomize` / `--test-random-seed=n` | 24.16 | shuffle order; not with `--watch` |
| `--watch` | 19.2 | `node --test --watch` reruns affected files (X) |

## Programmatic run()

```js
import { run } from 'node:test';
import { spec } from 'node:test/reporters';
run({ globPatterns: ['src/**/*.test.ts'], concurrency: true, isolation: 'process' })
  .on('test:fail', () => { process.exitCode = 1; })
  .compose(spec).pipe(process.stdout);
```

Options include `files`/`globPatterns`, `cwd`, `concurrency`, `isolation`, `timeout`, `signal`, `only`, `testNamePatterns`, `shard`, `coverage`, `watch`, `forceExit`, `execArgv`, `env` (24.14).

## Config file

`node --config-file=node.config.json` (renamed in 24.23, where the cli.html history says both "now stable" and "Marked as release candidate"; earlier `--experimental-config-file`, 23.10). A `"test"` namespace holds runner options and implies `--test`:

```json
{ "$schema": "https://nodejs.org/dist/v24.23.0/docs/node-config-schema.json",
  "test": { "test-isolation": "process", "test-concurrency": 4 } }
```

## Gotchas

- Not awaiting `t.test()` or a returned promise -> "test did not finish" / cancelled.
- Open handles (servers, intervals, DB pools) keep the child alive; close them in `after`, or `--test-force-exit` as last resort.
- Process isolation means module-level state is per file; `--test-isolation=none` shares it.
- `describe` callbacks are synchronous; don't `await` inside them — do setup in `before`.
- Running `node --test file.ts` with ESM mocks: call `mock.module` before the dynamic `import()` of the code under test.

## Sources
- https://nodejs.org/docs/latest-v24.x/api/test.html
- https://nodejs.org/docs/latest-v24.x/api/assert.html
- https://nodejs.org/docs/latest-v24.x/api/cli.html#--test
- https://nodejs.org/docs/latest-v24.x/api/cli.html#--config-filepath---config-file

Verified against Node.js 24.23.0 on 2026-12-02.
