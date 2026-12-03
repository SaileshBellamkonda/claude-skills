# Naming conventions

Scope: how to name identifiers, files, folders and tests in TypeScript code for Node.js ESM projects.

Applies to: TypeScript 7.0 (native `tsc`), with `since` versions back to 4.4

## Contents

- [Identifier casing](#identifier-casing)
- [Booleans, async, handlers](#booleans-async-handlers)
- [Types and type parameters](#types-and-type-parameters)
- [Acronyms and abbreviations](#acronyms-and-abbreviations)
- [Units in names](#units-in-names)
- [Files and folders](#files-and-folders)
- [Tests](#tests)
- [Anti-patterns](#anti-patterns)
- [Sources](#sources)

## Identifier casing

| Kind | Case | Good | Bad |
|---|---|---|---|
| Local variable, parameter | camelCase | `retryCount`, `userId` | `RetryCount`, `user_id` |
| Function, method | camelCase, verb first | `parseConfig()`, `sendInvoice()` | `config()`, `Invoice_Send()` |
| Class | PascalCase, noun | `HttpClient`, `UserRepository` | `httpClient`, `UserRepositoryClass` |
| Interface, type alias | PascalCase, noun | `User`, `CacheOptions` | `IUser`, `UserT`, `TUser`, `userType` |
| Type parameter | `T`, `K`, `V`, or `TName` PascalCase with `T` prefix when there are several or meaning is not obvious | `T`, `TInput`, `TKey` | `t`, `INPUT`, `Type1` |
| Module-level true constant (primitive, never changes, config-like) | UPPER_SNAKE_CASE or camelCase (pick one per codebase) | `MAX_RETRIES = 5` | `maxretries` |
| `const` holding an object, function or derived value | camelCase | `const defaultOptions = {...}` | `const DEFAULT_OPTIONS_OBJECT = {...}` for mutable-looking data |
| Enum-like `as const` object | PascalCase object, PascalCase keys | `LogLevel.Warn` | `LOG_LEVEL.warn`, `logLevels.WARN` |
| Union of string literals | lowercase or kebab values | `type Status = "active" \| "suspended"` | `"ACTIVE" \| "Suspended"` mixed |
| Private class member | `#name` (runtime private) or `private name`; no leading `_` | `#cache`, `private cache` | `_cache`, `m_cache` |
| Unused binding | leading `_` | `(_req, res) => ...` | `(unusedReq, res)` |
| Generic `Symbol` keys / well-known | camelCase | `const kInternal = Symbol("internal")` (a `k` prefix is a Node core habit; acceptable but optional) | |
| Event name strings | kebab-case or lowercase | `"connection-closed"`, `"close"` | `"ConnectionClosed"` |

Rules:
- Prefer `#private` fields for real encapsulation; `private` is compile-time only and visible at runtime.
- `UPPER_SNAKE_CASE` only for values that are literal, immutable and module-scoped. A `const` that holds a computed or mutable value is camelCase.
- Never name two exports so they differ only in case (`user` and `User`) unless one is a type and the other its schema/value of the same concept (see below).

### Type and value with the same name

Allowed and idiomatic when a value and a type describe one concept:

```ts
export const LogLevel = { Debug: "debug", Info: "info", Warn: "warn" } as const;
export type LogLevel = (typeof LogLevel)[keyof typeof LogLevel];

export const User = z.object({ id: z.string() }); // schema
export type User = z.infer<typeof User>;          // inferred type
```

If the codebase prefers distinct names, use `UserSchema` + `User`. Pick one style per project.

## Booleans, async, handlers

| Kind | Pattern | Good | Bad |
|---|---|---|---|
| Boolean variable/property | `is`, `has`, `can`, `should`, `was`, `needs` | `isReady`, `hasChildren`, `canRetry`, `shouldFlush` | `ready` (ambiguous: noun or verb?), `flag`, `notDisabled` |
| Boolean-returning function | same prefixes, or a predicate verb | `isValidPort(n)`, `hasPermission(u, p)` | `checkPort(n)` returning boolean |
| Type guard | `isX` returning `value is X` | `isNotFoundError(e): e is NotFoundError` | `notFound(e): boolean` |
| Assertion function | `assertX` returning `asserts value is X` | `assertDefined(v)` | `ensure(v)` |
| Async function | verb describing the work, no `Async` suffix by default | `fetchUser()`, `loadConfig()` | `fetchUserAsync()`, `getUserPromise()` |
| Sync twin of an async API | `Sync` suffix on the sync one (Node style) | `readConfig()` + `readConfigSync()` | `readConfigAsync()` + `readConfig()` |
| Event handler (function you pass) | `handleX` / `onX` | `handleClose`, `onMessage` prop | `closeFn`, `cb2` |
| Callback prop/option | `onX` | `{ onProgress, onError }` | `{ progressCallback }` |
| Factory | `createX` | `createServer()` | `newServer()`, `serverFactory()` |
| Converter | `toX` / `fromX` / `xToY` | `toJson()`, `fromRow()` | `convert()` |
| Getter that computes or does I/O | `getX`, `fetchX`, `loadX`, `readX` | `loadUser()` (I/O) vs `user` getter (cheap) | getter that performs I/O |

Positive names only: `isEnabled`, not `isNotDisabled`.

## Types and type parameters

- No `I` prefix on interfaces, no `T`/`Type` suffix or prefix on types: `User`, not `IUser`, `UserType`, `TUser`.
- Suffixes that carry meaning are fine: `Options`, `Config`, `Props`, `Result`, `Error`, `Event`, `Handler`, `Schema`.
- Type parameters: single letters for simple, conventional roles (`T` element, `K` key, `V` value, `E` error, `R` return). Use `TName` once there are several or the role is not obvious:

```ts
// Good
function mapValues<K extends PropertyKey, V, R>(obj: Record<K, V>, fn: (v: V) => R): Record<K, R>;
function createStore<TState, TAction extends { type: string }>(...): Store<TState, TAction>;

// Bad: meaningless or colliding with real types
function createStore<A, B>(...): Store<A, B>;
function wrap<Input>(x: Input): Input; // reads like a concrete type named Input
```

- Error subclasses end in `Error`: `NotFoundError`, `ConfigError`.
- Discriminant property: `kind` or `type` (pick one per codebase), values lowercase/kebab: `{ kind: "circle" }`.

## Acronyms and abbreviations

- Treat acronyms as words: `HttpClient`, `parseJson`, `userId`, `xmlToHtml`, `apiUrl`. Not `HTTPClient`, `parseJSON`, `userID`.
  - Exception: platform names you must match (`XMLHttpRequest`, `URL`, `JSON`, `URLSearchParams`).
  - Two-letter acronyms follow the same rule (`IoError`, `dbUrl`), for consistency.
- Spell words out: `request` not `rq`, `configuration` or `config` (well-known abbreviation, fine), `index` or `i` in a short loop.
- Allowed well-known short forms: `id`, `url`, `uri`, `api`, `db`, `fs`, `io`, `ms`, `ctx`, `req`/`res` (HTTP handlers), `err` (in a catch or callback), `i`/`j` (loop indexes), `acc` (reducers).
- No single-letter names outside tiny lambdas, loop indexes and type parameters.

## Units in names

Put the unit in the name when the type does not carry it.

| Good | Bad |
|---|---|
| `timeoutMs`, `delaySeconds`, `ttlSec` | `timeout`, `delay` |
| `sizeBytes`, `maxBodyKiB` | `size`, `maxBody` |
| `widthPx`, `angleRad` | `width`, `angle` |
| `createdAt: Date` or `createdAtMs: number` (epoch ms) | `created: number` |

Alternative: a branded type (`type Milliseconds = number & { readonly __unit: "ms" }`), see type-design.md.

## Files and folders

- Files and folders: kebab-case, lowercase: `user-repository.ts`, `http-client.ts`, `src/rate-limit/`.
  - Avoids case-sensitivity bugs (macOS/Windows case-insensitive, Linux CI case-sensitive) and matches npm package naming.
- Name the file after the main export concept: `parse-config.ts` exports `parseConfig`; `user-repository.ts` exports `UserRepository`.
- Optional role suffixes with a dot only if the codebase already uses them: `user.service.ts`, `user.schema.ts`. Do not mix styles.
- Declaration files: `*.d.ts` (ambient/handwritten); ESM-only/CJS-only variants: `.mts` / `.cts` → emit `.mjs` / `.cjs`.
- Entry points: `index.ts` only as a package entry or deliberate public module (see module-layout.md), not in every folder.
- Avoid names that shadow Node built-ins or common packages: `events.ts`, `path.ts`, `util.ts` are legal but confusing; prefer `domain-events.ts`, `path-utils.ts`. Avoid grab-bag names (`utils.ts`, `helpers.ts`, `misc.ts`) that grow forever.

## Tests

| Item | Convention |
|---|---|
| Unit test file | `<module>.test.ts` beside the module or under `test/` mirroring `src/` |
| Type-level test | `<module>.test-d.ts` (Vitest typecheck convention) |
| Integration/e2e | `<feature>.int.test.ts` / `<flow>.e2e.test.ts` or a separate folder; pick one |
| Fixtures | `__fixtures__/` or `fixtures/` with kebab-case files |
| `describe` | the unit under test: `describe("parseConfig", ...)` |
| `it`/`test` | behaviour in plain words: `it("rejects a port above 65535")` | not `it("works")`, `it("test 1")` |

For test runner config, see the `vitest` skill.

## Anti-patterns

- Hungarian notation: `strName`, `arrUsers`, `bIsReady`, `fnCallback`, `objConfig`. The type system carries the type; use `name`, `users`, `isReady`, `callback`, `config`.
- Type in the name when it adds nothing: `userList: User[]` → `users`; `nameString` → `name`. Keep it when it disambiguates two forms of one thing: `userMap` vs `users`, `rawBody` vs `body`.
- Negated booleans (`isNotValid`), noise words (`data`, `info`, `manager`, `helper`, `obj`, `thing`), numbered names (`user2`).
- Abbreviated domain names that only the author understands (`custAcctBal` → `customerAccountBalance`).
- Encoding visibility in names (`_privateMethod`) instead of `#` or `private`.

## Sources
- https://google.github.io/styleguide/tsguide.html#naming
- https://typescript-eslint.io/rules/naming-convention/
- https://www.typescriptlang.org/docs/handbook/2/classes.html#member-visibility
- https://developer.mozilla.org/en-US/docs/Web/JavaScript/Reference/Classes/Private_properties
- https://vitest.dev/guide/testing-types

Verified against TypeScript 7.0.2 on 2026-12-02.
