# Build gate

Machine-wide gate for `dotnet build`, `test`, `publish`, `pack` and `restore`: slots plus CPU and memory admission.

Applies to: .NET SDK 10.0.100+ · Linux, macOS, Windows

## Contents

- [Why a gate](#why-a-gate)
- [Usage](#usage)
- [Classification](#classification)
- [Policy and flags](#policy-and-flags)
- [Admission algorithm](#admission-algorithm)
- [Locks and the lock directory](#locks-and-the-lock-directory)
- [Build servers and node reuse](#build-servers-and-node-reuse)
- [Metrics per operating system](#metrics-per-operating-system)
- [Exit codes and signals](#exit-codes-and-signals)
- [Troubleshooting](#troubleshooting)
- [Build-performance notes](#build-performance-notes)
- [Sources](#sources)

## Why a gate

An MSBuild or test run uses many cores and gigabytes of memory. Several agents, terminals or CI jobs that start one at
the same moment slow each other down, trigger out-of-memory kills and make timings meaningless. The gate is one small
file-based C# app (`scripts/dotnet-gate.cs`, no NuGet packages) that every such command goes through. It caps how many
builds and tests run at once on the machine and delays a start until CPU and memory are available.

## Usage

```text
dotnet run --file <skill-dir>/scripts/dotnet-gate.cs -- run [options] -- <command> [args...]
dotnet run --file <skill-dir>/scripts/dotnet-gate.cs -- status [options]
```

Everything after the second `--` is the wrapped command, started with inherited stdin, stdout and stderr.

```text
# build, then test the build output
dotnet run --file <skill-dir>/scripts/dotnet-gate.cs -- run -- dotnet build <path> -c Release -nodeReuse:false -p:UseSharedCompilation=false
dotnet run --file <skill-dir>/scripts/dotnet-gate.cs -- run -- dotnet test <path> -c Release --no-build

# raise the limits for one command
dotnet run --file <skill-dir>/scripts/dotnet-gate.cs -- run --build-cpu-max 60 --max-wait-minutes 10 -- dotnet build <path>

# gate a command the classifier does not know (a script that runs MSBuild)
dotnet run --file <skill-dir>/scripts/dotnet-gate.cs -- run --class build -- ./build.sh

# who holds which slot, current CPU and memory
dotnet run --file <skill-dir>/scripts/dotnet-gate.cs -- status
```

`status` prints one line per slot (`free` or `held`), `start`, the system CPU percentage and the available memory.
Start the first command with a small one (`-- --help`) when several gates may start at once; see
[Troubleshooting](#troubleshooting).

The script is a file-based app, so it needs SDK 10 or later. If the current directory's `global.json` pins an older SDK, run the command from the skill's
`scripts/` folder (it carries its own `global.json` and empty `Directory.Build.*` files) with absolute paths for the wrapped command's arguments.
A CI runner needs a copy of the gate committed to the repository; see [CI pipelines](ci-pipelines.md#the-gate-in-ci).

## Classification

The gate classifies the command from its argv. The first token must be `dotnet` or `dotnet.exe`, alone or at the end of
a path; the second token is the verb.

| Command | Class | Takes |
|---|---|---|
| `dotnet build`, `publish`, `pack`, `restore`, `msbuild`, `run`, `clean` | build | one build slot, build CPU limit |
| `dotnet test` (with or without `--no-build`) | test | one test slot, test CPU limit |
| anything else (`dotnet new`, `dotnet --version`, `git`, `echo`) | none | nothing; runs at once |

`--class build|test|none` overrides the result, for example to gate a shell script that runs MSBuild. Prefer a gated build
followed by `dotnet test --no-build`: a plain `dotnet test` compiles under a test slot and the test CPU limit.

## Policy and flags

Every flag takes a value. Flags are the only way to change a limit; the single environment variable is
`DOTNET_GATE_DIR`.

| Flag | Default | Meaning |
|---|---|---|
| `--build-slots N` | 5 | Builds that may run at once, machine-wide |
| `--test-slots N` | 20 | Test runs that may run at once, machine-wide |
| `--build-cpu-max PCT` | 30 | A build starts only while system CPU is under this percentage |
| `--test-cpu-max PCT` | 75 | A test run starts only while system CPU is under this percentage |
| `--min-free-mem-gib G` | 2 | A command starts only while at least this much memory is available |
| `--max-wait-minutes M` | 120 | Give up waiting after M minutes (fractions allowed); exit 75 |
| `--settle-seconds S` | 5 | Hold the start lock this long after spawning |
| `--class build\|test\|none` | derived | Override the classification |
| `--lock-dir DIR` | see below | Lock directory; wins over `DOTNET_GATE_DIR` |

A CPU limit of `100` disables CPU sampling. A limit of `0` blocks every start, which is a quick way to test the timeout. Slot counts are enforced by each gate for itself, so every caller on a machine should use the same counts.

## Admission algorithm

1. Classify the command. Class `none` runs immediately, with no slot and no wait.
2. Take a slot: try `<class>-1.lock` to `<class>-N.lock` without blocking, retry every second.
3. With the slot held, loop outside the start lock: sample system CPU over 2 seconds and read available memory. Continue
   when CPU is under the class limit and memory is at or above the minimum; otherwise wait a second and sample again.
4. Take `start.lock` (retry every 250 ms), sample once more, and spawn the child if the machine is still within limits.
   Otherwise release the start lock and go back to step 3.
5. Hold `start.lock` for the settle period, or until the child exits if that comes first, so the next command measures
   the load this one is causing. Then release it. The slot stays held until the child exits.

`--max-wait-minutes` bounds steps 2 to 4. The gate prints one status line to stderr when it first waits and at most
every 30 seconds after that, for example `dotnet-gate: waiting (34s): cpu 41.2% is not under 30%`. On timeout it prints
the last reason and exits 75 without running the command.

## Locks and the lock directory

A lock is a file opened with `FileMode.OpenOrCreate`, `FileAccess.ReadWrite` and `FileShare.None`. On Unix .NET takes an
exclusive advisory `flock` for that; on Windows it is a sharing lock. The operating system releases the lock when the
process ends for any reason, including `SIGKILL`, so a crashed gate never leaks a slot. The files stay on disk, empty.

| File | Purpose |
|---|---|
| `build-1.lock` to `build-N.lock` | Build slots |
| `test-1.lock` to `test-N.lock` | Test slots |
| `start.lock` | Serialises the re-check, spawn and settle of one start at a time |

The directory is `--lock-dir`, else the environment variable `DOTNET_GATE_DIR`, else `/tmp/dotnet-gate` on Linux and
macOS, else `%TEMP%\dotnet-gate` on Windows. Everything that must share the limits has to use the same directory.
`%TEMP%` is per user on Windows, so set `DOTNET_GATE_DIR` for a machine-wide cap across accounts, and make sure every
account can write the lock files there.

## Build servers and node reuse

MSBuild worker nodes and the Roslyn compiler server (`VBCSCompiler`) outlive the command that started them and keep
using memory outside the gate's slot accounting. The gate does not change the command; add the switches yourself to the
verbs that build:

```text
dotnet run --file <skill-dir>/scripts/dotnet-gate.cs -- run -- dotnet build <path> -nodeReuse:false -p:UseSharedCompilation=false
```

`dotnet build-server shutdown` stops servers that are already running.

## Metrics per operating system

Everything is read in-process; no tool has to be installed. CPU is the system-wide busy percentage over the sample window
(2 seconds). A counter that cannot be read counts as "not busy", and `status` prints `unavailable`.

| OS | CPU | Available memory |
|---|---|---|
| Linux | First line of `/proc/stat`, two reads a window apart: idle plus iowait against the sum of the first eight fields | `MemAvailable` in `/proc/meminfo` |
| macOS | `top -l 2 -n 0 -s <seconds>`, the idle percentage on the last `CPU usage` line | `vm_stat`: free, inactive and speculative pages times the page size |
| Windows | `GetSystemTimes` deltas, idle against kernel plus user (kernel time includes idle) | `GlobalMemoryStatusEx`, `ullAvailPhys` |

Inside a container or WSL2 the numbers describe the whole host or VM, not the cgroup limit.

## Exit codes and signals

| Code | Meaning |
|---|---|
| the child's | The command ran; its exit code passes through |
| 75 | Admission timed out; the command did not run |
| 64 | Usage error (unknown flag, missing command, bad value) |
| 70 | The lock directory is unusable or the command could not be started |
| 130, 143 | The gate received `SIGINT` or `SIGTERM` |

On `SIGINT` or `SIGTERM` the gate stops waiting, or kills the child process tree with `Process.Kill(entireProcessTree: true)`
if the command is already running, releases its locks and exits 130 or 143. `SIGKILL` cannot be handled: the slot is
released by the operating system, but the child keeps running as an orphan.

## Troubleshooting

- **A command waits for a long time.** Read the stderr line: it names the reason (slots, CPU or memory). Run `status` to
  see which slots are held. `lsof <lock-dir>/build-1.lock` (Linux, macOS) names the holder.
- **CPU never drops under the limit.** The percentage is system-wide, including processes the gate does not control. If
  the machine idles at 35 percent, the default build limit of 30 never admits anything. Raise it for the command with
  `--build-cpu-max`, or stop the other load.
- **Raise limits for one command only.** Pass the flags on that `run` invocation, as in the usage examples; nothing is
  stored between runs.
- **A held slot with nothing running.** A slot is held only while a live process has its file open. Look for a gate whose
  child is stuck. A gate killed with `SIGKILL` frees its slot at once, but its child may still be running; find it with
  `ps` and stop it by process id.
- **`error CS2012` or "being used by another process" when several gates start together.** `dotnet run` compiles the
  script into a per-user cache after the file changes, and concurrent first runs collide. Run
  `dotnet run --file <skill-dir>/scripts/dotnet-gate.cs -- --help` once, then start the others.
- **`SIGINT` does nothing to a gate started as a background job.** A non-interactive shell starts background jobs with
  `SIGINT` ignored and .NET keeps it that way. `SIGTERM` always works; a gate in the foreground of a terminal handles
  Ctrl+C.
- **Exit 70 with a message about the lock directory.** The directory cannot be created or written. Set `--lock-dir` or
  `DOTNET_GATE_DIR` to a writable path.
- **Startup cost.** Each `dotnet run` of the script adds about a second for the up-to-date check; the wait itself costs
  nothing.

## Build-performance notes

- **Gate one build of the whole solution, not one per project.** Every gated command waits for a slot, a CPU sample and the settle period (5 seconds by default), so many small
  commands spend more time admitting than building. Use `--settle-seconds` only to shorten that on a machine nobody else uses.
- **Build once, then `dotnet test --no-build`.** A plain `dotnet test` compiles under a test slot and the test CPU limit (75 percent), which admits later than the build limit (30 percent).
- **Node reuse trades memory for speed.** Leaving `-nodeReuse` and the compiler server on makes repeated local builds faster but keeps memory outside the gate's accounting;
  switch them off (see [Build servers and node reuse](#build-servers-and-node-reuse)) on shared machines and in CI, and keep them on for a lone developer.
- **Size the slots to the machine.** Five build slots and a 30 percent CPU limit are conservative; raise `--build-cpu-max` for one command rather than the slot count when the machine is idle but noisy.

## Sources

- [FileShare enum](https://learn.microsoft.com/dotnet/api/system.io.fileshare)
- [FileStream class](https://learn.microsoft.com/dotnet/api/system.io.filestream)
- [PosixSignalRegistration class](https://learn.microsoft.com/dotnet/api/system.runtime.interopservices.posixsignalregistration)
- [Process.Kill method](https://learn.microsoft.com/dotnet/api/system.diagnostics.process.kill)
- [MSBuild command-line reference (`-nodeReuse`)](https://learn.microsoft.com/visualstudio/msbuild/msbuild-command-line-reference)
- [dotnet build-server](https://learn.microsoft.com/dotnet/core/tools/dotnet-build-server)
- [File-based apps](https://learn.microsoft.com/dotnet/core/sdk/file-based-apps)
- [P/Invoke source generation (`LibraryImport`)](https://learn.microsoft.com/dotnet/standard/native-interop/pinvoke-source-generation)
- [GetSystemTimes](https://learn.microsoft.com/windows/win32/api/processthreadsapi/nf-processthreadsapi-getsystemtimes)
- [GlobalMemoryStatusEx](https://learn.microsoft.com/windows/win32/api/sysinfoapi/nf-sysinfoapi-globalmemorystatusex)

Verified against .NET SDK 10.0.401 (MSBuild) on 2026-12-02.
