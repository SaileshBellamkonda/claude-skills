# pnpm decision guides

How to choose between the pnpm options that come up in a workspace: where a setting lives, catalogs, dependency fixes,
build approval, supply-chain gates, project selection, CI, Docker and shipping.

Applies to: pnpm 12.0.0 to 12.15.0

## Contents

- [How to use these guides](#how-to-use-these-guides)
- [Where a setting lives](#where-a-setting-lives)
- [Catalog or a range in each package.json](#catalog-or-a-range-in-each-packagejson)
- [catalogMode](#catalogmode)
- [Linking local packages](#linking-local-packages)
- [Changing a dependency](#changing-a-dependency)
- [A missing dependency](#a-missing-dependency)
- [Peer dependency problems](#peer-dependency-problems)
- [node_modules layout](#node_modules-layout)
- [Symlinked or injected workspace packages](#symlinked-or-injected-workspace-packages)
- [Dependency build scripts](#dependency-build-scripts)
- [Release-age gate](#release-age-gate)
- [trustPolicy](#trustpolicy)
- [Selecting projects](#selecting-projects)
- [Running scripts across projects](#running-scripts-across-projects)
- [run, exec or dlx](#run-exec-or-dlx)
- [Pinning pnpm and the runtime](#pinning-pnpm-and-the-runtime)
- [CI install command](#ci-install-command)
- [Setting up pnpm in CI](#setting-up-pnpm-in-ci)
- [Docker image builds](#docker-image-builds)
- [Publish, pack or deploy](#publish-pack-or-deploy)
- [Sources](#sources)

## How to use these guides

Each table is **Options**, **Choose when**, **Avoid when**, **Link**. The first row is the default; pick another only
when its "Choose when" holds and its "Avoid when" does not. A project pinned below a row's `since` marker rules that row
out. The project's existing settings win over these defaults.

## Where a setting lives

| Options | Choose when | Avoid when | Link |
|---|---|---|---|
| `pnpm-workspace.yaml` at the repo root | Any setting the team shares, as camelCase keys; layout keys such as `nodeLinker`, `hoistPattern`, `publicHoistPattern` and `shamefullyHoist` can only live here | Tokens and other secrets, and machine-level keys (`stateDir`, `pnpmHomeDir`, `scope`, `ci`, `globalShims`), which are ignored there with a warning | [where settings live](workspace-and-catalogs.md#where-settings-live) |
| Global `config.yaml` | A per-user or per-machine value: the keys above that the project file ignores, or `pnpm config set -g` | A value that CI or other developers must reproduce | [where settings live](workspace-and-catalogs.md#where-settings-live) |
| `.npmrc` or `auth.ini` | Registry auth, TLS and proxy values; keep tokens out of the repository | Any other setting: since pnpm 11 only auth, registry, TLS, proxy and `local-address` are read from `.npmrc` | [where settings live](workspace-and-catalogs.md#where-settings-live) |
| Environment variable or CLI flag | One run or one CI job | A team default: it lives in no committed file | [where settings live](workspace-and-catalogs.md#where-settings-live) |
| `package.json` `pnpm` field | Never: pnpm 11 and later no longer read it | Always; move `overrides`, `patchedDependencies` and the rest to `pnpm-workspace.yaml` | [deprecations](deprecations.md#config-location-and-env-vars) |

## Catalog or a range in each package.json

| Options | Choose when | Avoid when | Link |
|---|---|---|---|
| Default catalog (`catalog:`) | The same dependency appears in several projects: one place to bump, one version, fewer `package.json` merge conflicts | A single-project repository, or one project that must differ | [catalogs](workspace-and-catalogs.md#catalogs) |
| Named catalogs (`catalogs.<name>`, `catalog:<name>`) | Two lines of one dependency coexist, for example a piecemeal migration to a new major | One version per dependency; defining both `catalog` and `catalogs.default` is an error | [catalogs](workspace-and-catalogs.md#catalogs) |
| A range in each `package.json` | One project, or ranges that should differ per project | Several projects share the dependency: every bump edits every file | [catalogs](workspace-and-catalogs.md#catalogs) |

## catalogMode

`catalogMode` only governs the default catalog.

| Options | Choose when | Avoid when | Link |
|---|---|---|---|
| `manual` (default) | Developers decide per dependency whether it goes into the catalog | The catalog must be the only source of versions | [catalogs](workspace-and-catalogs.md#catalogs) |
| `prefer` | New dependencies should use the catalog entry when it fits and fall back to a direct range | A version outside the catalog must be an error | [catalogs](workspace-and-catalogs.md#catalogs) |
| `strict` | The catalog is the policy: a version outside its range fails | A project legitimately needs another range: use a named catalog or `prefer` | [catalogs](workspace-and-catalogs.md#catalogs) |

## Linking local packages

| Options | Choose when | Avoid when | Link |
|---|---|---|---|
| `workspace:^` | A sibling that is published or may be: the published range is the caret of the local version (`^1.5.0`) | Consumers must get exactly the local version | [workspace: protocol](workspace-and-catalogs.md#workspace-protocol) |
| `workspace:*` | Private apps and tools: any local version; if published it becomes the exact version (`1.5.0`) | A published library: the exact pin forces lockstep upgrades on consumers | [workspace: protocol](workspace-and-catalogs.md#workspace-protocol) |
| `workspace:~` | The published range should stay on the same minor (`~1.5.0`) | Consumers should accept new minors | [workspace: protocol](workspace-and-catalogs.md#workspace-protocol) |
| `workspace:../path` or `workspace:foo@*` | The sibling is addressed by relative path, or under an alias | The plain protocol already resolves it | [workspace: protocol](workspace-and-catalogs.md#workspace-protocol) |
| Plain semver range with `linkWorkspacePackages: true` | An older repository that cannot move to `workspace:` yet; links only where a project declares it directly (`deep` reaches subdependencies) | New dependencies: with the default `false` a plain range installs from the registry | [workspace settings](workspace-and-catalogs.md#workspace-settings) |

## Changing a dependency

| Options | Choose when | Avoid when | Link |
|---|---|---|---|
| `overrides` | Force a version, replace or remove a package anywhere in the graph, transitive dependencies and peers included; root project only | A package merely lacks a declaration, or its files must change | [overrides](dependency-control.md#overrides) |
| `packageExtensions` | A published package omits a `dependencies`, `optionalDependencies`, `peerDependencies` or `peerDependenciesMeta` entry | The fix needs another version (overrides) or a code change (patch) | [packageExtensions](dependency-control.md#packageextensions) |
| `pnpm patch` and `patch-commit` | A dependency's files must change; a patch that fails to apply fails the install, so it cannot rot silently | Changing the package's own dependencies: patching `package.json` is not supported, use overrides or a pnpmfile hook | [patching](dependency-control.md#patching) |
| pnpmfile `readPackage` | A rule the declarative settings cannot express; the change affects resolution but is not written to disk | A setting fits, or you want to stop a build: removing `scripts` there does not, use `allowBuilds` | [overrides](dependency-control.md#overrides) |

## A missing dependency

| Options | Choose when | Avoid when | Link |
|---|---|---|---|
| Declare it in the project that imports it | `Cannot find module` appears under pnpm but not npm: the code imports an undeclared package | The missing declaration is inside a third-party package | [pitfalls](pitfalls.md#module-resolution--layout) |
| `packageExtensions` | A third-party package omits a dependency or peer it needs | Your own code is the importer | [packageExtensions](dependency-control.md#packageextensions) |
| Targeted `publicHoistPattern` (default `[]`), for example `["*eslint*", "*prettier*"]` | A tool must find plugins in the root `node_modules` and declaring them does not help | A broad pattern: each match becomes visible to application code | [layout and hoisting](dependency-control.md#node_modules-layout-and-hoisting) |
| `shamefullyHoist: true` (same as `publicHoistPattern: ["*"]`) | Last resort when a narrower pattern fails | Any case a targeted pattern solves | [layout and hoisting](dependency-control.md#node_modules-layout-and-hoisting) |

## Peer dependency problems

| Options | Choose when | Avoid when | Link |
|---|---|---|---|
| Add the peer to the consuming project or the root | A real missing or mismatched peer; with the default `resolvePeersFromWorkspaceRoot: true`, root dependencies satisfy peers for every project | The warning comes from a third-party package you cannot change and is harmless | [peer dependencies](dependency-control.md#peer-dependencies) |
| `peerDependencyRules` (`ignoreMissing`, `allowedVersions`, `allowAny`) | A known-harmless warning from a third-party package | A real conflict: the rules only suppress the warning after resolution and change nothing that is installed | [peer dependencies](dependency-control.md#peer-dependencies) |
| `strictPeerDependencies: true` (default `false`) | CI must fail on a missing or invalid peer | Warnings you have not triaged yet: every command fails | [peer dependencies](dependency-control.md#peer-dependencies) |

## node_modules layout

| Options | Choose when | Avoid when | Link |
|---|---|---|---|
| `nodeLinker: isolated` (default) | Only declared dependencies should be importable | A tool breaks on symlinks | [layout and hoisting](dependency-control.md#node_modules-layout-and-hoisting) |
| `nodeLinker: hoisted` | Tooling that does not work with symlinks, a serverless host without symlink support, `bundledDependencies`, or Node run with `--preserve-symlinks` | One missing plugin: declare it or use a targeted `publicHoistPattern` | [layout and hoisting](dependency-control.md#node_modules-layout-and-hoisting) |
| `nodeLinker: pnp` | You want no `node_modules` directory; pnpm writes a `.pnp.cjs` loader and `symlink: false` is recommended | A tool in the chain reads `node_modules` directly | [layout and hoisting](dependency-control.md#node_modules-layout-and-hoisting) |

## Symlinked or injected workspace packages

| Options | Choose when | Avoid when | Link |
|---|---|---|---|
| Symlinks (default, `injectWorkspacePackages: false`) | Most workspace dependencies | A local package must see the consumer's peers, for example two copies of React | [injected packages](dependency-control.md#injected-workspace-packages) |
| `dependenciesMeta.<pkg>.injected: true` | One consumer needs a hard-linked copy | Most workspace dependencies need it: set it once for all | [injected packages](dependency-control.md#injected-workspace-packages) |
| `injectWorkspacePackages: true` | Most workspace dependencies must be hard-linked copies instead of symlinks | Only one dependency needs it | [injected packages](dependency-control.md#injected-workspace-packages) |

## Dependency build scripts

| Options | Choose when | Avoid when | Link |
|---|---|---|---|
| `allowBuilds` entry per package (`true` runs, `false` denies) | The default: unlisted dependency builds are blocked, and with `strictDepBuilds` (default `true`) the install fails until each is decided | A git or tarball dependency named by bare name: a bare name only approves default-registry packages, use the selector from `pnpm ignored-builds` | [build scripts](dependency-control.md#build-scripts-allowbuilds) |
| `pnpm approve-builds` (prompt, or `pnpm approve-builds esbuild !core-js`) | Deciding after an install reported ignored builds; it writes `allowBuilds`, or `permissions` when that section exists | CI with no package names: it needs an interactive terminal and fails with `ERR_PNPM_APPROVE_BUILDS_NON_INTERACTIVE` | [build scripts](dependency-control.md#build-scripts-allowbuilds) |
| `pnpm dlx --allow-build=<pkg>` | A throwaway tool; the decision stays in the dlx cache and does not change the project | A package the project itself depends on | [dlx](filtering-and-scripts.md#pnpm-dlx--pnx--create) |
| `strictDepBuilds: false` | A migration where a failing install is not yet acceptable: it prints a warning and unlisted builds stay blocked | Steady state: an undecided build then goes unnoticed | [build scripts](dependency-control.md#build-scripts-allowbuilds) |
| `dangerouslyAllowAllBuilds: true` | A disposable sandbox where every dependency is trusted | Any shared project: it also covers dependencies added later (only explicit `false` denials still block) | [build scripts](dependency-control.md#build-scripts-allowbuilds) |
| `ignoreScripts: true` | Inspecting an untrusted checkout: it skips the project's scripts and its dependencies' scripts | You need the project's own `prepare` or `postinstall` | [build scripts](dependency-control.md#build-scripts-allowbuilds) |

## Release-age gate

| Options | Choose when | Avoid when | Link |
|---|---|---|---|
| Built-in `minimumReleaseAge` (1440 minutes), no setting | The baseline: versions wait a day, transitive dependencies included | You publish packages from the same repository: they wait too, so exclude your scope | [minimumReleaseAge](security-settings.md#minimumreleaseage) |
| A longer delay (`10080` is one week) | Production applications that can let a release age | A security fix must land now: exclude that exact version instead | [minimumReleaseAge](security-settings.md#minimumreleaseage) |
| `minimumReleaseAgeExclude` | Your own scope (`@acme/*`), or one `name@version` (or a `||` list) to admit a single young release | A bare third-party name: every version of it bypasses the gate | [minimumReleaseAge](security-settings.md#minimumreleaseage) |
| Strict mode (`true` by default once `minimumReleaseAge` is set explicitly) | Resolution should fail rather than pick a version that is too young | Installs must succeed even when no old-enough version fits: non-strict falls back to a younger one | [defaults at a glance](security-settings.md#defaults-at-a-glance) |
| `minimumReleaseAge: 0` | A sandbox, or a private registry whose releases are already vetted | A shared project installing from a public registry | [minimumReleaseAge](security-settings.md#minimumreleaseage) |

## trustPolicy

| Options | Choose when | Avoid when | Link |
|---|---|---|---|
| `trustPolicy: no-downgrade` | Applications that ship: the install fails when a version has weaker trust evidence than earlier releases of the same package | An old dependency tree whose releases lack provenance and signatures: exclude them or set `trustPolicyIgnoreAfter` first | [trustPolicy](security-settings.md#trustpolicy) |
| `trustPolicyExclude` | A `name@version` you have reviewed that triggers a failure | The downgrade is unexplained: a drop in trust evidence is what the policy exists to catch | [pitfalls](pitfalls.md#supply-chain-gates) |
| `trustPolicyIgnoreAfter` | Skipping the check for releases older than a cutoff, which often lack signatures or provenance | Recent releases: they still need the check | [trustPolicy](security-settings.md#trustpolicy) |
| `off` (built-in default) | The tree cannot pass yet and a migration is under way | Production: nothing then flags a publish with weaker trust | [trustPolicy](security-settings.md#trustpolicy) |

## Selecting projects

| Options | Choose when | Avoid when | Link |
|---|---|---|---|
| `-F <name>` (exact name or a glob such as `@acme/*`) | One known project or a family of names | An unscoped name that matches several projects: it selects nothing | [filter selectors](filtering-and-scripts.md#filter-selectors) |
| `"<name>..."` (`"<name>^..."` for dependencies only) | Build a project and everything it depends on | You need its dependents instead | [filter selectors](filtering-and-scripts.md#filter-selectors) |
| `"...<name>"` (`"...^<name>"` for dependents only) | Test what a library change can break: the project plus its dependents | The project's own dependencies must be built first | [filter selectors](filtering-and-scripts.md#filter-selectors) |
| `"[origin/main]"` or `"...[origin/main]"` | Affected-only CI: changed projects, and with `...` their dependents; uncommitted changes are included | The base ref is missing, for example a shallow checkout | [filter selectors](filtering-and-scripts.md#filter-selectors) |
| `"./dir/**"` or `"{dir}"` | Selecting by directory | Expecting `{packages/*}` to match a whole subtree: it is a glob unless `legacyDirFiltering: true` | [filter selectors](filtering-and-scripts.md#filter-selectors) |
| `"!<selector>"` | Excluding projects; since 12.7.0 selectors are evaluated in order, so a later inclusion restores one | The project pins pnpm below 12.7.0: the docs date the in-order evaluation to that release | [filter selectors](filtering-and-scripts.md#filter-selectors) |
| `--filter-prod` | The production graph: `devDependencies` are ignored when following `...` | Dev tooling projects must be built too | [filter selectors](filtering-and-scripts.md#filter-selectors) |

## Running scripts across projects

| Options | Choose when | Avoid when | Link |
|---|---|---|---|
| `pnpm -r run <script>` | Builds and tests where one project's output feeds another: dependency order is the default, and since 12.1 each project starts as soon as its own dependencies finish | Scripts that never exit (`dev`, `watch`): dependents wait for them forever | [recursive commands](filtering-and-scripts.md#recursive-commands) |
| `--parallel` | Long-running processes over many packages | Builds: it disregards topological order and concurrency, so a dependency's output may not exist yet | [recursive commands](filtering-and-scripts.md#recursive-commands) |
| `--workspace-concurrency <n>` | Capping load on a small runner; the default is the smaller of 4 and the available cores | One heavy task type is the problem: cap that task instead | [recursive commands](filtering-and-scripts.md#recursive-commands) |
| `tasks.<name>.concurrency` (since 12.1) | One task type is heavy and needs its own limit, separate from the workspace-wide one | The limit must hold across several pnpm processes | [task orchestration](filtering-and-scripts.md#task-orchestration-12x) |
| `concurrencyGroups` (since 12.5.0) | Several pnpm processes on one machine must share a limit; processes with the same `stateDir` share it | A single pnpm run: a per-task limit is enough | [task orchestration](filtering-and-scripts.md#task-orchestration-12x) |
| `pnpm pipeline` (since 12.4.0, experimental) | A CI-style run: frozen install, projects affected since a base ref (default `origin/main`), cacheable tasks, every failure reported | You need stable configuration and output: the docs say both may change | [task orchestration](filtering-and-scripts.md#task-orchestration-12x) |

## run, exec or dlx

| Options | Choose when | Avoid when | Link |
|---|---|---|---|
| `pnpm run <script>` | A script exists in `package.json`; options before the name go to pnpm, arguments after it go to the script | A one-off binary with no script | [pnpm run](filtering-and-scripts.md#pnpm-run) |
| `pnpm exec <bin>` | A binary from an installed dependency, with `node_modules/.bin` on `PATH`; `-r` runs it in every project | The package is not a dependency | [pnpm exec](filtering-and-scripts.md#pnpm-exec) |
| `pnpm dlx` or `pnx` | A package that is not a dependency (a scaffolder, a one-off CLI); it honors `minimumReleaseAge` and `trustPolicy` and ignores the project's `overrides`, pnpmfile and `ignoreScripts` | A tool run regularly: add it as a devDependency so the lockfile pins it | [dlx](filtering-and-scripts.md#pnpm-dlx--pnx--create) |

## Pinning pnpm and the runtime

| Options | Choose when | Avoid when | Link |
|---|---|---|---|
| `devEngines.packageManager` with `onFail: download` | The default pin: it accepts ranges, and the resolved version is stored in `pnpm-lock.yaml` and reused while it still satisfies the range | A tool in the chain reads only `packageManager` | [pin pnpm](ci.md#pin-pnpm-and-the-runtime) |
| `packageManager: pnpm@<version>` | Other tooling reads this field and needs an exact version | You want a range: this field takes an exact version | [pin pnpm](ci.md#pin-pnpm-and-the-runtime) |
| `pmOnFail` (`download` default, `error`, `warn`, `ignore`) | Changing enforcement without editing the manifest: `error` fails on a mismatch, `ignore` fits when another tool provisions pnpm | `ignore` when nothing else provisions pnpm: version drift goes unnoticed | [pin pnpm](ci.md#pin-pnpm-and-the-runtime) |
| `pnpm with <version or current> <command>` | One command at another pnpm version, ignoring the pins | A permanent CI setup: change the pin | [pin pnpm](ci.md#pin-pnpm-and-the-runtime) |
| `devEngines.runtime` | pnpm should provide Node, Deno or Bun: the exact version and checksum go into the lockfile; `runtimeOnFail` overrides `onFail` | A version manager already provisions the runtime | [pin pnpm](ci.md#pin-pnpm-and-the-runtime) |
| `engines.node` with `engineStrict: true` | Only a compatibility check: install fails on a mismatch (default `false`) | You want pnpm to supply the runtime | [pin pnpm](ci.md#pin-pnpm-and-the-runtime) |

## CI install command

| Options | Choose when | Avoid when | Link |
|---|---|---|---|
| `pnpm install` | CI with a committed lockfile: pnpm detects CI and switches to frozen-lockfile mode itself | The runner is not detected as CI (the `ci` setting forces detection, `CI=false` disables it): pass the flag | [install modes](ci.md#lockfile-and-install-modes) |
| `pnpm install --frozen-lockfile` | The job must fail on a stale lockfile in any environment, such as a Docker build | Spelled `--frozen-lockfile=false`: that form was removed in 12.0 | [install modes](ci.md#lockfile-and-install-modes) |
| `pnpm ci` | A runner that reuses its workspace: it checks the lockfile exists and is current, runs `pnpm clean`, then installs frozen | You want to keep a warm `node_modules` between runs | [install modes](ci.md#lockfile-and-install-modes) |
| `pnpm install --no-frozen-lockfile` | A bot or job whose purpose is to update the lockfile | Verification jobs: they would pass with a stale lockfile | [install modes](ci.md#lockfile-and-install-modes) |
| `pnpm install --lockfile-only` | Refreshing `pnpm-lock.yaml` without a `node_modules` | Scripts must run afterwards | [install modes](ci.md#lockfile-and-install-modes) |

## Setting up pnpm in CI

| Options | Choose when | Avoid when | Link |
|---|---|---|---|
| `pnpm/setup@v3` | GitHub Actions with pnpm 11 or later: it installs pnpm from `packageManager` or `devEngines.packageManager`, installs the runtime, and runs `pnpm install` unless `install: false` | pnpm 10 or older: use `pnpm/action-setup` | [GitHub Actions](ci.md#github-actions) |
| `ghcr.io/pnpm/pnpm` image | A container job or image: pnpm is already on `PATH` | The job needs Node preinstalled: the image does not bundle it, so add `pnpm runtime set node <version> -g` or `devEngines.runtime` | [Docker](ci.md#docker) |
| Standalone installer script | A CI system other than GitHub Actions: it needs no Node and follows the project's `packageManager` version | Using it unchanged in a job: it edits a shell profile the job never reloads, so set `PNPM_HOME` and add `$PNPM_HOME/bin` to `PATH` | [GitHub Actions](ci.md#github-actions) |
| Corepack | Never for pnpm 12: it runs pnpm through a Node.js shim on every call | Always | [deprecations](deprecations.md#package-manager-and-runtime) |

## Docker image builds

| Options | Choose when | Avoid when | Link |
|---|---|---|---|
| `pnpm fetch`, then `pnpm install --offline --frozen-lockfile` | Image builds: fetch needs only `pnpm-lock.yaml` and `pnpm-workspace.yaml`, so the dependency layer is invalidated only when those change | Patches or files named in `include` are not copied before the fetch step | [Docker](ci.md#docker) |
| A BuildKit cache mount for the store | A local or BuildKit build with a persistent cache; mount a path other than `/pnpm/store`, which hides a runtime installed with `pnpm runtime set` | A cache shared with untrusted builds | [caching](ci.md#caching) |
| One-layer `pnpm install --frozen-lockfile` | A throwaway or single-stage image | Source edits should not reinstall dependencies | [Docker](ci.md#docker) |
| `pnpm deploy --prod <dir>` in a build stage | The production stage for one workspace project: copy the output into the final image | The filter matches no project or several: `ERR_PNPM_NOTHING_TO_DEPLOY` or `ERR_PNPM_CANNOT_DEPLOY_MANY` | [pnpm deploy](ci.md#pnpm-deploy) |

## Publish, pack or deploy

| Options | Choose when | Avoid when | Link |
|---|---|---|---|
| `pnpm publish` (`-r` for the workspace) | Releasing to a registry: `workspace:` and `catalog:` specs are replaced in the published manifest; `-r` publishes packages whose version is not yet on the registry and never private ones | A public package lists a private workspace package in `dependencies`: it fails with `ERR_PNPM_PRIVATE_WORKSPACE_DEPENDENCY` | [publishing](ci.md#publishing) |
| `pnpm pack` | Inspecting the tarball and the replaced specs before a release | You also need the registry upload: `pnpm publish --dry-run` rehearses everything except the upload | [publishing](ci.md#publishing) |
| `pnpm deploy [--prod] <dir>` | Shipping one project as a directory (an image, a serverless bundle): the files `pnpm pack` would include plus an isolated `node_modules`; since 12.2.0 it does not require `injectWorkspacePackages` | A peer with several candidate versions: it fails with `ERR_PNPM_DEPLOY_AMBIGUOUS_PEER`, so pin it with `overrides` or enable `injectWorkspacePackages` | [pnpm deploy](ci.md#pnpm-deploy) |

## Sources

- https://pnpm.io/pnpm-workspace_yaml
- https://pnpm.io/npmrc
- https://pnpm.io/catalogs
- https://pnpm.io/workspaces
- https://pnpm.io/settings/node-modules
- https://pnpm.io/settings/build
- https://pnpm.io/settings/dependency-resolution
- https://pnpm.io/settings/peer-dependencies
- https://pnpm.io/settings/other
- https://pnpm.io/settings/cli
- https://pnpm.io/supply-chain-security
- https://pnpm.io/filtering
- https://pnpm.io/workspace-task-orchestration
- https://pnpm.io/cli/recursive
- https://pnpm.io/cli/run
- https://pnpm.io/cli/exec
- https://pnpm.io/cli/dlx
- https://pnpm.io/cli/patch
- https://pnpm.io/pnpmfile
- https://pnpm.io/cli/approve-builds
- https://pnpm.io/cli/install
- https://pnpm.io/cli/ci
- https://pnpm.io/cli/pipeline
- https://pnpm.io/cli/fetch
- https://pnpm.io/cli/deploy
- https://pnpm.io/cli/publish
- https://pnpm.io/continuous-integration
- https://pnpm.io/docker
- https://pnpm.io/package_json
- https://pnpm.io/blog/releases/11.0
- https://pnpm.io/blog/releases/12.0
- https://pnpm.io/blog/releases/12.1
- https://github.com/pnpm/setup

Verified against pnpm 12.15.0 on 2026-12-03.
