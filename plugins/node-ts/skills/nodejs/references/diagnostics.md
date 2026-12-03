# Diagnostics: debugging, profiling, finding leaks

Scope: Node 24 inspector, CPU/heap profiling, heap snapshots, diagnostic reports, `diagnostics_channel`, `perf_hooks`, and a procedure for memory leaks.

Applies to: Node.js 24 LTS (>= 24.11.0; coverage ends at 24.23.0)

## Contents

- [Inspector](#inspector)
- [CPU profiling](#cpu-profiling)
- [Heap profiling and snapshots](#heap-profiling-and-snapshots)
- [Diagnostic reports](#diagnostic-reports)
- [Tracing hangs and exits](#tracing-hangs-and-exits)
- [diagnostics_channel](#diagnostics_channel)
- [perf_hooks](#perf_hooks)
- [Memory leak procedure](#memory-leak-procedure)
- [Common leak sources](#common-leak-sources)
- [Sources](#sources)

## Inspector

| Flag | Behavior |
|---|---|
| `--inspect[=host:port]` | start inspector (default `127.0.0.1:9229`) |
| `--inspect-brk` | break before user code |
| `--inspect-wait` | (22.2) wait for a debugger to attach, no break |
| `--inspect=0` | random port (printed to stderr) |
| `kill -USR1 <pid>` | enable inspector on a running process (POSIX) |

- Attach: Chrome `chrome://inspect`, VS Code "Attach", or `node inspect` CLI.
- Never bind `0.0.0.0` on shared networks — the inspector is remote code execution. Use SSH tunnels.
- Under `--permission`, the inspector needs `--allow-inspector` (24.12).
- `--experimental-network-inspection` shows `fetch`/`http` in DevTools Network tab (X).
- Programmatic: `import inspector from 'node:inspector'` (`inspector.open()`, `inspector.Session`).

## CPU profiling

```bash
node --cpu-prof --cpu-prof-dir=./profiles app.js          # .cpuprofile written on exit
node --cpu-prof --cpu-prof-interval=100 app.js             # microseconds between samples
```

- Open in Chrome DevTools (Performance tab) or speedscope.
- Process must exit normally (not SIGKILL) for the file to be written — handle SIGTERM and exit.
- `--prof` + `node --prof-process isolate-*.log` gives a text tick summary.
- `--enable-source-maps` makes stacks map to TS sources (stripped TS needs no source maps).

## Heap profiling and snapshots

| Tool | Use |
|---|---|
| `--heap-prof` (S 22.4) | sampling allocation profile on exit (`.heapprofile`) — cheap, shows *who allocates* |
| `v8.writeHeapSnapshot(path?)` | full snapshot now (`.heapsnapshot`); blocks, needs ~2x heap memory |
| `--heapsnapshot-signal=SIGUSR2` | snapshot on signal |
| `--heapsnapshot-near-heap-limit=3` | up to N snapshots as heap nears its limit (no longer experimental 24.13.1) |
| `v8.getHeapStatistics()`, `v8.getHeapSpaceStatistics()` | numbers |
| `process.memoryUsage()` | `rss`, `heapTotal`, `heapUsed`, `external`, `arrayBuffers`; `process.memoryUsage.rss()` is cheap |
| `--trace-gc` (V8) | one line per GC |
| `--expose-gc` + `global.gc()` | force GC before measuring (tests only) |

Snapshots contain all heap data including secrets — treat them as sensitive. Workers: `worker.getHeapSnapshot()`.

## Diagnostic reports

```bash
node --report-on-fatalerror --report-uncaught-exception --report-on-signal --report-directory=./reports app.js
kill -USR2 <pid>    # default --report-signal
```

```js
process.report.writeReport();                   // JSON: JS + native stacks, heap, libuv handles, env, resource usage
const r = process.report.getReport();
```

- Use for crashes, hangs, OOMs in production. `--report-exclude-env` / `--report-exclude-network` to omit sensitive or slow parts; `--report-compact` for one-line JSON.

## Tracing hangs and exits

| Symptom | Tool |
|---|---|
| process won't exit | `process.getActiveResourcesInfo()`; `why-is-node-running`-style dump; check unclosed servers/intervals |
| who called `process.exit` | `--trace-exit` |
| where Ctrl-C landed | `--trace-sigint` |
| sync I/O after startup | `--trace-sync-io` |
| promise without handler | `--trace-promises`, `--unhandled-rejections=strict` |
| deprecation source | `--trace-deprecation`, `--throw-deprecation` |
| module resolution | `NODE_DEBUG=module`, `--trace-require-module` |
| warning origin | `--trace-warnings` |
| stack too short | `--stack-trace-limit=100`; `Error.stackTraceLimit = 100` |
| event loop stalls | `monitorEventLoopDelay`, `--cpu-prof` |

## diagnostics_channel

Stable pub/sub for instrumentation. Core publishes `http.client.request.start`, `http.server.request.start`, `undici:request:create`, `net.client.socket`, `node:permission-model:*` (audit), `tracing:node.test:*` and more.

```js
import dc from 'node:diagnostics_channel';
dc.subscribe('http.server.request.start', ({ request }) => console.error('req', request.method, request.url));

// Your library: publish cheaply
const ch = dc.channel('mylib:query');
if (ch.hasSubscribers) ch.publish({ sql });

// Tracing channel: start/end/asyncStart/asyncEnd/error
const tc = dc.tracingChannel('mylib:op');
await tc.tracePromise(async () => doWork(), { input });
```

Prefer `dc.subscribe(name, fn)` / `dc.unsubscribe(name, fn)`. `tracingChannel` is the basis for APM/OTel integrations.

## perf_hooks

```js
import { performance, PerformanceObserver, monitorEventLoopDelay, createHistogram } from 'node:perf_hooks';
performance.mark('a'); await work(); performance.measure('work', 'a');
new PerformanceObserver((list) => list.getEntries().forEach((e) => console.error(e.name, e.duration)))
  .observe({ entryTypes: ['measure', 'gc', 'http'] });
const elu = performance.eventLoopUtilization();
```

- Entry types include `gc`, `http`, `http2`, `dns`, `net`, `function` (via `performance.timerify`), `resource` (fetch).
- Clear marks/measures you create in long-running processes (`performance.clearMarks()`), they accumulate.

## Memory leak procedure

1. **Confirm**: chart `heapUsed` and `rss` over time under steady load (`process.memoryUsage()` every 30 s to stderr/metrics). A sawtooth that returns to baseline is not a leak; a rising floor is.
2. **Separate heap vs native**: rising `rss` with flat `heapUsed` -> Buffers/`external`, native addons, or fragmentation; check `arrayBuffers`/`external`.
3. **Reproduce small**: run locally with `--max-old-space-size=256` to fail fast; use `--heapsnapshot-near-heap-limit=2`.
4. **Three-snapshot technique**: warm up, snapshot A; run N iterations; snapshot B; run N more; snapshot C. In DevTools Memory tab, compare C vs B ("Objects allocated between snapshots"), sort by retained size; follow the **Retainers** path to the GC root.
5. **Allocation timeline / `--heap-prof`** to find the allocating call site.
6. Fix, then re-run step 1 for a long soak.

## Common leak sources

| Source | Fix |
|---|---|
| unbounded `Map`/object caches | LRU with max size, TTL, or `WeakMap` |
| event listeners added per request (`MaxListenersExceededWarning`) | `once`, remove in cleanup, `events.on` with `signal` |
| closures in long-lived timers/intervals | `clearInterval`, `unref`, AbortSignal |
| `AbortSignal.any` / long-lived signals collecting listeners | create per operation, remove listeners |
| promises that never settle held in arrays | timeouts, `Promise.race` with `AbortSignal.timeout` |
| global arrays of requests/logs | ring buffer |
| `AsyncLocalStorage` stores holding big objects | store ids, not payloads |
| un-consumed `fetch` response bodies | `await res.body?.cancel()` or read it |
| performance marks / histograms never cleared | `clearMarks`, `reset()` |
| `require.cache` / module re-imports with query strings | don't re-import modules in a loop |

## Sources
- https://nodejs.org/en/learn/diagnostics/memory/using-heap-snapshot
- https://nodejs.org/en/learn/getting-started/debugging
- https://nodejs.org/docs/latest-v24.x/api/diagnostics_channel.html
- https://nodejs.org/docs/latest-v24.x/api/perf_hooks.html
- https://nodejs.org/docs/latest-v24.x/api/report.html
- https://nodejs.org/docs/latest-v24.x/api/v8.html

Verified against Node.js 24.23.0 on 2026-12-02.
