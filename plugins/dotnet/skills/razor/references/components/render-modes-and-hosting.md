# Render Modes and Hosting

Blazor Web App setup, the four render modes, applying `@rendermode`, prerendering, mode boundaries, streaming rendering,
enhanced navigation and the other hosting models.
Applies to: .NET 8–10 (Blazor Web App); standalone WebAssembly and Hybrid noted where they differ.

## Contents

- [Hosting models at a glance](#hosting-models-at-a-glance)
- [Blazor Web App setup](#blazor-web-app-setup)
- [Render modes](#render-modes)
- [Applying a render mode](#applying-a-render-mode)
- [Prerendering](#prerendering)
- [Render mode boundaries](#render-mode-boundaries)
- [Static SSR pages in an interactive app](#static-ssr-pages-in-an-interactive-app)
- [Streaming rendering](#streaming-rendering)
- [Enhanced navigation and form handling](#enhanced-navigation-and-form-handling)
- [Interactive Server options](#interactive-server-options)
- [Standalone Blazor WebAssembly](#standalone-blazor-webassembly)
- [Blazor Hybrid](#blazor-hybrid)
- [What changed in .NET 9 and .NET 10](#what-changed-in-net-9-and-net-10)
- [Sources](#sources)

## Hosting models at a glance

| Model | Runs | Pick when |
|---|---|---|
| Blazor Web App, static SSR | server, per request, no interactivity | content pages, forms, SEO, lowest cost |
| Blazor Web App, `InteractiveServer` | server, UI diffs over a SignalR circuit | fast start, secure server-side code, low latency to server |
| Blazor Web App, `InteractiveWebAssembly` | browser, .NET runtime downloaded | offline-capable, no per-user server memory |
| Blazor Web App, `InteractiveAuto` | server first, WebAssembly on later visits | fast first load plus client scale |
| Standalone Blazor WebAssembly | browser only, static hosting | SPA against separate API, no ASP.NET Core host |
| Blazor Hybrid (MAUI, WPF, WinForms) | native app, `BlazorWebView` | share UI with web in a native shell |

`Blazor Server` (the pre-.NET 8 project type) is now the `InteractiveServer` mode of a Blazor Web App.

## Blazor Web App setup

`.NET 8+`. Server project `Program.cs`:

```csharp
WebApplicationBuilder builder = WebApplication.CreateBuilder(args);

builder.Services.AddRazorComponents()
    .AddInteractiveServerComponents()
    .AddInteractiveWebAssemblyComponents();

WebApplication app = builder.Build();

app.UseHttpsRedirection();
app.UseAntiforgery();
app.MapStaticAssets();

app.MapRazorComponents<App>()
    .AddInteractiveServerRenderMode()
    .AddInteractiveWebAssemblyRenderMode()
    .AddAdditionalAssemblies(typeof(Client._Imports).Assembly);

app.Run();
```

| Call | Effect |
|---|---|
| `AddRazorComponents()` | Razor component services (static SSR) |
| `AddInteractiveServerComponents()` | circuit services for `InteractiveServer` |
| `AddInteractiveWebAssemblyComponents()` | services to serve WebAssembly components |
| `MapRazorComponents<App>()` | discovers components, `App` is the root component |
| `AddInteractiveServerRenderMode()` / `AddInteractiveWebAssemblyRenderMode()` | map the endpoints for each mode |
| `AddAdditionalAssemblies(...)` | make routable components of another assembly (usually the `.Client` project) routable |

- Register only what you use: server-only app needs only the Server calls; omit WebAssembly calls and the `.Client`
  project.
- `app.UseAntiforgery()` is required for forms; place it after authentication and authorization and before the
  endpoint mapping.
- `.Client` project (`Microsoft.NET.Sdk.BlazorWebAssembly`) holds components that run in WebAssembly. Its `Program.cs`
  calls `WebAssemblyHostBuilder.CreateDefault(args)` and `RunAsync()`; add services there too
  (see [state-and-persistence.md](state-and-persistence.md) for service lifetimes).
- A component under the server project never runs in WebAssembly; a component under `.Client` can run in both.
- Services injected by components that prerender on the server must be registered on the server **and** in `.Client`.
  Abstract the data access behind an interface with a server and a client implementation.
- Put that interface, and any type both halves share (endpoint paths, option keys), in `.Client` (which the server
  already references) or, when other projects need them too, in a separate shared library both reference.
- Nothing `.Client` reaches may take the ASP.NET Core shared framework: no `FrameworkReference` to
  `Microsoft.AspNetCore.App`, no `Microsoft.NET.Sdk.Web`, and no package or project reference that brings it, directly or
  transitively. Server-only code (authentication handlers, proxies, data access) lives in a server library.
- Root component `App.razor` cannot itself be interactive. Place the mode on `Routes` and `HeadOutlet` for global
  interactivity.

## Render modes

| Mode | `@rendermode` value | Location | Interactive | Notes |
|---|---|---|---|---|
| Static SSR | (none, the default) | server | no | event handlers never fire, `@bind` does not work |
| Interactive Server | `InteractiveServer` | server | yes | circuit per user, scoped services live per circuit |
| Interactive WebAssembly | `InteractiveWebAssembly` | client | yes | component must live in the `.Client` project |
| Interactive Auto | `InteractiveAuto` | server then client | yes | first visit runs on server while the bundle downloads; later visits run on client; the component keeps its mode while on the page |

- Auto picks once per component when it first appears and prefers the mode already used by other components on the
  page, so no second runtime that cannot share state is started.
- Auto and WebAssembly components must work on both sides: no server-only types, no direct database or file access.
- The static `using static Microsoft.AspNetCore.Components.Web.RenderMode;` in `_Imports.razor` (template default) gives
  the short `InteractiveServer` spelling; without it write `RenderMode.InteractiveServer`.

## Applying a render mode

`@rendermode` is a directive (component definition, needs a static instance) and a directive attribute (component
instance, accepts any instance). Details: [directives](../syntax/directives-and-directive-attributes.md).

On a component instance (directive attribute):

```razor
<Chart @rendermode="InteractiveServer" Data="_points" />
```

On a component definition, for a routable page or a component pinned to a mode (directive):

```razor
@page "/orders"
@rendermode InteractiveServer
```

For the whole app, in `App.razor`:

```razor
<HeadOutlet @rendermode="InteractiveServer" />
<Routes @rendermode="InteractiveServer" />
```

- The `Router` propagates its mode to the pages it routes. Set the same mode on `HeadOutlet`.
- Apps using global interactivity with WebAssembly or Auto move `Routes.razor`, `Layout/` and `Pages/` into the
  `.Client` project. Template option for global interactivity: `dotnet new blazor -ai` (`--all-interactive`).
- Programmatic: `private IComponentRenderMode? PageRenderMode => ...;` then `@rendermode="PageRenderMode"`; return
  `null` for static SSR.
- Library and shared components should not pin a render mode; let the consumer decide.

Custom modes, for example no prerendering:

```razor
@rendermode @(new InteractiveServerRenderMode(prerender: false))
```

```csharp
// _Imports.cs or a static class: shorthand reusable via @rendermode InteractiveServerNoPrerender
public static IComponentRenderMode InteractiveServerNoPrerender { get; } =
    new InteractiveServerRenderMode(prerender: false);
```

Same constructor parameter exists on `InteractiveWebAssemblyRenderMode` and `InteractiveAutoRenderMode`.

## Prerendering

Interactive modes prerender by default: HTML is produced on the server first, then the component restarts interactively
(second instance, lifecycle runs again). Benefits: faster first paint, SEO. Costs: double initialization.

- Persist state across the two passes: [state-and-persistence.md](state-and-persistence.md).
- Disable per component or globally with `prerender: false` (above). With prerender off the component renders nothing
  server-side; give the page a static shell around it.
- `HttpContext` is available while prerendering and static SSR, not once interactive. Do not rely on it in
  interactive code ([security.md](security.md)).
- JS interop and `OnAfterRender{Async}` do not run while prerendering
  ([lifecycle-and-rendering.md](lifecycle-and-rendering.md)).

## Render mode boundaries

- Default mode is static. Modes propagate down: a child inherits its parent's mode.
- A static parent may host interactive children (siblings may use different modes).
- An interactive child **cannot** switch to a different interactive mode (a WebAssembly child inside a Server parent
  throws).
- Parameters passed from a static parent to an interactive child are serialized, so they must be JSON serializable.
  `RenderFragment` / `ChildContent` and other delegates fail at runtime
  (`Cannot pass the parameter 'ChildContent' ... because the parameter is of the delegate type ...`).
- Workaround: wrap the child and its content in a wrapper component, then give the wrapper the render mode (the template's
  `Routes` component wraps `Router` this way).
- With per-page interactivity, a layout is rendered statically (its `Body` is a `RenderFragment`); put interactive
  parts in child components that declare their own mode.
- Cascading values do not cross from a static parent into an interactive child ([fundamentals.md](fundamentals.md)).
  `AddCascadingValue` at the root does (`.NET 8`).

```razor
@* Wrapper.razor: no parameters, safe boundary *@
<Dialog><p>Fixed content</p></Dialog>

@* Page.razor *@
<Wrapper @rendermode="InteractiveServer" />
```

## Static SSR pages in an interactive app

`.NET 9`. In a globally interactive app, mark pages that need cookies or a plain request/response cycle (Identity
account pages, anything reading `HttpContext` to write cookies):

```razor
@attribute [ExcludeFromInteractiveRouting]
```

Navigation to such a page does a full reload so the top-level `App` rerenders and can choose a different mode. Wire it
in `App.razor`:

```razor
<HeadOutlet @rendermode="@PageRenderMode" />
...
<Routes @rendermode="@PageRenderMode" />

@code
{
    [CascadingParameter]
    private HttpContext HttpContext { get; set; } = default!;

    private IComponentRenderMode? PageRenderMode =>
        HttpContext.AcceptsInteractiveRouting() ? InteractiveServer : null;
}
```

Use only for pages that truly cannot be interactive; static SSR is less responsive.

## Streaming rendering

Static SSR and prerendering can stream placeholder UI first, then patch in the completed content on the same response.

```razor
@page "/weather"
@attribute [StreamRendering]

@if (_forecasts is null)
{
    <p><em>Loading...</em></p>
}
else
{
    @* table *@
}
```

- `.NET 9+`: `[StreamRendering]`; `.NET 8`: `[StreamRendering(true)]`. Opt-in because content can shift.
- Children inherit it; `[StreamRendering(false)]` on a child disables it for that subtree.
- Works from a Razor class library. Needs a server that does not buffer output; otherwise it degrades to normal
  rendering.
- Not needed once the page is interactive (`OnInitializedAsync` already shows the loading UI).
- `.NET 10`: with enhanced navigation active, streamed Not Found renders without a reload; only routed components (a
  `NotFoundPage` or a re-execution page) can be streamed ([routing-navigation.md](routing-navigation.md)).

## Enhanced navigation and form handling

`.NET 8+`, enabled by `blazor.web.js`. Internal link clicks and form posts become `fetch` calls; Blazor patches the new
HTML into the current DOM (keeps scroll position, focus, interactive component state where the DOM matches) instead of
a full reload.

| Control | Effect |
|---|---|
| `data-enhance-nav="false"` on a link or ancestor | that link does a full page load |
| `<EditForm Enhance>` or `<form data-enhance>` | enhance the form post (static SSR forms) |
| `data-permanent` on an element | keep that element (and its subtree state) across an enhanced update |
| `Blazor.addEventListener("enhancedload", cb)` | JS hook after an enhanced update; `enhancednavigationstart` and `enhancednavigationend` fire before and after an enhanced navigation |
| `Blazor.start({ ssr: { disableDomPreservation: true } })` | disable enhanced navigation and form handling app-wide (manual start with `autostart="false"`) |
| `NavigationManager.Refresh(forceLoad: false)` | reload the current page's content via enhanced nav |

- Third-party JS that edits server-rendered DOM must tolerate patching; run scripts again on `enhancednavigationend`
  (see [js-interop.md](js-interop.md)).
- Internal navigation with interactive routing does not prerender because the page is already interactive;
  persistence rules are in [state-and-persistence.md](state-and-persistence.md).
- Static SSR pages keep the server-side request pipeline for routing and authorization; Blazor router features like
  `NotAuthorized` content do not run in static SSR ([security.md](security.md)).

## Interactive Server options

```csharp
app.MapRazorComponents<App>()
    .AddInteractiveServerRenderMode(options =>
    {
        options.ContentSecurityFrameAncestorsPolicy = "'none'";   // default is "'self'"
        // options.DisableWebSocketCompression = true;             // default false
    });
```

- `.NET 9`: WebSocket compression is on by default and the app sets `frame-ancestors 'self'` so only same-origin pages
  can embed it. `DisableWebSocketCompression = true` trades some performance for less exposure to compression-based
  attacks ([security.md](security.md)).
- Circuit tuning goes through `AddInteractiveServerComponents(o => ...)` (`CircuitOptions`) and the SignalR hub
  options. See [errors-diagnostics.md](errors-diagnostics.md) and [performance.md](performance.md).

## Standalone Blazor WebAssembly

No ASP.NET Core server, everything runs in the browser; host as static files.

```csharp
WebAssemblyHostBuilder builder = WebAssemblyHostBuilder.CreateDefault(args);
builder.RootComponents.Add<App>("#app");
builder.RootComponents.Add<HeadOutlet>("head::after");

builder.Services.AddScoped(sp => new HttpClient { BaseAddress = new Uri(builder.HostEnvironment.BaseAddress) });

await builder.Build().RunAsync();
```

- Entry page is `wwwroot/index.html` with `<script src="_framework/blazor.webassembly.js"></script>`.
- No prerendering, no static SSR, no `@rendermode`, no `HttpContext`; all code and config is public to the user
  (never embed secrets).
- Scoped services behave like singletons (one scope per app). Use `HttpClient` against a CORS-enabled API.
- `.NET 10`: environment comes from the `WasmApplicationEnvironmentName` MSBuild property; response streaming for
  `HttpClient` is on by default (`SetBrowserResponseStreamingEnabled(false)` per request to opt out).
- Size, AOT and trimming: [performance.md](performance.md), [webassembly-aot-trimming.md](webassembly-aot-trimming.md).

## Blazor Hybrid

Razor components render in a native `BlazorWebView` (MAUI, WPF, Windows Forms) and run in the app process, so
`RendererInfo.Name` is `WebView` and JS interop goes through the web view. Share components via a Razor class library
between the Hybrid app and a Blazor Web App; supply platform differences through DI (`.NET 9` MAUI Blazor Hybrid plus
Web App solution template). A Hybrid app can call local services directly (no HTTP hop). Authentication and storage
are platform specific; not covered further here.

## What changed in .NET 9 and .NET 10

| Version | Change |
|---|---|
| `.NET 8` | Blazor Web App, render modes, streaming rendering, enhanced navigation, static SSR forms |
| `.NET 9` | `RendererInfo` / `AssignedRenderMode`; `[ExcludeFromInteractiveRouting]` and `AcceptsInteractiveRouting()`; `[StreamRendering]` without argument; WebSocket compression plus `frame-ancestors` options; constructor injection into components; `MapStaticAssets` |
| `.NET 10` | `Router.NotFoundPage` and `NavigationManager.NotFound()`; `<NotFound>` fragment unsupported; `ResourcePreloader` in `App.razor`; `ReconnectModal` in the template; `[PersistentState]`; circuit state persistence; `blazor.web.js` served as a fingerprinted static asset; `BlazorDisableThrowNavigationException`; `NavLinkMatch.All` ignores query string and fragment |

Details per feature: [routing-navigation.md](routing-navigation.md), [state-and-persistence.md](state-and-persistence.md),
[layouts-styling-assets.md](layouts-styling-assets.md), [errors-diagnostics.md](errors-diagnostics.md).

## Sources

- https://learn.microsoft.com/en-us/aspnet/core/blazor/components/render-modes?view=aspnetcore-10.0
- https://learn.microsoft.com/en-us/aspnet/core/blazor/components/prerender?view=aspnetcore-10.0
- https://learn.microsoft.com/en-us/aspnet/core/blazor/components/rendering?view=aspnetcore-10.0
- https://learn.microsoft.com/en-us/aspnet/core/blazor/fundamentals/navigation?view=aspnetcore-10.0
- https://learn.microsoft.com/en-us/aspnet/core/blazor/fundamentals/startup?view=aspnetcore-10.0
- https://learn.microsoft.com/en-us/aspnet/core/blazor/javascript-interoperability/static-server-rendering?view=aspnetcore-10.0
- https://learn.microsoft.com/en-us/aspnet/core/release-notes/aspnetcore-10.0
- https://learn.microsoft.com/en-us/aspnet/core/release-notes/aspnetcore-9.0
- https://learn.microsoft.com/en-us/aspnet/core/release-notes/aspnetcore-8.0

Verified against ASP.NET Core 10.0 documentation (.NET SDK 10.0.100) on 2026-12-02.
