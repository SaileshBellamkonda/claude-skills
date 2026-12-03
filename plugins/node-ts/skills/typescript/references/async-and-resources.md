# Async code and resource management

Scope: promises, cancellation, concurrency, async iteration and deterministic cleanup (`using`) in TypeScript on Node.js 24.

Applies to: TypeScript 7.0 (native `tsc`), with `since` versions back to 4.4

## Contents

- [Floating promises](#floating-promises)
- [Choosing a combinator](#choosing-a-combinator)
- [Cancellation with AbortSignal](#cancellation-with-abortsignal)
- [Promise.withResolvers and Promise.try](#promisewithresolvers-and-promisetry)
- [using / await using (since 5.2)](#using--await-using-since-52)
- [DisposableStack / AsyncDisposableStack](#disposablestack--asyncdisposablestack)
- [Async iteration](#async-iteration)
- [Concurrency limits](#concurrency-limits)
- [Async initialization](#async-initialization)
- [Timers](#timers)
- [Anti-patterns](#anti-patterns)
- [Sources](#sources)

Lib requirements (types only; Node 24 implements all of these at runtime):

| Feature | tsconfig `lib` entry |
|---|---|
| `Promise.withResolvers`, `Object.groupBy`, `Map.groupBy` | `es2024` |
| `Promise.try`, iterator helpers (`.map`, `.filter`, `.take`, `.toArray` on iterators) | `es2025` |
| `using`, `await using`, `Disposable`, `DisposableStack`, `SuppressedError`, `Symbol.dispose` | `esnext.disposable` (or `esnext`) |
| `Array.fromAsync` | `esnext.array` (or `esnext`) |
| `AbortSignal.timeout` / `.any`, `node:timers/promises` | `@types/node` (`types: ["node"]`) |

## Floating promises

Every promise must be awaited, returned, or explicitly handled. An unhandled rejection crashes Node by default (`--unhandled-rejections=throw`).

```ts
// Bad
saveAudit(event);                       // rejection is lost or crashes the process later
items.forEach(async (i) => await put(i)); // forEach ignores the returned promises

// Good
await saveAudit(event);
await Promise.all(items.map((i) => put(i)));
for (const i of items) await put(i);      // sequential on purpose

// Intentional fire-and-forget: mark it and handle errors
void saveAudit(event).catch((error: unknown) => logger.warn({ err: error }, "audit failed"));
```

- Enable lint rules `no-floating-promises` and `no-misused-promises` (async callbacks passed where `void` is expected, e.g. `addEventListener`, `setInterval`), see the `oxlint` skill.
- `return await` inside `try` blocks, so the rejection is caught there; elsewhere `return promise` is fine.
- Do not mix `.then()` chains and `await` in one function.

## Choosing a combinator

| Need | Use | Rejects when |
|---|---|---|
| All results, fail fast | `Promise.all` | First rejection (others keep running) |
| All outcomes, never fail | `Promise.allSettled` | Never; inspect `status` |
| First success | `Promise.any` | All reject → `AggregateError` |
| First settled (timeout race) | `Promise.race` | First settles with rejection |

```ts
const [user, orders] = await Promise.all([loadUser(id), loadOrders(id)]); // tuple types preserved

const results = await Promise.allSettled(urls.map((u) => fetch(u)));
const failed = results.filter((r): r is PromiseRejectedResult => r.status === "rejected");
```

- Prefer `AbortSignal.timeout(ms)` over `Promise.race` with a timer: race leaves the losing work running and the timer pending.
- `Promise.all` does not cancel the others on failure; pass a shared `AbortController` signal and abort it in a `catch` if the work is expensive.

## Cancellation with AbortSignal

Accept an optional `signal` in every long-running async API and pass it down.

```ts
export interface FetchJsonOptions {
  readonly signal?: AbortSignal | undefined;
  readonly timeoutMs?: number | undefined;
}

export async function fetchJson(url: string, options: FetchJsonOptions = {}): Promise<unknown> {
  const signals = [AbortSignal.timeout(options.timeoutMs ?? 10_000)];
  if (options.signal) signals.push(options.signal);
  const res = await fetch(url, { signal: AbortSignal.any(signals) }); // aborts on whichever fires first
  if (!res.ok) throw new Error(`GET ${url} failed with ${res.status}`);
  return (await res.json()) as unknown;
}
```

- `AbortSignal.timeout(ms)` aborts with a `TimeoutError` DOMException; a manual `controller.abort()` gives an `AbortError` (or the `reason` you pass).
- `AbortSignal.any([...])` combines signals.
- In your own loops: `signal.throwIfAborted()` at checkpoints; for callbacks, `signal.addEventListener("abort", fn, { once: true })` or `events.addAbortListener(signal, fn)` which returns a `Disposable` (`using _ = addAbortListener(...)`).
- Distinguish cancellation from failure: `if (error instanceof DOMException && error.name === "AbortError") ...` (or `"TimeoutError"`); do not log it as an error.

## Promise.withResolvers and Promise.try

```ts
// Bad: escaping resolvers via closure variables with `!`
let resolve!: (v: Buffer) => void;
const p = new Promise<Buffer>((r) => { resolve = r; });

// Good (ES2024)
const { promise, resolve, reject } = Promise.withResolvers<Buffer>();
stream.once("data", resolve);
stream.once("error", reject);
await promise;

// Promise.try (ES2025): run a sync-or-async function and get a promise; sync throws become rejections
const result = await Promise.try(() => maybeSyncHandler(input));
```

## using / await using (since 5.2)

Deterministic cleanup at scope exit, like `try/finally` but composable. Disposal runs in reverse declaration order, also on throw.

```ts
class TempDir implements AsyncDisposable {
  readonly path: string;
  private constructor(path: string) { this.path = path; }
  static async create(prefix: string): Promise<TempDir> {
    return new TempDir(await mkdtemp(join(tmpdir(), prefix)));
  }
  async [Symbol.asyncDispose](): Promise<void> {
    await rm(this.path, { recursive: true, force: true });
  }
}

export async function buildArchive(): Promise<void> {
  await using dir = await TempDir.create("build-");
  using lock = acquireLock("build");          // sync Disposable
  await writeFiles(dir.path);
} // lock disposed, then dir removed, even if writeFiles throws
```

- `using` needs `Symbol.dispose`; `await using` accepts `Symbol.asyncDispose` or `Symbol.dispose`.
- `null`/`undefined` values are allowed and skipped.
- If disposal throws while another error is propagating, you get a `SuppressedError` (`.error` = disposal error, `.suppressed` = original).
- Disposable Node APIs (per `@types/node` 24) include `fs/promises` `FileHandle` and `Dir` (async), `net.Server` (async), `Worker` (async), `ChildProcess`, `readline.Interface`, `Timeout`/`Immediate` from `setTimeout`/`setImmediate`, and the return value of `events.addAbortListener`. Check the type for `[Symbol.dispose]`/`[Symbol.asyncDispose]`.
- A `using` binding is `const`; it cannot be reassigned or destructured.

## DisposableStack / AsyncDisposableStack

For a variable number of resources, or for adopting non-disposable APIs.

```ts
export class FileSet implements AsyncDisposable {
  readonly handles: readonly FileHandle[];
  readonly #stack: AsyncDisposableStack;
  private constructor(handles: FileHandle[], stack: AsyncDisposableStack) {
    this.handles = handles;
    this.#stack = stack;
  }
  static async open(paths: readonly string[]): Promise<FileSet> {
    await using stack = new AsyncDisposableStack();   // closes everything opened so far if a later open() throws
    const handles: FileHandle[] = [];
    for (const p of paths) handles.push(stack.use(await open(p)));
    return new FileSet(handles, stack.move());         // success: ownership moves to the FileSet
  }
  async [Symbol.asyncDispose](): Promise<void> { await this.#stack.disposeAsync(); }
}

await using files = await FileSet.open(["a.txt", "b.txt"]);
```

| Method | `DisposableStack` | `AsyncDisposableStack` |
|---|---|---|
| Add disposable | `use(value)` | `use(value)` (async or sync disposable) |
| Wrap any value | `adopt(value, onDispose)` | `adopt(value, onDisposeAsync)` |
| Add callback | `defer(fn)` | `defer(fn)` |
| Transfer ownership | `move()` | `move()` |
| Dispose now | `dispose()` | `disposeAsync()` |

Pattern above: acquire into a local stack, `move()` it into the owning object only on success, so a partial initialization is cleaned up.

## Async iteration

```ts
import { createReadStream } from "node:fs";
import { createInterface } from "node:readline";
import { on } from "node:events";

for await (const line of createInterface({ input: createReadStream(path) })) handle(line);

// Async generator: lazy, back-pressured, cancellable via return()/break
export async function* paginate<T>(fetchPage: (cursor?: string) => Promise<Page<T>>): AsyncGenerator<T, void, undefined> {
  let cursor: string | undefined;
  do {
    const page = await fetchPage(cursor);
    yield* page.items;
    cursor = page.next;
  } while (cursor !== undefined);
}

for await (const [req] of on(server, "request", { signal })) { /* events as an async iterator */ }

const all = await Array.fromAsync(paginate(fetchUsers)); // collect (lib esnext.array)
```

- `break`/`return`/throw inside `for await` calls the iterator's `return()`, so generators run their `finally` blocks.
- Do not `for await` over an array of promises created up front (unhandled rejections if one rejects early); use `Promise.all` or create them lazily.

## Concurrency limits

Unbounded `Promise.all(items.map(...))` over thousands of items exhausts sockets/memory. Bound it.

```ts
export async function mapLimit<T, R>(
  items: readonly T[], limit: number, fn: (item: T, index: number) => Promise<R>,
): Promise<R[]> {
  const results = new Array<R>(items.length);
  let next = 0;
  async function worker(): Promise<void> {
    while (next < items.length) {
      const i = next++;
      results[i] = await fn(items[i] as T, i);
    }
  }
  await Promise.all(Array.from({ length: Math.min(limit, items.length) }, worker));
  return results;
}
```

Or use a small library (e.g. `p-limit`) if the codebase already depends on one. For streams, `stream.Readable.prototype.map(fn, { concurrency })` exists in Node.

## Async initialization

Constructors cannot be `async`. Do not start async work in a constructor.

```ts
// Bad: floating promise, errors lost, object used before ready
class Db { constructor(url: string) { this.connect(url); } }

// Good: static async factory + private constructor
class Db implements AsyncDisposable {
  readonly #pool: Pool;
  private constructor(pool: Pool) { this.#pool = pool; }
  static async connect(url: string, signal?: AbortSignal): Promise<Db> {
    return new Db(await createPool(url, { signal }));
  }
  async [Symbol.asyncDispose](): Promise<void> { await this.#pool.end(); }
}
await using db = await Db.connect(env.DATABASE_URL);
```

Lazy one-time init: cache the promise, not the value (`#ready ??= this.#init()`), and clear it on failure so the next call retries.

## Timers

```ts
import { setTimeout as sleep, setInterval } from "node:timers/promises";

await sleep(500, undefined, { signal });           // rejects with AbortError on abort
for await (const _ of setInterval(1_000, undefined, { signal })) await poll();
```

- Prefer `node:timers/promises` over wrapping `setTimeout` in `new Promise`.
- `{ ref: false }` option (or `timer.unref()`) so a background timer does not keep the process alive.
- Retry with backoff: compute delay, `await sleep(delay, undefined, { signal })`, cap attempts, retry only errors known to be transient.

## Anti-patterns

- `async` function that never awaits (returns a promise for no reason) or `await` on a non-promise.
- `new Promise(async (resolve) => ...)` (async executor: thrown errors are lost).
- Wrapping an existing promise in `new Promise` (explicit-construction anti-pattern).
- Sequential `await` in a loop over independent work that could run concurrently (and the reverse: unbounded parallelism).
- Ignoring `signal` parameters, or creating timers/listeners with no cleanup.
- `process.on("unhandledRejection", () => {})` to silence crashes.

## Sources
- https://www.typescriptlang.org/docs/handbook/release-notes/typescript-5-2.html
- https://developer.mozilla.org/en-US/docs/Web/JavaScript/Reference/Statements/using
- https://developer.mozilla.org/en-US/docs/Web/JavaScript/Reference/Global_Objects/DisposableStack
- https://developer.mozilla.org/en-US/docs/Web/JavaScript/Reference/Global_Objects/Promise/withResolvers
- https://developer.mozilla.org/en-US/docs/Web/JavaScript/Reference/Global_Objects/Promise/try
- https://nodejs.org/api/globals.html#class-abortsignal
- https://nodejs.org/api/timers.html#timers-promises-api
- https://nodejs.org/api/events.html#eventsaddabortlistenersignal-listener
- https://typescript-eslint.io/rules/no-floating-promises/

Verified against TypeScript 7.0.2 on 2026-12-02.
