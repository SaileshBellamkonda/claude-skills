# Rust from Python and Node.js

Exposing Rust to Python (PyO3 + maturin), Node.js (napi-rs) and many languages (UniFFI) with current APIs.

Applies to: Rust 1.85-1.100.1, edition 2024; PyO3 0.30.1, maturin 1.16.0, napi 3.16.3 / napi-derive 3.7.2, UniFFI 0.33.0.
Optional add-on reference.

## Contents

- Choosing a binding tool
- PyO3 (Python)
- maturin (build and publish)
- napi-rs (Node.js)
- UniFFI
- Safety notes
- Sources

## Choosing a binding tool

| Target | Default | Why |
|---|---|---|
| Python | PyO3 + maturin | native Python extension modules; wheels via maturin |
| Node.js / Bun / Deno (Node-API) | napi-rs | Node-API (ABI-stable), generates `.d.ts` |
| Kotlin, Swift, Python, Ruby from one API | UniFFI | one proc-macro interface, generated bindings |
| C / C++ | `cbindgen` / `cxx` | see `references/language/ffi.md` |
| Browser | `wasm-bindgen` | see `references/interop/wasm.md` |

All of these are 0.x or fast-moving: pin exact versions and read the changelog on each bump (pre-1.0 minors can
break). Keep the Rust core in a plain library crate and put the binding in a thin separate crate, so the core stays
testable without Python or Node.

## PyO3 (Python)

Use the `Bound` API: `Bound<'py, T>` is a GIL-bound smart pointer, `Python<'py>` is the token proving the interpreter is
attached. Take plain Rust types in `#[pyfunction]` arguments (conversion is automatic); take `&Bound<'_, PyAny>` only
for dynamic Python objects. Module declaration is a `#[pymodule] mod` with `#[pymodule_export]` (shown below) or the
function form `fn m(m: &Bound<'_, PyModule>) -> PyResult<()>` with `m.add_function(wrap_pyfunction!(f, m)?)?`.

```rust
use pyo3::exceptions::PyValueError;
use pyo3::prelude::*;

/// Adds two numbers; raises ValueError on overflow.
#[pyfunction]
fn add(a: u32, b: u32) -> PyResult<u32> {
    a.checked_add(b).ok_or_else(|| PyValueError::new_err("overflow"))
}

#[pyclass]
struct Counter {
    #[pyo3(get)]
    n: u64,
}

#[pymethods]
impl Counter {
    #[new]
    fn new() -> Self {
        Counter { n: 0 }
    }
    fn incr(&mut self) {
        self.n += 1;
    }
}

/// Releases the interpreter lock around pure-Rust work.
#[pyfunction]
fn heavy(py: Python<'_>, n: u64) -> u64 {
    py.detach(|| (0..n).sum())
}

#[pymodule]
mod mylib {
    #[pymodule_export]
    use super::{add, heavy, Counter};
}
```

Error conversion: implement `From<MyError> for PyErr` and return `Result<T, MyError>` from a `#[pyfunction]`; `?` then
raises the Python exception.

```rust
use pyo3::exceptions::PyOSError;
use pyo3::prelude::*;

#[derive(Debug)]
enum MyError {
    Io(std::io::Error),
}

impl From<MyError> for PyErr {
    fn from(e: MyError) -> PyErr {
        match e {
            MyError::Io(e) => PyOSError::new_err(e.to_string()),
        }
    }
}

#[pyfunction]
fn read_len(path: &str) -> Result<usize, MyError> {
    Ok(std::fs::read(path).map_err(MyError::Io)?.len())
}
```

- `Python::attach(|py| ..)` (embedding or callbacks from foreign threads) and `py.detach(|| ..)` (release for long
  Rust work) are the current names, renamed from `with_gil` / `allow_threads` in 0.26 (free-threaded Python support).
- 0.30 changed `#[pyclass]` to not implement `FromPyObject` by default: opt in per class with
  `#[pyclass(from_py_object)]` when the class is extracted by value. Everything deprecated in 0.28 was
  removed, and Python 3.8 support was dropped.
- `abi3`: enable the `abi3-pyXY` feature (XY = the oldest Python you support; PyO3 documents the lowest allowed) to
  build one wheel for all newer Python versions (stable ABI); costs some speed and APIs. Without it, build one wheel
  per Python minor.
- On 0.27+ do not enable `extension-module` by hand with maturin; the build tool sets it.
- Releasing the lock: the closure passed to `detach` must not touch Python objects; data must be `Send` (`Ungil`).

## maturin (build and publish)

`pyproject.toml` (the build backend is maturin; the Python package metadata lives here):

```toml
[build-system]
requires = ["maturin>=1.0,<2.0"]
build-backend = "maturin"

[project]
name = "mylib"
requires-python = ">=3.10"

[tool.maturin]
module-name = "mylib._native"   # optional: put the extension inside a Python package
```

| Command | Use |
|---|---|
| `maturin new -b pyo3 mylib` | scaffold a PyO3 project |
| `maturin develop` (add `--release` for speed tests) | build and install into the ACTIVE virtualenv (create one first) |
| `maturin build` | write wheels to `target/wheels/` (builds from `pyproject.toml` are release mode) |
| `maturin build --sdist` / `maturin sdist` | source distribution (same files as `cargo package`) |
| `maturin build --target aarch64-unknown-linux-gnu --zig` | cross-compile; `--zig` enforces the manylinux version |
| `uv publish` / `twine upload target/wheels/*` | upload to PyPI (maturin docs' workflows use `uv publish --trusted-publishing always`) |

Linux wheels for PyPI need manylinux compliance: build in a manylinux image, with `--zig`, or with the official
`maturin-action` GitHub Action (e.g. `manylinux: 2014`). Use PyPI trusted publishing instead of long-lived tokens.

## napi-rs (Node.js)

Add `napi` and `napi-derive` as dependencies, `napi-build` as a build dependency with `napi_build::setup()` in
`build.rs`, and `crate-type = ["cdylib"]`. Scaffold with `npx @napi-rs/cli new <name>` (add `--no-interactive` in CI);
the generated `build` script runs `napi build` and emits the `.node` addon, a JS loader (`index.js`) and TypeScript
declarations (`index.d.ts`). `#[napi]` exports functions/classes; `#[napi(object)]` marks plain data structs.

```rust
use napi::bindgen_prelude::*;
use napi_derive::napi;

#[napi]
pub fn sum(a: u32, b: u32) -> u32 {
    a + b
}

#[napi(object)]
pub struct Options {
    pub name: String,
    pub retries: Option<u32>,
}

#[napi]
pub fn describe(opts: Options) -> Result<String> {
    if opts.name.is_empty() {
        return Err(Error::new(Status::InvalidArg, "name must not be empty"));
    }
    Ok(format!("{}:{}", opts.name, opts.retries.unwrap_or(0)))
}

#[napi]
pub struct Counter {
    n: u32,
}

#[napi]
impl Counter {
    #[napi(constructor)]
    pub fn new() -> Self {
        Counter { n: 0 }
    }
    #[napi]
    pub fn incr(&mut self) -> u32 {
        self.n += 1;
        self.n
    }
}
```

- napi v3 is the current major (napi-rs CLI `@napi-rs/cli` 3.x): follow the v2 to v3 migration notes on napi.rs when
  upgrading older projects.
- Async functions and Tokio integration need the matching crate features (see the napi-rs docs); never block the Node event
  loop in a sync `#[napi]` function: make it `async` or run it on a worker.

## UniFFI

UniFFI generates Kotlin, Swift, Python and Ruby bindings from one Rust API declared with proc macros; no `.udl` file is
needed for new code. Call `uniffi::setup_scaffolding!()` once in the crate root, annotate with `#[uniffi::export]`,
`#[derive(uniffi::Record)]` and `#[derive(uniffi::Error)]`, and generate bindings with the `uniffi-bindgen` CLI from the
built library. 0.x minors can break: pin it.

```rust
uniffi::setup_scaffolding!();

#[derive(uniffi::Record)]
pub struct Point {
    pub x: f64,
    pub y: f64,
}

#[derive(Debug, thiserror::Error, uniffi::Error)]
pub enum MathError {
    #[error("division by zero")]
    DivByZero,
}

#[uniffi::export]
pub fn dist(a: Point, b: Point) -> f64 {
    ((a.x - b.x).powi(2) + (a.y - b.y).powi(2)).sqrt()
}

#[uniffi::export]
pub fn div(a: i32, b: i32) -> Result<i32, MathError> {
    a.checked_div(b).ok_or(MathError::DivByZero)
}
```

## Safety notes

- A Rust panic must not unwind across the language boundary: PyO3 and napi-rs catch it and convert it to a Python /
  JS exception; since 1.81 a panic escaping an `extern "C"` function aborts. Prefer returning errors.
- `panic = "abort"` makes every panic kill the host process (Python/Node): do not use it for extension modules.
- Never hand out references into Rust data that Python/JS can keep after the owner is dropped: use owned copies,
  `Py<T>`/reference-counted handles, or `#[pyclass]` objects owned by the interpreter.
- Validate and bound every input from the host language (length, ranges, UTF-8); the host is untrusted data.
- Long Rust work: release the lock (`py.detach`) or move it off the event loop, and make cancellation cooperative.
- Keep `unsafe` out of the binding crate; pin the toolchain and binding crate versions; use trusted publishing.

## Sources

- https://pyo3.rs/
- https://www.maturin.rs/
- https://napi.rs/
- https://mozilla.github.io/uniffi-rs/

Verified against Rust 1.100.1, pyo3 0.30.1, maturin 1.16.0, napi 3.16.3, napi-derive 3.7.2, uniffi 0.33.0 on 2026-12-03.
