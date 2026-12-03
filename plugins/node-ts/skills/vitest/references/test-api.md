# Test API

Scope: defining tests and suites, parameterized tests, concurrency, fixtures (`test.extend`), hooks, test context, `expect` matchers, asymmetric matchers, `expect.poll`/`soft`, snapshots.

Applies to: Vitest 5.0.5 (Vite >= 6.4, Node >= 22.12)

## Contents
- Imports
- test / describe and modifiers
- Parameterized: each / for
- Concurrency
- Test context
- Fixtures: test.extend
- Hooks
- expect: core matchers
- Mock matchers
- Asymmetric matchers
- Async: resolves/rejects, poll, waitFor
- Soft assertions, assertion counting, custom matchers
- Snapshots

## Imports

```ts
import { describe, it, test, expect, vi, beforeEach, afterEach, beforeAll, afterAll,
  aroundEach, aroundAll, onTestFinished, onTestFailed, expectTypeOf, assertType, inject } from 'vitest'
```
`it` === `test`, `suite` === `describe`.

## test / describe and modifiers

```ts
test('name', () => { /* sync or async */ })
test('with options', { timeout: 10_000, retry: 2, tags: ['db'] }, async () => {})
test('numeric timeout last', async () => {}, 10_000)
```
Options object is the **second** argument (third-argument form removed in 4.0). `TestOptions`: `timeout`, `retry` (number or `{ count, delay, condition }`), `repeats`, `concurrent`, `skip`, `only`, `todo`, `fails`, `tags`, `meta`. `describe` also accepts `shuffle`.

| Modifier | Effect |
|---|---|
| `.skip` / `.only` / `.todo` | skip / focus (fails on CI unless `allowOnly`) / placeholder |
| `.fails` | passes only if the body fails |
| `.skipIf(cond)` / `.runIf(cond)` | conditional |
| `.concurrent` | run concurrently with other concurrent tests in the suite |
| chaining | `test.concurrent.skipIf(isWin)(...)`, `describe.only.concurrent(...)` |

Dynamic skip inside a test: `ctx.skip()` / `ctx.skip(cond, 'note')`.
`test.sequential` / `describe.sequential` were removed in 5.0 — use `{ concurrent: false }`.

## Parameterized: each / for

```ts
test.each([
  [1, 1, 2],
  [2, 3, 5],
])('add(%i, %i) -> %i', (a, b, expected) => {
  expect(add(a, b)).toBe(expected)
})

test.each([{ input: 'a', len: 1 }, { input: 'bc', len: 2 }])('length of $input is $len', ({ input, len }) => {
  expect(input).toHaveLength(len)
})

// test.for: case NOT spread; 2nd arg is the TestContext (use with fixtures / concurrent snapshots)
test.for([[1, 2], [3, 4]])('sum %i + %i', ([a, b], { expect }) => {
  expect(a + b).toMatchSnapshot()
})
```
- Placeholders: `%s %d %i %f %j %o %#` (index), `%%`; `$prop` / `$a.b` for object cases.
- Since 5.0 titles use pretty-format; string `$` values are not quoted. Values truncated by `taskTitleValueFormatTruncate` (40).
- `describe.each` / `describe.for` exist too.

## Concurrency

```ts
describe.concurrent('api', () => {
  test('a', async ({ expect }) => { expect(await get('/a')).toMatchSnapshot() })
  test('b', async ({ expect }) => { /* ... */ })
})
```
Use the context `expect` (not global) in concurrent tests that use snapshots or `expect.assertions`. Limit via `maxConcurrency` (default 5). Concurrency is within one file; files run in parallel across workers.

## Test context

`test('x', async ({ task, signal, expect, skip, annotate, onTestFinished, onTestFailed, bench }) => {})`
- `signal`: AbortSignal aborted on timeout/cancel — pass to `fetch` etc.
- `annotate(message, type?, attachment?)`: attach notes to reports.
- `onTestFinished(fn)` / `onTestFailed(fn)`: per-test cleanup (safe with concurrency).
- `bench`: benchmark fixture (see `type-testing-and-bench.md`).

## Fixtures: test.extend

Object form (classic):
```ts
import { test as base } from 'vitest'

interface Fixtures { todos: string[]; db: Db }
export const test = base.extend<Fixtures>({
  todos: [],                                  // static value
  db: async ({}, use) => {                    // setup -> use -> teardown
    const db = await createDb()
    await use(db)
    await db.close()
  },
})
test('adds', ({ db, todos }) => { /* only used fixtures are initialized */ })
```
- First param must be destructured (`{}` or `{ dep }`) — Vitest parses it to resolve dependencies.
- Tuple options: `[fn, { auto: true }]` (always run), `{ scope: 'test' | 'file' | 'worker' }`, `{ injected: true }` (prefer `provide`d value).
- File/worker fixtures cannot depend on test fixtures. In `vmThreads`/`vmForks`, worker fixtures init once per file.

Builder form (since 4.1, inferred types, `onCleanup`):
```ts
export const test = base
  .extend('config', { scope: 'worker' }, async () => ({ port: 3000 }))
  .extend('db', { scope: 'file' }, async ({ config }, { onCleanup }) => {
    const db = await connect(config.port)
    onCleanup(() => db.close())   // once per fixture
    return db
  })
  .extend('user', async ({ db }) => db.createUser())
```
Scoped generic form: `base.extend<{ $test: {...}; $file: {...}; $worker: {...} }>({...})`.

Override per suite: `test.override({ config: { port: 4000 } })` or `test.override('config', value | fn)` inside a `describe`. `test.scoped` is deprecated → `test.override`.

## Hooks

| Hook | Runs | Context |
|---|---|---|
| `beforeAll(fn, timeout?)` / `afterAll` | once per suite/file | file/worker fixtures (since 4.1), not test fixtures |
| `beforeEach(fn)` / `afterEach` | around each test | `TestContext` + all fixtures |
| `aroundEach((runTest, ctx) => ...)` (since 4.1) | wraps each test; must call `runTest()` | all fixtures |
| `aroundAll((runSuite, ctx) => ...)` (since 4.1) | wraps a suite; must call `runSuite()` | file/worker fixtures |
| `onTestFinished`, `onTestFailed` | inside a test | |

- `beforeEach` / `beforeAll` may **return** a teardown function.
- `after*` hooks run in reverse registration order (`sequence.hooks: 'stack'`).
- Fixture-bound hooks: `test.beforeEach(({ db }) => ...)`, `test.aroundEach(async (runTest, { db }) => db.transaction(runTest))`.

## expect: core matchers

| Matcher | Use |
|---|---|
| `toBe(v)` | `Object.is` (primitives, identity) |
| `toEqual(v)` | recursive equality, ignores `undefined` props |
| `toStrictEqual(v)` | also checks `undefined` props, sparse arrays, class types |
| `toMatchObject(subset)` | subset of object / array of objects |
| `toBeTruthy/Falsy/Null/Undefined/Defined/NaN`, `toBeNullable()` | |
| `toBeTypeOf('string')`, `toBeInstanceOf(C)` | |
| `toBeGreaterThan(OrEqual)`, `toBeLessThan(OrEqual)`, `toBeCloseTo(n, digits=2)` | numbers/bigint |
| `toContain(item)` / `toContainEqual(obj)` | arrays, strings (and DOM classList) |
| `toHaveLength(n)`, `toHaveProperty('a.b' or ['a','b'], value?)` | |
| `toMatch(/re/ or 'sub')` | strings |
| `toThrow(msg | /re/ | ErrorClass | errorLike)` | pass a **function**: `expect(() => f()).toThrow()`. `toThrow('')` matches any message (5.0) |
| `toSatisfy(pred, msg?)`, `toBeOneOf([..])` | |
| `.not` | negate any matcher |

`expect(value, 'custom message')` adds a message. `expect.unreachable(msg)` fails if reached. `expect.assert` exposes Chai `assert`.

## Mock matchers

`toHaveBeenCalled()`, `toHaveBeenCalledTimes(n)`, `toHaveBeenCalledOnce()`, `toHaveBeenCalledWith(...args)`, `toHaveBeenCalledExactlyOnceWith(...)`, `toHaveBeenNthCalledWith(n, ...)`, `toHaveBeenLastCalledWith(...)`, `toHaveBeenCalledBefore(mock)`, `toHaveBeenCalledAfter(mock)`, `toHaveReturned()`, `toHaveReturnedTimes(n)`, `toHaveReturnedWith(v)`, `toHaveLastReturnedWith(v)`, `toHaveNthReturnedWith(n, v)`, `toHaveResolved()`, `toHaveResolvedWith(v)`, `toHaveResolvedTimes(n)`, `toHaveLastResolvedWith(v)`, `toHaveNthResolvedWith(n, v)`, `toHaveBeenExhausted()` (for `vi.when`, 5.0).
Chai/Sinon style (since 4.1): `expect(spy).to.have.been.calledWith(...)`, `.calledOnce`, `.callCount(n)`, `.returned(v)`.
Deprecated aliases (do not use): `toBeCalled`, `toBeCalledTimes`, `toBeCalledWith`, `toReturn*`, `toThrowError`.

## Asymmetric matchers

Use inside `toEqual`, `toHaveBeenCalledWith`, `toMatchObject`, etc.

| Matcher | Matches |
|---|---|
| `expect.anything()` | anything but null/undefined |
| `expect.any(Number)` | instance/type |
| `expect.stringContaining('x')`, `expect.stringMatching(/re/)` | strings |
| `expect.objectContaining({...})`, `expect.arrayContaining([...])` | subset |
| `expect.closeTo(n, precision)` | float |
| `expect.schemaMatching(schema)` | Standard Schema (zod, valibot, arktype) |
| `expect.toSatisfy(fn)`, `expect.toBeOneOf([...])` | |
| `expect.not.objectContaining(...)` etc. | negated |

```ts
expect(createUser('a')).toEqual({ id: expect.any(String), name: 'a', createdAt: expect.any(Date) })
expect(log).toHaveBeenCalledWith(expect.stringContaining('failed'), expect.objectContaining({ code: 500 }))
```

## Async: resolves/rejects, poll, waitFor

```ts
await expect(fetchUser(1)).resolves.toEqual({ id: 1 })
await expect(fetchUser(-1)).rejects.toThrow(/not found/)
```
- Always `await` (or return) `resolves`/`rejects`/`toMatchFileSnapshot` — unawaited ones **fail the test** since 5.0.
- `expect.poll` retries a callback until the matcher passes; rejects on timeout (5.0); callback receives `{ signal }`:
```ts
await expect.poll(() => queue.size(), { timeout: 2000, interval: 50 }).toBe(0)
```
Poll does not support snapshot matchers, `.resolves`/`.rejects`, or `toThrow`.
- `vi.waitFor(cb, { timeout, interval })` retries until `cb` does not throw; `vi.waitUntil(cb)` until truthy (throwing aborts).

## Soft assertions, assertion counting, custom matchers

- `expect.soft(x).toBe(1)` records failure and continues; test still fails.
- `expect.assertions(n)` / `expect.hasAssertions()` — verify callbacks ran. In concurrent tests use context `expect`.
- `vi.defineHelper(fn)` (since 4.1) makes failures point at the helper's call site.
- Custom matcher:
```ts
expect.extend({
  toBeWithin(received: number, min: number, max: number) {
    const pass = received >= min && received <= max
    return { pass, message: () => `expected ${received} ${pass ? 'not ' : ''}to be within ${min}-${max}` }
  },
})
declare module 'vitest' {
  interface Matchers<R = unknown, T = unknown> { toBeWithin: (min: number, max: number) => R }
}
```
Since 5.0 matcher types are `Matchers<R, T>` / `Assertion<R, T>`; the global `jest.Matchers` namespace is not read. Put `expect.extend` in a `setupFiles` entry.
- `expect.addEqualityTesters([tester])` for domain equality.

## Snapshots

| API | Notes |
|---|---|
| `toMatchSnapshot(hint?)` / `toMatchSnapshot({ id: expect.any(String) })` | stored in `__snapshots__/<file>.snap` |
| `toMatchInlineSnapshot()` | Vitest writes the literal into the test file |
| `await toMatchFileSnapshot('./out/x.html')` | compares with a whole file (must await) |
| `toThrowErrorMatchingSnapshot()` / `toThrowErrorMatchingInlineSnapshot()` | error message |
| `expect.addSnapshotSerializer(plugin)` / config `snapshotSerializers` | custom printing |

- Update: `vitest -u` (or press `u` in watch). `--update=new` writes only new snapshots. On CI, new snapshots are **not** written and fail.
- Review snapshot diffs like code. Keep them small; prefer explicit `toEqual` for key values.
- Property matchers for non-deterministic fields: `expect(user).toMatchSnapshot({ id: expect.any(String) })`.
- Custom snapshot matchers: `Snapshots.toMatchSnapshot.call(this, ...)` imported from `vitest` (experimental, 5.0).

## Sources
- https://vitest.dev/api/
- https://vitest.dev/api/expect
- https://vitest.dev/guide/test-context
- https://vitest.dev/guide/snapshot
- https://vitest.dev/blog/vitest-4-1
- https://vitest.dev/blog/vitest-5

Verified against Vitest 5.0.5 on 2026-12-02.
