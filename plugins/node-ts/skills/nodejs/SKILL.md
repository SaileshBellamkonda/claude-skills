---
name: nodejs
description: Node.js 24 LTS runtime guidance for writing, reviewing and debugging Node code. Use when working with Node 24 APIs (fetch, WebSocket, URLPattern, node:sqlite, util.parseArgs, util.styleText, process.loadEnvFile, crypto), ESM vs CommonJS and require(esm), import attributes, import.meta.dirname, module.registerHooks, built-in TypeScript type stripping (node file.ts, erasableSyntaxOnly), node:test and node --test (mocks, snapshots, coverage), fs/promises, fs.glob, fs.watch, atomic writes, child_process spawn/execFile, streams and pipeline backpressure, worker_threads, process signals and graceful shutdown, unhandledRejection, exit codes, stdout/stderr rules for stdio servers, package.json type/exports/imports/engines/devEngines/files/bin, CLI flags (--watch, --run, --env-file, --permission, NODE_OPTIONS), security hardening (path traversal, command injection, SSRF, prototype pollution, ReDoS), performance and event-loop blocking, and debugging memory leaks with --inspect, --cpu-prof, heap snapshots.
---

# Node.js 24

Write correct, secure, idiomatic Node.js 24 LTS code using built-ins first.

Requires Node.js >= 24.11.0 (first 24.x LTS, "Krypton"). Coverage ends at 24.23.0; if the project is older, check `since` markers; if newer, verify against current docs. Do not use Node 25+ features (e.g. `--allow-net`, unflagged `localStorage`).

## When to use

- Writing or reviewing server, CLI, script or library code that runs on Node 24.
- Choosing ESM vs CJS, fixing `ERR_MODULE_NOT_FOUND` / `ERR_REQUIRE_ASYNC_MODULE` / `ERR_PACKAGE_PATH_NOT_EXPORTED`.
- Running `.ts` directly with `node`, or deciding when a transpiler is needed.
- Writing tests with `node:test` (not Vitest — see the `vitest` skill).
- Designing `package.json` `exports`/`imports`/`engines`/`bin` for Node.
- Process lifecycle: signals, graceful shutdown, exit codes, stdio protocol servers.
- Security review, event-loop blocking, profiling, memory leaks.

Not for: tsconfig/type-system questions (`typescript`), bundling (`tsdown`, `vite`), lint rules (`oxlint`), package manager/workspaces (`pnpm`), toolchain wiring (`ts-toolchain`).

## Workflow

1. **Pin the runtime.** Read `package.json` `engines.node` / `.nvmrc`. If it is below 24.11, check each API's `since` marker before using it. For field design read [`references/package-json.md`](references/package-json.md); start new packages from `assets/package.json`.
2. **Pick the module format.** Default to `"type": "module"`, `node:` prefixed imports, full relative extensions. For interop, `require(esm)`, import attributes, conditions or loader hooks read [`references/modules-esm-cjs.md`](references/modules-esm-cjs.md).
3. **TypeScript?** If code runs via `node file.ts`, read [`references/typescript-support.md`](references/typescript-support.md) and keep syntax erasable (no `enum`, parameter properties, runtime `namespace`, decorators); always `import type` for types.
4. **Prefer built-ins over dependencies.** Before adding a package for HTTP, WebSocket client, args parsing, colors, .env, globbing, SQLite, UUIDs or test running, check [`references/builtin-apis.md`](references/builtin-apis.md) (stability per API).
5. **File system and subprocesses.** For fs idioms, atomic writes, glob/watch and `spawn`/`execFile`, read [`references/fs-and-child-process.md`](references/fs-and-child-process.md). Never pass untrusted input through a shell.
6. **Lifecycle.** For servers, CLIs, workers and stdio-protocol servers read [`references/process-lifecycle.md`](references/process-lifecycle.md): handle SIGINT/SIGTERM, set `process.exitCode`, keep stdout for protocol/output only and log to stderr.
7. **Security pass.** Review against [`references/security.md`](references/security.md) (input validation, path containment, command injection, SSRF, prototype pollution, ReDoS, secrets, HTTP limits, permission model).
8. **Tests.** Write `node:test` tests per [`references/testing-node-test.md`](references/testing-node-test.md); run `node --test`.
9. **Flags and scripts.** For `--watch`, `--run`, `--env-file`, `--config-file`, `--permission`, NODE_OPTIONS read [`references/cli-flags.md`](references/cli-flags.md).
10. **Performance or leaks.** Read [`references/performance.md`](references/performance.md) (blocking, backpressure, workers) and [`references/diagnostics.md`](references/diagnostics.md) (inspector, profiles, heap snapshots, leak procedure).
11. **Before finishing.** Scan generated code against [`references/deprecations.md`](references/deprecations.md) and [`references/pitfalls.md`](references/pitfalls.md).

## Reference index

| File | Read when |
|---|---|
| [`references/modules-esm-cjs.md`](references/modules-esm-cjs.md) | format detection, require(esm), import attributes, import.meta, conditions, registerHooks, compile cache |
| [`references/typescript-support.md`](references/typescript-support.md) | running `.ts` with node, unsupported syntax, tsconfig for stripping |
| [`references/builtin-apis.md`](references/builtin-apis.md) | choosing a built-in API; checking since/stability |
| [`references/testing-node-test.md`](references/testing-node-test.md) | writing/running node:test tests, mocks, snapshots, coverage |
| [`references/cli-flags.md`](references/cli-flags.md) | CLI flags, env vars, config file, NODE_OPTIONS |
| [`references/security.md`](references/security.md) | security review or hardening |
| [`references/performance.md`](references/performance.md) | slowness, event-loop lag, streaming, workers, caching |
| [`references/package-json.md`](references/package-json.md) | `type`, `exports`, `imports`, `engines`, `devEngines`, `files`, `bin` |
| [`references/process-lifecycle.md`](references/process-lifecycle.md) | signals, shutdown, error handlers, exit codes, stdio |
| [`references/diagnostics.md`](references/diagnostics.md) | debugging, profiling, heap snapshots, leaks, diagnostics_channel |
| [`references/fs-and-child-process.md`](references/fs-and-child-process.md) | fs/promises, atomic writes, glob, watch, spawn/execFile |
| [`references/pitfalls.md`](references/pitfalls.md) | an error message or surprising behavior |
| [`references/deprecations.md`](references/deprecations.md) | checking an API/flag is not deprecated or removed |
| [`references/decision-guides.md`](references/decision-guides.md) | choosing between options: module format, TypeScript route, built-in vs dependency, spawn vs execFile, workers, exit and fatal-error handling, sandboxing, password hashing, profiling tools |

## Assets

| File | What it is | How to use |
|---|---|---|
| `assets/package.json` | ESM library + CLI manifest for Node >= 24.11 | Copy, rename `name`/`bin`, adjust paths and scripts. |

`assets/package.json` explained (JSON, no comments allowed):

- `"type": "module"` — `.js`/`.ts` are ESM.
- `exports` — `.` entry with `types` first and `default` last; `./package.json` exported for tooling. Deep imports are blocked.
- `imports` — `#lib/*.js` maps to `./src/lib/*.ts` under the custom `development` condition (run with `node -C development`, set TypeScript `customConditions: ["development"]`) and to `./dist/lib/*.js` otherwise. Import as `#lib/name.js`. The extension sits in the key because `*` is substituted verbatim.
- `bin` — `dist/cli.js` must start with `#!/usr/bin/env node`.
- `files` — publish only `dist`, minus tests and source maps.
- `engines.node` `>=24.11.0` — consumer-facing minimum; `devEngines` — contributor checks (runtime `error`, package manager `warn`); change `packageManager.name` if not using pnpm.
- `scripts` — `dev` uses `--watch` on the TS entry; `test` runs `node --test` on TS test files with the `development` condition; `prepack` uses `node --run`. Build/typecheck use `tsc` — swap for the project's builder (see `tsdown`).
- `sideEffects: false` — remove if modules run side effects at import time.

## Worked examples

**1. "Add a `--dry-run` flag and colored errors to our CLI without new deps."**
Expected: Use `util.parseArgs` with `{ 'dry-run': { type: 'boolean' } }`, `strict: true`, `allowPositionals`; print errors with `util.styleText('red', ...)` to stderr; set `process.exitCode = 2` on usage errors instead of `process.exit()`. Check `engines.node` >= 20.12 for `styleText`.

**2. "Our stdio JSON-RPC server randomly breaks and won't stop in Docker."**
Expected: Find any `console.log`/stdout writes outside the transport and move them to stderr; add `SIGTERM`/`SIGINT` handlers plus stdin `'end'` -> graceful shutdown with a 10 s unref'd force timer; ensure the container runs `node` directly (not via `npm run`); set `exitCode` rather than calling `process.exit()` right after a write.

**3. "Run our TypeScript scripts with plain node and drop ts-node."**
Expected: Check for `enum`, parameter properties, runtime namespaces, decorators, `paths` aliases; convert enums to `as const` objects, aliases to package.json `imports`; switch imports to `.ts` extensions and `import type`; set `erasableSyntaxOnly`, `verbatimModuleSyntax`, `allowImportingTsExtensions`, `noEmit`; replace `ts-node x.ts` with `node x.ts`; keep `tsc --noEmit` in CI.

## Sources

- https://nodejs.org/docs/latest-v24.x/api/
- https://github.com/nodejs/node/blob/main/doc/changelogs/CHANGELOG_V24.md
- https://nodejs.org/en/about/previous-releases

Verified against Node.js 24.23.0 on 2026-12-02.
