# Clippy and lint policy

Set the lint policy once at the workspace root, warn on `all` plus `pedantic`, cherry-pick a few `restriction` lints,
justify every suppression with `#[expect(..., reason)]`, and fail CI on warnings.

Applies to: Rust 1.85-1.100.1, edition 2024 (clippy 0.1.100). Lint names verified against clippy 0.1.100.

## Contents

- Lint groups
- Default policy (workspace)
- Re-allows and doc lints
- Restriction lints worth cherry-picking
- Suppressing with `#[expect]`
- clippy.toml
- Sole-surface enforcement
- CI and applying fixes
- Recent renames and moves
- Performance notes
- Sources

## Lint groups

| Group | Default level | Meaning |
| --- | --- | --- |
| `correctness` | deny | Code that is almost certainly wrong |
| `suspicious` | warn | Probably wrong or confusing |
| `style` | warn | Non-idiomatic code |
| `complexity` | warn | Needlessly complicated code |
| `perf` | warn | Code with a faster equivalent |
| `pedantic` | allow | Stricter, occasionally noisy; opt in |
| `restriction` | allow | Bans a feature or pattern; never enable the whole group (`blanket_clippy_restriction_lints` warns) |
| `nursery` | allow | Not yet stable lints; may have false positives |
| `cargo` | allow | Manifest hygiene (`multiple_crate_versions`, `wildcard_dependencies`, `cargo_common_metadata`); distinct from Cargo's own `[lints.cargo]` (since 1.100, `references/cargo/lints-config.md`) |

`clippy::all` = `correctness` + `suspicious` + `style` + `complexity` + `perf`.

## Default policy (workspace)

Default: project conventions win; otherwise define lints once in the root manifest and have every member inherit them.
Give a whole group `priority = -1` so an individual lint line (priority 0) can override it.

```toml
[workspace.lints.rust]
unsafe_code = "deny"                                   # deny, not forbid: a module may opt in locally
rust_2018_idioms = { level = "warn", priority = -1 }
unreachable_pub = "warn"
missing_docs = "warn"
missing_debug_implementations = "warn"

[workspace.lints.clippy]
all = { level = "warn", priority = -1 }
pedantic = { level = "warn", priority = -1 }
module_name_repetitions = "allow"
missing_errors_doc = "allow"
missing_panics_doc = "allow"
```

```toml
# each member
[lints]
workspace = true
```

- `unsafe_code = "deny"` with a local `#![allow(unsafe_code)]` (or `#[expect(unsafe_code, reason = "...")]`) only in
  the module that needs it, a `# Safety` doc on every `unsafe fn`, and a `// SAFETY:` comment at every block (see
  `references/language/unsafe.md`).
- A member either inherits the table whole (`workspace = true`) or declares its own; extra lint keys beside
  `workspace = true` are an error.
- Add `clippy::cargo` only for publishable crates; it flags manifest metadata.
- A new lint group member appearing in a toolchain upgrade can fail CI: pin the toolchain exactly and upgrade
  deliberately (fix or `expect` the new findings in the same change).

## Re-allows and doc lints

`pedantic` is useful but noisy in a few places; the re-allows above are the usual set.

| Lint | Why allow (default) |
| --- | --- |
| `module_name_repetitions` | `error::Error` style names are normal in public APIs |
| `missing_errors_doc` / `missing_panics_doc` | Enforce `# Errors` / `# Panics` by review instead, to avoid boilerplate on trivial wrappers; keep them on if the project wants a mechanical gate |
| `must_use_candidate` | Allow only if it is noise for the crate; otherwise add `#[must_use]` |
| `doc_markdown` | Keep on and list product names in `doc-valid-idents` instead of allowing |

Mechanical doc gates available when wanted: `missing_docs` (rustc), `clippy::missing_errors_doc`,
`clippy::missing_panics_doc`, `clippy::missing_safety_doc` (warn by default, keep it).

## Restriction lints worth cherry-picking

Enable individually, as `warn` (or `deny` in a sole-surface policy); each is a `restriction` lint.

| Lint | Use |
| --- | --- |
| `unwrap_used`, `expect_used` | Libraries and servers: return errors. Tests are exempted by `allow-*-in-tests` |
| `allow_attributes_without_reason` | Every `#[allow]`/`#[expect]` must say why |
| `allow_attributes` | Forces `#[expect]` over `#[allow]` (so stale suppressions surface) |
| `undocumented_unsafe_blocks` | Every `unsafe {}` needs a `// SAFETY:` comment |
| `dbg_macro`, `todo`, `unimplemented` | Keep scaffolding out of committed code |
| `print_stdout`, `print_stderr` | Libraries log through a facade, never print |
| `indexing_slicing` | Parsers and decoders handling untrusted input |
| `panic`, `unreachable` | Strict no-panic crates only |
| `disallowed_methods`, `disallowed_types`, `disallowed_macros` | The sole-surface mechanism below |

## Suppressing with `#[expect]`

Default: use `#[expect(lint, reason = "...")]` (since 1.81) instead of `#[allow]`. An `expect` that no longer fires
becomes a warning (`unfulfilled_lint_expectations`), so dead suppressions clean themselves up.

```rust
#![warn(clippy::pedantic, clippy::allow_attributes, clippy::allow_attributes_without_reason)]

/// Narrows a value the caller has already bounded to a byte.
#[expect(clippy::cast_possible_truncation, reason = "callers pass values below 256")]
#[must_use]
pub fn to_byte(x: u32) -> u8 {
    x as u8
}

/// Parses a decimal port.
///
/// # Errors
///
/// Returns the parse error for non-numeric or out-of-range input.
pub fn port(s: &str) -> Result<u16, std::num::ParseIntError> {
    s.parse()
}

#[cfg(test)]
mod tests {
    #[test]
    fn narrows_small_values() {
        assert_eq!(super::to_byte(200), 200);
    }
}
```

- Scope the attribute to the smallest item; never `#![allow(clippy::pedantic)]` on a crate.
- Use `#[allow]` only where `expect` cannot work: macro-generated code or lints that fire only on some cfgs.
- `reason` names the invariant that makes the code correct, not "false positive".

## clippy.toml

Template: `assets/templates/clippy.toml.template`. Keys below were accepted by clippy 0.1.100.

| Key | Purpose |
| --- | --- |
| `msrv = "1.86"` | Do not suggest newer-than-MSRV APIs; match `rust-version` in the manifest |
| `doc-valid-idents = ["..", "Contoso"]` | Names `doc_markdown` must not flag; `".."` keeps clippy's built-in list |
| `disallowed-methods`, `disallowed-types`, `disallowed-macros` | Banned paths, each `{ path, reason }` |
| `avoid-breaking-exported-api = true` | Do not fire lints whose fix would change public API (default true) |
| `too-many-arguments-threshold = 7` | Parameter count before `too_many_arguments` |
| `cognitive-complexity-threshold` | Used by `cognitive_complexity` (nursery) |
| `allow-unwrap-in-tests`, `allow-expect-in-tests`, `allow-print-in-tests`, `allow-dbg-in-tests`, `allow-panic-in-tests`, `allow-indexing-slicing-in-tests` | Exempt `#[cfg(test)]` code from the matching restriction lint; `allow-unwrap-in-tests` covers `tests/` integration tests since 1.100 (verified: `unwrap_used` stops firing there; it still fired on 1.99.1) |

An unknown key is a hard error, so a typo cannot silently disable a rule. `clippy.toml` (or `.clippy.toml`) is found
from the crate or workspace root; `CLIPPY_CONF_DIR` overrides the lookup directory.

## Sole-surface enforcement

When one wrapper crate must own a capability (configuration reads, time, a collections policy), ban the underlying
std/third-party path everywhere else, with a `reason` that names the replacement, and make the three lints `deny`.

```toml
# clippy.toml
disallowed-methods = [
  { path = "std::env::var", reason = "read configuration only through the my-config crate" },
]
disallowed-types = [
  { path = "std::collections::HashMap", reason = "use my_collections::StableMap for deterministic iteration" },
]
disallowed-macros = [
  { path = "std::dbg", reason = "remove debugging output before commit" },
]
```

```toml
# [workspace.lints.clippy]
disallowed_methods = "deny"
disallowed_types = "deny"
disallowed_macros = "deny"
```

The wrapper crate itself opts out with `#![expect(clippy::disallowed_methods, reason = "this crate is the sole
surface")]`. Pair with a dependency-graph ban (cargo-deny `bans`) so the banned crate cannot re-enter by another
route.

## CI and applying fixes

```text
cargo clippy --locked --workspace --all-targets --all-features -- -D warnings
cargo clippy --fix --workspace --all-targets --allow-dirty    # applies machine-applicable suggestions
```

- `-D warnings` turns every warning, including `unfulfilled_lint_expectations`, into an error. Since 1.100 an
  `#[expect(dead_code)]` nested inside an item rustc already reports as dead no longer produces an unfulfilled
  expectation (verified: two warnings on 1.99.1, none on 1.100.1), so remove such an inner `expect` with the dead code.
- Since 1.97 `[build] warnings = "deny"` (or `CARGO_BUILD_WARNINGS=deny`) does the same for the whole cargo run
  (rustc and clippy warnings); values are `warn`, `allow`, `deny`. Prefer it over a blanket `RUSTFLAGS=-D warnings`,
  which changes the build fingerprint and invalidates the cache.
- `--all-targets` includes tests, benches and examples; `--all-features` catches feature-gated code.
- `cargo clippy --fix` refuses a dirty tree without `--allow-dirty` / `--allow-staged`; review the diff, then run the
  tests.
- Run clippy on the pinned toolchain only; lint sets change between releases.

## Recent renames and moves

| Change | Since | Action |
| --- | --- | --- |
| `needless_if` renamed `needless_ifs` | 1.93 | Update `allow`/`expect`/config references |
| `collapsible_else_if` moved to `pedantic` | 1.94 | No longer warns by default; enable with the group |
| `nonminimal_bool` moved to `pedantic` | 1.97 | Same |
| `from_iter_instead_of_collect` removed | deprecated 1.98 | Delete references; clippy 0.1.100 reports "has been removed" |
| `cargo_common_metadata` stops checking `package.readme`; `cargo clippy --explain <lint>` works again | 1.100 | Nothing to change; drop a workaround for either |
| `option_zip_none` (suspicious), `needless_nonzero_get` (complexity) added | 1.100 | New warnings on upgrade: `x.zip(None)` always yields `None`; call the method on the `NonZero` itself (`nz.get().leading_zeros()` becomes `nz.leading_zeros()`) |

Referencing a removed or renamed lint triggers `renamed_and_removed_lints`; fix the name rather than silencing it.

## Performance notes

- `cargo clippy` shares the check cache with `cargo check`; running it in CI on the same target dir is cheap after the
  first build.
- `--all-targets --all-features` roughly doubles the compile work of a plain `cargo check`; keep it in CI, not in
  every save hook.
- Some `nursery`/`pedantic` lints (`cognitive_complexity`, `large_stack_arrays`) signal real performance problems;
  keep them on rather than allowing the group.

## Sources

- https://doc.rust-lang.org/clippy/lints.html
- https://doc.rust-lang.org/clippy/configuration.html
- https://doc.rust-lang.org/clippy/usage.html
- https://rust-lang.github.io/rust-clippy/master/index.html
- https://github.com/rust-lang/rust-clippy/blob/master/CHANGELOG.md
- https://doc.rust-lang.org/cargo/reference/manifest.html#the-lints-section
- https://doc.rust-lang.org/cargo/reference/config.html#buildwarnings
- https://doc.rust-lang.org/reference/attributes/diagnostics.html#the-expect-attribute

Verified against Rust 1.100.1 (clippy 0.1.100) on 2026-12-03.
