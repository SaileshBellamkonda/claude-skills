# Testing standards

Scope: rules for writing maintainable, deterministic Vitest tests — naming, structure, what to mock, timers, flakiness, shared state, and the TDD loop. Apply to every new or edited test; the project's own testing conventions win.

Applies to: Vitest 5.0.5 (Vite >= 6.4, Node >= 22.12)

## Contents
- File layout and naming
- Test names
- Arrange-Act-Assert
- One behaviour per test
- Assertions
- What to mock and what not to
- Fake timers rules
- No shared mutable state
- Async rules
- Flaky-test rules
- Test data
- TDD: red-green-refactor
- Review checklist

## File layout and naming

- Co-locate: `src/cart.ts` -> `src/cart.test.ts`. Integration/e2e in `tests/integration/**`, `tests/e2e/**` (separate project).
- Suffixes: `*.test.ts` unit, `*.integration.test.ts` or folder-based integration, `*.test-d.ts` type tests, `*.bench.ts` benchmarks, `*.browser.test.tsx` browser mode.
- Import test APIs explicitly from `vitest` (no reliance on `globals`).
- Shared helpers/fixtures in `test/` (`test/fixtures.ts` exporting an extended `test`), never imported by production code.

## Test names

- `describe` = unit under test (function, class, module, endpoint): `describe('parseDuration')`.
- `it`/`test` = observable behaviour, present tense, no "should": `it('returns null for an empty string')`, `it('rejects when the token is expired')`.
- Include the condition and the outcome: "<does X> when <condition>". Avoid `it('works')`, `it('test 1')`, implementation words ("calls helper").
- Nest `describe` for context only when it groups 3+ tests: `describe('when the cart is empty', ...)`.
- Parameterized titles must stay unique and readable: `test.each(cases)('formats $input as $expected', ...)`.

## Arrange-Act-Assert

```ts
it('applies the discount to the subtotal', () => {
  // Arrange
  const cart = createCart([{ price: 100, qty: 2 }])
  // Act
  const total = applyDiscount(cart, 0.1)
  // Assert
  expect(total).toBe(180)
})
```
- Separate the three blocks with a blank line (comments optional).
- One Act per test. If you need two acts, it is two tests (or an explicit scenario test with a descriptive name).
- Keep Arrange short — extract builders/fixtures when it exceeds ~10 lines.

## One behaviour per test

- One reason to fail. Multiple `expect` calls are fine if they verify the same behaviour (e.g. fields of one result).
- Prefer `expect(result).toEqual({...})` over many property asserts.
- No branching (`if`, loops computing expectations) in tests; use `test.each` instead.
- Never assert on things the behaviour does not promise (log text, call order) unless that is the contract.

## Assertions

- Use the most specific matcher: `toHaveBeenCalledExactlyOnceWith` over `toHaveBeenCalled`, `toHaveLength(2)` over `.length).toBe(2)`, `toThrow(ValidationError)` over `toThrow()`.
- `toEqual` for values, `toBe` for primitives/identity, `toStrictEqual` when class/undefined props matter.
- Asymmetric matchers for non-deterministic fields (`expect.any(String)`) instead of stubbing ids.
- Every test must assert something. Consider config `expect.requireAssertions: true`.
- Errors: `await expect(p).rejects.toThrow(/msg/)`; sync: `expect(() => f()).toThrow()`. Never `try { ... } catch (e) { expect(e)... }` without `expect.assertions(1)`.
- Snapshots only for large, stable, reviewed output; inline snapshots for small values. Never update snapshots blindly (`-u`) — read the diff.

## What to mock and what not to

Mock at **boundaries you do not own or cannot make deterministic**:

| Mock | Do not mock |
|---|---|
| Network/HTTP (fetch, SDK clients) | The unit under test, or its private helpers |
| Time (`Date`, timers), randomness (`Math.random`, `crypto.randomUUID`) | Pure functions and value objects |
| Filesystem/processes in unit tests (use temp dirs in integration) | Data structures, parsing, validation libraries |
| Third-party services, email, payment, queues | Your own modules just to "isolate" — test them together |
| Expensive or slow modules (ML models, browsers) | Language/runtime features |
| Env vars / globals via `vi.stubEnv` / `vi.stubGlobal` | |

- Prefer dependency injection (pass `clock`, `http`, `logger`) over `vi.mock` of module paths.
- Prefer fakes (in-memory repo) over chains of `mockReturnValueOnce`.
- Assert outcomes (state, return values) before interactions; verify calls only when the call **is** the behaviour (e.g. "sends one email").
- Each mock must be reset between tests (`clearMocks` default; enable `restoreMocks`, `unstubGlobals`, `unstubEnvs`).
- Do not mock what you are testing through: if a test only checks that a mock returned what you told it to, delete it.
- Integration tests: real DB/containers via `globalSetup` + `provide`, no module mocks.

## Fake timers rules

1. Enable per test or in `beforeEach`; always restore in `afterEach(() => vi.useRealTimers())`.
2. Use the `*Async` variants (`advanceTimersByTimeAsync`, `runOnlyPendingTimersAsync`) whenever promises are involved.
3. Advance by the exact interval under test; avoid `runAllTimers` with intervals (infinite loop guard throws).
4. Set the clock explicitly: `vi.setSystemTime(new Date('2026-01-01T00:00:00Z'))`; fix `TZ` via config `env: { TZ: 'UTC' }`.
5. Never use real `setTimeout`/`sleep` to wait for something; use fake timers, `expect.poll`, or `vi.waitFor`.
6. Install fake timers **before** the code under test schedules timers (before creating the instance).
7. Keep `nextTick`/`queueMicrotask` real unless the test is about them.

## No shared mutable state

- No module-level `let` mutated by tests. Create fresh objects in each test or a `beforeEach`, or use `test.extend` fixtures (fresh per test by default).
- Tests must pass in any order and in isolation: verify with `vitest --sequence.shuffle` and `-t "<one test>"`.
- Clean up everything you create: temp dirs (`onTestFinished(() => rm(dir))`), servers, listeners, env, globals, spies.
- File/worker-scoped fixtures are shared — make them read-only or reset them in `beforeEach`.
- With `isolate: false` or `concurrent`, module state leaks across tests/files — keep modules stateless or reset explicitly.
- Concurrent tests: use the context `expect`, unique resource names (ports, DB schemas, temp paths).

## Async rules

- `await` every promise and every `expect(...).resolves/rejects` (unawaited ones fail in 5.0).
- No `done` callbacks; return/await promises.
- Pass `signal` from the test context to cancellable APIs.
- Never leave background work running after the test; use `detectAsyncLeaks` to find leaks.

## Flaky-test rules

1. A flaky test is a failing test. Reproduce first: `vitest run file -t "name" --repeats=50`, `--sequence.shuffle --sequence.seed=<seed>`, `--no-file-parallelism`, or `--maxWorkers=1` to rule out contention.
2. Common causes: real time/timeouts, order dependence, shared state, unawaited promises, port/file collisions, network, `Date.now()`/random, locale/TZ, relying on `Set`/object key order from async sources.
3. Fix the cause (inject clock, await, isolate state, poll for a condition). Do not just raise `testTimeout`.
4. `retry` is a last resort for genuinely nondeterministic external systems; scope it narrowly (`retry: { count: 2, condition: /ECONNRESET/ }`, or a `flaky` tag) and track it.
5. Never commit `.only`/`.skip` to silence failures; `allowOnly` is false on CI. Use `.todo` or `.fails` with an issue link.
6. Wait for conditions, not durations: `await expect.poll(() => getStatus()).toBe('ready')`.

## Test data

- Minimal and explicit: include only fields the behaviour depends on; build the rest with factories (`makeUser({ role: 'admin' })`).
- Deterministic: no `Math.random`, no current date without `setSystemTime`.
- Name magic values (`const EXPIRED = '2020-01-01'`).
- Large fixtures in files under `test/fixtures/`, loaded with `readFile` relative to `import.meta.dirname`.

## TDD: red-green-refactor

1. **Red** — write one small failing test for the next behaviour. Run only it: `vitest run src/x.test.ts -t "returns null"`. Confirm it fails **for the expected reason** (assertion, not a typo/import error).
2. **Green** — write the minimum production code to pass. Re-run; confirm it passes.
3. **Refactor** — clean up code and test with the suite green; re-run the file (watch mode: `vitest src/x.test.ts`).
4. Repeat. If you have been asked to commit, commit after each green step.
5. Bug fixes start with a test that reproduces the bug (red), then fix.
6. Never write production code without a failing test; never weaken an assertion to make a test pass.

## Review checklist

- [ ] Name states behaviour and condition.
- [ ] AAA, one act, one behaviour.
- [ ] Specific matchers; awaited async assertions.
- [ ] Mocks only at boundaries; restored after each test.
- [ ] No real time, network, randomness; TZ fixed.
- [ ] Passes alone, shuffled, and repeated.
- [ ] No `.only`, no stray `console.log`, no commented-out tests.

## Sources
- https://vitest.dev/guide/
- https://vitest.dev/guide/mocking
- https://vitest.dev/guide/test-context
- https://vitest.dev/guide/improving-performance

Verified against Vitest 5.0.5 on 2026-12-02.
