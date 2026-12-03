# Profiling Rust programs

Measure first: pick the right profiler for CPU, memory or async behaviour, build with symbols, and read the result.

Applies to: Rust 1.85-1.100.1, edition 2024; Linux-first commands (macOS/Windows notes inline). Optional add-on reference.

## Contents

- Workflow
- Build for profiling
- CPU profiling
- Reading flamegraphs
- Memory profiling
- Async profiling
- Benchmarks as a guard
- Sources

## Workflow

Default order: (1) write a reproducible workload (benchmark or fixed input), (2) record a baseline number, (3) profile in
a release-like build with symbols, (4) change ONE thing, (5) re-measure, (6) keep the change only if the number moved
beyond noise. Never optimise from intuition; never profile a debug build (`opt-level = 0` shows the wrong hot spots).
Benchmarking harness and statistics: `references/testing/benchmarking.md`.

## Build for profiling

Add a dedicated profile that inherits release but keeps symbols. The default release `strip`/`debug` settings remove
what profilers need.

```toml
# Cargo.toml (workspace root)
[profile.profiling]
inherits = "release"
debug = true          # full DWARF; use "line-tables-only" for smaller files and still-good flamegraphs
strip = "none"        # profilers need symbol names
```

```text
cargo build --profile profiling          # binary: target/profiling/<name>
```

- For the day-to-day dev profile `debug = "line-tables-only"` is a good default: backtraces and profilers work, builds are
  faster and smaller than `debug = true`.
- Frame-pointer unwinding is cheaper and more reliable than DWARF unwinding for `perf`: build with
  `RUSTFLAGS="-C force-frame-pointers=yes"` (costs a little speed; fine for profiling builds). Build std with frame
  pointers only if you profile std internals (requires `-Zbuild-std`, nightly: not default).
- Keep `lto`, `codegen-units = 1` and `panic` identical to the shipped profile so the profile reflects reality, and
  disable `incremental` for the profiled build.
- `target-cpu=native` only if you ship that way.
- A `perf record -b` profile of the shipped binary can also drive sample-based PGO (`-Cprofile-sample-use`, stable since
  1.100): see `references/performance/optimization.md`. Final binaries still land in `target/<profile>/` after Cargo
  1.100's build-dir layout change.

## CPU profiling

| Tool | Platform | Use |
|---|---|---|
| `samply` 0.13.1 | Linux, macOS, Windows | sampling profiler, opens the Firefox Profiler UI |
| `perf` | Linux | the underlying sampler; `perf record`, `perf report`, `perf stat` for counters |
| `cargo flamegraph` (crate `flamegraph` 0.6.15) | Linux (perf), macOS (dtrace) | one-command SVG flamegraph |
| Instruments (Time Profiler) | macOS | Xcode tool; works with the `profiling` binary |
| VTune / uProf | Intel / AMD CPUs | hardware-counter deep dives (microarchitecture) |
| `valgrind --tool=callgrind` | Linux | deterministic instruction counts (slow); pairs with `iai`-style benches |

```text
cargo install --locked samply cargo-flamegraph
samply record ./target/profiling/myapp --input data.bin       # interactive UI
cargo flamegraph --profile profiling --bin myapp -- --input data.bin   # writes flamegraph.svg
perf record -F 999 --call-graph fp ./target/profiling/myapp   # fp = frame pointers; use dwarf if not built with them
perf report --no-children
perf stat -d ./target/profiling/myapp                          # IPC, cache and branch misses
```

- Linux may block unprivileged sampling: `perf_event_paranoid` (see `/proc/sys/kernel/perf_event_paranoid`); lower it
  with sysctl, or run as root for the profiling session only.
- Profile in the target environment (container limits, CPU model); a laptop flamegraph can mislead for servers.
- Sample length: at least a few seconds of steady-state work; warm up first.
- `perf stat` first: low IPC with many cache misses means data layout; high IPC means do less work.

## Reading flamegraphs

- Width = share of samples (time), not call count; the x-axis order is alphabetical, not time. Height = stack depth.
- Look for wide plateaus at the top (self time), not tall towers. The widest top frame is the first suspect.
- `memcpy`/`memmove`/`malloc`/`free`/`drop_in_place` wide: allocations and clones: see
  `references/performance/optimization.md`.
- `core::hash`, `SipHasher` wide: swap the hasher for trusted keys.
- A big `[unknown]` or flat tower means missing symbols or frame pointers: rebuild per "Build for profiling".
- Inlined frames merge into callers: build with `debug` set so line information resolves inlined functions.
- Compare before/after with a differential flamegraph (`inferno-diff-folded` from the `inferno` crate).

## Memory profiling

| Tool | What it tells you | Notes |
|---|---|---|
| `dhat` crate 0.3.3 | heap allocation counts, bytes, peaks and allocation sites; per-test | in-process, works on all OSes, writes `dhat-heap.json` for the DHAT viewer |
| `heaptrack` | allocation flame graphs, leaks, temporary allocations | Linux, no recompile needed |
| `valgrind --tool=massif` + `ms_print` | heap over time | very slow; use for small repro |
| `valgrind --tool=memcheck` / Miri | leaks and UB, not performance | Miri: nightly component |

```rust
#[global_allocator]
static ALLOC: dhat::Alloc = dhat::Alloc;

fn main() {
    let _profiler = dhat::Profiler::new_heap(); // writes dhat-heap.json when dropped
    let v: Vec<u8> = vec![0; 10];
    println!("{}", v.len());
}
```

Gate the allocator and profiler behind an optional `dhat-heap` feature (`#[cfg(feature = "dhat-heap")]`) so normal
builds are unaffected. In tests, lock in an allocation budget (one profiler per process):

```rust
#[global_allocator]
static ALLOC: dhat::Alloc = dhat::Alloc;

fn main() {
    let _profiler = dhat::Profiler::builder().testing().build();
    let v: Vec<u32> = (0..1000).collect();
    let stats = dhat::HeapStats::get();
    dhat::assert!(stats.total_blocks <= 2); // e.g. "this parse does at most N allocations"
    dhat::assert_eq!(v.len(), 1000);
}
```

```text
heaptrack ./target/profiling/myapp && heaptrack_print heaptrack.myapp.*.zst | less
cargo build --profile profiling --features dhat-heap && ./target/profiling/myapp
```

Focus on: peak resident memory, allocation count in hot loops, and large short-lived buffers. Resident memory also
depends on the allocator (see `references/performance/optimization.md`).

## Async profiling

CPU profilers show where threads burn cycles, not why tasks wait. For Tokio programs use `tokio-console`
(CLI 0.1.14): the application needs the `console-subscriber` crate initialised and a build with
`RUSTFLAGS="--cfg tokio_unstable"`; then run `tokio-console` to see task poll times, wakeups and slow or stuck tasks.
Look for long poll durations (blocking inside async: move to `spawn_blocking`), tasks that never wake, and busy loops.
`tokio-metrics` gives runtime counters for production. A flamegraph of a mostly idle async service is nearly empty:
profile under load (`wrk`, `hey`, `k6`) and use tracing spans for latency by request.

## Benchmarks as a guard

Keep a micro-benchmark for each fixed hot spot so a regression fails loudly; use `std::hint::black_box` around inputs and
outputs so the optimiser cannot delete the work. Prefer instruction-count benchmarks (`gungraun`, formerly `iai-callgrind`;
needs valgrind) in noisy CI, wall-clock (`criterion`, `divan`) locally. See `references/testing/benchmarking.md` when
installed.

## Sources

- https://doc.rust-lang.org/cargo/reference/profiles.html
- https://github.com/mstange/samply
- https://github.com/flamegraph-rs/flamegraph
- https://docs.rs/dhat/0.3.3/dhat/
- https://github.com/tokio-rs/console

Verified against Rust 1.100.1, samply 0.13.1, cargo-flamegraph 0.6.15, dhat 0.3.3, tokio-console 0.1.14 on 2026-12-03.
