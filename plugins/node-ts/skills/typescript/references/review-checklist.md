# TypeScript review checklist

Scope: the checklist to run when reviewing TypeScript code (a diff, a PR, or a file). Go group by group; report each finding with file:line, the rule, and a concrete fix. The project's own conventions and lint config win over these defaults.

Applies to: TypeScript 7.0 (native `tsc`), with `since` versions back to 4.4

## Contents

- [How to report](#how-to-report)
- [1. Compiler strictness](#1-compiler-strictness)
- [2. any and unsafe casts](#2-any-and-unsafe-casts)
- [3. Type design](#3-type-design)
- [4. Exhaustiveness and control flow](#4-exhaustiveness-and-control-flow)
- [5. Async and resources](#5-async-and-resources)
- [6. Errors](#6-errors)
- [7. Boundaries and security](#7-boundaries-and-security)
- [8. Mutation and purity](#8-mutation-and-purity)
- [9. Modules and API surface](#9-modules-and-api-surface)
- [10. Naming and docs](#10-naming-and-docs)
- [11. Tests](#11-tests)
- [12. Performance of types and build](#12-performance-of-types-and-build)
- [Quick red-flag grep](#quick-red-flag-grep)
- [Sources](#sources)

## How to report

- Severity: **blocker** (bug, unsafety, broken API), **should** (likely bug or maintainability), **nit** (style).
- One finding per item: location, what is wrong, why, the fix (code if short).
- Do not flag what the formatter/linter already enforces unless the config is missing.
- Run (or ask to run) `tsc --noEmit` and the linter before reviewing by eye; do not report errors the compiler reports anyway.

## 1. Compiler strictness

- [ ] `strict: true` is on and not weakened by individual `strictX: false` overrides.
- [ ] `noUncheckedIndexedAccess`, `exactOptionalPropertyTypes`, `noImplicitOverride`, `noFallthroughCasesInSwitch`, `noImplicitReturns` considered (on for new code).
- [ ] `verbatimModuleSyntax` and `isolatedModules` on; `erasableSyntaxOnly` on if code runs via Node type stripping.
- [ ] No new `// @ts-ignore` or `// @ts-nocheck`; `// @ts-expect-error` has a reason after it.
- [ ] `skipLibCheck` not used to hide errors in the project's own `.d.ts` files.
- (tsconfig details: tsconfig.md.)

## 2. any and unsafe casts

- [ ] No explicit `any` in signatures, generics, or catch clauses. Use `unknown`, a generic, or a real type.
- [ ] No implicit `any` leaking from `JSON.parse`, `res.json()`, `req.body`, untyped libraries, `Promise.catch` reasons.
- [ ] No `as T` on external data; it must go through a schema parse (boundary-validation.md).
- [ ] No `as unknown as T` without a justifying comment.
- [ ] No non-null assertions (`x!`) where a check with an error message is possible; none on array index access.
- [ ] Type guards (`x is T`) actually check what they claim.
- [ ] No `Function`, `Object`, `{}` as types; use precise function types, `object`, `Record<string, unknown>`, or `NonNullable<unknown>`.

## 3. Type design

- [ ] Alternatives modelled as discriminated unions, not bags of optional fields and booleans.
- [ ] No `enum` / `const enum` / `namespace` with values in new code; union or `as const` object.
- [ ] IDs and units that must not mix use branded types.
- [ ] `satisfies` used for config/lookup objects instead of annotations that widen.
- [ ] Inputs typed as `readonly` where not mutated; data properties `readonly` by default.
- [ ] Optional vs `| undefined` intentional (exactOptionalPropertyTypes semantics).
- [ ] Exported functions have explicit return types.
- [ ] Overloads only where the return type depends on the argument.
- [ ] Generics are used (a type parameter appears at least twice or links input and output); no `<T>` that is used once.
- [ ] Type-level code is proportionate (advanced-types.md, "When to stop").

## 4. Exhaustiveness and control flow

- [ ] `switch` / if-chains over unions end in an exhaustive `never` check (`assertNever` or `satisfies never`).
- [ ] `Record<Union, ...>` lookup tables used where every member must be covered.
- [ ] No unreachable branches hidden by casts; no fallthrough without comment.
- [ ] Equality checks against `null`/`undefined` are explicit (`=== undefined`) or intentionally `== null`; no truthiness checks on numbers/strings where `0`/`""` are valid.
- [ ] `??` used for defaults rather than `||` when `0`, `""`, or `false` are valid values.

## 5. Async and resources

- [ ] No floating promises; fire-and-forget is `void p.catch(...)` with handling.
- [ ] No `async` callbacks passed to `forEach`, `addEventListener`, `setInterval` or other `void`-returning slots.
- [ ] Independent awaits run concurrently (`Promise.all`); large fan-outs are bounded.
- [ ] Long-running async APIs accept and forward an `AbortSignal`; timeouts use `AbortSignal.timeout`.
- [ ] Resources (file handles, sockets, locks, temp dirs, listeners, timers) released via `using` / `await using` / `try...finally`.
- [ ] No async work started in constructors; static async factories instead.
- [ ] `return await` inside `try` blocks where the rejection should be caught.
- (Details: async-and-resources.md.)

## 6. Errors

- [ ] Only `Error` instances thrown/rejected; subclasses set `name`.
- [ ] Wrapped errors keep the original via `{ cause }`.
- [ ] `catch` variables treated as `unknown` and narrowed; no `(e as Error).message`.
- [ ] No empty `catch` blocks without a comment; no catch-log-continue in a broken state.
- [ ] Expected failures returned or thrown consistently within the module (Result vs throw).
- [ ] Error messages state what failed with identifying values and contain no secrets.
- [ ] Callers branch on class/`name`/`code`, not on message text.
- (Details: error-handling.md.)

## 7. Boundaries and security

- [ ] All untrusted input (env, HTTP, CLI, files, queues, third-party responses) parsed with a schema at the edge.
- [ ] Types inferred from schemas, not duplicated by hand.
- [ ] `process.env` read in one config module, not scattered.
- [ ] No string-built SQL/shell commands from input; parameterized queries, `execFile` with an args array.
- [ ] Paths from input resolved and confined to a base directory.
- [ ] No prototype-pollution-prone merges of untrusted objects (`Object.assign({}, input)` into config, `__proto__` keys); use schema output or `Object.create(null)` maps / `Map`.
- [ ] Secrets not logged or included in errors.

## 8. Mutation and purity

- [ ] Functions do not mutate their parameters (`sort`, `reverse`, `splice`, `push`, property assignment) unless that is the documented purpose; use `toSorted`, `toReversed`, spread.
- [ ] No module-level mutable state shared across requests unless deliberate and documented.
- [ ] No work at import time (I/O, timers, env reads, global listeners).
- [ ] Shared default objects are not mutated (`const defaults = Object.freeze({...})`).

## 9. Modules and API surface

- [ ] Named exports only (except where a tool requires default).
- [ ] No new deep barrel files; internal imports use direct paths.
- [ ] Type-only imports use `import type` / `type` modifiers.
- [ ] Relative specifiers include the extension (`.js`, or `.ts` with `rewriteRelativeImportExtensions`); built-ins use `node:`.
- [ ] No new circular imports.
- [ ] Every new export is intentional; internal helpers are not exported from the entry point.
- [ ] Changes to anything reachable from `package.json` `exports` are classified by semver (tsdoc-and-declarations.md); breaking changes flagged.
- [ ] `exports` entries list `types` first.

## 10. Naming and docs

- [ ] Casing per naming-conventions.md; no `I`/`T` prefixes, no Hungarian notation.
- [ ] Booleans read as predicates (`is`/`has`/`can`/`should`).
- [ ] Units in names for numbers without branded types (`timeoutMs`).
- [ ] Files kebab-case, named after the main export.
- [ ] Public APIs have TSDoc with summary, `@param`, `@returns`, `@throws`, and `@deprecated` with replacement where relevant.
- [ ] Comments explain why, not what; no stale or commented-out code.

## 11. Tests

- [ ] New behaviour has tests, including the failure paths (thrown errors, rejected promises, validation issues).
- [ ] Tests assert on behaviour and error class/code, not on private internals or message substrings only.
- [ ] Async tests `await` their assertions (`await expect(p).rejects.toThrow(NotFoundError)`).
- [ ] Complex public types have type tests (`expectTypeOf`, `*.test-d.ts`).
- [ ] No `any`/casts in tests that would hide type regressions in the API under test (test doubles may use `satisfies Partial<T>` or typed factories).
- [ ] Timers, randomness and the clock are controlled; no real network in unit tests.
- (Runner details: the `vitest` skill.)

## 12. Performance of types and build

- [ ] No huge unions or recursive conditional types in hot paths of the API (slow editors, TS2589/TS2590).
- [ ] Large object types are named interfaces, not repeated intersections.
- [ ] Declaration output is self-contained (no inferred types from private dependencies; `isolatedDeclarations` clean for libraries).
- [ ] Check time regressions investigated with `tsc --extendedDiagnostics` (compiler-cli.md).

## Quick red-flag grep

```text
: any   as any   as unknown as   !.   !;   @ts-ignore   enum    namespace    export default
JSON.parse(   .json()   process.env.   catch (e: any)   new Promise(async   .forEach(async
```

## Sources
- https://www.typescriptlang.org/tsconfig/
- https://typescript-eslint.io/rules/
- https://google.github.io/styleguide/tsguide.html
- https://cheatsheetseries.owasp.org/cheatsheets/Nodejs_Security_Cheat_Sheet.html
- https://www.semver-ts.org/

Verified against TypeScript 7.0.2 on 2026-12-02.
