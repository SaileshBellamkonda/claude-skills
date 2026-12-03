# Supply-chain and security settings

Scope: release-age gating, trust policy, exotic sources, lockfile verification, build-script gating, registries and credentials, audit and SBOM.

Applies to: pnpm 12.0.0 to 12.15.0

## Contents

- [Defaults at a glance](#defaults-at-a-glance)
- [minimumReleaseAge](#minimumreleaseage)
- [trustPolicy](#trustpolicy)
- [blockExoticSubdeps](#blockexoticsubdeps)
- [Lockfile verification and trustLockfile](#lockfile-verification-and-trustlockfile)
- [Registries and credentials](#registries-and-credentials)
- [audit, sbom, licenses](#audit-sbom-licenses)
- [Hardened baseline](#hardened-baseline)
- [Sources](#sources)

## Defaults at a glance

| Setting | Default | Error when violated |
|---|---|---|
| `minimumReleaseAge` | `1440` (minutes) | `ERR_PNPM_NO_MATURE_MATCHING_VERSION` (strict) / `ERR_PNPM_MINIMUM_RELEASE_AGE_VIOLATION` (lockfile entry) |
| `minimumReleaseAgeStrict` | `true` if `minimumReleaseAge` is set explicitly (since 12.3), else `false` | |
| `minimumReleaseAgeIgnoreMissingTime` | `true` | |
| `trustPolicy` | `off` | `ERR_PNPM_TRUST_DOWNGRADE` |
| `blockExoticSubdeps` | `true` | `ERR_PNPM_EXOTIC_SUBDEP` |
| `strictDepBuilds` | `true` | `ERR_PNPM_IGNORED_BUILDS` |
| `trustLockfile` | `false` | |

All are `pnpm-workspace.yaml` settings (global `config.yaml` works too). CLI: `--config.minimum-release-age=0`, `--trust-policy`, `--trust-policy-exclude`, `--trust-policy-ignore-after`, `--trust-lockfile` (on `install`, `add`, `update` and `remove` since 12.3).

## minimumReleaseAge

Do not install versions published less than N minutes ago (covers transitive deps and the pinned pnpm version).

```yaml
minimumReleaseAge: 10080          # one week
minimumReleaseAgeExclude:
  - "@my-org/*"                   # name pattern
  - webpack                       # every version
  - "nx@21.6.5"                   # exact version
  - "webpack@4.47.0 || 5.102.1"   # version list
```

- Non-strict: when no version in range is old enough, pnpm picks a younger one and records it in `minimumReleaseAgeExclude` so frozen installs pass.
- Strict: resolution fails; interactive runs prompt to approve and append exclusions. `--no-save` with strict fails (`ERR_PNPM_STRICT_MIN_RELEASE_AGE_REQUIRES_SAVE`).
- `minimumReleaseAge: 0` opts out.
- `minimumReleaseAgeExcludePrune: true` - `add`/`update`/`remove` drop exclusions the new lockfile no longer needs (name patterns kept).
- `pnpm outdated` / `pnpm update -i` hide versions blocked by the age gate.
- `pnpm audit --fix` adds exclusions only for patched versions that are still too young.
- Releasing your own packages: add your scope to the exclude list or consumers inside the repo wait a day.

## trustPolicy

```yaml
trustPolicy: no-downgrade
trustPolicyExclude:
  - "chokidar@4.0.3"
  - "@babel/core@7.28.5"
trustPolicyIgnoreAfter: 525600    # minutes; skip the check for versions published > 1 year ago
```

- `no-downgrade`: fail when a version has a weaker trust level (trusted publisher / provenance / signatures) than earlier releases of the same package. Typical sign of a hijacked publish.
- Prereleases are ignored when installing stable versions.
- `trustPolicyExcludePrune: true` (since 12.4) prunes stale `trustPolicyExclude` entries.

## blockExoticSubdeps

Transitive dependencies may not come from git repos or tarball URLs; only direct deps can. Keep `true`. If a direct dep pulls a git subdep, override it to a registry version:

```yaml
overrides:
  "some-lib>forked-dep": "^2.0.0"
```

## Lockfile verification and trustLockfile

- Every install re-checks every `pnpm-lock.yaml` entry against `minimumReleaseAge`, `trustPolicy` and `blockExoticSubdeps` before downloading: `✓ Lockfile passes supply-chain policies`. A tampered PR lockfile cannot smuggle an immature or exotic package.
- The verdict is cached in the metadata cache (`pnpm cache path`); cache it in CI to skip re-verification.
- Entries without `integrity` fail with `ERR_PNPM_MISSING_TARBALL_INTEGRITY`.
- `trustLockfile: true` / `--trust-lockfile` skips the re-check. Use only where outside contributors cannot change the lockfile.
- `lockfile.integrityTarget: tar` (since 12.15) pins hashes of the uncompressed tar, so recompressed tarballs do not churn the lockfile.
- `bootConfig` (since 12.15) sets release-age/trust policy for installing config dependencies and the pinned pnpm itself.
- Security scanners must read both YAML documents of `pnpm-lock.yaml` (the leading env document records `packageManagerDependencies`).

## Registries and credentials

- Credentials only in `.npmrc` (prefer user-level `~/.npmrc` or env) - never in `pnpm-workspace.yaml` (rejected).

```ini
# ~/.npmrc or CI-generated .npmrc
//npm.pkg.github.com/:_authToken=${GITHUB_TOKEN}
```

- Routing in `pnpm-workspace.yaml`, keyed by registry URL:

```yaml
registries:
  https://npm.acme.example/:
    scopes: ["@acme"]
    prefix: work            # lets package.json use "foo": "work:^1.0.0"
    serverType: artifactory # npm | artifactory | undeclared (strict)
```

- Old shape `registries: { "@acme": https://npm.acme.example/ }` still works. `@scope:registry=` in `.npmrc` is still read.
- `namedRegistries` is deprecated in favour of `prefix`.
- `ERR_PNPM_REGISTRY_NAME_MISMATCH` (since 12.15): registry returned metadata for a different package.
- `pnpm login` (web login works without a TTY), `pnpm logout`, `pnpm whoami`; `pnpm token` (since 12.13).
- One-off credentials: `--config.//registry.example.com/:_authToken=<token>` (since 12.15) or env `pnpm_config_//registry.npmjs.org/:_authToken` set via `env "name=value" pnpm ...`.
- Project `.npmrc` cannot redirect where pnpm downloads itself; repository config is treated as less trusted than user config.

## audit, sbom, licenses

```bash
pnpm audit                      # bulk advisories endpoint
pnpm audit --audit-level high
pnpm audit --fix                # add overrides for patched versions
pnpm audit --fix update         # update lockfile within ranges instead
pnpm audit signatures           # verify registry signatures
pnpm sbom --sbom-format cyclonedx   # or spdx
pnpm licenses list --prod
```

```yaml
auditConfig:
  ignoreGhsas: [GHSA-xxxx-xxxx-xxxx]   # GHSA ids, not CVEs
audit:
  ignorePrune: true                    # `audit --fix` drops ignores no longer reported
```

## Hardened baseline

```yaml
minimumReleaseAge: 1440
minimumReleaseAgeExclude: ["@my-org/*"]
trustPolicy: no-downgrade
blockExoticSubdeps: true
strictDepBuilds: true
allowBuilds:
  esbuild: true
```

Plus: commit `pnpm-lock.yaml`, install with `--frozen-lockfile`, pin pnpm via `devEngines.packageManager`, keep `dangerouslyAllowAllBuilds` off.

## Sources
- https://pnpm.io/supply-chain-security
- https://pnpm.io/settings/dependency-resolution
- https://pnpm.io/settings/build
- https://pnpm.io/npmrc
- https://pnpm.io/cli/audit
- https://pnpm.io/blog/releases/11.0
- https://github.com/pnpm/pnpm/blob/main/pnpm/CHANGELOG.md

Verified against pnpm 12.15.0 on 2026-12-02.
