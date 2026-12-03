# Running TypeScript natively (type stripping)

Scope: what `node file.ts` does in Node 24, which syntax works, required tsconfig settings, and when to use a tool instead.

Applies to: Node.js 24 LTS (>= 24.11.0; coverage ends at 24.23.0)

## Contents

- [Status](#status)
- [What stripping does](#what-stripping-does)
- [Erasable-only syntax](#erasable-only-syntax)
- [Imports and extensions](#imports-and-extensions)
- [tsconfig for stripping (TypeScript >= 5.8)](#tsconfig-for-stripping-typescript--58)
- [Transform mode](#transform-mode)
- [Limits](#limits)
- [Choosing](#choosing)
- [Sources](#sources)

## Status

| Version | Change |
|---|---|
| 22.6 | added behind `--experimental-strip-types` |
| 22.7 | `--experimental-transform-types` added |
| 23.6 / 22.18 | type stripping on by default |
| 24.3 | no experimental warning |
| 24.12 | **stable**; opt-out renamed `--no-strip-types` (old `--no-experimental-strip-types` still accepted) |

- Runtime check: `process.features.typescript` is `'strip'`, `'transform'` or `false`.
- No type checking happens. Run `tsc --noEmit` (or the project's type checker) separately in CI.

## What stripping does

Node replaces type annotations with whitespace. Line and column numbers are preserved, so no source maps are needed and stack traces point at the `.ts` file.

```ts
// app.ts — runs with: node app.ts
import type { Server } from 'node:http';
import { createServer } from 'node:http';
const port: number = Number(process.env.PORT ?? 3000);
const server: Server = createServer((_req, res) => res.end('ok'));
server.listen(port);
```

## Erasable-only syntax

| Works | Fails with `ERR_UNSUPPORTED_TYPESCRIPT_SYNTAX` (needs transform) |
|---|---|
| annotations, `interface`, `type`, generics, `as`, `satisfies`, `!` | `enum` (including `const enum`) |
| `import type` / inline `type` specifiers | `namespace`/`module` blocks with runtime code (type-only namespaces are fine) |
| `declare` statements, overload signatures | constructor parameter properties (`constructor(private x: number)`) |
| `abstract` members, access modifiers on fields | `import x = require()` / `import X = N.Y` aliases |
| | decorators (parse error; no polyfill) |
| | JSX / `.tsx` (unsupported) |

Replacements:

```ts
// enum -> const object + union type
export const Level = { Debug: 0, Info: 1 } as const;
export type Level = (typeof Level)[keyof typeof Level];

// parameter property -> explicit field
class Repo { readonly db: Db; constructor(db: Db) { this.db = db; } }
```

## Imports and extensions

- Extensions are mandatory and must be the real ones: `import { x } from './x.ts'`, `require('./x.cts')`.
- Type-only imports MUST use `type`, otherwise Node treats them as value imports and fails at runtime:
  ```ts
  import type { Config } from './config.ts';
  import { load, type LoadOptions } from './load.ts';
  ```
- `.ts` follows `"type"` like `.js`; `.mts` is always ESM; `.cts` always CJS. Node does not convert between module systems.
- `tsconfig` `paths` are not honored. Use package.json `imports` (`#src/*`) instead.
- Files under any `node_modules` path are refused (`ERR_UNSUPPORTED_NODE_MODULES_TYPE_STRIPPING`). Publish compiled JS.

## tsconfig for stripping (TypeScript >= 5.8)

```jsonc
{
  "compilerOptions": {
    "target": "esnext",
    "module": "nodenext",
    "erasableSyntaxOnly": true,          // flags enum, namespaces, parameter properties
    "verbatimModuleSyntax": true,        // forces `import type`
    "allowImportingTsExtensions": true,  // allow './x.ts' specifiers (requires noEmit or rewrite)
    "rewriteRelativeImportExtensions": true, // when also emitting JS: './x.ts' -> './x.js'
    "noEmit": true                       // if Node runs the .ts directly and nothing is emitted
  }
}
```

For tsconfig details see the `typescript` skill.

## Transform mode

`--experimental-transform-types` (since 22.7, still experimental at 24.23) transforms `enum`, `namespace`, parameter properties and import aliases, and enables source maps. Avoid in production code; prefer erasable syntax.

`module.stripTypeScriptTypes(code, { mode: 'strip' | 'transform', sourceMap, sourceUrl })` (since 22.13, release candidate) strips a string programmatically. Output is not stable across Node versions.

## Limits

- No `.tsx`, no decorators, no tsconfig reading, no downleveling (target is whatever V8 supports).
- `--eval` accepts TS only via `--input-type=module-typescript|commonjs-typescript`.
- REPL and `--check` do not accept TS.
- `node --test` discovers `*.test.ts` etc. automatically (unless `--no-strip-types`).
- `--watch app.ts` works.

## Choosing

| Need | Use |
|---|---|
| scripts, CLIs, servers in erasable TS | `node file.ts` |
| enums/decorators/JSX/paths | a transpiler (`tsx`, a bundler; see the `tsdown`/`vite` skills) |
| publishing a library | compile to JS + `.d.ts`; never ship `.ts` as the runtime entry |

## Sources
- https://nodejs.org/docs/latest-v24.x/api/typescript.html
- https://nodejs.org/docs/latest-v24.x/api/cli.html#--no-strip-types
- https://nodejs.org/docs/latest-v24.x/api/module.html#modulestriptypescripttypescode-options
- https://www.typescriptlang.org/tsconfig/#erasableSyntaxOnly

Verified against Node.js 24.23.0 on 2026-12-02.
