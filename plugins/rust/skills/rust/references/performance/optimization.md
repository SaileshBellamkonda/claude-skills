# Optimizing Rust code and builds

Code-level, build-level, allocator and binary-size optimizations, each with how to measure it.

Applies to: Rust 1.85-1.100.1, edition 2024 (APIs newer than 1.85 are tagged `(since 1.xx)`). Optional add-on reference.

## Contents

- Rules of thumb
- Code level
- Hints: inline, cold, branchless
- Small-size containers
- Build level
- Allocators
- Binary size
- Performance notes
- Sources

## Rules of thumb

1. Profile first (`references/performance/profiling.md`); optimise the measured hot spot only.
2. Algorithm and data structure beat micro-tuning: fix O(n^2) before touching `#[inline]`.
3. Release builds only; compare with `cargo bench` or a fixed workload, ten-percent wins under noise are not wins.
4. Keep the unoptimised-but-clear version in a test as the reference.

## Code level

| Technique | Why | Measure with |
|---|---|---|
| `Vec::with_capacity`, `String::with_capacity`, reuse buffers (`clear()`) | removes reallocation | dhat allocation count |
| Take `&str` / `&[T]` / `impl AsRef`, return borrowed data or `Cow` | avoids clones | flamegraph (`memcpy`, `malloc`) |
| Iterator chains (`map`/`filter`/`sum`/`zip`) over index loops | no bounds checks, auto-vectorisable | benchmark + `cargo asm` |
| Pre-slice before an indexed loop (`let a = &a[..n];`) | one bounds check, then none | `cargo asm` (`panic_bounds_check` calls) |
| `chunks_exact` / `as_chunks::<N>()` (since 1.88) | const-size chunks, SIMD-friendly | benchmark |
| `Box<[T]>` / `Arc<[T]>` / `Box<str>` for read-only data | no spare capacity, smaller handle | `size_of`, peak RSS |
| Struct of arrays for hot columns; order fields hot-first; `u32` ids/indices not `usize`/pointers | cache lines | `perf stat` cache-misses |
| `#[repr(u8)]`/smaller enums, `Option<NonZero<T>>`, `Option<Box<T>>` niches | smaller types | `size_of::<T>()` asserts in tests |
| Avoid `Box<dyn Trait>`/virtual calls in inner loops; use enums or generics | inlining | flamegraph |
| Hash small trusted keys with a fast hasher (`rustc-hash` 2.1.3, `foldhash`, `ahash`); keep SipHash for untrusted keys | hashing cost | flamegraph (`core::hash`) |
| `sort_unstable`, `select_nth_unstable`, `binary_search` | cheaper than full stable sort | benchmark |
| Lock less: shard, batch, atomics, `parking_lot`/channels; never hold a lock across slow work | contention | `perf`/`tokio-console` |
| Lazy output: `write!` into a reused `String`; `BufWriter` for I/O | syscalls | `strace -c` |

```rust
fn sum_sq(xs: &[u32]) -> u64 {
    xs.iter().map(|&x| u64::from(x) * u64::from(x)).sum() // no indexing, no bounds checks
}

fn dot(a: &[f32], b: &[f32]) -> f32 {
    let n = a.len().min(b.len());
    let (a, b) = (&a[..n], &b[..n]); // one check up front lets the loop drop per-element checks
    let mut acc = 0.0;
    for i in 0..n {
        acc += a[i] * b[i];
    }
    acc
}

fn main() {
    assert_eq!(sum_sq(&[1, 2, 3]), 14);
    assert_eq!(dot(&[1.0, 2.0], &[3.0, 4.0]), 11.0);
}
```

Note: float `acc +=` loops are NOT auto-vectorised by default (reassociation changes results); use `algebraic_add`
(since 1.98), several accumulators, or `chunks_exact` with a fixed-width inner sum when speed matters and exact rounding
order does not.

## Hints: inline, cold, branchless

- `#[inline]`: default is none. LLVM already inlines within a crate; add `#[inline]` to small public generic-free
  functions and trait methods used across crates (otherwise they are not inlinable without LTO). `#[inline(always)]` and
  `#[inline(never)]` are for measured cases only.
- `#[cold]` on a rarely called function (error constructors, panics); `std::hint::cold_path()` (since 1.95) marks a
  branch itself as unlikely. `likely`/`unlikely` intrinsics are not stable.
- `std::hint::select_unpredictable(cond, a, b)` (since 1.88) asks for a conditional move on a data-dependent,
  unpredictable condition; it is a hint, so verify with a benchmark.
- `std::hint::black_box` keeps benchmark inputs and outputs from being optimised away.

```rust
use std::hint::{black_box, cold_path, select_unpredictable};

#[cold]
#[inline(never)]
fn slow_path(msg: &str) -> ! {
    panic!("{msg}");
}

fn checked(x: u32) -> u32 {
    if x > 1_000_000 {
        cold_path(); // since 1.95
        slow_path("too large");
    }
    x + 1
}

fn main() {
    assert_eq!(checked(1), 2);
    assert_eq!(select_unpredictable(black_box(true), 1, 2), 1); // since 1.88
}
```

## Small-size containers

Use only after profiling shows allocator pressure from many tiny collections; both add a branch or a capacity limit.

| Crate | Version | Use |
|---|---|---|
| `smallvec` | 1.16.6 (stay on 1.x; 2.0 is pre-release) | inline up to N, spills to heap beyond |
| `arrayvec` | 0.7.9 | fixed capacity, never allocates, `try_push` fails when full |
| `heapless` | 0.9.4 | fixed-capacity collections for `no_std` (see `references/interop/no-std-embedded.md`) |

```rust
use arrayvec::ArrayVec;
use smallvec::{smallvec, SmallVec};

fn main() {
    let mut v: SmallVec<[u32; 4]> = smallvec![1, 2];
    v.push(3);
    assert!(!v.spilled()); // still inline
    let mut a: ArrayVec<u8, 3> = ArrayVec::new();
    a.push(1);
    assert!(a.try_push(2).is_ok());
    assert_eq!(v.len() + a.len(), 5);
}
```

## Build level

Defaults for a shipped binary (project conventions win); measure each against your workload.

```toml
[profile.release]
opt-level = 3          # "s"/"z" shrink size; 2 sometimes compiles faster for little loss
lto = "thin"           # "fat" squeezes more at higher link cost; false = default (local crate only)
codegen-units = 1      # better inlining, slower compile
panic = "abort"        # smaller, faster; no unwinding (no catch_unwind, no Drop on panic)
strip = "symbols"      # remove symbols; keep a separate profiling profile for flamegraphs
```

| Lever | Effect | Caveat |
|---|---|---|
| `lto = "thin"` / `"fat"` | cross-crate inlining | link time and memory; thin is the default pick |
| `codegen-units = 1` | whole-crate optimisation | longer builds |
| `panic = "abort"` | smaller code | tests and `catch_unwind` need unwind; FFI boundaries abort anyway |
| `opt-level = 3` vs `2` | speed vs size/compile | measure |
| `-C target-cpu=native` | uses the build machine's SIMD | binary may crash on other CPUs: never for distributed artifacts; use a baseline like `x86-64-v3` after checking deployment hardware |
| PGO (`cargo-pgo` 0.3.0) | often a measurable win on branchy code (workload-dependent) | needs representative profile runs |
| Sample-based PGO: `-Cprofile-sample-use=<file.prof>` (stable since 1.100) | PGO from a `perf` profile of the production binary, no instrumented build | mostly tested on x86-64 Linux; `cargo-pgo` does not drive it |
| BOLT | post-link layout optimisation | experimental, Linux, needs `llvm-bolt`; do not strip the binary |
| LLD / mold linker | faster links, not faster code | LLD is the default linker on x86_64 Linux since 1.90 |

PGO flow with `cargo-pgo` (needs `rustup component add llvm-tools-preview`):

```text
cargo install cargo-pgo
cargo pgo build                         # instrumented build
./target/<target-triple>/release/myapp  # run on representative workloads
cargo pgo optimize build                # rebuild using the collected profiles
# BOLT (experimental): cargo pgo bolt build --with-pgo ; run ; cargo pgo bolt optimize --with-pgo
```

Sample-based PGO flow (since 1.100; use the same debug-info flags in both builds, absolute path to the profile):

```text
RUSTFLAGS="-Cdebuginfo=line-tables-only" cargo build --release
perf record -b -e BR_INST_RETIRED.NEAR_TAKEN:uppp ./target/release/myapp   # -b (LBR) is required; else try branches:u
llvm-profgen --binary=./target/release/myapp --output=myapp.prof --perfdata=perf.data   # or AutoFDO create_llvm_prof
RUSTFLAGS="-Cdebuginfo=line-tables-only -Cprofile-sample-use=$PWD/myapp.prof" cargo build --release
```

`-Zdebuginfo-for-profiling` improves accuracy but is nightly-only. Instrumented and sample profiles are not
interchangeable: `-Cprofile-use` takes `.profdata`, `-Cprofile-sample-use` takes `.prof`.

## Allocators

Default: the system allocator. A different global allocator can help allocation-heavy multithreaded programs and reduce
fragmentation in long-running servers; measure peak RSS and throughput on the real workload (musl's default allocator
is known to be slow under threads, so musl targets often benefit).

| Crate | Version | Notes |
|---|---|---|
| `mimalloc` | 0.1.52 | low-latency, easy build (needs a C compiler); features such as `secure` |
| `tikv-jemallocator` | 0.7.0 | not for MSVC; good profiling and tuning (`background_threads`) |
| `bumpalo` | 3.20.4 | arena for batch-lifetime allocations, not a global allocator |

Per-container allocators are stable since 1.100 (`Vec<T, A>`, `Box<T, A>`, the `Allocator` trait): use them for arenas
and pools, keep the global allocator choice per binary; example in `references/std/smart-pointers.md`.

```rust
use mimalloc::MiMalloc;

#[global_allocator]
static GLOBAL: MiMalloc = MiMalloc;

fn main() {
    let v = vec![1u8; 16];
    assert_eq!(v.len(), 16);
}
```

For jemalloc gate it with `#[cfg(not(target_env = "msvc"))]` on both the `use` and the static. Change allocators in
binaries only; libraries must not set `#[global_allocator]`.

## Binary size

| Step | Effect |
|---|---|
| `opt-level = "z"` (or `"s"`), `lto = "fat"`, `codegen-units = 1`, `panic = "abort"`, `strip = "symbols"` | typical large reduction |
| `cargo bloat --release --crates` / `-n 20` (cargo-bloat 0.12.1) | which crates/functions take space |
| `cargo llvm-lines` (0.4.48) | generic bloat that increases compile time and size |
| Avoid `fmt`-heavy code, `regex`, unneeded `serde` derives, large generic instantiations; use `dyn` at boundaries | fewer monomorphised copies |
| Drop unused default features of dependencies | smaller graph |
| `upx` | compresses at a startup cost; skip for servers |

## Performance notes

- Always compare like with like: same profile, same machine, many runs, report variance.
- Debug and release can differ in overflow behaviour and inlining: never benchmark debug.
- Cargo 1.100 moved intermediate artifacts to a new internal build-dir layout; final binaries stay under
  `target/<profile>/` (or `target/<triple>/<profile>/`). Scripts needing other outputs should read
  `--message-format=json`.
- `target-cpu=native`, PGO and BOLT results do not transfer between machines; record the exact commands.

## Sources

- https://doc.rust-lang.org/cargo/reference/profiles.html
- https://doc.rust-lang.org/std/hint/index.html
- https://github.com/Kobzol/cargo-pgo
- https://doc.rust-lang.org/rustc/profile-guided-optimization.html
- https://doc.rust-lang.org/cargo/reference/build-cache.html
- https://docs.rs/mimalloc/0.1.52/mimalloc/
- https://docs.rs/tikv-jemallocator/0.7.0/tikv_jemallocator/

Verified against Rust 1.100.1, smallvec 1.16.6, arrayvec 0.7.9, mimalloc 0.1.52, tikv-jemallocator 0.7.0 on 2026-12-03.
