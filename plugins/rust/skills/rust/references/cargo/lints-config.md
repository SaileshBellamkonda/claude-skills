# Lints in the manifest and `.cargo/config.toml`

The `[lints]` table with a default workspace lint set, then Cargo's layered configuration: discovery, `include`,
`[build]`, aliases, per-target settings, and CLI and environment overrides.

Applies to: Cargo 1.85-1.100.1, edition 2024 (notes for 2021). Clippy `msrv`, formatter, and `deny.toml` keys:
`assets/templates/clippy.toml.template`, `assets/templates/rustfmt.toml.template`, `assets/templates/deny.toml.template`.

## Contents

- `[lints]` basics
- Cargo lints (since 1.100)
- Default workspace lint set
- Config discovery and precedence
- `[build]`
- Other tables
- Overrides: `--config` and environment
- Performance notes

## `[lints]` basics

Stable since 1.74. The table name is the tool (`rust`, `clippy`, `rustdoc`); a lint without `::` is a `rust` lint.

```toml
[lints.rust]
unsafe_code = "deny"
unexpected_cfgs = { level = "warn", check-cfg = ['cfg(my_flag)'] }

[lints.clippy]
all = { level = "warn", priority = -1 }
pedantic = { level = "warn", priority = -1 }
module_name_repetitions = "allow"   # a re-allow must outrank the group it carves out of
```

| Rule | Detail |
| --- | --- |
| Levels | `forbid`, `deny`, `warn`, `allow` |
| `priority` | Signed integer, default 0; lower is applied first and overridden by higher. Give lint groups `-1` so individual lints win |
| Names | Underscores (`unused_imports`); a hyphenated name warns "deprecated ... will not work in a future edition" (since 1.99; silent on 1.98 and earlier) |
| Scope | Applied to the package's own targets only; dependencies are capped to avoid noise |
| Workspace | `[workspace.lints.*]` plus `[lints] workspace = true`; a member cannot add lints on top (`references/cargo/workspaces.md`) |
| Cargo's own lints | `[lints.cargo]` (since 1.100); see the next section. Cargo before 1.100 only warns "unused manifest key `lints.cargo`" (verified on 1.99.1 and 1.86), so the table is safe to commit |

`forbid` cannot be locally relaxed: an inner `#![allow(unsafe_code)]` fails with "overruled by previous forbid". `deny`
can, which is why the default below uses `deny`.

## Cargo lints (since 1.100)

Cargo emits some manifest warnings as lints; the key is the lint name without the `cargo::` prefix. Groups:
`cargo::default`, `correctness`, `style`, `suspicious`, `pedantic`, `restriction`. Verified on 1.100.1:

```toml
[lints.cargo]
unused_dependencies = "deny"             # warn by default (style)
unused_workspace_dependencies = "deny"   # warn by default (suspicious): a [workspace.dependencies] entry no member inherits
```

| Lint | Default | Catches |
| --- | --- | --- |
| `unused_dependencies` | warn | A `[dependencies]` or `[build-dependencies]` entry no selected target uses |
| `unused_workspace_dependencies`, `unused_workspace_package_fields` | warn | A `[workspace.dependencies]` entry or `[workspace.package]` field no member inherits |
| `missing_lints_inheritance` | warn | A member without `[lints]` while `[workspace.lints]` exists; add `[lints] workspace = true` or an empty `[lints]` |
| `redundant_homepage`, `blanket_hint_mostly_unused`, `unknown_lints` | warn | Duplicate `homepage`, `hint-mostly-unused` on `"*"`, a misspelt lint name |
| `non_kebab_case_*`, `non_snake_case_*`, `manual_readme` | allow | Naming and boilerplate style (opt in) |
| `text_direction_codepoint_in_comment`, `..._in_literal` | deny | Bidirectional-text tricks in the manifest |

- `unused_dependencies` checks only selected packages and the dependency tables their selected targets build:
  `cargo check` covers `[dependencies]` and `[build-dependencies]`, never `[dev-dependencies]`, and
  `cargo check --bin x` skips `[dependencies]`. Run plain `cargo check --workspace` for the audit. A dependency kept only to
  activate a transitive feature is a false positive: move it under `[target."cfg(false)".dependencies]`.
- `[workspace.lints.cargo]` plus `[lints] workspace = true` inherits like any other tool table. Make it `deny` in CI
  only after the first clean run; it is warn-level elsewhere.
- Below 1.100 use `cargo-machete` or `cargo-udeps` (`references/cargo/subcommands-tools.md`) for unused dependencies.

## Default workspace lint set

Template: `assets/templates/Cargo.workspace.toml.template`; validated on 1.100.1 with clippy 0.1.100. Project conventions
win.

```toml
[workspace.lints.rust]
unsafe_code = "deny"                                        # opt in per module, see below
rust_2018_idioms = { level = "warn", priority = -1 }
unreachable_pub = "warn"
missing_docs = "warn"
missing_debug_implementations = "warn"

[workspace.lints.rustdoc]
broken_intra_doc_links = "deny"

[workspace.lints.clippy]
all = { level = "warn", priority = -1 }
pedantic = { level = "warn", priority = -1 }
module_name_repetitions = "allow"
must_use_candidate = "allow"
disallowed_methods = "deny"
disallowed_types = "deny"
disallowed_macros = "deny"
```

- Unsafe policy: `unsafe_code = "deny"`; a module that needs it adds `#![allow(unsafe_code)]`, a `# Safety` doc section
  on each `unsafe fn`, and a `// SAFETY:` comment on each block (`references/language/unsafe.md`).
- Sole-surface pattern: the three `disallowed_*` lints stay `deny`; the entries live in `clippy.toml` with a `reason`
  each (for example forbid `std::env::var` so one configuration crate owns environment access). Verified firing:
  a disallowed method, type, and macro each produced an error.
- Pedantic noise to re-allow (`module_name_repetitions`, `must_use_candidate`) is a project choice; remove a re-allow
  once it stops producing noise. Recent clippy moves worth knowing: `needless_if` became `needless_ifs` (1.93),
  `collapsible_else_if` and `nonminimal_bool` moved to pedantic (1.94, 1.97).
- `clippy.toml` `msrv` should equal `rust-version`; `doc-valid-idents = ["..", "Contoso"]` keeps the built-in list.
- Run: `cargo clippy --locked --workspace --all-targets --all-features -- -D warnings` (CI form in
  `references/cargo/ci.md`).
- `[hints]` in a manifest carries no stable hints yet; ignore it.

## Config discovery and precedence

Cargo merges every `.cargo/config.toml` from the current directory up through each parent, then
`$CARGO_HOME/config.toml`.

| Source (highest first) | Notes |
| --- | --- |
| `--config KEY=VALUE` or `--config path.toml` | Repeatable; later wins |
| Environment `CARGO_<KEY>` | Key upper-cased, `.` and `-` become `_` (`build.jobs` -> `CARGO_BUILD_JOBS`) |
| Nearest `.cargo/config.toml`, then ancestors, then `$CARGO_HOME` | Scalars: deeper wins. Arrays: concatenated, higher precedence last |

- Cargo does not read `.cargo/config.toml` inside member directories when invoked from the workspace root; put
  workspace-wide config at the root. Config is sensitive to the directory cargo runs from, unlike `Cargo.toml`.
- Paths in a config file resolve relative to the directory that contains `.cargo/`; executables without a separator
  use `PATH`.
- `include` (since 1.94) loads extra files first, then the including file's own values win. Only `.toml` paths; relative
  to the including file.

```toml
include = [
    "shared.toml",
    { path = "local.toml", optional = true },   # missing file skipped silently
]
```

Cargo before 1.94 rejects the whole config when `include` appears (verified on 1.86): do not use it if developers or CI
may run older Cargo.

## `[build]`

Template: `assets/templates/cargo-config.toml.template`.

```toml
[build]
incremental = false          # worktrees and CI never reuse the cache; keeps target/ small
# warnings = "deny"          # since 1.97: lints in local packages become errors
# build-dir = "{workspace-root}/target-build"   # since 1.91: intermediate artifacts apart from final outputs

[future-incompat-report]
frequency = "always"

[registries.crates-io]
protocol = "sparse"          # the default since 1.70; stated so a git-index override cannot slip in
```

| Key (env) | Default and note |
| --- | --- |
| `build.warnings` (`CARGO_BUILD_WARNINGS`, since 1.97) | `"warn"`; `"deny"` fails a crate with lint warnings (verified: "warnings are denied by `build.warnings` configuration"; use `--keep-going` to list all); `"allow"` hides. Affects lints only, local packages only. Ignored silently below 1.97. The release notes position it as the replacement for `-Dwarnings` in CI |
| `build.build-dir` (`CARGO_BUILD_BUILD_DIR`, since 1.91) | Defaults to `target-dir`. Templates: `{workspace-root}`, `{cargo-cache-home}`, `{workspace-path-hash}`. Its layout is internal; do not depend on it |
| `build.target-dir` (`CARGO_TARGET_DIR`) | `target`; final artifacts (binaries, docs, timings) |
| `build.target` (`CARGO_BUILD_TARGET`) | Triple, array of triples, or `"host-tuple"` (since 1.91). Setting it makes host tools (build scripts, proc macros) build separately and stops `RUSTFLAGS` leaking into them |
| `build.jobs` (`CARGO_BUILD_JOBS`) | Logical CPUs; negative = CPUs plus value |
| `build.incremental` (`CARGO_BUILD_INCREMENTAL`, `CARGO_INCREMENTAL`) | From profile; off by default when `CI` is set (since 1.99) |
| `build.rustflags` | Used only if no higher source exists; see below |
| `build.rustc-wrapper` (`RUSTC_WRAPPER`) | e.g. `sccache` |

`rustflags` sources are mutually exclusive, first match wins: `CARGO_ENCODED_RUSTFLAGS`, `RUSTFLAGS`, all matching
`target.<triple>.rustflags` and `target.<cfg>.rustflags` joined, then `build.rustflags`. So setting `RUSTFLAGS` in CI
silently disables flags from config: put needed flags in the env var too, or use `build.warnings` / profile keys
instead of flags. Do not pass flags Cargo manages (use profile keys).

## Other tables

| Table | Use |
| --- | --- |
| `[alias]` | `ck = "check --workspace --all-targets"`; strings split on spaces or arrays; recursive; cannot redefine built-ins (`b`, `c`, `d`, `t`, `r`, `rm` exist). Verified |
| `[env]` | `VAR = "v"`, `{ value = "v", force = true }`, `{ value = "rel/path", relative = true }`; applies to build scripts, rustc, `cargo run`; does not override existing variables unless `force` |
| `[target.<triple>]`, `[target.'cfg(...)']` | `linker`, `runner`, `rustflags`, `rustdocflags` (cfg form for rustdocflags since 1.96). Triple beats cfg for `linker`/`runner`; matching `cfg` and triple `rustflags` are joined. Match only on built-in target cfgs, never on `debug_assertions`, `test`, or features |
| `[net]` | `retry = 3`, `offline`, `git-fetch-with-cli = true` for unusual git auth |
| `[http]` | `timeout`, `proxy`, `cainfo`, `multiplexing` |
| `[term]` | `quiet`, `verbose`, `color`, `progress.when` |
| `[cache]` | `auto-clean-frequency = "1 day"` (global cache garbage collection since 1.88; off with `--offline`) |
| `[resolver]` | `incompatible-rust-versions`, `lockfile-path` (since 1.97), `incompatible-publish-age` (since 1.100); `references/cargo/dependencies-features.md` |
| `[registries.<name>]`, `[registry]`, `[source.<name>]` | Alternate registries, source replacement, `registry.global-min-publish-age` cooldown (since 1.100; `references/cargo/supply-chain-security.md`); secrets via credential providers, never in committed config |
| `[credential-alias]`, `[install]`, `[doc]`, `[cargo-new]` | Credential helpers, `cargo install` root, browser, `vcs` |
| `[profile.*]`, `[patch.*]` | Same keys as the manifest; config wins over `Cargo.toml` |

## Overrides: `--config` and environment

```text
cargo --config build.warnings=\"deny\" check
cargo --config 'build.rustdocflags=["--cfg","docsrs"]' doc
CARGO_BUILD_JOBS=4 cargo build
```

`--config` takes TOML `KEY=VALUE` (quote string values for the shell) or a path; it outranks environment variables.
Only integer, boolean, string, and some array values have environment forms; `include` has none, and `target.<cfg>.*`
keys have none (use the `<triple>` form).

## Performance notes

- `build.incremental = false` costs dev re-compile speed but keeps `target/` smaller in throwaway worktrees; keep it on
  (the profile default) on a long-lived workstation checkout.
- `build.build-dir` outside `target/` lets CI cache or discard intermediate artifacts separately from outputs. Cargo
  1.100 changed the intermediate-artifact layout under the build dir: it is internal, so tools must locate outputs
  from `--message-format=json` (`compiler-artifact` messages), never by path guessing.
- A linker entry under `[target.<triple>]` is the usual place for a faster linker (`references/cargo/build-speed.md`).

## Sources

- https://doc.rust-lang.org/cargo/reference/manifest.html#the-lints-section
- https://doc.rust-lang.org/cargo/reference/config.html
- https://doc.rust-lang.org/cargo/reference/lints.html
- https://doc.rust-lang.org/cargo/CHANGELOG.html
- https://doc.rust-lang.org/clippy/lint_configuration.html
- https://rust-lang.github.io/rust-clippy/master/index.html

Verified against Rust 1.100.1 on 2026-12-03.
