# Toolchains, MSRV, and targets

Pinning the compiler with rustup and `rust-toolchain.toml`, choosing and verifying a minimum supported Rust version
(MSRV), and what changed for build targets between 1.85 and 1.100.

Applies to: Rust 1.85-1.100.1, rustup 1.29, edition 2024 (notes for 2021).

## Contents

- rustup essentials
- Pinning with rust-toolchain.toml
- MSRV policy
- Targets and tiers
- Recent target changes
- Nightly-only tools
- Performance notes

## rustup essentials

| Task | Command |
| --- | --- |
| List installed / active | `rustup toolchain list`, `rustup show` (`rustup show active-toolchain`) |
| Install minimal with extras | `rustup toolchain install 1.100.1 --profile minimal -c rustfmt -c clippy -t x86_64-unknown-linux-musl` |
| Run one command on another toolchain | `cargo +1.86.0 check` (the `+toolchain` form beats every file and override) |
| Add a component / target | `rustup component add llvm-tools`, `rustup target add wasm32-unknown-unknown` |
| Check for updates | `rustup check`; update with `rustup update` |
| Per-directory override | `rustup override set 1.100.1` (prefer the file below; it is versioned) |
| Local docs | `rustup doc` (needs the `rust-docs` component) |

Selection order, first match wins: `+toolchain`, `RUSTUP_TOOLCHAIN`, `rustup override`, `rust-toolchain.toml`, the
default
toolchain. A nearer file or override beats a farther one. If a toolchain named by a project file is missing, rustup
installs it on first use (observed on rustup 1.29: "the missing active toolchain has been auto-installed"); opt out with
`RUSTUP_AUTO_INSTALL=0` or `rustup set auto-install disable`. `miri` is not offered on stable.

## Pinning with rust-toolchain.toml

Default: pin the exact patch release and list components and targets explicitly; project conventions win. Template:
`assets/templates/rust-toolchain.toml.template`.

```toml
[toolchain]
channel = "1.100.1"
components = ["rustfmt", "clippy"]
profile = "minimal"
# targets = ["x86_64-unknown-linux-musl", "wasm32-unknown-unknown"]
```

| Key | Rule |
| --- | --- |
| `channel` | `stable`, `beta`, `nightly[-date]`, or `major.minor[.patch]`. An exact `x.y.z` makes every developer and CI run use one compiler; `stable` drifts silently |
| `profile` | `minimal` (rustc, rust-std, cargo), `default`, `complete`. `minimal` plus an explicit `components` list keeps installs small |
| `components` | Additive to the profile: `rustfmt`, `clippy`, `llvm-tools` (coverage), `rust-src`, `rust-analyzer`, `rust-docs` |
| `targets` | Additive; the host target is always included |
| `path` | Absolute path to a custom toolchain; excludes `channel` and disables `components`/`targets`/`profile` |

- A legacy `rust-toolchain` file (no extension) takes precedence over `rust-toolchain.toml` in the same directory; do not
  keep both.
- Keep the pinned channel equal in four places: the file, the CI toolchain step, the Docker `ARG`, and documentation. A
  bump is one reviewed change touching all of them (`references/cargo/ci.md`,
  `references/cargo/cross-compile-containers.md`).
- Pin separately from the MSRV: the pin is what you build with, `rust-version` is what you promise to support.
- A command that must use another toolchain (the MSRV job, a nightly-only tool) writes `+toolchain` explicitly.

## MSRV policy

Default: set `rust-version` (inherit from `[workspace.package]`), keep clippy's `msrv` equal to it, and verify it in CI;
project conventions win. A pick rule that needs no tools: support a fixed window (for example the toolchain a month or
two
old, or "latest minus N") and move it on a schedule rather than ad hoc.

| Piece | Detail |
| --- | --- |
| `rust-version = "1.86"` | Cargo refuses an older toolchain with a clear error; `--ignore-rust-version` skips the check |
| clippy `msrv = "1.86"` in `clippy.toml` | Makes the `incompatible_msrv` and idiom lints respect it; should match `rust-version` |
| Resolver | Edition 2024 resolves dependency versions compatible with `rust-version` (since 1.84, `references/cargo/dependencies-features.md`) |
| CI job | `cargo +1.86.0 check --locked --workspace --all-features` with that exact toolchain installed (template in `references/cargo/ci.md`) |
| Per-crate | `cargo hack check --rust-version --workspace` checks each package against its own `rust-version` |
| Discover | `cargo msrv find` searches versions; `cargo msrv verify` checks the declared one (cargo-msrv 0.19.6 needs 1.94.1; `--output-format minimal` for scripts) |

Raising `rust-version` is a possibly-breaking change for a published library (SemVer guide); treat it as at least a minor
bump and say so in the changelog. New syntax and std APIs tagged `(since 1.xx)` in this skill are available only when the
MSRV is at least that version. TOML 1.1 syntax in a manifest needs Cargo 1.94 (`references/cargo/manifest.md`).

## Targets and tiers

| Tier | Meaning |
| --- | --- |
| 1 (with host tools) | Guaranteed to build and pass tests; includes `x86_64-unknown-linux-gnu`, `aarch64-unknown-linux-gnu`, `aarch64-apple-darwin`, `x86_64-pc-windows-msvc`, `aarch64-pc-windows-msvc` (since 1.91) |
| 2 | Guaranteed to build, tests not guaranteed; installable with `rustup target add` (musl, wasm, most embedded) |
| 3 | In the compiler, no prebuilt std; needs `-Zbuild-std` (nightly) |

Common stable targets: `x86_64-unknown-linux-musl` and `aarch64-unknown-linux-musl` (static binaries),
`wasm32-unknown-unknown` (browser/JS), `wasm32-wasip1` and `wasm32-wasip2` (WASI), `thumbv7em-none-eabihf` (embedded).
Cross-building recipes: `references/cargo/cross-compile-containers.md`. Cargo's `--target host-tuple` (since 1.91) names
the host without spelling the triple.

## Recent target changes

| Since | Change |
| --- | --- |
| 1.84 | `wasm32-wasi` removed; use `wasm32-wasip1` (or `wasm32-wasip2`) |
| 1.84 | Cargo's MSRV-aware resolver stable |
| 1.90 | `x86_64-unknown-linux-gnu` links with `rust-lld` by default; `x86_64-apple-darwin` demoted to tier 2 |
| 1.91 | `aarch64-pc-windows-msvc` promoted to tier 1 |
| 1.92 | `panic = "abort"` builds on Linux emit unwind tables by default (backtraces work); `-C force-unwind-tables=no` opts out |
| 1.93 | Bundled musl updated to 1.2.5 (needs `libc` 0.2.146 or newer in crates that bind it) |
| 1.95 | JSON custom target specs destabilized (now need `-Z unstable-options`); `--remap-path-scope` stable |
| 1.97 | v0 symbol mangling is the default (old debuggers and profilers may fail to demangle; backtrace text changes) |
| 1.99 | `riscv64-unknown-linux-musl` promoted to tier 2 with host tools |
| 1.100 | `i686-pc-windows-gnu` is tier 2 without host tools (cross-compile to it; do not build on it); `wasm32-wasip3` promoted to tier 2; new tier 3 `powerpc64-sony-ps3` |
| 1.100 | ARM: `-Ctarget-feature`/`-Ctarget-cpu` values that alter the ABI are hard errors; hard-float ARMv7-A targets stop requiring `VFPv3-D32` (pass `-Ctarget-feature=+d32` to restore); x86 softfloat targets reject enabling SSE/AVX |
| 1.100 | `windows-gnullvm` always links libunwind statically; `wasm32-wasip*` toolchains use WASI SDK 34; the "Rust" ABI on x86 uses SSE registers when the target always has them |

## Nightly-only tools

`cargo +nightly miri test` (needs `rustup +nightly component add miri`), `-Zbuild-std`, `-Zscript`, `cargo-udeps`,
`-Zself-profile`, `-Zcodegen-backend`, and public/private dependencies. Never put them in the
default CI path; run them as a separate optional job pinned to a dated nightly (`nightly-YYYY-MM-DD`) so a nightly
regression cannot break the main pipeline.

## Performance notes

- `profile = "minimal"` plus explicit components cuts toolchain download size and CI install time; add `rust-docs` only
  where `rustup doc` is wanted.
- On x86_64 Linux (since 1.90) the default `rust-lld` linker already removes most of the reason to install mold or lld
  separately (`references/cargo/build-speed.md`).
- Each extra `targets` entry adds a downloaded `rust-std`; list only targets CI or releases build.

## Sources

- https://rust-lang.github.io/rustup/overrides.html
- https://rust-lang.github.io/rustup/concepts/profiles.html
- https://doc.rust-lang.org/cargo/reference/rust-version.html
- https://doc.rust-lang.org/rustc/platform-support.html
- https://doc.rust-lang.org/stable/releases.html
- https://blog.rust-lang.org/2025/09/01/rust-lld-on-1.90.0-stable/
- https://github.com/foresterre/cargo-msrv
- https://github.com/taiki-e/cargo-hack

Verified against Rust 1.100.1 on 2026-12-03.
