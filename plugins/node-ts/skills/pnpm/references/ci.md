# CI, lockfile, version pinning, deploy and publish

Scope: pinning pnpm and Node, lockfile modes, CI installs and caching, Docker with `pnpm fetch`/`pnpm deploy`, publishing.

Applies to: pnpm 12.0.0 to 12.15.0

## Contents

- [Pin pnpm and the runtime](#pin-pnpm-and-the-runtime)
- [Lockfile and install modes](#lockfile-and-install-modes)
- [GitHub Actions](#github-actions)
- [Caching](#caching)
- [Docker](#docker)
- [pnpm deploy](#pnpm-deploy)
- [Publishing](#publishing)
- [Sources](#sources)

## Pin pnpm and the runtime

```json
{
  "packageManager": "pnpm@12.15.0",
  "devEngines": {
    "packageManager": { "name": "pnpm", "version": "^12.15.0", "onFail": "download" },
    "runtime": { "name": "node", "version": "^24.0.0", "onFail": "download" }
  },
  "engines": { "node": ">=24" }
}
```

| Field | Use |
|---|---|
| `devEngines.packageManager` | Preferred pin; accepts ranges. Resolved version recorded in `pnpm-lock.yaml` (`packageManagerDependencies`) and reused while it satisfies the range. |
| `packageManager` | Exact version only (`pnpm@12.15.0`). Corepack reads only this field. `pnpm init` writes both. |
| `devEngines.runtime` | pnpm downloads that Node (also `deno`, `bun`) into the project; scripts and the global `node` shim use it. Array for several runtimes. |
| `engines.node` / `engines.pnpm` | Compatibility check; `engines.pnpm` mismatch fails install. `engineStrict: true` fails on `engines.node` mismatch. |

- `pmOnFail` overrides `onFail` for the pnpm pin: `download` (default; switch to the pinned version), `error`, `warn`, `ignore`. `runtimeOnFail` does the same for runtimes.
- Run another pnpm once: `pnpm with 12.15.0 install` / `pnpm with current install`.
- Upgrade pin: `pnpm self-update` (rewrites a `^`/`~` `devEngines.packageManager` range).
- Manage Node: `pnpm runtime set node 24` (replaces `pnpm env use`).
- Do not use Corepack with pnpm 12; install pnpm via the standalone script, `npm i -g pnpm`, or `pnpm/setup`.
- Pinning pnpm also turns unknown `pnpm-workspace.yaml` keys into errors.

## Lockfile and install modes

| Command | Behaviour |
|---|---|
| `pnpm install` | Update lockfile if needed. In CI (detected via `CI` and known providers) defaults to frozen when a non-empty lockfile exists. |
| `pnpm install --frozen-lockfile` | Never write the lockfile; fail with `ERR_PNPM_OUTDATED_LOCKFILE` / `ERR_PNPM_LOCKFILE_CONFIG_MISMATCH` (names the drifted setting). |
| `pnpm install --no-frozen-lockfile` | Allow lockfile updates even in CI. (`--frozen-lockfile=false` is removed.) |
| `pnpm ci` | `pnpm clean` + frozen install (aliases `clean-install`, `ic`). |
| `pnpm install --lockfile-only` | Resolve and write lockfile, no `node_modules`. |
| `pnpm install --fix-lockfile` | Repair broken entries. |
| `pnpm install --offline` / `--prefer-offline` | Use store/cache only / first. |
| `pnpm install --prod` / `-P` | Skip devDependencies. |
| `pnpm install --ignore-scripts` | Skip all lifecycle scripts. |
| `pnpm dedupe --check` | Fail if dedupe would change the lockfile. |

- Commit `pnpm-lock.yaml`. Never hand-edit it; resolve merge conflicts by re-running `pnpm install` (or set `gitBranchLockfile: true` + `pnpm install --merge-git-branch-lockfiles`).
- `lockfile: false` disables the lockfile (not recommended).
- `lockfile.includeResolutionSettings: true` (since 12.10) records dedupe/link settings in the lockfile.
- A frozen install also fails when `overrides`, catalogs, `patchedDependencies`, `autoInstallPeers`, `dedupePeers`, the pnpmfile checksum, or the pinned pnpm version changed since the lockfile was written.
- `optimisticRepeatInstall` (default `true`) makes a no-op repeat install near-instant.

## GitHub Actions

```yaml
jobs:
  test:
    runs-on: ubuntu-latest
    steps:
      - uses: actions/checkout@v7
      - uses: pnpm/setup@v3        # installs pnpm (from packageManager/devEngines) + runtime, runs pnpm install
        with:
          runtime: node@24         # omit to use devEngines.runtime / .nvmrc / .node-version
          cache: true              # cache the pnpm store
      - run: pnpm -r --aggregate-output run build
      - run: pnpm -r test
```

- `pnpm/setup` inputs: `version`, `runtime`, `cache`, `install` (default `true`; set `false` to run `pnpm install --frozen-lockfile` yourself), `working-directory`, `require-lockfile`.
- `pnpm/setup@v3` installs pnpm 11+; `pnpm/action-setup` is for pnpm 10 and older.
- No separate `actions/setup-node` step needed when `runtime`/`devEngines.runtime` is used.
- Affected-only CI: `pnpm -F "...[origin/main]" run test` (needs `fetch-depth: 0` or the base ref fetched).

Other CI systems: install pnpm via `curl -fsSL https://get.pnpm.io/install.sh | sh -` or `npm i -g pnpm@12`, or use the `ghcr.io/pnpm/pnpm:12` image.

## Caching

| Path | Command | Key on |
|---|---|---|
| Package store | `pnpm store path` | hash of `pnpm-lock.yaml` + OS |
| Metadata cache (incl. lockfile-verification log) | `pnpm cache path` | same; lets CI skip re-verifying an unchanged lockfile |

- Caching the store is optional and not always faster than downloading; measure.
- Never cache `node_modules` across lockfile changes.
- `pnpm store prune` trims unreferenced packages before saving a cache.

## Docker

```dockerfile
FROM node:24-slim AS build
RUN npm i -g pnpm@12.15.0
WORKDIR /app
COPY pnpm-lock.yaml pnpm-workspace.yaml ./
RUN pnpm fetch                         # store from lockfile only; layer cached until lockfile changes
COPY . .
RUN pnpm install --offline --frozen-lockfile
RUN pnpm -F @acme/api build
RUN pnpm -F @acme/api deploy --prod /out

FROM node:24-slim
WORKDIR /app
ENV NODE_ENV=production
COPY --from=build /out .
CMD ["node", "dist/index.js"]
```

- `pnpm fetch` needs only the lockfile (+ `pnpm-workspace.yaml` for settings); `--prod`/`--dev` supported. It also fetches the pnpm version the lockfile pins.
- Use `--mount=type=cache,target=<store path>` for BuildKit store caching.

## pnpm deploy

`pnpm --filter <one-project> deploy [--prod] <target-dir>` copies the project's packable files plus an isolated `node_modules` (workspace deps included as real copies) into `<target-dir>`.

- Filter must match exactly one project (`ERR_PNPM_NOTHING_TO_DEPLOY` / `ERR_PNPM_CANNOT_DEPLOY_MANY`).
- Files copied = what `pnpm pack` would include (`files`, `.npmignore`, `.gitignore`); `deployAllFiles: true` copies everything.
- Writes a dedicated lockfile. `injectWorkspacePackages` is not required (since 12.2); peers of linked workspace deps bind to the deployed graph. Ambiguous peers fail with `ERR_PNPM_DEPLOY_AMBIGUOUS_PEER` - pin with `overrides` or enable `injectWorkspacePackages`.
- `--legacy` / `forceLegacyDeploy: true` uses the old implementation.
- `packageManager`/`devEngines.packageManager` are not copied; `prepare` is not run; dependency builds still need `allowBuilds`.
- Target must be empty (or `--force`); never the workspace root.
- `SOURCE_DATE_EPOCH` caps timestamps for reproducible output (since 12.15).

## Publishing

```bash
pnpm -r publish --access public           # publishes every non-private package whose version is not on the registry
pnpm -F @acme/lib publish --tag next --dry-run
pnpm publish --provenance                 # from CI with OIDC
pnpm pack                                 # inspect what will be published
```

- `workspace:` and `catalog:` specs are replaced with concrete ranges in the packed `package.json`. `npm publish` would publish them verbatim - always use `pnpm publish`.
- Git checks: clean tree and `publishBranch` (default `master`/`main`); skip with `--no-git-checks` (CI tags, detached HEAD).
- `publishConfig.directory` publishes a subdirectory; `publishConfig.name` publishes under another name; `publishConfig.@scope:registry` routes per scope (since 12.7).
- `--report-summary` writes a summary of published packages; `--publish-wait-timeout <ms>` / `publishWaitTimeout` waits until versions are fetchable (since 12.7).
- `pnpm pack`/`publish` warn when a `.env*` file not listed in `files` would be included (since 12.8).
- Versioning: `pnpm version <bump>`; change intents with `pnpm change` + `pnpm version -r`; changesets still work.

## Sources
- https://pnpm.io/continuous-integration
- https://github.com/pnpm/setup
- https://pnpm.io/cli/install
- https://pnpm.io/cli/fetch
- https://pnpm.io/cli/deploy
- https://pnpm.io/cli/publish
- https://pnpm.io/package_json
- https://pnpm.io/docker
- https://github.com/pnpm/pnpm/blob/main/pnpm/CHANGELOG.md

Verified against pnpm 12.15.0 on 2026-12-02.
