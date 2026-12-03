---
name: typescript
description: TypeScript 7.0 (native tsc, formerly tsgo) language, compiler and coding standards. Use when writing, reviewing or refactoring TypeScript (.ts, .mts, .cts, .tsx, .d.ts); creating or fixing tsconfig.json; running tsc or tsgo (--noEmit typecheck, -b build mode, project references, incremental, --checkers); diagnosing type errors (TS2591, TS5011, TS2835, TS1287 and others); choosing module/moduleResolution (nodenext, bundler), verbatimModuleSyntax, package.json exports/imports; using satisfies, const type parameters, decorators, using/await using, NoInfer, isolatedDeclarations, erasableSyntaxOnly; migrating from TypeScript 5.x/6.0 (removed baseUrl, outFile, moduleResolution node); and applying TypeScript coding standards, naming conventions, type design, error handling and TSDoc.
---

# TypeScript

Write, configure, compile and review TypeScript with the 7.0 native compiler and a consistent set of coding standards.

Requires TypeScript >= 7.0.2. Coverage ends at 7.0.2; if the project is older, check `since` markers; if newer, verify against current docs.

## When to use

- Writing or reviewing any `.ts`/`.mts`/`.cts`/`.tsx`/`.d.ts` code.
- Creating, auditing or debugging `tsconfig.json` (strictness, `module`, `target`, `types`, `rootDir`).
- Running `tsc` (type-check, build, `-b`, watch) or replacing old `tsgo` scripts.
- Explaining a type error or a module-resolution error.
- Upgrading a project from TypeScript 5.x or 6.0 to 7.0.
- Questions on naming, type design, error handling, file layout, async code, input validation, TSDoc.

Not for: lint rules (`oxlint` skill), bundling/library packaging (`tsdown`, `vite`), tests (`vitest`), Node runtime APIs (`nodejs`), workspaces (`pnpm`), repo-wide tool wiring (`ts-toolchain`).

## Workflow

1. Find the version: read `package.json` `devDependencies.typescript` and the lockfile. If < 7.0, check `since` markers and skip 7.0-only advice. If the code imports the `typescript` JS API, note that 7.0 has none (read [`references/compiler-cli.md`](references/compiler-cli.md), last section).
2. Read the effective config: `tsc -p <config> --showConfig`. For any config change read [`references/tsconfig.md`](references/tsconfig.md); start new projects from `assets/tsconfig.base.json` + `assets/tsconfig.node-library.json`.
3. Module or import errors, `exports`/`imports`, ESM vs CJS, file extensions: read [`references/modules-and-resolution.md`](references/modules-and-resolution.md).
4. Before emitting any option, flag or syntax, check [`references/deprecations.md`](references/deprecations.md). Never generate `baseUrl`, `outFile`, `moduleResolution: node`, `target: es5`, `importsNotUsedAsValues`, `assert {}` import assertions or `module Foo {}`.
5. Writing code:
   - Names and style: [`references/naming-conventions.md`](references/naming-conventions.md).
   - Modelling data and APIs: [`references/type-design.md`](references/type-design.md); type-level programming (conditional, mapped, template-literal types): [`references/advanced-types.md`](references/advanced-types.md).
   - Language features by version (`satisfies`, `using`, decorators, `NoInfer`, inferred predicates...): [`references/language-features.md`](references/language-features.md).
   - Errors and `Result` patterns: [`references/error-handling.md`](references/error-handling.md).
   - Promises, cancellation, `using`/disposal: [`references/async-and-resources.md`](references/async-and-resources.md).
   - Untrusted input (JSON, env, HTTP, CLI args): [`references/boundary-validation.md`](references/boundary-validation.md).
   - File layout, barrels, import order: [`references/module-layout.md`](references/module-layout.md).
   - Public API docs and `.d.ts` output: [`references/tsdoc-and-declarations.md`](references/tsdoc-and-declarations.md).
6. Type errors you cannot explain at a glance: read [`references/pitfalls.md`](references/pitfalls.md) (indexed by error code and symptom).
7. Verify: `tsc --noEmit` (or `tsc -b --noEmit` with references). For CLI flags, build mode, performance and editor setup read [`references/compiler-cli.md`](references/compiler-cli.md).
8. Reviewing code: walk [`references/review-checklist.md`](references/review-checklist.md); cite the reference file for each finding.

## Reference index

| File | Read when |
|---|---|
| [`references/language-features.md`](references/language-features.md) | Using or explaining a language/type-system feature; checking which version added it; lib typings (`es2025`, `esnext.*`) |
| [`references/tsconfig.md`](references/tsconfig.md) | Creating/changing tsconfig; 7.0 defaults; recommended strict set; target/lib/types; recipes |
| [`references/modules-and-resolution.md`](references/modules-and-resolution.md) | `module`/`moduleResolution`, ESM vs CJS, import extensions, `verbatimModuleSyntax`, package `exports`/`imports`, `paths` |
| [`references/compiler-cli.md`](references/compiler-cli.md) | Running tsc: flags, `--noEmit`, `-b`, project references, incremental, `--checkers`/`--builders`, profiling, LSP/editor, missing JS API |
| [`references/pitfalls.md`](references/pitfalls.md) | A confusing error code or behaviour; upgrade problems |
| [`references/deprecations.md`](references/deprecations.md) | Before writing any option or syntax; migrating 5.x/6.0 configs |
| [`references/naming-conventions.md`](references/naming-conventions.md) | Naming or style questions (identifiers, files, types, generics) |
| [`references/type-design.md`](references/type-design.md) | Designing types: unions vs enums, branded types, interfaces vs aliases, readonly, optionality |
| [`references/error-handling.md`](references/error-handling.md) | Throwing, catching, custom errors, `cause`, Result-style returns |
| [`references/module-layout.md`](references/module-layout.md) | File layout, exports, barrels, import style and ordering |
| [`references/review-checklist.md`](references/review-checklist.md) | Reviewing TypeScript code or a PR |
| [`references/advanced-types.md`](references/advanced-types.md) | Type-level programming: generics, conditional, mapped, template-literal, variance |
| [`references/async-and-resources.md`](references/async-and-resources.md) | Async code, promises, cancellation (`AbortSignal`), `using`/`await using` |
| [`references/boundary-validation.md`](references/boundary-validation.md) | Validating untrusted input (JSON, env, requests, files) into typed values |
| [`references/tsdoc-and-declarations.md`](references/tsdoc-and-declarations.md) | Documenting or publishing public APIs; `.d.ts`, `isolatedDeclarations`, `@internal` |
| [`references/decision-guides.md`](references/decision-guides.md) | Choosing between options: `module`/`moduleResolution`, import specifiers and aliases, emit vs check, project references, `type` vs `interface`, enums, errors, async combinators, `using`, decorators, ESM-only vs dual package, TypeScript 7 vs 6 tooling |

## Assets

| File | What it is | How to use |
|---|---|---|
| `assets/tsconfig.base.json` | Strict, environment-neutral base (strict extras, `verbatimModuleSyntax`, `erasableSyntaxOnly`, `types: []`, incremental via `${configDir}`) | Copy to the repo root (or a shared config package); extend from every leaf config. Drop `erasableSyntaxOnly` only if the code needs enums/namespaces/parameter properties. |
| `assets/tsconfig.node-library.json` | Node 24 ESM library leaf: `module: nodenext`, `target: es2025`, `types: ["node"]`, `rootDir src` -> `outDir dist`, declarations + maps, `isolatedDeclarations`, `rewriteRelativeImportExtensions` | Copy as the package's `tsconfig.json`, fix the `extends` path, ensure `package.json` has `"type": "module"` and `@types/node@24`. For apps drop the declaration options; for bundled code switch to `module: preserve` + `noEmit`. |

Both files are JSONC (tsc accepts comments).

## Worked examples

**1. "After upgrading to TypeScript 7 I get `Option 'baseUrl' has been removed` and `Cannot find name 'process'`."**
Expected: Remove `baseUrl`, rewrite `paths` values as `./src/*`-relative (or move aliases to package.json `imports` `#/*`); add `"types": ["node"]`; set `"rootDir": "./src"` if emitting; delete `ignoreDeprecations`; rerun `tsc --noEmit`. Cite deprecations.md and tsconfig.md.

**2. "Set up TypeScript for a new Node 24 ESM library."**
Expected: Copy both assets, `package.json` with `"type": "module"`, `exports` with `types` first, scripts `"typecheck": "tsc --noEmit"`, `"build": "tsc -p tsconfig.json"`; source imports use `./x.ts` (rewritten on emit); exported functions have explicit return types (isolatedDeclarations).

**3. "Review this PR" (TS code with `enum Status`, `as Config`, `catch (e) { log(e.message) }`, `import { Foo } from "./types"`).**
Expected: Walk review-checklist.md: enum -> string-literal union / `as const` object (erasableSyntaxOnly); `as Config` -> `satisfies Config` or validation at the boundary; `e.message` on `unknown` -> narrow with `instanceof Error`; type-only import -> `import type`, and add the `.js`/`.ts` extension under nodenext. Each finding names the reference file.
