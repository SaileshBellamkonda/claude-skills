# Razor and Blazor pitfalls index

Cross-cutting index of common mistakes in Razor Pages, MVC views and Blazor, grouped by area, each with the fix and the file that explains it.

Applies to: ASP.NET Core 6-10 (items are tagged with the .NET version that introduced the behavior)

## Contents

- [File-kind mix-ups](#file-kind-mix-ups)
- [Render modes](#render-modes)
- [Prerendering and persisted state](#prerendering-and-persisted-state)
- [Lifecycle and threading](#lifecycle-and-threading)
- [Parameters, keys and cascading values](#parameters-keys-and-cascading-values)
- [Forms and antiforgery](#forms-and-antiforgery)
- [Binding and events](#binding-and-events)
- [Disposal and memory leaks](#disposal-and-memory-leaks)
- [JavaScript interop](#javascript-interop)
- [Routing and navigation](#routing-and-navigation)
- [Security](#security)
- [Performance](#performance)
- [Razor Pages](#razor-pages)
- [MVC views and partials](#mvc-views-and-partials)
- [CSS isolation and assets](#css-isolation-and-assets)
- [Sources](#sources)

Format: **Mistake** | **Fix** | where to read more. Topic files carry their own, deeper pitfalls sections; this file is the
index. Obsolete and removed APIs are in [deprecations.md](deprecations.md).

## File-kind mix-ups

| Mistake | Fix | See |
|---|---|---|
| Tag helpers (`asp-for`, `<partial>`, `<vc:...>`, `<environment>`) in a `.razor` file: they are not supported there and render as literal attributes or unknown elements | Use `<InputText @bind-Value="...">`, `<EditForm>`, components and `@if`. For environment checks inject `IHostEnvironment` | [versions.md](syntax/versions.md#capability-table-cshtml-vs-razor) |
| Directive attributes (`@bind`, `@onclick`, `@rendermode`, `@key`, `@ref`) or `@code` in a `.cshtml` file | Use tag helpers, plain `<script>` and `@functions` in `.cshtml`; for interactivity host a component with `<component>` (`.NET 5+`) | [directives-and-directive-attributes.md](syntax/directives-and-directive-attributes.md#directive-support-by-file-kind) |
| `@model` or `@section` in a `.razor` file | Components take `[Parameter]` properties; use `SectionOutlet` and `SectionContent` (`.NET 8+`) | [layouts-styling-assets.md](components/layouts-styling-assets.md#sections) |
| `await` inside a `.razor` markup expression, or a templated delegate that awaits | Load data in `OnInitializedAsync` or `OnParametersSetAsync` and render the field | [templated-delegates.md](syntax/templated-delegates.md#pitfalls) |
| Mixing text and C# in a component parameter value (`Title="Hi @name"`) | Use one expression: `Title="@($"Hi {name}")"`. Mixed values only work for plain HTML attributes | [syntax.md](syntax/syntax.md#cshtml-vs-razor-parsing) |
| Expecting `@using` in `_Imports.razor` to reach `.cs` files (or `_ViewImports.cshtml` to reach components) | Add a normal `using` in the `.cs` file; keep each imports file for its own file kind | [directives-and-directive-attributes.md](syntax/directives-and-directive-attributes.md#pitfalls) |

## Render modes

| Mistake | Fix | See |
|---|---|---|
| `@onclick`, `@bind` or `@oninput` on a page with no render mode in a Blazor Web App (`.NET 8+`): the page is static SSR and the handler never fires | Add `@rendermode InteractiveServer` (or the app's mode) to the page, or move the control into an interactive child; or use a real `<form>` | [render-modes-and-hosting.md](components/render-modes-and-hosting.md#render-modes) |
| Passing `ChildContent` or any `RenderFragment` from a static parent to a child with `@rendermode`: `InvalidOperationException` ("cannot be serialized") | Parameters across the boundary must be JSON serializable. Wrap the child in a small component that supplies its own content, then give the wrapper the render mode | [render-modes-and-hosting.md](components/render-modes-and-hosting.md#render-mode-boundaries) |
| `@rendermode InteractiveWebAssembly` inside an `InteractiveServer` parent (or the reverse): "render mode ... is not supported" runtime error | A subtree has one interactive mode. Set it once at the top and let children inherit; never declare a different mode below an interactive parent | [render-modes-and-hosting.md](components/render-modes-and-hosting.md#render-mode-boundaries) |
| `@rendermode` on the root `App` component to make the whole app interactive | Unsupported. Put it on `<Routes @rendermode="InteractiveServer" />` and `<HeadOutlet @rendermode="InteractiveServer" />` | [render-modes-and-hosting.md](components/render-modes-and-hosting.md#applying-a-render-mode) |
| Interactive `@rendermode` on a layout (`MainLayout`) in a per-page interactive app: the layout's `Body` is a `RenderFragment` | Keep layouts static; make pages or `Routes` interactive | [layouts-styling-assets.md](components/layouts-styling-assets.md#layouts-and-render-modes) |
| WebAssembly or Auto components placed in the server project | They must live in the `.Client` project so they ship in the WebAssembly bundle | [render-modes-and-hosting.md](components/render-modes-and-hosting.md#blazor-web-app-setup) |
| Cascading a value from a static layout and expecting interactive components to receive it | Cascading values do not cross render-mode boundaries. Use a root-level `AddCascadingValue` or make `Routes` interactive and cascade from there | [fundamentals.md](components/fundamentals.md#cascading-values) |
| Making a page interactive when it depends on cookies or request/response behavior | Mark it `[ExcludeFromInteractiveRouting]` so it stays static SSR (`.NET 9+` pattern) | [render-modes-and-hosting.md](components/render-modes-and-hosting.md#static-ssr-pages-in-an-interactive-app) |

## Prerendering and persisted state

| Mistake | Fix | See |
|---|---|---|
| Loading data in `OnInitializedAsync` and being surprised it runs twice (prerender, then interactive) with a visible flicker | Persist the result: `[PersistentState] public Forecast[]? Items { get; set; }` and `Items ??= await Load();` (`.NET 10`; earlier: `PersistentComponentState`) | [state-and-persistence.md](components/state-and-persistence.md#persistent-component-state-across-prerender) |
| JS interop or browser storage (`localStorage`, `ProtectedLocalStorage`) in `OnInitialized{Async}`: throws "JavaScript interop calls cannot be issued" during prerender | Call it from `OnAfterRenderAsync(firstRender)` (never runs during prerender), or guard with `RendererInfo.IsInteractive` (`.NET 9+`) | [js-interop.md](components/js-interop.md#when-interop-is-allowed) |
| Assigning a `[PersistentState]` property unconditionally in `OnInitialized`, overwriting the restored value | Assign only when `null`: `Model ??= new()` | [state-and-persistence.md](components/state-and-persistence.md#persistent-component-state-across-prerender) |
| Persisting secrets with `[PersistentState]` under WebAssembly or Auto | Prerendered state is exposed to the browser in those modes; persist only non-sensitive data | [state-and-persistence.md](components/state-and-persistence.md#persistent-component-state-across-prerender) |
| Injecting a client-only service (for example `IWebAssemblyHostEnvironment`) in a `.Client` component: fails during server prerender ("no registered service") | Register the service on the server too, make it optional, add an abstraction, or disable prerendering for that component | [render-modes-and-hosting.md](components/render-modes-and-hosting.md#prerendering) |
| Registering a persisted service as scoped on the WebAssembly client (`.NET 10`) | Register it as a singleton in the `.Client` project; scoped yields two instances and restored state never reaches the one components use | [state-and-persistence.md](components/state-and-persistence.md#persisting-service-state) |
| Testing prerender behavior by clicking in-app links: interactive routing does not prerender | Reload the page (full request) to observe prerendering | [state-and-persistence.md](components/state-and-persistence.md#persistent-component-state-across-prerender) |

## Lifecycle and threading

| Mistake | Fix | See |
|---|---|---|
| Calling `StateHasChanged()` from a timer, event or hub callback: "The current thread is not associated with the Dispatcher" | `await InvokeAsync(StateHasChanged);` | [lifecycle-and-rendering.md](components/lifecycle-and-rendering.md#invokeasync-and-the-synchronization-context) |
| `async void` handlers or lifecycle methods | Return `Task`: the renderer can only await and route errors from a `Task` | [lifecycle-and-rendering.md](components/lifecycle-and-rendering.md#async-state-and-loading-patterns) |
| Calling `StateHasChanged()` unconditionally in `OnAfterRender{Async}`: render loop | Guard with `firstRender` or a flag; re-render only when state actually changed | [lifecycle-and-rendering.md](components/lifecycle-and-rendering.md#statehaschanged) |
| Loading by route or query parameter in `OnInitialized{Async}`: stale data when navigating between values on the same page (the instance is reused) | Load in `OnParametersSet{Async}` and compare to the previous value | [routing-navigation.md](components/routing-navigation.md#route-templates) |
| Blocking on tasks (`.Result`, `.Wait()`) in a component | `await` them; on Interactive Server blocking stalls the circuit | [lifecycle-and-rendering.md](components/lifecycle-and-rendering.md#async-state-and-loading-patterns) |
| Using `OnNavigateAsync` side effects without noticing it runs twice when prerendering | Defer one-time work to `OnAfterRender` and check `firstRender` | [routing-navigation.md](components/routing-navigation.md#intercepting-navigation) |

## Parameters, keys and cascading values

| Mistake | Fix | See |
|---|---|---|
| Writing to a `[Parameter]` property inside the component: the parent's next render overwrites it, or chained binds loop | Copy to a private field, or bind with `@bind-Value:get` and `:set`; communicate up with `EventCallback<T>` (analyzer `BL0005` flags it) | [fundamentals.md](components/fundamentals.md#parameters) |
| `[Parameter]` on a non-public, non-auto or get-only property | Public auto-property with a setter (analyzers `BL0001`, `BL0004`, `BL0007`) | [fundamentals.md](components/fundamentals.md#parameters) |
| Rendering lists with `@foreach` and no `@key`, or `@key="index"`: DOM and state attach to the wrong row after reorder or insert | `@key="item.Id"` with a stable, unique id | [fundamentals.md](components/fundamentals.md#key) |
| `<CascadingValue Value="state">` with the default `IsFixed="false"` around a large tree for a value that never changes | `IsFixed="true"` removes the per-consumer change subscription | [performance.md](components/performance.md#parameters-and-cascading-values) |
| `<component ... param-ChildContent="..." />` or other delegate parameters from a page or view | Not supported; wrap the content in a `.razor` component and render that with the tag helper | [layouts-partials-view-components.md](pages-and-views/layouts-partials-view-components.md#razor-components-in-pages-and-views) |
| Passing the same object to many children and mutating it in place: children skip re-render (reference unchanged) or all re-render | Use immutable updates (records, new instance) or `ShouldRender` where measured | [performance.md](components/performance.md#avoid-unnecessary-rerenders) |

## Forms and antiforgery

| Mistake | Fix | See |
|---|---|---|
| Static SSR `EditForm` or `<form>` without a unique `FormName` / `@formname` | Always set one; with several forms on a page also scope `[SupplyParameterFromForm(FormName = "a")]` | [forms-binding-validation.md](components/forms-binding-validation.md#static-ssr-forms) |
| `[SupplyParameterFromForm]` model never initialized: `NullReferenceException` on the first GET | `protected override void OnInitialized() => Model ??= new();` (a property initializer is flagged by analyzer `BL0008`: a post can reset it to `null`) | [forms-binding-validation.md](components/forms-binding-validation.md#static-ssr-forms) |
| Using `[SupplyParameterFromForm]` on an interactive component as if it were required | It supplies posted data in static SSR. Interactive forms keep the model in a field | [forms-binding-validation.md](components/forms-binding-validation.md#editform-and-editcontext) |
| `EditForm` with both `Model` and `EditContext` | Pass one; for a custom `EditContext` build it from the model once | [forms-binding-validation.md](components/forms-binding-validation.md#editform-and-editcontext) |
| `app.UseAntiforgery()` missing, or placed before `UseAuthentication` and `UseAuthorization` (`.NET 8+`): posts fail with 400 | Call it after authentication and authorization, after `UseRouting` if that is called | [security.md](components/security.md#antiforgery) |
| Plain HTML `<form method="post">` in a component without `<AntiforgeryToken />` | Add the component; `EditForm` adds it automatically. `[RequireAntiforgeryToken(required: false)]` only for non-public endpoints | [forms-binding-validation.md](components/forms-binding-validation.md#static-ssr-forms) |
| Binding the entity (with `IsAdmin`, `Price`, ...) as the static SSR form model: overposting | Bind a dedicated input DTO and map only the allowed fields | [forms-binding-validation.md](components/forms-binding-validation.md#static-ssr-forms) |
| Posting an enhanced form (`Enhance`, `data-enhance`) to a non-Blazor endpoint, or putting `data-enhance` on an ancestor element | Enhanced posts work only against Blazor endpoints and must be on the `<form>` itself | [render-modes-and-hosting.md](components/render-modes-and-hosting.md#enhanced-navigation-and-form-handling) |
| Expecting client-side validation in a static SSR form, or jQuery validation / `[Remote]` in components (`.NET 10`) | Static SSR validates on the server after post; client validation needs a circuit. jQuery validation and `[Remote]` are unsupported in components | [forms-binding-validation.md](components/forms-binding-validation.md#validation) |
| Razor Pages: `[BindProperty]` on a GET-driven property | `[BindProperty(SupportsGet = true)]`, validating input (see [Razor Pages](#razor-pages)) | [model-binding-forms-validation.md](pages-and-views/model-binding-forms-validation.md#model-binding) |

## Binding and events

| Mistake | Fix | See |
|---|---|---|
| `<input value="@x" @onchange="Handler">` or `@oninput` to mutate the bound value: the DOM and the variable drift apart | `<input @bind:get="x" @bind:set="Handler" />` (`.NET 7+`) | [forms-binding-validation.md](components/forms-binding-validation.md#data-binding) |
| Adding `@onchange` next to `@bind` on the same element | `@bind` already owns `onchange`; run extra logic with `@bind:after="Method"` (`.NET 7+`) | [forms-binding-validation.md](components/forms-binding-validation.md#data-binding) |
| `@bind:after` given an `EventCallback` parameter (not supported) | Pass a method returning `void` or `Task` | [directives-and-directive-attributes.md](syntax/directives-and-directive-attributes.md#pitfalls) |
| `@bind:culture` on `type="number"` or `type="date"` inputs | Those types always use the invariant culture; `@bind:culture` is for text inputs and is discouraged for `date` and `number` | [forms-binding-validation.md](components/forms-binding-validation.md#data-binding) |
| `@bind:event="oninput"` on an `int` field: typing `.` is rejected and the value snaps back | Bind a `string` or nullable with `:get` and `:set`, or use `InputNumber` with validation | [forms-binding-validation.md](components/forms-binding-validation.md#data-binding) |
| Wrong casing: `@Bind`, `@bind:Event`, `@BIND:AFTER` | Directive attributes are case-sensitive | [directives-and-directive-attributes.md](syntax/directives-and-directive-attributes.md#pitfalls) |
| Lambda `@onclick="() => Delete(row.Id)"` recreated for every row of a large loop | Move the row into a small child component that owns its handler and raises an `EventCallback` | [performance.md](components/performance.md#avoid-unnecessary-rerenders) |

## Disposal and memory leaks

| Mistake | Fix | See |
|---|---|---|
| Subscribing to a service event, `NavigationManager.LocationChanged` or a timer and never unsubscribing: the circuit keeps the component alive | `@implements IDisposable`; unsubscribe and dispose timers in `Dispose` | [lifecycle-and-rendering.md](components/lifecycle-and-rendering.md#disposal) |
| `DotNetObjectReference.Create(this)` never disposed | Keep it in a field and dispose it in `Dispose`; also dispose it on the JS side when JS owns it | [js-interop.md](components/js-interop.md#calling-net-from-javascript) |
| Disposing an `IJSObjectReference` module on Interactive Server without handling a closed circuit: `JSDisconnectedException` | `try { await _module.DisposeAsync(); } catch (JSDisconnectedException) { }` | [js-interop.md](components/js-interop.md#disposal-and-jsdisconnectedexception) |
| Per-user data in `static` fields or singleton services on Interactive Server: shared across all circuits | Use scoped services, `OwningComponentBase`, or persisted state | [state-and-persistence.md](components/state-and-persistence.md#avoid-static-state) |
| Assuming scoped means per request in interactive components: it is per circuit (Server) and effectively app lifetime (WebAssembly) | Pick lifetimes per mode | [state-and-persistence.md](components/state-and-persistence.md#service-lifetimes-and-scope) |

## JavaScript interop

| Mistake | Fix | See |
|---|---|---|
| Calling `IJSRuntime` in static SSR (no circuit, no WebAssembly) | Interop needs an interactive component after first render; in static SSR use plain scripts | [js-interop.md](components/js-interop.md#when-interop-is-allowed) |
| Wrong module path: `import("./chart.js")` for a collocated file | Collocated: `./Components/Pages/Chart.razor.js` (static web asset path); from a Razor class library: `./_content/{PackageId}/...` | [js-interop.md](components/js-interop.md#isolation-modules-and-collocated-files) |
| Page `<script>` inside a component, or a script that runs once and breaks after enhanced navigation (`.NET 8+`) | Use JS initializers or a module imported from `OnAfterRenderAsync`; re-run logic on the `enhancedload` event | [js-interop.md](components/js-interop.md#scripts-with-static-ssr-and-enhanced-navigation) |
| Large byte arrays or payloads through interop on Interactive Server | `HubOptions.MaximumReceiveMessageSize` is 32 KB by default; stream instead | [js-interop.md](components/js-interop.md#byte-arrays-and-streams) |

## Routing and navigation

| Mistake | Fix | See |
|---|---|---|
| Two components (or two Razor Pages) with the same route template: ambiguous match at runtime | Make templates unique; use constraints (`{id:int}`) to disambiguate | [routing-navigation.md](components/routing-navigation.md#route-templates) |
| Catching `NavigationException`, or expecting code after `NavigateTo` not to run in static SSR | `NavigateTo` throws by design to stop the request; let it propagate. `.NET 10`: `BlazorDisableThrowNavigationException` changes this (the Blazor Web App template sets it) so code continues | [routing-navigation.md](components/routing-navigation.md#navigationmanager) |
| `NavigateTo(url, forceLoad: true)` as a habit | It forces a full page load and drops interactive state and enhanced navigation. Use it only to leave client routing or to re-enter static SSR | [routing-navigation.md](components/routing-navigation.md#enhanced-navigation-interplay) |
| Interactive Server island on a statically routed page shows data for the previous address after a link click during circuit startup (`NavigationManager.Uri` is stale) | `<body data-enhance-nav="false">` so each link click is a full page load and the circuit starts at the browser's address | [routing-navigation.md](components/routing-navigation.md#enhanced-navigation-interplay) |
| Routable components in `.Client` not found by server routing | `MapRazorComponents<App>().AddAdditionalAssemblies(...)` and `Router AdditionalAssemblies` | [routing-navigation.md](components/routing-navigation.md#router-and-routesrazor) |
| Optional root route `@page "/{slug?}"` captures `app.styles.css` | Add `:nonfile`: `@page "/{slug:nonfile?}"` | [routing-navigation.md](components/routing-navigation.md#route-constraints) |
| Custom not-found UI through a router `<NotFound>` fragment (`.NET 10` docs show only `NotFoundPage`) | Use `NotFoundPage="typeof(Pages.NotFound)"` and `NavigationManager.NotFound()` | [routing-navigation.md](components/routing-navigation.md#not-found-handling) |
| `NavLinkMatch.All` assumed to compare the query string (`.NET 10` ignores query and fragment) | Override `ShouldMatch` in a `NavLink` subclass if you need the old behavior | [routing-navigation.md](components/routing-navigation.md#navlink) |
| Redirecting to a user-supplied URL | Validate with `RedirectHttpResult.IsLocalUrl` (`.NET 10`) or use `LocalRedirect` | [filters-security-conventions.md](pages-and-views/filters-security-conventions.md#xss-and-output-encoding) |

## Security

| Mistake | Fix | See |
|---|---|---|
| `MarkupString` or `Html.Raw` on user, database or API text | Let Razor encode; if raw HTML is unavoidable, sanitize with an allow-list sanitizer first | [security.md](components/security.md#xss-and-raw-markup) |
| Trusting WebAssembly code: client-side `[Authorize]`, hidden buttons, secrets or keys in `.Client` | UI checks are cosmetic. Authorize in the API or service; keep secrets on the server | [security.md](components/security.md#trust-models) |
| `[Authorize]` on a child component (ignored) or router `NotAuthorized` content in static SSR (never shown) | Use `AuthorizeView`, or authorize with middleware, endpoint metadata and the service layer | [security.md](components/security.md#static-ssr-limits) |
| Serializing all claims to WebAssembly for convenience | Send only the claims the client needs (`SerializeAllClaims` is opt-in, `.NET 9+`) | [security.md](components/security.md#webassembly-and-auto-authentication-state) |
| MVC POST actions without `[ValidateAntiForgeryToken]` or a global auto-validate filter | Razor Pages validate automatically; add the filter for MVC. For OWASP-level review see [security-owasp.md](security-owasp.md) | [model-binding-forms-validation.md](pages-and-views/model-binding-forms-validation.md#antiforgery) |
| A permission-gated nav link treated as access control, or shown while the permission lookup is pending | Hiding a link protects nothing: the page and the API check the permission; keep gated entries hidden until the lookup succeeds | [security.md](components/security.md#permission-gated-navigation) |
| A BFF forwarder that passes the browser's `Cookie` or `Authorization` header to the API | Forward an allow-list of headers and let the forwarder set `Authorization` | [security.md](components/security.md#hardening-the-bff-forwarder) |

## Performance

| Mistake | Fix | See |
|---|---|---|
| Rendering thousands of rows or cards with `@foreach` | `Virtualize` (fixed item height) or `QuickGrid` with paging; one item source only, `Items` or `ItemsProvider`, never both | [performance.md](components/performance.md#lists-key-virtualize-quickgrid) |
| `Virtualize` items with varying heights or a layout that is not a single vertical stack | Keep items identical in height; inside `<tbody>` set `SpacerElement="tr"` | [performance.md](components/performance.md#lists-key-virtualize-quickgrid) |
| Whole-page re-renders from one parent field change: big render trees, many child components with complex parameters | Split components, pass primitives or immutable models, override `ShouldRender` where profiled | [performance.md](components/performance.md#avoid-unnecessary-rerenders) |
| `@oninput` or `@onmousemove` handlers on Interactive Server hitting the network on every event | Debounce or throttle, or use `@bind:after` on `onchange` | [performance.md](components/performance.md#events-throttling-and-debouncing) |
| Shipping WebAssembly without trimming checks, or AOT without measuring size | Measure the download; AOT is faster at runtime but larger on the wire | [webassembly-aot-trimming.md](components/webassembly-aot-trimming.md#common-trim-pitfalls) |
| Optimizing without a measurement (`ShouldRender` overrides, premature virtualization) | Profile first. `@key` has a small cost: use it where preserving state or focus matters (lists that reorder, insert or delete) | [performance.md](components/performance.md#measure-first) |

## Razor Pages

| Mistake | Fix | See |
|---|---|---|
| `asp-page-handler="OnPostDelete"` or the full method name | The handler name omits `On{Verb}` and `Async`: `OnPostDeleteAsync` is `asp-page-handler="Delete"` | [pages-fundamentals.md](pages-and-views/pages-fundamentals.md#handler-methods) |
| `[BindProperty]` expected on GET: the property stays default | Add `SupportsGet = true` only for properties that are safe to take from the URL, and validate them | [pages-fundamentals.md](pages-and-views/pages-fundamentals.md#pitfalls) |
| No post-redirect-get: returning `Page()` after a successful POST re-submits on refresh | `return RedirectToPage("./Index");` on success; return `Page()` (not a redirect) on validation failure so `ModelState` survives | [model-binding-forms-validation.md](pages-and-views/model-binding-forms-validation.md#redirect-after-post-and-tempdata) |
| `@page` not the first directive, or a `.cshtml` file without `@page` expected to be routable | `@page` first; without it the file is a view | [pages-fundamentals.md](pages-and-views/pages-fundamentals.md#pitfalls) |
| Binding a full entity with `[BindProperty]` (overposting) | Bind an input model or list properties with `[BindProperty]` selectively | [model-binding-forms-validation.md](pages-and-views/model-binding-forms-validation.md#model-binding) |
| File upload form without `enctype="multipart/form-data"`: `IFormFile` is `null` | Add the attribute (the form tag helper does not add it) | [model-binding-forms-validation.md](pages-and-views/model-binding-forms-validation.md#file-uploads) |
| `asp-page="Details"` from a page in another folder: relative names resolve against the current folder | Use the rooted path `asp-page="/Orders/Details"` | [pages-fundamentals.md](pages-and-views/pages-fundamentals.md#pitfalls) |

## MVC views and partials

| Mistake | Fix | See |
|---|---|---|
| `ViewBag.Titel` typo: renders empty with no compile error | Prefer a strongly typed `@model` or view model; keep `ViewData` for layout bits like the title | [mvc-views.md](pages-and-views/mvc-views.md#viewdata-viewbag-and-tempdata) |
| `@Html.Partial("_X")` or `Html.RenderPartial` (sync): deadlock risk, analyzer `MVC1000` | `<partial name="_X" model="Model" />` or `await Html.PartialAsync("_X")` | [layouts-partials-view-components.md](pages-and-views/layouts-partials-view-components.md#partial-views) |
| Partial name resolved against the wrong folder, or wrong casing (works on Windows, fails on Linux) | Name without extension uses the search order (caller folder, parents, `Shared`); a name with an extension is relative to the caller; match case exactly | [mvc-views.md](pages-and-views/mvc-views.md#view-discovery) |
| `@section Scripts` inside a partial or view component: the layout never sees it | Sections are visible only to the file that defines them; define them in the page or view | [layouts-partials-view-components.md](pages-and-views/layouts-partials-view-components.md#pitfalls) |
| `asp-*` attributes or `<partial>` render literally | `@addTagHelper *, Microsoft.AspNetCore.Mvc.TagHelpers` in `_ViewImports.cshtml` | [tag-helpers.md](pages-and-views/tag-helpers.md#scope-and-opt-out) |
| Reading `TempData` twice, or on the same request that set it | The first read removes the value; use `Peek` or `Keep` | [mvc-views.md](pages-and-views/mvc-views.md#viewdata-viewbag-and-tempdata) |

## CSS isolation and assets

| Mistake | Fix | See |
|---|---|---|
| Parent `.razor.css` rule not styling the child component's elements | Scoped CSS applies to the component's own elements; reach child markup with `::deep` under a wrapper element | [layouts-styling-assets.md](components/layouts-styling-assets.md#css-isolation) |
| `::deep` on a component with no wrapper element | Add a root element to scope from: `.wrapper ::deep h3 { }` | [layouts-styling-assets.md](components/layouts-styling-assets.md#css-isolation) |
| Scoped stylesheet bundle (`{Assembly}.styles.css`) not linked in the root component | Link it, using `@Assets["{Assembly}.styles.css"]` in a Web App (`.NET 9+`) | [layouts-styling-assets.md](components/layouts-styling-assets.md#fingerprinting-importmap-and-preloading) |
| Hard-coded asset URLs after switching to `MapStaticAssets` (`.NET 9+`): stale or missing fingerprinted files | Use `@Assets["..."]` in components and the link and script tag helpers in pages | [layouts-styling-assets.md](components/layouts-styling-assets.md#fingerprinting-importmap-and-preloading) |
| Status shown by color alone, or white text assumed readable on every status fill | Add a second cue (a text label preferred); measure each role's contrast text on its fill; never draw text in a status color below 4.5:1 | [accessibility.md](accessibility.md#color-contrast-and-css-isolation) |
| A component library that hard-codes colors or fonts | Take the look from the framework's parameters and CSS custom properties with neutral fallbacks | [layouts-styling-assets.md](components/layouts-styling-assets.md#theming-contract-of-a-component-library) |

## Sources

- [ASP.NET Core Blazor render modes](https://learn.microsoft.com/en-us/aspnet/core/blazor/components/render-modes?view=aspnetcore-10.0)
- [Prerender ASP.NET Core Razor components](https://learn.microsoft.com/en-us/aspnet/core/blazor/components/prerender?view=aspnetcore-10.0)
- [ASP.NET Core Blazor prerendered state persistence](https://learn.microsoft.com/en-us/aspnet/core/blazor/state-management/prerendered-state-persistence?view=aspnetcore-10.0)
- [ASP.NET Core Blazor data binding](https://learn.microsoft.com/en-us/aspnet/core/blazor/components/data-binding?view=aspnetcore-10.0)
- [ASP.NET Core Blazor forms overview](https://learn.microsoft.com/en-us/aspnet/core/blazor/forms/?view=aspnetcore-10.0)
- [ASP.NET Core Blazor routing](https://learn.microsoft.com/en-us/aspnet/core/blazor/fundamentals/routing?view=aspnetcore-10.0)
- [ASP.NET Core Blazor globalization and localization](https://learn.microsoft.com/en-us/aspnet/core/blazor/globalization-localization?view=aspnetcore-10.0)
- [ASP.NET Core Razor component virtualization](https://learn.microsoft.com/en-us/aspnet/core/blazor/components/virtualization?view=aspnetcore-10.0)
- [ASP.NET Core Blazor state management using protected browser storage](https://learn.microsoft.com/en-us/aspnet/core/blazor/state-management/protected-browser-storage?view=aspnetcore-10.0)
- [Integrate ASP.NET Core Razor components with MVC or Razor Pages](https://learn.microsoft.com/en-us/aspnet/core/blazor/components/integration?view=aspnetcore-10.0)
- [Component Tag Helper in ASP.NET Core](https://learn.microsoft.com/en-us/aspnet/core/mvc/views/tag-helpers/built-in/component-tag-helper?view=aspnetcore-10.0)
- [Partial views in ASP.NET Core](https://learn.microsoft.com/en-us/aspnet/core/mvc/views/partial?view=aspnetcore-10.0)
- [Diagnostic code analysis in ASP.NET Core apps](https://learn.microsoft.com/en-us/aspnet/core/diagnostics/code-analysis?view=aspnetcore-10.0)
- [What's new in ASP.NET Core 10](https://learn.microsoft.com/en-us/aspnet/core/release-notes/aspnetcore-10.0?view=aspnetcore-10.0)
- [Enhanced navigation during circuit startup not delivered to the circuit (dotnet/aspnetcore issue)](https://github.com/dotnet/aspnetcore/issues/70391)
- [Migrate from ASP.NET Core in .NET 7 to .NET 8](https://learn.microsoft.com/en-us/previous-versions/aspnet/core/migration/70-to-80?view=aspnetcore-9.0)

Verified against ASP.NET Core 10.0 documentation (.NET SDK 10.0.100) on 2026-12-02.
