# Compiler CLI (`tsc` 7.0, native)

Scope: running the 7.0 native compiler: commands and flags, type-check-only jobs, build mode and project references, incremental builds, performance tuning, editor/LSP, and the missing JS API.

Applies to: TypeScript 7.0 (native `tsc`), with `since` versions back to 4.4

## Contents
- Binary and installation
- Everyday commands
- Command-line rules
- Parallelism flags (new in 7.0)
- Build mode and project references
- Incremental and watch
- Diagnostics and performance
- Editor / language server
- Programmatic API and tools that need TypeScript 6

## Binary and installation

- `npm i -D typescript` (or `pnpm add -D typescript`) installs the native compiler; the bin is `tsc` (a small Node launcher that execs a platform binary from an optional dependency `@typescript/typescript-<os>-<arch>`).
- The preview lineage shipped the same compiler as `@typescript/native-preview` with a `tsgo` binary. At 7.0 use the `typescript` package and `tsc`; `tsgo` survives only in old scripts. Nightlies: `typescript@next`.
- If installs omit optional dependencies (`--no-optional`, some CI caches), `tsc` fails to find the platform binary: reinstall with optional deps enabled.
- Always invoke the project-local compiler (`pnpm exec tsc`, `npx tsc`, or a package script), never a global one.

## Everyday commands

| Task | Command |
|---|---|
| Type-check only | `tsc --noEmit` (or `tsc -p tsconfig.json --noEmit`) |
| Type-check a solution with references | `tsc -b --noEmit` or `tsc -b` with each project `noEmit`/`emitDeclarationOnly` as needed |
| Build | `tsc -p tsconfig.build.json` |
| Emit without checking | `tsc --noCheck` (since 5.6) |
| Declarations only | `tsc --emitDeclarationOnly` |
| Effective config | `tsc --showConfig` |
| File list | `tsc --listFilesOnly` / `tsc --explainFiles` |
| Watch | `tsc -w --noEmit` |
| New config | `tsc --init` |
| Version | `tsc -v` |

Exit codes: `0` success; `1` errors and output skipped; `2` errors but output written (diagnostics present, emit happened). Treat any non-zero as failure in CI.

## Command-line rules

- Passing file names while a `tsconfig.json` exists in the current directory is an error (TS5112, since 6.0). Use `-p <config>` or add `--ignoreConfig` to compile just those files.
- CLI flags override the config: `tsc -p . --noEmit --pretty false`.
- `--quiet` / `-q` suppresses diagnostics output (exit code still reflects errors).

## Parallelism flags (new in 7.0)

| Flag | Default | Meaning |
|---|---|---|
| `--checkers <n>` | 4 | Type-checker workers per project. More = faster on many cores, more memory. Keep the same value across machines: rare order-dependent results are possible. |
| `--builders <n>` | | Projects built concurrently under `-b`. Multiplies with `--checkers` (4 x 4 = up to 16 checkers). |
| `--singleThreaded` | off | One checker, single-threaded parse/emit. Use for debugging, tiny CI runners, or memory-capped containers. |

CI on a 2-core runner: `tsc -b --checkers 2 --builders 1`.

## Build mode and project references

```jsonc
// packages/core/tsconfig.json
{ "compilerOptions": { "composite": true, "rootDir": "./src", "outDir": "./dist" }, "include": ["src"] }
// tsconfig.json (solution)
{ "files": [], "references": [{ "path": "./packages/core" }, { "path": "./packages/app" }] }
```
- `composite: true` implies `declaration` and `incremental`, and requires all inputs to be matched by `include`/`files`.
- Referenced projects are consumed through their `.d.ts` output in `tsc -b`; the editor uses source directly (disable with `disableSourceOfProjectReferenceRedirect`).
- Build flags: `-b --verbose`, `--dry`, `--force`, `--clean`, `--stopBuildOnErrors` (skip dependents when an upstream project fails; since 5.6 downstream builds continue by default).
- `references` are not inherited via `extends`; list them in each config.
- In pnpm/npm workspaces, references are optional: packages can resolve each other through `exports` -> `dist/*.d.ts`, but then you must build in dependency order. References let `tsc -b` do that ordering.

## Incremental and watch

- `incremental: true` writes `.tsbuildinfo` (`tsBuildInfoFile` to relocate). Works with `--noEmit` (buildinfo sits next to the tsconfig unless relocated). Add `*.tsbuildinfo` to `.gitignore`.
- Delete the buildinfo (or `tsc -b --clean`) if output was removed by hand; otherwise tsc may consider the project up to date.
- `--watch` uses a native file watcher in 7.0; `watchOptions` (`watchFile`, `watchDirectory`, `fallbackPolling`, `excludeDirectories`, `excludeFiles`) are still honoured. Use polling only on network or VM-mounted filesystems.
- `assumeChangesOnlyAffectDirectDependencies` trades correctness for speed in watch/incremental.

## Diagnostics and performance

- `--extendedDiagnostics`: time and memory per phase, file/type counts.
- `--generateTrace <dir>`: event trace to find slow types; `--pprofDir <dir>`: Go pprof CPU/memory profiles (7.0).
- `--traceResolution`: why an import resolved where it did.
- Speed-ups that matter: `skipLibCheck: true`; narrow `include` (never include `dist` or `node_modules`); explicit `types` (default `[]` already); split tests into their own config; `isolatedDeclarations` so declaration emit can run per file in other tools; avoid huge unions and deep conditional types in hot generics; annotate exported function return types.
- Memory caps: lower `--checkers`, or `--singleThreaded`.
- Separate jobs: transpile with a fast tool (bundler, `tsdown`, Node type stripping) and run `tsc --noEmit` for types.

## Editor / language server

- The language server is built in and is based on the Language Server Protocol (7.0 announcement), so LSP-capable editors can use it. Neither the announcement nor the typescript-go README documents a launch command; the typescript-go source implements `--lsp` with `--stdio` only, so treat `tsc --lsp --stdio` as undocumented and prefer an editor extension where one exists.
- VS Code: install the "TypeScript 7" extension (`TypeScriptTeam.native-preview`); it becomes the default; toggle with the commands "Disable TypeScript 7 Language Server" / "Enable TypeScript 7 Language Server". Check which server is active (status bar / "TypeScript: Select TypeScript Version") when editor and CLI disagree.
- At the 7.0 release, Vue, Svelte, Astro, MDX and Angular template checking could not use 7.0 in the editor (they need the JS API). Keep the 6.x language service for those editors; the 7.0 CLI can still check `.ts` files.
- Language-service plugins written against the 5.x/6.x JS API cannot run inside the native server.

## Programmatic API and tools that need TypeScript 6

- 7.0 ships no documented JS API (the announcement: "it does not ship with an API"; the typescript-go README lists the API as "not ready"); a new, different API is expected in 7.1. In the 7.0.2 package `import ts from "typescript"` gives only `version`/`versionMajorMinor`, so there is no `ts.createProgram`, `ts.transpileModule`, or `ts.sys`. That package's `exports` also lists `typescript/unstable/*` subpaths that neither the announcement nor the README documents; do not rely on them.
- Tools that call the old API (typescript-eslint typed linting, ts-morph, ts-jest, ts-node, older `.d.ts` bundlers, framework language tools) need TypeScript 6 alongside:
  - `@typescript/typescript6` provides the 6.0 API and a `tsc6` binary.
  - Alias so dependents find it: `"typescript": "npm:@typescript/typescript6@^6.0.2"` plus `"@typescript/native": "npm:typescript@^7.0.2"` for the CLI (then run the 7.0 binary from that alias).
- Migration path: upgrade to 6.0 first, fix every deprecation without `ignoreDeprecations`, turn on `stableTypeOrdering`, then switch to 7.0.

## Sources
- https://devblogs.microsoft.com/typescript/announcing-typescript-7-0/
- https://www.typescriptlang.org/docs/handbook/compiler-options.html
- https://www.typescriptlang.org/docs/handbook/project-references.html
- https://github.com/microsoft/typescript-go
- https://github.com/microsoft/TypeScript/releases
- https://registry.npmjs.org/typescript/7.0.2
- https://devblogs.microsoft.com/typescript/announcing-typescript-5-6/

Verified against TypeScript 7.0.2 on 2026-12-02.
