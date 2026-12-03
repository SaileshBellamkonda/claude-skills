# Razor and Blazor decision guides

Decision tables for the recurring choices: UI framework, render mode, interactivity scope, reuse mechanism, state persistence, forms, JS interop, grids and CSS.

Applies to: ASP.NET Core 6-10 (render modes and Web App choices need .NET 8+)

## Contents

- [Quick defaults](#quick-defaults)
- [Razor Pages vs MVC vs Blazor](#razor-pages-vs-mvc-vs-blazor)
- [Render mode](#render-mode)
- [Per-page vs global interactivity](#per-page-vs-global-interactivity)
- [Component, partial view, view component, tag helper or layout](#component-partial-view-view-component-tag-helper-or-layout)
- [State persistence](#state-persistence)
- [Forms](#forms)
- [JavaScript interop vs pure .NET](#javascript-interop-vs-pure-net)
- [QuickGrid, Virtualize or a third-party grid](#quickgrid-virtualize-or-a-third-party-grid)
- [CSS isolation vs global CSS](#css-isolation-vs-global-css)
- [Performance defaults](#performance-defaults)
- [Sources](#sources)

Project conventions beat these defaults: if the app already uses a framework, render mode or CSS approach, extend it
rather than introduce a second one. Obsolete choices are in [deprecations.md](deprecations.md); moving between choices is
in [migration.md](migration.md).

## Quick defaults

| Situation | Default |
|---|---|
| New web UI, any interactivity | Blazor Web App (the official recommendation for new UI), per-page interactivity, `InteractiveServer` first |
| Content, forms, dashboards read mostly | Static SSR pages (no render mode), enhanced navigation, streaming rendering for slow data |
| Existing Razor Pages or MVC app needing a rich widget | Keep the app; embed a component with the `<component>` tag helper |
| Offline or static hosting required | Standalone Blazor WebAssembly (PWA), no server dependency |
| Unsure between Server and WebAssembly | Interactive Server for small payload and full .NET API; move to WebAssembly or Auto only for client offload, static hosting, offline (standalone PWA) or very high user counts |

## Razor Pages vs MVC vs Blazor

| Option | Choose when | Avoid when | Link |
|---|---|---|---|
| **Razor Pages** | Page-per-URL server-rendered UI; forms and CRUD; code kept next to the page; no client runtime wanted | Heavy shared controller logic across many views; rich client-side interactivity per page | [pages-fundamentals.md](pages-and-views/pages-fundamentals.md) |
| **MVC views** | Existing MVC app; controllers shared with APIs; many routes per action; view selection logic | New page-focused UI (Razor Pages is simpler); cross-cutting interactivity | [mvc-views.md](pages-and-views/mvc-views.md) |
| **Blazor Web App, static SSR only** | New server-rendered UI with component reuse and the option to add interactivity later; forms through `EditForm` | The team needs tag helpers or `@section` (not available in `.razor`) | [render-modes-and-hosting.md](components/render-modes-and-hosting.md) |
| **Blazor Web App with interactivity** | Rich UI in C#, shared client and server component code, mix of static and interactive pages | Pure content sites (use static SSR); very latency-sensitive UIs under Server mode on poor networks | [render-modes-and-hosting.md](components/render-modes-and-hosting.md#render-modes) |
| **Standalone Blazor WebAssembly** | Static hosting or CDN, offline PWA, no server rendering or SEO need | SEO-critical first paint; secrets or private logic in the app; tight download budgets | [render-modes-and-hosting.md](components/render-modes-and-hosting.md#standalone-blazor-webassembly) |
| **Razor Pages or MVC plus `<component>`** | Add interactive islands to an existing app; prerender components in pages | A new app (start with a Web App); passing delegates or child content into components (not supported by the tag helper) | [layouts-partials-view-components.md](pages-and-views/layouts-partials-view-components.md#razor-components-in-pages-and-views) |
| **JavaScript SPA (React, Angular, Vue)** | The team already owns the JS stack; need ecosystem libraries | The goal is C# end to end; shared server and client code | [Choose an ASP.NET Core UI](https://learn.microsoft.com/en-us/aspnet/core/tutorials/choose-web-ui?view=aspnetcore-10.0) |

File kinds follow the choice: `.cshtml` for Razor Pages and MVC, `.razor` for Blazor
([versions.md](syntax/versions.md#choosing-the-file-kind)). Razor Pages and MVC coexist with Blazor in one app.

## Render mode

Blazor Web App only (`.NET 8+`). Every component renders statically unless a mode is applied; interactive modes prerender by
default. A subtree has one interactive mode.

| Mode | Choose when | Avoid when | Link |
|---|---|---|---|
| **Static SSR** (no render mode) | Content, SEO, forms, anything without live UI; cheapest on the server (no circuit) and the client (no bundle) | Handlers, `@bind`, JS interop, timers, live updates are needed | [render-modes-and-hosting.md](components/render-modes-and-hosting.md#static-ssr-pages-in-an-interactive-app) |
| **Interactive Server** | Small payload and fast first load; full .NET API; code and secrets stay on the server; internal tools; the default interactive choice | Offline use; very large concurrent user counts without sizing; high-latency networks with chatty UI events; client-side compute offload | [performance.md](components/performance.md#interactive-server-scaling) |
| **Interactive WebAssembly** | Offload work to clients; works after the server goes away (standalone); heavy client-side UI | Big first-download budget concerns; code must stay private (it is visible to users); needs APIs outside the browser's .NET subset | [webassembly-aot-trimming.md](components/webassembly-aot-trimming.md) |
| **Interactive Auto** | Fast first load now (Server), later WebAssembly speed once the bundle is cached; mixed audiences | Components that cannot run on both server and client (they must live in `.Client` and tolerate both); teams that cannot test two runtimes | [render-modes-and-hosting.md](components/render-modes-and-hosting.md#render-modes) |

Trade-offs at a glance:

| Mode | Latency per interaction | Server cost | Works offline | Initial payload |
|---|---|---|---|---|
| Static SSR | Full request, or enhanced navigation | Request only; no per-user state | No | HTML only |
| Interactive Server | A network hop for every event | Memory and a SignalR connection per circuit | No (connection loss stops interactivity) | Small; no .NET runtime download |
| Interactive WebAssembly | Local (UI thread in the browser) | Static files only | Standalone apps can (PWA) | Largest: runtime plus app (AOT trades size for speed) |
| Interactive Auto | Server first, then local | Circuit until the bundle is ready | Not designed for it; use a standalone WebAssembly PWA | Server first, bundle downloads in the background |

Mode facts that change choices:

- Auto decides once per component instance; it never switches a component already on the page and prefers the mode of
  interactive components already present.
- Prerendering runs `OnInitializedAsync` twice and adds the server-registration burden for WebAssembly and Auto
  components; turn it off per mode with `new InteractiveServerRenderMode(prerender: false)` when it costs more than it gives
  ([state-and-persistence.md](components/state-and-persistence.md#persistent-component-state-across-prerender)).
- Server mode needs server resources for every connection and its state, so size for concurrent users and plan for
  reconnection ([errors-diagnostics.md](components/errors-diagnostics.md#reconnection-ui)).

## Per-page vs global interactivity

| Option | Choose when | Avoid when | Link |
|---|---|---|---|
| **Per page or component** (no mode on `Routes`; the template default) | Mostly content with a few interactive pages; best first paint and lowest server load; enhanced navigation between static pages | Many pages are interactive anyway; the app needs cascading state from layouts into interactive components | [render-modes-and-hosting.md](components/render-modes-and-hosting.md#applying-a-render-mode) |
| **Global** (`<Routes @rendermode="..." />` plus the same on `HeadOutlet`) | App-like UI where nearly every page is interactive; navigation without page requests (interactive routing, no prerender on internal navigation) | Content and SEO-heavy sites; pages that depend on cookies or the request/response cycle | [render-modes-and-hosting.md](components/render-modes-and-hosting.md#applying-a-render-mode) |
| **Global plus static exceptions** (`[ExcludeFromInteractiveRouting]` on selected pages, `.NET 9+`) | App-like UI with a few request-bound pages such as login or file download | The exceptions outnumber the interactive pages (flip to per-page) | [render-modes-and-hosting.md](components/render-modes-and-hosting.md#static-ssr-pages-in-an-interactive-app) |

Constraints to remember: layouts render statically in per-page apps, so interactive components cannot receive cascading
values from them; with global WebAssembly or Auto, layouts, pages and `Routes` move into the `.Client` project.

## Component, partial view, view component, tag helper or layout

| Option | Choose when | Avoid when | Link |
|---|---|---|---|
| **Layout** (`_Layout.cshtml`, `LayoutComponentBase`) | Shared page chrome: header, nav, footer, scripts | Reusable fragments inside a page (use a partial or component) | [layouts-partials-view-components.md](pages-and-views/layouts-partials-view-components.md#layouts) |
| **Partial view** (`<partial>`) | Pure markup reuse in Razor Pages or MVC with a model and no logic | Code must run to render (use a view component); common layout elements; use from `.razor` (not possible) | [layouts-partials-view-components.md](pages-and-views/layouts-partials-view-components.md#partial-views) |
| **View component** (`<vc:...>`, `Component.InvokeAsync`) | Reusable server-rendered widget with its own logic and data access in Razor Pages or MVC (cart summary, menu) | Interactivity (no events); markup-only reuse | [layouts-partials-view-components.md](pages-and-views/layouts-partials-view-components.md#view-components) |
| **Tag helper** | Server-side behavior on HTML-like tags or attributes (`asp-*`, custom `<email>`); extending markup without logic blocks | `.razor` files (not supported); stateful or interactive UI | [tag-helpers.md](pages-and-views/tag-helpers.md) |
| **Razor component** (`.razor`) | Reusable UI with parameters, events and optional interactivity; shared across render modes | A `.cshtml` page that needs only static markup (use a partial); anything needing partial views or sections inside it (components cannot use them) | [fundamentals.md](components/fundamentals.md) |
| **Component in a page** (`<component>` tag helper) | Interactive island or prerendered widget in an existing page or view | Parameters that are delegates or child content; rendering from a static HTML page | [layouts-partials-view-components.md](pages-and-views/layouts-partials-view-components.md#razor-components-in-pages-and-views) |

Rule of thumb: pages and views can host components, but components cannot use partial views or sections; extract the
partial's logic into a component instead.

## State persistence

| Option | Choose when | Avoid when | Link |
|---|---|---|---|
| **`[PersistentState]` (`.NET 10`) / `PersistentComponentState` (since `.NET 6`)** | Hand data from prerender to the interactive render without refetching or flicker | Sensitive data under WebAssembly or Auto (visible to the browser); data that must survive a refresh or sign-out | [state-and-persistence.md](components/state-and-persistence.md#persistent-component-state-across-prerender) |
| **Circuit state persistence and pause/resume** (`.NET 10`, Interactive Server only; on by default with in-memory storage) | Resume after connection loss, tab throttling or enhanced navigation; free server memory for idle users. Default in-memory store keeps up to 1,000 circuits for two hours; assign a `HybridCache` for multi-server | State is not JSON serializable (cyclic graphs, ORM entities); you need it across a full refresh; non-Server render modes | [state-and-persistence.md](components/state-and-persistence.md#circuit-state-persistence-and-pauseresume) |
| **Scoped service or state container** | State shared by components in one circuit (Server) or one app instance (WebAssembly); cross-component notifications | Data that must survive a lost circuit or refresh; per-user data in singletons or `static` fields | [state-and-persistence.md](components/state-and-persistence.md#state-containers-and-cascading-state) |
| **Browser storage** (`localStorage`, `sessionStorage`, `ProtectedBrowserStorage` on Server) | Small, user-created, per-browser state (drafts, preferences); `sessionStorage` is safer across tabs | Large data (loaded over the network on Server); secrets (user-visible); prerender-time reads (not available then) | [state-and-persistence.md](components/state-and-persistence.md#browser-storage) |
| **URL (route or query parameters)** | Shareable, bookmarkable state: filters, paging, selected item | Sensitive values; large or complex objects | [routing-navigation.md](components/routing-navigation.md#query-string-parameters) |
| **Server cache or database** | Permanent, multi-device state; expensive shared data | Per-keystroke UI state (too chatty) | [state-and-persistence.md](components/state-and-persistence.md#choosing-a-mechanism) |

Persist app state, not UI: component instances and render trees are not serializable; model UI state (expanded nodes) as data.
In Razor Pages and MVC use `TempData` for one-shot messages and the persist tag helper only for embedded components.

## Forms

| Option | Choose when | Avoid when | Link |
|---|---|---|---|
| **Razor Pages or MVC form** (`<form asp-page>`, form tag helper) | Server-rendered app without Blazor; jQuery or native validation; file uploads with `multipart/form-data` | The form needs live component behavior or shared component code | [model-binding-forms-validation.md](pages-and-views/model-binding-forms-validation.md) |
| **Static SSR `EditForm`** (`FormName`, `[SupplyParameterFromForm]`, optional `Enhance`) | Standard create and edit pages; no circuit or bundle; server validation after post | Field-level live validation or dependent controls that need instant client logic (client validation needs a circuit in `.NET 10`) | [forms-binding-validation.md](components/forms-binding-validation.md#static-ssr-forms) |
| **Interactive `EditForm`** (Server or WebAssembly) | Live validation messages, dependent fields, multi-step wizards, autosave | Simple forms (static SSR is cheaper); forms that must work before interactivity loads | [forms-binding-validation.md](components/forms-binding-validation.md#editform-and-editcontext) |
| **Plain HTML `<form>` plus handler** (`@formname`, `<AntiforgeryToken />`) | A single input such as search or a button with a POST | Many fields with validation (use `EditForm`) | [forms-binding-validation.md](components/forms-binding-validation.md#static-ssr-forms) |

All posts need antiforgery (`UseAntiforgery` in Blazor Web Apps; automatic in Razor Pages); validate on the server even if
the client also validates; bind a dedicated input model to avoid overposting.

## JavaScript interop vs pure .NET

| Option | Choose when | Avoid when | Link |
|---|---|---|---|
| **Pure .NET** (components, `@bind`, `EventCallback`, `ElementReference.FocusAsync`) | The behavior is expressible in C#; avoids a second language and the interop boundary | The capability does not exist in .NET or the browser DOM needs direct access | [fundamentals.md](components/fundamentals.md) |
| **`IJSRuntime` with a collocated module** (`IJSObjectReference`) | DOM measurement, focus management beyond `FocusAsync`, clipboard, third-party chart or map libraries | Per-keystroke or per-frame calls on Interactive Server (each call crosses the network); calls during prerender or static SSR | [js-interop.md](components/js-interop.md#isolation-modules-and-collocated-files) |
| **`[JSImport]` and `[JSExport]`** | WebAssembly components with high call volume or typed marshalling | Interactive Server (WebAssembly only) | [js-interop.md](components/js-interop.md#jsimport-and-jsexport) |
| **Plain `<script>` or custom element in a static page** | Progressive enhancement on static SSR pages with no .NET callbacks | The script must call .NET or survive enhanced navigation (use initializers or modules) | [js-interop.md](components/js-interop.md#scripts-with-static-ssr-and-enhanced-navigation) |

Server-to-JS payloads are bounded by the SignalR message size (32 KB receive default); batch calls or stream large data.

## QuickGrid, Virtualize or a third-party grid

| Option | Choose when | Avoid when | Link |
|---|---|---|---|
| **Plain `@foreach` table** | Dozens of rows; no sorting or paging | Hundreds or thousands of rows | [performance.md](components/performance.md#lists-key-virtualize-quickgrid) |
| **`Virtualize<TItem>`** | Long lists of arbitrary markup where only visible items must render; `Items` for in-memory data, `ItemsProvider` to fetch slices on demand | Rows of different heights (items must be identical in height); layouts that are not a single vertical stack; tiny lists | [performance.md](components/performance.md#lists-key-virtualize-quickgrid) |
| **`QuickGrid`** (`Microsoft.AspNetCore.Components.QuickGrid`) | Common tabular scenarios: sortable columns, paging, optional virtualization over `IQueryable` or an `ItemsProvider`; a highly optimized baseline. In a Blazor Web App on `.NET 10` paging and sorting need an interactive render mode | Needs beyond what QuickGrid documents (grouping, inline editing, column reordering, export, tree grids) | [performance.md](components/performance.md#lists-key-virtualize-quickgrid) |
| **Third-party grid** | Rich spreadsheet-like or enterprise grid features; commercial support | Basic lists (extra dependency, bundle size, licensing); WebAssembly size budgets | [performance.md](components/performance.md#webassembly-download-size-and-startup) |

Give rows a `@key` where they reorder, insert or delete (it has a small cost), and page or virtualize server-side data. QuickGrid is tagged `.NET 8+` in
[versions.md](syntax/versions.md); on earlier targets build on `Virtualize`.

## CSS isolation vs global CSS

| Option | Choose when | Avoid when | Link |
|---|---|---|---|
| **CSS isolation** (`Component.razor.css`, bundled as `{Assembly}.styles.css`) | Styles specific to one component; no class-name collisions | Theming, design tokens or utility classes shared everywhere; styling markup you do not own without `::deep` | [layouts-styling-assets.md](components/layouts-styling-assets.md#css-isolation) |
| **`::deep` combinators** | Styling child component output from a parent under a wrapper element | A component with no wrapper element; broad overrides (use global CSS) | [layouts-styling-assets.md](components/layouts-styling-assets.md#css-isolation) |
| **Global CSS** (`app.css`, a CSS framework, design tokens) | Typography, layout, utility classes, theming, third-party component libraries | Component-specific rules that would leak (prefer isolation) | [layouts-styling-assets.md](components/layouts-styling-assets.md#static-assets) |
| **Razor class library assets** (`_content/{PackageId}/...`) | Shared component libraries shipping their own styles and scripts | A single-app project (no packaging overhead) | [layouts-styling-assets.md](components/layouts-styling-assets.md#component-library-assets) |

In a Web App link the isolation bundle with `@Assets["{Assembly}.styles.css"]` (`.NET 9+`) so it is fingerprinted.

## Performance defaults

- Start static: a page without a render mode needs no circuit and ships no component bundle; add interactivity per page or
  component where a handler, `@bind` or live update is required.
- Page or virtualize long lists and always give rows a `@key`
  ([performance.md](components/performance.md#lists-key-virtualize-quickgrid)).
- On Interactive Server every event is a network hop: debounce `@oninput`, keep handlers coarse
  ([performance.md](components/performance.md#events-throttling-and-debouncing)) and size for concurrent circuits
  ([performance.md](components/performance.md#interactive-server-scaling)).
- Measure before choosing WebAssembly or AOT: download size grows
  ([webassembly-aot-trimming.md](components/webassembly-aot-trimming.md)).

## Sources

- [Choose an ASP.NET Core UI](https://learn.microsoft.com/en-us/aspnet/core/tutorials/choose-web-ui?view=aspnetcore-10.0)
- [ASP.NET Core Blazor hosting models](https://learn.microsoft.com/en-us/aspnet/core/blazor/hosting-models?view=aspnetcore-10.0)
- [ASP.NET Core Blazor render modes](https://learn.microsoft.com/en-us/aspnet/core/blazor/components/render-modes?view=aspnetcore-10.0)
- [Prerender ASP.NET Core Razor components](https://learn.microsoft.com/en-us/aspnet/core/blazor/components/prerender?view=aspnetcore-10.0)
- [Tooling for ASP.NET Core Blazor](https://learn.microsoft.com/en-us/aspnet/core/blazor/tooling?view=aspnetcore-10.0)
- [ASP.NET Core Blazor prerendered state persistence](https://learn.microsoft.com/en-us/aspnet/core/blazor/state-management/prerendered-state-persistence?view=aspnetcore-10.0)
- [ASP.NET Core Blazor server-side state management](https://learn.microsoft.com/en-us/aspnet/core/blazor/state-management/server?view=aspnetcore-10.0)
- [ASP.NET Core Blazor state management using protected browser storage](https://learn.microsoft.com/en-us/aspnet/core/blazor/state-management/protected-browser-storage?view=aspnetcore-10.0)
- [ASP.NET Core Blazor forms overview](https://learn.microsoft.com/en-us/aspnet/core/blazor/forms/?view=aspnetcore-10.0)
- [Partial views in ASP.NET Core](https://learn.microsoft.com/en-us/aspnet/core/mvc/views/partial?view=aspnetcore-10.0)
- [Component Tag Helper in ASP.NET Core](https://learn.microsoft.com/en-us/aspnet/core/mvc/views/tag-helpers/built-in/component-tag-helper?view=aspnetcore-10.0)
- [ASP.NET Core Blazor QuickGrid component](https://learn.microsoft.com/en-us/aspnet/core/blazor/components/quickgrid?view=aspnetcore-10.0)
- [ASP.NET Core Razor component virtualization](https://learn.microsoft.com/en-us/aspnet/core/blazor/components/virtualization?view=aspnetcore-10.0)
- [What's new in ASP.NET Core 10](https://learn.microsoft.com/en-us/aspnet/core/release-notes/aspnetcore-10.0?view=aspnetcore-10.0)

Verified against ASP.NET Core 10.0 documentation (.NET SDK 10.0.100) on 2026-12-02.
