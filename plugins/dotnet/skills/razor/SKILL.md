---
name: razor
description: Write, review and modernize Razor markup through .NET 10 - Razor syntax and directives, Razor Pages and MVC views (.cshtml, tag helpers, page models, layouts, partials, view components) and Razor components for Blazor (.razor, parameters, lifecycle, render modes, forms and validation, routing, JS interop, state persistence, WebAssembly AOT and trimming). Use when creating or editing .razor, .cshtml, .razor.cs, .cshtml.cs or .razor.css files, choosing a Blazor render mode, building forms, layouts or components, or checking which .NET version a Razor or Blazor feature needs.
compatibility: Requires .NET SDK 10.0.100 or later (net10.0, ASP.NET Core 10); the helper script is a dotnet run file-based app. Content covers Razor, Razor Pages, MVC views and Blazor through .NET 10. This skill never builds, tests, publishes, packs or restores the user's projects; dotnet run compiles only its own helper script.
metadata:
  min-dotnet-sdk: "10.0.100"
  content-current-to: ".NET 10 / ASP.NET Core 10 (2025-11)"
allowed-tools: Bash(dotnet run --file ${CLAUDE_SKILL_DIR}/scripts/project-info.cs *)
paths:
  - "**/*.razor"
  - "**/*.cshtml"
  - "**/*.razor.cs"
  - "**/*.cshtml.cs"
  - "**/*.razor.css"
---

# Razor, Razor Pages and Razor components

Guidance for Razor markup in both file kinds: `.cshtml` (Razor Pages and MVC views) and `.razor` (Razor components,
Blazor). Load reference files on demand; never load a whole folder.

## Requirements

- .NET SDK **10.0.100+** and ASP.NET Core 10. Features are tagged with the .NET version that introduced them; never
  use one above the project's target framework.
- This skill **never builds, tests, publishes, packs or restores** the user's projects (`dotnet build`, `test`,
  `publish`, `pack`, `restore`), in scripts or on its own initiative; `dotnet run --file` compiles only the helper
  script itself. Compile or test verification belongs to the `msbuild` skill's gated runner when
  that skill is installed; otherwise leave it to the user.

## Workflow

1. **Identify the app shape.** Run
   `dotnet run --file ${CLAUDE_SKILL_DIR}/scripts/project-info.cs -- <project-dir-or-csproj>` (evaluation and file scan only;
   it never builds). If the current directory's `global.json` pins an SDK below 10, run it from
   `${CLAUDE_SKILL_DIR}/scripts` with an absolute project path. It reports the SDK kind, target framework, Razor
   language version, hosting model (Razor Pages, MVC, Blazor Web App, standalone WebAssembly), render modes in use and
   which reference folders apply.
2. **Know the file kind before writing markup.** `.cshtml` uses tag helpers, `@model` and sections; `.razor` uses
   directive attributes, `@code` and components. Check
   [syntax/versions.md](references/syntax/versions.md) for the capability table.
3. **Know the render mode before writing interactive code.** Static server rendering never runs event handlers or
   JS interop; check [components/render-modes-and-hosting.md](references/components/render-modes-and-hosting.md).
4. **Project conventions win.** Existing layouts, `_Imports.razor` and `_ViewImports.cshtml`, CSS approach, folder
   structure and the project's C# style override this skill's defaults. For C# inside Razor, use the `csharp` skill
   when it is installed.
5. **Load only what the task needs** from the routing tables below.

## Always-on rules (defaults; the project overrides them)

- Never mix the file kinds' syntax: no tag helpers or `@model` in `.razor`, no directive attributes or `@code` in
  `.cshtml`.
- Never render untrusted input as raw markup (`MarkupString`, `Html.Raw`); rely on Razor's automatic encoding.
- Keep non-trivial logic in a code-behind partial class (`.razor.cs`) or in the PageModel, not in markup.
- Component parameters are public auto-properties with `[Parameter]`; a component never writes to its own
  parameters; mark required ones `[EditorRequired]`.
- Use `@key` when rendering lists whose items have identity.
- Expect prerendering: `OnInitializedAsync` can run twice; persist state instead of refetching; call JS interop only
  from `OnAfterRenderAsync` or event handlers, never during prerender.
- Dispose event subscriptions, timers, `DotNetObjectReference` and JS module references (`IDisposable` or
  `IAsyncDisposable`).
- Forms post with antiforgery protection; static-SSR forms need a form name and `[SupplyParameterFromForm]`.
- Validate on the server even when the client validates.
- C# inside Razor follows the project's C# style.
- Never generate deprecated or legacy patterns for new code, for example Razor runtime compilation, the `_Host.cshtml`
  Blazor Server startup instead of a Blazor Web App, or the ASP.NET Core hosted Blazor WebAssembly template. The full
  list, with replacements, is in [deprecations.md](references/deprecations.md).

## Routing: cross-cutting (`references/`)

| Load when the task involves | File |
|---|---|
| Reviewing markup or components, fixing a rendering, binding or interactivity bug; common mistakes and fixes | [pitfalls.md](references/pitfalls.md) |
| Touching legacy Razor or Blazor code, upgrading a target framework, or any API you are unsure is still current; everything obsolete or removed through .NET 10 | [deprecations.md](references/deprecations.md) |
| Choosing between options: render mode; Razor Pages, MVC or Blazor; component, partial, view component or tag helper; state persistence approach | [decision-guides.md](references/decision-guides.md) |
| Migrating: Blazor Server (`_Host`) or hosted WebAssembly to a Blazor Web App, MVC views to Razor Pages, older Blazor to .NET 10 | [migration.md](references/migration.md) |
| Accessible markup and components: labels, ARIA, focus on navigation, keyboard handling, accessible forms | [accessibility.md](references/accessibility.md) |
| Localizing pages and components: localizers, resource files, request culture, culture in Server vs WebAssembly, showing times in the browser's time zone | [localization.md](references/localization.md) |
| Security review of Razor Pages, MVC views or Blazor against the OWASP Top 10 | [security-owasp.md](references/security-owasp.md) |
| Setting up tests: bUnit project, Playwright end-to-end, WebApplicationFactory for pages | [testing-recipes.md](references/testing-recipes.md) |

## Templates (`assets/templates/`)

Starter components; each ends in `.template`, so copy it, drop the suffix and rename the types.

| Template | Purpose |
|---|---|
| [CustomerEditForm.razor.template](assets/templates/CustomerEditForm.razor.template) | Static-SSR edit form with validation |
| [OrderList.razor.template](assets/templates/OrderList.razor.template) | Paged or virtualized list with QuickGrid |
| [ConfirmDialog.razor.template](assets/templates/ConfirmDialog.razor.template) | Accessible modal dialog with `EventCallback` results |
| [MainLayout.razor.template](assets/templates/MainLayout.razor.template) | Layout with navigation, `HeadContent` and an error boundary |

## Routing: Razor syntax (`references/syntax/`)

| Load when the task involves | File |
|---|---|
| Which .NET version added a Razor or Blazor feature; `.cshtml` vs `.razor` capabilities; AOT and trim support | [versions.md](references/syntax/versions.md) |
| `@` transitions, expressions, code blocks, control structures, comments, encoding, escaping, whitespace | [syntax.md](references/syntax/syntax.md) |
| Any directive (`@page`, `@model`, `@inject`, `@code`, `@rendermode`, `@typeparam` and the rest) or directive attribute (`@bind`, `@on...`, `@key`, `@ref`, `@attributes`, `@formname`) | [directives-and-directive-attributes.md](references/syntax/directives-and-directive-attributes.md) |
| Razor templates, RenderFragment in markup, templated helpers in `.cshtml` | [templated-delegates.md](references/syntax/templated-delegates.md) |

## Routing: Razor Pages and MVC views (`references/pages-and-views/`, `.cshtml`)

| Load when the task involves | File |
|---|---|
| `@page`, PageModel, handler methods, named handlers, results, route templates, conventions, areas | [pages-fundamentals.md](references/pages-and-views/pages-fundamentals.md) |
| `[BindProperty]`, forms, antiforgery, validation, file uploads | [model-binding-forms-validation.md](references/pages-and-views/model-binding-forms-validation.md) |
| `_Layout`, `_ViewStart`, `_ViewImports`, sections, partial views, view components, components inside pages | [layouts-partials-view-components.md](references/pages-and-views/layouts-partials-view-components.md) |
| Built-in tag helpers, authoring tag helpers, tag-helper scope and opt-out | [tag-helpers.md](references/pages-and-views/tag-helpers.md) |
| Controllers with views, `@model`, ViewData, ViewBag, TempData, view discovery, HTML helpers, view localization | [mvc-views.md](references/pages-and-views/mvc-views.md) |
| Page filters, authorization conventions, Razor Pages options, security headers | [filters-security-conventions.md](references/pages-and-views/filters-security-conventions.md) |
| Testing pages and views: integration tests, page-model unit tests | [testing.md](references/pages-and-views/testing.md) |

## Routing: Razor components and Blazor (`references/components/`, `.razor`)

| Load when the task involves | File |
|---|---|
| Component anatomy, code-behind, parameters, child content, cascading values, generic components, `@key`, `@ref`, Razor class libraries | [fundamentals.md](references/components/fundamentals.md) |
| Lifecycle methods, rendering rules, StateHasChanged, ShouldRender, disposal, threading | [lifecycle-and-rendering.md](references/components/lifecycle-and-rendering.md) |
| Blazor Web App setup, static SSR, interactive Server, WebAssembly and Auto, prerendering, streaming rendering, enhanced navigation | [render-modes-and-hosting.md](references/components/render-modes-and-hosting.md) |
| Persistent component state, circuit state, state containers, live updates and polling, browser storage, service lifetimes | [state-and-persistence.md](references/components/state-and-persistence.md) |
| `@bind`, events, EditForm, input components, validation, static-SSR forms | [forms-binding-validation.md](references/components/forms-binding-validation.md) |
| Routes, parameters and constraints, query strings, NavigationManager, NavLink, Router, not-found pages | [routing-navigation.md](references/components/routing-navigation.md) |
| IJSRuntime, JS modules, object references, calling .NET from JavaScript, JSImport and JSExport | [js-interop.md](references/components/js-interop.md) |
| Authentication state, AuthorizeView, `[Authorize]`, permission-gated navigation, BFF forwarder hardening, server vs WebAssembly security, XSS | [security.md](references/components/security.md) |
| Rendering performance, Virtualize, QuickGrid, event throttling, WebAssembly download size | [performance.md](references/components/performance.md) |
| WebAssembly AOT compilation, trimming, AOT limits for Server, Pages and MVC; adding framework packages (version per target framework) | [webassembly-aot-trimming.md](references/components/webassembly-aot-trimming.md) |
| Layouts, CSS isolation, static assets, HeadContent, PageTitle, sections; favicon and web fonts; theming contract of a component library; visual defaults (surfaces, series versus status colors, tabular numbers, spacing) | [layouts-styling-assets.md](references/components/layouts-styling-assets.md) |
| ErrorBoundary, page states (loading, empty, error, forbidden, not found), unhandled errors, reconnection UI, logging, metrics, tracing | [errors-diagnostics.md](references/components/errors-diagnostics.md) |
| Component unit tests, end-to-end tests | [testing.md](references/components/testing.md) |

## Worked examples

**1. "Add a button that increments a counter on this page" (Blazor Web App, page has no render mode)**
Expected: notice the page renders as static SSR, where `@onclick` never fires; add `@rendermode InteractiveServer` (or
the app's chosen interactive mode) to the page, then the handler.

```razor
@page "/counter"
@rendermode InteractiveServer

<button class="btn btn-primary" @onclick="Increment">Clicked @_count times</button>

@code {
    private int _count;

    private void Increment() => _count++;
}
```

**2. "Create a form to edit a customer" (static SSR page)**
Expected: `EditForm` with `FormName`, a `[SupplyParameterFromForm]` model, `DataAnnotationsValidator`,
`ValidationMessage` per field, and server-side handling in `OnValidSubmit`; `EditForm` emits the antiforgery token and
`app.UseAntiforgery()` validates it. See [forms-binding-validation.md](references/components/forms-binding-validation.md).

**3. "Extract the product card into a partial" (Razor Pages)**
Expected: `Pages/Shared/_ProductCard.cshtml` with `@model ProductViewModel`, rendered with
`<partial name="_ProductCard" model="product" />`; tag helpers, not directive attributes.

## Script

`scripts/project-info.cs` (evaluation and file scan only: `dotnet msbuild -getProperty`, no targets, no restore):

```text
dotnet run --file ${CLAUDE_SKILL_DIR}/scripts/project-info.cs -- <project-dir-or-csproj>
```

It prints the SDK kind (Web, Razor, BlazorWebAssembly), target frameworks, Razor language version, the registrations
it finds (Razor Pages, controllers with views, Razor components, interactive Server and WebAssembly), render modes
used, `RunAOTCompilation`, `.razor` and `.cshtml` counts, and which reference folders apply. Exit code 0 on success,
1 on bad arguments or a failed evaluation. The `scripts/` folder carries empty `Directory.Build.*` and
`Directory.Packages.props` files plus its own `global.json` and `.editorconfig`, so the host repository's build
settings never apply to the script.
