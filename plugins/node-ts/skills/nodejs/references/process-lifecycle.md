# Process lifecycle: signals, shutdown, errors, exit codes, stdio

Scope: how a Node 24 process starts, stays alive, handles signals and fatal errors, and exits cleanly; stdio rules for CLIs and stdio-protocol servers.

Applies to: Node.js 24 LTS (>= 24.11.0; coverage ends at 24.23.0)

## Contents

- [What keeps a process alive](#what-keeps-a-process-alive)
- [Exit: exitCode vs exit()](#exit-exitcode-vs-exit)
- [Exit codes](#exit-codes)
- [Signals](#signals)
- [Graceful shutdown template](#graceful-shutdown-template)
- [Fatal error policy](#fatal-error-policy)
- [stdio etiquette](#stdio-etiquette)
- [Child-side concerns](#child-side-concerns)
- [Sources](#sources)

## What keeps a process alive

- Pending ref'ed handles: servers, sockets, timers, child processes, workers, `fs.watch`, stdin in flowing mode.
- `timer.unref()`, `server.unref()`, `child.unref()` stop a handle from keeping the process alive. `process.ref/unref(obj)` (S since 24.23) for objects with `ref`/`unref`.
- Unresolved promises do **not** keep it alive. A top-level `await` on a promise that never settles exits with code 13 and a warning.
- Debug "why won't it exit": `process.getActiveResourcesInfo()`.

## Exit: exitCode vs exit()

| Do | Why |
|---|---|
| `process.exitCode = 1` and let the loop drain | stdout/stderr flushed, `finally` and pending writes complete |
| `process.exit(code)` only when you must stop now | synchronous; drops pending async work and can truncate piped stdout |

- `'exit'` handlers must be synchronous. `'beforeExit'` fires when the loop empties (not on `process.exit()` or signals) and may schedule more work.
- Exit codes must be integers (DEP0164: coercion removed).
- `process.exitCode` is honored if no explicit code is passed to `process.exit()`.

## Exit codes

| Code | Meaning |
|---|---|
| 0 | success |
| 1 | uncaught exception / unhandled rejection (default) / generic failure |
| 3, 4, 5, 6, 7 | internal parse/bootstrap/V8/handler errors |
| 9 | invalid argument (bad CLI option) |
| 10 | internal JS runtime failure |
| 12 | invalid debug argument |
| 13 | unsettled top-level await |
| 14 | snapshot failure |
| >128 | killed by signal: 128 + signal number (SIGINT 130, SIGTERM 143, SIGKILL 137) |

`util.convertProcessSignalToExitCode('SIGTERM')` -> 143 (since 24.14).

## Signals

| Signal | Default Node behavior | Notes |
|---|---|---|
| `SIGINT` (Ctrl-C) | exit 130 | installing a listener disables the default |
| `SIGTERM` | exit 143 | sent by Docker/k8s/systemd; **`'exit'` handlers do not run** without a listener |
| `SIGHUP` | exit | terminal closed; Windows: ~10 s before forced kill |
| `SIGKILL`, `SIGSTOP` | cannot be caught | |
| `SIGUSR1` | starts the inspector | `--disable-sigusr1` (22.14) to prevent |
| `SIGPIPE` | ignored | writes to closed pipe emit `EPIPE` errors instead |
| `SIGBREAK` | Windows Ctrl-Break | |

- Windows supports `SIGINT`, `SIGBREAK`, `SIGHUP` listeners; `process.kill(pid, 'SIGTERM')` there terminates unconditionally.
- As PID 1 in a container, Node gets no default signal handling from the kernel — handle SIGTERM explicitly or use `--init` / tini.
- `npm run`/`pnpm run` wrappers may not forward signals reliably; in containers run `node` directly (`CMD ["node", "dist/server.js"]`).

## Graceful shutdown template

```js
import { setTimeout as delay } from 'node:timers/promises';

const cleanups = [];                 // push async () => {...} in reverse-dependency order
let shuttingDown = false;

async function shutdown(reason, code = 0) {
  if (shuttingDown) return;
  shuttingDown = true;
  console.error(`shutting down: ${reason}`);
  const force = setTimeout(() => { console.error('forced exit'); process.exit(code || 1); }, 10_000);
  force.unref();
  for (const fn of cleanups.reverse()) {
    try { await fn(); } catch (err) { console.error('cleanup failed', err); code ||= 1; }
  }
  process.exitCode = code;           // let the loop drain; force timer is unref'd
}

for (const sig of ['SIGINT', 'SIGTERM']) process.once(sig, () => shutdown(sig, 0));

// HTTP example
cleanups.push(() => new Promise((res) => { server.close(() => res()); server.closeIdleConnections(); }));
```

- `server.close()` stops accepting and waits for in-flight requests; `closeIdleConnections()` (18.2) drops idle keep-alive sockets; `closeAllConnections()` is the hard stop.
- Abort in-flight work with a shared `AbortController` whose signal you pass to fetch/child processes/streams.
- A second Ctrl-C should force: use `process.on` with a counter instead of `once` if you want that.
- `await using` / `Symbol.asyncDispose` resources (24.0) are disposed when their block exits, not on signals.

## Fatal error policy

```js
process.on('unhandledRejection', (reason) => {
  console.error('unhandled rejection', reason);
  process.exitCode = 1;
  shutdown('unhandledRejection', 1);
});
process.on('uncaughtException', (err, origin) => {
  console.error(`uncaught exception (${origin})`, err);
  process.exit(1);                 // state is unknown: do not keep serving
});
```

- Default `--unhandled-rejections=throw`: an unhandled rejection becomes an uncaught exception -> exit 1.
- After `uncaughtException` the process is in an undefined state. Log synchronously and exit; restart via the supervisor. Do not use it to "keep running".
- `'uncaughtExceptionMonitor'` observes without changing behavior (good for telemetry).
- `process.setUncaughtExceptionCaptureCallback(fn)` is for frameworks/REPLs, not apps.
- `'warning'` event: route `process.emitWarning` output; suppress specific codes with `--disable-warning`.
- Errors in `EventEmitter`s without an `'error'` listener throw — always attach one to streams, sockets, child processes, servers.

## stdio etiquette

| Stream | Use for |
|---|---|
| stdout | program output / protocol messages only |
| stderr | logs, progress, warnings, diagnostics |
| stdin | input / protocol messages |

Stdio-protocol servers (JSON-RPC over stdio, language servers, MCP servers):

- stdout carries **only** framed protocol messages. A single stray `console.log` corrupts the stream.
- Route all logging to stderr: `console.error`, `process.stderr.write`, or a logger with `destination: 2`. Optionally redirect at startup: `console.log = console.error` (or `console.info`/`console.debug` likewise).
- Libraries that print to stdout must be configured or wrapped. Node's own warnings already go to stderr.
- Handle `stdin` `'end'`/`'close'` as a shutdown trigger (parent went away); also handle `EPIPE` on stdout.
- Don't call `process.exit()` right after writing a response — the write may be async for pipes. Set `exitCode` and let it drain, or `stdout.write(msg, () => process.exit())`.

stdout/stderr write modes: files are synchronous everywhere; TTYs synchronous on POSIX, asynchronous on Windows; **pipes and sockets asynchronous on POSIX**, synchronous on Windows. So on Linux/macOS a stdio server's stdout (a pipe) is async: large output followed by `process.exit()` can be truncated.

CLIs:

- Check `process.stdout.isTTY` before colors/spinners; `util.styleText` honors `NO_COLOR`/`FORCE_COLOR` and TTY.
- Exit non-zero on failure (set `exitCode`), print the error message (not the stack) to stderr unless `--verbose`.
- Handle `EPIPE` when piped to `head`: `process.stdout.on('error', (e) => { if (e.code === 'EPIPE') process.exit(0); throw e; })`.

## Child-side concerns

- When spawned with an IPC channel (`fork`), `process.send` exists and `'disconnect'` fires when the parent goes away — exit then.
- Orphaned children: on parent exit, children keep running unless you kill them (`child.kill()` in your cleanup, or `detached: false` + process groups).
- `process.ppid` changes to 1 (or a subreaper) if the parent dies — poll or rely on stdin close.

## Sources
- https://nodejs.org/docs/latest-v24.x/api/process.html
- https://nodejs.org/docs/latest-v24.x/api/process.html#exit-codes
- https://nodejs.org/docs/latest-v24.x/api/process.html#signal-events
- https://nodejs.org/docs/latest-v24.x/api/http.html#serverclosecallback
- https://nodejs.org/docs/latest-v24.x/api/cli.html#--unhandled-rejectionsmode

Verified against Node.js 24.23.0 on 2026-12-02.
