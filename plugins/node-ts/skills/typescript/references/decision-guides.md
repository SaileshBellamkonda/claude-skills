# TypeScript decision guides

How to choose between the options the skill covers (module settings, import style, project layout, types, errors, async code, packaging and the 7.0 toolchain), with a default for each choice.

Applies to: TypeScript 7.0 (native `tsc`), with `since` versions back to 4.4

## Contents

- [How to use these guides](#how-to-use-these-guides)
- [Which module and moduleResolution](#which-module-and-moduleresolution)
- [nodenext, node20, node18 or node16](#nodenext-node20-node18-or-node16)
- [Relative import specifiers](#relative-import-specifiers)
- [Internal import aliases](#internal-import-aliases)
- [Check, emit or both](#check-emit-or-both)
- [One tsconfig or project references](#one-tsconfig-or-project-references)
- [isolatedDeclarations or plain exports](#isolateddeclarations-or-plain-exports)
- [type or interface](#type-or-interface)
- [Enum, string union or as const object](#enum-string-union-or-as-const-object)
- [Typing a value from outside the program](#typing-a-value-from-outside-the-program)
- [Schema library or Standard Schema helper](#schema-library-or-standard-schema-helper)
- [satisfies, annotation or assertion](#satisfies-annotation-or-assertion)
- [Overloads, union, optional parameter or lookup map](#overloads-union-optional-parameter-or-lookup-map)
- [Throw or return a failure](#throw-or-return-a-failure)
- [Promise combinator, timeout or bounded pool](#promise-combinator-timeout-or-bounded-pool)
- [using, await using, a stack or try/finally](#using-await-using-a-stack-or-tryfinally)
- [Standard or legacy decorators](#standard-or-legacy-decorators)
- [ESM-only or dual package](#esm-only-or-dual-package)
- [TypeScript 7 only or alongside TypeScript 6](#typescript-7-only-or-alongside-typescript-6)
- [Parallelism flags](#parallelism-flags)
- [Barrel file or direct import](#barrel-file-or-direct-import)
- [Build-performance notes](#build-performance-notes)
- [Sources](#sources)

## How to use these guides

Each table is **Options**, **Choose when**, **Avoid when**, **Link**. The first row is the default; pick another only when its "Choose when" holds. A codebase's existing, consistent choice (import specifiers, `type` or `interface`, error style) wins over a default.

## Which module and moduleResolution

Set `module` by what runs the code; `moduleResolution` follows from it.

| Options | Choose when | Avoid when | Link |
|---|---|---|---|
| `module: nodenext` (`moduleResolution` implied) | `tsc` emits JS that Node runs, or a library's consumers include Node: code that works under Node's rules also works in bundlers | The code is only bundled and relies on extensionless relative imports or other bundler-only resolution | [choosing settings](modules-and-resolution.md#choosing-settings) |
| `module: preserve` (since 5.4; implies `moduleResolution: bundler`) | A bundler or another tool resolves and transpiles the code and `tsc` only checks; relative imports need no extension | Library source that others install: `bundler` resolution accepts imports Node rejects, so consumers hit errors the build never showed | [choosing settings](modules-and-resolution.md#choosing-settings) |
| `module: nodenext` with `noEmit`, run by Node type stripping | `node file.ts` executes the sources; Node's docs recommend TypeScript 5.8 or newer with `erasableSyntaxOnly`, `verbatimModuleSyntax` and `rewriteRelativeImportExtensions` | Code with `enum`, `namespace` containing runtime code, parameter properties or `import =` aliases: Node errors on them. Node also ignores `tsconfig.json`, so `paths` do not apply | [recipes](tsconfig.md#recipes) |

## nodenext, node20, node18 or node16

| Options | Choose when | Avoid when | Link |
|---|---|---|---|
| `nodenext` | The target is current Node and the project accepts resolution changes as TypeScript tracks new Node releases; it implies `target: esnext` and allows `require()` of ESM (since 5.8) | A fixed, reproducible resolution behavior is required: `nodenext` changes with the latest stable Node | [module values](modules-and-resolution.md#module-values-70) |
| `node20` (since 5.9) | Node 20 is the floor and behavior should stay put across TypeScript upgrades; it allows `require()` of ESM and implies `target: es2023` unless set | A newer Node feature is needed: the mode is unlikely to gain new behavior | [module values](modules-and-resolution.md#module-values-70) |
| `node18` (since 5.8) | Node 18 is the floor; import attributes are allowed | Consumers `require()` ESM packages: `node18` disallows it | [module values](modules-and-resolution.md#module-values-70) |
| `node16` (since 4.7) | An existing config that has not moved yet | A new config: `node18` replaces it and adds import attributes | [deprecations](deprecations.md#legacy-but-still-valid-prefer-the-modern-form) |

## Relative import specifiers

| Options | Choose when | Avoid when | Link |
|---|---|---|---|
| `./x.js` specifiers | `tsc` compiles to `.js` under `nodenext` and the sources never run unbuilt | The same sources also run directly (Node type stripping): there is no `x.js` next to `x.ts` | [specifiers](module-layout.md#specifiers-and-extensions-in-node-esm) |
| `./x.ts` with `rewriteRelativeImportExtensions` (since 5.7) | The sources run unbuilt and are also compiled to `.js`; relative paths ending in `.ts`, `.tsx`, `.mts` or `.cts` are rewritten | Imports through `paths`, `imports` or bare package names: they are not rewritten | [import specifiers](modules-and-resolution.md#import-specifiers-and-extensions) |
| `./x.ts` with `allowImportingTsExtensions` | `tsc` emits nothing (`noEmit` or `emitDeclarationOnly`): check-only jobs, bundled apps | `tsc` writes the JS: the option is only allowed with `noEmit` or `emitDeclarationOnly` (it defaults to true when `rewriteRelativeImportExtensions` is set) | [import specifiers](modules-and-resolution.md#import-specifiers-and-extensions) |
| Extensionless `./x` | `moduleResolution: bundler`, which never requires extensions on relative paths | Node ESM resolution: file extensions are mandatory there | [choosing settings](modules-and-resolution.md#choosing-settings) |

## Internal import aliases

| Options | Choose when | Avoid when | Link |
|---|---|---|---|
| `package.json` `imports` with `#name/*` keys | A Node project needs aliases that Node, TypeScript, bundlers and test runners all resolve; keys must start with `#`; set `rootDir` and `outDir` so `dist` targets map back to `src` | The lowest supported Node release does not accept `#/` keys (check the Node `imports` history); use `#name/*` instead | [subpath imports](module-layout.md#subpath-imports-) |
| tsconfig `paths` | A bundled app where the bundler or test runner applies the same mapping; `paths` only informs TypeScript and never changes emitted paths | A published library, or code Node runs directly: the emitted imports fail at runtime. `baseUrl` is removed in 7.0 | [paths without baseUrl](modules-and-resolution.md#paths-without-baseurl) |
| `imports` entry with a `source` condition plus `customConditions` | Tests or a monorepo run `.ts` sources without building | The runtime does not enable the same condition: `customConditions` affects only TypeScript | [package.json exports and imports](modules-and-resolution.md#packagejson-exports--imports) |

## Check, emit or both

| Options | Choose when | Avoid when | Link |
|---|---|---|---|
| `tsc --noEmit` | Another tool (bundler, Node type stripping) produces the JS and `tsc` only checks; a CI job separate from the build | `tsc` must write the shipped `.js` or `.d.ts` | [everyday commands](compiler-cli.md#everyday-commands) |
| Emit with `tsc -p` and a build config | `tsc` produces the shipped JS: Node libraries, apps without a bundler | A bundler or another transpiler already produces the JS | [emit options](tsconfig.md#emit-options) |
| `emitDeclarationOnly` | Another tool writes the JS and `tsc` writes `.d.ts` for consumers | `tsc` must also write JS | [emit options](tsconfig.md#emit-options) |
| `noCheck` (since 5.6) | A fast emit job, with a separate `--noEmit` job that does the checking | It is the only job: only critical parse and emit errors are reported | [everyday commands](compiler-cli.md#everyday-commands) |

## One tsconfig or project references

| Options | Choose when | Avoid when | Link |
|---|---|---|---|
| One `tsconfig.json` | One environment with one set of `types` and `lib` | Server, DOM, worker and test code share a repository: the TypeScript guide gives each environment its own config, connected with project references | [recipes](tsconfig.md#recipes) |
| Several configs with `references` and `tsc -b` | Several packages or environments: `-b` finds referenced projects, skips up-to-date ones and builds the rest in order; a solution config lists them with `"files": []` | A small single project: `composite` defaults `rootDir` to the tsconfig directory, requires every file in `include` or `files`, and turns `declaration` on | [build mode](compiler-cli.md#build-mode-and-project-references) |
| Workspace packages importing through `exports` and built `.d.ts`, no references | The workspace scripts already enforce build order | You want `tsc -b` to order builds and detect stale output: `tsc` builds dependencies only under `--build` | [build mode](compiler-cli.md#build-mode-and-project-references) |

## isolatedDeclarations or plain exports

| Options | Choose when | Avoid when | Link |
|---|---|---|---|
| Annotated exports, `isolatedDeclarations` off | `tsc` is the only tool that writes `.d.ts` | A faster emitter or parallel declaration emit is in use | [return types](type-design.md#return-types-on-exported-functions) |
| `isolatedDeclarations` (since 5.5; needs `declaration` or `composite`) | A tool other than `tsc` writes `.d.ts`, or declarations for project-reference builds should be generated in parallel before checking. It changes error reporting, not emit | Neither case applies: the release notes advise adopting it case by case because every export needs explicit annotations | [isolatedDeclarations](tsdoc-and-declarations.md#isolateddeclarations-since-55) |

## type or interface

| Options | Choose when | Avoid when | Link |
|---|---|---|---|
| `interface` for object shapes | The shape is extended (`extends`) or implemented; the handbook heuristic is `interface` until `type` features are needed, and `extends` can be cheaper for the compiler than intersections | The shape is a union, tuple, function type, primitive alias or mapped/conditional type: interfaces declare object shapes only | [type vs interface](type-design.md#type-vs-interface) |
| `type` | Unions, tuples, function types, mapped and conditional types, brands | Declaration merging is wanted: type aliases cannot merge | [type vs interface](type-design.md#type-vs-interface) |

## Enum, string union or as const object

| Options | Choose when | Avoid when | Link |
|---|---|---|---|
| String-literal union | Values are only compared and passed around | Runtime iteration or lookup of the values is needed | [no enums](type-design.md#no-enums-use-unions-or-as-const-objects) |
| `as const` object plus a derived union | The values are needed at runtime (iterate, look up) as well as in types | A plain union is enough | [no enums](type-design.md#no-enums-use-unions-or-as-const-objects) |
| `enum` | Existing code, with `erasableSyntaxOnly` off and no Node type stripping | `erasableSyntaxOnly` (since 5.8) rejects it and Node type stripping errors on it | [legacy but valid](deprecations.md#legacy-but-still-valid-prefer-the-modern-form) |

## Typing a value from outside the program

| Options | Choose when | Avoid when | Link |
|---|---|---|---|
| Parse with a schema and use the inferred type | `JSON.parse`, `res.json()`, request bodies, `process.env`: the check runs at runtime | The value comes from typed code in the same process | [untrusted means unknown](boundary-validation.md#untrusted-means-unknown) |
| `unknown` narrowed with `typeof`, `instanceof` or `in` | One primitive or class check, such as formatting a thrown value | An object with several fields: a hand-written guard drifts from the type | [unknown over any](type-design.md#unknown-over-any) |
| `as T` assertion | Brand constructors, `as const`, and narrowing the compiler cannot express after a real check | Parsed input: an assertion has no runtime check and throws nothing when it is wrong | [casts](type-design.md#casts-and-non-null-assertions) |
| `any` | A JavaScript-to-TypeScript migration, as a temporary marker | Public signatures: `any` turns off checking for every use | [unknown over any](type-design.md#unknown-over-any) |

## Schema library or Standard Schema helper

| Options | Choose when | Avoid when | Link |
|---|---|---|---|
| The schema library the project already uses | One app or service parses its own boundaries | A shared package must accept schemas from its callers | [inferring types](boundary-validation.md#inferring-types-from-schemas) |
| A helper typed against `StandardSchemaV1` | A library or shared package takes a schema from its caller: any library that implements the interface works, and `validate` may return a promise | One app on one library: call that library's parse function directly | [validation helper](boundary-validation.md#library-agnostic-validation-helper) |

## satisfies, annotation or assertion

| Options | Choose when | Avoid when | Link |
|---|---|---|---|
| `satisfies` (since 4.9) | Config objects and lookup tables: check against a type and keep the specific inferred type | The variable must hold the wider type, for example when it is reassigned | [satisfies](type-design.md#satisfies-since-49) |
| Type annotation | The wider declared type is what callers should see | Property-level literal types must survive: an annotation replaces them with the declared type | [satisfies](type-design.md#satisfies-since-49) |
| `as T` | See "Typing a value from outside the program" | A value that should be checked: an assertion hides a mismatch | [casts](type-design.md#casts-and-non-null-assertions) |

## Overloads, union, optional parameter or lookup map

| Options | Choose when | Avoid when | Link |
|---|---|---|---|
| Union parameter | The return type does not depend on which member was passed | The return type changes with the argument | [overloads vs unions](type-design.md#overloads-vs-unions) |
| Optional parameter | Signatures differ only in trailing parameters and return the same type | The return types differ | [overloads vs unions](type-design.md#overloads-vs-unions) |
| Generic with a lookup map (`K extends keyof Map`) | The return type is chosen by a literal key from a known set | Keys are open-ended | [overloads vs unions](type-design.md#overloads-vs-unions) |
| Overloads | The return type depends on the argument and a conditional type would be unreadable | They differ by type in one argument position only, or in trailing parameters only | [overloads vs unions](type-design.md#overloads-vs-unions) |

## Throw or return a failure

| Options | Choose when | Avoid when | Link |
|---|---|---|---|
| `throw` an `Error` subclass, wrapping the original in `cause` | A bug, a broken invariant, or an infrastructure failure; most callers just propagate it | Most callers branch on the failure | [throw or return](error-handling.md#decision-throw-or-return) |
| Return a `Result` or discriminated union | An expected domain failure that most callers branch on (not found, validation failed) | The module already throws for the same failure class: do not mix | [result types](error-handling.md#result-types) |
| `AggregateError` | Several independent failures are reported together; `Promise.any` rejects with one when every input rejects | A single failure | [aggregate errors](error-handling.md#aggregateerror-and-suppressederror) |
| Let the abort reason propagate | The caller cancelled the work | Wrapping it as a generic failure: callers can no longer tell cancellation from error | [cancellation](async-and-resources.md#cancellation-with-abortsignal) |

## Promise combinator, timeout or bounded pool

| Options | Choose when | Avoid when | Link |
|---|---|---|---|
| `Promise.all` | Every result is needed and the first rejection should reject the whole; it rejects with that first reason | Some failures are acceptable | [combinators](async-and-resources.md#choosing-a-combinator) |
| `Promise.allSettled` | Every outcome is needed; it never rejects, each entry carries a `status` | One failure should abort the rest | [combinators](async-and-resources.md#choosing-a-combinator) |
| `Promise.any` | The first fulfillment wins; it rejects with an `AggregateError` only when all inputs reject | The first outcome should count even when it is a rejection | [combinators](async-and-resources.md#choosing-a-combinator) |
| `Promise.race` | The first settled outcome, fulfilled or rejected, decides | A timeout around cancellable work: use a signal | [combinators](async-and-resources.md#choosing-a-combinator) |
| `AbortSignal.timeout(ms)` and `AbortSignal.any([...])` (since Node 17.3.0 and 20.3.0) | The API accepts a `signal` (`fetch`, timers) and needs a timeout or combined cancellation | The API takes no signal: the work cannot be cancelled | [cancellation](async-and-resources.md#cancellation-with-abortsignal) |
| A bounded pool (`mapLimit`) | Thousands of items would exhaust sockets or memory under one `Promise.all` | A short, known list | [concurrency limits](async-and-resources.md#concurrency-limits) |

## using, await using, a stack or try/finally

`using`, `await using` and the stacks need `lib` `esnext.disposable` (or `esnext`) and a runtime that provides them, or polyfills.

| Options | Choose when | Avoid when | Link |
|---|---|---|---|
| `using` | One resource with a synchronous `[Symbol.dispose]`; disposal runs at scope exit, last in first out, also before a `return` or a `throw` | The runtime lacks `Symbol.dispose` and no polyfill is loaded | [using](async-and-resources.md#using--await-using-since-52) |
| `await using` | Disposal is asynchronous (`[Symbol.asyncDispose]`); a plain `Symbol.dispose` also works | Cleanup is synchronous: use `using` | [using](async-and-resources.md#using--await-using-since-52) |
| `DisposableStack` or `AsyncDisposableStack` | A variable number of resources, or an API with no dispose method (`use`, `adopt`, `defer`) | One resource | [stacks](async-and-resources.md#disposablestack--asyncdisposablestack) |
| `try`/`finally` | One-off cleanup where the runtime or `target` cannot provide `Symbol.dispose` | Several resources: the nesting grows and the order is manual | [resource management](language-features.md#resource-management-using) |

## Standard or legacy decorators

| Options | Choose when | Avoid when | Link |
|---|---|---|---|
| Standard decorators, no flag (since 5.0) | New code with the `(value, context)` signature | The code needs parameter decorators or `emitDecoratorMetadata`: the standard form supports neither | [classes and decorators](language-features.md#classes-and-decorators) |
| `experimentalDecorators` | A framework requires parameter decorators or `emitDecoratorMetadata`; the flag stays for the foreseeable future | New code with no such framework: type-checking and emit differ, and decorator functions rarely work in both modes | [legacy but valid](deprecations.md#legacy-but-still-valid-prefer-the-modern-form) |
| No decorators (plain functions or wrappers) | The file runs under Node type stripping: Node reports decorators as a parser error | A framework requires decorators | [classes and decorators](language-features.md#classes-and-decorators) |

## ESM-only or dual package

| Options | Choose when | Avoid when | Link |
|---|---|---|---|
| ESM-only with `"type": "module"` | Consumers are bundlers or Node releases that load `require(esm)` without a flag (20.19.0, 22.12.0, 23.0.0), and the module graph has no top-level `await` | A CommonJS consumer on an older Node, or a graph with top-level `await` that CommonJS must `require()` (`ERR_REQUIRE_ASYNC_MODULE`) | [CommonJS interop](modules-and-resolution.md#commonjs-interop) |
| Dual (`import` and `require` conditions) | Consumers on older Node must `require()` the package; each branch gets its own declaration file (`.d.mts` and `.d.cts`) and `types` stays ahead of `default`, because key order is significant | ESM-only is enough: the Node docs warn that `import` and `require` conditions can lead to hazards | [publishing types](tsdoc-and-declarations.md#publishing-types-exports) |

## TypeScript 7 only or alongside TypeScript 6

| Options | Choose when | Avoid when | Link |
|---|---|---|---|
| `typescript@7` only | No tool imports the `typescript` JS API: 7.0 ships no API | A tool needs the API (typed linting and similar): a new API is expected in 7.1 | [compiler-cli](compiler-cli.md#programmatic-api-and-tools-that-need-typescript-6) |
| `@typescript/typescript6` aliased as `typescript`, 7.0 for the CLI | A tool imports the JS API; the package re-exports the 6.0 API and provides a `tsc6` binary | Nothing in the toolchain uses the API | [compiler-cli](compiler-cli.md#programmatic-api-and-tools-that-need-typescript-6) |
| TypeScript 7 language server in the editor | Plain `.ts` and `.tsx` projects | Vue, MDX, Astro, Svelte or Angular template checking: they still need 6.0 in the editor | [editor and language server](compiler-cli.md#editor--language-server) |

## Parallelism flags

`--checkers` and `--builders` are described as experimental in the 7.0 announcement.

| Options | Choose when | Avoid when | Link |
|---|---|---|---|
| Defaults (4 checkers) | Developer machines and CI with enough cores and memory | A memory-capped container | [parallelism flags](compiler-cli.md#parallelism-flags-new-in-70) |
| `--checkers <n>` fixed in scripts | Results must match across machines: varying the count can, in rare cases, surface order-dependent results. More checkers cost more memory | A value derived from each machine's core count | [parallelism flags](compiler-cli.md#parallelism-flags-new-in-70) |
| `--builders <n>` | `tsc -b` over several projects: it sets how many referenced projects build at once, and varying it does not change results | A single-project build: it has no effect | [parallelism flags](compiler-cli.md#parallelism-flags-new-in-70) |
| `--singleThreaded` | Debugging, or a runner too small for parallel workers: one checker, and parsing and emit on one thread | Large builds on a machine with spare cores | [parallelism flags](compiler-cli.md#parallelism-flags-new-in-70) |

## Barrel file or direct import

| Options | Choose when | Avoid when | Link |
|---|---|---|---|
| Direct import of the module path | Imports between modules of one package: importing the package's own barrel from inside it creates cycles | Consumers outside the package: they import the entry point | [circular dependencies](module-layout.md#circular-dependencies) |
| One explicit barrel per package entry point | `src/index.ts` backs the `"."` export and lists the public API by name | An `index.ts` in every folder, or nested `export *` chains | [barrel files](module-layout.md#barrel-files) |

## Build-performance notes

- **Split checking from emitting.** A fast transpiler or `--noCheck` job emits, and a separate `--noEmit` job checks.
- **Project references can cut checking time and editor memory,** but a `-b` build is bottlenecked by the project dependency graph. `isolatedDeclarations` codebases are the exception named in the 7.0 announcement.
- **`skipLibCheck` saves time at the cost of type-system accuracy;** it skips `.d.ts` files.
- **More `--checkers` is faster on large builds and costs memory;** lower it or use `--singleThreaded` on small runners.

## Sources

- https://devblogs.microsoft.com/typescript/announcing-typescript-7-0/
- https://devblogs.microsoft.com/typescript/announcing-typescript-6-0/
- https://www.typescriptlang.org/tsconfig/
- https://www.typescriptlang.org/docs/handbook/modules/guides/choosing-compiler-options.html
- https://www.typescriptlang.org/docs/handbook/modules/reference.html
- https://www.typescriptlang.org/docs/handbook/project-references.html
- https://www.typescriptlang.org/docs/handbook/2/everyday-types.html
- https://www.typescriptlang.org/docs/handbook/declaration-files/do-s-and-don-ts.html
- https://www.typescriptlang.org/docs/handbook/release-notes/typescript-4-4.html
- https://www.typescriptlang.org/docs/handbook/release-notes/typescript-4-9.html
- https://www.typescriptlang.org/docs/handbook/release-notes/typescript-5-0.html
- https://www.typescriptlang.org/docs/handbook/release-notes/typescript-5-2.html
- https://www.typescriptlang.org/docs/handbook/release-notes/typescript-5-5.html
- https://www.typescriptlang.org/docs/handbook/release-notes/typescript-5-7.html
- https://www.typescriptlang.org/docs/handbook/release-notes/typescript-5-8.html
- https://www.typescriptlang.org/docs/handbook/release-notes/typescript-5-9.html
- https://nodejs.org/api/typescript.html
- https://nodejs.org/api/packages.html
- https://nodejs.org/api/modules.html
- https://nodejs.org/api/globals.html
- https://standardschema.dev
- https://developer.mozilla.org/en-US/docs/Web/JavaScript/Reference/Global_Objects/Promise

Verified against TypeScript 7.0.2 on 2026-12-03.
