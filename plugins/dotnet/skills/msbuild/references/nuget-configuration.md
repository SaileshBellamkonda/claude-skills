# NuGet configuration

`nuget.config` hierarchy and `<clear />`, package sources and source mapping, authenticated feeds, audit settings, lock files, packages folders, `dotnet nuget why` and trusted signers.

Applies to: .NET SDK 8–10+ (MSBuild, NuGet)

## Contents

- [Hierarchy and clear](#hierarchy-and-clear)
- [A repository nuget.config](#a-repository-nugetconfig)
- [Package sources](#package-sources)
- [Package source mapping](#package-source-mapping)
- [Authenticated feeds](#authenticated-feeds)
- [NuGet audit](#nuget-audit)
- [Lock files](#lock-files)
- [Packages folders and caches](#packages-folders-and-caches)
- [Finding why a package is there](#finding-why-a-package-is-there)
- [Trusted signers and signature validation](#trusted-signers-and-signature-validation)
- [Prefer and avoid](#prefer-and-avoid)
- [Build-performance notes](#build-performance-notes)
- [Sources](#sources)

## Hierarchy and clear

NuGet merges every `nuget.config` it finds. Without `--configfile`, it loads in this order, and the closest file wins:

| Order | File | Location |
|---|---|---|
| 1 | `NuGetDefaults.Config` (uncommon; package sources and the default push source only) | `%ProgramFiles(x86)%\NuGet` on Windows; `$XDG_DATA_HOME` on Linux and macOS |
| 2 | Computer-level | `%ProgramFiles(x86)%\NuGet\Config`; `/etc/opt/NuGet/Config` on Linux, `/Library/Application Support` on macOS (or `$NUGET_COMMON_APPLICATION_DATA/NuGet/Config` when that variable is set) |
| 3 | User-level | `%appdata%\NuGet\NuGet.Config`; `~/.nuget/NuGet/NuGet.Config` for the `dotnet` CLI on Linux and macOS (`~/.config/NuGet` is for Mono and `nuget.exe`); extra files in `config/*.config` beside it |
| 4 | Every folder from the drive root down to the solution folder | The repository `nuget.config` belongs here |

- **Single-item settings** (`defaultPushSource`, `globalPackagesFolder`) are replaced by the closer file.
- **Collection sections** (`packageSources`, `auditSources`) are combined across files.
- **`<clear />`** inside a section ignores everything defined for it in earlier files. A repository file that omits it inherits sources from the user and machine files, so restore differs between machines.
- **`--configfile <file>`** makes NuGet use that file alone.
- **A file in a project folder has no effect on that project**; on the command line the project folder is treated as the solution folder, so restoring a project and restoring its solution can differ.
- **Environment variables** in values use the `%NAME%` form on every operating system, never `$NAME`; an undefined variable stays literal.
- A malformed file is ignored in full, silently. Edit with `dotnet nuget config` or validate the XML.

## A repository nuget.config

```xml
<?xml version="1.0" encoding="utf-8"?>
<configuration>
	<!-- WHY clear: sources from user and machine files must not leak into restore. -->
	<packageSources>
		<clear />
		<add key="nuget.org" value="https://api.nuget.org/v3/index.json" />
	</packageSources>

	<!-- WHY mapping: every package, transitive ones included, comes from the source named here. -->
	<packageSourceMapping>
		<clear />
		<packageSource key="nuget.org">
			<package pattern="*" />
		</packageSource>
	</packageSourceMapping>

	<!-- WHY audit sources: vulnerability data without making the source a package feed. -->
	<auditSources>
		<clear />
		<add key="nuget.org" value="https://api.nuget.org/v3/index.json" />
	</auditSources>
</configuration>
```

Keep one file at the repository root. Never put credentials in it; see [authenticated feeds](#authenticated-feeds).

## Package sources

| Setting | Meaning |
|---|---|
| `packageSources` | The feeds. The order is ignored by restore for `PackageReference` projects |
| `disabledPackageSources` | Names of sources that stay listed but switched off |
| `protocolVersion` | `3` for a `.json` service index; other sources default to the V2 protocol |
| `allowInsecureConnections` | Silences the warning for an `http` source (NuGet 6.8 and later); prefer `https` |
| `RestoreSources`, `--source` | Override `packageSources` for one invocation |
| `RestoreConfigFile` | Path to a `nuget.config` to apply to restore from MSBuild |
| `RestoreAdditionalProjectSources` | Add sources for one project from MSBuild |

Use sources you trust. `dotnet nuget` has source commands (`add source`, `update source`, `list source`, `disable source`) for editing the files from scripts. With several sources and central package management, NuGet warns NU1507 until package source mapping or a single source is in place.

## Package source mapping

Package source mapping decides, per package, which sources NuGet may download from. It needs NuGet 6.0 or later, the .NET SDK 6.0.100 or later, or `nuget.exe` 6.0 or later; older tools ignore it.

| Rule | Detail |
|---|---|
| Opt-in | Defining `packageSourceMapping` turns it on |
| Coverage | Every package, **including transitive ones**, must match a pattern, or restore fails |
| Patterns | An exact id, or a prefix ending in `*`; `*` alone matches everything |
| Precedence | Exact ids first, then the longest prefix, then `*` |
| One `packageSource` element per source | Its `key` must equal the source's key in `packageSources` exactly |
| Same pattern on two sources | Allowed, but the package may then come from either |

```xml
<packageSourceMapping>
	<packageSource key="contoso">
		<package pattern="Contoso.*" />
	</packageSource>
	<packageSource key="nuget.org">
		<package pattern="*" />
	</packageSource>
</packageSourceMapping>
```

- **Scope.** It filters downloads during restore, install and update. It does not filter metadata queries: `dotnet package add` and `dotnet list package --outdated`, `--deprecated` and `--vulnerable` send package ids to all configured sources.
- **The global packages folder bypasses it.** A package already there is used without a source lookup, so declare a repository-local `globalPackagesFolder` while you onboard.
- **Onboarding.** Declare a local packages folder, restore, list every package with `dotnet list package --include-transitive`, write the patterns, clear the folder with `dotnet nuget locals global-packages --clear`, restore again. The `NuGet.PackageSourceMapper` tool can generate the file from a restored repository.
- **Azure Pipelines.** The `DotNetCoreCLI@2` task needs `feed-` prefixes in mappings; calling `dotnet` from a script after `NuGetAuthenticate@1` avoids that.

## Authenticated feeds

When a feed answers 401, NuGet looks for credentials in this order: the environment variable `NuGetPackageSourceCredentials_<source name>`, credentials in `nuget.config` files, then a credential provider. Prefer, from best to worst:

| Rank | Method | Notes |
|---|---|---|
| 1 | Credential provider | No secret on disk. The Azure Artifacts provider ships with Visual Studio but must be installed separately for the `dotnet` CLI; AWS CodeArtifact has its own |
| 2 | Encrypted password in `nuget.config` | Windows only, and decryptable only by the same user on the same machine |
| 3 | `%ENV_VAR%` macros in `nuget.config` | The file shows which variable carries the secret |
| 4 | `NuGetPackageSourceCredentials_<name>` | Value `Username=<user>;Password=<password>`, optionally `;ValidAuthenticationTypes=<types>`. A wrong format is ignored silently, and the variable outranks the file |
| 5 | Clear-text password in a file | Only where nothing else is possible, and never in a committed file |

- **Never commit a secret.** Keep credentials in the user-level file, the CI secret store or a credential provider. A repository `nuget.config` lists sources only.
- **Source names** used with the environment variable cannot contain characters that environment variable names reject, such as spaces.
- **Interactive prompts.** The `dotnet` CLI is non-interactive for credential providers unless `--interactive` is on; the .NET 10 SDK turns it on in interactive terminals, so pass `--interactive false` in scripts. MSBuild uses the `NuGetInteractive` property.
- **GitHub Actions.** `actions/setup-dotnet` with `source-url` reads `NUGET_AUTH_TOKEN`. **Azure Pipelines:** `NuGetAuthenticate@1`, then plain `dotnet` in a script step.
- **Client certificates.** HTTPS feeds that need mutual TLS use the `clientCertificates` section (NuGet 5.7 and later); never commit the key file or its password.

## NuGet audit

| Setting | Default | Meaning |
|---|---|---|
| `NuGetAudit` | `true` | `false` turns auditing off |
| `NuGetAuditMode` | `all` when a project targets `net10.0` or higher, otherwise `direct`; a multi-targeted project uses `all` when any target selects it | `direct`: top-level packages only; `all`: transitive too |
| `NuGetAuditLevel` | `low` | Minimum severity reported: `low`, `moderate`, `high`, `critical` |
| `NuGetAuditSuppress` item | none | `Include` is an advisory URL; suppresses it everywhere (NuGet 6.11 and the 8.0.400 SDK or later) |
| `auditSources` | the package sources | Where vulnerability data comes from (NuGet 6.12, .NET 9.0.100 SDK) |

```xml
<!-- WHY: the last resort for an advisory that was analyzed and does not apply; remove it when a fixed version ships. -->
<ItemGroup Label="NuGet audit suppressions">
	<NuGetAuditSuppress Include="https://github.com/advisories/REPLACE_WITH_ADVISORY_ID" />
</ItemGroup>
```

| Code | Meaning |
|---|---|
| NU1900 | Error getting vulnerability data from a source |
| NU1901 to NU1904 | A package with low, moderate, high or critical severity |
| NU1905 | An audit source provides no vulnerability database |

- **Audit sources.** When `auditSources` is missing or cleared with nothing added, the package sources are used and NU1905 is suppressed. `https://data.nuget.org/v3/index.json` is a vulnerability-only index, useful where `api.nuget.org` is blocked. The V2 protocol is deprecated, and since the .NET 10.0.400 SDK an audit source over plain HTTP fails with error NU1302 unless it sets `allowInsecureConnections="true"`; prefer an `https` source.
- **Reading the output.** `dotnet list package --vulnerable --include-transitive` (`--include-transitive` is not the default); audit sources are honored there from NuGet 6.14 and the .NET 9.0.300 SDK. `dotnet package update --vulnerable` raises vulnerable packages to the first fixed version (.NET 10 SDK). The .NET 10 SDK restores before `dotnet package list`, so run it with the gate's `--class build` override; see [verification](upgrade-guide.md#verification).
- **Transitive advisories.** Upgrade the package closest to your direct references first, then pin through central package management, then reference the package directly. Pins in a library become package dependencies.
- **Do not fail every build on a new advisory.** Use `WarningsNotAsErrors` for NU1901 to NU1904, and fail in one dedicated job; see the [audit job](ci-pipelines.md#audit-job).
- **Pruning.** The .NET 10 SDK prunes framework-provided packages for `net10.0` and higher (`RestoreEnablePackagePruning`), which removes false positives; NU1510 asks you to delete a reference that pruning made redundant.

More build-file context: [common build settings](common-build-settings.md#nuget-audit).

## Lock files

| MSBuild property | `dotnet` option | Meaning |
|---|---|---|
| `RestorePackagesWithLockFile` | `--use-lock-file` | Write and use `packages.lock.json` next to the project |
| `RestoreLockedMode` | `--locked-mode` | Fail instead of changing the graph |
| `RestoreForceEvaluate` | `--force-evaluate` | Recompute floating versions and rewrite the lock file |
| `NuGetLockFilePath` | `--lock-file-path` | A custom location (`packages.<project>.lock.json` when projects share a folder) |

- **Locked mode fails with NU1004** when the project's frameworks or package references differ from the file. Regenerate without locked mode and commit the result.
- **A lock file, once present, is used** even if the property is unset.
- **Commit lock files for applications and tools**, which sit at the start of the dependency chain. A library's lock file does not constrain the projects that consume it, so do not commit it.
- **Implicit SDK packages follow the SDK**, so a different SDK can break locked restore. Pin the SDK in `global.json` with `rollForward` set to `disable`; see [common build settings](common-build-settings.md#globaljson).
- **Format and pruning.** The file format version depends on features such as central transitive pinning; enabling pruning shrinks the next regenerated file.
- **Investigating a hash mismatch.** From the .NET 10 SDK, `dotnet nuget verify` prints a package's content hash.
- **Interaction with central package management:** [nested files and lock files](central-package-management.md#nested-files-and-lock-files).

## Packages folders and caches

| Folder | Default (Windows; Linux and macOS) | Override |
|---|---|---|
| global-packages | `%userprofile%\.nuget\packages`; `~/.nuget/packages` | `NUGET_PACKAGES` (wins), `globalPackagesFolder`, `RestorePackagesPath` |
| http-cache | `%localappdata%\NuGet\v3-cache`; `~/.local/share/NuGet/v3-cache` | `NUGET_HTTP_CACHE_PATH` |
| temp | `%temp%\NuGetScratch`; `/tmp/NuGetScratch<user>` on Linux | `NUGET_SCRATCH` |
| plugins-cache | `%localappdata%\NuGet\plugins-cache`; `~/.local/share/NuGet/plugins-cache` | `NUGET_PLUGINS_CACHE_PATH` |

- `dotnet nuget locals all --list` prints them; `dotnet nuget locals <name> --clear` empties one, and `--clear` on `global-packages` forces every project to download again.
- The http-cache expires entries after about 30 minutes; clear it to see a version published just now.
- **Parallel agents on one machine** must share one temp (`NuGetScratch`) folder, because NuGet uses it for file locks around the global and http caches.
- `updatePackageLastAccessTime` set to `true` keeps package timestamps current so a cleanup tool can find unused packages; NuGet ships no such tool.

## Finding why a package is there

```text
dotnet nuget why [<PROJECT|SOLUTION>] <PACKAGE> [-f|--framework <FRAMEWORK>]
```

Available from the .NET 8.0.4xx SDK. It prints the dependency paths that bring the package in, per framework; from the 9.0.200 version it also prints a tree per runtime identifier. Since the .NET 9 SDK it accepts a `project.assets.json` instead of a project. Use it before pinning or suppressing: [audit](#nuget-audit) advisories often disappear by upgrading the direct parent.

## Trusted signers and signature validation

- **Default.** NuGet accepts every author and repository signature. `dotnet nuget trust` narrows that to the signers you list.
- **Validation mode.** The `signatureValidationMode` key in the `config` section is `accept` (default) or `require`; `require` needs a non-empty `trustedSigners` list.
- **nuget.org.** It repository-signs every package it hosts; author signatures need a certificate registered on the account. See [signing](signing-and-reproducibility.md#nuget-package-signing).

| Command | Effect |
|---|---|
| `dotnet nuget trust list` | Show the signers (a `[U]` marks an untrusted-root allowance) |
| `dotnet nuget trust source <name> [--source-url <v3-url>] [--owners "<a>;<b>"]` | Trust a repository, optionally limited to owners |
| `dotnet nuget trust author <name> <package.nupkg>` | Trust the author signature of a signed package |
| `dotnet nuget trust repository <name> <package.nupkg>` | Trust a repository signature |
| `dotnet nuget trust certificate <name> <fingerprint> [--algorithm SHA256]` | Trust a certificate fingerprint (SHA256, SHA384 or SHA512) |
| `dotnet nuget trust sync <name>` / `remove <name>` | Refresh a repository's certificates / delete a signer |

```xml
<!-- WHY: restore accepts only packages signed by these signers. -->
<config>
	<add key="signatureValidationMode" value="require" />
</config>
<trustedSigners>
	<repository name="nuget.org" serviceIndex="https://api.nuget.org/v3/index.json">
		<certificate fingerprint="REPLACE_WITH_SHA256_FINGERPRINT" hashAlgorithm="SHA256" allowUntrustedRoot="false" />
		<owners>REPLACE_WITH_OWNER_LIST</owners>
	</repository>
</trustedSigners>
```

Let `dotnet nuget trust author`, `repository` or `source` read the fingerprints from a real signed package or feed instead of typing them from documentation; do not set `allowUntrustedRoot` to `true` for a public feed. Signing and verifying your own packages: [signing-and-reproducibility.md](signing-and-reproducibility.md#nuget-package-signing).

## Prefer and avoid

| Prefer | Avoid |
|---|---|
| One repository `nuget.config` with `<clear />` in every collection section | Relying on user or machine sources |
| Package source mapping with a `*` default | Several sources with no mapping (NU1507, substitution risk) |
| A credential provider or CI secret variable | Secrets in a committed file |
| `NuGetAuditMode` `all` (the default at `net10.0`; set it explicitly for older frameworks), audit failures in one job | Audit warnings as errors in every build |
| Lock files for applications, with `--locked-mode` in CI | Lock files for libraries; unpinned SDKs with locked mode |
| `dotnet nuget why` before a pin | Pinning blindly |

## Build-performance notes

- **Every extra source is queried during restore.** Keep the source list short and map packages so NuGet asks one feed per package.
- **Audit adds a vulnerability-data download per restore** (`auditSources`); cached restores of unchanged projects skip it.
- **A warm global-packages folder is the biggest saving.** Cache it in CI and avoid `locals --clear` outside troubleshooting.
- **Locked mode skips dependency re-evaluation**, so restores of unchanged inputs are faster.
- **Pruning (.NET 10)** removes framework-provided packages from the graph, which means fewer packages to restore and audit.

## Sources

- https://learn.microsoft.com/en-us/nuget/consume-packages/configuring-nuget-behavior
- https://learn.microsoft.com/en-us/nuget/reference/nuget-config-file
- https://learn.microsoft.com/en-us/nuget/consume-packages/package-source-mapping
- https://learn.microsoft.com/en-us/nuget/consume-packages/consuming-packages-authenticated-feeds
- https://learn.microsoft.com/en-us/nuget/concepts/auditing-packages
- https://learn.microsoft.com/en-us/dotnet/core/compatibility/sdk/10.0/nugetaudit-transitive-packages
- https://learn.microsoft.com/en-us/dotnet/core/compatibility/sdk/10.0/nuget-audit-source-http-disallowed
- https://learn.microsoft.com/en-us/nuget/consume-packages/package-references-in-project-files
- https://learn.microsoft.com/en-us/nuget/reference/errors-and-warnings/nu1004
- https://learn.microsoft.com/en-us/nuget/consume-packages/managing-the-global-packages-and-cache-folders
- https://learn.microsoft.com/en-us/dotnet/core/tools/dotnet-nuget-why
- https://learn.microsoft.com/en-us/dotnet/core/tools/dotnet-nuget-trust
- https://learn.microsoft.com/en-us/dotnet/core/tools/dotnet-nuget-verify
- https://learn.microsoft.com/en-us/nuget/reference/signed-packages-reference
- https://learn.microsoft.com/en-us/nuget/consume-packages/central-package-management
- https://learn.microsoft.com/en-us/dotnet/core/whats-new/dotnet-10/sdk
- https://github.com/actions/setup-dotnet

Verified against .NET SDK 10.0.401 (MSBuild) on 2026-12-02.
