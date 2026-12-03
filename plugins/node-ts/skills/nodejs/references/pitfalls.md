# Pitfalls: confusing errors -> cause -> fix

Scope: frequent Node 24 mistakes and error messages, grouped by area.

Applies to: Node.js 24 LTS (>= 24.11.0; coverage ends at 24.23.0)

## Contents

- [Modules](#modules)
- [TypeScript type stripping](#typescript-type-stripping)
- [Async and errors](#async-and-errors)
- [Process and I/O](#process-and-io)
- [fs and child_process](#fs-and-child_process)
- [Networking](#networking)
- [Testing (node:test)](#testing-nodetest)
- [Sources](#sources)

## Modules

| Symptom | Cause | Fix |
|---|---|---|
| `ERR_MODULE_NOT_FOUND` for `./util` | ESM needs full extensions | `./util.js` (or `./util.ts` when running TS) |
| `ERR_UNSUPPORTED_DIR_IMPORT` | importing a directory in ESM | import `./dir/index.js` or add `exports` |
| `ReferenceError: require is not defined in ES module scope` | `require` in ESM | `import`, or `createRequire(import.meta.url)` |
| `__dirname is not defined` | ESM | `import.meta.dirname` / `import.meta.filename` |
| `ERR_REQUIRE_ASYNC_MODULE` | `require()` of ESM that uses top-level await | remove TLA from the graph or use `await import()` |
| `require(esm)` result has `.default` | namespace object returned | use `.default`, or export `{ X as 'module.exports' }` |
| `ERR_PACKAGE_PATH_NOT_EXPORTED` | deep import not in `exports` | import the public entry; add the subpath to `exports` |
| `ERR_IMPORT_ATTRIBUTE_MISSING` / `needs an import attribute of "type: json"` | JSON import without attribute | `with { type: 'json' }` |
| `SyntaxError: Unexpected identifier 'assert'` | old `assert { type: 'json' }` syntax | `with { type: 'json' }` |
| `Named export 'x' not found ... CommonJS module` | Node's static detection of CommonJS named exports (merve) couldn't detect it | `import pkg from 'x'; const { x } = pkg;` |
| Same class `instanceof` fails | dual package loaded twice (ESM + CJS copies) | ESM-only, or keep state in one format |
| `.js` file treated as CJS/ESM unexpectedly | missing `"type"` -> syntax detection | set `"type"` explicitly |
| `ExperimentalWarning: module.register` / `--experimental-loader` | old async loader API | `module.registerHooks()` via `--import` |

## TypeScript type stripping

| Symptom | Cause | Fix |
|---|---|---|
| `ERR_UNSUPPORTED_TYPESCRIPT_SYNTAX` | `enum`, runtime `namespace`, parameter properties, `import =` | rewrite erasably; enable `erasableSyntaxOnly` in tsconfig |
| `SyntaxError` at `@decorator` | decorators unsupported | transpile with a tool |
| `does not provide an export named 'Foo'` for a type | type imported without `type` | `import type { Foo }` / `verbatimModuleSyntax` |
| `ERR_UNSUPPORTED_NODE_MODULES_TYPE_STRIPPING` | `.ts` inside `node_modules` (incl. workspace links resolved under it) | publish JS; in monorepos, resolve workspaces via source paths/`imports` or build first |
| `Cannot find module './x'` from `.ts` | extensionless import | `./x.ts` + `allowImportingTsExtensions` |
| `paths` alias not found | Node ignores tsconfig | package.json `imports` (`#alias/*`) |
| `.tsx` won't run | unsupported | transpile |
| Type errors don't fail at runtime | no type checking | run `tsc --noEmit` in CI |

## Async and errors

| Symptom | Cause | Fix |
|---|---|---|
| Process exits 1 with "triggerUncaughtException" on a rejection | unhandled rejection (default `throw` mode) | `await` or `.catch()` every promise; no floating promises |
| `forEach(async ...)` "doesn't wait" | `forEach` ignores returned promises | `for...of` with `await`, or `Promise.all(arr.map(...))` |
| `Promise.all` with thousands of items -> `EMFILE`/timeouts | unbounded concurrency | limit concurrency (see `performance.md`) |
| `MaxListenersExceededWarning` | listeners added per call | `once`, remove listeners, `signal` option |
| `Unhandled 'error' event` crash | emitter/stream without `'error'` listener | attach `'error'`; use `pipeline` |
| `AbortError` treated as failure | intentional cancel | check `err.name === 'AbortError'` |
| try/catch around a callback API doesn't catch | error is async | promisified API + `await` |
| Top-level `await` hangs then exits 13 | promise never settles | add timeout / fix the awaited promise |

## Process and I/O

| Symptom | Cause | Fix |
|---|---|---|
| Output truncated when piped | `process.exit()` before async pipe write flushed | `process.exitCode = n` and return |
| `'exit'` cleanup never runs in Docker | SIGTERM default kills without `'exit'` | handle `SIGTERM` explicitly |
| Process never exits | open handle (server, interval, watcher, DB pool, stdin) | close it, `unref()`, inspect `process.getActiveResourcesInfo()` |
| Stdio protocol client reports parse errors | logs written to stdout | log to stderr only |
| `EPIPE` crash with `| head` | reader closed the pipe | handle `error` on stdout, exit 0 on EPIPE |
| `.env` values not loaded | `--env-file` after the script name, or `--run` ignoring it | `node --env-file=.env app.js` (flags before the script) |
| `--watch` doesn't restart on config change | file not in import graph | `--watch-path` or import it |
| `node --run x` skips `prex`/`postx` | by design | call them explicitly or use the package manager |

## fs and child_process

| Symptom | Cause | Fix |
|---|---|---|
| `spawn ENOENT` | command not on PATH, or Windows `.cmd` shim | full path, `process.execPath`, or a resolved binary |
| `spawn EINVAL` on Windows | `.bat`/`.cmd` without shell (2024 fix) | avoid batch files; run the underlying `node` script |
| `DEP0190` warning | `spawn(cmd, args, { shell: true })` | drop `shell`, pass args array |
| Child hangs forever | stdout/stderr pipe not drained | consume both streams, or `stdio: 'ignore'` |
| `ERR_CHILD_PROCESS_STDIO_MAXBUFFER` | output > `maxBuffer` (1 MiB default) | raise `maxBuffer` or use `spawn` streams |
| `EXDEV: cross-device link` on rename | temp file on another filesystem | create temp in the target directory |
| `EPERM`/`EBUSY` on Windows `rm`/`rename` | file open in another process (AV, editor) | retry (`maxRetries`), close handles |
| `fs.watch` fires twice / filename `null` | platform behavior | debounce, re-stat, watch directories |
| `readFile` of a huge file -> `ERR_FS_FILE_TOO_LARGE` / `Invalid string length` | >2 GiB buffer / >512 MiB string | stream it |
| `dirent.path` undefined | removed in 24 | `dirent.parentPath` |

## Networking

| Symptom | Cause | Fix |
|---|---|---|
| `fetch failed` with `cause: ECONNREFUSED ::1` | `localhost` resolves to IPv6 first | bind server to `::` or use `127.0.0.1` |
| `fetch` hangs forever | no timeout | `signal: AbortSignal.timeout(ms)` |
| Corporate proxy ignored | Node ignores `HTTP(S)_PROXY` by default | `NODE_USE_ENV_PROXY=1` / `--use-env-proxy` |
| `unable to get local issuer certificate` | corporate CA not trusted | `--use-system-ca` or `NODE_EXTRA_CA_CERTS`; never `NODE_TLS_REJECT_UNAUTHORIZED=0` |
| Sockets accumulate / memory grows with `fetch` | response bodies not consumed | read or `res.body?.cancel()` |
| `WebSocket` server needed | global `WebSocket` is client-only | use a server library |

## Testing (node:test)

| Symptom | Cause | Fix |
|---|---|---|
| "test did not finish before its parent" | un-awaited `t.test()` | `await t.test(...)` |
| Run never ends | open handles in tests | close in `after`, or `--test-force-exit` |
| `mock.module` has no effect | module imported before mocking / flag missing | `--experimental-test-module-mocks`, mock then `await import()` |
| Snapshot test fails on first run in CI | snapshot file not committed | run `--test-update-snapshots` locally and commit |
| `--test` finds no files | patterns don't match | quote globs: `node --test "src/**/*.test.ts"` |

## Sources
- https://nodejs.org/docs/latest-v24.x/api/errors.html
- https://nodejs.org/docs/latest-v24.x/api/esm.html
- https://nodejs.org/docs/latest-v24.x/api/typescript.html
- https://nodejs.org/docs/latest-v24.x/api/child_process.html

Verified against Node.js 24.23.0 on 2026-12-02.
