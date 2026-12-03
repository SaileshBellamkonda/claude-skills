# Utility crates

itertools, bytes, smallvec/arrayvec, indexmap, arc-swap, dashmap, parking_lot, rand, crossbeam, either, strum,
derive_more, bitflags, hashing crates, and memchr, with the std replacement where one exists.

Applies to: Rust 1.85-1.100.1, edition 2024; crate versions as of 2026-12.

## Contents

- Defaults and table
- Std replaces these
- itertools and rand
- Collections and buffers
- Concurrency helpers
- Derive and flag helpers
- Hashing
- Feature flags
- Pitfalls
- Recent breaking changes
- Performance notes
- Sources

## Defaults and table

Default: reach for std first; add a crate only for a capability std lacks, and check that it is maintained. Project
conventions win.

| Crate | Version (2026-12) | MSRV | Use for | Std alternative |
|---|---|---|---|---|
| itertools | 0.15.0 | 1.63 | extra iterator adaptors (`join`, `unique`, `into_group_map`) | partial: `array_windows` on slices (since 1.94) |
| bytes | 1.12.2 | 1.57 | `Bytes`/`BytesMut`: shared, sliceable buffers for I/O | `Vec<u8>`, `Arc<[u8]>` |
| smallvec | 1.16.6 | none | inline-then-heap vector (stay on 1.x; 2.0 rc needs 1.100) | `Vec` |
| arrayvec | 0.7.9 | 1.51 | fixed-capacity vector/string, never allocates | arrays |
| indexmap | 2.14.2 | 1.85 | insertion-ordered map/set | `BTreeMap` (sorted, not insertion order) |
| arc-swap | 1.9.5 | none | lock-free read-mostly `Arc` swap (hot config reload) | `RwLock<Arc<T>>` |
| dashmap | 6.2.1 | 1.65 | sharded concurrent map (stay on 6.x; 7.0 is rc) | `RwLock<HashMap>` |
| parking_lot | 0.13.0 | 1.95 | non-poisoning, smaller mutex/rwlock/condvar | `std::sync::{Mutex, RwLock}` |
| rand | 0.10.4 | 1.85 | random numbers, sampling, shuffling | none |
| crossbeam | 0.8.5 | 1.61 | MPMC channels, scoped threads, epoch GC | `std::thread::scope`, `mpsc` |
| either | 1.19.0 | 1.63 | `Either<L, R>` | an `enum` |
| strum | 0.28.0 | 1.71 | enum derives (`EnumString`, `Display`, `EnumIter`) | hand-written `FromStr` |
| derive_more | 2.1.1 | 1.81 | derives for `Display`, `From`, `Deref`, ... | hand-written impls |
| bitflags | 2.13.2 | 1.56 | typed bit sets | integers + consts |
| hashbrown | 0.17.2 | 1.85 | `HashMap` internals with raw APIs/custom hashers | `std::collections::HashMap` (same engine) |
| foldhash | 0.2.0 | 1.60 | fast non-cryptographic hasher (hashbrown's default) | `RandomState` (SipHash, DoS-resistant) |
| memchr | 2.8.3 | 1.61 | fast byte/substring search | `slice::contains`, `str::find` |

## Std replaces these

- `lazy_static` (archived) and `once_cell::sync::Lazy` -> `static X: LazyLock<T> = LazyLock::new(|| ..);` (since 1.80);
  `OnceCell` -> `OnceLock` (since 1.70); `cfg-if` -> `cfg_select!` (since 1.95); `pin-utils` (RUSTSEC-2026-0441) ->
  `core::pin::pin!`; `paste` (unmaintained) -> `pastey`; `fxhash` (RUSTSEC-2025-0057) -> `rustc-hash` 2.1.3 or
  `foldhash`.
- `itertools::tuple_windows`/`tuple_combinations` are deprecated in 0.15 for `array_windows`/`array_combinations`; on
  slices prefer std `<[T]>::array_windows` (since 1.94).

## itertools and rand

rand 0.10: `rand::rng()` is the thread-local CSPRNG; `RngExt` carries `random`, `random_range`, `random_bool`; slice
helpers are `IndexedRandom` (`choose`, `sample`) and `SliceRandom` (`shuffle`); `Rng` is the core trait (formerly
`RngCore`); the OS RNG is `SysRng`. Seeded generators (`StdRng::seed_from_u64`) are for tests and simulations only. Key
material comes from `rand::rng()` or `getrandom`, never from a seeded or time-derived generator.

```rust
use std::collections::HashMap;

use itertools::Itertools;
use rand::seq::{IndexedRandom, SliceRandom};
use rand::{Rng, RngExt, SeedableRng};

fn main() {
    let words = ["apple", "avocado", "banana", "blueberry", "cherry"];
    let by_letter: HashMap<char, Vec<&str>> =
        words.iter().copied().into_group_map_by(|w| w.chars().next().unwrap());
    assert_eq!(by_letter[&'a'], vec!["apple", "avocado"]);
    assert_eq!(words.iter().join(","), "apple,avocado,banana,blueberry,cherry");
    assert_eq!([3, 1, 2, 3].iter().unique().sorted().collect_vec(), [&1, &2, &3]);

    let mut rng = rand::rng();
    let n: u32 = rng.random_range(1..=6);
    assert!((1..=6).contains(&n));
    let pick = words.choose(&mut rng).unwrap();
    let mut shuffled = words;
    shuffled.shuffle(&mut rng);
    println!("{pick} {shuffled:?} {} {}", rng.random_bool(0.5), rng.next_u32());
    let _seeded = rand::rngs::StdRng::seed_from_u64(42); // reproducible, not for secrets
}
```

## Collections and buffers

```rust
use std::sync::Arc;

use arc_swap::ArcSwap;
use arrayvec::ArrayVec;
use bytes::{BufMut, Bytes, BytesMut};
use dashmap::DashMap;
use indexmap::IndexMap;
use smallvec::{SmallVec, smallvec};

fn main() {
    let mut buf = BytesMut::with_capacity(16);
    buf.put_slice(b"hello ");
    let frozen: Bytes = buf.freeze();
    assert_eq!(&frozen.slice(..5)[..], b"hello"); // slices share one allocation

    let sv: SmallVec<[u32; 4]> = smallvec![1, 2, 3];
    assert!(!sv.spilled()); // still inline
    let mut av: ArrayVec<u8, 2> = ArrayVec::new();
    av.extend([1, 2]);
    assert!(av.try_push(3).is_err()); // fixed capacity

    let mut im = IndexMap::new();
    im.insert("b", 1);
    im.insert("a", 2);
    assert_eq!(im.keys().copied().collect::<Vec<_>>(), ["b", "a"]); // insertion order

    let dm: DashMap<u32, u32> = DashMap::new();
    dm.insert(1, 10);
    assert_eq!(dm.get(&1).map(|r| *r), Some(10)); // copy out; drop the guard immediately

    let cfg = ArcSwap::from_pointee(String::from("v1"));
    cfg.store(Arc::new(String::from("v2"))); // readers use `cfg.load()` without locking
    assert_eq!(**cfg.load(), "v2");
}
```

`Bytes` is the default buffer for network code (clone bumps a refcount; `slice` is zero-copy). `smallvec`/`arrayvec`
pay off only for hot, small, short-lived collections: measure first. `IndexMap` gives deterministic iteration (config,
serialization); it is not faster than `HashMap`.

## Concurrency helpers

- `dashmap`: a guard (`Ref`, `RefMut`, entry) holds a shard lock. Holding one while touching the same map can deadlock,
  and holding one across `.await` blocks other tasks: copy the value out, then release. For simple cases an
  `RwLock<HashMap>` is clearer; stay on 6.x (7.0 is a release candidate).
- `parking_lot` locks do not poison and `Mutex::new` is `const`, so `static M: Mutex<T> = Mutex::new(..)` works (std
  `Mutex::new` is also `const`; std locks poison). Use std unless you need parking_lot's features; 0.13 needs Rust 1.95.
- `arc-swap` suits read-mostly shared state where readers must never block (a reloaded config, a routing table).
- `crossbeam`: MPMC channels and `select!`; in async code use the runtime's channels.

```rust
use std::collections::HashMap;
use std::sync::LazyLock;

use crossbeam::channel;
use parking_lot::Mutex;

static TABLE: LazyLock<HashMap<&'static str, u32>> = LazyLock::new(|| HashMap::from([("a", 1)]));
static COUNTER: Mutex<u64> = Mutex::new(0);

fn main() {
    assert_eq!(TABLE["a"], 1);
    *COUNTER.lock() += 1; // returns the guard directly (no Result)

    let (tx, rx) = channel::bounded::<u32>(8);
    crossbeam::scope(|s| {
        s.spawn(|_| tx.send(7).unwrap());
    })
    .unwrap();
    assert_eq!(rx.recv().unwrap(), 7);
}
```

## Derive and flag helpers

```rust
use bitflags::bitflags;
use derive_more::{Display, From};
use strum::{Display as StrumDisplay, EnumString};

bitflags! {
    #[derive(Clone, Copy, Debug, PartialEq, Eq)]
    struct Perm: u8 {
        const READ = 0b01;
        const WRITE = 0b10;
    }
}

#[derive(Debug, Display, From)]
#[display("n{_0}")]
struct Id(u64);

#[derive(Debug, PartialEq, StrumDisplay, EnumString)]
#[strum(serialize_all = "kebab-case")]
enum Mode {
    ReadOnly,
    ReadWrite,
}

fn main() {
    assert!((Perm::READ | Perm::WRITE).contains(Perm::READ));
    assert_eq!(Id::from(7).to_string(), "n7");
    assert_eq!("read-write".parse::<Mode>().unwrap(), Mode::ReadWrite);
    assert_eq!(Mode::ReadOnly.to_string(), "read-only");
}
```

For error types prefer `thiserror` (see `references/crates/errors.md`) over `derive_more::Error`. `derive_more` 2 puts
each derive behind a cargo feature; enable only those used. `strum` `EnumString` with `#[strum(default)]` now
implements infallible `From<&str>` (0.28).

## Hashing

`std::collections::HashMap` uses randomly seeded SipHash: DoS-resistant, the right default for any key an attacker can
choose. Use `foldhash::fast::RandomState` (hashbrown's default hasher) or `rustc-hash` only for trusted keys on a hot
path, after profiling; `ahash` 0.8.15 is also maintained. Depend on `hashbrown` directly only for raw-entry or
`no_std`.

## Feature flags

- `derive_more` 2: `default-features = false, features = ["display", "from"]` (one feature per derive). `strum`:
  `derive`. `rand` defaults: `std`, `std_rng`, `sys_rng`, `thread_rng` (`serde` is opt-in). `indexmap`: `serde` opt-in.
  `smallvec`: `union` and `const_generics` are opt-in.
- Libraries should not expose `parking_lot` or `dashmap` types in their public API; keep them private.

## Pitfalls

- `dashmap` guards held across `.await` or a second access of the same map (deadlock).
- Seeded RNGs or `rand` as a secret source; `StdRng` is no longer `Clone` in 0.10.
- `foldhash`/`rustc-hash` on attacker-controlled keys (hash flooding).

## Recent breaking changes

| Change | Migration |
|---|---|
| rand 0.8 -> 0.9: `thread_rng()` -> `rng()`, `gen()` -> `random()`, `gen_range` -> `random_range`, `gen_bool` -> `random_bool`, `distributions` -> `distr`, `from_entropy` -> `from_os_rng` | rename calls |
| rand 0.9 -> 0.10: `Rng` ext trait -> `RngExt`, `RngCore` -> `Rng`, `OsRng` -> `SysRng`, `choose_multiple*` -> `sample*`, `from_os_rng` removed, `StdRng` not `Clone` | import `RngExt`; rename |
| itertools 0.15: `Position` is a struct; `tuple_windows`/`tuple_combinations` deprecated | use `array_windows`/`array_combinations` |
| parking_lot 0.13: `lock_api` 0.5 raw-lock API reworked; MSRV 1.95; `hardware-lock-elision` removed | update custom raw locks |

## Performance notes

- `Bytes::slice`/`clone` avoid copies; `BytesMut::reserve` before bulk writes avoids reallocation.
- Measure before replacing std collections; `SmallVec`/`ArrayVec` enlarge the struct, which slows moves.
- Hot read paths: `ArcSwap::load` never blocks on a writer; an `RwLock` read can stall behind one.

## Sources

- https://docs.rs/itertools/0.15.0/itertools/ ; https://docs.rs/rand/0.10.4/rand/ ; https://rust-random.github.io/book/update.html
- https://docs.rs/bytes/1.12.2/bytes/ ; https://docs.rs/smallvec/1.16.6/smallvec/ ; https://docs.rs/arrayvec/0.7.9/arrayvec/
- https://docs.rs/indexmap/2.14.2/indexmap/ ; https://docs.rs/arc-swap/1.9.5/arc_swap/ ; https://docs.rs/dashmap/6.2.1/dashmap/
- https://docs.rs/parking_lot/0.13.0/parking_lot/ ; https://docs.rs/crossbeam/0.8.5/crossbeam/ ; https://docs.rs/either/1.19.0/either/
- https://docs.rs/strum/0.28.0/strum/ ; https://docs.rs/derive_more/2.1.1/derive_more/ ; https://docs.rs/bitflags/2.13.2/bitflags/
- https://docs.rs/hashbrown/0.17.2/hashbrown/ ; https://docs.rs/foldhash/0.2.0/foldhash/ ; https://docs.rs/memchr/2.8.3/memchr/
- https://github.com/rust-lang-nursery/lazy-static.rs ; https://rustsec.org/advisories/RUSTSEC-2026-0441

Verified against Rust 1.100.1, itertools 0.15.0, bytes 1.12.2, smallvec 1.16.6, arrayvec 0.7.9, indexmap 2.14.2, arc-swap 1.9.5, dashmap 6.2.1, parking_lot 0.13.0, rand 0.10.4, crossbeam 0.8.5, either 1.19.0, strum 0.28.0, derive_more 2.1.1, bitflags 2.13.2, hashbrown 0.17.2, foldhash 0.2.0, memchr 2.8.3 on 2026-12-03.
