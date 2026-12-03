# Node.js 24 decision guides

How to choose between the options the skill covers, with a default for each choice.

Applies to: Node.js 24 LTS (>= 24.11.0; coverage ends at 24.23.0)

## Contents

- [How to use these guides](#how-to-use-these-guides)
- [ESM or CommonJS](#esm-or-commonjs)
- [ESM-only library or dual package](#esm-only-library-or-dual-package)
- [Loading ESM from CommonJS and back](#loading-esm-from-commonjs-and-back)
- [Running TypeScript](#running-typescript)
- [Built-in API or dependency](#built-in-api-or-dependency)
- [Environment variables from a file](#environment-variables-from-a-file)
- [Where Node options live](#where-node-options-live)
- [Test runner](#test-runner)
- [Spawning a process](#spawning-a-process)
- [Reading a file](#reading-a-file)
- [Writing a file](#writing-a-file)
- [Bounding concurrency](#bounding-concurrency)
- [CPU-heavy work](#cpu-heavy-work)
- [Ending the process](#ending-the-process)
- [Handling fatal errors](#handling-fatal-errors)
- [Sandboxing](#sandboxing)
- [Password hashing](#password-hashing)
- [Finding a problem](#finding-a-problem)
- [Sources](#sources)

## How to use these guides

Each table is **Options**, **Choose when**, **Avoid when**, **Link**. The first row is the default; pick another only
when its "Choose when" holds. `engines.node` decides first: an API whose "since" version is above it is ruled out (the
versions are in [builtin-apis.md](builtin-apis.md#web-platform-globals)). A choice the project already made, such as
its module format or test runner, beats these defaults unless it causes the problem being fixed.

## ESM or CommonJS

| Options | Choose when | Avoid when | Link |
|---|---|---|---|
| `"type": "module"` (ESM) | A new package or script; you want `import`, top-level `await` and `import.meta.dirname` | A tool in the chain loads a file with `require()` and cannot change: keep that one file `.cjs` | [format detection](modules-esm-cjs.md#format-detection) |
| `"type": "commonjs"` | An existing CommonJS package that is not being migrated | New code must load ESM-only packages that use top-level `await`: `require()` throws `ERR_REQUIRE_ASYNC_MODULE` | [require(esm)](modules-esm-cjs.md#requireesm) |
| No `"type"` (syntax detection) | A throwaway script run once with `node file.js` | A package that is published or shared: ES syntax in an ambiguous file costs extra parsing, and the docs tell authors to always set `type` | [format detection](modules-esm-cjs.md#format-detection) |
| `.mjs` or `.cjs` extension | One file must differ from the package `type`, such as a `.cjs` config in an ESM package | Many files differ: set `type` once instead | [package.json fields](package-json.md#fields-node-itself-reads) |

## ESM-only library or dual package

| Options | Choose when | Avoid when | Link |
|---|---|---|---|
| ESM-only | Consumers run Node 20.19+, 22.12+ or 24: `require()` loads ESM without a flag when the graph has no top-level `await` | A consumer on Node below 20.19 or 22.12 must `require()` the package | [library checklist](package-json.md#library-checklist) |
| Dual `exports` (`import` and `require` conditions) | CommonJS consumers on Node below 20.19 or 22.12 must be supported | The package holds state (singletons, `instanceof` checks): both copies can load | [dual packages](package-json.md#dual-packages) |
| `module-sync` condition | One ESM build without top-level `await` should answer `import`, `import()` and `require()` | The entry graph uses top-level `await`: `require()` throws `ERR_REQUIRE_ASYNC_MODULE` | [conditions](package-json.md#conditions) |

## Loading ESM from CommonJS and back

| Options | Choose when | Avoid when | Link |
|---|---|---|---|
| `require()` of the ESM file | The graph is synchronous; `process.features.require_module` is true on Node 24 (opt out with `--no-require-module`) | Any module in the graph uses top-level `await` | [require(esm)](modules-esm-cjs.md#requireesm) |
| `await import()` | The caller is async, or the graph may use top-level `await` | A synchronous value is needed at CommonJS module scope | [interop table](modules-esm-cjs.md#interop-table) |
| `createRequire(import.meta.url)` in ESM | ESM code needs `require.resolve`, a native addon or another CommonJS-only API | Loading JSON: `with { type: 'json' }` is the ESM way and is mandatory there | [import attributes](modules-esm-cjs.md#import-attributes) |
| Default import of a CommonJS package | The package is the source of truth: the default import is `module.exports` | You need named exports: they appear only when static analysis detects them, so destructure from the default | [interop table](modules-esm-cjs.md#interop-table) |

## Running TypeScript

| Options | Choose when | Avoid when | Link |
|---|---|---|---|
| Type stripping (`node file.ts`, stable since 24.12) | Scripts, CLIs and servers in erasable TypeScript; run `tsc --noEmit` (TypeScript 5.8 or newer) in CI because Node does not type-check | The code uses `enum`, runtime `namespace`, parameter properties, decorators or `.tsx` | [erasable-only syntax](typescript-support.md#erasable-only-syntax) |
| `--experimental-transform-types` | A dev script or test must run `enum`, runtime `namespace` or parameter properties without a build step | Production code or a published package: the flag keeps its `experimental` name, and erasable syntax needs no flag | [transform mode](typescript-support.md#transform-mode) |
| A transpiler or bundler step | Decorators, `.tsx`, tsconfig `paths` or downleveling are required: Node ignores `tsconfig.json` | Plain erasable TypeScript on Node 24: the extra tool adds nothing | [choosing](typescript-support.md#choosing) |
| Compile to JavaScript plus `.d.ts` | A library is published: Node refuses TypeScript files under `node_modules` | An internal script that never leaves the repository | [imports and extensions](typescript-support.md#imports-and-extensions) |

## Built-in API or dependency

| Options | Choose when | Avoid when | Link |
|---|---|---|---|
| Stable built-in (`fetch`, `util.parseArgs`, `util.styleText`, `fs.glob`, `--env-file`) | The built-in covers the task and `engines.node` is at or above its since version (`styleText` stable in 22.13, `fs.glob` in 24.0) | `engines.node` is below the since version | [web-platform globals](builtin-apis.md#web-platform-globals) |
| Experimental built-in (`URLPattern`, `EventSource`, `navigator.locks`) | An internal tool on a pinned Node where API churn is acceptable | A published library or an unpinned runtime: stability marks change between releases, and `EventSource` needs `--experimental-eventsource` | [web-platform globals](builtin-apis.md#web-platform-globals) |
| `node:sqlite` (release candidate since 24.15) | An embedded local store; queries are short or run in a worker; values are bound, not interpolated | Long queries on a request path, because every call is synchronous; a server database is needed | [node:sqlite](builtin-apis.md#nodesqlite-rc-since-2415) |
| npm dependency | The built-ins lack the feature, such as a WebSocket server (the global `WebSocket` is the browser-compatible client) | A stable built-in already does the job | [builtin-apis.md](builtin-apis.md#web-platform-globals) |

## Environment variables from a file

| Options | Choose when | Avoid when | Link |
|---|---|---|---|
| `--env-file=.env` | Local development and scripts; real environment variables win, and later files override earlier ones | The file may be absent (a missing file is an error) or untrusted (the permission model does not cover it) | [env files](cli-flags.md#env-files) |
| `--env-file-if-exists=.env.local` | An optional override file that may be absent (added in 22.9) | The file is required and a missing one should stop startup | [env files](cli-flags.md#env-files) |
| `process.loadEnvFile(path)` | The program decides at run time which file to load; the default path is `./.env` | A `NODE_OPTIONS` line in the file must take effect: at run time it has none | [config and CLI helpers](builtin-apis.md#config-and-cli-helpers) |
| `util.parseEnv(text)` | A string must be parsed without touching `process.env`, for example in tests | Variables must reach `process.env` and child processes | [config and CLI helpers](builtin-apis.md#config-and-cli-helpers) |
| Real environment only | Production: the orchestrator or a secret manager injects the values | Local development needs many variables and has no orchestrator | [secrets](security.md#secrets) |

## Where Node options live

Precedence, highest first: command line and `NODE_OPTIONS`, then `NODE_OPTIONS` set in an env file, then the config file.

| Options | Choose when | Avoid when | Link |
|---|---|---|---|
| Command line (or the `package.json` script that runs it) | Default: the flags sit next to the command | The same flags must apply to every Node process the tool starts | [dev loop](cli-flags.md#dev-loop) |
| `NODE_OPTIONS` | A flag must reach every Node process, children included, such as `--import` instrumentation | The flag is not allowed there: Node exits with an error for options such as `-p` or a script file | [NODE_OPTIONS](cli-flags.md#node_options) |
| `node.config.json` with `--config-file` | Many options (`nodeOptions`, `test`, `permission`) belong in one versioned file; stable since 24.23 | `engines.node` is below 24.23 (use `--experimental-config-file`, added in 23.10) or the file is untrusted | [config file](cli-flags.md#config-file) |

## Test runner

| Options | Choose when | Avoid when | Link |
|---|---|---|---|
| `node:test` with `node:assert/strict` | Libraries, CLIs and servers: no install, stable since 20.0, `.ts` files run through type stripping | Tests need module mocking or coverage without experimental flags | [basics](testing-node-test.md#basics) |
| Vitest (see the `vitest` skill) | The repository already runs Vitest, or module mocking and coverage must not depend on experimental Node flags | A dependency-free setup is required | [coverage](testing-node-test.md#coverage-x) |

## Spawning a process

| Options | Choose when | Avoid when | Link |
|---|---|---|---|
| `execFile(file, args)` | A short command with modest output: no shell, buffered, `maxBuffer` defaults to 1 MiB | The output can exceed `maxBuffer` | [spawning processes](fs-and-child-process.md#spawning-processes) |
| `spawn(cmd, args)` | Long-running, large or interactive output: streams, no shell by default | Only a small final output is needed, or stdout and stderr will not both be read: an undrained pipe stalls the child | [spawning processes](fs-and-child-process.md#spawning-processes) |
| `fork(module)` | The child is a Node script that needs IPC (`process.send`, `'message'`) | The child is not a Node script, or no messages are exchanged | [spawning processes](fs-and-child-process.md#spawning-processes) |
| `exec(command)` | A constant command string that needs shell features | Any part of the string comes from outside: shell metacharacters run arbitrary commands | [command injection](security.md#command-injection) |
| `spawn` or `execFile` with `shell: true` and an args array | Never for new code: use no shell with an args array, or one constant command string | Always: runtime deprecation DEP0190 since 24.0 | [deprecations](deprecations.md#removed-or-runtime-deprecated-in-240) |
| `execSync`, `spawnSync`, `execFileSync` | CLIs, build scripts and startup configuration (the documented use) | Servers: each call blocks the event loop | [don't block](performance.md#dont-block) |

## Reading a file

| Options | Choose when | Avoid when | Link |
|---|---|---|---|
| `readFile` | The file is small and bounded, or `JSON.parse` needs the whole text | The size is unbounded: a huge file exceeds buffer and string limits | [large files](fs-and-child-process.md#large-files) |
| `createReadStream` with `pipeline` | Copying, compressing or transforming data with backpressure and cleanup on error | The whole content is needed at once | [streams and backpressure](performance.md#streams-and-backpressure) |
| `filehandle.readLines()` | Line-by-line text processing (since 18.11) | The data is binary | [large files](fs-and-child-process.md#large-files) |
| `fs.openAsBlob()` | A large file is uploaded with `fetch` without loading it (stable since 24.0) | The file changes after the Blob is created: reading the Blob fails | [large files](fs-and-child-process.md#large-files) |

## Writing a file

| Options | Choose when | Avoid when | Link |
|---|---|---|---|
| `writeFile` | The output is disposable, or readers tolerate partial content | A crash mid-write would corrupt a config or state file | [fs/promises basics](fs-and-child-process.md#fspromises-basics) |
| Temp file in the same directory, then `rename` | Readers must see the old file or the new one, never a partial one | The temp file sits on another filesystem: `rename` fails with `EXDEV` | [atomic writes](fs-and-child-process.md#atomic-writes-temp--rename) |
| `mkdtempDisposable` with `await using` | Scratch space tied to one block (since 24.4) | The directory must outlive the block: use `mkdtemp` and clean up yourself | [temp dirs](fs-and-child-process.md#temp-dirs) |

## Bounding concurrency

| Options | Choose when | Avoid when | Link |
|---|---|---|---|
| `Promise.all` | A small fixed set of independent tasks; fail fast | Thousands of items: all start at once (`EMFILE`, exhausted sockets) | [concurrency limits](performance.md#concurrency-limits) |
| Bounded pool (N workers pulling from a shared index) | Many items hit files, sockets or an API | A handful of items: the pool adds code and no benefit | [concurrency limits](performance.md#concurrency-limits) |
| `Promise.allSettled` | Partial failure is acceptable and every result is needed | One failure should cancel the rest: share an `AbortController` instead | [concurrency limits](performance.md#concurrency-limits) |
| `for...of` with `await` | Order matters, or each step needs the previous result | The steps are independent I/O: latencies add up | [concurrency limits](performance.md#concurrency-limits) |

## CPU-heavy work

| Options | Choose when | Avoid when | Link |
|---|---|---|---|
| Yield inside the loop (`await setImmediate()` every N items) | A short CPU burst, such as one pass over a long array; the Node guide calls this partitioning | The work takes seconds or runs on every request: partitioning spends the same CPU time on the loop thread | [don't block](performance.md#dont-block) |
| `worker_threads` pool | CPU-bound JavaScript; `ArrayBuffer`s are transferred or a `SharedArrayBuffer` is shared | The work is I/O-bound (the docs say workers do not help much), or each task starts its own worker: creation can cost more than the task | [worker_threads](performance.md#worker_threads) |
| `child_process.fork` | A separate heap or crash isolation is needed | Many small tasks, because objects are serialized both ways; one child per client risks a fork bomb | [worker_threads](performance.md#worker_threads) |
| More processes behind a load balancer | Many independent requests need throughput across cores | One request's CPU work: more processes do not speed up a single request | [worker_threads](performance.md#worker_threads) |

## Ending the process

| Options | Choose when | Avoid when | Link |
|---|---|---|---|
| `process.exitCode = n`, then return | Default: stdout and stderr flush, and pending work and `finally` blocks finish (the documented approach) | A handle keeps the loop open (server, timer, watcher): the process never exits, so close or `unref()` it | [exitCode vs exit()](process-lifecycle.md#exit-exitcode-vs-exit) |
| `process.exit(n)` | The process must stop now, after synchronous cleanup | Output goes to a pipe: POSIX pipe writes are asynchronous, so output can be truncated | [exitCode vs exit()](process-lifecycle.md#exit-exitcode-vs-exit) |
| Throw and leave the error uncaught | An unrecoverable programmer error: the docs call this safer than `process.exit()` | Cleanup or a specific exit code is needed first | [fatal error policy](process-lifecycle.md#fatal-error-policy) |

## Handling fatal errors

| Options | Choose when | Avoid when | Link |
|---|---|---|---|
| Default (`--unhandled-rejections=throw`) | A service under a supervisor: an unhandled rejection becomes an uncaught exception and exits 1 | Connections must drain before exit | [fatal error policy](process-lifecycle.md#fatal-error-policy) |
| `unhandledRejection` handler that logs and starts shutdown | Context must be logged and work drained before a non-zero exit | The handler only logs and keeps serving: the failure is hidden | [fatal error policy](process-lifecycle.md#fatal-error-policy) |
| `uncaughtException` handler | Synchronous cleanup and logging, then exit | The goal is to resume normal work: the docs say that is not safe | [fatal error policy](process-lifecycle.md#fatal-error-policy) |
| `uncaughtExceptionMonitor` | Telemetry that must not change crash behavior | Cleanup must run: the monitor only observes | [fatal error policy](process-lifecycle.md#fatal-error-policy) |

## Sandboxing

| Options | Choose when | Avoid when | Link |
|---|---|---|---|
| Permission model (`--permission` with `--allow-*`) | Trusted code must not reach unintended files, processes, workers, addons, WASI or the inspector; stable since 22.13 and 23.5 | The code is untrusted: the docs call it a seat belt, symlinks are followed outside the grants, and open file descriptors bypass it | [permission model](security.md#permission-model-stable-since-2213--235) |
| `--permission-audit` | Rolling the model out: violations go to `diagnostics_channel` and nothing is denied (since 24.20) | Enforcement is required: `--permission` wins when both are set | [permission model](security.md#permission-model-stable-since-2213--235) |
| OS isolation (container, separate user, seccomp) | The code is untrusted, or network access must be restricted (network is not a permission-model resource) | Only accidental access by trusted code needs guarding: the model is lighter | [permission model](security.md#permission-model-stable-since-2213--235) |

## Password hashing

| Options | Choose when | Avoid when | Link |
|---|---|---|---|
| `crypto.scrypt` | Default on every Node 24; defaults are N 16384, r 8, p 1, `maxmem` 32 MiB | The cost is raised without raising `maxmem`: the call errors when about `128 * N * r` exceeds it | [crypto](security.md#crypto) |
| `crypto.argon2` or `argon2Sync` | Argon2 is required; `engines.node` is 24.7 or newer; `argon2id` with a nonce of at least 8 bytes (16 recommended) | `engines.node` is below 24.7 | [crypto](builtin-apis.md#crypto) |
| `crypto.pbkdf2` | A standard or policy requires PBKDF2; iterations are set as high as possible and the salt is at least 16 bytes | Nothing requires PBKDF2 | [crypto](security.md#crypto) |
| A plain hash (`crypto.hash`, `createHash`) | Checksums and fingerprints of non-secret data | Passwords or tokens that need a slow, salted derivation | [crypto](security.md#crypto) |

## Finding a problem

| Options | Choose when | Avoid when | Link |
|---|---|---|---|
| `--cpu-prof` | The process is slow or CPU-bound; the profile is written before exit (stable since 22.4) | The process is killed before it can exit: handle SIGTERM and exit normally | [CPU profiling](diagnostics.md#cpu-profiling) |
| `--heap-prof` | Memory grows and the allocating code is unknown (sampling; stable since 22.4) | You need what retains the objects: take heap snapshots | [heap profiling and snapshots](diagnostics.md#heap-profiling-and-snapshots) |
| Heap snapshots (`v8.writeHeapSnapshot()`, `--heapsnapshot-signal`, `--heapsnapshot-near-heap-limit`) | A leak: compare snapshots and follow the retainers | The host has no memory headroom, or snapshots may leave the machine: they hold heap data, secrets included | [memory leak procedure](diagnostics.md#memory-leak-procedure) |
| Diagnostic report (`--report-on-fatalerror`, `--report-uncaught-exception`, `process.report.writeReport()`) | A crash, hang or out-of-memory in production: JavaScript and native stacks, handles and resource usage | Environment variables must not appear in the report: set `process.report.excludeEnv` (since 23.3) | [diagnostic reports](diagnostics.md#diagnostic-reports) |
| Inspector (`--inspect`, `--inspect-brk`, `--inspect-wait`) | Interactive debugging; `--inspect-wait` waits for a debugger without breaking (since 22.2) | The host address is public, such as `0.0.0.0`: that allows remote code execution | [inspector](diagnostics.md#inspector) |
| `monitorEventLoopDelay`, `performance.eventLoopUtilization()` | A running service shows latency spikes: measure event-loop lag and utilization | You need the function that burns CPU: take a CPU profile | [perf_hooks](diagnostics.md#perf_hooks) |

## Sources

- https://nodejs.org/docs/latest-v24.x/api/esm.html
- https://nodejs.org/docs/latest-v24.x/api/modules.html
- https://nodejs.org/docs/latest-v24.x/api/packages.html
- https://nodejs.org/docs/latest-v24.x/api/typescript.html
- https://nodejs.org/docs/latest-v24.x/api/globals.html
- https://nodejs.org/docs/latest-v24.x/api/util.html
- https://nodejs.org/docs/latest-v24.x/api/process.html
- https://nodejs.org/docs/latest-v24.x/api/cli.html
- https://nodejs.org/docs/latest-v24.x/api/sqlite.html
- https://nodejs.org/docs/latest-v24.x/api/test.html
- https://nodejs.org/docs/latest-v24.x/api/child_process.html
- https://nodejs.org/docs/latest-v24.x/api/fs.html
- https://nodejs.org/docs/latest-v24.x/api/stream.html
- https://nodejs.org/docs/latest-v24.x/api/worker_threads.html
- https://nodejs.org/docs/latest-v24.x/api/permissions.html
- https://nodejs.org/docs/latest-v24.x/api/crypto.html
- https://nodejs.org/docs/latest-v24.x/api/deprecations.html
- https://nodejs.org/docs/latest-v24.x/api/perf_hooks.html
- https://nodejs.org/en/learn/asynchronous-work/dont-block-the-event-loop

Verified against Node.js 24.23.0 on 2026-12-03.
