# Cargo subcommands and plugin tools

The built-in commands worth knowing and a catalogue of third-party cargo tools: what each does, how to install it, and
when to reach for it.

Applies to: Cargo 1.85-1.100.1; tool versions as of 2026-12-03 (verify before pinning in a new project).

## Contents

- Built-in commands
- Package selection and common flags
- Plugin tools
- Installing tools
- Performance notes

## Built-in commands

| Command | Use |
| --- | --- |
| `cargo new` / `cargo init` | Scaffold a package (`--lib`, `--bin`; inside a workspace it appends to `members`); `init` refuses the home directory (since 1.95) |
| `cargo add` / `cargo remove` (`rm`) | Edit `[dependencies]`: `cargo add serde -F derive`, `--dev`, `--build`, `--optional`, `--no-default-features`, `--rename`, `-p <member>`; picks a version compatible with `rust-version`. In a workspace, add to the root table first (`references/cargo/workspaces.md`) |
| `cargo info <crate>` (since 1.82) | Version, features, MSRV, and links for a registry crate; needs network |
| `cargo update` | Refresh `Cargo.lock`: `cargo update <crate> --precise <ver>`, `--workspace` (`-w`), `--dry-run` (`-n`), `--recursive`; `--breaking` is unstable |
| `cargo tree` | `-e features`, `-i <crate>` (invert), `-d` (duplicates), `-e no-dev`, `-f "{p} {f}"`, `--depth N`, `--prune <crate>`, `--workspace` |
| `cargo metadata --format-version 1` | JSON graph for tooling; `--no-deps` for manifests only (fast, offline) |
| `cargo fix` | Apply compiler suggestions; `--edition` prepares the next edition, `--edition-idioms`, `--allow-dirty`/`--allow-staged`, `--broken-code` |
| `cargo clippy` / `cargo fmt` | Lint and format (rustup components); CI forms in `references/cargo/ci.md` |
| `cargo doc` | `--no-deps`, `--open`, `--workspace`; set `RUSTDOCFLAGS` for lints |
| `cargo clean` | `-p <crate>`, `--release`, `--profile <name>`, `--doc`, `--workspace` (since 1.93); errors on a `--target-dir` that does not look like a target directory (since 1.97) |
| `cargo vendor` | Copy dependencies to `vendor/` and print the `[source]` config to commit; `--versioned-dirs`, `--respect-source-config`; offline builds |
| `cargo install` | `--locked --version <x.y.z>` for tools, `--path`, `--git`, `--root`, `--debug` (dev-profile build; the flag predates 1.99, the named `debug` profile is since 1.99), `--list`; installs use the release profile; since 1.100 it uses the lockfile packaged in the `.crate` by default and `--locked` is a no-op (older Cargo resolves fresh unless `--locked`) |
| `cargo search`, `cargo fetch`, `cargo generate-lockfile` | Registry search, prefetch for offline builds, lockfile regeneration |
| `cargo locate-project --workspace` | Print the workspace root manifest path as JSON |
| `cargo pkgid [-p <crate>]` | Fully qualified package ID spec (used by `-p` and profile overrides) |
| `cargo package` / `publish` / `yank` / `owner` / `login` | Release flow in `references/cargo/publishing-semver.md` |
| `cargo report future-incompatibilities` | Show saved future-incompatibility reports (enabled by default; `[future-incompat-report] frequency`) |
| `cargo help <cmd>` | Man-style help; nested commands work (`cargo help report future-incompat`, since 1.96) |

`cargo --list` shows installed subcommands (any `cargo-<name>` on `PATH` is a subcommand).

## Package selection and common flags

| Flag | Meaning |
| --- | --- |
| `-p`, `--package <spec>` | One package (spec forms: `name`, `name@ver`); repeatable |
| `--workspace`, `--exclude <spec>` | All members; exclude needs `--workspace` |
| `-m`, `--manifest-path <path>` | Manifest to use (`-m` short form since 1.97; use `--manifest-path` below 1.97) |
| `-F`, `--features`, `--all-features`, `--no-default-features` | Feature selection (`-F` works from any directory with resolver 2 or later) |
| `--locked`, `--offline`, `--frozen` | Lockfile and network guards (`--frozen` = both) |
| `--profile <name>`, `--release` | Profile (`references/cargo/profiles.md`) |
| `--target <triple>` | Cross build; `host-tuple` names the host (since 1.91) |
| `--timings` | HTML timing report in `target/cargo-timings/` |
| `--keep-going` | Continue past failed crates to report all errors |
| `--ignore-rust-version` | Skip the `rust-version` check |
| `--config KEY=VALUE` | One-off config override (`references/cargo/lints-config.md`) |
| `-v`, `-vv`, `-q` | Verbosity; `-vv` shows build-script output |

## Plugin tools

Versions are the newest on crates.io (2026-12-03); all install with `cargo install --locked <name>` unless noted. Tools
whose minimum Rust exceeds the pin need a newer toolchain only to compile them; prefer prebuilt binaries.

| Tool | Purpose | Install | When |
| --- | --- | --- | --- |
| cargo-nextest 0.9.152 | Per-test-process runner: parallel, retries, JUnit, filtering; no doctests | `cargo install --locked cargo-nextest` or prebuilt | Large suites; keep a `cargo test --doc` step |
| cargo-llvm-cov 0.9.2 | Source-based coverage (`--lcov`, `--html`, `--fail-under-lines`) | `cargo install --locked cargo-llvm-cov`; `rustup component add llvm-tools` | Coverage gates in CI |
| cargo-hack 0.6.46 | Feature powerset and per-crate MSRV checks | `cargo install --locked cargo-hack` | Libraries with features; MSRV matrix |
| cargo-semver-checks 0.52.0 | Lint public API against the last release | `cargo install cargo-semver-checks --locked` | Before every library release |
| cargo-machete 0.10.1 | Fast, heuristic unused-dependency finder (Cargo 1.100+ also has the `cargo::unused_dependencies` lint) | `cargo install --locked cargo-machete` | Routine cleanup; accept false positives |
| cargo-shear 1.14.1 | Unused or misplaced dependencies, `--fix` | `cargo install --locked cargo-shear` | Cleanup with auto-fix |
| cargo-udeps 0.1.61 | Accurate unused dependencies; nightly-only (`cargo +nightly udeps`) | `cargo install --locked cargo-udeps` | Occasional audits |
| cargo-outdated 0.20.0 | List newer dependency versions | `cargo install --locked cargo-outdated` | Planned dependency refreshes |
| cargo-expand 1.0.129 | Show macro expansion (drives rustc's nightly `-Zunpretty=expanded`) | `cargo install --locked cargo-expand` | Debugging macros and derives |
| cargo-bloat 0.12.1 | Binary size by function and crate | `cargo install --locked cargo-bloat` | Size work: `cargo bloat --release --crates` |
| cargo-llvm-lines 0.4.48 | LLVM IR lines per generic function | `cargo install --locked cargo-llvm-lines` | Compile-time hot spots |
| cargo-deny 0.22.2 | Advisories, licenses, bans, sources | `cargo install --locked cargo-deny` or the GitHub Action | Every PR (`references/cargo/supply-chain-security.md`) |
| cargo-audit 0.23.0 | RustSec scan of `Cargo.lock` or a binary | `cargo install --locked cargo-audit` | Scheduled advisory checks |
| cargo-vet 0.10.3 | Audit attestations | `cargo install --locked cargo-vet` | High-assurance dependency review |
| cargo-auditable 0.7.8 | Embed the dependency list in binaries | `cargo install cargo-auditable` | Release builds |
| cargo-cyclonedx 0.5.10 | CycloneDX SBOM | `cargo install cargo-cyclonedx` | Release artifacts |
| cargo-binstall 1.29.0 | Install prebuilt tool binaries | Prebuilt download (it needs Rust 1.100 or newer to compile from source) | Fast tool setup in CI and on laptops |
| cargo-msrv 0.19.6 | Find or verify the MSRV | `cargo install cargo-msrv --locked` | Choosing an MSRV; `verify` in CI |
| cargo-insta 1.49.0 | Snapshot review for the `insta` crate | `cargo install --locked cargo-insta` | Snapshot tests: `cargo insta test`, `cargo insta review` |
| cargo-fuzz 0.13.2 | libFuzzer targets; nightly and Unix only | `cargo install --locked cargo-fuzz` | Parsers and untrusted input: `cargo fuzz run <target>` |
| cargo-chef 0.1.78 | Docker dependency-layer caching | `cargo install cargo-chef --locked --version 0.1.78` | Container builds (`references/cargo/cross-compile-containers.md`) |
| cargo-zigbuild 0.24.1 | Cross-compile with zig as linker; glibc version suffixes | `cargo install --locked cargo-zigbuild` | Old-glibc or cross Linux targets |
| cross 0.2.5 (crates.io, old) | Container-based cross builds | `cargo install cross --git https://github.com/cross-rs/cross` | Targets needing system libraries |
| sccache 0.20.1 | Compiler cache (`RUSTC_WRAPPER=sccache`) | `cargo install --locked sccache` or prebuilt | CI and many checkouts (`references/cargo/build-speed.md`) |
| samply 0.13.1 | Sampling profiler to Firefox Profiler | `cargo install --locked samply` | CPU profiling a `profiling`-profile binary: `samply record ./target/profiling/<bin>` |
| cargo-flamegraph 0.6.15 | Flamegraphs via perf/dtrace | `cargo install --locked flamegraph` | `cargo flamegraph --profile profiling --bin <bin>` (flamegraph accepts `--profile`) |
| typos-cli 1.53.0 | Source spell-checker (`typos`) | `cargo install --locked typos-cli` | Cheap CI hygiene |
| cargo-edit 0.13.14 | Adds `cargo upgrade` (add/remove are built in) | `cargo install --locked cargo-edit` | Bumping requirements in manifests |
| cargo-release 1.1.7 | Version bump, tag, publish automation | `cargo install --locked cargo-release` | Release workflows |
| cargo-mutants 27.1.0 | Mutation testing | `cargo install --locked cargo-mutants` | Test-suite quality audits |
| miri | UB detector; rustup component on nightly only | `rustup +nightly component add miri`; `cargo +nightly miri test` | Crates with `unsafe` |

`cargo-binstall` and `taiki-e/install-action` (`@<tool>`) install prebuilt binaries; pin the version either way
(`cargo binstall <tool>@<version>`, `tool: name@version` in the action).

## Installing tools

- Default: `cargo install --locked --version <pin> <tool>` so a tool build is reproducible and uses the tool's own
  lockfile. Installing compiles with the release profile and the current toolchain; the tool's MSRV must not exceed it.
- Install into a CI-cached root with `--root`, or use prebuilt binaries to skip minutes of compilation.
- Keep tool versions in one place (a script or the CI file) and bump them deliberately.
- `cargo install` run inside a project directory picks up that project's `rust-toolchain.toml` pin and
  `.cargo/config.toml`;
  run it from outside the repository, or pass `+<toolchain>`, when the tool needs a different compiler.

## Performance notes

- `cargo metadata --no-deps` and `cargo locate-project` are cheap manifest reads; avoid `cargo metadata` without
  `--no-deps` in hot paths (it resolves the full graph).
- `cargo tree -d` and `cargo tree -e features` need a resolved graph but no compilation.
- Prefer one test runner invocation (`cargo nextest run --workspace`) over many small `cargo test -p` calls when running
  everything; use `-p` only for focused loops.

## Sources

- https://doc.rust-lang.org/cargo/commands/index.html
- https://doc.rust-lang.org/cargo/reference/external-tools.html
- https://doc.rust-lang.org/cargo/CHANGELOG.html
- https://nexte.st
- https://github.com/taiki-e/cargo-llvm-cov
- https://github.com/taiki-e/cargo-hack
- https://github.com/obi1kenobi/cargo-semver-checks
- https://github.com/EmbarkStudios/cargo-deny
- https://github.com/rustsec/rustsec
- https://github.com/foresterre/cargo-msrv
- https://github.com/cargo-bins/cargo-binstall
- https://github.com/mozilla/sccache

Verified against Rust 1.100.1 on 2026-12-03.
