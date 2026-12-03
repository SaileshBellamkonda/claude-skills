# Signing and reproducibility

Deterministic and reproducible builds, SourceLink, symbol packages, strong naming, NuGet package signing and SBOM generation.

Applies to: .NET SDK 8–10+ (MSBuild, NuGet)

## Contents

- [Reproducible-build settings](#reproducible-build-settings)
- [SourceLink](#sourcelink)
- [Symbol packages](#symbol-packages)
- [Reproducible builds checklist](#reproducible-builds-checklist)
- [Verifying a build](#verifying-a-build)
- [Strong naming](#strong-naming)
- [NuGet package signing](#nuget-package-signing)
- [SBOM generation](#sbom-generation)
- [Build-performance notes](#build-performance-notes)
- [Sources](#sources)

## Reproducible-build settings

A **deterministic** build gives byte-identical assemblies for identical inputs. A **reproducible** build adds the discipline that anyone can rebuild the same commit elsewhere and obtain the same bytes.

| Property | Value on SDK 10.0.401 | Effect |
|---|---|---|
| `Deterministic` | `true` by default | The compiler replaces the timestamp and MVID with values derived from a hash of all inputs |
| `ContinuousIntegrationBuild` | unset (false) | "Enables settings that only apply to official builds"; with `Deterministic` it turns on `DeterministicSourcePaths`, and the bundled git reader restricts its configuration scope to `local` (`GitRepositoryConfigurationScope`), so a machine's global git config cannot change the metadata (both verified in the SDK targets) |
| `DeterministicSourcePaths` | `true` only when `Deterministic` and `ContinuousIntegrationBuild` are both `true` (verified) | Maps source roots to deterministic prefixes, so the checkout folder no longer leaks into the output |
| `PathMap` | empty; a build target fills it from the source roots when `DeterministicSourcePaths` is `true` | Set it yourself only for mappings the SDK cannot know |
| `EmbedUntrackedSources` | `true` (verified) | Embeds files that source control does not track (generated sources) in the PDB |
| `PublishRepositoryUrl` | empty | The SDK flows the repository URL and branch to packages only when this is `true`, to avoid leaking internal addresses |
| `DebugType` | `portable` in every configuration | `embedded` puts the PDB inside the assembly; `none` removes it |
| `IncludeSourceRevisionInInformationalVersion` | `true` | The commit hash (`SourceRevisionId`) is appended to `InformationalVersion` (.NET 8 and later) |

Inputs the compiler counts include the compiler version, its response files, referenced assemblies, **analyzers**, source files, the current directory path, the strong-name key file, SourceLink data, the culture and the default encoding. Anything that differs between two builds and appears in that list changes the output.

```xml
<!-- WHY: ContinuousIntegrationBuild remaps source paths; keep it off locally or debuggers lose the sources. GITHUB_ACTIONS and TF_BUILD are set by the CI services. -->
<PropertyGroup Label="Reproducible builds" Condition=" '$(GITHUB_ACTIONS)' == 'true' Or '$(TF_BUILD)' == 'True' ">
	<ContinuousIntegrationBuild>true</ContinuousIntegrationBuild>
</PropertyGroup>

<!-- WHY: repository metadata and untracked-source embedding make a package traceable to one commit. -->
<PropertyGroup Label="Source link and symbols">
	<PublishRepositoryUrl>true</PublishRepositoryUrl>
	<EmbedUntrackedSources>true</EmbedUntrackedSources>
	<DebugType>portable</DebugType>
</PropertyGroup>
```

Put both groups in the root `Directory.Build.props`; a `-p:ContinuousIntegrationBuild=true` on the command line (see [CI recipes](ci-pipelines.md#building-testing-and-packing)) also works and needs no condition. More settings: [common build settings](common-build-settings.md#deterministic-builds).

## SourceLink

Source Link embeds source-control metadata so debuggers fetch the exact source of a package. The .NET 8 SDK includes it, for projects of any target framework (the change also appended the commit to `InformationalVersion`). On SDK 10.0.401 the evaluation imports `Microsoft.SourceLink.Common` and the GitHub, GitLab, Azure Repos (Git) and Bitbucket (Git) providers (verified with `-preprocess`).

| Question | Answer |
|---|---|
| Is an explicit `Microsoft.SourceLink.*` package still needed? | Not for the four hosts above; keep one for a host the SDK does not bundle |
| How do I turn the bundled tooling off? | `SuppressImplicitGitSourceLink` set to `true` |
| How do I drop the commit from `InformationalVersion`? | `IncludeSourceRevisionInInformationalVersion` set to `false` |
| How do I check a package? | NuGet Package Explorer or the nuget.info site: the `Repository` metadata must show a commit, and each target framework needs its `.pdb` beside the `.dll` |
| Where is the repository URL in a package? | The SDK-derived URL and branch are written only when `PublishRepositoryUrl` is `true`; `RepositoryUrl`, `RepositoryType`, `RepositoryBranch` and `RepositoryCommit` are the pack properties you can also set explicitly |

## Symbol packages

| Setting | Effect |
|---|---|
| `IncludeSymbols` set to `true` | Pack also produces a symbols package next to the `.nupkg` |
| `SymbolPackageFormat` set to `snupkg` | The symbols package is a `.snupkg`; the default `symbols.nupkg` is the legacy format |
| `DebugType` set to `embedded` | Alternative: no symbol package, the PDB travels inside the assembly |

```xml
<!-- WHY: nuget.org's symbol server accepts only the snupkg format. Set this in the folders of packable libraries. -->
<PropertyGroup Label="Symbol packages">
	<IncludeSymbols>true</IncludeSymbols>
	<SymbolPackageFormat>snupkg</SymbolPackageFormat>
</PropertyGroup>
```

- **nuget.org limits.** Only managed portable PDBs; PDBs and DLLs built with a compiler from Visual Studio 15.9 or later; only `.pdb`, `.nuspec`, `.xml`, `.psmdcp`, `.rels` and `.p7s` files in the package.
- **Consumers** add `https://symbols.nuget.org/download/symbols` as a symbol source to step into package code.
- **Azure Artifacts** does not support debugging through `.snupkg` files.
- **Publishing.** For `nuget push`, the `.snupkg` follows the `.nupkg` when both are in the folder; check that your push tool does the same. Symbol packages carry no `authors`, `owners`, license or icon fields.
- **Legacy `.symbols.nupkg`** remains for native packages and compatibility only.

## Reproducible builds checklist

1. `Deterministic` stays `true`; never set it to `false` to silence a warning.
2. `ContinuousIntegrationBuild` is `true` in CI and in release builds, so the output does not depend on the checkout path.
3. No time-based, random or wildcard values in versions or generated code; derive versions from `VersionPrefix`, a tag or the commit. See [version properties](packaging-and-versioning.md#version-properties).
4. The SDK is pinned in `global.json` ([common build settings](common-build-settings.md#globaljson)); the compiler version is an input.
5. Package versions are exact (central versions, or lock files with `--locked-mode`), because referenced assemblies and **analyzers** are inputs; see [nuget-configuration.md](nuget-configuration.md#lock-files).
6. Source Link and `PublishRepositoryUrl` are on, and PDBs are published (`snupkg` or `embedded`).
7. Release builds run from a clean checkout of one commit, in `Release`, with the same property values for restore, build and pack.
8. Packing: the pack target documents `Deterministic`, `DeterministicTimestamp` and the `SOURCE_DATE_EPOCH` variable (NuGet 7.9.0 and later, default `true` from .NET 11). This was not verified on SDK 10; compare assemblies and PDBs rather than the zip bytes of a `.nupkg` unless you have confirmed it.

## Verifying a build

Rebuild the same commit from two clean checkouts in **different** folders, through the gate, and compare the outputs.

```text
dotnet run --file <skill-dir>/scripts/dotnet-gate.cs -- run -- dotnet build <solution> -c Release -p:ContinuousIntegrationBuild=true
sha256sum <checkout-a>/artifacts/bin/**/*.dll <checkout-a>/artifacts/bin/**/*.pdb
sha256sum <checkout-b>/artifacts/bin/**/*.dll <checkout-b>/artifacts/bin/**/*.pdb
```

- Matching hashes mean the build is reproducible for those inputs. A differing assembly points at an input from the list above: the folder name (path map missing), a timestamp, a floating package version or a different compiler.
- Compare the **assemblies and PDBs** first; they are what determinism guarantees.
- **Package checks.** `dotnet-validate` is a global tool, published only as prerelease versions and without NuGet team support, that validates `.nupkg` files from the command line; write-ups run it as `dotnet validate package local <file.nupkg>`. Check `dotnet validate --help` for the rules your version applies. NuGet Package Explorer and the nuget.info site show Source Link and repository metadata.
- **Signatures.** `dotnet nuget verify <package.nupkg>`; see [package signing](#nuget-package-signing).

## Strong naming

| Situation | Guidance |
|---|---|
| Library targeting only .NET Core or .NET 5 and later | Not required: strong naming has no effect on modern .NET runtimes |
| Library whose targets include .NET Framework or .NET Standard | Consider it; if you multi-target across both families, strong-name every target |
| Application | Do not, by default |
| Publisher identity wanted | Use Authenticode and NuGet package signing, not strong naming |

- **.NET Framework** enforces strict assembly loading for strong-named assemblies and a strong-named assembly can reference only strong-named assemblies; that is the only benefit and cost. The compiler warns CS8002 when a strong-named assembly references an unsigned one, which is safe to suppress in libraries that target only modern .NET.
- **Never change the key**: it changes the assembly identity and breaks compiled consumers. Never publish a strong-named and an unsigned variant of one library.
- **Key handling.** A public library may keep the key pair in source control, unless the key ever granted special permissions in partial-trust scenarios. Otherwise commit only the public key and use public signing.

```xml
<!-- WHY: set only for libraries that .NET Framework or .NET Standard consumers need; modern .NET ignores the strong name. -->
<PropertyGroup Label="Strong naming">
	<SignAssembly>true</SignAssembly>
	<AssemblyOriginatorKeyFile>$(MSBuildThisFileDirectory)strongname.snk</AssemblyOriginatorKeyFile>
</PropertyGroup>
```

`InternalsVisibleTo` items for signed friend assemblies take a `Key` metadata with the full public key, or use `$(PublicKey)` when it is defined; see [usings and transitive build files](usings-and-transitive-build-files.md#internalsvisibleto). Public signing (`PublicSign`) with a public-key-only file is the documented fallback.

## NuGet package signing

| Signature | Meaning |
|---|---|
| Author | Proves the package is unchanged since the author signed it, wherever it was fetched from; nuget.org needs the certificate registered first |
| Repository | A repository's integrity guarantee for every package it hosts, author-signed or not; nuget.org repository-signs all uploads automatically |

Signing certificate: valid for code signing, RSA key of 2048 bits or more. Add an RFC 3161 timestamp so the signature outlives the certificate. nuget.org additionally needs an author signature with one valid timestamp and a chain to a root trusted by default on Windows; self-issued certificates are rejected.

```text
dotnet nuget sign <package.nupkg> --certificate-path <cert.pfx> --certificate-password <password> --timestamper <timestamp-server-url> --output <signed-folder>
dotnet nuget verify <package.nupkg> --all
```

- **`sign` is non-interactive**: it never prompts for a password. Read the certificate and password from CI secrets; never commit a `.pfx` or its password.
- **Certificates** come from a file (PKCS12 only) or a store by `--certificate-subject-name` or `--certificate-fingerprint`. From .NET 9 the fingerprint may be SHA-256, SHA-384 or SHA-512; a SHA-1 fingerprint raised warning NU3043 in .NET 9 and is an error in .NET 10.
- **`--overwrite`** replaces an existing signature; without it the command fails. `--hash-algorithm` and `--timestamp-hash-algorithm` default to SHA256.
- **Platform support varies** by operating system and SDK combination. The documentation of signed-package verification has the matrix, and one reference page still describes author signing as `nuget.exe` on Windows only. Prove it in your CI image before you depend on it.
- **`dotnet nuget verify`** checks signatures (`--all` runs every available check); `--certificate-fingerprint` (SHA256, repeatable) pins the signer; from the .NET 10 SDK it also prints the package content hash, useful for lock-file errors.
- **Consuming signed packages:** require and trust signers through `signatureValidationMode` and `trustedSigners`; see [nuget-configuration.md](nuget-configuration.md#trusted-signers-and-signature-validation).

## SBOM generation

Microsoft's open-source SBOM tool generates SPDX manifests.

```text
dotnet tool install --global Microsoft.Sbom.DotNetTool
sbom-tool generate -b <drop-folder> -bc <build-components-folder> -pn <package-name> -pv <package-version> -ps <supplier> -nsb <namespace-base-uri>
sbom-tool validate -b <drop-folder> -o <validation-output-file> -mi SPDX:2.2
```

| Argument | Meaning |
|---|---|
| `-b` | The folder of files you ship; the tool hashes them and lists them |
| `-bc` | A folder the tool scans for project files to find build components |
| `-pn`, `-pv`, `-ps` | Name, version and supplier of the described package |
| `-nsb` | A base URI shared across your organization; the tool builds the SBOM namespace from it |
| `-mi SPDX:3.0` | Choose SPDX 3.0; the default is SPDX 2.2 |

- Run it after publish or pack, against the folder you ship, and keep the manifest as a CI artifact. The documented manifest location is `<drop folder>/_manifest/spdx_2.2/manifest.spdx.json` (`spdx_3.0` for SPDX 3.0).
- The tool's README does not document an MSBuild integration, so this skill does not either.
- Treat an SBOM as an inventory of what was built, not as proof of integrity; pair it with signing and the checks above.

## Build-performance notes

- **`EmbedUntrackedSources` is on by default**, and the SDK runs a source-control query target (`_SetEmbeddedFilesFromSourceControlManagerUntrackedFiles`) in builds that are not design-time builds. It exists whenever the property is true; disable it only if the query shows up in a [binary log](diagnostics-and-troubleshooting.md#binary-logs) and nobody needs the embedded files.
- **Time-based versions and stamps** make every build different, which defeats incremental compilation and caches. See [pitfalls](pitfalls.md#packaging-and-versioning).
- **`DebugType` set to `embedded`** enlarges every assembly and every package; prefer `portable` plus a symbol package.
- **Symbol packages** add one more file to pack and push; enable them in packable folders only.
- **Reproducibility checks** double the build; run them on a schedule or before a release, not on every commit.

## Sources

- https://learn.microsoft.com/en-us/dotnet/csharp/language-reference/compiler-options/code-generation
- https://learn.microsoft.com/en-us/dotnet/core/project-sdk/msbuild-props
- https://learn.microsoft.com/en-us/dotnet/core/compatibility/sdk/8.0/source-link
- https://learn.microsoft.com/en-us/dotnet/standard/library-guidance/sourcelink
- https://learn.microsoft.com/en-us/dotnet/standard/library-guidance/strong-naming
- https://learn.microsoft.com/en-us/nuget/create-packages/symbol-packages-snupkg
- https://learn.microsoft.com/en-us/nuget/reference/msbuild-targets
- https://learn.microsoft.com/en-us/nuget/reference/signed-packages-reference
- https://learn.microsoft.com/en-us/dotnet/core/tools/dotnet-nuget-sign
- https://learn.microsoft.com/en-us/dotnet/core/tools/dotnet-nuget-verify
- https://learn.microsoft.com/en-us/dotnet/core/tools/dotnet-nuget-trust
- https://learn.microsoft.com/en-us/nuget/reference/nuget-config-file
- https://github.com/microsoft/sbom-tool
- https://www.nuget.org/packages/dotnet-validate/
- https://github.com/dotnet/sourcelink

Verified against .NET SDK 10.0.401 (MSBuild) on 2026-12-02.
