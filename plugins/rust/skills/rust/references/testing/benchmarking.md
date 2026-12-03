# Benchmarking Rust code

Default to criterion for wall-clock statistics, divan for quick attribute-style benches, and gungraun when CI needs
stable instruction counts; always benchmark release builds and defeat dead-code elimination.

Applies to: Rust 1.85-1.100.1, edition 2024. Crates: criterion 0.8.2 (MSRV 1.86), divan 0.1.21 (1.80), gungraun 0.20.1
(1.88).

## Contents

- Defaults
- Setup: `[[bench]]` and `harness = false`
- criterion
- divan
- gungraun (instruction counts)
- `#[bench]` is gone on stable
- Pitfalls
- Comparing against a baseline
- Performance notes
- Sources

## Defaults

Default: project conventions win; otherwise use this table.

| Need | Tool |
| --- | --- |
| Statistically sound wall-clock time, regression reports, throughput | criterion |
| Fast to write, generics/`args` sweeps, low ceremony | divan |
| Deterministic CI gate on a noisy shared runner | gungraun (Valgrind instruction counts; Linux/Unix, needs Valgrind) |
| Whole-program time | `hyperfine`-style external timing, not an in-process bench |
| Which function is hot | A profiler first (`references/performance/profiling.md`), then a bench to guard the fix |

Benchmarks are dev-only: put the dependency under `[dev-dependencies]` (exact pin in the workspace table first) and
the files under `benches/`. They run in the `bench` profile, which inherits `release`; never judge a debug build.

## Setup: `[[bench]]` and `harness = false`

Criterion, divan and gungraun each supply their own `main`, so the default libtest harness must be off:

```toml
[dev-dependencies]
criterion = { workspace = true }

[[bench]]
name = "parse"        # benches/parse.rs
harness = false
```

Run: `cargo bench` (all), `cargo bench --bench parse` (one file), `cargo bench -- <filter>` (name substring),
`cargo bench --no-run` (compile only: a cheap CI check that benches still build). Template:
`assets/templates/bench.rs.template`.

## criterion

Groups and parameters give comparable lines; `Throughput` turns time into bytes or elements per second.

```rust
use std::hint::black_box;

use criterion::{BenchmarkId, Criterion, Throughput, criterion_group, criterion_main};

fn checksum(data: &[u8]) -> u64 {
    data.iter().fold(0, |acc, &b| acc * 31 + u64::from(b))
}

fn bench_checksum(c: &mut Criterion) {
    let mut group = c.benchmark_group("checksum");
    for size in [64_usize, 1024, 16 * 1024] {
        let data = vec![0xAB_u8; size];
        group.throughput(Throughput::Bytes(size as u64));
        group.bench_with_input(BenchmarkId::from_parameter(size), &data, |b, data| {
            // black_box the input so the call cannot be constant-folded.
            b.iter(|| checksum(black_box(data)));
        });
    }
    group.finish();
}

criterion_group!(benches, bench_checksum);
criterion_main!(benches);
```

- `black_box` is `std::hint::black_box`; `criterion::black_box` is deprecated (since criterion 0.6).
- Setup that must not be timed goes outside `b.iter` (as above) or in
  `b.iter_batched(setup, routine, BatchSize::SmallInput)`.
- Defaults are 100 samples and a 5 s measurement; tune per group: `group.sample_size(n)`,
  `group.measurement_time(Duration)`. Fewer samples widen the noise band.
- Default features pull plotting and rayon; for faster dev builds use `default-features = false,
  features = ["cargo_bench_support"]` and keep the text output.
- Output lands in `target/criterion/`; the HTML report is `target/criterion/report/index.html`.
- Async code: enable the `async_tokio` feature and use `b.to_async(&runtime).iter(|| async { ... })`.

## divan

Attribute-style benchmarks: no group macro, free functions, built-in `args` sweeps.

```rust
use divan::{Bencher, black_box};

fn checksum(data: &[u8]) -> u64 {
    data.iter().fold(0, |acc, &b| acc * 31 + u64::from(b))
}

fn main() {
    divan::main();
}

// One benchmark per `args` value; inputs are built outside the timed region.
#[divan::bench(args = [64, 1024, 16 * 1024])]
fn checksum_sizes(bencher: Bencher, size: usize) {
    bencher
        .with_inputs(|| vec![0xAB_u8; size])
        .bench_refs(|data| checksum(black_box(data)));
}

// A returned value is black-boxed automatically.
#[divan::bench]
fn checksum_small() -> u64 {
    checksum(black_box(&[1, 2, 3]))
}
```

`cargo bench --bench <file> -- <filter>` selects by name. Divan reports fastest/slowest/median/mean per benchmark and
has no built-in baseline comparison: use criterion or gungraun when you need run-to-run comparison.

## gungraun (instruction counts)

Gungraun (the renamed successor of `iai-callgrind`; use `gungraun` for new code) runs each benchmark once under
Valgrind and reports instruction counts and estimated cycles. Counts barely vary with machine load, so a small
regression threshold is meaningful on shared CI. Requirements: Valgrind installed, and the `gungraun-runner` binary
matching the library version (`cargo install --locked gungraun-runner --version 0.20.1`); Windows is unsupported.

```rust
use std::hint::black_box;

use gungraun::{library_benchmark, library_benchmark_group, main};

fn checksum(data: &[u8]) -> u64 {
    data.iter().fold(0, |acc, &b| acc * 31 + u64::from(b))
}

fn input(len: usize) -> Vec<u8> {
    vec![0xAB; len]
}

// `setup` runs outside the measured region; its result is the benchmark argument.
#[library_benchmark]
#[benches::sizes(args = [64, 1024], setup = input)]
fn bench_checksum(data: Vec<u8>) -> u64 {
    black_box(checksum(black_box(&data)))
}

library_benchmark_group!(name = checksum_group, benchmarks = bench_checksum);
main!(library_benchmark_groups = checksum_group);
```

Environment variables are cleared before a library benchmark runs; configure through `LibraryBenchmarkConfig`. Other
Valgrind tools (cachegrind, DHAT) and Linux `perf` are selectable per benchmark. The old `iai-callgrind` crate stays
at 0.16.1; migrate by swapping the dependency to `gungraun` and the imports to `gungraun`.

## `#[bench]` is gone on stable

`#[bench]` with `test::Bencher` is a hard error on stable (since 1.88; nightly with `custom_test_frameworks` only):
`error[E0658]: use of unstable library feature 'test'`. Never emit it. Migrate each `#[bench]` to criterion or divan
as above.

## Pitfalls

| Pitfall | Fix |
| --- | --- |
| Debug build | `cargo bench` already builds optimized; never time `cargo run`/`cargo test` |
| Dead-code elimination: unused result removed | Return the value or pass it to `black_box`; for divan, return it from the fn |
| Constant folding: input known at compile time | `black_box` the input; build inputs at runtime |
| Measuring setup | Use `iter_batched` / `with_inputs` / gungraun `setup`; keep allocation of the input out of the timing |
| Benchmarking the allocator by accident | Reuse buffers inside the closure when the code under test is not the allocation |
| Cold caches and warmup | The harnesses warm up; do not hand-roll a loop with `Instant::now()` |
| Noisy CI runner | Compare by instruction counts (gungraun), or use a dedicated runner and criterion with more samples |
| Micro-benchmark misleads | Confirm with an end-to-end measurement; a 2x win on a function that is 1% of runtime is 1% |
| CPU frequency / thermals / other processes | Pin the governor, close other work, repeat the run before believing a 3% delta |

## Comparing against a baseline

```text
git checkout main   && cargo bench --bench parse -- --save-baseline main
git checkout change && cargo bench --bench parse -- --baseline main     # criterion prints % change per benchmark
```

Criterion flags: `--save-baseline <name>`, `--baseline <name>` (fails if a benchmark lacks it; `--baseline-lenient`
skips those), `--noplot`. A change counts as significant only beyond the noise threshold (default 1%, at the 5%
significance level): "No change in performance detected" is the common, correct answer. Baselines live in
`target/criterion/`, so store them as a CI cache or artifact; they do not travel through git. Gungraun reports the
diff to the previous run of the same benchmark automatically.

## Performance notes

- Keep a benchmark's runtime short (seconds): CI should run `cargo bench --no-run` per commit and full benches on a
  schedule.
- Benchmark the public API a caller uses, with realistic sizes (cache effects change the winner between 64 B and 16
  KiB).
- Report a number only with its method: build profile, CPU, input sizes, tool and version.

## Sources

- https://docs.rs/criterion/0.8.2/criterion/
- https://bheisler.github.io/criterion.rs/book/
- https://docs.rs/divan/0.1.21/divan/
- https://docs.rs/gungraun/0.20.1/gungraun/
- https://github.com/gungraun/gungraun
- https://doc.rust-lang.org/std/hint/fn.black_box.html
- https://doc.rust-lang.org/cargo/reference/cargo-targets.html#benchmarks
- https://doc.rust-lang.org/releases.html

Verified against Rust 1.100.1, criterion 0.8.2, divan 0.1.21, gungraun 0.20.1 on 2026-12-03.
