# FFI (foreign function interface)

Calling C from Rust and Rust from C: extern blocks, exported symbols, layout, strings, callbacks, ownership, panics
and linking.

Applies to: Rust 1.85-1.100.1, edition 2024 (notes for 2021).

## Contents

- Defaults
- Declaring foreign functions
- Exporting Rust functions
- Panics and unwinding
- Layout: `repr(C)` and `repr(transparent)`
- Strings and `c_char`
- C-variadic functions
- `extern "custom"` (since 1.100)
- Callbacks and user data
- Ownership across the boundary
- Binding generators
- Linking

## Defaults

- Generate declarations with `bindgen` (C -> Rust) or `cbindgen` (Rust -> C) instead of hand-writing large headers;
  use `cxx` for C++. Project conventions win.
- Keep raw FFI in a `-sys` crate or a private `ffi` module; expose a safe wrapper with owned types, `Result`, and
  `Drop`.
- Only `#[repr(C)]`/`#[repr(transparent)]` types, primitives, raw pointers, `Option<&T>`, `Option<NonNull<T>>`,
  `Option<extern "C" fn>` cross the boundary.
- Whoever allocates frees: export a `*_free` function for every Rust-allocated object handed to C.

## Declaring foreign functions

Edition 2024 requires `unsafe extern` (since 1.82; optional in 2021). Mark items `safe` when calling them cannot
cause UB for any argument values; everything else stays `unsafe`.

```rust
use std::ffi::{c_char, c_int, CStr};

unsafe extern "C" {
    safe fn abs(x: c_int) -> c_int;
    fn strlen(s: *const c_char) -> usize; // `unsafe` by default inside the block
}

pub fn c_abs(x: i32) -> i32 {
    abs(x)
}

pub fn c_len(s: &CStr) -> usize {
    // SAFETY: `s` is a valid NUL-terminated string for the duration of the call.
    unsafe { strlen(s.as_ptr()) }
}
```

`extern` blocks without an ABI string warn (`missing_abi`, since 1.86): write `"C"` (or `"system"` for Win32).

## Exporting Rust functions

```rust
use std::ffi::c_int;

/// Adds two numbers; callable from C as `int contoso_add(int, int)`.
#[unsafe(no_mangle)]
pub extern "C" fn contoso_add(a: c_int, b: c_int) -> c_int {
    a.wrapping_add(b)
}
```

- `#[unsafe(no_mangle)]` / `#[unsafe(export_name = "..")]` / `#[unsafe(link_section = "..")]` (since 1.82; the
  bare forms are errors in edition 2024). The `unsafe` marks that symbol collisions are the author's responsibility.
- Generic functions cannot be `no_mangle` (hard error `no_mangle_generic_items`, since 1.99); export a concrete shim.
- Do not define symbols the runtime owns (`memcpy`, `strlen`, POSIX functions): `invalid_runtime_symbol_definitions`
  is deny-by-default (since 1.98).
- Prefix exported names (`contoso_*`) to avoid collisions; build as `crate-type = ["cdylib"]` or `["staticlib"]`.

## Panics and unwinding

| ABI | A Rust panic reaching the boundary | Foreign exception entering Rust |
|---|---|---|
| `extern "C"` | aborts the process (since 1.81) | UB |
| `extern "C-unwind"` | unwinds into the caller | allowed to unwind through Rust frames |

Default: keep `extern "C"` and convert panics to error codes at every exported entry point.

```rust
use std::ffi::c_int;
use std::panic::{catch_unwind, AssertUnwindSafe};

#[unsafe(no_mangle)]
pub extern "C" fn contoso_process(x: c_int) -> c_int {
    match catch_unwind(AssertUnwindSafe(|| process(x))) {
        Ok(v) => v,
        Err(_) => -1, // report failure instead of aborting
    }
}

fn process(x: c_int) -> c_int {
    assert!(x >= 0, "negative input");
    x * 2
}
```

## Layout: `repr(C)` and `repr(transparent)`

- `#[repr(C)]` structs and enums match the C layout; field order is preserved. Fieldless enums: also pick the
  integer type (`#[repr(C)]` uses C's `int`; `#[repr(u8)]` etc. fixes it). Never receive a C integer directly as a
  Rust enum: an out-of-range value is UB. Receive the integer and convert with `TryFrom`.
- `#[repr(transparent)]` newtypes are ABI-identical to their one non-trivial field. Since 1.98 a `repr(C)` type, a
  type with private fields, or a `#[non_exhaustive]` type does not count as a trivial extra field.
- `bool` matches C `_Bool`; `char` is not C `char` (use `c_char`); `usize` matches `size_t` on supported targets.

## Strings and `c_char`

| Direction | Type | Notes |
|---|---|---|
| Rust literal -> C | `c"text"` (since 1.77) | `&'static CStr`, NUL-terminated |
| Borrowed C string -> Rust | `CStr::from_ptr(p)` (unsafe) | then `to_str()` (UTF-8 check) or `to_string_lossy()` |
| Owned Rust -> C | `CString::new(s)?` then `.as_ptr()` / `.into_raw()` | fails on interior NUL |
| Owned C-allocated -> Rust | copy, then call the C free function | never `CString::from_raw` on C memory |
| OS strings / paths | `OsStr` / `Path` (`std::os::unix::ffi::OsStrExt`) | not always UTF-8 |

`c_char` is `i8` or `u8` depending on the target (matching the platform C `char` since 1.85); never assume its
signedness. Keep a `CString` alive while C uses its pointer: `CString::new(s)?.as_ptr()` in one expression dangles.

## C-variadic functions

Calling C variadics (`printf`) has always worked from `unsafe extern` declarations ending in `...`. Defining
variadic functions in Rust is stable since 1.99: the `...` parameter binds a `core::ffi::VaList`, read with
`next_arg::<T>()`.

```rust
use std::ffi::c_int;

/// # Safety
/// Callers must pass at least `count` extra arguments of type `c_int`.
#[unsafe(no_mangle)]
pub unsafe extern "C" fn contoso_sum(count: c_int, mut args: ...) -> c_int {
    let mut total = 0;
    for _ in 0..count {
        // SAFETY: the caller guarantees another `c_int` is available.
        total += unsafe { args.next_arg::<c_int>() };
    }
    total
}
```

Forward the list to a `pub unsafe fn v_sum(count: c_int, args: VaList<'_>)` to mirror C's `vprintf` pattern.

## `extern "custom"` (since 1.100)

For assembly entry points whose register convention no ABI string describes. A definition must be `unsafe`,
`#[unsafe(naked)]`, take no parameters and return `()`; Rust cannot call it, only `asm!` can (via `sym`). Not for C
interop (use `extern "C"`). Before 1.100: `global_asm!` with a named symbol.

```rust
#[cfg(target_arch = "x86_64")]
mod inc {
    use std::arch::{asm, naked_asm};

    #[unsafe(naked)]
    unsafe extern "custom" fn increment() {
        naked_asm!("add rax, 1", "ret")
    }

    pub fn bump(mut x: u64) -> u64 {
        // SAFETY: `increment` takes and returns its value in `rax` and clobbers only the flags.
        unsafe { asm!("call {f}", f = sym increment, inout("rax") x) };
        x
    }
}
```

## Callbacks and user data

Pass an `extern "C" fn` plus a `*mut c_void` context; recover the Rust state inside a trampoline.

```rust
use std::ffi::c_void;

pub type Callback = extern "C" fn(ctx: *mut c_void, value: i32);

/// Stand-in for a C function that invokes `cb` for each item.
pub extern "C" fn c_for_each(cb: Callback, ctx: *mut c_void) {
    for v in [1, 2, 3] {
        cb(ctx, v);
    }
}

extern "C" fn trampoline<F: FnMut(i32)>(ctx: *mut c_void, value: i32) {
    // SAFETY: `ctx` is the `&mut F` passed to `c_for_each` below and outlives the call.
    let f = unsafe { &mut *ctx.cast::<F>() };
    f(value);
}

pub fn for_each(mut f: impl FnMut(i32)) {
    fn call<F: FnMut(i32)>(f: &mut F) {
        c_for_each(trampoline::<F>, (f as *mut F).cast());
    }
    call(&mut f);
}
```

## Ownership across the boundary

```rust
pub struct Engine {
    pub hits: u64,
}

#[unsafe(no_mangle)]
pub extern "C" fn contoso_engine_new() -> *mut Engine {
    Box::into_raw(Box::new(Engine { hits: 0 }))
}

/// # Safety
/// `e` must come from `contoso_engine_new` and not be used afterwards; null is ignored.
#[unsafe(no_mangle)]
pub unsafe extern "C" fn contoso_engine_free(e: *mut Engine) {
    if !e.is_null() {
        // SAFETY: per the contract, `e` is a live Box pointer freed exactly once.
        drop(unsafe { Box::from_raw(e) });
    }
}
```

Opaque handles: expose the struct as an incomplete type in the C header. If C may call back after a function
returns, box the state (`Box::into_raw`) and register a destroy callback.

## Binding generators

| Tool | Direction | Default use |
|---|---|---|
| `bindgen` | C headers -> Rust declarations | `build.rs` of a `-sys` crate; allowlist only needed items |
| `cbindgen` | Rust `extern "C"` + `repr(C)` -> C/C++ header | regenerate in CI and fail on drift |
| `cxx` | typed C++ <-> Rust bridge (`#[cxx::bridge]`, `UniquePtr`, `CxxString`) | C++ codebases instead of raw `extern "C"` |

Details and build setups: `references/interop/python-node.md`, `references/interop/wasm.md`.

## Linking

- `#[link(name = "z")]` on an `unsafe extern` block, or in `build.rs`:
  `println!("cargo::rustc-link-lib=z");` and `println!("cargo::rustc-link-search=native=/opt/lib");`
  (the `cargo::` prefix needs Cargo 1.77+; older: `cargo:`).
- Use `pkg-config` / `cc` crates in `build.rs` to find or compile C code; set `links = "z"` in the `-sys` crate's
  manifest so only one crate links the native library.

## Sources

- https://doc.rust-lang.org/reference/items/external-blocks.html
- https://doc.rust-lang.org/reference/abi.html
- https://doc.rust-lang.org/reference/items/functions.html#extern-custom
- https://doc.rust-lang.org/nomicon/ffi.html
- https://doc.rust-lang.org/std/ffi/index.html
- https://doc.rust-lang.org/std/ffi/struct.VaList.html
- https://doc.rust-lang.org/cargo/reference/build-scripts.html#rustc-link-lib
- https://rust-lang.github.io/rust-bindgen/
- https://github.com/mozilla/cbindgen
- https://cxx.rs/

Verified against Rust 1.100.1 on 2026-12-03.
