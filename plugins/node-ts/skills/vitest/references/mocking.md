# Mocking

Scope: mock functions, spies, conditional behaviour (`vi.when`), module mocking and hoisting, timers and dates, globals and env, cleanup semantics.

Applies to: Vitest 5.0.5 (Vite >= 6.4, Node >= 22.12)

## Contents
- vi.fn
- vi.spyOn
- vi.when (conditional mocks)
- Module mocking: vi.mock and hoisting
- vi.hoisted
- Partial mocks, spy: true, automock
- vi.doMock and dynamic imports
- Classes
- Fake timers and dates
- Globals and env
- Clear / reset / restore
- Typing helpers

## vi.fn

```ts
const onSave = vi.fn()                         // returns undefined
const add = vi.fn((a: number, b: number) => a + b)
const typed = vi.fn<(id: string) => Promise<User>>()

typed.mockResolvedValue(user)                  // every call
typed.mockResolvedValueOnce(other)             // next call only (queue, then falls back)
add.mockReturnValue(0).mockReturnValueOnce(42)
fn.mockImplementation((x) => x * 2)
fn.mockImplementationOnce(() => { throw new Error('boom') })
fn.mockRejectedValue(new Error('net'))
fn.mockThrow(new Error('sync'))                // since 4.1; mockThrowOnce too
fn.mockReturnThis()
fn.mockName('saveUser')                        // shown in failure output
await fn.withImplementation(() => 'tmp', async () => { /* temporary impl */ })
```
State: `fn.mock.calls`, `fn.mock.results` (`{ type: 'return' | 'throw' | 'incomplete', value }`), `fn.mock.settledResults`, `fn.mock.instances`, `fn.mock.contexts`, `fn.mock.lastCall`, `fn.mock.invocationCallOrder` (starts at 1).
`vi.fn()` called with `new` constructs an instance: implementation must be a `function` or `class`, not an arrow (since 4.0).
Mocks implement `Symbol.dispose`: `using spy = vi.spyOn(obj, 'm')` restores at block exit.

## vi.spyOn

```ts
const spy = vi.spyOn(console, 'error').mockImplementation(() => {})
vi.spyOn(obj, 'value', 'get').mockReturnValue(5)       // getter
vi.spyOn(obj, 'value', 'set')                           // setter
vi.spyOn(Date, 'now').mockReturnValue(0)
```
- Wraps the real method (calls through unless an implementation is set).
- Restore with `spy.mockRestore()`, `vi.restoreAllMocks()`, or config `restoreMocks: true`.
- Spying on an ES module namespace export (`vi.spyOn(mod, 'fn')`) is unreliable (fails in browser mode and with native ESM / `viteModuleRunner: false`) — prefer `vi.mock(path, { spy: true })`.
- `vi.spyOn` on an existing mock returns that mock.

## vi.when (conditional mocks)

Since 5.0. Per-argument behaviour, deep-equality matching (asymmetric matchers allowed), LIFO stacking.
```ts
const getFlag = vi.fn((name: string) => false)
vi.when(getFlag).calledWith('darkMode').thenReturn(true)
vi.when(fetchUser).calledWith(expect.any(Number)).thenResolve({ id: 1 })
vi.when(getFlag).calledWith('beta').thenReturnOnce(true)   // consumed after one call
vi.when(fn, { onUnmatched: 'throw' }).calledWith(1).thenReturn('one') // other args throw
// then*: thenReturn, thenResolve, thenThrow, thenReject, and *Once variants; { times: n }
using w = vi.when(spy).calledWith('x').thenReturn(1)   // restored at block end
expect(w).toHaveBeenExhausted()
```
Unmatched calls fall through to the original implementation by default (`onUnmatched: 'passthrough'`).

## Module mocking: vi.mock and hoisting

```ts
import { getUser } from './api.js'
import { render } from './view.js'

vi.mock('./api.js', () => ({
  getUser: vi.fn(),
}))

test('renders user', async () => {
  vi.mocked(getUser).mockResolvedValue({ name: 'Ada' })
  expect(await render(1)).toContain('Ada')
})
```
Rules:
- `vi.mock` is **hoisted** to the top of the file, before imports. The factory cannot reference variables declared in the file (except via `vi.hoisted`, or imports done inside the factory).
- Must be at top level: nested `vi.mock`/`vi.unmock`/`vi.hoisted` (inside functions/tests/hooks) **throw** since 5.0.
- Path is resolved like an import, relative to the test file; aliases work. Prefer the type-safe form: `vi.mock(import('./api.js'), async (importOriginal) => ({ ...(await importOriginal()), getUser: vi.fn() }))`.
- The factory must return an object of exports; a default export needs `default: ...`.
- Mocks apply per test file (module registry is per file with `isolate: true`).
- Mock in `setupFiles` to apply to every file.
- `__mocks__/` next to the module (or root `__mocks__` for packages) is used when `vi.mock(path)` has no factory.
- `vi.unmock(path)` (hoisted) removes a mock, e.g. one from setup files.

## vi.hoisted

```ts
const { mockGet } = vi.hoisted(() => ({ mockGet: vi.fn() }))
vi.mock('./http.js', () => ({ get: mockGet }))

beforeEach(() => mockGet.mockResolvedValue({ ok: true }))
```
`vi.hoisted` runs before imports, so do not reference imported bindings inside it (use `await import()` inside if needed).

## Partial mocks, spy: true, automock

```ts
vi.mock(import('./math.js'), async (importOriginal) => {
  const actual = await importOriginal()
  return { ...actual, random: vi.fn(() => 0.5) }
})

vi.mock('./logger.js', { spy: true })  // keep real implementations, track calls
vi.mock('./heavy.js')                   // automock: functions -> vi.fn() returning undefined,
                                        // arrays emptied, primitives kept, classes mocked
const mod = await vi.importMock<typeof import('./x.js')>('./x.js')
const real = await vi.importActual<typeof import('./x.js')>('./x.js')
const mockedObj = vi.mockObject(obj)           // deep-mock a plain object; { spy: true } option
```
- Internal calls within the same module are **not** intercepted (a function calling a sibling export uses the local binding). Split modules or inject the dependency.
- Automocked getters return `undefined` (since 4.0); change via `vi.spyOn(obj, 'prop', 'get')`.
- In browser mode, automocked modules return `undefined` by default (5.0) — use `{ spy: true }` or a factory.

## vi.doMock and dynamic imports

`vi.doMock(path, factory)` is **not** hoisted: it affects only later dynamic `await import(path)`. Returns a disposable (`using`). Combine with `vi.resetModules()` to re-evaluate a module with fresh state:
```ts
beforeEach(() => vi.resetModules())
test('reads env at import time', async () => {
  vi.stubEnv('MODE', 'prod')
  const { config } = await import('./config.js')
  expect(config.mode).toBe('prod')
})
```

## Classes

```ts
const Dog = vi.fn(class { bark = vi.fn(() => 'woof') })
// or mock a class export
vi.mock('./db.js', () => ({ Db: vi.fn(class { query = vi.fn() }) }))
vi.spyOn(Repo.prototype, 'save').mockResolvedValue(undefined)
```
Since 5.0 class mocks chain their prototype to the implementation's prototype (`instanceof` works).

## Fake timers and dates

```ts
beforeEach(() => vi.useFakeTimers())
afterEach(() => vi.useRealTimers())

test('debounces', async () => {
  const cb = vi.fn()
  const d = debounce(cb, 100)
  d(); d()
  await vi.advanceTimersByTimeAsync(100)
  expect(cb).toHaveBeenCalledOnce()
})
```
| API | Use |
|---|---|
| `vi.useFakeTimers(config?)` / `vi.useRealTimers()` | enable/disable |
| `advanceTimersByTime(ms)` / `...Async` | move clock, fire due timers (Async awaits promise callbacks — prefer it) |
| `advanceTimersToNextTimer()` / `...Async` | step |
| `runAllTimers()` / `...Async` | flush everything (throws after `loopLimit` = 10000 for infinite intervals) |
| `runOnlyPendingTimers()` / `...Async` | flush currently scheduled only (safe with intervals) |
| `advanceTimersToNextFrame()` | requestAnimationFrame |
| `runAllTicks()` | `process.nextTick` queue |
| `setSystemTime(date)` / `getMockedSystemTime()` / `getRealSystemTime()` | clock (works without fake timers: mocks only `Date`) |
| `getTimerCount()`, `clearAllTimers()`, `isFakeTimers()` | |
| `setTimerTickMode('manual' | 'nextTimerAsync' | 'interval', ms?)` | auto-advance modes |

- Default: every timer API available globally is faked (`setTimeout`/`setInterval`/`setImmediate` and clears, `Date`, `performance`, `requestAnimationFrame`, `requestIdleCallback`, `Intl`, and since 5.0 `Temporal`) **except** `nextTick` and `queueMicrotask`. `toFake` and `toNotFake` cannot be combined.
- Keep a native API: `vi.useFakeTimers({ toNotFake: ['Temporal'] })` or config `fakeTimers.toNotFake`.
- `shouldAdvanceTime: true` lets real time drive the fake clock (useful with libraries that poll).
- Faking `nextTick` (`toFake: ['nextTick']`) is not supported under `pool: 'forks'` (child processes use it internally and hang); it works with `pool: 'threads'`.

## Globals and env

```ts
vi.stubGlobal('fetch', vi.fn().mockResolvedValue(new Response('{}')))
vi.stubGlobal('IntersectionObserver', vi.fn(class { observe() {} disconnect() {} }))
vi.stubEnv('NODE_ENV', 'production')     // sets process.env and import.meta.env
vi.stubEnv('API_KEY', undefined)          // unset
afterEach(() => { vi.unstubAllGlobals(); vi.unstubAllEnvs() })  // or config unstubGlobals/unstubEnvs
```
Never assign `process.env.X = ...` or `globalThis.fetch = ...` without restoring.

## Clear / reset / restore

| Call | `.mock` state | implementation | spied original |
|---|---|---|---|
| `mockClear()` / `vi.clearAllMocks()` | cleared | kept | kept |
| `mockReset()` / `vi.resetAllMocks()` | cleared | reset to the one passed to `vi.fn(impl)` (or `undefined`) | kept |
| `mockRestore()` / `vi.restoreAllMocks()` | cleared (instance) | original | **restored** |

- `vi.restoreAllMocks()` restores only `vi.spyOn` spies and no longer clears state of `vi.fn` mocks (since 4.0); automocks are unaffected.
- Config `clearMocks` defaults to `true` (5.0): call counts never leak between tests; `mockReturnValue` etc. persist unless `mockReset`.

## Typing helpers

- `vi.mocked(fn)` / `vi.mocked(obj, true)` (deep) / `vi.mocked(x, { partial: true })` — type assertion only, no runtime change.
- Types: `Mock<(a: string) => number>`, `MockInstance`, `Mocked<T>`, `MockedFunction`, `MockedClass`, `MockedObject`.
- `vi.isMockFunction(x)`.

## Sources
- https://vitest.dev/api/vi
- https://vitest.dev/api/mock
- https://vitest.dev/guide/mocking
- https://vitest.dev/guide/mocking/modules
- https://vitest.dev/guide/migration

Verified against Vitest 5.0.5 on 2026-12-02.
