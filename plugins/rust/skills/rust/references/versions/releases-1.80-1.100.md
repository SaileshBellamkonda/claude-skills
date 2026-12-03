# Rust releases 1.80 to 1.100.1

Per-release digest of what changed and what it means for generated code, from 1.80 to the 1.100.1 pin.

Applies to: Rust 1.80-1.100.1 (all editions unless a bullet says otherwise).

## Contents

- How to use this file
- 1.80 to 1.84
- 1.85 to 1.89
- 1.90 to 1.94
- 1.95 to 1.99.1
- 1.100 and 1.100.1

## How to use this file

Default: when a project's MSRV is below a release, nothing listed under that release may be emitted; take the
fallback from `references/versions/feature-matrix.md`. Removals and lint escalations matter for every MSRV because
they apply to the compiler you build with. Project conventions win.

## 1.80 to 1.84

### 1.80 (2024-07-25)
- `LazyCell` / `LazyLock` stable; replace `once_cell::Lazy` and `lazy_static!`.
- Exclusive range patterns `a..b` in `match`.
- `size_of`, `size_of_val`, `align_of`, `align_of_val` in the prelude.
- `Option::take_if`, slice `split_at_checked`, `trim_ascii`, `as_flattened`.
- Cargo always checks cfg names (`unexpected_cfgs`); declare custom cfgs in `[lints.rust]` `check-cfg`.

### 1.81 (2024-09-05)
- `#[expect(lint)]`: like `allow`, warns when the lint no longer fires.
- `core::error::Error` (usable in `no_std`).
- New sort implementations may panic on a non-total `Ord`; fix the `Ord` impl.
- Panic unwinding out of an `extern "C"` function aborts; use `extern "C-unwind"` to propagate.
- `PanicInfo` in hooks renamed `PanicHookInfo`; `fs::exists`; `hint::assert_unchecked`.
- Cargo: `lib.plugin` key removed.

### 1.82 (2024-10-17)
- Precise capturing `impl Trait + use<'a, T>`.
- `&raw const` / `&raw mut` operators.
- `unsafe extern` blocks with `safe` / `unsafe` items; unsafe attributes `#[unsafe(no_mangle)]`.
- Omit match arms for uninhabited variants (`Ok(x)` alone for `Result<T, Infallible>`).
- Float arithmetic in `const fn`; nested fields in `offset_of!`.
- `Option::is_none_or`, `is_sorted`, `iter::repeat_n`, `Box::new_uninit` family.

### 1.83 (2024-11-28)
- `&mut`, `*mut`, `&Cell`, and references to statics in const contexts; large batch of const-stable APIs.
- `expr_2021` macro fragment specifier (all editions).
- `BufRead::skip_until`, `Entry::insert_entry` (hash maps), new `io::ErrorKind` variants.
- `non_local_definitions` lint narrowed and warn-by-default.
- Build scripts and tests see `CARGO_MANIFEST_PATH`.

### 1.84 (2025-01-09)
- MSRV-aware resolver: `resolver = "3"` / `resolver.incompatible-rust-versions = "fallback"`.
- Next-generation trait solver used for coherence (fixes soundness holes; rare new overlap errors).
- Strict provenance APIs: `ptr::without_provenance`, `addr`, `with_addr`, `expose_provenance`.
- `isqrt` / `checked_isqrt` on integers.
- `wasm32-wasi` target removed; use `wasm32-wasip1`.

## 1.85 to 1.89

### 1.85 (2025-02-20)
- Edition 2024 stable (see `references/versions/editions.md`).
- Async closures; `AsyncFn`, `AsyncFnMut`, `AsyncFnOnce` in the prelude.
- `#[diagnostic::do_not_recommend]`.
- `FromIterator` / `Extend` for tuples (`collect::<(Vec<_>, Vec<_>)>()`), `Waker::noop`, `ptr::fn_addr_eq`.
- `core::ffi::c_char` signedness now matches the platform C `char` on more targets.

### 1.86 (2025-04-03)
- Trait upcasting (`&dyn Sub` to `&dyn Super`).
- `get_disjoint_mut` on slices and `HashMap`.
- `#[target_feature]` allowed on safe functions.
- `Vec::pop_if`, `OnceLock::wait`.
- `RustcEncodable` / `RustcDecodable` removed; `missing_abi` warns on `extern {}` without an ABI.

### 1.87 (2025-05-15)
- `io::pipe` (anonymous pipes).
- Safe `std::arch` intrinsics inside functions with matching `#[target_feature]`.
- `asm_goto`; `use<..>` in return-position `impl Trait` inside traits.
- `Vec::extract_if`, `LinkedList::extract_if`; `is_multiple_of`; `cast_signed` / `cast_unsigned`.
- Cargo: `cargo package --exclude-lockfile`.

### 1.88 (2025-06-26)
- Let chains `if let A = a && b` (edition 2024 only).
- Naked functions: `#[unsafe(naked)]` with `naked_asm!`.
- `cfg(true)` / `cfg(false)` predicates.
- `HashMap` / `HashSet::extract_if`, `Cell::update`, slice `as_chunks`.
- Cargo: automatic garbage collection of the global cache.
- `#[bench]` fully de-stabilized (error on stable).

### 1.89 (2025-08-07)
- Explicitly inferred const arguments `_`.
- `mismatched_lifetime_syntaxes` lint (warn) replaces `elided_named_lifetimes`.
- `File::lock`, `lock_shared`, `try_lock`, `try_lock_shared`, `unlock`; `Result::flatten`.
- `repr(u128)` / `repr(i128)`; doctests run when cross-compiling.
- `missing_fragment_specifier` is an unconditional error; `dangerous_implicit_autorefs` deny-by-default.

## 1.90 to 1.94

### 1.90 (2025-09-18)
- LLD is the default linker on `x86_64-unknown-linux-gnu`.
- `cargo publish --workspace` (multi-package publishing).
- `x86_64-apple-darwin` demoted to Tier 2.
- `checked_sub_signed` (and overflowing/saturating/wrapping) on unsigned ints; `const` float `floor`/`ceil`/`round`.

### 1.91 (2025-10-30)
- `aarch64-pc-windows-msvc` promoted to Tier 1.
- `dangling_pointers_from_locals` lint (warn).
- `strict_*` integer ops, `Path::file_prefix`, `Duration::from_mins` / `from_hours`, `BTreeMap::extract_if`,
  `const TypeId::of`.
- Cargo: `build.build-dir`.
- `semicolon_in_expressions_from_macros` deny-by-default.

### 1.92 (2025-12-11)
- Never-type fallback lints `never_type_fallback_flowing_into_unsafe` and `dependency_on_unit_never_type_fallback`
  deny-by-default.
- Unwind tables emitted by default with `-C panic=abort` on Linux (backtraces work).
- `RwLockWriteGuard::downgrade`; `Box` / `Rc` / `Arc::new_zeroed`; `btree_map::Entry::insert_entry`.

### 1.93 (2026-01-22)
- Bundled musl updated to 1.2.5.
- `cfg` attributes on individual `asm!` lines (`asm_cfg`).
- `std::fmt::from_fn` / `FromFn`; `String::into_raw_parts`, `Vec::into_raw_parts`; `<[T]>::as_array`,
  `as_mut_array`; `VecDeque::pop_front_if` / `pop_back_if`; `Duration::from_nanos_u128`.
- `const_item_interior_mutations` and `function_casts_as_integer` lints (warn).
- `deref_nullptr` deny-by-default; `#[test]` on meaningless items is an error.
- Cargo: `cargo clean --workspace`. Rustdoc: `#![doc(document_private_items)]` removed.
- Clippy: `needless_if` renamed `needless_ifs`.

### 1.94 (2026-03-05)
- `<[T]>::array_windows`, `<[T]>::element_offset`.
- `LazyCell` / `LazyLock::get`, `get_mut`, `force_mut`; `Peekable::next_if_map` / `next_if_map_mut`.
- `const` `f32::mul_add` / `f64::mul_add`; `EULER_GAMMA` and `GOLDEN_RATIO` consts.
- Cargo: config `include` key; TOML 1.1 parsing; `CARGO_BIN_EXE_<crate>` available at runtime.
- Std macros now come through the prelude: a glob-imported macro with a std name (`matches`) becomes ambiguous.
- Clippy: `collapsible_else_if` moved to `pedantic`.

## 1.95 to 1.99.1

### 1.95 (2026-04-16)
- `cfg_select!` (replaces `cfg-if`).
- `if let` guards on match arms.
- `mod core::range` with `core::range::RangeInclusive`; `bool: TryFrom<{integer}>`.
- `AtomicBool` / `AtomicPtr` / integer atomics `update` and `try_update`.
- `Vec::push_mut` / `insert_mut`, `VecDeque::push_front_mut` / `push_back_mut`, `hint::cold_path`.
- Custom JSON target specs destabilized; `Eq::assert_receiver_is_total_eq` deprecated.

### 1.96 (2026-05-28)
- `assert_matches!` / `debug_assert_matches!` (`use std::assert_matches;` - a crate-root macro, not in the prelude).
- `core::range::{Range, RangeFrom, RangeToInclusive}` and their iterators.
- `From<T>` for `LazyLock`, `LazyCell`, `AssertUnwindSafe`.
- `{core,std}::derive` path usable (formally accepted in 1.98, MSRV 1.96).
- Cargo: `target.'cfg(..)'.rustdocflags`. Compat: `--allow-undefined` no longer passed on wasm;
  `uninhabited_static` deny-by-default; `-Csoft-float` removed.

### 1.97 (2026-07-09)
- v0 symbol mangling by default (old debuggers/profilers may not demangle).
- Cargo: `build.warnings` / `CARGO_BUILD_WARNINGS`, `resolver.lockfile-path`, `-m` short for `--manifest-path`.
- Integer `isolate_highest_one`, `isolate_lowest_one`, `highest_one`, `lowest_one`, `bit_width` (and on `NonZero`).
- Linker output shown by default (`linker_messages` warn); `pin!` no longer deref-coerces.
- `std::char` constants and functions deprecated in favor of `char::` associated items.
- Clippy: `nonminimal_bool` moved to `pedantic`.

### 1.98 (2026-08-20)
- `f32` / `f64::algebraic_add`, `_sub`, `_mul`, `_div`, `_rem`.
- `core::fmt::NumBuffer` + `<int>::format_into`; `str::substr_range`, `<[T]>::subslice_range`;
  `str::strip_circumfix`; `bool::ok_or` / `ok_or_else`.
- `String::from_utf16le` / `from_utf16be` (+ `_lossy`).
- `repr(transparent)` stricter: `repr(C)` types, types with private fields, and `#[non_exhaustive]` types no longer
  count as ignorable trivial fields.
- `std::env::Vars` / `VarsOs` no longer `Send`/`Sync`; `invalid_runtime_symbol_definitions` deny-by-default.
- Clippy: `from_iter_instead_of_collect` deprecated.

### 1.99 (2026-10-01) and 1.99.1 (2026-10-15)
- C-variadic function definitions (`core::ffi::VaList`).
- `#[my_macro] mod foo;` (outlined modules) accepted as attribute/derive macro input.
- `Vec::into_parts` / `from_parts`, `Box::into_non_null` / `from_non_null`, `mem::size_of_val_raw`,
  `align_of_val_raw`, `fs::set_times`, `String::from_utf8_lossy_owned`, `VecDeque::retain_back(n)` (keeps the last n),
  `IntoIterator for Box<[T; N]>`, `LocalKey<Cell<T>>::update`.
- `UnsafeCell` contents may be accessed without going through `get`.
- Cargo: built-in `debug` profile (same as `dev` today); edition-2024 members may override an inherited
  `default-features` (RFC 3945); incremental compilation off by default when `CI` is set.
- Legacy integer modules (`std::i32::MAX`) fully deprecated; `no_mangle_generic_items` is a hard error.
- 1.99.1: fixes a miscompilation of FFI `bool` return values on x86_64.

## 1.100 and 1.100.1

### 1.100 (2026-11-12)
- Never type `!` stable in every position (`Result<T, !>`, `fn() -> !`, generic arguments). `Infallible` is now a type
  alias of `!`; `AsRef<T>` / `AsMut<T>` implemented for `!`.
- Never-type fallback is `!` on ALL editions (was `()` before 2024). `|| panic!()` passed where `R: Unit` is required,
  `f()?;` with a generic Ok type, and `if c { Default::default() } else { return }` may stop compiling: annotate the
  type. `dependency_on_unit_never_type_fallback` removed; `never_type_fallback_flowing_into_unsafe` stays deny.
- `extern "custom"` ABI: an `unsafe`, parameterless, unit-returning `#[unsafe(naked)]` function with its own register
  convention; callable only from inline `asm!`.
- Allocator API: `Allocator`, `AllocError`, `Global`, `System` (implements `Allocator`), `Box::new_in` / `from_raw_in`
  / `allocator`, `Vec::new_in` / `with_capacity_in` / `from_raw_parts_in` / `allocator` and the `_with_allocator`
  decompositions. `new_in` on `Rc`, `Arc` and the other collections stays unstable (`allocator_ext`).
  Some `Box` impls were generalized to any allocator: occasional new inference errors.
- `mem::DropGuard` (`new`, `dismiss`; runs the closure on drop), `mem::conjure_zst`, `bool::toggle`, `Box::take` /
  `Box::map`, `Rc::map` / `Arc::map` (closure gets `&T`), `Vec::from_fn`, `str` / `[T]` / `Path::trim_prefix` and
  `str` / `[T]::trim_suffix`, `UnsafeCell::replace` / `as_ref_unchecked` / `as_mut_unchecked`, `Default for Once`,
  `PartialEq<Cow<[U]>>` for `Vec<T>` / `&[T]` / `&mut [T]`.
- `ENOTSUP` maps to `ErrorKind::Unsupported`; `str::escape_debug` always escapes grapheme extenders; std uses Unicode
  18.0.
- Lints: `repeated_reprs` (warn, repeated `#[repr(..)]`); `aligned_fields_in_packed` (deny, `repr(align)` field inside
  `repr(packed)`; was a hard error); `dropping_references`, `dropping_copy_types`, `undropped_manually_drops` also
  cover `drop_in_place`; `unfulfilled_lint_expectations` no longer fires for `#[expect(dead_code)]` under a dead
  parent. Rustdoc: `invalid_markdown_table` lint.
- `box` patterns removed from the syntax (hard error; was unstable). Closures capture more precisely in `if let`
  (may add borrow errors); dyn-compatibility is checked in more places; let-else respects `macro_rules` `expr`
  grouping; `Iterator::{min,max}(_by_key)` use different `Ord` methods (only inconsistent `Ord` impls notice).
- Compiler: next trait solver now used in the orphan check (rare coherence differences); `-Cprofile-sample-use` stable;
  "Rust" ABI on x86 uses SSE registers when always available; enabling SSE/AVX on an x86 softfloat target and
  ABI-altering `-Ctarget-feature` on ARM are hard errors.
- Targets: `wasm32-wasip3` Tier 2; `i686-pc-windows-gnu` Tier 2 without host tools; `powerpc64-sony-ps3` Tier 3;
  WASI SDK 34; Xtensa ABI requires windowed + exception; windows-gnullvm links libunwind statically.
- Cargo: `[lints.cargo]` table with `cargo::unused_dependencies` (warn); dependency cooldowns
  (`registry.global-min-publish-age`, `resolver.incompatible-publish-age`); `cargo install` uses the lockfile packaged
  in the `.crate` (`--locked` becomes a no-op); new build-directory layout (locate artifacts via JSON messages, not
  paths).

### 1.100.1 (2026-11-27)
- Fixes a regression where some types were no longer inferred as implementing `Iterator`.

## Sources

- https://doc.rust-lang.org/stable/releases.html
- https://blog.rust-lang.org/releases/
- https://github.com/rust-lang/cargo/blob/master/CHANGELOG.md
- https://github.com/rust-lang/rust-clippy/blob/master/CHANGELOG.md

Verified against Rust 1.100.1 on 2026-12-03.
