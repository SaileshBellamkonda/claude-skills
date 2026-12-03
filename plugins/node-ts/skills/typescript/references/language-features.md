# Language features (TypeScript 5.0 to 7.0)

Scope: type-system and syntax features added from 5.0 through 7.0, grouped by topic, with `since` markers. Baseline is 5.0; anything unmarked existed before 5.0.

Applies to: TypeScript 7.0 (native `tsc`), with `since` versions back to 4.4

## Contents
- Inference and generics
- Narrowing and control flow
- Object and literal typing
- Classes and decorators
- Resource management (`using`)
- Modules and imports (syntax)
- Declaration-oriented features
- Regular expressions
- Standard library typings (lib)
- JSDoc / JavaScript checking
- 7.0 behaviour changes

## Inference and generics

| Feature | Since | Example / note |
|---|---|---|
| `const` type parameters | 5.0 | `function f<const T extends readonly unknown[]>(x: T): T` infers `readonly ["a","b"]` from `f(["a","b"])`. Constrain with `readonly` arrays or the const-ness is lost. |
| All enums are union enums | 5.0 | Each member gets its own literal type, even computed ones. |
| `NoInfer<T>` | 5.4 | `function pick<T extends string>(xs: T[], d: NoInfer<T>)` stops `d` from widening `T`; `pick(["a","b"], "c")` errors. |
| Inferred type predicates | 5.5 | `arr.filter(x => x !== undefined)` returns `T[]` without `undefined`. Only when the function returns a boolean expression and the "false" branch truly means "not T". |
| Method-syntax functions not context-sensitive when they don't use `this` | 6.0 | Inference no longer depends on property order in object-literal arguments. |
| Stricter checking of function expressions in generic calls | 6.0 | Some generic calls (including generic JSX) need explicit type arguments. |
| Type argument inference "leak" fixes | 5.9 | May surface new errors; add explicit type arguments. |

```ts
// const type parameter
declare function routes<const T extends readonly string[]>(r: T): T;
const r = routes(["/", "/about"]); // readonly ["/", "/about"]

// NoInfer
function createFSM<S extends string>(o: { states: S[]; initial: NoInfer<S> }) {}
createFSM({ states: ["idle", "busy"], initial: "idel" }); // error: typo caught
```

## Narrowing and control flow

| Feature | Since | Note |
|---|---|---|
| `switch (true)` narrowing | 5.3 | Each `case cond:` narrows like an `if`. |
| Narrowing on `=== true` / `=== false` comparisons | 5.3 | `if (isString(x) === true)` narrows. |
| `instanceof` via `static [Symbol.hasInstance]` predicate | 5.3 | Custom type guards on `instanceof`. |
| Preserved narrowing in closures after last assignment | 5.4 | `let`/params narrowed before a callback stay narrowed if never reassigned afterwards. |
| Narrowing of `obj[key]` when both `obj` and `key` are const/readonly | 5.5 | `if (typeof obj[key] === "string") obj[key].toUpperCase()`. |
| Always-truthy / always-nullish check errors | 5.6 | `if (/regex/)`, `if (x => 0)`, `value ?? fallback` where `value` is never nullish -> error. |
| Never-initialized variable checks | 5.7 | Reports use of a `let` that is never assigned, even inside nested functions. |
| Granular checks for branches in `return` conditional expressions | 5.8 | `return cond ? a : b` checks each branch against the declared return type. |
| Easier implicit return for `undefined`-returning functions | 5.1 | A function typed `() => undefined` may have no `return`. |

## Object and literal typing

| Feature | Since | Note |
|---|---|---|
| `satisfies` operator | 4.9 (baseline) | `const cfg = { port: 1 } satisfies Config;` checks without widening. Prefer over `as`. |
| Unrelated getter/setter types | 5.1 | `get x(): string; set x(v: string \| number)`. |
| Mixed named/anonymous tuple elements | 5.2 | `[first: string, number]` allowed. |
| Easier method calls on unions of arrays | 5.2 | `(string[] \| number[]).filter(...)` works. |
| Template-literal inference preserves Unicode code points | 7.0 | `"😀abc"` splits as `["😀","abc"]`, not surrogate halves. String-length type utilities based on UTF-16 units change results. |
| Preserved computed property names in declarations | 5.8 | `[key]: ...` with entity-name keys kept in `.d.ts`. |

## Classes and decorators

- Standard (TC39 stage 3) decorators (since 5.0): enabled by default; do NOT set `experimentalDecorators`. Signature: `(value, context: ClassMethodDecoratorContext | ClassFieldDecoratorContext | ...)`.
  ```ts
  function logged<This, A extends unknown[], R>(
    fn: (this: This, ...a: A) => R,
    ctx: ClassMethodDecoratorContext<This, (this: This, ...a: A) => R>,
  ) {
    return function (this: This, ...a: A): R { console.log(String(ctx.name)); return fn.call(this, ...a); };
  }
  class Svc { @logged run(): void {} }
  ```
- Standard decorators cannot decorate parameters; `emitDecoratorMetadata` works only with `experimentalDecorators` (legacy). Frameworks that need parameter decorators / reflect-metadata still require legacy mode.
- Decorator metadata `context.metadata` / `Symbol.metadata` (since 5.2); needs a `Symbol.metadata` polyfill and `lib` `esnext.decorators` or `esnext`.
- `export @dec class` and `@dec export class` both allowed (since 5.0).
- `override` keyword + `noImplicitOverride` (pre-5.0, recommended on).
- `accessor` fields (auto-accessors) (since 4.9, baseline).
- `erasableSyntaxOnly` (since 5.8) forbids parameter properties (`constructor(private x: number)`), `enum`, non-ambient `namespace`, `import x = require()`, `export =`, and angle-bracket assertions in `.ts`. Use it when code runs via Node type stripping.

## Resource management (`using`)

Since 5.2. Requires `lib` with `esnext.disposable` (or `esnext`); emits a helper unless `target` is `esnext`.

```ts
function openTemp(): Disposable { const fd = open(); return { [Symbol.dispose]() { close(fd); } }; }
{
  using f = openTemp();            // disposed at block end, in reverse order
  await using db = await connect(); // AsyncDisposable: [Symbol.asyncDispose]
}
const stack = new DisposableStack(); stack.defer(() => cleanup()); // also AsyncDisposableStack
```
- Errors during disposal aggregate into `SuppressedError`.
- Runtime needs `Symbol.dispose` (Node 24 has it natively; older runtimes need a polyfill).

## Modules and imports (syntax)

| Feature | Since | Note |
|---|---|---|
| `export type * from "./m"` / `export type * as ns` | 5.0 | |
| `verbatimModuleSyntax` + `import type` / inline `type` modifiers | 5.0 | See modules-and-resolution.md. |
| Import attributes `import x from "./d.json" with { type: "json" }` | 5.3 | `assert { ... }` is an error since 6.0 (also in `import()`). |
| `resolution-mode` in `import type` / `import("pkg", { with: { "resolution-mode": "import" } })` | 5.3 | Choose ESM vs CJS resolution for a type-only import. |
| Arbitrary module namespace identifiers `export { x as "a-b" }` | 5.6 | |
| `import defer * as ns from "./m.js"` | 5.9 | Namespace imports only; only `module: esnext` or `preserve`; not downleveled. |
| `require()` of ESM | 5.8 | Allowed under `module: nodenext` / `node20` (not `node16`/`node18`). |
| `#/` prefixed subpath imports | 6.0 | `"imports": { "#/*": "./dist/*" }` with `nodenext` / `bundler`. |
| `module Foo {}` namespace keyword | removed 7.0 | Use `namespace Foo {}`. `declare module "pkg" {}` is still fine. |

## Declaration-oriented features

- `isolatedDeclarations` (since 5.5): every export must be annotated well enough that a `.d.ts` can be produced per file without type-checking. Requires `declaration` or `composite`. Errors TS9007-TS9017 ("Function must have an explicit return type annotation", "Variable must have an explicit type annotation", "Only const arrays can be inferred"). Literal-returning functions and object literals of literals are allowed. Use for libraries built with fast declaration emitters.
- `${configDir}` template variable in `tsconfig` paths (since 5.5): resolves relative to the *consuming* config, useful in shared bases: `"outDir": "${configDir}/dist"`.
- `--noCheck` (since 5.6): emit without full type checking (pair with a separate `--noEmit` check job).
- JSDoc `@import` tag (since 5.5), `@overload` and `@satisfies` in JSDoc (since 5.0).

## Regular expressions

Since 5.5 the checker validates regex literal syntax: unknown escapes, out-of-order quantifiers (`a{2,1}` -> TS1506), undefined named back-references (`\k<b>` -> TS1532), and flags unavailable at the `target` (e.g. `v` flag needs ES2024). Duplicate named groups across alternatives are allowed at ES2025.

## Standard library typings (lib)

| API | lib | Since |
|---|---|---|
| `Object.groupBy`, `Map.groupBy` | `es2024` | 5.4 |
| `Array.prototype.toSorted/toReversed/toSpliced/with`, `findLast` | `es2023` | 5.2 / 5.0 |
| Set methods (`union`, `intersection`, `isSubsetOf`...) | `es2025` (was esnext in 5.5) | 5.5 |
| Iterator helpers `iter.map().filter().toArray()`, `Iterator.from` | `es2025` (was esnext in 5.6) | 5.6 |
| `BuiltinIteratorReturn` / `strictBuiltinIteratorReturn` | strict family | 5.6 |
| `Promise.try`, `RegExp.escape`, `Float16Array`, `Intl.DurationFormat` | `es2025` | 6.0 |
| `Promise.withResolvers` | `es2024` (was esnext in 5.4) | 5.4 |
| `es2024` target/lib (resizable `ArrayBuffer`, `Atomics.waitAsync`) | `es2024` | 5.7 |
| TypedArrays generic over buffer: `Uint8Array<ArrayBuffer>` | all | 5.7; 5.9 made `ArrayBuffer` no longer a supertype of TypedArrays (`Buffer` vs `ArrayBuffer` errors) |
| `Disposable`, `DisposableStack`, `Symbol.dispose` | `esnext.disposable` | 5.2 |
| `Map/WeakMap.getOrInsert`, `getOrInsertComputed` | `esnext.collection` | 6.0 |
| `Temporal` | `esnext.temporal` | 6.0 |
| `Error.isError` | `esnext.error` | present at 7.0 |
| `Uint8Array.fromHex`, `toHex`, base64 helpers | `esnext.typedarrays` | present at 7.0 |
| `Array.fromAsync` | `esnext.array` | present at 7.0 |
| `Atomics.pause` | `esnext.sharedmemory` | present at 7.0 |
| `dom` now includes `dom.iterable` and `dom.asynciterable` | `dom` | 6.0 (the old names remain, empty) |

`target` `es2025` (since 6.0) is the default; `es2024` (since 5.7).

## JSDoc / JavaScript checking (7.0)

7.0 analyses `.js` like `.ts`. Removed special cases: values used as types (use `typeof v`), `@enum` (use a `@typedef` over `(typeof E)[keyof typeof E]`), standalone `?` type (use `any`), `@class` constructor functions (use `class`), postfix `!`, Closure-style function types (use arrow syntax), `this` aliasing and `prototype` reassignment.

## 7.0 behaviour changes (summary)

- Native compiler, parallel parse/check/emit; types ordered deterministically (`stableTypeOrdering` always on), so union member order in errors/`.d.ts` can differ from 5.x.
- Code that compiles on 6.0 with `stableTypeOrdering: true` and no `ignoreDeprecations` should compile identically on 7.0.

## Sources
- https://www.typescriptlang.org/docs/handbook/release-notes/overview.html
- https://www.typescriptlang.org/docs/handbook/release-notes/typescript-5-0.html (through typescript-5-9.html)
- https://devblogs.microsoft.com/typescript/announcing-typescript-6-0/
- https://devblogs.microsoft.com/typescript/announcing-typescript-7-0/

Verified against TypeScript 7.0.2 on 2026-12-02.
