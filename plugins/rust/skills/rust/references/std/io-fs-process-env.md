# I/O, file system, processes, environment and time

Read/Write/BufRead, fs, `process::Command`, env, exit codes and `std::time` with current defaults.

Applies to: Rust 1.85-1.100.1, edition 2024 (APIs newer than 1.85 are tagged `(since 1.xx)`).

## Contents

- Read, Write, BufRead
- File system
- Processes
- Environment
- Time
- Exit codes
- Performance notes
- Sources

## Read, Write, BufRead

Default: wrap files and sockets in `BufReader`/`BufWriter` for many small reads/writes (default 8 KiB buffer); skip the
wrapper for one large `read_to_end`/`write_all`. `BufWriter` flushes on drop but swallows the error: call `flush()`
(or `into_inner()`) explicitly when the result matters. `stdout().lock()` once per loop, not per `println!`.

```rust
use std::io::{self, BufRead, BufReader, Read, Write};

fn main() -> io::Result<()> {
    let data = b"head\0body line\nnext\n";
    let mut r = BufReader::new(&data[..]);

    // skip_until (since 1.83): discard through the delimiter, returns bytes skipped.
    let skipped = r.skip_until(0)?;
    assert_eq!(skipped, 5);
    let mut line = String::new();
    r.read_line(&mut line)?;
    assert_eq!(line, "body line\n");
    assert_eq!(r.lines().next().transpose()?.as_deref(), Some("next"));

    // io::pipe (since 1.87): anonymous pipe, usable as Stdio for child processes.
    let (mut rd, mut wr) = io::pipe()?;
    wr.write_all(b"ping")?;
    drop(wr); // close the write end or read_to_string never finishes
    let mut s = String::new();
    rd.read_to_string(&mut s)?;
    assert_eq!(s, "ping");
    Ok(())
}
```

- `read_to_string` on untrusted input: bound it with `Read::take(limit)`.
- `io::copy(&mut r, &mut w)` for streaming; `io::Cursor<Vec<u8>>` for in-memory `Read + Write + Seek` in tests.
- `lines()` allocates a `String` per line; reuse one buffer with `read_line` + `clear()` in hot loops.
- `io::Error`: match on `kind()`; `ErrorKind` is `#[non_exhaustive]` so keep a `_` arm. 1.83 added 16 kinds
  (e.g. `HostUnreachable`, `NetworkUnreachable`, `StorageFull`, `NotSeekable`, `ResourceBusy`) and 1.85 added
  `QuotaExceeded` and `CrossesDevices`. Since 1.100 the OS error `ENOTSUP` maps to `ErrorKind::Unsupported` (on Unix
  it shares a value with `EOPNOTSUPP` on some systems): handle that kind for "not supported here" fallbacks.
- Add context (path, operation) when propagating `io::Error`; a bare "No such file" is useless. See
  `references/language/error-handling.md`.

## File system

Convenience first: `fs::read_to_string`, `fs::read`, `fs::write`; `File` + `BufReader` for streaming. Paths are
`impl AsRef<Path>`. `fs::exists` (since 1.81) returns `io::Result<bool>` and distinguishes "absent" from "cannot
check"; `Path::exists()` swallows errors, avoid it for correctness decisions (also racy: check-then-use is TOCTOU, so
open and handle the error instead).

```rust
use std::fs::{self, File, FileTimes};
use std::io;
use std::time::SystemTime;

fn main() -> io::Result<()> {
    let dir = std::env::temp_dir().join("fs_demo");
    fs::create_dir_all(&dir)?;
    let path = dir.join("state.txt");
    fs::write(&path, "v1")?;
    assert!(fs::exists(&path)?); // since 1.81

    let f = File::open(&path)?;
    // File::lock/lock_shared/try_lock/try_lock_shared/unlock (since 1.89): advisory whole-file locks.
    f.lock_shared()?;
    f.unlock()?;
    drop(f);

    // fs::set_times (since 1.99): set mtime/atime by path (set_times_nofollow does not follow symlinks).
    fs::set_times(&path, FileTimes::new().set_modified(SystemTime::now()))?;

    fs::remove_dir_all(&dir)
}
```

- Atomic replace: write to a temp file in the SAME directory, `sync_all()`, then `fs::rename` over the target.
- File locks are advisory and released on close; `try_lock` returns `Err(TryLockError::WouldBlock)` when held.
- `fs::read_dir` order is unspecified: sort when output must be stable. `fs::canonicalize` needs the path to exist.
- Use `tempfile` (crate) for temporary files/dirs in tests; see `references/testing/integration-environments.md`.
- `std::fs` calls block: from async code use the runtime's `spawn_blocking`/async fs wrappers.

## Processes

`Command` runs a program directly: arguments are NOT parsed by a shell, so there is no shell injection unless you
invoke `sh -c` yourself. Never build a command line by string-formatting untrusted input.

| Goal | Call |
|---|---|
| Run, capture all output | `Command::new(p).args([..]).output()?` (stdout/stderr piped, waits) |
| Run, inherit terminal, wait | `.status()?` |
| Long-running / stream | `.spawn()?` then `wait()` / `wait_with_output()` |
| Feed stdin | `.stdin(Stdio::piped())`, `child.stdin.take()`, write, then drop it |

```rust
use std::io::Write;
use std::process::{Command, Stdio};

fn main() -> std::io::Result<()> {
    let out = Command::new("echo").arg("a b").output()?; // "a b" is ONE argument
    assert!(out.status.success());
    assert_eq!(String::from_utf8_lossy(&out.stdout).trim(), "a b");

    let mut child = Command::new("cat")
        .stdin(Stdio::piped())
        .stdout(Stdio::piped())
        .spawn()?;
    child.stdin.take().expect("piped").write_all(b"abc")?; // dropping closes stdin
    let out = child.wait_with_output()?;
    assert_eq!(out.stdout, b"abc");
    Ok(())
}
```

- A non-zero exit is `Ok(ExitStatus)`: check `status.success()`; `Err` means spawn/IO failure.
- Pipe both stdout and stderr only if you drain both (otherwise the child blocks on a full pipe): `output()` does.
- Clear secrets: `Command::env_clear()` + explicit `env(..)`; pass secrets via stdin or env, not argv (visible to `ps`).
- Always `wait()` on spawned children (zombies); `Child::kill` then `wait`.
- `Command::new` resolves via `PATH`; use an absolute path for security-sensitive tools.
- Windows only (since 1.100): `os::windows::process::CommandExt::show_window(cmd_show)` sets `STARTUPINFO.wShowWindow`
  and `ChildExt::main_thread_handle()` borrows the child's main-thread handle.

## Environment

`env::var(k)` returns `Err` for unset OR non-UTF-8; use `env::var_os` when the value may be a path. `env::args()` panics on
non-UTF-8 arguments; `args_os()` does not. Parse arguments with a crate (`clap`) rather than by hand.

Edition 2024: `env::set_var` and `env::remove_var` are `unsafe` (racy with other threads reading the environment).
Default: never call them after threads start; pass configuration explicitly, or set variables on a `Command` for
children. In single-threaded tests, wrap in `unsafe { }` with a `// SAFETY:` note, or use a per-test serialisation.
`env::Vars` is `!Send`/`!Sync` since 1.98.

```rust
use std::env;

fn main() {
    let port: u16 = env::var("MYAPP_PORT").ok().and_then(|v| v.parse().ok()).unwrap_or(8080);
    assert!(port > 0);
    let home = env::var_os("HOME"); // Option<OsString>
    let _ = home;
}
```

Fail fast on invalid config at startup (typed config struct parsed once), not on first use.

## Time

`Instant` is monotonic: use it for durations and timeouts. `SystemTime` is wall clock and can go backwards: use it
for timestamps only (`duration_since(UNIX_EPOCH)` returns `Result`). Use `Duration` everywhere instead of bare
integers; units in names otherwise (`timeout_ms`).

```rust
use std::time::{Duration, Instant};

fn main() {
    let start = Instant::now();
    let timeout = Duration::from_mins(2); // since 1.91; from_hours also (since 1.91)
    assert_eq!(timeout, Duration::from_secs(120));
    assert!(start.elapsed() < timeout);
    assert_eq!(Duration::from_hours(1).as_secs(), 3600);
}
```

Calendar dates, time zones and formatting are not in std: use `jiff` or `chrono` (see the crates references when
installed). `Duration::from_nanos_u128` (since 1.93) exists for `u128` nanosecond counts.

## Exit codes

`fn main() -> ExitCode` (or `Result<(), E: Debug>`, which prints `Error: {e:?}` and exits 1) is the default; return
`ExitCode::from(n)` instead of calling `process::exit`. `process::exit` terminates immediately WITHOUT running
destructors (no flush of `BufWriter`, no `Drop`). Do not call it from library code.

```rust
use std::process::ExitCode;

fn run(input: &str) -> Result<(), String> {
    if input.is_empty() { Err("bad input".into()) } else { Ok(()) }
}

fn main() -> ExitCode {
    match run("data") {
        Ok(()) => ExitCode::SUCCESS,
        Err(e) => {
            eprintln!("error: {e}");
            ExitCode::from(2)
        }
    }
}
```

## Performance notes

- Buffer small I/O; avoid per-line allocation; read whole small files at once.
- `File::sync_all` is expensive: only where durability is required; prefer `sync_data` when metadata does not matter.
- Spawning processes is costly (fork/exec): batch work into one child instead of many.
- Prefer `Instant` over `SystemTime` for timing; `Instant::now()` is cheap but not free in tight loops.

## Sources

- https://doc.rust-lang.org/std/io/index.html
- https://doc.rust-lang.org/std/fs/index.html
- https://doc.rust-lang.org/std/process/struct.Command.html
- https://doc.rust-lang.org/std/env/index.html
- https://doc.rust-lang.org/std/time/index.html
- https://doc.rust-lang.org/stable/releases.html

Verified against Rust 1.100.1 on 2026-12-03.
