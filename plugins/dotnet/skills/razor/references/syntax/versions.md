# Razor and Blazor features by release

Cross-file index: which release added each Razor, Razor Pages, MVC view and Blazor feature, which file covers it, and what
`.cshtml` and `.razor` can each do.

Applies to: .NET Core 2.0 - .NET 10 (ASP.NET Core 10)

## Contents

- [Release timeline](#release-timeline)
- [Razor language version](#razor-language-version)
- [Capability table: .cshtml vs .razor](#capability-table-cshtml-vs-razor)
- [Native AOT and trimming](#native-aot-and-trimming)
- [Choosing the file kind](#choosing-the-file-kind)
- [Sources](#sources)

## Release timeline

Tags such as `.NET 8+` mean "introduced in that release, still available". Never use a feature above the project's
target framework.

### ASP.NET Core 2.x and 3.x

| Release | Feature | Covered in |
|---|---|---|
| 2.0 | Razor Pages (`@page`, `PageModel`, handlers) | [pages-fundamentals.md](../pages-and-views/pages-fundamentals.md) |
| 2.1 | Razor Pages route and app conventions, authorization conventions | [filters-security-conventions.md](../pages-and-views/filters-security-conventions.md) |
| 3.0 | Blazor Server: Razor components (`.razor`) | [directives-and-directive-attributes.md](directives-and-directive-attributes.md) |
| 3.0 | `@code` / `@functions`, `@bind`, `@on{EVENT}`, `@key`, `@ref`, `@attributes` | [directives-and-directive-attributes.md](directives-and-directive-attributes.md) |
| 3.0 | Razor runtime compilation moved to an opt-in package | [pages-fundamentals.md](../pages-and-views/pages-fundamentals.md) |
| 3.2 | Blazor WebAssembly (standalone) | [../components/render-modes-and-hosting.md](../components/render-modes-and-hosting.md) |

### .NET 5 to .NET 7

| Release | Feature | Covered in |
|---|---|---|
| `.NET 5` | `@preservewhitespace` directive | [syntax.md](syntax.md) |
| `.NET 5` | `<component>` tag helper in hosted WebAssembly solutions | [layouts-partials-view-components.md](../pages-and-views/layouts-partials-view-components.md) |
| `.NET 5` | `Virtualize`, `InputFile`, CSS isolation, JS isolation (modules) | [../components/performance.md](../components/performance.md) |
| `.NET 6` | Custom event arguments, `[EventHandler]` | [directives-and-directive-attributes.md](directives-and-directive-attributes.md) |
| `.NET 6` | WebAssembly AOT compilation (`RunAOTCompilation`) | [../components/webassembly-aot-trimming.md](../components/webassembly-aot-trimming.md) |
| `.NET 6` | `<persist-component-state />` tag helper, `PersistentComponentState` | [layouts-partials-view-components.md](../pages-and-views/layouts-partials-view-components.md) |
| `.NET 6` | Minimal hosting (`WebApplication`) replaces `Startup` in templates | [pages-fundamentals.md](../pages-and-views/pages-fundamentals.md) |
| `.NET 7` | `@bind:after`, `@bind:get` / `@bind:set` | [directives-and-directive-attributes.md](directives-and-directive-attributes.md) |

### .NET 8 (Blazor Web App)

| Feature | Covered in |
|---|---|
| `.NET 8+` Blazor Web App: static SSR, interactive Server, WebAssembly, Auto | [../components/render-modes-and-hosting.md](../components/render-modes-and-hosting.md) |
| `.NET 8+` `@rendermode` directive and directive attribute | [directives-and-directive-attributes.md](directives-and-directive-attributes.md) |
| `.NET 8+` `@formname`, `[SupplyParameterFromForm]`, `AntiforgeryToken` component | [../components/forms-binding-validation.md](../components/forms-binding-validation.md) |
| `.NET 8+` Enhanced navigation and form handling | [../components/render-modes-and-hosting.md](../components/render-modes-and-hosting.md) |
| `.NET 8+` Streaming rendering for static SSR | [../components/render-modes-and-hosting.md](../components/render-modes-and-hosting.md) |
| `.NET 8+` `SectionOutlet` / `SectionContent` components | [../components/layouts-styling-assets.md](../components/layouts-styling-assets.md) |
| `.NET 8+` `QuickGrid`, `Virtualize` empty content | [../components/performance.md](../components/performance.md) |
| `.NET 8+` Keyed services via `[Inject(Key = "...")]`, `HttpContext` cascading parameter | [../components/fundamentals.md](../components/fundamentals.md) |
| `.NET 8+` `[Parameter]` no longer required for `[SupplyParameterFromQuery]` | [../components/routing-navigation.md](../components/routing-navigation.md) |
| `.NET 8+` Blazor Web Apps persist registered prerender state automatically (the persist tag helper is no longer needed there) | [../components/state-and-persistence.md](../components/state-and-persistence.md) |
| `.NET 8+` WebAssembly: Jiterpreter, AOT SIMD and exception handling, Webcil packaging | [../components/webassembly-aot-trimming.md](../components/webassembly-aot-trimming.md) |
| `.NET 8+` Native AOT for Minimal APIs and gRPC (not for MVC, Razor Pages or Blazor Server) | [Native AOT and trimming](#native-aot-and-trimming) |

### .NET 9

| Feature | Covered in |
|---|---|
| `.NET 9+` `MapStaticAssets()` and `.WithStaticAssets()` for Razor Pages, MVC and Blazor | [mvc-views.md](../pages-and-views/mvc-views.md) |
| `.NET 9+` Detect rendering location, interactivity and assigned render mode at runtime | [../components/render-modes-and-hosting.md](../components/render-modes-and-hosting.md) |
| `.NET 9+` Add static SSR pages to a globally interactive Blazor Web App | [../components/render-modes-and-hosting.md](../components/render-modes-and-hosting.md) |
| `.NET 9+` Constructor injection in components | [../components/fundamentals.md](../components/fundamentals.md) |
| `.NET 9+` Improved server reconnection UX, WebSocket compression for interactive Server | [../components/errors-diagnostics.md](../components/errors-diagnostics.md) |
| `.NET 9+` Simplified authentication-state serialization for Blazor Web Apps | [../components/security.md](../components/security.md) |
| `.NET 9+` `QuickGrid` `OverscanCount`, `InputNumber` `type="range"` | [../components/performance.md](../components/performance.md) |
| `.NET 9+` Templates use Bootstrap 5.3.3, jQuery 3.7.1, jQuery Validation 1.21.0 | [model-binding-forms-validation.md](../pages-and-views/model-binding-forms-validation.md) |

### .NET 10

| Feature | Covered in |
|---|---|
| `.NET 10` `[PersistentState]` attribute, `PersistentComponentStateSerializer<T>` | [../components/state-and-persistence.md](../components/state-and-persistence.md) |
| `.NET 10` Circuit state persistence (resume sessions after disconnects) | [../components/state-and-persistence.md](../components/state-and-persistence.md) |
| `.NET 10` `Router` `NotFoundPage`, `NavigationManager.NotFound` | [../components/routing-navigation.md](../components/routing-navigation.md) |
| `.NET 10` `NavLinkMatch.All` ignores query string and fragment | [../components/routing-navigation.md](../components/routing-navigation.md) |
| `.NET 10` Improved form validation: `AddValidation()`, `[ValidatableType]`, `[SkipValidation]` | [../components/forms-binding-validation.md](../components/forms-binding-validation.md) |
| `.NET 10` `InputHidden` form input | [../components/forms-binding-validation.md](../components/forms-binding-validation.md) |
| `.NET 10` `ReconnectModal` template component | [../components/errors-diagnostics.md](../components/errors-diagnostics.md) |
| `.NET 10` `blazor.web.js` served as a fingerprinted static asset; standalone WebAssembly fingerprinting | [../components/layouts-styling-assets.md](../components/layouts-styling-assets.md) |
| `.NET 10` `ResourcePreloader` component, boot config inlined into `dotnet.js` | [../components/performance.md](../components/performance.md) |
| `.NET 10` `HttpClient` response streaming on by default in WebAssembly (`WasmEnableStreamingResponse` opts out) | [../components/webassembly-aot-trimming.md](../components/webassembly-aot-trimming.md) |
| `.NET 10` JS interop: `InvokeConstructorAsync`, `GetValueAsync`, `SetValueAsync` | [../components/js-interop.md](../components/js-interop.md) |
| `.NET 10` Blazor metrics and tracing; WebAssembly profiling counters | [../components/errors-diagnostics.md](../components/errors-diagnostics.md) |
| `.NET 10` `public partial class Program` generated for integration tests | [testing.md](../pages-and-views/testing.md) |
| `.NET 10` Razor runtime compilation is obsolete (prefer Hot Reload) | [pages-fundamentals.md](../pages-and-views/pages-fundamentals.md) |
| `.NET 10` `RedirectHttpResult.IsLocalUrl` open-redirect helper | [filters-security-conventions.md](../pages-and-views/filters-security-conventions.md) |

## Razor language version

- The Razor language version is **derived from the target framework**. An explicit `<RazorLangVersion>` is only for Razor
  SDK class libraries or the rare app that needs a version other than the inferred one.
- Valid values are `Latest` or a version in the range `1.0` to the current major, for example `10.0`. An invalid value fails
  the build; the error lists `Latest` and the valid range.
- The Razor language version is tightly coupled to the runtime it ships with. Pinning a version the SDK does not support
  is unsupported and can break the build.

```xml
<PropertyGroup>
  <!-- Normally omit. Set only when the inferred version is wrong for this project. -->
  <RazorLangVersion>Latest</RazorLangVersion>
</PropertyGroup>
```

## Capability table: .cshtml vs .razor

| Capability | `.cshtml` (Pages, MVC views) | `.razor` (components) |
|---|---|---|
| Tag helpers (`asp-*`, `<partial>`, `<vc:...>`) | Yes | **No**: tag helpers are not supported in Razor components |
| Directive attributes (`@bind`, `@on...`, `@key`, `@ref`, `@attributes`, `@formname`) | No | Yes |
| `@model` | Yes (`RazorPage<TModel>`) | No (use parameters) |
| `@code` | No | Yes (alias of `@functions`, preferred) |
| `@functions` | Yes | Yes (prefer `@code`) |
| `@section` / `RenderSection` | Yes | No (`.NET 8+`: `SectionOutlet` and `SectionContent` components) |
| Layouts | `Layout` property, `_Layout.cshtml`, `RenderBody()` | `@layout`, `LayoutComponentBase`, `@Body` |
| Partials | `<partial>`, `Html.PartialAsync` | No (extract a component) |
| View components | Yes (`Component.InvokeAsync`, `<vc:...>`) | No (use components) |
| Components | `<component>` tag helper only | Native `<MyComponent />` |
| `@rendermode` | No (the `<component>` tag helper has a `render-mode` attribute) | `.NET 8+` |
| `@inject` | Yes | Yes |
| `@inherits` / `@implements` / `@namespace` / `@attribute` / `@using` | Yes | Yes |
| `@page` | Marks a Razor Page, must be the first directive | Marks a routable component |
| `@typeparam` | No | Yes (with `where` constraints) |
| `@preservewhitespace` | No | `.NET 5+` |
| `await` inside markup expressions | Yes | **No** (compiler error; use `OnInitializedAsync`) |
| Mixed C# and markup in an attribute value (`Title="a @b"`) | Yes for HTML attributes | **No** for component parameters (error: "complex content") |
| Templated delegates (`@<p>...</p>`) | `Func<dynamic, object>` / `IHtmlContent` | `RenderFragment` / `RenderFragment<T>` |
| JS interop | Plain `<script>` | `IJSRuntime` (interactive only) |
| Streaming rendering | No equivalent feature | `.NET 8+` static SSR streaming rendering |
| Prerendering | Always server HTML; `<component>` tag helper can prerender components | Default for interactive modes `.NET 8+` |
| Output encoding | HTML-encoded unless `IHtmlContent` | HTML-encoded unless `MarkupString` |
| Compiles to | Class derived from `RazorPage<TModel>` (views) or `Page` (Razor Pages) | Class derived from `ComponentBase` |

Rules:

- Never mix the two syntaxes in one file. A `.razor` file has no tag helpers; a `.cshtml` file has no `@code`.
- Pages and views can host components; the converse is false. Components cannot use partial views or sections.
- Rendering an interactive component from a page needs a render mode on the `<component>` tag helper; see
  [layouts-partials-view-components.md](../pages-and-views/layouts-partials-view-components.md).

## Native AOT and trimming

Checked against the ASP.NET Core Native AOT compatibility table. The .NET 9 and .NET 10 tables are identical; the .NET 8
table agrees on MVC and Blazor Server, lists SignalR as not supported and has no OData row.

| Feature | Native AOT |
|---|---|
| MVC (controllers and views) | Not supported |
| Blazor Server (interactive Server rendering uses the same server runtime) | Not supported |
| Razor Pages | **Not listed** in the table. It is built on the MVC stack and the page lists only Minimal APIs, gRPC and worker services as supported app types: treat as unsupported |
| Minimal APIs | Partial |
| SignalR | Partial (`.NET 9+`; not supported in .NET 8) |
| Session, SPA, OData, authentication other than JWT | Not supported |
| gRPC, JWT, CORS, HealthChecks, HttpLogging, Localization, OutputCaching, RateLimiting, ResponseCaching, ResponseCompression, StaticFiles, WebSockets | Supported |

Platform statements:

- The Web API (Native AOT) template "uses Minimal APIs only, as MVC isn't yet compatible with Native AOT".
- Native AOT is enabled with `PublishAot`. That property is for server apps and is irrelevant to `.cshtml` or Blazor Server.
- **Blazor WebAssembly** does not use `PublishAot`. It supports **WebAssembly AOT compilation** (`RunAOTCompilation`, needs
  the `wasm-tools` workload, performed only on publish) and **IL trimming** on a Release publish.
- AOT-compiled WebAssembly apps are generally about twice the size of their IL versions; AOT trades download size for
  runtime speed. `.NET 8+` can trim IL after AOT compilation.
- Razor views (`.cshtml`) are compiled at build time by the Razor SDK; precompilation is unrelated to Native AOT.

| File or hosting model | Native AOT | Trimming / WebAssembly AOT |
|---|---|---|
| `.cshtml` in MVC or Razor Pages | Not supported | Server app: not applicable to the WebAssembly settings |
| `.razor` in Blazor Server / interactive Server | Not supported | Not applicable |
| `.razor` in Blazor WebAssembly (standalone or Web App client) | Not used | Trimming on Release publish; optional WebAssembly AOT |

Details, flags and limits: [../components/webassembly-aot-trimming.md](../components/webassembly-aot-trimming.md).

## Choosing the file kind

| Need | Use |
|---|---|
| Server-rendered pages, forms, tag helpers, no client runtime | Razor Pages (`.cshtml`) |
| Controller-driven views, existing MVC app | MVC views (`.cshtml`) |
| Rich interactivity, component model, shared client and server UI | Razor components (`.razor`) |
| One app with both | Razor Pages or MVC plus `<component>` tag helper, or a Blazor Web App |

## Sources

- [Razor syntax reference for ASP.NET Core](https://learn.microsoft.com/en-us/aspnet/core/mvc/views/razor?view=aspnetcore-10.0)
- [ASP.NET Core support for Native AOT](https://learn.microsoft.com/en-us/aspnet/core/fundamentals/native-aot?view=aspnetcore-10.0)
- [Blazor WebAssembly build tools and AOT compilation](https://learn.microsoft.com/en-us/aspnet/core/blazor/webassembly-build-tools-and-aot?view=aspnetcore-10.0)
- [What's new in ASP.NET Core 10](https://learn.microsoft.com/en-us/aspnet/core/release-notes/aspnetcore-10.0?view=aspnetcore-10.0)
- [What's new in ASP.NET Core 9](https://learn.microsoft.com/en-us/aspnet/core/release-notes/aspnetcore-9.0?view=aspnetcore-9.0)
- [What's new in ASP.NET Core 8](https://learn.microsoft.com/en-us/aspnet/core/release-notes/aspnetcore-8.0?view=aspnetcore-8.0)
- [ASP.NET Core Razor SDK](https://learn.microsoft.com/en-us/aspnet/core/razor-pages/sdk?view=aspnetcore-10.0)
- [Razor file compilation in ASP.NET Core](https://learn.microsoft.com/en-us/aspnet/core/mvc/views/view-compilation?view=aspnetcore-10.0)

Verified against ASP.NET Core 10.0 documentation (.NET SDK 10.0.100) on 2026-12-02.
