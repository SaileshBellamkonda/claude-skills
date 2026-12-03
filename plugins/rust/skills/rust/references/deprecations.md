# Deprecations, removals and never-emit items

What Rust 1.100.1 rejects, warns on, or does not offer yet, and what to write instead.

Applies to: Rust 1.85-1.100.1, edition 2024 (notes for 2021).

## Contents

- Removed / hard errors
- Deprecated std APIs
- Edition-2024 changes that break or warn on older code
- Crates replaced by std
- Clippy renames and moves; deprecated Cargo keys
- Never emit on stable 1.100.1

Default: never generate an item from this file's "Item" column; write the "Replacement". Project conventions win
only where they pin an older toolchain (then gate by `references/versions/feature-matrix.md`).

## Removed / hard errors

| Item | Status | Since | Replacement |
|---|---|---|---|
| `wasm32-wasi` target | removed | 1.84 | `wasm32-wasip1` (or `wasm32-wasip2`) |
| `RustcEncodable` / `RustcDecodable` derives | removed | 1.86 | `serde` derives |
| `#![no_start]`, `#![crate_id]` attributes | removed | 1.86 | delete them |
| Casting a field-less enum that implements `Drop` to an integer (`cenum_impl_drop_cast`) | hard error | 1.86 | explicit `match` to an integer, or drop the `Drop` impl |
| `#[bench]` without `#![feature(custom_test_frameworks)]` | hard error (de-stabilized) | 1.88 | `criterion` / `divan` benches in `benches/` |
| `macro_rules!` matcher without a fragment specifier (`$x` instead of `$x:expr`) | hard error | 1.89 | add the specifier (`$x:ident`, `$x:tt`, ...) |
| `std::intrinsics::drop_in_place` | removed | 1.89 | `std::ptr::drop_in_place` |
| `#[test]` on items where it has no meaning (structs, trait methods) | error | 1.93 | put `#[test]` only on free `fn`s in test modules |
| `#![doc(document_private_items)]` | removed | 1.93 | `cargo doc --document-private-items` |
| Custom JSON target specs on stable | destabilized (needs `-Z unstable-options`) | 1.95 | a built-in target, or nightly |
| `-Csoft-float` | removed | 1.96 | a soft-float target triple |
| `#[unsafe(no_mangle)]` on generic items (`no_mangle_generic_items`) | hard error | 1.99 | non-generic `extern "C"` shim calling the generic fn |
| `lib.plugin` key in `Cargo.toml` | removed | cargo 1.81 | `proc-macro = true` crates |
| `box` patterns (`let box x = b;`) | hard error (syntax removed) | 1.100 | match on `*boxed` or `.as_deref()` |

Lints escalated to deny-by-default, plus new 1.100 lints (verified with `rustc -W help` on 1.100.1):

| Item | Status | Since | Replacement |
|---|---|---|---|
| `dangerous_implicit_autorefs` (autoref through `*raw_ptr`) | deny lint | 1.89 | explicit `&(*ptr)` / `&mut (*ptr)` inside `unsafe` |
| `semicolon_in_expressions_from_macros` | deny lint | 1.91 | remove the trailing `;` in the macro arm |
| `never_type_fallback_flowing_into_unsafe` | deny lint | 1.92 | annotate the type (`::<()>` / `let x: () = ...`) |
| `dependency_on_unit_never_type_fallback` | lint removed (fallback is `!` on all editions) | 1.100 | delete `allow`/`deny` of it; name the type where `()` was assumed |
| `deref_nullptr` | deny lint | 1.93 | never dereference null; use `Option<NonNull<T>>` |
| `uninhabited_static` (now also in dependencies) | deny lint | 1.96 | `static` of an inhabited type |
| `invalid_runtime_symbol_definitions` (redefining `memcpy`, `strlen`, ...) | deny lint | 1.98 | rename the symbol |
| `aligned_fields_in_packed` (`repr(align)` type inside `repr(packed)`) | deny lint (was a hard error) | 1.100 | drop `align` from the nested type or `packed` from the container |
| `repeated_reprs` (`#[repr(C)] #[repr(C)]`) | warn lint | 1.100 | one `#[repr(..)]` listing every hint |
| `dropping_references`, `dropping_copy_types`, `undropped_manually_drops` now also check `drop_in_place` | warn / deny lint | 1.100 | `ManuallyDrop::drop` / `into_inner`; delete the no-op call |

## Deprecated std APIs

| Item | Status | Since | Replacement |
|---|---|---|---|
| `std::i32::MAX`, `std::u8::MIN`, `std::f64::EPSILON` (legacy numeric modules) | deprecated (warns) | 1.99 (fully) | `i32::MAX`, `u8::MIN`, `f64::EPSILON` |
| `std::char::MAX`, `std::char::from_u32`, `std::char::decode_utf16`, ... | deprecated-in-future (`deprecated_in_future`, allow-by-default) | 1.97 (announced) | `char::MAX`, `char::from_u32`, `char::decode_utf16` |
| Manual `Eq::assert_receiver_is_total_eq` impls | deprecated (warns) | 1.95 | `#[derive(Eq)]` or an empty `impl Eq for T {}` |
| `mem::uninitialized` | deprecated | 1.39 | `MaybeUninit<T>` |
| `try!(expr)` | deprecated | 1.39 | `expr?` |
| `Error::description` | deprecated | 1.42 | `Display` impl / `to_string()` |
| `Error::cause` | deprecated | 1.33 | `Error::source` |
| `sync::ONCE_INIT` | deprecated | 1.38 | `Once::new()` |
| `Atomic*::compare_and_swap` | deprecated | 1.50 | `compare_exchange` / `compare_exchange_weak` |
| `Atomic*::fetch_update` | deprecated | 1.99 | `Atomic*::try_update` (since 1.95; same signature); `update` when the closure always succeeds |
| `atomic::spin_loop_hint` | deprecated | 1.51 | `std::hint::spin_loop` |
| `str::trim_left` / `trim_right` (and `_matches`) | deprecated | 1.33 | `trim_start` / `trim_end` |
| `PanicInfo` in panic hooks | renamed | 1.81 | `std::panic::PanicHookInfo` |

Note: `std::env::home_dir` is not deprecated in 1.100.1 (its Windows behavior was fixed in 1.85).

## Edition-2024 changes that break or warn on older code

| Item | Status | Since | Replacement |
|---|---|---|---|
| `&STATIC_MUT` / `&mut STATIC_MUT` (`static_mut_refs`) | deny lint in 2024 (warn in older editions) | 1.85 | atomics, `Mutex`, `OnceLock`, `LazyLock`; `&raw const`/`&raw mut` for FFI |
| `extern "C" { ... }` without `unsafe` | error in 2024 | 1.85 | `unsafe extern "C" { ... }` with `safe`/`unsafe` items |
| `#[no_mangle]`, `#[export_name]`, `#[link_section]` | error in 2024 | 1.85 | `#[unsafe(no_mangle)]` etc. |
| `std::env::set_var` / `remove_var` as safe calls | error in 2024 | 1.85 | set env before spawning threads, inside `unsafe { }` with a `// SAFETY:` note; prefer passing config explicitly |
| Unsafe ops in `unsafe fn` body without a block (`unsafe_op_in_unsafe_fn`) | warn in 2024 | 1.85 | wrap each op in `unsafe { }` with `// SAFETY:` |
| `gen` as an identifier | reserved keyword in 2024 | 1.85 | `r#gen` or rename |
| `expr` fragment no longer excludes `const {}` / `_` | behavior change in 2024 | 1.85 | `expr_2021` where the old matching is needed (1.83+) |
| Never-type fallback to `()` | falls back to `!` in 2024; on every edition since 1.100 | 1.85 | annotate the type explicitly |
| `if let` scrutinee temporaries live through `else` | dropped before `else` in 2024 | 1.85 | rely on new order; use `match` to keep the old one |
| Tail-expression temporaries outlive block locals | dropped before locals in 2024 | 1.85 | rely on new order; bind to a `let` if a temporary must live longer |
| `impl Trait` return capturing only named lifetimes | captures all in-scope lifetimes in 2024 | 1.85 | `+ use<..>` to narrow (1.82) |
| `mut`/`ref`/`&` in patterns under default binding mode | error in 2024 (reserved) | 1.85 | write the fully explicit pattern |
| `box_slice.into_iter()` yielding `&T` | yields `T` in 2024 | 1.85 | `.iter()` for references |
| Cargo `default_features`, `dev_dependencies`, `build_dependencies`, `crate_type`, `proc_macro` | error in 2024 manifests | 1.85 | dash form: `default-features`, `dev-dependencies`, ... |

Details and `cargo fix --edition` mechanics: `references/versions/editions.md`.

## Crates replaced by std

| Item | Status | Since | Replacement |
|---|---|---|---|
| `once_cell::sync::OnceCell` / `unsync::OnceCell` | std equivalent | 1.70 | `std::sync::OnceLock` / `std::cell::OnceCell` |
| `once_cell::sync::Lazy`, `lazy_static!` | std equivalent | 1.80 | `std::sync::LazyLock` / `std::cell::LazyCell` |
| `cfg-if` | std equivalent | 1.95 | `cfg_select!` |
| `async-trait` (static dispatch) | std equivalent | 1.75 | native `async fn` in traits; keep `async-trait` (or a boxed-future method) only for `dyn Trait` |
| `static_assertions::const_assert!` | std equivalent | 1.79 | `const { assert!(...) }` / `const _: () = assert!(...);` (1.57) |
| `memoffset::offset_of!` | std equivalent | 1.77 | `core::mem::offset_of!` (nested fields 1.82) |
| `matches` crate | std equivalent | 1.42 | `matches!` |
| `itertools::repeat_n` | std equivalent | 1.82 | `std::iter::repeat_n` |
| `num_cpus::get` | std equivalent | 1.59 | `std::thread::available_parallelism` |
| `atty` / `is-terminal` | std equivalent | 1.70 | `std::io::IsTerminal` |
| `crossbeam::scope` (scoped threads only) | std equivalent | 1.63 | `std::thread::scope` |
| `fs2` / `fs4` file locks | std equivalent | 1.89 | `File::lock`, `lock_shared`, `try_lock`, `unlock` |
| `os_pipe` | std equivalent | 1.87 | `std::io::pipe` |
| `backtrace` crate (capture/print only) | std equivalent | 1.65 | `std::backtrace::Backtrace` |
| `assert_matches` crate | std equivalent | 1.96 | `use std::assert_matches;` then `assert_matches!(..)` |
| `scopeguard::guard` (value + closure on drop) | std equivalent | 1.100 | `std::mem::DropGuard::new(value, \|v\| ..)`; `DropGuard::dismiss` disarms |
| `allocator-api2` (`Box` / `Vec` only) | std equivalent | 1.100 | `std::alloc::{Allocator, Global}` with `Box::new_in` / `Vec::new_in` |

## Clippy renames and moves; deprecated Cargo keys

| Item | Status | Since | Replacement |
|---|---|---|---|
| `clippy::needless_if` | renamed | 1.93 | `clippy::needless_ifs` |
| `clippy::collapsible_else_if` | moved `style` -> `pedantic` | 1.94 | enable via `pedantic` if wanted |
| `clippy::nonminimal_bool` | moved `complexity` -> `pedantic` | 1.97 | enable via `pedantic` if wanted |
| `clippy::from_iter_instead_of_collect` | deprecated/removed | 1.98 | delete from lint config |
| Cargo underscore keys (`default_features`, `dev_dependencies`, ...) | warn before 2024; error in 2024 | 1.85 | dash form |
| `cargo login <token>` argument | deprecated | 1.86 | `cargo login` reading stdin |

## Never emit on stable 1.100.1

Every item here is still unstable and needs `#![feature]` (error E0658 on stable). Items that became stable in 1.100
(`!` in type positions, `Allocator` and `Box`/`Vec` `new_in`, `extern "custom"`, `DropGuard`, `Vec::from_fn`,
`Box::map`, `trim_prefix`, `[lints.cargo]`, dependency cooldowns, ...) are available once the project's MSRV is at
least 1.100; below that, take the fallback from `references/versions/feature-matrix.md`.

| Item | Status | Since | Replacement |
|---|---|---|---|
| specialization / `min_specialization` | unstable | - | separate traits, or a helper trait per concrete type |
| `gen` blocks, coroutines | unstable | - | hand-written `Iterator`; `std::iter::from_fn` |
| `try` blocks, `try_trait_v2` (custom `?`) | unstable | - | an immediately-called closure or a helper `fn` returning `Result` |
| return-type notation (`T::method(..): Send`) | unstable | - | `-> impl Future<Output = T> + Send` in the trait signature |
| `type X = impl Trait` (TAIT), `impl Trait` in associated types | unstable | - | a named type, `Box<dyn Trait>`, or generics |
| `impl Trait` in `let` bindings | unstable | - | concrete type or inference |
| `const_trait_impl` (`const` trait methods) | unstable | - | inherent `const fn` |
| `arbitrary_self_types` | unstable | - | `self: Box<Self>` / `Rc<Self>` / `Arc<Self>` / `Pin<P>` only |
| default field values (`struct S { a: i32 = 0 }`) | unstable | - | `impl Default` / builder |
| `f16`, `f128` | unstable | - | `f32` / `f64` |
| `super let`, `ergonomic_clones`, `pin_ergonomics` | unstable | - | explicit `let`, `.clone()`, `pin!` / `Box::pin` |
| `async fn` in `dyn Trait` | unstable | - | method returning `Pin<Box<dyn Future<Output = T> + Send + '_>>` |
| deref patterns, `async_drop`, explicit tail calls (`become`) | unstable | - | match on `.as_deref()`; explicit async close method; loops |
| `macro_metavar_expr` (`${count(..)}`), attribute/derive `macro_rules!`, `decl_macro` (`macro`) | unstable | - | `macro_rules!` with recursion; proc macros |
| `derive(CoercePointee)` | unstable | - | concrete smart pointer types |
| `generic_const_exprs`, `adt_const_params` | unstable | - | integer/bool/char const params; associated consts |
| `trait_alias`, `negative_impls`, `auto_traits` | unstable | - | supertrait + blanket impl; `PhantomData<*const ()>` to opt out of `Send`/`Sync` |
| `async_iterator`, `portable_simd` | unstable | - | `futures::Stream`; `std::arch` intrinsics or scalar code |
| cargo `-Zscript` (single-file packages), public/private deps, `-Zbuild-std` | unstable | - | regular package; none; prebuilt std |
| `Rc::new_in`, `Arc::new_in`, `BTreeMap::new_in` and other collection allocator constructors (`allocator_ext`) | unstable | - | `Box` / `Vec` `new_in` only; arena crate |
| `const` `DropGuard::new`, `const` `Vec::new_in` | unstable | - | runtime construction |

## Sources

- https://doc.rust-lang.org/stable/releases.html
- https://doc.rust-lang.org/edition-guide/rust-2024/index.html
- https://doc.rust-lang.org/rustc/lints/listing/deny-by-default.html
- https://doc.rust-lang.org/unstable-book/
- https://doc.rust-lang.org/std/index.html
- https://github.com/rust-lang/rust-clippy/blob/master/CHANGELOG.md
- https://doc.rust-lang.org/cargo/reference/manifest.html

Verified against Rust 1.100.1 on 2026-12-03.
