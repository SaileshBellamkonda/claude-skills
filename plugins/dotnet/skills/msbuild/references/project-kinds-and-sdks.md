# Project kinds and SDKs

What belongs in a csproj, the skeleton for each project kind, the Web, Razor, WebAssembly and Worker SDKs, SPA libraries, and multi-targeting.

Applies to: .NET SDK 8–10+ (MSBuild)

## Contents

- [The thin csproj](#the-thin-csproj)
- [SDK choice](#sdk-choice)
- [Skeleton per kind](#skeleton-per-kind)
- [ASP.NET Core in a library](#aspnet-core-in-a-library)
- [Web host over a Razor library](#web-host-over-a-razor-library)
- [WebAssembly host](#webassembly-host)
- [SPA library](#spa-library)
- [Worker and console hosts](#worker-and-console-hosts)
- [Multi-targeting](#multi-targeting)
- [Windows-only frameworks](#windows-only-frameworks)
- [Nested projects](#nested-projects)
- [Build-performance notes](#build-performance-notes)
- [Prefer and avoid](#prefer-and-avoid)
- [Sources](#sources)

## The thin csproj

In a layered repository a csproj states only what is **specific to that project**. Everything shared lives in the `Directory.Build.*`
layers ([directory-build-layering.md](directory-build-layering.md)).

| Belongs in the csproj | Belongs in a shared layer |
|---|---|
| `Sdk` attribute, `Description`, a reasoned opt-out (`IsAotCompatible` `false`) | `LangVersion`, `Nullable`, `ImplicitUsings`, analysis level, warnings policy |
| `PackageReference` (no `Version`), `FrameworkReference`, `ProjectReference` | Package versions ([central-package-management.md](central-package-management.md)) |
| `InternalsVisibleTo`, project-specific `Using` items, `AdditionalTargetFrameworks` | Default target framework, naming prefixes, namespace derivation, assembly and package metadata |
| Items and targets that only this project needs (embedded resources, a SPA build) | `OutputType` for a folder of applications, `IsPackable` per folder |

SDK-consumed inputs (naming, packability-gated groups) are **not** csproj properties: a csproj body is evaluated too late for them
([evaluation-and-import-order.md](evaluation-and-import-order.md)). A header comment names the project and says why it exists.
Group order, labels and comment style: [style.md](style.md).

## SDK choice

| `Sdk` attribute | Use for | It adds |
|---|---|---|
| `Microsoft.NET.Sdk` | Libraries, console programs, tools, tests | The base targets; `OutputType` `Library` unless set |
| `Microsoft.NET.Sdk.Web` | ASP.NET Core hosts (executables) | Imports the Razor SDK; an implicit `FrameworkReference` to `Microsoft.AspNetCore.App`; web implicit usings; default web content items (`wwwroot`, JSON files) |
| `Microsoft.NET.Sdk.Razor` | Razor class libraries (components, pages, static web assets) | Razor compilation and static web assets; **no** implicit ASP.NET Core framework reference |
| `Microsoft.NET.Sdk.BlazorWebAssembly` | A Blazor WebAssembly app (a browser host) | The WebAssembly publish pipeline: boot files, compression, trimming |
| `Microsoft.NET.Sdk.Worker` | Background-service hosts | Hosting, configuration, DI and logging implicit usings |

Verified in the SDK 10.0.401 targets: the Web SDK sets `FrameworkReference Include="Microsoft.AspNetCore.App"` unless
`DisableImplicitFrameworkReferences` is `true`, and imports the Razor SDK. A test project that hosts an API in process also uses the Web
SDK ([test-projects.md](test-projects.md)). `Microsoft.NET.Sdk.WindowsDesktop` is no longer needed (NETSDK1137): use `Microsoft.NET.Sdk`
with `UseWindowsForms` or `UseWPF` and a `-windows` target framework.

## Skeleton per kind

| Kind | Template | Key choices |
|---|---|---|
| Class library | [library.csproj.template](../assets/templates/csproj/library.csproj.template) | `Description`, versionless packages, `InternalsVisibleTo` built from the naming properties |
| Contract (abstractions) library | [contract.csproj.template](../assets/templates/csproj/contract.csproj.template) | No `PackageReference`, no `ProjectReference`; the name suffix `.Abstractions` is trimmed from the namespace |
| Test project | [test.csproj.template](../assets/templates/csproj/test.csproj.template) | Almost empty; runner and packages come from the test folder |
| ASP.NET Core host | [web-host.csproj.template](../assets/templates/csproj/web-host.csproj.template) | `Microsoft.NET.Sdk.Web`; `IsAotCompatible` opt-out with a reason |
| Razor class library | [razor-library.csproj.template](../assets/templates/csproj/razor-library.csproj.template) | `FrameworkReference`, not a package reference |
| .NET tool | [tool.csproj.template](../assets/templates/csproj/tool.csproj.template) | `PackAsTool`; packability set in folder props |
| Analyzer or source generator | no template; see [packaging-and-versioning.md](packaging-and-versioning.md) | `netstandard2.0`, `IsRoslynComponent`, content under `analyzers/dotnet/cs` |
| Native AOT smoke host | no template; see [publish-aot-trimming.md](publish-aot-trimming.md) | Console program, `PublishAot`, warnings as errors |

A dependency-free contract project keeps every implementation light: whatever it references is imposed on all implementations. A
repository can enforce "zero `PackageReference`" for such projects with an architecture test ([test-projects.md](test-projects.md)).

## ASP.NET Core in a library

A library that uses ASP.NET Core types (`HttpContext`, endpoint mapping, `IApplicationBuilder`) references the shared framework:

```xml
<ItemGroup>
	<FrameworkReference Include="Microsoft.AspNetCore.App" />
</ItemGroup>
```

Never add a `PackageReference` to `Microsoft.AspNetCore.App` or `Microsoft.AspNetCore.All` (NETSDK1080 and NETSDK1079): the shared
framework is not a package. This applies to a plain `Microsoft.NET.Sdk` library and to a Razor library. A library that only needs a
slice of the platform (`Microsoft.AspNetCore.Components.Web`, an `Abstractions` package) takes that package instead; a
`FrameworkReference` pulls the whole framework surface into every consumer's compile.

## Web host over a Razor library

A host that owns no `.razor` files of its own can miss static web assets at run time. The Web SDK enables the asset package only when
**this** project's own `Content` includes a `.razor` file; a host over a Razor library has none, so the interactive JavaScript runtime
answers 404 although the build succeeds. Force it on:

```xml
<PropertyGroup>
	<!-- WHY: every .razor file lives in a referenced library; without this the SDK never adds the web asset package to the host. -->
	<RequiresAspNetWebAssets>true</RequiresAspNetWebAssets>
</PropertyGroup>
```

Keep wiring (`AddXxx`, `MapXxx`) in the library so another application can reference it; the host only supplies `Program.cs`,
configuration files and the deployment shape. Razor Components hosting is not trimming or Native AOT safe, so the host and the Razor
library carry `IsAotCompatible` `false` with that reason ([publish-aot-trimming.md](publish-aot-trimming.md)).

## WebAssembly host

```xml
<Project Sdk="Microsoft.NET.Sdk.BlazorWebAssembly">
	<PropertyGroup>
		<!-- Not AOT-compatible today, matching the library it hosts. -->
		<IsAotCompatible>false</IsAotCompatible>
	</PropertyGroup>
	<ItemGroup>
		<!-- WHY direct: the boot-file generation (blazor.webassembly.js, the boot manifest) runs only when THIS project references the package directly. -->
		<PackageReference Include="Microsoft.AspNetCore.Components.WebAssembly" />
		<PackageReference Include="Microsoft.AspNetCore.Components.WebAssembly.DevServer" PrivateAssets="all" />
	</ItemGroup>
	<ItemGroup>
		<ProjectReference Include="..\MyProduct.Ui.Wasm\MyProduct.Ui.Wasm.csproj" />
	</ItemGroup>
</Project>
```

The host must reference `Microsoft.AspNetCore.Components.WebAssembly` **directly**, not only through a referenced library: without it
the framework files build but the browser boot script and boot manifest are never produced, the page 404s on its boot file, and
no warning names the cause. The dev server is a development-only package (`PrivateAssets="all"`). The host is served as static files;
no .NET runtime is needed on the server. A test project must not reference this host as a project (see
[test-projects.md](test-projects.md)).

## SPA library

A class library can carry a JavaScript single-page app and serve it from embedded resources. Layout: the app source in an `app/` folder,
built by `node` in a target, its output embedded, and an extension method that serves it.

```xml
<PropertyGroup>
	<SpaRoot>app\</SpaRoot>
	<!-- Keep node_modules and the build output out of every default item glob (evaluation reads the folder tree). -->
	<DefaultItemExcludes>$(DefaultItemExcludes);$(SpaRoot)node_modules\**;$(SpaRoot)dist\**</DefaultItemExcludes>
	<GenerateEmbeddedFilesManifest Condition=" $(Configuration.StartsWith('Release')) And '$(BuildSpa)' != 'false' ">true</GenerateEmbeddedFilesManifest>
</PropertyGroup>

<ItemGroup>
	<FrameworkReference Include="Microsoft.AspNetCore.App" />
	<PackageReference Include="Microsoft.Extensions.FileProviders.Embedded" />
</ItemGroup>

<ItemGroup>
	<!-- The source tree is visible in the project tree but never compiled or copied as .NET content. -->
	<Content Remove="$(SpaRoot)**" />
	<None Remove="$(SpaRoot)**" />
	<None Include="$(SpaRoot)**" Exclude="$(SpaRoot)node_modules\**;$(SpaRoot)dist\**" />
</ItemGroup>

<!-- BeforeBuild, not CoreCompile: embedded resources are gathered before CoreCompile, and two targets hooked to the same point have no order. -->
<Target Name="BuildAndEmbedSpa" BeforeTargets="BeforeBuild" Condition=" $(Configuration.StartsWith('Release')) And '$(BuildSpa)' != 'false' ">
	<Exec Command="node --version" ContinueOnError="true">
		<Output TaskParameter="ExitCode" PropertyName="_NodeExitCode" />
	</Exec>
	<Error Condition=" '$(_NodeExitCode)' != '0' " Text="Node.js is required to build the web client in app/. Install the current LTS and restart the shell, or pass -p:BuildSpa=false." />
	<Exec WorkingDirectory="$(SpaRoot)" Command="npm ci" />
	<Exec WorkingDirectory="$(SpaRoot)" Command="npm run build" />
	<ItemGroup>
		<_SpaDistFiles Include="$(SpaRoot)dist\**" Exclude="$(SpaRoot)dist\config.json" />
		<EmbeddedResource Include="@(_SpaDistFiles)">
			<LogicalName>wwwroot/$([MSBuild]::MakeRelative('$(MSBuildProjectDirectory)\$(SpaRoot)dist', '%(_SpaDistFiles.FullPath)').Replace('\', '/'))</LogicalName>
		</EmbeddedResource>
	</ItemGroup>
</Target>
```

- Run the build only in **Release** and behind an opt-out property, so an inner-loop build never needs `node`. Check `node` first and
  fail with the command that fixes it; see [custom-targets-and-tasks.md](custom-targets-and-tasks.md).
- A runtime-editable file (an API base address) is excluded from the embedded set and published loose by the host:

```xml
<!-- Host project: CopyToPublishDirectory Always, because an operator edits the published copy and PreserveNewest would then skip it. -->
<Target Name="PublishSpaConfig" AfterTargets="ComputeFilesToPublish">
	<ItemGroup>
		<ResolvedFileToPublish Include="$(SpaRoot)dist\config.json" Exclude="@(ResolvedFileToPublish)">
			<RelativePath>config.json</RelativePath>
			<CopyToPublishDirectory>Always</CopyToPublishDirectory>
		</ResolvedFileToPublish>
	</ItemGroup>
</Target>
```

- A host for local iteration uses `Microsoft.AspNetCore.SpaProxy` with `SpaProxyServerUrl` and `SpaProxyLaunchCommand` (`npm run dev`).
- Check the assembly (`GetManifestResourceNames()`), not the build result: a hook that ran too late produces a green build with zero resources.

## Worker and console hosts

A background service uses `Microsoft.NET.Sdk.Worker`; a console program uses `Microsoft.NET.Sdk` with `OutputType` `Exe` (set for a
folder of applications in its `Directory.Build.props`). Executables that read `appsettings.json` need the files copied to the output
(`CopyToOutputDirectory` `PreserveNewest`); web projects get them through the Web SDK's default content items, a plain
`Microsoft.NET.Sdk` executable needs a `None Update` item per file (guarded by `Exists`), which a hook file can declare once for every
`OutputType` `Exe` project.

## Multi-targeting

`TargetFramework` builds once; `TargetFrameworks` (a list) adds an **outer build** that dispatches one inner build per framework. Prefer a
single `TargetFramework` and add frameworks only for a real consumer need (an analyzer on `netstandard2.0`, a library for older runtimes).
Verified pattern for a layered repository, in the hook file loaded after the project body:

```xml
<!-- DefaultTargetFramework comes from the root Directory.Build.props. A csproj sets AdditionalTargetFrameworks and optionally DisableDefaultTargetFrameworks. -->
<PropertyGroup Label="Target frameworks" Condition=" '$(TargetFramework)' == '' And '$(TargetFrameworks)' == '' ">
	<_Frameworks Condition=" '$(DisableDefaultTargetFrameworks)' != 'true' ">$(DefaultTargetFramework)</_Frameworks>
	<_Frameworks Condition=" '$(AdditionalTargetFrameworks)' != '' ">$(AdditionalTargetFrameworks);$(_Frameworks)</_Frameworks>
	<_Frameworks>$(_Frameworks.Trim(';'))</_Frameworks>
	<!-- WHY two properties: a single framework must stay TargetFramework, or every project pays for an outer build. -->
	<TargetFramework Condition=" !$(_Frameworks.Contains(';')) ">$(_Frameworks)</TargetFramework>
	<TargetFrameworks Condition=" $(_Frameworks.Contains(';')) ">$(_Frameworks)</TargetFrameworks>
</PropertyGroup>
```

Evaluated results: nothing set gives `TargetFramework` `net10.0`; `AdditionalTargetFrameworks` `netstandard2.0` gives `TargetFrameworks`
`netstandard2.0;net10.0`; with `DisableDefaultTargetFrameworks` `true` it gives `TargetFramework` `netstandard2.0`.

Rules for conditions and items in a multi-targeting project:

- A `Condition` on `$(TargetFramework)` works only inside the **inner** build; the outer build has no `TargetFramework`. Use
  `$([MSBuild]::IsTargetFrameworkCompatible('$(TargetFramework)', 'net8.0'))` for "this framework or newer".
- `IsAotCompatible` and the trim analyzers need `net8.0` or newer (NETSDK1210 and NETSDK1212 otherwise). In a project that also targets
  `netstandard2.0`, set it for compatible frameworks only:
  `<IsAotCompatible Condition=" $([MSBuild]::IsTargetFrameworkCompatible('$(TargetFramework)', 'net8.0')) ">true</IsAotCompatible>`.
- Framework-specific packages: `<PackageReference Include="X" Condition=" '$(TargetFramework)' == 'netstandard2.0' " />`.
- `dotnet publish` of a multi-targeting project needs `-f <tfm>` (NETSDK1129).
- Compile-time symbols: `NET10_0_OR_GREATER`, `NETSTANDARD2_0`; a repository that targets one framework needs no `#if`.
- A repository-wide target runs in the outer build too; condition it on `'$(IsCrossTargetingBuild)' != 'true'` when it needs inner-build state
  ([custom-targets-and-tasks.md](custom-targets-and-tasks.md)).

## Windows-only frameworks

A `-windows` framework (`net10.0-windows`) builds on Linux and macOS only with `EnableWindowsTargeting` `true` (NETSDK1100). A CI leg
that restores the whole solution on Linux sets it on the command line (`-p:EnableWindowsTargeting=true`) or excludes the Windows-only
projects from its solution filter ([solutions-slnx-slnf.md](solutions-slnx-slnf.md)). A tool cannot target a platform (NETSDK1146).
A project that references native binaries (a vendor SDK that ships only for Windows) belongs behind an opt-in `UseXxx` flag that also
sets the `-windows` framework and the runtime identifier, so other projects are unaffected.

## Nested projects

A project folder that contains another project's folder makes the parent's default globs sweep up the child's files and its `obj/` output
(CS0579, CS0234). Prefer sibling folders; when nesting is unavoidable, `Remove` the five item types or add the folder to
`DefaultItemExcludes` in the **parent** csproj. Verified table and fix: [directory-build-layering.md](directory-build-layering.md).

## Build-performance notes

- Each extra target framework multiplies compile, analyzer and pack time for that project. Keep one framework by default and add frameworks
  per project.
- A single-element `TargetFrameworks` still creates an outer build and doubles the evaluations of that project; set `TargetFramework`.
- Use `Microsoft.NET.Sdk` for libraries; the Web and Razor SDKs add Razor compilation and static web asset passes that a library without
  `.razor` files does not need.
- Default globs enumerate the project folder on every evaluation: exclude `node_modules`, build outputs and nested project trees
  (`DefaultItemExcludes`); measure with `-profileEvaluation` ([diagnostics-and-troubleshooting.md](diagnostics-and-troubleshooting.md)).
- Run a SPA build only in Release and behind an opt-out; a `npm ci` on every build dominates build time.
- A `FrameworkReference` to the whole shared framework costs nothing at build time but widens the consumer's API surface; prefer the
  narrow package when a library needs one namespace.

## Prefer and avoid

| Prefer | Avoid |
|---|---|
| A thin csproj with shared settings in the layers | Repeating `LangVersion`, `Nullable` or package versions in a csproj |
| `FrameworkReference` to `Microsoft.AspNetCore.App` in a library | A `PackageReference` to the shared framework (NETSDK1080) |
| `RequiresAspNetWebAssets` `true` on a host over a Razor library | Debugging a 404 on the JavaScript runtime at run time |
| The WebAssembly package referenced directly in the host | Relying on a transitive reference for boot files |
| `TargetFramework` for one framework, a guarded list for several | `TargetFrameworks` with one entry |
| `BeforeTargets="BeforeBuild"` for a SPA build and a `node` check | `BeforeTargets="CoreCompile"` next to other targets |
| Sibling project folders | A project folder that holds another project |

Related failures: [pitfalls.md](pitfalls.md); choosing single or multi-targeting: [decision-guides.md](decision-guides.md).

## Sources

- https://learn.microsoft.com/en-us/dotnet/core/project-sdk/overview
- https://learn.microsoft.com/en-us/dotnet/core/project-sdk/msbuild-props
- https://learn.microsoft.com/en-us/aspnet/core/fundamentals/target-aspnetcore
- https://learn.microsoft.com/en-us/aspnet/core/razor-pages/ui-class
- https://learn.microsoft.com/en-us/dotnet/standard/frameworks
- https://learn.microsoft.com/en-us/nuget/create-packages/multiple-target-frameworks-project-file
- https://learn.microsoft.com/en-us/dotnet/core/tools/sdk-errors/
- https://learn.microsoft.com/en-us/visualstudio/msbuild/customize-by-directory

Verified against .NET SDK 10.0.401 (MSBuild) on 2026-12-02.
