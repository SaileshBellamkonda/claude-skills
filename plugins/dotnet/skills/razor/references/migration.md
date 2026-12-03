# Migrating Razor and Blazor apps

Step-by-step migrations: Blazor Server to a Blazor Web App, hosted Blazor WebAssembly to a Blazor Web App, per-page interactivity and static SSR, MVC views to Razor Pages, and Blazor upgrades from .NET 6, 7 or 8 to .NET 10.

Applies to: ASP.NET Core 6-10

## Contents

- [Steps every upgrade shares](#steps-every-upgrade-shares)
- [Convert a Blazor Server app to a Blazor Web App](#convert-a-blazor-server-app-to-a-blazor-web-app)
- [Convert a hosted Blazor WebAssembly app to a Blazor Web App](#convert-a-hosted-blazor-webassembly-app-to-a-blazor-web-app)
- [Adopt per-page interactivity and static SSR](#adopt-per-page-interactivity-and-static-ssr)
- [Move MVC views to Razor Pages](#move-mvc-views-to-razor-pages)
- [Upgrade Blazor from .NET 6, 7 or 8 to .NET 10](#upgrade-blazor-from-net-6-7-or-8-to-net-10)
- [Sources](#sources)

This skill never runs `dotnet build`, `dotnet test` or `dotnet publish`. Every "build and run" item in a checklist is for the
user or the `msbuild` skill. Obsolete APIs met on the way are in [deprecations.md](deprecations.md); render mode choice
is in [decision-guides.md](decision-guides.md).

## Steps every upgrade shares

Do these first for each hop (the pattern is identical from .NET 6 to .NET 10):

| Step | Change |
|---|---|
| SDK pin | `global.json` `sdk.version` to the installed SDK, for example `10.0.100` (only if the repository pins one) |
| Target framework | `<TargetFramework>net10.0</TargetFramework>` in every project, including `.Client`, `.Server` and shared libraries |
| Packages | Every `Microsoft.AspNetCore.*`, `Microsoft.Extensions.*`, `Microsoft.EntityFrameworkCore.*` and `System.Net.Http.Json` reference to `10.0.0` or later |

Update every project of a multi-project solution together. Follow the repository's convention for where package versions
live (for example central package management).

## Convert a Blazor Server app to a Blazor Web App

Blazor Server apps keep running unchanged on newer .NET versions ("supported without any code changes"), but new Blazor Web
App features (static SSR, streaming rendering, enhanced navigation, per-component render modes) are not available to them.
Convert when you want those features or to align with the current template. The steps below are the minimal conversion to
interactive Server rendering; they were published for .NET 7 to .NET 8 and still describe the shape of the result.

Stay on `_Host.cshtml` when the components live inside an existing Razor Pages or MVC app: that integration is still
documented for .NET 10 ([layouts-partials-view-components.md](pages-and-views/layouts-partials-view-components.md#razor-components-in-pages-and-views)).

### Steps

1. Update `global.json`, the target framework and package references (see above).
2. Move the contents of `App.razor` (the `Router`) into a new `Routes.razor` at the project root. Leave an empty `App.razor`.
3. Add shorthand render modes to `_Imports.razor`:

    ```razor
    @using static Microsoft.AspNetCore.Components.Web.RenderMode
    ```

4. Move the content of `Pages/_Host.cshtml` into the empty `App.razor` and convert it:

    | In `_Host.cshtml` | In `App.razor` |
    |---|---|
    | `@page "/"`, `@using ...Web`, `@namespace ...Pages`, `@addTagHelper *, ...Mvc.TagHelpers` | Remove; add `@inject IHostEnvironment Env` |
    | `<base href="~/" />` | `<base href="/" />` (use the app base path if it is not the root) |
    | `<component type="typeof(HeadOutlet)" render-mode="ServerPrerendered" />` | `<HeadOutlet @rendermode="InteractiveServer" />` |
    | `<component type="typeof(App)" render-mode="ServerPrerendered" />` | `<Routes @rendermode="InteractiveServer" />` |
    | `<environment include="Development">` and `Staging,Production` blocks | `@if (Env.IsDevelopment()) { <text>...</text> } else { <text>...</text> }` |
    | `<script src="_framework/blazor.server.js">` | `<script src="_framework/blazor.web.js">` |

5. Delete `Pages/_Host.cshtml`.
6. Update `Program.cs`:

    ```diff
    + using BlazorServerApp;                                   // the project's root namespace
    - builder.Services.AddServerSideBlazor();
    + builder.Services.AddRazorComponents()
    +     .AddInteractiveServerComponents();                   // AddRazorComponents also registers antiforgery services
    - app.UseRouting();
    + app.UseAntiforgery();                                    // after UseHttpsRedirection, UseAuthentication, UseAuthorization
    - app.MapBlazorHub();
    - app.MapFallbackToPage("/_Host");
    + app.MapRazorComponents<App>()
    +     .AddInteractiveServerRenderMode();
    ```

    If the app calls `UseRouting` explicitly, `UseAntiforgery` goes after it (and between `UseRouting` and `UseEndpoints`
    when both are present).
7. To keep a Blazor Server app's no-prerender behavior, use `new InteractiveServerRenderMode(prerender: false)` as the
   `@rendermode` value on **both** `HeadOutlet` and `Routes`.
8. Replace `<CascadingAuthenticationState>` around the router with `builder.Services.AddCascadingAuthenticationState();`.
9. Routable components in other assemblies (class libraries, `.Client`): add `AdditionalAssemblies` to the `Router` and
   `.AddAdditionalAssemblies(typeof(Marker).Assembly)` to `MapRazorComponents`.

Then reconcile the rest:

- Remove `[Parameter]` from properties that also have `[SupplyParameterFromQuery]` (no longer needed since `.NET 8`).
- Re-check circuit, hub and detailed-error options: configuration moved to the new builder and endpoint APIs.
- If the app sets a fallback authorization policy that requires authenticated users and the Blazor script request is
  challenged, see "Blazor Server script fallback policy authorization" in the .NET 7 to .NET 8 migration article.
- `.NET 9+`: `MapStaticAssets()` plus `@Assets["..."]` and `<ImportMap />`; `.NET 10`: `NotFoundPage`, `ReconnectModal`
  (see the upgrade section).

### Verification checklist

- [ ] No `_Host.cshtml`, `MapBlazorHub`, `MapFallbackToPage("/_Host")` or `AddServerSideBlazor` left (`grep`-able).
- [ ] `blazor.web.js` is the only Blazor script reference in `App.razor`.
- [ ] `HeadOutlet` and `Routes` carry the same `@rendermode`.
- [ ] `app.UseAntiforgery()` is after authentication and authorization middleware.
- [ ] Build and run (user or `msbuild` skill): home page loads, a button handler fires, a form posts, deep links and refresh work.
- [ ] Reconnect UI still appears when the circuit drops.

## Convert a hosted Blazor WebAssembly app to a Blazor Web App

The ASP.NET Core Hosted template option is gone from the templates (`.NET 8`). Existing hosted apps run without code changes;
this converts to Interactive WebAssembly rendering. Projects: `.Client` (components), `.Server` (host) and `.Shared`.

### Steps

1. Update all three projects (SDK, TFM, packages).
2. In the `.Client` project file add the two properties and remove the DevServer package:

    ```diff
    + <NoDefaultLaunchSettingsFile>true</NoDefaultLaunchSettingsFile>
    + <StaticWebAssetProjectMode>Default</StaticWebAssetProjectMode>
    - <PackageReference Include="Microsoft.AspNetCore.Components.WebAssembly.DevServer" ... />
    ```

3. Move `.Client/wwwroot/index.html` into a new `App.razor` at the **server** project root, then delete `index.html`.
   Rename `.Client/App.razor` to `Routes.razor` and set `AppAssembly="typeof(Program).Assembly"` on its `Router`.
4. In `.Client/_Imports.razor` add `@using static Microsoft.AspNetCore.Components.Web.RenderMode`; copy the `.Client`
   `_Imports.razor` into the server project.
5. Edit the server `App.razor`:
    - Replace `<title>...</title>` with `<HeadOutlet @rendermode="new InteractiveWebAssemblyRenderMode(prerender: false)" />`.
    - Point the scoped CSS link at the **server** assembly: `{ServerAssembly}.styles.css`.
    - Replace `<div id="app">...</div>` with `<Routes @rendermode="new InteractiveWebAssemblyRenderMode(prerender: false)" />`.
    - Replace `blazor.webassembly.js` with `blazor.web.js`.
6. In `.Client/Layout/MainLayout.razor` (and any other layout) add `<PageTitle>{default title}</PageTitle>`.
7. In `.Client/Program.cs` remove `builder.RootComponents.Add<App>("#app");` and `builder.RootComponents.Add<HeadOutlet>("head::after");`.
8. In `.Server/Program.cs`:

    ```diff
    + builder.Services.AddRazorComponents()
    +     .AddInteractiveWebAssemblyComponents();
    + app.UseAntiforgery();                                   // after UseHttpsRedirection and auth middleware
    - app.UseBlazorFrameworkFiles();
    - app.MapFallbackToFile("index.html");
    + app.MapRazorComponents<App>()
    +     .AddInteractiveWebAssemblyRenderMode()
    +     .AddAdditionalAssemblies(typeof(HostedBlazorApp.Client._Imports).Assembly);
    ```

9. Run the solution from the `.Server` project.

Follow-ups: prerendering is disabled in this minimal conversion (`prerender: false`). Enabling it means components must also
run on the server: register `HttpClient` and other client services on the server, or abstract them (see
[render-modes-and-hosting.md](components/render-modes-and-hosting.md#prerendering)). Authentication state moves with
`AddAuthenticationStateSerialization()` (server) and `AddAuthenticationStateDeserialization()` (client), `.NET 9+`
([security.md](components/security.md#webassembly-and-auto-authentication-state)). For lazy-loaded assemblies change `.dll` to `.wasm` (Webcil).

### Verification checklist

- [ ] No `UseBlazorFrameworkFiles`, `MapFallbackToFile("index.html")`, `index.html` or DevServer reference remains.
- [ ] Routable components are found: the client assembly is in `AddAdditionalAssemblies` and, if `Routes` is on the server, in `Router AdditionalAssemblies`.
- [ ] Build and run from the server project (user or `msbuild` skill): the WebAssembly bundle downloads and a click handler fires.
- [ ] Browser tab title and scoped styles still apply.
- [ ] Anything that used `HttpClient.BaseAddress` or `IWebAssemblyHostEnvironment` still resolves.

## Adopt per-page interactivity and static SSR

Goal: render most pages as static SSR (fast, no circuit or bundle) and make only the pages that need handlers interactive.

### Steps

1. Remove the global render mode: delete `@rendermode` from `<Routes>` and `<HeadOutlet>` in `App.razor`. The router is now static.
2. Put `@rendermode InteractiveServer` (or `InteractiveWebAssembly` or `InteractiveAuto`; those two must live in `.Client`) on every
   page or component that has `@onclick`, `@bind`, JS interop, timers or other live behavior. Children inherit; never nest a
   different interactive mode.
3. Keep layouts static (their `Body` is a `RenderFragment`). Replace layout-level `CascadingValue` state with root-level
   cascading values (`AddCascadingValue`).
4. Convert forms on static pages: unique `FormName`, `[SupplyParameterFromForm]` model initialized with `Model ??= new()`,
   `UseAntiforgery` in the pipeline ([forms-binding-validation.md](components/forms-binding-validation.md#static-ssr-forms)).
5. Slow data on static pages: `@attribute [StreamRendering]` (the `true` argument is optional from `.NET 9`) with loading
   placeholders ([render-modes-and-hosting.md](components/render-modes-and-hosting.md#streaming-rendering)).
6. Scripts on static pages: enhanced navigation does not re-run page scripts; use JS initializers or modules
   ([js-interop.md](components/js-interop.md#scripts-with-static-ssr-and-enhanced-navigation)).
7. Opposite case, a globally interactive app with a few request-bound pages (cookies, login redirects): keep global
   interactivity and mark those pages `@attribute [ExcludeFromInteractiveRouting]`; in `App.razor` pick the mode with
   `HttpContext.AcceptsInteractiveRouting()` (`.NET 9+`, [render-modes-and-hosting.md](components/render-modes-and-hosting.md#static-ssr-pages-in-an-interactive-app)).

### Verification checklist

- [ ] Every page with handlers declares a render mode (or inherits one); static pages contain no `@onclick`.
- [ ] No `@rendermode` on `App.razor` itself (unsupported); no interactive mode on a layout.
- [ ] Interactive components receive their parameters as serializable values (no `RenderFragment` from a static parent).
- [ ] Each static form has its own `FormName` and submits with a valid antiforgery token.
- [ ] Prerendering side effects are tolerated: loading code runs twice or is persisted ([state-and-persistence.md](components/state-and-persistence.md#persistent-component-state-across-prerender)).

## Move MVC views to Razor Pages

Razor Pages is built on the MVC stack, so both can live in one app and be migrated one area at a time
([pages-fundamentals.md](pages-and-views/pages-fundamentals.md#razor-pages-vs-mvc)).

| Worth moving | Not worth moving |
|---|---|
| Page-focused UI where each URL maps to one view and one form (CRUD, account pages, admin screens) | Controllers shared by many views or by API consumers; content negotiation |
| Per-page logic that is scattered across controller, view model and view | Large, tested MVC apps with stable routing and filters |
| New work in an app that is otherwise MVC | Apps already moving to Blazor Web App (skip the intermediate step) |

| MVC | Razor Pages |
|---|---|
| `Controllers/OrdersController.Index()` plus `Views/Orders/Index.cshtml` | `Pages/Orders/Index.cshtml` (starts with `@page`) plus `Index.cshtml.cs` (`OnGet`/`OnGetAsync`) |
| `[HttpPost] Create(OrderInput input)` | `OnPostAsync()` with `[BindProperty] public OrderInput Input { get; set; }` |
| `return View(model)` | Properties on the `PageModel`; `return Page();` |
| `RedirectToAction("Index")` | `RedirectToPage("Index")` (post-redirect-get) |
| `asp-controller` and `asp-action` | `asp-page` and `asp-page-handler` (handler name without `On{Verb}` and `Async`) |
| `[Route("orders/{id}")]` | `@page "{id:int}"` (route is relative to the file location) |
| `[ValidateAntiForgeryToken]` per action | Automatic for POST in Razor Pages |
| Action filters | Page filters (`IPageFilter`, `IAsyncPageFilter`): apply to the page, not a handler method |
| `Views/Shared/_Layout.cshtml`, `_ViewStart.cshtml`, `_ViewImports.cshtml` | Place them at `Pages/` root; partial lookup also searches the other folder's `Shared` |
| `Url.Action(...)` | `Url.Page(...)` |

### Steps

1. Enable both: `builder.Services.AddRazorPages();` next to `AddControllersWithViews()`, and `app.MapRazorPages();` next to `MapControllerRoute`. In `.NET 9+` chain `.WithStaticAssets()` on both.
2. Create the `Pages` folder with `_ViewImports.cshtml` (including `@addTagHelper`), `_ViewStart.cshtml` and, if needed, a copy or shared reference of the layout.
3. Convert one controller at a time: create the page and model, move the action body into the handler, replace `ViewBag` with properties, bind input with `[BindProperty]` (an input model, never the entity).
4. Fix links (`asp-page`), redirects (`RedirectToPage`) and tests; delete the controller action and view when its page works.
5. Remove routes that now collide: a controller route and a page route for the same URL are ambiguous.

### Verification checklist

- [ ] Each migrated URL resolves to exactly one endpoint (no ambiguous route errors).
- [ ] POST pages redirect on success and return `Page()` on validation failure.
- [ ] No `[BindProperty]` on a type with properties a client must not set.
- [ ] Partials still resolve (`<partial name="...">`), layouts render, section names match the layout.
- [ ] Build and run (user or `msbuild` skill); integration tests post with antiforgery tokens ([testing-recipes.md](testing-recipes.md)).

## Upgrade Blazor from .NET 6, 7 or 8 to .NET 10

Apply the shared steps, then each hop's notes in order. Items marked "optional" adopt a new default but are not required.

| Hop | Required or notable changes | Action |
|---|---|---|
| 6 to 7 | `IJSUnmarshalledRuntime` obsolete; `SignOutSessionStateManager` obsolete and WebAssembly login redirects use navigation history state instead of `?returnUrl=`; `wasm-tools-net6` workload for .NET 6 projects built with the .NET 7 SDK | Replace unmarshalled interop with `[JSImport]` and `[JSExport]`; use `NavigateToLogin` and `NavigateToLogout`; optional: `@bind:get` and `@bind:set` |
| 7 to 8 | Blazor Web App introduced (Blazor Server and WebAssembly apps keep running); `CascadingAuthenticationState` component to `AddCascadingAuthenticationState`; `[Parameter]` not needed with `[SupplyParameterFromQuery]`; WebAssembly assemblies packaged as Webcil (`.wasm`), multipart bundling unsupported; `BlazorEnableCompression` renamed `CompressionEnabled`; cascading values in layouts do not reach interactive components | Convert to a Web App (sections above) or only apply these items; check lazy-load lists and compression property |
| 8 to 9 | Optional: `UseStaticFiles` to `MapStaticAssets` with `.WithStaticAssets()` (MVC and Razor Pages), `@Assets["..."]` in Blazor (not for `blazor.*.js`) and `<ImportMap />` in `<head>`; optional: `AddAuthenticationStateSerialization`/`Deserialization` replaces the custom persisting provider pair; `[StreamRendering(true)]` argument optional | Adopt for fingerprinting and precompression |
| 9 to 10 | Standalone WebAssembly environment via `<WasmApplicationEnvironmentName>`; `blazor.boot.json` inlined; `BlazorCacheBootResources` removed; `[PersistentState]` declarative persistence; `<BlazorDisableThrowNavigationException>` interplay with `IdentityRedirectManager` (remove the `InvalidOperationException` and the `[DoesNotReturn]` attributes if you opt in); Razor runtime compilation, `WebHostBuilder`, `IActionContextAccessor` obsolete | Follow the rows below and [deprecations.md](deprecations.md) |

### .NET 10 changes that can break a working .NET 8 or 9 app

| Change | Effect | Fix |
|---|---|---|
| `NavLinkMatch.All` ignores query string and fragment | Active styling differs | Override `ShouldMatch` in a `NavLink` subclass, or set `Microsoft.AspNetCore.Components.Routing.NavLink.EnableMatchAllForQueryStringAndFragment` to `true` |
| `<NotFound>` fragment not supported | Not-found content disappears | `NotFoundPage="typeof(Pages.NotFound)"` plus a routable `NotFound.razor` |
| `NavigateTo` no longer scrolls to top when only the query string or fragment of the current page changes | UX change | Scroll explicitly |
| WebAssembly `HttpClient` streams responses by default | `ReadAsStreamAsync` returns a `BrowserHttpReadStream` that has no synchronous reads | `<WasmEnableStreamingResponse>false</WasmEnableStreamingResponse>` or `SetBrowserResponseStreamingEnabled(false)` per request |
| Cookie auth returns 401 and 403 for known API endpoints | No login redirect for API calls | Override `OnRedirectToLogin` and `OnRedirectToAccessDenied` |
| Blazor script included only when the project has a `.razor` file | Script missing in apps without components | `<RequiresAspNetWebAssets>true</RequiresAspNetWebAssets>` |
| `AddRazorRuntimeCompilation`, `WebHostBuilder`, `IWebHost`, `IActionContextAccessor` | Warnings `ASPDEPR003`, `ASPDEPR004`, `ASPDEPR008`, `ASPDEPR006` | Replacements in [deprecations.md](deprecations.md#obsolete-with-a-diagnostic-id) |

Optional .NET 10 adoptions: `[PersistentState]` and circuit state persistence ([state-and-persistence.md](components/state-and-persistence.md#circuit-state-persistence-and-pauseresume)),
`ReconnectModal`, `ResourcePreloader`, `AddValidation()` ([forms-binding-validation.md](components/forms-binding-validation.md#net-10-validation-system)),
and removing a hand-written `public partial class Program` used for integration tests.

### Verification checklist

- [ ] Build output has no `ASPDEPR*` warnings that were not intentionally suppressed.
- [ ] Standalone WebAssembly: environment name comes from the project file property, not `launchSettings.json` or a header.
- [ ] Active `NavLink` styling, not-found pages, and API 401 and 403 behavior were exercised.
- [ ] HTTP caching problems after the upgrade were checked (stale boot files or assets; see the Blazor HTTP caching guidance).
- [ ] Target framework is `net10.0` in every project; no package pinned to an older major.

## Sources

- [Migrate from ASP.NET Core in .NET 9 to .NET 10](https://learn.microsoft.com/en-us/aspnet/core/migration/90-to-100?view=aspnetcore-10.0)
- [Migrate from ASP.NET Core in .NET 8 to .NET 9](https://learn.microsoft.com/en-us/previous-versions/aspnet/core/migration/80-to-90?view=aspnetcore-9.0)
- [Migrate from ASP.NET Core in .NET 7 to .NET 8](https://learn.microsoft.com/en-us/previous-versions/aspnet/core/migration/70-to-80?view=aspnetcore-9.0)
- [Migrate from ASP.NET Core in .NET 6 to .NET 7](https://learn.microsoft.com/en-us/previous-versions/aspnet/core/migration/60-to-70?view=aspnetcore-9.0)
- [Breaking changes in ASP.NET Core 10](https://learn.microsoft.com/en-us/aspnet/core/breaking-changes/10/overview?view=aspnetcore-10.0)
- [What's new in ASP.NET Core 10](https://learn.microsoft.com/en-us/aspnet/core/release-notes/aspnetcore-10.0?view=aspnetcore-10.0)
- [What's new in ASP.NET Core 8](https://learn.microsoft.com/en-us/aspnet/core/release-notes/aspnetcore-8.0?view=aspnetcore-8.0)
- [ASP.NET Core Blazor render modes](https://learn.microsoft.com/en-us/aspnet/core/blazor/components/render-modes?view=aspnetcore-10.0)
- [Integrate ASP.NET Core Razor components with MVC or Razor Pages](https://learn.microsoft.com/en-us/aspnet/core/blazor/components/integration?view=aspnetcore-10.0)
- [Tooling for ASP.NET Core Blazor](https://learn.microsoft.com/en-us/aspnet/core/blazor/tooling?view=aspnetcore-10.0)
- [ASP.NET Core Blazor routing](https://learn.microsoft.com/en-us/aspnet/core/blazor/fundamentals/routing?view=aspnetcore-10.0)
- [Choose an ASP.NET Core UI](https://learn.microsoft.com/en-us/aspnet/core/tutorials/choose-web-ui?view=aspnetcore-10.0)
- [Razor file compilation in ASP.NET Core](https://learn.microsoft.com/en-us/aspnet/core/mvc/views/view-compilation?view=aspnetcore-10.0)

Verified against ASP.NET Core 10.0 documentation (.NET SDK 10.0.100) on 2026-12-02.
