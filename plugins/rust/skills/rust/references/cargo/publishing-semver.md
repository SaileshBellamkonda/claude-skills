# Publishing, versioning, and SemVer for Rust crates

Packaging and publishing with Cargo, tokenless publishing from CI, yanking, what counts as a breaking change, and the
attributes that keep a public API evolvable.

Applies to: Cargo 1.85-1.100.1, crates.io, edition 2024.

## Contents

- Publish checklist
- Publishing a workspace
- Credentials and trusted publishing
- Yanking and ownership
- SemVer rules for Rust APIs
- Keeping an API evolvable
- MSRV bumps and deprecation
- docs.rs metadata
- Performance notes

## Publish checklist

Default: internal crates stay `publish = false`; a crate meant for a registry sets the metadata and passes a dry run.
Project conventions win.

| Step | Command or key |
| --- | --- |
| Required metadata | `description`, `license` or `license-file` (crates.io rejects without one); also `repository`, `readme`, `keywords`, `categories` |
| Intra-workspace dependencies | `path` plus `version` (a path-only dependency is stripped to its `version`; a missing `version` fails the publish) |
| See what ships | `cargo package --list` (check for fixtures, secrets, and large files; tune `include`/`exclude`, `references/cargo/manifest.md`) |
| Build the tarball and verify | `cargo package --locked` (unpacks and builds it; `--no-verify` skips the build) |
| Dry run | `cargo publish --dry-run` (same checks, nothing uploaded) |
| Semver check | `cargo semver-checks` (below) |
| Publish | `cargo publish --locked` |
| Omit the lockfile | `--exclude-lockfile` (since 1.87) on `package`/`publish`; libraries rarely need to ship it, but a binary crate should: since 1.100 `cargo install` uses the packaged lockfile by default |

A `.crate` file is immutable once published: versions cannot be overwritten or deleted, only yanked. A published crate
may only depend on registry crates (git dependencies are rejected), and `[patch]` entries do not travel with it.
`cargo publish` no longer keeps the `.crate` as a final artifact when `build.build-dir` is set (since 1.91); use
`cargo package` for the tarball.

## Publishing a workspace

`cargo publish --workspace` (since 1.90) publishes all publishable members in dependency order;
`cargo publish -p a -p b` selects some; `--exclude` skips some. Members with `publish = false` are skipped. The command
is not atomic: a server error part-way leaves a partially published workspace, so run `--dry-run` first and publish
from a
clean tag. Release automation (cargo-release 1.1.7, crate-ci) can bump versions, tag, and publish.

## Credentials and trusted publishing

| Method | Notes |
| --- | --- |
| API token | `cargo login`, or `CARGO_REGISTRY_TOKEN` in CI; stored in `~/.cargo/credentials.toml`; scope it and rotate it |
| Trusted publishing (OIDC) | crates.io issues a short-lived token to a configured GitHub Actions workflow; no long-lived secret in CI |

Trusted publishing flow (GitHub Actions): publish the first release by hand, then link the GitHub repository to the
crate in
the crates.io settings (see the crates.io trusted-publishing page for the exact fields); the workflow requests an OIDC
identity token and the auth action exchanges it for a crates.io token that lasts about 30 minutes and is revoked when
the job ends:

```text
permissions:
  id-token: write          # lets the job mint the OIDC identity token
steps:
  - id: auth
    uses: rust-lang/crates-io-auth-action@<pinned commit SHA>   # outputs a short-lived token
  - run: cargo publish --locked
    env:
      CARGO_REGISTRY_TOKEN: ${{ steps.auth.outputs.token }}   # the action's `token` output
```

Default: publish from a dedicated release workflow on tags, gated by a protected environment. Pin the action by commit
SHA (`references/cargo/ci.md`). Check the crates.io trusted-publishing page for the current action version and inputs.

## Yanking and ownership

- `cargo yank --version 1.0.1` stops new lockfiles from selecting that version; existing lockfiles keep working.
  `cargo yank --version 1.0.1 --undo` reverses it. Yank for a broken or insecure release; a yank deletes nothing.
- A yanked version is treated as unavailable by the resolver for new locks; `cargo update <crate> --precise <ver>` can
  still name one.
- `cargo owner --add <github-user|github:org:team>` / `--remove`; keep at least two owners.
- The deny policy rejects yanked dependencies (`references/cargo/supply-chain-security.md`).

## SemVer rules for Rust APIs

Cargo treats `0.y.z` changes in `y` as breaking, `0.0.z` always. After 1.0, per the Cargo SemVer guide:

| Change | Level |
| --- | --- |
| Remove, rename, or move a public item; remove a feature | Major |
| Add a public item (function, type, module, feature) | Minor |
| Change a function signature, add or remove a parameter, tighten generic bounds | Major |
| Loosen generic bounds, add a defaulted type parameter | Minor |
| Add a required trait item; change a trait item's signature | Major |
| Add a defaulted trait item; add an inherent item | Possibly-breaking (name clashes, method resolution) |
| Add an enum variant, or a field to a variant, without `#[non_exhaustive]` | Major |
| Add a private field to a struct whose fields are all public; add a public field when none are private | Major |
| Add or remove private fields when one already exists | Minor |
| Add `#[non_exhaustive]` to an existing item | Major |
| Change layout of a `#[repr(C)]` or well-defined type | Major |
| Make an `unsafe fn` safe | Minor |
| Require `std` where `no_std` worked; capture more generics in a return-position `impl Trait` | Major |
| Raise `rust-version`; add platform requirements | Possibly-breaking |
| Introduce new lints (warnings) | Minor |

Default: when unsure, treat it as breaking, and run `cargo semver-checks` (0.52.0; stable toolchain): it lints the public
API against the last release on the registry. Useful flags: `--baseline-version <X.Y.Z>`, `--baseline-rev <git rev>`,
`--package <crate>`; the `obi1kenobi/cargo-semver-checks-action` GitHub Action runs it in CI. It cannot see behaviour
changes,
so a changed contract still needs a human call.

## Keeping an API evolvable

Verified on 1.100.1 (clippy clean):

```rust
//! SemVer-friendly public surface.

/// Options for a request; new fields can be added without a major bump.
#[derive(Debug, Clone, Default)]
#[non_exhaustive]
pub struct Options {
    /// Maximum retries.
    pub retries: u32,
}

impl Options {
    /// Sets the retry count (builder methods keep construction possible outside the crate).
    #[must_use]
    pub fn with_retries(mut self, retries: u32) -> Self {
        self.retries = retries;
        self
    }
}

/// Failure kinds; adding a variant is not a breaking change.
#[derive(Debug)]
#[non_exhaustive]
pub enum Error {
    /// The input was rejected.
    Invalid,
}

/// Old entry point.
#[deprecated(since = "0.3.0", note = "use `run` instead")]
pub fn execute() -> Result<(), Error> {
    run(&Options::default())
}

/// New entry point.
///
/// # Errors
///
/// Returns [`Error::Invalid`] never today; kept fallible for forward compatibility.
pub fn run(_options: &Options) -> Result<(), Error> {
    Ok(())
}
```

- `#[non_exhaustive]` on a public struct or enum: downstream crates cannot construct the struct with a literal or match
  the enum exhaustively, so later additions stay minor. It has no effect inside the defining crate.
- Keep fields private and expose accessors or builders when the type may grow; seal traits you do not want implemented
  downstream (a private supertrait) so adding methods stays minor.
- Re-exported types are part of your API: a dependency's major bump is your major bump if its types appear in your public
  signatures. Prefer your own wrapper types at the boundary.
- Feature flags are API: adding is minor, removing or renaming is major; features must stay additive
  (`references/cargo/dependencies-features.md`).
- `#[deprecated(since = "x.y.z", note = "...")]` always names the replacement; remove only at the next major.

## MSRV bumps and deprecation

Raising `rust-version` is a possibly-breaking change. Default policy: state a window, bump only in a minor release (never
a patch), note it in the changelog, and keep one MSRV CI job (`references/cargo/toolchain-targets.md`). Deprecate for at
least one minor release before removing, and bump the major on removal. Pre-1.0 crates may break in a minor but should
still deprecate first.

## docs.rs metadata

docs.rs builds with a nightly compiler and passes `--cfg docsrs` (an expected cfg name by default, so no check-cfg
entry is
needed). Configure under `[package.metadata.docs.rs]`:

```toml
[package.metadata.docs.rs]
all-features = true
rustdoc-args = ["--cfg", "docsrs"]
targets = ["x86_64-unknown-linux-gnu"]   # [] builds only the default target; additional-targets adds without replacing
```

Other keys: `features`, `no-default-features`, `default-target`, `rustc-args`, `cargo-args`. Gate nightly-only doc
attributes
(`doc(cfg)`) behind `cfg_attr(docsrs, ...)` so stable builds stay clean.

## Performance notes

- Smaller tarballs (use `exclude` for fixtures, benches data, and CI files) publish and download faster.
- `cargo package --locked` rebuilds the crate once; a workspace publish verifies each member, so a dry run costs a full
  build.
- API stability pays back in compile time too: gratuitous major bumps force dependents to re-resolve and rebuild.

## Sources

- https://doc.rust-lang.org/cargo/reference/publishing.html
- https://doc.rust-lang.org/cargo/reference/semver.html
- https://doc.rust-lang.org/cargo/reference/manifest.html
- https://doc.rust-lang.org/reference/attributes/type_system.html#the-non_exhaustive-attribute
- https://doc.rust-lang.org/reference/attributes/diagnostics.html#the-deprecated-attribute
- https://rust-lang.github.io/rfcs/3691-trusted-publishing-cratesio.html
- https://github.com/rust-lang/crates-io-auth-action
- https://github.com/obi1kenobi/cargo-semver-checks
- https://docs.rs/about/metadata

Verified against Rust 1.100.1 on 2026-12-03.
