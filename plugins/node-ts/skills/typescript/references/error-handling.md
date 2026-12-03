# Error handling

Scope: defining, throwing, catching, wrapping and reporting errors in TypeScript on Node.js 24.

Applies to: TypeScript 7.0 (native `tsc`), with `since` versions back to 4.4

## Contents

- [Decision: throw or return](#decision-throw-or-return)
- [Error subclasses](#error-subclasses)
- [cause (ES2022)](#cause-es2022)
- [AggregateError and SuppressedError](#aggregateerror-and-suppressederror)
- [Catching: unknown and narrowing](#catching-unknown-and-narrowing)
- [Never throw non-Errors](#never-throw-non-errors)
- [Wrapping at boundaries](#wrapping-at-boundaries)
- [Result types](#result-types)
- [Messages](#messages)
- [Anti-patterns](#anti-patterns)
- [Sources](#sources)

## Decision: throw or return

| Situation | Do |
|---|---|
| Programmer bug, broken invariant, impossible state | `throw` (let it crash or reach a top-level handler) |
| Expected, domain-level failure the caller must handle (not found, validation failed, conflict, rate limited) | Return a `Result` / discriminated union, or throw a specific subclass that callers are documented to catch; pick one per module and be consistent |
| Infrastructure failure (network, disk, DB) | Throw a typed error wrapping the original via `cause` |
| Many independent failures | `AggregateError` or a `Result` with an `errors` array |
| Cancellation | Let the `AbortError` / `signal.reason` propagate; do not wrap it as a generic failure |

Rule of thumb: if most callers will branch on the failure, return it; if most callers will just propagate it, throw it.

## Error subclasses

```ts
export class NotFoundError extends Error {
  override readonly name = "NotFoundError";
  readonly resource: string;

  constructor(resource: string, options?: ErrorOptions) {
    super(`${resource} not found`, options);
    this.resource = resource;
  }
}

export class ConfigError extends Error {
  override readonly name = "ConfigError";
  readonly key: string;
  constructor(message: string, key: string, options?: ErrorOptions) {
    super(message, options);
    this.key = key;
  }
}
```

- Always set `name` (as an `override readonly` class field); stack traces and logs show it, and `noImplicitOverride` requires `override` (TS4114).
- Forward `options` (`ErrorOptions`, i.e. `{ cause }`) to `super`.
- Add structured fields (`resource`, `key`, `statusCode`) instead of encoding data in the message.
- With `target` >= ES2015 `instanceof` works for subclasses; no `Object.setPrototypeOf` hack needed.
- `instanceof` fails across realms (vm, worker, duplicated package copies). For cross-package checks, also allow a `code` string: `readonly code = "ERR_NOT_FOUND"`, and guard with `isNotFoundError(e)`.
- A `code` property in `ERR_UPPER_SNAKE` mirrors Node's own errors and survives serialization.
- Keep the hierarchy shallow: one base per package (`AppError`) at most, then leaf classes.
- Do not use parameter properties (`constructor(readonly key: string)`): they are not erasable syntax and fail under `erasableSyntaxOnly`. Declare the field and assign it, as above.

## cause (ES2022)

```ts
try {
  return JSON.parse(await readFile(path, "utf8")) as unknown;
} catch (error) {
  throw new ConfigError(`Cannot read config file ${path}`, "file", { cause: error });
}
```

- `cause` is typed `unknown` (lib `es2022.error`). Node prints the cause chain in uncaught error output.
- Preserve the original error; never replace it with a message string.

## AggregateError and SuppressedError

```ts
const results = await Promise.allSettled(tasks.map((t) => t.run()));
const errors = results.filter((r) => r.status === "rejected").map((r) => r.reason);
if (errors.length > 0) throw new AggregateError(errors, `${errors.length} of ${tasks.length} tasks failed`);
```

- `Promise.any` rejects with `AggregateError` when all inputs reject.
- `AggregateError(errors, message?, options?)` accepts `{ cause }` (ES2022).
- `SuppressedError` (lib `esnext.disposable`) is thrown when a `using` disposal fails while another error is in flight: `.error` is the disposal error, `.suppressed` the original. Check both when debugging (see async-and-resources.md).

## Catching: unknown and narrowing

`useUnknownInCatchVariables` (since 4.4; part of `strict`) types the catch variable as `unknown`. Narrow before use.

```ts
// Bad
try { await save(); } catch (e: any) { log(e.message); }   // any leaks
try { await save(); } catch (e) { log((e as Error).message); } // cast lies for thrown strings

// Good
try {
  await save();
} catch (error) {
  if (error instanceof NotFoundError) return undefined;     // expected: handle
  throw new Error("Saving the user failed", { cause: error }); // unexpected: wrap and rethrow
}
```

Helpers:

```ts
export function toError(value: unknown): Error {
  if (value instanceof Error) return value;
  return new Error(typeof value === "string" ? value : "Non-Error thrown", { cause: value });
}

export function hasCode(value: unknown, code: string): value is Error & { code: string } {
  return value instanceof Error && "code" in value && value.code === code;
}

if (hasCode(error, "ENOENT")) return defaults; // Node system errors carry code
```

- `catch (e: unknown)` annotation is allowed and equivalent; only `any` or `unknown` annotations are legal.
- Optional catch binding (`catch { ... }`) when the error is irrelevant (and you are sure it is the error you expect).
- Catch narrowly: wrap only the statement that can fail, not the whole function.
- Promise `.catch((reason) => ...)`: `reason` is `any` in lib typings; treat it as `unknown` explicitly: `.catch((reason: unknown) => ...)`.

## Never throw non-Errors

```ts
throw "not found";                    // Bad: no stack, no name, breaks instanceof
throw { code: 404 };                  // Bad
return Promise.reject("timeout");     // Bad
throw new NotFoundError("user 42");   // Good
return Promise.reject(new Error("Timed out"));
```

Lint with `only-throw-error` and `prefer-promise-reject-errors` (see the `oxlint` skill).

## Wrapping at boundaries

Translate errors once, at layer boundaries, so callers see errors in their own vocabulary.

| Boundary | Translate |
|---|---|
| Data access (DB driver, HTTP client) | Driver error → `NotFoundError`, `ConflictError`, `UpstreamError` with `cause` |
| HTTP handler | Domain error → status code + safe JSON body; log the full chain server-side |
| CLI entry | Error → message on stderr + `process.exitCode = 1`; full stack only with `--verbose` |
| Process top level | `process.on("uncaughtException" / "unhandledRejection")`: log and exit; never resume |

```ts
// HTTP edge
function toHttp(error: unknown): { status: number; body: { error: string } } {
  if (error instanceof NotFoundError) return { status: 404, body: { error: error.message } };
  if (error instanceof ValidationError) return { status: 400, body: { error: error.message } };
  logger.error({ err: error }, "unhandled");
  return { status: 500, body: { error: "Internal error" } }; // never leak internals or stacks
}
```

Do not wrap in every function; wrapping without adding context just lengthens the chain.

## Result types

```ts
export type Result<T, E = Error> =
  | { readonly ok: true; readonly value: T }
  | { readonly ok: false; readonly error: E };

export const ok = <T>(value: T): Result<T, never> => ({ ok: true, value });
export const err = <E>(error: E): Result<never, E> => ({ ok: false, error });

type ParsePortError = { kind: "not-a-number"; raw: string } | { kind: "out-of-range"; value: number };

export function parsePort(raw: string): Result<number, ParsePortError> {
  const value = Number(raw);
  if (!Number.isInteger(value)) return err({ kind: "not-a-number", raw });
  if (value < 1 || value > 65_535) return err({ kind: "out-of-range", value });
  return ok(value);
}

const r = parsePort(process.env.PORT ?? "");
if (!r.ok) { /* r.error is ParsePortError; switch on r.error.kind exhaustively */ }
```

- Error type in a Result can be a plain discriminated union (cheap, serializable) or an `Error` subclass (has a stack).
- Schema libraries already return Result-like values (`safeParse`, Standard Schema `issues`), see boundary-validation.md.
- Do not adopt a full functional library just for this; a 10-line type is enough unless the codebase already uses one.
- Do not mix: a function that returns `Result` should not also throw for the same failure class.

## Messages

- Sentence fragment that states what failed, with the identifying value: `Cannot open config file /etc/app.json`, `User 42 not found`, `Expected port between 1 and 65535, got 70000`.
- Start with a capital letter (or match the codebase); no trailing period; no "Error:" prefix (the name already says it).
- Include what was expected and what was received for validation errors.
- No secrets, tokens, passwords or full request bodies in messages; they end up in logs.
- Message is for humans; branch on `name`, `code`, or class, never on message text.

## Anti-patterns

- Empty `catch {}` that swallows errors. If deliberate, comment why.
- `catch (e) { console.log(e); }` then continuing in a broken state.
- `catch (e) { throw e; }` (useless) or `throw new Error(e.message)` (drops stack and cause).
- Returning `null` for failures that need a reason.
- `process.exit()` inside library code.
- Checking `error.message.includes("...")`.

## Sources
- https://developer.mozilla.org/en-US/docs/Web/JavaScript/Reference/Global_Objects/Error
- https://developer.mozilla.org/en-US/docs/Web/JavaScript/Reference/Global_Objects/Error/cause
- https://developer.mozilla.org/en-US/docs/Web/JavaScript/Reference/Global_Objects/AggregateError
- https://developer.mozilla.org/en-US/docs/Web/JavaScript/Reference/Global_Objects/SuppressedError
- https://www.typescriptlang.org/tsconfig/#useUnknownInCatchVariables
- https://www.typescriptlang.org/tsconfig/#noImplicitOverride
- https://nodejs.org/api/errors.html
- https://typescript-eslint.io/rules/only-throw-error/

Verified against TypeScript 7.0.2 on 2026-12-02.
