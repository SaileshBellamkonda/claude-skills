# Build scripts (build.rs)

When a build script is the right tool, the `cargo::` directive set, the inputs Cargo provides, and the determinism and
check-cfg rules that keep it safe.

Applies to: Cargo 1.85-1.100.1, edition 2024 (`cargo::` syntax needs 1.77; `cargo::error` needs 1.84).

## Contents

- When to use one
- Skeleton
- Directives
- Inputs
- check-cfg and `unexpected_cfgs`
- `links`, `-sys` crates, overrides
- Determinism rules
- Performance notes

## When to use one

Default: avoid a build script unless one of these applies; project conventions win.

| Need | Use a build script? |
| --- | --- |
| Compile or link C/C++ (the `cc` crate) or probe system libraries | Yes |
| Generate Rust from a spec (protobuf, bindings via `bindgen`/`cbindgen`) | Yes, or check generated code in and regenerate in CI |
| Detect target facts and emit a `cfg` | Yes, via `CARGO_CFG_*` (never `cfg!` in the script: it describes the host) |
| Embed a version or commit string | Yes, with `rerun-if-changed` on the source (for example `.git/HEAD`) |
| Turn code on or off | No: use a Cargo feature or `#[cfg(target_*)]` |
| Reuse generic code | No: a proc macro, `macro_rules!`, or a plain library |
| Download or fetch anything | No: builds must work offline (see Determinism) |

## Skeleton

Template: `assets/templates/build.rs.template`. A fuller script exercising the common directives:

```rust
use std::{env, fs, path::PathBuf};

fn main() {
    println!("cargo::rerun-if-changed=build.rs");
    println!("cargo::rerun-if-env-changed=MY_CRATE_MODE");
    println!("cargo::rustc-check-cfg=cfg(my_crate_wide_pointers)");
    println!("cargo::rustc-check-cfg=cfg(my_crate_mode, values(\"fast\", \"slow\"))");

    // Target facts come from CARGO_CFG_*, not from cfg! (which describes the host running this script).
    if env::var("CARGO_CFG_TARGET_POINTER_WIDTH").is_ok_and(|w| w == "64") {
        println!("cargo::rustc-cfg=my_crate_wide_pointers");
    }

    let mode = env::var("MY_CRATE_MODE").unwrap_or_else(|_| "fast".into());
    if mode != "fast" && mode != "slow" {
        println!("cargo::error=MY_CRATE_MODE must be fast or slow, got {mode}");
        return;
    }
    println!("cargo::rustc-cfg=my_crate_mode=\"{mode}\"");
    println!("cargo::rustc-env=MY_CRATE_BUILD_MODE={mode}");

    // Generated files go under OUT_DIR and are included with include!(concat!(env!("OUT_DIR"), "/generated.rs")).
    let out = PathBuf::from(env::var_os("OUT_DIR").expect("set by Cargo"));
    fs::write(out.join("generated.rs"), "pub const GENERATED: u32 = 7;\n").expect("write generated.rs");
}
```

Place `build.rs` beside `Cargo.toml` (auto-detected; `build = "path.rs"` renames it, `build = false` disables
detection). Build dependencies go in `[build-dependencies]` and are not visible to the crate itself. A failing script
exits non-zero or prints `cargo::error=`; the build stops after the script finishes.

## Directives

The `cargo::KEY=VALUE` form needs Cargo 1.77; below that use single-colon `cargo:KEY=VALUE`. Order matters for linker
arguments: put a library's `rustc-link-lib` after the objects that need it.

| Directive | Effect |
| --- | --- |
| `cargo::rerun-if-changed=PATH` | Re-run when the file (or anything in the directory) changes by mtime. Emit `build.rs` itself to say "never re-run otherwise". |
| `cargo::rerun-if-env-changed=VAR` | Re-run when the variable changes. Not needed for variables the crate reads with `env!` / `option_env!`. |
| `cargo::rustc-cfg=KEY[="VALUE"]` | Enable a `cfg` for this package. Cannot enable features or optional dependencies. |
| `cargo::rustc-check-cfg=cfg(NAME[, values(...)])` | Declare a cfg as expected (since 1.80); required for every custom cfg. |
| `cargo::rustc-env=VAR=VALUE` | Set an environment variable visible to `env!` in this crate. |
| `cargo::rustc-link-lib=[KIND[:MODIFIERS]=]NAME` | Link a native library (`static`, `dylib`, `framework`); applied to the library target (all targets if there is none). |
| `cargo::rustc-link-search=[KIND=]PATH` | Add a library search path (`native`, `dependency`, `crate`, `framework`, `all`). |
| `cargo::rustc-link-arg[-bin=NAME\|-bins\|-tests\|-examples\|-benches\|-cdylib]=FLAG` | Pass a linker flag to selected targets. |
| `cargo::rustc-flags=-l.. -L..` | Legacy combined form of the two above. |
| `cargo::warning=MSG` | Show a warning (path dependencies only unless `-vv`). |
| `cargo::error=MSG` | Fail the build after the script ends (since 1.84). |
| `cargo::metadata=KEY=VALUE` | Pass a value to dependents' build scripts as `DEP_<LINKS>_<KEY>`; needs `links`. |

stdout is hidden unless the build fails or `-vv` is passed; stderr goes to a log file in the build directory.

## Inputs

All inputs arrive as environment variables; the working directory is the package root.

| Variable | Meaning |
| --- | --- |
| `OUT_DIR` | The only place to write; not cleaned between builds, so do not assume it is empty |
| `TARGET`, `HOST` | Target and host triples (build native code for `TARGET`) |
| `CARGO_CFG_<NAME>` | Target cfg, e.g. `CARGO_CFG_TARGET_OS`, `_TARGET_ARCH`, `_TARGET_POINTER_WIDTH`, `_TARGET_FEATURE`, `_UNIX`; `CARGO_CFG_DEBUG_ASSERTIONS` follows the profile (since 1.93) |
| `CARGO_FEATURE_<NAME>` | Present for each enabled feature (uppercase, `-` -> `_`) |
| `CARGO_MANIFEST_DIR`, `CARGO_MANIFEST_PATH` (since 1.83), `CARGO_MANIFEST_LINKS` | Package location and `links` value |
| `CARGO_PKG_*` | Name, version, `CARGO_PKG_RUST_VERSION`, and so on |
| `OPT_LEVEL`, `DEBUG`, `PROFILE` | Profile facts; prefer `OPT_LEVEL`/`DEBUG` over `PROFILE` (which is only `debug` or `release`) |
| `CARGO_ENCODED_RUSTFLAGS` | The rustflags in use, separated by `0x1f` (`RUSTFLAGS` is not forwarded) |
| `RUSTC`, `RUSTDOC`, `RUSTC_LINKER`, `NUM_JOBS`, `CARGO_MAKEFLAGS` | Tool paths and jobserver data |
| `DEP_<LINKS>_<KEY>` | Metadata from a direct dependency's script |

For a typed wrapper over these variables and directives, the `build-rs` crate (maintained in the Cargo repository)
avoids hand-written strings; pin it through the workspace table like any dependency.

## check-cfg and `unexpected_cfgs`

Cargo always passes `--check-cfg` (since 1.80), so an undeclared custom cfg triggers `unexpected_cfgs`. Declare it from
the script (as above), or, for cfgs set by `RUSTFLAGS` or tools, in the manifest:

```toml
[lints.rust]
unexpected_cfgs = { level = "warn", check-cfg = ['cfg(my_flag)', 'cfg(my_mode, values("a", "b"))'] }
```

Declare every possible value, whichever are enabled this time, and keep `rustc-check-cfg` next to the `rustc-cfg` it
covers. In a workspace put the entry in `[workspace.lints.rust]` (`references/cargo/lints-config.md`). `docsrs` is
already an expected cfg name.

## `links`, `-sys` crates, overrides

- `links = "foo"` (package key) declares ownership of the native library `foo`; at most one package per `links` value may
  exist in a graph, and the package must have a build script that emits `rustc-link-lib`.
- Convention: `foo-sys` carries raw declarations and the probe-or-build logic; a safe `foo` crate sits on top.
- A config table `[target.<triple>.<links>]` (keys `rustc-link-lib`, `rustc-link-search`, `rustc-cfg`, `rustc-env`, plus
  custom metadata keys) replaces the script for that `links` value: the script is neither compiled nor run. Use it to
  point at a prebuilt library in a controlled environment.

## Determinism rules

- Read only Cargo-provided inputs (`CARGO_CFG_*`, features, `OUT_DIR`, declared env vars); same inputs, same output.
- No network access, no wall-clock timestamps, no reads outside the package and `OUT_DIR`; use `rerun-if-env-changed`
  for any other environment variable consulted.
- Write only under `OUT_DIR`; never modify the source tree.
- Every script emits at least one `rerun-if-*` directive; with none, Cargo re-runs it after any change in the package.
- Do not use `cfg!`/`#[cfg]` to learn the target (cross-compiles would report the host).
- Treat a build script and its dependencies as code that runs with the developer's privileges at build time; review
  new `build-dependencies` as such (`references/cargo/supply-chain-security.md`).

## Performance notes

- Build scripts compile with `opt-level = 0` by default (`[profile.*.build-override]`); raise it only for a script that
  itself does heavy work.
- A missing `rerun-if-*` makes the crate (and everything downstream) rebuild after any file edit: the most common
  avoidable rebuild.
- A `cc` build recompiles C sources only when inputs change; with its `parallel` feature the `cc` crate coordinates
  through Cargo's jobserver instead of oversubscribing CPUs.
- Prefer a checked-in generated file plus a CI regeneration check over running `bindgen` or a protobuf compiler in every
  build when the inputs rarely change.

## Sources

- https://doc.rust-lang.org/cargo/reference/build-scripts.html
- https://doc.rust-lang.org/cargo/reference/build-script-examples.html
- https://doc.rust-lang.org/cargo/reference/environment-variables.html#environment-variables-cargo-sets-for-build-scripts
- https://doc.rust-lang.org/rustc/check-cfg/cargo-specifics.html
- https://doc.rust-lang.org/cargo/CHANGELOG.html

Verified against Rust 1.100.1 on 2026-12-03.
