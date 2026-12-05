# Routing and Navigation

`@page` templates, constraints, query-string parameters, the `Router`, `NavigationManager`, `NavLink`, location-changing
handlers, not-found handling, enhanced navigation interplay and assembly lazy loading.
Applies to: .NET 8–10 (Blazor Web App); `.NET 10` changes are tagged.

## Contents

- [Route templates](#route-templates)
- [Route constraints](#route-constraints)
- [Query string parameters](#query-string-parameters)
- [Router and Routes.razor](#router-and-routesrazor)
- [Static vs interactive routing](#static-vs-interactive-routing)
- [NavigationManager](#navigationmanager)
- [NavLink](#navlink)
- [Intercepting navigation](#intercepting-navigation)
- [Not-found handling](#not-found-handling)
- [Enhanced navigation interplay](#enhanced-navigation-interplay)
- [Lazy loading assemblies](#lazy-loading-assemblies)
- [Performance](#performance)
- [Pitfalls](#pitfalls)
- [Sources](#sources)

## Route templates

`@page "/path"` compiles to a `RouteAttribute`; `@attribute [Route("...")]` is equivalent (useful with constants).
A component may have several `@page` directives. A `<base href="/" />` in the host page is required for URLs to resolve.
Directive reference: [directives](../syntax/directives-and-directive-attributes.md).

```razor
@page "/orders"
@page "/orders/{id:int}"
@page "/orders/{id:int}/{option:bool?}"
@page "/files/{*path}"

@code
{
    [Parameter]
    public int? Id { get; set; }

    [Parameter]
    public bool? Option { get; set; }

    [Parameter]
    public string? Path { get; set; }
}
```

- Parameter names match case-insensitively to `[Parameter]` properties.
- Optional: `{text?}`. Apply defaults in `OnParametersSet{Async}`, not `OnInitialized`: navigating between two URLs of the
  same page reuses the instance and `OnInitialized` does not rerun ([lifecycle-and-rendering.md](lifecycle-and-rendering.md)).
- Catch-all `{*path}` is a `string`, last in the template, URL-decoded.
- `{optional:nonfile?}` stops a route from capturing static file URLs such as `/app.styles.css`.
- Do not rely on routes alone for authorization ([security.md](security.md)).

## Route constraints

| Constraint | Matches |
|---|---|
| `int`, `long`, `float`, `double`, `decimal`, `datetime` | the CLR type; conversions use the invariant culture (URLs are treated as non-localizable) |
| `bool`, `guid` | `bool`, `Guid` |
| `nonfile` | a segment that is not a file name (not `favicon.ico` or `App.styles.css`) |

- Combine with optional: `{id:int?}`. Unmatched constraint means no route match (404 path).
- Constraints do not apply to query strings.

## Query string parameters

`[SupplyParameterFromQuery]` (`.NET 8+`: private properties allowed, works in non-routable components too; earlier
versions needed public properties on routable components):

```razor
@page "/search"
@inject NavigationManager Navigation

<p>Filter: @Filter</p>
<a href="@Navigation.GetUriWithQueryParameter("page", Page + 1)">Next</a>

@code
{
    [SupplyParameterFromQuery]
    private string? Filter { get; set; }

    [SupplyParameterFromQuery(Name = "page")]
    private int Page { get; set; } = 1;

    [SupplyParameterFromQuery(Name = "tag")]
    private string[]? Tags { get; set; }
}
```

- `Name` renames the key; arrays collect repeated keys. Types: `bool`, `DateTime`, `decimal`, `double`, `float`, `Guid`,
  `int`, `long`, `string` (and nullable / array forms), parsed with the invariant culture.
- `GetUriWithQueryParameter(name, value)` adds or replaces a key (case-insensitive; a `null` of a nullable type removes
  it). `GetUriWithQueryParameters(Dictionary<string, object?>)` sets several; unsupported value types throw.
- Query string changes rerun `SetParametersAsync` / `OnParametersSet{Async}`; same instance.
- Treat query values as untrusted input; validate ranges and lengths.

## Router and Routes.razor

`Routes.razor` in a Blazor Web App (`.NET 10` template):

```razor
<Router AppAssembly="typeof(Program).Assembly" NotFoundPage="typeof(Pages.NotFound)">
    <Found Context="routeData">
        <RouteView RouteData="routeData" DefaultLayout="typeof(Layout.MainLayout)" />
        <FocusOnNavigate RouteData="routeData" Selector="h1" />
    </Found>
</Router>
```

| Piece | Role |
|---|---|
| `AppAssembly`, `AdditionalAssemblies` | assemblies scanned for routable components |
| `Found` | content when a route matched; `Context="routeData"` |
| `RouteView` | renders the page inside its `@layout`, or `DefaultLayout` when none ([layouts-styling-assets.md](layouts-styling-assets.md)) |
| `AuthorizeRouteView` | `RouteView` plus `[Authorize]` handling ([security.md](security.md)) |
| `FocusOnNavigate` | moves focus to the first element matching `Selector` after navigation (screen-reader announcement) |
| `NotFoundPage` | `.NET 10`: page rendered by `NavigationManager.NotFound()` |
| `OnNavigateAsync`, `Navigating` | hook and slow-transition content ([lazy loading](#lazy-loading-assemblies)) |

- The `<NotFound>` render fragment is not supported in `.NET 10` (it was accepted but ineffective in Blazor Web Apps in
  `.NET 8/9`). Use `NotFoundPage`.
- Put render modes on `<Routes @rendermode="..." />`, not inside `Router` ([render-modes-and-hosting.md](render-modes-and-hosting.md)).

## Static vs interactive routing

- Without a render mode on `Routes`, the router is **static**: routing uses ASP.NET Core endpoint routing and the HTTP
  request path; each navigation is a request (enhanced navigation patches the DOM).
- With an interactive mode on `Routes`, after the app becomes interactive the router uses the browser URL and internal
  navigation does not prerender.
- Components in another assembly (for example the `.Client` project):
  - static: `app.MapRazorComponents<App>().AddAdditionalAssemblies(typeof(Client._Imports).Assembly)`
  - interactive: `AdditionalAssemblies="[typeof(Client._Imports).Assembly]"` on `Router` (not needed when `Routes` lives in
    `.Client`).
- Use `[ExcludeFromInteractiveRouting]` (`.NET 9`) for pages that must be static in an interactive app.
- The router routes **every** `@page` component in every assembly it is given. A host cannot add a library and leave
  some of its pages out, so put an opt-in feature (an admin area, an approvals inbox) in its own assembly that a host
  adds to `AddAdditionalAssemblies` and `AdditionalAssemblies` only when it wants that feature; the base library never
  references it.

## NavigationManager

| Member | Notes |
|---|---|
| `Uri`, `BaseUri` (trailing slash), `ToAbsoluteUri(...)`, `ToBaseRelativePath(...)` | URI helpers; `ToBaseRelativePath` throws if the base does not match |
| `NavigateTo(uri, forceLoad: false, replace: false)` | `forceLoad: true` bypasses the client router (full load); `replace` swaps the history entry |
| `NavigateTo(uri, NavigationOptions)` | `ForceLoad`, `ReplaceHistoryEntry`, `HistoryEntryState` |
| `LocationChanged` | `LocationChangedEventArgs` (`Location`, `IsNavigationIntercepted`); unsubscribe in `Dispose` |
| `RegisterLocationChangingHandler(...)` | `.NET 7`; can cancel navigation |
| `Refresh(forceLoad: false)` | `.NET 8`; re-fetch current page via enhanced navigation |
| `NotFound()`, `OnNotFound` | `.NET 10` |
| `GetUriWithQueryParameter(s)` | query helpers (extension methods) |

```csharp
Navigation.NavigateTo("/orders", new NavigationOptions { ReplaceHistoryEntry = true });
```

- Inject `NavigationManager`; never `window.location` through interop.
- `forceLoad: false` uses enhanced navigation when available, else a full reload.
- Hash navigation works with plain `<a href="/page#id">`, `NavLink` and `NavigateTo("/page#id")` (`.NET 8+`).
- Static SSR: `NavigateTo` throws `NavigationException`, which the framework turns into a redirect. Never catch it.
  `.NET 10`: `<BlazorDisableThrowNavigationException>true</BlazorDisableThrowNavigationException>` stops the throw (template
  default); code after `NavigateTo` then still runs, so add `return`.
- `.NET 10`: `NavigateTo` no longer scrolls to the top when only the query string or fragment changes (same page).

## NavLink

```razor
<NavLink href="/orders" Match="NavLinkMatch.Prefix" ActiveClass="current">Orders</NavLink>
<NavLink href="/" Match="NavLinkMatch.All">Home</NavLink>
```

- Renders `<a>` and toggles the `active` class (`ActiveClass` overrides the name); other attributes pass through.
- `NavLinkMatch.Prefix` is the default; `All` matches the full path only.
- `.NET 10`: `NavLinkMatch.All` ignores the query string and fragment (link stays active when only they change). Revert
  with the `Microsoft.AspNetCore.Components.Routing.NavLink.EnableMatchAllForQueryStringAndFragment` AppContext switch set
  to `true`, or subclass `NavLink` and override `ShouldMatch(string currentUriAbsolute)`.
- In `for` loops copy the loop variable to a local before building the `href`.

## Intercepting navigation

```razor
@implements IDisposable
@inject NavigationManager Navigation

@code
{
    private IDisposable? _registration;

    protected override void OnAfterRender(bool firstRender)
    {
        if (firstRender)
        {
            _registration = Navigation.RegisterLocationChangingHandler(OnLocationChanging);
        }
    }

    private ValueTask OnLocationChanging(LocationChangingContext context)
    {
        if (_dirty)
        {
            context.PreventNavigation();
        }

        return ValueTask.CompletedTask;
    }

    public void Dispose() => _registration?.Dispose();
}
```

- `LocationChangingContext`: `TargetLocation`, `HistoryEntryState`, `IsNavigationIntercepted`, `CancellationToken`,
  `PreventNavigation()`. Handlers run for internal navigation only (links, `NavigateTo`, back/forward); the latest
  overlapping navigation cancels earlier ones. Dispose the registration.
- With server-side routing plus enhanced navigation, handlers fire only for programmatic navigation from an interactive
  runtime; do not rely on them there.
- `NavigationLock` (`.NET 7`) is the declarative form:

```razor
<NavigationLock OnBeforeInternalNavigation="Confirm" ConfirmExternalNavigation="true" />
```

  `ConfirmExternalNavigation` shows the browser unload prompt (needs prior user interaction). Call
  `context.PreventNavigation()` in the handler to cancel.

## Not-found handling

`.NET 10`. `NavigationManager.NotFound()` replaces ad hoc 404 handling:

```razor
@if (_product is null)
{
    Navigation.NotFound();
    return;
}
```

| Mode | Result |
|---|---|
| Static SSR | sets HTTP 404 and renders `Router.NotFoundPage` |
| Global interactivity | signals the router to render `NotFoundPage` |
| Per-component interactivity | effective only while prerendering: `if (!RendererInfo.IsInteractive) { Navigation.NotFound(); }`; otherwise show your own UI |
| Streaming rendering | the not-found page must be routable (has `@page`) |

- Content precedence: `NotFoundEventArgs.Path` (set in an `OnNotFound` handler), then `Router.NotFoundPage`, then the
  status-code-pages re-execution page, else nothing.
- `NotFound()` does not stop the method: add `return`. `OnNotFound` fires only for explicit `NotFound()` calls.
- Typical pipeline for mistyped URLs and endpoint-less links:
  `app.UseStatusCodePagesWithReExecute("/not-found", createScopeForStatusCodePages: true);` (takes precedence for browser
  address routing problems). The template ships `NotFound.razor` (`@page "/not-found"`).
- Custom router: subscribe to `NavigationManager.OnNotFound` and set `e.Path`; guard so it runs only after the response
  started (setting `Path` blocks re-execution).

## Enhanced navigation interplay

Behavior and opt-outs (`data-enhance-nav="false"`, `data-permanent`, `Enhance`) are in
[render-modes-and-hosting.md](render-modes-and-hosting.md). Navigation-specific facts:

- Requires `blazor.web.js`, enhanced navigation not disabled, and a destination inside the base path; a non-Blazor
  endpoint falls back to a full page load.
- `Blazor.addEventListener('enhancedload', cb)` runs after an enhanced update (re-apply DOM changes that the update
  undid); `enhancednavigationstart` and `enhancednavigationend` events also exist (see
  [js-interop.md](js-interop.md) for registering listeners from a JS initializer).
- `NavigationManager.Refresh()` uses enhanced navigation to reload the current page.
- `data-enhance-nav` is read from the link's closest ancestor that carries it, so `<body data-enhance-nav="false">`
  makes every link a full page load (a nearer `data-enhance-nav="true"` re-enables a subtree). It governs link clicks,
  not `NavigateTo` from an interactive component.
- Consider it for server-rendered documents (static routing) that host interactive Server islands reading the address
  (`[SupplyParameterFromQuery]`, query-string view state): an enhanced navigation that completes while a circuit is
  starting is not delivered to it (`notifyLocationChanged` skips renderers not yet attached), so the island's
  `NavigationManager.Uri` stays on the start address until the next navigation (open issue, .NET 10). A full page load
  starts each circuit at the browser's address.
- State persisted for the next interactive component across enhanced navigation:
  [state-and-persistence.md](state-and-persistence.md).

## Lazy loading assemblies

Blazor WebAssembly only. Defers downloading rarely used assemblies until a route needs them.

```xml
<ItemGroup>
  <BlazorWebAssemblyLazyLoad Include="Reports.wasm" />
</ItemGroup>
```

```razor
@inject LazyAssemblyLoader AssemblyLoader

<Router AppAssembly="typeof(App).Assembly" AdditionalAssemblies="_lazyLoaded" OnNavigateAsync="OnNavigateAsync">
    <Navigating><p>Loading...</p></Navigating>
    <Found Context="routeData"><RouteView RouteData="routeData" /></Found>
</Router>

@code
{
    private readonly List<Assembly> _lazyLoaded = [];

    private async Task OnNavigateAsync(NavigationContext context)
    {
        if (context.Path.StartsWith("reports", StringComparison.OrdinalIgnoreCase))
        {
            IEnumerable<Assembly> assemblies = await AssemblyLoader.LoadAssembliesAsync(["Reports.wasm"]);
            _lazyLoaded.AddRange(assemblies);
        }
    }
}
```

- The file extension is `.wasm` since Webcil (`.NET 8`); `.dll` in `.NET 7` and earlier or with
  `<WasmEnableWebcil>false</WasmEnableWebcil>`.
- `NavigationContext` has `Path` and `CancellationToken`; throw or stop when the token is cancelled.
- `OnNavigateAsync` runs on first load and on navigations; with prerendering it runs twice (server pass and browser
  pass). Keep it idempotent.
- Never lazy load core runtime assemblies. Combine with trimming guidance:
  [webassembly-aot-trimming.md](webassembly-aot-trimming.md), [performance.md](performance.md).

## Performance

- Prefer enhanced navigation (a DOM patch) over `forceLoad: true`; a full load re-downloads and restarts the runtime.
- Keep `OnNavigateAsync` fast and cancellation-aware; slow work belongs in the page, with `<Navigating>` content for
  slow transitions.
- Lazy load rarely used WebAssembly assemblies (above); keep `LocationChanged` / location-changing handlers cheap and
  always disposed. More tips: [performance.md](performance.md).

## Pitfalls

- Optional route parameters loaded in `OnInitialized` (stale data on same-page navigation).
- Catching `NavigationException`, or code after `NavigateTo` that must not run (`.NET 10` opt-out changes that).
- Using `<NotFound>` in `.NET 10` instead of `NotFoundPage`.
- Forgetting `@using` / assemblies for routable components in `.Client` (`AddAdditionalAssemblies`).
- Relying on `LocationChanging` handlers with static server routing.
- `NavLinkMatch.All` assumptions about query strings in `.NET 10`.

## Sources

- https://learn.microsoft.com/en-us/aspnet/core/blazor/fundamentals/routing?view=aspnetcore-10.0
- https://learn.microsoft.com/en-us/aspnet/core/blazor/fundamentals/navigation?view=aspnetcore-10.0
- https://learn.microsoft.com/en-us/aspnet/core/blazor/webassembly-lazy-load-assemblies?view=aspnetcore-10.0
- https://learn.microsoft.com/en-us/aspnet/core/release-notes/aspnetcore-10.0
- https://learn.microsoft.com/en-us/aspnet/core/release-notes/aspnetcore-9.0
- https://github.com/dotnet/aspnetcore/blob/main/src/Components/Web.JS/src/Services/NavigationEnhancement.ts
- https://github.com/dotnet/aspnetcore/blob/main/src/Components/Web.JS/src/Services/NavigationManager.ts
- https://github.com/dotnet/aspnetcore/issues/70391

Verified against ASP.NET Core 10.0 documentation (.NET SDK 10.0.100) on 2026-12-02.
