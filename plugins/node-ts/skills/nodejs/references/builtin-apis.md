# Built-in APIs worth using instead of dependencies

Scope: modern Node 24 globals and core-module APIs, with the version they appeared and their stability at 24.23. Prefer these over npm packages.

Applies to: Node.js 24 LTS (>= 24.11.0; coverage ends at 24.23.0)

## Contents

- [Language features (V8 13.6, all S)](#language-features-v8-136-all-s)
- [Web-platform globals](#web-platform-globals)
- [HTTP client and server bits](#http-client-and-server-bits)
- [Config and CLI helpers](#config-and-cli-helpers)
- [node:sqlite (RC since 24.15)](#nodesqlite-rc-since-2415)
- [Async context](#async-context)
- [Crypto](#crypto)
- [Streams and data](#streams-and-data)
- [Misc process/util](#misc-processutil)
- [Sources](#sources)

Stability legend: **S** stable · **RC** release candidate (1.2) · **AD** active development (1.1) · **X** experimental (1 / 1.0).

## Language features (V8 13.6, all S)

| Feature | Example |
|---|---|
| Explicit resource management (24.0) | `await using fh = await open(p)`; `using`, `DisposableStack`, `AsyncDisposableStack`, `Symbol.dispose` |
| `RegExp.escape` (24.0) | `new RegExp(RegExp.escape(userText))` |
| `Error.isError` (24.0) | cross-realm-safe error check; replaces `util.isError` / `util.types.isNativeError` |
| `Float16Array`, `Math.f16round` (24.0) | |
| `Promise.try` (23.0; in 24 baseline) | `Promise.try(() => maybeSync())` |
| Iterator helpers (22.0) | `iter.map().filter().take(5).toArray()` |
| Set methods (22.0) | `a.union(b)`, `intersection`, `difference`, `isSubsetOf` |
| `Object.groupBy`, `Map.groupBy` (21.0) | |
| `Promise.withResolvers` (22.0) | `const { promise, resolve, reject } = Promise.withResolvers()` |
| `Array.fromAsync` (22.0) | `await Array.fromAsync(asyncIterable)` |

Not in Node 24: `Uint8Array.fromBase64`/`toBase64`, `Math.sumPrecise`, Temporal. Use `Buffer.from(s, 'base64')`.

## Web-platform globals

| Global | Since | Stability | Notes |
|---|---|---|---|
| `fetch`, `Request`, `Response`, `Headers`, `FormData` | 18.0 | S (21.0) | undici 7; supports `signal`, `duplex: 'half'` for stream bodies |
| `WebSocket` (client) | 21.0 | S (22.4) | browser-compatible client; no server — use a library for servers |
| `URLPattern` | 24.0 | X | `new URLPattern({ pathname: '/users/:id' }).exec(url)?.pathname.groups.id` |
| `URL.parse(str, base)` | 22.1 | S | returns `null` instead of throwing; `URL.canParse` 19.9 |
| `navigator` | 21.0 | AD | `hardwareConcurrency`, `language(s)`, `platform`, `userAgent`; `navigator.locks` 24.5 (X) |
| `structuredClone` | 17.0 | S | deep copy incl. Map/Set/Date/typed arrays; not functions/classes |
| `AbortController`, `AbortSignal.timeout(ms)`, `AbortSignal.any([...])` | 15 / 17.3 / 20.3 | S | universal cancellation |
| `CompressionStream` / `DecompressionStream` | 18.0 | S (22.15) | `'gzip'`, `'deflate'`, `'deflate-raw'`; `'brotli'` since 24.7 |
| `ReadableStream`, `WritableStream`, `TransformStream`, `TextEncoderStream` | 18.0 | S (22.15) | Web streams |
| `Blob`, `File` | 18 / 20 | S | `fs.openAsBlob(path)` (19.8) |
| `BroadcastChannel`, `MessageChannel` | 18 / 15 | S | |
| `CustomEvent`, `EventTarget` | 18.7 / 15 | S | |
| `crypto` (WebCrypto `crypto.subtle`, `crypto.randomUUID()`) | 17.6 | S | |
| `EventSource` | 22.3 | X | needs `--experimental-eventsource` |
| `localStorage` / `sessionStorage` | 22.4 | RC | needs `--experimental-webstorage` (+ `--localstorage-file`) in 24.x |

```js
const res = await fetch(url, { signal: AbortSignal.timeout(5_000) });
if (!res.ok) throw new Error(`HTTP ${res.status}`);
const data = await res.json();
```

## HTTP client and server bits

- Proxy from env: `NODE_USE_ENV_PROXY=1` (24.0) or `--use-env-proxy` (24.5, AD) makes `fetch`/`http` honor `HTTP_PROXY`/`HTTPS_PROXY`/`NO_PROXY`. `http.setGlobalProxyFromEnv()` since 24.14.
- System CAs: `--use-system-ca` (23.8) or `NODE_USE_SYSTEM_CA=1` (24.6); extra CAs via `NODE_EXTRA_CA_CERTS`.
- `http.isValidHeaderName()` / `isValidHeaderValue()` since 24.23.
- Server timeouts and hardening: see `security.md`.

## Config and CLI helpers

| API | Since | Notes |
|---|---|---|
| `process.loadEnvFile(path = './.env')` | 20.12 / 21.7 | loads into `process.env`; does not override existing vars |
| `util.parseEnv(text)` | 20.12 / 21.7 | returns an object, no side effects |
| `util.parseArgs({ args, options, allowPositionals, strict })` | 18.3, S 20.0 | `{ values, positionals }`; `tokens: true` for raw tokens |
| `util.styleText(format, text, { stream, validateStream })` | 20.12, S 22.13 | respects `NO_COLOR`/TTY by default; formats: names, arrays, hex `#rrggbb` |
| `util.stripVTControlCharacters(str)` | 16.11 | |
| `util.inspect`, `util.format` | — | `%o %O %j %d %s` |
| `util.getCallSites()` | 22.9 | `{ sourceMap: true }` option |
| `util.diff(a, b)` | 22.15 | line/array diff entries |
| `util.aborted(signal, resource)` | 19.7 | promise resolving on abort |

```js
import { parseArgs, styleText } from 'node:util';
const { values, positionals } = parseArgs({
  options: { verbose: { type: 'boolean', short: 'v' }, out: { type: 'string', default: 'dist' } },
  allowPositionals: true,
});
console.error(styleText(['bold', 'red'], 'error:'), 'bad input');
```

## node:sqlite (RC since 24.15)

Synchronous SQLite, bundled (no native build). Only importable as `node:sqlite`. Unflagged 22.13/23.4.

```js
import { DatabaseSync } from 'node:sqlite';
using db = new DatabaseSync('app.db', { timeout: 5_000 });   // busy timeout (24.0)
db.exec('PRAGMA journal_mode = WAL; CREATE TABLE IF NOT EXISTS kv(k TEXT PRIMARY KEY, v TEXT) STRICT');
const put = db.prepare('INSERT INTO kv(k, v) VALUES (?, ?) ON CONFLICT(k) DO UPDATE SET v = excluded.v');
put.run('a', '1');                                     // { changes, lastInsertRowid }
const rows = db.prepare('SELECT * FROM kv WHERE k = :k').all({ k: 'a' });
```

- Options: `open`, `readOnly`, `enableForeignKeyConstraints` (true), `enableDoubleQuotedStringLiterals` (false), `allowExtension`, `timeout`, `readBigInts`, `returnArrays` (24.0), `allowBareNamedParameters` (true), `allowUnknownNamedParameters`, `defensive` (24.12; default true since 24.14), `limits` (24.15).
- `StatementSync`: `run`, `get`, `all`, `iterate` (22.13), `columns()`, `setReadBigInts`, `setReturnArrays`, `expandedSQL`, `sourceSQL`; `close()` / `[Symbol.dispose]` since 24.22.
- `DatabaseSync`: `function()` and `aggregate()` (24.0) UDFs, `createSession`/`applyChangeset`, `createTagStore()` (24.9), `setAuthorizer()` (24.10), `serialize`/`deserialize` (24.16), `isOpen`, `isTransaction`, `[Symbol.dispose]`.
- `sqlite.backup(db, path)` (23.8) is async.
- Always bind parameters; never interpolate SQL. It is synchronous: keep queries short or move heavy work to a worker.

## Async context

```js
import { AsyncLocalStorage } from 'node:async_hooks';
const als = new AsyncLocalStorage();
als.run({ requestId }, () => handle(req));     // als.getStore() inside any async continuation
```

- In 24.0 `AsyncLocalStorage` is backed by `AsyncContextFrame` (faster, fewer edge cases). Opt out: `--no-async-context-frame`.
- `AsyncLocalStorage.bind(fn)` / `AsyncLocalStorage.snapshot()` capture the current context for later callbacks.
- Avoid raw `async_hooks.createHook` — experimental and slow.

## Crypto

| API | Since | Notes |
|---|---|---|
| `crypto.randomUUID()` | 14.17 | v4 |
| `crypto.randomUUIDv7()` | 24.16 | time-ordered v7 |
| `crypto.hash(alg, data, enc = 'hex')` | 21.7 / 20.12 | one-shot, faster than `createHash` for small inputs |
| `crypto.timingSafeEqual(a, b)` | 6.6 | equal-length buffers; compare HMACs/tokens |
| `crypto.scrypt` / `pbkdf2` | — | password hashing |
| `crypto.argon2()` / `argon2Sync()` | 24.7 | Argon2 password hashing (needs OpenSSL 3.2+ build) |
| `crypto.encapsulate` / `decapsulate` | 24.7 | KEM (ML-KEM etc., OpenSSL 3.5) |
| `crypto.webcrypto.subtle` | 17 | Ed25519/X25519 supported; post-quantum algorithms added in 24.7+ (OpenSSL 3.5 builds) |

- `crypto.createCipher`/`createDecipher` are removed — use `createCipheriv` with a random IV, prefer `aes-256-gcm` and set `authTagLength`.
- `crypto.fips` is deprecated -> `crypto.getFips()`/`setFips()`.

## Streams and data

- `stream/promises`: `pipeline(src, ...transforms, dest, { signal })`, `finished()`.
- `Readable.from(iterable)`, `stream.compose()`, `Readable.toWeb()` / `Readable.fromWeb()`.
- Readable helpers `.map({concurrency})`, `.filter`, `.take`, `.toArray()` exist but are **X**.
- `events.once(emitter, 'event', { signal })`, `events.on()` async iterator.
- `timers/promises`: `setTimeout(ms, value, { signal })`, `setInterval()` async iterator, `scheduler.wait()`.
- `node:stream/iter` / `filehandle.pull()` need `--experimental-stream-iter` (24.20, X) — avoid.

## Misc process/util

- `process.getBuiltinModule(id)` (22.3) — sync builtin access in any module type.
- `process.execve(file, args, env)` (22.15, X) — replace the process image (POSIX).
- `process.ref(obj)` / `process.unref(obj)` (22.14; S since 24.23).
- `process.finalization.register(obj, cb)` (22.5, X) — cleanup at exit without leaking.
- `process.constrainedMemory()` / `availableMemory()` (22.0) — cgroup-aware limits.
- `process.threadCpuUsage()` (23.9).
- `util.convertProcessSignalToExitCode(signal)` (24.14).
- `worker.getHeapStatistics()` (24.0).

## Sources
- https://nodejs.org/docs/latest-v24.x/api/globals.html
- https://nodejs.org/docs/latest-v24.x/api/util.html
- https://nodejs.org/docs/latest-v24.x/api/sqlite.html
- https://nodejs.org/docs/latest-v24.x/api/crypto.html
- https://nodejs.org/docs/latest-v24.x/api/async_context.html
- https://nodejs.org/en/blog/release/v24.0.0

Verified against Node.js 24.23.0 on 2026-12-02.
