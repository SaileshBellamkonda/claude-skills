# Type design

Scope: choosing and shaping types in application and library code so that illegal states are unrepresentable and the compiler catches mistakes.

Applies to: TypeScript 7.0 (native `tsc`), with `since` versions back to 4.4

## Contents

- [type vs interface](#type-vs-interface)
- [unknown over any](#unknown-over-any)
- [Discriminated unions and exhaustiveness](#discriminated-unions-and-exhaustiveness)
- [Branded (opaque) types](#branded-opaque-types)
- [satisfies (since 4.9)](#satisfies-since-49)
- [Readonly and immutability](#readonly-and-immutability)
- [No enums: use unions or `as const` objects](#no-enums-use-unions-or-as-const-objects)
- [Optional properties and exactOptionalPropertyTypes (since 4.4)](#optional-properties-and-exactoptionalpropertytypes-since-44)
- [Casts and non-null assertions](#casts-and-non-null-assertions)
- [Overloads vs unions](#overloads-vs-unions)
- [Return types on exported functions](#return-types-on-exported-functions)
- [Narrowing helpers](#narrowing-helpers)
- [Sources](#sources)

## type vs interface

| Use | For |
|---|---|
| `interface` | Object shapes that are extended (`extends`) or implemented by classes; public library object types (better error messages, cached by name, declaration merging available) |
| `type` | Unions, intersections of non-objects, tuples, mapped/conditional types, function types, aliases of primitives, brands |

- Pick one default for plain object shapes per codebase and stay consistent. Do not mix for no reason.
- `interface A extends B` reports conflicts; `type A = B & C` silently produces `never` members on conflicts. Prefer `extends` for object inheritance.
- Declaration merging is a feature for augmenting globals/modules (`declare module "x" { interface ... }`); in your own code it is usually an accident. Do not declare the same interface twice.

```ts
interface Animal { readonly name: string }
interface Dog extends Animal { bark(): void }          // good: extension
type Shape = Circle | Square;                          // good: union
type Handler = (event: AppEvent) => Promise<void>;     // good: function type
```

## unknown over any

- `any` disables checking and spreads: `const x: any; const y = x.a.b` gives `any` everywhere downstream.
- `unknown` forces narrowing before use. Use it for: untrusted input, `JSON.parse` output, `catch` variables, generic "anything" parameters.
- Accept `unknown` when a function inspects any value; never accept `any` in a public signature.
- Constraint "any function": `(...args: never[]) => unknown`; "any object": `object` or `Record<string, unknown>`; "any constructor": `abstract new (...args: never[]) => unknown`.

```ts
// Bad
function log(value: any) { console.log(value.toUpperCase()); } // runtime crash for numbers

// Good
function log(value: unknown): void {
  console.log(typeof value === "string" ? value.toUpperCase() : String(value));
}
```

If an `any` is unavoidable (an untyped dependency), contain it: convert to `unknown` or a validated type at the first line that touches it (see boundary-validation.md). Lint with `no-explicit-any` and the `no-unsafe-*` family (see the `oxlint` skill).

## Discriminated unions and exhaustiveness

Model alternatives as a union with a literal discriminant instead of optional fields and flags.

```ts
// Bad: 2^3 combinations, most invalid
interface Request { loading?: boolean; data?: User; error?: Error }

// Good
type RequestState =
  | { readonly status: "idle" }
  | { readonly status: "loading" }
  | { readonly status: "success"; readonly data: User }
  | { readonly status: "error"; readonly error: Error };
```

Exhaustive switch with `never`:

```ts
function assertNever(value: never, message = "Unexpected value"): never {
  throw new Error(`${message}: ${JSON.stringify(value)}`);
}

function render(state: RequestState): string {
  switch (state.status) {
    case "idle": return "";
    case "loading": return "Loading";
    case "success": return state.data.name;
    case "error": return state.error.message;
    default: return assertNever(state); // compile error here when a new variant is added
  }
}
```

- Also usable with `satisfies never` on the variable: `default: state satisfies never; throw ...`.
- Lookup tables: `Record<RequestState["status"], string>` forces every key.
- Destructuring the discriminant into a `const` still narrows (since 4.6); narrowing through `const` aliases of conditions works (since 4.4).

## Branded (opaque) types

Prevent mixing structurally identical primitives (IDs, units, validated strings).

```ts
declare const brand: unique symbol;
export type Brand<T, B extends string> = T & { readonly [brand]: B };

export type UserId = Brand<string, "UserId">;
export type OrderId = Brand<string, "OrderId">;
export type Milliseconds = Brand<number, "Milliseconds">;

// The only way in: a constructor that validates.
export function toUserId(raw: string): UserId {
  if (!/^u_[a-z0-9]{12}$/.test(raw)) throw new TypeError(`Invalid user id: ${raw}`);
  return raw as UserId; // the one sanctioned cast, inside the constructor
}

declare function loadOrder(id: OrderId): Promise<Order>;
loadOrder(toUserId("u_abc123def456")); // error: UserId is not OrderId
```

- Brands are compile-time only; the value is still a plain string at runtime.
- Schema libraries can produce brands from validation (Zod: `.brand<"UserId">()`), see boundary-validation.md.

## satisfies (since 4.9)

Checks that a value conforms to a type without widening the inferred type.

```ts
type Route = { method: "GET" | "POST"; path: `/${string}` };

// Bad: annotation widens; routes.health.method is "GET" | "POST", key typos allowed via Record<string,...>
const routesA: Record<string, Route> = { health: { method: "GET", path: "/health" } };

// Good: checked, and keys/literals are preserved
const routes = {
  health: { method: "GET", path: "/health" },
  createUser: { method: "POST", path: "/users" },
} as const satisfies Record<string, Route>;
routes.health.method; // "GET"
type RouteName = keyof typeof routes; // "health" | "createUser"
```

Use `satisfies` for config objects, lookup tables, and `as const` data. Use an annotation when you want the wider type (e.g. a mutable variable reassigned later).

## Readonly and immutability

- Parameters: accept `readonly T[]` / `ReadonlyArray<T>`, `ReadonlyMap`, `ReadonlySet`, `Readonly<T>` when the function does not mutate. Callers can then pass both mutable and readonly values.
- Properties: mark `readonly` by default on data types; drop it only where mutation is intended.
- `as const` for literal data (tuples, lookup tables).
- `readonly` is shallow. `Readonly<T>` does not freeze nested objects. Write a `DeepReadonly` only if you need it (see advanced-types.md); `Object.freeze` for runtime guarantees.
- Return new values instead of mutating inputs: `toSorted`, `toReversed`, `toSpliced`, `with` (ES2023; lib `es2023`) instead of `sort`/`reverse`/`splice` on a parameter.

```ts
// Bad: mutates caller's array
function topScores(scores: number[]): number[] { return scores.sort((a, b) => b - a).slice(0, 3); }
// Good
function topScores(scores: readonly number[]): number[] { return scores.toSorted((a, b) => b - a).slice(0, 3); }
```

## No enums: use unions or `as const` objects

`enum` and `namespace` with values emit runtime code, are rejected under `erasableSyntaxOnly` (since 5.8) and by Node's built-in type stripping, and numeric enums accept any number.

```ts
// Bad
enum Color { Red, Green }        // TS1294 with erasableSyntaxOnly

// Good: plain union when values are only compared
type Color = "red" | "green";

// Good: as const object when you also need runtime values (iteration, lookup)
export const Color = { Red: "red", Green: "green" } as const;
export type Color = (typeof Color)[keyof typeof Color];   // "red" | "green"
export const allColors = Object.values(Color);            // ("red" | "green")[]
function isColor(x: unknown): x is Color { return (allColors as readonly unknown[]).includes(x); }
```

`const enum` is also out: it breaks under `isolatedModules` across files and with every non-tsc transpiler.

## Optional properties and exactOptionalPropertyTypes (since 4.4)

With `exactOptionalPropertyTypes: true`:

| Declaration | Missing key | `key: undefined` |
|---|---|---|
| `a?: string` | ok | error (TS2375) |
| `a?: string \| undefined` | ok | ok |
| `a: string \| undefined` | error | ok |

- Use `a?: T` when "absent" is the only empty state; add `| undefined` when callers legitimately forward possibly-undefined values (`{ timeout: opts.timeout }`).
- Do not pass `{ a: undefined }` to mean "not set"; omit the key: `...(timeout !== undefined && { timeout })`.
- `in` checks and `Object.keys` then reflect reality.
- Recommended on for new code; libraries should write `?: T | undefined` on option bags so consumers with or without the flag are both happy.

## Casts and non-null assertions

| Construct | Rule |
|---|---|
| `x as T` | Only for: brand constructors, `as const`, narrowing to a type the compiler cannot express after you have checked it. Never on parsed input, `JSON.parse`, `fetch().json()`, `any` from a library |
| `x as unknown as T` | Red flag. Requires a comment explaining why it is safe |
| `x!` | Avoid. Replace with a check that throws a useful error, or restructure so the type is non-nullable |
| `<T>x` | Never (old syntax, conflicts with JSX) |
| `// @ts-ignore` | Never; use `// @ts-expect-error <reason>` so it fails when the error goes away |

```ts
// Bad
const port = config.get("port")!;
const user = (await res.json()) as User;

// Good
const port = config.get("port") ?? fail("port is not configured");
const user = UserSchema.parse(await res.json());

function fail(message: string): never { throw new Error(message); }
```

With `noUncheckedIndexedAccess`, `arr[i]` is `T | undefined`; handle it (`const first = arr[0]; if (first === undefined) ...`) instead of `arr[0]!`. Type predicates on `filter` are inferred (since 5.5): `xs.filter((x) => x !== undefined)` yields `T[]`.

## Overloads vs unions

- Prefer one signature with a union parameter when the return type does not depend on which member was passed.
- Use overloads only when the return type depends on the argument and a conditional type would be unreadable. Order from most specific to least; the implementation signature is not visible to callers.
- Alternative to overloads: a generic with a conditional return or a lookup map.

```ts
// Bad: overloads that add nothing
function len(x: string): number;
function len(x: unknown[]): number;
function len(x: string | unknown[]): number { return x.length; }

// Good
function len(x: string | readonly unknown[]): number { return x.length; }

// Overloads justified: return depends on the argument
function get(key: "port"): number;
function get(key: "host"): string;
function get(key: "port" | "host"): number | string { /* ... */ }

// Often cleaner: a map
interface ConfigMap { port: number; host: string }
function getValue<K extends keyof ConfigMap>(key: K): ConfigMap[K] { /* ... */ }
```

## Return types on exported functions

- Annotate return types of exported functions and public methods. It pins the API, gives errors at the definition instead of at call sites, speeds up checking, and is required by `isolatedDeclarations` (since 5.5; see tsdoc-and-declarations.md).
- Local helpers and callbacks may rely on inference.
- `async` functions: annotate `Promise<T>`. Functions that never return: `never`. No value: `void`.

```ts
export function parsePort(raw: string): number { /* ... */ }
export async function loadUser(id: UserId): Promise<User | undefined> { /* ... */ }
```

## Narrowing helpers

| Tool | Use |
|---|---|
| `typeof`, `instanceof`, `in`, `Array.isArray`, equality | Built-in narrowing |
| `function isX(v: unknown): v is X` | Reusable guard; must actually check what it claims |
| `function assertX(v: unknown): asserts v is X` | Throws otherwise; call sites must use an explicitly typed reference |
| `Error.isError(v)` | Cross-realm Error check (lib `esnext.error`; Node 24 supports it) |

## Sources
- https://www.typescriptlang.org/docs/handbook/2/everyday-types.html
- https://www.typescriptlang.org/docs/handbook/2/narrowing.html
- https://www.typescriptlang.org/docs/handbook/2/objects.html
- https://www.typescriptlang.org/docs/handbook/2/functions.html#function-overloads
- https://www.typescriptlang.org/docs/handbook/release-notes/typescript-4-9.html
- https://www.typescriptlang.org/docs/handbook/release-notes/typescript-5-5.html
- https://www.typescriptlang.org/docs/handbook/release-notes/typescript-5-8.html
- https://www.typescriptlang.org/tsconfig/#exactOptionalPropertyTypes
- https://www.typescriptlang.org/tsconfig/#erasableSyntaxOnly
- https://nodejs.org/api/typescript.html

Verified against TypeScript 7.0.2 on 2026-12-02.
