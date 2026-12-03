# fs and child_process idioms

Scope: correct, modern patterns for file system work and subprocesses in Node 24.

Applies to: Node.js 24 LTS (>= 24.11.0; coverage ends at 24.23.0)

## Contents

- [fs/promises basics](#fspromises-basics)
- [Errors](#errors)
- [Directories](#directories)
- [Atomic writes (temp + rename)](#atomic-writes-temp--rename)
- [Temp dirs](#temp-dirs)
- [Globbing (fs.glob, stable in 24)](#globbing-fsglob-stable-in-24)
- [Watching](#watching)
- [Large files](#large-files)
- [Spawning processes](#spawning-processes)
- [Output handling](#output-handling)
- [Cancellation and timeouts](#cancellation-and-timeouts)
- [Windows notes](#windows-notes)
- [Sources](#sources)

## fs/promises basics

```js
import { readFile, writeFile, mkdir, rm, stat, readdir, cp, rename, open, access, constants } from 'node:fs/promises';
const text = await readFile(p, 'utf8');                      // { encoding, signal }
const json = JSON.parse(await readFile(p, 'utf8'));
await writeFile(p, data, { encoding: 'utf8', flush: true }); // flush: fsync before close (21.0 / 20.10)
```

- Use `fs/promises` in async code; sync APIs are fine at startup/CLIs.
- Don't check-then-act (`existsSync` then `readFile`) — just try and handle `ENOENT`.
- `fs.exists` (callback) is deprecated; `fs.existsSync` is fine for sync scripts but passing non-path types is runtime-deprecated (DEP0187).
- Access mode constants: `fs.constants.R_OK` — `fs.R_OK` etc. are runtime-deprecated (DEP0176, 24.0).
- `dirent.parentPath` — `dirent.path` was removed (DEP0178, 24.0).

## Errors

```js
try { await readFile(p, 'utf8'); }
catch (err) {
  if (err.code === 'ENOENT') return null;
  throw err;
}
```

Common codes: `ENOENT`, `EEXIST`, `EACCES`/`EPERM`, `EISDIR`, `ENOTDIR`, `ENOTEMPTY`, `EMFILE` (too many open files — bound concurrency), `EBUSY`/`EPERM` on Windows when a file is open elsewhere, `EXDEV` (rename across devices).

## Directories

```js
await mkdir(dir, { recursive: true });                 // no error if it exists; returns first created path or undefined
await rm(dir, { recursive: true, force: true });       // rm -rf; force ignores ENOENT
await rm(dir, { recursive: true, force: true, maxRetries: 3, retryDelay: 100 }); // Windows EBUSY
const entries = await readdir(dir, { withFileTypes: true, recursive: true });   // recursive since 20.1
for (const e of entries) if (e.isFile()) console.log(path.join(e.parentPath, e.name));
await cp(src, dst, { recursive: true, force: true, filter: (s) => !s.includes('node_modules') });
```

- `fs.rmdir(p, { recursive: true })` is deprecated — use `rm`.
- `fs.cp` is stable since 22.3.
- `opendir` + `for await` for huge directories; close the `Dir` (or `await using`), GC-closing is deprecated (DEP0200).

## Atomic writes (temp + rename)

```js
import { open, rename, rm } from 'node:fs/promises';
import { randomBytes } from 'node:crypto';
import path from 'node:path';

export async function writeFileAtomic(file, data) {
  const tmp = path.join(path.dirname(file), `.${path.basename(file)}.${randomBytes(6).toString('hex')}.tmp`);
  try {
    await using fh = await open(tmp, 'wx', 0o644);     // wx: fail if exists
    await fh.writeFile(data);
    await fh.sync();                                    // durability before rename
  } catch (err) { await rm(tmp, { force: true }); throw err; }
  try { await rename(tmp, file); }                      // atomic replace on same filesystem
  catch (err) { await rm(tmp, { force: true }); throw err; }
}
```

- The temp file must be in the **same directory** (same filesystem) — `rename` across devices fails with `EXDEV` and isn't atomic.
- For full durability also fsync the directory on POSIX (`open(dir,'r')` then `.sync()`); skip on Windows.
- Windows: `rename` over a file held open by another process fails with `EPERM`/`EBUSY`; retry with backoff.
- Concurrent writers: serialize per path (in-process mutex) or use a lock file with `open(lock, 'wx')`.
- Preserve mode/ownership explicitly if replacing an existing file.

## Temp dirs

```js
import { mkdtemp, mkdtempDisposable } from 'node:fs/promises';
import os from 'node:os';
const dir = await mkdtemp(path.join(os.tmpdir(), 'myapp-'));       // clean up yourself
{ await using tmp = await mkdtempDisposable(path.join(os.tmpdir(), 'myapp-'));  // 24.4
  // tmp.path; removed recursively at block end
}
```

## Globbing (fs.glob, stable in 24)

```js
import { glob } from 'node:fs/promises';
for await (const f of glob('src/**/*.ts', { cwd: root, exclude: ['**/node_modules/**', '**/*.d.ts'] })) { ... }
const files = (await Array.fromAsync(glob(['**/*.json', '**/*.yaml'], { cwd: root }))).sort();
```

- Added 22.0, stable 24.0; `fs.glob` (callback), `fs.globSync`, `fsPromises.glob` (async iterator).
- Options: `cwd`, `exclude` (function `(entry) => boolean` returning true to skip, or glob patterns since 23.7/22.14), `withFileTypes` (22.2), `cwd` as URL (24.1), `followSymlinks` (24.16).
- Negation (`!pattern`) inside the pattern list is not supported — use `exclude`. Results are relative to `cwd`; order is not guaranteed — sort if you need determinism.

## Watching

`fs.watch(path, { recursive, signal })` / `fsPromises.watch()` async iterator.

Caveats:

- Events are only `'rename'` and `'change'`; editors that save via rename produce `rename` events and may replace the inode — re-watch files, or watch the directory.
- `filename` can be `null` (platform-dependent); events are often duplicated — debounce (e.g. 50–100 ms) and re-`stat`.
- `recursive: true` works on macOS, Windows and Linux (Linux since 19.1). Recursive watching of big trees on Linux uses many inotify watches (`fs.inotify.max_user_watches`).
- Not reliable on network filesystems (NFS, SMB), Docker bind mounts on macOS/Windows, WSL accessing Windows drives. Fall back to polling (`fs.watchFile` with `interval`, or a library offering polling).
- `fs.watchFile` polls `stat` — portable but CPU-heavy; use for few files only.
- Always close watchers (`watcher.close()` or `signal`), or the process never exits.

```js
const ac = new AbortController();
try {
  for await (const { eventType, filename } of watch(dir, { recursive: true, signal: ac.signal })) schedule(filename);
} catch (err) { if (err.name !== 'AbortError') throw err; }   // ac.abort() ends the loop with AbortError
```

## Large files

- Stream: `createReadStream` + `pipeline` (see `performance.md`); don't `readFile` multi-GB files (Buffer max ~4 GiB / string max ~512 MiB).
- Line-by-line: `for await (const line of fh.readLines())`.
- Random access: `fh.read({ buffer, position })`.
- `fs.openAsBlob(path)` (19.8) for `fetch` uploads without reading into memory.

## Spawning processes

| API | Shell? | Output | Use |
|---|---|---|---|
| `execFile(file, args, opts)` | no | buffered (`maxBuffer` default 1 MiB) | short commands with modest output |
| `spawn(cmd, args, opts)` | no | streams | long-running, large or interactive output |
| `fork(module, args)` | no | IPC channel | Node child with `process.send` |
| `exec(cmdString)` | **yes** | buffered | only constant strings, never user input |
| `*Sync` variants | — | — | CLIs/build scripts only |

```js
import { execFile, spawn } from 'node:child_process';
import { promisify } from 'node:util';
const execFileP = promisify(execFile);

const { stdout } = await execFileP('git', ['rev-parse', 'HEAD'], { cwd, timeout: 5_000, signal, maxBuffer: 4 << 20 });

const child = spawn('ffmpeg', ['-i', input, out], { stdio: ['ignore', 'pipe', 'pipe'], signal, timeout: 60_000, killSignal: 'SIGKILL' });
child.stderr.setEncoding('utf8').on('data', (d) => log(d));
const [code, sig] = await once(child, 'close');           // import { once } from 'node:events'
if (code !== 0) throw new Error(`ffmpeg exited ${code ?? sig}`);
```

Rules:

- **Never** build a shell string from untrusted input; pass an args array without `shell`. `shell: true` with an args array is runtime-deprecated (DEP0190): args are concatenated unescaped. `shell: ''` is deprecated (DEP0196).
- Use `--` before user-supplied positionals to prevent option injection.
- Always attach `'error'` (spawn failure such as `ENOENT` arrives there, not as an exit code).
- Wait for `'close'` (stdio flushed), not `'exit'`, before using collected output.
- Set `env` explicitly when isolation matters: `{ env: { PATH: process.env.PATH, LANG: 'C' } }`.
- `stdio: 'inherit'` for passthrough; `'ignore'` for unused streams (prevents pipe buffers filling and the child blocking).
- `windowsHide: true` for GUI apps on Windows.

## Output handling

- Promisified `execFile` rejects on non-zero exit with `err.code` (exit code), `err.signal`, `err.stdout`, `err.stderr`, and `err.killed` on timeout.
- `maxBuffer` exceeded -> child killed, `ERR_CHILD_PROCESS_STDIO_MAXBUFFER`.
- Large output: `spawn` + stream; drain both stdout and stderr or the child can deadlock on a full pipe.
- Use `encoding: 'buffer'` for binary output.

## Cancellation and timeouts

- `signal` (AbortSignal) kills the child with `killSignal` (default `SIGTERM`) and rejects with `AbortError`.
- `timeout` (ms) does the same after the duration.
- Kill process trees: spawn with `detached: true` (new process group on POSIX) then `process.kill(-child.pid, 'SIGTERM')`; on Windows use `taskkill /pid <pid> /T /F` via `execFile`.
- Children do not die when the parent exits; track and kill them in shutdown (see `process-lifecycle.md`).

## Windows notes

- `spawn('npm', ...)` fails (`npm` is `npm.cmd`); `.cmd`/`.bat` need a shell since the 2024 security fix (EINVAL otherwise). Prefer invoking `node` with the JS entry directly (`process.execPath`) or a resolved `.exe`.
- Paths: use `path.join`/`path.resolve`, `url.fileURLToPath(import.meta.url)`; never string-concat `/`.
- File locking semantics differ: open files cannot be deleted/renamed; retry `rm`/`rename`.

## Sources
- https://nodejs.org/docs/latest-v24.x/api/fs.html
- https://nodejs.org/docs/latest-v24.x/api/child_process.html
- https://nodejs.org/docs/latest-v24.x/api/deprecations.html#DEP0190
- https://nodejs.org/en/blog/vulnerability/april-2024-security-releases-2

Verified against Node.js 24.23.0 on 2026-12-02.
