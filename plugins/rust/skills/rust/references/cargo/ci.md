# Continuous integration for Rust workspaces

A GitHub Actions pipeline for formatting, lints, tests, docs, policy, MSRV, miri, coverage, and feature coverage, with
the caching and hardening choices behind it.

Applies to: Rust 1.85-1.100.1, GitHub Actions, edition 2024. Full template: `assets/templates/ci.yml.template`.

## Contents

- Jobs and commands
- Toolchain, caching, incremental
- Warnings as errors
- MSRV, nightly, and miri
- Coverage and feature powerset
- Hardening
- Matrix and scheduled runs
- Performance notes

## Jobs and commands

Default: one job per concern so failures read at a glance and jobs run in parallel; `--locked` on every cargo command;
project conventions win.

| Job | Command |
| --- | --- |
| fmt | `cargo fmt --all --check` |
| clippy | `cargo clippy --locked --workspace --all-targets --all-features -- -D warnings` |
| test | `cargo test --locked --workspace --all-features` (runs doctests; nextest does not, so add `cargo test --locked --workspace --doc` when using nextest) |
| doc | `RUSTDOCFLAGS="-D warnings" cargo doc --locked --workspace --no-deps --all-features` |
| deny | `cargo deny --locked check` (action `EmbarkStudios/cargo-deny-action@v2`) |
| msrv | `cargo +<rust-version> check --locked --workspace --all-features` |

`--locked` fails when `Cargo.lock` would change, so a forgotten lockfile update breaks CI instead of drifting. A fmt job
needs no cache. All jobs start with `permissions: contents: read` and a `concurrency` group that cancels superseded runs.

```yaml
name: ci
on:
  push:
    branches: [main]
  pull_request:
permissions:
  contents: read
concurrency:
  group: ${{ github.workflow }}-${{ github.ref }}
  cancel-in-progress: true
env:
  CARGO_TERM_COLOR: always
```

## Toolchain, caching, incremental

- Install the compiler with `dtolnay/rust-toolchain@<version branch>` (the revision selects the toolchain, e.g.
  `@1.100`, `@nightly`; set `with: toolchain:` only together with `@master`). The action has a branch per minor
  (`1.100`, which installs the latest 1.100.x patch) and a `.0` branch (`1.100.0`), but no branch for later patches
  such as 1.100.1. Keep it consistent with `rust-toolchain.toml`: when both exist rustup uses the file
  (`references/cargo/toolchain-targets.md`).
- `with: components: clippy` / `rustfmt` per job; a `minimal` profile install is faster than the default.
- Cache with `Swatinem/rust-cache@v2`: it keys on `Cargo.lock`, the toolchain, and `rust-toolchain*` files, caches
  `~/.cargo` and `./target`, and sets `CARGO_INCREMENTAL=0` itself. Options: `workspaces: ". -> target"` (default),
  `shared-key:` to share one cache across jobs, `save-if: ${{ github.ref == 'refs/heads/main' }}` to save only from the
  default branch, `cache-on-failure: true`. Cache keys include job names; keep them stable.
- Incremental compilation is useless in CI (nothing reuses the artifacts). Cargo 1.99 and later turn it off by default
  when `CI` is set (verified on 1.99.1 and 1.100.1; 1.98 still used incremental). For older Cargo set
  `CARGO_INCREMENTAL: 0` in `env`, or `build.incremental = false` in the config the repository ships.
- Self-hosted or ephemeral runners: persist `$CARGO_HOME/registry` and the target directory with the runner's cache
  mechanism, or use `sccache` (`references/cargo/build-speed.md`).

## Warnings as errors

| Mechanism | Scope |
| --- | --- |
| `cargo clippy ... -- -D warnings` | Arguments after `--` reach clippy-driver for workspace crates only (default for the clippy job) |
| `RUSTFLAGS=-Dwarnings` | Every crate, including dependencies, and it changes the cache key of all of them; avoid in CI |
| `build.warnings = "deny"` (since 1.97) | Lint warnings from local packages fail the build; set per job with `CARGO_BUILD_WARNINGS=deny` |
| `RUSTDOCFLAGS=-D warnings` | rustdoc lints (broken intra-doc links); set in the doc job's `env` |

Default: `-D warnings` in the clippy job, `CARGO_BUILD_WARNINGS=deny` on the build/test jobs when the pin is at least
1.97,
and a `[lints]` table for the project's real lint policy (`references/cargo/lints-config.md`). On older Cargo the
variable is ignored silently, so check the toolchain pin before relying on it. On 1.100+ the same `check` step also
reports `[lints.cargo]` findings such as `unused_dependencies`; set them to `deny` in the manifest, not in the workflow.

## MSRV, nightly, and miri

```yaml
  msrv:
    runs-on: ubuntu-latest
    steps:
      - uses: actions/checkout@v7
      - uses: dtolnay/rust-toolchain@1.86.0     # the workspace rust-version, full x.y.z
      - uses: Swatinem/rust-cache@v2
      - run: cargo +1.86.0 check --locked --workspace --all-features   # explicit +toolchain beats rust-toolchain.toml
```

- The MSRV job checks, not tests (dev-dependencies often need newer Rust); the explicit `+toolchain` is required
  because a
  repository `rust-toolchain.toml` otherwise wins. Equivalent per-crate form: `cargo hack check --locked --workspace
  --rust-version` (install with `taiki-e/install-action@cargo-hack`).
- miri is nightly-only: `dtolnay/rust-toolchain@nightly` with `components: miri`, then `cargo miri test --locked`. Add it
  only for crates with `unsafe`, run it on a schedule or on a labelled PR (it is slow), and pin a dated nightly if it
  flakes.
- Treat other nightly jobs (beta/nightly early warning) as `continue-on-error: true` so a toolchain regression never
  blocks merges.

## Coverage and feature powerset

```yaml
  coverage:
    runs-on: ubuntu-latest
    steps:
      - uses: actions/checkout@v7
      - uses: dtolnay/rust-toolchain@1.100
        with:
          components: llvm-tools
      - uses: taiki-e/install-action@cargo-llvm-cov
      - uses: Swatinem/rust-cache@v2
      - run: cargo llvm-cov --locked --workspace --all-features --lcov --output-path lcov.info

  features:
    runs-on: ubuntu-latest
    steps:
      - uses: actions/checkout@v7
      - uses: dtolnay/rust-toolchain@1.100
      - uses: taiki-e/install-action@cargo-hack
      - uses: Swatinem/rust-cache@v2
      - run: cargo hack check --locked --workspace --feature-powerset --no-dev-deps --depth 2
```

- cargo-llvm-cov (0.9.2) needs the `llvm-tools` component; `--html`, `--fail-under-lines <N>`, and `cargo llvm-cov
  nextest` are available; doctest coverage needs nightly. Upload `lcov.info` with `codecov/codecov-action@v7` if a coverage
  service is used.
- cargo-hack (0.6.46): `--feature-powerset` explodes combinatorially; `--depth 2` bounds it, `--exclude-features a,b`
  removes known-incompatible features, `--no-dev-deps` avoids cargo#4866 feature leakage. Check, do not test, every
  combination.
- `taiki-e/install-action@<tool>` installs a prebuilt binary and is faster than `cargo install`; when compiling from
  source use `cargo install --locked --version <pin>`.

## Hardening

- Pin every third-party `uses:` to a full commit SHA with the tag in a trailing comment (`uses: owner/repo@<sha>  #
  v2.9.3`); tags can move. Get the SHA from the tagged release (`gh api repos/<owner>/<repo>/commits/<tag> --jq .sha`)
  and let an
  update bot propose bumps. The template uses tags for readability.
- Least privilege: `permissions: contents: read` at the top level; grant `id-token: write` or `contents: write` only to
  the release job (`references/cargo/publishing-semver.md`).
- Do not expose secrets to pull requests from forks; keep the release job on tags with a protected environment.
- Run `cargo deny --locked check` on PRs, and the advisory part on a daily schedule
  (`references/cargo/supply-chain-security.md`).
- Pin the cargo tools you install; never `curl | sh` an unpinned script.

## Matrix and scheduled runs

| Dimension | Default |
| --- | --- |
| Toolchain | The pinned stable only on the required checks; add MSRV and an advisory nightly/beta job |
| OS | `ubuntu-latest` for everything; add `macos-latest` and `windows-latest` to the test job only if the code is platform-specific |
| Scheduled | Daily: deny advisories, plus a job that runs without the lockfile (or `cargo update`) to verify the latest dependency versions |

## Performance notes

- Cache saves cost time; save only from the default branch (`save-if`) and restore everywhere.
- `cargo clippy --all-targets --all-features` and `cargo test --all-features` can need different dependency builds; align
  the feature flags across jobs so the cache serves both.
- Run `cargo nextest` (`references/cargo/subcommands-tools.md`) for large suites; keep doctests as a separate `--doc`
  step.
- Resolver 2/3 feature builds, `lto`, and `codegen-units = 1` make `--release` CI slow; test in the dev profile and build
  release artifacts only in the release job.

## Sources

- https://doc.rust-lang.org/cargo/guide/continuous-integration.html
- https://doc.rust-lang.org/cargo/reference/config.html#buildwarnings
- https://github.com/Swatinem/rust-cache
- https://github.com/dtolnay/rust-toolchain
- https://github.com/taiki-e/install-action
- https://github.com/EmbarkStudios/cargo-deny-action
- https://github.com/taiki-e/cargo-llvm-cov
- https://github.com/taiki-e/cargo-hack
- https://docs.github.com/en/actions/security-for-github-actions/security-guides/security-hardening-for-github-actions

Verified against Rust 1.100.1 on 2026-12-03.
