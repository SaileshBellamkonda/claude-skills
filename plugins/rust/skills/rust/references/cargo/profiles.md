# Cargo profiles

Built-in and custom profiles, every setting with its default, per-package overrides, and a default configuration for
fast dev builds and small, fast release builds.

Applies to: Cargo 1.85-1.100.1, edition 2024 (notes for 2021).

## Contents

- Defaults to reach for
- Built-in profiles
- Settings
- Custom profiles
- Overrides
- Panic strategy and tests
- Other levers
- Performance notes

## Defaults to reach for

Profiles are read from the workspace root manifest only (member and dependency `[profile]` tables are ignored). The
root template ships this set in `assets/templates/Cargo.workspace.toml.template`; project conventions win.

```toml
[profile.dev]
debug = "line-tables-only"       # backtraces keep file:line; much less debuginfo to generate and link

[profile.dev.package."*"]
opt-level = 2                    # dependencies (not workspace members) optimized once, cached

[profile.release]
panic = "abort"
lto = "thin"
codegen-units = 1
strip = "symbols"

[profile.profiling]              # cargo build --profile profiling
inherits = "release"
debug = true
strip = "none"
```

Trade-offs of the release block: `panic = "abort"` shrinks the binary and drops unwinding but turns every panic into
process exit (a panicking async task no longer reports through its join handle; `catch_unwind` stops working); keep
`unwind` for services that must survive a panic. `codegen-units = 1` plus LTO gives the best code at the slowest build.

## Built-in profiles

| Profile | Selected by | Inherits | Output dir |
| --- | --- | --- | --- |
| `dev` | `build`, `check`, `run`, `rustc` | - | `target/debug` |
| `release` | `--release`, `cargo install` | - | `target/release` |
| `test` | `cargo test` | `dev` | `target/debug` |
| `bench` | `cargo bench` | `release` | `target/release` |
| `debug` (since 1.99) | `--profile debug`, `cargo install --debug` | `dev` | `target/debug` |

`debug` is currently identical to `dev` (verified: it builds into `target/debug`). It exists so `dev` can later move away
from debugging defaults; use `--profile debug` in scripts that need a debugging build. On Cargo before 1.99 the name is
reserved: `--profile debug` fails with "profile name `debug` is reserved". Custom profiles go in `target/<name>`.

## Settings

| Key | Values | `dev` | `release` |
| --- | --- | --- | --- |
| `opt-level` | `0`-`3`, `"s"`, `"z"` | 0 | 3 |
| `debug` | `0`/`false`/`"none"`, `"line-directives-only"`, `"line-tables-only"`, `1`/`"limited"`, `2`/`true`/`"full"` | `true` | `false` |
| `split-debuginfo` | rustc values | platform default (`unpacked` on macOS) | same |
| `strip` | `"none"`, `"debuginfo"`, `"symbols"` (`true` = symbols, `false` = none) | `"none"` | `"none"` |
| `debug-assertions` | bool | true | false |
| `overflow-checks` | bool | true | false |
| `lto` | `false` (thin-local), `"off"`, `"thin"`, `true`/`"fat"` | false | false |
| `panic` | `"unwind"`, `"abort"` | unwind | unwind |
| `incremental` | bool | true | false |
| `codegen-units` | integer > 0 | 256 | 16 |
| `rpath` | bool | false | false |

- `"s"`/`"z"` optimize for size; measure, they are not always smaller. rustc's `-O` flag means `opt-level=3` (since
  1.86).
- `lto = false` still runs thin LTO across one crate's codegen units (not when `codegen-units = 1` or `opt-level = 0`);
  `"off"` disables it entirely. `"thin"` captures most of fat LTO's gain for far less link time.
- `debug = "line-tables-only"` is the smallest setting that keeps symbolized backtraces. `strip = "symbols"` removes the
  symbol table too: profiling and symbolized crash reports then need the `profiling` profile or split debuginfo.
- `debug-assertions` also controls `cfg(debug_assertions)`; build scripts see it as `CARGO_CFG_DEBUG_ASSERTIONS`
  (since 1.93).
- `incremental` applies to workspace members and path dependencies only. Cargo turns it off by default when the `CI`
  environment variable is set (since 1.99; verified). `CARGO_INCREMENTAL=0|1` and `build.incremental` override the
  profile.
- `trim-paths` is nightly-only on 1.100.1 (a stable manifest using it errors).

Any key can be set outside the manifest, which wins: `cargo --config profile.dev.opt-level=1 build` or
`CARGO_PROFILE_DEV_OPT_LEVEL=1`.

## Custom profiles

A custom profile must name its parent with `inherits`; output goes to `target/<name>`.

```toml
[profile.release-debuginfo]
inherits = "release"
debug = "line-tables-only"       # shipped binary with backtraces but a small symbol footprint
strip = "none"
```

Run with `cargo build --profile release-debuginfo`. The `profiling` profile above is the default for perf, flamegraph,
and
samply (`references/cargo/subcommands-tools.md`). Do not name a custom profile `debug` if the project builds below 1.99.

## Overrides

| Table | Applies to |
| --- | --- |
| `[profile.dev.package.foo]` | one package (`"foo:2.1.0"` selects a version) |
| `[profile.dev.package."*"]` | every non-workspace-member package |
| `[profile.dev.build-override]` | build scripts, proc macros, and their dependencies (default `opt-level = 0`, `debug = false`) |

Precedence, first match wins: named package, `"*"`, `build-override`, the profile, then Cargo's default. Overrides cannot
set `panic`, `lto`, or `rpath`.

- Raising `opt-level` on a dependency that exports generics may not speed it up: generic code is compiled in the
  instantiating crate with that crate's level. At level 2 or 3 a crate also stops sharing monomorphizations with others;
  if compile time matters more than dependency speed, try `opt-level = 1`.
- A dependency that is both normal and build-dependency may compile twice when `build-override` differs from the
  normal setting.
- Reduce dev build work further with `[profile.dev.package."*"] debug = false` (official build-performance advice).
- `hint-mostly-unused` is nightly-only (stable 1.100.1 warns "ignoring `hint-mostly-unused` profile option"); applying
  it to `"*"` slows builds, and Cargo 1.100 has a `blanket_hint_mostly_unused` lint for that.

## Panic strategy and tests

Tests, benchmarks, build scripts, and proc macros ignore `panic = "abort"` (the test harness needs unwinding), and a test
build forces the whole dependency tree to unwind. Default: do not rely on `cargo test` exercising abort behaviour; test
abort-specific paths with a subprocess or an integration test running the real binary. On Linux, `panic = "abort"` builds
emit unwind tables (since 1.92) so backtraces work; `-C force-unwind-tables=no` in `build.rustflags` restores the old,
smaller output.

## Other levers

| Goal | Setting |
| --- | --- |
| Smaller binary | `opt-level = "s"` or `"z"`, `lto`, `strip`, `panic = "abort"`, fewer features; inspect with cargo-bloat |
| Faster link in dev | `debug = "line-tables-only"` or `false`, `split-debuginfo`, faster linker (`references/cargo/build-speed.md`) |
| Alternative codegen backend (`codegen-backend = "cranelift"`) | nightly-only |
| Machine-specific code | `-C target-cpu=native` in `.cargo/config.toml` `rustflags` for local use only; never for distributed binaries |

## Performance notes

- Dev-loop speed comes from less debuginfo and cached optimized dependencies, not from `opt-level` on workspace crates.
- Release speed: `lto = "thin"` or `true`, `codegen-units = 1`, `panic = "abort"` where acceptable; verify with
  benchmarks (`references/performance/profiling.md`) rather than assuming.
- Each custom profile keeps its own `target/<name>` tree: a `profiling` profile costs a full rebuild once and disk after.
- Setting `incremental = false` for release/CI is already the default; for dev it trades re-compile speed for a smaller
  `target/` (useful in throwaway worktrees).

## Sources

- https://doc.rust-lang.org/cargo/reference/profiles.html
- https://doc.rust-lang.org/cargo/reference/config.html#profile
- https://doc.rust-lang.org/cargo/guide/build-performance.html
- https://doc.rust-lang.org/cargo/CHANGELOG.html
- https://doc.rust-lang.org/stable/releases.html

Verified against Rust 1.100.1 on 2026-12-03.
