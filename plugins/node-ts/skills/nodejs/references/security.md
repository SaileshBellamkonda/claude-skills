# Security hardening for Node 24 code

Scope: OWASP-Top-10-style risks as they appear in Node code, with the Node 24 API that prevents each. Use as a review checklist.

Applies to: Node.js 24 LTS (>= 24.11.0; coverage ends at 24.23.0)

## Contents

- [Checklist](#checklist)
- [Input validation](#input-validation)
- [Path traversal](#path-traversal)
- [Command injection](#command-injection)
- [Permission model (stable since 22.13 / 23.5)](#permission-model-stable-since-2213--235)
- [Secrets](#secrets)
- [Prototype pollution](#prototype-pollution)
- [ReDoS](#redos)
- [SSRF](#ssrf)
- [Crypto](#crypto)
- [HTTP server hardening](#http-server-hardening)
- [Dependencies](#dependencies)
- [Runtime flags](#runtime-flags)
- [Sources](#sources)

## Checklist

| Risk (OWASP) | Rule |
|---|---|
| Injection (A03) | `execFile`/`spawn` with arg arrays, never `shell: true` with user input; parameterized SQL |
| Broken access control (A01) | resolve + contain every user-supplied path; authorize per request |
| Crypto failures (A02) | `crypto.scrypt`/`argon2` for passwords, `timingSafeEqual` for secrets, AES-GCM with random IV |
| Insecure design (A04) | timeouts and size limits on all I/O |
| Misconfiguration (A05) | no `NODE_TLS_REJECT_UNAUTHORIZED=0`, no inspector on `0.0.0.0`, stack traces not sent to clients |
| Vulnerable deps (A06) | lockfile, `npm audit`/`pnpm audit`, minimal deps, prefer built-ins |
| Auth failures (A07) | rate limit, constant-time compare |
| Integrity (A08) | no `eval`/`new Function`/`vm` on input; `JSON.parse` + schema validation, never deserializers that run code |
| Logging (A09) | log to stderr/structured, redact secrets |
| SSRF (A10) | allowlist hosts, resolve then check IP, no redirects to internal ranges |

## Input validation

- Validate at the boundary with a schema (zod/valibot/ajv) — type annotations don't validate.
- Bound everything: body size, array length, string length, recursion depth, JSON nesting.
- Reject unknown keys; coerce types explicitly (`Number.parseInt(x, 10)` + `Number.isSafeInteger`).
- Use `URL.parse(input)` (returns `null`) instead of `url.parse()` (DEP0169, insecure parsing).

## Path traversal

```js
import path from 'node:path';
import { realpath } from 'node:fs/promises';

async function safeResolve(root, userPath) {
  const rootReal = await realpath(root);
  const target = path.resolve(rootReal, userPath);          // normalizes ../
  const rel = path.relative(rootReal, target);
  if (rel.startsWith('..') || path.isAbsolute(rel)) throw new Error('outside root');
  const real = await realpath(target).catch(() => target);  // follow symlinks if it exists
  const rel2 = path.relative(rootReal, real);
  if (rel2.startsWith('..') || path.isAbsolute(rel2)) throw new Error('symlink escape');
  return real;
}
```

- Never `target.startsWith(root)` alone: `/srv/app-evil` starts with `/srv/app`.
- Reject NUL bytes (`\0`) — fs throws `ERR_INVALID_ARG_VALUE`, but fail early with a clear error.
- On Windows also reject drive letters, UNC (`\\server`), and alternate data streams (`file.txt:stream`).
- TOCTOU: check-then-open races; open with `fs.open` and operate on the handle.

## Command injection

```js
import { execFile } from 'node:child_process';
import { promisify } from 'node:util';
const run = promisify(execFile);
const { stdout } = await run('git', ['log', '--format=%H', '--', userPath], {
  cwd: repo, timeout: 10_000, maxBuffer: 10 * 1024 * 1024, signal,
});
```

- `exec()` and `shell: true` pass a string to `/bin/sh` / `cmd.exe` — any `;`, `$()`, backticks, `&&` execute.
- `spawn(cmd, args, { shell: true })` is runtime-deprecated (DEP0190, 24.0): args are joined with spaces, **not escaped**.
- Put `--` before user-controlled positional args to stop option injection (`git log -- "$path"`); or validate they don't start with `-`.
- Never let input choose the executable. Use absolute paths or a fixed allowlist.
- Windows: `.bat`/`.cmd` cannot be spawned without a shell (since the 2024 fix, `EINVAL`); avoid passing user input to them at all.
- Pass a minimal `env` to children; don't forward secrets they don't need.

## Permission model (stable since 22.13 / 23.5)

```bash
node --permission --allow-fs-read=./ --allow-fs-write=./data app.js
node --permission-audit app.js     # 24.20: report violations via diagnostics_channel, don't block
```

- Restricts fs, child processes, workers, addons, WASI, inspector, OpenSSL store. **No network restriction in 24.x.**
- `process.permission.has('fs.write', '/path')`; `process.permission.drop('child')` irreversibly drops a grant at runtime.
- Denials throw `ERR_ACCESS_DENIED`.
- It is a seat belt for trusted code, **not a sandbox**: symlinks are followed outside grants, existing fds bypass it, malicious code can escape. Use OS isolation (containers, users, seccomp) for untrusted code.
- Config-file form: `"permission": { "allow-fs-read": ["./"] }`.

## Secrets

- Load from env or a secret manager; `--env-file` / `process.loadEnvFile` for local dev only. Keep `.env` out of VCS and out of `files` in package.json.
- Don't log `process.env`, request headers (`authorization`, `cookie`), or full error objects that embed config.
- Compare tokens with `crypto.timingSafeEqual(Buffer.from(a), Buffer.from(b))` after checking equal length (or compare HMAC digests, which are fixed length).
- Diagnostic reports include env vars: use `--report-exclude-env` in production.
- Child processes inherit `process.env` by default — pass `env: { PATH: process.env.PATH }` explicitly when spawning untrusted tools.

## Prototype pollution

- Never deep-merge untrusted objects into plain objects. Skip `__proto__`, `constructor`, `prototype` keys.
- Use `Object.create(null)` or `Map` for user-keyed dictionaries; `Object.hasOwn(obj, k)` instead of `k in obj`.
- `structuredClone` / `JSON.parse` create own `__proto__` keys (harmless) — but a later naive merge makes them dangerous.
- Hardening flag: `--disable-proto=delete` (or `=throw`) removes `Object.prototype.__proto__`. `--frozen-intrinsics` (X) freezes builtins.

## ReDoS

- Catastrophic backtracking blocks the event loop: avoid nested quantifiers like `(a+)+`, `(.*)*`, `(\w+\s?)*$` on user input.
- Cap input length before matching. Escape user text with `RegExp.escape` (24.0) when building patterns.
- Prefer `URL`, `path`, `util.parseArgs`, and parsers over hand-written regexes.

## SSRF

```js
import { lookup } from 'node:dns/promises';
import { BlockList, isIP } from 'node:net';
const deny = new BlockList();
deny.addSubnet('10.0.0.0', 8); deny.addSubnet('172.16.0.0', 12); deny.addSubnet('192.168.0.0', 16);
deny.addSubnet('127.0.0.0', 8); deny.addSubnet('169.254.0.0', 16); deny.addAddress('::1', 'ipv6');
deny.addSubnet('fc00::', 7, 'ipv6'); deny.addSubnet('fe80::', 10, 'ipv6');

const u = new URL(input);
if (!['https:'].includes(u.protocol)) throw new Error('scheme');
const addrs = await lookup(u.hostname, { all: true });
if (addrs.some((a) => deny.check(a.address, a.family === 6 ? 'ipv6' : 'ipv4'))) throw new Error('blocked');
const res = await fetch(u, { redirect: 'manual', signal: AbortSignal.timeout(5_000) });
```

- DNS rebinding: the fetch re-resolves. For strict guarantees connect to the checked IP (custom undici dispatcher `connect.lookup`) or use an egress proxy.
- Handle redirects manually and re-validate each `Location`.
- Block `file:`, `data:`, cloud metadata (`169.254.169.254`, `fd00:ec2::254`).

## Crypto

- Random: `crypto.randomBytes`, `crypto.randomUUID()`, `crypto.randomInt()`. Never `Math.random()` for tokens.
- Passwords: `crypto.scrypt(pw, salt, 64, { N: 2 ** 15, maxmem: 64 * 1024 * 1024 })` or `crypto.argon2` (24.7). Store salt + params.
- Symmetric: `aes-256-gcm` via `createCipheriv`, 12-byte random IV, store auth tag, pass `authTagLength` when deciphering (DEP0182).
- Removed: `crypto.createCipher` / `createDecipher`.

## HTTP server hardening

```js
import http from 'node:http';
const server = http.createServer({ requestTimeout: 30_000, headersTimeout: 10_000, maxHeaderSize: 16_384 }, handler);
server.keepAliveTimeout = 5_000;          // default 5 s
server.maxRequestsPerSocket = 1_000;
server.listen(3000, '127.0.0.1');
```

- Defaults: `requestTimeout` 300 000 ms, `headersTimeout` 60 000 ms. Lower them behind a proxy.
- Limit body size while streaming (`req.on('data')` counter or `stream.pipeline` with a byte limiter); reply 413.
- Never reflect `err.stack` to clients; set `Content-Type` + `X-Content-Type-Options: nosniff`.
- `--insecure-http-parser` disables strict parsing (request smuggling) — never use in production.
- Validate header values with `http.validateHeaderName/Value` (or `isValidHeaderName/Value`, 24.23) before setting user-derived headers (CRLF injection).

## Dependencies

- Commit the lockfile; install with `npm ci` / `pnpm install --frozen-lockfile`.
- Run `npm audit` / `pnpm audit` in CI; disable install scripts by default where the package manager allows (see the `pnpm` skill).
- Prefer built-ins (`fetch`, `node:test`, `util.parseArgs`, `fs.glob`, `node:sqlite`) to shrink the tree.
- Pin `engines.node` so security-relevant runtime behavior is predictable; stay on a supported LTS patch (security releases ship as 24.x.y).

## Runtime flags

| Flag | Effect |
|---|---|
| `--disable-proto=delete` | removes `__proto__` accessor |
| `--disallow-code-generation-from-strings` | `eval`/`new Function` throw |
| `--frozen-intrinsics` (X) | freeze builtins |
| `--permission ...` | restrict fs/child/worker |
| `--secure-heap=n` | OpenSSL secure heap for key material (POSIX) |
| `--inspect=127.0.0.1:9229` | never bind the inspector publicly |

## Sources
- https://nodejs.org/en/learn/getting-started/security-best-practices
- https://nodejs.org/docs/latest-v24.x/api/permissions.html
- https://nodejs.org/docs/latest-v24.x/api/child_process.html
- https://nodejs.org/docs/latest-v24.x/api/http.html
- https://owasp.org/Top10/
- https://cheatsheetseries.owasp.org/cheatsheets/Nodejs_Security_Cheat_Sheet.html

Verified against Node.js 24.23.0 on 2026-12-02.
