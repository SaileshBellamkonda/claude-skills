# Cross-compiling, containers, and reproducible builds

Building for another target, static versus glibc binaries, a cargo-chef multi-stage image on a distroless base, and the
flags that make builds repeatable.

Applies to: Rust 1.85-1.100.1, Docker with BuildKit, edition 2024.

## Contents

- Cross-compiling
- Static (musl) versus glibc
- Container image
- Reproducibility
- Performance notes

## Cross-compiling

Default: use the toolchain's own cross support first; reach for a helper only when a C linker or system library is
needed.

| Situation | Approach |
| --- | --- |
| Pure Rust, same OS family | `rustup target add <triple>` then `cargo build --release --target <triple>`; output in `target/<triple>/release/` |
| Different CPU, needs a C linker | Set the linker per target in `.cargo/config.toml` |
| Many system libraries or old glibc needed | `cargo-zigbuild` (zig as linker) or `cross` (containers) |
| Windows or macOS from Linux | Use native runners in CI; cross-building these is fragile |

```toml
# .cargo/config.toml
[target.aarch64-unknown-linux-gnu]
linker = "aarch64-linux-gnu-gcc"      # Debian/Ubuntu package gcc-aarch64-linux-gnu
```

- With `--target` (or `build.target`) build scripts and proc macros are built for the host separately and do not receive
  `RUSTFLAGS`; without it everything shares one build (`references/cargo/lints-config.md`).
- Build scripts must read `CARGO_CFG_*`, never `cfg!`, or the host's facts leak into the target
  (`references/cargo/build-scripts.md`).
- Tests for a foreign target need an emulator or remote runner: `[target.<triple>] runner = "<program and args>"` (cargo
  appends the test executable). Doctests also run when cross-compiling (since 1.89).
- `cargo-zigbuild` (0.24.1): `cargo install --locked cargo-zigbuild`; pin glibc with a suffix, for example
  `cargo zigbuild --release --target aarch64-unknown-linux-gnu.2.17`. It supports Linux and macOS targets only, cannot
  link glibc statically, and does nothing without `--target`.
- `cross` (0.2.5 on crates.io is old; install from the repository: `cargo install cross --git
  https://github.com/cross-rs/cross`)
  runs the build in a container per target and needs Docker or Podman: `cross build --release --target <triple>`.

## Static (musl) versus glibc

| | glibc (`*-unknown-linux-gnu`) | musl (`*-unknown-linux-musl`) |
| --- | --- | --- |
| Linking | Dynamic libc; binary needs a compatible glibc on the host | Static by default (verified: `ldd` reports "statically linked") |
| Base image | `gcr.io/distroless/cc-debian13:nonroot` | `gcr.io/distroless/static-debian13:nonroot` or `scratch` |
| Allocator | glibc malloc | musl malloc is slower for allocation-heavy code; benchmark, or use a replacement allocator (`references/performance/optimization.md`) |
| C dependencies | System toolchain | Need a musl-targeting C compiler (a `musl-tools` package or the alpine builder) |
| Default for | Services on a distroless `cc` image | Single-file tools, minimal images |

Bundled musl is 1.2.5 since 1.93. Default: glibc plus `cc-debian13` unless a fully static artifact is required; measure
before choosing musl for a hot path.

## Container image

Template: `assets/templates/Dockerfile.template` (cargo-chef builder, distroless non-root runtime). Shape:

```text
FROM rust:1.100.1-trixie AS chef            # tag equals rust-toolchain.toml channel
RUN cargo install cargo-chef --locked --version 0.1.78
FROM chef AS planner   -> cargo chef prepare --recipe-path recipe.json
FROM chef AS builder   -> cargo chef cook --release --locked --recipe-path recipe.json   (dependency layer)
                          COPY . . && cargo build --release --locked --bin my-product
FROM gcr.io/distroless/cc-debian13:nonroot -> COPY binary; USER nonroot:nonroot; ENTRYPOINT [...]
```

- The dependency layer rebuilds only when manifests or the lockfile change; the source layer rebuilds on every edit.
- Builder tags (`rust:1.100.1-trixie`, `-alpine`, `-slim`) exist per release; the unsuffixed tag follows Debian trixie.
  Match the Debian generation of builder and runtime so glibc versions agree.
- Distroless images carry no shell or package manager; `:nonroot` runs as uid 65532. Use the `debug-nonroot` tag only for
  troubleshooting. Pin the final image by `@sha256:` digest for reproducible deploys.
- Always `--locked`; copy `Cargo.lock`. Add a `.dockerignore` excluding `target/`, `.git/`, and local config.
- Alternative to chef: BuildKit cache mounts on `$CARGO_HOME/registry` and the target directory
  (`RUN --mount=type=cache,target=...`); they speed rebuilds but keep the cache out of the image layers, so they do not
  help a CI runner without a persistent BuildKit cache.
- Install tools in the image with `cargo install --locked --version <pin>` (or a prebuilt binary) so the image is
  rebuildable.
- Run as non-root, read-only root filesystem, and no added capabilities in the orchestrator manifest; probes and limits
  belong to the deployment, not the Dockerfile.

## Reproducibility

Same inputs should yield the same bytes. Controls, in order of value:

| Control | How |
| --- | --- |
| Pinned compiler | Exact `channel` in `rust-toolchain.toml` and the same tag in the builder image |
| Pinned dependencies | Committed `Cargo.lock` plus `--locked`; exact pins in `[workspace.dependencies]` |
| No path leakage | `RUSTFLAGS="--remap-path-prefix=$PWD=/build --remap-path-prefix=$CARGO_HOME=/cargo"`; `--remap-path-scope` (stable since 1.95) narrows which outputs (`macro`, `diagnostics`, `debuginfo`, `coverage`, `object`) are remapped. Default `all`; keep it for reproducibility, since narrower scopes leave local paths in rustc metadata (`.rlib`) |
| Deterministic scripts | Build scripts read only Cargo inputs; no timestamps or network |
| Hermetic fetch | `cargo vendor` plus `[source.crates-io] replace-with = "vendored-sources"` in config, or a pinned registry mirror |
| Same flags and profile | Do not mix `RUSTFLAGS` between environments (they change the output and the cache key) |

`profile.*.trim-paths` is nightly-only on 1.100.1. Setting `RUSTFLAGS` replaces `build.rustflags` from config (see
`references/cargo/lints-config.md`), so put remap flags where the build actually reads them. Compare two builds with
`sha256sum` of the artifact; a compiler cache wrapper can mask a difference, so disable it for the comparison.

## Performance notes

- Build the image on the target architecture where possible (native runners); emulating a full `cargo build` under QEMU
  is slower than a native build or a `cargo-zigbuild` cross build.
- `cargo chef cook` followed by a source `COPY` keeps CI image builds incremental; combine with a registry cache
  (`--cache-from`/`--cache-to`).
- Smaller images start faster and pull faster: musl or `cc` distroless plus `strip = "symbols"`
  (`references/cargo/profiles.md`).

## Sources

- https://doc.rust-lang.org/rustc/targets/index.html
- https://doc.rust-lang.org/rustc/platform-support.html
- https://doc.rust-lang.org/rustc/remap-source-paths.html
- https://doc.rust-lang.org/cargo/reference/config.html#target
- https://hub.docker.com/_/rust
- https://github.com/GoogleContainerTools/distroless
- https://github.com/LukeMathWalker/cargo-chef
- https://github.com/rust-cross/cargo-zigbuild
- https://github.com/cross-rs/cross

Verified against Rust 1.100.1 on 2026-12-03.
