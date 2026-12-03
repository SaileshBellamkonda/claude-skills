# TSDoc and declarations

Scope: documenting TypeScript APIs with TSDoc, emitting and writing `.d.ts` files, `isolatedDeclarations`, publishing types through `package.json` `exports`, and keeping the public type surface stable.

Applies to: TypeScript 7.0 (native `tsc`), with `since` versions back to 4.4

## Contents

- [What to document](#what-to-document)
- [TSDoc tags](#tsdoc-tags)
- [Examples](#examples)
- [isolatedDeclarations (since 5.5)](#isolateddeclarations-since-55)
- [Declaration emit options](#declaration-emit-options)
- [Writing .d.ts files](#writing-dts-files)
- [Publishing types (exports)](#publishing-types-exports)
- [Public API stability (semver for types)](#public-api-stability-semver-for-types)
- [Tooling](#tooling)
- [Sources](#sources)

## What to document

| Document | Skip |
|---|---|
| Every exported function, class, method, type and constant of a package entry point | Private helpers whose name and types say it all |
| Why, constraints, units, side effects, thrown errors, concurrency/cancellation behaviour | Restating the signature ("@param id - the id") |
| Non-obvious defaults (`@defaultValue`) | Implementation details that may change (put in `//` comments) |
| Deprecations with the replacement | Commented-out code |

- First sentence is a summary shown in hovers and docs; start with a verb for functions ("Parses ..."), a noun phrase for types.
- Use `/** ... */` only for doc comments; `//` for implementation notes.
- Do not repeat types in JSDoc (`@param {string} x`) in `.ts` files; TypeScript ignores them and they drift.

## TSDoc tags

| Tag | Kind | Use |
|---|---|---|
| `@param name - description` | block | One per parameter; TSDoc uses a hyphen after the name |
| `@typeParam T - description` | block | Generic parameters |
| `@returns description` | block | What the value means (not its type) |
| `@throws {@link NotFoundError} when ...` | block | Each error a caller may want to handle |
| `@example` | block | Runnable snippet in a fenced code block |
| `@remarks` | block | Longer explanation after the summary |
| `@defaultValue` | block | Default of an optional property |
| `@deprecated reason, use {@link newFn}` | block | Editors strike through usages |
| `@see {@link other}` | block | Related APIs or URLs |
| `{@link Target}` / `{@link Target \| text}` / `{@link https://... \| text}` | inline | Cross-references; editors resolve and rename them |
| `{@inheritDoc Target}` | inline | Copy docs from another declaration |
| `@internal` | modifier | Not public API; removed by `stripInternal` / API Extractor |
| `@public`, `@beta`, `@alpha`, `@experimental` | modifier | Release stage (API Extractor) |
| `@readonly`, `@sealed`, `@virtual`, `@override` | modifier | Class/member contract hints |
| `@privateRemarks` | block | Notes for maintainers, omitted from public docs |
| `@packageDocumentation` | modifier | Marks the comment that documents the whole entry file |
| `@eventProperty` | modifier | Property that returns an event emitter/signal |

The TypeScript language service itself understands `@param`, `@returns`, `@throws`, `@example`, `@deprecated`, `@see`, `{@link}`, `@internal` (with `stripInternal`) and shows the rest as text.

## Examples

```ts
/**
 * Parses a TCP port from a string.
 *
 * @remarks
 * Accepts decimal integers only; leading `+` or whitespace is rejected.
 *
 * @param raw - Text to parse, usually from an environment variable.
 * @returns The port number, between 1 and 65535.
 * @throws {@link RangeError} if the value is not an integer in range.
 *
 * @example
 * ```ts
 * parsePort("8080"); // 8080
 * ```
 */
export function parsePort(raw: string): number { /* ... */ }

/** Options for {@link createClient}. */
export interface ClientOptions {
  /** Base URL of the API, without a trailing slash. */
  readonly baseUrl: string;
  /**
   * Request timeout in milliseconds.
   * @defaultValue 10000
   */
  readonly timeoutMs?: number | undefined;
}

/**
 * @deprecated Since 3.2. Use {@link createClient} with `timeoutMs` instead.
 */
export function createLegacyClient(url: string): Client { /* ... */ }

/** @internal Exported for tests only. */
export function resetCacheForTests(): void { /* ... */ }
```

Bad:

```ts
/**
 * parsePort
 * @param raw raw          <- no hyphen, says nothing
 * @returns number         <- repeats the type
 */
```

## isolatedDeclarations (since 5.5)

Requires every exported declaration to have types that can be emitted without type inference across files, so `.d.ts` files can be generated per file by fast tools (bundlers, Oxc-based emitters) in parallel. Needs `declaration` or `composite`.

| Error | Fix |
|---|---|
| TS9007 Function must have an explicit return type annotation | Add `: ReturnType` (async: `Promise<T>`) |
| TS9008 Method must have an explicit return type annotation | Same, on methods |
| TS9010 Variable must have an explicit type annotation | `export const x: T = ...`, or make the initializer self-describing |
| TS9013 Expression type can't be inferred | Annotate (common for exported arrow functions and calls) |
| TS9016 Objects that contain shorthand properties can't be inferred | Annotate the return type or write `{ x: x }` with an annotated `x` |
| TS9017 Only const arrays can be inferred | Add `as const` or an annotation |

```ts
// Error under isolatedDeclarations
export const add = (a: number, b: number) => a + b;
export function load(id: string) { return db.get(id); }
export const routes = makeRoutes();

// OK
export const add = (a: number, b: number): number => a + b;
export function load(id: string): Promise<Row | undefined> { return db.get(id); }
export const routes: Routes = makeRoutes();
export const DEFAULT_PORT = 3000;               // literal initializers are fine
export const levels = ["debug", "info"] as const;
```

Simple literal-returning functions may be accepted without annotation, but annotate all exported functions anyway (see type-design.md). Enable it in libraries; in apps it is optional.

## Declaration emit options

| Option | Effect |
|---|---|
| `declaration` | Emit `.d.ts` next to each `.js` |
| `declarationMap` | Emit `.d.ts.map` so "Go to definition" jumps to the `.ts` source (ship `src/` too, or it points nowhere) |
| `emitDeclarationOnly` | Only `.d.ts`; JS comes from another tool (bundler, `tsdown`) |
| `declarationDir` | Put declarations in a separate folder |
| `stripInternal` | Drop declarations whose doc comment has `@internal`. Documented as internal, use at your own risk: the result is not checked, so a public type that references an `@internal` type becomes broken. Verify the output (API Extractor, `attw`) |
| `isolatedDeclarations` | See above |
| `composite` | Project references; implies `declaration` |

For bundling declarations into one file, see the `tsdown` skill. For full tsconfig guidance see tsconfig.md.

## Writing .d.ts files

Hand-write declarations only for: untyped dependencies, globals injected at runtime, non-TS assets, and module augmentation.

```ts
// types/untyped-lib.d.ts: minimal typed shim (better than the shorthand `declare module "untyped-lib";`, which makes everything any)
declare module "untyped-lib" {
  export interface Options { readonly verbose?: boolean }
  export function run(input: string, options?: Options): Promise<string>;
}

// Augmenting a third-party module's types (file must be a module: has an import/export)
import "fastify";
declare module "fastify" {
  interface FastifyRequest { userId?: string }
}

// Global augmentation
export {};
declare global {
  var __APP_VERSION__: string;                // `var` is required for globalThis properties
}

// Asset imports
declare module "*.sql" { const text: string; export default text; }
```

- `.d.ts` files contain no implementations; `declare` everything that is not a type.
- Prefer types from the package itself or `@types/*`; contribute upstream instead of growing local shims.
- `skipLibCheck: true` skips checking `.d.ts` files (faster, hides broken dependency types); your own hand-written `.d.ts` are also skipped, so keep them small.

## Publishing types (exports)

```json
{
  "name": "my-lib",
  "type": "module",
  "exports": {
    ".": {
      "types": "./dist/index.d.ts",
      "default": "./dist/index.js"
    },
    "./package.json": "./package.json"
  },
  "files": ["dist"]
}
```

- `types` should come first in each block (TypeScript 4.7 notes: it "should always come first in `exports`"); TypeScript and Node match conditions in object order, so an earlier matching condition wins.
- Dual ESM/CJS packages need separate declarations per format:

```json
"exports": {
  ".": {
    "import": { "types": "./dist/index.d.mts", "default": "./dist/index.mjs" },
    "require": { "types": "./dist/index.d.cts", "default": "./dist/index.cjs" }
  }
}
```

- Top-level `"types"`/`"typings"` and `"typesVersions"` only matter to consumers on `moduleResolution: node10` (removed in TypeScript 7.0, still used by older compilers); add them only if you support such consumers.
- Every subpath in `exports` needs its own `types`.
- Check the result with `@arethetypeswrong/cli` (`attw --pack`) and `publint`.

## Public API stability (semver for types)

Types are part of the API. Treat changes to the emitted `.d.ts` as API changes.

| Change | Semver |
|---|---|
| Remove/rename an export, property, overload, or subpath | major |
| Make an optional parameter or input property required; add a required property to an input type | major |
| Narrow a parameter type (accept less) | major |
| Widen a return type (return more, e.g. add `\| undefined`) | major |
| Add a member to an interface that users implement or a union they switch on exhaustively | major (or minor with a documented policy) |
| Raise the minimum supported TypeScript version, or start requiring a new compiler flag | major (or document the support window) |
| Add a new export, optional input property, overload | minor |
| Widen a parameter type, narrow a return type | minor |
| Fix docs, internal types not reachable from `exports` | patch |

- Keep a checked-in API report (API Extractor `api-extractor run`) so `.d.ts` changes show up in review.
- Deprecate before removing: `@deprecated` with replacement in one minor, removal in the next major.
- Do not expose types from dependencies in your public API unless that dependency is a peer dependency; otherwise its major bumps become yours.
- Avoid exporting deeply computed types consumers must understand; export named, documented types.

## Tooling

| Tool | Use |
|---|---|
| `tsc --declaration --emitDeclarationOnly` | Emit `.d.ts` |
| API Extractor | API report, `.d.ts` rollup, `@internal`/`@beta` trimming |
| TypeDoc | HTML/Markdown API docs from TSDoc |
| `@arethetypeswrong/cli` | Detect broken `exports`/types resolution |
| `eslint-plugin-tsdoc` | Lint TSDoc syntax |

## Sources
- https://tsdoc.org/
- https://tsdoc.org/pages/tags/param/
- https://www.typescriptlang.org/docs/handbook/jsdoc-supported-types.html
- https://www.typescriptlang.org/docs/handbook/declaration-files/introduction.html
- https://www.typescriptlang.org/docs/handbook/declaration-files/publishing.html
- https://www.typescriptlang.org/docs/handbook/modules/reference.html#packagejson-exports
- https://devblogs.microsoft.com/typescript/announcing-typescript-4-7/
- https://www.typescriptlang.org/tsconfig/#isolatedDeclarations
- https://www.typescriptlang.org/tsconfig/#stripInternal
- https://www.typescriptlang.org/docs/handbook/release-notes/typescript-5-5.html
- https://api-extractor.com/
- https://arethetypeswrong.github.io/
- https://www.semver-ts.org/

Verified against TypeScript 7.0.2 on 2026-12-02.
