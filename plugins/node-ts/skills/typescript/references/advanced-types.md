# Advanced types

Scope: type-level programming in TypeScript 7.0: conditional, mapped and template literal types, built-in utility types, variance and const type parameters, limits, and when to stop.

Applies to: TypeScript 7.0 (native `tsc`), with `since` versions back to 4.4

## Contents

- [Conditional types](#conditional-types)
- [Distribution](#distribution)
- [infer](#infer)
- [Mapped types and key remapping](#mapped-types-and-key-remapping)
- [Template literal types (since 4.1)](#template-literal-types-since-41)
- [Built-in utility types](#built-in-utility-types)
- [Variance annotations (since 4.7)](#variance-annotations-since-47)
- [const type parameters (since 5.0)](#const-type-parameters-since-50)
- [NoInfer (since 5.4)](#noinfer-since-54)
- [Recursion limits](#recursion-limits)
- [When to stop](#when-to-stop)
- [Sources](#sources)

## Conditional types

`T extends U ? X : Y` picks a branch by assignability.

```ts
type IsString<T> = T extends string ? true : false;
type ElementOf<T> = T extends readonly (infer E)[] ? E : never;
type A = ElementOf<string[]>; // string
```

## Distribution

A conditional on a naked type parameter distributes over unions; wrap in a tuple to stop it.

```ts
type ToArray<T> = T extends unknown ? T[] : never;
type D = ToArray<string | number>;          // string[] | number[]

type ToArrayND<T> = [T] extends [unknown] ? T[] : never;
type N = ToArrayND<string | number>;        // (string | number)[]

type IsNever<T> = [T] extends [never] ? true : false; // naked `T extends never` yields never for never
```

- `never` is the empty union, so a distributive conditional on `never` returns `never`.
- `boolean` is `true | false` and distributes too.

## infer

```ts
type Return<F> = F extends (...args: never[]) => infer R ? R : never;
type FirstArg<F> = F extends (first: infer A, ...rest: never[]) => unknown ? A : never;
type Head<T extends readonly unknown[]> = T extends readonly [infer H, ...unknown[]] ? H : never;
type Unpromise<T> = T extends PromiseLike<infer V> ? V : T;

// infer with a constraint (since 4.7)
type NumericString<T> = T extends `${infer N extends number}` ? N : never;
type P = NumericString<"42">; // 42
```

- Multiple `infer` of the same name in co-variant positions produce a union; in contra-variant positions (parameters) an intersection.
- Inferring from an overloaded function uses the last overload.

## Mapped types and key remapping

```ts
type Mutable<T> = { -readonly [K in keyof T]: T[K] };
type Concrete<T> = { [K in keyof T]-?: T[K] };

// Key remapping with `as` (since 4.1)
type Getters<T> = { [K in keyof T & string as `get${Capitalize<K>}`]: () => T[K] };
type G = Getters<{ name: string; age: number }>; // { getName: () => string; getAge: () => number }

// Filter keys by mapping to never
type PickByValue<T, V> = { [K in keyof T as T[K] extends V ? K : never]: T[K] };

// Mapping over a union of objects
type EventMap<E extends { type: string }> = { [Ev in E as Ev["type"]]: (event: Ev) => void };
```

- Homomorphic mapped types (`[K in keyof T]`) preserve `readonly`/`?` modifiers and map arrays/tuples to arrays/tuples.
- `keyof T & string` drops number/symbol keys before template-literal use.

## Template literal types (since 4.1)

```ts
type HttpMethod = "GET" | "POST";
type Route = `/${string}`;
type Endpoint = `${HttpMethod} ${Route}`;      // "GET /..." | "POST /..."
type CssLength = `${number}${"px" | "rem" | "%"}`;

type Split<S extends string, D extends string> =
  S extends `${infer Head}${D}${infer Tail}` ? [Head, ...Split<Tail, D>] : [S];
type Parts = Split<"a.b.c", ".">; // ["a", "b", "c"]

type Params<P extends string> =
  P extends `${string}:${infer Name}/${infer Rest}` ? Name | Params<`/${Rest}`>
  : P extends `${string}:${infer Name}` ? Name
  : never;
type R = Params<"/users/:userId/posts/:postId">; // "userId" | "postId"
```

Intrinsic string manipulation types: `Uppercase<S>`, `Lowercase<S>`, `Capitalize<S>`, `Uncapitalize<S>`.
Unions in templates multiply: `${A}-${B}` with 100 x 100 members makes 10,000; the compiler caps very large unions (TS2590 "Expression produces a union type that is too complex to represent").

## Built-in utility types

Complete list of global utility types in TypeScript 7.0 lib files:

| Type | Does | Since |
|---|---|---|
| `Partial<T>` | All properties optional | 2.1 |
| `Required<T>` | All properties required (`-?`) | 2.8 |
| `Readonly<T>` | All properties readonly (shallow) | 2.1 |
| `Record<K, T>` | Object type with keys `K`, values `T` | 2.1 |
| `Pick<T, K extends keyof T>` | Keep keys `K` | 2.1 |
| `Omit<T, K>` | Drop keys `K` (K not checked against `keyof T`; prefer a stricter local alias if typos matter) | 3.5 |
| `Exclude<T, U>` | Remove union members assignable to `U` | 2.8 |
| `Extract<T, U>` | Keep union members assignable to `U` | 2.8 |
| `NonNullable<T>` | Remove `null` and `undefined` (`T & {}`) | 2.8 |
| `Parameters<F>` | Parameter tuple of a function type | 3.1 |
| `ConstructorParameters<C>` | Parameter tuple of a constructor type | 3.1 |
| `ReturnType<F>` | Return type of a function type | 2.8 |
| `InstanceType<C>` | Instance type of a constructor type | 2.8 |
| `ThisParameterType<F>` | Type of the `this` parameter, or `unknown` | 3.3 |
| `OmitThisParameter<F>` | Function type without `this` parameter | 3.3 |
| `ThisType<T>` | Marker for contextual `this` in object literals (needs `noImplicitThis`) | 2.3 |
| `Uppercase` / `Lowercase` / `Capitalize` / `Uncapitalize` | Intrinsic string-literal transforms | 4.1 |
| `Awaited<T>` | Recursively unwrap promises/thenables like `await` | 4.5 |
| `NoInfer<T>` | Block inference from this position | 5.4 |

Not built in (write or import if needed): `DeepPartial`, `DeepReadonly`, `ValueOf`, `UnionToIntersection`, `Prettify`.

```ts
type ValueOf<T> = T[keyof T];
type Prettify<T> = { [K in keyof T]: T[K] } & {}; // flattens intersections for hover display
type DeepReadonly<T> =
  T extends (...args: never[]) => unknown ? T
  : T extends object ? { readonly [K in keyof T]: DeepReadonly<T[K]> }
  : T;
```

## Variance annotations (since 4.7)

`in` (contravariant), `out` (covariant), `in out` (invariant) on type parameters of interfaces, classes and type aliases of object/function types.

```ts
interface Producer<out T> { get(): T }
interface Consumer<in T> { accept(value: T): void }
interface Cell<in out T> { get(): T; set(value: T): void }
```

- Use them to document intent and speed up checks of large recursive generic types; the compiler verifies they agree with the structure.
- Do not use them to force a variance the structure does not have. Normal code needs none.

## const type parameters (since 5.0)

Infer the narrowest (as-if `as const`) type for arguments without asking callers to write `as const`.

```ts
function defineRoutes<const T extends readonly string[]>(routes: T): T { return routes; }
const r = defineRoutes(["/a", "/b"]); // readonly ["/a", "/b"]

// A mutable-array constraint infers a mutable tuple ["/a", "/b"] in 7.0 (early 5.x releases fell back to string[])
function mutable<const T extends string[]>(routes: T): T { return routes; }
```

Prefer `readonly` array constraints with `const` type parameters.

Only affects literals written at the call site, not variables passed in.

## NoInfer (since 5.4)

Stop a parameter from acting as an inference candidate.

```ts
function createFsm<S extends string>(states: S[], initial: NoInfer<S>): void {}
createFsm(["idle", "running"], "idle");    // ok
createFsm(["idle", "running"], "stopped"); // error: not in S
```

## Recursion limits

| Limit | Behaviour |
|---|---|
| Instantiation depth | `TS2589: Type instantiation is excessively deep and possibly infinite` |
| Tail-recursive conditional types (since 4.5) | Evaluated iteratively up to about 1000 levels when the recursive call is directly in a branch |
| Huge unions | `TS2590: Expression produces a union type that is too complex to represent` |
| Tuple length | Very long tuples (e.g. from recursive builders) hit limits; keep counters small |

Make recursion tail-position with an accumulator:

```ts
// Not tail-recursive: wraps the recursive call
type Reverse<T extends unknown[]> = T extends [infer H, ...infer R] ? [...Reverse<R>, H] : [];
// Tail-recursive
type ReverseAcc<T extends unknown[], Acc extends unknown[] = []> =
  T extends [infer H, ...infer R] ? ReverseAcc<R, [H, ...Acc]> : Acc;
```

## When to stop

Stop doing type-level work when any of these hold:
- A runtime check plus a simple type would be clearer (validate with a schema; see boundary-validation.md).
- The type needs a comment longer than the code it types, or only its author can read it.
- Hover output is unreadable or errors point into the type instead of the call site.
- Check time grows (measure with `tsc --extendedDiagnostics` or `--generateTrace`; see compiler-cli.md).
- It encodes business rules that change often.

Prefer, in order: plain types → unions/generics → mapped types → conditional types → recursive template literal parsing. Put any complex type in one module with type tests (`expectTypeOf` / `*.test-d.ts`, see the `vitest` skill).

## Sources
- https://www.typescriptlang.org/docs/handbook/2/conditional-types.html
- https://www.typescriptlang.org/docs/handbook/2/mapped-types.html
- https://www.typescriptlang.org/docs/handbook/2/template-literal-types.html
- https://www.typescriptlang.org/docs/handbook/utility-types.html
- https://www.typescriptlang.org/docs/handbook/release-notes/typescript-4-5.html
- https://www.typescriptlang.org/docs/handbook/release-notes/typescript-4-7.html
- https://www.typescriptlang.org/docs/handbook/release-notes/typescript-5-0.html
- https://www.typescriptlang.org/docs/handbook/release-notes/typescript-5-4.html

Verified against TypeScript 7.0.2 on 2026-12-02.
