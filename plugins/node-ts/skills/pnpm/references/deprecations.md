# Deprecations and removals (pnpm 10 -> 12.15)

Scope: settings, flags, commands and files that are removed, renamed or ignored at pnpm 12.15. Never generate the left column.

Applies to: pnpm 12.0.0 to 12.15.0

## Contents

- [Build-script settings](#build-script-settings)
- [Config location and env vars](#config-location-and-env-vars)
- [Renamed / deprecated settings](#renamed--deprecated-settings)
- [Package manager and runtime](#package-manager-and-runtime)
- [CLI flags and commands](#cli-flags-and-commands)
- [Changed defaults to remember](#changed-defaults-to-remember)
- [Sources](#sources)

## Build-script settings

| Do not use | Status | Use instead |
|---|---|---|
| `onlyBuiltDependencies` | Removed in 11 (ignored; `approve-builds` deletes it) | `allowBuilds: { pkg: true }` |
| `onlyBuiltDependenciesFile` | Removed in 11 | `allowBuilds` |
| `neverBuiltDependencies` | Removed in 11 | `allowBuilds: { pkg: false }` |
| `ignoredBuiltDependencies` | Removed in 11 | `allowBuilds: { pkg: false }` |
| `ignoreDepScripts` | Removed in 11 (unrecognized) | `allowBuilds` / `ignoreScripts` |
| `allowNonAppliedPatches` | Removed in 11 (unrecognized) | `allowUnusedPatches` |
| `ignorePatchFailures` | Removed in 11 | none - fix the patch (failures always throw) |
| `sideEffectsCacheReadonly` | Old spelling | `sideEffectsCache: { read: true, write: false }` |

Migration example:

```yaml
# before (pnpm 10, package.json "pnpm" field or workspace yaml)
onlyBuiltDependencies: [esbuild]
neverBuiltDependencies: [core-js]
# after
allowBuilds:
  esbuild: true
  core-js: false
```

## Config location and env vars

| Do not use | Status | Use instead |
|---|---|---|
| `package.json` `"pnpm": { overrides, patchedDependencies, packageExtensions, peerDependencyRules, ... }` | Not read since 11 (warning) | Same keys at top level of `pnpm-workspace.yaml` |
| pnpm settings in `.npmrc` (`node-linker=`, `shamefully-hoist=`, `auto-install-peers=` ...) | since 11 only auth, registry, TLS, proxy and local-address settings are read from `.npmrc` | camelCase keys in `pnpm-workspace.yaml` or global `config.yaml` |
| `npm_config_*` env vars for pnpm settings | Not read since 11 | `pnpm_config_*` / `PNPM_CONFIG_*` |
| `NPM_CONFIG_OTP` | Replaced in 11 | `PNPM_CONFIG_OTP` (or `--otp`) |
| `$PREFIX/etc/npmrc` | Not read since 11 | global `config.yaml` |
| Per-project `.npmrc` for settings | Replaced in 11 | `packageConfigs` |
| `node-mirror:<channel>` in `.npmrc` | Replaced in 11 | `nodeDownloadMirrors` |
| `scope` in project `pnpm-workspace.yaml` | Ignored since 12.1 | `--scope`, `PNPM_CONFIG_SCOPE`, global config |

## Renamed / deprecated settings

| Old | New | Notes |
|---|---|---|
| `cleanupUnusedCatalogs` | `catalogPrune` | Old still read; new wins. |
| `enableGlobalVirtualStore` | `virtualStoreType: global` | Old still works. |
| `namedRegistries` | `registries.<url>.prefix` | Old still read for undeclared prefixes. |
| `registries: { "@scope": url }` | `registries: { <url>: { scopes: ["@scope"] } }` | Old shape still works. |
| `@scope:registry=` in `.npmrc` | `registries` in `pnpm-workspace.yaml` | Still read. |
| `auditConfig.ignoreCves` | `auditConfig.ignoreGhsas` | CVE ids no longer used. |
| `nodePackageMapType`, `nodeExperimentalPackageMap` | `nodePackageMap.type` / `nodePackageMap.mode` (since 12.13) | Old still work. |
| `injected` (top-level) | `injectWorkspacePackages` or `dependenciesMeta.<pkg>.injected` | `injected` is unrecognized. |
| `blockExoticDeps` (typo) | `blockExoticSubdeps` | |
| pnpmfile `hooks.fetchers` | pnpmfile `fetchers` export | Removed in 11. |
| pnpmfile `hooks.filterLog` | `loglevel` setting | Ignored in 12 with a warning. |

## Package manager and runtime

| Do not use | Use instead |
|---|---|
| `managePackageManagerVersions: true/false` | `pmOnFail: download` / `pmOnFail: ignore` |
| `packageManagerStrict: false` | `pmOnFail: warn` |
| `packageManagerStrictVersion: true` | `pmOnFail: error` |
| `COREPACK_ENABLE_STRICT=0` | `pmOnFail` |
| `useNodeVersion`, `executionEnv.nodeVersion` | `devEngines.runtime` / `engines.runtime` |
| `pnpm env use <ver>` | `pnpm runtime set node <ver>` |
| Corepack to provision pnpm 12 | standalone installer, `npm i -g pnpm`, `pnpm/setup`, `pnpm self-update` |
| `pnpm add -g pnpm` | `pnpm self-update` |
| `pnpm/action-setup` for pnpm 11+ | `pnpm/setup@v3` |

## CLI flags and commands

| Do not use | Status | Use instead |
|---|---|---|
| `--frozen-lockfile=false` / `--frozen-lockfile false` | Removed in 12.0 | `--no-frozen-lockfile` |
| `pnpm link --global`, `pnpm link` (no args) | Removed in 11 | `pnpm add -g .` (run in the package dir) to expose it globally; `pnpm link <path>` to link into a project |
| `pnpm install -g` (no args) | Removed in 11 | `pnpm add -g <pkg>` |
| `pnpm server` | Removed in 11 | - |
| `pnpm audit --ignore <CVE>` | GHSA ids since 11 | `pnpm audit --ignore GHSA-...` |
| `pnpm edit`, `pnpm xmas` | Not implemented | npm CLI |

## Changed defaults to remember

| Setting | Default now | Since |
|---|---|---|
| Dependency build scripts | blocked unless in `allowBuilds` | 10 |
| `publicHoistPattern` | `[]` (no eslint/prettier hoisting) | 10 |
| `strictDepBuilds` | `true` | 11 |
| `minimumReleaseAge` | `1440` | 11 |
| `blockExoticSubdeps` | `true` | 11 |
| `verifyDepsBeforeRun` | `install` | 11 |
| `optimisticRepeatInstall` | `true` | 11 |
| Unknown `pnpm-workspace.yaml` keys | error when pnpm pin is satisfied, else warning | 12.0 |
| `minimumReleaseAgeStrict` | `true` when `minimumReleaseAge` is explicit | 12.3 |
| `pnpm deploy` | no `injectWorkspacePackages` requirement | 12.2 |

## Sources
- https://pnpm.io/blog/releases/11.0
- https://pnpm.io/blog/releases/12.0
- https://github.com/pnpm/pnpm/releases/tag/v10.0.0
- https://pnpm.io/settings/build
- https://pnpm.io/settings
- https://github.com/pnpm/pnpm/blob/main/pnpm/CHANGELOG.md

Verified against pnpm 12.15.0 on 2026-12-02.
