# Cargo manifest (Cargo.toml)

The `[package]` keys, target tables, and key-naming rules of a member manifest, with the defaults to reach for first.

Applies to: Cargo 1.85-1.100.1, edition 2024 (notes for 2021). Workspace-level keys: `references/cargo/workspaces.md`.

## Contents

- Minimal member manifest
- `[package]` keys
- Targets
- Key naming and TOML version
- Packaging: `include` and `exclude`
- Retired and unstable sections
- Comment policy

## Minimal member manifest

Default: inherit everything shared from the workspace, set only `name` and `version` locally; project conventions win.

```toml
[package]
name = "my-crate"
version = "0.1.0"
edition.workspace = true
rust-version.workspace = true
license.workspace = true
publish.workspace = true
description = "One sentence for the registry page."

[dependencies]
serde = { workspace = true, features = ["derive"] }

[lints]
workspace = true
```

A virtual workspace root (no `[package]`) carries `[workspace.package]`; a single-crate repo writes the values inline.

## `[package]` keys

| Key | Default and rule |
| --- | --- |
| `name` | Alphanumerics, `-`, `_`. Default: kebab-case. The library crate name is the package name with `-` -> `_`. |
| `version` | Three numeric parts (SemVer). Optional (`0.0.0`; required to publish). Set per member, not inherited, when members version independently. |
| `edition` | Missing means 2015. Always set it; default `2024`. `cargo new` writes it. |
| `rust-version` | Bare `x.y` or `x.y.z`; no operators. Cargo errors on an older toolchain and the resolver honours it (see `references/cargo/dependencies-features.md`). Keep equal to the clippy `msrv` and the CI MSRV job. |
| `license` / `license-file` | `license` is an SPDX expression (`MIT OR Apache-2.0`); `license-file` for a non-standard text. Cargo does not validate either; crates.io requires one of them. |
| `description`, `repository`, `keywords` (max 5), `categories` (max 5) | Registry metadata; a published crate sets all four. `homepage` only for a dedicated site, never a copy of `repository`. |
| `readme` | Inferred from `README.md` / `README.txt` / `README` in the package root. Omit the key; `readme = false` disables. |
| `publish` | `false` for anything never published to a registry; an array restricts to named registries. Omitting `version` also blocks publishing. |
| `include` / `exclude` | Packaging only; see below. |
| `default-run` | Names the binary `cargo run` picks when a package has several. |
| `build` / `links` | `build = "path.rs"` renames the build script, `build = false` disables discovery. `links` names a native library and needs a build script (`references/cargo/build-scripts.md`). |
| `workspace` | Only for a member outside the root's directory tree; never alongside a `[workspace]` table. |
| `resolver` | Derived from the edition for a root package (2021 -> `"2"`, 2024 -> `"3"`); a virtual workspace has no edition and must set it in `[workspace]`. |
| `autolib`, `autobins`, `autoexamples`, `autotests`, `autobenches` | Disable target auto-discovery; rarely needed (`autolib` since 1.83). |
| `authors` | Deprecated; omit. |
| `metadata` | Free-form table Cargo ignores without warning, for external tools (`[package.metadata.docs.rs]`). |

`[badges]` is obsolete (crates.io removed the display); put badges in the README. `[hints]` (since 1.90) has no stable
hints yet.

## Targets

Cargo infers targets from the layout; add a table only to depart from it.

| Layout | Target | Table |
| --- | --- | --- |
| `src/lib.rs` | library (one per package) | `[lib]` |
| `src/main.rs`, `src/bin/*.rs` | binaries (default name = package name, no `-` replacement) | `[[bin]]` |
| `examples/*.rs` | examples (built by `cargo test`, not run) | `[[example]]` |
| `tests/*.rs` | integration tests (each file is one crate and binary) | `[[test]]` |
| `benches/*.rs` | benchmarks | `[[bench]]` |

Common fields: `name` (required except for `[lib]`), `path`, `test`, `doctest` (lib only), `bench`, `doc`,
`proc-macro` (lib only), `harness`, `crate-type` (lib and examples only), `required-features`.

```toml
[[bin]]
name = "my-tool"
required-features = ["cli"]    # skipped, not an error, when "cli" is off

[[bench]]
name = "throughput"
harness = false                # criterion and other custom harnesses supply main()
```

- `#[bench]` is nightly-only; stable benchmarking uses a harness-less target plus a crate such as criterion.
- Integration tests are compiled as separate binaries; one `tests/it/main.rs` with modules links once and runs
  faster than many top-level files.
- `CARGO_BIN_EXE_<name>` gives an integration test the built binary path; at compile time (`env!`) always, at runtime
  too since 1.94.
- A package that is both library and binary: keep logic in the library and `main.rs` thin.
- `crate-type = ["cdylib"]` and `["staticlib"]` serve FFI (`references/language/ffi.md`,
  `references/interop/python-node.md`).

## Key naming and TOML version

- Default: use dash forms everywhere: `dev-dependencies`, `build-dependencies`, `default-features`, `rust-version`.
- Edition 2024 rejects the underscore forms (`dev_dependencies`, `build_dependencies`, `default_features`, `crate_type`,
  `proc_macro`) and `[project]` (use `[package]`) with an error; edition 2021 only warns (verified on 1.100.1).
- Lint names under `[lints]` use underscores (`unsafe_code`, `module_name_repetitions`); a hyphenated lint name warns
  (since 1.99).
- Cargo parses TOML 1.1 since 1.94: multi-line inline tables and trailing commas now load. A manifest using them
  fails on older Cargo (verified: 1.86 rejects it), so avoid TOML 1.1 syntax while the MSRV is below 1.94. The
  published manifest is rewritten to stay readable by older parsers.

## Packaging: `include` and `exclude`

| Rule | Detail |
| --- | --- |
| Default | Everything in the package root except gitignored files (or dot-files outside git), nested packages, and `target/`. |
| `exclude` | gitignore-style patterns; subtracts from the default. |
| `include` | Whitelist; overrides `exclude` and turns off the gitignore rules. Negate with `!`. |
| Always in | `Cargo.toml`, a minimized `Cargo.lock`, the `license-file`. |

Default: no `include`/`exclude` for `publish = false` crates; for a published crate prefer `exclude` for large
fixtures, then run `cargo package --list` (or `-l`) and read the output before the first publish.
A build script without `rerun-if-*` directives re-runs on any change to the listed files.

## Retired and unstable sections

| Item | Status on 1.100.1 |
| --- | --- |
| `cargo-features`, `-Zscript` single-file packages | nightly-only |
| `[lints.cargo]` | stable since 1.100 (`references/cargo/lints-config.md`); older Cargo warns "unused manifest key" |
| `[profile.*] trim-paths` | nightly-only (a stable build errors: feature `trim-paths` is required) |
| `public = true` on a dependency | nightly-only (`-Zpublic-dependency`) |
| `[replace]` | deprecated; use `[patch]` |
| `[badges]` | ignored by crates.io |

## Comment policy

Default: comment a manifest key only where it departs from what a reader would derive. Worth a comment: a dependency
not inherited from the workspace (`workspace = true` omitted), `default-features = false` with a hand-picked feature
list, a `[patch]` entry (say why and when to remove it), a `required-features` target, a version that is not an exact
pin, a `[lints]` deviation. Not worth one: restating a key's meaning, section banners, version-bump history.

## Sources

- https://doc.rust-lang.org/cargo/reference/manifest.html
- https://doc.rust-lang.org/cargo/reference/cargo-targets.html
- https://doc.rust-lang.org/cargo/reference/rust-version.html
- https://doc.rust-lang.org/cargo/reference/environment-variables.html
- https://doc.rust-lang.org/cargo/CHANGELOG.html
- https://doc.rust-lang.org/edition-guide/rust-2024/cargo.html

Verified against Rust 1.100.1 on 2026-12-03.
