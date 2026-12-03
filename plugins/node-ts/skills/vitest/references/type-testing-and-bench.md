# Type testing and benchmarks

Scope: compile-time type tests (`expectTypeOf`, `assertType`, typecheck mode) and benchmarking with the `bench` test-context fixture (rewritten in 5.0).

Applies to: Vitest 5.0.5 (Vite >= 6.4, Node >= 22.12)

## Contents
- Type assertions
- Typecheck mode
- Benchmarks (5.0 API)
- Benchmark config and CLI

## Type assertions

```ts
// src/api.test-d.ts
import { expectTypeOf, assertType, test } from 'vitest'
import { createClient, type Client } from './api'

test('createClient types', () => {
  expectTypeOf(createClient).toBeFunction()
  expectTypeOf(createClient).parameter(0).toEqualTypeOf<{ baseUrl: string }>()
  expectTypeOf(createClient({ baseUrl: '' })).toEqualTypeOf<Client>()
  expectTypeOf<Client['get']>().returns.resolves.toExtend<{ status: number }>()
  expectTypeOf({ a: 1 }).toHaveProperty('a').toBeNumber()
  expectTypeOf<string>().not.toEqualTypeOf<number>()

  assertType<string>(createClient({ baseUrl: '' }).name)
  // @ts-expect-error baseUrl is required
  assertType(createClient({}))
})
```
| API | Meaning |
|---|---|
| `toEqualTypeOf<T>()` | exact type equality (preferred) |
| `toExtend<T>()` / `toMatchObjectType<T>()` | assignable to / strict check on an object subset (`toMatchTypeOf` is deprecated since expect-type 1.2) |
| `toBeString/Number/Boolean/BigInt/Symbol/Function/Object/Array/Null/Undefined/Nullable/Void/Any/Unknown/Never()` | kind checks |
| `.parameter(n)`, `.parameters`, `.returns`, `.resolves`, `.items`, `.instance`, `.constructorParameters`, `.thisParameter`, `.guards`, `.asserts`, `.toHaveProperty(k)`, `.pick<K>()`, `.omit<K>()`, `.extract<T>()`, `.exclude<T>()` | navigate / narrow |
| `.not` | negate |
| `.branded.toEqualTypeOf<T>()` | deep equality for intersections/complex types |
| `toBeCallableWith(...)`, `toBeConstructibleWith(...)` | call/construct checks |
| `assertType<T>(value)` | value must be assignable to `T`; combine with `// @ts-expect-error` for negative tests |

- `expectTypeOf` comes from the `expect-type` package (1.4 at this version); at runtime it is a no-op.
- Without typecheck mode these assertions only fail when you run `tsc`.

## Typecheck mode

```ts
test: {
  typecheck: {
    enabled: true,                          // or CLI --typecheck
    include: ['**/*.{test,spec}-d.?(c|m)[jt]s?(x)'],  // default
    tsconfig: './tsconfig.test.json',
    checker: 'tsc',                         // or 'vue-tsc'
    ignoreSourceErrors: false,              // true: only errors inside test files fail
    only: false,                            // CLI --typecheck.only: run only type tests
  },
}
```
- Type test files are **statically analysed**, not executed — runtime code in them does not run.
- Errors are reported as failed tests with locations. `allowJs`, `build`, `spawnTimeout` (default 10000 ms) also exist.
- Run in CI: `vitest run --typecheck` (types + runtime) or `vitest run --typecheck.only`.
- Keep type tests in a dedicated project if regular tests use a different tsconfig.

## Benchmarks (5.0 API)

The top-level `bench` export, `bench.skip/only/todo`, `benchmark.reporters`, `benchmark.outputFile`, `benchmark.compare` / `--compare`, `benchmark.outputJson` / `--outputJson` were **removed in 5.0**. `bench` is now a fixture on the test context.

```ts
// src/parse.bench.ts  (must match benchmark.include, default **/*.{bench,benchmark}.?(c|m)[jt]s?(x))
import { expect, test } from 'vitest'

test('parse is fast', async ({ bench }) => {
  await bench('parse', () => { parse(input) }).run()
})

test('fast-json beats JSON.parse', async ({ bench }) => {
  const result = await bench.compare(
    bench('JSON.parse', () => { JSON.parse(input) }),
    bench('fast', () => { fastParse(input) }),
    { iterations: 100, time: 1000 },            // optional run options (tinybench)
  )
  expect(result.get('fast')).toBeFasterThan(result.get('JSON.parse'), { delta: 0.1 })
})

test('no regression vs stored baseline', async ({ bench }) => {
  await bench.compare(
    bench('current', { writeResult: './benchmarks/parse.json' }, () => parse(input)),
    bench.from('baseline', './benchmarks/baseline.json'),
  )
})
```
- `bench(name, fn)` / `bench(name, options, fn)`: options include per-benchmark hooks (`beforeEach`, `beforeAll`, ...) plus `writeResult` (path, `${projectName}` substituted) and `perProject`.
- `bench.compare` runs registrations interleaved and prints a table; returns storage with `.get(name)`.
- `bench.from(name, pathOrFn)` replays stored results without running.
- Matchers: `toBeFasterThan(other, { delta })`, `toBeSlowerThan(other, { delta })` (mean latency).
- Test features apply: fixtures, hooks, `retry`, `-t` filtering, `test.skip/only`.
- The `bench` fixture throws in files that do not match `benchmark.include`.
- Microbenchmarks are noisy: run on idle machines, compare relative numbers, avoid hard thresholds on shared CI.

## Benchmark config and CLI

```ts
test: {
  benchmark: {
    include: ['**/*.{bench,benchmark}.?(c|m)[jt]s?(x)'],
    exclude: ['**/node_modules/**', '**/.git/**'],
    enabled: false,          // true: run benchmarks after regular tests in `vitest`
    retainSamples: false,
    provider: undefined,     // experimental: path to a module default-exporting a BenchmarkProvider
  },
}
```
- `vitest` ignores benchmark files by default; `vitest bench [filters]` runs only benchmarks (coverage disabled); `vitest bench -t JSON` filters.
- Output appears in `default` and `json` reporters (5.0); JSON: `vitest bench --reporter=json --outputFile=bench.json`.

## Sources
- https://vitest.dev/guide/testing-types
- https://vitest.dev/api/expect-typeof
- https://vitest.dev/api/assert-type
- https://vitest.dev/config/typecheck
- https://vitest.dev/guide/benchmarking
- https://vitest.dev/guide/migration
- https://github.com/mmkal/expect-type

Verified against Vitest 5.0.5 on 2026-12-02.
