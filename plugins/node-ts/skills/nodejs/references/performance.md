# Performance in Node 24

Scope: keeping the event loop responsive, streaming with backpressure, offloading CPU work, caching, and measuring before optimizing.

Applies to: Node.js 24 LTS (>= 24.11.0; coverage ends at 24.23.0)

## Contents

- [Event loop model](#event-loop-model)
- [Don't block](#dont-block)
- [Streams and backpressure](#streams-and-backpressure)
- [Concurrency limits](#concurrency-limits)
- [worker_threads](#worker_threads)
- [Caching](#caching)
- [Startup](#startup)
- [Measuring](#measuring)
- [Memory](#memory)
- [Sources](#sources)

## Event loop model

- One JS thread. Phases: timers -> pending -> poll (I/O) -> check (`setImmediate`) -> close. Microtasks (promises) and `process.nextTick` run between every callback; nextTick first.
- libuv threadpool (default 4, `UV_THREADPOOL_SIZE`) runs fs, `dns.lookup`, crypto (`pbkdf2`, `scrypt`, `randomBytes` async), zlib. Saturating it stalls unrelated fs calls.
- Network I/O uses the OS (epoll/kqueue/IOCP), not the pool.

## Don't block

| Blocking | Instead |
|---|---|
| `fs.*Sync` in request paths | `fs/promises` (sync OK at startup and in CLIs) |
| `JSON.parse`/`stringify` of MB-size payloads | stream-parse, smaller payloads, or a worker |
| `crypto.pbkdf2Sync`, `scryptSync` | async versions (threadpool) |
| tight loops over large arrays | chunk with `await setImmediate()` from `timers/promises`, or a worker |
| catastrophic regex | bounded input, linear patterns (see `security.md`) |
| `zlib.*Sync` | streaming `zlib.createGzip()` / `pipeline` |
| `child_process.execSync` | `execFile` with promisify |
| `node:sqlite` long queries (sync by design) | index, paginate, or run in a worker |

Yielding a long loop:

```js
import { setImmediate as yieldLoop } from 'node:timers/promises';
for (let i = 0; i < items.length; i++) {
  work(items[i]);
  if (i % 1_000 === 0) await yieldLoop();
}
```

Avoid `process.nextTick` recursion and unbounded promise chains — they starve I/O.

## Streams and backpressure

```js
import { pipeline } from 'node:stream/promises';
import { createReadStream, createWriteStream } from 'node:fs';
import { createGzip } from 'node:zlib';

await pipeline(createReadStream(src), createGzip(), createWriteStream(dst), { signal });
```

- Always `pipeline` (not `.pipe()`): it propagates errors and destroys all streams on failure.
- Async generators as transforms:
  ```js
  await pipeline(source, async function* (chunks) {
    for await (const c of chunks) yield transform(c);
  }, dest);
  ```
- Manual writes: respect `write()` returning `false` — `await once(stream, 'drain')`.
- Reading a file line by line: `for await (const line of (await open(p)).readLines())` or `readline.createInterface({ input, crlfDelay: Infinity })`.
- `highWaterMark` defaults: 64 KiB for byte streams (raised from 16 KiB in 22.0), 16 objects in object mode. `stream.getDefaultHighWaterMark()` / `setDefaultHighWaterMark()` read or change them.
- Web streams interop: `Readable.toWeb()`, `Readable.fromWeb()`; `fetch` bodies are Web streams.

## Concurrency limits

`Promise.all(items.map(fetchOne))` on 10 000 items opens 10 000 sockets/files (EMFILE). Bound it:

```js
async function mapLimit(items, limit, fn) {
  const out = new Array(items.length);
  let next = 0;
  await Promise.all(Array.from({ length: Math.min(limit, items.length) }, async () => {
    while (next < items.length) { const i = next++; out[i] = await fn(items[i], i); }
  }));
  return out;
}
```

Or `Readable.from(items).map(fn, { concurrency: 8 })` (experimental helper). Use `Promise.allSettled` when partial failure is acceptable.

## worker_threads

For CPU-bound JS (parsing, hashing large data, image work). Not for I/O.

```js
// pool-less one-shot
import { Worker } from 'node:worker_threads';
function runTask(data) {
  return new Promise((resolve, reject) => {
    const w = new Worker(new URL('./task.js', import.meta.url), { workerData: data });
    w.once('message', resolve); w.once('error', reject);
    w.once('exit', (c) => c !== 0 && reject(new Error(`worker exit ${c}`)));
  });
}
// task.js
import { parentPort, workerData } from 'node:worker_threads';
parentPort.postMessage(heavy(workerData));
```

- Reuse workers via a pool (size ≈ `os.availableParallelism()`, since 18.14); spawning costs ~ tens of ms and memory.
- Transfer, don't copy: `postMessage(buf, [buf.buffer])` for ArrayBuffers; `SharedArrayBuffer` + `Atomics` for shared state.
- Workers can be `.ts` files under type stripping.
- `resourceLimits: { maxOldGenerationSizeMb }` caps a worker's heap.
- `worker.getHeapStatistics()` (24.0) for per-worker memory.
- `child_process.fork` / `cluster` for process-level isolation or multi-core HTTP; prefer a process manager / container replicas over `cluster` in new code.

## Caching

- Memoize expensive pure work in a `Map` with a size bound (LRU) and TTL; unbounded caches are the #1 leak.
- Cache promises, not values, to dedupe concurrent misses: `cache.set(key, p = load(key)); p.catch(() => cache.delete(key))`.
- `WeakMap` keyed by objects lets entries die with the key.
- HTTP: keep-alive is on by default for `http.globalAgent` (since 19); `fetch` pools connections per origin — reuse, don't create agents per request.
- Precompile: hoist `new RegExp`, `db.prepare()`, `new Intl.*Format` out of hot paths.

## Startup

- `module.enableCompileCache()` / `NODE_COMPILE_CACHE` (stable 24.15) cuts CLI startup.
- Lazy-load heavy deps with `await import()` inside the command that needs them.
- Type stripping adds little; avoid `--experimental-transform-types` in hot startup paths.
- Single-file executables / startup snapshots (`--build-snapshot`) exist for extreme cases.

## Measuring

| Tool | Use |
|---|---|
| `performance.now()`, `performance.mark/measure` | timings (`node:perf_hooks` or global `performance`) |
| `perf_hooks.monitorEventLoopDelay({ resolution: 20 })` | event-loop lag histogram (`.percentile(99)`, nanoseconds) |
| `performance.eventLoopUtilization()` | ELU 0–1; >0.9 means saturated |
| `performance.timerify(fn)` + `PerformanceObserver` | function timing |
| `node --cpu-prof` | CPU profile -> Chrome DevTools / speedscope |
| `node --prof` + `node --prof-process` | V8 tick profile |
| `process.cpuUsage()`, `process.threadCpuUsage()` (23.9) | CPU time |

```js
import { monitorEventLoopDelay } from 'node:perf_hooks';
const h = monitorEventLoopDelay({ resolution: 20 }); h.enable();
setInterval(() => { console.error('p99 lag ms', h.percentile(99) / 1e6); h.reset(); }, 10_000).unref();
```

Rules: measure in production mode, warm up (JIT), compare medians over many runs, change one thing at a time.

## Memory

- Default old-space limit depends on system memory (often ~2–4 GiB on 64-bit). Containers: set `--max-old-space-size` or `--max-old-space-size-percentage` to ~75% of the container limit; `process.constrainedMemory()` reads the cgroup limit.
- Buffers live outside the JS heap (`external`/`arrayBuffers` in `process.memoryUsage()`).
- Leak hunting: see `diagnostics.md`.

## Sources
- https://nodejs.org/en/learn/asynchronous-work/event-loop-timers-and-nexttick
- https://nodejs.org/en/learn/asynchronous-work/dont-block-the-event-loop
- https://nodejs.org/en/learn/modules/backpressuring-in-streams
- https://nodejs.org/docs/latest-v24.x/api/stream.html
- https://nodejs.org/docs/latest-v24.x/api/worker_threads.html
- https://nodejs.org/docs/latest-v24.x/api/perf_hooks.html

Verified against Node.js 24.23.0 on 2026-12-02.
