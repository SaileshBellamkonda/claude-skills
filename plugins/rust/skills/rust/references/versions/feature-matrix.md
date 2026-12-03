# Feature availability matrix (MSRV gate)

Lookup table answering "can I use feature X when the project's minimum Rust version is Y?", with fallbacks.

Applies to: Rust 1.0-1.100.1, all editions; full detail from 1.75.

## Contents

- Gate procedure
- Language and syntax
- Types and traits
- Patterns and control flow
- Async
- Const evaluation
- Unsafe and FFI
- Macros and attributes
- Std highlights
- Cargo
- Rustdoc, lints and diagnostics
- Not stable at 1.100.1

## Gate procedure

Default: generate code for the project's MSRV, not for the installed compiler; project conventions win.

1. Read the MSRV: `package.rust-version` (or `workspace.package.rust-version`), else `clippy.toml` `msrv`, else the
   channel in `rust-toolchain.toml`. No signal -> assume 1.85 (edition 2024 floor) and say so.
2. Read the edition (`package.edition`); some rows need edition 2024 even when the version is new enough.
3. Never emit an item whose "Since" is greater than the MSRV. Use the "Fallback" column instead. The newest rows
   are 1.100; anything newer than 1.100.1 does not exist on stable (last section).
4. When raising the MSRV is the cleaner fix, say so and name the version; do not raise it silently.
5. `clippy.toml` `msrv = "1.xx"` makes clippy's suggestions respect the same gate.

"Since" is the first stable release. "Ed." is the minimum edition when one is required.

## Language and syntax

| Feature | Since | Ed. | Fallback / notes |
|---|---|---|---|
| `?` operator | 1.13 | - | `try!` (deprecated) |
| `impl Trait` in argument and return position | 1.26 | - | generics / `Box<dyn Trait>` |
| `dyn Trait` syntax | 1.27 | - | bare `Trait` (error in 2021+) |
| Raw identifiers `r#name` | 1.30 | - | rename |
| Non-lexical lifetimes | 1.31 (2018), 1.36 (2015) | - | narrow scopes manually |
| `async`/`.await` | 1.39 | 2018 | futures combinators |
| Format-string captured identifiers `"{x}"` | 1.58 | - | `"{}", x` |
| Destructuring assignment `(a, b) = (b, a)` | 1.59 | - | `let` + temporaries |
| Generic associated types (GATs) | 1.65 | - | lifetime on the trait |
| Disjoint closure captures | 1.56 | 2021 | bind fields to locals before the closure |
| `c"..."` C-string literals | 1.77 | 2021 | `CStr::from_bytes_with_nul(b"..\0")` |
| `&raw const` / `&raw mut` | 1.82 | - | `ptr::addr_of!` / `addr_of_mut!` (1.51) |
| Precise capturing `impl Trait + use<'a, T>` | 1.82 | - | Captures-trick trait; in traits since 1.87 |
| RPIT captures all in-scope lifetimes | 1.85 | 2024 | add `+ '_` / Captures trick in 2021 |
| Async closures `async \|x\| ..` | 1.85 | 2018 | closure returning `async move { .. }` |
| Trait-object upcasting `&dyn Sub -> &dyn Super` | 1.86 | - | `fn as_super(&self) -> &dyn Super` method |
| Inferred const arguments `[0; _]`, `foo::<_>()` for consts | 1.89 | - | spell the value |
| C-variadic function definitions (`...` with `VaList`) | 1.99 | - | C shim |
| Never type `!` in any type position (`Result<T, !>`) | 1.100 | - | `Infallible` or an empty `enum`; `!` only as `fn` return before |
| Never-type fallback is `!` on every edition | 1.100 | - | annotate the type so no fallback is needed (works on all) |
| `extern "custom"` (naked fns with their own convention) | 1.100 | - | `global_asm!` symbol |

## Types and traits

| Feature | Since | Ed. | Fallback / notes |
|---|---|---|---|
| `#[repr(transparent)]` | 1.28 | - | `#[repr(C)]` single field; stricter rules 1.98 |
| `#[non_exhaustive]` | 1.40 | - | hidden private field |
| Const generics (integers, `bool`, `char`) | 1.51 | - | `typenum`-style types |
| `#[derive(Default)]` on enums with `#[default]` | 1.62 | - | manual `impl Default` |
| `async fn` and RPITIT in traits | 1.75 | - | `async-trait` crate / boxed future; not `dyn`-compatible |
| `#[diagnostic::on_unimplemented]` | 1.78 | - | omit |
| Associated type bounds `T: Trait<Assoc: Bound>` | 1.79 | - | `where T::Assoc: Bound` |
| `core::error::Error` | 1.81 | - | `std::error::Error` (needs `std`) |
| `#[diagnostic::do_not_recommend]` | 1.85 | - | omit |
| `repr(u128)` / `repr(i128)` enums | 1.89 | - | `repr(u64)` |
| `bool: TryFrom<{integer}>` | 1.95 | - | `match n { 0 => false, 1 => true, _ => .. }` |
| `{core,std}::derive` path for `#[derive]` | 1.96 | - | plain `#[derive]` (prelude) |
| `Infallible` is an alias of `!` (no separate `impl` for both) | 1.100 | - | before: distinct empty enum |

## Patterns and control flow

| Feature | Since | Ed. | Fallback / notes |
|---|---|---|---|
| Nested or-patterns `Some(1 \| 2)` | 1.53 | - | separate arms |
| `let ... else` | 1.65 | - | `let x = match .. { p => v, _ => return };` |
| Labeled block `break 'a value` | 1.65 | - | closure or `loop { break v }` |
| Exclusive range patterns `0..10` | 1.80 | - | `0..=9` |
| Omit arms for empty types (`Ok(x)` of `Result<T, Infallible>`) | 1.82 | - | `Err(e) => match e {}` |
| Let chains `if let A = a && cond` | 1.88 | 2024 | nested `if let` / `match` |
| `cfg(true)` / `cfg(false)` | 1.88 | - | `cfg(all())` / `cfg(any())` |
| `if let` guards in `match` arms | 1.95 | - | `if` guard + `matches!`, or nested match |
| `cfg_select!` | 1.95 | - | `cfg-if` crate; paired `#[cfg]` items |
| `assert_matches!` / `debug_assert_matches!` (`use std::assert_matches;` - not in prelude) | 1.96 | - | `assert!(matches!(..), ..)` |
| `box` patterns (removed from the syntax in 1.100; were unstable) | gone | - | match `*boxed` / `.as_deref()` |

## Async

| Feature | Since | Ed. | Fallback / notes |
|---|---|---|---|
| `Future` in `core`/`std`; `async fn` | 1.36 / 1.39 | 2018 | - |
| `std::pin::pin!` | 1.68 | - | `Box::pin` / `futures::pin_mut!` |
| `async fn` in traits (static dispatch) | 1.75 | - | `async-trait` |
| `Future`/`IntoFuture` in prelude | 1.85 | 2024 | `use std::future::Future;` |
| `AsyncFn`, `AsyncFnMut`, `AsyncFnOnce` (in prelude) | 1.85 | - | `F: Fn() -> Fut, Fut: Future` |
| `Waker::noop` | 1.85 | - | hand-written no-op `RawWaker` |
| `pin!` no longer deref-coerces | 1.97 | - | write the target type explicitly |

## Const evaluation

| Feature | Since | Ed. | Fallback / notes |
|---|---|---|---|
| `panic!`/`assert!` in const | 1.57 | - | array-index trick |
| Trait bounds on generic `const fn` | 1.61 | - | non-generic `const fn` |
| Inline `const { .. }` blocks | 1.79 | - | associated const on a helper type |
| Float arithmetic in `const fn` | 1.82 | - | precomputed literals |
| `&mut`, `*mut`, `&Cell` in const | 1.83 | - | non-const init (`LazyLock`) |
| `const` `floor`/`ceil`/`round`/`trunc` on floats | 1.90 | - | runtime call |
| `const` `TypeId::of` | 1.91 | - | runtime call |
| `const` `f32::mul_add` / `f64::mul_add` | 1.94 | - | runtime call |
| `const` `bool::toggle`, `mem::conjure_zst` | 1.100 | - | `b = !b`; build the ZST value directly |

## Unsafe and FFI

| Feature | Since | Ed. | Fallback / notes |
|---|---|---|---|
| `MaybeUninit<T>` | 1.36 | - | never `mem::uninitialized` |
| `unsafe extern` blocks with `safe`/`unsafe` items | 1.82 | required in 2024 | plain `extern` (2021) |
| `#[unsafe(no_mangle)]`, `#[unsafe(export_name)]` | 1.82 | required in 2024 | bare attribute (2021) |
| Panic out of `extern "C"` aborts; use `extern "C-unwind"` to unwind | 1.81 | - | `catch_unwind` at the boundary |
| `hint::assert_unchecked` | 1.81 | - | `if !c { unreachable_unchecked() }` |
| Strict provenance APIs (`ptr::without_provenance`, `addr`, `with_addr`, `expose_provenance`) | 1.84 | - | `as usize` casts |
| `#[target_feature]` on safe fns | 1.86 | - | `unsafe fn` |
| Safe `std::arch` intrinsics inside matching `#[target_feature]` fns | 1.87 | - | `unsafe {}` around each call |
| Naked functions `#[unsafe(naked)]` + `naked_asm!` | 1.88 | - | `global_asm!` |
| `Box::into_non_null` / `from_non_null`, `Vec::into_parts` / `from_parts` | 1.99 | - | `NonNull::new_unchecked(Box::into_raw(b))` |
| `mem::size_of_val_raw`, `align_of_val_raw` | 1.99 | - | `size_of_val(&*ptr)` when valid |
| `Allocator`, `AllocError`, `Global`; `Box`/`Vec` `new_in`, `with_capacity_in`, `allocator` (`Rc`/`Arc`/maps stay unstable) | 1.100 | - | `#[global_allocator]`; an arena crate |
| `mem::DropGuard` (`new`, `dismiss`) | 1.100 | - | local guard struct with `Drop` |
| `UnsafeCell::replace`, `as_ref_unchecked`, `as_mut_unchecked` | 1.100 | - | `get()` + raw-pointer read/write |

## Macros and attributes

| Feature | Since | Ed. | Fallback / notes |
|---|---|---|---|
| `matches!` | 1.42 | - | `match` returning bool |
| `#[expect(lint)]` | 1.81 | - | `#[allow(lint)]` |
| `expr_2021` fragment specifier | 1.83 | - | `expr` in 2021 |
| `expr` also matches `const {}` and `_` | 1.85 | 2024 | `expr_2021` keeps old behavior |
| `cfg` predicates on `asm!` operands/lines | 1.93 | - | duplicate the `asm!` per cfg |
| `#[my_attr] mod foo;` (outlined module) as attr/derive macro input | 1.99 | - | inline `mod foo { .. }` |

## Std highlights

| Feature | Since | Fallback / notes |
|---|---|---|
| `thread::available_parallelism` | 1.59 | `num_cpus` |
| `Arc::new_cyclic`, `abs_diff` | 1.60 | - |
| `bool::then_some` | 1.62 | `then(\|\| v)` |
| `thread::scope`, `array::from_fn` | 1.63 | `crossbeam::scope` |
| `std::backtrace::Backtrace` | 1.65 | `backtrace` crate |
| `hint::black_box` | 1.66 | volatile read |
| `OnceCell`, `OnceLock`, `IsTerminal`, `Option::is_some_and` | 1.70 | `once_cell`, `atty` |
| `io::Error::other` | 1.74 | `Error::new(ErrorKind::Other, e)` |
| `Result::inspect_err`, `Rc/Arc::unwrap_or_clone` | 1.76 | `map_err` |
| `offset_of!`, `first_chunk` | 1.77 | `memoffset` |
| `LazyLock`, `LazyCell`, `Option::take_if`, `split_at_checked`, `trim_ascii` | 1.80 | `once_cell::Lazy`, `lazy_static` |
| `fs::exists`, `PanicHookInfo` | 1.81 | `Path::try_exists` (1.63) |
| `iter::repeat_n`, `Option::is_none_or`, `is_sorted`, `Box::new_uninit` | 1.82 | `repeat(x).take(n)` |
| `io::ErrorKind` additions, `Entry::insert_entry`, `BufRead::skip_until` | 1.83 | - |
| `isqrt` | 1.84 | float sqrt + correction |
| `FromIterator`/`Extend` for tuples, `ptr::fn_addr_eq` | 1.85 | `unzip` |
| `get_disjoint_mut` (slice, `HashMap`), `Vec::pop_if`, `OnceLock::wait` | 1.86 | `split_at_mut` |
| `io::pipe`, `Vec`/`LinkedList::extract_if`, `is_multiple_of`, `cast_signed` | 1.87 | `retain` + collect |
| `HashMap`/`HashSet::extract_if`, `Cell::update`, `as_chunks` | 1.88 | `chunks_exact` |
| `File::lock` family, `Result::flatten` | 1.89 | `fs4`; `and_then(\|r\| r)` |
| `checked_sub_signed` family | 1.90 | manual checks |
| `strict_*` ops, `Path::file_prefix`, `Duration::from_mins`/`from_hours`, `BTreeMap`/`BTreeSet::extract_if` | 1.91 | `checked_*().expect()` |
| `RwLockWriteGuard::downgrade`, `Box/Rc/Arc::new_zeroed` | 1.92 | drop + reacquire |
| `fmt::from_fn`, `Vec`/`String::into_raw_parts`, slice `as_array`, `VecDeque::pop_front_if` | 1.93 | wrapper type with `Display` |
| slice `array_windows`, `element_offset`, `LazyLock::get`/`force_mut`, `Peekable::next_if_map` | 1.94 | `windows(N)` + `try_into` |
| `Atomic*::update`/`try_update`, `Vec::push_mut`/`insert_mut`, `hint::cold_path`, `core::range` | 1.95 | `fetch_update` |
| `From<T>` for `LazyLock`/`LazyCell`, `core::range::{Range, RangeFrom, RangeToInclusive}` | 1.96 | - |
| `isolate_highest_one`, `bit_width`, `highest_one` (integers, `NonZero`) | 1.97 | `leading_zeros` math |
| `str::substr_range`, `fmt::NumBuffer` + `format_into`, `String::from_utf16le`/`be`, float `algebraic_*`, `bool::ok_or` | 1.98 | `then_some(..).ok_or(..)` |
| `fs::set_times`, `String::from_utf8_lossy_owned`, `VecDeque::retain_back(n)` (keep last n), `LocalKey<Cell<T>>::update` | 1.99 | `filetime` crate |
| `Vec::from_fn`, `bool::toggle`, `Box::take`/`Box::map`, `Rc::map`/`Arc::map` (closure takes `&T`) | 1.100 | `(0..n).map(f).collect()`; `b = !b`; `Box::new(f(*b))` |
| `str`/`[T]`/`Path::trim_prefix`, `str`/`[T]::trim_suffix` | 1.100 | `strip_prefix(p).unwrap_or(s)` |
| `Default for Once`; `PartialEq<Cow<[U]>>` for `Vec`/slices; `ErrorKind::Unsupported` from `ENOTSUP` | 1.100 | `Once::new()`; compare against `cow.as_ref()` |

## Cargo

| Feature | Since | Fallback / notes |
|---|---|---|
| `rust-version` field | 1.56 | - |
| `resolver = "2"` default | 1.56 (edition 2021) | set explicitly in virtual workspaces |
| `dep:` and `pkg?/feat` feature syntax | 1.60 | implicit features |
| `cargo add` | 1.62 | edit manifest |
| Workspace inheritance (`workspace = true`) | 1.64 | repeat values |
| Sparse registry protocol default | 1.70 | `registries.crates-io.protocol` |
| `[lints]` / `[workspace.lints]` | 1.74 | `#![warn(..)]` in each crate root |
| `unexpected_cfgs` always checked; `[lints.rust] unexpected_cfgs = { check-cfg = [..] }` | 1.80 | - |
| MSRV-aware resolver; `resolver = "3"` (default in edition 2024) | 1.84 | `cargo update --precise` |
| Automatic cache GC | 1.88 | - |
| `build.build-dir` | 1.91 | - |
| `cargo clean --workspace` | 1.93 | `cargo clean -p` each |
| Config `include`; TOML 1.1 parsing; `CARGO_BIN_EXE_<name>` at runtime | 1.94 | - |
| `target.'cfg(..)'.rustdocflags` | 1.96 | `build.rustdocflags` |
| `build.warnings` (`CARGO_BUILD_WARNINGS`), `resolver.lockfile-path`, `-m` for `--manifest-path` | 1.97 | `RUSTFLAGS=-Dwarnings` |
| Built-in `debug` profile; 2024 members can override inherited `default-features` | 1.99 | set `default-features = false` at workspace level |
| `[lints.cargo]` + `cargo::unused_dependencies` (warn) | 1.100 | `cargo-machete` / `cargo-udeps` |
| Dependency cooldown: `registry.global-min-publish-age`, `resolver.incompatible-publish-age` | 1.100 | review new versions; `--locked` |
| `cargo install` uses the packaged `Cargo.lock`; new build-dir layout (use JSON messages) | 1.100 | `cargo install --locked`; do not parse `target/` |

## Rustdoc, lints and diagnostics

| Feature | Since | Notes |
|---|---|---|
| `unsafe_op_in_unsafe_fn` lint (warn by default in 2024) | 1.52 | - |
| `mismatched_lifetime_syntaxes` (warn) | 1.89 | replaced `elided_named_lifetimes` |
| Doctests run when cross-compiling | 1.89 | uses `runner` |
| Combined doctests | 1.85 (edition 2024) | `standalone_crate` attribute opts out |
| `const_item_interior_mutations` (warn) | 1.93 | - |
| v0 symbol mangling default | 1.97 | old demanglers may fail |
| rustdoc `--emit`, `--remap-path-prefix` stable | 1.97 | - |
| `repeated_reprs` (warn); `aligned_fields_in_packed` (deny; was an error) | 1.100 | one `#[repr(..)]`; no `align` field in `packed` |
| `dropping_references` / `dropping_copy_types` / `undropped_manually_drops` cover `drop_in_place` | 1.100 | - |
| rustdoc `invalid_markdown_table` lint | 1.100 | - |
| `-Cprofile-sample-use` stable | 1.100 | nightly only |

## Not stable at 1.100.1

Never emit these on stable; see `references/deprecations.md` section "Never emit on stable 1.100.1" for the full
list (specialization, `gen`/`try` blocks, RTN, TAIT, `f16`/`f128`, `Rc::new_in` and other `allocator_ext` items, and
others) with replacements. Items stabilized in 1.100 are in the tables above and obey the MSRV gate like any other.

## Sources

- https://doc.rust-lang.org/stable/releases.html
- https://doc.rust-lang.org/edition-guide/
- https://doc.rust-lang.org/cargo/reference/rust-version.html
- https://doc.rust-lang.org/std/index.html
- https://rust-lang.github.io/rust-clippy/stable/index.html#msrv

Verified against Rust 1.100.1 on 2026-12-03.
