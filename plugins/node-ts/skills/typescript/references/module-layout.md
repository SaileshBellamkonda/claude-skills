# Module layout

Scope: how to split TypeScript code into files and modules, export and import them, and keep the dependency graph healthy in Node.js ESM projects.

Applies to: TypeScript 7.0 (native `tsc`), with `since` versions back to 4.4

## Contents

- [One concept per file](#one-concept-per-file)
- [Named exports only](#named-exports-only)
- [Barrel files](#barrel-files)
- [Import order](#import-order)
- [import type and verbatimModuleSyntax (since 5.0)](#import-type-and-verbatimmodulesyntax-since-50)
- [Specifiers and extensions in Node ESM](#specifiers-and-extensions-in-node-esm)
- [Subpath imports (`#`)](#subpath-imports-)
- [Circular dependencies](#circular-dependencies)
- [Public vs internal modules](#public-vs-internal-modules)
- [Side effects](#side-effects)
- [Sources](#sources)

## One concept per file

- A file holds one exported concept (a class, a function family, a type and its helpers, a schema and its inferred type) plus private helpers.
- Split when a file mixes unrelated concerns or passes ~300-400 lines; do not split tiny related helpers into separate files.
- Group by feature/domain (`src/billing/`, `src/users/`), not by technical kind (`src/types/`, `src/utils/`, `src/constants/` grab-bags).
- Types used by one module live in that module. Shared domain types go in the feature's module (`users/user.ts`), not a global `types.ts`.

## Named exports only

```ts
// Bad
export default class UserRepository {}
import Repo from "./user-repository.js";   // any name, renames silently drift

// Good
export class UserRepository {}
import { UserRepository } from "./user-repository.js";
```

Why: one canonical name for grep/rename/auto-import, no `default` interop hazards between ESM and CJS (`.default.default`), better tree-shaking diagnostics.
Exceptions: when a framework or tool requires a default export (some config files such as `vite.config.ts`, route/page modules in frameworks). Keep those files thin.

- Export at the declaration (`export function ...`) rather than a list at the bottom, unless re-exporting.
- Do not `export *` from internal modules in a public entry without review: it exports everything, including accidental helpers.
- Avoid exporting mutable `let` bindings; export functions or `const` objects.

## Barrel files

A barrel is an `index.ts` that re-exports from sibling modules.

| Do | Don't |
|---|---|
| One barrel per package entry point (`src/index.ts` → `"."` export) listing the public API explicitly | `index.ts` in every folder |
| Explicit re-exports: `export { UserRepository } from "./users/user-repository.js";` | Nested `export * from "./x/index.js"` chains |
| Import internal modules by direct path inside the package | Importing your own package's barrel from inside the package (cycles) |

Costs of deep barrels:
- Load time and test time: importing one symbol evaluates every module in the barrel graph (Node ESM has no tree-shaking at runtime; test runners load it all).
- Cycles: `a.ts` → `index.ts` → `b.ts` → `index.ts` → `a.ts` gives `ReferenceError: Cannot access 'X' before initialization` (TDZ) at load.
- Type checking and editor auto-import slow down with large re-export graphs.
- Name collisions under `export *` are silently dropped (ambiguous names are not exported).

## Import order

Group imports, one blank line between groups, alphabetical within a group (let the formatter/linter enforce it):

```ts
// 1. Node built-ins, always with the node: prefix
import { readFile } from "node:fs/promises";
import path from "node:path";

// 2. External packages
import { z } from "zod";

// 3. Internal aliases (# subpath imports)
import { logger } from "#lib/logger.js";

// 4. Relative imports, parents before siblings
import { UserRepository } from "../users/user-repository.js";
import { formatInvoice } from "./format-invoice.js";

// 5. Type-only imports may be grouped last or kept inline with `type` modifiers (pick one style)
import type { Invoice } from "./invoice.js";
```

- Always use `node:` for built-ins (`node:fs`, not `fs`).
- No side-effect-only imports except deliberate setup (`import "./polyfills.js"`), placed first with a comment.

## import type and verbatimModuleSyntax (since 5.0)

With `verbatimModuleSyntax: true` the compiler emits every import/export exactly as written except those marked `type`. Consequences:

- Imports used only as types must be marked: `import type { User } from "./user.js"` or `import { type User, createUser } from "./user.js"`.
- `import type { X }` drops the whole statement; `import { type X }` keeps `import {} from "./user.js"` (the module still evaluates). Use `import type` when you want no runtime dependency.
- Re-exports of types: `export type { User } from "./user.js";`
- In ESM output, CommonJS-only syntax (`import x = require()`, `export =`) is an error.
- It replaces `importsNotUsedAsValues` / `preserveValueImports`, which no longer exist in 7.0 (see deprecations.md).

```ts
// Bad (error TS1484 under verbatimModuleSyntax: 'User' is a type and must be imported using a type-only import)
import { User } from "./user.js";
export function greet(u: User): string { return u.name; }

// Good
import type { User } from "./user.js";
```

Erasable syntax and Node type stripping need this too: a type import that is not marked would be kept and fail at runtime.

## Specifiers and extensions in Node ESM

Under `module: "nodenext"` (or `node20`), relative specifiers must be full paths, as Node resolves them literally.

| Specifier | Status |
|---|---|
| `./user.js` (source file is `user.ts`) | Correct for code compiled by `tsc` to `.js` |
| `./user.ts` | Correct only with `allowImportingTsExtensions` (with `noEmit`/`emitDeclarationOnly`), or with `rewriteRelativeImportExtensions` (since 5.7) which rewrites `.ts` → `.js` on emit |
| `./user` | Error (TS2835: relative import paths need explicit file extensions) |
| `./users` (folder) | Error (TS2834); write `./users/index.js` |

Pick one style per project:
- Compiled with `tsc`: write `.js` specifiers.
- Run directly by Node type stripping or a bundler, and also compiled: write `.ts` specifiers + `rewriteRelativeImportExtensions: true`.
- Rewriting only applies to relative paths; bare specifiers and `#` imports are not rewritten, so point their targets at the right files (see below).

For full resolution rules see modules-and-resolution.md.

## Subpath imports (`#`)

Package-internal aliases via `package.json` `imports`, understood by Node, TypeScript, bundlers and test runners without extra config. Prefer them over tsconfig `paths`, which only the type checker understands (Node does not resolve them at runtime). `baseUrl` is removed in 7.0 (TS5102).

```json
{
  "name": "my-app",
  "type": "module",
  "imports": {
    "#lib/*": "./dist/lib/*",
    "#config": "./dist/config.js"
  }
}
```

```ts
import { logger } from "#lib/logger.js"; // tsc maps dist/lib/logger.js back to src/lib/logger.ts (needs rootDir + outDir)
```

- Point targets at the emitted files; with `rootDir`/`outDir` set, tsc resolves them to the sources. If you also run sources without building (type stripping, tests), use conditions: `"#lib/*": { "types": "./src/lib/*", "default": "./dist/lib/*" }`, or a custom condition enabled via tsconfig `customConditions` and Node `--conditions`.
- Start keys with `#` plus a name (`#lib/*`, `#src/*`); a bare `#/*` is not portable across Node versions.
- `*` is plain string substitution; the specifier's extension is kept.
- Subpath imports are private to the package; consumers cannot import them.

## Circular dependencies

- Symptoms: `undefined` imports at load time, `ReferenceError: Cannot access 'X' before initialization`, classes that are `undefined` in `extends`.
- Type-only cycles are harmless (erased); runtime cycles are not. `import type` breaks a cycle that exists only for types.
- Fixes, in order: move the shared piece into a third module both import; invert the dependency (pass a function/interface in); merge two modules that are really one concept; lazy `await import()` inside the function as a last resort.
- Detect with a cycle checker in CI (e.g. `madge --circular`, a lint rule `import/no-cycle`), see the `oxlint` skill.

## Public vs internal modules

- Define the public API with `package.json` `exports`; anything not listed cannot be imported by consumers (Node enforces `ERR_PACKAGE_PATH_NOT_EXPORTED`).

```json
{
  "exports": {
    ".": { "types": "./dist/index.d.ts", "default": "./dist/index.js" },
    "./testing": { "types": "./dist/testing.d.ts", "default": "./dist/testing.js" },
    "./package.json": "./package.json"
  }
}
```

- Keep internal code under `src/internal/` (or similar) and never list it in `exports`.
- Mark exported-for-tests-only symbols with `@internal` and strip them from declarations if needed (see tsdoc-and-declarations.md).
- Removing or renaming anything reachable from `exports` is a breaking change.
- In a monorepo, packages import each other only through their `exports`, never `../other-package/src/...`.

## Side effects

- Modules should not do work at import time (no I/O, no timers, no `process.on`, no reading env vars into globals). Export a function that does it; call it from the entry point.
- Set `"sideEffects": false` in `package.json` for libraries whose modules are pure, so bundlers can drop unused modules.
- `noUncheckedSideEffectImports` (since 5.6) makes `import "./missing.js"` an error instead of silently ignored.

## Sources
- https://www.typescriptlang.org/docs/handbook/modules/introduction.html
- https://www.typescriptlang.org/docs/handbook/modules/reference.html
- https://www.typescriptlang.org/tsconfig/#verbatimModuleSyntax
- https://www.typescriptlang.org/tsconfig/#rewriteRelativeImportExtensions
- https://www.typescriptlang.org/tsconfig/#noUncheckedSideEffectImports
- https://nodejs.org/api/packages.html#subpath-imports
- https://nodejs.org/api/packages.html#exports
- https://nodejs.org/api/esm.html#mandatory-file-extensions

Verified against TypeScript 7.0.2 on 2026-12-02.
