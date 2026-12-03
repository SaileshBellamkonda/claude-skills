# Rust and WebAssembly

Targets, the build flow (wasm-bindgen, wasm-pack, trunk), size optimization and the 1.89/1.96/1.100 target changes.

Applies to: Rust 1.85-1.100.1, edition 2024; wasm-bindgen 0.2.130, wasm-pack 0.15.1, trunk 0.22.2, getrandom 0.4.3.
Optional add-on reference.

## Contents

- Targets
- Target changes to know
- Build flow
- wasm-bindgen
- Apps with trunk
- Size optimization
- Randomness (getrandom)
- Pitfalls
- Sources

## Targets

| Target | Tier | Use |
|---|---|---|
| `wasm32-unknown-unknown` | 2 | browser / JS host with wasm-bindgen; no OS APIs; default for web |
| `wasm32-wasip1` | 2 | WASI 0.1 command modules (CLI, run with Wasmtime etc.) |
| `wasm32-wasip2` | 2 | WASI 0.2 (component model) |
| `wasm32-wasip3` | 2 (since 1.100) | WASI 0.3 components with native async; runtime must support WASI 0.3 (Wasmtime, Jco) |
| `wasm32-wasip1-threads` | 2 | WASI 0.1 with threads |
| `wasm32v1-none` | 2 | `no_std`, Wasm 1.0 features only, no imports |
| `wasm64-unknown-unknown` | 3 | experimental memory64 |

`wasm32-wasi` was removed in 1.84: use `wasm32-wasip1`. Install with `rustup target add <target>`. `std` works on the first
five but there are no threads, sockets or a system clock on `wasm32-unknown-unknown`: `std::time::Instant::now()` and
`std::fs` panic or fail there; use host APIs through `web-sys`/`js-sys`. Default features of the unknown target include
bulk-memory and non-trapping float-to-int conversions (since 1.87, LLVM 20); older engines may lack them.

## Target changes to know

| Release | Change | Action |
|---|---|---|
| 1.89 | `extern "C"` on `wasm32-unknown-unknown` has a standards-compliant ABI | rebuild JS/C glue and any hand-written FFI together; old and new objects must not be mixed |
| 1.100 | `wasm32-wasip3` promoted to Tier 2 (`rustup target add wasm32-wasip3`); WASI SDK bumped 33 -> 34 | use it for async-native WASI 0.3 components; per the target docs `std::thread` spawning returns an error until cooperative threads land: do not rely on threads |
| 1.96 | WebAssembly targets no longer pass `--allow-undefined` to the linker | undefined symbols are link errors instead of silent `"env"` imports |
| 1.84 | `wasm32-wasi` removed | switch to `wasm32-wasip1` |

If the old behaviour is really intended (1.96): `RUSTFLAGS=-Clink-arg=--allow-undefined`, or declare the import with
`#[link(wasm_import_module = "env")]` on the extern block. Prefer fixing the missing symbol or declaring the import module.

## Build flow

Default for a library used from JS: `cargo build --target wasm32-unknown-unknown --release` with `crate-type = ["cdylib"]`
(add `"rlib"` if tests/other crates use it), then run the `wasm-bindgen` CLI on the `.wasm`.

```text
rustup target add wasm32-unknown-unknown
cargo install --locked wasm-bindgen-cli          # same version as the wasm-bindgen crate in Cargo.lock
cargo build --target wasm32-unknown-unknown --release
wasm-bindgen --target web --out-dir pkg target/wasm32-unknown-unknown/release/mylib.wasm
# --target: web | bundler | nodejs | deno | no-modules
```

| Tool | Status (2026-12) | Use |
|---|---|---|
| `wasm-bindgen` CLI | active; repo `github.com/wasm-bindgen/wasm-bindgen` (the former rustwasm org was sunset) | the core generator; keep CLI and crate versions equal (0.2.x releases in lockstep) |
| `wasm-pack` 0.15.1 | active again under `github.com/wasm-bindgen/wasm-pack` after a period of uncertainty | convenience wrapper: build + wasm-bindgen + `package.json` + npm publish; `wasm-pack build --target web` |
| `trunk` 0.22.2 | active | build/serve/bundle whole Rust web apps (Yew, Leptos, Dioxus-web, plain) |
| `wasm-opt` (Binaryen) | active | post-link size/speed optimizer |

Pick one: `wasm-pack` if you publish an npm package, the raw `wasm-bindgen` CLI in CI that already has a JS bundler, `trunk`
for an app with an `index.html`. Pin tool versions in CI (`cargo install --locked --version X`) so builds are reproducible.

## wasm-bindgen

`#[wasm_bindgen]` exports Rust functions/structs to JS and imports JS items. `js-sys` binds JavaScript built-ins;
`web-sys` binds Web APIs behind per-type Cargo features (enable only what you use, it is huge). Return
`Result<T, JsError>` to throw a JS `Error`; `JsValue` is the dynamic escape hatch.

```rust
use wasm_bindgen::prelude::*;

#[wasm_bindgen]
extern "C" {
    #[wasm_bindgen(js_namespace = console)]
    fn log(s: &str);
}

/// Exported to JS as `greet`.
#[wasm_bindgen]
pub fn greet(name: &str) -> String {
    log(&format!("greeting {name}"));
    format!("Hello, {name}!")
}

#[wasm_bindgen]
pub struct Counter {
    n: u32,
}

#[wasm_bindgen]
impl Counter {
    #[wasm_bindgen(constructor)]
    pub fn new() -> Counter {
        Counter { n: 0 }
    }
    pub fn incr(&mut self) -> u32 {
        self.n += 1;
        self.n
    }
}

/// Fallible exports return Result<_, JsError>; it becomes a thrown JS Error.
#[wasm_bindgen]
pub fn parse(s: &str) -> Result<u32, JsError> {
    s.parse::<u32>().map_err(|e| JsError::new(&e.to_string()))
}

#[wasm_bindgen]
pub fn title() -> Result<String, JsValue> {
    let window = web_sys::window().ok_or("no window")?;
    let document = window.document().ok_or("no document")?;
    Ok(document.title()) // web-sys features required: Window, Document
}
```

- Structs exported to JS are owned by JS: call `.free()` on the JS side to release Rust memory deterministically.
- Crossing the boundary copies strings and slices; keep hot loops entirely inside Rust and pass coarse-grained data.
- Async: `wasm-bindgen-futures` (0.4.80) turns a Rust `Future` into a JS `Promise` (`#[wasm_bindgen] pub async fn`).
- Test in a browser/Node with `wasm-bindgen-test` (`wasm-pack test --node` or `--headless --chrome`).
- A panic aborts the instance by default: install a panic hook (`console_error_panic_hook`) in debug builds for
  readable errors.

## Apps with trunk

`trunk serve` (dev server with rebuild on change) and `trunk build --release` (bundle to `dist/`). The entry is an
`index.html` containing `<link data-trunk rel="rust" />` next to a binary crate for the app (`wasm32-unknown-unknown`).
Prebuilt `trunk` binaries avoid its high compile MSRV. Configure with `Trunk.toml`.

## Size optimization

Default release profile for wasm (project conventions win), then `wasm-opt`:

```toml
[profile.release]
opt-level = "z"        # or "s"; measure, "3" can be faster and larger
lto = true
codegen-units = 1
panic = "abort"        # also removes unwinding code; wasm has no unwinding by default anyway
strip = "symbols"
```

```text
wasm-opt -Oz -o pkg/app_bg.opt.wasm pkg/app_bg.wasm
twiggy top pkg/app_bg.wasm                 # what takes space (crate twiggy)
```

- `wasm-pack build --release` runs `wasm-opt` for you by default; the raw CLI flow needs the explicit step.
- Avoid `format!`-heavy code, `regex` and big generics; compress at the server (brotli/gzip), which beats any in-binary
  trick.
- Use `wasm32v1-none` or disable default features of dependencies when they pull `std` I/O you do not need.

## Randomness (getrandom)

On `wasm32-unknown-unknown`, `getrandom` (used by `rand`, `uuid`, hash maps' random state in dependencies, many crypto
crates) cannot pick an entropy source by itself. With getrandom 0.4.x enable the `wasm_js` feature in the application
(top-level) crate; it then uses `crypto.getRandomValues` through wasm-bindgen:

```toml
[dependencies]
getrandom = { version = "=0.4.3", features = ["wasm_js"] }
```

Enable it in applications, not libraries (except their tests): a library forcing the feature is a bad default for other
targets. Without it, builds fail or the code returns an "unsupported" error at runtime. The `--cfg getrandom_backend`
RUSTFLAGS is only needed to override the backend (since getrandom 0.3.4 the feature alone is enough). `wasm32-wasip1`/`p2`
work out of the box. Note that this relies on a wasm-bindgen JS host; other hosts need a custom backend.

## Pitfalls

- Missing symbols or unexpected `env` imports after upgrading past 1.96: treat as link errors to fix.
- `Instant`/`SystemTime`, threads and blocking I/O are unavailable or panic on the web target: use `web-time`-style crates
  or `performance.now()` via `web-sys`; use Web Workers for parallelism (needs shared memory flags and nightly `build-std`).
- Binary exports/imports grow with `#[wasm_bindgen]` surface: keep the JS API small.
- Do not trust the host: validate all values coming from JS.

## Sources

- https://doc.rust-lang.org/rustc/platform-support/wasm32-unknown-unknown.html
- https://doc.rust-lang.org/rustc/platform-support/wasm32-wasip3.html
- https://doc.rust-lang.org/rustc/platform-support.html
- https://blog.rust-lang.org/2026/05/28/Rust-1.96.0/
- https://blog.rust-lang.org/2025/08/07/Rust-1.89.0/
- https://wasm-bindgen.github.io/wasm-bindgen/
- https://github.com/wasm-bindgen/wasm-pack
- https://trunkrs.dev/
- https://docs.rs/getrandom/0.4.3/getrandom/

Verified against Rust 1.100.1, wasm-bindgen 0.2.130, wasm-pack 0.15.1, trunk 0.22.2, getrandom 0.4.3 on 2026-12-03.
