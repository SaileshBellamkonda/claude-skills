# Fuzzing, Miri, sanitizers and loom

Use fuzzing to find inputs that break parsers and decoders, Miri and sanitizers to catch undefined behaviour in unsafe
code, and loom to exhaustively check a small concurrent algorithm. Most of this is nightly-only.

Applies to: Rust 1.85-1.100.1 stable plus nightly where marked. Tools: cargo-fuzz 0.13.2, libfuzzer-sys 0.4.13,
arbitrary 1.5.0, loom 0.7.3, afl 0.19.0.

## Contents

- Defaults
- cargo-fuzz
- afl.rs
- Miri (nightly)
- Sanitizers (nightly)
- loom
- Which tool when
- Performance notes
- Sources

## Defaults

Default: project conventions win; otherwise use this table.

| Tool | Toolchain | Finds | Default use |
| --- | --- | --- | --- |
| cargo-fuzz (libFuzzer) | nightly | Panics, overflows, hangs, memory errors on hostile input | Every parser, decoder, deserializer, protocol framing |
| Miri | nightly | UB in `unsafe` (aliasing, provenance, uninit, OOB, leaks) | CI job over every crate containing `unsafe` |
| AddressSanitizer / others | nightly | Memory errors incl. through FFI | FFI-heavy crates; a nightly CI job |
| loom | stable (library) | Interleaving bugs and memory-ordering bugs | Hand-written atomics, locks, lock-free queues |

Logic bugs over structured inputs: proptest (`references/testing/property-snapshot-mocking.md`). Pin a dated nightly
in CI (`nightly-YYYY-MM-DD`) so a nightly regression cannot break the build.

## cargo-fuzz

`cargo install --locked cargo-fuzz` (needs a nightly compiler to build and run targets; Unix only). Commands below
were run on cargo-fuzz 0.13.2; on a stable toolchain `cargo fuzz run` fails with "nightly option(s)".

```text
cargo +nightly fuzz init                  # creates fuzz/, a separate crate with its own manifest
cargo +nightly fuzz add parse_pair        # adds fuzz/fuzz_targets/parse_pair.rs
cargo +nightly fuzz list
cargo +nightly fuzz run parse_pair -- -max_total_time=60    # args after -- go to libFuzzer
cargo +nightly fuzz run parse_pair fuzz/artifacts/parse_pair/crash-<hash>   # reproduce one crash
cargo +nightly fuzz tmin parse_pair <artifact>              # minimize a crashing input
cargo +nightly fuzz cmin parse_pair                         # minimize the corpus
cargo +nightly fuzz coverage parse_pair                     # coverage report for the corpus
```

Layout: `fuzz/Cargo.toml` (depends on the crate under test by path and on `libfuzzer-sys`), `fuzz/fuzz_targets/*.rs`,
`fuzz/corpus/<target>/`, `fuzz/artifacts/<target>/` (crashes). The generated `fuzz/.gitignore` excludes `target`,
`corpus`, `artifacts` and `coverage`: commit a small curated seed corpus (a few valid and tricky inputs) by removing
`corpus` from that ignore file; never commit generated bulk. Add each minimized crash as a regression test in the
crate's normal test suite.

Raw bytes target:

```rust
#![no_main]

use libfuzzer_sys::fuzz_target;

fn parse_pair(s: &str) -> Option<(&str, &str)> {
    s.split_once('=').filter(|(k, _)| !k.is_empty())
}

fuzz_target!(|data: &[u8]| {
    // Reject invalid UTF-8 early: the parser's input type is &str.
    if let Ok(text) = std::str::from_utf8(data) {
        let _ = parse_pair(text);
    }
});
```

Structured target with `arbitrary` (the derive needs `arbitrary = { version = "1.5.0", features = ["derive"] }`):

```rust
#![no_main]

use arbitrary::Arbitrary;
use libfuzzer_sys::fuzz_target;

#[derive(Debug, Arbitrary)]
struct Input {
    key: String,
    value: String,
    repeat: u8,
}

fn encode(i: &Input) -> String {
    format!("{}={}", i.key, i.value.repeat(usize::from(i.repeat % 4)))
}

fuzz_target!(|input: Input| {
    let line = encode(&input);
    // Property: splitting then re-joining reproduces the text.
    if let Some((k, v)) = line.split_once('=') {
        assert_eq!(format!("{k}={v}"), line);
    }
});
```

- A target must be deterministic, fast (microseconds to milliseconds), allocation-bounded and free of global state.
- Fuzz builds set `--cfg fuzzing`: `#[cfg(fuzzing)]` can relax checksums or signature checks that block coverage.
- Debug assertions and overflow checks are on in fuzz builds, so arithmetic overflow surfaces as a crash.
- Keep `fuzz/` out of the workspace members (`exclude = ["fuzz"]` in the root manifest) so `cargo test --workspace`
  skips it; build it in a nightly job (`cargo +nightly fuzz build`) and run campaigns on a schedule with a time budget.

## afl.rs

afl 0.19.0 wraps AFL++ for Rust: a `fuzz!` closure in a binary, built and run through the `cargo-afl` subcommand.
Default: cargo-fuzz (libFuzzer, simpler); choose afl.rs when a team already runs AFL++ infrastructure. Prepare the
system with `cargo afl system-config` and see its README for setup.

## Miri (nightly)

Miri interprets MIR and reports undefined behaviour on the executed paths: out-of-bounds, use-after-free, invalid
values, aliasing violations, data races, leaks. It ships as a rustup component of the nightly toolchain only.

```text
rustup +nightly component add miri
cargo +nightly miri test                    # first run builds the Miri sysroot
cargo +nightly miri test -p my-crate name   # one test
MIRIFLAGS="-Zmiri-strict-provenance" cargo +nightly miri test
```

| `MIRIFLAGS` | Effect |
| --- | --- |
| `-Zmiri-strict-provenance` | Integer-to-pointer casts become errors |
| `-Zmiri-tree-borrows` | Tree Borrows aliasing model instead of Stacked Borrows |
| `-Zmiri-disable-isolation` | Allow env vars, files, clock and randomness from the host |
| `-Zmiri-many-seeds` | Re-run under many seeds to explore scheduling and allocation choices |

Limitations: runs the code you execute, so it proves nothing about untested paths; foreign (C) calls are unsupported
beyond a built-in subset of libc shims; it is orders of magnitude slower than native, so run it on the `unsafe`-heavy
crates and shrink iteration counts under it. Mark hostile tests: `#[cfg_attr(miri, ignore = "FFI")]`, and branch
loop counts with `if cfg!(miri) { 8 } else { 10_000 }`. The unsafe audit checklist is in
`references/language/unsafe.md`.

## Sanitizers (nightly)

Compiler-instrumented runtime checks, enabled with `-Zsanitizer=<name>` (nightly only: stable rejects `-Z` flags).
Always pass `--target <host triple>` so the flags are not applied to build scripts and proc macros.

```text
RUSTFLAGS=-Zsanitizer=address RUSTDOCFLAGS=-Zsanitizer=address \
  cargo +nightly test -Zbuild-std --target x86_64-unknown-linux-gnu
```

| Sanitizer | Value | Notes |
| --- | --- | --- |
| AddressSanitizer | `address` | Use-after-free, overflows, double free; works without an instrumented std (weaker); the first choice |
| LeakSanitizer | `leak` | No instrumentation needed |
| ThreadSanitizer | `thread` | Data races; recompile std (`-Zbuild-std`) or expect false positives |
| MemorySanitizer | `memory` | Uninitialized reads; `-Zbuild-std` strictly required, plus `-Zsanitizer-memory-track-origins` for origins; instrument all code |

`-Zbuild-std` needs the `rust-src` component (`rustup +nightly component add rust-src`). On a deliberate use-after-free,
stable rejects `-Zsanitizer`; nightly reports `heap-use-after-free`.

## loom

loom 0.7.3 (stable) replaces `std` sync primitives with instrumented ones and runs a test under every permitted
interleaving and memory-ordering outcome. It is exhaustive but only practical for small algorithms (a few threads,
a few operations). Switch types behind `--cfg loom` and declare the cfg to keep `unexpected_cfgs` quiet.

```toml
[lints.rust]
unexpected_cfgs = { level = "warn", check-cfg = ["cfg(loom)"] }
```

```rust
// Production code picks loom's types under `--cfg loom`, std's otherwise.
#[cfg(loom)]
pub use loom::sync::{Arc, atomic::{AtomicUsize, Ordering}};
#[cfg(not(loom))]
pub use std::sync::{Arc, atomic::{AtomicUsize, Ordering}};

/// A counter shared across threads.
pub struct Counter(Arc<AtomicUsize>);

impl Counter {
    pub fn new() -> Self {
        Self(Arc::new(AtomicUsize::new(0)))
    }
    pub fn handle(&self) -> Self {
        Self(Arc::clone(&self.0))
    }
    pub fn incr(&self) {
        self.0.fetch_add(1, Ordering::Relaxed);
    }
    pub fn get(&self) -> usize {
        self.0.load(Ordering::SeqCst)
    }
}

#[cfg(all(test, loom))]
mod loom_tests {
    use super::*;

    #[test]
    fn two_increments_are_never_lost() {
        loom::model(|| {
            let counter = Counter::new();
            let other = counter.handle();
            let t = loom::thread::spawn(move || other.incr());
            counter.incr();
            t.join().unwrap();
            assert_eq!(counter.get(), 2);
        });
    }
}
```

Run: `RUSTFLAGS="--cfg loom" cargo test --lib --release` (release keeps the model fast). Use `loom::sync`,
`loom::thread`, `loom::cell::UnsafeCell` everywhere the test touches shared state; one plain `std` primitive hides
races. Memory-ordering background: `references/async/atomics.md`.

## Which tool when

| Situation | Reach for |
| --- | --- |
| New parser or decoder reading untrusted bytes | cargo-fuzz target + seed corpus |
| New `unsafe` block or `unsafe impl` | Unit test, then Miri in CI |
| `extern` / FFI / C library | AddressSanitizer job, plus Miri on the Rust side |
| Custom lock, queue, or atomic protocol | loom model, then ThreadSanitizer on the integrated build |
| Suspected data race in ordinary `Mutex` code | ThreadSanitizer |
| "Works on my machine" uninitialized read | MemorySanitizer or Miri |
| Logic invariant over structured inputs | proptest |

## Performance notes

- Fuzzing throughput is the whole game: a target at 500k exec/s finds in minutes what a 500 exec/s target misses in
  days. Avoid logging, allocation and I/O in the target.
- Sanitizer builds run slower by a small multiple and Miri by orders of magnitude: size CI timeouts for that and run
  them on a schedule or on changes to `unsafe` code only.
- loom's state space grows exponentially: keep models to two or three threads.

## Sources

- https://rust-fuzz.github.io/book/cargo-fuzz.html
- https://docs.rs/libfuzzer-sys/0.4.13/libfuzzer_sys/
- https://docs.rs/arbitrary/1.5.0/arbitrary/
- https://github.com/rust-lang/miri
- https://doc.rust-lang.org/nightly/unstable-book/compiler-flags/sanitizer.html
- https://docs.rs/loom/0.7.3/loom/
- https://github.com/rust-fuzz/afl.rs

Verified against Rust 1.100.1, cargo-fuzz 0.13.2, libfuzzer-sys 0.4.13, arbitrary 1.5.0, loom 0.7.3, afl 0.19.0 on 2026-12-03.
