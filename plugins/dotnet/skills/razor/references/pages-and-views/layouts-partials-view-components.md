# Layouts, partial views, view components and components in pages

`_Layout.cshtml`, `RenderBody`, sections, `_ViewStart`, `_ViewImports`, partial views, view components, and hosting Razor
components inside Razor Pages or MVC views.

Applies to: ASP.NET Core 1.0 - 10 (`<component>` documented from .NET Core 3.1, `<persist-component-state />` from .NET 6)

## Contents

- [Layouts](#layouts)
- [Sections](#sections)
- [`_ViewStart` and `_ViewImports`](#_viewstart-and-_viewimports)
- [Partial views](#partial-views)
- [View components](#view-components)
- [Razor components in pages and views](#razor-components-in-pages-and-views)
- [`persist-component-state` tag helper](#persist-component-state-tag-helper)
- [Choosing between the options](#choosing-between-the-options)
- [Performance](#performance)
- [Pitfalls](#pitfalls)
- [Sources](#sources)

## Layouts

A layout is the top-level template shared by pages or views. By convention it is `_Layout.cshtml`:
`Pages/Shared/_Layout.cshtml` (Razor Pages) or `Views/Shared/_Layout.cshtml` (MVC). An app can have several layouts.

```razor
<!DOCTYPE html>
<html lang="en">
<head>
    <meta charset="utf-8" />
    <title>@ViewData["Title"] - My App</title>
    <link rel="stylesheet" href="~/css/site.css" asp-append-version="true" />
</head>
<body>
    <nav>
        <a asp-page="/Index">Home</a>
    </nav>

    <main>
        @RenderBody()
    </main>

    <script src="~/js/site.js" asp-append-version="true"></script>
    @await RenderSectionAsync("Scripts", required: false)
</body>
</html>
```

Select a layout in `_ViewStart.cshtml` or in a single view:

```razor
@{
    Layout = "_Layout";
}
```

- A partial name (`_Layout`) is resolved like a partial view: the folder of the handler or controller first, then `Shared`.
  A full path (`/Pages/Shared/_Layout.cshtml`) skips the search. `Layout = null` renders without a layout.
- A layout **must call `RenderBody`** (or `IgnoreBody()`). The body is the content of the view.
- Pass data to the layout through `ViewData["Title"]` (set it in the page: `@{ ViewData["Title"] = "Home"; }`).
- Nested layouts: set `Layout` inside a layout; the inner layout calls `RenderBody` and the outer layout wraps it.

## Sections

A layout declares insertion points; a page fills them.

```razor
@* Layout *@
@RenderSection("Scripts", required: false)
@await RenderSectionAsync("Sidebar", required: false)
```

```razor
@* Page *@
@section Scripts {
    <script src="~/js/page.js"></script>
    <partial name="_ValidationScriptsPartial" />
}
```

| API | Notes |
|---|---|
| `RenderSection(name, required)` | Synchronous; `required: true` throws when the page does not define it |
| `RenderSectionAsync(name, required)` | Async variant; use `@await RenderSectionAsync(...)` |
| `IgnoreSection(name)` / `IgnoreBody()` | Tell the engine a section or the body is intentionally unrendered |

Rules:

- A defined section **must be rendered or ignored**, or an error occurs. The body and every section are tracked.
- Sections are visible only to the **immediate layout**. A partial, a view component or another part of the view system
  cannot define or read a page's section.
- In nested layouts, forward a section explicitly: the inner layout defines `@section Scripts { @RenderSection("Scripts", required: false) }`.
- `.razor` components have no `@section`; Blazor uses `SectionOutlet` and `SectionContent` (`.NET 8+`).

## _ViewStart and _ViewImports

| File | Purpose | Merge behavior |
|---|---|---|
| `_ViewStart.cshtml` | Code that runs before **every full view** (not layouts, not partials), normally sets `Layout` | Hierarchical: root runs first, then the folder's file |
| `_ViewImports.cshtml` | Shared directives | See below |

`_ViewImports` supports `@addTagHelper`, `@removeTagHelper`, `@tagHelperPrefix`, `@using`, `@model`, `@inherits`, `@inject`,
`@namespace`. It does not support functions or section definitions. Combination rules when several files apply:

- `@addTagHelper`, `@removeTagHelper`: all run, in order.
- `@tagHelperPrefix`, `@model`, `@inherits`: the closest file overrides.
- `@using`: all included, duplicates ignored.
- `@inject`: per property, the closest file wins.

Place both files in `/Pages` or `/Views`, **not** in `Shared`.

```razor
@using MyApp
@using MyApp.Models
@namespace MyApp.Pages
@addTagHelper *, Microsoft.AspNetCore.Mvc.TagHelpers
```

## Partial views

A partial view is a `.cshtml` file rendered inside another view. It has no `@page`, and `_ViewStart` does not run for it. Name
it with a leading underscore by convention.

```razor
<partial name="_ProductRow" model="item" />
<partial name="_Address" for="Customer.Address" view-data="ViewData" />

@await Html.PartialAsync("_ProductRow", item)
@{ await Html.RenderPartialAsync("_ProductRow", item); }
```

| Option | Use |
|---|---|
| `<partial>` tag helper | Preferred; async; `name`, `model` or `for`, `view-data` |
| `Html.PartialAsync` | Returns `IHtmlContent`; use in code |
| `Html.RenderPartialAsync` | Streams straight to the response; a `Task`, so it must be awaited in a code block |
| `Html.Partial`, `Html.RenderPartial` | Synchronous; **avoid** (can deadlock; analyzer warning; slated for removal) |
| `Partial("_Row", model)` in a handler | Returns a `PartialViewResult` for AJAX fragments |

```razor
@* _ProductRow.cshtml *@
@model Product

<tr>
    <td>@Model.Name</td>
    <td>@Model.Price.ToString("C")</td>
</tr>
```

- Discovery mirrors layout discovery: the current folder first (Razor Pages then walks the parent folders), then `Shared`. A
  full path with extension (`~/Pages/Folder/_Row.cshtml`) skips the search.
- `for="Customer.Address"` sets the model from an expression and the field name prefix; `model="x"` passes an object.
- A partial gets a copy of the parent's `ViewData` unless `view-data` supplies another dictionary.
- Use a partial for markup reuse without logic. Logic, DI or data access belongs in a view component.

## View components

A view component is a reusable unit with its own class and view (`.cshtml`), invoked from views and layouts. It is not
reachable by HTTP directly and does not take part in model binding.

```csharp
public class PriorityListViewComponent : ViewComponent
{
    private readonly ITodoService _todoService;

    public PriorityListViewComponent(ITodoService todoService)
    {
        _todoService = todoService;
    }

    public async Task<IViewComponentResult> InvokeAsync(int maxPriority, bool isDone)
    {
        IReadOnlyList<TodoItem> items = await _todoService.GetAsync(maxPriority, isDone);

        return View(items);
    }
}
```

```razor
@* Views/Shared/Components/PriorityList/Default.cshtml *@
@model IReadOnlyList<TodoItem>

<ul>
    @foreach (TodoItem item in Model)
    {
        <li>@item.Name</li>
    }
</ul>
```

Class rules: a public, non-nested, non-abstract class that derives from `ViewComponent`, carries the `[ViewComponent]`
attribute, or ends with `ViewComponent`. Define `InvokeAsync` returning `Task<IViewComponentResult>`, or a synchronous
`Invoke` returning `IViewComponentResult`. Use `[ViewComponent(Name = "...")]` to override the name and `[NonViewComponent]`
to opt a `...ViewComponent`-suffixed class out. Constructor injection works; MVC filters do not apply.

View search path (`View()` uses `Default` unless you pass a name):

1. `/Views/{Controller}/Components/{Name}/{View}.cshtml`
2. `/Views/Shared/Components/{Name}/{View}.cshtml`
3. `/Pages/Shared/Components/{Name}/{View}.cshtml`
4. `/Areas/{Area}/Views/Shared/Components/{Name}/{View}.cshtml`

Invocation:

```razor
@await Component.InvokeAsync("PriorityList", new { maxPriority = 2, isDone = false })

@addTagHelper *, MyApp
<vc:priority-list max-priority="2" is-done="false"></vc:priority-list>
```

- The tag helper form translates the class name and parameters to kebab-case (`PriorityList` to `priority-list`,
  `maxPriority` to `max-priority`) and requires `@addTagHelper *, <AssemblyName>` so the app assembly's view components are
  registered.
- A controller can return one directly: `return ViewComponent("PriorityList", new { maxPriority = 3, isDone = false });`.
- A view component does not use model binding; it receives only the arguments passed when it is invoked.
- Razor components are an alternative that combines markup and C# for reusable UI; prefer them when the project is
  Blazor-based or needs interactivity.

## Razor components in pages and views

Use the `<component>` tag helper to render a non-routable Razor component in a page or view. Setup (hosting services, scripts,
`_Imports.razor`) follows the "use non-routable components in pages or views" integration guidance
([../components/render-modes-and-hosting.md](../components/render-modes-and-hosting.md)).

```razor
@addTagHelper *, Microsoft.AspNetCore.Mvc.TagHelpers
@using MyApp.Components

<component type="typeof(EmbeddedCounter)" render-mode="ServerPrerendered" />
<component type="typeof(ColorfulCheckbox)" render-mode="ServerPrerendered"
           param-Size="14" param-Color="@("blue")" />
```

| `render-mode` | Output |
|---|---|
| `Static` | Static HTML only, not interactive |
| `ServerPrerendered` | Prerenders HTML and adds a marker to start a server-side Blazor app |
| `Server` | Marker only, no prerendered output |
| `WebAssemblyPrerendered` | Prerenders HTML and adds a marker for WebAssembly |
| `WebAssembly` | Marker only, not prerendered |

Rules and limits:

- `param-{Name}` sets a component parameter. A quoted string needs an explicit expression: `param-Color="@("blue")"`.
- Parameter types must be JSON-serializable with a public parameterless constructor. Not supported: generic parameters,
  non-serializable types, inheritance in collections, types outside the WebAssembly app or in lazily loaded assemblies, and
  `RenderFragment` (`param-ChildContent`). Wrap child content in a `.razor` component instead.
- Multiple `<component>` tags are allowed. Components cannot be rendered dynamically after the app starts.
- Pages and views can use components; components cannot use partial views or sections. Move partial logic into a component.
- Rendering server components from a static HTML page is not supported.
- Tag helpers do not run inside `.razor` files.

## persist-component-state tag helper

Saves the state of non-routable components prerendered in a page or view. Add the tag inside the closing `</body>` of the
layout, after the components it covers:

```razor
<body>
    ...
    <persist-component-state />
</body>
```

Choose what to persist with `PersistentComponentState.RegisterOnPersisting` in the component. `.NET 6+` for the tag helper;
since `.NET 8`, Blazor Web Apps persist registered prerender state automatically and do not need it. See
[../components/state-and-persistence.md](../components/state-and-persistence.md).

## Choosing between the options

| Need | Use |
|---|---|
| Shared page chrome | Layout |
| Page-specific head or script content | Section |
| Repeated markup, no logic | Partial view (`<partial>`) |
| Reusable block with DI or data access | View component |
| Interactive widget on a server-rendered page | Razor component through `<component>` |

## Performance

- Use the async forms (`<partial>`, `Html.PartialAsync`, `InvokeAsync`); the sync `Html.Partial` can deadlock.
- `Html.RenderPartialAsync` streams output and may beat `Html.PartialAsync` in some pages; benchmark before choosing.
- Cache an expensive partial or view component output with `<cache>` or `<distributed-cache>` (see
  [tag-helpers.md](tag-helpers.md)) rather than re-running its data access on every request.
- For the Blazor side of `<component>`, see [../components/performance.md](../components/performance.md).

## Pitfalls

- Defining a section the layout never renders throws; render it or call `IgnoreSection`.
- Expecting `@section` inside a partial or view component to reach the layout: it cannot.
- Putting `_ViewStart` or `_ViewImports` in `Shared`: they are not found there.
- `Html.Partial` in new code: use the tag helper or `PartialAsync`.
- `<vc:...>` without `@addTagHelper *, <Assembly>`: the element renders as literal markup.
- Passing complex objects or delegates through `param-*`; keep parameters small and serializable.
- Skipping the hosting setup that matches the `render-mode`: the component stays static or the page fails; follow the integration guidance.

## Sources

- [Layout in ASP.NET Core](https://learn.microsoft.com/en-us/aspnet/core/mvc/views/layout?view=aspnetcore-10.0)
- [Partial views in ASP.NET Core](https://learn.microsoft.com/en-us/aspnet/core/mvc/views/partial?view=aspnetcore-10.0)
- [View components in ASP.NET Core](https://learn.microsoft.com/en-us/aspnet/core/mvc/views/view-components?view=aspnetcore-10.0)
- [Component Tag Helper in ASP.NET Core](https://learn.microsoft.com/en-us/aspnet/core/mvc/views/tag-helpers/built-in/component-tag-helper?view=aspnetcore-10.0)
- [Persist Component State Tag Helper in ASP.NET Core](https://learn.microsoft.com/en-us/aspnet/core/mvc/views/tag-helpers/built-in/persist-component-state?view=aspnetcore-10.0)
- [Tag Helpers in ASP.NET Core](https://learn.microsoft.com/en-us/aspnet/core/mvc/views/tag-helpers/intro?view=aspnetcore-10.0)

Verified against ASP.NET Core 10.0 documentation (.NET SDK 10.0.100) on 2026-12-02.
