# Workspaces and catalogs

Scope: `pnpm-workspace.yaml` as the settings file, where settings live, workspace globs, the `workspace:` protocol, catalogs and the `catalog:` protocol.

Applies to: pnpm 12.0.0 to 12.15.0

## Contents

- [Where settings live](#where-settings-live)
- [`pnpm-workspace.yaml` basics](#pnpm-workspaceyaml-basics)
- [`workspace:` protocol](#workspace-protocol)
- [Workspace settings](#workspace-settings)
- [Catalogs](#catalogs)
- [Splitting settings](#splitting-settings)
- [Sources](#sources)

## Where settings live

| File | Holds |
|---|---|
| `pnpm-workspace.yaml` (repo root) | All pnpm settings for the project, camelCase, plus `packages`, `catalog(s)`, `overrides`, `allowBuilds`, `patchedDependencies`... Use it even in a single-package repo. |
| `~/.config/pnpm/config.yaml` (global; `PNPM_CONFIG_HOME` / `XDG_CONFIG_HOME` move it) | Machine-wide pnpm settings, `_auth`, signing keys. Edit with `pnpm config set -g <key> <value>`. |
| `.npmrc` (project or user) / `auth.ini` | Auth, registry, TLS, proxy and local-address settings only: `//host/:_authToken`, `ca`, `cafile`, `cert`, `key`, `registry`, `@scope:registry`, `proxy`, `https-proxy`, `http-proxy`, `local-address`. |
| `package.json` | `dependencies*`, `peerDependenciesMeta`, `dependenciesMeta`, `publishConfig`, `engines`, `devEngines`, `packageManager`. No `pnpm` field settings. |
| Env vars | `PNPM_CONFIG_<SNAKE_CASE>` / `pnpm_config_<key>`. `npm_config_*` is not read for pnpm settings. |
| CLI | `--<kebab-flag>` or `--config.<kebab-key>=<value>` for one run. |

Rules
- Put every non-auth setting in `pnpm-workspace.yaml`. Settings in the `package.json` `pnpm` field (`pnpm.overrides`, `pnpm.patchedDependencies`, `pnpm.onlyBuiltDependencies`, ...) are ignored with a warning.
- Unknown keys in `pnpm-workspace.yaml` are reported with a "did you mean" suggestion. If the project pins a pnpm version the running pnpm satisfies, the command fails with `ERR_PNPM_UNRECOGNIZED_WORKSPACE_SETTINGS`; otherwise it warns. `pnpm config` never fails on them.
- Check effective values: `pnpm config list` (project + global) and `pnpm config get <key>`.
- `scope` in a project `pnpm-workspace.yaml` is ignored with a warning (since 12.1); use `--scope`, `PNPM_CONFIG_SCOPE` or the global config.
- `${VAR}` placeholders expand in `.npmrc` and `pnpm-workspace.yaml`; `${VAR?}` expands to empty without a warning when unset (since 12.7).
- No `pnpm-workspace.yaml` but a root `package.json` `workspaces` field: `pnpm install` creates `pnpm-workspace.yaml` from it (since 12.7). Never overwrites an existing file.

## `pnpm-workspace.yaml` basics

```yaml
packages:
  - "apps/*"
  - "packages/**"          # nested
  - "../shared"            # parent-relative patterns work
  - "!**/test/**"          # exclusion
```

- Root project is always part of the workspace.
- A glob matching a directory that does not exist yet matches nothing (no error).
- Project order in `packages` does not affect the lockfile.

## `workspace:` protocol

Use it for every inter-package dependency so pnpm never falls back to the registry.

| Spec | Meaning | Published as (local version 1.5.0) |
|---|---|---|
| `workspace:*` | any local version | `1.5.0` |
| `workspace:^` | caret of local version | `^1.5.0` |
| `workspace:~` | tilde of local version | `~1.5.0` |
| `workspace:^1.5.0` | explicit range; fails if local version does not satisfy | `^1.5.0` |
| `workspace:foo@*` | alias to local `foo` | `npm:foo@1.5.0` |
| `workspace:../foo` | by relative path | concrete version |
| `workspace:` (bare) | same as `workspace:*` | `1.5.0` |

- `pnpm pack` / `pnpm publish` rewrite `workspace:` and `catalog:` specs; `npm publish` does not. Always publish with pnpm.
- `pnpm add <pkg> --workspace` saves with `workspace:` and fails if no project provides it.
- `pnpm add <local-pkg>@workspace:^1.2.3` saves `workspace:^` under `saveWorkspaceProtocol: rolling`.
- `pnpm update --workspace` re-points registry ranges of local packages to `workspace:` ranges.

## Workspace settings

| Setting | Default | Notes |
|---|---|---|
| `linkWorkspacePackages` | `false` | `true` links local packages for plain semver ranges (direct deps); `deep` also for subdeps. Prefer explicit `workspace:`. |
| `preferWorkspacePackages` | `false` | Prefer local version over a newer registry one (only matters without `workspace:`). |
| `saveWorkspaceProtocol` | `rolling` | `rolling` writes `workspace:^`/`~`/`*` from `savePrefix`; `true` writes `workspace:<version>`; `false` plain range. |
| `injectWorkspacePackages` | `false` | Hard-linked copies instead of symlinks (per dep: `dependenciesMeta.<name>.injected: true`). See `dependency-control.md`. |
| `sharedWorkspaceLockfile` | `true` | One `pnpm-lock.yaml` at the root. |
| `includeWorkspaceRoot` | `false` | Include root in `-r` commands. |
| `ignoreWorkspaceRootCheck` | `false` | Allow `pnpm add` at the root without `-w`. |
| `disallowWorkspaceCycles` | `false` | Fail on cycles (`ignoreWorkspaceCycles` silences the warning). |
| `workspaceConcurrency` | built-in | Max parallel projects for `-r` (`--workspace-concurrency`; `Infinity` = no limit). |
| `dedupeDirectDeps` | `false` | Skip a project symlink when the root already provides the same resolution. |

Add a root dev tool: `pnpm add -D -w typescript`. Add to one project: `pnpm --filter @acme/api add zod`.

## Catalogs

Define versions once in `pnpm-workspace.yaml`, reference them from any `package.json`.

```yaml
catalog:                 # the "default" catalog
  zod: ^4.1.0
  typescript: ~6.0.0
catalogs:                # named catalogs
  react18:
    react: ^18.3.1
    react-dom: ^18.3.1
  react19:
    react: ^19.1.0
    react-dom: ^19.1.0
```

```json
{
  "dependencies": { "zod": "catalog:", "react": "catalog:react19" },
  "devDependencies": { "typescript": "catalog:" }
}
```

- `catalog:` = `catalog:default`. Named catalogs need `catalog:<name>`.
- Valid in `dependencies`, `devDependencies`, `peerDependencies`, `optionalDependencies`, and in `overrides` (`typescript: "catalog:"`). Also in `pnx`/`dlx` specs (`pnx shx@catalog:`).
- Defining both `catalog` and `catalogs.default` is an error.
- Entry values: semver ranges, npm aliases (`npm:@types/table@6.3.2`), `workspace:` ranges (since 12.2; replaced by a concrete range on publish), `file:`/`link:`/relative paths measured from the `pnpm-workspace.yaml` directory (since 12.6).
- Changing a catalog entry updates the lockfile in place on the next `pnpm install`; `--frozen-lockfile` fails with `ERR_PNPM_LOCKFILE_CONFIG_MISMATCH` until it is re-run.
- `pnpm update` writes new ranges back into the catalog entry a dependency points at.
- `pnpm outdated` / `pnpm update -i` dereference `catalog:` specs.

Catalog settings

| Setting | Values (default) | Effect |
|---|---|---|
| `catalogMode` | `manual` (default), `prefer`, `strict` | How `pnpm add` uses the default catalog. `prefer`: use the catalog entry when it fits, else write a direct range. `strict`: only versions inside the catalog range are allowed (`ERR_PNPM_CATALOG_VERSION_MISMATCH`). |
| `catalogPrune` | `false` | Remove unreferenced catalog entries (default and named) on install. Replaces `cleanupUnusedCatalogs` (still read; `catalogPrune` wins). |
| `saveCatalogName` | unset | Catalog `pnpm add` saves into by default. |

CLI
- `pnpm add zod --save-catalog` -> writes `zod: ^x` to `catalog`, `"zod": "catalog:"` to `package.json`.
- `pnpm add react --save-catalog-name react19` -> named catalog.
- `catalogMode` and `--save-catalog` never move local paths, tarballs or `workspace:<path>` specs into a catalog (since 12.3).

Errors
- `ERR_PNPM_CATALOG_ENTRY_NOT_FOUND_FOR_SPEC`: referenced name missing from that catalog.
- `ERR_PNPM_CATALOG_ENTRY_INVALID_RECURSIVE_DEFINITION`: an entry is itself `catalog:`.

Publishing: `pnpm pack`/`pnpm publish` replace `catalog:` with the entry's range. Verify with `pnpm pack` and inspect `package/package.json` in the tarball.

## Splitting settings

- `packageConfigs` - per-project settings (replaces per-project `.npmrc`). Applies fully when `sharedWorkspaceLockfile: false`; with a shared lockfile pnpm reports entries it cannot honour.
- `include` (since 12.15) - delegate named settings to other YAML files or to a config dependency; each setting has one owner file and commands write back to that owner. Use only when the pinned pnpm is >= 12.15.
- `configDependencies` - packages installed before everything else that can ship pnpmfiles, patches or (since 12.15) settings. Pinned with integrity in `pnpm-lock.yaml`. Add with `pnpm add --config <pkg>`.

## Sources
- https://pnpm.io/pnpm-workspace_yaml
- https://pnpm.io/workspaces
- https://pnpm.io/catalogs
- https://pnpm.io/npmrc
- https://pnpm.io/settings
- https://pnpm.io/blog/releases/11.0
- https://github.com/pnpm/pnpm/blob/main/pnpm/CHANGELOG.md

Verified against pnpm 12.15.0 on 2026-12-02.
