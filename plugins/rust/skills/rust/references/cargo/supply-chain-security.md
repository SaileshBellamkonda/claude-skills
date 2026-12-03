# Supply-chain security for Rust projects

Policy gates (cargo-deny), advisory scanning, audit attestations, build-time provenance, and the habits that reduce
dependency risk. A project's own policy wins over these defaults.

Applies to: Cargo 1.85-1.100.1, cargo-deny 0.22.2, cargo-audit 0.23.0, cargo-vet 0.10.3.

## Contents

- Layers and defaults
- cargo-deny
- Advisories: cargo-audit and RustSec
- Audit attestations: cargo-vet
- Provenance: auditable binaries and SBOMs
- Build scripts and proc macros
- Registry and source hygiene
- Publishing safely
- Performance notes

## Layers and defaults

| Layer | Default tool or setting | Runs |
| --- | --- | --- |
| Lockfile authority | Committed `Cargo.lock`, `--locked` on every CI cargo command, exact pins in `[workspace.dependencies]` | Every build |
| Policy gate | cargo-deny with the template config | Every PR |
| Advisory freshness | `cargo deny check advisories` (or `cargo audit`) | PR plus a scheduled daily job: new advisories appear without a code change |
| Review of new dependencies | cargo-vet, or a manual checklist, when risk warrants | On dependency change |
| Artifact provenance | `cargo auditable build`, SBOM | Release builds |
| Cooldown on fresh releases (since 1.100) | `registry.global-min-publish-age = "7 days"` in the committed `.cargo/config.toml` | Every resolve |

Cooldowns (since 1.100): with the key set, the resolver ignores versions published more recently than the age unless
they are already in `Cargo.lock`, so a malicious release has a window to be yanked before a `cargo update` picks it up.
Values are `N seconds|minutes|hours|days|weeks|months` or `"0"` (no cooldown); `"3 years"` is rejected. Verified on
1.100.1 against crates.io: `"36 months"` locked an older `serde_json` than `"0"`, and the resolve line reads "as of N
days ago".

- Related keys: `registries.<name>.min-publish-age` (per registry) and `resolver.incompatible-publish-age` (`"deny"`
  default; `"allow"` disables the check). Both have environment forms (`CARGO_REGISTRY_GLOBAL_MIN_PUBLISH_AGE`,
  `CARGO_RESOLVER_INCOMPATIBLE_PUBLISH_AGE`); set one for a single command that must pull a fresh security fix.
- Cooldown can fail a resolve: when every version a requirement admits is yanked or too new (including an exact
  `=x.y.z` pin to a fresh release) Cargo errors "version X is too new (published N hours ago, minimum age 7 days)"
  and suggests `CARGO_RESOLVER_INCOMPATIBLE_PUBLISH_AGE=allow` or a lower requirement.
- Cargo 1.99 and older ignore the key with a warning ("ignoring `registry.global-min-publish-age` without
  `-Zmin-publish-age`"). A plain `cargo update` can downgrade a locked version newer than the cooldown allows.
  `[resolver]` config does not apply to `cargo install`. Pair it with an update bot using the same minimum age.

## cargo-deny

Template: `assets/templates/deny.toml.template`. Run `cargo deny --locked check` (or one section: `check bans`).
The schema below was validated against cargo-deny 0.20.2 (the template and each key shown parse and fire); 0.22.2 is
the current release (needs Rust 1.95 to build; prebuilt binaries avoid that).

| Section | Default and rationale |
| --- | --- |
| `[graph] all-features = true` | Evaluate every feature's dependencies, not just defaults |
| `[advisories] yanked = "deny"` | A yanked dependency is a build failure; `ignore` entries carry `{ id, reason }` with an exit condition |
| `[advisories] unmaintained`, `unsound` | Values `"all"`, `"workspace"`, `"transitive"`, `"none"`; start at `"workspace"` to gate only direct dependencies, tighten later |
| `[licenses] allow` | Permissive allow-list (MIT, Apache-2.0, BSD, ISC, Unicode-3.0, Zlib, CC0-1.0); per-crate `exceptions = [{ allow = [...], crate = "x" }]` rather than widening the list |
| `[licenses] private = { ignore = true }` | Workspace crates with `publish = false` are exempt |
| `[bans] multiple-versions = "warn"` | Duplicate versions cost compile time and size; warn, then dedupe with `cargo tree -d` |
| `[bans] wildcards = "deny"`, `allow-wildcard-paths = true` | No `*` requirements; path dependencies between members may omit versions |
| `[bans] deny = [{ crate, wrappers, reason }]` | Sole-surface ban: the crate may appear only beneath the named wrapper crates (an unmatched wrapper is reported as `unused-wrapper`) |
| `[[bans.features]]` | `crate`, `deny = ["feature"]`, `reason`: bans one feature of an allowed crate (verified: reported as "feature denied here") |
| `[sources] unknown-registry = "deny"`, `unknown-git = "deny"` | Only crates.io (`allow-registry`) and an explicit `allow-git` list |

Sole-surface bans pair with clippy `disallowed-*` entries: the ban keeps a crate out of the graph except through its one
wrapper; the lint keeps source code off the banned API (`references/cargo/lints-config.md`). Every `ignore`,
`exceptions`,
and `wrappers` entry carries a reason. In GitHub Actions, `EmbarkStudios/cargo-deny-action@v2` runs `check`; pin it by
SHA.

## Advisories: cargo-audit and RustSec

The RustSec advisory database (github.com/rustsec/advisory-db) feeds both cargo-audit and cargo-deny. `cargo audit` scans
`Cargo.lock`; `cargo audit bin <binary>` scans a binary built with `cargo auditable`. Triage each hit: upgrade,
replace, or
`ignore` with a reason and expiry. Advisory kinds: vulnerability, `unmaintained`, `unsound`, `yanked`.

Recent ecosystem moves worth acting on (all RustSec): `chrono` flagged unmaintained (jiff or time recommended),
`rustls-pemfile` unmaintained (use `rustls-pki-types` PEM API), `serde_yaml` archived, `bincode` ended at 2.x with the
3.0.0
tombstone, `pin-utils` unmaintained (use `core::pin::pin!`), and `anyhow` below 1.0.103 unsound
(RUSTSEC-2026-0190). Check `references/deprecations.md` and `references/crates/utilities.md` for current replacements.

## Audit attestations: cargo-vet

cargo-vet records human audits and imports other organizations' audits so new dependency versions need review only when
nobody trusted has reviewed them. Commands: `cargo vet init`, `cargo vet` (check), `cargo vet suggest`, `cargo vet
certify`.
Cost is real: adopt it for security-sensitive services, not by default. The crates.io release is 0.10.3
(`cargo install --locked cargo-vet`); the repository carries a newer tag.

## Provenance: auditable binaries and SBOMs

- `cargo auditable build --release` embeds the dependency list in the binary (under 4 kB in the cited README for 400+
  entries); read it later with `cargo audit bin target/release/<bin>`. Linux, Windows, macOS, and WebAssembly are
  supported. It replaces `cargo build` in the release step only (`cargo install cargo-auditable`, 0.7.8).
- `cargo cyclonedx` (cargo-cyclonedx 0.5.10) writes a CycloneDX SBOM from a project directory; it runs Cargo metadata,
  so do
  not run it on untrusted projects. Nightly adds more accurate data (`-Z sbom`); nightly-only.
- Attach the SBOM and the lockfile to the release; sign the artifact with the CI platform's attestation feature.

## Build scripts and proc macros

Both run arbitrary code with the developer's or CI's privileges at build time, and the editor's analysis step runs them
too. Review new `build-dependencies` and proc-macro crates as code, not data.

- Prefer dependencies without build scripts; `cargo tree -e build` lists build-time edges.
- Build CI in a network-less sandbox or with `--offline` after `cargo fetch`/`cargo vendor` where feasible, so a script
  cannot call out; never give release-signing secrets to the build job.
- Fence risky crates with `[bans] deny` plus `wrappers`, and disable heavy optional features with `[[bans.features]]`.
- Your own build scripts should follow the determinism rules in `references/cargo/build-scripts.md`.

## Registry and source hygiene

- crates.io uses the sparse protocol by default (since 1.70); state it in config so an override is visible
  (`references/cargo/lints-config.md`).
- Typosquats: check the exact name, owner, repository link, download count, and creation date before `cargo add`; a
  one-letter variant of a popular crate is the classic attack. Search before adding, and prefer well-known maintainers.
- `[sources] unknown-registry = "deny"` and `allow-git = []` block surprise sources; prefer a published release to a git
  dependency, and when git is unavoidable pin `rev` and allow-list the URL.
- `cargo vendor` plus source replacement gives an offline, reviewable tree; review the vendor diff on updates.
- Keep `--locked` everywhere (build, test, clippy, doc, install of your own tools), pinning tools with
  `cargo install --locked --version <x.y.z>`. Since 1.100 `cargo install` uses the lockfile packaged in the `.crate` by
  default and `--locked` there is a no-op (older Cargo needs the flag; it warns when the package has no lockfile).
- Turn on `cargo::unused_dependencies` and `unused_workspace_dependencies` (`references/cargo/lints-config.md`): a
  dependency nobody uses is attack surface for free.

## Publishing safely

Use crates.io trusted publishing from a protected release workflow instead of a long-lived token; scope and rotate any
token that remains; keep at least two owners; yank, never delete, a bad release
(`references/cargo/publishing-semver.md`).

## Performance notes

- `check bans licenses sources` needs no network and is cheap per PR; `check advisories` fetches the advisory database,
  so run it in the scheduled job (and on PRs where network access is acceptable).
- Fewer and smaller dependencies reduce every risk above and compile time at once; prune with `cargo shear` or
  `cargo machete` (`references/cargo/subcommands-tools.md`).

## Sources

- https://github.com/EmbarkStudios/cargo-deny
- https://embarkstudios.github.io/cargo-deny/
- https://rustsec.org/
- https://github.com/rustsec/advisory-db
- https://github.com/mozilla/cargo-vet
- https://github.com/rust-secure-code/cargo-auditable
- https://github.com/CycloneDX/cyclonedx-rust-cargo
- https://rust-lang.github.io/rfcs/3691-trusted-publishing-cratesio.html
- https://doc.rust-lang.org/cargo/reference/config.html
- https://doc.rust-lang.org/cargo/reference/resolver.html#publish-age
- https://doc.rust-lang.org/cargo/reference/lints.html
- https://doc.rust-lang.org/cargo/CHANGELOG.html

Verified against Rust 1.100.1 on 2026-12-03.
