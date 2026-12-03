# Cargo workspaces

Layout and inheritance rules for multi-crate repositories: virtual roots, explicit members, shared metadata, exact
dependency pins, shared lints.

Applies to: Cargo 1.85-1.100.1, edition 2024 (notes for 2021).

## Contents

- Default layout
- Virtual root versus root package
- Members, exclude, default-members
- `[workspace.package]`
- `[workspace.dependencies]`
- `default-features` on inherited dependencies
- `[workspace.lints]`
- Workspace-wide commands
- Scaffolding inside a workspace

## Default layout

Default: a virtual workspace (root manifest has `[workspace]` and no `[package]`), crates under `crates/`, one shared
`Cargo.lock` and `target/`; project conventions win. Full root and member templates:
`assets/templates/Cargo.workspace.toml.template` and `assets/templates/Cargo.member.toml.template`.

```toml
[workspace]
resolver = "3"
members = ["crates/my-crate", "crates/my-product"]

[workspace.package]
edition = "2024"
rust-version = "1.86"
license = "LicenseRef-Contoso-Proprietary"
publish = false
```

The `license` and `publish` values above suit a closed-source workspace: use your own SPDX expression, and drop
`publish = false` for crates you publish.

The `[patch]`, `[replace]`, and `[profile.*]` tables are honoured only in the root manifest; in a member they are
silently ignored. The lockfile and the target directory live at the root.

## Virtual root versus root package

| Shape | Use when | Notes |
| --- | --- | --- |
| Virtual (`[workspace]` only) | Default: several crates, no primary one | Must set `resolver` explicitly. Without it Cargo warns and falls back to resolver 1 even with 2024 members (verified). Bare `cargo build` at the root builds every member. |
| Root package (`[workspace]` plus `[package]`) | One main crate with helpers beside it | `resolver` follows the root package's edition. `cargo build` at the root builds only the root package unless `--workspace` or `default-members`. |

Edition 2024 implies `resolver = "3"` (MSRV-aware, since 1.84). The resolver is global: only the root manifest's value is
read, dependencies' values are ignored.

## Members, exclude, default-members

Default: list members explicitly; project conventions win.

| Form | Behaviour |
| --- | --- |
| `members = ["crates/a", "crates/b"]` | Explicit; a new crate needs a row in the same change. |
| `members = ["crates/*"]` | Glob; every match must contain a `Cargo.toml`. A grouping directory such as `crates/group/` without one fails: "failed to load manifest for workspace member" (verified). |
| `exclude = ["crates/group"]` | Removes a directory from a glob match; this is the only way to keep a glob beside grouping directories. |
| `default-members = [...]` | What bare `cargo build/test` picks at the root. |

- Any path dependency that lives inside the workspace directory becomes a member automatically.
- Why explicit beats a glob in a grouped tree (`crates/<group>/<name>`): the glob also matches the group directories and
  the build fails; a flat `crates/*` tree makes the glob safe and removes the churn.
- A directory outside the root's tree opts in with `package.workspace = "../root"` in the member manifest.

## `[workspace.package]`

Keys a member can inherit with `key.workspace = true`: `version`, `edition`, `rust-version`, `license`,
`license-file`, `publish`, `authors`, `description`, `documentation`, `homepage`, `readme`, `repository`, `keywords`,
`categories`, `include`, `exclude`. `license-file` and `readme` resolve against the workspace root; `include` and
`exclude` against the member.

- Default: inherit `edition`, `rust-version`, `license`, `publish`; set `version` per member.
- Do not use `version.workspace = true` when members version independently: inheritance copies one string to every
  member, so a member's minor or patch can no longer move alone. Use it only for lockstep versioning.
- Intra-workspace dependencies carry both `path` and `version` so a later publish needs no manifest rewrite:

```toml
[workspace.dependencies]
my-crate = { path = "crates/my-crate", version = "0.1.0" }
```

## `[workspace.dependencies]`

Default: every external dependency is declared once, in the root table, pinned exactly; members opt in.

```toml
# root
[workspace.dependencies]
serde = "=1.0.229"
tokio = "=1.54.1"

# member
[dependencies]
serde = { workspace = true, features = ["derive"] }   # features add to the root's
tokio.workspace = true
```

| Rule | Detail |
| --- | --- |
| Exact pin (`=x.y.z`) | Default: each bump is a reviewed diff in one table and `Cargo.lock` stays authoritative. A caret is cargo's own default and fine for a published library that wants flexibility. |
| Inherited entry keys | Only `workspace`, `optional`, `features`, `default-features` (the last since 1.99, 2024 edition); `version` or `path` beside `workspace = true` is an error. |
| `optional` | Not allowed in the root table; set it per member (`dep = { workspace = true, optional = true }`). |
| `features` | Additive: member features union with the root's. |
| Dev and build tables | `[dev-dependencies]`, `[build-dependencies]`, and `[target.*.dependencies]` inherit the same way. |
| Order | Add to the root table first, then reference from the member; bump by editing only the root. |

Exact pins and the resolver: a member (or a published crate) needing a different version of an exactly-pinned
dependency fails to resolve; loosen the pin deliberately rather than adding a second copy.

## `default-features` on inherited dependencies

Verified on 1.100.1 (unchanged since 1.99) with a root entry that does not mention `default-features`:

| Member edition | Cargo | `dep = { workspace = true, default-features = false }` |
| --- | --- | --- |
| 2024 | 1.99+ | Honoured: the member's value overrides the root (RFC 3945). `default-features = true` also overrides a root `false`. |
| 2021 or older | 1.99+ | Ignored, with a warning. |
| 2024 | before 1.99 | Error (an inherited `default-features = false` is rejected unless the root entry also sets it). |
| 2021 or older | before 1.99 | Ignored; defaults stay on (verified on 1.98.1 and 1.86). |

Default for code that must build below 1.99: set `default-features = false` in the root entry and have each member add
the features it needs. Feature unification still applies when members build together: one member leaving defaults on
enables them for all in that build.

## `[workspace.lints]`

```toml
# root
[workspace.lints.rust]
unsafe_code = "deny"
rust_2018_idioms = { level = "warn", priority = -1 }

[workspace.lints.clippy]
all = { level = "warn", priority = -1 }

# member
[lints]
workspace = true
```

- Inheritance is explicit: a member without `[lints] workspace = true` gets none of it. An empty `[lints]` table
  documents an intentional opt-out.
- A member cannot extend the workspace set: `[lints] workspace = true` beside `[lints.rust]` is an error ("cannot
  override `workspace.lints`"). Put every shared lint in the root table; a member that needs a different set writes its
  own full `[lints]` and skips `workspace = true`.
- Since 1.100 Cargo lints police this: `missing_lints_inheritance` warns on a member lacking `[lints]` while
  `[workspace.lints]` exists, and `unused_workspace_dependencies` / `unused_workspace_package_fields` (warn) flag root
  entries no member inherits. `[workspace.lints.cargo]` configures them (verified on 1.100.1; older Cargo only warns
  "unused manifest key").
- Lint contents and priorities: `references/cargo/lints-config.md`.

## Workspace-wide commands

| Goal | Command |
| --- | --- |
| Everything | `cargo build --workspace`, `cargo test --workspace` |
| One member | `cargo test -p my-crate`; `-p` accepts a package spec (`my-crate@0.1.0`) |
| All but some | `cargo clippy --workspace --exclude my-product` (needs `--workspace`) |
| Enable a feature on one member | `cargo build -p my-crate --features fast` (resolver 2 and later accept this from anywhere) |
| From another directory | `cargo check -m path/to/Cargo.toml` (`-m` since 1.97; older: `--manifest-path`) |
| Locked | `cargo test --locked --workspace` |
| Tree | `cargo tree -p my-crate -e features -i serde` |
| Clean workspace members only | `cargo clean --workspace` (since 1.93; cleans only workspace members' artifacts) |

## Scaffolding inside a workspace

`cargo new --lib crates/my-crate` inside a workspace appends the path to an explicit `members` list (verified) but writes
a literal `edition = "2024"`: replace it with the inherited keys (`edition.workspace = true`, and so on) and add
`[lints] workspace = true`. For a glob-based tree the new crate is picked up with no edit. Cargo refuses `cargo init`
in the home directory (since 1.95).

Adding a member crate, in order (project layout, naming and versioning rules win over these defaults):

1. Pick the directory and a name unique across the workspace (follow the project's existing package and directory
   naming).
2. Add the path to `members` in the same change when the list is explicit; an unlisted crate is not built, tested or
   linted by root commands.
3. Write the manifest from `assets/templates/Cargo.member.toml.template`: inherit `edition`, `rust-version`, `license`
   (or `license-file`), `repository` and `publish`; set `version` literally; add `[lints] workspace = true`.
4. Add every new dependency to the root `[workspace.dependencies]` first, including sibling crates (a root `path`
   entry), then reference it with `workspace = true`; never write a bare relative `path` or a local version in the
   member.
5. Create `src/lib.rs` or `src/main.rs` (`assets/templates/lib.rs.template`); keep the `pub` surface minimal.
6. Add the per-crate docs or agent instructions the project requires, then run `scripts/gate.sh`.

## Sources

- https://doc.rust-lang.org/cargo/reference/workspaces.html
- https://doc.rust-lang.org/cargo/reference/specifying-dependencies.html#inheriting-a-dependency-from-a-workspace
- https://doc.rust-lang.org/cargo/reference/resolver.html#resolver-versions
- https://doc.rust-lang.org/cargo/CHANGELOG.html
- https://doc.rust-lang.org/edition-guide/rust-2024/cargo-resolver.html
- https://github.com/rust-lang/rfcs/pull/3945

Verified against Rust 1.100.1 on 2026-12-03.
