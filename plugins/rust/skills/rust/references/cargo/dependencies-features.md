# Dependencies, features, and the lockfile

Version requirements, dependency sources and kinds, Cargo features and their unification, resolver behaviour, and
`Cargo.lock` policy.

Applies to: Cargo 1.85-1.100.1, edition 2024 (notes for 2021). Workspace inheritance: `references/cargo/workspaces.md`.

## Contents

- Version requirements
- Sources and kinds
- Overriding: `[patch]`
- Features
- Feature unification
- Resolver and MSRV-aware selection
- Cargo.lock policy
- Performance notes

## Version requirements

| Written | Means | Default use |
| --- | --- | --- |
| `"1.2.3"` (caret) | `>=1.2.3, <2.0.0` (left-most non-zero component stays) | Default for a library's dependencies |
| `"=1.2.3"` | exactly that version | Default for `[workspace.dependencies]` (reviewed bumps, lockfile stays authoritative); also for a macro crate paired with its runtime crate |
| `"~1.2.3"` | `>=1.2.3, <1.3.0` | Rare; an over-narrow bound can make a dependent's requirement unresolvable |
| `"1.*"`, `"*"` | wildcard | Never `*`: crates.io rejects it; the workspace deny policy should too (`references/cargo/supply-chain-security.md`) |
| `">=1.2, <1.5"` | comparison list | Avoid upper bounds below the next major |

Specify all three components. Pre-releases match only when named (`"1.0.0-alpha"`). Do not constrain a library's upper
bound below the next incompatible release; control versions through `Cargo.lock` instead.

## Sources and kinds

| Form | Notes |
| --- | --- |
| Registry (default crates.io) | `dep = "1.2.3"`; other registry: `dep = { version = "1", registry = "name" }` |
| Path | `dep = { path = "../dep" }`; add `version` when the crate may publish later. `version` always implies the registry |
| Git | `{ git = "https://...", rev = "<sha>" }`; prefer `rev`/`tag` to `branch`; the lockfile pins the commit; crates.io refuses a crate with git dependencies |
| Workspace | `dep.workspace = true` (see `references/cargo/workspaces.md`) |

Kinds: `[dependencies]` (library and binaries), `[dev-dependencies]` (tests, examples, benches; not a requirement
for consumers), `[build-dependencies]` (the build script only), `[target.'cfg(unix)'.dependencies]` (platform-specific;
match on `target_*` cfgs, not on `debug_assertions` or features). Rename with `package`:
`old = { package = "my-crate", version = "1" }`; feature names then follow the rename, not the package name.

## Overriding: `[patch]`

Default: avoid. When a fix is unreleased, patch in the root manifest only, with a comment stating why and when to drop
it.

```toml
# [patch.crates-io]
# some-crate = { git = "https://example.com/some-crate", rev = "0000000" }  # fix for <issue>; drop after <version>
```

`[replace]` is deprecated; `[patch]` and `[profile]` in a member manifest are ignored. A patch does not travel with a
published crate, so a published crate must build without it. The config `paths = [...]` override is legacy; do not use
it.

## Features

```toml
[features]
default = ["std"]
std = []                          # additive: turning it on never removes functionality
tls = ["dep:rustls"]              # `dep:` hides the implicit feature named after the optional dependency
json = ["dep:serde_json", "serde/std"]   # `crate/feature` also enables an optional `serde`; use `serde?/std` to not
fast = ["lib?/std"]               # weak: only if `lib` is enabled by something else

[dependencies]
rustls = { version = "0.23", optional = true }   # illustrative; pin through the workspace table in practice
serde = { version = "1", optional = true }
serde_json = { version = "1", optional = true }
lib = { version = "1", optional = true, default-features = false }
```

- Features are additive. Never write a `no_std` feature: write `std` and gate with `#[cfg(feature = "std")]`. A feature
  must not change a public type incompatibly, because unification can turn it on from anywhere in the graph.
- Mutually exclusive features: avoid; if unavoidable, add `compile_error!` under `cfg(all(feature = "a", feature =
  "b"))`.
- Adding a feature is a SemVer-minor change; removing or renaming one is major (`references/cargo/publishing-semver.md`).
- Name features in kebab-case; `non_kebab_case_features` is an allow-by-default nightly Cargo lint.
- `required-features` on a target skips it when the feature is off (`references/cargo/manifest.md`).
- Build scripts read active features from `CARGO_FEATURE_<NAME>` (uppercase, `-` -> `_`).
- Test feature combinations: `cargo hack check --feature-powerset --no-dev-deps` (`--depth 2` for large sets); CI default
  in `references/cargo/ci.md`.

## Feature unification

Cargo builds each dependency once with the union of every feature requested anywhere in the build. Consequences:
`cargo build -p a` and `cargo build -p b` can compile a shared dependency twice with different features, and one crate
that leaves default features on re-enables them for everything compiled with it.

| Resolver | Behaviour |
| --- | --- |
| 2 (2021 default) and 3 (2024 default) | No unification across: dev-dependencies unless a target needs them (tests, examples), build-dependencies and proc macros versus normal dependencies, platform-specific dependencies for other targets. `--features` works for any `-p` package |
| 1 | Legacy; one unified set |

- Inspect: `cargo tree -e features -i <crate>` (why a feature is on), `cargo tree -f "{p} {f}"` (compact), `cargo tree
  -d`
  (duplicated versions).
- Resolver 2/3 can build one crate several times (e.g. `std` from a build dependency, none for the runtime copy). If both
  copies could share one feature set, add that feature in the dependency declaration so one build serves both.
- Workspace-wide feature unification (`resolver.feature-unification`) is nightly-only.
- Default for disabling defaults across a workspace: put `default-features = false` in the root entry and add features
  per member (works on every Cargo; the member-level override needs 1.99 and edition 2024).

## Resolver and MSRV-aware selection

- Edition 2024 implies `resolver = "3"` (since 1.84): `resolver.incompatible-rust-versions = "fallback"`, so the resolver
  prefers dependency versions whose `rust-version` fits the workspace's. Config value `allow` restores the old behaviour
  (`CARGO_RESOLVER_INCOMPATIBLE_RUST_VERSIONS`); `--ignore-rust-version` skips the check for one command.
- Fallback applies to new resolutions only; versions already in `Cargo.lock` stay. When a requirement admits no
  compatible version the resolver still picks an incompatible one rather than failing.
- With members on different `rust-version`s the resolver may select lower versions than necessary; keep one policy per
  workspace (`references/cargo/toolchain-targets.md`).
- `cargo add` picks the newest version compatible with the package's `rust-version` and says so when a newer one exists.
- Publish-age cooldown (since 1.100): `registry.global-min-publish-age = "7 days"` makes new resolutions skip versions
  younger than that unless already in `Cargo.lock`; `resolver.incompatible-publish-age = "allow"` turns it off for a
  run. Details and verification: `references/cargo/supply-chain-security.md`.
- The resolver treats yanked versions as unavailable for new locks; `cargo update <crate> --precise <ver>` may name a
  yanked version already in use.

## Cargo.lock policy

Default: commit `Cargo.lock` for every project, libraries included (the Cargo book's current guidance); it makes CI and
local builds identical and turns a dependency bump into a reviewable diff.

| Need | Command or key |
| --- | --- |
| Refuse a silent lockfile change | `--locked` on every CI cargo command |
| Also refuse the network | `--frozen` (= `--locked --offline`); `--offline` alone uses cached data |
| Update everything / one crate | `cargo update` / `cargo update <crate>` |
| Pin a version | `cargo update <crate> --precise 1.2.3` |
| Update workspace crates only | `cargo update --workspace` (`-w`) |
| Lockfile outside a read-only tree (since 1.97) | `[resolver] lockfile-path = ".../Cargo.lock"` (must end in `Cargo.lock`); ignored by `cargo install` |
| Publish without the lockfile | `cargo package --exclude-lockfile` (since 1.87) |

A scheduled CI job that deletes the lockfile (or runs `cargo update`) and tests verifies the latest dependency versions
without weakening the pinned main pipeline.

## Performance notes

- Fewer dependencies and fewer enabled features is the largest compile-time lever; review with `cargo tree -e features`.
- `default-features = false` on heavy crates plus a hand-picked feature list cuts transitive builds; comment the list
  (`references/cargo/manifest.md` comment policy).
- Duplicated versions (`cargo tree -d`) and dual feature sets under resolver 2/3 each cost a full extra compile.
- An exact pin does not speed builds but prevents surprise recompiles from silent `cargo update` runs.
- Unused dependencies: the `cargo::unused_dependencies` lint (since 1.100, `references/cargo/lints-config.md`); older
  Cargo and `[dev-dependencies]` need the tools in `references/cargo/subcommands-tools.md`.

## Sources

- https://doc.rust-lang.org/cargo/reference/specifying-dependencies.html
- https://doc.rust-lang.org/cargo/reference/features.html
- https://doc.rust-lang.org/cargo/reference/resolver.html
- https://doc.rust-lang.org/cargo/reference/resolver.html#publish-age
- https://doc.rust-lang.org/cargo/reference/overriding-dependencies.html
- https://doc.rust-lang.org/cargo/reference/config.html#resolver
- https://doc.rust-lang.org/cargo/guide/cargo-toml-vs-cargo-lock.html
- https://doc.rust-lang.org/cargo/CHANGELOG.html

Verified against Rust 1.100.1 on 2026-12-03.
