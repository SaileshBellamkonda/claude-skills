# Pitfalls

Scope: common pnpm 12 mistakes and confusing errors -> cause -> fix.

Applies to: pnpm 12.0.0 to 12.15.0

## Contents

- [Install and lockfile errors](#install-and-lockfile-errors)
- [Settings and config](#settings-and-config)
- [Builds and scripts](#builds-and-scripts)
- [Supply-chain gates](#supply-chain-gates)
- [Workspaces, catalogs, publish](#workspaces-catalogs-publish)
- [Module resolution / layout](#module-resolution--layout)
- [Sources](#sources)

## Install and lockfile errors

| Symptom | Cause | Fix |
|---|---|---|
| `ERR_PNPM_OUTDATED_LOCKFILE` in CI | `package.json` changed without updating the lockfile; CI defaults to frozen | Run `pnpm install` locally, commit `pnpm-lock.yaml`. |
| `ERR_PNPM_LOCKFILE_CONFIG_MISMATCH` | `overrides`, catalogs, `patchedDependencies`, peer settings or pnpmfile changed since lockfile was written | `pnpm install` locally, commit. The error names the setting. |
| `--frozen-lockfile=false` rejected | Removed in 12.0 | `--no-frozen-lockfile`. |
| Lockfile rewritten on first pnpm 12 install | Cyclic deps / peer variants now resolved canonically; git deps on GitHub/GitLab/Bitbucket now recorded as HTTPS | Expected one-time diff; commit it. |
| `ERR_PNPM_MISSING_TARBALL_INTEGRITY` | Lockfile entry without integrity (old pnpm, hand edit) | `pnpm install --fix-lockfile` or regenerate. |
| Merge conflict in `pnpm-lock.yaml` | Two branches changed deps | Take either side, run `pnpm install`, commit. Do not hand-merge. |
| Private GitHub dep now fails over SSH | Known hosts always resolve via HTTPS in pnpm 12 | `git config --global url."git@github.com:".insteadOf https://github.com/` or an HTTPS token. |
| pnpm runs a different version than installed | `devEngines.packageManager`/`packageManager` pin switches version (`pmOnFail: download`) | Intended. Update the pin or `pnpm with current <cmd>`. |
| `ERR_PNPM_SUDO_NOT_SUPPORTED` | `pnpm setup`/`self-update`/`add -g` via sudo | Run as the user; set `PNPM_HOME`. |

## Settings and config

| Symptom | Cause | Fix |
|---|---|---|
| `ERR_PNPM_UNRECOGNIZED_WORKSPACE_SETTINGS` / "not recognized ... did you mean" | Typo or a removed setting (`onlyBuiltDependencies`, `useNodeVersion`, `allowNonAppliedPatches`, `injected`) | Use the suggested name; see `deprecations.md`. |
| Setting in `.npmrc` has no effect | Since pnpm 11 only auth, registry, TLS, proxy and local-address settings are read from `.npmrc` | Move to `pnpm-workspace.yaml` (camelCase). |
| `pnpm.overrides` in `package.json` ignored (warning) | `pnpm` field no longer read | Move to `pnpm-workspace.yaml` `overrides`. |
| `npm_config_*` env var ignored | pnpm reads `pnpm_config_*` / `PNPM_CONFIG_*` | Rename the variable. |
| kebab-case key ignored in YAML | YAML keys are camelCase | `nodeLinker`, not `node-linker`. |
| Nested `catalog: { mode, entries }` or `overrides: { rules }` fail to parse | Those forms are newer than 12.15 | Use top-level `catalogMode` and flat `overrides`. |
| `scope` in project `pnpm-workspace.yaml` ignored | Security change 12.1 | `--scope`, `PNPM_CONFIG_SCOPE` or global config. |

## Builds and scripts

| Symptom | Cause | Fix |
|---|---|---|
| `ERR_PNPM_IGNORED_BUILDS`, install exits 1 | `strictDepBuilds: true` and a dep has an unapproved build | Add `pkg: true` (or `false`) under `allowBuilds`, or `pnpm approve-builds`. |
| `allowBuilds` has `pkg: set this to true or false` | Placeholder pnpm appended | Replace with `true`/`false`; placeholder keeps it blocked. |
| `esbuild`/`sharp` binary missing after approval | Build was skipped earlier | `pnpm rebuild esbuild`. |
| Git dep still blocked despite `name: true` | Bare names never approve git/tarball deps | Use `'name@git+https://github.com/org/repo.git': true`. |
| `onlyBuiltDependencies` silently ignored | Removed in 11 | Convert to `allowBuilds`. |
| `pnpm run` installs before running | `verifyDepsBeforeRun: install` default | Set `error` (CI) or `false`. |
| `pnpm run build --foo=bar` passes `--foo` to script | Args after the script name are forwarded verbatim | Put pnpm flags before the script name: `pnpm --filter x run build`. |
| `pnpm -r --parallel run build` fails on missing `dist` of a dependency | `--parallel` ignores topological order | Drop `--parallel` for builds; use it only for long-running `dev`/`watch`. |
| `dlx` hangs in CI waiting for approval | Build approval prompt | `pnpm dlx --allow-build=<pkg> ...`. |

## Supply-chain gates

| Symptom | Cause | Fix |
|---|---|---|
| `ERR_PNPM_NO_MATURE_MATCHING_VERSION` | Explicit `minimumReleaseAge` => strict; requested version younger than the cutoff | Wait, or add `name@version` to `minimumReleaseAgeExclude`. |
| Just-published internal package not picked | Release-age gate (default 1 day) | Exclude your scope: `minimumReleaseAgeExclude: ["@my-org/*"]`. |
| `ERR_PNPM_TRUST_DOWNGRADE` | `trustPolicy: no-downgrade` and the version lost provenance/trusted publishing | Investigate (possible compromise). If legit, `trustPolicyExclude: ["pkg@x.y.z"]`. |
| `ERR_PNPM_EXOTIC_SUBDEP` | Transitive dep from git/tarball URL | Override to a registry version; or make it a direct dep. |
| Install slow on first run per lockfile | Lockfile verification against policies | Cache `pnpm cache path` in CI; `trustLockfile` only for trusted lockfiles. |

## Workspaces, catalogs, publish

| Symptom | Cause | Fix |
|---|---|---|
| Local package installed from registry | Plain semver range and `linkWorkspacePackages: false` | Use `workspace:^`. |
| `ERR_PNPM_CATALOG_ENTRY_NOT_FOUND_FOR_SPEC` | `catalog:` reference without an entry (or wrong catalog name) | Add entry to `catalog`/`catalogs.<name>`. |
| "The 'default' catalog was defined multiple times" | Both `catalog` and `catalogs.default` | Keep one. |
| Published package contains `workspace:*` / `catalog:` | Published with `npm publish` | Publish with `pnpm publish` (or pack with `pnpm pack`). |
| `pnpm add` at root fails | Root add needs `-w` | `pnpm add -D -w <pkg>` or `ignoreWorkspaceRootCheck: true`. |
| `-r` command skips the root | Root excluded by default | `--include-workspace-root` or `includeWorkspaceRoot: true`. |
| `--filter "[origin/main]"` matches nothing in CI | Shallow clone, base ref missing | `fetch-depth: 0` or fetch the base branch. |
| `ERR_PNPM_DEPLOY_AMBIGUOUS_PEER` | Linked workspace dep's peer resolves to several versions | Pin via `overrides` or `injectWorkspacePackages: true`. |
| `pnpm deploy` copies too few files | Uses `pnpm pack` file rules | Fix `files`, or `deployAllFiles: true`. |

## Module resolution / layout

| Symptom | Cause | Fix |
|---|---|---|
| `Cannot find module 'x'` that works with npm | Phantom dependency (not declared) | Declare it; or `packageExtensions` for a third-party package. |
| ESLint/Prettier plugin not found | `publicHoistPattern` default `[]` since pnpm 10 | Declare plugins as direct devDeps (best) or `publicHoistPattern: ["*eslint*", "*prettier*"]`. |
| React Native / Metro / some bundlers break on symlinks | Isolated layout | `nodeLinker: hoisted`. |
| Two copies of React in a workspace app | Symlinked local lib resolves its own peer | `dependenciesMeta.<lib>.injected: true` or `injectWorkspacePackages`. |
| `ERR_PNPM_PUBLIC_HOIST_PATTERN_DIFF` | Layout setting changed | `pnpm install` (recreates `node_modules`). |
| Peer warning summary only | Peer issues printed as one line | `pnpm peers check`. |

## Sources
- https://pnpm.io/errors
- https://pnpm.io/settings
- https://pnpm.io/blog/releases/12.0
- https://pnpm.io/blog/releases/11.0
- https://github.com/pnpm/pnpm/blob/main/pnpm/CHANGELOG.md

Verified against pnpm 12.15.0 on 2026-12-02.
