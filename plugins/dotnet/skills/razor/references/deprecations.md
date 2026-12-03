# Obsolete, removed and legacy Razor and Blazor patterns

Everything obsolete, removed or legacy-not-recommended for Razor, Razor Pages, MVC views and Blazor through .NET 10 that must not be generated for new code.

Applies to: ASP.NET Core 6-10

## Contents

- [Status vocabulary](#status-vocabulary)
- [Obsolete with a diagnostic id](#obsolete-with-a-diagnostic-id)
- [Removed](#removed)
- [Legacy and not recommended](#legacy-and-not-recommended)
- [Behavior changes that invalidate old code](#behavior-changes-that-invalidate-old-code)
- [Renamed settings and replaced scripts](#renamed-settings-and-replaced-scripts)
- [Out-of-support target frameworks](#out-of-support-target-frameworks)
- [Generation rules](#generation-rules)
- [Sources](#sources)

## Status vocabulary

| Status | Meaning |
|---|---|
| **obsolete (ID)** | Marked `[Obsolete]` or a compiler warning with a diagnostic id; still compiles; slated for removal |
| **removed** | No longer shipped, or no longer a supported option in templates and APIs |
| **legacy** | Still supported, not marked obsolete, but not what new code should use; the replacement is the default for new work |

Migration steps for the larger moves are in [migration.md](migration.md); choosing the replacement is in
[decision-guides.md](decision-guides.md).

## Obsolete with a diagnostic id

All rows below are `.NET 10` (introduced during the .NET 10 previews and release candidate), so a `net10.0` project produces the warning.

| API or pattern | Status | Since | Replacement |
|---|---|---|---|
| Razor runtime compilation: `AddRazorRuntimeCompilation` (both the MVC and MVC-core builder extensions), `MvcRazorRuntimeCompilationOptions`, `FileProviderRazorProjectItem`, `AssemblyPartExtensions`, and the `Microsoft.AspNetCore.Mvc.Razor.RuntimeCompilation` package that provides them | obsolete (`ASPDEPR003`) | .NET 10 | Build-time compilation (the default) in production; Hot Reload (`dotnet watch`) in development. Runtime compilation also disables Hot Reload, never applied to Razor components, and does not support global or implicit usings |
| `WebHostBuilder` | obsolete (`ASPDEPR004`) | .NET 10 | `WebApplication.CreateBuilder` (preferred) or `HostBuilder` with `ConfigureWebHost` |
| `IWebHost` and `WebHost` | obsolete (`ASPDEPR008`) | .NET 10 | `WebApplication` or `IHost` |
| `IActionContextAccessor`, `ActionContextAccessor` (MVC) | obsolete (`ASPDEPR006`) | .NET 10 | Inject `IHttpContextAccessor` and read `HttpContext.GetEndpoint()` metadata (for example `ActionDescriptor`) |

Same .NET 10 batch, not Razor-specific, listed so the ids are recognized in a build log:

| API or pattern | Status | Replacement |
|---|---|---|
| `WithOpenApi` extension methods (`ASPDEPR002`) | obsolete | `AddOpenApiOperationTransformer` (or the document tool's operation filter) |
| `Microsoft.AspNetCore.HttpOverrides.IPNetwork`, `ForwardedHeadersOptions.KnownNetworks` (`ASPDEPR005`) | obsolete | `System.Net.IPNetwork`, `KnownIPNetworks` |
| `IncludeOpenAPIAnalyzers` MSBuild property and MVC API analyzers (`ASPDEPR007`) | deprecated (warning when `true`) | `TypedResults`; remove the property |

## Removed

| Pattern | Status | Since | Replacement |
|---|---|---|---|
| ASP.NET Core Hosted option of the Blazor WebAssembly template (client, server and shared projects, `index.html` served by `UseBlazorFrameworkFiles` and `MapFallbackToFile("index.html")`) | removed from templates | .NET 8 | Blazor Web App with Interactive WebAssembly or Auto (`.Client` project), or standalone Blazor WebAssembly on a static host. Existing hosted apps still run; convert with [migration.md](migration.md) |
| Blazor Server project template (`_Host.cshtml`, `AddServerSideBlazor`, `MapBlazorHub`, `MapFallbackToPage("/_Host")`) | template removed; the pattern itself is legacy | .NET 8 | Blazor Web App template (`blazor`) with interactive Server rendering |
| Multipart bundling of WebAssembly assemblies (`Microsoft.AspNetCore.Components.WebAssembly.MultipartBundle`) | not supported | .NET 8 | Webcil packaging (default; `.wasm` file extension). Lazy-load code that referenced `.dll` must use `.wasm` |
| `BlazorCacheBootResources` MSBuild property | removed | .NET 10 | Delete it; boot resources are fingerprinted |
| `blazor.boot.json` as a separate file | inlined into `dotnet.js` | .NET 10 | No documented replacement for code that fetched the file |
| `Blazor-Environment` response header and `launchSettings.json` as the environment source for **standalone** WebAssembly | no longer used | .NET 10 | `<WasmApplicationEnvironmentName>Staging</WasmApplicationEnvironmentName>` |
| `<NotFound>` render fragment on `Router` | not supported in Blazor Web Apps (the legacy `_Host`-based integration docs for Razor Pages and MVC still show it) | .NET 10 | `NotFoundPage="typeof(Pages.NotFound)"` and `NavigationManager.NotFound()` |
| Open Iconic icon font in Blazor templates | dropped from templates | .NET 8 | Template-supplied icons; add your own icon set |

## Legacy and not recommended

Supported and not obsolete, but never the right choice for new code.

### Hosting and startup

| API or pattern | Status | Since | Replacement |
|---|---|---|---|
| Standalone Blazor Server startup: `_Host.cshtml` + `AddServerSideBlazor()` + `MapBlazorHub()` | legacy for new standalone apps; **still the supported integration path** for adding components to an existing Razor Pages or MVC app, which `.NET 10` documentation still describes | .NET 8 | `AddRazorComponents().AddInteractiveServerComponents()` and `MapRazorComponents<App>().AddInteractiveServerRenderMode()`. Blazor Server apps updated in place run, but new Blazor Web App features are not available to them |
| `<component type="typeof(App)" render-mode="ServerPrerendered" />` as the app root, with `Microsoft.AspNetCore.Mvc.Rendering.RenderMode` | legacy in Blazor apps; supported in Razor Pages and MVC | .NET 8 | A root `App` component rendering `<HeadOutlet @rendermode="InteractiveServer" />` and `<Routes @rendermode="InteractiveServer" />`. The `Microsoft.AspNetCore.Components.Web.RenderMode` static class (`InteractiveServer`, ...) belongs to `@rendermode`; the MVC `RenderMode` enum belongs to the tag helper and `Html.RenderComponentAsync` |
| `<persist-component-state />` tag helper in a Blazor Web App | not needed there; required only for components embedded in Razor Pages or MVC | .NET 8 | Registered prerender state persists automatically; `[PersistentState]` (`.NET 10`) |
| `Startup` class, `UseStartup<T>()`, `ConfigureServices` and `Configure` on a web app | legacy (analyzers `ASP0008` to `ASP0013` flag mixing them with `WebApplicationBuilder`) | .NET 6 | Minimal hosting: `WebApplication.CreateBuilder(args)` in `Program.cs` |
| `app.UseMvc()` with endpoint routing | unsupported combination (analyzer `MVC1005`) | .NET 3.0 | `AddControllersWithViews`/`AddRazorPages` plus `MapControllerRoute`/`MapRazorPages` |
| `app.UseStaticFiles()` alone for Razor Pages, MVC and Blazor | legacy | .NET 9 | `app.MapStaticAssets()` plus `.WithStaticAssets()` on `MapRazorPages` or `MapControllerRoute`; `@Assets["..."]` and `<ImportMap />` in Blazor |
| `public partial class Program { }` added by hand for `WebApplicationFactory` | unnecessary (analyzer `ASP0027`) | .NET 10 | Delete it; the SDK generates it |

### Blazor WebAssembly client and hosting pieces

| API or pattern | Status | Since | Replacement |
|---|---|---|---|
| `builder.RootComponents.Add<App>("#app")` and `builder.RootComponents.Add<HeadOutlet>("head::after")` in the `.Client` project of a Web App | legacy there (still correct for **standalone** WebAssembly) | .NET 8 | Root components are rendered by the server's `App` component |
| `.Client/wwwroot/index.html` and `Microsoft.AspNetCore.Components.WebAssembly.DevServer` in a Web App client | legacy there (still correct for standalone) | .NET 8 | `App.razor` on the server project; remove the DevServer package |
| `app.UseBlazorFrameworkFiles()` and `app.MapFallbackToFile("index.html")` | legacy hosted-WebAssembly hosting | .NET 8 | `MapRazorComponents<App>().AddInteractiveWebAssemblyRenderMode().AddAdditionalAssemblies(...)`. The `Microsoft.AspNetCore.Components.WebAssembly.Server` package is still used by Web App server projects (for example authentication-state serialization) |
| `<BlazorEnableCompression>` MSBuild property (apps targeting .NET 7 or earlier but built with the .NET 8 SDK) | renamed | .NET 8 SDK | `<CompressionEnabled>false</CompressionEnabled>` |
| Custom `PersistingAuthenticationStateProvider` and `PersistentAuthenticationStateProvider` pair | legacy | .NET 9 | `AddAuthenticationStateSerialization()` on the server and `AddAuthenticationStateDeserialization()` on the client |

### Components and APIs

| API or pattern | Status | Since | Replacement |
|---|---|---|---|
| `<CascadingAuthenticationState>` wrapped around the router | legacy ("in .NET 8 or later, don't use the component") | .NET 8 | `builder.Services.AddCascadingAuthenticationState();` |
| `IJSUnmarshalledRuntime` (unmarshalled JS interop) | obsolete | .NET 7 | `[JSImport]` and `[JSExport]` ([js-interop.md](components/js-interop.md#jsimport-and-jsexport)) |
| `SignOutSessionStateManager` and the `?returnUrl=` login redirect in WebAssembly authentication | obsolete (redirects now use navigation history state) | .NET 7 | `Navigation.NavigateToLogin(...)` and `Navigation.NavigateToLogout(...)` |
| `[Parameter]` together with `[SupplyParameterFromQuery]` | redundant | .NET 8 | `[SupplyParameterFromQuery]` alone |
| `@attribute [StreamRendering(true)]` | redundant argument | .NET 9 | `@attribute [StreamRendering]` |
| `<input value="@x" @onchange="...">` for two-way binding | legacy (desynchronization) | .NET 7 | `@bind:get` and `@bind:set` |
| Manual `PersistentComponentState` `RegisterOnPersisting` and `TryTakeFromJson` for plain properties | still supported, verbose | .NET 10 | `[PersistentState]` on public properties |
| `CascadingValue` in a layout to feed interactive components | does not cross render-mode boundaries | .NET 8 | Root-level cascading values (`AddCascadingValue`) or an interactive `Routes` |
| `Html.Raw(userText)`, `new MarkupString(userText)` | not obsolete, unsafe | all | Razor's automatic encoding; sanitize first if raw HTML is unavoidable |
| `ProtectedLocalStorage` and `ProtectedSessionStorage` | **not** deprecated; Server-only (needs Data Protection) | all | Use it only with interactive Server; not for WebAssembly |

### Razor Pages and MVC views

| API or pattern | Status | Since | Replacement |
|---|---|---|---|
| `Html.Partial(...)` and `Html.RenderPartial(...)` (sync) | legacy, deadlock risk, analyzer `MVC1000`, "targeted for removal in a future release" | all | `<partial name="..." />` or `await Html.PartialAsync(...)` / `Html.RenderPartialAsync` |
| Calling `Html.Partial` for logic-heavy markup | legacy | all | A view component |

## Behavior changes that invalidate old code

| Area | Old code | `.NET 10` behavior | Fix |
|---|---|---|---|
| `NavLink` | `NavLinkMatch.All` compared the query string and fragment | Ignores both. Opt back in with the `Microsoft.AspNetCore.Components.Routing.NavLink.EnableMatchAllForQueryStringAndFragment` AppContext switch, or override `ShouldMatch` in a `NavLink` subclass | Update active-link expectations |
| `NavigationManager.NavigateTo` | Same-page navigation scrolled to the top | No longer scrolls to the top | Scroll explicitly if needed |
| `NavigateTo` in static SSR | Always threw `NavigationException` | Set `<BlazorDisableThrowNavigationException>true</BlazorDisableThrowNavigationException>` to stop throwing (the Blazor Web App template sets it); remove `[DoesNotReturn]`/throw after `RedirectTo` helpers when you opt in | Review code after `NavigateTo` |
| Not found | `<NotFound>` fragment | `NotFoundPage` parameter, `NavigationManager.NotFound()` and `OnNotFound`; precedence: `NotFoundEventArgs.Path`, `NotFoundPage`, status-code re-execution | Add `NotFound.razor` (now in the template) |
| WebAssembly `HttpClient` | `ReadAsStreamAsync` returned a `MemoryStream` | Response streaming on by default (`BrowserHttpReadStream`); opt out with `<WasmEnableStreamingResponse>false</WasmEnableStreamingResponse>` | Do not seek or assume a `MemoryStream` |
| Cookie authentication | Redirected unauthenticated API calls to login | Known API endpoints now return 401 and 403 (behavioral change) | Override `OnRedirectToLogin` and `OnRedirectToAccessDenied` to restore redirects |
| Blazor script inclusion | Script reference assumed to always resolve | The framework includes `blazor.web.js` or `blazor.server.js` if the project has at least one `.razor` file; add `<RequiresAspNetWebAssets>true</RequiresAspNetWebAssets>` otherwise | Needed for apps that need the script but contain no component file |
| Blazor script delivery | Hard-coded script URL assumptions | Served as a static web asset with automatic compression and fingerprinting | Reference it as the project template does |

## Renamed settings and replaced scripts

| Old | New | Where |
|---|---|---|
| `blazor.server.js` | `blazor.web.js` | Blazor Web Apps. Keep `blazor.server.js` only when components are hosted in an existing Razor Pages or MVC app |
| `blazor.webassembly.js` | `blazor.web.js` | Web App client scenarios (the script tag moves to the server `App` component). Standalone WebAssembly keeps `blazor.webassembly.js` |
| `<base href="~/" />` | `<base href="/" />` | In `App.razor` (substitute the app base path if it is not the root) |
| `<component type="typeof(HeadOutlet)" render-mode="ServerPrerendered" />` | `<HeadOutlet @rendermode="InteractiveServer" />` | `App.razor` |
| `<environment include="Development">` | `@if (Env.IsDevelopment())` with `@inject IHostEnvironment Env` | `.razor` files |
| `app.UseRouting()` plus `MapFallbackToPage("/_Host")` | `MapRazorComponents<App>()`; no explicit routing needed | Program.cs of a converted Blazor Server app |
| `BlazorEnableCompression` | `CompressionEnabled` | `.NET 8` SDK building older targets |
| `.dll` in lazy-load lists | `.wasm` | `.NET 8` (Webcil) |

## Out-of-support target frameworks

Dates from the .NET support policy; as of 2026-11-10 only .NET 10 (LTS, supported until 2028-11-14) from this list is supported.

| Target framework | Release type | End of support | Status on 2026-11-10 |
|---|---|---|---|
| `net5.0` | STS | 2022-05-10 | out of support |
| `net6.0` | LTS | 2024-11-12 | out of support |
| `net7.0` | STS | 2024-05-14 | out of support |
| `net8.0` | LTS | 2026-11-10 | out of support (ended that day) |
| `net9.0` | STS | 2026-11-10 | out of support (ended that day) |
| `net10.0` | LTS | 2028-11-14 | supported |

Never scaffold a new Razor or Blazor project on a framework other than `net10.0`; when asked to maintain an older project,
keep its TFM, avoid APIs above it (tag features with [versions.md](syntax/versions.md)) and suggest the upgrade path in
[migration.md](migration.md#upgrade-blazor-from-net-6-7-or-8-to-net-10).

## Generation rules

- New interactive app: Blazor Web App, never `_Host.cshtml` or the hosted WebAssembly layout.
- New Razor Pages or MVC code: build-time Razor compilation only, no `AddRazorRuntimeCompilation`, no `Html.Partial`.
- New hosting code: `WebApplication.CreateBuilder`; no `WebHostBuilder`, `Startup` or `IWebHost`.
- New Blazor code: `AddCascadingAuthenticationState`, `[PersistentState]` (`.NET 10`), `NotFoundPage`, `@bind:get`/`:set`,
  `MapStaticAssets` with `@Assets[...]`.
- Keep legacy only when the existing project already uses it and the task is not a migration; say so rather than copying it.

## Sources

- [Breaking changes in ASP.NET Core 10](https://learn.microsoft.com/en-us/aspnet/core/breaking-changes/10/overview?view=aspnetcore-10.0)
- [Razor runtime compilation is obsolete](https://learn.microsoft.com/en-us/aspnet/core/breaking-changes/10/razor-runtime-compilation-obsolete?view=aspnetcore-10.0)
- [IActionContextAccessor and ActionContextAccessor are obsolete](https://learn.microsoft.com/en-us/aspnet/core/breaking-changes/10/iactioncontextaccessor-obsolete?view=aspnetcore-10.0)
- [WebHostBuilder, IWebHost, and WebHost are obsolete](https://learn.microsoft.com/en-us/aspnet/core/breaking-changes/10/webhostbuilder-deprecated?view=aspnetcore-10.0)
- [Deprecation of WithOpenApi extension method](https://learn.microsoft.com/en-us/aspnet/core/breaking-changes/10/withopenapi-deprecated?view=aspnetcore-10.0)
- [IPNetwork and ForwardedHeadersOptions.KnownNetworks are obsolete](https://learn.microsoft.com/en-us/aspnet/core/breaking-changes/10/ipnetwork-knownnetworks-obsolete?view=aspnetcore-10.0)
- [IncludeOpenAPIAnalyzers property and MVC API analyzers are deprecated](https://learn.microsoft.com/en-us/aspnet/core/breaking-changes/10/openapi-analyzers-deprecated?view=aspnetcore-10.0)
- [What's new in ASP.NET Core 10](https://learn.microsoft.com/en-us/aspnet/core/release-notes/aspnetcore-10.0?view=aspnetcore-10.0)
- [What's new in ASP.NET Core 8](https://learn.microsoft.com/en-us/aspnet/core/release-notes/aspnetcore-8.0?view=aspnetcore-8.0)
- [Migrate from ASP.NET Core in .NET 7 to .NET 8](https://learn.microsoft.com/en-us/previous-versions/aspnet/core/migration/70-to-80?view=aspnetcore-9.0)
- [Migrate from ASP.NET Core in .NET 8 to .NET 9](https://learn.microsoft.com/en-us/previous-versions/aspnet/core/migration/80-to-90?view=aspnetcore-9.0)
- [Razor file compilation in ASP.NET Core](https://learn.microsoft.com/en-us/aspnet/core/mvc/views/view-compilation?view=aspnetcore-10.0)
- [Partial views in ASP.NET Core](https://learn.microsoft.com/en-us/aspnet/core/mvc/views/partial?view=aspnetcore-10.0)
- [Integrate ASP.NET Core Razor components with MVC or Razor Pages](https://learn.microsoft.com/en-us/aspnet/core/blazor/components/integration?view=aspnetcore-10.0)
- [Tooling for ASP.NET Core Blazor](https://learn.microsoft.com/en-us/aspnet/core/blazor/tooling?view=aspnetcore-10.0)
- [Diagnostic code analysis in ASP.NET Core apps](https://learn.microsoft.com/en-us/aspnet/core/diagnostics/code-analysis?view=aspnetcore-10.0)
- [.NET and .NET Core support policy](https://dotnet.microsoft.com/en-us/platform/support/policy/dotnet-core)

Verified against ASP.NET Core 10.0 documentation (.NET SDK 10.0.100) on 2026-12-02.
