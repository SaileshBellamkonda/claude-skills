# Dependency control

Scope: changing what gets installed and how - `overrides`, `packageExtensions`, patches, build-script approval (`allowBuilds`), peers, optional/platform deps, `node_modules` layout, dedupe.

Applies to: pnpm 12.0.0 to 12.15.0

## Contents

- [overrides](#overrides)
- [packageExtensions](#packageextensions)
- [Patching](#patching)
- [Build scripts (`allowBuilds`)](#build-scripts-allowbuilds)
- [Peer dependencies](#peer-dependencies)
- [Optional and platform-specific deps](#optional-and-platform-specific-deps)
- [node_modules layout and hoisting](#node_modules-layout-and-hoisting)
- [Injected workspace packages](#injected-workspace-packages)
- [Dedupe](#dedupe)
- [Sources](#sources)

All settings below go in the root `pnpm-workspace.yaml` (not `package.json#pnpm`).

## overrides

Rewrite any dependency anywhere in the graph (root only; applies to auto-installed peers too).

```yaml
overrides:
  foo: ^1.0.0                       # every foo
  "bar@^2.1.0": 3.0.0               # only bar resolved from ^2.1.0 ranges
  "qar@1>zoo": "2"                  # zoo, only as a dependency of qar@1 (one parent max)
  quux: "npm:@myorg/quux@^1.0.0"    # replace with another package
  "foo@1.0.0>bar": "-"              # remove bar under foo@1.0.0
  esbuild: "$esbuild"               # same spec as the root package.json direct dep
  typescript: "catalog:"            # follow the default catalog (or catalog:<name>)
  "form-data@": 4.0.6               # convergence override: rewrite an edge only if its range admits 4.0.6
```

- Convergence overrides (`"name@"`, empty range) need an exact version and cannot use `parent>child`.
- `"-"` removes the dependency.
- Changing an override updates the lockfile in place where possible; a frozen install fails with `ERR_PNPM_LOCKFILE_CONFIG_MISMATCH` until `pnpm install` is run.
- Order of application: `packageExtensions` -> pnpmfile `readPackage` -> `overrides`.
- `pnpm audit --fix` adds overrides for vulnerable ranges; `pnpm audit --fix update` updates the lockfile instead.

## packageExtensions

Add missing `dependencies`, `optionalDependencies`, `peerDependencies`, `peerDependenciesMeta` to a published package's manifest.

```yaml
packageExtensions:
  "react-redux@1":
    peerDependencies:
      react-dom: "*"
```

pnpm also ships a built-in compatibility database (from `@yarnpkg/extensions`); `ignoreCompatibilityDb: true` turns it off.

## Patching

```bash
pnpm patch some-pkg@1.2.3            # extracts to an edit dir and prints its path
# edit files in that directory
pnpm patch-commit <printed-edit-dir> # writes patches/some-pkg@1.2.3.patch + registers it
pnpm patch-remove some-pkg@1.2.3     # deletes the patch and its entry
```

- Run `pnpm install` first (`ERR_PNPM_PATCH_NO_LOCKFILE` otherwise).
- `pnpm patch --edit-dir <dir>` (`-d`) picks the directory; `--ignore-existing` starts from the pristine package.
- `pnpm patch-commit --patches-dir <dir>` overrides the output dir (setting `patchesDir`, default `patches`).
- Result in `pnpm-workspace.yaml`:

```yaml
patchedDependencies:
  some-pkg@1.2.3: patches/some-pkg@1.2.3.patch   # exact version
  other-pkg@^2.0.0: patches/other-pkg.patch       # range
  third-pkg: patches/third-pkg.patch              # every version
```

- Priority: exact version > range > bare name. Avoid overlapping ranges.
- A patch that fails to apply fails the install. A listed patch that matches nothing fails it too unless `allowUnusedPatches: true`. A missing patch file fails with `ERR_PNPM_PATCH_NOT_FOUND`.
- Do not patch to change a package's dependencies: use `overrides` / `packageExtensions`.
- A patch that adds an install script or `binding.gyp` makes the package need build approval (since 12.4).
- `pnpm dlx` installs packages unpatched.

## Build scripts (`allowBuilds`)

Dependencies' `preinstall`/`install`/`postinstall` (and git deps' `prepare`) are blocked unless approved. With `strictDepBuilds: true` (default) the install exits non-zero (`ERR_PNPM_IGNORED_BUILDS`) when any dependency has an undecided build.

```yaml
allowBuilds:
  esbuild: true
  "@swc/core": true
  core-js: false                         # deny (stops the prompt/failure)
  "nx@21.6.4 || 21.6.5": true            # exact versions, || list
  "foo@git+https://github.com/org/foo.git": true   # git-hosted: repo URL without #ref
```

- Unlisted blocked packages are appended as `name: set this to true or false`. A placeholder is not a decision; replace it.
- A bare name never approves a git-hosted or tarball-URL package; use the repo URL form (or the full resolved path with commit).
- Approve interactively: `pnpm approve-builds`. Non-interactively: `pnpm approve-builds esbuild !core-js` (`!` denies).
- Per command: `pnpm add esbuild --allow-build=esbuild`, `pnpm add foo --allow-build=!foo` (deny, since 12.4), `pnpm install --allow-build=<pkg>` (since 12.7), `pnpm dlx --allow-build=<pkg> ...`. Decisions are written to `pnpm-workspace.yaml`.
- List blocked: `pnpm ignored-builds`. Re-run builds after approval: `pnpm rebuild [pkg]`.
- `dangerouslyAllowAllBuilds: true` runs every build (except explicit `false` denials). Avoid; it covers future transitive deps.
- `strictDepBuilds: false` downgrades the failure to a warning; builds still do not run.
- `ignoreScripts: true` / `--ignore-scripts` skips all scripts including the project's own.
- `permissions` (since 12.11): per-package capabilities `build` (overrides `allowBuilds`) and `skills` (agent skills that dependencies ship). `pnpm approve` reviews both; `pnpm permissions` lists them. `approve-builds` writes to `permissions` only if that section already exists.

```yaml
permissions:
  esbuild:
    build: true
  some-pkg:
    skills: false
```

- `sideEffectsCache` (default `true`) caches build output in the store. `sideEffectsCache.exclude: [pkg]` always rebuilds those (since 12.14).

## Peer dependencies

| Setting | Default | Effect |
|---|---|---|
| `autoInstallPeers` | `true` | Install missing required peers (highest satisfying). |
| `strictPeerDependencies` | `false` | Fail (`ERR_PNPM_PEER_DEP_ISSUES`) on missing/invalid peers. |
| `resolvePeersFromWorkspaceRoot` | `true` | Root `package.json` deps satisfy peers for every project. |
| `dedupePeerDependents` | `true` | Share peer-resolved instances across projects. |
| `dedupePeers` | `false` | Shorter `name@version` peer suffixes in the lockfile. |
| `peersSuffixMaxLength` | `1000` | Longer suffixes are hashed. |
| `addMissingPeerTypes` | `false` | (since 12.12) also link the peer's `@types/*` next to dependents. |

Silence or relax peer warnings:

```yaml
peerDependencyRules:
  ignoreMissing: ["@babel/*", "eslint"]
  allowedVersions:
    react: "19"                 # accept react 19 wherever a peer asks for another range
    "button@2>react": "18"      # only for button@2
  allowAny: ["@types/*"]
```

- Install prints one line: `Issues with peer dependencies found. Run "pnpm peers check" to list them.` Run `pnpm peers check`.
- Fix real mismatches by adding the peer to the consuming project (or root), not by `allowAny`.
- Changing `autoInstallPeers` / `dedupePeers` makes a frozen install fail until the lockfile is regenerated.

## Optional and platform-specific deps

```yaml
ignoredOptionalDependencies: [fsevents, "@esbuild/*"]   # never install these optionals
supportedArchitectures:                                    # lock/install binaries for more platforms
  os: [current, linux]
  cpu: [current, x64, arm64]
  libc: [current, glibc]
```

- `--os/--cpu/--libc` flags on `install` do the same for one run.
- `pnpm install --force` keeps skipping non-matching platform optionals (since 12.7; `forceIgnoresPlatform: true` restores old behaviour).
- `engineStrict` (default `false`): fail on incompatible `engines.node`. Applies along regular `dependencies` edges even under an optional parent.

## node_modules layout and hoisting

| Setting | Default | Notes |
|---|---|---|
| `nodeLinker` | `isolated` | Symlinked layout under `node_modules/.pnpm`. `hoisted` = flat npm-style (React Native, some bundlers, Docker size). `pnp` = Plug'n'Play. `{ type: loaded }` experimental (since 12.10). |
| `hoist` / `hoistPattern` | `true` / `["*"]` | Hoist into hidden `node_modules/.pnpm/node_modules` (lets phantom deps resolve for deps only). |
| `publicHoistPattern` | `[]` | Hoist matches into root `node_modules` (visible to your code). `["*eslint*", "*prettier*"]` for legacy plugin loading. |
| `shamefullyHoist` | `false` | Same as `publicHoistPattern: ["*"]`. Last resort. |
| `hoistWorkspacePackages` | `true` | Workspace projects eligible for hoisting. |
| `virtualStoreType` | `project` | `global` = one shared virtual store per machine (canonical name for `enableGlobalVirtualStore`). |
| `packageImportMethod` | `auto` | `auto` tries hardlink before clone on Linux, clone first on macOS; `copy`, `clone`, `clone-or-copy`, `hardlink`. |
| `modulesDir` / `virtualStoreDir` | `node_modules` / `node_modules/.pnpm` | |
| `symlink` | `true` | |
| `storeDir` | auto | If no directory above the project accepts hard links (sandboxes, containers), the store goes to `<project>/node_modules/.pnpm-store`. |

Changing `hoistPattern` / `publicHoistPattern` / layout settings requires a reinstall (`ERR_PNPM_PUBLIC_HOIST_PATTERN_DIFF`).

Prefer fixing a tool that relies on phantom deps by declaring the dependency (or `packageExtensions`) over hoisting.

## Injected workspace packages

Symlinked workspace deps resolve peers from their own directory. When a local package must see the consumer's peer (React apps with different React versions), inject it:

```yaml
injectWorkspacePackages: true          # all workspace deps as hard-linked copies
syncInjectedDepsAfterScripts: [build]  # refresh copies after these scripts run
dedupeInjectedDeps: true               # default; keep a symlink when injection changes nothing
```

or per dependency in the consumer's `package.json`: `"dependenciesMeta": { "@acme/ui": { "injected": true } }`.

## Dedupe

- `pnpm dedupe` - re-resolve to remove duplicate versions; `pnpm dedupe --check` fails CI (`ERR_PNPM_DEDUPE_CHECK_ISSUES`) when dedupe would change the lockfile.
- `autoDedupe: true` / `pnpm install --auto-dedupe` (since 12.6) dedupes during installs.
- `resolutionMode`: `highest` (default), `time-based`, `lowest-direct`.

## Sources
- https://pnpm.io/settings/dependency-resolution
- https://pnpm.io/settings/build
- https://pnpm.io/settings/peer-dependencies
- https://pnpm.io/settings/node-modules
- https://pnpm.io/cli/patch
- https://pnpm.io/cli/approve-builds
- https://github.com/pnpm/pnpm/blob/main/pnpm/CHANGELOG.md

Verified against pnpm 12.15.0 on 2026-12-02.
